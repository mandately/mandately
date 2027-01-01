"""Repeats filed (STK-4544): a kind of finding the watch finds on 2 passes in 14 days (lifecycle.yml `repeats`, the
default pack's) files one request on the board with its evidence from the ledger, adds each later time to it, and
files a new one only once that request closed (core.repeats). Since STK-4766 a repeat counts per kind and cause, only
the spells nothing cleared on its own, each subject once; the cases are the nine requests its first pass filed on
a team's 18 hours of findings (STK-4737 to STK-4745, 2026-12-03), with made-up names.

Every name and time here is made up for the test."""
from __future__ import annotations

import dataclasses
import json
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest

from conftest import FakeBoard
from mandately.core import heals, health, mainline, policy, reactions, repeats, schema, watch
from mandately.core.events import Actor, Event
from mandately.core.ledger import Row, SQLiteLedger
from mandately.core.policy import Reaction
from test_findings import a_pass, late
from test_headline_health import AGENT, NOW, apply, clean, pol, rules  # noqa: F401 - `pol`, `rules` are fixtures
from test_reads import BoardSource

KIND = "failed_runs"
CLASS = ("What its times share beyond themselves, read from each time's own comment and not only its line. Its plan "
         "writes it here before any build.")
DONE = ("A check that fails on a new time of this class, not only on the times listed above. Its plan writes it here "
        "before any build. The review sends back a change whose check names only the listed issues.")
RUN_A, RUN_B, RUN_C = "board:WX-2/runs/r1", "board:WX-3/runs/r2", "board:WX-4/runs/r3"


class Filing(FakeBoard):
    """A board that files issues and takes comments, each kept."""
    capabilities = frozenset({"issues"})

    def __init__(self) -> None:
        self.filed: list[dict] = []
        self.comments: list[tuple[str, str]] = []
        self.moved: list[tuple[str, str]] = []
        self.closes: list[str] = []

    def file_issue(self, title, description, project=None, assignee=None, metadata=None, parent=None, status=None):
        self.filed.append({"title": title, "description": description, "project": project,
                           "metadata": dict(metadata or {}), "status": status})
        return f"WX-{100 + len(self.filed)}"

    def comment(self, ref, text, mention=()):
        self.comments.append((ref, text))
        return f"c{len(self.comments)}"

    def move_issue(self, ref, status, unassign=False):
        self.moved.append((ref, status))

    def close_issue(self, ref, status=None):
        self.closes.append(ref)
        return True


def rules_of(pol, conf: dict):
    """`pol` with lifecycle.yml `repeats` as `conf`, its source rows read from it as the loader reads them."""
    return dataclasses.replace(pol, repeats=conf, repeat_sources=policy._repeat_sources(
        conf, policy._default_block("lifecycle.yml", "repeats")))


def seen(pol, led, monkeypatch, at, *units, kind=KIND, causes=None) -> None:
    """One pass of the watch's findings at `at`: `kind` found on `units`, nothing else (none: nothing found), each
    unit's cause in `causes` where its kind names one."""
    found = [health.Finding(kind, len(units), list(units), data={health.CAUSE: causes} if causes else {})] \
        if units else []
    monkeypatch.setattr(health, "check", lambda *a, **k: found)
    health.keep(pol, led, at)


def heal(led, unit, at, kind=KIND) -> None:
    """A heal tried on the finding of `unit`, recorded by core.heals `healed`: its row moves to `healing`, then
    `verifying`."""
    rid = health.finding_id(kind, unit)
    heals.healed(Reaction(key="heals.rerun", on="", heal="rerun", verify_min=30), SimpleNamespace(row=led.get(rid)),
                 f"{rid}#heal@{at}", "The failed run was started again.", {}, at, led)


def test_a_kind_found_on_two_passes_in_14_days_files_one_request_with_its_evidence(pol, monkeypatch):
    led, board = SQLiteLedger(), Filing()
    seen(pol, led, monkeypatch, NOW, RUN_A)
    seen(pol, led, monkeypatch, NOW + timedelta(hours=1))                           # it ended on its own: it counts
    assert repeats.run(board, pol, led, NOW + timedelta(hours=1), True) == [] and board.filed == []  # once: no repeat
    later = NOW + timedelta(days=3)
    seen(pol, led, monkeypatch, later, RUN_A, RUN_B)
    heal(led, RUN_A, later + timedelta(minutes=10))                                 # a heal that did not clear it
    assert repeats.run(board, pol, led, later, True) == [] and board.filed == []       # RUN_B is still open
    later += timedelta(minutes=31)
    seen(pol, led, monkeypatch, later, RUN_A)                                       # RUN_B ended; RUN_A is open
    assert repeats.run(board, pol, led, later, True) == []
    [req] = board.filed
    assert req["title"] == "A finding keeps coming back: failed_runs, 2 times in 14 days"
    assert req["metadata"] == {"kind": "defect", "signature": "repeat:failed_runs"} and req["project"] is None
    text = req["description"]
    for evidence in (RUN_A, RUN_B, f"`{health.finding_id(KIND, RUN_A)}`", f"`{health.finding_id(KIND, RUN_B)}`",
                     "Heals tried: 1", "`findings.healing`: The failed run was started again.", "Heals tried: 0",
                     "still open", "lifecycle.yml `repeats`"):
        assert evidence in text, evidence
    assert "—" not in text
    row = led.get(f"{repeats.KIND}:{KIND}/1")
    assert (row.state, row.refs, row.data["issue"], row.data["rows"]) == (
        repeats.OPEN, ["board:WX-101"], "WX-101", sorted([health.finding_id(KIND, RUN_A),
                                                          health.finding_id(KIND, RUN_B)]))
    assert [(t.from_state, t.to_state, t.rule) for t in led.transitions(row.id)] == [(None, "open", repeats.FILED)]
    assert repeats.run(board, pol, led, later + timedelta(minutes=5), True) == [] and len(board.filed) == 1


def test_a_heal_counts_once_and_lists_its_healing_line_alone_never_its_verifying(pol, monkeypatch):
    led, board = SQLiteLedger(), Filing()
    seen(pol, led, monkeypatch, NOW, RUN_A)
    heal(led, RUN_A, NOW + timedelta(minutes=10))
    rid = health.finding_id(KIND, RUN_A)
    assert [t.rule for t in led.transitions(rid)][-2:] == [heals.HEALING, heals.VERIFYING]
    for hours, units in ((1, (RUN_B,)), (2, (RUN_C,)), (3, ())):                   # its heal cleared it: listed
        seen(pol, led, monkeypatch, NOW + timedelta(hours=hours), *units)
    assert repeats.run(board, pol, led, NOW + timedelta(hours=3), True) == []
    [req] = board.filed
    mine = req["description"].split(f"Row `{rid}`.")
    assert "Heals tried: 1" in mine[0] and "Heals tried: 2" not in req["description"]
    assert req["description"].count(f"`{heals.HEALING}`: The failed run was started again.") == 1
    assert f"`{heals.VERIFYING}`" not in req["description"]


def test_a_third_time_updates_its_request_at_most_once_a_day_and_never_files_a_second(pol, monkeypatch):
    led, board = SQLiteLedger(), Filing()
    seen(pol, led, monkeypatch, NOW, RUN_A)
    seen(pol, led, monkeypatch, NOW + timedelta(hours=1), RUN_B)
    seen(pol, led, monkeypatch, NOW + timedelta(hours=1, minutes=31))
    repeats.run(board, pol, led, NOW + timedelta(hours=1, minutes=31), True)
    assert len(board.filed) == 1
    third = NOW + timedelta(hours=3)
    seen(pol, led, monkeypatch, third, RUN_C)
    seen(pol, led, monkeypatch, third + timedelta(hours=1))
    repeats.run(board, pol, led, third + timedelta(hours=1), True)
    assert board.comments == []                                 # under `update_h` since the request was filed
    day = NOW + timedelta(hours=26)
    repeats.run(board, pol, led, day, True)
    [(ref, text)] = board.comments
    assert ref == "WX-101" and RUN_C in text and RUN_A not in text and len(board.filed) == 1
    row = led.get(f"{repeats.KIND}:{KIND}/1")
    assert row.state == repeats.OPEN and health.finding_id(KIND, RUN_C) in row.data["rows"]
    assert [t.rule for t in led.transitions(row.id)] == [repeats.FILED, repeats.BACK]
    repeats.run(board, pol, led, day + timedelta(days=2), True)
    assert len(board.comments) == 1                             # nothing came back since


def test_a_kind_found_once_on_one_pass_or_more_than_14_days_apart_files_nothing(pol, monkeypatch):
    led, board = SQLiteLedger(), Filing()
    seen(pol, led, monkeypatch, NOW, RUN_A, RUN_B, RUN_C)       # 3 units, found by one pass: one time
    assert repeats.run(board, pol, led, NOW, True) == []
    seen(pol, led, monkeypatch, NOW + timedelta(hours=1))
    far = NOW + timedelta(days=15)
    seen(pol, led, monkeypatch, far, RUN_B)
    repeats.run(board, pol, led, far, True)
    assert board.filed == [] and list(led.rows(kind=repeats.KIND)) == []


def test_with_writes_off_it_is_recorded_once_filed_by_the_first_pass_that_can_or_lapses(pol, monkeypatch):
    led, board = SQLiteLedger(), Filing()
    seen(pol, led, monkeypatch, NOW, RUN_A)
    seen(pol, led, monkeypatch, NOW + timedelta(hours=1), RUN_B)
    seen(pol, led, monkeypatch, NOW + timedelta(minutes=91))
    for minutes in (91, 96):
        assert repeats.run(board, pol, led, NOW + timedelta(minutes=minutes), False) == []
    row = led.get(f"{repeats.KIND}:{KIND}/1")
    [t] = led.transitions(row.id)
    assert (row.state, t.rule, board.filed) == (repeats.SHADOW, repeats.WOULD_FILE, [])
    assert t.reason.startswith('Would file the request "A finding keeps coming back: failed_runs, 2 times')
    repeats.run(board, pol, led, NOW + timedelta(hours=2), True)
    assert len(board.filed) == 1 and led.get(row.id).state == repeats.OPEN

    led, board = SQLiteLedger(), Filing()                       # a shadow whose times passed out of the window
    seen(pol, led, monkeypatch, NOW, RUN_A)
    seen(pol, led, monkeypatch, NOW + timedelta(hours=1), RUN_B)
    seen(pol, led, monkeypatch, NOW + timedelta(hours=1, minutes=31))
    repeats.run(board, pol, led, NOW + timedelta(hours=1, minutes=31), False)
    repeats.run(board, pol, led, NOW + timedelta(days=14, minutes=30), True)
    row = led.get(f"{repeats.KIND}:{KIND}/1")
    assert (row.state, row.closed is not None, board.filed) == (repeats.LAPSED, True, [])


def close(pol, led, key: str, at, to: str = "done") -> None:
    """The request `key` filed an hour before `at` and closed at `at` (`to`: done or cancelled) by an agent, as the
    board says it."""
    apply(pol, led, "issue.created", at - timedelta(hours=1), key, status="todo", impact="D")
    apply(pol, led, "issue.status", at, key, AGENT, **{"from": "todo", "to": to})


def filed_twice(pol, led, monkeypatch, board) -> repeats.Row:
    """`failed_runs` found on two passes an hour apart, each ended, its request WX-101 filed: its row."""
    seen(pol, led, monkeypatch, NOW, RUN_A)
    seen(pol, led, monkeypatch, NOW + timedelta(hours=1), RUN_B)
    seen(pol, led, monkeypatch, NOW + timedelta(hours=1, minutes=31))
    repeats.run(board, pol, led, NOW + timedelta(hours=1, minutes=31), True)
    return led.get(f"{repeats.KIND}:{KIND}/1")


