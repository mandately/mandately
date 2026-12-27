"""STK-2760: playbooks and kinds of work. A pack names its five playbooks in playbooks.yml and a malformed one is refused
with its file and key; a board issue's kind of work and playbook are on its ledger row from its first event, and a
re-type is a transition of its own; the read counts kinds, with `not typed` where the board holds none."""
from __future__ import annotations

import copy
import dataclasses
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
import yaml

from conftest import OWN, private_pack
from mandately.core import engine, playbooks, policy
from mandately.core.events import Actor, Event
from mandately.core.ledger import SQLiteLedger

PACKS = Path(__file__).resolve().parents[1] / "src" / "mandately" / "packs"
PACK = PACKS / "default"
DEFAULT = yaml.safe_load((PACK / "playbooks.yml").read_text())
T0 = datetime(2026, 11, 16, 9, 0, tzinfo=timezone.utc)
OWNER = Actor("ann", "Ann")
PEOPLE = "owner: [ann]\nroles:\n  release: [ann]\n  go: [ann]\n  ship: [ann]\nagents: [claude]\n"
FIVE = ["change", "epic", "measurement", "incident", "rollout"]


def team(tmp_path: Path, pack: Path = PACK, playbooks_yml: dict | str | None = "pack") -> Path:
    d = tmp_path / ".mandately"
    shutil.rmtree(d, ignore_errors=True)
    shutil.copytree(pack, d)
    (d / "selection.yml").unlink(missing_ok=True)   # `mand init` leaves the default's out (cli/init.py FROM_DEFAULT)
    (d / "people.yml").write_text(PEOPLE)
    if playbooks_yml is None:
        (d / "playbooks.yml").unlink()
    elif playbooks_yml != "pack":
        text = playbooks_yml if isinstance(playbooks_yml, str) else yaml.safe_dump(playbooks_yml, sort_keys=False)
        (d / "playbooks.yml").write_text(text)
    return d


def ev(kind: str, ref: str, minutes: int = 0, **data) -> Event:
    return Event("board", kind, T0 + timedelta(minutes=minutes), ref, OWNER, data)


# --- the file -------------------------------------------------------------------------------------------------------

def test_the_default_pack_loads_with_the_five_playbooks(tmp_path):
    pol = policy.load(team(tmp_path))
    pb = pol.playbooks
    assert list(pb.playbooks) == FIVE and "playbooks.yml" in pol.source
    assert [p.name for p in pb.playbooks["change"].phases] == ["release", "plan", "design", "build", "review", "merge",
                                                               "follow_ups"]
    design = pb.playbooks["change"].phase("design")
    assert design.exit == ("ok", "changes") and design.optional and design.who["C"] == "owner"
    assert pb.playbooks["epic"].phase("design").optional, "design is in epic too, and optional"
    assert pb.playbooks["incident"].standing and not pb.playbooks["change"].standing
    assert pb.playbooks["change"].phase("plan").appetite == 3 and pb.playbooks["change"].phase("build").appetite == 12
    assert pb.who("change", "release", "C") == "release" and pb.who("change", "release", "D") == "alone"
    assert pb.who("change", "build", "C") is None, "a phase that ends on its result has no one to say a word"
    assert pb.on_by_default("business_as_usual", "epic") == ("check", "switch_on")
    assert pb.on_by_default("new_development", "epic") == ()
    assert pb.marks == {k: k for k in ("kind", "playbook", "serves", "due", "type", "released_at", "held_at",
                                       "release_pos", "signature", "severity")}
    assert [(s.name, s.exit) for s in pb.projects] == [("new_development", ("live",)),
                                                       ("business_as_usual", ("retire",)), ("retire", ())]
    assert pb.projects[0].who["C"] == "owner" and pb.projects[2].who is None
    assert pb.next_stage("new_development").name == "business_as_usual" and pb.next_stage("retire") is None


