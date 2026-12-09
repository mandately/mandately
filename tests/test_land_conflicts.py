"""A change whose checks never started because it does not merge onto its base (STK-3042): GitHub runs a pull request's
checks on its merge with the base, so a change in conflict gets none, and its required checks stay `expected`. Before,
the Integrator read that as a check not green yet and waited: two land changes sat in conflict for an hour with no
restack, no wake and no note. Now a change that passed its merge check and none of whose required checks started is
asked about once for its head, CHECKS_GRACE after it passed: brought up to date when it merges cleanly and being behind
is why (a clean restack), else, in conflict, one recovery job for the agent that may build, naming the files changed
on both sides; neither, it is said on its issue, waking that agent (STK-4125). A person's own change stays theirs
(core.integrator `person_of`): said on its issue, nobody woken.

The control plane's rule for land PRs: `held.stale` restacked a land PR main had moved past, 10 minutes on, at most 3
times, by a rebase with lease (policy/lifecycle.yml 615, cp-land's `land.py restack`, tools/land.py 443-470), and a
conflict was retried at 30 minutes, the restack then the Integrator (lifecycle.yml 617), its stall at 90 waking the
Conductor (616).

Through `watch.run_once` on test_integrator_shipper.py's board and forge, a Lander on the board: WX-22's change is
class D and passes its merge check as soon as it is read."""
from __future__ import annotations

import shutil

import pytest

from mandately.core import policy
from mandately.core.ledger import SQLiteLedger
from test_integrator_shipper import A, ANN, LANDER, PACKS, Builders, Forge, run_lander
from test_integrator_shipper import pol as ship_pol  # noqa: F401 - the rules fixture

pol = ship_pol
UNSTARTED = ["ci: expected", "lint: expected"]


class Asked(Forge):
    """The forge, counting each time it is asked to bring a change up to date."""

    def __init__(self) -> None:
        super().__init__()
        self.asked: list[str] = []

    def update_branch(self, repo, number, sha):
        self.asked.append(sha)
        return super().update_branch(repo, number, sha)


def test_a_change_whose_checks_never_started_for_a_conflict_wakes_the_builder_once(pol):  # noqa: F811
    board, forge, led = Builders(), Asked(), SQLiteLedger()
    forge.pr(22, 1, A)
    forge.red[A] = list(UNSTARTED)
    forge.conflict[A] = ["src/x.py", "src/y.py"]
    run_lander(pol, led, board, forge, 10)                  # passed now: inside the grace, it may still start
    assert board.woken == [] and forge.asked == []
    run_lander(pol, led, board, forge, 10 + pol.unstarted_after.total_seconds() / 60 + 1)
    assert [(ref, who) for ref, who, _ in board.woken] == [("WX-22", LANDER.id)] and forge.merged == []
    assert board.woken[0][2].startswith(f"wx/api#22 conflicts with its base branch at `{A}`.")
    assert "Changed on both sides since it left its base: `src/x.py`, `src/y.py`." in board.woken[0][2]
    assert [t.rule for t in led.transitions("git:wx/api#22") if t.rule.startswith("integrator.")] == \
        ["integrator.recovery"]
    run_lander(pol, led, board, forge, 40)
    assert len(board.woken) == 1 and forge.asked == [A]    # once for its head


def test_a_clean_change_behind_its_base_whose_checks_never_started_is_brought_up_to_date(pol):  # noqa: F811
    board, forge, led = Builders(), Asked(), SQLiteLedger()
    forge.pr(22, 1, A)
    forge.red[A] = list(UNSTARTED)
    forge.behind.add(A)
    run_lander(pol, led, board, forge, 10)
    run_lander(pol, led, board, forge, 25)
    assert forge.updates == [(22, A)] and board.woken == []
    assert [t.rule for t in led.transitions("git:wx/api#22") if t.rule.startswith("integrator.")] == \
        ["integrator.updated"]


