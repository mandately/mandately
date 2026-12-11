"""An open ask whose reason ended (STK-5252): core.health's `stale_asks`, and the default pack's `close ask` heal that
ends it by rule with a note saying why, never with a person's word.

STK-4613 (2026-12-03): its ask to land e2a5c71 by hand stood after #1824 carried that commit, and the `hold` given to
clear it held the whole request. Every name and time here is made up for the test."""
from __future__ import annotations

import json
from datetime import timedelta

from mandately.core import asks, health, heals, shipper
from mandately.core.ledger import Row, SQLiteLedger
from test_doctor import Clinic
from test_flow_findings import NOW, SINCE, ago, found, issue
from test_headline_health import ANN, pol, rules  # noqa: F401 - `pol`, `rules` are fixtures
from test_heal_rows import granted, run
from test_heals import CONTROL, ledger
from test_heals import found as finding
from test_heals import issue as board_issue
from test_intake import T0, mins

SHA = "e2a5c71bba86dc7e80172045af79d6b549e0bdf5"
REPO = "wexby/api"
PLACE = f"{REPO} (deploy.yml)"


def ask(led, key: str = "WX-1", opened=None, child: str | None = "WX-9", event: str = "e1", who=(ANN,), **data) -> Row:
    row = Row(id=f"board:{key}/asks/{event}", kind="ask", state="open", opened=opened or ago(3),
              updated=opened or ago(3), refs=[f"board:{key}", *([f"board:{child}"] if child else [])],
              data={"event": event, "who": list(who), **({"child": child} if child else {}), **data})
    led.put(row)
    return row


def change(led, n: int, issue_key: str | None = "WX-1", opened=None, closed=None, merged: bool = False,
           heads=(), **data) -> Row:
    row = Row(id=f"git:{REPO}#{n}", kind="land", state="merged" if merged else "closed" if closed else "opened",
              opened=opened or ago(2), updated=closed or opened or ago(2), closed=closed,
              data={"repo": REPO, "heads": list(heads), **({"issue": issue_key} if issue_key else {}),
                    **({"merged_sha": f"{n:07x}" * 5} if merged else {}), **data})
    led.put(row)
    return row


def deploy(led, n: int, changes: list[str], at, workflow: str = "deploy.yml") -> Row:
    row = Row(id=f"git:{REPO}/deployments/{n}", kind="ship", state="success", opened=at, updated=at, closed=at,
              data={"repo": REPO, "state": "success", "shipped": {"changes": changes, "workflow": workflow}})
    led.put(row)
    return row


def ship_ask(led, named: list[str], opened=None) -> Row:
    return ask(led, "WX-20", opened=opened or ago(3), child=None, event="mandately:departure/1#a", asks_for="ship",
               departure=True, named=named, issues={PLACE: "WX-20"}, pin={REPO: "abc1234"})


def stale(pol, led) -> list[dict]:
    return [{k: v for k, v in i.items() if k != "at"} for i in found(pol, led, "stale_asks")]


# --- what it finds ----------------------------------------------------------------------------------------------------
def test_an_open_ask_whose_work_closed_after_it_was_raised_is_found_past_settle(pol):
    led = SQLiteLedger()
    issue(led, "WX-9")
    issue(led, "WX-1")
    ask(led)
    assert stale(pol, led) == []                                 # its work is open: it still asks
    issue(led, "WX-1", state="done", closed=NOW - health.SETTLE + timedelta(minutes=1))
    assert stale(pol, led) == []                                 # core.asks `closed_with_work` comes by then
    issue(led, "WX-1", state="done", closed=ago(1))
    assert stale(pol, led) == [{"row": "board:WX-1/asks/e1", "on": "WX-1", "ended": "closed"}]
    f = next(f for f in health.check(pol, led, NOW, SINCE) if f.kind == "stale_asks")
    assert f.data[health.FACTS]["board:WX-1/asks/e1"] == {"ask_row": "board:WX-1/asks/e1",
                                                          "why": "WX-1 closed at 11:00 UTC on 2 December"}


def test_an_open_ask_whose_change_merged_or_closed_is_found(pol):
    led = SQLiteLedger()
    issue(led, "WX-9")
    issue(led, "WX-1")
    ask(led, merges=f"{REPO}#7")
    change(led, 7)
    assert stale(pol, led) == []
    change(led, 7, closed=ago(1), merged=True)
    assert stale(pol, led) == [{"row": "board:WX-1/asks/e1", "on": "WX-1", "ended": "change"}]
    change(led, 7, closed=ago(1))                                # closed unmerged: as moot
    assert stale(pol, led)[0]["ended"] == "change"


