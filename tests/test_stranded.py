"""Nothing is stranded under a closed parent (STK-3449), each case replayed from the operating team's ledger of
2026-11-13 and held to the control plane's rule (its cp/closing.py `anything_open` and `unfinished`, cp/intake.py
`board_close`, cp/request.py `plan_check`):

- a request does not close inside the quiet time after a sub-issue of it closed, nor while an agent's run on it is
  live (STK-3326 closed at 13:24Z and at 13:37Z, each time with the Conductor about to file more items);
- a change that names work nobody had released is not that work's change, before its release or after (STK-3449
  closed itself two minutes after it was filed, on a runbook commit that named it);
- an agent's done on work with a sub-issue open is moved back, a person's done and anyone's cancel stand (STK-3290,
  STK-3183);
- an open sub-issue of closed work is a request of its own, or `mand health` shows it (STK-3184, STK-3206, STK-809).
"""
from __future__ import annotations

import shutil
from datetime import timedelta
from pathlib import Path

import pytest

from mandately.adapters.base import WritesOff
from mandately.core import closing, cracks, intake, roles
from mandately.core.events import Actor, Event
from mandately.core.ledger import SQLiteLedger
from mandately.core.policy import PolicyError, load
from test_closing import AGENT, ANN, MANDATELY, PACKS, PLANNER, Board, Forge, change, closes, ev, item, mins, plan, run

CONDUCTOR = Actor("agent-conductor", "Conductor", "agent")


class Moves(Board):
    """test_closing's board, which also moves an issue back (`move_issue`) and keeps each comment."""
    capabilities = Board.capabilities | frozenset({"issues"})

    def __init__(self, events, **kw) -> None:
        super().__init__(events, **kw)
        self.back: list[tuple[str, str]] = []
        self.said: list[tuple[str, str]] = []

    def people(self):
        return [Actor(ANN.id, "Ann", "person"), AGENT, CONDUCTOR]

    def comment(self, ref, text, mention=()):
        self.said.append((ref, text))
        return f"c{len(self.said)}"

    def move_issue(self, ref, status):
        if not self.writes:
            raise WritesOff("memory", "board")
        was = self.status(ref)
        self.back.append((ref, status))
        self.held.append(Event("board", "issue.status", self.now, ref, MANDATELY, {"from": was, "to": status},
                               id=f"back-{len(self.back)}"))


def rules(tmp_path: Path, landing: str = "") -> object:
    """The default pack with Ann as its owner; `landing` replaces lines of its `landing` block (old -> new)."""
    d = tmp_path / ".mandately"
    shutil.copytree(PACKS / "default", d)
    (d / "people.yml").write_text(f"owner: [{ANN.id}]\nroles:\n  release: [{ANN.id}]\n  go: [{ANN.id}]\n"
                                  f"  ship: [{ANN.id}]\nagents: [agent-claude, agent-conductor, {MANDATELY.id}]\n")
    if landing:
        old, new = landing.split(" -> ")
        text = (d / "lifecycle.yml").read_text()
        assert old in text
        (d / "lifecycle.yml").write_text(text.replace(old, new))
    return load(d)


@pytest.fixture
def pol(tmp_path: Path):
    return rules(tmp_path)


def request(*keys: str) -> list[Event]:
    """WX-1, a class D request being built, with a plan of `keys`, each filed under it."""
    return [ev("issue.created", 0, "r1", "WX-1", status="in_progress", impact="D", title="Asks reach one person"),
            *[item(1 + i, k, "WX-1") for i, k in enumerate(keys)], plan(5, "WX-1", *keys)]


def started(n: float, ref: str, run_id: str, who: Actor = CONDUCTOR) -> Event:
    return Event("board", "run.started", mins(n), f"{ref}/runs/{run_id}", who,
                 {"request": ref, "agent": who.id, "trigger": "comment"}, id=f"run:{run_id}:started")


