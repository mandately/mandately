"""Intake (STK-2686): every issue the watch reads gets one route (its kind, class, how it starts, what it waits for), a
filing without the consent lines its class needs and an issue in the owner's inbox that is neither an ask nor a step
are each recorded once and commented once with writes on, and the `inbox` tool lists what waits on a person. Then a
recorded week of the operating team's own board, replayed through the watch with the operating team's pack, gives each issue the route
its own history shows (fixtures/intake/own-2026-w44). Host-session work starts on a session's take and covers its
sub-issues, and one reading of "released" serves the route, the agreement check and the consent (STK-3014, with
fixtures/intake/own-host-sessions). Against boards in memory: no test touches the network."""
from __future__ import annotations

import json
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from fake_http import Fake

from conftest import FakeBoard, OWN, every_filing, pack_folder, private_pack
from mandately.adapters import multica
from mandately.core import asks, consent, engine, health, intake, policy, tools, watch
from mandately.core.events import Actor, Event
from mandately.core.ledger import SQLiteLedger

ROOT = Path(__file__).resolve().parents[1]
PACKS = ROOT / "src" / "mandately" / "packs"
WEEK = ROOT / "tests" / "fixtures" / "intake" / "own-2026-w44"
HOSTS = ROOT / "tests" / "fixtures" / "intake" / "own-host-sessions"
T0 = datetime(2026, 11, 16, 9, 0, tzinfo=timezone.utc)
ANN, BO = "ann@wexby.example", "bo@wexby.example"
AGENT = Actor("agent-claude", "Claude", "agent")


def mins(n: float) -> datetime:
    return T0 + timedelta(minutes=n)


class Board(FakeBoard):
    """A board in memory: the events it holds, its members, and the comments posted on it."""
    name = "memory"

    def __init__(self, events: list[Event], writes: bool = True, refuse: list[bool] | None = None) -> None:
        self.held, self.writes, self.refuse = events, writes, list(refuse or [])
        self.posted: list[tuple[str, str, list[str]]] = []

    def events(self, since, until=None):
        return [e for e in self.held if since <= e.at < until]

    def people(self):
        return [Actor(ANN, "Ann", "person"), Actor(BO, "Bo", "person"), AGENT]

    def comment(self, ref, text, mention=()):
        if self.refuse and self.refuse.pop(0):
            raise RuntimeError("503 from the board")
        self.posted.append((ref, text, list(mention)))
        return f"c{len(self.posted)}"


def rules(tmp_path: Path, pack: str = OWN) -> policy.PolicySet:
    d = tmp_path / f".mandately-{pack}"
    shutil.copytree(pack_folder(pack), d)
    if not (d / "prices.yml").exists():
        shutil.copy(PACKS / "default" / "prices.yml", d)
    (d / "people.yml").write_text(f"owner: [{ANN}]\nroles:\n  release: [{BO}]\n  go: [{BO}]\n  ship: [{BO}]\n"
                                  "agents: [agent-claude]\n")
    return policy.load(d)


@pytest.fixture
def pol(tmp_path: Path) -> policy.PolicySet:
    return rules(tmp_path)


def ev(kind: str, n: float, ref: str, eid: str, who: Actor = Actor(BO, "Bo"), **data) -> Event:
    return Event("board", kind, mins(n), ref, who, data, id=eid)


# a class C block with every line the operating team's class C needs (classes.yml `consent`), so a release stands
C_BLOCK = "scope: api:src/x.py\nkeys: none\nvisual: web:shots/x.png\ncopy: none\ncheck: auto"


def filed(ref: str, n: float, eid: str, line: str = "Ready to release (impact D)", block: str | None = "scope: "
          "api:src/x.py\nkeys: none", **marks) -> Event:
    """An issue filed as a board connection sends it: its title, metadata, labels, first line and consent block."""
    data = {"status": "backlog", "title": f"Title {ref}", "metadata": {}, "labels": [], "first_line": line, **marks}
    if block is not None:
        data["consent_block"] = block
    return ev("issue.created", n, ref, eid, **data)


def run(pol, led, board, n: float, first: bool = False) -> watch.PassResult:
    return watch.run_once(pol, led, board, start=T0 - timedelta(minutes=5) if first else None, now=mins(n))


def route(led, ref: str) -> dict:
    return led.get(f"board:{ref}").data["route"]


def rules_of(led, ref: str, prefix: str) -> list:
    return [t for t in led.transitions(f"board:{ref}") if t.rule.startswith(prefix)]


# --- the route --------------------------------------------------------------------------------------------------------
def test_each_way_work_starts(pol):
    board = Board([
        filed("WX-1", 0, "a1", "Ready to release (impact C)"),                    # needs a release
        filed("WX-2", 1, "a2"),                                                   # class D waits for the Reviewer
        filed("STK-353", 2, "a3", "Filed", None),                                 # standing work, by its key
        filed("WX-4", 3, "a4", "Ready to release (impact C)", C_BLOCK),           # a parent its child is released with
        filed("WX-5", 4, "a5", "Ready to release (impact C)", parent="WX-4"),     # filed before WX-4's release
        ev("issue.comment", 5, "WX-4", "a6", text="release"),
        filed("WX-6", 6, "a7", "Ready to release (impact C)", parent="WX-4"),     # filed after it
        filed("WX-7", 7, "a8", "Ready to release (impact C)", parent="WX-1"),     # under work not released yet
        filed("WX-8", 8, "a9", "Waits on: ann", None, metadata={"ledger_kind": "ask"}, parent="WX-1"),
        ev("issue.comment", 9, "WX-7", "b1", text="release"),                     # released on its own
    ], writes=False)
    led = SQLiteLedger()
    run(pol, led, board, 30, first=True)
    got = {ref: (route(led, ref)["kind"], route(led, ref)["start"], route(led, ref)["holders"])
           for ref in ("WX-1", "WX-2", "STK-353", "WX-5", "WX-6", "WX-7", "WX-8")}
    assert got == {"WX-1": ("request", "release", [ANN, BO]), "WX-2": ("request", "review", [ANN, BO]),
                   "STK-353": ("request", "standing", []), "WX-5": ("item", "release", [ANN, BO]),
                   "WX-6": ("item", "parent", []), "WX-7": ("item", "release", [ANN, BO]),
                   "WX-8": ("ask", "alone", [])}
    # WX-5 was filed before its parent's release, and its route changes at its next event
    board.held.append(ev("issue.assigned", 40, "WX-5", "b2", assignee="agent-claude", assignee_type="agent"))
    run(pol, led, board, 50)
    assert route(led, "WX-5")["start"] == "parent"
    assert [t.reason for t in rules_of(led, "WX-5", "intake.routed")] == [
        "WX-5 is an item under WX-4, class C from its first line: it starts on a `release` from "
        "ann@wexby.example, bo@wexby.example.",
        "WX-5 is an item under WX-4, class C from its first line: it was released with its parent."]


def test_each_wait_and_the_marks_that_name_it(pol):
    """A wait is routed from the pack's marks (`waits_on`, `parked`, `until`), never the first line (STK-3280)."""
    assert intake.waits("2026-11-19, 14 days after the post", None, None, T0) == ("date", "2026-11-19")
    assert intake.waits("Bo: whether to run it", None, None, T0) == ("person", "Bo")
    assert intake.waits("STK-2194 merged. impact C", None, None, T0) == ("person", "STK-2194 merged")
    assert intake.waits(None, "declined for now (impact C)", None, T0) == ("parked", None)
    assert intake.waits("Bo", "declined for now", None, T0) == ("person", "Bo")        # a person's wait before a park
    assert intake.waits(None, None, "2026-11-30", T0) == ("date", "2026-11-30")
    assert intake.waits(None, " ", "2026-11-01", T0) == ("none", None)
    assert intake.waits(None, None, None, T0, "2026-11-30T00:00:00Z") == ("date", "2026-11-30")    # the board's own
    board = Board([filed("WX-1", 0, "a1", metadata={"waiting_on": "2026-12-08, then the owner"}),
                   filed("WX-2", 1, "a2", metadata={"parked": "until the spend is agreed"})], writes=False)
    led = SQLiteLedger()
    run(pol, led, board, 30, first=True)
    assert (route(led, "WX-1")["wait"], route(led, "WX-1")["on"]) == ("date", "2026-12-08")
    assert route(led, "WX-2")["wait"] == "parked"
    assert rules_of(led, "WX-1", "intake.routed")[0].reason.endswith("It waits until 2026-12-08.")


def test_a_first_line_with_no_mark_routes_no_wait(pol):
    """STK-3280: `Waits on:` and `Parked:` on a first line say it to people; with no `waits_on` or `parked` mark the
    issue waits on nothing, and is neither parked nor held for a person."""
    from mandately.core import checks, waits
    board = Board([filed("WX-1", 0, "a1", "Waits on: Bo: whether to run it"),
                   filed("WX-2", 1, "a2", "Parked: until the spend is agreed (impact B)"),
                   filed("WX-3", 2, "a3", "Waits on: 2099-12-08, then the owner")], writes=False)
    led = SQLiteLedger()
    run(pol, led, board, 30, first=True)
    for k in ("WX-1", "WX-2", "WX-3"):
        row = led.get(f"board:{k}")
        assert (route(led, k)["wait"], route(led, k)["on"]) == ("none", None), k
        assert not checks.is_parked(row, pol) and waits.mark(row, pol) == "", k
        assert checks.wait_of(row, pol, led, "2026-11-16") is None, k


def test_a_class_read_each_way(pol):
    assert pol.impact_read("B", ["impact-d"], "impact E") == ("B", "impact")
    assert pol.impact_read(None, ["impact-d"], "impact E") == ("D", "label")
    assert pol.impact_read(None, [], "impact E", key="STK-2311") == ("E", "standing")
    assert pol.impact_read(None, [], "Ready to release (impact A)") == ("A", "first line")
    assert pol.impact_read(None, [], "Released with STK-1963, stage 1 (Impact D)") == ("D", "first line")
    assert pol.impact_read(None, [], "Ready to release (impact: B)") == ("B", "first line")
    assert pol.impact_read(None, [], "Ready to release") == ("C", "default")
    assert pol.impact_read(None, [], "the impact a lot of people feel") == ("C", "default")   # prose, no class
    assert pol.impact_of(None, [], "Ready to release (impact A)") == "A"
    led = SQLiteLedger()
    run(pol, led, Board([filed("WX-1", 0, "a1", "Ready to release", None, labels=["impact-e"])], writes=False), 5,
        first=True)
    assert (route(led, "WX-1")["klass"], route(led, "WX-1")["read"]) == ("E", "label")


def test_an_event_without_marks_keeps_the_route_and_reads_the_start_again(pol):
    board = Board([filed("WX-1", 0, "a1", "Ready to release (impact C)"),
                   ev("issue.status", 5, "WX-1", "a2", **{"from": "backlog", "to": "todo"}),
                   ev("issue.comment", 6, "WX-1", "a3", Actor(ANN, "Ann"), text="release")], writes=False)
    led = SQLiteLedger()
    run(pol, led, board, 30, first=True)
    assert [t.reason.split(": ", 1)[1] for t in rules_of(led, "WX-1", "intake.routed")] == [
        "it starts on a `release` from ann@wexby.example, bo@wexby.example."]    # the release changes no route
    assert route(led, "WX-1")["klass"] == "C" and route(led, "WX-1")["start"] == "release"


