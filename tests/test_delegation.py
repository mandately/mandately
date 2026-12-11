"""STK-3000: release by delegation, live. With selection.yml `params.delegated_release: true`, work of a class that
starts alone (D and E) waits for a release; the watch proposes one request the `auto_candidate` and `auto_rule` rows
let start, and the Reviewer's `reviewed: agree` releases it, as the control plane does (release_guard
auto_release, settle_proposals). An objection, or no answer in time, asks a person who may release. Without the switch
nothing changes.

End to end through `watch.run_once` on a board in memory, on the default pack with the control plane's B rows written
here (the private pack is absent), so the published tree runs these tests too."""
from __future__ import annotations

import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
import yaml

from conftest import FakeBoard, private_pack, no_filing
from mandately.core import checks, delegation, engine, intake, plans, policy, selection, tools, watch
from mandately.core.events import Actor, Event
from mandately.core.ledger import SQLiteLedger

PACKS = Path(__file__).resolve().parents[1] / "src" / "mandately" / "packs"
T0 = datetime(2026, 11, 16, 9, 0, tzinfo=timezone.utc)
ANN, BO = "ann@wexby.example", "bo@wexby.example"
REVIEWER = Actor("agent-review", "Reviewer", "agent")
BUILDER = Actor("agent-build", "Builder", "agent")
GUARD = Actor("guard@wexby.example", "control plane")
PEOPLE = (f"owner: [{ANN}]\nroles:\n  release: [{BO}]\n  go: [{BO}]\n  ship: [{BO}]\n"
          "agents: [agent-review, agent-build, guard@wexby.example]\n")
# The control plane's auto-release rows (its policy/selection.yml B1 to B6, as the operating team's pack holds them)
ROWS = yaml.safe_load("""
auto_pass:
  - {when: [no_config], then: idle, why: "B1: no `auto_release` block"}
  - {when: [autorelease_off], then: idle, why: "B1: delegation `autorelease off`"}
  - {when: [proposal_waits], then: settle, why: "B2: one proposal at a time"}
  - {when: ["not mode_run"], then: settle, why: "B2: the squad is not in run"}
  - {when: ["not window_open"], then: settle, why: "B2: outside the windows"}
  - {when: [], then: propose, why: "B2: propose one"}
auto_rule:
  - {when: [delegation_de, impact_de], then: impact, why: "B4: delegation `autorelease D/E`, any size"}
  - {when: [size_listed], then: size, why: "B4: sized in `auto_release.sizes`"}
  - {when: [], then: no_rule, why: "B4: no rule takes it"}
auto_candidate:
  - {when: ["not backlog"], then: skip, why: "B6: not in backlog"}
  - {when: [sub_issue], then: skip, why: "B6: a sub-issue is carried by its parent"}
  - {when: ["not auto_project"], then: skip, why: "B6: its project is not auto-released"}
  - {when: [released], then: skip, why: "B6: released already"}
  - {when: [held], then: skip, why: "B6: held: it waits for a person's `release`"}
  - {when: [human_task], then: skip, why: "B6: a task for a person"}
  - {when: [release_asked], then: skip, why: "B6: a release ask went out: it is the owner's"}
  - {when: [impact_abc], then: skip, why: "B6: impact A, B or C is never delegated"}
  - {when: [person_assigned], then: skip, why: "B6: a person holds it"}
  - {when: [after_holds], then: skip, why: "B6: it waits on other work or a day"}
  - {when: [parked], then: skip, why: "B6: its start date is to come"}
  - {when: [recommends_expedite], then: skip, why: "B6: it gets the expedite ask instead"}
  - {when: [defects_only_project, "not defect"], then: skip, why: "B6: its project takes defects only"}
  - {when: ["not routed_ready"], then: skip, why: "B5: not filed ready (routing metadata, parked, waiting)"}
  - {when: [standing], then: skip, why: "B5: a standing issue is never released"}
  - {when: [host_lane, host_session, rule_impact], then: candidate, why: "B5: host-session work of impact D or E"}
  - {when: ["not host_lane", "not host_session", has_rule, squad_room], then: candidate,
     why: "B5: squad work with a rule, while the squad has room"}
  - {when: [], then: skip, why: "B5: the rest"}
class:
  - {when: [lineage_class], then: lineage_class, why: "A16: metadata `class` on it or above it"}
  - {when: [], then: standard, why: "A16: the default"}
order:
  admission: [class, released_at]
  auto_candidates: [oldest]
  auto_release: [project_released_longest_ago, oldest]
""")
PARAMS = {"auto_release": {"projects": "all", "sizes": ["S"]}, "standing": ["WX-99"], "autorelease": "D/E",
          "review_timeout_min": 60, "control_plane": ["guard@wexby.example"], "delegated_release": True}


