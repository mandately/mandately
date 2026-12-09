"""Every alert Mandately raises about itself is a finding row, and a team's declared commands are heals (STK-4665).

Mandately's own sources each a finding kind (core.health): the stack's services gone quiet, the runner's queue, the
Minter's box setups and orphan boxes, changes whose CI never started or that wait for a box verdict that will not
come, release candidates with no verdict, and what a team's hourly check reports (`mand notice --found`, core.said
`found`). A product alert is Ops' (`alerts`): its row says so and no heal acts on it. A heals.yml row may `run` a
command the team declares (`commands`), which Mandately's stack runs as a job (core.queue `take_heals`): one that can
be undone runs; one that cannot runs only under a standing consent naming it and its object (`consents`), else asks
once; one in production always asks.

On a made team: the default pack's rules and register, a board in memory and the ledger as the watch's pass keeps it.
Every name and time here is made up for the test."""
from __future__ import annotations

import dataclasses
import json
import re
import shutil
from datetime import timedelta

import pytest

from mandately import cli
from mandately.core import asks, boxes, health, heals, minter, notify, policy, queue, reactions, reads, said
from mandately.core.ledger import Row, SQLiteLedger, Transition
from test_minter import ANN as BOX_ANN, PACKS, SHA1, SHA2, TREE
from test_minter import Board as BoxBoard, Forge as BoxForge, World as BoxWorld, issue as box_issue, mins as box_mins
from test_afterlift import REG
from test_heals import CONTROL, Healing, found, issue, ledger, moves, team
from test_headline_health import PACK
from test_intake import ANN, mins

BOX_DOWN = "tools/testbox/testbox.sh down {name}"
COMMANDS = f"""commands:
  box_down: {{run: "{BOX_DOWN}", object: [orphan_boxes], why: an orphan test box costs money}}
  reopen: {{run: "tools/pr.sh reopen {{repo}} {{number}}", object: [ci_unstarted], undo: true}}
  clear_check: {{run: "tools/box-check.sh clear {{repo}} {{number}}", object: [held_merges], undo: true}}
  restart: {{run: "tools/prod.sh restart {{name}}", object: [orphan_boxes], undo: true, prod: true, by: release}}
"""
CONSENT = """consents:
  - {command: box_down, object: orphan_boxes, why: "a test box with no open box row, up over an hour"}
"""
HEALS = """heals:
  orphan_box: {when: [finding_open, finding is orphan_boxes], then: run box_down, after_min: 60,
               why: a test box with no open box row}
  ci_kick: {when: [finding_open, finding is ci_unstarted], then: run reopen, verify_min: 30,
            why: a pull request whose CI never started}
  endless: {when: [finding_open, finding is held_merges], then: run clear_check,
            why: a box check that can never run}
"""


class Asking(Healing):
    """test_heals.py's board, with the watch's ask poster, each ask posted as a comment and kept in `asked`, and the
    issues it files, WX-100 on."""

    def __init__(self) -> None:
        super().__init__()
        self.asked: list[tuple[str, str, list]] = []
        self.filed: list[tuple[str, str]] = []

    def file_issue(self, title, description, project=None, assignee=None, metadata=None, parent=None, status=None):
        self.filed.append((title, description))
        return f"WX-{99 + len(self.filed)}"

    def post(self, ref, text, who, ask=None):
        self.asked.append((ref, text, list(who)))
        return asks.Posted(f"c-{len(self.asked)}"), None


def passes(pol, led, board: Asking, n: float) -> reactions.Result:
    """The heal rows' entry of a watch pass at minute `n`, with its ask poster, then `settle` and `verify`, as
    core.watch runs them."""
    res = reactions.run(board, pol, led, REG, mins(n), "wake",
                        control_issue=CONTROL, post=board.post)
    heals.settle(pol, led, mins(n), board)
    heals.verify(pol, led, REG, mins(n))
    return res


class Stack:
    """The stack's scheduler: what it ran, as argv, each ending with `code`."""

    def __init__(self, code: int = 0) -> None:
        self.ran: list[list[str]] = []
        self.code = code

    def __call__(self, argv: list[str]) -> tuple[int, str]:
        self.ran.append(argv)
        return self.code, f"ran {' '.join(argv)}"

    def beat(self, led, n: float) -> dict:
        return queue.take_heals(led, self, lambda: mins(n))


