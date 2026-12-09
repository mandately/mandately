"""The doctor acts under standing grants, as its own identity, never as a person (STK-4666, core.doctor): a heals.yml
command it runs by hand (the `heal` tool's `run <command>`) runs only under a grant of its standing consent that names it
and the finding's kind, never one on the Never list, and within the cap a person set for a paid one; each act is a row
citing its grant, in the daily digest; and the stack runs it with the doctor's own GitHub key, never its own, so with
no key the doctor pushes nothing and with one it pushes land branches only.

On a made team: test_doctor.py's, its doctor the agent Medic, with commands and grants of the test's own. Every name,
command and time here is made up for the test."""
from __future__ import annotations

import subprocess
import sys

import pytest

from mandately.core import doctor, heals, notify, policy, queue, reactions
from mandately.core.ledger import Row
from test_doctor import MEDIC, Clinic, heal, team, went_on
from test_heals import CONTROL, found, issue, ledger
from test_intake import mins
from test_own_findings import Asking, Stack

COMMANDS = """commands:
  reopen: {run: "tools/pr.sh reopen {issue}", object: [cracks], why: a pull request whose CI never started}
  record: {run: "tools/replay.sh record {issue}", object: [cracks], cost: 0.30 USD}
  deploy: {run: "tools/deploy.sh {issue}", object: [cracks], prod: true}
  say: {run: "tools/say.sh {issue} go", object: [cracks]}
  secret: {run: "gh secret set MANDATELY_DOCTOR_GITHUB_TOKEN", object: [cracks]}
  grants: {run: "tools/edit.sh .mandately/people.yml", object: [cracks]}
  force: {run: "git push --no-verify origin {issue}", object: [cracks]}
  unasked: {run: "tools/pr.sh close {issue}", object: [cracks]}
  rerecord: {run: "tools/replay.sh again {issue}", object: [cracks], undo: true, cost: 0.30 USD}
heals:
  crack: {when: [finding_open, finding is cracks], then: escalate, why: work nobody moves, escalate: [doctor, owner]}
"""
GRANTS = ["action: heal reopen on cracks", "action: heal record on cracks", "action: heal deploy on cracks",
          "action: heal say on cracks", "action: heal secret on cracks", "action: heal grants on cracks",
          "action: heal force on cracks"]


def clinic(tmp_path, lines=tuple(GRANTS)):
    """test_doctor.py's team with COMMANDS as its heals.yml and `lines` as Medic's standing consent."""
    team(tmp_path, COMMANDS)
    d = tmp_path / ".mandately-default"
    if lines:
        (d / "people.yml").write_text((d / "people.yml").read_text() + f"consent:\n  {MEDIC.id}:\n"
                                      + "".join(f'    - "{ln}"\n' for ln in lines))
    from mandately.core import roles
    return policy.load(d), roles.load(d)


def acts(led) -> list[Row]:
    return list(led.rows(kind=doctor.KIND))


def test_a_granted_run_goes_to_the_stack_as_the_doctor_and_its_act_cites_the_grant_in_the_digest(tmp_path):
    pol, reg = clinic(tmp_path)
    led, board = ledger(), Clinic()
    issue(led, "WX-1")
    rid = went_on(pol, reg, led, board, "cracks", "WX-1")
    r = heal(pol, reg, led, board, 10, issue="WX-1", sort="upkeep", act="run reopen", says="its CI never started")
    assert not r.error and r.text == ("Asked Mandately's stack to run `tools/pr.sh reopen WX-1` as Doctor, under your "
                                      "grant `action: heal reopen on cracks`: its scheduler runs it within a minute.")
    [act] = acts(led)
    assert (act.state, act.closed, act.data["grant"], act.data["agent"], act.data["words"]) == (
        "asked", None, "action: heal reopen on cracks", MEDIC.id, ["tools/pr.sh", "reopen", "WX-1"])
    assert [t.data["grant"] for t in led.transitions(rid) if t.rule == doctor.RULE] == ["action: heal reopen on cracks"]
    ran = []
    queue.take_heals(led, lambda argv: (ran.append(argv), (0, "reopened"))[1], lambda: mins(11))
    assert ran == [[sys.executable, "-m", "mandately.core.doctor", "tools/pr.sh", "reopen", "WX-1"]]
    heals.settle(pol, led, mins(12))
    assert (led.get(act.id).state, led.get(act.id).data["exit"]) == ("ran", 0)
    _, text = notify.digest(pol, led, mins(24 * 60))
    assert text.splitlines()[-2:] == [
        "What the doctor did under its grants (1):",
        "- WX-1: ran `tools/pr.sh reopen WX-1`, under grant `action: heal reopen on cracks`: its CI never started."]
    heals.settle(pol, led, mins(24 * 60 + 5))                       # that digest's day: the act stays to be read
    assert led.get(act.id).closed is None
    heals.settle(pol, led, mins(48 * 60 + 5))                       # the day after: it was listed, so it closes
    assert led.get(act.id).closed is not None and list(led.rows(kind=doctor.KIND, open_only=True)) == []


