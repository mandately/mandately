"""Settings > You, Setup check, Upgrade and Files (ui/src/screens/settings/, cli/settings.py): its tests, its place in the menu
and its rows of the headless check (cli/page.py)."""
from __future__ import annotations

import contextlib
import datetime
import http.server
import json
import re
import shutil
import sqlite3
import threading
import time
import warnings
from datetime import timedelta
from pathlib import Path

import pytest

from mandately.cli import admin
from mandately.cli import ready as ready_cli
from mandately.core import policy
from mandately.core.ledger import SCHEMA_VERSION, SQLiteLedger
from mandately.core.schema import DIR as SCHEMAS
from mandately.core import lines as core_lines
from mandately.core import setup_check as core_setup_check
from mandately.core import stack_reads
from stack_page import (HISTORY_CONTROL, SCHEMES, WIDTHS, _call, _Frames, _git,  # noqa: F401 - fixtures
                        _lifecycle_edit, _listed, _shots, _slug, _team_rules, _until, form_at, made_weeks, on_laptop,
                        repo, scenario, scenario_files, server)
from test_signin import ENV, call, current, multica, sign_in  # noqa: F401 - fixtures

PLACES = {"area:you": ("Settings", "You", 10), "area:setup-check": ("Setup", "Setup check", 10),      # the settings menu's
          "area:upgrade": ("Setup", "Upgrade", 30), "area:files": ("Setup", "Files", 40)}                 # (STK-5188)
FRAMED = {**{v: ("Settings", _listed("Settings")) for v in ("area:you", "area:upgrade", "area:files")},
          "area:setup-check": ("Settings", _listed("Settings"))}
FRAMED_AT = {"area:you": 290, "area:upgrade": 300, "area:files": 305, "area:setup-check": 320}


# --- Settings > You, Setup check, Upgrade and Files (STK-3735, the canvas's AppSetup and AppSettings' You line) -------
# Setup check: each piece in mand ready's order from a test ready record, the first missing with its fix and its rule.
# Upgrade: the ledger's move and each rewritten file's diff from a test migration, read-only. Files: every file with
# whose it is, its schema, its versions and its docs, as the menu's list held them. You: the person's own sessions, a
# sign-out of one, what reaches them and from which rule. Then each screen in the inventory's "Settings" scenarios.
SETTINGS_CONNECTIONS = (f"board:\n  kind: multica\n  workspace: wexby\n  control: {HISTORY_CONTROL}\n  writes: true\n"
                        "git:\n  kind: github\n  repos: [wexby/api]\n"
                        "notify:\n  kind: slack\n  webhook: SLACK_WEBHOOK_URL\n  quiet: {from: \"20:00\", until: \"08:00\"}\n"
                        "  rules:\n    - {id: prod, route: push, kind: incident.*, why: prod is down}\n")


P = ready_cli.Piece


STACK_CHECK = [P("multica", "Multica", "ok", "workspace wexby"), P("merge_check", "The merge check on main", "missing",
               "main does not require it", "Make main require it in Integrations.")]


@pytest.fixture
def settings_srv(tmp_path, monkeypatch, multica):  # noqa: F811
    """The stack's page over the default pack with test_reads' people and SETTINGS_CONNECTIONS, an empty ledger in the
    watch's state folder, and a setup check that answers STACK_CHECK when the page runs it (`ran` counts the runs)."""
    work = _team_rules(tmp_path, monkeypatch, {"connections.yml": SETTINGS_CONNECTIONS})
    state = tmp_path / "state"
    state.mkdir()
    ran: list[int] = []
    srv = admin.serve_team(work, state / "ui-rules", "127.0.0.1:0", {**ENV, "MULTICA_SERVER_URL": multica.url},
                           announce=lambda _: None, ledger=lambda: SQLiteLedger(state / "ledger.db"), state=state,
                           ready=lambda: ran.append(1) or STACK_CHECK)
    srv.ledger, srv.ran, srv.work, srv.env = state / "ledger.db", ran, work, {**ENV, "MULTICA_SERVER_URL": multica.url}
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv
    srv.shutdown()
    srv.server_close()


def test_the_pages_own_setup_check_runs_in_the_watchs_state_folder_or_a_scratch_one(tmp_path, monkeypatch):
    """Without a `ready` of its own, the page runs cli/ready.py `check` (admin `_check`): in the watch's state folder,
    or a scratch folder that goes when the check ends."""
    ran = []
    monkeypatch.setattr(ready_cli, "check", lambda root, state, env: ran.append((root, state, state.is_dir())) or
                        STACK_CHECK)
    assert admin._check(tmp_path, tmp_path / "state") == admin._check(tmp_path, None) == STACK_CHECK
    (root, state, made), (_, scratch, there) = ran
    assert (root, state, made, there, scratch.exists()) == (tmp_path, tmp_path / "state", False, True, False)


@contextlib.contextmanager
def _served(srv, ledger):
    """Another server over `srv`'s rules and the ledger `ledger()` opens: the stack after a restart, or one whose store
    does not answer."""
    other = admin.serve_team(srv.work, srv.ledger.parent / "ui-rules-2", "127.0.0.1:0", srv.env,
                             announce=lambda _: None, ledger=ledger)
    threading.Thread(target=other.serve_forever, daemon=True).start()
    try:
        yield other
    finally:
        other.shutdown()
        other.server_close()


def test_setup_check_reads_each_piece_in_mand_readys_order_with_the_first_missing_its_fix_and_rule(settings_srv):
    now = datetime.datetime.now(datetime.timezone.utc)
    led = SQLiteLedger(settings_srv.ledger)
    try:
        ready_cli.record(led, [P("multica", "Multica", "ok", "workspace wexby"),
                               P("signin", "Claude Code's sign-in", "unread", "no daemon runs on this machine",
                                 "Run mand ready on the daemon's machine."),
                               P("wake", "The wake hook", "missing", "not in Claude Code's settings", "Run mand wake install.",
                                 command="mand wake install"),
                               P("schedule", "The schedule", "missing", "nothing runs your jobs", "Run mand schedule install."),
                               P("zones", "Zones", "note", "no zones", "Add .mandately/zones.yml by pull request.")],
                         "daemon-box", now - timedelta(minutes=5))
        ready_cli.record(led, [P("signin", "Claude Code's sign-in", "ok", "proven")], "daemon-box", now, part="signin")
    finally:
        led.db.close()
    h, _ = sign_in(settings_srv, "tok-ann")
    status, _, d = current(settings_srv, "/api/setup-check", h)
    assert status == 200 and d["as_of"] and d["can_run"] is True
    assert [p["key"] for p in d["pieces"]] == ["multica", "signin", "wake", "schedule", "zones"]  # the whole check's order
    assert [p["state"] for p in d["pieces"]] == ["ok", "ok", "missing", "missing", "note"]        # the hourly proof counts
    assert (d["have"], d["of"], d["missing"]) == (3, 5, 2)
    assert (d["first"]["key"], d["first"]["fix"], d["first"]["command"]) == ("wake", "Run mand wake install.",
                                                                              "mand wake install")
    assert {p["key"]: p["command"] for p in d["pieces"]}["zones"] == ""                       # a fix by hand: none
    assert d["first"]["rule"] == {"file": "cli/wake.py", "key": "install"}
    assert {p["key"]: p["rule"]["file"] for p in d["pieces"]}["schedule"] == "schedule.yml"
    assert all(p["rule"]["file"] and p["rule"]["key"] for p in d["pieces"])                      # every row its rule
    assert d["at"] == (now - timedelta(minutes=5)).isoformat() and d["where"] == "daemon-box"      # the whole run's time

    cara, _ = sign_in(settings_srv, "tok-cara")                        # no right: read, never run
    assert current(settings_srv, "/api/setup-check", cara)[2]["can_run"] is False
    assert call(settings_srv, "POST", "/api/ready", {"screen": "setup-check"}, headers=cara)[0] == 403
    status, _, ran = call(settings_srv, "POST", "/api/ready", {"screen": "setup-check"}, headers=h)
    assert status == 200 and settings_srv.ran == [1] and ran["reading"] is False and ran["as_of"]
    assert ran["where"] == "stack" and ran["first"]["key"] == "merge_check"                   # the stack's check is newest
    assert [p["key"] for p in ran["pieces"]][:2] == ["multica", "merge_check"]
    assert "cats" in call(settings_srv, "POST", "/api/ready", {}, headers=h)[2]                 # Integrations' as before


def test_setup_check_names_the_piece_it_could_not_read_when_nothing_is_missing():
    """A connection down (STK-3977): a check that found the board silent names it, as `mand ready` ends, never
    "Nothing is missing." beside it; a piece read where no daemon runs is no such piece."""
    from mandately.cli import settings
    at = "2026-11-19T12:00:00+00:00"
    silent = {"key": "multica", "label": "Multica", "state": "unread", "detail": "the board did not answer"}
    d = core_setup_check.listed([{"at": at, "where": "host", "pieces": [silent]}])
    assert (d["have"], d["of"], d["first"]) == (0, 1, None)
    assert d["unread"]["key"] == "multica" and d["unread"]["rule"] == {"file": "connections.yml", "key": "board"}
    assert d["says"] == "The setup check could not read Multica."
    away = {"key": "signin", "label": "Claude Code's sign-in", "state": "unread", "detail": "no daemon runs on this machine",
            "reason": "no_daemon"}
    d = core_setup_check.listed([{"at": at, "where": "stack", "pieces": [away]}])
    assert d["unread"] is None and d["says"] == "Nothing is missing."


# --- Your stack and your ledger (STK-4498): each service of mand up by its beat and rule, the ledger as mand ledger says
# it, each piece as mand ready --json gives it, and Upgrade as mand upgrade says it before --apply.
NOW = datetime.datetime(2026, 12, 2, 12, 0, tzinfo=datetime.timezone.utc)
LINKS = {"hatchet": "http://localhost:8888", "grafana": "http://localhost:3000"}


def _states(d: dict) -> dict[str, str]:
    return {x["key"]: x["state"] for x in d["services"]}


