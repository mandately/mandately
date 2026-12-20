"""The one executor of lifecycle.yml's rule rows (STK-3294, core.reactions): "when this fact holds on a row: move, wake,
ask or assign, once". Through `watch.run_once` on test_intake.py's board in memory, with the default pack's rules and
register and the rows written here: WX-1 is a request the agent Claude holds, and the Reviewer reviews it.

Each case is a real one where there is one: the owner's pause of 2026-11-13 that held three expedite send-backs (B),
STK-3229's run that ended once its work was built (C), and the `after` lifts of STK-3251 and STK-3197 (E)."""
from __future__ import annotations

import dataclasses
import re
import sqlite3
from datetime import timedelta
from pathlib import Path

import pytest

from conftest import OWN_RULES, aged, format_4
from mandately.cli import loops as loops_cli
from mandately.core import migrations, policy, reactions, watch
from mandately.core.events import Actor, Event
from mandately.core.ledger import Row, SQLiteLedger, Transition
from mandately.core.policy import Writes
from mandately.evidence import chain
from test_afterlift import CONDUCTOR, REG, Wakes
from test_intake import AGENT, ANN, BO, PACKS, T0, ev, filed, mins
from test_intake import rules as intake_rules
from test_runends import finished, started
from test_sendback import REVIEWER, Moves, changes
from test_plan_dispatch import reg, rules  # noqa: F401 - fixtures, used by name

ROOT = Path(__file__).resolve().parents[1]
LINE = "Ready to release (impact D)"
CONTROL = "WX-9"
ENTERED = "  entered: {on: state.entered, kinds: [request], states: [in_review], wake: Conductor, within_h: 1}\n"
HELD = ("  entered: {on: state.entered, kinds: [request], states: [in_review], wake: Conductor, within_h: 1,\n"
        "            unless: [paused, on_hold, waits_elsewhere, run_going, run_since]}\n")      # as the packs' `built`
WORK = ("  wakes:\n"
        "    failed: {states: [failed], role: Conductor, work: [in_progress]}\n"
        "    empty: {states: [done, cancelled], role: Conductor, after_min: 12, empty: true, work: [in_progress],\n"
        "            unless: [waits_elsewhere, items_open, moved_since]}\n")
PLAIN = ("  wakes:\n"
         "    failed: {states: [failed], role: Conductor}\n"
         "    empty: {states: [done, cancelled], role: Conductor, after_min: 12, empty: true}\n")
MOVED = "  wakes:\n    empty: {states: [done], role: Conductor, after_min: 12, empty: true, unless: [moved_since]}\n"
MAND = Actor("mandately@wexby.example", "Mandately", "person")     # its board account: people.yml lists it as an agent


def pol_with(tmp_path: Path, rows: str = ENTERED, wakes: str = "", changes: bool | None = False, extra: str = "",
             reactions_block: bool = True) -> policy.PolicySet:
    """The default pack with `rows` added to its `reactions:`, `wakes` under `run:`, the request's `changes` row alone
    (`changes`; False: none, None: the pack's own, the request's and the build's) and `extra` at the end; without
    `reactions_block`, the file has no `reactions:` at all."""
    intake_rules(tmp_path, "default")
    d = tmp_path / ".mandately-default"
    text = (d / "lifecycle.yml").read_text()
    if not reactions_block:
        text = text[:text.index("\n# What Mandately does once a fact holds")] + "\n"
    else:
        text = text.replace("\nreactions:\n", "\nreactions:\n" + rows, 1)
    if changes is not None:
        text = re.sub(r"^  changes: .*\n(?:  # {20,}.*\n)?", "", text, flags=re.M)
    if changes:
        text = text.replace("  done: done ", "  changes: in_progress\n  done: done ", 1)
    if wakes:
        anchor = "    run.finished: {ok: done, failed: failed, cancelled: cancelled, timed_out: failed}"
        line = next(ln for ln in text.splitlines() if ln.startswith(anchor))
        text = text.replace(line + "\n", line + "\n" + wakes, 1)
    (d / "lifecycle.yml").write_text(format_4(text + extra))
    (d / "people.yml").write_text((d / "people.yml").read_text().replace(
        "agents: [agent-claude]", f"agents: [agent-claude, agent-review, {MAND.id}]"))    # as `mand init` writes it
    pol = policy.load(d)
    pol.reviewers = pol.release_reviewers = ("agent-review",)
    return pol


def a_pass(pol, led, board, n: float, first: bool = False, writes: Writes | None = None) -> watch.PassResult:
    return watch.run_once(pol, led, board, start=T0 - timedelta(minutes=5) if first else None, now=mins(n),
                          roles=REG, writes=writes, control_issue=CONTROL)


def held(ref: str = "WX-1", n: float = 0, **marks) -> list[Event]:
    """An item filed, released and given to the agent Claude."""
    return [filed(ref, n, f"{ref}:f", LINE, assignee=AGENT.id, assignee_type="agent", **marks),
            ev("issue.comment", n + 0.5, ref, f"{ref}:r", text="release")]


def waited(n: float, ref: str = "WX-1", words: str = "answered WX-9: Ann's copy") -> Event:
    """A wait on `ref` written at `n`, after its release, on an ask its answer ends (core.waits `ended_at`)."""
    return ev("issue.edited", n, ref, f"{ref}:w@{n}", Actor(ANN, "Ann"), action="metadata_updated",
              metadata={"waiting_on": words})


def move(ref: str, n: float, to: str, frm: str, who: Actor = AGENT) -> Event:
    return ev("issue.status", n, ref, f"{ref}:{to}@{n}", who, **{"from": frm, "to": to})


def handed_in(ref: str = "WX-1", n: float = 1, **marks) -> list[Event]:
    """An item Claude holds, started and handed in for review at `n + 1`."""
    return [*held(ref, n - 1, **marks), move(ref, n, "in_progress", "todo"), move(ref, n + 1, "in_review", "in_progress")]


def said(led, ref: str, rule: str) -> list[str]:
    return [t.reason for t in led.transitions(f"board:{ref}") if t.rule == rule]


def control(n: float, word: str) -> Event:
    return ev("issue.comment", n, CONTROL, f"ctl:{word}@{n}", Actor(ANN, "Ann"), text=word)


def test_a_wake_on_work_a_person_holds_wakes_nobody_and_its_record_names_no_email(tmp_path):
    """`wake: assignee` leaves a person's work alone; its record says so in words (STK-3867 review round 1): the owner
    by role, anyone else whose people.yml id is an email as a person, never the address."""
    pol, led = pol_with(tmp_path, rows=ENTERED.replace("wake: Conductor", "wake: assignee")), SQLiteLedger()
    board = Wakes([*held("WX-1"), *held("WX-2")])
    a_pass(pol, led, board, 1, first=True)
    for ref, who in (("WX-1", ANN), ("WX-2", BO)):
        board.said(ev("issue.assigned", 2, ref, f"{ref}:a", Actor(ANN, "Ann"), assignee=who, assignee_type="member"),
                   move(ref, 3, "in_progress", "todo"), move(ref, 4, "in_review", "in_progress"))
    a_pass(pol, led, board, 5)
    assert board.woken == []
    assert said(led, "WX-1", "state.entered") == ["It is assigned to the owner, a person, so nobody is woken."]
    assert said(led, "WX-2", "state.entered") == ["It is assigned to a person, so nobody is woken."]


# --- A. the executor: once, the first run, writes, refusals, an upgrade ------------------------------------------------
def test_an_entry_wakes_once_and_a_second_pass_or_a_restart_wakes_nobody(tmp_path):
    pol, led = pol_with(tmp_path), SQLiteLedger()
    board = Wakes([*held()])
    a_pass(pol, led, board, 1, first=True)
    board.said(move("WX-1", 2, "in_progress", "todo"), move("WX-1", 3, "in_review", "in_progress"))
    res = a_pass(pol, led, board, 4)
    assert board.woken == [("WX-1", CONDUCTOR.id, "WX-1 is in_review: review it.")] and res.woken == 1
    assert said(led, "WX-1", "state.entered") == ["Woke Conductor: WX-1 is in_review: review it."]
    a_pass(pol, led, board, 5)
    restarted = Wakes(list(board.held))
    a_pass(pol, led, restarted, 6)
    assert len(board.woken) == 1 and restarted.woken == []


def test_an_entry_before_the_first_pass_is_recorded_once_and_wakes_nobody(tmp_path):
    pol, led = pol_with(tmp_path), SQLiteLedger()
    board = Wakes(handed_in())
    a_pass(pol, led, board, 3, first=True)
    a_pass(pol, led, board, 4)
    assert board.woken == []
    assert said(led, "WX-1", "state.entered") == [
        "WX-1 entered `in_review` before this rule first ran on this ledger, so it wakes nobody."]


