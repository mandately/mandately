"""Mandately's own moves on a request that holds its slot wake the agent whose move it is, or name what the work waits
on, so `slots` never stands in for the wake (STK-5802).

`slots` (heals.yml, core.health `_slot_holds`) found two requests idle again and again, each time just after an event of
Mandately's own moved their work to an agent's move and woke no one:
1. STK-5136: lifecycle.yml `repeats` opened the closed request again at 08:01Z and 19:09Z on 2026-12-09 and 13:42Z on
   12-10 with a comment that mentioned no one, and the request held its slot from an old admission.
2. STK-5171: its item STK-5401's change failed its box check at 16:54Z and 23:48Z on 2026-12-13, at a head the
   Conductor had passed. The operating team's `reactions.box` keeps its wake while a person's step is open on the work
   (`person_waits`: STK-5456 was), but core.selection `change_wait` read every failed box check as the builder's, so the
   family read idle, and `slots` woke the Conductor at 22:58Z and 05:53Z.

So these walk what moves such a request, from the engine's own tables rather than those two times: every row of the
`change.waits` reactions the pack loads, each reason it reads (a box check at each of its verdicts), before its wake is
due, when it is, and with each hold it names standing; and every move lifecycle.yml `repeats` makes on its request as
its row goes through its states. After each, the same pass wakes the agent whose move it is (the row's verdict is
`act`, or the board was woken), or core.health `_named_wait` names the wait and `slots` leaves the request out. A row or
a hold added later is walked too.

Every name and time here is made up for the test."""
from __future__ import annotations

import dataclasses
from datetime import timedelta

import pytest

from fake_http import T0
from mandately.core import (checks, control, engine, gate, health, heals, integrator, policy, reactions, repeats,
                            review, roles, selection, steward, watch)
from mandately.core.events import Actor
from mandately.core.ledger import Row, SQLiteLedger, Transition
from test_plan_dispatch import ANN, PACKS, rules, selecting  # noqa: F401 - `rules` is a fixture
from test_headline_health import AGENT, apply
from test_repeats import Filing, seen

PARAMS = {"wip": 6, "slot_limit_h": 1, "waits_on_no_agent": {"kinds": ["step"],
                                                            "changes": ["look", "go", "box", "pending"]}}
SHA = "a1b2c3d" * 5 + "a1b2c"
CHANGE = "git:wexby/api#61"
ADMITTED = T0 - timedelta(hours=10)                 # long past `slot_limit_h`: `slots` reads it the minute it idles
PLANNER = Actor("multica-agent:a-planner", "Planner", "agent")
REVIEWER = Actor("multica-agent:a-reviewer", "Reviewer", "agent")


def readers(why: str) -> list:
    """The `change.waits` rows of the default pack that read reason `why`."""
    return [r for r in policy.load(PACKS / "default").reactions if r.on == "change.waits" and why in r.why]


def walked() -> list[tuple[str, str, str, str | None]]:
    """(row, reason, the box check's conclusion, a hold made to stand or None) for each reason of core.policy
    CHANGE_WAITS a `change.waits` row of the default pack reads, each such row, a box check at each of its verdicts, and
    each hold any of its rows names `not`: read from the engine's list and the pack it loads, so a reason, a row or a
    hold added to them is walked too (a reason no row reads: `test_every_reason_a_change_waits_for_is_answered`)."""
    out = []
    for why in policy.CHANGE_WAITS:
        for r in readers(why):
            holds = sorted({n for row in r.rows for n, want in map(selection.term, row["when"])
                            if not want and n in reactions.HOLDS})
            for concl in ("pending", "failure", "record") if why == "box" else ("pending",):
                out += [(r.key, why, concl, h) for h in (None, *holds)]
    return out


