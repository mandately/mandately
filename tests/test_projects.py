"""Projects and Flows · Projects (STK-3075; UI6, UI7, UI8, UI9; boards 20 and 21): each project with its stage and
outcome list, where each item stands and an item with no path flagged by the outcome layer's checks, read from the
ledger the watch writes (core.projects, GET /api/projects); and the stages every project moves through, with the phases
each turns on, changed in the draft. What moves a project from stage to stage comes with STK-3055 and is drawn switched
off, as is everything else the system cannot do yet, each naming its issue.

The ledger is filled by the watch from a board in memory, three days before now: the App project in business as usual
with a zoom on plan, its request planned in two items (one done, one waiting on an outside party, so with no live path),
and its list changed on the board with nobody's word, so it waits for one; the Site project, new, whose one item nothing
serves; and the Ops project, with no outcome list. Every name and time is made up for the test.

A person who holds `release` changes a project's outcome list or zoom from the page (STK-3106): kept on the ledger as
them, written in the project's block on the board by the watch's next pass, and read by the checks on that pass."""
from __future__ import annotations

import dataclasses
import threading
from datetime import datetime, timedelta, timezone

import pytest
import yaml

from mandately.cli import admin
from mandately.core import checks, metrics, outcomes, plans, policy, projects, watch, words, zoom
from mandately.core.events import Event
from mandately.core.ledger import Row, SQLiteLedger
from mandately.core.playbooks import Block, BlockError, block_text
from mandately.core.playbooks import block as read_block
from stack_page import open_view, word_said
from test_admin import server  # noqa: F401 - mand admin on a laptop, over test_signin's repo
from test_outcomes import ANN, PERSON, PLANNER, rules
from test_signin import ENV, _signed_in, _view, call, multica, repo, sign_in  # noqa: F401
from conftest import FakeBoard

T0 = (datetime.now(timezone.utc) - timedelta(days=3)).replace(minute=0, second=0, microsecond=0)
APP, SITE, OPS = "App", "Site", "Ops"
LIST = ["Sign in works", "Builds render"]
MORE = [*LIST, "Store listing ready"]
ISSUES = "https://multica.example/wexby/issues/"


def at(h: float) -> datetime:
    return T0 + timedelta(hours=h)


def block(items: list[str], stage: str = "business as usual", zoom: str | None = "plan") -> str:
    return (f"## Outcomes\nstage: {stage}\noutcome:\n" + "".join(f"- {i}\n" for i in items)
            + (f"zoom: {zoom}\n" if zoom else ""))


class Board(FakeBoard):
    """A board in memory: the events it holds, the comments posted and each project's `## Outcomes` block."""
    capabilities = frozenset({"projects", "runs"})
    name = "memory"

    def __init__(self, writes: bool = True) -> None:
        self.held: list[Event] = []
        self.posted: list[tuple[str, str]] = []
        self.blocks: dict[str, str] = {}
        self.writes = writes
        self.refuse: str | None = None          # the board's words when it refuses a write

    def project_block(self, project):
        return self.blocks.get(project, "")

    def set_project_block(self, project, text):
        if self.refuse:
            raise RuntimeError(self.refuse)
        self.blocks[project] = text

    def add(self, kind: str, ref: str, h: float, who=PERSON, **data) -> None:
        self.held.append(Event("board", kind, at(h), ref, who, data, id=f"e{len(self.held) + 1}"))

    def events(self, since, until=None):
        return [e for e in self.held if since <= e.at < until]

    def people(self):
        return [PERSON, PLANNER]

    def comment(self, ref, text, mention=()):
        self.posted.append((ref, text))
        return f"c{len(self.posted)}"

    def assign(self, ref, who):
        pass


def issue(b: Board, key: str, h: float, project: str, who=PERSON, **md) -> None:
    extra = {k: md.pop(k) for k in ("parent", "outcomes_block") if k in md}
    b.add("issue.created", key, h, who, title=f"{key}: work", status="todo", impact="D", project=project,
          creator=who.id, first_line="Ready to release",
          metadata={"ledger_kind": "build" if "parent" in extra else "request", **md}, **extra)


def fill(led, pol, b: Board | None = None) -> Board:
    b = b or Board()
    issue(b, "APP-1", 0, APP, kind="feature", outcomes_block=block(LIST))
    issue(b, "APP-2", 0.5, APP, PLANNER, parent="APP-1", playbook="change")
    issue(b, "APP-3", 0.5, APP, PLANNER, parent="APP-1", playbook="change", waiting_on="Acme's API keys")
    issue(b, "SITE-1", 0.5, SITE, outcomes_block=block(["Docs live"], stage="new development", zoom=None))
    issue(b, "OPS-1", 0.5, OPS, outcomes_block="")
    b.add("issue.comment", "APP-1", 1, PLANNER, text="Plan for APP-1, in order:\n"
          "1. APP-2 for Planner, serves 1: Sign in works\n2. APP-3 for Planner, serves 2: Builds render\n\n"
          f"{plans.FOOT}\n\n{plans.MARK}")
    b.add("issue.status", "APP-2", 2, PLANNER, **{"from": "todo", "to": "in_progress"})
    b.add("issue.status", "APP-2", 4, PERSON, **{"from": "in_progress", "to": "done"})
    b.add("issue.comment", "APP-1", 30, PLANNER, text="the list moved", project=APP, outcomes_block=block(MORE))
    for h in (0.6, 2, 5, 31):
        watch.run_once(pol, led, b, start=at(-60) if h == 0.6 else None, now=at(h))
    return b


@pytest.fixture
def pol(tmp_path):
    return policy.load(rules(tmp_path / "filled"))


@pytest.fixture
def filled(pol):
    led = SQLiteLedger()
    fill(led, pol)
    return led


# --- the read: core.projects ---------------------------------------------------------------------------------------------
class Listing(Board):
    """A board that lists every project's block in one read, as Multica does (`project_blocks`, STK-3081)."""
    capabilities = Board.capabilities | frozenset({"projects"})

    def __init__(self) -> None:
        super().__init__()
        self.failing = False

    def project_blocks(self):
        if self.failing:
            raise RuntimeError("the board answered 500")
        return dict(self.blocks)


def test_a_block_written_on_the_board_is_read_on_the_next_pass_though_none_of_its_issues_moved(pol):
    """STK-3081: a project's block reached the ledger only on an event of one of its issues, so a quiet project never
    showed its list. Each pass now reads every project's block from the board: one with a block shows within a pass,
    a known one whose block is removed clears, one the ledger never saw with no block stays off the page, and a board
    that fails to answer leaves every project as last read."""
    led, b = SQLiteLedger(), Listing()
    issue(b, "APP-1", 0, APP)                                   # the only issue event, before any block exists
    watch.run_once(pol, led, b, start=at(-1), now=at(1))
    assert checks.outcome_list(APP, led) is None and checks.stage(APP, led) is None

    b.blocks[APP] = block(LIST)                                 # written on the board, no issue moves after it
    b.blocks[SITE] = block(["Docs live"], stage="new development", zoom=None)
    b.blocks[OPS] = ""                                          # a project nobody gave a block
    watch.run_once(pol, led, b, now=at(2))
    assert checks.outcome_list(APP, led) == LIST and checks.stage(APP, led) == "business_as_usual"
    assert checks.outcome_list(SITE, led) == ["Docs live"] and checks.stage(SITE, led) == "new_development"
    assert checks.outcome_list(OPS, led) is None                # never seen with a block: not on the page
    assert [p["name"] for p in projects.read(pol, led, at(2))] == [APP, SITE]
    assert led.marks(zoom.PROJECT_ZOOM).get(f"{zoom.PROJECT_ZOOM}{APP}") == "plan"     # its zoom too

    b.failing = True                                            # a failed read changes nothing
    watch.run_once(pol, led, b, now=at(3))
    assert checks.outcome_list(APP, led) == LIST

    b.failing, b.blocks[APP], b.blocks[SITE] = False, block(MORE), ""      # changed, and removed, on the board
    watch.run_once(pol, led, b, now=at(4))
    assert checks.outcome_list(APP, led) == MORE
    assert checks.outcome_list(SITE, led) == [] and checks.stage(SITE, led) is None
    started = [t for t in led.transitions(f"{checks.PROJECT}{APP}") if t.rule == checks.STARTED]
    assert len(started) == 1                                    # opened once, at the stage its block named


def test_each_project_reads_its_stage_its_items_and_the_checks_findings(pol, filled):
    found = projects.read(pol, filled, at(40))
    assert [(p["name"], p["stage"], p["listed"]) for p in found] == [
        (APP, "business_as_usual", MORE), (SITE, "new_development", ["Docs live"]), (OPS, None, [])]
    app, site, ops = found
    assert app["zoom"] == ["plan"] and app["requests"] == ["APP-1"] and (app["true"], app["flagged"]) == (1, 1)
    done, waiting = app["items"]                     # the list as agreed: the board's third item waits for a word
    assert (done["text"], done["state"], done["served_by"], done["no_path"]) == ("Sign in works", "true", ["APP-2"], "")
    assert (waiting["state"], waiting["served_by"], waiting["waits"]) == ("waiting", ["APP-3"], ["Acme's API keys"])
    assert waiting["no_path"] == "APP-3 waits, and it names no owner and no day it should pass."
    assert done["phases"]["playbook"] == "change"
    design = next(ph for ph in done["phases"]["phases"] if ph["name"] == "design")
    assert design == {"name": "design", "optional": True, "on": False, "state": "off"}   # the stage turns on check only
    # where the items' issues are in their phases (core.phases): APP-2 is done; APP-3 was planned under APP-1, so its
    # release and plan are behind it, and it builds
    assert (done["phases"]["now"], waiting["phases"]["now"]) == (None, "build")
    assert [(ph["name"], ph["state"]) for ph in waiting["phases"]["phases"]] == [
        ("release", "done"), ("plan", "done"), ("design", "off"), ("build", "now"), ("review", "next"),
        ("merge", "next"), ("follow_ups", "next")]
    # the watch's open findings: check 3 took APP-3's wait, check 1 the changed list, which waits for a word
    assert app["findings"] == {"serves_outcome": ["APP-1"], "live_path": [], "build_waits_on_building": ["APP-3"]}
    (ask,) = app["asks"]
    assert ask["issue"] == "APP-1" and [w for w, _ in ask["options"]] == ["release"]   # one ask on the project
    assert ask["what"].startswith(f"The outcome list of {APP} changed.")
    assert [c["rule"] for c in app["changes"]] == ["outcomes.changed"] and app["changes"][0]["by"] is None
    # Site: its request carries the list and no plan serves the item, so it has no path
    (docs,) = site["items"]
    assert (docs["state"], docs["no_path"], site["flagged"]) == ("no path", "No open or done issue serves it.", 1)
    assert ops["items"] == [] and ops["true"] == 0
    assert projects.at_stage(found, pol) == {"new_development": 1, "business_as_usual": 1, "retire": 0}


