"""Each person's board Inbox kept in step with the ledger (STK-3042 B35): an ask that closed unassigns the people it asked
who still hold its issue and unsubscribes those it no longer waits on, once, and a person's own token archives their
Inbox rows on issues that no longer wait on them. The keeper against a board in memory, Multica's writes against
recorded responses, and the watch's token files: no test touches the network."""
from __future__ import annotations

import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from mandately.adapters.base import WritesOff
from mandately.adapters.http import HttpError
from mandately.cli import watch as watch_cli
from mandately.cli import watch_lines
from mandately.cli.local import CliError
from mandately.core import inboxes, watch
from mandately.core.events import Actor
from mandately.core.ledger import Row, SQLiteLedger
from mandately.core.policy import load
from fake_http import WS, board as multica_board, issue, multica_routes
from conftest import FakeBoard

PACKS = Path(__file__).resolve().parents[1] / "src" / "mandately" / "packs"
NOW = datetime(2026, 11, 16, 12, 0, tzinfo=timezone.utc)
ANN, BOB = "ann@wexby.example", "bob@wexby.example"      # the owner, and a releaser
AGENT = "multica-agent:a-claude"


def mins(n: float) -> datetime:
    return NOW + timedelta(minutes=n)


@pytest.fixture
def pol(tmp_path: Path):
    d = tmp_path / ".mandately"
    shutil.copytree(PACKS / "default", d)
    (d / "people.yml").write_text(f"owner: [ann]\nroles:\n  release: [bob]\n  go: [bob]\n  ship: [bob]\n"
                                  f"agents: ['{AGENT}', mand@wexby.example]\naliases:\n  {ANN}: ann\n  {BOB}: bob\n")
    return load(d)


# --- a board in memory ------------------------------------------------------------------------------------------------
class Board(FakeBoard):
    """The watch's board: who holds each issue and who follows it, by the board's own actor ids."""
    capabilities = frozenset({"inbox"})
    name = "memory"

    def __init__(self, held: dict[str, str] | None = None, following: dict[str, set[str]] | None = None,
                 refuse: tuple[str, ...] = (), by: dict[str, str] | None = None) -> None:
        self.held, self.following = dict(held or {}), {k: set(v) for k, v in (following or {}).items()}
        self.by = dict(by or {})                    # who made each assignment: an agent, unless named here
        self.refuse, self.writes, self.done = set(refuse), True, []

    def people(self):
        return [Actor(ANN, "Ann", "person"), Actor(BOB, "Bob", "person"), Actor(AGENT, "Claude", "agent")]

    def unassign(self, ref, person, own=True):
        if not self.writes:
            raise WritesOff("memory", "board")
        if ("unassign", ref) in self.refuse:
            raise RuntimeError("503 from the board")
        if self.held.get(ref) != person or (not own and self.by.get(ref, AGENT) == person):
            return False
        del self.held[ref]
        self.done.append(("unassign", ref, person))
        return True

    def unsubscribe(self, ref, person):
        if ("unsubscribe", ref) in self.refuse:
            raise RuntimeError("503 from the board")
        if person not in self.following.get(ref, set()):
            return False
        self.following[ref].discard(person)
        self.done.append(("unsubscribe", ref, person))
        return True


class Own:
    """A person's own board, as their token reads it: the rows of their Inbox not archived yet."""

    def __init__(self, rows: list[tuple[str, str, float]], refuse: tuple[str, ...] = (), group: bool = False) -> None:
        self.rows = [{"id": rid, "ref": ref, "type": "new_comment", "at": mins(n)} for rid, ref, n in rows]
        self.refuse, self.group, self.archived = set(refuse), group, []

    def inbox(self):
        return [r for r in self.rows if r["id"] not in self.archived]

    def archive(self, row):
        if row in self.refuse:
            raise RuntimeError("409 from the board")
        ref = next(r["ref"] for r in self.rows if r["id"] == row)
        self.archived += [r["id"] for r in self.rows if r["ref"] == ref] if self.group else [row]