def family(why: str, concl: str, key: str = "k2") -> SQLiteLedger:
    """WX-7 admitted ten hours ago and planned onto WX-31, built by the Builder, whose one change waits at its head for
    `why` since T0 (a forge's reason under a passed merge check, else the check's own, its box at `concl`: `record`, a
    record run's pass, waits as `pending` does, core.gate `_box_waits`; its box check's key `key`)."""
    led = SQLiteLedger()
    led.put(Row("board:WX-7", "request", "building", ADMITTED, ADMITTED, impact="D", data={
        "plan": [{"key": "WX-31", "title": "Build it", "role": "Builder", "order": 1}], "route": {"kind": "request"},
        "admission": {"verdict": "admit", "at": ADMITTED.isoformat()}, "metadata": {"ledger_kind": "request"},
        "planning": {"agent": PLANNER.id, "name": PLANNER.name}}))
    led.put(Row("board:WX-31", "request", "built", ADMITTED, ADMITTED, impact="D", data={
        "parent": "WX-7", "route": {"kind": "request"}, "metadata": {"ledger_kind": "build"},
        "assignee": "multica-agent:a-builder", "assignee_type": "agent"}))
    forge = why in policy.FORGE_WAITS
    judged = {"sha": SHA, "conclusion": "success" if forge else "pending" if concl == "record" else concl,
              "why": "passed" if forge else why, "since": T0.isoformat(),
              **({"waits": {"why": why, "detail": "", "since": T0.isoformat()}} if forge else {}),
              **({"box": {"asked": True, "verify": "record.sh" if concl == "record" else "check.sh", "shots": None,
                          "verdict": {"failure": "fail", "record": "pass"}.get(concl), "key": key,
                          **({"record": "llm-replay"} if concl == "record" else {})}} if why == "box" else {})}
    led.put(Row(CHANGE, "land", "open", T0, T0, refs=["board:WX-31"], data={
        "repo": "wexby/api", "number": 61, "head_sha": SHA, "issue": "WX-31", "judged": judged}))
    return led


def ran_before(pol, led) -> None:
    """Every row and the executor first ran a day before: what happens from T0 is theirs to act on."""
    led.set_mark(reactions.FIRST, (T0 - timedelta(days=1)).isoformat())
    for r in pol.reactions:
        reactions.row_first(r, led, T0 - timedelta(days=1), T0 - timedelta(days=1))


def acts(pol, reg, led, now, on: str = "change.waits") -> list[str]:
    """The rows on fact `on` whose wake this pass makes, read as `reactions.run` reads them, with the register's agents
    on the board."""
    agents = {g.agent.lower(): Actor(f"multica-agent:{g.agent}", g.agent, "agent") for g in reg if g.agent}
    x = reactions._Pass(None, pol, led, reg, now, control.Levers(), None, None, None, lambda: agents, None)
    return [r.key for r in pol.reactions if r.on == on for f in reactions.FACTS[r.on].read(r, x)
            if reactions.verdict(r, f, x, T0 - timedelta(days=1))[0] == "act"]


def idle(pol, led, now) -> bool:
    return "board:WX-7" in [rid for _, rid, _, run in health._slot_holds(pol, led, now) if not run]


@pytest.mark.parametrize("row, why, concl, hold", walked(), ids=lambda v: str(v))
def test_each_change_waits_row_wakes_the_agent_or_names_the_wait_at_every_moment(rules, monkeypatch, row, why, concl,
                                                                                  hold):
    """Before its `after_min`, when its wake is due and while a hold it names keeps it: each `change.waits` row either
    makes its wake in this pass or the work is named as waiting (on Mandately's wake to come, or on what the hold
    names), and `slots` names the request idle only where a wake went out. STK-5401's box FAIL kept by
    `person_waits`, and any red, conflict or refusal inside its hour, read as idle with no one woken before (`slots`
    found such families the minute they idled, their admission being old)."""
    pol, reg = selecting(rules, PARAMS)
    if hold is not None:                                # the hold stands, whatever its reader would read here
        monkeypatch.setitem(reactions.HOLDS, hold, lambda f, x: True)
    (r,) = [r for r in pol.reactions if r.key == row]
    for minutes in (1, r.after_min + 1):
        led = family(why, concl)
        ran_before(pol, led)
        now = T0 + timedelta(minutes=minutes)
        woke = acts(pol, reg, led, now)
        assert woke or not idle(pol, led, now), f"{row} on {why} at {minutes} min: idle, and no one woken"
        named = health._named_wait(led.get("board:WX-31"), [], pol, led, now.date().isoformat(), now=now)
        assert woke or named, f"{row} on {why} at {minutes} min: no wake and no named wait"
        if hold is not None and hold != "box_due":     # kept by it: never woken, always named
            assert not woke and named


