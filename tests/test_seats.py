"""Seats (STK-3036): a run that ends on a usage limit holds its seat until the reset, the run it stopped runs again
once after it, and a lend row moves an idle seat to a seat at its limit and back (core.seats, read by core.dispatch,
core.engine, core.health and core.watch).

The error table is mined from the control plane (control plane b01add45, tools/tests/test_usage_limit.py, read
2026-11-09: one line per shape among the 259 failed runs its board recorded to 2026-10-28), and the operating team's pack's
lend rows from its policy/pickup.yml `auto_lend`. The end to end case runs through `watch.run_once` on
test_plan_dispatch.py's Multica-shaped board."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from conftest import FakeBoard, private_pack
from mandately.adapters.base import WritesOff
from mandately.core import control, engine, health, policy, routing, seats
from mandately.core.events import Actor, Event
from mandately.core.ledger import Row, SQLiteLedger, Transition
from fake_http import T0, WS
from test_plan_dispatch import ITEMS, Board, assigned, pass_, planner_call, reg, rules  # noqa: F401 - fixtures

UTC = timezone.utc
AT = datetime(2026, 10, 28, 19, 26, 4, tzinfo=UTC)
SEAT = [   # (error, the reset it names, +2 min): control plane tools/tests/test_usage_limit.py SEAT
    ("You've hit your session limit · resets 9:50pm (UTC)", datetime(2026, 10, 28, 21, 52, tzinfo=UTC)),
    ("You've hit your session limit · resets 3pm (UTC); claude stderr: [claude-code:unrecognized_model] "
     '{"model":"claude-sonnet-5-5","query_source":"sdk"}', datetime(2026, 10, 29, 15, 2, tzinfo=UTC)),
    ("You've hit your weekly limit · resets Oct 30, 4am (UTC)", datetime(2026, 10, 30, 4, 2, tzinfo=UTC)),
    ("You've hit your weekly limit · resets 4am (UTC)", datetime(2026, 10, 29, 4, 2, tzinfo=UTC)),
]
MODEL = "You've reached your Fable limit. Switch to another model to continue."    # the same file's MODEL
OTHER = [   # the same file's OTHER: failures that are no usage limit
    "Issue closed; wakeup disabled",
    "incomplete: content_filter; omp exited with error: exit status 1",
    "task cancelled by server",
    "claude exited with error: signal: killed",
    "claude input/control protocol failed: write |1: file already closed",
    "local_directory worktree: refusing to deliver branch agent/lander-claude-opus-5-5/stk-1: your local edits",
    "429 Your requests to gpt-6-astra for builder in swedencentral have exceeded token rate limit. (rate_limit_exceeded)",
]
LIMIT = "You've hit your session limit · resets 11am (UTC)"     # 2 h after T0 (09:00 UTC): held until 11:02
RESET = T0 + timedelta(hours=2, minutes=2)
SEATS = "seats:\n  build: [Builder]\n  ops: [Tester]\nother_seat: lead\n"
LEND = SEATS + "lend:\n  - {from: ops, to: build}\n"


def stopped_row(error: str):
    from mandately.core.ledger import Row
    return Row(id="board:WX-1/runs/t", kind="run", state="failed", opened=AT, updated=AT, closed=AT,
               data={"error": error})


# --- reading a limit, as the control plane reads it ------------------------------------------------------------------
@pytest.mark.parametrize("error, reset", SEAT, ids=[f"seat-{i}" for i in range(len(SEAT))])
def test_a_seats_limit_names_its_reset(error, reset):
    assert seats.stopped(stopped_row(error)) and seats.model_limit(error) is None
    assert seats.read_reset(error, AT) == reset


def test_a_models_own_limit_names_its_model_and_no_other_failure_is_a_limit():
    assert seats.stopped(stopped_row(MODEL)) and seats.model_limit(MODEL) == "Fable"
    assert seats.read_reset(MODEL, AT) is None                  # it names no reset: FALLBACK times it
    e = "You've hit your weekly Opus limit · resets Oct 30, 9am (UTC)"
    assert seats.model_limit(e) == "Opus" and seats.read_reset(e, AT) == datetime(2026, 10, 30, 9, 2, tzinfo=UTC)
    for e in OTHER:
        assert not seats.stopped(stopped_row(e)) and seats.model_limit(e) is None, e


# --- end to end: the watch holds the seat and runs the stopped run once after the reset ----------------------------
class Rerunning(Board):
    """The board, with Multica's rerun: it queues a new run of the same agent, which no daemon has started yet."""

    def __init__(self) -> None:
        super().__init__()
        self.reruns: list[tuple[str, str]] = []

    def _write(self, method, parts, data, by):
        if parts[3:] == ["rerun"]:
            self.reruns.append((self.key_of(parts[2]), data["task_id"]))
            return {}
        return super()._write(method, parts, data, by)

    def stop(self, key: str, task: str, error: str = LIMIT) -> None:
        """The run `task` on `key` ends on `error`, as Multica's daemon reports a usage limit."""
        r = next(r for r in self.runs[key] if r["id"] == task)
        r.update(status="failed", completed_at=self.tick(), error=error)


