"""The shift (STK-2762): agreed beforehand in shift.yml, raised by an event, ended on its exit or a person's word. While
it stands, admission takes the classes it keeps first, then the kinds of work it starts first; nothing else changes.

End to end through `watch.run_once` on test_plan_dispatch.py's Multica-shaped board, with test_incidents.py's alerts
in memory: WX-1 is the control issue, and an alert of severity `critical` is a sev 1 by the default pack's shift.yml.
Each request is released and planned into one item for the Builder, who takes one item at once."""
from __future__ import annotations

import dataclasses
import shutil
from datetime import timedelta

import pytest
import yaml

from conftest import OWN_RULES, aged, blanked, no_filing
from mandately.core import incident_reads
from mandately.core import control, dispatch, health, incidents, outcomes, policy, roles, selection, shift, watch
from mandately.core.ledger import SQLiteLedger, Transition
from mandately.core import lines as core_lines
from fake_http import T0
from test_incidents import FakeAlerts, alert
from test_plan_dispatch import ANN, PACKS, ROLE, Board, admitted, connect, given, request, selecting

CONTROL = "WX-1"
DEV = ("member", "u-dev")                   # a member people.yml gives no role
ALERTS = incidents.Settings("memory", project="Operations")


@pytest.fixture
def rules(tmp_path):
    d = tmp_path / ".mandately"
    shutil.copytree(PACKS / "default", d)
    (d / "people.yml").write_text(f"owner: [{ANN}]\nroles:\n  release: [{ANN}]\n  go: [{ANN}]\n  ship: [{ANN}]\n"
                                  "agents: [multica-agent:a-planner, multica-agent:a-builder, multica-agent:a-tester,"
                                  " mandately@wexby.example]\n")
    (d / "classes.yml").write_text((d / "classes.yml").read_text() + "released_with_parent: true\n")
    for name in ("Builder", "Tester"):
        (d / "roles" / f"{name.lower()}.md").write_text(ROLE.format(name=name))
    return d


def board() -> Board:
    b = Board()
    b.file("Control", "Where we steer Mandately.", {}, ("member", "u-ann"), key=CONTROL, status="todo")
    return b


def pass_(pol, reg, b: Board, led: SQLiteLedger, src: FakeAlerts | None = None, first: bool = False,
          writes: bool = True) -> watch.PassResult:
    b.tick()
    return watch.run_once(pol, led, connect(b, "mul_mand", writes), start=T0 - timedelta(minutes=5) if first else None,
                          now=T0 + timedelta(minutes=b.clock), roles=reg, control_issue=CONTROL, alerts=src,
                          incident=ALERTS)


def steps(led: SQLiteLedger) -> list[tuple[str, str]]:
    """(rule, reason) of each shift step on the control issue's row."""
    return [(t.rule, t.reason) for t in led.transitions(f"board:{CONTROL}") if t.rule.startswith("shift.")]


def posted(b: Board) -> list[str]:
    """What Mandately posted on the control issue."""
    return [body["content"] for m, p, _, body in b.sent if m == "POST" and p.endswith("/comments")
            and b.key_of(p.split("/")[3]) == CONTROL]


def firing() -> FakeAlerts:
    src = FakeAlerts()
    src.now = [alert()]                     # High error rate, critical
    return src


def three(pol, reg, b: Board) -> tuple[str, str, str]:
    """A feature, then a defect, then a risk, released and planned in that order."""
    return (request(pol, reg, b, "Signup page", {"kind": "feature"}),
            request(pol, reg, b, "Login fails on Safari", {"kind": "defect"}),
            request(pol, reg, b, "Rotate the leaked key", {"kind": "risk"}))


# --- raised by a sev 1, defects first, ended on its exit --------------------------------------------------------------
def test_a_sev_1_raises_the_shift_defects_start_first_and_it_ends_when_the_incident_resolves(rules):
    pol, reg = no_filing(policy.load(rules)), roles.load(rules)        # not about the filing check
    b, led, src = board(), SQLiteLedger(), firing()
    pass_(pol, reg, b, led, src, first=True)                # the incident opens at the end of the pass
    assert steps(led) == []
    feature, defect, risk = three(pol, reg, b)
    pass_(pol, reg, b, led, src)                            # the next pass raises the shift, before dispatch
    (inc,) = incidents.incidents(led)
    assert steps(led) == [("shift.raised", f"The shift starts: `sev1` raised it: the incident High error rate "
                                           "(critical). Defects and risks start first, `expedite` keeps its place, "
                                           "until the incident is resolved.")]
    (t,) = [t for t in led.transitions(f"board:{CONTROL}") if t.rule == shift.RAISED]
    assert t.event == f"shift:sev1:{inc.id}#raised" and t.actor == "mandately"
    assert given(b, defect) and not given(b, feature) and not given(b, risk)     # the Builder's one slot: the defect
    st = shift.standing(CONTROL, led, pol.shift)
    assert st.standing and st.starts_first == ("defect", "risk")

    src.now = []                                            # it stops firing: resolved after 2 quiet passes
    pass_(pol, reg, b, led, src)
    pass_(pol, reg, b, led, src)
    assert led.get(inc.id).state == "resolved" and len(steps(led)) == 1
    pass_(pol, reg, b, led, src)                            # the next pass reads the exit
    assert steps(led)[1] == ("shift.ended", "`sev1` reached its exit: the incident High error rate is resolved. The "
                                            "shift ends: admission goes back to its usual order.")
    assert not shift.standing(CONTROL, led, pol.shift).standing
    for _ in range(3):
        pass_(pol, reg, b, led, src)
    assert [r for r, _ in steps(led)] == ["shift.raised", "shift.ended"]     # each step once


