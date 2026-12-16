"""Timeouts that act (STK-2688): with writes on, a watch pass gives work that has waited in a state past its
`timeout_h` one ask, to the person the wait is on, and none again for the same round of the wait. A state with
`repeat_h` asks again, and one with `escalate_to` then asks that role (STK-2969). One with `close_after_h` and
`close_to` closes the work its last ask left waiting (STK-3005), and its issue moves to the board status that means
`close_to` (STK-3084). Against a board in memory: no test touches the network."""
from __future__ import annotations

import dataclasses
import re
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from conftest import FakeBoard, FakeForge, aged, private_pack, format_4
from mandately.adapters.base import WritesOff
from mandately.core import adoption, asks, health, migrations, policy, timeouts, watch
from mandately.core.events import Actor, Event
from mandately.core.ledger import Row, SQLiteLedger, Transition
from mandately.evidence import chain

PACKS = Path(__file__).resolve().parents[1] / "src" / "mandately" / "packs"
T0 = datetime(2026, 11, 16, 9, 0, tzinfo=timezone.utc)
ANN, REV, DEV, LEAD = "ann@wexby.example", "rev@wexby.example", "dev@wexby.example", "lead@wexby.example"
AGENT = Actor("agent-claude", "Claude", "agent")


# The packs' ask issue (lifecycle.yml `asks.metadata`): the board here closes issues (`issues`) but files none, so
# its rules mark no ask issue and each ask is a comment on its work.
ASK_ISSUE = "  metadata: {ledger_kind: ask}\n"


def mins(n: float) -> datetime:
    return T0 + timedelta(minutes=n)


class Board(FakeBoard):
    """A board in memory: the events it holds, its members, the comments posted on it and the status moves written to
    it. A move is read back as the board's own `issue.status` event, by the watch's login: a person, as with a token of
    one."""
    capabilities = frozenset({"issues"})
    name = "memory"

    def __init__(self, events: list[Event], writes: bool = True, refuse: list[bool] | None = None,
                 members: tuple[str, ...] = (ANN, REV, DEV), refuse_moves: list[bool] | None = None) -> None:
        self.held, self.writes, self.refuse, self.members = events, writes, list(refuse or []), members
        self.refuse_moves = list(refuse_moves or [])
        self.posted: list[tuple[str, str, list[str]]] = []
        self.moved: list[tuple[str, str]] = []
        self.at = T0                            # the pass's time, set by `run`: when a move is written

    def status(self, ref: str) -> str:
        now = ""
        for e in sorted((e for e in self.held if e.ref == ref), key=lambda e: e.at):
            now = str(e.data.get("to") or e.data.get("status") or now)
        return now

    def close_issue(self, ref, status=None):
        """Multica's write: never moves an issue that is done or cancelled already."""
        if not self.writes:
            raise WritesOff("memory", "board")
        if self.refuse_moves and self.refuse_moves.pop(0):
            raise RuntimeError("503 from the board")
        was = self.status(ref)
        if was in ("done", "cancelled"):
            return False
        self.moved.append((ref, status))
        self.held.append(Event("board", "issue.status", self.at, ref, Actor(ANN, "Ann"), {"from": was, "to": status},
                               id=f"m{len(self.moved)}"))
        return True

    def events(self, since, until=None):
        return [e for e in self.held if since <= e.at < until]

    def people(self):
        return [Actor(m, m, "person") for m in self.members] + [AGENT]

    def comment(self, ref, text, mention=()):
        if self.refuse and self.refuse.pop(0):
            raise RuntimeError("503 from the board")
        self.posted.append((ref, text, list(mention)))
        return f"c{len(self.posted)}"


@pytest.fixture
def pol(tmp_path: Path) -> policy.PolicySet:
    d = tmp_path / ".mandately"
    shutil.copytree(PACKS / "default", d)
    (d / "people.yml").write_text(f"owner: [{ANN}]\nroles:\n  release: [{ANN}]\n  go: [{ANN}]\n  ship: [{ANN}]\n"
                                  f"  reviewer: [{REV}]\nagents: [agent-claude]\n")
    life = (d / "lifecycle.yml").read_text()
    life = life.replace(ASK_ISSUE, "", 1)              # its board files no ask issue
    for a, b in (("in_review: {owner: reviewer, category: started}", "in_review: {owner: reviewer, timeout_h: 1}"),
                 ("in_progress: {owner: assignee, category: started}", "in_progress: {owner: assignee, timeout_h: 4}"),
                 ("    open: {category: started}", "    open: {timeout_h: 24}"),
                 ("    started: {category: started}", "    started: {owner: owner, timeout_h: 2}")):
        assert a in life
        life = life.replace(a, b)
    (d / "lifecycle.yml").write_text(format_4(life))
    return policy.load(d)


def ev(kind: str, n: float, eid: str, ref: str = "WX-7", who: Actor = Actor(ANN, "Ann"), **data) -> Event:
    return Event("board", kind, mins(n), ref, who, data, id=eid)


def filed() -> list[Event]:
    """WX-7, class D (it starts alone): filed, then moved to review at minute 10."""
    return [ev("issue.created", 0, "g1", status="todo", impact="D", title="Fix the export"),
            ev("issue.status", 10, "g2", who=AGENT, **{"from": "todo", "to": "in_review"})]


def run(pol, led, board, n: float, first: bool = False) -> watch.PassResult:
    board.at = mins(n)
    return watch.run_once(pol, led, board, start=T0 - timedelta(minutes=5) if first else None, now=mins(n))


def timeout_asks(led) -> list:
    return [r for r in led.rows(kind="ask") if r.data.get("timeout")]



# --- an ask offers only what a reply can carry out (STK-5602) ----------------------------------------------------------
# Each kind a time limit asks about: its row, the state given a `timeout_h` here and the line that gives it one. A red
# main and a budget's month have no move a person makes on the board; every other kind has one.
LATE = {
    "request": ("board:WX-7", "in_review", {}, None),
    "build": ("board:WX-8", "in_review", {}, None),
    "land": ("git:wx/api#4", "open", {"issue": "WX-7"}, None),
    "run": ("run:t-1", "started", {}, None),
    "step": ("step:WX-9", "opened", {}, ("    opened: {owner: owner, category: unstarted}",
                                         "    opened: {owner: owner, timeout_h: 2}")),
    "ship": ("ship:t-1", "failed", {}, ("    failed: {owner: ship, category: started}",
                                        "    failed: {owner: ship, timeout_h: 2}")),
    "incident": ("incident:alerts:api@1", "triaging", {"name": "api 500s"},
                 ("    triaging: {owner: owner, category: started}", "    triaging: {owner: owner, timeout_h: 2}")),
    "main": ("main:wx/api/check@222222222222", "red", {"repo": "wx/api", "check": "check"},
             ("    red: {owner: owner, category: started}", "    red: {owner: owner, timeout_h: 2}")),
    "spend": ("spend:llm@2026-11", "past_cap", {"budget": "llm", "ask_issue": "WX-5"},
              ("    past_cap: {owner: owner, category: started}", "    past_cap: {owner: owner, timeout_h: 2}")),
}


@pytest.fixture
def every(pol, tmp_path: Path) -> policy.PolicySet:
    """`pol` with a `timeout_h` on a state of each kind LATE names."""
    f = tmp_path / ".mandately" / "lifecycle.yml"
    life = f.read_text()
    for *_, line in LATE.values():
        if line is not None:
            assert line[0] in life, line[0]
            life = life.replace(line[0], line[1])
    f.write_text(life)
    return policy.load(f.parent)


def late_row(kind: str) -> tuple[SQLiteLedger, Row]:
    """A ledger with one row of `kind` that entered its LATE state at T0, refs its issue WX-7 where it has no own."""
    rid, state, data, _ = LATE[kind]
    led = SQLiteLedger()
    row = Row(rid, kind, state, T0, T0, refs=[] if kind in ("request", "build") else ["board:WX-7"], data=dict(data))
    led.put(row)
    led.record(Transition(rid, T0, state, "x", "bot", from_state="", event=f"{rid}#in", verdict="record", rule="r"))
    return led, row