def test_a_run_no_grant_names_is_refused_and_changes_nothing(tmp_path):
    pol, reg = clinic(tmp_path)
    led, board = ledger(), Clinic()
    issue(led, "WX-1")
    rid = went_on(pol, reg, led, board, "cracks", "WX-1")
    r = heal(pol, reg, led, board, 10, issue="WX-1", sort="upkeep", act="run unasked", says="close it")
    assert r.error and r.text == ("Refused, nothing changed: no grant names unasked on `cracks`: your standing consent "
                                  "in people.yml has no `action: heal unasked on cracks` line. Sort it `person`, or "
                                  "propose the grant.")
    r = heal(pol, reg, led, board, 10, issue="WX-1", sort="upkeep", act="run nothing", says="run it")
    assert r.error and "`nothing` is no command of heals.yml `commands`" in r.text
    assert acts(led) == [] and queue.heals_ran(led) == {} and led.marks(queue.HEAL) == {}
    assert [t for t in led.transitions(rid) if t.rule in (doctor.RULE, heals.SORTED)] == []


@pytest.mark.parametrize("command,refused", [
    ("deploy", "it acts in production, which stays a person's"),
    ("say", "`go` is a word only a person says"),
    ("secret", "`secret` names a secret, a credential or a grant, which stay a person's"),
    ("grants", "`.mandately/people.yml` names a secret, a credential or a grant"),
    ("force", "it would push past the guard that keeps the doctor's pushes to land branches"),
])
def test_each_never_item_is_refused_even_when_a_grant_names_it(tmp_path, command, refused):
    pol, reg = clinic(tmp_path)
    led, board = ledger(), Clinic()
    issue(led, "WX-1")
    went_on(pol, reg, led, board, "cracks", "WX-1")
    assert doctor.grant(command, "cracks", pol, MEDIC.id) == f"action: heal {command} on cracks"
    r = heal(pol, reg, led, board, 10, issue="WX-1", sort="upkeep", act=f"run {command}", says="it would help")
    assert r.error and r.text.startswith(f"Refused, nothing changed: {refused}"), r.text
    assert r.text.endswith("No grant gives that: sort it `person`, so a person does it.")
    assert acts(led) == [] and led.marks(queue.HEAL) == {}


def test_a_grant_names_its_exact_command_and_kind_or_the_rules_do_not_load(tmp_path):
    with pytest.raises(policy.PolicyError, match="is no action"):
        clinic(tmp_path, ["action: heal * on cracks"])


def test_a_paid_run_needs_a_cap_a_person_set_and_stays_within_it(tmp_path):
    pol, reg = clinic(tmp_path)
    led, board = ledger(), Clinic()
    for k in ("WX-1", "WX-2"):
        issue(led, k)
    went_on(pol, reg, led, board, "cracks", "WX-1")
    r = heal(pol, reg, led, board, 10, issue="WX-1", sort="upkeep", act="run record", says="its replay missed")
    assert r.error and r.text == ("Refused, nothing changed: it costs 0.30 USD a run, and no person set a cap for your "
                                  "runs: a `spend:` line of your standing consent in people.yml. Sort it `person`, so "
                                  "a person decides the spend.")
    pol, reg = clinic(tmp_path / "capped", [*GRANTS, "spend: 0.50 USD a month"])
    went_on(pol, reg, led, board, "cracks", "WX-2", 2)
    r = heal(pol, reg, led, board, 10, issue="WX-1", sort="upkeep", act="run record", says="its replay missed")
    assert not r.error and r.text.endswith("under your grant `action: heal record on cracks`, for 0.30 USD: its "
                                           "scheduler runs it within a minute.")
    assert acts(led)[0].data["cost"] == 0.3
    r = heal(pol, reg, led, board, 11, issue="WX-2", sort="upkeep", act="run record", says="its replay missed too")
    assert r.error and r.text.startswith("Refused, nothing changed: it costs 0.30 USD, and your runs spent 0.3 of the "
                                         "0.5 that `spend: 0.50 USD a month` allows.")
    assert len(acts(led)) == 1


