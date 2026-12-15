"""Upgrades (STK-2695): a team's ledger and rules from the pre-release move to the head code with nothing lost, on
SQLite and on Postgres (when MANDATELY_TEST_POSTGRES_DSN names a database), and an upgrade never runs by accident or
backwards. The pre-release is main at 1249ec9 (4 November 2026, never published): ledger schema 3, rules format 1.
0.1.0, the first release, writes schema 5 and format 5.

The fixture under fixtures/upgrade/pre-release/ is what the pre-release wrote (its make.py says how it was made);
expected.json is what it read from it. Schema 4 is the first real step (STK-3335: a transition carries its values in
`data`, filled from its event id), schema 5 the second (STK-3904: a person's own settings in `prefs`, outside the chain;
tests/test_prefs.py), schema 6 the third (STK-5810: entries recorded with no data their ids give are filled), and rules format 2 the first real rules step (STK-3626: selection.yml's metadata facts as operator
terms, core.old_rules; format 3, STK-3634: lifecycle.yml's waits as rows). The schema after this code's (`NEXT`) and the
rules format after the newest (`RULES_NEXT`) do not exist yet, so a test-only step for each, registered here, proves
that a real one keeps every entry, the chain, the cursors and the marks, and that a failure part way changes nothing.
"""
from __future__ import annotations

import importlib.util
import json
import re
import shutil
import sqlite3
import subprocess
from datetime import datetime, timezone
from pathlib import Path

import pytest
import yaml

from conftest import OWN, pack_folder
from mandately import cli
from mandately.cli import yamledit
from mandately.core import ledger, migrations, policy
from mandately.core.ledger import SchemaMismatch, SQLiteLedger

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests" / "fixtures" / "upgrade" / "pre-release"
EXPECTED = json.loads((FIXTURE / "expected.json").read_text())
PACKS = ROOT / "src" / "mandately" / "packs"
AFTER_PRE = {"playbooks.yml", "shift.yml", "selection.yml", "routing.yml"}   # rules files with a format the
#                                                                              pre-release did not
#                                                                              have (STK-2760, STK-2762, STK-3626, STK-3630)


def _make():
    spec = importlib.util.spec_from_file_location("make_pre", FIXTURE / "make.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


MAKE = _make()


def state(tmp_path: Path) -> Path:
    """A copy of the fixture's state folder (its ledger) and rules: the tests never open the fixture itself."""
    d = tmp_path / "state"
    d.mkdir()
    shutil.copy(FIXTURE / "ledger.db", d / "ledger.db")
    shutil.copytree(FIXTURE / "rules", tmp_path / "rules")
    return d


def reading(led, rules: Path) -> dict:
    """What the head code reads from a ledger and rules, in the fields the pre-release read (expected.json's)."""
    pol = policy.load(rules)
    got = MAKE.read(led, pol)
    got["transitions"] = carried(led, got["transitions"])
    got["policy"] = {k: got["policy"][k] for k in EXPECTED["policy"]}
    old = EXPECTED["policy"]["classes"]  # a class's fields as the pre-release read them; `ship` came later (STK-2689)
    got["policy"]["classes"] = {k: {f: c[f] for f in old.get(k, c)} for k, c in got["policy"]["classes"].items()}
    assert {c.ship for c in pol.classes.values()} == {policy.ALONE}    # a file without `ship` ships alone
    default = policy.load(PACKS / "default")
    for k in ("step_states", "step_events"):  # the pre-release read no `step:`: each takes the pack's (STK-2975)
        assert got["policy"][k] == getattr(default, k)
        got["policy"][k] = EXPECTED["policy"][k]
    if "ask_metadata" in EXPECTED["policy"]:    # a file without `asks:` takes the pack's (STK-3354)
        assert got["policy"]["ask_metadata"] == default.ask_metadata
        got["policy"]["ask_metadata"] = EXPECTED["policy"]["ask_metadata"]
    for k, states in got["policy"].items():  # the pre-release read no `category`: each state takes its default (STK-3862)
        if k == "states" or k.endswith("_states"):
            got["policy"][k] = {n: {f: v for f, v in s.items() if f != "category"} for n, s in states.items()}
    return got


def carried(led, plain: list[dict]) -> list[dict]:
    """The transitions as the pre-release read them: from schema 4 each carries `data` too, which must be what the step
    to 4 fills from its event id (core.migrations `fill`), and is then left out."""
    if "data" not in (plain[0] if plain else {}):
        return plain
    for t, d in zip(led.transitions(), plain):
        assert d.pop("data") == migrations.fill(t), t
    return plain


ALL = ("counts", "meta", "last", "chain", "rows", "transitions", "policy")


def same_as_pre(got: dict, schema: str, keys=ALL) -> None:
    assert got["schema"] == schema
    for key in keys:
        assert got[key] == EXPECTED[key], key


# The test-only step from this code's schema to the next: a column on `rows` (the stores add it their own way: SQLite has no ADD COLUMN IF NOT
# EXISTS) and an index both run alike. Every step is idempotent, so each is also run on a ledger already at NEXT.
def _add_note_sqlite(execute) -> None:
    if "note" not in {r[1] for r in execute("PRAGMA table_info(rows)").fetchall()}:
        execute("ALTER TABLE rows ADD COLUMN note TEXT")


def _add_note_postgres(execute) -> None:
    execute('ALTER TABLE rows ADD COLUMN IF NOT EXISTS note TEXT COLLATE "C"')


REAL = tuple(migrations.STEPS)      # the real steps: 3 to 4, 4 to 5 and 5 to 6
HEAD = ledger.SCHEMA_VERSION        # the schema this code writes
NEXT = str(int(HEAD) + 1)           # the test-only step's
STEP_NEXT = migrations.Step(int(NEXT), sql=("CREATE INDEX IF NOT EXISTS rows_kind ON rows(kind)",), sqlite=_add_note_sqlite,
                         postgres=_add_note_postgres)


@pytest.fixture
def schema_next(monkeypatch):
    """This Mandately writes schema NEXT: the real steps, then `step` (STEP_NEXT unless a test sets another) from HEAD."""
    from mandately.adapters import postgres
    steps: list = [*REAL, STEP_NEXT]
    monkeypatch.setattr(migrations, "STEPS", steps)
    monkeypatch.setattr(ledger, "SCHEMA_VERSION", NEXT)
    monkeypatch.setattr(postgres, "SCHEMA_VERSION", NEXT)
    return steps


RULES_NEXT = policy.RULES_FORMAT + 1    # the test-only rules format, one past the newest real one


def _retention_run(name: str, doc: dict) -> list:
    """The test-only rules step to RULES_NEXT: lifecycle.yml keeps an agent's run 90 days; the other files only move on."""
    return [(("retention", "run"), 90)] if name == "lifecycle.yml" else []


@pytest.fixture
def format_next(monkeypatch):
    monkeypatch.setattr(policy, "RULES_STEPS", [*policy.RULES_STEPS, policy.RulesStep(RULES_NEXT, _retention_run)])
    monkeypatch.setattr(policy, "RULES_FORMAT", RULES_NEXT)


# --- the fixture -------------------------------------------------------------------------------------------------
def test_the_fixture_is_a_ledger_at_schema_3_with_an_erasure_cursors_and_a_mark_and_rules_at_format_1():
    assert EXPECTED["schema"] == migrations.FIRST == "3" and EXPECTED["chain"] == []
    assert EXPECTED["counts"]["erased"] > 0 and any(t["to_state"] == "erased" for t in EXPECTED["transitions"])
    assert {k.split(":")[0] for k in EXPECTED["meta"]} == {"cursor", "mark"}
    for p in (FIXTURE / "rules").iterdir():
        assert policy.format_of(p.name, yaml.safe_load(p.read_text()) or {}) == 1, p.name  # with the key or without
    assert {p.name for p in (FIXTURE / "rules").iterdir()} == set(policy.FORMATTED) - AFTER_PRE


def test_the_steps_and_formats_count_up_from_pre_release():
    assert int(ledger.SCHEMA_VERSION) == int(migrations.FIRST) + len(migrations.STEPS)
    assert [s.to for s in migrations.STEPS] == list(range(4, int(ledger.SCHEMA_VERSION) + 1))
    assert policy.RULES_FORMAT == 1 + len(policy.RULES_STEPS)
    assert [s.to for s in policy.RULES_STEPS] == list(range(2, policy.RULES_FORMAT + 1))


def test_the_shipped_packs_carry_the_current_format():
    for pack in ("default", OWN):
        for name in policy.FORMATTED:
            p = pack_folder(pack) / name
            if p.is_file():
                assert yaml.safe_load(p.read_text())[policy.FORMAT] == policy.RULES_FORMAT, (pack, name)


# --- the head code reads the pre-release as it did ---------------------------------------------------------------
def test_the_head_code_opens_the_pre_release_ledger_and_rules_with_nothing_lost(tmp_path):
    d = state(tmp_path)
    led = SQLiteLedger(d / "ledger.db")
    same_as_pre(reading(led, tmp_path / "rules"), ledger.SCHEMA_VERSION)
    led.db.close()


def test_rules_at_format_1_read_the_same_with_the_key_or_without_it(tmp_path):
    state(tmp_path)
    without = policy.load(tmp_path / "rules")
    for p in (tmp_path / "rules").iterdir():
        p.write_text(yamledit.put(p.read_text(), (policy.FORMAT,), 1))
    stamped = policy.load(tmp_path / "rules")
    assert stamped.version != without.version          # the files changed, so verdicts cite a new version
    keep = [k for k in vars(without) if k not in ("version", "source")]
    assert {k: getattr(stamped, k) for k in keep} == {k: getattr(without, k) for k in keep}


def test_the_backup_reads_the_schema_and_steps_over_what_retention_removed(tmp_path):
    spec = importlib.util.spec_from_file_location("state_backup", ROOT / "deploy" / "state_backup.py")
    sb = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sb)
    d = state(tmp_path)
    got = sb.describe(d / "ledger.db")
    assert got["schema_version"] == "3" and got["chain"] == []
    assert got["tables"]["erased"] == EXPECTED["counts"]["erased"]
    assert sb.differences(d, {"ledgers": {"ledger.db": {**got, "schema_version": None}}}) == []
    assert sb.differences(d, {"ledgers": {"ledger.db": {**got, "schema_version": "2"}}}) == [
        "ledger.db: schema_version is '3', the backup had '2'"]


