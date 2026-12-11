"""Verify and escalate (STK-4542, core.heals `verify`, `escalate`, `passed_on`; core.notify `digest`): the job model at
the level of the system. A finding a heal fixed resolves on the next pass with no person; one still there after its
row's `max` heals is escalated once a spell, to the doctor role the register names (woken through the reactions
executor, `finding.escalated`; nobody when the register names none) and then to the people with the row's right, in
one daily digest through `notify`, never one notice a finding.

On a made team: the default pack's rules and register, a doctor role of the test's own, a board in memory, finding rows
put on the ledger as the watch's pass keeps them; the last cases run the default pack's own rows through the watch's
passes. Every name and time here is made up for the test."""
from __future__ import annotations

from datetime import timedelta

from mandately.core import health, heals, notify, policy, reactions, roles, watch
from mandately.core.events import Actor
from mandately.core.ledger import SQLiteLedger
from test_afterlift import CONDUCTOR, REG
from test_heals import CONTROL, Healing, found, issue, ledger, moves
from test_heals import team as heals_team
from test_intake import AGENT, T0, filed, mins

DOCTOR = Actor("agent-doctor", "Doctor", "agent")
DOCTOR_ROLE = roles.Role("roles/doctor.md", "Doctor", "sorts what no heal fixed", ("read", "ask"), "", agent="Doctor")
NO_DOCTOR = [r for r in REG if r.name != "Doctor"]       # the default register, its Doctor retired
WITH_DOCTOR = [*NO_DOCTOR, DOCTOR_ROLE]
ROWS = """heals:
  wait: {when: [finding_open, finding is cracks], then: clear wait, why: a stale wait, max: 2,
         escalate: [doctor, owner]}
  late: {when: [finding_open, finding is late], then: escalate, why: late work, after_min: 30,
         escalate: [doctor, owner]}
"""


class Doctoring(Healing):
    """test_heals.py's board, which also knows the doctor's agent."""

    def people(self):
        return [*super().people(), DOCTOR]


class Chat:
    """A team chat that keeps what it was sent."""
    name, writes = "team", True

    def __init__(self) -> None:
        self.got: list = []

    def push(self, notice) -> None:
        self.got.append(notice)


def team(tmp_path, text: str | None = ROWS) -> policy.PolicySet:
    """test_heals.py's made team, the doctor's agent named in people.yml."""
    pol = heals_team(tmp_path, text)
    d = tmp_path / ".mandately-default"
    (d / "people.yml").write_text((d / "people.yml").read_text().replace(
        f"agents: [agent-claude, {CONDUCTOR.id}]", f"agents: [agent-claude, {CONDUCTOR.id}, {DOCTOR.id}]"))
    return policy.load(d)


def heal(pol, led, board, n: float, register=WITH_DOCTOR) -> reactions.Result:
    return reactions.run(board, pol, led, register, mins(n), "wake", control_issue=CONTROL)


def still_there(pol, led, n: float, register=WITH_DOCTOR) -> tuple[int, int]:
    """A pass at minute `n` whose `keep` finds every open finding again: what `verify` reads then."""
    return heals.verify(pol, led, register, mins(n))


def test_a_healed_finding_resolves_on_the_next_pass_with_no_person(tmp_path):
    pol, led, board = team(tmp_path), ledger(), Doctoring()
    issue(led, "WX-1", metadata={"waiting_on": "Ann: the copy"})
    rid = found(led, "cracks", "board:WX-1")
    assert heal(pol, led, board, 1).done == {"finding.open": 1}
    assert still_there(pol, led, 1) == (0, 0)                   # healed in this pass: the next one reads it
    health.keep(pol, led, mins(2))                              # the next pass finds it no more
    assert still_there(pol, led, 2) == (0, 0)
    row = led.get(rid)
    assert (row.state, row.closed is not None) == ("resolved", True)
    assert [to for _, to, _ in moves(led, rid)] == ["healing", "verifying", "resolved"]
    assert board.woken == [] and notify.digest(pol, led, mins(24 * 60)) is None     # nobody woken, nobody told


