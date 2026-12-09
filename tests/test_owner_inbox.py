"""The owner is assigned asks only (STK-3435): a step is filed unassigned and is a row of its person's Inbox, the keeper
takes from the owner what is neither an ask issue nor theirs by their own choice, and the Inbox's Needs you (STK-697's
text, cli/waiting.py) leaves off what the control plane's bucket() left off (cp/steps/needs_you.py:421-470 at
ec376dc5), listing an issue with an open ask once, as the ask. Through `watch.run_once` on test_intake.py's board in
memory, given the assignments a board holds, on the default pack with a `hosts` block and a `standing` row: no test
touches the network or the host."""
from __future__ import annotations

import re
from datetime import timedelta
from pathlib import Path

import pytest

from mandately.cli import inbox, waiting
from mandately.core import closing, inboxes, policy, watch
from mandately.core.reactions import hostasks
from mandately.core.events import Actor
from mandately.core.ledger import SQLiteLedger
from test_hostasks import HOST_MD, HOSTS, asks_on
from test_intake import AGENT, ANN, T0, ev, filed, mins
from test_intake import Board as EventBoard
from test_intake import rules as intake_rules

CONTROL = "STK-151"
MANDATELY = Actor("mandately", "Mandately", "bot")


def rules(tmp_path: Path, ask: str | None = None) -> policy.PolicySet:
    intake_rules(tmp_path, "default")
    d = tmp_path / ".mandately-default"
    (d / "lifecycle.yml").write_text((d / "lifecycle.yml").read_text() + HOSTS
                                     + (f"  ask: {ask}\n" if ask else ""))
    (d / "classes.yml").write_text((d / "classes.yml").read_text() + "\nstanding:\n  - {issue: STK-79, class: E}\n")
    return policy.load(d)


class Board(EventBoard):
    """test_intake's board (its events in `held`), with who each issue is assigned to (`assigned`) and who made each
    assignment (an agent, unless `by` names a person), as the Inbox keeper reads and writes them; an unassignment is an
    event the next pass reads, as Multica's timeline gives it."""
    capabilities = EventBoard.capabilities | frozenset({"inbox"})

    def __init__(self, events, assigned: dict[str, str] | None = None, by: dict[str, str] | None = None) -> None:
        super().__init__(list(events))
        self.assigned, self.by, self.taken, self.at = dict(assigned or {}), dict(by or {}), [], mins(0)

    def unassign(self, ref, person, own=True):
        if self.assigned.get(ref) != person or (not own and self.by.get(ref) == person):
            return False
        del self.assigned[ref]
        self.taken.append(ref)
        self.held.append(ev("issue.assigned", (self.at - T0).total_seconds() / 60 + 0.5, ref, f"unassign-{ref}",
                            MANDATELY, assignee=None, assignee_type=None))
        return True

    def unsubscribe(self, ref, person):
        return False


def board(events, assigned=None, by=None) -> Board:
    return Board(events, assigned, by)


def a_pass(pol, led, b: Board, n: float, first: bool = False) -> watch.PassResult:
    b.at = mins(n)
    return watch.run_once(pol, led, b, start=T0 - timedelta(minutes=5) if first else None, now=mins(n),
                          inbox=inboxes.Keep({}, lambda person: {}), control_issue=CONTROL)


def mine(ref: str, n: float, line: str = "Ready to release (impact C)", **marks):
    """An issue filed and assigned to Ann by an agent (`assignee` on its filing, as the board sends it)."""
    return filed(ref, n, f"f-{ref}", line, who=AGENT, assignee=ANN, assignee_type="person", **marks)


def step(ref: str, n: float, request: str = "STK-3435", **more):
    return ev("step.opened", n, ref, f"s-{ref}", AGENT, step_id=ref, request=request, person=ANN, title=f"Step {ref}",
              what=f"Do the thing for {ref}.", command=None, expected=None, reply="done", filed_by=AGENT.id, **more)