def test_each_step_is_posted_on_the_control_issue_and_never_read_as_a_word(rules):
    pol, reg = policy.load(rules), roles.load(rules)
    b, led, src = board(), SQLiteLedger(), firing()
    pass_(pol, reg, b, led, src, first=True)
    pass_(pol, reg, b, led, src)
    step, ask = posted(b)                                   # the step's reason, then its one ask (core.zoom)
    assert step == f"{steps(led)[0][1]}\n\n{pol.signature}"    # Mandately's own note, signed (STK-3326)
    assert "ASK (decide): A shift started on [WX-1](/wexby/issues/WX-1)." in ask
    pass_(pol, reg, b, led, src)                            # the posts are read back as comments: no lever word
    assert not [t for t in led.transitions(f"board:{CONTROL}") if t.rule.startswith("control.")]
    assert len(posted(b)) == 2


def test_with_writes_off_the_steps_are_recorded_and_nothing_is_posted(rules):
    pol, reg = policy.load(rules), roles.load(rules)
    b, led, src = board(), SQLiteLedger(), firing()
    pass_(pol, reg, b, led, src, first=True, writes=False)
    pass_(pol, reg, b, led, src, writes=False)
    assert [r for r, _ in steps(led)] == ["shift.raised"] and posted(b) == []


def test_a_low_severity_incident_raises_nothing(rules):
    pol, reg = policy.load(rules), roles.load(rules)
    b, led, src = board(), SQLiteLedger(), FakeAlerts()
    src.now = [alert(severity="warning")]
    pass_(pol, reg, b, led, src, first=True)
    pass_(pol, reg, b, led, src)
    assert steps(led) == [] and not shift.standing(CONTROL, led, pol.shift).standing


def test_two_triggers_the_shift_stands_until_each_ones_exit(rules):
    pol, reg = policy.load(rules), roles.load(rules)
    b, led, src = board(), SQLiteLedger(), firing()
    pass_(pol, reg, b, led, src, first=True)
    src.now = [alert(), alert("latency{environment=production}", name="Slow api")]
    pass_(pol, reg, b, led, src)
    pass_(pol, reg, b, led, src)
    assert [r for r, _ in steps(led)] == ["shift.raised", "shift.raised"]
    assert steps(led)[1][1].startswith("The shift stands on, now also because `sev1` raised it: the incident Slow api")
    src.now = [alert("latency{environment=production}", name="Slow api")]
    for _ in range(3):
        pass_(pol, reg, b, led, src)
    assert steps(led)[2][0] == "shift.ended" and steps(led)[2][1].endswith("The shift stands on for `sev1`.")
    assert shift.standing(CONTROL, led, pol.shift).standing


# --- expedite keeps its place, the WIP stays the same -----------------------------------------------------------------
def test_with_selection_yml_defects_are_admitted_first_expedite_keeps_its_place_and_wip_is_unchanged(rules):
    pol, reg = selecting(rules, {"wip": 1, "expedite_limit": 1})
    no_filing(pol)                          # not about the filing check
    b, led, src = board(), SQLiteLedger(), firing()
    pass_(pol, reg, b, led, src, first=True)
    feature, defect, _ = three(pol, reg, b)
    urgent = request(pol, reg, b, "Prod is down", {"class": "expedite", "kind": "feature"})
    pass_(pol, reg, b, led, src)
    assert [given(b, k) for k in (urgent, defect, feature)] == [True, True, False]
    assert admitted(led, defect)[0] == ("selection.admit.admit", f"Admitted {defect}, class standard: A14: a slot "
                                                                 "is free.")
    assert admitted(led, feature)[0][0] == "selection.admit.block"
    held = [r for r in led.rows(kind="request") if dispatch.holds_slot(r, led)]
    assert sum(1 for r in held if r.data["admission"]["class"] != "expedite") == 1      # WIP 1, as before


def test_without_a_shift_the_same_requests_are_admitted_in_their_usual_order(rules):
    pol, reg = selecting(rules, {"wip": 1, "expedite_limit": 1})
    b, led = board(), SQLiteLedger()
    feature, defect, _ = three(pol, reg, b)
    urgent = request(pol, reg, b, "Prod is down", {"class": "expedite", "kind": "feature"})
    pass_(pol, reg, b, led, first=True)
    assert [given(b, k) for k in (urgent, feature, defect)] == [True, True, False]