def test_a_class_request_closed_before_its_class_is_quiet_is_moved_back_and_mandately_closes_it_once_quiet(
        pol, monkeypatch):
    """STK-5238 item 3: one standing request per class. Its work closing is no proof the class is gone (19 requests
    of 5 to 8 December closed on their one instance): a done before the class read zero for `quiet_days` is refused,
    the request moved back once, and Mandately closes it once nothing of the class was found for 7 days since."""
    led, board = SQLiteLedger(), Filing()
    row = filed_twice(pol, led, monkeypatch, board)
    assert row.data["class"] == KIND and board.filed[0]["description"].count("7 days") == 1
    done = NOW + timedelta(hours=5)
    close(pol, led, "WX-101", done)
    assert repeats.run(board, pol, led, done + timedelta(minutes=1), True) == []
    assert board.moved == [("WX-101", "todo")] and board.closes == []
    [(ref, text)] = board.comments
    assert ref == "WX-101" and text.startswith("Not closed: it read zero for 1 min of the 7 days that close it.")
    row = led.get(row.id)
    assert (row.state, row.data[repeats.FIXED], [t.rule for t in led.transitions(row.id)][-1]) == (
        repeats.OPEN, done.isoformat(), repeats.REFUSED)
    repeats.run(board, pol, led, done + timedelta(minutes=2), True)                  # refused once for that close
    assert len(board.moved) == 1
    apply(pol, led, "issue.status", done + timedelta(minutes=3), "WX-101", health.BOT, **{"from": "done", "to": "todo"})
    repeats.run(board, pol, led, done + timedelta(days=6), True)
    assert board.closes == [] and led.get(row.id).state == repeats.OPEN
    repeats.run(board, pol, led, done + timedelta(days=7), True)                     # 7 days since its work closed
    row = led.get(row.id)
    assert board.closes == ["WX-101"] and (row.state, [t.rule for t in led.transitions(row.id)][-1]) == (
        repeats.CLOSED, repeats.ENDED)


def test_a_class_that_comes_back_opens_its_request_again_and_files_no_second(pol, monkeypatch):
    """STK-5238 item 3: a class that comes back after its request closed reopens that request, in the status a request
    waits for its release in, with the times since as one comment: never a new round (STK-4968, then STK-5232). It takes
    as many times, in as many days, as file one: STK-4930 was opened again on one failed run (2026-12-31)."""
    led, board = SQLiteLedger(), Filing()
    row = filed_twice(pol, led, monkeypatch, board)
    close(pol, led, "WX-101", NOW + timedelta(hours=4), to="cancelled")             # a cancel stands
    repeats.run(board, pol, led, NOW + timedelta(hours=5), True)
    row = led.get(row.id)
    assert (row.state, board.moved, board.comments) == (repeats.CLOSED, [], [])
    seen(pol, led, monkeypatch, NOW + timedelta(days=2), RUN_C)
    seen(pol, led, monkeypatch, NOW + timedelta(days=2, minutes=31))                # it ended, past the 30 that count
    assert repeats.run(board, pol, led, NOW + timedelta(days=2, minutes=32), True) == []
    assert led.get(row.id).state == repeats.CLOSED and board.moved == []            # one time opens nothing
    seen(pol, led, monkeypatch, NOW + timedelta(days=17), RUN_A)
    seen(pol, led, monkeypatch, NOW + timedelta(days=17, minutes=31))
    repeats.run(board, pol, led, NOW + timedelta(days=17, minutes=32), True)
    assert led.get(row.id).state == repeats.CLOSED                                  # the first is past the 14 days
    seen(pol, led, monkeypatch, NOW + timedelta(days=18), RUN_B)
    seen(pol, led, monkeypatch, NOW + timedelta(days=18, minutes=31))
    assert repeats.run(board, pol, led, NOW + timedelta(days=18, minutes=32), True) == []
    assert len(board.filed) == 1 and board.moved == [("WX-101", "backlog")]
    [(ref, text)] = board.comments
    assert ref == "WX-101" and RUN_A in text and RUN_B in text and RUN_C not in text and "so it is open again" in text
    row = led.get(row.id)
    assert (row.state, row.closed, row.data["round"]) == (repeats.OPEN, None, 1)
    assert [t.rule for t in led.transitions(row.id)][-1] == repeats.REOPENED
    assert list(led.rows(kind=repeats.KIND)) == [row]


def test_a_request_from_before_a_class_closes_as_it_did_and_its_kind_reopens_it(pol, monkeypatch):
    """A request filed before STK-5238 (its row has no `class`) closes when its request closes, as it did; its kind
    coming back reopens it in place of a new round."""
    led, board = SQLiteLedger(), Filing()
    row = filed_twice(pol, led, monkeypatch, board)
    row.data.pop("class")
    led.put(row)
    close(pol, led, "WX-101", NOW + timedelta(hours=5))
    repeats.run(board, pol, led, NOW + timedelta(hours=6), True)
    assert led.get(row.id).state == repeats.CLOSED and board.moved == []
    for hours, run in ((7, RUN_C), (9, RUN_A)):
        seen(pol, led, monkeypatch, NOW + timedelta(hours=hours), run)
        seen(pol, led, monkeypatch, NOW + timedelta(hours=hours + 1))
    repeats.run(board, pol, led, NOW + timedelta(hours=10), True)
    assert led.get(row.id).state == repeats.OPEN and len(board.filed) == 1


@pytest.mark.parametrize("cleared_by, reopens", [("a heal", False), ("a fix by hand", True)])
def test_a_closed_request_opens_again_only_on_a_time_that_ended_and_counts_never_on_one_still_open(
        pol, monkeypatch, cleared_by, reopens):
    """STK-5328: STK-4741 (`slots`) opened again on 9 December on a spell open 30 min while its heal row's wake
    stood; the heal then cleared it, which never counts. A spell still open opens nothing, however long it stands: once
    a heal clears it, still nothing; once a fix by hand clears it, it counts and opens the request, as the second."""
    led, board = SQLiteLedger(), Filing()
    row = filed_twice(pol, led, monkeypatch, board)
    close(pol, led, "WX-101", NOW + timedelta(hours=4), to="cancelled")
    repeats.run(board, pol, led, NOW + timedelta(hours=5), True)
    assert led.get(row.id).state == repeats.CLOSED
    back = NOW + timedelta(days=2)
    seen(pol, led, monkeypatch, back - timedelta(hours=2), RUN_A)                   # one time that ended and counts
    seen(pol, led, monkeypatch, back - timedelta(hours=1))
    seen(pol, led, monkeypatch, back, RUN_C)
    heal(led, RUN_C, back + timedelta(minutes=1))                                   # the heal row's wake stands
    for minutes in (31, 476):                                                       # past its floor, still open
        assert repeats.run(board, pol, led, back + timedelta(minutes=minutes), True) == []
        [s] = [s for s in repeats.spells(led, back - timedelta(minutes=1))[(KIND, "")] if s.subject == RUN_C]
        assert (s.cleared, s.out(pol.repeats)) == (None, "it is still open")
        assert (led.get(row.id).state, board.moved, board.comments) == (repeats.CLOSED, [], [])
    if cleared_by == "a fix by hand":
        by_hand(led, RUN_C, "clear wait", back + timedelta(minutes=477), kind=KIND)
    seen(pol, led, monkeypatch, back + timedelta(minutes=480))                      # it cleared
    assert repeats.run(board, pol, led, back + timedelta(minutes=481), True) == []
    row = led.get(row.id)
    assert (row.state, board.moved) == ((repeats.OPEN, [("WX-101", "backlog")]) if reopens else (repeats.CLOSED, []))
    assert len(board.filed) == 1 and list(led.rows(kind=repeats.KIND)) == [row]


@pytest.mark.parametrize("kind", repeats.LEVERS)
def test_a_lever_that_stands_again_files_nothing(pol, monkeypatch, kind):
    """A `hold` or a shift said twice on the control issue is what a person or the rules chose, not a defect."""
    led, board = SQLiteLedger(), Filing()
    seen(pol, led, monkeypatch, NOW, "board:WX-1", kind=kind)
    seen(pol, led, monkeypatch, NOW + timedelta(hours=1), kind=kind)
    seen(pol, led, monkeypatch, NOW + timedelta(hours=2), "board:WX-1", kind=kind)
    assert repeats.run(board, pol, led, NOW + timedelta(hours=2), True) == []
    assert board.filed == [] and list(led.rows(kind=repeats.KIND)) == []

def alert(led, key: str, at, closed=None) -> str:
    """An incident of the alert `key` (core.incidents), opened at `at`: its row id."""
    rid = f"incident:grafana:{key}@{at.isoformat()}"
    led.put(Row(id=rid, kind="incident", state="closed" if closed else "triaging", opened=at, updated=at,
                closed=closed, data={"key": key, "issue": "WX-9", "name": "API 5xx error rate high"}))
    return rid


def test_a_product_alert_that_keeps_firing_files_once_no_incident_of_it_is_open(pol, monkeypatch):
    """An alert is Ops' (STK-4665): its spells count by the alert, its incident's `key`, and its request waits while
    an incident of that alert is open, so it never stands beside the incident Ops works (STK-5011)."""
    led, board = SQLiteLedger(), Filing()
    first = alert(led, "api-5xx", NOW, closed=NOW + timedelta(hours=2))
    seen(pol, led, monkeypatch, NOW, first, kind="alerts")
    seen(pol, led, monkeypatch, NOW + timedelta(hours=2), kind="alerts")
    later = NOW + timedelta(hours=5)
    second = alert(led, "api-5xx", later)
    seen(pol, led, monkeypatch, later, second, kind="alerts")
    assert repeats.run(board, pol, led, later, True) == [] and board.filed == []        # its incident is open
    row = led.get(second)
    row.closed, row.state = later + timedelta(hours=1), "closed"
    led.put(row)
    seen(pol, led, monkeypatch, later + timedelta(hours=1), kind="alerts")
    assert repeats.run(board, pol, led, later + timedelta(hours=1), True) == []
    [req] = board.filed
    assert req["title"] == "A finding keeps coming back: alerts (api-5xx), 2 times in 14 days"
    assert req["metadata"]["signature"] == "repeat:alerts:api-5xx"


def red_main(led, repo: str, at, closed=None) -> str:
    """A red main's incident (core.mainline `_incident`), opened at `at`: `of: main` and no alert `key`; its row id."""
    rid = f"incident:{mainline.OF}:{repo}@{at.isoformat()}"
    led.put(Row(id=rid, kind="incident", state="closed" if closed else "open", opened=at, updated=at, closed=closed,
                data={"of": mainline.OF, "source": mainline.OF, "repo": repo, "name": f"main of {repo} is red"}))
    return rid


def test_a_red_main_in_two_repositories_files_no_alerts_request_as_it_counts_under_main(pol, monkeypatch):
    """A red main's incident has no alert `key`: before STK-5603 every red main, whatever its repository or check,
    counted as the one class `alerts` (a red main of one repository's pages and one of another's compiler test, each
    cleared past its normal time, filed STK-5603), though `main` counts it by its repository and check already. Its
    spells never count, each left out with why, and an open one holds no keyless class's request back."""
    led, board = SQLiteLedger(), Filing()
    first = red_main(led, "acme/rules", NOW, closed=NOW + timedelta(hours=1))
    seen(pol, led, monkeypatch, NOW, first, kind="alerts")
    seen(pol, led, monkeypatch, NOW + timedelta(hours=1), kind="alerts")
    later = NOW + timedelta(hours=14)
    second = red_main(led, "acme/app", later, closed=later + timedelta(hours=2))
    seen(pol, led, monkeypatch, later, second, kind="alerts")
    seen(pol, led, monkeypatch, later + timedelta(hours=2), kind="alerts")
    assert repeats.run(board, pol, led, later + timedelta(hours=3), True) == []
    assert board.filed == [] and list(led.rows(kind=repeats.KIND)) == []
    found = repeats.spells(led, None, ops=True)[("alerts", "")]
    assert [s.subject for s in found] == [first, second]
    assert {s.out(pol.repeats) for s in found} == {
        "a red main: counted under `main` by its repository and check"}
    red_main(led, "acme/rules", later + timedelta(hours=4))                     # open, keyless: no alert's incident
    assert not repeats._incident_open("", led)


def test_an_incident_with_no_alert_key_never_counts_as_an_alert(pol, monkeypatch):
    """An incident of no alert names no cause, so its spells would all count as one class whatever fired: left out."""
    led = SQLiteLedger()
    rid = alert(led, "", NOW, closed=NOW + timedelta(hours=2))
    seen(pol, led, monkeypatch, NOW, rid, kind="alerts")
    seen(pol, led, monkeypatch, NOW + timedelta(hours=2), kind="alerts")
    [spell] = repeats.spells(led, None, ops=True)[("alerts", "")]
    assert spell.out(pol.repeats) == "its incident names no alert `key`"


