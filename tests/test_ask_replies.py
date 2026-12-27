"""STK-3326, the replies part: what a person's reply does to an ask beside answering it, ported from the control plane's
one rule for a reply on an ask's issue (cp/intake.py:1550-1752) as rule rows of lifecycle.yml `asks`.

- N1: an ask whose own issue a person closes on the board is answered as closed (`closed_children`, :1709-1752): the
  closer kept, nobody woken, the work left where it is; Mandately's own close of an answered ask's issue answers
  nothing again; `closed_days` (ASK_LOOKBACK, 7 days) bounds it.
- N2: a reply that answers nothing (`reply`, :1699-1707), or comes within `tell.late_days` after the answer on the ask's
  own issue (`late_reply`, :1654-1672, 3 days), is recorded once on the ask's row and tells whom the control plane's
  `waker` (:1516-1529) woke: the agent that asked, or for Mandately's own ask the agent of `tell.role`, but for the
  quiet cases `tell.quiet` names. The wake names the person as the board does.
- N3: an agent may ask a role `asks.roles` names (cp/asks.py:29 AGENTS): agent work, woken through the board, answered
  by that agent's next comment, the asker's next run (:2238-2251 `run_started`) or a new plan (:1787-1801).
- N4: a no (`asks.no_words`, tools/asks.py:73 NO) declines a go ask (:1567-1577); a release ask is answered by its own
  word, `hold` (declined), or `appetite` and `class` (`asks.also`, :1586-1591); any other word is a reply.
- Case 6: the `ask` tool keeps an ask quiet that `asks.quiet` keeps off the board, as the watch does (the old key,
  read as rows of `asks.reach` since STK-3557).

The cases are the operating team's of 2026-11-13 (STK-3239, STK-3371, STK-3240), each in small: the releaser Bo
answers the Conductor's ask, as the team's releaser did."""
from __future__ import annotations

from dataclasses import replace
from datetime import timedelta
from pathlib import Path

import pytest

from stack_page import ask_items
from mandately.core import asks, brief, deputies, engine, inboxes, plans, policy, selection, tools, watch
from mandately.core.events import Actor, Event
from mandately.core.ledger import Row, SQLiteLedger
from test_ask_issues import ASK_MD, Filing, a_pass, started
from test_intake import AGENT, ANN, BO, ev, filed, mins
from test_intake import rules as intake_rules

CONDUCTOR = Actor("agent-conductor", "Conductor", "agent")
BO_P, ANN_P = Actor(BO, "Bo", "person"), Actor(ANN, "Ann", "person")
ASKS = "asks:\n  metadata: {ledger_kind: ask}\n"     # the default pack's asks block opens so; `quiet` goes after it
WHAT_3239 = "Add five paths to STK-3239's consent so its one build can merge?"
WHAT_3371 = "Widen STK-3371's consent so the page check and the 3D viewer read a cable as one piece too?"
WHAT_3240B = "Should the terms' \"Build content\" paragraph change with \"Prohibited content\"?"
NO = ["no", "not yet", "don't merge it", "dont", "stop", "wait for the review", "decline", "declined", "later",
      "never"]                                 # each of the control plane's NO words but `hold`, in a first line


class Replies(Filing):
    """test_ask_issues' board, which also wakes an agent (core.watch, core.intake) and lists the Conductor."""
    capabilities = Filing.capabilities | frozenset({"runs"})

    def __init__(self, events: list[Event]) -> None:
        super().__init__(events)
        self.woken: list[tuple[str, str, str]] = []

    def people(self):
        return [*super().people(), CONDUCTOR]

    def wake(self, ref, agent, text):
        self.woken.append((ref, agent, text))
        return f"w{len(self.woken)}"


def rules(tmp_path: Path, role: str | None = None, roles: str = "[]", quiet: str = "[]", decides: bool = True,
          closed_days: int = 7, classes: bool = False) -> policy.PolicySet:
    """The default pack; Ann owns; Ann and Bo release, give their go and ship; Bo answers a decide or test ask (with
    `decides`); `role`, the agent told of a reply to Mandately's own ask; `roles`, the roles an agent may ask."""
    intake_rules(tmp_path, "default")
    d = tmp_path / ".mandately-default"
    (d / "people.yml").write_text(f"owner: [{ANN}]\nroles:\n  release: [{ANN}, {BO}]\n  go: [{ANN}, {BO}]\n"
                                  f"  ship: [{ANN}, {BO}]\n" + (f"  decide: [{BO}]\n  accept: [{BO}]\n" if decides else "")
                                  + "agents: [agent-claude, agent-conductor]\n")
    life = (d / "lifecycle.yml").read_text().replace(ASKS, f"{ASKS}  quiet: {quiet}\n", 1)
    life = life.replace("  closed_days: 7\n", f"  closed_days: {closed_days}\n").replace("  roles: []\n",
                                                                                        f"  roles: {roles}\n")
    if role:
        life = life.replace("  tell: {late_days: 3,", f"  tell: {{role: {role}, late_days: 3,")
    if classes:
        life += "words:\n  expedite: {command: release, class: expedite}\n"
        (d / "classes.yml").write_text((d / "classes.yml").read_text().replace(
            "work_classes: []", "work_classes: [expedite, standard]"))
    (d / "lifecycle.yml").write_text(life)
    return policy.load(d)


def work(ref: str = "WX-1", n: float = 0) -> list[Event]:
    """Class D work the agent holds and started: nothing about it asks anyone."""
    return [filed(ref, n, f"{ref}a1", labels=["impact-d"]),
            ev("issue.assigned", n + 1, ref, f"{ref}a2", assignee=AGENT.id, assignee_type="agent"),
            ev("issue.status", n + 2, ref, f"{ref}a3", AGENT, **{"from": "backlog", "to": "in_progress"})]


def agent_ask(what: str, replies: list[str], rec: str, kind: str = "decide", about: str | None = None,
              to: str | None = None) -> str:
    """An agent's ask as Mandately's `ask` tool writes it: `about`, the work, when it is on its own sub-issue."""
    return asks.Ask(ref="WX-1", needs=kind, who=[], what=what, why="Only a person may decide it.",
                    options=[(r, f"it goes on with {r}") for r in replies], recommended=rec,
                    if_no_answer="it waits.", tool=True, about=about, to_role=to).text()


def said(n: float, ref: str, eid: str, text: str, who: Actor = BO_P, **data) -> Event:
    return ev("issue.comment", n, ref, eid, who, text=text, edited=False, **data)


def on_child(n: float = 4, what: str = WHAT_3239, replies=("widen", "hold"), rec: str = "widen") -> list[Event]:
    """The agent's ask on WX-31, its own sub-issue of WX-1, assigned to Ann, as the tool files it (STK-3354)."""
    return [ev("issue.created", n, "WX-31", "c0", AGENT, title=f"WX-1 ask: {what}", status="backlog", metadata=ASK_MD,
               labels=[], parent="WX-1", assignee=ANN, assignee_type="person"),
            said(n + 0.5, "WX-31", "c1", agent_ask(what, list(replies), rec, about="WX-1"), AGENT)]


def tells(board) -> list[tuple[str, str, str]]:
    return list(board.woken)


