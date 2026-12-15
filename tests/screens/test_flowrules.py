"""Flows > Pull requests and Flows > Incidents (ui/src/screens/flowrules/, cli/flowrules.py): their tests, their places in the
menu and their rows of the headless check (cli/page.py)."""
from __future__ import annotations

import datetime
import json
import re
import shutil
import socket
import threading
from pathlib import Path

import pytest
import yaml

from mandately.cli import admin, flowrules, inbox, laptop
from mandately.core import policy
from stack_page import (HISTORY_CONTROL, SCHEMES, WIDTHS, _Frames, _listed, _shots, _slug, _until, address,  # noqa: F401
                        element_frame, frame, made_weeks, on_laptop, open_fold, open_view, repo, scenario, scenario_files, sh)
from test_admin import setting_stack  # noqa: F401 - the stack whose git connection opens a pull request
from test_signin import multica  # noqa: F401 - fixtures

PLACES = {"area:flows-pull-requests": ("Flows", "Pull requests", 30), "area:flows-incidents": ("Flows", "Incidents", 50)}
FRAMED = {v: ("Flows (each)", _listed("Flows (each)")) for v in ("area:flows-pull-requests", "area:flows-incidents")}
FRAMED_AT = {"area:flows-pull-requests": 110, "area:flows-incidents": 130}

# The scenarios where these screens draw something different: an empty ledger, the stack's with its counts and weeks, and
# mand admin on a laptop with the rules alone. The headless check frames every scenario "Flows (each)" lists (FRAMED),
# and a browser test over the `scenario` fixture pays a made week and a watch pass for each (AGENTS.md "L0 checks").
FLOWS_SEEN = ["First run", "Rules on", "Laptop"]
NOW = datetime.datetime(2026, 11, 20, 12, tzinfo=datetime.timezone.utc)


def _pack(name: str) -> dict:
    return yaml.safe_load((policy.DEFAULT_PACK / name).read_text())


# A team's own sensitive.yml with every key the merge check holds, and a lifecycle.yml whose `open` waits 24 hours and
# asks again after 12, then Bo's `go`; the rest is the default pack's.
SENSITIVE = {**_pack("sensitive.yml"), "keys": {"names": ["PAYMENT_API_KEY"]}, "generated": ["*.lock", "dist/*"],
             "max_blob_mb": 5, "known_red": [{"repo": "wexby/api", "check": "e2e-flaky", "issue": "WX-41"}]}
LIFECYCLE = _pack("lifecycle.yml")
LIFECYCLE["change"]["states"]["open"] = {"owner": "go", "timeout_h": 24, "repeat_h": 12, "escalate_to": "owner"}
FLOWS_PR_FILES = {"sensitive.yml": yaml.safe_dump(SENSITIVE, sort_keys=False),
                  "lifecycle.yml": yaml.safe_dump(LIFECYCLE, sort_keys=False)}


# --- the reads (cli/flowrules.py) --------------------------------------------------------------------------------------
def _team(tmp_path, **files) -> policy.PolicySet:
    import shutil
    folder = tmp_path / ".mandately"
    shutil.copytree(policy.DEFAULT_PACK, folder)
    for name, text in files.items():
        if text is None:
            (folder / name).unlink()
        else:
            (folder / name).write_text(text)
    return policy.load(folder)


def test_a_changes_values_say_where_they_come_from(tmp_path):
    d = flowrules.changes(_team(tmp_path, **FLOWS_PR_FILES), None, None, NOW)
    assert d["read"] is False and "review" not in d
    assert [s["name"] for s in d["states"]] == ["open", "reviewed", "approved", "merged", "closed", "reverted"]
    first = d["states"][0]
    assert first["events"] == ["pr.opened"] and (first["owner"], first["timeout_h"], first["repeat_h"]) == ("go", 24, 12)
    assert first["from"]["timeout_h"] == {"layer": "team", "file": "lifecycle.yml", "key": "change.states.open.timeout_h",
                                          "set": True}
    assert d["states"][1]["from"]["timeout_h"]["set"] is False
    assert d["states"][3]["events"] == ["pr.merged", "push.main"] and d["states"][3]["terminal"]
    h = d["holds"]
    assert h["keys"]["values"] == ["PAYMENT_API_KEY"] and h["keys"]["from"]["key"] == "keys.names"
    assert h["max_blob"]["mb"] == 5 and h["known_red"]["values"] == [{"repo": "wexby/api", "check": "e2e-flaky",
                                                                       "issue": "WX-41"}]
    # classes.yml leaves review_rounds out: Mandately's own default, 2, from core/policy.py, never the default pack
    assert h["rounds"] == {"n": 2, "from": {"layer": "Mandately's own default", "file": "core/policy.py", "key": "ROUNDS",
                                            "set": True}}
    assert h["steward"]["agent"] is None
    assert [r["locked"] for r in d["refused"]] == [False, True]                   # the catch-all is a must-have
    assert d["rules"]["refused"] == {"file": "selection.yml", "key": "refused"}         # the pack's copy is the team's


def test_a_refused_row_is_locked_as_the_library_locks_it():
    # core.selection `locked`: the catch-all, and a row naming a fact that keeps a person's word, which Files refuses to
    # change (refused's schema takes none of those facts in a file today; the screen reads the one definition anyway)
    rows = flowrules.refused_rows([{"when": ["not own_change"], "then": "update", "why": "an agent's"},
                                   {"when": ["held"], "then": "leave", "why": "held work waits"},
                                   {"when": ["not held"], "then": "update", "why": "not held"},
                                   {"when": [], "then": "leave", "why": "the rest"}])
    assert [r["locked"] for r in rows] == [False, True, False, True]


def test_an_incidents_states_take_the_default_packs_block_where_the_team_has_none(tmp_path):
    lc = _pack("lifecycle.yml")
    del lc["incident"]
    d = flowrules.incidents(_team(tmp_path, **{"lifecycle.yml": yaml.safe_dump(lc), "shift.yml": None}), {}, None, NOW)
    assert [s["name"] for s in d["states"]] == ["open", "triaging", "waiting", "resolved", "closed"]
    assert d["states"][1]["owner"] == "owner"
    assert d["states"][1]["from"]["owner"] == {"layer": "default pack", "file": "lifecycle.yml",
                                               "key": "incident.states.triaging.owner", "set": True}
    assert d["sources"] == {"alerts": [], "from": {"layer": "team", "file": "connections.yml", "key": "alerts",
                                                   "set": False}}
    assert d["fixes"]["labels"]["values"] == ["hotfix", "incident"] and d["fixes"]["trailer"] == "Fixes-Incident:"
    assert d["shift"] == {"rules": False, "from": {"layer": "team", "file": "shift.yml", "key": "triggers",
                                                   "set": False}}


def test_the_shift_and_sources_read_as_the_rules_give_them(tmp_path):
    d = flowrules.incidents(_team(tmp_path), {"alerts": [{"kind": "grafana"}, {"kind": "sentry"}]}, None, NOW,
                            tmp_path / ".mandately")
    assert [(a["kind"], a["from"]["key"]) for a in d["sources"]["alerts"]] == [("grafana", "alerts[0].kind"),
                                                                              ("sentry", "alerts[1].kind")]
    sh = d["shift"]
    assert sh["rules"] and [t["name"] for t in sh["triggers"]] == ["sev1"]
    t = sh["triggers"][0]
    assert (t["raises"], t["starts_first"], t["exit"]) == (["severity sev1", "severity critical"], ["defect", "risk"],
                                                           "resolved")
    assert t["until"] == "the incident is resolved" and [r["then"] for r in t["rows"]] == ["end", "end", "raise",
                                                                                          "raise", "none"]
    assert t["from"]["starts_first"]["key"] == "triggers.sev1.starts_first"
    assert [r["from"]["key"] for r in t["rows"]] == [f"triggers.sev1.rows[{i}]" for i in range(5)]   # each row's own
    assert d["states"][0]["from"]["held_by"] == {"layer": "team", "file": "people.yml", "key": "owner", "set": True}
    assert d["fixes"]["mark_from"] == {"layer": "Mandately's own default", "file": "core/incidents.py", "key": "MARK",
                                       "set": True}
    assert sh["keeps"]["values"] == ["expedite"] and (sh["quiet"]["below"], sh["quiet"]["passes"]) == (0.3, 1440)
    # the watch's cadence, so the passes read as a time: the default pack's schedule.yml copied as the team's
    assert sh["quiet"]["watch"] == {"seconds": 60, "every": "every minute",
                                    "from": {"layer": "team", "file": "schedule.yml", "key": "jobs.watch.every",
                                             "set": True}}
    assert sh["services"] == []


# --- edited in place (STK-4068, outcome 2's item 6) -------------------------------------------------------------------
# Each value of the change's and the incident's states and events, what the merge check holds, how a fix and an ask are
# marked and shift.yml: one setting (shell.js `setting`), its one line made on the file as written and checked by the
# stack (`/api/where`, `/api/setting`, cli/admin.py), then a pull request like any setting's (tests/test_admin.py holds
# the pull request itself).
def _admin(tmp_path, drop: tuple[str, ...] = ()) -> admin.Admin:
    """A team whose rules are the whole default pack, written into its own folder, less the blocks `drop` names
    (`lifecycle.yml:change`)."""
    shutil.copytree(policy.DEFAULT_PACK, tmp_path / ".mandately")
    for at in drop:
        name, block = at.split(":")
        f = tmp_path / ".mandately" / name
        doc = yaml.safe_load(f.read_text())
        doc.pop(block)
        f.write_text(yaml.safe_dump(doc, sort_keys=False))
    return admin.Admin(tmp_path)


