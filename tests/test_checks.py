"""STK-2761: three checks on every plan change. Each case from the record gives exactly one ask from its own check, and
a second pass gives none: the control plane's self-made work (STK-1361's shape, 246 of 633 issues), the 3 November
drift (the outcome list narrowed with no person's word), STK-1604's dead trigger, and STK-2543's build held on a ship. A
plan that passes asks nothing. The control plane deletes `after` once it comes true, so each case is rebuilt here from
the brief, not read from the live board. Against a board in memory: no test touches the network."""
from __future__ import annotations

import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
import yaml

from conftest import FakeBoard, OWN, OWN_RULES
from mandately.adapters import multica
from mandately.core import checks, playbooks, plans, policy, repeats, watch
from mandately.core.events import Actor, Event
from mandately.core.ledger import Row, SQLiteLedger
from mandately.evidence import chain

PACKS = Path(__file__).resolve().parents[1] / "src" / "mandately" / "packs"
T0 = datetime(2026, 11, 2, 9, 0, tzinfo=timezone.utc)
ANN = "ann@wexby.example"
PERSON = Actor(ANN, "Ann")
LEAD = Actor("agent-lead", "Squad Lead", "agent")
PLANNER = Actor("agent-planner", "Planner", "agent")
OPS = Actor("agent-ops", "Ops", "agent")
# The end state as shaped on 3 November (the operating company's docs/operating-company-runbook/00_overview.md "Plan to ready")
SHAPED = ["Multica as the board", "Postgres as the ledger store", "Hatchet as the scheduler",
          "The runner beside each daemon", "Each person's bridge session", "The roles behind the board", "The reports"]


def block(items: list[str]) -> str:
    return "## Outcomes\nstage: new development\noutcome:\n" + "".join(f"- {i}\n" for i in items)


class Board(FakeBoard):
    """A board in memory: the events it holds, its members, the comments posted and the items given to agents."""
    capabilities = frozenset({"runs"})
    name = "memory"

    def __init__(self, writes: bool = True) -> None:
        self.held: list[Event] = []
        self.writes = writes
        self.posted: list[tuple[str, str, list[str]]] = []
        self.given: list[tuple[str, str]] = []
        self.n = 0

    def add(self, kind: str, ref: str, at: float, who: Actor = PERSON, **data) -> None:
        self.n += 1
        self.held.append(Event("board", kind, T0 + timedelta(hours=at), ref, who, data, id=f"e{self.n}"))

    def events(self, since, until=None):
        return [e for e in self.held if since <= e.at < until]

    def people(self):
        return [PERSON, LEAD, PLANNER, OPS]

    def comment(self, ref, text, mention=()):
        self.posted.append((ref, text, list(mention)))
        return f"c{len(self.posted)}"

    def assign(self, ref, who):
        self.given.append((ref, who))


def posts(b: Board) -> list[tuple[str, str, list[str]]]:
    """What a check posted: the asks and notes, not the answer to a person's `release` (core.intake, STK-3326)."""
    return [p for p in b.posted if not p[1].startswith("Released ")]


@pytest.fixture
def pol(tmp_path: Path) -> policy.PolicySet:
    d = tmp_path / ".mandately"
    shutil.copytree(PACKS / "default", d)
    (d / "people.yml").write_text(f"owner: [{ANN}]\nroles:\n  release: [{ANN}]\n  go: [{ANN}]\n  ship: [{ANN}]\n"
                                  "agents: [agent-lead, agent-planner, agent-ops]\n")
    with (d / "classes.yml").open("a") as f:     # standing work: incident triage by the poller, and a weekly check
        f.write("standing:\n  - {project: Operations, title: '^Incident:', class: E, creator: agent-ops}\n"
                "  - {issue: WX-353, class: E}\n")
    doc = yaml.safe_load((d / "playbooks.yml").read_text())
    doc["marks"].update(ship={"ledger_kind": "ship"}, host={"ledger_kind": "host"})     # the operating team's marks
    (d / "playbooks.yml").write_text(yaml.safe_dump(doc, sort_keys=False))
    return policy.load(d)


def run(pol, led, board, hours: float, first: bool = False) -> watch.PassResult:
    return watch.run_once(pol, led, board, start=T0 - timedelta(minutes=5) if first else None,
                          now=T0 + timedelta(hours=hours))


def found(led, check: str | None = None) -> list:
    return [t for t in led.transitions() if t.verdict == "ask" and t.rule.startswith("checks.")
            and (check is None or t.rule.startswith(f"checks.{check}@"))]


def request(b: Board, key: str, at: float = 0, project: str = "Mandately", first_line: str = "Ready to release",
            metadata: dict | None = None, outcomes: list[str] | None = None, **data) -> None:
    """A request Ann filed, class D (it starts without a release), with its project's list when it has one."""
    extra = {"outcomes_block": block(outcomes)} if outcomes else {}
    b.add("issue.created", key, at, title=f"{key}: work", status="todo", impact="D", project=project, creator=ANN,
          first_line=first_line, metadata={"ledger_kind": "request", **(metadata or {})}, **extra, **data)


def item(b: Board, key: str, parent: str, at: float, who: Actor = PLANNER, title: str = "a build", **data) -> None:
    b.add("issue.created", key, at, who, title=f"{key}: {title}", status="todo", impact="D", project="Mandately",
          creator=who.id, parent=parent, metadata={"ledger_kind": "build", "role": "Planner", **data.pop("md", {})},
          **data)


def plan(b: Board, req: str, at: float, lines: list[str]) -> None:
    b.add("issue.comment", req, at, PLANNER, text=f"Plan for {req}, in order:\n" + "\n".join(lines) +
          f"\n\n{plans.FOOT}\n\n{plans.MARK}")


# --- the four cases from the record ---------------------------------------------------------------------------------
def test_an_agents_own_work_that_serves_nothing_asks_once_when_it_starts(pol):
    """246 of 633 issues were the control plane fixing itself. STK-1361's shape: the Squad Lead files a class fix in
    its own project, no parent, `kind: defect`, class D so it starts alone, and starts it."""
    b, led = Board(), SQLiteLedger()
    b.add("issue.created", "WX-1361", 0, LEAD, title="Squad Lead: class fix workers/builds", status="todo",
          impact="D", project="Agentic control plane", creator=LEAD.id, metadata={"kind": "defect"})
    b.add("issue.status", "WX-1361", 1, LEAD, **{"from": "todo", "to": "in_progress"})
    r = run(pol, led, b, 2, first=True)
    assert (r.plan_checks, r.posted, r.unposted) == (1, 1, [])
    ((ref, text, mention),) = b.posted
    assert (ref, mention) == ("WX-1361", [ANN])
    assert text.startswith(
        "ASK (release): WX-1361 started, and it serves no outcome. Is it work you want?\n"
        "agent-lead filed WX-1361 and it started, and no person filed or released it or an issue above it. No "
        "standing row names it. (checks.serves_outcome@")
    assert text.endswith(
        "Options:\n- `release`: WX-1361 is work you asked for, and it goes on\n"
        "- `hold`: WX-1361 stops until someone says otherwise (recommended)\n\n"
        "If no answer: WX-1361 goes on as it is. Nobody is asked again about it.\nReply: `hold` or `release`.")
    (t,) = found(led)
    assert (t.row_id, t.verdict, t.actor_type, t.at) == ("board:WX-1361", "ask", "bot", T0 + timedelta(hours=1))
    assert t.rule.startswith("checks.serves_outcome@") and found(led, "live_path") == []
    run(pol, led, b, 3)
    run(pol, led, b, 30)
    assert len(b.posted) == 1 and len(found(led)) == 1
    assert [t.row_id for t in found(led)] == ["board:WX-1361"] and found(led, "build_waits_on_building") == []
    assert chain.verify(led.chain()) == []


def test_an_agents_sub_issue_that_started_keeps_its_ask_open_until_a_person_releases_it(pol):
    b, led = Board(), SQLiteLedger()
    b.add("issue.created", "WX-1361", 0, LEAD, title="Squad Lead: class fix", status="todo", impact="D",
          project="Agentic control plane", creator=LEAD.id)
    b.add("issue.created", "WX-1362", 0, LEAD, title="Squad Lead: the fix's tests", status="todo", impact="D",
          project="Agentic control plane", creator=LEAD.id, parent="WX-1361")
    b.add("issue.status", "WX-1362", 1, LEAD, **{"from": "todo", "to": "in_progress"})
    run(pol, led, b, 2, first=True)
    run(pol, led, b, 3)
    (ask,) = led.rows(kind="ask")
    assert (ask.refs, ask.state) == (["board:WX-1362"], "open")
    b.add("issue.comment", "WX-1361", 4, text="release")      # a person's word on the issue above it
    run(pol, led, b, 5)
    assert led.get(ask.id).state == "moved" and len(posts(b)) == 1