def test_the_shift_orders_admission_keeps_then_starts_first_then_the_rest():
    sh = shift.Shift(CONTROL, word=object(), starts_first=("defect", "risk"), keeps=("expedite",))
    assert [sh.group(k, w) for k, w in (("expedite", "feature"), ("standard", "risk"), ("fixed_date", "feature"),
                                        ("standard", None))] == [0, 1, 2, 2]
    assert shift.Shift(CONTROL).group("standard", "feature") == 0               # nothing stands: one group


# --- a person's word --------------------------------------------------------------------------------------------------
def test_a_persons_shift_and_shift_end_work_without_shift_yml(rules):
    (rules / "shift.yml").unlink()
    pol, reg = no_filing(policy.load(rules)), roles.load(rules)        # not about the filing check
    assert pol.shift is None
    b, led = board(), SQLiteLedger()
    pass_(pol, reg, b, led, first=True)
    b.say(CONTROL, "shift: the api is down")
    feature, defect, risk = three(pol, reg, b)
    res = pass_(pol, reg, b, led)
    assert given(b, defect) and not given(b, feature)
    (t,) = [t for t in led.transitions(f"board:{CONTROL}") if t.rule == control.SHIFT]
    assert (t.verdict, t.reason) == ("proceed", "The shift starts: defects and risks start first, `expedite` keeps "
                                                "its place, until `shift end`.")
    assert res.levers == [f"Shift: {ANN} said `shift` on {CONTROL}, so admission takes the shifted kinds of work "
                          "first until `shift end` there."]
    b.say(CONTROL, "shift end")
    res = pass_(pol, reg, b, led)
    assert control.levers(CONTROL, led).shift is None and res.levers == []
    assert [t.rule for t in led.transitions(f"board:{CONTROL}") if t.rule.startswith("control.")] == \
        ["control.shift", "control.shift_end"]


@pytest.mark.parametrize("word,rule", [("shift", "control.shift"), ("shift end", "control.shift_end")])
def test_shift_from_someone_without_release_is_refused_and_changes_nothing(rules, word, rule):
    pol, reg = policy.load(rules), roles.load(rules)
    b, led = board(), SQLiteLedger()
    b.say(CONTROL, word, DEV)
    pass_(pol, reg, b, led, first=True)
    (t,) = [t for t in led.transitions(f"board:{CONTROL}") if t.rule == rule]
    assert (t.verdict, t.reason) == ("refuse", f"dev@wexby.example said `{word}` without holding `release`, so it "
                                               "changes nothing.")
    assert control.levers(CONTROL, led).shift is None


def test_shift_end_ends_a_raised_shift_and_the_same_incident_does_not_raise_it_again(rules):
    pol, reg = policy.load(rules), roles.load(rules)
    b, led, src = board(), SQLiteLedger(), firing()
    pass_(pol, reg, b, led, src, first=True)
    pass_(pol, reg, b, led, src)
    b.say(CONTROL, "shift end: we have it")
    pass_(pol, reg, b, led, src)
    assert steps(led)[-1] == ("shift.ended", f"{ANN} said `shift end` on {CONTROL}, so `sev1` ends, and the incident "
                                             "High error rate does not raise it again until it fires again. The shift "
                                             "ends: admission goes back to its usual order.")
    for _ in range(2):
        pass_(pol, reg, b, led, src)                        # still firing: not raised again
    assert [r for r, _ in steps(led)] == ["shift.raised", "shift.ended"]
    src.now = [alert(), alert("disk{host=db1}", name="Disk full")]
    pass_(pol, reg, b, led, src)
    pass_(pol, reg, b, led, src)                            # a new incident raises it
    assert [r for r, _ in steps(led)] == ["shift.raised", "shift.ended", "shift.raised"]


def standing_shift(pol, b: Board, led: SQLiteLedger) -> list[str]:
    """`mand health`'s line for the shift that stands, if one does (STK-3092)."""
    now = T0 + timedelta(minutes=b.clock)
    return [core_lines.health_line(f, now, 24) for f in health.check(pol, led, now, now - timedelta(hours=24))
            if f.kind == "control_shift"]


