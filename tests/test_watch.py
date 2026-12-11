"""The board's writes one at a time (STK-2984): connections.yml's board `writes` is one word for every write, or one key
for each of asks, intake, dispatch, timeouts and shipping. A write that is off posts nothing and changes nothing on the
board or the forge, while the ledger records every event as before; `true`, and all five on, behave as before.

Three ways in: `policy.writes` and `local.load_connections` read the setting; a pass on test_intake.py's board in memory
posts only the comments of the writes that are on; and with each part of the pass stood in for, each key turns on its
own part and nothing else, and the board's other writes need all five."""
from __future__ import annotations

import dataclasses
import shutil
from datetime import timedelta
from pathlib import Path

import pytest

from conftest import every_filing
from mandately.cli import local
from mandately.cli import watch_lines
from mandately.core import (asks, delegation, dispatch, incidents, intake, minter, policy, reactions, roles, shift,
                            shipper, spend, watch)
from mandately.core.ledger import SQLiteLedger
from mandately.core.policy import WRITES, Writes
from mandately.evidence import rotation
from fake_http import T0
from test_intake import AGENT, Board, ev, filed, mins
from test_intake import rules as intake_rules
from test_plan_dispatch import ANN, ITEMS, PACKS, ROLE, assigned, planner_call
from test_plan_dispatch import Board as MulticaBoard
from test_plan_dispatch import connect as multica_connect
from test_shift import ALERTS, CONTROL, firing, posted, steps
from test_shift import board as control_board

ONLY = {k: Writes(**{k: True}) for k in WRITES}


# --- the setting -----------------------------------------------------------------------------------------------------
def test_one_word_turns_every_write_on_or_off_and_a_key_turns_on_one():
    assert policy.writes(True) == Writes.every(True) and policy.writes(True).all
    assert not policy.writes(False).any and policy.writes({}) == Writes()
    w = policy.writes({"asks": True, "timeouts": False})
    assert w.on == ("asks",) and w.any and not w.all
    assert w.value() == {"asks": True, "intake": False, "dispatch": False, "timeouts": False, "shipping": False}
    assert policy.writes({k: True for k in WRITES}).value() is True      # all five is `true`
    assert policy.writes({"asks": False}).value() is False               # none is `false`


@pytest.mark.parametrize("value,said", [
    ({"merges": True}, "`board.writes.merges` is not a write of the board (it takes asks, intake, dispatch, timeouts "
                       "and shipping)"),
    ({"asks": "yes"}, "`board.writes.asks` is true or false, not 'yes'"),
    ("on", "`board.writes` is true, false, or each of asks, intake, dispatch, timeouts and shipping set to true or "
           "false, not 'on'"),
    (None, "`board.writes` is true, false, or each of"),
])
def test_a_mistake_names_the_key(value, said):
    with pytest.raises(policy.PolicyError, match="^connections.yml: " + said.replace("(", r"\(").replace(")", r"\)")):
        policy.writes(value)


def connections(tmp_path: Path, writes: str) -> dict:
    (tmp_path / "connections.yml").write_text(f"board:\n  kind: multica\n  workspace: wexby\n  writes: {writes}\n")
    return local.load_connections(tmp_path)