def ask(led, ref: str, n: str, who: list[str], state: str = "answered", closed: float | None = -10,
        opened: float = -60) -> Row:
    """An ask on issue `ref` to the people `who`, posted at `opened` and closed at `closed` (None: still open)."""
    row = Row(id=f"board:{ref}/asks/{n}", kind="ask", state=state if closed is not None else "open", opened=mins(opened),
              updated=mins(closed if closed is not None else opened), closed=mins(closed) if closed is not None else None,
              outcome=state if closed is not None else None, refs=[f"board:{ref}"],
              data={"comment": f"c-{n}", "needs": "release", "who": who, "event": n})
    led.put(row)
    return row


def request(led, ref: str, assignee: str | None = None, kind: str = "request") -> None:
    led.put(Row(id=f"board:{ref}", kind=kind, state="filed", opened=mins(-600), updated=mins(-600),
                data={"assignee": assignee, "assignee_type": "person" if assignee else None}))


def keep(people=None, shown=None) -> inboxes.Keep:
    shown = shown or {}
    return inboxes.Keep(people or {}, lambda p: shown.get(p, {}))


# --- 1. the asks that closed --------------------------------------------------------------------------------------------
def test_an_answered_ask_unassigns_and_unsubscribes_the_person_it_asked_once(pol):
    led = SQLiteLedger()
    request(led, "WX-1", ANN)
    row = ask(led, "WX-1", "e1", ["ann", "bob"])
    b = Board(held={"WX-1": ANN}, following={"WX-1": {ANN, BOB}})
    res = inboxes.run(b, keep(), pol, led, NOW)
    assert res.unassigned == ["WX-1: ann"] and sorted(res.unsubscribed) == ["WX-1: ann", "WX-1: bob"]
    assert b.held == {} and b.following["WX-1"] == set() and not res.failed
    kept = led.get(row.id)
    assert kept.data["inbox"] == {"at": NOW.isoformat(), "unassigned": ["ann"], "unsubscribed": ["ann", "bob"]}
    said = [t for t in led.transitions(row.id) if t.rule == inboxes.RULE]
    assert [t.reason for t in said] == ["Unassigned ann from WX-1 and unsubscribed ann and bob, now that the ask is "
                                        "over."]
    assert said[0].verdict == "record" and said[0].actor == "mandately"
    b.held["WX-1"] = ANN                                    # a person takes it back after: theirs to keep
    again = inboxes.run(b, keep(), pol, led, mins(5))
    assert again.unassigned == [] and b.held == {"WX-1": ANN}


class Closing(Board):
    """The watch's board that also closes an issue (the ask's own issue closes with it, core.asks `on_child`)."""
    capabilities = Board.capabilities | frozenset({"issues"})

    def close_issue(self, ref, status=None):
        self.done.append(("close", ref))
        return True


def with_child(led, ref: str, n: str, who: list[str], child: str, **kw) -> Row:
    row = ask(led, ref, n, who, **kw)
    row.data["child"], row.data["to"] = child, who[0]
    row.refs = [*row.refs, f"board:{child}"]
    led.put(row)
    return row


def test_an_answered_ask_closes_its_own_issue_and_the_person_leaves_it_as_it_closes(pol):
    """STK-3468, STK-3469 and STK-3470 (answered `go` 2026-11-13 16:22Z, closed 16:23:51Z) stayed assigned to the owner
    after they closed, until a session unassigned them by hand: the keeper took the person from the work issue only.
    The control plane closed the ask's issue and unassigned the person in one step (cp/asks.py close_child)."""
    led = SQLiteLedger()
    request(led, "WX-1", ANN)
    row = with_child(led, "WX-1", "e1", ["ann", "bob"], "WX-30")
    b = Closing(held={"WX-1": ANN, "WX-30": ANN}, following={"WX-1": {ANN}})
    res = inboxes.run(b, keep(), pol, led, NOW)
    assert b.held == {} and ("close", "WX-30") in b.done and not res.failed
    assert sorted(res.unassigned) == ["WX-1: ann", "WX-30: ann"]
    kept = led.get(row.id).data["inbox"]
    assert kept["closed"] == "WX-30" and kept["unassigned"] == ["ann"] and kept["child_unassigned"] == ["ann"]
    said = [t.reason for t in led.transitions(row.id) if t.rule == inboxes.RULE]
    assert said == ["Closed WX-30, unassigned ann from WX-30 and WX-1 and unsubscribed ann, now that the ask is over."]
    b.held["WX-30"] = ANN                                   # taken back after: theirs to keep, settled once
    assert inboxes.run(b, keep(), pol, led, mins(5)).unassigned == []