def test_health_reports_the_shift_that_stands_raised_by_the_rules_or_a_person_and_none_after_shift_end(rules):
    """STK-3092: a shift that stands is reported with the other levers on the control issue: what raised it and when,
    the kinds of work it starts first, and the word that ends it. A `shift end` ends it at once, before the watch's
    next pass records what it ended."""
    pol, reg = policy.load(rules), roles.load(rules)
    b, led, src = board(), SQLiteLedger(), firing()
    pass_(pol, reg, b, led, src, first=True)                # the incident opens: nothing raised yet
    assert standing_shift(pol, b, led) == []
    pass_(pol, reg, b, led, src)                            # `sev1` raises it
    assert standing_shift(pol, b, led) == [
        "A shift stands on WX-1: `sev1` raised it at 09:04 UTC on 16 November 2026. Defects and risks start first, "
        "`expedite` keeps its place. Say `shift end` there to go back to the usual order."]
    (f,) = [f for f in health.check(pol, led, T0 + timedelta(minutes=b.clock), T0) if f.kind == "control_shift"]
    assert (f.count, f.units, f.at) == (1, [f"board:{CONTROL}"], T0 + timedelta(minutes=4))

    at = T0 + timedelta(minutes=b.clock, seconds=30)       # `shift end` recorded as core.control records it
    led.record(Transition(f"board:{CONTROL}", at, led.get(f"board:{CONTROL}").state, ANN, "person",
                          event="end-1#control", verdict="proceed", rule=control.SHIFT_END, reason="The shift ends.",
                          data={"base": "end-1"}))
    assert shift.standing(CONTROL, led, pol.shift).open     # the watch has not recorded the end yet
    assert standing_shift(pol, b, led) == []
    pass_(pol, reg, b, led, src)
    assert [r for r, _ in steps(led)] == ["shift.raised", "shift.ended"] and standing_shift(pol, b, led) == []

    b.say(CONTROL, "shift: the api is slow")                # a person's `shift`, then a new sev 1 raises it too
    pass_(pol, reg, b, led, src)                            # 09:11: unreleased WX-7's move back and note took 2 writes
    assert standing_shift(pol, b, led) == [
        f"A shift stands on WX-1: {ANN} said `shift` at 09:11 UTC on 16 November 2026. Defects and risks start first, "
        "`expedite` keeps its place. Say `shift end` there to go back to the usual order."]
    src.now = [alert(), alert("disk{host=db1}", name="Disk full")]
    pass_(pol, reg, b, led, src)                            # a second incident untriaged: minutes old, so no request
    pass_(pol, reg, b, led, src)                            # of core.repeats yet (STK-5238), and no write for it
    (line,) = standing_shift(pol, b, led)
    assert line == (f"A shift stands on WX-1: {ANN} said `shift` at 09:11 UTC on 16 November 2026; `sev1` raised it "
                    "at 09:14 UTC on 16 November 2026. Defects and risks start first, `expedite` keeps its place. Say "
                    "`shift end` there to go back to the usual order.")

    b.say(CONTROL, "shift end")
    pass_(pol, reg, b, led, src)
    assert standing_shift(pol, b, led) == []


def resolve(pol, reg, b: Board, led: SQLiteLedger, src: FakeAlerts) -> None:
    """The alert stops firing: resolved after 2 quiet passes, and the next pass reads the exit."""
    src.now = []
    for _ in range(3):
        pass_(pol, reg, b, led, src)


def test_an_incident_that_fires_again_after_its_exit_raises_the_shift_again(rules):
    pol, reg = policy.load(rules), roles.load(rules)
    b, led, src = board(), SQLiteLedger(), firing()
    pass_(pol, reg, b, led, src, first=True)
    pass_(pol, reg, b, led, src)
    (inc,) = incidents.incidents(led)
    resolve(pol, reg, b, led, src)
    assert [r for r, _ in steps(led)] == ["shift.raised", "shift.ended"]
    src.now = [alert(start=b.clock)]                        # the same alert fires again: the same incident row
    pass_(pol, reg, b, led, src)
    assert incidents.incidents(led) == [led.get(inc.id)] and led.get(inc.id).state != "resolved"
    pass_(pol, reg, b, led, src)                            # the next pass raises the shift anew, for this firing
    assert [r for r, _ in steps(led)] == ["shift.raised", "shift.ended", "shift.raised"]
    assert steps(led)[-1][1] == ("The shift starts: `sev1` raised it: the incident High error rate (critical), fired "
                                 "again. Defects and risks start first, `expedite` keeps its place, until the incident "
                                 "is resolved.")
    assert [t.event for t in led.transitions(f"board:{CONTROL}") if t.rule == shift.RAISED] == \
        [f"shift:sev1:{inc.id}#raised", f"shift:sev1:{inc.id}~1#raised"]
    assert shift.standing(CONTROL, led, pol.shift).standing
    resolve(pol, reg, b, led, src)                          # and ends on its exit again
    assert steps(led)[-1] == ("shift.ended", "`sev1` reached its exit: the incident High error rate is resolved. The "
                                             "shift ends: admission goes back to its usual order.")
    for _ in range(2):
        pass_(pol, reg, b, led, src)
    assert [r for r, _ in steps(led)] == ["shift.raised", "shift.ended"] * 2