def drift(b: Board) -> None:
    """WX-2697 shaped with the 3 November list, and a plan whose 7 items serve one outcome item each."""
    request(b, "WX-2697", outcomes=SHAPED)
    for n in range(1, 8):
        item(b, f"WX-{10 + n}", "WX-2697", 0.5, outcomes_block=block(SHAPED))
    plan(b, "WX-2697", 1, [f"{n}. WX-{10 + n} for Planner, serves {n}: {SHAPED[n - 1]}" for n in range(1, 8)])


def test_a_plan_that_serves_every_outcome_item_asks_nothing(pol):
    b, led = Board(), SQLiteLedger()
    drift(b)
    r = run(pol, led, b, 2, first=True)
    assert (r.plan_checks, b.posted, found(led)) == (0, [], [])
    row = led.get("board:WX-2697")
    assert row.data["outcomes"] == {"project": "Mandately", "shaped": SHAPED, "agreed": SHAPED, "dropped": [],
                                    "served": {f"WX-{10 + n}": SHAPED[n - 1] for n in range(1, 8)}}
    (t,) = [t for t in led.transitions("board:WX-2697") if t.rule == "outcomes.shaped"]
    assert t.reason.startswith("Shaped with the outcome list of Mandately: 1. Multica as the board; 2. Postgres")
    assert [i.serves for i in plans.items(row)] == [str(n) for n in range(1, 8)]
    run(pol, led, b, 300)                       # days later, the items still in work: nothing to ask
    assert b.posted == [] and found(led) == []


def test_a_one_item_plan_asks_nothing_about_the_outcome_items_it_never_served(pol):
    """STK-3214, STK-3211's shape (2026-11-11): a request in a project with an outcome list gets a plan of one item
    serving outcome 1. The other items are other requests' to serve (the Projects page reads them), so check 1 asks
    nothing; at main it asked about the other 6, and the Lander would not start the item while that ask was open."""
    b, led = Board(), SQLiteLedger()
    request(b, "WX-3211", outcomes=SHAPED)
    item(b, "WX-21", "WX-3211", 0.5, outcomes_block=block(SHAPED))
    plan(b, "WX-3211", 1, [f"1. WX-21 for Planner, serves 1: {SHAPED[0]}"])
    r = run(pol, led, b, 2, first=True)
    assert (r.plan_checks, b.posted, found(led)) == (0, [], [])
    run(pol, led, b, 30)
    assert b.posted == [] and found(led) == []


def test_a_plan_that_cancels_the_only_item_serving_an_outcome_item_asks_about_that_one_alone(pol):
    """STK-3214: what a plan served and no longer serves is still asked about, and only that."""
    b, led = Board(), SQLiteLedger()
    request(b, "WX-3212", outcomes=SHAPED)
    item(b, "WX-31", "WX-3212", 0.5, outcomes_block=block(SHAPED))
    item(b, "WX-32", "WX-3212", 0.5, outcomes_block=block(SHAPED))
    plan(b, "WX-3212", 1, [f"1. WX-31 for Planner, serves 1: {SHAPED[0]}", f"2. WX-32 for Planner, serves 2: {SHAPED[1]}"])
    run(pol, led, b, 2, first=True)
    assert b.posted == []
    b.add("issue.status", "WX-32", 3, PLANNER, **{"from": "todo", "to": "cancelled"})
    item(b, "WX-33", "WX-3212", 3.5, title="the same outcome again, deferred")
    plan(b, "WX-3212", 4, [f"3. WX-33 for Planner, serves 1: {SHAPED[0]}"])
    run(pol, led, b, 5)
    (t,) = found(led)
    assert t.reason == f"No item of the plan for WX-3212 serves this outcome item: {SHAPED[1]}."


@pytest.mark.parametrize("dup, serving, asks", [
    (True, {"serves": "2"}, False),                         # STK-493: moved to an open epic that serves it
    (False, {"serves": "2"}, True),                         # a plain cancel: the plan dropped it
    (True, {"serves": "1"}, True),                          # the open issue serves another item
    (True, None, True)])                                    # nothing open serves it
def test_stk_493_items_cancelled_as_duplicates_of_open_work_that_serves_their_outcome_item_ask_nothing(
        pol, dup, serving, asks):
    """STK-493 (2026-12-01): the Conductor cancelled its items STK-4519 to STK-4521 as duplicates of the epic
    STK-4524, which serves the same outcome item in the same project, and the outcome check asked a person to say
    `release` again. A duplicate is told apart by the board's own mark (`duplicate_of` on the cancel, which the engine
    keeps on the item's row), never by the words of a note."""
    b, led = Board(), SQLiteLedger()
    request(b, "WX-3212", outcomes=SHAPED)
    item(b, "WX-31", "WX-3212", 0.5, outcomes_block=block(SHAPED))
    item(b, "WX-32", "WX-3212", 0.5, outcomes_block=block(SHAPED))
    plan(b, "WX-3212", 1, [f"1. WX-31 for Planner, serves 1: {SHAPED[0]}", f"2. WX-32 for Planner, serves 2: {SHAPED[1]}"])
    if serving is not None:
        request(b, "WX-3300", 1.5, metadata={"playbook": "epic", **serving})
    run(pol, led, b, 2, first=True)
    assert b.posted == []
    b.add("issue.status", "WX-32", 3, PLANNER, **{"from": "todo", "to": "cancelled",
                                                   **({"duplicate_of": "WX-3300"} if dup else {})})
    plan(b, "WX-3212", 4, [f"1. WX-31 for Planner, serves 1: {SHAPED[0]}"])
    run(pol, led, b, 5)
    assert led.get("board:WX-32").data.get("duplicate_of") == ("WX-3300" if dup else None)
    assert [t.reason for t in found(led)] == (
        [f"No item of the plan for WX-3212 serves this outcome item: {SHAPED[1]}."] if asks else [])


def test_the_3_november_drift_asks_once_naming_every_outcome_item_left_unserved(pol):
    """The outcome narrowed to the first rollout week while time and cost looked fine: a later plan defers Postgres and
    Hatchet with no person's word. Every remaining item still has a path, so check 2 stays quiet."""
    b, led = Board(), SQLiteLedger()
    drift(b)
    run(pol, led, b, 2, first=True)
    b.add("issue.status", "WX-12", 3, PLANNER, **{"from": "todo", "to": "cancelled"})
    b.add("issue.status", "WX-13", 3, PLANNER, **{"from": "todo", "to": "cancelled"})
    item(b, "WX-18", "WX-2697", 3.5, title="hosted core, deferred")
    plan(b, "WX-2697", 4, ["8. WX-18 for Planner, serves 1: The first rollout week on Multica"])
    r = run(pol, led, b, 5)
    assert r.posted == 1 and found(led, "live_path") == [] and found(led, "build_waits_on_building") == []
    (t,) = found(led)
    assert (t.row_id, t.at) == ("board:WX-2697", T0 + timedelta(hours=4)), "found at the plan change itself"
    assert t.reason == ("No item of the plan for WX-2697 serves these 2 outcome items: Postgres as the ledger store; "
                        "Hatchet as the scheduler.")
    ((ref, text, _),) = b.posted
    assert ref == "WX-2697" and text.startswith(
        "ASK (release): The plan for WX-2697 leaves 2 outcome items unserved. Only you change the list.\n")
    assert ("Options:\n- plan an item that serves each one: the next plan change is checked again (recommended)\n"
            "- `release`: the plan goes on, and the outcome list stays as agreed\n"
            "- `drop`: they leave the outcome list, and later plans are checked without them\n"
            "- `hold`: work on WX-2697 stops until someone says otherwise\n\n"
            "If no answer: the list stays as agreed, and each plan change is checked against it.\n"
            "Reply: plan an item that serves each one or `release` or `drop` or `hold`.") in text
    run(pol, led, b, 6)
    assert len(b.posted) == 1 and len(found(led)) == 1

    # Ann lets them go: the word is recorded, the ask closes, and later plans are checked without them
    b.add("issue.comment", "WX-2697", 7, text="drop")
    run(pol, led, b, 8)
    oc = led.get("board:WX-2697").data["outcomes"]
    assert oc["dropped"] == ["Postgres as the ledger store", "Hatchet as the scheduler"] and oc["agreed"] == SHAPED
    (agreed,) = [t for t in led.transitions("board:WX-2697") if t.rule == "outcomes.agreed"]
    assert agreed.reason == (f"{ANN} said `drop`. These leave the outcome list: Postgres as the ledger store; "
                             "Hatchet as the scheduler.")
    (ask,) = led.rows(kind="ask")
    assert (ask.state, ask.data["word"]) == ("answered", "drop")
    plan(b, "WX-2697", 9, ["9. WX-19 for Planner, serves 4: The runner, its second half"])
    run(pol, led, b, 10)
    assert len(b.posted) == 1 and len(found(led)) == 1


