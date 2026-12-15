"""Proof around a ship (STK-3458), end to end through `watch.run_once` with the stand-in board and forge of
test_integrator_shipper: each decision here is a row of ship.yml, which the Shipper only carries out.

Before the deploy: a plane whose row says `word: go` waits for its own `go`, which the `ship` that started the train
never gives, and its `note` is in the ask; a path under a plane's `unless` is not on it; with `preflight.in_flight:
wait` a run of the deploy workflow still in flight holds the dispatch, and `preflight.wait_min` ends the wait with one
ask. After it: the deploy's run must show each step `deploy.steps` names (read from the forge once the run has ended),
a job's first row that misses saying what the miss means: `failed` (the commit is live: roll back or forward), `not
live` (nothing to roll back: `ship` again) or `owed` (the train ships, and the job is run again as `deploy.owed` says,
then asked about once); a smoke check may read the answer's JSON (`{sha}` is the deployed commit) and take several
tries, one a pass; `deploy.recommend` names the reply an ask recommends after a failure, and a plane with `rollback:
never` takes `rollback` out of it. Each check is kept on the train's place with its result. The real case: the
operating team's train of 12 November 2026, whose whole proof was "The deploy ... succeeded" while two jobs of
its run were still to run (its own rows: tests/own/test_ship_own.py). No test touches the network."""
from __future__ import annotations

import json
import subprocess
import pytest

from mandately.adapters.base import NotStarted, WritesOff
from mandately.core import echo, engine, policy, shipper
from mandately.core.events import Event
from mandately.core.ledger import SQLiteLedger
from test_integrator_shipper import (ANN, APP_AND_WEB, A, B, M, N, P, Board, Forge, HubForge, ask_text, at,  # noqa: F401
                                     dispatched, hub, merged_c, pol, run, trains, with_ship)

RUN = "https://github.com/wx/api/actions/runs/77"
# A team's rows in small: the workflow's own rollback, the roll, a smoke step, and a job that may be owed.
STEPS = """deploy:
  within_min: 90
  recommend: rollforward
  steps:
    - {job: deploy, step: Rollback on smoke fail, is: [skipped, absent, success]}
    - {job: deploy, step: Rollback on smoke fail, is: [skipped, absent], miss: not live}
    - {job: deploy, step: Roll deploy on prod host, is: success, miss: not live}
    - {job: deploy, step: Smoke check, is: success}
    - {job: grafana, step: Grafana unreachable (owed), is: [skipped, absent], miss: owed}
    - {job: grafana, is: [success, failure, skipped, absent], miss: owed}
    - {job: grafana, is: [success, skipped, absent]}
  owed: {every_min: 60, tries: 2, within_min: 120}
"""
GREEN = {"Roll deploy on prod host": "success", "Smoke check": "success", "Rollback on smoke fail": "skipped"}


def job(name: str, conclusion: str | None, **steps) -> dict:
    return {"name": name, "conclusion": conclusion, "steps": [{"name": k, "conclusion": v} for k, v in steps.items()]}


class ProofForge(Forge):
    """A forge that also shows a deploy's run (`run`: its jobs and steps), the runs in flight (`flying`), and re-runs
    one job of a run (`reran`). With `values`, its deploy answers with the inputs it sent, as GitHub's does."""
    capabilities = Forge.capabilities | {"run_jobs", "in_flight", "rerun"}

    def __init__(self) -> None:
        super().__init__()
        self.run: dict | None = None
        self.read: list[tuple] = []
        self.flying: list[dict] = []
        self.reran: list[tuple] = []
        self.values: dict | None = None

    def deploy(self, repo, sha):
        got = super().deploy(repo, sha)
        return got if self.values is None else {**got, "inputs": sorted(self.values), "values": dict(self.values)}

    def shows(self, done: bool, *jobs: dict, attempt: int = 1) -> None:
        self.run = {"id": 77, "url": RUN, "done": done, "attempt": attempt, "jobs": list(jobs)}

    def run_jobs(self, repo, workflow, since, run=None, sha=None):
        self.read.append((repo, workflow, run))
        return json.loads(json.dumps(self.run)) if self.run else None

    def in_flight(self, repo, workflow):
        return list(self.flying)

    def rerun(self, repo, run, jobs):
        self.reran.append((repo, run, *jobs))
        self.run.update(done=False, attempt=self.run["attempt"] + 1)


def shipped_to(pol, forge, state: str = "success"):
    """WX-21 merged, a holder's `ship`, and the deploy back at minute 13 in `state`: the board and the ledger."""
    board, led = Board(), SQLiteLedger()
    forge.deployed(0, 0.5, P, began=0)                       # what ran before the train
    merged_c(forge)
    board.say(6, "ship")
    run(pol, led, board, forge, 10)
    forge.deployed(1, 13, M, state=state, began=11)
    return board, led


def spot(led) -> dict:
    [train] = trains(led)
    return train.data["repos"]["wx/api"]


# --- the deploy's run (the control plane's run_verdict, rolled, grafana_verdict, cd_left) ----------------------------
def test_a_deploy_has_shipped_only_once_its_run_ended_and_shows_each_step_the_rules_name(with_ship):
    pol = with_ship(STEPS)
    forge = ProofForge()
    forge.shows(False, job("deploy", "success", **GREEN))    # 12 November: `grafana` and `qdrant` were still to run
    board, led = shipped_to(pol, forge)
    run(pol, led, board, forge, 15)
    [train] = trains(led)
    assert train.state == "riding" and spot(led)["why"] == (
        "The deploy of wx/api at 1111111 succeeded; it has shipped once its run has ended as ship.yml asks.")
    assert forge.read == [("wx/api", "deploy.yml", None)]
    run(pol, led, board, forge, 16)
    assert trains(led)[0].state == "riding" and forge.read[-1] == ("wx/api", "deploy.yml", 77)      # its own run

    forge.shows(True, job("deploy", "success", **GREEN), job("grafana", "success"))
    run(pol, led, board, forge, 17)
    [train] = trains(led)
    assert (train.state, train.outcome, spot(led)["why"]) == (
        "shipped", "shipped", "The deploy of wx/api at 1111111 succeeded, and 5 step checks passed.")
    assert spot(led)["checks"] == [
        {"check": "deploy: conclusion", "result": "passed", "detail": "success"},
        {"check": "run: deploy / Rollback on smoke fail", "result": "passed", "detail": "skipped"},
        {"check": "run: deploy / Roll deploy on prod host", "result": "passed", "detail": "success"},
        {"check": "run: deploy / Smoke check", "result": "passed", "detail": "success"},
        {"check": "run: grafana / Grafana unreachable (owed)", "result": "passed", "detail": "not in the run"},
        {"check": "run: grafana", "result": "passed", "detail": "success"}]
    assert spot(led)["run"] == RUN and board.comments == [] and led.marks("live:") == {}
    assert ("Checks passed: deploy: conclusion; run: deploy / Rollback on smoke fail (did not run); run: deploy / Roll "
            "deploy on prod host; run: deploy / Smoke check; run: grafana / Grafana unreachable (owed) (did not run); "
            "run: grafana.") in shipper._proof(train, "wx/api", spot(led)["why"], led)    # STK-5871: a skip passed


def test_a_job_red_for_a_defect_fails_the_train_with_the_commit_live_and_recommends_what_the_rules_say(with_ship):
    pol = with_ship(STEPS)
    forge = ProofForge()
    forge.shows(True, job("deploy", "success", **GREEN),
                job("grafana", "failure", **{"Install alert rules": "failure", "Grafana unreachable (owed)": "skipped"}))
    board, led = shipped_to(pol, forge)
    run(pol, led, board, forge, 15)
    [train] = trains(led)
    assert (train.state, train.outcome) == ("failed", "failed")
    red = "`grafana` failed in `Install alert rules`; `grafana` concluded failure, not success, skipped or absent"
    assert spot(led)["why"] == f"The run of wx/api at 1111111 did not end as ship.yml asks: {red} ({RUN})."
    assert board.comments == [("WX-21", ask_text(
        "The run of wx/api did not end as your rules ask, after its deploy.",
        f"{red} ({RUN}). 1111111 is live. Nothing rolls back on its own. (ship.deploy.steps@{pol.version[:8]})",
        ["- `rollforward`: the deploy stays, and the fix ships with the next `ship` (recommended)",
         "- `rollback`: Mandately puts back 9999999, the deploy before it",
         "- `hold`: nothing more happens until someone says otherwise"],
        "nothing is rolled back; wx/api stays as the deploy left it."), ("ann",))]
    assert {"check": "run: grafana", "result": "failed", "detail": "failure"} in spot(led)["checks"]


@pytest.mark.parametrize("left", ["never rolled", "rolled back"])
def test_a_failed_deploy_whose_commit_is_not_live_asks_for_a_ship_again_and_offers_no_rollback(with_ship, left):
    pol = with_ship(STEPS)
    forge = ProofForge()
    if left == "never rolled":                              # CD's own gate before the roll said no
        steps = {"Path-smoke freshness gate": "failure", "Roll deploy on prod host": "skipped",
                 "Smoke check": "skipped", "Rollback on smoke fail": "skipped"}
        red = ("`deploy` failed in `Path-smoke freshness gate`; `deploy`'s step `Roll deploy on prod host` concluded "
               "skipped, not success; `deploy`'s step `Smoke check` concluded skipped, not success")
    else:                                                   # a smoke failed and the workflow rolled back itself
        steps = {"Roll deploy on prod host": "success", "Smoke check": "failure", "Rollback on smoke fail": "success"}
        red = ("`deploy` failed in `Smoke check`; `deploy`'s step `Rollback on smoke fail` concluded success, not "
               "skipped or absent; `deploy`'s step `Smoke check` concluded failure, not success")
    forge.shows(False, job("deploy", "failure", **steps))    # the run goes on; the failed job's steps are final
    board, led = shipped_to(pol, forge, state="failure")
    run(pol, led, board, forge, 15)
    [train] = trains(led)
    assert (train.state, train.outcome) == ("failed", "failed")
    what = f"The deploy of wx/api at 1111111 failed: {red} ({RUN})."
    assert spot(led)["why"] == what
    assert board.comments == [("WX-21", ask_text(
        "The deploy of wx/api at 1111111 failed, and that commit is not live.",
        f"The git connection reports it as `failure`: {red} ({RUN}). Nothing needs rolling back. "
        f"(ship.deploy.steps@{pol.version[:8]})",
        ["- `ship WX-21`: Mandately starts the deploy of wx/api again (recommended)",
         "- `hold`: nothing more is deployed until someone says otherwise"],
        "nothing more is deployed to wx/api; the merged changes wait."), ("ann",))]


def test_a_rollback_that_ran_and_failed_is_a_failure_with_rollback_still_offered(with_ship):
    pol = with_ship(STEPS)
    forge = ProofForge()
    forge.shows(True, job("deploy", "failure", **{"Roll deploy on prod host": "success", "Smoke check": "failure",
                                                  "Rollback on smoke fail": "failure"}))
    board, led = shipped_to(pol, forge, state="failure")
    run(pol, led, board, forge, 15)
    [(ref, text, who)] = board.comments
    assert text.startswith("ASK (ship): The deploy of wx/api at 1111111 failed.\nThe git connection reports it as "
                           "`failure`: `deploy` failed in `Smoke check` and `Rollback on smoke fail`; `deploy`'s step "
                           "`Rollback on smoke fail` concluded failure, not skipped, absent or success;")
    assert "- `rollforward`: the deploy stays, and the fix ships with the next `ship` (recommended)" in text
    assert "- `rollback`: Mandately puts back 9999999, the deploy before it\n" in text


def test_a_failed_deploy_whose_run_cannot_be_read_asks_as_it_did(with_ship):
    pol = with_ship("deploy:\n  steps:\n    - {job: deploy, step: Roll, is: success, miss: not live}\n")
    forge = ProofForge()                                     # no run to show
    board, led = shipped_to(pol, forge, state="failure")
    run(pol, led, board, forge, 15)
    assert spot(led)["why"] == "The deploy of wx/api at 1111111 failed."
    assert "- `rollback`: Mandately puts back 9999999, the deploy before it (recommended)" in board.comments[0][1]


