"""A category on each lifecycle.yml state (UI30, STK-3862): one of backlog, unstarted, started, completed and cancelled,
so a screen can group any team's states whatever their names. The schema holds the word, every pack and the team's
own rules name one on every state, and the loader gives a state without one its default, said once in
core.policy `categorised`: a terminal state is cancelled when its name says cancel or a state's `close_to` names it,
else completed; a request's or a build's state takes the category of the board status that maps to it, where that
status is named as the board's category; else started. A file written before categories loads as it is."""
from __future__ import annotations

import re
import shutil
from pathlib import Path

import pytest
import yaml

from conftest import private_pack
from mandately.cli import init
from mandately.core import policy
from mandately.evidence import rotation

PACKS = policy.DEFAULT_PACK.parent
KINDS = ("states", "build_states", "change_states", "run_states", "step_states", "incident_states", "ship_states",
         "spend_states", "main_states")


def _rules(tmp_path: Path, lifecycle: str) -> Path:
    d = tmp_path / "rules"
    shutil.copytree(policy.DEFAULT_PACK, d)
    (d / "lifecycle.yml").write_text(lifecycle)
    return d


def _pack() -> str:
    return (policy.DEFAULT_PACK / "lifecycle.yml").read_text()


def _without_categories(text: str) -> str:
    return re.sub(r"\{category: \w+\}", "{}", re.sub(r", category: \w+", "", text))


def test_every_pack_and_the_teams_own_rules_name_a_category_on_every_state():
    texts = {d.name: init.pack_text(d, "lifecycle.yml") for d in sorted(PACKS.iterdir()) if (d / "pack.yml").is_file()}
    texts |= {"default": _pack(), "own": (private_pack() / "lifecycle.yml").read_text()}
    for pack, text in texts.items():
        for kind, block in yaml.safe_load(text).items():
            if isinstance(block, dict) and isinstance(block.get("states"), dict):
                for name, spec in block["states"].items():
                    assert (spec or {}).get("category") in policy.CATEGORIES, f"{pack}: {kind}.states.{name}"


@pytest.mark.parametrize("category", policy.CATEGORIES)
def test_a_state_of_each_category_loads(tmp_path, category):
    text = _pack().replace("in_review: {owner: reviewer, category: started}",
                           f"in_review: {{owner: reviewer, category: {category}}}", 1)
    text = text.replace("resolved: {owner: owner, category: started,",
                        f"resolved: {{owner: owner, category: {category},", 1)
    pol = policy.load(_rules(tmp_path, text))
    assert pol.states["in_review"]["category"] == pol.incident_states["resolved"]["category"] == category


@pytest.mark.parametrize("old, new, path", [
    ("in_review: {owner: reviewer, category: started}", "in_review: {owner: reviewer, category: doing}",
     "request.states.in_review.category"),
    ("riding: {owner: ship, category: started}", "riding: {owner: ship, category: Started}",
     "ship.states.riding.category"),
    ("triaging: {owner: owner, category: started}", "triaging: {owner: owner, category: done}",
     "incident.states.triaging.category"),
])
def test_a_word_that_is_no_category_is_refused_by_the_schema(tmp_path, old, new, path):
    assert old in _pack()
    with pytest.raises(policy.PolicyError, match=rf"^lifecycle\.yml: {re.escape(path)}: `\w+` is not a category: "
                                                 r"one of backlog, unstarted, started, completed, cancelled"):
        policy.load(_rules(tmp_path, _pack().replace(old, new, 1)))


