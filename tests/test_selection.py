"""STK-2894 (C6): the control plane's selection rows in its own shape, read by the core when a team keeps a
selection.yml, and compared by the watch with what the control plane decided on the board. Without the file nothing
changes."""
from __future__ import annotations

import shutil
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
import yaml

from conftest import OWN_RULES, pack_folder, private_pack
from mandately.core import engine, policy, selection
from mandately.core.events import Actor, Event
from mandately.core.ledger import SQLiteLedger

PACKS = Path(__file__).resolve().parents[1] / "src" / "mandately" / "packs"
T0 = datetime(2026, 11, 16, 9, 0, tzinfo=timezone.utc)
REVIEWER = Actor("claude", "Reviewer", "agent")
PEOPLE = "owner: [owner]\nroles:\n  release: [owner]\n  go: [owner]\n  ship: [owner]\nagents: [claude]\n"
ROWS = OWN_RULES / "selection.yml"
PACK = yaml.safe_load(ROWS.read_text()) if ROWS.exists() else {}      # private: a test that reads it skips without it


def _key(doc, name):
    """The value of `name` anywhere in the private pack's selection.yml, else None."""
    if isinstance(doc, dict):
        if name in doc:
            return doc[name]
        return next((v for v in (_key(x, name) for x in doc.values()) if v is not None), None)
    return None


# the owner, and who the control plane posts as: the private pack's own account where it is present
OWNER, GUARD = Actor("owner", "Ann"), Actor((_key(PACK, "control_plane") or ["guard@wexby.example"])[0], "control plane")


def rules(tmp_path: Path, selection_yml: dict | None | str = "pack") -> policy.PolicySet:
    d = tmp_path / ".mandately"
    shutil.rmtree(d, ignore_errors=True)
    shutil.copytree(private_pack(), d)
    (d / "people.yml").write_text(PEOPLE)
    if selection_yml is None:
        (d / "selection.yml").unlink()
    elif selection_yml != "pack":
        (d / "selection.yml").write_text(yaml.safe_dump(selection_yml, sort_keys=False))
    return policy.load(d)


def ev(kind, ref, actor=GUARD, minutes=0, **data) -> Event:
    return Event("board", kind, T0 + timedelta(minutes=minutes), ref, actor, data)


def filed(led, pol, ref, minutes=0, **md):
    """An issue filed in backlog, with its metadata."""
    return engine.apply(ev("issue.created", ref, OWNER, minutes, title=f"{ref} work", project="Product",
                           metadata={"ledger_kind": "request", **md}), pol, led)


def say(led, pol, ref, text, actor=GUARD, minutes=1, **data):
    return engine.apply(ev("issue.comment", ref, actor, minutes, text=text, **data), pol, led)


# --- the file -------------------------------------------------------------------------------------------------------

def test_the_pack_holds_the_control_planes_tables_and_a_team_without_it_is_judged_as_before(tmp_path):
    private_pack()
    assert selection.problems(PACK) == [] and set(selection.TABLES) <= set(PACK)
    assert rules(tmp_path).selection is not None and "selection.yml" in rules(tmp_path).source
    without = rules(tmp_path, None)
    assert without.selection is None
    led = SQLiteLedger()
    filed(led, without, "STK-1", size="S")
    t = say(led, without, "STK-1", "PROPOSAL (auto-release): STK-1 by rule `size S` (filed size S).")
    assert t.rule == "" and t.agrees is None                     # no file: the comment is a comment, as before


def test_a_wrong_row_names_the_file_and_the_key(tmp_path):
    private_pack()
    bad = dict(PACK, admit=[{"when": ["holds_slots"], "then": "skip", "why": "x"}] + PACK["admit"][1:])
    with pytest.raises(policy.PolicyError, match=r"selection.yml: admit\[0\].when: facts of admit"):
        rules(tmp_path, bad)


