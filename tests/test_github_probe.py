"""What a watch pass asks GitHub (STK-4775, the module docstring of adapters/github.py): each repository is probed with
two conditional reads, and a pass in which nothing changed reads nothing more; the answers a check reads at a commit
are kept by the commit and its checks' states, so a pull request's files are read once a head and a finished check is
seen on the next pass. Against fake_http's `Tagged`, which answers with ETags as GitHub does and counts every request:
no test touches the network."""
from __future__ import annotations

from datetime import timedelta

import pytest

from mandately.adapters import github
from mandately.core import policy, watch
from mandately.core.ledger import SQLiteLedger
from fake_http import T0, Fake, Tagged, at, commit
from test_merge_check import Board, Repo, rules_in

A, B = "a" * 40, "b" * 40
FILES = "/repos/wx/api/pulls/21/files"


@pytest.fixture
def pol(tmp_path):
    return policy.load(rules_in(tmp_path))


def connect() -> tuple[Repo, Tagged, github.GitHubForge]:
    """wx/api with pull request #21 at head A, last changed at T0 (a push moves it), behind a GitHub that answers with
    ETags."""
    repo = Repo()
    repo.moved = T0
    tagged = Tagged(repo)
    forge = github.GitHubForge(repos=["wx/api"], token="ghp_x", transport=tagged, issue_prefix="WX", writes=True,
                               clock=lambda: repo.now)
    forge.http.sleep = lambda s: None
    return repo, tagged, forge


def run(pol, led, board, repo, forge, minutes: float) -> watch.PassResult:
    repo.now = T0 + timedelta(minutes=minutes)
    return watch.run_once(pol, led, board, forge, start=T0 - timedelta(minutes=5), now=repo.now)


def passes(pol, led, board, repo, tagged, forge, *minutes: float) -> list[list[tuple]]:
    """Run a pass at each of `minutes`: each pass's requests."""
    out = []
    for m in minutes:
        n = len(tagged.asked)
        run(pol, led, board, repo, forge, m)
        out.append(tagged.since(n))
    return out


def test_a_pass_with_no_change_makes_at_most_two_calls_per_repository_every_one_conditional(pol, tmp_path):
    repo, tagged, forge = connect()
    led, board = SQLiteLedger(tmp_path / "l.db"), Board()
    first, *_, last = passes(pol, led, board, repo, tagged, forge, 10, 20, 30)
    assert ("POST", "graphql:open", False, 200) in first        # read whole: the open query, then the window
    assert len(last) <= 2 and all(conditional and status == 304 for _, _, conditional, status in last), last
    assert [p for _, p, _, _ in last] == ["/repos/wx/api/pulls", "/repos/wx/api/events"]
    res = run(pol, led, board, repo, forge, 40)
    assert res.steps["out"] == {"read": {"api.github.com": [2, res.steps["out"]["read"]["api.github.com"][1], 2]}}


def test_a_new_head_reads_that_pull_requests_files_once_and_a_second_pass_at_it_reads_none(pol, tmp_path):
    repo, tagged, forge = connect()
    led, board = SQLiteLedger(tmp_path / "l.db"), Board()
    passes(pol, led, board, repo, tagged, forge, 10, 20, 30)
    repo.push(B, ["src/search.py", "src/more.py"], minutes=35)
    repo.moved = T0 + timedelta(minutes=35)
    after = passes(pol, led, board, repo, tagged, forge, 40, 50, 60, 70)
    read = [[p for _, p, _, s in one if p == FILES and s == 200] for one in after]
    assert read == [[FILES], [], [], []]
    assert led.get("git:wx/api#21").data["head_sha"] == B
    assert len(after[-1]) == 2                                  # settled at the new head: quiet again


def checks(state: str, conclusion: str | None = None) -> dict:
    return {"check_runs": [{"id": 5 if conclusion is None else 6, "name": "ci", "status": state,
                            "conclusion": conclusion, "app": {"slug": "github-actions"}}]}


