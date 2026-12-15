"""An agent's `rerun` on a change whose box check failed at its head runs the box check again once, as a `recheck` of
Mandately's own (core.tools `_box_again`, core.minter `again`'s mark), never the Integrator's failed jobs, which hold no
red there (STK-5824). From 2026-12-07 to 12-14 four box FAILs the builder read as a flake (a Stripe form, J29, and twice
J4's transport error) got `rerun`, the Integrator re-ran nothing, and each waited for a person or the Conductor to set
`recheck` by hand. Made-up rows: change wx/api#41 of WX-41, which asks for a box check."""
from __future__ import annotations

import json
import shutil

from mandately.core import integrator, minter, policy, tools
from mandately.core.ledger import Row, SQLiteLedger, Transition
from test_integrator_shipper import A, B, LANDER, PACKS, at

REF, ISSUE = "wx/api#41", "WX-41"


def rules(tmp_path) -> policy.PolicySet:
    d = tmp_path / ".mandately"
    shutil.copytree(PACKS / "default", d)
    (d / "people.yml").write_text("owner: [ann]\nroles:\n  release: [ann]\n  go: [ann]\n  ship: [ann]\n"
                                  "agents: [Integrator, Lander]\naliases:\n  multica-agent:a-land: Lander\n")
    return policy.load(d)


def change(led, sha: str) -> Row:
    """WX-41, which asks for a box check, and its open change at `sha`."""
    led.put(Row(f"board:{ISSUE}", "request", "built", at(0), at(0),
                data={"metadata": {"verify": "bash tools/testbox/standard-check.sh app"}}))
    row = Row(f"git:{REF}", "land", "opened", at(0), at(0), refs=[f"board:{ISSUE}"],
              data={"repo": "wx/api", "issue": ISSUE, "issue_from": "title", "head_sha": sha})
    led.put(row)
    return row


def verdict(led, pol, sha: str, passed: bool, minutes: float) -> minter.Want:
    """The box check the change asks for now at `sha`, and its verdict at `minutes`."""
    row = led.get(f"git:{REF}")
    want = minter.wanted(minter.at_row(row), led, pol)
    said = f"{minter.PASS} (exit 0)" if passed else f"{minter.FAIL} (exit 1)"
    led.record(Transition(row.id, at(minutes), row.state, "mandately", "bot", from_state=row.state,
                          event=f"box:{want.key}#verdict", verdict="record", rule="minter.verdict",
                          reason=f"{minter.VERIFIED}: {said} for wx/api@{sha[:12]}",
                          data={} if passed else {"lines": ["=== transport: chat.spec.ts:31",
                                                            "=== failed: chat.spec.ts:31"]}))
    return want


def rerun(pol, led, minutes: float):
    ctx = tools.Context(policy=pol, board=None, on=True, ledger=led, actor=LANDER, now=at(minutes))
    return next(t for t in tools.TOOLS if t.name == "rerun").run(ctx, {"issue": ISSUE})


def test_a_rerun_of_a_box_fail_runs_the_box_check_again_once_at_its_head_and_asks_the_integrator_nothing(tmp_path):
    pol, led = rules(tmp_path), SQLiteLedger()
    change(led, A)
    failed = verdict(led, pol, A, passed=False, minutes=30)
    r = rerun(pol, led, 40)
    assert not r.error and r.data["box"] == "again", r.text
    assert r.text.startswith(f"Asked: the box check of {REF} failed at {A[:7]}, so its test box runs it again once")
    assert led.marks(integrator.RERUN_ASK) == {}                    # no GitHub job is red to run again there
    assert json.loads(led.marks(minter.AGAIN)[minter.AGAIN + REF])["sha"] == A
    again = minter.wanted(minter.at_row(led.get(f"git:{REF}")), led, pol)
    assert again.recheck == "again:rerun" and again.key != failed.key and minter.verdict_for(again, led) is None
    assert minter.again(again, None, pol, led, at(41)) is None      # the Minter's own run after a fix is spent too
    (t,) = [t for t in led.transitions(f"git:{REF}") if t.rule == "minter.again"]
    assert t.event == f"box:{failed.key}#again" and t.actor == LANDER.id

    r = rerun(pol, led, 45)                                         # while it runs again: once a head
    assert r.error and "ran again once already, or runs again now" in r.text
    verdict(led, pol, A, passed=False, minutes=70)                  # it fails again: the change's to fix
    r = rerun(pol, led, 75)
    assert r.error and led.marks(integrator.RERUN_ASK) == {}