def amsterdam(rules: Path) -> policy.PolicySet:
    (rules / "people.yml").write_text((rules / "people.yml").read_text() + "timezone: Europe/Amsterdam\n")
    return policy.load(rules)


def test_a_run_that_ends_on_a_limit_holds_its_seat_until_the_reset_and_runs_once_after_it(rules: Path, reg):
    (rules / "routing.yml").write_text(SEATS)
    pol = amsterdam(rules)
    b, led = Rerunning(), SQLiteLedger()
    b.say("WX-7", "release")
    b.run("WX-7", "t-plan", "a-planner")
    planner_call(pol, reg, b, {"issue": "WX-7", "items": ITEMS})
    pass_(pol, reg, b, led, first=True)
    assert assigned(b) == [("WX-31", "a-builder", None), ("WX-32", "a-tester", None)]

    b.run("WX-31", "t-b1", "a-builder")
    b.stop("WX-31", "t-b1")
    res = pass_(pol, reg, b, led)
    run = led.get("board:WX-31/runs/t-b1")
    assert run.data["seat"] == "build" and run.data["limit"] == {"seat": "build", "model": None,
                                                                 "until": RESET.isoformat()}
    (t,) = [t for t in led.transitions(run.id) if t.rule == seats.LIMIT]
    assert t.reason == ("The run stopped on the build seat's usage limit. Its seat's agents get no new items until "
                        "12:02 on 16 November (Europe/Amsterdam), and it runs again once after the reset.")
    seat = led.get("seat:build")
    assert (seat.kind, seat.state, seat.data["limit"]["until"]) == ("seat", "limited", RESET.isoformat())
    # the Builder's slot is free (its run ended), but its seat is held: WX-33 waits, and nothing runs again yet
    assert res.assigned == 0 and len(assigned(b)) == 2 and b.reruns == []
    assert ("The build seat is at its usage limit until 12:02 on 16 November (Europe/Amsterdam): its agents get no new "
            "items until then.") in res.levers
    now = T0 + timedelta(minutes=b.clock)
    found = {f.kind: f for f in health.check(pol, led, now, now - timedelta(hours=24))}
    assert "failed_runs" not in found                   # deferred work, not a failed try
    assert found["seats"].data["seats"] == [{"seat": "build", "until": RESET.isoformat(), "lent": None, "waiting": 1}]
    assert pass_(pol, reg, b, led).assigned == 0 and b.reruns == []      # still before the reset

    b.clock = (RESET - T0).total_seconds() / 60          # the next pass comes after the reset
    res = pass_(pol, reg, b, led)
    assert b.reruns == [("WX-31", "t-b1")] and res.rerun == 1
    assert res.assigned == 1 and assigned(b)[-1] == ("WX-33", "a-builder", None)
    assert led.get("seat:build").state == "free"
    assert [t.rule for t in led.transitions("seat:build")] == [seats.LIMITED_RULE, seats.RESET]
    (t,) = [t for t in led.transitions(run.id) if t.rule == seats.RERUN]
    assert t.reason == "Started the run t-b1 on WX-31 again: its usage limit has reset."
    assert pass_(pol, reg, b, led).rerun == 0 and b.reruns == [("WX-31", "t-b1")]     # once
    assert seats.waiting(led) == []


def test_without_the_dispatch_write_the_limit_is_recorded_and_nothing_runs_again(rules: Path, reg):
    (rules / "routing.yml").write_text(SEATS)
    pol = amsterdam(rules)
    b, led = Rerunning(), SQLiteLedger()
    b.say("WX-7", "release")
    b.run("WX-7", "t-1", "a-builder")
    b.stop("WX-7", "t-1")
    pass_(pol, reg, b, led, writes=False, first=True)
    assert led.get("seat:build").state == "limited"
    b.clock = (RESET - T0).total_seconds() / 60
    pass_(pol, reg, b, led, writes=False)
    assert b.reruns == [] and led.get("seat:build").state == "free" and len(seats.waiting(led)) == 1