def test_three_valued_a_fact_only_its_control_plane_has_is_needed_only_when_it_decides():
    f = selection.Facts({"backlog": lambda: False})
    rows = [{"when": ["squad_room", "backlog"], "then": "candidate", "why": "a"}, {"when": [], "then": "skip", "why": "b"}]
    assert selection.decide(rows, f)[0] == "skip"                # backlog false: squad_room not needed
    got, row, unknown = selection.decide(rows, selection.Facts({"backlog": lambda: True}))
    assert got is selection.NOT_COMPARED and unknown == ["squad_room"]


# --- the comparisons ------------------------------------------------------------------------------------------------

def test_a_proposal_the_rows_make_too_agrees_and_one_they_refuse_disagrees(tmp_path):
    pol, led = rules(tmp_path), SQLiteLedger()
    filed(led, pol, "STK-1", impact="D")
    t = say(led, pol, "STK-1", "[@Reviewer](mention://agent/r) PROPOSAL (auto-release): STK-1 by rule `impact D` "
                               "(filed size -, impact D; delegation policy `v3`).")
    assert t.rule == "selection.auto_candidate.agree" and t.agrees is True
    assert "squad_room True" in t.reason                         # the guard's pass-level fact, named
    filed(led, pol, "STK-2", impact="C")                          # impact C is never delegated
    t = say(led, pol, "STK-2", "PROPOSAL (auto-release): STK-2 by rule `impact C`.", minutes=2)
    assert t.rule == "selection.auto_candidate.disagree" and t.agrees is False and "B6: impact A, B or C" in t.reason
    filed(led, pol, "STK-3", size="S")
    t = say(led, pol, "STK-3", "PROPOSAL (auto-release): STK-3 by rule `impact S`.", minutes=3)
    assert t.rule == "selection.auto_rule.disagree" and t.agrees is False


def test_a_release_ask_already_out_and_a_standing_issue_are_never_candidates(tmp_path):
    pol, led = rules(tmp_path), SQLiteLedger()
    filed(led, pol, "STK-4", impact="D")
    say(led, pol, "STK-4", "ASK (release): STK-4 was proposed for auto-release (impact D) and the Reviewer objected")
    t = say(led, pol, "STK-4", "PROPOSAL (auto-release): STK-4 by rule `impact D`.", minutes=2)
    assert t.agrees is False and "a release ask went out" in t.reason
    filed(led, pol, "STK-151", impact="D")
    assert say(led, pol, "STK-151", "PROPOSAL (auto-release): STK-151 by rule `impact D`.").agrees is False


def test_the_reviewers_agree_is_a_release_and_an_admission_of_it_agrees_with_its_class(tmp_path):
    pol, led = rules(tmp_path), SQLiteLedger()
    pol.reviewers = pol.release_reviewers = ("claude",)
    filed(led, pol, "STK-5", impact="D")
    assert say(led, pol, "STK-5", "Admitted: class intangible, type product.", minutes=1).agrees is False  # unreleased
    say(led, pol, "STK-5", "PROPOSAL (auto-release): STK-5 by rule `impact D`.", minutes=1.5)
    t = say(led, pol, "STK-5", "reviewed: agree", REVIEWER, minutes=2)
    assert t.rule == "selection.reviewed.agree" and t.agrees is None    # the Reviewer's own word: no agreement count
    t = say(led, pol, "STK-5", "/note Admitted: class standard, type product, window open; the squad has it.",
            minutes=3)
    assert t.rule == "selection.class.agree" and t.agrees is True
    assert say(led, pol, "STK-5", "Admitted: class fixed_date, type product.", minutes=4).agrees is False


def test_an_after_on_open_work_and_a_start_date_to_come_hold_an_admission(tmp_path):
    pol, led = rules(tmp_path), SQLiteLedger()
    filed(led, pol, "STK-6")
    filed(led, pol, "STK-7", after="STK-6")
    engine.apply(ev("issue.comment", "STK-7", OWNER, 1, text="release"), pol, led)
    t = say(led, pol, "STK-7", "Admitted: class standard, type product.", minutes=2)
    assert t.agrees is False and t.rule == "selection.admission.disagree"
    engine.apply(ev("issue.created", "STK-8", OWNER, 0, title="later", project="Product",
                    metadata={"ledger_kind": "request"}, start_date="2026-12-01"), pol, led)
    engine.apply(ev("issue.comment", "STK-8", OWNER, 1, text="release"), pol, led)
    assert say(led, pol, "STK-8", "Admitted: class standard, type product.", minutes=2).agrees is False