def forge_with_a_check() -> tuple[Fake, Tagged, github.GitHubForge, dict]:
    """wx/api, whose main requires `ci`, with pull request #21 at head A, where `ci` runs."""
    run_at = {"now": checks("in_progress")}
    fake = Fake({
        "/repos/wx/api": {"default_branch": "main"}, "/repos/wx/api/issues/comments": [],
        "/repos/wx/api/pulls": lambda q: [{"number": 21, "title": "WX-21", "user": {"login": "dev", "type": "User"},
                                            "base": {"ref": "main", "repo": {"id": 1}},
                                            "head": {"ref": "wx-21", "sha": A, "repo": {"id": 1}},
                                            "created_at": at(1), "updated_at": at(1), "merged_at": None,
                                            "closed_at": None, "labels": []}] if q.get("state") == "open" else [],
        FILES: [{"filename": "src/a.py"}], "/repos/wx/api/pulls/21/commits": [], "/repos/wx/api/events": [],
        "/repos/wx/api/commits": [], "/repos/wx/api/deployments": [],
        "/repos/wx/api/rules/branches/main": [{"type": "required_status_checks", "parameters": {
            "required_status_checks": [{"context": "ci"}, {"context": github.CHECK_CONTEXT}]}}],
        f"/repos/wx/api/commits/{A}/status": {"statuses": []},
        f"/repos/wx/api/commits/{A}/check-runs": lambda q: run_at["now"]})
    tagged = Tagged(fake)
    clock = {"now": T0}
    forge = github.GitHubForge(repos=["wx/api"], token="ghp_x", transport=tagged, clock=lambda: clock["now"],
                               writes=True)
    forge.clock_at = clock
    return fake, tagged, forge, run_at


def read(forge: github.GitHubForge, minutes: float) -> None:
    """A watch pass's read at `minutes`."""
    forge.clock_at["now"] = now = T0 + timedelta(minutes=minutes)
    list(forge.events(now - timedelta(minutes=10), now))


def test_a_check_that_finishes_is_seen_on_the_next_pass_and_read_once_at_its_head():
    _, tagged, forge, run_at = forge_with_a_check()
    read(forge, 10)
    assert forge.unmet("wx/api", A) == ["ci: in_progress"] and forge.open_changes()[0]["paths"] == ["src/a.py"]
    n = len(tagged.asked)
    read(forge, 20)                                             # still running: read whole, the check's runs kept
    assert forge.unmet("wx/api", A) == ["ci: in_progress"]
    assert not [p for _, p, _, _ in tagged.since(n) if p.endswith("/check-runs")]
    run_at["now"] = checks("completed", "success")
    read(forge, 30)
    n = len(tagged.asked)
    assert forge.unmet("wx/api", A) == []                       # its print moved: read again, once
    assert [p for _, p, _, _ in tagged.since(n)] == [       # and the requirements, once a whole read
        "/repos/wx/api/rules/branches/main", f"/repos/wx/api/commits/{A}/status", f"/repos/wx/api/commits/{A}/check-runs"]
    n = len(tagged.asked)
    read(forge, 40)
    assert forge.unmet("wx/api", A) == [] and forge.open_changes()[0]["sha"] == A
    assert [p for _, p, _, _ in tagged.since(n)] == ["/repos/wx/api/pulls", "/repos/wx/api/events"]


def test_the_reads_of_the_merge_check_and_the_box_step_cost_nothing_on_a_quiet_pass():
    fake, tagged, forge, run_at = forge_with_a_check()
    run_at["now"] = checks("completed", "success")
    tip = "c" * 40
    fake.routes.update({"/repos/wx/api/commits": [commit(tip, -100, None)], f"/repos/wx/api/commits/{tip}/pulls": [],
                        "/repos/wx/api/commits/main": {"sha": tip}, f"/repos/wx/api/commits/{tip}/status": {},
                        f"/repos/wx/api/commits/{tip}/check-runs": checks("completed", "failure")})
    for m in (10, 20):
        read(forge, m)
        wanted = (forge.open_changes(), forge.main_checks("wx/api"), forge.unmet_many([("wx/api", A)]))
    assert wanted[1]["checks"]["ci"]["state"] == "failure"
    n = len(tagged.asked)
    read(forge, 30)
    assert (forge.open_changes(), forge.main_checks("wx/api"), forge.unmet_many([("wx/api", A)])) == wanted
    assert [p for _, p, _, _ in tagged.since(n)] == ["/repos/wx/api/pulls", "/repos/wx/api/events"]