def test_a_run_that_has_not_ended_in_time_fails_the_train(with_ship):
    pol = with_ship(STEPS.replace("within_min: 90", "within_min: 30", 1))
    forge = ProofForge()
    forge.shows(False, job("deploy", "success", **GREEN), job("grafana", None))
    board, led = shipped_to(pol, forge)
    run(pol, led, board, forge, 15)
    run(pol, led, board, forge, 44)
    assert trains(led)[0].state == "riding" and board.comments == []
    run(pol, led, board, forge, 46)
    assert trains(led)[0].state == "failed" and spot(led)["why"] == (
        f"The run of wx/api at 1111111 did not end as ship.yml asks: it had not ended after 30 minutes ({RUN}).")


def test_a_forge_that_shows_no_run_fails_the_step_checks_by_name(with_ship):
    pol = with_ship(STEPS)
    board, forge = Board(), Forge()                          # no `run_jobs`
    led = SQLiteLedger()
    merged_c(forge)
    board.say(6, "ship")
    run(pol, led, board, forge, 10)
    forge.deployed(1, 13, M, began=11)
    run(pol, led, board, forge, 15)
    run(pol, led, board, forge, 16)
    assert trains(led)[0].state == "failed" and spot(led)["why"] == (
        "The run of wx/api at 1111111 did not end as ship.yml asks: the git connection does not show a deploy's run.")


def test_a_run_that_ended_without_a_deploy_fails_the_train_at_once_and_a_deploy_after_all_is_still_linked(with_ship):
    pol = with_ship(STEPS)
    board, forge, led = Board(), ProofForge(), SQLiteLedger()
    merged_c(forge)
    board.say(6, "ship")
    run(pol, led, board, forge, 10)
    forge.shows(False, job("contract", None))
    run(pol, led, board, forge, 12)
    forge.shows(True, job("contract", "failure", **{"Run the contract tests": "failure"}), job("deploy", "skipped"))
    run(pol, led, board, forge, 14)
    assert trains(led)[0].state == "riding" and board.comments == []        # a deploy of it would come back now
    run(pol, led, board, forge, 15)
    red = ("`contract` failed in `Run the contract tests`; `deploy`'s step `Roll deploy on prod host` is absent, not "
           "success; `deploy`'s step `Smoke check` is absent, not success")
    [train] = trains(led)
    assert (train.state, spot(led)["why"]) == (
        "failed", f"The run of wx/api at 1111111 ended without a deploy: {red} ({RUN}).")
    assert board.comments == [("WX-21", ask_text(
        "The run of wx/api at 1111111 ended without a deploy.",
        f"{red} ({RUN}). 1111111 is not live, so nothing needs rolling back. (ship.deploy.steps@{pol.version[:8]})",
        ["- `ship WX-21`: Mandately starts the deploy of wx/api again (recommended)",
         "- `hold`: nothing more is deployed until someone says otherwise"],
        "nothing more is deployed to wx/api; the merged changes wait."), ("ann",))]
    run(pol, led, board, forge, 16)
    assert len(board.comments) == 1 and len(led.marks("deploy:")) == 1     # once, and the deploy may still come back

    forge.shows(True, job("contract", "success"), job("deploy", "success", **GREEN), attempt=2)    # run again by hand
    forge.deployed(1, 30, M, began=25)
    run(pol, led, board, forge, 32)
    run(pol, led, board, forge, 33)
    assert trains(led)[0].state == "shipped" and led.marks("deploy:") == {}


# --- an owed job (the control plane's owed_steps) ---------------------------------------------------------------------
def owed_train(with_ship):
    pol = with_ship(STEPS)
    forge = ProofForge()
    forge.shows(True, job("deploy", "success", **GREEN),
                job("grafana", "failure", **{"Grafana unreachable (owed)": "success"}))
    board, led = shipped_to(pol, forge)
    run(pol, led, board, forge, 15)
    return pol, forge, board, led


def test_an_owed_job_ships_the_train_and_is_run_again_until_it_passes(with_ship):
    pol, forge, board, led = owed_train(with_ship)
    [train] = trains(led)
    assert (train.state, train.outcome) == ("shipped", "shipped")
    assert spot(led)["why"] == (
        "The deploy of wx/api at 1111111 succeeded, and 3 step checks passed. Owed: `grafana`'s step `Grafana "
        "unreachable (owed)` concluded success, not skipped or absent; `grafana` concluded failure, not success, "
        f"skipped or absent ({RUN}). Mandately runs `grafana` again every 60 minutes, up to 2 times.")
    assert spot(led)["owed"] == ["grafana"] and board.comments == []
    assert {"check": "run: grafana / Grafana unreachable (owed)", "result": "owed", "detail": "success"} in \
        spot(led)["checks"]

    run(pol, led, board, forge, 74)
    assert forge.reran == []                                 # an hour from the first read, not before
    run(pol, led, board, forge, 76)
    assert forge.reran == [("wx/api", 77, "grafana")]
    run(pol, led, board, forge, 77)
    assert forge.reran == [("wx/api", 77, "grafana")]        # in flight: read, not run again
    forge.shows(True, job("deploy", "success", **GREEN), job("grafana", "success"), attempt=2)
    run(pol, led, board, forge, 78)
    [train] = trains(led)
    assert "owed" not in spot(led) and led.marks("owed:") == {} and board.comments == []
    assert [(t.rule, t.reason) for t in led.transitions(train.id)][-1] == (
        "shipper.owed", "The owed `grafana` of wx/api at 1111111 passed when it ran again (try 1).")
    assert {"check": "run: grafana", "result": "passed", "detail": "success (try 1)"} in spot(led)["checks"]


def test_an_owed_job_still_owed_after_its_tries_is_asked_about_once(with_ship):
    pol, forge, board, led = owed_train(with_ship)
    owes = job("grafana", "failure", **{"Grafana unreachable (owed)": "success"})
    for minute, attempt in ((76, 2), (140, 3)):
        run(pol, led, board, forge, minute)
        forge.shows(True, job("deploy", "success", **GREEN), owes, attempt=attempt)
        run(pol, led, board, forge, minute + 2)
    assert len(forge.reran) == 2 and led.marks("owed:") == {}
    assert board.comments == [("WX-21", ask_text(
        "`grafana` of wx/api is still owed after 2 tries.",
        "1111111 is live; only this job lags. `grafana`'s step `Grafana unreachable (owed)` concluded success, not "
        f"skipped or absent; `grafana` concluded failure, not success, skipped or absent ({RUN}). "
        f"(ship.deploy.owed@{pol.version[:8]})",
        ["- `rollforward`: the deploy stays, and the next deploy runs the job again (recommended)",
         "- `rollback`: Mandately puts back 9999999, the deploy before it",
         "- `hold`: nothing more happens until someone says otherwise"],
        "nothing is rolled back; wx/api stays as the deploy left it."), ("ann",))]
    run(pol, led, board, forge, 300)
    assert len(forge.reran) == 2 and len(board.comments) == 1


def test_an_owed_job_is_not_run_again_once_another_deploy_shipped_or_while_a_run_is_in_flight(with_ship):
    pol, forge, board, led = owed_train(with_ship)
    forge.flying = [{"id": 80, "url": "u80"}]
    run(pol, led, board, forge, 76)
    assert forge.reran == [] and led.marks("owed:") != {}    # never beside a deploy in flight
    forge.flying = []
    forge.deployed(2, 77, N, began=77)                       # a later deploy runs the job by state itself
    run(pol, led, board, forge, 79)
    [train] = trains(led)
    assert forge.reran == [] and led.marks("owed:") == {}
    assert [(t.rule, t.reason) for t in led.transitions(train.id)][-1] == (
        "shipper.owed", "The owed `grafana` of wx/api at 1111111 is not run again: a later deploy of wx/api succeeded, "
                        "and its own run does the job.")


def test_an_owed_job_red_for_a_defect_on_its_run_again_asks_once(with_ship):
    pol, forge, board, led = owed_train(with_ship)
    run(pol, led, board, forge, 76)
    forge.shows(True, job("deploy", "success", **GREEN), job("grafana", "failure"), attempt=2)
    run(pol, led, board, forge, 78)
    assert led.marks("owed:") == {} and len(board.comments) == 1
    assert board.comments[0][1].startswith(
        "ASK (ship): `grafana` of wx/api failed when it ran again.\n1111111 is live; only this job failed. `grafana` "
        "concluded failure, not success, skipped or absent")


# --- smoke: the answer's JSON, several tries (the control plane's sha_proof and LIVE_TRIES) ---------------------------
SMOKE = ("smoke:\n  - {url: 'https://api.example.com/health', status: 200, tries: 3, "
         "json: {status: healthy, git_sha: '{sha}'}}\n")


def test_a_smoke_check_reads_the_answers_json_and_passes_on_a_later_try(with_ship, monkeypatch):
    pol = with_ship(SMOKE)
    answers = [(200, json.dumps({"status": "healthy", "git_sha": P})),      # the roll has not reached it yet
               (503, ""), (200, json.dumps({"status": "healthy", "git_sha": M, "version": "1"}))]
    monkeypatch.setattr(shipper, "fetch", lambda url, timeout=None: answers.pop(0))
    forge = Forge()
    board, led = shipped_to(pol, forge)
    run(pol, led, board, forge, 15)
    assert trains(led)[0].state == "riding" and spot(led)["why"] == (
        "The deploy of wx/api at 1111111 succeeded; it has shipped once each smoke check has answered.")
    run(pol, led, board, forge, 16)
    assert trains(led)[0].state == "riding"
    run(pol, led, board, forge, 17)
    assert trains(led)[0].state == "shipped" and answers == []
    assert spot(led)["why"] == "The deploy of wx/api at 1111111 succeeded, and 1 smoke check passed."
    assert spot(led)["checks"][-1] == {
        "check": "smoke: https://api.example.com/health", "result": "passed",
        "detail": "200, status healthy, git_sha 1111111111111111111111111111111111111111 (try 3)"}


def test_a_smoke_check_red_on_every_try_fails_the_train(with_ship, monkeypatch):
    pol = with_ship(SMOKE + "deploy: {recommend: rollforward}\n")
    monkeypatch.setattr(shipper, "fetch", lambda url, timeout=None: (200, json.dumps({"status": "healthy",
                                                                                      "git_sha": P})))
    forge = Forge()
    board, led = shipped_to(pol, forge)
    for minute in (15, 16):
        run(pol, led, board, forge, minute)
        assert trains(led)[0].state == "riding" and board.comments == []
    run(pol, led, board, forge, 17)
    red = f"https://api.example.com/health answered git_sha `{P}`, not `{M}`, on each of 3 tries"
    assert trains(led)[0].state == "failed"
    assert spot(led)["why"] == f"The smoke check of wx/api at 1111111 failed: {red}."
    assert board.comments == [("WX-21", ask_text(
        "The smoke check of wx/api failed after its deploy.",
        f"{red}. Nothing rolls back on its own. (ship.smoke@{pol.version[:8]})",
        ["- `rollforward`: the deploy stays, and the fix ships with the next `ship` (recommended)",
         "- `rollback`: Mandately puts back 9999999, the deploy before it",
         "- `hold`: nothing more happens until someone says otherwise"],
        "nothing is rolled back; wx/api stays as the deploy left it."), ("ann",))]


def test_a_smoke_checks_timeout_is_its_rows_and_an_answer_that_is_no_json_is_red(with_ship, monkeypatch):
    pol = with_ship("smoke:\n  - {url: 'https://api.example.com/health', json: {status: healthy}, timeout: 20}\n")
    asked: list = []
    monkeypatch.setattr(shipper, "fetch", lambda url, timeout=None: asked.append(timeout) or (200, "<html>"))
    forge = Forge()
    board, led = shipped_to(pol, forge)
    run(pol, led, board, forge, 15)
    assert asked == [20] and spot(led)["why"] == (
        "The smoke check of wx/api at 1111111 failed: https://api.example.com/health answered no JSON object.")


# --- a deploy that rolls nothing on purpose (the control plane's alerts-only ship, STK-1554) -------------------------
# A deploy whose `services` input is `none` builds and rolls no image: its roll and its own smokes are skipped, the
# health endpoint keeps the commit that ran before, and a later job installs by state. The control plane judged such a
# run apart (its tools/shipper.py:2296-2310 alerts_verdict, and no live check, :1997 alerts_close). Rows `when: [rolled]`
# are read only for a deploy that rolled, and rows `when: [nothing]` only for one that rolled nothing.
NOTHING = """deploy:
  nothing: {input: services, is: none}
  owed: {every_min: 60, tries: 2, within_min: 120}
  steps:
    - {job: deploy, step: Roll deploy on prod host, is: success, miss: not live, when: [rolled]}
    - {job: deploy, step: Smoke check, is: success, when: [rolled]}
    - {job: deploy, step: Roll deploy on prod host, is: [skipped, absent], when: [nothing]}
    - {job: alerts, is: [success, failure, cancelled], when: [nothing]}
    - {job: alerts, is: [success, failure, skipped, absent], miss: owed}
    - {job: alerts, is: [success, skipped, absent]}
smoke:
  - {url: 'https://api.example.com/health', json: {git_sha: '{sha}'}, when: [rolled]}
"""
ROLLED_NONE = {"Build + push images": "skipped", "Roll deploy on prod host": "skipped", "Smoke check": "skipped"}


