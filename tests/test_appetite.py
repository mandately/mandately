"""STK-3028, per phase since STK-3093: a request whose phase has passed its appetite is held and its people asked,
before more runs are spent. The control plane's appetite duty (tools/release_guard.py) carried over with one appetite
per phase: a planner's run on the request is the plan's until the first issue under it starts, every other run the
build's (core.zoom `runs_by_phase`); a phase is held on its run past its own appetite, never on the phases' sum; one
ask names the phase and its count; `appetite 20` from a person who holds `release` gives the phase the request is in
20 runs and starts both counts again, `release` starts them again at the playbook's; anyone else's changes nothing; a
run a person's word alone woke is not counted. Against a board in memory, through `watch.run_once`: no test touches
the network."""
from __future__ import annotations

import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
import yaml

from mandately.core import appetite, commands, engine, plans, policy, roles, watch, zoom
from mandately.core.events import Actor, Event
from mandately.core.ledger import SQLiteLedger
from mandately.evidence import chain
from conftest import FakeBoard, no_default

PACKS = Path(__file__).resolve().parents[1] / "src" / "mandately" / "packs"
T0 = datetime(2026, 11, 9, 9, 0, tzinfo=timezone.utc)
ANN = "ann@wexby.example"
BO = "bo@wexby.example"
PERSON = Actor(ANN, "Ann")
OTHER = Actor(BO, "Bo")
PLANNER = Actor("agent-planner", "Planner", "agent")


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

    def add(self, kind: str, ref: str, at: float, who: Actor = PERSON, eid: str | None = None, **data) -> str:
        self.n += 1
        eid = eid or f"e{self.n}"
        self.held.append(Event("board", kind, T0 + timedelta(hours=at), ref, who, data, id=eid))
        return eid

    def events(self, since, until=None):
        return [e for e in self.held if since <= e.at < until]

    def people(self):
        return [PERSON, OTHER, PLANNER]

    def comment(self, ref, text, mention=()):
        self.posted.append((ref, text, list(mention)))
        return f"c{len(self.posted)}"

    def assign(self, ref, who):
        self.given.append((ref, who))


def _pack(tmp_path: Path, cut: dict | None) -> policy.PolicySet:
    d = tmp_path / ".mandately"
    shutil.copytree(PACKS / "default", d)
    (d / "people.yml").write_text(f"owner: [{ANN}]\nroles:\n  release: [{ANN}]\n  go: [{ANN}, {BO}]\n  ship: [{ANN}]\n"
                                  "agents: [agent-planner]\n")
    if cut:
        doc = yaml.safe_load((d / "playbooks.yml").read_text())
        for ph in doc["playbooks"]["change"]["phases"]:
            if ph.get("appetite"):
                ph["appetite"] = cut[ph["name"]]
        (d / "playbooks.yml").write_text(yaml.safe_dump(doc, sort_keys=False))
    return policy.load(d)


@pytest.fixture
def pol(tmp_path: Path) -> policy.PolicySet:
    """The default pack, with the change playbook's appetites cut to 1 to plan and 2 to build."""
    return _pack(tmp_path, {"plan": 1, "build": 2})


@pytest.fixture
def shipped(tmp_path: Path) -> policy.PolicySet:
    """The default pack's appetites as they ship: 3 to plan and 12 to build."""
    return _pack(tmp_path, None)


def run(pol, led, board, hours: float, first: bool = False, writes: policy.Writes | None = None) -> watch.PassResult:
    return watch.run_once(pol, led, board, start=T0 - timedelta(minutes=5) if first else None,
                          now=T0 + timedelta(hours=hours), writes=writes)


