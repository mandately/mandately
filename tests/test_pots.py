"""STK-3343: money pots. A plan that needs a paid step names it through the `plan` tool (`spend`); the watch checks it
against its pot (prices.yml `caps`, a budget with `counts: approved`), puts it to the Reviewer inside the caps and asks
the owner past them, records `spend.approved` as the burn, and gives the plan's items only once that plan's own step is
approved. The control plane's money pots (its policy/delegation.json `pots` and `credit_follows`, tools/delegation.py
`pot_check`, tools/release_guard.py `spends`, cp/steps/dispatch.py `spend_wait`), ported.

End to end through the `plan` tool and `watch.run_once`, on test_plan_dispatch's Multica-shaped board with a Reviewer
agent added, so no test touches the network. T0 is 2026-11-16, so the pots' month is November 2026."""
from __future__ import annotations

import re
import shutil
from datetime import timedelta
from pathlib import Path

import pytest

from mandately.core import asks, control, delegation, dispatch, metrics, plans, policy, roles, spend
from mandately.core.events import Actor, Event
from mandately.core.ledger import SQLiteLedger
from fake_http import T0
from test_plan_dispatch import AGENTS, ANN, ITEMS, PACKS, ROLE, Board as PlanBoard
from test_plan_dispatch import assigned, pass_, planner_call, text

POTS = """
caps:
  cash:
    month: 50
    task: 20
    counts: approved
    kinds: [aws, azure]
  gpu:
    task: 100
    counts: approved
  ops:
    month: 10
    task: 20
    counts: approved
"""
REVIEWER = ("agent", "a-reviewer")


class Board(PlanBoard):
    """The plans' board, with a Reviewer agent on it."""

    def _read(self, parts, q):
        if "/".join(parts) == "api/agents":
            return [*AGENTS, {"id": "a-reviewer", "name": "Reviewer"}]
        return super()._read(parts, q)


@pytest.fixture
def bare(tmp_path: Path) -> Path:
    """test_plan_dispatch's rules, with the Reviewer listed among the agents: the default pack's prices, no pot."""
    d = tmp_path / ".mandately"
    shutil.copytree(PACKS / "default", d)
    (d / "people.yml").write_text(f"owner: [{ANN}]\nroles:\n  release: [{ANN}]\n  go: [{ANN}]\n  ship: [{ANN}]\n"
                                  "agents: [multica-agent:a-planner, multica-agent:a-builder, multica-agent:a-tester,"
                                  " multica-agent:a-reviewer, mandately@wexby.example, multica-member:u-mand]\n")
    (d / "classes.yml").write_text((d / "classes.yml").read_text() + "released_with_parent: true\n")
    for name in ("Builder", "Tester"):
        (d / "roles" / f"{name.lower()}.md").write_text(ROLE.format(name=name))
    return d


@pytest.fixture
def rules(bare: Path) -> Path:
    (bare / "prices.yml").write_text((bare / "prices.yml").read_text() + POTS)
    return bare


def load(rules: Path) -> policy.PolicySet:
    pol = policy.load(rules)
    pol.release_reviewers = ("multica-agent:a-reviewer",)
    return pol


@pytest.fixture
def pol(rules: Path) -> policy.PolicySet:
    return load(rules)


@pytest.fixture
def reg(rules: Path) -> list[roles.Role]:
    return roles.load(rules)


@pytest.fixture
def released() -> Board:
    """WX-7 on the board, released by Ann (the owner), with the Planner's run on it."""
    b = Board()
    b.say("WX-7", "release")
    b.run("WX-7", "t-plan", "a-planner")
    return b


def comments(b: Board, key: str = "WX-7") -> list[str]:
    """What was posted on `key`, each without the mention a `wake` or an ask puts first."""
    return [re.sub(r"^\[@[^\]]+\]\(mention://[^)]+\)\n\n", "", body["content"]) for m, p, _, body in b.sent
            if m == "POST" and p == f"/api/issues/{key}/comments"]


def asked(b: Board, key: str = "WX-7") -> list[str]:
    """The asks posted about `key`: on it, or on an ask issue filed under it (STK-3354)."""
    under = [k for k, i in b.issues.items() if i.get("parent_issue_id") in (key, f"id-{key}")
             and i["metadata"].get("ledger_kind") == "ask"]
    return [c for k in (key, *under) for c in comments(b, k) if c.startswith("ASK")]


def step(led: SQLiteLedger, n: int = 0):
    return spend.steps(led)[n]


