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