def test_a_steps_trigger_and_occurrence_are_read_from_its_data_and_a_ledger_from_before_reads_alike(rules, tmp_path):
    """STK-3335: a step carries its trigger, its occurrence and the incident it belongs to as data; every reader of
    steps reads the same with no value in any event id, and from the same ledger made old and migrated, which then ends
    the step on its exit as the ledger it came from would."""
    pol, reg = policy.load(rules), roles.load(rules)
    b, led, src = board(), SQLiteLedger(), firing()
    pass_(pol, reg, b, led, src, first=True)
    pass_(pol, reg, b, led, src)
    (inc,) = incidents.incidents(led)
    resolve(pol, reg, b, led, src)
    src.now = [alert(start=b.clock)]
    pass_(pol, reg, b, led, src)
    pass_(pol, reg, b, led, src)                            # raised again, for the firing again: `~1`
    now = T0 + timedelta(minutes=b.clock)

    def read(at):
        st = shift.standing(CONTROL, at, pol.shift)
        return ({k: t.data["ref"] for k, t in st.open.items()}, shift.raised_ever(CONTROL, at),
                [shift.step_of(t) for t in at.transitions(f"board:{CONTROL}") if t.rule.startswith("shift.")],
                incident_reads.standing(pol, at, CONTROL), outcomes.shifts(pol, at, T0, now, now))
    got = read(led)
    assert got[:3] == ({("sev1", f"{inc.id}~1"): inc.id}, {("sev1", inc.id), ("sev1", f"{inc.id}~1")},
                       [("sev1", inc.id, "raised"), ("sev1", inc.id, "ended"), ("sev1", f"{inc.id}~1", "raised")])
    assert [r["by"] for r in got[3]["raised"]] == ["High error rate"]
    assert read(blanked(led, tmp_path / "blank.db")) == got
    old = aged(led, tmp_path / "old.db")
    assert read(old) == got
    resolve(pol, reg, b, old, src)                          # the migrated ledger ends it on its exit
    assert steps(old)[-1] == ("shift.ended", "`sev1` reached its exit: the incident High error rate is resolved. The "
                                             "shift ends: admission goes back to its usual order.")
    assert not shift.standing(CONTROL, old, pol.shift).standing


def test_after_shift_end_the_incident_raises_it_again_only_when_it_fires_again(rules):
    pol, reg = policy.load(rules), roles.load(rules)
    b, led, src = board(), SQLiteLedger(), firing()
    pass_(pol, reg, b, led, src, first=True)
    pass_(pol, reg, b, led, src)
    b.say(CONTROL, "shift end")
    pass_(pol, reg, b, led, src)
    resolve(pol, reg, b, led, src)                          # resolved after the word: nothing stood to end
    assert [r for r, _ in steps(led)] == ["shift.raised", "shift.ended"]
    src.now = [alert(start=b.clock)]
    pass_(pol, reg, b, led, src)
    pass_(pol, reg, b, led, src)                            # a new firing is a new occurrence
    assert [r for r, _ in steps(led)] == ["shift.raised", "shift.ended", "shift.raised"]


def test_an_incident_that_fires_again_before_a_pass_reads_its_exit_stands_on_as_one(rules):
    pol, reg = policy.load(rules), roles.load(rules)
    b, led, src = board(), SQLiteLedger(), firing()
    pass_(pol, reg, b, led, src, first=True)
    pass_(pol, reg, b, led, src)
    (inc,) = incidents.incidents(led)
    src.now = []
    pass_(pol, reg, b, led, src)
    pass_(pol, reg, b, led, src)                            # resolved at the end of this pass
    assert led.get(inc.id).state == "resolved"
    src.now = [alert(start=b.clock)]                        # it fires again before the shift's next read
    incidents.run(src, ALERTS, reg, None, pol, led, T0 + timedelta(minutes=b.clock + 0.5), None, False)
    assert led.get(inc.id).state != "resolved"
    pass_(pol, reg, b, led, src)
    assert [r for r, _ in steps(led)] == ["shift.raised"]  # the shift stood on throughout: no second raise
    assert shift.standing(CONTROL, led, pol.shift).standing


def test_a_finding_closed_and_reopened_raises_the_shift_again(rules):
    pol = write(rules, {"triggers": {"security": SECURITY}})
    reg = roles.load(rules)
    b, led = board(), SQLiteLedger()
    high = b.file("Open bucket", "x", {"kind": "risk", "severity": "critical"}, ("member", "u-ann"))
    pass_(pol, reg, b, led, first=True)
    pass_(pol, reg, b, led)
    b.move(high, "done")
    pass_(pol, reg, b, led)
    pass_(pol, reg, b, led)
    assert [r for r, _ in steps(led)] == ["shift.raised", "shift.ended"]
    b.move(high, "todo")                                    # reopened: a new occurrence
    pass_(pol, reg, b, led)
    pass_(pol, reg, b, led)
    assert [t.event for t in led.transitions(f"board:{CONTROL}") if t.rule == shift.RAISED] == \
        [f"shift:security:{high}#raised", f"shift:security:{high}~1#raised"]
    assert f"the security finding {high}, rated critical, reopened." in steps(led)[-1][1]
    b.move(high, "done")
    pass_(pol, reg, b, led)
    pass_(pol, reg, b, led)
    assert steps(led)[-1] == ("shift.ended", f"`security` reached its exit: {high} is closed. The shift ends: "
                                             "admission goes back to its usual order.")


