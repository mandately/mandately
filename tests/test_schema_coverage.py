"""One definition of the rules (STK-3325): every key the engine reads from a rules file has a path in that file's
schema (`admin/schemas/<file>.json`), so a new field without one fails here. The keys are the code's own reads, noted
while it loads real rules (core.schema `READS`), never a list written by hand; tests/conftest.py also fails any test
whose load reads a key no schema names. Each schema's words match the engine's, and each of the four core files'
schemas refuses a bad value with the file and the path."""
from __future__ import annotations

import re

import shutil
from pathlib import Path

import pytest
import yaml

from conftest import ROOT
from mandately.cli import init, local
from mandately.core import commands, consent, ledger, old_rules, playbooks, policy, schema, selection
from mandately.core import schedule as core_schedule
from mandately.core import standards as core_standards
from mandately.evidence import rotation
from mandately.runner import zones

OWN = ROOT / "tests" / "own" / "rules"          # the team's own rules, a pinned copy (tests/own/rules/README.md)
STARTERS = [p for p in sorted((ROOT / "src" / "mandately" / "packs").iterdir()) if (p / "pack.yml").is_file()]


def uncovered(reads) -> list[str]:
    """Each key read that its file's schema names no path for, and each mapping read through a copy (core.schema
    `COPY`), as `file: path`."""
    return sorted(f"{f}: {'.'.join(p)}" for f, p in reads if schema.at_path(f, list(p)) is None)


def folders(tmp_path: Path) -> list[Path]:
    """The rules a team may hold: the default pack, each starter pack as `mand init` writes it, and the team's own."""
    out = [policy.DEFAULT_PACK]
    for pack in STARTERS:
        d = tmp_path / pack.name
        d.mkdir()
        for name in ("people.yml", "classes.yml", "sensitive.yml", "lifecycle.yml", "prices.yml", "playbooks.yml",
                     "schedule.yml", "shift.yml"):
            try:
                (d / name).write_text(init.pack_text(pack, name))
            except (OSError, init.CliError):
                pass
        out.append(d)
    if OWN.is_dir():
        out.append(OWN)
    return out


@pytest.fixture
def reads(monkeypatch):
    noted: set = set()
    monkeypatch.setattr(schema, "READS", noted)
    return noted


def test_every_key_the_engine_reads_has_a_path_in_its_files_schema(tmp_path, reads):
    for d in folders(tmp_path):
        pol = policy.load(d)
        zones.load(d), core_schedule.load(d), rotation.load(d, pol), init.load_guides(d), core_standards.load(d)
        if (d / "connections.yml").is_file():     # the one file a team must hold that no pack ships
            local.load_connections(d)
    files = {f for f, _ in reads}
    assert {"people.yml", "classes.yml", "sensitive.yml", "lifecycle.yml", "prices.yml", "playbooks.yml"} <= files
    assert uncovered(reads) == []


def test_a_key_read_that_no_schema_names_is_found(reads):
    doc = schema.read("lifecycle.yml", {"request": {"start": "a", "states": {"a": {}}, "board_status": {}},
                                        "cracks": {"after_min": 5}})
    assert doc["cracks"]["after_min"] == 5 and doc.get("weather") is None and doc["request"].get("colour") is None
    assert uncovered(reads) == ["lifecycle.yml: request.colour", "lifecycle.yml: weather"]


def _enum(name: str, *path: str) -> list:
    node = schema.at_path(name, list(path))
    assert node is not None, path
    node = node.get("items", node) if node.get("type") == "array" and not node.get("x-map") else node
    return node["enum"] if "enum" in node else next(b["enum"] for b in node["anyOf"] if "enum" in b)