def test_a_late_review_gets_one_ask_and_none_again_for_the_same_wait(pol):
    board = Board(filed())
    led = SQLiteLedger()
    r = run(pol, led, board, 30, first=True)             # 20 minutes in review: not late yet
    assert board.posted == [] and timeout_asks(led) == [] and r.posted == 0

    r = run(pol, led, board, 80)                         # 70 minutes: past the hour
    assert (r.posted, r.asks, r.unposted) == (1, 0, [])  # the pass's asks count verdicts, not timeouts
    ((ref, text, mention),) = board.posted
    assert ref == "WX-7" and mention == [ANN]              # one person: the owner, of those who hold `reviewer`
    assert text.startswith("ASK (reviewer): WX-7 has waited 1.2 hours in `in_review`. Its limit is 1 hour.\n"
                           "Your rules let work wait 1 hour in `in_review` (lifecycle.yml: request.states.in_review."
                           "timeout_h@")
    assert "- move WX-7 out of `in_review`: this ask closes (recommended)\n- `hold`: " in text
    assert "If no answer: it stays in `in_review`. Nobody is asked again while it waits there." in text
    assert text.endswith("Reply: move WX-7 out of `in_review` or `hold`.")
    (ask,) = timeout_asks(led)
    assert ask.id == "board:WX-7/asks/g2#timeout"
    assert (ask.state, ask.refs, ask.data["needs"], ask.data["who"], ask.data["comment"]) == \
        ("open", ["board:WX-7"], "reviewer", [ANN, REV], "c1")
    assert ask.data["timeout"] == {"row": "board:WX-7", "state": "in_review", "wait": "g2#timeout", "entered": "g2"}
    mark = [t for t in led.transitions("board:WX-7") if t.rule.startswith("timeout.")]
    assert [(t.rule.split("@")[0], t.from_state, t.to_state, t.event, t.actor_type) for t in mark] == \
        [("timeout.request.in_review", "in_review", "in_review", "g2#timeout", "bot")]

    # a second pass, a later one, and a re-read of the whole history into the same ledger: nothing more
    run(pol, led, board, 81)
    run(pol, led, board, 300)
    watch.run_once(pol, led, board, now=mins(301))
    assert len(board.posted) == 1 and len(timeout_asks(led)) == 1
    assert chain.verify(led.chain()) == []


def test_the_record_holds_across_a_restart(pol, tmp_path):
    board = Board(filed())
    path = tmp_path / "ledger.db"
    run(pol, SQLiteLedger(path), board, 80, first=True)
    run(pol, SQLiteLedger(path), board, 90)              # a new process reads the same file
    assert len(board.posted) == 1


def test_leaving_the_state_closes_the_ask_and_coming_back_is_a_new_wait(pol):
    tl = filed()
    board = Board(tl)
    led = SQLiteLedger()
    run(pol, led, board, 80, first=True)
    tl.append(ev("issue.status", 90, "g3", who=AGENT, **{"from": "in_review", "to": "in_progress"}))
    run(pol, led, board, 100)
    first = led.get("board:WX-7/asks/g2#timeout")
    assert (first.state, first.outcome, first.closed) == ("moved", "moved", mins(90))
    last = list(led.transitions(first.id))[-1]
    assert (last.rule, last.from_state, last.to_state, last.event) == ("ask.moved", "open", "moved", "g3")

    tl.append(ev("issue.status", 120, "g4", who=AGENT, **{"from": "in_progress", "to": "in_review"}))
    run(pol, led, board, 150)                            # back in review, 30 minutes: not late
    assert len(board.posted) == 1
    run(pol, led, board, 190)                            # 70 minutes: the new wait is late
    assert len(board.posted) == 2 and board.posted[1][1].startswith("ASK (reviewer): WX-7 has waited 1.2 hours")
    assert led.get("board:WX-7/asks/g4#timeout").state == "open"


def test_closing_the_work_closes_the_ask(pol):
    tl = filed()
    board = Board(tl)
    led = SQLiteLedger()
    run(pol, led, board, 80, first=True)
    tl.append(ev("issue.status", 85, "g3", **{"from": "in_review", "to": "done"}))
    run(pol, led, board, 95)
    ask = led.get("board:WX-7/asks/g2#timeout")
    assert (ask.state, ask.closed) == ("moved", mins(85))


def test_a_hold_from_someone_asked_closes_it_and_one_from_anyone_else_does_not(pol, every, tmp_path):
    tl = filed()
    board = Board(tl)
    led = SQLiteLedger()
    run(pol, led, board, 80, first=True)
    tl.append(ev("issue.comment", 85, "g3", who=Actor(DEV, "Dev"), text="hold"))    # not among those asked
    tl.append(ev("issue.comment", 86, "g4", who=AGENT, text="hold"))                # an agent
    run(pol, led, board, 90)
    assert led.get("board:WX-7/asks/g2#timeout").state == "open"
    tl.append(ev("issue.comment", 95, "g5", who=Actor(REV, "Rev"), text="hold - waiting on the vendor"))
    r = run(pol, led, board, 100)
    ask = led.get("board:WX-7/asks/g2#timeout")
    assert r.answered == 1 and (ask.state, ask.outcome, ask.data["by"]) == ("held", "hold", REV)
    run(pol, led, board, 200)
    assert len(board.posted) == 1
    # STK-5602: the `hold` of a red main's or a budget's ask is kept on its row (`mark`), so core.asks `_limit_reply`
    # takes it where the ask was posted, on its own ask issue too, which carries a word nowhere when it is under the
    # control issue; the ask closes answered with it, and the wait gets no second round.
    f = tmp_path / ".mandately" / "lifecycle.yml"
    life = f.read_text()
    for kind in timeouts.UNMOVED:
        life = life.replace(LATE[kind][3][1], LATE[kind][3][1].replace("}", ", repeat_h: 1}"))
    f.write_text(life)
    pol_ = policy.load(f.parent)
    for kind in sorted(timeouts.UNMOVED):
        led, row = late_row(kind)
        (w,) = timeouts.late(pol_, led, mins(121))
        ask = asks.opened(timeouts.ask_for(w, *timeouts.owners(row, pol_, led), pol_, mins(121), led),
                          timeouts.raised_by(w), "r", "c1", mins(121), led, asks.raised_from(w.event, row.id, led))
        ask.data["child"] = "WX-90"             # its own ask issue (core.asks `own_issue`)
        timeouts.mark(ask, w, led)
        timeouts.record(w, *timeouts.owners(row, pol_, led), pol_, mins(121), led)
        assert ask.data["timeout"]["replies"] == ["hold"], kind
        assert [x.round for x in timeouts.late(pol_, led, mins(200))] == [timeouts.AGAIN], kind   # before a hold
        said = Event("board", "issue.comment", mins(130), "WX-90", Actor(ANN, "Ann", "person"), {"text": "hold"},
                     id="h1")
        rows = list(led.rows(kind="ask"))
        assert asks._limit_reply(dataclasses.replace(said, ref="WX-7"), "hold", ANN, pol_, rows, led) is None, kind
        got = asks._limit_reply(said, "hold", ANN, pol_, rows, led)
        assert got is not None and (got.state, got.outcome, got.data["took"]) == ("answered", "hold", "hold"), kind
        assert [t.rule for t in led.transitions(got.id)][-1] == "ask.hold", kind
        assert [r.id for r in timeouts.replied(led)] == [got.id], kind
        (later,) = timeouts.late(pol_, led, mins(200))
        assert later.round == timeouts.FIRST, kind  # a `hold` ends the rounds: no second ask


def test_a_hold_said_before_the_limit_means_nobody_is_chased(pol):
    tl = filed() + [ev("issue.comment", 20, "g3", who=Actor(REV, "Rev"), text="hold")]
    board = Board(tl)
    led = SQLiteLedger()
    run(pol, led, board, 80, first=True)
    assert board.posted == [] and timeout_asks(led) == []


def test_with_writes_off_nothing_is_posted_or_recorded(pol):
    board = Board(filed(), writes=False)
    led = SQLiteLedger()
    run(pol, led, board, 80, first=True)
    assert board.posted == [] and list(led.rows(kind="ask")) == []
    assert not any(t.rule.startswith("timeout.") for t in led.transitions())


