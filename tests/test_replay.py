"""`mand replay` (core.replay, cli/replay.py, STK-3625): one decision table read old against new over a signed export of a
ledger, record by record. The fixture ledger is the loop breaker's case (tests/test_loop_breaker.py) cut down: the
Conductor started 8 times on STK-1, 5 minutes apart, its breaker tripped at the 6th run, and STK-2 closed and removed
by retention, so the export holds one erased entry the replay steps over."""
from __future__ import annotations

import json
import shutil
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from mandately import cli
from mandately.core import policy, replay
from mandately.core.ledger import Row, SQLiteLedger, Transition
from mandately.evidence import chain, export

ROOT = Path(__file__).resolve().parents[1]
PACK = ROOT / "src" / "mandately" / "packs" / "default"
T = datetime(2026, 11, 14, 23, 0, tzinfo=timezone.utc)
TRIP_AT = T + timedelta(minutes=26)         # the 6th run's start
LOOPING = "reactions.looping"


def fixture_ledger(path: Path) -> SQLiteLedger:
    led = SQLiteLedger(path)

    def row(rid, kind, at, state="open", **kw):
        led.put(Row(id=rid, kind=kind, state=state, opened=at, updated=at, **kw))

    row("board:STK-1", "request", T, "in_progress")
    row("board:STK-2", "request", T, "done", closed=T)
    led.record(Transition("board:STK-1", T, "in_progress", "ann", "person", event="e1"))
    led.record(Transition("board:STK-2", T, "done", "ann", "person", event="e2"))
    for k in range(8):
        at = T + timedelta(minutes=5 * k + 1)
        row(f"run:r{k}", "run", at, closed=at + timedelta(minutes=1),
            data={"agent": "agent-conductor", "request": "STK-1"})
    led.record(Transition("board:STK-1", TRIP_AT + timedelta(seconds=30), "in_progress", "mandately", "bot",
                          from_state="in_progress", event=f"loop@{TRIP_AT.isoformat()}#{LOOPING}#agent-conductor#"
                          "Conductor", rule="reactions.tripped",
                          data={"at": TRIP_AT.isoformat(), "row": LOOPING, "agent": "agent-conductor",
                                "name": "Conductor"}))
    assert led.erase("board:STK-2", Transition("board:STK-2", T + timedelta(hours=2), "erased", "mandately", "bot",
                                               rule="retention.erased")) == [2]
    return led


@pytest.fixture
def exported(tmp_path) -> Path:
    led = fixture_ledger(tmp_path / "live.db")
    export.write(led, tmp_path / "export", "wexby-labs", now=T + timedelta(hours=3))
    return tmp_path / "export"


@pytest.fixture
def rules(tmp_path) -> Path:
    d = tmp_path / "rules"
    shutil.copytree(PACK, d)
    return d


def test_the_copy_holds_every_row_and_entry_and_steps_over_the_erased_one(exported, tmp_path):
    live = fixture_ledger(tmp_path / "again.db")
    led, counts = replay.load(exported, tmp_path / "copy.db")
    assert counts == {"rows": 9, "transitions": 3, "erased": 1, "exported_at": (T + timedelta(hours=3)).isoformat()}
    assert chain.verify(led.chain()) == []
    assert list(led.chain()) == list(live.chain())                  # each seq, hash and erased entry as it was
    assert isinstance(dict(led.chain())[2], chain.Erased)
    assert [r.id for r in led.rows()] == [r.id for r in live.rows()] and led.get("board:STK-2") is None
    assert led.get("run:r3").data == {"agent": "agent-conductor", "request": "STK-1"}


def test_an_export_changed_after_it_was_written_is_refused(exported, tmp_path):
    body = exported / export.BODY
    body.write_text(body.read_text().replace('"in_progress"', '"done"', 1))
    with pytest.raises(replay.ReplayError, match="does not verify"):
        replay.load(exported, tmp_path / "copy.db")


