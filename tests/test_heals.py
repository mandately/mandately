"""The heal table and its runner (STK-4540, core.heals): heals.yml's `when / then` rows, each reading one kind of finding
the watch keeps (core.health `keep`) and taking one action of the registry, run through the reactions executor
(core.reactions, `finding.open`) with its `once` and `max`, the finding moving to `healing`, then `verifying`.

On a made team: the default pack's rules and register, a board in memory, and finding rows put on the ledger as the
watch's pass keeps them; the last case runs the default pack's own row through the watch's passes, from the finding
to its heal and its clearing. Every name and time here is made up for the test."""
from __future__ import annotations

import json
import re
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest

from mandately.core import engine, health, heals, minter, needs_you, policy, reactions, schema, steps, watch
from mandately.core.events import Actor
from mandately.core.ledger import Row, SQLiteLedger, Transition
from test_afterlift import CONDUCTOR, REG, Wakes
from test_intake import AGENT, ANN, T0, ev, filed, mins
from test_intake import rules as intake_rules

CONTROL = "WX-9"
ROWS = """heals:
  wait: {when: [finding_open, finding is cracks], then: clear wait, why: a stale wait}
  own: {when: [finding_open, finding is strays], then: after own, why: a wait on its own item}
  ask: {when: [finding_open, finding is repeated_asks], then: close ask, why: an answered ask's issue}
  step: {when: [finding_open, finding is unposted_asks], then: cancel step, why: a step whose reason ended}
  miss: {when: [finding_open, finding is held_admissions], then: look again, why: a cached miss}
  check: {when: [finding_open, finding is main], then: rerun check, why: a check to run again}
  late: {when: [finding_open, finding is late, not paused], then: wake Conductor, why: late work,
         text: "{issue} is {kind} since {since}: heal {attempt} of {max}.", escalate: [owner]}
"""


class Healing(Wakes):
    """test_afterlift.py's board, which starts runs and knows the Conductor, and also sets metadata and closes issues."""
    capabilities = Wakes.capabilities | frozenset({"issues"})

    def __init__(self, events=(), refuse: int = 0) -> None:
        super().__init__(list(events))
        self.meta: list[tuple[str, dict]] = []
        self.closed: list[tuple[str, str | None]] = []
        self.refusals = refuse

    def set_metadata(self, ref, metadata):
        if self.refusals:
            self.refusals -= 1
            raise RuntimeError("503 from the board")
        self.meta.append((ref, dict(metadata)))

    def close_issue(self, ref, status=None):
        self.closed.append((ref, status))
        return True

    def statuses(self):
        return [{"key": "todo", "category": "todo"}, {"key": "done", "category": "done"},
                {"key": "cancelled", "category": "cancelled"}]


def team(tmp_path: Path, text: str | None = ROWS) -> policy.PolicySet:
    """The default pack, with `text` as the team's own heals.yml."""
    intake_rules(tmp_path, "default")
    d = tmp_path / ".mandately-default"
    (d / "people.yml").write_text((d / "people.yml").read_text().replace(
        "agents: [agent-claude]", f"agents: [agent-claude, {CONDUCTOR.id}]"))
    if text is not None:
        (d / "heals.yml").write_text(text)
    return policy.load(d)


def ledger() -> SQLiteLedger:
    led = SQLiteLedger()
    led.set_mark(reactions.FIRST, (T0 - timedelta(hours=1)).isoformat())     # the executor ran before these findings
    return led


def issue(led, key: str, kind: str = "request", state: str = "todo", **data) -> Row:
    row = Row(id=f"board:{key}", kind=kind, state=state, opened=T0, updated=T0, data=data)
    led.put(row)
    return row


def found(led, kind: str, subject: str = "", n: float = 0, **facts) -> str:
    """A finding row as core.health `keep` opens it, first seen at minute `n`."""
    rid = health.finding_id(kind, subject)
    led.put(Row(id=rid, kind="finding", state="open", opened=mins(n), updated=mins(n),
                data={"kind": kind, "subject": subject, "since": mins(n).isoformat(), "attempts": 0,
                      **({"facts": facts} if facts else {})}))
    return rid


def heal(pol, led, board, n: float) -> reactions.Result:
    return reactions.run(board, pol, led, REG, mins(n), "wake", control_issue=CONTROL)


def moves(led, rid: str) -> list[tuple]:
    return [(t.from_state, t.to_state, t.rule) for t in led.transitions(rid)]


def test_the_registry_is_the_rules_list_and_the_schema_takes_each_action():
    assert tuple(heals.ACTIONS) == (*policy.HEAL_ACTIONS, "run")
    then = schema.schema("heals.yml")["properties"]["heals"]["items"]["properties"]["then"]["pattern"]
    assert all(re.search(then, a) for a in (*policy.HEAL_ACTIONS, "wake Conductor", "wake holder", "run box_down"))
    assert not re.search(then, "wake") and not re.search(then, "close step") and not re.search(then, "run")


