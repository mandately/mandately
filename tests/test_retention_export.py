"""Retention and the signed export (STK-2698): a team keeps each kind of closed row for as long as its rules say, the
chain still holds after a removal and records it, and an export signed with the team's key verifies while an edited
one does not, naming what changed. A training record (`literacy`, STK-2974) is exported like every other row.

Changes lane A's core, additively: ledger.py (schema 3, the `erased` table, `erase`), policy.py (`retention`) and the
new core/retention.py.

The tests that sign or check a signature need the OpenSSH client's ssh-keygen. Without it they skip, unless CI is set:
then they fail, so CI always proves them.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from mandately import cli
from mandately.core import engine, metrics, policy, retention
from mandately.core.ledger import SCHEMA, SCHEMA_VERSION, Row, SQLiteLedger, Transition
from mandately.evidence import chain, export
from test_evidence import ANN, PACK, T0, ev, history

PEOPLE = "owner: [ann]\nroles:\n  release: [ann]\n  go: [ann]\n  ship: [ann]\nagents: [claude]\n"


def rules(tmp_path: Path, retention_block: str = "") -> Path:
    d = tmp_path / ".mandately"
    shutil.copytree(PACK, d)
    (d / "people.yml").write_text(PEOPLE)
    if retention_block:
        (d / "lifecycle.yml").write_text((d / "lifecycle.yml").read_text() + "\n" + retention_block)
    return d


@pytest.fixture
def pol(tmp_path: Path) -> policy.PolicySet:
    return policy.load(rules(tmp_path, "retention:\n  request: 30\n"))


def recorded(pol, path=":memory:") -> SQLiteLedger:
    led = SQLiteLedger(path)
    for e in history(leak=False):
        engine.apply(e, pol, led)
    return led


LATER = T0 + timedelta(days=31)        # WX-1 closed at T0 + 2 h: past 30 days


# --- the rules ---------------------------------------------------------------------------------------------------------
def test_retention_is_read_per_kind_and_a_mistake_names_the_key(tmp_path):
    assert policy.load(rules(tmp_path / "a", "retention:\n  run: 90\n  step: 365\n")).retention == {"run": 90,
                                                                                                   "step": 365}
    assert policy.load(rules(tmp_path / "b")).retention == {}
    for i, (block, words) in enumerate([("retention:\n  issue: 30\n", "retention.issue is not a row kind"),
                                        ("retention:\n  run: 0\n", "retention.run is a whole number of days above 0"),
                                        ("retention:\n  run: 1.5\n", "retention.run is a whole number of days above 0"),
                                        ("retention: [run]\n", "`retention` maps a row kind")]):
        with pytest.raises(policy.PolicyError, match=words):
            policy.load(rules(tmp_path / str(i), block))


# --- retention -----------------------------------------------------------------------------------------------------------
def test_a_closed_row_past_its_period_goes_and_the_chain_still_holds(pol):
    led = recorded(pol)
    before = {seq: t for seq, t in led.chain() if t.row_id == "board:WX-1"}
    assert len(before) == 5 and chain.verify(led.chain()) == []
    [gone] = retention.apply(pol, led, LATER)
    assert (gone.row_id, gone.kind, gone.days, gone.seqs) == ("board:WX-1", "request", 30, sorted(before))
    assert led.get("board:WX-1") is None and led.get("git:wx/api#3") is not None     # a land row has no period
    assert chain.verify(led.chain()) == []

    entries = list(led.chain())
    assert [s for s, t in entries if isinstance(t, chain.Erased)] == sorted(before)
    assert all(t.hash == before[s].hash for s, t in entries if isinstance(t, chain.Erased))
    seq, rec = entries[-1]                                    # the removal is itself recorded, last
    assert (rec.row_id, rec.to_state, rec.from_state, rec.actor, rec.actor_type, rec.verdict) == \
        ("board:WX-1", chain.ERASED, "done", "mandately", "bot", "record")
    assert rec.at == LATER and rec.rule == pol.rule("retention.request") and chain.erased_seqs(rec) == sorted(before)
    assert rec.reason == ("Closed for more than 30 days, the retention period for request rows, so it was removed with "
                          "its transitions.")
    assert [t for t in led.transitions("board:WX-1")] == [rec]       # what the row said is gone

    engine.apply(ev("issue.created", "WX-2", ANN, 60 * 24 * 32, "b9", status="todo", title="Next"), pol, led)
    assert chain.verify(led.chain()) == []                    # the next entry links to the erasure record
    assert retention.apply(pol, led, LATER) == []             # nothing twice


def test_a_kind_with_no_period_loses_nothing(tmp_path):
    for block in ("", "retention:\n  run: 1\n  step: 1\n"):
        pol = policy.load(rules(tmp_path / str(len(block)), block))
        led = recorded(pol)
        before = list(led.chain())
        assert retention.due(pol, led, T0 + timedelta(days=3650)) == []
        assert retention.apply(pol, led, T0 + timedelta(days=3650)) == []
        assert list(led.chain()) == before and len(list(led.rows())) == 2


def test_an_open_row_or_one_inside_its_period_is_kept(pol):
    led = recorded(pol)
    assert retention.apply(pol, led, T0 + timedelta(days=29)) == []
    led.put(Row(id="board:WX-7", kind="request", state="todo", opened=T0 - timedelta(days=400),
                updated=T0 - timedelta(days=400)))
    assert [r.row_id for r in retention.due(pol, led, LATER)] == ["board:WX-1"]    # WX-7 is old and still open


def test_the_list_removes_nothing(pol):
    led = recorded(pol)
    before = list(led.chain())
    assert [r.row_id for r in retention.due(pol, led, LATER)] == ["board:WX-1"]
    assert list(led.chain()) == before and led.get("board:WX-1") is not None


def test_retention_refuses_a_ledger_whose_chain_is_broken(pol):
    led = recorded(pol)
    led.db.execute("UPDATE transitions SET reason = 'nothing to see' WHERE seq = 2")
    led.db.commit()
    with pytest.raises(ValueError, match="the chain breaks at seq 2"):
        retention.apply(pol, led, LATER)
    assert led.get("board:WX-1") is not None


def test_a_removal_nobody_recorded_is_named(pol):
    led = recorded(pol)
    led.db.execute("INSERT INTO erased SELECT seq, hash FROM transitions WHERE seq = 3")
    led.db.execute("DELETE FROM transitions WHERE seq = 3")
    led.db.commit()
    assert chain.verify(led.chain()) == ["seq 3 was removed, and no later entry records its removal"]


def test_an_erasure_record_outlives_a_second_removal_of_the_same_id(pol):
    led = recorded(pol)
    retention.apply(pol, led, LATER)
    for i, (status, minutes) in enumerate([("todo", 0), ("done", 10)]):
        kind = "issue.created" if i == 0 else "issue.status"
        engine.apply(ev(kind, "WX-1", ANN, 60 * 24 * 40 + minutes, f"again{i}", status=status, to=status), pol, led)
    assert led.get("board:WX-1").closed is not None
    [second] = retention.apply(pol, led, LATER + timedelta(days=60))
    records = [t for t in led.transitions("board:WX-1")]
    assert len(records) == 2 and all(t.to_state == chain.ERASED for t in records)
    assert not set(chain.erased_seqs(records[0])) & set(second.seqs) and chain.verify(led.chain()) == []


# --- an erasure record is no rule's word and no state of work -------------------------------------------------------------
def reopened(led: SQLiteLedger, pol: policy.PolicySet) -> SQLiteLedger:
    """WX-1 comes back after its removal: reopened, commented on, done again."""
    day = 60 * 24 * 40
    for kind, minutes, eid, data in [("issue.status", 0, "c1", {"from": "done", "to": "in_progress"}),
                                     ("issue.comment", 5, "c2", {"text": "one more case"}),
                                     ("issue.status", 120, "c3", {"from": "in_progress", "to": "done"})]:
        engine.apply(ev(kind, "WX-1", ANN, day + minutes, eid, **data), pol, led)
    return led


def test_the_reports_do_not_count_an_erasure_record(pol):
    led = recorded(pol)
    week = (LATER - timedelta(days=3), LATER + timedelta(days=4))
    before = metrics.verdicts(pol, led, *week)
    retention.apply(pol, led, LATER)
    assert metrics.verdicts(pol, led, *week) == before
    assert before["counts"] == {"proceed": 0, "ask": 0, "refuse": 0, "record": 0}       # "Recorded only" stays 0


def test_a_row_that_comes_back_after_its_removal_starts_again(pol):
    erased = recorded(pol)                      # WX-1 removed, with its erasure record
    retention.apply(pol, erased, LATER)
    reopened(erased, pol)
    bare = recorded(pol)                        # the same history with WX-1 gone and no record of it
    bare.db.execute("DELETE FROM transitions WHERE row_id = 'board:WX-1'")
    bare.db.execute("DELETE FROM rows WHERE id = 'board:WX-1'")
    bare.db.commit()
    reopened(bare, pol)
    assert [t.to_state for t in erased.transitions("board:WX-1")][0] == chain.ERASED
    window = (T0, T0 + timedelta(days=100))
    for read in (metrics.flow, metrics.verdicts, metrics.measure, metrics.dora):
        assert read(pol, erased, *window) == read(pol, bare, *window), read.__name__
    flow = metrics.flow(pol, erased, *window)
    assert chain.ERASED not in flow["time_in_state_median_h"] and metrics.measure(pol, erased, *window)["issues_done"] == 1


def test_the_engine_reads_no_erasure_record_as_a_word_a_start_or_an_event_seen(pol):
    """Each reader of a row's history in the engine skips an erasure record, even one shaped like what it looks for."""
    led = recorded(pol)
    led.put(Row(id="board:WX-9", kind="request", state="todo", opened=T0, updated=T0))

    def erasure(rid: str, minutes: int, seqs: tuple = (), **kw) -> None:     # an erasure record names its seqs in data
        assert led.record(Transition(row_id=rid, at=T0 + timedelta(minutes=minutes), to_state=chain.ERASED,
                                     actor="ann", actor_type="person", verdict="proceed",
                                     data=chain.erasure_data(seqs) if seqs else {}, **kw))

    assert engine.given(["git:wx/api#3"], ("go",), "go", pol, led) == "ann"     # Ann's review approval
    erasure("git:wx/api#3", 190, rule="review.dismissed", event="erase:0", seqs=(0,))
    assert engine.given(["git:wx/api#3"], ("go",), "go", pol, led) == "ann"     # not a dismissal
    erasure("board:WX-1", 200, rule="command.hold", event="erase:1", seqs=(1,))
    assert engine.held(["board:WX-1"], led) is None                             # not a hold
    erasure("board:WX-1", 210, rule="command.go", event="erase:2", seqs=(2,))
    assert engine.given(["board:WX-1"], ("go",), "go", pol, led) is None        # not a go
    erasure("board:WX-9", 220, rule="command.release", event="erase:3", seqs=(3,))
    assert not engine.started("board:WX-9", pol, led)                         # not a release
    erasure("board:WX-9", 230, rule="retention.request", event="d1")
    t = engine.apply(ev("issue.comment", "WX-9", ANN, 240, "d1", text="still here"), pol, led)
    assert t is not None and t.event == "d1"                                    # not this event, seen before
    assert [t.to_state for t in engine.history("board:WX-9", led)] == ["todo"]