def test_the_read_carries_each_projects_week_so_far_and_every_runs_cost_beside_every_field_it_had(pol, filled):
    """The list's row and line (STK-5188): beside every field the read had, each project's agent runs that finished
    since Monday and their cost, the cost on its outcome items and its runs with no price (core.outcomes `serves`, a run
    counted to the project of the issue it ran for), its asks and its rework as the By outcome report says them; and
    the read's own week, every run's cost whatever its project. A run before Monday counts nowhere."""
    from mandately.cli import projects as page_projects
    from mandately.core.ledger import Row
    now = datetime.now(timezone.utc).replace(microsecond=0)
    start = page_projects.monday(now)
    mid = start + (now - start) / 2                              # this week so far, whatever the hour of the test

    def ran(rid: str, key: str, closed: datetime, cost: float | None, **data) -> None:
        filled.put(Row(id=f"board:{key}/runs/{rid}", kind="run", state="done", opened=closed - timedelta(minutes=5),
                       updated=closed, closed=closed, cost=cost, refs=[f"board:{key}"], data={"request": key, **data}))
    ran("r1", "APP-2", mid, 1.25)                                # on an issue that serves App's first item
    ran("r2", "OPS-1", mid, 0.5)                                 # Ops, a project with no outcome list
    ran("r3", "APP-3", mid, None, usage={"input_tokens": 10})    # usage, no price
    ran("r4", "APP-2", start - timedelta(hours=1), 9.0)          # last week: counted nowhere
    before = projects.read(pol, filled, now)
    data = page_projects.data(pol, filled, now, None, PERSON.id)
    assert data["week"] == {"since": start.isoformat(), "until": now.isoformat(), "runs": 2, "cost": 1.75,
                            "unpriced": 1, "currency": pol.currency, "rule": {"file": "core/outcomes.py", "key": "serves"}}
    app, site, ops = data["projects"]
    assert set(before[0]) < set(app) and {k: app[k] for k in before[0]} == before[0]       # every field it had, kept
    assert app["week"] == {"runs": 1, "cost": 1.25, "outcome": 1.25, "unpriced": 1,
                           "asks": "Asks. Not measured: no ask was answered in this window.",
                           "rework": "Rework by playbook: none."}
    assert (site["week"]["runs"], site["week"]["cost"], site["week"]["outcome"]) == (0, 0.0, 0.0)
    assert (ops["week"]["runs"], ops["week"]["cost"]) == (1, 0.5)          # its request serves what core.checks says


def test_a_projects_stage_is_kept_from_its_block_and_dropped_with_it(filled):
    assert checks.stage(APP, filled) == "business_as_usual"
    e = Event("board", "issue.comment", at(50), "APP-1", PERSON, {"project": APP, "outcomes_block": ""}, id="x1")
    checks.note(e, filled)
    assert checks.stage(APP, filled) is None and checks.outcome_list(APP, filled) == []
    bad = Event("board", "issue.comment", at(51), "SITE-1", PERSON,
                {"project": SITE, "outcomes_block": "## Outcomes\nstage: 2026\noutcome:\n- x\n"}, id="x2")
    checks.note(bad, filled)                                       # a block with a mistake leaves the last one read
    assert checks.stage(SITE, filled) == "new_development"


def test_a_ledger_with_no_project_reads_none():
    assert projects.read(policy.load(policy.DEFAULT_PACK), SQLiteLedger(), at(0)) == []


# --- a change from the page: core.projects -------------------------------------------------------------------------------
NEW = ["Builds render", "Sign in works", "Docs ready"]         # reordered, one reworded away, one added


@pytest.fixture
def board(pol):
    """The filled ledger and its board, whose App block reads as the board last sent it."""
    led = SQLiteLedger()
    b = fill(led, pol)
    b.blocks[APP] = block(MORE)
    return led, b


def _changes(led) -> dict:
    return led.marks(projects.CHANGE)


@pytest.mark.parametrize("items", [["One"], LIST, ["A: with a colon", "1. numbered", "- with a dash", "Café, 2 to 10"]])
def test_the_block_written_reads_back_as_the_same_list_and_zoom(items):
    marks = (("Refunds for staff", ("APP-1", "APP-2"), "support uses it on 10 orders"),
             ("Store live", (), "the listing is approved"))         # milestones (UI25), one with no request yet
    for found in (Block("business_as_usual", tuple(items)), Block("retire", tuple(items), ("C",)),
                  Block("new_development", tuple(items), ("plan", "build")),
                  Block("new_development", tuple(items), milestones=marks)):
        assert read_block(block_text(found)) == found
    assert read_block(block(items) + "milestone:\n- Refunds: app-1; done when it works\n").milestones == (
        ("Refunds", ("APP-1",), "it works"),)                           # a key reads in capitals
    for wrong in ("- Refunds for staff: APP-1", "- Refunds: not a key; done when it works"):
        with pytest.raises(BlockError, match="is not a milestone"):
            read_block(block(items) + "milestone:\n" + wrong + "\n")


def test_a_change_to_the_list_is_kept_as_the_person_and_the_next_pass_writes_it_and_the_checks_read_it(pol, board):
    led, b = board
    project, items, zoomed, _ = projects.check(pol, led, ANN, APP, NEW, None)
    assert (project, items, zoomed) == (APP, tuple(NEW), None)
    c = projects.say(led, ANN, "Ann", project, items, zoomed, at=at(31.5))
    (app, *_) = projects.read(pol, led, at(31.6))
    assert app["waiting"] == [c.view()] and app["waiting"][0]["by"] == ANN and app["listed"] == MORE   # not yet
    assert b.blocks[APP] == block(MORE)

    res = watch.run_once(pol, led, b, now=at(32))
    # the board: the new list in the project's block, its stage and zoom as the board had them
    assert b.blocks[APP] == "## Outcomes\nstage: business as usual\noutcome:\n- Builds render\n- Sign in works\n" \
                           "- Docs ready\nzoom: plan"
    assert _changes(led) == {} and res.unfiled == []
    # the ledger: the project's list, the request's agreed list, and the change recorded as Ann
    assert checks.outcome_list(APP, led) == NEW
    assert led.get("board:APP-1").data["outcomes"]["agreed"] == NEW
    (t,) = [t for t in led.transitions("board:APP-1") if t.rule == "outcomes.changed" and t.actor_type == "person"]
    assert (t.actor, t.at, t.event) == (ANN, at(31.5), f"{projects.EVENT}{c.id}#outcomes:APP-1")
    assert t.reason == ("Ann changed the outcome list of App on the page: 1. Builds render; 2. Sign in works; "
                        "3. Docs ready.")
    (app, *_) = projects.read(pol, led, at(32.1))
    assert app["listed"] == NEW and app["waiting"] == []
    assert app["changes"][-1]["by"] == ANN and app["changes"][-1]["rule"] == "outcomes.changed"
    # the checks read the new list on that pass: the ask about the list changed with nobody's word is settled, and
    # the item Ann added, which no plan served, asks nothing: the page shows it not served (STK-3214, a plan is asked
    # only about what it served)
    assert app["asks"] == []
    assert [i["text"] for i in app["items"]] == NEW
    assert [i["state"] for i in app["items"] if i["text"] == "Docs ready"] == ["no path"]   # the page's words for not served


def test_the_zoom_set_on_the_page_is_written_and_recorded_as_the_person(pol, board):
    led, b = board
    projects.say(led, ANN, "Ann", *projects.check(pol, led, ANN, APP, None, "c"), at=at(31.5))
    watch.run_once(pol, led, b, now=at(32))
    assert read_block(b.blocks[APP]) == Block("business_as_usual", tuple(MORE), ("C",))     # the list as it was
    assert led.marks("zoom:initiative:") == {f"zoom:initiative:{APP}": "C"}
    (t,) = [t for t in led.transitions("board:APP-1") if t.rule == "zoom.set"]
    assert (t.actor, t.actor_type, t.reason) == (ANN, "person", "Ann set the zoom of App on the page: class C.")
    projects.say(led, ANN, "Ann", *projects.check(pol, led, ANN, APP, None, ["plan", "build"]), at=at(32.5))
    projects.say(led, ANN, "Ann", *projects.check(pol, led, ANN, APP, None, ""), at=at(32.6))   # then none: in order
    watch.run_once(pol, led, b, now=at(33))
    assert "zoom" not in b.blocks[APP] and projects.read(pol, led, at(33))[0]["zoom"] == []
    assert [t.reason for t in led.transitions("board:APP-1") if t.rule == "zoom.set"][1:] == [
        "Ann set the zoom of App on the page: plan, build.", "Ann set the zoom of App on the page: no zoom."]

    # the milestones (UI25, STK-3822) the same way: kept as Ann's word, written in the block on the next pass, read with
    # where each request stands; a wrong one, or one the same as now, refused in words
    given = ["Sign in: app-2, APP-3; done when ten people sign in"]
    for bad, says in ((["Sign in: nope; done when it works"], "Write each milestone as"), (["Sign in"], "Write each"),
                      (["A; done when b", "A; done when c"], "Name each once"), ("Sign in", "Send at most 30 milestones"),
                      (["A; done when b\nstage: retire"], "each on one line")):
        with pytest.raises(words.Refused, match=says):
            projects.check(pol, led, ANN, APP, None, None, bad)
    projects.say(led, ANN, "Ann", *projects.check(pol, led, ANN, APP, None, None, given), at=at(33.5))
    watch.run_once(pol, led, b, now=at(34))
    assert b.blocks[APP].endswith("\nmilestone:\n- Sign in: APP-2, APP-3; done when ten people sign in")
    (m,) = projects.read(pol, led, at(34.1))[0]["milestones"]
    assert ([(r["key"], r["state"]) for r in m["requests"]], m["done"], m["reached"]) == (
        [("APP-2", "done"), ("APP-3", "open")], 1, None)
    with pytest.raises(words.Refused, match="That is what App has now"):
        projects.check(pol, led, ANN, APP, None, None, given)


@pytest.mark.parametrize("zoom_, written", [("c", "C"), (["plan", "build"], "plan, build")])
def test_the_zoom_set_on_the_page_reads_as_the_same_zoom_written_on_the_board(pol, zoom_, written):
    """Projects' Set the zoom against its word on the board (STK-4494): the zoom the page sets and the same zoom a
    person writes in the project's `## Outcomes` block are read alike after the next pass: the block, the ledger's
    mark, Projects' read and what core.zoom reads for each of the project's requests."""
    seen = []
    for where in ("page", "board"):
        led = SQLiteLedger()
        b = fill(led, pol)
        b.blocks[APP] = block(MORE)
        if where == "page":
            projects.say(led, ANN, "Ann", *projects.check(pol, led, ANN, APP, None, zoom_), at=at(31.5))
        else:
            b.blocks[APP] = block(MORE, zoom=written)
            b.add("issue.comment", "APP-1", 31.5, PERSON, text="the zoom moved", project=APP,
                  outcomes_block=block(MORE, zoom=written))
        watch.run_once(pol, led, b, now=at(32))
        row = led.get("board:APP-1")
        seen.append((read_block(b.blocks[APP]), led.marks(zoom.PROJECT_ZOOM), projects.read(pol, led, at(32.1))[0]["zoom"],
                     zoom.unit_of(row, pol, led).zoom))
    assert seen[0] == seen[1], seen
    assert seen[0][3] == tuple(written.split(", "))