def planned(b: Board, playbook: str | None = "change") -> None:
    """WX-7, class D (it starts alone), filed by Ann and marked with its playbook; two items the Planner filed and
    planned for itself."""
    md = {"ledger_kind": "request", **({"playbook": playbook} if playbook else {})}
    b.add("issue.created", "WX-7", 0, title="WX-7: the login page", status="todo", impact="D", creator=ANN,
          first_line="Ready to release", metadata=md)
    for key in ("WX-30", "WX-31"):
        b.add("issue.created", key, 0.5, PLANNER, title=f"{key}: a build", status="todo", impact="D",
              creator=PLANNER.id, parent="WX-7", metadata={"ledger_kind": "build"})
    b.add("issue.comment", "WX-7", 1, PLANNER, text="Plan for WX-7, in order:\n1. WX-30 for Planner: Wire the form\n"
          f"2. WX-31 for Planner: Mirror the form\n\n{plans.FOOT}\n\n{plans.MARK}")


def ran(b: Board, ref: str, task: str, at: float, woke: str | None = None, agent: str = PLANNER.id) -> None:
    """One agent run on `ref`, started and finished; `woke`: the comment that woke it, alone. `agent` is the run's
    agent: `Planner`, a role of the register that may plan, makes a run on the request the plan's until an issue under
    it starts; the default, `agent-planner`, is no role's, so its runs are the build's."""
    why = {"trigger": "comment", "trigger_comment": woke, "delivered": [woke]} if woke else {"trigger": "assignment"}
    data = {"job_id": task, "request": ref, "agent": agent, "runner": "multica", **why}
    b.add("run.started", f"{ref}/runs/{task}", at, PLANNER, eid=f"run:{task}:started", **data)
    b.add("run.finished", f"{ref}/runs/{task}", at + 0.1, PLANNER, eid=f"run:{task}:finished", outcome="ok",
          minutes=5, **data)


def planning(b: Board, n: int, at: float = 1.2) -> None:
    """`n` plan runs on WX-7 by the Planner, a tenth of an hour apart from hour `at`."""
    for i in range(n):
        ran(b, "WX-7", f"p{at}-{i}", at + i * 0.1, agent="Planner")


def spent(b: Board, pol, led, at: float = 3) -> watch.PassResult:
    """WX-30 given, then one plan run on WX-7 (the plan's 1) and three on WX-30 (one past the build's 2), and WX-30
    done, so the Planner's slot is free."""
    planned(b)
    run(pol, led, b, 2, first=True)
    assert b.given == [("WX-30", PLANNER.id)]
    ran(b, "WX-7", "r1", at, agent="Planner")
    ran(b, "WX-30", "r2", at + 0.2)
    ran(b, "WX-30", "r3", at + 0.3)
    ran(b, "WX-30", "r4", at + 0.4)
    b.add("issue.status", "WX-30", at + 0.6, PLANNER, **{"from": "todo", "to": "done"})
    return run(pol, led, b, at + 1)


def holds(led) -> list:
    return [t for t in led.transitions("board:WX-7") if t.event.startswith(appetite.HOLD)]


def phases(c: appetite.Count) -> dict[str, tuple[int, int]]:
    return {p.name: (p.runs, p.appetite) for p in c.phases}


