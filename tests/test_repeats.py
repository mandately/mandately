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
from mandately.core import heals, health, policy, repeats, schema, watch
from mandately.core.events import Actor, Event
from mandately.core.ledger import Row, SQLiteLedger
from mandately.core.policy import Reaction
from test_findings import a_pass, late
from test_headline_health import AGENT, NOW, apply, clean, pol, rules  # noqa: F401 - `pol`, `rules` are fixtures
from test_reads import BoardSource

KIND = "failed_runs"
RUN_A, RUN_B, RUN_C = "board:WX-2/runs/r1", "board:WX-3/runs/r2", "board:WX-4/runs/r3"


class Filing(FakeBoard):
    """A board that files issues and takes comments, each kept."""
    capabilities = frozenset({"issues"})

    def __init__(self) -> None:
        self.filed: list[dict] = []
        self.comments: list[tuple[str, str]] = []

    def file_issue(self, title, description, project=None, assignee=None, metadata=None, parent=None, status=None):
        self.filed.append({"title": title, "description": description, "project": project,
                           "metadata": dict(metadata or {}), "status": status})
        return f"WX-{100 + len(self.filed)}"

    def comment(self, ref, text, mention=()):
        self.comments.append((ref, text))
        return f"c{len(self.comments)}"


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
    assert repeats.run(board, pol, led, NOW, True) == [] and board.filed == []     # once is no repeat
    heal(led, RUN_A, NOW + timedelta(minutes=10))                                   # a heal that did not clear it
    later = NOW + timedelta(days=3)
    seen(pol, led, monkeypatch, later, RUN_A, RUN_B)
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
    later = NOW + timedelta(days=3)
    seen(pol, led, monkeypatch, later, RUN_A, RUN_B)                                # still open: its heal is listed
    assert repeats.run(board, pol, led, later, True) == []
    [req] = board.filed
    mine = req["description"].split(f"Row `{rid}`.")
    assert "Heals tried: 1" in mine[0] and "Heals tried: 2" not in req["description"]
    assert req["description"].count(f"`{heals.HEALING}`: The failed run was started again.") == 1
    assert f"`{heals.VERIFYING}`" not in req["description"]


def test_a_third_time_updates_its_request_at_most_once_a_day_and_never_files_a_second(pol, monkeypatch):
    led, board = SQLiteLedger(), Filing()
    seen(pol, led, monkeypatch, NOW, RUN_A)
    seen(pol, led, monkeypatch, NOW + timedelta(hours=1), RUN_B)
    repeats.run(board, pol, led, NOW + timedelta(hours=1), True)
    assert len(board.filed) == 1
    third = NOW + timedelta(hours=3)
    seen(pol, led, monkeypatch, third, RUN_C)
    repeats.run(board, pol, led, third, True)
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
    for minutes in (60, 65):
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
    repeats.run(board, pol, led, NOW + timedelta(hours=1), False)
    repeats.run(board, pol, led, NOW + timedelta(days=14, minutes=30), True)
    row = led.get(f"{repeats.KIND}:{KIND}/1")
    assert (row.state, row.closed is not None, board.filed) == (repeats.LAPSED, True, [])


def test_a_closed_request_ends_its_round_and_the_kind_counts_again_from_the_close(pol, monkeypatch):
    led, board = SQLiteLedger(), Filing()
    seen(pol, led, monkeypatch, NOW, RUN_A)
    seen(pol, led, monkeypatch, NOW + timedelta(hours=1), RUN_B)
    repeats.run(board, pol, led, NOW + timedelta(hours=1), True)
    closed = NOW + timedelta(hours=5)
    apply(pol, led, "issue.created", NOW + timedelta(hours=2), "WX-101", status="todo", impact="D")
    apply(pol, led, "issue.status", closed, "WX-101", AGENT, **{"from": "todo", "to": "done"})
    seen(pol, led, monkeypatch, NOW + timedelta(hours=6), RUN_C)
    repeats.run(board, pol, led, NOW + timedelta(hours=6), True)
    first = led.get(f"{repeats.KIND}:{KIND}/1")
    assert (first.state, first.closed, first.data["after"]) == (repeats.CLOSED, closed, closed.isoformat())
    assert len(board.filed) == 1 and board.comments == []       # once since the close: nothing yet
    seen(pol, led, monkeypatch, NOW + timedelta(hours=7))
    seen(pol, led, monkeypatch, NOW + timedelta(hours=8), RUN_A)
    repeats.run(board, pol, led, NOW + timedelta(hours=8), True)
    second = led.get(f"{repeats.KIND}:{KIND}/2")
    assert len(board.filed) == 2 and second.state == repeats.OPEN and second.data["after"] == closed.isoformat()
    assert RUN_B not in board.filed[1]["description"]           # only the times since the close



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
    assert repeats.normals(led)[KIND][""] == {"min": None, "spells": 4, "own": 4, "longest": 40.0}
    for i, took in enumerate((50, 60, 70, 80, 90, 100), 4):
        seen(pol, led, monkeypatch, at, f"board:WX-{i}/runs/r")
        if i == 9:
            heal(led, f"board:WX-{i}/runs/r", at + timedelta(minutes=1))       # a heal acted: not on its own
        seen(pol, led, monkeypatch, at + timedelta(minutes=took))
        at += timedelta(hours=2)
    repeats.run(board, off, led, at, True)
    assert repeats.normals(led)[KIND][""] == {"min": 90.0, "spells": 10, "own": 9, "longest": 100.0}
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


