"""Rerun (STK-3111, board 24's Problem row): a run that failed on the model's sign-in, started again on the owner's ask
once the setup check proves the sign-in on the daemon's machine (core.rerun, `mand ready --rerun`, POST /api/rerun).

test_inbox.py's ledger: Ann the owner, WX-18 the issue whose run failed on the sign-in, Builder its agent. The board
starts one agent's run (`wake`) and knows Builder by name; the check is test_ready.py's machine, stood in for. No test
touches the network or spends a turn."""
from __future__ import annotations

import json
import subprocess
from datetime import timedelta

import pytest

from mandately.adapters import multica as multica_board
from mandately.adapters.base import WritesOff
from mandately.cli import inbox, local, ready
from mandately.core import control, engine, rerun
from mandately.core.events import Actor, Event
from mandately.core.ledger import SQLiteLedger, Transition
from fake_http import Fake
from test_inbox import issue, now, read, route, rules, seed, team_seed
from test_ready import BOARD
from test_ready import rules as ready_rules
from test_ready import team as ready_team  # noqa: F401
from test_signin import call, multica, repo, sign_in  # noqa: F401
from test_words import CONTROL, OWNER, team  # noqa: F401
from conftest import FakeBoard

BUILDER = Actor("multica-agent:a-builder", "Builder", "agent")


class Board(FakeBoard):
    """A board that starts one agent's run (`wake`), or refuses it, and knows its agents by name."""
    capabilities = frozenset({"runs"})

    def __init__(self, writes: bool = True, refuse: Exception | None = None) -> None:
        self.writes, self.refuse = writes, refuse
        self.woken: list[tuple[str, str, str]] = []

    def people(self):
        return [Actor(OWNER, "Ann Smith", "person"), BUILDER]

    def wake(self, ref, agent, text):
        if not self.writes:
            raise WritesOff("fake", "board")
        if self.refuse:
            raise self.refuse
        self.woken.append((ref, agent, text))
        return "c-1"


def failed(pol, led, at, ref="WX-18", agent_id=BUILDER.id, event="run-18"):
    """An issue whose agent run failed on the model's sign-in, as core.intake records it."""
    return issue(pol, led, ref, at - timedelta(hours=1), "Order emails", route=route("alone"),
                 signin={"at": (at - timedelta(minutes=5)).isoformat(), "event": event, "agent": "Builder",
                         "comment": None, "agent_id": agent_id})


@pytest.fixture
def world(tmp_path):
    pol, led, at = rules(tmp_path), SQLiteLedger(), now()
    failed(pol, led, at)
    return pol, led, at


def item(pol, led, at, key="WX-18") -> dict:
    return next(i for i in read(pol, led, at)["now"] if i["issue"] == key)


def trail(led, ref="WX-18") -> list[tuple[str, str, str]]:
    return [(t.rule, t.actor, t.actor_type) for t in led.transitions(f"board:{ref}") if t.rule.startswith("rerun.")]


def tried(led, at, state="ok", detail="signed in for the daemon's user, and Claude answered one short turn",
          where="daemon-box"):
    """The setup check's reading of the sign-in at `at`, kept as `mand ready --signin` keeps it."""
    ready.record(led, [ready.Piece("signin", "Claude Code's sign-in", state, detail)], where, at, part="signin")


def checked_on_the_stack(led, at):
    """Integrations' Check again at `at`: the stack's whole check, where no daemon runs, so its sign-in piece is the one
    `ready._signin` reads without a daemon (unread, NO_DAEMON)."""
    piece = ready._signin(None, {}, None)
    assert (piece.state, piece.detail, piece.reason) == ("unread", ready.NO_DAEMON, rerun.NO_DAEMON)
    ready.record(led, [ready.Piece("github", "The GitHub token", "ok"), piece], "stack", at, by=OWNER)