def test_a_ledger_from_before_retention_gains_the_table_and_keeps_its_chain(tmp_path, pol):
    path = tmp_path / "ledger.db"
    led = recorded(pol, path)
    first = [(s, t.hash) for s, t in led.chain()]
    led.db.execute("DROP TABLE erased")
    led.db.execute("UPDATE meta SET value = '2' WHERE key = 'schema'")
    led.db.commit()
    led.db.close()
    again = SQLiteLedger(path)
    assert again.db.execute("SELECT value FROM meta WHERE key = 'schema'").fetchone() == (SCHEMA_VERSION,) == ("5",)
    assert [(s, t.hash) for s, t in again.chain()] == first and chain.verify(again.chain()) == []
    assert "erased" in SCHEMA


# --- the export, its body and its manifest --------------------------------------------------------------------------------
def body(folder: Path) -> dict:
    return json.loads((folder / export.BODY).read_text())


def put_body(folder: Path, doc: dict) -> None:
    (folder / export.BODY).write_bytes(export._json(doc))


def test_an_export_holds_every_row_with_its_consent_and_the_whole_chain(pol, tmp_path):
    led = recorded(pol)
    row = led.get("board:WX-1")
    row.consent = {"scope": ["api:src/*"], "keys": ["none"]}
    led.put(row)
    retention.apply(policy.load(rules(tmp_path / "r", "retention:\n  land: 1\n")), led, LATER)
    m = export.write(led, tmp_path / "out", "ann@wexby.test", now=LATER)
    doc = body(tmp_path / "out")
    assert [r["id"] for r in doc["rows"]] == ["board:WX-1"]
    assert doc["rows"][0]["consent"] == {"scope": ["api:src/*"], "keys": ["none"]}
    assert [e["seq"] for e in doc["chain"]] == [s for s, _ in led.chain()]
    erased = [e for e in doc["chain"] if e.get("erased")]
    assert erased and all(set(e) == {"seq", "erased", "hash"} for e in erased)
    assert (m["rows"], m["transitions"], m["erased"]) == (1, len(doc["chain"]) - len(erased), len(erased))
    assert (m["chain_first"], m["chain_last"]) == (doc["chain"][0]["hash"], doc["chain"][-1]["hash"])
    assert m["exported_at"] == LATER.isoformat() and m["signer"] == "ann@wexby.test"
    assert m["namespace"] == export.NAMESPACE == "mandately-export"
    assert export.verify(tmp_path / "out", None) == []