def test_stk_4116_drop_said_on_the_asks_own_issue_drops_the_items_of_the_work_it_is_about(pol):
    """On a board that files ask issues the ask about unserved items is posted on its own sub-issue, and a `drop` there
    was kept on that sub-issue, where no finding is open, so it did nothing (the check of the replies each ask offers,
    tests/test_offered_replies.py, found it). It counts for the work the ask is about."""
    b, led = Board(), SQLiteLedger()
    drift(b)
    run(pol, led, b, 2, first=True)
    b.add("issue.status", "WX-12", 3, PLANNER, **{"from": "todo", "to": "cancelled"})
    b.add("issue.status", "WX-13", 3, PLANNER, **{"from": "todo", "to": "cancelled"})
    item(b, "WX-18", "WX-2697", 3.5, title="hosted core, deferred")
    plan(b, "WX-2697", 4, ["8. WX-18 for Planner, serves 1: The first rollout week on Multica"])
    run(pol, led, b, 5)
    (ask,) = led.rows(kind="ask")
    ask.data["child"] = "WX-950"                                # as core.asks `on_child` posts it
    led.put(ask)
    b.add("issue.comment", "WX-950", 7, text="drop")
    run(pol, led, b, 8)
    oc = led.get("board:WX-2697").data["outcomes"]
    assert oc["dropped"] == ["Postgres as the ledger store", "Hatchet as the scheduler"]
    (ask,) = led.rows(kind="ask")
    assert (ask.state, ask.data["word"]) == ("answered", "drop")


def test_stk_1604_a_park_whose_day_went_by_asks_once(pol):
    """Parked until a day, then Ann's read when n >= 30: the day passes and it is still parked, as STK-1604's read could
    not run on 4 November. A wait with an owner passes until its day."""
    b, led = Board(), SQLiteLedger()
    park = "until 2026-11-04, then Ann's read when n >= 30"
    request(b, "WX-1604", first_line=f"Parked: {park}", metadata={"parked": park}, start_date="2026-11-04")
    run(pol, led, b, 1, first=True)
    run(pol, led, b, 40)                        # 3 November: the day is still to come
    assert found(led) == [] and b.posted == []
    r = run(pol, led, b, 50)                    # 4 November, 11:00: the day itself still counts
    assert found(led) == []
    r = run(pol, led, b, 72)                    # 5 November: gone by, and it is still parked
    assert r.posted == 1 and found(led, "serves_outcome") == [] and found(led, "build_waits_on_building") == []
    (t,) = found(led, "live_path")
    assert t.reason == (f"WX-1604 still waits (\"{park}\"), and the day it should pass, 4 November 2026, has gone by.")
    ((ref, text, _),) = b.posted
    assert ref == "WX-1604" and text.startswith("ASK (release): WX-1604 waits, and its wait has no live path.\n")
    assert ("Options:\n- give the wait an owner and the day it should pass: this ask closes (recommended)\n"
            "- `release`: WX-1604 waits as it is, and nobody is asked again about this wait\n"
            "- `hold`: WX-1604 stays where it is until someone says otherwise\n\n"
            "If no answer: WX-1604 stays as it is. Nobody is asked again about this wait.\n") in text
    run(pol, led, b, 73)
    run(pol, led, b, 200)
    assert len(b.posted) == 1 and len(found(led)) == 1
    (ask,) = led.rows(kind="ask")
    assert ask.state == "open", "its own ask is no owner of the wait: it stays open until the wait changes"
    b.add("issue.created", "WX-1604", 201, first_line="Ready to release", impact="D", project="Mandately",
          creator=ANN, metadata={"ledger_kind": "request"}, start_date="2026-11-04")    # the park is lifted
    run(pol, led, b, 202)
    assert led.get(ask.id).state == "moved" and len(b.posted) == 1


def section(b: Board, key: str = "WX-2619") -> None:
    """A section above the requests, as STK-2619 holds the operating team's plan to ready: Ann filed it, class C, and nobody
    released it."""
    b.add("issue.created", key, 0, title=f"{key}: plan to ready", status="backlog", impact="C", project="Mandately",
          creator=ANN, first_line="Parked: a section", metadata={"ledger_kind": "request"})


def test_a_released_request_under_a_section_nobody_released_is_the_request_its_checks_read(pol):
    """STK-2761 sits under STK-2619, which is not released itself: the request is the highest issue of the lineage
    that is a person's word and released, not the top."""
    b, led = Board(), SQLiteLedger()
    section(b)
    park = "until 2026-11-03, then Ann's read when n >= 30"
    request(b, "WX-1604", first_line=f"Parked: {park}", metadata={"parked": park}, start_date="2026-11-03",
            parent="WX-2619", project="Platform")      # a project with no outcome list: the request is its item
    request(b, "WX-2697", outcomes=SHAPED, parent="WX-2619")
    for n in range(1, 8):
        item(b, f"WX-{10 + n}", "WX-2697", 0.5, outcomes_block=block(SHAPED))
    plan(b, "WX-2697", 1, [f"{n}. WX-{10 + n} for Planner, serves {n}: {SHAPED[n - 1]}" for n in range(1, 8)])
    run(pol, led, b, 2, first=True)
    assert [checks.request_of(led.get(f"board:{k}"), pol, led).id for k in ("WX-1604", "WX-2697", "WX-12")] == [
        "board:WX-1604", "board:WX-2697", "board:WX-2697"]
    assert checks.request_of(led.get("board:WX-2619"), pol, led) is None
    assert led.get("board:WX-2697").data["outcomes"]["shaped"] == SHAPED, "shaped under the section"
    assert found(led) == []
    b.add("issue.status", "WX-12", 3, PLANNER, **{"from": "todo", "to": "cancelled"})      # check 1(b)
    plan(b, "WX-2697", 4, ["8. WX-18 for Planner, serves 1: The first rollout week on Multica"])
    run(pol, led, b, 72)                                                                    # 5 November: check 2
    assert sorted((t.row_id, t.rule.split("@")[0]) for t in found(led)) == [
        ("board:WX-1604", "checks.live_path"), ("board:WX-2697", "checks.serves_outcome")]
    run(pol, led, b, 73)
    assert len(found(led)) == 2 and len(b.posted) == 2


@pytest.mark.parametrize("named,asks_at", [
    ("", 1),                                    # no owner: it asks at once, its day still ahead
    (", then the Planner reads it", 448),       # an agent's role owns it: it asks once its day has gone by
    (", then Ann reads it", 448),               # a person of people.yml
    (" or once WX-60 lands", 448),              # an open issue
    (" or once api#5 merges", 448),             # an open pull request: its merge check moves it (STK-5800)
])
def test_a_park_with_only_a_day_asks_at_once_and_an_owned_one_after_its_day(pol, named, asks_at):
    """A day is when a wait should pass, never its owner (08_outcome_layer.md: wait on an owned event, never a date)."""
    b, led = Board(), SQLiteLedger()
    request(b, "WX-60")
    led.put(Row(id="git:wx/api#5", kind="land", state="opened", opened=T0, updated=T0, data={"number": 5}))
    park = f"until 2026-11-20{named}"
    request(b, "WX-7", first_line=f"Parked: {park}", metadata={"parked": park}, start_date="2026-11-20")
    asked: list[float] = []
    for hours in (1, 2, 400, 440, 448, 449):    # 20 November is hours 423 to 446, the day itself
        run(pol, led, b, hours, first=hours == 1)
        asked += [hours] * (len(found(led)) - len(asked))
    assert asked == [asks_at] and len(b.posted) == 1
    (t,) = found(led, "live_path")
    why = ("it names no owner, only the day it should pass, 20 November 2026" if not named else
           "the day it should pass, 20 November 2026, has gone by")
    assert t.reason == f"WX-7 still waits (\"{park}\"), and {why}."