def finished(n: float, ref: str, run_id: str, who: Actor = CONDUCTOR) -> Event:
    return Event("board", "run.finished", mins(n), f"{ref}/runs/{run_id}", who,
                 {"request": ref, "agent": who.id, "outcome": "ok"}, id=f"run:{run_id}:finished")


# --- the quiet time and the live run -------------------------------------------------------------------------------
def test_stk_3326_a_request_waits_the_quiet_time_after_its_last_item_closed(pol):
    """STK-3326's first close, 13:24:41Z: its last item STK-3355 closed and the request closed in the same pass. The
    Conductor's run started 21 seconds later and planned STK-3423 under a closed request. With the quiet time the
    request is still open when the new item is filed, and from then on the open item holds it."""
    tl = request("WX-7", "WX-8")
    fl = change(41, "WX-7", 10, 20) + change(42, "WX-8", 11, 30)
    board, forge, led = Moves(tl), Forge(fl), SQLiteLedger()
    run(pol, led, board, forge, 8, first=True)
    run(pol, led, board, forge, 21)
    run(pol, led, board, forge, 31)                      # the pass that closes the last item
    assert board.moved == ["WX-7", "WX-8"] and led.get("board:WX-1").closed is None
    ix = closing._Index(pol, led, mins(31))
    assert closing.holding(led.get("board:WX-1"), ix) == ["WX-8 closed 0 min ago, and 120 min after a sub-issue "
                                                          "closed more of its work may still be filed"]
    tl += [item(32, "WX-9", "WX-1"), plan(32.5, "WX-1", "WX-7", "WX-8", "WX-9")]   # the Conductor's later plan
    for n in (33, 100, 200, 400):
        run(pol, led, board, forge, n)
    assert board.moved == ["WX-7", "WX-8"] and closes(led, "WX-1") == []           # WX-9 is open: nothing closed it


def test_a_request_closes_once_the_quiet_time_has_passed_and_the_time_is_a_rule_row(pol, tmp_path):
    tl = request("WX-7")
    board, forge, led = Moves(tl), Forge(change(41, "WX-7", 10, 20)), SQLiteLedger()
    run(pol, led, board, forge, 8, first=True)
    run(pol, led, board, forge, 21)
    for n in (22, 80, 140):                              # WX-7 closed at 21: 119 minutes on, still held
        run(pol, led, board, forge, n)
    assert board.moved == ["WX-7"]
    r = run(pol, led, board, forge, 141)                 # 120 minutes on
    assert board.moved == ["WX-7", "WX-1"] and r.landed == ["WX-1"]
    (t,) = closes(led, "WX-1")
    assert t.rule == "close.items" and t.reason.startswith("Its last item WX-7 closed, its work landed")

    short = rules(tmp_path / "short", "quiet_min: 120 -> quiet_min: 10")
    board, led = Moves(request("WX-7")), SQLiteLedger()
    run(short, led, board, forge, 8, first=True)
    for n in (21, 30):
        run(short, led, board, forge, n)
    assert board.moved == ["WX-7"]
    run(short, led, board, forge, 31)
    assert board.moved == ["WX-7", "WX-1"]
    with pytest.raises(PolicyError, match="landing.quiet_min is a whole number of minutes"):
        rules(tmp_path / "bad", "quiet_min: 120 -> quiet_min: soon")


