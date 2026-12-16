"""Main's own checks on the ledger (STK-3385), each case from 2026-11-13: a required check red on main at 02:41Z on
one browser test that had passed on its own pull request held 8 land changes for 5 hours, with nobody told, until a
session ran the job again (green at 07:57Z); and twice a job cancelled at its time limit (16:57Z, 18:37Z) held every
open change, a green one included, until someone re-ran it by hand. A red main is run again once, a flake is counted
and said on the issue that fixes it, a red that stays wakes the role the rows name, a change red only where main is
red waits and is brought up to date once main is green, and a change green in its own checks never waits. Through
`watch.run_once` with a stand-in board and forge; the GitHub connection's reads on recorded-shape responses."""
from __future__ import annotations

import json
import shutil
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest

from mandately.adapters.base import NotStarted, Unpermitted
from mandately.core import health, integrator, mainline, notify, policy, roles, selection, timeouts, watch
from mandately.core.events import Actor
from mandately.core.ledger import Row, SQLiteLedger
from fake_http import T0
from test_job_notices import Chat
from test_integrator_shipper import (A, B, C, COLLECTED, F, M, N, PACKS, Board, Logs, LANDER, at, collector_run,
                                     hub)
from test_merge_check import connect

CONDUCTOR = Actor("multica-agent:a-con", "Conductor", "agent")
PAGES = "tests/test_agents_page.py::test_agents_fires_every_control[390]"
WAKE = "  # wake: {role: Reviewer}"


def rules(tmp_path: Path, **change: str) -> policy.PolicySet:
    """The default pack with the Conductor woken on a red that stays, and each `old=new` replaced in lifecycle.yml."""
    d = tmp_path / ".mandately"
    shutil.copytree(PACKS / "default", d)
    (d / "people.yml").write_text("owner: [ann]\nroles:\n  release: [ann]\n  go: [ann, bea]\n  ship: [ann, cy]\n"
                                  "agents: [Integrator, claude]\naliases:\n  multica-agent:a-int: Integrator\n")
    text = (d / "lifecycle.yml").read_text()
    assert WAKE in text
    text = text.replace(WAKE, "  wake: {role: Conductor}")
    for old, new in change.items():
        assert old in text, old
        text = text.replace(old, new)
    (d / "lifecycle.yml").write_text(text)
    return policy.load(d)


@pytest.fixture
def pol(tmp_path: Path) -> policy.PolicySet:
    return rules(tmp_path)


class People(Board):
    def people(self):
        return [*super().people(), LANDER, CONDUCTOR]


class Main(Logs):
    """The stand-in forge with main's required checks (`main`: name -> state at its head), each a job of run 77, the
    jobs red at each change's head (`jobs`), and the re-runs asked for."""
    repos = ["wx/api"]
    capabilities = Logs.capabilities | {"main_checks", "rerun_failed", "red_jobs"}

    def __init__(self) -> None:
        super().__init__()
        self.main: dict[str, str] = {"check": "success"}
        self.failed_jobs: list[str] = []
        self.jobs: dict[str, list[str]] = {}
        self.reruns: list[int] = []
        self.no_rerun: str | None = None
        self.required = True

    def main_checks(self, repo):
        return {"sha": self.head, "required": self.required, "checks": {
            n: {"state": s, "run": 77 if s not in ("success", "running") else None,
                "url": "https://git.example/runs/77", "jobs": list(self.failed_jobs) if s != "success" else []}
            for n, s in self.main.items()}}

    def rerun_failed(self, repo, run):
        if self.no_rerun:
            raise NotStarted("fake-git", repo, self.no_rerun)
        self.reruns.append(run)

    def red_jobs(self, repo, sha):
        return list(self.jobs.get(sha, []))


def register() -> list:
    return [*roles.pack(), roles.Role("roles/lander.md", "Lander", "Builds from briefs.", ("build", "ask"), "",
                                      agent="Lander"),
            roles.Role("roles/conductor.md", "Conductor", "Plans and reviews.", ("plan",), "", agent="Conductor")]


def run(pol, led, board, forge, minutes: float) -> watch.PassResult:
    return watch.run_once(pol, led, board, forge, start=T0 - timedelta(minutes=5), now=at(minutes), roles=register())


def rows(led) -> list[tuple[str, str]]:
    return [(r.id, r.state) for r in led.rows(kind="main")]


def red_main(forge: Main, state: str = "failure") -> None:
    """The 02:41Z case: `check` red on main at N, the commit WX-21's merge made, on one test of the `pages` job."""
    forge.landed(21, 2, N, "WX-21")
    forge.main, forge.failed_jobs = {"check": state}, ["pages [1/2]", "check"]
    forge.logs["pages [1/2]"] = (["Run the browser tests"], f"FAILED {PAGES} - TimeoutError\n1 failed, 395 passed")


# --- a red main is run again once; green on the re-run is a flake -----------------------------------------------------
def test_a_red_main_is_run_again_once_and_green_on_the_re_run_is_a_flake(pol):
    board, forge, led = People(), Main(), SQLiteLedger()
    red_main(forge)
    run(pol, led, board, forge, 10)
    rid = f"main:wx/api/check@{N[:12]}"
    assert rows(led) == [(rid, "rerun")] and forge.reruns == [77]
    row = led.get(rid)
    assert row.data["failed"]["pages [1/2]"]["tests"] == [PAGES] and row.data["verdict"] == "red"
    assert row.refs == ["board:WX-21"]                          # the issue whose merge made that commit
    assert board.woken == []                                    # nobody is told about a red that is being run again

    forge.main = {"check": "running"}                           # the re-run goes: the red stands, nothing is asked twice
    run(pol, led, board, forge, 11)
    assert rows(led) == [(rid, "rerun")] and forge.reruns == [77]
    assert "check" in mainline.red("wx/api", led) and "pages [1/2]" in mainline.red("wx/api", led)

    forge.main = {"check": "success"}
    run(pol, led, board, forge, 12)
    row = led.get(rid)
    assert (row.state, row.outcome) == ("flaky", "flaky") and row.closed == at(12)
    t = [x for x in led.transitions(rid)]
    assert [x.rule for x in t] == ["main.rerun", "main.flaky"] and PAGES in t[-1].reason
    assert mainline.red("wx/api", led) == {} and board.woken == []


def test_a_change_green_in_its_own_checks_merges_while_main_is_red(pol):
    """mandately#233 merged at 07:52Z while the re-run of main went, and #250 at 17:23Z the same way: green in its own
    checks, a change was never main's to hold (the control plane's `main_holds` judged only a change's own reds)."""
    board, forge, led = People(), Main(), SQLiteLedger()
    forge.pr(22, 1, A)
    red_main(forge)
    run(pol, led, board, forge, 10)
    assert rows(led)[0][1] == "rerun" and forge.statuses[-1] == (A, "success") and forge.merged == [(22, A)]


