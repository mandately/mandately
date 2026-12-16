"""The doctor (STK-4543): the default pack's Doctor role, a team's agent named for it, woken on a finding no heal fixed
(core.heals `escalate`, `finding.escalated`), and its hand, the `heal` tool (core.tools `_heal`, core.heals `sort`): a
real wait recorded, the upkeep its heals.yml row lets a role do by hand (`by_hand`), a person's piece or a defect said
for the daily digest. What it may not do is refused in code, not only in its text: another agent's call, an act its
row does not name, a person's step, any upkeep while a hold a person set stands, and a word only a person says.

On a made team: the default pack's rules with a heals.yml of the test's own, the team's own `roles/doctor.md` naming
its agent Medic, a board in memory that runs one agent's run at a time, and finding rows put on the ledger as the
watch's pass keeps them. Every name and time here is made up for the test."""
from __future__ import annotations

from dataclasses import replace
from datetime import datetime

import pytest

from mandately.core import control, engine, heals, health, notify, policy, reactions, roles, tools
from mandately.core.events import Actor
from mandately.core.ledger import SQLiteLedger, Transition
from test_afterlift import CONDUCTOR
from test_heals import CONTROL, Healing, found, issue, ledger
from test_heals import team as heals_team
from test_intake import ANN, BO, ev, filed, mins

MEDIC = Actor("agent-medic", "Medic", "agent")
BUILDER = Actor("agent-builder", "Builder", "agent")
DOCTOR = """---
name: Doctor
does: Sorts each finding no heal fixed, within its rights, before a person reads it.
may: [heal, file, ask]
identity: {agent: Medic}
---
Our doctor, Medic.
"""
ROWS = """heals:
  crack: {when: [finding_open, finding is cracks], then: escalate, why: work nobody moves,
          escalate: [doctor, owner], by_hand: [clear wait, wake Conductor]}
  again: {when: [finding_open, finding is repeated_asks], then: escalate, why: a question asked again,
          escalate: [doctor, owner]}
"""
IDLE = ROWS + """  idle_with_work: {when: [finding_open, finding is idle_with_work], then: escalate,
                   why: work waits while agents are idle, escalate: [doctor, owner], by_hand: [wake Builder, clear wait]}
"""


class Clinic(Healing):
    """test_heals.py's board, which also knows Medic and Builder and says whose run a tool's call comes from."""

    def __init__(self, events=()) -> None:
        super().__init__(events)
        self.run_as: Actor | None = MEDIC

    def people(self):
        return [*super().people(), MEDIC, BUILDER]

    def current_run(self, ref, env):
        return self.run_as


def team(tmp_path, text: str = ROWS):
    """The default pack with `text` as its heals.yml, Medic and Builder named agents, and the team's own doctor file
    naming Medic: (the rules, the register)."""
    heals_team(tmp_path, text)
    d = tmp_path / ".mandately-default"
    people = (d / "people.yml").read_text()
    (d / "people.yml").write_text(people.replace(f"agents: [agent-claude, {CONDUCTOR.id}]",
                                                 f"agents: [agent-claude, {CONDUCTOR.id}, {MEDIC.id}, {BUILDER.id}]"))
    (d / "roles" / "doctor.md").write_text(DOCTOR)
    return policy.load(d), roles.load(d)


def went_on(pol, reg, led, board, kind: str, key: str, n: float = 0, **facts) -> str:
    """A finding of `kind` about `key`, sent on at minute `n` by its row's `escalate`, its doctor woken: its row id."""
    rid = found(led, kind, f"board:{key}", n, **facts)
    reactions.run(board, pol, led, reg, mins(n + 1), "wake", control_issue=CONTROL)
    assert led.get(rid).state == "escalated", led.get(rid)
    return rid


def heal(pol, reg, led, board, n: float, **args):
    ctx = tools.Context(policy=pol, board=board, env={}, on=True, ledger=led, roles=reg, control=CONTROL, now=mins(n))
    return next(t for t in tools.TOOLS if t.name == "heal").run(ctx, args)


def sorts(led, rid: str) -> list:
    return [t for t in led.transitions(rid) if t.rule == heals.SORTED]


def test_the_default_pack_carries_a_doctor_that_may_heal_and_never_builds_or_reviews():
    doctor = next(r for r in roles.pack() if r.name == "Doctor")
    assert (doctor.agent, doctor.may) == ("Doctor", ("heal", "file", "ask"))
    assert not doctor.takes_items and not set(doctor.may) & {*roles.WRITES, *roles.REVIEWS, *roles.PERSON}
    assert "heal" in roles.MAY


def test_a_made_team_names_its_doctor_and_a_finding_that_went_on_wakes_that_agent(tmp_path):
    pol, reg = team(tmp_path)
    led, board = ledger(), Clinic()
    issue(led, "WX-1", metadata={"waiting_on": "WX-4 to land"})
    assert next(r for r in reg if r.name == "Doctor").agent == "Medic"
    went_on(pol, reg, led, board, "cracks", "WX-1")
    [(ref, who, said)] = board.woken
    assert (ref, who) == ("WX-1", MEDIC.id)
    assert said.startswith("The watch finds cracks on WX-1 since 09:00 UTC on 16 November, and no rule fixes it.")


