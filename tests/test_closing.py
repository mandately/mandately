"""Close on landing (STK-3027): with every board write on, a watch pass moves an item whose change merged to done, once,
and its request once its last item closed; an item or a request a person moved back stays where they put it. Against a
board and a forge in memory, and Multica's status write against recorded responses: no test touches the network."""
from __future__ import annotations

import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
import yaml

from mandately.adapters.base import WritesOff
from mandately.core import asks, checks, closing, consent, old_rules, phases, plans, waits, watch
from mandately.core.events import Actor, Event
from mandately.core.ledger import Row, SQLiteLedger, Transition
from mandately.core.policy import Writes, load
from mandately.evidence import chain
from fake_http import board as multica_board, issue, multica_routes
from conftest import FakeBoard, FakeForge

PACKS = Path(__file__).resolve().parents[1] / "src" / "mandately" / "packs"
T0 = datetime(2026, 11, 16, 9, 0, tzinfo=timezone.utc)
ANN = Actor("ann@wexby.example", "Ann")
AGENT = Actor("agent-claude", "Claude", "agent")
MANDATELY = Actor("mandately@wexby.example", "Mandately")     # the board account Mandately writes as
PLANNER = Actor("agent-planner", "Planner", "agent")          # the default pack's planning role's agent


def mins(n: float) -> datetime:
    return T0 + timedelta(minutes=n)


class Board(FakeBoard):
    """A board in memory: the events it holds, each issue's status as they leave it, and the issues moved to done,
    each of which the board then holds as its own status change by Mandately's account."""
    capabilities = frozenset({"issues"})
    name = "memory"

    def __init__(self, events: list[Event], writes: bool = True, refuse: list[bool] | None = None) -> None:
        self.held, self.writes, self.refuse = events, writes, list(refuse or [])
        self.moved: list[str] = []
        self.now = T0

    def events(self, since, until=None):
        return [e for e in self.held if since <= e.at < until]

    def people(self):
        return [Actor(ANN.id, "Ann", "person"), AGENT]

    def comment(self, ref, text, mention=()):
        return "c1"

    def status(self, ref: str) -> str | None:
        st = None
        for e in sorted(self.held, key=lambda e: e.at):
            if e.ref == ref and e.kind in ("issue.created", "issue.status"):
                st = e.data.get("to") or e.data.get("status")
        return st

    def close_issue(self, ref):
        if not self.writes:
            raise WritesOff("memory", "board")
        if self.refuse and self.refuse.pop(0):
            raise RuntimeError("503 from the board")
        was = self.status(ref)
        if was in ("done", "cancelled"):
            return False
        self.moved.append(ref)
        self.held.append(Event("board", "issue.status", self.now, ref, MANDATELY, {"from": was, "to": "done"},
                               id=f"moved-{len(self.moved)}"))
        return True


class Forge(FakeForge):
    name = "memory"
    capabilities = frozenset()                      # it gives no capability's methods

    def __init__(self, events: list[Event]) -> None:
        self.held = events

    def events(self, since, until=None):
        return [e for e in self.held if since <= e.at < until]


@pytest.fixture
def pol(tmp_path: Path):
    d = tmp_path / ".mandately"
    shutil.copytree(PACKS / "default", d)
    (d / "people.yml").write_text(f"owner: [{ANN.id}]\nroles:\n  release: [{ANN.id}]\n  go: [{ANN.id}]\n"
                                  f"  ship: [{ANN.id}]\nagents: [agent-claude, {MANDATELY.id}]\n")
    return load(d)


def ev(kind: str, n: float, eid: str, ref: str, who: Actor = ANN, **data) -> Event:
    return Event("board", kind, mins(n), ref, who, data, id=eid)


def filed(*items: str) -> list[Event]:
    """WX-1, a request of class D, and its items, each filed under it; the first item is being worked on."""
    out = [ev("issue.created", 0, "r1", "WX-1", status="in_progress", impact="D", title="The export")]
    for i, key in enumerate(items, 1):
        out.append(ev("issue.created", i, f"i{i}", key, status="todo", impact="D", parent="WX-1", title=f"Item {i}"))
    out.append(ev("issue.status", 5, "w1", items[0] if items else "WX-1", who=AGENT,
                  **{"from": "todo", "to": "in_progress"}))
    return out


def change(n: int, issue_key: str, opened: float, merged: float | None, issue_from: str = "title") -> list[Event]:
    data = {"repo": "wexby/api", "number": n, "title": f"{issue_key}: the export", "author": "agent-claude",
            "author_type": "agent", "issue": issue_key, "issue_from": issue_from, "paths": ["src/export.py"]}
    out = [Event("git", "pr.opened", mins(opened), f"wexby/api#{n}", AGENT, data, id=f"gh:{n}:opened")]
    if merged is not None:
        out.append(Event("git", "pr.merged", mins(merged), f"wexby/api#{n}", AGENT,
                         {**data, "sha": f"{n:07d}", "merged_by": "agent-claude"}, id=f"gh:{n}:merged"))
    return out


def run(pol, led, board, forge, n: float, first: bool = False, writes: Writes | None = None) -> watch.PassResult:
    board.now = mins(n)
    return watch.run_once(pol, led, board, forge, start=T0 - timedelta(minutes=5) if first else None, now=mins(n),
                          writes=writes)


def closes(led, ref: str) -> list:
    return [t for t in led.transitions(f"board:{ref}") if t.rule in (closing.ITEM, closing.REQUEST)]


def test_a_merged_change_moves_its_item_to_done_once(pol):
    board, forge = Board(filed("WX-7", "WX-8")), Forge(change(41, "WX-7", 10, 60))
    led = SQLiteLedger()
    r = run(pol, led, board, forge, 30, first=True)
    assert board.moved == [] and r.landed == []          # the change is open: nothing moves
    r = run(pol, led, board, forge, 70)
    assert board.moved == ["WX-7"] and r.landed == ["WX-7"]
    row = led.get("board:WX-7")
    assert (row.state, row.closed, row.outcome) == ("done", mins(70), "done")
    (t,) = closes(led, "WX-7")
    assert (t.from_state, t.to_state, t.actor_type, t.rule) == ("in_progress", "done", "bot", "close.landed")
    assert t.reason == "Its change wexby/api#41 merged, and nothing on it is open. Moved to `done` on the board."
    assert led.get("board:WX-1").closed is None          # WX-8 is still open
    for n in (80, 200, 2000):                            # the board's own record of the move, then nothing more
        run(pol, led, board, forge, n)
    assert board.moved == ["WX-7"] and len(closes(led, "WX-7")) == 1
    assert led.get("board:WX-7").state == "done" and chain.verify(led.chain()) == []


def test_host_session_work_is_never_closed_by_a_merge_that_names_it(tmp_path):
    """STK-3042 (2026-11-11): the operating team's switch issue, host-session work, closed twice on landing, because every
    change its session lands names it. A host issue is its session's running record: the session or a person closes
    it, and an item that names it closes as before."""
    d = tmp_path / ".mandately"
    shutil.copytree(PACKS / "default", d)
    (d / "people.yml").write_text(f"owner: [{ANN.id}]\nroles:\n  release: [{ANN.id}]\n  go: [{ANN.id}]\n"
                                  f"  ship: [{ANN.id}]\nagents: [agent-claude, {MANDATELY.id}]\n")
    with open(d / "lifecycle.yml", "a") as f:
        f.write("\nhosts:\n  metadata: {host_session: [\"true\"]}\n")
    pol = load(d)
    board = Board([ev("issue.created", 0, "h1", "WX-9", status="in_progress", impact="D", title="The switch",
                      metadata={"host_session": "true"}), *filed("WX-7")])
    forge = Forge([*change(51, "WX-9", 10, 20), *change(52, "WX-7", 11, 21)])
    led = SQLiteLedger()
    run(pol, led, board, forge, 15, first=True)
    run(pol, led, board, forge, 30)
    assert led.get("board:WX-9").data["route"]["kind"] == "host"
    assert closes(led, "WX-9") == [] and led.get("board:WX-9").closed is None and "WX-9" not in board.moved
    run(pol, led, board, forge, 150)                     # the quiet time after WX-7 closed
    assert board.moved == ["WX-7", "WX-1"]               # an item that names its change still closes, and its request