# --- the ledger alone: which stopped runs run again ---------------------------------------------------------------
class Fake(FakeBoard):
    """A board with the two writes core.seats makes: `rerun`, and the env write of its `agents` capability
    (`update_agent`'s `env`) only when `envs` is given. `wrote` keeps each env write: the agent, and the seat's key it
    set (None: taken away, for the runtime's own login)."""

    def __init__(self, envs: bool = True, agents: list[dict] | None = None) -> None:
        self.writes = True
        self.capabilities = frozenset({"agents", "runs"} if envs else {"runs"})
        self.reruns: list[tuple[str, str]] = []
        self.wrote: list[tuple[str, str | None]] = []
        self.env: dict[str, dict[str, str]] = {}
        self.listed = BOARD_AGENTS if agents is None else agents

    def rerun(self, ref: str, run_id: str) -> None:
        self.reruns.append((ref, run_id))

    def agents(self) -> list[dict]:
        return self.listed

    def update_agent(self, agent_id: str, instructions=None, description=None, model=None, skills=None,
                     env=None) -> None:
        have = self.env.setdefault(agent_id, {})
        change = env(dict(have))
        for k, v in change.items():
            if v is None:
                have.pop(k, None)
            else:
                have[k] = v
        self.wrote.append((agent_id, change[seats.SEAT_VARIABLE]))


AGENTS = {"Builder": "multica-agent:a-builder", "Tester": "multica-agent:a-tester"}
# the board's agents as `agents()` lists them: "Builder Claude" is no Builder, whatever its name says (STK-3100)
BOARD_AGENTS = [{"id": "a-builder", "actor": "multica-agent:a-builder", "name": "Builder"},
                {"id": "a-tester", "actor": "multica-agent:a-tester", "name": "Tester"},
                {"id": "a-planner", "actor": "multica-agent:a-planner", "name": "Planner"},
                {"id": "a-claude", "actor": "multica-agent:a-claude", "name": "Builder Claude"}]


def ran(pol, led, issue: str, task: str, agent: str, start: datetime, end: datetime | None = None,
        error: str | None = None) -> str:
    """An agent's run on `issue`, through the engine, as the board reports it; ended on `error` when given."""
    who = Actor(AGENTS[agent], agent, "agent")
    data = {"job_id": task, "request": issue, "agent": who.id, "runner": "multica"}
    unit = f"{issue}/runs/{task}"
    engine.apply(Event("board", "run.started", start, unit, who, data, id=f"run:{task}:started"), pol, led)
    if end is not None:
        fin = {**data, "outcome": "failed" if error else "ok", **({"error": error} if error else {})}
        engine.apply(Event("board", "run.finished", end, unit, who, fin, id=f"run:{task}:finished"), pol, led)
    return f"board:{unit}"


def ledger_policy(rules: Path, text: str) -> policy.PolicySet:
    (rules / "routing.yml").write_text(text)
    return amsterdam(rules)


def test_a_stopped_run_is_settled_once_when_its_issue_closed_or_its_agent_ran_since(rules: Path):
    pol, led, b = ledger_policy(rules, SEATS), SQLiteLedger(), Fake()
    closed = ran(pol, led, "WX-40", "t-c", "Builder", T0, T0 + timedelta(minutes=5), LIMIT)
    engine.apply(Event("board", "issue.created", T0, "WX-40", Actor("u-ann", "Ann", "person"),
                       {"title": "Done", "status": "done"}, id="WX-40:created"), pol, led)
    row = led.get("board:WX-40")
    row.closed = T0 + timedelta(minutes=10)
    led.put(row)
    newer = ran(pol, led, "WX-41", "t-n", "Builder", T0, T0 + timedelta(minutes=5), LIMIT)
    ran(pol, led, "WX-41", "t-n2", "Builder", T0 + timedelta(minutes=30))     # a person woke it again
    res = seats.run(b, pol, led, RESET)
    assert b.reruns == [] and res.rerun == 0
    why = {r: [t.reason for t in led.transitions(r) if t.rule == seats.RERUN] for r in (closed, newer)}
    assert why == {closed: ["The run t-c does not run again: its issue is closed."],
                   newer: ["The run t-n does not run again: a newer run of its agent on its issue started since "
                           "(board:WX-41/runs/t-n2)."]}
    seats.run(b, pol, led, RESET + timedelta(minutes=5))
    assert sum(1 for r in (closed, newer) for t in led.transitions(r) if t.rule == seats.RERUN) == 2     # once each


def test_a_models_limit_holds_no_seat_and_its_run_waits_for_its_own_reset(rules: Path):
    pol, led, b = ledger_policy(rules, SEATS), SQLiteLedger(), Fake()
    end = T0 + timedelta(minutes=5)
    rid = ran(pol, led, "WX-42", "t-m", "Builder", T0, end, MODEL)
    seats.run(b, pol, led, end + timedelta(minutes=1))
    assert led.get(rid).data["limit"] == {"seat": None, "model": "Fable", "until": (end + seats.FALLBACK).isoformat()}
    assert led.get("seat:build") is None and seats.held("build", led, end) is None and b.reruns == []
    seats.run(b, pol, led, end + seats.FALLBACK)
    assert b.reruns == [("WX-42", "t-m")]