def test_the_doctor_records_a_real_wait_and_does_the_upkeep_its_row_allows(tmp_path):
    pol, reg = team(tmp_path)
    led, board = ledger(), Clinic()
    issue(led, "WX-1", metadata={})
    issue(led, "WX-2", metadata={"waiting_on": "WX-4 to land"})
    issue(led, "WX-3", metadata={"waiting_on": "WX-5 to land"})
    one, two, three = (went_on(pol, reg, led, board, "cracks", k, n)
                       for k, n in (("WX-1", 0), ("WX-2", 2), ("WX-3", 4)))
    r = heal(pol, reg, led, board, 10, issue="WX-1", sort="wait", says="Ann: the copy for the login page")
    assert not r.error and r.text == ("Recorded what WX-1 waits on, in its `waiting_on` mark: Ann: the copy for the "
                                      "login page")
    assert board.meta == [("WX-1", {"waiting_on": "Ann: the copy for the login page"})]
    r = heal(pol, reg, led, board, 11, issue="WX-2", sort="upkeep", act="Clear wait", says="WX-4 landed on Monday.")
    assert r.text == "Took WX-2's `waiting_on` mark off: WX-4 to land"
    r = heal(pol, reg, led, board, 12, issue="WX-3", sort="upkeep", act="clear wait", says="WX-5 landed too.")
    assert r.text == "Took WX-3's `waiting_on` mark off: WX-5 to land"     # no hint: lifecycle.yml `repeats` counts it
    r = heal(pol, reg, led, board, 13, issue="WX-3", sort="upkeep", act="wake Conductor", says="WX-3 waits for you.")
    assert r.text == "Woke Conductor on WX-3: WX-3 waits for you." and board.woken[-1] == ("WX-3", CONDUCTOR.id,
                                                                                           "WX-3 waits for you.")
    [t] = sorts(led, one)
    assert (t.actor, t.actor_type, t.data["sort"], t.to_state) == (MEDIC.id, "agent", "wait", "escalated")
    assert [s["act"] for s in led.get(three).data["escalated"]["sorted"]] == ["clear wait", "wake Conductor"]
    assert len(sorts(led, two)) == 1 and heals.people_at(led.get(two)) == mins(3)    # upkeep moves no person's read:
    #                                                         the next pass resolves it, or its people read it as before
    hands = [t for rid in (one, two, three) for t in led.transitions(rid) if t.rule == heals.HEALING]
    assert [(t.row_id, t.data[heals.HAND_FIX], t.actor, t.to_state) for t in hands] == [
        (one, "wait", MEDIC.id, "escalated"), (two, "clear wait", MEDIC.id, "escalated"),
        (three, "clear wait", MEDIC.id, "escalated"), (three, "wake Conductor", MEDIC.id, "escalated")]
    assert not led.get(three).data["attempts"]          # a heal on the spell, not one of the rules' (STK-5011)


def test_stk_5060_the_doctor_records_a_wait_on_a_day_with_the_day_first(tmp_path):
    """STK-4821's wait of 2026-12-06 named its day in prose, so it read as a wait on a person, and the closed issue it
    cited made it stale at once. A wait on a day is recorded opening with the day, which core.waits reads as the day;
    one that names a person or an open issue is recorded as said."""
    pol, reg = team(tmp_path)
    led, board = ledger(), Clinic()
    issue(led, "WX-5", state="done")
    led.put(replace(led.get("board:WX-5"), closed=mins(0)))
    issue(led, "WX-6")
    for k, n in (("WX-1", 0), ("WX-2", 2), ("WX-3", 4)):
        issue(led, k, metadata={"waiting_on": "WX-4 to land"})
        went_on(pol, reg, led, board, "cracks", k, n)
    dated = "Waits on a date: the Builder's seat hit its weekly limit (resets 10 Dec 00:00 UTC); WX-5 stands"
    r = heal(pol, reg, led, board, 10, issue="WX-1", sort="wait", says=dated)
    assert r.text == (f"Recorded what WX-1 waits on, in its `waiting_on` mark: 2026-12-10: {dated} It opens with the day, "
                      "2026-12-10, so the work waits until then and goes on it.")
    heal(pol, reg, led, board, 11, issue="WX-2", sort="wait", says="Ann's look, by 10 Dec")
    heal(pol, reg, led, board, 12, issue="WX-3", sort="wait", says="WX-6 lands, by 10 Dec")
    assert board.meta == [("WX-1", {"waiting_on": f"2026-12-10: {dated}"}),
                          ("WX-2", {"waiting_on": "Ann's look, by 10 Dec"}),
                          ("WX-3", {"waiting_on": "WX-6 lands, by 10 Dec"})]


def test_stk_5240_the_doctor_s_wait_on_the_work_itself_or_above_it_is_refused(tmp_path):
    """STK-5216's `after` named its parent STK-5214, the doctor's wait on it held it, STK-5214 gave its slot up, and both
    stood still five hours. A wait on the work's own lineage never ends: it is refused, and nothing is written. One that
    names a person stands, the parent its context."""
    pol, reg = team(tmp_path)
    led, board = ledger(), Clinic()
    issue(led, "WX-1")
    issue(led, "WX-2", parent="WX-1", metadata={"waiting_on": "WX-4 to land"})
    went_on(pol, reg, led, board, "cracks", "WX-2")
    r = heal(pol, reg, led, board, 10, issue="WX-2", sort="wait", says="WX-1's merge")
    assert r.error and "the wait names WX-1: WX-2 itself or work above it, open while WX-2 is" in r.text
    assert board.meta == []
    heal(pol, reg, led, board, 11, issue="WX-2", sort="wait", says="Ann's look on WX-1")
    assert board.meta == [("WX-2", {"waiting_on": "Ann's look on WX-1"})]


@pytest.mark.parametrize("why,run_as,args,refused", [
    ("another agent's run", CONDUCTOR, {"sort": "wait", "says": "Ann: the copy"},
     "Refused, nothing changed: only the agent of a role that may `heal` sorts a finding, from its own run on the "
     "finding's issue. Your register gives that to Medic."),
    ("a session's, no run", None, {"sort": "wait", "says": "Ann: the copy"},
     "Refused, nothing changed: only the agent of a role that may `heal` sorts a finding"),
    ("a person's step", MEDIC, {"sort": "upkeep", "act": "cancel step", "says": "Its reason ended."},
     "Refused, nothing changed: a person's step is theirs: a role never cancels one by hand."),
    ("an act its row does not name", MEDIC, {"sort": "upkeep", "act": "look again", "says": "A cached miss."},
     "Refused, nothing changed: `look again` is not yours to do on `cracks`: its row `crack` lets a role do "
     "`clear wait` and `wake Conductor`. Sort it `wait`, `person` or `defect` instead."),
    ("a word only a person says", MEDIC, {"sort": "person", "says": "release"},
     "Refused, nothing changed: `release` is a word your board reads as a command, and the doctor says none"),
    ("a defect with no class", MEDIC, {"sort": "defect", "says": "The watch reads it wrong."},
     "Refused, nothing changed: a defect opens with its escape class"),
    ("a repeat with one instance", MEDIC, {"sort": "defect", "says": "Escape class: repeated (WX-1)."},
     "Refused, nothing changed: a repeated class names its two real instances first"),
    ("a defect that names no class", MEDIC, {"sort": "defect", "says": "Escape class: one-off, the watch is wrong."},
     "Refused, nothing changed: a defect names its class, the part that failed, after `->`"),
])
def test_what_the_doctor_may_not_do_is_refused_and_changes_nothing(tmp_path, why, run_as, args, refused):
    pol, reg = team(tmp_path)
    led, board = ledger(), Clinic()
    issue(led, "WX-1", metadata={"waiting_on": "WX-4 to land"})
    rid = went_on(pol, reg, led, board, "cracks", "WX-1")
    board.run_as = run_as
    r = heal(pol, reg, led, board, 10, issue="WX-1", **args)
    assert r.error and r.text.startswith(refused), r.text
    assert board.meta == [] and board.closed == [] and len(board.woken) == 1 and sorts(led, rid) == []


