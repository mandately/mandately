"""A finding's page (ui/src/screens/finding/, cli/finding.py): its tests. Not in the menu: Overview's system-health line
lists each open finding and opens its page (STK-4545)."""
from __future__ import annotations

import datetime
import json
from datetime import timedelta

import pytest

from mandately.core import health, heals, idle, metrics, repeats
from mandately.core.ledger import Row, SQLiteLedger, Transition
from stack_page import (MADE, SCHEMES, WIDTHS, _Frames, _shots, made_weeks, scenario,  # noqa: F401 - fixtures
                        scenario_files)
from test_signin import current, multica, sign_in  # noqa: F401 - fixtures

PLACES: dict = {}                              # under Overview, not in the menu
FRAMED: dict = {}                              # framed here, over a made finding: a made week keeps none open
FRAMED_AT: dict = {}
LATE = "late:board:WX-3"                       # the made finding that went on: its page's key


def _move(led, rid: str, at, to: str, was: str | None, rule: str, said: str, n: int) -> None:
    led.record(Transition(rid, at, to, health.BOT.id, health.BOT.type, from_state=was, event=f"{rid}#made-{n}",
                          rule=rule, reason=said))


def made_finding(path, at: datetime.datetime) -> str:
    """On the ledger at `path`, as core.health `keep` and core.heals record them: `late` on WX-3 in its second spell,
    gone on to the doctor after two heals that did not hold, its first spell healed and cleared in 40 minutes;
    `dated_after` on WX-5 healed and cleared in 20 minutes; `slots` on WX-7 open, no heal yet; one repeat whose request
    is open; and today's idle minutes, the Builder 12 idle with work and the Planner 30 held by a `hold`. Returns the
    first's key."""
    led = SQLiteLedger(path)
    try:
        h = lambda n: at - timedelta(hours=n)                                   # noqa: E731
        late, dated, slots = (f"{health.FINDING}{k}" for k in (LATE, "dated_after:board:WX-5", "slots:board:WX-7"))
        open_, healing, checking, gone, cleared = health.STATES
        verifying = "It clears on the first pass of the watch that finds it no more."
        moves = [(late, h(30), open_, None, health.SEEN, "The watch's pass finds late on board:WX-3."),
                 (late, h(29.9), healing, open_, heals.HEALING, "Woke the Conductor on WX-3."),
                 (late, h(29.9), checking, healing, heals.VERIFYING, verifying),
                 (late, h(30 - 2 / 3), cleared, checking, health.CLEARED, "The watch's pass finds it no more."),
                 (late, h(6), open_, cleared, health.SEEN, "The watch's pass finds late on board:WX-3."),
                 (late, h(5.9), healing, open_, heals.HEALING, "Woke the Conductor on WX-3."),
                 (late, h(5.9), checking, healing, heals.VERIFYING, verifying),
                 (late, h(3.9), open_, checking, heals.UNHEALED, "The heal did not hold."),
                 (late, h(3.8), healing, open_, heals.HEALING, "Woke the Conductor on WX-3."),
                 (late, h(1.8), gone, healing, heals.ESCALATED, "Past its time limit after 2 heals. It goes to the "
                                                                "doctor role."),
                 (dated, h(10), open_, None, health.SEEN, "The watch's pass finds dated_after on board:WX-5."),
                 (dated, h(9.9), healing, open_, heals.HEALING, "Moved 2026-11-25 to the start date."),
                 (dated, h(10 - 1 / 3), cleared, healing, health.CLEARED, "The watch's pass finds it no more."),
                 (slots, h(1), open_, None, health.SEEN, "The watch's pass finds slots on board:WX-7.")]
        for n, (rid, t, to, was, rule, said) in enumerate(moves):
            _move(led, rid, t, to, was, rule, said, n)
        rows = {late: (health.ESCALATED, h(30), None, {"since": h(6).isoformat(), "attempts": 2, "spell": 2,
                                                       "heal": "late", "tries": {"late": 2},
                                                       "failing_since": h(3.9).isoformat(), "streak": 2,
                                                       "escalated": {"at": h(1.8).isoformat(), "by": "late",
                                                                     "roles": ["doctor"], "rights": ["owner"]},
                                                       health.FACTS: {"state": "in_review", "late_h": 6}}),
                dated: (health.RESOLVED, h(10), h(10 - 1 / 3), {"since": h(10).isoformat(), "attempts": 1, "spell": 1,
                                                          "last_seen": h(9.7).isoformat()}),
                slots: (health.OPEN, h(1), None, {"since": h(1).isoformat(), "attempts": 0, "spell": 1})}
        for rid, (state, opened, closed, data) in rows.items():
            kind, _, subject = rid.removeprefix(health.FINDING).partition(":")
            led.put(Row(id=rid, kind="finding", state=state, opened=opened, updated=at, closed=closed,
                        outcome=health.RESOLVED if closed else None, data={"kind": kind, "subject": subject, **data}))
        rep = Row(id=f"{repeats.KIND}:late/1", kind=repeats.KIND, state=repeats.OPEN, opened=h(2), updated=h(2),
                  data={"kind": "late"})
        led.put(rep)
        _move(led, rep.id, h(2), repeats.OPEN, None, repeats.FILED, "Filed WX-80: late came back 2 times in 14 days.",
              len(moves))
        led.set_mark(f"{idle.MARK}{at.date().isoformat()}", json.dumps(
            {"agent-builder": {"role": "Builder", "idle": 12, "held": {}},
             "agent-planner": {"role": "Planner", "idle": 0, "held": {"hold": 30}}}, sort_keys=True))
    finally:
        led.db.close()
    return LATE