def rules(tmp_path: Path, **params) -> policy.PolicySet:
    """The default pack with the rows above and PARAMS (a key given None is left out)."""
    d = tmp_path / ".mandately"
    shutil.rmtree(d, ignore_errors=True)
    shutil.copytree(PACKS / "default", d)
    (d / "people.yml").write_text(PEOPLE)
    (d / "classes.yml").write_text((d / "classes.yml").read_text() + "released_with_parent: true\n")
    tables = {t: [{"when": [], "then": spec["verdicts"][-1 if t == "expedite_ask" else 0], "why": "not read here"}]
              for t, spec in selection.TABLES.items()}
    merged = {k: v for k, v in {**PARAMS, **params}.items() if v is not None}
    (d / "selection.yml").write_text(yaml.safe_dump({**tables, **ROWS, "params": merged}, sort_keys=False))
    pol = policy.load(d)
    pol.reviewers = pol.release_reviewers = ("agent-review",)
    return pol


class Board(FakeBoard):
    """A board in memory that writes: the events it holds, its people, and what was posted and woken."""
    capabilities = frozenset({"runs"})
    name = "memory"
    writes = True

    def __init__(self) -> None:
        self.held: list[Event] = []
        self.posted: list[tuple[str, str, list[str]]] = []
        self.woken: list[tuple[str, str, str]] = []

    def add(self, kind: str, minutes: float, ref: str, actor: Actor, **data) -> None:
        self.held.append(Event("board", kind, T0 + timedelta(minutes=minutes), ref, actor, data,
                               id=f"{ref}-{kind}-{minutes}"))

    def file(self, ref: str, minutes: float, impact: str = "D", **marks) -> None:
        md = {"ledger_kind": "request", "impact": impact, **marks.pop("metadata", {})}
        self.add("issue.created", minutes, ref, Actor(BO, "Bo", "person"), status="backlog", title=f"Work {ref}",
                 impact=impact, metadata=md, labels=[], first_line=f"Ready to release (impact {impact})", **marks)

    def events(self, since, until=None):
        return [e for e in self.held if since <= e.at < until]

    def people(self):
        return [Actor(ANN, "Ann", "person"), Actor(BO, "Bo", "person"), REVIEWER, BUILDER]

    def comment(self, ref, text, mention=()):
        self.posted.append((ref, text, list(mention)))
        return f"c{len(self.posted)}"

    def wake(self, ref, agent, text):
        self.woken.append((ref, agent, text))
        return f"w{len(self.woken)}"


def run(pol, led, board, minutes: float, first: bool = False) -> watch.PassResult:
    return watch.run_once(pol, led, board, start=T0 - timedelta(minutes=5) if first else None,
                          now=T0 + timedelta(minutes=minutes))


def rules_on(led, ref: str) -> list[str]:
    return [t.rule for t in led.transitions(f"board:{ref}")]


def starts(pol, led, ref: str, minutes: float, actor: Actor = BUILDER) -> engine.Verdict:
    """What the engine says of `actor` moving `ref` into the start state now."""
    return engine.decide(Event("board", "issue.status", T0 + timedelta(minutes=minutes), ref, actor,
                               {"to": "in_progress"}), pol, led)


# --- off unless switched on -----------------------------------------------------------------------------------------
@pytest.mark.parametrize("params", [{"delegated_release": None}, {"delegated_release": False}, "no file"])
def test_a_team_that_sets_nothing_starts_d_and_e_alone_as_before(tmp_path, params):
    if params == "no file":
        pol = rules(tmp_path)
        (Path(tmp_path) / ".mandately" / "selection.yml").unlink()
        pol = policy.load(Path(tmp_path) / ".mandately")
    else:
        pol = rules(tmp_path, **params)
    b, led = Board(), SQLiteLedger()
    b.file("WX-1", 0)
    got = run(pol, led, b, 10, first=True)
    assert led.get("board:WX-1").data["route"]["start"] == "alone"
    assert intake.released(led.get("board:WX-1"), pol, led)
    assert b.woken == [] and got.delegation == delegation.Result()
    assert starts(pol, led, "WX-1", 11).verdict == "proceed"