def test_a_deploy_that_rolls_nothing_reads_only_its_own_rows_and_no_smoke_check_and_ships(with_ship, monkeypatch):
    pol = with_ship(NOTHING)
    monkeypatch.setattr(shipper, "fetch", lambda url, timeout=None: pytest.fail(f"{url} was read"))
    forge = ProofForge()
    forge.values = {"services": "none"}
    forge.shows(False, job("deploy", "success", **ROLLED_NONE), job("alerts", None))
    board, led = shipped_to(pol, forge)
    held = json.loads(next(iter(led.marks("deploy:").values())))
    assert held["nothing"] is True and held["inputs"] == ["services"]
    run(pol, led, board, forge, 15)
    [live] = [json.loads(m) for m in led.marks("live:").values()]
    assert live["nothing"] is True and spot(led)["why"] == (
        "The deploy of wx/api at 1111111 succeeded and rolled nothing, as its `services` input said; it has shipped "
        "once its run has ended as ship.yml asks.")
    forge.shows(True, job("deploy", "success", **ROLLED_NONE), job("alerts", "success"))
    run(pol, led, board, forge, 16)
    [train] = trains(led)
    assert (train.state, spot(led)["why"]) == ("shipped", "The deploy of wx/api at 1111111 succeeded and rolled "
                                                          "nothing, as its `services` input said, and 2 step checks passed.")
    assert spot(led)["checks"] == [
        {"check": "deploy: conclusion", "result": "passed", "detail": "success"},
        {"check": "run: deploy / Roll deploy on prod host", "result": "passed", "detail": "skipped"},
        {"check": "run: alerts", "result": "passed", "detail": "success"}]
    assert board.comments == []


def test_a_deploy_that_rolls_nothing_fails_by_its_own_row_when_the_later_job_installed_nothing(with_ship):
    pol = with_ship(NOTHING)
    forge = ProofForge()
    forge.values = {"services": "none"}
    forge.shows(True, job("deploy", "success", **ROLLED_NONE), job("alerts", "skipped"))
    board, led = shipped_to(pol, forge)
    run(pol, led, board, forge, 15)
    [train] = trains(led)
    red = "`alerts` concluded skipped, not success, failure or cancelled"
    assert (train.state, spot(led)["why"]) == (
        "failed", f"The run of wx/api at 1111111 did not end as ship.yml asks: {red} ({RUN}).")
    assert board.comments[0][1].startswith("ASK (ship): The run of wx/api did not end as your rules ask, after its "
                                           f"deploy.\n{red} ({RUN}).")


def test_an_owed_job_of_a_deploy_that_rolls_nothing_is_judged_again_by_its_own_rows(with_ship):
    pol = with_ship(NOTHING)
    forge = ProofForge()
    forge.values = {"services": "none"}
    forge.shows(True, job("deploy", "success", **ROLLED_NONE), job("alerts", "cancelled"))
    board, led = shipped_to(pol, forge)
    run(pol, led, board, forge, 15)
    [owed] = [json.loads(m) for m in led.marks("owed:").values()]
    assert trains(led)[0].state == "shipped" and owed["nothing"] is True
    run(pol, led, board, forge, 76)
    assert forge.reran == [("wx/api", 77, "alerts")]
    forge.shows(True, job("deploy", "success", **ROLLED_NONE), job("alerts", "skipped"), attempt=2)
    run(pol, led, board, forge, 78)
    assert board.comments[0][1].startswith(
        "ASK (ship): `alerts` of wx/api failed when it ran again.\n1111111 is live; only this job failed. `alerts` "
        "concluded skipped, not success, failure or cancelled")


@pytest.mark.parametrize("values", [{"services": "api"}, None])
def test_a_deploy_that_rolled_is_judged_as_before_beside_the_rows_for_one_that_rolls_nothing(with_ship, monkeypatch,
                                                                                            values):
    pol = with_ship(NOTHING)
    monkeypatch.setattr(shipper, "fetch", lambda url, timeout=None: (200, json.dumps({"git_sha": M})))
    forge = ProofForge()
    forge.values = values                                   # None: a forge whose deploy answers with no values
    forge.shows(True, job("deploy", "success", **GREEN), job("alerts", "success"))
    board, led = shipped_to(pol, forge)
    assert "nothing" not in json.loads(next(iter(led.marks("deploy:").values())))
    run(pol, led, board, forge, 15)
    [train] = trains(led)
    assert (train.state, spot(led)["why"]) == (
        "shipped", "The deploy of wx/api at 1111111 succeeded, and 1 smoke check and 3 step checks passed.")
    assert spot(led)["checks"] == [
        {"check": "deploy: conclusion", "result": "passed", "detail": "success"},
        {"check": "smoke: https://api.example.com/health", "result": "passed", "detail": f"200, git_sha {M}"},
        {"check": "run: deploy / Roll deploy on prod host", "result": "passed", "detail": "success"},
        {"check": "run: deploy / Smoke check", "result": "passed", "detail": "success"},
        {"check": "run: alerts", "result": "passed", "detail": "success"}]


def test_a_deploy_that_rolls_nothing_is_kept_as_a_flag_and_no_inputs_value_is_recorded(with_ship):
    """GitHub's deploy answers with the values it sent. The Shipper reads the one ship.yml `deploy.nothing` names and
    keeps only whether the deploy rolls nothing: what is recorded names inputs, never their values."""
    pol = with_ship("deploy:\n  nothing: {input: services, is: images-none, deploy: deploy.yml}\n")
    fake, gh = hub(flows={"wx/api": [{"workflow": "deploy.yml", "inputs": {"services": "images-none",
                                                                           "sha": "{sha}"}}]})
    board, forge, led = Board(), HubForge(gh), SQLiteLedger()
    merged_c(forge)
    board.say(6, "ship")
    run(pol, led, board, forge, 10)
    assert dispatched(fake) == [("deploy.yml", {"ref": "main", "inputs": {"services": "images-none", "sha": M}})]
    held = json.loads(next(iter(led.marks("deploy:").values())))
    assert held["nothing"] is True and held["inputs"] == ["services", "sha"] and "images-none" not in json.dumps(held)
    forge.came_back(1, 13, M, "production")
    run(pol, led, board, forge, 15)
    assert spot(led)["why"] == (
        "The deploy of wx/api at 1111111 succeeded and rolled nothing, as its `services` input said.")
    kept = json.dumps([[r.data for r in led.rows()], [t.reason for t in led.transitions()]], default=str)
    assert "images-none" not in kept and '"inputs": ["services", "sha"]' in kept


# --- before the deploy: a run in flight (the control plane's in_flight, Wait and WAIT_MAX_MIN) ------------------------
def test_a_run_in_flight_holds_the_dispatch_until_it_ends(with_ship):
    pol = with_ship("preflight: {in_flight: wait, wait_min: 120}\n")
    board, forge, led = Board(), ProofForge(), SQLiteLedger()
    merged_c(forge)
    forge.flying = [{"id": 70, "url": "https://github.com/wx/api/actions/runs/70"}]
    board.say(6, "ship")
    run(pol, led, board, forge, 10)
    run(pol, led, board, forge, 11)
    [train] = trains(led)
    assert forge.deploys == [] and train.state == "riding" and board.comments == []
    assert spot(led)["why"] == ("The deploy of wx/api waits: a run of its deploy workflow is still in flight "
                                "(https://github.com/wx/api/actions/runs/70).")
    assert [t.rule for t in led.transitions(train.id)] == ["shipper.train", "shipper.in_flight"]      # said once
    forge.flying = []
    run(pol, led, board, forge, 40)
    assert forge.deploys == ["wx/api"] and trains(led)[0].state == "riding"
    assert spot(led)["checks"] == [{"check": "preflight: in flight", "result": "passed",
                                    "detail": "no run of its deploy workflow in flight, after 30 minutes"}]


def test_a_run_still_in_flight_after_the_wait_stops_the_train_and_asks_once(with_ship):
    pol = with_ship("preflight: {in_flight: wait, wait_min: 120}\n")
    board, forge, led = Board(), ProofForge(), SQLiteLedger()
    merged_c(forge)
    forge.flying = [{"id": 70, "url": "u70"}]
    board.say(6, "ship")
    run(pol, led, board, forge, 10)
    run(pol, led, board, forge, 129)
    assert board.comments == [] and trains(led)[0].state == "riding"
    run(pol, led, board, forge, 131)
    [train] = trains(led)
    what = "The deploy of wx/api did not start: a run of its deploy workflow was still in flight after 120 minutes."
    assert (train.state, train.outcome, spot(led)["why"]) == ("stopped", "stopped", what)
    assert board.comments == [("WX-21", ask_text(
        what, f"Mandately starts no deploy while a run of the same workflow is in flight (u70). "
              f"(ship.preflight.in_flight@{pol.version[:8]})",
        ["- `ship WX-21`: Mandately starts the deploy of wx/api once no run is in flight (recommended)",
         "- `hold`: nothing is deployed until someone says otherwise"],
        "nothing is deployed to wx/api; the merged changes wait."), ("ann",))]
    forge.flying = []
    run(pol, led, board, forge, 135)
    assert forge.deploys == [] and len(board.comments) == 1 and led.marks("ship:") == {}     # the word ran out


def test_a_wait_for_a_run_in_flight_ends_when_that_run_shipped_the_changes_itself(with_ship):
    pol = with_ship("preflight: {in_flight: wait, wait_min: 120}\n")
    board, forge, led = Board(), ProofForge(), SQLiteLedger()
    merged_c(forge)
    forge.flying = [{"id": 70, "url": "u70"}]
    board.say(6, "ship")
    run(pol, led, board, forge, 10)
    assert trains(led)[0].state == "riding"
    forge.flying = []
    forge.deployed(5, 12, M, began=7)                        # the run in flight was a deploy of the same commit
    run(pol, led, board, forge, 14)
    run(pol, led, board, forge, 15)
    [train] = trains(led)
    assert forge.deploys == [] and (train.state, train.outcome) == ("stopped", "stopped") and train.closed is not None
    assert spot(led)["why"] == ("Another deploy shipped wx/api's changes while it waited for a run in flight, so this "
                                "train starts nothing there.")
    assert led.marks("ship:") == {} and board.comments == []


def test_without_the_row_or_on_a_forge_that_shows_no_runs_nothing_waits(with_ship, pol):
    for rules, forge in ((pol, ProofForge()), (with_ship("preflight: {in_flight: wait}\n"), Forge())):
        board, led = Board(), SQLiteLedger()
        merged_c(forge)
        if isinstance(forge, ProofForge):
            forge.flying = [{"id": 70, "url": "u70"}]
        board.say(6, "ship")
        run(rules, led, board, forge, 10)
        assert forge.deploys == ["wx/api"]


# --- before the deploy: a run on the team's machine (the control plane's stale path smoke refresh) ------------------
# The control plane refreshed a stale path smoke itself right before a dispatch, after checking again that no run was
# in flight (its tools/shipper.py:2896-2920 preflight), and not for a range that rolled nothing (:2866-2872). The watch
# reaches neither the team's stack nor its cloud, so the Shipper asks by a ledger mark, the team's machine runs the
# row's command (`mand preflight`, a job of its schedule) and writes the answer on the mark, and the Shipper reads it.
RUNS = ("preflight:\n  runs:\n    - {name: path-smoke, run: 'bash scripts/smoke.sh', limit_s: 1500, wait_min: 40, "
        "usd: 0.25}\n")
WAITS = "The deploy of wx/api waits for its preflight `path-smoke` (up to 1500 seconds, about $0.25)."


def answer(led, code, said: str = "") -> None:
    """Write the answer on the one request mark, as `mand preflight` does on the team's machine."""
    [(ref, raw)] = led.marks("preflight:").items()
    led.set_mark(ref, json.dumps({**json.loads(raw), "started": at(11).isoformat(), "finished": at(11.5).isoformat(),
                                  "exit": code, "said": said}))