def test_stk_3326_a_request_does_not_close_under_a_live_run(tmp_path):
    """STK-3326's second close, 13:37:48Z: the Conductor's run on it had started at 13:36:16Z and filed STK-3435 and
    STK-3436 at 13:38:02Z, under a request closed 14 seconds before. A live run holds the close whatever the quiet
    time, so here the quiet time is 0."""
    pol = rules(tmp_path, "quiet_min: 120 -> quiet_min: 0")
    tl = request("WX-7") + [started(19, "WX-1", "t-1")]
    board, forge, led = Moves(tl), Forge(change(41, "WX-7", 10, 20)), SQLiteLedger()
    run(pol, led, board, forge, 8, first=True)
    run(pol, led, board, forge, 21)
    assert board.moved == ["WX-7"]
    ix = closing._Index(pol, led, mins(21))
    assert closing.holding(led.get("board:WX-1"), ix) == ["a run of agent-conductor on it has not ended"]
    tl += [item(22, "WX-9", "WX-1"), plan(22.5, "WX-1", "WX-7", "WX-9"), finished(23, "WX-1", "t-1")]
    run(pol, led, board, forge, 30)
    assert board.moved == ["WX-7"] and closes(led, "WX-1") == []       # the run ended, and its new item holds now

    tl2 = request("WX-7") + [started(19, "WX-1", "t-1"), finished(25, "WX-1", "t-1")]      # a run that filed nothing
    board, led = Moves(tl2), SQLiteLedger()
    run(pol, led, board, forge, 8, first=True)
    run(pol, led, board, forge, 21)
    assert board.moved == ["WX-7"]
    run(pol, led, board, forge, 26)
    assert board.moved == ["WX-7", "WX-1"]


def test_a_team_file_that_names_neither_hold_closes_as_before(tmp_path):
    """Take a row out and it holds nothing: a team whose `holds` rows have no `run` and no `quiet` closes a request in
    the pass its last item closes."""
    pol = rules(tmp_path, "    - {when: [run_live], then: run, why: an agent's run on work that closes by its items is "
                          "live}\n    - {when: [quiet_time], then: quiet, why: 'a sub-issue of it closed, an ask on it "
                          "was answered or its own change merged less than quiet_min ago'}\n -> ")
    assert [r["then"] for r in pol.landing_holds] == ["change", "pass", "more_lands", "sub_issue", "step", "action",
                                                       "ask", "exit_check", "none"]
    board, forge, led = Moves(request("WX-7") + [started(19, "WX-1", "t-1")]), Forge(change(41, "WX-7", 10, 20)), \
        SQLiteLedger()
    run(pol, led, board, forge, 8, first=True)
    run(pol, led, board, forge, 21)
    assert board.moved == ["WX-7", "WX-1"]


# --- a change that only names the work ------------------------------------------------------------------------------
def push(n: float, sha: str, key: str) -> Event:
    return Event("git", "push.main", mins(n), f"wexby/docs@{sha}", ANN,
                 {"repo": "wexby/docs", "sha": sha, "title": f"{key}: the plan's row for it", "issue": key,
                  "issue_from": "title", "paths": ["docs/plan.md"], "author": ANN.id}, id=f"gh:push:{sha}")


def test_stk_3449_a_change_that_names_unreleased_work_does_not_close_it(pol):
    """STK-3449 was filed at 15:22:57Z, class D waiting for its release. A runbook commit titled `STK-3449: cutover
    plan row B81 ...` had reached main at 15:23:43Z, and at 15:25:54Z the closer read that push as its change and
    closed it (`close.landed`). It was released at 15:31:57Z. The control plane opened a land on a row from `released`
    on, never from `filed` (its policy/lifecycle.yml:155-160): a change that merged before the work was released is
    not its change, before the release or after it."""
    tl = [ev("issue.created", 0, "r1", "WX-49", status="backlog", impact="C", title="Work under a closed parent")]
    fl = [push(1, "f094f206", "WX-49")]
    board, forge, led = Moves(tl), Forge(fl), SQLiteLedger()
    run(pol, led, board, forge, 3, first=True)
    row = led.get("board:WX-49")
    assert row.data["route"]["start"] == "release" and not intake.released(row, pol, led)
    assert closing.left(row, closing._Index(pol, led, mins(3))) == ["unreleased"]
    assert board.moved == [] and row.closed is None
    tl.append(ev("issue.comment", 8, "c-rel", "WX-49", text="release"))            # Ann releases it
    run(pol, led, board, forge, 9)
    row = led.get("board:WX-49")
    assert intake.released(row, pol, led) and board.moved == [] and row.closed is None
    assert not any(t.rule in (closing.MERGED, closing.ITEM) for t in led.transitions(row.id))
    fl += change(77, "WX-49", 20, 30)                    # its own change, merged after the release, finishes it
    run(pol, led, board, forge, 31)
    assert board.moved == ["WX-49"] and [t.rule for t in closes(led, "WX-49")] == ["close.landed"]