def test_the_switch_is_checked_by_name(tmp_path):
    base = {t: [{"when": [], "then": spec["verdicts"][-1 if t == "expedite_ask" else 0], "why": "all"}]
        for t, spec in selection.TABLES.items()}
    base["order"] = {n: list(k) for n, k in selection.ORDER_KEYS.items()}
    assert selection.problems({**base, "params": {"delegated_release": True}}) == []
    assert selection.problems({**base, "params": {"delegated_release": "yes"}})[0].startswith("params: ")
    assert selection.problems({**base, "params": {"wip": True}})[0].startswith("params: ")    # a count is no bool


# --- the whole way ----------------------------------------------------------------------------------------------------
def test_a_d_request_with_the_reviewers_agree_starts_without_a_person(tmp_path):
    pol, b, led = rules(tmp_path), Board(), SQLiteLedger()
    b.file("WX-1", 0)
    first = run(pol, led, b, 10, first=True)
    row = led.get("board:WX-1")
    assert row.data["route"]["start"] == "review" and not intake.released(row, pol, led)
    assert starts(pol, led, "WX-1", 11).verdict == "ask"              # an agent may not start it yet
    assert first.delegation.proposed == ["WX-1"]
    ((ref, agent, text),) = b.woken
    assert (ref, agent) == ("WX-1", REVIEWER.id)
    assert text.startswith("PROPOSAL (auto-release): WX-1 by rule `impact D` (filed size -, impact D: internal and "
                           "reversible).")
    assert "`reviewed: agree` or `reviewed: object: <reason>`" in text and "No answer in 60 min" in text
    assert rules_on(led, "WX-1").count(selection.PROPOSED_HERE) == 1
    b.add("issue.comment", 20, "WX-1", REVIEWER, text="reviewed: agree")
    then = run(pol, led, b, 25)
    assert then.delegation.released == ["WX-1"] and then.posted == 0         # no person was asked
    (released,) = [t for t in led.transitions("board:WX-1") if t.rule == selection.RELEASED]
    assert (released.actor, released.actor_type) == (REVIEWER.id, "agent")    # the Reviewer's release
    assert released.reason == ("Released by delegation: the Reviewer agreed to the proposal (rule `impact D`). Impact "
                               "class D, admitted as standard.")
    assert led.get("board:WX-1").data["delegated"]["class"] == "standard"
    assert intake.released(led.get("board:WX-1"), pol, led)
    assert starts(pol, led, "WX-1", 26).verdict == "proceed"
    assert b.posted[-1][0] == "WX-1" and b.posted[-1][1].startswith("Released by delegation") and b.posted[-1][2] == []
    # nothing changed: nothing is recorded again, and nothing else is proposed
    n = len(list(led.transitions()))
    again = run(pol, led, b, 30)
    assert len(list(led.transitions())) == n and again.delegation == delegation.Result() and len(b.woken) == 1


def test_an_objection_asks_a_person_who_may_release_once_and_it_is_never_proposed_again(tmp_path):
    pol, b, led = rules(tmp_path), Board(), SQLiteLedger()
    b.file("WX-1", 0)
    run(pol, led, b, 10, first=True)
    b.add("issue.comment", 20, "WX-1", REVIEWER, text="reviewed: object: it writes to prod")
    got = run(pol, led, b, 25)
    assert got.delegation.asked == ["WX-1"] and got.delegation.released == []
    ((ref, text, mention),) = b.posted
    assert ref == "WX-1" and mention == [ANN]          # one person: the owner, of the two who may release (STK-3354)
    assert text.startswith("ASK (release): WX-1 was proposed for release by delegation (rule `impact D`), and the "
                           "Reviewer objected; its reason is in its comment.")
    assert "- `hold`: it stays unreleased, and it is not proposed again (recommended)" in text
    assert rules_on(led, "WX-1").count(selection.ASKED) == 1 and not intake.released(led.get("board:WX-1"), pol, led)
    for minutes in (30, 200):                                        # never proposed again, never asked again
        run(pol, led, b, minutes)
    assert len(b.woken) == 1 and len(b.posted) == 1 and rules_on(led, "WX-1").count(selection.ASKED) == 1
    # the person's `release` answers the ask and starts it
    b.add("issue.comment", 210, "WX-1", Actor(BO, "Bo", "person"), text="release")
    run(pol, led, b, 215)
    assert intake.released(led.get("board:WX-1"), pol, led)
    (ask,) = [r for r in led.rows(kind="ask") if "board:WX-1" in r.refs]
    assert ask.closed is not None and ask.data["word"] == "release"