@pytest.mark.parametrize("who, project, items, zoom_, said", [
    ("dan@wexby.example", APP, NEW, None, "Changing a project's outcome list or zoom needs `release` in people.yml, and "
                                          f"you hold none. {ANN} may change it. Nothing was recorded."),
    ("agent-planner", APP, NEW, None, "agent-planner is an agent's account. Only a person changes a project's outcome "
                                      "list or zoom. Nothing was recorded."),
    (ANN, "Lab", NEW, None, "Mandately has not read a project named Lab on your board. Choose one from the list."),
    (ANN, OPS, NEW, None, "Ops has no outcome list yet. Write its `## Outcomes` block on your board, and the watch "
                          "reads it on its next pass."),
    (ANN, APP, None, None, "Send the new outcome list, the new zoom, the milestones, or more than one."),
    (ANN, APP, [], None, "An outcome list needs at least one item. Remove the project's block on your board to drop its "
                         "list."),
    (ANN, APP, ["One", " "], None, "An outcome item is empty. Write what must be true, or remove the item."),
    (ANN, APP, ["One", "One "], None, "`One` is on the list twice. Keep one."),
    (ANN, APP, ["One\nTwo"], None, "Write each outcome item on one line, in at most 200 characters."),
    (ANN, APP, ["One \\* two"], None, "`One \\* two` reads differently once written on your board. Write it in plain "
                                      "words."),
    (ANN, APP, MORE, "plan", "That is what App has now, so nothing was recorded."),
    (ANN, APP, None, "Q", "Q is not one of your classes. Choose one of A, B, C, D, E."),
    (ANN, APP, None, "plan, C", "`plan, C` is neither a class nor phases. Choose one class, such as C, or phases, such "
                                "as plan or plan, build."),
])
def test_a_change_the_page_cannot_keep_is_refused_in_words_and_nothing_is_kept(pol, filled, who, project, items,
                                                                              zoom_, said):
    with pytest.raises(words.Refused) as e:
        projects.check(pol, filled, who, project, items, zoom_)
    assert str(e.value) == said
    assert isinstance(e.value, words.NoRight) == (project == APP and items == NEW)
    assert _changes(filled) == {}


def test_a_change_waits_while_the_board_takes_no_write_and_is_written_once_it_does(pol, board):
    led, b = board
    projects.say(led, ANN, "Ann", *projects.check(pol, led, ANN, APP, NEW, None), at=at(31.5))
    b.writes = False                                    # the board's writes off: nothing is tried
    assert watch.run_once(pol, led, b, now=at(32)).unfiled == []
    b.writes, b.refuse = True, "the board answered 500"
    assert watch.run_once(pol, led, b, now=at(33)).unfiled == [
        "App: the outcome list from the page, the board answered 500"]
    assert len(_changes(led)) == 1 and b.blocks[APP] == block(MORE) and checks.outcome_list(APP, led) == MORE
    b.refuse = None
    watch.run_once(pol, led, b, now=at(34))
    assert _changes(led) == {} and read_block(b.blocks[APP]).outcomes == tuple(NEW)


def test_a_change_whose_person_lost_the_right_before_the_pass_is_dropped_and_says_so(pol, board):
    led, b = board
    projects.say(led, ANN, "Ann", *projects.check(pol, led, ANN, APP, NEW, None), at=at(31.5))
    watch.run_once(dataclasses.replace(pol, owner=[], roles={}), led, b, now=at(32))
    assert _changes(led) == {} and b.blocks[APP] == block(MORE) and checks.outcome_list(APP, led) == MORE
    (app, *_) = projects.read(pol, led, at(32))
    assert app["changes"][-1]["rule"] == "projects.dropped"
    assert app["changes"][-1]["reason"] == "Ann's change from the page was not written, as Ann holds no `release` now."


def test_a_change_to_a_project_no_request_carries_is_written_and_shown_as_the_persons():
    pol, led, b = dataclasses.replace(policy.load(policy.DEFAULT_PACK), owner=[ANN]), SQLiteLedger(), Board()
    checks.note(Event("board", "issue.comment", at(0), "LAB-1", PERSON, {"project": "Lab",
                                                                          "outcomes_block": block(["One"])}), led)
    b.blocks["Lab"] = block(["One"])
    projects.say(led, ANN, "Ann", *projects.check(pol, led, ANN, "Lab", ["One", "Two"], None), at=at(1))
    assert projects.write(b, pol, led, at(2), True).written == ["Lab"]
    assert b.blocks["Lab"] == "## Outcomes\nstage: business as usual\noutcome:\n- One\n- Two\nzoom: plan"
    assert checks.outcome_list("Lab", led) == ["One", "Two"] and projects.said("Lab", led)["requests"] == []
    (lab,) = projects.read(pol, led, at(2))
    assert lab["changes"] == [{"request": None, "at": at(1).isoformat(), "rule": "outcomes.changed", "by": ANN,
                               "reason": "Ann changed the outcome list on the page: 1. One; 2. Two."}]


# --- the issues' numbers follow a changed list (STK-5528) ---------------------------------------------------------------
class Numbering(Board):
    """A board that takes an issue's metadata, as Multica does (`set_metadata`), and refuses it while it is `down`."""
    capabilities = Board.capabilities | frozenset({"issues"})

    def __init__(self) -> None:
        super().__init__()
        self.metadata: list[tuple[str, dict]] = []
        self.down: str | None = None

    def set_metadata(self, ref, metadata):
        if self.down:
            raise RuntimeError(self.down)
        self.metadata.append((ref, dict(metadata)))


def numbered(pol):
    """The filled ledger with three more requests of App that name their item by `serves`: APP-4 item 3 and APP-5
    item 2, open, and APP-6 item 1, done; on a board that takes their metadata."""
    led, b = SQLiteLedger(), Numbering()
    fill(led, pol, b)
    b.blocks[APP] = block(MORE)
    for key, n in (("APP-4", "3"), ("APP-5", "2"), ("APP-6", "1")):
        issue(b, key, 31, APP, serves=n)
    b.add("issue.status", "APP-6", 31.2, PERSON, **{"from": "todo", "to": "done"})
    watch.run_once(pol, led, b, now=at(31.4))
    return led, b


def _serves(led, *keys) -> dict:
    return {k: (led.get(f"board:{k}").data.get("metadata") or {}).get("serves") for k in keys}


def _renumbered(b: Numbering) -> list:
    return [(ref, m["serves"]) for ref, m in b.metadata if "serves" in m]


def test_a_removed_item_drops_its_issues_serves_and_the_items_after_it_move_up_open_or_closed(pol):
    led, b = numbered(pol)
    assert _serves(led, "APP-4", "APP-5", "APP-6") == {"APP-4": "3", "APP-5": "2", "APP-6": "1"}
    projects.say(led, ANN, "Ann", *projects.check(pol, led, ANN, APP, MORE[1:], None), at=at(31.5))
    assert watch.run_once(pol, led, b, now=at(32)).unfiled == []
    assert _serves(led, "APP-4", "APP-5", "APP-6") == {"APP-4": "2", "APP-5": "1", "APP-6": ""}
    assert _renumbered(b) == [("APP-4", "2"), ("APP-5", "1"), ("APP-6", "")] and led.marks(projects.SERVES) == {}
    said = [(ref, text) for ref, text in b.posted if "outcome list of App" in text]
    assert said == [
        ("APP-4", 'Ann changed the outcome list of App on the page. "Store listing ready" is item 2 now, so this '
                  "issue's `serves` is 2."),
        ("APP-5", 'Ann changed the outcome list of App on the page. "Builds render" is item 1 now, so this issue\'s '
                  "`serves` is 1."),
        ("APP-6", 'Ann removed "Sign in works" from the outcome list of App on the page. This issue serves no item '
                  "now: set its `serves` to the number of the item it serves.")]
    watch.run_once(pol, led, b, now=at(33))                         # once: the next pass writes nothing again
    assert len(_renumbered(b)) == 3


def test_a_reorder_renumbers_each_issue_on_the_board_once_it_takes_it_and_a_plan_line_keeps_its_item(pol):
    led, b = numbered(pol)
    req = led.get("board:APP-1")
    req.data["outcomes"].pop("served", None)        # a plan line with no words kept: read by its number alone
    led.put(req)
    turned = [MORE[2], MORE[1], MORE[0]]
    projects.say(led, ANN, "Ann", *projects.check(pol, led, ANN, APP, turned, None), at=at(31.5))
    b.down = "the board answered 500"
    assert sorted(watch.run_once(pol, led, b, now=at(32)).unfiled) == [
        "APP-4: its `serves` from a change to the outcome list, the board answered 500",
        "APP-6: its `serves` from a change to the outcome list, the board answered 500"]
    # the ledger reads the new numbers at once; the board takes them on the next pass that writes
    assert _serves(led, "APP-4", "APP-5", "APP-6") == {"APP-4": "1", "APP-5": "2", "APP-6": "3"}
    assert sorted(led.marks(projects.SERVES)) == [f"{projects.SERVES}APP-4", f"{projects.SERVES}APP-6"]
    b.down = None
    assert watch.run_once(pol, led, b, now=at(33)).unfiled == []
    assert _renumbered(b) == [("APP-4", "1"), ("APP-6", "3")] and led.marks(projects.SERVES) == {}
    oc = led.get("board:APP-1").data["outcomes"]
    assert oc["agreed"] == turned and oc["served"] == {"APP-2": "Sign in works", "APP-3": "Builds render"}
    (app, *_) = projects.read(pol, led, at(33))
    served = {i["text"]: i["served_by"] for i in app["items"]}
    assert "APP-2" in served["Sign in works"] and "APP-3" in served["Builds render"]


def test_a_reworded_item_keeps_its_number_and_its_plan_lines(pol):
    led, b = numbered(pol)
    worded = [MORE[0], "Builds render in the app", MORE[2]]
    projects.say(led, ANN, "Ann", *projects.check(pol, led, ANN, APP, worded, None), at=at(31.5))
    watch.run_once(pol, led, b, now=at(32))
    assert _serves(led, "APP-4", "APP-5", "APP-6") == {"APP-4": "3", "APP-5": "2", "APP-6": "1"}
    assert _renumbered(b) == [] and led.marks(projects.SERVES) == {}
    assert led.get("board:APP-1").data["outcomes"]["served"]["APP-3"] == "Builds render in the app"