# --- the ask and what the check makes of it (core.rerun) -----------------------------------------------------------------
def test_rerun_asks_first_and_is_kept_on_the_ledger_as_the_person(world):
    pol, led, at = world
    acts = item(pol, led, at)["acts"]
    assert acts == [{"label": "Show the steps", "show": "fix"},
                    {"label": "Rerun", "rerun": "WX-18", "does": "Rerun WX-18 now? Mandately checks the sign-in first, "
                                                                 "and the run starts only if Claude answers."}]
    r = rerun.ask(led, "WX-18", OWNER, "Ann Smith", at)
    assert (r.state, r.agent, r.of) == ("asked", "Builder", "run-18")
    assert trail(led) == [("rerun.asked", OWNER, "person")]
    shown = item(pol, led, at)
    assert [a["label"] for a in shown["acts"]] == ["Show the steps"]          # one ask at a time
    assert shown["notes"] == [f"You asked for a rerun of WX-18 at {inbox._clock(at, pol)}. It starts once the setup "
                              "check on the daemon's machine proves the sign-in."]
    with pytest.raises(ValueError, match="A rerun of WX-18 waits already: Ann Smith asked for it"):
        rerun.ask(led, "WX-18", OWNER, "Ann Smith", at)
    with pytest.raises(ValueError, match="No run on WX-19 failed on the sign-in"):
        rerun.ask(led, "WX-19", OWNER, "Ann Smith", at)
    assert trail(led) == [("rerun.asked", OWNER, "person")]                    # a refusal records nothing


def test_a_proven_sign_in_starts_the_run_through_the_board_as_the_person_who_asked(world):
    pol, led, at = world
    rerun.ask(led, "WX-18", OWNER, "Ann Smith", at)
    b = Board()
    res = rerun.settle(b, led, True, "", at + timedelta(minutes=1))
    assert (res.started, res.failed) == (["WX-18"], [])
    assert b.woken == [("WX-18", BUILDER.id, "Your last run here failed on the model's sign-in. Ann Smith asked for a "
                        "rerun, and the setup check has proven the sign-in. Start again from where the failed run "
                        "stopped.")]
    assert trail(led) == [("rerun.asked", OWNER, "person"), ("rerun.started", OWNER, "person")]
    shown = item(pol, led, at)                                                # the problem stays until a run ends well
    assert shown["problem"] and shown["notes"][0].startswith("The setup check proved the sign-in at ")
    assert shown["notes"][0].endswith("and Builder's run on WX-18 started again. This problem clears once a run there "
                                      "ends well.")
    assert [a["label"] for a in shown["acts"]] == ["Show the steps", "Rerun"]
    assert rerun.settle(b, led, True, "", at + timedelta(minutes=2)).started == [] and len(b.woken) == 1   # once


def test_a_failed_check_starts_nothing_says_why_and_keeps_the_problem(world):
    pol, led, at = world
    rerun.ask(led, "WX-18", OWNER, "Ann Smith", at)
    b = Board()
    why = "the setup check says Claude refused the daemon's sign-in (Invalid bearer token), so your agents' runs fail"
    res = rerun.settle(b, led, False, why, at + timedelta(minutes=1))
    assert (res.started, res.failed, b.woken) == ([], [f"WX-18: {why}"], [])
    assert trail(led) == [("rerun.asked", OWNER, "person"), ("rerun.failed", OWNER, "person")]
    reason = [t.reason for t in led.transitions("board:WX-18") if t.rule == "rerun.failed"]
    assert reason == [f"Nothing started on Ann Smith's ask: {why}."]
    shown = item(pol, led, at)
    assert shown["problem"] and shown["kind"] == "signin"                     # still on the Inbox
    assert shown["notes"] == [f"The rerun you asked for started nothing at "
                              f"{inbox._clock(at + timedelta(minutes=1), pol)}. The setup check says Claude refused the "
                              "daemon's sign-in (Invalid bearer token), so your agents' runs fail."]
    assert [a["label"] for a in shown["acts"]] == ["Show the steps", "Rerun"]  # ask again once it is fixed
    assert rerun.ask(led, "WX-18", OWNER, "Ann Smith", at + timedelta(minutes=5)).state == "asked"