# --- consent lines at filing ---------------------------------------------------------------------------------------
# The consent lines are one part of what a filing names (core.intake `filing`, STK-3605; tests/test_filing.py has the
# rest): these issues name their project and playbook, so their consent is all they lack, and the rows check every open
# issue (`every_filing`), so what the first pass reads is checked.
NAMED = {"project": "App", "metadata": {"playbook": "change"}}
HEAD = ("{ref} is filed without what the `change` playbook's template names for it (A request names its project, "
        "playbook, class, the outcome item it serves and its consent):\n- Its consent lines: ")
REASON = ("It lacks the `## Consent` lines {kinds} that class {klass} needs, which the `change` playbook's template "
          "names (selection.yml `filing`: A request names its project, playbook, class, the outcome item it serves and "
          "its consent).")


def test_an_incomplete_filing_is_recorded_once_and_commented_once(pol):
    every_filing(pol)
    board = Board([filed("WX-1", 0, "a1", "Ready to release (impact C)", "scope: web:site/x.html\nkeys: none", **NAMED),
                   filed("WX-2", 1, "a2", "Ready to release (impact D)", None, **NAMED),
                   filed("WX-3", 2, "a3", "Ready to release (impact E)", None, **NAMED),     # E needs no block
                   filed("WX-4", 3, "a4", "Ready to release (impact C)",
                         "scope: web:x\nkeys: none\nvisual: web:shots/x.png\ncopy: none\ncheck: visual", **NAMED)])
    led = SQLiteLedger()
    first = run(pol, led, board, 10, first=True)
    assert first.intake.incomplete == 2 and first.intake.commented == 0 and board.posted == []
    assert run(pol, led, board, 15).intake.commented == 2   # a pass with no event of it: its notice is told (STK-5343)
    assert [t.reason for t in rules_of(led, "WX-1", "intake.incomplete")] == [
        REASON.format(kinds="`visual`, `copy` and `check`", klass="C")]
    assert [t.reason for t in rules_of(led, "WX-2", "intake.incomplete")] == [
        REASON.format(kinds="`scope` and `keys`", klass="D")]
    assert not rules_of(led, "WX-3", "intake.incomplete") and not rules_of(led, "WX-4", "intake.incomplete")
    assert board.posted == [     # the pack's `consent_fix` names the role that adds them (no such agent here)
        ("WX-1", HEAD.format(ref="WX-1") + "class C work lists `scope`, `keys`, `visual`, `copy` and `check` in its "
                 "`## Consent` block, one `kind: bound` line each, and its block lacks `visual`, `copy` and `check`."
                 "\nIt waits until each is there.", []),
        ("WX-2", HEAD.format(ref="WX-2") + "class D work lists `scope` and `keys` in its `## Consent` block, one "
                 "`kind: bound` line each, and it has no `## Consent` block.\nIt waits until each is there.", [])]
    assert led.get("board:WX-1").data["consent_check"]["comment"] == "c1"
    assert led.get("board:WX-1").data["consent_check"]["missing"] == ["visual", "copy", "check"]
    # the next event of the same description records nothing; a new version of it records again
    board.held += [ev("issue.status", 20, "WX-1", "b1", **{"from": "backlog", "to": "todo"}, title="Title WX-1",
                      first_line="Ready to release (impact C)", consent_block="scope: web:site/x.html\nkeys: none"),
                   ev("issue.edited", 25, "WX-2", "b2", title="Title WX-2", first_line="Ready to release (impact D)",
                      consent_block="scope: api:src/y.py")]
    again = run(pol, led, board, 30)
    assert again.intake.incomplete == 1 and board.posted[2:] == []
    assert run(pol, led, board, 35).intake.commented == 1 and [p[0] for p in board.posted[2:]] == ["WX-2"]
    assert rules_of(led, "WX-2", "intake.incomplete")[-1].reason == REASON.format(kinds="`keys`", klass="D")
    assert run(pol, led, board, 40).intake.incomplete == 0 and len(board.posted) == 3


def test_the_default_pack_checks_no_consent_lines(tmp_path):
    pol = rules(tmp_path, "default")
    assert pol.consent_kinds == {} and pol.consent_of("C") is None
    board = Board([filed("WX-1", 0, "a1", "Ready to release", None, impact="C")])
    led = SQLiteLedger()
    res = run(pol, led, board, 10, first=True)
    assert res.intake.incomplete == 0 and not rules_of(led, "WX-1", "intake.incomplete") and board.posted == []
    assert route(led, "WX-1")["start"] == "release"


def test_an_item_released_with_its_parent_works_inside_its_parents_consent(pol):
    board = Board([filed("WX-1", 0, "a1", "Ready to release (impact C)", "scope: web:x\nkeys: none\nvisual: a\n"
                         "copy: b\ncheck: auto"),
                   ev("issue.comment", 1, "WX-1", "a2", Actor(ANN, "Ann"), text="release"),
                   filed("WX-2", 2, "a3", "Released with WX-1, stage 1 (impact C)", None, parent="WX-1")])
    led = SQLiteLedger()
    run(pol, led, board, 10, first=True)
    assert route(led, "WX-2")["start"] == "parent" and not rules_of(led, "WX-2", "intake.incomplete")


def test_the_consent_key_is_checked_on_load(tmp_path):
    d = tmp_path / "bad"
    shutil.copytree(PACKS / "default", d)
    text = (d / "classes.yml").read_text()
    (d / "classes.yml").write_text(text.replace("start: release, merge: go, ship: ship,", "start: release, merge: go, ship: ship, "
                                                "consent: [scope, budget],", 1))
    with pytest.raises(policy.PolicyError, match=r"^classes.yml: classes.A.consent: `budget` is not a consent kind "
                                                 r"\(scope, keys, visual, copy, check, spend, action, decide, test, "
                                                 r"go\)$"):
        policy.load(d)
    (d / "classes.yml").write_text(text.replace("start: release, merge: go, ship: ship,", "start: release, merge: go, ship: ship, "
                                                "consent: scope,", 1))
    with pytest.raises(policy.PolicyError, match=r"classes.A.consent is a list of consent kinds"):
        policy.load(d)
    (d / "classes.yml").write_text(text.replace("start: release, merge: go, ship: ship,", "start: release, merge: go, ship: ship, "
                                                "consent: [scope, keys, scope],", 1))
    assert policy.load(d).consent_of("A") == ("scope", "keys")


def test_both_packs_load_and_the_private_pack_requires_its_consent_kinds():
    for pack in ("default", OWN):
        pol = policy.load(pack_folder(pack))
        assert set(pol.classes) == {"A", "B", "C", "D", "E"}
    stk = policy.load(private_pack())
    assert stk.consent_kinds == {"A": ("scope", "keys", "action"), "B": ("scope", "keys", "spend"),
                                 "C": ("scope", "keys", "visual", "copy", "check"), "D": ("scope", "keys")}
    assert policy.load(PACKS / "default").consent_kinds == {}
    assert consent.missing("scope: api:x\nkeys: none", ("scope", "keys")) == []
    assert consent.missing("scope: the api folder\nkeys: none", ("scope", "keys")) == ["scope"]   # no repo:path


# --- the owner's inbox ------------------------------------------------------------------------------------------------
def test_only_a_stray_in_the_owners_inbox_is_recorded_and_commented(pol):
    to_ann = {"assignee": ANN, "assignee_type": "person"}
    board = Board([
        filed("WX-1", 0, "a1"),
        ev("issue.assigned", 1, "WX-1", "a2", **to_ann),                                            # a stray
        filed("WX-2", 2, "a3", "Waits on: ann", None, metadata={"ledger_kind": "ask"}, parent="WX-1"),
        ev("issue.assigned", 3, "WX-2", "a4", **to_ann),                                            # an ask
        filed("WX-3", 4, "a5", "Waits on: ann", None, title="STK-9 ask: api#4"),
        ev("issue.assigned", 5, "WX-3", "a6", **to_ann),                                            # an ask by title
        ev("step.opened", 6, "WX-4", "a7", step_id="WX-4", request="WX-1", person=ANN, what="Rotate the key"),
        ev("issue.assigned", 7, "WX-4", "a8", **to_ann),                                            # a step
        filed("WX-5", 8, "a9"),
        ev("issue.assigned", 9, "WX-5", "b1", assignee=BO, assignee_type="person"),                 # not the owner
    ])
    led = SQLiteLedger()
    res = run(pol, led, board, 20, first=True)
    assert res.intake.strays == 1
    assert [(t.row_id, t.reason) for t in led.transitions() if t.rule == "inbox.stray"] == [
        ("board:WX-1", "Assigned to ann@wexby.example, and it is neither an ask nor a step.")]
    assert [p for p in board.posted if p[0] == "WX-1"] == [
        ("WX-1", "WX-1 is assigned to ann@wexby.example, and the owner's inbox holds asks only. When this work needs "
                 "the owner, file an ask or a step for that one thing, and assign the work to whoever does it.", [])]
    assert [r.id for r in intake.open_strays(pol, led)] == ["board:WX-1"]
    finding = health.strays(pol, led)
    assert (finding.kind, finding.count, finding.units, finding.at) == ("strays", 1, ["board:WX-1"], mins(1))
    assert [f.kind for f in health.check(pol, led, mins(2), mins(-60)) if f.kind == "strays"] == ["strays"]
    # a second pass records nothing; assigned away, it is no longer open, and assigned back it is a new stray
    assert run(pol, led, board, 30).intake.strays == 0
    board.held += [ev("issue.assigned", 40, "WX-1", "b2", assignee="agent-claude", assignee_type="agent")]
    run(pol, led, board, 50)
    assert intake.open_strays(pol, led) == [] and health.strays(pol, led) is None
    assert "strays" not in {f.kind for f in health.check(pol, led, mins(51), mins(-60))}
    board.held += [ev("issue.assigned", 60, "WX-1", "b3", **to_ann)]
    assert run(pol, led, board, 70).intake.strays == 1 and len(intake.open_strays(pol, led)) == 1
    assert [p[0] for p in board.posted].count("WX-1") == 2


def test_with_writes_off_nothing_is_posted_and_everything_is_recorded(pol):
    every_filing(pol)
    board = Board([filed("WX-1", 0, "a1", block=None),
                   ev("issue.assigned", 1, "WX-1", "a2", assignee=ANN, assignee_type="person")], writes=False)
    led = SQLiteLedger()
    res = run(pol, led, board, 10, first=True)
    assert (res.intake.routed, res.intake.incomplete, res.intake.strays, res.intake.commented) == (1, 1, 1, 0)
    assert board.posted == [] and led.marks(intake.MARK) == {}


def test_a_comment_the_board_refused_is_posted_on_the_next_pass(pol):
    every_filing(pol)
    board = Board([filed("WX-1", 0, "a1", block=None)], refuse=[True])
    led = SQLiteLedger()
    run(pol, led, board, 10, first=True)                        # held for its issue to settle (STK-5343)
    first = run(pol, led, board, 15)
    assert first.intake.commented == 0 and first.intake.uncommented == ["WX-1: 503 from the board"]
    assert list(led.marks(intake.MARK)) == ["intake:consent:WX-1"]
    second = run(pol, led, board, 20)
    assert second.intake.commented == 1 and led.marks(intake.MARK) == {} and len(board.posted) == 1
    assert led.get("board:WX-1").data["consent_check"]["comment"] == "c1"
    assert run(pol, led, board, 30).intake.commented == 0