def test_the_loop_reader_reads_each_run_as_the_breaker_did_just_before_it_started(exported, rules, tmp_path):
    from mandately.core import policy
    led, _ = replay.load(exported, tmp_path / "copy.db")
    got = {d["record"]: d for d in replay.TABLES["loop"](policy.load(rules), led)}
    other = [got[f"STK-1 agent-conductor run run:r{k} row *"] for k in range(8)]
    assert [d["verdict"] for d in other] == ["act"] * 6 + ["trip"] * 2           # a 6th run within 60 minutes trips
    assert other[6]["holds"] == {"over_line": True, "reset": False, "tripped": False}
    assert other[0]["at"] == (T + timedelta(minutes=1) - replay.JUST_BEFORE).isoformat()
    # the trip of `reactions.looping` is on the record from 23:26:30: the 7th and 8th run read it, the 6th does not
    stood = {k: d for k, d in got.items() if k.endswith(f"row {LOOPING}")}
    assert sorted(stood) == [f"STK-1 agent-conductor run run:r{k} row {LOOPING}" for k in (6, 7)]
    assert {d["verdict"] for d in stood.values()} == {"stopped"}
    assert len(got) == 10


def checkout_at_head(tmp_path, edit=None) -> tuple[Path, str]:
    """A git checkout whose one commit holds this checkout's `src/mandately`: the old side at the same code, or as
    `edit` changes it (given the copy's `mandately` folder) to stand for an older commit."""
    repo = tmp_path / "mandately"
    shutil.copytree(ROOT / "src" / "mandately", repo / "src" / "mandately",
                    ignore=shutil.ignore_patterns("__pycache__"))
    if edit is not None:
        edit(repo / "src" / "mandately")
    for args in (["init", "-q"], ["add", "src"],
                 ["-c", "user.name=t", "-c", "user.email=t@t.test", "commit", "-q", "-m", "the same code"]):
        subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)
    sha = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"], check=True, capture_output=True,
                         text=True).stdout.strip()
    return repo, sha


def test_the_loop_table_at_the_same_code_on_both_sides_gives_no_difference(exported, rules, tmp_path, capsys):
    repo, sha = checkout_at_head(tmp_path)
    code = cli.main(["replay", str(exported), "--table", "loop", "--at", sha[:8], "--code", str(repo),
                     "--rules", str(rules)])
    out = capsys.readouterr().out.splitlines()
    assert code == 0, out
    assert out[0] == ("Replayed the loop table on the export of 15 November 2026 at 02:00 UTC: 9 rows and 3 "
                      "transitions, 1 entry removed by retention and stepped over.")
    assert out[1] == f"Old: {sha[:8]} in {repo}. New: {ROOT / 'src'}."
    assert out[-1] == "10 records: 10 the same, 0 different."
    assert not [ln for ln in out if "no reader" in ln]           # the old side read it with its own replay.py


def test_each_record_that_differs_is_named_old_against_new_with_its_holds(exported, rules, tmp_path, capsys):
    repo, sha = checkout_at_head(tmp_path)
    old = tmp_path / "old-rules"
    shutil.copytree(rules, old)
    sel = old / "selection.yml"
    assert "loop: {runs: 5, window_min: 60}" in sel.read_text()
    sel.write_text(sel.read_text().replace("loop: {runs: 5, window_min: 60}", "loop: {runs: 2, window_min: 60}"))
    code = cli.main(["replay", str(exported), "--table", "loop", "--at", sha, "--code", str(repo), "--rules",
                     str(rules), "--old-rules", str(old), "--json"])
    got = json.loads(capsys.readouterr().out)
    assert code == 1
    assert (got["records"], got["same"], len(got["differences"])) == (10, 7, 3)
    first = got["differences"][0]
    assert first["record"] == "STK-1 agent-conductor run run:r3 row *"
    assert (first["old"]["verdict"], first["old"]["holds"]["over_line"]) == ("trip", True)
    assert (first["new"]["verdict"], first["new"]["holds"]["over_line"]) == ("act", False)

    assert cli.main(["replay", str(exported), "--table", "loop", "--at", sha, "--code", str(repo), "--rules",
                     str(rules), "--old-rules", str(old)]) == 1
    out = capsys.readouterr().out.splitlines()
    at = (T + timedelta(minutes=16) - replay.JUST_BEFORE).isoformat()
    i = out.index(f"  STK-1 agent-conductor run run:r3 row *, {at}")
    assert out[i + 1].startswith("    old: trip (over_line yes, reset no, tripped no): Started too often")
    assert out[i + 2] == "    new: act (over_line no, reset no, tripped no): The rest wakes as its rule says"
    assert out[-1] == "10 records: 7 the same, 3 different."