@pytest.mark.parametrize("case,why", [
    ("writes", "your board's `dispatch` writes are off in connections.yml"),
    ("refused", "your board did not start the run (503 from the board)"),
    ("stop", "a `stop` on your control issue holds new runs"),
    ("hold", "WX-18 is on hold"),
    ("no_id", "your board has no agent named Nobody to start"),
])
def test_a_proven_sign_in_still_starts_nothing_the_rules_or_the_board_hold(world, case, why):
    pol, led, at = world
    b = Board(refuse=RuntimeError("503 from the board") if case == "refused" else None)
    if case == "stop":
        issue(pol, led, CONTROL, at - timedelta(hours=2), "Control", route=route("alone"))
        led.record(Transition(f"board:{CONTROL}", at - timedelta(minutes=3), "opened", OWNER, "person",
                              event="c-stop", verdict="proceed", rule=control.STOP, reason="Ann said stop."))
        assert control.levers(CONTROL, led).mode == "stop"
    if case == "hold":
        engine.apply(Event("board", "issue.comment", at - timedelta(minutes=3), "WX-18", Actor(OWNER, "Ann Smith"),
                           {"text": "hold"}, id="c-hold"), pol, led)
    if case == "no_id":
        row = led.get("board:WX-18")
        row.data["signin"].update(agent_id=None, agent="Nobody")
        led.put(row)
    rerun.ask(led, "WX-18", OWNER, "Ann Smith", at)
    res = rerun.settle(b, led, True, "", at, control_issue=CONTROL, writes=case != "writes")
    assert (res.started, res.failed, b.woken) == ([], [f"WX-18: {why}"], [])


def test_an_agent_known_only_by_name_is_found_on_the_board(world):
    pol, led, at = world
    row = led.get("board:WX-18")
    del row.data["signin"]["agent_id"]                                        # recorded before the id was kept
    led.put(row)
    rerun.ask(led, "WX-18", OWNER, "Ann Smith", at)
    b = Board()
    assert rerun.settle(b, led, True, "", at).started == ["WX-18"] and b.woken[0][1] == BUILDER.id


def test_stk_4601_an_agent_known_only_by_name_is_found_under_its_name_with_its_model(world):
    """The fallback by name compared the whole board name: `Builder (Claude Opus 5.5)` was no agent named Builder."""
    pol, led, at = world
    row = led.get("board:WX-18")
    del row.data["signin"]["agent_id"]
    led.put(row)
    rerun.ask(led, "WX-18", OWNER, "Ann Smith", at)

    class Named(Board):
        def people(self):
            return [Actor(OWNER, "Ann Smith", "person"), Actor(BUILDER.id, "Builder (Claude Opus 5.5)", "agent")]

    b = Named()
    assert rerun.settle(b, led, True, "", at).started == ["WX-18"] and b.woken[0][1] == BUILDER.id


def test_an_ask_about_a_failure_the_issue_no_longer_holds_is_dropped(world):
    pol, led, at = world
    rerun.ask(led, "WX-18", OWNER, "Ann Smith", at)
    row = led.get("board:WX-18")
    row.data.pop("signin")                                                   # a run there ended well (core.intake)
    led.put(row)
    assert rerun.asked(led) == [] and led.marks(rerun.MARK) == {}
    failed(pol, led, at, event="run-19")                                      # a new failure is a new problem
    assert rerun.of(led, "WX-18") is None


# --- mand ready --rerun, on the daemon's machine -------------------------------------------------------------------------
def machine(tmp_path, turn, transport):
    """test_ready.py's machine: a daemon whose environment holds a token in the right shape, and the board over
    `transport`. `turn` is the one short Claude Code turn."""
    def build(section, cfg, extra=None):
        made = multica_board.MulticaBoard(**{k: v for k, v in cfg.items() if k != "kind"}, token="mul_x",
                                    server="https://board.example", transport=transport)
        made.http.sleep = lambda s: None
        return made
    return ready.Env(build=build, run=lambda argv: subprocess.CompletedProcess(argv, 0, "", ""),
                     daemon=lambda: {"pid": 42, "status": "running"},
                     environ_of=lambda pid: {"PATH": str(tmp_path), "CLAUDE_CODE_OAUTH_TOKEN": "sk-ant-oat01-x"},
                     login=lambda: {}, installed=lambda root: ("systemd", "", ""),
                     claude=lambda environ: {"loggedIn": True, "authMethod": "oauth_token"}, turn=turn)


@pytest.fixture
def daemon(ready_team, tmp_path, monkeypatch):  # noqa: F811
    """A repository with its rules merged on main, the board's writes on, and a ledger in its state folder where WX-18's
    run failed on the sign-in, with Builder known to the board as a-builder."""
    monkeypatch.delenv("MANDATELY_LEDGER_URL", raising=False)
    ready_rules(ready_team, board_writes=True)
    state = tmp_path / "state"
    state.mkdir()
    led = SQLiteLedger(local.new_ledger_file(local.ledger_file(state)))
    pol, at = rules(tmp_path), now()
    failed(pol, led, at, agent_id="multica-agent:a-builder")
    return ready_team, state, led, pol, at