def test_the_default_playbook_is_a_playbook_of_the_pack_and_a_set_one_always_wins(tmp_path):
    """STK-3179: `default` names the playbook of an item that has none; both packs set it, an own file without it
    leaves such an item without one."""
    for pack in (PACK, private_pack()):
        assert policy.load(team(tmp_path, pack)).playbooks.default == "change"
    doc = copy.deepcopy(DEFAULT)
    del doc["default"]
    mine = policy.load(team(tmp_path, playbooks_yml=doc)).playbooks
    assert mine.default is None and playbooks.book_of(None, mine) == "" and playbooks.book_of("", None) == ""
    both = policy.load(team(tmp_path)).playbooks
    assert playbooks.book_of(None, both) == playbooks.book_of(" ", both) == "change"
    assert playbooks.book_of("incident", both) == "incident" and playbooks.book_of("feature", both) == "epic"
    assert playbooks.book_of("triage", both) == "triage", "a playbook the pack does not name is kept: not typed"
    doc["default"] = "feature"
    assert policy.load(team(tmp_path, playbooks_yml=doc)).playbooks.default == "epic"
    doc["default"] = "sprint"
    with pytest.raises(policy.PolicyError, match=r"playbooks.yml: default: `sprint` is not one of your playbooks \(change"):
        policy.load(team(tmp_path, playbooks_yml=doc))


def test_the_default_packs_path_is_the_one_an_old_stages_mapping_loads_as():
    """STK-3055: core.playbooks PATH, what a file written before `projects` loads as, is the default pack's own path."""
    assert [{k: v for k, v in s.items() if k != "turns_on"} for s in DEFAULT["projects"]["stages"]] == \
        [{"name": n, **playbooks.PATH[n]} for n in playbooks.STAGES]


def test_the_private_pack_loads_with_the_five_playbooks(tmp_path):
    pol = policy.load(team(tmp_path, private_pack()))
    assert list(pol.playbooks.playbooks) == FIVE
    assert pol.playbooks.who("epic", "ship", "C") == "ship" and pol.playbooks.who("epic", "ship", "D") == "alone"
    assert [p.name for p in pol.playbooks.playbooks["change"].phases][2] == "design", "design comes before build"


def test_a_team_without_the_file_runs_the_default_packs_and_its_own_is_read_over_it(tmp_path):
    without = policy.load(team(tmp_path, playbooks_yml=None))
    assert list(without.playbooks.playbooks) == FIVE and "playbooks.yml" not in without.source
    own = {"playbooks": {"change": {"when": "Every piece of work.", "phases": [
        {"name": "build", "produces": ["a pull request"], "appetite": 5},
        {"name": "merge", "produces": ["the merged change"], "exit": ["go"], "who": "go"}]}}}
    mine = policy.load(team(tmp_path, playbooks_yml=own))
    assert list(mine.playbooks.playbooks) == ["change"] and mine.playbooks.who("change", "merge", "D") == "go"
    assert "playbooks.yml" in mine.source and mine.version != without.version


def test_the_default_packs_file_stands_in_for_a_team_whose_classes_are_its_own(tmp_path):
    """A team with classes of its own and no playbooks.yml is not refused for the pack's D and E: `*` covers them."""
    d = team(tmp_path, playbooks_yml=None)
    (d / "classes.yml").write_text("default: high\nclasses:\n  high: {start: release, merge: go}\n"
                                   "  low: {start: alone, merge: alone}\n")
    pol = policy.load(d)
    assert pol.playbooks.who("change", "release", "low") == "release" and set(pol.playbooks.playbooks) == set(FIVE)


def test_an_exit_may_name_a_role_of_the_register_for_a_word_that_is_not_a_persons(tmp_path):
    doc = copy.deepcopy(DEFAULT)
    doc["playbooks"]["incident"]["phases"][1].update(exit=["triaged"], who={"*": "ops"})
    pol = policy.load(team(tmp_path, playbooks_yml=doc))
    assert pol.playbooks.who("incident", "diagnose", "C") == "Ops"


def _with(edit) -> dict:
    doc = copy.deepcopy(DEFAULT)
    edit(doc)
    return doc


def _phase(doc: dict, book: str = "change", i: int = 1) -> dict:
    return doc["playbooks"][book]["phases"][i]


def _stage(doc: dict, i: int = 0) -> dict:
    return doc["projects"]["stages"][i]