# --- a heals.yml row's run: only a grant lets it run unasked, so it runs as the doctor, or asks -------------------------
class Ward(Asking, Clinic):
    """The clinic's board, with the watch's ask poster and the issues it files (test_own_findings.py's)."""


def ruled(tmp_path, command: str, lines=tuple(GRANTS), extra: str = ""):
    """The clinic, its `crack` row running `command` by rule on cracks, with `extra` added to its heals.yml."""
    team(tmp_path, COMMANDS.replace("then: escalate, why: work nobody moves, escalate: [doctor, owner]",
                                    f"then: run {command}, why: work nobody moves") + extra)
    d = tmp_path / ".mandately-default"
    (d / "people.yml").write_text((d / "people.yml").read_text() + f"consent:\n  {MEDIC.id}:\n"
                                  + "".join(f'    - "{ln}"\n' for ln in lines))
    from mandately.core import roles
    return policy.load(d), roles.load(d)


def by_rule(pol, reg, led, board, n: float):
    return reactions.run(board, pol, led, reg, mins(n), "wake", control_issue=CONTROL, post=board.post)


def test_a_rule_run_only_a_grant_allows_runs_as_the_doctor_with_its_key_and_writes_its_act(tmp_path):
    pol, reg = ruled(tmp_path, "reopen")
    assert ("reopen", "cracks") not in pol.heal_consents            # a grant is the doctor's, never the stack's
    led, board = ledger(), Ward()
    issue(led, "WX-1")
    rid = found(led, "cracks", "board:WX-1")
    by_rule(pol, reg, led, board, 1)
    assert board.filed == [] and board.asked == []
    [act] = acts(led)
    assert (act.data["agent"], act.data["grant"], act.data["rule"], act.data["says"], act.data["words"]) == (
        MEDIC.id, "action: heal reopen on cracks", "crack", "work nobody moves", ["tools/pr.sh", "reopen", "WX-1"])
    [said] = [t.reason for t in led.transitions(rid) if t.rule == doctor.RULE]
    assert said == ("heals.yml's crack asked the stack to run `tools/pr.sh reopen WX-1` as Doctor under its grant "
                    "`action: heal reopen on cracks`.")
    assert any("as Doctor, under its grant `action: heal reopen on cracks`: its scheduler runs it" in (t.reason or "")
               for t in led.transitions(rid))
    ran = Stack()
    ran.beat(led, 2)
    assert ran.ran == [doctor.argv(["tools/pr.sh", "reopen", "WX-1"])]
    heals.settle(pol, led, mins(3))
    assert led.get(act.id).state == "ran"


@pytest.mark.parametrize("command,why", [
    ("force", "it would push past the guard that keeps the doctor's pushes to land branches"),
    ("say", "`go` is a word only a person says"),
    ("secret", "`secret` names a secret, a credential or a grant"),
])
def test_a_rule_run_of_a_command_on_the_never_list_asks_a_person_and_never_runs_as_the_stack(tmp_path, command, why):
    pol, reg = ruled(tmp_path, command)
    led, board = ledger(), Ward()
    issue(led, "WX-1")
    found(led, "cracks", "board:WX-1")
    by_rule(pol, reg, led, board, 1)
    assert acts(led) == [] and led.marks(queue.HEAL) == {}
    [(ref, text, _)] = board.asked
    assert ref == "WX-100" and f"asks before it runs, as {why}" in text, text