def test_the_request_closes_after_its_last_open_item(pol):
    tl = filed("WX-7", "WX-8")
    board, forge = Board(tl), Forge(change(41, "WX-7", 10, 60))
    led = SQLiteLedger()
    for n in (30, 70, 80):
        run(pol, led, board, forge, n, first=n == 30)
    assert board.moved == ["WX-7"] and led.get("board:WX-1").closed is None
    tl.append(ev("issue.status", 90, "w2", "WX-8", **{"from": "todo", "to": "done"}))     # Ann closes the last item
    r = run(pol, led, board, forge, 100)
    assert board.moved == ["WX-7"] and r.landed == []    # inside the quiet time after its last item (STK-3449)
    r = run(pol, led, board, forge, 210)
    assert board.moved == ["WX-7", "WX-1"] and r.landed == ["WX-1"]
    (t,) = closes(led, "WX-1")
    assert (t.from_state, t.to_state, t.rule) == ("in_progress", "done", "close.items")
    assert t.reason.startswith("Its last item WX-8 closed, its work landed, and nothing on it is open.")
    for n in (220, 2000):
        run(pol, led, board, forge, n)
    assert board.moved == ["WX-7", "WX-1"] and len(closes(led, "WX-1")) == 1


def test_an_item_closes_at_its_merge_and_its_request_after_the_quiet_time(pol, tmp_path):
    board, forge = Board(filed("WX-7")), Forge(change(41, "WX-7", 10, 60))
    led = SQLiteLedger()
    run(pol, led, board, forge, 30, first=True)
    r = run(pol, led, board, forge, 70)
    assert board.moved == r.landed == ["WX-7"]
    r = run(pol, led, board, forge, 190)
    assert board.moved == ["WX-7", "WX-1"] and r.landed == ["WX-1"]
    assert led.get("board:WX-1").state == "done"

    d = tmp_path / "rules"                               # with no quiet time: in the same pass, item first
    shutil.copytree(PACKS / "default", d)
    (d / "people.yml").write_text(f"owner: [{ANN.id}]\nagents: [agent-claude, {MANDATELY.id}]\n")
    (d / "lifecycle.yml").write_text((d / "lifecycle.yml").read_text().replace("quiet_min: 120", "quiet_min: 0"))
    board, led = Board(filed("WX-7")), SQLiteLedger()
    run(load(d), led, board, forge, 30, first=True)
    r = run(load(d), led, board, forge, 70)
    assert board.moved == r.landed == ["WX-7", "WX-1"]


def test_a_reopened_item_stays_open_until_something_new_lands(pol):
    tl = filed("WX-7", "WX-8")
    fl = change(41, "WX-7", 10, 60)
    board, forge = Board(tl), Forge(fl)
    led = SQLiteLedger()
    for n in (30, 70, 80):
        run(pol, led, board, forge, n, first=n == 30)
    tl.append(ev("issue.status", 90, "w2", "WX-7", **{"from": "done", "to": "in_progress"}))   # Ann moves it back
    for n in (100, 200, 2000):
        run(pol, led, board, forge, n)
    row = led.get("board:WX-7")
    assert board.moved == ["WX-7"] and (row.state, row.closed, row.data["reopened"]) == ("in_progress", None, 1)
    fl += change(42, "WX-7", 2010, 2020)                 # a new change for it merges
    run(pol, led, board, forge, 2030)
    assert board.moved == ["WX-7", "WX-7"] and len(closes(led, "WX-7")) == 2
    assert closes(led, "WX-7")[1].reason.startswith("Its change wexby/api#42 merged")


def land_in(repo: str, n: int, key: str, opened: float, merged: float) -> list[Event]:
    """A change for `key` on its land branch `land/<key>` in `repo`, opened and merged at those minutes."""
    return [Event(e.source, e.kind, e.at, f"{repo}#{n}", e.actor, {**e.data, "repo": repo, "branch": f"land/{key}"},
                  id=f"{repo}:{e.id}") for e in change(n, key, opened, merged)]


@pytest.mark.parametrize("mark", ["wexby/api:land/wx-7", "Wexby/API:LAND/WX-7"])
def test_stk_4536_a_more_lands_mark_that_names_its_repository_lifts_only_on_that_repositorys_merge(pol, mark):
    """STK-4536 (open 12 hours) and STK-4628 (4.4 hours), STK-5014 K38: work with a change in each of two
    repositories. A bare `land/<key>` lifted at the first repository's merge; the mark that names its repository holds
    until the change on `land/<key>` merged there, whatever its case."""
    tl = [*filed("WX-7"), ev("issue.edited", 6, "m1", "WX-7", metadata={"more_lands": mark})]
    fl = land_in("wexby/app", 51, "WX-7", 10, 20)
    board, forge = Board(tl), Forge(fl)
    led = SQLiteLedger()
    run(pol, led, board, forge, 15, first=True)
    assert run(pol, led, board, forge, 25).landed == [] and led.get("board:WX-7").closed is None
    held = [t.reason for t in led.transitions("board:WX-7") if t.rule == closing.HELD]
    assert held == ["Not closed after wexby/app#51 merged: its `more_lands` mark says another change "
                    "lands later in wexby/api."]
    fl += land_in("wexby/api", 52, "WX-7", 30, 40)
    assert run(pol, led, board, forge, 45).landed[:1] == ["WX-7"]


def test_a_more_lands_mark_that_names_its_repository_lifts_at_the_next_merge_when_that_repository_merged_first(pol):
    """The change the mark names merged first, beside the one it was set for: the item's next merge lifts it, as it
    lifted at that merge before the first merge counted for nothing (STK-6016), so it is never held for good."""
    tl = [*filed("WX-7"), ev("issue.edited", 6, "m1", "WX-7", metadata={"more_lands": "wexby/api:land/wx-7"})]
    fl = land_in("wexby/api", 51, "WX-7", 10, 20)
    board, forge = Board(tl), Forge(fl)
    led = SQLiteLedger()
    run(pol, led, board, forge, 15, first=True)
    assert run(pol, led, board, forge, 25).landed == [] and led.get("board:WX-7").closed is None
    fl += land_in("wexby/app", 52, "WX-7", 30, 40)
    assert run(pol, led, board, forge, 45).landed[:1] == ["WX-7"]