def test_without_a_control_issue_there_is_no_shift(rules):
    pol, reg = policy.load(rules), roles.load(rules)
    b, led, src = board(), SQLiteLedger(), firing()
    for first in (True, False):
        b.tick()
        watch.run_once(pol, led, connect(b, "mul_mand"), start=T0 - timedelta(minutes=5) if first else None,
                       now=T0 + timedelta(minutes=b.clock), roles=reg, alerts=src, incident=ALERTS)
    assert not any(t.rule.startswith("shift.") for t in led.transitions())


# --- the other triggers -----------------------------------------------------------------------------------------------
def write(rules, doc: dict) -> policy.PolicySet:
    (rules / "shift.yml").write_text(yaml.safe_dump(doc, sort_keys=False))
    return policy.load(rules)


NOTHING = {"when": [], "then": "none", "why": "any other incident or item raises nothing"}
CLOSES = {"when": ["request", "closed"], "then": "end", "why": "the item closes"}
RESOLVED = [{"when": ["incident", "resolved"], "then": "end", "why": "the incident is resolved"},
            {"when": ["incident", "closed"], "then": "end", "why": "the incident is closed"}]
# a finding of risk rated high or above, until it closes
FINDING = "the security finding {ref}, rated {severity}{again}"
SECURITY = {"rows": [CLOSES, *({"when": ["request", "work_kind=risk", f"severity={r}"], "then": "raise", "why": FINDING}
                               for r in ("high", "critical")), NOTHING]}


def test_a_finding_rated_high_and_a_compliance_item_due_raise_it_until_they_close(rules):
    pol = write(rules, {"triggers": {
        "security": SECURITY,
        "audit": {"rows": [CLOSES, {"when": ["request", "has_compliance", "due_within_14d"], "then": "raise",
                                    "why": "the compliance item {ref}, due {due}{again}"}, NOTHING],
                  "starts_first": ["risk"]}}})
    reg = roles.load(rules)
    b, led = board(), SQLiteLedger()
    low = b.file("Weak cipher", "x", {"kind": "risk", "severity": "low"}, ("member", "u-ann"))
    high = b.file("Open bucket", "x", {"kind": "risk", "severity": "critical"}, ("member", "u-ann"))
    audit = b.file("ISO evidence", "x", {"compliance": "iso27001"}, ("member", "u-ann"))
    b.issues[audit]["due_date"] = "2026-11-20"             # 4 days after T0
    later = b.file("SOC 2 evidence", "x", {"compliance": "soc2", "due": "2027-03-01"}, ("member", "u-ann"))
    pass_(pol, reg, b, led, first=True)
    pass_(pol, reg, b, led)
    raised = {t.event for t in led.transitions(f"board:{CONTROL}") if t.rule == shift.RAISED}
    assert raised == {f"shift:security:{high}#raised", f"shift:audit:{audit}#raised"}
    assert low not in str(raised) and later not in str(raised)
    b.move(high, "done")
    b.move(audit, "done")
    pass_(pol, reg, b, led)
    pass_(pol, reg, b, led)
    assert [r for r, _ in steps(led)].count("shift.ended") == 2
    assert not shift.standing(CONTROL, led, pol.shift).standing


def test_a_spent_budget_raises_it_through_the_services_alert(rules):
    pol = write(rules, {"services": {"api": {"measures": "requests under 500 ms", "target": "99.5%",
                                             "window": "28 days", "owner": ANN, "alert": "Slow api"}},
                        "triggers": {"api-budget": {"rows": [*RESOLVED, {
                            "when": ["budget_api"], "then": "raise",
                            "why": "the api service has spent its budget: {name} fired"}, NOTHING]}}})
    reg = roles.load(rules)
    b, led, src = board(), SQLiteLedger(), FakeAlerts()
    src.now = [alert("latency{environment=production}", name="Slow api", severity="warning")]
    pass_(pol, reg, b, led, src, first=True)
    pass_(pol, reg, b, led, src)
    assert steps(led)[0][1].startswith("The shift starts: `api-budget` raised it: the api service has spent its "
                                       "budget: Slow api fired.")


# --- the file ---------------------------------------------------------------------------------------------------------
SERVICE = {"measures": "requests under 500 ms", "target": "99.5%", "window": "28 days", "owner": ANN, "alert": "x"}
SEV1 = {"when": ["incident", "severity=sev1"], "then": "raise", "why": "a sev 1"}