def test_a_refused_stray_comment_is_dropped_once_the_owner_no_longer_holds_it(pol):
    board = Board([filed("WX-1", 0, "a1"), ev("issue.assigned", 1, "WX-1", "a2", assignee=ANN, assignee_type="person")],
                  refuse=[True])
    led = SQLiteLedger()
    assert run(pol, led, board, 10, first=True).intake.uncommented == ["WX-1: 503 from the board"]
    assert list(led.marks(intake.MARK)) == ["intake:stray:WX-1"]
    board.held += [ev("issue.assigned", 15, "WX-1", "b1", assignee="agent-claude", assignee_type="agent")]
    later = run(pol, led, board, 20)
    assert later.intake.commented == 0 and board.posted == [] and led.marks(intake.MARK) == {}
    assert led.get("board:WX-1").data["stray"]["comment"] is None


def test_a_refused_incomplete_comment_is_dropped_once_the_block_is_complete(pol):
    every_filing(pol)
    board = Board([filed("WX-1", 0, "a1", block=None, **NAMED), filed("WX-2", 1, "a2", block=None, **NAMED)],
                  refuse=[True, True])
    led = SQLiteLedger()
    run(pol, led, board, 10, first=True)                        # held for its issues to settle (STK-5343)
    assert len(run(pol, led, board, 12).intake.uncommented) == 2
    assert sorted(led.marks(intake.MARK)) == ["intake:consent:WX-1", "intake:consent:WX-2"]
    # WX-1's block is complete now; WX-2 has a block that still lacks a line, a new version with its own comment
    board.held += [ev("issue.edited", 15, "WX-1", "b1", title="Title WX-1", first_line="Ready to release (impact D)",
                      consent_block="scope: api:src/x.py\nkeys: none"),
                   ev("issue.edited", 16, "WX-2", "b2", title="Title WX-2", first_line="Ready to release (impact D)",
                      consent_block="scope: api:src/y.py")]
    later = run(pol, led, board, 20)
    assert later.intake.commented == 0 and list(led.marks(intake.MARK)) == ["intake:consent:WX-2"]
    later = run(pol, led, board, 25)                            # WX-2's new version, once it settled
    assert later.intake.commented == 1 and led.marks(intake.MARK) == {}
    assert board.posted[0][1] == HEAD.format(ref="WX-2") + (
        "class D work lists `scope` and `keys` in its `## Consent` block, one `kind: bound` line each, and its block "
        "lacks `keys`.\nIt waits until each is there.")


# --- a run that failed on the model's sign-in (STK-3065) --------------------------------------------------------------
def ran(n: float, task: str, outcome: str, ref: str = "WX-1", **more) -> list[Event]:
    """An agent's run on `ref`, as the Multica connection reads it: run.started, then run.finished."""
    run_data = {"job_id": task, "request": ref, "agent": "agent-claude"}
    return [ev("run.started", n, f"{ref}/runs/{task}", f"multica:run:{task}:started", AGENT, **run_data),
            ev("run.finished", n + 0.1, f"{ref}/runs/{task}", f"multica:run:{task}:finished", AGENT,
               **run_data, outcome=outcome, minutes=0.1, usage=[], **more)]


AUTH = {"reason": "agent_error.provider_auth_or_access", "error": "Failed to authenticate. API Error: 401 Invalid "
                                                                  "bearer token"}


def test_a_run_that_failed_on_the_sign_in_gets_one_plain_line_for_the_owner(pol):
    """Run 2 of STK-2807: every agent run failed with a 401, and the board showed only the provider's raw line. The
    watch says what failed and the step that fixes it, once per issue until a run on it ends well."""
    board = Board([filed("WX-1", 0, "a1"), *ran(1, "t1", "failed", **AUTH), *ran(2, "t2", "failed", **AUTH),
                   filed("WX-2", 3, "a2"), *ran(4, "t3", "failed", "WX-2", error="exit 1"),           # another failure
                   *ran(5, "t4", "failed", "WX-2", error="Invalid API key · Please run /login")])    # no reason given
    led = SQLiteLedger()
    res = run(pol, led, board, 10, first=True)
    assert res.intake.signins == 2
    assert [(t.row_id, t.rule, t.reason) for t in led.transitions() if t.rule == "intake.signin"] == [
        ("board:WX-1", "intake.signin", "Claude's run failed on the model's sign-in."),
        ("board:WX-2", "intake.signin", "Claude's run failed on the model's sign-in.")]
    line = ("Claude's run on WX-1 failed: your model account refused Claude Code's sign-in on the daemon's machine. "
            "Until that is fixed, every agent run there fails the same way. To fix it, make the token again as the "
            "install guide's step \"Give the daemon Claude Code\" says, then run `mand ready` on that machine.")
    assert [p for p in board.posted if p[0] == "WX-1"] == [("WX-1", line, [])]              # once, mentioning nobody
    assert "401" not in line and "Failed to authenticate" not in line
    assert led.get("board:WX-1").data["signin"]["agent_id"] == AGENT.id                # whom a rerun wakes (STK-3111)
    held = led.get("board:WX-1").data["signin"]                                       # failed again: the time kept,
    assert held["event"] == "multica:run:t1:finished" and held["last"] > held["at"]     # a proof comes after it (STK-3115)
    # a run that ends well clears it; a later failure is new, and gets its line again
    board.held += [*ran(20, "t5", "ok"), *ran(30, "t6", "failed", **AUTH)]
    assert run(pol, led, board, 25).intake.signins == 0 and "signin" not in led.get("board:WX-1").data
    assert run(pol, led, board, 40).intake.signins == 1
    assert [p[0] for p in board.posted].count("WX-1") == 2


def test_a_sign_in_line_the_board_refused_waits_and_is_dropped_once_a_run_ends_well(pol):
    board = Board([filed("WX-1", 0, "a1"), *ran(1, "t1", "failed", **AUTH)], refuse=[True])
    led = SQLiteLedger()
    assert run(pol, led, board, 10, first=True).intake.uncommented == ["WX-1: 503 from the board"]
    assert list(led.marks(intake.MARK)) == ["intake:signin:WX-1"]
    board.held += ran(15, "t2", "ok")
    later = run(pol, led, board, 20)
    assert later.intake.commented == 0 and board.posted == [] and led.marks(intake.MARK) == {}
    off = Board([filed("WX-3", 0, "b1"), *ran(1, "t9", "failed", "WX-3", **AUTH)], writes=False)
    led = SQLiteLedger()
    assert run(pol, led, off, 10, first=True).intake.signins == 1 and off.posted == []      # the watch week records


# --- a command word that decided nothing (STK-3317) ------------------------------------------------------------------
class Threaded(Board):
    """A board that posts a reply under a comment, as the Multica connection does."""
    capabilities = Board.capabilities | frozenset({"issues"})

    def reply(self, ref, to, text):
        if self.refuse and self.refuse.pop(0):
            raise RuntimeError("503 from the board")
        self.posted.append((ref, text, [f"under {to}"]))
        return f"c{len(self.posted)}"


SENTENCE = ("This comment decided nothing: Mandately read `release` as the start of a sentence, because of `this once "
            "the tests pass` after it. To give the word, put it alone on the first line. To name issues or add a "
            "note: `release WX-12 WX-13: your note`.")


def test_a_command_word_read_as_a_sentence_gets_one_reply_under_its_comment(pol):
    board = Threaded([filed("WX-1", 0, "a1"), ev("issue.comment", 1, "WX-1", "multica:k1",
                                                text="release this once the tests pass", edited=False)])
    led = SQLiteLedger()
    res = run(pol, led, board, 10, first=True)
    assert (res.intake.near_misses, res.intake.commented) == (1, 1)
    assert board.posted == [("WX-1", SENTENCE, ["under multica:k1"])]       # under it, mentioning nobody
    assert [(t.rule, t.reason) for t in rules_of(led, "WX-1", "intake.near_miss")] == [
        ("intake.near_miss", "`release` was read as a sentence, so it decided nothing.")]
    assert not [t for t in led.transitions("board:WX-1") if t.rule.startswith("command.")]
    again = run(pol, led, board, 20)                                        # a second pass: no second reply
    assert (again.intake.near_misses, again.intake.commented, len(board.posted)) == (0, 0, 1)


def test_stk_5240_a_wait_on_the_work_itself_or_above_it_is_refused_once_with_why(pol):
    """STK-5218 waited on "STK-5168's merge", its parent, which stays open while it is: such a wait never ends. Intake
    records it, once for the issues it names, as read as nothing; core.health `stuck` wakes the Conductor on it."""
    board = Board([filed("WX-1", 0, "a1"), filed("WX-2", 1, "a2", parent="WX-1"),
                   ev("issue.edited", 2, "WX-2", "a3", metadata={"waiting_on": "merged WX-1: its merge"}, parent="WX-1"),
                   ev("issue.edited", 3, "WX-2", "a4", metadata={"waiting_on": "merged WX-1: its merge", "x": "1"},
                      parent="WX-1")])
    led = SQLiteLedger()
    run(pol, led, board, 10, first=True)
    assert [(t.event, t.reason) for t in rules_of(led, "WX-2", "intake.wait_above")] == [
        ("board:WX-2#wait_above:WX-1", "Its wait names WX-1: itself or work above it, open while it is, so the wait "
                                       "never ends. Read as nothing.")]


def test_only_a_persons_new_comment_that_nothing_else_read_is_a_near_miss(pol):
    board = Threaded([filed("WX-1", 0, "a1"),
                      ev("issue.comment", 1, "WX-1", "k1", text="release WX-1: planned", edited=False),   # read
                      ev("issue.comment", 2, "WX-1", "k2", AGENT, text="Release notes are in", edited=False),
                      ev("issue.comment", 3, "WX-1", "k3", text="Thanks, that reads well", edited=False),
                      ev("issue.comment", 4, "WX-1", "k4", text="go ahead and merge", edited=True)])
    led = SQLiteLedger()
    res = run(pol, led, board, 10, first=True)
    assert (res.intake.near_misses, board.posted) == (0, [])


def test_a_near_miss_reply_on_a_board_without_threads_goes_on_the_issue_and_a_refused_one_waits(pol):
    board = Board([filed("WX-1", 0, "a1"),
                   ev("issue.comment", 1, "WX-1", "k1", text="appetite for more", edited=False),
                   ev("issue.comment", 2, "WX-1", "k2", text="ship it once CI is green", edited=False)],
                  refuse=[True])
    led = SQLiteLedger()
    res = run(pol, led, board, 10, first=True)
    assert res.intake.near_misses == 2 and res.intake.uncommented == ["WX-1: 503 from the board"]
    assert list(led.marks(intake.MARK)) == ["intake:near_miss:WX-1#k1"]
    assert board.posted == [("WX-1", "This comment decided nothing: Mandately read `ship` as the start of a sentence, "
                                     "because of `it once CI is green` after it. To give the word, put it alone on the "
                                     "first line. To name issues or changes or add a note: `ship WX-12 acme/api#7: "
                                     "your note`.", [])]
    later = run(pol, led, board, 20)                                        # the refused one, once, on the next pass
    assert (later.intake.commented, led.marks(intake.MARK)) == (1, {})
    assert board.posted[1] == ("WX-1", "This comment decided nothing: after `appetite` it found `for more`, where the "
                                       "number of runs goes. To give the word, put the number after it, with any "
                                       "note after a colon: `appetite 20: your note`.", [])
    assert run(pol, led, board, 30).intake.commented == 0 and len(board.posted) == 2
    assert set(led.get("board:WX-1").data["near_miss"]) == {"k1", "k2"}


