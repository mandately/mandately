"""Consent is set at filing and agreed by the release (STK-3326, the owner 2026-11-14): the agent that files work writes
its `## Consent` block itself, with everything a person would otherwise be asked later; it is recorded at filing; a
person's `release` is their agreement to it. Consent is never an ask that comes after the work is built.

The cases are 2026-11-13's: the Conductor filed a fix or a follow-up with no `## Consent` (STK-3381, STK-3387, STK-3376,
STK-3477, STK-3483), the Reviewer agreed to its release by delegation, and then the agent stopped and asked the owner to
paste a block. Here:
- the `plan` tool's `request` files new work only with its block, written from the call's values;
- a filing without the lines its class needs wakes the role classes.yml `consent_fix` names, once per version of its
  block, and nothing releases it until the block holds them (no proposal; a person's `release` is refused, naming
  each line, the control plane's policy/consent.yml `enforce: refuse`);
- work whose block holds only ordinary lines is released by delegation and nobody is asked about its consent;
- work whose block names what only a person agrees to (a held path, a spend) gets ONE release ask that shows those
  lines alone, and the person's `release` records the block.

Delegation runs on test_delegation.py's board in memory and its control plane rows, on the default pack with class D
asking for `scope` and `keys`; the tool on test_plan_dispatch.py's Multica-shaped board."""
from __future__ import annotations

import dataclasses
from datetime import timedelta
import shutil

import pytest
import yaml

import test_delegation as td
from conftest import every_filing
from mandately.core import asks, consent, delegation, engine, intake, policy, selection
from mandately.core.events import Actor
from mandately.core.ledger import SQLiteLedger
from test_plan_dispatch import ANN, Board, planner_call, pol, reg, rules, text  # noqa: F401 (fixtures)

CONDUCTOR = Actor("agent-cond", "Conductor", "agent")     # files the work, as on 2026-11-13
PLANNER = Actor("agent-plan", "Planner", "agent")         # the role classes.yml `consent_fix` names here
BO = Actor(td.BO, "Bo", "person")
ORDINARY = "scope: wexby/api:src/mandately/runner/clones.py\nscope: wexby/api:tests/*\nkeys: none"
HELD = "scope: wexby/api:.github/workflows/ci.yml\nscope: wexby/api:docs/*\nkeys: none"


def rules_d(tmp_path, fix: bool = True) -> policy.PolicySet:
    """test_delegation.py's rules, with class D asking for `scope` and `keys` (the operating team's classes.yml), and
    `consent_fix` naming the Planner, as the default pack does (STK-5210), or no `consent_fix` without `fix`."""
    td.rules(tmp_path)
    d = tmp_path / ".mandately"
    c = d / "classes.yml"
    text_ = c.read_text().replace("D: {name: internal and reversible, start: alone, merge: alone,",
                                  "D: {name: internal and reversible, start: alone, merge: alone, consent: [scope, keys],")
    text_ = "".join(ln for ln in text_.splitlines(keepends=True) if not ln.startswith("consent_fix:"))   # the pack's
    c.write_text(text_ + ("consent_fix: {role: Planner}\n" if fix else ""))
    pol_ = every_filing(policy.load(d))      # the first pass's filings are checked (core.intake `filing`, STK-3605)
    pol_.reviewers = pol_.release_reviewers = ("agent-review",)
    return pol_


class DBoard(td.Board):
    def people(self):
        return [*super().people(), PLANNER, CONDUCTOR]


def filed(b: DBoard, ref: str, minutes: float, block: str | None, by: Actor = CONDUCTOR, **more) -> None:
    """An issue the Conductor files, as the Multica connection reads it: its first line, its marks, its block."""
    md = {"ledger_kind": "request", "impact": "D", "kind": "defect", "size": "S", "playbook": "change"}
    data = {"status": "backlog", "title": f"Work {ref}", "impact": "D", "metadata": md, "labels": [],
            "first_line": "Ready to release (impact D).", "creator": by.id, "project": "Mandately", **more}
    if block is not None:
        data["consent_block"] = block
    b.add("issue.created", minutes, ref, by, **data)


