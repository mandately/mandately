"""standards.yml's loader (core.standards, STK-4216): the team's file held to its schema (admin/schemas/standards.yml.json)
and made whole over the pack it names, else the default pack's, else none; each mistake refused in words naming the file
and the place; and every pack's mapping valid against the schema (guard 5.15). The packs' mappings are private until
the lawyer's read (STK-3020, .publish-exclude), so a test that reads one goes through private() and skips in the
published tree."""
from __future__ import annotations

import pytest
import yaml

from conftest import OWN_RULES, private
from mandately.core import policy, schema
from mandately.core import standards as core_standards
from mandately.core.policy import PolicyError

TEAM_FILE = """format: 2
rows:
  eu_ai_act:
    - id: Art. 4
      title: AI literacy for staff
      source: microsoft
      rules: gap
      note: Teaching people about AI is the team's own work.
    - id: Art. 12(1)
      title: Automatic event logging
      source: microsoft
      rules: {schedule.yml: [jobs.watch], lifecycle.yml: [change.events, run.events]}
      note: The watch records every board and git event on the ledger.
  soc2:
    - id: CC1.3
      title: Structures, reporting lines, authorities and responsibilities
      source: draft
      to_check: true
      rules: {people.yml: [owner, roles]}
      note: One accountable owner, and each right given by name.
"""
ROW = "{id: CC1.3, title: Structures, source: draft, rules: gap, note: How}"
STARTERS = ("solo", "team", "regulated")


def _team(tmp_path, text: str):
    (tmp_path / core_standards.FILE).write_text(text)
    return tmp_path


def test_a_teams_file_loads_each_row_with_its_rules_or_its_gap(tmp_path):
    found = core_standards.load(_team(tmp_path, TEAM_FILE))
    assert (found.path, found.over) == ("standards.yml", None)
    assert [(o.standard, o.id, o.gap, o.to_check, o.pack) for o in found.rows] == [
        ("eu_ai_act", "Art. 4", True, False, "team"), ("eu_ai_act", "Art. 12(1)", False, False, "team"),
        ("soc2", "CC1.3", False, True, "team")]
    assert found.rows[1].rules == (("schedule.yml", ("jobs.watch",)), ("lifecycle.yml", ("change.events", "run.events")))
    assert found.rows[2].written() == yaml.safe_load(TEAM_FILE)["rows"]["soc2"][0]
    assert found.rows[0].written()["rules"] == "gap" and "to_check" not in found.rows[0].written()
    assert core_standards.names() == {"eu_ai_act": "EU AI Act", "iso_42001": "ISO/IEC 42001",
                                      "nist_ai_rmf": "NIST AI RMF", "soc2": "SOC 2"}


@pytest.mark.parametrize("text, says", [
    ("rows: [Art. 4]\n", "standards.yml: `rows` maps each standard to its list of obligations"),
    ("colour: red\n", "standards.yml: colour: is not a key here. It takes `format`, `over`, `rows`"),
    ("rows: {hipaa: []}\n",
     "standards.yml: rows.hipaa: is not a key here. It takes `eu_ai_act`, `iso_42001`, `nist_ai_rmf`, `soc2`"),
    ("rows: {soc2: {id: CC1.3}}\n",
     "standards.yml: rows.soc2 is a list of obligations, each with its id, title, source, rules and note"),
    ("rows: {soc2: [CC1.3]}\n", "standards.yml: rows.soc2[0]: must be a mapping"),
    ("rows: {soc2: [{id: CC1.3, title: Structures, source: draft, rules: gap}]}\n",
     "standards.yml: rows.soc2[0]: missing `note`"),
    (f"rows: {{soc2: [{ROW[:-1]}, colour: red}}]}}\n",
     "standards.yml: rows.soc2[0].colour: is not a key here. It takes `id`, `title`, `source`, `rules`, `note`, "
     "`to_check`"),
    ("rows: {soc2: [{id: 4, title: Structures, source: draft, rules: gap, note: How}]}\n",
     "standards.yml: rows.soc2[0].id is the obligation's number as the standard gives it, such as CC1.3"),
    ("rows: {soc2: [{id: CC1.3, title: '', source: draft, rules: gap, note: How}]}\n",
     "standards.yml: rows.soc2[0].title is the obligation's title, such as Effective human oversight"),
    (f"rows: {{soc2: [{ROW[:-1]}, to_check: false}}]}}\n", "standards.yml: rows.soc2[0].to_check is true, or leave it out"),
    *((f"rows: {{soc2: [{ROW.replace('rules: gap', f'rules: {bad}')}]}}\n",
       "standards.yml: rows.soc2[0].rules maps each rules file to a list of its keys, such as "
       "{classes.yml: [classes.A.start]}, or is gap") for bad in ("none", "{}", "[people.yml]", "{people.yml: []}")),
    (f"rows: {{soc2: [{ROW}, {ROW}]}}\n", "standards.yml: soc2 CC1.3 is listed twice. Keep one row for each obligation"),
    ("over: Default pack\n", "standards.yml: `over` names a pack, such as default"),
    ("over: nopack\n", "standards.yml: `over` names nopack, a pack with no standards.yml in this install. Name a pack "
                       "that has one, or leave `over` out and list every row"),
    ("format: 9\n", "standards.yml: `format` is 9, newer than this Mandately reads (format 5). A newer Mandately wrote "
                    "it, so use that version, or a later one"),
])
def test_a_mistake_is_refused_in_words_naming_the_file_and_the_place(tmp_path, text, says):
    with pytest.raises(PolicyError) as e:
        core_standards.load(_team(tmp_path, text))
    assert str(e.value) == says