@pytest.mark.parametrize("doc,needle", [
    (_with(lambda d: d.update(lanes=2)), "playbooks.yml: `lanes` is not a key here"),
    (_with(lambda d: _phase(d).update(owner="x")), "playbooks.change.phases[1]: `owner` is not a key here"),
    (_with(lambda d: d["playbooks"]["change"].update(steps=[])), "playbooks.change: `steps` is not a key here"),
    (_with(lambda d: _phase(d).pop("name")), "playbooks.change.phases[1]: each phase has a `name`"),
    (_with(lambda d: _phase(d).update(name="build")), "playbooks.change.phases[3].name: `build` is already a phase"),
    (_with(lambda d: _phase(d).update(appetite=0)), "playbooks.change.phases[1].appetite is a whole number"),
    (_with(lambda d: _phase(d).update(appetite=2.5)), "playbooks.change.phases[1].appetite is a whole number"),
    (_with(lambda d: _phase(d).update(appetite=True)), "playbooks.change.phases[1].appetite is a whole number"),
    (_with(lambda d: _phase(d, i=2).update(who={"*": "nobody"})),
     "playbooks.change.phases[2].who.*: `nobody` names nothing"),
    (_with(lambda d: _phase(d, i=2).pop("who")), "playbooks.change.phases[2].who: no one says ok or changes"),
    (_with(lambda d: _phase(d, i=2).update(who={"C": "owner"})),
     "playbooks.change.phases[2].who: class A has no one to say it"),
    (_with(lambda d: _phase(d, i=2).update(who={"*": "owner", "Z": "owner"})),
     "playbooks.change.phases[2].who.Z: `Z` is not one of the classes in classes.yml"),
    (_with(lambda d: _phase(d, i=5).update(who={"*": "Reviewer"})),
     "playbooks.change.phases[5].who.*: `go` is a person's word, and Reviewer is a role"),
    (_with(lambda d: _phase(d, i=5).update(who={"*": "review"})),
     "playbooks.change.phases[5].who.*: `review` is the Reviewer's pass"),
    (_with(lambda d: _phase(d).update(who="owner")), "playbooks.change.phases[1].who names who says"),
    (_with(lambda d: _stage(d, 2).update(turns_on=["sunset"])),
     "projects.stages[2].turns_on: `sunset` names no phase"),
    (_with(lambda d: _stage(d, 2).update(turns_on=["change.build"])),
     "projects.stages[2].turns_on: `change.build` always runs"),
    (_with(lambda d: _stage(d, 2).update({True: []})),
     "projects.stages[2]: `True` is not a key here (name, exit, who, turns_on, stay, milestones). `on` reads as true in YAML"),
    (_with(lambda d: _stage(d, 2).update(exit=["reopen"], who="owner")),
     "projects.stages[2].exit: `retire` is the last stage, where a project ends"),
    (_with(lambda d: _stage(d).pop("who")), "projects.stages[0].who: no one says live"),
    *((_with(lambda d, v=v: _stage(d).update(stay=v)), "projects.stages[0].stay is a whole number of days, 1 or more, "
                                                       "such as 21: how long a project may stay before it asks")
      for v in (0, -3, 2.5, True, "3 weeks", [21])),
    (_with(lambda d: _stage(d, 2).update(stay=21)),
     "projects.stages[2].stay: `retire` is the last stage, where a project ends, so nobody is asked to move it on. "
     "Take out its `stay`"),
    (_with(lambda d: _stage(d, 2).update(who="owner")), "projects.stages[2].who names who says the stage's exit"),
    (_with(lambda d: _stage(d).update(who={"*": "nobody"})), "projects.stages[0].who.*: `nobody` names nothing"),
    (_with(lambda d: _stage(d, 1).update(name="new_development")),
     "projects.stages[1].name: `new_development` is already a stage here"),
    (_with(lambda d: _stage(d).update(name="New development")), "projects.stages[0].name: each stage has a name"),
    (_with(lambda d: d["projects"].update(stages=[])), "projects.stages lists a project's stages in order"),
    (_with(lambda d: d["projects"].update(order="fixed")), "playbooks.yml: `projects` takes `stages`"),
    (_with(lambda d: d.update(stages={"retire": []})), "playbooks.yml: stages and projects are both here"),
    (_with(lambda d: [d.pop("projects"), d.update(stages={"launch": []})]),
     "playbooks.yml: stages.launch: `launch` is not a stage. The stages are new_development, business_as_usual and "
     "retire"),
    (_with(lambda d: d.update(kinds=["feature", "defect", "risk", "debt", "chore"])),
     "playbooks.yml: kinds: `chore` is not a kind of work"),
    (_with(lambda d: d.update(kinds=["feature", "defect", "risk"])), "playbooks.yml: kinds: `debt` is missing"),
    (_with(lambda d: d.update(marks={"sort": "kind"})),
     "playbooks.yml: `marks` takes `kind`, `playbook`, `serves`, `due`, `after`"),
    (_with(lambda d: d["playbooks"]["change"].pop("when")), "playbooks.change: a playbook has `when`"),
    (_with(lambda d: d["playbooks"]["change"].update(when="One\nTwo")), "playbooks.change.when is one line"),
    (_with(lambda d: d.update(playbooks={})), "playbooks.yml: `playbooks` maps each playbook's name"),
    (yaml.safe_dump(DEFAULT, sort_keys=False).replace("- 'on'", "- on").replace("[\"on\"", "[on"),
     "playbooks.epic.phases[6].exit: a word reads as true or false"),
])
def test_a_malformed_file_is_refused_naming_the_file_and_the_key(tmp_path, doc, needle):
    with pytest.raises(policy.PolicyError) as e:
        policy.load(team(tmp_path, playbooks_yml=doc))
    assert e.value.args[0].startswith("playbooks.yml: ") and needle in e.value.args[0], e.value.args[0]