def test_a_row_with_no_by_hand_lets_the_doctor_close_nothing(tmp_path):
    pol, reg = team(tmp_path)
    led, board = ledger(), Clinic()
    issue(led, "WX-6")
    went_on(pol, reg, led, board, "repeated_asks", "WX-6")
    r = heal(pol, reg, led, board, 10, issue="WX-6", sort="upkeep", act="close ask", says="Answered on Monday.")
    assert r.error and "its row `again` lets a role do nothing by hand" in r.text and board.closed == []


def test_a_hold_a_person_set_is_never_lifted_by_hand_and_the_doctor_says_it_in_the_next_digest(tmp_path):
    pol, reg = team(tmp_path)
    led, board = ledger(), Clinic()
    for e in (filed("WX-1", 0, "WX-1:f", metadata={"waiting_on": "WX-4 to land"}),
              ev("issue.comment", 1, "WX-1", "WX-1:h", who=Actor(ANN, "Ann", "person"), text="hold")):
        engine.apply(e, pol, led)
    rid = went_on(pol, reg, led, board, "cracks", "WX-1", 2)
    r = heal(pol, reg, led, board, 10, issue="WX-1", sort="upkeep", act="clear wait", says="WX-4 landed.")
    assert r.error and r.text.startswith("Refused, nothing changed: a hold a person set stands on it: ")
    assert board.meta == []
    r = heal(pol, reg, led, board, 11, issue="WX-1", sort="person", says="Ann's hold on WX-1 stands, so Ann decides")
    assert r.text == ("Doctor sorted `cracks` as a person's piece: Ann's hold on WX-1 stands, so Ann decides. It goes "
                      "to the owner in the next digest.")
    assert heals.people_at(led.get(rid)) == mins(11)
    _, text = notify.digest(pol, led, mins(24 * 60))
    assert text.splitlines()[1].endswith("Woke the doctor role first. Doctor says: Ann's hold on WX-1 stands, so Ann "
                                         "decides. For the owner.")


def test_a_defect_goes_to_the_digest_with_its_escape_class(tmp_path):
    pol, reg = team(tmp_path)
    led, board = ledger(), Clinic()
    issue(led, "WX-1", metadata={"waiting_on": "WX-4 to land"})
    rid = went_on(pol, reg, led, board, "cracks", "WX-1")
    r = heal(pol, reg, led, board, 9, issue="WX-1", sort="defect",
             says="Escape class: repeated (WX-1, WX-8) -> heals.yml: a wait on a landed change")
    assert r.error and "`heals.yml` is a whole file" in r.text      # STK-5622: a code or rules file names its key
    assert not sorts(led, rid)
    r = heal(pol, reg, led, board, 10, issue="WX-1", sort="defect",
             says="Escape class: repeated (WX-1, WX-8) -> heals.yml: `a wait on a landed change`")
    assert not r.error and r.text.startswith("Doctor sorted `cracks` as a defect: Escape class: repeated (WX-1, WX-8)")
    _, text = notify.digest(pol, led, mins(24 * 60))
    assert "Doctor says it is a defect: Escape class: repeated (WX-1, WX-8)" in text
    assert sorts(led, rid)[-1].data[heals.CLASS] == "heals.yml: a wait on a landed change"   # core.repeats counts in it


def test_a_sort_that_names_a_whole_file_records_no_class(tmp_path):
    """STK-5622: a `wait` whose words name a code or rules file with no key keeps its finding's own class."""
    pol, reg = team(tmp_path)
    led, board = ledger(), Clinic()
    issue(led, "WX-6")
    issue(led, "WX-1", metadata={"waiting_on": "WX-4 to land"})
    rid = went_on(pol, reg, led, board, "cracks", "WX-1")
    r = heal(pol, reg, led, board, 10, issue="WX-1", sort="wait", says="WX-6 lands first -> src/app/core/asks.py")
    assert not r.error and heals.CLASS not in sorts(led, rid)[-1].data


def test_a_wait_by_hand_keeps_its_class_and_whether_something_real_holds_it(tmp_path):
    """STK-5238: a fix by hand counts in its class unless it records a real wait: a day, a person or open work."""
    pol, reg = team(tmp_path)
    led, board = ledger(), Clinic()
    issue(led, "WX-6")
    for k, n in (("WX-1", 0), ("WX-2", 2), ("WX-3", 4)):
        issue(led, k, metadata={"waiting_on": "WX-4 to land"})
        went_on(pol, reg, led, board, "cracks", k, n)
    heal(pol, reg, led, board, 10, issue="WX-1", sort="wait", says="WX-6 lands first")
    heal(pol, reg, led, board, 11, issue="WX-2", sort="wait", says="the seat resets on 2026-12-30")
    heal(pol, reg, led, board, 12, issue="WX-3", sort="wait",
         says="agent-builder's run, no party outside: -> .mandately/lifecycle.yml: `request.states.built`")
    # a wait names what ends it (STK-5255): an agent's run does, and is no real wait
    hand = {k: next(t for t in led.transitions(health.finding_id("cracks", f"board:{k}"))
                    if t.data.get(heals.HAND_FIX)).data for k in ("WX-1", "WX-2", "WX-3")}
    assert [hand[k].get(heals.REAL) for k in hand] == ["open work", "a day", None]
    assert hand["WX-3"][heals.CLASS] == ".mandately/lifecycle.yml: request.states.built"