def test_with_writes_off_nothing_is_recorded_and_no_mark_is_kept(tmp_path):
    pol, led = pol_with(tmp_path), SQLiteLedger()
    board = Wakes([*held()])
    a_pass(pol, led, board, 1, first=True, writes=Writes())
    board.said(move("WX-1", 2, "in_progress", "todo"), move("WX-1", 3, "in_review", "in_progress"))
    a_pass(pol, led, board, 4, writes=Writes())
    assert board.woken == [] and said(led, "WX-1", "state.entered") == [] and led.marks(reactions.FIRST) == {}
    a_pass(pol, led, board, 5)                              # its first pass with writes on: the entry came before
    assert board.woken == [] and led.marks(reactions.FIRST) == {reactions.FIRST: mins(5).isoformat()}


def test_a_wake_the_board_refused_is_said_and_tried_again_recording_nothing(tmp_path):
    pol, led = pol_with(tmp_path), SQLiteLedger()
    board = Wakes([*held()], refuse_wake=[True])
    a_pass(pol, led, board, 1, first=True)
    board.said(move("WX-1", 2, "in_progress", "todo"), move("WX-1", 3, "in_review", "in_progress"))
    res = a_pass(pol, led, board, 4)
    assert (res.woken, res.unlifted, said(led, "WX-1", "state.entered")) == (0, ["WX-1: 503 from the board"], [])
    res = a_pass(pol, led, board, 5)
    assert (res.woken, res.unlifted, len(board.woken), len(said(led, "WX-1", "state.entered"))) == (1, [], 1, 1)


def test_max_acts_again_after_its_wait_and_no_more(tmp_path):
    pol = pol_with(tmp_path, rows="  entered: {on: state.entered, kinds: [request], states: [in_review], "
                                  "wake: Conductor, after_min: 10, max: 2}\n")
    led, board = SQLiteLedger(), Wakes([*held()])
    a_pass(pol, led, board, 1, first=True)
    board.said(move("WX-1", 2, "in_progress", "todo"), move("WX-1", 3, "in_review", "in_progress"))
    for n in (4, 12, 13, 24, 40):
        a_pass(pol, led, board, n)
    assert [t.at for t in led.transitions("board:WX-1") if t.rule == "state.entered"] == [mins(13), mins(24)]


def test_an_upgraded_ledger_keeps_the_earliest_old_mark_and_wakes_nobody_twice(tmp_path):
    """The live ledger holds the deleted deciders' marks and their firings: the executor's first pass takes the earliest
    mark, a run they woke for under today's event id wakes nobody again, and a run that ended before every mark wakes
    nobody."""
    pol, led = pol_with(tmp_path, rows="", wakes=PLAIN), SQLiteLedger()
    board = Wakes([*held(), started("WX-1", "t-0", 0.1), finished("WX-1", "t-0", 0.2, "failed", error="old"),
                   started("WX-1", "t-1", 2), finished("WX-1", "t-1", 5, "failed", error="boom")])
    a_pass(pol, led, board, 6, first=True, writes=Writes())         # the history, as an older watch recorded it
    for mark, n in (("runends:first", 1), ("sendback:first", 0.5), ("afterlift:first", 3)):
        led.set_mark(mark, mins(n).isoformat())
    led.record(Transition("board:WX-1/runs/t-1", mins(5.5), "failed", "mandately", "bot", from_state="failed",
                          event="board:WX-1/runs/t-1#wake.failed", verdict="record", rule="run.woken",
                          reason="Woke Conductor: Claude's run t-1 on WX-1 ended `failed`.",
                          data={"reaction": "failed"}))       # as the step to schema 4 fills it (STK-3335)
    a_pass(pol, led, board, 7)
    assert led.marks(reactions.FIRST) == {reactions.FIRST: mins(0.5).isoformat()} and board.woken == []
    assert said(led, "WX-1/runs/t-0", "run.woken") == [
        "Claude's run t-0 ended before this rule first ran on this ledger, so it wakes nobody."]
    assert len(said(led, "WX-1/runs/t-1", "run.woken")) == 1


def test_no_module_but_the_executor_keeps_a_first_run_mark():
    """One first-run mark for every row: a decider of its own, with its own mark, is a row of the executor instead."""
    for p in (ROOT / "src" / "mandately").rglob("*.py"):
        if p.name == "reactions.py":
            continue
        text = p.read_text()
        assert not re.search(r"""["'][a-z_]+:first["']""", text), p
        assert "set_mark(FIRST" not in text, p


def copied(led, path: Path) -> SQLiteLedger:
    """A copy of the ledger `led` at `path`, as it is."""
    dst = sqlite3.connect(str(path))
    led.db.backup(dst)
    dst.close()
    return SQLiteLedger(path)


def test_stk_3335_a_later_act_and_the_rows_name_are_read_from_the_acts_data_and_an_old_ledger_reads_alike(tmp_path):
    """A later act on the same fact (`<fact>#2`) carries the fact's id in its data, and each act the row's name
    (core.reactions FACT, REACTION): `max` counts the later act with its id changed, the row's first run and the loops
    page find the row with every act's id changed, and a ledger recorded before schema 4 reads alike, its data filled
    from the ids (core.migrations `_acts`)."""
    pol = pol_with(tmp_path, rows="  done: {on: state.entered, kinds: [request], states: [done], wake: Conductor}\n"
                                  "  entered: {on: state.entered, kinds: [request], states: [in_review], "
                                  "wake: Conductor, after_min: 10, max: 2}\n")       # two rows of one rule
    led, board = SQLiteLedger(), Wakes([*held()])
    a_pass(pol, led, board, 1, first=True)
    board.said(move("WX-1", 2, "in_progress", "todo"), move("WX-1", 3, "in_review", "in_progress"))
    for n in (4, 13, 24):
        a_pass(pol, led, board, n)
    first, again = [t for t in led.transitions("board:WX-1") if t.rule == "state.entered"]
    assert again.event == f"{first.event}#2"
    assert (first.data, again.data) == ({"reaction": "entered"}, {"reaction": "entered", "fact": first.event})
    [r] = [r for r in pol.reactions if r.key == "reactions.entered"]
    records = loops_cli._records(pol, led)                # each act at the row its data names, not the first row
    assert [x["at"] for x in records["reactions.entered"]] == [mins(24).isoformat(), mins(13).isoformat()]
    assert "reactions.done" not in records

    renamed = copied(led, tmp_path / "renamed.db")      # the later act's id changed: still the second of two
    renamed.db.execute("UPDATE transitions SET event = 'x:' || seq WHERE event = ?", (again.event,))
    renamed.db.commit()
    old = aged(led, tmp_path / "old.db")
    for lg in (renamed, old):
        again_board = Wakes(list(board.held))
        a_pass(pol, lg, again_board, 40)
        assert again_board.woken == [] and len([t for t in lg.transitions("board:WX-1")
                                                if t.rule == "state.entered"]) == 2
    led.db.execute("UPDATE transitions SET event = 'x:' || seq WHERE rule = 'state.entered'")
    led.db.commit()
    for lg in (led, old):
        assert loops_cli._records(pol, lg) == records
        lg.set_mark(reactions.ROWS, "{}")               # as before ROWS: an act of the row on the ledger says it ran
        assert reactions.row_first(r, lg, mins(50), mins(1)) == mins(1)


MERGED = "board:WX-7#merged.wake.120@board:WX-7@merged:git:wexby/api#31"     # core.closing's entry: a change's id last