@pytest.mark.parametrize("second", ["wexby/app", "wexby/api"])
def test_stk_6016_a_bare_more_lands_mark_holds_its_first_merge_and_lifts_at_the_next_in_any_repository(pol, second):
    """STK-6016 (ST8): the Conductor set `more_lands: land/STK-6016` before it passed the first of two changes in one
    repository, as its role file says, and the first merged from that branch, as every change of an item does (the
    Lander's `land/<key>`): the mark lifted and the item closed with its prod switch still to come (12-21 23:52), so
    the `after` of the work waiting for it was met. The item's first merge never lifts the mark; the next on its land
    branch does, in either repository."""
    tl = [*filed("WX-7"), ev("issue.edited", 6, "m1", "WX-7", metadata={"more_lands": "land/wx-7"})]
    fl = land_in("wexby/app", 51, "WX-7", 10, 20)
    board, forge = Board(tl), Forge(fl)
    led = SQLiteLedger()
    run(pol, led, board, forge, 15, first=True)
    assert run(pol, led, board, forge, 25).landed == [] and led.get("board:WX-7").closed is None
    held = [t.reason for t in led.transitions("board:WX-7") if t.rule == closing.HELD]
    assert held == ["Not closed after wexby/app#51 merged: its `more_lands` mark says another change lands later."]
    fl += land_in(second, 52, "WX-7", 30, 40)
    assert run(pol, led, board, forge, 45).landed[:1] == ["WX-7"]


def test_a_reopened_request_stays_open(pol):
    tl = filed("WX-7")
    board, forge = Board(tl), Forge(change(41, "WX-7", 10, 60))
    led = SQLiteLedger()
    for n in (30, 70, 190):
        run(pol, led, board, forge, n, first=n == 30)
    assert board.moved == ["WX-7", "WX-1"]
    tl.append(ev("issue.status", 200, "w2", "WX-1", **{"from": "done", "to": "in_review"}))
    for n in (210, 2000):
        run(pol, led, board, forge, n)
    assert board.moved == ["WX-7", "WX-1"] and led.get("board:WX-1").state == "in_review"


def test_an_open_change_holds_its_item_and_a_description_mention_counts_for_nothing(pol):
    fl = change(41, "WX-7", 10, 60) + change(42, "WX-7", 20, None)          # a second change, still open
    board, forge = Board(filed("WX-7")), Forge(fl + change(43, "WX-9", 10, 60, issue_from="body"))
    tl = board.held
    tl.append(ev("issue.created", 3, "i9", "WX-9", status="in_progress", impact="D", title="Elsewhere"))
    led = SQLiteLedger()
    for n in (30, 70, 500):
        run(pol, led, board, forge, n, first=n == 30)
    assert board.moved == []
    assert closing.holding(led.get("board:WX-7"), closing._Index(pol, led)) == ["wexby/api#42 is open"]
    forge.held.append(Event("git", "pr.closed", mins(510), "wexby/api#42", AGENT, {"repo": "wexby/api", "number": 42},
                            id="gh:42:closed"))          # closed without merging: it holds nothing now
    run(pol, led, board, forge, 520)
    run(pol, led, board, forge, 640)
    assert board.moved == ["WX-7", "WX-1"]               # WX-9's change named it only in its description


def test_a_request_whose_work_did_not_land_or_was_all_cancelled_stays_open(pol):
    tl = filed("WX-7", "WX-8")
    tl += [ev("issue.status", 20, "w2", "WX-7", **{"from": "in_progress", "to": "done"}),
           ev("issue.status", 20, "w3", "WX-8", **{"from": "todo", "to": "done"})]
    board = Board(tl)
    led = SQLiteLedger()
    for n in (30, 500):
        run(pol, led, board, Forge([]), n, first=n == 30)
    assert board.moved == []                             # people closed both items: nothing of it landed

    tl2 = filed("WX-7") + [ev("issue.status", 20, "w2", "WX-7", **{"from": "in_progress", "to": "cancelled"})]
    board2, led2 = Board(tl2), SQLiteLedger()
    for n in (30, 500):
        run(pol, led2, board2, Forge(change(41, "WX-1", 10, 15)), n, first=n == 30)
    assert board2.moved == ["WX-1"]                      # its own change merged: its cancelled item holds nothing
    assert closes(led2, "WX-1")[0].rule == "close.landed"


def test_with_a_board_write_off_or_the_watch_week_nothing_moves(pol):
    for writes in (Writes(asks=True, intake=True, dispatch=True, timeouts=True), Writes.every(False)):
        board, led = Board(filed("WX-7")), SQLiteLedger()
        for n in (30, 70):
            run(pol, led, board, Forge(change(41, "WX-7", 10, 60)), n, first=n == 30, writes=writes)
        assert board.moved == [] and led.get("board:WX-7").closed is None and closes(led, "WX-7") == []
    board, led = Board(filed("WX-7"), writes=False), SQLiteLedger()
    for n in (30, 70):
        run(pol, led, board, Forge(change(41, "WX-7", 10, 60)), n, first=n == 30)
    assert board.moved == [] and led.get("board:WX-7").closed is None


def test_a_refused_write_leaves_it_open_and_the_next_pass_tries_again(pol):
    board, forge = Board(filed("WX-7"), refuse=[True]), Forge(change(41, "WX-7", 10, 60))
    led = SQLiteLedger()
    run(pol, led, board, forge, 30, first=True)
    r = run(pol, led, board, forge, 70)
    assert board.moved == [] and r.unfiled == ["WX-7 to done: 503 from the board"]
    assert led.get("board:WX-7").closed is None and closes(led, "WX-7") == []
    r = run(pol, led, board, forge, 80)
    assert board.moved == ["WX-7"] and r.unfiled == []
    run(pol, led, board, forge, 200)
    assert board.moved == ["WX-7", "WX-1"]


def test_a_restart_moves_nothing_twice(pol, tmp_path):
    board, forge = Board(filed("WX-7")), Forge(change(41, "WX-7", 10, 60))
    path = tmp_path / "ledger.db"
    for n in (30, 70, 71, 80, 1000):                     # a new process for each pass
        run(pol, SQLiteLedger(path), board, forge, n, first=n == 30)
    assert board.moved == ["WX-7", "WX-1"]
    assert len(closes(SQLiteLedger(path), "WX-7")) == len(closes(SQLiteLedger(path), "WX-1")) == 1


# --- a merge closes only what it is for (STK-3311) -------------------------------------------------------------------
def plan(n: float, request: str, *keys: str) -> Event:
    """The Planner's plan comment on `request`, its items in order, as the `plan` tool posts it."""
    items = [plans.Item(k, f"Item {i}", "Builder", i) for i, k in enumerate(keys, 1)]
    return ev("issue.comment", n, f"plan-{request}-{n}", request, who=PLANNER, text=plans.text(request, items))


def item(n: float, key: str, parent: str, status: str = "todo") -> Event:
    return ev("issue.created", n, f"i-{key}", key, status=status, impact="D", parent=parent, title=f"Item {key}")


def test_a_plan_item_whose_change_merged_closes_then_its_request(pol):
    """The positive case: a plan's items close as their changes merge, and the request by its items, even when a change
    that names the request merged too. A sub-issue the plan does not list is finished by its own change (STK-3195,
    tests/test_landing.py), so the request closes once that one closed too."""
    tl = [ev("issue.created", 0, "r1", "WX-1", status="in_progress", impact="D", title="The export"),
          item(1, "WX-7", "WX-1"), item(2, "WX-8", "WX-1"), plan(3, "WX-1", "WX-7", "WX-8"),
          item(4, "WX-9", "WX-1")]
    fl = change(41, "WX-7", 10, 20) + change(42, "WX-1", 11, 21) + change(43, "WX-9", 12, 22)
    board, forge = Board(tl), Forge(fl)
    led = SQLiteLedger()
    run(pol, led, board, forge, 5, first=True)
    assert [i.key for i in plans.items(led.get("board:WX-1"))] == ["WX-7", "WX-8"]
    run(pol, led, board, forge, 30)
    assert board.moved == ["WX-7", "WX-9"]               # WX-1's own change does not finish it
    assert closing.left(led.get("board:WX-1"), closing._Index(pol, led))
    fl += change(44, "WX-8", 41, 50)
    run(pol, led, board, forge, 60)
    run(pol, led, board, forge, 180)
    assert board.moved == ["WX-7", "WX-9", "WX-8", "WX-1"]
    assert [t.rule for t in closes(led, "WX-1")] == ["close.items"]