def test_a_person_who_assigned_the_ask_issue_to_themselves_keeps_it(pol):
    led = SQLiteLedger()
    with_child(led, "WX-1", "e1", ["ann"], "WX-30")
    b = Closing(held={"WX-30": ANN}, by={"WX-30": ANN})
    res = inboxes.run(b, keep(), pol, led, NOW)
    assert b.held == {"WX-30": ANN} and res.unassigned == []
    assert led.get("board:WX-1/asks/e1").data["inbox"]["child_unassigned"] == []      # tried, and nobody left


def test_a_refused_unassignment_from_the_ask_issue_leaves_the_ask_unsettled(pol):
    led = SQLiteLedger()
    with_child(led, "WX-1", "e1", ["ann"], "WX-30")
    b = Closing(held={"WX-30": ANN}, refuse=(("unassign", "WX-30"),))
    res = inboxes.run(b, keep(), pol, led, NOW)
    assert res.failed == ["WX-30: unassigning ann: 503 from the board"]
    assert "inbox" not in led.get("board:WX-1/asks/e1").data
    b.refuse = set()
    assert inboxes.run(b, keep(), pol, led, mins(5)).unassigned == ["WX-30: ann"]


def closed_ask_issue(led, ref: str, assignee: str | None, event: str = "t1", n: float = -30, **data) -> Row:
    """An ask issue as the ledger holds it after the board closed it: still assigned, as 22 answered asks were."""
    row = Row(id=f"board:{ref}", kind="request", state="done", opened=mins(-600), updated=mins(n), closed=mins(n),
              data={"assignee": assignee, "assignee_type": "person" if assignee else None,
                    "metadata": {"ledger_kind": "ask"}, "stray": {"event": event}, **data})
    led.put(row)
    return row


def test_a_closed_ask_issue_is_assigned_to_nobody_the_ones_settled_before_are_caught_once(pol):
    """The 22 answered asks settled before the keeper unassigned the ask's own issue show `unassigned: []`: step 2 takes
    each closed ask issue from whoever still holds it, once for that assignment, with no second sweep."""
    led = SQLiteLedger()
    for key in ("WX-31", "WX-32"):
        closed_ask_issue(led, key, ANN)
    closed_ask_issue(led, "WX-33", BOB)                     # not the owner's: a closed ask issue is nobody's
    closed_ask_issue(led, "WX-34", AGENT)                   # an agent holds it: never touched
    closed_ask_issue(led, "WX-35", None)
    b = Closing(held={"WX-31": ANN, "WX-32": ANN, "WX-33": BOB, "WX-34": AGENT}, by={"WX-32": ANN})
    res = inboxes.run(b, keep(), pol, led, NOW)
    assert res.unassigned == ["WX-31: ann", "WX-33: bob"] and res.unheld == []
    assert b.held == {"WX-32": ANN, "WX-34": AGENT}         # WX-32 is theirs by their own choice
    said = [t.reason for t in led.transitions("board:WX-31") if t.rule == inboxes.UNASSIGNED]
    assert said == ["Unassigned ann from WX-31: its ask is over, and a closed ask issue is assigned to nobody."]
    b.held["WX-31"] = ANN                                   # the same assignment is read again: not tried again
    assert inboxes.run(b, keep(), pol, led, mins(5)).unassigned == [] and b.held["WX-31"] == ANN
    closed_ask_issue(led, "WX-31", ANN, event="t2")         # a new assignment is a new event: tried once more
    assert inboxes.run(b, keep(), pol, led, mins(6)).unassigned == ["WX-31: ann"]


def test_an_ask_issue_settled_in_this_pass_is_not_read_again_by_step_two(pol):
    led = SQLiteLedger()
    with_child(led, "WX-1", "e1", ["ann"], "WX-30")
    closed_ask_issue(led, "WX-30", ANN)
    b = Closing(held={"WX-30": ANN})
    calls = []
    unassign = b.unassign
    b.unassign = lambda *a, **k: (calls.append(a), unassign(*a, **k))[1]
    inboxes.run(b, keep(), pol, led, NOW)
    assert [c[0] for c in calls].count("WX-30") == 1