def sources(pol, led, at) -> None:
    """One of each of Mandately's own sources, as the ledger keeps them, standing at `at`."""
    led.set_mark(notify.BEAT, json.dumps({"beat": (at - timedelta(hours=1)).isoformat(),
                                          "gap": {"since": (at - timedelta(hours=1)).isoformat()}}))
    led.set_mark(reads.DASHBOARDS, json.dumps({"at": (at - timedelta(minutes=90)).isoformat()}))
    led.set_mark(f"{health.RUNNER_JOBS}{(at - timedelta(minutes=10)).isoformat()}:j1",
                 json.dumps({"id": "j1", "issue": "WX-21", "agent": "Builder"}))
    issue(led, "WX-20", metadata={"verify": "make check"})
    for n, judged in ((20, {"why": "box"}), (21, {"why": "passed", "waits": {"why": "no_run"}})):
        since = (at - timedelta(hours=2)).isoformat()
        if "waits" in judged:
            judged["waits"]["since"] = since
        led.put(Row(id=f"git:wexby/api#{n}", kind="land", state="open", opened=at - timedelta(hours=3),
                    updated=at - timedelta(hours=3),
                    data={"repo": "wexby/api", "number": n, "head_sha": f"{n}" * 20, "issue": f"WX-{n}",
                          "issue_from": "title", "judged": {"sha": f"{n}" * 20, "since": since, **judged}}))
    want = minter.wanted(minter.at_row(led.get("git:wexby/api#20")), led, pol)
    led.put(Row(id="box:wexby/api#20/1", kind="box", state="dropped", opened=at - timedelta(hours=3),
                updated=at - timedelta(hours=2), closed=at - timedelta(hours=2), refs=["git:wexby/api#20"]))
    for i in range(minter.SETUP_TRIES):
        led.record(Transition("box:wexby/api#20/1", at - timedelta(minutes=150 - 10 * i), "dropped", "mandately",
                              "bot", event=f"box:{want.key}#setup:{i}", verdict="record", rule="minter.setup",
                              reason="`setup` did not ready the box (exit 127)", data={"key": want.key, "n": i}))
    led.set_mark(f"{minter.CANDIDATE}api", json.dumps({"repo": "wexby/api", "sha": "c" * 40, "issue": "WX-1",
                                                       "verify": "make check"}))
    led.put(Row(id="box:candidate:api/1", kind="box", state="up", opened=at - timedelta(hours=5),
                updated=at - timedelta(hours=5), refs=["git:candidate:api"]))
    led.put(Row(id="box:orphan/77", kind="box", state="deleting", opened=at - timedelta(hours=1),
                updated=at - timedelta(hours=1), data={"id": "77", "name": "mandately-77"}))
    for kind, subject in (("orphan_boxes", "test-rec"), ("orphan_pulls", "wexby/api#9"),
                          ("dirty_checkout", "/srv/team/app")):
        said.found(led, kind, [subject], f"hygiene: {kind}", "hygiene", at - timedelta(minutes=30))
    led.put(Row(id="incident:grafana:disk@x", kind="incident", state="triaging", opened=at - timedelta(minutes=20),
                updated=at - timedelta(minutes=20), data={"key": "disk", "name": "Disk 91% full", "issue": "WX-30"}))


OWN = {"stack": ["dashboards", "scheduler"], "runner": ["board:WX-21"], "box_setup": ["git:wexby/api#20"],
       "orphan_boxes": ["box:orphan/77", "found:test-rec"], "ci_unstarted": ["git:wexby/api#21"],
       "held_merges": ["git:wexby/api#20"], "unverdicted": ["candidate:api"], "orphan_pulls": ["found:wexby/api#9"],
       "dirty_checkout": ["found:/srv/team/app"], "alerts": ["incident:grafana:disk@x"]}