def test_each_action_heals_once_and_moves_its_finding_to_healing_then_verifying(tmp_path):
    pol, led, board = team(tmp_path), ledger(), Healing()
    issue(led, "WX-1", metadata={"waiting_on": "Ann: the copy"})
    issue(led, "WX-2", metadata={"waiting_on": "WX-3 to land", "after": "WX-7"})
    issue(led, "WX-3", parent="WX-2")
    issue(led, "WX-4")
    issue(led, "WX-5", kind="step", state="opened")
    issue(led, "WX-6", metadata={})
    led.put(Row(id="ask:WX-4:1", kind="ask", state="answered", opened=T0, updated=T0, closed=T0, refs=["board:WX-4"],
                data={"child": "WX-40"}))
    issue(led, "WX-40")
    led.put(Row(id="git:wexby/api#31", kind="land", state="open", opened=T0, updated=T0,
                data={"issue": "WX-6", "head_sha": "a" * 40}))
    led.set_mark("board-read:WX-6", T0.isoformat())
    issue(led, "WX-8")
    rids = [found(led, "cracks", "board:WX-1"), found(led, "strays", "board:WX-2"),
            found(led, "repeated_asks", "ask:WX-4:1"), found(led, "unposted_asks", "board:WX-5"),
            found(led, "held_admissions", "board:WX-6"), found(led, "main", "git:wexby/api#31"),
            found(led, "late", "board:WX-8")]
    res = heal(pol, led, board, 1)
    assert res.done == {"finding.open": 7} and not res.failed
    assert board.meta == [("WX-1", {"waiting_on": ""}), ("WX-2", {"after": "WX-7, WX-3", "waiting_on": ""})]
    assert board.closed == [("WX-40", None), ("WX-5", "cancelled")]
    assert "board-read:WX-6" not in led.marks("board-read:")
    assert json.loads(led.marks(minter.AGAIN)[f"{minter.AGAIN}wexby/api#31"]) == \
        {"sha": "a" * 40, "fix": "heal.main", "at": mins(1).isoformat()}
    assert board.woken == [("WX-8", CONDUCTOR.id, "WX-8 is late since 09:00 UTC on 16 November: heal 1 of 1.")]
    for rid in rids:
        row = led.get(rid)
        assert (row.state, row.data["attempts"], row.data["verify_at"]) == ("verifying", 1, mins(1).isoformat())
        assert moves(led, rid) == [("open", "healing", heals.HEALING), ("healing", "verifying", heals.VERIFYING)]
    assert led.get(rids[-1]).data["escalate"] == ["owner"] and led.get(rids[0]).data["heal"] == "wait"
    said = [t.reason for t in led.transitions(rids[0])]
    assert said[0] == "Took WX-1's `waiting_on` mark off: Ann: the copy"
    assert heal(pol, led, board, 2).done == {}                   # once: a second pass heals nothing again
    assert len(board.meta) == 2 and len(board.woken) == 1


def test_an_action_with_nothing_to_do_says_so_and_counts_as_its_heal(tmp_path):
    pol, led, board = team(tmp_path), ledger(), Healing()
    issue(led, "WX-1", metadata={})
    rid = found(led, "cracks", "board:WX-1")
    assert heal(pol, led, board, 1).done == {"finding.open": 1}
    assert board.meta == [] and led.get(rid).state == "verifying"
    assert list(led.transitions(rid))[0].reason == "WX-1 has no `waiting_on` mark, so there is no wait to clear."


def test_a_write_the_board_refused_records_nothing_and_is_tried_again(tmp_path):
    pol, led, board = team(tmp_path), ledger(), Healing(refuse=1)
    issue(led, "WX-1", metadata={"waiting_on": "Ann: the copy"})
    rid = found(led, "cracks", "board:WX-1")
    res = heal(pol, led, board, 1)
    assert res.done == {} and res.failed == {"finding.open": ["WX-1: 503 from the board"]}
    assert led.get(rid).state == "open" and moves(led, rid) == []
    assert heal(pol, led, board, 2).done == {"finding.open": 1} and board.meta == [("WX-1", {"waiting_on": ""})]


def test_max_heals_again_from_verify_at_and_no_more(tmp_path):
    rows = ("heals:\n  late: {when: [finding_open, finding is late], then: wake Conductor, why: late work, max: 2,\n"
            "         verify_min: 30, after_min: 5}\n")
    pol, led, board = team(tmp_path, rows), ledger(), Healing()
    issue(led, "WX-8")
    rid = found(led, "late", "board:WX-8")
    assert heal(pol, led, board, 3).done == {}                   # `after_min` past the finding's first sight
    assert heal(pol, led, board, 5).done == {"finding.open": 1}
    assert heal(pol, led, board, 20).done == {}                  # verifying until 30 minutes after the heal
    assert heal(pol, led, board, 35).done == {"finding.open": 1}
    assert heal(pol, led, board, 90).done == {}                  # its `max` of 2: it waits for what comes after
    assert [w[0] for w in board.woken] == ["WX-8", "WX-8"]
    row = led.get(rid)
    assert (row.state, row.data["attempts"], row.data["verify_at"]) == ("verifying", 2, mins(65).isoformat())
    assert [t.event for t in led.transitions(rid) if t.rule == heals.HEALING] == \
        [f"{rid}@{mins(0).isoformat()}#heal.late", f"{rid}@{mins(0).isoformat()}#heal.late#2"]


def test_a_new_spell_heals_anew(tmp_path):
    rows = "heals:\n  late: {when: [finding_open, finding is late], then: wake Conductor, why: late work}\n"
    pol, led, board = team(tmp_path, rows), ledger(), Healing()
    issue(led, "WX-8")
    rid = found(led, "late", "board:WX-8")
    heal(pol, led, board, 1)
    row = led.get(rid)
    row.state, row.closed, row.outcome = "resolved", mins(2), "resolved"     # as `keep` resolves it
    led.put(row)
    found(led, "late", "board:WX-8", 60)                                       # and opens it again, an hour on
    assert heal(pol, led, board, 61).done == {"finding.open": 1} and len(board.woken) == 2