def test_why_a_merged_request_is_held_is_recorded_once_while_its_quiet_time_counts_up(pol):
    """STK-3667 on 2026-11-19: `close.held` once a pass for 40 minutes, the only change in its reason "STK-3928 closed
    13 min ago", then 14, 15... A count or a time is no new reason; another item closing is."""
    tl = [ev("issue.created", 0, "r1", "WX-1", status="in_progress", impact="D", title="The export"),
          item(1, "WX-7", "WX-1"), item(2, "WX-8", "WX-1"), plan(3, "WX-1", "WX-7", "WX-8")]
    fl = change(41, "WX-7", 10, 20) + change(42, "WX-1", 11, 21)
    board, forge = Board(tl), Forge(fl)
    led = SQLiteLedger()
    for n in (5, 30, 40, 50):
        run(pol, led, board, forge, n, first=n == 5)
    assert waits.finished_at("WX-1", led) is None                   # WX-8 is open
    fl += change(44, "WX-8", 51, 55)
    for n in (60, 70, 80):
        run(pol, led, board, forge, n)
    assert waits.finished_at("WX-1", led) == led.get("board:WX-8").closed   # what waits on it goes on from its last item
    held = [t.reason.split(": ", 1)[1] for t in led.transitions("board:WX-1") if t.rule == closing.HELD]
    quiet = "and 120 min after a sub-issue closed more of its work may still be filed."
    assert held == ["WX-7 is open; WX-8 is open.", f"WX-8 is open; WX-7 closed 10 min ago, {quiet}",
                    f"WX-8 closed 10 min ago, {quiet}"]     # was one a pass: 20 min ago, 30 min ago...
    assert closing.CLOCK.sub("#", "wexby/api#41 is open") != closing.CLOCK.sub("#", "wexby/api#42 is open")


def test_stk_3280_a_step_under_a_request_that_closes_by_its_items_starts_its_quiet_time_as_an_item_does(pol):
    """STK-3657 closed at 19:46:57Z on 2026-11-17, 39 s after its person's step STK-3782 closed; STK-3211 59 s after
    STK-3218. The quiet time counted only the request's and builds' sub-issues, and a step is filed as neither. The
    control plane counted every sub-issue of the request (cp/closing.py:276-283, `anything_open` over its board
    descendants, steps and ask issues included), each closed less than 120 minutes ago (:46 `QUIET`)."""
    tl = [ev("issue.created", 0, "r1", "WX-1", status="in_progress", impact="D", title="The export"),
          item(1, "WX-7", "WX-1"), plan(3, "WX-1", "WX-7"),
          ev("step.opened", 8, "s1", "WX-4", step_id="WX-4", request="WX-1", person=ANN.id, what="Run the check")]
    board, forge, led = Board(tl), Forge(change(41, "WX-7", 10, 20)), SQLiteLedger()
    for n in (5, 30, 160):
        run(pol, led, board, forge, n, first=n == 5)
    assert board.moved == ["WX-7"]                                  # its step is open
    tl.append(ev("step.closed", 200, "s2", "WX-4", step_id="WX-4", request="WX-1", result="ok"))
    for n in (205, 310):
        run(pol, led, board, forge, n)
    assert board.moved == ["WX-7"]
    assert closing._quiet(led.get("board:WX-1"), closing._Index(pol, led, mins(205))) == [
        "WX-4 closed 5 min ago, and 120 min after a sub-issue closed more of its work may still be filed"]
    run(pol, led, board, forge, 321)
    assert board.moved == ["WX-7", "WX-1"]


def test_a_request_planned_onto_itself_closes_by_its_own_build_merged_after_its_plan(pol):
    """STK-3460: a request whose plan names itself is its own item; its own build closes it, as an item's does (the
    control plane's `own_work`, cp/closing.py:144-155, and `planned_onto_itself` :136-141). The review's (d): a change
    that merged before the plan is no part of that build, and closes nothing."""
    tl = [ev("issue.created", 0, "r1", "WX-1", status="in_progress", impact="D", title="The export"),
          plan(3, "WX-1", "WX-1")]
    fl = change(40, "WX-1", 1, 2)                                   # merged before the plan named WX-1
    board, forge, led = Board(tl), Forge(fl), SQLiteLedger()
    run(pol, led, board, forge, 5, first=True)
    assert plans.onto_itself(led.get("board:WX-1"))
    run(pol, led, board, forge, 30)
    assert board.moved == [] and closes(led, "WX-1") == [] and waits.finished_at("WX-1", led) is None
    early = led.get("git:wexby/api#40")                             # a later record touches the early merge: its
    early.closed, early.updated = None, mins(32)                   # merge time is still its merge's, before the plan
    led.put(early)
    run(pol, led, board, forge, 33)
    assert board.moved == [] and not plans.own_landed(led.get("board:WX-1"), pol, led)
    fl += change(42, "WX-1", 31, 35)                                # its own build merges
    run(pol, led, board, forge, 40)
    assert board.moved == []                                        # its quiet time after its own merge (STK-3280)
    assert waits.finished_at("WX-1", led) == mins(35)               # but what waits on it goes on from the merge
    run(pol, led, board, forge, 156)
    assert board.moved == ["WX-1"] and [t.rule for t in closes(led, "WX-1")] == [closing.ITEM]


def test_stk_3280_a_request_planned_onto_itself_waits_out_its_quiet_time_after_its_own_merge(pol):
    """STK-3977 closed at 16:11:06Z on 2026-11-21, 31 s after its own change mandately#456 merged and 57 s before
    a person's `changes` on its visual ask (STK-3990). Since mandately#425 a request planned onto itself closed by its
    change as an item does, but the control plane's request waited 120 minutes in `landed` before its close
    (policy/lifecycle.yml:566-567, `unless: anything_open`, cp/closing.py:46 `QUIET`); only a build closed at once
    (:572). A word that comes in that time still finds it open, and why it waits is on its row."""
    tl = [ev("issue.created", 0, "r1", "WX-1", status="in_progress", impact="D", title="The export"),
          plan(3, "WX-1", "WX-1")]
    fl = change(42, "WX-1", 10, 20)
    board, forge, led = Board(tl), Forge(fl), SQLiteLedger()
    for n in (5, 21, 139):
        run(pol, led, board, forge, n, first=n == 5)
    assert board.moved == [] and closes(led, "WX-1") == []
    held = [t.reason for t in led.transitions("board:WX-1") if t.rule == closing.HELD]
    assert held == ["Not closed after wexby/api#42 merged: its change wexby/api#42 merged 1 min ago, and it stays open "
                    "120 min after its own change merged."]
    run(pol, led, board, forge, 141)
    assert board.moved == ["WX-1"] and [t.rule for t in closes(led, "WX-1")] == [closing.ITEM]