def test_each_source_writes_its_row_and_resolves_it_once_it_clears(tmp_path):
    pol, led = team(tmp_path, None), SQLiteLedger()
    sources(pol, led, mins(0))
    opened, _ = health.keep(pol, led, mins(0))
    rows = {(r.data["kind"], r.data["subject"]): r for r in health.standing(led)}
    assert {k: sorted(s for kind, s in rows if kind == k) for k in OWN} == {k: sorted(v) for k, v in OWN.items()}
    assert rows[("alerts", "incident:grafana:disk@x")].data["owner"] == "ops"
    assert not any(r.data.get("owner") for (k, _), r in rows.items() if k != "alerts")
    assert rows[("orphan_boxes", "found:test-rec")].data["facts"] == {"name": "test-rec"}
    assert rows[("orphan_boxes", "box:orphan/77")].data["facts"] == {"name": "mandately-77"}
    assert rows[("ci_unstarted", "git:wexby/api#21")].data["facts"] == \
        {"repo": "wexby/api", "number": "21", "sha": "21" * 20}
    # each clears: the scheduler beats again, the dashboards write, the runner takes its job, the change gets a verdict
    # and CI, the candidate passes, the box is deleted, the check finds nothing, the incident closes
    led.set_mark(notify.BEAT, json.dumps({"beat": mins(1).isoformat()}))
    led.set_mark(reads.DASHBOARDS, json.dumps({"at": mins(1).isoformat()}))
    for name in led.marks(health.RUNNER_JOBS):
        led.set_mark(name, None)
    for ref in ("git:wexby/api#20", "git:wexby/api#21"):
        land = led.get(ref)
        land.state, land.closed = "merged", mins(1)
        led.put(land)
    led.set_mark(f"{minter.CANDIDATE}api", None)
    box = led.get("box:orphan/77")
    box.state, box.closed = "deleted", mins(1)
    led.put(box)
    for kind in said.REPORTED:
        said.found(led, kind, [], "hygiene: nothing", "hygiene", mins(1))
    inc = led.get("incident:grafana:disk@x")
    inc.state, inc.closed = "closed", mins(1)
    led.put(inc)
    health.keep(pol, led, mins(2))
    gone = {(r.data["kind"], r.data["subject"]) for r in led.rows(kind="finding") if r.state == "resolved"}
    assert {(k, s) for k, v in OWN.items() for s in v} <= gone


def test_a_checks_list_stands_whole_until_its_next_list_and_no_longer_than_a_day(tmp_path):
    led = SQLiteLedger()
    said.found(led, "orphan_boxes", ["a", "b", "a"], "boxes", "hygiene", mins(0))
    said.found(led, "orphan_boxes", ["c"], "boxes", "other", mins(1))
    assert [d["subject"] for d in said.reported(led, mins(2))["orphan_boxes"]] == ["a", "b", "c"]
    said.found(led, "orphan_boxes", ["b"], "boxes", "hygiene", mins(3))          # its next list replaces its last
    assert [d["subject"] for d in said.reported(led, mins(4))["orphan_boxes"]] == ["c", "b"]
    assert said.reported(led, mins(3) + said.FOUND_FOR) == {}                     # a check that stopped saying it
    said.sweep(led, mins(3) + said.KEEP)
    assert led.marks(said.FOUND) == {}


def test_mand_notice_found_keeps_what_a_check_found(tmp_path, capsys, monkeypatch):
    repo = tmp_path / "repo"
    shutil.copytree(PACK, repo / ".mandately")
    state = tmp_path / "state"
    state.mkdir()
    led = SQLiteLedger(state / "ledger.db")
    led.set_cursor("watch:board", mins(0))
    monkeypatch.setenv("MANDATELY_JOB", "hygiene")
    args = ["-C", str(repo), "notice", "Test boxes up with no box row", "--state", str(state)]
    assert cli.main([*args, "--found", "orphan_boxes", "--subject", "test-rec", "--subject", "test-x"]) == 0
    assert "Kept: 2 found as orphan_boxes." in capsys.readouterr().out
    kept = json.loads(SQLiteLedger(state / "ledger.db").marks(said.FOUND)[f"{said.FOUND}hygiene:orphan_boxes"])
    assert (kept["subjects"], kept["text"], kept["job"]) == (["test-rec", "test-x"], "Test boxes up with no box row",
                                                             "hygiene")
    with pytest.raises(SystemExit):                                               # only the kinds a check reports
        cli.main([*args, "--found", "late"])