@pytest.mark.parametrize("doc,where", [
    ({"services": {"api": {k: v for k, v in SERVICE.items() if k != "owner"}}},
     "shift.yml: services.api: every service"),
    ({"services": {"api": {**SERVICE, "owner": "multica-agent:a-builder"}}}, "shift.yml: services.api.owner"),
    ({"services": {"api": {**SERVICE, "owner": "nobody@wexby.example"}}}, "shift.yml: services.api.owner"),
    ({"triggers": {"sev1": {"starts_first": ["defect"]}}}, "shift.yml: triggers.sev1: every trigger has its `rows`"),
    ({"triggers": {"sec": {"rows": [SEV1, NOTHING]}}}, "shift.yml: triggers.sec.rows: a row says `then: end`"),
    ({"triggers": {"b": {"rows": [*RESOLVED, {**SEV1, "when": ["budget_web"]}, NOTHING]}}},
     "shift.yml: triggers.b.rows[2].when: `budget_web`"),
    ({"triggers": {"x": {"rows": [*RESOLVED, {**SEV1, "when": ["deploy"]}, NOTHING]}}},
     "shift.yml: triggers.x.rows[2].when: facts of a trigger's rows"),
    ({"triggers": {"s": {"rows": [*RESOLVED, SEV1], "starts_first": ["bug"]}}},
     "shift.yml: triggers.s.starts_first"),
    ({"triggers": {"s": {"rows": [*RESOLVED, SEV1]}}}, "shift.yml: triggers.s.rows: the last row catches all"),
    ({"triggers": {"s": {"on": "incident", "severity": ["sev1"], "exit": "resolved"}}},
     "shift.yml: triggers.s: a trigger has `rows` now"),
    ({"keeps": ["urgent"]}, "shift.yml: keeps"),
    ({"quiet": {"below": 30, "passes": 6}}, "shift.yml: quiet.below"),
    ({"freeze": True}, "shift.yml: `freeze`"),
])
def test_a_mistake_is_refused_naming_the_file_and_the_key(rules, doc, where):
    with pytest.raises(policy.PolicyError) as e:
        write(rules, doc)
    assert str(e.value).startswith(where), str(e.value)


def test_an_owner_named_by_an_alias_is_a_person(rules):
    (rules / "people.yml").write_text((rules / "people.yml").read_text() + f"aliases: {{u-ann: {ANN}}}\n")
    pol = write(rules, {"services": {"api": {**SERVICE, "owner": "u-ann"}}})
    assert pol.shift.services["api"].owner == "u-ann"


def test_the_default_pack_raises_on_a_sev_1_until_it_is_resolved_and_the_private_pack_has_no_file():
    sh = policy.load(PACKS / "default").shift
    (t,) = sh.triggers.values()
    assert (t.exit, t.until, t.starts_first, sh.keeps, sh.services) == ("resolved", "the incident is resolved",
                                                                       ("defect", "risk"), ("expedite",), {})
    assert sh.quiet is not None
    assert not (OWN_RULES / "shift.yml").exists()


# --- the quiet period -------------------------------------------------------------------------------------------------
def test_a_quiet_period_asks_the_owner_once_and_ends_when_released_work_rises(rules):
    pol, reg = selecting(rules, {"wip": 2})
    pol = no_filing(write(rules, {"quiet": {"below": 0.5, "passes": 2}}))     # not about the filing check
    reg = roles.load(rules)
    b, led = board(), SQLiteLedger()
    pass_(pol, reg, b, led, first=True)
    assert steps(led) == []
    pass_(pol, reg, b, led)
    assert steps(led) == [("shift.quiet", "Quiet: released work held 0 of 2 slots, under 50% of capacity, for 2 "
                                          "passes in a row. The owner is asked what starts next.")]
    (ask,) = posted(b)
    assert "\n\nASK (decide): Released work holds 0 of 2 slots: what starts next?\n" in ask
    assert "\nReply: `project` or `debt`." in ask
    assert "`project`" in ask and "`debt`" in ask and "Recommended: none" in ask and "initiative" not in ask
    pass_(pol, reg, b, led)
    assert len(posted(b)) == 1 and len(steps(led)) == 1     # once per quiet period
    request(pol, reg, b, "Signup page")
    pass_(pol, reg, b, led)
    assert steps(led)[-1] == ("shift.quiet_ended", "The quiet period ends: released work holds 1 of 2 slots, at or "
                                                   "above 50%.")
    (row,) = [r for r in led.rows(kind="ask") if r.refs == [f"board:{CONTROL}"]]
    assert row.state == "moved"


def quiet(rules, b: Board, led: SQLiteLedger):
    """A quiet period on WX-1 and its ask, posted: released work 0 of 2 slots for 2 passes."""
    selecting(rules, {"wip": 2})
    pol, reg = write(rules, {"quiet": {"below": 0.5, "passes": 2}}), roles.load(rules)
    pass_(pol, reg, b, led, first=True)
    pass_(pol, reg, b, led)
    (row,) = [r for r in led.rows(kind="ask") if r.refs == [f"board:{CONTROL}"]]
    assert row.state == "open" and row.data["replies"] == ["project", "debt"]
    return pol, reg, row.id