def test_a_change_red_only_where_main_is_red_waits_and_is_brought_up_to_date_once_main_is_green(pol):
    """A change red in main's own job waits, and its agent is not told to fix a test it did not touch."""
    board, forge, led = People(), Main(), SQLiteLedger()
    forge.pr(22, 1, A)
    red_main(forge)
    forge.red[A], forge.jobs[A] = ["check: failure"], ["check", "pages [1/2]"]
    run(pol, led, board, forge, 10)
    held = [x for x in led.transitions("git:wx/api#22") if x.rule == "integrator.main_red"]
    assert len(held) == 1 and held[0].reason.startswith("Red at aaaaaaa only where main is red too: check, pages [1/2]")
    assert board.woken == [] and forge.read == [(N, ["check"]), (N, ["pages [1/2]"])]    # main's log, not the change's
    assert led.get("git:wx/api#22").data["judged"]["waits"] == {"why": "main_red", "detail": "check, pages [1/2]",
                                                                "since": at(10).isoformat()}     # STK-3700
    forge.main = {"check": "running"}
    run(pol, led, board, forge, 11)
    assert len([x for x in led.transitions("git:wx/api#22") if x.rule == "integrator.main_red"]) == 1

    forge.landed(23, 12, F, "WX-21")                            # a later commit on main passes the check
    forge.main, forge.behind = {"check": "success"}, {A}
    run(pol, led, board, forge, 13)
    assert rows(led)[0][1] == "green" and forge.updates == [(22, A)] and board.woken == []
    run(pol, led, board, forge, 14)
    assert forge.updates == [(22, A)]                           # once
    assert json.loads(led.marks("mainheld:").get("mainheld:wx/api#22", "null")) is None


def test_a_change_red_in_a_job_of_its_own_goes_to_its_agent_though_main_is_red(pol):
    board, forge, led = People(), Main(), SQLiteLedger()
    forge.pr(22, 1, A)
    red_main(forge)
    forge.red[A], forge.jobs[A] = ["check: failure"], ["check", "tests [1/2]"]
    run(pol, led, board, forge, 10)
    assert [(ref, who) for ref, who, _ in board.woken] == [("WX-22", LANDER.id)]
    assert not [x for x in led.transitions("git:wx/api#22") if x.rule == "integrator.main_red"]


def test_a_change_waiting_on_a_go_red_only_where_main_is_red_wakes_nobody(pol):
    """mandately#618: a red under a person's word is told to its builder at once, unless main is red in it too."""
    board, forge, led = People(), Main(), SQLiteLedger()
    forge.pr(24, 3, A, issue="WX-21")                           # WX-21, class C: waits for a go
    red_main(forge)
    forge.red[A], forge.jobs[A] = ["check: failure"], ["check", "pages [1/2]"]
    run(pol, led, board, forge, 10)
    assert led.get("git:wx/api#24").data["judged"]["why"] == "go"
    assert board.woken == [] and not [x for x in led.transitions("git:wx/api#24") if x.rule == "integrator.red"]


def test_a_change_still_red_after_main_is_green_at_the_commit_it_carries_is_its_own(pol):
    board, forge, led = People(), Main(), SQLiteLedger()
    forge.pr(22, 1, A)
    red_main(forge)
    forge.red[A], forge.jobs[A] = ["check: failure"], ["check", "pages [1/2]"]
    run(pol, led, board, forge, 10)
    forge.main = {"check": "success"}                           # the re-run passed: A carries that commit already
    run(pol, led, board, forge, 12)
    assert forge.updates == [] and [(ref, who) for ref, who, _ in board.woken] == [("WX-22", LANDER.id)]


# --- red again: the role the rows name is woken once, with the control plane's note -----------------------------------
def test_a_red_that_stays_wakes_the_conductor_once_with_what_waits_on_it(pol):
    board, forge, led = People(), Main(), SQLiteLedger()
    forge.pr(22, 1, A)
    red_main(forge)
    forge.red[A], forge.jobs[A] = ["check: failure"], ["check", "pages [1/2]"]
    run(pol, led, board, forge, 10)
    run(pol, led, board, forge, 12)                             # the re-run ended red too
    rid = f"main:wx/api/check@{N[:12]}"
    assert rows(led) == [(rid, "red")] and forge.reruns == [77]
    (ref, who, note), = board.woken
    assert (ref, who) == ("WX-21", CONDUCTOR.id)
    assert note.startswith(f"Main of wx/api is red in `check` at `{N}` (`failure`) after 1 re-run(s) of its failed "
                           "jobs: https://git.example/runs/77\n- `pages [1/2]` at step `Run the browser tests`; "
                           f"failed: {PAGES}\n  - FAILED {PAGES} - TimeoutError\n")
    assert "Waiting for main, red only in what is red there: wx/api#22." in note
    assert "Make sure main's red has an open issue." in note and "The match is by job, not by test" in note
    run(pol, led, board, forge, 13)
    forge.landed(23, 14, F, "WX-22")                            # the next merge is red too: the same red
    run(pol, led, board, forge, 15)
    assert len(board.woken) == 1 and rows(led) == [(rid, "red")] and led.get(rid).data["latest"] == F
    assert forge.reruns == [77]


def test_a_red_check_on_main_that_only_collects_other_jobs_names_each_red_job_and_how_it_ended(pol):
    """STK-3587: main's `check` only collects `lint`, `tests (1/2)`, `tests (2/2)` and `pages`, so its own log says only
    which went red. Read through the GitHub connection, the wake names `lint` cancelled at its time limit and
    `tests (2/2)` failed, each with its own step and log, under their names."""
    board, forge, led = People(), Main(), SQLiteLedger()
    forge.no_rerun = "no"
    forge.landed(21, 2, N, "WX-21")
    forge.main, forge.failed_jobs = {"check": "failure"}, ["check", "lint", "tests (2/2)"]
    _, gh = hub(routes=COLLECTED)
    collector_run(gh)
    forge.failures = gh.failures
    run(pol, led, board, forge, 10)
    (_, _, note), = board.woken
    assert note.split("\n")[1:5] == [
        "- `check` at step `test`; log tail: Run test | CHANGES: success | LINT: cancelled | TESTS: failure",
        "- `lint` cancelled (time limit) at step `Run lint`; log tail: Run scripts/check.sh lint | ok "
        "tests/publish_test.sh step 11 | error: The job running on runner GitHub Actions 3 has exceeded the maximum "
        "execution time of 15 minutes. | error: The operation was canceled.",
        "- `tests (2/2)` failure at step `Run tests`; failed: tests/test_gate.py::test_z",
        "  - FAILED tests/test_gate.py::test_z - AssertionError"]
    (rid, _), = rows(led)
    assert led.get(rid).data["failed"]["tests (2/2)"]["tests"] == ["tests/test_gate.py::test_z"]   # STK-4129: the
    #                                     forge's tail is one line joined by ` | `, whose `FAILED` lines were never read
    assert {j: f.get("ended") for j, f in led.get(rid).data["failed"].items()} == {
        "check": None, "lint": "cancelled (time limit)", "tests (2/2)": "failure"}