def test_stk_4648_an_ask_to_land_a_commit_by_hand_that_another_change_carries_is_found(pol):
    """STK-4648: `landed:STK-4613:e2a5c71...:unpermitted` stood after #1824 opened at e2a5c71, which a person had
    pushed by hand, so the Lander's own close (core.lander `_pushed`) never came."""
    led = SQLiteLedger()
    issue(led, "WX-9")
    issue(led, "WX-1")
    ask(led, event=f"landed:WX-1:{SHA}:unpermitted", rule="permit.person")
    change(led, 3, heads=["1111111" * 5])                        # another commit: carries nothing it asks for
    assert stale(pol, led) == []
    change(led, 4, opened=ago(1), heads=[SHA, "2222222" * 5])
    assert stale(pol, led) == [{"row": f"board:WX-1/asks/landed:WX-1:{SHA}:unpermitted", "on": "WX-1",
                                "ended": "carried"}]
    got = found(pol, led, "stale_asks")[0]
    assert got["at"] == ago(1).isoformat()
    change(led, 4, opened=ago(1), closed=ago(0.5), heads=[SHA])  # closed unmerged: it carries it no more
    assert stale(pol, led) == []


def test_a_departures_ship_ask_whose_requests_have_nothing_left_to_ship_is_found(pol):
    """STK-5190's shape: a ship ask on a train whose every request was reverted or shipped by its place's deploy."""
    led = SQLiteLedger()
    ship_ask(led, ["WX-1", "WX-2"])
    change(led, 1, "WX-1", closed=ago(6), merged=True)
    change(led, 2, "WX-2", closed=ago(6), merged=True)
    assert stale(pol, led) == []
    change(led, 1, "WX-1", closed=ago(6), merged=True, reverted_by_sha="fedcba9" * 5)
    assert stale(pol, led) == []                                 # WX-2 is still left
    deploy(led, 1, [f"{REPO}#2"], ago(2), workflow="other.yml")
    assert stale(pol, led) == []                                 # another place's deploy ships nothing of this train
    deploy(led, 2, [f"{REPO}#2"], ago(1))
    assert stale(pol, led) == [{"row": "board:WX-20/asks/mandately:departure/1#a", "on": "WX-20", "ended": "train"}]


def test_a_two_place_ship_ask_is_found_only_once_each_place_shipped_what_its_own_train_names(pol):
    """A team's export shape (STK-3606, STK-4185, STK-4259): one ask over the cd-prod and eas-release trains, whose
    changes each place ships on its own deploy, some a day apart (#1716, #1732). cd-prod shipping first leaves the
    eas-release train's work, so the ask stands."""
    led = SQLiteLedger()
    eas = f"{REPO} (eas.yml)"
    ask(led, "WX-20", child=None, event="mandately:departure/1#a", asks_for="ship", departure=True,
        named=["WX-1", "WX-2"], issues={PLACE: "WX-20", eas: "WX-21"}, pin={REPO: "abc1234"})
    change(led, 1, "WX-1", closed=ago(6), merged=True)
    change(led, 2, "WX-2", closed=ago(6), merged=True)
    deploy(led, 1, [f"{REPO}#1", f"{REPO}#2"], ago(2))
    assert stale(pol, led) == []                                 # the trains name no request: the ask is left alone
    for key, unit, flow, members in (("WX-20", PLACE, "deploy.yml", ["WX-1", "WX-2"]), ("WX-21", eas, "eas.yml",
                                                                                         ["WX-2"])):
        shipper._keep({"key": key, "unit": unit, "repo": REPO, "flow": flow, "pins": {REPO: "abc1234"},
                       "departure": "mandately:departure/1", "word": None, "notes": [], "members": members}, led)
    assert stale(pol, led) == []                                 # only deploy.yml shipped: WX-2 is left on eas.yml
    deploy(led, 2, [f"{REPO}#2"], ago(1), workflow="eas.yml")
    assert stale(pol, led) == [{"row": "board:WX-20/asks/mandately:departure/1#a", "on": "WX-20", "ended": "train"}]


def test_a_ship_ask_naming_a_request_with_no_merged_change_on_the_ledger_is_left_alone(pol):
    led = SQLiteLedger()
    ship_ask(led, ["WX-1", "WX-3"])
    change(led, 1, "WX-1", closed=ago(6), merged=True)
    deploy(led, 1, [f"{REPO}#1"], ago(1))
    assert stale(pol, led) == []                                 # nothing says WX-3 shipped


def test_an_ask_still_needed_answered_of_a_role_or_with_its_own_issue_closed_is_left_alone(pol):
    led = SQLiteLedger()
    issue(led, "WX-1", state="done", closed=ago(1))
    issue(led, "WX-9")
    a = ask(led)
    a.state, a.closed, a.outcome = "answered", ago(0.5), "answered"
    led.put(a)
    assert stale(pol, led) == []                                 # answered: over, its issue is `ask_issues`'
    ask(led, event="e2", who=())
    assert stale(pol, led) == []                                 # a role's ask asks no person
    issue(led, "WX-8", state="done", closed=ago(1))
    ask(led, event="e3", child="WX-8")
    assert stale(pol, led) == []                                 # its own issue closed: `ask_issues` names it
    assert [i["row"] for i in found(pol, led, "ask_issues") if i["ask"] == "open"] == ["board:WX-8"]