def test_mand_ready_rerun_with_nothing_asked_reads_nothing_and_makes_no_turn(daemon, tmp_path):
    root, state, led, _, at = daemon
    tried(led, at - timedelta(minutes=1))                                     # WX-18's failure was proven since
    turns = []
    env = machine(tmp_path, lambda environ: turns.append(environ) or (True, ""), Fake(BOARD))
    assert ready.reruns(root, state, env) == ["No rerun waits."]
    assert turns == []                                                        # no ask: nothing spent
    assert ready.reruns(root, tmp_path / "empty", env) == ["No ledger yet, so no rerun waits."]


def test_mand_ready_rerun_starts_the_run_once_the_turn_proves_the_sign_in(daemon, tmp_path):
    root, state, led, pol, at = daemon
    rerun.ask(led, "WX-18", OWNER, "Ann Smith", at)
    board = Fake({**BOARD, "/api/agents": [{"id": "a-builder", "name": "Builder"}]})
    turns = []
    lines = ready.reruns(root, state, machine(tmp_path, lambda environ: turns.append(1) or (True, ""), board), at)
    assert lines == [f"{at:%H:%M} Claude Code's sign-in is proven, so WX-18 started again."] and turns == [1]
    [(method, path, _, body)] = board.sent
    assert (method, path) == ("POST", "/api/issues/WX-18/comments")
    assert body["content"].startswith("[@Builder](mention://agent/a-builder)\n\nYour last run here failed")
    assert trail(SQLiteLedger(local.ledger_file(state))) == [("rerun.asked", OWNER, "person"),
                                                             ("rerun.started", OWNER, "person")]


def test_mand_ready_rerun_on_a_refused_sign_in_starts_nothing_and_says_why(daemon, tmp_path):
    root, state, led, pol, at = daemon
    rerun.ask(led, "WX-18", OWNER, "Ann Smith", at)
    board = Fake(BOARD)
    env = machine(tmp_path, lambda environ: (False, "Failed to authenticate. API Error: 401 Invalid bearer token"),
                  board)
    why = ("the setup check says Claude refused the daemon's sign-in (Failed to authenticate. API Error: 401 Invalid "
           "bearer token), so your agents' runs fail")
    assert ready.reruns(root, state, env, at) == [f"{at:%H:%M} Nothing started on WX-18: {why}."]
    assert board.sent == []
    after = SQLiteLedger(local.ledger_file(state))
    assert trail(after)[-1] == ("rerun.failed", OWNER, "person")
    assert item(pol, after, at)["problem"]                                    # still on the Inbox


def test_mand_ready_rerun_with_the_boards_dispatch_writes_off_starts_nothing_and_makes_no_turn(daemon, tmp_path):
    root, state, led, pol, at = daemon
    tried(led, at - timedelta(minutes=1), "missing", "Claude refused the daemon's sign-in (401)")   # tried once
    rerun.ask(led, "WX-18", OWNER, "Ann Smith", at)
    rules_dir = root / ".mandately" / "connections.yml"
    rules_dir.write_text(rules_dir.read_text().replace("writes: true", "writes: {asks: true}", 1))
    from test_agents import merge
    merge(root)
    board, turns = Fake(BOARD), []
    lines = ready.reruns(root, state, machine(tmp_path, lambda environ: turns.append(1) or (True, ""), board), at)
    assert lines == [f"{at:%H:%M} Nothing started on WX-18: your board's `dispatch` writes are off in connections.yml."]
    assert (board.sent, turns) == ([], [])


def test_mand_ready_rerun_where_the_rules_cannot_be_read_makes_no_turn_and_says_so(daemon, tmp_path):
    _, state, led, pol, at = daemon
    tried(led, at - timedelta(minutes=1), "missing", "Claude refused the daemon's sign-in (401)")   # tried once
    rerun.ask(led, "WX-18", OWNER, "Ann Smith", at)
    turns = []
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    lines = ready.reruns(elsewhere, state, machine(tmp_path, lambda environ: turns.append(1) or (True, ""), Fake(BOARD)),
                         at)
    assert lines == [f"{at:%H:%M} Nothing started on WX-18: Mandately could not read your rules or connect to your "
                     "board (This repository has no origin, so there is no merged version of your rules. Push it to "
                     "GitHub, or run with --unmerged to try the files in .mandately/)."]
    assert turns == []                                                        # nothing spent, and asked no more
    assert rerun.asked(SQLiteLedger(local.ledger_file(state))) == []