def test_a_team_row_replaces_the_default_packs_of_its_name_and_off_takes_it_out(tmp_path):
    pack = policy.load(policy.DEFAULT_PACK)
    assert [r.key for r in pack.heals] == ["heals.dated_after", "heals.slots", "heals.blocked_unasked", "heals.late",
                                           "heals.cracks", "heals.stuck", "heals.machine_held", "heals.unclear", "heals.unclear_host",
                                           "heals.failed_steps", "heals.unstarted", "heals.repeated_asks",
                                           "heals.idle_with_work", "heals.idle_wake", "heals.own_item_waits", "heals.stale_waits",
                                           "heals.dated_waits", "heals.dated_wait_days", "heals.finished_open", "heals.idle_wakes", "heals.ask_issues",
                                           "heals.stale_asks", "heals.held_admissions", "heals.asked_again",
                                           "heals.freed_waits", "heals.agents_differ", "heals.unpushed_lands",
                                           "heals.refused", "heals.moves", "heals.counts", "heals.other_kinds"]
    rows = ("heals:\n  dated_after: {when: [finding_open, finding is dated_after], then: wake Conductor,\n"
            "                why: a date in an after, text: \"{issue} names a date in its after.\"}\n"
            "  slots: {off: true}\n")
    pol, led, board = team(tmp_path, rows), ledger(), Healing()
    assert [(r.key, r.heal) for r in pol.heals][:2] == [("heals.dated_after", "wake"), ("heals.blocked_unasked", "wake")]
    issue(led, "WX-1", metadata={"after": "WX-2, 2026-12-20"})
    found(led, "dated_after", "board:WX-1")
    assert heal(pol, led, board, 1).done == {"finding.open": 1}
    assert board.meta == [] and board.woken == [("WX-1", CONDUCTOR.id, "WX-1 names a date in its after.")]


def test_a_wake_about_a_finding_with_no_issue_goes_to_the_control_issue_else_nobody(tmp_path):
    rows = "heals:\n  watch: {when: [finding_open, finding is watch], then: wake Conductor, why: the watch is late}\n"
    pol, led, board = team(tmp_path, rows), ledger(), Healing()
    issue(led, CONTROL)
    rid = found(led, "watch")
    assert heal(pol, led, board, 1).done == {"finding.open": 1}
    assert board.woken == [(CONTROL, CONDUCTOR.id, "The watch finds watch on watch: the watch is late.")]
    led2 = ledger()
    rid = found(led2, "watch")
    assert reactions.run(board, pol, led2, REG, mins(1), "wake").done == {"finding.open": 1}
    assert len(board.woken) == 1 and led2.get(rid).state == "verifying"
    assert "nobody is woken" in list(led2.transitions(rid))[0].reason


@pytest.mark.parametrize("row, says", [
    ("{when: [finding_open, finding is weather], then: clear wait, why: x}", "`weather` is no kind of finding"),
    ("{when: [finding_open, not paused], then: clear wait, why: x}", "names the kind of finding it reads"),
    ("{when: [finding is late, finding_open], then: clear wait, why: x}", "a heal's first term is finding_open"),
    ("{when: [finding_open, finding is late], then: clear wait, why: x, text: hello}", "text is what a wake says"),
    ("{when: [finding_open, finding is late], then: wake Conductor, why: x, text: \"{who}\"}", "{who} is not one of"),
    ("{when: [finding_open, finding is late], then: wake Conductor, why: x, text: \"{holds}\"}", "{holds} is not one of"),
    ("{when: [finding_open, 'finding in [machine_held, late]'], then: wake Conductor, why: x, text: \"{holds}\"}",
     "{holds} is not one of"),
    ("{when: [finding_open, finding is late], then: close step, why: x}", "is no heal"),
    ("{when: [finding_open, finding is late], then: clear wait}", "a heal is a row"),
])
def test_a_row_the_rules_cannot_read_is_refused_naming_it(tmp_path, row, says):
    with pytest.raises(policy.PolicyError, match=re.escape(says)):
        team(tmp_path, f"heals:\n  bad: {row}\n")


def test_a_made_team_with_the_default_pack_alone_heals_a_date_in_an_after_by_rule(tmp_path):
    """The default pack's `dated_after` row, through the watch's passes: the pass that first finds the date opens the
    finding, the next heals it (the start date set, the date out of the after) and verifies it, and the pass after the
    board's own edit came back finds it no more and resolves it."""
    pol = team(tmp_path, None)
    board = Healing([filed("WX-1", 0, "WX-1:f", metadata={"after": "WX-2, 2026-12-20"}, assignee=AGENT.id,
                           assignee_type="agent"), filed("WX-2", 0, "WX-2:f")])
    led = SQLiteLedger()
    run = lambda n, first=False: watch.run_once(pol, led, board, start=T0 - timedelta(minutes=5) if first else None,  # noqa: E731
                                                now=mins(n), roles=REG, control_issue=CONTROL)
    run(1, True)
    rid = health.finding_id("dated_after", "board:WX-1")
    assert led.get(rid).state == "open" and board.meta == []
    run(2)
    assert board.meta == [("WX-1", {"after": "WX-2", "start_date": "2026-12-20"})]
    assert led.get(rid).state == "verifying"
    board.said(ev("issue.edited", 2.5, "WX-1", "WX-1:e", Actor(ANN, "Ann"), action="metadata_updated",
                  metadata={"after": "WX-2", "start_date": "2026-12-20"}))
    run(3)
    assert led.get(rid).state == "resolved"
    assert [to for _, to, _ in moves(led, rid)] == ["open", "healing", "verifying", "resolved"]
    assert list(led.transitions(rid))[1].reason == ("Moved 2026-12-20 from WX-1's `after` to its `start_date`, 2026-12-20: "
                                              "it waits for that day.")


@pytest.mark.parametrize("words, cleared", [
    ("Waits on a date: the Builder's seat hit its weekly limit (resets 10 Dec 00:00 UTC), and the owner's ok on the "
     "frames (WX-2) stands", False),
    ("WX-2 (the frames)", True)])