def test_no_answer_in_time_asks_and_a_late_agree_releases_nothing(tmp_path):
    pol, b, led = rules(tmp_path), Board(), SQLiteLedger()
    b.file("WX-1", 0)
    run(pol, led, b, 10, first=True)
    assert run(pol, led, b, 60).delegation == delegation.Result()        # 50 min: it still waits
    got = run(pol, led, b, 71)                                            # 61 min after the proposal
    assert got.delegation.asked == ["WX-1"]
    assert "the Reviewer gave no answer within 60 min" in b.posted[-1][1]
    b.add("issue.comment", 80, "WX-1", REVIEWER, text="reviewed: agree")
    run(pol, led, b, 85)
    assert "selection.reviewed.late" in rules_on(led, "WX-1") and selection.RELEASED not in rules_on(led, "WX-1")
    assert not intake.released(led.get("board:WX-1"), pol, led)


def test_an_answer_past_the_timeout_before_the_pass_that_settles_asks_too(tmp_path):
    pol, b, led = rules(tmp_path), Board(), SQLiteLedger()
    b.file("WX-1", 0)
    run(pol, led, b, 10, first=True)
    b.add("issue.comment", 75, "WX-1", REVIEWER, text="reviewed: agree")      # 65 min after the proposal
    got = run(pol, led, b, 80)
    assert got.delegation.asked == ["WX-1"] and "answered after the 60 min" in b.posted[-1][1]


def test_one_proposal_at_a_time_oldest_first_and_only_what_the_rows_let_start(tmp_path):
    pol, b, led = rules(tmp_path), Board(), SQLiteLedger()
    b.file("WX-1", 0, "C")                                                # impact C: a person releases it
    b.file("WX-2", 1)
    b.file("WX-3", 2, "E")
    b.file("WX-4", 3, parent="WX-2")                                      # a sub-issue: carried by its parent
    b.file("WX-99", 4)                                                    # standing
    b.file("WX-5", 0.5, metadata={"waiting_on": "Ann"})                    # not filed ready
    run(pol, led, b, 10, first=True)
    assert [w[0] for w in b.woken] == ["WX-2"]                           # the oldest candidate, one at a time
    assert led.get("board:WX-1").data["route"]["start"] == "release"
    b.add("issue.comment", 20, "WX-2", REVIEWER, text="reviewed: agree")
    run(pol, led, b, 25)
    assert [w[0] for w in b.woken] == ["WX-2", "WX-3"]                   # the next once the first is settled
    assert [k for k in ("WX-1", "WX-4", "WX-5", "WX-99") if selection.PROPOSED_HERE in rules_on(led, k)] == []
    assert intake.released(led.get("board:WX-4"), pol, led)              # released with its parent


@pytest.mark.parametrize("by, first", [(["oldest"], "WX-2"), ([], "WX-1")])
def test_stk_4357_order_auto_candidates_orders_the_candidates_auto_release_puts_level(tmp_path, monkeypatch, by, first):
    """An empty `order.auto_release` puts every candidate level; `order.auto_candidates` decides between them, as the
    control plane sorted its candidates by it and took the first by `order.auto_release` (tools/release_guard.py:1148
    and :1373): the oldest first, else by key."""
    monkeypatch.setitem(ROWS, "order", {"admission": ["class", "released_at"], "auto_candidates": by,
                                        "auto_release": []})
    pol, b, led = rules(tmp_path), Board(), SQLiteLedger()
    b.file("WX-2", 0)
    b.file("WX-1", 1)
    run(pol, led, b, 10, first=True)
    assert [w[0] for w in b.woken] == [first]

def test_a_hold_on_the_issue_or_the_control_issue_proposes_nothing(tmp_path):
    pol, b, led = no_filing(rules(tmp_path)), Board(), SQLiteLedger()     # not about the filing check
    b.file("WX-1", 0)
    b.add("issue.comment", 1, "WX-1", Actor(BO, "Bo", "person"), text="hold")
    run(pol, led, b, 10, first=True)
    assert b.woken == []                                                  # its own `hold`: the rows skip it
    b.file("WX-2", 11)
    for e in b.events(T0 + timedelta(minutes=11), T0 + timedelta(minutes=12)):
        intake.record(e, engine.apply(e, pol, led), pol, led, intake.Result())
    at = T0 + timedelta(minutes=12)
    assert delegation.run(b, pol, led, at, True, None) == delegation.Result() and b.woken == []   # the control hold
    assert delegation.run(b, pol, led, at, False, None).proposed == ["WX-2"]