def test_a_merge_closes_work_that_starts_without_a_word_as_before(pol):
    """Class D starts alone in the default pack: it is released from its filing, so its change closes it."""
    tl = [ev("issue.created", 0, "r1", "WX-50", status="todo", impact="D", title="A fix")]
    board, forge, led = Moves(tl), Forge(change(78, "WX-50", 5, 10)), SQLiteLedger()
    run(pol, led, board, forge, 3, first=True)
    run(pol, led, board, forge, 11)
    assert board.moved == ["WX-50"]


# --- an agent's done while work is open -----------------------------------------------------------------------------
def test_an_agents_done_with_a_sub_issue_open_is_moved_back_and_a_persons_stands(pol):
    """STK-3290 (07:54Z on 2026-11-13) and STK-3183 (2026-11-11): the Conductor moved each to done on the board with a
    sub-issue open under it (STK-3375 in review; STK-3187 and STK-3372), and the row closed. The control plane kept a
    row open on an agent's or a script's done while its close guard named anything (cp/intake.py:2133-2141), and
    closed it on a person's done whatever it held."""
    tl = request("WX-7", "WX-8") + [ev("issue.status", 20, "s1", "WX-1", who=CONDUCTOR,
                                       **{"from": "in_progress", "to": "done"})]
    board, forge, led = Moves(tl), Forge([]), SQLiteLedger()
    run(pol, led, board, forge, 8, first=True)
    r = run(pol, led, board, forge, 21)
    assert board.back == [("WX-1", "in_progress")] and r.landed == []
    (t,) = [t for t in led.transitions("board:WX-1") if t.rule == closing.UNDONE]
    assert t.reason == ("Conductor moved it to `done` while WX-7 is open; WX-8 is open. Moved back to "
                        "`in_progress` on the board: an agent's done stands once nothing under it is open.")
    assert board.said == [("WX-1", "Not closed: Conductor moved it to done while WX-7 is open; WX-8 is open. "
                                   "Mandately moved it back to in_progress. It closes once those are closed, or a "
                                   "person closes it.")]
    assert [led.get(f"board:{k}").data["route"]["kind"] for k in ("WX-7", "WX-8")] == ["item", "item"]   # its items
    run(pol, led, board, forge, 25)                      # the board's own event of the move back
    row = led.get("board:WX-1")
    assert (row.state, row.closed) == ("in_progress", None)
    for n in (30, 60):
        run(pol, led, board, forge, n)
    assert board.back == [("WX-1", "in_progress")] and len(board.said) == 1     # once

    tl.append(ev("issue.status", 70, "s2", "WX-1", **{"from": "in_progress", "to": "done"}))   # Ann closes it
    for n in (71, 80):
        run(pol, led, board, forge, n)
    assert len(board.back) == 1 and led.get("board:WX-1").closed == mins(70)


def test_stk_2845_a_script_accounts_done_is_moved_back_too_and_the_note_names_it_by_its_board_name(pol):
    """STK-2845, 21:01Z on 2026-11-13, the first move-back on the operating team's stack: closed by the account its
    sessions and scripts write as (a person's kind of account that the rules list under `agents:`), with its host
    check STK-2848 open. The control plane counted that account as no person either (its people.json: two people).
    The note named it by its address; it names an account as the board does."""
    tl = request("WX-7") + [ev("issue.status", 20, "s1", "WX-1", who=MANDATELY,
                               **{"from": "in_progress", "to": "done"})]
    board, led = Moves(tl), SQLiteLedger()
    board.people = lambda: [Actor(ANN.id, "Ann", "person"), AGENT, Actor(MANDATELY.id, "Session", "person")]
    run(pol, led, board, Forge([]), 8, first=True)
    run(pol, led, board, Forge([]), 21)
    assert board.back == [("WX-1", "in_progress")]
    assert board.said[0][1].startswith("Not closed: Session moved it to done while WX-7 is open.")