def test_a_closed_ask_leaves_whoever_it_still_waits_on(pol):
    """Another open ask on the issue still asks Ann, so she keeps it; the stack's Inbox still shows Bob the issue (a
    release waits on him), so he stays subscribed; an agent it named is never touched."""
    led = SQLiteLedger()
    ask(led, "WX-1", "e1", ["ann", "bob", AGENT])
    ask(led, "WX-1", "e2", ["ann"], closed=None)
    b = Board(held={"WX-1": ANN}, following={"WX-1": {ANN, BOB, AGENT}})
    res = inboxes.run(b, keep(shown={"bob": {"WX-1": {"release"}}, "ann": {"WX-1": {"ask"}}}), pol, led, NOW)
    assert res.unassigned == [] and res.unsubscribed == [] and b.done == []
    assert led.get("board:WX-1/asks/e1").data["inbox"]["unassigned"] == []      # settled all the same
    assert not [t for t in led.transitions("board:WX-1/asks/e1") if t.rule == inboxes.RULE]   # nothing to record


def test_an_issue_a_person_assigned_to_themselves_stays_theirs(pol):
    """2026-11-12, the first pass on the operating team's board: the owner had held STK-151, the control issue, since October, by his own
    assignment, and the quiet-period ask that moved there took it from him. A person's own choice is never undone; an
    assignment someone else made for the ask is."""
    led = SQLiteLedger()
    ask(led, "WX-1", "e1", ["ann"])
    ask(led, "WX-2", "e2", ["ann"])
    b = Board(held={"WX-1": ANN, "WX-2": ANN}, by={"WX-1": ANN})
    res = inboxes.run(b, keep(), pol, led, NOW)
    assert res.unassigned == ["WX-2: ann"] and b.held == {"WX-1": ANN}


def test_an_ask_on_a_step_never_takes_the_step_from_its_person(pol):
    led = SQLiteLedger()
    request(led, "WX-7", ANN, kind="step")
    ask(led, "WX-7", "e1", ["ann"])
    b = Board(held={"WX-7": ANN})
    assert inboxes.run(b, keep(), pol, led, NOW).unassigned == [] and b.held == {"WX-7": ANN}


def test_an_ask_never_posted_or_closed_long_ago_is_left(pol):
    led = SQLiteLedger()
    ask(led, "WX-1", "e1", ["ann"], state="withdrawn")
    ask(led, "WX-2", "e2", ["ann"], closed=-(inboxes.SETTLE.total_seconds() / 60) - 5, opened=-3000)
    b = Board(held={"WX-1": ANN, "WX-2": ANN})
    assert inboxes.run(b, keep(), pol, led, NOW).unassigned == [] and len(b.held) == 2


@pytest.mark.parametrize("state", ["held", "moved"])
def test_a_held_or_moved_ask_is_over_too(pol, state):
    led = SQLiteLedger()
    ask(led, "WX-1", "e1", ["ann"], state=state)
    b = Board(held={"WX-1": ANN})
    assert inboxes.run(b, keep(), pol, led, NOW).unassigned == ["WX-1: ann"]


def test_a_refused_write_leaves_the_ask_unsettled_and_the_next_pass_tries_again(pol):
    led = SQLiteLedger()
    ask(led, "WX-1", "e1", ["ann"])
    b = Board(held={"WX-1": ANN}, refuse=(("unassign", "WX-1"),))
    res = inboxes.run(b, keep(), pol, led, NOW)
    assert res.unassigned == [] and res.failed == ["WX-1: unassigning ann: 503 from the board"]
    assert "inbox" not in led.get("board:WX-1/asks/e1").data
    b.refuse = set()
    assert inboxes.run(b, keep(), pol, led, mins(5)).unassigned == ["WX-1: ann"]


def test_a_board_that_cannot_write_changes_nothing(pol):
    led = SQLiteLedger()
    ask(led, "WX-1", "e1", ["ann"])
    b = Board(held={"WX-1": ANN})
    b.writes = False                # the watch's gate never runs the keeper so (core.writing): a direct call is refused
    res = inboxes.run(b, keep(), pol, led, NOW)
    assert res.unassigned == [] and b.held == {"WX-1": ANN}
    assert res.failed and all("writes are off" in f for f in res.failed)
    assert "inbox" not in led.get("board:WX-1/asks/e1").data


