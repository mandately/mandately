"""A plan another system was running, taken over (STK-3230): a released request whose open sub-issues were filed
before Mandately first acted gets them as its plan (lifecycle.yml `reactions.adopt`, core.plans `adopt`), with no issue
filed and none given to plan again; each sub-issue's role is what the `adoption` rows read on it, and what they cannot
map is listed once for a person (core.cracks `unmapped`). Who holds work on the board is a row too (lifecycle.yml
`holders`, core.dispatch `givable`), so a team whose board gives work to a squad names it. The `plan` tool names a
sub-issue filed already by its key. On test_plan_dispatch.py's Multica-shaped board, with the default pack."""
from __future__ import annotations

from datetime import timedelta

import pytest

from mandately.core import cracks, dispatch, plans, policy
from mandately.core.ledger import SQLiteLedger
from fake_http import T0
from test_plan_dispatch import (Board, OutcomesBoard, assigned, connect, pass_, planner_call, pol, reg, rules,  # noqa: F401
                                text)

SQUAD = {"id": "s-1", "name": "Delivery"}


class SquadBoard(Board):
    """The board, with one squad (Multica's `/api/squads`)."""

    def _read(self, parts, q):
        return [SQUAD] if parts == ["api", "squads"] else super()._read(parts, q)

    def hold(self, key: str, kind: str, who: str, logged: bool = True) -> None:
        """`key` is held on the board by `who` of `kind` (member, agent or squad); with `logged`, the timeline says
        so, else it was filed so (Multica records no entry for the assignee an issue is filed with)."""
        if logged:
            self._log(key, ("member", "u-ann"), "assignee_changed", details={"to_id": who, "to_type": kind})
        self.issues[key].update(assignee_type=kind, assignee_id=who)


@pytest.fixture
def running() -> SquadBoard:
    """WX-7 released, and the sub-issues another system filed under it before Mandately's first pass: WX-31 and WX-32
    for the Builder (metadata `role`), WX-32 after WX-31, WX-33 with no role, WX-34 after an issue outside WX-7, and
    WX-35 an ask's own issue (the default pack's lifecycle.yml `asks.metadata`)."""
    b = SquadBoard()
    b.say("WX-7", "release")
    b.file("Mirror the form", "x", {"role": "Builder"}, ("agent", "a-planner"), key="WX-31", parent="id-WX-7")
    b.file("Wire the form", "x", {"role": "Builder", "after": "WX-31"}, ("agent", "a-planner"), key="WX-32",
           parent="id-WX-7")
    b.file("Read the logs", "x", {}, ("agent", "a-planner"), key="WX-33", parent="id-WX-7")
    b.file("Other work", "x", {}, ("member", "u-ann"), key="WX-90")
    b.file("Ship it", "x", {"role": "Builder", "after": "WX-90"}, ("agent", "a-planner"), key="WX-34",
           parent="id-WX-7")
    b.file("WX-7 ask: look at the form", "x", {"ledger_kind": "ask"}, ("agent", "a-planner"), key="WX-35",
           parent="id-WX-7")
    return b


def adopted(led: SQLiteLedger, key: str = "WX-7") -> list[tuple]:
    return [(i.key, i.role, i.after) for i in plans.items(led.get(f"board:{key}"))]


def unmapped(pol, reg, led) -> dict[str, str]:
    return {c.issue: c.why for c in cracks.find(pol, led, T0 + timedelta(days=1), reg) if c.case == "unmapped"}