def edited(b: DBoard, ref: str, minutes: float, block: str) -> None:
    b.add("issue.edited", minutes, ref, CONDUCTOR, title=f"Work {ref}", impact="D", labels=[], project="Mandately",
          metadata={"ledger_kind": "request", "impact": "D", "kind": "defect", "size": "S", "playbook": "change"},
          first_line="Ready to release (impact D).", consent_block=block)


def to_people(led) -> list:
    """Every ask Mandately opened to a person."""
    return list(led.rows(kind="ask"))


# --- 1. the filing tool writes the block ----------------------------------------------------------------------------
FOLLOW_UP = {"title": "Follow-ups: the runtime's suffixed agent branch",
             "brief": "Ready to release (impact D). Follow-ups of WX-7.\n\n## Goal\nA passed commit lands from "
                      "`agent/<agent>/<issue>-<hex>`.",
             "class": "D", "scope": ["wexby/api:src/runner/clones.py", "wexby/api:tests/*"], "keys": [],
             "metadata": {"ledger_kind": "request", "size": "S"}}


def test_an_agents_filing_without_the_lines_its_class_needs_is_refused_naming_them(pol, reg):
    strict = dataclasses.replace(pol, consent_kinds={"D": ("scope", "keys", "spend")})
    b = Board()
    b.run("WX-7", "t-plan", "a-planner")
    r = planner_call(strict, reg, b, {"issue": "WX-7", "request": FOLLOW_UP})
    assert r["isError"] and text(r) == (
        "Refused, nothing filed: Class D needs spend lines in its consent, and these values lack them. Class D work "
        "lists `scope`, `keys`, `spend` there before it starts. Give them in `scope`, `keys` (`[]` for none) and "
        "`lines`.")
    assert planner_call(strict, reg, b, {"issue": "WX-7", "request": {**FOLLOW_UP, "brief": "## Consent\nscope: x"}}
                        )["isError"]
    assert len(b.issues) == 1                                       # nothing filed
    # the same filing with the line is filed, its block in its description as the call gave it
    ok = planner_call(strict, reg, b, {"issue": "WX-7", "request": {
        **FOLLOW_UP, "lines": [{"kind": "spend", "bound": "up to $5 (one eval pass)"}]}})
    assert not ok["isError"], text(ok)
    new = ok["structuredContent"]["filed"]
    i = b.issues[new]
    block = "scope: wexby/api:src/runner/clones.py\nscope: wexby/api:tests/*\nkeys: none\nspend: up to $5 (one eval pass)"
    assert i["description"] == f"{FOLLOW_UP['brief']}\n\n## Consent\n{block}\n"
    assert i["parent_issue_id"] is None and i["metadata"] == {"ledger_kind": "request", "size": "S", "impact": "D"}
    assert consent.section(i["description"]) == block
    assert ok["structuredContent"]["for_person"] == ["spend: up to $5 (one eval pass)"]
    assert text(ok).startswith(f"Filed {new}, class D (internal and reversible), from WX-7, with its `## Consent` "
                               "block in its description.")


def test_only_a_planning_role_files_and_a_held_path_is_named_on_the_answer(pol, reg):
    b = Board()
    b.run("WX-7", "t-b", "a-builder")
    r = planner_call(pol, reg, b, {"issue": "WX-7", "request": FOLLOW_UP}, task="t-b", token="mul_builder")
    assert r["isError"] and text(r).startswith("Refused, nothing filed: only the agent of a role that may plan")
    b.run("WX-7", "t-plan", "a-planner")
    r = planner_call(pol, reg, b, {"issue": "WX-7", "request": {**FOLLOW_UP, "class": "Z"}})
    assert text(r) == "Refused, nothing filed: `Z` is no class in classes.yml. It names A, B, C, D, E."
    r = planner_call(pol, reg, b, {"issue": "WX-7", "request": {**FOLLOW_UP, "metadata": {"plan": "WX-7"}}})
    assert r["isError"] and "`plan` only the plan's items carry" in text(r)
    held = {**FOLLOW_UP, "scope": ["wexby/api:.github/workflows/ci.yml", *FOLLOW_UP["scope"]]}
    ok = planner_call(pol, reg, b, {"issue": "WX-7", "request": held})
    assert ok["structuredContent"]["for_person"] == ["scope: wexby/api:.github/workflows/ci.yml"]