# --- 2. each person's own Inbox -----------------------------------------------------------------------------------------
def test_a_persons_rows_on_issues_that_no_longer_wait_on_them_are_archived_with_their_token(pol):
    """WX-1's ask closed this pass and Ann was unassigned there, which was all that held it in her Inbox: archived on the
    same pass. WX-2 waits on her answer (an open ask), WX-5 is assigned to her on the ledger and she took it herself:
    kept. WX-3 has a row from the last minute: left for the next pass. WX-4 waits on nobody: archived, and her
    subscription there dropped. WX-6 waits for her release: the owner's board Inbox holds asks only (STK-3435), so its
    row goes too, and the release stays on her Inbox in the stack. Bob is no owner: the release the stack's Inbox shows
    him on WX-6 keeps his row."""
    led = SQLiteLedger()
    request(led, "WX-1", ANN)
    request(led, "WX-5", ANN)
    ask(led, "WX-1", "e1", ["ann"])
    ask(led, "WX-2", "e2", ["ann"], closed=None)
    b = Board(held={"WX-1": ANN, "WX-5": ANN}, following={"WX-4": {ANN}}, by={"WX-5": ANN})
    own = Own([("r1", "WX-1", -50), ("r2", "WX-2", -40), ("r3", "WX-3", -30), ("r4", "WX-3", -0.5),
               ("r5", "WX-4", -20), ("r6", "WX-4", -19), ("r7", "WX-5", -10), ("r8", "WX-6", -9)])
    bobs = Own([("b1", "WX-6", -9)])
    shown = {"ann": {"WX-1": {"ask_issue"}, "WX-6": {"release"}}, "bob": {"WX-6": {"release"}}}
    res = inboxes.run(b, keep({"ann": own, "bob": bobs}, shown), pol, led, NOW)
    assert res.archived == ["WX-1: ann", "WX-4: ann", "WX-6: ann"]
    assert own.archived == ["r1", "r6", "r5", "r8"] and bobs.archived == []     # newest first on each issue
    assert res.unsubscribed == ["WX-4: ann"] and b.following["WX-4"] == set()
    assert not res.failed and b.held == {"WX-5": ANN}


def test_a_person_with_no_token_keeps_their_own_inbox(pol):
    led = SQLiteLedger()
    ask(led, "WX-1", "e1", ["bob"])
    b = Board(following={"WX-1": {BOB}})
    res = inboxes.run(b, keep({"ann": Own([])}), pol, led, NOW)
    assert res.archived == [] and res.unsubscribed == ["WX-1: bob"]     # step 1 still reaches him


def test_multica_archiving_an_issues_rows_together_is_no_failure(pol):
    led = SQLiteLedger()
    own = Own([("r1", "WX-4", -20), ("r2", "WX-4", -19)], refuse=("r1",), group=False)
    res = inboxes.run(Board(), keep({"ann": own}), pol, led, NOW)
    assert res.archived == ["WX-4: ann"] and res.failed == [] and own.archived == ["r2"]
    first = Own([("r1", "WX-4", -20)], refuse=("r1",))
    res = inboxes.run(Board(), keep({"ann": first}), pol, led, NOW)
    assert res.archived == [] and res.failed == ["WX-4: archiving ann's Inbox rows: 409 from the board"]


def test_an_inbox_that_cannot_be_read_is_named_and_the_others_kept(pol):
    class Broken:
        def inbox(self):
            raise HttpError("GET", "https://board.example/api/inbox", 401)
    led = SQLiteLedger()
    res = inboxes.run(Board(), keep({"ann": Broken(), "bob": Own([("r1", "WX-4", -20)])}), pol, led, NOW)
    assert res.archived == ["WX-4: bob"]
    assert len(res.failed) == 1
    assert res.failed[0].startswith("ann's Inbox: could not read it: GET board.example/api/inbox: HTTP 401")


# --- the pass -----------------------------------------------------------------------------------------------------------
class WatchBoard(Board):
    def events(self, since, until=None):
        return []

    def comment(self, ref, text, mention=()):
        return "c1"