def test_a_limit_read_long_after_its_reset_runs_nothing_again(rules: Path):
    pol, led, b = ledger_policy(rules, SEATS), SQLiteLedger(), Fake()
    rid = ran(pol, led, "WX-43", "t-o", "Builder", T0, T0 + timedelta(minutes=5), LIMIT)
    seats.run(b, pol, led, T0 + timedelta(days=3))      # a baseline replays an old limit
    assert b.reruns == [] and led.get("seat:build") is None        # nothing held, it reset long ago
    (t,) = [t for t in led.transitions(rid) if t.rule == seats.RERUN]
    assert t.reason == ("The run t-o does not run again: its limit reset at 12:02 on 16 November (Europe/Amsterdam), "
                        "over a day ago.")


def control_word(led, rule: str, at: datetime, key: str = "WX-9") -> None:
    """A person's word on the control issue `key`, as the engine records it: `control.pause`, `.stop` or `.resume`."""
    led.set_mark(control.MARK, key)
    if led.get(f"board:{key}") is None:
        led.put(Row(f"board:{key}", "request", "filed", T0, T0))
    led.record(Transition(f"board:{key}", at, "filed", "u-ann", "person", from_state="filed",
                          event=f"ctl:{rule}@{at.isoformat()}", verdict="proceed", rule=rule, reason=rule))


@pytest.mark.parametrize("klass, now", [(None, []), ("expedite", [("WX-44", "t-p")])])
def test_stk_3669_a_stopped_run_waits_out_a_standing_pause_unless_its_work_is_expedite(rules: Path, klass, now):
    """STK-3669's run stopped on a limit was started again at 00:02:30Z on 2026-11-19, under the owner's pause of
    11-18 14:11Z, which stood until 11-19 09:21Z. The control plane's guard let a pause start expedite work only
    (cp/controlrows.py:67 `may_run`); core.rerun reads the same lever before it starts a run (`_stopped`). The run
    waits, unsettled, and starts once the pause is lifted."""
    pol, led, b = ledger_policy(rules, SEATS), SQLiteLedger(), Fake()
    ran(pol, led, "WX-44", "t-p", "Builder", T0, T0 + timedelta(minutes=5), LIMIT)
    if klass:
        row = led.get("board:WX-44") or Row("board:WX-44", "request", "building", T0, T0)
        row.data.setdefault("metadata", {})["class"] = klass
        led.put(row)
    control_word(led, control.PAUSE, T0 + timedelta(minutes=10))
    seats.run(b, pol, led, RESET + timedelta(minutes=1))
    assert b.reruns == now
    if now:
        return
    assert seats.waiting(led) and not [t for t in led.transitions("board:WX-44/runs/t-p") if t.rule == seats.RERUN]
    control_word(led, control.RESUME, RESET + timedelta(minutes=30))
    seats.run(b, pol, led, RESET + timedelta(minutes=31))
    assert b.reruns == [("WX-44", "t-p")]


def test_a_stopped_run_waits_out_a_hold_on_its_tree_and_runs_once_it_lifts(rules: Path):
    """The one rule for every run Mandately stops (core.control `again`, STK-4262): a `hold` on the request above the
    run's issue holds its rerun as a hold on the control issue does, as the control plane re-ran only work that was
    released (tools/release_guard.py:578-592 `rerun_due`). Before, the run started again on its held tree."""
    pol, led, b = ledger_policy(rules, SEATS), SQLiteLedger(), Fake()
    led.put(Row("board:WX-7", "request", "building", T0, T0))
    led.put(Row("board:WX-46", "request", "building", T0, T0, data={"parent": "WX-7"}))
    ran(pol, led, "WX-46", "t-h", "Builder", T0, T0 + timedelta(minutes=5), LIMIT)

    def said(word: str, at: datetime) -> None:
        led.record(Transition("board:WX-7", at, "building", "u-ann", "person", from_state="building",
                              event=f"ann:{word}@{at.isoformat()}", verdict="proceed", rule=f"command.{word}",
                              reason=word))
    said("hold", T0 + timedelta(minutes=10))
    seats.run(b, pol, led, RESET + timedelta(minutes=1))
    assert b.reruns == [] and seats.waiting(led)        # unsettled: it waits for the release
    said("release", RESET + timedelta(minutes=20))
    seats.run(b, pol, led, RESET + timedelta(minutes=21))
    assert b.reruns == [("WX-46", "t-h")]


# --- the lend ---------------------------------------------------------------------------------------------------------
BUILD_KEY, OPS_KEY = "sk-build-1", "sk-ops-1"