def test_a_file_in_a_newer_format_is_refused_by_name_and_mand_upgrade_reads_its_format(tmp_path):
    from mandately.cli import upgrade
    newer = policy.RULES_FORMAT + 1
    d = team(tmp_path, playbooks_yml={**DEFAULT, "format": newer})
    with pytest.raises(policy.NewerRules) as e:
        policy.load(d)
    assert e.value.args[0].startswith(f"playbooks.yml: `format` is {newer}")
    assert upgrade.rules_formats(team(tmp_path))["playbooks.yml"] == policy.RULES_FORMAT


# --- the rename of `feature` to `epic` (UI15, STK-3071) --------------------------------------------------------------

def _old_stages(doc: dict) -> dict:
    """DEFAULT as a pack from before STK-3055 wrote it: the optional phases per stage in a `stages` mapping."""
    old = copy.deepcopy(doc)
    old["stages"] = {s["name"]: list(s.get("turns_on") or []) for s in old.pop("projects")["stages"]}
    return old


def _old_names(doc: dict) -> dict:
    """DEFAULT as a pack from before UI15 wrote it: the playbook named `feature`, in its stages and its rework line."""
    old = _old_stages(doc)
    old["playbooks"] = {("feature" if k == "epic" else k): v for k, v in old["playbooks"].items()}
    old["stages"] = {**old["stages"], "new_development": ["feature.design"]}
    old["zoom"] = {"rework": {"window": 20, "change": 0.28, "feature": 0.34}}
    return old


def test_a_pack_that_still_names_the_playbook_feature_loads_as_epic_and_one_that_holds_checks_as_without(tmp_path):
    pol = policy.load(team(tmp_path, playbooks_yml=_old_names(DEFAULT)))
    assert list(pol.playbooks.playbooks) == FIVE and "feature" not in pol.playbooks.playbooks
    assert pol.playbooks.on_by_default("new_development", "epic") == ("design",)
    assert pol.playbooks.on_by_default("new_development", "change") == ()
    assert pol.playbooks.lines.rework == {"change": 0.28, "epic": 0.34}
    # STK-6344: the plan checks' order, from when there were three (#913), reads as nothing
    kept = {**DEFAULT, "checks": ["serves_outcome", "live_path", "build_waits_on_building"]}
    assert policy.load(team(tmp_path, playbooks_yml=kept)).playbooks == policy.load(team(tmp_path)).playbooks


def test_an_old_stages_mapping_loads_as_the_default_path_turning_on_what_it_named(tmp_path):
    """STK-3055: a team's playbooks.yml from before `projects` reads as the three stages with the default pack's exit
    words, each turning on what its mapping named, so nothing a project's work does changes."""
    old = _old_stages(DEFAULT)
    old["stages"]["retire"] = ["check"]
    pb = policy.load(team(tmp_path, playbooks_yml=old)).playbooks
    assert [(s.name, s.exit) for s in pb.projects] == [("new_development", ("live",)),
                                                       ("business_as_usual", ("retire",)), ("retire", ())]
    assert pb.on_by_default("business_as_usual", "epic") == ("check", "switch_on")
    assert pb.on_by_default("retire", "epic") == ("check",) and pb.projects[1].who["A"] == "owner"
    gone = _old_stages(DEFAULT)
    del gone["stages"]["business_as_usual"]
    assert policy.load(team(tmp_path, playbooks_yml=gone)).playbooks.on_by_default("business_as_usual", "epic") == ()