def needs(pol, led, n: float, person: str = ANN) -> list[tuple[str, str]]:
    """(kind, issue) of each item on the person's Needs you, in its order."""
    found = inbox.data(pol, led, person=person, control_issue=CONTROL, now=mins(n))
    return [(i["kind"], i["issue"]) for i in found["now"]]


def issues(pol, led, n: float) -> list[str]:
    return sorted(i for _, i in needs(pol, led, n))


# --- 1. a step is filed unassigned, and is one row --------------------------------------------------------------------
def test_a_filed_step_is_unassigned_and_is_one_needs_you_row(tmp_path):
    pol, led = rules(tmp_path), SQLiteLedger()
    b = board([filed("STK-3435", 0, "f-0", "Ready to release (impact C)"), ev("issue.comment", 1, "STK-3435", "r",
                                                                            text="release"), step("STK-3500", 2)])
    res = a_pass(pol, led, b, 3, first=True)                # filed with nobody assigned: nothing to take
    assert res.inboxes.unheld == [] and b.taken == []
    assert needs(pol, led, 3) == [("step", "STK-3500")]
    assert led.get("board:STK-3500").data["inbox_kept"] == "step"       # read once, never again


# --- 2 and 3. host work and the keeper --------------------------------------------------------------------------------
def test_host_work_an_agent_assigned_to_the_owner_is_unassigned_once_and_is_one_row(tmp_path):
    """STK-3130's shape: host-session work an agent filed assigned to the owner."""
    pol, led = rules(tmp_path), SQLiteLedger()
    b = board([mine("STK-3130", 0, metadata=HOST_MD)], assigned={"STK-3130": ANN})
    res = a_pass(pol, led, b, 1, first=True)
    assert res.inboxes.unheld == ["STK-3130: ann@wexby.example"] and b.assigned == {}
    said = [t for t in led.transitions("board:STK-3130") if t.rule == inboxes.UNASSIGNED]
    assert [t.reason for t in said] == ["Unassigned ann@wexby.example from STK-3130: it is neither an ask nor a step, "
                                        "and the owner's board Inbox holds asks only. It stays on their Inbox in the "
                                        "stack."]
    again = a_pass(pol, led, b, 2)                          # the board's unassignment is read: nothing more to do
    assert again.inboxes.unheld == [] and led.get("board:STK-3130").data["assignee"] is None
    assert needs(pol, led, 2) == [("host", "STK-3130")]


def test_host_work_released_work_waits_on_is_one_ask_once_it_is_nobodys(tmp_path):
    pol, led = rules(tmp_path, ask="blocking"), SQLiteLedger()
    b = board([filed("STK-1", 0, "a1", "Ready to release (impact C)"), ev("issue.comment", 1, "STK-1", "a2",
                                                                         text="release"),
               mine("STK-2", 2, parent="STK-1", metadata=HOST_MD)], assigned={"STK-2": ANN})
    a_pass(pol, led, b, 3, first=True)                      # held by a person: no ask; the keeper takes it from her
    assert asks_on(b, "STK-2") == [] and b.taken == ["STK-2"]
    a_pass(pol, led, b, 4)
    assert len(asks_on(b, "STK-2")) == 1 and any(t.rule == hostasks.RULE for t in led.transitions("board:STK-2"))
    assert needs(pol, led, 4) == [("go", "STK-2")]          # listed once, as the ask


def test_an_issue_the_owner_assigned_themselves_and_an_ask_issue_stay_theirs(tmp_path):
    pol, led = rules(tmp_path), SQLiteLedger()
    b = board([mine("STK-31", 0), mine("STK-32", 1, metadata={"ledger_kind": "ask"})],
              assigned={"STK-31": ANN, "STK-32": ANN}, by={"STK-31": ANN})
    res = a_pass(pol, led, b, 2, first=True)
    assert res.inboxes.unheld == [] and b.assigned == {"STK-31": ANN, "STK-32": ANN}
    assert a_pass(pol, led, b, 3).inboxes.unheld == []     # tried once for this assignment
    assert [i for _, i in needs(pol, led, 3)] == ["STK-31", "STK-32"]     # each once
    assert ("ask_issue", "STK-32") in needs(pol, led, 3)