@pytest.fixture
def keys(tmp_path: Path) -> list[Path]:
    """The seats' key files, as MANDATELY_SEAT_TOKENS names them (core.seats `files`): none for the other seat, lead."""
    out = []
    for seat, key in (("build", BUILD_KEY), ("ops", OPS_KEY)):
        out.append(tmp_path / f"{seat}.token")
        out[-1].write_text(key + "\n")
    return out


def test_an_idle_seat_is_lent_to_a_seat_at_its_limit_and_given_back_at_the_reset(rules: Path, keys: list[Path]):
    pol, led, b = ledger_policy(rules, LEND), SQLiteLedger(), Fake()
    end = T0 + timedelta(minutes=5)
    stopped = ran(pol, led, "WX-44", "t-1", "Builder", T0, end, LIMIT)
    res = seats.run(b, pol, led, end + timedelta(minutes=1), keys)
    # lent: the Builder's agents move onto the ops seat, and the run the limit stopped runs again on the same pass
    assert b.wrote == [("a-builder", OPS_KEY)] and b.reruns == [("WX-44", "t-1")]
    ops = led.get("seat:ops")
    assert ops.state == "lent" and ops.data["lent"]["to"] == "build" and ops.data["lent"]["until"] == RESET.isoformat()
    (t,) = [t for t in led.transitions("seat:ops") if t.rule == seats.LENT_RULE]
    assert t.reason == ("The build seat is at its usage limit until 12:02 on 16 November (Europe/Amsterdam): its "
                        "agents run on the ops seat until then, by routing.yml lend[0] (ops to build), and go back by "
                        "themselves.")
    assert seats.held("build", led, end) is None and seats.on("build", led) == "ops"
    assert res.lines == ["The ops seat runs the build seat's agents until 12:02 on 16 November (Europe/Amsterdam)."]
    assert led.get(stopped).data["limit"]["rerun"]
    kept = repr([(r.data, [t.reason for t in led.transitions(r.id)]) for r in led.rows()])
    assert OPS_KEY not in kept and BUILD_KEY not in kept           # the seat's key is never written anywhere

    # a run the Builder starts while lent uses the ops seat: a limit it hits is the ops seat's, and holds both
    later = ran(pol, led, "WX-45", "t-2", "Builder", end + timedelta(minutes=10), end + timedelta(minutes=20),
                "You've hit your session limit · resets 1pm (UTC)")
    assert led.get(later).data["seat"] == "ops"
    seats.run(b, pol, led, end + timedelta(minutes=21), keys)
    assert seats.held("build", led, end + timedelta(minutes=21)) == seats.held("ops", led, end + timedelta(minutes=21))
    assert seats.held("ops", led, end + timedelta(minutes=21)) == T0 + timedelta(hours=4, minutes=2)

    # at the build seat's reset its agents go back to it
    seats.run(b, pol, led, RESET, keys)
    assert b.wrote == [("a-builder", OPS_KEY), ("a-builder", BUILD_KEY)]
    ops = led.get("seat:ops")
    assert "lent" not in ops.data and ops.state == "limited"      # its own limit stands
    (t,) = [t for t in led.transitions("seat:ops") if t.rule == seats.RETURNED]
    assert t.reason == "The build seat's agents are back on the build seat: its limit has reset."
    assert seats.on("build", led) == "build" and seats.held("build", led, RESET) is None
    assert led.get(ran(pol, led, "WX-46", "t-3", "Builder", RESET + timedelta(minutes=1))).data["seat"] == "build"


def test_the_seat_a_lend_is_to_is_read_from_its_data_never_its_event_id(rules: Path, keys: list[Path], tmp_path):
    """STK-3335: the lend's record carries the seat it is to (`to`); the seat a run used reads it, with no value in any
    event id, and from the same ledger made old and migrated."""
    from conftest import aged
    pol, led, b = ledger_policy(rules, LEND), SQLiteLedger(tmp_path / "new.db"), Fake()
    end = T0 + timedelta(minutes=5)
    ran(pol, led, "WX-44", "t-1", "Builder", T0, end, LIMIT)
    seats.run(b, pol, led, end + timedelta(minutes=1), keys)
    (t,) = [t for t in led.transitions("seat:ops") if t.rule == seats.LENT_RULE]
    assert t.data == {"to": "build"}
    when = end + timedelta(minutes=10)
    assert seats.at("build", led, when) == "ops" and seats.at("build", aged(led, tmp_path / "old.db"), when) == "ops"
    led.db.execute("UPDATE transitions SET event = 'x:' || seq WHERE rule = ?", (seats.LENT_RULE,))
    led.db.commit()
    assert seats.at("build", led, when) == "ops" and seats.at("ops", led, when) == "ops"