def releases(led, ref: str = "WX-1") -> list[str]:
    """The `release` words that stood on `ref`, its own and those said on its ask issue."""
    return [t.event for t in led.transitions(f"board:{ref}") if t.rule == "command.release" and t.verdict == "proceed"]


# --- N1: an ask issue closed on the board ------------------------------------------------------------------------------
@pytest.mark.parametrize("status", ["done", "cancelled"])
def test_n1_closing_an_ask_issue_on_the_board_answers_its_ask_as_closed_and_moves_no_work(tmp_path, status):
    """cp/intake.py:1738-1752: the ask is answered, `<child> <status> on the board`, by whoever closed it, and its
    `wake` is None: the close is no word, so WX-1 still waits for its `release`."""
    pol, board, led = rules(tmp_path, role="Conductor"), Replies(started()), SQLiteLedger()
    keep = inboxes.Keep({}, lambda person: {})
    a_pass(pol, led, board, 3, first=True, inbox=keep)
    (row,) = led.rows(kind="ask")
    assert (row.state, row.data["child"]) == ("open", "WX-30")
    board.held.append(ev("issue.status", 10, "WX-30", "b1", BO_P, **{"from": "todo", "to": status}))
    a_pass(pol, led, board, 11, inbox=keep)
    row = led.get(row.id)
    assert (row.state, row.outcome, row.closed, row.data["by"], row.data["text"]) == (
        "answered", "closed", mins(10), BO, f"WX-30 {status} on the board")
    assert [t.rule for t in led.transitions(row.id)][:2] == ["ask.opened", "ask.closed"]
    assert list(led.transitions(row.id))[1].reason == f"{BO} closed WX-30 on the board ({status}), which answers the " \
                                                      "ask as closed. Nothing moves on WX-1."
    assert releases(led) == [] and tells(board) == []
    a_pass(pol, led, board, 12, inbox=keep)
    assert [t.rule for t in led.transitions(row.id)].count("ask.closed") == 1


def test_n1_mandatelys_own_close_of_an_answered_asks_issue_or_a_close_past_closed_days_answers_nothing(tmp_path):
    pol, board, led = rules(tmp_path / "past", closed_days=0), Replies(started()), SQLiteLedger()
    a_pass(pol, led, board, 3, first=True)
    board.held.append(ev("issue.status", 10, "WX-30", "b1", BO_P, **{"from": "todo", "to": "done"}))
    a_pass(pol, led, board, 11)
    (row,) = led.rows(kind="ask")
    assert (row.state, row.closed) == ("open", None)
    pol, board, led = rules(tmp_path), Replies(started()), SQLiteLedger()
    keep = inboxes.Keep({}, lambda person: {})
    a_pass(pol, led, board, 3, first=True, inbox=keep)
    board.held.append(said(5, "WX-30", "r1", "release", parent="WX-1", metadata=ASK_MD))
    a_pass(pol, led, board, 6, inbox=keep)
    assert board.closed == ["WX-30"]                    # the keeper closes the answered ask's own issue
    board.held.append(ev("issue.status", 7, "WX-30", "m1", asks.ASKER, **{"from": "todo", "to": "done"}))
    a_pass(pol, led, board, 8, inbox=keep)
    (row,) = led.rows(kind="ask")
    assert [t.rule for t in led.transitions(row.id)] == ["ask.opened", "ask.release", "ask.inbox"]



def test_n1_the_merge_checks_ask_waits_for_its_word_though_its_issue_closed(tmp_path):
    """cp/intake.py:1720-1723: the gate's go ask whose change still waits on a go is not answered by its child's
    close; the merge check settles its own asks (core.watch `_check_asks`)."""
    pol, board, led = rules(tmp_path), Replies(work() + [ev("issue.created", 3, "WX-30", "x0", asks.ASKER,
                                                             title="WX-1 ask: merging", metadata=ASK_MD, labels=[],
                                                             parent="WX-1", status="todo")]), SQLiteLedger()
    a_pass(pol, led, board, 4, first=True)
    ask = asks.Ask(ref="WX-1", needs="go", who=[ANN, BO], what="Merging wexby/api#41 waits for a `go`.", why="",
                   options=[("go", "it merges"), ("hold", "it waits")], recommended="go", if_no_answer="it waits.")
    raised = Event("git", "check.ask", mins(4), "wexby/api#41", asks.ASKER, id="check:x")
    asks.opened(ask, raised, watch.CHECK_RULE, asks.Posted("c9", "WX-30", ANN), mins(4), led,
                data={"change": "wexby/api#41"})
    board.held.append(ev("issue.status", 10, "WX-30", "b1", BO_P, **{"from": "todo", "to": "done"}))
    a_pass(pol, led, board, 11)
    (row,) = led.rows(kind="ask")
    assert row.state == "open"


# --- N2: a reply that answers nothing, or comes after the answer ------------------------------------------------------
def test_n2_stk_3239_a_question_back_is_recorded_once_and_wakes_the_agent_that_asked_once(tmp_path):
    pol, board, led = rules(tmp_path), Replies(work() + on_child()), SQLiteLedger()
    a_pass(pol, led, board, 6, first=True)
    board.held.append(said(14, "WX-31", "q1", "Why five paths, not the three the brief names?"))
    a_pass(pol, led, board, 15)
    (row,) = asks.asked("WX-1", led)
    assert (row.state, row.closed) == ("open", None)
    (heard,) = row.data["heard"]
    assert (heard["why"], heard["by"], heard["comment"], heard["on"]) == ("question", BO, "q1", "WX-31")
    assert [t.rule for t in led.transitions(row.id)] == ["ask.opened", "ask.reply"]
    assert tells(board) == [("WX-1", AGENT.id, f"Bo replied on WX-31 to your ask about WX-1: {WHAT_3239} It asks a "
                                                "question, so the ask stays open: answer it, and ask again if a "
                                                "decision is still open.")]
    a_pass(pol, led, board, 16)
    assert len(tells(board)) == 1 and len(led.get(row.id).data["heard"]) == 1


def test_n2_stk_3240_a_late_reply_within_the_days_is_told_once_and_one_after_them_is_not(tmp_path):
    """STK-3240: `37 too` answered the ask at 09:08, and the releaser said `37 too` again at 09:22."""
    pol = rules(tmp_path)
    board, led = Replies(work() + on_child(what=WHAT_3240B, replies=("37 too", "33 only"), rec="37 too")), \
        SQLiteLedger()
    a_pass(pol, led, board, 6, first=True)
    board.held.append(said(10, "WX-31", "a1", "37 too"))
    a_pass(pol, led, board, 11)
    (row,) = asks.asked("WX-1", led)
    assert (row.state, row.data["took"]) == ("answered", "37 too")
    assert tells(board)[0][2].startswith("Bo replied `37 too` on WX-31 to your ask about WX-1")    # the board name
    board.held.append(said(24, "WX-31", "a2", "37 too"))
    a_pass(pol, led, board, 25)
    (heard,) = led.get(row.id).data["heard"]
    assert (heard["why"], heard["comment"]) == ("late", "a2")
    assert tells(board)[1] == ("WX-1", AGENT.id, f"Bo replied on WX-31 to your ask about WX-1: {WHAT_3240B} It came "
                                                 "after the ask was answered: read it and act on it.")
    board.held.append(said(10 + 3 * 24 * 60 + 1, "WX-31", "a3", "and 41 too"))
    a_pass(pol, led, board, 10 + 3 * 24 * 60 + 2)
    assert len(led.get(row.id).data["heard"]) == 1 and len(tells(board)) == 2