# --- every reason a change waits for (core.policy CHANGE_WAITS), whatever reads it -----------------------------------
def asked(needs: str, change: bool = True):
    """An open ask of a person for `needs` on WX-31, naming the change or not: the merge check's ask (core.watch), or the
    review's past its rounds (core.review `rounds_ask`), which is on the issue."""
    def put(led) -> None:
        led.put(Row(f"ask:{needs}", "ask", "open", T0, T0, refs=["board:WX-31"],
                    data={"needs": needs, **({"change": CHANGE.removeprefix("git:")} if change else {})}))
    return put


def marked(key: str, value: str):
    """WX-31's board metadata `key` (core.playbooks WAIT_MARKS) set to `value`."""
    def put(led) -> None:
        row = led.get("board:WX-31")
        row.data["metadata"][key] = value
        led.put(row)
    return put


def said_hold(on: str):
    """A person's `hold` on `on` (core.engine HOLD) that stands."""
    def put(led) -> None:
        led.record(Transition(on, T0, led.get(on).state, ANN, "person", event=f"hold:{on}", verdict="proceed",
                              rule=engine.HOLD, reason="hold"))
    return put


# A person's wait: what the merge check (core.gate) or the review reads for it, set up on the ledger. `_named_wait`
# names the work as waiting on that person, and nobody is woken.
PERSONS = {"go": asked("go"), "look": asked("test", change=False), "consent": asked("release"),
           "rounds": asked("release", change=False), "land_after": marked("land_after", "2026-12-31"),
           "parked": marked("parked", "Parked: waits on the vendor's fix"), "trial": marked("public_pr", "wexby/api#9"),
           "hold": said_hold("board:WX-31"), "held": said_hold("board:WX-7")}


def reviewing(pol, led, board, now) -> list:
    """The merge check waits for a review and carries its request, which the watch posts as a wake of the Reviewer
    (core.gate `_for_review`, core.watch `_request_review`)."""
    check = gate._for_review(CHANGE.removeprefix("git:"), "WX-31", SHA, pol, led)
    assert check.why == "review" and check.review is not None
    watch._request_review(check.review, board, pol, led, watch.PassResult(), (), now)
    return board.woken


def stewarding(pol, led, board, now) -> list:
    """A change that waits for the owner's go on paths the Steward decides carries the Steward's request (core.gate
    `_for_steward`), which the watch posts as a wake of the Steward (core.watch `_request_steward`)."""
    pol = dataclasses.replace(pol, steward=policy.Steward(REVIEWER.id, ("*",)))
    watch._request_steward(steward.Request(CHANGE.removeprefix("git:"), "WX-31", SHA, REVIEWER.id), board, pol, led,
                           watch.PassResult())
    return board.woken


def sending_back(pol, led, board, now) -> list:
    """The Reviewer asked for changes at the head: the merge check waits on `changes`, and lifecycle.yml's
    `<kind>.changes` (core.reactions `review.changes`) wakes the issue's agent with the findings."""
    row, ev = led.get("board:WX-31"), "multica:c-41"
    row.data["reviews"] = [{"word": review.CHANGES, "sha": SHA, "at": T0.isoformat(), "event": ev,
                            "name": "Reviewer", "findings": "- rename `x`"}]
    led.put(row)
    led.record(Transition(row.id, T0, row.state, REVIEWER.id, "agent", event=ev, verdict="proceed",
                          rule=f"{review.RULE}.{review.CHANGES}"))
    assert gate._for_review(CHANGE.removeprefix("git:"), "WX-31", SHA, pol, led).why == "changes"
    return acts(pol, [], led, now, "review.changes")


def unstarted(pol, led, board, now) -> list:
    """No run of its checks started at its head: the Integrator wakes the agent of a role that builds
    (core.integrator `_no_run`)."""
    c = {"ref": CHANGE.removeprefix("git:"), "sha": SHA, "issue": "WX-31", "repo": "wexby/api", "number": 61}
    integrator._no_run(c, None, board, pol, led, roles.load(RULES[0]), now, integrator.Result())
    return board.woken


# Another path of the engine wakes the agent whose move it is, run here.
PATHS = {"review": reviewing, "steward": stewarding, "changes": sending_back, "no_run": unstarted}
# A reason nothing here answers, and why that is right.
EXEMPT = {"cancelled": "its issue ended undone (lifecycle.yml `waits.merge` `ended_undone`), so it is closed and no "
                       "open work of the family `slots` reads: what moves next is the request, which closes by its "
                       "items (core.closing `close.items`), not the change"}