def test_stk_5060_clear_wait_leaves_a_wait_with_a_reason_of_its_own_and_clears_one_on_closed_issues(tmp_path, words,
                                                                                                    cleared):
    """The default pack's `stale_waits` row, through the watch's passes. STK-4821's wait of 2026-12-06, the names made
    up, cites a closed issue as evidence and waits for a day written in prose: no finding, and its words stay. A wait
    on that closed issue alone is found, and the next pass takes it off. The first is a wait on its day written in
    prose, which the `dated_waits` row opens with that day (STK-5145)."""
    pol = team(tmp_path, None)
    board = Healing([filed("WX-1", 0, "WX-1:f", metadata={"waiting_on": words}), filed("WX-2", 0, "WX-2:f"),
                     ev("issue.status", 0.5, "WX-2", "WX-2:c", to="done")])
    led = SQLiteLedger()
    run = lambda n, first=False: watch.run_once(pol, led, board, start=T0 - timedelta(minutes=5) if first else None,  # noqa: E731
                                                now=mins(n), roles=REG, control_issue=CONTROL)
    run(1, True)
    run(2)
    rid = health.finding_id("stale_waits", "board:WX-1")
    assert led.get("board:WX-2").closed is not None
    if cleared:
        assert led.get(rid).state == "verifying" and board.meta == [("WX-1", {"waiting_on": ""})]
    else:                                       # not stale; its day opens it, by the `dated_waits` row (STK-5145)
        assert led.get(rid) is None and board.meta == [("WX-1", {"waiting_on": f"2026-12-10: {words}"})]


def test_stk_5191_host_work_a_session_left_goes_back_to_its_person_and_other_work_wakes_the_conductor(tmp_path):
    """The default pack's two `unclear` rows (STK-5191). Host-session work a session took and left (STK-3187, STK-2618)
    is put back on the owner's Inbox as host work nobody took, as the control plane's needs-you list kept it; the
    Conductor can move neither a session's work nor a person's. A request nobody moves still wakes the Conductor."""
    pol, led, board = team(tmp_path, None), ledger(), Healing()
    issue(led, "WX-1", route={"kind": "host", "start": "take"})
    led.record(Transition("board:WX-1", T0, "todo", ANN, "person", event="WX-1:take", rule=engine.TAKEN,
                          verdict="proceed"))
    issue(led, "WX-2", route={"kind": "request", "start": "alone"})
    lacks = "Nobody holds it, and nothing gives it out; it names nothing it waits on."
    host = found(led, "unclear", "board:WX-1", lacks="A host session took it, and nobody holds it now.")
    other = found(led, "unclear", "board:WX-2", lacks=lacks)
    owner = next(iter(pol.owner))
    assert needs_you.taken("board:WX-1", pol, led) and needs_you.hosts(pol, led, owner) == []
    heal(pol, led, board, 30)
    assert board.woken == [] and led.get(host).state == "open"          # an hour after it was first seen
    heal(pol, led, board, 61)
    assert board.woken == [("WX-2", CONDUCTOR.id, f"WX-2 is open with nobody to move it, as the watch has found since "
                            f"09:00 UTC on 16 November. {lacks} Record what it waits on with your `note`'s "
                            "`waits_on`, naming a day, an issue or a person. Or move it on, or close it.")]
    assert led.get(host).state == "verifying" and led.get(other).state == "verifying"
    assert healed_said(led, host) == ("Put WX-1 back on the owner's Inbox as host work to take again: the session "
                                      "that took it left it.")
    assert not needs_you.taken("board:WX-1", pol, led)
    assert [n["issue"] for n in needs_you.hosts(pol, led, owner)] == ["WX-1"]
    led.record(Transition("board:WX-1", mins(90), "todo", ANN, "person", event="WX-1:take2", rule=engine.TAKEN,
                          verdict="proceed"))                            # a session takes it again
    assert needs_you.taken("board:WX-1", pol, led) and needs_you.hosts(pol, led, owner) == []


def dated_wait(tmp_path, words: str):
    """A team on the default pack alone with one request whose person's wait is `words`, and its watch's passes."""
    pol = team(tmp_path, None)
    board = Healing([filed("WX-1", 0, "WX-1:f", metadata={"waiting_on": words})])
    led = SQLiteLedger()
    run = lambda n, first=False: watch.run_once(pol, led, board, start=T0 - timedelta(minutes=5) if first else None,  # noqa: E731
                                                now=mins(n), roles=REG, control_issue=CONTROL)
    return board, led, run, health.finding_id("dated_waits", "board:WX-1")


def healed_said(led, rid: str) -> str:
    """What the finding's first heal said it did."""
    return next(t.reason for t in led.transitions(rid) if t.rule == heals.HEALING)


def test_stk_5145_a_seat_limit_written_in_prose_is_opened_with_its_day_by_rule(tmp_path):
    """The default pack's `dated_waits` row, through the watch's passes. STK-5027's and STK-4818's waits of 2026-12-06,
    the names made up: an agent's seat hit its weekly limit, which resets on a day written in prose. `set date` opens
    the wait with that day, and the pass after the board's edit came back finds it no more."""
    words = "The Builder's seat hit its weekly limit (\"resets Dec 10, 12am UTC\"); it resumes after the reset, 10 Dec 00:00 UTC."
    board, led, run, rid = dated_wait(tmp_path, words)
    run(1, True)
    assert led.get(rid).state == "open" and led.get(rid).data["facts"] == {"dates": "2026-12-10"}
    run(2)
    assert board.meta == [("WX-1", {"waiting_on": f"2026-12-10: {words}"})]
    assert healed_said(led, rid) == ("Opened WX-1's `waiting_on` mark with the day it names, "
                                                     "2026-12-10: it waits for that day.")
    board.said(ev("issue.edited", 2.5, "WX-1", "WX-1:e", Actor(ANN, "Ann"), action="metadata_updated",
                  metadata={"waiting_on": f"2026-12-10: {words}"}))
    run(3)
    assert led.get(rid).state == "resolved"
    assert [to for _, to, _ in moves(led, rid)] == ["open", "healing", "verifying", "resolved"]
    run(40)
    assert led.get(rid).state == "resolved" and len(board.meta) == 1
    assert not [w for w in board.woken if w[1] == CONDUCTOR.id]


