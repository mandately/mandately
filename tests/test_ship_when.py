"""ship.yml's rows read by the one evaluator (STK-3627, AGENTS.md rule 8): a `deploy.steps` row, a `smoke` check, a
`preflight.runs` row and a `candidate` row each name under `when` the facts of the deploys that read it (`rolled`,
`nothing`, `repo_<owner/name>`, `deploy_<file>`, each optionally `not`), and core.shipper reads them with
core.selection `decide`. A row's `repo` and `deploy` keys are the short way to write the last two, and the one word of
the first form, `when: rolled`, reads as `[rolled]` until `mand upgrade --apply` writes the list."""
from __future__ import annotations

import pytest

from mandately.core import policy, selection, shipper
from test_integrator_shipper import pol, with_ship  # noqa: F401

ROWS = """preflight:
  runs:
    - {{name: smoke, run: scripts/smoke.sh, limit_s: 30, wait_min: 5, {run}}}
deploy:
  steps:
    - {{job: deploy, step: Roll, is: success, {step0}}}
    - {{job: deploy, step: Roll, is: [skipped, absent], {step1}}}
    - {{job: alerts, is: success}}
smoke:
  - {{url: 'https://api.example.com/health', {smoke0}}}
  - {{workflow: live.yml, {smoke1}}}
candidate:
  - {{verify: bash check.sh, wait_min: 60, {cand0}}}
  - {{wait_min: 60, {cand1}}}
"""
OLD = ROWS.format(run="repo: wx/api, deploy: deploy.yml, when: rolled", step0="deploy: deploy.yml, when: rolled",
                  step1="when: nothing", smoke0="repo: wx/api, when: rolled", smoke1="deploy: deploy.yml",
                  cand0="deploy: app.yml", cand1="repo: wx/api")
NEW = ROWS.format(run="when: [repo_wx/api, deploy_deploy.yml, rolled]", step0="when: [deploy_deploy.yml, rolled]",
                  step1="when: [nothing]", smoke0="when: [repo_wx/api, rolled]", smoke1="when: [deploy_deploy.yml]",
                  cand0="when: [deploy_app.yml]", cand1="when: [repo_wx/api]")
UNKNOWN = selection.NOT_COMPARED


def test_the_first_form_and_the_keys_read_as_the_same_facts(with_ship):
    old, new = with_ship(OLD).ship, with_ship(NEW).ship
    assert old == new
    assert [r["when"] for r in new["steps"]] == [["deploy_deploy.yml", "rolled"], ["nothing"], []]
    assert new["runs"][0]["when"] == ["repo_wx/api", "deploy_deploy.yml", "rolled"]
    assert [c["when"] for c in new["candidate"]] == [["deploy_app.yml"], ["repo_wx/api"]]


@pytest.mark.parametrize("repo, flow, nothing, steps, smoke, runs", [
    ("wx/api", "deploy.yml", False, [0, 2], [0, 1], [0]),
    ("wx/api", "deploy.yml", True, [1, 2], [1], []),
    ("wx/web", "deploy.yml", False, [0, 2], [1], []),
    ("wx/api", "app.yml", False, [2], [0], []),
    ("wx/api", None, True, [1, 2], [], []),
    ("wx/api", "deploy.yml", UNKNOWN, [0, 1, 2], [0, 1], [0]),     # before the inputs are read: each row that could
    ("wx/web", "deploy.yml", UNKNOWN, [0, 1, 2], [1], []),        # hold, so a run no fact could read is never asked
])
def test_a_deploy_reads_each_row_whose_facts_all_hold(with_ship, repo, flow, nothing, steps, smoke, runs):
    s = with_ship(NEW).ship
    got = {k: [s[k].index(r) for r in shipper.read_rows(s[k], repo, flow, nothing)] for k in ("steps", "smoke", "runs")}
    assert got == {"steps": steps, "smoke": smoke, "runs": runs}


@pytest.mark.parametrize("repo, flow, row", [("wx/api", "app.yml", 0), ("wx/web", "app.yml", 0),
                                             ("wx/api", "deploy.yml", 1), ("wx/web", "deploy.yml", None)])
def test_a_deploys_release_candidate_is_the_first_row_whose_facts_hold(with_ship, repo, flow, row):
    rows = with_ship(NEW).ship["candidate"]
    got = shipper.first_row(rows, repo, flow)
    assert (None if got is None else rows.index(got)) == row


def test_a_fact_after_not_reads_the_deploys_it_does_not_hold_for(with_ship):
    s = with_ship("smoke:\n  - {url: 'https://x.example.com', when: [not deploy_app.yml, not nothing]}\n").ship
    assert [bool(shipper.read_rows(s["smoke"], "wx/api", flow, nothing)) for flow, nothing in
            (("deploy.yml", False), ("app.yml", False), ("deploy.yml", True), (None, False))] == [True, False, False, True]


@pytest.mark.parametrize("text, where", [
    ("smoke:\n  - {url: 'https://x.example.com', when: [colour_red]}\n", "smoke[0].when"),
    ("smoke:\n  - {url: 'https://x.example.com', when: [repo_]}\n", "smoke[0].when"),
    ("deploy:\n  steps:\n    - {job: deploy, is: success, when: [always]}\n", "deploy.steps[0].when"),
    ("preflight:\n  runs:\n    - {name: x, run: a, limit_s: 1, wait_min: 1, when: rolled, colour: red}\n",
     "preflight.runs[0]"),
])
def test_a_row_naming_no_fact_of_a_deploy_is_refused_naming_its_key(with_ship, text, where):
    with pytest.raises(policy.PolicyError) as e:
        with_ship(text)
    assert str(e.value).startswith(f"ship.yml: {where}")


@pytest.mark.parametrize("when", ["[rolled]", "[deploy_app.yml, nothing]", "rolled"])
def test_a_candidate_reads_no_rolled_or_nothing_as_it_is_read_before_the_deploys_inputs(with_ship, when):
    with pytest.raises(policy.PolicyError, match=r"candidate\[0\]\.when is a list of facts, such as \[deploy_deploy"):
        with_ship(f"candidate:\n  - {{wait_min: 60, when: {when}}}\n")