def test_a_write_and_the_window_a_quiet_pass_left_are_read_on_the_next_whole_read():
    fake, tagged, forge, run_at = forge_with_a_check()
    run_at["now"] = checks("completed", "success")
    for m in (10, 20):
        read(forge, m)
    n = len(tagged.asked)
    read(forge, 30)
    assert len(tagged.since(n)) == 2                            # quiet
    fake.routes["/repos/wx/api/deployments"] = [{"id": 9, "environment": "production", "sha": A,
                                                 "created_at": at(31), "creator": {"login": "ann", "type": "User"}}]
    fake.routes["/repos/wx/api/deployments/9/statuses"] = [{"state": "success", "created_at": at(33)}]
    n = len(tagged.asked)
    read(forge, 40)                                             # quiet: a deploy shows in neither list it probes
    assert len(tagged.since(n)) == 2
    forge.check("wx/api", A, "pending", "Waits")                # a write: the next pass reads whole
    forge.clock_at["now"] = now = T0 + timedelta(minutes=50)
    got = [e for e in forge.events(now - timedelta(minutes=10), now) if e.kind == "deploy.finished"]
    assert [e.at for e in got] == [T0 + timedelta(minutes=33)]  # from the window the quiet passes left


def test_the_window_quiet_passes_left_unread_is_read_after_the_watch_restarts(pol, tmp_path):
    """Three of the operating team's six pushes straight to main from 2026-12-02 to 12-03 never reached the ledger: the
    watch restarted after a quiet pass had left their window unread, kept in the forge's memory alone (`_unread`), and
    its cursor had moved past it. The watch keeps where that window begins on the ledger (core.watch `UNREAD`), and
    the next git read starts there, the first after a restart included; a whole read drops it."""
    fake, _, forge, run_at = forge_with_a_check()
    run_at["now"] = checks("completed", "success")
    led, board = SQLiteLedger(tmp_path / "l.db"), Board()

    def pass_at(f: github.GitHubForge, minutes: float) -> None:
        f.clock_at["now"] = now = T0 + timedelta(minutes=minutes)
        watch.run_once(pol, led, board, f, start=T0 - timedelta(minutes=5), now=now)

    assert forge.unread_from() is None
    for m in (10, 20, 30):
        pass_at(forge, m)
    left = forge.unread_from()
    assert left is not None and led.marks(watch.UNREAD) == {watch.UNREAD: left.isoformat()}
    fake.routes["/repos/wx/api/deployments"] = [{"id": 9, "environment": "production", "sha": A,
                                                 "created_at": at(31), "creator": {"login": "ann", "type": "User"}}]
    fake.routes["/repos/wx/api/deployments/9/statuses"] = [{"state": "success", "created_at": at(33)}]
    pass_at(forge, 40)                                          # quiet: a deploy shows in neither list it probes
    assert led.get("git:wx/api/deployments/9") is None and forge.unread_from() == left

    again = github.GitHubForge(repos=["wx/api"], token="ghp_x", transport=Tagged(fake), writes=True,
                               clock=lambda: again.clock_at["now"])     # the watch restarted: a new connection
    again.clock_at = {"now": T0}
    pass_at(again, 50)                                          # read whole, from where the quiet passes left off
    assert led.get("git:wx/api/deployments/9").state == "success"
    assert again.unread_from() is None and led.marks(watch.UNREAD) == {}


