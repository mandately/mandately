"""The baseline (STK-2620): a history captured through the connections onto the ledger, measured by core.metrics.

The board and git are the recorded-shape fakes of fake_http.py; the numbers below follow from their timelines.
"""
from __future__ import annotations

import json
import shutil
from datetime import timedelta
from pathlib import Path

import pytest

from mandately import baseline
from mandately.core import health, policy, watch
from mandately.core.ledger import SQLiteLedger
from fake_http import SINCE, UNTIL, board, forge

PACK = Path(__file__).resolve().parents[1] / "src" / "mandately" / "packs" / "default"


@pytest.fixture
def pol(tmp_path: Path) -> policy.PolicySet:
    d = tmp_path / ".mandately"
    shutil.copytree(PACK, d)
    (d / "people.yml").write_text("owner: [ann]\nroles:\n  release: [ann]\n  go: [ann]\n  ship: [ann]\n"
                                  "agents: [claude]\naliases: {ann@wexby.example: ann}\n")
    return policy.load(d)


def test_a_capture_records_the_history_and_measures_it(pol):
    led = SQLiteLedger()
    b, _ = board()
    f, _ = forge(issue_prefix="WX")
    r = baseline.capture(pol, led, b, f, SINCE, UNTIL)
    json.dumps(r)                                                    # what `mand baseline` writes to disk
    assert r["counts"] == {"read_board": 8, "read_git": 6, "recorded": 14}
    assert r["sources"] == {"board": "multica", "git": "github", "board_truncated": ["WX-3"]}
    assert r["window"] == {"from": SINCE.isoformat(), "to": UNTIL.isoformat(), "weeks": 0.14}
    assert r["merged_changes"] == 2 and r["agent_made_share"] == 0.5          # #7 (an agent session), the hotfix
    assert r["issues_done"] == 1 and r["release_to_done_median_h"] == 3.5     # from Ann's `release` to done
    assert r["filed_to_done_median_h"] == 4.0
    assert r["review_wait_median_h"] == 3.2 and r["open_to_merge_median_h"] == 4.0
    assert r["decisions"] == 3                         # the release, the go on #7, the approval of #7
    assert set(r["unknown"]) == {"cost_per_merged_change", "deploys"}
    # oversight: the approval of #7 came 3.2 h after it opened, counted as a review's 30 minutes, over 2 merged
    assert (r["oversight_minutes"], r["oversight_hours_per_merged"]) == (30.0, 0.25)
    assert r["unknown"]["deploys"] == baseline.NO_SOURCE["deploys"]
    assert all(k in r for k, _ in baseline.MEASURES)


def test_the_watch_carries_on_where_the_baseline_ended(pol):
    led = SQLiteLedger()
    b, _ = board()
    f, _ = forge(issue_prefix="WX")
    baseline.capture(pol, led, b, f, SINCE, UNTIL)
    assert led.cursor("watch:board") == UNTIL and led.cursor("watch:git") == UNTIL
    again = watch.run_once(pol, led, b, f, now=UNTIL + timedelta(hours=1))   # no start needed
    # the overlap is already recorded; WX-3, open and never routed (a capture runs no intake), is read from the board
    # once, as it stands, and routed (STK-3231)
    assert again.recorded == 1 and list(led.marks(watch.READ)) == [f"{watch.READ}WX-3"]
    assert led.get("board:WX-3").data["route"]["kind"] == "request"


def test_a_second_capture_records_nothing_twice_and_keeps_a_watch_cursor(pol):
    led = SQLiteLedger()
    b, _ = board()
    led.set_cursor("watch:board", UNTIL + timedelta(days=2))
    first = baseline.capture(pol, led, board=b, since=SINCE, until=UNTIL)
    second = baseline.capture(pol, led, board=b, since=SINCE, until=UNTIL)
    assert first["counts"]["recorded"] == 8 and second["counts"]["recorded"] == 0
    assert {k: second[k] for k, _ in baseline.MEASURES} == {k: first[k] for k, _ in baseline.MEASURES}
    assert led.cursor("watch:board") == UNTIL + timedelta(days=2)            # the watch's own cursor stays


def test_a_capture_records_exactly_what_a_watch_pass_over_the_same_history_records(pol):
    def trail(led):                     # a watch also runs intake, zoom and health, which a capture of history does not
        return [(t.row_id, t.at, t.from_state, t.to_state, t.actor, t.verdict, t.rule, t.agrees)
                for t in led.transitions() if not t.rule.startswith(("intake.", "inbox.", "zoom."))
                and t.rule not in (health.SEEN, health.CLEARED)]
    a, w = SQLiteLedger(), SQLiteLedger()
    baseline.capture(pol, a, board()[0], forge(issue_prefix="WX")[0], SINCE, UNTIL)
    watch.run_once(pol, w, board()[0], forge(issue_prefix="WX")[0], start=SINCE, now=UNTIL)
    assert trail(a) == trail(w) and len(trail(a)) == 14
    # the watch's health names WX-3, open in todo, held by nobody and never released (core.health `unreleased_work`)
    assert [r.id for r in w.rows(kind="finding")] == ["finding:unreleased_work:board:WX-3"]


def test_a_capture_needs_a_source_and_a_period(pol):
    with pytest.raises(ValueError, match="board, a git provider"):
        baseline.capture(pol, SQLiteLedger(), since=SINCE, until=UNTIL)
    with pytest.raises(ValueError, match="period"):
        baseline.capture(pol, SQLiteLedger(), board()[0], since=UNTIL, until=SINCE)