def test_a_commit_the_checkout_lacks_and_a_table_with_no_reader_are_said(exported, rules, tmp_path, capsys):
    repo, sha = checkout_at_head(tmp_path)
    assert cli.main(["replay", str(exported), "--table", "loop", "--at", "main", "--code", str(repo)]) == 2
    assert "main is not a commit" in capsys.readouterr().err
    assert cli.main(["replay", str(exported), "--table", "loop", "--at", "0" * 40, "--code", str(repo),
                     "--rules", str(rules)]) == 1
    assert f"{repo} holds no commit {'0' * 40}" in capsys.readouterr().err
    assert cli.main(["replay", str(exported), "--table", "nothing", "--at", sha, "--code", str(repo),
                     "--rules", str(rules)]) == 2
    assert f"No reader for the nothing table. Tables: {', '.join(sorted(replay.TABLES))}." in capsys.readouterr().err


def test_the_shift_reader_reads_each_trigger_on_every_incident_and_item(rules, tmp_path):
    """The default pack's `sev1` on an export: an open critical incident raises it, a resolved one has reached its
    exit, and a warning or an item reads `none`."""
    from mandately.core import policy
    live = SQLiteLedger(tmp_path / "live.db")
    for rid, state, severity in (("incident:a", "firing", "critical"), ("incident:b", "resolved", "critical"),
                                 ("incident:c", "firing", "warning")):
        live.put(Row(id=rid, kind="incident", state=state, opened=T, updated=T, data={"severity": severity}))
    live.put(Row(id="board:STK-1", kind="request", state="todo", opened=T, updated=T))
    live.record(Transition("board:STK-1", T, "todo", "ann", "person", event="e1"))
    export.write(live, tmp_path / "export", "wexby-labs", now=T + timedelta(hours=1))
    led, _ = replay.load(tmp_path / "export", tmp_path / "copy.db")
    got = {d["record"]: (d["verdict"], d["row"]) for d in replay.TABLES["shift"](policy.load(rules), led)}
    assert got == {"sev1 incident:a": ("raise", "sev1"), "sev1 incident:b": ("end", "sev1"),
                   "sev1 incident:c": ("none", "sev1"), "sev1 STK-1": ("none", "sev1")}


def test_the_ship_reader_reads_each_deploy_on_the_ledger_both_ways(rules, tmp_path):
    """ship.yml's rows as each deploy reads them (STK-3627): a train's places and the deployments the git connection
    reported, the one a place names by that place's workflow, each read as rolled and as rolling nothing."""
    from mandately.core import policy
    from test_ship_when import NEW
    led = SQLiteLedger(tmp_path / "live.db")
    places = {"wx/api (deploy.yml)": {"repo": "wx/api", "deploy": "git:wx/api/deployments/1"},
              "wx/api (app.yml)": {"repo": "wx/api"}}
    led.put(Row(id="mandately:train/t1", kind="ship", state="shipped", opened=T, updated=T,
                data={"via": "train", "repos": places}))
    for n, at in ((1, T + timedelta(minutes=5)), (2, T + timedelta(minutes=9))):
        led.put(Row(id=f"git:wx/api/deployments/{n}", kind="ship", state="success", opened=at, updated=at,
                    data={"via": "deployment", "repo": "wx/api"}))
    (rules / "ship.yml").write_text(NEW)
    got = {d["record"]: (json.loads(d["verdict"]), d["holds"]["deploy"])
           for d in replay.TABLES["ship"](policy.load(rules), led)}
    rolled = {"steps": [0, 2], "smoke": [0, 1], "runs": [0], "inputs_read": True, "candidate": 1}
    assert got["mandately:train/t1 wx/api (deploy.yml) rolled"] == got["git:wx/api/deployments/1 rolled"] \
        == (rolled, "deploy.yml")
    assert got["git:wx/api/deployments/1 nothing"][0] == {**rolled, "steps": [1, 2], "smoke": [1], "runs": []}
    assert got["mandately:train/t1 wx/api (app.yml) rolled"] == (
        {"steps": [2], "smoke": [0], "runs": [], "inputs_read": False, "candidate": 0}, "app.yml")
    assert got["git:wx/api/deployments/2 rolled"] == (
        {"steps": [2], "smoke": [0], "runs": [], "inputs_read": False, "candidate": 1}, None)
    assert len(got) == 8