def test_n2_a_reply_that_mentions_the_agent_is_recorded_and_told_by_the_mention_alone(tmp_path):
    pol, board, led = rules(tmp_path), Replies(work() + on_child()), SQLiteLedger()
    a_pass(pol, led, board, 6, first=True)
    board.held.append(said(14, "WX-31", "q1", "[@Claude](mention://agent/claude) why five?",
                           mentions=[{"id": AGENT.id, "name": "Claude"}]))
    a_pass(pol, led, board, 15)
    (row,) = asks.asked("WX-1", led)
    assert row.data["heard"][0]["why"] == "question" and tells(board) == []


def test_n2_stk_3371_a_reply_on_the_work_the_agent_holds_is_recorded_and_the_board_wakes_it(tmp_path):
    """STK-3371's ask was on the work, which the agent holds: the board starts its run on a person's comment there."""
    pol = rules(tmp_path)
    board, led = Replies(work() + [said(4, "WX-1", "k1", agent_ask(WHAT_3371, ["widen both", "widen pdf"],
                                                                     "widen both"), AGENT)]), SQLiteLedger()
    a_pass(pol, led, board, 6, first=True)
    board.held.append(said(10, "WX-1", "q1", "What does the viewer change cost?"))
    a_pass(pol, led, board, 11)
    (row,) = asks.asked("WX-1", led)
    assert (row.state, row.data["heard"][0]["why"], tells(board)) == ("open", "question", [])


def test_n2_a_reply_to_mandatelys_own_ask_tells_the_role_and_without_one_nobody(tmp_path):
    for role, told in ((None, []), ("Conductor", [("WX-1", CONDUCTOR.id, "Bo replied on WX-30 to Mandately's ask about "
                                                   "WX-1: Work on WX-1 waits for a `release`. It asks a question, so "
                                                   "the ask stays open: answer it, and ask again if a decision is "
                                                   "still open.")])):
        pol, board, led = rules(tmp_path / str(role), role=role), Replies(started()), SQLiteLedger()
        a_pass(pol, led, board, 3, first=True)
        board.held.append(said(5, "WX-30", "q1", "Can it wait for the review?", parent="WX-1", metadata=ASK_MD))
        a_pass(pol, led, board, 6)
        (row,) = led.rows(kind="ask")
        assert (row.state, row.data["heard"][0]["why"]) == ("open", "question")
        assert tells(board) == told, role


def test_n2_a_reply_in_the_thread_of_mandatelys_own_ask_is_heard_on_that_ask(tmp_path):
    """A reply under the ask's own comment (`reply_to`, as the board names its event) is that ask's (asks `_is`)."""
    pol, board, led = rules(tmp_path), Replies(started()), SQLiteLedger()
    a_pass(pol, led, board, 3, first=True)
    (row,) = led.rows(kind="ask")
    assert row.data.get("comment")
    board.held.append(said(5, "WX-30", "q1", "Can it wait for the review?", parent="WX-1", metadata=ASK_MD,
                           reply_to=row.data["comment"]))
    a_pass(pol, led, board, 6)
    (row,) = led.rows(kind="ask")
    assert (row.state, row.data["heard"][0]["why"], row.data["heard"][0]["comment"]) == ("open", "question", "q1")


def test_n2_a_near_miss_on_mandatelys_own_ask_is_quiet_and_gets_its_one_note_from_intake(tmp_path):
    """The control plane's gate read a near-miss go itself and woke nobody (cp/intake.py:1702); STK-3317 answers the
    person once under their comment, and nothing adds a second note."""
    pol, board, led = rules(tmp_path, role="Conductor"), Replies(started()), SQLiteLedger()
    a_pass(pol, led, board, 3, first=True)
    board.held.append(said(5, "WX-30", "n1", "release it after the review", parent="WX-1", metadata=ASK_MD))
    a_pass(pol, led, board, 6)
    (row,) = led.rows(kind="ask")
    assert (row.state, row.data["heard"][0]["why"], tells(board)) == ("open", "near_miss", [])
    assert len([p for p in board.posted if p[1].startswith("This comment decided nothing")]) == 1


def test_n2_a_late_word_mandately_reads_is_told_to_nobody(tmp_path):
    pol, board, led = rules(tmp_path, role="Conductor"), Replies(started()), SQLiteLedger()
    a_pass(pol, led, board, 3, first=True)
    board.held.append(said(5, "WX-30", "r1", "release", parent="WX-1", metadata=ASK_MD))
    a_pass(pol, led, board, 6)
    board.held.append(said(8, "WX-30", "r2", "hold", parent="WX-1", metadata=ASK_MD))
    a_pass(pol, led, board, 9)
    (row,) = led.rows(kind="ask")
    assert (row.state, row.data["heard"][0]["why"], row.data["heard"][0]["quiet"]) == ("answered", "late",
                                                                                     "late_word")
    assert tells(board) == []


# --- N3: a worker's ask to a role ---------------------------------------------------------------------------------------
def to_conductor(n: float = 4) -> list[Event]:
    """The Lander's ask to the Conductor on its item, as the `ask` tool posts it through the board's `wake`."""
    return [said(n, "WX-1", "w1", "[@Conductor](mention://agent/conductor)\n\n" + agent_ask(
        "Send WX-1 back to the Planner? Its brief names a file that is gone.", ["send back", "go on"], "send back",
        to="Conductor"), AGENT, mentions=[{"id": CONDUCTOR.id, "name": "Conductor"}])]


RUNNER = Actor("agent-runner", "Runner", "agent")


def started_by(who: Actor) -> Event:
    """A run of `who` starting on WX-1 at minute 10."""
    return ev("run.started", 10, "WX-1/runs/t-2", "run:t-2:started", who, job_id="t-2", request="WX-1",
              agent=who.id, runner="multica", trigger="assignment")


def asker_woken(board) -> list[tuple[str, str, str]]:
    """The board's wakes of the asker, Claude: the Conductor's own, for the mention the ask expected a run of
    (core.starts), are not the answer's."""
    return [w for w in board.woken if w[1] == AGENT.id]