def test_stk_5557_a_red_that_stays_names_each_failed_test_with_its_failure_line(pol):
    """STK-5509 and STK-5555: main's red named `test_loops_edit_states...[tok-ann]` under `pages (4/6)` with no
    assertion, so an agent without CI's logs could not work a red that did not reproduce. The pytest line that names
    the test is kept and said under it, and the job's tail is not said again."""
    board, forge, led = People(), Main(), SQLiteLedger()
    forge.no_rerun = "no"
    loops = "tests/screens/test_loops.py::test_loops_edit_states_at_400_and_1280_px_light_and_dark[tok-ann]"
    forge.landed(21, 2, N, "WX-21")
    forge.main, forge.failed_jobs = {"check": "failure"}, ["pages (4/6)", "check"]
    forge.logs["pages (4/6)"] = (["Run pages"], f"Run scripts/check.sh pages 4/6 | FAILED {loops} - AssertionError: "
                                                "wrong[...] | 1 failed, 88 passed")
    run(pol, led, board, forge, 10)
    (_, _, note), = board.woken
    assert f"- `pages (4/6)` at step `Run pages`; failed: {loops}\n  - FAILED {loops} - AssertionError: wrong[...]\n" \
        in note and "log tail: Run scripts/check.sh pages" not in note
    (rid, _), = rows(led)
    assert led.get(rid).data["failed"]["pages (4/6)"]["failures"] == {loops: f"FAILED {loops} - AssertionError: "
                                                                             "wrong[...]"}


def test_stk_5557_a_job_record_without_failure_lines_shows_its_log_tail():
    """A row written before STK-5557 keeps `tests` and `tail` but no failure lines: its tail is said, as a job's that
    names no test; a record of neither stays a line of its own."""
    assert mainline._lines({"pages": {"steps": ["Run pages"], "tail": "FAILED a::b[x] - AssertionError: wrong",
                                      "tests": ["a::b[x]"]},
                            "lint": {"steps": ["Run lint"]}}) == [
        "- `lint` at step `Run lint`",
        "- `pages` at step `Run pages`; failed: a::b[x]; log tail: FAILED a::b[x] - AssertionError: wrong"]


def test_stk_5557_failure_lines_are_cut_and_kept_for_the_tests_a_report_names(pol):
    """Each line is kept once, its first, cut to WHY characters, for the first SHOWN tests in order; a log split by
    newlines or by the forge's ` | ` reads the same; without `test_line` nothing is kept."""
    long = "x" * 400
    text = " | ".join(f"FAILED t{i:02}::c - AssertionError: {long}" for i in range(12)) + "\nFAILED t00::c - again"
    got = mainline.failures_in(text, pol)
    assert list(got) == [f"t{i:02}::c" for i in range(mainline.SHOWN)]
    assert got["t00::c"] == f"FAILED t00::c - AssertionError: {long}"[:mainline.WHY]
    assert mainline.failures_in("FAILED a::b - E\nFAILED c::d - F", pol) == {"a::b": "FAILED a::b - E",
                                                                             "c::d": "FAILED c::d - F"}
    assert mainline.failures_in(text, SimpleNamespace(main=SimpleNamespace(test_line=None))) == {} and mainline.failures_in(None, pol) == {}


def test_a_forge_that_may_not_run_it_again_says_why_and_the_red_is_real_at_once(pol):
    board, forge, led = People(), Main(), SQLiteLedger()
    forge.no_rerun = "GitHub turned the re-run away: 403. It needs write access to actions"
    red_main(forge)
    run(pol, led, board, forge, 10)
    (rid, state), = rows(led)
    t, = [x for x in led.transitions(rid) if x.rule == "main.red"]
    assert state == "red" and "its re-run was turned away" in t.reason and "write access to actions" in t.reason
    assert len(board.woken) == 1 and ", and nothing could run it again" in board.woken[0][2]


def test_stk_4870_a_main_re_run_of_a_run_still_going_records_nothing_and_runs_once_it_has_ended(pol):
    """A re-run GitHub turns away because the run is still going (adapters.base RUN_GOING) is no red: nothing is
    recorded and nobody woken, and a later pass runs the failed jobs again once the run has ended."""
    from mandately.adapters.base import RUN_GOING

    class Going(Main):
        going = True

        def rerun_failed(self, repo, run):
            if self.going:
                raise NotStarted("fake-git", repo, f"run {run} is still going", kind=RUN_GOING)
            super().rerun_failed(repo, run)
    board, forge, led = People(), Going(), SQLiteLedger()
    red_main(forge)
    run(pol, led, board, forge, 10)
    assert [s for _, s in rows(led)] != ["red"] and forge.reruns == [] and board.woken == []
    assert [x.rule for r, _ in rows(led) for x in led.transitions(r) if x.rule == "main.red"] == []
    forge.going = False
    run(pol, led, board, forge, 11)
    assert forge.reruns == [77] and [s for _, s in rows(led)] == ["rerun"] and board.woken == []


def test_with_no_role_named_a_red_is_a_line_of_the_pass_once_and_a_health_finding(tmp_path):
    pol = rules(tmp_path, **{"  wake: {role: Conductor}": WAKE})
    board, forge, led = People(), Main(), SQLiteLedger()
    forge.no_rerun = "no"
    red_main(forge)
    r = run(pol, led, board, forge, 10)
    assert board.woken == [] and len([x for x in r.unchecked if x.startswith("Main of wx/api is red")]) == 1
    assert not [x for x in run(pol, led, board, forge, 11).unchecked if x.startswith("Main of")]
    f, = [x for x in health.check(pol, led, at(12), at(0)) if x.kind == "main"]
    assert f.count == 1 and f.data["red"][0]["check"] == "check"


# --- a job cancelled at its limit ------------------------------------------------------------------------------------
def test_a_cancelled_job_on_main_is_no_red_and_is_run_again_once(pol):
    """16:57Z and 18:37Z: `lint` cancelled at its 10-minute limit. The control plane read a cancelled job as no
    verdict (gate/gatekeeper.py:1773), so it held nothing; run again here, where a session did it by hand."""
    board, forge, led = People(), Main(), SQLiteLedger()
    forge.pr(22, 1, A)
    red_main(forge, "cancelled")
    forge.failed_jobs = ["lint", "check"]
    forge.red[A], forge.jobs[A] = ["check: failure"], ["check", "lint"]
    run(pol, led, board, forge, 10)
    (rid, state), = rows(led)
    assert state == "rerun" and forge.reruns == [77] and led.get(rid).data["verdict"] is None
    assert mainline.red("wx/api", led) == {}                    # no verdict: no change waits for it
    forge.main = {"check": "success"}
    run(pol, led, board, forge, 12)
    assert rows(led) == [(rid, "green")]                        # not a flake: nothing failed
    assert not [f for f in health.check(pol, led, at(13), at(0)) if f.kind == "main"]


def test_cancelled_twice_wakes_the_conductor(pol):
    board, forge, led = People(), Main(), SQLiteLedger()
    red_main(forge, "cancelled")
    run(pol, led, board, forge, 10)
    run(pol, led, board, forge, 12)
    assert rows(led)[0][1] == "red" and len(board.woken) == 1
    assert board.woken[0][2].startswith(f"Main of wx/api ended with no verdict in `check` at `{N}` (`cancelled`)")