def test_an_unposted_ask_is_retried_then_withdrawn_once_the_work_moves(pol):
    tl = filed()
    board = Board(tl, refuse=[True, True])
    led = SQLiteLedger()
    r = run(pol, led, board, 80, first=True)
    ask = led.get("board:WX-7/asks/g2#timeout")
    assert ask.state == "unposted" and r.unposted == ["WX-7: the board refused it: 503 from the board"]
    r = run(pol, led, board, 90)                         # refused again: still waiting, no second row
    assert r.unposted and len(timeout_asks(led)) == 1
    tl.append(ev("issue.status", 95, "g3", who=AGENT, **{"from": "in_review", "to": "in_progress"}))
    run(pol, led, board, 100)
    ask = led.get(ask.id)
    assert (ask.state, ask.outcome) == ("withdrawn", "withdrawn") and board.posted == []
    last = list(led.transitions(ask.id))[-1]
    assert (last.rule, last.event) == ("ask.withdrawn", "g3#withdrawn")


def test_an_unposted_ask_is_posted_on_a_later_pass_with_its_hours_as_they_stand(pol):
    board = Board(filed(), refuse=[True])
    led = SQLiteLedger()
    run(pol, led, board, 80, first=True)
    r = run(pol, led, board, 130)
    assert r.posted == 1 and led.get("board:WX-7/asks/g2#timeout").state == "open"
    assert board.posted[0][1].startswith("ASK (reviewer): WX-7 has waited 2 hours in `in_review`.")


def test_a_timeout_ask_given_to_one_person_is_posted_again_to_them_alone(pol):
    # STK-5443, in STK-5412's shape: given to the reviewer (`to`), who the owner may answer too (`who`)
    board = Board(filed(), refuse=[True])
    led = SQLiteLedger()
    run(pol, led, board, 80, first=True)
    row = led.get("board:WX-7/asks/g2#timeout")
    row.data.update({"to": REV, "who": [ANN, REV]})
    led.put(row)
    res = watch.PassResult()
    watch._retry_timeout(row, board, pol, led, mins(130), res)
    assert res.posted == 1 and [mention for _, _, mention in board.posted] == [[REV]]
    assert led.get(row.id).state == "open"


def assigned(to: str, kind: str) -> list[Event]:
    """WX-7 assigned to `to`, then started at minute 10 (class D: alone)."""
    return [ev("issue.created", 0, "g1", status="todo", impact="D"),
            ev("issue.assigned", 5, "g2", assignee=to, assignee_type=kind),
            ev("issue.status", 10, "g3", who=AGENT, **{"from": "todo", "to": "in_progress"})]


# Who `in_progress`'s wait asks (STK-3354): a person assigned, on their own work with no mention; an agent falls
# back to the owner, who is mentioned.
ASSIGNEE = (
    ("a person assigned: asked on their own work", DEV, "person",
     "ASK (assignee): WX-7 has waited 4.2 hours in `in_progress`. Its limit is 4 hours.", [], "assignee", DEV),
    ("an agent assigned: falls back to the owner", AGENT.id, "agent", "ASK (owner): ", [ANN], "assignee_type",
     "agent"),
)


@pytest.mark.parametrize("name, to, kind, want_prefix, want_mention, key, want_val",
                         ASSIGNEE, ids=[row[0] for row in ASSIGNEE])
def test_assignee_is_the_person_assigned_or_falls_back_to_the_owner_for_an_agent(pol, name, to, kind, want_prefix,
                                                                                 want_mention, key, want_val):
    board = Board(assigned(to, kind))
    led = SQLiteLedger()
    run(pol, led, board, 260, first=True)
    ((_, text, mention),) = board.posted
    assert text.startswith(want_prefix)
    assert mention == want_mention
    assert led.get("board:WX-7").data[key] == want_val


def change(issue: str | None) -> list[Event]:
    data = {"repo": "wexby/api", "number": 41, "title": "Fix the export", "author": "dev", "author_type": "person"}
    if issue:
        data["issue"] = issue
    return [Event("git", "pr.opened", mins(10), "wexby/api#41", Actor("dev", "Dev"), data, id="gh:41:opened")]


class Forge(FakeForge):
    name = "memory"
    capabilities = frozenset()                      # it gives no capability's methods

    def __init__(self, events):
        self.held = events

    def events(self, since, until=None):
        return [e for e in self.held if since <= e.at < until]


def test_a_late_change_asks_on_its_issue_and_each_kinds_ask_offers_a_move_only_where_one_is_made_on_the_board(
        pol, every):
    """STK-5602: STK-5600, 2026-12-12: main's check `compiler` passed its `red` limit, and its ask recommended moving
    the check out of `red`; the owner clicked it in the Inbox and nothing reached the ledger, as only a green run moves
    a red main. A red main's and a budget's ask say what moves them, recommend no reply and offer `hold` alone, which
    their row keeps as its reply; every other kind's ask keeps its move, recommended, and `hold`."""
    board = Board(filed()[:1])
    led = SQLiteLedger()
    watch.run_once(pol, led, board, Forge(change("WX-7")), start=T0 - timedelta(minutes=5), now=mins(25 * 60))
    ((ref, text, mention),) = board.posted
    assert ref == "WX-7" and mention == [ANN]
    assert text.startswith("ASK (owner): wexby/api#41 has waited 24.8 hours in `open`. Its limit is 24 hours.")
    assert led.get("board:WX-7/asks/gh:41:opened#timeout").data["timeout"]["row"] == "git:wexby/api#41"
    assert set(timeouts.UNMOVED) == {"main", "spend"} <= set(timeouts.NAMED)
    for kind in sorted(LATE):
        led, row = late_row(kind)
        w = timeouts.wait(row, every, led)
        assert w is not None and w.late(mins(25 * 60)), kind      # past each limit: a change's is 24 hours
        ask = timeouts.ask_for(w, *timeouts.owners(row, every, led), every, mins(25 * 60), led)
        if kind in timeouts.UNMOVED:
            assert (ask.move, ask.replies, ask.recommended, w.replies) == (None, ["hold"], "none", ("hold",)), kind
            assert "Nothing on the board moves it: " in ask.what and "Recommended: none (" in ask.text(), kind
            assert "move " not in ask.text().lower(), kind
        else:
            assert ask.move is not None and ask.recommended == ask.move[0] and ask.replies == ["hold"], kind
            assert ask.move[0].startswith("move ") and w.replies == (), kind


def test_a_late_run_asks_on_the_issue_it_works_on(pol):
    tl = filed()[:1] + [ev("run.started", 10, "run:t1:started", ref="WX-7/runs/t1", who=AGENT,
                           job_id="t1", request="WX-7", agent=AGENT.id)]
    board = Board(tl)
    led = SQLiteLedger()
    run(pol, led, board, 140, first=True)
    ((ref, text, _),) = board.posted
    assert ref == "WX-7" and text.startswith("ASK (owner): An agent's run on WX-7 has waited 2.2 hours in `started`.")


def test_the_private_packs_review_timeout(tmp_path):
    d = tmp_path / ".mandately"
    shutil.copytree(private_pack(), d)
    shutil.copy(PACKS / "default" / "prices.yml", d)
    (d / "people.yml").write_text(f"owner: [{ANN}]\nroles:\n  release: [{ANN}]\n  go: [{ANN}]\n  ship: [{ANN}]\n"
                                  f"  reviewer: [{REV}]\nagents: [agent-claude]\n")
    (d / "lifecycle.yml").write_text(format_4((d / "lifecycle.yml").read_text().replace(ASK_ISSUE, "", 1)))
    pol = policy.load(d)
    for states in (pol.states, pol.build_states):          # the control plane's built.ask.180, max 1: once, at 3 h
        assert states["built"]["timeout_h"] == 3 and "repeat_h" not in states["built"]
    assert (pol.playbooks.waits["waits_on"], pol.playbooks.waits["parked"]) == ("waiting_on", "parked")
    board = Board([ev("issue.created", 0, "g1", status="todo", impact="D"),
                   ev("issue.status", 10, "g2", who=AGENT, **{"from": "in_progress", "to": "in_review"})])
    led = SQLiteLedger()
    run(pol, led, board, 75, first=True)
    assert [p for p in board.posted if p[1].startswith("ASK")] == []               # 65 minutes: not late
    run(pol, led, board, 196)
    run(pol, led, board, 400)
    ((_, text, mention),) = [p for p in board.posted if p[1].startswith("ASK")]   # intake's notes aside; once
    assert text.startswith("ASK (decide): WX-7 has waited 6.5 hours in `built`. Its limit is 3 hours. Decide how it "
                           "goes on.\nYour rules let work wait 3 hours in `built` (lifecycle.yml: "
                           "request.states.built.timeout_h@")
    assert mention == [ANN]