def test_a_step_filed_assigned_before_is_taken_from_the_owner_and_stays_a_row(tmp_path):
    pol, led = rules(tmp_path), SQLiteLedger()
    b = board([step("STK-3218", 0)], assigned={"STK-3218": ANN})
    res = a_pass(pol, led, b, 1, first=True)
    assert res.inboxes.unheld == ["STK-3218: ann@wexby.example"] and b.assigned == {}
    assert needs(pol, led, 2) == [("step", "STK-3218")]


def waits(ref: str, n: float, eid: str, words: str, **md):
    """Filed as the operating team files a wait: its `waiting_on` mark, which routes it (STK-3280), and its first line."""
    return filed(ref, n, eid, f"Waits on: {words}", metadata={**md, "waiting_on": words})


def parks(ref: str, n: float, eid: str, why: str):
    """Filed parked: its `parked` mark, which routes it (STK-3280), and its first line."""
    return filed(ref, n, eid, f"Parked: {why}", metadata={"parked": why})


# --- 4. what Needs you leaves off, one rule each ----------------------------------------------------------------------
@pytest.mark.parametrize("events, held, by, off", [
    ([mine("STK-79", 0)], {"STK-79": ANN}, {"STK-79": ANN}, "STK-79"),                 # a classes.yml standing row
    ([mine(CONTROL, 0)], {CONTROL: ANN}, {CONTROL: ANN}, CONTROL),                     # the control issue
    ([filed("STK-3384", 0, "f1"), filed("STK-3383", 1, "f2", metadata={"after": "STK-3384"})], {}, {},
     "STK-3383"),                                                                       # after an open issue
    ([parks("STK-180", 0, "f1", "until the trial ends")], {}, {}, "STK-180"),            # parked, its line beside
    ([filed("STK-2207", 0, "f1", metadata={"parked": "until Q1"})], {}, {}, "STK-2207"),  # parked by its mark
    ([waits("STK-2622", 0, "f1", "bo@wexby.example for the copy")], {}, {}, "STK-2622"),  # someone else
    ([waits("STK-809", 0, "f1", "2026-12-01")], {}, {}, "STK-809"),                      # a day to come
    ([filed("STK-2312", 0, "f1", start_date="2026-12-01")], {}, {}, "STK-2312"),       # its start date
    ([filed("STK-3384", 0, "f1"), mine("STK-3420", 1, parent="STK-3384", metadata={"ledger_kind": "ask"})],
     {"STK-3420": ANN}, {}, "STK-3384"),                                               # its ask child is open
], ids=["standing", "control", "after", "parked", "parked-mark", "waits-on-another", "waits-on-a-day",
        "start-date", "ask-child"])
def test_needs_you_leaves_off_what_the_control_planes_bucket_left_off(tmp_path, events, held, by, off):
    pol, led = rules(tmp_path), SQLiteLedger()
    a_pass(pol, led, board(events, held, by), 2, first=True)
    assert off not in issues(pol, led, 2)
    assert len(issues(pol, led, 2)) == len(set(issues(pol, led, 2)))          # each issue once


def test_work_after_an_issue_is_back_once_that_closes_and_a_wait_on_the_owner_is_theirs(tmp_path):
    pol, led = rules(tmp_path), SQLiteLedger()
    b = board([filed("STK-3384", 0, "f1"), filed("STK-3383", 1, "f2", metadata={"after": "STK-3384"}),
               waits("STK-2626", 2, "f3", "ann@wexby.example for the price")])
    a_pass(pol, led, b, 3, first=True)
    assert issues(pol, led, 3) == ["STK-2626", "STK-3384"]
    b.held.append(ev("issue.status", 4, "STK-3384", "c1", **{"from": "todo", "to": "cancelled"}))
    a_pass(pol, led, b, 5)
    assert issues(pol, led, 5) == ["STK-2626", "STK-3383"]


