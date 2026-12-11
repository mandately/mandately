"""Cracks: open work no rule will move (STK-3306), as core.cracks reads them and the owner's Inbox text lists them
(cli/waiting), one test per case: a released item under a parent that never gets a plan; released work dispatch gives to
no agent, in dispatch's own words, while a hold, a pause or a full agent is a wait; and an agent's wait past its time
limit, while a person's is not, nor one with a moving sub-issue. Ported from the control plane's cp/steps/needs_you.py
(its buckets' `crack`)."""
from __future__ import annotations

from datetime import timedelta

from mandately.cli import waiting
from mandately.core import control, cracks, health, roles
from mandately.core.events import Actor
from mandately.core.ledger import Row, SQLiteLedger, Transition
from test_inbox import issue, now, read, route, rules
from test_waiting import Board, rows
from test_words import CONTROL, OWNER

BUILDER = "builder@wexby.test"          # an agent, as test_signin's PEOPLE lists it
QUIET = timedelta(hours=1)              # past the default pack's 25 minutes


def item(pol, led, ref, at, parent, title="An item", **data):
    return issue(pol, led, ref, at, title, route=route("alone", "item"), parent=parent, **data)


def keys(found) -> dict[str, str]:
    return {c.issue: c.why for c in found}


def say(led, word: str, at, end: str = "", **values) -> None:
    """A lever word on the control issue that stood (core.control), with the values `track` records."""
    led.put(Row(id=f"board:{CONTROL}", kind="request", state="todo", opened=at, updated=at))
    led.set_mark(control.MARK, CONTROL)
    led.record(Transition(f"board:{CONTROL}", at, "todo", OWNER, "person", from_state="todo",
                          event=f"c-{word}#control{end}", verdict="proceed", rule=f"control.{word}", reason=word,
                          data={"base": f"c-{word}", **values}))


def test_a_released_item_under_a_parent_that_never_gets_a_plan_is_a_crack(tmp_path):
    pol, led, at = rules(tmp_path), SQLiteLedger(), now()
    issue(pol, led, "WX-50", at - QUIET, "Move the build host", route=route("take", "host"))
    item(pol, led, "WX-51", at - QUIET, "WX-50", "Copy the build cache")
    item(pol, led, "WX-52", at - timedelta(minutes=5), "WX-50")         # quiet under the grace: a handoff
    issue(pol, led, "WX-53", at - QUIET, "Order page", route=route("alone"), creator=OWNER)
    item(pol, led, "WX-54", at - QUIET, "WX-53")                         # dispatch gives WX-53 to plan
    item(pol, led, "WX-55", at - QUIET, "WX-50", assignee=BUILDER, assignee_type="agent")     # someone holds it
    found = cracks.find(pol, led, at, roles.pack())
    assert keys(found) == {"WX-51": "under WX-50, which has no plan and never gets one (it is host-session work): "
                                    "dispatch gives out only a plan's items"}
    assert (found[0].title, found[0].case, found[0].since) == ("Copy the build cache", "unplanned_parent", at - QUIET)


def planned(pol, led, at, role="Builder"):
    issue(pol, led, "WX-60", at - QUIET, "Refund button", route=route("alone"), creator=OWNER,
          plan=[{"key": "WX-61", "title": "Wire the button", "role": role, "order": 1}])
    item(pol, led, "WX-61", at - QUIET, "WX-60", "Wire the button")


def test_released_work_no_role_takes_is_a_crack_in_dispatchs_own_words(tmp_path):
    pol, led, at = rules(tmp_path), SQLiteLedger(), now()
    planned(pol, led, at, role="Lander")
    issue(pol, led, "WX-62", at - QUIET, "Export orders", route=route("alone"), creator=OWNER)
    no_planner = [r for r in roles.pack() if "plan" not in r.may]
    assert keys(cracks.find(pol, led, at, no_planner)) == {
        "WX-61": "Lander is no role in your register that takes items",
        "WX-62": "no role in your register may plan, so nobody plans it"}
    on_board = {"builder": Actor("a-builder", "Builder", "agent")}
    assert keys(cracks.find(pol, led, at, roles.pack(), on_board)) == {
        "WX-61": "Lander is no role in your register that takes items",
        "WX-62": "no agent named Planner on the board to plan it"}
    without = cracks.find(pol, led, at)                 # no register: the cases that read it are left out
    assert keys(without) == {}