def test_a_near_miss_in_the_watch_week_is_recorded_and_says_nothing(pol):
    off = Threaded([filed("WX-1", 0, "a1"), ev("issue.comment", 1, "WX-1", "k1", text="Hold on, checking",
                                               edited=False)], writes=False)
    led = SQLiteLedger()
    assert run(pol, led, off, 10, first=True).intake.near_misses == 1 and off.posted == []


# --- the inbox tool ---------------------------------------------------------------------------------------------------
def inbox_ledger(pol) -> SQLiteLedger:
    board = Board([
        filed("WX-1", 0, "a1", "Ready to release (impact C)"),                          # waits for a release
        filed("WX-2", 1, "a2"),
        ev("issue.assigned", 2, "WX-2", "a3", assignee=ANN, assignee_type="person"),     # a stray
        filed("WX-3", 3, "a4", "Waits on: ann", None, metadata={"ledger_kind": "ask"}, parent="WX-2"),  # an ask issue
        ev("step.opened", 4, "WX-4", "a5", step_id="WX-4", request="WX-2", person=ANN, what="Rotate the key.",
           reply="done"),
        filed("WX-5", 5, "a6"),
        ev("issue.comment", 6, "WX-5", "a7", AGENT, text="ASK (decide): Which name?\nwhy\n\nOptions:\n- `Atlas`: one\n"
           "- `Orbit`: two (recommended)\n\nIf no answer: it waits.\nReply: `Orbit` or `Atlas`.\n\n" + asks.TOOL_MARK),
    ], writes=False)
    led = SQLiteLedger()
    run(pol, led, board, 30, first=True)
    return led


def test_the_inbox_tool_lists_what_waits_on_a_person(pol):
    ctx = tools.Context(policy=pol, board=None, on=True, ledger=inbox_ledger(pol))
    inbox = next(t for t in tools.TOOLS if t.name == "inbox")
    got = inbox.run(ctx, {})
    assert not got.error
    assert got.text == (
        "What waits on ann@wexby.example: 2 asks, 1 step, 3 releases, 1 stray.\n"
        "Asks:\n"
        "- WX-5: Which name? Replies: `Orbit`, `Atlas`.\n"
        "- WX-3: an ask on the board. Its replies are on the issue.\n"
        "Steps:\n"
        "- WX-4 for WX-2: Rotate the key. Reply `done`.\n"
        "Waiting for a release:\n"
        "- WX-1, class C.\n"
        "- WX-2, class D.\n"           # D waits for the Reviewer, and the rows never propose these (STK-3000):
        "- WX-5, class D.\n"           # a person holds WX-2, and WX-5 is not filed ready
        "In the inbox, neither an ask nor a step:\n"
        "- WX-2, since 16 November 09:02 UTC.")
    assert [a["issue"] for a in got.data["asks"]] == ["WX-5", "WX-3"] and got.data["strays"] == [
        {"issue": "WX-2", "since": mins(2).isoformat()}]
    json.dumps(got.data)                                    # it travels as JSON
    bo = inbox.run(ctx, {"person": BO})
    assert bo.text == ("What waits on bo@wexby.example: 3 releases.\nWaiting for a release:\n- WX-1, class C.\n"
                       "- WX-2, class D.\n- WX-5, class D.")
    assert inbox.run(ctx, {"person": "agent-claude"}).error
    assert inbox.run(tools.Context(policy=pol, board=None, on=True), {}).data["refused"].startswith(
        "The inbox reads the ledger")
    assert inbox.run(tools.Context(policy=pol, board=None, on=False, ledger=SQLiteLedger()), {}).data == {"on": False}
    nobody = inbox.run(tools.Context(policy=pol, board=None, on=True, ledger=SQLiteLedger()), {})
    assert nobody.text == "Nothing waits on ann@wexby.example."


# --- host sessions (STK-3014) -----------------------------------------------------------------------------------------
DEV = Actor("dev@wexby.example", "Dev", "person")          # a person's host session, holding no right to release
HOST_MD = {"host_session": "true"}


def _hosts_board() -> Board:
    """HS-1 is host-session work by its metadata, HS-2 by its first line; WX-3 is an item under HS-1, filed before the
    take, and WX-4 a request with neither mark. A session takes HS-1 with its note, then its status; HS-2 by its status
    alone."""
    return Board([
        filed("HS-1", 0, "h1", "Ready to release (impact C)", metadata=HOST_MD),
        filed("HS-2", 1, "h2", "Host session: taken by Dev, 2026-11-16 (impact C)"),
        filed("WX-3", 2, "h3", "Ready to release (impact C)", parent="HS-1"),
        filed("WX-4", 3, "h4", "Ready to release (impact C)"),
        ev("issue.comment", 5, "HS-1", "h5", DEV, text="/note Taken by a host session (Dev, on the dev box)",
           metadata=HOST_MD),
        ev("issue.status", 6, "HS-1", "h6", DEV, to="in_progress", metadata=HOST_MD),
        ev("issue.status", 7, "HS-2", "h7", DEV, to="in_progress",
           first_line="Host session: taken by Dev, 2026-11-16 (impact C)"),
        ev("issue.status", 8, "WX-3", "h8", AGENT, to="in_progress", parent="HS-1"),
        ev("issue.status", 9, "WX-4", "h9", AGENT, to="in_progress"),
    ], writes=False)


def _starts(pol, led, ref: str) -> list[tuple]:
    return [(t.rule.split("@")[0], t.verdict, t.agrees) for t in led.transitions(f"board:{ref}")
            if t.to_state == pol.start_state and t.from_state != pol.start_state]


def test_host_session_work_starts_on_its_take_and_covers_its_sub_issues(pol):
    board, led = _hosts_board(), SQLiteLedger()
    run(pol, led, board, 5.5, first=True)       # the take note is read, the status has not moved yet
    hs1 = led.get("board:HS-1")
    assert (route(led, "HS-1")["kind"], route(led, "HS-1")["start"], hs1.state) == ("host", "take", "filed")
    assert [(t.rule, t.verdict, t.actor) for t in rules_of(led, "HS-1", "host.")] == [
        ("host.taken", "proceed", DEV.id)]
    assert intake.released(hs1, pol, led)       # the note takes it before its status moves
    run(pol, led, board, 30)
    got = {ref: (route(led, ref)["kind"], route(led, ref)["start"]) for ref in ("HS-1", "HS-2", "WX-3", "WX-4")}
    assert got == {"HS-1": ("host", "take"), "HS-2": ("host", "take"), "WX-3": ("request", "parent"),
                   "WX-4": ("request", "release")}      # nobody plans host work: WX-3 is a request (STK-3308)
    assert _starts(pol, led, "HS-1") == [("lifecycle.hosts", "proceed", True)]
    assert _starts(pol, led, "HS-2") == [("lifecycle.hosts", "proceed", True)]
    assert _starts(pol, led, "WX-3") == [("classes.C.start", "ask", True)]      # its parent's take released it
    assert _starts(pol, led, "WX-4") == [("classes.C.start", "ask", False)]     # unmarked, it waits for `release`
    assert route(led, "HS-2")["kind"] == "host" and rules_of(led, "HS-2", "intake.routed")[-1].reason == (
        "HS-2 is host-session work, class C from its first line: it starts when a host session takes it.")
    assert not any(t.rule == "intake.incomplete" for ref in ("HS-1", "HS-2") for t in led.transitions(f"board:{ref}"))


def test_a_take_note_counts_only_unedited_on_host_session_work(pol):
    led = SQLiteLedger()
    board = Board([
        filed("HS-1", 0, "n1", metadata=HOST_MD),
        filed("WX-2", 1, "n2", "Ready to release (impact C)"),
        ev("issue.comment", 2, "HS-1", "n3", DEV, text="/note Taken by a host session", metadata=HOST_MD, edited=True),
        ev("issue.comment", 3, "WX-2", "n4", DEV, text="/note Taken by a host session"),
        ev("issue.comment", 4, "HS-1", "n5", DEV, text="Taken by a host session, but not this one", metadata=HOST_MD),
    ], writes=False)
    run(pol, led, board, 10, first=True)
    assert not rules_of(led, "WX-2", "host.") and not intake.released(led.get("board:WX-2"), pol, led)
    assert [t.event for t in rules_of(led, "HS-1", "host.")] == ["n5"]    # an edited note is no take
    assert pol.is_take("/NOTE taken by a host session") and not pol.is_take("Quoting: taken by a host session")


def test_one_reading_of_released_for_the_route_the_start_and_the_consent(pol):
    """One lineage through the three readers of "released": intake's route, the agreement check on a start, and the
    consent that stands for a go. Each says no before the host session's take on the parent and yes after it."""
    led = SQLiteLedger()
    held = [filed("HS-1", 0, "o1", metadata=HOST_MD),
            filed("WX-2", 1, "o2", "Ready to release (impact C)", "scope: api:src/*\nkeys: none", parent="HS-1")]
    run(pol, led, Board(held, writes=False), 5, first=True)
    start = ev("issue.status", 20, "WX-2", "o9", AGENT, to="in_progress", parent="HS-1")
    change = Event("git", "pr.merged", mins(21), "acme/api#7", AGENT,
                   {"repo": "api", "number": 7, "paths": ["src/a.py"], "issue": "WX-2"}, id="o10")

    def readings() -> tuple[bool, bool, bool]:
        v = engine.decide(start, pol, led)
        return (intake.released(led.get("board:WX-2"), pol, led), engine._agrees(start, v, pol, led),
                engine._inside_consent(change, ["src/a.py"], pol, led))
    assert readings() == (False, False, False)
    held.append(ev("issue.status", 10, "HS-1", "o3", DEV, to="in_progress", metadata=HOST_MD))
    run(pol, led, Board(held, writes=False), 15)
    assert readings() == (True, True, True)


# --- an issue under work that plans nothing (STK-3308) ----------------------------------------------------------------
def test_an_issue_under_a_parent_that_plans_nothing_routes_as_a_request(pol):
    """Under host-session work (WX-2), under a done issue (WX-6) and under an issue the ledger does not hold (WX-8), an
    issue is a request; under an open request it is an item, planned or not (WX-4). The done parent's release covers
    nothing filed after it closed: WX-6 waits for its own (cp/intake.py:823 released a child only with an open
    parent)."""
    board = Board([
        filed("HS-1", 0, "p1", "Ready to release (impact C)", metadata=HOST_MD),
        filed("WX-2", 1, "p2", "Ready to release (impact C)", parent="HS-1"),
        filed("WX-3", 2, "p3", "Ready to release (impact C)"),
        filed("WX-4", 3, "p4", "Ready to release (impact C)", parent="WX-3"),
        filed("WX-5", 4, "p5", "Ready to release (impact C)"),
        ev("issue.comment", 5, "WX-5", "p6", text="release"),
        ev("issue.status", 6, "WX-5", "p7", to="done"),
        filed("WX-6", 7, "p8", "Ready to release (impact C)", parent="WX-5"),
        filed("WX-8", 8, "p9", "Ready to release (impact C)", parent="WX-99"),
    ], writes=False)
    led = SQLiteLedger()
    run(pol, led, board, 30, first=True)
    got = {ref: (route(led, ref)["kind"], route(led, ref)["start"]) for ref in ("WX-2", "WX-4", "WX-6", "WX-8")}
    assert got == {"WX-2": ("request", "release"), "WX-4": ("item", "release"), "WX-6": ("request", "release"),
                   "WX-8": ("request", "release")}
    assert not intake.released(led.get("board:WX-6"), pol, led)            # WX-5's release ended with it
    assert rules_of(led, "WX-2", "intake.routed")[-1].reason.startswith("WX-2 is a request under HS-1, class C")
    assert intake.sub_issue(led.get("board:WX-4")) and not intake.sub_issue(led.get("board:WX-2"))