def test_an_export_holds_each_training_record_and_verifies(pol, tmp_path):
    led = recorded(pol)
    data = {"person": "ann", "topic": "AI basics", "date": T0.isoformat(), "evidence": "cert-7",
            "valid_until": "2027-11-16"}
    led.put(Row(id="literacy:ann-1", kind="literacy", state="recorded", opened=T0, updated=T0, data=data))
    export.write(led, tmp_path / "out", "ann@wexby.test", now=LATER)
    rows = {r["id"]: r for r in body(tmp_path / "out")["rows"]}
    assert rows["literacy:ann-1"]["kind"] == "literacy" and rows["literacy:ann-1"]["data"] == data
    assert export.verify(tmp_path / "out", None) == []


def test_mand_training_records_a_literacy_row_and_a_renewal_closes_the_one_before(tmp_path, capsys):
    rules(tmp_path / "repo", "retention:\n  literacy: 30\n")
    state = tmp_path / "state"
    state.mkdir()
    args = ["-C", str(tmp_path / "repo"), "training", "--unmerged", "--state", str(state)]
    first = ["ann", "AI basics", "--evidence", "cert-7", "--on", "2026-11-16", "--valid-until", "2027-11-16"]
    assert cli.main([*args, *first]) == 0
    assert capsys.readouterr().out.strip() == ("Recorded ann's training on AI basics, done 16 November 2026, valid "
                                               "until 16 November 2027.")
    assert cli.main([*args, *first]) == 0                       # the same record again changes nothing
    led = SQLiteLedger(state / "ledger.db")
    row, = led.rows(kind="literacy")
    assert row.data == {"person": "ann", "topic": "AI basics", "date": "2026-11-16T00:00:00+00:00",
                        "evidence": "cert-7", "valid_until": "2027-11-16"} and row.closed is None
    assert len(list(led.transitions(row.id))) == 1
    pol = policy.load(tmp_path / "repo" / ".mandately")
    when = datetime(2027, 1, 1, tzinfo=timezone.utc)
    assert metrics.literacy(pol, led, when, when)["current"] == ["ann"]
    led.db.close()

    capsys.readouterr()
    assert cli.main([*args, "ann", "AI basics", "--evidence", "cert-9", "--on", "2027-11-01"]) == 0
    assert "It replaces the record of 16 November 2026." in capsys.readouterr().out
    led = SQLiteLedger(state / "ledger.db")
    old, new = sorted(led.rows(kind="literacy"), key=lambda r: r.opened)
    assert (old.state, old.closed, old.outcome) == ("replaced", new.opened, "replaced") and new.closed is None
    assert [r.row_id for r in retention.due(pol, led, now=new.opened + timedelta(days=31))] == [old.id]
    assert chain.verify(led.chain()) == []