def _change(a: admin.Admin, file: str, key, value=None, ops=None) -> dict:
    """What the page asks the stack for a field's change: where it is, then its line and the check."""
    w = a.where(file, json.dumps(list(key)))
    return a.setting({"file": file, "hash": w["hash"], **({"ops": ops} if ops is not None else
                                                         {"key": w["key"], "value": value})})


def _held(file: str, key) -> list:
    """The fields the two screens register (`page.Field`) for exactly `key`: a row's part `[]` stands for any one name
    or place there, and nothing else stands for more (a field of a row holds no column it does not name)."""
    return [f for f in flowrules.FIELDS if f.file == file and len(f.key) == len(key)
            and all(a == "[]" or a == b for a, b in zip(f.key, key))]


CS, IS = ["change", "states"], ["incident", "states"]
ONE_LINE = [
    ("a change state's hours", "lifecycle.yml", [*CS, "open", "timeout_h"], 24,
     ["-    open: {category: started}", "+    open: {category: started, timeout_h: 24}"]),
    ("who holds a change state", "lifecycle.yml", [*CS, "open", "owner"], "go",
     ["-    open: {category: started}", "+    open: {category: started, owner: go}"]),
    ("a change state that ends it", "lifecycle.yml", [*CS, "closed", "terminal"], None,
     ["-    closed: {terminal: true, category: cancelled}", "+    closed: {category: cancelled}"]),
    ("a change state's category", "lifecycle.yml", [*CS, "open", "category"], "unstarted",
     ["-    open: {category: started}", "+    open: {category: unstarted}"]),
    ("a change state's review step", "lifecycle.yml", [*CS, "open", "review", "by"], ["reviewer"],
     ["-    open: {category: started}", "+    open: {category: started, review: {by: [reviewer]}}"]),
    ("an event moved to another state", "lifecycle.yml", ["change", "events", "push.main"], "open",
     ["-    push.main: merged         # a push straight to the default branch",
      "+    push.main: open           # a push straight to the default branch"]),
    ("a stalled change's minutes", "lifecycle.yml", ["change", "unstarted_after_min"], 15,
     ["-  unstarted_after_min: 10   # a change that passed its merge check with none of its checks started (a conflict:",
      "+  unstarted_after_min: 15   # a change that passed its merge check with none of its checks started (a conflict:"]),
    ("fresh runs before a red", "lifecycle.yml", ["change", "red_retry"], False,
     ["-  red_retry: true           # a change whose required check is red at a commit gets fresh runs there before its",
      "+  red_retry: false          # a change whose required check is red at a commit gets fresh runs there before its"]),
    ("an incident state's hours", "lifecycle.yml", [*IS, "triaging", "timeout_h"], 4,
     ["-    triaging: {owner: owner, category: started}     # its issue is with the Ops agent",
      "+    triaging: {owner: owner, category: started, timeout_h: 4}  # its issue is with the Ops agent"]),
    ("who holds an incident state", "lifecycle.yml", [*IS, "waiting", "owner"], "go",
     ["-    waiting: {owner: owner, category: unstarted}    # nobody triages it, so the owner was asked",
      "+    waiting: {owner: go, category: unstarted}    # nobody triages it, so the owner was asked"]),
    ("a credential name a change may add", "sensitive.yml", ["keys", "names"], ["PAYMENT_API_KEY"],
     ["+keys:", "+  names: [PAYMENT_API_KEY]"]),
    ("the largest file", "sensitive.yml", ["max_blob_mb"], 5, ["+max_blob_mb: 5"]),
    ("a check known red, with its issue", "sensitive.yml", ["known_red"], [{"repo": "api", "check": "e2e", "issue": "WX-41"}],
     ["+known_red: [{repo: api, check: e2e, issue: WX-41}]"]),
    ("a generated path", "sensitive.yml", ["generated"], ["dist/*"], ["+generated: [dist/*]"]),
    ("review rounds", "classes.yml", ["review_rounds"], 3, ["+review_rounds: 3"]),
    ("a fix's labels", "lifecycle.yml", ["fixes", "labels"], ["hotfix"],
     ["-  labels: [hotfix, incident]", "+  labels: [hotfix]"]),
    ("a fix's board field", "lifecycle.yml", ["fixes", "metadata"], {"kind": "fix"},
     ['-  metadata: {}              # a metadata key and the value that marks a fix, e.g. {kind: incident}; "*" is any value',
      '+  metadata: {kind: fix}     # a metadata key and the value that marks a fix, e.g. {kind: incident}; "*" is any value']),
    ("an ask's title", "lifecycle.yml", ["asks", "title"], "^ask:", ["+  title: '^ask:'"]),
    ("an ask's board field", "lifecycle.yml", ["asks", "metadata"], {"ledger_kind": "ask", "asks": True},
     ["-  metadata: {ledger_kind: ask}", "+  metadata: {ledger_kind: ask, asks: true}"]),
    ("a service", "shift.yml", ["services", "api"],
     {"measures": "share under 500 ms", "target": "99.5%", "window": 28, "owner": "owner"},
     ["-services: {}              # what you measure, each with its owner, a person in people.yml:",
      "+services: {api: {measures: share under 500 ms, target: 99.5%, window: 28, owner: owner}}  # what you measure, "
      "each with its owner, a person in people.yml:"]),
    ("what a trigger starts first", "shift.yml", ["triggers", "sev1", "starts_first"], ["defect"],
     ["-    starts_first: [defect, risk]", "+    starts_first: [defect]"]),
    ("what keeps its place", "shift.yml", ["keeps"], ["expedite", "fixed_date"],
     ["-keeps: [expedite]         # the classes that keep their place ahead of the shifted kinds of work",
      "+keeps: [expedite, fixed_date]  # the classes that keep their place ahead of the shifted kinds of work"]),
    ("the quiet period's share", "shift.yml", ["quiet", "below"], 0.2,
     ["-  below: 0.3              # asks the owner what starts next: the next project or a push on debt",
      "+  below: 0.2              # asks the owner what starts next: the next project or a push on debt"]),
]


@pytest.mark.parametrize("what,file,key,value,lines", ONE_LINE, ids=[c[0] for c in ONE_LINE])
def test_each_field_makes_its_one_line_and_passes_the_check(tmp_path, what, file, key, value, lines):
    """Each value the two screens edit: the line its field makes in the file as written (a key inside a mapping on
    one line sets the mapping whole), the check passes it, and a registered field holds the key."""
    r = _change(_admin(tmp_path), file, key, value)
    assert (r["lines"], r["ok"], r["problem"]) == (lines, True, None), r["problem"] or r["lines"]
    assert _held(file, key), f"{what}: no screen holds {file} {'.'.join(key)} as a field"


def test_a_trigger_rows_change_as_one_table(tmp_path):
    """A trigger's rows are one setting (cli/admin.py `rows`): a new row above the catch-all is the one line it adds."""
    a = _admin(tmp_path)
    rows = yaml.safe_load((policy.DEFAULT_PACK / "shift.yml").read_text())["triggers"]["sev1"]["rows"]
    new = [*rows[:4], {"when": ["incident", "severity=sev2"], "then": "raise", "why": "the incident {name}"}, rows[4]]
    r = _change(a, "shift.yml", ["triggers", "sev1", "rows"], new)
    assert r["ok"], r["problem"]
    assert r["lines"] == ["+      - {when: [incident, severity=sev2], then: raise, why: 'the incident {name}'}"]
    assert _held("shift.yml", ["triggers", "sev1", "rows"])


def test_a_state_renamed_takes_every_event_that_moves_a_change_there(tmp_path):
    """A change state's name (flowrules.js `frRename`, as today's editor's `renameIn`): the key renamed in place, then
    each event that moved a change there set to the new name, in one pull request; the name alone is refused by the
    check, and a name another state has is refused, nothing changed."""
    a = _admin(tmp_path)
    ops = [{"op": "rename", "key": [*CS, "reviewed"], "to": "looked_at"},
           {"op": "set", "key": ["change", "events", "pr.review"], "value": "looked_at"}]
    r = _change(a, "lifecycle.yml", [*CS, "reviewed"], ops=ops)
    assert (r["ok"], r["lines"]) == (True, ["-    reviewed: {category: started}", "+    looked_at: {category: started}",
                                            "-    pr.review: reviewed", "+    pr.review: looked_at"])
    alone = _change(a, "lifecycle.yml", [*CS, "reviewed"], ops=ops[:1])
    assert alone["problem"] == "lifecycle.yml: change.events.pr.review moves to `reviewed`, not a state"
    with pytest.raises(admin.Refused, match="`change.states.open` is there already"):
        _change(a, "lifecycle.yml", [*CS, "reviewed"], ops=[{**ops[0], "to": "open"}, {**ops[1], "value": "open"}])
    assert _held("lifecycle.yml", [*CS, "reviewed"])