def test_the_run_past_the_build_appetite_holds_and_one_ask_names_the_phase_and_its_count(pol):
    b, led = Board(), SQLiteLedger()
    r = spent(b, pol, led)
    assert r.held == ["WX-7: 3 of 2 to build"] and r.assigned == 0
    assert b.given == [("WX-30", PLANNER.id)], "WX-31 waits: nothing more is handed over"
    (t,) = holds(led)
    assert (t.rule, t.verdict, t.actor_type, t.at) == ("command.hold", "proceed", "bot", T0 + timedelta(hours=4))
    assert t.reason.startswith("Held at 3 agent runs to build since its first run: its build appetite is 2, from its "
                               "playbook `change`.")
    assert engine.held(["board:WX-7"], led) == "mandately"
    ((ref, text, who),) = b.posted
    assert (ref, who) == ("WX-7", [ANN])
    assert text.startswith(
        "ASK (release): WX-7 has passed its build appetite of 2 agent runs and is held. How should it go on?\n"
        "3 agent runs to build since its first run, on WX-7 and the issues below it. Its build appetite is 2, from its "
        "playbook `change`. A planner's run on WX-7 is the plan's until the first issue below it starts; every other "
        "run is the build's. Runs a person's word alone woke are not counted. (playbooks.appetite@")
    assert text.endswith(
        "Options:\n"
        "- `appetite <n>`: WX-7 gets n more agent runs to build from now and goes on, such as `appetite 10`\n"
        "- `release`: WX-7 goes on, and each count starts again at its playbook's 1 to plan, 2 to build\n"
        "- `hold`: WX-7 stays held, and nothing more runs on it until someone says otherwise\n"
        "Recommended: none (it depends on what its last runs did, so read them first)\n\n"
        "If no answer: WX-7 stays held: none of its items goes to an agent and no agent run starts on it.\n"
        "Reply: `appetite <n>` or `release` or `hold`.")
    (ask,) = led.rows(kind="ask")
    assert (ask.state, ask.data["needs"], ask.data["who"]) == ("open", "release", [ANN])
    again = run(pol, led, b, 6)                 # an equal ask stands: none more, and still nothing given
    assert (again.held, len(b.posted), b.given, len(holds(led))) == ([], 1, [("WX-30", PLANNER.id)], 1)
    assert chain.verify(led.chain()) == []


def test_the_hold_says_it_is_the_appetite_s_in_its_data_never_in_its_event_id(pol, tmp_path):
    """STK-3335: the appetite's hold carries who said it (engine HELD_BY) in its data, and `standing_hold` reads it
    there: the same once the hold's id says nothing, and on a ledger from before schema 4, filled from the id."""
    from conftest import aged
    b, led = Board(), SQLiteLedger()
    spent(b, pol, led)
    (t,) = holds(led)
    assert t.data == {engine.HELD_BY: appetite.HOLDER}

    def standing(ledger):
        h = appetite.standing_hold(ledger.get("board:WX-7"), ledger, pol)
        return h and (h.at, h.reason)
    assert standing(led) == (t.at, t.reason)
    assert standing(aged(led, tmp_path / "old.db")) == (t.at, t.reason)
    led.db.execute("UPDATE transitions SET event = 'x:' || seq WHERE rule = 'command.hold'")
    assert standing(led) == (t.at, t.reason)


def test_each_phase_is_held_against_its_own_appetite_never_their_sum(pol):
    """1 plan run and 2 build runs: each phase at its appetite, 3 in all, as many as the old summed budget held at."""
    b, led = Board(), SQLiteLedger()
    planned(b)
    planning(b, 1)
    run(pol, led, b, 2, first=True)
    ran(b, "WX-30", "r2", 3)
    ran(b, "WX-30", "r3", 3.2)
    r = run(pol, led, b, 4)
    assert r.held == [] and holds(led) == [] and b.posted == []
    assert phases(appetite.counts(pol, led)["WX-7"]) == {"plan": (1, 1), "build": (2, 2)}


def test_the_run_past_the_plan_appetite_holds_before_the_build_starts(pol):
    b, led = Board(), SQLiteLedger()
    planned(b)
    planning(b, 1)
    assert run(pol, led, b, 2, first=True).held == [], "the plan at its appetite: the build goes on"
    assert b.given == [("WX-30", PLANNER.id)]
    planning(b, 1, at=2.5)                      # WX-30 is given, not started: still the plan's
    r = run(pol, led, b, 3)
    assert r.held == ["WX-7: 2 of 1 to plan"]
    assert phases(appetite.counts(pol, led)["WX-7"]) == {"plan": (2, 1), "build": (0, 2)}
    ((_, text, _),) = b.posted
    assert text.startswith(
        "ASK (release): WX-7 has passed its plan appetite of 1 agent runs and is held. How should it go on?\n"
        "2 agent runs to plan since its first run, on WX-7 and the issues below it. Its plan appetite is 1, from its "
        "playbook `change`.")
    assert "- `appetite <n>`: WX-7 gets n more agent runs to plan from now and goes on" in text