def test_a_running_plan_is_adopted_with_no_new_issue_and_given_as_any_plan(pol, reg, running):
    b, led = running, SQLiteLedger()
    res = pass_(pol, reg, b, led, first=True)
    assert adopted(led) == [("WX-31", "Builder", ()), ("WX-32", "Builder", ("WX-31",)), ("WX-33", "", ()),
                            ("WX-34", "Builder", ()), ("WX-35", "", ())]
    (t,) = [t for t in led.transitions("board:WX-7") if t.rule == plans.ADOPTED]
    assert t.reason == ("Adopted 5 open sub-issues as WX-7's plan, in stage and board order: WX-31 (Builder), WX-32 "
                        "(Builder), WX-33 (no agent), WX-34 (Builder), WX-35 (no agent). Listed for a person: WX-33, "
                        "WX-34.")
    assert not any(t.rule == dispatch.PLAN_RULE for t in led.transitions())        # nobody plans it again
    assert [s for s in b.sent if s[:2] == ("POST", "/api/issues")] == []           # nothing filed
    assert [k for k, _, _ in assigned(b)] == ["WX-31"] and res.unassigned == []     # WX-32 waits on WX-31
    assert unmapped(pol, reg, led) == {
        "WX-33": "WX-7's adoption could not map it: no role can be read from it",
        "WX-34": "WX-7's adoption could not map it: its `after` names WX-90, outside WX-7: the plan keeps only the "
                 "issues under it, and the work waits until those close"}
    pass_(pol, reg, b, led)
    assert sum(1 for t in led.transitions() if t.rule == plans.ADOPTED) == 1        # once
    b.move("WX-90", "done")
    b.move("WX-31", "done", ("agent", "a-builder"))
    pass_(pol, reg, b, led)
    assert list(unmapped(pol, reg, led)) == ["WX-33"]                                # WX-34's outside work closed


class OutcomesSquadBoard(SquadBoard, OutcomesBoard):
    """The squad's board, its project carrying an outcome list."""


def test_an_adopted_item_rides_its_requests_release_under_an_outcome_list(pol, reg):
    """The Conductor's review of STK-3230: every request at the switch sat in a project with an outcome list, and an
    adopted item names nothing it serves. It is released with its request all the same (core.checks `_rides`, the
    control plane's D36, cp/steps/dispatch.py:636-637): it is given out, and check 1 opens no ask on it."""
    b, led = OutcomesSquadBoard(), SQLiteLedger()
    b.say("WX-7", "release")
    b.file("Mirror the form", "x", {"role": "Builder"}, ("agent", "a-planner"), key="WX-31", parent="id-WX-7")
    b.file("Wire the form", "x", {"role": "Builder", "after": "WX-31"}, ("agent", "a-planner"), key="WX-32",
           parent="id-WX-7")
    pass_(pol, reg, b, led, first=True)
    assert led.get("board:WX-7").data["outcomes"]["agreed"] == list(OutcomesBoard.outcomes)
    assert adopted(led) == [("WX-31", "Builder", ()), ("WX-32", "Builder", ("WX-31",))]
    assert [k for k, _, _ in assigned(b)] == ["WX-31"]
    b.move("WX-31", "done", ("agent", "a-builder"))
    pass_(pol, reg, b, led)
    assert [k for k, _, _ in assigned(b)] == ["WX-31", "WX-32"]
    assert [t.row_id for t in led.transitions() if t.rule.startswith("checks.serves_outcome")] == []
    assert [s for s in b.sent if s[:2] == ("POST", "/api/issues")] == []           # no ask filed, nothing filed


def test_work_filed_once_mandately_runs_is_no_running_plan(pol, reg):
    """A sub-issue filed after the first pass is Mandately's own: its request goes to plan as before (B28), and the
    `plan` tool's mark (core.intake PLAN_MARK) keeps a plan's items off adoption whenever they were filed."""
    b, led = SquadBoard(), SQLiteLedger()
    b.file("Planned", "x", {"plan": "WX-7", "role": "Builder"}, ("agent", "a-planner"), key="WX-31", parent="id-WX-7")
    pass_(pol, reg, b, led, first=True)
    b.say("WX-7", "release")
    b.file("By hand", "x", {}, ("member", "u-ann"), key="WX-32", parent="id-WX-7")
    pass_(pol, reg, b, led)
    assert plans.items(led.get("board:WX-7")) == []
    assert [k for k, _, _ in assigned(b)] == ["WX-7"]                               # to the Planner, to plan it