def test_a_team_names_its_own_stages_and_a_stage_with_no_way_out_is_said(tmp_path):
    """STK-3055: a pack's own path loads in its order, with each stage's words and who says them by class; a stage
    the pack does not name, or one before the last without `exit`, is one a project cannot leave."""
    doc = _with(lambda d: d["projects"].update(stages=[
        {"name": "discovery", "exit": ["build_it"], "who": {"*": "release", "A": "owner"}},
        {"name": "pilot", "turns_on": ["check"]},
        {"name": "general_availability", "exit": ["sunset"], "who": "owner", "turns_on": ["switch_on"]},
        {"name": "sunset"}]))
    pb = policy.load(team(tmp_path, playbooks_yml=doc)).playbooks
    assert [s.name for s in pb.projects] == ["discovery", "pilot", "general_availability", "sunset"]
    assert pb.projects[0].who["A"] == "owner" and pb.projects[0].who["C"] == "release"
    assert pb.on_by_default("pilot", "epic") == ("check",) and pb.on_by_default("general_availability", "epic") == \
        ("switch_on",)
    assert pb.stuck("discovery") == "" and pb.stuck("sunset") == "", "the last stage is the end of the path"
    assert pb.stuck("pilot") == "`pilot` has no `exit`, so nothing moves it on"
    assert pb.stuck("business_as_usual") == ("`business as usual` is not one of your stages, which are discovery, "
                                             "pilot, general availability and sunset")
    assert pb.next_stage("pilot").name == "general_availability" and pb.stage("launch") is None


def test_a_stages_stay_loads_with_it_and_a_stage_without_one_never_asks(tmp_path):
    """STK-3108: `stay`, the whole days a project may stay at a stage, loads with the stage; neither pack sets one."""
    doc = _with(lambda d: _stage(d, 1).update(stay=21))
    pb = policy.load(team(tmp_path, playbooks_yml=doc)).playbooks
    assert [s.stay for s in pb.projects] == [None, 21, None]
    for pack in (policy.load(team(tmp_path / "d")), policy.load(team(tmp_path / "stk", private_pack()))):
        assert all(s.stay is None for s in pack.playbooks.projects)


def test_a_file_without_projects_runs_the_default_path_turning_nothing_on(tmp_path):
    doc = _with(lambda d: d.pop("projects"))
    pb = policy.load(team(tmp_path, playbooks_yml=doc)).playbooks
    assert [s.name for s in pb.projects] == list(playbooks.STAGES) and pb.on_by_default("business_as_usual", "epic") == ()


def test_a_file_with_both_names_of_the_playbook_is_refused_naming_the_key(tmp_path):
    both = copy.deepcopy(DEFAULT)
    both["playbooks"]["feature"] = both["playbooks"]["epic"]
    with pytest.raises(policy.PolicyError) as e:
        policy.load(team(tmp_path, playbooks_yml=both))
    assert e.value.args[0].startswith("playbooks.yml: playbooks.feature and playbooks.epic are both here")


def test_the_board_marking_an_item_feature_as_its_playbook_is_recorded_as_epic_and_an_old_row_is_not_re_typed(tmp_path):
    pol, led = policy.load(team(tmp_path)), SQLiteLedger(tmp_path / "l.db")
    engine.apply(ev("issue.created", "WX-8", metadata={"kind": "feature", "playbook": "Feature"}), pol, led)
    assert led.get("board:WX-8").data["playbook"] == "epic"
    engine.apply(ev("issue.status", "WX-8", 3, to="todo", metadata={"kind": "feature", "playbook": "feature"}),
                 pol, led)
    engine.apply(ev("issue.status", "WX-8", 4, to="in_progress", metadata={"kind": "feature", "playbook": "epic"}),
                 pol, led)
    assert not [t for t in led.transitions("board:WX-8") if t.rule == "playbooks.changed"]


def test_a_row_stored_with_the_old_playbook_name_reads_as_epic_and_moves_without_a_transition(tmp_path):
    pol, led = policy.load(team(tmp_path)), SQLiteLedger(tmp_path / "l.db")
    engine.apply(ev("issue.created", "WX-9", metadata={"kind": "feature", "playbook": "epic"}), pol, led)
    row = led.get("board:WX-9")
    led.put(dataclasses.replace(row, data={**row.data, "playbook": "feature"}))
    assert led.get("board:WX-9").data["playbook"] == "feature"
    assert playbooks.mix(led, pol.playbooks)["playbook"] == {"epic": 1}
    engine.apply(ev("issue.status", "WX-9", 3, to="todo", metadata={"kind": "feature", "playbook": "epic"}), pol, led)
    assert led.get("board:WX-9").data["playbook"] == "epic"
    assert not [t for t in led.transitions("board:WX-9") if t.rule == "playbooks.changed"]


