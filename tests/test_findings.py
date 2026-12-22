"""Findings as ledger rows (STK-4539): what `mand health` finds is kept by the watch's pass as one `finding` row per
kind and subject, with when it was first and last seen, the heals tried and its state, and resolved once a pass finds
it no more (core.health `keep`). `mand health` shows each finding's state and age from those rows.

Every name and time here is made up for the test."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

from mandately import cli
from mandately.cli import dashboards
from mandately.core import health, migrations, reads, watch
from mandately.core.ledger import SCHEMA_VERSION, SQLiteLedger
from mandately.evidence import chain
from test_headline_health import AGENT, ANN, NOW, apply, clean, pol, rules  # noqa: F401 - `pol`, `rules` are fixtures
from test_reads import BoardSource, GitSource

LATE = "finding:late:board:WX-2"


def late(pol, led, at=NOW) -> None:
    """WX-2 in review for 3 hours, its limit 1 hour: late work."""
    apply(pol, led, "issue.created", at - timedelta(hours=5), "WX-2", status="todo", impact="D")
    apply(pol, led, "issue.status", at - timedelta(hours=3), "WX-2", AGENT, **{"from": "todo", "to": "in_review"})


def a_pass(pol, led, now) -> watch.PassResult:
    return watch.run_once(pol, led, BoardSource("multica", []), GitSource("github", []), start=now, now=now)


def test_a_finding_seen_on_two_passes_keeps_one_row_and_its_first_seen(pol):
    led = clean(pol)
    late(pol, led)
    first = a_pass(pol, led, NOW).findings
    assert a_pass(pol, led, NOW + timedelta(minutes=5)).findings == (0, 0)
    rows = {r.id: r for r in led.rows(kind="finding")}
    assert first == (len(rows), 0) and LATE in rows     # with the crack the pack's roles see in it
    row = rows[LATE]
    assert (row.state, row.opened, row.updated, row.closed) == ("open", NOW, NOW, None)  # the second pass wrote none
    assert health.last_seen(row, led) == NOW + timedelta(minutes=5)
    assert row.data == {"kind": "late", "subject": "board:WX-2", "since": NOW.isoformat(), "attempts": 0,
                        "spell": 1}
    assert [(t.from_state, t.to_state, t.rule) for t in led.transitions(LATE)] == [(None, "open", health.SEEN)]


def test_a_finding_that_clears_resolves_and_one_seen_again_opens_its_row_for_a_new_spell(pol):
    led = clean(pol)
    late(pol, led)
    a_pass(pol, led, NOW)
    apply(pol, led, "issue.status", NOW + timedelta(minutes=2), "WX-2", AGENT, **{"from": "in_review", "to": "done"})
    assert a_pass(pol, led, NOW + timedelta(minutes=5)).findings == (0, len(list(led.rows(kind="finding"))))
    row = led.get(LATE)
    assert (row.state, row.closed, row.outcome) == ("resolved", NOW + timedelta(minutes=5), "resolved")
    assert health.last_seen(row, led) == NOW                    # the last pass that found it
    assert health.standing(led) == []
    assert a_pass(pol, led, NOW + timedelta(minutes=10)).findings == (0, 0)     # resolved once, never again

    later = NOW + timedelta(hours=6)
    apply(pol, led, "issue.status", later - timedelta(hours=2), "WX-2", AGENT, **{"from": "done", "to": "in_review"})
    assert a_pass(pol, led, later).findings[0] >= 1
    row = led.get(LATE)
    assert (row.state, row.opened, row.closed, row.data["since"], row.data["spell"]) == \
        ("open", NOW, None, later.isoformat(), 2)
    assert "last_seen" not in row.data and health.last_seen(row, led) == later
    assert [(t.from_state, t.to_state) for t in led.transitions(LATE)] == [(None, "open"), ("open", "resolved"),
                                                                           ("resolved", "open")]
    assert not chain.verify(led.chain())


def test_the_readers_of_health_keep_nothing(pol):
    """`mand health`, the dashboards and the notices read the detectors: only the watch's pass writes the rows."""
    led = clean(pol)
    late(pol, led)
    dashboards.health_data(pol, led, NOW, 24)
    health.check(pol, led, NOW, NOW - timedelta(hours=24))
    assert list(led.rows(kind="finding")) == []


def test_each_kind_with_no_units_keeps_one_row_for_the_kind(pol):
    led = SQLiteLedger()                                    # the watch never passed: `watch` names no unit
    assert health.keep(pol, led, NOW) == (1, 0)
    assert [r.id for r in led.rows(kind="finding")] == ["finding:watch"]
    assert led.get("finding:watch").data["subject"] == ""