def asked_to_run(pol, forge=None):
    board, led = Board(), SQLiteLedger()
    forge = forge or Forge()
    merged_c(forge)
    board.say(6, "ship")
    run(pol, led, board, forge, 10)
    return board, forge, led


def test_a_deploy_waits_for_its_preflight_run_and_starts_once_the_teams_machine_says_it_passed(with_ship):
    pol = with_ship(RUNS)
    board, forge, led = asked_to_run(pol)
    assert forge.deploys == [] and spot(led)["why"] == WAITS and spot(led)["state"] == "riding"
    assert {k: json.loads(v) for k, v in led.marks("preflight:").items()} == {"preflight:path-smoke:wx/api:b:6": {
        "name": "path-smoke", "repo": "wx/api", "unit": "wx/api", "sha": M, "workflow": None,
        "asked": at(10).isoformat(), "word": "b:6"}}
    run(pol, led, board, forge, 11)
    assert forge.deploys == [] and len(led.marks("preflight:")) == 1        # read again, not asked again
    answer(led, 0, "path smoke stale: 30.1h old\npath smoke refreshed (about $0.25): green=true pass=8")
    run(pol, led, board, forge, 12)
    assert forge.deploys == ["wx/api"] and led.marks("preflight:") == {} and board.comments == []
    assert {"check": "preflight: path-smoke", "result": "passed",
            "detail": "path smoke refreshed (about $0.25): green=true pass=8"} in spot(led)["checks"]
    run(pol, led, board, forge, 13)
    assert forge.deploys == ["wx/api"] and led.marks("preflight:") == {}    # one run for one word, never two


def test_a_preflight_run_that_failed_fails_the_place_and_asks_once_with_its_last_lines(with_ship):
    pol = with_ship(RUNS)
    board, forge, led = asked_to_run(pol)
    answer(led, 1, "path smoke stale: 30.1h old\nthe path smoke did not come back green (exit 1)")
    run(pol, led, board, forge, 12)
    [train] = trains(led)
    what = "The deploy of wx/api did not start: its preflight `path-smoke` failed."
    assert forge.deploys == [] and led.marks("preflight:") == {} and (train.state, spot(led)["why"]) == ("failed", what)
    assert {"check": "preflight: path-smoke", "result": "failed", "detail": "exit 1"} in spot(led)["checks"]
    assert board.comments == [("WX-21", ask_text(
        what, "path smoke stale: 30.1h old; the path smoke did not come back green (exit 1). "
              f"(ship.preflight.runs@{pol.version[:8]})",
        ["- `ship WX-21`: Mandately runs the preflight again and starts the deploy of wx/api once it passes "
         "(recommended)", "- `hold`: nothing is deployed until someone says otherwise"],
        "nothing is deployed to wx/api; the merged changes wait."), ("ann",))]
    run(pol, led, board, forge, 13)
    assert len(board.comments) == 1 and led.marks("ship:") == {} and forge.deploys == []


def test_a_preflight_run_with_no_answer_stops_the_place_after_its_wait_and_is_never_asked_twice(with_ship):
    pol = with_ship(RUNS)
    board, forge, led = asked_to_run(pol)
    [ref] = led.marks("preflight:")
    led.set_mark(ref, None)                                  # lost on the way: the word does not ask a second time
    run(pol, led, board, forge, 20)
    run(pol, led, board, forge, 49)
    assert led.marks("preflight:") == {} and board.comments == [] and trains(led)[0].state == "riding"
    run(pol, led, board, forge, 51)
    [train] = trains(led)
    what = "The deploy of wx/api did not start: its preflight `path-smoke` had no answer after 40 minutes."
    assert forge.deploys == [] and (train.state, spot(led)["why"]) == ("stopped", what)
    assert {"check": "preflight: path-smoke", "result": "failed", "detail": "no answer after 40 minutes"} in \
        spot(led)["checks"]
    assert board.comments == [("WX-21", ask_text(
        what, "The team's machine runs it, as its schedule's `mand preflight` job, and writes the answer on the "
              f"ledger. None came. (ship.preflight.runs@{pol.version[:8]})",
        ["- `ship WX-21`: Mandately runs the preflight again and starts the deploy of wx/api once it passes "
         "(recommended)", "- `hold`: nothing is deployed until someone says otherwise"],
        "nothing is deployed to wx/api; the merged changes wait."), ("ann",))]
    run(pol, led, board, forge, 52)
    assert len(board.comments) == 1 and led.marks("preflight:") == {} and led.marks("ship:") == {}


class Inputs(ProofForge):
    """A forge that also gives the inputs its deploy would send, before it starts (`inputs`), as GitHub's does."""
    capabilities = ProofForge.capabilities | {"inputs"}

    def inputs(self, repo, sha):
        return dict(self.values or {})


@pytest.mark.parametrize("services, asked", [("none", False), ("api", True)])
def test_a_preflight_run_for_a_deploy_that_rolls_is_not_asked_for_one_that_rolls_nothing(with_ship, services, asked):
    pol = with_ship("deploy:\n  nothing: {input: services, is: none}\n" + RUNS.replace("usd: 0.25}", "usd: 0.25, "
                                                                                           "when: [rolled]}"))
    forge = Inputs()
    forge.values = {"services": services}
    board, forge, led = asked_to_run(pol, forge)
    assert (len(led.marks("preflight:")), forge.deploys) == ((1, []) if asked else (0, ["wx/api"]))
    if not asked:
        assert json.loads(next(iter(led.marks("deploy:").values())))["nothing"] is True


def test_an_input_that_has_no_value_before_the_preflight_stops_the_deploy_as_a_dispatch_does(with_ship):
    pol = with_ship("deploy:\n  nothing: {input: services, is: none}\n" + RUNS)

    class Broken(Inputs):
        def inputs(self, repo, sha):
            raise ValueError("the input `services` of deploy.yml has no value: `sh s.sh` exited 1")
    board, forge, led = asked_to_run(pol, Broken())
    text = "wx/api was not deployed: the input `services` of deploy.yml has no value: `sh s.sh` exited 1."
    assert forge.deploys == [] and led.marks("preflight:") == {} and board.comments == [("WX-21", text, ())]
    assert (trains(led)[0].state, spot(led)["why"]) == ("stopped", text)


def test_a_preflight_wait_ends_when_another_deploy_shipped_the_changes(with_ship):
    pol = with_ship(RUNS)
    board, forge, led = asked_to_run(pol)
    forge.deployed(5, 12, M, began=7)                        # a deploy of the same commit, started by hand
    run(pol, led, board, forge, 14)
    [train] = trains(led)
    assert forge.deploys == [] and (train.state, train.outcome) == ("stopped", "stopped")
    assert spot(led)["why"] == ("Another deploy shipped wx/api's changes while its preflight waited for its answer, so "
                                "this train starts nothing there.")
    assert led.marks("preflight:") == {} and led.marks("ship:") == {} and board.comments == []


# --- planes: a word of its own, `unless`, and no rollback (the control plane's blocking_rules and STK-563) ------------
PLANES = ("planes:\n  migrations: {paths: ['migrations/*'], unless: ['migrations/README.md'], needs: owner, word: go,"
          " rollback: never,\n               note: 'Check that last night''s backup verified.'}\n"
          "  images: {paths: [Dockerfile]}\n")


def test_a_plane_with_a_word_of_its_own_is_not_passed_by_the_ship_that_started_the_train(with_ship):
    pol = with_ship(PLANES)
    board, forge, led = Board(), Forge(), SQLiteLedger()
    forge.pr(21, 1, B, issue="WX-21")
    forge.landed(21, 5, M, "WX-21", paths=("migrations/001.sql", "Dockerfile"))
    board.say(6, "ship")                                    # ann is the owner: her `ship` is not the plane's `go`
    run(pol, led, board, forge, 10)
    assert forge.deploys == [] and trains(led)[0].state == "stopped"
    assert board.comments == [("WX-21", ask_text(
        "The deploy of wx/api waits for the owner's `go` on its migrations plane.",
        "Changes on the migrations plane ship once the owner says `go` after they merged. Check that last night's "
        f"backup verified. (ship.planes.migrations.needs@{pol.version[:8]})",
        ["- `go WX-21`: the deploy of wx/api starts on the next pass (recommended)",
         "- `hold`: nothing is deployed until someone says otherwise"],
        "nothing is deployed to wx/api; the merged changes wait.", "go"), ("ann",))]
    board.say(12, "go")
    run(pol, led, board, forge, 15)
    assert forge.deploys == ["wx/api"]
    assert spot(led)["checks"] == [
        {"check": "plane: images", "result": "passed", "detail": "needs no word"},
        {"check": "plane: migrations", "result": "passed", "detail": "ann's `go`"}]


def test_a_path_under_a_planes_unless_is_not_on_it(with_ship):
    pol = with_ship(PLANES)
    board, forge, led = Board(), Forge(), SQLiteLedger()
    forge.pr(21, 1, B, issue="WX-21")
    forge.landed(21, 5, M, "WX-21", paths=("migrations/README.md",))
    board.say(6, "ship")
    run(pol, led, board, forge, 10)
    assert forge.deploys == ["wx/api"] and shipper.planes(led.get("git:wx/api#21"), pol) == []


def test_a_failed_deploy_that_carried_a_plane_never_rolled_back_offers_no_rollback(with_ship):
    pol = with_ship(PLANES)
    board, forge, led = Board(), Forge(), SQLiteLedger()
    forge.deployed(0, 0.5, P, began=0)
    forge.pr(21, 1, B, issue="WX-21")
    forge.landed(21, 5, M, "WX-21", paths=("migrations/001.sql",))
    board.say(6, "ship")
    run(pol, led, board, forge, 10)
    board.say(12, "go")
    run(pol, led, board, forge, 15)
    forge.deployed(1, 18, M, state="failure", began=16)
    run(pol, led, board, forge, 20)
    assert board.comments[-1] == ("WX-21", ask_text(
        "The deploy of wx/api at 1111111 failed.",
        "The git connection reports it as `failure`. A deploy that carried the migrations plane is never rolled back. "
        f"(ship.planes.migrations.rollback@{pol.version[:8]})",
        ["- `rollforward`: the deploy stays, and the fix ships with the next `ship` (recommended)",
         "- `hold`: nothing more happens until someone says otherwise"],
        "nothing is rolled back; wx/api stays as the deploy left it."), ("ann",))
    assert spot(led)["planes"] == ["migrations"]
    board.say(21, "rollback")                               # said anyway: the row decides, whoever says the word
    run(pol, led, board, forge, 22)
    run(pol, led, board, forge, 23)
    [train] = trains(led)
    assert train.data["rollback"]["wx/api"]["state"] == "never" and board.comments[-1] == (
        "WX-21", "wx/api is not rolled back: its deploy carried the migrations plane, which your rules never roll "
                 "back. Say `rollforward`: the fix ships with the next `ship`.", ())
    assert led.marks("back:") == {}


def pushed(forge, minutes: float, sha: str, *paths: str) -> Event:
    """A person's direct push to wx/api's main at `minutes` as commit `sha`, naming no issue; main is at `sha`."""
    forge.head = sha
    e = Event("git", "push.main", at(minutes), f"wx/api@{sha}", ANN,
              {"repo": "wx/api", "sha": sha, "paths": list(paths), "pushed_by": "ann"}, id=f"g:push:{sha}")
    forge.said.append(e)
    return e


def test_a_direct_push_keeps_its_paths_on_its_row_in_the_same_write_that_records_it(pol):
    """Every direct push since 2026-11-13 reached the ledger with no paths, and a row with none is on every plane
    (`planes`): STK-4860's train asked the owner's `go` on wx/api's migrations plane for a push that touched docs."""
    led = SQLiteLedger()
    engine.apply(Event("git", "push.main", at(1), "wx/api@" + N, ANN,
                       {"repo": "wx/api", "sha": N, "paths": ["docs/a.md", "docs/a.md", "migrations/002.sql"],
                        "pushed_by": "ann"}, id="g:push"), pol, led)
    assert led.get("git:wx/api@" + N).data["paths"] == ["docs/a.md", "migrations/002.sql"]