def test_the_stack_reads_each_service_up_stopped_or_waiting_by_its_rule(tmp_path):
    from mandately.cli import settings
    ago = lambda **kw: (NOW - timedelta(**kw)).isoformat()                       # noqa: E731
    kept = {"ledger": "postgres", "scheduler": {"beat": ago(minutes=1)},
            "dashboards": {"at": ago(minutes=5), "numbers": 120, "health": 1}}
    d = stack_reads.stack(kept, NOW - timedelta(minutes=15), LINKS, tmp_path, NOW)  # 15 minutes is not yet past 15
    assert [x["key"] for x in d["services"]] == ["postgres", "hatchet", "watch", "dashboards", "grafana"]   # mand up's
    assert _states(d) == {"postgres": "up", "hatchet": "up", "watch": "up", "dashboards": "up", "grafana": "address"}
    assert (d["up"], d["stopped"], d["start"], d["stop"]) == (4, [], "mand up", "mand up --stop")
    by = {x["key"]: x for x in d["services"]}
    assert by["postgres"]["at"] == NOW.isoformat() and by["hatchet"]["at"] == ago(minutes=1)
    assert by["dashboards"]["says"] == "It wrote 120 numbers and 1 health line for Grafana."
    assert (by["grafana"]["address"], by["hatchet"]["address"]) == (LINKS["grafana"], LINKS["hatchet"])
    assert {k: x["rule"] for k, x in by.items()} == {
        "postgres": {"file": "cli/local.py", "key": "open_ledger"}, "hatchet": {"file": "core/notify.py", "key": "beat"},
        "watch": {"file": "schedule.yml", "key": "limits.watch"},
        "dashboards": {"file": "schedule.yml", "key": "limits.silent"},
        "grafana": {"file": "cli/signin.py", "key": "team_from"}}
    assert d["rules"]["stop"] == {"file": "cli/up.py", "key": "stop"}

    stopped = {"ledger": "postgres", "scheduler": {"beat": ago(minutes=20), "gap": {"since": ago(minutes=20)}},
               "dashboards": {"at": ago(minutes=31), "numbers": 120, "health": 1}}
    d = stack_reads.stack(stopped, NOW - timedelta(minutes=16), LINKS, tmp_path, NOW)
    assert d["stopped"] == ["hatchet", "watch", "dashboards"] and d["up"] == 1
    by = {x["key"]: x for x in d["services"]}
    assert by["watch"]["says"] == "Its last pass is more than 15 minutes old."      # schedule.yml limits.watch
    assert by["dashboards"]["says"] == "Its last write is more than 30 minutes old."  # every 15 minutes, silent 15
    assert by["hatchet"]["since"] == ago(minutes=20)
    resumed = {**stopped, "scheduler": {"beat": ago(minutes=1), "gap": {"since": ago(minutes=20),
                                                                        "resumed": ago(minutes=1)}}}
    assert _states(stack_reads.stack(resumed, None, LINKS, tmp_path, NOW))["hatchet"] == "up"

    d = stack_reads.stack({"ledger": "sqlite"}, None, {}, tmp_path, NOW)             # nothing kept yet: waiting
    assert _states(d) == {"postgres": "not used", "hatchet": "waiting", "watch": "waiting", "dashboards": "waiting",
                          "grafana": "not named"}
    d = stack_reads.stack(None, None, LINKS, tmp_path, NOW, down=True)              # the ledger did not answer
    assert _states(d)["postgres"] == "stopped" and d["stopped"] == ["postgres"]

    (tmp_path / "schedule.yml").write_text((policy.DEFAULT_PACK / "schedule.yml").read_text().replace(
        "  watch: 15 minutes ", "  watch: 5 minutes  "))                        # the team's own limit decides
    assert _states(stack_reads.stack(kept, NOW - timedelta(minutes=6), LINKS, tmp_path, NOW))["watch"] == "stopped"


def test_setup_check_reads_the_ledger_as_mand_ledger_says_it_and_the_stack_from_what_it_keeps(settings_srv, capsys,
                                                                                               monkeypatch):
    from mandately import cli
    from mandately.core import notify, reads
    from mandately.core.ledger import Row, Transition
    monkeypatch.delenv("MANDATELY_LEDGER_URL", raising=False)
    now = datetime.datetime.now(datetime.timezone.utc)
    led = SQLiteLedger(settings_srv.ledger)
    try:
        for i in range(3):
            led.put(Row(f"board:WX-{i}", "request", "todo", now - timedelta(hours=i), now))
            led.record(Transition(f"board:WX-{i}", now - timedelta(hours=3 - i), "todo", "ann", "person", event=f"e{i}"))
        led.set_cursor("watch:board", now - timedelta(minutes=2))
        led.set_mark(reads.DASHBOARDS, json.dumps({"at": (now - timedelta(minutes=3)).isoformat(), "numbers": 40,
                                                   "health": 2}))
        led.set_mark(notify.BEAT, json.dumps({"beat": (now - timedelta(minutes=1)).isoformat()}))
    finally:
        led.db.close()
    h, _ = sign_in(settings_srv, "tok-ann")
    _, _, d = current(settings_srv, "/api/setup-check", h)
    assert cli.main(["-C", str(settings_srv.work), "ledger", "--state", str(settings_srv.ledger.parent)]) == 0
    said = capsys.readouterr().out.strip()
    led = d["ledger"]
    assert (led["store"], led["file"], led["rows"], led["transitions"]) == ("sqlite", str(settings_srv.ledger), 3, 3)
    assert said == (f"The ledger is {led['file']}. It holds {led['rows']} rows and {led['transitions']} transitions, "
                    f"the last recorded at {core_lines._at(datetime.datetime.fromisoformat(led['last']))}.")
    assert led["rule"] == {"file": "cli/report.py", "key": "cmd_ledger"}
    st = d["stack"]
    assert _states(st) == {"postgres": "not used", "hatchet": "up", "watch": "up", "dashboards": "up",
                           "grafana": "address"}
    assert {x["key"]: x["says"] for x in st["services"]}["dashboards"] == ("It wrote 40 numbers and 2 health lines "
                                                                         "for Grafana.")
    assert {x["key"]: x.get("address") for x in st["services"]}["grafana"] == ENV["GRAFANA_URL"]

    def refused():
        from mandately.cli.local import CliError
        raise CliError("Could not open the Postgres ledger (connection refused).")
    with _served(settings_srv, refused) as other:                                # Postgres down: said, never a 503
        status, _, d = call(other, "GET", "/api/setup-check", headers=sign_in(other, "tok-ann")[0])
    assert status == 200 and d["stack"]["stopped"] == ["postgres"] and d["pieces"] == [] and d["can_run"] is False
    assert d["problem"] == "Could not open the Postgres ledger (connection refused)."
    assert {x["key"]: x["says"] for x in d["stack"]["services"]}["postgres"] == "Your ledger did not answer this page."


def test_the_postgres_ledger_is_named_by_host_port_and_database_never_its_password(monkeypatch):
    from mandately.cli import settings
    for url in ("postgresql://mandately:s3cret@127.0.0.1:5433/mandately?sslmode=disable",
                "host=127.0.0.1 port=5433 dbname=mandately user=mandately password=s3cret"):
        monkeypatch.setenv("MANDATELY_LEDGER_URL", url)
        d = settings.ledger(None, "postgres", {"rows": 1, "transitions": 2, "last": None})
        assert {k: d[k] for k in ("store", "host", "port", "database")} == {"store": "postgres", "host": "127.0.0.1",
                                                                             "port": 5433, "database": "mandately"}
        assert "s3cret" not in json.dumps(d) and "user" not in d


def test_each_piece_on_setup_check_equals_mand_ready_json(settings_srv, capsys, monkeypatch):
    """`mand ready --json` run beside the stack, on its ledger: each piece the page draws is the one it printed, in its
    order, with the first one missing; the wake hook and Mandately's tools say where they run and the command there."""
    from mandately import cli
    monkeypatch.delenv("MANDATELY_LEDGER_URL", raising=False)
    monkeypatch.setattr(ready_cli, "check", lambda root, state, env, workspace=None, now=None: list(WHOLE_CHECK))
    monkeypatch.setattr(ready_cli, "Env", lambda: None)
    SQLiteLedger(settings_srv.ledger).db.close()                                # the stack's ledger, there already
    assert cli.main(["-C", str(settings_srv.work), "ready", "--json", "--state", str(settings_srv.ledger.parent)]) == 1
    said = json.loads(capsys.readouterr().out)
    h, _ = sign_in(settings_srv, "tok-ann")
    _, _, d = current(settings_srv, "/api/setup-check", h)
    fields = ("key", "label", "state", "detail", "fix", "command")
    assert [{k: p[k] for k in fields} for p in d["pieces"]] == [{k: p[k] for k in fields} for p in said["pieces"]]
    assert d["first"]["key"] == said["first_missing"] == "wake" and d["where"] == said["kept"]["where"]
    assert {p["key"]: p["runs_on"] for p in d["pieces"] if p["runs_on"]} == {
        "wake": {"on": "daemon", "command": "mand wake install"},
        "tools": {"on": "runtime", "command": "mand agents push", "runs": "mand mcp"}}


def test_upgrade_reads_as_mand_upgrade_says_it_before_apply(tmp_path, monkeypatch, capsys):
    from mandately import cli
    from mandately.cli import settings
    from mandately.core import ledger as core_ledger, migrations
    monkeypatch.delenv("MANDATELY_LEDGER_URL", raising=False)
    root, state = tmp_path / "repo", tmp_path / "state"
    folder = root / ".mandately"
    folder.mkdir(parents=True)
    state.mkdir()
    for name in ("classes.yml", "lifecycle.yml"):
        shutil.copy(policy.DEFAULT_PACK / name, folder / name)
    (folder / "connections.yml").write_text(SETTINGS_CONNECTIONS)
    SQLiteLedger(state / "ledger.db").db.close()
    head, nxt = SCHEMA_VERSION, str(int(SCHEMA_VERSION) + 1)
    monkeypatch.setattr(migrations, "STEPS", [*migrations.STEPS, migrations.Step(to=int(nxt))])   # a test migration
    monkeypatch.setattr(core_ledger, "SCHEMA_VERSION", nxt)
    fmt = policy.RULES_FORMAT + 1                                                   # and the next rules format
    monkeypatch.setattr(policy, "RULES_FORMAT", fmt)
    monkeypatch.setattr(policy, "RULES_STEPS", [*policy.RULES_STEPS, policy.RulesStep(fmt, lambda name, doc: [])])
    assert cli.main(["-C", str(root), "upgrade", "--state", str(state)]) == 0
    said = capsys.readouterr().out
    d = settings.upgrade(folder, head)
    l = d["ledger"]
    assert f"Mandately {d['version']} writes ledger schema {l['to']} and reads rules format {d['format']}." in said
    assert f"Ledger: schema {l['schema']}. Applying migrates it to schema {l['to']}, in {l['steps']} step." in said
    older = re.search(r"Rules: (.+) in \.mandately/ are in an older format", said)[1]
    assert set(re.split(r", | and ", older)) == {r["file"] for r in d["rewrites"]
                                                 if any(w.startswith("written in rules format") for w in r["what"])}
    what = {w for r in d["rewrites"] for w in r["what"]}
    assert ("turns every write of the board on with `writes: true`" in said) == \
        ("`writes: true` becomes one key for each write, each true" in what)
    assert ("notice rule in the first form" in said) == any("notice rule in the first form" in w for w in what)
    assert [n["text"].split("`")[1] for n in d["notes"] if n["rule"]["key"] == "go_paths"] == \
        re.findall(r"always asks the owner's go for `([^`]+)`", said)
    assert f"then run {d['apply']}." in said