def test_the_schedule_runs_mand_ready_rerun_every_minute_and_the_sign_in_proof_every_hour():
    from mandately.core import policy, schedule
    jobs = {j.name: j for j in schedule.load(policy.DEFAULT_PACK)}
    assert (jobs["rerun"].every, jobs["rerun"].run) == ("minute", "mand ready --rerun")
    assert (jobs["signin"].every, jobs["signin"].run) == ("hour", "mand ready --signin")      # STK-3115
    text = (policy.DEFAULT_PACK / "schedule.yml").read_text()
    assert "one short Claude Code turn on" in text and "24 turns a day" in text and "every: 6 hours" in text


# --- the proof before a run that follows a failure (STK-3115) ------------------------------------------------------------
def test_a_run_on_an_issue_that_failed_on_the_sign_in_waits_for_a_proof_since(world):
    pol, led, at = world
    since = ("it waits for Claude Code's sign-in: a run on WX-18 failed on it, and the setup check on the daemon's "
             "machine has not proven it since")
    assert rerun.waits(led, "WX-18") == since and rerun.waits(led, "WX-19") == ""     # no failure there
    tried(led, at - timedelta(minutes=30))                                    # before the failure: no proof of it
    assert rerun.waits(led, "WX-18") == since
    tried(led, at - timedelta(minutes=1), "unread", "no daemon runs on this machine", where="stack")
    assert rerun.waits(led, "WX-18") == since                                 # a check that could not read it
    tried(led, at - timedelta(minutes=2), "missing", "Claude refused the daemon's sign-in (401), so your agents' runs "
                                                     "fail")
    assert rerun.waits(led, "WX-18") == ("it waits for Claude Code's sign-in: the setup check says Claude refused the "
                                         "daemon's sign-in (401), so your agents' runs fail")
    tried(led, at)
    assert rerun.waits(led, "WX-18") == ""                                    # proven since: it may start
    assert led.get("board:WX-18").data["signin"]                             # the problem stays until a run ends well
    row = led.get("board:WX-18")
    row.data["signin"]["last"] = (at + timedelta(minutes=1)).isoformat()      # it failed again after that proof
    led.put(row)
    assert rerun.waits(led, "WX-18") == since


def test_unproven_lists_each_failure_newer_than_every_try_at_the_proof(world):
    pol, led, at = world
    failed(pol, led, at, ref="WX-19", event="run-19")
    assert rerun.unproven(led) == ["WX-18", "WX-19"]
    checked_on_the_stack(led, at)                                             # newer than both failures, and no try
    tried(led, at, "unread", "no daemon runs on this machine", where="laptop")   # kept before reasons: no try either
    assert rerun.unproven(led) == ["WX-18", "WX-19"]
    tried(led, at - timedelta(minutes=1), "unread", "Claude Code gave no answer to one short turn (timed out)")
    assert rerun.unproven(led) == []                                          # the daemon tried once, read or not
    row = led.get("board:WX-19")
    row.data["signin"]["last"] = at.isoformat()
    led.put(row)
    assert rerun.unproven(led) == ["WX-19"]


class Starts(FakeBoard):
    """A board with the three writes that start a run, and one that does not."""
    capabilities = frozenset({"runs"})

    writes = True

    def __init__(self) -> None:
        self.calls: list[tuple] = []

    def assign(self, ref, agent):
        self.calls.append(("assign", ref, agent))

    def wake(self, ref, agent, text):
        self.calls.append(("wake", ref, agent))
        return "c-1"

    def comment(self, ref, text):
        self.calls.append(("comment", ref))
        return "c-2"