def test_a_direct_push_is_only_on_the_planes_its_paths_are_on_and_the_go_it_asks_for_parses(with_ship):
    """A train that carries a direct push asks for the plane its paths are on, not every plane, and the reply it offers
    is one `go` takes: `go` names issues alone (core.commands), so a push no issue names is carried by the `go` said on
    the train's issue (STK-4860's ask offered `go` with the push's repository and commit, which no parser reads)."""
    pol = with_ship(PLANES)
    board, forge, led = Board(), Forge(), SQLiteLedger()
    forge.pr(21, 1, B, issue="WX-21")
    forge.landed(21, 5, M, "WX-21", paths=("Dockerfile",))
    pushed(forge, 5.5, N, "migrations/002.sql")
    board.say(6, "ship all")                                # a push no issue names ships on `ship all`
    run(pol, led, board, forge, 10)
    assert shipper.planes(led.get("git:wx/api@" + N), pol) == ["migrations"]
    assert shipper.planes(led.get("git:wx/api#21"), pol) == ["images"]
    assert forge.deploys == []
    (ask,) = [c[1] for c in asked(board) if c[0] == "WX-21"]
    assert "The deploy of wx/api waits for the owner's `go` on its migrations plane." in ask
    assert "- `go`: the deploy of wx/api starts on the next pass (recommended)" in ask and "wx/api@" not in ask
    board.say(12, "go")
    run(pol, led, board, forge, 15)
    assert forge.deploys == ["wx/api"]
    assert spot(led)["checks"] == [
        {"check": "plane: images", "result": "passed", "detail": "needs no word"},
        {"check": "plane: migrations", "result": "passed", "detail": "ann's `go`"}]


def asked(board) -> list:
    """The board's comments but the echoes of a word said on one issue for another (core.echo, STK-3235)."""
    return [c for c in board.comments if not echo.LINE.match(c[1].split("\n", 1)[0])]


def echoed(board) -> list[str]:
    """The issues the watch echoed a word on."""
    return [c[0] for c in board.comments if echo.LINE.match(c[1].split("\n", 1)[0])]


def test_a_plane_that_names_its_deploy_workflow_is_carried_only_while_that_workflow_owes_the_change(with_ship):
    """The operating team's ledger on 13 November 2026: a change whose migration its api deploy had shipped the day
    before, and a docs push with no paths on record, were both still owed to the app's deploy alone. Each would have
    asked for the migrations plane's `go` again, for a migration that was live."""
    pol = with_ship("planes:\n  migrations: {paths: ['migrations/*'], needs: owner, word: go, rollback: never, "
                    "deploy: web.yml}\n  images: {paths: ['*']}\n")
    fake, gh = hub(flows=APP_AND_WEB)
    board, forge, led = Board(), HubForge(gh), SQLiteLedger()
    forge.pr(21, 1, B, issue="WX-21")
    forge.landed(21, 4, P, "WX-21", paths=("migrations/001.sql", "app/x.tsx"))
    forge.pr(22, 2, B, issue="WX-22")
    forge.landed(22, 5, M, "WX-22")
    run(pol, led, board, forge, 5.5)
    unseen = led.get("git:wx/api#22")
    unseen.data.pop("paths")                                 # merged while the Shipper was off: on every plane
    led.put(unseen)
    forge.came_back(1, 7, M, "production", began=6)          # the api's deploy shipped both; the app's did not
    board.say(8, "ship WX-21 WX-22")
    run(pol, led, board, forge, 10)
    assert asked(board) == [] and forge.deploys == ["app.yml"]               # no `go` asked for a live migration
    assert echoed(board) == ["WX-22"]                       # the `ship` said on WX-21 for WX-22
    [train] = trains(led)
    place = train.data["repos"]["wx/api (app.yml)"]
    assert place["checks"] == [{"check": "plane: images", "result": "passed", "detail": "needs no word"}]
    assert place["planes"] == ["images"]                     # the app's deploy carries no migration: rollback as usual

    forge.pr(23, 11, B, issue="WX-22")
    forge.head = fake.routes["/repos/wx/api/git/ref/heads/main"]["object"]["sha"] = N
    forge.landed(23, 12, N, "WX-22", paths=("migrations/002.sql",))          # a migration the api's deploy owes
    board.say(13, "ship WX-22")
    run(pol, led, board, forge, 15)
    assert forge.deploys == ["app.yml"] and len(asked(board)) == 1 and echoed(board) == ["WX-22", "WX-22"]
    assert asked(board)[0][1].startswith("ASK (go): The deploy of wx/api waits for the owner's `go` on its "
                                           "migrations plane.")


def test_each_workflows_place_lists_only_the_planes_of_the_changes_that_workflow_owes(with_ship):
    """The operating team's ship of 13 November 2026: two older changes were still owed to the app's deploy alone, yet
    the web deploy's place listed their planes, its `planes` and its `plane:` checks, because both were read from every
    change the repository's deploys carried. A migration the web deploy shipped the day before then took `rollback`
    out of the ask after a failed web deploy that carried no migration. The app's deploy waits a pass for a run in
    flight, so the planes are read again once the repository rides as its two workflows."""
    pol = with_ship("planes:\n  migrations: {paths: ['migrations/*'], needs: owner, word: go, rollback: never, "
                    "deploy: web.yml}\n  mobile: {paths: ['app/*'], deploy: app.yml}\n  site: {paths: ['web/*']}\n"
                    "preflight: {in_flight: wait}\n")
    fake, gh = hub(flows=APP_AND_WEB)
    board, forge, led = Board(), HubForge(gh), SQLiteLedger()
    flying = {"app.yml": [{"id": 70, "url": "u70"}]}
    forge.in_flight = lambda repo, workflow: list(flying.get(workflow, []))
    forge.capabilities = forge.capabilities | {"in_flight"}
    forge.pr(21, 1, B, issue="WX-21")
    forge.landed(21, 4, P, "WX-21", paths=("migrations/001.sql", "app/x.tsx"))
    forge.came_back(1, 7, P, "production", began=6)          # the web deploy shipped it; the app's still owes it
    forge.pr(22, 7.5, B, issue="WX-22")
    forge.landed(22, 8, M, "WX-22", paths=("web/page.tsx",))  # owed to the web deploy alone
    board.say(9, "ship WX-21 WX-22")
    run(pol, led, board, forge, 10)
    assert forge.deploys == ["web.yml"] and asked(board) == [] and echoed(board) == ["WX-22"]
    flying.clear()
    run(pol, led, board, forge, 11)
    assert forge.deploys == ["web.yml", "app.yml"] and asked(board) == []
    [train] = trains(led)
    web, app = train.data["repos"]["wx/api (web.yml)"], train.data["repos"]["wx/api (app.yml)"]
    assert web["planes"] == ["site"] and web["checks"] == [
        {"check": "plane: site", "result": "passed", "detail": "needs no word"},
        {"check": "preflight: in flight", "result": "passed", "detail": "no run of web.yml in flight"}]
    assert app["planes"] == ["mobile"] and app["checks"] == [
        {"check": "plane: mobile", "result": "passed", "detail": "needs no word"},
        {"check": "preflight: in flight", "result": "passed", "detail": "no run of app.yml in flight, after 1 minute"}]

    forge.came_back(2, 13, M, "production", state="failure", began=11)
    run(pol, led, board, forge, 15)
    assert asked(board) == [("WX-21", ask_text(
        "The deploy of wx/api (web.yml) at 1111111 failed.", "The git connection reports it as `failure`. Nothing "
        "rolls back on its own.",
        ["- `rollback`: Mandately puts back 9999999, the deploy before it (recommended)",
         "- `rollforward`: the deploy stays, and the fix ships with the next `ship`",
         "- `hold`: nothing more happens until someone says otherwise"],
        "nothing is rolled back; wx/api (web.yml) stays as the deploy left it."), ("ann",))]


@pytest.mark.parametrize("said, ref, why", [
    ("go", "WX-21", None),
    ("hold", "WX-22", "The deploy of wx/api is held: its migrations plane waited for a word, and a person said `hold`."),
    ("hold", "WX-21", "The deploy of wx/api waits for a `ship` on WX-21.")])     # the hold takes back its `ship`
def test_a_plane_that_waits_after_the_split_moves_only_the_workflows_still_to_start_and_the_train_closes(with_ship,
                                                                                                       said, ref, why):
    """Once a repository rides as its deploy workflows, a plane that waits on a later pass (a migration merged while
    the app's deploy waited for a run in flight) stops the workflows that have not started, never a place named by the
    bare repository, which no deploy settles: after a `hold` the app's place stayed `riding` and the train never closed.
    The `go` starts the app's deploy, and the train closes once both came back."""
    pol = with_ship("planes:\n  migrations: {paths: ['migrations/*'], needs: owner, word: go}\n"
                    "preflight: {in_flight: wait}\n")
    fake, gh = hub(flows=APP_AND_WEB)
    board, forge, led = Board(), HubForge(gh), SQLiteLedger()
    flying = {"app.yml": [{"id": 70, "url": "u70"}]}
    forge.in_flight = lambda repo, workflow: list(flying.get(workflow, []))
    forge.capabilities = forge.capabilities | {"in_flight"}
    forge.pr(21, 1, B, issue="WX-21")
    forge.landed(21, 5, M, "WX-21", paths=("app/x.tsx", "src/x.py"))
    board.say(6, "ship")
    run(pol, led, board, forge, 10)
    assert forge.deploys == ["web.yml"]                      # the app's deploy waits for the run in flight
    forge.pr(22, 10.5, B, issue="WX-22")
    forge.head = fake.routes["/repos/wx/api/git/ref/heads/main"]["object"]["sha"] = N
    forge.landed(22, 11, N, "WX-22", paths=("migrations/002.sql",))
    flying.clear()
    run(pol, led, board, forge, 12)
    [train] = trains(led)
    places = train.data["repos"]
    wait = "The deploy of wx/api waits for a word on its migrations plane."
    assert set(places) == {"wx/api (app.yml)", "wx/api (web.yml)"} and forge.deploys == ["web.yml"]
    assert (places["wx/api (app.yml)"]["state"], places["wx/api (app.yml)"]["why"]) == ("stopped", wait)
    assert places["wx/api (web.yml)"]["state"] == "riding" and len(board.comments) == 1

    board.say(13, said, ref=ref)
    run(pol, led, board, forge, 14)
    forge.came_back(1, 15, M, "production", began=11)
    if said == "go":
        assert forge.deploys == ["web.yml", "app.yml"]
        forge.came_back(2, 17, N, "app-store", began=15)
    else:
        assert forge.deploys == ["web.yml"]
    run(pol, led, board, forge, 18)
    [train] = trains(led)
    places = train.data["repos"]
    assert set(places) == {"wx/api (app.yml)", "wx/api (web.yml)"} and train.closed is not None
    if said == "go":
        assert (train.state, train.outcome) == ("shipped", "shipped")
        assert {u: s["state"] for u, s in places.items()} == {"wx/api (app.yml)": "shipped",
                                                              "wx/api (web.yml)": "shipped"}
    else:
        assert (train.state, places["wx/api (web.yml)"]["state"]) == ("stopped", "shipped")
        assert (places["wx/api (app.yml)"]["state"], places["wx/api (app.yml)"]["why"]) == ("stopped", why)


# --- two deploy workflows, the app after the api, through GitHub's own adapter ---------------------------------------
class HubProof(HubForge):
    """HubForge with GitHub's own reads of a deploy's run and of the runs in flight behind it."""
    capabilities = HubForge.capabilities | {"run_jobs", "in_flight"}

    def run_jobs(self, repo, workflow, since, run=None, sha=None):
        return self.gh.run_jobs(repo, workflow, since, run=run, sha=sha)

    def in_flight(self, repo, workflow):
        return self.gh.in_flight(repo, workflow)