def test_upgrade_shows_the_ledger_move_and_each_rewritten_file_with_its_diff_from_a_test_migration(tmp_path, monkeypatch):
    from mandately.cli import settings
    from mandately.core import ledger as core_ledger, migrations
    folder = tmp_path / ".mandately"
    folder.mkdir()
    for name in ("classes.yml", "lifecycle.yml"):
        shutil.copy(policy.DEFAULT_PACK / name, folder / name)
    (folder / "connections.yml").write_text(SETTINGS_CONNECTIONS)
    before = {p.name: p.read_text() for p in folder.iterdir()}
    head, nxt = SCHEMA_VERSION, str(int(SCHEMA_VERSION) + 1)
    d = settings.upgrade(folder, head)                                 # this version: the one rewrite of the board's writes
    assert (d["ledger"]["schema"], d["ledger"]["to"], d["ledger"]["steps"]) == (head, head, 0)
    assert [r["file"] for r in d["rewrites"]] == ["connections.yml"] and len(d["rewrites"][0]["what"]) == 2
    assert any(line.startswith("-") and "writes: true" in line for line in d["rewrites"][0]["diff"])
    assert [r["key"] for r in d["rewrites"][0]["rules"]] == ["board.writes", "notify.rules"]

    monkeypatch.setattr(migrations, "STEPS", [*migrations.STEPS, migrations.Step(to=int(nxt))])   # a test migration
    monkeypatch.setattr(core_ledger, "SCHEMA_VERSION", nxt)
    fmt = policy.RULES_FORMAT + 1                                                   # and the next rules format
    monkeypatch.setattr(policy, "RULES_FORMAT", fmt)
    monkeypatch.setattr(policy, "RULES_STEPS", [*policy.RULES_STEPS, policy.RulesStep(fmt, lambda name, doc: [])])
    d = settings.upgrade(folder, head)
    assert (d["ledger"]["to"], d["ledger"]["steps"], d["format"]) == (nxt, 1, fmt)
    assert d["ledger"]["rule"] == {"file": "core/migrations.py", "key": "STEPS"}
    rows = {r["file"]: r for r in d["rewrites"]}
    assert set(rows) == {"classes.yml", "connections.yml", "lifecycle.yml"}
    assert rows["classes.yml"]["what"] == [f"written in rules format {fmt}, from format {fmt - 1}"]
    assert [x for x in rows["classes.yml"]["diff"] if x[:1] in "+-" and x[:3] not in ("+++", "---")] == [
        f"-format: {fmt - 1}                 # the layout this file is written in: `mand upgrade` moves it on",
        f"+format: {fmt}                 # the layout this file is written in: `mand upgrade` moves it on"]
    assert rows["classes.yml"]["rules"] == [{"file": "core/policy.py", "key": "RULES_STEPS"}]
    assert {p.name: p.read_text() for p in folder.iterdir()} == before                          # nothing applied
    assert d["apply"] == "mand upgrade --apply" and d["problem"] == ""
    assert (d["rules"]["version"], d["rules"]["schema"]) == ({"file": "__init__.py", "key": "__version__"},   # STK-3975
                                                             {"file": "core/ledger.py", "key": "SCHEMA_VERSION"})
    assert settings.upgrade(folder, str(int(nxt) + 1))["ledger"]["newer"] is True


def _every_file(get) -> tuple[dict, list[dict]]:
    """Settings > Files read section by section (/api/files?tab=, STK-5474): the first section's read, as the plain
    address reads it, and every file of every section in order."""
    from mandately.cli import settings
    first = get("/api/files")
    rows = [f for s in first["sections"] for f in get(f"/api/files?tab={settings.tab_of(s)}")["files"]]
    return first, rows


def test_files_lists_every_rules_file_with_whose_it_is_its_schema_versions_and_docs(server, repo):
    d, listed = _every_file(lambda r: json.loads(_call(server, "GET", r)[2]))
    assert d["git"] is True and d["section"] == d["sections"][0] == "Who decides"
    assert {f["section"] for f in d["files"]} == {"Who decides"}                      # the first section's alone
    assert d["sections"] == ["Who decides", "How work moves", "Who does the work", "Connections and costs", "Other"]
    assert [f["path"] for f in listed] == [f["path"] for f in admin.Admin(repo).state()["files"]]  # the menu's list
    rows = {f["path"]: f for f in listed}
    life = rows["lifecycle.yml"]
    assert (life["in_folder"], life["schema"], life["docs"]) == (True, "admin/schemas/lifecycle.yml.json",
                                                                  admin.DOCS + "/reference/rules/lifecycle")
    assert (life["versions"]["count"], life["versions"]["last"]["subject"]) == (1, "The rules from mand init")
    assert life["from"] == {"layer": "team", "file": ".mandately/lifecycle.yml", "key": "lifecycle.yml", "set": True}
    guides = rows["guides.yml"]                                       # the default pack's applies
    assert (guides["in_folder"], guides["versions"]["count"], guides["from"]["layer"]) == (False, 0, "default pack")
    assert guides["from"]["file"] == "packs/default/guides.yml"
    assert rows["roles/planner.md"]["differs"] is True and rows["roles/planner.md"]["schema"] == "admin/schemas/role.md.json"
    assert rows["zones.yml"]["new"] is True and rows["zones.yml"]["from"]["set"] is False        # not set up
    assert [p for p, f in rows.items() if f["schema"] is None] == [p for p in rows if "/" not in p
                                                                  and not (SCHEMAS / f"{p}.json").is_file()]
    path = repo / ".mandately" / "lifecycle.yml"
    path.write_text(_lifecycle_edit(path.read_text()))
    _git(repo, "commit", "-qam", "Two hours in review")
    again = {f["path"]: f for f in _every_file(lambda r: json.loads(_call(server, "GET", r)[2]))[1]}["lifecycle.yml"]
    assert (again["versions"]["count"], again["versions"]["last"]["subject"]) == (2, "Two hours in review")
    head = json.loads(_call(server, "GET", "/api/file-head?path=lifecycle.yml")[2])     # its page's header: its row alone
    assert head["files"] == [again] and head["capabilities"]["roles"]
    assert _call(server, "GET", "/api/file-head?path=nothing.yml")[0] == 404


# --- Files: each file's form from its schema, where each key is changed, guides.yml, the pull request (STK-4074) --------
@pytest.fixture
def files_srv(tmp_path, monkeypatch, multica):  # noqa: F811
    """The stack's page over the default pack with test_reads' people, guides.yml left out of the folder (the default
    pack's applies) and a second version of lifecycle.yml, with a git connection that opens a pull request of one file
    (test_proposals' Forge): `srv.forge.opened` holds what it opened."""
    from test_proposals import REPO, Forge
    work = _team_rules(tmp_path, monkeypatch, {"connections.yml": SETTINGS_CONNECTIONS})
    (work / ".mandately" / "guides.yml").unlink()
    life = work / ".mandately" / "lifecycle.yml"
    life.write_text(_lifecycle_edit(life.read_text()))
    _git(work, "commit", "--quiet", "-am", "Two hours in review, and the default pack's guides")
    _git(work, "push", "--quiet", "origin", "HEAD:main")
    state = tmp_path / "state"
    state.mkdir()
    forge, lock = Forge(), threading.Lock()
    srv = admin.serve_team(work, state / "ui-rules", "127.0.0.1:0", {**ENV, "MULTICA_SERVER_URL": multica.url},
                           announce=lambda _: None, ledger=lambda: SQLiteLedger(state / "ledger.db"),
                           git=lambda: (forge, REPO, lock))
    srv.forge, srv.work = forge, work
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv
    srv.shutdown()
    srv.server_close()


def _state_files(frames) -> list[str]:
    """The rules files the page's own read of /api/state lists, as it loads the screen shown now: the shell reads the
    state on a load, and `_Frames.show` moves inside the app once a page is on it, so the screen is loaded again."""
    frames.answers.clear()
    frames.page.reload()
    frames.page.locator("[data-main][data-shown] .studio h1").wait_for()
    frames._quiet()
    return next([f["path"] for f in frames.body(a)["files"]] for a in frames.answers if a.url.split("?")[0].endswith("/api/state"))


def _files_tab(main, section: str):
    """Settings > Files' section by its tab (STK-4287's final sweep: one section at a time, its tab in `?tab=`)."""
    main.locator(f"[data-file-tab='{section}']").click()
    main.locator(f"[data-file-section='{section}']").wait_for()
    return main.locator(f"[data-file-section='{section}']")


def _files_listed(main) -> list[str]:
    """Every file Settings > Files lists, tab by tab in order, then its first tab again."""
    tabs = main.locator("[data-file-tab]").evaluate_all("els => els.map((e) => e.dataset.fileTab)")
    shown = [f for s in tabs for f in _files_tab(main, s).locator("[data-open-file]").all_inner_texts()]
    _files_tab(main, tabs[0])
    return shown