def test_a_sub_issue_left_open_under_closed_work_is_a_request_released_with_it(pol):
    """A sub-issue filed while its parent was open is released with it (the control plane's release at filing stood,
    cp/intake.py:823), and once the parent closes it is a request of its own, still released: closed work plans
    nothing more, whatever its plan names (STK-3449; the control plane's close left each part still open "a row of
    its own under its own rules", cp/intake.py:2122). One filed after the close waits for its own release."""
    led = SQLiteLedger()
    board = Board([filed("WX-1", 0, "q1", "Ready to release (impact C)", C_BLOCK),
                   ev("issue.comment", 1, "WX-1", "q2", text="release"),
                   filed("WX-2", 2, "q3", "Ready to release (impact C)", parent="WX-1"),
                   ev("issue.status", 3, "WX-1", "q4", to="done"),
                   filed("WX-3", 4, "q5", "Ready to release (impact C)", parent="WX-1"),
                   ev("issue.assigned", 5, "WX-2", "q6", AGENT, assignee="agent-claude", assignee_type="agent",
                      parent="WX-1")], writes=False)
    run(pol, led, board, 2.5, first=True)
    assert (route(led, "WX-2")["kind"], route(led, "WX-2")["start"]) == ("item", "parent")     # WX-1 is open
    run(pol, led, board, 10)
    assert led.get("board:WX-1").closed is not None
    assert (route(led, "WX-2")["kind"], route(led, "WX-2")["start"]) == ("request", "parent")  # at the close, and at 5
    routed = [t for t in led.transitions("board:WX-2") if t.rule == "intake.routed"]
    assert [t.at for t in routed] == [T0 + timedelta(minutes=2), T0 + timedelta(minutes=3)]
    assert routed[1].reason == "WX-2 is a request under WX-1, class C from its first line: it was released with its parent."
    assert (route(led, "WX-3")["kind"], route(led, "WX-3")["start"]) == ("request", "release")
    assert intake.released(led.get("board:WX-2"), pol, led) and not intake.released(led.get("board:WX-3"), pol, led)
    up, wx3 = led.get("board:WX-1"), led.get("board:WX-3")
    assert not intake.plans_under("WX-1", wx3, led)
    up.data["plan"] = [{"key": "WX-3", "title": "Title WX-3", "role": "Builder", "order": 1, "after": []}]
    led.put(up)
    assert not intake.plans_under("WX-1", wx3, led)                       # closed work plans nothing
    up.closed = up.outcome = None                                         # reopened: its plan's item again
    led.put(up)
    assert intake.plans_under("WX-1", wx3, led) and not intake.plans_under(None, wx3, led)
    assert not intake.plans_under("WX-9", wx3, led)                       # a parent the ledger does not hold


def test_a_request_under_work_that_plans_nothing_is_its_own_in_every_reader(pol):
    """WX-3, a person's issue under taken host work (HS-1), and WX-6, filed under WX-5 once it was done, are requests
    of their own: the checks, the zoom and the phase readers stop at them, never at the parent, and the phase counts
    count each as a request. An item (WX-4 under WX-3) still belongs to its request."""
    from mandately.core import checks, metrics, phases, zoom
    board = Board([
        filed("HS-1", 0, "r1", "Ready to release (impact C)", metadata=HOST_MD, creator=BO),
        filed("WX-3", 1, "r2", "Ready to release (impact C)", parent="HS-1", creator=BO),
        filed("WX-4", 2, "r3", "Ready to release (impact C)", parent="WX-3", creator=BO),
        ev("issue.status", 3, "HS-1", "r4", DEV, to="in_progress", metadata=HOST_MD),
        filed("WX-5", 4, "r5", "Ready to release (impact C)", C_BLOCK, creator=BO),
        ev("issue.comment", 5, "WX-5", "r6", text="release"),
        ev("issue.status", 6, "WX-5", "r7", to="done"),
        filed("WX-6", 7, "r8", "Ready to release (impact C)", parent="WX-5", creator=BO),
    ], writes=False)
    led = SQLiteLedger()
    run(pol, led, board, 10, first=True)
    row = {k: led.get(f"board:{k}") for k in ("HS-1", "WX-3", "WX-4", "WX-5", "WX-6")}
    assert [route(led, k)["kind"] for k in ("WX-3", "WX-4", "WX-6")] == ["request", "item", "request"]
    assert checks.request_of(row["WX-3"], pol, led).id == "board:WX-3"         # not the host work above it
    assert checks.request_of(row["WX-4"], pol, led).id == "board:WX-3"
    assert checks.request_of(row["WX-6"], pol, led) is None                     # not released yet: not WX-5 either
    children, top = checks._tree(list(row.values()), lambda r: checks.is_request(r, pol, led))
    assert (top["WX-3"], top["WX-4"], top["WX-6"]) == ("WX-3", "WX-3", "WX-6")
    assert [checks._key(r) for r in children.get("HS-1", [])] == [] and "WX-5" not in children
    assert zoom.unit_of(row["WX-3"], pol, led).key == "WX-3" and zoom.unit_of(row["WX-6"], pol, led).key == "WX-6"
    assert zoom.unit_of(row["HS-1"], pol, led).items == (row["HS-1"],)          # its request is no item of it
    assert phases.plan_ended(row["WX-3"], pol, led) is None                     # its own plan has not ended
    assert phases.plan_ended(row["WX-4"], pol, led) == row["WX-4"].opened       # an item's ended at its filing
    n = metrics.phases(pol, led, mins(-5), mins(10), only=[f"board:{k}" for k in ("WX-3", "WX-5", "WX-6")])
    assert (n["released"], n["waiting_release"]) == (1, 1)    # WX-5's release; WX-6 waits for its own, WX-3 is taken


# --- the box checks one pass asks, counted together (STK-4567) ----------------------------------------------------------
def test_the_box_checks_asked_together_fit_in_one_limit_stk_4567(pol):
    """STK-4393 was asked 17 checks at once, each fitting alone against its own parts, whose parts together came to
    about 54,000 seconds: its box ran out of time twice. Counted across the checks one pass asks, in the order their box
    rows were opened: its own 3,600 s part and two other checks of 3,600 s each fit the 10,800 s (core.minter
    MAX_CANDIDATE_TIMEOUT); a third is not asked, with the minutes all of them would run; a check whose parts are all
    there already (WX-94's, WX-91's part, on the file WX-91's change touched) adds nothing and is still asked."""
    from test_filing import parts, start, work          # test_filing reads this module's helpers
    from mandately.core.ledger import Row
    block = "scope: renderer:pictures/*\nkeys: none"
    board = Board([work("WX-1", 1, "a1", block=block, metadata={"verify": "bash tests/box/own.sh",
                                                                 "verify_timeout": "3600"},
                        brief_paths=[f"pictures/{n}.py" for n in range(1, 5)])])
    led = start(pol, board)
    others = {"WX-91": {"verify": "bash tests/box/a.sh", "verify_timeout": "3600"},
              "WX-92": {"verify": "bash tests/box/b.sh", "verify_timeout": "3600"},
              "WX-93": {"verify": "bash tests/box/c.sh", "verify_timeout": "3600"},
              "WX-94": {"verify_with": "WX-91"}}        # WX-91's part alone, asked already
    for n, (k, meta) in enumerate(others.items(), start=1):
        led.put(Row(id=f"board:{k}", kind="request", state="done", opened=T0, updated=T0, closed=T0, outcome="done",
                    data={"metadata": meta}))
        led.put(Row(id=f"git:acme/renderer#{n}", kind="land", state="merged", opened=T0, updated=T0,
                    data={"repo": "acme/renderer", "paths": [f"pictures/{n % 4 or 1}.py"], "issue": k}))
        led.put(Row(id=f"box:acme/renderer#{n}/1", kind="box", state="deleted", opened=mins(n), updated=mins(n),
                    refs=[f"git:acme/renderer#{n}", f"board:{k}"], data={"issue": k}))
    run(pol, led, board, 10)
    run(pol, led, board, 11)   # a pass with no event of it: its notice is told (STK-5343)
    assert parts(led, "WX-1") == ["check"]
    f = intake.filing(led.get("board:WX-1"), pol, led)
    assert [c[0] for c in f.checks] == ["WX-91", "WX-92", "WX-94"]
    assert f.unasked == (("WX-93", "`verify_with: WX-93`", "pictures/3.py", 14400),)
    text = next(t for r, t, _ in board.posted if r == "WX-1")
    assert ("- Not asked: the box check of WX-93 (`verify_with: WX-93`), though its scope covers `pictures/3.py`, "
            "which that check covers. With the checks asked above, its parts and that check's would run about 240 "
            "minutes together, past the 180 minutes a check's parts may run.") in text


def _other_check(led, n: int, key: str, meta: dict, path: str, *more: str) -> None:
    """Issue `key`'s box check (its metadata `meta`), whose merged change touched `path` (and `more`) of the renderer:
    its box row opened `n` minutes after T0."""
    from mandately.core.ledger import Row
    led.put(Row(id=f"board:{key}", kind="request", state="done", opened=T0, updated=T0, closed=T0, outcome="done",
                data={"metadata": meta}))
    led.put(Row(id=f"git:acme/renderer#{n}", kind="land", state="merged", opened=T0, updated=T0,
                data={"repo": "acme/renderer", "paths": [path, *more], "issue": key}))
    led.put(Row(id=f"box:acme/renderer#{n}/1", kind="box", state="deleted", opened=mins(n), updated=mins(n),
                refs=[f"git:acme/renderer#{n}", f"board:{key}"], data={"issue": key}))


def test_stk_5136_an_item_is_asked_only_the_checks_its_briefs_own_scope_reaches(pol):
    """The `plan` tool writes its request's `## Consent` block into each item it files, so STK-5131, whose brief named
    `api/app/services/ldr_step_planner.py` and `api/tests/*`, was asked three checks through a runbook page only the
    request's block named. Before its change is open, an issue reaches its brief's own `scope:` lines (core.consent
    `brief`, those outside its block): another check whose change touched only Y is not asked, one that touched X is.
    Its block still binds its merge check."""
    from test_filing import parts, start, work          # test_filing reads this module's helpers
    block = "scope: renderer:pictures/x.py\nscope: renderer:pictures/y.py\nkeys: none"
    description = (f"Ready to release (impact D).\n\n## Change\n- Port the planner.\n\nscope: renderer:pictures/x.py\n"
                   f"Nothing else.\n\n## Consent\n{block}\n")
    brief = consent.brief(description)
    assert brief == "scope: renderer:pictures/x.py" and consent.section(description) == block
    assert consent.brief(f"## Consent\n{block}") is None and consent.brief(None) is None
    assert consent.brief("scope:\n- renderer:a.py\n- renderer:b.py\n\n## Consent scope: renderer:c.py") == \
        "scope: renderer:a.py, renderer:b.py"          # a split line joined; a heading's joined line is the block's
    for path, asked in (("pictures/y.py", []), ("pictures/x.py", ["check"])):
        board = Board([work("WX-1", 1, "a1", block=block, brief_scope=brief)])
        led = start(pol, board)
        _other_check(led, 1, "WX-91", {"verify": "bash tests/box/a.sh"}, path)
        run(pol, led, board, 10)
        assert led.get("board:WX-1").data[intake.BRIEF] == brief
        assert parts(led, "WX-1") == asked, path
        assert engine.consent_of("WX-1", pol, led).covers("acme/renderer", "pictures/y.py")     # still its merge's