def test_an_expedite_ask_the_rows_make_agrees_once(tmp_path):
    pol, led = rules(tmp_path), SQLiteLedger()
    filed(led, pol, "STK-9", recommended_class="expedite")
    text = "ASK (release): STK-9 is filed with a recommended class of expedite: prod is down"
    t = say(led, pol, "STK-9", text)
    assert t.rule == "selection.expedite_ask.agree" and t.agrees is True
    assert say(led, pol, "STK-9", text, minutes=2).agrees is False        # asked once: the second is not the rows'


def test_a_row_that_needs_a_fact_only_its_control_plane_has_reads_not_compared(tmp_path):
    private_pack()
    rows = dict(PACK, admission=[{"when": ["ops_held"], "then": "skip", "why": "the Ops agent's"}] + PACK["admission"])
    pol, led = rules(tmp_path, rows), SQLiteLedger()
    filed(led, pol, "STK-10")
    t = say(led, pol, "STK-10", "Admitted: class standard, type product.")
    assert t.rule == "selection.admission.not_compared" and t.agrees is None and "ops_held" in t.reason


# --- the Conductor's review of C6 (STK-2894, 2026-11-06): one decision test per fix ---------------------------------
CONDUCTOR = "multica-agent:9988bc30-52d3-40eb-aaa6-2f5a61e9e3d0"
AT = lambda minutes: (T0 + timedelta(minutes=minutes)).isoformat()      # noqa: E731


def test_the_watch_reads_selection_yml_from_main_as_it_reads_its_other_optional_files(tmp_path, monkeypatch):
    from mandately.cli import local
    for k, v in {"GIT_AUTHOR_NAME": "Ann", "GIT_AUTHOR_EMAIL": "ann@wexby.example", "GIT_COMMITTER_NAME": "Ann",
                 "GIT_COMMITTER_EMAIL": "ann@wexby.example"}.items():
        monkeypatch.setenv(k, v)
    origin, work = tmp_path / "origin.git", tmp_path / "work"
    run = lambda cwd, *a: subprocess.run(a, cwd=cwd, check=True, capture_output=True, text=True)  # noqa: E731
    run(tmp_path, "git", "init", "--quiet", "--bare", str(origin))
    run(origin, "git", "symbolic-ref", "HEAD", "refs/heads/main")
    run(tmp_path, "git", "clone", "--quiet", str(origin), str(work))
    shutil.copytree(private_pack(), work / ".mandately")
    (work / ".mandately" / "people.yml").write_text(PEOPLE)
    (work / ".mandately" / "connections.yml").write_text("board: {kind: multica, workspace: wexby}\n")
    run(work, "git", "add", ".")
    run(work, "git", "commit", "--quiet", "-m", "rules")
    run(work, "git", "push", "--quiet", "origin", "HEAD:main")
    run(work, "git", "remote", "set-head", "origin", "main")
    d = local.merged_rules(work, tmp_path / "rules", fetch=False)
    assert "selection.yml" in local.OPTIONAL_FILES and policy.load(d).selection is not None


def test_every_rules_file_the_policy_reads_is_in_the_merged_copy(monkeypatch):
    """The watch and every job read the rules from merged_rules' copy, which holds RULE_FILES and OPTIONAL_FILES only:
    a file policy.load reads that the copy leaves out is never live. routing.yml was left out until 2026-11-16, so no
    run had a seat, no seat was held at its usage limit and none was lent (STK-3279)."""
    from mandately.cli import local
    rules = pack_folder("default").resolve()     # a shipped pack, so the published tree runs this too
    asked: set[str] = set()
    for name in ("is_file", "exists", "read_text", "open"):
        real = getattr(Path, name)

        def spy(self, *a, _real=real, **kw):
            if self.suffix == ".yml" and self.parent.resolve() == rules:
                asked.add(self.name)
            return _real(self, *a, **kw)
        monkeypatch.setattr(Path, name, spy)
    policy.load(rules)
    assert "routing.yml" in asked
    assert sorted(asked - {*local.RULE_FILES, *local.OPTIONAL_FILES}) == []