def test_a_paid_rule_run_runs_as_the_doctor_only_within_the_cap_a_person_set(tmp_path):
    pol, reg = ruled(tmp_path, "record")
    led, board = ledger(), Ward()
    for k in ("WX-1", "WX-2"):
        issue(led, k)
    found(led, "cracks", "board:WX-1")
    by_rule(pol, reg, led, board, 1)
    assert acts(led) == [] and led.marks(queue.HEAL) == {}
    [(_, text, _)] = board.asked
    assert ("asks before it runs, as it costs 0.30 USD a run, and no person set a cap for Doctor's runs: a `spend:` "
            "line of Doctor's standing consent in people.yml") in text, text
    pol, reg = ruled(tmp_path / "capped", "record", [*GRANTS, "spend: 0.50 USD a month"])
    led, board = ledger(), Ward()
    for k in ("WX-1", "WX-2"):
        issue(led, k)
    found(led, "cracks", "board:WX-1")
    found(led, "cracks", "board:WX-2")
    by_rule(pol, reg, led, board, 1)
    [act] = acts(led)                                               # 0.30 of 0.50: the second would pass the cap
    assert (act.data["cost"], act.data["grant"]) == (0.3, "action: heal record on cracks")
    [(_, text, _)] = board.asked
    assert "as it costs 0.30 USD, and Doctor's runs spent 0.3 of the 0.5 that `spend: 0.50 USD a month` allows" in text


@pytest.mark.parametrize("extra", ["", "consents:\n  - {command: rerecord, object: cracks, why: agreed}\n"])
def test_a_paid_command_the_stack_would_run_unasked_asks_without_a_cap(tmp_path, extra):
    pol, reg = ruled(tmp_path, "rerecord", [], extra)
    led, board = ledger(), Ward()
    issue(led, "WX-1")
    found(led, "cracks", "board:WX-1")
    by_rule(pol, reg, led, board, 1)
    assert led.marks(queue.HEAL) == {} and acts(led) == []
    [(_, text, _)] = board.asked
    assert "asks before it runs, as it costs 0.30 USD a run, and no cap a person set covers it" in text, text


def test_its_command_runs_with_its_own_key_never_the_stacks_and_with_none_it_holds_none():
    stack = {"GITHUB_TOKEN": "stack", "GH_TOKEN": "stack", "MANDATELY_GITHUB_APP_KEY": "app", "PATH": "/bin",
             "MANDATELY_OWN_GITHUB_TOKEN": "own"}
    env = doctor.env(stack, "/hooks")
    assert {k: env.get(k) for k in (*doctor.STACK, doctor.PUSHES)} == dict.fromkeys((*doctor.STACK, doctor.PUSHES))
    assert (env["PATH"], env["GIT_CONFIG_KEY_0"], env["GIT_CONFIG_VALUE_0"]) == ("/bin", "core.hooksPath", "/hooks")
    env = doctor.env({**stack, doctor.KEY: "doctors"}, "/hooks")
    assert (env["GITHUB_TOKEN"], env["GH_TOKEN"], env[doctor.PUSHES], env.get(doctor.KEY)) == (
        "doctors", "doctors", "1", None)
    assert env.get("MANDATELY_GITHUB_APP_KEY") is None and env.get("MANDATELY_OWN_GITHUB_TOKEN") is None


def _git(*args, cwd) -> str:
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def test_with_no_key_the_doctor_pushes_nothing_and_with_one_it_pushes_land_branches_only(tmp_path, monkeypatch):
    remote, work = tmp_path / "remote.git", tmp_path / "work"
    _git("init", "-q", "--bare", str(remote), cwd=tmp_path)
    _git("init", "-q", "-b", "main", str(work), cwd=tmp_path)
    for k, v in (("user.name", "Medic"), ("user.email", "medic@wexby.example")):
        _git("config", k, v, cwd=work)
    (work / "a.txt").write_text("a\n")
    _git("add", "a.txt", cwd=work)
    _git("commit", "-q", "-m", "a", cwd=work)
    _git("remote", "add", "origin", str(remote), cwd=work)
    monkeypatch.chdir(work)
    monkeypatch.delenv(doctor.KEY, raising=False)
    assert doctor.main(["git", "push", "-q", "origin", "HEAD:refs/heads/land/wx-1"]) != 0
    assert _git("for-each-ref", cwd=remote) == ""
    monkeypatch.setenv(doctor.KEY, "doctors-key")
    assert doctor.main(["git", "push", "-q", "origin", "HEAD:refs/heads/main"]) != 0
    assert doctor.main(["git", "push", "-q", "origin", "HEAD:refs/heads/land/wx-1"]) == 0
    assert _git("for-each-ref", "--format=%(refname)", cwd=remote) == "refs/heads/land/wx-1"