def test_add_an_event_moves_it_from_the_state_it_moves_to_now(tmp_path):
    """Add an event sets the one key: an event moves a change to one state, so it is never named twice, and the state
    it leaves keeps no way in unless another event moves a change there (the check names it)."""
    a = _admin(tmp_path)
    moved = _change(a, "lifecycle.yml", ["change", "events", "push.main"], "approved")
    assert moved["ok"] and [x[0] for x in moved["lines"]] == ["-", "+"] and "push.main: approved" in moved["lines"][1]
    left = _change(a, "lifecycle.yml", ["change", "events", "pr.review"], "open")
    assert (left["ok"], left["lines"]) == (False, ["-    pr.review: reviewed", "+    pr.review: open"])
    assert left["problem"] == ("lifecycle.yml: change.states.reviewed: no event moves work into it, so work never "
                               "reaches it. Map one to it, or remove the state")
    assert [e["event"] for e in flowrules.changes(policy.load(tmp_path / ".mandately"), None, None, NOW)["events"]] == [
        "pr.opened", "pr.review", "pr.approved", "pr.merged", "push.main", "pr.closed", "change.reverted"]


REFUSALS = [
    ("an event every change needs, taken out", "lifecycle.yml", ["change", "events", "pr.opened"], None,
     "lifecycle.yml: change.events needs `pr.opened`"),
    ("an event to no state", "lifecycle.yml", ["change", "events", "pr.review"], "nowhere",
     "lifecycle.yml: change.events.pr.review moves to `nowhere`, not a state"),
    ("a second ask with no first", "lifecycle.yml", [*CS, "open", "repeat_h"], 4,
     "lifecycle.yml: change.states.open.repeat_h needs a `timeout_h`: the second ask comes `repeat_h` hours after the "
     "first"),
    # a state whose owner names nobody: an empty name the schema refuses, and a name no right or role holds, which the
    # loader refuses since STK-4135. A state with no `owner` is the owner's (core/timeouts.py), no refusal.
    ("a state whose owner is empty", "lifecycle.yml", [*CS, "open", "owner"], "",
     "lifecycle.yml: change.states.open.owner names who holds work here: owner, team, assignee, reviewer or a right in "
     "people.yml"),
    ("a state whose owner names nobody", "lifecycle.yml", [*CS, "open", "owner"], "nobody",
     "lifecycle.yml: change.states.open.owner: `nobody` names nobody Mandately knows. Give owner, team, assignee or "
     "reviewer, or a right in people.yml (accept, appetite, class, decide, go, hold, pause, release, resume, ship, stop)"),
    ("an incident state that ends it before closed", "lifecycle.yml", [*IS, "resolved", "terminal"], True,
     "lifecycle.yml: incident.states.resolved: only `closed` is terminal, and it always is"),
    ("review rounds below 1", "classes.yml", ["review_rounds"], 0,
     "classes.yml: `review_rounds` is a whole number of rounds, 1 or more"),
    ("a known red check with no issue key", "sensitive.yml", ["known_red"], [{"repo": "api", "check": "e2e", "issue": "soon"}],
     'sensitive.yml: known_red entry 1: `issue` is an issue\'s key, such as WX-12, not "soon"'),
    ("a trigger with no service", "shift.yml", ["triggers", "sev1", "rows"],
     [{"when": ["incident", "resolved"], "then": "end", "why": "it is resolved"},
      {"when": ["budget_api"], "then": "raise", "why": "the api budget is spent"},
      {"when": [], "then": "none", "why": "the rest"}],
     "shift.yml: triggers.sev1.rows[1].when: `budget_api`: api is not a service in `services`"),
    ("a service with no owner in people.yml", "shift.yml", ["services", "api"],
     {"measures": "share under 500 ms", "target": "99.5%", "window": "28 days", "owner": "nobody@wexby.test"},
     "shift.yml: services.api.owner: nobody@wexby.test is not a person in people.yml. Name the owner or someone with a "
     "right there, never an agent"),
    ("the Steward's canary with no Steward", "sensitive.yml", ["steward", "canary", "every_days"], 3,
     "sensitive.yml: `steward` holds `agent`, `merges` and, optionally, `canary`"),
    ("a service with half its row", "shift.yml", ["services", "api"], {},
     "shift.yml: services.api: every service says what it measures, its target, its window and its owner, a person in "
     "people.yml, such as `window: 28 days`"),
]


@pytest.mark.parametrize("what,file,key,value,problem", REFUSALS, ids=[c[0] for c in REFUSALS])
def test_a_change_the_check_refuses_says_why_in_its_own_words(tmp_path, what, file, key, value, problem):
    """A refused change names what is wrong as the load does, and the page then opens nothing (shell.js `setting`
    switches its pull request off while the check refuses)."""
    r = _change(_admin(tmp_path), file, key, value)
    assert (r["ok"], r["problem"]) == (False, problem)
    assert r["lines"]                                       # the line it would make is still shown


def test_a_key_under_a_block_the_file_lacks_writes_the_packs_block(tmp_path):
    """lifecycle.yml's `change`, `incident` and `asks` are read whole from the default pack where the team's file has
    none (core.policy `_default_block`): their fields say the pack's value counts, and a change writes the pack's block
    with it (cli/admin.py `_from_pack`), so the rest of the block still counts."""
    a = _admin(tmp_path, drop=("lifecycle.yml:change", "lifecycle.yml:incident"))
    w = a.where("lifecycle.yml", json.dumps([*IS, "triaging", "owner"]))
    assert (w["value"], w["counts"]) == ("owner", "default pack")
    r = _change(a, "lifecycle.yml", [*CS, "open", "timeout_h"], 24)
    assert r["ok"], r["problem"]
    assert r["lines"][0] == "+change:" and "+    open: {category: started, timeout_h: 24}" in r["lines"], r["lines"]
    assert any(x.startswith("+  events: {pr.opened: open,") for x in r["lines"]), r["lines"]   # the pack's events too
    shift = tmp_path / ".mandately" / "shift.yml"           # a file the loader reads from the team's folder alone
    shift.unlink()
    w = a.where("shift.yml", json.dumps(["keeps"]))
    assert (w["counts"], w["value"]) == (None, None) and w["line"] == "not set"
    r = _change(a, "shift.yml", ["keeps"], ["expedite", "fixed_date"])
    assert r["ok"] and r["missing"] == "Your folder has no shift.yml: this writes the default pack's with your change."


# What the editors before these screens changed (`flow:change`, `flow:incident`), each a setting here: (the editor, what
# it changed, the file, the key, the value). The editors are gone; STK-3668's parity table names each row's home.
TODAY = [
    ("flow:change", "an event that moves a change here", "lifecycle.yml", ["change", "events", "push.main"], "open"),
    ("flow:change", "an event taken off", "lifecycle.yml", ["change", "events", "pr.closed"], None),
    ("flow:change", "who holds a state", "lifecycle.yml", [*CS, "open", "owner"], "go"),
    ("flow:change", "whether a state ends it", "lifecycle.yml", [*CS, "approved", "terminal"], True),
    ("flow:change", "due within", "lifecycle.yml", [*CS, "open", "timeout_h"], 24),
    ("flow:change", "ask again every", "lifecycle.yml", [*CS, "open", "repeat_h"], 12),
    ("flow:change", "then ask", "lifecycle.yml", [*CS, "open", "escalate_to"], "owner"),
    ("flow:incident", "who holds a state", "lifecycle.yml", [*IS, "triaging", "owner"], "go"),
    ("flow:incident", "due within", "lifecycle.yml", [*IS, "triaging", "timeout_h"], 4),
    ("flow:incident", "ask again every", "lifecycle.yml", [*IS, "triaging", "repeat_h"], 2),
    ("flow:incident", "then ask", "lifecycle.yml", [*IS, "triaging", "escalate_to"], "go"),
    ("flow:incident", "a fix's board labels", "lifecycle.yml", ["fixes", "labels"], ["hotfix"]),
    ("flow:incident", "a fix's board projects", "lifecycle.yml", ["fixes", "projects"], ["Operations"]),
    ("flow:incident", "an ask's title pattern", "lifecycle.yml", ["asks", "title"], "^ask:"),
]


@pytest.mark.parametrize("editor,what,file,key,value", TODAY, ids=[f"{e}: {w}" for e, w, *_ in TODAY])
def test_nothing_flow_change_or_flow_incident_could_change_is_missing(tmp_path, editor, what, file, key, value):
    """Each change today's editor made is a setting here, drawn as a field: it changes its lines of the file (a
    rename is held above; what the check then says is each refusal's test), and a registered field holds it."""
    a = _admin(tmp_path)
    w = a.where(file, json.dumps(key))
    assert w["control"] is not None, what
    r = _change(a, file, key, value)
    assert r["changed"] and r["lines"], what
    assert _held(file, key), what


def _schema_keys(name: str, under: tuple[str, ...] = ()) -> set[tuple[str, ...]]:
    """Every key a file's schema names under `under`, down to a value: a table of named rows (`x-map`) by its row's
    columns, a row as `[]`; a list of rows, or a value, ends a key."""
    from mandately.core import schema
    out: set[tuple[str, ...]] = set()

    def walk(at: tuple[str, ...]) -> None:
        node = schema.at_path(name, list(at)) if at else schema.expanded(name)
        if node.get("x-map") and isinstance(node.get("items"), dict) and not node.get("x-map-value"):
            row = schema.at_path(name, [*at, "[]"]) or node["items"]       # the row as its `$ref` names it
            for col in row.get("properties") or {}:
                if col != node["x-map"]:
                    walk((*at, "[]", col))
            return
        if node.get("type") == "object" and node.get("properties"):
            for key in node["properties"]:
                walk((*at, key))
            return
        out.add(at)
    walk(under)
    return out