def test_host_work_after_an_open_issue_stays_one_row_and_parked_or_waiting_host_work_is_left_off(tmp_path):
    """The control plane's bucket() listed host-session work (`host_queued`, cp/steps/needs_you.py:433-436 at ec376dc5)
    before its `after` rule (:443); parked or waiting host work had left `host_queued` and fell to :445 and :449."""
    pol, led = rules(tmp_path), SQLiteLedger()
    b = board([filed("STK-3384", 0, "f1"), filed("STK-3130", 1, "f2", metadata={**HOST_MD, "after": "STK-3384"}),
               filed("STK-3131", 2, "f3", metadata={**HOST_MD, "after": "STK-3384", "parked": "until Q1"}),
               waits("STK-3132", 3, "f4", "bo@wexby.example for the key", **HOST_MD)])
    a_pass(pol, led, b, 4, first=True)
    host = [i for i in needs(pol, led, 4) if i[1] != "STK-3384"]
    assert host == [("host", "STK-3130")]                   # one row, and the parked and waiting ones stay off


def test_released_host_work_after_an_open_issue_is_one_needs_you_row_and_no_settles_row(tmp_path):
    """Released host-session work `after` an open issue still needs a session: one Needs-you row (core.needs_you `hosts`)
    and no Settles row saying it starts on its own, as the control plane's bucket() gave it one `you` row (`host_queued`,
    cp/steps/needs_you.py:433-436 at ec376dc5) and had no Settles list (STK-3502)."""
    pol, led = rules(tmp_path), SQLiteLedger()
    b = board([filed("STK-3384", 0, "f1"), filed("STK-3130", 1, "f2", metadata={**HOST_MD, "after": "STK-3384"}),
               ev("issue.comment", 2, "STK-3130", "r", text="release")])
    a_pass(pol, led, b, 3, first=True)
    found = inbox.data(pol, led, person=ANN, control_issue=CONTROL, now=mins(3))
    assert [(i["kind"], i["issue"]) for i in found["now"] if i["issue"] == "STK-3130"] == [("host", "STK-3130")]
    assert [i["issue"] for i in found["settles"]] == []


def test_mandatelys_own_ask_on_its_ask_issue_is_listed_once(tmp_path):
    """An ask Mandately posted on its own ask issue (core.asks `on_child`): the ask is the item, never its issue too,
    nor the release of the work it is about."""
    from mandately.core import asks
    pol, led = rules(tmp_path), SQLiteLedger()
    a_pass(pol, led, board([filed("STK-3416", 0, "f1"), mine("STK-3421", 1, parent="STK-3416",
                                                              metadata={"ledger_kind": "ask"})], {"STK-3421": ANN}),
           2, first=True)
    row = asks.opened(asks.Ask(ref="STK-3416", needs="release", who=[ANN], what="STK-3416 waits for your release.",
                               why="Its class needs a person's release.", options=[("release", "work starts")],
                               recommended="release", if_no_answer="it waits."),
                      ev("issue.created", 1, "STK-3416", "x"), "classes.yml: C.start", "c-1", mins(1), led)
    row.data["child"] = "STK-3421"
    led.put(row)
    assert [i["id"] for i in inbox.data(pol, led, person=ANN, control_issue=CONTROL, now=mins(3))["now"]] == [row.id]


# --- the owner's board on 13 November 2026 ----------------------------------------------------------------------------
ASKS = ("STK-3427", "STK-3428", "STK-3429")
STEPS = ("STK-3218", "STK-3226", "STK-3323", "STK-3324", "STK-3349", "STK-3367", "STK-3394", "STK-3407", "STK-3415",
         "STK-3310")
PAIRS = (("STK-3384", "STK-3420"), ("STK-3416", "STK-3421"), ("STK-3338", "STK-3425"))