def test_only_a_tables_comparison_counts_as_an_agreement():
    assert selection.agrees("selection.auto_candidate.agree", "proceed") is True
    assert selection.agrees("selection.class.disagree", "refuse") is False
    for rule in ("selection.reviewed.agree", "selection.release_ask", "selection.admission.not_compared",
                 "selection.reviewed.object"):
        assert selection.agrees(rule, "record") is None, rule


def test_work_an_unasked_rule_releases_is_released_with_the_rules_class(tmp_path):
    pol, led = rules(tmp_path), SQLiteLedger()
    title = "Docs: write back learnings from STK-79"
    engine.apply(ev("issue.created", "STK-20", Actor(CONDUCTOR, "Conductor", "agent"), 0, title=title,
                    project="Agentic control plane", metadata={"ledger_kind": "request"}), pol, led)
    t = say(led, pol, "STK-20", "/note Admitted: class intangible, type harness.", creator=CONDUCTOR)
    assert t.rule == "selection.class.agree" and "A16: the class of the `unasked` rule" in t.reason
    # filed by anyone else, the rule trusts nobody: not released, as the guard reads it
    engine.apply(ev("issue.created", "STK-21", OWNER, 0, title=title, project="Agentic control plane",
                    metadata={"ledger_kind": "request"}), pol, led)
    t = say(led, pol, "STK-21", "/note Admitted: class intangible, type harness.", creator="someone@wexby.example")
    assert t.rule == "selection.admission.disagree" and "A4: not released" in t.reason
    # its sub-issue: who filed the parent is on the parent's row (core.engine ROW_DATA `creator`), so it is released
    # with its parent and the rows judge it: a build is admitted through its request, never on its own (A8)
    engine.apply(ev("issue.created", "STK-22", OWNER, 0, title="one learning", project="Agentic control plane",
                    parent="STK-20", metadata={"ledger_kind": "build"}), pol, led)
    t = say(led, pol, "STK-22", "/note Admitted: class intangible, type harness.", creator=CONDUCTOR)
    assert t.rule == "selection.admission.disagree" and "A8: nothing to admit" in t.reason
    facts = selection.issue_facts("STK-22", T0 + timedelta(minutes=2), pol, led, pol.selection.get("params") or {})
    assert facts["released"]() is True and facts["rule_class"]() == "intangible"


def test_the_live_admission_reads_who_filed_an_issue_from_its_row(tmp_path):
    """The live admission (core.dispatch, `live` and `holding`) judges with no event, so the `unasked` rule read who
    filed an issue as not known and admitted nothing: each fix of a red main the Conductor filed waited for a person's
    `release` (STK-4570 13 hours on 2026-12-02, STK-4778, STK-4907). Who filed it is on its row (core.engine ROW_DATA
    `creator`): the Conductor's is released with the rule's class, anyone else's is not released, and a row from
    before `creator` was kept is still not compared."""
    pol, led = rules(tmp_path), SQLiteLedger()
    title = "Docs: write back learnings from STK-79"
    for key, creator in (("STK-50", CONDUCTOR), ("STK-51", "someone@wexby.example"), ("STK-52", None)):
        engine.apply(ev("issue.created", key, Actor(CONDUCTOR, "Conductor", "agent"), 0, title=title,
                        project="Agentic control plane", metadata={"ledger_kind": "request"},
                        **({"creator": creator} if creator else {})), pol, led)
    at, params = T0 + timedelta(minutes=5), pol.selection.get("params") or {}

    def fact(key, name):
        return selection.issue_facts(key, at, pol, led, params)[name]()
    assert [fact(k, "released") for k in ("STK-50", "STK-51")] == [True, False]
    assert fact("STK-52", "released") is selection.NOT_COMPARED
    assert fact("STK-50", "rule_class") == "intangible"
    got, row, unknown, _ = selection.admission(pol.selection, "STK-50", at, pol, led, live=True)
    assert "A4" not in str(row.get("why")) and "released" not in unknown and "rule_class" not in unknown