def test_a_person_who_releases_first_settles_the_proposal(tmp_path):
    pol, b, led = rules(tmp_path), Board(), SQLiteLedger()
    b.file("WX-1", 0)
    run(pol, led, b, 10, first=True)
    b.add("issue.comment", 15, "WX-1", Actor(BO, "Bo", "person"), text="release")
    run(pol, led, b, 20)
    assert delegation.waiting(led) == [] and intake.released(led.get("board:WX-1"), pol, led)
    run(pol, led, b, 200)
    (answer,) = b.posted                                    # the answer to the release (core.intake), no ask
    assert answer[1].startswith("Released WX-1 on") and selection.ASKED not in rules_on(led, "WX-1")


def test_a_request_the_reviewer_released_is_a_persons_word_to_the_checks_whoever_filed_it(tmp_path):
    """STK-3214's shape, instance 12 of STK-3289: filed by the session account the watch posts as (people.yml lists it
    under `agents`), released on the Reviewer's agree (2026-11-11 23:32Z), its items serving outcome 1. When an agent
    started it, check 1 asked "STK-3214 started, and it serves no outcome", because it counted a person's `release`
    alone. A release by delegation counts as a release there too (core.engine `_release_word`), as the tools read it."""
    pol, b, led = rules(tmp_path), Board(), SQLiteLedger()
    d = tmp_path / ".mandately"
    (d / "people.yml").write_text(PEOPLE.replace("agents: [", "agents: [session@wexby.example, "))
    pol = policy.load(d)
    pol.reviewers = pol.release_reviewers = ("agent-review",)
    session, planner = Actor("session@wexby.example", "Session", "person"), Actor("agent-planner", "Planner", "agent")
    listed = "## Outcomes\nstage: new development\noutcome:\n- The watch runs alone\n- The reports\n"
    b.add("issue.created", 0, "WX-1", session, status="backlog", title="Work WX-1", impact="D", creator=session.id,
          project="Mandately", outcomes_block=listed, metadata={"ledger_kind": "request", "impact": "D"}, labels=[],
          first_line="Ready to release (impact D)")
    run(pol, led, b, 10, first=True)
    b.add("issue.comment", 20, "WX-1", REVIEWER, text="reviewed: agree")
    assert run(pol, led, b, 25).delegation.released == ["WX-1"]
    b.add("issue.created", 30, "WX-2", planner, status="todo", title="Work WX-2", impact="D", creator=planner.id,
          parent="WX-1", project="Mandately", outcomes_block=listed, metadata={"ledger_kind": "build"})
    b.add("issue.comment", 31, "WX-1", planner, text="Plan for WX-1, in order:\n1. WX-2 for Planner, serves 1: The "
          f"watch runs alone\n\n{plans.FOOT}\n\n{plans.MARK}")
    b.add("issue.status", 35, "WX-1", BUILDER, **{"from": "backlog", "to": "in_progress"})
    run(pol, led, b, 40)
    assert [t.reason for t in led.transitions() if t.rule.startswith("checks.")] == []
    row = led.get("board:WX-1")
    assert checks.filed_by_agent(row, pol, led) and checks.is_request(row, pol, led)
    assert not [p for p in b.posted if "serves no outcome" in p[1]]
    run(pol, led, b, 50)
    assert [t for t in led.transitions() if t.rule.startswith("checks.")] == []


# --- what the rows never propose reaches a person ------------------------------------------------------------------
def inbox(pol, led, person: str):
    return next(t for t in tools.TOOLS if t.name == "inbox").run(
        tools.Context(policy=pol, board=None, on=True, ledger=led), {"person": person})