# --- the real steps 3 to 4 and 4 to 5, then a test-only step to NEXT ----------------------------------------------------------
def test_sqlite_migrates_on_open_keeping_every_entry_the_chain_the_cursors_and_the_marks(tmp_path, schema_next):
    d = state(tmp_path)
    led = SQLiteLedger(d / "ledger.db")
    same_as_pre(reading(led, tmp_path / "rules"), NEXT)
    assert "note" in {r[1] for r in led.db.execute("PRAGMA table_info(rows)")}
    led.db.close()
    again = SQLiteLedger(d / "ledger.db")              # current now: nothing runs again
    same_as_pre(reading(again, tmp_path / "rules"), NEXT)
    again.db.close()


def test_the_step_to_4_fills_each_old_transitions_data_from_its_id_and_the_chain_holds(tmp_path):
    """STK-3335: a transition recorded before schema 4 carries its values only in its event id. The step fills `data`
    once, marked filled, and leaves it out of the hash (evidence.chain), so every link the pre-release made still holds;
    an edit to filled data is still caught, since verify reads it again from the id."""
    from mandately.evidence import chain
    d = state(tmp_path)
    led = SQLiteLedger(d / "ledger.db")
    filled = [t for t in led.transitions() if t.data]
    assert filled and all(t.data == migrations.fill(t) and t.data[chain.FILLED] == 4 for t in filled)
    assert {t.to_state for t in filled} >= {chain.ERASED} and chain.verify(led.chain(), refill=migrations.fill) == []
    assert [t.hash for t in led.transitions()] == [t["hash"] for t in EXPECTED["transitions"]]
    seq = led.db.execute("SELECT seq FROM transitions WHERE data <> '{}' ORDER BY seq LIMIT 1").fetchone()[0]
    led.db.execute("UPDATE transitions SET data = json_set(data, '$.note', 'edited') WHERE seq = ?", (seq,))
    led.db.commit()
    assert chain.verify(led.chain()) == []              # the hash leaves filled data out ...
    assert chain.verify(led.chain(), refill=migrations.fill) == [   # ... and the fill reads it again from the id
        f"seq {seq}'s data, filled from its event id at schema 4, changed after it was filled"]
    led.db.execute("UPDATE transitions SET data = '{}' WHERE seq = ?", (seq,))     # an erasure's seqs removed:
    led.db.commit()                                                                 # its removals are unrecorded
    assert chain.verify(led.chain(), refill=migrations.fill) == [
        "seq 1 was removed, and no later entry records its removal"]
    led.db.close()