# --- recording ------------------------------------------------------------------------------------------------------

def test_a_feature_running_the_change_playbook_is_recorded_from_its_first_event(tmp_path):
    pol, led = policy.load(team(tmp_path)), SQLiteLedger(tmp_path / "l.db")
    engine.apply(ev("issue.created", "WX-1", title="Export button", metadata={"kind": "Feature",
                                                                               "playbook": "change"}), pol, led)
    row = led.get("board:WX-1")
    assert row.data["work_kind"] == "feature" and row.data["playbook"] == "change"
    assert [t.rule for t in led.transitions("board:WX-1") if t.rule.startswith(("kinds.", "playbooks."))] == []


def test_a_re_type_adds_one_transition_of_its_own_and_a_repeat_adds_none(tmp_path):
    pol, led = policy.load(team(tmp_path)), SQLiteLedger(tmp_path / "l.db")
    engine.apply(ev("issue.created", "WX-2", metadata={"kind": "defect", "playbook": "change"}), pol, led)
    later = ev("issue.status", "WX-2", 5, to="in_progress", metadata={"kind": "feature", "playbook": "change"})
    t = engine.apply(later, pol, led)
    assert t is not None and t.rule != "kinds.retyped", "the event's own transition stays as it was"
    assert engine.apply(later, pol, led) is None
    retyped = [t for t in led.transitions("board:WX-2") if t.rule == "kinds.retyped"]
    assert len(retyped) == 1
    r = retyped[0]
    assert r.event == f"{later.id}#retyped" and r.at == later.at and r.verdict == "record"
    assert r.actor == "mandately" and r.actor_type == "bot", "the board says no one, so it is Mandately's record"
    assert r.reason == "Re-typed from defect to feature. The board did not record who changed it."
    assert led.get("board:WX-2").data["work_kind"] == "feature"
    assert not [t for t in led.transitions("board:WX-2") if t.rule == "playbooks.changed"]


def test_a_playbook_change_is_its_own_transition_and_an_event_without_metadata_changes_nothing(tmp_path):
    pol, led = policy.load(team(tmp_path)), SQLiteLedger(tmp_path / "l.db")
    engine.apply(ev("issue.created", "WX-3", metadata={"kind": "feature", "playbook": "change"}), pol, led)
    engine.apply(ev("issue.comment", "WX-3", 2, text="Looks bigger than one lane."), pol, led)
    assert led.get("board:WX-3").data["playbook"] == "change"
    engine.apply(ev("issue.status", "WX-3", 4, to="todo", metadata={"kind": "feature", "playbook": "epic"}),
                 pol, led)
    changed = [t for t in led.transitions("board:WX-3") if t.rule.startswith(("kinds.", "playbooks."))]
    assert [(t.rule, t.reason.split(".")[0]) for t in changed] == \
        [("playbooks.changed", "Playbook changed from change to epic")]


def test_a_kind_set_after_filing_is_kept_without_a_re_type_and_an_older_event_never_moves_it_back(tmp_path):
    pol, led = policy.load(team(tmp_path)), SQLiteLedger(tmp_path / "l.db")
    engine.apply(ev("issue.created", "WX-4", metadata={}), pol, led)
    engine.apply(ev("issue.status", "WX-4", 3, to="todo", metadata={"kind": "risk"}), pol, led)
    engine.apply(ev("issue.assigned", "WX-4", 1, assignee="dev", metadata={"kind": "debt"}), pol, led)
    assert led.get("board:WX-4").data["work_kind"] == "risk"
    assert not [t for t in led.transitions("board:WX-4") if t.rule == "kinds.retyped"]


def test_a_kind_outside_the_four_is_kept_as_written_and_read_as_not_typed(tmp_path):
    pol, led = policy.load(team(tmp_path)), SQLiteLedger(tmp_path / "l.db")
    engine.apply(ev("issue.created", "WX-5", metadata={"kind": "Chore"}), pol, led)
    assert led.get("board:WX-5").data["work_kind"] == "Chore"
    assert playbooks.mix(led, pol.playbooks)["kind"] == {"not typed": 1}