RULES: list = []


@pytest.mark.parametrize("why", policy.CHANGE_WAITS)
def test_every_reason_a_change_waits_for_is_answered(rules, why):
    """Each reason of core.policy CHANGE_WAITS, the engine's own list, is answered when a change waits for it at a head
    the Conductor passed, ten hours after its request was admitted: a `change.waits` row of the default pack wakes the
    agent whose move it is (walked above, at every moment); another path of the engine does, run here (PATHS); a
    person's wait, once what it waits on is on the ledger, is named (PERSONS); or the next move is Mandately's own or a
    person's own change's, which core.health NO_AGENT_MOVES names. So `slots` never stands in for a wake: before, 18 of
    the 28 read idle with no one woken (`passed` and `review` to `behind` and `no_run`), and a reason added to the list
    with no row passed the check unseen. A new reason fails here until it is answered or listed in EXEMPT with why."""
    (rules / "people.yml").write_text((rules / "people.yml").read_text().replace(
        "multica-agent:a-tester,", f"multica-agent:a-tester, {REVIEWER.id},"))
    RULES[:] = [rules]
    pol, reg = selecting(rules, PARAMS)
    pol.reviewers = (REVIEWER.id,)
    ways = [w for w, on in (("row", readers(why)), ("path", why in PATHS), ("person", why in PERSONS),
                            ("own move", why in health.NO_AGENT_MOVES)) if on]
    if why in EXEMPT:
        assert not ways, f"`{why}` is answered ({', '.join(ways)}): take it out of EXEMPT"
        return
    assert ways, f"`{why}` (core.policy CHANGE_WAITS): no `change.waits` row of the default pack reads it, no path " \
        "wakes an agent on it and nothing names its wait: answer it, or list it in EXEMPT with why"
    concl = "failure" if why == "consent" else "pending"
    if why in PATHS:
        led, board = family(why, concl), Waking()
        ran_before(pol, led)
        now = T0 + timedelta(minutes=1)
        assert PATHS[why](pol, led, board, now), f"`{why}`: its path woke no one"
    if why in PERSONS or why in health.NO_AGENT_MOVES:
        for minutes in (1, 121):
            led = family(why, concl)
            ran_before(pol, led)
            PERSONS.get(why, lambda led: None)(led)
            now = T0 + timedelta(minutes=minutes)
            assert not idle(pol, led, now), f"`{why}` at {minutes} min: idle, and no one woken"
            assert health._named_wait(led.get("board:WX-31"), [a for a in led.rows(kind="ask")], pol, led,
                                      now.date().isoformat(), now=now), f"`{why}` at {minutes} min: no named wait"