@pytest.mark.old_ids
def test_filled_data_removed_or_never_written_is_named_by_the_check(tmp_path):
    """STK-3335 review: a word's copy recorded as the pre-release recorded it (its values in its id alone), filled by the
    step to 4, whose data is then removed, as an old writer's entry would hold none: the hash leaves empty data out, so the
    check reads the id again and names it."""
    from mandately.core.ledger import Transition, copy_for
    from mandately.evidence import chain
    from conftest import aged
    led = SQLiteLedger(tmp_path / "new.db")
    eid, _ = copy_for("c:9", "WX-4")
    led.record(Transition("board:WX-4", datetime(2026, 11, 19, 9, tzinfo=timezone.utc), "todo", "ann", "person",
                          event=eid, verdict="proceed", rule="command.go"))
    old = aged(led, tmp_path / "old.db")
    (seq,) = [r[0] for r in old.db.execute("SELECT seq FROM transitions WHERE data <> '{}'")]
    assert chain.verify(old.chain(), refill=migrations.fill) == []
    old.db.execute("UPDATE transitions SET data = '{}' WHERE seq = ?", (seq,))
    old.db.commit()
    assert chain.verify(old.chain()) == []                          # the hash leaves empty data out
    assert chain.verify(old.chain(), refill=migrations.fill) == [
        f"seq {seq} holds no data, and its event id says it holds some: a Mandately before schema 4 recorded it, or "
        "its data was removed"]


def test_a_mandately_before_schema_4_still_writing_after_the_step_is_refused_at_once(tmp_path):
    """STK-3335 review: a watch of the code before holds its connection while the step runs; its next record names
    no `data`. It must fail, never leave an entry the fill did not read (its value would read as none)."""
    d = state(tmp_path)
    SQLiteLedger(d / "ledger.db").db.close()            # the step to 4 ran
    con = sqlite3.connect(d / "ledger.db")
    with pytest.raises(sqlite3.IntegrityError, match="a Mandately before it tried to record on it"):
        con.execute("INSERT INTO transitions (row_id, at, to_state, actor, actor_type, event, verdict, rule, reason, "
                    "hash) VALUES ('board:WX-1', '2026-11-19T18:00:00+00:00', 'todo', 'ann', 'person', "
                    "'c-9#control:autogo=D', 'proceed', 'control.autogo', '', 'x')")
    con.close()


def test_a_step_run_on_a_ledger_it_already_moved_changes_nothing(tmp_path, schema_next):
    d = state(tmp_path)
    SQLiteLedger(d / "ledger.db").db.close()
    con = sqlite3.connect(d / "ledger.db")
    con.execute("UPDATE meta SET value = '3' WHERE key = 'schema'")    # as if the version had not moved on: 4 to NEXT
    con.commit()
    con.close()
    led = SQLiteLedger(d / "ledger.db")
    same_as_pre(reading(led, tmp_path / "rules"), NEXT)
    led.db.close()


def _failing(execute) -> None:
    execute("CREATE TABLE half_done (n INTEGER)")
    raise RuntimeError("the disk is full")


@pytest.mark.parametrize("step, says", [
    (migrations.Step(int(NEXT), sql=("CREATE TABLE half_done (n INTEGER)", "SELECT * FROM no_such_table")), "failed"),
    (migrations.Step(int(NEXT), sqlite=_failing, postgres=_failing), "the disk is full"),
    (migrations.Step(int(NEXT), sql=("DELETE FROM meta WHERE key LIKE 'mark:%'",)), "the cursors or marks changed"),
    (migrations.Step(int(NEXT), sql=("DELETE FROM erased WHERE seq = (SELECT MIN(seq) FROM erased)",)), "erased went from 3"),
    (migrations.Step(int(NEXT), sql=("UPDATE transitions SET reason = 'edited' WHERE seq = 4",)), "the chain check went"),
    (migrations.Step(int(NEXT), sql=("UPDATE transitions SET data = '{\"erased\": [], \"filled\": 4}' WHERE data <> '{}'",)),
     "the chain check went"),
])
def test_a_step_that_fails_or_changes_what_it_must_keep_leaves_the_ledger_where_it_was(tmp_path, schema_next, step, says):
    schema_next[:] = [*REAL, step]
    d = state(tmp_path)
    with pytest.raises(migrations.MigrationError, match=says) as e:
        SQLiteLedger(d / "ledger.db")                   # each real step ran in its own transaction; the test step not
    assert f"still at schema {HEAD}" in str(e.value)
    con = sqlite3.connect(d / "ledger.db")
    assert con.execute("SELECT value FROM meta WHERE key = 'schema'").fetchone() == (HEAD,)
    assert con.execute("SELECT 1 FROM sqlite_master WHERE name = 'half_done'").fetchone() is None
    con.close()
    schema_next[:] = list(REAL)
    with pytest.raises(migrations.MigrationError, match=f"no complete list of steps from schema {HEAD} to {NEXT}"):
        SQLiteLedger(d / "ledger.db")
    with pytest.MonkeyPatch.context() as m:             # back on the code at schema HEAD, it reads as before
        m.setattr(ledger, "SCHEMA_VERSION", HEAD)
        led = SQLiteLedger(d / "ledger.db")
        same_as_pre(reading(led, tmp_path / "rules"), HEAD)
        led.db.close()


# --- never backwards ---------------------------------------------------------------------------------------------
def test_sqlite_refuses_a_ledger_newer_than_the_code_and_leaves_it_as_it_is(tmp_path):
    d = state(tmp_path)
    con = sqlite3.connect(d / "ledger.db")
    con.execute("UPDATE meta SET value = '9' WHERE key = 'schema'")
    con.commit()
    con.close()
    before = (d / "ledger.db").read_bytes()
    with pytest.raises(SchemaMismatch, match=rf"schema 9, newer than this Mandately, which reads schema "
                                             rf"{ledger.SCHEMA_VERSION}\. A newer"):
        SQLiteLedger(d / "ledger.db")
    con = sqlite3.connect(d / "ledger.db")
    assert con.execute("SELECT value FROM meta WHERE key = 'schema'").fetchone() == ("9",)
    con.close()
    assert (d / "ledger.db").read_bytes() == before