@pytest.mark.parametrize("rule, row, event, data", [
    ("state.entered", "board:WX-1", "board:WX-1#built.wake.60@multica:e1", {"reaction": "built.wake.60"}),
    ("state.entered", "board:WX-1", "board:WX-1#built.wake.60@multica:e1#2",
     {"reaction": "built.wake.60", "fact": "board:WX-1#built.wake.60@multica:e1"}),
    ("state.entered", "board:WX-7", MERGED, {"reaction": "merged.wake.120"}),      # `#31` is the change's: no later act
    ("state.entered", "board:WX-7", f"{MERGED}#2", {"reaction": "merged.wake.120", "fact": MERGED}),
    ("change.waits", "git:wexby/api#31", "git:wexby/api#31#review@abc:review", {"reaction": "review"}),
    ("run.woken", "board:WX-1/runs/t-1", "board:WX-1/runs/t-1#wake.failed#3",
     {"reaction": "failed", "fact": "board:WX-1/runs/t-1#wake.failed"}),
    ("waits.replied", "board:WX-1", "github:o/r#4:comment:9#wake.reply", {"reaction": "reply"}),
    ("waits.replied", "board:WX-1", "ui:abc#wake.reply#2",          # a reply given on the page: no word's rule, so
     {"reaction": "reply", "fact": "ui:abc#wake.reply"}),          # core.words' keys are not filled (`_page`)
    ("review.sent_back", "board:WX-1", "board:WX-1#sent_back@multica:c-41", {}),
    ("review.sent_back.held", "board:WX-1", "board:WX-1#sent_back@multica:c-41#held",
     {"fact": "board:WX-1#sent_back@multica:c-41"}),
    ("reactions.tripped", "board:WX-1", "loop@2026-11-14T23:31:48+00:00#reactions.looping#agent-conductor#Con#d",
     {"at": "2026-11-14T23:31:48+00:00", "row": "reactions.looping", "agent": "agent-conductor", "name": "Con#d"}),
    ("timeout.held", "board:WX-1", "multica:e1#held.2", {"entered": "multica:e1"}),
    ("timeout.lifted", "board:WX-1", "board:WX-1@2026-11-16T09:00:00+00:00#lifted.1",
     {"entered": "board:WX-1@2026-11-16T09:00:00+00:00"}),
    ("intake.replied", "board:WX-1", "multica:c-9#replied", {"base": "multica:c-9"}),
    ("timeout.request.in_review.close@abcdef12", "board:WX-1", "g2#timeout.close", {"close": "g2"}),
    ("timeout.request.in_review.close.board@abcdef12", "board:WX-1", "g2#timeout.close.board", {}),
    ("timeout.request.in_review@abcdef12", "board:WX-1", "g2#timeout.2", {}),
])
def test_stk_3335_the_step_to_4_fills_what_the_old_readers_read_from_each_acts_id(rule, row, event, data):
    """core.migrations `_acts`: what the readers of the acts', trips', holds', lifts', replies' and closes' ids read
    from them before schema 4, scoped by rule."""
    t = Transition(row, T0, "x", "mandately", "bot", event=event, rule=rule)
    assert {k: v for k, v in migrations.fill(t).items() if k != chain.FILLED} == data


# --- B. a pause holds what is not expedite (2026-11-13) --------------------------------------------------------------
def built(ref: str, n: float = 0, **metadata) -> list[Event]:
    """An item filed (of a class, by its metadata), released, given to Claude, started and handed in for review."""
    return [filed(ref, n, f"{ref}:f", LINE, assignee=AGENT.id, assignee_type="agent", metadata=metadata),
            ev("issue.comment", n + 0.5, ref, f"{ref}:r", text="release"),
            move(ref, n + 1, "in_progress", "todo"), move(ref, n + 2, "in_review", "in_progress")]


# The owner's pause stood from 15:49Z to 23:21Z on 2026-11-13. STK-3435 got a `changes` review at 16:45Z, STK-3464 at
# 17:03Z and STK-3321 at 18:35Z, all expedite, and nothing sent them back until a person woke the Lander by hand at
# 19:50Z: the send-back waited for any class while the mode was not `run`. A pause lets expedite work go on (the
# control plane's guard, cp/controlrows.py:67 `may_run`); a stop holds it like everything else. Each row: the control
# word, what moved and woke right after it (WX-1 is expedite, WX-2 is not), and the end of `board.moved` and who is
# woken once `resume` lifts it.
PAUSE_OR_STOP = (
    ("STK-3435 a pause sends expedite work back but holds the rest", "pause", [("WX-1", "in_progress")], ["WX-1"],
     ("WX-2", "in_progress"), ["WX-1", "WX-2"]),
    ("a stop holds expedite work too", "stop", [], [], None, ["WX-1", "WX-2"]),
)


@pytest.mark.parametrize("name, word, want_moved, want_woken, want_last_moved, want_resumed",
                         PAUSE_OR_STOP, ids=[row[0] for row in PAUSE_OR_STOP])
def test_expedite_work_is_sent_back_under_a_pause_but_waits_too_under_a_stop(tmp_path, name, word, want_moved,
                                                                             want_woken, want_last_moved, want_resumed):
    pol, led = pol_with(tmp_path, rows="", changes=True), SQLiteLedger()
    board = Moves([filed(CONTROL, 0, "ctl", LINE), *built("WX-1", **{"class": "expedite"}), *built("WX-2")])
    a_pass(pol, led, board, 3, first=True)
    board.said(control(3.5, word), changes(4), changes(4, ref="WX-2", eid="multica:c-60"))
    a_pass(pol, led, board, 5)
    assert board.moved == want_moved and [w[0] for w in board.woken] == want_woken
    board.said(control(6, "resume"))
    a_pass(pol, led, board, 7)
    if want_last_moved:
        assert board.moved[-1] == want_last_moved
    assert sorted(w[0] for w in board.woken) == want_resumed


def test_a_send_back_of_the_reviewers_own_work_moves_it_and_wakes_it(tmp_path):
    """core.sendback at 209a3bfb sent the work back and woke its assignee whoever had reviewed it: the rule that an
    agent is never woken about its own act is a run's end's and a state's entry's, never a send-back's."""
    pol, led = pol_with(tmp_path, rows="", changes=True), SQLiteLedger()
    board = Moves([filed("WX-1", 0, "WX-1:f", LINE, assignee=REVIEWER.id, assignee_type="agent"),
                   ev("issue.comment", 0.5, "WX-1", "WX-1:r", text="release"),
                   move("WX-1", 1, "in_progress", "todo", REVIEWER), move("WX-1", 2, "in_review", "in_progress", REVIEWER)])
    a_pass(pol, led, board, 3, first=True)
    board.said(changes(4))
    a_pass(pol, led, board, 5)
    a_pass(pol, led, board, 6)
    assert board.moved == [("WX-1", "in_progress")] and [w[:2] for w in board.woken] == [("WX-1", REVIEWER.id)]


# --- C. a run's end counts only while its work is being built (STK-3229) ---------------------------------------------
# An empty run's end wakes nobody while something holds it, and the row named in `wakes` once everything lifts. Each
# row: the events the issue starts with (besides the run itself), what is said between its start and its end, the
# run.wakes text, and who is woken.
EMPTY_RUN_HELD = (
    # STK-3229's review passed and it was built from 22:53:13Z on 2026-11-13; its worker's run then ended `done` with
    # nothing from it since, and the Conductor was woken at 23:33:05Z, wrongly. The control plane read a run's end
    # only on a `building` row (cp/steps/timeouts.py:1061): `work` says so. WX-2 is the same run while its work is
    # built: only its run counts, WX-1's (handed in already) does not.
    ("STK-3229 work still building when its run starts: counts, with `work`",
     [*handed_in("WX-1"), *held("WX-2", 0.2), move("WX-2", 1, "in_progress", "todo")], (), WORK,
     ("WX-1", "WX-2"), ["WX-2"]),
    ("STK-3229 work still building when its run starts: counts, without `work` too",
     [*handed_in("WX-1"), *held("WX-2", 0.2), move("WX-2", 1, "in_progress", "todo")], (), PLAIN,
     ("WX-1", "WX-2"), ["WX-1", "WX-2"]),
    # The control plane's empty run woke nobody for a row that waits on something (cp/steps/timeouts.py:1032), whose
    # sub-issues carry the work (:1265 `children_work`), or that an agent filed something on since the run started
    # (:1225). Without those holds in the row it wakes, as before.
    ("a named wait holds it, with `work`", [*held("WX-1"), waited(0.8), move("WX-1", 1, "in_progress", "todo")], (),
     WORK, ("WX-1",), []),
    ("a named wait holds it, without `work` too",
     [*held("WX-1"), waited(0.8), move("WX-1", 1, "in_progress", "todo")], (), PLAIN, ("WX-1",), ["WX-1"]),
    ("an open sub-issue holds it, with `work`",
     [*held("WX-1"), move("WX-1", 1, "in_progress", "todo"), filed("WX-5", 1.5, "WX-5:f", LINE, parent="WX-1")], (),
     WORK, ("WX-1",), []),
    ("an open sub-issue holds it, without `work` too",
     [*held("WX-1"), move("WX-1", 1, "in_progress", "todo"), filed("WX-5", 1.5, "WX-5:f", LINE, parent="WX-1")], (),
     PLAIN, ("WX-1",), ["WX-1"]),
    ("the Conductor's record since it started holds it, with `work`",
     [*held("WX-1"), move("WX-1", 1, "in_progress", "todo")],
     (ev("issue.comment", 4, "WX-1", "w1", CONDUCTOR, text="On it."),), WORK, ("WX-1",), []),
    ("the Conductor's record since it started holds it, without `work` too",
     [*held("WX-1"), move("WX-1", 1, "in_progress", "todo")],
     (ev("issue.comment", 4, "WX-1", "w1", CONDUCTOR, text="On it."),), PLAIN, ("WX-1",), ["WX-1"]),
    # The control plane's empty run waited when a record of an agent came on the row since the run started, or the
    # row moved (cp/steps/timeouts.py:1225, `t.role == "replay"`: "it filed something (a `blocked`, an ask), or the
    # Conductor moved the row since"). A person's plain comment held nothing, nor did its own posts. Mandately's
    # posts come back from the board under its account, a member people.yml lists under `agents` (core.engine
    # `_person`). This rule (`run.wakes` `MOVED`) carries no `work`, so there is only the one case per row.
    ("a person's plain comment never holds it", [*held("WX-1"), move("WX-1", 1, "in_progress", "todo")],
     (ev("issue.comment", 4, "WX-1", "w1", Actor(ANN, "Ann"), text="Looking."),), MOVED, ("WX-1",), ["WX-1"]),
    ("the Conductor's comment holds it", [*held("WX-1"), move("WX-1", 1, "in_progress", "todo")],
     (ev("issue.comment", 4, "WX-1", "w1", CONDUCTOR, text="On it."),), MOVED, ("WX-1",), []),
    ("a person's move holds it", [*held("WX-1"), move("WX-1", 1, "in_progress", "todo")],
     (move("WX-1", 4, "blocked", "in_progress", Actor(ANN, "Ann")),), MOVED, ("WX-1",), []),
    ("Mandately's own post never holds it", [*held("WX-1"), move("WX-1", 1, "in_progress", "todo")],
     (ev("issue.comment", 4, "WX-1", "w1", MAND, text="WX-1 waits on the copy.\n\nPosted by Mandately."),), MOVED,
     ("WX-1",), ["WX-1"]),
    ("Mandately's own move never holds it", [*held("WX-1"), move("WX-1", 1, "in_progress", "todo")],
     (move("WX-1", 4, "blocked", "in_progress", MAND),), MOVED, ("WX-1",), ["WX-1"]),
)