def _leaves(node: dict, at: tuple = ()) -> list[tuple]:
    """Every key a schema reaches at its ends, a row's part as `[]` (cli/admin.py `schema_kids`, as `placed` walks)."""
    kids = admin.schema_kids(node)
    return [at] if not kids or len(at) > 8 else [x for k, v in kids.items() for x in _leaves(v, (*at, k))]


def test_files_only_is_the_registrys_complement_each_key_of_each_schema_held_or_files_only_never_both():
    """Guard 5.4 as Files reads it: each key every schema reaches is held by a screen's field (cli/admin.py `FIELDS`;
    two screens may hold one, as `review_rounds` on Company and Flows > Pull requests) or named Files only once
    (`placed`), with why where a screen gives one (`FILES_ONLY`): a part a screen names Files only under a key one of
    its fields draws whole (a state's `close_to` under Flows > Pull requests' state row) is Files only, a key named Files
    only with fields below it is the key alone (`shift.yml` `triggers.[]`, a new trigger), and a key no screen names is
    Files only whole only where no field reaches inside it. A key is read by its place in the schema (`canonical`), as
    guard 5.4 reads it, so no key a screen holds is "no screen holds it yet" (STK-4357: 59 were, the rows registered as
    `*`, connections.yml's one-source `alerts` and `spend`, and every role's, agent's and skill's front matter)."""
    from mandately.cli import settings
    from mandately.core import schema as core_schema
    for name in core_schema.names():
        file = {"role.md": "roles/builder.md", "agent.md": "agents/builder.md",
                "skill.md": "skills/testing/SKILL.md"}.get(name, name)
        got = settings.placed(file)
        held = [admin.canonical(name, x["path"]) for x in got["held"]]
        only = [tuple(x["path"]) for x in got["files_only"]]
        registered = admin.KIND_FILES.get(name, name)
        assert [tuple(x["path"]) for x in got["held"]] == [f.key for _, f in admin.FIELDS if f.file == registered], name
        for leaf in _leaves(core_schema.expanded(name)):           # the deepest key that reaches it decides it
            covers = sorted({c for c in held + only if leaf[:len(c)] == c}, key=len)
            assert covers, (name, leaf)
            assert covers[-1] in held or only.count(covers[-1]) == 1, (name, leaf, covers)
        assert [x["key"] for x in got["files_only"] if x["why"] == settings.YET] == [], name
        assert {x["key"]: x["why"] for x in got["files_only"]}.items() >= \
            {".".join(admin.canonical(name, k.split("."))): why for (f, k), why in admin.FILES_ONLY.items()
             if f == registered}.items()
    ship = settings.placed("ship.yml")
    assert [x["key"] for x in ship["files_only"]] == ["format", "planes.[].name", "preflight.runs.[].when",
                                                      "deploy.steps.[].when", "smoke.[].json", "smoke.[].when"]
    life = {x["key"]: x["why"] for x in settings.placed("lifecycle.yml")["files_only"]}
    assert life["format"] == "the file's layout, which `mand upgrade` writes"
    assert life["ship"] == admin.FILES_ONLY[("lifecycle.yml", "ship")] != settings.YET      # guard 5.4: each says why
    assert settings.placed("README.md") == {}


def test_files_keys_reads_each_keys_layer_line_its_screens_and_files_only(files_srv):
    h, _ = sign_in(files_srv, "tok-bo")
    status, _, d = current(files_srv, "/api/files/keys?path=classes.yml", h)
    assert status == 200 and d["schema"] == "admin/schemas/classes.yml.json"
    keys = {k["key"]: k for k in d["keys"]}
    assert list(keys) == list(admin.schema("classes.yml")["properties"])          # the schema's own order
    rounds = keys["review_rounds"]
    assert rounds["line"] == "Mandately's own default · core/policy.py · ROUNDS"    # as the setting pattern says it
    assert rounds["held"] == [{"place": "area:company:classes", "screen": "company", "section": "classes",   # two screens
                               "view": "area:company"},
                              {"place": "area:flows-pull-requests", "screen": "flowrules", "section": "",
                               "view": "area:flows-pull-requests"}] and rounds["whole"] is True
    assert rounds["files_only"] == []
    assert keys["classes"]["line"] == "team · classes.yml · classes · this one counts"
    assert (keys["format"]["shown"], keys["format"]["held"]) == (False, [])
    fmt = {"key": "format", "path": ["format"], "why": "the file's layout, which `mand upgrade` writes"}
    assert keys["format"]["files_only"] == [fmt] and d["files_only"] == [fmt]
    assert (d["rules"]["held"], d["rules"]["files_only"]) == ({"file": "cli/page.py", "key": "Screen.fields"},
                                                              {"file": "cli/admin.py", "key": "FILES_ONLY"})
    ship = {k["key"]: k for k in current(files_srv, "/api/files/keys?path=ship.yml", h)[2]["keys"]}
    assert ship["planes"]["whole"] is False and [x["key"] for x in ship["planes"]["files_only"]] == ["planes.[].name"]
    assert ship["planes"]["held"][0]["place"] == "area:flows-ships"
    guides = current(files_srv, "/api/files/keys?path=guides.yml", h)[2]          # the default pack's applies
    assert guides["keys"][0]["line"] == "the default pack · packs/default/guides.yml · guides"
    starter = admin.FILES_ONLY[("guides.yml", "guides.[].starter")]          # each guide on Company > Guides (STK-5766)
    assert guides["files_only"] == [{"key": "guides.[].starter", "path": ["guides", "[]", "starter"], "why": starter}]
    role = current(files_srv, "/api/files/keys?path=roles/builder.md", h)[2]       # a role's front matter
    assert {k["key"]: k["line"] for k in role["keys"]}["may"] == "team · roles/builder.md · may · this one counts"
    assert current(files_srv, "/api/files/keys?path=README.md", h)[0] == 404
    assert current(files_srv, "/api/files/keys?path=../x.yml", h)[0] == 400
    rows = {f["path"]: f for f in _every_file(lambda r: current(files_srv, r, h)[2])[1]}
    assert [x["place"] for x in rows["people.yml"]["screens"]] == ["area:company:people"]
    assert [x["place"] for x in rows["guides.yml"]["screens"]] == ["area:company:guides"]            # STK-5766
    assert rows["ship.yml"]["files_only"] == 6
    assert [x["place"] for x in rows["playbooks.yml"]["screens"]] == ["flow:request", "area:flows-projects"]   # STK-4066
    assert [x["place"] for x in rows["lifecycle.yml"]["screens"]] == ["area:company:words", "area:flows-pull-requests",
                                                                      "area:flows-incidents", "flow:request", "area:inbox",
                                                                      "area:loops", "area:record:retention"]   # STK-4066, STK-4070, STK-5766
    assert rows["guides.yml"]["in_folder"] is False


def test_the_default_packs_file_is_written_into_the_folder_as_a_pull_request_and_a_moved_file_is_refused(files_srv):
    """Write it into your folder: the default pack's text unchanged, as one pull request that adds the file; and a file
    changed on disk since the page read it opens nothing."""
    h, _ = sign_in(files_srv, "tok-bo")
    pack = (policy.DEFAULT_PACK / "guides.yml").read_text()
    status, _, pr = call(files_srv, "POST", "/api/pull-request", {"files": [{"path": "guides.yml", "hash": None,
                                                                            "create": pack}], "title": "Add guides.yml"}, h)
    assert status == 200, pr
    assert pr["files"][0]["path"] == "guides.yml" and files_srv.forge.opened[0]["path"] == ".mandately/guides.yml"
    assert files_srv.forge.opened[0]["text"] == pack
    status, _, got = call(files_srv, "POST", "/api/pull-request", {"files": [{"path": "guides.yml", "hash": None,
                                                                             "text": pack}], "title": "x"}, h)
    assert status == 400 and got["error"] == "The draft changes nothing, so there is no pull request to open."
    f = current(files_srv, "/api/file?path=lifecycle.yml", h)[2]
    assert f["schema_file"] == "admin/schemas/lifecycle.yml.json"
    status, _, got = call(files_srv, "POST", "/api/pull-request", {"files": [{"path": "lifecycle.yml",
                                                                             "hash": admin.digest("an older text"),
                                                                             "text": f["text"] + "# x\n"}],
                                                                   "title": "x"}, h)
    assert status == 409 and "changed on disk since this page read it" in got["error"]
    assert len(files_srv.forge.opened) == 1


def test_a_files_page_reads_its_header_and_each_section_on_its_own(files_srv):
    """A rules file's page (STK-5474): its header is its row of the Files list, and each section reads its own part of
    the file, so the text, the default pack's and the versions are read only as their section opens; the text's read
    carries the default pack's only where the folder has no copy, as the page starts from it."""
    from mandately.cli import settings
    h, _ = sign_in(files_srv, "tok-bo")
    whole = current(files_srv, "/api/file?path=lifecycle.yml", h)[2]
    for route, keys in settings.FILE_PARTS.items():
        status, _, got = current(files_srv, f"{route}?path=lifecycle.yml", h)
        assert status == 200, (route, got)
        if keys:
            assert got == {"path": "lifecycle.yml", **{k: whole[k] for k in keys},
                           **({"pack_text": None} if route == "/api/file-text" else {})}, route
    assert current(files_srv, "/api/file-head?path=lifecycle.yml", h)[2]["files"][0]["versions"]["count"] == 2
    guides = current(files_srv, "/api/file-text?path=guides.yml", h)[2]          # the default pack's applies
    assert (guides["in_folder"], guides["text"]) == (False, None)
    assert guides["pack_text"] == (policy.DEFAULT_PACK / "guides.yml").read_text()
    assert current(files_srv, "/api/file-form?path=../x.yml", h)[0] == 400