def test_rules_newer_than_the_code_are_refused_naming_the_file(tmp_path):
    state(tmp_path)
    for name in ("people.yml", "prices.yml"):
        p = tmp_path / "rules" / name
        keep = p.read_text()
        p.write_text(yamledit.put(keep, (policy.FORMAT,), policy.RULES_FORMAT + 1))
        with pytest.raises(policy.NewerRules, match=rf"^{name}: `format` is {policy.RULES_FORMAT + 1}, newer than this "
                                                    "Mandately reads"):
            policy.load(tmp_path / "rules")
        p.write_text(keep)
    ship = tmp_path / "rules" / "ship.yml"            # read as each file is, though `mand upgrade` writes it no format
    ship.write_text(f"format: {policy.RULES_FORMAT + 1}\n")
    with pytest.raises(policy.NewerRules, match=rf"^ship\.yml: `format` is {policy.RULES_FORMAT + 1}, newer"):
        policy.load(tmp_path / "rules")
    ship.unlink()
    p = tmp_path / "rules" / "classes.yml"
    p.write_text(yamledit.put(p.read_text(), (policy.FORMAT,), "1"))
    with pytest.raises(policy.PolicyError, match="classes.yml: `format` is a whole number"):
        policy.load(tmp_path / "rules")


# --- rules, format 1 to 3 ----------------------------------------------------------------------------------------
def test_rules_at_an_older_format_upgrade_in_memory_and_keep_their_version(tmp_path, format_next):
    state(tmp_path)
    pol = policy.load(tmp_path / "rules")
    assert pol.retention == {"request": 30, "run": 90}
    assert pol.version == EXPECTED["policy"]["version"]     # the hash of the files as written: past verdicts hold


def test_rules_at_an_older_format_are_rewritten_with_their_comments(tmp_path, format_next):
    state(tmp_path)
    p = tmp_path / "rules" / "lifecycle.yml"
    before = p.read_text()
    after = policy.upgrade_text("lifecycle.yml", before, yamledit.put, yamledit.remove)
    assert yaml.safe_load(after)["retention"] == {"request": 30, "run": 90} and yaml.safe_load(after)["format"] == RULES_NEXT
    assert [ln for ln in before.splitlines() if ln.lstrip().startswith("#")] == \
           [ln for ln in after.splitlines() if ln.lstrip().startswith("#")]
    assert after.splitlines()[1] == f"format: {RULES_NEXT}"   # below the file's opening comment, above its first key
    assert policy.upgrade_text("lifecycle.yml", after, yamledit.put) == after


def test_put_adds_a_key_where_it_belongs_or_sets_it():
    t = "# head\n\na: 1  # keep\nb:\n  c: 2\n"
    assert yamledit.put(t, "z", 3) == "# head\n\nz: 3\na: 1  # keep\nb:\n  c: 2\n"
    assert yamledit.put(t, ("b", "d"), [1]) == t + "  d: [1]\n"
    assert yamledit.put(t, "a", 5) == "# head\n\na: 5  # keep\nb:\n  c: 2\n"
    with pytest.raises(yamledit.EditError, match="`x` not found"):
        yamledit.put(t, ("x", "y"), 1)
    with pytest.raises(yamledit.EditError, match="written on one line"):
        yamledit.put("e: {f: 1}\n", ("e", "g"), 1)


# --- mand upgrade ------------------------------------------------------------------------------------------------
@pytest.fixture
def team(tmp_path, monkeypatch):
    """A repository with the fixture's rules, written in this code's format, committed in .mandately/, and the fixture's
    state folder."""
    for k, v in {"GIT_AUTHOR_NAME": "Ann", "GIT_AUTHOR_EMAIL": "ann@wexby.test", "GIT_COMMITTER_NAME": "Ann",
                 "GIT_COMMITTER_EMAIL": "ann@wexby.test"}.items():
        monkeypatch.setenv(k, v)
    d = state(tmp_path)
    work = tmp_path / "api"
    work.mkdir()
    shutil.move(tmp_path / "rules", work / ".mandately")
    for p in (work / ".mandately").glob("*.yml"):
        if p.name in policy.FORMATTED:
            p.write_text(policy.upgrade_text(p.name, p.read_text(), yamledit.put))
    git = lambda *a: subprocess.run(["git", "-C", str(work), *a], check=True, capture_output=True, text=True).stdout
    git("init", "--quiet")
    git("add", ".")
    git("commit", "--quiet", "-m", "rules")
    return work, d, git


def mand(capsys, work: Path, d: Path, *extra: str) -> tuple[int, str, str]:
    rc = cli.main(["-C", str(work), "upgrade", "--state", str(d), *extra])
    out, err = capsys.readouterr()
    return rc, out, err


def test_mand_upgrade_with_nothing_to_do_says_so_and_changes_nothing(team, capsys):
    work, d, git = team
    SQLiteLedger(d / "ledger.db").db.close()            # the ledger at this code's schema: opening it migrates it
    before = (d / "ledger.db").read_bytes()
    for extra in ((), ("--apply",)):
        rc, out, _ = mand(capsys, work, d, *extra)
        assert rc == 0
        assert f"writes ledger schema {ledger.SCHEMA_VERSION} and reads rules format {policy.RULES_FORMAT}." in out
        assert f"Ledger: schema {ledger.SCHEMA_VERSION}. Nothing to migrate." in out
        assert f"all in format {policy.RULES_FORMAT}. Nothing to rewrite." in out
    assert (d / "ledger.db").read_bytes() == before and git("status", "--porcelain") == ""


def test_mand_upgrade_names_a_default_go_path_the_teams_rules_lack_and_never_adds_it(team, capsys):
    """An install from before `skills/*` was a go path has no owner's go on a skill change (STK-2732): the upgrade says
    so and how to add it by pull request, with or without --apply, and leaves sensitive.yml to the owner."""
    work, d, git = team
    line = ("Rules: the default pack always asks the owner's go for `skills/*`, and your sensitive.yml lacks it. In the "
            "pack's words: your team's skills, each an instruction to every agent that holds it. To add it, open a "
            'pull request that puts "skills/*" under `go_paths` in .mandately/sensitive.yml.')
    claude = line.replace("skills/*", ".claude/skills/*")     # the same for .claude/skills/ (STK-3180)
    for extra in ((), ("--apply",)):
        rc, out, _ = mand(capsys, work, d, *extra)
        assert rc == 0 and line in out and claude in out
    assert git("status", "--porcelain") == ""
    p = work / ".mandately" / "sensitive.yml"
    p.write_text(p.read_text().replace('  - "infra/*"\n', '  - "infra/*"\n  - "skills/*"\n  - ".claude/skills/*"\n'))
    rc, out, _ = mand(capsys, work, d)
    assert rc == 0 and "go_paths" not in out