@pytest.mark.parametrize("name, events, late, wakes, runs, want_woken",
                         EMPTY_RUN_HELD, ids=[row[0] for row in EMPTY_RUN_HELD])
def test_an_empty_runs_end_wakes_nobody_while_something_holds_it(tmp_path, name, events, late, wakes, runs,
                                                                 want_woken):
    pol, led = pol_with(tmp_path, rows="", wakes=wakes), SQLiteLedger()
    board = Wakes(list(events))
    a_pass(pol, led, board, 2.5, first=True)
    starts = [started(ref, f"t-{ref}", 3) for ref in runs]
    ends = [finished(ref, f"t-{ref}", 5, "ok") for ref in runs]
    board.said(*starts, *late, *ends)
    a_pass(pol, led, board, 18)
    assert sorted(w[0] for w in board.woken) == sorted(want_woken)


def test_a_run_the_control_issues_pause_cancelled_wakes_nobody(tmp_path):
    """A run a `pause` or `stop` cancelled starts again by itself (core.control `cancel_runs`): its end wakes nobody.
    The cancel's event names the run by its id as the board wrote it, here in lower case."""
    pol, led = pol_with(tmp_path, rows="", wakes=PLAIN), SQLiteLedger()
    board = Wakes([filed(CONTROL, 0, "ctl", LINE), *held("WX-1", 0.2)])
    a_pass(pol, led, board, 1, first=True)
    led.record(Transition(f"board:{CONTROL}", mins(2), "backlog", "mandately", "bot", from_state="backlog",
                          event="control:cancel:WX-1/t-1@ctl:pause", verdict="record", rule="control.cancel",
                          reason="Cancelled the run t-1 on WX-1 before it started.",
                          data={"ref": "WX-1", "run": "t-1", "word": "ctl:pause"}))
    board.said(started("WX-1", "t-1", 2.5), finished("WX-1", "t-1", 3, "cancelled"))
    a_pass(pol, led, board, 18)
    assert board.woken == []


# --- D. work handed in wakes whom the row names (the control plane's built wake) ---------------------------------
def test_an_entry_wakes_again_after_the_work_leaves_and_comes_back(tmp_path):
    pol, led = pol_with(tmp_path, rows=HELD), SQLiteLedger()
    board = Wakes([*held()])
    a_pass(pol, led, board, 1, first=True)
    board.said(move("WX-1", 2, "in_progress", "todo"), move("WX-1", 3, "in_review", "in_progress"))
    a_pass(pol, led, board, 4)
    board.said(move("WX-1", 5, "in_progress", "in_review"), move("WX-1", 6, "in_review", "in_progress"))
    a_pass(pol, led, board, 7)
    a_pass(pol, led, board, 8)
    assert [w[:2] for w in board.woken] == [("WX-1", CONDUCTOR.id)] * 2


def test_a_run_since_the_entry_wakes_nobody_and_the_record_says_so(tmp_path):
    pol, led = pol_with(tmp_path, rows=HELD), SQLiteLedger()
    board = Wakes([*held()])
    a_pass(pol, led, board, 1, first=True)
    board.said(move("WX-1", 2, "in_progress", "todo"), move("WX-1", 3, "in_review", "in_progress"),
               started("WX-1", "t-c", 3.5, CONDUCTOR))
    a_pass(pol, led, board, 4)
    assert board.woken == []
    assert said(led, "WX-1", "state.entered") == ["A run started on it since it entered, so nobody is woken."]


class Queued(Wakes):
    """The board, which also lists the runs it queued that no daemon has started (`queued_runs`)."""
    capabilities = Wakes.capabilities | frozenset({"runs"})

    def __init__(self, events) -> None:
        super().__init__(events)
        self.queued: list[str] = []

    def queued_runs(self):
        return [{"id": "t-q", "ref": ref, "agent": CONDUCTOR.id, "status": "queued"} for ref in self.queued]


@pytest.mark.parametrize("then", ["a review run started", "a review run queued", "nothing"])
def test_the_workers_hand_in_wakes_nobody_while_its_run_goes_and_once_after_it_ends_with_nothing_since(tmp_path,
                                                                                                         then):
    """The race: the worker moves its issue to review, posts its note that mentions the reviewer, then its run ends.
    A pass between the move and the note woke the reviewer, and the note's mention started a second review run. While
    the worker's run goes nobody is woken and nothing is recorded (`run_going`); once it ended, a run started or queued
    on the issue since the entry is recorded as the wake nobody needs (`run_since`), and with nothing since the
    reviewer is woken once."""
    pol, led = pol_with(tmp_path, rows=HELD), SQLiteLedger()
    board = Queued([*held()])
    a_pass(pol, led, board, 1, first=True)
    board.said(started("WX-1", "t-1", 1.5), move("WX-1", 2, "in_progress", "todo"),
               move("WX-1", 3, "in_review", "in_progress"))
    a_pass(pol, led, board, 4)
    assert board.woken == [] and said(led, "WX-1", "state.entered") == []
    if then == "a review run started":
        board.said(started("WX-1", "t-c", 4.5, CONDUCTOR))
    if then == "a review run queued":
        board.queued.append("WX-1")
    board.said(finished("WX-1", "t-1", 5, "ok"))
    a_pass(pol, led, board, 6)
    a_pass(pol, led, board, 7)
    if then == "nothing":
        assert [w[:2] for w in board.woken] == [("WX-1", CONDUCTOR.id)]
        assert said(led, "WX-1", "state.entered") == ["Woke Conductor: WX-1 is in_review: review it."]
    else:
        assert board.woken == []
        assert said(led, "WX-1", "state.entered") == ["A run started on it since it entered, so nobody is woken."]


@pytest.mark.parametrize("case", ["pause", "hold on it", "hold above it", "named wait"])
def test_an_entry_is_held_by_a_pause_a_hold_on_or_above_it_and_a_named_wait(tmp_path, case):
    pol, led = pol_with(tmp_path, rows=HELD), SQLiteLedger()
    parent = "WX-4" if case == "hold above it" else None
    board = Wakes([filed(CONTROL, 0, "ctl", LINE), filed("WX-4", 0, "WX-4:f", LINE),
                   *held("WX-1", **({"parent": parent} if parent else {})),
                   *([waited(0.8)] if case == "named wait" else [])])
    a_pass(pol, led, board, 1, first=True)
    word = {"pause": control(1.5, "pause"),
            "hold on it": ev("issue.comment", 1.5, "WX-1", "h1", Actor(ANN, "Ann"), text="hold"),
            "hold above it": ev("issue.comment", 1.5, "WX-4", "h1", Actor(ANN, "Ann"), text="hold")}.get(case)
    board.said(*([word] if word else []), move("WX-1", 2, "in_progress", "todo"),
               move("WX-1", 3, "in_review", "in_progress"))
    a_pass(pol, led, board, 4)
    assert board.woken == [] and said(led, "WX-1", "state.entered") == []