def test_the_schemas_words_are_the_engines():
    # a reaction's row (STK-3635, rules format 5): `when` takes its fact, its fields and `not` a hold; `then` the acts
    term = re.compile(schema.at_path("lifecycle.yml", ["reactions", "x", "when", "0"])["pattern"])
    assert all(term.match(f.replace(".", "_")) for f in policy.FACTS) and all(term.match(f"not {h}") for h in policy.HOLDS)
    assert all(term.match(f"{f} in [a, b]") and term.match(f"{f} is a") for _, f in old_rules.FIELDS_5)
    assert not term.match("asleep") and not term.match("not asleep") and not term.match("on: run.ended")
    act = re.compile(schema.at_path("lifecycle.yml", ["reactions", "x", "then"])["anyOf"][0]["pattern"])
    assert all(act.match(a) for a in ("wake Conductor", "move building", "ask owner", "ask person", "assign planner",
                                      "stop tree", "restore tree", "adopt plan", old_rules.NOBODY))
    assert not act.match("stop all") and not act.match("ask Reviewer") and not act.match("wake")
    for kind in ("request", "ship"):            # a state of a team's own kind, and one of Mandately's
        limit = schema.at_path("lifecycle.yml", [kind, "states", "x", "limits", "0"])
        assert sorted(limit["properties"]) == sorted(policy.LIMIT_KEYS)
    assert sorted(["when", "then", "why", "rows", "after_min", "within_h", "max", "details", "moves", "title", "does"]) == \
        sorted(schema.at_path("lifecycle.yml", ["reactions", "x"])["properties"].keys() - {"name"})
    assert _enum("lifecycle.yml", "request", "states", "x", "ask_routes") == list(policy.ROUTES)
    assert _enum("lifecycle.yml", "request", "states", "x", "ask_held") == list(policy.LANDING_HOLDS)
    assert _enum("lifecycle.yml", "request", "states", "x", "ask_replies") == list(policy.LIMIT_REPLIES)
    assert sorted(schema.at_path("lifecycle.yml", ["run", "starts"])["properties"]) == sorted(
        f for f in policy.Starts.__dataclass_fields__)
    assert _enum("lifecycle.yml", "asks", "reach", "0", "then") == list(policy.REACH)
    # the rows' verdicts (STK-3634), each table's catch-all `none`
    assert _enum("lifecycle.yml", "landing", "holds", "0", "then") == [*policy.LANDING_HOLDS, "none"]
    assert _enum("lifecycle.yml", "landing", "keeps_open") == list(policy.KEEPS_OPEN)    # never `exit_check`
    assert _enum("lifecycle.yml", "landing", "leaves", "0", "then") == [*policy.LANDING_LEAVES, "none"]
    assert _enum("lifecycle.yml", "plans", "refuses") == list(policy.PLAN_REFUSES)
    assert _enum("lifecycle.yml", "waits", "holds", "0", "then") == [*policy.WAIT_HOLDS, "none"]
    assert _enum("lifecycle.yml", "waits", "box", "0", "then") == [*policy.WAIT_HOLDS, "none"]
    assert _enum("lifecycle.yml", "waits", "merge", "0", "then") == [*policy.WAIT_MERGE, "none"]
    assert _enum("lifecycle.yml", "main", "holds", "0", "then") == [*policy.MAIN_HOLDS, "none"]
    assert _enum("lifecycle.yml", "asks", "tell", "quiet") == list(policy.TELL_QUIET)
    assert _enum("lifecycle.yml", "asks", "also", "x") == list(commands.COMMANDS)
    assert _enum("lifecycle.yml", "hold", "lifted_by") == [c for c in commands.COMMANDS if c != "hold"]
    assert sorted(schema.at_path("lifecycle.yml", ["retention"])["properties"]) == sorted(ledger.KINDS)
    assert sorted(schema.at_path("lifecycle.yml", ["change", "events"])["properties"]) == sorted(policy.CHANGE_EVENTS)
    assert sorted(schema.at_path("lifecycle.yml", ["run", "events"])["properties"]) == sorted(policy.RUN_EVENTS)
    assert sorted(schema.at_path("lifecycle.yml", ["main", "states"])["properties"]) == sorted(policy.MAIN_STATES[0])
    assert _enum("classes.yml", "classes", "A", "consent") == list(consent.KINDS)
    assert _enum("classes.yml", "consent_delegated") == list(consent.KINDS)
    assert _enum("classes.yml", "update_keeps") == list(policy.KEEPS)
    assert _enum("classes.yml", "consent_scope") == [policy.HELD, policy.ALL]
    assert _enum("classes.yml", "consent_enforce") == [policy.REFUSE, policy.OFF]
    assert _enum("people.yml", "waiting_order") == list(policy.WAITING_MOVES)
    for name, spec in {**selection.TABLES, **selection.OWN}.items():    # each table's facts and verdicts
        facts = list(spec["facts"])
        assert _enum("selection.yml", name, "0", "when") == facts + [f"not {f}" for f in facts], name
        items = schema.at_path("selection.yml", [name, "0", "when"])["items"]
        terms = [b.get("pattern") for b in items.get("anyOf", [])]          # the metadata operator, where it reads
        assert terms == ([None, selection.TERM_PATTERN] if name in selection.READS else []), name
        then = schema.at_path("selection.yml", [name, "0", "then"])
        assert then.get("enum", list(spec["verdicts"])) == list(spec["verdicts"]), name
        assert ("enum" in then) != bool(spec.get("any")), name     # a table whose verdict may be a name takes any text
    assert sorted(schema.at_path("selection.yml", ["params", "loop"])["properties"]) == sorted(selection.LOOP)
    rows = schema.at_path("selection.yml", ["params", "waits_on_no_agent", "rows", "0", "when"])["items"]
    assert rows["pattern"] == selection.TERM_PATTERN                    # the no-agent rows' terms (STK-3630)
    for name, verdicts in playbooks.PHASE_TABLES.items():          # a phase's own rows (STK-3605)
        fact = schema.at_path("playbooks.yml", ["playbooks", "epic", "phases", "0", name, "0", "when"])["items"]
        assert fact["pattern"] == playbooks.FACT.pattern, name           # its facts, and `ended_<phase>`
        assert _enum("playbooks.yml", "playbooks", "epic", "phases", "0", name, "0", "then") == list(verdicts), name