def test_stk_4125_a_filing_whose_consent_names_a_workflow_file_says_up_front_that_a_person_lands_it(pol, reg):
    b = Board()
    b.run("WX-7", "t-plan", "a-planner")
    said = ("The consent names `wexby/api:.github/workflows/ci.yml`: the App cannot push `.github/workflows/*`, so a "
            "person lands this change. Mandately says so on the issue once its commit passes review, with the commands "
            "to run.")
    held = {**FOLLOW_UP, "scope": ["wexby/api:.github/workflows/ci.yml", *FOLLOW_UP["scope"]]}
    ok = planner_call(pol, reg, b, {"issue": "WX-7", "request": held})
    assert not ok["isError"], text(ok)
    i = b.issues[ok["structuredContent"]["filed"]]
    assert i["description"].startswith(f"{FOLLOW_UP['brief']}\n\n{said}\n\n## Consent\nscope: wexby/api:.github/")
    assert consent.section(i["description"]).startswith("scope: wexby/api:.github/workflows/ci.yml\n")   # the block
    assert said in text(ok)
    plain = planner_call(pol, reg, b, {"issue": "WX-7", "request": FOLLOW_UP})        # no workflow file: no line
    assert "the App cannot push" not in b.issues[plain["structuredContent"]["filed"]]["description"]
    assert "the App cannot push" not in text(plain)


def test_the_filing_goes_in_the_status_of_the_first_request_state_where_the_board_takes_one(pol, reg, monkeypatch):
    """A follow-up waits for its release at the top of the board (the control plane's backlog), never in a status that
    reads as admitted: the board's `file_issue` is given the status the first request state has, when it takes one."""
    from mandately.adapters import multica
    seen: dict = {}
    plain = multica.MulticaBoard.file_issue

    def with_status(self, title, description, project=None, assignee=None, metadata=None, parent=None, status=None):
        seen["status"] = status
        return plain(self, title, description, project, assignee, metadata, parent)
    monkeypatch.setattr(multica.MulticaBoard, "file_issue", with_status)
    b = Board()
    b.run("WX-7", "t-plan", "a-planner")
    ok = planner_call(pol, reg, b, {"issue": "WX-7", "request": FOLLOW_UP})
    assert not ok["isError"] and seen == {"status": "backlog"} and pol.first_state == "backlog"


# --- 2. ordinary paths: released by delegation, nobody asked about consent (STK-3381, STK-3477) -----------------------
def test_ordinary_work_is_released_by_delegation_and_no_person_is_ever_asked_about_its_consent(tmp_path):
    pol_, b, led = rules_d(tmp_path), DBoard(), SQLiteLedger()
    filed(b, "WX-1", 0, ORDINARY)
    td.run(pol_, led, b, 10, first=True)
    assert [w[0] for w in b.woken] == ["WX-1"] and b.woken[0][1] == td.REVIEWER.id     # the proposal, no fix wake
    b.add("issue.comment", 20, "WX-1", td.REVIEWER, text="reviewed: agree")
    for minutes in (25, 60, 300):
        td.run(pol_, led, b, minutes)
    row = led.get("board:WX-1")
    assert intake.released(row, pol_, led) and row.consent["description"] == ORDINARY    # released with its block
    assert to_people(led) == [] and [p[2] for p in b.posted] == [[]]          # the release note, mentioning nobody
    assert not [t for t in led.transitions("board:WX-1") if t.rule == "intake.incomplete"]