def test_an_entry_older_than_within_h_is_never_read_and_without_the_row_nothing_happens(tmp_path):
    for rows, n in ((HELD, 70), ("", 4)):
        pol, led = pol_with(tmp_path / str(n), rows=rows), SQLiteLedger()
        board = Wakes([*held()])
        a_pass(pol, led, board, 1, first=True)
        board.said(move("WX-1", 2, "in_progress", "todo"), move("WX-1", 3, "in_review", "in_progress"))
        a_pass(pol, led, board, n)
        assert board.woken == [] and said(led, "WX-1", "state.entered") == []


SEATED = "seats:\n  ops: [Conductor]\nother_seat: lead\n"
REVIEW = ("WX-1", CONDUCTOR.id, "WX-1 is in_review: review it.")


def seated(tmp_path: Path, rows: str, seats_yml: str = SEATED) -> policy.PolicySet:
    """`pol_with`'s rules with `rows` and the seats `seats_yml` (routing.yml): the Conductor on the ops seat."""
    pol_with(tmp_path, rows=rows)
    d = tmp_path / ".mandately-default"
    (d / "routing.yml").write_text(seats_yml)
    pol = policy.load(d)
    pol.reviewers = pol.release_reviewers = ("agent-review",)
    return pol


def entered_while_out(tmp_path: Path, rows: str, until: float, seats_yml: str = SEATED) -> tuple:
    """WX-1 enters `in_review` at minute 3 while the ops seat sits out a usage limit until minute `until` (core.seats'
    row, as a stopped run leaves it)."""
    pol, led = seated(tmp_path, rows, seats_yml), SQLiteLedger()
    board = Wakes([*held()])
    a_pass(pol, led, board, 1, first=True)
    led.put(Row(id="seat:ops", kind="seat", state="limited", opened=mins(1), updated=mins(1),
                data={"limit": {"until": mins(until).isoformat()}}))
    board.said(move("WX-1", 2, "in_progress", "todo"), move("WX-1", 3, "in_review", "in_progress"))
    return pol, led, board


def test_a_wake_waits_while_its_agents_seat_sits_out_a_limit_and_comes_once_after_the_reset(tmp_path):
    """mandately#685, #686 and #690 on 2026-12-06: `reactions.look` woke the Lander between 15:03 and 15:27 while the
    build seat sat out its weekly limit and no lend held. Each run stopped at once, and the second wake of each found
    `idle_wakes`. A wake to an agent whose seat is held is quiet and records nothing; the first pass after the reset
    wakes it, once."""
    pol, led, board = entered_while_out(tmp_path, ENTERED.replace(", within_h: 1", ""), 30)
    for n in (4, 20):
        a_pass(pol, led, board, n)
    assert board.woken == [] and said(led, "WX-1", "state.entered") == []
    a_pass(pol, led, board, 31)
    assert board.woken == [REVIEW] and said(led, "WX-1", "state.entered") == [f"Woke Conductor: {REVIEW[2]}"]
    a_pass(pol, led, board, 32)
    assert board.woken == [REVIEW]


def test_a_wake_with_a_window_or_to_a_free_seat_comes_whatever_another_seat_says(tmp_path):
    """A row with `within_h` (the packs' `entered`, `failed`, `reply`) wakes while the seat is held, so its window
    never closes on a wake not made: the run it starts runs again once after the reset (core.seats RERUN). A limit on
    a seat the agent is not on holds nothing."""
    for name, rows, seats_yml in (("window", ENTERED, SEATED), ("free", ENTERED.replace(", within_h: 1", ""),
                                                                  "seats:\n  ops: [Tester]\nother_seat: lead\n")):
        pol, led, board = entered_while_out(tmp_path / name, rows, 30, seats_yml)
        a_pass(pol, led, board, 4)
        assert board.woken == [REVIEW], name


REVIEWED = HELD.replace("run_since]}", "run_since, reviewed_at_head]}")
SHA, SHA2 = "a" * 40, "b" * 40


def ran(ref: str, task: str, n: float, sha: str) -> list[Event]:
    """Claude's run on `ref` from `n`, ended half a minute later with the commit `sha` handed in (a runner's `head`)."""
    end = finished(ref, task, n + 0.5, "ok")
    return [started(ref, task, n), dataclasses.replace(end, data={**end.data, "head": sha, "repo": "acme/app"})]


def test_stk_3865_a_head_the_reviewer_reviewed_wakes_nobody_and_a_new_head_wakes_once(tmp_path):
    """STK-3715 on 2026-11-17: the builder's request woke the review, and `reactions.built` woke the Conductor again for
    the same head after its review stood (`changes` at 01f661cd, then a pass at 89c0a287): paid runs that could only
    say "already reviewed". The control plane woke once per built version (cp/steps/dispatch.py:845-870)."""
    pol, led = pol_with(tmp_path, rows=REVIEWED), SQLiteLedger()
    board = Wakes([*held()])
    a_pass(pol, led, board, 1, first=True)
    board.said(move("WX-1", 2, "in_progress", "todo"), *ran("WX-1", "t-1", 2.1, SHA.upper()), changes(2.8, SHA),
               move("WX-1", 3, "in_review", "in_progress"))
    a_pass(pol, led, board, 4)
    a_pass(pol, led, board, 5)
    assert board.woken == [] and said(led, "WX-1", "state.entered") == []
    board.said(move("WX-1", 6, "in_progress", "in_review"), *ran("WX-1", "t-2", 6.1, SHA2),
               move("WX-1", 7, "in_review", "in_progress"))
    a_pass(pol, led, board, 8)
    a_pass(pol, led, board, 9)
    assert board.woken == [("WX-1", CONDUCTOR.id, "WX-1 is in_review: review it.")]


def test_stk_3865_a_review_at_another_commit_holds_nothing(tmp_path):
    pol, led = pol_with(tmp_path, rows=REVIEWED), SQLiteLedger()
    board = Wakes([*held()])
    a_pass(pol, led, board, 1, first=True)
    board.said(move("WX-1", 2, "in_progress", "todo"), *ran("WX-1", "t-1", 2.1, SHA), changes(2.8, SHA2),
               move("WX-1", 3, "in_review", "in_progress"))
    a_pass(pol, led, board, 4)
    a_pass(pol, led, board, 5)
    assert [w[:2] for w in board.woken] == [("WX-1", CONDUCTOR.id)]


def test_stk_3865_the_review_its_hand_in_woke_holds_the_wake_once_the_review_run_ends(tmp_path):
    """STK-3715's own order: work handed in at a head, the review run goes (`run_going`), its review stands at that
    head, and the run ends: nobody is woken. Without a head known, a review given since the work entered its state
    holds it too (STK-3280: the control plane's review moved the row out of `built`, head or no head,
    policy/lifecycle.yml:151-152; STK-3901 was woken "review it" 48 s after its pass on 2026-11-20)."""
    for heads, woken in ((True, []), (False, [])):
        pol, led = pol_with(tmp_path / str(heads), rows=REVIEWED.replace(", run_since", "")), SQLiteLedger()
        board = Wakes([*held()])
        a_pass(pol, led, board, 1, first=True)
        hand_in = ran("WX-1", "t-1", 2.1, SHA) if heads else []
        board.said(move("WX-1", 2, "in_progress", "todo"), *hand_in, move("WX-1", 3, "in_review", "in_progress"),
                   started("WX-1", "t-r", 3.2, REVIEWER))
        a_pass(pol, led, board, 4)
        board.said(changes(4.5, SHA), finished("WX-1", "t-r", 4.6, "ok", REVIEWER))
        a_pass(pol, led, board, 5)
        a_pass(pol, led, board, 6)
        assert [w[:2] for w in board.woken] == woken, heads


def passed(n: float, sha: str = SHA, ref: str = "WX-1", eid: str = "multica:p-41") -> Event:
    """The Reviewer's pass of `sha` on `ref`."""
    return ev("issue.comment", n, ref, eid, REVIEWER, text=f"Review passed at `{sha}`.")