@pytest.mark.parametrize("word", ["project", "debt"])
def test_the_owner_answers_the_quiet_period_and_the_ask_closes_with_the_word(rules, word):
    b, led = board(), SQLiteLedger()
    pol, reg, ask = quiet(rules, b, led)
    b.say(CONTROL, "go")                                    # no reply the ask offers: it stays open
    pass_(pol, reg, b, led)
    assert led.get(ask).state == "open"
    b.say(CONTROL, f"{word}: the board is quiet")
    said = T0 + timedelta(minutes=b.clock)
    res = pass_(pol, reg, b, led)
    row = led.get(ask)
    assert (row.state, row.outcome, row.data["word"], row.data["by"]) == ("answered", word, word, ANN)
    assert row.data["said_at"] == said.isoformat() and res.answered == 1
    (t,) = [t for t in led.transitions(ask) if t.rule == f"ask.{word}"]
    assert (t.to_state, t.reason) == ("answered", f"{ANN} said `{word}`.")
    (c,) = [t for t in led.transitions(f"board:{CONTROL}") if t.rule == f"control.{word}"]
    what = "the next project" if word == "project" else "a push on debt"
    assert (c.verdict, c.reason) == ("proceed", f"The owner's answer to the quiet period: {what}. It is recorded; "
                                                "starting it is a person's.")
    assert control.levers(CONTROL, led).any is False        # it moves no lever
    pass_(pol, reg, b, led)
    assert len(posted(b)) == 1                              # nobody is asked again in this quiet period


def test_an_answer_to_the_quiet_period_from_someone_else_or_with_no_ask_is_refused(rules):
    pol, reg = policy.load(rules), roles.load(rules)
    b, led = board(), SQLiteLedger()
    b.say(CONTROL, "debt")                                  # no ask waits for it
    pass_(pol, reg, b, led, first=True)
    (t,) = [t for t in led.transitions(f"board:{CONTROL}") if t.rule == "control.debt"]
    assert (t.verdict, t.reason) == ("refuse", f"No ask on {CONTROL} waits for `debt`, so it changes nothing.")
    b2, led2 = board(), SQLiteLedger()
    pol, reg, ask = quiet(rules, b2, led2)
    b2.say(CONTROL, "project", DEV)
    pass_(pol, reg, b2, led2)
    (t,) = [t for t in led2.transitions(f"board:{CONTROL}") if t.rule == "control.project"]
    assert (t.verdict, t.reason) == ("refuse", "dev@wexby.example said `project`, which is the owner's answer, so "
                                               "it changes nothing.")
    assert led2.get(ask).state == "open"


def test_an_ask_posted_before_the_word_project_closes_on_the_old_word_initiative(rules):
    """STK-3055: a quiet period's ask posted before offers `initiative`; the owner's `initiative` reads as `project`,
    and closes it."""
    b, led = board(), SQLiteLedger()
    pol, reg, ask = quiet(rules, b, led)
    row = led.get(ask)
    led.put(dataclasses.replace(row, data={**row.data, "replies": ["initiative", "debt"]}))
    b.say(CONTROL, "initiative")
    pass_(pol, reg, b, led)
    row = led.get(ask)
    assert (row.state, row.outcome) == ("answered", "project")
    (c,) = [t for t in led.transitions(f"board:{CONTROL}") if t.rule == "control.project"]
    assert c.verdict == "proceed" and "the next project" in c.reason


def test_selection_admissions_take_the_shifts_group_before_the_order(rules):
    pol, reg = selecting(rules, {"wip": 1})
    b, led = board(), SQLiteLedger()
    feature, defect, _ = three(pol, reg, b)
    pass_(pol, reg, b, led, first=True, writes=False)        # the rows only
    sh = shift.Shift(CONTROL, word=object(), starts_first=("defect",), keeps=("expedite",))
    got = selection.admissions([feature, defect], [], T0 + timedelta(hours=1), pol, led, shift=sh)
    assert [(a.ref, a.verdict) for a in got] == [(defect, "admit"), (feature, "block")]


def test_a_rating_written_in_capitals_loads_as_it_always_did(rules):
    pol = write(rules, {"triggers": {"security": {"rows": [CLOSES, {**SEV1, "when": ["severity=High"]}, NOTHING]}}})
    reg = roles.load(rules)
    b, led = board(), SQLiteLedger()
    high = b.file("Open bucket", "x", {"kind": "risk", "severity": "high"}, ("member", "u-ann"))
    pass_(pol, reg, b, led, first=True)
    pass_(pol, reg, b, led)
    assert [t.event for t in led.transitions(f"board:{CONTROL}") if t.rule == shift.RAISED] == \
        [f"shift:security:{high}#raised"]