def test_connections_yml_keeps_the_shortest_form_and_the_board_writes_only_for_the_watch(tmp_path, monkeypatch):
    built: list[tuple[str, dict]] = []      # what connect gives each adapter: no board is reached, no login needed
    monkeypatch.setattr(local, "build_adapter", lambda section, cfg, extra=None: built.append((section, cfg)))

    def board_cfg(conns: dict, watch: bool = False) -> dict:
        built.clear()
        local.connect(conns, watch=watch)
        return dict(built)["board"]
    some = connections(tmp_path, "{asks: true, dispatch: true}")
    assert some["board"]["writes"] == {"asks": True, "intake": False, "dispatch": True, "timeouts": False,
                                       "shipping": False}
    assert local.board_writes(some).on == ("asks", "dispatch")
    assert board_cfg(some) == {"kind": "multica", "workspace": "wexby", "writes": False}     # every other verb: off
    assert board_cfg(some, watch=True)["writes"] is True                # the watch turns on each one itself
    every = connections(tmp_path, "{asks: true, intake: true, dispatch: true, timeouts: true, shipping: true}")
    assert every["board"]["writes"] is True and board_cfg(every)["writes"] is True
    assert local.board_writes(connections(tmp_path, "true")).all
    assert not local.board_writes({"git": {"kind": "github"}}).any    # no board: nothing on
    with pytest.raises(local.CliError, match=r"^connections.yml: `board.writes.ship` is not a write of the board"):
        connections(tmp_path, "{ship: true}")


def test_the_watch_line_names_the_board_writes_that_are_on():
    some = {"board": {"writes": {"asks": True, "intake": False, "dispatch": False, "timeouts": True,
                                 "shipping": False}}, "alerts": {"kind": "grafana"}}
    assert watch_lines._doing(some) == "with the board's asks and timeouts on"                 # never filing incidents
    assert watch_lines._doing({**some, "git": {"writes": True}}) == "with the board's asks and timeouts on, posting the " \
                                                            "merge check"
    assert watch_lines._doing({"board": {"writes": True}}) == "posting asks"


# --- a pass on the board ---------------------------------------------------------------------------------------------
def started() -> Board:
    """WX-1, class C, filed with no consent block (intake comments on it), then started by an agent with nobody's
    release (an ask for a `release`)."""
    return Board([filed("WX-1", 0, "a1", "Ready to release (impact C)", None),
                  ev("issue.status", 1, "WX-1", "a2", AGENT, **{"from": "todo", "to": "in_progress"},
                     title="Title WX-1", first_line="Ready to release (impact C)")])


def a_pass(pol: policy.PolicySet, writes: Writes | None) -> tuple[watch.PassResult, Board, SQLiteLedger]:
    """A pass over the started issue, then one with no event of it, which tells its filing's notice (core.intake
    `post`, STK-5343): the first pass's result, with the comments both posted."""
    board, led = started(), SQLiteLedger()
    res = watch.run_once(pol, led, board, start=T0 - timedelta(minutes=5), now=mins(10), writes=writes)
    res.intake.commented += watch.run_once(pol, led, board, now=mins(11), writes=writes).intake.commented
    return res, board, led


def kinds(board: Board) -> list[str]:
    return ["ask" if text.startswith("ASK") else "intake" for _, text, _ in board.posted]


def recorded(led: SQLiteLedger) -> list[tuple]:
    """The transitions of the board's events: what the ledger records with writes on or off. The rule rows' records
    (core.reactions) are their acts, kept only with their writes on, a fact from before their first run included: with
    every write on, WX-1's entry into `building` is recorded once as before the first run of the pack's 240-minute
    limit there (STK-3356)."""
    return [(t.row_id, t.event, t.rule, t.verdict) for t in led.transitions() if t.row_id == "board:WX-1"
            and t.rule not in reactions.RULES.values()]


def test_with_only_asks_on_the_pass_posts_its_ask_and_nothing_else_and_records_the_same(tmp_path):
    # the operating pack keeps its release decisions on the page (lifecycle.yml asks.reach): here every ask is posted
    pol = every_filing(dataclasses.replace(intake_rules(tmp_path), ask_quiet=(), ask_reach=()))   # its filing is read
    every, board, led = a_pass(pol, None)
    assert sorted(kinds(board)) == ["ask", "intake"] and every.posted == 1 and every.intake.commented == 1
    for w, want in ((ONLY["asks"], ["ask"]), (ONLY["intake"], ["intake"]), (Writes(), []),
                    (Writes.every(True), ["ask", "intake"])):
        res, b, ledger = a_pass(pol, w)
        assert sorted(kinds(b)) == want, w
        # two versions, one comment: filed lacking its consent too, then started, which its consent is not read after
        assert (res.recorded, res.asks, res.intake.incomplete) == (every.recorded, every.asks, 2)
        assert recorded(ledger) == recorded(led)