def test_a_hold_a_pause_or_an_agent_to_give_it_to_is_a_wait_not_a_crack(tmp_path):
    pol, led, at = rules(tmp_path), SQLiteLedger(), now()
    planned(pol, led, at)
    issue(pol, led, "WX-62", at - QUIET, "Export orders", route=route("alone"), creator=OWNER)
    agents = {"builder": Actor("a-builder", "Builder", "agent"), "planner": Actor("a-planner", "Planner", "agent")}
    assert cracks.find(pol, led, at, roles.pack(), agents) == []           # each has an agent: a slot is a wait
    assert keys(cracks.find(pol, led, at, roles.pack(), {})) == {
        "WX-61": "no agent named Builder on the board", "WX-62": "no agent named Planner on the board to plan it"}
    for word in ("hold", "pause"):
        held = SQLiteLedger()
        planned(pol, held, at)
        issue(pol, held, "WX-62", at - QUIET, "Export orders", route=route("alone"), creator=OWNER)
        say(held, word, at - timedelta(minutes=10))
        assert cracks.find(pol, held, at, roles.pack(), {}) == [], word



def test_standing_work_a_row_finds_by_creator_and_title_is_listed_while_nobody_holds_it(tmp_path):
    """STK-4390: work a `standing` row finds by who filed it and its title has no agent of its own, so it goes to plan
    as released work does (core.dispatch `own_agent`), and a crack names it while no agent can plan it; before, both it
    and an item under it were excused as standing work. An issue a row names by its key keeps its own agent."""
    rules(tmp_path)
    d = tmp_path / ".mandately"
    (d / "classes.yml").write_text((d / "classes.yml").read_text() + (
        f"standing:\n  - {{title: '^Main red', creator: {OWNER}, class: C}}\n"
        "  - {issue: WX-71, class: E}\n"))
    from mandately.core import policy
    pol, led, at = policy.load(d), SQLiteLedger(), now()
    standing = route("standing", holders=())
    issue(pol, led, "WX-70", at - QUIET, "Main red: the lint step", route=standing, creator=OWNER)
    item(pol, led, "WX-73", at - QUIET, "WX-70")                         # the handoff gives WX-70 to plan
    issue(pol, led, "WX-71", at - QUIET, "Learnings to write back", route=standing, creator=OWNER)
    item(pol, led, "WX-72", at - QUIET, "WX-71")
    no_planner = [r for r in roles.pack() if "plan" not in r.may]
    assert keys(cracks.find(pol, led, at, no_planner)) == {
        "WX-70": "no role in your register may plan, so nobody plans it",
        "WX-72": "under WX-71, which has no plan and never gets one (it is standing work with an agent of its own): "
                 "dispatch gives out only a plan's items"}
    planner = {"planner": Actor("a-planner", "Planner", "agent")}
    assert set(keys(cracks.find(pol, led, at, roles.pack(), planner))) == {"WX-72"}     # WX-70 goes to plan
    held = led.get("board:WX-70")
    held.data.update(assignee=BUILDER, assignee_type="agent")                          # someone holds it
    led.put(held)
    assert set(keys(cracks.find(pol, led, at, no_planner))) == {"WX-72"}

def test_standing_work_a_row_with_own_agent_finds_is_no_crack_and_starting_excuses_it(tmp_path):
    """STK-4395: work a row finds by who filed it and its title, when the row says `own_agent: true`, has an agent of
    its own, as an issue a row names by its key has (core.dispatch `own_agent`): no crack names it or an item under it,
    and Starting does not list it. The work a row without it finds is still named and listed (STK-4390)."""
    from mandately.core import starting_reads as starting
    from mandately.core import policy
    rules(tmp_path)
    d = tmp_path / ".mandately"
    (d / "classes.yml").write_text((d / "classes.yml").read_text() + (
        f"standing:\n  - {{title: '^Weekly report', creator: {OWNER}, class: E, own_agent: true}}\n"
        f"  - {{title: '^Main red', creator: {OWNER}, class: C}}\n"))
    pol, led, at = policy.load(d), SQLiteLedger(), now()
    standing = route("standing", holders=())
    issue(pol, led, "WX-74", at - QUIET, "Weekly report: week 48", route=standing, creator=OWNER)
    item(pol, led, "WX-75", at - QUIET, "WX-74")
    issue(pol, led, "WX-70", at - QUIET, "Main red: the lint step", route=standing, creator=OWNER)
    no_planner = [r for r in roles.pack() if "plan" not in r.may]
    assert keys(cracks.find(pol, led, at, no_planner)) == {
        "WX-70": "no role in your register may plan, so nobody plans it",
        "WX-75": "under WX-74, which has no plan and never gets one (it is standing work with an agent of its own): "
                 "dispatch gives out only a plan's items"}
    assert not starting.listed(led.get("board:WX-74"), pol, led, CONTROL)
    assert starting.listed(led.get("board:WX-70"), pol, led, CONTROL)


def late_rules(tmp_path):
    def late(doc):
        doc["request"]["states"]["in_progress"] = {"owner": "assignee", "timeout_h": 2}
    return rules(tmp_path, lifecycle=late)


