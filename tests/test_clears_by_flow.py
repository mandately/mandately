"""What clears the flow's findings (STK-5364): each act the default pack's rows for work that does not flow name in
`clears_by` (`slots`, `machine_held`, `finished_open`, `idle_with_work`, `idle_wake`, `freed_waits`, `idle_wakes`,
`unstarted` and `failed_steps`) is sorted by hand on a made ledger where the watch finds the row's kind, and the next
pass finds it no more (tests/test_clears_by.py `proves`). The acts these rows named that clear nothing are out of
them, and the tool refuses each (`REFUSED`).

`idle_with_work` and `idle_wake` read one kind, about an agent and no issue: the tool sorts it on the control issue.
Every name and time here is made up for the test."""
from __future__ import annotations

import pytest

from mandately.core import engine, reactions, starts, steps, watch
from mandately.core.events import Actor, Event
from mandately.core.ledger import Row, Transition
from test_afterlift import CONDUCTOR
from test_clears_by import NOW, Case, move, pairs, proves, refuses, start
from test_heals import CONTROL, issue
from test_intake import ANN, mins

BUILDER = Actor("agent-builder", "Builder", "agent")
CLAUDE = Actor("agent-claude", "Claude", "agent")


def apply(pol, led, kind: str, n: float, key: str, who: Actor = CONDUCTOR, **data) -> None:
    """A board event about issue `key` at minute `n`, as the engine keeps it."""
    engine.apply(Event("board", kind, mins(n), key, who, data, id=f"{key}:{kind}@{n}"), pol, led)


def assign(pol, led, key: str, to: Actor, n: float = NOW, who: Actor = CONDUCTOR) -> None:
    apply(pol, led, "issue.assigned", n, key, who, assignee=to.id, assignee_type=to.type)


def planned(led, request: str = "WX-30", item: str = "WX-31", **data) -> None:
    """Request `request`, which starts alone, planned into one item for the Builder, `item`, open and given to
    nobody; `data` more of the request's row."""
    issue(led, request, state="in_progress", route={"kind": "request", "start": "alone"},
          plan=[{"key": item, "title": "Build it", "role": "Builder", "order": 1}], **data)
    issue(led, item, parent=request, route={"kind": "item", "start": "alone"})


# --- the cases, by default row --------------------------------------------------------------------------------------
def slots(tmp_path, act: str) -> Case:
    """WX-30 admitted eight hours ago, past a six-hour slot limit, with WX-31 merged under it, and no run on either."""
    pol, reg, led, board = start(tmp_path)
    pol.selection = {"params": {"slot_limit_h": 6}}
    issue(led, "WX-30", state="in_progress", admission={"verdict": "admit", "at": mins(NOW - 480).isoformat()})
    issue(led, "WX-31", state="merged", parent="WX-30")
    # the Conductor parks it with why, as the row's text asks; its run on WX-30 has ended by the next pass (a run
    # still live keeps the spell, core.health RUN_KEEPS)
    return Case(pol, reg, led, board, "slots", "board:WX-30", then={"wake Conductor": lambda: board.set_metadata(
        "WX-30", {"parked": "Parked until WX-99 lands: its API comes first."})})


def machine_held(tmp_path, act: str) -> Case:
    """WX-1, built by the Builder and in review two hours, no change naming it and no review since."""
    pol, reg, led, board = start(tmp_path)
    apply(pol, led, "issue.created", NOW - 300, "WX-1", status="todo")
    assign(pol, led, "WX-1", BUILDER, NOW - 290)
    move(pol, led, "WX-1", "in_review", mins(NOW - 120), BUILDER)
    # its close waits on its review: the Conductor sends it back to its builder, as the row's text asks
    return Case(pol, reg, led, board, "machine_held", "board:WX-1",
                then={"wake Conductor": lambda: move(pol, led, "WX-1", "in_progress")})