@pytest.mark.parametrize("width,scheme", [(1280, "light"), (1280, "dark"), (400, "light"), (400, "dark")])
def test_files_form_its_keys_lines_a_change_as_a_pull_request_and_guides(files_srv, browser, tmp_path, width, scheme):
    """Files at 400 and 1280 px, light and dark (STK-4074): the list with the screens that hold each file's keys;
    classes.yml's form, each key with its layer line, the screen that holds it, or Files only, and
    `format` named under it; playbooks.yml's form, a change's one line under its key, then a pull request; people.yml's
    check refusing a value, naming the file's schema; lifecycle.yml's version diff; guides.yml, the default pack's, with a starter's path and
    Write it into your folder."""
    files_srv.name, files_srv.token = "Rules on", "tok-bo"
    frames = _Frames(files_srv, browser, width, scheme, _shots(tmp_path))
    p, main, wrong = frames.page, frames.page.locator("[data-main]"), {}
    whole = (width, scheme) == (1280, "light")                      # the clicks once; each frame at all four

    def framed(name):
        frames._quiet()
        wrong[name] = frames.check("area:files")
        frames.save(f"files-{name}")
    try:
        frames.show("area:files")
        assert main.locator("[data-file-tab]").evaluate_all("els => els.map((e) => e.dataset.fileTab)") == [
            "Who decides", "How work moves", "Who does the work", "Connections and costs", "Other"]
        assert _files_listed(main) == _state_files(frames)                # each section a tab, every file in one
        assert main.locator("[data-file-section]").count() == 1
        assert main.locator("[data-file='people.yml'] [data-held]").all_inner_texts() == ["Settings > Company > People and rights"]
        _files_tab(main, "How work moves")
        assert "?tab=how-work-moves" in p.url
        assert main.locator("[data-file='ship.yml'] [data-held]").all_inner_texts() == ["Flows > Ships"]
        assert main.locator("[data-file='ship.yml'] [data-files-only]").inner_text() == "Files only: 6"
        assert main.locator("[data-file='playbooks.yml'] .set-held").inner_text() == \
            "Its keys on Flows > Issues, Flows > Projects; 6 keys here only."            # STK-4066, STK-5766
        _files_tab(main, "Connections and costs")
        assert main.locator("[data-file='guides.yml'] .set-held").inner_text() == \
            "Its keys on Settings > Company > Guides; 1 key here only."                  # STK-5766
        _files_tab(main, "Who decides")
        framed("list")
        frames.show("file:classes.yml")
        form_at(main, "root.review_rounds")                             # under More settings (STK-4287's sweep)
        _until(lambda: main.locator(".set-key[data-key='review_rounds']").count() == 1, "the keys' lines")
        rounds = main.locator(".set-key[data-key='review_rounds']")
        assert rounds.locator("[data-key-from]").inner_text() == "Mandately's own default · core/policy.py · ROUNDS"
        assert rounds.locator("[data-key-held]").inner_text() == "On Settings > Company > Impact classes, Flows > Pull requests."
        assert main.locator("[data-files-only-count]").get_attribute("data-files-only-count") == "1"
        assert main.locator("[data-files-unshown] [data-key-only='format']").inner_text() == "Files only"
        assert main.locator("[data-file-held]").inner_text().startswith("Its keys on Settings > Company > Impact classes")
        framed("classes")

        frames.show("file:playbooks.yml")                           # `default` is Flows > Issues' too (STK-4066): Files changes it
        _until(lambda: main.locator(".set-key[data-key='default']").count() == 1, "the keys' lines")
        cur = main.locator(".set-key[data-key='default']")
        assert cur.locator("[data-key-held]").inner_text() == "On Flows > Issues."
        assert cur.locator("[data-key-from]").inner_text() == "team · playbooks.yml · default · this one counts"
        assert cur.locator("[data-key-diff]").is_hidden()
        field = main.locator("[data-schemapath='root.default'] input:not(.json-editor-opt-in)").first
        field.fill("epic")
        field.blur()
        _until(lambda: cur.locator("[data-key-diff]").is_visible(), "the key's one line")
        assert cur.locator("[data-key-diff]").inner_text() == "Default playbook: change becomes epic."
        main.get_by_role("button", name="Review the change").click()
        _until(lambda: main.locator("[data-bar] .diff").count() == 1, "the change's lines")
        assert "+default: epic" in main.locator("[data-bar] .diff").inner_text()
        framed("change")
        if whole:
            main.get_by_role("button", name="Open as a pull request").click()
            main.get_by_role("button", name="Open the pull request").click()
            _until(lambda: len(files_srv.forge.opened) == 1, "the pull request")
            main.locator("[data-pr-opened]").wait_for()                 # the page says what opened, the file as merged
            assert files_srv.forge.opened[0]["path"] == ".mandately/playbooks.yml"
            assert "default: epic" in files_srv.forge.opened[0]["text"]
            frames.show("file:people.yml")                          # the check refuses a value, naming the schema
            _until(lambda: main.locator(".set-key[data-key='session_hours']").count() == 1, "the keys' lines")
            main.locator("[data-schemapath='root.session_hours'] input.json-editor-opt-in").check()   # the file leaves it out
            hours = main.locator("[data-schemapath='root.session_hours'] input:not(.json-editor-opt-in)").first
            hours.fill("3000")
            hours.blur()
            main.get_by_role("button", name="Review the change").click()
            _until(lambda: main.locator("[data-bar] .status.bad").count() == 1, "the check's refusal")
            assert "session_hours" in main.locator("[data-bar] .status.bad").inner_text()
            assert main.locator("[data-bar] [data-rule]").get_attribute("data-rule") == \
                "admin/schemas/people.yml.json properties"
            main.get_by_role("button", name="Discard").click()
            frames.show("file:lifecycle.yml")                       # a version's diff
            main.locator("[data-tab=versions]").click()               # each section a link and its own read (STK-5474)
            main.locator("button.version").first.click()
            _until(lambda: main.locator(".diff .add").count() > 0, "the version's diff")
            assert "timeout_h: 2" in main.locator(".diff").inner_text()

        frames.show("file:guides.yml")
        main.locator("[data-tab=overview]").click()
        _until(lambda: main.locator(".set-key[data-key='guides']").count() == 1, "the keys' lines")
        assert main.locator("[data-pack-applies]").count() == 1
        assert main.locator(".set-key[data-key='guides'] [data-key-from]").inner_text() == \
            "the default pack · packs/default/guides.yml · guides"
        form_at(main, "root.guides.0.starter.0.path")                    # Guides opened, the first guide's tab
        starter = main.locator("[data-schemapath='root.guides.0.starter.0.path'] input")      # a starter's path, shown
        assert starter.input_value() == "design/tokens.json" and starter.is_visible()
        framed("guides")
        if whole:
            main.locator("[data-write-pack='guides.yml']").click()
            main.get_by_role("button", name="Open the pull request").click()
            _until(lambda: len(files_srv.forge.opened) == 2, "the pack's file as a pull request")
            assert files_srv.forge.opened[1]["text"] == (policy.DEFAULT_PACK / "guides.yml").read_text()
    finally:
        p.close()
    assert {k: v for k, v in wrong.items() if v} == {}


# A help's first sentence is all Files' form shows of it until Show all (the kit's json-editor `shortHelp`, STK-4086). At 400 px the
# form's help line holds about 60 characters of Hanken Grotesk at 12.5 px (the longest of the schemas' helps that fit
# 300 to 330 px ran 57 to 63, measured in Chromium on STK-4074). Every lead is 60 or fewer; HELP_LINE is the line no
# first sentence passes, the 110 and more STK-4086 left (521 of 61 to 109 still take two lines).
HELP_LINE = 109


def _help_first() -> re.Pattern:
    """How the form cuts a help's first sentence: the app's HELP_FIRST (ui/src/lib/rules-form.ts), read from its source."""
    src = (Path(__file__).resolve().parents[2] / "ui" / "src" / "lib" / "rules-form.ts").read_text(encoding="utf-8")
    return re.compile(re.search(r"export const HELP_FIRST = /(.+)/s;", src)[1], re.S)


def _help_firsts() -> list[tuple[str, str, str]]:
    """(schema file, the key's path, the help's first sentence) for every help of the schemas, the first sentence cut as
    the form cuts it (`_help_first`)."""
    first = _help_first()
    out = []

    def walk(node, path, name):
        if isinstance(node, dict):
            if isinstance(node.get("description"), str):
                cut = first.match(node["description"])
                out.append((name, ".".join(p for p in path if p not in ("properties", "items")),
                            cut[1] if cut else node["description"]))
            for k, v in node.items():
                if k != "description":
                    walk(v, [*path, k], name)
        elif isinstance(node, list):
            for i, v in enumerate(node):
                walk(v, [*path, str(i)], name)
    for p in sorted(SCHEMAS.glob("*.json")):
        walk(json.loads(p.read_text(encoding="utf-8")), [], p.name.removesuffix(".json"))
    return out


def test_every_helps_first_sentence_on_files_form_fits_one_line_at_400_px():
    """STK-4074 (added from STK-4078): each help whose first sentence ran 110 to 290 characters opens with one plain
    line instead, the rest kept behind Show all; this lists every first sentence still over HELP_LINE."""
    firsts = _help_firsts()
    assert len(firsts) > 1000                                     # every schema's helps were read
    assert [f"{name} {at}: {len(s)}: {s}" for name, at, s in firsts if len(s) > HELP_LINE] == []
    assert [s for _, _, s in firsts if s.startswith(("Whether the departure", "Paths that always"))] == [
        "Paths that always need the owner's go.", "Whether the departure pins the commit it ships."]


# A help's rest says what its first sentence does not (STK-4074's review): no four words in a row of the first sentence
# again after it. These three say two things alike on purpose, or their rest adds to the same words.
SAID_TWICE = {("routing.yml", "seats"): "a seat's runs, then the one seat an agent's runs use",
              ("schedule.yml", "jobs.day"): "a week's default, then a month's, each `unless you say otherwise`",
              ("sensitive.yml", "known_red"): "each red check's issue, then the change that removes its entry"}


def test_no_helps_rest_says_its_first_sentence_again():
    """At 0cc873f7, 65 helps put a short first sentence before the long one they replaced, so Show all and Go to said
    each point twice; now none repeats four words of its first sentence after it."""
    first = _help_first()
    words = lambda t: re.findall(r"[a-z0-9_.<>{}/:+-]+", t.lower().replace("`", ""))           # noqa: E731
    fours = lambda ws: {tuple(ws[i:i + 4]) for i in range(len(ws) - 3)}                          # noqa: E731
    again = []

    def walk(node, path, name):
        if isinstance(node, dict):
            cut = first.match(node["description"]) if isinstance(node.get("description"), str) else None
            if cut and fours(words(cut[1])) & fours(words(node["description"][len(cut[0]):])):
                again.append((name, ".".join(p for p in path if p not in ("properties", "items"))))
            for k, v in node.items():
                if k != "description":
                    walk(v, [*path, k], name)
        elif isinstance(node, list):
            for i, v in enumerate(node):
                walk(v, [*path, str(i)], name)
    for p in sorted(SCHEMAS.glob("*.json")):
        walk(json.loads(p.read_text(encoding="utf-8")), [], p.name.removesuffix(".json"))
    assert sorted(again) == sorted(SAID_TWICE)


