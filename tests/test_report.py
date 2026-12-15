"""`mand report`'s What the rules said: the asks that agreed, and nothing to compare when no ask was made (STK-3991).

Reports' What the rules said and Overview say it the same way (admin/reports.js `rpVerdicts`, cli/overview.py `asked`).
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from mandately.cli import report as report_cli
from mandately.core import policy
from mandately.core.ledger import Row, SQLiteLedger, Transition

PACK = Path(__file__).resolve().parents[1] / "src" / "mandately" / "packs" / "default"
T0 = datetime(2026, 11, 16, tzinfo=timezone.utc)        # a Monday
WEEK = (T0, T0 + timedelta(days=7))


@pytest.fixture
def pol() -> policy.PolicySet:
    return policy.load(PACK)


def ledger(*verdicts: tuple[str, bool | None]) -> SQLiteLedger:
    """One issue, and a transition on it for each (verdict, agrees) in the week."""
    led = SQLiteLedger()
    led.put(Row("board:WX-1", "request", "todo", T0, T0))
    for i, (verdict, agrees) in enumerate(verdicts):
        led.record(Transition("board:WX-1", T0 + timedelta(hours=i + 1), "in_progress", "agent-claude", "agent",
                              from_state="todo", event=f"e{i}", verdict=verdict, rule="classes.C.start",
                              agrees=agrees))
    return led


def said(pol, led, week: bool = True) -> list[str]:
    text = report_cli.report_text(report_cli.report_data(pol, led, *WEEK, None, week=week), "Week 47", "l.db")
    lines = text.splitlines()
    at = lines.index("What the rules said")
    return lines[at + 1:at + 5]


def test_a_week_with_no_ask_says_there_is_nothing_to_compare(pol):
    lines = said(pol, ledger(("proceed", True), ("proceed", False)))
    assert lines[1] == "  Needed a person's word         0  No ask this week, so there is nothing to compare."
    assert lines[0] == "  Went ahead without a person    2"
    assert not any("agreed" in line for line in lines)


def test_a_period_with_no_ask_says_so_for_the_period(pol):
    lines = said(pol, ledger(("proceed", True)), week=False)
    assert lines[1] == "  Needed a person's word         0  No ask in this period, so there is nothing to compare."


def test_a_week_with_asks_keeps_how_many_agreed(pol):
    lines = said(pol, ledger(("ask", True), ("ask", False), ("proceed", True)))
    assert lines[1] == "  Needed a person's word         2  (1 agreed with what happened, 1 did not)"
    assert "nothing to compare" not in "\n".join(lines)


def test_the_report_says_whether_mandately_ran_without_a_person_against_each_target(pol):
    """STK-5763: core.metrics `upkeep` as one section, the last 7 days beside the 7 before, each target and whether
    the 7 days met it, and the days in a row that met every one."""
    text = report_cli.report_text(report_cli.report_data(pol, ledger(("proceed", True)), *WEEK, None, week=True),
                                  "Week 47", "l.db")
    lines = text.splitlines()
    at = lines.index("Running without a person, the 7 days to 22 November 2026 against the 7 before")
    assert [" ".join(x.split()) for x in lines[at + 1:at + 8]] == [
        "last 7 days 7 before target",
        "Escape lines a day 0 0 at most 10: met",
        "Repeat requests opened again 0 of 0 0 of 0 at most 20%: met",
        "Heals that hold 0 of 0 0 of 0 at least 90% for each heals.yml row: met",
        "Fixes by hand by a person 0 0 at most 0: met",
        "The owner's answers a day 0 0 no target",
        "Every target met: 15 days in a row."]
