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

import pytest

from mandately.core import control, engine, heals, notify, policy, reactions, roles, tools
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
    r = heal(pol, reg, led, board, 10, issue="WX-1", sort="defect",
             says="Escape class: repeated (WX-1, WX-8) -> heals.yml: a wait on a landed change")
    assert not r.error and r.text.startswith("Doctor sorted `cracks` as a defect: Escape class: repeated (WX-1, WX-8)")
    _, text = notify.digest(pol, led, mins(24 * 60))
    assert "Doctor says it is a defect: Escape class: repeated (WX-1, WX-8)" in text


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
    its `give work`: work an agent can take is woken for its role; a slot held by work that waits on no agent is freed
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
    """STK-4672's finding as the watch keeps it, about an agent and no issue, on the default pack's own rows: `give
    work`, then `idle_wake` half an hour on, then the doctor on the control issue. What their `by_hand` names it may do
    (a wake goes to the control issue, as the row's own wake does); what they do not name is refused; a hold a person
    set is never lifted by hand and goes to the digest in the doctor's words."""
    pol, reg = team(tmp_path, None)
    led, board = ledger(), Clinic()
    issue(led, CONTROL)
    assert {r.name: heals.by_hand(r) for r in pol.heals if "idle_with_work" in r.kinds and not policy.catches(r)} == {
        "idle_with_work": ("wake Conductor", "clear wait"), "idle_wake": ("wake Conductor", "clear wait")}
    subject = f"agent:{BUILDER.id}"
    rid = found(led, "idle_with_work", subject, role="Builder", slots=[], why="WX-31 can be given now")

    def run(n: float) -> dict:
        return reactions.run(board, pol, led, reg, mins(n), "wake", control_issue=CONTROL).done
    assert run(1) == {"finding.open": 1} and heals.verify(pol, led, reg, mins(2)) == (0, 0)    # give work
    assert run(31) == {"finding.open": 1} and board.woken[-1][:2] == (CONTROL, CONDUCTOR.id)   # idle_wake
    assert heals.verify(pol, led, reg, mins(92)) == (1, 1) and led.get(rid).state == "escalated"
    assert run(93) == {"finding.escalated": 1} and board.woken[-1][:2] == (CONTROL, MEDIC.id)
    r = heal(pol, reg, led, board, 94, issue=CONTROL, sort="upkeep", act="wake Conductor", says="WX-31 waits for you.")
    assert not r.error and r.text == f"Woke Conductor on {CONTROL}: WX-31 waits for you."
    assert board.woken[-1] == (CONTROL, CONDUCTOR.id, "WX-31 waits for you.")
    r = heal(pol, reg, led, board, 95, issue=CONTROL, sort="upkeep", act="look again", says="A cached miss.")
    assert r.error and r.text == ("Refused, nothing changed: `look again` is not yours to do on `idle_with_work`: its "
                                  "row `idle_wake` lets a role do `wake Conductor` and `clear wait`. Sort it `wait`, "
                                  "`person` or `defect` instead.")
    led.set_mark(control.MARK, CONTROL)                     # Bo's `hold` on the control issue, as the watch reads it
    led.record(Transition(f"board:{CONTROL}", mins(96), "todo", BO, "person", from_state="todo", event="hold@96",
                          verdict="proceed", rule=control.HOLD))
    r = heal(pol, reg, led, board, 97, issue=CONTROL, sort="upkeep", act="wake Conductor", says="WX-31 waits.")
    assert r.error and r.text.startswith("Refused, nothing changed: a hold a person set stands on it: ")
    heal(pol, reg, led, board, 98, issue=CONTROL, sort="person", says="Bo's hold keeps the Builder's work back")
    assert [s["act"] for s in led.get(rid).data["escalated"]["sorted"]] == ["wake Conductor", ""]
    assert heals.people_at(led.get(rid)) == mins(98) and len(board.woken) == 3
    _, text = notify.digest(pol, led, mins(24 * 60))
    assert (f"- {subject}: `idle_with_work` since 16 November 2026 09:00 UTC. 2 heals did not hold, the last "
            "`idle_wake`. Woke the doctor role first. What holds it: WX-31 can be given now. Doctor says: Bo's hold "
            "keeps the Builder's work back. For the owner.") in text.splitlines()