def test_mand_upgrade_writes_the_boards_writes_true_as_one_key_for_each_and_leaves_false(team, capsys):
    """`writes: true` turned every write of the board on at once; since STK-2984 each has its own key. The upgrade
    writes the five keys, each true, comments kept, so the watch does the same and a team can turn one off."""
    from mandately.cli import local
    work, d, git = team
    p = work / ".mandately" / "connections.yml"
    text = "board:\n  kind: multica\n  workspace: wexby\n  writes: true   # rules on\ngit:\n  kind: github\n"
    p.write_text(text)
    git("add", ".")
    git("commit", "--quiet", "-m", "rules on")
    line = ("Rules: connections.yml turns every write of the board on with `writes: true`. This version turns them on "
            "one at a time: asks, intake, dispatch, timeouts and shipping. Applying writes each as its own key, set to "
            "true, so the watch does the same as now.")
    rc, out, _ = mand(capsys, work, d)
    assert rc == 0 and line in out and "run mand upgrade --apply." in out and p.read_text() == text
    rc, out, _ = mand(capsys, work, d, "--apply")
    assert rc == 0 and "Rules: wrote the board's `writes` in connections.yml as asks, intake, dispatch, timeouts and " \
                       "shipping, each set to true." in out
    assert p.read_text() == ("board:\n  kind: multica\n  workspace: wexby\n  writes:        # rules on\n"
                             + "".join(f"    {k}: true\n" for k in policy.WRITES) + "git:\n  kind: github\n")
    assert local.load_connections(p.parent)["board"]["writes"] is True       # the same as before
    assert git("status", "--porcelain").split() == ["M", ".mandately/connections.yml"]
    rc, out, _ = mand(capsys, work, d)
    assert rc == 0 and "writes: true" not in out
    p.write_text(text.replace("true   # rules on", "false"))
    rc, out, _ = mand(capsys, work, d, "--apply")
    assert rc == 0 and "`writes" not in out and "  writes: false\n" in p.read_text()


def test_mand_upgrade_writes_a_ship_rows_one_word_when_as_its_list_and_the_shipper_reads_the_same(team, capsys):
    """A ship.yml row's `when` is a list of facts read by core.selection `decide` (STK-3627); the one word of the first
    form reads as its list already. The upgrade writes each as that list, comments kept, and the rows read the same."""
    work, d, git = team
    p = work / ".mandately" / "ship.yml"
    text = ("# `when: rolled` in a comment stays\npreflight:\n  runs:\n    - {name: smoke, run: s.sh, limit_s: 30, "
            "wait_min: 5,\n       when: rolled}   # rolled only\ndeploy:\n  steps:\n    - {job: deploy, is: success, "
            "when: nothing}\n    - {job: alerts, is: success, when: [rolled]}\nsmoke:\n  - url: https://x.example.com\n"
            "    when: rolled\n")
    p.write_text(text)
    git("add", ".")
    git("commit", "--quiet", "-m", "ship rows")
    before = policy.load(p.parent).ship
    line = ("Rules: .mandately/ship.yml says `when` in one word on 3 rows, such as `when: rolled`. A row's `when` is a "
            "list of facts now, which can also name a repository or a deploy workflow, and your rules already read the "
            "one word so.")
    rc, out, _ = mand(capsys, work, d)
    assert rc == 0 and line in out and "run mand upgrade --apply." in out and p.read_text() == text
    rc, out, _ = mand(capsys, work, d, "--apply")
    assert rc == 0 and "Rules: wrote the `when` of 3 rows in .mandately/ship.yml as a list, comments kept." in out
    assert p.read_text() == text.replace("when: rolled}", "when: [rolled]}").replace(
        "when: nothing}", "when: [nothing]}").replace("    when: rolled\n", "    when: [rolled]\n")
    assert p.read_text().startswith("# `when: rolled` in a comment stays\n") and "]}   # rolled only\n" in p.read_text()
    assert policy.load(p.parent).ship == before
    assert git("status", "--porcelain").split() == ["M", ".mandately/ship.yml"]
    rc, out, _ = mand(capsys, work, d)
    assert rc == 0 and "in one word" not in out


def test_mand_upgrade_writes_first_form_notice_rules_as_rows_that_push_and_hold_the_same(team, capsys):
    """A notice rule is a row read by core.selection `decide` since STK-3633: `route` is `then`, `kind` a `when` fact.
    The first form reads so already; the upgrade writes each rule as its row, flow or block, comments kept, the board's
    `writes: true` beside it too, and the rules read the same."""
    from mandately.cli import local
    from mandately.core import notify
    work, d, git = team
    p = work / ".mandately" / "connections.yml"
    text = ("board:\n  kind: multica\n  workspace: wexby\n  writes: true\ngit:\n  kind: github\n"
            "notify:\n  kind: slack   # the chat's kind stays\n  webhook: SLACK_WEBHOOK_URL\n  rules:\n"
            "    # route: push in a comment stays\n"
            "    - {id: prod, route: push, kind: incident.*, match: '\\(probe\\)', why: prod is down}   # paged\n"
            "    - {id: clock, route: push, kind: '*.silent', every_h: 6, why: a clock stopped}\n"
            "    - {id: rest, route: hold, kind: '*', why: everything else}\n"
            "    - id: asks\n      route: hold\n      kind: ask\n      why: the board tells them\n"
            "    - {id: said, then: push, when: [kind_job.said], why: already a row}\n"
            "alerts:\n  - kind: probe\n    probes: [{url: https://x.example.com, name: X}]\n")
    p.write_text(text)
    git("add", ".")
    git("commit", "--quiet", "-m", "first form")
    before = notify.settings(local.load_connections(p.parent)["notify"]).rules
    line = ("Rules: connections.yml gives 4 notice rules in the first form, `route` and `kind`. A rule is a row now, "
            "`when` and `then`, such as `when: [kind_incident.*], then: push`, and your rules already read the first "
            "form so.")
    rc, out, _ = mand(capsys, work, d)
    assert rc == 0 and line in out and "run mand upgrade --apply." in out and p.read_text() == text
    rc, out, _ = mand(capsys, work, d, "--apply")
    assert rc == 0 and "Rules: wrote 4 notice rules in connections.yml as rows, `when` and `then`, comments kept." in out
    got = p.read_text()
    assert "  kind: slack   # the chat's kind stays\n" in got and "    # route: push in a comment stays\n" in got
    assert "    - {id: prod, when: [kind_incident.*], then: push, match: '\\(probe\\)', why: prod is down}   # paged\n" \
        in got
    assert "    - {id: clock, when: [kind_*.silent], then: push, every_h: 6, why: a clock stopped}\n" in got
    assert "    - {id: rest, when: [], then: hold, why: everything else}\n" in got
    assert "    - id: asks\n      then: hold\n      when: [kind_ask]\n" in got and "  - kind: probe\n" in got
    assert "  writes:\n    asks: true\n" in got           # the board's writes, in the same pass
    assert notify.settings(local.load_connections(p.parent)["notify"]).rules == before
    assert git("status", "--porcelain").split() == ["M", ".mandately/connections.yml"]
    rc, out, _ = mand(capsys, work, d)
    assert rc == 0 and "first form" not in out