def test_a_heal_that_fails_max_times_escalates_once_a_spell(tmp_path, monkeypatch):
    pol, led, board = team(tmp_path), ledger(), Doctoring()
    issue(led, "WX-1", metadata={"waiting_on": "Ann: the copy"})
    rid = found(led, "cracks", "board:WX-1")
    heal(pol, led, board, 1)
    assert still_there(pol, led, 2) == (1, 0)                   # heal 1 of 2 did not hold: healed again
    row = led.get(rid)
    assert (row.state, row.data["streak"], row.data["failing_since"]) == ("open", 1, mins(2).isoformat())
    assert heal(pol, led, board, 3).done == {"finding.open": 1}
    assert still_there(pol, led, 4) == (1, 1)                   # heal 2 of 2: escalated
    row = led.get(rid)
    assert (row.state, row.data["streak"], row.data["failing_since"]) == ("escalated", 2, mins(2).isoformat())
    assert row.data["escalated"] == {"at": mins(4).isoformat(), "by": "wait", "roles": ["doctor"],
                                     "rights": ["owner"], "woke": [], "verify_min": 0, "people_at": None}
    assert list(led.transitions(rid))[-1].reason == (
        "2 heals did not hold since 09:02 UTC on 16 November. It goes to the doctor role and the people who hold "
        "`owner`, in that order.")
    assert still_there(pol, led, 5) == (0, 0) and heal(pol, led, board, 5).done == {"finding.escalated": 1}
    assert board.woken == [("WX-1", DOCTOR.id, "The watch finds cracks on WX-1 since 09:00 UTC on 16 November, and 2 "
                            "heals did not hold, the last `wait`. It has stood 5 min, with too little history for a "
                            "normal time. Sort it within your rights: record a real wait, do the upkeep, or say on it "
                            "what needs a person. Name it in the `heal` tool's `finding`: `finding:cracks:board:WX-1`. "
                            "By hand, its row lets you `clear wait`.")]
    assert heals.people_at(led.get(rid)) == mins(5)             # its people read it from the doctor's wake on
    for n in (6, 30, 90, 120):                                  # once a spell: no second escalation, and one more
        assert still_there(pol, led, n) == (0, 0) and heal(pol, led, board, n).done == (   # wake an hour on, as the
            {"finding.escalated": 1} if n == 90 else {})       # doctor recorded no sort (STK-5255)
    assert board.woken[-1][2].startswith("No sort was recorded on it since your wake at 09:05 UTC on 16 November")
    assert [to for _, to, rule in moves(led, rid) if rule in (heals.ESCALATED, heals.PASSED_ON)] == \
        ["escalated", "escalated", "escalated"]

    row = led.get(rid)                                          # it clears, and comes back: a new spell
    row.state, row.closed, row.outcome = "resolved", mins(100), "resolved"
    led.put(row)
    monkeypatch.setattr(health, "check", lambda *a, **k: [health.Finding("cracks", 1, ["board:WX-1"])])
    health.keep(pol, led, mins(120))                            # as the pass that finds it again opens it
    assert "escalated" not in led.get(rid).data and led.get(rid).data["spell"] == 2
    heal(pol, led, board, 121)
    still_there(pol, led, 122)
    heal(pol, led, board, 123)
    assert still_there(pol, led, 124) == (1, 1) and heal(pol, led, board, 125).done == {"finding.escalated": 1}
    assert len(board.woken) == 3


def test_a_register_with_no_doctor_passes_it_by_and_its_people_read_it_at_once(tmp_path):
    pol, led, board = team(tmp_path), ledger(), Doctoring()
    issue(led, "WX-1", metadata={"waiting_on": "Ann: the copy"})
    rid = found(led, "cracks", "board:WX-1")
    for n in (1, 3):
        heal(pol, led, board, n, NO_DOCTOR)
        still_there(pol, led, n + 1, NO_DOCTOR)
    row = led.get(rid)
    assert row.state == "escalated" and row.data["escalated"]["roles"] == []
    assert heals.people_at(row) == mins(4)
    assert list(led.transitions(rid))[-1].reason.endswith(
        "It goes to the people who hold `owner`. Your register has no role `doctor` an agent acts as, so it is "
        "passed by.")
    assert heal(pol, led, board, 5, NO_DOCTOR).done == {} and board.woken == []      # a no-op: nobody is woken