def finished_open(tmp_path, act: str) -> Case:
    """WX-30, whose one item WX-31 closed done five hours ago with its change merged, held open by its `more_lands`
    mark."""
    pol, reg, led, board = start(tmp_path)
    planned(led, metadata={"more_lands": "the docs change lands later"})
    led.put(Row(id="git:wexby/api#41", kind="land", state="merged", opened=mins(NOW - 400), updated=mins(NOW - 310),
                closed=mins(NOW - 310), refs=["board:WX-31"], data={"issue": "WX-31", "repo": "wexby/api"}))
    item = led.get("board:WX-31")
    item.state, item.closed, item.outcome, item.updated = "done", mins(NOW - 300), "done", mins(NOW - 300)
    led.put(item)
    # what holds its close is its mark, and no other change of it lands: the Conductor takes the mark off
    return Case(pol, reg, led, board, "finished_open", "board:WX-30",
                then={"wake Conductor": lambda: board.set_metadata("WX-30", {"more_lands": ""})})


def idle_with_work(tmp_path, act: str) -> Case:
    """The Builder, free with no run, while WX-31, its item of WX-30, may be given now."""
    pol, reg, led, board = start(tmp_path)
    led.put(Row(id=f"agent:{BUILDER.id}", kind="agent", state="pushed", opened=mins(0), updated=mins(0),
                data={"name": BUILDER.name}))
    planned(led, creator=ANN)               # a person's request, so dispatch gives its item (core.dispatch `held_back`)
    # the Conductor gives it the work: WX-31 to the Builder, on the board
    return Case(pol, reg, led, board, "idle_with_work", f"agent:{BUILDER.id}", issue=CONTROL,
                says={"wake Conductor": "The Builder is idle while WX-31 waits: give it WX-31."},
                then={"wake Conductor": lambda: assign(pol, led, "WX-31", BUILDER)})


idle_wake = idle_with_work                  # the same kind, its wake half an hour after the first heal


def freed_waits(tmp_path, act: str) -> Case:
    """WX-30 gave its place up, its wait ended an hour ago with WX-31 for the Builder to take, and no place came back;
    the admission's last word on it held nothing back."""
    pol, reg, led, board = start(tmp_path)
    planned(led, admission={"verdict": "admit", "at": mins(NOW - 400).isoformat()},
            freed={"wait": None, "at": mins(NOW - 300).isoformat(), "back": mins(NOW - 60).isoformat()})
    # the Conductor gives the work its place's agent would take: WX-31 to the Builder, on the board
    return Case(pol, reg, led, board, "freed_waits", "board:WX-30",
                says={"wake Conductor": "WX-30's wait ended an hour ago and it has no place back: give WX-31 out."},
                then={"wake Conductor": lambda: assign(pol, led, "WX-31", BUILDER)})


def idle_wakes(tmp_path, act: str) -> Case:
    """WX-1 in review, and the same row woke its Reviewer on it twice, two hours and one hour ago, with nothing but
    Mandately recording anything on it since."""
    pol, reg, led, board = start(tmp_path)
    apply(pol, led, "issue.created", NOW - 300, "WX-1", status="todo")
    move(pol, led, "WX-1", "in_review", mins(NOW - 240), BUILDER)
    for n, (at, event) in enumerate(((NOW - 120, "WX-1#review"), (NOW - 60, "WX-1#review#2"))):
        led.record(Transition("board:WX-1", mins(at), "in_review", reactions.BOT.id, reactions.BOT.type,
                              from_state="in_review", event=event, verdict="record", rule="state.entered",
                              reason="Woke Reviewer on WX-1: review it.",
                              data={reactions.REACTION: "review", **({reactions.FACT: "WX-1#review"} if n else {})}))
    # the Conductor sends it back to its builder, which the wakes did not move
    return Case(pol, reg, led, board, "idle_wakes", "board:WX-1",
                says={"wake Conductor": "The Reviewer was woken on WX-1 twice and nothing moved: review it or send "
                                        "it back."},
                then={"wake Conductor": lambda: move(pol, led, "WX-1", "in_progress")})