# --- a flake again, the time limit, known red, the rows ---------------------------------------------------------------
def flake(pol, led, board, forge, sha: str, minutes: float) -> None:
    forge.landed(30 + int(minutes), minutes, sha, "WX-21")
    forge.main, forge.failed_jobs = {"check": "failure"}, ["pages [1/2]", "check"]
    forge.logs["pages [1/2]"] = (["Run the browser tests"], f"FAILED {PAGES} - TimeoutError")
    run(pol, led, board, forge, minutes + 1)
    forge.main = {"check": "success"}
    run(pol, led, board, forge, minutes + 2)


def test_a_second_flake_is_said_on_the_issue_the_rows_name_and_health_counts_both(tmp_path):
    pol = rules(tmp_path, **{"  flaky_days: 14": "  flaky: [{repo: api, check: 'pages*', issue: wx-9}]\n"
                                               "  flaky_days: 14"})
    board, forge, led = People(), Main(), SQLiteLedger()
    flake(pol, led, board, forge, N, 2)
    assert not [c for c in board.comments if c[0] == "WX-9"]    # once is counted, not said
    flake(pol, led, board, forge, F, 20)
    (issue, text, _), = [c for c in board.comments if c[0] == "WX-9"]
    assert issue == "WX-9" and text.startswith(f"`check` flaked on main of wx/api at `{F}`") and PAGES in text
    assert "That is 2 times in 14 days." in text and f"\n  - FAILED {PAGES} - TimeoutError" in text
    run(pol, led, board, forge, 30)
    assert len([c for c in board.comments if c[0] == "WX-9"]) == 1 and board.woken == []
    f, = [x for x in health.check(pol, led, at(31), at(0)) if x.kind == "main"]
    assert f.count == 2 and f.data["flaky"] == [{"repo": "wx/api", "check": "check", "times": 2, "tests": [PAGES]}]


def test_a_red_main_past_its_time_limit_asks_the_owner_offering_hold_alone_and_the_inbox_click_ends_its_asks(tmp_path):
    """STK-5602: STK-5600, 2026-12-12: the ask on a red main past its limit recommended moving the check out of `red`,
    which nobody can do on the board, and the owner's click on it in the Inbox wrote nothing. Its ask now says what
    moves it and offers `hold` alone: the Inbox shows that one word and no act, and the word, said on the issue as its
    button says it, closes the ask on the ledger, is recorded as done and ends the asks of the wait."""
    from mandately.cli import inbox
    pol = rules(tmp_path, **{"    red: {owner: owner, category: started}":
                             "    red: {owner: owner, timeout_h: 2, repeat_h: 1}"})
    board, forge, led = People(), Main(), SQLiteLedger()
    forge.no_rerun = "no"
    red_main(forge)
    run(pol, led, board, forge, 10)
    assert timeouts.late(pol, led, at(60)) == []
    w, = timeouts.late(pol, led, at(10 + 121))
    assert (w.row.kind, w.block, timeouts.issue_of(w.row)) == ("main", "main", "WX-21")
    ask = timeouts.ask_for(w, *timeouts.owners(w.row, pol, led), pol, at(10 + 121))
    assert ask.what.startswith("Main's check `check` in wx/api on WX-21 has waited 2 h") and ask.who == ["ann"]
    run(pol, led, board, forge, 10 + 121)
    ((ref, text, _),) = [c for c in board.comments if c[1].startswith("ASK")]
    assert ref == "WX-21" and "Nothing on the board moves it: it leaves `red` once the check is green on main." in text
    assert "- `hold`: nobody is asked about it again while it stays in `red`, and this ask closes\n" in text
    assert "Recommended: none (no reply moves it; `hold` only ends these asks)" in text and "move " not in text
    (ask,) = [r for r in led.rows(kind="ask") if r.data.get("timeout")]
    assert ask.data["timeout"]["replies"] == ["hold"] and ask.data["shape"]["move"] is None
    (item,) = [i for i in inbox.data(pol, led, person="ann", control_issue=None, now=at(140))["now"] if i.get("id") == ask.id]
    assert [(w["word"], w["issue"], w["primary"]) for w in item["words"]] == [("hold", "WX-21", False)]
    assert item["acts"] == []
    board.say(140, "hold")                      # the Inbox's button says its word on WX-21
    run(pol, led, board, forge, 141)
    ask = led.get(ask.id)
    assert (ask.state, ask.data["took"], ask.data["by"]) == ("answered", "hold", "ann") and ask.data["acted"]
    assert [t.reason for t in led.transitions(ask.id) if t.rule == timeouts.REPLIED] == [
        f"ann replied `hold`: nobody is asked again about main's check `check` in wx/api on WX-21 while it stays in "
        "`red`."]
    run(pol, led, board, forge, 10 + 121 + 70)  # past `repeat_h`: no second ask
    assert len([c for c in board.comments if c[1].startswith("ASK")]) == 1


def test_a_check_listed_as_known_red_is_never_a_row(tmp_path):
    pol = rules(tmp_path)
    d = tmp_path / ".mandately"
    (d / "sensitive.yml").write_text((d / "sensitive.yml").read_text() +
                                     "\nknown_red:\n  - {repo: api, check: check, issue: wx-9}\n")
    board, forge, led = People(), Main(), SQLiteLedger()
    red_main(forge)
    run(policy.load(d), led, board, forge, 10)
    assert rows(led) == [] and forge.reruns == []


def test_a_red_main_row_whose_check_can_no_longer_pass_there_closes_with_the_incident(tmp_path):
    """A row closes when its check passes on main. A check taken out of main's required checks (renamed in branch
    protection, or the last one but the merge check), listed as known red after it went red, or of a repository no
    longer watched never passes there again: its row stayed red, so main stayed red for every change that waits, the
    incident never closed and its minutes kept growing. While what main requires cannot be read, the checks are those
    that reported, and one that has not reported yet at a new head may still: its row stays. Such a close is no pass:
    a change red in the check's failed tests must not spend its one run after a fix on it (core.integrator `fixed`)."""
    rid = f"main:wx/api/check@{N[:12]}"
    for gone in ("renamed", "emptied", "known_red", "unwatched"):
        pol = rules(tmp_path / gone)
        board, forge, led = People(), Main(), SQLiteLedger()
        red_main(forge)
        run(pol, led, board, forge, 10)
        run(pol, led, board, forge, 12)                         # red after its re-run: a row and an incident
        assert rows(led) == [(rid, "red")] and mainline.incidents(led)[0].closed is None
        forge.landed(23, 40, F, "WX-22")
        if gone == "renamed":                                   # main now requires `build`, but while that cannot be
            forge.main, forge.required = {"build": "success"}, False    # read, `check` may yet report at the head
            run(pol, led, board, forge, 30)
            assert rows(led) == [(rid, "red")]
            forge.required = True
        elif gone == "emptied":                                 # main requires the merge check alone
            forge.main = {}
        elif gone == "known_red":                               # `check` stays red, and the team lists it
            d = tmp_path / gone / ".mandately"
            (d / "sensitive.yml").write_text((d / "sensitive.yml").read_text() +
                                             "\nknown_red:\n  - {repo: api, check: check, issue: wx-9}\n")
            pol = policy.load(d)
        else:                                                   # wx/api is no longer one of the watched repositories
            forge.repos = []
        run(pol, led, board, forge, 40)
        row = led.get(rid)
        assert (row.state, row.closed) == ("green", at(40)) and mainline.red("wx/api", led) == {}, gone
        [inc] = mainline.incidents(led)
        assert (inc.closed, inc.data["red_min"]) == (at(40), 30), gone
        assert mainline.red_minutes(led, at(0), at(60)) == {"wx/api": 30}, gone
        assert PAGES in {t for f in row.data["failed"].values() for t in f["tests"]}, gone
        assert integrator.fixed("wx/api", "wx/api#9", [PAGES], at(20), pol, led) is None, gone


