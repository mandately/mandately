"""The control issue's values (STK-3042 B50): `split <p>/<h>`, `autorelease off|D/E` and `pot <budget> <caps>` set a
value of the rules from the control issue, in place of the file's, from the next pass until the word alone goes back:
selection.yml's `params.split` and `params.autorelease`, and a budget's caps in prices.yml. The control plane's words
(its cp/steps/control.py: `split` to its value `split`, `pot` and `autorelease` to its value `delegation`, both
outranking the policy file until the next word; tools/delegation.py `parse`).

Through `watch.run_once` on test_delegation.py's board in memory, on the default pack with its auto-release rows and
two budgets written here. WX-50 is the control issue."""
from __future__ import annotations

from datetime import timedelta

import pytest

from mandately.core import control, dispatch, engine, health, policy, spend, watch
from mandately.core.events import Actor
from mandately.core.ledger import SQLiteLedger
from test_delegation import ANN, BO, REVIEWER, T0, Board, rules

CONTROL = "WX-50"
CAPS = "caps:\n  agents: {month: 400, task: 25}\n  actions: {month: 10, runs: false}\n"
BOB = Actor(BO, "Bo", "person")


def pol_with(tmp_path, **params) -> policy.PolicySet:
    """test_delegation.py's rules, with a `wip` and a `split`, and two budgets in prices.yml."""
    rules(tmp_path, **{"wip": 4, "split": "60/40", **params})
    d = tmp_path / ".mandately"
    (d / "prices.yml").write_text((d / "prices.yml").read_text() + CAPS)
    pol = policy.load(d)
    pol.reviewers = pol.release_reviewers = ("agent-review",)
    return pol


def board() -> Board:
    b = Board()
    b.add("issue.created", 0, CONTROL, Actor(ANN, "Ann", "person"), status="todo", title="Control")
    return b


def steer(b: Board, minutes: float, text: str, by: Actor = BOB) -> None:
    b.add("issue.comment", minutes, CONTROL, by, text=text)


def run(pol, led, b, minutes: float, first: bool = False) -> watch.PassResult:
    return watch.run_once(pol, led, b, start=T0 - timedelta(minutes=5) if first else None,
                          now=T0 + timedelta(minutes=minutes), control_issue=CONTROL)


def words(led) -> list[tuple[str, str, str]]:
    return [(t.rule, t.verdict, t.reason) for t in led.transitions(f"board:{CONTROL}") if t.rule.startswith("control.")]


# --- the words -------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("text,lever,n,budget", [
    ("split 70/30", "split", "70/30", ""), ("**Split** 50 / 50: the harness week", "split", "50 / 50", ""),
    ("split", "split", None, ""),
    ("autorelease off", "autorelease", "off", ""), ("autorelease d/e - back to normal", "autorelease", "d/e", ""),
    ("autorelease", "autorelease", None, ""),
    ("pot agents 300/20", "pot", "300/20", "agents"), ("pot actions $20", "pot", "$20", "actions"),
    ("pot agents", "pot", None, "agents"), ("pot", "pot", None, ""),
])
def test_split_autorelease_and_pot_are_read_from_the_first_line(text, lever, n, budget):
    w = control.parse(text)
    assert (w.lever, w.said, w.n, w.role) == (lever, lever, n, budget)


@pytest.mark.parametrize("text", ["splitting the work", "autorelease-off", "pots and pans", "potato 3"])
def test_a_run_together_word_is_no_lever_word(text):
    assert control.parse(text) is None


def test_the_new_words_are_no_command_anywhere():
    for word in ("split", "autorelease", "pot"):
        assert word not in engine.commands.COMMANDS


# --- with no word said, the files decide -----------------------------------------------------------------------------
def test_with_no_word_the_pass_reads_the_files_as_they_are(tmp_path):
    pol, b, led = pol_with(tmp_path), board(), SQLiteLedger()
    r = run(pol, led, b, 1, first=True)
    lv = control.levers(CONTROL, led)
    assert control.applied(pol, lv) is pol and r.levers == []
    assert (lv.split, lv.autorelease, lv.pots) == (None, None, {})