def test_a_filing_without_its_block_wakes_the_planner_once_and_waits_for_it_with_no_ask(tmp_path):
    """STK-3381's shape: filed with no `## Consent`. The control plane woke its Conductor once per version of the
    block (cp/intake.py `consent_route`); here the role `consent_fix` names. Nothing is proposed meanwhile, so nothing
    is released without it, and once the agent writes the block it goes the ordinary way."""
    pol_, b, led = rules_d(tmp_path), DBoard(), SQLiteLedger()
    filed(b, "WX-1", 0, None)
    first = td.run(pol_, led, b, 10, first=True)
    assert first.intake.incomplete == 1 and first.delegation.proposed == [] and b.woken == []
    td.run(pol_, led, b, 11)   # a pass with no event of it: its notice is told (STK-5343)
    ((ref, who, said),) = b.woken
    assert (ref, who) == ("WX-1", PLANNER.id) and said == (
        "WX-1 is filed without what the `change` playbook's template names for it (A request names its project, "
        "playbook, class, the outcome item it serves and its consent):\n- Its consent lines: class D work lists "
        "`scope` and `keys` in its `## Consent` block, one `kind: bound` line each, and it has no `## Consent` "
        "block.\nAdd each from its brief: for the consent lines, every path it will change (`scope: <repo>:<path>`), "
        "the keys it will use (`keys: none` for none), and any spend, go path or action it needs. It waits until each "
        "is there, and nobody is asked to paste them.")
    assert b.posted == []
    b.add("issue.comment", 12, "WX-1", BO, text="looks right")     # another event, the same description: no wake
    td.run(pol_, led, b, 20)
    assert len(b.woken) == 1 and delegation.candidates(pol_, led, td.T0) == []
    edited(b, "WX-1", 25, ORDINARY)                                 # the Planner writes the block
    td.run(pol_, led, b, 30)
    assert [w[1] for w in b.woken] == [PLANNER.id, td.REVIEWER.id]  # now proposed to the Reviewer
    b.add("issue.comment", 35, "WX-1", td.REVIEWER, text="reviewed: agree")
    td.run(pol_, led, b, 40)
    assert intake.released(led.get("board:WX-1"), pol_, led) and to_people(led) == []
    assert led.get("board:WX-1").consent["description"] == ORDINARY


def test_without_consent_fix_the_filing_is_a_comment_and_still_waits(tmp_path):
    pol_, b, led = rules_d(tmp_path, fix=False), DBoard(), SQLiteLedger()
    filed(b, "WX-1", 0, "scope: wexby/api:src/x.py")
    td.run(pol_, led, b, 10, first=True)
    td.run(pol_, led, b, 11)   # a pass with no event of it: its notice is told (STK-5343)
    assert b.woken == [] and b.posted == [("WX-1", (
        "WX-1 is filed without what the `change` playbook's template names for it (A request names its project, "
        "playbook, class, the outcome item it serves and its consent):\n- Its consent lines: class D work lists "
        "`scope` and `keys` in its `## Consent` block, one `kind: bound` line each, and its block lacks `keys`.\nIt "
        "waits until each is there."), [])]


# --- 3. what only a person agrees to: one release ask, showing those lines alone ------------------------------------
def test_a_held_path_in_the_block_is_one_release_ask_and_the_release_records_the_block(tmp_path):
    pol_, b, led = rules_d(tmp_path), DBoard(), SQLiteLedger()
    filed(b, "WX-1", 0, HELD)
    first = td.run(pol_, led, b, 10, first=True)
    assert b.woken == [] and first.delegation.proposed == [] and first.delegation.asked == ["WX-1"]
    ((ref, said, mention),) = b.posted
    assert (ref, mention) == ("WX-1", [td.ANN])                     # one person: the owner
    assert said.startswith(
        "ASK (release): WX-1 is ready to start, and its consent holds what only a person agrees to, so it is not "
        "released by delegation.\nYour `release` agrees to:\n- scope: wexby/api:.github/workflows/ci.yml (it needs the "
        "owner's go at the merge as well)\nThe rest (1 path and its keys) is what a release by delegation may agree to, and is "
        "in its `## Consent` block. It agrees to the whole block as it stands in WX-1's description")
    assert "docs/*" not in said and "keys: none" not in said        # the ordinary lines are not printed
    assert "- `release`: WX-1 starts, bound by its block (recommended)" in said
    for minutes in (20, 200):                                       # asked once, never proposed
        td.run(pol_, led, b, minutes)
    assert len(b.posted) == 1 and b.woken == []
    b.add("issue.comment", 210, "WX-1", BO, text="release")
    td.run(pol_, led, b, 215)
    row = led.get("board:WX-1")
    assert intake.released(row, pol_, led) and row.consent["description"] == HELD
    (ask,) = to_people(led)
    assert ask.closed is not None and ask.data["word"] == "release"
    assert b.posted[-1][1].startswith("Released WX-1 on bo@wexby.example's `release`.")