@pytest.mark.parametrize("word", ["release", "go", "ship"])
def test_the_doctors_person_word_on_the_board_is_refused_as_any_agents(tmp_path, word):
    pol, _ = team(tmp_path)
    led = SQLiteLedger()
    engine.apply(filed("WX-1", 0, "WX-1:f"), pol, led)
    t = engine.apply(ev("issue.comment", 1, "WX-1", "WX-1:w", who=MEDIC, text=word), pol, led)
    assert (t.verdict, t.rule) == ("refuse", f"command.{word}")
    assert t.reason.endswith(f"is not a person; only a person may say `{word}`.")


def test_by_hand_is_the_rows_own_act_unless_it_names_its_own_and_never_a_step(tmp_path):
    pol, _ = team(tmp_path, ROWS + "  date: {when: [finding_open, finding is dated_after], then: set date, "
                                   "why: a date}\n"
                                   "  step: {when: [finding_open, finding is unposted_asks], then: cancel step, why: a "
                                   "step whose reason ended}\n")
    got = {r.name: heals.by_hand(r) for r in pol.heals}
    assert (got["crack"], got["again"], got["date"], got["step"]) == (("clear wait", "wake Conductor"), (),
                                                                       ("set date",), ())
    with pytest.raises(policy.PolicyError, match="cancel step"):
        team(tmp_path / "x", ROWS.replace("by_hand: [clear wait, wake Conductor]", "by_hand: [cancel step]"))


def test_the_doctor_sorts_idle_work_within_its_rights(tmp_path):
    """STK-4672's finding, `idle_with_work`, sent straight on by the team's row of the default pack's name, in place of
    its wake of the Conductor: work an agent can take is woken for its role; a slot held by work that waits on no agent is freed
    by the row's own act; a hold a person set is said in the digest and never lifted."""
    pol, reg = team(tmp_path, IDLE)
    led, board = ledger(), Clinic()
    issue(led, "WX-3")
    issue(led, "WX-4", metadata={"waiting_on": "WX-2 to land"})
    for e in (filed("WX-5", 0, "WX-5:f"), ev("issue.comment", 1, "WX-5", "WX-5:h", who=Actor(BO, "Bo", "person"),
                                              text="hold")):
        engine.apply(e, pol, led)
    take, slot, held = (went_on(pol, reg, led, board, "idle_with_work", k, n)
                        for k, n in (("WX-3", 2), ("WX-4", 4), ("WX-5", 6)))
    assert [w[:2] for w in board.woken] == [("WX-3", MEDIC.id), ("WX-4", MEDIC.id), ("WX-5", MEDIC.id)]
    r = heal(pol, reg, led, board, 10, issue="WX-3", sort="upkeep", act="wake Builder", says="WX-3 is yours to build.")
    assert r.text == "Woke Builder on WX-3: WX-3 is yours to build." and board.woken[-1][:2] == ("WX-3", BUILDER.id)
    r = heal(pol, reg, led, board, 11, issue="WX-4", sort="upkeep", act="clear wait", says="WX-2 landed.")
    assert r.text == "Took WX-4's `waiting_on` mark off: WX-2 to land" and board.meta == [("WX-4", {"waiting_on": ""})]
    r = heal(pol, reg, led, board, 12, issue="WX-5", sort="upkeep", act="wake Builder", says="WX-5 waits.")
    assert r.error and "a hold a person set stands on it" in r.text and len(board.woken) == 4
    heal(pol, reg, led, board, 13, issue="WX-5", sort="person", says="Bo's hold on WX-5 keeps its slot")
    assert heals.people_at(led.get(held)) == mins(13)
    _, text = notify.digest(pol, led, mins(24 * 60))
    assert ("- WX-5: `idle_with_work` since 16 November 2026 09:06 UTC. No rule fixes it. Woke the doctor role first. "
            "Doctor says: Bo's hold on WX-5 keeps its slot. For the owner.") in text.splitlines()
    assert [len(sorts(led, rid)) for rid in (take, slot, held)] == [1, 1, 1]