def test_an_agents_cancel_stands_and_so_does_its_done_on_finished_work(pol):
    tl = request("WX-7") + [ev("issue.status", 20, "s1", "WX-1", who=CONDUCTOR,
                               **{"from": "in_progress", "to": "cancelled"})]
    board, led = Moves(tl), SQLiteLedger()
    run(pol, led, board, Forge([]), 8, first=True)
    run(pol, led, board, Forge([]), 21)
    assert board.back == [] and led.get("board:WX-1").state == "cancelled"

    tl = request("WX-7") + [ev("issue.status", 15, "s0", "WX-7", **{"from": "todo", "to": "done"}),
                            started(18, "WX-1", "t-1"),
                            ev("issue.status", 20, "s1", "WX-1", who=CONDUCTOR,
                               **{"from": "in_progress", "to": "done"}),
                            finished(22, "WX-1", "t-1")]
    board, led = Moves(tl), SQLiteLedger()
    run(pol, led, board, Forge([]), 8, first=True)
    run(pol, led, board, Forge([]), 21)                  # its own run is live: the run that closes it holds nothing
    assert board.back == [] and led.get("board:WX-1").closed == mins(20)


def test_another_agents_live_run_keeps_an_agents_done_open_and_an_empty_row_lets_every_done_stand(tmp_path):
    pol = rules(tmp_path)
    tl = request("WX-7") + [ev("issue.status", 15, "s0", "WX-7", **{"from": "todo", "to": "done"}),
                            started(18, "WX-1", "t-2", who=AGENT),
                            ev("issue.status", 20, "s1", "WX-1", who=CONDUCTOR,
                               **{"from": "in_progress", "to": "done"})]
    board, led = Moves(tl), SQLiteLedger()
    run(pol, led, board, Forge([]), 8, first=True)
    run(pol, led, board, Forge([]), 21)
    assert board.back == [("WX-1", "in_progress")]
    assert "a run of Claude on it has not ended" in board.said[0][1]

    off = rules(tmp_path / "off", "  keeps_open:               # an agent's or a script's done does not stand while "
                                  "one of these is open under the work:\n    - sub_issue             # it is moved "
                                  "back to where it was, with a note. A person's done always stands, and so\n"
                                  "    - run                   # does a cancel. Leave the list empty and every done "
                                  "stands\n    - change\n    - pass\n ->   keeps_open: []\n")
    board, led = Moves(list(tl)), SQLiteLedger()
    run(off, led, board, Forge([]), 8, first=True)
    run(off, led, board, Forge([]), 21)
    assert board.back == [] and led.get("board:WX-1").closed == mins(20)