def test_each_workflow_waits_for_its_own_runs_and_only_the_named_deploys_run_is_read(with_ship):
    pol = with_ship("preflight: {in_flight: wait}\ndeploy:\n  steps:\n"
                    "    - {deploy: web.yml, job: deploy, step: Roll deploy on prod host, is: success, miss: not live}\n"
                    "    - {deploy: web.yml, job: grafana, is: [success, skipped, absent]}\n")
    web = [{"id": 70, "status": "in_progress", "created_at": "2026-11-16T09:01:00Z", "html_url": "u70"}]
    jobs = {"jobs": [{"id": 1, "name": "deploy", "status": "completed", "conclusion": "success", "steps": [
        {"name": "Roll deploy on prod host", "status": "completed", "conclusion": "success"}]},
        {"id": 2, "name": "grafana", "status": "completed", "conclusion": "success", "steps": []}]}
    fake, gh = hub(flows={"wx/api": [
        {"workflow": "app.yml", "paths": ["app/*"], "environment": "app-store", "after": "web.yml",
         "inputs": {"sha": "{sha}"}},
        {"workflow": "web.yml", "environment": "production", "inputs": {"sha": "{sha}"}}]}, routes={
        "/repos/wx/api/actions/workflows/web.yml/runs": lambda q: {"workflow_runs": list(web)},
        "/repos/wx/api/actions/workflows/app.yml/runs": lambda q: {"workflow_runs": []},
        "/repos/wx/api/actions/runs/77": lambda q: web[0],
        "/repos/wx/api/actions/runs/77/jobs": lambda q: jobs})
    board, forge, led = Board(), HubProof(gh), SQLiteLedger()
    forge.pr(21, 1, B, issue="WX-21")
    forge.landed(21, 5, M, "WX-21", paths=("app/x.tsx", "src/x.py"))
    board.say(6, "ship")
    run(pol, led, board, forge, 10)
    [train] = trains(led)
    assert forge.deploys == [] and train.data["repos"]["wx/api (web.yml)"]["why"] == (
        "The deploy of wx/api (web.yml) waits: a run of web.yml is still in flight (u70).")
    web[:] = [{"id": 77, "status": "completed", "conclusion": "success", "created_at": "2026-11-16T09:11:30Z",
               "html_url": "u77", "run_attempt": 1}]
    run(pol, led, board, forge, 11)
    assert forge.deploys == ["web.yml"]                      # the app goes after it
    forge.came_back(1, 13, M, "production")
    run(pol, led, board, forge, 15)
    run(pol, led, board, forge, 16)
    assert forge.deploys == ["web.yml", "app.yml"]
    forge.came_back(2, 18, M, "app-store", began=17)
    run(pol, led, board, forge, 20)
    [train] = trains(led)
    spots = train.data["repos"]
    assert (train.state, {u: x["state"] for u, x in spots.items()}) == (
        "shipped", {"wx/api (app.yml)": "shipped", "wx/api (web.yml)": "shipped"})
    assert spots["wx/api (web.yml)"]["why"] == "The deploy of wx/api (web.yml) at 1111111 succeeded, and 2 step checks passed."
    assert spots["wx/api (web.yml)"]["checks"] == [
        {"check": "preflight: in flight", "result": "passed", "detail": "no run of web.yml in flight, after 1 minute"},
        {"check": "deploy: conclusion", "result": "passed", "detail": "success"},
        {"check": "run: deploy / Roll deploy on prod host", "result": "passed", "detail": "success"},
        {"check": "run: grafana", "result": "passed", "detail": "success"}]
    assert spots["wx/api (app.yml)"]["why"] == "The deploy of wx/api (app.yml) at 1111111 succeeded."      # no row of its
    assert spots["wx/api (app.yml)"]["checks"] == [
        {"check": "preflight: in flight", "result": "passed", "detail": "no run of app.yml in flight"},
        {"check": "deploy: conclusion", "result": "passed", "detail": "success"}]


# --- a deploy input's paths, from git when a carried change's are unknown (STK-3438) ----------------------------------
def repo_with_range(tmp_path) -> tuple:
    """A git repository with two commits on main: (its folder, the first commit, the second), the second changing
    app/screens/home.tsx and adding app/ios/Podfile."""
    folder = tmp_path / "clone"
    (folder / "app" / "screens").mkdir(parents=True)
    git = lambda *a: subprocess.run(["git", "-C", str(folder), "-c", "user.name=t", "-c", "user.email=t@x", *a],  # noqa: E731
                                    check=True, capture_output=True, text=True).stdout.strip()
    (folder / "app" / "screens" / "home.tsx").write_text("v1\n")
    (folder / "README.md").write_text("read me\n")
    git("init", "-q", "-b", "main"), git("add", "-A"), git("commit", "-qm", "v1")
    first = git("rev-parse", "HEAD")
    (folder / "app" / "screens" / "home.tsx").write_text("v2\n")
    (folder / "app" / "ios").mkdir()
    (folder / "app" / "ios" / "Podfile").write_text("pods\n")
    git("add", "-A"), git("commit", "-qm", "v2")
    return folder, first, git("rev-parse", "HEAD")


@pytest.mark.parametrize("base", [True, False])
def test_a_train_whose_changes_paths_are_unknown_gives_the_input_command_the_ranges_paths_from_git(pol, tmp_path, base):
    """The train of 12 November 2026: older changes had no paths on record, so the app's mode script got none and
    refused, rightly. With the workflow's last shipped commit known, the paths are the files git shows changed since
    it, as the control plane's shipper diffed the range (its tools/shipper.py range_commits); before the first deploy
    there is no range, and the command gets none, as before."""
    folder, first, second = repo_with_range(tmp_path)
    script = tmp_path / "mode.sh"
    script.write_text('printf "%s" "${MANDATELY_PATHS:-unknown}" | tr "\\n" ","\n')
    flows = {"wx/api": [dict(APP_AND_WEB["wx/api"][0], inputs={"sha": "{sha}", "mode": {"run": f"sh {script}"}}),
                        APP_AND_WEB["wx/api"][1]]}
    fake, gh = hub(flows=flows, folder=folder, routes={"/repos/wx/api/git/ref/heads/main": {"object": {"sha": second}}})
    board, forge, led = Board(), HubForge(gh), SQLiteLedger()
    if base:
        forge.came_back(0, 0.5, first, "app-store", began=0)         # what the app's workflow shipped last
    forge.pr(21, 1, B, issue="WX-21")
    forge.landed(21, 5, second, "WX-21")
    run(pol, led, board, forge, 5.5)
    change = led.get("git:wx/api#21")
    change.data.pop("paths")                                 # merged while the Shipper was off: its paths unseen
    led.put(change)
    board.say(6, "ship")
    run(pol, led, board, forge, 10)
    sent = dict(dispatched(fake))
    assert sent["app.yml"]["inputs"]["mode"] == ("app/ios/Podfile,app/screens/home.tsx" if base else "unknown")
    assert led.get("git:wx/api#21").data.get("paths") is None            # the ledger's row is not filled in


def test_the_ranges_paths_stay_unknown_when_git_cannot_show_the_range(tmp_path):
    from mandately.adapters import github
    folder, first, second = repo_with_range(tmp_path)
    script = tmp_path / "mode.sh"
    script.write_text('printf "%s" "${MANDATELY_PATHS:-unknown}"\n')
    gh = github.GitHubForge(repos=["wx/api"], token="ghp_x", transport=lambda *a: None, folder=folder,
                            deploy_workflows={"wx/api": [{"workflow": "app.yml", "inputs": {
                                "mode": {"run": f"sh {script}"}}}]})
    flow = gh.deploy_workflows["wx/api"][0]
    assert gh._inputs("wx/api", second, flow, None, base=first) == {"mode": "app/ios/Podfile\napp/screens/home.tsx"}
    assert gh._inputs("wx/api", second, flow, ["x.py"], base=first) == {"mode": "x.py"}        # known paths stay
    assert gh._inputs("wx/api", second, flow, None, base="0" * 40) == {"mode": "unknown"}      # a commit git lacks
    assert gh._inputs("wx/api", second, flow, None) == {"mode": "unknown"}                     # no base
    gh.folder = None                                         # no clone to read
    assert gh._inputs("wx/api", second, flow, None, base=first) == {"mode": "unknown"}


# --- a train whose `ship` was said on the control issue: its asks offer no `hold` ------------------------------------
@pytest.mark.parametrize("comes_back", ["failure", "cancelled"])
def test_an_ask_about_a_train_on_the_control_issue_offers_no_hold(pol, comes_back):
    """A departure's reply is said on the control issue, so every ask about its train lands there, where `hold` is
    the lever that stops agents getting new work (core.control), not an answer about one deploy. The departure's own
    ask offers none for that reason; the train's asks follow it. With no answer nothing more happens, as each says."""
    from test_departure import Team, run as on_control
    board, forge, led = Team(), Forge(), SQLiteLedger()
    merged_c(forge)
    board.say(6, "ship WX-21", ref="WX-1")
    on_control(pol, led, board, forge, 10)
    forge.deployed(1, 13, M, state=comes_back, began=11)
    on_control(pol, led, board, forge, 15)
    [(ref, text, who)] = board.asks()
    assert ref == "WX-1" and "`hold`" not in text
    if comes_back == "failure":
        assert text == ask_text(
            "The deploy of wx/api at 1111111 failed.", "The git connection reports it as `failure`. Nothing rolls back "
            "on its own.", ["- `rollback`: Mandately puts back the deploy before it (recommended)",
                            "- `rollforward`: the deploy stays, and the fix ships with the next `ship`"],
            "nothing is rolled back; wx/api stays as the deploy left it.")
    else:
        assert text.endswith("\n\nOptions:\n- `ship WX-21`: Mandately starts the deploy of wx/api again (recommended)"
                             "\n\nIf no answer: nothing more is deployed to wx/api; the merged changes wait.\n"
                             "Reply: `ship WX-21`.")


# --- the pin: one commit fixed at the departure (the control plane's pinned candidate, tools/shipper.py:534-546) ---------
# With ship.yml `pin: true` the departure fixes each repository's commit (the one its release candidate is checked at),
# a `ship` that answers it takes it, and everything the word does reads it: what rides, who must say `ship`, the
# release candidate, the dispatch. What merges later rides the next train; `repin` makes main as it is now the pin.
SHA_FLOW = {"wx/api": [{"workflow": "deploy.yml", "inputs": {"sha": "{sha}"}}]}
CHECK = "candidate:\n  - {verify: 'bash check.sh', wait_min: 120}\n"


def later_merge(fake, forge, minutes: float) -> None:
    """WX-23's change (class A, which waits for a `ship`) merges as N: main moves past M."""
    forge.pr(23, minutes - 0.5, A, issue="WX-23")
    forge.head = fake.routes["/repos/wx/api/git/ref/heads/main"]["object"]["sha"] = N
    forge.landed(23, minutes, N, "WX-23")


def test_a_ship_all_takes_the_departures_pin_and_what_merges_after_it_rides_the_next_train(with_ship):
    """The ship of 14 November 2026: the departure checked 183c137, more merged before and after the `ship all`, the
    check started again twice, and a class C change merged after the word asked for a `ship` of its own. Pinned, the
    word ships the departure's commit, through the workflow's `sha` input though main moved on."""
    from test_departure import Team, depart, run as on_control
    pol = with_ship("pin: true\n")
    fake, gh = hub(flows=SHA_FLOW)
    board, forge, led = Team(), HubForge(gh), SQLiteLedger()
    merged_c(forge)                                          # WX-21, class C, as M
    on_control(pol, led, board, forge, 6)
    assert depart(pol, led, board, forge, 7).asked
    [ask] = [r for r in led.rows(kind="ask") if r.closed is None]
    assert ask.data["pin"] == {"wx/api": M}
    board.say(8, "ship all", ref="WX-1")
    later_merge(fake, forge, 9)
    on_control(pol, led, board, forge, 10)
    assert dispatched(fake) == [("deploy.yml", {"ref": "main", "inputs": {"sha": M}})]       # main is at N
    assert len(board.asks()) == 1                            # WX-23 merged after the pin: no ask for it
    [word] = [json.loads(v) for v in led.marks("deploy:").values()]
    assert (word["sha"], word["head"]) == (M, N)
    [train] = trains(led)
    assert train.data["pin"] == {"wx/api": M} and train.data["metadata"]["train_members"] == ["WX-21"]
    forge.came_back(1, 13, N, "production", began=11)        # GitHub's deployment is at main's head at the dispatch
    on_control(pol, led, board, forge, 15)
    assert trains(led)[0].state == "shipped"
    assert [r.data["merged_sha"] for r in shipper.unshipped("wx/api", led, forge)] == [N]     # rides the next train


def test_a_word_with_no_departure_pins_the_newest_merge_it_was_said_after(with_ship):
    from test_departure import Team
    pol = with_ship("pin: true\n")
    fake, gh = hub(flows=SHA_FLOW)
    board, forge, led = Team(), HubForge(gh), SQLiteLedger()
    merged_c(forge)
    board.say(6, "ship")
    later_merge(fake, forge, 7)                              # merged before the pass reads the word
    run(pol, led, board, forge, 10)
    assert dispatched(fake) == [("deploy.yml", {"ref": "main", "inputs": {"sha": M}})] and board.comments == []
    unpinned = with_ship("pin: false\n")                     # today's reading: main's head, and WX-23 waits for a word
    fake, gh = hub(flows=SHA_FLOW)
    board, forge, led = Team(), HubForge(gh), SQLiteLedger()
    merged_c(forge)
    board.say(6, "ship")
    later_merge(fake, forge, 7)
    run(unpinned, led, board, forge, 10)
    assert dispatched(fake) == [] and board.comments[0][1].startswith("ASK (ship): The deploy of wx/api waits for a "
                                                                      "`ship`: 1 request.")


