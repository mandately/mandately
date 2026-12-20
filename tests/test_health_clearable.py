"""`mand health` names only what a person can clear (STK-4118, STK-4127): Overview's findings of 2026-11-23 22:05,
each shaped on its real case with made-up names. Distinct asks on one issue are no repeat (STK-151's go per held pull
request and its `done` per merge of agent files; STK-4031's two different decisions); a stray the board no longer
assigns leaves the owner's Inbox though Multica kept no entry for the unassignment (STK-151); an item whose `waiting_on`
names what it waits on is no crack (STK-2883); a rule row ends at its `until` (selection.yml's freeze, set "until
STK-3281 closes" in a comment, held STK-4098 after STK-3281 closed); and a late wait is still named (STK-3920's time
limit while its box check was red). An unquoted comma that cuts a `why` short is refused (STK-3765 item 10)."""
from __future__ import annotations

from datetime import timedelta

import pytest
import yaml

from mandately.core import cracks, ends, health, intake, policy, roles, schema, selection, watch
from mandately.core.events import Actor, Event
from mandately.core.ledger import Row, SQLiteLedger
from test_headline_health import AGENT, NOW, _slot, _slots, apply, clean, pol, rules  # noqa: F401 - `pol`, `rules`: fixtures
from test_intake import ANN
from test_intake import Board as IntakeBoard
from test_intake import ev, filed, mins
from test_intake import pol as intake_pol  # noqa: F401 - a fixture, used by name
from test_intake import run as intake_run

BOT = Actor("multica", "Multica", "bot")


def ask(led, issue: str, n: int, what: str, *, word: str = "owner", merges: str | None = None, closed: bool = False,
        hours_ago: float = 2) -> None:
    at = NOW - timedelta(hours=hours_ago)
    led.put(Row(id=f"board:{issue}/asks/e{n}", kind="ask", state="answered" if closed else "open", opened=at,
                updated=at, closed=at + timedelta(minutes=10) if closed else None, owner=word,
                refs=[f"board:{issue}"], data={"needs": word, "shape": {"what": what},
                                               **({"merges": merges} if merges else {})}))


def kinds(pol, led, now=NOW) -> list[str]:
    return [f.kind for f in health.check(pol, led, now, now - timedelta(hours=24), register=roles.pack())]


# --- repeated asks ----------------------------------------------------------------------------------------------------
def test_distinct_asks_on_one_issue_are_no_repeat_and_the_same_one_standing_twice_is(pol):
    led = clean(pol)
    for n, pr in enumerate(("wexby/api#1", "wexby/api#2", "wexby/web#3")):          # a go per held pull request
        ask(led, "WX-1", n, f"Merging {pr} waits for the owner's `go`.", merges=pr)
    for n in range(3):                                      # the same question per merge, each answered before the next
        ask(led, "WX-1", 10 + n, "Push the agent files merged on main to the board.", word="done", closed=n < 2,
            hours_ago=20 - 5 * n)
    ask(led, "WX-2", 1, "File the host-session step to re-record the flow?", word="decide")     # two decisions
    ask(led, "WX-2", 2, "Repin the train onto main once the change has merged?", word="decide")
    assert "repeated_asks" not in kinds(pol, led)

    ask(led, "WX-3", 1, "Merging wexby/api#9 waits for the owner's `go`.", merges="wexby/api#9", hours_ago=3)
    ask(led, "WX-3", 2, "Merging wexby/api#9 waits for the owner's `go`.", merges="wexby/api#9", hours_ago=1)
    found = {f.kind: f for f in health.check(pol, led, NOW, NOW - timedelta(hours=24))}["repeated_asks"]
    assert (found.units, found.at) == (["board:WX-3"], NOW - timedelta(hours=1))
    assert found.data["asks"] == [{"issue": "board:WX-3", "word": "owner", "asks": 2}]

    older = led.get("board:WX-3/asks/e1")                   # its older ask's issue closed on the board: cleared
    older.closed, older.state = NOW, "answered"
    led.put(older)
    assert "repeated_asks" not in kinds(pol, led)


# --- the owner's strays -----------------------------------------------------------------------------------------------
class Board(IntakeBoard):
    """The board of test_intake.py, whose one-issue read (`issue`) says who holds each issue now (`holders`)."""

    def __init__(self, events, **kw) -> None:
        super().__init__(events, **kw)
        self.holders: dict[str, str | None] = {}
        self.reads = 0

    def issue(self, ref):
        self.reads += 1
        who = self.holders.get(ref, ANN)
        return Event("board", "issue.edited", mins(25), ref, BOT,
                     {"assignee": who, "assignee_type": "person" if who else None, "action": "read",
                      "metadata": {}, "start_date": None}, id=f"{ref}@{who}#read")