def test_under_the_control_issues_hold_the_release_ask_waits(tmp_path):
    """The ask goes out only where a proposal could: never while the control issue's `hold` stands (the auto-release's
    `auto_pass` rows), so a pause asks nobody."""
    pol_, b, led = rules_d(tmp_path), DBoard(), SQLiteLedger()
    filed(b, "WX-1", 0, HELD)
    for e in b.events(td.T0 - td.timedelta(minutes=5), td.T0 + td.timedelta(minutes=1)):
        intake.record(e, engine.apply(e, pol_, led), pol_, led, intake.Result())
    at = td.T0 + td.timedelta(minutes=2)
    posted = []
    assert delegation.run(b, pol_, led, at, True, lambda *a: posted.append(a)) == delegation.Result() and posted == []
    assert delegation.run(b, pol_, led, at, False, lambda *a: (posted.append(a), ("c1", None))[1]).asked == ["WX-1"]


def test_a_spend_line_is_a_persons_too_and_the_rows_name_what_delegation_agrees_to(tmp_path):
    pol_, b, led = rules_d(tmp_path), DBoard(), SQLiteLedger()
    filed(b, "WX-1", 0, ORDINARY + "\nspend: up to $20 (eval runs)")
    td.run(pol_, led, b, 10, first=True)
    (said,) = [p[1] for p in b.posted]
    assert "\n- spend: up to $20 (eval runs)\nThe rest (2 paths and its keys)" in said
    # a team whose delegation agrees to spend too proposes it
    d = tmp_path / ".mandately"
    (d / "classes.yml").write_text((d / "classes.yml").read_text() + "consent_delegated: [scope, keys, spend]\n")
    wide = policy.load(d)
    wide.reviewers = wide.release_reviewers = ("agent-review",)
    b2, led2 = DBoard(), SQLiteLedger()
    filed(b2, "WX-1", 0, ORDINARY + "\nspend: up to $20 (eval runs)")
    td.run(wide, led2, b2, 10, first=True)
    assert [w[1] for w in b2.woken] == [td.REVIEWER.id] and b2.posted == []


def test_the_rows_are_checked_on_load():
    from pathlib import Path
    d = Path(__file__).resolve().parents[1] / "src" / "mandately" / "packs" / "default"
    base = policy.load(d)
    assert (base.consent_delegated, base.consent_enforce, base.consent_fix) == (("scope", "keys"), "refuse", "Planner")
    for bad, says in (({"consent_delegated": ["paths"]}, "`consent_delegated` is a list of consent kinds"),
                      ({"consent_enforce": "warn"}, "`consent_enforce` is `refuse` or `off`"),
                      ({"consent_fix": "Planner"}, "`consent_fix` names the role")):
        with pytest.raises(policy.PolicyError) as e:          # the rows' shapes are classes.yml's schema (STK-3325)
            policy.checked("classes.yml", {**yaml.safe_load((d / "classes.yml").read_text()), **bad})
        assert says in e.value.args[0]
    assert base.held_entry("acme/api", "infra/*") and base.held_entry("acme/api", "infra/main.tf")
    assert base.held_entry("acme/api", "*") and not base.held_entry("acme/api", "src/*")


def test_the_release_ask_says_where_the_owners_release_gives_his_go(tmp_path):
    """With classes.yml `consent_stands_for_owner_go`, a held file named exactly is given its go by the owner's release
    (core.engine `owners_consent`); a folder over it, or a path sensitive.yml `never_consent` names, is asked at the
    merge as well."""
    pol_ = dataclasses.replace(rules_d(tmp_path), consent_stands_for_owner_go=True)
    block = consent.parse("scope: wexby/api:.mandately/lifecycle.yml wexby/api:infra/* wexby/api:.github/workflows/ci.yml"
                          "\nkeys: none")
    said = delegation.consent_ask("WX-1", pol_.for_person(block), block, pol_).text()
    assert "- scope: wexby/api:.mandately/lifecycle.yml (it needs the owner's go, which the owner's `release` gives)" in said
    assert "- scope: wexby/api:infra/* (it needs the owner's go at the merge as well)" in said
    assert "- scope: wexby/api:.github/workflows/ci.yml (it needs the owner's go at the merge as well)" in said