def test_a_seat_is_lent_only_when_idle_free_and_the_limit_is_short(rules: Path, keys: list[Path]):
    pol, led, b = ledger_policy(rules, LEND), SQLiteLedger(), Fake()
    end = T0 + timedelta(minutes=5)
    ran(pol, led, "WX-47", "t-busy", "Tester", T0)               # a run on the ops seat is going
    ran(pol, led, "WX-48", "t-1", "Builder", T0, end, LIMIT)
    seats.run(b, pol, led, end, keys)
    assert b.wrote == [] and seats.held("build", led, end) == RESET
    ran(pol, led, "WX-47", "t-busy", "Tester", T0, end + timedelta(minutes=1))    # it ends: the ops seat is idle
    seats.run(b, pol, led, end + timedelta(minutes=2), keys)
    assert b.wrote == [("a-builder", OPS_KEY)]

    pol, led, b = ledger_policy(rules, LEND), SQLiteLedger(), Fake()
    ran(pol, led, "WX-49", "t-w", "Builder", T0, end, "You've hit your weekly limit · resets Nov 18, 4am (UTC)")
    seats.run(b, pol, led, end, keys)
    assert b.wrote == [] and seats.held("build", led, end)       # a weekly limit is never lent


def test_stk_4843_a_deputys_seat_is_never_lent(rules: Path, keys: list[Path]):
    """The ops seat is a person's deputy's (people.yml `deputy`, core.deputies): idle, with the build seat at its limit
    and a lend row from it, it lends nothing, and the build seat's agents stay held."""
    from test_plan_dispatch import ANN
    (rules / "people.yml").write_text((rules / "people.yml").read_text() +
                                      f"deputy:\n  {ANN}: {{board: deputy-ann, zone: deputies, seat: ops}}\n")
    pol, led, b = ledger_policy(rules, LEND), SQLiteLedger(), Fake()
    end = T0 + timedelta(minutes=5)
    ran(pol, led, "WX-44", "t-1", "Builder", T0, end, LIMIT)
    seats.run(b, pol, led, end + timedelta(minutes=1), keys)
    assert b.wrote == [] and seats.lend_to("build", led) is None and seats.held("build", led, end) == RESET


def test_a_board_that_cannot_move_seats_lends_nothing_and_says_so(rules: Path, keys: list[Path]):
    pol, led, b = ledger_policy(rules, LEND), SQLiteLedger(), Fake(envs=False)
    end = T0 + timedelta(minutes=5)
    ran(pol, led, "WX-50", "t-1", "Builder", T0, end, LIMIT)
    res = seats.run(b, pol, led, end, keys)
    assert led.get("seat:ops") is None and seats.held("build", led, end) == RESET and b.reruns == []
    assert res.lines == [
        "The build seat is at its usage limit until 12:02 on 16 November (Europe/Amsterdam). Nothing is lent: your "
        "board cannot move a seat's agents, which routing.yml lend[0] (ops to build) needs.",
        "The build seat is at its usage limit until 12:02 on 16 November (Europe/Amsterdam): its agents get no new "
        "items until then."]


def test_a_lend_row_removed_gives_the_seat_back_and_its_own_limit_holds_again(rules: Path, keys: list[Path]):
    pol, led, b = ledger_policy(rules, LEND), SQLiteLedger(), Fake()
    end = T0 + timedelta(minutes=5)
    ran(pol, led, "WX-51", "t-1", "Builder", T0, end, LIMIT)
    seats.run(b, pol, led, end, keys)
    assert seats.held("build", led, end) is None
    pol = ledger_policy(rules, SEATS)
    seats.run(b, pol, led, end + timedelta(minutes=1), keys)
    assert b.wrote == [("a-builder", OPS_KEY), ("a-builder", BUILD_KEY)]
    assert seats.held("build", led, end + timedelta(minutes=1)) == RESET
    (t,) = [t for t in led.transitions("seat:ops") if t.rule == seats.RETURNED]
    assert t.reason == ("The build seat's agents are back on the build seat: the lend row is gone from routing.yml, "
                        "and its own limit stands until 12:02 on 16 November (Europe/Amsterdam).")


def test_the_agents_moved_are_those_routing_yml_puts_on_the_seat_never_a_guess_from_their_names(rules, keys):
    """A hand return that matched agents by a word in their names moved none once they had plain names (STK-3100,
    STK-3042 B38). Mandately names the board's agents routing.yml puts on the seat (`seat_of`)."""
    pol, led, b = ledger_policy(rules, LEND), SQLiteLedger(), Fake()
    end = T0 + timedelta(minutes=5)
    ran(pol, led, "WX-60", "t-1", "Builder", T0, end, LIMIT)
    seats.run(b, pol, led, end, keys)
    seats.run(b, pol, led, RESET, keys)
    assert b.wrote == [("a-builder", OPS_KEY), ("a-builder", BUILD_KEY)]