def test_a_wait_starts_at_the_move_into_the_state_not_at_a_comment(pol):
    tl = filed() + [ev("issue.comment", 50, "g3", text="Looking at it now")]
    led = SQLiteLedger()
    run(pol, led, Board(tl), 60, first=True)
    (w,) = [timeouts.wait(r, pol, led) for r in led.rows(kind="request")]
    assert (w.since, w.event, w.limit) == (mins(10), "g2", 1.0)
    assert timeouts.late(pol, led, mins(70)) == [] and len(timeouts.late(pol, led, mins(71))) == 1


# --- asked again, then the role in `escalate_to` (STK-2969) --------------------------------------------------------------
REVIEW = "in_review: {owner: reviewer, category: started}"


def rules(tmp_path: Path, review: str, change: str = "open: {category: started}") -> policy.PolicySet:
    """The default pack, its review state and its change's `open` state as given, with a `lead` role."""
    d = tmp_path / ".mandately"
    shutil.copytree(PACKS / "default", d)
    (d / "people.yml").write_text(f"owner: [{ANN}]\nroles:\n  release: [{ANN}]\n  go: [{ANN}]\n  ship: [{ANN}]\n"
                                  f"  reviewer: [{REV}]\n  lead: [{LEAD}]\nagents: [agent-claude]\n")
    life = (d / "lifecycle.yml").read_text()
    life = life.replace(ASK_ISSUE, "", 1)              # its board files no ask issue
    assert REVIEW in life and "    open: {category: started}" in life
    (d / "lifecycle.yml").write_text(format_4(life.replace(REVIEW, review).replace("    open: {category: started}", f"    {change}")))
    return policy.load(d)


@pytest.fixture
def chased(tmp_path: Path) -> policy.PolicySet:
    return rules(tmp_path, "in_review: {owner: reviewer, timeout_h: 1, repeat_h: 2, escalate_to: lead}")


def lead_board(events: list[Event], **kw) -> Board:
    return Board(events, members=(ANN, REV, DEV, LEAD), **kw)


def test_a_late_wait_is_asked_again_then_its_escalate_to_role_is_asked(chased):
    board = lead_board(filed())
    led = SQLiteLedger()
    run(chased, led, board, 80, first=True)              # 70 minutes in review: the first ask
    ((_, first, mention),) = board.posted
    assert mention == [ANN] and first.startswith("ASK (reviewer): WX-7 has waited 1.2 hours in `in_review`. "
                                                      "Its limit is 1 hour.\n")
    assert "If no answer: it stays in `in_review`. You are asked again in 2 hours." in first

    run(chased, led, board, 199)                         # 119 minutes since the first ask: not yet
    assert len(board.posted) == 1
    r = run(chased, led, board, 201)                     # 121 minutes: the second ask, to the same people
    assert r.posted == 1 and len(board.posted) == 2
    (_, second, mention) = board.posted[1]
    assert mention == [ANN]
    assert second.startswith("ASK (reviewer): WX-7 has waited 3.2 hours in `in_review`. Its limit is 1 hour. This is "
                             "the second ask.\nYour rules let work wait 1 hour in `in_review`, then ask again after 2 "
                             "hours (lifecycle.yml: request.states.in_review.repeat_h@")
    assert "If no answer: it stays in `in_review`. In 2 hours, the people who hold `lead` are asked." in second
    one, two = led.get("board:WX-7/asks/g2#timeout"), led.get("board:WX-7/asks/g2#timeout.2")
    assert (one.state, one.outcome, one.closed) == ("repeated", "repeated", mins(201))
    assert (two.state, two.data["needs"], two.data["timeout"]["wait"]) == ("open", "reviewer", "g2#timeout.2")
    last = list(led.transitions(one.id))[-1]
    assert (last.rule, last.from_state, last.to_state, last.event) == ("ask.repeated", "open", "repeated",
                                                                       "g2#timeout.2#ask")

    run(chased, led, board, 320)                         # 119 minutes since the second: not yet
    assert len(board.posted) == 2
    run(chased, led, board, 322)                         # the third ask goes to `lead`
    (_, third, mention) = board.posted[2]
    assert mention == [ANN]                              # one who holds `lead`: the owner, without an `ask_to` row
    assert third.startswith("ASK (lead): WX-7 has waited 5.2 hours in `in_review`. Its limit is 1 hour. Nobody moved "
                            "it after 2 asks.\nYour rules ask `lead` when work still waits after 2 asks (lifecycle.yml: "
                            "request.states.in_review.escalate_to@")
    assert "If no answer: it stays in `in_review`. Nobody is asked again while it waits there." in third
    three = led.get("board:WX-7/asks/g2#timeout.3")
    assert (three.state, three.data["needs"], three.data["who"]) == ("open", "lead", [ANN, LEAD])
    assert led.get(two.id).state == "repeated"
    assert [r.id for r in timeouts.pending(led)] == [three.id]          # one open ask per wait

    marks = [t for t in led.transitions("board:WX-7") if t.rule.startswith("timeout.")]
    assert [(t.event, t.at) for t in marks] == [("g2#timeout", mins(80)), ("g2#timeout.2", mins(201)),
                                                ("g2#timeout.3", mins(322))]
    assert marks[1].reason.endswith(f"Asked again. It is on {ANN}, {REV} (`reviewer`).")
    assert marks[2].reason.endswith(f"Asked `lead` after 2 asks. It is on {ANN}, {LEAD} (`lead`).")

    # later passes and a re-read of the whole history into the same ledger: nothing more
    run(chased, led, board, 500)
    run(chased, led, board, 2000)
    watch.run_once(chased, led, board, now=mins(2001))
    assert len(board.posted) == 3 and len(timeout_asks(led)) == 3
    assert chain.verify(led.chain()) == []


def test_stk_3335_a_rounds_ask_names_its_wait_by_its_event_and_an_old_ask_row_gets_it_from_its_key(chased):
    """Each round's ask keeps the wait's event beside its key (`timeout.entered`): the next round closes the one before
    it, the people asked in any round and the wait's end are read from it, and `mand health` counts the rounds once,
    with the key changed. An ask row from before schema 4 gets it from its key (core.migrations `_acts_row`)."""
    board, led = lead_board(filed()), SQLiteLedger()
    run(chased, led, board, 80, first=True)
    run(chased, led, board, 201)
    one, two = timeout_asks(led)
    assert (one.data["timeout"]["entered"], two.data["timeout"]["entered"], one.state) == ("g2", "g2", "repeated")
    for a in (one, two):
        before = {**a.data, "timeout": {k: v for k, v in a.data["timeout"].items() if k != "entered"}}
        assert migrations._acts_row(before) == a.data and migrations._acts_row(a.data) == a.data
    w = timeouts.wait(led.get("board:WX-7"), chased, led)
    want = (timeouts.asked(w, chased, led), timeouts.ended(two, chased, led), health._one_ask(two))
    assert want == ([ANN, REV], None, ("timeout", "board:WX-7", "g2")) and health._one_ask(one) == want[2]
    for a in (one, two):
        a.data["timeout"]["wait"] = "x"
        led.put(a)
    two = led.get(two.id)
    assert (timeouts.asked(w, chased, led), timeouts.ended(two, chased, led), health._one_ask(two)) == want


def test_the_rounds_hold_across_a_restart(chased, tmp_path):
    board = lead_board(filed())
    path = tmp_path / "ledger.db"
    for n in (80, 90, 201, 210, 322, 330, 1000):         # a new process for each pass
        run(chased, SQLiteLedger(path), board, n, first=n == 80)
    assert [p[1].split(":", 1)[0] for p in board.posted] == ["ASK (reviewer)", "ASK (reviewer)", "ASK (lead)"]