# --- split ------------------------------------------------------------------------------------------------------------
def test_split_sets_the_share_for_the_next_admission_until_split_alone(tmp_path, monkeypatch):
    pol, b, led = pol_with(tmp_path), board(), SQLiteLedger()
    seen = []
    real = dispatch.run
    monkeypatch.setattr(dispatch, "run", lambda board, policy, *a, **k: (seen.append(
        policy.selection["params"].get("split")), real(board, policy, *a, **k))[1])
    steer(b, 1, "split 75/25")
    r = run(pol, led, b, 2, first=True)
    assert seen == ["75/25"] and pol.selection["params"]["split"] == "60/40"       # the file itself is never changed
    assert words(led) == [("control.split", "proceed",
                           "Split 75/25 (product/harness) from the next admission: harness work holds at most 1 of 4 "
                           "slots while product work waits, and borrows free slots only while none waits. Before, "
                           "selection.yml said 60/40.")]
    assert r.levers == ["Split: bo@wexby.example said `split 75/25` on WX-50, in place of selection.yml's 60/40, until `split` there."]
    steer(b, 3, "split")
    run(pol, led, b, 4)
    assert seen[-1] == "60/40" and control.levers(CONTROL, led).split is None
    assert words(led)[-1][2] == "Split goes back to selection.yml: 60/40. Before, `split 75/25` stood."


@pytest.mark.parametrize("text,reason", [
    ("split 70/20", "`70/20` is no split, so nothing changed: say product/harness as two whole numbers that make 100, "
                    "such as `split 60/40`."),
    ("split the work", "`the work` is no split, so nothing changed: say product/harness as two whole numbers that make "
                       "100, such as `split 60/40`."),
])
def test_a_split_that_does_not_make_100_is_refused(tmp_path, text, reason):
    pol, b, led = pol_with(tmp_path), board(), SQLiteLedger()
    steer(b, 1, text)
    run(pol, led, b, 2, first=True)
    assert words(led) == [("control.split", "refuse", reason)] and control.levers(CONTROL, led).split is None


# --- autorelease ------------------------------------------------------------------------------------------------------
def test_autorelease_off_stops_the_release_by_delegation_until_autorelease_alone(tmp_path):
    pol, b, led = pol_with(tmp_path), board(), SQLiteLedger()
    steer(b, 1, "autorelease off")
    b.file("WX-1", 2)
    first = run(pol, led, b, 10, first=True)
    assert first.delegation.proposed == [] and b.woken == []
    assert words(led) == [("control.autorelease", "proceed",
                           "`autorelease off` from the next pass: selection.yml's rows read it as `autorelease_off`. "
                           "Before, selection.yml said D/E.")]
    assert first.levers == ["Release by delegation: bo@wexby.example said `autorelease off` on WX-50, in place of selection.yml's "
                            "D/E, until `autorelease` there."]
    steer(b, 11, "autorelease")
    then = run(pol, led, b, 12)
    assert then.delegation.proposed == ["WX-1"] and [(ref, agent) for ref, agent, _ in b.woken] == [
        ("WX-1", REVIEWER.id)]


def test_autorelease_d_e_turns_on_what_the_file_left_off(tmp_path):
    pol, b, led = pol_with(tmp_path, autorelease="off"), board(), SQLiteLedger()
    steer(b, 1, "autorelease D/E")
    b.file("WX-1", 2)
    assert run(pol, led, b, 10, first=True).delegation.proposed == ["WX-1"]
    assert words(led)[0][2] == ("`autorelease D/E` from the next pass: selection.yml's rows read it as "
                                "`delegation_on`. Before, selection.yml said off.")


def test_an_autorelease_of_another_level_is_refused(tmp_path):
    pol, b, led = pol_with(tmp_path), board(), SQLiteLedger()
    steer(b, 1, "autorelease D")
    run(pol, led, b, 2, first=True)
    assert words(led) == [("control.autorelease", "refuse", "`D` is no level of `autorelease`, so nothing changed. Say "
                                                            "`autorelease off` or `autorelease D/E`.")]


def test_split_and_autorelease_need_a_selection_yml(tmp_path):
    pol = pol_with(tmp_path)
    (tmp_path / ".mandately" / "selection.yml").unlink()
    pol, b, led = policy.load(tmp_path / ".mandately"), board(), SQLiteLedger()
    steer(b, 1, "split 70/30")
    steer(b, 2, "autorelease off")
    run(pol, led, b, 3, first=True)
    assert [(r, v) for r, v, _ in words(led)] == [("control.split", "refuse"), ("control.autorelease", "refuse")]
    assert words(led)[0][2] == "Your rules have no selection.yml, so `split` changes nothing."