def test_each_kind_gets_its_normal_time_from_the_spells_that_cleared_on_their_own(pol, monkeypatch):
    """The normal time (STK-5011): the 90th percentile of the spells that cleared on their own, once there are 5;
    kept once a pass as the mark NORMAL, and a spell a heal acted in is not one of them."""
    led, board = SQLiteLedger(), Filing()
    off = rules_of(pol, schema.over(pol.repeats, times=0))   # it files nothing: it still keeps them
    at = NOW
    for i, took in enumerate((10, 20, 30, 40)):
        seen(pol, led, monkeypatch, at, f"board:WX-{i}/runs/r")
        seen(pol, led, monkeypatch, at + timedelta(minutes=took))
        at += timedelta(hours=1)
    repeats.run(board, off, led, at, True)
    assert repeats.normals(led)[KIND][""] == {"min": None, "spells": 4, "own": 4}
    for i, took in enumerate((50, 60, 70, 80, 90, 100), 4):
        seen(pol, led, monkeypatch, at, f"board:WX-{i}/runs/r")
        if i == 9:
            heal(led, f"board:WX-{i}/runs/r", at + timedelta(minutes=1))       # a heal acted: not on its own
        seen(pol, led, monkeypatch, at + timedelta(minutes=took))
        at += timedelta(hours=2)
    repeats.run(board, off, led, at, True)
    assert repeats.normals(led)[KIND][""] == {"min": 90.0, "spells": 10, "own": 9}
    assert repeats.normal_of(led, KIND) == 90.0 and repeats.normal_of(led, KIND, "other") is None
    assert board.filed == []
    kept = led.marks(repeats.NORMAL)[repeats.NORMAL]
    repeats.run(board, off, led, at + timedelta(minutes=5), True)
    assert led.marks(repeats.NORMAL)[repeats.NORMAL] == kept                   # written only when it changed


def test_a_time_within_its_kinds_normal_time_does_not_count_and_min_open_min_stays_the_floor(pol, monkeypatch):
    led, board = SQLiteLedger(), Filing()
    conf = pol.repeats
    spell = repeats.Spell("r", "s", NOW, NOW + timedelta(minutes=60), 0, kind=KIND)
    assert spell.out(conf) == "" and spell.out(conf, None) == ""
    assert spell.out(conf, 90.0) == "it cleared on its own after 60 min, within its normal time of 90 min"
    assert spell.out(conf, 12.0) == ""                                   # under the floor: `min_open_min`, 30
    short = dataclasses.replace(spell, cleared=NOW + timedelta(minutes=20))
    assert short.out(conf, 12.0) == "it cleared on its own after 20 min, under the 30 that count"
    assert repeats.floor(conf, 90.4) == 91 and repeats.floor(conf, None) == 30
    led.set_mark(repeats.NORMAL, json.dumps({"kinds": {KIND: {"": {"min": 120, "spells": 9, "own": 9,
                                                                    "longest": 130}}}}))
    for hours, unit in ((0, RUN_A), (3, RUN_B)):                        # each cleared after 90 min: within 120
        seen(pol, led, monkeypatch, NOW + timedelta(hours=hours), unit)
        seen(pol, led, monkeypatch, NOW + timedelta(hours=hours, minutes=90))
    monkeypatch.setattr(repeats, "keep_normal", lambda *a: None)       # the normal time as kept above
    monkeypatch.setattr(repeats, "normal_times", lambda *a: repeats.normals(led))
    assert repeats.run(board, pol, led, NOW + timedelta(hours=5), True) == [] and board.filed == []


DOCTOR = Actor("agent-doctor", "Doctor", "agent")


def by_hand(led, unit: str, act: str, at, kind: str = "cracks") -> None:
    """The doctor's fix by hand of the finding of `kind` on `unit`, recorded as the heal tool records it."""
    row = led.get(health.finding_id(kind, unit))
    heals.hand(row, "upkeep", act, f"Did {act} on {unit}.", DOCTOR, SimpleNamespace(name="Doctor"), led, at)


def fixed_by_hand(pol, led, monkeypatch, n: int, unit: str, how: str = "upkeep", act: str = "clear wait",
                  says: str = "", rule: bool = False) -> None:
    """`cracks` found on `unit` at hour `n`, fixed 5 minutes on (by hand: `how` and `act`, a `wait` saying `says`; a
    heals.yml row's heal with `rule`), and found no more 10 minutes on, inside the 30 that count."""
    seen(pol, led, monkeypatch, NOW + timedelta(hours=n), unit, kind="cracks")
    rid, at = health.finding_id("cracks", unit), NOW + timedelta(hours=n, minutes=5)
    if rule:
        heal(led, unit, at, kind="cracks")
    else:
        more = {heals.REAL: heals.real_wait(says, SimpleNamespace(data={"issue": None}), SimpleNamespace(
            policy=pol, ledger=led, now=at))} if how == "wait" else {}
        heals.hand(led.get(rid), how, act, f"Did {act or how} on {unit}.", DOCTOR, SimpleNamespace(name="Doctor"), led,
                   at, {k: v for k, v in more.items() if v})
    seen(pol, led, monkeypatch, NOW + timedelta(hours=n, minutes=10), kind="cracks")


def test_a_spell_fixed_by_hand_counts_in_its_class_and_files_the_class_request(pol, monkeypatch):
    """STK-5238 items 2 and 5: a fix by hand is no heal working. STK-5216's wait taken out by hand and STK-5143 moved to
    done by hand left no count; each counts now, though each cleared within minutes, and the request is for the cause,
    not a heals.yml row that does the same act."""
    led, board = SQLiteLedger(), Filing()
    fixed_by_hand(pol, led, monkeypatch, 0, "board:WX-16", act="clear wait")
    fixed_by_hand(pol, led, monkeypatch, 2, "board:WX-43", how="wait", act="", says="nothing, it was stuck")
    assert repeats.run(board, pol, led, NOW + timedelta(hours=3), True) == []
    [req] = board.filed
    assert req["title"] == "A finding keeps coming back: cracks, 2 times in 14 days"
    assert req["metadata"] == {"kind": "defect", "signature": "repeat:cracks"}
    assert "Fix what keeps causing it" in req["description"] and "heals.yml row" not in req["description"]
    assert "Did clear wait on board:WX-16." in req["description"] and "Left out" not in req["description"]


@pytest.mark.parametrize("case, sources, spell", [
    ("a heals.yml row cleared it", {}, {"rule": True}),
    ("the hand_fixes row is off", {"hand_fixes": {"times": 0}}, {}),
    ("a real wait, on a day", {}, {"how": "wait", "act": "", "says": "the seat resets on 2026-12-30"}),
], ids=lambda x: x if isinstance(x, str) else "")
def test_a_fix_that_is_a_heal_working_or_a_real_wait_does_not_count(pol, monkeypatch, case, sources, spell):
    led, board = SQLiteLedger(), Filing()
    own = rules_of(pol, schema.over(pol.repeats, sources=sources)) if sources else pol
    for n, unit in ((0, "board:WX-16"), (2, "board:WX-43")):
        fixed_by_hand(own, led, monkeypatch, n, unit, **spell)
    assert repeats.run(board, own, led, NOW + timedelta(hours=3), True) == [] and board.filed == []
    why = {s.out(own.repeats, None, own.repeat_sources["hand_fixes"].times >= 1)
           for s in repeats.spells(led, NOW - timedelta(minutes=1))[("cracks", "")]}
    assert why == {{"a heals.yml row cleared it": "a heal cleared it",
                    "the hand_fixes row is off": "a fix by hand cleared it",
                    "a real wait, on a day": "its fix by hand was a real wait, on a day"}[case]}


# --- a heal that does not hold (STK-5764) -------------------------------------------------------------------------------
def cleared_by(pol, led, monkeypatch, at, unit: str, row: str = "rerun", back_min: int | None = None) -> None:
    """`unit` found at `at`, the heals.yml row `row` heals it 5 minutes on (its name on the act, as core.reactions
    records it), and found no more 10 minutes on; with `back_min`, found again that many minutes after `at` and gone
    10 minutes later on its own, inside the 30 that count."""
    seen(pol, led, monkeypatch, at, unit)
    rid = health.finding_id(KIND, unit)
    heals.healed(Reaction(key=f"heals.{row}", on="", heal="rerun", verify_min=30), SimpleNamespace(row=led.get(rid)),
                 f"{rid}#heal@{at}", "The failed run was started again.", {reactions.REACTION: row},
                 at + timedelta(minutes=5), led)
    seen(pol, led, monkeypatch, at + timedelta(minutes=10))
    if back_min is not None:
        seen(pol, led, monkeypatch, at + timedelta(minutes=back_min), unit)
        seen(pol, led, monkeypatch, at + timedelta(minutes=back_min + 10))


def test_a_heal_that_holds_counts_nothing(pol, monkeypatch):
    """STK-4738 to STK-4744 filed heals doing their job as repeats: a heal whose finding is not back on its subject within
    `hold_h` hours is a heal working, however often its row heals."""
    led, board = SQLiteLedger(), Filing()
    cleared_by(pol, led, monkeypatch, NOW, RUN_A, back_min=25 * 60)                 # back after 25 h: it held
    cleared_by(pol, led, monkeypatch, NOW + timedelta(hours=2), RUN_B)
    end = NOW + timedelta(days=3)
    assert repeats.run(board, pol, led, end, True) == [] and board.filed == []
    found = repeats.spells(led, NOW - timedelta(minutes=1))
    assert set(found) == {(KIND, "")} and {s.out(pol.repeats) for s in found[(KIND, "")]} == {
        "a heal cleared it", "it cleared on its own after 10 min, under the 30 that count"}


def test_a_heal_whose_finding_comes_back_counts_against_its_row_each_time_and_files_the_row_s_class(pol, monkeypatch,
                                                                                                 tmp_path):
    """STK-5764: in the 7 days to 2026-12-14 `idle_with_work`'s heal ran 23 times and its finding came back after 20,
    each counted as a heal working. Each heal that did not hold is a time of its row's class, `heals.yml: <row>`, one
    subject's included, and the row's one request is filed; the finding's own class takes none of them.

    STK-5800: most of `idle_with_work`'s 21 times were spells of a minute or two while a place changed hands,
    which each pass's own dispatch ended; the row's act ran in each and its clear read as a heal. The default
    pack's row waits its `after_min` (10 minutes, core.reactions `_wait_min`) before it acts, so a spell that ends
    sooner gets no heal and its coming back is no time of `heals.yml: idle_with_work`; one that outlasts it is
    woken on, and its coming back counts. A made subject and made times, run through the pack's own row."""
    led, board = SQLiteLedger(), Filing()
    cleared_by(pol, led, monkeypatch, NOW, RUN_A, back_min=60)
    rid = health.finding_id(KIND, RUN_A)
    heals.healed(Reaction(key="heals.rerun", on="", heal="rerun", verify_min=30), SimpleNamespace(row=led.get(rid)),
                 f"{rid}#heal2", "The failed run was started again.", {reactions.REACTION: "rerun"},
                 NOW + timedelta(minutes=62), led)                                  # healed again, back again
    seen(pol, led, monkeypatch, NOW + timedelta(minutes=120), RUN_A)
    seen(pol, led, monkeypatch, NOW + timedelta(minutes=130))
    end = NOW + timedelta(hours=3)
    assert repeats.run(board, pol, led, end, True) == []
    [req] = board.filed
    assert req["title"] == "A finding keeps coming back: failed_runs (heals.yml: rerun), 2 times in 14 days"
    assert req["metadata"] == {"kind": "defect", "signature": "repeat:heals.yml: rerun"}
    assert "the heals.yml row `rerun` cleared it, and it was found again within 24 hours." in req["description"]
    assert "Fix the row so its heal holds." in req["description"] and "—" not in req["description"]
    row = led.get(f"{repeats.KIND}:heals.yml: rerun/1")
    assert (row.state, row.data["class"], row.data["issue"]) == (repeats.OPEN, "heals.yml: rerun", "WX-101")
    assert [r.id for r in led.rows(kind=repeats.KIND)] == [row.id]
    later = end + timedelta(days=1, hours=1)
    cleared_by(pol, led, monkeypatch, later - timedelta(hours=1), RUN_B, back_min=30)
    assert repeats.run(board, pol, led, later, True) == [] and len(board.filed) == 1
    [(ref, text)] = board.comments                                                  # a later time: on its request
    assert ref == "WX-101" and RUN_B in text

    from test_afterlift import CONDUCTOR
    from test_escalate import WITH_DOCTOR, Doctoring
    from test_escalate import team as doctor_team
    from test_heals import CONTROL, issue
    from test_heals import ledger as heal_ledger
    from test_intake import mins
    pol, led, board = doctor_team(tmp_path, None), heal_ledger(), Doctoring()      # STK-5800, on the default pack
    issue(led, CONTROL)
    (row,) = [r for r in pol.heals if "idle_with_work" in r.kinds and not policy.catches(r)]
    assert (row.name, row.heal, row.wake, row.after_min) == ("idle_with_work", "wake", "Conductor", 10)
    unit = "agent:multica-agent:5e1f-made-up"
    rid = health.finding_id("idle_with_work", unit)

    def spell(start: int, minutes: float) -> None:
        """The agent found idle with work at minute `start`, the heal rows run each minute, found no more after
        `minutes`."""
        idle = health.Finding("idle_with_work", 1, [unit], data={health.FACTS: {unit: {
            "role": "Builder", "why": "WX-61 can be given now", "slots": []}}})
        monkeypatch.setattr(health, "check", lambda *a, **k: [idle])
        health.keep(pol, led, mins(start))
        for n in range(start, start + int(minutes)):
            reactions.run(board, pol, led, WITH_DOCTOR, mins(n), "wake", control_issue=CONTROL)
        monkeypatch.setattr(health, "check", lambda *a, **k: [])
        health.keep(pol, led, mins(start + minutes))

    spell(0, row.after_min - 1)                             # 9 minutes: no heal ran
    assert board.woken == []
    spell(60, row.after_min + 1)                            # 11 minutes: the Conductor woken at minute 70
    assert [(ref, who) for ref, who, _ in board.woken] == [(CONTROL, CONDUCTOR.id)]
    assert board.woken[0][2] == (f"{unit} is idle with work waiting, as the watch has found since 10:00 UTC on 16 "
                                 "November. Give it the work, or record what the work waits on.")
    spell(120, 5)                                           # back within 24 hours of each
    end = mins(24 * 60 + 200)
    every = repeats.spells(led, mins(-1))
    short, long_, back = every[("idle_with_work", "")]
    assert (short.minutes(end), long_.minutes(end), short.heals, len(long_.heals)) == (9, 11, (), 1)
    held = repeats._held(every, pol.repeats, end)
    assert list(held) == [(rid, long_.seen)] and held[rid, long_.seen].cls == "heals.yml: idle_with_work"
    assert held[rid, long_.seen].out(pol.repeats) == ""      # it counts: the row held 0 of 1
    assert short.out(pol.repeats) == "it cleared on its own after 9 min, under the 30 that count"