def test_stk_3280_a_clean_update_keeps_the_review_so_the_entry_wakes_nobody_about_its_new_head(tmp_path):
    """STK-3976 on 2026-11-21: the Conductor passed fb4d5c7, the Lander opened mandately#455 from it, the Integrator
    brought it up to date at 10a41c8 (15:06:48Z), and `reactions.built` woke the Conductor "review mandately#455 at
    10a41c8" a minute later: 11 such wakes from 11-18 to 11-21, each a paid run that passed a head holding the same
    change. The merge check kept the review over the update (classes.yml `update_keeps`, core.engine `kept`); the hold
    did not. The control plane's restack stayed `gated` (policy/lifecycle.yml:162 `land_updated`) and never re-entered
    `built`. A head that changes what the change does still wakes."""
    for same, woken in ((True, []), (False, [("WX-1", CONDUCTOR.id)])):
        pol, led = pol_with(tmp_path / str(same), rows=REVIEWED), SQLiteLedger()
        board = Wakes([*held()])
        a_pass(pol, led, board, 1, first=True)
        board.said(move("WX-1", 2, "in_progress", "todo"), *ran("WX-1", "t-1", 2.1, SHA),
                   move("WX-1", 3, "in_review", "in_progress"), started("WX-1", "t-r", 3.1, REVIEWER),
                   passed(3.3), finished("WX-1", "t-r", 3.4, "ok", REVIEWER))
        a_pass(pol, led, board, 4)
        assert board.woken == []
        led.put(Row("git:acme/app#5", "land", "opened", mins(4), mins(5), data={
            "issue": "WX-1", "repo": "acme/app", "number": 5, "head_sha": SHA2,
            **({"same": {"own": "f1", "since": mins(4).isoformat(), "heads": [SHA, SHA2]}} if same else {})}))
        a_pass(pol, led, board, 6)
        assert [w[:2] for w in board.woken] == woken, same


# --- E. an `after` that closes starts the dependent ------------------------------------------------------------------
def test_stk_3251_an_item_an_agent_holds_is_woken_when_its_after_closes(tmp_path):
    """STK-3195 closed at 13:31:46Z on 2026-11-13; STK-3251 (`after: STK-3195`, the Runner's agent's) got `after.lifted`
    "Woke <agent>" at 13:32:03Z and was in `building` at 13:33:08Z."""
    pol, led = pol_with(tmp_path, rows=""), SQLiteLedger()
    board = Wakes([filed("WX-1", 0, "a1", LINE), *held("WX-2", 0.2, metadata={"after": "WX-1"})])
    a_pass(pol, led, board, 1, first=True)
    board.said(ev("issue.status", 2, "WX-1", "c1", **{"from": "todo", "to": "done"}))
    assert a_pass(pol, led, board, 3).lifted == 1 and [w[:2] for w in board.woken] == [("WX-2", AGENT.id)]


def test_stk_3197_host_work_whose_after_closes_gets_a_note_and_wakes_nobody(tmp_path):
    """STK-3197 (and STK-3198, STK-3279, STK-3187), host work nobody held with an `after`, got `after.lifted` "Nobody
    holds it or an issue above it: woke Conductor". The control plane's after-lift woke nobody for host-session work:
    a /note the session that takes it reads (cp/afterlift.py:237 `decide`, :257 `note_text`, STK-958)."""
    pol = pol_with(tmp_path, rows="", extra="\nhosts:\n  metadata: {host_session: ['true']}\n")
    led = SQLiteLedger()
    board = Wakes([filed("WX-1", 0, "a1", LINE), filed("WX-3", 0.1, "a3", LINE),
                   filed("WX-2", 0.2, "a2", LINE, metadata={"after": "WX-1, WX-3", "host_session": "true"}),
                   ev("issue.comment", 0.5, "WX-2", "r2", text="release")])
    a_pass(pol, led, board, 1, first=True)
    assert led.get("board:WX-2").data["route"]["kind"] == "host"
    board.said(*(ev("issue.status", 2, k, f"c{k}", **{"from": "todo", "to": "done"}) for k in ("WX-1", "WX-3")))
    a_pass(pol, led, board, 3)
    assert board.woken == []
    assert board.posted[-1] == ("WX-2", "This item came after WX-1, WX-3, which have closed. It waits on nothing now. "
                                        "It is host-session work, so no agent is woken: the session that takes it "
                                        "reads this here.", [])
    assert said(led, "WX-2", "after.lifted") == ["WX-1, WX-3 closed, so WX-2 waits on nothing. Host-session work: left "
                                                 "a note, nobody woken."]
    a_pass(pol, led, board, 4)
    assert len([p for p in board.posted if "host-session work" in p[1]]) == 1            # once


def test_work_whose_holder_above_is_host_session_work_gets_a_note_and_its_person_is_not_mentioned(tmp_path):
    """The control plane read the holder it would wake (`wake_target`) as host work too, and left its /note there
    (cp/afterlift.py:237: `host_session(i) or host_session(target)`)."""
    pol = pol_with(tmp_path, rows="", extra="\nhosts:\n  metadata: {host_session: ['true']}\n")
    led = SQLiteLedger()
    board = Wakes([filed("WX-1", 0, "a1", LINE, metadata={"host_session": "true"}, assignee=ANN, assignee_type="member"),
                   filed("WX-3", 0.1, "a3", LINE),
                   filed("WX-2", 0.2, "a2", LINE, parent="WX-1", metadata={"after": "WX-3"}),
                   ev("issue.comment", 0.5, "WX-2", "r2", text="release")])
    a_pass(pol, led, board, 1, first=True)
    board.said(ev("issue.status", 2, "WX-3", "c3", **{"from": "todo", "to": "done"}))
    a_pass(pol, led, board, 3)
    assert board.woken == [] and [p[2] for p in board.posted if "host-session work" in p[1]] == [[]]
    assert said(led, "WX-2", "after.lifted") == ["WX-3 closed, so WX-2 waits on nothing. Host-session work under WX-1: "
                                                 "left a note, nobody woken."]


# --- G. a person's reply on work that waits on a person ---------------------------------------------------------------
REPLY = ("  reply: {on: wait.replied, wake: Conductor, within_h: 1, unless: [on_hold, parked, after_open, ask_open, "
         "command]}\n")


def reply(ref: str, n: float, text: str, who: Actor = Actor(ANN, "Ann"), **more) -> Event:
    return ev("issue.comment", n, ref, f"{ref}:say@{n}", who, text=text, **more)


def test_stk_2531_a_persons_reply_on_work_that_waits_on_a_person_wakes_the_conductor_once_per_reply(tmp_path):
    """STK-2531 (host work that waits on the owner) and its class: the control plane woke its Conductor once for each
    person's reply on work with a person's wait, its line kept (cp/intake.py:1433 `person_wait_reply`, :731
    `person_wait`, STK-1616). Not an agent's comment, nor Mandately's own, nor an edit."""
    pol, led = pol_with(tmp_path, rows=REPLY), SQLiteLedger()
    board = Wakes([filed("WX-1", 0, "a1", "Waits on: Ann's pick of the two covers",
                         metadata={"waiting_on": "answered WX-9: Ann's pick of the two covers"})])
    a_pass(pol, led, board, 1, first=True)
    board.said(reply("WX-1", 2, "The blue one."), reply("WX-1", 2.5, "Done there.", AGENT),
               reply("WX-1", 2.6, "Posted by Mandately.", MAND), reply("WX-1", 2.7, "The blue one!", edited=True))
    a_pass(pol, led, board, 3)
    text = ("The owner replied on WX-1, which waits on answered WX-9: Ann's pick of the two covers. Read the reply, "
            "then move the work on or leave it waiting.")
    assert board.woken == [("WX-1", CONDUCTOR.id, text)]
    assert said(led, "WX-1", "waits.replied") == [f"Woke Conductor: {text}"]
    a_pass(pol, led, board, 4)
    board.said(reply("WX-1", 5, "Or the red one, your call."))
    a_pass(pol, led, board, 6)
    assert len(board.woken) == 2


def test_stk_3335_a_reply_is_read_from_its_records_data_and_an_old_ledger_reads_it_alike(tmp_path):
    """core.intake's record of a reply carries the comment's id in its data (core.ledger BASE), which the fact reads:
    with the record's id changed, and on a ledger recorded before schema 4, whose data is filled from the id."""
    pol, led = pol_with(tmp_path, rows=REPLY), SQLiteLedger()
    board = Wakes([filed("WX-1", 0, "a1", "Waits on: Ann's pick of the two covers",
                         metadata={"waiting_on": "answered WX-9: Ann's pick of the two covers"})])
    a_pass(pol, led, board, 1, first=True)
    board.said(reply("WX-1", 2, "The blue one."))
    a_pass(pol, led, board, 3)
    [r] = [r for r in pol.reactions if r.on == "wait.replied"]
    facts = [(f.event, f.by, f.data["comment"]) for f in reactions.read(r, pol, led, mins(3))]
    assert facts == [("WX-1:say@2#wake.reply", ANN, "WX-1:say@2")] and len(board.woken) == 1
    assert [t.data for t in led.transitions("board:WX-1") if t.rule in ("intake.replied", "waits.replied")] == [
        {"base": "WX-1:say@2"}, {"reaction": "reply"}]
    old = aged(led, tmp_path / "old.db")
    led.db.execute("UPDATE transitions SET event = 'x:' || seq WHERE rule = 'intake.replied'")
    led.db.commit()
    for lg in (led, old):
        assert [(f.event, f.by, f.data["comment"]) for f in reactions.read(r, pol, lg, mins(3))] == facts