def rules_of(led: SQLiteLedger, rid: str) -> list[str]:
    return [t.rule for t in led.transitions(rid)]


def plan(pol, reg, b, items=ITEMS[:2], **paid) -> dict:
    r = planner_call(pol, reg, b, {"issue": "WX-7", "items": items, **({"spend": paid} if paid else {})})
    assert not r["isError"], text(r)
    return r


# --- (a) inside the pot ---------------------------------------------------------------------------------------------
def test_a_spend_inside_the_pot_is_agreed_by_the_reviewer_recorded_as_the_burn_and_only_then_given(pol, reg, released):
    b, led = released, SQLiteLedger()
    r = plan(pol, reg, b, pot="cash", usd=3.5, what="one eval pass on gpt-5.4-mini")
    assert "Its paid step of USD 3.50 (cash) is checked against its pot" in text(r)
    assert r["structuredContent"]["spend"] == {"pot": "cash", "usd": 3.5, "what": "one eval pass on gpt-5.4-mini"}
    (posted,) = comments(b)
    assert "\n\nSPEND (cash): USD 3.50: one eval pass on gpt-5.4-mini\n\n" + plans.FOOT in posted

    res = pass_(pol, reg, b, led, first=True)
    row = step(led)
    assert (row.id, row.state, row.data["pot"], row.data["root"]) == (row.id, "proposal", "cash", "WX-7")
    assert rules_of(led, row.id) == [spend.NAMED, spend.PROPOSAL]
    proposal = comments(b)[-1]
    assert proposal.startswith("PROPOSAL (spend): USD 3.50 from the cash "
                               "pot on WX-7 for: one eval pass on gpt-5.4-mini (request WX-7: the task at USD 3.50 of "
                               "USD 20.00 and the month at USD 3.50 of USD 50.00, with it).")
    assert "No answer in 60 min: nothing is spent, and the owner is asked." in proposal
    assert assigned(b) == [] and res.assigned == 0               # held: the plan's step is not approved
    assert any(u.startswith("WX-31: its plan's paid step of USD 3.50 (cash) waits for the Reviewer's agree")
               for u in res.unassigned)
    assert pass_(pol, reg, b, led).assigned == 0                 # a pass with no answer changes nothing

    b.say("WX-7", "reviewed: agree", by=REVIEWER)
    res = pass_(pol, reg, b, led)
    row = step(led)
    assert (row.state, row.outcome, row.data["approved_by"]) == ("approved", "approved", "multica-agent:a-reviewer")
    (t,) = [t for t in led.transitions(row.id) if t.rule == spend.APPROVED]
    assert (t.actor, t.reason) == ("multica-agent:a-reviewer",
                                   "Spend approved by the Reviewer: USD 3.50 from the cash pot for one eval pass on "
                                   "gpt-5.4-mini (the task at USD 3.50 of USD 20.00 and the month at USD 3.50 of USD "
                                   "50.00).")
    assert "spend.reviewed.agree" in rules_of(led, "board:WX-7")
    assert spend.burn("cash", led, root="WX-7") == spend.burn("cash", led, month="2026-11") == 3.5
    assert res.assigned == 2 and [a[0] for a in assigned(b)] == ["WX-31", "WX-32"]   # given in the same pass
    assert any(c.startswith("Spend approved by the Reviewer: USD 3.50") and "mention" not in c for c in comments(b))
    assert not asks.waiting("WX-7", led)                         # nobody was asked


# --- (b) over a cap -------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("pot, usd, why", [
    ("cash", 25, "the task would reach USD 25.00 of its USD 20.00 cap"),
    ("ops", 15, "the month would reach USD 15.00 of the USD 10.00 pot")])