def test_stk_5145_a_wait_with_two_days_to_come_wakes_the_conductor_once_and_stays_as_written(tmp_path):
    """A wait that names two days still to come: `set date` picks none and says so, and half an hour on the next row
    wakes the Conductor once on its issue, naming both days. Its words are never rewritten."""
    words = "the read of the window, open from 10 Dec to 14 Dec"
    board, led, run, rid = dated_wait(tmp_path, words)
    run(1, True)
    run(2)
    assert board.meta == [] and led.get(rid).state == "verifying"
    assert healed_said(led, rid) == ("WX-1's `waiting_on` mark names 2 days still to come, 2026-12-10 "
                                                     "and 2026-12-14. It stays as it is, as Mandately picks no day.")
    run(20)
    assert not [w for w in board.woken if w[1] == CONDUCTOR.id]     # under half an hour
    run(33)
    run(50)
    told = [w for w in board.woken if w[1] == CONDUCTOR.id]
    assert told == [("WX-1", CONDUCTOR.id, "WX-1's wait on a person names 2026-12-10 and 2026-12-14, still to come, "
                     f"and no open work holds it, as the watch has found since {mins(1):%H:%M} UTC on 16 November. "
                     "Mandately picks no day for it. If it waits for a day, open the wait with that day, as "
                     "2026-12-10: and its words. If it waits on a person, take the days out of its words.")]
    assert board.meta == [] and led.get(rid).data["heal"] == "dated_wait_days"


def test_a_slot_held_idle_wakes_the_conductor_once_a_spell_though_its_runs_come_and_go(tmp_path):
    """STK-4887: STK-4865 held its slot with no run, and the default pack's `slots` row woke the Conductor at 12:58Z,
    13:02Z and about 13:04Z, each a few minutes after its run on it ended: the run left the request out of `slots`, so
    the pass resolved the finding, and the next opened a new spell that the row healed at once. A run on the work of a
    finding a heal acted on keeps its spell instead, and the heal is verified once no run goes on it: one wake, not one
    per run."""
    pol, led, board = team(tmp_path, None), ledger(), Healing()
    pol.selection = {"params": {"slot_limit_h": 6}}
    issue(led, "WX-30", state="in_progress", admission={"verdict": "admit", "at": mins(-8 * 60).isoformat()})
    issue(led, "WX-31", state="merged", parent="WX-30")
    rid = health.finding_id("slots", "board:WX-30")

    def watch_pass(n: float) -> None:           # as core.watch `run_once` keeps, verifies and heals
        health.keep(pol, led, mins(n))
        heals.verify(pol, led, None, mins(n), board)
        heal(pol, led, board, n)

    def conductor(n: int, start: float, end: float | None) -> None:
        led.put(Row(id=f"board:WX-30/runs/r{n}", kind="run", state="started" if end is None else "done",
                    opened=mins(start), updated=mins(end or start), closed=None if end is None else mins(end),
                    data={"request": "WX-30"}))

    watch_pass(0)
    assert [w[:2] for w in board.woken] == [("WX-30", CONDUCTOR.id)]
    for n, (start, end) in enumerate(((1, 3), (5, 7)), 1):     # the Conductor's runs on the wake, each ending
        conductor(n, start, None)
        watch_pass(start + 1)
        conductor(n, start, end)
        watch_pass(end + 1)
    row = led.get(rid)
    assert len(board.woken) == 1 and (row.state, row.data["spell"]) == ("verifying", 1)
    assert [to for _, to, _ in moves(led, rid)] == ["open", "healing", "verifying"]
    conductor(3, 58, None)                      # a run that goes past `verify_at`: verified once it ends
    watch_pass(62)
    assert led.get(rid).state == "verifying" and len(board.woken) == 1
    conductor(3, 58, 64)
    watch_pass(65)
    row = led.get(rid)                          # the row's one heal did not hold: on to the doctor, the same spell
    assert (row.state, row.data["spell"], "run_on" in row.data) == ("escalated", 1, False)
    assert [w[:2] for w in board.woken if w[1] == CONDUCTOR.id] == [("WX-30", CONDUCTOR.id)]


def test_stk_4936_work_no_person_moves_wakes_the_conductor_once_naming_what_holds_its_close(tmp_path):
    """STK-4746 waited on its `## Watch` list for 11 hours, and the slot note that woke the Conductor said only "move it
    on". The default pack's `machine_held` row wakes the Conductor on the work, once a spell, with what holds its
    close: the finding's facts (core.health `_machine_held`), which a row's `text` may name for that kind alone."""
    pol, led, board = team(tmp_path, None), ledger(), Healing()
    issue(led, "WX-40", state="built", held=["exit_check"])     # as the close records what holds it (core.closing)
    lacks = "its follow ups phase lacks it: Its close note lists what to watch under a `## Watch` heading"
    rid = found(led, "machine_held", "board:WX-40", work="WX-40", state="built",
                holds=f"Its close waits on this: {lacks}.")
    assert heal(pol, led, board, 1).done == {"finding.open": 1}
    assert board.woken == [("WX-40", CONDUCTOR.id, "WX-40 has stood still in `built`, and no person's Inbox lists it, "
                                                   "as the watch has found since 09:00 UTC on 16 November. Its close "
                                                   f"waits on this: {lacks}. Do what it names, or record what it "
                                                   "waits on with your `note`'s `waits_on`.")]
    assert led.get(rid).state == "verifying"
    assert heal(pol, led, board, 30).done == {} and len(board.woken) == 1     # once, until its verify_min