def test_a_planners_run_after_the_first_issue_started_is_the_builds(pol):
    b, led = Board(), SQLiteLedger()
    planned(b)
    planning(b, 1)
    run(pol, led, b, 2, first=True)
    b.add("issue.status", "WX-30", 2.2, PLANNER, **{"from": "todo", "to": "in_progress"})
    planning(b, 2, at=2.5)                      # the Planner on WX-7 again, once WX-30 started: the build's
    assert run(pol, led, b, 3).held == []
    assert phases(appetite.counts(pol, led)["WX-7"]) == {"plan": (1, 1), "build": (2, 2)}


@pytest.mark.parametrize("plan,build,held", [(3, 12, []), (4, 0, ["WX-7: 4 of 3 to plan"]),
                                             (3, 13, ["WX-7: 13 of 12 to build"])])
def test_the_shipped_change_playbook_holds_on_the_4th_plan_run_or_the_13th_build_run(shipped, plan, build, held):
    """3 to plan and 12 to build: 15 runs in all hold nothing; the 4th plan run or the 13th build run holds."""
    b, led = Board(), SQLiteLedger()
    planned(b)
    planning(b, plan)
    for i in range(build):
        ran(b, "WX-30", f"r{i}", 1.6 + i * 0.01)
    assert run(shipped, led, b, 2, first=True).held == held
    assert appetite.budget("change", shipped) == {"plan": 3, "build": 12}


def test_the_count_by_phase_is_zooms(pol):
    """Without a word that restarts it, each phase's count is core.zoom's `runs_by_phase`, the request's and its
    issues' added up."""
    b, led = Board(), SQLiteLedger()
    planned(b)
    planning(b, 2)
    run(pol, led, b, 2, first=True, writes=policy.Writes())
    ran(b, "WX-30", "r2", 3)
    planning(b, 1, at=3.5)
    ran(b, "WX-31", "r3", 4)
    run(pol, led, b, 5, writes=policy.Writes())
    by = zoom.runs_by_phase(pol, led, roles.pack())
    assert by == {("WX-7", "plan"): 2, ("WX-7", "build"): 1, ("WX-30", "build"): 1, ("WX-31", "build"): 1}
    want = {ph: sum(n for (_, p), n in by.items() if p == ph) for ph in appetite.PHASES}
    assert {p.name: p.runs for p in appetite.counts(pol, led)["WX-7"].phases} == want == {"plan": 2, "build": 3}


def test_appetite_20_after_a_build_hold_gives_the_build_20_and_starts_both_counts_again(pol):
    b, led = Board(), SQLiteLedger()
    spent(b, pol, led)
    b.add("issue.comment", "WX-7", 5, text="appetite 20: one more pass on the form")
    r = run(pol, led, b, 6)
    assert engine.held(["board:WX-7"], led) is None and r.held == []
    assert b.given == [("WX-30", PLANNER.id), ("WX-31", PLANNER.id)], "the hold lifted: WX-31 goes"
    (ask,) = led.rows(kind="ask")
    assert (ask.state, ask.outcome, ask.data["word"], ask.data["by"]) == ("answered", "appetite", "appetite", ANN)
    c = appetite.counts(pol, led)["WX-7"]
    assert (phases(c), c.said, c.since.rule) == ({"plan": (0, 1), "build": (0, 20)}, 20, "command.appetite")
    assert [p.said for p in c.phases] == [False, True]
    for i in range(20):                         # 20 runs: at the build's 20, nothing is held
        ran(b, "WX-31", f"s{i}", 7 + i * 0.2)
    assert run(pol, led, b, 12).held == [] and len(b.posted) == 1
    ran(b, "WX-31", "s20", 13)                  # the 21st: held again, and asked again, naming the word
    assert run(pol, led, b, 14).held == ["WX-7: 21 of 20 to build"]
    assert len(b.posted) == 2 and b.posted[1][1].startswith(
        "ASK (release): WX-7 has passed its build appetite of 20 agent runs and is held. How should it go on?\n"
        "21 agent runs to build since the `appetite 20` of 9 November 2026, 14:00 UTC, on WX-7 and the issues below "
        f"it. Its build appetite is 20, from the `appetite 20` {ANN} said.")