def test_a_plan_line_for_the_request_itself_serves_what_its_own_serves_names():
    """STK-4451's shape: a request planned onto itself, its line saying one item and its own `serves` another, done."""
    pol = dataclasses.replace(policy.load(policy.DEFAULT_PACK), owner=[ANN])
    led = SQLiteLedger()
    led.put(Row("board:APP-7", "request", "done", at(0), at(2), closed=at(2), data={
        "project": APP, "metadata": {"serves": "2"}, "outcomes": {"agreed": LIST},
        "plan": [{"key": "APP-7", "title": "APP-7", "role": "Planner", "order": 1, "serves": "1"}]}))
    checks.note(Event("board", "issue.comment", at(0), "APP-7", PERSON, {"project": APP,
                                                                         "outcomes_block": block(LIST)}), led)
    line = outcomes.outcome_items(pol, led, at(-1), at(3), outcomes.Scope(APP, True), at(3))
    assert [(i["item"], i["state"], i["served_by"]) for i in line["value"]["items"]] == [
        ("Sign in works", "not served", []), ("Builds render", "true", ["APP-7"])]


# --- a move between stages: core.projects (STK-3055) ----------------------------------------------------------------------
DAN = "dan@wexby.example"


def _rows(led, project):
    return [(t.rule.partition("@")[0], t.verdict, t.from_state, t.to_state, t.actor)
            for t in led.transitions(f"{checks.PROJECT}{project}")]


def test_a_project_starts_at_its_blocks_stage_and_a_hand_edit_of_the_stage_moves_nothing(filled):
    row = filled.get(f"{checks.PROJECT}{APP}")
    assert (row.kind, row.state, row.data["start"]) == ("project", "business_as_usual", "business_as_usual")
    (t,) = [t for t in filled.transitions(row.id) if t.verdict != "ask"]     # beside it, the changed list's finding
    assert (t.rule, t.actor, t.actor_type, t.reason) == ("projects.started", "mandately", "bot",
                                                         "The watch read the block of App: it starts at business as "
                                                         "usual.")
    checks.note(Event("board", "issue.comment", at(50), "APP-1", PERSON,
                      {"project": APP, "outcomes_block": block(MORE, stage="retire")}, id="hand"), filled)
    assert checks.stage(APP, filled) == "business_as_usual" and \
        len([t for t in filled.transitions(row.id) if t.verdict != "ask"]) == 1


def test_the_right_persons_exit_word_moves_a_project_on_in_one_transition_and_the_block_says_it(pol, board):
    led, b = board
    b.blocks[SITE] = block(["Docs live"], stage="new development", zoom=None)
    project, word, move = projects.check_move(pol, led, ANN, SITE, "Live")
    assert (project, word, move) == (SITE, "live", ("new_development", "business_as_usual"))
    c = projects.say(led, ANN, "Ann", project, None, None, at=at(31.5), word=word, move=move)
    (_, site, _) = projects.read(pol, led, at(31.6))
    assert site["waiting"] == [c.view()] and site["stage"] == "new_development"          # not yet
    assert (c.view()["word"], c.view()["move"]) == ("live", ["new_development", "business_as_usual"])

    watch.run_once(pol, led, b, now=at(32))
    assert _rows(led, SITE) == [("projects.started", "record", None, "new_development", "mandately"),
                                ("projects.moved", "proceed", "new_development", "business_as_usual", ANN)]
    (t,) = [t for t in led.transitions(f"{checks.PROJECT}{SITE}") if t.rule.startswith("projects.moved")]
    assert (t.actor_type, t.at, t.event) == ("person", at(31.5), f"{projects.EVENT}{c.id}")
    assert t.reason == "Ann said `live` on the page: Site moves from new development to business as usual."
    assert checks.stage(SITE, led) == "business_as_usual" and _changes(led) == {}
    assert b.blocks[SITE] == "## Outcomes\nstage: business as usual\noutcome:\n- Docs live"
    assert led.marks(projects.TO_WRITE) == {} and led.marks(f"{checks.STAGE_MARK}{SITE}") == {
        f"{checks.STAGE_MARK}{SITE}": "business_as_usual"}
    (_, site, _) = projects.read(pol, led, at(32.1))
    assert [(m["rule"], m["to"], m["by"]) for m in site["moves"]] == [
        ("projects.started", "new_development", None), ("projects.moved", "business_as_usual", ANN)]
    assert site["waiting"] == [] and site["stage"] == "business_as_usual" and site["unwritten"] is None
    watch.run_once(pol, led, b, now=at(33))                         # once: the next pass records nothing again
    assert len(_rows(led, SITE)) == 2


def test_a_projects_start_and_a_persons_move_are_no_script_move(pol):
    led, b = SQLiteLedger(), Board()
    b.blocks[SITE] = block(["Docs live"], stage="new development", zoom=None)
    checks.note(Event("board", "issue.comment", at(0), "SITE-1", PERSON,
                      {"project": SITE, "outcomes_block": b.blocks[SITE]}), led)
    s = metrics.scripts(pol, led, at(-1), at(2))
    assert [r for r, *_ in _rows(led, SITE)] == ["projects.started"] and (s["script_moves"], s["by_script"]) == (0, {})

    project, word, move = projects.check_move(pol, led, ANN, SITE, "Live")
    projects.say(led, ANN, "Ann", project, None, None, at=at(0.5), word=word, move=move)
    watch.run_once(pol, led, b, start=at(-1), now=at(1))
    s = metrics.scripts(pol, led, at(-1), at(2))
    assert [r for r, *_ in _rows(led, SITE)] == ["projects.started", "projects.moved"]
    assert (s["script_moves"], s["by_script"]) == (0, {})


def test_a_move_is_recorded_while_the_boards_writes_are_off_and_the_block_takes_it_once_they_are_on(pol, board):
    led, b = board
    b.blocks[SITE] = block(["Docs live"], stage="new development", zoom=None)
    projects.say(led, ANN, "Ann", SITE, None, None, at=at(31.5), word="live",
                 move=("new_development", "business_as_usual"))
    b.writes = False
    watch.run_once(pol, led, b, now=at(32))
    assert checks.stage(SITE, led) == "business_as_usual" and [r[0] for r in _rows(led, SITE)][-1] == "projects.moved"
    assert b.blocks[SITE] == block(["Docs live"], stage="new development", zoom=None)      # the board waits
    assert projects.read(pol, led, at(32))[1]["unwritten"] == "business_as_usual"
    b.writes, b.refuse = True, "the board answered 500"
    assert watch.run_once(pol, led, b, now=at(33)).unfiled == ["Site: the stage from a move, the board answered 500"]
    b.refuse = None
    watch.run_once(pol, led, b, now=at(34))
    assert read_block(b.blocks[SITE]).stage == "business_as_usual" and led.marks(projects.TO_WRITE) == {}
    assert len(_rows(led, SITE)) == 2


@pytest.mark.parametrize("who, project, word, said", [
    (DAN, SITE, "live", f"For class D work, new development ends on the word of the owner, and you are not. {ANN} may "
                        "say it. Nothing was recorded."),
    ("agent-planner", SITE, "live", "agent-planner is an agent's account. Only a person moves a project on. Nothing "
                                    "was recorded."),
    (ANN, SITE, "retire", "`retire` does not end new development. Say `live`."),
    (ANN, OPS, "live", "Ops has no outcome list yet. Write its `## Outcomes` block on your board, and the watch reads "
                       "it on its next pass."),
    (ANN, "Lab", "live", "Mandately has not read a project named Lab on your board. Choose one from the list."),
    (ANN, "Old", "live", "Old is at retire, the last of your stages. Nothing follows it, so nothing was recorded."),
    (ANN, "Pilot", "live", "Pilot is at launch, and `launch` is not one of your stages, which are new development, "
                           "business as usual and retire. Nothing was recorded."),
])
def test_a_move_the_page_cannot_keep_is_refused_in_words_and_nothing_is_kept(pol, filled, who, project, word, said):
    for name, stage in (("Old", "retire"), ("Pilot", "launch")):
        checks.note(Event("board", "issue.comment", at(40), "X-1", PERSON,
                          {"project": name, "outcomes_block": block(["One"], stage=stage)}, id=name), filled)
    with pytest.raises(words.Refused) as e:
        projects.check_move(pol, filled, who, project, word)
    assert str(e.value) == said
    assert isinstance(e.value, words.NoRight) == (project == SITE and word == "live")
    assert _changes(filled) == {}


def test_a_second_move_waits_for_the_first_and_one_whose_person_lost_the_right_is_refused_on_the_ledger(pol, board):
    led, b = board
    projects.say(led, ANN, "Ann", *projects.check_move(pol, led, ANN, SITE, "live")[:1], None, None, at=at(31.5),
                 word="live", move=("new_development", "business_as_usual"))
    with pytest.raises(words.Refused, match="^A move of Site waits for the watch's next pass already"):
        projects.check_move(pol, led, ANN, SITE, "live")
    watch.run_once(dataclasses.replace(pol, owner=[], roles={}), led, b, now=at(32))
    assert checks.stage(SITE, led) == "new_development" and _changes(led) == {}
    (t,) = [t for t in led.transitions(f"{checks.PROJECT}{SITE}") if t.rule.startswith("projects.moved")]
    assert (t.verdict, t.actor, t.to_state) == ("refuse", ANN, "new_development")
    assert t.reason == ("Ann said `live` on the page to move Site on, and for class D work new development ends on the "
                        "word of the owner, so it stays where it is.")


def test_the_class_a_stage_is_read_at_is_the_projects_open_requests_highest(pol, filled):
    assert projects.class_of(SITE, pol, filled) == "D" and projects.class_of("Nowhere", pol, filled) == "A"
    row = filled.get("board:SITE-1")
    filled.put(dataclasses.replace(row, impact="B"))
    assert projects.class_of(SITE, pol, filled) == "B"


def test_a_block_still_headed_initiative_reads_the_same_and_is_named_until_it_is_renamed(filled):
    old = block(["Docs live"], stage="new development", zoom=None).replace("## Outcomes", "## Initiative")
    e = Event("board", "issue.comment", at(50), "SITE-1", PERSON, {"project": SITE, "initiative_block": old}, id="o1")
    checks.note(e, filled)                                  # the event key of a connection from before STK-3055 too
    assert checks.outcome_list(SITE, filled) == ["Docs live"] and checks.old_heading(filled) == [SITE]
    checks.note(Event("board", "issue.comment", at(51), "SITE-1", PERSON,
                      {"project": SITE, "outcomes_block": old.replace("## Initiative", "## Outcomes")}, id="o2"),
                filled)
    assert checks.old_heading(filled) == []