def test_the_notify_reader_routes_every_notice_the_rows_make_by_the_rules_folders_rows(tmp_path, rules):
    """connections.yml `notify` read on the notices an export's rows make (STK-3633): an ask, an incident's firing and
    its resolve, and the breaker's trip, each with the deciding rule and its timing; one no row holds is `other`."""
    from mandately.core import policy
    live = fixture_ledger(tmp_path / "live.db")
    live.put(Row(id="board:STK-1/asks/e1", kind="ask", state="answered", opened=T, updated=T, refs=["board:STK-1"],
                 data={"needs": "go"}))
    live.put(Row(id="incident:grafana:disk@1", kind="incident", state="resolved", opened=T, updated=T,
                 data={"key": "disk", "name": "Disk", "severity": "warning", "source": "grafana"}))
    export.write(live, tmp_path / "export", "wexby-labs", now=T + timedelta(hours=3))
    led, _ = replay.load(tmp_path / "export", tmp_path / "copy.db")
    with (rules / "connections.yml").open("w") as f:
        f.write("board:\n  kind: multica\n  workspace: wexby\nnotify:\n  kind: slack\n  rules:\n"
                "    - {id: asks, when: [kind_ask], then: hold, why: the board tells them}\n"
                "    - {id: loops, when: [kind_run.loop], match: '^Conductor was started', then: push, every_h: 1, "
                "why: a loop}\n")
    got = {d["record"]: (d["verdict"], d["holds"]["rule"], d["holds"]["every_h"])
           for d in replay.TABLES["notify"](policy.load(rules), led, rules)}
    assert got == {"ask:board:STK-1/asks/e1": ("hold", "asks", None),
                   "incident.opened:incident:grafana:disk@1:0": ("push", "other", 6.0),
                   "incident.resolved:incident:grafana:disk@1:0": ("push", "other", 6.0),
                   f"run.loop:STK-1:{LOOPING}:agent-conductor:{TRIP_AT.isoformat()}": ("push", "loops", 1.0)}


FINDING = "checks:serves_outcome:STK-2:outcomes:0123456789ab"
ASKED = ("serves_outcome STK-2 outcomes", "serves_outcome", {"serves_outcome": 1})


def plan_checks_ledger(path: Path) -> SQLiteLedger:
    """A request whose plan's one item was cancelled: its plan change, and the finding the ledger recorded, with the
    data core.checks `record` gives it."""
    live = SQLiteLedger(path)
    item = {"key": "STK-3", "title": "a build", "role": "Planner", "order": 1, "after": None}
    for key, state, data in (("STK-3", "cancelled", {"parent": "STK-2"}), ("STK-2", "todo", {"plan": [item]})):
        live.put(Row(id=f"board:{key}", kind="request", state=state, opened=T, updated=T,
                     closed=T if state == "cancelled" else None,
                     data={"creator": "ann", "route": {"start": "alone"}, "metadata": {}, **data}))
        live.record(Transition(f"board:{key}", T, state, "ann", "person", event=f"{key}:filed"))
    live.record(Transition("board:STK-2", T, "todo", "agent-planner", "agent", event="c1#plan", rule="plan.filed"))
    live.record(Transition("board:STK-2", T, "todo", "mandately", "bot", event=FINDING, verdict="ask",
                           rule="checks.serves_outcome@1",
                           data={"check": "serves_outcome", "request": "STK-2", "subject": "outcomes"}))
    return live


def test_the_plan_checks_reader_reads_each_plan_change_each_recorded_finding_and_the_pass(rules, tmp_path):
    """A request whose plan's one item was cancelled: its plan change, the finding the ledger recorded and the pass at
    the export's last change each read the check's one ask."""
    from mandately.core import policy
    live = plan_checks_ledger(tmp_path / "live.db")
    export.write(live, tmp_path / "export", "wexby-labs", now=T + timedelta(hours=1))
    led, _ = replay.load(tmp_path / "export", tmp_path / "copy.db")
    got = {d["record"]: (d["verdict"], d["row"], d["holds"])
           for d in replay.TABLES["plan_checks"](policy.load(rules), led)}
    assert got == {"STK-2 c1#plan": ASKED, f"STK-2 {FINDING}": ASKED, "pass": ASKED}


