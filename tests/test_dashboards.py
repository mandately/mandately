"""The stack's Grafana (STK-2700): its six dashboards are built from Mandately's names and tokens, read only the two
tables `mand dashboards` writes, through the one data source provisioned, and Grafana itself keeps nothing of its own.

The dashboards' queries run against Postgres on the rehearsal stack (deploy/rehearse.sh); here they are read as text."""
from __future__ import annotations

import importlib.util
import json
import re
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
import yaml

from mandately import cli
from mandately.cli import dashboards
from mandately.cli import report as report_cli
from mandately.core import engine, metrics, policy, skills
from mandately.core.events import Actor, Event
from mandately.core.ledger import Row, SQLiteLedger, Transition
from mandately.core import lines as core_lines
from findings import every_finding     # an example of each finding, the docs' too (tests/findings.py)
from test_cli import fake_sources, merge_init, repo, write_answers  # noqa: F401 - fixtures

ROOT = Path(__file__).resolve().parents[1]
GRAFANA = ROOT / "deploy" / "grafana"
COMPOSE = yaml.safe_load((ROOT / "deploy" / "compose.yml").read_text())
DATASOURCES = yaml.safe_load((GRAFANA / "provisioning" / "datasources" / "mandately.yml").read_text())["datasources"]
PROVIDERS = yaml.safe_load((GRAFANA / "provisioning" / "dashboards" / "mandately.yml").read_text())["providers"]
BOARDS = {p.stem: json.loads(p.read_text()) for p in sorted((GRAFANA / "dashboards").glob("*.json"))}
TOKENS = json.loads((ROOT / "design" / "tokens.json").read_text())["color"]["tokens"]