def test_the_default_packs_idle_rows_send_the_finding_to_the_doctor_who_does_only_their_by_hand(tmp_path):
    """STK-4672's finding as the watch keeps it, about an agent and no issue, on the default pack's own row: nothing
    for 10 minutes, as each pass's dispatch frees and admits by itself (STK-5800), then the Conductor woken on the
    control issue, then the doctor there half an hour on. What its `by_hand` names it may do (a wake goes to the control
    issue, as the row's own wake does); what it does not name is refused; a hold a person set is never lifted by hand
    and goes to the digest in the doctor's words."""
    pol, reg = team(tmp_path, None)
    led, board = ledger(), Clinic()
    issue(led, CONTROL)
    assert {r.name: heals.by_hand(r) for r in pol.heals if "idle_with_work" in r.kinds and not policy.catches(r)} == {
        "idle_with_work": ("wake Conductor",)}          # its subject has no issue
    subject = f"agent:{BUILDER.id}"
    rid = found(led, "idle_with_work", subject, role="Builder", slots=[], why="WX-31 can be given now")

    def run(n: float) -> dict:
        return reactions.run(board, pol, led, reg, mins(n), "wake", control_issue=CONTROL).done
    assert run(1) == {} and run(9) == {} and board.woken == []                  # a place changing hands: nothing
    assert run(10) == {"finding.open": 1} and board.woken[-1][:2] == (CONTROL, CONDUCTOR.id)   # 10 minutes on
    assert board.woken[-1][2] == (f"{subject} is idle with work waiting, as the watch has found since 09:00 UTC on "
                                  "16 November. Give it the work, or record what the work waits on.")
    assert heals.verify(pol, led, reg, mins(39)) == (0, 0)
    assert heals.verify(pol, led, reg, mins(40)) == (1, 1) and led.get(rid).state == "escalated"
    assert run(93) == {"finding.escalated": 1} and board.woken[-1][:2] == (CONTROL, MEDIC.id)
    r = heal(pol, reg, led, board, 94, issue=CONTROL, sort="upkeep", act="wake Conductor", says="WX-31 waits for you.")
    assert not r.error and r.text == f"Woke Conductor on {CONTROL}: WX-31 waits for you."
    assert board.woken[-1] == (CONTROL, CONDUCTOR.id, "WX-31 waits for you.")
    r = heal(pol, reg, led, board, 95, issue=CONTROL, sort="upkeep", act="look again", says="A cached miss.")
    assert r.error and r.text == ("Refused, nothing changed: `look again` does not clear `idle_with_work`: its row "
                                  "`idle_with_work` clears it by `wake Conductor`. Sort it so, or `person` or `defect` "
                                  "when none of them fits.")
    led.set_mark(control.MARK, CONTROL)                     # Bo's `hold` on the control issue, as the watch reads it
    led.record(Transition(f"board:{CONTROL}", mins(96), "todo", BO, "person", from_state="todo", event="hold@96",
                          verdict="proceed", rule=control.HOLD))
    r = heal(pol, reg, led, board, 97, issue=CONTROL, sort="upkeep", act="wake Conductor", says="WX-31 waits.")
    assert r.error and r.text.startswith("Refused, nothing changed: a hold a person set stands on it: ")
    heal(pol, reg, led, board, 98, issue=CONTROL, sort="person", says="Bo's hold keeps the Builder's work back")
    assert [s["act"] for s in led.get(rid).data["escalated"]["sorted"]] == ["wake Conductor", ""]
    assert heals.people_at(led.get(rid)) == mins(98) and len(board.woken) == 3
    _, text = notify.digest(pol, led, mins(24 * 60))
    assert (f"- {subject}: `idle_with_work` since 16 November 2026 09:00 UTC. 1 heal did not hold, the last "
            "`idle_with_work`. Woke the doctor role first. What holds it: WX-31 can be given now. Doctor says: Bo's hold "
            "keeps the Builder's work back. For the owner.") in text.splitlines()


# --- what clears a finding (STK-5255) ---------------------------------------------------------------------------------
def test_a_wait_or_an_act_its_row_does_not_name_in_clears_by_is_refused_naming_what_clears_it(tmp_path):
    pol, reg = team(tmp_path, ROWS.replace("by_hand: [clear wait, wake Conductor]}",
                                           "by_hand: [clear wait, wake Conductor], clears_by: [clear wait]}"))
    led, board = ledger(), Clinic()
    issue(led, "WX-1", metadata={"waiting_on": "WX-4 to land"})
    rid = went_on(pol, reg, led, board, "cracks", "WX-1")
    assert board.woken[-1][2].endswith("What clears it: `clear wait`; else `person` or `defect`.")
    for args in ({"sort": "wait", "says": "WX-6 lands"}, {"sort": "upkeep", "act": "wake Conductor", "says": "Move"}):
        r = heal(pol, reg, led, board, 10, issue="WX-1", **args)
        assert r.error and r.text == (f"Refused, nothing changed: `{args.get('act') or 'wait'}` does not clear "
                                      "`cracks`: its row `crack` clears it by `clear wait`. Sort it so, or `person` or "
                                      "`defect` when none of them fits.")
    assert board.meta == [] and len(board.woken) == 1 and sorts(led, rid) == []
    assert not heal(pol, reg, led, board, 11, issue="WX-1", sort="person", says="Ann decides on WX-4.").error
    assert heal(pol, reg, led, board, 12, issue="WX-1", sort="upkeep", act="clear wait", says="WX-4 landed.").text == \
        "Took WX-1's `waiting_on` mark off: WX-4 to land"
    with pytest.raises(policy.PolicyError, match="clears_by: `look again` is no act a role may do by hand on it"):
        team(tmp_path / "x", ROWS.replace("by_hand: [clear wait, wake Conductor]}",
                                          "by_hand: [clear wait], clears_by: [look again]}"))


@pytest.mark.parametrize("says,refused", [
    ("Waits for the Builder to finish", "a wait names what ends it, as the watch reads one: an issue by its key"),
    ("Waits on WX-5's merge", "every issue it names is closed, so the wait would end as it is written: WX-5."),
    ("Waits until 2026-11-10", "a wait names what ends it"),          # a day gone by ends nothing
])
def test_a_wait_names_what_ends_it_as_stale_waits_reads_one(tmp_path, says, refused):
    pol, reg = team(tmp_path)
    led, board = ledger(), Clinic()
    issue(led, "WX-5", state="done")
    led.put(replace(led.get("board:WX-5"), closed=mins(0)))
    issue(led, "WX-1", metadata={})
    went_on(pol, reg, led, board, "cracks", "WX-1")
    r = heal(pol, reg, led, board, 10, issue="WX-1", sort="wait", says=says)
    assert r.error and r.text.startswith(f"Refused, nothing changed: {refused}"), r.text
    assert board.meta == []
    for ends in ("Waits on WX-6's merge", "Ann's look on the copy", "Waits until 2026-11-20"):
        assert not heal(pol, reg, led, board, 11, issue="WX-1", sort="wait", says=ends).error