@pytest.mark.parametrize("held, files", [(18, False), (17, True), (0, None)])
def test_a_row_files_only_while_its_heals_held_under_its_target_over_7_days(pol, monkeypatch, held, files):
    """The default pack's `heals_held` target, 90%, read over the last 7 days: 18 heals that held beside 2 that came
    back is 90%, its row holds, and its times are left out saying so; 17 is under it and files. Without the target
    (`held` 0 here, `files` None) a heal counts as working, as before STK-5764."""
    own = pol if files is not None else rules_of(pol, schema.over(pol.repeats, targets={}))
    led, board = SQLiteLedger(), Filing()
    for n in range(held):
        cleared_by(own, led, monkeypatch, NOW + timedelta(hours=n), f"board:WX-{10 + n}/runs/r")
    for n, unit in ((20, RUN_A), (21, RUN_B)):
        cleared_by(own, led, monkeypatch, NOW + timedelta(hours=n), unit, back_min=60)
    end = NOW + timedelta(hours=50)                                                 # past every heal's 24 hours
    assert repeats.run(board, own, led, end, True) == []
    assert [f["metadata"]["signature"] for f in board.filed] == (["repeat:heals.yml: rerun"] if files else [])
    if files is False:
        back = [s for s in repeats._held(repeats.spells(led, NOW - timedelta(minutes=1)), own.repeats, end).values()]
        assert {s.out(own.repeats) for s in back} == {
            "its heals.yml row `rerun` held 90% of its heals over the last 7 days, within its target"}
    later = end + timedelta(days=8)                                                 # its heals out of the 7 days
    assert repeats.run(board, own, led, later, True) == [] and len(board.filed) == (1 if files else 0)



def test_a_spell_counts_once_it_ends_and_never_when_a_role_sorted_it_as_a_persons_piece(pol, monkeypatch):
    """STK-5906: STK-5904 was filed on STK-5901's `refused` spell (`lander.refused`, a wait on a person) once it had
    been open 30 minutes, at 13:46:23; the doctor sorted it as a person's piece at 13:46:27. Replayed on that day's
    spells (seen 13:16, one other time of the class that ended): a spell still open never counts, sorted or not, one
    sorted `person` does not count once it ends either, and one that ends past its floor with no sort still counts."""
    led, board = SQLiteLedger(), Filing()
    for at, units in ((NOW, ("board:WX-45",)), (NOW + timedelta(hours=1), ()),          # 09:00 to 10:00
                      (NOW + timedelta(hours=4, minutes=16), ("board:WX-53",))):
        seen(pol, led, monkeypatch, at, *units, kind="refused", causes={u: "lander.refused" for u in units} or None)
    counted, rid = NOW + timedelta(hours=4, minutes=46, seconds=23), health.finding_id("refused", "board:WX-53")
    for at, sort in ((counted, ""), (counted + timedelta(seconds=4), "person")):    # open 30 min, then sorted
        if sort:
            led.record(repeats.Transition(rid, at, "open", DOCTOR.id, DOCTOR.type, event="sorted", rule=heals.SORTED,
                                          reason="Sorted.", data={"sort": sort}))
        assert repeats.run(board, pol, led, at, True) == [] and board.filed == []
        [young] = [s for s in repeats.spells(led, NOW - timedelta(days=1))[("refused", "lander.refused")]
                   if s.subject == "board:WX-53"]
        assert (young.acted, young.out(pol.repeats)) == (sort, "it is still open")
    seen(pol, led, monkeypatch, NOW + timedelta(hours=6), kind="refused")          # it ended, past its floor
    assert repeats.run(board, pol, led, NOW + timedelta(hours=6), True) == [] and board.filed == []
    found = repeats.spells(led, NOW - timedelta(days=1))[("refused", "lander.refused")]
    assert [(s.subject, s.out(pol.repeats)) for s in found] == [
        ("board:WX-45", ""), ("board:WX-53", "a role sorted it as a person's piece")]
    assert [dataclasses.replace(s, acted="").out(pol.repeats) for s in found] == ["", ""]   # unsorted: it counts


# --- one key per class (STK-5238 item 1) ------------------------------------------------------------------------------
def request(led, key: str, state: str) -> Row:
    row = Row(id=f"board:{key}", kind="request", state=state, opened=NOW, updated=NOW)
    led.put(row)
    return row


def test_machine_held_counts_by_what_holds_it_so_three_causes_file_three_requests(pol, monkeypatch):
    """STK-4936 (work in review whose change had merged, nothing holding its close), STK-5124 (in review with no change)
    and STK-5143 (a close a landing hold kept) were filed as one kind, two rounds and a hand fix. Each is its own cause:
    the `landing.holds` row that held its close or said nothing did, or the state no rule moved it out of."""
    led, board = SQLiteLedger(), Filing()
    causes = {"landed": health.held_by("request", "built", [], landed=True),
              "built": health.held_by("request", "built", []),
              "held": health.held_by("request", "built", [("exit_check", "a phase's exit rows say it waits")], True)}
    assert causes == {"landed": ".mandately/lifecycle.yml: landing.holds.none",
                      "built": ".mandately/lifecycle.yml: request.states.built",
                      "held": ".mandately/lifecycle.yml: landing.holds.exit_check"}
    spells = [(f"board:WX-{n}{i}", 120 * i + 10 * n, 120 * i + 10 * n + 60, causes[c], False)
              for i in range(2) for n, c in enumerate(causes)]
    last = play(pol, led, monkeypatch, "machine_held", spells)
    assert repeats.run(board, pol, led, last, True) == []
    assert sorted(f["metadata"]["signature"] for f in board.filed) == sorted(f"repeat:{c}" for c in causes.values())
    assert all(f["title"].startswith("A finding keeps coming back: machine_held (.mandately/lifecycle.yml: ")
               for f in board.filed)


def test_a_spell_kept_before_its_detector_gave_a_cause_reads_it_from_the_ledger(pol, monkeypatch):
    """The stack's `machine_held` and `main` spells before STK-5238 carry no cause: each reads it from the ledger, the
    state its work was in when it was found, and the main run's repository and check, so history keys as now."""
    led = SQLiteLedger()
    request(led, "WX-50", "done")
    led.record(repeats.Transition("board:WX-50", NOW, "built", AGENT.id, AGENT.type, event="b"))
    led.record(repeats.Transition("board:WX-50", NOW + timedelta(hours=9), "done", AGENT.id, AGENT.type, event="d"))
    request(led, "WX-47", "done")
    led.record(repeats.Transition("board:WX-47", NOW, "built", AGENT.id, AGENT.type, event="b"))
    led.put(Row(id="git:wexby/engine#9", kind="land", state="merged", opened=NOW, updated=NOW, outcome="merged",
                closed=NOW + timedelta(minutes=30), data={"issue": "WX-47"}))
    led.put(Row(id="main:wexby/engine/check@cbc7d512", kind="main", state="green", opened=NOW, updated=NOW,
                data={"repo": "wexby/engine", "check": "check"}))
    seen(pol, led, monkeypatch, NOW + timedelta(hours=1), "board:WX-50", "board:WX-47", kind="machine_held")
    seen(pol, led, monkeypatch, NOW + timedelta(hours=2), "main:wexby/engine/check@cbc7d512", kind="main")
    assert {s.subject: s.cls for found in repeats.spells(led, NOW).values() for s in found} == {
        "board:WX-50": ".mandately/lifecycle.yml: request.states.built",          # no change: STK-5124's
        "board:WX-47": ".mandately/lifecycle.yml: landing.holds.none",           # its change merged: STK-4936's
        "main:wexby/engine/check@cbc7d512": "wexby/engine: check"}


def test_main_red_on_one_check_is_one_class_and_each_run_an_instance(pol, monkeypatch):
    """STK-4968 and then STK-5232 were filed for flaky tests on the same check, a round each. `main` counts by the
    repository and check, so it is one class, and each flaky run is a time it came back."""
    led, board = SQLiteLedger(), Filing()
    for n, sha in enumerate(("cbc7d512", "3ac43742", "7d46171b")):
        led.put(Row(id=f"main:wexby/engine/check@{sha}", kind="main", state="green", opened=NOW, updated=NOW,
                    closed=NOW + timedelta(hours=n), outcome="flaky", data={"repo": "wexby/engine", "check": "check"}))
    got = health._main(led, NOW - timedelta(hours=1), NOW + timedelta(hours=3))
    assert set(got.data[health.CAUSE].values()) == {"wexby/engine: check"}
    assert repeats.class_of("main", "wexby/engine: check") == "wexby/engine: check"
    last = play(pol, led, monkeypatch, "main", [(f"main:wexby/engine/check@{sha}", 100 * n, 100 * n + 40,
                                                 "wexby/engine: check", False)
                                                for n, sha in enumerate(("cbc7d512", "3ac43742", "7d46171b"))])
    repeats.run(board, pol, led, last, True)
    [req] = board.filed
    assert req["title"] == "A finding keeps coming back: main (wexby/engine: check), 3 times in 14 days"
    assert req["metadata"]["signature"] == "repeat:wexby/engine: check"


def test_a_finding_an_escape_and_a_doctors_sort_of_one_part_count_as_one_class(pol, monkeypatch):
    """One key: an escape line, a finding whose detector names the part and a finding the doctor sorted naming it
    count into one class, and file one request (STK-5208's escape and STK-5124's `machine_held` on built work)."""
    led, board = SQLiteLedger(), Filing()
    own = counting(pol, escapes={"days": 14})
    part = ".mandately/lifecycle.yml: request.states.built"
    repeats.heard(said("WX-8", f"Escape class: one-off -> {part.replace(': ', ': `')}`", 0), own, led)
    play(own, led, monkeypatch, "machine_held", [("board:WX-50", 120, 200, part, False)])
    seen(own, led, monkeypatch, NOW + timedelta(hours=5), "board:WX-60", kind="cracks")
    rid = health.finding_id("cracks", "board:WX-60")
    led.record(repeats.Transition(rid, NOW + timedelta(hours=6), "open", DOCTOR.id, DOCTOR.type, event="sorted",
                                  rule=heals.SORTED, reason="Sorted.", data={"sort": "defect", heals.CLASS: part}))
    seen(own, led, monkeypatch, NOW + timedelta(hours=6, minutes=30), kind="cracks")    # it ended: it counts
    assert {s.cls for found in repeats.spells(led, NOW - timedelta(days=1)).values() for s in found} == {part}
    assert repeats.run(board, own, led, NOW + timedelta(hours=7), True) == []
    [req] = board.filed
    assert req["title"] == f"A finding keeps coming back: machine_held ({part}), 3 times in 14 days"
    assert req["metadata"]["signature"] == f"repeat:{part}"
    for unit in ("board:WX-8", "board:WX-50", "board:WX-60"):
        assert unit in req["description"], unit