def test_who_holds_an_item_is_a_row_and_the_default_keeps_what_anyone_holds(rules, reg, running):
    """The default pack gives only work nobody holds; a team's `holders` rows name the squad its board gives work to,
    whose items are given out unless their work started (the control plane's lead decision D25,
    cp/steps/dispatch.py:39-41 and :677-682). A person's or an agent's stays with them, and adoption lists it."""
    running.hold("WX-31", "squad", "s-1", logged=False)       # filed into the squad's hands: no timeline entry
    running.hold("WX-33", "member", "u-dev")
    led = SQLiteLedger()
    pass_(policy.load(rules), reg, running, led, first=True)
    assert led.get("board:WX-31").data["assignee"] == "Delivery"                    # the filing's assignee is read
    assert assigned(running) == []                                                    # the squad's: kept, by default
    (rules / "lifecycle.yml").write_text((rules / "lifecycle.yml").read_text().replace(
        "  - {when: [unheld], then: give, why: nobody holds it}\n",
        "  - {when: [started], then: keep, why: its work started}\n"
        "  - {when: [unheld], then: give, why: nobody holds it}\n"
        "  - {when: [\"squad:delivery\"], then: give, why: the squad gives its work out}\n"))
    pol = policy.load(rules)
    row = led.get("board:WX-31")
    assert dispatch.givable(row, pol, led) and not dispatch.givable(led.get("board:WX-33"), pol, led)
    led2 = SQLiteLedger()
    pass_(pol, reg, running, led2, first=True)
    assert [k for k, _, _ in assigned(running)] == ["WX-31"]
    assert "WX-33" in unmapped(pol, reg, led2) and \
        unmapped(pol, reg, led2)["WX-33"].endswith("a person or an agent holds it")
    running.move("WX-31", "in_progress", ("agent", "a-builder"))
    running.move("WX-31", "todo", ("member", "u-ann"))
    running.hold("WX-31", "squad", "s-1")
    pass_(pol, reg, running, led2)
    assert not dispatch.givable(led2.get("board:WX-31"), pol, led2)                  # started: past what a plan starts


def test_the_plan_tool_names_a_filed_sub_issue_by_key_and_gives_an_unmapped_one_its_role(pol, reg, running):
    """The control plane's plan named children by key (cp/request.py:8 `plan --children STK-a:<lane>`): the tool
    plans WX-33 as it is, files nothing, keeps its place on the adopted plan, and it leaves the person's list."""
    led = SQLiteLedger()
    pass_(pol, reg, running, led, first=True)
    running.run("WX-7", "t-plan", "a-planner")
    r = planner_call(pol, reg, running, {"issue": "WX-7", "items": [{"key": "WX-33", "role": "Tester"}]})
    assert not r["isError"], text(r)
    assert text(r).startswith("The plan is on WX-7. It plans WX-33 for Tester as filed already.")
    assert [s for s in running.sent if s[:2] == ("POST", "/api/issues")] == []
    pass_(pol, reg, running, led)
    assert ("WX-33", "Tester", ()) in adopted(led) and len(adopted(led)) == 5
    assert "WX-33" not in unmapped(pol, reg, led)
    assert ("WX-33", "a-tester") in [(k, a) for k, a, _ in assigned(running)]


@pytest.mark.parametrize("item, says", [
    ({"key": "WX-90", "role": "Builder"}, "item 1 names WX-90, which is no sub-issue of WX-7"),
    ({"key": "WX-35", "role": "Builder"}, "item 1 names WX-35, which is an ask, its person's"),
    ({"role": "Builder"}, "item 1 has no `title` and `brief` to file it from, and no `key`"),
])
def test_the_plan_tool_refuses_a_key_it_cannot_plan(pol, reg, running, item, says):
    running.run("WX-7", "t-plan", "a-planner")
    r = planner_call(pol, reg, running, {"issue": "WX-7", "items": [item]})
    assert r["isError"] and says in text(r), text(r)


@pytest.mark.parametrize("block, says", [
    ("holders:\n  - {when: [asleep], then: give, why: x}\n  - {when: [], then: keep, why: y}\n", "`holders[0]`.when"),
    ("holders:\n  - {when: [unheld], then: maybe, why: x}\n  - {when: [], then: keep, why: y}\n",
     "`holders[0]`.then is `give` or `keep`"),
    ("holders:\n  - {when: [unheld], then: give, why: x}\n", "`holders`: the last row catches all"),
    ("adoption:\n  - {when: [kind=ship], then: unmapped}\n  - {when: [], then: none, why: y}\n",
     "`adoption[0]`.why says why"),
])
def test_a_mistake_in_the_rows_names_its_key(rules, block, says):
    (rules / "lifecycle.yml").write_text((rules / "lifecycle.yml").read_text() + "\n" + block)
    with pytest.raises(policy.PolicyError, match=None) as err:
        policy.load(rules)
    assert says in str(err.value)