@pytest.mark.parametrize("step", [False, True])
@pytest.mark.parametrize("concl", ["failure", "again", "record"])
def test_stk_5401_a_box_fail_wakes_its_builder_or_waits_on_the_person_its_row_keeps_the_wake_for(rules, step, concl):
    """The default pack's `box` row wakes the Builder on a FAIL half an hour on; until then the work waits on that
    wake. Kept for a person's step or ask on the work (`person_waits`), the slot count reads the change as that person's
    too (core.selection `change_wait`), so a request whose every open item waits gives its slot up rather than reading
    idle (STK-5171 on 2026-12-13, with STK-5456 open). The same for each box check at the head once a FAIL there woke
    the Builder: a FAIL again after a re-run with a new `verify` (`again`), or a record run's pass (`record`), whose
    recordings the Builder commits (STK-5968: STK-5887's second FAIL and its record pass at one commit woke nobody,
    their wake spent, and the record pass read as a box still to come, no agent's)."""
    pol, reg = selecting(rules, PARAMS)
    led = family("box", "failure" if concl == "again" else concl)
    assert "reactions.box" in [r.key for r in pol.reactions]
    if step:                                            # a person's step open on its request, as STK-5456 was
        led.put(Row("board:WX-40", "step", "open", ADMITTED, ADMITTED, refs=["board:WX-7"],
                    data={"route": {"kind": "step"}, "metadata": {"ledger_kind": "step"}}))
    ran_before(pol, led)
    if concl != "failure":                              # a first FAIL at this head, check `k1`, woke the Builder
        row = led.get(CHANGE)
        j = row.data["judged"]
        row.data["judged"] = {**j, "conclusion": "failure", "since": (T0 - timedelta(hours=2)).isoformat(),
                              "box": {**j["box"], "verdict": "fail", "key": "k1"}}
        led.put(row)
        (r,) = [r for r in pol.reactions if r.key == "reactions.box"]
        x = reactions.reading(pol, led, T0 - timedelta(hours=1))
        (f,) = list(reactions.FACTS[r.on].read(r, x))
        led.record(Transition(CHANGE, T0 - timedelta(hours=1), row.state, "mandately", "bot", event=f.event,
                              verdict="record", rule=reactions.RULES[r.on], reason="woke Builder", data=f.carries))
        row.data["judged"] = j
        led.put(row)
    early, due = T0 + timedelta(minutes=10), T0 + timedelta(minutes=31)
    assert acts(pol, reg, led, early) == []
    kept = "its change waits, no agent's: wexby/api#61 on `box`, its wake kept for a person: it waits on a person's " \
        "step or ask (WX-40)"
    assert health._named_wait(led.get("board:WX-31"), [], pol, led, early.date().isoformat(), now=early) == (
        kept if step else "wexby/api#61 waits on `box`, and lifecycle.yml `reactions.box` wakes Builder at 09:30 UTC")
    assert acts(pol, reg, led, due) == ([] if step else ["reactions.box"])
    assert selection.change_wait("WX-31", pol, led, checks.instant(due), at=due) == (kept if step else None)
    if concl == "record":                               # told its step, as the merge check says it (core.gate)
        (r,) = [r for r in pol.reactions if r.key == "reactions.box"]
        x = reactions.reading(pol, led, due)
        (f,) = list(reactions.FACTS[r.on].read(r, x))
        assert reactions._change_text(r, f, None, x) == (
            f"wexby/api#61's box check at `{SHA[:7]}` was a record run and passed 31 minutes ago (lifecycle.yml "
            "reactions.box). Commit its recordings on its branch and put `verify` back on WX-31: it merges once the "
            "check passes at that head.")


# --- the request lifecycle.yml `repeats` stands for, through its row's states ---------------------------------------
class Waking(Filing):
    """A board that files, comments, moves and closes, and starts an agent's run with a comment that mentions it."""
    capabilities = frozenset({"issues", "runs"})

    def __init__(self) -> None:
        super().__init__()
        self.woken: list[tuple[str, str, str]] = []

    def wake(self, ref, agent, text):
        self.woken.append((ref, agent, text))
        return f"w{len(self.woken)}"

    def people(self):
        return [Actor(f"multica-agent:{a}", a.removeprefix("a-").title(), "agent")
                for a in ("a-planner", "a-builder", "a-tester", "a-reviewer")]


def holding(led, key: str, closed=None, outcome=None, state: str = "building") -> None:
    """Request `key` on the ledger, as the board says it now, admitted ten hours ago and planned onto itself by the
    Planner: it holds its slot while it is open."""
    was = led.get(f"board:{key}")
    led.put(Row(f"board:{key}", "request", state, ADMITTED, closed or ADMITTED, closed=closed, outcome=outcome,
                impact="D", data={**(was.data if was is not None else {}),
                                  "plan": [{"key": key, "title": "Build it", "role": "Builder", "order": 1}],
                                  "route": {"kind": "request"},
                                  "admission": {"verdict": "admit", "at": ADMITTED.isoformat()},
                                  "metadata": {"ledger_kind": "request"},
                                  "planning": {"agent": PLANNER.id, "name": PLANNER.name}}))


def answered(pol, led, board: Waking, moved: int, woken: int, now) -> None:
    """Each request this pass of `repeats` moved on the board that holds its slot, once the board's move is on the
    ledger, is woken in the same pass (its planner) or named as waiting, and `slots` leaves it out."""
    for key, status in board.moved[moved:]:
        row = led.get(f"board:{key}")
        holding(led, key, state="filed" if status == "backlog" else "building")      # the board's move, recorded
        woke = [w for w in board.woken[woken:] if w[0] == key]
        assert row.id not in [rid for _, rid, _, run in health._slot_holds(pol, led, now) if not run], \
            f"{key} moved to {status} by repeats: idle, and {'woken' if woke else 'no one woken'}"
        named = health._named_wait(led.get(row.id), [], pol, led, now.date().isoformat(), now=now)
        assert woke or named, f"{key} moved to {status} by repeats: no wake and no named wait"