def test_a_file_without_categories_loads_with_the_defaults(tmp_path):
    old = _without_categories(_pack())
    assert "category:" not in yaml.safe_dump(yaml.safe_load(old))
    pol = policy.load(_rules(tmp_path, old))
    got = {kind: {k: v["category"] for k, v in getattr(pol, kind).items()} for kind in KINDS}
    by_status = {"backlog": "backlog", "todo": "unstarted", "in_progress": "started", "in_review": "started",
                 "blocked": "started", "done": "completed", "cancelled": "cancelled"}
    assert got["states"] == got["build_states"] == by_status     # a request's and a build's: their board statuses'
    assert got["change_states"] == {"open": "started", "reviewed": "started", "approved": "started",
                                    "merged": "completed", "closed": "completed", "reverted": "started"}
    assert got["run_states"] == {"queued": "started", "started": "started", "done": "completed",
                                 "failed": "completed", "cancelled": "cancelled"}
    assert got["incident_states"]["closed"] == got["ship_states"]["shipped"] == "completed"
    assert got["main_states"] == {"rerun": "started", "red": "started", "flaky": "completed", "green": "completed"}


def test_a_requests_state_takes_the_category_of_the_board_status_named_as_the_boards_category(tmp_path):
    pol = policy.load(_rules(tmp_path, """request:
  start: doing
  done: done
  states:
    filed: {owner: owner}
    triage: {owner: team}
    doing: {owner: assignee}
    done: {terminal: true}
    dropped: {terminal: true}
  board_status:
    backlog: filed
    review: triage        # the team's own word: the next status that maps to triage decides
    todo: triage
    in_progress: doing
    done: done
    cancelled: dropped    # a terminal state's category is its own rule's, never its status's
"""))
    assert {k: v["category"] for k, v in pol.states.items()} == {
        "filed": "backlog", "triage": "unstarted", "doing": "started", "done": "completed", "dropped": "completed"}


def test_the_default_rule_in_one_place():
    states = {"cancelled": {"terminal": True}, "Canceled": {"terminal": True}, "dropped": {"terminal": True},
              "won": {"terminal": True}, "triage": {}, "waiting": {"timeout_h": 3, "close_to": "dropped"},
              "idle": None, "parked": {"category": "backlog"}, "later": {}}
    status = {"waiting_on_board": "triage", "todo": "triage", "backlog": "later", "done": "won"}
    got = {k: v["category"] for k, v in policy.categorised(states, status).items()}
    assert got == {"cancelled": "cancelled", "Canceled": "cancelled", "dropped": "cancelled", "won": "completed",
                   "triage": "unstarted", "waiting": "started", "idle": "started", "parked": "backlog",
                   "later": "backlog"}
    # a kind Mandately names takes no `close_to`, so none is read there
    assert policy.categorised(states, status, closes=False)["dropped"]["category"] == "completed"


def test_a_keys_rotation_states_take_a_category_and_its_default(tmp_path):
    pol = policy.load(policy.DEFAULT_PACK)
    assert {k: v["category"] for k, v in rotation.load(tmp_path, pol).states.items()} == {
        "current": "backlog", "due": "unstarted", "retired": "completed"}
    pol = policy.load(_rules(tmp_path, _without_categories(_pack())))
    assert {k: v["category"] for k, v in rotation.load(tmp_path, pol).states.items()} == {
        "current": "started", "due": "started", "retired": "completed"}


def test_init_maps_a_board_status_to_the_first_state_of_its_category():
    """A board status the pack does not map, whose category names no state nor a row of the pack, goes to the pack's
    first state of the same category: a board's own word (Multica's `todo`) read as one, or one of the five itself."""
    states = {"filed": {"category": "backlog"}, "admitted": {"category": "unstarted"},
              "building": {"category": "started"}, "closed": {"terminal": True}, "dropped": {"terminal": True}}
    got = init.status_map([{"key": "triage", "category": "todo"}, {"key": "doing", "category": "started"},
                           {"key": "shipped", "category": "done"}, {"key": "wontdo", "category": "cancelled"},
                           {"key": "odd", "category": "elsewhere"}], states, {"backlog": "filed"})
    assert got == {"backlog": "filed", "triage": "admitted", "doing": "building", "shipped": "closed"}