def test_stk_4936_work_that_has_not_landed_is_left_to_its_states_own_rules(tmp_path):
    """The `machine_held` finding also names work in review whose change has not merged: there its state's own limits
    and rules (a stall's wake, a stray file told to its builder, a review) wake whoever moves it, and a second wake
    would say that no rule names what holds it. The default pack's row reads only work whose close something holds
    (`held in [...]`), so it wakes nobody about such work."""
    pol, led, board = team(tmp_path, None), ledger(), Healing()
    issue(led, "WX-41", state="built")
    found(led, "machine_held", "board:WX-41", work="WX-41", state="built", holds="No rule names what holds it.")
    assert heal(pol, led, board, 1).done == {} and board.woken == []


def test_stk_5512_landed_work_held_only_by_its_consents_action_wakes_the_conductor_to_file_the_step(tmp_path):
    """Work whose consent names an action stays open after its merge until a person's step carries it out (core.closing
    `_action`). Nobody can close it and no person is asked, so the default pack's `machine_held` row names `action` in
    its `held in [...]`, and the Conductor is woken to file that step: the class STK-5240 removed (STK-5512)."""
    pol, led, board = team(tmp_path, None), ledger(), Healing()
    issue(led, "WX-43", state="built", held=["action"])         # as the close records what holds it (core.closing)
    line = "its consent names an action, publish 1.2.0, and no person's step that carries it out is done"
    rid = found(led, "machine_held", "board:WX-43", work="WX-43", state="built", holds=f"Its close waits on this: {line}.")
    assert heal(pol, led, board, 1).done == {"finding.open": 1}
    assert [(w[0], w[1]) for w in board.woken] == [("WX-43", CONDUCTOR.id)] and line in board.woken[0][2]
    assert led.get(rid).state == "verifying"


def test_stk_5124_a_read_in_review_nobody_passed_wakes_the_conductor_once_to_pass_it_or_send_it_back(tmp_path):
    """STK-5010 and STK-5121 (2026-12-07): reads in review that no change names, which nothing closed and no heal
    acted on ("Heals tried: 0"). The finding holds `unpassed` in its own facts (core.health `_machine_held`), as no merge
    wrote what holds the work's close, and the default pack's `machine_held` row reads it there."""
    pol, led, board = team(tmp_path, None), ledger(), Healing()
    issue(led, "WX-42", state="built")
    holds = (f"Its close waits on this: {health.NO_PASS}.")
    rid = found(led, "machine_held", "board:WX-42", work="WX-42", state="built", holds=holds, held=[health.UNPASSED])
    assert heal(pol, led, board, 1).done == {"finding.open": 1}
    assert board.woken == [("WX-42", CONDUCTOR.id, "WX-42 has stood still in `built`, and no person's Inbox lists it, "
                                                   "as the watch has found since 09:00 UTC on 16 November. Its close "
                                                   "waits on this: no change names it, and no review passed it with "
                                                   "nothing to land: pass it with nothing to land, or send it back. Do "
                                                   "what it names, or record what it waits on with your "
                                                   "`note`'s `waits_on`.")]
    assert led.get(rid).state == "verifying"
    assert heal(pol, led, board, 30).done == {} and len(board.woken) == 1     # once, until its verify_min


def test_stk_5081_a_finding_kept_before_its_kind_gave_a_fact_its_text_names_still_wakes_and_the_pass_finishes(tmp_path):
    """The `holds` fact of `finished_open` came with mandately#675; a finding row kept before it holds no facts. The
    default pack's row names `{holds}`, and its wake read that with `format_map`: a KeyError in the wake phase, which
    comes before core.health `keep` writes the fact, so every pass stopped there while such a row stood open (STK-3670,
    STK-4538 and STK-4782 in the 2026-12-06 export). The wake goes out on the finding and the row's `why`, saying which
    fact is not kept yet, never a raw `{holds}`; a row that keeps the fact is told the row's own text."""
    pol, board = team(tmp_path, None), Healing()
    led = SQLiteLedger()
    run = lambda n, first=False: watch.run_once(pol, led, board, start=T0 - timedelta(minutes=5) if first else None,  # noqa: E731
                                                now=mins(n), roles=REG, control_issue=CONTROL)
    run(1, True)
    issue(led, "WX-50")
    rid = found(led, "finished_open", "board:WX-50", 1.5)          # as `keep` kept it before the fact: no `facts`
    run(2)                                                          # the pass finishes: no KeyError stops its wake phase
    assert board.woken == [
        ("WX-50", CONDUCTOR.id, "The watch finds finished_open on WX-50: every item of a released request closed, and "
                                "something still holds its close. The watch has not kept its `holds` on this finding "
                                "yet, so this wake cannot name it; the watch keeps it while it finds this.")]
    assert [to for _, to, _ in moves(led, rid)][:3] == ["healing", "verifying", "resolved"]   # found no more: resolved
    led, board = ledger(), Healing()
    issue(led, "WX-51")
    found(led, "finished_open", "board:WX-51", holds="Its close waits on this: a person's step.")
    assert heal(pol, led, board, 1).done == {"finding.open": 1}
    assert board.woken == [("WX-51", CONDUCTOR.id, "WX-51's items are all closed, and the watch has found its close "
                                                   "held since 09:00 UTC on 16 November. Its close waits on this: a "
                                                   "person's step. Do what it names, or record what it waits on with your "
                                                   "`note`'s `waits_on`.")]


