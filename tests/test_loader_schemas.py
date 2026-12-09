"""The loaders of the rules files outside core.policy's four hold each file to its schema (STK-3325): a bad value is
refused when the file loads, naming the file and the path, in prices.yml, selection.yml, zones.yml, connections.yml,
schedule.yml, guides.yml and keys.yml. Every pack's file and the operating team's own pass their schema."""
from __future__ import annotations

import shutil
from pathlib import Path

import pytest
import yaml

from conftest import OWN_RULES, private_pack
from mandately.cli import init, local
from mandately.core import policy, schedule, schema, selection
from mandately.evidence import rotation
from mandately.runner import zones

PACKS = Path(__file__).resolve().parents[1] / "src" / "mandately" / "packs"
FILES = ("prices.yml", "selection.yml", "zones.yml", "connections.yml", "schedule.yml", "guides.yml", "keys.yml")


def _rules(tmp_path: Path, name: str, text: str) -> Path:
    d = tmp_path / "rules"
    shutil.copytree(PACKS / "default", d)
    (d / name).write_text(text)
    return d


def test_prices_refuses_a_bad_cap_by_file_and_path(tmp_path):
    base = (PACKS / "default" / "prices.yml").read_text()
    with pytest.raises(policy.PolicyError, match=r"^prices\.yml: caps\.agents\.warn is the share"):
        policy.load(_rules(tmp_path, "prices.yml", base + "caps:\n  agents: {month: 5, warn: 1.5}\n"))


def test_selection_refuses_a_bad_param_by_file_and_path(tmp_path):
    raw = {t: [{"when": [], "then": spec["verdicts"][0], "why": "all"}] for t, spec in selection.TABLES.items()}
    raw = {**raw, "order": {n: list(k) for n, k in selection.ORDER_KEYS.items()}, "params": {"wip": -1}}
    d = _rules(tmp_path, "selection.yml", yaml.safe_dump(raw))
    with pytest.raises(policy.PolicyError, match=r"^selection\.yml: params\.wip: 0 or more"):
        policy.load(d)


def test_zones_refuses_a_bad_push_by_file_and_path(tmp_path):
    (tmp_path / "zones.yml").write_text("zones:\n  w:\n    match: {name: w*}\n    push: 1\n")
    with pytest.raises(policy.PolicyError, match=r"^zones\.yml: zones\.w\.push is true or false"):
        zones.load(tmp_path)


def test_connections_refuses_a_bad_spend_source_by_file_and_path(tmp_path):
    (tmp_path / "connections.yml").write_text("board: {kind: multica}\nspend:\n  - kind: openrouter\n"
                                              "  - kind: aws_costs\n    max_requests_month: 0\n")
    with pytest.raises(local.CliError, match=r"^connections\.yml: spend\[1\]\.max_requests_month: must be 1 or more"):
        local.load_connections(tmp_path)


def test_schedule_refuses_a_bad_limit_by_file_line_and_path(tmp_path):
    text = "jobs:\n  watch:\n    every: minute\n    run: mand watch --once\nlimits:\n  silent: soon\n"
    with pytest.raises(policy.PolicyError, match=r"^schedule\.yml, line 6: limits\.silent is a length of time"):
        schedule.parse(text)


def test_guides_refuses_an_empty_title_by_file_and_guide(tmp_path):
    (tmp_path / "guides.yml").write_text(yaml.safe_dump({"guides": [
        {"name": "t", "title": " ", "description": "d", "starter": {"t.md": "x"}}]}))
    with pytest.raises(local.CliError, match=r"guides\.yml: guide 1: `title` is empty\."):
        init.load_guides(tmp_path)


def test_keys_refuses_a_bad_every_by_file_and_path():
    with pytest.raises(policy.PolicyError, match=r"^keys\.yml: keys\.DB\.every is a whole number of days above 0"):
        rotation.parse("keys:\n  DB: {rotated: 2026-11-01, every: soon}\n")


@pytest.mark.parametrize("path", sorted(p for name in FILES for p in [*PACKS.glob(f"*/{name}"),
                                                                       *OWN_RULES.glob(name)]),
                         ids=lambda p: f"{p.parent.name}/{p.name}")
def test_every_shipped_file_passes_its_schema(path):
    schema.check(path.name, yaml.safe_load(path.read_text()) or {})


@pytest.mark.parametrize("name, path, says", [
    ("ship.yml", ("train", "kinds", "cd-prod.yml"), "ship.yml: train.kinds maps a deploy workflow"),
    ("lifecycle.yml", ("hosts", "go_metadata", "host_go"), "lifecycle.yml: `hosts.go_metadata` maps a metadata key"),
    ("lifecycle.yml", ("asks", "extra", "waiting_on"), "lifecycle.yml: `asks.extra` maps a metadata key"),
    ("lifecycle.yml", ("hosts", "metadata", "host_session"), "lifecycle.yml: `hosts.metadata` maps a metadata key"),
    ("lifecycle.yml", ("words", "expedite"), "lifecycle.yml: `words` maps a word of your own to a command"),
    ("people.yml", ("aliases", "zz"), "people.yml: `aliases` maps an id seen on a source to a person"),
])
def test_a_named_entry_of_a_value_with_nothing_after_it_is_refused(tmp_path, name, path, says):
    # `kinds: {cd-prod.yml: }` crashed the load and `extra: {waiting_on: }` filed every ask with None; a bare word, alias
    # or host mark was dropped without a word. Each is refused, as an empty list entry is (STK-3325 review, round 3).
    d = tmp_path / "rules"
    shutil.copytree(private_pack(), d)
    doc = yaml.safe_load((d / name).read_text())
    at = doc
    for k in path[:-1]:
        at = at[k]
    at[path[-1]] = None
    (d / name).write_text(yaml.safe_dump(doc, sort_keys=False))
    with pytest.raises(policy.PolicyError) as e:
        policy.load(d)
    assert e.value.args[0].startswith(says)