def today():
    """Today's 15 issues assigned to the owner (3 asks, 10 steps, the host item STK-3130) and the issues the control
    plane left off Needs you, as STK-3435 names them."""
    events = [filed("STK-3435", 0, "f-req")]
    events += [mine(k, 1, parent="STK-3435", metadata={"ledger_kind": "ask"}) for k in ASKS]
    events += [step(k, 2) for k in STEPS]
    events += [mine("STK-3130", 3, metadata=HOST_MD), mine(CONTROL, 3), filed("STK-79", 3, "f-79")]
    events += [filed("STK-3383", 4, "f-3383", metadata={"after": "STK-3384"})]
    events += [parks(k, 4, f"f-{k}", "until the trial report") for k in ("STK-180", "STK-2207", "STK-2432")]
    events += [waits(k, 4, f"f-{k}", words) for k, words in (
        ("STK-2622", "bo@wexby.example: the trial's terms"),
        ("STK-2626", "the trial team: their first week"), ("STK-3207", "2026-11-20"),
        ("STK-3237", "STK-3042's cutover"), ("STK-809", "2026-12-01"),
        ("STK-2312", "bo@wexby.example"))]
    for parent, child in PAIRS:
        events += [filed(parent, 5, f"f-{parent}"),
                   mine(child, 6, parent=parent, metadata={"ledger_kind": "ask"})]
    held = {k: ANN for k in (*ASKS, *STEPS, "STK-3130", CONTROL, *(c for _, c in PAIRS))}
    return events, held, {CONTROL: ANN}


def test_mand_inbox_on_todays_board_shows_only_the_owners_asks_and_their_real_rows(tmp_path):
    pol, led = rules(tmp_path), SQLiteLedger()
    events, held, by = today()
    b = board(events, held, by)
    res = a_pass(pol, led, b, 10, first=True)
    assert sorted(res.inboxes.unheld) == sorted(f"{k}: {ANN}" for k in (*STEPS, "STK-3130"))     # the 11
    assert b.assigned == {k: ANN for k in (*ASKS, CONTROL, *(c for _, c in PAIRS))}  # asks, and the one she took herself
    a_pass(pol, led, b, 11)
    text = waiting.text(inbox.data(pol, led, person=ANN, control_issue=CONTROL, now=mins(11)), pol)
    rows = re.findall(r"^\| ([A-Z][\w -]*?) \| (STK-\d+) \|", text, re.M)
    asked = [*ASKS, *(c for _, c in PAIRS)]
    assert sorted(i for _, i in rows) == sorted([*asked, *STEPS, "STK-3130"])
    assert {i: m for m, i in rows} == {**{k: "Answer" for k in asked}, **{k: "Hand-work" for k in STEPS},
                                       "STK-3130": "Host session"}      # an ask issue is answered (STK-3326)
    assert text.startswith(f"**Needs you {len(asked) + len(STEPS) + 1}** ·")
    assert not {i for _, i in rows} & {"STK-3435", CONTROL, "STK-79", "STK-3383", "STK-180", "STK-2207", "STK-2432",
                                       "STK-2622", "STK-2626", "STK-3207", "STK-3237", "STK-809", "STK-2312",
                                       *(p for p, _ in PAIRS)}


def test_dispatch_never_gives_a_step_to_an_agent_though_nobody_holds_it(tmp_path):
    """A step is a person's (kind `step`), so dispatch and admission, which read requests and their items, skip it
    unassigned as it is: its released request goes to its planner, the step to nobody."""
    from mandately.core import dispatch
    from mandately.core import roles as core_roles
    register = core_roles.pack()

    class Assigning(Board):
        capabilities = Board.capabilities | frozenset({"runs"})
        def __init__(self, events):
            super().__init__(events)
            self.given = []

        def people(self):
            return [*super().people(), *(Actor(f"multica-agent:{r.agent.lower()}", r.agent, "agent")
                                         for r in register if r.agent)]

        def assign(self, ref, agent):
            self.given.append(ref)

    pol, led = rules(tmp_path), SQLiteLedger()
    b = Assigning([filed("STK-3435", 0, "f-0"), ev("issue.comment", 1, "STK-3435", "r", text="release"),
                   step("STK-3500", 2)])
    a_pass(pol, led, b, 3, first=True)                      # the pass's dispatch: the request to its planner
    dispatch.run(b, pol, led, register, mins(4))
    assert led.get("board:STK-3500").kind == "step" and b.given == ["STK-3435"]     # the step to nobody