SAME_CHECK = "    - {when: [not own_change], then: same_check, why: an agent's change red only where main is red}\n"


def test_the_rows_are_checked_and_a_pack_without_them_reads_nothing(tmp_path):
    assert rules(tmp_path / "a").main.rerun == 1
    for old, new, word in (("  rerun: 1 ", "  rerun: -1 ", "rerun"), ("then: same_check, why", "then: all, why", "holds"),
                           ("    green: {terminal: true, category: completed}", "    green: {}", "terminal")):
        with pytest.raises(policy.PolicyError, match=word):
            rules(tmp_path / word, **{old: new})
    pol = rules(tmp_path / "off", **{SAME_CHECK: ""})        # only the catch-all: main holds nothing
    board, forge, led = People(), Main(), SQLiteLedger()
    forge.pr(22, 1, A)
    red_main(forge)
    forge.red[A], forge.jobs[A] = ["check: failure"], ["check", "pages [1/2]"]
    run(pol, led, board, forge, 10)
    assert [(ref, who) for ref, who, _ in board.woken] == [("WX-22", LANDER.id)]     # main holds nothing


# --- a red main is an incident and a notice (STK-3765) ---------------------------------------------------------------
# 2026-11-16: this repository's own main was red from 09:09 to 14:39 UTC (clock-bound tests, then lint over its
# time limit); fixes were filed by 10:00 and each waited for a release, a slot, an `expedite` word and a go, and no
# person was told main was red.
INCIDENT_ROW = ('    - {when: [red], then: sev 2, why: "main stayed red after its re-runs: a change red in the same checks '
                'waits for it"}\n')


def tell(pol, led, chat, minutes: float, conf: notify.Settings | None = None) -> None:
    """The pass's notices, as the watch pushes them at the end of its pass."""
    notify.run([chat], conf or notify.Settings(), pol, led, at(minutes), True)


def test_a_red_main_that_stays_is_one_incident_and_one_notice_and_green_closes_it_with_its_minutes(pol):
    board, forge, led, chat = People(), Main(), SQLiteLedger(), Chat()
    red_main(forge)
    run(pol, led, board, forge, 10)                             # red, run again: a flake or not is not known yet
    tell(pol, led, chat, 10)
    assert mainline.incidents(led) == [] and chat.got == []
    run(pol, led, board, forge, 12)                             # red again: the red is real, within this pass
    tell(pol, led, chat, 12)
    [inc] = mainline.incidents(led)
    assert (inc.id, inc.state, inc.opened) == (f"incident:main:wx/api@{at(10).isoformat()}", "open", at(10))
    assert inc.data["severity"] == "sev 2" and inc.data["repo"] == "wx/api" and inc.data["of"] == "main"
    assert [t.rule for t in led.transitions(inc.id)] == ["main.incident"]
    [n] = chat.got
    assert (n.kind, n.key) == ("incident.opened", f"incident.opened:{inc.id}:0")
    assert n.text.splitlines()[:3] == [
        "Incident: main of wx/api is red (sev 2, main) since 16 November 2026 09:10 UTC.",
        f"- `check` ended `failure` at {N[:7]}: https://git.example/runs/77",
        "  - `pages [1/2]` at step `Run the browser tests`: "
        f"FAILED {PAGES} - TimeoutError / 1 failed, 395 passed"]
    assert "Set the metadata `fixes_main` to wx/api on the issue that fixes it." in n.text
    assert "Set its metadata `fixes_main` to wx/api" in board.woken[0][2]     # the role woken hears it too
    for minute in (13, 20):                                     # still red, a later commit too: one incident, one push
        run(pol, led, board, forge, minute)
        tell(pol, led, chat, minute)
    assert len(mainline.incidents(led)) == 1 and len(chat.got) == 1
    assert incidents_rows_are_not_alerts(led)

    forge.landed(23, 40, F, "WX-22")                            # green at a later commit
    forge.main = {"check": "success"}
    run(pol, led, board, forge, 40)
    tell(pol, led, chat, 40)
    inc = led.get(inc.id)
    assert (inc.state, inc.outcome, inc.closed, inc.data["red_min"]) == ("closed", "green", at(40), 30)
    assert list(led.transitions(inc.id))[-1].reason == "Main of wx/api is green again: 30 minutes red."
    assert [n.kind for n in chat.got] == ["incident.opened", "incident.resolved"]
    assert chat.got[1].text == (f"Resolved: main of wx/api is green again (sev 2, main) at {F[:7]}, 30 minutes after "
                                "it went red at 16 November 2026 09:10 UTC.")
    for minute in (41, 50):
        run(pol, led, board, forge, minute)
        tell(pol, led, chat, minute)
    assert len(chat.got) == 2                                   # once
    assert mainline.red_minutes(led, at(0), at(60)) == {"wx/api": 30}
    assert mainline.red_minutes(led, at(30), at(60)) == {"wx/api": 10}


def incidents_rows_are_not_alerts(led) -> bool:
    """An incident of a red main is no alert's: core.incidents (and DORA, which reads it) never sees it."""
    from mandately.core import incidents
    return incidents.incidents(led) == [] and len(list(led.rows(kind="incident"))) == 1