@pytest.mark.parametrize("answer, outcome", [
    (said(10, "WX-1", "c2", "Sent back: the Planner rewrites the brief.", CONDUCTOR), "agent"),
    (started_by(AGENT), "re-dispatched"),          # the asker given the item again
    (started_by(RUNNER), "re-dispatched"),         # another worker given it (cp/intake.py:2238-2251, any worker)
])
def test_n3_an_ask_to_the_conductor_is_agent_work_answered_by_its_comment_or_a_workers_next_run(
        tmp_path, answer, outcome):
    pol = rules(tmp_path, roles="[Conductor]")
    board, led = Replies(work() + to_conductor()), SQLiteLedger()
    a_pass(pol, led, board, 6, first=True)
    (row,) = asks.asked("WX-1", led)
    assert (row.state, row.data["to_role"], row.data["to"], row.data["who"]) == ("open", "Conductor", CONDUCTOR.id, [])
    assert board.filed == [] and board.posted == []                 # no ask issue, nothing to a person
    assert ask_items(pol, led, ANN, mins(6), set(), None) == ([], [])
    assert selection.row_wait("WX-1", mins(6), pol, led) is None    # agent work: the item waits on no person
    board.held.append(said(8, "WX-1", "p1", "send back", ANN_P))  # a person answers no agent's work
    a_pass(pol, led, board, 9)
    assert led.get(row.id).state == "open"
    board.held.append(answer)
    a_pass(pol, led, board, 11)
    row = led.get(row.id)
    assert (row.state, row.outcome, row.closed) == ("answered", outcome, mins(10))
    relay = ("WX-1", AGENT.id, "Conductor replied `Sent back: the Planner rewrites the brief.` on WX-1 to your ask "
                               "about WX-1: Send WX-1 back to the Planner? Its brief names a file that is gone.")
    assert asker_woken(board) == ([relay] if outcome == "agent" else [])     # a run that answered it needs no wake
    a_pass(pol, led, board, 12)
    assert len(asker_woken(board)) == (outcome == "agent")                   # once


def test_n3_an_answer_that_mentions_the_asker_wakes_it_on_the_board_and_mandately_adds_no_wake(tmp_path):
    """The Conductor's `send back [@Lander]` on STK-3627 started the Lander's run itself; a relay would start a second.
    `_relayed` relays only an answer that names nobody it asked for, as STK-4817's `look` at 16:34 on 2026-12-06."""
    pol = rules(tmp_path, roles="[Conductor]")
    board, led = Replies(work() + to_conductor()), SQLiteLedger()
    a_pass(pol, led, board, 6, first=True)
    board.held.append(said(10, "WX-1", "c2", f"[@Claude](mention://agent/{AGENT.id})\n\nsend back", CONDUCTOR,
                           mentions=[{"id": AGENT.id, "name": "Claude"}]))
    a_pass(pol, led, board, 11)
    (row,) = asks.asked("WX-1", led)
    assert (row.state, row.outcome, row.data["text"]) == ("answered", "agent", "Conductor answered: send back")
    assert asker_woken(board) == []


def test_n3_a_run_of_the_agent_it_asked_answers_nothing(tmp_path):
    pol = rules(tmp_path, roles="[Conductor]")
    board, led = Replies(work() + to_conductor() + [started_by(CONDUCTOR)]), SQLiteLedger()
    a_pass(pol, led, board, 11, first=True)
    (row,) = asks.asked("WX-1", led)
    assert (row.state, row.closed) == ("open", None)


def test_n3_a_new_plan_naming_the_item_answers_its_ask_to_the_conductor(tmp_path):
    pol = rules(tmp_path, roles="[Conductor]")
    board, led = Replies(work() + to_conductor()), SQLiteLedger()
    a_pass(pol, led, board, 6, first=True)
    req = Row(id="board:WX-9", kind="request", state="in_progress", opened=mins(0), updated=mins(12),
              data={"plan": [{"key": "WX-1", "title": "x", "role": "Lander", "order": 1, "after": [],
                              "serves": None, "comment": "p9"}]})
    led.put(req)
    plan = said(12, "WX-9", "p9", "Plan for WX-9", CONDUCTOR)
    assert asks.replanned(req, plan, led) == [led.get(asks.asked("WX-1", led)[0].id)]
    (row,) = asks.asked("WX-1", led)
    assert (row.state, row.outcome, row.closed) == ("answered", "re-planned", mins(12))


@pytest.mark.parametrize("mark", [plans.MARK, plans.DRAFT_MARK, plans.MATRIX_MARK, asks.TOOL_MARK])
def test_stk_5303_a_comment_a_tool_posted_is_no_answer_and_a_plan_closes_the_ask_as_re_planned(tmp_path, mark):
    """STK-5303: the Conductor's plan on STK-4677, its last line plans.py's MARK, closed the Lander's ask to the
    Conductor as its reply and woke the Lander with "Conductor replied `Plan for STK-4677, in order:`". A tool's comment,
    even one whose first line is a reply the ask offers, answers nothing and is no ask's word (`relayed`); the plan
    closes the ask as `re-planned`, which wakes nobody."""
    pol = rules(tmp_path, roles="[Conductor]")
    board, led = Replies(work() + to_conductor()), SQLiteLedger()
    a_pass(pol, led, board, 6, first=True)
    plan = said(10, "WX-1", "p1", f"send back\n\n1. WX-1 for Lander\n\n{mark}", CONDUCTOR)
    assert asks.relayed(plan, pol, led) == plan                     # read by every reader, as any tool's comment
    board.held.append(plan)
    a_pass(pol, led, board, 11)
    (row,) = asks.asked("WX-1", led)
    assert (row.state, row.closed) == ("open", None)
    assert asker_woken(board) == []
    req = Row(id="board:WX-1", kind="request", state="in_progress", opened=mins(0), updated=mins(10),
              data={"plan": [{"key": "WX-1", "title": "x", "role": "Lander", "order": 1, "after": [],
                              "serves": None, "comment": "p1"}]})
    assert [r.id for r in asks.replanned(req, plan, led)] == [row.id]
    row = led.get(row.id)
    assert (row.state, row.outcome, row.closed) == ("answered", "re-planned", mins(10))
    board.held.append(said(12, "WX-1", "c3", "Sent back: the Planner rewrites the brief.", CONDUCTOR))
    a_pass(pol, led, board, 13)
    assert asker_woken(board) == []                                 # closed already: a later reply relays nothing


def test_stk_5303_the_same_agents_plain_comment_still_answers_its_ask_and_is_relayed(tmp_path):
    pol = rules(tmp_path, roles="[Conductor]")
    board, led = Replies(work() + to_conductor()), SQLiteLedger()
    a_pass(pol, led, board, 6, first=True)
    board.held.append(said(10, "WX-1", "c2", f"send back\n\nThe brief names a file that is gone. {plans.MARK}",
                           CONDUCTOR))                              # the mark inside a line is no tool's last line
    a_pass(pol, led, board, 11)
    (row,) = asks.asked("WX-1", led)
    assert (row.state, row.outcome) == ("answered", "agent")
    assert [w[2].split(" on ")[0] for w in asker_woken(board)] == ["Conductor replied `send back`"]


# --- N4: a no, and a release ask's other words ---------------------------------------------------------------------------
def go_ask(tmp_path, role: str | None = "Conductor"):
    """A `go` ask of Mandately's on WX-30, the ask issue under WX-1."""
    pol = rules(tmp_path, role=role)
    board = Replies(work() + [ev("issue.created", 3, "WX-30", "x0", asks.ASKER, title="WX-1 ask: merging",
                                 metadata=ASK_MD, labels=[], parent="WX-1", status="todo")])
    led = SQLiteLedger()
    a_pass(pol, led, board, 4, first=True)
    ask = asks.Ask(ref="WX-1", needs="go", who=[ANN, BO], what="Merging wexby/api#41 waits for a `go`.", why="",
                   options=[("go", "it merges"), ("hold", "it waits")], recommended="go", if_no_answer="it waits.")
    asks.opened(ask, Event("board", "x", mins(4), "WX-1", asks.ASKER, id="go1"), "classes.D.go",
                asks.Posted("c9", "WX-30", ANN), mins(4), led)
    return pol, board, led