def test_a_request_planned_onto_itself_and_an_item_closes_only_once_its_own_build_landed_too(pol):
    """The review's (c): with [WX-1 itself, WX-7], WX-7's landing and the quiet time after it closed WX-1 before its own
    build ever ran."""
    tl = [ev("issue.created", 0, "r1", "WX-1", status="in_progress", impact="D", title="The export"),
          item(1, "WX-7", "WX-1"), plan(3, "WX-1", "WX-1", "WX-7")]
    fl = change(41, "WX-7", 10, 20)
    board, forge, led = Board(tl), Forge(fl), SQLiteLedger()
    for n in (5, 30, 200):
        run(pol, led, board, forge, n, first=n == 5)
    assert board.moved == ["WX-7"] and closes(led, "WX-1") == []    # its own build has not landed
    fl += change(42, "WX-1", 201, 205)
    for n in (210, 400):
        run(pol, led, board, forge, n)
    assert board.moved == ["WX-7", "WX-1"] and [t.rule for t in closes(led, "WX-1")] == ["close.items"]


def test_stk_3214_a_merge_that_names_a_request_given_to_plan_does_not_close_it(pol):
    """STK-3214 closed when mandately#181 merged with "STK-3214:" in its title, though #181 built one item of six: the
    request was released and waiting for its plan. A request given to plan, or with a plan, closes by its items."""
    tl = [ev("issue.created", 0, "r1", "WX-60", status="todo", impact="D", title="Act on intent")]
    fl = change(181, "WX-60", 10, 20)
    board, forge = Board(tl), Forge(fl)
    led = SQLiteLedger()
    run(pol, led, board, forge, 5, first=True)
    row = led.get("board:WX-60")
    row.data["planning"] = {"agent": PLANNER.id, "name": "Planner", "role": "Planner", "at": mins(6).isoformat()}
    led.put(row)                                         # given to the planning role, as the plan handoff keeps it
    run(pol, led, board, forge, 30)
    assert board.moved == [] and closes(led, "WX-60") == []
    keys = [f"WX-6{i}" for i in range(1, 7)]
    tl += [item(40 + i, k, "WX-60") for i, k in enumerate(keys)] + [plan(50, "WX-60", *keys)]
    fl += change(182, "WX-64", 51, 52) + change(183, "WX-60", 53, 54)      # item 4, then another change naming it
    run(pol, led, board, forge, 60)
    assert board.moved == ["WX-64"] and led.get("board:WX-60").closed is None


def test_stk_3067_an_epic_whose_stage_merged_stays_open_until_its_builds_close(pol):
    """STK-3067, an epic (its playbook still marked `feature`), closed when a change of one of its stages named it. An
    epic closes by its builds, never by a merge that names it."""
    tl = [ev("issue.created", 0, "e1", "WX-30", status="in_progress", impact="C", title="The UI, end to end",
             metadata={"playbook": "feature"})]
    fl = change(61, "WX-30", 10, 20)
    board, forge = Board(tl), Forge(fl)
    led = SQLiteLedger()
    run(pol, led, board, forge, 5, first=True)
    run(pol, led, board, forge, 30)
    assert led.get("board:WX-30").data["playbook"] == "epic"
    assert board.moved == [] and closes(led, "WX-30") == []
    tl.append(item(40, "WX-31", "WX-30"))
    fl += change(62, "WX-31", 41, 50)
    run(pol, led, board, forge, 60)
    run(pol, led, board, forge, 180)
    # its builds closed, and its follow-ups (playbooks.yml `exit_check`, STK-3605) end with the close: its close note
    assert board.moved == ["WX-31"] and closes(led, "WX-30") == []
    assert phases.holds(led.get("board:WX-30"), pol, led) == [
        "its follow ups phase lacks it: Its close note lists what to watch under a `## Watch` heading"]
    tl.append(ev("issue.comment", 190, "w1", "WX-30", text="Done.\n\n## Watch\n- the export's error rate a week"))
    run(pol, led, board, forge, 200)
    assert board.moved == ["WX-31", "WX-30"] and [t.rule for t in closes(led, "WX-30")] == ["close.items"]


WATCH = "Done.\n\n## Watch\n- the export's error rate a week"


def own_change(n: int, key: str, opened: float, merged: float) -> list[Event]:
    """`change`, with its head commit h<n> on the record, as the Lander's land of a passed commit carries it."""
    return [Event(e.source, e.kind, e.at, e.ref, e.actor, {**e.data, "head_sha": f"h{n}"}, id=e.id)
            for e in change(n, key, opened, merged)]


def passed(led, key: str, sha: str, n: float) -> None:
    row = led.get(f"board:{key}")
    row.data["reviews"] = [{"sha": sha, "word": "pass", "by": AGENT.id, "at": mins(n).isoformat()}]
    led.put(row)


@pytest.mark.parametrize("case", ["epic onto itself", "given to plan"])
@pytest.mark.parametrize("reviewed", [True, False])
def test_stk_4269_work_with_no_item_to_close_by_closes_on_its_own_passed_change(pol, case, reviewed):
    """STK-4269, an epic planned onto itself, and STK-4480, standing work given to plan, each closed by a person on
    2026-12-01 though its own change merged and passed review: work that closes by its items, with none, never closed.
    The control plane's request whose own land merged closed 120 minutes on in `landed` (policy/lifecycle.yml:566-567).
    A change whose commit no review passed on it only names it, as an item's did on STK-3214, and closes nothing."""
    meta = {"metadata": {"playbook": "epic"}} if case == "epic onto itself" else {}
    tl = [ev("issue.created", 0, "r1", "WX-30", status="in_progress", impact="D", title="The UI", **meta)]
    if case == "epic onto itself":
        tl.append(plan(3, "WX-30", "WX-30"))
    board, forge, led = Board(tl), Forge(own_change(42, "WX-30", 10, 20)), SQLiteLedger()
    run(pol, led, board, forge, 5, first=True)
    if case == "given to plan":
        row = led.get("board:WX-30")
        row.data["planning"] = {"agent": PLANNER.id, "name": "Planner", "role": "Planner", "at": mins(6).isoformat()}
        led.put(row)
    if reviewed:
        passed(led, "WX-30", "h42", 8)
    tl.append(ev("issue.comment", 25, "w1", "WX-30", who=AGENT, text=WATCH))     # once its follow-ups began
    run(pol, led, board, forge, 30)
    row = led.get("board:WX-30")
    assert closing.alone(row, closing._Index(pol, led, mins(30))) and board.moved == []     # its quiet time
    run(pol, led, board, forge, 141)
    assert board.moved == (["WX-30"] if reviewed else [])
    assert [t.rule for t in closes(led, "WX-30")] == ([closing.ITEM] if reviewed else [])


BAU = "## Outcomes\nstage: business as usual\noutcome:\n- The export\n"     # its stage turns the epic's check on