def test_a_people_key_is_the_teams_where_its_file_sets_it_as_core_policy_reads_the_file(tmp_path):
    """B60 (STK-3280): You reads the team's people.yml through core.policy `document`, never raw, so a key with nothing
    after it is unset there as it is for the engine, and a file that does not read is the default pack's."""
    from mandately.cli import settings
    (tmp_path / "people.yml").write_text("owner: [ann]\nsession_hours: 8\nsession_recheck_min:\n")
    assert settings._people_key(tmp_path, "session_hours") == {"layer": "team", "file": "people.yml",
                                                               "key": "session_hours", "set": True}
    assert settings._people_key(tmp_path, "session_recheck_min")["layer"] == "default pack"
    (tmp_path / "people.yml").write_text("owner: [ann\n")                   # not YAML: the default pack's
    assert settings._people_key(tmp_path, "session_hours")["file"] == "packs/default/people.yml"


def test_you_lists_the_persons_own_sessions_signs_one_out_and_names_what_reaches_them(settings_srv, server):
    here, _ = sign_in(settings_srv, "tok-ann")
    other, _ = sign_in(settings_srv, "tok-ann")                        # Ann on a second machine
    bo, _ = sign_in(settings_srv, "tok-bo")
    status, _, d = call(settings_srv, "GET", "/api/you", headers=here)
    assert status == 200 and d["signed_in"] is True and len(d["sessions"]) == 2      # her own, never Bo's
    assert [s["here"] for s in d["sessions"]].count(True) == 1
    assert all(len(s["id"]) == 12 and "token" not in s for s in d["sessions"])
    assert (d["hours"], d["recheck_min"]) == (12, 10) and d["from"]["hours"]["key"] == "session_hours"
    assert d["asks"][0]["rule"] == {"file": "people.yml", "key": "owner"}
    assert d["chat"]["quiet"] == ["20:00", "08:00"] and [r["id"] for r in d["chat"]["rules"]] == ["prod"]
    assert d["chat"]["rules"][0]["then"] == "push" and d["from"]["chat"]["layer"] == "team"
    own = d["own"]                                                    # her own settings, kept on the stack (STK-3904)
    assert (own["kept"], own["problem"], own["prefs"]["theme"], own["prefs"]["updated"]) == ("stack", "", "system", None)
    assert own["from"]["theme"] == {"layer": "you", "file": "your stack", "key": "theme", "set": False}
    assert d["rules"]["own"] == {"file": "core/prefs.py", "key": "Prefs"} and "you-store" not in admin.NOT_BUILT
    # what each holds back (STK-3956): her quiet hours the team-chat asks that wait for her, asks only nothing yet
    assert own["holds"] == {"quiet": "asks", "asks_only": None}
    assert d["rules"]["holds"] == {"file": "core/notify.py", "key": "own_quiet"}
    gone = next(s["id"] for s in d["sessions"] if not s["here"])
    bos = call(settings_srv, "GET", "/api/you", headers=bo)[2]["sessions"][0]["id"]
    assert call(settings_srv, "POST", "/api/you/sign-out", {"session": bos}, headers=here)[0] == 404   # never another's
    assert call(settings_srv, "GET", "/api/you", headers=bo)[0] == 200
    status, _, d = call(settings_srv, "POST", "/api/you/sign-out", {"session": gone}, headers=here)
    assert status == 200 and [s["here"] for s in d["sessions"]] == [True]
    assert call(settings_srv, "GET", "/api/you", headers=other)[0] == 401             # that machine signs in again
    assert call(settings_srv, "POST", "/api/you/sign-out", {"session": gone}, headers=here)[0] == 404
    cara = call(settings_srv, "GET", "/api/you", headers=sign_in(settings_srv, "tok-cara")[0])[2]
    assert cara["asks"] == [{"says": "You hold no right, so no ask waits for your word.",
                             "rule": {"file": "people.yml", "key": "roles"}}]
    status, _, data = _call(server, "GET", "/api/you")                 # mand admin on a laptop: no person, no session
    laptop = json.loads(data)
    assert status == 200 and (laptop["signed_in"], laptop["sessions"], laptop["chat"]) == (False, [], None)
    assert (laptop["own"]["kept"], laptop["own"]["prefs"]) == ("browser", None)       # the theme stays in the browser


def test_your_own_settings_survive_a_new_session_and_a_restart_and_never_touch_anothers(settings_srv):
    ann, _ = sign_in(settings_srv, "tok-ann")
    bo, _ = sign_in(settings_srv, "tok-bo")
    status, _, d = call(settings_srv, "POST", "/api/you/own", {"theme": "light", "quiet": {"from": "20:00", "until": "07:30"}},
                        headers=bo)
    assert status == 200 and d["own"]["prefs"]["theme"] == "light"
    status, _, d = call(settings_srv, "POST", "/api/you/own", {"theme": "dark", "asks_only": True}, headers=ann)
    assert status == 200 and (d["own"]["prefs"]["theme"], d["own"]["prefs"]["asks_only"]) == ("dark", True)
    assert d["own"]["from"]["theme"]["set"] is True and d["own"]["prefs"]["quiet_from"] is None   # Bo's are his
    bos = call(settings_srv, "GET", "/api/you", headers=bo)[2]["own"]["prefs"]
    assert (bos["theme"], bos["asks_only"], bos["quiet_from"], bos["quiet_until"]) == ("light", False, "20:00", "07:30")

    status, _, data = call(settings_srv, "POST", "/api/sign-in", {"token": "tok-ann"})   # a new browser: the theme on load
    assert status == 200 and data["theme"] == "dark"
    assert call(settings_srv, "GET", "/api/session", headers=bo)[2]["theme"] == "light"
    with _served(settings_srv, lambda: SQLiteLedger(settings_srv.ledger)) as again:    # the stack restarted
        h, _ = sign_in(again, "tok-ann")
        assert call(again, "GET", "/api/you", headers=h)[2]["own"]["prefs"]["theme"] == "dark"
        assert call(again, "POST", "/api/sign-in", {"token": "tok-cara"})[2]["theme"] == "system"   # none of her own
    led = SQLiteLedger(settings_srv.ledger)
    try:                                                              # her row, by the email she signs in with
        assert led.db.execute("SELECT person, theme FROM prefs ORDER BY person").fetchall() == [
            ("ann@wexby.test", "dark"), ("bo@wexby.test", "light")]
        assert led.db.execute("SELECT count(*) FROM transitions").fetchone() == (0,)      # nothing on the ledger
    finally:
        led.db.close()


def test_a_change_of_your_own_needs_the_sessions_check_and_values_that_read(settings_srv, server):
    ann, _ = sign_in(settings_srv, "tok-ann")
    bo, _ = sign_in(settings_srv, "tok-bo")
    for headers in ({"Cookie": ann["Cookie"]}, {**ann, "X-Mand-Token": bo["X-Mand-Token"]}):   # no token, or another's
        assert call(settings_srv, "POST", "/api/you/own", {"theme": "dark"}, headers=headers)[0] == 403
    assert call(settings_srv, "POST", "/api/you/own", {"theme": "dark"})[0] == 401             # signed out
    status, _, d = call(settings_srv, "POST", "/api/you/own", {"quiet": {"from": "22:00", "until": ""}}, headers=ann)
    assert status == 422 and d["error"] == "Nothing was changed. Give your quiet hours a start and an end, or clear both."
    assert call(settings_srv, "POST", "/api/you/own", {"person": "bo@wexby.test", "theme": "dark"}, headers=ann)[0] == 422
    cara, _ = sign_in(settings_srv, "tok-cara")                       # no right in people.yml: her own are hers
    assert call(settings_srv, "POST", "/api/you/own", {"theme": "dark"}, headers=cara)[0] == 200
    you = call(settings_srv, "GET", "/api/you", headers=ann)[2]["own"]["prefs"]
    assert (you["theme"], you["updated"]) == ("system", None)
    status, _, data = _call(server, "POST", "/api/you/own", {"theme": "dark"})   # mand admin on a laptop: no person
    assert status == 403 and "kept in this browser" in json.loads(data)["error"]


def test_a_store_that_does_not_answer_leaves_your_own_settings_read_only_and_says_so(settings_srv):
    from mandately.cli import settings
    from mandately.cli.local import CliError

    def gone():
        raise CliError("could not connect to server: Connection refused")

    def broken():
        raise sqlite3.OperationalError("unable to open database file")

    for opens in (gone, broken):
        with _served(settings_srv, opens) as down:
            h, _ = sign_in(down, "tok-ann")                           # the sign-in never waits on a theme
            assert call(down, "GET", "/api/session", headers=h)[2]["theme"] is None
            status, _, d = call(down, "GET", "/api/you", headers=h)
            assert status == 200 and len(d["sessions"]) == 1          # the rest of You reads as before
            assert (d["own"]["kept"], d["own"]["prefs"], d["own"]["problem"]) == ("stack", None, settings.UNANSWERED)
            assert "Connection refused" not in json.dumps(d)          # its server's words stay off the page
            status, _, d = call(down, "POST", "/api/you/own", {"theme": "dark"}, headers=h)
            assert status == 503 and d["error"] == settings.UNANSWERED_PUT