def test_the_default_packs_doctor_with_no_agent_on_the_board_is_passed_by_so_its_people_read_it(tmp_path):
    """The default register names a Doctor (STK-4543): on a board with no agent of its name, the finding goes straight
    to its people, as with no doctor at all, never held behind a wake that fails on every pass."""
    pol, led, board = team(tmp_path), ledger(), Healing()
    issue(led, "WX-1", metadata={"waiting_on": "Ann: the copy"})
    rid = found(led, "cracks", "board:WX-1")
    for n in (1, 3):
        heal(pol, led, board, n, REG)
        heals.verify(pol, led, REG, mins(n + 1), board)
    row = led.get(rid)
    assert any(r.name == "Doctor" and r.agent for r in REG)
    assert row.state == "escalated" and row.data["escalated"]["roles"] == []
    assert heals.people_at(row) == mins(4)
    assert list(led.transitions(rid))[-1].reason.endswith(
        "It goes to the people who hold `owner`. No agent on your board acts as `doctor`, so it is passed by.")
    assert heal(pol, led, board, 5, REG).done == {} and board.woken == []


def test_a_row_that_does_escalate_sends_its_finding_on_after_its_minutes(tmp_path):
    pol, led, board = team(tmp_path), ledger(), Doctoring()
    issue(led, "WX-8")
    rid = found(led, "late", "board:WX-8")
    assert heal(pol, led, board, 10).done == {}                 # `after_min` 30
    assert heal(pol, led, board, 30).done == {"finding.open": 1, "finding.escalated": 1}     # on, and the doctor woken
    row = led.get(rid)
    assert (row.state, row.data["attempts"], row.data["escalated"]["by"]) == ("escalated", 0, "late")
    assert [t.reason for t in led.transitions(rid)][0].startswith("Nothing fixes late by rule. It goes to the doctor")
    assert heal(pol, led, board, 31).done == {}
    assert board.woken[0][:2] == ("WX-8", DOCTOR.id) and "no rule fixes it" in board.woken[0][2]


def test_two_escalations_in_a_day_make_one_digest_through_notify(tmp_path):
    pol, led, board = team(tmp_path), ledger(), Doctoring()
    for key, n in (("WX-1", 0), ("WX-2", 300)):                # 09:00 and 14:00 on 16 November
        issue(led, key, metadata={"waiting_on": "Ann: the copy"})
        found(led, "cracks", f"board:{key}", n)
        heal(pol, led, board, n + 1)
        still_there(pol, led, n + 2)
        heal(pol, led, board, n + 3)
        still_there(pol, led, n + 4)
        heal(pol, led, board, n + 5)                            # the doctor woken: its people read it from here
    rid = found(led, "cracks", "board:WX-3", 400)               # one that cleared before the digest is left out
    row = led.get(rid)
    row.state, row.closed, row.data["escalated"] = "resolved", mins(500), {"people_at": mins(401).isoformat()}
    led.put(row)
    chat, conf = Chat(), notify.Settings()
    push = lambda n: [k for k in notify.run([chat], conf, pol, led, mins(n), True).pushed if "finding" in k]  # noqa: E731
    assert push(600) == []                                      # the day's digest is at 09:00
    assert push(24 * 60 + 1) == [f"team: finding.digest:{mins(24 * 60).isoformat()}"]
    chat.got = [n for n in chat.got if n.kind == "finding.digest"]
    assert chat.got[0].text == (
        "Mandately could not fix 2 findings by itself, as of 17 November 2026 09:00 UTC. Each waits for a person.\n"
        "- WX-1: `cracks` since 16 November 2026 09:00 UTC. 2 heals did not hold, the last `wait`. Woke the doctor "
        "role first. Its wakes went unsorted: the doctor role, woken twice, recorded no sort. For the owner.\n"
        "- WX-2: `cracks` since 16 November 2026 14:00 UTC. 2 heals did not hold, the last `wait`. Woke the doctor "
        "role first. For the owner.")
    assert push(24 * 60 + 30) == []                             # one a day
    assert push(48 * 60 + 1) == []                              # once a spell: told already