def old_row(led, kind: str, issue: str, closed: datetime | None = None, cause: str = "",
            told: datetime = NOW - timedelta(days=2)) -> Row:
    """A repeat's row from before STK-5238 (no `class`) for `kind` and `cause`, its request `issue` last told at `told`,
    closed at `closed` (None: open)."""
    row = Row(id=f"{repeats.KIND}:{kind}{':' + cause if cause else ''}/1", kind=repeats.KIND,
              state=repeats.CLOSED if closed else repeats.OPEN, opened=told, updated=closed or told, closed=closed,
              outcome=repeats.CLOSED if closed else None, refs=[f"board:{issue}"],
              data={"kind": kind, "round": 1, "issue": issue, "told": told.isoformat(), "told_at": told.isoformat(),
                    "after": closed.isoformat() if closed else None, **({"cause": cause} if cause else {})})
    led.put(row)
    return row


MAIN_RUNS = [(f"main:wexby/engine/check@{sha}", 100 * n, 100 * n + 40, "wexby/engine: check", False)
             for n, sha in enumerate(("cbc7d512", "3ac43742", "7d46171b"))]


def test_an_open_request_from_before_its_kind_gave_a_cause_takes_each_class_of_that_kind(pol, monkeypatch):
    """STK-5232's `main` request was filed before `main` gave a cause. It stands for each class `main` counts in now
    until it closes: the times on `wexby/engine: check` go onto it as one comment, and no second request is filed."""
    led, board = SQLiteLedger(), Filing()
    old = old_row(led, "main", "WX-90")
    assert repeats.run(board, pol, led, play(pol, led, monkeypatch, "main", MAIN_RUNS), True) == []
    assert board.filed == []
    [(ref, text)] = board.comments
    assert ref == "WX-90" and text.count("- main:wexby/engine/check@") == 3
    assert [r.id for r in led.rows(kind=repeats.KIND)] == [old.id] and led.get(old.id).state == repeats.OPEN


def test_an_open_fix_by_hand_request_from_before_takes_the_class_of_its_kind(pol, monkeypatch):
    """A fix by hand counts in its finding's class now (STK-5238 item 2). An open request filed before for fixes by
    hand of one kind (STK-5206's, `own_item_waits by wait`) stands for that kind's classes: no second request."""
    led, board = SQLiteLedger(), Filing()
    old_row(led, repeats.HAND, "WX-92", cause="cracks by upkeep")
    fixed_by_hand(pol, led, monkeypatch, 0, "board:WX-16")
    fixed_by_hand(pol, led, monkeypatch, 2, "board:WX-43")
    assert repeats.run(board, pol, led, NOW + timedelta(hours=3), True) == [] and board.filed == []
    assert [ref for ref, _ in board.comments] == ["WX-92"]


def test_a_closed_request_from_before_its_kind_gave_a_cause_bounds_what_its_classes_count(pol, monkeypatch):
    """STK-4936 closed `machine_held` on 2026-12-05, the work that had landed among it. Its close bounds what each class
    of `machine_held` counts from: the times before it were its, so nothing is filed for them (STK-4709 and STK-4746),
    and a class that comes back twice after it files its own request on those two alone."""
    led, board = SQLiteLedger(), Filing()
    part, shut = ".mandately/lifecycle.yml: landing.holds.none", NOW + timedelta(hours=5)
    old_row(led, "machine_held", "WX-90", closed=shut)
    play(pol, led, monkeypatch, "machine_held", [("board:WX-47", 0, 60, part, False),
                                                 ("board:WX-48", 120, 180, part, False)])
    assert repeats.run(board, pol, led, NOW + timedelta(hours=6), True) == [] and board.filed == []
    last = play(pol, led, monkeypatch, "machine_held", [("board:WX-51", 420, 480, part, False),
                                                        ("board:WX-52", 540, 600, part, False)])
    assert repeats.run(board, pol, led, last, True) == []
    [req] = board.filed
    assert req["metadata"]["signature"] == f"repeat:{part}" and req["title"].endswith(", 2 times in 14 days")
    assert "board:WX-51" in req["description"] and "board:WX-47" not in req["description"]
    assert led.get(f"{repeats.KIND}:{part}/1").data["after"] == shut.isoformat()


def test_built_work_joins_its_escape_request_beside_an_open_machine_held_request_from_before(pol, monkeypatch):
    """STK-5208's escape row stands for `.mandately/lifecycle.yml: request.states.built`, so `machine_held` on built
    work goes onto it; an open `machine_held` request from before STK-5238 takes only the classes with no open row of
    their own, here `landing.holds.none`. Nothing new is filed."""
    led, board = SQLiteLedger(), Filing()
    built, landed = ".mandately/lifecycle.yml: request.states.built", ".mandately/lifecycle.yml: landing.holds.none"
    old_row(led, "escape", "WX-91", cause=built)
    old_row(led, "machine_held", "WX-90")
    last = play(pol, led, monkeypatch, "machine_held", [
        ("board:WX-50", 0, 60, built, False), ("board:WX-51", 120, 180, built, False),
        ("board:WX-47", 30, 90, landed, False), ("board:WX-48", 150, 210, landed, False)])
    assert repeats.run(board, pol, led, last, True) == [] and board.filed == []
    said = dict(board.comments)
    assert sorted(said) == ["WX-90", "WX-91"]
    assert "board:WX-50" in said["WX-91"] and "board:WX-47" not in said["WX-91"]
    assert "board:WX-47" in said["WX-90"] and "board:WX-50" not in said["WX-90"]


def test_a_closed_request_widens_no_read(pol, monkeypatch):
    """Each pass reads the last `days` days, and an open request's times since it last told them: a closed request's
    close filters what counts, and never reads further back, where each old spell with no cause would be read again."""
    led, reads = SQLiteLedger(), []
    old_row(led, "machine_held", "WX-90", closed=NOW - timedelta(days=30), told=NOW - timedelta(days=31))
    old_row(led, "main", "WX-93", told=NOW - timedelta(days=20))
    spells = repeats.spells
    monkeypatch.setattr(repeats, "spells", lambda led_, since, **k: reads.append(since) or spells(led_, since, **k))
    repeats.run(Filing(), pol, led, NOW, True)
    assert reads[0] == NOW - timedelta(days=20)
    shut = led.get("repeat:main/1")
    shut.data["after"] = NOW.isoformat()
    led.put(dataclasses.replace(shut, state=repeats.CLOSED, closed=NOW, outcome=repeats.CLOSED))
    repeats.run(Filing(), pol, led, NOW, True)
    assert reads[-1] == NOW - timedelta(days=14)


def test_each_request_names_the_project_playbook_class_outcome_and_consent_the_rules_give(pol, monkeypatch):
    """Intake neither holds nor refuses what the loop files (STK-4737 to STK-4745, STK-4757 and STK-4764 were filed
    without them): lifecycle.yml `repeats` gives each request its playbook, class, outcome and consent lines."""
    led, board = SQLiteLedger(), Filing()
    own = rules_of(pol, schema.over(pol.repeats, project="Upkeep", playbook="change", serves="3", consent=[
        "scope: wexby:.mandately/heals.yml", "keys: none"], **{"class": "D"}))
    seen(pol, led, monkeypatch, NOW, RUN_A)
    seen(pol, led, monkeypatch, NOW + timedelta(hours=1), RUN_B)
    seen(pol, led, monkeypatch, NOW + timedelta(hours=1, minutes=31))
    repeats.run(board, own, led, NOW + timedelta(hours=1, minutes=31), True)
    [req] = board.filed
    assert req["project"] == "Upkeep" and req["metadata"] == {
        "kind": "defect", "signature": "repeat:failed_runs", "playbook": "change", "serves": "3", "impact": "D"}
    assert req["description"].endswith("Filed by Mandately from lifecycle.yml `repeats`.\n\n## Consent\nscope: "
                                       "wexby:.mandately/heals.yml\nkeys: none")


# --- escapes and learnings join (STK-5011 step 5) ---------------------------------------------------------------------
LINE = "Escape class: repeated (WX-8, WX-9) -> .mandately/lifecycle.yml: `reactions.red`, which woke nobody."


def said(ref: str, text: str, n: float, who: Actor = AGENT, eid: str = "", **data) -> Event:
    """A comment on `ref` at minute `n` of the day, as the board gives it."""
    return Event("board", "issue.comment", NOW + timedelta(minutes=n), ref, who, {"text": text, **data},
                 id=eid or f"multica:c-{ref}-{n}")


def counting(pol, **sources):
    return rules_of(pol, schema.over(pol.repeats, sources=sources))


def test_an_escape_class_said_on_two_issues_in_14_days_files_one_request_for_its_rule_row(pol):
    """A comment line of the writer's own that opens `Escape class:` is a spell of kind `escape`, its cause the part it
    names: two real instances file the request, so nobody hunts for the second (WORKING_AGREEMENTS 3a, as the loop
    counts it). A line that names no part, one quoted from another comment and one in a fenced block count nothing."""
    led, board = SQLiteLedger(), Filing()
    own = counting(pol, escapes={"days": 14})
    assert repeats.heard(said("WX-1", LINE, 0), pol, led) is None          # no `escapes` row: nothing is kept
    assert list(led.rows(kind="finding")) == []
    rid = repeats.heard(said("WX-1", f"Done.\n\n**{LINE}**", 0), own, led)
    assert rid == health.finding_id("escape", "board:WX-1") and led.get(rid).closed is not None
    assert repeats.heard(said("WX-1", f"Done.\n\n**{LINE}**", 0), own, led) is None        # read again: once
    repeats.heard(said("WX-1", LINE.replace("repeated (WX-8, WX-9)", "one-off"), 30), own, led)   # the same issue
    for n, text in enumerate([
            "Escape class: design -> mandately (a new behaviour)",                  # the repository, no part
            "Escape class: one-off. The required check `parent-tests` is red on main.",     # no `->`: no part
            f"Fine. {LINE}",                                                        # mid-line
            f"As WX-1 said:\n\n> {LINE}\n\nThe same here.",                          # a quote: WX-1's line
            f"Write it so:\n```\n{LINE}\n```"]):                                   # a fenced example
        assert repeats.heard(said(f"WX-{n + 10}", text, 40 + n), own, led) is None
    assert repeats.heard(said("WX-4", LINE, 50, who=health.BOT), own, led) is None           # Mandately's own
    assert repeats.run(board, own, led, NOW + timedelta(hours=1), True) == [] and board.filed == []
    repeats.heard(said("WX-5", LINE.replace("repeated (WX-8, WX-9)", "one-off"), 70), own, led)   # its class: one part
    repeats.run(board, own, led, NOW + timedelta(hours=2), True)
    [req] = board.filed
    assert req["title"] == ("An escape keeps coming back: .mandately/lifecycle.yml: reactions.red, 2 times in 14 "
                            "days")
    assert req["metadata"]["signature"] == "repeat:.mandately/lifecycle.yml: reactions.red"   # its class
    assert req["description"].startswith("Escape lines named `.mandately/lifecycle.yml: reactions.red` 2 times in "
                                         "the last 14 days.")
    assert f"- board:WX-5: at 10:10 UTC on 18 November 2026. Row `{health.finding_id('escape', 'board:WX-5')}`. " \
           "Escape class: one-off -> .mandately/lifecycle.yml" in req["description"]
    assert set(repeats.spells(led, None, heard="escape")) == {("escape", ".mandately/lifecycle.yml: reactions.red")}
    assert repeats.spells(led, NOW - timedelta(days=1)).get(("escape", ".mandately/lifecycle.yml: reactions.red")) \
        is None                                                                 # no finding of the watch's