def test_mand_training_needs_its_evidence_and_a_date_that_reads(tmp_path, capsys):
    rules(tmp_path / "repo")
    args = ["-C", str(tmp_path / "repo"), "training", "--unmerged", "--state", str(tmp_path / "s"), "ann", "AI basics"]
    with pytest.raises(SystemExit):
        cli.main(args)                                          # argparse: --evidence is required
    assert cli.main([*args, "--evidence", "cert-7", "--valid-until", "next year"]) == 2
    assert "next year is not a date" in capsys.readouterr().err


def _edit_row(f):
    doc = body(f)
    doc["rows"][0]["consent"] = {"scope": ["*"]}
    put_body(f, doc)


def _edit_row_and_its_hash(f):
    doc = body(f)
    doc["rows"][0]["state"] = "cancelled"
    doc["rows"][0]["hash"] = export.row_hash(doc["rows"][0])
    put_body(f, doc)


def _drop_row(f):
    doc = body(f)
    doc["rows"].pop()
    put_body(f, doc)


def _edit_transition(f):
    doc = body(f)
    doc["chain"][3]["reason"] = "nothing to see"
    put_body(f, doc)


def _edit_transition_and_relink(f):
    doc = body(f)
    doc["chain"][3]["actor"] = "mallory"
    prev = chain.GENESIS
    for e in doc["chain"]:
        e["hash"] = chain.link(prev, export._transition(e))
        prev = e["hash"]
    put_body(f, doc)