def test_the_same_fix_by_hand_on_two_findings_files_one_request_for_a_heals_yml_row(pol, monkeypatch):
    """One counter (STK-5011): a fix by hand is a heal on the finding's spell, and the `hand_fixes` row files one
    request once one kind is fixed the same way 2 times in 14 days, in place of the hint TWICE gave the doctor."""
    led, board = SQLiteLedger(), Filing()
    seen(pol, led, monkeypatch, NOW, "board:WX-1", "board:WX-2", kind="cracks")      # one pass: no repeat of its own
    by_hand(led, "board:WX-1", "clear wait", NOW + timedelta(minutes=70))
    by_hand(led, "board:WX-2", "wake Conductor", NOW + timedelta(minutes=71))
    assert repeats.run(board, pol, led, NOW + timedelta(minutes=72), True) == [] and board.filed == []
    by_hand(led, "board:WX-2", "clear wait", NOW + timedelta(minutes=80))
    assert repeats.run(board, pol, led, NOW + timedelta(minutes=81), True) == []
    [req] = board.filed
    assert req["title"] == "Fixed by hand again and again: cracks by clear wait, 2 times in 14 days"
    assert req["metadata"] == {"kind": "defect", "signature": "repeat:hand_fix:cracks by clear wait"}
    assert req["description"].startswith("A role fixed `cracks` by hand with `clear wait` 2 times in the last 14 "
                                         "days. Your rules file one request when one kind is fixed by hand the same "
                                         "way 2 times in 14 days (lifecycle.yml `repeats`, `hand_fixes`).")
    assert "- board:WX-1: at 10:10 UTC" in req["description"] and "Did clear wait on board:WX-2." in req["description"]
    assert "Add a heals.yml row that does it by rule" in req["description"]
    row = led.get("repeat:hand_fix:cracks by clear wait/1")
    assert (row.state, row.data["kind"], row.data["cause"]) == (repeats.OPEN, repeats.HAND, "cracks by clear wait")
    assert all(s.heals for s in repeats.spells(led, NOW - timedelta(minutes=1))[("cracks", "")])   # their own
    #                                                                   spells: a heal acted in each, a heal working
    off = rules_of(pol, schema.over(pol.repeats, sources={"hand_fixes": {"times": 0}}))
    assert off.repeat_sources["hand_fixes"].times == 0 and off.repeat_sources["findings"].times == 2