# --- each key turns on its own part ----------------------------------------------------------------------------------
@pytest.fixture
def parts(monkeypatch) -> dict[str, list]:
    """Each part of the pass stood in for, noting each time it would write: the five, and the board's other writes."""
    seen: dict[str, list] = {}

    def note(name, out=None):
        def f(*a, **k):
            seen.setdefault(name, []).append(a)
            return out() if callable(out) else out
        return f
    monkeypatch.setattr(asks, "unposted", note("asks", list))
    monkeypatch.setattr(intake, "post", note("intake"))
    monkeypatch.setattr(dispatch, "run", note("dispatch", (0, [])))
    monkeypatch.setattr(watch, "_timeouts", note("timeouts"))
    monkeypatch.setattr(shipper, "may_ship", lambda forge: True)
    monkeypatch.setattr(shipper, "run", note("shipping", shipper.Result))
    monkeypatch.setattr(delegation, "run", note("delegation", delegation.Result))

    def on_when(name, at, out):                 # a part handed its writes as an argument, noted only when on
        def f(*a, **k):
            if a[at] if at < len(a) else k.get("writes"):
                seen.setdefault(name, []).append(a)
            return out() if callable(out) else out
        return f
    monkeypatch.setattr(spend, "run", on_when("spend", 5, list))
    monkeypatch.setattr(rotation, "run", on_when("rotation", 5, list))
    monkeypatch.setattr(incidents, "run", on_when("incidents", 8, incidents.Result))

    def boxes(ledger, board, *a):              # the Minter writes nothing on a board whose writes are off
        if board is not None and board.writes:
            seen.setdefault("boxes", []).append(a)
        return minter.BoxResult()
    monkeypatch.setattr(minter, "run_once", boxes)
    return seen


OTHERS = {"delegation", "spend", "rotation", "incidents", "boxes"}


class Alerts:
    name = "grafana"


@pytest.mark.parametrize("w", [*ONLY.values(), Writes(), Writes(asks=True, dispatch=True), Writes.every(True), None],
                         ids=[*ONLY, "none", "asks+dispatch", "every", "not-given"])
def test_each_key_turns_on_its_own_part_and_the_others_need_all_five(tmp_path, parts, w):
    pol = intake_rules(tmp_path)
    board = Board([])
    board.capabilities = frozenset({"runs"})    # dispatch's part writes through `runs`: the gate asks for it (STK-3622)
    watch.run_once(pol, SQLiteLedger(), board, start=T0 - timedelta(minutes=5), now=mins(10), alerts=Alerts(),
                   cloud=object(), keys=object(), writes=w)
    on = set(WRITES) if w is None else set(w.on)
    assert set(parts) == on | (OTHERS if on == set(WRITES) else set())


def test_a_board_whose_writes_are_off_writes_nothing_whatever_the_keys_say(tmp_path, parts):
    watch.run_once(intake_rules(tmp_path), SQLiteLedger(), Board([], writes=False), start=T0 - timedelta(minutes=5),
                   now=mins(10), alerts=Alerts(), cloud=object(), keys=object(), writes=Writes.every(True))
    assert set(parts) == set()


# --- dispatch on a Multica board -------------------------------------------------------------------------------------
@pytest.fixture
def team(tmp_path: Path) -> tuple[policy.PolicySet, list[roles.Role]]:
    """test_plan_dispatch.py's rules: the Planner, a Builder and a Tester."""
    d = tmp_path / ".mandately"
    shutil.copytree(PACKS / "default", d)
    (d / "people.yml").write_text(f"owner: [{ANN}]\nroles:\n  release: [{ANN}]\n  go: [{ANN}]\n  ship: [{ANN}]\n"
                                  "agents: [multica-agent:a-planner, multica-agent:a-builder, multica-agent:a-tester,"
                                  " mandately@wexby.example]\n")
    (d / "classes.yml").write_text((d / "classes.yml").read_text() + "released_with_parent: true\n")
    for name in ("Builder", "Tester"):
        (d / "roles" / f"{name.lower()}.md").write_text(ROLE.format(name=name))
    return policy.load(d), roles.load(d)