def _unheld(fields) -> list[str]:
    """Each key of lifecycle.yml's `change`, `incident`, `fixes` and `asks`, shift.yml and sensitive.yml's merge-check
    keys that `fields` holds no field for, exactly (a row's part as `[]`), and `FILES_ONLY` does not name, exactly; a
    held key no field fits is a mistake, named."""
    from mandately.core import schema
    keys = {("lifecycle.yml", k) for b in ("change", "incident", "fixes", "asks") for k in _schema_keys("lifecycle.yml", (b,))}
    keys |= {("shift.yml", k) for k in _schema_keys("shift.yml")}
    keys |= {("sensitive.yml", k) for h in flowrules.HOLDS for k in _schema_keys("sensitive.yml", (h,) if isinstance(h, str) else h)}
    keys |= {("classes.yml", ("review_rounds",))}
    missing = []
    for file, key in sorted(keys):
        if (file, ".".join(key)) in admin.FILES_ONLY:       # named Files only, exactly
            continue
        held = [f for f in fields if f.file == file and (len(f.key) == len(key) or len(f.key) == len(key) + 1 and
                                                         f.key[-1] in ("[]", "*"))      # a table drawn row by row
                and all(a == "[]" or a == b for a, b in zip(f.key, key))]
        if not held:
            missing.append(f"{file} {'.'.join(key)}")
            continue
        at = [("x" if k in ("[]", "*") else k) for k in held[0].key]
        assert admin.control(file, at, schema.at_path(file, at)) is not None, f"{file} {'.'.join(key)} draws no field"
    return missing


def test_every_key_of_the_blocks_it_holds_is_a_field_here_or_named_files_only():
    """lifecycle.yml's `change`, `incident`, `fixes` and `asks`, shift.yml whole and sensitive.yml's merge-check keys:
    each key a field the two screens hold (`FIELDS`, served at /api/fields), or the Inbox for its rules (`asks`, `step`,
    STK-5766), and drawn as one (cli/admin.py `control`), or named Files only with why (`FILES_ONLY`)."""
    assert _unheld((*flowrules.FIELDS, *inbox.FIELDS)) == []
    assert all(why for (n, _), why in admin.FILES_ONLY.items())
    assert len(_schema_keys("lifecycle.yml", ("change",))) == 27       # the states' keys too, each by its column


def test_the_guard_finds_a_key_whose_field_is_taken_out():
    """The guard is no prefix match: with every change state's field taken out but its name, each of their keys is
    named, as is a service's column with only the whole row left."""
    states = [f for f in flowrules.FIELDS if f.key[:3] == ("change", "states", "[]") and len(f.key) > 3]
    columns = [f for f in flowrules.FIELDS if f.key[:2] == ("services", "[]") and len(f.key) > 2]
    missing = _unheld([*(f for f in flowrules.FIELDS if f not in states and f not in columns), *inbox.FIELDS])
    assert {"lifecycle.yml change.states.[].owner", "lifecycle.yml change.states.[].timeout_h",
            "lifecycle.yml change.states.[].review.rounds", "shift.yml services.[].owner"} <= set(missing)
    assert len(missing) == len(states) + len(columns)


def _at_tab(p, tab: str | None, frames=None) -> None:
    """The page drawn now on one of its tabs, opened by its address (`?tab=`; None, the first, is the plain address),
    its settings' answers in."""
    at, _, own = p.url.partition("#")                                    # mand admin's token stays in the fragment
    p.goto(at.split("?")[0] + (f"?tab={tab}" if tab else "") + (f"#{own}" if own else ""))
    p.locator(f"[data-main] [role=tabpanel]{f'[data-panel={tab}]' if tab else ''} [data-setting-layers]").first.wait_for()
    if frames:
        p.locator("[data-skeleton]").first.wait_for(state="detached")          # the menu's reads too, not the page's alone
        frames._quiet()


# --- Flows > Pull requests and Incidents edited in place: the edit states framed (STK-4068) ---------------------------
EDITED_AT = [(1280, "light"), (1280, "dark"), (400, "light"), (400, "dark")]


@pytest.mark.parametrize("width,scheme", EDITED_AT)
def test_flows_edits_each_value_in_place_and_says_what_the_check_refuses(frame, browser, tmp_path, monkeypatch, width,
                                                                          scheme):
    """On the stack, as Bo (a right in people.yml): Add an event, a state renamed, a wait, a known red check, review
    rounds below 1 refused, a fix's board field, a trigger's rows and a new service, each its one line in words; then
    as Cara (no right) every field switched off, naming who may."""
    import os
    from pathlib import Path
    shots = Path(os.environ.get("MAND_SHOTS_DIR") or tmp_path)
    shots.mkdir(parents=True, exist_ok=True)
    shutil.copy(policy.DEFAULT_PACK / "shift.yml", frame.rules / "shift.yml")
    sh(frame.rules.parent, "git", "add", ".")
    sh(frame.rules.parent, "git", "commit", "--quiet", "-m", "The default pack's shift")
    sh(frame.rules.parent, "git", "push", "--quiet", "origin", "HEAD:main")
    monkeypatch.setattr(admin, "REFRESH_EVERY", 0.0)
    errors: list[str] = []

    def opened(token, view):
        pg = browser.new_page(viewport={"width": width, "height": 900}, color_scheme=scheme)
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.goto(frame.url.rstrip("/") + address(view))                  # its address in the app (decision 1)
        pg.fill("#mand-token", token)
        pg.click("button[type=submit]")
        pg.wait_for_selector(f"[data-main][data-shown='{view}'] [data-setting-layers]")
        return pg

    def shot(pg, where, name):
        assert pg.evaluate("document.documentElement.scrollWidth") <= width, name
        element_frame(pg, pg.locator(where).first, shots / f"flowrules-{name}-{width}-{scheme}.png")

    def changed(st):
        st.locator("[data-setting-change] .diff, [data-setting-problem], [data-setting-refused]").first.wait_for()
        return st.locator("[data-setting-change] .diff span").all_inner_texts()

    p = opened("tok-bo", "area:flows-pull-requests")
    try:
        main = p.locator("[data-main]")
        detail = main.locator("section.detail")
        # Add an event: push.main moves a change to Open, no longer to Merged (an event moves a change to one state)
        p.get_by_label("Add an event").select_option("push.main")
        added = detail.locator("[data-event-add='push.main'] [data-setting]")
        assert changed(added) == ["-    push.main: merged         # a push straight to the default branch",
                                  "+    push.main: open           # a push straight to the default branch"]
        assert added.locator("[data-setting-says]").inner_text() == "push.main moves a change to open, no longer to merged."
        shot(p, "section.detail", "event-added")
        added.locator("[data-setting-discard]").click()
        _until(lambda: detail.locator("[data-event-add]").count() == 0, "Discard takes the added event away")
        # a wait: 24 hours, said in words, with the layer that counts
        due = detail.locator("[data-setting='lifecycle.yml change.states.open.timeout_h']")
        assert due.locator("[data-setting-layers] li").all_inner_texts() == [
            "the default pack · packs/default/lifecycle.yml · no value",                  # the company once, above;
            "team · lifecycle.yml · no value"]                                             # neither sets it (STK-4103)
        assert main.locator("[data-setting-company]").count() == 1                         # STK-4137: never on each field
        due.get_by_label("Due within, hours").fill("24")
        assert changed(due) == ["-    open: {category: started}", "+    open: {category: started, timeout_h: 24}"]
        assert due.locator("[data-setting-says]").inner_text() == "Open is due within 24 hours."
        # a state renamed with every event that moves a change there, on Reviewed's tab
        _at_tab(p, "reviewed")
        name = detail.locator("[data-setting='lifecycle.yml change.states.reviewed']")
        name.get_by_label("Name").fill("looked_at")
        assert changed(name) == ["-    reviewed: {category: started}", "+    looked_at: {category: started}",
                                 "-    pr.review: reviewed", "+    pr.review: looked_at"]
        assert name.locator("[data-setting-says]").inner_text() == \
            "The state reviewed is called looked_at, with every event that moves a change there."
        shot(p, "section.detail", "renamed")
        # what the merge check holds, on its tab: a known red check with the issue that makes it green; rounds below 1
        # refused
        _at_tab(p, "merge-check")
        red = main.locator("[data-setting='sensitive.yml known_red']")
        red.locator("[data-setting-add-row]").click()
        row = red.locator("[data-setting-rows-r='0']")
        row.get_by_label("Repository").fill("wexby/api")
        row.get_by_label("Check", exact=True).fill("e2e-flaky")
        row.get_by_label("Issue").fill("WX-41")
        _until(lambda: "WX-41" in red.locator("[data-setting-change]").inner_text(), "the known red row")
        assert changed(red) == ["+known_red: [{repo: wexby/api, check: e2e-flaky, issue: WX-41}]"]
        rounds = main.locator("[data-setting='classes.yml review_rounds']")
        rounds.locator("input").fill("0")
        rounds.locator("[data-setting-problem]").wait_for()
        assert rounds.locator("[data-setting-problem]").inner_text() == \
            "The check refuses it: classes.yml: review_rounds is a whole number of rounds, 1 or more"
        assert rounds.locator("[data-setting-open]").is_disabled()
        shot(p, "[data-holds]", "holds-refused")
        # Flows > Incidents: a fix's board field on Fixes and asks; a trigger's rows and a new service on Shift and services
        p.goto(frame.url.rstrip("/") + address("area:flows-incidents") + "?tab=fixes-and-asks")
        p.wait_for_selector("[data-main][data-shown='area:flows-incidents'] [data-panel=fixes-and-asks] [data-setting-layers]")
        fix = main.locator("[data-setting='lifecycle.yml fixes.metadata']")
        fix.locator("[data-setting-add]").click()
        fix.get_by_label("Field, line 1").fill("kind")
        fix.get_by_label("Value, line 1").fill("fix")
        _until(lambda: "kind: fix" in fix.locator("[data-setting-change]").inner_text(), "the fix's board field")
        assert [x[0] for x in changed(fix)] == ["-", "+"]
        shot(p, "[data-fix]", "fix")
        _at_tab(p, "shift-and-services")
        rows = main.locator("[data-setting='shift.yml triggers.sev1.rows']")
        rows.locator("[data-setting-rows-r='4']").get_by_label("Why").fill("any other incident raises nothing")
        _until(lambda: rows.locator("[data-setting-says]").count() == 1, "the trigger's line")
        assert changed(rows) == [
            "-      - {when: [], then: none, why: any other incident or item raises nothing}",
            "+      - {when: [], then: none, why: any other incident raises nothing}"]
        assert rows.locator("[data-setting-says]").inner_text() == (    # only what changed, as the diff (STK-4068)
            "Row 5's why: any other incident raises nothing, was any other incident or item raises nothing.")
        assert rows.locator("[data-setting-layers] [data-counts]").inner_text() == \
            "team · shift.yml · 5 rows · this one counts"                # the table counted, never written out again
        # a row as tall as its text: at 400 px each row of the trigger's table is its facts and verdict, then its why
        heights = main.locator("[data-trigger-rows=sev1] tbody tr").evaluate_all(
            "els => els.map((e) => e.getBoundingClientRect().height)")
        assert max(heights) <= 120, heights
        main.get_by_label("The new service's name").fill("api")
        main.locator("[data-fr-add-service]").click()
        svc = main.locator("[data-service-add=api] [data-setting]")
        svc.locator("[data-setting-problem]").wait_for()                   # opened with nothing in it: refused
        assert "every service says what it measures" in svc.locator("[data-setting-problem]").inner_text()
        svc.get_by_label("Measures").fill("share of api requests under 500 ms")
        svc.get_by_label("Target").fill("99.5%")
        svc.get_by_label("Window").fill("28 days")
        svc.get_by_label("Owner").fill("ann@wexby.test")
        _until(lambda: svc.locator("[data-setting-problem]").count() == 0 and "window: 28 days" in
               svc.locator("[data-setting-change]").inner_text(), "the service's line")
        shot(p, "[data-shift]", "shift")
        assert [e for e in errors if "status of 401" not in e] == []
    finally:
        p.close()
    p = opened("tok-cara", "area:flows-pull-requests")      # no right in people.yml: every field switched off
    try:
        main = p.locator("[data-main]")
        assert main.locator("[data-read-only]").all_inner_texts() == [
            "You hold no right in people.yml, so this page is read-only for you."]
        assert main.locator("[data-setting] input, [data-setting] select, [data-setting] button.sw, "
                            "[data-setting-add], [data-setting-add-row], select[aria-label='Add an event']").evaluate_all(
            "els => els.filter((e) => !e.disabled).length") == 0
        assert main.locator("[data-setting='lifecycle.yml change.states.open.timeout_h'] [data-setting-off=no-right] "
                            "[data-may-who]").inner_text() == "Only ann@wexby.test or Bo Lind can change settings."
        shot(p, "section.detail", "read-only")
        _at_tab(p, "merge-check")                            # the last tabs' fields, off as well
        assert main.locator("[data-setting] input, [data-setting] select, [data-setting] button.sw, "
                            "[data-setting-add], [data-setting-add-row]").evaluate_all(
            "els => els.filter((e) => !e.disabled).length") == 0
        assert [e for e in errors if "status of 401" not in e] == []
    finally:
        p.close()