# --- how long a project may stay at a stage, and each stage's evidence (STK-3108) ----------------------------------------
def test_at_the_last_stage_an_item_no_done_issue_serves_reads_dropped_by_the_move_and_flags_nothing(pol, board):
    led, b = board
    (app, site, _) = projects.read(pol, led, at(31.4))
    assert (app["flagged"], site["flagged"], [i["state"] for i in site["items"]]) == (1, 1, ["no path"])
    # a stage before the last with no `exit` is a dead end (playbooks `stuck`), not the end: it drops nothing
    first, *rest = pol.playbooks.projects
    dead = dataclasses.replace(pol, playbooks=dataclasses.replace(pol.playbooks, projects=(
        dataclasses.replace(first, exit=(), who=None), *rest)))
    assert dead.playbooks.stuck(first.name)
    assert [i["state"] for i in projects.read(dead, led, at(31.4))[1]["items"]] == ["no path"]
    for project, word, h in ((SITE, "live", 31.5), (SITE, "retire", 32.5), (APP, "retire", 33.5)):
        p, w, m = projects.check_move(pol, led, ANN, project, word)
        projects.say(led, ANN, "Ann", p, None, None, at=at(h), word=w, move=m)
        watch.run_once(pol, led, b, now=at(h + 0.5))
    (app, site, _) = projects.read(pol, led, at(34.5))
    assert (site["stage"], [i["state"] for i in site["items"]], site["flagged"]) == ("retire", ["dropped"], 0)
    assert [(i["text"], i["state"]) for i in app["items"]] == [(LIST[0], "true"), (LIST[1], "dropped")]
    assert app["flagged"] == 0
    line = outcomes.outcome_items(pol, led, at(0), at(34.5), outcomes.Scope(SITE, True), at(34.5))
    assert line["value"]["items"][0]["by"] == ("Ann said `retire` on the page: Site moves from business as usual to "
                                               "retire.")
    assert "by" not in outcomes.outcome_items(pol, led, at(0), at(34.5), outcomes.Scope(APP, True),
                                              at(34.5))["value"]["items"][0]


class Filing(Board):
    """A board that files an issue for an ask of Mandately's own, as a key's rotation does (evidence.rotation)."""
    capabilities = Board.capabilities | frozenset({"issues"})

    def __init__(self) -> None:
        super().__init__()
        self.filed: list[tuple[str, str]] = []

    def file_issue(self, title, description, *_, **__):
        self.filed.append((title, description))
        return f"ASK-{len(self.filed)}"


def _staying(pol, **days):
    """The rules with each named stage's `stay`, in days."""
    return dataclasses.replace(pol, playbooks=dataclasses.replace(pol.playbooks, projects=tuple(
        dataclasses.replace(st, stay=days.get(st.name, st.stay)) for st in pol.playbooks.projects)))


def _stayed(led, project):
    return [t for t in led.transitions(f"{checks.PROJECT}{project}") if t.rule.startswith(projects.STAYED)]


def test_a_project_past_its_stages_stay_asks_whose_word_ends_it_once_and_again_only_after_it_moves_on(pol):
    led, b = SQLiteLedger(), Filing()
    b.blocks[SITE] = block(["Docs live"], stage="new development", zoom=None)
    b.held = fill(SQLiteLedger(), pol).held
    two = dataclasses.replace(_staying(pol, new_development=2), ask_metadata={})   # asks on work as comments: the
    #                                                             stay's own issue is the only one filed (STK-3354)
    b.writes = False                                            # the watch week: recorded, never posted
    for h in (0.6, 2, 5, 31):
        watch.run_once(two, led, b, start=at(-60) if h == 0.6 else None, now=at(h))
    assert projects.overstayed(two, led, at(48)) == [] and _stayed(led, SITE) == []
    assert projects.entered(SITE, led) == at(0.5)
    watch.run_once(two, led, b, now=at(49))
    assert projects.overstayed(two, led, at(49)) == [{"project": SITE, "stage": "new_development", "since": at(0.5),
                                                       "days": 2, "stay": 2}]
    (t,) = _stayed(led, SITE)
    assert (t.verdict, t.actor, t.from_state, t.to_state) == ("ask", "mandately", "new_development", "new_development")
    assert t.reason == ("Site has been at new development for 2 days, and your rules let a project stay 2 days. The "
                        "owner is asked to move it on.")
    assert b.filed == [] and b.posted == []

    b.writes = True
    watch.run_once(two, led, b, now=at(50))
    (filed,) = b.filed
    assert filed[0] == "Site has been at new development for 2 days"
    (ref, text), = [(r, x) for r, x in b.posted if r == "ASK-1"]
    assert text.startswith("ASK (go): Site has been at new development for 2 days. Your rules let a project stay 2 "
                           "days.\n"
                           "For class D work, new development asks the owner once a project stays longer "
                           "(projects.stay@")
    assert "- say `live` on the Projects page: Site moves on to business as usual, and this ask closes (recommended)" \
        in text and "- `go`: Site stays at new development, and this ask closes" in text
    (ask,) = [r for r in led.rows(kind="ask") if "board:ASK-1" in r.refs]
    assert (ask.state, ask.data["who"], ask.data["needs"]) == ("open", [ANN], "owner")
    for h in (51, 52):                                          # once: never again on a later pass
        watch.run_once(two, led, b, now=at(h))
    assert len(b.filed) == 1 and len(_stayed(led, SITE)) == 1 and sum(r == "ASK-1" for r, _ in b.posted) == 1

    projects.say(led, ANN, "Ann", SITE, None, None, at=at(53), word="live", move=("new_development", "business_as_usual"))
    watch.run_once(two, led, b, now=at(54))                     # moved on: the ask closes, and nothing asks yet
    assert checks.stage(SITE, led) == "business_as_usual" and led.get(ask.id).state == "moved"
    assert projects.entered(SITE, led) == at(53) and len(b.filed) == 1

    one = dataclasses.replace(_staying(pol, new_development=2, business_as_usual=1), ask_metadata={})
    watch.run_once(one, led, b, now=at(76))                    # App, there since its start, is past it; Site, 23 hours
    assert [f[0] for f in b.filed] == ["Site has been at new development for 2 days",
                                       "App has been at business as usual for 3 days"]
    assert len(_stayed(led, SITE)) == 1 and len(_stayed(led, APP)) == 1
    watch.run_once(one, led, b, now=at(78))                    # Site past the next stage's stay: asked anew, once
    assert [t.reason.split(",")[0] for t in _stayed(led, SITE)] == ["Site has been at new development for 2 days",
                                                                    "Site has been at business as usual for 1 day"]
    assert b.filed[2][0] == "Site has been at business as usual for 1 day"
    watch.run_once(one, led, b, now=at(79))
    assert len(b.filed) == 3 and len(_stayed(led, SITE)) == 2 and len(_stayed(led, APP)) == 1
    assert projects.overstayed(pol, led, at(400)) == []         # the rules as both packs ship them: no stay, no ask


def test_each_stages_evidence_reads_the_recorded_moves_over_the_window(pol, board):
    led, b = board
    b.blocks[SITE] = block(["Docs live"], stage="new development", zoom=None)
    projects.say(led, ANN, "Ann", SITE, None, None, at=at(31.5), word="live",
                 move=("new_development", "business_as_usual"))
    watch.run_once(pol, led, b, now=at(32))
    projects.say(led, DAN, "Dan", SITE, None, None, at=at(32.5), word="retire", move=("business_as_usual", "retire"))
    watch.run_once(pol, led, b, now=at(33))                     # refused: Dan's word moves nothing
    assert metrics.stays(led) == {
        APP: [{"stage": "business_as_usual", "since": at(0), "until": None, "came_from": None}],
        SITE: [{"stage": "new_development", "since": at(0.5), "until": at(31.5), "came_from": None},
               {"stage": "business_as_usual", "since": at(31.5), "until": None, "came_from": "new_development"}]}
    ev = metrics.stages(pol, led, at(-1), at(40))
    assert {k: {n: v for n, v in e.items() if n not in ("since", "until")} for k, e in ev.items()} == {
        "new_development": {"projects": 1, "median_days": 1.3, "stays_n": 1, "back": 0},
        "business_as_usual": {"projects": 2, "median_days": None, "stays_n": 0, "back": 0},
        "retire": {"projects": 0, "median_days": None, "stays_n": 0, "back": 0}}
    assert metrics.stages(pol, led, at(32), at(40))["new_development"] == {
        "since": at(32).isoformat(), "until": at(40).isoformat(), "projects": 0, "median_days": None, "stays_n": 0,
        "back": 0}                                              # the stay ended before the window
    # a move back from the next stage, which no word makes yet, counts where it lands
    row = led.get(f"{checks.PROJECT}{SITE}")
    led.record(dataclasses.replace(next(t for t in led.transitions(row.id) if t.rule.startswith(projects.MOVED)),
                                   at=at(35), from_state="business_as_usual", to_state="new_development", event="back"))
    ev = metrics.stages(pol, led, at(-1), at(40))
    assert (ev["new_development"]["back"], ev["business_as_usual"]["median_days"]) == (1, 0.1)


# --- the page's API ------------------------------------------------------------------------------------------------------
@pytest.fixture
def stack(repo, tmp_path, multica, pol):  # noqa: F811 - the stack the page tests start
    """The page as `mand page` serves it, over the ledger the watch filled."""
    state = tmp_path / "state"
    state.mkdir()
    led = SQLiteLedger(state / "ledger.db")
    fill(led, pol)
    led.db.close()
    srv = admin.serve_team(repo, state / "ui-rules", "127.0.0.1:0", {**ENV, "MULTICA_SERVER_URL": multica.url},
                           announce=lambda _: None, ledger=lambda: SQLiteLedger(state / "ledger.db"))
    srv.ledger = state / "ledger.db"
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv
    srv.shutdown()
    srv.server_close()


def test_the_page_reads_the_projects_signed_in(stack, repo):  # noqa: F811
    assert call(stack, "GET", "/api/projects")[0] == 401
    h, _ = sign_in(stack, "tok-cara")                                     # read-only people read them too
    status, _, data = call(stack, "GET", "/api/projects", headers=h)
    assert status == 200 and data["read"] is True
    assert [p["name"] for p in data["projects"]] == [APP, SITE, OPS]
    assert [s["name"] for s in data["stages"]] == ["new_development", "business_as_usual", "retire"]
    assert data["stages"][0] == {"name": "new_development", "exit": ["live"], "who": dict.fromkeys("ABCDE", "owner"),
                                 "turns_on": [], "stay": None, "milestones": [], "next": "business_as_usual"}
    assert data["stages"][2]["exit"] == [] and data["stages"][2]["next"] is None
    assert data["at_stage"] == {"new_development": 1, "business_as_usual": 1, "retire": 0}
    assert {k: (e["projects"], e["median_days"], e["back"]) for k, e in data["evidence"].items()} == {
        "new_development": (1, None, 0), "business_as_usual": (1, None, 0), "retire": (0, None, 0)}
    app = data["projects"][0]
    assert [(m["rule"], m["to"]) for m in app["moves"]] == [("projects.started", "business_as_usual")]
    assert app["move"] == {"words": ["retire"], "from": "business_as_usual", "to": "retire", "class": "D",
                           "who": "owner", "may": False, "holders": ["ann@wexby.test"],
                           "why": "For class D work, business as usual ends on the word of the owner, and you are "
                                  "not. ann@wexby.test may say it."}
    laptop = admin.serve(repo, 0, token="t0ken", announce=lambda _: None)    # mand admin: no ledger
    threading.Thread(target=laptop.serve_forever, daemon=True).start()
    try:
        got = call(laptop, "GET", "/api/projects", headers={"X-Mand-Token": "t0ken"})[2]
        assert {**got, "stages": [s["name"] for s in got["stages"]]} == {
            "read": False, "projects": [], "at_stage": {}, "evidence": {},
            "stages": ["new_development", "business_as_usual", "retire"],
            "change": {"may": False, "why": ""}}
    finally:
        laptop.shutdown()
        laptop.server_close()