# --- the record's 23 Doctor wakes, replayed against the tool at their own times (the classes record of 2026-12-08,
# class 3, STK-5241): the 19 to 12-08 from the stack's ledger export of that day, the 4 of 12-08 from the board, where
# only the sort's time is kept, so its wake is put a minute before it. Each finding is on the issue its wake went to (a
# change's: the issue the change names), went on by the default pack's row that reads its kind, sorted as the Doctor
# sorted it, its words cut to what decides: (woke, sorted, kind, issue, sort, act, says, what the tool says: None when
# it takes the sort). `after_ancestor` is STK-5240's `stuck` now. Every issue a wait names is in that day's state.
REPLAY = [
    ("12-05 22:21", None, "late", "STK-4959", None, "", "", None),
    ("12-05 22:58", None, "late", "STK-4971", None, "", "", None),
    ("12-06 15:34", "12-06 15:35", "idle_wakes", "STK-4818", "wait", "", "The Lander's seat hit its weekly limit "
     "(\"resets Dec 10, 12am UTC\")", "`wait` does not clear `idle_wakes`: its row `idle_wakes` clears it by "
     "`wake Conductor`."),
    ("12-06 15:34", "12-06 15:35", "idle_wakes", "STK-4821", "wait", "", "Waits on a date: the Lander's seat hit its "
     "weekly limit (resets 10 Dec 00:00 UTC)", "`wait` does not clear `idle_wakes`: its row `idle_wakes` clears it by "
     "`wake Conductor`."),
    ("12-06 15:34", "12-06 15:35", "late", "STK-5027", "wait", "", "Waits on the Lander's weekly usage limit, which "
     "resets 10 December 00:00 UTC.", None),
    ("12-06 15:59", "12-06 15:59", "idle_wakes", "STK-4816", "wait", "", "It waits on the Lander's seat limit "
     "resetting on 10 December 00:00 UTC", "`wait` does not clear `idle_wakes`: its row `idle_wakes` clears it by "
     "`wake Conductor`."),
    ("12-06 16:03", None, "seats", "", None, "", "", None),
    ("12-06 17:01", None, "idle_wakes", "STK-4817", None, "", "", None),
    ("12-06 17:31", "12-06 17:32", "late", "STK-4817", "person", "", "A person must wake Lander on STK-4817 to frame "
     "/security at d6d56c26", None),
    ("12-06 22:31", "12-06 22:31", "dated_waits", "STK-5027", "wait", "", "Waits until 2026-12-10 00:00 UTC, when the "
     "Lander's weekly usage limit resets", None),
    ("12-07 00:24", "12-07 00:25", "asked_again", "STK-151", "upkeep", "wake Conductor", "A person already answered "
     "on this issue", None),
    ("12-07 07:02", "12-07 07:02", "slots", "STK-4992", "person", "", "A person should close STK-5010 (or re-pass it "
     "from a run on that issue)", None),
    ("12-07 09:41", "12-07 09:42", "own_item_waits", "STK-5141", "wait", "", "The owner's reply on the open ask "
     "STK-5142, by 2026-12-14", "`wait` does not clear `own_item_waits`: its row `own_item_waits` clears it by "
     "`after own` and `clear wait`."),
    ("12-07 11:38", None, "refused", "STK-3672", None, "", "", None),
    ("12-07 11:59", "12-07 12:01", "held_merges", "STK-5143", "person", "", "A person must send the Lander back to "
     "merge main", None),
    ("12-07 12:06", "12-07 12:07", "box_setup", "STK-5143", "upkeep", "wake Conductor", "The box check's setup fails: "
     "it does not merge onto main", None),
    ("12-07 18:47", "12-07 18:48", "late", "STK-5165", "upkeep", "wake Conductor", "Its box check failed in "
     "STK-5165's Stripe fixture", None),
    ("12-07 21:37", "12-07 21:37", "finished_open", "STK-5129", "wait", "", "Close waits on STK-5195 and STK-5184",
     "`wait` does not clear `finished_open`: its row `finished_open` clears it by `wake Conductor`."),
    ("12-07 22:09", "12-07 22:10", "own_item_waits", "STK-5129", "wait", "", "Waits on a person's look on STK-5184",
     "`wait` does not clear `own_item_waits`: its row `own_item_waits` clears it by `after own` and `clear wait`."),
    ("12-08 03:06", "12-08 03:07", "late", "STK-4677", "wait", "", "2026-12-08 09:00 UTC: waits on the factory's "
     "passes to share STK-5200's builds", None),           # a time still to come ends it (STK-5555), STK-5200 closed
    ("12-08 07:31", "12-08 07:32", "stuck", "STK-5216", "wait", "", "STK-5216 waits for STK-5214's change to merge "
     "to main", "`wait` does not clear `stuck`: its row `stuck` clears it by `wake Conductor`, `clear wait` and "
     "`drop above`."),
    ("12-08 09:48", "12-08 09:49", "refused", "STK-4436", "upkeep", "look again", "The refusal is the 30 Nov release "
     "refusal", "`look again` does not clear `refused`: its row `refused` clears it by `wake Conductor`."),
    ("12-08 10:09", "12-08 10:10", "box_setup", "STK-4677", "upkeep", "wake Conductor", "The box check of the change "
     "#1950 cannot set up", None),
    ("12-08 03:06", "12-08 12:02", "late", "STK-4677", "wait", "", "Waits on a person's `release` of STK-5235, then "
     "STK-5227", None),
]
READ_BY = {"seats": "other_kinds", "held_merges": "moves", "box_setup": "moves"}   # else its own row
FIX = {"idle_wakes": "wake Conductor", "own_item_waits": "after own", "finished_open": "wake Conductor",
       "stuck": "drop above", "refused": "wake Conductor", "late": "wake Conductor"}    # what clears it, sorted next
CLOSED = {"STK-5200": "12-07 21:35"}                    # done on the board then; every other issue named is open


def at(day_time: str) -> float:
    """`MM-DD HH:MM` of December 2026, UTC, as the tests' minutes (test_intake.py `mins`)."""
    return (datetime.fromisoformat(f"2026-{day_time.replace(' ', 'T')}:00+00:00") - mins(0)).total_seconds() / 60