def test_the_marks_the_pack_names_are_read(tmp_path):
    doc = _with(lambda d: d.update(marks={"kind": "work_type", "playbook": "track"}))
    pol, led = policy.load(team(tmp_path, playbooks_yml=doc)), SQLiteLedger(tmp_path / "l.db")
    engine.apply(ev("issue.created", "WX-6", metadata={"work_type": "debt", "track": "epic", "kind": "defect"}),
                 pol, led)
    assert led.get("board:WX-6").data["work_kind"] == "debt" and led.get("board:WX-6").data["playbook"] == "epic"


def test_the_last_team_words_are_read_under_the_marks_the_pack_names(tmp_path):
    """STK-3280 (B62): the product/harness `type`, another system's `released_at`, `held_at` and `release_pos`, a fault
    `signature` and a filed incident's `severity` are marks, each read under the key the pack names, never by name."""
    from mandately.core import incident_reads, selection, twins
    from mandately.core.ledger import Row
    names = {"type": "share", "released_at": "freed_on", "held_at": "kept_on", "release_pos": "queue_at",
             "signature": "fault", "severity": "level"}
    pol = policy.load(team(tmp_path, playbooks_yml=_with(lambda d: d["marks"].update(names))))
    led = SQLiteLedger(tmp_path / "l.db")

    def put(key: str, title: str = "Fix the one CI collection failure", **md) -> Row:
        r = Row(id=f"board:{key}", kind="request", state="todo", opened=T0, updated=T0,
                data={"title": title, "metadata": md, "playbook": "incident"})
        led.put(r)
        return r
    put("WX-1", share="harness", type="product", freed_on="2026-11-10T08:00:00+00:00", queue_at="3", level="sev1",
        severity="low")
    put("WX-2", type="harness", released_at="2026-11-01T08:00:00+00:00", release_pos="1")
    assert [selection.kind_of(k, led, {}, pol) for k in ("WX-1", "WX-2")] == ["harness", "product"]
    assert selection._released_at("WX-1", led, pol) == datetime(2026, 11, 10, 8, 0, tzinfo=timezone.utc)
    assert selection._released_at("WX-2", led, pol) == T0                  # `released_at` is no mark here: filed
    order = {"order": {"admission": ["release_pos"]}}
    assert [selection._order(order, k, None, pol, led)[0] for k in ("WX-1", "WX-2")] == [3, 0]
    marks = selection.marks_of(pol)
    assert selection.stamped({"kept_on": "2026-11-10T09:00:00+00:00", "freed_on": "2026-11-10T08:00:00+00:00"},
                             T0, marks) == "held"
    assert selection.stamped({"held_at": "2026-11-10T09:00:00+00:00"}, T0, marks) is None
    a, b = put("WX-3", fault="host/asks", signature="x"), put("WX-4", fault="gate/asks", signature="x")
    assert twins.told_apart(a, b, led, pol) == "signature"
    assert twins.told_apart(put("WX-3", signature="host/asks"), put("WX-4", signature="gate/asks"), led, pol) is None
    filed = {r["issue"]: r["severity"] for r in incident_reads.filed(pol, led, T0, {})}
    assert filed["WX-1"] == "sev1" and filed["WX-2"] == ""


# --- the read -------------------------------------------------------------------------------------------------------

def test_with_the_private_pack_the_read_counts_kinds_with_not_typed_where_the_board_holds_none(tmp_path):
    """A control-plane-shaped ledger: the control plane files a defect as metadata `kind: defect`, and nothing else."""
    pol, led = policy.load(team(tmp_path, private_pack())), SQLiteLedger(tmp_path / "l.db")
    engine.apply(ev("issue.created", "STK-1", metadata={"ledger_kind": "request", "kind": "defect"}), pol, led)
    engine.apply(ev("issue.created", "STK-2", metadata={"ledger_kind": "request", "impact": "D"}), pol, led)
    engine.apply(ev("issue.created", "STK-3", metadata={"ledger_kind": "request", "kind": "defect",
                                                        "playbook": "incident"}), pol, led)
    engine.apply(ev("issue.created", "STK-4", metadata={"ledger_kind": "request", "playbook": "triage"}), pol, led)
    assert led.get("board:STK-1").data["work_kind"] == "defect"
    assert playbooks.mix(led, pol.playbooks) == {"kind": {"defect": 2, "not typed": 2},
                                                 "playbook": {"change": 2, "incident": 1, "not typed": 1}}