def test_the_boards_stamps_release_and_hold_up_to_the_comment_and_no_later(tmp_path):
    pol, led = rules(tmp_path), SQLiteLedger()
    # released by a stamp only (the guard's metadata, no word the watch saw): its own release, admitted
    filed(led, pol, "STK-30", released_at=AT(-5))
    assert say(led, pol, "STK-30", "/note Admitted: class standard, type product.").rule == "selection.class.agree"
    # held after its release: not released
    filed(led, pol, "STK-31", released_at=AT(-5), held_at=AT(-2))
    assert say(led, pol, "STK-31", "/note Admitted: class standard.").rule == "selection.admission.disagree"
    # the auto-release stamped it after the proposal: at the proposal it was not released, so they agree
    filed(led, pol, "STK-32", impact="D", released_at=AT(30))
    assert say(led, pol, "STK-32", "PROPOSAL (auto-release): STK-32 by rule `impact D`.").agrees is True
    # held before the proposal: its own last stamp is a hold, so the rows skip it
    filed(led, pol, "STK-33", impact="D", held_at=AT(-1))
    t = say(led, pol, "STK-33", "PROPOSAL (auto-release): STK-33 by rule `impact D`.")
    assert t.agrees is False and "B6: held" in t.reason


def test_an_issue_the_watch_holds_no_row_for_is_not_compared(tmp_path):
    pol, led = rules(tmp_path), SQLiteLedger()
    filed(led, pol, "STK-40", impact="D")
    t = say(led, pol, "STK-40", "PROPOSAL (auto-release): STK-999 by rule `impact D`.")
    assert t.rule == "selection.auto_candidate.not_compared" and t.agrees is None and "STK-999" in t.reason
    t = say(led, pol, "STK-40", "ASK (release): STK-998 is filed with a recommended class of expedite: x", minutes=2)
    assert t.rule == "selection.expedite_ask.not_compared" and t.agrees is None


def test_impact_on_the_first_line_alone_is_read_as_the_guard_reads_it(tmp_path):
    pol, led = rules(tmp_path), SQLiteLedger()
    filed(led, pol, "STK-50")                                     # no metadata impact
    t = say(led, pol, "STK-50", "PROPOSAL (auto-release): STK-50 by rule `impact D`.",
            first_line="Ready to release (impact D).")
    assert t.rule == "selection.auto_candidate.agree" and t.agrees is True
    filed(led, pol, "STK-51")                                     # a proposal of another issue: its line is not seen
    t = say(led, pol, "STK-50", "PROPOSAL (auto-release): STK-51 by rule `impact D`.", minutes=2)
    assert t.rule == "selection.auto_candidate.not_compared" and "impact_on_word" in t.reason   # was impact_abc


def test_only_the_control_planes_first_line_is_judged_and_a_persons_command_goes_through(tmp_path):
    pol, led = rules(tmp_path), SQLiteLedger()
    filed(led, pol, "STK-60", impact="D")
    t = say(led, pol, "STK-60", "release\nPROPOSAL (auto-release): STK-60 by rule `impact D`.", OWNER)
    assert t.rule == "command.release" and t.verdict == "proceed"
    quote = Actor("multica-agent:aa", "an agent", "agent")
    t = say(led, pol, "STK-60", "PROPOSAL (auto-release): STK-60 by rule `impact D`.", quote, minutes=2)
    assert not t.rule.startswith("selection.")                   # an agent quoting it: not the guard's
    t = say(led, pol, "STK-60", "/note Done.\nAdmitted: class standard", minutes=3)
    assert not t.rule.startswith("selection.")                   # the shape below the first line: a quote
    nobody = rules(tmp_path, dict(PACK, params={k: v for k, v in PACK["params"].items() if k != "control_plane"}))
    filed(led, nobody, "STK-61", impact="D")
    assert say(led, nobody, "STK-61", "PROPOSAL (auto-release): STK-61 by rule `impact D`.").rule == ""