def test_the_rows_alone_change_the_incident_its_severity_and_its_route(tmp_path):
    """Each part of the alert is a row: what opens it and its severity (lifecycle.yml `main.incident`), and whether the
    chat is told (connections.yml `notify`). Opened at the first red, as `sev 3`, and held by a rule: nothing pushed."""
    pol = rules(tmp_path, **{INCIDENT_ROW: '    - {when: [rerunning], then: sev 3, why: "told at the first red"}\n'
                                           + INCIDENT_ROW})
    board, forge, led, chat = People(), Main(), SQLiteLedger(), Chat()
    red_main(forge)
    run(pol, led, board, forge, 10)
    [inc] = mainline.incidents(led)
    assert inc.data["severity"] == "sev 3" and inc.data["checks"][0]["state"] == "rerun"
    held = notify.settings({"rules": [{"id": "main-hold", "when": ["kind_incident.*"], "then": "hold",
                                       "match": ", main\\)", "why": "the board holds it"}]})
    tell(pol, led, chat, 10, held)
    assert chat.got == [] and json.loads(led.marks("notify:")[f"notify:chat:incident.opened:{inc.id}:0"])["state"] \
        == "held"
    run(pol, led, board, forge, 12)                             # red after its re-run: the next row, sev 2
    assert led.get(inc.id).data["severity"] == "sev 2" and len(mainline.incidents(led)) == 1

    off = rules(tmp_path / "off", **{INCIDENT_ROW: "", '    - {when: [no_verdict], then: sev 2': '    - {when: '
                                     '[no_verdict], then: none'})
    led = SQLiteLedger()
    red_main(forge := Main())
    for minute in (10, 12):
        run(off, led, People(), forge, minute)
    assert mainline.incidents(led) == [] and rows(led)[0][1] == "red"      # the red stands; no incident
    with pytest.raises(policy.PolicyError, match="main.incident: the last row catches all"):
        rules(tmp_path / "bad", **{'    - {when: [], then: none, why: "main is green': '    - {when: [red], then: '
                                   'none, why: "main is green'})


def test_the_issue_that_fixes_a_red_main_is_expedite_by_its_row(tmp_path):
    """selection.yml `class` reads `fixes_red_main`: the issue, one above it or an open one under it names the red
    main's repository in the metadata `fixes_main`. With the row it is expedite, so the admission's A13 row admits it
    outside the WIP and its asks reach a person at once (lifecycle.yml `asks.reach` `expedite`); once main is green it
    is standard again."""
    from mandately.core import asks, engine
    from mandately.core.events import Event
    led = SQLiteLedger()
    pol = rules(tmp_path)
    for key, md in (("WX-30", {}), ("WX-31", {"fixes_main": "api"}), ("WX-32", {})):
        engine.apply(Event("board", "issue.created", at(1), key, Actor("ann", "Ann"),
                           {"title": f"{key} work", "metadata": md, **({"parent": "WX-30"} if key == "WX-31" else {})}),
                     pol, led)
    table = {"class": [{"when": ["fixes_red_main"], "then": "expedite", "why": "the fix of a red main"},
                       {"when": [], "then": "standard", "why": "the default"}]}

    def klass(key):
        return selection.class_of(table, selection.issue_facts(key, at(5), pol, led, {}))[0]
    assert [klass(k) for k in ("WX-30", "WX-31", "WX-32")] == ["standard"] * 3      # main is green: nothing to fix
    led.put(Row(id="incident:main:wx/api@x", kind="incident", state="open", opened=at(2), updated=at(2),
                data={"of": "main", "source": "main", "repo": "wx/api", "severity": "sev 2"}))
    assert [klass(k) for k in ("WX-30", "WX-31", "WX-32")] == ["expedite", "expedite", "standard"]  # a sub-issue names it
    row = led.get("board:WX-30")
    row.data["admission"] = {"verdict": "admit", "class": "expedite"}                # as core.dispatch keeps it
    led.put(row)
    ask = asks.Ask(ref="WX-31", needs="go", who=["ann"], what="go?", why="held path", move=("go", "it merges"),
                   recommended="go", options=[], if_no_answer="it waits")
    assert asks.facts(pol, ask, led, ["expedite"])["expedite"] is True
    inc = led.get("incident:main:wx/api@x")
    inc.closed = at(9)
    led.put(inc)
    assert klass("WX-31") == "standard"


def test_the_fix_row_is_a_row_of_a_teams_selection_yml(tmp_path):
    """The same row in a team's own selection.yml (the pinned team rules, with the row the team adds): the schema takes
    the fact, and the class the admission reads is expedite while main is red."""
    import yaml
    from conftest import private_pack
    from mandately.core import engine
    from mandately.core.events import Event
    d = tmp_path / ".mandately"
    shutil.copytree(private_pack(), d)
    doc = yaml.safe_load((d / "selection.yml").read_text())
    doc["class"].insert(0, {"when": ["fixes_red_main"], "then": "expedite", "why": "it fixes a red main"})
    (d / "selection.yml").write_text(yaml.safe_dump(doc, sort_keys=False))
    pol, led = policy.load(d), SQLiteLedger()
    engine.apply(Event("board", "issue.created", at(1), "WX-40", Actor("ann", "Ann"),
                       {"title": "WX-40 work", "metadata": {"fixes_main": "wx/api"}}), pol, led)
    led.put(Row(id="incident:main:wx/api@x", kind="incident", state="open", opened=at(2), updated=at(2),
                data={"of": "main", "source": "main", "repo": "wx/api", "severity": "sev 2"}))
    facts = selection.issue_facts("WX-40", at(5), pol, led, pol.selection.get("params") or {})
    assert selection.class_of(pol.selection, facts)[0] == "expedite"
    doc["class"][0]["when"] = ["fixes_red_main_now"]                    # a fact the table does not have: refused
    (d / "selection.yml").write_text(yaml.safe_dump(doc, sort_keys=False))
    with pytest.raises(policy.PolicyError, match="facts of class"):
        policy.load(d)


# --- the GitHub connection's reads -----------------------------------------------------------------------------------
def job(i: int, name: str, conclusion: str | None, run: int = 77) -> dict:
    return {"id": i, "name": name, "status": "completed" if conclusion else "in_progress", "conclusion": conclusion,
            "details_url": f"https://github.com/wx/api/actions/runs/{run}/job/{i}", "app": {"slug": "github-actions"}}


def github(runs: list[dict], flows: list[dict] | None = None):
    repo, forge = connect()
    repo.fake.routes.update({
        "/repos/wx/api/commits/main": {"sha": M, "parents": []},
        "/repos/wx/api/rules/branches/main": [],
        "/repos/wx/api/branches/main/protection/required_status_checks": {
            "contexts": ["check", "mandately/merge-check"]},
        f"/repos/wx/api/commits/{M}/status": {"statuses": []},
        f"/repos/wx/api/commits/{M}/check-runs": lambda q: {"check_runs": runs},
        "/repos/wx/api/actions/runs": {"workflow_runs": flows or [{"id": 77, "event": "push"}]}})
    return repo, forge


def test_github_reads_what_main_requires_its_run_and_the_jobs_that_did_not_pass():
    runs = [job(1, "lint", "cancelled"), job(2, "tests [1/2]", "success"), job(3, "check", "failure")]
    repo, forge = github(runs)
    got = forge.main_checks("wx/api")
    assert got == {"sha": M, "checks": {"check": {"state": "failure", "run": 77, "jobs": ["check", "lint"],
                                                  "url": "https://github.com/wx/api/actions/runs/77/job/3"}},
                   "required": True}
    forge.rerun_failed("wx/api", 77)
    assert repo.fake.sent[-1][:2] == ("POST", "/repos/wx/api/actions/runs/77/rerun-failed-jobs")
    assert forge.red_jobs("wx/api", M) == ["check", "lint"]
    runs += [job(4, "lint", None), job(5, "check", None)]       # the re-run: a new attempt of each failed job
    assert forge.main_checks("wx/api")["checks"]["check"]["state"] == "running"
    runs[3:] = [job(4, "lint", "success"), job(5, "check", "success")]
    assert forge.main_checks("wx/api")["checks"]["check"] == {"state": "success", "run": None, "jobs": [],
                                                              "url": "https://github.com/wx/api/actions/runs/77/job/5"}
    n = len(repo.fake.calls)
    assert forge.main_checks("wx/api")["checks"]["check"]["state"] == "success"     # green: kept for the head
    assert len(repo.fake.calls) == n + 1