def test_mand_health_shows_each_findings_state_and_age_from_the_ledger(rules, pol, tmp_path, capsys):
    state = tmp_path / "state"
    state.mkdir()
    led = SQLiteLedger(state / "ledger.db")
    now = datetime.now(timezone.utc)
    late(pol, led, now)
    for name in ("board", "git"):
        led.set_cursor(f"watch:{name}", now)
    health.keep(pol, led, now - timedelta(minutes=90))
    health.keep(pol, led, now - timedelta(minutes=1))
    args = ["-C", str(rules.parent), "health", "--unmerged", "--state", str(state)]
    assert cli.main(args) == 0
    lines = capsys.readouterr().out.splitlines()
    at = lines.index(next(line for line in lines if line.startswith("Work past its time limit: 1 (WX-2")))
    assert lines[at + 1].startswith("  On the ledger: open since ") and lines[at + 1].endswith(", 90 minutes ago.")
    assert cli.main([*args, "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert [(o["kind"], o["subject"], o["state"], o["attempts"]) for o in data["open"]] == \
        [("late", "board:WX-2", "open", 0)]
    assert data["open"][0]["first_seen"] == (now - timedelta(minutes=90)).isoformat()
    assert data["open"][0]["last_seen"] == (now - timedelta(minutes=1)).isoformat()
    assert next(f for f in data["findings"] if f["kind"] == "late")["ledger"]["states"] == {"open": 1}


def test_mand_health_and_the_inbox_make_each_lookup_once_as_a_pass_of_the_watch_does(rules, tmp_path, monkeypatch,
                                                                                     capsys):
    """`mand health` (and `mand inbox`, which reads the same cracks) read the ledger as one pass of the watch reads it
    (dashboards `reads_once`), so a lookup the waits build with `reads.index` is made once per command. On the bare
    ledger it was made on every call: one `mand health` read 8.9 million rows in 6 minutes on 2026-12-04, every merge
    once per change a wait asked about, and the scheduled `mand inbox --write` took 3 of its 5 minutes."""
    from mandately.cli import local, waiting
    made: list[str] = []

    def lookups(ledger, name: str) -> list:
        for _ in range(3):
            reads.index(ledger, name, lambda: made.append(name) or {})
        return []

    monkeypatch.setattr(health, "check", lambda policy, ledger, *a, **k: lookups(ledger, "health"))
    state = tmp_path / "state"
    state.mkdir()
    SQLiteLedger(state / "ledger.db")
    assert cli.main(["-C", str(rules.parent), "health", "--unmerged", "--state", str(state), "--json"]) == 0
    assert made == ["health"] and json.loads(capsys.readouterr().out)["nothing"] is True

    (rules / "people.yml").write_text((rules / "people.yml").read_text() + f"waiting: {{{ANN}: WX-1}}\n")
    monkeypatch.setattr(local, "load_connections", lambda rules: {"board": {"control": None}})
    monkeypatch.setattr(local, "connect", lambda conns, watch=False: (None, None))
    monkeypatch.setattr(waiting, "texts", lambda board, policy, ledger, *a: lookups(ledger, "inbox"))
    assert cli.main(["-C", str(rules.parent), "inbox", "--write", "--dry-run", "--unmerged", "--state", str(state)]) == 0
    assert made == ["health", "inbox"]

    # every command's ledger (cli/common.py `_ledger`, core.reads `held`, STK-6140) keeps each lookup until the ledger
    # changes: a write of its own, or of another's, clears it whole, as `Shared` does, and the next call makes it again;
    # a ledger with no change feed yet keeps nothing, as before
    from types import SimpleNamespace
    from mandately.cli import common
    led, _ = common._ledger(SimpleNamespace(repo=None, state=str(state), unmerged=False), rules.parent)
    lookups(led, "verb")
    assert made == ["health", "inbox", "verb"]
    led.set_mark("note:mine", "1")
    lookups(led, "verb")
    lookups(led, "early")
    assert ("index", "early") in led._memo
    SQLiteLedger(state / "ledger.db").set_mark("note:theirs", "1")
    lookups(led, "verb")
    assert made == ["health", "inbox", "verb", "verb", "early", "verb"]
    assert list(led._memo) == [("index", "verb")]       # made before the other's write and not read since: dropped
    bare = SQLiteLedger(tmp_path / "bare.db")
    assert reads.held(bare) is bare and getattr(bare, "memo", None) is None


def test_a_ledger_from_before_findings_takes_them_with_no_step(pol, tmp_path):
    """A finding row is a row of the ledger's one shape: no table changes, so a ledger at the schema before this
    change opens as it is, nothing to migrate, and its chain holds with the rows the pass adds."""
    path = tmp_path / "ledger.db"
    led = clean(pol)
    late(pol, led)
    led.db.execute("VACUUM INTO ?", (str(path),))
    before = SQLiteLedger(path)
    assert before._version() == SCHEMA_VERSION and migrations.pending(SCHEMA_VERSION) == []
    a_pass(pol, before, NOW)
    again = SQLiteLedger(path)
    assert again.get(LATE).state == "open" and not chain.verify(again.chain())