def test_every_pack_file_holds_to_its_schema(tmp_path):
    for d in folders(tmp_path):
        for f in sorted(d.glob("*.yml")):
            if schema.schema(f.name) is not None:
                schema.check(f.name, yaml.safe_load(f.read_text()) or {})


@pytest.mark.parametrize("name, edit, path, says", [
    ("people.yml", lambda d: {**d, "waiting_link": "grafana"}, "waiting_link",
     "people.yml: `waiting_link` is the address of the page that shows what waits on others, such as "
     "https://grafana.acme.example/d/flow"),
    ("classes.yml", lambda d: {**d, "review_rounds": 0}, "review_rounds",
     "classes.yml: `review_rounds` is a whole number of rounds, 1 or more"),
    ("sensitive.yml", lambda d: {**d, "max_blob_mb": "big"}, "max_blob_mb",
     "sensitive.yml: `max_blob_mb` is a size in megabytes above 0"),
    ("lifecycle.yml", lambda d: {**d, "cracks": {"after_min": 0}}, "cracks.after_min",
     "lifecycle.yml: `cracks` takes `after_min`, a whole number of minutes above 0, such as 25: how long work no rule "
     "moves is quiet before it is a crack; and `session_min`, such as 480: how long a host session holds the work it "
     "took"),
    ("lifecycle.yml", lambda d: {**d, "run": {**d["run"], "wakes": {"failed": {
        "when": ["run_ended", "state is failed"], "then": "wake C", "why": "it failed", "after_min": -1}}}},
     "run.wakes.failed.after_min", "lifecycle.yml: run.wakes.failed.after_min is a number of minutes, 0 or more"),
    ("lifecycle.yml", lambda d: {**d, "hosts": {"ask": "always"}}, "hosts.ask",
     "lifecycle.yml: hosts.ask is `blocking`, or leave it out"),
])
def test_a_bad_value_is_refused_naming_the_file_and_the_path(tmp_path, name, edit, path, says):
    d = tmp_path / ".mandately"
    shutil.copytree(policy.DEFAULT_PACK, d)
    (d / name).write_text(yaml.safe_dump(edit(yaml.safe_load((d / name).read_text()))))
    with pytest.raises(policy.PolicyError) as e:
        policy.load(d)
    assert str(e.value) == says
    with pytest.raises(schema.Invalid) as e:
        schema.check(name, edit(yaml.safe_load((policy.DEFAULT_PACK / name).read_text())))
    assert e.value.path == path


def test_the_page_reads_each_schema_written_out():
    """The page's form (admin.js) reads `x-map` and `properties` where they stand: each schema reaches it with every
    `$ref` written out."""
    def refs(node) -> int:
        if isinstance(node, dict):
            return ("$ref" in node) + sum(refs(v) for v in node.values())
        return sum(refs(v) for v in node) if isinstance(node, list) else 0
    assert refs(schema.schema("lifecycle.yml")) > 0
    for name in schema.names():
        out = schema.expanded(name)
        assert refs(out) == 0 and "definitions" not in out, name


def test_a_read_through_a_copy_is_found(reads):
    """A copy of a mapping the engine read (STK-3325 review): its keys would be read unseen, so the copy itself fails
    the coverage, by its line; `.copy()`, `.pop` and `.setdefault` note their keys as the mapping does."""
    def doc():
        return schema.read("lifecycle.yml", {"tell": {"late_days": 3}}, "asks")
    dict(doc())
    {**doc()}
    {}.update(doc())
    doc() | {}
    doc().keys()
    copied = [p for f, p in reads if p[-1].startswith(schema.COPY)]
    assert len(copied) == 5 and all(p[:-1] == ("asks",) and "test_schema_coverage.py:" in p[-1] for p in copied)
    reads.clear()
    doc().copy().get("weather"), doc().pop("rain", None), doc().setdefault("snow", 1)
    assert uncovered(reads) == ["lifecycle.yml: asks.rain", "lifecycle.yml: asks.snow", "lifecycle.yml: asks.weather"]
    reads.clear()
    given = schema.over(doc(), on="run.ended")
    assert given.get("on") == "run.ended" and given["tell"].get("hail") is None
    assert uncovered(reads) == ["lifecycle.yml: asks.tell.hail"]


def test_the_default_packs_blocks_are_read_as_a_teams(reads):
    policy.default_document("lifecycle.yml").get("asks").get("weather")
    assert uncovered(reads) == ["lifecycle.yml: asks.weather"]