@pytest.mark.parametrize("line", NO)
def test_n4_each_no_word_declines_a_go_ask_and_wakes_the_role_as_the_control_planes_answer_did(tmp_path, line):
    pol, board, led = go_ask(tmp_path)
    board.held.append(said(10, "WX-30", "n1", line, parent="WX-1", metadata=ASK_MD))
    a_pass(pol, led, board, 11)
    (row,) = led.rows(kind="ask")
    assert (row.state, row.outcome, row.data["by"], row.data["text"]) == ("held", "declined", BO, line)
    assert [t.rule for t in led.transitions(row.id)] == ["ask.opened", "ask.declined"]
    ((ref, agent, text),) = tells(board)
    assert (ref, agent) == ("WX-1", CONDUCTOR.id) and text.endswith(
        "It says no, so the ask is closed as declined and the work stays where it is: read what they meant.")
    assert led.get("board:WX-1").state == "in_progress"            # no hold is recorded on the work


def test_n4_hold_on_a_go_ask_holds_it_and_wakes_nobody_and_prose_is_no_go(tmp_path):
    pol, board, led = go_ask(tmp_path)
    board.held.append(said(10, "WX-30", "h1", "hold", parent="WX-1", metadata=ASK_MD))
    a_pass(pol, led, board, 11)
    (row,) = led.rows(kind="ask")
    assert (row.state, row.outcome, tells(board)) == ("held", "hold", [])
    pol, board, led = go_ask(tmp_path / "prose")
    board.held.append(said(10, "WX-30", "h2", "looks fine to me", parent="WX-1", metadata=ASK_MD))
    a_pass(pol, led, board, 11)
    (row,) = led.rows(kind="ask")
    assert (row.state, row.data["heard"][0]["why"]) == ("open", "not_a_go")
    assert tells(board)[0][2].endswith("It is no `go`, so the ask stays open: read what they meant and act on it.")


@pytest.mark.parametrize("line", NO)
def test_n4_a_no_word_on_a_release_ask_answers_nothing_and_tells_the_role(tmp_path, line):
    """cp/intake.py:1586-1591: a release ask is answered by `release` or `expedite`, `hold`, `appetite` or `class`;
    anything else is a reply that wakes the asker."""
    pol, board, led = rules(tmp_path, role="Conductor"), Replies(started()), SQLiteLedger()
    a_pass(pol, led, board, 3, first=True)
    board.held.append(said(5, "WX-30", "n1", line, parent="WX-1", metadata=ASK_MD))
    a_pass(pol, led, board, 6)
    (row,) = led.rows(kind="ask")
    assert (row.state, row.data["heard"][0]["why"]) == ("open", "off_reply")
    assert [(r, a) for r, a, _ in tells(board)] == [("WX-1", CONDUCTOR.id)]


@pytest.mark.parametrize("line, state, word", [
    ("hold", "held", "hold"),
    ("appetite 5", "answered", "appetite"),
    ("class expedite", "answered", "class"),
    ("expedite", "answered", "class"),                 # a team's word that, on work started already, sets its class
    ("release", "answered", "release"),
])
def test_n4_a_release_ask_is_answered_by_release_hold_appetite_or_class(tmp_path, line, state, word):
    pol, board, led = rules(tmp_path, role="Conductor", classes=True), Replies(started()), SQLiteLedger()
    a_pass(pol, led, board, 3, first=True)
    board.held.append(said(5, "WX-30", "w1", line, parent="WX-1", metadata=ASK_MD))
    a_pass(pol, led, board, 6)
    (row,) = led.rows(kind="ask")
    assert (row.state, row.data["word"], tells(board)) == (state, word, [])
    assert bool(releases(led)) == (word == "release")


# --- what a reply does, read against the ask's own row (STK-6318) ------------------------------------------------------
DEPUTY_PEOPLE = """owner: [ann]
roles: {release: [ann, bea], go: [ann, bea], ship: [ann, bea], decide: [ann], accept: [ann]}
agents: [claude, watcher]
consent: {ann: ["scope: wx/api:src/*", "keys: none"]}
deputy: {ann: {board: deputy-ann, zone: deputies, seat: ann-deputy}}
"""
# a word another reader reads (core.commands) that each kind of ask offers no reply for, and a deputy may say
OFF = {"decide": "go", "test": "go", "go": "release", "ship": "go", "release": "go"}
WHERE = {"work": ("WX-1", {}), "ask issue": ("WX-9", {}), "page": ("WX-9", {"said_in": "ui"})}
WHO = {"person": Actor("ann", "Ann", "person"), "deputy": Actor("deputy-ann", "Ann's deputy", "agent")}


def asked_events(asker: str, kind: str, reply: str, where: str, who: str, then: str | None = None) -> list[Event]:
    """Work WX-1, released, and an ask of `kind` about it on its own ask issue WX-9, assigned to Ann's deputy: the
    agent's (`asker` "agent", through the `ask` tool) or the watch's own (as the account it posts as); then `reply`,
    said `where` by `who`, and the person's `then` on the work."""
    ref, data = WHERE[where]
    replies = ["ok", "changes: <what to fix>"] if kind in ("decide", "test") else [kind, "hold"]
    ask = asks.Ask(ref="WX-1", needs=kind, who=[], what=f"WX-1 waits for a {kind}.", why="Only a person may.",
                   options=[(r, "it goes on so") for r in replies], recommended=replies[0], if_no_answer="it waits.",
                   tool=asker == "agent", about="WX-1" if asker == "agent" else None)
    by = Actor("claude", "Claude", "agent") if asker == "agent" else Actor("watcher", "Mandately", "person")
    out = [ev("issue.created", 0, "WX-1", "c1", Actor("bea", "Bea"), status="todo", title="Search", metadata={},
              labels=["impact-c"], consent_block="scope: wx/api:src/a.py", creator="bea"),
           said(1, "WX-1", "rel", "release", WHO["person"]),
           ev("issue.created", 2, "WX-9", "c9", by, status="backlog", title="WX-1 ask", metadata=dict(ASK_MD),
              labels=[], parent="WX-1", assignee="deputy-ann", assignee_type="agent"),
           said(3, "WX-9", "ask", ask.text(), by), said(4, ref, "reply", reply, WHO[who], **data)]
    return out + ([said(5, "WX-1", "then", then, WHO["person"])] if then else [])