@pytest.mark.parametrize("start", ["2026-11-02", "2026-11-03"])    # today at the first pass, and a day ahead of it
def test_an_open_after_with_a_past_start_date_asks_nothing(pol, start):
    """A start date is when the issue may start, not when the issue it comes after should close: WX-60 owns the wait,
    whatever the day (the Reviewer's WX-61 at 0e43a74, asked on 6 November)."""
    b, led = Board(), SQLiteLedger()
    request(b, "WX-60")
    request(b, "WX-61", metadata={"after": "WX-60"}, start_date=start)
    for hours in (1, 2, 100, 200, 400):
        run(pol, led, b, hours, first=hours == 1)
    assert found(led) == [] and b.posted == []
    w = checks.wait_of(led.get("board:WX-61"), pol, led, "2026-11-19")
    assert (w.issues, w.days) == (("WX-60",), ())


def test_a_waits_on_a_person_with_a_past_start_date_asks_nothing(pol):
    """`Waits on: Ann` keeps only the days its own words name: Ann owns it, and the start date gone by is no day."""
    b, led = Board(), SQLiteLedger()
    request(b, "WX-62", first_line="Waits on: Ann: her read of the numbers",
            metadata={"waiting_on": "Ann: her read of the numbers"}, start_date="2026-11-02")
    for hours in (1, 2, 100, 200, 400):
        run(pol, led, b, hours, first=hours == 1)
    assert found(led) == [] and b.posted == []
    w = checks.wait_of(led.get("board:WX-62"), pol, led, "2026-11-19")
    assert (w.people, w.days) == ((ANN,), ())


def test_a_park_with_an_owner_and_a_past_start_date_still_asks_once(pol):
    """A park's day is its start date: Ann owns it, and once the day has gone by it asks once, as STK-1604's did."""
    b, led = Board(), SQLiteLedger()
    park = "Ann's read when n >= 30"
    request(b, "WX-63", first_line=f"Parked: {park}", metadata={"parked": park}, start_date="2026-11-02")
    asked: list[float] = []
    for hours in (1, 2, 100, 200, 400):         # 2 November is hours 0 to 14, the day itself
        run(pol, led, b, hours, first=hours == 1)
        asked += [hours] * (len(found(led)) - len(asked))
    assert asked == [100] and len(b.posted) == 1
    (t,) = found(led, "live_path")
    assert t.reason == f"WX-63 still waits (\"{park}\"), and the day it should pass, 2 November 2026, has gone by."


def test_stk_2543_a_build_held_on_a_ship_asks_once(pol):
    """The app side waits until the server ships: a build whose `after` names a ship."""
    b, led = Board(), SQLiteLedger()
    request(b, "WX-2542", metadata={"ledger_kind": "ship"})
    request(b, "WX-2543", metadata={"after": "WX-2542"})
    r = run(pol, led, b, 1, first=True)
    assert r.posted == 1 and found(led, "live_path") == [] and found(led, "serves_outcome") == []
    (t,) = found(led, "build_waits_on_building")
    assert (t.row_id, t.reason) == ("board:WX-2543", "WX-2543 builds, and it waits on WX-2542, which is a ship.")
    ((ref, text, _),) = b.posted
    assert ref == "WX-2543" and text.startswith(
        "ASK (release): WX-2543 waits on the ship WX-2542. Should it build now instead?\n")
    assert "- build it now and keep it switched off until the ship: this ask closes (recommended)\n" in text
    run(pol, led, b, 2)
    assert len(b.posted) == 1 and len(found(led)) == 1


def test_a_ship_held_behind_a_ship_asks_for_its_builds_and_passes_once_they_are_built(pol):
    """STK-2543's real shape: a ship whose builds wait behind another ship's switch-on."""
    b, led = Board(), SQLiteLedger()
    request(b, "WX-2542", metadata={"ledger_kind": "ship"})
    request(b, "WX-2543", metadata={"ledger_kind": "ship", "after": "WX-2542"})
    item(b, "WX-2544", "WX-2543", 0.5, who=PERSON)
    run(pol, led, b, 1, first=True)
    (t,) = found(led)
    assert t.rule.startswith("checks.build_waits_on_building@") and t.row_id == "board:WX-2543"
    assert t.reason == "WX-2543 is a ship that waits on WX-2542, another ship, and its build WX-2544 is not built."
    assert len(b.posted) == 1

    b.add("issue.status", "WX-2544", 2, **{"from": "todo", "to": "done"})
    run(pol, led, b, 3)                         # built: the order of the ships is the rollout's
    assert len(found(led)) == 1 and len(b.posted) == 1
    (ask,) = led.rows(kind="ask")
    assert ask.state == "moved", "the finding no longer holds, so its ask closes"


# --- what passes ------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("md,first_line", [
    ({"after": "WX-2607"}, "Ready to release"),                             # a build
    ({"waiting_on": "WX-2607 merged"}, "Waits on: WX-2607 merged"),         # a build's merge (STK-2868)
    ({"waiting_on": "main: a stale branch after the conflict"}, "Ready"),   # main's state counts as building
    ({}, f"Waits on: {ANN}: the design look"),                             # a person's exit word
    ({"after": "WX-1880"}, "Ready to release"),                             # a measurement with its bar (STK-1880)
])
def test_a_build_that_waits_on_building_a_person_or_a_measured_read_passes(pol, md, first_line):
    b, led = Board(), SQLiteLedger()
    request(b, "WX-2607")
    request(b, "WX-1880", metadata={"playbook": "measurement"})
    request(b, "WX-2868", metadata=md, first_line=first_line)
    run(pol, led, b, 1, first=True)
    run(pol, led, b, 500)
    assert found(led) == [] and b.posted == []


@pytest.mark.parametrize("md,first_line,reason", [
    ({"waiting_on": "Apple's review"}, "Waits on: Apple's review",
     "WX-2868 builds, and it waits on \"Apple's review\", which names no person of people.yml, no agent and "
     "no issue."),
    ({"after": "WX-1881"}, "Ready to release",
     "WX-2868 waits on WX-1881, a measurement whose bar is not set: it is not released."),
])
def test_a_build_that_waits_on_an_outside_party_or_an_unset_bar_asks_once(pol, md, first_line, reason):
    b, led = Board(), SQLiteLedger()
    b.add("issue.created", "WX-1881", 0, title="A read", status="backlog", impact="C", project="Mandately",
          creator=ANN, metadata={"playbook": "measurement"})        # class C: it waits for a release, unset
    request(b, "WX-2868", metadata=md, first_line=first_line)
    run(pol, led, b, 1, first=True)
    run(pol, led, b, 2)
    (t,) = found(led)
    assert t.rule.startswith("checks.build_waits_on_building@") and t.reason == reason


def test_a_wait_nobody_owns_asks_once_and_one_on_a_closed_issue_too(pol):
    """STK-1913 and STK-2207: named, and still a drop in disguise."""
    b, led = Board(), SQLiteLedger()
    request(b, "WX-1913", first_line="Parked: until a measurement needs it", metadata={"parked": "until a "
                                                                                       "measurement needs it"})
    request(b, "WX-50")
    request(b, "WX-51", first_line="Parked: until WX-50 lands", metadata={"parked": "until WX-50 lands"})
    run(pol, led, b, 1, first=True)
    (t,) = found(led)
    assert t.reason == ("WX-1913 still waits (\"until a measurement needs it\"), and it names no owner and no day it "
                        "should pass.")
    b.add("issue.status", "WX-50", 2, **{"from": "todo", "to": "done"})
    run(pol, led, b, 3)
    assert [t.reason for t in found(led)][1] == ("WX-51 still waits (\"until WX-50 lands\"), and it waits on WX-50, "
                                                 "which closed.")