def test_each_round_counts_from_the_one_before_it(chased):
    board = lead_board(filed())
    led = SQLiteLedger()
    run(chased, led, board, 80, first=True)
    run(chased, led, board, 600)                         # the watch was down: one round, not two
    assert len(board.posted) == 2 and "This is the second ask." in board.posted[1][1]
    run(chased, led, board, 601)
    run(chased, led, board, 719)
    assert len(board.posted) == 2
    run(chased, led, board, 721)
    assert board.posted[2][1].startswith("ASK (lead): ")


def test_without_escalate_to_the_wait_is_asked_twice(tmp_path):
    pol = rules(tmp_path, "in_review: {owner: reviewer, timeout_h: 1, repeat_h: 2}")
    board = lead_board(filed())
    led = SQLiteLedger()
    for n in (80, 201, 322, 1000):
        run(pol, led, board, n, first=n == 80)
    assert [p[1].split(":", 1)[0] for p in board.posted] == ["ASK (reviewer)", "ASK (reviewer)"]
    assert "If no answer: it stays in `in_review`. Nobody is asked again while it waits there." in board.posted[1][1]


@pytest.mark.parametrize("said", [90, 210])
def test_a_hold_from_someone_asked_ends_the_rounds(chased, said):
    tl = filed()
    board = lead_board(tl)
    led = SQLiteLedger()
    run(chased, led, board, 80, first=True)
    if said > 201:
        run(chased, led, board, 201)                     # the second ask, then the hold
    tl.append(ev("issue.comment", said, "g9", who=Actor(REV, "Rev"), text="hold"))
    for n in (215, 400, 1000):
        run(chased, led, board, n)
    held = [r for r in timeout_asks(led) if r.state == "held"]
    assert len(board.posted) == (1 if said < 201 else 2) and len(held) == 1 and timeouts.pending(led) == []


def test_a_hold_from_the_first_round_closes_the_escalate_to_ask(chased):
    tl = filed()
    board = lead_board(tl)
    led = SQLiteLedger()
    for n in (80, 201, 322):
        run(chased, led, board, n, first=n == 80)
    tl.append(ev("issue.comment", 330, "g9", who=Actor(REV, "Rev"), text="hold"))   # a reviewer, not `lead`
    r = run(chased, led, board, 340)
    ask = led.get("board:WX-7/asks/g2#timeout.3")
    assert r.answered == 1 and (ask.state, ask.data["by"]) == ("held", REV)


def test_leaving_the_state_closes_the_round_and_coming_back_starts_again(chased):
    tl = filed()
    board = lead_board(tl)
    led = SQLiteLedger()
    run(chased, led, board, 80, first=True)
    run(chased, led, board, 201)
    tl.append(ev("issue.status", 210, "g3", who=AGENT, **{"from": "in_review", "to": "in_progress"}))
    run(chased, led, board, 220)
    assert led.get("board:WX-7/asks/g2#timeout.2").state == "moved" and timeouts.pending(led) == []
    tl.append(ev("issue.status", 230, "g4", who=AGENT, **{"from": "in_progress", "to": "in_review"}))
    run(chased, led, board, 1000)                        # long past every round: the new wait's first ask only
    assert len(board.posted) == 3 and led.get("board:WX-7/asks/g4#timeout").state == "open"
    assert "You are asked again in 2 hours." in board.posted[2][1]


def test_an_unposted_second_ask_is_posted_later_as_the_second(chased):
    board = lead_board(filed(), refuse=[False, True])
    led = SQLiteLedger()
    run(chased, led, board, 80, first=True)
    r = run(chased, led, board, 201)
    assert r.unposted and led.get("board:WX-7/asks/g2#timeout.2").state == "unposted"
    assert led.get("board:WX-7/asks/g2#timeout").state == "repeated"
    run(chased, led, board, 210)
    assert led.get("board:WX-7/asks/g2#timeout.2").state == "open"
    assert board.posted[1][1].startswith("ASK (reviewer): WX-7 has waited 3.3 hours in `in_review`. Its limit is 1 "
                                         "hour. This is the second ask.")
    run(chased, led, board, 322)                         # counted from when the second round was recorded
    assert board.posted[2][1].startswith("ASK (lead): ")


# A late change with no issue to ask on is only ever recorded on the ledger: nobody to ask means no comment and no
# ask row, whether the wait runs once or `repeat_h`/`escalate_to` keep recording further rounds the same way a
# request's does. Each row: the change's `open` state, the hours checked (the first pass starts the ledger), the
# marks' events wanted, the last mark's rule prefix (checked only where the single-round test checked it), and what
# its reason ends with.
NO_ISSUE_CHANGE = (
    ("a single wait: recorded once, nobody asked", "open: {timeout_h: 24}", (25, 26), ["gh:41:opened#timeout"],
     "timeout.change.open@", f"Waited 24.8 hours in `open`, past its limit of 24 hours. It is on {ANN} (`owner`)."),
    ("repeat_h and escalate_to still record each round, asking nobody",
     "open: {timeout_h: 24, repeat_h: 4, escalate_to: owner}", (25, 29.5, 34, 40),
     ["gh:41:opened#timeout", "gh:41:opened#timeout.2", "gh:41:opened#timeout.3"], None,
     f"Asked `owner` after 2 asks. It is on {ANN} (`owner`)."),
)


@pytest.mark.parametrize("name, open_state, hours, want_events, want_rule, want_reason",
                         NO_ISSUE_CHANGE, ids=[row[0] for row in NO_ISSUE_CHANGE])
def test_a_late_change_without_an_issue_is_recorded_and_nobody_is_asked(tmp_path, name, open_state, hours, want_events,
                                                                        want_rule, want_reason):
    pol = rules(tmp_path, REVIEW, open_state)
    board, led = Board([]), SQLiteLedger()
    for j, h in enumerate(hours):
        watch.run_once(pol, led, board, Forge(change(None)), start=T0 - timedelta(minutes=5) if j == 0 else None,
                       now=mins(h * 60))
    assert board.posted == [] and list(led.rows(kind="ask")) == []
    marks = [t for t in led.transitions("git:wexby/api#41") if t.rule.startswith("timeout.")]
    assert [t.event for t in marks] == want_events
    if want_rule:
        assert marks[-1].rule.startswith(want_rule)
    assert marks[-1].reason.endswith(want_reason)


# Mistakes in a request or change state's `repeat_h`/`escalate_to` (STK-2969) and `close_after_h`/`close_to`
# (STK-3005) that policy.load catches, each with the row and message it names. Each row: the review state's text
# (REVIEW when the mistake is in a request state), the change's `open` state's text (the default when the mistake is
# there instead), and the error.
BAD_LIFECYCLE = (
    ("repeat_h needs a timeout_h", "in_review: {repeat_h: 2}", "open: {category: started}",
     "request.states.in_review.repeat_h needs a `timeout_h`"),
    ("repeat_h is a number of hours above 0, not 0", "in_review: {timeout_h: 1, repeat_h: 0}",
     "open: {category: started}", "request.states.in_review.repeat_h is a number of hours above 0"),
    ("repeat_h is a number of hours above 0, not a bool", "in_review: {timeout_h: 1, repeat_h: true}",
     "open: {category: started}", "request.states.in_review.repeat_h is a number of hours above 0"),
    ("escalate_to needs a repeat_h", "in_review: {timeout_h: 1, escalate_to: lead}", "open: {category: started}",
     "request.states.in_review.escalate_to needs a `repeat_h`"),
    ("escalate_to is owner or a known role", "in_review: {timeout_h: 1, repeat_h: 2, escalate_to: cto}",
     "open: {category: started}",
     "request.states.in_review.escalate_to is `owner` or a role in people.yml (go, lead, release, reviewer, ship)"),
    ("a change state takes repeat_h/escalate_to too", REVIEW, "open: {timeout_h: 24, escalate_to: owner}",
     "change.states.open.escalate_to needs a `repeat_h`"),
    ("close_after_h and close_to go together, close_after_h alone", "in_review: {timeout_h: 1, close_after_h: 3}",
     "open: {category: started}", "request.states.in_review: `close_after_h` and `close_to` go together"),
    ("close_after_h and close_to go together, close_to alone", "in_review: {timeout_h: 1, close_to: cancelled}",
     "open: {category: started}", "request.states.in_review: `close_after_h` and `close_to` go together"),
    ("close_after_h needs a timeout_h", "in_review: {close_after_h: 3, close_to: cancelled}",
     "open: {category: started}", "request.states.in_review.close_after_h needs a `timeout_h`"),
    ("close_after_h is a number of hours above 0", "in_review: {timeout_h: 1, close_after_h: 0, close_to: cancelled}",
     "open: {category: started}", "request.states.in_review.close_after_h is a number of hours above 0"),
    ("close_to is a terminal state of the same block",
     "in_review: {timeout_h: 1, close_after_h: 3, close_to: blocked}", "open: {category: started}",
     "request.states.in_review.close_to is a terminal state of the same block (done, cancelled)"),
    ("a change state takes close_after_h/close_to too, but only a request or a build closes", REVIEW,
     "open: {timeout_h: 24, close_after_h: 4, close_to: merged}",
     "change.states.open: `close_after_h` and `close_to` close a request"),
)