@pytest.mark.parametrize("mentions", [[CONDUCTOR], [AGENT, CONDUCTOR], [AGENT], []],
                         ids=["the conductor", "both", "another agent", "nobody"])
def test_stk_5358_a_reply_that_mentions_the_agent_it_would_wake_records_no_reply(tmp_path, mentions):
    """STK-5263: a person's comment on work that waits on them mentioned the Conductor, which woke it, and the `reply`
    row woke it again 12 s later. The control plane woke nobody when the reply mentions that agent already
    (cp/intake.py:1433-1437 `person_wait_reply`, :1528-1529 `waker`); a mention of another agent wakes only that one."""
    pol, led = pol_with(tmp_path, rows=REPLY), SQLiteLedger()
    board = Wakes([filed("WX-1", 0, "a1", "Waits on: Ann's pick of the two covers",
                         metadata={"waiting_on": "answered WX-9: Ann's pick of the two covers"})])
    a_pass(pol, led, board, 1, first=True)
    links = "".join(f"[@{a.name}](mention://agent/{a.id}) " for a in mentions)
    board.said(reply("WX-1", 2, f"{links}The blue one, and add a dev switch.",
                     **({"mentions": [{"id": a.id, "name": a.name} for a in mentions]} if mentions else {})))
    a_pass(pol, led, board, 3)
    replied = [t for t in led.transitions("board:WX-1") if t.rule == "intake.replied"]
    woke = [w for w in board.woken if w[1] == CONDUCTOR.id]
    assert (len(replied), len(woke)) == ((0, 0) if CONDUCTOR in mentions else (1, 1))


@pytest.mark.parametrize("case", ["command", "parked", "after", "ask", "answered", "hold", "released",
                                  "closed issue"])
def test_a_reply_wakes_nobody_while_the_work_is_parked_or_after_open_work_an_ask_waits_or_it_is_a_command(tmp_path,
                                                                                                         case):
    """cp/intake.py:1441-1447: not while the row is held, parked or waits on open work, not a command, and not where an
    open ask is answered on the issue; a person's release answers the line (:731, `released_by_no_person`), and a wait
    on issues that all closed has ended (core.waits `closed`)."""
    pol, led = pol_with(tmp_path, rows=REPLY), SQLiteLedger()
    marks = {"parked": {"parked": "the launch moved"}, "after": {"after": "WX-2"}}
    words = "closed WX-2: its pick" if case == "closed issue" else "answered WX-9: Ann's pick"
    events = [filed("WX-2", 0, "a2", LINE), filed("WX-1", 0.1, "a1", f"Waits on: {words}",
                                                  metadata={"waiting_on": words, **marks.get(case, {})})]
    events += {"hold": [reply("WX-1", 0.5, "hold", Actor(BO, "Bo"))],
               "released": [reply("WX-1", 0.5, "release", Actor(BO, "Bo"))],
               "closed issue": [ev("issue.status", 0.5, "WX-2", "c2", **{"from": "todo", "to": "done"})]}.get(case, [])
    board = Wakes(events)
    a_pass(pol, led, board, 1, first=True)
    if case == "ask":
        led.put(Row("ask:WX-1/1", "ask", "open", mins(1), mins(1), refs=["board:WX-1"],
                    data={"who": [ANN], "rule": "classes.C.start"}))
    if case == "answered":                                     # the reply answered an ask there: its answer tells
        led.put(Row("ask:WX-1/1", "ask", "answered", mins(1), mins(2), closed=mins(2), refs=["board:WX-1"],
                    data={"who": [ANN], "rule": "classes.C.start", "reply": "WX-1:say@2", "reply_base": "WX-1:say@2"}))
    board.said(reply("WX-1", 2, "release" if case == "command" else "The blue one.", Actor(BO, "Bo")))
    a_pass(pol, led, board, 3)
    assert board.woken == [] and not [x for x in said(led, "WX-1", "waits.replied") if x.startswith("Woke")]


def test_a_planned_item_nobody_holds_is_given_by_dispatch_in_the_pass_its_after_closes(rules, reg):  # noqa: F811
    """The after-lift leaves a planned item nobody holds to dispatch, which gives it in the same pass, on
    test_plan_dispatch.py's Multica-shaped board."""
    from test_plan_dispatch import ITEMS, Board, assigned, connect, planner_call
    pol = policy.load(rules)
    b, led = Board(), SQLiteLedger()
    b.say("WX-7", "release")
    b.run("WX-7", "t-plan", "a-planner")
    assert not planner_call(pol, reg, b, {"issue": "WX-7", "items": [ITEMS[0], {**ITEMS[1], "after": [1]}]})["isError"]
    b.run("WX-7", "t-plan", "a-planner", done=True)

    def pass_(first=False):
        b.tick()
        return watch.run_once(pol, led, connect(b, "mul_mand"), start=T0 - timedelta(minutes=5) if first else None,
                              now=T0 + timedelta(minutes=b.clock), roles=reg)
    pass_(first=True)
    b.run("WX-31", "t-b1", "a-builder")
    b.run("WX-31", "t-b1", "a-builder", done=True)
    b.move("WX-31", "done", ("agent", "a-builder"))
    res = pass_()
    (lift,) = [t for t in led.transitions("board:WX-32") if t.rule == "after.lifted"]
    (given,) = [t for t in led.transitions("board:WX-32") if t.rule == "dispatch.assigned"]
    assert lift.reason == "WX-31 closed, so WX-32 waits on nothing. Dispatch gives it to its role's agent."
    assert lift.at == given.at and res.lifted == 1 and assigned(b)[-1] == ("WX-32", "a-tester", None)


# --- F. the rows ------------------------------------------------------------------------------------------------------
def one(tmp_path: Path, **kw) -> tuple:
    """The rows `kw` adds to the default pack's: never its own reactions or its states' limits."""
    return tuple(r for r in pol_with(tmp_path, **kw).reactions if r.on not in ("after.closed", "request.unplanned",
                                                                                 "request.adoptable", "change.waits",
                                                                                 "train.fixed") and not r.limit)


def test_a_row_s_title_and_does_line_are_its_words_on_loops_and_change_nothing_it_does(tmp_path):
    """`title` and `does` (STK-3867) are a `reactions` row's name in words and its one line on Loops: optional, empty
    without them, and the row acts the same with them; every row of the default pack and the operating team's sets
    both."""
    worded = "  x: {on: after.closed, wake: holder, title: Its after closed, does: \"Wakes its holder.\"}\n"
    [plain] = [r for r in pol_with(tmp_path / "a", rows=worded.replace(
        ", title: Its after closed, does: \"Wakes its holder.\"", "")).reactions if r.key == "reactions.x"]
    [row] = [r for r in pol_with(tmp_path / "b", rows=worded).reactions if r.key == "reactions.x"]
    assert (plain.title, plain.does, row.title, row.does) == ("", "", "Its after closed", "Wakes its holder.")
    assert dataclasses.replace(row, title="", does="") == plain
    for folder in (policy.DEFAULT_PACK, *([OWN_RULES] if OWN_RULES.is_dir() else [])):
        rows = [r for r in policy.load(folder).reactions if r.key.startswith("reactions.")]
        assert rows and all(r.title and r.does.endswith(".") for r in rows), folder


@pytest.mark.parametrize("short, long", [
    (dict(changes=True), "  x: {on: review.changes, kinds: [request], move: in_progress, wake: assignee, "
                         "unless: [paused, on_hold, parked, after_open, run_since]}\n"),
    (dict(wakes="  wakes:\n    x: {states: [failed], role: Conductor}\n"),
     "  x: {on: run.ended, states: [failed], wake: Conductor, within_h: 24, "
     "unless: [paused, usage_stopped, control_cancelled, on_hold, run_going]}\n"),
    (dict(wakes="  wakes:\n    x: {states: [done], role: Conductor, after_min: 12, empty: true, work: [in_progress], "
                "unless: [items_open]}\n"),
     "  x: {on: run.ended, states: [done], work: [in_progress], wake: Conductor, after_min: 12, within_h: 24, "
     "unless: [paused, usage_stopped, control_cancelled, on_hold, run_going, left_something, items_open]}\n"),
    (dict(extra="\nhosts:\n  metadata: {host_session: ['true']}\n  ask: blocking\n"), "  x: {on: host.blocks, ask: owner}\n"),
], ids=["changes", "run.wakes", "run.wakes empty", "hosts.ask"])
def test_each_short_form_loads_to_the_same_row_as_its_long_form(tmp_path, short, long):
    (s,) = one(tmp_path / "short", rows="", **short)
    (lg,) = one(tmp_path / "long", rows=long)
    assert dataclasses.replace(s, key=lg.key) == lg and lg.key == "reactions.x"