def test_a_stray_the_board_unassigned_without_a_timeline_entry_leaves_the_owners_inbox(intake_pol):
    pol = intake_pol
    board = Board([filed("WX-1", 0, "a1"), ev("issue.assigned", 1, "WX-1", "a2", assignee=ANN, assignee_type="person")])
    led = SQLiteLedger()
    intake_run(pol, led, board, 10, first=True)
    assert [r.id for r in intake.open_strays(pol, led)] == ["board:WX-1"]
    intake_run(pol, led, board, 15)                         # its row lacks a start date: read once, as before
    reads = board.reads
    assert intake_run(pol, led, board, 20).recorded == 0 and board.reads == reads + 1  # the same holder: kept nothing
    board.holders["WX-1"] = None                            # unassigned on the board: no `issue.assigned` comes
    intake_run(pol, led, board, 30)
    assert intake.open_strays(pol, led) == [] and health.strays(pol, led) is None
    assert led.get("board:WX-1").data["assignee"] is None
    reads = board.reads
    intake_run(pol, led, board, 40)
    assert board.reads == reads                             # no stray left: nothing is read


# --- cracks -----------------------------------------------------------------------------------------------------------
def item_under_host_work(pol, led, metadata: dict) -> None:
    led.put(Row(id="board:WX-11", kind="request", state="todo", opened=NOW - timedelta(hours=5),
                updated=NOW - timedelta(hours=5), data={"route": {"kind": "host", "start": "take", "wait": "none"}}))
    led.put(Row(id="board:WX-12", kind="request", state="todo", opened=NOW - timedelta(hours=4),
                updated=NOW - timedelta(hours=4), data={"parent": "WX-11", "title": "Copy the cache", "metadata":
                                                        metadata, "route": {"kind": "item", "start": "alone",
                                                                            "wait": "none"}}))


def test_an_item_whose_waiting_on_says_what_it_waits_on_is_no_crack(pol):
    led = clean(pol)
    item_under_host_work(pol, led, {})
    assert [c.case for c in cracks.find(pol, led, NOW, roles.pack())] == ["unplanned_parent"]
    item_under_host_work(pol, led, {"waiting_on": "WX-30, the 0.1.0 publish; then WX-11's plan takes this item"})
    assert [c.case for c in cracks.find(pol, led, NOW, roles.pack())] == ["unplanned_parent"]   # words alone: none
    item_under_host_work(pol, led, {"waiting_on": "closed WX-30: the 0.1.0 publish; then WX-11's plan takes it"})
    assert cracks.find(pol, led, NOW, roles.pack()) == [] and "cracks" not in kinds(pol, led)


# --- a rule row's end -------------------------------------------------------------------------------------------------
FROZEN = [{"when": ["backlog"], "then": "skip", "why": "B6: frozen until WX-9 closes", "until": "WX-9 closed"},
          {"when": [], "then": "propose", "why": "B6: propose one"}]


def test_a_row_ends_when_its_issue_closes(pol):
    led = clean(pol)
    apply(pol, led, "issue.created", NOW - timedelta(hours=6), "WX-9", status="todo", impact="D")
    facts = {"backlog": True}
    with ends.reading(led, NOW):
        assert selection.decide(FROZEN, facts)[0] == "skip"     # WX-9 is open: the freeze holds
    pol.selection = {"auto_candidate": FROZEN}
    assert "ended_rules" not in kinds(pol, led)

    apply(pol, led, "issue.status", NOW - timedelta(hours=1), "WX-9", AGENT, **{"from": "todo", "to": "done"})
    assert selection.decide(FROZEN, facts)[0] == "skip"     # outside a pass an issue's close is not read
    with ends.reading(led, NOW):
        assert selection.decide(FROZEN, facts)[0] == "propose"
    found = {f.kind: f for f in health.check(pol, led, NOW, NOW - timedelta(hours=24))}["ended_rules"]
    assert (found.units, found.at) == (["selection.yml:auto_candidate[0]"], led.get("board:WX-9").closed)
    assert found.data["rules"][0]["until"] == "WX-9 closed"