def test_a_run_that_can_be_undone_runs_as_a_stack_job_and_its_end_is_on_the_finding(tmp_path):
    pol, led, board, stack = team(tmp_path, COMMANDS + HEALS), ledger(), Asking(), Stack()
    rid = found(led, "ci_unstarted", "git:wexby/api#21", repo="wexby/api", number="21", sha="a" * 40)
    assert passes(pol, led, board, 1).done == {"finding.open": 1} and board.asked == []
    assert led.get(rid).state == "verifying" and stack.ran == []                  # never in the pass: on the stack
    assert json.loads(led.marks(queue.HEAL)[f"{queue.HEAL}{rid}"])["words"] == \
        ["tools/pr.sh", "reopen", "wexby/api", "21"]
    assert stack.beat(led, 1.5) == {rid: "done"} and stack.beat(led, 2) == {}     # once: its mark goes before it runs
    assert stack.ran == [["tools/pr.sh", "reopen", "wexby/api", "21"]]
    passes(pol, led, board, 2)
    said_ = [t.reason for t in led.transitions(rid)]
    assert said_[0] == ("Asked Mandately's stack to run `tools/pr.sh reopen wexby/api 21`: its scheduler runs it "
                        "within a minute. It can be undone.")
    assert said_[-1] == "Mandately's stack ran `tools/pr.sh reopen wexby/api 21`, exit 0: ran tools/pr.sh reopen " \
                        "wexby/api 21. From 09:32 UTC a heal may come again."              # its verify_min from the run
    assert queue.heals_ran(led) == {}
    assert passes(pol, led, board, 40).done == {} and stack.beat(led, 41) == {}  # its `max` of 1: reopened once


def test_the_queue_takes_a_heals_command_on_its_tick_and_the_stack_only_with_no_scheduler(tmp_path):
    led, stack = SQLiteLedger(), Stack()
    queue.heal(led, "finding:x", "reopen", ["tools/pr.sh", "reopen"], "ci_unstarted", "mandately", mins(0))
    assert not queue.heal(led, "finding:x", "reopen", ["tools/pr.sh", "reopen"], "ci_unstarted", "mandately", mins(0))
    q = queue.Queue(led, stack, clock=lambda: mins(1))
    q.start([])
    assert q.tick() == {"heal finding:x": "done"} and stack.ran == [["tools/pr.sh", "reopen"]]
    queue.heal(led, "finding:y", "reopen", ["x"], "ci_unstarted", "mandately", mins(2))
    queue.hold(led, "queue", [], mins(2))                     # a scheduler that keeps running takes it, not the stack
    assert queue.take_stack(led, [], stack, lambda: mins(3)) == {} and stack.ran == [["tools/pr.sh", "reopen"]]
    queue.forget(led)
    assert queue.take_stack(led, [], stack, lambda: mins(3)) == {"heal finding:y": "done"}


def test_one_that_cannot_be_undone_runs_under_a_standing_consent_naming_its_object(tmp_path):
    pol, led, board, stack = team(tmp_path, COMMANDS + CONSENT + HEALS), ledger(), Asking(), Stack()
    rid = found(led, "orphan_boxes", "found:test-rec", name="test-rec")
    assert passes(pol, led, board, 30).done == {}                                # up over an hour: `after_min`
    assert passes(pol, led, board, 61).done == {"finding.open": 1} and board.asked == []
    stack.beat(led, 62)
    assert stack.ran == [["tools/testbox/testbox.sh", "down", "test-rec"]]
    assert list(led.transitions(rid))[0].reason.endswith("A standing consent names it on orphan_boxes.")


def test_without_the_consent_it_asks_once_and_a_go_runs_it_and_a_hold_runs_nothing(tmp_path):
    rows = HEALS.replace("after_min: 60,", "after_min: 60, max: 2, verify_min: 10,")
    pol, led, board, stack = team(tmp_path, COMMANDS + rows), ledger(), Asking(), Stack()
    issue(led, CONTROL)
    rid = found(led, "orphan_boxes", "found:test-rec", name="test-rec")
    assert passes(pol, led, board, 61).done == {"finding.open": 1}
    assert led.marks(queue.HEAL) == {} and len(board.asked) == 1
    ref, text, who = board.asked[0]
    assert (ref, who) == ("WX-100", [ANN]) and board.filed[0][0] == "Run box_down on test-rec?"   # never the control
    assert board.filed[0][1].startswith("The watch finds orphan_boxes on test-rec.")              # issue: its `hold`
    assert text.startswith("ASK (go): Run `tools/testbox/testbox.sh down test-rec` on test-rec, found as orphan_boxes?")
    assert "heals.yml's box_down asks before it runs, as it cannot be undone, and no standing consent in heals.yml " \
           "or people.yml names it on orphan_boxes. It is for an orphan test box costs money." in text
    assert passes(pol, led, board, 125).done == {}                    # past verify_at: its ask waits, so no heal
    assert len(board.asked) == 1 and led.marks(queue.HEAL) == {} and led.get(rid).state == "verifying"
    a = led.get(led.get(rid).data[heals.ASKED]["ask"])
    asks.answered(a, Transition("board:WX-100", mins(130), "todo", ANN, "person", event="c-go",
                                verdict="proceed", rule="command.go"), led)
    passes(pol, led, board, 131)
    stack.beat(led, 132)
    assert stack.ran == [["tools/testbox/testbox.sh", "down", "test-rec"]] and heals.ASKED not in led.get(rid).data
    assert board.closed == [("WX-100", None)] and heals.ASKED_OPEN not in led.get(rid).data      # its issue closed
    assert any(t.rule == heals.RUN and t.reason == f"{ANN} said `go`: asked Mandately's stack to run "
               "`tools/testbox/testbox.sh down test-rec`." for t in led.transitions(rid))
    # another spell, answered `hold`: nothing runs
    led2, board2, stack2 = ledger(), Asking(), Stack()
    issue(led2, CONTROL)
    rid2 = found(led2, "orphan_boxes", "found:test-x", name="test-x")
    passes(pol, led2, board2, 61)
    a2 = led2.get(led2.get(rid2).data[heals.ASKED]["ask"])
    asks.answered(a2, Transition("board:WX-100", mins(70), "todo", ANN, "person", event="c-hold",
                                 verdict="proceed", rule="command.hold"), led2)
    passes(pol, led2, board2, 71)
    stack2.beat(led2, 72)
    assert stack2.ran == [] and list(led2.transitions(rid2))[-1].reason == \
        f"Nothing runs: the ask closed as held, {ANN} said `hold`. From 10:21 UTC a heal may come again."