WAITS_MD = {"ledger_kind": "ask", "waiting_on": ANN, "host_session": "false"}
WAITS_LINE = "Waits on: Ann. The ask on STK-3416 is the comment below: reply here or on STK-3416."


@pytest.mark.parametrize("second", [False, True])
def test_an_ask_issue_filed_with_who_it_waits_on_is_listed_as_it_was_without(tmp_path, second):
    """An ask issue filed as the control plane filed it (lifecycle.yml `asks.extra`: `waiting_on` the person, and a
    description that starts `Waits on: <name>`, core.asks `on_child`) is listed as one filed with its mark alone: the
    wait its own marks name is never a row of its own, with an ask row on the ledger (STK-3421) or without (STK-3422)."""
    from mandately.core import asks

    def listed(line, md, d):
        d.mkdir()
        pol, led = rules(d), SQLiteLedger()
        events = [filed("STK-3416", 0, "f1"), mine("STK-3421", 1, line, parent="STK-3416", metadata=md)]
        events += [mine("STK-3422", 1, line, parent="STK-3416", metadata=md)] if second else []
        a_pass(pol, led, board(events, {"STK-3421": ANN, "STK-3422": ANN}), 2, first=True)
        row = asks.opened(asks.Ask(ref="STK-3416", needs="release", who=[ANN], what="STK-3416 waits for your release.",
                                   why="Its class needs a person's release.", options=[("release", "work starts")],
                                   recommended="release", if_no_answer="it waits."),
                          ev("issue.created", 1, "STK-3416", "x"), "classes.yml: C.start", "c-1", mins(1), led)
        row.data["child"] = "STK-3421"
        led.put(row)
        return [(i["kind"], i["issue"]) for i in inbox.data(pol, led, person=ANN, control_issue=CONTROL,
                                                           now=mins(3))["now"]]
    plain = listed("Ready to release (impact C)", {"ledger_kind": "ask"}, tmp_path / "plain")
    assert listed(WAITS_LINE, WAITS_MD, tmp_path / "marked") == plain
    assert ("waits", "STK-3421") not in plain and len(plain) == (2 if second else 1)


# --- a step whose work closed, and an ask issue nobody is asked on (22 November 2026) ----------------------------------
STATUSES = [{"key": "todo", "name": "Todo", "category": "unstarted"},
            {"key": "done", "name": "Done", "category": "completed"},
            {"key": "cancelled", "name": "Cancelled", "category": "cancelled"}]


class Closing(Board):
    """The board above, which also closes issues (`issues`): a step it closes is its own `step.closed` the next pass
    reads, its result by the status it moved to, as Multica gives it; `shut` holds the issues it holds closed already."""
    capabilities = Board.capabilities | frozenset({"issues"})

    def __init__(self, events, shut=()) -> None:
        super().__init__(events)
        self.shut, self.moved = set(shut), []

    def statuses(self):
        return STATUSES

    def close_issue(self, ref, status=None):
        if ref in self.shut:
            return False
        self.shut.add(ref)
        self.moved.append((ref, status))
        self.held.append(ev("step.closed", (self.at - T0).total_seconds() / 60 + 0.5, ref, f"close-{ref}", MANDATELY,
                            step_id=ref, result="cancelled" if status == "cancelled" else "ok"))
        return True


def closes(ref: str, n: float, to: str = "done"):
    return ev("issue.status", n, ref, f"c-{ref}", **{"from": "in_review", "to": to})


def steps_listed(pol, led, n: float) -> list[str]:
    return [i for k, i in needs(pol, led, n) if k == "step"]