def test_the_gated_board_starts_nothing_on_an_issue_that_waits_and_passes_everything_else(world):
    pol, led, at = world
    b = Starts()
    g = rerun.gated(b, led)
    assert rerun.gated(None, led) is None
    assert g.writes is True and g.capabilities == b.capabilities              # it declares what the board declares
    with pytest.raises(rerun.Waits, match="it waits for Claude Code's sign-in: a run on WX-18 failed on it"):
        g.assign("WX-18", "a-builder")
    with pytest.raises(rerun.Waits):
        g.wake("WX-18", "a-builder", "Start")
    assert g.comment("WX-18", "a note") == "c-2"                              # a comment starts no run
    assert g.wake("WX-19", "a-builder", "Start") == "c-1"                     # no failure there
    assert b.calls == [("comment", "WX-18"), ("wake", "WX-19", "a-builder")]
    tried(led, at)
    g.assign("WX-18", "a-builder")
    assert b.calls[-1] == ("assign", "WX-18", "a-builder")


def test_mand_ready_rerun_proves_once_for_a_failure_and_keeps_the_proof(daemon, tmp_path):
    root, state, led, pol, at = daemon
    turns = []
    env = machine(tmp_path, lambda environ: turns.append(1) or (True, ""), Fake(BOARD))
    assert ready.reruns(root, state, env, at) == [f"{at:%H:%M} Claude Code's sign-in is proven, so Mandately may start "
                                                  "runs on WX-18 again."]
    assert turns == [1]
    after = SQLiteLedger(local.ledger_file(state))
    assert rerun.waits(after, "WX-18") == "" and rerun.unproven(after) == []
    [reading] = ready.readings(after)
    assert reading["part"] == "signin" and [p["key"] for p in reading["pieces"]] == ["signin"]
    assert ready.reruns(root, state, env, at + timedelta(minutes=1)) == ["No rerun waits."] and turns == [1]   # once


def test_a_check_again_on_the_stack_after_a_failure_still_leaves_the_proof_to_the_daemon(daemon, tmp_path):
    """The owner clicks Check again on Integrations 30 s after a run failed on the sign-in: the stack's check could not
    try it, so the failure stays unproven, the next `mand ready --rerun` spends one proof, and the run may start."""
    root, state, led, pol, at = daemon
    checked_on_the_stack(led, at + timedelta(seconds=30))                     # WX-18 failed at at - 5 min
    assert rerun.unproven(led) == ["WX-18"]
    assert rerun.waits(led, "WX-18").endswith("has not proven it since")
    turns = []
    env = machine(tmp_path, lambda environ: turns.append(1) or (True, ""), Fake(BOARD))
    assert ready.reruns(root, state, env, at + timedelta(minutes=1)) == [
        f"{at + timedelta(minutes=1):%H:%M} Claude Code's sign-in is proven, so Mandately may start runs on WX-18 again."]
    assert turns == [1]
    after = SQLiteLedger(local.ledger_file(state))
    assert rerun.unproven(after) == [] and rerun.waits(after, "WX-18") == ""
    b = Starts()
    rerun.gated(b, after).assign("WX-18", "a-builder")                        # the run starts
    assert b.calls == [("assign", "WX-18", "a-builder")]
    assert ready.reruns(root, state, env, at + timedelta(minutes=2)) == ["No rerun waits."] and turns == [1]   # once


def test_mand_ready_rerun_on_a_refused_proof_keeps_the_run_waiting_and_tries_no_more(daemon, tmp_path):
    root, state, led, pol, at = daemon
    turns = []
    env = machine(tmp_path, lambda environ: turns.append(1) or (False, "401 Invalid bearer token"), Fake(BOARD))
    assert ready.reruns(root, state, env, at) == [
        f"{at:%H:%M} The setup check says Claude refused the daemon's sign-in (401 Invalid bearer token), so your "
        "agents' runs fail. Runs Mandately starts on WX-18 wait until it works."]
    after = SQLiteLedger(local.ledger_file(state))
    assert rerun.waits(after, "WX-18").startswith("it waits for Claude Code's sign-in: the setup check says Claude "
                                                  "refused")
    assert ready.reruns(root, state, env, at + timedelta(minutes=1)) == ["No rerun waits."] and turns == [1]