def test_not_valid_yaml_is_refused_naming_the_file(tmp_path):
    with pytest.raises(PolicyError, match=r"^standards\.yml: not valid YAML \("):
        core_standards.load(_team(tmp_path, "rows: {eu_ai_act: [\n"))


def test_a_file_over_a_pack_takes_its_rows_and_refuses_a_row_the_pack_lacks(tmp_path, monkeypatch):
    """Over a pack of the test's own: the pack's rows in its order, each of the file's in place of the one with the same
    standard and id; a row the pack lacks, a pack read over itself and a pack with no mapping refused in words."""
    packs = tmp_path / "packs"
    (packs / "base").mkdir(parents=True)
    (packs / "base" / core_standards.FILE).write_text(TEAM_FILE)
    monkeypatch.setattr(core_standards, "PACKS", packs)
    team = tmp_path / "team"
    team.mkdir()
    mine = "over: base\nrows: {soc2: [{id: CC1.3, title: Structures, source: draft, rules: gap, note: Named.}]}\n"
    found = core_standards.load(_team(team, mine))
    assert found.over == "base" and found.path == "standards.yml"
    assert [(o.id, o.pack, o.gap) for o in found.rows] == [("Art. 4", "base", True), ("Art. 12(1)", "base", False),
                                                           ("CC1.3", "team", True)]
    assert found.rows[0].written() == yaml.safe_load(TEAM_FILE)["rows"]["eu_ai_act"][0]
    with pytest.raises(PolicyError) as e:
        core_standards.load(_team(team, mine.replace("CC1.3", "CC9.9")))
    assert str(e.value) == ("standards.yml: soc2 CC9.9 is not a row of the base pack's mapping. A file written over a "
                            "pack holds only rows that take the place of its rows")
    (packs / "loop").mkdir()
    (packs / "loop" / core_standards.FILE).write_text("over: loop\nrows: {}\n")
    with pytest.raises(PolicyError) as e:
        core_standards.load(_team(team, "over: loop\n"))
    assert str(e.value) == ("packs/loop/standards.yml: `over` names loop, which is read over this file. Name another "
                            "pack, or leave `over` out")
    (packs / "base" / core_standards.FILE).write_text("rows: {soc2: [CC1.3]}\n")     # a pack's mistake names the pack
    with pytest.raises(PolicyError) as e:
        core_standards.load(_team(team, mine))
    assert str(e.value) == "packs/base/standards.yml: rows.soc2[0]: must be a mapping"


def test_with_no_file_a_team_reads_the_default_packs_and_a_published_install_reads_none(tmp_path, monkeypatch):
    default = private(policy.DEFAULT_PACK / core_standards.FILE)
    found = core_standards.load(tmp_path)
    assert found.path == "packs/default/standards.yml" and {o.pack for o in found.rows} == {"default"}
    assert len(found.rows) == sum(len(v) for v in yaml.safe_load(default.read_text())["rows"].values())
    monkeypatch.setattr(core_standards, "PACKS", tmp_path / "packs")      # the published tree: no pack's mapping
    assert core_standards.load(tmp_path) is None and core_standards.pack("default") is None


def test_a_starter_packs_mapping_is_read_over_the_default_packs(tmp_path):
    """A starter pack's file, written into a team's folder as it is, reads as the default pack's rows with its own."""
    default = core_standards.pack("default") if (policy.DEFAULT_PACK / core_standards.FILE).is_file() else None
    for name in STARTERS:
        text = private(core_standards.PACKS / name / core_standards.FILE).read_text()
        found = core_standards.load(_team(tmp_path, text))
        assert found.over == "default" and len(found.rows) == len(default.rows), name
        own = [o for o in found.rows if o.pack == "team"]
        assert 0 < len(own) < len(found.rows), name
        assert [(o.standard, o.id) for o in found.rows] == [(o.standard, o.id) for o in default.rows], name
        assert [o for o in core_standards.pack(name).rows if o.pack == name] == [
            core_standards.Obligation(**{**o.__dict__, "pack": name}) for o in own], name


@pytest.mark.parametrize("name", ["default", *STARTERS, "own"])
def test_guard_5_15_every_packs_mapping_validates_against_the_schema(name):
    """The default pack's mapping, each starter pack's and the operating team's own (a pinned copy) hold to the schema
    as written, and load whole."""
    folder = OWN_RULES if name == "own" else core_standards.PACKS / name
    text = private(folder / core_standards.FILE).read_text()
    schema.check(core_standards.FILE, yaml.safe_load(text))
    found = core_standards.load(folder) if name == "own" else core_standards.pack(name)
    assert {o.standard for o in found.rows} == set(core_standards.names()), name