def test_the_records_23_doctor_wakes_each_take_a_sort_that_clears_or_are_refused_naming_one(tmp_path):
    pol, reg = team(tmp_path, None)
    led, board = ledger(), Clinic()
    for key in (CONTROL, "STK-5214", "STK-5142", "STK-5184", "STK-5195", "STK-5010", "STK-5227", "STK-5235"):
        issue(led, key, metadata={})
    issue(led, "STK-5200", state="done")
    led.put(replace(led.get("board:STK-5200"), closed=mins(at(CLOSED["STK-5200"]))))
    issue(led, "STK-5216", parent="STK-5214", metadata={"after": "STK-5214"})   # its after names its parent
    for key, item in (("STK-5141", "STK-5142"), ("STK-5129", "STK-5184")):     # each waits on an item of its own
        issue(led, key, metadata={"waiting_on": f"{item}'s answer"})
        issue(led, item, parent=key, metadata={})
    rids = {}
    for woke, _, kind, key, *_ in REPLAY:
        if key and led.get(f"board:{key}") is None:
            issue(led, key, metadata={})
        if (kind, key) in rids:
            continue
        rid = found(led, kind, f"board:{key}" if key else "seat:build", at(woke) - 60)
        row = led.get(rid)
        row.state, row.data["escalated"] = "escalated", {"at": mins(at(woke) - 1).isoformat(), "roles": ["doctor"],
                                                         "by": READ_BY.get(kind, kind), "rights": ["owner"], "woke": []}
        led.put(row)
        rids[kind, key] = rid
    led.record(Transition("board:STK-3672", mins(at("12-07 10:37")), "todo", ANN, "person", from_state="todo",
                          event="r@10:37", verdict="refuse", rule="command.release", reason="`release` refused: "
                          "STK-3672's shape phase does not end until what it produces is on the record."))
    led.record(Transition(rids["refused", "STK-3672"], mins(at("12-07 10:37")), "open", "mandately", "bot",
                          event="seen@10:37", rule=health.SEEN, data={health.CAUSE: "command.release"}))
    events = sorted([(at(woke), 0, None) for woke, *_ in REPLAY] +
                    [(at(done), 1, r) for r in REPLAY if (done := r[1]) is not None], key=lambda e: e[:2])
    for n, _, r in events:                      # each wake's pass, and each sort, at its own time
        if r is None:
            reactions.run(board, pol, led, reg, mins(n), "wake", control_issue=CONTROL)
            continue
        _, _, kind, key, how, act, says, refused = r
        got = heal(pol, reg, led, board, n, issue=key, finding=kind, sort=how, says=says,
                   **({"act": act} if act else {}))
        if refused:
            assert got.error and got.text.startswith(f"Refused, nothing changed: {refused}"), got.text
            got = heal(pol, reg, led, board, n, issue=key, finding=kind, sort="upkeep", act=FIX[kind], says=says)
        assert not got.error, (r, got.text)
    said = next(w[2] for w in board.woken if w[0] == "STK-3672")
    assert "What raised it: `command.release` refused it: `release` refused: STK-3672's shape phase does not end " \
           "until what it produces is on the record." in said
    assert board.meta == [("STK-5027", {"waiting_on": "2026-12-10: Waits on the Lander's weekly usage limit, which "
                                                      "resets 10 December 00:00 UTC."}),
                          ("STK-5027", {"waiting_on": "2026-12-10: Waits until 2026-12-10 00:00 UTC, when the "
                                                      "Lander's weekly usage limit resets"}),
                          ("STK-5141", {"after": "STK-5142", "waiting_on": ""}),      # its own item its after
                          ("STK-5129", {"after": "STK-5184", "waiting_on": ""}),
                          ("STK-4677", {"waiting_on": "2026-12-08 09:00 UTC: waits on the factory's passes to share "
                                                      "STK-5200's builds"}),
                          ("STK-5216", {"after": ""}),       # its parent out of its after
                          ("STK-4677", {"waiting_on": "Waits on a person's `release` of STK-5235, then STK-5227"})]
    reactions.run(board, pol, led, reg, mins(at("12-08 23:00")), "wake", control_issue=CONTROL)
    again = [w for w in board.woken if w[2].startswith("No sort was recorded on it since your wake at ")]
    assert sorted(w[0] for w in again) == sorted([CONTROL, "STK-3672", "STK-4817", "STK-4959", "STK-4971"])
    reactions.run(board, pol, led, reg, mins(at("12-09 09:00")), "wake", control_issue=CONTROL)
    assert len([w for w in board.woken if w[2].startswith("No sort was recorded")]) == 5     # once more, never again
    lines = {k: notify._digest_line(led.get(rid), pol) for k, rid in rids.items()}
    assert sorted(k for k, line in lines.items() if "Its wakes went unsorted" in line) == sorted(
        (kind, key) for _, _, kind, key, how, *_ in REPLAY if how is None)
    assert lines["refused", "STK-3672"].endswith("Its wakes went unsorted: the doctor role, woken twice, recorded no "
                                                 "sort. For the owner.")


# --- the finding the wake named (STK-5340) ----------------------------------------------------------------------------
def went_on_at(led, kind: str, key: str, woke: str, by: str = "") -> str:
    """A finding of `kind` about `key` that went on to the doctor a minute before `woke` by row `by` (else the row named
    for its kind), as the replay above puts one: its row id."""
    rid = found(led, kind, f"board:{key}", at(woke) - 60)
    row = led.get(rid)
    row.state, row.data["escalated"] = "escalated", {"at": mins(at(woke) - 1).isoformat(), "roles": ["doctor"],
                                                     "by": by or kind, "rights": ["owner"], "woke": []}
    led.put(row)
    return rid


def cleared(led, rid: str, n: float) -> None:
    """The watch's pass at minute `n` finds finding `rid` no more, as core.health `keep` resolves it."""
    row = led.get(rid)
    was = row.state
    row.state, row.updated, row.closed, row.outcome = health.RESOLVED, mins(n), mins(n), health.RESOLVED
    led.put(row)
    led.record(Transition(rid, mins(n), health.RESOLVED, "mandately", "bot", from_state=was, event=f"{rid}#cleared",
                          rule=health.CLEARED, reason="The watch's pass finds it no more."))