def test_a_row_ends_at_the_start_of_its_day(pol):
    led = clean(pol)
    rows = [{**FROZEN[0], "until": NOW.date().isoformat()}, FROZEN[1]]
    day = NOW.replace(hour=0, minute=0, second=0, microsecond=0)
    with ends.reading(led, day - timedelta(seconds=1)):
        assert selection.decide(rows, {"backlog": True})[0] == "skip"
    with ends.reading(led, day):
        assert selection.decide(rows, {"backlog": True})[0] == "propose"
    assert selection.decide([{**FROZEN[0], "until": "2999-01-01"}, FROZEN[1]], {"backlog": True})[0] == "skip"
    assert selection.decide([{**FROZEN[0], "until": "2020-01-01"}, FROZEN[1]], {"backlog": True})[0] == "propose"
    pol.selection = {"params": {"waits_on_no_agent": {"rows": rows}}}
    assert [r.table for r in ends.ended(pol.selection, led, day)] == ["params.waits_on_no_agent.rows"]


def test_the_watch_reads_an_end_on_its_own_ledger_during_its_pass(pol):
    led = clean(pol)
    apply(pol, led, "issue.created", NOW - timedelta(hours=6), "WX-9", status="todo", impact="D")
    apply(pol, led, "issue.status", NOW - timedelta(hours=1), "WX-9", AGENT, **{"from": "todo", "to": "done"})
    seen = []

    class Reading(IntakeBoard):
        def events(self, since, until=None):
            seen.append(ends.came("WX-9 closed"))
            return []

    watch.run_once(pol, led, Reading([]), now=NOW)
    assert seen == [led.get("board:WX-9").closed] and ends.came("WX-9 closed") is None


@pytest.mark.parametrize("text, problem", [
    ("loop:\n  - {when: [over_line], then: trip, why: loops, until: soon}\n  - {when: [], then: act, why: one}\n",
     "loop[0].until is when the row ends: a day, such as 2026-12-01, or an issue's close, such as STK-3281 closed"),
    ("loop:\n  - {when: [over_line], then: trip, why: loops}\n  - {when: [], then: act, why: one, until: 2026-12-01}\n",
     "Loop breaker: its last row, Otherwise, has an Until, so one day nothing would match. Take its Until out"),
    ("loop:\n  - {when: [over_line], then: trip, why: loops, until: STK-3281 closed}\n"
     "  - {when: [tripped], then: stopped, why: stands, until: 2026-12-01}\n  - {when: [], then: act, why: one}\n",
     None),
    # in a day's form, so the schema's pattern takes it, but the calendar has no 30 February
    ("loop:\n  - {when: [over_line], then: trip, why: loops, until: \"2026-02-30\"}\n"
     "  - {when: [], then: act, why: one}\n",
     "Loop breaker, row 1: its Until, 2026-02-30, is no day of the calendar. Write one that is, such as 2026-12-01"),
    # STK-3765 item 10: an unquoted comma cuts the `why` short, and the rest is a key with nothing after it
    ("loop:\n  - {when: [], then: act, why: the rest wakes, as its rule says}\n",
     "loop[0]: a row takes `when`, `then` and `why`, and may take `until`"),
])
def test_selection_yml_takes_an_end_and_refuses_what_is_none(text, problem):
    got = selection.problems({"format": 5, **yaml.safe_load(text)})
    assert got == ([problem] if problem else [])


def test_a_day_the_calendar_has_not_never_stops_a_decision(pol):
    """A file that holds `until: "2026-02-30"` anyway, past the draft check, still decides: every admission, release
    and loop pass reads its table, so one bad row must not stop them all. The row holds, as one whose day is to come."""
    rows = [{**FROZEN[0], "until": "2026-02-30"}, FROZEN[1]]
    assert ends.came("2026-02-30") is None
    assert selection.decide(rows, {"backlog": True})[0] == "skip"
    assert ends.ended({"auto_candidate": rows}, clean(pol), NOW) == []


@pytest.mark.parametrize("until", ["2026-02-30", "2026-02-30T00:00:00Z"])
def test_an_unquoted_day_the_calendar_has_not_is_bad_yaml_named_with_its_line(rules, until):
    """Unquoted, YAML reads the day as a date, and PyYAML raises the ValueError of a day that is none: the rules' load
    let it through and crashed. It is bad YAML, refused as any other is, by the file, the day and the line."""
    (rules / "selection.yml").write_text(f"loop:\n  - {{when: [over_line], then: trip, why: loops, until: {until}}}\n"
                                         "  - {when: [], then: act, why: one}\n")
    with pytest.raises(policy.PolicyError,
                       match=rf"^selection\.yml: not valid YAML \({until} is no day or time the calendar has\n.* line 2,"):
        policy.load(rules)