def test_d_work_the_rows_never_propose_waits_in_the_releasers_inbox(tmp_path):
    pol, b, led = rules(tmp_path), Board(), SQLiteLedger()
    b.file("WX-1", 0, metadata={"waiting_on": "Ann"})                     # not filed ready: never a candidate
    b.file("WX-2", 1)                                                     # a candidate: proposed this pass
    b.file("WX-3", 2, "E")                                                # a candidate: proposed once WX-2 settles
    run(pol, led, b, 10, first=True)
    assert led.get("board:WX-1").data["route"]["start"] == "review" and [w[0] for w in b.woken] == ["WX-2"]
    at = T0 + timedelta(minutes=10)
    for person in (ANN, BO):                                              # the owner and the holder of `release`
        assert [r.id for r in intake.waiting_release(pol, led, person, at)] == ["board:WX-1"]
        got = inbox(pol, led, person)
        assert got.text == (f"What waits on {person}: 1 release.\nWaiting for a release:\n- WX-1, class D.")
    # after an objection, the release ask carries WX-2: an ask in the inbox, not a release as well
    b.add("issue.comment", 20, "WX-2", REVIEWER, text="reviewed: object: it writes to prod")
    run(pol, led, b, 25)
    at = T0 + timedelta(minutes=25)
    assert [r.id for r in intake.waiting_release(pol, led, BO, at)] == ["board:WX-1"]
    got = inbox(pol, led, ANN)                                            # the ask was given to the owner (`to`)
    assert [a["issue"] for a in got.data["asks"]] == ["WX-2"] and [r["issue"] for r in got.data["releases"]] == ["WX-1"]
    assert inbox(pol, led, BO).data["asks"] == []                         # hers alone, STK-5443
    # a person's `release` starts WX-1, and it leaves the inbox
    b.add("issue.comment", 30, "WX-1", Actor(BO, "Bo", "person"), text="release")
    run(pol, led, b, 35)
    assert intake.waiting_release(pol, led, BO, T0 + timedelta(minutes=35)) == []


def test_a_candidate_nobody_will_propose_waits_in_the_inbox(tmp_path):
    """With `autorelease: off` no pass proposes, so a request the rows make a candidate still reaches a person."""
    pol, b, led = rules(tmp_path, autorelease="off"), Board(), SQLiteLedger()
    b.file("WX-1", 0)
    run(pol, led, b, 10, first=True)
    assert b.woken == [] and led.get("board:WX-1").data["route"]["start"] == "review"
    assert [r.id for r in intake.waiting_release(pol, led, BO, T0 + timedelta(minutes=10))] == ["board:WX-1"]


# --- one evaluator, two callers ---------------------------------------------------------------------------------------
def test_the_watch_and_the_live_release_read_the_same_rows(tmp_path):
    """One ledger, one moment: the comparison of the control plane's `PROPOSAL` comment and the live release read the
    same auto_candidate row and the same auto_rule verdict for each request."""
    pol, b, led = rules(tmp_path), Board(), SQLiteLedger()
    for ref, impact, marks in (("WX-1", "D", {}), ("WX-2", "C", {}), ("WX-3", "E", {"parent": "WX-1"}),
                               ("WX-4", "D", {"metadata": {"waiting_on": "Ann"}}), ("WX-99", "D", {}),
                               ("WX-5", "D", {"metadata": {"size": "S"}})):
        b.file(ref, 0, impact, **marks)
    b.add("issue.comment", 1, "WX-5", Actor(BO, "Bo", "person"), text="hold")
    for e in sorted(b.held, key=lambda e: e.at):
        engine.apply(e, pol, led)
        intake.record(e, list(led.transitions(f"board:{e.ref}"))[-1], pol, led, intake.Result())
    at = T0 + timedelta(minutes=2)
    live = {r.id.removeprefix("board:"): why for r, _, why in delegation.candidates(pol, led, at)}
    for ref in ("WX-1", "WX-2", "WX-3", "WX-4", "WX-99", "WX-5"):
        comment = Event("board", "issue.comment", at, ref, GUARD,
                        {"text": f"PROPOSAL (auto-release): {ref} by rule `impact D`."})
        judged = selection.judge(comment, pol, led)
        got, row, _, rule, _ = selection.auto_candidate(pol.selection, ref, at, pol, led, {})
        assert row["why"] in judged.reason, ref                          # the same deciding row
        assert (judged.rule == "selection.auto_candidate.agree") == (ref in live) == (got == "candidate"), ref
    assert set(live) == {"WX-1"}


# --- the operating team's pack ---------------------------------------------------------------------------------------------
def test_the_private_pack_turns_it_on(tmp_path):
    d = tmp_path / ".mandately"
    shutil.copytree(private_pack(), d)
    (d / "people.yml").write_text(PEOPLE)
    pol = policy.load(d)
    assert selection.delegates(pol) and pol.classes["D"].start == pol.classes["E"].start == "alone"
    b, led = Board(), SQLiteLedger()
    b.file("STK-1", 0)
    run(pol, led, b, 10, first=True)
    assert led.get("board:STK-1").data["route"]["start"] == "review"