def test_a_findings_read_holds_its_spell_and_every_move_newest_first(tmp_path):
    """cli/finding.py `data`: the row's kind, subject, state, spell and heals as core.heals keeps them, the action that
    clears its kind and its rule, and each move of the row across both spells, newest first; none for a row the ledger
    lacks."""
    from mandately.cli import finding as finding_cli
    at = MADE
    made_finding(tmp_path / "ledger.db", at)
    led = SQLiteLedger(tmp_path / "ledger.db")
    try:
        d = finding_cli.data(led, LATE, at)
        assert finding_cli.data(led, "late:board:WX-404", at) is None
    finally:
        led.db.close()
    f = d["finding"]
    assert (f["kind"], f["subject"], f["state"], f["spell"], f["attempts"], f["issue"]) == (
        "late", "board:WX-3", "escalated", 2, 2, "WX-3")
    assert f["escalated"]["roles"] == ["doctor"] and f["streak"] == 2 and f["facts"] == {"state": "in_review",
                                                                                       "late_h": 6}
    assert d["clears"] == {"how": "issue", "where": "WX-3", "label": "Open WX-3",
                           "rule": {"file": "core/health.py", "key": "health.late"}}
    assert [m["rule"] for m in d["history"]] == [heals.ESCALATED, heals.HEALING, heals.UNHEALED, heals.VERIFYING,
                                                 heals.HEALING, health.SEEN, health.CLEARED, heals.VERIFYING,
                                                 heals.HEALING, health.SEEN]
    assert all(m["rule"].startswith(metrics.FINDINGS) for m in d["history"])


@pytest.mark.parametrize("scenario", ["Rules on"], indirect=True)
def test_a_findings_page_draws_its_spell_and_history_at_400_and_1280_px_light_and_dark(scenario, browser, tmp_path):
    """The page of a finding that went on, at its address under Overview: its kind and subject the heading, Went on its
    status, its spell (the heal, the heals that did not hold, whom it went on to), its latest moves and History with
    all ten, its "as of", no console error and no sideways scroll. Frames `finding-page-<scenario>-<width>-<scheme>.png`
    and `finding-history-...`."""
    key = made_finding(scenario.ledger, MADE)
    status, _, read = current(scenario, f"/api/finding?key={key}", headers=sign_in(scenario, "tok-ann")[0])
    assert status == 200 and read["as_of"], read
    view = f"finding:page:{key}"
    into, wrong = _shots(tmp_path), {}
    for width in WIDTHS:
        for scheme in SCHEMES:
            frames = _Frames(scenario, browser, width, scheme, into)
            try:
                frames.show(view)
                p = frames.page
                page_ = p.locator(f"[data-main] [data-finding-page='{key}']")
                page_.wait_for()
                assert p.locator("[data-main] .studio h1").inner_text() == "late on WX-3"
                assert p.locator("[data-main] [data-state=escalated]").inner_text() == "Went on"
                assert page_.locator("[data-spell='Went on']").inner_text().endswith(
                    ", to the doctor role and the people who hold owner")
                assert page_.locator("[data-move]").count() == 5
                assert page_.locator("[data-move]").first.get_attribute("data-to") == "escalated"
                assert p.locator("[data-main] [data-clears=issue]").inner_text() == "Open WX-3"
                frames.save("finding-page")
                found = frames.check(view)
                p.locator("[data-main] [data-tab=history]").click()
                p.locator("[data-main] [data-panel=history] [data-move]").first.wait_for()
                assert p.locator("[data-main] [data-panel=history] [data-move]").count() == 10
                frames.save("finding-history")
                found += frames.check(view)
                if found:
                    wrong[f"{width}-{scheme}"] = found
            finally:
                frames.page.close()
    assert wrong == {}, wrong