def test_an_open_ask_is_neither_healed_again_nor_escalated_until_it_is_answered(tmp_path):
    """A `run` heal acts when its command runs: the ask waits for its answer however long, then `go` and the run's end
    start `verify_min`."""
    rows = HEALS.replace("after_min: 60,", "after_min: 60, verify_min: 10, escalate: [doctor, owner],")
    pol, led, board, stack = team(tmp_path, COMMANDS + rows), ledger(), Asking(), Stack()
    issue(led, CONTROL)
    rid = found(led, "orphan_boxes", "found:test-rec", name="test-rec")
    passes(pol, led, board, 61)
    for n in (62, 72, 200):                                              # verify_at was 71: the ask is still open
        assert passes(pol, led, board, n).done == {}
    row = led.get(rid)
    assert row.state == "verifying" and row.data["tries"] == {"orphan_box": 1} and "streak" not in row.data
    assert not [t for t in led.transitions(rid) if t.rule in (heals.UNHEALED, heals.ESCALATED)]
    a = led.get(row.data[heals.ASKED]["ask"])
    asks.answered(a, Transition("board:WX-100", mins(205), "todo", ANN, "person", event="c-go",
                                verdict="proceed", rule="command.go"), led)
    passes(pol, led, board, 206)
    for n in (207, 230):                                                 # `go`: it waits for the stack, not verified
        assert passes(pol, led, board, n).done == {} and led.get(rid).state == "verifying"
    stack.beat(led, 231)
    passes(pol, led, board, 232)                                         # the run's end: verify_min from now
    assert list(led.transitions(rid))[-1].reason.endswith("From 13:02 UTC a heal may come again.")
    passes(pol, led, board, 241)
    assert led.get(rid).state == "verifying"
    passes(pol, led, board, 242)                                         # its `max` of 1: it did not hold
    assert led.get(rid).state == "escalated" and led.get(rid).data["escalated"]["at"] == mins(242).isoformat()


def test_a_queued_run_is_not_verified_before_the_stack_ran_it(tmp_path):
    rows = HEALS.replace("after_min: 60,", "after_min: 60, escalate: [owner],")    # verify_min 0: the next pass
    pol, led, board, stack = team(tmp_path, COMMANDS + CONSENT + rows), ledger(), Asking(), Stack()
    rid = found(led, "orphan_boxes", "found:test-rec", name="test-rec")
    passes(pol, led, board, 61)
    for n in (62, 63):                                                   # the scheduler's beat has not come
        passes(pol, led, board, n)
        assert led.get(rid).state == "verifying" and heals.waits(led.get(rid)) == \
            "the stack has not run its command yet"
    stack.beat(led, 63.5)
    passes(pol, led, board, 64)                                          # its end recorded: read from the next pass
    assert led.get(rid).state == "verifying" and heals.waits(led.get(rid)) == ""
    passes(pol, led, board, 65)
    assert led.get(rid).state == "escalated" and stack.ran == [["tools/testbox/testbox.sh", "down", "test-rec"]]