def test_stk_5136_checks_that_share_a_command_count_its_seconds_once_and_one_pass_asks_them_all(pol):
    """STK-3195, STK-3401 and STK-3374 share one `verify`, which core.minter `parts_of` runs once, but the budget
    counted it three times (10,800 s): the first note asked for those three and called a fourth 240 minutes, and once
    they were set a second note asked three more. Counted by command, the six fit (3,600 + 3,600 + 1,800 + 1,500 =
    10,500 s, under the 10,800 s), one pass asks for all of them in one note, and with that `verify_with` set the next
    pass asks for nothing."""
    from test_filing import parts, start, work          # test_filing reads this module's helpers
    block = "scope: renderer:pictures/*\nkeys: none"
    named = [f"pictures/{n}.py" for n in range(1, 7)]                   # its brief names the files its line reaches
    events = [work("WX-1", 1, "a1", block=block, brief_paths=named)]
    board = Board(events)
    led = start(pol, board)
    shared = "bash renderer/tests/box/verify_part_pictures.sh"
    others = {"WX-91": {"verify": shared, "verify_timeout": "3600"},
              "WX-92": {"verify": shared, "verify_timeout": "3600"},
              "WX-93": {"verify": shared, "verify_timeout": "3600"},
              "WX-94": {"verify": "bash tests/box/d.sh", "verify_timeout": "3600"},
              "WX-95": {"verify": "bash tests/box/e.sh", "verify_timeout": "1800"},
              "WX-96": {"verify": "bash tests/box/f.sh", "verify_timeout": "1500"}}
    for n, (k, meta) in enumerate(others.items(), start=1):
        _other_check(led, n, k, meta, f"pictures/{n}.py")
    run(pol, led, board, 10)
    run(pol, led, board, 11)   # a pass with no event of it: its notice is told (STK-5343)
    f = intake.filing(led.get("board:WX-1"), pol, led)
    assert [c[0] for c in f.checks] == list(others) and f.unasked == ()
    assert parts(led, "WX-1") == ["check"]
    def notes() -> list[str]:
        return [t for r, t, _ in board.posted if r == "WX-1" and t.startswith("WX-1 is filed without")]
    (text,) = notes()                                                   # one note names all six
    assert all(f"`verify_with: {k}`" in text for k in others) and "Not asked" not in text
    events.append(work("WX-1", 20, "a2", block=block, kind="issue.edited", action="metadata_updated",
                       metadata={"verify_with": ", ".join(others)}, brief_paths=named))
    run(pol, led, board, 30)
    f = intake.filing(led.get("board:WX-1"), pol, led)
    assert f.checks == () and f.unasked == () and parts(led, "WX-1") == []
    assert len(notes()) == 1                                            # and no second note


# --- the issue's own `cloud.parts` counted up front (STK-5406) -------------------------------------------------------
OWN_PART = {"verify": "bash tests/box/own.sh", "verify_timeout": "3600"}
REPLAY = {"verify": "bash tests/box/replay.sh", "verify_timeout": "3600"}     # what `cloud.parts` runs on `ruled.py`
CHECK_A = ("WX-91", {"verify": "bash tests/box/a.sh", "verify_timeout": "1800"}, "pictures/ruled.py")
CHECK_B = ("WX-92", {"verify": "bash tests/box/b.sh", "verify_timeout": "3600", "verify_with": "WX-79"},
           "pictures/b.py")                                                 # 3,600 s and WX-79's 1,800 s


@pytest.mark.parametrize("checks, ruled, asked, unasked", [
    ((CHECK_A, CHECK_B), True, ["WX-91"], [("WX-92", 14400)]),
    ((CHECK_B, CHECK_A), True, ["WX-91"], [("WX-92", 12600)]),
    ((CHECK_A, CHECK_B), False, ["WX-91", "WX-92"], []),
], ids=["stk-5401-a-first", "b-first", "no-cloud-parts-row"])
def test_stk_5406_the_issues_own_cloud_parts_count_from_the_start_so_a_second_pass_asks_nothing_refused(
        pol, checks, ruled, asked, unasked):
    """STK-5401's paths reached a `cloud.parts` row (the `@scan` and `@chat` replays on `api/app/`), whose seconds were
    added only inside the loop, at a box row that still lacked something and whose change hit those paths. Its first
    note asked STK-4051's check and said STK-4234's would not fit; once STK-4051 was set, its row was carried and
    skipped, the replay parts were not counted, and the second note asked STK-4234. Counted up front, the issue's own
    3,600 s part and the ruled 3,600 s part leave room for A (1,800 s) and none for B (5,400 s), in either order of
    their box rows, and with `verify_with: WX-91` set the next pass asks nothing. With no `cloud.parts` row, both fit,
    as before."""
    import dataclasses
    from test_filing import parts, start, work          # test_filing reads this module's helpers
    from mandately.core.ledger import Row
    if ruled:
        pol = dataclasses.replace(pol, box_rows=((("pictures/ruled.py",), ("WX-80",)),))
    block, named = "scope: renderer:pictures/*\nkeys: none", ["pictures/ruled.py", "pictures/b.py"]
    events = [work("WX-1", 1, "a1", block=block, metadata=OWN_PART, brief_paths=named)]
    board = Board(events)
    led = start(pol, board)
    for k, meta in (("WX-80", REPLAY), ("WX-79", {"verify": "bash tests/box/b2.sh", "verify_timeout": "1800"})):
        led.put(Row(id=f"board:{k}", kind="request", state="done", opened=T0, updated=T0, closed=T0, outcome="done",
                    data={"metadata": meta}))
    for n, (k, meta, path) in enumerate(checks, start=1):
        _other_check(led, n, k, meta, path)
    run(pol, led, board, 10)
    run(pol, led, board, 11)   # a pass with no event of it: its notice is told (STK-5343)
    f = intake.filing(led.get("board:WX-1"), pol, led)
    assert [c[0] for c in f.checks] == asked and [(u[0], u[3]) for u in f.unasked] == unasked
    assert parts(led, "WX-1") == ["check"]
    events.append(work("WX-1", 20, "a2", block=block, kind="issue.edited", action="metadata_updated",
                       metadata={**OWN_PART, "verify_with": ", ".join(asked)}, brief_paths=named))
    run(pol, led, board, 30)
    f = intake.filing(led.get("board:WX-1"), pol, led)
    assert f.checks == () and [u[0] for u in f.unasked] == [u[0] for u in unasked]
    assert parts(led, "WX-1") == []
    assert len([t for r, t, _ in board.posted if r == "WX-1" and t.startswith("WX-1 is filed without")]) == 1


TWELVE = "; ".join(f"/p{n} @ 390,1280" for n in range(12))     # STK-5540's shape: 12 distinct pages in one list


@pytest.mark.parametrize("own, asked, lack", [
    ("/b @ 390; /a @ 390", "/a @ 390; /b @ 390", None),
    ("/a @ 390; /b @ 768", "/a@390; /a @ 390; /b @ 768; /b@768", None),
    ("/a @ 390,1280", "/a @ 390", None),
    ("/a", "/a @ 1280,390,768", None),
    (TWELVE, "/p11 @ 1280; /p3 @ 390", None),
    ("; ".join(reversed(TWELVE.split("; "))), TWELVE, None),
    ("/a @ 390; /b @ 390", "/a @ 390; /c#nav @ 768; /b @ 390,1280",
     "`shots` with `/c#nav @ 768; /b @ 1280` added to its pages"),
    ("/a#x @ 390", "/a @ 390", "`shots` with `/a @ 390` added to its pages"),
    (None, "/a @ 390", "`shots: /a @ 390`"),
    ("login @ 390", "/a @ 390", "`shots: /a @ 390`"),
    ("x login @ 390 y", "login @ 390", None),
    ("/a @ 390", "/a @ 99999", "`shots: /a @ 99999`"),
], ids=["order", "repeats", "wider-own", "own-default-widths", "stk-5540", "twelve-reversed", "one-missing",
        "selector", "no-own", "own-unparsed", "asked-unparsed-held-as-text", "asked-bad-width"])
def test_stk_5737_shots_are_read_as_pages_and_the_lack_names_only_those_missing(own, asked, lack):
    """STK-5540 (12 pages in one list) and STK-5734 were asked again for another check's `shots`, which their own
    already framed in another order: `_uncarried` looked for the other's value as text inside theirs. Read as pages
    (route, selector, width; a page without `@` at each default width), a list that frames every asked page lacks
    nothing, and one that does not is told only the pages to add. A value that does not parse is read as text."""
    got = intake._uncarried("WX-91", (None, own, None, None, None), [], (None, asked, None, None, None), [])
    assert got == ([lack] if lack else [])


def test_stk_5844_an_item_with_no_path_of_its_own_is_asked_no_check_and_nothing_more(pol):
    """STK-5010, a read-only item, was asked four box checks through the `## Consent` block the `plan` tool copied
    from its request, and STK-5227 five web checks the same way. Before its change is open, an item with no brief
    `scope:` line has no path of its own: it is asked no check, and nothing more (until STK-5844 its filing lacked
    `check` for those lines, STK-5228). Its request's block never counts for it, as more checks come."""
    from test_filing import parts, start, work          # test_filing reads this module's helpers
    block = "scope: renderer:pictures/*\nkeys: none"
    board = Board([work("WX-1", 1, "a1", block=block), ev("issue.comment", 2, "WX-1", "a2", Actor(ANN, "Ann"), text="release"),
                   _item("WX-2", 3, "a3", block)])
    led = start(pol, board)
    _other_check(led, 1, "WX-91", {"verify": "bash tests/box/a.sh"}, "pictures/x.py")
    run(pol, led, board, 10)
    assert route(led, "WX-2")["kind"] == "item" and parts(led, "WX-2") == []
    f = intake.filing(led.get("board:WX-2"), pol, led)
    assert f.checks == () and f.unasked == () and f.missing == ()
    _other_check(led, 2, "WX-92", {"verify": "bash tests/box/b.sh"}, "pictures/y.py")
    board.held.append(ev("issue.comment", 11, "WX-2", "a4", AGENT, text="Working on it."))
    run(pol, led, board, 20)
    assert parts(led, "WX-2") == [] and rules_of(led, "WX-2", intake.INCOMPLETE) == []