def unstarted(tmp_path, act: str) -> Case:
    """WX-31, given to the Builder five hours ago, whose run never started, its one retry spent; and the read of WX-31
    the watch keeps, which `look again` drops."""
    pol, reg, led, board = start(tmp_path)
    planned(led)
    row, given, missed = led.get("board:WX-31"), mins(NOW - 300).isoformat(), mins(NOW - 290).isoformat()
    row.data.update(assignee=BUILDER.id, assignee_type="agent", dispatched={"agent": BUILDER.id, "role": "Builder"},
                    starts={BUILDER.id: {"name": BUILDER.name, "via": "assignment", "since": given,
                                         "event": "WX-31:given", "missed": missed, "retried": missed, "tries": 1}})
    led.put(row)
    led.set_mark(f"{watch.READ}WX-31", mins(NOW - 280).isoformat())

    def given_again() -> None:
        """The Conductor gives WX-31 to another agent, and the watch's next pass settles the starts before its findings
        (core.watch `run_once`: core.starts `settle`, then core.health `keep`)."""
        assign(pol, led, "WX-31", CLAUDE)
        starts.settle(board, pol, led, mins(NOW + 2), False)
    return Case(pol, reg, led, board, "unstarted", "board:WX-31",
                says={"wake Conductor": "The Builder's run never started on WX-31: give it to an agent that starts."},
                then={"wake Conductor": given_again})


def failed_steps(tmp_path, act: str) -> Case:
    """WX-7, Ann's step for WX-1, whose run on her machine exited 1 three hours ago."""
    pol, reg, led, board = start(tmp_path)
    issue(led, "WX-1", state="in_progress")
    led.put(Row(id="board:WX-7", kind="step", state="todo", opened=mins(NOW - 400), updated=mins(NOW - 400),
                refs=["board:WX-1"], data={"request": "WX-1", "person": ANN, "command": "make publish",
                                           "expected": "published", "reply": "done"}))
    steps.ran(led, "WX-7", ANN, "lap", mins(NOW - 180), "failed", 1, False)
    # the step's filer files it again with a fixed command and cancels WX-7 on the board, as the row's text asks
    return Case(pol, reg, led, board, "failed_steps", "board:WX-7",
                says={"wake Conductor": "WX-7's command exited 1 on Ann's machine: fix it, file the step again with "
                                        "`step`, and cancel WX-7 on the board."},
                then={"wake Conductor": lambda: board.close_issue("WX-7", "cancelled")})


CASES = {"slots": slots, "machine_held": machine_held, "finished_open": finished_open, "idle_with_work": idle_with_work,
         "idle_wake": idle_wake, "freed_waits": freed_waits, "idle_wakes": idle_wakes, "unstarted": unstarted,
         "failed_steps": failed_steps}


# what these rows named that clears nothing (STK-5364), and why
REFUSED = {("idle_with_work", "clear wait"): "its subject is an agent, with no issue whose wait to clear",
           ("idle_with_work", "wait"): "its subject is an agent, with no issue to wait",
           ("idle_wake", "clear wait"): "as `idle_with_work`",
           ("idle_wake", "wait"): "as `idle_with_work`",
           ("unstarted", "look again"): "the missed start is core.starts' record, which no read of the board drops",
           ("freed_waits", "wake Conductor"): "it reads dispatch's own record of the place given up, which only "
                                              "dispatch writes: the row's `give work` is what clears it"}


@pytest.mark.parametrize("by,act", pairs(CASES))
def test_each_act_a_flow_row_names_clears_its_kind(tmp_path, by, act):
    proves(CASES[by](tmp_path, act), by, act)


@pytest.mark.parametrize("by,act", sorted(REFUSED))
def test_each_act_that_cleared_nothing_is_out_of_its_row_and_refused(tmp_path, by, act):
    refuses(CASES[by](tmp_path, act), by, act)