def test_a_store_that_does_not_answer_or_a_change_on_its_way_holds_the_theme_as_kept(settings_srv, browser, tmp_path):
    """The theme is read only as the switch and quiet hours are: while a change is on its way, and when the store does
    not answer, the theme's buttons are off, and a click changes neither the page nor what is kept (STK-3904 review)."""
    theme = "document.documentElement.getAttribute('data-theme')"
    settings_srv.name, settings_srv.token = "Rules on", "tok-ann"
    frames = _Frames(settings_srv, browser, 1280, "light", [tmp_path])
    p, main, held = frames.page, frames.page.locator("[data-main]"), []
    try:
        frames.show("area:you")
        p.route("**/api/you/own", lambda route: held.append(route))  # the change waits on its way
        main.get_by_role("radio", name="Dark").click()
        _until(lambda: p.wait_for_timeout(20) or held, "the change on its way")
        buttons = main.locator("[data-you-theme] [role=radio]")
        assert buttons.evaluate_all("bs => bs.map((b) => b.disabled)") == [True, True, True]
        assert main.locator("[data-you-theme] [role=radiogroup]").get_attribute("aria-disabled") == "true"
        main.get_by_role("radio", name="Light").click(force=True)   # nothing happens
        assert p.evaluate(theme) == "dark" and len(held) == 1
        held[0].continue_()
        _until(lambda: main.locator("[data-you-theme=dark]").count() == 1, "the theme kept")
        assert buttons.evaluate_all("bs => bs.map((b) => b.disabled)") == [False, False, False]
    finally:
        p.close()

    def broken():
        raise sqlite3.OperationalError("unable to open database file")

    with _served(settings_srv, broken) as down:
        down.name, down.token = "Rules on", "tok-ann"
        frames = _Frames(down, browser, 1280, "light", [tmp_path])
        p, main = frames.page, frames.page.locator("[data-main]")
        try:
            frames.show("area:you")
            assert main.locator("[data-you-own-problem]").count() == 1
            assert main.locator("[data-you-theme] [role=radio]").evaluate_all("bs => bs.map((b) => b.disabled)") == \
                [True, True, True]
            assert main.locator("[data-quiet=from]").is_disabled() and main.get_by_role("switch").is_disabled()
            sent = []
            p.on("request", lambda r: "/api/you/own" in r.url and sent.append(r))
            main.get_by_role("radio", name="Dark").click(force=True)
            p.wait_for_timeout(200)
            assert p.evaluate(theme) is None and sent == []          # the page as it was, nothing sent
            assert main.locator("[data-you-theme=system]").count() == 1
        finally:
            p.close()


# The headless check frames the four screens in every "Settings" scenario; here, what they say where it differs: the
# first run's setup check gap on the stack, and mand admin on a laptop, which draws the stack's (UI35). Each scenario costs the pages lane's one job
# (12 minutes, ci.yml) a made week and a watch pass, so the rest stays with the API tests above (STK-3735: nine
# scenarios here took about 110 s of a 3-worker run, and the job was cancelled at its limit).
SETTINGS_SEEN = ["First run", "Laptop"]


@pytest.mark.parametrize("scenario", SETTINGS_SEEN, indirect=True, ids=[_slug(s) for s in SETTINGS_SEEN])
def test_settings_you_setup_check_upgrade_and_files_on_the_stack_and_on_a_laptop(scenario, browser, tmp_path):
    frames = _Frames(scenario, browser, 1280, "light", [tmp_path])
    p, main, wrong = frames.page, frames.page.locator("[data-main]"), {}
    laptop = scenario.name == "Laptop"
    try:
        frames.show("area:setup-check")
        on_laptop(scenario, p)
        assert main.locator("[data-setup-local]").count() == 0
        if not laptop:                                                # the setup check's first gap, with its fix
            assert main.locator("[data-setup-count]").inner_text() == "0 of 1 pieces"
            first = main.locator("[data-first-missing=protection]")
            assert first.locator(".strong").inner_text() == "First missing: branch protection."
            assert first.locator("[data-fix-says]").inner_text() == \
                "Branch protection: wexby/api lets a change merge to main without mandately/merge-check."
            assert first.locator(".set-fix").inner_text().startswith("On your stack's page, an owner opens Integrations")
            assert first.get_by_role("button", name="Copy the fix").count() == 0      # no one command: words, no Copy
            assert first.locator("[data-command]").count() == 0
            assert main.locator("[data-piece=protection] .set-fix [data-command]").count() == 0
            assert first.locator("[data-rule]").inner_text() == "connections.yml git.repos"
            assert main.get_by_role("button", name="Run the check").is_enabled()
        assert main.locator("[data-first-run]").count() == 0           # it shows the setup check itself
        wrong["area:setup-check"] = frames.check("area:setup-check")

        frames.show("area:upgrade")                                   # the scenario's board turns writes on in one word
        note = main.locator("[data-first-run]")                       # the first run: its gap on top, what fills it
        if laptop:
            assert note.count() == 0
        else:
            assert note.get_attribute("data-first-run") == "protection"
            assert note.locator("[data-first-missing]").inner_text() == "First missing: branch protection."
            assert note.locator("[data-fills='area:upgrade']").inner_text().startswith("Read from your ledger")
            assert note.get_by_role("button", name="Open Integrations").count() == 1
            assert main.locator("> *").first.get_attribute("data-first-run") == "protection"   # on top
        head = main.locator("[data-upgrade-head]").inner_text()
        assert head.startswith("Mandately ") and head.endswith("It rewrites one rules file."), head
        assert main.locator("[data-rewrite='connections.yml'] .diff").count() == 1
        assert main.locator("[data-upgrade-head] + [data-rule]").get_attribute("data-rule") == "__init__.py __version__"
        assert main.locator("[data-ledger-says]").inner_text() == f"Schema {SCHEMA_VERSION}, this version's. Nothing to migrate."
        assert main.locator("[data-copy-text=apply]").inner_text() == "mand upgrade --apply"
        wrong["area:upgrade"] = frames.check("area:upgrade")

        frames.show("area:files")
        assert _files_listed(main) == _state_files(frames)
        assert p.locator(".side [data-view='area:files']").get_attribute("aria-current") == "page"
        _files_tab(main, "How work moves").locator("[data-open-file='lifecycle.yml']").click()   # its own page, under Files
        p.wait_for_selector("[data-main][data-shown='file:lifecycle.yml'] .studio h1")
        assert p.locator(".side [data-view='area:files']").get_attribute("aria-current") == "page"
        wrong["area:files"] = frames.check("area:files")

        frames.show("area:you")
        assert main.locator("[data-session][data-here=true]").count() == 1   # on a laptop, the session it holds
        assert re.fullmatch(r"\d{1,2} [A-Z][a-z]{2}, \d\d:\d\d", main.locator("[data-here=true] [data-at=ends]").inner_text())
        assert "You are an owner" in main.locator("[data-you-asks]").inner_text()
        assert main.locator("[data-you-own]").get_attribute("data-you-kept") == "stack"
        assert main.locator("[data-not-built]").count() == 0          # nothing of You is drawn switched off
        main.get_by_role("radio", name="Dark").click()
        assert p.evaluate("document.documentElement.dataset.theme") == "dark"
        _until(lambda: main.locator("[data-you-theme=dark]").count() == 1, "the theme kept")   # on the stack, hers
        assert p.evaluate("localStorage.getItem('mand-own')") is None
        assert main.locator("[data-from=theme]").inner_text() == "you · your stack · theme"
        assert main.locator("[data-you-holds]").get_attribute("data-you-holds") == "asks"
        assert main.locator("[data-you-holds]").inner_text().startswith("An ask that waits for you goes to your "
                                                                        "team's chat when your quiet hours end")
        assert main.locator("[data-you-asks-only]").get_attribute("data-you-asks-only") == "nothing"
        assert "alone yet" not in main.locator("[data-you-own]").inner_text()
        assert main.locator("[data-you-own] [data-rule='core/notify.py own_quiet']").count() == 1
        main.locator("[data-quiet=from]").fill("22:00")           # one end alone waits for the other
        _until(lambda: main.locator("[data-quiet-half]").count() == 1, "the other end asked for")
        main.locator("[data-quiet=until]").fill("07:00")
        _until(lambda: main.locator("[data-quiet-half]").count() == 0
               and main.locator("[data-quiet=until]").input_value() == "07:00", "the quiet hours kept")
        again = _Frames(scenario, browser, 400, "light", [tmp_path])   # another browser: dark on load
        try:
            again.show("area:you")
            assert again.page.evaluate("document.documentElement.dataset.theme") == "dark"
            assert again.page.locator("[data-main] [data-quiet=from]").input_value() == "22:00"
            assert again.load == []
        finally:
            again.page.close()
        main.get_by_role("radio", name="As your system").click()
        _until(lambda: main.locator("[data-you-theme=system]").count() == 1, "the system's theme kept")
        assert p.evaluate("document.documentElement.hasAttribute('data-theme')") is False
        wrong["area:you"] = frames.check("area:you")
    finally:
        p.close()
    assert {k: v for k, v in wrong.items() if v} == {}


# The board's list (the canvas's AppSetup): a whole `mand ready` record in its order, most pieces ok and one missing,
# whose fix is a command, drawn as a command; framed at 400 and 1280 px, light and dark (STK-3735's look check, point 3).
WHOLE_CHECK = [P("multica", "Multica", "ok", "workspace wexby on multica.example, signed in as mandately"),
               P("account", "The Mandately account", "ok", "an admin of the workspace"),
               P("daemon", "The daemon", "ok", "1 Claude Code runtime online"),
               P("signin", "Claude Code's sign-in", "ok", "proven with one short turn"),
               P("path", "mand on the daemon's PATH", "ok", "/usr/local/bin/mand"),
               P("wake", "The wake hook", "missing", "not in ~/.claude/settings.json", "To add it now, run mand wake "
                 "install as the user that runs the daemon.", command="mand wake install"),
               P("rules", "Your rules", "ok", "on main, version 3f2a9c1e"),
               P("github", "The GitHub token", "ok", "reads wexby/api with the GitHub App"),
               P("stack", "Mandately's stack", "ok", "up, its watch read the board 1 minute ago"),
               P("tools", "Mandately's tools on each agent", "ok", "7 of 7 agents list mandately"),
               P("schedule", "The schedule", "ok", "every job on time"),
               P("zones", "Zones", "note", "your rules name no zones", "Add .mandately/zones.yml by pull request."),
               P("protection", "Branch protection", "ok", "main requires mandately/merge-check")]