# --- open work under closed work ------------------------------------------------------------------------------------
def test_stk_3184_an_open_sub_issue_of_work_a_person_closed_is_a_request_of_its_own(pol):
    """STK-3184 under STK-3182, STK-3206 under STK-3201, STK-809 under STK-714: a person closed the parent with the
    sub-issue open, and it stayed an item of closed work, which dispatch gives to nobody. The control plane closed the
    row on a person's done and left each held part "a row of its own under its own rules" (cp/intake.py:2122
    `board_close`). Here it is routed again, as a request, at its parent's close, and starts as its class says (with
    its parent's release where classes.yml `released_with_parent` is on), so it is planned and given out as any
    request."""
    tl = [ev("issue.created", 0, "r1", "WX-1", status="in_progress", impact="D", title="The viewer"),
          item(1, "WX-7", "WX-1"), item(2, "WX-8", "WX-1"),
          ev("issue.status", 10, "s1", "WX-1", **{"from": "in_progress", "to": "done"})]      # Ann closes WX-1
    board, led = Moves(tl), SQLiteLedger()
    run(pol, led, board, Forge([]), 5, first=True)
    assert led.get("board:WX-7").data["route"]["kind"] == "item"
    run(pol, led, board, Forge([]), 11)
    for key in ("WX-7", "WX-8"):
        row = led.get(f"board:{key}")
        assert (row.data["route"]["kind"], row.data["route"]["start"]) == ("request", "alone")   # class D
        assert intake.released(row, pol, led)
        (t,) = [t for t in led.transitions(row.id) if t.rule == "intake.routed" and t.at == mins(10)]   # at the close
        assert t.reason == f"{key} is a request under WX-1, class D from its impact: it starts without anyone's word."
    run(pol, led, board, Forge([]), 12)
    assert sum(t.rule == "intake.routed" for t in led.transitions("board:WX-7")) == 2      # once
    tl.append(item(20, "WX-9", "WX-1"))                  # filed under work that is closed already: a request too
    run(pol, led, board, Forge([]), 21)
    assert led.get("board:WX-9").data["route"]["kind"] == "request"
    row = led.get("board:WX-8")                          # WX-8 went to an agent to plan, as a request of its own
    row.data["planning"] = {"agent": PLANNER.id, "name": "Planner", "role": "Planner", "at": mins(22).isoformat()}
    led.put(row)
    tl.append(ev("issue.status", 30, "s2", "WX-1", **{"from": "done", "to": "in_progress"}))   # Ann reopens WX-1
    run(pol, led, board, Forge([]), 31)
    assert [led.get(f"board:{k}").data["route"]["kind"] for k in ("WX-7", "WX-8", "WX-9")] == \
        ["item", "request", "item"]                      # its items again, but the one planned on its own


def test_a_closed_item_keeps_its_kind_whatever_comes_after_its_request_closed(pol):
    """Only open work becomes a request of its own. A closed item of a closed request stays its item on every later
    event of its own (its close note, a comment), or the items of every finished request would count as requests:
    the recorded week of the operating team's board (tests/own) replays 18 such sub-issues."""
    tl = request("WX-7", "WX-8") + [
        ev("issue.status", 10, "s7", "WX-7", **{"from": "todo", "to": "done"}),
        ev("issue.status", 11, "s1", "WX-1", **{"from": "in_progress", "to": "done"}),      # Ann closes WX-1
        ev("issue.status", 12, "s8", "WX-8", who=AGENT, **{"from": "todo", "to": "done"}),  # then WX-8 closes
        ev("issue.comment", 13, "c7", "WX-7", text="A note after the close.", impact="D", title="Item WX-7",
           parent="WX-1")]
    board, led = Moves(tl), SQLiteLedger()
    run(pol, led, board, Forge([]), 8, first=True)
    run(pol, led, board, Forge([]), 20)
    assert led.get("board:WX-7").data["route"]["kind"] == "item"       # closed before WX-1: its item for good
    routes = [t.reason.split(",")[0] for t in led.transitions("board:WX-8") if t.rule == "intake.routed"]
    assert routes == ["WX-8 is an item under WX-1", "WX-8 is a request under WX-1"]     # open at WX-1's close
    assert led.get("board:WX-8").data["route"]["kind"] == "request"    # and it closed as the request it had become


def test_a_plans_item_of_a_closed_request_is_a_request_of_its_own_too(pol):
    """STK-3435 and STK-3436 were on STK-3326's plan when it closed: a plan's item, so the check for stranded work
    skipped them, and dispatch gives out nothing of a closed request."""
    tl = request("WX-7", "WX-8") + [ev("issue.status", 10, "s1", "WX-1", **{"from": "in_progress", "to": "done"})]
    board, led = Moves(tl), SQLiteLedger()
    run(pol, led, board, Forge([]), 8, first=True)
    run(pol, led, board, Forge([]), 11)
    assert [led.get(f"board:{k}").data["route"]["kind"] for k in ("WX-7", "WX-8")] == ["request", "request"]