def test_mand_ready_signin_proves_the_sign_in_and_keeps_it_beside_the_whole_check(daemon, tmp_path, monkeypatch):
    root, state, led, pol, at = daemon
    turns = []
    env = machine(tmp_path, lambda environ: turns.append(1) or (True, ""), Fake(BOARD))
    lines, failed_ = ready.signins(state, env, at)
    assert lines == ["ok  Claude Code's sign-in: signed in for the daemon's user, and Claude answered one short turn.",
                     "Kept on this machine's ledger only, which your stack's page does not read. To show it there, "
                     "set MANDATELY_LEDGER_URL to your stack's ledger."]
    assert (failed_, turns) == (False, [1])
    after = SQLiteLedger(local.ledger_file(state))
    assert rerun.waits(after, "WX-18") == ""                                  # the hourly proof counts as a proof
    import socket
    ready.record(after, [ready.Piece("github", "GitHub", "ok")], socket.gethostname(), at - timedelta(hours=1))
    assert {r.get("part") for r in ready.readings(after)} == {"signin", None}                # beside, not over it
    refused = machine(tmp_path, lambda environ: (False, "401"), Fake(BOARD))
    lines, failed_ = ready.signins(state, refused, at + timedelta(hours=1))
    assert failed_ is True and lines[0].startswith("missing  Claude Code's sign-in: Claude refused the daemon's "
                                                   "sign-in (401)")
    assert lines[1] == ready.READY["signin:refused"]                                          # the fix


def test_mand_ready_signin_where_no_daemon_runs_spends_nothing_and_keeps_nothing(daemon, tmp_path):
    root, state, led, pol, at = daemon
    env = machine(tmp_path, lambda environ: pytest.fail("no turn without a daemon"), Fake(BOARD))
    env.daemon = lambda: None
    lines, failed_ = ready.signins(state, env, at)
    assert failed_ is False and lines[0] == "unread  Claude Code's sign-in: no daemon runs on this machine."
    assert lines[-1] == "Nothing was kept. Run mand ready --signin on the daemon's machine."
    assert ready.readings(SQLiteLedger(local.ledger_file(state))) == []


# --- POST /api/rerun on the stack's page ---------------------------------------------------------------------------------
def test_the_owner_asks_a_rerun_on_the_page_and_nobody_else_may(team):  # noqa: F811
    team_seed(team)
    h, _ = sign_in(team, "tok-ann")
    status, _, data = call(team, "POST", "/api/rerun", {"issue": "WX-18"}, headers=h)
    assert status == 200 and data["issue"] == "WX-18"
    assert data["said"].startswith("You asked for a rerun of WX-18 at ")
    assert data["said"].endswith(". It starts once the setup check on the daemon's machine proves the sign-in.")
    led = SQLiteLedger(team.ledger)
    try:
        assert trail(led) == [("rerun.asked", OWNER, "person")]
        assert json.loads(led.marks(rerun.MARK)["rerun:WX-18"])["by"] == OWNER
    finally:
        led.db.close()
    status, _, data = call(team, "POST", "/api/rerun", {"issue": "WX-18"}, headers=h)
    assert (status, data["error"]) == (409, "A rerun of WX-18 waits already: Ann Smith asked for it. It starts once the "
                                            "setup check on the daemon's machine proves the sign-in.")
    assert call(team, "POST", "/api/rerun", {"issue": "WX-8"}, headers=h)[0] == 409       # no sign-in problem there
    hb, _ = sign_in(team, "tok-bo")
    status, _, data = call(team, "POST", "/api/rerun", {"issue": "WX-18"}, headers=hb)
    assert (status, data["error"]) == (403, "Rerun is for an owner in people.yml: the sign-in problem is on their "
                                            "Inbox.")
    assert call(team, "POST", "/api/rerun", {"issue": "WX-18"})[0] == 401                 # signed out


def test_seed_still_holds_the_sign_in_problem(tmp_path):
    pol, led, at = rules(tmp_path), SQLiteLedger(), now()
    seed(pol, led, at)
    assert item(pol, led, at)["acts"][1]["rerun"] == "WX-18"


def test_mand_ready_signin_exits_1_when_the_sign_in_fails(daemon, tmp_path, monkeypatch, capsys):
    from mandately import cli
    root, state, led, pol, at = daemon
    refused = machine(tmp_path, lambda environ: (False, "401"), Fake(BOARD))
    monkeypatch.setattr(ready, "Env", lambda: refused)
    assert cli.main(["-C", str(root), "ready", "--signin", "--state", str(state)]) == 1
    assert capsys.readouterr().out.startswith("missing  Claude Code's sign-in: Claude refused")