def test_a_pinned_deploy_a_workflow_cannot_build_stops_and_asks_for_a_repin(with_ship):
    pol = with_ship("pin: true\n")
    board, forge, led = Board(), Forge(), SQLiteLedger()     # its deploy builds only main's head
    merged_c(forge)
    board.say(6, "ship")
    forge.pr(23, 6.5, A, issue="WX-23")
    forge.landed(23, 7, N, "WX-23")
    run(pol, led, board, forge, 10)
    [train] = trains(led)
    what = ("The deploy of wx/api did not start: main moved past its pinned commit 1111111. main is at 2222222, not at "
            "1111111.")
    assert forge.deploys == [] and (train.state, spot(led)["why"]) == ("stopped", what)
    assert board.comments == [("WX-21", ask_text(
        what, "A pinned deploy ships its pinned commit only. `repin` makes main as it is now the pin, and asks for a "
              f"`ship` on it. (ship.pin@{pol.version[:8]})",
        ["- `repin`: Mandately pins main as it is now, checks it, and asks for a `ship` on it (recommended)",
         "- `hold`: nothing is deployed until someone says otherwise"],
        "nothing is deployed to wx/api; the merged changes wait."), ("ann",))]
    run(pol, led, board, forge, 11)
    assert len(board.comments) == 1 and forge.deploys == [] and led.marks("ship:")     # the word stays for a repin


def test_a_repin_before_any_start_moves_the_pin_checks_it_and_asks_again_once_it_passed(with_ship):
    """The control plane's `repin` (tools/shipper.py:601-657): main as it is now becomes the pin, the box checks it,
    and the ask goes out again, "again, re-pinned (<why>): it ships <sha> now" (:652-654), once the check passed there
    (:3503-3519: no ask before the release candidate's pass); a `ship` said before it does not carry over."""
    from mandately.core import minter
    from test_candidate import verdict
    from test_departure import Team
    pol = with_ship("pin: true\n" + CHECK)
    fake, gh = hub(flows=SHA_FLOW)
    board, forge, led = Team(), HubForge(gh), SQLiteLedger()
    merged_c(forge)
    board.say(6, "ship")
    run(pol, led, board, forge, 7)
    held = lambda: {n: json.loads(v)["sha"] for n, v in led.marks(minter.CANDIDATE).items()}    # noqa: E731
    assert held() == {"candidate:wx/api": M}
    later_merge(fake, forge, 8)
    run(pol, led, board, forge, 9)
    assert held() == {"candidate:wx/api": M}                 # the check stays at the pin while main moves
    board.say(10, "repin")
    run(pol, led, board, forge, 11)
    assert held() == {"candidate:wx/api": N} and dispatched(fake) == [] and led.marks("ship:") == {}
    assert spot(led)["why"] == "Re-pinned to 2222222 by ann: a new `ship` ships it."
    assert board.comments == []                              # no ask before the new pin's check passed
    [waits] = [json.loads(v) for v in led.marks(shipper.ASKING).values()]
    assert waits["why"] == "Not asking for a `ship` yet: waiting for the release candidate check of wx/api at 2222222."
    verdict(led, "candidate:wx/api", True, 12)
    run(pol, led, board, forge, 13)
    [(ref, text, who)] = board.comments
    assert text.startswith(f"ASK (ship): again, re-pinned (ann at {at(10):%H:%M} UTC): it ships 2222222 now.\n")
    [ask] = [r for r in led.rows(kind="ask") if r.closed is None]
    assert ask.data["pin"] == {"wx/api": N} and led.marks(shipper.ASKING) == {}
    board.say(14, "ship WX-21 WX-23")
    run(pol, led, board, forge, 15)
    assert dispatched(fake) == [("deploy.yml", {"ref": "main", "inputs": {"sha": N}})]       # the pass at N carries


def test_a_repin_after_a_deploy_started_is_refused_with_one_note(with_ship):
    pol = with_ship("pin: true\n")
    fake, gh = hub(flows=SHA_FLOW)
    board, forge, led = Board(), HubForge(gh), SQLiteLedger()
    merged_c(forge)
    board.say(6, "ship")
    run(pol, led, board, forge, 7)
    assert dispatched(fake) and led.marks("ship:") == {}
    board.say(8, "repin")
    run(pol, led, board, forge, 9)
    assert board.comments == [("WX-21", "Nothing to re-pin on WX-21: no pinned `ship` waits there.", ())]


def test_a_repin_of_a_word_one_of_whose_deploys_started_is_refused_with_one_note(with_ship):
    from test_integrator_shipper import APP_AFTER_WEB
    pol = with_ship("pin: true\n")
    flows = {"wx/api": [dict(APP_AFTER_WEB["wx/api"][0], inputs={"sha": "{sha}"}),
                        dict(APP_AFTER_WEB["wx/api"][1], inputs={"sha": "{sha}"})]}
    fake, gh = hub(flows=flows)
    board, forge, led = Board(), HubForge(gh), SQLiteLedger()
    forge.pr(21, 1, A, issue="WX-21")
    forge.landed(21, 5, M, "WX-21", paths=("app/x.tsx", "src/x.py"))
    board.say(6, "ship")
    run(pol, led, board, forge, 7)
    assert [w for w, _ in dispatched(fake)] == ["web.yml"]   # the app waits for it
    board.say(8, "repin")
    run(pol, led, board, forge, 9)
    assert board.comments == [("WX-21", "Not re-pinned: wx/api (web.yml) has started; a fix rides the next train.", ())]
    assert led.marks("ship:") and led.marks("repin:") == {}


def test_github_starts_a_pinned_commit_behind_main_only_through_a_sha_input_and_finds_its_run_by_its_name():
    from mandately.adapters.base import Refused
    head = {"object": {"sha": N}}
    fake, gh = hub(flows=SHA_FLOW, routes={"/repos/wx/api/git/ref/heads/main": head})
    assert gh.deploy("wx/api", M, pinned=True) == {"sha": M, "workflow": "deploy.yml", "branch": "main",
                                                   "inputs": ["sha"], "values": {"sha": M}, "head": N}
    with pytest.raises(Refused, match="main is at 2222222, a commit Mandately has not read yet"):
        gh.deploy("wx/api", M)                               # unpinned: a merge nobody judged
    fake, gh = hub(routes={"/repos/wx/api/git/ref/heads/main": head})   # deploy.yml, with no input
    with pytest.raises(Refused, match="deploy.yml builds only main's head, which is at 2222222, past the pinned "
                                      "commit 1111111"):
        gh.deploy("wx/api", M, pinned=True)
    runs = [{"id": 8, "status": "completed", "conclusion": "success", "created_at": "2026-11-16T09:21:00Z",
             "head_sha": N, "display_title": "deploy N", "html_url": "u8"},
            {"id": 9, "status": "completed", "conclusion": "success", "created_at": "2026-11-16T09:22:00Z",
             "head_sha": N, "display_title": f"CD (prod) {M}", "html_url": "u9"}]
    fake, gh = hub(routes={"/repos/wx/api/actions/workflows/deploy.yml/runs": lambda q: {"workflow_runs": runs},
                           "/repos/wx/api/actions/runs/9": lambda q: runs[1],
                           "/repos/wx/api/actions/runs/9/jobs": lambda q: {"jobs": []}})
    assert gh.run_jobs("wx/api", "deploy.yml", at(20), sha=M)["id"] == 9    # its head is main at the dispatch