def no_term(at: str, t: str) -> str:
    """What a `when` term no reaction reads says (the schema's words for a format 5 row)."""
    return (f"lifecycle.yml: {at}.when: `{t}` is no term of a reaction: its fact (one of "
            f"{', '.join(f.replace('.', '_') for f in policy.FACTS)}), a field (kind, state, work, route, held, waits) "
            f"`is` or `in` its values, `held only [...]` and the only holds, or `not` and a hold (one of "
            f"{', '.join(policy.HOLDS)})")


NO_ACT = "lifecycle.yml: reactions.x.then is an act, such as `wake Conductor`, or a list of them"


# A mistake in a `reactions:` row, or in a `run:`'s `wakes:` row (format 4's shorter form): policy.load names the key
# and says why (PolicyError's message is the row's whole say). Each row: the `rows:` text (empty keeps none), the
# `wakes:` text (PLAIN unless a row here is itself the mistake), and the message. rows of format 4 (each read as the
# format 5 rows it stands for, core.old_rules `to_5`) and of format 5.
BAD_ROW = (
    ("build.done is no term", "  x: {on: build.done, wake: Conductor}\n", PLAIN, no_term("reactions.x", "build_done")),
    ("after.closed unless asleep is no term", "  x: {on: after.closed, wake: holder, unless: [asleep]}\n", PLAIN,
     no_term("reactions.x", "not asleep")),
    ("when/why alone does nothing", "  x: {when: [after_closed], why: it closed}\n", PLAIN,
     "lifecycle.yml: reactions.x does nothing: give it a `move`, `wake`, `ask`, `assign`, `stop`, `restore` or "
     "`adopt`"),
    ("after.closed alone has no act", "  x: {on: after.closed}\n", PLAIN, NO_ACT),
    ("hold.stands stop all moves alone has no act", "  x: {on: hold.stands, stop: all, moves: [todo]}\n", PLAIN,
     NO_ACT),
    ("stop: tree is alone on hold.stands",
     "  x: {on: hold.stands, stop: tree, wake: Conductor, moves: [todo]}\n", PLAIN,
     "lifecycle.yml: reactions.x: `stop: tree` stops a held issue's tree, alone, on `on: hold.stands`"),
    ("hold.lifted needs a restore: tree", "  x: {on: hold.lifted, wake: Conductor}\n", PLAIN,
     "lifecycle.yml: reactions.x: `restore: tree` puts back what a hold's stop moved, on `on: hold.lifted`, with a "
     "`wake` or alone"),
    ("hold.stands stop: tree needs moves", "  x: {on: hold.stands, stop: tree}\n", PLAIN,
     "lifecycle.yml: reactions.x.moves names the states of the open sub-issues a hold's stop moves to backlog, such "
     "as [todo, in_progress]: it is for `on: hold.stands` alone, and one needs it"),
    ("moves: done is not an open state", "  x: {on: hold.stands, stop: tree, moves: [done]}\n", PLAIN,
     "lifecycle.yml: reactions.x.moves: `done` is not an open state of a request that a board status means"),
    ("after.closed ask: Reviewer has no act", "  x: {on: after.closed, ask: Reviewer}\n", PLAIN, NO_ACT),
    ("host.blocks ask: person is for step.blocks", "  x: {on: host.blocks, ask: person}\n", PLAIN,
     "lifecycle.yml: reactions.x.ask: `person` is a step's person, on `on: step.blocks` alone"),
    ("after.closed assign: planner is for request.unplanned", "  x: {on: after.closed, assign: planner}\n", PLAIN,
     "lifecycle.yml: reactions.x: `assign` gives a released request with no plan to its planner, alone, on "
     "`on: request.unplanned`"),
    ("after.closed kinds is for review.changes/state.entered",
     "  x: {on: after.closed, kinds: [build], wake: holder}\n", PLAIN,
     "lifecycle.yml: reactions.x.kinds is for `on: review.changes` and `on: state.entered`: the other facts read "
     "their own"),
    ("state.entered needs states", "  x: {on: state.entered, wake: Conductor}\n", PLAIN,
     "lifecycle.yml: reactions.x.states names the states whose entry it reacts to"),
    ("state.entered states: nowhere is not a state", "  x: {on: state.entered, states: [nowhere], wake: Conductor}\n",
     PLAIN, "lifecycle.yml: reactions.x.states: `nowhere` is not a state of its kinds"),
    ("review.changes move: done is not a state work goes on from",
     "  x: {on: review.changes, move: done, wake: assignee}\n", PLAIN,
     "lifecycle.yml: reactions.x.move `done` is not a state of its kinds that a board status means and work goes "
     "on from"),
    ("review.changes work is for run.ended/run.committed",
     "  x: {on: review.changes, work: [in_progress], wake: assignee}\n", PLAIN,
     "lifecycle.yml: reactions.x.work is for `on: run.ended` and `on: run.committed`: the states of the run's work "
     "where its end counts"),
    ("run.ended states: started is not terminal", "  x: {on: run.ended, states: [started], wake: Conductor}\n", PLAIN,
     "lifecycle.yml: reactions.x.states: `started` is not one of run's terminal states"),
    ("max: 0 is not a whole number above 0", "  x: {on: after.closed, wake: holder, max: 0}\n", PLAIN,
     "lifecycle.yml: reactions.x.max is a whole number of times, 1 or more"),
    ("within_h: 0 is not a number of hours above 0", "  x: {on: after.closed, wake: holder, within_h: 0}\n", PLAIN,
     "lifecycle.yml: reactions.x.within_h is a number of hours above 0"),
    ("when: now is not a list of terms", "  x: {on: after.closed, wake: holder, when: now}\n", PLAIN,
     "lifecycle.yml: reactions.x.when is a list of terms, such as [state_entered, state is built, not paused]"),
    ("takes when/then/why or rows, and the rest",
     "  x: {when: [after_closed], then: wake holder, why: it closed, unless: [on_hold]}\n", PLAIN,
     "lifecycle.yml: reactions.x takes `when`, `then` and `why`, or `rows`; and `after_min`, `within_h`, `max`, "
     "`details`, `moves`, `title`, `does`"),
    ("run.wakes.failed collides with a reactions row's own name",
     "  failed: {on: run.ended, states: [failed], wake: Conductor}\n", PLAIN,
     "lifecycle.yml: run.wakes.failed has the name of reactions.failed: give one of them another name"),
    # run.wakes rows (format 4's shorter form) take the same new keys, and check them the same way
    ("run.wakes.failed.work names a state of work", "", "  wakes:\n    failed: {states: [failed], role: Conductor, "
     "work: [nowhere]}\n", "lifecycle.yml: run.wakes.failed.work: `nowhere` is not a state of work"),
    ("run.wakes.failed is no term", "", "  wakes:\n    failed: {states: [failed], role: Conductor, "
     "unless: [asleep]}\n", no_term("run.wakes.failed", "not asleep")),
)


@pytest.mark.parametrize("name, rows, wakes, says", BAD_ROW, ids=[row[0] for row in BAD_ROW])
def test_a_mistake_in_a_row_or_a_run_wakes_row_names_its_key(tmp_path, name, rows, wakes, says):
    with pytest.raises(policy.PolicyError) as e:
        pol_with(tmp_path, rows=rows, wakes=wakes)
    assert str(e.value) == says


def test_a_role_the_register_lacks_is_named_in_the_pass_and_tried_again(tmp_path):
    pol, led = pol_with(tmp_path, rows=ENTERED.replace("Conductor", "Night shift")), SQLiteLedger()
    board = Wakes([*held()])
    a_pass(pol, led, board, 1, first=True)
    board.said(move("WX-1", 2, "in_progress", "todo"), move("WX-1", 3, "in_review", "in_progress"))
    assert a_pass(pol, led, board, 4).unlifted == ["WX-1: reactions.entered names Night shift, which is no role of "
                                                   "your register that an agent acts as"]
    assert board.woken == [] and said(led, "WX-1", "state.entered") == []


def test_a_file_without_reactions_takes_the_default_packs_rows_and_an_empty_block_turns_them_off(tmp_path):
    default = policy.load(PACKS / "default").reactions
    limits = ["incident.states.resolved.limits.wake.5"]          # a state's limit, not a row of `reactions:`
    assert [r.key for r in default] == ["reactions.after", "reactions.adopt", "reactions.plan", "reactions.red",
                                        "reactions.box", "reactions.refused", "reactions.no_verdict",
                                        "reactions.pending", "reactions.own_red", "reactions.repin", "request.changes",
                                        "build.changes", *limits]
    assert pol_with(tmp_path / "none", reactions_block=False, changes=None).reactions == default
    off = pol_with(tmp_path / "off", reactions_block=False, extra="\nreactions: {}\n")
    assert [r.key for r in off.reactions] == limits