def test_the_digest_says_what_holds_a_finding_where_its_facts_name_it(tmp_path):
    """A finding whose facts carry `why`, such as the reason a person set that holds idle work, has it in its line."""
    pol, led, board = team(tmp_path, "heals:\n  slots: {when: [finding_open, finding is slots], then: escalate,\n"
                                      "         why: a slot held idle, escalate: [owner]}\n"), ledger(), Doctoring()
    issue(led, "WX-5")
    found(led, "slots", "board:WX-5", why="a `pause` on the control issue, said by Ann")
    heal(pol, led, board, 1)
    key, text = notify.digest(pol, led, mins(24 * 60))
    assert text.splitlines()[1] == ("- WX-5: `slots` since 16 November 2026 09:00 UTC. No rule fixes it. What holds "
                                    "it: a `pause` on the control issue, said by Ann. For the owner.")


def test_a_made_team_with_the_default_pack_sends_an_unhealed_finding_to_the_doctor_then_one_digest(tmp_path):
    """The default pack's `dated_after` row, through the watch's passes, on a board that takes the heal's write and
    never shows it back: the heal does not hold, the next pass escalates the finding, the one after wakes the doctor,
    and the next day's first pass after 09:00 tells the owner in one digest, with the second such finding of the day
    and WX-1's `unreleased_work`, which the row for a kind no other row reads sent on an hour on (STK-4996)."""
    pol = team(tmp_path, None)
    board = Doctoring([filed("WX-1", 0, "WX-1:f", metadata={"after": "WX-2, 2026-12-20"}, assignee=AGENT.id,
                             assignee_type="agent"), filed("WX-2", 0, "WX-2:f"),
                       filed("WX-3", 200, "WX-3:f", metadata={"after": "WX-2, 2026-12-24"})])
    led, chat = SQLiteLedger(), Chat()
    run = lambda n, first=False: watch.run_once(pol, led, board, start=T0 - timedelta(minutes=5) if first else None,  # noqa: E731
                                                now=mins(n), roles=WITH_DOCTOR, control_issue=CONTROL, chats=[chat])
    run(1, True)
    rid = health.finding_id("dated_after", "board:WX-1")
    assert led.get(rid).state == "open"
    run(2)
    assert led.get(rid).state == "verifying" and board.meta[0][0] == "WX-1"
    assert run(3).failed_heals == (1, 1)
    assert led.get(rid).state == "escalated" and board.woken == []
    run(4)
    assert [(ref, who) for ref, who, _ in board.woken] == [("WX-1", DOCTOR.id)]
    for n in (201, 202, 203, 204):                              # WX-3, the second of the day
        run(n)
    assert [ref for ref, *_ in board.woken] == ["WX-1", "WX-1", "WX-3"]    # WX-1's once more: no sort on it
    run(600)
    assert [n for n in chat.got if n.kind == "finding.digest"] == []
    run(24 * 60 + 1)
    digests = [n for n in chat.got if n.kind == "finding.digest"]
    assert len(digests) == 1 and digests[0].text.startswith("Mandately could not fix 3 findings by itself")
    assert [line.split(" since")[0] for line in digests[0].text.splitlines()[1:]] == [
        "- WX-1: `dated_after`", "- WX-3: `dated_after`", "- WX-1: `unreleased_work`"]
    assert [ref for ref, *_ in board.woken] == ["WX-1", "WX-1", "WX-3", "WX-3", "WX-1", "WX-1"]   # each once more
    run(24 * 60 + 2)
    assert len([n for n in chat.got if n.kind == "finding.digest"]) == 1
