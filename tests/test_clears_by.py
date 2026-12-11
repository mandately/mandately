"""What clears each kind of finding (STK-5364): every act a default pack row's `clears_by` names is proven to clear its
kind, on a made ledger where the watch finds it. STK-5255's replay checked only that the `heal` tool takes or refuses a
sort, never that the finding then goes: on 2026-12-10 `late` took `look again`, which keeps no read of late work, and
`word_runs`, a count of the day's runs, took `wake Conductor` and stood 23 hours.

Each case (`proves`) builds a ledger the watch's pass finds the kind on (core.health `check`), keeps the finding as the
pass does (core.health `keep`), sends it on to the doctor by its row, and sorts it by hand through the `heal` tool, as
the doctor does: an act of the row's `clears_by`, or a `wait` naming what ends it. The board here keeps what the act
writes, as the watch's next read of the board would (`Board`). A wake hands the finding to the role it wakes, so its
case is that role's run doing the one move the wake asks of it, on the board; a `run <command>` is its job as the stack
runs it; a `look again` is the board read again (`Case.then`). Then the next pass finds nothing of the kind on that
subject. Each row's cases are built for the act they prove, so the act has something to do: the tool refuses one that
changes nothing. An act that did not clear its kind is out of its row, and the tool refuses it (`refuses`). Every name
and time here is made up for the test."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

import pytest

from mandately.core import engine, heals, health, notify, policy, reactions, roles
from mandately.core import waits as core_waits
from mandately.core.events import Actor, Event
from test_afterlift import CONDUCTOR
from test_doctor import MEDIC, Clinic, heal
from test_doctor import team as doctor_team
from test_heals import CONTROL, issue, ledger
from test_intake import mins

NOW = 600.0                                 # the minute each pass reads at: ten hours after the test's day starts
ENDS = "WX-99"                              # open work outside every case's lineage, which a `wait` names as its end
SAYS = f"Waits on {ENDS} to land."


class Board(Clinic):
    """test_doctor.py's board, whose writes reach the ledger as the watch's next read of the board keeps them: a mark
    set (its wait's words dated as core.intake `_waited` dates them), an issue closed through the engine."""

    def __init__(self, pol, led) -> None:
        super().__init__()
        self.pol, self.led, self.at = pol, led, mins(NOW)

    def set_metadata(self, ref, metadata):
        super().set_metadata(ref, metadata)
        row = self.led.get(f"board:{ref}")
        row.data["metadata"] = {**(row.data.get("metadata") or {}), **metadata}
        marks = core_waits._marks(self.pol)
        if {marks["waits_on"], marks["parked"]} & set(metadata):
            row.data[core_waits.SINCE] = self.at.isoformat()
        self.led.put(row)

    def close_issue(self, ref, status=None):
        super().close_issue(ref, status)
        move(self.pol, self.led, ref, status or "done", self.at)
        return True


@dataclass
class Case:
    """A ledger the watch finds `kind` on about `subject`, and how its acts are sorted: `issue`, the issue the `heal`
    tool is called on (the subject's own, else the control issue); `says`, the doctor's words for an act, by act;
    `then`, the move the woken role's run makes on the board, by wake, what a command's job does, by `run`, or what
    the next pass reads again of the board, by `look again`."""
    pol: policy.PolicySet
    reg: list
    led: object
    board: Board
    kind: str
    subject: str
    issue: str = ""
    says: dict[str, str] = field(default_factory=dict)
    then: dict[str, Callable[[], None]] = field(default_factory=dict)


def team(tmp_path, lifecycle: dict[str, str] | None = None):
    """The default pack, its doctor the agent Medic (test_doctor.py), with each `lifecycle` line replaced: (the rules,
    the register). The control issue and ENDS are open on the board."""
    pol, reg = doctor_team(tmp_path, None)
    if lifecycle:
        d = tmp_path / ".mandately-default"
        text = (d / "lifecycle.yml").read_text()
        for old, new in lifecycle.items():
            assert old in text, old
            text = text.replace(old, new)
        (d / "lifecycle.yml").write_text(text)
        pol, reg = policy.load(d), roles.load(d)
    return pol, reg


def start(tmp_path, lifecycle: dict[str, str] | None = None):
    """A made team and an empty ledger with the control issue and ENDS open: (the rules, the register, the ledger, the
    board)."""
    pol, reg = team(tmp_path, lifecycle)
    led = ledger()
    issue(led, CONTROL, metadata={})
    issue(led, ENDS, metadata={})
    return pol, reg, led, Board(pol, led)


def move(pol, led, key: str, to: str, at=None, who: Actor = CONDUCTOR) -> None:
    """Issue `key` moved to state `to` on the board, as the engine keeps the board's event."""
    row = led.get(f"board:{key}")
    at = at or mins(NOW)
    engine.apply(Event("board", "issue.status", at, key, who, {"from": row.state, "to": to},
                       id=f"{key}:{to}@{at.isoformat()}"), pol, led)


def found(c: Case, n: float = NOW) -> list[str]:
    """The subjects the watch's pass at minute `n` finds `c.kind` on."""
    return [u for f in health.check(c.pol, c.led, mins(n), mins(n) - health.WINDOW, register=c.reg)
            if f.kind == c.kind for u in f.units or [""]]


def row_of(pol, name: str):
    return next(r for r in pol.heals if r.name == name)


def went_on(c: Case, by: str) -> str:
    """The finding kept by the watch's pass at NOW, and sent on to the doctor by row `by`, as core.heals `escalate`
    sends it: its row id."""
    health.keep(c.pol, c.led, mins(NOW), register=c.reg)
    rid = health.finding_id(c.kind, c.subject)
    row = c.led.get(rid)
    assert row is not None and row.closed is None, rid
    row.state, row.data["escalated"] = health.ESCALATED, {"at": mins(NOW).isoformat(), "roles": ["doctor"], "by": by,
                                                          "rights": ["owner"], "woke": []}
    c.led.put(row)
    return rid


def sort(c: Case, by: str, act: str, n: float = NOW + 1):
    """The doctor's `heal` call on the finding row `by` sent on: `act` by hand, or `wait` (the tool's answer)."""
    rid = health.finding_id(c.kind, c.subject)
    key = c.issue or c.subject.removeprefix("board:") or CONTROL
    how = {"sort": "wait"} if act == "wait" else {"sort": "upkeep", "act": act}
    return heal(c.pol, c.reg, c.led, c.board, n, issue=key, finding=rid, says=c.says.get(act, SAYS), **how)


def proves(c: Case, by: str, act: str) -> None:
    """Row `by`'s act `act` clears the finding of case `c`: the watch finds it, the tool takes the act, a wake's role
    makes its move, and the next pass finds it no more and resolves its row."""
    assert c.subject in found(c), (c.kind, c.subject, found(c))
    rid = went_on(c, by)
    got = sort(c, by, act)
    assert not got.error, got.text
    if act.startswith("wake "):
        assert c.board.woken and c.board.woken[-1][1] != MEDIC.id, c.board.woken
    if act.startswith(("wake ", "run ")) or act in c.then:
        c.then[act]()
    assert c.subject not in found(c, NOW + 2), (by, act, found(c, NOW + 2))
    health.keep(c.pol, c.led, mins(NOW + 2), register=c.reg)
    assert c.led.get(rid).closed is not None, (by, act)


def refuses(c: Case, by: str, act: str) -> None:
    """Row `by` names no `act` that clears the finding of case `c` any more: the tool refuses it, saying so, and nothing
    is sorted."""
    assert c.subject in found(c), (c.kind, c.subject, found(c))
    rid = went_on(c, by)
    got = sort(c, by, act)
    assert got.error and got.text.startswith(f"Refused, nothing changed: `{act}` does not clear `{c.kind}`"), got.text
    assert not c.led.get(rid).data["escalated"].get("sorted")


# --- the cases, by default row --------------------------------------------------------------------------------------
def late(tmp_path, act: str) -> Case:
    """WX-1 in review three hours, past a one-hour limit."""
    pol, reg, led, board = start(tmp_path, {"in_review: {owner: reviewer, category: started}":
                                            "in_review: {owner: reviewer, timeout_h: 1}"})
    engine.apply(Event("board", "issue.created", mins(NOW - 300), "WX-1", CONDUCTOR, {"status": "todo"},
                       id="WX-1:created"), pol, led)
    move(pol, led, "WX-1", "in_review", mins(NOW - 180))
    return Case(pol, reg, led, board, "late", "board:WX-1",
                then={"wake Conductor": lambda: move(pol, led, "WX-1", "done")})


CASES: dict[str, Callable] = {"late": late}
PACK = policy.load(policy.DEFAULT_PACK)
# what `late` named that clears nothing (STK-5364), and why
REFUSED = {("late", "look again"): "Mandately keeps no read of late work to drop: on 2026-12-10 05:03 it was taken on "
                                   "STK-5027 as a fix by hand, and the finding went at 05:58 only as the run posted",
           ("late", "clear wait"): "a wait the watch reads holds work from being late, so a wait it can clear never "
                                   "hides late work"}


def pairs(cases: dict[str, Callable]) -> list[tuple[str, str]]:
    """Each (row, act) of the default pack's rows in `cases`, an act of the row's `clears_by`."""
    return [(by, act) for by in cases for act in row_of(PACK, by).clears_by or ()]


@pytest.mark.parametrize("by,act", pairs(CASES))
def test_each_act_its_row_names_clears_its_kind(tmp_path, by, act):
    proves(CASES[by](tmp_path, act), by, act)


@pytest.mark.parametrize("by,act", sorted(REFUSED))
def test_each_act_that_cleared_nothing_is_out_of_its_row_and_refused(tmp_path, by, act):
    refuses(CASES[by](tmp_path, act), by, act)


def test_every_act_of_every_default_row_has_its_case_and_every_row_names_what_clears_it():
    """Each row of the default pack names its `clears_by`, empty where nothing done by hand clears its kind, and each
    act of it has a case that proves it (this file and test_clears_by_*.py): those of `other_kinds`'s kinds and of the
    rows that took some of them, `moves` and `counts`, are in test_clears_by_other_*.py."""
    import test_clears_by_asks
    import test_clears_by_flow
    import test_clears_by_waits
    cases = {**CASES, **test_clears_by_asks.CASES, **test_clears_by_flow.CASES, **test_clears_by_waits.CASES}
    rows = {r.name: r for r in PACK.heals}
    assert [n for n, r in rows.items() if r.clears_by is None] == []
    assert sorted(set(rows) - set(cases)) == ["counts", "moves", "other_kinds"]
    assert [r.clears_by for n, r in rows.items() if n in ("counts", "other_kinds")] == [(), ()]
    for by, r in rows.items():
        assert set(heals.by_hand(r)) <= set(r.clears_by), by     # a wake offers only what clears


# --- the record's two instances (STK-5241's class 3, read on STK-5341, 2026-12-08 22:26 to 12-10 09:46 UTC) ---------
OLD_LATE = """heals:
  late:
    when: [finding_open, finding is late, not paused, not on_hold]
    then: escalate
    why: work past its time limits that no rule moves
    after_min: 60
    escalate: [doctor, owner]
    by_hand: [wake Conductor, clear wait, look again]
    clears_by: [wake Conductor, clear wait, look again, wait]
"""


def test_stk_5027_look_again_on_late_work_is_refused_naming_the_wait_that_clears_it(tmp_path):
    """`finding:late:board:STK-5027`, sorted `look again` on 2026-12-10 05:03: it keeps no read, so it dropped nothing,
    and the tool recorded it as a fix by hand. A `wait` on the Lander's run would have cleared it. The default pack's
    row names it no more; under a team's row that still does (the pack's of that day), the tool refuses it as an act
    that changes nothing, naming what clears it. Neither sorts anything."""
    c = late(tmp_path / "pack", "look again")
    went_on(c, "late")
    got = sort(c, "late", "look again")
    assert got.error and got.text == ("Refused, nothing changed: `look again` does not clear `late`: its row `late` "
                                      "clears it by `wake Conductor` and `wait`. Sort it so, or `person` or `defect` "
                                      "when none of them fits.")
    c = late(tmp_path / "old", "look again")
    d = tmp_path / "old" / ".mandately-default"
    (d / "heals.yml").write_text(OLD_LATE)
    c.pol = policy.load(d)
    rid = went_on(c, "late")
    got = sort(c, "late", "look again")
    assert got.error and got.text == (
        "Refused, nothing changed: `look again` changes nothing on `late`: Mandately keeps no read of it, so there is "
        "nothing to look up again. Its row `late` clears it by `wake Conductor`, `clear wait` and `wait`. Sort it so, "
        "or `person` or `defect` when none of them fits.")
    assert not c.led.get(rid).data["escalated"].get("sorted") and c.board.meta == []
    assert not sort(c, "late", "wait").error and c.subject not in found(c, NOW + 2)


def test_an_act_that_has_nothing_to_do_is_refused_and_never_recorded_as_a_fix(tmp_path):
    """`clear wait` on work its row clears so, with no wait on it: the act changes nothing, so the tool refuses it,
    naming the row's other acts, where until STK-5364 it was recorded as a fix by hand."""
    from test_clears_by_waits import stuck
    c = stuck(tmp_path, "drop above")             # its `after` names the work above it, and it has no wait
    rid = went_on(c, "stuck")
    got = sort(c, "stuck", "clear wait")
    assert got.error and got.text == (
        "Refused, nothing changed: `clear wait` changes nothing on `stuck`: WX-2 has no `waiting_on` mark, so there is "
        "no wait to clear. Its row `stuck` clears it by `wake Conductor` and `drop above`. Sort it so, or `person` or "
        "`defect` when none of them fits.")
    assert not [t for t in c.led.transitions(rid) if t.data.get("hand")]


def test_stk_5294_a_count_of_the_last_day_wakes_no_doctor_and_goes_to_the_owners_digest(tmp_path):
    """`finding:word_runs:board:STK-5294/runs/...` was sorted `wake Conductor` on 2026-12-09 09:02 and stood 23 hours:
    it counts the runs a word woke that read their brief in the last day, so no act clears it, only the day's end. The
    row `counts` sends it on to the owner's daily digest an hour on, and wakes no doctor, so nobody sorts it; a `wait`
    is refused on it like any act."""
    from test_clears_by_other_work import word_runs
    c = word_runs(tmp_path, "wait")
    health.keep(c.pol, c.led, mins(NOW), register=c.reg)
    rid = health.finding_id(c.kind, c.subject)
    for n in (NOW, NOW + 61, NOW + 122, NOW + 183):
        health.keep(c.pol, c.led, mins(n), register=c.reg)
        reactions.run(c.board, c.pol, c.led, c.reg, mins(n), "wake", control_issue=CONTROL)
    row = c.led.get(rid)
    assert row.state == health.ESCALATED and row.closed is None
    assert (row.data["escalated"]["by"], row.data["escalated"]["roles"], row.data["escalated"]["rights"]) == (
        "counts", [], ["owner"])
    assert c.board.woken == []
    _, text = notify.digest(c.pol, c.led, mins(24 * 60))
    assert "`word_runs` since 16 November 2026" in text
    got = sort(c, "counts", "wait", NOW + 184)
    assert got.error and "its row `counts` names nothing done by hand that clears it" in got.text