# --- 4. a release of a block that lacks a line is refused, naming each ----------------------------------------------
def test_a_persons_release_of_an_incomplete_block_is_refused_naming_each_line(tmp_path):
    pol_, b, led = rules_d(tmp_path, fix=False), DBoard(), SQLiteLedger()
    filed(b, "WX-1", 0, None, by=BO)
    td.run(pol_, led, b, 10, first=True)
    td.run(pol_, led, b, 11)   # a pass with no event of it: its notice is told (STK-5343)
    b.posted.clear()
    b.add("issue.comment", 15, "WX-1", BO, text="release")
    td.run(pol_, led, b, 20)
    assert not intake.released(led.get("board:WX-1"), pol_, led)
    (said,) = [t for t in led.transitions("board:WX-1") if t.rule == "command.release"]
    assert said.verdict == "refuse"
    note = ("Release refused: WX-1 is filed without the `## Consent` lines `scope` and `keys` that class D needs, "
            "which it names before it starts (selection.yml `filing`). Add them to the issue (the consent lines in its "
            "description, or in a `## Consent` comment); say `release` again once they are there.")
    assert said.reason == note and b.posted == [("WX-1", note, [])]
    assert [t.rule for t in led.transitions("board:WX-1")].count(intake.REFUSED_RULE) == 1
    td.run(pol_, led, b, 30)
    assert len(b.posted) == 1                                       # told once
    # the person's own lines, or the block in the description, and the release stands
    b.add("issue.comment", 35, "WX-1", BO, text=f"## Consent\n{ORDINARY}")
    b.add("issue.comment", 36, "WX-1", BO, text="release")
    td.run(pol_, led, b, 40)
    assert intake.released(led.get("board:WX-1"), pol_, led)


def test_a_release_said_before_the_rule_began_stands(tmp_path):
    """classes.yml `consent_enforce_since` (STK-3230): the control plane only warned of a missing line until it refused
    the release (policy/consent.yml:18-20, `refuse` since 2026-11-02), so a release it took before that day stands, as
    the owner's of STK-1604 on 2026-10-21 did; one said on the day or after is refused as before."""
    pol_ = dataclasses.replace(rules_d(tmp_path, fix=False), consent_enforce_since=(td.T0 + timedelta(days=1)).date())
    b, led = DBoard(), SQLiteLedger()
    filed(b, "WX-1", 0, None, by=BO)
    filed(b, "WX-2", 1, None, by=BO)
    b.add("issue.comment", 5, "WX-1", BO, text="release")
    td.run(pol_, led, b, 10, first=True)
    assert intake.released(led.get("board:WX-1"), pol_, led)
    assert not any(t.rule == intake.REFUSED_RULE for t in led.transitions("board:WX-1"))
    b.add("issue.comment", 60 * 24 + 5, "WX-2", BO, text="release")
    td.run(pol_, led, b, 60 * 24 + 10)
    assert not intake.released(led.get("board:WX-2"), pol_, led)
    assert policy.load(tmp_path / ".mandately").consent_enforce_since is None      # unset: every release is read so


def test_a_release_naming_several_issues_refuses_only_the_incomplete_one(tmp_path):
    pol_, b, led = rules_d(tmp_path, fix=False), DBoard(), SQLiteLedger()
    filed(b, "WX-1", 0, None, by=BO)
    filed(b, "WX-2", 1, ORDINARY, by=BO)
    filed(b, "WX-3", 2, ORDINARY, by=BO, status="todo")             # where the word is said
    td.run(pol_, led, b, 10, first=True)
    b.add("issue.comment", 15, "WX-3", BO, text="release WX-1 WX-2")
    td.run(pol_, led, b, 20)
    assert not intake.released(led.get("board:WX-1"), pol_, led) and intake.released(led.get("board:WX-2"), pol_, led)
    assert [p[0] for p in b.posted if p[1].startswith("Release refused")] == ["WX-1"]
    # said on the incomplete issue itself, naming it among others: it is refused, the others stand
    filed(b, "WX-4", 21, None, by=BO)
    filed(b, "WX-5", 22, ORDINARY, by=BO)
    b.add("issue.comment", 25, "WX-4", BO, text="release WX-4 WX-5")
    td.run(pol_, led, b, 30)
    assert not intake.released(led.get("board:WX-4"), pol_, led) and intake.released(led.get("board:WX-5"), pol_, led)
    # each gets its answer: WX-4 its refusal, and WX-5, released by the same word, its release
    assert [p[0] for p in b.posted if p[1].startswith("Release refused")] == ["WX-1", "WX-4"]
    assert [p[0] for p in b.posted if p[1].startswith("Released WX-5 on bo@wexby.example's `release`, said on WX-4.")] \
        == ["WX-5"]