def test_a_finding_that_clears_before_the_answer_closes_its_ask_as_moved(tmp_path):
    pol, led, board = team(tmp_path, COMMANDS + HEALS), ledger(), Asking()
    issue(led, CONTROL)
    rid = found(led, "orphan_boxes", "found:test-rec", name="test-rec")
    passes(pol, led, board, 61)
    row = led.get(rid)
    row.state, row.closed = "resolved", mins(62)
    led.put(row)
    passes(pol, led, board, 63)
    a = led.get(f"board:WX-100/asks/{rid}@{mins(0).isoformat()}#run.box_down")
    assert a.state == "moved" and led.marks(queue.HEAL) == {}


def test_a_command_in_production_always_asks_even_under_a_consent(tmp_path):
    rows = ("consents:\n  - {command: restart, object: orphan_boxes}\n"
            "heals:\n  prod: {when: [finding_open, finding is orphan_boxes], then: run restart, why: a box in prod}\n")
    pol, led, board = team(tmp_path, COMMANDS + rows), ledger(), Asking()
    issue(led, CONTROL)
    found(led, "orphan_boxes", "found:web-1", name="web-1")
    assert passes(pol, led, board, 1).done == {"finding.open": 1}
    assert led.marks(queue.HEAL) == {} and len(board.asked) == 1
    assert "as it acts in production, which always asks." in board.asked[0][1]
    assert board.asked[0][2] == sorted(pol.holders("release"))


def test_a_word_the_finding_cannot_fill_safely_runs_nothing(tmp_path):
    pol, led, board = team(tmp_path, COMMANDS + HEALS), ledger(), Asking()
    rid = found(led, "ci_unstarted", "git:wexby/api#21", repo="wexby/api", number="--force")
    passes(pol, led, board, 1)
    assert led.marks(queue.HEAL) == {} and list(led.transitions(rid))[0].reason == \
        "The finding gives no {number} that can be a word of reopen, so it does not run."


def test_a_product_alert_is_routed_to_ops_and_no_heal_acts_on_it(tmp_path):
    pol, led = team(tmp_path, None), SQLiteLedger()
    led.put(Row(id="incident:grafana:disk@x", kind="incident", state="triaging", opened=mins(0), updated=mins(0),
                data={"key": "disk", "name": "Disk 91% full", "issue": "WX-30"}))
    health.keep(pol, led, mins(1))
    row = led.get(health.finding_id("alerts", "incident:grafana:disk@x"))
    assert row.data["owner"] == "ops" and list(led.transitions(row.id))[0].reason == (
        "The watch's pass finds alerts on incident:grafana:disk@x. A product alert: Ops has it, through the incidents "
        "connection.")
    for n, text, says in ((1, "heals:\n  ops: {when: [finding_open, finding is alerts], then: wake Conductor, why: x}\n",
                           "heals.ops.when: `alerts` is a product alert, which Ops takes"),
                          (2, "commands:\n  down: {run: x, object: [alerts], undo: true}\nheals: {}\n",
                           "commands.down.object: `alerts` is a product alert")):
        (tmp_path / str(n)).mkdir()
        with pytest.raises(policy.PolicyError, match=re.escape(says)):
            team(tmp_path / str(n), text)
    # a row the loader never takes, made by hand, reads no Ops finding either
    hand = policy._heal("ops", {"when": ["finding_open", "finding is alerts"], "then": "wake Conductor", "why": "x"},
                        "heals.yml: heals.ops", health.KINDS)
    pol = dataclasses.replace(pol, heals=(hand,))
    board = Asking()
    issue(led, CONTROL)
    assert passes(pol, led, board, 2).done == {} and board.woken == []


@pytest.mark.parametrize("text, says", [
    ("heals:\n  x: {when: [finding_open, finding is orphan_boxes], then: run nope, why: x}\n",
     "`nope` is no command of `commands`"),
    (COMMANDS + "heals:\n  x: {when: [finding_open, finding is late], then: run box_down, why: x}\n",
     "box_down acts on orphan_boxes, so it runs on no `late`"),
    (COMMANDS + "consents:\n  - {command: box_down, object: late}\nheals: {}\n",
     "consents[0].object: box_down acts on orphan_boxes, and `late` is none of them"),
    (COMMANDS + "consents:\n  - {command: nope, object: late}\nheals: {}\n", "`nope` is no command of `commands`"),
    ("commands:\n  x: {run: 'tools/a.sh {a-b}', object: [late]}\nheals: {}\n", "{a-b} is no name"),
    ("commands:\n  x: {run: 'tools/a.sh \"open', object: [late]}\nheals: {}\n", "commands.x.run:"),
    ("commands:\n  x: {run: tools/a.sh, object: [weather]}\nheals: {}\n", "`weather` is no kind of finding"),
])
def test_a_command_or_consent_the_rules_cannot_read_is_refused_naming_it(tmp_path, text, says):
    with pytest.raises(policy.PolicyError, match=re.escape(says)):
        team(tmp_path, text)