def watched(pol, events: list[Event], asker: str, kind: str) -> SQLiteLedger:
    """The events as the watch's pass records them (core.watch `run_once`): a deputy's word as its person's, the engine,
    an agent's ask and the replies to it (core.asks `track`), and the watch's own ask, which it opened when it posted
    it, closed by its word (core.watch `_close`)."""
    led = SQLiteLedger()
    for e in events:
        e = deputies.stand_in(e, pol, led)
        t = engine.apply(e, pol, led)
        asks.track(e, t, pol, led)
        if e.id == "ask" and asker == "watch":
            replies = [kind, "hold"]
            asks.opened(asks.Ask(ref="WX-1", needs=kind, who=["ann"], what=f"WX-1 waits for a {kind}.", why="",
                                 options=[(r, "it goes on so") for r in replies], recommended=kind,
                                 if_no_answer="it waits."), e, "check.ask",
                        asks.Posted("ask", "WX-9", "ann", deputy="deputy-ann"), e.at, led)
        for ref in ("WX-1", "WX-9"):
            watch._close(ref, pol, led)
    return led


@pytest.mark.parametrize("asker, kind", [("agent", k) for k in asks.AGENT_KINDS] +
                         [("watch", k) for k in asks.BINDS])
def test_a_reply_is_read_against_the_asks_row_by_the_watch_and_the_brief_alike(tmp_path, asker, kind):
    """For every kind of an agent's ask, and the watch's own for a `go` or a `ship`, wherever a reply is said and whoever
    says it (the person, or their deputy, whose word counts as theirs): (a) a word another reader reads that is none of
    the ask's replies leaves the ask open, and is heard where the ask was asked; (b) a `hold` given as the reply to an
    ask for a `go` or a `ship` holds that word's reader alone, and the person's word the ask asked for lifts it, as the
    watch's ledger and the board's replay (core.brief, what `brief` reads) both read it, and the merge check's read
    (core.gate) agrees. Before, a word that took none of the replies closed a decide or test ask (a `widen` and a `go`
    closed two looks), `hold` with its reason after it took no ask, and the replay never bound a hold on the watch's own
    ask, so `brief` read the work held until a `release`."""
    intake_rules(tmp_path, "default")
    d = tmp_path / ".mandately-default"
    (d / "people.yml").write_text(DEPUTY_PEOPLE)
    pol = policy.load(d)
    for where, who in [(w, p) for w in WHERE for p in WHO if not (w == "page" and p == "deputy")]:
        case = f"{asker} {kind} ask, {who} on the {where}"
        events = asked_events(asker, kind, OFF[kind], where, who)
        for led in (watched(pol, events, asker, kind), brief.replay(events, pol)):
            (row,) = led.rows(kind="ask")
            assert (row.state, row.closed) == ("open", None), case
            assert [h["comment"] for h in row.data.get("heard") or []] == ([] if where == "work" else ["reply"]), case
        if kind not in asks.BINDS:
            continue
        held, lifted = asked_events(asker, kind, "hold: CI is pending", where, who), \
            asked_events(asker, kind, "hold: CI is pending", where, who, then=kind)
        for led, after in [(watched(pol, held, asker, kind), False), (brief.replay(held, pol), False),
                           (watched(pol, lifted, asker, kind), True), (brief.replay(lifted, pol), True)]:
            (row,) = led.rows(kind="ask")
            rows = engine.lineage("board:WX-1", None, led)
            assert (row.state, engine.held(rows, led, pol, for_word=kind)) == ("held", None if after else "ann"), case
            assert engine.held(rows, led, pol) is None, case                                # brief's `hold_by`
            assert engine.held(rows, led, pol, also=("go",), for_word="go") == (               # the merge check's
                None if after or kind != "go" else "ann"), case


def test_a_mistake_in_the_reply_rows_names_its_file_and_key(tmp_path):
    for n, (rows, said_) in enumerate((
            ("  closed_days: -1\n", "`asks.closed_days`"), ("  no_words: [No]\n", "`asks.no_words`"),
            ("  also: {release: [nod]}\n", "`asks.also`"), ("  tell: {quiet: [loud]}\n", "`asks.tell.quiet`"),
            ("  tell: {late_days: x}\n", "`asks.tell.late_days`"), ("  roles: Conductor\n", "`asks.roles`"))):
        d = tmp_path / str(n)
        intake_rules(d, "default")
        f = d / ".mandately-default" / "lifecycle.yml"
        key = rows.split(":")[0]
        f.write_text("\n".join(ln for ln in f.read_text().split("\n") if not ln.startswith(key + ":"))
                     .replace("asks:\n", "asks:\n" + rows, 1))
        with pytest.raises(policy.PolicyError, match=said_):
            policy.load(f.parent)


# --- case 6: the `ask` tool keeps a quiet ask quiet -----------------------------------------------------------------------
from test_mcp import GOOD_ASK, RUN, call, connect, filed as filed_issues, posts, text  # noqa: E402
from mandately.core import mcp  # noqa: E402


def tool_server(pol, ledger=None, metadata: dict | None = None, extra: dict | None = None):
    from fake_http import issue
    from test_mcp import DESCRIPTION, timeline
    one = issue("WX-7", 10, created=0, labels=[{"name": "impact-d"}], description=DESCRIPTION,
                metadata=metadata or {})
    b, fake = connect(timeline(), extra={"/api/issues/WX-7": one, **(extra or {})})
    ctx = tools.Context(policy=pol, board=b, env=RUN, repo="wexby/api", on=True, ledger=ledger)
    return mcp.Server(tools.TOOLS, lambda: ctx, tools.INSTRUCTIONS, "0.0.0"), fake


def tool_rules(tmp_path: Path, quiet: str = "[release]", roles: str = "[]") -> policy.PolicySet:
    import shutil
    d = tmp_path / ".mandately"
    shutil.copytree(Path(__file__).resolve().parents[1] / "src" / "mandately" / "packs" / "default", d)
    (d / "people.yml").write_text(f"owner: [{ANN}]\nroles:\n  release: [{ANN}]\n  go: [{ANN}]\n  ship: [{ANN}]\n"
                                  "agents: [multica-agent:a-claude, multica-agent:a-conductor, "
                                  "mandately@wexby.example]\n")
    (d / "lifecycle.yml").write_text((d / "lifecycle.yml").read_text().replace(ASKS, f"{ASKS}  quiet: {quiet}\n", 1)
                                     .replace("  roles: []\n", f"  roles: {roles}\n"))
    return policy.load(d)


RELEASE_ASK = {**GOOD_ASK, "kind": "release", "question": "Release WX-7's second part now?",
               "options": [{"reply": "release now", "does": "the second part starts"},
                           {"reply": "hold", "does": "it waits for the first"}], "recommended": "release now"}


def test_case_6_a_quiet_release_ask_from_the_tool_is_opened_on_the_ledger_and_posted_nowhere(tmp_path):
    pol, led = tool_rules(tmp_path), SQLiteLedger()
    s, fake = tool_server(pol, led)
    r = call(s, "ask", RELEASE_ASK)
    assert not r["isError"], text(r)
    assert filed_issues(fake) == [] and posts(fake) == [] and posts(fake, "/api/issues/WX-7/comments") == []
    assert text(r).startswith(f"Asked {ANN} on the stack's Inbox, not on the board: your rules keep this ask off it "
                              "(lifecycle.yml asks.quiet).")
    (row,) = led.rows(kind="ask")
    assert (row.state, row.data["quiet"], row.data["asked_by"], row.data["who"], row.refs) == (
        "open", True, "multica-agent:a-claude", [ANN], ["board:WX-7"])
    again = call(s, "ask", RELEASE_ASK)
    assert text(again).startswith("An equal ask is open on WX-7")         # the agent does not ask twice
    assert len(list(led.rows(kind="ask"))) == 1