# --- Flows > Pull requests (STK-3723, the canvas's AppFlowsPRs; UI4, UI30) --------------------------------------------
# A change's states and what the merge check holds, each a setting, in each scenario the inventory lists for
# "Flows (each)", over a team whose sensitive.yml sets every key the merge check holds and whose `open` waits 24 hours.
@pytest.mark.parametrize("scenario_files", [FLOWS_PR_FILES])
@pytest.mark.parametrize("scenario", FLOWS_SEEN, indirect=True, ids=[_slug(s) for s in FLOWS_SEEN])
def test_flows_pull_requests_says_where_each_value_comes_from(scenario, browser, tmp_path):
    frames = _Frames(scenario, browser, 1280, "light", [tmp_path])
    p = frames.page
    on_laptop(scenario, p)                  # the one line a laptop changes (UI35)
    try:
        frames.show("area:flows-pull-requests")
        assert frames.check("area:flows-pull-requests") == []
        main = p.locator("[data-main]")
        path = p.get_by_role("list", name="The states of a change")       # the arrows show, the tabs choose: a list
        assert path.locator(".pstep-n").all_inner_texts() == ["Open", "Reviewed", "Approved", "Merged"]
        assert path.locator(".pstep-s").all_inner_texts() == ["pr.opened", "pr.review", "pr.approved",
                                                              "pr.merged, push.main"]
        assert path.locator(".pstep-e").count() == 4                      # the changes in each now, on the stack
        assert p.get_by_role("list", name="The other states").locator(".pstep-n").all_inner_texts() == [
            "Closed", "Reverted"]
        assert main.locator(".pstep.on, [aria-current]").count() == 0     # grey: no state is lit
        assert p.get_by_role("tablist", name="The states of a change").get_by_role("tab").all_inner_texts() == [
            "Open", "Reviewed", "Approved", "Merged", "Closed", "Reverted", "Merge check", "Checks and reviews"]
        assert main.locator("[role=tabpanel]").get_attribute("data-panel") == "open"     # the plain address: the first
        assert main.locator("[data-events=open] [data-event]").evaluate_all("els => els.map((e) => e.dataset.event)") == [
            "pr.opened"]
        counts = lambda key: main.locator(f"[data-setting='{key}'] [data-setting-layers] [data-counts]").inner_text()  # noqa: E731
        assert counts("lifecycle.yml change.states.open.timeout_h") == "team · lifecycle.yml · 24 · this one counts"
        assert counts("lifecycle.yml change.events.pr.opened") == "team · lifecycle.yml · open · this one counts"
        assert main.locator("[data-wait-says=open]").inner_text().startswith("Late after 24 h: whoever holds go is asked")
        assert "bo@wexby.test" in main.locator("[data-field=owner] [data-holder=go]").inner_text()   # Bo holds go
        assert "team · people.yml · roles.go" in main.locator("[data-from]").all_inner_texts()        # STK-3975
        rules = set(main.locator("[data-rule]").evaluate_all("els => els.map((e) => e.dataset.rule)"))
        assert main.locator("[data-not-built]").count() == 0                                       # Add an event is built
        # Merge check: what it holds, then its rows under Advanced
        _at_tab(p, "merge-check", frames)
        assert counts("sensitive.yml max_blob_mb") == "team · sensitive.yml · 5 · this one counts"
        assert counts("classes.yml review_rounds") == "Mandately's own default · core/policy.py · ROUNDS · this one counts"
        rules.update(main.locator("[data-rule]").evaluate_all("els => els.map((e) => e.dataset.rule)"))
        assert {"lifecycle.yml change.events", "lifecycle.yml change.states", "core/timeouts.py timeout_h",
                "core/gate.py merge_check", "core/review.py classes.review_rounds"} <= rules
        assert main.locator("[data-not-built]").count() == 0
        main.locator("[data-core=fr-merge] .adv-h").click()
        body = main.locator("[data-core=fr-merge] .adv-b")
        assert body.locator("tr.locked").count() >= 8                              # the merge check's 7, the catch-all
        assert body.locator("[data-class=C] td").all_inner_texts()[1:] == ["release", "go", "ship"]
        # Checks and reviews: when its checks stall or fail, and the wait for a first review per week
        _at_tab(p, "checks-and-reviews", frames)
        assert counts("lifecycle.yml change.unstarted_after_min").startswith("team · lifecycle.yml")
        review = main.locator("[data-review]")
        assert review.locator("[data-week]").count() >= 4 and main.locator("[data-as-of]").count() >= 1
        for week in review.locator("li[data-week]").all():
            said = week.locator("[data-wait]").inner_text()
            if said == "Not measured":
                assert week.locator(".bar").count() == 0
            elif week.get_attribute("data-week") == "Baseline":           # the history pass's: its median alone
                assert re.fullmatch(r"\d+(\.\d)? h", said), said
            else:
                assert re.fullmatch(r"\d+(\.\d)? h, \d+ changes? reviewed", said), said
                assert week.locator(".bar").count() == 1
        if scenario.name == "First run":                                    # an empty ledger measures no week
            assert set(review.locator("[data-wait]").all_inner_texts()) == {"Not measured"}
        else:
            assert any(t != "Not measured" for t in review.locator("[data-wait]").all_inner_texts())
        _at_tab(p, "closed", frames)                                             # a state of the others, by its address
        main.locator("[data-ends=closed][data-ends-now=true] [data-setting-layers]").wait_for()
        assert [e for e in frames.errors] == []
    finally:
        p.close()