def test_a_step_is_cancelled_once_the_work_it_is_for_closed_and_one_filed_for_closed_work_stays(tmp_path):
    """STK-3960 was filed a minute after its request STK-3938 closed, for train STK-3935 (`blocks`). The train was
    replaced at 17:30Z on 20 November 2026, and the step stayed open on the owner's Needs you until a person cancelled it
    two days later. What it blocks decides, never its request (which had closed before it was filed). The control plane answered an ask on a row the board closed and closed its child on the board
    (cp/intake.py:2161-2171 `close_asks`, :2543-2549, cp/asks.py:250-263 `close_child`): here the step is cancelled on
    the board with a note, once. STK-3986, filed for STK-3926 after STK-3926 was done, is for that closed work and
    stays."""
    pol, led = rules(tmp_path), SQLiteLedger()
    b = Closing([filed("STK-3935", 0, "f-train"), filed("STK-3938", 0, "f-req"), filed("STK-3926", 0, "f-done"),
                 closes("STK-3938", 1), closes("STK-3926", 1),
                 step("STK-3960", 2, "STK-3938", blocks="STK-3935"), step("STK-3986", 2, "STK-3926")])
    a_pass(pol, led, b, 3, first=True)
    assert steps_listed(pol, led, 3) == ["STK-3960", "STK-3986"] and b.moved == []     # the train is still open
    b.held.append(closes("STK-3935", 4, "cancelled"))
    a_pass(pol, led, b, 5)
    assert b.moved == [("STK-3960", "cancelled")] and steps_listed(pol, led, 5) == ["STK-3986"]
    row = led.get("board:STK-3960")
    assert (row.state, row.data["result"]) == ("cancelled", "cancelled")
    assert [t.reason for t in led.transitions("board:STK-3960") if t.rule == closing.STEP] == [
        "STK-3935 closed after it was filed: nothing waits on it now. Cancelled on the board."]
    assert [text for ref, text, _ in b.posted if ref == "STK-3960"] == [
        "Cancelled: STK-3935 closed after this step was filed, so nothing waits on it now."]
    a_pass(pol, led, b, 6)                                  # the board's own close is read: nothing moves twice
    assert b.moved == [("STK-3960", "cancelled")] and steps_listed(pol, led, 6) == ["STK-3986"]
    assert len([p for p in b.posted if p[0] == "STK-3960"]) == 1


def test_stk_4187_a_step_its_person_closed_is_closed_on_the_board_once(tmp_path):
    """STK-4187 closed on the ledger at 18:16:40Z on 24 November 2026, on its person's reply word, and stayed `todo` on
    the board, as four closed steps before it had (STK-4154, STK-4121, STK-4101, STK-4048), until a session moved them.
    The control plane closed an answered ask's child (cp/asks.py:250-263 `close_child`): here done, or cancelled for one
    its person cancelled, once; one the board holds closed already is recorded so, and one closed over a day ago stays."""
    pol, led = rules(tmp_path), SQLiteLedger()
    ann = Actor(ANN, "Ann", "person")
    b = Closing([step("STK-4187", 1), step("STK-4188", 1), step("STK-4189", 1), step("STK-4101", 1)],
                shut={"STK-4189"})
    a_pass(pol, led, b, 2, first=True)
    assert b.moved == []                                    # nothing closed yet: nothing moves
    b.held += [ev("step.closed", 3, "STK-4187", "r-4187", ann, step_id="STK-4187", result="ok"),
               ev("step.closed", 3, "STK-4188", "r-4188", ann, step_id="STK-4188", result="cancelled"),
               ev("step.closed", 3, "STK-4189", "r-4189", ann, step_id="STK-4189", result="ok")]
    a_pass(pol, led, b, 4)
    assert b.moved == [("STK-4187", None), ("STK-4188", "cancelled")]
    assert [t.reason for t in led.transitions("board:STK-4189") if t.rule == closing.STEP_DONE] == [
        "Its person closed this step: the board holds it closed already."]
    b.shut.discard("STK-4187")                              # a person moves it back: it stays where they put it
    a_pass(pol, led, b, 5)
    assert b.moved == [("STK-4187", None), ("STK-4188", "cancelled")]
    assert [len([t for t in led.transitions(f"board:{r}") if t.rule == closing.STEP_DONE])
            for r in ("STK-4187", "STK-4188", "STK-4189")] == [1, 1, 1]
    b.held.append(ev("step.closed", 6, "STK-4101", "r-4101", ann, step_id="STK-4101", result="ok"))
    a_pass(pol, led, b, 6 + 24 * 60 + 1)                    # read a day late: the board keeps it as it is
    assert ("STK-4101", None) not in b.moved