def test_the_other_seats_agents_go_back_to_their_runtimes_own_login(rules: Path, keys: list[Path]):
    """`other_seat` is the seat of every agent no seat lists: they run on their runtime's own login, so a move back
    onto it says so, and the connection takes the lent key away unless it holds one for that seat."""
    pol, led, b = ledger_policy(rules, SEATS + "lend:\n  - {from: ops, to: lead}\n"), SQLiteLedger(), Fake()
    end = T0 + timedelta(minutes=5)
    stopped = led.get(ran(pol, led, "WX-61", "t-1", "Builder", T0, end, LIMIT))
    stopped.data["seat"] = "lead"                       # a run of an agent no seat lists
    led.put(stopped)
    seats.record(pol, led, end)
    seats.run(b, pol, led, end, keys)
    seats.run(b, pol, led, RESET, keys)
    assert b.wrote == [("a-planner", OPS_KEY), ("a-claude", OPS_KEY), ("a-planner", None), ("a-claude", None)]


def test_a_seat_no_agent_of_the_board_is_on_is_not_lent_and_the_pass_says_so(rules: Path, keys: list[Path]):
    pol, led, b = ledger_policy(rules, LEND), SQLiteLedger(), Fake(agents=[BOARD_AGENTS[1]])
    end = T0 + timedelta(minutes=5)
    ran(pol, led, "WX-62", "t-1", "Builder", T0, end, LIMIT)
    res = seats.run(b, pol, led, end, keys)
    assert b.wrote == [] and led.get("seat:ops") is None and seats.held("build", led, end) == RESET
    assert res.failed == ["The ops seat was not lent to the build seat: no agent on your board is on the build seat "
                          "by routing.yml"]


def test_a_lend_that_fails_part_way_gives_back_what_it_moved_and_is_tried_again(rules: Path, keys: list[Path]):
    """No row says a seat is lent until every agent moved, so what a failed lend moved goes back on the same pass, as
    a lend that cannot be recorded is given back."""
    pol, led, b = ledger_policy(rules, LEND), SQLiteLedger(), Fake()
    calls = []

    def flaky(agent, env=None):
        calls.append((agent, env({})[seats.SEAT_VARIABLE]))
        if len(calls) == 1:
            raise RuntimeError("multica: HTTP 502 on the second agent")
    b.update_agent = flaky
    end = T0 + timedelta(minutes=5)
    ran(pol, led, "WX-63", "t-1", "Builder", T0, end, LIMIT)
    res = seats.run(b, pol, led, end, keys)
    assert calls == [("a-builder", OPS_KEY), ("a-builder", BUILD_KEY)] and led.get("seat:ops") is None
    assert res.failed == ["The ops seat was not lent to the build seat: multica: HTTP 502 on the second agent"]
    seats.run(b, pol, led, end + timedelta(minutes=1), keys)
    assert calls[-1] == ("a-builder", OPS_KEY) and led.get("seat:ops").state == "lent"


# --- a move on Multica: core.seats decides what a seat is, the board sets the agent's env ------------------------------
ENV = {"CLAUDE_CODE_OAUTH_TOKEN": "sk-build-0", "EDITOR": "vim",
       "OTEL_RESOURCE_ATTRIBUTES": "team.seat=build,team.agent=lander"}


def seat_board(tmp_path: Path, env: dict | None = None, writes: bool = True, **files: str):
    """Multica, and each seat's key in a file `<seat>.token`, as MANDATELY_SEAT_TOKENS names them (core.seats `files`)."""
    from fake_http import board as multica_board, multica_routes
    named = []
    for seat, key in files.items():
        f = tmp_path / f"{seat}.token"
        f.write_text(key + "\n")
        named.append(str(f))
    routes = multica_routes()
    routes["/api/agents/a-lander/env"] = {"custom_env": dict(ENV if env is None else env)}
    b, fake = multica_board(routes, writes=writes)
    return b, fake, seats.files(":".join(named))


def test_multica_moves_an_agent_onto_another_seats_key_and_keeps_every_other_key(tmp_path):
    """A seat is the key in an agent's custom env (CLAUDE_CODE_OAUTH_TOKEN), which Multica replaces whole: every other
    key goes back as `****`, which Multica keeps as it is, and a `seat` in its telemetry names the new seat."""
    b, fake, keys = seat_board(tmp_path, build="sk-build-1", ops="sk-ops-1")
    seats.move(b, "ops", ["a-lander"], keys)
    assert fake.sent == [("PUT", "/api/agents/a-lander/env", {"workspace_id": WS}, {"custom_env": {
        "EDITOR": "****", "OTEL_RESOURCE_ATTRIBUTES": "team.seat=ops,team.agent=lander",
        "CLAUDE_CODE_OAUTH_TOKEN": "sk-ops-1"}})]
    seats.move(b, "build", ["a-lander"], keys)
    assert fake.sent[-1][3]["custom_env"]["CLAUDE_CODE_OAUTH_TOKEN"] == "sk-build-1"