def test_a_review_counts_as_the_guard_reads_it(tmp_path):
    pol, led = rules(tmp_path), SQLiteLedger()
    pol.reviewers = pol.release_reviewers = ("claude",)
    propose = lambda ref, minutes: say(led, pol, ref, f"PROPOSAL (auto-release): {ref} by rule `impact D`.",  # noqa
                                       minutes=minutes)
    admitted = lambda ref, minutes: say(led, pol, ref, "/note Admitted: class standard.", minutes=minutes)  # noqa
    filed(led, pol, "STK-70", impact="D")
    assert say(led, pol, "STK-70", "reviewed: agree", REVIEWER).rule == "selection.reviewed.unasked"  # nothing waits
    propose("STK-70", 2)
    assert say(led, pol, "STK-70", "reviewed: agree", REVIEWER, 3, edited=True).rule == "selection.reviewed.edited"
    assert admitted("STK-70", 4).rule == "selection.admission.disagree"        # neither released it
    filed(led, pol, "STK-71", impact="D")
    propose("STK-71", 1)
    assert say(led, pol, "STK-71", "reviewed: agree", REVIEWER, 62).rule == "selection.reviewed.late"
    assert admitted("STK-71", 63).rule == "selection.admission.disagree"
    filed(led, pol, "STK-72", impact="D")
    propose("STK-72", 1)
    assert say(led, pol, "STK-72", "reviewed: object: prod write", REVIEWER, 2).rule == "selection.reviewed.object"
    assert say(led, pol, "STK-72", "reviewed: agree", REVIEWER, 3).rule == "selection.reviewed.again"  # first stands
    assert admitted("STK-72", 4).rule == "selection.admission.disagree"
    filed(led, pol, "STK-73", impact="D")
    propose("STK-73", 1)
    assert say(led, pol, "STK-73", "reviewed: agree", REVIEWER, 30).rule == "selection.reviewed.agree"
    assert admitted("STK-73", 31).rule == "selection.class.agree"


def test_a_class_row_that_takes_a_facts_value_must_hold_that_fact():
    private_pack()
    bad = dict(PACK, **{"class": [{"when": ["holder.title starts evaluate:", "due_date"], "then": "rule_class",
                                   "why": "x"}] + PACK["class"]})
    assert selection.problems(bad) == ["Class of service, row 1: its Then, rule_class, gives that fact's value, so the row needs the fact. "
                                       "Add rule_class to its When, or choose another Then"]
    ok = dict(PACK, **{"class": [{"when": ["holder.title starts evaluate:", "rule_class"], "then": "rule_class",
                                  "why": "x"}] + PACK["class"]})
    assert selection.problems(ok) == []


# --- the live admission (STK-2986): the same rows decide, by the same evaluator -------------------------------------
def test_the_live_admission_decides_as_the_comparison_judges_with_the_same_inputs(tmp_path):
    """One ledger, one moment: the comparison of the control plane's `Admitted:` comment and the live admission
    (core.dispatch's call) read the same admission row and the same class."""
    pol, led = rules(tmp_path), SQLiteLedger()
    filed(led, pol, "STK-1")
    filed(led, pol, "STK-2", **{"class": "fixed_date"})
    filed(led, pol, "STK-6")
    filed(led, pol, "STK-7", after="STK-6")                      # waits on open work: nothing to admit
    for ref in ("STK-1", "STK-2", "STK-7"):
        engine.apply(ev("issue.comment", ref, OWNER, 1, text="release"), pol, led)
    at = T0 + timedelta(minutes=2)
    live = {a.ref: a for a in selection.admissions(["STK-1", "STK-2", "STK-7"], [], at, pol, led)}
    for ref, klass in (("STK-1", "standard"), ("STK-2", "fixed_date")):
        t = say(led, pol, ref, f"Admitted: class {klass}, type product.", minutes=2)
        assert t.rule == "selection.class.agree" and (live[ref].verdict, live[ref].klass) == ("admit", klass)
        assert selection.admission(pol.selection, ref, at, pol, led, live=True)[1]["why"].startswith("A8: released")
    t = say(led, pol, "STK-7", "Admitted: class standard, type product.", minutes=2)
    assert t.rule == "selection.admission.disagree" and "A8: nothing to admit" in t.reason
    assert (live["STK-7"].verdict, live["STK-7"].table, live["STK-7"].why) == ("skip", "admission",
                                                                                "A8: nothing to admit (after STK-6)")