def test_github_says_main_checks_are_only_those_that_reported_while_what_main_requires_cannot_be_read():
    """Branch protection is an admin's to read. Without it, main's checks are those that reported at its head, so a
    required check that has not started yet is missing from them, not gone: core.mainline closes no row for it."""
    repo, forge = github([job(1, "build", "success")])
    del repo.fake.routes["/repos/wx/api/branches/main/protection/required_status_checks"]
    got = forge.main_checks("wx/api")
    assert (list(got["checks"]), got["required"]) == (["build"], False)


def test_github_names_the_runs_behind_a_changes_red_checks_each_once():
    """STK-3609: the runs whose failed jobs a red change's one fresh run starts again, by the latest attempt of each
    check: a check green on its re-run, a check still running and a name with no check run have none."""
    runs = [job(1, "lint", "cancelled"), job(2, "check", "failure"), job(3, "e2e", "failure", run=79),
            job(4, "e2e", "success", run=79), job(5, "pages", None, run=80), job(6, "tests", "failure", run=81)]
    _, forge = github(runs)
    assert forge.red_runs("wx/api", M, ["check", "lint", "e2e", "pages", "ci/status"]) == [77]
    assert forge.red_runs("wx/api", M, ["tests", "check"]) == [77, 81]


def test_a_run_dispatched_by_hand_on_main_is_a_trial_and_says_nothing():
    runs = [job(1, "check", "success"), job(2, "check", "failure", run=78)]
    _, forge = github(runs, [{"id": 77, "event": "push"}, {"id": 78, "event": "workflow_dispatch"}])
    assert forge.main_checks("wx/api")["checks"]["check"]["state"] == "success"


def test_a_token_that_may_not_run_main_again_is_turned_away_with_what_it_needs():
    repo, forge = github([])
    repo.fake.routes[("POST", "/repos/wx/api/actions/runs/77/rerun-failed-jobs")] = None
    orig = repo.fake.__call__

    def refuse(method, url, headers, body):
        if method == "POST" and url.endswith("/rerun-failed-jobs"):
            return 403, {}, b'{"message": "Resource not accessible by integration"}'
        return repo.fake(method, url, headers, body)
    forge.http.transport = refuse
    with pytest.raises(NotStarted, match="write access to actions") as got:
        forge.rerun_failed("wx/api", 77)
    assert orig
    assert isinstance(got.value, Unpermitted) and got.value.permission == "actions: write"     # STK-4125: a person's
    assert (got.value.url, got.value.how) == ("https://github.com/wx/api/actions/runs/77",
                                              ["gh run rerun 77 --failed --repo wx/api"])


def test_stk_4125_a_main_re_run_the_app_may_not_make_names_the_run_and_the_command_a_person_runs(pol):
    class NoActions(Main):
        def rerun_failed(self, repo, run):
            raise Unpermitted("fake-git", f"the re-run of {repo}'s run {run}", "actions: write", "403",
                              how=[f"gh run rerun {run} --failed --repo {repo}"],
                              url=f"https://git.example/{repo}/actions/runs/{run}")
    board, forge, led = People(), NoActions(), SQLiteLedger()
    red_main(forge)
    run(pol, led, board, forge, 10)
    (rid, state), = rows(led)
    t, = [x for x in led.transitions(rid) if x.rule == "main.red"]
    assert state == "red" and ("the git connection may not run it again without `actions: write`: a person re-runs it "
                               "at https://git.example/wx/api/actions/runs/77 (`gh run rerun 77 --failed --repo "
                               "wx/api`)") in t.reason


# --- a merged change's verdict on main's exact tree (STK-5601) -------------------------------------------------------
# 2026-12-12: a team's main went red in `compiler`; the fix merged at 21:00 on a tree its pull request's run had
# passed at 20:50, but its CI does not run on a push to main, so the red stood to its 2-hour limit and asked the owner.
X = "e" * 40                                                    # the head of the fix's pull request, #22
P0 = "9" * 40                                                   # main before the fix merged
LENT_LIMIT = {"    red: {owner: owner, category: started}": "    red: {owner: owner, timeout_h: 2}"}


class Lent(Main):
    """Main's stand-in forge where a check that never reported at main's head (`expected`) carries the verdict the
    merged change #22 had on main's exact tree (`lent`: name -> (state, run)), as the GitHub connection gives it."""

    def __init__(self) -> None:
        super().__init__()
        self.lent: dict[str, tuple[str, int]] = {}

    def main_checks(self, repo):
        got = super().main_checks(repo)
        for n, (state, run_id) in self.lent.items():
            if got["checks"].get(n, {}).get("state") == "expected":
                got["checks"][n] = {"state": state, "run": None, "url": f"https://git.example/runs/{run_id}",
                                    "jobs": list(self.failed_jobs) if state != "success" else [],
                                    "from": {"change": 22, "sha": X, "run": run_id}}
        return got


def fixed_by_day(tmp_path, lent: tuple[str, int] | None):
    """Main red in `check` at N from minute 10, real at once; the fix WX-22 merges at minute 50 as F and main's own CI
    never reports there."""
    pol = rules(tmp_path, **LENT_LIMIT)
    board, forge, led = People(), Lent(), SQLiteLedger()
    forge.no_rerun = "no"
    red_main(forge)
    run(pol, led, board, forge, 10)
    forge.landed(22, 50, F, "WX-22")
    forge.main = {"check": "expected"}
    forge.lent = {"check": lent} if lent else {}
    return pol, board, forge, led


def test_stk_5601_main_s_red_closes_at_the_fix_s_merge_on_its_green_on_main_s_exact_tree_and_asks_nobody(tmp_path):
    pol, board, forge, led = fixed_by_day(tmp_path, ("success", 91))
    rid = f"main:wx/api/check@{N[:12]}"
    assert led.get(rid).state == "red" and len(mainline.incidents(led)) == 1
    run(pol, led, board, forge, 60)
    row = led.get(rid)
    assert (row.state, row.outcome, row.closed) == ("green", "green", at(60))
    assert list(led.transitions(rid))[-1].reason == (
        f"`check` is green on main at {F[:7]}, after {N[:7]}: pull request #22 (WX-22) passed it at its head "
        f"{X[:7]} in run 91, on main's exact tree, and main has no run of its own there.")
    assert row.data["from"] == {"change": 22, "sha": X, "run": 91}
    assert timeouts.late(pol, led, at(10 + 121)) == []                  # no owner ask at the time limit
    [inc] = mainline.incidents(led)
    assert (inc.state, inc.closed) == ("closed", at(60))