def test_stk_5228_an_item_with_a_brief_scope_line_is_asked_the_check_it_reaches_on_the_pass_it_appears(pol):
    """The same item with a brief `scope:` line for `pictures/x.py` is asked WX-91's check, as before (STK-5136), and
    on the pass the gap appears, with no event of its own (STK-6067). STK-5539 and STK-6009 were complete when filed;
    another issue's box check came to cover their scope later, dispatch held them for it from that pass, and the notice
    came only at the 100-minute limit. Here WX-91's box check opens, then its `shots` change, each with no event on
    WX-2: one pass records and tells each new gap. After every pass, each released issue whose filing lacks a part, as
    dispatch reads it, has that version recorded, so what dispatch holds on and what intake told are one."""
    from test_filing import parts, start, work          # test_filing reads this module's helpers
    from mandately.core import dispatch
    block, brief = "scope: renderer:pictures/*\nkeys: none", "scope: renderer:pictures/x.py"
    board = Board([work("WX-1", 1, "a1", block=block), ev("issue.comment", 2, "WX-1", "a2", Actor(ANN, "Ann"), text="release"),
                   _item("WX-2", 3, "a3", block, brief_scope=brief)])
    led = start(pol, board)

    def after(n: float) -> list[str]:
        """One pass at minute `n`: the filing comments on WX-2 it posted. Then the invariant, over every open row."""
        told = len(board.posted)
        run(pol, led, board, n)
        for row in led.rows(kind="request", open_only=True):
            f = intake.filing(row, pol, led)
            if intake.released(row, pol, led) and f is not None and f.missing and f.needs != intake.BEFORE:
                assert row.data[intake.CHECKED]["version"] == intake._version(f, row), row.id
                assert dispatch.lacking(f, row, pol).startswith("it waits until it names")
        return [t for r, t, _ in board.posted[told:] if r == "WX-2" and t.startswith("WX-2 is filed without")]
    assert after(10) == [] and parts(led, "WX-2") == []                 # complete when filed
    _other_check(led, 1, "WX-91", {"verify": "bash tests/box/a.sh"}, "pictures/x.py")
    (text,) = after(20)                                                 # its box check opened: told on that pass
    assert parts(led, "WX-2") == ["check"] and "`verify_with: WX-91`" in text
    f = intake.filing(led.get("board:WX-2"), pol, led)
    assert f.checks == (("WX-91", "`verify_with: WX-91`", "pictures/x.py"),)
    assert after(30) == [] and len(rules_of(led, "WX-2", intake.INCOMPLETE)) == 1          # told once
    board.held.append(ev("issue.edited", 35, "WX-2", "a4", AGENT, action="metadata_updated", parent="WX-1",
                         metadata={"impact": "D", "verify_with": "WX-91"}, impact="D", labels=[], title="Item",
                         first_line="Released with WX-1 (impact D)", consent_block=block, brief_scope=brief))
    assert after(40) == [] and parts(led, "WX-2") == []
    _other_check(led, 1, "WX-91", {"verify": "bash tests/box/a.sh", "shots": "/a @ 390"}, "pictures/x.py")
    (text,) = after(50)                                                 # its `shots` changed: told on that pass
    assert parts(led, "WX-2") == ["check"] and "`shots: /a @ 390`" in text
    assert after(60) == [] and len(rules_of(led, "WX-2", intake.INCOMPLETE)) == 2


def test_stk_5228_a_request_with_no_brief_scope_line_still_reads_its_consent(pol):
    """A request's `## Consent` block is its own: with no brief `scope:` line, it is asked the check its block reaches,
    as before, its wildcard lines only for a path its brief names (STK-5306). A parent's never counts (STK-5844)."""
    from test_filing import parts, start, work          # test_filing reads this module's helpers
    for named, asked in (([], []), (["pictures/x.py"], ["WX-91"])):
        board = Board([work("WX-1", 1, "a1", block="scope: renderer:pictures/*\nkeys: none", brief_paths=named)])
        led = start(pol, board)
        _other_check(led, 1, "WX-91", {"verify": "bash tests/box/a.sh"}, "pictures/x.py")
        run(pol, led, board, 10)
        f = intake.filing(led.get("board:WX-1"), pol, led)
        assert route(led, "WX-1")["kind"] == "request"
        assert parts(led, "WX-1") == (["check"] if asked else []) and [c[0] for c in f.checks] == asked


def test_stk_5306_a_wildcard_brief_line_asks_a_check_only_for_a_path_the_brief_names(pol):
    """STK-5297's brief had `scope:` lines for `compiler/tests/*` and `api/tests/*`, named none of the files STK-3804's,
    STK-3930's, STK-3945's and STK-3064's changes touched under them, and was asked for those four checks, about 3 hours
    of other suites at every head. Before its change is open, a path its brief's wildcard `scope:` line reaches asks a
    check only when the brief names it in backticks (the board's `brief_paths`, core.plans `paths_in`); an exact line
    asks it as before; an open change's files decide whatever the brief says."""
    from test_filing import parts, start, work          # test_filing reads this module's helpers
    from mandately.core.ledger import Row
    block = "scope: renderer:*\nkeys: none"
    cases = (("scope: renderer:tests/*", [], False, []),                        # names no file under it: not asked
             ("scope: renderer:tests/*", ["tests/a.py"], False, ["WX-91"]),      # names the file: asked
             ("scope: renderer:tests/a.py", [], False, ["WX-91"]),              # an exact line: asked, as now
             ("scope: renderer:tests/*", [], True, ["WX-91"]))                  # an open change touches it: asked
    for brief, named, opened, asked in cases:
        marks = {"brief_scope": brief, **({intake.NAMED: named} if named else {})}     # as the board sends them
        board = Board([work("WX-1", 1, "a1", block=block),
                       ev("issue.comment", 2, "WX-1", "a2", Actor(ANN, "Ann"), text="release"),
                       _item("WX-2", 3, "a3", block, **marks)])
        led = start(pol, board)
        _other_check(led, 1, "WX-91", {"verify": "bash tests/box/a.sh"}, "tests/a.py")
        if opened:
            led.put(Row(id="git:acme/renderer#9", kind="land", state="open", opened=T0, updated=T0,
                        data={"repo": "acme/renderer", "paths": ["tests/a.py"], "issue": "WX-2"}))
        run(pol, led, board, 10)
        assert led.get("board:WX-2").data.get(intake.NAMED) == (named or None)
        f = intake.filing(led.get("board:WX-2"), pol, led)
        assert [c[0] for c in f.checks] == asked, (brief, named, opened)
        assert parts(led, "WX-2") == (["check"] if asked else []), (brief, named, opened)


def test_stk_5228_an_item_with_an_open_change_is_asked_what_its_files_reach(pol):
    """An item's open change decides, whatever its brief names: its file `pictures/x.py` reaches WX-91's check."""
    from test_filing import parts, start, work          # test_filing reads this module's helpers
    from mandately.core.ledger import Row
    block = "scope: renderer:pictures/*\nkeys: none"
    board = Board([work("WX-1", 1, "a1", block=block), ev("issue.comment", 2, "WX-1", "a2", Actor(ANN, "Ann"), text="release"),
                   _item("WX-2", 3, "a3", block)])
    led = start(pol, board)
    _other_check(led, 1, "WX-91", {"verify": "bash tests/box/a.sh"}, "pictures/x.py")
    led.put(Row(id="git:acme/renderer#9", kind="land", state="open", opened=T0, updated=T0,
                data={"repo": "acme/renderer", "paths": ["pictures/x.py"], "issue": "WX-2"}))
    run(pol, led, board, 10)
    f = intake.filing(led.get("board:WX-2"), pol, led)
    assert parts(led, "WX-2") == ["check"]
    assert [c[0] for c in f.checks] == ["WX-91"]


CHAT = "app/src/i18n/locales/en/chat.json"
RENDERER_ONLY = ("docker run --rm -w /app renderer-test pytest renderer/tests/unit && bash admin/scripts/e2e.sh "
                 "&& bash ./renderer/tests/box/measure_clip_capacity.sh")


@pytest.mark.parametrize("verify, also, opened, asked", [
    (RENDERER_ONLY, None, False, False),                                        # STK-5476: names no `app/`
    ("bash tools/testbox/standard-check.sh app --affected", None, False, True),  # names `app`: asked, as now
    ("cd app && npm test", None, False, True),
    ("npm test", None, False, True),                                            # names no folder of its change
    ("bash renderer/tests/a.sh", "cd 'app' && npm test", False, False),         # STK-5844: a borrowed part reads
    #                                                                             only its own issue's paths, none here
    ("bash renderer/tests/a.sh", "curl https://x.test/app/ok", False, False),   # a URL names no folder
    (RENDERER_ONLY, None, True, False),                                         # an open change: the same rule
    ("npm --prefix app/ test", None, True, True),
], ids=["stk-5476-renderer-only", "standard-check-app", "cd-app", "bare-npm-test", "verify-with-borrowed",
        "url", "open-change-renderer-only", "open-change-names-app"])
def test_stk_5486_another_issues_check_is_asked_only_where_its_commands_name_the_folder(pol, verify, also, opened,
                                                                                       asked):
    """STK-5476, a one-key copy fix to `app/src/i18n/locales/*/chat.json`, was asked STK-4052's check because
    STK-4052's change touched that file too, though its `verify` ran only renderer tests, the admin e2e and a renderer
    script, its `-w /app` a folder inside its image: up to an hour of other suites at every head. A path of the other
    check's change counts only in a folder a part of that check names in its command (its own `verify` or one its
    `verify_with` names), read against the first segments of that change's paths; where they name none, every path
    counts, as before. A part its `verify_with` borrows reads only what its own issue's change touched (STK-5844):
    WX-93 has none on record. Not asked is not listed as unasked either."""
    from test_filing import parts, start, work          # test_filing reads this module's helpers
    from mandately.core.ledger import Row
    block = f"scope: renderer:{CHAT}\nkeys: none"
    board = Board([work("WX-1", 1, "a1", block=block, brief_scope=f"scope: renderer:{CHAT}")])
    led = start(pol, board)
    meta = {"verify": verify, **({"verify_with": "WX-93"} if also else {})}
    _other_check(led, 1, "WX-91", meta, CHAT, "renderer/x.py")
    if also:
        led.put(Row(id="board:WX-93", kind="request", state="done", opened=T0, updated=T0, closed=T0, outcome="done",
                    data={"metadata": {"verify": also}}))
    if opened:
        led.put(Row(id="git:acme/renderer#9", kind="land", state="open", opened=T0, updated=T0,
                    data={"repo": "acme/renderer", "paths": [CHAT], "issue": "WX-1"}))
    run(pol, led, board, 10)
    f = intake.filing(led.get("board:WX-1"), pol, led)
    assert [c[0] for c in f.checks] == (["WX-91"] if asked else []) and not f.unasked
    assert [c[2] for c in f.checks] == ([CHAT] if asked else [])
    assert parts(led, "WX-1") == (["check"] if asked else [])


def test_stk_5486_the_folders_a_checks_commands_name():
    """`_read_by` reads words, never parts of words: `renderer` alone names `renderer/`, `rendering` does not, and
    a path inside the box (`/app`) or a URL names nothing."""
    from mandately.core.minter import Part
    paths = ["app/a.json", "renderer/x.py", "README.md"]
    read = lambda *cmds: set(intake._read_by([Part("WX-9", c, 60) for c in cmds], paths))
    assert read("docker build -f renderer/Dockerfile renderer") == {"renderer"}
    assert read("rendering app-tests --cwd=/app https://h/app") == set()
    assert read('sh -c "cd app;make"', "cat ./README.md>out") == {"app", "README.md"}
    assert read("ls $(echo renderer/x)", None) == {"renderer"}
    assert read('echo "=== app tests rc=$a"; bash renderer/t.sh') == {"renderer"}   # an echo's text (STK-5844)
    assert read("for d in {app,renderer}; do ls $d; done") == {"app", "renderer"}