def test_a_repository_is_read_whole_again_once_fresh_has_passed_with_nothing_changed():
    _, tagged, forge, run_at = forge_with_a_check()
    run_at["now"] = checks("completed", "success")
    for m in (10, 20, 30):
        read(forge, m)
    n = len(tagged.asked)
    read(forge, 10 + github.FRESH.total_seconds() / 60)
    assert ("POST", "graphql:open", False, 200) in tagged.since(n)


def test_without_etags_every_pass_reads_whole_as_before(pol, tmp_path):
    repo = Repo()
    forge = github.GitHubForge(repos=["wx/api"], token="ghp_x", transport=repo, issue_prefix="WX", writes=True,
                               clock=lambda: repo.now)
    led, board = SQLiteLedger(tmp_path / "l.db"), Board()
    for m in (10, 20, 30):
        n = len(repo.fake.calls)
        run(pol, led, board, repo, forge, m)
    assert len(repo.fake.calls) - n == 10                       # STK-4775's measure before it: no probe kept
    assert "/graphql" in [p for p, _ in repo.fake.calls[n:]]


def test_a_merge_github_refused_wrote_nothing_and_leaves_the_repository_quiet():
    fake, tagged, forge, run_at = forge_with_a_check()
    run_at["now"] = checks("completed", "success")
    forge.merges = "squash"
    fake.routes[("PUT", "/repos/wx/api/pulls/21/merge")] = {}
    for m in (10, 20):
        read(forge, m)
    real = forge.http.transport
    forge.http.transport = lambda method, url, headers, body: (405, {}, b'{"message": "Base branch was modified"}') \
        if method == "PUT" else real(method, url, headers, body)
    with pytest.raises(github.Refused):
        forge.merge("wx/api", 21, A)
    n = len(tagged.asked)
    read(forge, 30)
    assert len(tagged.since(n)) == 2


def test_two_repositories_read_side_by_side_are_each_quiet_at_two_calls():
    fake, _, _, run_at = forge_with_a_check()
    run_at["now"] = checks("completed", "success")
    for path, answer in list(fake.routes.items()):
        if isinstance(path, str) and path.startswith("/repos/wx/api"):
            fake.routes[path.replace("/repos/wx/api", "/repos/wx/web")] = answer
    tagged, clock = Tagged(fake), {"now": T0}
    forge = github.GitHubForge(repos=["wx/api", "wx/web"], token="ghp_x", transport=tagged, clock=lambda: clock["now"])
    forge.clock_at = clock
    for m in (10, 20):
        read(forge, m)
    n = len(tagged.asked)
    read(forge, 30)
    assert sorted(p for _, p, _, _ in tagged.since(n)) == [
        "/repos/wx/api/events", "/repos/wx/api/pulls", "/repos/wx/web/events", "/repos/wx/web/pulls"]
    assert set(forge._prints) == {"wx/api", "wx/web"}


def test_a_run_started_through_github_actions_keeps_its_repository_read_whole_while_it_settles():
    fake, tagged, forge, run_at = forge_with_a_check()
    run_at["now"] = checks("completed", "success")
    fake.routes[("POST", "/repos/wx/api/actions/runs/7/rerun-failed-jobs")] = {}
    for m in (10, 20):
        read(forge, m)
    forge.rerun_failed("wx/api", 7)                             # its jobs are not listed yet
    whole = []
    for m in (21, 25, 30, 32):
        n = len(tagged.asked)
        read(forge, m)
        whole.append(len(tagged.since(n)) > 2)
    assert whole == [True, True, True, False]


def failing(forge: github.GitHubForge, when, status: int, headers: dict | None = None, body: bytes = b"{}") -> dict:
    """GitHub answers `status` to each request `when(method, path, body)` holds while `on["now"]`; else as before."""
    real, on = forge.http.transport, {"now": True}

    def transport(method, url, hdrs, data):
        if on["now"] and when(method, github.urllib.parse.urlsplit(url).path, data or b""):
            return status, dict(headers or {}), body
        return real(method, url, hdrs, data)
    forge.http.transport = transport
    forge.http.sleep = lambda s: None
    return on