def test_the_plan_checks_reader_reads_a_finding_s_request_from_its_data_never_its_event_id(rules, tmp_path):
    """STK-3335: the request of a recorded finding is its data's: the same once the finding's id says nothing, and on
    a ledger from before schema 4, whose data the step to 4 filled from the id. A side whose engine predates data has
    its own plan_checks reader, and reads none with this one."""
    from types import SimpleNamespace

    from mandately.core import policy
    from conftest import aged
    pol, live = policy.load(rules), plan_checks_ledger(tmp_path / "live.db")

    def read(led) -> list:
        return sorted((d["record"].split(" ", 1)[0], d["verdict"]) for d in replay.TABLES["plan_checks"](pol, led))
    want = [("STK-2", ASKED[0])] * 2 + [("pass", ASKED[0])]
    assert read(live) == want
    assert read(aged(live, tmp_path / "old.db")) == want
    live.db.execute("UPDATE transitions SET event = 'x:' || seq WHERE rule LIKE 'checks.%'")
    assert read(live) == want
    assert replay._found_for(SimpleNamespace(event=FINDING, rule="checks.serves_outcome@1")) is None
    assert replay._found_for(SimpleNamespace(event="c1#plan", rule="checks.x@1", data={})) is None


# --- the class tables (STK-3333): auto_candidate, autogo and zoom ----------------------------------------------------
def class_ledger(path: Path) -> SQLiteLedger:
    """A request of each class, filed in backlog, one proposed for release, and a control issue on which `autogo D+C`
    and `autoship D` stood."""
    from mandately.core import control
    led = SQLiteLedger(path)
    for n, klass in enumerate("ABCDE", 1):
        led.put(Row(id=f"board:STK-{n}", kind="request", state="backlog", opened=T, updated=T, impact=klass,
                    data={"title": f"STK-{n}: work", "project": "Mandately", "metadata": {
                        "impact": klass, "ledger_kind": "request", "host_session": "false"}}))
        led.record(Transition(f"board:STK-{n}", T, "backlog", "ann", "person", event=f"filed{n}"))
    led.record(Transition("board:STK-4", T + timedelta(minutes=5), "backlog", "mandately", "bot", from_state="backlog",
                          event="p4", verdict="record", rule="selection.auto_candidate.proposed"))
    led.put(Row(id="board:STK-9", kind="request", state="todo", opened=T, updated=T, data={"title": "Control"}))
    for m, (rule, level) in enumerate(((control.AUTOGO, "D+C"), (control.AUTOSHIP, "D")), 1):
        led.record(Transition("board:STK-9", T + timedelta(minutes=m), "todo", "ann", "person", from_state="todo",
                              event=f"c{m}#control:{rule.removeprefix('control.')}={level}", verdict="proceed",
                              rule=rule, data={"base": f"c{m}", "level": level}))      # as core.control `track`
    return led


@pytest.mark.parametrize("table", ["auto_candidate", "autogo", "zoom"])
def test_each_class_table_reads_the_same_on_both_sides_and_its_old_facts_pair_with_the_new(tmp_path, capsys, table):
    from conftest import private_pack
    own = private_pack()                    # the operating team's rows: a skip where they are absent
    export.write(class_ledger(tmp_path / "live.db"), tmp_path / "export", "wexby-labs", now=T + timedelta(hours=1))
    old = tmp_path / "old-rules"
    shutil.copytree(own, old)
    sel = old / "selection.yml"
    sel.write_text(sel.read_text().replace("[delegation_on, impact_alone]", "[delegation_de, impact_de]")
                   .replace("[impact_on_word]", "[impact_abc]")        # the rows as they were before STK-3333,
                   .replace(f"\nformat: {policy.RULES_FORMAT}\n", "\nformat: 1\n"))   # in the format that named them
    repo, sha = checkout_at_head(tmp_path)
    code = cli.main(["replay", str(tmp_path / "export"), "--table", table, "--at", sha, "--code", str(repo),
                     "--rules", str(own), "--old-rules", str(old), "--json"])
    got = json.loads(capsys.readouterr().out)
    assert code == 0 and got["differences"] == [] and got["records"] == {"auto_candidate": 6 + 1, "autogo": 10,
                                                                          "zoom": 6}[table], got