def blocked_after_an_answered_ask(tmp_path):
    """STK-4762, STK-4864 and STK-4677 (STK-4929): the builder set its item `blocked` and asked the Conductor with
    `to`, and the Conductor answered within minutes. The answer closed the ask and left the item waiting on a re-run
    or another issue, and nothing moved it out of `blocked`."""
    pol, led, board = team(tmp_path, None), ledger(), Healing()
    issue(led, "WX-40", state="blocked", assignee=AGENT.id, assignee_type="agent")
    issue(led, "WX-41")
    led.record(Transition("board:WX-40", mins(0), "blocked", AGENT.id, "agent", from_state="built", event="e-blocked"))
    led.put(Row(id="board:WX-40/asks/e1", kind="ask", state="answered", opened=mins(-1), updated=mins(1),
                closed=mins(1), refs=["board:WX-40"], data={"needs": "decide", "to": CONDUCTOR.id}))

    def watch_pass(n: float) -> None:           # as core.watch `run_once` keeps, verifies and heals
        health.keep(pol, led, mins(n))
        heals.verify(pol, led, None, mins(n), board)
        heal(pol, led, board, n)

    return pol, led, board, watch_pass, health.finding_id("blocked_unasked", "board:WX-40")


def test_blocked_work_whose_to_ask_was_answered_wakes_its_assignee_once_and_clears_once_it_moves(tmp_path):
    pol, led, board, watch_pass, rid = blocked_after_an_answered_ask(tmp_path)
    watch_pass(60)
    assert led.get(rid) is None and board.woken == []           # under 2 hours blocked
    watch_pass(121)
    assert board.woken == [("WX-40", AGENT.id, f"WX-40 is blocked with no open ask, as the watch has found since "
                                               f"{mins(121):%H:%M} UTC on 16 November. If a person must decide, "
                                               "ask them with `ask`. If it waits on another issue, set that issue in "
                                               "its `after` and move it out of blocked: that issue's close wakes it. "
                                               "Otherwise move it on.")]
    assert led.get(rid).state == "verifying"
    watch_pass(150)
    assert len(board.woken) == 1                                # one wake while it verifies
    issue(led, "WX-40", state="todo", assignee=AGENT.id, assignee_type="agent", metadata={"after": "WX-41"})
    watch_pass(151)                                             # the agent set its `after` and moved it to todo
    assert led.get(rid).state == "resolved" and len(board.woken) == 1
    assert [to for _, to, _ in moves(led, rid)] == ["open", "healing", "verifying", "resolved"]


def test_blocked_work_still_unasked_an_hour_after_its_heal_goes_to_the_doctor(tmp_path):
    pol, led, board, watch_pass, rid = blocked_after_an_answered_ask(tmp_path)
    watch_pass(121)
    watch_pass(170)
    assert led.get(rid).state == "verifying"
    watch_pass(182)                                             # `verify_min` 60 on, and the row's `max` of 1 spent
    row = led.get(rid)
    assert row.state == "escalated" and row.data["escalated"]["rights"] == ["owner"]
    assert [w[1] for w in board.woken] == [AGENT.id]            # the assignee once; no second heal



# --- a step whose run did not work (2026-12-06) ------------------------------------------------------------------------
STK_4984 = ("f=$(mktemp) && { echo '/note counted'; df -P -k /; } > \"$f\" && multica issue comment add WX-50 "
            "--content-file \"$f\" && echo posted-to-WX-50; rm -f \"$f\"")


def failed_step(led, filed_by: str = AGENT.id) -> str:
    """STK-4984's shape: its command exited 0 and its output lacked the expected text, as the runner told the ledger
    (core.steps `ran`), and the watch keeps it as a `failed_steps` finding (core.health `keep`)."""
    led.put(Row(id="board:WX-51", kind="step", state="opened", opened=T0, updated=T0, refs=["board:WX-50"],
                data={"request": "WX-50", "person": ANN, "command": STK_4984, "expected": "posted-to-WX-50",
                      "reply": "done", "filed_by": filed_by}))
    steps.ran(led, "WX-51", ANN, "lap", mins(0), "failed", 0, False)
    return health.finding_id("failed_steps", "board:WX-51")


def test_a_step_whose_run_did_not_work_wakes_the_agent_that_filed_it_with_the_command_and_exit_never_output(tmp_path):
    """The owner's decision of 2026-12-06: the healer owns a failed run. The default pack's `failed_steps` row wakes
    the agent that filed the step (`wake filer`, its `filed_by`) on the step, with the command, the exit and what it
    expected; never the output, which stays on the person's machine, so it says they can run the command to see it.
    An hour on, a finding still there goes to the doctor, then the owner."""
    pol, led, board = team(tmp_path, None), ledger(), Healing()
    rid = failed_step(led)
    issue(led, "WX-50", state="building", assignee=AGENT.id, assignee_type="agent")

    def watch_pass(n: float) -> None:
        health.keep(pol, led, mins(n))
        heals.verify(pol, led, None, mins(n), board)
        heal(pol, led, board, n)
    watch_pass(1)
    assert [(on, who) for on, who, _ in board.woken] == [("WX-51", AGENT.id)]
    said = board.woken[0][2]
    assert said.startswith("WX-51, the step you filed for WX-50, ran on its person's machine and did not work: exit "
                           "code 0, and its output did not contain the expected text. It expected exit code 0 and "
                           "`posted-to-WX-50` in its output. Its command:\n\n```\n" + STK_4984 + "\n```\n\n")
    assert said.split("\n```\n\n", 1)[1].startswith(
        "Its output never leaves its person's machine: they can run the command in their own terminal to see what it "
        "prints. Fix the command, file the step again with the `step` tool, and cancel WX-51 on the board")
    assert "/tmp/tmp" not in said and "```" not in said.split(STK_4984 + "\n```", 1)[1]   # one code block: the command
    assert led.get(rid).state == "verifying"
    watch_pass(30)
    assert len(board.woken) == 1                                # once, until its verify_min
    watch_pass(62)                                              # still there an hour on: to the doctor
    row = led.get(rid)
    assert row.state == "escalated" and row.data["escalated"]["rights"] == ["owner"]