def test_a_spend_over_the_task_or_the_month_cap_asks_the_owner_and_holds_the_items(pol, reg, released, pot, usd, why):
    b, led = released, SQLiteLedger()
    plan(pol, reg, b, pot=pot, usd=usd, what="a GPU hour")
    res = pass_(pol, reg, b, led, first=True)
    row = step(led)
    assert (row.state, row.data["why"]) == ("over_pot", why)
    assert rules_of(led, row.id) == [spend.NAMED, spend.OVER]
    assert not any("PROPOSAL (spend)" in c for c in comments(b))        # the Reviewer is not asked
    (ask,) = asks.waiting("WX-7", led)
    assert ask.data["needs"] == "owner" and ask.data["who"] == [ANN] \
        and ask.data["rule"].startswith(f"prices.yml: caps.{pot}@")
    posted = asked(b)[-1]
    assert posted.startswith(f"ASK (go): [WX-7](/wexby/issues/WX-7)'s plan names a paid step of USD {usd:.2f} from the {pot} pot for a GPU "
                             f"hour, and {why}.")
    assert "Reply: `go` or `hold`." in posted
    assert res.assigned == 0 and assigned(b) == []
    assert pass_(pol, reg, b, led).assigned == 0 and len(asked(b)) == 1

    b.say("WX-7", "go")                                          # Ann, the owner
    res = pass_(pol, reg, b, led)
    row = step(led)
    assert (row.state, row.data["approved_by"]) == ("approved", ANN)
    assert spend.burn(pot, led, root="WX-7") == usd
    assert res.assigned == 2 and asks.waiting("WX-7", led) == []


# --- (c) an objection and a timeout ---------------------------------------------------------------------------------
@pytest.mark.parametrize("answer", ["object", "timeout"])
def test_an_objection_or_no_answer_declines_the_spend_and_asks_the_owner(pol, reg, released, answer):
    b, led = released, SQLiteLedger()
    plan(pol, reg, b, pot="cash", usd=3.5, what="one eval pass")
    pass_(pol, reg, b, led, first=True)
    if answer == "object":
        b.say("WX-7", "reviewed: object: a cached run answers it for free", by=REVIEWER)
    else:
        b.tick(60)
    res = pass_(pol, reg, b, led)
    row = step(led)
    why = ("the Reviewer objected; its reason is in its comment" if answer == "object"
           else "the Reviewer gave no answer within 60 min")
    assert (row.state, row.closed, row.data["declined"]) == ("declined", None, why)
    assert rules_of(led, row.id) == [spend.NAMED, spend.PROPOSAL, spend.DECLINED]
    (ask,) = asks.waiting("WX-7", led)
    assert ask.data["needs"] == "owner" and asked(b)[-1].startswith(
        f"ASK (go): [WX-7](/wexby/issues/WX-7)'s plan names a paid step of USD 3.50 from the cash pot for one eval pass, and {why}.")
    assert res.assigned == 0 and spend.burn("cash", led) == 0

    b.say("WX-7", "hold: not this month")                          # the owner declines it too
    res = pass_(pol, reg, b, led)
    row = step(led)
    assert (row.state, row.outcome) == ("declined", "declined") and row.closed is not None
    assert res.assigned == 0 and spend.burn("cash", led) == 0
    assert "was declined" in dispatch.spend.holds(led.get("board:WX-7"), "WX-31", led)


def test_a_late_agree_approves_nothing(pol, reg, released):
    b, led = released, SQLiteLedger()
    plan(pol, reg, b, pot="cash", usd=3.5, what="one eval pass")
    pass_(pol, reg, b, led, first=True)
    b.tick(61)
    b.say("WX-7", "reviewed: agree", by=REVIEWER)
    pass_(pol, reg, b, led)
    assert step(led).state == "declined" and "spend.reviewed.late" in rules_of(led, "board:WX-7")


# --- (d) another plan's approval ------------------------------------------------------------------------------------
def test_another_plans_approval_starts_nothing_and_one_spend_waits_per_issue(pol, reg, released):
    b, led = released, SQLiteLedger()
    plan(pol, reg, b, items=ITEMS[:1], pot="cash", usd=3, what="the first eval")
    plan(pol, reg, b, items=ITEMS[:2], pot="cash", usd=4, what="the second eval")    # files WX-32 only
    pass_(pol, reg, b, led, first=True)
    first, second = step(led, 0), step(led, 1)
    assert (first.state, second.state) == ("proposal", "named")                       # one waits per issue
    assert len([c for c in comments(b) if "PROPOSAL (spend)" in c]) == 1
    b.say("WX-7", "reviewed: agree", by=REVIEWER)
    pass_(pol, reg, b, led)
    assert [step(led, n).state for n in (0, 1)] == ["approved", "proposal"]           # the next is put to it now
    assert [a[0] for a in assigned(b)] == ["WX-31"]               # WX-32 waits for its own plan's step
    b.say("WX-7", "reviewed: agree", by=REVIEWER)
    pass_(pol, reg, b, led)
    assert step(led, 1).state == "approved" and [a[0] for a in assigned(b)] == ["WX-31", "WX-32"]
    assert spend.burn("cash", led, root="WX-7") == 7