def test_stk_4278_the_export_carries_the_runs_marks_and_the_copy_reads_live_at_from_them(tmp_path):
    """STK-4170: the host's export held no marks, so `marks('runs:')` was {} in a replay and a Mandately change's
    `live_at` None (STK-4168 and STK-4129 read it so). The export carries the `runs:` marks (evidence.export MARKS), the
    copy `mand replay` loads keeps them, and `live_at` reads as on the stack; another mark stays out."""
    from mandately.core import waits
    led = fixture_ledger(tmp_path / "live.db")
    merged = T + timedelta(minutes=50)
    led.put(Row(id="git:acme/mandately#507", kind="land", state="merged", opened=T, updated=merged, closed=merged,
                refs=["board:STK-1"], data={"repo": "acme/mandately", "issue": "STK-1", "merged_sha": "2fa56fc8" + "0" * 32}))
    mark = json.dumps({"commit": "2fa56fc8", "at": (merged + timedelta(minutes=5)).isoformat()})
    led.set_mark("runs:acme/mandately", mark)
    led.set_mark("notify:team:STK-1", json.dumps({"text": "a person's words"}))
    export.write(led, tmp_path / "export", "wexby-labs", now=T + timedelta(hours=3))
    assert json.loads((tmp_path / "export" / export.BODY).read_text())["marks"] == {"runs:acme/mandately": mark}
    assert export.verify(tmp_path / "export", None) == []
    copy, _ = replay.load(tmp_path / "export", tmp_path / "copy.db")
    assert copy.marks("runs:") == {"runs:acme/mandately": mark} and copy.marks("notify:") == {}
    assert waits.live_at("STK-1", copy) == merged + timedelta(minutes=5)
    assert waits.live_at("STK-1", replay.AsOf(copy, T + timedelta(hours=3))) == merged + timedelta(minutes=5)


def test_an_export_made_before_the_marks_still_verifies_and_loads_with_none(exported, tmp_path):
    """An export written before STK-4278 has no `marks` key: it verifies as before and the copy holds no mark."""
    body = exported / export.BODY
    doc = json.loads(body.read_text())
    assert doc.pop("marks") == {}
    data = export._json(doc)
    body.write_bytes(data)
    manifest = json.loads((exported / export.MANIFEST).read_text())
    (exported / export.MANIFEST).write_bytes(export._json({**manifest, "body_sha256": export._sha(data)}))
    copy, _ = replay.load(exported, tmp_path / "copy.db")
    assert copy.marks("") == {}
    doc["marks"] = {"runs:x": 1}                                      # not a mark's text: not an export
    data = export._json(doc)
    body.write_bytes(data)
    (exported / export.MANIFEST).write_bytes(export._json({**manifest, "body_sha256": export._sha(data)}))
    assert export.verify(exported, None) == [f"{export.BODY} is not readable as an export: it changed after export"]


def test_the_repeats_reader_files_each_class_once_read_again_from_no_request(rules, tmp_path, monkeypatch):
    """STK-5238: `mand replay --table repeats` lists the requests the rows would file, by class: `machine_held` on work
    in review and on built work, each found on two passes, files two; the request the stack filed is not read."""
    from mandately.core import health, repeats
    from test_repeats import seen
    pol = policy.load(rules)
    live = SQLiteLedger(tmp_path / "live.db")
    review, built = (health.held_by("request", s, []) for s in ("in_review", "built"))
    for h, units in ((0, ("board:STK-1", "board:STK-2")), (2, ()), (4, ("board:STK-3", "board:STK-4")), (6, ())):
        seen(pol, live, monkeypatch, T + timedelta(hours=h), *units, kind="machine_held",
             causes={u: review if u in ("board:STK-1", "board:STK-3") else built for u in units})
    live.put(Row(id="repeat:machine_held/1", kind=repeats.KIND, state=repeats.OPEN, opened=T, updated=T,
                 data={"kind": "machine_held", "round": 1, "issue": "STK-90", "told": T.isoformat(),
                       "told_at": T.isoformat()}))
    export.write(live, tmp_path / "export", "wexby-labs", now=T + timedelta(hours=7))
    led, _ = replay.load(tmp_path / "export", tmp_path / "copy.db")
    got = list(replay.TABLES["repeats"](pol, replay.Snapshot(led)))
    assert sorted(d["record"] for d in got) == sorted([f"repeat:{review}", f"repeat:{built}"])
    assert {d["holds"]["title"] for d in got} == {f"A finding keeps coming back: machine_held ({c}), 2 times in 14 days"
                                                   for c in (review, built)}