def test_stk_3191_an_epic_whose_items_each_shipped_closes_with_no_persons_word(pol):
    """STK-3191 (2026-12-01): all 17 items closed and shipped one by one, no change of its own, its check on and never
    answered, as no release candidate of its own was left to look at. Its ship's row `not ended_check` held it open
    until a person's done. Now its ship ends with its items (`items_shipped`), and its close waits only for its close
    note (STK-4487's wake)."""
    tl = [ev("issue.created", 0, "e1", "WX-30", status="in_progress", impact="D", title="The UI", project="App",
             metadata={"playbook": "epic"}), item(40, "WX-31", "WX-30")]
    fl = change(62, "WX-31", 41, 50)
    board, forge, led = Board(tl), Forge(fl), SQLiteLedger()
    checks.note(ev("issue.comment", 0, "b1", "WX-30", project="App", outcomes_block=BAU), led)
    deploy = {"repo": "wexby/api", "environment": "production", "state": "success"}
    fl.append(Event("git", "deploy.finished", mins(30), "wexby/api/deployments/1", AGENT,
                    {**deploy, "sha": "0000061", "commits": [{"sha": "0000061"}]}, id="d1"))
    for n in (5, 60, 180):
        run(pol, led, board, forge, n, first=n == 5)
    ship = "its ship phase lacks it: A held check holds the ship: the release candidate is not checked yet (its check " \
           "phase has not ended)"
    watch_note = "its follow ups phase lacks it: Its close note lists what to watch under a `## Watch` heading"
    assert board.moved == ["WX-31"] and phases.holds(led.get("board:WX-30"), pol, led) == [ship, watch_note]
    fl.append(Event("git", "deploy.finished", mins(185), "wexby/api/deployments/2", AGENT,
                    {**deploy, "sha": "0000062", "commits": [{"sha": "0000062"}]}, id="d2"))
    run(pol, led, board, forge, 186)
    assert phases.holds(led.get("board:WX-30"), pol, led) == [watch_note]
    tl.append(ev("issue.comment", 190, "w1", "WX-30", who=AGENT, text=WATCH))
    run(pol, led, board, forge, 200)
    assert board.moved == ["WX-31", "WX-30"] and [t.rule for t in closes(led, "WX-30")] == [closing.REQUEST]


@pytest.mark.parametrize("marks", [{"metadata": {"parked": "until the Android app is built by hand"}},
                                   {"metadata": {"parked": "until the Android app is built by hand"},
                                    "first_line": "Parked: until the Android app is built by hand"}])
def test_stk_180_a_parked_issue_named_by_an_unrelated_fix_stays_open(pol, marks):
    """STK-180, parked, closed when an unrelated crash fix named it. A parked issue closes by a person: the pack's
    `parked` mark parks it, with or without a first line that says so (STK-3280: the mark alone routes)."""
    tl = [ev("issue.created", 0, "p1", "WX-40", status="backlog", impact="D", title="Android release", **marks),
          *filed("WX-7")]
    board, forge = Board(tl), Forge(change(71, "WX-40", 10, 20) + change(72, "WX-7", 11, 21))
    led = SQLiteLedger()
    for n in (5, 30, 500):
        run(pol, led, board, forge, n, first=n == 5)
    assert led.get("board:WX-40").closed is None and closes(led, "WX-40") == []
    assert board.moved == ["WX-7", "WX-1"]               # the fix's own issue closes as before


def test_stk_2622_a_request_does_not_close_in_turn_when_its_last_open_item_is_host_work(tmp_path):
    """STK-2622 closed in turn: its last open item, STK-3042 (host work), closed on a merge that named it. Host work
    never closes on a merge (mandately#174), so the request above it stays open with it."""
    d = tmp_path / ".mandately"
    shutil.copytree(PACKS / "default", d)
    (d / "people.yml").write_text(f"owner: [{ANN.id}]\nroles:\n  release: [{ANN.id}]\n  go: [{ANN.id}]\n"
                                  f"  ship: [{ANN.id}]\nagents: [agent-claude, {MANDATELY.id}]\n")
    with open(d / "lifecycle.yml", "a") as f:
        f.write("\nhosts:\n  metadata: {host_session: [\"true\"]}\n")
    pol = load(d)
    tl = [ev("issue.created", 0, "r1", "WX-50", status="backlog", impact="B", title="The central system",
             first_line="Waits on: its children"),
          item(1, "WX-51", "WX-50", status="in_progress"),
          ev("issue.created", 2, "h1", "WX-52", status="in_progress", impact="D", parent="WX-50", title="The switch",
             metadata={"host_session": "true"})]
    board, forge = Board(tl), Forge(change(81, "WX-51", 10, 20) + change(82, "WX-52", 11, 21))
    led = SQLiteLedger()
    for n in (5, 30, 500):
        run(pol, led, board, forge, n, first=n == 5)
    assert board.moved == ["WX-51"]
    assert led.get("board:WX-52").closed is None and led.get("board:WX-50").closed is None


# --- Multica's status write -------------------------------------------------------------------------------------------
STATUSES = {"statuses": [{"key": "todo", "name": "Todo", "category": "todo"},
                         {"key": "shipped", "name": "Shipped", "category": "done"},
                         {"key": "dropped", "name": "Dropped", "category": "cancelled"}]}


def test_multica_close_issue_moves_an_open_issue_to_the_first_done_status():
    routes = {**multica_routes(), "/api/issue-statuses": STATUSES}
    b, fake = multica_board(routes, writes=True)
    assert b.close_issue("WX-3") is True
    assert [(m, p, body) for m, p, _, body in fake.sent] == [("PUT", "/api/issues/WX-3", {"status": "shipped"})]


@pytest.mark.parametrize("status", ["shipped", "dropped"])
def test_multica_close_issue_leaves_a_done_or_cancelled_issue_as_it_is(status):
    routes = {**multica_routes(), "/api/issue-statuses": STATUSES, "/api/issues/WX-3": issue("WX-3", 50, status=status)}
    b, fake = multica_board(routes, writes=True)
    assert b.close_issue("WX-3") is False and fake.sent == []


def test_multica_close_issue_moves_to_the_status_it_is_given_and_never_guesses_one():
    routes = {**multica_routes(), "/api/issue-statuses": STATUSES}
    b, fake = multica_board(routes, writes=True)
    assert b.close_issue("WX-3", status="dropped") is True
    assert [(m, p, body) for m, p, _, body in fake.sent] == [("PUT", "/api/issues/WX-3", {"status": "dropped"})]
    b, fake = multica_board(routes, writes=True)
    with pytest.raises(ValueError, match="multica: there is no status cancelled"):
        b.close_issue("WX-3", status="cancelled")
    assert fake.sent == []
    routes["/api/issues/WX-3"] = issue("WX-3", 50, status="shipped")
    b, fake = multica_board(routes, writes=True)
    assert b.close_issue("WX-3", status="dropped") is False and fake.sent == []    # done stays done


def test_multica_close_issue_needs_writes_and_a_done_status():
    with pytest.raises(WritesOff):
        multica_board({**multica_routes(), "/api/issue-statuses": STATUSES})[0].close_issue("WX-3")
    b, fake = multica_board(multica_routes(), writes=True)      # todo and in_review only
    assert b.close_issue("WX-3") is False and fake.sent == []