def test_a_project_and_each_of_its_sections_is_its_own_read_of_the_one_kept(stack, repo):  # noqa: F811
    """STK-5472: Projects' one stored read served in parts: the list without each project's matrices and changes (one
    project's matrices were 1,721 KB of the stack's 1,818), a project's page with its fields at the top (so it fills
    from the list's row), and its Progress and Changes each a read of their own; a name no project has is refused."""
    h, _ = sign_in(stack, "tok-ann")
    whole = call(stack, "GET", "/api/projects", headers=h)[2]
    assert not {"matrices", "changes", "graph"} & {k for p in whole["projects"] for k in p}
    status, _, app = call(stack, "GET", "/api/project?name=" + APP.replace(" ", "+"), headers=h)
    listed = next(p for p in whole["projects"] if p["name"] == APP)
    assert status == 200 and not {"matrices", "graph"} & set(app) and app["changes"] is not None and app["as_of"] == whole["as_of"]
    assert {k: app[k] for k in listed} == listed and app["change"] == whole["change"] and app["stages"] == whole["stages"]
    progress = call(stack, "GET", "/api/project-progress?name=" + APP.replace(" ", "+"), headers=h)[2]
    assert set(progress) - {"read", "at_stage", "evidence", "stages", "change", "rules", "currency", "as_of",
                            "reading"} == {"name", "burnup", "findings", "items", "flagged", "matrices", "listed",
                                           "milestones", "graph", "stage", "stage_name"}
    changes = call(stack, "GET", "/api/project-changes?name=" + APP.replace(" ", "+"), headers=h)[2]
    assert changes["changes"] == app["changes"] and "items" not in changes
    status, _, none = call(stack, "GET", "/api/project?name=Nowhere", headers=h)
    assert status == 200 and none["missing"] == ("Mandately reads no project named Nowhere on your board yet. Open "
                                                 "Projects to choose one.") and "items" not in none


def test_the_page_keeps_a_change_as_the_signed_in_person_and_refuses_one_without_the_right(stack, repo):  # noqa: F811
    h, _ = sign_in(stack, "tok-ann")                                      # the owner holds release
    assert call(stack, "GET", "/api/projects", headers=h)[2]["change"] == {"may": True, "why": ""}
    status, _, data = call(stack, "POST", "/api/project", {"project": APP, "outcomes": NEW, "zoom": "C"}, headers=h)
    assert status == 200 and (data["project"], data["outcomes"], data["zoom"], data["by"], data["name"]) == (
        APP, NEW, ["C"], "ann@wexby.test", "Ann Smith")
    status, _, data = call(stack, "POST", "/api/project", {"project": APP, "outcomes": ["One", "One"]}, headers=h)
    assert (status, data["error"]) == (400, "`One` is on the list twice. Keep one.")
    cara, _ = sign_in(stack, "tok-cara")                                 # named nowhere in people.yml
    why = ("Changing a project's outcome list or zoom needs `release` in people.yml, and you hold none. ann@wexby.test "
           "and bo may change it.")
    # the screen names Ann, who signed in, by name (cli/projects.py `renamed`); the refusal keeps the rule's ids
    assert call(stack, "GET", "/api/projects", headers=cara)[2]["change"] == {
        "may": False, "why": why.replace("ann@wexby.test", "Ann Smith")}
    status, _, data = call(stack, "POST", "/api/project", {"project": APP, "zoom": "B"}, headers=cara)
    assert (status, data["error"]) == (403, f"{why} Nothing was recorded.")
    (app, *_) = call(stack, "GET", "/api/projects", headers=h)[2]["projects"]
    assert [(w["by"], w["outcomes"], w["zoom"]) for w in app["waiting"]] == [("Ann Smith", NEW, ["C"])]
    led = SQLiteLedger(stack.ledger)
    try:
        assert [c.actor for _, c in projects.waiting(led)] == ["ann@wexby.test"]          # Cara's kept nothing
    finally:
        led.db.close()
    laptop = admin.serve(repo, 0, token="t0ken", announce=lambda _: None)
    threading.Thread(target=laptop.serve_forever, daemon=True).start()
    try:
        status, _, data = call(laptop, "POST", "/api/project", {"project": APP, "zoom": "C"},
                               headers={"X-Mand-Token": "t0ken"})
        assert status == 403 and data["error"].startswith("A project's outcome list, zoom and stage are changed on "
                                                          "your stack")
    finally:
        laptop.shutdown()
        laptop.server_close()


def test_the_page_keeps_a_move_as_the_signed_in_person_and_refuses_one_that_is_not_theirs(stack):
    """STK-3055: POST /api/project {project, word}: the owner's exit word is kept on the ledger as them, and the next
    pass moves the project; anyone else's is refused, naming whose word it is."""
    h, _ = sign_in(stack, "tok-ann")
    (_, site, _) = call(stack, "GET", "/api/projects", headers=h)[2]["projects"]
    assert site["move"] == {"words": ["live"], "from": "new_development", "to": "business_as_usual", "class": "D",
                            "who": "owner", "may": True, "why": "", "holders": ["Ann Smith"]}
    status, _, data = call(stack, "POST", "/api/project", {"project": SITE, "word": "retire"}, headers=h)
    assert (status, data["error"]) == (400, "`retire` does not end new development. Say `live`.")
    cara, _ = sign_in(stack, "tok-cara")
    status, _, data = call(stack, "POST", "/api/project", {"project": SITE, "word": "live"}, headers=cara)
    assert (status, data["error"]) == (403, "For class D work, new development ends on the word of the owner, and you "
                                            "are not. ann@wexby.test may say it. Nothing was recorded.")
    status, _, data = call(stack, "POST", "/api/project", {"project": SITE, "word": "live"}, headers=h)
    assert status == 200 and (data["project"], data["word"], data["move"], data["by"]) == (
        SITE, "live", ["new_development", "business_as_usual"], "ann@wexby.test")
    (_, site, _) = call(stack, "GET", "/api/projects", headers=h)[2]["projects"]
    assert [w["word"] for w in site["waiting"]] == ["live"] and site["stage"] == "new_development"


# --- the screens, every control fired -------------------------------------------------------------------------------------
def _tab(page, tab: str) -> None:
    """A project's page on one of its tabs, opened by its address (`?tab=`), as a link to it would."""
    at, _, own = page.url.partition("#")                                 # mand admin's token stays in the fragment
    page.goto(at.split("?")[0] + f"?tab={tab}" + (f"#{own}" if own else ""))
    page.wait_for_selector(f"[data-panel='{tab}'] [data-shown-project]")