def started(pol, led, ref, at, who, kind):
    row = issue(pol, led, ref, at - timedelta(hours=5), f"Work {ref}", route=route("alone"), assignee=who,
                assignee_type=kind)
    row.state = "in_progress"
    led.put(row)
    led.record(Transition(row.id, at - timedelta(hours=3), "in_progress", who, kind, from_state="todo",
                          event=f"e-{ref}", verdict="proceed", rule="x"))


def test_an_agents_wait_past_its_limit_is_a_crack_and_a_persons_or_a_moving_childs_is_not(tmp_path):
    pol, led, at = late_rules(tmp_path), SQLiteLedger(), now()
    started(pol, led, "WX-70", at, BUILDER, "agent")
    started(pol, led, "WX-71", at, OWNER, "person")                     # a person's wait: its ask is on the Inbox
    started(pol, led, "WX-72", at, BUILDER, "agent")
    issue(pol, led, "WX-73", at - timedelta(minutes=10), "A part of WX-72", route=route("parent", "item"),
          parent="WX-72", assignee=BUILDER, assignee_type="agent")       # a sub-issue that moved 10 minutes ago
    found = cracks.find(pol, led, at, roles.pack())
    assert keys(found) == {"WX-70": "`in_progress` is past its time limit of 2 h, and no person's word moves it"}
    assert found[0].case == "late"


def test_the_owners_inbox_text_lists_the_cracks_and_is_the_same_on_a_second_pass(tmp_path):
    pol, led, at = rules(tmp_path), SQLiteLedger(), now()
    issue(pol, led, "WX-50", at - QUIET, "Move the build host", route=route("take", "host"))
    item(pol, led, "WX-51", at - QUIET, "WX-50", "Copy the build cache")
    pol.waiting = {OWNER: "WX-99"}
    b = Board()
    assert waiting.write(b, pol, led, at, CONTROL, roles.pack()) == ["WX-99"]
    text = b.set[0][1]
    assert " · Cracks 1 · " in text.split("\n", 1)[0]
    assert "## Cracks (1), nobody will move these\n| Issue | Title | Why nobody moves it | Quiet since |\n" in text
    day = f"{(at - QUIET):%b} {(at - QUIET).day}"
    assert rows(text, "cracks")[1:] == [["WX-51", "Copy the build cache", "under WX-50, which has no plan and never gets "
                                         "one (it is host-session work): dispatch gives out only a plan's items",
                                         day]]
    assert waiting.write(b, pol, led, at + timedelta(minutes=5), CONTROL, roles.pack()) == []     # the same facts
    assert waiting.text(read(pol, led, at), pol, []).count("## Cracks (0), nobody will move these\nNothing.") == 1


def test_mand_health_names_the_cracks_no_other_finding_names(tmp_path):
    pol, led, at = rules(tmp_path), SQLiteLedger(), now()
    issue(pol, led, "WX-50", at - QUIET, "Move the build host", route=route("take", "host"))
    item(pol, led, "WX-51", at - QUIET, "WX-50")
    found = {f.kind: f for f in health.check(pol, led, at, at - timedelta(hours=24), register=roles.pack())}
    assert found["cracks"].units == ["board:WX-51"] and found["cracks"].at == at - QUIET
    assert "cracks" not in {f.kind for f in health.check(pol, led, at, at - timedelta(hours=24))}


def test_a_start_whose_one_retry_is_spent_and_an_admission_nothing_can_read_are_cracks(tmp_path):
    pol, led, at = rules(tmp_path), SQLiteLedger(), now()
    given = (at - timedelta(hours=2)).isoformat()
    for ref, retried in (("WX-80", at - timedelta(minutes=30)), ("WX-81", at - timedelta(minutes=2))):
        item(pol, led, ref, at - QUIET, "WX-50", starts={"a-builder": {
            "name": "Builder", "via": "assignment", "since": given, "event": f"dispatch:{ref}", "missed": given,
            "retried": retried.isoformat()}})                      # WX-81's retry is under 5 minutes old
    issue(pol, led, "WX-82", at - QUIET, "Gift cards", route=route("alone"), assignee=BUILDER, assignee_type="agent",
          admission={"verdict": "not_compared", "why": "A4: not released", "table": "admission",
                     "unknown": ["released"], "at": given})
    assert {c.issue: (c.case, c.why) for c in cracks.find(pol, led, at)} == {
        "WX-80": ("unstarted", "given to Builder by assignment, and no run started, nor after the one retry"),
        "WX-82": ("unadmitted", "the selection row \"A4: not released\" needs released, which Mandately cannot read, "
                                "so nothing admits it")}