def _held_open(led, key: str, at: float, state: str = repeats.OPEN, fixed: bool = True) -> None:
    """A class's request (lifecycle.yml `repeats`) whose work closed done at `at` and was refused: core.repeats holds
    it open for its class's quiet days (`held_quiet`), with `fixed` its close kept."""
    when = (T0 + timedelta(hours=at)).isoformat()
    led.put(Row(id=f"repeat:escape src/{key}.py/1", kind=repeats.KIND, state=state, opened=T0, updated=T0 + timedelta(
        hours=at), data={"class": f"escape src/{key}.py", "kind": "escape", "round": 1, "issue": key, "told": when,
                         "told_at": when, **({repeats.FIXED: when} if fixed else {})}))


@pytest.mark.parametrize("state, fixed", [(repeats.OPEN, True), (repeats.OPEN, False), (repeats.CLOSED, True)])
def test_stk_5425_a_request_held_open_for_its_class_s_quiet_days_waits_on_mandately(pol, state, fixed):
    """STK-5303, STK-5378 and STK-5393, each a class's request whose work closed done, were held open for their class's
    7 quiet days, and the Conductor wrote the day it ends as their wait ("2026-12-17"); check 2 read that as naming no
    owner and asked the owner (STK-5317, STK-5416, STK-5421). core.repeats closes such a request, so its wait is
    Mandately's: nothing is asked, and an ask raised before closes as moved. Not once its class row is closed, nor
    before its work closed done."""
    b, led = Board(), SQLiteLedger()
    request(b, "WX-5393", metadata={"waiting_on": "2026-11-09"})
    run(pol, led, b, 1, first=True)
    (t,) = found(led, "live_path")
    assert t.reason == "WX-5393 still waits (\"2026-11-09\"), and it names no owner, only the day it should pass, " \
        "9 November 2026."
    (ask,) = led.rows(kind="ask")
    _held_open(led, "WX-5393", 1.5, state, fixed)
    run(pol, led, b, 2)
    held = state == repeats.OPEN and fixed
    assert led.get(ask.id).state == ("moved" if held else "open")
    request(b, "WX-5394", at=2.5, metadata={"waiting_on": "2026-11-09"})
    if held:
        _held_open(led, "WX-5394", 2.5, state, fixed)
    run(pol, led, b, 3)
    assert [x.row_id for x in found(led, "live_path")] == ["board:WX-5393", *(() if held else ["board:WX-5394"])]


def test_the_plan_checks_rows_say_which_check_asks_where_two_find_something(pol, tmp_path):
    """A build that waits on an outside party has no live path either: the core's rows ask check 3 there, and rows
    that order live_path first ask check 2 (playbooks.yml `checks`, read by core.selection `decide`)."""
    def asked(p) -> list[str]:
        b, led = Board(), SQLiteLedger()
        request(b, "WX-2868", metadata={"waiting_on": "Apple's review"}, first_line="Waits on: Apple's review")
        run(p, led, b, 1, first=True)
        return [t.rule.split("@")[0] for t in found(led)]
    assert asked(pol) == ["checks.build_waits_on_building"]
    d = tmp_path / ".mandately"
    doc = yaml.safe_load((d / "playbooks.yml").read_text())
    serves, builds, live, last = doc["checks"]
    doc["checks"] = [serves, live, builds, last]
    (d / "playbooks.yml").write_text(yaml.safe_dump(doc, sort_keys=False))
    assert asked(policy.load(d)) == ["checks.live_path"]


def test_standing_work_starts_without_an_ask(pol):
    """STK-353's weekly check and an alert poller's incident are standing: they serve without a release."""
    b, led = Board(), SQLiteLedger()
    b.add("issue.created", "WX-353", 0, OPS, title="Weekly operations check", status="todo", impact="E",
          project="Operations", creator=OPS.id)
    b.add("issue.created", "WX-900", 0, OPS, title="Incident: api 5xx above 2%", status="todo", impact="E",
          project="Operations", creator=OPS.id)
    b.add("issue.created", "WX-901", 0, OPS, title="Tidy the alert rules", status="todo", impact="E",
          project="Operations", creator=OPS.id)
    for k in ("WX-353", "WX-900", "WX-901"):
        b.add("issue.status", k, 1, OPS, **{"from": "todo", "to": "in_progress"})
    run(pol, led, b, 2, first=True)
    assert [t.row_id for t in found(led)] == ["board:WX-901"], "only the one no standing row names"


# --- the plan line, writes off, a person's word, dispatch ---------------------------------------------------------------
def test_a_plan_comment_without_serves_still_reads_and_one_with_it_reads_back():
    old = ("Plan for WX-7, in order:\n1. WX-31 for Builder: Mirror the login form\n2. WX-32 for Builder, after WX-31: "
           f"Wire the form: to the api\n\n{plans.FOOT}\n\n{plans.MARK}")
    req, items = plans.parse(old)
    assert req == "WX-7" and [(i.key, i.after, i.serves, i.title) for i in items] == [
        ("WX-31", (), None, "Mirror the login form"), ("WX-32", ("WX-31",), None, "Wire the form: to the api")]
    new = [plans.Item("WX-31", "Mirror the login form", "Builder", 1, (), "2"),
           plans.Item("WX-32", "Wire it", "Builder", 2, ("WX-31",), "WX-353")]
    text = plans.text("WX-7", new)
    assert "1. WX-31 for Builder, serves 2: Mirror the login form\n2. WX-32 for Builder, after WX-31, serves WX-353: " \
           "Wire it\n" in text
    assert plans.parse(text) == ("WX-7", new)


def test_with_writes_off_the_asks_are_recorded_and_none_is_posted(pol):
    b, led = Board(writes=False), SQLiteLedger()
    b.add("issue.created", "WX-1361", 0, LEAD, title="Squad Lead: class fix", status="todo", impact="D",
          project="Agentic control plane", creator=LEAD.id)
    b.add("issue.status", "WX-1361", 1, LEAD, **{"from": "todo", "to": "in_progress"})
    request(b, "WX-2542", metadata={"ledger_kind": "ship"})
    request(b, "WX-2543", metadata={"after": "WX-2542"})
    r = run(pol, led, b, 2, first=True)
    assert (r.plan_checks, r.posted, b.posted, list(led.rows(kind="ask"))) == (2, 0, [], [])
    run(pol, led, b, 3)
    assert (len(found(led, "serves_outcome")), found(led, "live_path")) == (1, [])
    assert [t.row_id for t in found(led, "build_waits_on_building")] == ["board:WX-2543"]

    # once writes come on, each finding recorded while they were off is asked once, then nothing more
    b.writes = True
    r = run(pol, led, b, 4)
    assert (r.plan_checks, r.posted) == (0, 2)
    assert sorted(ref for ref, _, _ in b.posted) == ["WX-1361", "WX-2543"]
    assert sorted(a.refs[0] for a in led.rows(kind="ask")) == ["board:WX-1361", "board:WX-2543"]
    run(pol, led, b, 5)
    run(pol, led, b, 30)
    assert len(b.posted) == 2 and len(found(led)) == 2


def test_the_asks_post_under_the_asks_write_alone_and_not_under_any_other(pol):
    def pass_with(w):
        b, led = Board(), SQLiteLedger()
        request(b, "WX-2542", metadata={"ledger_kind": "ship"})
        request(b, "WX-2543", metadata={"after": "WX-2542"})
        watch.run_once(pol, led, b, start=T0 - timedelta(minutes=5), now=T0 + timedelta(hours=2), writes=w)
        for hours in (3, 30):
            watch.run_once(pol, led, b, now=T0 + timedelta(hours=hours), writes=w)
        return b, led

    b, led = pass_with(watch.Writes(asks=True))
    assert [ref for ref, _, _ in b.posted] == ["WX-2543"] and len(found(led)) == 1
    b, led = pass_with(watch.Writes(intake=True, dispatch=True, timeouts=True, shipping=True))
    assert b.posted == [] and len(found(led)) == 1