def test_the_pass_keeps_the_inboxes_with_every_write_on_and_never_in_the_watch_week_or_with_writes_off(pol):
    from mandately.core.policy import Writes
    led = SQLiteLedger()
    ask(led, "WX-1", "e1", ["ann"])
    b = WatchBoard(held={"WX-1": ANN})
    k = keep({"ann": Own([("r1", "WX-4", -20)])})
    res = watch.run_once(pol, led, b, start=mins(-5), now=NOW, inbox=k, writes=Writes(asks=True))
    assert res.inboxes.unassigned == [] and b.held == {"WX-1": ANN}        # one write of five: not this one
    b.writes = False
    res = watch.run_once(pol, led, b, now=mins(1), inbox=k)
    assert res.inboxes.unassigned == [] and b.held == {"WX-1": ANN}
    b.writes = True
    res = watch.run_once(pol, led, b, now=mins(2), inbox=k)
    assert res.inboxes.unassigned == ["WX-1: ann"] and res.inboxes.archived == ["WX-4: ann"] and res.unkept == []
    assert "1 person unassigned as an ask closed" in watch_lines._done(res)
    assert "1 issue's rows archived from a person's board Inbox" in watch_lines._done(res)


def test_a_keeper_that_stops_never_stops_the_pass(pol):
    led = SQLiteLedger()
    ask(led, "WX-1", "e1", ["bob"])

    def broken(person):
        raise RuntimeError("the ledger went away")
    b = WatchBoard(held={"WX-1": BOB}, following={"WX-1": {BOB}})
    res = watch.run_once(pol, led, b, start=mins(-5), now=NOW, inbox=inboxes.Keep({}, broken))
    assert res.unkept == ["the Inbox keeper stopped: the ledger went away"]
    assert led.cursor("watch:board") == NOW


# --- Multica's writes ---------------------------------------------------------------------------------------------------
def routes(**more) -> dict:
    r = multica_routes()
    r["/api/issues/WX-3"] = {**issue("WX-3", 50), "assignee_type": "member", "assignee_id": "u-ann"}
    r["/api/issues/WX-1"] = {**issue("WX-1", 400), "assignee_type": "agent", "assignee_id": "a-claude"}
    r["/api/issues/id-WX-3/subscribers"] = [
        {"issue_id": "id-WX-3", "user_type": "member", "user_id": "u-ann", "reason": "assignee"},
        {"issue_id": "id-WX-3", "user_type": "agent", "user_id": "a-claude", "reason": "creator"}]
    r.update(more)
    return r


def test_multica_unassigns_an_issue_only_from_the_member_who_holds_it():
    b, fake = multica_board(routes(**{"/api/issues/WX-3/timeline": [assigned("agent", "a-claude")]}), writes=True)
    assert b.unassign("WX-1", "ann@wexby.example") is False                  # an agent holds it
    assert b.unassign("WX-3", "dev@wexby.example") is False                  # Ann holds it
    assert fake.sent == []
    assert b.unassign("WX-3", "Ann@Wexby.example") is True
    assert fake.sent == [("PUT", "/api/issues/WX-3", {"workspace_id": WS}, {"assignee_type": None, "assignee_id": None})]
    with pytest.raises(WritesOff):
        multica_board(routes())[0].unassign("WX-3", "ann@wexby.example")


def assigned(by_type: str, by_id: str, to: str = "u-ann", at: str = "2026-11-16T10:00:00Z", eid: str = "t1") -> dict:
    return {"type": "activity", "id": eid, "action": "assignee_changed", "actor_type": by_type, "actor_id": by_id,
            "created_at": at, "details": {"to_type": "member", "to_id": to}}


def test_multica_keeps_an_assignment_the_member_made_themselves():
    own = [assigned("agent", "a-claude", at="2026-10-01T09:00:00Z", eid="t0"),
           assigned("member", "u-ann", at="2026-10-12T19:47:00Z")]
    b, fake = multica_board(routes(**{"/api/issues/WX-3/timeline": own}), writes=True)
    assert b.assigned_by("WX-3") == "ann@wexby.example"                  # the last change to her, her own
    assert b.unassign("WX-3", "ann@wexby.example", own=False) is False and fake.sent == []
    assert b.unassign("WX-3", "ann@wexby.example") is True              # own=True: any assignment
    theirs = [assigned("member", "u-ann", at="2026-10-01T09:00:00Z", eid="t0"),
              assigned("agent", "a-claude", at="2026-11-16T10:00:00Z")]
    b, fake = multica_board(routes(**{"/api/issues/WX-3/timeline": theirs}), writes=True)
    assert b.assigned_by("WX-3") == "multica-agent:a-claude"
    assert b.unassign("WX-3", "ann@wexby.example", own=False) is True and len(fake.sent) == 1