def test_a_request_carries_the_class_and_done_when_its_plan_fills_and_a_pass_waits_for_both(pol):
    """STK-5744: of 31 repeat requests closed in the week to 14 December 2026, 17 opened again, each fixed for the
    times it listed. Each request gets `## The class` and `## Done when` (lifecycle.yml `repeats.sections`) from the
    agent that sorts it, so it is filed without them, and a pass of its work is refused while either is missing or holds
    only the words that ask for it, or while each item of the done-when names only issues the request lists."""
    led, board = SQLiteLedger(), Filing()
    own = counting(pol, escapes={"days": 14})
    repeats.heard(said("WX-1", LINE, 0), own, led)
    repeats.heard(said("WX-5", LINE.replace("repeated (WX-8, WX-9)", "one-off"), 70), own, led)
    repeats.run(board, own, led, NOW + timedelta(hours=2), True)
    [req] = board.filed
    before = req["description"]
    assert before.endswith("Filed by Mandately from lifecycle.yml `repeats`.")
    filed = f"{before}\n\n## The class\n{CLASS}\n\n## Done when\n{DONE}"

    def review(text: str, *comments: str) -> str:
        return repeats.unplanned("WX-120", "WX-101", [
            Event("board", "issue.created", NOW, "WX-101", health.BOT, {"description": text}, id="multica:g1"),
            *(said("WX-101", c, 200 + n) for n, c in enumerate(comments))], own, led)

    assert review(filed) == (
        "Refused, nothing posted: WX-120 is work for the repeat request WX-101, and its request's `## The class` and "
        "`## Done when` hold only the words that ask for it. Its plan writes under `## The class` what the times "
        "share beyond themselves, and under `## Done when` a check that fails on a new time of the class, not only on "
        "the times listed. Then call review again.")
    the_class = "A rule row that wakes nobody is read by no test of its own."
    planned = filed.replace(CLASS, the_class)
    assert "`## Done when` holds only the words" in review(planned)
    listed = planned.replace(DONE, "- WX-1's red change wakes its builder.\n- So does WX-5's,\n  and WX-8's.")
    assert "each line of its request's `## Done when` names only issues it lists (WX-1, WX-5, WX-8, WX-9)" in \
        review(listed)
    assert review(listed.replace("WX-1's red", "A made-up WX-77's red")) == ""         # a new time of the class
    assert review(planned.replace(DONE, "- A test runs every rule row that wakes: each wakes someone.")) == ""
    assert review(planned.replace(DONE, f"{DONE}\n\nEvery row of `reactions` names whom it wakes.")) == ""
    later = planned.replace(DONE, "- WX-77's red change wakes its builder.")
    assert review(later) == "" and "names only issues it lists" in review(
        later, f"The escape came back on WX-77.\n\n{repeats.ADDED}")                    # a time added later
    assert review(later, "The plan: WX-77 is a new time.") == ""                       # anyone else's comment
    assert repeats.unplanned("WX-120", "WX-101", [], rules_of(pol, {"times": 2, "days": 14}), led) == ""
    assert review(before) == (
        "Refused, nothing posted: WX-120 is work for the repeat request WX-101, and its request lacks `## The class` "
        "and `## Done when`, which its plan adds under those headings. Its plan writes under `## The class` what the "
        "times share beyond themselves, and under `## Done when` a check that fails on a new time of the class, not "
        "only on the times listed. Then call review again.")
    assert repeats.unplanned("WX-120", "WX-101", [], own, led) == review(before)   # its `issue.created` cut off
    half = f"{before}\n\n## The class\n{CLASS}"
    assert "its request lacks `## Done when`, which its plan adds under that heading, and its `## The class` holds " \
        "only the words that ask for it." in review(half)
    assert "its request lacks `## Done when`, which its plan adds under that heading. Its plan" in \
        review(half.replace(CLASS, the_class))


def test_a_learnings_drain_files_with_no_sections_and_a_pass_of_its_work_stands(pol):
    """STK-5744: a drain (`files: drain`, as `learnings`) asks for a write-back, not a fix of a class, so its request
    carries neither section and the review never waits on them (core.repeats `unplanned`)."""
    led, board = SQLiteLedger(), Filing()
    own = dataclasses.replace(counting(pol, learnings={"open": 2, "issue": "WX-79", "files": "drain"}),
                              learnings_key="learnings")
    for i in range(2):
        repeats.heard(said("WX-79", f"Learning (api): fact {i}.", i, eid=f"multica:l{i}"), own, led)
    repeats.run(board, own, led, NOW + timedelta(minutes=10), True)
    [req] = board.filed
    assert req["title"] == "Write back the learnings on WX-79: 2 open"
    assert "## The class" not in req["description"] and "## Done when" not in req["description"]
    created = Event("board", "issue.created", NOW, "WX-101", health.BOT, {"description": req["description"]},
                    id="multica:g1")
    assert repeats.unplanned("WX-120", "WX-101", [created], own, led) == ""
    assert repeats.unplanned("WX-120", "WX-101", [], own, led) == ""


@pytest.mark.parametrize("says,part", [
    # The forms the stack's ledger held on 6 December 2026 (each issue's own line, names left out): one names a part.
    ("repeated (STK-4268, STK-4269) -> .mandately/lifecycle.yml: `request.states.merged.limits`, a row `{when: [held "
     "is exit_check, ...], then: wake Conductor}`, recorded on STK-3765.",
     ".mandately/lifecycle.yml: request.states.merged.limits"),                               # STK-4487
    ("design -> mandately (STK-4292, STK-4370, STK-4308, STK-3256), recorded on STK-3765.", ""),     # STK-4390
    ("design -> mandately. Every gap in the ship flow lands as shipper code: `shipper.py` grew.", ""),   # STK-4959
    ("repeated (STK-3191, STK-493, STK-3667, STK-4268) -> design -> mandately. The phases' exit rows are its own.",
     ""),                                                                                      # STK-4536
    ("repeated (STK-4539, STK-4540) -> a check: a principle kept only as text was missed.", ""),    # STK-4769
    ("design gap -> a cutover gap (runbook B87): the ship rules carry none of the old checks.", ""),   # STK-3458
    ("repeated. Two real instances on STK-3548's branch `agent/lander/stk-3548`, in the held "
     "`.mandately/lifecycle.yml`.", ""),                                                       # STK-3565
    ("one-off. I searched the board for the last 30 days (`pkill`, `job.pid`) and found no earlier instance.", ""),
    ("one-off, found by STK-3668's pull request: the required check `parent-tests` is red on main.", ""),  # STK-4081
    ("repeated (STK-3432 and STK-3442, both 2026-11-16 07:59:17Z).", ""),                      # STK-3745
    ("one-off (STK-3700). kind: defect.", ""),                                                 # STK-3859
    # The forms WORKING_AGREEMENTS 3a gives: a rule file and its key, or a file of the engine's.
    ("repeated (WX-1, WX-2) -> .mandately/heals.yml: `other_kinds`", ".mandately/heals.yml: other_kinds"),
    ("repeated (WX-1, WX-2) -> wexby:.mandately/sensitive.yml `go_paths`", ".mandately/sensitive.yml: go_paths"),
    ("design -> mandately:src/mandately/core/shipper.py:4217", "src/mandately/core/shipper.py"),
    ("design -> `src/mandately/core/shipper.py`.", "src/mandately/core/shipper.py"),
    # A key in a code span may be a phrase, kept as written and trimmed (STK-5579); prose after the file is no key.
    ("one-off -> .mandately/agents/conductor.md: `Nothing waits on a date`",
     ".mandately/agents/conductor.md: Nothing waits on a date"),                              # STK-5453
    ("one-off -> .mandately/agents/conductor.md: the plan for STK-5532 filed this item without `shots`, but its scope "
     "reaches STK-5535's `/builds` check.", ".mandately/agents/conductor.md"),                # STK-5538
    ("repeated (WX-1, WX-2) -> .mandately/agents/lander.md ` End every run ` today",
     ".mandately/agents/lander.md: End every run"),
    ("repeated (WX-1, WX-2) -> .mandately/lifecycle.yml: reactions.red, which woke nobody.",
     ".mandately/lifecycle.yml: reactions.red"),
    ("repeated (WX-1, WX-2) -> .mandately/lifecycle.yml: ` `", ".mandately/lifecycle.yml"),
])
def test_an_escape_counts_by_the_part_its_arrow_names_never_its_class_word(says, part):
    """STK-5035: counted by the triage word, unrelated escapes filed as one ("one-off") and one part's were split."""
    assert repeats.escape_class(says) == part


def test_two_escapes_in_one_file_with_different_keys_are_two_parts_and_file_nothing(pol):
    """STK-5563: STK-5453's line named conductor.md with a phrase key, STK-5538's the same file with none; read as the
    file alone, both counted as one part and a repeat was filed for two unrelated causes (STK-5579)."""
    led, board = SQLiteLedger(), Filing()
    own = counting(pol, escapes={"days": 14})
    repeats.heard(said("WX-1", "Escape class: one-off -> .mandately/agents/conductor.md: `Nothing waits on a date`",
                       0), own, led)
    repeats.heard(said("WX-2", "Escape class: one-off -> .mandately/agents/conductor.md: the plan filed this item "
                       "without `shots`.", 10), own, led)
    assert set(repeats.spells(led, None, heard="escape")) == {
        ("escape", ".mandately/agents/conductor.md: Nothing waits on a date"),
        ("escape", ".mandately/agents/conductor.md")}
    assert repeats.run(board, own, led, NOW + timedelta(hours=1), True) == [] and board.filed == []


WHOLE = "Escape class: repeated (WX-8, WX-9) -> src/mandately/core/asks.py"


def test_a_keyless_escape_line_on_a_code_file_counts_nothing_and_its_writer_is_told_once(pol):
    """STK-5622: a whole code or rules file groups defects that share nothing (all 4 such requests not cancelled came
    back), so a line that names one with no key counts nothing, and its writer is told once, on its issue, what to add.
    The same line with a key counts; a part `keyed` does not name counts as before."""
    led, board = SQLiteLedger(), Filing()
    own = counting(pol, escapes={"days": 14})
    assert repeats.keyless("src/mandately/core/asks.py", own.repeats)
    assert repeats.keyless(".mandately/agents/conductor.md", own.repeats)
    assert not repeats.keyless("src/mandately/core/asks.py: relayed", own.repeats)
    assert not repeats.keyless("docs/agents/OPERATIONS_CATALOG.md", own.repeats)      # no code or rules file
    repeats.heard(said("WX-1", WHOLE, 0), own, led)
    repeats.heard(said("WX-2", f"Done.\n\n{WHOLE}, as on WX-1.", 10), own, led)
    assert repeats.run(board, own, led, NOW + timedelta(hours=1), True) == [] and board.filed == []
    assert [ref for ref, _ in board.comments] == ["WX-1", "WX-2"]
    assert board.comments[0][1].startswith("Your escape line names `src/mandately/core/asks.py` with no key, so it "
                                           "counts nothing toward a repeat")
    repeats.run(board, own, led, NOW + timedelta(hours=2), True)
    assert len(board.comments) == 2                                         # told once: a pass tells nothing new
    for ref, n in (("WX-3", 130), ("WX-4", 140)):                           # the same part with its key counts
        repeats.heard(said(ref, f"{WHOLE}: `relayed`", n), own, led)
    repeats.run(board, own, led, NOW + timedelta(hours=3), True)
    [req] = board.filed
    assert req["metadata"]["signature"] == "repeat:src/mandately/core/asks.py: relayed" and len(board.comments) == 2
    for ref, n in (("WX-5", 200), ("WX-6", 210)):                           # a part `keyed` does not name
        repeats.heard(said(ref, "Escape class: one-off -> docs/agents/OPERATIONS_CATALOG.md", n), own, led)
    repeats.run(board, own, led, NOW + timedelta(hours=4), True)
    assert [r["metadata"]["signature"] for r in board.filed][1:] == ["repeat:docs/agents/OPERATIONS_CATALOG.md"]