def test_an_unknown_key_with_nothing_after_it_is_refused_and_a_known_one_is_unset():
    assert schema.settled("selection.yml", {"params": {"slot_limit_h": None}}) == {"params": {}}
    with pytest.raises(schema.Invalid):
        schema.settled("selection.yml", {"params": {"slot_limit_h": 6, "slots": None}})


def test_the_false_findings_are_gone_and_a_late_wait_is_kept(pol):
    """Overview's eleven of 2026-11-23, in kind: distinct asks, a stray no longer assigned, an item whose wait is said,
    and a time limit past while its box check is red, which stays."""
    led = clean(pol)
    for n, pr in enumerate(("wexby/api#1", "wexby/api#2")):
        ask(led, "WX-1", n, f"Merging {pr} waits for the owner's `go`.", merges=pr)
    item_under_host_work(pol, led, {"waiting_on": "closed WX-30: the 0.1.0 publish"})
    apply(pol, led, "issue.created", NOW - timedelta(hours=5), "WX-2", status="todo", impact="D")
    apply(pol, led, "issue.status", NOW - timedelta(hours=3), "WX-2", AGENT, **{"from": "todo", "to": "in_review"})
    assert kinds(pol, led) == ["late"]


def test_every_row_of_selection_yml_takes_the_same_end():
    found = []

    def walk(node):
        if isinstance(node, dict):
            if "when" in (node.get("properties") or {}):
                found.append(node["properties"].get("until", {}).get("pattern"))
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)
    walk(schema.schema("selection.yml"))
    assert len(found) == 23 and set(found) == {ends.PATTERN}


# --- a slot whose change waits for its box check (STK-4887) ----------------------------------------------------------
CHANGES = ["look", "go", "box", "pending"]          # the operating team's `waits_on_no_agent.changes` (STK-5012)


def _slots_with(pol, led, changes=CHANGES) -> list | None:
    """`_slots` under selection.yml `params.waits_on_no_agent.changes`: the merge check's waits that are no agent's."""
    pol.selection = {"params": {"slot_limit_h": 6, "waits_on_no_agent": {"changes": changes}}}
    found = {f.kind: f for f in health.check(pol, led, NOW, NOW - timedelta(hours=24))}
    return found["slots"].data["slots"] if "slots" in found else None


def test_a_slot_whose_change_waits_for_its_box_check_at_its_head_is_not_named(pol):
    """STK-4865 (2026-12-04): built, its change passed by the Conductor, its box check asked again at the head with no
    verdict yet, and the request still named as holding its slot idle. A box check that waits is no agent's; one at an
    older head, or one that failed, is. Since STK-5012 the rules say which waits are no agent's (`changes`), as the
    slot count reads them: without `box` there, the box check waits on an agent's run like any other."""
    led = SQLiteLedger()
    _slot(led)
    judged = {"sha": "c" * 40, "conclusion": "pending", "why": "box", "since": (NOW - timedelta(hours=1)).isoformat(),
              "box": {"asked": True, "verify": "bash tools/check.sh", "shots": None, "verdict": None}}
    change = Row(id="git:wexby/api#42", kind="land", state="open", opened=NOW - timedelta(hours=2), updated=NOW,
                 refs=["board:WX-31"], data={"issue": "WX-31", "repo": "wexby/api", "head_sha": "c" * 40,
                                              "judged": judged})
    led.put(change)
    assert _slots_with(pol, led) is None
    assert health._named_wait(led.get("board:WX-31"), [], pol, led, NOW.date().isoformat()) == \
        "its change waits, no agent's: wexby/api#42 on `box`"
    assert [s["row"] for s in _slots(pol, led)] == ["board:WX-30"]            # no `changes` key: an agent's
    change.data["head_sha"] = "d" * 40                     # a new head, not judged yet: an agent's
    led.put(change)
    assert [s["row"] for s in _slots_with(pol, led)] == ["board:WX-30"]
    change.data["head_sha"], judged["conclusion"] = "c" * 40, "failure"     # failed: an agent's to fix
    led.put(change)
    assert [s["row"] for s in _slots_with(pol, led)] == ["board:WX-30"]
    assert selection.change_wait("WX-31", pol, led, NOW.date().isoformat()) is None   # the slot count reads it so too


