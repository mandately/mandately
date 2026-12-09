"""Evidence in the core (STK-2620): the engine redacts before anything is written and records each finding; the
ledger links every transition into one hash chain, and an older ledger is migrated into it. Training records
(STK-2974): a `literacy` row per record, and the report says who is current and who is due.

Changes lane A's core (engine.apply, ledger.py) by agreement, 2026-11-03; STK-2974 adds the `literacy` kind.
"""
from __future__ import annotations

import dataclasses
import json
import random
import shutil
import sqlite3
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from mandately.cli import report as report_cli
from mandately.core import engine, metrics, policy
from mandately.core.events import Actor, Event
from mandately.core.ledger import SCHEMA, SCHEMA_VERSION, Row, SQLiteLedger, Transition
from mandately.evidence import chain

PACK = Path(__file__).resolve().parents[1] / "src" / "mandately" / "packs" / "default"
T0 = datetime(2026, 11, 16, 9, tzinfo=timezone.utc)
ANN, DEV = Actor("ann", "Ann"), Actor("dev", "Dev")


def secret() -> str:
    rnd = random.Random(7)
    return "".join(rnd.choice("abcdefghijkmnopqrstuvwxyzABCDEFGH23456789") for _ in range(24))


PW = secret()
GH_TOKEN = "gh" + "p_" + "A1b2C3d4" * 5


@pytest.fixture
def pol(tmp_path: Path) -> policy.PolicySet:
    d = tmp_path / ".mandately"
    shutil.copytree(PACK, d)
    (d / "people.yml").write_text("owner: [ann]\nroles:\n  release: [ann]\n  go: [ann]\n  ship: [ann]\n"
                                  "agents: [claude]\n")
    return policy.load(d)


def ev(kind: str, ref: str, actor: Actor, minutes: float, eid: str, **data) -> Event:
    source = "board" if kind.startswith("issue.") else "git"
    return Event(source, kind, T0 + timedelta(minutes=minutes), ref, actor, data, id=eid)


def history(leak: bool) -> list[Event]:
    note = f"the reader is postgresql://reader:{PW}@db:5432/x" if leak else "the reader is postgresql://reader@db/x"
    title = f"Use {GH_TOKEN} for the mirror" if leak else "Use the token for the mirror"
    return [
        ev("issue.created", "WX-1", ANN, 0, "b1", status="todo", title="Mirror", labels=["impact-c"]),
        ev("issue.comment", "WX-1", ANN, 5, "b2", text="release"),
        ev("issue.status", "WX-1", DEV, 10, "b3", **{"from": "todo", "to": "in_progress"}),
        ev("issue.comment", "WX-1", DEV, 20, "b4", text=note),
        ev("pr.opened", "wx/api#3", DEV, 30, "g1", repo="wx/api", number=3, title=title, paths=["src/m.py"],
           issue="WX-1", author="dev", author_type="person"),
        ev("pr.review", "wx/api#3", ANN, 60, "g2", state="approved"),
        ev("pr.merged", "wx/api#3", ANN, 90, "g3", repo="wx/api", number=3, title=title, paths=["src/m.py"],
           merged_by="ann", author="dev", author_type="person", issue="WX-1", sha="a" * 40),
        ev("issue.status", "WX-1", DEV, 120, "b5", **{"from": "in_progress", "to": "done"}),
    ]


def recorded(pol, events) -> SQLiteLedger:
    led = SQLiteLedger()
    for e in events:
        engine.apply(e, pol, led)
    return led


# --- redaction before a write ----------------------------------------------------------------------------------------
def test_nothing_unredacted_reaches_a_row_or_a_transition(pol):
    led = recorded(pol, history(leak=True))
    dump = "\n".join(led.db.iterdump())
    assert PW not in dump and GH_TOKEN not in dump
    assert led.get("git:wx/api#3").data["title"] == "Use [redacted:github-token] for the mirror"