def test_a_first_teams_three_run_rows_on_a_made_team(tmp_path):
    """The three `run` rows a first team asks for, on a made team: an orphan test box up over an hour taken down under
    its standing consent; a pull request whose CI never started reopened once; a box check that can never run cleared.
    From the facts as the ledger keeps them, through the findings the watch keeps, to the stack's runs."""
    pol, led, board, stack = team(tmp_path, COMMANDS + CONSENT + HEALS), ledger(), Asking(), Stack()
    sources(pol, led, mins(0))
    health.keep(pol, led, mins(0))
    passes(pol, led, board, 1)
    stack.beat(led, 2)
    assert sorted(stack.ran) == [["tools/box-check.sh", "clear", "wexby/api", "20"],
                                 ["tools/pr.sh", "reopen", "wexby/api", "21"]]
    passes(pol, led, board, 61)
    stack.beat(led, 62)
    assert sorted(stack.ran[2:]) == [["tools/testbox/testbox.sh", "down", "mandately-77"],
                                     ["tools/testbox/testbox.sh", "down", "test-rec"]]
    assert board.asked == [] and moves(led, health.finding_id("ci_unstarted", "git:wexby/api#21"))[1:3] == \
        [("open", "healing", heals.HEALING), ("healing", "verifying", heals.VERIFYING)]


# --- unverdicted: a release candidate's own check, by its own box's clock (STK-4939) -------------------------------
DEPLOY = f"{minter.CANDIDATE}wx/api (cd.yml)"


def boxed(tmp_path, cfg: boxes.Settings | None = None) -> BoxWorld:
    """test_minter.py's world with no open change: the Minter checks only the release candidates the marks ask for."""
    d = tmp_path / ".mandately"
    shutil.copytree(PACKS / "default", d)
    (d / "people.yml").write_text(f"owner: [{BOX_ANN}]\nroles:\n  ship: [{BOX_ANN}]\nagents: [agent-claude]\n")
    return BoxWorld(tmp_path, policy.load(d), BoxBoard([box_issue()]), BoxForge([], {SHA1: TREE, SHA2: TREE}),
                    cfg=cfg)


def ask(w: BoxWorld, sha: str) -> minter.Want:
    """The Shipper's mark asking for the candidate of the deploy at `sha`, as core.shipper `_mark` keeps it."""
    w.ledger.set_mark(DEPLOY, json.dumps({"repo": "wx/api", "sha": sha, "issue": "WX-7", "verify": "./check.sh",
                                          "timeout": 3600}))
    [want] = minter.candidates(w.ledger)
    return want


def test_a_trains_candidate_is_not_late_by_the_box_rows_of_the_train_before_it(tmp_path):
    """Every train's candidate of a deploy has the deploy's name as its ref, so its box rows are numbered on from the
    first train's. The 3 and 4 December spells each opened at a departure and closed at its verdict: the second train's
    check counted from the first train's box, five hours back. It counts from its own steps now."""
    w = boxed(tmp_path)
    ask(w, SHA1)
    w.check(2)
    assert minter.verdict_for(minter.candidates(w.ledger)[0], w.ledger) is True
    second = ask(w, SHA2)                       # the next train, five hours on, on the same deploy
    w.run(300)
    w.run(301)                                  # its check started; the box has not finished it
    assert minter.verdict_for(second, w.ledger) is None and len(w.box_rows()) >= 1
    assert health._unverdicted(w.ledger, box_mins(310)) is None
    began, _ = minter.late(second, w.ledger, box_mins(310))
    assert began is not None and began >= box_mins(300)
    limit = minter.job_seconds(second) / 60
    assert health._unverdicted(w.ledger, box_mins(301 + limit - 1)) is None
    found = health._unverdicted(w.ledger, box_mins(301 + limit + 1))
    assert found.units == [DEPLOY] and found.data["candidates"][0]["sha"] == SHA2
    assert found.data["candidates"][0]["since"] == began.isoformat()