# --- (e) a kind that follows a pot ----------------------------------------------------------------------------------
def test_an_aws_spend_draws_on_the_cash_pot(pol, reg, released):
    b, led = released, SQLiteLedger()
    plan(pol, reg, b, pot="aws", usd=2, what="a day of one GPU box")
    pass_(pol, reg, b, led, first=True)
    row = step(led)
    assert (row.data["kind"], row.data["pot"]) == ("aws", "cash")
    assert "PROPOSAL (spend): USD 2.00 from the cash pot on WX-7" in comments(b)[-1]
    b.say("WX-7", "reviewed: agree", by=REVIEWER)
    pass_(pol, reg, b, led)
    assert spend.burn("cash", led) == 2 and spend.pot_of("azure", pol) == "cash" and spend.pot_of("gpu", pol) == "gpu"


# --- (f) a team with no pots ----------------------------------------------------------------------------------------
def test_with_no_pots_a_spend_is_refused_and_a_plan_without_one_is_given_as_before(bare, reg, released):
    (bare / "prices.yml").write_text((PACKS / "default" / "prices.yml").read_text())    # no caps, so no pot
    pol = load(bare)
    b, led = released, SQLiteLedger()
    r = planner_call(pol, reg, b, {"issue": "WX-7", "items": ITEMS[:1],
                                   "spend": {"pot": "cash", "usd": 3, "what": "an eval"}})
    assert r["isError"] and text(r) == ("Refused, nothing filed: no pot pays for `cash`. Your prices.yml has no pot, "
                                        "so a paid step needs the owner's word, asked as any decision. Without a "
                                        "spend, the plan is filed as before.")
    assert "WX-31" not in b.issues
    plan(pol, reg, b, items=ITEMS[:1])
    res = pass_(pol, reg, b, led, first=True)
    assert spend.steps(led) == [] and res.assigned == 1


def test_a_named_pot_the_rules_dropped_since_asks_the_owner(pol, reg, released, rules):
    b, led = released, SQLiteLedger()
    plan(pol, reg, b, pot="gpu", usd=30, what="a fine-tune")
    (rules / "prices.yml").write_text((rules / "prices.yml").read_text().replace("  gpu:\n    task: 100\n    "
                                                                                 "counts: approved\n", ""))
    pass_(load(rules), reg, b, led, first=True)
    row = step(led)
    assert row.state == "over_pot" and row.data["why"] == "no pot pays for `gpu`: prices.yml has the pots cash, ops"
    assert asked(b)[-1].startswith("ASK (go): [WX-7](/wexby/issues/WX-7)'s plan names a paid step of USD 30.00 from the gpu pot")


def test_the_schema_refuses_an_estimate_of_0_or_a_second_line(pol, reg, released):
    for paid, why in (({"pot": "cash", "usd": 0, "what": "x"}, "`spend`.usd is above 0"),
                      ({"pot": "cash", "usd": True, "what": "x"}, "`spend`.usd is a number"),
                      ({"pot": "cash", "usd": 2, "what": "a\nb"}, "`spend`.what has the wrong form")):
        r = planner_call(pol, reg, released, {"issue": "WX-7", "items": ITEMS[:1], "spend": paid})
        assert r["isError"] and why in text(r)


def test_nothing_is_checked_while_the_control_issue_holds_but_an_answer_still_settles(pol, reg, released):
    b, led = released, SQLiteLedger()
    plan(pol, reg, b, pot="cash", usd=3, what="an eval")
    row_led = SQLiteLedger()
    res = delegation.spends(None, pol, row_led, T0, False, None)
    assert res == delegation.Result()                   # no board: nothing at all
    pass_(pol, reg, b, led, first=True)
    assert step(led).state == "proposal"
    other = delegation.spends(object(), pol, led, T0 + timedelta(minutes=b.clock + 1), True, None)
    assert other.proposed == [] and step(led).state == "proposal"      # held: nothing new, nothing lost


# --- the pot as a budget ------------------------------------------------------------------------------------------
def test_the_days_reading_counts_a_pots_approved_steps_and_metrics_never_counts_them_as_spend(pol, reg, released):
    b, led = released, SQLiteLedger()
    plan(pol, reg, b, pot="cash", usd=3.5, what="an eval")
    pass_(pol, reg, b, led, first=True)
    b.say("WX-7", "reviewed: agree", by=REVIEWER)
    pass_(pol, reg, b, led)
    now = T0 + timedelta(minutes=b.clock + 1)
    (cash,) = [r for r in spend.read(pol, led, now) if r.data["budget"] == "cash"]
    assert (cash.data["mtd"], cash.data["runs"], cash.state) == (3.5, 0, "open")
    assert metrics.measure(pol, led, T0 - timedelta(days=1), now)["cost_per_merged_change"] is None
    assert step(led).cost is None