def test_a_step_the_board_holds_closed_is_recorded_closed_with_no_write_once_what_it_blocks_closed(tmp_path):
    """A step the board closed already (STK-3407 was marked a duplicate on 15 November 2026, a cancel the ledger never
    read until the adapter's `_step_events` read `duplicate_marked`) is recorded closed once the issue it blocks
    closed, with no write and no note."""
    pol, led = rules(tmp_path), SQLiteLedger()
    b = Closing([filed("STK-3303", 0, "f-req"), filed("STK-3613", 0, "f-blk"),
                 step("STK-3407", 1, "STK-3303", blocks="STK-3613")], shut={"STK-3407"})
    a_pass(pol, led, b, 2, first=True)
    assert steps_listed(pol, led, 2) == ["STK-3407"]
    b.held.append(closes("STK-3613", 3))
    a_pass(pol, led, b, 4)
    assert b.moved == [] and steps_listed(pol, led, 4) == [] and led.get("board:STK-3407").state == "cancelled"
    assert [t.reason for t in led.transitions("board:STK-3407") if t.rule == closing.STEP] == [
        "STK-3613 closed after it was filed: nothing waits on it now. The board holds it closed already."]
    assert [p for p in b.posted if p[0] == "STK-3407"] == []


def test_a_step_due_after_its_request_ships_stays_open_when_that_request_closes(tmp_path):
    """STK-3654 ("After the compiler deploy with STK-3531: on a phone, open a new build ..."), STK-3534 and STK-3568 were
    open on 22 November 2026, each blocking nothing, under a request about to close at its ship: that close is when such
    a step comes due, so it is never a reason to cancel one. It waits for its person."""
    pol, led = rules(tmp_path), SQLiteLedger()
    b = Closing([filed("STK-3531", 0, "f-req"), step("STK-3654", 1, "STK-3531")])
    a_pass(pol, led, b, 2, first=True)
    b.held.append(closes("STK-3531", 3))
    a_pass(pol, led, b, 4)
    a_pass(pol, led, b, 5)
    assert b.moved == [] and steps_listed(pol, led, 5) == ["STK-3654"]
    assert led.get("board:STK-3654").closed is None


def test_a_trains_issue_with_no_ask_open_is_no_row_and_its_ship_ask_is_one(tmp_path):
    """STK-3995: a train's issue is filed unassigned and marked as an ask issue for the person its `ship` ask would go
    to (core.shipper `_file_ticket`: `ledger_kind: ask`, and `waiting_on` them from lifecycle.yml `asks.extra`). While
    its release candidate was red nobody was asked, yet it was an Answer row on the owner's Needs you (an ask issue "to
    nobody for an owner"), and its `waiting_on` would have made it a Hand-work row. The control plane listed an ask
    issue assigned to a person (cp/steps/needs_you.py:427 `people.assigned`). Once its `ship` ask is posted there and
    the issue given to the owner, as STK-3994's was on 21 November 2026, it is one row: the ask."""
    from mandately.core import asks
    pol, led = rules(tmp_path), SQLiteLedger()
    train = {"ledger_kind": "ask", "waiting_on": ANN, "host_session": "false", "train_members": "STK-3796"}
    b = board([filed("STK-3995", 0, "f-train", "Train 2026-11-21 app: STK-3796", metadata=train)])
    a_pass(pol, led, b, 1, first=True)
    assert needs(pol, led, 1) == []
    asks.opened(asks.Ask(ref="STK-3995", needs="ship", who=[ANN], what="The app train waits for your ship.",
                         why="Its release candidate passed.", options=[("ship", "it deploys")], recommended="ship",
                         if_no_answer="it waits."),
                ev("issue.created", 2, "STK-3995", "x"), "ship.yml: candidate", "ship-1", mins(2), led)
    b.held.append(ev("issue.assigned", 2.5, "STK-3995", "a-train", MANDATELY, assignee=ANN, assignee_type="person"))
    a_pass(pol, led, b, 3)
    assert needs(pol, led, 3) == [("ship", "STK-3995")]