def test_stk_5601_red_on_main_s_exact_tree_is_red_and_runs_no_merged_change_again(tmp_path):
    pol, board, forge, led = fixed_by_day(tmp_path, ("failure", 92))
    run(pol, led, board, forge, 60)
    rid = f"main:wx/api/check@{N[:12]}"
    row = led.get(rid)
    assert (row.state, row.closed, row.data["latest"]) == ("red", None, F) and forge.reruns == []
    assert [w for w in timeouts.late(pol, led, at(10 + 121)) if w.row.id == rid]

    board2, forge2, led2 = People(), Lent(), SQLiteLedger()     # no red before: the lent red opens one, real at once
    forge2.landed(22, 50, F, "WX-22")
    forge2.main, forge2.failed_jobs, forge2.lent = {"check": "expected"}, ["check"], {"check": ("failure", 92)}
    forge2.logs["check"] = (["Run the tests"], "FAILED tests/test_x.py::test_y - AssertionError")
    run(pol, led2, board2, forge2, 60)
    (rid2, state), = rows(led2)
    assert (rid2, state) == (f"main:wx/api/check@{F[:12]}", "red") and forge2.reruns == []
    assert led2.get(rid2).data["failed"]["check"]["steps"] == ["Run the tests"] and forge2.read[0][0] == X
    t, = [x for x in led2.transitions(rid2) if x.rule == "main.red"]
    assert t.reason == (f"`check` is red on main at {F[:7]}: pull request #22 (WX-22) ended it `failure` at its head "
                        f"{X[:7]} in run 92, on main's exact tree, and main has no run of its own there.")


def test_stk_5601_a_merge_on_another_tree_lends_nothing_and_the_red_waits_for_main_s_own_run(tmp_path):
    pol, board, forge, led = fixed_by_day(tmp_path, None)
    run(pol, led, board, forge, 60)
    rid = f"main:wx/api/check@{N[:12]}"
    assert (led.get(rid).state, led.get(rid).closed) == ("red", None)
    forge.main = {"check": "success"}                           # the next scheduled run on main
    run(pol, led, board, forge, 300)
    assert (led.get(rid).state, led.get(rid).closed) == ("green", at(300))


def test_stk_5601_main_s_own_run_decides_over_a_lent_green(tmp_path):
    pol, board, forge, led = fixed_by_day(tmp_path, ("success", 91))
    run(pol, led, board, forge, 60)
    assert led.get(f"main:wx/api/check@{N[:12]}").state == "green"
    forge.main, forge.failed_jobs = {"check": "failure"}, ["check"]     # main's own run at F ends red
    run(pol, led, board, forge, 300)
    assert (f"main:wx/api/check@{F[:12]}", "red") in rows(led)


def lender(runs_at_x: list[dict], tree: str = "t-1", holds: str = "ahead", runs_at_m: list[dict] | None = None):
    """The GitHub connection where main's head M is the merge of pull request #22 (head X) onto P0, M's tree `t-1`,
    X's `tree`, and X `holds` P0 as GitHub's compare says it (`ahead`: X holds it, `diverged`: it does not)."""
    at_m = runs_at_m if runs_at_m is not None else []
    repo, forge = github(at_m)
    repo.fake.routes.update({
        "/repos/wx/api/commits/main": {"sha": M, "parents": [{"sha": P0}], "commit": {"tree": {"sha": "t-1"}}},
        f"/repos/wx/api/commits/{M}/pulls": [{"number": 22, "merged_at": "2026-12-12T21:00:00Z",
                                              "merge_commit_sha": M, "base": {"ref": "main"}, "head": {"sha": X}}],
        f"/repos/wx/api/git/commits/{X}": {"sha": X, "tree": {"sha": tree}},
        f"/repos/wx/api/compare/{P0}...{X}": {"status": holds},
        f"/repos/wx/api/commits/{X}/status": {"statuses": []},
        f"/repos/wx/api/commits/{X}/check-runs": lambda q: {"check_runs": runs_at_x}})
    return repo, forge, at_m


def test_github_lends_a_check_with_no_verdict_at_main_s_head_the_merged_change_s_on_main_s_exact_tree():
    repo, forge, at_m = lender([job(7, "check", "success", run=91)])
    got = forge.main_checks("wx/api")["checks"]["check"]
    assert got == {"state": "success", "run": None, "jobs": [], "url": "https://github.com/wx/api/actions/runs/91/job/7",
                   "from": {"change": 22, "sha": X, "run": 91}}
    n = len([p for p in repo.fake.paths() if p.endswith("/pulls")])
    at_m.append(job(8, "check", "failure", run=95))             # main's own run reports at M: it decides
    got = forge.main_checks("wx/api")["checks"]["check"]        # a lent green was not kept for the head
    assert (got["state"], got["run"], "from" in got) == ("failure", 95, False)
    assert len([p for p in repo.fake.paths() if p.endswith("/pulls")]) == n     # the lender is read once a head


def test_github_reads_again_a_merge_github_has_not_linked_to_its_pull_request_yet():
    repo, forge, _ = lender([job(7, "check", "success", run=91)])
    pulls = f"/repos/wx/api/commits/{M}/pulls"
    linked, answers = repo.fake.routes[pulls], [[]]
    repo.fake.routes[pulls] = lambda q: answers[-1]
    assert forge.main_checks("wx/api")["checks"]["check"]["state"] == "expected"     # no link yet: nothing lent
    answers.append(linked)                                      # GitHub links the merge to #22 by the next pass
    got = forge.main_checks("wx/api")["checks"]["check"]
    assert (got["state"], got["from"]) == ("success", {"change": 22, "sha": X, "run": 91})
    assert len([p for p in repo.fake.paths() if p.endswith("/pulls")]) == 2


def test_github_lends_a_red_with_no_run_to_start_again_and_its_failed_jobs():
    _, forge, _ = lender([job(7, "check", "failure", run=92), job(6, "lint", "failure", run=92)])
    got = forge.main_checks("wx/api")["checks"]["check"]
    assert (got["state"], got["run"], got["jobs"], got["from"]) == (
        "failure", None, ["check", "lint"], {"change": 22, "sha": X, "run": 92})


@pytest.mark.parametrize("tree, holds", [("t-2", "ahead"), ("t-1", "diverged")])
def test_github_lends_nothing_from_a_change_whose_run_may_have_checked_another_tree(tree, holds):
    """Another tree (a merge queue), or a head that lacks main's commit before the merge (a squash onto a moved main:
    its run merged an older main in), proves nothing."""
    repo, forge, _ = lender([job(7, "check", "success", run=91)], tree=tree, holds=holds)
    for _ in range(2):
        assert forge.main_checks("wx/api")["checks"]["check"] == {"state": "expected", "run": None, "url": None,
                                                                  "jobs": []}
    assert len([p for p in repo.fake.paths() if p.endswith("/pulls")]) == 1   # a proof that failed is read once a head