def test_open_work_under_closed_work_that_nothing_routes_shows_on_mand_health(pol):
    """STK-2161, STK-2162, STK-2261, STK-2543, STK-806: open under a parent closed weeks before, and never routed
    (no event of theirs since the ledger began), so neither dispatch nor the stranded-work check read them."""
    from mandately.core.ledger import Row
    led = SQLiteLedger()
    at = mins(600)
    led.put(Row(id="board:WX-1", kind="request", state="done", opened=mins(0), updated=mins(10), closed=mins(10),
                outcome="done", data={"title": "The one decision"}))
    led.put(Row(id="board:WX-7", kind="request", state="todo", opened=mins(1), updated=mins(1),
                data={"title": "A part ceiling", "parent": "WX-1"}))
    led.put(Row(id="board:WX-8", kind="request", state="todo", opened=mins(1), updated=mins(1),
                data={"title": "Held by Ann", "parent": "WX-1", "assignee": ANN.id}))
    led.put(Row(id="board:WX-9", kind="request", state="todo", opened=mins(1), updated=mins(1),
                data={"title": "Parked", "parent": "WX-1", "metadata": {"parked": "until Q1"},     # its mark parks it
                      "route": {"kind": "item", "klass": "D", "read": "impact", "start": "parent", "holders": [],
                                "wait": "parked", "on": None}}))
    found = cracks.find(pol, led, at, roles.pack())
    assert [(c.issue, c.case, c.why) for c in found] == [
        ("WX-7", "closed_parent", "under WX-1, which closed: nothing gives out work left under closed work, and no "
                                  "event has routed it a request of its own since")]


def test_an_agents_done_on_work_in_the_merged_state_is_moved_back_to_the_status_it_had(tmp_path):
    """The `merged` state has no board status: a merge moves the work there while its issue keeps its status. An
    agent's done from it goes back to that status, the same merge moves the work to `merged` again, and the move
    back is no reopen: once its sub-issue closes, the merge that came before closes the work."""
    from test_landing import in_review, rules as landing_rules
    pol = landing_rules(tmp_path)
    tl = [ev("issue.created", 0, "r1", "WX-7", status="todo", impact="D", title="The export"),
          *in_review(2, "WX-7"), item(4, "WX-70", "WX-7")]
    board, forge, led = Moves(tl), Forge(change(41, "WX-7", 5, 10)), SQLiteLedger()
    run(pol, led, board, forge, 12, first=True)
    assert led.get("board:WX-7").state == "merged" and board.moved == []       # WX-70 is open: it holds the close
    tl.append(ev("issue.status", 20, "s1", "WX-7", who=CONDUCTOR, **{"from": "in_review", "to": "done"}))
    run(pol, led, board, forge, 21)
    assert board.back == [("WX-7", "in_review")]
    run(pol, led, board, forge, 25)                      # the board's event of the move back, then the merge again
    row = led.get("board:WX-7")
    assert (row.state, row.closed) == ("merged", None)
    assert closing.reopened_at(row, pol, led) is None
    assert [t.rule for t in led.transitions(row.id) if t.rule in (closing.MERGED, closing.UNDONE)] == [
        "close.merged", "close.undone", "close.merged"]
    tl.append(ev("issue.status", 30, "s2", "WX-70", **{"from": "todo", "to": "done"}))     # Ann closes the sub-issue
    run(pol, led, board, forge, 31)
    assert board.moved == ["WX-7"] and [t.rule for t in closes(led, "WX-7")] == ["close.landed"]
    assert len(board.back) == 1