def test_appetite_after_a_plan_hold_gives_the_plan_its_runs_and_the_build_keeps_its_playbooks(pol):
    b, led = Board(), SQLiteLedger()
    planned(b)
    planning(b, 2)
    assert run(pol, led, b, 2, first=True).held == ["WX-7: 2 of 1 to plan"]
    b.add("issue.comment", "WX-7", 3, text="appetite 2")
    run(pol, led, b, 4)
    c = appetite.counts(pol, led)["WX-7"]
    assert phases(c) == {"plan": (0, 2), "build": (0, 2)} and [p.said for p in c.phases] == [True, False]
    planning(b, 2, at=4.5)                      # the plan's 2 from the word: nothing held
    assert run(pol, led, b, 5).held == []
    planning(b, 1, at=5.5)
    assert run(pol, led, b, 6).held == ["WX-7: 3 of 2 to plan"]


def test_release_starts_both_counts_again_at_the_playbooks_appetites(pol):
    b, led = Board(), SQLiteLedger()
    spent(b, pol, led)
    b.add("issue.comment", "WX-7", 5, text="release")
    assert run(pol, led, b, 6).held == []
    assert led.get(next(iter(led.rows(kind="ask"))).id).state == "answered"
    c = appetite.counts(pol, led)["WX-7"]
    assert (phases(c), c.said, c.since.rule) == ({"plan": (0, 1), "build": (0, 2)}, None, "command.release")
    assert b.given[-1] == ("WX-31", PLANNER.id)
    ran(b, "WX-31", "s1", 7)
    ran(b, "WX-31", "s2", 7.2)
    assert run(pol, led, b, 8).held == []
    ran(b, "WX-31", "s3", 8.5)
    assert run(pol, led, b, 9).held == ["WX-7: 3 of 2 to build"]


def test_release_after_appetite_gives_the_phase_its_playbooks_appetite_again(pol):
    b, led = Board(), SQLiteLedger()
    spent(b, pol, led)
    b.add("issue.comment", "WX-7", 5, text="appetite 20")
    run(pol, led, b, 6)
    b.add("issue.comment", "WX-7", 7, text="release")
    run(pol, led, b, 8)
    c = appetite.counts(pol, led)["WX-7"]
    assert (phases(c), c.said, [p.said for p in c.phases]) == ({"plan": (0, 1), "build": (0, 2)}, None,
                                                               [False, False])


@pytest.mark.parametrize("word,ask", [("go", "open"), ("ship", "open")])
def test_a_go_or_a_ship_leaves_the_hold_standing(pol, word, ask):
    """Only `release` and `appetite` lift a hold (lifecycle.yml `hold.lifted_by`, the control plane's rule): before
    STK-3464 a `go` lifted it, and the next pass held the request again. Neither is a word the release ask takes
    (cp/intake.py:1586-1591): before STK-3557 a `go` closed it, and the hold stood with no ask open. It stays open, and
    none is posted again."""
    b, led = Board(), SQLiteLedger()
    spent(b, pol, led)
    b.add("issue.comment", "WX-7", 5, text=word)
    r = run(pol, led, b, 6)
    assert (r.held, len(holds(led)), engine.held(["board:WX-7"], led, pol)) == ([], 1, "mandately")
    assert b.given == [("WX-30", PLANNER.id)], "WX-31 still waits"
    r = run(pol, led, b, 7)
    assert (r.held, r.posted, len(b.posted), engine.held(["board:WX-7"], led, pol)) == ([], 0, 1, "mandately")
    assert [a.state for a in led.rows(kind="ask")] == [ask]


