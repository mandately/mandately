"""A plan's environment (STK-3040): each item's brief read against the team's test command, lifecycle.yml
`test_command`, as the control plane's `cp/brief_env.py` reads a brief against CI's. A note on the request,
never a refusal; without the key nothing is read.

The reading on its own, the key as core.policy checks it, and the note end to end through `watch.run_once` with the real
Multica connection on test_plan_dispatch.py's board."""
from __future__ import annotations

import pytest

from mandately.core import environment, policy
from mandately.core.ledger import SQLiteLedger
from test_plan_dispatch import ITEMS, pass_, planner_call, pol, reg, released, rules  # noqa: F401

COMMAND = "python -m pytest tests -q"


@pytest.mark.parametrize("command, prog", [
    ("python -m pytest tests -q", ("pytest", "tests -q")),
    ("python3.12 -m pytest", ("pytest", "")),
    ("CI=1 uv run pytest tests", ("pytest", "tests")),
    ("npx vitest run", ("vitest", "run")),
    ("scripts/check.sh", ("scripts/check.sh", "")),
    ("npm test", ("npm", "test")),
])
def test_the_program_of_a_test_command(command, prog):
    assert environment.program(command) == prog


def test_a_narrower_command_or_bare_test_files_in_the_checks_are_found_and_the_rest_of_the_brief_is_not_read():
    brief = ("Copy the form from the old page. The last attempt ran `pytest tests/test_old.py` and missed the rest.\n\n"
             "## Checks (L1)\n\nRun `pytest tests/test_login.py -q` and `pytest tests/test_form.py::test_states`.\n")
    assert environment.findings(brief, COMMAND) == ["runs `pytest tests/test_login.py -q`",
                                                    "runs `pytest tests/test_form.py::test_states`"]
    labelled = "Mirror the form.\n\n- **Tests:** `tests/test_login.py` and `tests/test_form.py`, as before.\n"
    assert environment.findings(labelled, COMMAND) == ["names `tests/test_login.py` without it",
                                                       "names `tests/test_form.py` without it"]
    # CI's whole command in the checks: the files named beside it are the new tests
    whole = "## Done when\n\n`python -m pytest tests -q` passes, with `tests/test_login.py` new.\n"
    assert environment.findings(whole, COMMAND) == []
    assert environment.findings(brief, None) == [] and environment.findings("No checks here.", COMMAND) == []


def test_a_command_with_no_arguments_is_never_narrower():
    brief = "## Verification\n\nRun `scripts/check.sh lint`, then `scripts/check.sh tests 1/2`.\n"
    assert environment.findings(brief, "scripts/check.sh") == []
    assert environment.findings("## Tests\n\nCover `tests/test_cli.py`.\n", "scripts/check.sh") == [
        "names `tests/test_cli.py` without it"]


@pytest.mark.parametrize("value", ["[pytest, tests]", "''", "|\n  pytest\n  more"])
def test_the_key_is_one_command_on_one_line(rules, value):  # noqa: F811
    lifecycle = rules / "lifecycle.yml"
    lifecycle.write_text(lifecycle.read_text() + f"test_command: {value}\n")
    with pytest.raises(policy.PolicyError, match=r"lifecycle.yml: `test_command` is the one command your CI runs"):
        policy.load(rules)


def briefs() -> list[dict]:
    return [{**ITEMS[0], "brief": "Copy the form.\n\n## Checks\n\nRun `pytest tests/test_login.py`.\n"},
            {**ITEMS[1], "brief": "Cover the form's three states.\n\nTests: `tests/test_form.py`.\n"},
            {**ITEMS[2], "brief": f"Post the form to /v1/login.\n\n## Checks\n\n`{COMMAND}`\n"}]


def notes(b) -> list[tuple[str, str]]:
    return [(k, e["content"]) for k, tl in b.timelines.items() for e in tl
            if "differ from your test command" in e.get("content", "")]


def test_a_plan_whose_briefs_differ_from_the_test_command_get_one_note(rules, reg, released):  # noqa: F811
    lifecycle = rules / "lifecycle.yml"
    lifecycle.write_text(lifecycle.read_text() + f"test_command: {COMMAND}\n")
    pol = policy.load(rules)
    assert pol.test_command == COMMAND
    b, led = released, SQLiteLedger()
    r = planner_call(pol, reg, b, {"issue": "WX-7", "items": briefs()})
    assert not r["isError"]
    pass_(pol, reg, b, led, first=True)
    text = ("The checks in the plan for WX-7 differ from your test command, `python -m pytest tests -q` (lifecycle.yml "
            "`test_command`): WX-31 runs `pytest tests/test_login.py`; WX-32 names `tests/test_form.py` without it. CI "
            "runs the whole command. Name it in each brief, or say why the item runs less. Nothing waits on this note.")
    assert notes(b) == [("WX-7", f"{text}\n\n{pol.signature}")] and "mention://" not in text
    (t,) = [t for t in led.transitions("board:WX-7") if t.rule == environment.RULE]
    assert (t.actor, t.verdict, t.reason) == ("mandately", "record", text)
    assert led.get("board:WX-33").data.get("environment") is None
    for _ in range(2):
        pass_(pol, reg, b, led)
    assert len(notes(b)) == 1


def test_without_the_key_or_with_writes_off_nothing_is_posted(rules, reg, released):  # noqa: F811
    pol = policy.load(rules)
    assert pol.test_command is None
    b, led = released, SQLiteLedger()
    planner_call(pol, reg, b, {"issue": "WX-7", "items": briefs()})
    pass_(pol, reg, b, led, first=True)
    assert notes(b) == [] and not any(t.rule == environment.RULE for t in led.transitions())

    lifecycle = rules / "lifecycle.yml"
    lifecycle.write_text(lifecycle.read_text() + f"test_command: {COMMAND}\n")
    pol, b2, led = policy.load(rules), type(released)(), SQLiteLedger()
    b2.say("WX-7", "release")
    b2.run("WX-7", "t-plan", "a-planner")
    planner_call(pol, reg, b2, {"issue": "WX-7", "items": briefs()})
    pass_(pol, reg, b2, led, writes=False, first=True)
    assert notes(b2) == [] and [t.rule for t in led.transitions("board:WX-7") if t.rule == environment.RULE] == [
        environment.RULE]                       # recorded all the same, posted once writes are on
    pass_(pol, reg, b2, led)
    assert [k for k, _ in notes(b2)] == ["WX-7"]