def test_a_new_head_gets_its_own_box_rerun_and_a_head_whose_box_passed_goes_to_the_integrator(tmp_path):
    pol, led = rules(tmp_path), SQLiteLedger()
    change(led, A)
    verdict(led, pol, A, passed=False, minutes=30)
    assert rerun(pol, led, 40).data["box"] == "again"
    change(led, B)                                                  # a new commit: its own check and its own re-run
    verdict(led, pol, B, passed=False, minutes=60)
    r = rerun(pol, led, 65)
    assert r.data["box"] == "again" and json.loads(led.marks(minter.AGAIN)[minter.AGAIN + REF])["sha"] == B
    verdict(led, pol, B, passed=True, minutes=90)                   # its box passed: a red there is a GitHub job's
    r = rerun(pol, led, 95)
    assert "box" not in r.data and r.data["rerun"] == 1
    assert json.loads(led.marks(integrator.RERUN_ASK)[integrator.RERUN_ASK + REF])["sha"] == B


def test_a_box_fail_beside_a_red_github_job_runs_both_again_and_later_calls_go_to_the_jobs(tmp_path):
    pol, led = rules(tmp_path), SQLiteLedger()
    change(led, A)
    verdict(led, pol, A, passed=False, minutes=30)
    led.set_mark(integrator.RED + REF, A)                           # its builder was told a required check is red
    r = rerun(pol, led, 40)
    assert not r.error and r.data["box"] == "again" and r.data["rerun"] == 1, r.text
    assert "and the Integrator runs the failed jobs of its red required checks there again (1 of 2" in r.text
    assert json.loads(led.marks(minter.AGAIN)[minter.AGAIN + REF])["sha"] == A
    assert json.loads(led.marks(integrator.RERUN_ASK)[integrator.RERUN_ASK + REF])["sha"] == A

    led.set_mark(integrator.RERUN_ASK + REF, None)                  # the Integrator took the ask, and it came back red
    led.set_mark(integrator.FRESH + REF, json.dumps({"sha": A, "how": "rerun", "runs": [7], "n": 1}))
    r = rerun(pol, led, 60)                                         # the box ran again once: the jobs alone
    assert not r.error and "box" not in r.data and r.data["rerun"] == 2, r.text
    assert json.loads(led.marks(integrator.RERUN_ASK)[integrator.RERUN_ASK + REF])["sha"] == A

    led.set_mark(integrator.RERUN_ASK + REF, None)
    led.set_mark(integrator.FRESH + REF, json.dumps({"sha": A, "how": "rerun", "runs": [7, 8], "n": 2}))
    r = rerun(pol, led, 80)                                         # both spent at this head
    assert r.error and led.marks(integrator.RERUN_ASK) == {}


def test_a_box_fail_beside_a_red_job_whose_reruns_are_spent_runs_the_box_alone(tmp_path):
    pol, led = rules(tmp_path), SQLiteLedger()
    change(led, A)
    verdict(led, pol, A, passed=False, minutes=30)
    led.set_mark(integrator.RED + REF, A)
    led.set_mark(integrator.FRESH + REF, json.dumps({"sha": A, "how": "rerun", "runs": [7, 8], "n": 2}))
    r = rerun(pol, led, 40)
    assert not r.error and r.data["box"] == "again" and "rerun" not in r.data, r.text
    assert led.marks(integrator.RERUN_ASK) == {}