def test_multica_names_the_creator_of_an_issue_filed_assigned():
    filed = {**issue("WX-3", 50), "assignee_type": "member", "assignee_id": "u-ann", "creator_type": "member",
             "creator_id": "u-dev"}
    b, _ = multica_board(routes(**{"/api/issues/WX-3": filed, "/api/issues/WX-3/timeline": []}))
    assert b.assigned_by("WX-3") == "dev@wexby.example"
    b, _ = multica_board(routes(**{"/api/issues/WX-3": issue("WX-3", 50)}))
    assert b.assigned_by("WX-3") is None                                 # nobody holds it


def test_multica_reads_and_drops_a_members_subscription():
    b, fake = multica_board(routes(), writes=True)
    assert b.subscribers("WX-3") == ["ann@wexby.example"]                   # the agent left out
    assert b.unsubscribe("WX-3", "dev@wexby.example") is False               # not subscribed
    assert b.unsubscribe("WX-3", "nobody@wexby.example") is False            # no member
    assert fake.sent == []
    assert b.unsubscribe("WX-3", "ann@wexby.example") is True
    assert fake.sent == [("POST", "/api/issues/id-WX-3/unsubscribe", {"workspace_id": WS},
                          {"user_id": "u-ann", "user_type": "member"})]
    with pytest.raises(WritesOff):
        multica_board(routes())[0].unsubscribe("WX-3", "ann@wexby.example")


def test_multica_reads_and_archives_a_persons_own_inbox_with_their_token():
    rows = [{"id": "n2", "issue_id": "id-WX-3", "type": "mentioned", "archived": False,
             "created_at": "2026-11-16T11:50:00Z"},
            {"id": "n1", "issue_id": "id-WX-1", "type": "new_comment", "archived": False,
             "created_at": "2026-11-16T11:40:00Z"},
            {"id": "n3", "issue_id": "id-WX-9", "type": "new_comment", "archived": False,       # an issue it cannot read
             "created_at": "2026-11-16T11:45:00Z"},
            {"id": "n4", "issue_id": "id-WX-3", "type": "new_comment", "archived": True,
             "created_at": "2026-11-16T11:30:00Z"}]
    r = routes(**{"/api/inbox": rows, "/api/issues/id-WX-3": issue("WX-3", 50)})
    b, fake = multica_board(r, writes=True)
    own = b.with_token("mul_ann")
    assert own.http.base == b.http.base and own.writes is True
    assert own.http.headers["Authorization"] == "Bearer mul_ann" and b.http.headers["Authorization"] == "Bearer mul_x"
    got = own.inbox()
    assert [(x["id"], x["ref"], x["type"]) for x in got] == [("n1", "WX-1", "new_comment"), ("n2", "WX-3", "mentioned")]
    assert got[0]["at"] == datetime(2026, 11, 16, 11, 40, tzinfo=timezone.utc)
    reads = len(fake.calls)
    own.inbox()
    assert len(fake.calls) == reads + 1                                     # each issue's key read once
    own.archive("n1")
    assert fake.sent == [("POST", "/api/inbox/n1/archive", {"workspace_id": WS}, {})]
    with pytest.raises(WritesOff):
        multica_board(r)[0].with_token("mul_ann").archive("n1")


# --- the watch's token files --------------------------------------------------------------------------------------------
class Tokened(FakeBoard):
    """The watch's board, whose `with_token` names the account each token belongs to."""
    capabilities = frozenset({"inbox"})

    def __init__(self, accounts: dict[str, str]) -> None:
        self.accounts, self.made = accounts, []

    def with_token(self, token):
        if token not in self.accounts:
            raise HttpError("GET", "https://board.example/api/me", 401)
        self.made.append(token)
        return type("Own", (), {"account": Actor(self.accounts[token], "x", "person")})()