def test_enforce_off_lets_the_release_stand(tmp_path):
    pol_, b, led = rules_d(tmp_path, fix=False), DBoard(), SQLiteLedger()
    pol_ = dataclasses.replace(pol_, consent_enforce="off")
    filed(b, "WX-1", 0, None, by=BO)
    td.run(pol_, led, b, 10, first=True)
    b.add("issue.comment", 15, "WX-1", BO, text="release")
    td.run(pol_, led, b, 20)
    assert intake.released(led.get("board:WX-1"), pol_, led)
    assert engine.release_refused("board:WX-1", pol_, led) == (None, False)


def test_stk_4739_a_filing_names_its_playbook_and_the_outcome_item_it_serves_so_a_release_finds_it_complete(pol, reg):
    b = Board()
    b.run("WX-7", "t-plan", "a-planner")
    bad = planner_call(pol, reg, b, {"issue": "WX-7", "request": {**FOLLOW_UP, "playbook": "chnage"}})
    assert bad["isError"] and text(bad).startswith("Refused, nothing filed: `chnage` is no playbook in playbooks.yml.")
    ok = planner_call(pol, reg, b, {"issue": "WX-7", "request": {**FOLLOW_UP, "playbook": "change", "serves": "2"}})
    assert not ok["isError"], text(ok)
    assert b.issues[ok["structuredContent"]["filed"]]["metadata"] == {
        "ledger_kind": "request", "size": "S", "playbook": "change", "serves": "2", "impact": "D"}


def test_stk_5242_a_filing_whose_scope_covers_a_path_no_deputy_answers_for_and_its_brief_names_none_is_refused(pol, reg):
    """The plan tool's `request` reads a scope as the filing check does (core.intake `wide`): where people.yml names a
    deputy, a `scope:` line that covers a sensitive.yml `never_deputy` path or a power file of the rules, while the
    brief names no such path, is refused with the line to narrow. A brief that names one in its own `scope:` line files.
    STK-4968, STK-5026 and STK-5232 were filed with `mandately:src/*` for work that never touched the admin app."""
    from mandately.core import deputies
    with_deputy = dataclasses.replace(pol, deputies=(deputies.Deputy(ANN, "deputy-ann", "z", "s"),),
                                      never_deputy=["wexby/api:src/admin/app/*"])
    b = Board()
    b.run("WX-7", "t-plan", "a-planner")
    wide = {**FOLLOW_UP, "scope": ["wexby/api:src/*", "wexby/api:tests/*"]}
    r = planner_call(with_deputy, reg, b, {"issue": "WX-7", "request": wide})
    assert r["isError"] and text(r) == (
        "Refused, nothing filed: `wexby/api:src/*` covers `wexby/api:src/admin/app/*`, a path only a person answers "
        "for (sensitive.yml `never_deputy`, or the rules' power files). Its brief names no path there, so every ask on "
        "it goes to the person, never to their deputy. Narrow the line to the folders the work changes. Where the "
        "work does change such a path, name it in a `scope: <repo>:<path>` line of its brief, outside `## Consent`.")
    assert len(b.issues) == 1                                       # nothing filed
    named = {**wide, "brief": FOLLOW_UP["brief"] + "\n\nscope: wexby/api:src/admin/app/page.tsx"}
    assert not planner_call(with_deputy, reg, b, {"issue": "WX-7", "request": named})["isError"]
    assert not planner_call(pol, reg, b, {"issue": "WX-7", "request": wide})["isError"]     # no deputy: as before