def test_a_list_changed_without_a_persons_word_asks_and_their_release_makes_it_the_one_checked(pol):
    b, led = Board(), SQLiteLedger()
    drift(b)
    run(pol, led, b, 2, first=True)
    narrowed = [*SHAPED[:1], *SHAPED[3:], "The first rollout week"]
    b.add("issue.comment", "WX-11", 3, PLANNER, text="Started.", project="Mandately",
          outcomes_block=block(narrowed))
    for k in ("WX-12", "WX-13"):            # their outcome items left the list: no plan item serves them now
        b.add("issue.status", k, 3, PLANNER, **{"from": "todo", "to": "cancelled"})
    run(pol, led, b, 4)
    changes = [t for t in led.transitions("board:WX-2697") if t.rule == "outcomes.changed"]
    assert len(changes) == 1 and changes[0].reason.endswith("The board did not record who changed it.")
    (t,) = found(led)
    assert (t.row_id, t.reason) == ("project:Mandately", "The outcome list of Mandately changed with no person's "
                                    "word: removed: Postgres as the ledger store; Hatchet as the scheduler, added: The "
                                    "first rollout week. 1 open request carries the list as agreed before: WX-2697.")
    ((ref, text, _),) = b.posted
    assert ref == "WX-2697"
    assert text.startswith("ASK (release): The outcome list of Mandately changed. Only you change the list. Is the "
                           "new one yours?\n")
    assert "- `release`: the new list is the one later plans for WX-2697 are checked against (recommended)\n" in text
    run(pol, led, b, 5)
    assert len(b.posted) == 1

    b.add("issue.comment", "WX-2697", 6, text="release")
    run(pol, led, b, 7)
    oc = led.get("board:WX-2697").data["outcomes"]
    assert oc["agreed"] == narrowed and oc["shaped"] == SHAPED
    (agreed,) = [t for t in led.transitions("board:WX-2697") if t.rule == "outcomes.agreed"]
    assert agreed.reason.startswith(f"{ANN} said `release`. The outcome list is now 1. Multica as the board; 2. The "
                                    "runner beside each daemon;")
    # the new list is the one checked: its new item has no plan item yet, which is no ask (no item of this plan served
    # it; the Projects page shows it with no path, STK-3214), and the items planned before keep theirs
    assert len(found(led)) == 1
    assert led.get("board:WX-2697").data["outcomes"]["served"]["WX-17"] == "The reports"
    item(b, "WX-20", "WX-2697", 7.5)
    plan(b, "WX-2697", 8, ["8. WX-20 for Planner, serves 6: The first rollout week"])   # 6 in the agreed list
    run(pol, led, b, 9)
    assert len(found(led)) == 1 and len(posts(b)) == 1
    assert [a.state for a in led.rows(kind="ask")] == ["answered"]


def many(b: Board, n: int) -> list[str]:
    """`n` requests Ann filed in Mandately, each released with the 3 November list (class D starts alone)."""
    keys = [f"WX-{5700 + k}" for k in range(n)]
    for k, key in enumerate(keys):
        request(b, key, at=k / 100, outcomes=SHAPED)
    return keys


def test_a_list_changed_on_the_board_under_27_requests_asks_once_and_one_release_agrees_them_all(pol):
    """STK-5765: on 2026-12-14 one outcome added to a project on the board opened 27 asks, one per request carrying
    the list. One finding now, on the project's row, asked once on its oldest request; one `release` agrees all 27."""
    b, led = Board(), SQLiteLedger()
    keys = many(b, 27)
    run(pol, led, b, 1, first=True)
    assert all(led.get(f"board:{k}").data["outcomes"]["agreed"] == SHAPED for k in keys) and posts(b) == []
    added = [*SHAPED, "Runs without a person"]
    b.add("issue.comment", keys[5], 2, PLANNER, text="Started.", project="Mandately", outcomes_block=block(added))
    run(pol, led, b, 3)
    (t,) = found(led)
    assert (t.row_id, t.reason) == ("project:Mandately", "The outcome list of Mandately changed with no person's "
                                    "word: added: Runs without a person. 27 open requests carry the list as agreed "
                                    f"before: {', '.join(keys[:-1])} and {keys[-1]}.")
    ((ref, text, mention),) = posts(b)
    assert (ref, mention) == (keys[0], [ANN])
    assert "- `release`: the new list is the one later plans for all 27 requests are checked against " \
           "(recommended)\n" in text
    assert len([t for t in led.transitions() if t.rule == "outcomes.changed"]) == 27     # records, never asks
    run(pol, led, b, 4)
    assert len(posts(b)) == 1 and len(found(led)) == 1

    b.add("issue.comment", keys[0], 5, text="release")
    run(pol, led, b, 6)
    word = next(t for t in led.transitions(f"board:{keys[0]}") if t.rule == "command.release")
    for k in keys:
        assert led.get(f"board:{k}").data["outcomes"]["agreed"] == added
        (agreed,) = [t for t in led.transitions(f"board:{k}") if t.rule == "outcomes.agreed"]
        assert agreed.reason.startswith(f"{ANN} said `release`. The outcome list is now 1. Multica as the board;")
        assert agreed.data["word"] == word.event            # whose word it was: Ann's (core.outcomes `_whose_word`)
    assert not led.get("project:Mandately").data.get(checks.OPEN)
    assert [a.state for a in led.rows(kind="ask")] == ["answered"]
    run(pol, led, b, 30)
    assert len(posts(b)) == 1 and len(found(led)) == 1


def test_a_list_put_back_closes_its_one_ask_and_hold_leaves_the_list_as_agreed(pol):
    b, led = Board(), SQLiteLedger()
    keys = many(b, 3)
    run(pol, led, b, 1, first=True)
    b.add("issue.comment", keys[1], 2, PLANNER, text="Started.", project="Mandately",
          outcomes_block=block(SHAPED[:-1]))
    run(pol, led, b, 3)
    assert len(found(led)) == 1 and [ref for ref, _, _ in posts(b)] == [keys[0]]
    b.add("issue.comment", keys[1], 4, PLANNER, text="Put back.", project="Mandately", outcomes_block=block(SHAPED))
    run(pol, led, b, 5)
    assert not led.get("project:Mandately").data.get(checks.OPEN)
    assert [a.state for a in led.rows(kind="ask")] == ["moved"]

    b.add("issue.comment", keys[1], 6, PLANNER, text="Again.", project="Mandately", outcomes_block=block(SHAPED[1:]))
    run(pol, led, b, 7)
    assert len(found(led)) == 2 and len(posts(b)) == 2
    b.add("issue.comment", keys[0], 8, text="hold")
    run(pol, led, b, 9)
    assert all(led.get(f"board:{k}").data["outcomes"]["agreed"] == SHAPED for k in keys)
    assert not [t for t in led.transitions() if t.rule == "outcomes.agreed"]
    assert not led.get("project:Mandately").data.get(checks.OPEN)
    run(pol, led, b, 30)
    assert len(found(led)) == 2 and len(posts(b)) == 2      # the same change never asks twice


def waits(b: Board, key: str, at: float = 0) -> None:
    """A request of Mandately with the 3 November list that waits on an outside party: check 3 asks on it."""
    request(b, key, at=at, outcomes=SHAPED, metadata={"waiting_on": "Apple's review"},
            first_line="Waits on: Apple's review")


def agreed_lists(led, keys: list[str]) -> list[list[str]]:
    return [led.get(f"board:{k}").data["outcomes"]["agreed"] for k in keys]


def test_stk_5765_a_list_is_asked_where_no_other_check_asks_so_a_release_for_a_wait_agrees_no_list(pol):
    """The oldest request that carries the list waits on an outside party, and check 3 asks there (`release`: it
    waits as it is). The list is asked on the next one, and the `release` said for the wait agrees no list."""
    b, led = Board(), SQLiteLedger()
    waits(b, "WX-5700")
    request(b, "WX-5701", at=0.01, outcomes=SHAPED)
    request(b, "WX-5702", at=0.02, outcomes=SHAPED)
    run(pol, led, b, 1, first=True)
    assert [ref for ref, _, _ in posts(b)] == ["WX-5700"]
    added = [*SHAPED, "Runs without a person"]
    b.add("issue.comment", "WX-5702", 2, PLANNER, text="Started.", project="Mandately", outcomes_block=block(added))
    run(pol, led, b, 3)
    ((ref, text, _),) = posts(b)[1:]
    assert ref == "WX-5701" and text.startswith("ASK (release): The outcome list of Mandately changed.")
    assert "3 open requests carry the list as agreed before: WX-5700, WX-5701 and WX-5702." in \
        found(led, "serves_outcome")[0].reason
    b.add("issue.comment", "WX-5700", 4, text="release")
    run(pol, led, b, 5)
    assert agreed_lists(led, ["WX-5700", "WX-5701", "WX-5702"]) == [SHAPED] * 3
    assert not [t for t in led.transitions() if t.rule == "outcomes.agreed"]
    assert len(led.get("project:Mandately").data[checks.OPEN]) == 1
    b.add("issue.comment", "WX-5701", 6, text="release")
    run(pol, led, b, 7)
    assert agreed_lists(led, ["WX-5700", "WX-5701", "WX-5702"]) == [added] * 3
    run(pol, led, b, 30)
    assert len(posts(b)) == 2 and len(found(led, "serves_outcome")) == 1