def test_the_pot_word_sets_a_pots_caps_and_keeps_it_a_pot(pol):
    lv = control.Levers(pots={"cash": ({"month": 10.0, "task": 5.0}, "ann")})
    got = control.applied(pol, lv).caps["cash"]
    assert (got["month"], got["task"], got["counts"], got["kinds"]) == (10.0, 5.0, "approved", ["aws", "azure"])


@pytest.mark.parametrize("caps, why", [
    ("x: {month: 5, counts: approved, runs: false}", "a pot counts only the paid steps approved from it"),
    ("x: {month: 5, counts: approved, models: [claude-*]}", "Drop `models`, or `counts`"),
    ("x: {month: 5, kinds: [aws]}", "Add `counts: approved`, or drop `kinds`"),
    ("x: {month: 5, counts: bills}", "caps.x.counts is usage"),
    ("x: {month: 5, counts: approved, kinds: [y]}\n  y: {month: 5, counts: approved}", "which is a pot of its own"),
    ("x: {month: 5, counts: approved, kinds: [aws]}\n  y: {month: 5, counts: approved, kinds: [aws]}",
     "which draws on x already")])
def test_a_pot_the_file_cannot_hold_names_its_key(bare, caps, why):
    (bare / "prices.yml").write_text((bare / "prices.yml").read_text() + f"caps:\n  {caps}\n")
    with pytest.raises(policy.PolicyError, match="prices.yml: caps") as e:
        policy.load(bare)
    assert why in str(e.value)


def test_a_spend_connection_that_names_a_pot_is_left_out(pol):
    class Source:
        name, budgets = "aws-costs", {"cash": "acct"}
    keys, failed = spend._keys(Source(), pol)
    assert keys == {} and failed == ["spend aws-costs: `budgets` names cash, a pot, which counts the paid steps "
                                     "approved from it and never a bill"]


def test_a_plan_comment_reads_its_spend_line_back():
    body = plans.text("WX-7", [plans.Item("WX-31", "A", "Builder", 1)], spend.line(spend.Step("aws", 2, "a box"), "USD"))
    assert plans.parse(body)[1] == [plans.Item("WX-31", "A", "Builder", 1)]
    assert spend.parse(body) == spend.Step("aws", 2.0, "a box")
    assert spend.parse(plans.text("WX-7", [plans.Item("WX-31", "A", "Builder", 1)])) is None


def test_only_the_planners_plan_names_a_spend(pol, reg, released):
    """A person typing the plan's shape with a SPEND line names nothing (core.plans `track`)."""
    b, led = released, SQLiteLedger()
    body = plans.text("WX-7", [plans.Item("WX-40", "A", "Builder", 1)], spend.line(spend.Step("cash", 2, "x"), "USD"))
    b.say("WX-7", body)
    pass_(pol, reg, b, led, first=True)
    assert spend.steps(led) == []
    ev = Event("board", "issue.comment", T0, "WX-7", Actor("u-ann", "Ann", "person"), {"text": body}, id="x")
    assert plans.track(ev, None, pol, led, reg) is None


def test_the_planners_brief_names_the_wait_and_drops_it_once_the_watch_approved_it(pol, reg, released):
    """The brief replays the board (core.brief): the plan names its step, and the watch's approval note ends the wait."""
    from mandately.core import brief
    from test_plan_dispatch import connect
    b, led = released, SQLiteLedger()
    plan(pol, reg, b, pot="cash", usd=3.5, what="an eval")
    pass_(pol, reg, b, led, first=True)
    row, ledger = brief.read(connect(b, "mul_planner"), "WX-7", pol, reg)
    said = brief.brief_text("WX-7", None, row, pol, ledger)
    assert "Its plan's paid step of USD 3.50 (cash) for an eval is not approved: the items that plan lists wait " \
           "until the Reviewer agrees to it inside its pot, or the owner says `go`." in said
    b.say("WX-7", "reviewed: agree", by=REVIEWER)
    pass_(pol, reg, b, led)
    row, ledger = brief.read(connect(b, "mul_planner"), "WX-7", pol, reg)
    assert "paid step" not in brief.brief_text("WX-7", None, row, pol, ledger)