def build_module():
    spec = importlib.util.spec_from_file_location("grafana_build", GRAFANA / "build.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def queries(board: dict) -> list[str]:
    return [t["rawSql"] for p in board["panels"] for t in p["targets"]]


def test_the_dashboards_are_what_build_py_writes():
    built = build_module().build()
    assert sorted(built) == sorted(f"{name}.json" for name in BOARDS)
    for name, text in built.items():
        assert (GRAFANA / "dashboards" / name).read_text() == text, f"{name}: run deploy/grafana/build.py"


def test_one_dashboard_per_function_that_exists_today():
    assert {b["uid"]: b["title"] for b in BOARDS.values()} == {
        "mandately-headline": "Headline numbers", "mandately-flow": "Flow", "mandately-delivery": "Delivery",
        "mandately-rules": "What the rules said", "mandately-quality": "Escapes, learning and scripts",
        "mandately-health": "Health"}
    assert all(b["editable"] is False and b["panels"] for b in BOARDS.values())


def test_every_panel_reads_the_one_provisioned_data_source():
    (ds,) = DATASOURCES
    assert ds["type"] == "grafana-postgresql-datasource" and ds["jsonData"]["database"] == "mandately"
    assert ds["user"] == "grafana" and ds["secureJsonData"]["password"] == "$GRAFANA_DB_PASSWORD"
    for name, board in BOARDS.items():
        for p in board["panels"]:
            assert p["datasource"] == {"type": ds["type"], "uid": ds["uid"]}, (name, p["title"])
            assert all(t["datasource"] == p["datasource"] for t in p["targets"]), (name, p["title"])


def test_every_query_reads_only_the_tables_mand_dashboards_writes_and_never_counts():
    made = {re.search(r"CREATE TABLE IF NOT EXISTS (\w+)", s)[1] for s in dashboards.STORE_SCHEMA}
    assert made == {"measures", "health"} and "GRANT SELECT ON measures, health TO grafana" in dashboards.GRANT
    for name, board in BOARDS.items():
        for q in queries(board):
            named = set(re.findall(r"\b(?:FROM|JOIN)\s+(\w+)", q)) - {"VALUES"}
            assert named and named <= made, (name, q)
            assert not re.search(r"\b(count|sum|avg|percentile_cont)\s*\(", q, re.I), (name, q)


def test_every_key_a_dashboard_names_is_one_core_metrics_table_writes():
    keys = {k for k, _ in metrics.MEASURES} | {f"delivery.{k}" for k, _ in metrics.DELIVERY_KEYS} \
        | {f"rules.{k}" for k in (*metrics.VERDICT_KEYS, "asks_agreed", "disagreed")} | {"flow.wip_at_end"} \
        | {f"{name}.{k}" for name, ks in (("escapes", metrics.ESCAPE_KEYS), ("learning", metrics.LEARNING_KEYS),
                                          ("scripts", metrics.SCRIPT_KEYS)) for k, _ in ks} \
        | {"pass.seconds", "pass.longest"}            # the watch's passes by the hour (dashboards.schedule_rows)
    for name, board in BOARDS.items():
        for q in queries(board):
            named = set(re.findall(r"key = '([^']+)'", q))
            for listed in re.findall(r"key IN \(([^)]*)\)", q):
                named |= set(re.findall(r"'([^']+)'", listed))
            assert named <= keys, (name, named - keys)
            for like in re.findall(r"key LIKE '([^']+)'", q):
                assert like in ("flow.time_in_state.%", "escapes.class.%", "escapes.craft.%", "scripts.part.%",
                                "pass.step.%"), \
                    (name, like)


def test_a_panel_on_one_measure_is_titled_with_its_label():
    labels = dict(metrics.MEASURES)
    for name, board in BOARDS.items():
        for p in board["panels"]:
            keys = {k for q in (t["rawSql"] for t in p["targets"]) for k in re.findall(r"key = '([^']+)'", q)}
            if len(keys) == 1:
                (key,) = keys
                assert p["title"] == labels.get(key, dashboards.label_of(key)), (name, p["title"])
    headline = [p["title"] for p in BOARDS["headline"]["panels"][1:]]
    assert headline == [labels[k] for k in metrics.HEADLINE] == ["Release to done, median hours",
                                                                 "Cost per merged change",
                                                                 "Oversight hours per merged change"]


def test_a_missing_number_shows_as_not_measured_never_as_zero():
    null = {"type": "special", "options": {"match": "null", "result": {"text": "not measured"}}}
    for name, board in BOARDS.items():
        for p in board["panels"]:
            fc = p["fieldConfig"]
            mapped = [o["matcher"]["options"] for o in fc["overrides"]
                      if {"id": "mappings", "value": [null]} in o["properties"]]
            assert null in fc["defaults"]["mappings"] or mapped, (name, p["title"])
            if mapped:      # a table of numbers: its unit and the reason beside a number stay blank (STK-2770)
                assert set(mapped) == {"This week", "Baseline"} and fc["defaults"]["noValue"] == "", (name, p["title"])
                assert null not in fc["defaults"]["mappings"], (name, p["title"])
    head = BOARDS["headline"]["panels"][0]["targets"][0]["rawSql"]
    assert "COALESCE(w.value" not in head and '"Why not measured"' in head and '"Derived"' in head
    assert '"Counted"' in head and '"From"' in head and '"Baseline"' in head


def test_every_colour_is_a_token_of_the_theme_grafana_opens_in():
    theme = COMPOSE["services"]["grafana"]["environment"]["GF_USERS_DEFAULT_THEME"]
    allowed = {t["value"][theme].lower() for t in TOKENS}
    for name in BOARDS:
        text = (GRAFANA / "dashboards" / f"{name}.json").read_text()
        used = {c.lower() for c in re.findall(r"#[0-9a-fA-F]{6}\b", text)}
        assert used and used <= allowed, (name, used - allowed)
        assert not re.search(r'"(?:fixedColor|color)":\s*"(?!#)[a-z]', text), f"{name} names a colour, not a token"


def test_grafana_is_provisioned_from_files_and_keeps_nothing_of_its_own():
    g = COMPOSE["services"]["grafana"]
    env = g["environment"]
    assert env["GF_AUTH_ANONYMOUS_ENABLED"] == "false" and env["GF_USERS_ALLOW_SIGN_UP"] == "false"
    assert env["GF_SECURITY_ADMIN_PASSWORD"].startswith("${GRAFANA_ADMIN_PASSWORD:?")
    assert env["GRAFANA_DB_PASSWORD"].startswith("${GRAFANA_DB_PASSWORD:?")
    assert g["ports"] == ["127.0.0.1:${GRAFANA_PORT:-3000}:3000"]
    mounts = dict(v.rsplit(":", 1)[0].split(":", 1) for v in g["volumes"] if v.startswith("."))
    assert mounts == {"./grafana/provisioning": "/etc/grafana/provisioning",
                      "./grafana/dashboards": "/etc/grafana/dashboards"}
    assert all(v.endswith(":ro") for v in g["volumes"] if v.startswith("."))
    (provider,) = PROVIDERS
    assert provider["options"]["path"] == "/etc/grafana/dashboards"
    assert provider["allowUiUpdates"] is False and provider["disableDeletion"] is True
    assert env["GF_DASHBOARDS_DEFAULT_HOME_DASHBOARD_PATH"] == "/etc/grafana/dashboards/headline.json"
    readme = (ROOT / "deploy" / "README.md").read_text()
    assert "nothing of its own to back up" in readme


def test_the_writer_and_grafana_meet_in_the_same_database():
    url = COMPOSE["services"]["dashboards"]["environment"]["MANDATELY_DATABASE_URL"]
    assert re.fullmatch(r"postgresql://mandately:\$\{MANDATELY_DB_PASSWORD\}@postgres:5432/mandately\?sslmode=disable",
                        url)
    assert COMPOSE["services"]["dashboards"]["command"] == ["dashboards"]
    assert "mandately_state:/state" in COMPOSE["services"]["dashboards"]["volumes"]
    init = (ROOT / "deploy" / "postgres-init.sh").read_text()
    assert "CREATE ROLE grafana LOGIN PASSWORD :'password';" in init
    assert "GRANT CONNECT ON DATABASE mandately TO grafana;" in init
    assert "grafana" in (ROOT / "deploy" / "restore.sh").read_text()


def test_the_rehearsal_checks_grafana_and_each_dashboard():
    text = (ROOT / "deploy" / "rehearse.sh").read_text()
    for uid in (b["uid"] for b in BOARDS.values()):
        assert uid in text
    assert "datasources/uid/mandately/health" in text and text.count("grafana_check\n") >= 2


def test_the_image_has_psycopg_for_the_dashboards_writer():
    # and cryptography, for the page's sessions kept across a restart (cli/signin.py)
    assert "pip install --no-cache-dir '.[postgres,sessions]'" in (ROOT / "deploy" / "Dockerfile").read_text()


def health_query() -> str:
    return queries(BOARDS["health"])[0]             # the lines; the schedule's panels follow (STK-3484)


def test_the_health_page_says_when_its_lines_were_read_once_the_writer_stops():
    """A writer that stopped leaves its last lines in `health`; the page shows them under a first line that says when
    they were read, past the same hour the dashboards service's healthcheck allows. Formatting, not counting."""
    q = health_query()
    hours = dashboards.STALE_AFTER_H
    check = " ".join(COMPOSE["services"]["dashboards"]["healthcheck"]["test"])
    assert f"total_seconds() > {hours * 3600}" in check
    stale, rest = q.split("UNION ALL")
    assert f"WHERE position = 1 AND derived_at < now() - interval '{hours} hour'" in stale
    assert "SELECT 0 AS position, 'These lines were read at ' || to_char(derived_at AT TIME ZONE 'UTC', " in stale
    assert "', and nothing has been written since. Check that the dashboards service is running.'" in stale
    assert "SELECT position, line, count, derived_at FROM health" in rest and q.endswith("ORDER BY position")
    assert not re.search(r"\b(max|min|count|sum|avg)\s*\(", q, re.I)
    panel = BOARDS["health"]["panels"][0]
    (count,) = panel["fieldConfig"]["overrides"]
    assert count["matcher"]["options"] == "Count"             # the stale line has no count, shown empty, not "not measured"


@pytest.fixture
def team(repo, fake_sources, capsys, monkeypatch):  # noqa: F811 - the fixtures imported above
    """A repository whose rules are merged on main and whose watch has passed once, on a machine that names no
    dashboards database; nothing printed so far."""
    from mandately.cli import local
    monkeypatch.delenv("MANDATELY_DATABASE_URL", raising=False)
    monkeypatch.delenv("MANDATELY_LEDGER_URL", raising=False)
    assert cli.main(["-C", str(repo), "init", "--answers", str(write_answers(repo.parent))]) == 0
    merge_init(repo)
    assert cli.main(["-C", str(repo), "watch", "--once", "--since", "2026-10-12"]) == 0
    capsys.readouterr()
    return repo, local.state_dir(repo)


def test_the_schedules_write_on_a_machine_that_names_no_database_writes_nothing_and_passes(team, monkeypatch, capsys):
    """STK-3366: the default pack's `dashboards` job runs `mand dashboards --once` on every machine; without
    MANDATELY_DATABASE_URL it says so in one line and exits 0, so a machine without the stack has no failed job."""
    repo, state = team
    tried = []
    monkeypatch.setattr(dashboards, "_connect", lambda: tried.append("connect"))
    monkeypatch.setattr(dashboards, "write_store", lambda *a: tried.append("write"))
    rc = cli.main(["-C", str(repo), "dashboards", "--once"])
    out, err = capsys.readouterr()
    assert rc == 0 and not err
    assert out == ("Nothing was written: MANDATELY_DATABASE_URL names no database. Your stack's dashboards service "
                   "writes your dashboards.\n")
    assert not tried and not (state / dashboards.STAMP).exists()


def test_the_dashboards_loop_without_a_database_still_stops(team, capsys):
    """STK-3366: only the schedule's one write passes without a database; the loop, a service that writes nothing,
    stops at its first write with the message it always gave."""
    repo, state = team
    rc = cli.main(["-C", str(repo), "dashboards"])
    out, err = capsys.readouterr()
    assert rc == 2
    assert ("MANDATELY_DATABASE_URL is empty. Set it to the Postgres database your dashboards read, like "
            "postgresql://mandately:<password>@postgres:5432/mandately.") in err
    assert "Nothing was written" not in out and not (state / dashboards.STAMP).exists()


def test_the_health_page_in_postgres_puts_the_stale_line_first(postgres_dsn):
    import psycopg
    from datetime import datetime, timezone
    db = psycopg.connect(postgres_dsn())
    lines = [{"position": 1, "kind": "clear", "line": dashboards.HEALTH_CLEAR, "count": 0}]
    now = datetime.now(timezone.utc)
    dashboards.write_store(db, [], lines, now, "v1")
    assert db.execute(health_query()).fetchall() == [(dashboards.HEALTH_CLEAR, 0, now)]
    read = datetime(2026, 11, 4, 9, 5, tzinfo=timezone.utc)
    dashboards.write_store(db, [], lines, read, "v1")
    got = db.execute(health_query()).fetchall()
    assert [r[0] for r in got] == ["These lines were read at 09:05 UTC on 4 November 2026, and nothing has been "
                                   "written since. Check that the dashboards service is running.",
                                   dashboards.HEALTH_CLEAR]
    assert got[0][1] is None
    db.close()


def test_time_in_each_state_is_in_hours_like_the_report_says():
    # the flow table's unit column said "not measured" for every state (STK-2770): the key had no unit
    assert dashboards.unit_of("flow.time_in_state.in_review", "USD") == "h"
    assert dashboards.unit_of("flow.wip_at_end", "USD") == ""


# --- the three reports of STK-2979: changes that came back, learning, the scripts' value ----------------------------
# Every name, time and number below is made up for the test.
PACK = ROOT / "src" / "mandately" / "packs" / "default"
MON = datetime(2026, 11, 16, tzinfo=timezone.utc)        # a Monday: the baseline is the week before it
ANN = "ann@wexby.example"
PERSON, AGENT, GIT = Actor(ANN, "Ann"), Actor("agent-claude", "Claude", "agent"), Actor("claude[bot]", "c", "bot")
SCRIPT = Actor("mandately", "Mandately", "bot")


def at(h: float) -> datetime:
    return MON + timedelta(hours=h)


@pytest.fixture
def pol(tmp_path: Path) -> policy.PolicySet:
    d = tmp_path / ".mandately"
    shutil.copytree(PACK, d)
    (d / "people.yml").write_text(f"owner: [{ANN}]\nroles:\n  release: [{ANN}]\n  go: [{ANN}]\n  ship: [{ANN}]\n"
                                  "agents: [agent-claude]\n")
    return policy.load(d)


def apply(pol, led, kind: str, when: datetime, ref: str, who: Actor = PERSON, source: str = "board", **data) -> None:
    engine.apply(Event(source, kind, when, ref, who, data, id=f"{ref}:{kind}:{when.isoformat()}"), pol, led)


def change(pol, led, n: int, when: datetime, issue: str, impact: str = "D", repo: str = "wexby/api") -> None:
    """An issue worked and done, and its change opened and merged an hour before done."""
    apply(pol, led, "issue.created", when, issue, status="todo", impact=impact, title="Fix the export")
    apply(pol, led, "issue.status", when + timedelta(hours=1), issue, AGENT, **{"from": "todo", "to": "in_progress"})
    pr = f"{repo}#{n}"
    apply(pol, led, "pr.opened", when + timedelta(hours=1), pr, GIT, "git", repo=repo, paths=["a.py"], issue=issue)
    apply(pol, led, "pr.merged", when + timedelta(hours=2), pr, GIT, "git", repo=repo, paths=["a.py"], issue=issue,
          sha=f"m{n}")
    apply(pol, led, "issue.status", when + timedelta(hours=3), issue, AGENT, **{"from": "in_progress", "to": "done"})


def run(pol, led, job: str, when: datetime, tokens: int, agent: str = "agent-claude") -> None:
    apply(pol, led, "run.finished", when, f"WX-9/runs/{job}", Actor(agent, agent, "agent"), job_id=job,
          request="WX-9", agent=agent, outcome="ok", usage=[{"model": "m", "input_tokens": tokens}])


def script_move(pol, led, rid: str, kind: str, when: datetime, rule: str) -> None:
    """A move Mandately makes as code on a row, which stays in its state."""
    row = led.get(rid) or Row(id=rid, kind=kind, state="planned", opened=when, updated=when)
    led.put(row)
    led.record(Transition(rid, when, row.state, SCRIPT.id, SCRIPT.type, event=f"{rid}:{rule}:{when.isoformat()}",
                          rule=f"{rule}@{pol.version[:8]}"))


@pytest.fixture
def two_weeks(pol) -> SQLiteLedger:
    """The baseline week (from MON - 7 days) and the week of MON: changes merged, one reverted and one whose issue was
    reopened in the week, an incident and a smoke test, a skill and an agent changed after a run, script moves."""
    led = SQLiteLedger()
    change(pol, led, 1, at(-160), "WX-1", impact="C")
    change(pol, led, 2, at(-150), "WX-2")
    change(pol, led, 3, at(2), "WX-3")
    change(pol, led, 4, at(10), "WX-4", repo="wexby/web")
    change(pol, led, 5, at(20), "WX-5")
    apply(pol, led, "issue.status", at(30), "WX-4", PERSON, **{"from": "done", "to": "in_progress"})
    apply(pol, led, "change.reverted", at(40), "wexby/api#5", GIT, "git", by="x", by_sha="r5", reverted_sha="m5")
    apply(pol, led, "issue.status", at(-140), "WX-2", PERSON, **{"from": "done", "to": "in_progress"})
    for rid, smoke in (("incident:alerts:api_down@1", False), ("incident:alerts:smoke@1", True)):
        led.put(Row(id=rid, kind="incident", state="open", opened=at(50), updated=at(50), data={"smoke": smoke}))
    skills.pushed("testing", "v1", ["agent-claude"], "c1", at(-100), PERSON, led)
    run(pol, led, "j1", at(5), 3000)                           # holds testing v1
    skills.pushed("testing", "v2", ["agent-claude"], "c2", at(6), PERSON, led)          # after a run
    skills.pushed("review", "v1", ["agent-claude"], "c3", at(7), PERSON, led)
    skills.pushed("review", "v2", ["agent-claude"], "c4", at(8), PERSON, led)           # no run between
    led.put(Row(id="agent:agent-integrator", kind="agent", state="pushed", opened=at(-100), updated=at(9),
                data={"name": "Integrator", "pushes": [{"version": "a1", "at": at(-100).isoformat()},
                                                       {"version": "a2", "at": at(9).isoformat()}]}))
    run(pol, led, "j2", at(8.5), 9000, agent="agent-integrator")
    led.get("board:WX-9/runs/j2").data["agent_version"] = "a1"
    led.put(led.get("board:WX-9/runs/j2"))
    run(pol, led, "j3", at(11), 1000)
    for i in range(3):
        script_move(pol, led, f"box:{i}", "box", at(12 + i), "minter.planned")
    script_move(pol, led, "board:WX-3", "request", at(13), "integrator.merged")
    script_move(pol, led, "board:WX-3", "request", at(14), "integrator.updated")
    script_move(pol, led, "board:WX-3", "request", at(15), "evidence.redacted")             # a record, no move
    script_move(pol, led, "board:WX-9/runs/j3", "run", at(15), "minter.planned")            # a run's, no move
    led.record(Transition("board:WX-3", at(16), "done", AGENT.id, AGENT.type, event="v2", rule="classes.D@1b23c45d"))
    led.put(Row(id="policy:classes.C.merge/1", kind="proposal", state="merged", opened=at(17), updated=at(18)))
    led.record(Transition("policy:classes.C.merge/1", at(18), "merged", SCRIPT.id, SCRIPT.type, event="p1",
                          rule="policy.merged"))
    return led


def test_a_merged_change_came_back_when_reverted_or_its_issue_reopened_after_the_merge(pol, two_weeks):
    e = metrics.escapes(pol, two_weeks, MON, at(168))
    assert (e["merged"], e["escaped"], e["escape_rate"], e["reverted"], e["reopened"]) == (3, 2, 0.67, 1, 1)
    assert [(c["row"], [f["by"] for f in c["found"]]) for c in e["changes"]] == [
        ("git:wexby/web#4", ["reopened"]), ("git:wexby/api#5", ["reverted"])]
    assert e["by_craft"] == {"wexby/api": {"merged": 2, "escaped": 1}, "wexby/web": {"merged": 1, "escaped": 1}}
    assert e["by_class"] == {"D": {"merged": 3, "escaped": 2}}
    assert set(e["by_gate"]) <= set(metrics.VERDICT_KEYS) and sum(g["escaped"] for g in e["by_gate"].values()) == 2
    assert e["incidents"] == 1                                 # the smoke test is no incident
    base = metrics.escapes(pol, two_weeks, MON - timedelta(days=7), MON)
    assert (base["merged"], base["escaped"], base["by_class"]["C"]) == (2, 1, {"merged": 1, "escaped": 0})


def test_the_escapes_read_shows_per_repeat_class_its_comebacks_after_its_fix_and_its_net_engine_lines(pol, two_weeks):
    """STK-5622: of 27 repeat requests done from 3 to 12 December 2026, 5 came back after their fix, and 29 of 39 fixes
    added engine code; nothing showed either. WX-50 stands for an escape class: WX-3, under it, merged its fix at hour
    4, adding 40 lines to the engine and 90 to its tests and deleting 45 from the engine, so the engine is 5 lines
    shorter, read net as the review's gate reads it (STK-5854), and the class came back twice after it (hours 10 and
    30), once before it. WX-51's class has no fix yet."""
    from mandately.adapters import github
    from mandately.core import minter, repeats
    led, cls = two_weeks, "src/mandately/core/asks.py: relayed"
    for key in ("WX-50", "WX-51"):
        apply(pol, led, "issue.created", at(-20), key, status="backlog", title="A finding keeps coming back")
    wx3 = led.get("board:WX-3")
    wx3.data["parent"] = "WX-50"
    led.put(wx3)
    land = led.get("git:wexby/api#3")
    files = github._files([{"filename": "src/mandately/core/asks.py", "additions": 40, "deletions": 15},
                           {"filename": "src/mandately/core/old.py", "additions": 0, "deletions": 30},
                           {"filename": "tests/test_asks.py", "additions": 90, "deletions": 5},
                           {"filename": "docs/asks.md", "additions": 2}])
    assert minter.keep_seen(land, {"sha": "m3", "paths": [f["path"] for f in files], "files": files})
    assert (land.data[minter.SEEN]["added"], land.data[minter.SEEN]["deleted"]) == (
        {"src/mandately/core/asks.py": 40, "tests/test_asks.py": 90, "docs/asks.md": 2},
        {"src/mandately/core/asks.py": 15, "src/mandately/core/old.py": 30, "tests/test_asks.py": 5})
    led.put(land)
    rows = [repeats._keep(repeats.ESCAPE, f"board:WX-{60 + i}", cls, f"Escape class: one-off -> {cls}",
                          Event("board", "issue.comment", at(h), f"WX-{60 + i}", AGENT, {}, id=f"c{i}"), led)
            for i, h in enumerate((-10, 10, 30))]
    for key, c, told in (("WX-50", cls, rows), ("WX-51", "late:in_review/24h", [])):
        led.put(Row(id=f"repeat:{c}/1", kind=repeats.KIND, state=repeats.OPEN, opened=at(-20), updated=at(-20),
                    data={"class": c, "kind": "escape", "round": 1, "issue": key, "rows": told}))
    e = metrics.escapes(pol, led, MON, at(168))
    assert e["by_repeat"] == {cls: {"issue": "WX-50", "fixes": 1, "back": 2, "engine_lines": -5},
                              "late:in_review/24h": {"issue": "WX-51", "fixes": 0, "back": None, "engine_lines": 0}}
    assert "  Repeat WX-50, src/mandately/core/asks.py: relayed: 1 fix merged, came back 2 times after its first fix, " \
           "-5 engine lines, net." in dashboards._escape_notes(e)
    del land.data[minter.SEEN]["deleted"]       # read before the merge check kept the lines it deletes
    led.put(land)
    assert metrics.escapes(pol, led, MON, at(168))["by_repeat"][cls]["engine_lines"] is None
    wx5 = led.get("board:WX-5")                 # a fix the merge check read before it kept the lines it adds
    wx5.data["parent"] = "WX-50"
    led.put(wx5)
    assert metrics.escapes(pol, led, MON, at(168))["by_repeat"][cls] == {"issue": "WX-50", "fixes": 2, "back": 2,
                                                                         "engine_lines": None}
    assert metrics.escapes(pol, led, MON, at(5))["by_repeat"][cls]["back"] == 0     # what came back by then


def test_learning_counts_new_rule_versions_merged_proposals_and_changes_after_a_run(pol, two_weeks):
    week = metrics.learning(pol, two_weeks, MON, at(168))
    assert [v["version"] for v in week["versions"]] == ["1b23c45d"]     # the first version on the ledger is no change
    assert week["proposals_merged"] == 1
    assert [(c["name"], c["after_a_run"]) for c in week["skills"]] == [("testing", True), ("review", False)]
    assert (week["skill_changes"], week["skill_changes_after_runs"]) == (2, 1)
    assert (week["agent_changes"], week["agent_changes_after_runs"]) == (1, 1)
    assert metrics.learning(pol, two_weeks, MON - timedelta(days=7), MON)["skill_changes"] == 0


def test_the_scripts_moves_stand_against_the_agents_with_the_tokens_they_avoided(pol, two_weeks):
    s = metrics.scripts(pol, two_weeks, MON, at(168))
    assert s["by_script"]["minter"] == {"moves": 3, "units": 3, "equivalent": "any agent", "run_tokens_median": 3000,
                                        "tokens_avoided": 9000}
    # the agent named Integrator stands in for the integrator's moves: its own runs' median, not every agent's
    assert s["by_script"]["integrator"] == {"moves": 2, "units": 1, "equivalent": "agent-integrator",
                                            "run_tokens_median": 9000, "tokens_avoided": 9000}
    assert s["by_script"]["policy"]["moves"] == 1                       # the proposal Mandately moved to merged
    assert "evidence" not in s["by_script"] and s["script_moves"] == 6
    assert s["model_moves"] > 0 and s["deterministic_first_share"] == round(6 / (6 + s["model_moves"]), 2)
    assert (s["run_tokens_median"], s["runs_n"], s["tokens_avoided"], s["units_moved"]) == (3000, 3, 21000, 5)
    assert metrics.run_tokens(two_weeks.get("board:WX-9/runs/j1")) == 3000
    quiet = metrics.scripts(pol, two_weeks, at(200), at(300))
    assert quiet["deterministic_first_share"] is None and quiet["tokens_avoided"] is None


def test_each_report_renders_for_the_baseline_and_a_week_from_the_ledger(pol, two_weeks):
    base = {"window": {"from": (MON - timedelta(days=7)).isoformat(), "to": MON.isoformat(), "weeks": 1},
            "merged_changes": 2}
    data = report_cli.report_data(pol, two_weeks, MON, at(168), base, week=True)
    for name, _ in dashboards.REPORTS:
        assert data["reports"][name]["this"] == getattr(metrics, name)(pol, two_weeks, MON, at(168))
        assert data["reports"][name]["baseline"] == getattr(metrics, name)(pol, two_weeks, MON - timedelta(days=7),
                                                                           MON)
    text = report_cli.report_text(data, "Week 47 of 2026", "ledger.db")
    lines = text.splitlines()

    def row(label: str) -> list[str]:
        (line,) = [x for x in lines if x.strip().startswith(label + "  ")]
        return [c for c in line.removeprefix("  " + label).split("  ") if c.strip()]
    for title, _ in [(t, n) for n, t in dashboards.REPORTS]:
        assert title in lines
    # this week, last week (the baseline's week too) and the baseline, each from its own window of the ledger
    assert [c.strip() for c in row("Merged changes that came back")] == ["2 of 3", "1 of 2", "1 of 2"]
    assert [c.strip() for c in row("Share of merged changes that came back")] == ["67% (2 of 3)", "50% (1 of 2)",
                                                                                  "50% (1 of 2)"]
    assert [c.strip() for c in row("Skills changed after a run")] == ["1 of 2", "0 of 0", "0 of 0"]
    assert [c.strip() for c in row("Tokens avoided by scripts")] == ["21,000", "not measured", "not measured"]
    assert "  Came back: web#4 (WX-4 reopened), api#5 (reverted)." in lines
    assert "  minter: 3 moves on 3 units, in place of 3 runs of any agent at 3,000 tokens each: 9,000 tokens avoided." \
        in lines
    assert "  Skills changed: testing (after a run), review." in lines


def test_the_dashboards_rows_hold_each_report_for_every_week_and_the_baseline(pol, two_weeks):
    base = {"window": {"from": (MON - timedelta(days=7)).isoformat(), "to": MON.isoformat(), "weeks": 1}}
    rows = dashboards.store_rows(pol, two_weeks, MON - timedelta(days=7), at(168), base)
    got = {(r["period"], r["since"], r["key"]): r for r in rows}
    week, baseline = got[("week", MON, "escapes.escaped")], got[("baseline", MON - timedelta(days=7),
                                                                "escapes.escaped")]
    assert (week["value"], week["n"], week["label"]) == (2, 3, "Merged changes that came back")
    assert (baseline["value"], baseline["n"]) == (1, 2)
    assert got[("week", MON, "escapes.escape_rate")]["unit"] == "share"
    assert got[("week", MON, "escapes.class.D")]["label"] == "Came back, class D"
    assert got[("week", MON, "escapes.craft.wexby/web")]["label"] == "Came back, wexby/web"
    assert got[("week", MON, "scripts.part.minter")]["label"] == "Moves by the minter script"
    assert (got[("week", MON, "scripts.tokens_avoided")]["value"], got[("week", MON, "learning.proposals_merged")]
            ["value"]) == (21000, 1)
    quiet = got[("day", at(144), "scripts.deterministic_first_share")]
    assert quiet["value"] is None and quiet["note"]                    # not measured, with the reason, never 0
    for key in {k for _, _, k in got}:
        assert dashboards.label_of(key)


def test_the_health_page_draws_each_jobs_last_run_and_the_watchs_passes_by_the_hour(tmp_path):
    """STK-3484: the control plane's Loops page (every scheduled pass, its last ok pass, failed-run streaks) had no
    page after the switch. The Health page draws each job's last run and the pass's time by the hour, from rows
    `mand dashboards` writes: formatting of core.queue's marks and core.passes' hours, never a count of its own."""
    import sqlite3
    from mandately.core import passes, queue, schedule
    led = SQLiteLedger(tmp_path / "l.db")
    jobs = schedule.parse("jobs:\n  watch:\n    every: minute\n    run: mand watch --once\n"
                          "  leaks:\n    every: hour\n    run: mand leaks\n"
                          "  facts:\n    every: day\n    at: \"05:55\"\n    run: scripts/facts.py\n    empty: 3\n"
                          "  runs:\n    with: watch\n")
    now = datetime(2026, 11, 13, 20, 30, tzinfo=timezone.utc)
    hour = now.replace(minute=0)
    leaks, facts = jobs[1], jobs[2]
    for n in (2, 1):
        queue.fire(led, leaks, hour - timedelta(hours=n), lambda argv: (2, "cannot read\nkeys.yml"), lambda: hour)
    queue.fire(led, facts, now.replace(hour=5, minute=55), lambda argv: (3, "nothing written"), lambda: hour)
    queue.seen(led, jobs, hour)

    class Clock:
        t = 0.0

        def __call__(self):
            return self.t
    for minute, took in ((1, 40.0), (2, 80.0)):
        clock = Clock()
        steps = passes.Steps(led, hour + timedelta(minutes=minute), every=60, clock=clock)
        steps.lap("dispatch")
        clock.t += took
        steps.end()
    rows = dashboards.schedule_rows(led, jobs, now)
    got = {r["key"]: r for r in rows}
    assert set(got) == {"job.watch", "job.leaks", "job.facts", "pass.seconds", "pass.longest", "pass.over",
                        "pass.step.dispatch", "pass.median", "pass.p95"}      # no change heard: no lag rows
    assert [(got[k]["value"], got[k]["n"], got[k]["label"]) for k in ("pass.median", "pass.p95")] == [
        (45, 2, "Pass, median"), (90, 2, "Pass, 95th percentile")]        # at most, by core.passes `EDGES`
    assert (got["job.leaks"]["value"], got["job.leaks"]["n"]) == (2, 2)
    assert re.fullmatch(r"Failed .* exit 2, 2 runs in a row\. It printed last: cannot read / keys\.yml\.",
                        got["job.leaks"]["note"]), got["job.leaks"]["note"]
    assert got["job.facts"]["note"].startswith("Had nothing to do, though it should have,")
    assert (got["job.watch"]["note"], got["job.watch"]["value"], got["job.watch"]["since"]) == ("Not run yet.", None, hour)
    assert [(got[k]["value"], got[k]["n"], got[k]["since"]) for k in ("pass.seconds", "pass.longest", "pass.over",
                                                                      "pass.step.dispatch")] == \
        [(60.0, 2, hour), (80.0, 2, hour), (1.0, 2, hour), (60.0, 2, hour)]
    db = sqlite3.connect(":memory:")
    dashboards.write_store(db, rows, [], now, "v1", mark="?", grant=False)
    dashboards.write_store(db, [r for r in rows if r["key"] != "job.facts"], [], now, "v1", mark="?", grant=False)
    kept = {k for (k,) in db.execute("SELECT key FROM measures")}
    assert kept == set(got) - {"job.facts"}                     # the jobs' rows are replaced whole: a job gone is gone
    titles = [p["title"] for p in BOARDS["health"]["panels"]]
    assert titles == ["Health", "Scheduled jobs", "The watch's pass, seconds", "Steps of the pass, seconds"]


# --- a finding's label (STK-4287) -------------------------------------------------------------------------------------
# Overview draws a finding's line up to its first ": " as a one-line badge, which a phone shows in about 40 characters
# and which draws its text as it is: every kind, in each of its wordings and with long names and times, keeps its label
# within LABEL_MOST and with no code in it, so a new finding cannot push the badge past a phone's width again.
@pytest.mark.parametrize("hours", [24, 168])
def test_every_findings_label_fits_a_phones_badge_and_holds_no_code(hours):
    from mandately.core import health
    findings = list(every_finding())
    assert {f.kind for f in findings} == set(health.KINDS)                 # every kind, so a new one joins the guard
    now = datetime(2026, 11, 25, 9, tzinfo=timezone.utc)
    long = {}
    for f in findings:
        line, _ = core_lines.health_split(f, now, hours)
        label = line.split(": ", 1)[0] if ": " in line else f.kind          # Overview: a line with none shows its kind
        if len(label) > core_lines.LABEL_MOST or "`" in label:
            long[f"{f.kind} {f.data.get('result', '')}".strip()] = label
    assert long == {}