def test_stk_5765_a_list_whose_every_request_has_another_ask_is_asked_once_one_is_clear(pol):
    """The one request that carries the list waits, with check 3's ask on it: the list waits too, and is asked there
    once, when the wait is lifted."""
    b, led = Board(), SQLiteLedger()
    waits(b, "WX-5700")
    run(pol, led, b, 1, first=True)
    added = [*SHAPED, "Runs without a person"]
    b.add("issue.comment", "WX-5700", 2, PLANNER, text="Started.", project="Mandately", outcomes_block=block(added))
    run(pol, led, b, 3)
    run(pol, led, b, 4)
    assert len(posts(b)) == 1 and found(led, "serves_outcome") == []
    b.add("issue.comment", "WX-5700", 5, text="release")             # for the wait: it agrees no list
    run(pol, led, b, 6)
    assert agreed_lists(led, ["WX-5700"]) == [SHAPED] and found(led, "serves_outcome") == []
    b.add("issue.created", "WX-5700", 7, first_line="Ready to release", impact="D", project="Mandately",
          creator=ANN, metadata={"ledger_kind": "request"})           # the wait is lifted
    run(pol, led, b, 8)
    run(pol, led, b, 9)
    ((ref, text, _),) = posts(b)[1:]
    assert ref == "WX-5700" and text.startswith("ASK (release): The outcome list of Mandately changed.")
    b.add("issue.comment", "WX-5700", 10, text="release")
    run(pol, led, b, 11)
    assert agreed_lists(led, ["WX-5700"]) == [added]
    run(pol, led, b, 30)
    assert len(posts(b)) == 2


def test_stk_5765_settle_closes_the_ask_of_the_finding_that_went_on_the_issue_it_was_asked_on(pol):
    """A project's row can keep findings asked on two requests: the one that no longer holds closes its own ask,
    looked up on its own request, whichever finding the row keeps last."""
    b, led = Board(), SQLiteLedger()
    keys = many(b, 2)
    run(pol, led, b, 1, first=True)
    b.add("issue.comment", keys[1], 2, PLANNER, text="Started.", project="Mandately", outcomes_block=block(SHAPED[1:]))
    run(pol, led, b, 3)
    (ask,) = led.rows(kind="ask")
    assert ask.refs == [f"board:{keys[0]}"] and ask.state == "open"
    row = led.get("project:Mandately")
    ((fid, kept),) = row.data[checks.OPEN].items()
    other = checks.Finding.of({**kept, "request": keys[1], "act": {"agree": SHAPED[2:]}})
    row.data[checks.OPEN][other.id] = other.kept(T0 + timedelta(hours=3))        # kept after it, on another request
    led.put(row)
    checks.settle([other], pol, led, T0 + timedelta(hours=4))
    assert list(led.get("project:Mandately").data[checks.OPEN]) == [other.id]
    assert led.get(ask.id).state == "moved"


# --- STK-3316: a word does no more than the person meant ------------------------------------------------------------
APP = ["The latest iOS version is live", "The 3D viewer shows each step's parts on a phone", "The PDF passes a look",
       "Every surface has a device check", "The Android app is live"]


def viewer(b: Board, at: float = 0) -> None:
    """STK-3208's shape (2026-11-12): an agent files a class C request in a project with a 5-item list, a person
    releases it, and an agent files its one item, class C, and plans it to serve outcome item 2."""
    b.add("issue.created", "WX-3208", at, LEAD, title="WX-3208: the viewer draws own colours", status="backlog",
          impact="C", project="App", creator=LEAD.id, first_line="Ready to release (impact C)",
          metadata={"ledger_kind": "request"}, outcomes_block=block(APP))
    b.add("issue.comment", "WX-3208", at + 0.5, text="release")
    b.add("issue.created", "WX-3220", at + 1, LEAD, title="WX-3220: build", status="todo", impact="C", project="App",
          creator=LEAD.id, parent="WX-3208", metadata={"role": "Planner"}, outcomes_block=block(APP))
    plan(b, "WX-3208", at + 1.5, [f"1. WX-3220 for Planner, serves 2: {APP[1]}"])


def test_release_on_the_ask_about_unserved_items_lets_the_plan_go_on_and_only_drop_drops_them(pol):
    """STK-3208's shape, instance 8 of STK-3289: the outcome ask named 4 items the plan did not serve, and a person said
    `release` to get the work moving; that dropped the 4 from the list later plans are checked against. A `release`
    now lets the plan go on and leaves the list as agreed; `drop`, the ask's own reply, takes the items off."""
    b, led = Board(), SQLiteLedger()
    request(b, "WX-3209", outcomes=SHAPED)
    for n in (1, 2, 3):
        item(b, f"WX-4{n}", "WX-3209", 0.5, outcomes_block=block(SHAPED))
    plan(b, "WX-3209", 1, [f"{n}. WX-4{n} for Planner, serves {n}: {SHAPED[n - 1]}" for n in (1, 2, 3)])
    run(pol, led, b, 2, first=True)
    for k in ("WX-42", "WX-43"):
        b.add("issue.status", k, 3, PLANNER, **{"from": "todo", "to": "cancelled"})
    run(pol, led, b, 4)
    ((ref, text, _),) = b.posted
    b.add("issue.comment", "WX-3209", 5, text="release")
    r = run(pol, led, b, 6)
    oc = led.get("board:WX-3209").data["outcomes"]
    assert (oc["dropped"], oc["agreed"]) == ([], SHAPED), "a release keeps the list as agreed"
    assert ref == "WX-3209" and "- `release`: the plan goes on, and the outcome list stays as agreed\n" in text
    assert not [t for t in led.transitions("board:WX-3209") if t.rule.startswith("outcomes.agreed")]
    (ask,) = led.rows(kind="ask")
    assert (ask.state, ask.data["word"]) == ("answered", "release") and r.posted == 0
    assert ("WX-41", PLANNER.id) in b.given, "the work starts"
    run(pol, led, b, 7)
    assert len(posts(b)) == 1 and len(found(led)) == 1, "the same finding asks no more"

    # the same plan asked again after another cancel: `drop` takes the items off the list
    b.add("issue.status", "WX-41", 8, PLANNER, **{"from": "in_progress", "to": "cancelled"})
    run(pol, led, b, 9)
    assert len(posts(b)) == 2
    b.add("issue.comment", "WX-3209", 10, text="drop: these wait for next quarter")
    run(pol, led, b, 11)
    oc = led.get("board:WX-3209").data["outcomes"]
    assert oc["dropped"] == SHAPED[:3] and oc["agreed"] == SHAPED
    (agreed,) = [t for t in led.transitions("board:WX-3209") if t.rule == "outcomes.agreed"]
    assert agreed.reason.startswith(f"{ANN} said `drop`. These leave the outcome list: Multica as the board;")
    assert [(a.state, a.data["word"]) for a in sorted(led.rows(kind="ask"), key=lambda a: a.opened)] == [
        ("answered", "release"), ("answered", "drop")]


def test_drop_from_someone_who_may_not_release_or_with_no_ask_open_drops_nothing(pol):
    b, led = Board(), SQLiteLedger()
    viewer(b)
    b.add("issue.comment", "WX-3208", 2, text="drop")       # no ask about unserved items is open
    b.add("issue.comment", "WX-3208", 2.5, PLANNER, text="drop")
    run(pol, led, b, 3, first=True)
    assert led.get("board:WX-3208").data["outcomes"]["dropped"] == []
    assert not [t for t in led.transitions("board:WX-3208") if t.rule == checks.DROPPED]