def _item(ref: str, n: float, eid: str, block: str, **marks) -> Event:
    """An item an agent filed under WX-1, released with it, with its request's block copied in (core.tools `_plan`)."""
    return ev("issue.created", n, ref, eid, AGENT, status="backlog", title="Item", parent="WX-1",
              metadata={"impact": "D"}, impact="D", labels=[], first_line="Released with WX-1 (impact D)",
              creator=AGENT.id, consent_block=block, **marks)


def test_stk_5228_the_plan_tool_reads_a_filed_items_paths_from_its_brief_not_its_requests_block():
    """The same read in the `plan` tool's note on items that change the same file (core.tools `_same_files`): a
    sub-issue filed already names its paths by its brief's own `scope:` lines, never by the `## Consent` block copied
    from its request, which every item shares. WX-31 and WX-32 hold the same block; only their briefs' lines meet."""
    from mandately.core.ledger import Row
    block = "scope: mandately:src/a.py\nscope: mandately:src/b.py\nkeys: none"
    led = SQLiteLedger()
    for key, brief in (("WX-31", "scope: mandately:src/a.py"), ("WX-32", "scope: mandately:src/b.py"),
                       ("WX-33", "scope: mandately:src/b.py")):
        led.put(Row(id=f"board:{key}", kind="request", state="filed", opened=T0, updated=T0,
                    consent={"description": block}, data={intake.BRIEF: brief}))
    wanted = [{"title": f"Item {n}", "brief": "", "after": []} for n in (1, 2, 3)]
    filed_as = {1: ("WX-31", "Item 1"), 2: ("WX-32", "Item 2"), 3: ("WX-33", "Item 3")}
    assert tools._same_files(wanted, ["WX-31", "WX-32", "WX-33"], filed_as, led) == \
        [("WX-32", "WX-33", "mandately:src/b.py")]


# --- a filing still being written (STK-5343) ---------------------------------------------------------------------------
def _told(board, led) -> tuple[list, list, list]:
    """What the board was told: its comments, its wakes and the asks on the ledger."""
    return list(board.posted), list(board.woken), list(led.rows(kind="ask"))


@pytest.mark.parametrize("by", [AGENT, Actor(BO, "Bo")], ids=["filed-by-an-agent", "filed-by-a-person"])
def test_stk_5343_a_filing_whose_metadata_lands_on_the_next_pass_is_told_nothing(pol, by):
    """STK-5342 was filed through the `plan` tool at 19:07:39, and Multica keeps no metadata sent with a new issue, so
    each key is written after it (adapters/multica.py `file_issue`). A pass read the issue between them and told the
    Conductor it lacked its `playbook` and `serves`, 14 s after its filing, as the last key landed. The pass that reads
    the filing holds its notice, the next one reads the keys, and nobody is told or woken or asked on either pass."""
    from test_filing import FBoard, parts, start, work          # test_filing reads this module's helpers
    board = FBoard([work("WX-1", 1, "a1", by=by, metadata={"playbook": None, "serves": None})])
    led = start(pol, board)
    run(pol, led, board, 10)                                    # the filing, read before its keys landed
    assert parts(led, "WX-1") == ["playbook", "outcome"] and len(rules_of(led, "WX-1", intake.INCOMPLETE)) == 1
    assert _told(board, led) == ([], [], []) and list(led.marks(intake.MARK)) == ["intake:consent:WX-1"]
    board.held.append(work("WX-1", 12, "b1", by=by, kind="issue.edited", action="metadata_updated"))
    run(pol, led, board, 20)                                    # its keys, on the next pass
    assert parts(led, "WX-1") == [] and _told(board, led) == ([], [], []) and led.marks(intake.MARK) == {}
    run(pol, led, board, 30)
    assert _told(board, led) == ([], [], [])
    board = FBoard([work("WX-1", 1, "a1", by=AGENT), work("WX-2", 2, "a2", by=by)])   # an issue filed whole
    led = start(pol, board)
    for n in (10, 20):
        run(pol, led, board, n)
    assert parts(led, "WX-1") == parts(led, "WX-2") == [] and not rules_of(led, "WX-1", intake.INCOMPLETE)
    assert _told(board, led) == ([], [], []) and led.marks(intake.MARK) == {}


@pytest.mark.parametrize("by", [AGENT, Actor(BO, "Bo")], ids=["filed-by-an-agent", "filed-by-a-person"])
def test_stk_5343_a_part_that_never_lands_is_told_once_naming_only_it_once_the_issue_settled(pol, by):
    """The same filing whose `serves` never lands: its `playbook` lands on the next pass, and the pass after, with no
    event of the issue, tells it once, naming its outcome item alone; nothing more after that."""
    from test_filing import FBoard, parts, start, work          # test_filing reads this module's helpers
    board = FBoard([work("WX-1", 1, "a1", by=by, metadata={"playbook": None, "serves": None})])
    led = start(pol, board)
    run(pol, led, board, 10)
    board.held.append(work("WX-1", 12, "b1", by=by, kind="issue.edited", action="metadata_updated",
                           metadata={"serves": None}))
    run(pol, led, board, 20)                                    # its playbook landed: a new version, held again
    assert parts(led, "WX-1") == ["outcome"] and _told(board, led) == ([], [], [])
    run(pol, led, board, 30)                                    # a pass with no event of it: it is told
    posted, woken, asked = _told(board, led)
    if by == AGENT:                                             # the agent that filed it is woken with the parts
        ((ref, agent, text),) = woken
        assert (ref, agent) == ("WX-1", AGENT.id) and posted == [] and asked == []
    else:                                                       # the comment, and one ask to the person who filed it
        ((ref, text, mention), _ask) = posted
        assert (ref, mention) == ("WX-1", []) and woken == [] and [a.data["to"] for a in asked] == [BO]
        assert asked[0].data["shape"]["what"] == "WX-1 is filed without the outcome item it serves. Will you add them?"
    assert "- The outcome item it serves:" in text and "- Its playbook" not in text
    run(pol, led, board, 40)
    assert _told(board, led) == (posted, woken, asked)          # told once


def test_stk_4757_unreleased_work_in_todo_goes_back_to_backlog_once_its_filing_settles(pol):
    """STK-6017 to STK-6024, STK-6004, STK-6005 and STK-6008 were filed on 19 December 2026 with no status, so the
    board put them in its default, `todo`, which Mandately reads as admitted, and `unreleased_work` found them after
    the fact. Intake moves such work back to backlog on the first pass its filing settled, with one note each (an item
    filed ahead of its request's release too, as STK-4797 to STK-4810 were on 3 December, with none of its own: its
    request's note says it, STK-3667), and a person's drag to `todo` goes back the same way, and a note the board
    refused is posted on the next pass, once.
    Released work (a plan's item under a released request), a standing issue and work a person holds stay where they
    were filed, and an issue whose metadata lands on the next pass is read as it lands."""
    class Moving(Board):
        capabilities = frozenset({"issues"})
        moves: list[tuple[str, str]] = []

        def move_issue(self, ref, status, unassign=False):
            self.moves.append((ref, status))

    todo = {"status": "todo", "block": C_BLOCK}
    board = Moving([*(filed(f"WX-{n}", n, f"a{n}", "Ready to release (impact C)", **todo) for n in (1, 2, 3)),
                    filed("WX-4", 4, "a4", **todo),                                 # class D, the Reviewer's too
                    filed("WX-5", 5, "a5", "Ready to release (impact C)", C_BLOCK),
                    ev("issue.comment", 6, "WX-5", "a6", text="release"),
                    filed("WX-6", 7, "a7", "Ready to release (impact C)", parent="WX-5", metadata={"plan": "WX-5"},
                          **todo),                                                  # a plan's item, released with it
                    filed("STK-353", 8, "a8", "Filed", None, status="todo"),        # standing work
                    filed("WX-8", 9, "a10", "Ready to release (impact C)", parent="WX-1", metadata={"plan": "WX-1"},
                          **todo),                                                  # filed ahead of WX-1's release
                    filed("WX-9", 10, "a11", "Ready to release (impact C)", assignee=BO, assignee_type="person",
                          **todo),                                                  # a person holds it: theirs
                    filed("WX-7", 18, "a9", "Waits on: ann", None, status="todo")],  # an ask, its metadata to come
                   refuse=[False, True])                                # WX-5's release told, WX-1's note refused
    led = SQLiteLedger()
    run(pol, led, board, 20, first=True)                        # each filing read, none settled yet
    assert board.moves == []
    board.held.append(ev("issue.edited", 22, "WX-7", "b1", metadata={"ledger_kind": "ask"}, first_line="Waits on: ann"))
    run(pol, led, board, 25)                                    # settled, but for WX-7, whose metadata landed
    assert sorted(board.moves) == [(f"WX-{n}", "backlog") for n in (1, 2, 3, 4, 8)]
    assert list(led.marks(intake.MARK)) == [f"{intake.MARK}consent:WX-7", f"{intake.MARK}filed_back:WX-1"]
    assert not any(ref == "WX-1" and text.startswith("Moved back") for ref, text, _ in board.posted)
    board.held.append(ev("issue.status", 27, "WX-2", "b2", Actor(ANN, "Ann"), **{"from": "backlog", "to": "todo"}))
    run(pol, led, board, 30)                                    # a person's drag, read where it landed
    assert len(board.moves) == 5 and led.get("board:WX-2").state == "admitted"     # the own rules' `todo`
    assert [ref for ref, text, _ in board.posted if text.startswith("Moved back")][-1] == "WX-1"   # its note, now
    for n in (40, 50):
        run(pol, led, board, n)
    assert board.moves[5:] == [("WX-2", "backlog")]             # back once, and nothing more
    states = {ref: led.get(f"board:{ref}").state for ref in ("WX-1", "WX-2", "WX-4", "WX-6", "STK-353", "WX-7",
                                                              "WX-9")}
    assert states == {"WX-1": "filed", "WX-2": "filed", "WX-4": "filed", "WX-6": "admitted", "STK-353": "admitted",
                      "WX-7": "admitted", "WX-9": "admitted"}   # the own rules' backlog and `todo`
    assert [t.reason for t in rules_of(led, "WX-1", "intake.filed")] == [
        "Nobody released WX-1, so it moved from `admitted` back to `filed`, where work waits for its release."]
    notes = {ref: text for ref, text, _ in board.posted if text.startswith("Moved back")}
    assert notes["WX-1"] == ("Moved back to `backlog`, as nobody released WX-1 yet. A move on the board is no release: "
                             "it starts on a person's `release` on this issue.")
    assert notes["WX-4"].endswith("on this issue, or once the Reviewer agrees to release it.")
    assert "WX-8" not in notes                                  # WX-1's note says it: no run of the Planner
    assert sum(text.startswith("Moved back") for _, text, _ in board.posted) == 5
    assert not [f for f in health.check(pol, led, mins(300), mins(300) - health.WINDOW) if f.kind == "unreleased_work"]