def test_case_6_a_decide_ask_still_posts_and_an_urgent_release_ask_posts_too(tmp_path):
    pol = tool_rules(tmp_path)
    s, fake = tool_server(pol, SQLiteLedger())
    assert not call(s, "ask", GOOD_ASK)["isError"] and len(filed_issues(fake)) == 1
    s, fake = tool_server(pol, SQLiteLedger(), metadata={"class": "expedite"})
    r = call(s, "ask", RELEASE_ASK)
    assert not r["isError"] and len(filed_issues(fake)) == 1 and len(posts(fake)) == 1, text(r)


def test_case_6_a_quiet_ask_with_no_ledger_at_hand_is_posted_on_the_board_as_today_and_says_so(tmp_path):
    """An agent that cannot ask at all is worse off than an ask in the Inbox: with no stack's ledger to keep it on, the
    tool posts it on its ask issue for the one person, as it does on main, and says why."""
    s, fake = tool_server(tool_rules(tmp_path))
    r = call(s, "ask", RELEASE_ASK)
    assert not r["isError"], text(r)
    assert len(filed_issues(fake)) == 1 and len(posts(fake)) == 1
    assert text(r).startswith(f"Asked {ANN} on WX-31, a sub-issue of WX-7 assigned to them.")
    assert text(r).endswith("Your rules keep this ask off the board (lifecycle.yml asks.quiet), but this server "
                            "holds no stack's ledger to keep it on, so it was posted on the board.")


# --- N3 at the tool ----------------------------------------------------------------------------------------------------
AGENTS = {"/api/agents": [{"id": "a-claude", "name": "claude"}, {"id": "a-conductor", "name": "Conductor"}]}
TO_CONDUCTOR = {**GOOD_ASK, "to": "Conductor"}


def test_n3_the_tool_refuses_a_role_the_rules_do_not_name_and_says_why(tmp_path):
    s, fake = tool_server(tool_rules(tmp_path), extra=AGENTS)
    r = call(s, "ask", TO_CONDUCTOR)
    assert r["isError"] and text(r) == (
        "Refused, nothing posted: your rules let an agent ask no role (lifecycle.yml `asks.roles`), so Conductor "
        "cannot be asked. A decision only a person takes: leave `to` out.")
    assert posts(fake, "/api/issues/WX-7/comments") == [] and filed_issues(fake) == []


def test_n3_the_tool_asks_a_named_role_through_the_board_on_the_issue_and_files_nothing(tmp_path):
    s, fake = tool_server(tool_rules(tmp_path, roles="[Conductor]"), extra=AGENTS)
    r = call(s, "ask", TO_CONDUCTOR)
    assert not r["isError"], text(r)
    (body,) = posts(fake, "/api/issues/WX-7/comments")
    assert body["content"].startswith("[@Conductor](mention://agent/a-conductor)\n\nASK (decide): Widen the scope")
    assert "\n\nTo Conductor.\n\n" + asks.TOOL_MARK in body["content"] and filed_issues(fake) == []
    assert asks.raised(body["content"])["to"] == "Conductor"
    assert text(r) == ("Asked Conductor on WX-7: agent work, so no person is asked. Conductor's next comment on WX-7 "
                       "answers it, and so do a new run on WX-7, yours or another worker's, and a new plan for it. "
                       "End your run.")


class RefusesAssignment:
    """A transport that answers a filing with an assignee as Multica answered the `ask` tool on STK-5294 (HTTP
    `status`), and passes everything else to the fake board (STK-5303)."""

    def __init__(self, fake, status: int) -> None:
        self.fake, self.status, self.refused = fake, status, 0

    def __call__(self, method, url, headers, body):
        import json
        import urllib.parse
        if method == "POST" and urllib.parse.urlsplit(url).path == "/api/issues" and json.loads(body).get(
                "assignee_id"):
            self.refused += 1
            return self.status, {}, b'{"error": "you do not have permission to assign work to this agent"}'
        return self.fake(method, url, headers, body)


def refusing_server(pol, status: int):
    from fake_http import issue
    from test_mcp import DESCRIPTION, timeline
    one = issue("WX-7", 10, created=0, labels=[{"name": "impact-d"}], description=DESCRIPTION)
    b, fake = connect(timeline(), extra={"/api/issues/WX-7": one})
    b.http.transport = refuses = RefusesAssignment(fake, status)
    ctx = tools.Context(policy=pol, board=b, env=RUN, repo="wexby/api", on=True)
    return mcp.Server(tools.TOOLS, lambda: ctx, tools.INSTRUCTIONS, "0.0.0"), fake, refuses


def test_stk_5303_the_tool_files_its_ask_unassigned_when_the_board_refuses_the_assignment_and_says_so(tmp_path):
    s, fake, refuses = refusing_server(tool_rules(tmp_path, quiet="[]"), 403)
    r = call(s, "ask", GOOD_ASK)
    assert not r["isError"], text(r)
    (filing,) = filed_issues(fake)
    assert refuses.refused == 1 and "assignee_id" not in filing and filing["parent_issue_id"] == "id-WX-7"
    assert filing["description"].endswith(asks.UNASSIGNED)
    (body,) = posts(fake)
    assert body["content"].startswith("[@Ann](mention://member/u-ann)\n\nASK (decide): Widen the scope to docs/?")
    assert text(r).startswith(f"Asked {ANN} on WX-31, a sub-issue of WX-7 unassigned, as the board refused to assign "
                              "it to them, so its comment names them.")


def test_stk_5303_any_other_refusal_of_the_filing_still_fails_the_tool_and_posts_nothing(tmp_path):
    s, fake, refuses = refusing_server(tool_rules(tmp_path, quiet="[]"), 500)
    r = call(s, "ask", GOOD_ASK)
    assert r["isError"] and refuses.refused == 1
    assert filed_issues(fake) == [] and posts(fake) == []


@pytest.mark.parametrize("assignee, unassigned", [(ANN, False), (None, True)])
def test_stk_5303_an_agents_ask_on_a_sub_issue_that_is_nobodys_says_so_on_its_row(tmp_path, assignee, unassigned):
    pol = rules(tmp_path)
    events = on_child()
    events[0] = replace(events[0], data={**events[0].data, "assignee": assignee,
                                         "assignee_type": "person" if assignee else None})
    board, led = Replies(work() + events), SQLiteLedger()
    a_pass(pol, led, board, 6, first=True)
    (row,) = asks.asked("WX-1", led)
    assert (row.state, row.data["child"], bool(row.data.get("unassigned"))) == ("open", "WX-31", unassigned)
    (opened,) = [t for t in led.transitions(row.id) if t.rule == "ask.opened"]
    assert ("(WX-31 is unassigned: its comment named them)" in opened.reason) == unassigned