def _edit_manifest_count(f):
    m = json.loads((f / export.MANIFEST).read_text())
    m["transitions"] += 1
    (f / export.MANIFEST).write_bytes(export._json(m))


def _edit_layout(f):
    (f / export.BODY).write_text(json.dumps(body(f), sort_keys=True))


def _drop_agt(f):
    (f / export.AGT_FILE).unlink()


def _edit_agt(f):
    doc = json.loads((f / export.AGT_FILE).read_text())
    doc["entries"][3]["data"]["reason"] = "nothing to see"
    (f / export.AGT_FILE).write_bytes(export._json(doc))


def _edit_agt_and_its_hash(f):
    _edit_agt(f)
    m = json.loads((f / export.MANIFEST).read_text())
    m["agt_sha256"] = export._sha((f / export.AGT_FILE).read_bytes())
    (f / export.MANIFEST).write_bytes(export._json(m))


@pytest.mark.parametrize("edit,named", [
    (_edit_row, "row board:WX-1 changed after export"),
    (_edit_row_and_its_hash, "the rows in ledger.json differ from the signed ones"),
    (_drop_row, "the manifest says 2 rows, and ledger.json holds 1"),
    (_edit_transition, "ledger.json: the chain breaks at seq 4"),
    (_edit_transition_and_relink, "the chain in ledger.json starts or ends at a different hash than the signed one"),
    (_edit_manifest_count, "the manifest says 9 transitions and 0 removed, and ledger.json holds 8 and 0"),
    (_edit_layout, "ledger.json changed after export: its SHA-256 differs from the signed one"),
    (_drop_agt, "agt-audit.json is missing from"),
    (_edit_agt, "agt-audit.json changed after export: its SHA-256 differs from the signed one"),
    (_edit_agt_and_its_hash, "agt-audit.json is not the chain in ledger.json"),
])
def test_an_edited_export_does_not_verify_and_names_what_changed(pol, tmp_path, edit, named):
    out = tmp_path / "out"
    export.write(recorded(pol), out, "ann@wexby.test", now=LATER)
    assert export.verify(out, None) == []
    edit(out)
    [problem] = export.verify(out, None)
    assert problem.startswith(named), problem


def test_an_export_refuses_a_broken_chain_and_a_folder_that_holds_files(pol, tmp_path):
    led = recorded(pol)
    (tmp_path / "full").mkdir()
    (tmp_path / "full" / "x").write_text("x")
    with pytest.raises(export.ExportError, match="already holds files"):
        export.write(led, tmp_path / "full", "ann")
    led.db.execute("UPDATE transitions SET actor = 'mallory' WHERE seq = 2")
    led.db.commit()
    with pytest.raises(export.ExportError, match="chain does not hold .*seq 2.*Nothing was written"):
        export.write(led, tmp_path / "out", "ann")
    assert not (tmp_path / "out").exists()