def test_a_whole_file_request_takes_no_more_keyless_lines_and_their_writers_from_before_are_not_told(pol):
    """STK-5622 item 4: the open whole-file requests (STK-5303, STK-5358, STK-5512) stop counting keyless lines and
    close on their quiet days, with nothing done by hand; a line heard before the rule is never told."""
    led, board = SQLiteLedger(), Filing()
    before = counting(pol, escapes={"days": 14})
    before = rules_of(before, schema.over(before.repeats, keyed=[]))         # the rules as they were
    own = counting(pol, escapes={"days": 14})
    for ref, n in (("WX-1", 0), ("WX-2", 10)):
        repeats.heard(said(ref, WHOLE, n), before, led)
    repeats.run(board, before, led, NOW + timedelta(hours=1), True)
    [req] = board.filed
    assert req["metadata"]["signature"] == "repeat:src/mandately/core/asks.py"
    repeats.heard(said("WX-3", WHOLE, 120), own, led)                       # after the rule: told, never listed
    repeats.run(board, own, led, NOW + timedelta(hours=30), True)
    assert [ref for ref, _ in board.comments] == ["WX-3"] and board.filed == [req]


def test_five_open_learnings_file_one_drain_whose_close_resolves_them_and_the_count_starts_again(pol):
    """A comment on the learnings issue is a spell of kind `learning`: at `open: 5` since the last drain closed, one
    drain is filed, naming their comments in the `learnings` mark its close resolves (core.closing), as the
    Conductor's prompt counted them by hand before (STK-5011)."""
    led, board = SQLiteLedger(), Filing()
    own = dataclasses.replace(counting(pol, learnings={"open": 5, "issue": "WX-79", "files": "drain"}),
                              learnings_key="learnings")
    for i in range(4):
        repeats.heard(said("WX-79", f"Learning (api, alembic): fact {i}.\n- **Fact:** ...", i, eid=f"multica:l{i}"),
                      own, led)
    repeats.heard(said("WX-79", "Thanks, written back.", 5, eid="multica:r1", reply_to="multica:l0"), own, led)
    repeats.heard(said("WX-80", "Learning (app): elsewhere.", 6, eid="multica:x1"), own, led)
    assert repeats.run(board, own, led, NOW + timedelta(minutes=10), True) == [] and board.filed == []
    repeats.heard(said("WX-79", "Learning (web): fact 4.", 11, eid="multica:l4"), own, led)
    repeats.run(board, own, led, NOW + timedelta(minutes=12), True)
    [req] = board.filed
    assert req["title"] == "Write back the learnings on WX-79: 5 open"
    assert req["metadata"]["learnings"] == "l0,l1,l2,l3,l4"
    assert req["description"].startswith("5 learnings stand open on WX-79 since the last request to write them back "
                                         "closed. Your rules file one when 5 stand open (lifecycle.yml `repeats`, "
                                         "`learnings`).")
    assert "Learning (web): fact 4." in req["description"] and "Thanks" not in req["description"]
    repeats.heard(said("WX-79", "Learning (docs): fact 5.", 20, eid="multica:l5"), own, led)
    repeats.run(board, own, led, NOW + timedelta(days=2), True)
    assert len(board.filed) == 1 and "fact 5" in board.comments[-1][1]       # added to the open drain
    closed = NOW + timedelta(days=3)
    led.put(Row(id="board:WX-101", kind="request", state="done", opened=NOW, updated=closed, closed=closed))
    repeats.run(board, own, led, closed + timedelta(minutes=1), True)
    assert led.get("repeat:learning/1").state == repeats.CLOSED
    for i in range(6, 11):
        repeats.heard(said("WX-79", f"Learning: fact {i}.", 4400 + i, eid=f"multica:l{i}"), own, led)
    repeats.run(board, own, led, NOW + timedelta(minutes=4420), True)
    assert board.filed[-1]["title"] == "Write back the learnings on WX-79: 5 open" and len(board.filed) == 2
    assert board.filed[-1]["metadata"]["learnings"] == "l6,l7,l8,l9,l10"


def test_the_watchs_pass_keeps_an_escape_line_it_reads_on_the_board(pol):
    class Board(BoardSource, Filing):
        capabilities = BoardSource.capabilities | Filing.capabilities

        def __init__(self, events):
            BoardSource.__init__(self, "multica", events)
            Filing.__init__(self)
    own = counting(pol, escapes={"days": 14})
    led = clean(own)
    watch.run_once(own, led, Board([said("WX-1", LINE, 5), said("WX-2", LINE, 6)]), None, start=NOW,
                   now=NOW + timedelta(minutes=10))
    assert {s.subject for s in repeats.spells(led, None, heard="escape")[
        ("escape", ".mandately/lifecycle.yml: reactions.red")]} == {"board:WX-1", "board:WX-2"}


@pytest.mark.parametrize("sources,refused", [
    ({"answers": {"files": "request"}}, "`answers` files `rule`"),
    ({"findings": {"files": "rule"}}, "`rule` is the `answers` row's alone"),
    ({"learnings": {"open": 5}}, "name the issue whose comments are your learnings"),
    ({"learnings": {"open": 5, "times": 2, "issue": "WX-79"}}, "takes no `times` or `days`"),
])
def test_the_sources_table_refuses_a_row_that_cannot_be_read(sources, refused):
    with pytest.raises(policy.PolicyError, match=refused):
        policy._repeat_sources({"times": 2, "days": 14, "sources": sources}, {})


def test_a_block_written_before_sources_takes_the_default_packs_rows_at_its_own_times(pol):
    got = policy._repeat_sources({"times": 3, "days": 7}, policy._default_block("lifecycle.yml", "repeats"))
    assert {n: (r.times, r.days, r.files) for n, r in got.items()} == {
        "findings": (3, 7, "request"), "hand_fixes": (3, 7, "request"), "answers": (3, 7, "rule")}
    mine = policy._repeat_sources({"times": 2, "days": 14, "sources": {"learnings": {"open": 5, "issue": "wx-79",
                                                                                     "files": "drain"}}}, {})
    assert mine["learnings"] == policy.RepeatSource("learnings", 5, None, "drain", "WX-79", True)


def test_a_kind_the_rules_skip_files_nothing_while_another_still_files(pol, monkeypatch):
    """`skip`: a kind a team's board finds again by design, as a wait it set, files no request (2026-12-04: `late`,
    `held_admissions` and `finished_open` among the twelve the first evening filed, each cancelled)."""
    led, board = SQLiteLedger(), Filing()
    own = dataclasses.replace(pol, repeats=schema.over(pol.repeats, skip=[KIND]))
    seen(pol, led, monkeypatch, NOW, RUN_A)
    seen(pol, led, monkeypatch, NOW + timedelta(hours=1), RUN_B)
    assert repeats.run(board, own, led, NOW + timedelta(hours=1), True) == []
    assert board.filed == [] and list(led.rows(kind=repeats.KIND)) == []
    seen(pol, led, monkeypatch, NOW + timedelta(hours=2), "board:WX-5", kind="loops")
    seen(pol, led, monkeypatch, NOW + timedelta(hours=3), "board:WX-6", kind="loops")
    seen(pol, led, monkeypatch, NOW + timedelta(hours=3, minutes=31), kind="loops")
    repeats.run(board, own, led, NOW + timedelta(hours=3, minutes=31), True)
    assert [f["title"] for f in board.filed] == ["A finding keeps coming back: loops, 2 times in 14 days"]


def test_a_request_open_for_a_kind_the_rules_then_skip_takes_no_more_times_and_still_closes(pol, monkeypatch):
    led, board = SQLiteLedger(), Filing()
    seen(pol, led, monkeypatch, NOW, RUN_A)
    seen(pol, led, monkeypatch, NOW + timedelta(hours=1), RUN_B)
    seen(pol, led, monkeypatch, NOW + timedelta(hours=1, minutes=31))
    repeats.run(board, pol, led, NOW + timedelta(hours=1, minutes=31), True)
    assert len(board.filed) == 1
    own = dataclasses.replace(pol, repeats=schema.over(pol.repeats, skip=[KIND]))
    seen(pol, led, monkeypatch, NOW + timedelta(hours=3), RUN_C)
    repeats.run(board, own, led, NOW + timedelta(hours=30), True)
    assert board.comments == []                                 # past `update_h`, and still nothing added
    closed = NOW + timedelta(hours=31)
    apply(pol, led, "issue.created", NOW + timedelta(hours=2), "WX-101", status="todo", impact="D")
    apply(pol, led, "issue.status", closed, "WX-101", AGENT, **{"from": "todo", "to": "done"})
    repeats.run(board, own, led, NOW + timedelta(hours=32), True)
    row = led.get(f"{repeats.KIND}:{KIND}/1")
    assert (row.state, row.closed) == (repeats.CLOSED, closed) and len(board.filed) == 1


def test_skip_names_kinds_of_finding_and_refuses_any_other(rules):
    life = rules / "lifecycle.yml"
    text = life.read_text()
    assert "  min_open_min: 30\n" in text
    life.write_text(text.replace("  min_open_min: 30\n", "  min_open_min: 30\n  skip: [late, finished_open]\n", 1))
    assert list(policy.load(rules).repeats["skip"]) == ["late", "finished_open"]
    life.write_text(text.replace("  min_open_min: 30\n", "  min_open_min: 30\n  skip: [late, lateness]\n", 1))
    with pytest.raises(policy.PolicyError, match=r"lifecycle\.yml: repeats\.skip: `lateness` is no kind of finding"):
        policy.load(rules)


@pytest.mark.parametrize("conf", [{"times": 0, "days": 14, "update_h": 24, "min_open_min": 30, "quiet_days": 7},
                                  {"times": 3, "days": 14, "update_h": 24, "min_open_min": 30, "quiet_days": 7,
                                   "project": "Upkeep"}])
def test_the_rules_set_the_times_and_the_project(pol, monkeypatch, conf):
    led, board = SQLiteLedger(), Filing()
    own = rules_of(pol, conf)
    for hours, unit in ((0, RUN_A), (1, RUN_B), (2, RUN_C)):
        seen(pol, led, monkeypatch, NOW + timedelta(hours=hours), unit)
        seen(pol, led, monkeypatch, NOW + timedelta(hours=hours, minutes=31))
        repeats.run(board, own, led, NOW + timedelta(hours=hours, minutes=31), True)
        assert len(board.filed) == (1 if conf["times"] and hours == 2 else 0)
    assert [f["project"] for f in board.filed] == (["Upkeep"] if conf["times"] else [])


def test_the_default_pack_files_on_2_times_in_14_days(pol):
    assert (pol.repeats["times"], pol.repeats["days"], pol.repeats["update_h"], pol.repeats["min_open_min"],
            pol.repeats["quiet_days"]) == (2, 14, 24, 30, 7)


def test_the_watchs_pass_files_the_request_for_late_work_found_twice(pol):
    """Through the watch: WX-2 late, then done, then WX-3 late on a later pass, on a board that files."""
    class Board(BoardSource, Filing):
        capabilities = BoardSource.capabilities | Filing.capabilities

        def __init__(self):
            BoardSource.__init__(self, "multica", [])
            Filing.__init__(self)
            self.writes = True
    led, board = clean(pol), Board()
    late(pol, led)
    a_pass(pol, led, NOW)
    apply(pol, led, "issue.status", NOW + timedelta(minutes=40), "WX-2", AGENT, **{"from": "in_review", "to": "done"})
    watch.run_once(pol, led, board, None, start=NOW, now=NOW + timedelta(minutes=45))   # late past `min_open_min`
    later = NOW + timedelta(hours=6)
    apply(pol, led, "issue.created", later - timedelta(hours=5), "WX-3", status="todo", impact="D")
    apply(pol, led, "issue.status", later - timedelta(hours=3), "WX-3", AGENT, **{"from": "todo", "to": "in_review"})
    watch.run_once(pol, led, board, None, start=NOW, now=later)
    apply(pol, led, "issue.status", later + timedelta(minutes=31), "WX-3", AGENT, **{"from": "in_review", "to": "done"})
    res = watch.run_once(pol, led, board, None, start=NOW, now=later + timedelta(minutes=32))  # WX-3 ended past it
    [req] = [f for f in board.filed if f["title"].startswith(f"{repeats.TITLE}: late (request in_review, 1 h),")]
    assert "board:WX-2" in req["description"] and "board:WX-3" in req["description"]
    assert not [u for u in res.unfiled if "coming back" in u]