def test_the_private_packs_notice_rules_as_rows_route_every_notice_as_their_first_form(tmp_path):
    """The operating team's own rules in the first form (`tests/own/rules`) and written as rows by `mand upgrade` decide
    every notice kind the same, over the texts its rules match and some they do not."""
    from mandately.adapters.base import NOTICE_KINDS, Notice
    from mandately.cli import local, upgrade
    from mandately.core import notify
    from conftest import private_pack
    folder = private_pack()
    text, rows, n = upgrade.notify_rows(folder)
    shutil.copytree(folder, tmp_path / "rules")
    (tmp_path / "rules" / local.CONNECTIONS).write_text(rows)
    old = notify.settings(local.load_connections(folder)["notify"])
    new = notify.settings(local.load_connections(tmp_path / "rules")["notify"])
    assert n == len(old.rules) and "route:" not in rows.split("\nnotify:", 1)[1].split("\nalerts:", 1)[0]
    texts = ["Incident: Prod api unreachable fired (probe).", "Resolved: X stopped firing (probe). Write ...",
             "Incident: main of a/b is red (sev 2, main) since ...", "Incident: API 5xx fired (critical, grafana).",
             "Incident: Disk fired (warning, grafana). It stopped again at ...", "Incident: E fired (error, sentry).",
             "Incident: S fired (warning, sentry).", "Hygiene, urgent: x", "Hygiene: y", "Restart idle: z",
             "facts-daily: no credential for x", "facts stale: spend", "facts check: a panel",
             "Daily lean-host step", "Weekly board backup kept, with a part SKIPPED", "WX-1 waits for a `go`.", ""]
    for kind in NOTICE_KINDS:
        for t in texts:
            a, b = notify.decide(Notice("k", kind, t), old.rules), notify.decide(Notice("k", kind, t), new.rules)
            assert (a.id, a.route, a.every_h, a.quiet) == (b.id, b.route, b.every_h, b.quiet), (kind, t)


def _pre_ui15_playbooks() -> str:
    """The default pack's playbooks.yml as a team copied it before UI15: the playbook named `feature`, with a stage line
    and a rework line that name it too, and comments around each."""
    text = (PACKS / "default" / "playbooks.yml").read_text()
    assert text.count("\n  epic:\n") == 1 and "\n      turns_on: []\n" in text
    text = text.replace("\n  epic:\n", "\n  feature:\n").replace(
        "\n      turns_on: []\n", "\n      turns_on: [feature.design]   # feature.design: kept\n", 1)
    return text + "zoom:\n  rework: {window: 20, change: 0.28, feature: 0.34}   # the feature line\n"


OLD_STAGES = """# The optional phases each stage of a product turns on by default.
stages:
  new_development: []   # nothing extra
  business_as_usual: [check, switch_on]
  retire: []
"""


def _pre_projects_playbooks() -> str:
    """The default pack's playbooks.yml as a team copied it before STK-3055: the optional phases per stage in a
    `stages` mapping, with a comment above it, and the key after it as it was."""
    text = (PACKS / "default" / "playbooks.yml").read_text()
    start, end = text.index("projects:\n"), text.index("# Optional: the roll-up")
    return text[:start] + OLD_STAGES + text[end:]


def test_mand_upgrade_renames_the_playbook_feature_to_epic_keeping_comments_and_the_kind(team, capsys):
    """UI15 (STK-3071): a team's playbooks.yml that names the playbook `feature` loads as `epic` already; the upgrade
    shows the note, and with --apply writes the new name in the playbook, its stages and its rework line."""
    work, d, git = team
    p = work / ".mandately" / "playbooks.yml"
    old = _pre_ui15_playbooks()
    p.write_text(old)
    git("add", ".")
    git("commit", "--quiet", "-m", "playbooks before UI15")
    assert list(policy.load(work / ".mandately").playbooks.playbooks).count("epic") == 1
    line = ("Rules: .mandately/playbooks.yml names the playbook `feature`. It is called `epic` now, and your rules "
            "already read it so. Applying renames it in the playbook, its stages and its rework line, comments kept. "
            "The kind of work `feature` keeps its name.")
    rc, out, _ = mand(capsys, work, d)
    assert rc == 0 and line in out and "run mand upgrade --apply." in out and p.read_text() == old
    rc, out, _ = mand(capsys, work, d, "--apply")
    assert rc == 0 and "Rules: renamed the playbook `feature` to `epic` in .mandately/playbooks.yml" in out
    new = p.read_text()
    assert new == (old.replace("\n  feature:\n", "\n  epic:\n")
                   .replace("turns_on: [feature.design]   # feature.design: kept",
                            "turns_on: [epic.design]   # feature.design: kept")
                   .replace("feature: 0.34}   # the feature line", "epic: 0.34}   # the feature line"))
    assert "kinds: [feature, defect, risk, debt]" in new
    assert yaml.safe_load(new)["playbooks"].keys() == yaml.safe_load(old)["playbooks"].keys() - {"feature"} | {"epic"}
    assert git("status", "--porcelain").split() == ["M", ".mandately/playbooks.yml"]
    assert list(policy.load(work / ".mandately").playbooks.playbooks).count("epic") == 1
    rc, out, _ = mand(capsys, work, d)
    assert rc == 0 and "`feature`" not in out and "mand upgrade --apply" not in out
    rc, out, _ = mand(capsys, work, d, "--apply")
    assert rc == 0 and "renamed the playbook" not in out and p.read_text() == new