def test_each_request_names_the_project_playbook_class_outcome_and_consent_the_rules_give(pol, monkeypatch):
    """Intake neither holds nor refuses what the loop files (STK-4737 to STK-4745, STK-4757 and STK-4764 were filed
    without them): lifecycle.yml `repeats` gives each request its playbook, class, outcome and consent lines."""
    led, board = SQLiteLedger(), Filing()
    own = rules_of(pol, schema.over(pol.repeats, project="Upkeep", playbook="change", serves="3", consent=[
        "scope: wexby:.mandately/heals.yml", "keys: none"], **{"class": "D"}))
    seen(pol, led, monkeypatch, NOW, RUN_A)
    seen(pol, led, monkeypatch, NOW + timedelta(hours=1), RUN_B)
    repeats.run(board, own, led, NOW + timedelta(hours=1), True)
    [req] = board.filed
    assert req["project"] == "Upkeep" and req["metadata"] == {
        "kind": "defect", "signature": "repeat:failed_runs", "playbook": "change", "serves": "3", "impact": "D"}
    assert req["description"].endswith("Filed by Mandately from lifecycle.yml `repeats`.\n\n## Consent\n"
                                       "scope: wexby:.mandately/heals.yml\nkeys: none")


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
    assert req["metadata"]["signature"] == "repeat:escape:.mandately/lifecycle.yml: reactions.red"
    assert req["description"].startswith("Escape lines named `.mandately/lifecycle.yml: reactions.red` 2 times in "
                                         "the last 14 days.")
    assert f"- board:WX-5: at 10:10 UTC on 18 November 2026. Row `{health.finding_id('escape', 'board:WX-5')}`. " \
           "Escape class: one-off -> .mandately/lifecycle.yml" in req["description"]
    assert set(repeats.spells(led, None, heard="escape")) == {("escape", ".mandately/lifecycle.yml: reactions.red")}
    assert repeats.spells(led, NOW - timedelta(days=1)).get(("escape", ".mandately/lifecycle.yml: reactions.red")) \
        is None                                                                 # no finding of the watch's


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
])
def test_an_escape_counts_by_the_part_its_arrow_names_never_its_class_word(says, part):
    """STK-5035: counted by the triage word, unrelated escapes filed as one ("one-off") and one part's were split."""
    assert repeats.escape_class(says) == part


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
    repeats.run(board, own, led, NOW + timedelta(hours=3), True)
    assert [f["title"] for f in board.filed] == ["A finding keeps coming back: loops, 2 times in 14 days"]


def test_a_request_open_for_a_kind_the_rules_then_skip_takes_no_more_times_and_still_closes(pol, monkeypatch):
    led, board = SQLiteLedger(), Filing()
    seen(pol, led, monkeypatch, NOW, RUN_A)
    seen(pol, led, monkeypatch, NOW + timedelta(hours=1), RUN_B)
    repeats.run(board, pol, led, NOW + timedelta(hours=1), True)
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


@pytest.mark.parametrize("conf", [{"times": 0, "days": 14, "update_h": 24, "min_open_min": 30},
                                  {"times": 3, "days": 14, "update_h": 24, "min_open_min": 30, "project": "Upkeep"}])
def test_the_rules_set_the_times_and_the_project(pol, monkeypatch, conf):
    led, board = SQLiteLedger(), Filing()
    own = rules_of(pol, conf)
    for hours, unit in ((0, RUN_A), (1, RUN_B), (2, RUN_C)):
        seen(pol, led, monkeypatch, NOW + timedelta(hours=hours), unit)
        repeats.run(board, own, led, NOW + timedelta(hours=hours), True)
        assert len(board.filed) == (1 if conf["times"] and hours == 2 else 0)
    assert [f["project"] for f in board.filed] == (["Upkeep"] if conf["times"] else [])


def test_the_default_pack_files_on_2_times_in_14_days(pol):
    assert (pol.repeats["times"], pol.repeats["days"], pol.repeats["update_h"], pol.repeats["min_open_min"]) == (
        2, 14, 24, 30)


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
    res = watch.run_once(pol, led, board, None, start=NOW, now=later)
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
                                                     ("", 194, 278, "", False), ("", 590, None, "", False)])
    assert repeats.run(board, pol, led, last, True) == []
    [req] = board.filed
    assert req["title"] == "A finding keeps coming back: slow_pass, 3 times in 14 days"
    counted, left = req["description"].split("Left out, as something cleared it on its own:")
    assert counted.count("the kind as a whole") == 3 and "still open" in counted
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
        ("board:WX-53", 1054, None, stray, False), ("board:WX-72", 1054, None, rel, False),
        ("board:WX-73", 1109, None, rel, False)])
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
    play(pol, led, monkeypatch, KIND, [(RUN_A, 0, None, "", False), (RUN_B, 60, None, "", False)])
    repeats.run(board, pol, led, NOW + timedelta(hours=1), True)
    assert [f["status"] for f in board.filed] == ["backlog"]
    own = dataclasses.replace(pol, board_status={**{k: v for k, v in pol.board_status.items() if k != "backlog"},
                                                 "waiting": "backlog", "backlog": "backlog"})
    led, board = SQLiteLedger(), Filing()
    play(pol, led, monkeypatch, KIND, [(RUN_A, 0, None, "", False), (RUN_B, 60, None, "", False)])
    repeats.run(board, own, led, NOW + timedelta(hours=1), True)
    assert [f["status"] for f in board.filed] == ["waiting"]