@pytest.mark.parametrize("name, review, change, error", BAD_LIFECYCLE, ids=[row[0] for row in BAD_LIFECYCLE])
def test_bad_lifecycle_rows_name_their_key(tmp_path, name, review, change, error):
    pattern = error.replace("(", r"\(").replace(")", r"\)")
    with pytest.raises(policy.PolicyError) as e:
        rules(tmp_path, review, change)
    assert re.search(pattern, str(e.value))


# --- closing the work the last ask left waiting (STK-3005) ---------------------------------------------------------------
CLOSING = "in_review: {owner: reviewer, timeout_h: 1, repeat_h: 2, close_after_h: 3, close_to: cancelled}"


@pytest.fixture
def closing(tmp_path: Path) -> policy.PolicySet:
    return rules(tmp_path, CLOSING)


def closes(led, row: str = "board:WX-7") -> list:
    return [t for t in led.transitions(row) if t.event and t.event.endswith("#timeout.close")]


def test_a_wait_past_close_after_h_moves_to_close_to_once_with_a_note(closing):
    board = lead_board(filed())
    led = SQLiteLedger()
    run(closing, led, board, 80, first=True)             # the first ask
    run(closing, led, board, 201)                        # the second, which says when the work closes
    assert "If no answer: it stays in `in_review`. In 3 hours, it moves to `cancelled`." in board.posted[1][1]
    run(closing, led, board, 380)                        # 179 minutes since the last ask: not yet
    assert len(board.posted) == 2 and led.get("board:WX-7").closed is None
    r = run(closing, led, board, 382)
    assert r.closed == 1 and len(board.posted) == 3
    (ref, note, mention) = board.posted[2]
    assert ref == "WX-7" and mention == []               # the note mentions nobody
    assert note.startswith("WX-7 moved to `cancelled`. It waited 6.2 hours in `in_review`, and nobody moved it after 2 "
                           "asks.\nYour rules close work that still waits 3 hours after its last ask (lifecycle.yml: "
                           "request.states.in_review.close_after_h@")
    assert note.endswith("To bring it back, move it to an open status on the board.")
    row = led.get("board:WX-7")
    assert (row.state, row.closed, row.outcome) == ("cancelled", mins(382), "cancelled")
    assert row.data["timeout_close"] == {"wait": "g2#timeout.close", "from": "in_review", "to": "cancelled",
                                         "comment": "c3", "board": "cancelled"}
    (t,) = closes(led)
    assert (t.from_state, t.to_state, t.actor_type, t.rule.split("@")[0]) == \
        ("in_review", "cancelled", "bot", "timeout.request.in_review.close")
    assert led.get("board:WX-7/asks/g2#timeout.2").state == "moved" and timeouts.pending(led) == []

    # later passes and a re-read of the whole history into the same ledger: nothing more
    run(closing, led, board, 500)
    run(closing, led, board, 2000)
    watch.run_once(closing, led, board, now=mins(2001))
    assert len(board.posted) == 3 and len(closes(led)) == 1
    assert chain.verify(led.chain()) == []


def test_stk_3335_a_close_names_its_wait_in_its_data_and_an_old_ledger_gets_it_from_its_id(closing, tmp_path):
    """The close's record carries the wait's event (`close`), which the adoption's preview reads to count it as a close
    (core.adoption `read`): with its id changed, and as a ledger recorded before schema 4 holds it, filled from its
    id."""
    board, led = lead_board(filed()), SQLiteLedger()
    for n in (80, 201, 382):
        run(closing, led, board, n, first=n == 80)
    (t,) = closes(led)
    (filled,) = closes(aged(led, tmp_path / "old.db"))
    assert (t.data, filled.data) == ({"close": "g2"}, {"close": "g2", chain.FILLED: 4})
    for x in (dataclasses.replace(t, event="x:1"), filled):
        draft = adoption.Draft(led)
        draft.over.record(x)
        assert adoption.read(draft, []).acts == {"timeout.close": ["WX-7"]}


def test_a_restart_posts_nothing_new(closing, tmp_path):
    board = lead_board(filed())
    path = tmp_path / "ledger.db"
    for n in (80, 201, 382, 383, 1000):                  # a new process for each pass
        run(closing, SQLiteLedger(path), board, n, first=n == 80)
    assert len(board.posted) == 3 and board.posted[2][1].startswith("WX-7 moved to `cancelled`.")
    assert len(closes(SQLiteLedger(path))) == 1
    assert board.moved == [("WX-7", "cancelled")] and len(follows(SQLiteLedger(path))) == 1


def test_reopened_brings_it_back_and_its_wait_starts_again(closing):
    tl = filed()
    board = lead_board(tl)
    led = SQLiteLedger()
    for n in (80, 201, 382):
        run(closing, led, board, n, first=n == 80)
    tl.append(ev("issue.status", 400, "g5", **{"from": "in_review", "to": "in_progress"}))    # Ann's word
    run(closing, led, board, 410)
    row = led.get("board:WX-7")
    assert (row.state, row.closed, row.outcome, row.data["reopened"]) == ("in_progress", None, None, 1)
    tl.append(ev("issue.status", 420, "g6", who=AGENT, **{"from": "in_progress", "to": "in_review"}))
    run(closing, led, board, 470)
    assert len(board.posted) == 3                        # 50 minutes into the new wait: not late yet
    run(closing, led, board, 490)                        # the new wait's first ask
    assert led.get("board:WX-7/asks/g6#timeout").state == "open" and "You are asked again in 2 hours." in \
        board.posted[3][1]
    for n in (611, 792):                                 # its second ask, then its close
        run(closing, led, board, n)
    assert [t.event for t in closes(led)] == ["g2#timeout.close", "g6#timeout.close"]


# --- the board follows the close (STK-3084) -------------------------------------------------------------------------
def follows(led, row: str = "board:WX-7") -> list:
    return [t for t in led.transitions(row) if t.event and t.event.endswith("#timeout.close.board")]


def closed(pol, board, led, until: float = 382) -> None:
    """The first ask, the second, then the close at `until`."""
    for n in (80, 201, until):
        run(pol, led, board, n, first=n == 80)


def test_a_close_moves_the_issue_to_close_tos_board_status_once(closing):
    board = lead_board(filed())
    led = SQLiteLedger()
    closed(closing, board, led)
    assert board.moved == [("WX-7", "cancelled")]
    (t,) = follows(led)
    assert (t.from_state, t.to_state, t.actor_type, t.event, t.reason, t.rule.split("@")[0]) == \
        ("cancelled", "cancelled", "bot", "g2#timeout.close.board", "Moved to `cancelled` on the board.",
         "timeout.request.in_review.close.board")
    assert led.get("board:WX-7").data["timeout_close"]["board"] == "cancelled"

    # Mandately's own move, read back as the board's event by Ann's token, reopens nothing and changes no outcome
    run(closing, led, board, 383)
    assert any(t.event == "m1" for t in led.transitions("board:WX-7"))
    row = led.get("board:WX-7")
    assert (row.state, row.closed, row.outcome, row.data.get("reopened")) == ("cancelled", mins(382), "cancelled", None)

    # later passes and a re-read of the whole history into the same ledger: nothing more
    run(closing, led, board, 500)
    run(closing, led, board, 2000)
    watch.run_once(closing, led, board, now=mins(2001))
    assert board.moved == [("WX-7", "cancelled")] and len(follows(led)) == 1 and len(board.posted) == 3
    assert led.get("board:WX-7").data.get("reopened") is None
    assert chain.verify(led.chain()) == []