def test_each_finding_is_a_bots_transition_that_keeps_the_rows_state(pol):
    led = recorded(pol, history(leak=True))
    found = [t for t in led.transitions() if t.rule == "evidence.redacted"]
    assert [(t.row_id, t.event) for t in found] == [("board:WX-1", "b4#redacted"), ("git:wx/api#3", "g1#redacted"),
                                                     ("git:wx/api#3", "g3#redacted")]
    for t in found:
        assert (t.actor, t.actor_type, t.verdict) == ("mandately", "bot", "record")
        assert t.to_state == t.from_state and "Rotate it." in t.reason and PW not in t.reason
    assert found[0].reason == ("A credential (url-password) in data.text was removed before it was recorded. "
                               "Rotate it.")
    own = {t.event: t for t in led.transitions() if t.rule != "evidence.redacted"}
    assert found[0].to_state == own["b4"].to_state and found[0].at == own["b4"].at
    again = [engine.apply(e, pol, led) for e in history(leak=True)]
    assert again == [None] * 8 and len(list(led.transitions())) == 11       # a re-read records nothing twice


def test_two_findings_in_one_event_get_numbered_ids(pol):
    led = SQLiteLedger()
    engine.apply(ev("issue.comment", "WX-2", DEV, 0, "c1", text=f"{GH_TOKEN} and postgresql://r:{PW}@db/x"), pol, led)
    assert [t.event for t in led.transitions() if t.rule == "evidence.redacted"] == ["c1#redacted:1", "c1#redacted:2"]


def test_a_redacted_history_measures_and_flows_as_its_clean_twin_does(pol):
    since, until = T0, T0 + timedelta(days=1)
    leaked, clean = recorded(pol, history(leak=True)), recorded(pol, history(leak=False))
    assert len(list(leaked.transitions())) == len(list(clean.transitions())) + 3       # the record count
    assert metrics.measure(pol, leaked, since, until) == metrics.measure(pol, clean, since, until)
    assert metrics.flow(pol, leaked, since, until) == metrics.flow(pol, clean, since, until)


# --- the hash chain --------------------------------------------------------------------------------------------------
def test_every_transition_links_to_the_one_recorded_before_it_across_rows(pol):
    led = recorded(pol, history(leak=True))
    entries = list(led.chain())
    assert [s for s, _ in entries] == sorted(s for s, _ in entries) and len(entries) == 11
    assert chain.verify(entries) == []
    assert entries[0][1].hash == chain.link(chain.GENESIS, entries[0][1])
    for (_, a), (_, b) in zip(entries, entries[1:]):
        assert b.hash == chain.link(a.hash, b)
    assert {t.row_id for _, t in entries} == {"board:WX-1", "git:wx/api#3"}     # one chain over both rows


@pytest.mark.parametrize("tamper,broken", [
    ("UPDATE transitions SET reason = 'nothing to see' WHERE seq = 4", 4),
    ("UPDATE transitions SET actor = 'mallory' WHERE seq = 6", 6),
    ("DELETE FROM transitions WHERE seq = 3", 4),
    ("UPDATE transitions SET hash = 'x' || substr(hash, 2) WHERE seq = 2", 2),
])
def test_verify_names_the_first_broken_entry(pol, tamper, broken):
    led = recorded(pol, history(leak=False))
    led.db.execute(tamper)
    led.db.commit()
    assert chain.verify(led.chain()) == [f"the chain breaks at seq {broken}: the entry, or the one before it, "
                                         "changed after it was recorded"]


def test_an_edit_with_its_hashes_cleared_is_named_after_the_ledger_is_reopened(tmp_path, pol):
    path = tmp_path / "ledger.db"
    led = SQLiteLedger(path)
    for e in history(leak=False):
        engine.apply(e, pol, led)
    led.db.execute("UPDATE transitions SET reason = 'nothing to see' WHERE seq = 4")
    led.db.execute("UPDATE transitions SET hash = NULL WHERE seq >= 4")          # review of 2026-11-03, finding 7
    led.db.commit()
    led.db.close()
    again = SQLiteLedger(path)                                                   # opening links nothing
    assert chain.verify(again.chain()) == ["seq 4 has no hash: it was recorded outside the chain"]
    assert again.db.total_changes == 0


def test_an_entry_slipped_in_outside_the_chain_is_named(pol):
    led = recorded(pol, history(leak=False))
    led.db.execute("INSERT INTO transitions (row_id, at, to_state, actor, actor_type, verdict, data) "
                   "VALUES ('board:WX-1', '2026-11-16T12:00:00+00:00', 'done', 'ann', 'person', 'record', '{}')")
    led.db.commit()
    assert chain.verify(led.chain()) == ["seq 9 has no hash: it was recorded outside the chain"]