@pytest.mark.parametrize("word", ["changes", "ok"])
def test_stk_5295_a_request_whose_ask_is_answered_waits_out_its_quiet_time_whatever_the_word(pol, word):
    """STK-5129 on 2026-12-09: every item closed, held only by an open test ask; a person's `changes: ...` at 07:52:28Z
    closed the ask, and the request closed 7 s later, before the Conductor's run the reply woke had started, so the
    points had no open request to be sorted under. The reply closes the ask in the pass that reads it, and the ask's own
    issue closes on the board only after (core.inboxes), so the quiet time read no close. The control plane held a
    request whose last child just closed for its whole 2 h clock, ask issues included (cp/closing.py:46 `QUIET`,
    :276-283)."""
    tl = [ev("issue.created", 0, "r1", "WX-1", status="in_progress", impact="D", title="The export"),
          item(1, "WX-7", "WX-1"), plan(3, "WX-1", "WX-7")]
    board, forge, led = Board(tl), Forge(change(41, "WX-7", 10, 20)), SQLiteLedger()
    run(pol, led, board, forge, 5, first=True)
    led.put(Row(id="board:WX-1/asks/c-ask", kind="ask", state="open", opened=mins(25), updated=mins(25),
                refs=["board:WX-1", "board:WX-5"], data={"child": "WX-5", "asks_for": "test"}))
    for n in (30, 160):
        run(pol, led, board, forge, n)
    assert board.moved == ["WX-7"] and closing.holding(led.get("board:WX-1"), closing._Index(pol, led, mins(160))) \
        == ["an ask on it is open"]                                 # its item closed 140 min ago: only the ask holds
    asks.answered(led.get("board:WX-1/asks/c-ask"), Transition(
        "board:WX-1", mins(170), "in_progress", ANN.id, "person", event="c-reply", verdict="record",
        rule=f"command.{word}"), led)
    run(pol, led, board, forge, 170)                                # the pass that reads the reply
    assert board.moved == ["WX-7"] and closes(led, "WX-1") == []
    assert closing._quiet(led.get("board:WX-1"), closing._Index(pol, led, mins(200))) == [
        "an ask on it was answered 30 min ago, and 120 min after an answer more of its work may still be filed"]
    run(pol, led, board, forge, 285)                                # inside quiet_min after the answer
    assert board.moved == ["WX-7"] and closes(led, "WX-1") == []
    assert waits.finished_at("WX-1", led) is None                   # nor does what waits on it go on yet
    run(pol, led, board, forge, 291)                                # past it, with nothing filed: it closes
    assert board.moved == ["WX-7", "WX-1"] and [t.rule for t in closes(led, "WX-1")] == [closing.REQUEST]


def test_stk_5295_a_request_planned_onto_itself_waits_out_its_quiet_time_after_an_answer_too(pol):
    """The review's finding 1: work planned onto itself counts its own merge, not its items, so an answer on its ask
    counted nothing there. Held past its merge's quiet time by a step, it closed in the pass that read a `changes`
    on its ask, once the step closed too."""
    tl = [ev("issue.created", 0, "r1", "WX-1", status="in_progress", impact="D", title="The export"),
          plan(3, "WX-1", "WX-1"),
          ev("step.opened", 8, "s1", "WX-4", step_id="WX-4", request="WX-1", person=ANN.id, what="Run the check")]
    board, forge, led = Board(tl), Forge(change(42, "WX-1", 10, 20)), SQLiteLedger()
    for n in (5, 21, 160):
        run(pol, led, board, forge, n, first=n == 5)
    led.put(Row(id="board:WX-1/asks/c-ask", kind="ask", state="open", opened=mins(25), updated=mins(25),
                refs=["board:WX-1", "board:WX-5"], data={"child": "WX-5", "asks_for": "test"}))
    assert board.moved == [] and closing._quiet(led.get("board:WX-1"), closing._Index(pol, led, mins(160))) == []
    tl.append(ev("step.closed", 169, "s2", "WX-4", step_id="WX-4", request="WX-1", result="ok"))
    asks.answered(led.get("board:WX-1/asks/c-ask"), Transition(
        "board:WX-1", mins(170), "in_progress", ANN.id, "person", event="c-reply", verdict="record",
        rule="command.changes"), led)
    run(pol, led, board, forge, 170)                                # the step closed and the reply read: both lift
    assert board.moved == [] and closes(led, "WX-1") == []
    assert closing._quiet(led.get("board:WX-1"), closing._Index(pol, led, mins(200))) == [
        "an ask on it was answered 30 min ago, and 120 min after an answer more of its work may still be filed"]
    run(pol, led, board, forge, 285)                                # inside quiet_min after the answer
    assert board.moved == [] and closes(led, "WX-1") == []
    assert waits.finished_at("WX-1", led) is None                   # nor does what waits on it go on yet
    run(pol, led, board, forge, 291)
    assert board.moved == ["WX-1"] and [t.rule for t in closes(led, "WX-1")] == [closing.ITEM]


ACTION = "publish wexby 1.2.0 to PyPI with the tag v1.2.0, after the owner approves the run in the environment `release`"


def released(*items: tuple[str, str | None]) -> list[Event]:
    """WX-1, a request of class D being worked on, and its items, each with its own consent block (or none)."""
    out = [ev("issue.created", 0, "r1", "WX-1", status="in_progress", impact="D", title="The release")]
    for i, (key, block) in enumerate(items, 1):
        out.append(ev("issue.created", i, f"i{i}", key, status="in_progress", impact="D", parent="WX-1",
                      title=f"Item {i}", **({"consent_block": block} if block else {})))
    return out


def held_why(led, ref: str) -> list[str]:
    return [t.reason for t in led.transitions(f"board:{ref}") if t.rule == closing.HELD]


def test_stk_5512_merged_work_whose_consent_names_an_action_stays_open_until_a_step_that_carries_it_out_is_done(pol):
    """STK-5373 closed at its merge (`close.landed`, "nothing on it is open") while the owner's start of the release
    run its consent's `action:` line names was still to come, and STK-5370 with its hand-started rehearsal run. An
    action is a person's act: merged work whose own consent names one stays open, with its `close.held` naming the
    line, until a person's step that says it carries out the action (`action: yes`) is done. Any other step does not
    lift it: STK-5494, STK-5373's dry run (`blocks: STK-5373`), was done at 20:56:31 on 2026-12-11, after the merge,
    and STK-5373 closed at 20:56:50 with the publish still to come. Work whose consent names no action closes at its
    merge, as before."""
    block = f"scope: wexby:src/*\nkeys: none\naction: {ACTION}"
    tl = released(("WX-7", block), ("WX-8", "scope: wexby:src/*\nkeys: none"))
    board, forge = Board(tl), Forge([*change(41, "WX-7", 10, 20), *change(42, "WX-8", 11, 21)])
    led = SQLiteLedger()
    run(pol, led, board, forge, 5, first=True)
    assert consent.of_row(led.get("board:WX-7").consent).other == (("action", ACTION),)
    run(pol, led, board, forge, 30)
    assert board.moved == ["WX-8"]                                  # no action: it closes at its merge, as before
    assert led.get("board:WX-7").closed is None
    why = f"its consent names an action, {ACTION}, and no person's step that carries it out is done"
    assert held_why(led, "WX-7") == [f"Not closed after wexby/api#41 merged: {why}."]
    assert led.get("board:WX-7").data["held"] == ["action"]
    run(pol, led, board, forge, 200)
    assert board.moved == ["WX-8"] and len(held_why(led, "WX-7")) == 1     # it stays held, said once
    tl += [ev("step.opened", 210, "s1", "WX-4", step_id="WX-4", request="WX-1", blocks="WX-7", person=ANN.id,
              what="Start release.yml on main as a dry run"),           # STK-5494: done after the merge, no action
           ev("step.closed", 212, "s2", "WX-4", step_id="WX-4", request="WX-1", result="ok"),
           ev("step.opened", 214, "s3", "WX-5", step_id="WX-5", request="WX-7", person=ANN.id, action="yes",
              what="Approve the release run in the environment `release`")]
    run(pol, led, board, forge, 215)
    assert board.moved == ["WX-8"] and led.get("board:WX-7").data["held"] == ["step", "action"]
    tl.append(ev("step.closed", 220, "s4", "WX-5", step_id="WX-5", request="WX-7", result="ok"))
    run(pol, led, board, forge, 225)
    assert board.moved == ["WX-8", "WX-7"]
    (t,) = closes(led, "WX-7")
    assert t.rule == closing.ITEM and t.at == mins(225)