def test_every_move_repeats_makes_on_a_request_that_holds_its_slot_wakes_its_planner_or_names_the_wait(rules,
                                                                                                       monkeypatch):
    """Filed, closed done before its class was quiet (refused, moved back: it waits on Mandately's close, STK-5425),
    closed once quiet, then found again: the request opens again, and the comment that lists the new times wakes the
    agent that planned it, whose run is then expected (STK-5136, opened again three times with no one woken)."""
    pol, _ = selecting(rules, PARAMS)
    led, board = SQLiteLedger(), Waking()
    now = T0
    for at, unit in ((now, "board:WX-2/runs/r1"), (now + timedelta(hours=1), "board:WX-3/runs/r2")):
        seen(pol, led, monkeypatch, at, unit, kind="failed_runs")
    seen(pol, led, monkeypatch, now + timedelta(hours=1, minutes=31))      # each ended: a time counts once it ends
    repeats.run(board, pol, led, now + timedelta(hours=1, minutes=31), True)
    assert len(board.filed) == 1
    key = "WX-101"
    apply(pol, led, "issue.created", now + timedelta(hours=4), key, status="todo", impact="D")
    holding(led, key, state="filed")
    walk = [now + timedelta(hours=5), now + timedelta(days=7, hours=6), now + timedelta(days=9)]
    for step, at in enumerate(walk):
        if step == 0:                                   # its work closes done: refused, moved back
            apply(pol, led, "issue.status", at - timedelta(minutes=1), key, AGENT, **{"from": "todo", "to": "done"})
        if step == 2:                                   # the class comes back after the quiet close
            holding(led, key, closed=walk[1], outcome="done", state="done")
            seen(pol, led, monkeypatch, at - timedelta(hours=2), "board:WX-4/runs/r3", kind="failed_runs")
            seen(pol, led, monkeypatch, at - timedelta(hours=1))
        moved, woken = len(board.moved), len(board.woken)
        assert repeats.run(board, pol, led, at, True) == []
        answered(pol, led, board, moved, woken, at)
    assert [s for _, s in board.moved] == ["todo", "backlog"] and board.closes == [key]
    [(ref, agent, text)] = board.woken
    assert (ref, agent) == (key, PLANNER.id) and "board:WX-4/runs/r3" in text and "plan these times onto it" in text
    assert led.get(f"board:{key}").data["starts"][PLANNER.id]["via"] == "mention"


def test_the_slots_wake_names_the_last_thing_mandately_did_on_the_idle_family(rules, monkeypatch):
    """The `slots` row's text names the event that left the family idle (heals.yml `{moved}`, core.health `moved`), so
    the Conductor acts on it rather than reading the thread for it: here a request opened again on a board that starts
    no run, so no one was woken."""
    pol, _ = selecting(rules, PARAMS)
    led = SQLiteLedger()
    holding(led, "WX-7")
    led.put(Row("repeat:failed_runs/1", repeats.KIND, repeats.CLOSED, ADMITTED, ADMITTED, data={
        "class": "failed_runs", "kind": "failed_runs", "round": 1, "issue": "WX-7"}))
    row = led.get("repeat:failed_runs/1")
    repeats._move(row, repeats.OPEN, T0, led, repeats.REOPENED, "Opened WX-7 again: failed_runs came back 1 time "
                  "since it closed.")
    (f,) = [f for f in health.check(pol, led, T0 + timedelta(minutes=2), T0) if f.kind == "slots"]
    moved = f.data[health.FACTS]["board:WX-7"]["moved"]
    assert moved == (f" Mandately's last move on it (09:00 UTC on 16 November, `{repeats.REOPENED}`): Opened WX-7 "
                     "again: failed_runs came back 1 time since it closed.")
    (r,) = [h for h in pol.heals if h.name == "slots"]
    finding = type("F", (), {"data": {"facts": {"moved": moved}, "finding": "slots", "subject": "board:WX-7"},
                             "issue": "WX-7", "at": T0, "row": Row("finding:slots:board:WX-7", "finding", "open", T0,
                                                                   T0)})()
    assert heals.said(r, finding).startswith(
        "WX-7 has held its slot with no agent's run on it or under it, as the watch has found since 09:00 UTC on 16 "
        f"November. Mandately's last move on it (09:00 UTC on 16 November, `{repeats.REOPENED}`): Opened WX-7 again")