def test_a_slot_whose_passed_change_waits_for_its_required_checks_is_not_named_and_holds_no_slot(pol):
    """STK-5012, K44 (STK-4776, 4745, 4795, 4609): a change that passed its merge check and waits for required CI
    (the forge's `pending`, core.integrator `_wait`) was named by `slots`: the finding's own list of a change's waits
    had a box check but no running checks. It reads core.selection `change_wait` now, so it names every wait the rules
    name, and the slot count gives that slot up (A6, `lineage_wait`). A look still needs its ask open."""
    led = SQLiteLedger()
    _slot(led)
    judged = {"sha": "c" * 40, "conclusion": "success", "why": "passed", "since": (NOW - timedelta(hours=1)).isoformat(),
              "waits": {"why": "pending", "since": (NOW - timedelta(minutes=30)).isoformat()}}
    led.put(Row(id="git:wexby/api#42", kind="land", state="open", opened=NOW - timedelta(hours=2), updated=NOW,
                refs=["board:WX-31"], data={"issue": "WX-31", "repo": "wexby/api", "head_sha": "c" * 40,
                                             "judged": judged}))
    today = NOW.date().isoformat()
    assert [s["row"] for s in _slots(pol, led)] == ["board:WX-30"]            # without the key: as before
    assert _slots_with(pol, led) is None
    assert health._named_wait(led.get("board:WX-31"), [], pol, led, today) == \
        "its change waits, no agent's: wexby/api#42 on `pending`"
    assert selection.lineage_wait("WX-30", NOW, pol, led) == \
        "every sub-issue waits: WX-31 (its change waits, no agent's: wexby/api#42 on `pending`)"
    change = led.get("git:wexby/api#42")
    change.data["judged"] = {**judged, "why": "look", "waits": {}}          # a look with no ask: the builder's to ask
    led.put(change)
    assert health._named_wait(led.get("board:WX-31"), [], pol, led, today) is None
    assert [s["row"] for s in _slots_with(pol, led)] == ["board:WX-30"]


def test_finished_work_held_only_by_its_quiet_time_or_an_open_ask_is_not_named(pol):
    """STK-4766: STK-4737 named STK-4531 and STK-4417 as finished work still open for hours. Read back on the ledger, each
    was held by an open ask on it (STK-4651, STK-4663, STK-4695) beside its quiet time, and the ask let it through: an
    ask is in its person's Inbox already, and its own limits remind them. Its quiet time alone named nothing before;
    an open change of it is still named."""
    led = SQLiteLedger()
    led.put(Row(id="board:WX-30", kind="request", state="in_progress", opened=NOW - timedelta(hours=9),
                updated=NOW - timedelta(hours=1), data={"route": {"kind": "request", "start": "alone"},
                                                        "plan": [{"key": "WX-31", "role": "Lander", "order": 1}]}))
    led.put(Row(id="board:WX-31", kind="request", state="done", opened=NOW - timedelta(hours=8),
                updated=NOW - timedelta(minutes=10), closed=NOW - timedelta(minutes=10), outcome="done",
                data={"parent": "WX-30"}))
    led.put(Row(id="git:wexby/api#41", kind="land", state="merged", opened=NOW - timedelta(hours=6),
                updated=NOW - timedelta(minutes=20), closed=NOW - timedelta(minutes=20), refs=["board:WX-31"],
                data={"issue": "WX-31", "repo": "wexby/api"}))
    assert health._finished_open(pol, led, NOW) is None                         # its quiet time alone
    ask(led, "WX-30", 1, "Close it as done?", hours_ago=0.1)
    assert health._finished_open(pol, led, NOW) is None                         # STK-4531: an ask and its quiet time
    assert health._finished_open(pol, led, NOW + timedelta(hours=3)) is None    # STK-4417: the ask alone
    led.put(Row(id="git:wexby/api#42", kind="land", state="open", opened=NOW - timedelta(hours=1),
                updated=NOW - timedelta(hours=1), refs=["board:WX-30"], data={"issue": "WX-30", "repo": "wexby/api"}))
    found = health._finished_open(pol, led, NOW + timedelta(hours=3))
    assert found.units == ["board:WX-30"] and found.data["held"][0]["holds"] == ["wexby/api#42 is open", "an ask on it is open"]