# --- pot --------------------------------------------------------------------------------------------------------------
def test_pot_sets_a_budgets_caps_for_the_next_reading_until_pot_alone(tmp_path, monkeypatch):
    pol, b, led = pol_with(tmp_path), board(), SQLiteLedger()
    seen = []
    real = spend.run
    monkeypatch.setattr(spend, "run", lambda board, policy, *a, **k: (seen.append(
        {n: (c["month"], c["task"]) for n, c in policy.caps.items()}), real(board, policy, *a, **k))[1])
    steer(b, 1, "pot agents 300/20")
    steer(b, 2, "pot actions $12.5")
    r = run(pol, led, b, 3, first=True)
    assert seen == [{"agents": (300.0, 20.0), "actions": (12.5, None)}]
    assert pol.caps["agents"]["month"] == 400.0                                     # the file itself is never changed
    assert [reason for _, _, reason in words(led)] == [
        "The agents budget's caps from the next reading: 300 USD a month and 20 USD a task, was 400 and 25 (prices.yml).",
        "The actions budget's caps from the next reading: 12.5 USD a month, was 10 (prices.yml)."]
    assert r.levers == [
        "Budget agents: bo@wexby.example said `pot agents 300/20` on WX-50, in place of prices.yml's caps, until `pot agents` there.",
        "Budget actions: bo@wexby.example said `pot actions 12.5` on WX-50, in place of prices.yml's caps, until `pot actions` there."]
    steer(b, 4, "pot agents")
    run(pol, led, b, 5)
    lv = control.levers(CONTROL, led)
    assert set(lv.pots) == {"actions"}
    assert control.applied(pol, lv).caps["agents"]["month"] == 400.0
    assert words(led)[-1][2] == ("The agents budget's caps go back to prices.yml: 400 USD a month and 25 USD a task. "
                                 "Before, `pot agents 300/20` stood.")


@pytest.mark.parametrize("text,reason", [
    ("pot gpu 100", "gpu is no budget in prices.yml `caps`, so nothing changed. Its budgets: actions, agents."),
    ("pot agents 20", "The agents budget has a month and a task cap: say both, such as `pot agents 400/25`. Nothing "
                      "changed."),
    ("pot actions 10/5", "The actions budget has a month cap only: say one amount, such as `pot actions 10`. Nothing "
                         "changed."),
    ("pot agents 20/50", "A task's cap above the month's is a typo, so nothing changed: say `pot agents <month>/<task>`, "
                         "the task's the smaller."),
    ("pot agents 0/0", "An amount is above 0 and at most 100000, so nothing changed: say `pot agents 400/25`."),
    ("pot agents lots", "An amount is above 0 and at most 100000, so nothing changed: say `pot agents 400/25`."),
    ("pot", "Say which budget and its caps, such as `pot agents 400/25`. Nothing changed."),
])
def test_a_pot_the_budget_cannot_take_is_refused_with_its_reason(tmp_path, text, reason):
    pol, b, led = pol_with(tmp_path), board(), SQLiteLedger()
    steer(b, 1, text)
    run(pol, led, b, 2, first=True)
    assert words(led) == [("control.pot", "refuse", reason)] and control.levers(CONTROL, led).pots == {}


# --- who may say them, and where they show --------------------------------------------------------------------------
@pytest.mark.parametrize("text,rule", [("split 70/30", "control.split"), ("autorelease off", "control.autorelease"),
                                       ("pot agents 300/20", "control.pot")])
def test_a_word_from_someone_without_release_is_refused(tmp_path, text, rule):
    pol, b, led = pol_with(tmp_path), board(), SQLiteLedger()
    steer(b, 1, text, Actor("cy@wexby.example", "Cy", "person"))
    run(pol, led, b, 2, first=True)
    assert [(r, v) for r, v, _ in words(led)] == [(rule, "refuse")]
    lv = control.levers(CONTROL, led)
    assert control.applied(pol, lv) is pol


def test_mand_health_lists_the_values_a_word_set(tmp_path):
    pol, b, led = pol_with(tmp_path), board(), SQLiteLedger()
    steer(b, 1, "split 75/25")
    steer(b, 2, "autorelease off")
    steer(b, 3, "pot agents 300/20")
    run(pol, led, b, 4, first=True)
    (f,) = [f for f in health.check(pol, led, T0 + timedelta(minutes=5), T0) if f.kind == "control_values"]
    assert f.count == 3 and f.data["values"] == [
        {"word": "split 75/25", "by": BO}, {"word": "autorelease off", "by": BO},
        {"word": "pot agents 300/20", "by": BO}]