# --- a project's block ------------------------------------------------------------------------------------------------

def test_an_outcomes_block_is_read_from_a_project_description_and_the_old_heading_reads_the_same():
    text = ("Mandately's first outside team.\n\n## Outcomes\nStage: New development\noutcome:\n"
            "- Wexby Labs runs the watch on its own machine\n- The report reads from the ledger alone\n"
            "outcome: The owner is asked only at the edge\n\n## Notes\noutcome: not this one\n")
    got = playbooks.block(text)
    assert got == playbooks.Block("new_development", ("Wexby Labs runs the watch on its own machine",
                                                       "The report reads from the ledger alone",
                                                       "The owner is asked only at the edge"))
    old = playbooks.block(text.replace("## Outcomes", "## Initiative"))
    assert old == playbooks.Block(got.stage, got.outcomes, old=True), "STK-3055: `## Initiative` still reads"
    assert playbooks.block("No block here.") is None
    assert playbooks.block("## Outcomes\nstage: business\\_as\\_usual\noutcome: up").stage == \
        "business_as_usual", "a board editor's escapes are dropped"
    assert playbooks.block("## Outcomes\nstage: General availability\noutcome: up").stage == "general_availability", \
        "a stage is any name in words: whether the pack names it is core.health's"
    assert playbooks.block_text(got) == ("## Outcomes\nstage: new development\noutcome:\n- Wexby Labs runs the watch "
                                         "on its own machine\n- The report reads from the ledger alone\n- The owner "
                                         "is asked only at the edge")


@pytest.mark.parametrize("heading", ["## Outcomes", "## Initiative"])
@pytest.mark.parametrize("block,needle", [
    ("outcome: one", "`stage` is missing"),
    ("stage: 2026\noutcome: one", "stage `2026` is not a stage's name"),
    ("stage: retire\nstage: retire\noutcome: one", "`stage` is written twice"),
    ("stage: retire", "`outcome` is missing"),
    ("stage: retire\nowner: ann\noutcome: one", "`owner` is not a key here"),
    ("stage: retire\nThe users move first.", "`The users move first.` is neither"),
])
def test_a_malformed_block_is_refused_naming_the_key(heading, block, needle):
    with pytest.raises(playbooks.BlockError) as e:
        playbooks.block(f"{heading}\n{block}\n", where="Mandately")
    assert e.value.args[0].startswith(f"Mandately: {heading}: ") and needle in e.value.args[0], e.value.args[0]


@pytest.mark.parametrize("pack", ["default", OWN])
def test_what_each_phase_produces_reads_once_as_the_page_joins_it(pack):
    """Flows · Issues joins a phase's products with commas and one "and" (studio.js `andList`): an item that starts with
    "and" read "set before the run and and who reads it" (STK-3180)."""
    folder = policy.DEFAULT_PACK if pack == "default" else private_pack()
    doc = yaml.safe_load((folder / "playbooks.yml").read_text())
    for name, book in (doc.get("playbooks") or {}).items():
        for phase in book.get("phases") or []:
            made = [str(x) for x in phase.get("produces") or []]
            joined = ", ".join(made[:-1]) + " and " + made[-1] if len(made) > 1 else "".join(made)
            assert " and and " not in joined and not any(x.startswith("and ") for x in made), (name, phase["name"])
    question = next(p for p in doc["playbooks"]["measurement"]["phases"] if p["name"] == "question")
    assert question["produces"] == ["the bar, set before the run", "who reads it"]


def test_a_mark_reads_as_metadata_terms_any_key_holding_one_of_its_values():
    """STK-3629: a ship, host, ask or fix mark (`{key: value or [values]}`, `*` for any value) is read as a row's
    metadata terms are, by core.selection `decide`: in any case, without the spaces around it."""
    from mandately.core import selection
    ship = {"ledger_kind": ("ship",), "playbook": ("rollout", "deploy")}
    assert selection.marked({"ledger_kind": " Ship "}, ship) and selection.marked({"playbook": "deploy"}, ship)
    assert not selection.marked({"ledger_kind": "ask"}, ship) and not selection.marked(None, ship)
    assert not selection.marked({"ledger_kind": "ship"}, {})
    assert selection.marked({"host_session": True}, {"host_session": ("true", "1", "yes")})
    assert selection.marked({"fixes_incident": "x"}, {"fixes_incident": "*"})
    assert not selection.marked({"fixes_incident": ""}, {"fixes_incident": "*"})