@pytest.mark.parametrize("to", ["in_review", "in_progress", "todo"])
def test_a_persons_move_to_any_open_status_brings_it_back(closing, to):
    tl = filed()
    board = lead_board(tl)
    led = SQLiteLedger()
    closed(closing, board, led)
    run(closing, led, board, 383)                        # the board's move to cancelled, read back
    tl.append(ev("issue.status", 400, "g5", **{"from": "cancelled", "to": to}))    # Ann's word, the old status too
    run(closing, led, board, 410)
    row = led.get("board:WX-7")
    assert (row.state, row.closed, row.outcome, row.data["reopened"]) == (to, None, None, 1)
    assert board.moved == [("WX-7", "cancelled")]        # the board keeps the status the person chose


def test_a_refused_move_keeps_the_close_and_is_tried_once_more(closing):
    board = lead_board(filed(), refuse_moves=[True])
    led = SQLiteLedger()
    r = None
    for n in (80, 201, 382):
        r = run(closing, led, board, n, first=n == 80)
    assert r.closed == 1 and r.unposted == ["WX-7: the move to `cancelled` on the board: 503 from the board"]
    assert board.moved == [] and follows(led) == [] and led.get("board:WX-7").state == "cancelled"
    r = run(closing, led, board, 390)
    assert r.unposted == [] and board.moved == [("WX-7", "cancelled")] and len(follows(led)) == 1
    run(closing, led, board, 400)
    assert board.moved == [("WX-7", "cancelled")] and len(closes(led)) == 1


def test_a_second_refusal_is_recorded_and_the_issue_keeps_its_board_status(closing):
    board = lead_board(filed(), refuse_moves=[True, True])
    led = SQLiteLedger()
    closed(closing, board, led)
    r = run(closing, led, board, 390)
    assert r.unposted == ["WX-7: the move to `cancelled` on the board: 503 from the board. It is not tried again."]
    (t,) = follows(led)
    assert t.reason == ("The board refused the move to `cancelled` 2 times, last: 503 from the board. The issue keeps "
                        "its status on the board.")
    r = run(closing, led, board, 400)
    assert r.unposted == [] and board.moved == [] and board.refuse_moves == []
    assert led.get("board:WX-7").data["timeout_close"]["board"] is None


def test_an_issue_done_or_cancelled_on_the_board_already_keeps_it(closing):
    board = lead_board(filed())
    board.close_issue = lambda ref, status=None: False
    led = SQLiteLedger()
    closed(closing, board, led)
    (t,) = follows(led)
    assert t.reason == "Done or cancelled on the board already, so the issue keeps its status there."


def test_with_no_board_status_for_close_to_nothing_is_written(closing):
    board = lead_board(filed())
    led = SQLiteLedger()
    for n in (80, 201):
        run(closing, led, board, n, first=n == 80)
    unmapped = dataclasses.replace(closing, board_status={k: v for k, v in closing.board_status.items()
                                                          if v != "cancelled"})
    run(unmapped, led, board, 382)
    assert led.get("board:WX-7").state == "cancelled" and board.moved == []
    (t,) = follows(led)
    assert t.reason == "No board status means `cancelled`, so the issue keeps its status on the board."


def test_a_build_moves_to_its_own_board_status(closing):
    row = Row("board:WX-8", "build", "cancelled", T0, T0,
              data={"timeout_close": {"wait": "x#timeout.close", "from": "in_review", "to": "cancelled"}})
    own = dataclasses.replace(closing, build_status={"dropped": "cancelled", "cancelled": "cancelled"})
    assert timeouts.board_status(row, own) == "dropped"
    assert timeouts.board_status(row, closing) == "cancelled"     # without its own, a request's


def test_a_state_without_the_key_never_closes(chased):
    board = lead_board(filed())
    led = SQLiteLedger()
    for n in (80, 201, 322, 1000, 10_000):
        run(chased, led, board, n, first=n == 80)
    assert led.get("board:WX-7").closed is None and closes(led) == [] and timeouts.due(chased, led, mins(10_000)) == []


def test_a_single_ask_says_when_the_work_closes(tmp_path):
    pol = rules(tmp_path, "in_review: {owner: reviewer, timeout_h: 1, close_after_h: 24, close_to: done}")
    board = lead_board(filed())
    led = SQLiteLedger()
    run(pol, led, board, 80, first=True)
    assert "If no answer: it stays in `in_review`. In 24 hours, it moves to `done`." in board.posted[0][1]
    run(pol, led, board, 80 + 24 * 60 - 1)
    assert led.get("board:WX-7").closed is None
    run(pol, led, board, 80 + 24 * 60 + 1)
    assert led.get("board:WX-7").state == "done" and "nobody moved it after 1 ask." in board.posted[1][1]


@pytest.mark.parametrize("said", [90, 250])
def test_a_hold_from_someone_asked_stops_the_close(closing, said):
    tl = filed()
    board = lead_board(tl)
    led = SQLiteLedger()
    run(closing, led, board, 80, first=True)
    tl.append(ev("issue.comment", said, "g9", who=Actor(REV, "Rev"), text="hold"))
    for n in (201, 382, 2000):
        run(closing, led, board, n)
    assert led.get("board:WX-7").closed is None and closes(led) == []


def test_an_open_sub_issue_holds_it_and_its_close_starts_the_clock_again(closing):
    tl = filed() + [ev("issue.created", 5, "s1", ref="WX-8", status="todo", impact="D", parent="WX-7",
                       title="Export the CSV")]
    board = lead_board(tl)
    led = SQLiteLedger()
    for n in (80, 201, 382, 500):
        run(closing, led, board, n, first=n == 80)
    assert led.get("board:WX-7").closed is None
    late = timeouts.wait(led.get("board:WX-7"), closing, led)
    assert timeouts.holding(late, closing, led) == ["WX-8 is open"]
    tl.append(ev("issue.status", 510, "s2", ref="WX-8", who=AGENT, **{"from": "todo", "to": "done"}))
    run(closing, led, board, 520)
    run(closing, led, board, 689)                        # 179 minutes since WX-8 closed: not yet
    assert led.get("board:WX-7").closed is None
    r = run(closing, led, board, 691)
    assert r.closed == 1 and led.get("board:WX-7").state == "cancelled"


def test_an_open_ask_on_the_issue_holds_it(closing):
    board = lead_board(filed())
    led = SQLiteLedger()
    for n in (80, 201):
        run(closing, led, board, n, first=n == 80)
    led.put(Row("board:WX-7/asks/q1", "ask", "open", mins(300), mins(300), refs=["board:WX-7"],
                data={"asked_by": "agent-claude", "needs": "decide"}))     # an agent's question, unanswered
    run(closing, led, board, 1000)
    assert led.get("board:WX-7").closed is None
    assert timeouts.holding(timeouts.wait(led.get("board:WX-7"), closing, led), closing, led) == \
        ["an ask on it is open"]


def test_a_refused_note_leaves_the_work_open_until_a_later_pass(closing):
    board = lead_board(filed(), refuse=[False, False, True])
    led = SQLiteLedger()
    for n in (80, 201):
        run(closing, led, board, n, first=n == 80)
    r = run(closing, led, board, 382)
    assert r.closed == 0 and r.unposted == ["WX-7: the note that closes it: 503 from the board"]
    assert led.get("board:WX-7").closed is None and closes(led) == []
    r = run(closing, led, board, 390)
    assert r.closed == 1 and len(board.posted) == 3 and led.get("board:WX-7").state == "cancelled"