def test_the_pack_carries_the_live_admissions_params():
    private_pack()
    params = PACK["params"]
    assert {k: params[k] for k in ("wip", "expedite_limit", "split", "timezone")} == {
        "wip": 6, "expedite_limit": 1, "split": "60/40", "timezone": "Europe/Amsterdam"}
    assert params["windows"] == [{"days": "daily", "from": "00:00", "to": "24:00"}]
    assert params["harness_projects"] == ["Agentic control plane", "Operations"]


def _catch_all(**params) -> dict:
    rows = {t: [{"when": [], "then": spec["verdicts"][-1 if t == "expedite_ask" else 0], "why": "all"}]
        for t, spec in selection.TABLES.items()}
    return {**rows, "order": {n: list(k) for n, k in selection.ORDER_KEYS.items()}, "params": params}


def test_the_live_admissions_params_are_checked_by_name():
    assert selection.problems(_catch_all(wip=2, expedite_limit=1, split="60/40", timezone="Europe/Amsterdam",
                                         windows=[{"days": ["mon", "Tuesday"], "from": "23:00", "to": "07:00"}],
                                         harness_projects=["Ops"])) == []
    for params, says in (({"wip": True}, "params: "), ({"wip": -1}, "params.wip: 0 or more"),
                         ({"split": "60/50"}, "Product and harness share: 60/50 makes 110"),
                         ({"timezone": "Mars/Base"}, "Time zone: `Mars/Base` is no time zone. Write it as a region"),
                         ({"unasked": [{"creator": "ann", "project": "Ops", "class": "standard"}, {"creator": "ann", "class": "standard"}]},
                          "Work that counts as released, row 2: fill in Project, Title starts with or both"),
                         ({"unasked": [{"creator": "ann", "project": "Ops", "class": "standard"}, {"project": "Ops", "class": "standard"}]},
                          "Work that counts as released, row 2: fill in Filed by and Class of service"),
                         ({"windows": [{"days": "sometimes", "from": "09:00", "to": "18:00"}]}, "params.windows[0]"),
                         ({"windows": [{"days": "daily", "from": "9", "to": "18:00"}]}, "params.windows[0]")):
        assert selection.problems(_catch_all(**params))[0].startswith(says), params


def test_a_window_past_midnight_runs_into_the_next_day_in_its_time_zone():
    params = {"timezone": "Europe/Amsterdam", "windows": [{"days": ["fri"], "from": "23:00", "to": "07:00"}]}
    sat = datetime(2026, 11, 21, tzinfo=timezone.utc)                  # Amsterdam is UTC+1 in November
    assert selection.in_window(sat + timedelta(hours=5), params)      # 06:00 on Saturday there
    assert not selection.in_window(sat + timedelta(hours=7), params)  # 08:00
    assert selection.in_window(sat - timedelta(minutes=30), params)   # 00:30 on Saturday
    assert not selection.in_window(sat - timedelta(hours=3), params)  # 22:00 on Friday
    assert selection.in_window(sat, {})                                # no windows: always open


def test_an_empty_list_of_windows_is_always_open_like_no_key():
    sat = datetime(2026, 11, 21, tzinfo=timezone.utc)
    for at in (sat, sat + timedelta(hours=13)):
        assert selection.in_window(at, {"windows": []}) and selection.in_window(at, {"windows": None})
    assert selection.problems(_catch_all(windows=[])) == []