# --- Flows > Incidents (STK-3723, the canvas's AppFlowsIncidents; UI4, UI30) ------------------------------------------
@pytest.mark.parametrize("scenario", FLOWS_SEEN, indirect=True, ids=[_slug(s) for s in FLOWS_SEEN])
def test_flows_incidents_says_where_each_value_comes_from(scenario, browser, tmp_path):
    frames = _Frames(scenario, browser, 1280, "light", [tmp_path])
    p = frames.page
    on_laptop(scenario, p)                  # the one line a laptop changes (UI35)
    owner = "Ann Smith"
    try:
        frames.show("area:flows-incidents")
        assert frames.check("area:flows-incidents") == []
        main = p.locator("[data-main]")
        path = p.get_by_role("list", name="The states of an incident")     # the arrows show, the tabs choose: a list
        assert path.locator(".pstep-n").all_inner_texts() == ["Open", "Triaging", "Waiting", "Resolved", "Closed"]
        assert path.locator(".pstep-s").all_inner_texts() == [owner] * 4 + ["the end"]
        assert path.locator(".pstep-e").count() == 5
        assert main.locator(".pstep.on, [aria-current]").count() == 0     # grey: no state is lit
        assert p.get_by_role("tablist", name="The states of an incident").get_by_role("tab").all_inner_texts() == [
            "Open", "Triaging", "Waiting", "Resolved", "Closed", "Fixes and asks", "Shift and services"]
        _at_tab(p, "triaging", frames)
        main.locator("[data-setting='lifecycle.yml incident.states.triaging.owner'] [data-setting-layers]").wait_for()
        assert main.locator("[data-field=owner] [data-holder=owner] .hint").inner_text() == owner
        assert main.locator("[data-wait-says=triaging]").inner_text() == \
            "No due time: it waits here until someone moves it, and nobody is asked."
        assert main.locator("[data-sources]").inner_text() == (
            "Your rules name no alerts source, so people file incidents on your board.")
        froms = set(main.locator("[data-from]").all_inner_texts())
        rules = set(main.locator("[data-rule]").evaluate_all("els => els.map((e) => e.dataset.rule)"))
        # Fixes and asks: how a fix and an ask are marked
        _at_tab(p, "fixes-and-asks", frames)
        froms.update(main.locator("[data-from]").all_inner_texts())
        rules.update(main.locator("[data-rule]").evaluate_all("els => els.map((e) => e.dataset.rule)"))
        for key in ("fixes.labels", "fixes.metadata", "asks.title", "asks.metadata"):
            assert main.locator(f"[data-setting='lifecycle.yml {key}'] [data-setting-layers]").count() == 1, key
        trailer = main.locator("[data-fix] [data-field=trailer]")            # the git connection reads it (STK-5767)
        assert trailer.locator("code").inner_text() == "Fixes-Incident:" and trailer.locator(".nb").count() == 0
        assert "A merged commit's line Fixes-Incident: names the incident it fixes" in trailer.inner_text()
        # Shift and services: each trigger an incident raises as one path, its rows, what keeps its place, the quiet
        _at_tab(p, "shift-and-services", frames)
        froms.update(main.locator("[data-from]").all_inner_texts())
        assert {"team · connections.yml · alerts, not set", "team · shift.yml · triggers.sev1.rows",
                "team · people.yml · owner", "Mandately's own default · core/incidents.py · MARK"} <= froms
        assert [f"team · shift.yml · triggers.sev1.rows[{i}]" for i in range(5)] == main.locator(
            "[data-trigger-rows=sev1] tbody [data-from]").all_inner_texts()     # each row its own line
        main.locator("[data-core=fr-quiet] .adv-h").click()                 # the quiet period: folded at rest
        for key in ("triggers.sev1.rows", "keeps", "quiet.passes"):
            assert main.locator(f"[data-setting='shift.yml {key}'] [data-setting-layers]").count() == 1, key
        shift = p.get_by_role("list", name="The shift sev1")                   # nobody picks a step: a list of them
        assert shift.locator(".pstep-n").all_inner_texts() == ["Incident", "Shift raised", "Resolved"]
        assert shift.locator(".pstep-s").all_inner_texts() == ["severity sev1 or severity critical",
                                                               "defect and risk start first", "the incident is resolved"]
        rows = main.locator("[data-trigger-rows=sev1]")
        assert "{" not in rows.inner_text() and "}" not in rows.inner_text()      # each field the engine fills, in words
        assert rows.locator("[data-slot]").all_inner_texts()[:3] == ["its name", "its severity", "again, if it fired before"]
        assert main.locator("[data-quiet]").inner_text() == (
            "Released work holds under 30% of capacity for 1,440 of the watch's passes in a row, about 24 hours at one "
            "pass every minute. Then the owner is asked what starts next: the next project or a push on debt.")
        rules.update(main.locator("[data-rule]").evaluate_all("els => els.map((e) => e.dataset.rule)"))
        assert {"lifecycle.yml incident.states", "core/incidents.py run", "lifecycle.yml fixes",
                "core/incidents.py fixes_incident", "adapters/github.py FIXES_INCIDENT", "core/shift.py run",
                "core/shift.py quiet"} <= rules
        assert main.locator("[data-as-of]").count() >= 1
        _at_tab(p, "closed", frames)
        main.locator("[data-ends-says=closed]").wait_for()
        assert [e for e in frames.errors] == []
    finally:
        p.close()


# --- each tab at rest (STK-4287) ---------------------------------------------------------------------------------------
# Every tab of Pull requests and Incidents, every fold closed, at 400 and 1280 px, light and dark: no console error, no
# sideways scroll, the numbers "as of". The frames are `area-flows-pull-requests-<tab>` and `area-flows-incidents-<tab>`,
# the first state's tab being the plain address.
FLOWS_TABS = {"area:flows-pull-requests": ["open", "reviewed", "approved", "merged", "closed", "reverted", "merge-check",
                                            "checks-and-reviews"],
              "area:flows-incidents": ["open", "triaging", "waiting", "resolved", "closed", "fixes-and-asks",
                                       "shift-and-services"]}


@pytest.mark.parametrize("scenario_files", [FLOWS_PR_FILES])
@pytest.mark.parametrize("scenario,width,scheme", [("Rules on", w, c) for w in WIDTHS for c in SCHEMES],
                         indirect=["scenario"], ids=[f"{w}-{c}" for w in WIDTHS for c in SCHEMES])
def test_flows_pull_requests_and_incidents_frame_each_tab_at_rest(scenario, browser, width, scheme, tmp_path):
    frames = _Frames(scenario, browser, width, scheme, _shots(tmp_path))
    p = frames.page
    wrong = {}
    try:
        for view, tabs in FLOWS_TABS.items():
            frames.show(view)
            for i, tab in enumerate(tabs):
                if i:
                    _at_tab(p, tab, frames)
                assert p.locator("[data-main] [role=tabpanel]").get_attribute("data-panel") == tab
                frames.save(f"{view.replace(':', '-')}-{tab}")
                if found := frames.check(view):
                    wrong[f"{view} {tab}"] = found
        assert wrong == {}
    finally:
        p.close()


# --- review 1 of STK-4068: what a pending add, a fetched answer and a typed value do over time --------------------------
@pytest.fixture
def flows_stack(frame, multica):  # noqa: F811
    """The frame's rules with the default pack's shift.yml, served again as the stack's page with a git connection that
    opens a pull request (test_proposals' Forge, imported here as tests/test_admin.py's `setting_stack` does):
    `srv.forge.opened` holds what it opened."""
    import threading
    from mandately.core.ledger import SQLiteLedger
    from test_proposals import REPO, Forge
    from test_signin import ENV
    shutil.copy(policy.DEFAULT_PACK / "shift.yml", frame.rules / "shift.yml")
    sh(frame.rules.parent, "git", "add", ".")
    sh(frame.rules.parent, "git", "commit", "--quiet", "-m", "The default pack's shift")
    sh(frame.rules.parent, "git", "push", "--quiet", "origin", "HEAD:main")
    forge, lock = Forge(), threading.Lock()
    state = frame.ledger.parent
    srv = admin.serve_team(frame.rules.parent, state / "ui-rules-flows", "127.0.0.1:0",
                           {**ENV, "MULTICA_SERVER_URL": multica.url}, announce=lambda _: None,
                           ledger=lambda: SQLiteLedger(frame.ledger), state=state, git=lambda: (forge, REPO, lock))
    srv.forge, srv.rules = forge, frame.rules
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv
    srv.shutdown()
    srv.server_close()