# --- the rules -------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("text, message", [
    ("planes:\n  m: {paths: [x], word: ship}", "ship.yml: planes.m.word is `go`: only a `go` gives the plane its word"),
    ("planes:\n  m: {paths: [x], rollback: sometimes}", "ship.yml: planes.m.rollback is `never`"),
    ("planes:\n  m: {paths: [x], unless: x}", "ship.yml: planes.m.unless is a list of path patterns"),
    ("planes:\n  m: {paths: [x], note: 3}", "ship.yml: planes.m.note is one sentence the plane's ask adds"),
    ("planes:\n  m: {paths: [x], deploy: 3}", "ship.yml: planes.m.deploy names one deploy workflow, such as deploy.yml"),
    ("preflight: {in_flight: stop}", "ship.yml: preflight.in_flight: `stop` is `wait` or `none`"),
    ("preflight: {wait_min: 0}", "ship.yml: preflight.wait_min is a number of minutes above 0"),
    ("deploy: {recommend: redeploy}", "ship.yml: deploy.recommend is `rollback` or `rollforward`"),
    ("deploy: {steps: {job: deploy}}", "ship.yml: `deploy.steps` is a list of rows, each a `job`, a `step` of it and "
                                       "the conclusions it `is`"),
    ("deploy:\n  steps:\n    - {step: Roll, is: success}", "ship.yml: deploy.steps[0].job names a job of the deploy's "
                                                           "run"),
    ("deploy:\n  steps:\n    - {job: deploy, is: []}", "ship.yml: deploy.steps[0].is names the conclusions that pass, "
                                                       "such as success, skipped or absent"),
    ("deploy:\n  steps:\n    - {job: deploy, is: success, miss: maybe}",
     "ship.yml: deploy.steps[0].miss is `failed`, `not live` or `owed`"),
    ("deploy:\n  steps:\n    - {job: deploy, is: success, colour: red}",
     "ship.yml: deploy.steps[0] takes `job`, `step`, `is`, `miss`, `when`, `repo` and `deploy`"),
    ("deploy:\n  steps:\n    - {job: deploy, is: success, when: red}",
     "ship.yml: deploy.steps[0].when is a list of facts, such as [rolled, dep"
     "loy_deploy.yml]: rolled, nothing, repo_ and a repository or deploy_ and a deploy workflow, each optionally after not"),
    ("deploy: {nothing: services}", "ship.yml: deploy.nothing takes `input`, `is`, `repo` and `deploy`"),
    ("deploy: {nothing: {input: services, is: none, colour: red}}",
     "ship.yml: deploy.nothing takes `input`, `is`, `repo` and `deploy`"),
    ("deploy: {nothing: {is: none}}", "ship.yml: deploy.nothing.input names one input of the deploy workflow, such "
                                      "as services"),
    ("deploy: {nothing: {input: services}}", "ship.yml: deploy.nothing.is is the input's value for a deploy that "
                                             "rolls nothing, such as none"),
    ("deploy: {nothing: {input: services, is: no}}", "ship.yml: deploy.nothing.is is the input's value for a deploy "
                                                     "that rolls nothing, such as none"),
    ("deploy: {nothing: {input: services, is: none, repo: 3}}",
     "ship.yml: deploy.nothing.repo names one repository, such as acme/api"),
    ("deploy: {nothing: {input: services, is: none, deploy: ''}}",
     "ship.yml: deploy.nothing.deploy names one deploy workflow, such as deploy.yml"),
    ("deploy: {colour: red}", "ship.yml: `deploy` takes `within_min`, `conclusions`, `recommend`, `steps`, `owed` and "
                              "`nothing`"),
    ("smoke:\n  - {url: 'https://x.example.com', when: always}", "ship.yml: smoke[0].when is a list of facts, such as [rolled, dep"
                                                                    "loy_deploy.yml]: rolled, nothing, repo_ and a repository or deploy_ and a deploy workflow, each optionally after not"),
    ("pin: sometimes", "ship.yml: pin is true or false: whether the departure fixes the commit a `ship` deploys"),
    ("preflight: {colour: red}", "ship.yml: `preflight` takes `checks`, `in_flight`, `wait_min` and `runs`"),
    ("preflight: {runs: {name: x}}", "ship.yml: `preflight.runs` is a list of rows, each a `name`, the command it "
                                     "`run`s, its `limit_s` and its `wait_min`"),
    ("preflight:\n  runs:\n    - {name: x, run: a, limit_s: 1, wait_min: 1, colour: red}",
     "ship.yml: preflight.runs[0] takes `name`, `run`, `limit_s`, `wait_min`, `usd`, `repo`, `deploy` and `when`"),
    ("preflight:\n  runs:\n    - {name: Path_Smoke, run: a, limit_s: 1, wait_min: 1}",
     "ship.yml: preflight.runs[0].name is lower case letters, digits and hyphens, like path-smoke"),
    ("preflight:\n  runs:\n    - {name: x, run: a, limit_s: 1, wait_min: 1}\n    - {name: x, run: b, limit_s: 1, wait_min: 1}",
     "ship.yml: preflight.runs[1].name: `x` names another row already"),
    ("preflight:\n  runs:\n    - {name: x, limit_s: 1, wait_min: 1}", "ship.yml: preflight.runs[0].run is the command it runs, like "
                                            "scripts/check.sh"),
    ("preflight:\n  runs:\n    - {name: x, run: 'a | b', limit_s: 1, wait_min: 1}",
     "ship.yml: preflight.runs[0].run has shell syntax, which the queue does not read. Put the command in a script and "
     "run the script, like `scripts/nightly.sh`"),
    ("preflight:\n  runs:\n    - {name: x, run: a, limit_s: 0, wait_min: 1}", "ship.yml: preflight.runs[0].limit_s is a whole number of seconds, "
                                                    "1 or more"),
    ("preflight:\n  runs:\n    - {name: x, run: a, limit_s: 1.5, wait_min: 1}", "ship.yml: preflight.runs[0].limit_s is a whole number of "
                                                      "seconds, 1 or more"),
    ("preflight:\n  runs:\n    - {name: x, run: a, limit_s: 1}", "ship.yml: preflight.runs[0].wait_min is a number of minutes above 0: how long "
                                       "the deploy waits for its answer"),
    ("preflight:\n  runs:\n    - {name: x, run: a, limit_s: 1, wait_min: 1, usd: -1}", "ship.yml: preflight.runs[0].usd is what one run costs "
                                                             "in US dollars, such as 0.25"),
    ("preflight:\n  runs:\n    - {name: x, run: a, limit_s: 1, wait_min: 1, repo: 3}", "ship.yml: preflight.runs[0].repo names one repository, "
                                                             "such as acme/api"),
    ("preflight:\n  runs:\n    - {name: x, run: a, limit_s: 1, wait_min: 1, when: always}",
     "ship.yml: preflight.runs[0].when is a list of facts, such as [rolled, dep"
     "loy_deploy.yml]: rolled, nothing, repo_ and a repository or deploy_ and a deploy workflow, each optionally after not"),
    ("smoke:\n  - {workflow: live.yml, when: [always]}", "ship.yml: smoke[0].when is a list of facts, such as [rolled, dep"
                                                      "loy_deploy.yml]: rolled, nothing, repo_ and a repository or deploy_ and a deploy workflow, each optionally after not"),
    ("deploy: {owed: {every_min: 0, tries: 6, within_min: 120}}", "ship.yml: deploy.owed.every_min is a number of minutes "
                                                                 "above 0"),
    ("deploy: {owed: {every_min: 60}}", "ship.yml: deploy.owed takes `every_min`, `tries` and `within_min`, each a "
                                        "number above 0"),
    ("smoke:\n  - {url: 'https://x.example.com', tries: 0}", "ship.yml: smoke[0].tries is a whole number of tries, 1 "
                                                             "or more"),
    ("smoke:\n  - {url: 'https://x.example.com', json: [a]}", "ship.yml: smoke[0].json maps a key of the answer's "
                                                              "JSON to the value it must hold"),
    ("smoke:\n  - {url: 'https://x.example.com', timeout: 0}", "ship.yml: smoke[0].timeout is a number of seconds "
                                                               "above 0"),
    ("smoke:\n  - {workflow: live.yml, tries: 2}", "ship.yml: smoke[0]: a `workflow` check takes no `url`, `status`, "
                                                   "`json`, `tries` or `timeout`"),
])
def test_each_new_row_is_checked_and_a_mistake_names_its_key(with_ship, text, message):
    got = with_ship(PLANES + STEPS + SMOKE + "preflight: {in_flight: wait, wait_min: 120}\n").ship
    assert got["planes"]["migrations"] == {"paths": ["migrations/*"], "needs": "owner", "unless": ["migrations/README.md"],
                                           "word": "go", "rollback": "never",
                                           "note": "Check that last night's backup verified."}
    assert got["planes"]["images"] == {"paths": ["Dockerfile"], "needs": "alone"}
    assert (got["in_flight"], got["wait_min"], got["within_min"], got["recommend"]) == ("wait", 120, 90, "rollforward")
    assert got["owed"] == {"every_min": 60, "tries": 2, "within_min": 120}
    assert got["steps"][1] == {"job": "deploy", "step": "Rollback on smoke fail", "is": ("skipped", "absent"),
                               "miss": "not live", "when": []}
    assert got["steps"][6] == {"job": "grafana", "step": None, "is": ("success", "skipped", "absent"),
                               "miss": "failed", "when": []}
    assert got["smoke"] == [{"url": "https://api.example.com/health", "status": 200, "when": [], "tries": 3,
                             "json": {"status": "healthy", "git_sha": "{sha}"}}]
    with pytest.raises(policy.PolicyError) as e:
        with_ship(text)
    assert str(e.value) == message


def test_a_ship_yml_without_the_new_rows_reads_as_it_did(with_ship):
    got = with_ship("deploy: {within_min: 45}\nsmoke:\n  - {url: 'https://api.example.com/health'}\n").ship
    assert got == {"planes": {}, "checks": "none", "within_min": 45, "conclusions": ("success", "failure", "error"),
                   "smoke": [{"url": "https://api.example.com/health", "status": 200, "when": []}],
                   "never_deploys": None, "asks_again": "change", "in_flight": "none", "wait_min": None,
                   "recommend": "rollback", "steps": [], "owed": None, "candidate": [], "nothing": None, "runs": [],
                   "pin": False, "train": None, "alone_wait_h": None}


def test_a_deploy_that_rolls_nothing_and_the_rows_read_for_it_or_not_are_rules_rows(with_ship):
    got = with_ship(NOTHING.replace("{input: services, is: none}",
                                    "{input: services, is: none, repo: wx/api, deploy: deploy.yml}")).ship
    assert got["nothing"] == {"input": "services", "is": "none", "repo": "wx/api", "deploy": "deploy.yml"}
    assert with_ship(NOTHING).ship["nothing"] == {"input": "services", "is": "none", "repo": None, "deploy": None}
    assert [r["when"] for r in got["steps"]] == [["rolled"], ["rolled"], ["nothing"], ["nothing"], [], []]
    assert got["steps"][2] == {"job": "deploy", "step": "Roll deploy on prod host", "is": ("skipped", "absent"),
                               "miss": "failed", "when": ["nothing"]}
    assert got["smoke"] == [{"url": "https://api.example.com/health", "status": 200,
                             "json": {"git_sha": "{sha}"}, "when": ["rolled"]}]
    assert with_ship("smoke:\n  - {workflow: live.yml, when: [nothing]}\n").ship["smoke"] == [
        {"workflow": "live.yml", "when": ["nothing"]}]


def test_a_preflight_run_is_a_rules_row_with_its_command_its_limit_its_wait_and_its_cost(with_ship):
    got = with_ship(RUNS + "    - {name: ping, run: scripts/ping.sh, limit_s: 30, wait_min: 5, repo: wx/api, "
                           "deploy: deploy.yml, when: [nothing]}\n").ship["runs"]
    assert got == [{"name": "path-smoke", "run": "bash scripts/smoke.sh", "limit_s": 1500, "wait_min": 40, "usd": 0.25,
                    "when": []},
                   {"name": "ping", "run": "scripts/ping.sh", "limit_s": 30, "wait_min": 5, "usd": None,
                    "when": ["repo_wx/api", "deploy_deploy.yml", "nothing"]}]


# --- GitHub: a deploy's run, the runs in flight, one job run again ----------------------------------------------------
def test_github_shows_a_deploys_run_its_jobs_and_steps_and_whether_it_has_ended():
    runs = [{"id": 9, "status": "in_progress", "created_at": "2026-11-16T09:25:00Z", "html_url": "u9",
             "run_attempt": 1},
            {"id": 7, "status": "completed", "conclusion": "success", "created_at": "2026-11-16T09:10:00Z",
             "html_url": "u7", "run_attempt": 1}]
    jobs = {"jobs": [
        {"id": 1, "name": "deploy", "status": "completed", "conclusion": "success",
         "steps": [{"name": "Roll deploy on prod host", "status": "completed", "conclusion": "success"},
                   {"name": "Rollback on smoke fail", "status": "completed", "conclusion": "skipped"}]},
        {"id": 2, "name": "grafana", "status": "in_progress", "conclusion": None,
         "steps": [{"name": "Grafana credentials", "status": "in_progress", "conclusion": None}]}]}
    fake, gh = hub(routes={"/repos/wx/api/actions/workflows/deploy.yml/runs": lambda q: {"workflow_runs": runs},
                           "/repos/wx/api/actions/runs/9": lambda q: runs[0],
                           "/repos/wx/api/actions/runs/9/jobs": lambda q: jobs})
    got = gh.run_jobs("wx/api", "deploy.yml", at(20), sha="c" * 40)        # no run at that commit: the first since
    assert got == {"id": 9, "url": "u9", "attempt": 1, "done": False, "jobs": [
        {"name": "deploy", "conclusion": "success", "steps": [
            {"name": "Roll deploy on prod host", "conclusion": "success"},
            {"name": "Rollback on smoke fail", "conclusion": "skipped"}]},
        {"name": "grafana", "conclusion": None, "steps": [{"name": "Grafana credentials", "conclusion": None}]}]}
    assert gh.run_jobs("wx/api", "deploy.yml", at(30)) is None                  # no run dispatched since
    runs[0].update(status="completed", conclusion="failure")
    assert gh.run_jobs("wx/api", "deploy.yml", at(20), run=9)["done"] is False  # a job read before it ended
    jobs["jobs"][1].update(status="completed", conclusion="failure")
    jobs["jobs"][1]["steps"][0].update(status="completed", conclusion="failure")
    assert gh.run_jobs("wx/api", "deploy.yml", at(20), run=9)["done"] is True
    assert gh.in_flight("wx/api", "deploy.yml") == []
    runs[1].update(status="queued", conclusion=None)
    assert gh.in_flight("wx/api", "deploy.yml") == [{"id": 7, "url": "u7"}]
    jobs["jobs"][1].update(conclusion="cancelled")           # a cancelled job's steps that never started have none
    jobs["jobs"][1]["steps"][0].update(status="queued", conclusion=None)
    assert gh.run_jobs("wx/api", "deploy.yml", at(20), run=9)["done"] is True
    runs.append({"id": 11, "status": "completed", "conclusion": "success", "created_at": "2026-11-16T09:26:00Z",
                 "html_url": "u11", "run_attempt": 1, "head_sha": "c" * 40})
    fake.routes["/repos/wx/api/actions/runs/11"] = runs[-1]
    fake.routes["/repos/wx/api/actions/runs/11/jobs"] = {"jobs": []}
    assert gh.run_jobs("wx/api", "deploy.yml", at(20), sha="c" * 40)["id"] == 11        # the one at the commit
    assert gh.run_jobs("wx/api", "deploy.yml", at(20))["id"] == 9


def test_github_runs_one_job_of_a_run_again_and_only_with_writes_on():
    jobs = {"jobs": [{"id": 5, "name": "grafana", "status": "completed", "conclusion": "failure", "steps": []},
                     {"id": 6, "name": "search", "status": "completed", "conclusion": "failure", "steps": []}]}
    fake, gh = hub(routes={"/repos/wx/api/actions/runs/9/jobs": lambda q: jobs,
                           ("POST", "/repos/wx/api/actions/jobs/5/rerun"): {},
                           ("POST", "/repos/wx/api/actions/runs/9/rerun-failed-jobs"): {}})
    gh.rerun("wx/api", 9, ["grafana"])
    gh.rerun("wx/api", 9, ["grafana", "search"])             # several: one request, the run's failed jobs
    assert [(m, p) for m, p, _, _ in fake.sent] == [("POST", "/repos/wx/api/actions/jobs/5/rerun"),
                                                    ("POST", "/repos/wx/api/actions/runs/9/rerun-failed-jobs")]
    with pytest.raises(NotStarted):
        gh.rerun("wx/api", 9, ["qdrant"])                    # no such job in the run
    _, off = hub(writes=False)
    with pytest.raises(WritesOff):
        off.rerun("wx/api", 9, ["grafana"])