def test_a_failed_step_clears_once_the_agent_files_it_again_and_cancels_the_broken_one(tmp_path):
    pol, led, board = team(tmp_path, None), ledger(), Healing()
    rid = failed_step(led)
    health.keep(pol, led, mins(1))
    heal(pol, led, board, 1)
    step = led.get("board:WX-51")                              # cancelled on the board: closed on the ledger
    step.closed, step.state, step.outcome = mins(20), "cancelled", "cancelled"
    led.put(step)
    steps.expire(led, mins(21))
    assert steps.failures(led) == {}                           # its mark goes with it
    health.keep(pol, led, mins(21))
    assert led.get(rid).state == "resolved" and len(board.woken) == 1


def test_a_step_a_person_filed_wakes_nobody_and_goes_on_to_the_doctor(tmp_path):
    """`wake filer` wakes an agent only: a step a person filed reaches nobody, said on the finding's record, and the
    row's `escalate` takes it on once its `verify_min` passed."""
    pol, led, board = team(tmp_path, None), ledger(), Healing()
    rid = failed_step(led, filed_by=ANN)
    health.keep(pol, led, mins(1))
    heal(pol, led, board, 1)
    assert board.woken == [] and led.get(rid).state == "verifying"
    assert [t.reason for t in led.transitions(rid) if t.to_state == "healing"] == [
        "It was filed by the owner, who is no agent on your board, so nobody is woken."]
    for n in (62, 63):
        health.keep(pol, led, mins(n))
        heals.verify(pol, led, None, mins(n), board)
        heal(pol, led, board, n)
    assert led.get(rid).state == "escalated" and board.woken == []


# --- the doctor's acts for work nothing moves (STK-5255) --------------------------------------------------------------
def test_stk_5143_merged_work_whose_plan_items_all_closed_cancelled_closes_by_rule_with_no_act(tmp_path):
    """STK-5143's plan was itself and STK-5153, cancelled as its duplicate: its own change merged, and no rule closed it
    until a host session did on 2026-12-08. The brief's `close landed` act was for that case until STK-5240 item 1 was
    live; it ships in the same release as this change (core.closing `_Index.gone`: a cancelled item left its plan), so
    the close rule closes such work itself and no act by hand is needed."""
    import test_closing as tc
    d = tmp_path / ".mandately"
    tc.shutil.copytree(tc.PACKS / "default", d)
    (d / "people.yml").write_text(f"owner: [{tc.ANN.id}]\nroles:\n  release: [{tc.ANN.id}]\n  go: [{tc.ANN.id}]\n"
                                  f"  ship: [{tc.ANN.id}]\nagents: [agent-claude, {tc.MANDATELY.id}]\n")
    pol = policy.load(d)

    class Board(tc.Board):
        def close_issue(self, ref, status=None):
            return super().close_issue(ref)
    tl = [tc.ev("issue.created", 0, "r1", "WX-1", status="in_progress", impact="D", title="The export"),
          tc.item(1, "WX-7", "WX-1"), tc.item(2, "WX-8", "WX-1"), tc.plan(3, "WX-1", "WX-1", "WX-7", "WX-8")]
    board, forge, led = Board(tl), tc.Forge(tc.change(42, "WX-1", 10, 20)), SQLiteLedger()
    tc.run(pol, led, board, forge, 5, first=True)
    tl.append(tc.ev("issue.status", 21, "c7", "WX-7", **{"from": "todo", "to": "cancelled"}))
    tc.run(pol, led, board, forge, 30)
    assert board.moved == []                    # WX-8 is still open
    tl.append(tc.ev("issue.status", 31, "c8", "WX-8", **{"from": "todo", "to": "cancelled"}))
    for n in (35, 400):
        tc.run(pol, led, board, forge, n)
    assert board.moved == ["WX-1"]
    assert "close landed" not in heals.ACTIONS and "close landed" not in heals.HAND


def test_stk_5216_drop_above_takes_only_the_work_above_out_of_the_after(tmp_path):
    pol, led, board = team(tmp_path, None), ledger(), Healing()
    issue(led, "WX-1")
    issue(led, "WX-2", parent="WX-1")
    issue(led, "WX-3", parent="WX-2", metadata={"after": "WX-1, WX-2, WX-8, 2026-12-01"})
    issue(led, "WX-4", metadata={"after": "WX-8"})
    x = SimpleNamespace(board=board, policy=pol, ledger=led, now=mins(5))

    def act(key: str) -> str:
        return heals.drop_above(SimpleNamespace(data={"issue": led.get(f"board:{key}"), "subject": f"board:{key}",
                                                      "finding": "stuck", "facts": {}}), x)
    assert act("WX-3") == ("Took WX-1 and WX-2 out of WX-3's `after`: work above it stays open while it is, so it held "
                           "nothing.")
    assert act("WX-4") == "WX-4's `after` names no work above it, so nothing is moved."
    assert board.meta == [("WX-3", {"after": "WX-8, 2026-12-01"})]


@pytest.mark.parametrize("act", [heals.clear_wait, heals.after_own, heals.set_date, heals.put_back, heals.drop_above])
def test_a_heal_on_a_finding_about_no_issue_changes_nothing_and_says_so(act):
    """A finding whose subject is no issue (`work_of` found none): each act on an issue says so and touches nothing."""
    f = SimpleNamespace(data={"issue": None, "subject": "", "finding": "board:WX-1#ci"})
    assert act(f, None) == "WX-1#ci is no issue, so nothing is changed."