def test_stk_4125_a_head_with_no_run_past_the_limit_says_so_on_its_issue_and_wakes_its_builder_once(pol):  # noqa: F811
    """mandately#433 (STK-3765 item 11): retargeted to main and marked ready, it got no run of its checks, since CI runs
    on opened, synchronize and reopened only, and it sat about 6 hours while the merge check named nothing. A change
    neither behind its base nor in conflict, whose required checks never reported `change.unstarted_after_min` after
    it passed and whose forge started no run, is said on its issue once for its head, waking its builder."""
    board, forge, led = Builders(), Asked(), SQLiteLedger()
    forge.pr(22, 1, A)
    forge.red[A] = list(UNSTARTED)
    run_lander(pol, led, board, forge, 10)
    assert board.woken == []                                # inside the limit: it may still start
    for n in (25, 30, 35):
        run_lander(pol, led, board, forge, n)
    assert forge.asked == [A] and forge.updates == [] and forge.merged == []
    [(ref, who, text)] = board.woken                        # once for its head
    assert (ref, who) == ("WX-22", LANDER.id)
    assert text.startswith(f"wx/api#22 has no run of its checks at `{A}`: none of the checks its base requires "
                           "reported 10 minutes after its merge check passed, and the forge started no run there.\n")
    assert "A new commit on its branch starts them" in text
    assert [t.rule for t in led.transitions("git:wx/api#22") if t.rule.startswith("integrator.")] == \
        ["integrator.no_run"]
    waits = led.get("git:wx/api#22").data["judged"]["waits"]
    assert (waits["why"], waits["detail"]) == ("no_run", "no run of its checks 10 minutes after it passed")
    forge.push(22, 36, "b" * 40)                            # a new head: asked about again, once its limit passes
    forge.red["b" * 40] = list(UNSTARTED)
    run_lander(pol, led, board, forge, 40)
    run_lander(pol, led, board, forge, 60)
    assert len(board.woken) == 2 and board.woken[1][2].startswith("wx/api#22 has no run of its checks at `bbbbbbb")


def test_stk_4125_a_persons_own_head_with_no_run_is_said_on_its_issue_once_and_wakes_nobody(pol):  # noqa: F811
    board, forge, led = Builders(), Asked(), SQLiteLedger()
    forge.pr(22, 1, A)
    forge.open[22]["author"] = ANN                          # ann's own change: never updated, nobody woken
    forge.red[A] = list(UNSTARTED)
    for n in (10, 25, 30):
        run_lander(pol, led, board, forge, n)
    assert forge.asked == [] and board.woken == [] and forge.updates == []
    [said] = [(ref, text) for ref, text, _ in board.comments if "has no run of its checks" in text]
    assert said[0] == "WX-22" and said[1].endswith("Push a commit to its branch, or close and reopen it, to start them.")
    assert "It may conflict with its base, which gets no run." in said[1]


def test_a_check_that_started_is_waited_for_and_a_persons_change_stays_theirs(pol):  # noqa: F811
    board, forge, led = Builders(), Asked(), SQLiteLedger()
    forge.pr(22, 1, A)
    forge.red[A] = ["ci: pending", "lint: expected"]        # CI started: it is running
    forge.conflict[A] = ["src/x.py"]
    forge.pr(23, 1, "c" * 40)
    forge.open[23]["author"] = ANN                          # ann's own change, in conflict, its checks never started
    forge.red["c" * 40] = list(UNSTARTED)
    forge.conflict["c" * 40] = ["src/x.py"]
    for n in (10, 25, 30):
        run_lander(pol, led, board, forge, n)
    assert forge.asked == [] and board.woken == []          # ann's is said on its issue (STK-4125), never updated


def test_a_forge_that_cannot_say_yet_is_asked_again_on_the_next_pass(pol):  # noqa: F811
    class NotYet(Asked):
        def update_branch(self, repo, number, sha):
            if not self.asked:
                self.asked.append(sha)
                raise RuntimeError("github: GitHub has not worked out yet whether wx/api#22 merges")
            return super().update_branch(repo, number, sha)

    board, forge, led = Builders(), NotYet(), SQLiteLedger()
    forge.pr(22, 1, A)
    forge.red[A] = list(UNSTARTED)
    forge.conflict[A] = ["src/x.py"]
    run_lander(pol, led, board, forge, 10)
    r = run_lander(pol, led, board, forge, 25)
    assert board.woken == [] and r.unmerged == [f"wx/api#22: could not bring it up to date at aaaaaaa: github: GitHub "
                                                "has not worked out yet whether wx/api#22 merges"]
    run_lander(pol, led, board, forge, 26)
    assert [(ref, who) for ref, who, _ in board.woken] == [("WX-22", LANDER.id)] and forge.asked == [A, A]