def test_a_pending_add_ends_when_its_pull_request_opens_and_a_fetched_answer_follows_main(flows_stack, browser,
                                                                                       monkeypatch):
    """Add an event and Add a service, once their pull request opens, say so where they were and are not offered again
    (a redraw drew the add at its start and asked again: a second, equal pull request); a service added, discarded,
    then added again after another shift.yml change merged asks for its line on the new file, never the old hash; a
    board field's value stays the text typed (`007`), a name said twice is refused, and an emptied state name asks
    nothing."""
    srv = flows_stack
    monkeypatch.setattr(admin, "REFRESH_EVERY", 0.0)
    p = browser.new_page(viewport={"width": 1280, "height": 900})
    errors: list[str] = []
    p.on("pageerror", lambda e: errors.append(str(e)))
    asked: list[str] = []                                   # each field's own /api/where: none for what the read carries
    p.on("request", lambda r: "/api/where" in r.url and asked.append(r.url))

    def view(name, settled="[data-setting-layers]"):        # from the menu, in place: what the page keeps stays
        p.locator(f".side [data-view='{name}']").click()
        p.wait_for_selector(f"[data-main][data-shown='{name}'] {settled}")

    def again(name):                                        # the screen drawn again, after another one
        view("area:flows-ships", ".studio h1")
        view(name)

    def opened(st):
        st.locator("[data-setting-open]").click()
        st.get_by_role("button", name="Open the pull request").click()

    try:
        p.goto(srv.url.rstrip("/") + address("area:flows-pull-requests"))
        p.fill("#mand-token", "tok-bo")
        p.click("button[type=submit]")
        p.wait_for_selector("[data-main][data-shown='area:flows-pull-requests'] [data-setting-layers]")
        main = p.locator("[data-main]")
        assert asked == [], asked                           # the read carried every field's answer (`key_of`)
        # Add an event: push.main to Approved, opened as a pull request, then never offered again here; Approved's
        # tab picked in the tab row, in place, as the rest of this test moves: a reload would lose what the page keeps
        p.get_by_role("tablist", name="The states of a change").get_by_role("tab", name="Approved").click()
        p.get_by_label("Add an event").select_option("push.main")
        added = main.locator("[data-event-add='push.main'] [data-setting]")
        added.locator("[data-setting-change] .diff").wait_for()
        opened(added)
        main.locator("[data-event-opened='push.main']").wait_for()
        assert main.locator("[data-event-opened='push.main']").inner_text() == \
            "Opened wexby/rules#1: push.main moves a change to approved once it merges."
        again("area:flows-pull-requests")
        p.get_by_role("tablist", name="The states of a change").get_by_role("tab", name="Approved").click()
        main.locator("[data-event-opened='push.main']").wait_for()
        assert main.locator("[data-event-add]").count() == 0
        assert "push.main" not in p.get_by_label("Add an event").locator("option").all_inner_texts()
        assert len(srv.forge.opened) == 1
        # a state needs a name: an emptied Name asks the stack nothing
        name = main.locator("[data-setting='lifecycle.yml change.states.approved']")
        name.get_by_label("Name").fill("")
        name.locator("[data-setting-refused]").wait_for()
        assert name.locator("[data-setting-refused]").inner_text() == "A state needs a name."
        name.locator("[data-setting-discard]").click()
        # Incidents, on Fixes and asks: a board field's value kept as typed, a name said twice refused
        view("area:flows-incidents")
        p.get_by_role("tablist", name="The states of an incident").get_by_role("tab", name="Fixes and asks").click()
        fix = main.locator("[data-setting='lifecycle.yml fixes.metadata']")
        fix.locator("[data-setting-add]").click()
        fix.get_by_label("Field, line 1").fill("kind")
        fix.get_by_label("Value, line 1").fill("007")
        _until(lambda: "007" in fix.locator("[data-setting-change]").inner_text(), "the board field's line")
        assert fix.locator("[data-setting-change] .diff span").all_inner_texts()[-1].startswith("+  metadata: {kind: '007'}")
        fix.locator("[data-setting-add]").click()
        fix.get_by_label("Field, line 2").fill("kind")
        fix.locator("[data-setting-twice]").wait_for()
        assert fix.locator("[data-setting-twice]").inner_text() == \
            "Two lines name kind: a name is said once. Change one, or take one off."
        fix.locator("[data-setting-discard]").click()
        # on Shift and services: add a service, Discard; another shift.yml change merges; add it again: its line on the
        # new file
        p.get_by_role("tablist", name="The states of an incident").get_by_role("tab", name="Shift and services").click()
        main.get_by_label("The new service's name").fill("api")
        main.locator("[data-fr-add-service]").click()
        svc = main.locator("[data-service-add=api] [data-setting]")
        svc.locator("[data-setting-problem]").wait_for()
        svc.locator("[data-setting-discard]").click()
        _until(lambda: main.locator("[data-service-add]").count() == 0, "Discard takes the new service away")
        shift = srv.rules / "shift.yml"
        shift.write_text(shift.read_text().replace("keeps: [expedite]", "keeps: [expedite, fixed_date]"))
        sh(srv.rules.parent, "git", "commit", "--quiet", "-am", "Fixed dates keep their place")
        sh(srv.rules.parent, "git", "push", "--quiet", "origin", "HEAD:main")
        from test_signin import call, sign_in
        head, _ = sign_in(srv, "tok-ann")

        def merged():                                       # a read of the stack's starts its own again, and the push
            call(srv, "GET", "/api/flows-incidents", headers=head)          # (/api/events) has the page read it anew
            return "fixed_date" in main.locator("[data-setting='shift.yml keeps'] [data-setting-layers]").inner_text()
        _until(merged, "the merged shift.yml read, pushed to the page")
        again("area:flows-incidents")
        p.get_by_role("tablist", name="The states of an incident").get_by_role("tab", name="Shift and services").click()
        main.get_by_label("The new service's name").fill("api")
        main.locator("[data-fr-add-service]").click()
        svc = main.locator("[data-service-add=api] [data-setting]")
        svc.get_by_label("Measures").fill("share of api requests under 500 ms")
        svc.get_by_label("Target").fill("99.5%")
        svc.get_by_label("Window").fill("28 days")
        svc.get_by_label("Owner").fill("ann@wexby.test")
        _until(lambda: svc.locator("[data-setting-problem], [data-setting-refused]").count() == 0
               and "window: 28 days" in svc.locator("[data-setting-change]").inner_text(), "the service's line")
        opened(svc)
        main.locator("[data-service-opened=api]").wait_for()
        assert main.locator("[data-service-opened=api]").inner_text() == \
            "Opened wexby/rules#2: the service api counts once it merges."
        again("area:flows-incidents")
        p.get_by_role("tablist", name="The states of an incident").get_by_role("tab", name="Shift and services").click()
        main.locator("[data-service-opened=api]").wait_for()
        assert main.locator("[data-service-add]").count() == 0 and len(srv.forge.opened) == 2
        assert errors == []
    finally:
        p.close()


# --- the setting pattern where this screen holds it (STK-4063, moved from tests/test_admin.py, which names no screen) ---
# Its frames at 400 and 1280 px, light and dark, and mand admin on a laptop whose stack does not answer.
DUE = "[data-setting='lifecycle.yml change.states.open.timeout_h']"       # Flows > Pull requests' due time