def test_a_hold_answers_the_ask_and_it_stays_held_without_a_new_one(pol):
    b, led = Board(), SQLiteLedger()
    spent(b, pol, led)
    b.add("issue.comment", "WX-7", 5, text="hold")
    r = run(pol, led, b, 6)
    assert (r.held, len(b.posted), engine.held(["board:WX-7"], led)) == ([], 1, ANN)
    (ask,) = led.rows(kind="ask")
    assert ask.state == "held"


@pytest.mark.parametrize("who,text,why", [
    (OTHER, "appetite 20", f"{BO} said `appetite` without holding `release`."),
    (PLANNER, "appetite 20", "agent-planner is not a person; only a person may say `appetite`."),
    (PERSON, "appetite 0", f"{ANN} said `appetite 0`: it takes a whole number of agent runs, 1 or more, such as "
                           "`appetite 20`."),
])
def test_an_appetite_from_anyone_without_release_or_of_no_runs_is_refused_and_changes_nothing(pol, who, text, why):
    b, led = Board(), SQLiteLedger()
    spent(b, pol, led)
    b.add("issue.comment", "WX-7", 5, who, text=text)
    run(pol, led, b, 6)
    (t,) = [t for t in led.transitions("board:WX-7") if t.rule == "command.appetite"]
    assert (t.verdict, t.reason) == ("refuse", why)
    assert engine.held(["board:WX-7"], led) == "mandately" and b.given == [("WX-30", PLANNER.id)]
    (ask,) = led.rows(kind="ask")
    assert ask.state == "open" and len(b.posted) == 1
    assert led.marks(engine.APPETITE_MARK) == {}


def test_runs_a_persons_word_alone_woke_are_not_counted(pol):
    b, led = Board(), SQLiteLedger()
    planned(b)
    run(pol, led, b, 2, first=True)
    ran(b, "WX-30", "r1", 3)
    ran(b, "WX-30", "r2", 3.2)
    said = b.add("issue.comment", "WX-30", 3.4, text="go")     # wakes the Planner on WX-30 with nothing to do
    ran(b, "WX-30", "w1", 3.5, woke=said)
    ran(b, "WX-30", "w2", 3.7, woke=said)
    assert run(pol, led, b, 4).held == []
    assert led.get("board:WX-30/runs/w1").data["woken_by"] == "word"
    assert phases(appetite.counts(pol, led)["WX-7"]) == {"plan": (0, 1), "build": (2, 2)}
    ran(b, "WX-30", "r3", 5)
    assert run(pol, led, b, 6).held == ["WX-7: 3 of 2 to build"]


def test_a_request_without_a_playbook_runs_the_default_ones_appetite(pol):
    b, led = Board(), SQLiteLedger()
    planned(b, playbook=None)
    run(pol, led, b, 2, first=True)
    for i in range(5):
        ran(b, "WX-30", f"r{i}", 3 + i * 0.2)
    assert run(pol, led, b, 5).held == ["WX-7: 5 of 2 to build"]
    assert appetite.counts(pol, led)["WX-7"].playbook == "change" and "playbook" not in led.get("board:WX-7").data


def test_a_request_without_a_playbook_or_an_appetite_is_never_held(pol):
    b, led = Board(), SQLiteLedger()
    no_default(pol)
    planned(b, playbook=None)
    run(pol, led, b, 2, first=True)
    for i in range(5):
        ran(b, "WX-30", f"r{i}", 3 + i * 0.2)
    assert run(pol, led, b, 5).held == [] and appetite.counts(pol, led) == {} and b.posted == []
    assert appetite.budget("measurement", pol) is None and appetite.budget("incident", pol) is None
    assert appetite.budget("change", pol) == {"plan": 1, "build": 2} and appetite.budget("nothing", pol) is None


def test_an_appetite_on_a_phase_runs_are_not_attributed_to_holds_nothing(tmp_path):
    """Runs count to `plan` and `build` only (core.zoom): a playbook whose only appetite is on another phase has
    none to count against."""
    d = tmp_path / ".mandately"
    shutil.copytree(PACKS / "default", d)
    doc = yaml.safe_load((d / "playbooks.yml").read_text())
    for ph in doc["playbooks"]["change"]["phases"]:
        ph.pop("appetite", None)
        if ph["name"] == "review":
            ph["appetite"] = 1
    (d / "playbooks.yml").write_text(yaml.safe_dump(doc, sort_keys=False))
    assert appetite.budget("change", policy.load(d)) is None