def test_without_ssh_keygen_the_commands_say_what_to_install(pol, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(shutil, "which", lambda name: None)
    state = tmp_path / "state"
    state.mkdir()
    recorded(pol, state / "ledger.db").db.close()
    (tmp_path / "key").write_text("not a key")
    assert cli.main(["-C", str(tmp_path), "export", str(tmp_path / "out"), "--key", str(tmp_path / "key"),
                     "--signer", "ann", "--unmerged", "--state", str(state)]) == 1
    assert "ssh-keygen is not installed" in capsys.readouterr().err and not (tmp_path / "out").exists()
    export.write(SQLiteLedger(state / "ledger.db"), tmp_path / "plain", "ann")
    (tmp_path / "plain" / export.SIGNATURE).write_text("sig")
    (tmp_path / "allowed").write_text("x")
    assert cli.main(["verify", str(tmp_path / "plain"), "--allowed-signers", str(tmp_path / "allowed")]) == 1
    assert "ssh-keygen is not installed" in capsys.readouterr().err


# --- the command line ------------------------------------------------------------------------------------------------------
def test_mand_retention_lists_then_removes_with_apply(pol, tmp_path, capsys):
    rules(tmp_path / "repo", "retention:\n  request: 30\n")
    state = tmp_path / "state"
    state.mkdir()
    led = recorded(pol, state / "ledger.db")
    led.db.execute("UPDATE rows SET closed = '2020-01-01T00:00:00+00:00' WHERE id = 'board:WX-1'")
    led.db.commit()
    led.db.close()
    args = ["-C", str(tmp_path / "repo"), "retention", "--unmerged", "--state", str(state)]
    assert cli.main(args) == 0
    out = capsys.readouterr().out
    assert "  WX-1 (request), closed 1 January 2020: past 30 days" in out
    assert "1 row is past the retention period. To remove them, run mand retention --apply." in out
    assert SQLiteLedger(state / "ledger.db").get("board:WX-1") is not None
    assert cli.main([*args, "--apply"]) == 0
    out = capsys.readouterr().out
    assert "Removed 1 row and 5 transitions. Each removal is recorded on the ledger." in out
    assert "The chain still holds." in out
    led = SQLiteLedger(state / "ledger.db")
    assert led.get("board:WX-1") is None and chain.verify(led.chain()) == []
    assert cli.main(args) == 0 and "Nothing to remove" in capsys.readouterr().out


def test_mand_retention_says_when_the_rules_keep_every_row(tmp_path, capsys):
    rules(tmp_path / "repo")
    assert cli.main(["-C", str(tmp_path / "repo"), "retention", "--unmerged", "--state", str(tmp_path / "s")]) == 0
    assert "Your rules keep every row" in capsys.readouterr().out


# --- the signature (ssh-keygen) ------------------------------------------------------------------------------------------
def need_ssh_keygen() -> None:
    if shutil.which("ssh-keygen"):
        return
    if os.environ.get("CI"):
        pytest.fail("ssh-keygen is missing, and CI must run the signature tests")
    pytest.skip("no ssh-keygen here: CI runs the signature tests")


def keypair(folder: Path, principal: str) -> tuple[Path, Path]:
    folder.mkdir(parents=True)
    key = folder / "team"
    subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-C", principal, "-f", str(key)], check=True)
    allowed = folder / "allowed_signers"
    allowed.write_text(f'{principal} namespaces="mandately-export" {(folder / "team.pub").read_text()}')
    return key, allowed


@pytest.fixture
def team(tmp_path):
    need_ssh_keygen()
    return keypair(tmp_path / "keys", "ann@wexby.test")


def test_an_export_verifies_with_the_teams_public_key(pol, tmp_path, team):
    key, allowed = team
    export.write(recorded(pol), tmp_path / "out", "ann@wexby.test", key=key)
    assert sorted(p.name for p in (tmp_path / "out").iterdir()) == ["agt-audit.json", "ledger.json",
                                                                     "manifest.json", "manifest.json.sig"]
    assert export.verify(tmp_path / "out", allowed) == []
    assert export.agt_verify(json.loads((tmp_path / "out" / "agt-audit.json").read_text())) == []
    r = subprocess.run(["ssh-keygen", "-Y", "verify", "-f", str(allowed), "-I", "ann@wexby.test", "-n",
                        "mandately-export", "-s", str(tmp_path / "out" / "manifest.json.sig")],
                       input=(tmp_path / "out" / "manifest.json").read_bytes(), capture_output=True)
    assert r.returncode == 0                                  # an auditor needs only ssh-keygen for the signature


def _edit_manifest_field(field: str, value):
    """A manifest field moved after it was signed: the signature covers manifest.json itself, so any field does."""
    def go(out: Path) -> None:
        m = json.loads((out / "manifest.json").read_text())
        m[field] = value
        (out / "manifest.json").write_bytes(export._json(m))
    return go


# What breaks a signed export's verify, and the one problem it names. The first four only move a manifest field
# (the same message for all, since the signature covers manifest.json as a whole); the next three leave the
# manifest untouched but change what it is the hash or chain of (the same bodies test_an_edited_export_does_not_
# verify_and_names_what_changed checks unsigned); the last signs with a key the auditor's allowed_signers never named.
SIGNATURE_BREAKS = (
    ("exported_at", False, _edit_manifest_field("exported_at", "2026-01-01T00:00:00+00:00"),
     "the signature does not hold: manifest.json changed after it was signed"),
    ("signer", False, _edit_manifest_field("signer", "mallory"),
     "the signature does not hold: manifest.json changed after it was signed"),
    ("rows", False, _edit_manifest_field("rows", 3),
     "the signature does not hold: manifest.json changed after it was signed"),
    ("body_sha256", False, _edit_manifest_field("body_sha256", "0" * 64),
     "the signature does not hold: manifest.json changed after it was signed"),
    ("a row changed after export", False, _edit_row, "row board:WX-1 changed after export"),
    ("a transition changed after export", False, _edit_transition, "ledger.json: the chain breaks at seq 4"),
    ("the body rewritten in a different layout", False, _edit_layout, "ledger.json changed after export"),
    ("signed with a key the auditor does not hold", True, None, "the signature does not hold"),
)


@pytest.mark.parametrize("name, other_key, edit, named", SIGNATURE_BREAKS, ids=[row[0] for row in SIGNATURE_BREAKS])
def test_a_signed_exports_broken_signature_names_what_changed(pol, tmp_path, team, name, other_key, edit, named):
    key, allowed = team
    out = tmp_path / "out"
    if other_key:
        key, _ = keypair(tmp_path / "other", "ann@wexby.test")
    export.write(recorded(pol), out, "ann@wexby.test", key=key)
    if edit:
        edit(out)
    [problem] = export.verify(out, allowed)
    assert problem.startswith(named), problem


def test_mand_export_then_mand_verify(pol, tmp_path, team, capsys):
    key, allowed = team
    state = tmp_path / "state"
    state.mkdir()
    recorded(pol, state / "ledger.db").db.close()
    rules(tmp_path / "repo")
    out = tmp_path / "audit"
    assert cli.main(["-C", str(tmp_path / "repo"), "export", str(out), "--key", str(key), "--signer", "ann@wexby.test",
                     "--unmerged", "--state", str(state)]) == 0
    text = capsys.readouterr().out
    assert f"Exported 2 rows and 8 transitions to {out}, signed by ann@wexby.test." in text
    assert cli.main(["verify", str(out), "--allowed-signers", str(allowed)]) == 0
    assert "The export verifies: signed by ann@wexby.test, 2 rows and 8 transitions, exported" in capsys.readouterr().out
    _edit_transition(out)
    assert cli.main(["verify", str(out), "--allowed-signers", str(allowed)]) == 1
    assert ("The export does not verify: ledger.json: the chain breaks at seq 4"
            in capsys.readouterr().out)
    assert cli.main(["-C", str(tmp_path / "repo"), "export", str(out), "--key", str(key), "--signer", "ann",
                     "--unmerged", "--state", str(state)]) == 1
    assert "already holds files" in capsys.readouterr().err


def test_the_transition_shape_the_export_reads_is_the_ledgers():
    t = Transition(row_id="board:WX-1", at=T0, to_state="done", actor="ann", actor_type="person")
    e = {"seq": 1, **{k: export._iso(v) for k, v in vars(t).items()}}
    assert export._transition(e) == t


# --- the export in Microsoft's format (STK-2978) ---------------------------------------------------------------------
# Three entries and their Merkle root as the Agent Governance Toolkit computes them (agentmesh.governance.audit at
# microsoft/agent-governance-toolkit fa310ff, `MerkleAuditChain.add_entry`), so the rule is held without the toolkit.
# The toolkit computed them over the resource `board:DL-1`, the example key of the time: it stays, or they change.
AGT_KNOWN = [("ann", {"seq": 1, "reason": "Filed by Zoë"}, "a9fb87d41dc9a2e25d47770a515c029b8e642362dea0c9b9d99ca1046b4f0aef"),
             ("claude", {"seq": 2, "ok": True}, "c7334c21a91fcc20ac615af7c2bf4b9038e28d1be31a08647369c6fa20ae9033"),
             ("ann", {"seq": 3, "n": 1.5}, "bedc4d1b9f32933e221197b62bc7d8cbbe2c92716519e542dfa4a9bf3bd0601d")]
AGT_KNOWN_ROOT = "356fad4fd9aff80bab812b8beee4c5976805f2785fc84cd08d4eb049341c6c23"


def test_the_hash_and_the_root_are_the_toolkits():
    prev, hashes = "", []
    for i, (actor, data, want) in enumerate(AGT_KNOWN):
        entry = {"entry_id": f"audit_{i + 1:016x}", "timestamp": f"2026-11-16T09:0{i}:00+00:00",
                 "event_type": "transition", "agent_did": actor, "action": "open", "resource": "board:DL-1",
                 "data": data, "outcome": "success", "previous_hash": prev}
        assert export.agt_hash(entry) == want
        prev = want
        hashes.append(want)
    assert export.agt_root(hashes) == AGT_KNOWN_ROOT
    assert export.agt_root(hashes[:1]) == hashes[0] and export.agt_root([]) is None


def test_an_export_reads_in_microsofts_format_entry_for_entry(pol, tmp_path):
    led = recorded(pol)
    retention.apply(policy.load(rules(tmp_path / "r", "retention:\n  land: 1\n")), led, LATER)
    out = tmp_path / "out"
    m = export.write(led, out, "ann@wexby.test", now=LATER)
    doc = export.agt(out)
    assert export.agt_verify(doc) == [] and doc == export.agt(out)            # the same export, the same document
    assert json.loads((out / export.AGT_FILE).read_text()) == doc and m["agt"] == export.AGT_FILE
    assert m["agt_sha256"] == export._sha((out / export.AGT_FILE).read_bytes())
    ours = body(out)["chain"]
    assert doc["entry_count"] == len(ours) and [e["data"] for e in doc["entries"]] == ours
    assert doc["exported_at"] == m["exported_at"] and doc["merkle_root"] == doc["chain_root"]
    assert doc["entries"][0]["previous_hash"] == "" and len({e["entry_id"] for e in doc["entries"]}) == len(ours)
    kinds = [e["event_type"] for e in doc["entries"]]
    assert kinds.count("erased") == m["erased"] > 0 and kinds.count("erasure") == 1
    for e, o in zip(doc["entries"], ours):
        if o.get("erased"):
            assert (e["agent_did"], e["resource"], e["policy_decision"]) == ("", None, None)
        else:
            assert (e["timestamp"], e["agent_did"], e["action"], e["resource"]) == (o["at"], o["actor"],
                                                                                   o["to_state"], o["row_id"])
            assert e["policy_decision"] == {"proceed": "allow", "ask": "escalate", "refuse": "deny"}.get(o["verdict"])


def test_an_edit_to_the_document_in_microsofts_format_is_named(pol, tmp_path):
    export.write(recorded(pol), tmp_path / "out", "ann@wexby.test", now=LATER)
    doc = export.agt(tmp_path / "out")
    doc["entries"][3]["data"]["reason"] = "nothing to see"
    assert export.agt_verify(doc) == ["entry 3 changed after it was hashed"]
    doc = export.agt(tmp_path / "out")
    doc["entries"][3]["previous_hash"] = ""                                   # cut out of the chain, rehashed
    doc["entries"][3]["entry_hash"] = export.agt_hash(doc["entries"][3])
    assert export.agt_verify(doc) == ["the chain breaks at entry 3"]
    doc = export.agt(tmp_path / "out")
    doc["entries"].pop()
    assert export.agt_verify(doc)[0].startswith("entry_count says 8")
    doc["entry_count"] = 7
    assert export.agt_verify(doc) == ["merkle_root is not the root of these entries"]


def test_only_an_export_that_holds_is_converted(pol, tmp_path):
    export.write(recorded(pol), tmp_path / "out", "ann@wexby.test", now=LATER)
    _edit_transition(tmp_path / "out")
    with pytest.raises(export.ExportError, match="does not verify .ledger.json: the chain breaks at seq 4"):
        export.agt(tmp_path / "out")


def test_an_export_made_before_the_toolkits_file_still_verifies_and_converts(pol, tmp_path):
    out = tmp_path / "out"
    export.write(recorded(pol), out, "ann@wexby.test", now=LATER)
    want = json.loads((out / export.AGT_FILE).read_text())
    m = json.loads((out / export.MANIFEST).read_text())
    del m["agt"], m["agt_sha256"]
    (out / export.MANIFEST).write_bytes(export._json(m))
    _drop_agt(out)
    assert export.verify(out, None) == [] and export.agt(out) == want