def test_with_writes_off_nothing_closes(closing):
    led = SQLiteLedger()
    run(closing, led, lead_board(filed()), 80, first=True)
    run(closing, led, lead_board(filed()), 201)
    off = lead_board(filed(), writes=False)
    run(closing, led, off, 1000)
    assert led.get("board:WX-7").closed is None and closes(led) == [] and off.moved == []


def test_a_build_state_takes_them(tmp_path):
    d = tmp_path / ".mandately"
    shutil.copytree(PACKS / "default", d)
    life = (d / "lifecycle.yml").read_text()
    life = life.replace(ASK_ISSUE, "", 1)              # its board files no ask issue
    head, sep, tail = life.partition("build:")
    tail = tail.replace("in_review: {owner: reviewer, category: started}", "in_review: {owner: reviewer, timeout_h: 4, close_after_h: 8, "
                                                        "close_to: cancelled}", 1)
    (d / "lifecycle.yml").write_text(format_4(head + sep + tail))
    assert policy.load(d).build_states["in_review"]["close_to"] == "cancelled"
    (d / "lifecycle.yml").write_text(format_4(head + sep + tail.replace("close_to: cancelled", "close_to: todo", 1)))
    with pytest.raises(policy.PolicyError, match="build.states.in_review.close_to is a terminal state"):
        policy.load(d)


# --- a run no end was seen for ends by the clock (STK-3284) ----------------------------------------------------------
def run_limit(tmp_path: Path, started: str = "started: {timeout_h: 4, close_to: lost}",
              lost: bool = True) -> policy.PolicySet:
    """The default pack, with a limit on a run's `started` state and the terminal state `lost` it ends to (`lost`)."""
    d = tmp_path / ".mandately"
    shutil.copytree(PACKS / "default", d)
    (d / "people.yml").write_text(f"owner: [{ANN}]\nroles:\n  release: [{ANN}]\n  go: [{ANN}]\n  ship: [{ANN}]\n"
                                  f"agents: [agent-claude]\n")
    life = (d / "lifecycle.yml").read_text()
    life = life.replace(ASK_ISSUE, "", 1)              # its board files no ask issue
    for a, b in (("    started: {category: started}", f"    {started}"),
                 ("    cancelled: {terminal: true, category: cancelled}\n  events:\n    run.started",
                  "    cancelled: {terminal: true, category: cancelled}\n" + ("    lost: {terminal: true}\n" if lost else "") +
                  "  events:\n    run.started")):
        assert life.count(a) == 1
        life = life.replace(a, b)
    (d / "lifecycle.yml").write_text(format_4(life))
    return policy.load(d)


def started_run(n: float = 10, task: str = "t1") -> list[Event]:
    """WX-7 filed, and an agent's run on it that starts at minute `n`."""
    return filed()[:1] + [ev("run.started", n, f"run:{task}:started", ref=f"WX-7/runs/{task}", who=AGENT, job_id=task,
                             request="WX-7", agent=AGENT.id)]


def run_ends(led, row: str = "board:WX-7/runs/t1") -> list:
    return [t for t in led.transitions(row) if t.event.endswith("#timeout.close")]


def test_a_run_past_its_limit_with_no_end_ends_once_on_the_ledger_and_nobody_is_asked(tmp_path):
    pol = run_limit(tmp_path)
    board, path = Board(started_run()), tmp_path / "ledger.db"
    run(pol, SQLiteLedger(path), board, 200, first=True)            # 3.2 hours: within its limit, it stays open
    led = SQLiteLedger(path)
    (row,) = led.rows(kind="run")
    assert (row.state, row.closed, run_ends(led)) == ("started", None, [])
    run(pol, SQLiteLedger(path), board, 260)                       # 4.2 hours: past it
    led = SQLiteLedger(path)
    row = led.get(row.id)
    assert (row.state, row.closed, row.outcome) == ("lost", mins(260), "lost")
    (t,) = run_ends(led, row.id)
    assert (t.from_state, t.to_state, t.event) == ("started", "lost", "run:t1:started#timeout.close")
    assert t.rule.startswith("timeout.run.started.close@")
    assert t.reason == "No end was seen in 4.2 hours in `started`, past its limit of 4 hours. Ended as `lost`."
    assert board.posted == [] and timeout_asks(led) == [] and board.moved == []   # no ask, nothing on the board
    run(pol, SQLiteLedger(path), board, 300)                       # a second pass, in a new process: nothing twice
    run(pol, SQLiteLedger(path), board, 900)
    led = SQLiteLedger(path)
    assert len(run_ends(led, row.id)) == 1 and led.get(row.id).closed == mins(260) and board.posted == []


def test_a_run_ends_with_the_boards_writes_off_and_in_late_work_never(tmp_path):
    pol = run_limit(tmp_path)
    led = SQLiteLedger()
    run(pol, led, Board(started_run(), writes=False), 300, first=True)
    (row,) = led.rows(kind="run")
    assert row.state == "lost" and len(run_ends(led)) == 1          # the ledger only: no write switch gates it
    assert timeouts.late(pol, led, mins(300)) == []


def test_a_later_end_keeps_the_first_close_and_a_later_start_brings_it_back(tmp_path):
    pol = run_limit(tmp_path)
    board, led = Board(started_run()), SQLiteLedger()
    run(pol, led, board, 260, first=True)
    board.held.append(ev("run.finished", 270, "run:t1:finished", ref="WX-7/runs/t1", who=AGENT, job_id="t1",
                         outcome="ok", usage=[]))
    run(pol, led, board, 280)
    row = led.get("board:WX-7/runs/t1")
    assert (row.state, row.closed, row.outcome) == ("done", mins(260), "lost")    # its end is kept, its close too
    assert len(run_ends(led)) == 1
    board.held.append(ev("run.started", 290, "run:t1:again", ref="WX-7/runs/t1", who=AGENT, job_id="t1"))
    run(pol, led, board, 300)
    row = led.get("board:WX-7/runs/t1")
    assert (row.state, row.closed) == ("started", None)             # going again: a new wait, from minute 290
    run(pol, led, board, 520)
    assert len(run_ends(led)) == 1
    run(pol, led, board, 540)
    assert [t.event for t in run_ends(led)] == ["run:t1:started#timeout.close", "run:t1:again#timeout.close"]


def test_a_pack_with_no_run_limit_changes_nothing(tmp_path):
    pol = run_limit(tmp_path, "started: {}", lost=False)
    led = SQLiteLedger()
    board = Board(started_run())
    run(pol, led, board, 3000, first=True)
    (row,) = led.rows(kind="run")
    assert (row.state, row.closed, run_ends(led), board.posted) == ("started", None, [], [])


@pytest.mark.parametrize("started, error", [
    ("started: {timeout_h: 4, close_after_h: 2, close_to: lost}",
     "run.states.started.close_after_h: a run ends at its `timeout_h`, with nobody asked first"),
    ("started: {close_to: lost}", "run.states.started.close_to needs a `timeout_h`"),
    ("started: {timeout_h: 4, close_to: started}",
     "run.states.started.close_to is a terminal state of the same block (done, failed, cancelled)"),
    ("started: {timeout_h: 4}", "run.states.lost: no event moves work into it"),
])
def test_a_runs_close_to_is_checked(tmp_path, started, error):
    with pytest.raises(policy.PolicyError, match=error.replace("(", r"\(").replace(")", r"\)")):
        run_limit(tmp_path, started, lost="lost" in error or "lost" in started)


def test_a_state_only_close_to_reaches_is_no_mistake_and_the_private_pack_ends_a_run_at_4_hours(tmp_path):
    pol = run_limit(tmp_path)
    assert pol.run_states["lost"] == {"terminal": True, "category": "cancelled"}   # where a run closes to
    d = tmp_path / "own"
    shutil.copytree(private_pack(), d)
    shutil.copy(PACKS / "default" / "prices.yml", d)
    (d / "people.yml").write_text(f"owner: [{ANN}]\nroles:\n  release: [{ANN}]\n  go: [{ANN}]\n  ship: [{ANN}]\n")
    own = policy.load(d)                    # the control plane's `running` after 240 min, fire `dead`
    assert own.run_states["started"] == {"timeout_h": 4, "close_to": "dead", "category": "started"}
    assert own.run_terminal("dead")