def test_stk_5340_the_doctor_s_sort_lands_on_the_finding_its_wake_named_never_one_left_on_the_issue(tmp_path):
    """STK-5255 on 2026-12-08: its `refused` finding went on at 15:31, its `stale_waits` one at 21:26, and the doctor,
    woken on that one, sorted it `upkeep` `clear wait` at 21:27, after it cleared. The tool took the `refused` finding,
    the one left on the issue, and refused: "`clear wait` is not yours to do on `refused`". It now refuses saying the
    one the wake named cleared, named or not, and sorts the other only when that one is named."""
    pol, reg = team(tmp_path, None)
    led, board = ledger(), Clinic()
    issue(led, CONTROL, metadata={})
    issue(led, "STK-5255", metadata={"waiting_on": "STK-5200 to land"})
    refused = went_on_at(led, "refused", "STK-5255", "12-08 15:31")
    reactions.run(board, pol, led, reg, mins(at("12-08 15:31")), "wake", control_issue=CONTROL)
    reactions.run(board, pol, led, reg, mins(at("12-08 16:40")), "wake", control_issue=CONTROL)   # unsorted: again
    stale = went_on_at(led, "stale_waits", "STK-5255", "12-08 21:26")
    reactions.run(board, pol, led, reg, mins(at("12-08 21:26")), "wake", control_issue=CONTROL)
    assert [w[0] for w in board.woken] == ["STK-5255"] * 3
    assert f"Name it in the `heal` tool's `finding`: `{stale}`. By hand, its row lets you `clear wait`." \
        in board.woken[-1][2]
    cleared(led, stale, at("12-08 21:27"))
    for named in ({}, {"finding": "stale_waits"}, {"finding": stale}):
        r = heal(pol, reg, led, board, at("12-08 21:27") + 0.5, issue="STK-5255", sort="upkeep", act="clear wait",
                 says="STK-5200 landed, so the wait's reason ended.", **named)
        assert r.error and r.text == (
            "Refused, nothing changed: the `stale_waits` finding on STK-5255 cleared at 21:27 UTC on 8 December: the "
            "watch finds it no more, so nothing is left to sort on it. No other finding is sorted in its place: name "
            f"one in `finding` to sort it, `{refused}`."), (named, r.text)
    assert sorts(led, refused) == sorts(led, stale) == [] and board.meta == []
    row = led.get(stale)                        # it comes back, a new spell that no heal failed on yet
    row.state, row.closed, row.outcome = "open", None, None
    row.data.pop("escalated")
    led.put(row)
    r = heal(pol, reg, led, board, at("12-08 21:40"), issue="STK-5255", sort="upkeep", act="clear wait", says="Again.")
    assert r.error and r.text.startswith("Refused, nothing changed: the `stale_waits` finding on STK-5255 is `open` "
                                         "now, not escalated: a heal of its row acts on it first"), r.text
    assert sorts(led, refused) == []
    r = heal(pol, reg, led, board, at("12-08 21:41"), issue="STK-5255", finding="refused", sort="upkeep",
             act="wake Conductor", says="The refusal of 15:31 stands: STK-5255 waits for you.")
    assert not r.error and r.data["finding"] == refused and len(sorts(led, refused)) == 1
    other = went_on_at(led, "refused", "STK-5256", "12-08 21:50")
    issue(led, "STK-5256", metadata={})
    reactions.run(board, pol, led, reg, mins(at("12-08 21:50")), "wake", control_issue=CONTROL)
    r = heal(pol, reg, led, board, at("12-08 21:51"), issue="STK-5256", sort="upkeep", act="wake Conductor",
             says="STK-5256 waits for you.")        # one wake, one finding: no name needed, as before
    assert not r.error and r.data["finding"] == other


KICK = """commands:
  pr_reopen: {run: "tools/pr.sh reopen {issue}", object: [ci_unstarted], undo: true, why: it starts its CI again}
heals:
  ci_kick: {when: [finding_open, finding is ci_unstarted, not paused, not on_hold], then: run pr_reopen, verify_min: 30,
            why: its CI never started, escalate: [doctor, owner], by_hand: [rerun check], clears_by: [run pr_reopen]}
  crack: {when: [finding_open, finding is cracks], then: escalate, why: work nobody moves, escalate: [doctor, owner],
          by_hand: [clear wait, wake Conductor], clears_by: [clear wait]}
"""


def test_stk_5340_no_wake_offers_a_by_hand_act_the_heal_tool_refuses(tmp_path):
    """A team's `ci_kick` row kept `by_hand: [rerun check]` beside `clears_by: [run pr_reopen]`: its wake offered
    `rerun check`, which the tool refuses as clearing nothing. A row's acts by hand are those its `clears_by` takes,
    on every row: the default pack's, and a team's of ci_kick's shape."""
    pol, reg = team(tmp_path, KICK)
    for row in [*pol.heals, *team(tmp_path / "pack", None)[0].heals]:
        for act in heals.by_hand(row):
            assert heals._act(act, row, row.kinds[0] if row.kinds else "other") == act, (row.name, act)
    got = {r.name: heals.by_hand(r) for r in pol.heals}
    assert (got["ci_kick"], got["crack"]) == ((), ("clear wait",))
    led, board = ledger(), Clinic()
    issue(led, CONTROL, metadata={})
    issue(led, "WX-1", metadata={})
    went_on_at(led, "ci_unstarted", "WX-1", "12-08 10:00", by="ci_kick")
    reactions.run(board, pol, led, reg, mins(at("12-08 10:00")), "wake", control_issue=CONTROL)
    [(_, _, said)] = board.woken
    assert "rerun check" not in said and said.endswith(
        "Name it in the `heal` tool's `finding`: `finding:ci_unstarted:board:WX-1`. Its row lets you do nothing by "
        "hand: sort it `person` or `defect`. What clears it: `run pr_reopen`; else `person` or `defect`.")
    r = heal(pol, reg, led, board, at("12-08 10:05"), issue="WX-1", sort="upkeep", act="rerun check", says="Again.")
    assert r.error and "`rerun check` does not clear `ci_unstarted`" in r.text
    went_on_at(led, "cracks", "WX-1", "12-08 10:10", by="crack")
    reactions.run(board, pol, led, reg, mins(at("12-08 10:10")), "wake", control_issue=CONTROL)
    assert board.woken[-1][2].endswith("By hand, its row lets you `clear wait`. What clears it: `clear wait`; else "
                                       "`person` or `defect`.")      # `wake Conductor` clears nothing: not offered