def test_multica_takes_the_key_away_for_the_runtimes_own_login_and_keeps_a_value_it_cannot_read(tmp_path):
    b, fake, keys = seat_board(tmp_path, env={"CLAUDE_CODE_OAUTH_TOKEN": "****", "OTEL_RESOURCE_ATTRIBUTES": "****"},
                               ops="sk-ops-1")
    seats.move(b, "lead", ["a-lander"], keys, own_login=True)        # no lead.token: the runtime's own login
    assert fake.sent[-1][3] == {"custom_env": {"OTEL_RESOURCE_ATTRIBUTES": "****"}}


def test_nothing_moves_without_the_seats_key(tmp_path):
    b, fake, keys = seat_board(tmp_path, ops="sk-ops-1")
    with pytest.raises(LookupError, match="no key for the build seat: MANDATELY_SEAT_TOKENS names no build.token"):
        seats.move(b, "build", ["a-lander"], keys)        # not the other seat: a missing file is no login of its own
    b, fake, keys = seat_board(tmp_path)
    with pytest.raises(LookupError, match="MANDATELY_SEAT_TOKENS names no file"):
        seats.move(b, "ops", ["a-lander"], keys)
    (tmp_path / "ops.token").write_text("\n")
    with pytest.raises(LookupError, match="holds no key for the ops seat"):
        seats.move(b, "ops", ["a-lander"], seats.files(str(tmp_path / "ops.token")))
    assert fake.sent == []
    b, fake, keys = seat_board(tmp_path, writes=False, ops="sk-ops-1")
    with pytest.raises(WritesOff):
        seats.move(b, "ops", ["a-lander"], keys)
    assert fake.sent == []


def test_multica_says_when_the_board_refuses_its_login_the_agents_env(tmp_path):
    """Multica lets only an agent's owner or a workspace owner or admin read or change its custom env."""
    from mandately.adapters.base import NotAllowed
    b, fake, keys = seat_board(tmp_path, ops="sk-ops-1")
    real = fake.__call__

    def refuse(method, url, headers, body):
        return (403, {}, b'{"error": "forbidden"}') if url.split("?")[0].endswith("/env") else \
            real(method, url, headers, body)
    b.http.transport = refuse
    with pytest.raises(NotAllowed, match="this login may not change this agent's env"):
        seats.move(b, "ops", ["a-lander"], keys)


# --- the rules -------------------------------------------------------------------------------------------------------
def test_the_private_pack_lends_the_ops_seat_as_the_control_plane_does():
    """control plane policy/pickup.yml auto_lend (b01add45): max_hours 5, seats [lead, build], the lead seat first."""
    rules = routing.parse((private_pack() / "routing.yml").read_text())
    assert [(x.lender, x.to, x.max_hours) for x in rules.lend] == [("ops", "lead", 5.0), ("ops", "build", 5.0)]


@pytest.mark.parametrize("text, said", [
    ("lend: {from: ops}\n", "routing.yml: `lend` is a list of rows"),
    (SEATS + "lend:\n  - ops\n", "routing.yml: lend[0] is a mapping"),
    (SEATS + "lend:\n  - {from: ops, to: build, seat: x}\n", "routing.yml: lend[0]: `seat` is not a key here"),
    (SEATS + "lend:\n  - {to: build}\n", "routing.yml: lend[0] names a seat in `from`"),
    (SEATS + "lend:\n  - {from: ops, to: night}\n", "routing.yml: lend[0].to is night, which is no seat this file"),
    (SEATS + "lend:\n  - {from: ops, to: ops}\n", "routing.yml: lend[0] lends ops to itself"),
    (SEATS + "lend:\n  - {from: ops, to: lead, max_hours: 0}\n", "routing.yml: lend[0].max_hours is a number"),
])
def test_a_mistake_in_a_lend_row_names_the_file_and_the_key(rules: Path, text: str, said: str):
    (rules / "routing.yml").write_text(text)
    with pytest.raises(policy.PolicyError) as e:
        policy.load(rules)
    assert said in str(e.value)


def test_the_other_seat_may_borrow_and_lend():
    rules = routing.parse(SEATS + "lend:\n  - {from: ops, to: lead, max_hours: 2.5}\n")
    assert rules.lend == (routing.Lend(0, "ops", "lead", 2.5),)
    assert rules.lend[0].name == "routing.yml lend[0] (ops to lead)"