def test_a_check_on_a_box_of_the_teams_own_image_has_its_setup_limit_and_is_late_only_past_it(tmp_path):
    """A box of the team's own image runs `cloud.setup` in place of the compose steps, within `setup_timeout`: an hour
    of setup and an hour of `verify` give the box 127 minutes (`job_seconds`), where the finding counted 90."""
    w = boxed(tmp_path, boxes.Settings(setup="true", setup_timeout=3600))
    want = ask(w, SHA1)
    w.run(2)
    w.run(3)
    [started] = [t for r in w.box_rows() for t in w.ledger.transitions(r.id) if t.rule == "minter.started"]
    assert started.data["setup_timeout"] == 3600 and minter.job_seconds(want, 3600) == 7620
    at = started.at
    assert health._unverdicted(w.ledger, at + timedelta(minutes=100)) is None
    assert health._unverdicted(w.ledger, at + timedelta(minutes=126)) is None
    assert health._unverdicted(w.ledger, at + timedelta(minutes=128)).units == [DEPLOY]


def test_a_planned_check_waits_for_its_box_to_boot_and_one_failed_setup_for_the_next_try(tmp_path):
    """Before its check starts, a candidate has the time a box takes to boot on top of the box's limit, from its row's
    planning, or from when its next try is due after a setup failure."""
    led = SQLiteLedger()
    led.set_mark(DEPLOY, json.dumps({"repo": "wx/api", "sha": SHA2, "issue": "WX-7", "verify": "make check",
                                     "timeout": 3600}))
    [want] = minter.candidates(led)
    t0 = box_mins(0)
    led.put(Row(id=f"box:{DEPLOY}/1", kind="box", state="deleted", opened=t0 - timedelta(hours=6),
                updated=t0 - timedelta(hours=5), closed=t0 - timedelta(hours=5), refs=[f"git:{DEPLOY}"]))
    led.record(Transition(f"box:{DEPLOY}/1", t0 - timedelta(hours=6), "up", "mandately", "bot",
                          event="box:0123456789abcdef#started:1", verdict="record", rule="minter.started",
                          data={"key": "0123456789abcdef", "n": 1}))   # the train before's check, another key
    led.put(Row(id=f"box:{DEPLOY}/2", kind="box", state="planned", opened=t0, updated=t0, refs=[f"git:{DEPLOY}"]))
    led.record(Transition(f"box:{DEPLOY}/2", t0, "planned", "mandately", "bot", event=f"box:{DEPLOY}/2#planned",
                          verdict="record", rule="minter.planned", data={"key": want.key}))
    allowed = minter.BOOT_LIMIT + timedelta(seconds=minter.job_seconds(want))
    assert health._unverdicted(led, t0 + allowed - timedelta(minutes=1)) is None
    assert health._unverdicted(led, t0 + allowed + timedelta(minutes=1)).units == [DEPLOY]
    failed = t0 + timedelta(minutes=20)
    led.record(Transition(f"box:{DEPLOY}/2", failed, "planned", "mandately", "bot", event=f"box:{want.key}#setup:1",
                          verdict="record", rule="minter.setup", data={"key": want.key, "n": 1}))
    assert health._unverdicted(led, failed + minter.RETRY_AFTER + allowed - timedelta(minutes=1)) is None
    found = health._unverdicted(led, failed + minter.RETRY_AFTER + allowed + timedelta(minutes=1))
    assert found.data["candidates"][0]["since"] == t0.isoformat()


def test_a_candidate_whose_minter_gave_up_is_named_at_once(tmp_path):
    """The Minter used every try to ready its box: no verdict will come, so it is named on the pass it gave up, well
    inside any limit."""
    led = SQLiteLedger()
    led.set_mark(DEPLOY, json.dumps({"repo": "wx/api", "sha": SHA2, "issue": "WX-7", "verify": "make check",
                                     "timeout": 3600}))
    [want] = minter.candidates(led)
    t0 = box_mins(0)
    led.put(Row(id=f"box:{DEPLOY}/1", kind="box", state="planned", opened=t0, updated=t0, refs=[f"git:{DEPLOY}"]))
    for n in range(1, minter.SETUP_TRIES + 1):
        led.record(Transition(f"box:{DEPLOY}/1", t0 + timedelta(minutes=n), "planned", "mandately", "bot",
                              event=f"box:{want.key}#setup:{n}", verdict="record", rule="minter.setup",
                              data={"key": want.key, "n": n}))
    found = health._unverdicted(led, t0 + timedelta(minutes=5))
    assert found.units == [DEPLOY] and found.data["candidates"][0]["gave_up"] is True