def test_the_hash_covers_every_field_but_itself():
    t = Transition(row_id="board:WX-1", at=T0, to_state="done", actor="ann", actor_type="person", from_state="qa",
                   event="b5", verdict="proceed", rule="classes.C.start", reason="Ann holds release.", agrees=True)
    base = chain.canonical(t)
    other = {str: "other", datetime: T0 + timedelta(seconds=1), bool: False}
    for f in dataclasses.fields(Transition):
        if f.name == "hash":
            assert chain.canonical(dataclasses.replace(t, hash="x" * 64)) == base
            continue
        value = getattr(t, f.name)
        changed = dataclasses.replace(t, **{f.name: other[type(value)] if type(value) in other else "x"})
        assert chain.canonical(changed) != base, f"the hash does not cover {f.name}"


def test_an_older_ledger_is_linked_once_and_the_migration_is_safe_to_rerun(tmp_path, pol):
    path = tmp_path / "ledger.db"
    old = sqlite3.connect(path)
    old.executescript(SCHEMA.split("CREATE TABLE IF NOT EXISTS erased")[0]
                      .replace(", hash TEXT, data TEXT NOT NULL", ""))                       # as in 1: no hash, no data
    old.execute("INSERT INTO meta VALUES ('schema', '1')")
    for i, (state, minutes) in enumerate([("todo", 0), ("in_progress", 10), ("done", 20)], 1):
        old.execute("INSERT INTO rows (id, kind, state, opened, updated) VALUES ('board:WX-9', 'request', ?, ?, ?)"
                    " ON CONFLICT(id) DO UPDATE SET state = excluded.state",
                    (state, T0.isoformat(), (T0 + timedelta(minutes=minutes)).isoformat()))
        old.execute("INSERT INTO transitions (row_id, at, to_state, actor, actor_type, event, verdict) "
                    "VALUES ('board:WX-9', ?, ?, 'ann', 'person', ?, 'record')",
                    ((T0 + timedelta(minutes=minutes)).isoformat(), state, f"e{i}"))
    old.commit()
    old.close()

    led = SQLiteLedger(path)
    first = [(s, t.hash) for s, t in led.chain()]
    assert all(h for _, h in first) and chain.verify(led.chain()) == []
    assert led.db.execute("SELECT value FROM meta WHERE key = 'schema'").fetchone() == (SCHEMA_VERSION,)
    engine.apply(ev("issue.comment", "WX-9", ANN, 30, "e4", text="looks good"), pol, led)
    assert chain.verify(led.chain()) == []
    led.db.close()

    again = SQLiteLedger(path)                                  # the migration runs again and changes nothing
    assert [(s, t.hash) for s, t in again.chain()][:3] == first and chain.verify(again.chain()) == []


def test_a_reader_opens_and_reads_while_a_writer_holds_the_ledger(tmp_path, pol):
    path = tmp_path / "ledger.db"
    writer = SQLiteLedger(path)
    for e in history(leak=False):
        engine.apply(e, pol, writer)
    writer.db.execute("BEGIN IMMEDIATE")                     # `mand watch` is in the middle of a write
    started = time.monotonic()
    reader = SQLiteLedger(path)                             # `mand report`
    assert reader.db.total_changes == 0                     # a current ledger is opened without a write
    assert len(list(reader.transitions())) == 8 and chain.verify(reader.chain()) == []
    assert metrics.measure(pol, reader, T0, T0 + timedelta(days=1))["merged_changes"] == 1
    assert time.monotonic() - started < 1.0
    writer.db.rollback()


# --- training records ------------------------------------------------------------------------------------------------
@pytest.fixture
def team(tmp_path: Path) -> policy.PolicySet:
    d = tmp_path / ".mandately"
    shutil.copytree(PACK, d)
    (d / "people.yml").write_text("owner: [ann]\nroles:\n  release: [ann, ben]\n  go: [cara]\n  ship: [ann]\n"
                                  "agents: [claude]\naliases:\n  ann@wexby.test: ann\n")
    return policy.load(d)


def trained(led: SQLiteLedger, rid: str, person: str, topic: str, days: float, valid_days: float | None = None,
            **extra) -> Row:
    at = T0 + timedelta(days=days)
    data = {"person": person, "topic": topic, "date": at.isoformat(), "evidence": f"cert-{rid}", **extra}
    if valid_days is not None:
        data["valid_until"] = (T0 + timedelta(days=valid_days)).date().isoformat()
    row = Row(id=f"literacy:{rid}", kind="literacy", state="recorded", opened=at, updated=at, data=data)
    led.put(row)
    return row