@pytest.mark.parametrize("width", [1280, 390])
def test_projects_shows_each_project_its_stage_its_items_and_the_checks(stack, browser, width):
    page = _signed_in(stack, browser, width)
    try:
        _view(page, "area:projects")
        assert page.locator(".studio h1").inner_text() == "What we are working towards"
        page.wait_for_selector("[data-project]")
        # grouped by stage in the rules' order, the project with no list in a group of its own, folded
        assert page.locator("[data-project]").evaluate_all("els => els.map((e) => e.dataset.project)") == [SITE, APP, OPS]
        assert page.locator(".side [data-view='area:projects'] .count").inner_text() == "2"    # the projects with a list
        assert page.locator("[data-in-work]").inner_text() == "2 in work"
        app = page.locator(f"[data-stage=business_as_usual] [data-project='{APP}']")
        assert app.locator("[data-sub]").inner_text() == "1 of 2 outcome items done"
        assert app.locator("[data-flag]").inner_text() == "1 item has no path"
        app.locator("a[data-go-project]").click()                     # its own page, at its address, under Projects
        detail = page.locator(f"[data-shown-project='{APP}']")
        detail.wait_for()
        assert page.evaluate("location.pathname") == f"/projects/{APP}"
        assert page.locator(".side [data-view='area:projects']").get_attribute("aria-current") == "page"
        assert page.locator(".studio h1").inner_text() == APP
        # a request opens beside the project's page (STK-5472), its own page and the board one press on from there
        assert page.locator("[data-main] [data-fact=requests] a[data-beside-open=APP-1]").get_attribute("href") == \
            f"/projects/{APP}?open=APP-1"
        assert page.locator("[data-item-actions] a[data-out=projects]").get_attribute("href") == \
            "https://multica.example/wexby/projects"                  # the page's action, in its header

        # the stages: the team's path, Now on the project's own; choosing another says what it turns on
        stages = page.get_by_role("tablist", name="The project's stages")
        assert stages.locator(".pstep-n").all_inner_texts() == ["New development", "Business as usual", "Retire"]
        assert stages.locator(".pstep.on .pstep-k").inner_text().lower() == "now"
        assert page.locator("[data-stage-says]").inner_text() == (
            "Business as usual, where it is now: it turns on check and switch on in every piece of work of a project at this stage.")
        stages.locator(".pstep", has_text="New development").click()
        assert page.locator("[data-stage-says]").inner_text() == (
            "New development: it turns on no optional phase, so the work follows its playbook as written.")
        move = page.locator("[data-fact=moves-on] [data-move-ask=retire]")      # STK-3055: the owner's word moves it on
        assert move.inner_text() == "Move to Retire" and move.is_enabled()
        assert page.locator("[data-fact=stage] .nb, [data-fact=moves-on] .nb").count() == 0

        # the outcome list: each item under where it stands, then, opened, who serves it and where its issues are in
        # their phases
        items = page.locator("[data-outcomes] [data-item]")
        assert items.evaluate_all("els => els.map((e) => e.dataset.state)") == ["no path", "true"]
        assert [h.inner_text().split("\n")[0] for h in page.locator("[data-item-group] h3").all()] == ["No path", "Done"]
        second, first = items.nth(0), items.nth(1)
        for row in (second, first):
            row.locator(".orow-chev").click()
        assert first.locator("[data-side]").inner_text() == "1 issue" and first.locator("a[data-beside-open=APP-2]").count() == 1
        assert first.locator("[data-phases=change]").inner_text() == (
            "Change playbook: release done, plan done, build done, review done, merge done and follow ups done. "
            "Off at this stage: design.")
        assert first.locator("[data-phase=design]").get_attribute("class") == "off"            # optional, off at this stage
        assert second.locator("[data-phases=change]").inner_text() == (
            "Change playbook: release done and plan done; now build; then review, merge and follow ups. "
            "Off at this stage: design.")
        assert second.locator("[data-phase-state=now]").inner_text() == "build"
        assert page.locator("[data-item-group='no path'] [data-item]").count() == 1
        assert "APP-3 waits, and it names no owner and no day it should pass." in second.inner_text()
        assert page.locator("[data-outcomes] [data-not-built], [data-outcomes] .nb").count() == 0
        assert page.locator("[data-outcomes] [data-edit=outcomes]").is_enabled()

        # the checks (Progress), the zoom (Settings), the changes (Changes): each a section, its own address (STK-5472),
        # so Back walks back through them, then leaves the project
        for tab in ("progress", "settings", "changes"):
            page.locator(f"[data-tab={tab}]").click()
            page.wait_for_selector(f"[data-panel={tab}] [data-shown-project='{APP}']")
            assert page.evaluate("location.search") == f"?tab={tab}"
            if tab == "progress":
                checks_ = {c.get_attribute("data-plan-check"): c.inner_text() for c in page.locator("[data-plan-check]").all()}
                assert checks_ == {"serves_outcome": "Work that serves no outcome: 1 issue: APP-1",
                                   "live_path": "Every outcome item has a path: 1 of 2",
                                   "build_waits_on_building": "Building waits only on building: 1 issue: APP-3"}
            elif tab == "settings":
                assert page.locator("[data-zoom=plan] .say").inner_text() == (
                    "Zoom on plan: you read every item at that phase. A zoom never asks and never changes who decides.")
                assert page.locator("[data-zoom] [data-edit=zoom]").is_enabled()
            else:
                assert page.locator("[data-changes] [data-change='outcomes.changed'] .s-row-t").inner_text() == \
                    "The list changed on the board"

        # Site: its one item has no path; Ops has no list, and says how to give it one: Back to the list, then each
        for tab in ("settings", "progress", "overview"):              # back through the sections it opened
            page.go_back()
            page.wait_for_selector(f"[data-panel={tab}] [data-shown-project='{APP}']")
        page.go_back()                                                # back to the list
        page.wait_for_selector("[data-main][data-shown='area:projects'] [data-project]")
        page.locator(f"[data-project='{SITE}'] a[data-go-project]").click()
        page.wait_for_selector(f"[data-shown-project='{SITE}']")
        assert page.locator("[data-item]").evaluate_all("els => els.map((e) => e.dataset.state)") == ["no path"]
        assert page.locator("[data-list-asks]").count() == 0
        page.go_back()
        page.wait_for_selector("[data-main][data-shown='area:projects'] [data-project]")
        page.locator("[data-group=no-list] .grp-h").click()            # its group starts folded
        page.locator(f"[data-project='{OPS}'] a[data-go-project]").click()
        page.wait_for_selector(f"[data-shown-project='{OPS}'] [data-no-list]")
        assert page.locator("[data-no-list] a").get_attribute("href") == (
            "https://mandately.dev/reference/rules/playbooks#projects-on-your-board")
        assert page.evaluate("document.documentElement.scrollWidth") <= width and page.errors == []
    finally:
        page.close()


@pytest.mark.parametrize("width", [1280, 390])
def test_the_list_says_its_numbers_groups_by_stage_and_opens_a_row_in_place(stack, browser, width):
    """The list as the project boards draw it: a line of numbers on top, then a row per project in a group per stage,
    in the rules' order, each saying how many of its items are done; the projects with no list in a group of their own,
    folded until opened. A row's chevron opens its graph and this week's numbers in place, with links to its page and to
    its numbers in Reports, at both widths with no sideways scroll."""
    page = _signed_in(stack, browser, width)
    try:
        _view(page, "area:projects")
        page.wait_for_selector("[data-project]")
        assert " ".join(page.locator("[data-line]").inner_text().split()) == (
            "3 projects, 2 in work. 1 of 3 outcome items done, 2 with no path. "
            "No agent run has finished this week so far.")
        groups = page.locator("[data-scope=projects][data-group]")
        assert [(g.get_attribute("data-group"), g.locator(".grp-h").inner_text().casefold().split("\n"),    # the kit
                 g.locator(".grp-h").get_attribute("aria-expanded")) for g in groups.all()] == [      # draws a name in any case
            ("new_development", ["new development", "1", "0 of 1 item done"], "true"),
            ("business_as_usual", ["business as usual", "1", "1 of 2 items done"], "true"),
            ("no-list", ["no outcome list", "1"], "false")]
        assert page.locator(f"[data-project='{OPS}']").is_visible() is False        # folded until its group opens
        page.locator("[data-group=no-list] .grp-h").click()
        assert page.locator(f"[data-project='{OPS}'] [data-sub]").inner_text() == "No outcome list yet"

        app = page.locator(f"[data-project='{APP}']")
        assert app.locator("[data-opened]").count() == 0
        app.locator(".orow-chev").click()                                  # the chevron opens it in place
        opened = app.locator(f"[data-opened='{APP}']")
        opened.wait_for()
        assert page.evaluate("location.pathname") == "/projects"            # still on the list
        assert opened.locator("[data-burnup-row] li, svg").count() >= 1
        assert {k: opened.locator(f"[data-stat='{k}']").inner_text() for k in (
            "Agent runs", "On its outcome items", "Open issues")} == {
            "Agent runs": "None", "On its outcome items": "No runs", "Open issues": "2"}
        assert opened.locator("[data-opened-item]").evaluate_all("els => els.map((e) => e.dataset.openedItem)") == [
            "no path", "true"]
        assert opened.locator(f"[data-open-project='{APP}']").get_attribute("href") == f"/projects/{APP}"
        assert opened.locator(f"[data-reports-of='{APP}']").get_attribute("href") == f"/reports?by=project%3A{APP}"
        app.locator(".orow-chev").click()                                  # and closes it again
        assert app.locator("[data-opened]").count() == 0
        assert page.evaluate("document.documentElement.scrollWidth") <= width and page.errors == []
    finally:
        page.close()


def test_a_changed_list_waits_for_a_word_given_in_place_and_kept_as_the_person(stack, browser):
    page = _signed_in(stack, browser)
    try:
        _view(page, f"area:projects:{APP}")
        asks = page.locator("[data-list-asks]")
        asks.wait_for()
        assert asks.locator(".s-row-t").inner_text().startswith(f"The outcome list of {APP} changed.")
        release = asks.locator("[data-word=release]")
        release.get_by_role("button", name="release").click()
        assert release.locator(".q").inner_text() == (
            "Say release on APP-1? The new list is the one later plans for APP-1 are checked against.")
        release.get_by_role("button", name="Cancel").click()                    # Cancel says nothing
        release.get_by_role("button", name="release").click()
        release.locator(".confirm").get_by_role("button", name="release").click()
        assert word_said(page, release).startswith("You said release on APP-1 at ")
        led = SQLiteLedger(stack.ledger)
        try:
            (w,) = [x for x in words.trail(led, datetime.now(timezone.utc)) if x["from"] == "ui"]
            assert (w["word"], w["issue"], w["waiting"]) == ("release", "APP-1", True)
        finally:
            led.db.close()
        assert page.errors == []
    finally:
        page.close()


@pytest.mark.parametrize("width", [1280, 390])
def test_a_person_changes_the_outcome_list_and_the_zoom_from_the_page_as_their_word(stack, browser, width):
    page = _signed_in(stack, browser, width)
    try:
        _view(page, f"area:projects:{APP}")
        page.wait_for_selector(f"[data-shown-project='{APP}']")
        # the list: reword, add, reorder and remove, then the confirmation; Cancel first keeps nothing
        page.get_by_role("button", name="Change the outcome list").click()
        edit = page.locator("[data-list-edit]")
        assert edit.locator("input").evaluate_all("els => els.map((e) => e.value)") == MORE
        edit.get_by_role("button", name="Cancel").click()
        assert page.locator("[data-list-edit]").count() == 0
        page.get_by_role("button", name="Change the outcome list").click()
        edit.get_by_label("Outcome item 3").fill("Docs ready")
        edit.get_by_role("button", name="Add an item").click()
        edit.get_by_label("Outcome item 4").fill("Store listing ready")
        edit.get_by_role("button", name="Move item 2 up").click()
        edit.get_by_role("button", name="Remove item 4").click()
        edit.get_by_role("button", name="Remove item 3").click()
        edit.get_by_role("button", name="Add an item").click()
        edit.get_by_label("Outcome item 3").fill("Docs ready")
        assert edit.locator("input").evaluate_all("els => els.map((e) => e.value)") == NEW
        assert "null" not in edit.inner_text()
        assert edit.locator(".q").inner_text() == (f"Change the outcome list of {APP}? It is recorded as your word. "
                                                   "Mandately writes it on your board on its next pass.")
        edit.get_by_role("button", name="Change the list").click()
        said = page.locator(".toast", has_text="You changed the outcome list at ").first   # said by its toast, as a word's
        said.wait_for()
        assert "Mandately writes it on your board on its next pass." in said.inner_text()
        page.locator("[data-list-edit]").wait_for(state="detached")              # the editor closes: the list's new state
        page.wait_for_selector("[data-change-waits=outcomes]")
        waits = page.locator("[data-change-waits=outcomes]").inner_text()
        assert waits.startswith("Ann Smith changed the outcome list at ")

        # the zoom, on the project's Settings tab: one class
        _tab(page, "settings")
        page.get_by_role("button", name="Set the zoom").click()
        zedit = page.locator("[data-zoom-edit]")
        zedit.get_by_label("Zoom", exact=True).select_option("class")
        zedit.get_by_label("Class", exact=True).select_option("B")
        assert "null" not in zedit.inner_text()
        assert zedit.locator(".q").inner_text() == (f"Set the zoom of {APP} to class B? It is recorded as your word. "
                                                    "Mandately writes it on your board on its next pass.")
        zedit.get_by_role("button", name="Set the zoom").click()
        said = page.locator(".toast", has_text="You set the zoom at ").first
        said.wait_for()
        assert "Mandately writes it on your board on its next pass." in said.inner_text()
        page.locator("[data-zoom-edit]").wait_for(state="detached")
        page.wait_for_selector("[data-change-waits=zoom]")
        led = SQLiteLedger(stack.ledger)
        try:
            assert [(c.actor, c.outcomes, c.zoom) for _, c in projects.waiting(led)] == [
                ("ann@wexby.test", tuple(NEW), None), ("ann@wexby.test", None, ("B",))]
        finally:
            led.db.close()
        assert page.evaluate("document.documentElement.scrollWidth") <= width and page.errors == []
    finally:
        page.close()