def test_a_server_error_at_a_commit_is_read_again_on_the_next_pass():
    _, tagged, forge, run_at = forge_with_a_check()
    run_at["now"] = checks("completed", "success")             # a finished head: its print never moves
    read(forge, 10)
    down = failing(forge, lambda m, p, d: p == f"/repos/wx/api/commits/{A}/check-runs", 502)
    with pytest.raises(github.HttpError):
        forge.unmet("wx/api", A)
    down["now"] = False
    for m in (20, 30):
        read(forge, m)
        assert forge.unmet("wx/api", A) == []


def test_stk_4870_a_re_run_github_says_is_already_running_is_a_wait_and_another_403_still_a_permission():
    """STK-4870: GitHub turns a re-run of a run that still goes away with a 403 that says "This workflow is already
    running". It is NotStarted of kind RUN_GOING, never Unpermitted (nobody is asked for it); a 403 that says anything
    else is still a missing `actions: write`."""
    from mandately.adapters.base import RUN_GOING, NotStarted, Unpermitted
    _, _, forge, _ = forge_with_a_check()
    going = failing(forge, lambda m, p, d: p.endswith("/rerun-failed-jobs"), 403, body=(
        b'{"message":"This workflow is already running","documentation_url":"https://docs.github.com/rest/actions/'
        b'workflow-runs#re-run-failed-jobs-from-a-workflow-run","status":"403"}'))
    with pytest.raises(NotStarted, match="run 7 is still going") as e:
        forge.rerun_failed("wx/api", 7)
    assert e.value.kind == RUN_GOING and not isinstance(e.value, Unpermitted)
    going["now"] = False
    failing(forge, lambda m, p, d: p.endswith("/rerun-failed-jobs"), 403,
            body=b'{"message": "Resource not accessible by integration"}')
    with pytest.raises(Unpermitted) as e:
        forge.rerun_failed("wx/api", 7)
    assert e.value.kind == "" and e.value.permission == "actions: write"


def test_a_rate_limited_403_is_not_kept_nor_read_as_a_token_without_access():
    _, tagged, forge, run_at = forge_with_a_check()
    run_at["now"] = checks("completed", "success")
    read(forge, 10)
    limited = failing(forge, lambda m, p, d: p.endswith("/check-runs") or "/actions/" in p, 403,
                      {"x-ratelimit-remaining": "0", "x-ratelimit-reset": "0", "retry-after": "99999"},
                      b'{"message": "API rate limit exceeded"}')
    with pytest.raises(github.HttpError) as e:                  # never PermissionError: the token may read them
        forge.unmet("wx/api", A)
    assert e.value.status == 403 and e.value.limited
    limited["now"] = False
    read(forge, 20)
    assert forge.unmet("wx/api", A) == []


def test_a_failed_open_query_makes_the_merge_check_read_the_check_runs_live():
    _, tagged, forge, run_at = forge_with_a_check()
    run_at["now"] = checks("completed", "success")
    for m in (10, 20):
        read(forge, m)
        assert forge.unmet("wx/api", A) == []
    run_at["now"] = checks("completed", "failure")             # the check run flips, and the open query fails
    down = failing(forge, lambda m, p, d: p == "/graphql" and b"checkSuites" in d, 502)    # the open query alone
    fresh = github.FRESH.total_seconds() / 60
    for m in (20 + fresh, 30 + fresh):                          # each pass reads whole: the failed one left it pending
        n = len(tagged.asked)
        read(forge, m)
        assert forge.unmet("wx/api", A) == ["ci: failure"]
        assert f"/repos/wx/api/commits/{A}/check-runs" in [p for _, p, _, _ in tagged.since(n)]
        assert "wx/api" not in forge._prints
    down["now"] = False
    read(forge, 40 + fresh)
    assert forge.unmet("wx/api", A) == ["ci: failure"] and forge._prints["wx/api"]