def test_the_watch_reads_each_persons_token_once_and_keeps_only_a_person_with_a_right(pol, tmp_path, monkeypatch,
                                                                                         capsys):
    files = {name: tmp_path / f"{name}.token" for name in ("ann", "agent", "nobody", "bad", "missing")}
    for name, f in files.items():
        if name != "missing":
            f.write_text(f"mul_{name}\n")
    monkeypatch.setenv(inboxes.SETTING, ":".join(str(f) for f in files.values()))
    people = watch_cli._People()
    b = Tokened({"mul_ann": ANN, "mul_agent": "mand@wexby.example", "mul_nobody": "eve@wexby.example"})
    assert set(people.of(b, pol)) == {"ann"}
    err = capsys.readouterr().err
    assert f"The token in {files['agent']} is mand@wexby.example's, who is no person people.yml gives a right" in err
    assert f"The token in {files['nobody']} is eve@wexby.example's" in err
    assert f"names {files['bad']}, whose token could not be used (HttpError: GET board.example/api/me: HTTP 401" in err
    assert f"names {files['missing']}, whose token could not be used (FileNotFoundError" in err
    assert "mul_" not in err                                               # a token is named, never shown
    assert set(people.of(b, pol)) == {"ann"} and capsys.readouterr().err == ""     # said once
    assert b.made.count("mul_ann") == 1                                    # read once per connection
    files["missing"].write_text("mul_bad\n")
    people.of(b, pol)
    assert "whose token could not be used (HttpError" in capsys.readouterr().err   # it changed: said again


def test_a_token_file_named_by_a_relative_path_stops_the_watch(monkeypatch):
    monkeypatch.setenv(inboxes.SETTING, "tokens/ann.token")
    with pytest.raises(CliError, match="names token files by their full path"):
        watch_cli._People()


def test_an_ask_settled_before_is_taken_from_its_own_issue_once_from_its_row(pol):
    """The answered asks of 2026-11-13 (STK-3505, STK-3504, STK-3453 and the rest) are closed on the board and still
    assigned to the owner, and the ledger's rows of those issues hold no assignee, so step 2 never finds them. The ask's
    own row names its issue and its person: the keeper takes them from it once, however long ago it was settled."""
    led = SQLiteLedger()
    request(led, "WX-1", None)
    row = with_child(led, "WX-1", "e1", ["ann", "bob"], "WX-30", closed=-4320, opened=-4400)
    row.data["inbox"] = {"at": (NOW - timedelta(days=3)).isoformat(), "unassigned": [], "unsubscribed": [],
                         "closed": "WX-30"}
    led.put(row)
    mine = with_child(led, "WX-1", "e2", ["ann"], "WX-31", closed=-4320, opened=-4400)
    mine.data["inbox"] = {"at": NOW.isoformat(), "unassigned": [], "unsubscribed": [], "closed": "WX-31"}
    led.put(mine)
    b = Closing(held={"WX-30": ANN, "WX-31": ANN}, by={"WX-31": ANN})
    res = inboxes.run(b, keep(), pol, led, NOW)
    assert res.unassigned == ["WX-30: ann"] and not res.failed
    assert b.held == {"WX-31": ANN}                         # WX-31 is theirs by their own choice
    assert led.get(row.id).data["inbox"]["child_unassigned"] == ["ann"]
    assert led.get(mine.id).data["inbox"]["child_unassigned"] == []
    said = [t.reason for t in led.transitions(row.id) if t.event.endswith("#inbox.child")]
    assert said == ["Unassigned ann from WX-30, the ask's own issue, closed when the ask was over."]
    b.held["WX-30"] = ANN                                   # tried once: a later assignment is a person's, left alone
    assert inboxes.run(b, keep(), pol, led, mins(5)).unassigned == [] and ("close", "WX-30") not in b.done


def test_a_refused_catch_up_is_tried_again_on_the_next_pass(pol):
    led = SQLiteLedger()
    request(led, "WX-1", None)
    row = with_child(led, "WX-1", "e1", ["ann"], "WX-30", closed=-4320, opened=-4400)
    row.data["inbox"] = {"at": NOW.isoformat(), "unassigned": [], "unsubscribed": [], "closed": "WX-30"}
    led.put(row)
    b = Closing(held={"WX-30": ANN})
    unassign, b.unassign = b.unassign, lambda *a, **k: (_ for _ in ()).throw(RuntimeError("503"))
    res = inboxes.run(b, keep(), pol, led, NOW)
    assert res.failed == ["WX-30: unassigning ann: 503"] and "child_unassigned" not in led.get(row.id).data["inbox"]
    b.unassign = unassign
    assert inboxes.run(b, keep(), pol, led, mins(5)).unassigned == ["WX-30: ann"]