def test_the_stage_box_names_whose_word_ends_a_stage_whole_by_name_or_by_full_id(stack, browser):
    """Projects' stage box says whose word ends each stage after the project's own: a person who signed in by the name
    Multica gave, whole ("Ann Smith", never "Ann"), and one who has not by their full people.yml id, never cut at the @
    (STK-3905: it read "retire: ann")."""
    for token, owner in (("tok-cara", "ann@wexby.test"), ("tok-ann", "Ann Smith")):     # Ann not signed in, then in
        page = browser.new_page(viewport={"width": 1280, "height": 900})
        try:
            page.goto(stack.url)
            page.fill("#mand-token", token)
            page.click("button[type=submit]")
            page.wait_for_selector("[data-main][data-shown] .studio h1")
            _view(page, f"area:projects:{SITE}")                              # at new development: two stages ahead
            page.wait_for_selector(f"[data-shown-project='{SITE}']")
            stages = page.get_by_role("tablist", name="The project's stages")
            assert stages.locator(".pstep-s").all_inner_texts()[1:] == [f"retire: {owner}", "the end"]
        finally:
            page.close()


def test_a_person_without_release_sees_both_controls_switched_off_with_who_may(stack, browser):
    page = browser.new_page(viewport={"width": 1280, "height": 900})
    try:
        page.goto(stack.url)
        page.fill("#mand-token", "tok-cara")
        page.click("button[type=submit]")
        page.wait_for_selector("[data-main][data-shown] .studio h1")
        _view(page, f"area:projects:{APP}")
        page.wait_for_selector(f"[data-shown-project='{APP}']")
        for what, label in (("outcomes", "Change the outcome list"), ("zoom", "Set the zoom")):
            if what == "zoom":
                _tab(page, "settings")                                   # the zoom is on the project's Settings tab
            assert page.get_by_role("button", name=label).is_disabled()
            assert page.locator(f"#pj-why-{what}").inner_text().endswith("ann@wexby.test and bo may change it.")
    finally:
        page.close()


def test_a_move_is_said_in_place_as_the_persons_word_and_one_without_the_right_is_switched_off(stack, browser):
    """STK-3055, the UI5 pattern: Move to the next stage, then the word and its confirmation in one place, then the
    recorded state; kept on the ledger as the person. Someone whose word it is not sees why."""
    page = _signed_in(stack, browser)
    try:
        _view(page, f"area:projects:{SITE}")
        page.wait_for_selector(f"[data-shown-project='{SITE}']")
        ask = page.locator("[data-move-ask=business_as_usual]")
        assert ask.inner_text() == "Move to Business as usual"
        ask.click()
        q = page.locator("[data-move-edit] .q")
        assert q.inner_text() == ("Say live to move Site from New development to Business as usual? It is recorded as "
                                  "your word. Mandately records the move on its next pass.")
        page.locator("[data-move-edit]").get_by_role("button", name="Cancel").click()          # Cancel says nothing
        page.locator("[data-move-ask=business_as_usual]").click()
        page.locator("[data-move-edit] [data-say=live]").click()
        said = page.locator(".toast", has_text="You said live at ").first           # said by its toast, as a word's
        said.wait_for()
        assert "Mandately records the move on its next pass." in said.inner_text()
        assert page.locator("[data-move-ask=business_as_usual]").is_disabled()       # the button off at once
        led = SQLiteLedger(stack.ledger)
        try:
            (c,) = [c for _, c in projects.waiting(led)]
            assert (c.project, c.word, c.move, c.actor) == (SITE, "live", ("new_development", "business_as_usual"),
                                                            "ann@wexby.test")
        finally:
            led.db.close()
        page.locator("[data-move-waits=live]").wait_for()                         # then the read: it waits
        assert page.locator("[data-move-ask=business_as_usual]").is_disabled()               # one move at a time
        assert page.errors == []
    finally:
        page.close()
    cara = browser.new_page(viewport={"width": 1280, "height": 900})
    try:
        cara.goto(stack.url)
        cara.fill("#mand-token", "tok-cara")
        cara.click("button[type=submit]")
        cara.wait_for_selector("[data-main][data-shown] .studio h1")
        _view(cara, f"area:projects:{APP}")
        cara.locator("[data-move-ask=retire]").wait_for()
        assert cara.locator("[data-move-ask=retire]").is_disabled()
        # Ann signed in above, so the screen names her (cli/projects.py `renamed`, STK-3829)
        assert cara.locator("#pj-why-move").inner_text() == ("For class D work, business as usual ends on the word of the "
                                                             "owner, and you are not. Ann Smith may say it.")
    finally:
        cara.close()


def test_flows_projects_reads_the_stages_signed_in_and_the_rules_alone_on_a_laptop(stack, repo):  # noqa: F811
    assert call(stack, "GET", "/api/flows-projects")[0] == 401
    h, _ = sign_in(stack, "tok-cara")                                     # read-only people read it too
    status, _, data = call(stack, "GET", "/api/flows-projects", headers=h)
    assert status == 200 and data["read"] is True and datetime.fromisoformat(data["as_of"])
    assert [(s["name"], s["exit"], s["now"]) for s in data["stages"]] == [
        ("new_development", ["live"], 1), ("business_as_usual", ["retire"], 1), ("retire", [], 0)]
    assert data["stages"][0]["who"] == dict.fromkeys("ABCDE", "owner") and data["stages"][2]["who"] == {}
    assert [s["evidence"]["projects"] for s in data["stages"]] == [1, 1, 0]
    assert data["connect"] == {"projects": 3, "listed": 2, "elsewhere": 0, "elsewhere_at": []}
    assert data["stages"][1]["from"]["turns_on"] == {"layer": "default pack", "file": "playbooks.yml",   # the team has none
                                                     "key": "projects.stages[1].turns_on", "set": True}
    laptop = admin.serve(repo, 0, token="t0ken", announce=lambda _: None)    # mand admin: the rules, no ledger
    threading.Thread(target=laptop.serve_forever, daemon=True).start()
    try:
        status, _, local = call(laptop, "GET", "/api/flows-projects", headers={"X-Mand-Token": "t0ken"})
        assert status == 200 and local["read"] is False and "connect" not in local
        assert [s["name"] for s in local["stages"]] == ["new_development", "business_as_usual", "retire"]
    finally:
        laptop.shutdown()
        laptop.server_close()


@pytest.mark.parametrize("width", [1280, 390])
def test_flows_projects_shows_each_stage_read_only_and_opens_its_file_to_change_it(stack, browser, width):
    page = _signed_in(stack, browser, width)
    try:
        open_view(page, stack.url, "area:flows-projects")                  # its address in the app (decision 1)
        assert page.locator(".studio h1").inner_text() == "Projects"
        stages = page.get_by_role("tablist", name="A project's stages")
        stages.locator(".pstep-e").first.wait_for()
        assert stages.locator(".pstep-n").all_inner_texts() == ["New development", "Business as usual", "Retire"]
        assert stages.locator(".pstep-s").all_inner_texts() == ["ends on live", "ends on retire", "the end"]
        assert stages.locator(".pstep-e").all_inner_texts() == ["1 now", "1 now", "0 now"]
        detail = page.locator(".detail")
        assert detail.locator("[data-exit=new_development]").inner_text() == "live"
        assert detail.locator("[data-turns-on=new_development]").inner_text() == (
            "Nothing extra: the work follows its playbook as written.")
        assert detail.locator("[data-stay=new_development]").inner_text() == "No limit"
        assert detail.locator("[data-connect] .rcard-d").inner_text() == "2 of 3 projects have an outcome list"
        # how this stage went over 90 days, from the moves on the ledger (STK-3108)
        ev = page.locator("[data-stage-evidence=new_development]")
        assert ev.locator("[data-ev]").all_inner_texts() == ["Projects 1", "Median in stage no stay ended yet"]
        assert ev.locator("[data-bar]").evaluate_all("els => els.map((e) => e.dataset.bar)") == [
            "new_development", "business_as_usual"]

        # the class switch: one class, whose word it is in one line
        page.get_by_label("Show the flow for an impact class").get_by_role("radio", name="Internal and reversible (D)").click()
        assert page.locator("[data-class-says]").inner_text().startswith("Internal and reversible (D): New development ends when ")
        assert detail.locator("[data-whose] .fp-who").count() == 1

        # Business as usual turns on check and switch_on, each named where it is, from the default pack's playbooks.yml
        stages.locator(".pstep").nth(1).click()
        assert detail.locator("[data-turns-on=business_as_usual]").inner_text().startswith("epic.check and epic.switch_on")
        assert "default pack · playbooks.yml · projects.stages[1].turns_on" in detail.locator("[data-from]").all_inner_texts()
        assert page.locator("[data-main] input, [data-main] select, [data-main] textarea").count() == 0
        assert page.locator("[data-milestones=business_as_usual] [data-offers-none]").count() == 1   # the pack offers none

        # the way to Flows · Issues; then Core: your stages, read-only here, and Edit rules opens the file in Files
        page.locator("[data-go='flow:request']").click()
        page.wait_for_selector("[data-main][data-shown='flow:request'] .studio h1")
        page.go_back()                                                   # Back comes back to it
        page.wait_for_selector("[data-main][data-shown='area:flows-projects'] .studio h1")
        page.locator("[data-core=fp-stages] .adv-h").click()
        body = page.locator("[data-core=fp-stages] .adv-b")
        assert body.locator("td.key").all_inner_texts() == ["new_development", "business_as_usual", "retire"]
        assert body.locator("tbody td:nth-child(2)").all_inner_texts() == ["live", "retire", "the end"]
        assert body.locator("[data-project-row]").inner_text().startswith("Each project has a row on the ledger")
        assert page.evaluate("document.documentElement.scrollWidth") <= width
        body.locator("[data-edit-file='playbooks.yml']").click()
        page.wait_for_url("**/settings/files/playbooks.yml")              # the file itself, in Files
        assert page.errors == []
    finally:
        page.close()


def test_on_a_laptop_flows_projects_reads_the_rules_alone_and_changes_nothing(server, browser):  # noqa: F811
    page = browser.new_page(viewport={"width": 1440, "height": 1000})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    try:
        open_view(page, server.url, "area:projects", token="t0ken")
        assert page.locator("[data-projects-local]").inner_text() == "Not read yet: this comes from your stack."
        open_view(page, server.url, "area:flows-projects", token="t0ken")
        assert page.locator("[data-stage-evidence=new_development] [data-not-read]").inner_text() == "Not read yet: this comes from your stack."
        assert page.locator("[data-fp-local]").count() == 1 and page.locator("[data-main] [data-as-of]").count() == 0
        assert page.locator("[data-main] input, [data-main] select").count() == 0
        assert errors == []
    finally:
        page.close()