def test_with_writes_off_nothing_is_held_or_asked(pol):
    b, led = Board(writes=False), SQLiteLedger()
    planned(b)
    run(pol, led, b, 2, first=True)
    for i in range(3):
        ran(b, "WX-30", f"r{i}", 3 + i * 0.2)
    assert run(pol, led, b, 5).held == [] and holds(led) == [] and b.posted == []
    assert appetite.counts(pol, led)["WX-7"].spent


def test_with_dispatch_on_and_asks_off_the_hold_stands_and_its_ask_goes_out_once_asks_is_on(pol):
    """A team that turns its writes on one at a time (STK-2984): the hold is a ledger record, so it does not wait for
    the `asks` write; only its ask does."""
    b, led = Board(), SQLiteLedger()
    only = policy.Writes(dispatch=True)
    planned(b)
    run(pol, led, b, 2, first=True, writes=only)
    assert b.given == [("WX-30", PLANNER.id)]
    ran(b, "WX-7", "r1", 3, agent="Planner")
    ran(b, "WX-30", "r2", 3.2)
    ran(b, "WX-30", "r3", 3.3)
    ran(b, "WX-30", "r4", 3.4)
    b.add("issue.status", "WX-30", 3.6, PLANNER, **{"from": "todo", "to": "done"})
    r = run(pol, led, b, 4, writes=only)
    assert (r.held, r.assigned, r.posted, r.unposted) == (["WX-7: 3 of 2 to build"], 0, 0, [])
    assert b.given == [("WX-30", PLANNER.id)], "WX-31 waits: nothing more is handed over"
    assert engine.held(["board:WX-7"], led) == "mandately" and len(holds(led)) == 1
    assert b.posted == [] and list(led.rows(kind="ask")) == []
    again = run(pol, led, b, 5, writes=only)            # asks still off: still held, nothing given, nothing asked
    assert (again.held, again.posted, b.posted, b.given) == ([], 0, [], [("WX-30", PLANNER.id)])
    on = run(pol, led, b, 6, writes=policy.Writes(asks=True, dispatch=True))    # the first pass with asks on
    assert (on.held, on.posted, on.assigned, len(holds(led))) == ([], 1, 0, 1)
    ((ref, text, who),) = b.posted
    assert (ref, who) == ("WX-7", [ANN])
    assert text.startswith("ASK (release): WX-7 has passed its build appetite of 2 agent runs and is held.")
    assert "3 agent runs to build since its first run" in text
    (ask,) = led.rows(kind="ask")
    assert ask.state == "open"
    assert run(pol, led, b, 7, writes=policy.Writes(asks=True, dispatch=True)).posted == 0 and len(b.posted) == 1
    assert chain.verify(led.chain()) == []


def test_a_closed_request_closes_its_open_ask_as_moved(pol):
    b, led = Board(), SQLiteLedger()
    spent(b, pol, led)
    b.add("issue.status", "WX-7", 5, **{"from": "todo", "to": "cancelled"})
    run(pol, led, b, 6)
    (ask,) = led.rows(kind="ask")
    assert (ask.state, ask.closed is not None) == ("moved", True)


@pytest.mark.parametrize("text,n", [("appetite 20", 20), ("**Appetite 30** - checking the logs", 30),
                                    ("`appetite 5`.", 5), ("appetite 0", 0)])
def test_the_appetite_word_reads_its_number(text, n):
    cmd = commands.parse(text)
    assert (cmd.word, cmd.right, cmd.n) == ("appetite", "appetite", n)


@pytest.mark.parametrize("text", ["appetite", "appetite for more", "appetite 20 runs", "Appetite is fine"])
def test_appetite_without_a_number_is_a_sentence(text):
    assert commands.parse(text) is None