# --- the heal -----------------------------------------------------------------------------------------------------------
class Board(Clinic):
    def __init__(self, events=()) -> None:
        super().__init__(events)
        self.comments: list[tuple[str, str]] = []

    def comment(self, ref, text, mention=()):
        self.comments.append((ref, text))
        return f"c{len(self.comments)}"


def test_the_default_packs_row_ends_the_ask_by_rule_with_a_note_and_never_a_word(tmp_path):
    pol, reg = granted(tmp_path)
    row = next(r for r in pol.heals if "stale_asks" in r.kinds)
    assert (row.heal, row.escalate, row.by_hand) == ("close ask", ("doctor", "owner"), ("close ask",))
    led, board = ledger(), Board()
    for key in (CONTROL, "WX-1", "WX-40"):
        board_issue(led, key)
    a = Row(id="board:WX-1/asks/e1", kind="ask", state="open", opened=T0, updated=T0, refs=["board:WX-1",
                                                                                           "board:WX-40"],
            data={"child": "WX-40", "who": [ANN], "event": "e1"})
    led.put(a)
    why = "wexby/api#4 carries e2a5c71, so nobody needs to land it by hand"
    rid = finding(led, "stale_asks", a.id, ask_row=a.id, why=why)
    assert run(pol, reg, led, board, 1) == {"finding.open": 1}
    assert board.comments == [("WX-40", f"This ask needs no answer now: {why}. Mandately closed it by rule.")]
    got = led.get(a.id)
    assert (got.state, got.outcome, got.closed) == ("moved", "moved", mins(1))
    assert [t.reason for t in led.transitions(a.id)] == [f"{why}."]
    assert not any(t.actor_type == "person" or t.rule.startswith("command.") for t in led.transitions(a.id))
    assert led.get(rid).state == "verifying"
    assert "Closed the ask on WX-1 as moved" in next(t.reason for t in led.transitions(rid) if t.rule == heals.HEALING)


def test_close_ask_leaves_an_open_ask_of_any_other_finding_open(tmp_path):
    pol, reg = granted(tmp_path)
    led, board = ledger(), Board()
    for key in (CONTROL, "WX-1", "WX-40"):
        board_issue(led, key)
    a = Row(id="board:WX-1/asks/e1", kind="ask", state="open", opened=T0, updated=T0, refs=["board:WX-1"],
            data={"child": "WX-40", "who": [ANN]})
    led.put(a)
    finding(led, "ask_issues", "board:WX-40", ask_row=a.id, why="its issue closed")
    run(pol, reg, led, board, 1)
    assert led.get(a.id).state == "open" and board.comments == [] and board.closed == []


def test_a_departures_ship_ask_ends_as_the_departure_ends_one_with_its_train_issue_and_waiting_record(tmp_path):
    pol, reg = granted(tmp_path)
    led, board = ledger(), Board()
    for key in (CONTROL, "WX-20"):
        board_issue(led, key)
    event = "mandately:departure/1"
    a = Row(id=f"board:WX-20/asks/{event}#a", kind="ask", state="open", opened=T0, updated=T0, refs=["board:WX-20"],
            data={"who": [ANN], "event": f"{event}#a", "base": event, "asks_for": "ship", "departure": True,
                  "named": ["WX-1"], "issues": {PLACE: "WX-20"}, "on_issue": True})
    led.put(a)
    shipper._keep({"key": "WX-20", "unit": PLACE, "repo": REPO, "pins": {REPO: "abc1234"}, "departure": event,
                   "word": None, "notes": []}, led)
    waiting = {"kind": "repin", "event": "mandately:repin/2", "at": T0.isoformat(), "issue": "WX-20",
               "issues": {PLACE: "WX-20"}, "pins": {REPO: "abc1234"}}
    led.set_mark(shipper.ASKING + waiting["event"], json.dumps(waiting))
    why = "nothing it names is left to ship: WX-1"
    finding(led, "stale_asks", a.id, ask_row=a.id, why=why)
    run(pol, reg, led, board, 1)
    assert led.get(a.id).state == "moved" and board.comments == []
    assert asks.raised_by(led.get(a.id)) == event
    notes = shipper._ticket("WX-20", led)["notes"]
    assert [(n["text"], n["ended"]) for n in notes] == [("Nothing it names is left to ship: WX-1. This train starts "
                                                         "nothing more.",
                                                         {"nothing_left": True})]
    assert shipper._pending_marks(led) == []                    # its waiting record ended too