def test_with_dispatch_off_a_plan_waits_and_turning_it_on_gives_its_items(team):
    pol, reg = team
    b, led = MulticaBoard(), SQLiteLedger()
    b.say("WX-7", "release")
    b.run("WX-7", "t-plan", "a-planner")
    assert not planner_call(pol, reg, b, {"issue": "WX-7", "items": ITEMS})["isError"]

    def go(w: Writes, first: bool = False) -> watch.PassResult:
        b.tick()
        return watch.run_once(pol, led, multica_connect(b, "mul_mand"), start=T0 - timedelta(minutes=5) if first
                              else None, now=T0 + timedelta(minutes=b.clock), roles=reg, writes=w)
    res = go(ONLY["asks"], first=True)
    assert res.assigned == 0 and assigned(b) == [] and led.get("board:WX-7") is not None
    res = go(ONLY["dispatch"])
    assert res.assigned == 2 and len(assigned(b)) == 2          # the Builder and the Tester take 1 each


# --- the shift on the control issue ----------------------------------------------------------------------------------
def shift_passes(tmp_path: Path, reg: list[roles.Role], w: Writes | None) -> tuple[list[str], list[tuple], list]:
    """Two passes on test_shift.py's board, WX-1 the control issue, a sev 1 firing and a quiet period of 2 passes: the
    second pass raises the shift and starts the quiet period. What was posted on WX-1, the shift's steps and zoom's
    exceptions on its row, and the transitions of the incident's row."""
    d = tmp_path / ".mandately"
    (d / "shift.yml").write_text((PACKS / "default" / "shift.yml").read_text().replace("passes: 1440", "passes: 2"))
    pol, b, led, src = policy.load(d), control_board(), SQLiteLedger(), firing()
    for first in (True, False):
        b.tick()
        watch.run_once(pol, led, multica_connect(b, "mul_mand"), start=T0 - timedelta(minutes=5) if first else None,
                       now=T0 + timedelta(minutes=b.clock), roles=reg, control_issue=CONTROL, alerts=src,
                       incident=ALERTS, writes=w)
    (inc,) = incidents.incidents(led)
    zoomed = [(t.rule, t.event) for t in led.transitions(f"board:{CONTROL}") if t.rule.startswith("zoom.")]
    return posted(b), steps(led) + zoomed, [(t.event, t.rule, t.verdict) for t in led.transitions(inc.id)]


@pytest.mark.parametrize("w", [*ONLY.values(), Writes(asks=True, dispatch=True, timeouts=True, shipping=True)],
                         ids=[*ONLY, "all-but-intake"])
def test_the_shift_posts_on_the_control_issue_only_with_all_five_and_records_the_same(tmp_path, team, w):
    _, reg = team
    every, want, inc = shift_passes(tmp_path, reg, Writes.every(True))
    assert [r.split("@")[0] for r, _ in want] == [shift.RAISED, shift.QUIET, "zoom.shift"]
    assert len(every) == 3 and "\n\nASK (decide): Released work holds" in every[1]    # the step, the owner's ask
    assert "\n\nASK (decide): A shift started on [WX-1](/wexby/issues/WX-1)." in every[2]                # zoom's exception ask
    assert shift_passes(tmp_path, reg, None)[0] == every                            # not given: all five
    got, recorded_steps, recorded_inc = shift_passes(tmp_path, reg, w)
    assert got == [] and recorded_steps == want and recorded_inc == inc