def test_case_6_the_quiet_ask_answered_on_the_stacks_inbox_closes_and_wakes_the_agent(tmp_path):
    """The board never sees a word given on the stack's page (core.words), so the agent that asked is woken there."""
    from mandately.core import words
    pol, led = tool_rules(tmp_path), SQLiteLedger()
    s, _ = tool_server(pol, led)
    assert not call(s, "ask", RELEASE_ASK)["isError"]
    (row,) = led.rows(kind="ask")
    words.say(led, ANN, "Ann", "WX-7", "release now", at=row.opened + timedelta(minutes=5))
    board = Replies([])
    watch.run_once(pol, led, board, start=row.opened - timedelta(minutes=1), now=row.opened + timedelta(minutes=6))
    row = led.get(row.id)
    assert (row.state, row.data["took"], row.data["by"]) == ("answered", "release now", ANN)
    assert tells(board) == [("WX-7", "multica-agent:a-claude", "Ann replied `release now` on the stack's page to your "
                                                               "ask about WX-7: Release WX-7's second part now?")]


def test_n2_stk_3239s_consent_block_on_a_go_ask_is_read_by_the_engine_so_it_is_kept_and_tells_nobody(tmp_path):
    """The `## Consent` block the releaser posted on STK-3239 on 2026-11-13 at 08:02Z, here as a reply on Mandately's
    own ask for a `go`: the engine takes the block itself (core.engine `_take_consent`, on the work or its ask issue),
    as the merge check reads a bounds reply, so it is a reply of the quiet case `bounds`, never told as no `go`."""
    pol, board, led = go_ask(tmp_path)
    block = ("## Consent\nscope: wexby:admin/src/app/(dashboard)/moderation/*\nscope: wexby:admin/src/lib/api-client.ts\n"
             "scope: wexby:admin/src/i18n/messages/en/moderation.json\nscope: wexby:api/alembic/versions/*\n"
             "scope: wexby:api/app/models/moderation.py")
    board.held.append(said(10, "WX-30", "s1", block, parent="WX-1", metadata=ASK_MD))
    a_pass(pol, led, board, 11)
    (row,) = led.rows(kind="ask")
    (heard,) = row.data["heard"]
    assert (row.state, heard["why"], heard["quiet"], heard["tell"]) == ("open", "bounds", "bounds", None)
    a_pass(pol, led, board, 12)
    assert tells(board) == [] and len(led.get(row.id).data["heard"]) == 1


def test_the_executors_host_ask_keeps_its_own_rules(tmp_path):
    """core.reactions' `host.blocks` row asks the owner for a session, recorded `hosts.asked` (its RULES): its replies
    are its own reader's, so neither a no, a question nor its issue's close on the board answers or records anything
    here."""
    from test_hostasks import HOSTS, lineage
    pol = rules(tmp_path, role="Conductor")
    d = tmp_path / ".mandately-default"
    (d / "lifecycle.yml").write_text((d / "lifecycle.yml").read_text() + HOSTS + "  ask: blocking\n")
    pol = policy.load(d)
    board, led = Replies(lineage()), SQLiteLedger()
    a_pass(pol, led, board, 3, first=True)
    (row,) = led.rows(kind="ask")
    assert (row.data["rule"], row.data["child"]) == ("hosts.asked", "WX-30")
    board.held += [said(5, "WX-30", "h1", "not yet", ANN_P, parent="WX-2", metadata=ASK_MD),
                   said(6, "WX-30", "h2", "Which machine?", ANN_P, parent="WX-2", metadata=ASK_MD),
                   ev("issue.status", 7, "WX-30", "h3", ANN_P, **{"from": "todo", "to": "done"})]
    a_pass(pol, led, board, 8)
    row = led.get(row.id)
    assert (row.state, row.data.get("heard"), tells(board)) == ("open", None, [])


@pytest.mark.parametrize("answer, taken", [
    ("ok. Three small follow-ups for a new item:", True),     # STK-4093: a full stop, then more, takes `ok`
    ("ok.", True), ("ok", True), ("`ok`", True), ("ok looks right", True),
    ("ok ...", True), ("ok .", True),                        # only stops after it: `norm` leaves `ok `, no word
    ("ok, but change the colour", False), ("ok,", False),    # a comma or `but` qualifies it: the owner, 2026-11-23
    ("ok but change the colour", False), ("okay", False), ("not ok", False)])
def test_stk_4116_a_reply_takes_an_option_ended_by_a_full_stop_and_not_one_qualified(answer, taken):
    assert asks.takes(answer, "ok") is taken


@pytest.mark.parametrize("answer, option, taken", [
    ("changes: the button overlaps the field", "changes: <what to fix>", True),
    ("changes:", "changes: <what to fix>", True),           # their points on the lines after it
    ("Changes: the colour", "changes: <what>", True), ("not ok: blurry", "not ok: <what is wrong>", True),
    ("changes", "changes: <what>", True), ("changesx", "changes: <what>", False), ("ok", "changes: <what>", False),
    ("ok", "ok", True)])
def test_stk_4844_a_reply_that_ends_in_what_the_person_fills_in_takes_their_words(answer, option, taken):
    """185 of the 228 looks on the operating team's ledger (12 November to 4 December 2026) offered `changes: <what to
    fix>` or its like, which no answer took, so a deputy's `changes: ...` counted for nobody (core.deputies `judge`)."""
    assert asks.takes(answer, option) is taken


def test_stk_4844_a_look_that_says_nothing_should_change_keeps_it_on_its_row(tmp_path):
    """The `ask` tool's `same` writes SAME_LINE after the replies; the watch reads it back onto the ask's row as `same`,
    which the look kit reads (core.look_kit). Only a `test` ask says it. A `changes: ...` reply keeps the person's words
    as its `word`, and the reply it took as `took`."""
    look = asks.Ask(ref="WX-1", needs="test", who=[], what="Does the page look unchanged?", why="Only a person looks.",
                    options=[("ok", "it merges"), ("changes: <what to fix>", "it goes back")], recommended="ok",
                    if_no_answer="it waits.", tool=True, same=True)
    assert asks.SAME_LINE in look.text() and asks.raised(look.text())["same"] is True
    assert asks.raised(replace(look, same=False).text())["same"] is False
    assert asks.problems(replace(look, needs="decide")) == ["only a `test` ask says nothing should change"]
    assert asks.problems(look) == []
    pol, board, led = rules(tmp_path), Replies(work() + [
        said(3, "WX-1", "x1", look.text(), AGENT), said(4, "WX-1", "x2", "changes: the button overlaps the field")]), \
        SQLiteLedger()
    a_pass(pol, led, board, 6, first=True)
    (row,) = led.rows(kind="ask")
    assert (row.data["same"], row.state, row.data["took"], row.data["word"]) == (
        True, "answered", "changes: <what to fix>", "changes: the button overlaps the field")


def test_stk_4844_a_reply_taken_by_its_head_reads_as_its_head():
    row = Row("board:WX-1/asks/a1", "ask", "answered", mins(1), mins(1), refs=["board:WX-1"],
              data={"asked_by": "claude", "replies": ["ok", "changes: <what to fix>"], "took": "changes: <what to fix>",
                    "word": "changes: the field is too pale"})
    assert asks.said_word(row) == "changes"
    row.data.update(took="ok", word="ok")
    assert asks.said_word(row) == "ok"