def test_setup_check_frames_a_whole_mand_ready_record_in_order_at_400_and_1280_px_light_and_dark(settings_srv, browser,
                                                                                                   tmp_path):
    led = SQLiteLedger(settings_srv.ledger)
    try:
        ready_cli.record(led, WHOLE_CHECK, "server", datetime.datetime.now(datetime.timezone.utc))
    finally:
        led.db.close()
    settings_srv.name, settings_srv.token = "Rules on", "tok-ann"
    into, wrong = _shots(tmp_path), {}
    for width in WIDTHS:
        for scheme in SCHEMES:
            frames = _Frames(settings_srv, browser, width, scheme, into)
            p, main = frames.page, frames.page.locator("[data-main]")
            try:
                frames.show("area:setup-check")
                assert main.locator("[data-setup-count]").inner_text() == "12 of 13 pieces"
                assert main.locator("[data-piece]").evaluate_all("els => els.map((e) => e.dataset.piece)") == \
                    [x.key for x in WHOLE_CHECK]                     # mand ready's order
                first = main.locator("[data-first-missing=wake]")
                assert first.locator(".strong").inner_text() == "First missing: the wake hook."
                assert first.locator("[data-fix-says]").inner_text() == "The wake hook: not in ~/.claude/settings.json."
                assert first.locator(".set-fix").inner_text() == ("To add it now, run mand wake install as the user "
                                                                  "that runs the daemon.")
                assert first.locator("code[data-command]").inner_text() == "mand wake install"   # a command looks like one
                lines = main.locator("[data-setup] p:not([data-rule])").all_inner_texts()
                assert lines and not [x for x in lines if x[:1].islower()], lines     # no line starts lowercase
                assert main.locator("[data-piece=wake] .set-fix code[data-command]").inner_text() == "mand wake install"
                assert main.locator("[data-piece=zones] .set-fix").inner_text() == "Add .mandately/zones.yml by pull request."
                assert main.locator("[data-piece=zones] [data-command]").count() == 0
                frames.save("area-setup-check-whole")
                wrong[f"{width}-{scheme}"] = frames.load + frames.check("area:setup-check")
                if (width, scheme) == (1280, "light"):                       # the stack, the ledger, where pieces run
                    stack = main.locator("[data-stack]")
                    assert stack.locator("[data-service]").evaluate_all(
                        "els => els.map((e) => [e.dataset.service, e.dataset.state])") == [
                        ["postgres", "not used"], ["hatchet", "waiting"], ["watch", "waiting"], ["dashboards", "waiting"],
                        ["grafana", "address"]]                             # nothing kept yet on a SQLite ledger
                    assert stack.locator("[data-address=grafana]").get_attribute("href") == ENV["GRAFANA_URL"]
                    assert stack.locator("[data-copy-text=start]").inner_text() == "mand up"
                    assert stack.locator("[data-copy-text=stop]").inner_text() == "mand up --stop"
                    assert stack.locator("[data-rule='cli/up.py stop']").count() == 1
                    assert main.locator("[data-ledger-where]").inner_text() == \
                        f"It is the SQLite file {settings_srv.ledger}."
                    assert main.locator("[data-ledger-holds]").inner_text() == "It holds 0 rows and 0 transitions."
                    assert main.locator("[data-open-record]").get_attribute("href").startswith("/record/ledger")
                    assert main.locator("[data-piece=wake] [data-runs-on=daemon]").inner_text() == (
                        "It runs on the machine that runs your agents' daemon. There, as the daemon's user, run mand "
                        "wake install.")
                    assert main.locator("[data-piece=tools] [data-runs-on=runtime]").inner_text() == (
                        "Your agents' runtime starts mand mcp for each run. To give each agent the server, run mand "
                        "agents push.")
                if (width, scheme) == (1280, "light"):                       # Copy the fix copies the command alone
                    p.context.grant_permissions(["clipboard-read", "clipboard-write"])
                    first.get_by_role("button", name="Copy the fix").click()
                    first.get_by_role("status").filter(has_text="Copied.").wait_for()
                    assert p.evaluate("navigator.clipboard.readText()") == "mand wake install"
            finally:
                p.close()
    assert {k: v for k, v in wrong.items() if v} == {}


@pytest.mark.parametrize("scenario", ["Reading · as of"], indirect=True)
def test_a_read_of_the_screen_before_that_answers_after_a_move_is_not_the_next_views(scenario, browser):
    """A move inside the app (`_Frames._move`) lets a read the screen before started answer once `show` cleared the
    answers, where a load cut it: on CI, Setup check's read again, inside the window of lifecycle.yml's page, which
    reads nothing with an "as of" (run 46040941438). Here that read starts after the clear and is held until the
    address has moved; it answers in the new view's window, and the as-of check counts only the new view's own."""
    f = _Frames(scenario, browser, 400, "light", [])
    p = f.page
    try:
        f.show("area:setup-check")
        first = next(a for a in f.answers if a.ok and "json" in (a.headers.get("content-type") or "")   # not the push
                     and (f.body(a) or {}).get("as_of"))
        dated, token = first.url, first.request.headers.get("x-mand-token", "")
        held: list = []
        p.route(re.compile(re.escape(dated) + "$"), lambda r: held.append(r))   # a pattern: no other request detours
        move, quiet = f._move, f._quiet

        def late(view: str) -> bool:                   # after show's clear, before the move: the screen's own timer
            p.evaluate("([u, t]) => { void fetch(u, { headers: { 'X-Mand-Token': t } }).then((r) => r.json()); }",
                       [dated, token])                  # read as the screen reads it (lib/api.ts)
            for _ in range(200):
                if held:
                    break
                p.wait_for_timeout(25)
            f._quiet = lambda: (held[0].continue_(), quiet())    # answered once the new view has drawn
            try:
                return move(view)
            finally:
                f._quiet = quiet

        f._move = late
        p.evaluate("window.notLoaded = true")
        f.show("file:lifecycle.yml")
        assert p.evaluate("window.notLoaded === true")              # moved: a load would have cut the read
        assert any(a.url == dated for a in f.answers)               # Setup check's read answered in this window
        assert "reads the ledger and says no as of" not in f.check("file:lifecycle.yml")
        own = [a.url.split("?")[0].rsplit("/api/", 1)[-1] for a in f._own()]
        assert {"file-head", "file-form"} <= set(own) and "setup-check" not in own, own   # lifecycle.yml's own reads
        #                                                             count (its header's, its section's), that one not
    finally:
        p.close()


@pytest.mark.parametrize("scenario", ["Reading · as of"], indirect=True)
def test_a_read_still_open_at_a_load_is_not_waited_for_after_it(scenario, browser):
    """A load ends the document before it and its reads: one in flight then gets neither `requestfinished` nor
    `requestfailed`, and stayed open in `_Frames` for the rest of the test, each later view waiting its waits out (CI on
    #529: two frames cases past the 240 s limit). `_Frames` now drops the reads open at a new document in the main frame."""
    f = _Frames(scenario, browser, 400, "light", [])
    p = f.page
    try:
        f.show("area:setup-check")
        token = next(a.request.headers.get("x-mand-token", "") for a in f.answers if "/api/setup-check" in a.url)
        held = scenario.url.rstrip("/") + "/api/setup-check?held=1"             # a read no screen makes, never answered
        p.route(re.compile(re.escape(held) + "$"), lambda _r: None)
        p.evaluate("([u, t]) => { void fetch(u, { headers: { 'X-Mand-Token': t } }); }", [held, token])
        opened = lambda: [r.url for r in f.open]                                 # noqa: E731
        for _ in range(200):
            if held in opened():
                break
            p.wait_for_timeout(25)
        assert held in opened()                                                  # beside whatever else the page reads
        with warnings.catch_warnings(record=True) as named:
            warnings.simplefilter("always")
            p.reload()                                                           # a load: the document before ends
            assert held not in opened()                                          # dropped at the new document
            p.wait_for_selector("[data-main][data-shown] .studio h1")
            f._quiet()
            f.show("file:lifecycle.yml")
        # no wait ran out on it; the page's own reads may be slow, and a slow one named is a log line, not a failure
        assert not [str(w.message) for w in named if "held=1" in str(w.message)]
    finally:
        p.close()


class _Endless(http.server.BaseHTTPRequestHandler):
    """A JSON answer whose headers come and whose body never ends: a part of it, then nothing until the test ends."""

    def do_GET(self) -> None:
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", "100")
        self.end_headers()
        self.wfile.write(b'{"as_of": ')
        self.wfile.flush()
        self.server.ended.wait(60)

    def log_message(self, *_args) -> None:
        pass


@pytest.mark.parametrize("scenario", ["Reading · as of"], indirect=True)
def test_a_read_whose_body_never_ends_is_named_and_the_check_goes_on(scenario, browser):
    """`check` reads the body of each JSON answer of the view, and an answer is kept as soon as its headers come in:
    Playwright's `Response.json()` waits with no bound for a body that never ends, so the case hung until the 240 s
    guard stopped it (CI on mandately#540, test_loops' edit states, STK-4364). Here a read's headers come and its body
    never ends: the check waits `BODY_WAIT` for it, names it as a read left open and goes on."""
    endless = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Endless)
    endless.daemon_threads, endless.ended = True, threading.Event()
    threading.Thread(target=endless.serve_forever, daemon=True).start()
    url = scenario.url.split("#")[0].rstrip("/") + "/api/endless"            # the page's own address: its CSP
    endless_ = lambda rs: [r for r in rs if r.url.endswith("/api/endless")]   # noqa: E731 - the read as it went out
    f = _Frames(scenario, browser, 400, "light", [])
    f.BODY_WAIT = 1.0
    p = f.page
    try:
        f.show("file:lifecycle.yml")      # it reads nothing with an "as of": each answer is read
        p.route(re.compile(re.escape(url) + "$"),
                lambda r: r.continue_(url=f"http://127.0.0.1:{endless.server_port}/api/endless"))
        p.evaluate("(u) => { void fetch(u).then((r) => r.json()).catch(() => {}); }", url)
        for _ in range(200):
            if endless_(f.answers):
                break
            p.wait_for_timeout(25)
        assert endless_(f.answers)                                   # its headers are in; its body never ends
        with warnings.catch_warnings(record=True) as named:
            warnings.simplefilter("always")
            began = time.monotonic()
            f.check("file:lifecycle.yml")
            took = time.monotonic() - began
        assert took < 10, took                                       # one bounded wait, not the guard's 240 s
        assert [str(w.message) for w in named if "GET endless still open" in str(w.message)]
        assert not endless_(f.open)                                  # let go: a later wait does not wait for it again
    finally:
        p.close()
        endless.ended.set()
        endless.shutdown()
        endless.server_close()