@pytest.mark.parametrize("action, result, closes_", [(None, "ok", False), ("yes", "failed", False),
                                                     ("yes", "cancelled", False), ("yes", "ok", True)])
def test_stk_5512_only_a_done_step_that_says_it_carries_out_the_action_lifts_the_hold(pol, action, result, closes_):
    """A step without `action: yes` (a setup step, a dry run) does not do the action, nor does one its person failed or
    that was cancelled. A step under the request that `blocks` the work counts as one on it, as `blocks` names the
    work a step is for (core.steps)."""
    tl = released(("WX-7", f"scope: wexby:src/*\nkeys: none\naction: {ACTION}"))
    tl += [ev("step.opened", 8, "s1", "WX-4", step_id="WX-4", request="WX-1", blocks="WX-7", person=ANN.id,
              what="Start the release run", **({"action": action} if action else {})),
           ev("step.closed", 25, "s2", "WX-4", step_id="WX-4", request="WX-1", result=result)]
    board, forge, led = Board(tl), Forge(change(41, "WX-7", 10, 20)), SQLiteLedger()
    run(pol, led, board, forge, 5, first=True)
    for n in (16, 30):
        run(pol, led, board, forge, n)
    assert board.moved == (["WX-7"] if closes_ else [])
    assert (led.get("board:WX-7").data.get("held") or []) == ([] if closes_ else ["action"])


def test_stk_5512_an_item_with_a_copy_of_its_requests_action_closes_at_its_merge_while_the_request_holds(pol):
    """The `plan` tool gives each item its request's consent, so STK-5371 (release.yml) and STK-5372 (the docs)
    carried STK-5369's `action:` line too. The line holds the work it was released on, the request (one planned onto
    itself included), never an item that carries a copy: the item closes at its merge, and the request's close is
    held, with its `close.held` and its `held` naming the line."""
    block = f"scope: wexby:src/*\nkeys: none\naction: {ACTION}"
    tl = [ev("issue.created", 0, "r1", "WX-1", status="in_progress", impact="D", title="The release",
             consent_block=block),
          ev("issue.created", 1, "i-WX-7", "WX-7", status="todo", impact="D", parent="WX-1", title="Item WX-7",
             consent_block=block),
          plan(3, "WX-1", "WX-1", "WX-7")]
    board, forge, led = Board(tl), Forge([*change(41, "WX-7", 10, 20), *change(42, "WX-1", 30, 40)]), SQLiteLedger()
    run(pol, led, board, forge, 5, first=True)
    assert consent.of_row(led.get("board:WX-7").consent).other == (("action", ACTION),)
    run(pol, led, board, forge, 25)
    assert board.moved == ["WX-7"] and held_why(led, "WX-7") == []  # a copy: it closes at its merge
    for n in (45, 400):
        run(pol, led, board, forge, n)
    assert board.moved == ["WX-7"] and closes(led, "WX-1") == []
    why = f"its consent names an action, {ACTION}, and no person's step that carries it out is done"
    assert held_why(led, "WX-1")[-1] == f"Not closed after wexby/api#42 merged: {why}."
    assert led.get("board:WX-1").data["held"] == ["action"]       # the `machine_held` heal reads it (tests/test_heals.py)


def test_stk_5512_stk_5369s_timeline_holds_the_request_until_the_publish_is_done(pol):
    """STK-5369 (WX-69 here), released with `action: publish mandately 0.1.1 ...`, planned onto its items: STK-5373's
    change #773 merged at 23:36:45 on 2026-12-10 and STK-5373 closed by it. STK-5494, the dry run that blocks
    STK-5373, done after it: the request is still held. STK-5515, the trusted publisher's setup that blocks STK-5369,
    done at 21:34:54 on 2026-12-11: still held (the session closed it by hand at 21:58). STK-5511, the publish run that
    blocks STK-5369 and carries out the action: done, it closes once its quiet time is out."""
    block = f"scope: wexby:src/*\nkeys: none\naction: {ACTION}"
    tl = [ev("issue.created", 0, "r1", "WX-69", status="in_progress", impact="D", title="0.1.1 through the workflow",
             consent_block=block),
          *(ev("issue.created", n, f"i-{k}", k, status="todo", impact="D", parent="WX-69", title=f"Item {k}",
               consent_block=block) for n, k in ((1, "WX-70"), (2, "WX-73"))),
          plan(3, "WX-69", "WX-70", "WX-73")]
    board, forge, led = Board(tl), Forge([*change(764, "WX-70", 10, 20), *change(773, "WX-73", 30, 40)]), \
        SQLiteLedger()
    step = lambda n, key, blocks, what, **more: [                   # noqa: E731
        ev("step.opened", n, f"{key}-o", key, step_id=key, request=blocks, blocks=blocks, person=ANN.id, what=what,
           **more),
        ev("step.closed", n + 2, f"{key}-c", key, step_id=key, request=blocks, result="ok")]
    run(pol, led, board, forge, 5, first=True)
    run(pol, led, board, forge, 45)
    assert board.moved == ["WX-70", "WX-73"]                        # each item closes at its own merge
    held = lambda n: closing.holding(led.get("board:WX-69"), closing._Index(pol, led, mins(n)))     # noqa: E731
    line = f"its consent names an action, {ACTION}, and no person's step that carries it out is done"
    tl += step(50, "WX-94", "WX-73", "Start release.yml on main as a dry run with version 0.1.1")
    tl += step(60, "WX-15", "WX-69", "Set up PyPI's trusted publisher for mandately/mandately")
    for n in (65, 400):
        run(pol, led, board, forge, n)
    assert board.moved == ["WX-70", "WX-73"] and held(400) == [line]
    tl += step(410, "WX-11", "WX-69", "Approve the 0.1.1 publish run in the environment `release`", action="yes")
    run(pol, led, board, forge, 415)
    assert board.moved == ["WX-70", "WX-73"] and line not in held(415)     # only its quiet time is left
    run(pol, led, board, forge, 535)
    assert board.moved == ["WX-70", "WX-73", "WX-69"] and [t.rule for t in closes(led, "WX-69")] == ["close.items"]


def test_stk_5512_an_action_holds_nothing_where_the_rules_leave_its_row_out(tmp_path):
    """The hold is a row of lifecycle.yml `landing.holds`: a team's file that lists its own rows without `action`
    closes such work at its merge, as before."""
    holds = old_rules.rows_3("landing.holds", ["change", "pass", "more_lands", "sub_issue", "step", "ask"])
    d = tmp_path / ".mandately"
    shutil.copytree(PACKS / "default", d)
    (d / "people.yml").write_text(f"owner: [{ANN.id}]\nroles:\n  release: [{ANN.id}]\n  go: [{ANN.id}]\n"
                                  f"  ship: [{ANN.id}]\nagents: [agent-claude, {MANDATELY.id}]\n")
    doc = yaml.safe_load((d / "lifecycle.yml").read_text())
    doc["landing"]["holds"] = holds
    (d / "lifecycle.yml").write_text(yaml.safe_dump(doc, sort_keys=False))
    pol = load(d)
    tl = released(("WX-7", f"scope: wexby:src/*\nkeys: none\naction: {ACTION}"))
    board, forge, led = Board(tl), Forge(change(41, "WX-7", 10, 20)), SQLiteLedger()
    run(pol, led, board, forge, 5, first=True)
    run(pol, led, board, forge, 30)
    assert board.moved[:1] == ["WX-7"]                              # (and WX-1: these rows have no quiet time)