def test_an_item_of_a_released_request_that_serves_an_outcome_item_is_given_without_a_second_word(pol):
    """STK-3220's shape, instance 8 of STK-3289: the Lander's brief read the item as waiting for a `release` after
    a person released its request, so they said it again. With classes.yml `released_with_parent` off (the default
    pack), an item needed its own release; one on its request's plan that names an outcome item is released with the
    request now, for the watch's dispatch and the brief alike. One that names nothing still waits (check 1(a))."""
    from mandately.core import brief, engine
    b, led = Board(), SQLiteLedger()
    viewer(b)
    b.add("issue.created", "WX-3221", 1, LEAD, title="WX-3221: build", status="todo", impact="C", project="App",
          creator=LEAD.id, parent="WX-3208", metadata={"role": "Planner"}, outcomes_block=block(APP))
    plan(b, "WX-3208", 1.75, ["2. WX-3221 for Planner: mirror it on the web"])
    assert not pol.released_with_parent
    run(pol, led, b, 2, first=True)
    assert b.given == [("WX-3220", PLANNER.id)], "given out on the request's release alone"
    assert brief.stops(led.get("board:WX-3220"), pol, led) == []
    assert engine._released_in("board:WX-3220", None, pol, led) == ["board:WX-3220", "board:WX-3208"]
    assert brief.stops(led.get("board:WX-3221"), pol, led) == [(pol.rule("classes.C.start"),
                                                                "It waits for a `release` before work starts.")]
    (t,) = found(led)
    assert t.row_id == "board:WX-3221", "an item that serves nothing still asks for its own word"
    # the agents' tools replay the board (core.brief `replay`, the lineage since STK-3219): the same reading
    replayed = brief.replay(sorted(b.held, key=lambda e: e.at), pol)
    assert brief.stops(replayed.get("board:WX-3220"), pol, replayed) == []
    # nor is it in the inbox of the people who may release
    from mandately.core import intake
    assert [r.id for r in intake.waiting_release(pol, led, ANN)] == ["board:WX-3221"]


def test_dispatch_gives_no_agent_a_planned_item_that_serves_nothing_until_a_persons_release(pol):
    b, led = Board(), SQLiteLedger()
    request(b, "WX-7", outcomes=["The login works"])
    item(b, "WX-30", "WX-7", 0.5)
    item(b, "WX-31", "WX-7", 0.5)
    plan(b, "WX-7", 1, ["1. WX-30 for Planner, serves 1: Wire the form", "2. WX-31 for Planner: Mirror the login form"])
    run(pol, led, b, 2, first=True)
    (t,) = found(led)
    assert (t.row_id, t.reason) == ("board:WX-31", "WX-31 is on the plan for WX-7, and it serves no item of the "
                                                   "outcome list.")
    assert b.given == [("WX-30", PLANNER.id)] and len(b.posted) == 1, "WX-30 serves 1, so it goes"
    assert b.posted[0][1].endswith("If no answer: no agent gets WX-31. It waits for your word.\n"
                                   "Reply: `hold` or `release`.")
    b.add("issue.comment", "WX-31", 3, text="release")
    b.add("issue.status", "WX-30", 3, PLANNER, **{"from": "todo", "to": "done"})   # frees the Planner's one slot
    run(pol, led, b, 4)
    assert b.given == [("WX-30", PLANNER.id), ("WX-31", PLANNER.id)] and len(posts(b)) == 1
    (ask,) = led.rows(kind="ask")
    assert ask.state == "answered"


def test_the_board_connection_sends_a_projects_outcomes_block_and_the_watch_keeps_its_list():
    description = "Wexby Labs, first trial.\n\n## Outcomes\nstage: new development\noutcome:\n- One\n- Two\n\n## Notes\nx"
    assert multica.outcomes_block(description) == "## Outcomes\nstage: new development\noutcome:\n- One\n- Two"
    assert multica.outcomes_block("No block here") == ""
    led = SQLiteLedger()
    ev = Event("board", "issue.comment", T0, "WX-1", PERSON,
               {"project": "Trial", "outcomes_block": multica.outcomes_block(description)}, id="x")
    checks.note(ev, led)
    assert checks.outcome_list("Trial", led) == ["One", "Two"]
    checks.note(Event("board", "issue.comment", T0, "WX-1", PERSON, {"project": "Trial", "outcomes_block": ""},
                      id="y"), led)
    assert checks.outcome_list("Trial", led) == [] and checks.outcome_list("Other", led) is None


# --- the pack ---------------------------------------------------------------------------------------------------------
DEFAULT = yaml.safe_load((PACKS / "default" / "playbooks.yml").read_text())


@pytest.mark.parametrize("edit,needle", [
    (lambda d: d["marks"].update(waits=1), "playbooks.yml: `marks` takes `kind`, `playbook`, `serves`, `due`, "
                                               "`after`"),
    (lambda d: d["marks"].update(after=""), "playbooks.yml: marks.after is a board metadata key, such as after"),
    (lambda d: d["marks"].update(ship="rollout"), "playbooks.yml: marks.ship maps a board metadata key to the value"),
    (lambda d: d["marks"].update(host={"ledger_kind": True}), "playbooks.yml: marks.host.ledger_kind is the value"),
    (lambda d: d.update(checks=["serves_outcome", "live_path"]),
     "playbooks.yml: checks: `build_waits_on_building` is missing"),
    (lambda d: d.update(checks=[*checks.CHECKS, "budget"]), "playbooks.yml: checks: `budget` is not a check"),
    (lambda d: d.update(checks="all"), "playbooks.yml: `checks` lists the checks every plan change runs"),
    (lambda d: d.update(checks=d["checks"][1:]), "playbooks.yml: checks: each of the 3 checks has one row"),
    (lambda d: d["checks"][0].update(when=["not live_path"]), "playbooks.yml: checks: each of the 3 checks has one row"),
    (lambda d: d["checks"].insert(0, {"when": [], "then": "none", "why": "nothing"}),
     "playbooks.yml: checks: each of the 3 checks has one row"),
    (lambda d: d["checks"].pop(), "playbooks.yml: checks: each of the 3 checks has one row"),
    (lambda d: d["checks"][0].update(when=["not budget"]), "playbooks.yml: checks[0].when"),
    (lambda d: d["checks"].insert(0, "live_path"), "playbooks.yml: checks: each of the 3 checks has one row"),
])
def test_a_mistake_in_the_marks_or_the_checks_names_the_file_and_the_key(tmp_path, edit, needle):
    import copy
    d = tmp_path / ".mandately"
    shutil.copytree(PACKS / "default", d)
    doc = copy.deepcopy(DEFAULT)
    edit(doc)
    (d / "playbooks.yml").write_text(yaml.safe_dump(doc, sort_keys=False))
    with pytest.raises(policy.PolicyError) as e:
        policy.load(d)
    assert e.value.args[0].startswith(needle), e.value.args[0]


def test_both_packs_name_the_three_checks_and_their_wait_marks():
    for pack, ship in (("default", {"playbook": ("rollout",)}), (OWN, {"ledger_kind": ("ship",)})):
        folder = OWN_RULES if pack == OWN else PACKS / pack
        if not folder.is_dir():
            continue                            # the operating team's own rules are absent
        pb = policy.load(folder).playbooks
        assert pb.ship == ship and pb.waits == {"after": "after", "waits_on": "waiting_on", "parked": "parked",
                                                "until": "start_date", "more_lands": "more_lands",
                                                "land_after": "land_after", "after_kind": "after_kind",
                                                "public_pr": "public_pr"}
        assert pb.checks == playbooks.PLAN_CHECKS        # the default pack's rows; a list of the names reads as them


def test_a_plan_whose_every_item_is_cancelled_asks_whether_its_request_closes(pol):
    """A request with no outcome list: once every item of its plan is cancelled and the request is open, the plan serves
    nothing, and the check asks once whether the request closes (core.checks `_outcomes`)."""
    b, led = Board(), SQLiteLedger()
    request(b, "WX-50")
    item(b, "WX-51", "WX-50", 0.5)
    item(b, "WX-52", "WX-50", 0.5)
    plan(b, "WX-50", 1, ["1. WX-51 for Planner: a build", "2. WX-52 for Planner: a build"])
    run(pol, led, b, 2, first=True)
    assert found(led) == []
    for k in ("WX-51", "WX-52"):
        b.add("issue.status", k, 3, PLANNER, **{"from": "todo", "to": "cancelled"})
    run(pol, led, b, 4)
    run(pol, led, b, 5)
    (t,) = found(led)
    assert t.reason == "Every item of the plan for WX-50 is cancelled, and WX-50 is open."