def test_without_the_row_a_change_whose_checks_never_started_waits(pol):  # noqa: F811
    board, forge, led = Builders(), Asked(), SQLiteLedger()
    pol.unstarted_after = None
    forge.pr(22, 1, A)
    forge.red[A] = list(UNSTARTED)
    forge.conflict[A] = ["src/x.py"]
    for n in (10, 25, 40):
        run_lander(pol, led, board, forge, n)
    assert forge.asked == [] and board.woken == []


def test_a_mistake_in_the_row_names_its_key(tmp_path):
    d = tmp_path / ".mandately"
    shutil.copytree(PACKS / "default", d)
    (d / "lifecycle.yml").write_text((d / "lifecycle.yml").read_text().replace("unstarted_after_min: 10",
                                                                               "unstarted_after_min: soon"))
    with pytest.raises(policy.PolicyError, match="change.unstarted_after_min is a whole number of minutes above 0"):
        policy.load(d)


class Running(Asked):
    """The forge, with a run of the change's checks started at the heads `runs` (Forge `started`), or no answer."""
    capabilities = Asked.capabilities | {"started"}

    def __init__(self) -> None:
        super().__init__()
        self.runs: set[str] = set()
        self.unread = False

    def started(self, repo, sha):
        if self.unread:
            raise PermissionError("github: the token may not list wx/api's GitHub Actions runs")
        return sha in self.runs


def test_a_change_whose_ci_runs_while_its_required_check_waits_for_the_lanes_is_left_to_run(pol):  # noqa: F811
    """CI's one required check, `check`, needs every lane, so it reports only once they end: every required check is
    expected while CI runs. From 2026-11-15 to 11-17 the Integrator took 44 such running runs of mandately's CI for
    checks that never started and brought each change up to date, which cancelled the run. Once the forge says a run
    started, the change is left to it; with none at a new head, the rule acts as before."""
    board, forge, led = Builders(), Running(), SQLiteLedger()
    forge.pr(22, 1, A)
    forge.red[A] = list(UNSTARTED)
    forge.behind.add(A)
    forge.runs.add(A)
    for n in (10, 25, 40):
        run_lander(pol, led, board, forge, n)
    assert forge.asked == [] and forge.updates == [] and board.woken == []
    forge.runs.clear()                                      # no run there: GitHub ran none (a conflict, or behind)
    run_lander(pol, led, board, forge, 41)
    assert forge.updates == [(22, A)]


def test_a_forge_that_cannot_say_whether_checks_started_waits_and_says_so(pol):  # noqa: F811
    board, forge, led = Builders(), Running(), SQLiteLedger()
    forge.pr(22, 1, A)
    forge.red[A] = list(UNSTARTED)
    forge.conflict[A] = ["src/x.py"]
    forge.unread = True
    run_lander(pol, led, board, forge, 10)
    r = run_lander(pol, led, board, forge, 25)
    assert forge.asked == [] and board.woken == []
    assert r.unmerged == ["wx/api#22: could not read whether its checks started at aaaaaaa: github: the token may not "
                          "list wx/api's GitHub Actions runs"]
    forge.unread = False
    run_lander(pol, led, board, forge, 26)
    assert [(ref, who) for ref, who, _ in board.woken] == [("WX-22", LANDER.id)]


def test_github_says_a_run_started_from_the_pull_requests_actions_runs_at_the_head():
    from fake_http import forge as github_forge

    f, fake = github_forge()
    runs = {A: {"total_count": 1, "workflow_runs": [{"id": 7, "event": "pull_request", "status": "queued"}]}}
    fake.routes["/repos/wx/api/actions/runs"] = lambda q: runs.get(q["head_sha"], {"total_count": 0,
                                                                                   "workflow_runs": []})
    assert f.started("wx/api", A) is True and f.started("wx/api", "c" * 40) is False
    assert fake.calls[-1] == ("/repos/wx/api/actions/runs", {"head_sha": "c" * 40, "event": "pull_request",
                                                             "per_page": "1"})

    def refuse(method, url, headers, body):
        if "/actions/runs" in url:
            return 403, {}, b'{"message": "Resource not accessible by integration"}'
        return fake(method, url, headers, body)
    f.http.transport = refuse
    with pytest.raises(PermissionError, match="read access to actions"):
        f.started("wx/api", A)