@pytest.mark.parametrize("width,scheme", [(1280, "light"), (1280, "dark"), (400, "light"), (400, "dark")])
def test_the_setting_in_the_browser_its_field_its_diff_its_refusal_and_read_only(setting_stack, browser, tmp_path,
                                                                                 width, scheme):
    """Frames of the pattern where a screen holds it (Flows > Pull requests: its due time, and review rounds on Merge
    check; Settings > Company, where a field has no words of its own) at 400 and 1280 px, light and dark: a field with
    its layer line, its diff open, a field whose schema says what unset means, the check's refusal under the field, the
    pull request opened, and a person with no right. STK-4103: a layer that holds the file but not the key says "no
    value", "not set" says what it means, and a change names the value Mandately's own default gives."""
    import os
    shots = Path(os.environ.get("MAND_SHOTS_DIR") or tmp_path)
    shots.mkdir(parents=True, exist_ok=True)
    srv = setting_stack
    page = browser.new_page(viewport={"width": width, "height": 900}, color_scheme=scheme)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    wide = lambda: page.evaluate("document.documentElement.scrollWidth") <= width          # noqa: E731

    def shot(name, of=None):
        assert wide(), name
        (of or page.locator("[data-main]")).screenshot(path=str(shots / f"setting-{name}-{width}-{scheme}.png"))

    def at(tab=None):
        page.goto(srv.url.rstrip("/") + address("area:flows-pull-requests") + (f"?tab={tab}" if tab else ""))

    def signed(token):
        at()
        page.fill("#mand-token", token)
        page.click("button[type=submit]")
        page.locator(f"[data-main] {DUE} [data-setting-layers]").wait_for()
    try:
        signed("tok-bo")
        st = page.locator(f"[data-main] {DUE}")
        text = st.inner_text()                               # "not set" once, with what it means; where it comes from once
        assert text.count("not set") == 1 and st.locator("[data-setting-from]").count() == 0
        assert st.locator("[data-setting-unset]").inner_text() == \
            "not set: no due time: a change waits in open and nobody is asked."
        assert st.locator("[data-setting-layers] li").all_inner_texts() == [    # the empty company layer: the screen's,
            "the default pack · packs/default/lifecycle.yml · no value",         # said once (STK-4137); each layer that
            "team · lifecycle.yml · no value"]                                  # holds the file but not the key: no value
        assert st.locator("[data-setting-docs]").get_attribute("href") == "https://mandately.dev/reference/rules/lifecycle"
        assert "null" not in st.inner_text()
        shot("field")
        st.get_by_label("Due within, hours").fill("24")
        st.locator("[data-setting-change] .diff").wait_for()
        assert st.locator("[data-setting-says]").inner_text() == "Open is due within 24 hours."
        diff = st.locator("[data-setting-change] .diff")      # the line wraps inside its box at 400 px
        assert diff.evaluate("e => e.scrollWidth <= e.clientWidth"), "the diff runs past its box"
        shot("diff")
        st.locator("[data-setting-open]").click()
        st.get_by_role("button", name="Open the pull request").click()
        st.locator("[data-pr-opened]").wait_for()
        assert st.locator("[data-pr-opened] p").all_inner_texts() == [
            "Opened wexby/rules#1: open is due within 24 hours.",
            "lifecycle.yml · change.states.open.timeout_h",
            "The new value counts once the owner's go merges the pull request. Open the pull request"]
        shot("opened")
        at("merge-check")                                    # review rounds: Mandately's own default counts, so it is set
        st = page.locator("[data-main] [data-setting='classes.yml review_rounds']")
        st.locator("[data-setting-layers]").wait_for()
        assert st.locator("[data-setting-layers] [data-counts]").inner_text() == \
            "Mandately's own default · core/policy.py · ROUNDS · this one counts"
        assert st.locator("[data-setting-unset]").count() == 0
        st.get_by_label("Rounds of changes a review may ask for").fill("0")
        st.locator("[data-setting-problem]").wait_for()
        assert st.locator("[data-setting-says]").inner_text() == \
            "A review may ask for 0 rounds of changes before a person decides."
        assert st.locator("[data-setting-help]").inner_text() not in st.locator("[data-setting-change]").inner_text()
        assert st.locator("[data-setting-problem]").inner_text().startswith("The check refuses it: classes.yml: review_rounds")
        assert st.locator("[data-setting-open]").is_disabled()
        page.goto(srv.url.rstrip("/") + address("area:company:paths"))       # Company: no words of its own
        open_fold(page.locator("[data-main]"), "The Steward")
        st = page.locator("[data-main] [data-setting='sensitive.yml steward.agent']")
        st.locator("[data-setting-layers]").wait_for()
        assert st.locator("[data-setting-unset]").inner_text() == "not set: no Steward: every change on the owner's " \
            "paths waits for the owner's go."                                    # its schema's x-unset
        assert st.locator("[data-setting-layers] li").all_inner_texts() == [
            "the default pack · packs/default/sensitive.yml · no value", "team · sensitive.yml · no value"]
        shot("unset", st)
        page.goto(srv.url.rstrip("/") + address("area:company:classes"))
        open_fold(page.locator("[data-main]"), "Consent and review")
        st = page.locator("[data-main] [data-setting='classes.yml review_rounds']")
        st.get_by_label("Rounds of changes a review may ask for").fill("0")
        st.locator("[data-setting-problem]").wait_for()
        assert st.locator("[data-setting-says]").inner_text() == \
            "Rounds of changes a review may ask for: 0, was 2, Mandately's own default."
        assert st.locator("[data-setting-open]").is_disabled()
        shot("refused", st)
        page.close()
        page = browser.new_page(viewport={"width": width, "height": 900}, color_scheme=scheme)
        page.on("pageerror", lambda e: errors.append(str(e)))
        signed("tok-cara")                                       # no right in people.yml: switched off, naming who may
        st = page.locator(f"[data-main] {DUE}")
        assert st.get_by_label("Due within, hours").is_disabled()
        assert page.locator("[data-main] [data-read-only]").inner_text() == READ_ONLY_SAYS
        assert st.locator("[data-setting-off=no-right] [data-may-who]").inner_text() == \
            "Only Ann or Bo Lind can change settings."
        shot("read-only")
        assert errors == []
    finally:
        page.close()


READ_ONLY_SAYS = "You hold no right in people.yml, so this page is read-only for you."


def test_a_laptop_with_no_stack_draws_a_setting_read_only_and_says_so(repo, browser):
    """`mand admin` with no stack that answers: the field is drawn from this checkout's schema, switched off, and says
    a setting changes through the stack (UI35)."""
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        gone = s.getsockname()[1]
    srv = admin.serve(repo, 0, token="t0ken", announce=lambda _: None,
                      stack=laptop.Stack(f"http://127.0.0.1:{gone}"))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    page = browser.new_page(viewport={"width": 1280, "height": 900})
    try:
        open_view(page, srv.url, "area:flows-pull-requests", token="t0ken")     # a screen that holds a setting
        st = page.locator(f"[data-main] {DUE}")
        st.locator("[data-setting-off=no-stack]").wait_for()
        assert st.get_by_label("Due within, hours").is_disabled()
        assert st.locator("[data-setting-off]").inner_text() == \
            "Read-only here: a setting changes by a pull request your stack opens, and no stack answers."
    finally:
        page.close()
        srv.shutdown()
        srv.server_close()


# --- the Steward's canary and the shift's services against their sources (STK-4502, section 2's rows 2.113, 2.117) ----
STEWARD_PEOPLE = ("owner: [ann@wexby.test]\nroles:\n  release: [ann@wexby.test]\n  go: [ann@wexby.test]\n"
                  "agents: [Steward]\naliases:\n  multica-agent:a-stw: Steward\n")
STEWARD_SENSITIVE = ('go_paths:\n  - "wexby/api:docs/*"\nsteward:\n  agent: Steward\n  merges:\n    - "wexby/api:docs/*"\n'
                     "  canary: {issue: WX-2, every_days: 7, timeout_min: 120}\n")


@pytest.mark.parametrize("result", ["pass", "weak", "FAIL", "silent", None])
def test_the_stewards_last_canary_reads_as_the_ledger_keeps_it(tmp_path, result):
    """Flows > Pull requests' Steward: the canary's issue and how often it runs, its last result as the ledger keeps it
    (core.steward `last_result`, said in core.steward `WHAT`'s words, as `mand health` says it), and whether a failed
    one keeps the Steward path off until the owner's go (`off`); none before a canary closed, and no ledger on a
    laptop."""
    from mandately.core import steward
    from mandately.core.ledger import Row, SQLiteLedger
    pol = _team(tmp_path, **{"people.yml": STEWARD_PEOPLE, "sensitive.yml": STEWARD_SENSITIVE})
    led = SQLiteLedger(tmp_path / "ledger.db")
    if result is not None:
        led.put(Row(id="canary:steward:1", kind="canary", state=result, opened=NOW - datetime.timedelta(hours=3),
                    updated=NOW - datetime.timedelta(hours=2), closed=NOW - datetime.timedelta(hours=2),
                    outcome=result, data={"issue": "WX-2", "agent": "Steward", "sha": "c" * 40, "nonce": "n"}))
    c = flowrules.changes(pol, led, None, NOW)["holds"]["steward"]["canary"]
    assert (c["on"], c["issue"], c["every_days"], c["rule"]) == (True, "WX-2", 7, {"file": "core/steward.py",
                                                                                   "key": "last_result"})
    last = steward.last_result(led)
    if result is None:
        assert last is None and c["last"] is None
    else:
        assert (c["last"]["result"], c["last"]["at"], c["last"]["issue"]) == (last.outcome, last.closed.isoformat(),
                                                                              "WX-2")
        assert c["last"]["says"] == "Steward " + steward.WHAT[result].format(issue="WX-2", minutes=120)
    off = steward.off(pol, led)
    assert c["off"] == ("WX-2" if result == "FAIL" else None) == (off.data.get("issue") if off is not None else None)
    assert flowrules.changes(pol, None, None, NOW)["holds"]["steward"]["canary"]["last"] is None


SERVICE_SHIFT = (policy.DEFAULT_PACK / "shift.yml").read_text().replace(
    "services: {}", "services:\n  api:\n    measures: checkout errors\n    target: 99.9% of requests\n"
                    "    window: 28 days\n    owner: owner\n    alert: api-error-budget\n"
                    "  web:\n    measures: page loads\n    target: 99% under 2 s\n    window: 7 days\n"
                    "    owner: owner").replace(
    "keeps: [expedite]", "  api-budget:\n    rows:\n      - {when: [incident, resolved], then: end, why: the incident is "
                         "resolved}\n      - {when: [budget_api], then: raise, why: \"the api service has spent its "
                         "budget: {name} fired\"}\n      - {when: [], then: none, why: any other incident or item raises "
                         "nothing}\nkeeps: [expedite]")


def test_each_service_reads_its_five_values_and_the_trigger_its_spent_budget_raises(tmp_path):
    """Flows > Incidents' Shift and services: each service of shift.yml with what it measures, its budget, window,
    owner and alert (core.shift `Service`), and the rule that decides what its spent budget raises: the trigger a raise
    row of which reads `budget_<service>` (core.shift `BUDGET`), else shift.yml `triggers`, where none reads it. That
    trigger says what raises it in words, never "any incident"."""
    d = flowrules.incidents(_team(tmp_path, **{"shift.yml": SERVICE_SHIFT}), {}, None, NOW, tmp_path / ".mandately")
    by = {s["name"]: s for s in d["shift"]["services"]}
    assert {k: by["api"][k] for k in ("measures", "target", "window", "owner", "alert", "raised_by", "rule")} == {
        "measures": "checkout errors", "target": "99.9% of requests", "window": "28 days", "owner": "owner",
        "alert": "api-error-budget", "raised_by": ["api-budget"],
        "rule": {"file": "shift.yml", "key": "triggers.api-budget"}}
    assert (by["web"]["alert"], by["web"]["raised_by"], by["web"]["rule"]) == (
        None, [], {"file": "shift.yml", "key": "triggers"})
    budget = next(t for t in d["shift"]["triggers"] if t["name"] == "api-budget")
    assert budget["raises"] == ["the api budget is spent"]