# --- a cause, not a kind (STK-4766): the nine requests of 2026-12-03 ---------------------------------------------------
def play(pol, led, monkeypatch, kind, spells) -> datetime:
    """Every pass the spells make, one kind alone: each (subject, start, end, cause, healed) is found from minute `start`
    to minute `end` of the day (None: still open), with its cause, and a heal tried 5 minutes in when `healed`. The time
    of the last pass, a minute after the last move."""
    marks = sorted({m for _, start, end, _, _ in spells for m in (start, end) if m is not None})
    for m in marks:
        on = [(u, c) for u, start, end, c, _ in spells if start <= m and (end is None or m < end)]
        seen(pol, led, monkeypatch, NOW + timedelta(minutes=m), *[u for u, _ in on], kind=kind,
             causes={u: c for u, c in on if c} or None)
        for u, start, _, _, healed in spells:
            if healed and start == m:
                heal(led, u, NOW + timedelta(minutes=m + 5), kind=kind)
    return NOW + timedelta(minutes=marks[-1] + 1)


def test_slow_pass_found_apart_files_one_request_and_lists_the_time_a_retry_cleared(pol, monkeypatch):
    """STK-4742: the watch's pass ran slow on passes hours apart, the kind as a whole (no subject), so each time counts;
    one cleared a minute on, a retry, and is listed as left out."""
    led, board = SQLiteLedger(), Filing()
    last = play(pol, led, monkeypatch, "slow_pass", [("", 4, 5, "", False), ("", 115, 161, "", False),
                                                     ("", 194, 278, "", False), ("", 590, 650, "", False)])
    assert repeats.run(board, pol, led, last + timedelta(minutes=30), True) == []
    [req] = board.filed
    assert req["title"] == "A finding keeps coming back: slow_pass, 3 times in 14 days"
    counted, left = req["description"].split("Left out, each with why:")
    assert counted.count("the kind as a whole") == 3
    assert "Left out: it cleared on its own after 1 min, under the 30 that count." in left
    assert led.get(f"{repeats.KIND}:slow_pass/1").state == repeats.OPEN


def test_refused_files_one_request_per_rule_that_refused_and_none_for_a_one_off(pol, monkeypatch):
    """STK-4739 filed one `refused` request for seven issues. By the rule that refused: the filing check
    (`command.release`) refused 3 issues on 3 passes and the Lander's stray files (`lander.refused`) 2 on 2, each files
    its own; a box that did not come up and a commit the Lander was not let land refused once each, and file none.
    Both requests stand open at once."""
    led, board = SQLiteLedger(), Filing()
    rel, stray = "command.release", "lander.refused"
    last = play(pol, led, monkeypatch, "refused", [
        ("board:WX-45", 0, 1440, stray, False), ("board:WX-43", 0, 1440, "box.up", False),
        ("board:WX-55", 0, 1440, rel, False), ("board:WX-61", 29, 1440, "lander.unpermitted", False),
        ("board:WX-53", 1054, 1500, stray, False), ("board:WX-72", 1054, 1500, rel, False),
        ("board:WX-73", 1109, 1500, rel, False)])
    assert repeats.run(board, pol, led, last, True) == []
    assert sorted(f["title"] for f in board.filed) == [
        "A finding keeps coming back: refused (command.release), 3 times in 14 days",
        "A finding keeps coming back: refused (lander.refused), 2 times in 14 days"]
    for cause, units in ((rel, ("WX-55", "WX-72", "WX-73")), (stray, ("WX-45", "WX-53"))):
        row = led.get(f"{repeats.KIND}:refused:{cause}/1")
        assert row.state == repeats.OPEN and row.data["cause"] == cause
        assert row.data["rows"] == sorted(health.finding_id("refused", f"board:{u}") for u in units)
    assert sorted(f["metadata"]["signature"] for f in board.filed) == [  # never twins of each other (STK-4972)
        f"repeat:refused:{rel}", f"repeat:refused:{stray}"]
    [rel_req] = [f for f in board.filed if rel in f["title"]]
    assert "found `refused` (command.release) 3 times" in rel_req["description"]
    assert "WX-43" not in rel_req["description"] and "WX-45" not in rel_req["description"]
    assert repeats.run(board, pol, led, last + timedelta(minutes=5), True) == [] and len(board.filed) == 2


@pytest.mark.parametrize("kind, spells", [
    # STK-4738: timers that fired as designed, each change a minute late, then on time again
    ("late", [("git:wexby/api#22", 98, 99, "change open, 1 h", False),
              ("git:wexby/api#23", 101, 108, "change open, 1 h", False),
              ("board:WX-64", 732, 733, "change open, 1 h", False)]),
    # STK-4740: a seat's usage limit that reset on its own, the same seat twice: one subject
    ("seats", [("seat:build", 164, 263, "", False), ("seat:build", 793, 811, "", False)]),
    # STK-4741: the slots heal cleared each on its first try
    ("slots", [("board:WX-36", 116, 592, "", True), ("board:WX-46", 634, 758, "", True)]),
    # STK-4743: notices the next pass pushed, each within 3 minutes
    ("unpushed_notices", [("job.said:e7d3", 562, 564, "", False), ("job.said:64dc", 567, 570, "", False),
                          ("job.said:91da", 624, 626, "", False), ("job.said:e920", 624, 626, "", False)]),
    # STK-4744: one issue blocked with no ask, found again twice: one subject
    ("blocked_unasked", [("board:WX-77", 741, 802, "", False), ("board:WX-77", 810, 949, "", False),
                         ("board:WX-77", 1099, 1189, "", False)]),
])
def test_what_cleared_on_its_own_or_one_subject_found_again_files_nothing(pol, monkeypatch, kind, spells):
    led, board = SQLiteLedger(), Filing()
    last = play(pol, led, monkeypatch, kind, spells)
    assert repeats.run(board, pol, led, last, True) == []
    assert board.filed == [] and list(led.rows(kind=repeats.KIND)) == []


def test_a_repeats_request_is_filed_where_a_request_waits_for_its_release(pol, monkeypatch, tmp_path):
    """STK-4757: four of the nine requests sat in `todo`, unreleased, as the board's default. A repeat's request is
    filed in the board status of the state a request waits for its release in, from the rules: the default pack's
    `backlog`, and a team's own status that means that state."""
    led, board = SQLiteLedger(), Filing()
    play(pol, led, monkeypatch, KIND, [(RUN_A, 0, 60, "", False), (RUN_B, 60, 91, "", False)])
    repeats.run(board, pol, led, NOW + timedelta(hours=1, minutes=31), True)
    assert [f["status"] for f in board.filed] == ["backlog"]
    own = dataclasses.replace(pol, board_status={**{k: v for k, v in pol.board_status.items() if k != "backlog"},
                                                 "waiting": "backlog", "backlog": "backlog"})
    led, board = SQLiteLedger(), Filing()
    play(pol, led, monkeypatch, KIND, [(RUN_A, 0, 60, "", False), (RUN_B, 60, 91, "", False)])
    repeats.run(board, own, led, NOW + timedelta(hours=1, minutes=31), True)
    assert [f["status"] for f in board.filed] == ["waiting"]


# --- failed_jobs counts by its job (STK-5636) ----------------------------------------------------------------------
def test_failed_jobs_gives_each_jobs_spell_its_job_as_its_cause_and_how_it_failed_stays_in_its_facts():
    """STK-5258 was filed on `lean-docker` and `liveness`, then opened again for `follow-main` and for `muse`: three
    jobs, three causes. The detector names each job's cause, its name; exit, empty or never stays in `jobs`."""
    from mandately.core import queue, schedule
    led = SQLiteLedger()
    for name, code in (("liveness", 1), ("muse", 2)):
        queue.fire(led, schedule.Job(name=name, every="hour", run=f"scripts/{name}.sh"), NOW, lambda argv, c=code: c,
                   lambda: NOW)
    found = health.failed_jobs(led, NOW + timedelta(minutes=5), None, timedelta(minutes=15))
    assert found.units == ["liveness", "muse"]
    assert found.data[health.CAUSE] == {"liveness": "liveness", "muse": "muse"}
    assert [j["exit"] for j in found.data["jobs"]] == [1, 2]
    assert repeats.class_of("failed_jobs", "muse") == "failed_jobs:muse"


@pytest.mark.parametrize("kept", [True, False], ids=["cause kept", "spell from before"])
def test_three_jobs_failing_once_each_in_14_days_file_nothing(pol, monkeypatch, kept):
    """Three jobs that failed once each are three classes of one time each, the spells from before STK-5636 too, whose
    cause core.health `cause_of` reads from their subject."""
    led, board = SQLiteLedger(), Filing()
    last = play(pol, led, monkeypatch, "failed_jobs", [(job, 120 * n, 120 * n + 60, job if kept else "", False)
                                                       for n, job in enumerate(("lean-docker", "follow-main", "muse"))])
    assert {s.cls for found in repeats.spells(led, NOW - timedelta(days=1)).values() for s in found} == {
        "failed_jobs:lean-docker", "failed_jobs:follow-main", "failed_jobs:muse"}
    assert repeats.run(board, pol, led, last, True) == []
    assert board.filed == [] and board.comments == [] and list(led.rows(kind=repeats.KIND)) == []


@pytest.mark.parametrize("kept", [True, False], ids=["cause kept", "spell from before"])
def test_one_job_failing_twice_in_14_days_files_one_request_for_its_class(pol, monkeypatch, kept):
    led, board = SQLiteLedger(), Filing()
    last = play(pol, led, monkeypatch, "failed_jobs", [
        ("liveness", 0, 60, "liveness" if kept else "", False), ("muse", 120, 180, "muse" if kept else "", False),
        ("liveness", 240, 300, "liveness" if kept else "", False)])
    assert repeats.run(board, pol, led, last, True) == []
    [req] = board.filed
    assert req["title"] == "A finding keeps coming back: failed_jobs (liveness), 2 times in 14 days"
    assert req["metadata"]["signature"] == "repeat:failed_jobs:liveness"
    assert "finding:failed_jobs:liveness" in req["description"] and "finding:failed_jobs:muse" not in req["description"]
    assert led.get(f"{repeats.KIND}:failed_jobs:liveness/1").data["class"] == "failed_jobs:liveness"


def test_a_closed_failed_jobs_request_from_before_is_not_opened_again_by_another_jobs_spell(pol, monkeypatch):
    """STK-5258's row has no cause (filed on `lean-docker` and `liveness`, closed on 2026-12-08). Its close bounds what
    each job's class counts from: `follow-main` and then `muse` failing once each after it open nothing, and a job that
    fails twice after it files a request of its own, on those two times alone."""
    led, board = SQLiteLedger(), Filing()
    shut = NOW + timedelta(hours=2)
    old = old_row(led, "failed_jobs", "WX-90", closed=shut)
    play(pol, led, monkeypatch, "failed_jobs", [("lean-docker", 0, 60, "", False), ("liveness", 30, 90, "", False)])
    last = play(pol, led, monkeypatch, "failed_jobs", [("follow-main", 180, 240, "follow-main", False),
                                                       ("muse", 300, 360, "muse", False)])
    assert repeats.run(board, pol, led, last, True) == []
    assert board.filed == [] and board.comments == [] and board.moved == []
    assert led.get(old.id).state == repeats.CLOSED
    last = play(pol, led, monkeypatch, "failed_jobs", [("liveness", 420, 480, "liveness", False),
                                                       ("liveness", 540, 600, "liveness", False)])
    assert repeats.run(board, pol, led, last, True) == []
    [req] = board.filed
    assert req["metadata"]["signature"] == "repeat:failed_jobs:liveness" and req["title"].endswith(", 2 times in 14 days")
    assert board.comments == [] and led.get(old.id).state == repeats.CLOSED
    assert led.get(f"{repeats.KIND}:failed_jobs:liveness/1").data["after"] == shut.isoformat()


def test_an_open_failed_jobs_request_from_before_takes_each_jobs_spells_and_files_nothing_beside_it(pol, monkeypatch):
    """While STK-5258's row from before stands open, it stands for each job's class (core.repeats `_old`): the times of
    `follow-main` and `muse` go onto its request as one comment, and no request is filed beside it."""
    led, board = SQLiteLedger(), Filing()
    old = old_row(led, "failed_jobs", "WX-90")
    last = play(pol, led, monkeypatch, "failed_jobs", [("follow-main", 0, 60, "follow-main", False),
                                                       ("muse", 120, 180, "muse", False),
                                                       ("follow-main", 240, 300, "follow-main", False)])
    assert repeats.run(board, pol, led, last, True) == []
    assert board.filed == []
    [(ref, text)] = board.comments
    assert ref == "WX-90" and "finding:failed_jobs:follow-main" in text and "finding:failed_jobs:muse" in text
    assert [r.id for r in led.rows(kind=repeats.KIND)] == [old.id] and led.get(old.id).state == repeats.OPEN