def test_mand_upgrade_writes_an_old_stages_mapping_as_projects_and_it_loads_the_same(team, capsys):
    """STK-3055: a team's playbooks.yml with the old `stages` mapping loads as `projects` already; the upgrade shows the
    note, and with --apply writes `projects` in the mapping's place, the comment above it and the rest as they were."""
    work, d, git = team
    p = work / ".mandately" / "playbooks.yml"
    old = _pre_projects_playbooks()
    p.write_text(old)
    git("add", ".")
    git("commit", "--quiet", "-m", "playbooks before STK-3055")
    before = policy.load(work / ".mandately").playbooks
    rc, out, _ = mand(capsys, work, d)
    assert rc == 0 and "Rules: .mandately/playbooks.yml names the phases each stage turns on in `stages`." in out
    assert "names the playbook `feature`" not in out and "run mand upgrade --apply." in out and p.read_text() == old
    rc, out, _ = mand(capsys, work, d, "--apply")
    assert rc == 0 and "Rules: wrote `stages` as `projects` in .mandately/playbooks.yml" in out
    assert "renamed the playbook" not in out
    new = p.read_text()
    assert new == old.replace(OLD_STAGES.split("\n", 1)[1], (
        "projects:                 # a project's stages as a path (STK-3055), with the default pack's exit words\n"
        "  stages:\n"
        "    - name: new_development\n      exit: [live]\n      who: {\"*\": owner}\n      turns_on: []\n"
        "    - name: business_as_usual\n      exit: [retire]\n      who: {\"*\": owner}\n"
        "      turns_on: [check, switch_on]\n"
        "    - name: retire\n      turns_on: []\n"))
    assert "# The optional phases each stage of a product turns on by default.\nprojects:" in new
    after = policy.load(work / ".mandately").playbooks
    assert after.projects == before.projects and yaml.safe_load(new)["projects"] == \
        yaml.safe_load((PACKS / "default" / "playbooks.yml").read_text())["projects"]
    rc, out, _ = mand(capsys, work, d)
    assert rc == 0 and "`stages`" not in out and "mand upgrade --apply" not in out


def test_mand_upgrade_refuses_a_playbooks_file_with_both_names_and_changes_nothing(team, capsys):
    work, d, git = team
    p = work / ".mandately" / "playbooks.yml"
    text = (PACKS / "default" / "playbooks.yml").read_text() + "zoom:\n  rework: {feature: 0.3, epic: 0.3}\n"
    p.write_text(text)
    rc, out, err = mand(capsys, work, d, "--apply")
    assert rc == 1 and "zoom.rework.feature and zoom.rework.epic are both here" in err
    assert p.read_text() == text


def test_mand_upgrade_shows_the_change_then_applies_it_and_never_commits(team, capsys, schema_next, format_next):
    work, d, git = team
    head, before = git("rev-parse", "HEAD"), (d / "ledger.db").read_bytes()
    rc, out, _ = mand(capsys, work, d)
    assert rc == 0
    assert f"Ledger: schema 3. Applying migrates it to schema {NEXT}, in {int(NEXT) - 3} steps." in out
    assert re.search(r"Rules: .*lifecycle\.yml.* are in an older format\. Applying rewrites them in format " + str(RULES_NEXT),
                     out)
    assert "run mand upgrade --apply." in out
    assert (d / "ledger.db").read_bytes() == before and git("status", "--porcelain") == ""    # a dry run by default

    rc, out, _ = mand(capsys, work, d, "--apply")
    assert rc == 0
    assert f"Ledger: migrated from schema 3 to schema {NEXT}. It holds 3 rows, 8 transitions and 3 erased entries" in out
    assert "The chain still holds." in out and "Nothing was committed. Open a pull request" in out
    assert git("rev-parse", "HEAD") == head
    assert sorted(git("status", "--porcelain").split()) == sorted(
        ["M"] * 5 + [f".mandately/{n}" for n in policy.FORMATTED if n not in AFTER_PRE])
    led = SQLiteLedger(d / "ledger.db")
    got = MAKE.read(led, policy.load(work / ".mandately"))
    got["transitions"] = carried(led, got["transitions"])
    same_as_pre(got, NEXT, keys=ALL[:-1])
    assert policy.load(work / ".mandately").retention == {"request": 30, "run": 90}
    led.db.close()
    rc, out, _ = mand(capsys, work, d)
    assert "Nothing to migrate." in out and "Nothing to rewrite." in out


def test_mand_upgrade_refuses_a_newer_ledger_or_newer_rules_before_changing_anything(team, capsys):
    work, d, git = team
    con = sqlite3.connect(d / "ledger.db")
    con.execute("UPDATE meta SET value = '9' WHERE key = 'schema'")
    con.commit()
    con.close()
    rc, _, err = mand(capsys, work, d, "--apply")
    assert rc == 1 and "mand upgrade: This SQLite ledger is at schema 9, newer than this Mandately" in err
    con = sqlite3.connect(d / "ledger.db")
    con.execute("UPDATE meta SET value = '3' WHERE key = 'schema'")
    con.commit()
    con.close()
    p = work / ".mandately" / "people.yml"
    p.write_text(yamledit.put(p.read_text(), (policy.FORMAT,), 7))
    rc, _, err = mand(capsys, work, d, "--apply")
    assert rc == 1 and "Your rules are newer than this Mandately: people.yml: `format` is 7" in err


# --- the docs ------------------------------------------------------------------------------------------------------
def test_the_upgrade_page_has_a_row_for_the_schema_and_format_this_code_writes():
    """docs/reference/changelog.md, each version's row: moving SCHEMA_VERSION or RULES_FORMAT needs its row."""
    text = (ROOT / "docs" / "reference" / "changelog.md").read_text()
    rows = re.findall(r"^\| (\d+\.\d+\.\d+) \| (\d+) \| (\d+) \|", text, re.M)
    assert rows and rows[0][0] == "0.1.0"                # the first version
    assert any(s == ledger.SCHEMA_VERSION and f == str(policy.RULES_FORMAT) for _, s, f in rows), rows