def at(team, led, days: float) -> dict:
    return metrics.literacy(team, led, T0, T0 + timedelta(days=days))


def test_a_training_record_is_current_until_its_valid_until_date_then_due(team):
    led = SQLiteLedger()
    trained(led, "1", "ann", "AI basics", 0, valid_days=30)
    before, after = at(team, led, 29), at(team, led, 31)
    assert before["current"] == ["ann"] and before["due"] == []
    assert before["records"][0]["evidence"] == "cert-1"
    assert (before["records"][0]["state"], after["records"][0]["state"]) == ("current", "due")
    assert after["current"] == [] and after["due"] == ["ann"]


def test_a_renewal_replaces_the_record_before_it_and_aliases_fold_into_the_person(team):
    led = SQLiteLedger()
    trained(led, "1", "ann", "AI basics", 0, valid_days=30)
    trained(led, "2", "ann@wexby.test", "AI basics", 25, valid_days=400)
    t = at(team, led, 60)
    assert [(e["person"], e["row"], e["state"]) for e in t["records"]] == [("ann", "literacy:2", "current")]
    assert t["current"] == ["ann"] and t["due"] == []


def test_a_person_is_due_when_any_topic_is(team):
    led = SQLiteLedger()
    trained(led, "1", "ben", "AI basics", 0, valid_days=400)
    trained(led, "2", "ben", "Data handling", 0, valid_days=10)
    t = at(team, led, 20)
    assert [(e["topic"], e["state"]) for e in t["records"]] == [("AI basics", "current"), ("Data handling", "due")]
    assert t["current"] == [] and t["due"] == ["ben"]


def test_named_people_with_no_record_are_listed_and_agents_never(team):
    led = SQLiteLedger()
    trained(led, "1", "ann", "AI basics", 0)
    trained(led, "2", "claude", "AI basics", 0)
    t = at(team, led, 1)
    assert t["no_record"] == ["ben", "cara"]
    assert t["current"] == ["ann", "claude"]      # a record is reported for whoever it names


def test_no_valid_until_stays_current_a_later_record_waits_and_an_incomplete_one_is_counted(team):
    led = SQLiteLedger()
    trained(led, "1", "ann", "AI basics", 0)
    trained(led, "2", "ben", "AI basics", 10, valid_days=11)    # done after the window's end
    trained(led, "3", "", "AI basics", 0)                          # names nobody
    trained(led, "4", "cara", "AI basics", 0, date="last spring")  # no readable date
    trained(led, "5", "cara", "Data handling", 0, valid_until="next year")
    t = at(team, led, 5)
    assert [(e["person"], e["valid_until"], e["state"]) for e in t["records"]] == [("ann", None, "current")]
    assert t["no_record"] == ["ben", "cara"] and t["incomplete"] == 3
    data = report_cli.report_data(team, led, T0, T0 + timedelta(days=5), None)
    assert "  3 records name no person or a date that does not read, so they are left out." in \
        report_cli.report_text(data, "Week", Path("l.db")).splitlines()


def test_the_report_shows_each_persons_record_as_current_or_due(team):
    led = SQLiteLedger()
    assert "Training records" not in report_cli.report_text(report_cli.report_data(team, led, T0, T0 + timedelta(days=7), None),
                                                            "Week", Path("l.db"))
    trained(led, "1", "ann", "AI basics", 0, valid_days=300)
    trained(led, "2", "ben", "AI basics", 0, valid_days=3)
    trained(led, "3", "ben", "Data handling", 0)
    data = report_cli.report_data(team, led, T0, T0 + timedelta(days=7), None)
    text = report_cli.report_text(json.loads(json.dumps(data, default=str)), "Week", Path("l.db"))
    section = text.split("Training records, as of 23 November 2026\n")[1].split("\n\n")[0].splitlines()
    assert section == ["  Current: 1 of 3 people. Due: 1. No record: 1.",
                       "  ann  AI basics      current, valid until 12 September 2027",
                       "  ben  AI basics      due since 19 November 2026",
                       "  ben  Data handling  current, with no end date",
                       "  No record yet for cara."]
