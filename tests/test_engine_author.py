"""Lane B's additive core change (STK-2620): a land row keeps who made the change, whichever event opened it."""
from __future__ import annotations

import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from mandately.core import engine, policy
from mandately.core.events import Actor, Event
from mandately.core.ledger import SQLiteLedger

PACK = Path(__file__).resolve().parents[1] / "src" / "mandately" / "packs" / "default"
T0 = datetime(2026, 11, 16, 9, 0, tzinfo=timezone.utc)


@pytest.fixture
def pol(tmp_path: Path) -> policy.PolicySet:
    d = tmp_path / ".mandately"
    shutil.copytree(PACK, d)
    (d / "people.yml").write_text("owner: [ann]\nroles:\n  go: [ann]\nagents: []\n")
    return policy.load(d)


def test_a_row_opened_by_its_merge_keeps_the_author_not_the_merger(pol):
    led = SQLiteLedger()
    e = Event("git", "pr.merged", T0, "wx/api#5", Actor("ann", "Ann"),
              {"repo": "wx/api", "number": 5, "paths": ["a.py"], "merged_by": "ann", "author": "claude-bot",
               "author_type": "agent"})
    engine.apply(e, pol, led)
    assert led.get("git:wx/api#5").data == {"repo": "wx/api", "number": 5, "author": "claude-bot",
                                            "author_type": "agent", "paths": ["a.py"]}


def test_a_later_event_fills_a_missing_author_and_never_overwrites_one(pol):
    led = SQLiteLedger()
    engine.apply(Event("git", "pr.review", T0, "wx/api#6", Actor("ann", "Ann"), {"state": "commented"}), pol, led)
    assert "author" not in led.get("git:wx/api#6").data
    engine.apply(Event("git", "pr.merged", T0 + timedelta(minutes=5), "wx/api#6", Actor("ann", "Ann"),
                       {"paths": ["a.py"], "author": "dev", "author_type": "person"}), pol, led)
    engine.apply(Event("git", "pr.comment", T0 + timedelta(minutes=6), "wx/api#6", Actor("ann", "Ann"),
                       {"text": "thanks", "author": "someone-else"}), pol, led)
    assert led.get("git:wx/api#6").data["author"] == "dev"