# --- Postgres ----------------------------------------------------------------------------------------------------
def _postgres_copy(tmp_path, postgres_dsn):
    """A Postgres ledger holding the fixture as the pre-release would: copied from it at schema 3. (dsn, the SQLite
    copy)."""
    from mandately.adapters.postgres import PostgresLedger, copy_from_sqlite
    d = state(tmp_path)
    src, dsn = SQLiteLedger(d / "ledger.db"), postgres_dsn()
    dst = PostgresLedger(dsn)
    copy_from_sqlite(src, dst)
    dst.close()
    src.db.close()
    return dsn


def test_postgres_holds_the_pre_release_ledger_with_nothing_lost(tmp_path, postgres_dsn):
    from mandately.adapters.postgres import PostgresLedger, upgrade
    dsn = _postgres_copy(tmp_path, postgres_dsn)
    assert upgrade(dsn) == []                           # current: nothing to do
    led = PostgresLedger(dsn)
    same_as_pre(reading(led, tmp_path / "rules"), ledger.SCHEMA_VERSION)
    led.close()


def test_postgres_takes_the_real_step_to_4_only_when_asked_filling_data_with_the_chain_kept(tmp_path, postgres_dsn,
                                                                                             schema_next):
    """STK-3335: a Postgres ledger at schema 3 (the pre-release's) gains `data`, filled from each event id, on `upgrade`
    alone."""
    from mandately.adapters import postgres
    schema_next[:] = list(REAL)
    with pytest.MonkeyPatch.context() as m:
        m.setattr(ledger, "SCHEMA_VERSION", "4")
        m.setattr(postgres, "SCHEMA_VERSION", "4")
        dsn = _postgres_copy(tmp_path, postgres_dsn)
    import psycopg
    with psycopg.connect(dsn) as con:                   # as the pre-release holds it: no `data`, schema 3
        con.execute("ALTER TABLE transitions DROP COLUMN data")
        con.execute("UPDATE meta SET value = '3' WHERE key = 'schema'")
    with pytest.MonkeyPatch.context() as m:
        m.setattr(ledger, "SCHEMA_VERSION", "4")
        m.setattr(postgres, "SCHEMA_VERSION", "4")
        with pytest.raises(SchemaMismatch, match=r"schema 3, and this Mandately reads schema 4\. Upgrade it once"):
            postgres.PostgresLedger(dsn)                # never on open
        assert postgres.upgrade(dsn) == [4] and postgres.upgrade(dsn) == []
        led = postgres.PostgresLedger(dsn)
        same_as_pre(reading(led, tmp_path / "rules"), "4")
        assert any(t.data for t in led.transitions())
        led.close()
    with psycopg.connect(dsn) as con, pytest.raises(psycopg.errors.NotNullViolation):   # an old writer: refused
        con.execute("INSERT INTO transitions (row_id, at, to_state, actor, actor_type, event, verdict, rule, reason, "
                    "hash) VALUES ('board:WX-1', '2026-11-19T18:00:00+00:00', 'todo', 'ann', 'person', 'c-9', "
                    "'proceed', 'command.go', '', 'x')")


def test_postgres_upgrades_only_when_asked_and_keeps_everything(tmp_path, postgres_dsn, schema_next):
    from mandately.adapters.postgres import PostgresLedger, upgrade
    schema_next[:] = list(REAL)
    with pytest.MonkeyPatch.context() as m:
        from mandately.adapters import postgres
        m.setattr(ledger, "SCHEMA_VERSION", HEAD)
        m.setattr(postgres, "SCHEMA_VERSION", HEAD)
        dsn = _postgres_copy(tmp_path, postgres_dsn)
    schema_next[:] = [*REAL, STEP_NEXT]
    with pytest.raises(SchemaMismatch, match=rf"schema {HEAD}, and this Mandately reads schema {NEXT}\. Upgrade it once"):
        PostgresLedger(dsn)                             # never on open
    assert upgrade(dsn) == [int(NEXT)]
    assert upgrade(dsn) == []
    led = PostgresLedger(dsn)
    same_as_pre(reading(led, tmp_path / "rules"), NEXT)
    assert led.db.execute("SELECT note FROM rows LIMIT 1").fetchone() == (None,)
    led.close()


def test_postgres_undoes_a_step_that_fails_part_way(tmp_path, postgres_dsn, schema_next):
    from mandately.adapters import postgres
    schema_next[:] = list(REAL)
    with pytest.MonkeyPatch.context() as m:
        m.setattr(ledger, "SCHEMA_VERSION", HEAD)
        m.setattr(postgres, "SCHEMA_VERSION", HEAD)
        dsn = _postgres_copy(tmp_path, postgres_dsn)
    schema_next[:] = [*REAL, migrations.Step(int(NEXT), sqlite=_failing, postgres=_failing)]
    with pytest.raises(migrations.MigrationError, match=f"still at schema {HEAD}"):
        postgres.upgrade(dsn)
    schema_next[:] = [*REAL, migrations.Step(int(NEXT), sql=("DELETE FROM meta WHERE key LIKE 'cursor:%'",))]
    with pytest.raises(migrations.MigrationError, match="the cursors or marks changed"):
        postgres.upgrade(dsn)
    with pytest.MonkeyPatch.context() as m:
        m.setattr(ledger, "SCHEMA_VERSION", HEAD)
        m.setattr(postgres, "SCHEMA_VERSION", HEAD)
        led = postgres.PostgresLedger(dsn)
        same_as_pre(reading(led, tmp_path / "rules"), HEAD)
        assert led.db.execute("SELECT to_regclass('half_done')").fetchone() == (None,)
        led.close()


def test_postgres_refuses_a_ledger_newer_than_the_code_and_upgrade_refuses_it_too(tmp_path, postgres_dsn):
    from mandately.adapters.postgres import PostgresLedger, upgrade
    dsn = _postgres_copy(tmp_path, postgres_dsn)
    led = PostgresLedger(dsn)
    led.db.execute("UPDATE meta SET value = '9' WHERE key = 'schema'")
    led.close()
    for open_or_upgrade in (PostgresLedger, upgrade):
        with pytest.raises(SchemaMismatch, match=rf"schema 9, newer than this Mandately, which reads schema "
                                                 rf"{ledger.SCHEMA_VERSION}"):
            open_or_upgrade(dsn)
    import psycopg
    with psycopg.connect(dsn) as con:
        assert con.execute("SELECT value FROM meta WHERE key = 'schema'").fetchone() == ("9",)

