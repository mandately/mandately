"""The Lander's land (STK-3029): an agent in a zone that may not push hands its commit to the runner, and once the
Reviewer passes that commit, the git connection pushes it unchanged to `land/<issue>` and opens one pull request as its
own login. The same commit passed twice opens nothing new; a newer one moves the pull request; a commit no run handed
in is refused with its reason.

The repositories are real git repositories in a temporary folder; GitHub's API is a fake that keeps its pull requests
and reads its branches from the "remote" repository the push went to. Every name and value is made up for the test.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import urllib.parse
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from mandately.adapters import github, gitcred
from mandately.adapters.base import Refused, Unpermitted, WritesOff
from mandately.adapters.http import HttpError, TransportError
from mandately.cli import watch_lines
from mandately.core import closing, engine, lander, policy
from mandately.core.events import Actor, Event
from mandately.core.ledger import Row, SQLiteLedger
from mandately.runner import clones, jobs, outbox, zones
from mandately.runner import keys as key_files
from conftest import FakeBoard, FakeForge

PACK = Path(__file__).resolve().parents[1] / "src" / "mandately" / "packs" / "default"
T0 = datetime(2026, 11, 23, 9, tzinfo=timezone.utc)
ANN = Actor("ann", "Ann", "person")
REVIEWER = Actor("multica-agent:a-rev", "Reviewer", "agent")
TOKEN = "ghp_" + "L" * 36                                   # the git connection's own: the Lander's identity
ENV = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": "/home/agent",
       "ANTHROPIC_API_KEY": "sk-ant-" + "Q" * 30}
WORKER = zones.Zone("worker", label="mandately.zone=worker", keys=("ANTHROPIC_API_KEY",), push=False)
# maintenance.auto off: since git 2.47 a commit starts `git maintenance run --auto --detach`, which holds
# objects/maintenance.lock in the clone after the commit returned, so a test that reads the clone's files saw a file
# the Lander never wrote (STK-3765: test_run_committed.py, git 2.55 on CI, 2 runs in 7 days)
GIT = ["git", "-c", "user.name=Claude", "-c", "user.email=claude@wexby.example", "-c", "init.defaultBranch=main",
       "-c", "maintenance.auto=false"]


def git(where: Path, *args: str) -> str:
    return subprocess.run([*GIT, "-C", str(where), *args], check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture(autouse=True)
def no_keys_folder(tmp_path_factory, monkeypatch):
    monkeypatch.setattr(key_files, "DIR", tmp_path_factory.mktemp("no-keys"))


@pytest.fixture
def pol(tmp_path) -> policy.PolicySet:
    d = tmp_path / "rules"
    shutil.copytree(PACK, d)
    (d / "people.yml").write_text("owner: [ann]\nroles:\n  release: [ann]\n  go: [ann]\n  ship: [ann]\n"
                                  "agents: [Reviewer, claude]\naliases:\n  multica-agent:a-rev: Reviewer\n")
    (d / "agents").mkdir()
    (d / "agents" / "reviewer.md").write_text("---\nname: Reviewer\nrole: Reviews each change before it merges.\n"
                                              "---\nReview what you are asked.\n")
    return policy.load(d)


class World:
    """The team's GitHub repository (a bare "remote" with main), an agent's clone of it, and a fake of GitHub's API
    over that remote: it keeps the pull requests and reads each branch from the remote."""

    def __init__(self, tmp: Path) -> None:
        self.remote = tmp / "remotes" / "wexby" / "api.git"
        self.remote.mkdir(parents=True)
        git(self.remote, "init", "--quiet", "--bare")
        self.work = tmp / "agent-clone"
        subprocess.run([*GIT, "clone", "--quiet", str(self.remote), str(self.work)], check=True, capture_output=True)
        self.commit("README.md", "Wexby's api\n")
        git(self.work, "push", "--quiet", "origin", "HEAD:refs/heads/main")
        self.main = git(self.work, "rev-parse", "HEAD")
        self.pulls: list[dict] = []
        self.sent: list[tuple[str, str, dict | None]] = []
        self.auth: list[str] = []
        self.refuse_pr = False
        self.pr_fails: tuple[int | str, bool] | None = None    # (502 or "lost", made first): an answer that is no answer
        self.put_fails: int | str | None = None

    def commit(self, path: str, text: str) -> str:
        (self.work / path).parent.mkdir(parents=True, exist_ok=True)
        (self.work / path).write_text(text)
        git(self.work, "add", path)
        git(self.work, "commit", "--quiet", "-m", f"Change {path}")
        return git(self.work, "rev-parse", "HEAD")

    def branch(self, name: str) -> str | None:
        r = subprocess.run(["git", "-C", str(self.remote), "rev-parse", "--verify", "--quiet", f"refs/heads/{name}"],
                           capture_output=True, text=True)
        return r.stdout.strip() or None

    def __call__(self, method, url, headers, body):
        path = url.split("?")[0].removeprefix("https://api.github.com")
        data = json.loads(body) if body else None
        self.auth.append(headers.get("Authorization", ""))
        if method != "GET":
            self.sent.append((method, path, data))

        def answer(status, value):
            return status, {}, json.dumps(value).encode() if value is not None else b""
        if method == "GET" and path == "/repos/wexby/api":
            return answer(200, {"default_branch": "main"})
        if method == "GET" and path == "/repos/wexby/api/pulls":
            return answer(200, self.pulls)
        if method == "GET" and "/git/ref/heads/" in path:
            sha = self.branch(urllib.parse.unquote(path.split("/git/ref/heads/", 1)[1]))
            return answer(200, {"object": {"sha": sha}}) if sha else answer(404, {"message": "Not Found"})
        def failed(how):
            if how == "lost":
                raise TransportError(method, url, "timed out")
            return answer(how, {"message": "Server Error"})
        if method == "POST" and path == "/repos/wexby/api/pulls":
            if self.refuse_pr:
                return answer(422, {"message": "Validation Failed"})
            if self.pr_fails and not self.pr_fails[1]:
                return failed(self.pr_fails[0])
            n = 31 + len(self.pulls)
            head = self.branch(data["head"])
            self.pulls.append({"number": n, "state": "open", "html_url": f"https://github.com/wexby/api/pull/{n}",
                               "head": {"ref": data["head"], "sha": head}, "user": {"login": "wexby-lander"},
                               "draft": bool(data.get("draft"))})
            return failed(self.pr_fails[0]) if self.pr_fails else answer(201, self.pulls[-1])
        if method == "POST" and path == "/repos/wexby/api/git/refs":
            branch = data["ref"].removeprefix("refs/heads/")
            if self.branch(branch):
                return answer(422, {"message": "Reference already exists"})
            git(self.remote, "update-ref", data["ref"], data["sha"])
            return answer(201, {"ref": data["ref"], "object": {"sha": data["sha"]}})
        if method == "GET" and path.startswith("/repos/wexby/api/contents/"):
            return answer(404, {"message": "Not Found"})                # every proposed file is a new one
        if method == "PUT" and path.startswith("/repos/wexby/api/contents/"):
            return failed(self.put_fails) if self.put_fails else answer(201, {"content": {"path": path}})
        if method == "PATCH" and path.startswith("/repos/wexby/api/pulls/"):
            pr = next(p for p in self.pulls if p["number"] == int(path.rsplit("/", 1)[1]))
            pr.update(data)
            return answer(200, pr)
        if method == "DELETE" and "/git/refs/heads/" in path:
            branch = urllib.parse.unquote(path.split("/git/refs/heads/")[1])
            git(self.remote, "update-ref", "-d", f"refs/heads/{branch}")
            return answer(204, None)
        return answer(404, {"message": f"no route for {method} {path}"})

    def forge(self, writes: bool = True) -> github.GitHubForge:
        f = github.GitHubForge(repos=["wexby/api"], issue_prefix="WX", token=TOKEN, transport=self, writes=writes,
                               git_remote=str(self.remote.parents[1] / "{repo}.git"))
        f.http.sleep = lambda s: None
        return f


class Agent:
    """Stands in for the agent: commits in its clone and leaves its branch as a bundle where the runner said."""

    def __init__(self, world: World, path: str = "src/login/form.py", text: str = "form = 1\n") -> None:
        self.world, self.path, self.text, self.env = world, path, text, None

    def __call__(self, command, env, timeout):
        self.env, self.command = dict(env), list(command)
        self.world.commit(self.path, self.text)
        git(self.world.work, "bundle", "create", "--quiet", str(Path(env["MANDATELY_LAND"]) / "work.bundle"), "HEAD")
        return 0


def filed(**metadata) -> Event:
    return Event("board", "issue.created", T0, "WX-12", ANN,
                 {"status": "todo", "title": "Mirror the login page", "impact": "D",
                  "consent_block": "scope: wexby/api:src/login/\\*\nkeys: none",
                  **({"metadata": metadata} if metadata else {})}, id="multica:WX-12")


def passed(sha: str, minutes: int, by: Actor = REVIEWER, word: str = "passed") -> Event:
    return Event("board", "issue.comment", T0 + timedelta(minutes=minutes), "WX-12", by,
                 {"text": f"Review {word} at `{sha}`.\n\n- Reads well."}, id=f"multica:WX-12:c{minutes}")


class Board(FakeBoard):
    def __init__(self, *events: Event) -> None:
        self.events = list(events)

    def history(self, ref):
        return [e for e in self.events if e.ref == ref]


def runner(world: World, pol, tmp: Path, agent, ledger: SQLiteLedger, *queued: jobs.Job, **kw) -> jobs.Runner:
    q = jobs.LedgerJobs(ledger, clock=lambda: T0)
    for j in queued:
        q.put(j)
    times = iter(T0 + timedelta(hours=1, minutes=m) for m in range(0, 1000, 7))
    return jobs.Runner(Board(filed()), pol, ledger, q, ["agent", "--land", "{land}"], name="box-1", env=ENV,
                       run=agent, clock=lambda: next(times), model_keys=("ANTHROPIC_API_KEY",), zones=(WORKER,),
                       outbox=tmp / "outbox", forge=world.forge(), **kw)


def job(n: int = 1, **kw) -> jobs.Job:
    return jobs.Job.read({"id": f"j{n}", "issue": "WX-12", "agent": "claude", "zone": "worker",
                          "scope": ["wexby/api:src/login/form.py"], **kw})


def review(ledger: SQLiteLedger, pol, *events: Event) -> None:
    for e in events:
        engine.apply(e, pol, ledger)


# --- the done-when ----------------------------------------------------------------------------------------------------
def test_a_reviewed_commit_from_a_zone_that_may_not_push_becomes_one_pull_request_from_the_lander(pol, tmp_path):
    world, ledger = World(tmp_path), SQLiteLedger()
    engine.apply(filed(), pol, ledger)
    agent = Agent(world)
    r = runner(world, pol, tmp_path, agent, ledger, job())
    [o] = r.drain()
    assert o.result == "ok"
    assert not any("GITHUB" in k or "GH_" in k for k in agent.env)      # the agent never holds a push credential
    assert agent.command == ["agent", "--land", agent.env["MANDATELY_LAND"]]
    sha = git(world.work, "rev-parse", "HEAD")
    run = ledger.get("board:WX-12/runs/j1")
    assert (run.data["head"], run.data["repo"]) == (sha, "wexby/api")
    assert r.land() == lander.Result()                                      # no review yet: nothing lands
    assert world.sent == [] and world.branch("land/WX-12") is None

    review(ledger, pol, passed(sha, 200))
    got = r.land()
    assert (got.opened, got.updated, got.refused, got.failed) == (1, 0, 0, [])
    assert world.branch("land/WX-12") == sha                                # the reviewed commit itself, unchanged
    [(method, path, body)] = world.sent
    assert (method, path, body["head"], body["base"]) == ("POST", "/repos/wexby/api/pulls", "land/WX-12", "main")
    assert body["title"] == "WX-12: Mirror the login page" and sha in body["body"]
    assert set(world.auth) == {f"Bearer {TOKEN}"}                           # every call as the connection's login
    row = ledger.get("git:wexby/api#31")
    assert (row.kind, row.data["issue"], row.data["head_sha"], row.refs) == ("land", "WX-12", sha, ["board:WX-12"])
    assert row.data["landed_for"]["role"] == "Lander" and row.data["landed_for"]["run"] == "board:WX-12/runs/j1"
    [t] = list(ledger.transitions(row.id))
    assert (t.rule, t.actor, t.verdict) == ("lander.opened", "mandately-lander", "record")
    assert t.reason == f"Opened wexby/api#31 from {sha[:7]}, the commit Reviewer passed."

    # the same commit passed again, on a later pass and in a second review: nothing new opens
    assert r.land() == lander.Result()
    review(ledger, pol, passed(sha, 210))
    assert r.land() == lander.Result()
    assert len(world.sent) == 1 and len(world.pulls) == 1


def test_a_newer_reviewed_commit_moves_the_open_pull_request_and_opens_no_second(pol, tmp_path):
    world, ledger = World(tmp_path), SQLiteLedger()
    engine.apply(filed(), pol, ledger)
    r = runner(world, pol, tmp_path, Agent(world), ledger, job(1))
    r.drain()
    first = git(world.work, "rev-parse", "HEAD")
    review(ledger, pol, passed(first, 200))
    r.land()
    r.jobs.put(job(2))
    r.run = Agent(world, text="form = 2\n")
    r.drain()
    second = git(world.work, "rev-parse", "HEAD")
    assert ledger.get("board:WX-12/runs/j2").data["head"] == second
    review(ledger, pol, passed(second, 300))
    got = r.land()
    assert (got.opened, got.updated) == (0, 1)
    assert world.branch("land/WX-12") == second and len(world.pulls) == 1
    assert [m for m, _, _ in world.sent] == ["POST"]                        # the push moved it: no second pull request
    [_, t] = list(ledger.transitions("git:wexby/api#31"))
    assert (t.rule, t.reason) == ("lander.updated", f"Moved wexby/api#31 to {second[:7]}, the newer commit Reviewer "
                                                    "passed.")


def test_a_pass_at_a_commit_no_run_handed_in_is_refused_with_its_reason_once(pol, tmp_path):
    world, ledger = World(tmp_path), SQLiteLedger()
    engine.apply(filed(), pol, ledger)
    r = runner(world, pol, tmp_path, Agent(world), ledger, job())
    r.drain()
    review(ledger, pol, passed(world.main, 200))                            # main's commit: no run made it
    got = r.land()
    assert (got.opened, got.refused) == (0, 1) and world.sent == []
    t = [t for t in ledger.transitions("board:WX-12") if t.rule == "lander.refused"]
    assert len(t) == 1 and t[0].verdict == "refuse" and t[0].actor == "mandately-lander"
    assert t[0].reason == (f"Reviewer passed {world.main[:7]}, which no run on WX-12 handed in, so it is not landed. "
                           "Review the commit the run made.")
    assert r.land().refused == 0                                            # once per commit


def test_only_the_reviewers_latest_word_counts(pol, tmp_path):
    world, ledger = World(tmp_path), SQLiteLedger()
    engine.apply(filed(), pol, ledger)
    r = runner(world, pol, tmp_path, Agent(world), ledger, job())
    r.drain()
    sha = git(world.work, "rev-parse", "HEAD")
    review(ledger, pol, passed(sha, 200, by=ANN))                           # not the Reviewer: counts for nothing
    assert r.land() == lander.Result()
    review(ledger, pol, passed(sha, 210), passed(sha, 220, word="asks for changes"))
    assert r.land() == lander.Result() and world.sent == []


def test_writes_off_lands_nothing_and_records_nothing(pol, tmp_path):
    world, ledger = World(tmp_path), SQLiteLedger()
    engine.apply(filed(), pol, ledger)
    r = runner(world, pol, tmp_path, Agent(world), ledger, job())
    r.forge = world.forge(writes=False)
    r.drain()
    review(ledger, pol, passed(git(world.work, "rev-parse", "HEAD"), 200))
    assert r.land() == lander.Result() and world.sent == [] and ledger.marks(lander.MARK) == {}


# --- `mand runner start --outbox`, turned on (STK-3089) ---------------------------------------------------------------
CONNECTIONS_YML = "board: {kind: multica, workspace: wexby}\ngit: {kind: github, repos: [wexby/api], writes: true}\n"


def rules_repo(tmp_path, monkeypatch, connections: str = CONNECTIONS_YML) -> Path:
    """A team's repository with its rules in the working copy (read with --unmerged): a zone that may not push, the
    Reviewer, and a board and a git connection."""
    monkeypatch.setenv("MANDATELY_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("ANTHROPIC_API_KEY", ENV["ANTHROPIC_API_KEY"])
    root = tmp_path / "rules-repo"
    shutil.copytree(PACK, root / ".mandately")
    git(root, "init", "--quiet")
    d = root / ".mandately"
    (d / "people.yml").write_text("owner: [ann]\nroles:\n  release: [ann]\n  go: [ann]\n  ship: [ann]\n"
                                  "agents: [Reviewer, claude]\naliases:\n  multica-agent:a-rev: Reviewer\n")
    (d / "agents").mkdir()
    (d / "agents" / "reviewer.md").write_text("---\nname: Reviewer\nrole: Reviews each change before it merges.\n"
                                              "---\nReview what you are asked.\n")
    (d / "connections.yml").write_text(connections)
    (d / "zones.yml").write_text("zones:\n  worker:\n    match: {label: mandately.zone=worker}\n"
                                 "    keys: [ANTHROPIC_API_KEY]\n    push: false\n")
    (d / "prices.yml").write_text("currency: USD\nmodels: {}\n")
    return root


def test_mand_runner_start_with_an_outbox_lands_the_reviewed_bundle_as_one_pull_request(tmp_path, monkeypatch, capsys):
    """The done-when: `--once --outbox` runs one job in a `push: false` zone whose agent leaves a bundle; a review pass
    at that commit, then a second `--once`, opens one pull request on `land/<issue>` as the git connection's login."""
    from mandately import cli
    from mandately.cli import local
    world, root = World(tmp_path), rules_repo(tmp_path, monkeypatch)
    board, forge, extra = Board(filed()), world.forge(), []

    def connect(conns, git_extra=None, **kw):
        if "git" in conns:
            extra.append(git_extra)
            assert conns["git"]["writes"] is True
            return None, forge
        return board, None
    monkeypatch.setattr(local, "connect", connect)
    monkeypatch.setattr(local, "git_access", lambda root, state: {"clones": state / "git"})
    agent = Agent(world)
    monkeypatch.setattr(jobs, "launch", agent)
    box = tmp_path / "outbox"
    base = ["-C", str(root), "runner"]
    start = [*base, "start", "--once", "--unmerged", "--outbox", str(box), "--model-key", "ANTHROPIC_API_KEY",
             "--run", "agent --land {land}"]
    assert cli.main([*base, "queue", "--issue", "WX-12", "--agent", "claude", "--zone", "worker",
                     "--scope", "wexby/api:src/login/form.py", "--unmerged"]) == 0
    capsys.readouterr()
    pol = policy.load(root / ".mandately")
    ledger = SQLiteLedger(local.state_dir(root) / "rehearsal" / "ledger.db")
    review(ledger, pol, filed())                        # the issue, as the watch reads it; --unmerged: the rehearsal's
    ledger.db.close()
    assert cli.main(start) == 0
    assert capsys.readouterr().out.endswith("on WX-12: ok, exit code 0.\n")
    land = Path(agent.env["MANDATELY_LAND"])
    assert land.parent == box / "jobs" and agent.command == ["agent", "--land", str(land)]
    assert not any("GITHUB" in k or "GH_" in k for k in agent.env)          # the agent never holds a push credential
    assert extra == [{"clones": local.state_dir(root) / "rehearsal" / "git"}]   # this machine's access, as other verbs
    sha = git(world.work, "rev-parse", "HEAD")
    ledger = SQLiteLedger(local.state_dir(root) / "rehearsal" / "ledger.db")
    run = next(r for r in ledger.rows("run") if r.data.get("request") == "WX-12")
    assert (run.data["head"], run.data["repo"]) == (sha, "wexby/api")
    assert world.sent == [] and world.branch("land/WX-12") is None         # no review yet: nothing lands
    review(ledger, pol, passed(sha, 200))                                   # the Reviewer's pass, from the board
    ledger.db.close()

    assert cli.main(start) == 0
    assert capsys.readouterr().out.splitlines() == [
        "No jobs wait.", "Pull requests for work the Reviewer passed: 1 opened, 0 moved to a newer commit."]
    assert world.branch("land/WX-12") == sha and len(world.pulls) == 1      # the reviewed commit itself
    [(method, path, body)] = world.sent
    assert (method, path, body["head"]) == ("POST", "/repos/wexby/api/pulls", "land/WX-12")
    assert set(world.auth) == {f"Bearer {TOKEN}"}

    assert cli.main(start) == 0                                             # the same review again: nothing new
    assert capsys.readouterr().out == "No jobs wait.\n" and len(world.sent) == 1


def test_mand_runner_start_with_an_outbox_and_no_git_connection_says_what_to_add(tmp_path, monkeypatch, capsys):
    from mandately import cli
    root = rules_repo(tmp_path, monkeypatch, connections="board: {kind: multica, workspace: wexby}\n")
    monkeypatch.setattr("mandately.cli.local.connect", lambda conns, *a, **k: (Board(filed()), None))
    assert cli.main(["-C", str(root), "runner", "start", "--once", "--unmerged", "--outbox", str(tmp_path / "o"),
                     "--run", "agent"]) == 1
    assert "Add a `git` section to connections.yml by pull request, or start without --outbox." in \
        capsys.readouterr().err


def test_mand_runner_start_says_when_the_git_connections_writes_are_off(tmp_path, monkeypatch, capsys):
    from mandately import cli
    from mandately.cli import local
    world = World(tmp_path)
    root = rules_repo(tmp_path, monkeypatch, connections=CONNECTIONS_YML.replace("writes: true", "writes: false"))
    monkeypatch.setattr(local, "connect", lambda conns, *a, **k: (None, world.forge(writes=False)) if "git" in conns
                        else (Board(filed()), None))
    assert cli.main(["-C", str(root), "runner", "start", "--once", "--unmerged", "--outbox", str(tmp_path / "o"),
                     "--run", "agent"]) == 0
    out, err = capsys.readouterr()
    assert out == "No jobs wait.\n" and "set `git.writes: true` in connections.yml" in err


# --- the runner's side ------------------------------------------------------------------------------------------------
def test_a_zone_that_may_push_gets_no_land_folder_and_its_run_names_no_commit(pol, tmp_path):
    world, ledger = World(tmp_path), SQLiteLedger()
    engine.apply(filed(), pol, ledger)
    seen = {}

    def agent(command, env, timeout):
        seen.update(env)
        return 0
    r = runner(world, pol, tmp_path, agent, ledger, job())
    r.zones = (zones.Zone("worker", label="mandately.zone=worker", keys=("ANTHROPIC_API_KEY",), push=True),)
    r.drain()
    assert "MANDATELY_LAND" not in seen and "head" not in ledger.get("board:WX-12/runs/j1").data


@pytest.mark.parametrize("leave, why", [
    ("link", "work.bundle is a link, so the runner did not read it"),
    ("thin", "work.bundle does not read as a whole git bundle"),
    ("junk", "work.bundle does not read as a whole git bundle"),
])
def test_a_bundle_the_runner_cannot_take_is_named_on_the_run_and_nothing_lands(pol, tmp_path, leave, why):
    world, ledger = World(tmp_path), SQLiteLedger()
    engine.apply(filed(), pol, ledger)
    secret = tmp_path / "runner-only.env"
    secret.write_text("TOKEN=x\n")

    def agent(command, env, timeout):
        land = Path(env["MANDATELY_LAND"]) / "work.bundle"
        world.commit("src/login/form.py", "form = 3\n")
        if leave == "link":
            land.symlink_to(secret)
        elif leave == "thin":
            git(world.work, "bundle", "create", "--quiet", str(land), "HEAD~1..HEAD")
        else:
            land.write_text("not a bundle\n")
        return 0
    r = runner(world, pol, tmp_path, agent, ledger, job())
    r.drain()
    run = ledger.get("board:WX-12/runs/j1")
    assert "head" not in run.data and run.data["bundle"].startswith(why)
    review(ledger, pol, passed(git(world.work, "rev-parse", "HEAD"), 200))
    assert r.land() == lander.Result() and world.sent == []


def test_the_outbox_takes_a_bundle_by_its_head_and_keeps_each_job_apart(tmp_path):
    world = World(tmp_path)
    box = outbox.Outbox(tmp_path / "outbox")
    assert box.take("WX-12", "j9") == (None, None)                          # the agent left nothing
    sha = world.commit("src/a.py", "a = 1\n")
    git(world.work, "bundle", "create", "--quiet", str(box.hand_off("j9") / "work.bundle"), "HEAD")
    assert box.take("WX-12", "j9") == (sha, None)
    assert git(box.repo, "rev-parse", "refs/mandately/WX-12/j9") == sha


def test_the_job_names_where_its_work_lands():
    assert jobs.Job.read({"issue": "wx-1", "agent": "a", "scope": ["wexby/api:src/x.py", "wexby/api:y"]}).lands_in() \
        == "wexby/api"
    assert jobs.Job.read({"issue": "wx-1", "agent": "a", "scope": ["wexby/api:x", "wexby/web:y"]}).lands_in() is None
    assert jobs.Job.read({"issue": "wx-1", "agent": "a", "repo": "wexby/web", "scope": ["wexby/api:x"]}).lands_in() \
        == "wexby/web"


def test_a_run_whose_repository_the_connection_does_not_name_is_refused(pol, tmp_path):
    world, ledger = World(tmp_path), SQLiteLedger()
    engine.apply(filed(), pol, ledger)
    r = runner(world, pol, tmp_path, Agent(world), ledger, job(repo="wexby/web"))
    r.drain()
    review(ledger, pol, passed(git(world.work, "rev-parse", "HEAD"), 200))
    got = r.land()
    assert got.refused == 1 and world.sent == []
    [t] = [t for t in ledger.transitions("board:WX-12") if t.rule == "lander.refused"]
    assert "names the repository wexby/web, which the git connection does not name" in t.reason


# --- the git connection's `land` --------------------------------------------------------------------------------------
def outbox_with(world: World, tmp: Path) -> tuple[Path, str]:
    sha = world.commit("src/login/form.py", "form = 4\n")
    box = outbox.Outbox(tmp / "outbox")
    git(world.work, "bundle", "create", "--quiet", str(box.hand_off("j1") / "work.bundle"), "HEAD")
    assert box.take("WX-12", "j1")[0] == sha
    return box.repo, sha


def test_github_land_refuses_before_any_write(tmp_path):
    world = World(tmp_path)
    source, sha = outbox_with(world, tmp_path)
    with pytest.raises(WritesOff):
        world.forge(writes=False).land("wexby/api", "WX-12", sha, str(source), "t", "b")
    f = world.forge()
    with pytest.raises(ValueError, match="not one of the git connection's repos"):
        f.land("wexby/web", "WX-12", sha, str(source), "t", "b")
    with pytest.raises(ValueError, match="holds no commit"):
        f.land("wexby/api", "WX-12", "e" * 40, str(source), "t", "b")
    with pytest.raises(ValueError, match="names no land branch"):
        f.land("wexby/api", "../main", sha, str(source), "t", "b")
    assert world.sent == [] and world.branch("land/WX-12") is None


def test_github_land_never_reuses_a_merged_pull_requests_head(tmp_path):
    world = World(tmp_path)
    source, sha = outbox_with(world, tmp_path)
    world.pulls.append({"number": 7, "state": "closed", "merged_at": "2026-11-20T10:00:00Z",
                        "head": {"ref": "land/WX-12", "sha": sha}})
    with pytest.raises(Refused, match="was the head of wexby/api#7"):
        world.forge().land("wexby/api", "WX-12", sha, str(source), "t", "b")
    assert world.sent == [] and world.branch("land/WX-12") is None


@pytest.mark.parametrize("branch", ["kept", "deleted"])
def test_stk_2237_github_land_reopens_the_pull_request_closed_unmerged_at_its_commit(tmp_path, branch):
    """The Lander's land again after its pull request closed unmerged (core.lander `relands`, the control plane's
    cp/steps/land.py:333-345 recheck): the same commit is that pull request, so it is reopened, never a second one, its
    branch put back at the commit when it was deleted. While another pull request is open on the branch, it refuses."""
    world = World(tmp_path)
    source, sha = outbox_with(world, tmp_path)
    if branch == "kept":
        git(world.work, "push", "--quiet", "origin", f"{sha}:refs/heads/land/WX-12")
    world.pulls.append({"number": 7, "state": "closed", "merged_at": None, "html_url": "u7",
                        "head": {"ref": "land/WX-12", "sha": sha}})
    got = world.forge().land("wexby/api", "WX-12", sha, str(source), "t", "b")
    assert (got["state"], got["ref"], world.branch("land/WX-12")) == ("reopened", "wexby/api#7", sha)
    assert [(m, p) for m, p, _ in world.sent if m == "PATCH"] == [("PATCH", "/repos/wexby/api/pulls/7")]
    assert len(world.pulls) == 1 and world.pulls[0]["state"] == "open"
    world.pulls[0]["state"] = "closed"
    world.pulls.append({"number": 8, "state": "open", "head": {"ref": "land/WX-12", "sha": world.main}})
    with pytest.raises(Refused, match="was the head of wexby/api#7"):
        world.forge().land("wexby/api", "WX-12", sha, str(source), "t", "b")


def test_github_land_replaces_a_leftover_branch_and_deletes_its_branch_when_the_pull_request_fails(tmp_path):
    world = World(tmp_path)
    source, sha = outbox_with(world, tmp_path)
    git(world.remote, "update-ref", "refs/heads/land/WX-12", world.main)    # left over, no pull request on it
    f = world.forge()
    world.refuse_pr = True
    with pytest.raises(Exception, match="422"):
        f.land("wexby/api", "WX-12", sha, str(source), "t", "b")
    assert world.branch("land/WX-12") is None                               # deleted again
    assert [m for m, _, _ in world.sent] == ["POST", "DELETE"]
    world.refuse_pr = False
    got = f.land("wexby/api", "WX-12", sha, str(source), "t", "b")
    assert (got["state"], got["ref"], world.branch("land/WX-12")) == ("opened", "wexby/api#31", sha)
    assert f.land("wexby/api", "WX-12", sha, str(source), "t", "b")["state"] == "open"
    assert len(world.pulls) == 1


def test_github_land_pushes_over_https_with_the_token_in_gits_environment_only(tmp_path, monkeypatch):
    world = World(tmp_path)
    source, sha = outbox_with(world, tmp_path)
    f = github.GitHubForge(repos=["wexby/api"], token=TOKEN, transport=world, writes=True)
    f.http.sleep = lambda s: None
    calls, real = [], subprocess.run

    def run(cmd, **kw):
        if "push" in cmd:
            calls.append((cmd, kw["env"]))
            return subprocess.CompletedProcess(cmd, 0, "", "")
        return real(cmd, **kw)
    monkeypatch.setattr(github.subprocess, "run", run)
    f.land("wexby/api", "WX-12", sha, str(source), "t", "b")
    [(cmd, env)] = calls
    assert cmd[-2:] == ["https://github.com/wexby/api.git", f"{sha}:refs/heads/land/WX-12"]
    assert "--force-with-lease=refs/heads/land/WX-12:" in cmd and not any(TOKEN in w for w in cmd)
    assert env["GITHUB_TOKEN"] == TOKEN                 # the one helper answers git with it (adapters/gitcred.py)
    assert ("credential.helper", gitcred.helper(host="github.com")) in [(env[f"GIT_CONFIG_KEY_{i}"], env[f"GIT_CONFIG_VALUE_{i}"])
                                                       for i in range(int(env["GIT_CONFIG_COUNT"]))]


@pytest.mark.parametrize("how, raised", [(502, HttpError), ("lost", TransportError)])
def test_github_land_keeps_its_branch_when_github_may_have_opened_the_pull_request(tmp_path, how, raised):
    world = World(tmp_path)
    source, sha = outbox_with(world, tmp_path)
    f = world.forge()
    world.pr_fails = (how, True)                    # GitHub opened it; the answer was a 502 or never came
    with pytest.raises(raised):
        f.land("wexby/api", "WX-12", sha, str(source), "t", "b")
    assert world.branch("land/WX-12") == sha and [m for m, _, _ in world.sent] == ["POST"]     # no DELETE
    world.pr_fails = None
    got = f.land("wexby/api", "WX-12", sha, str(source), "t", "b")
    assert (got["state"], got["ref"], len(world.pulls)) == ("open", "wexby/api#31", 1)
    assert [m for m, _, _ in world.sent] == ["POST"]                                        # nothing written again


@pytest.mark.parametrize("how, raised", [(502, HttpError), ("lost", TransportError)])
def test_github_land_asks_again_for_a_pull_request_github_did_not_open(tmp_path, how, raised):
    world = World(tmp_path)
    source, sha = outbox_with(world, tmp_path)
    f = world.forge()
    world.pr_fails = (how, False)
    with pytest.raises(raised):
        f.land("wexby/api", "WX-12", sha, str(source), "t", "b")
    assert world.branch("land/WX-12") == sha and world.pulls == []
    world.pr_fails = None
    got = f.land("wexby/api", "WX-12", sha, str(source), "t", "b")         # the branch is at sha: the push is a no-op
    assert (got["state"], world.branch("land/WX-12"), len(world.pulls)) == ("opened", sha, 1)
    assert [m for m, _, _ in world.sent] == ["POST", "POST"]


# --- the git connection's `propose`, the same rule: only a refusal deletes the branch -----------------------------
def test_github_propose_deletes_its_branch_when_github_refuses_the_pull_request(tmp_path):
    world = World(tmp_path)
    world.refuse_pr = True
    with pytest.raises(HttpError, match="422"):
        world.forge().propose("wexby/api", "rules/x.yml", "a: 1\n", "t", "b", "mandately/x")
    assert [m for m, _, _ in world.sent] == ["POST", "PUT", "POST", "DELETE"]
    assert world.branch("mandately/x") is None


@pytest.mark.parametrize("where", ["PUT", "POST"])
@pytest.mark.parametrize("how, raised", [(502, HttpError), ("lost", TransportError)])
def test_github_propose_keeps_its_branch_when_github_may_have_done_the_write(tmp_path, where, how, raised):
    world = World(tmp_path)
    f = world.forge()
    if where == "PUT":
        world.put_fails = how
    else:
        world.pr_fails = (how, True)
    with pytest.raises(raised):
        f.propose("wexby/api", "rules/x.yml", "a: 1\n", "t", "b", "mandately/x")
    assert "DELETE" not in [m for m, _, _ in world.sent] and world.branch("mandately/x") == world.main
    world.put_fails, world.pr_fails = None, None
    with pytest.raises(ValueError, match="an equal proposal is open"):      # never a second one on that branch
        f.propose("wexby/api", "rules/x.yml", "a: 1\n", "t", "b", "mandately/x")
    assert len(world.pulls) == (1 if where == "POST" else 0)


# --- runs a board's own daemon starts (STK-3042 B23) ------------------------------------------------------------------
# On a team whose board starts the agents' runs itself (the operating team's Multica daemon), no runner hands work in: each agent
# commits on `agent/<agent>/<issue>` in its zone's clone, a folder of clones on the runner's machine that the stack
# reads (MANDATELY_ZONE_CLONES). The lander fetches the reviewed commit from there into its own repository and pushes
# it from that one, so nothing the agent left in its clone runs.
T1 = T0 + timedelta(hours=5)


class ZoneClones:
    """A zone of the board's daemon: a folder of clones, one per repository and named for it (`api` for `wexby/api`),
    where the agent commits on its own branch and never pushes."""

    def __init__(self, world: World, tmp: Path, agent: str = "lander-claude-opus-5-5") -> None:
        self.folder = tmp / "zone" / "repos"
        self.clone = self.folder / "api"
        subprocess.run([*GIT, "clone", "--quiet", str(world.remote), str(self.clone)], check=True, capture_output=True)
        self.agent = agent

    def commit(self, issue: str = "wx-12", path: str = "src/login/form.py", text: str = "form = 1\n") -> str:
        branch = f"agent/{self.agent}/{issue}"
        have = subprocess.run(["git", "-C", str(self.clone), "rev-parse", "--verify", "--quiet", f"refs/heads/{branch}"],
                              capture_output=True).returncode == 0
        git(self.clone, "checkout", "--quiet", *([branch] if have else ["-b", branch, "origin/main"]))
        (self.clone / path).parent.mkdir(parents=True, exist_ok=True)
        (self.clone / path).write_text(text)
        git(self.clone, "add", path)
        git(self.clone, "commit", "--quiet", "-m", f"{issue}: change {path}")
        return git(self.clone, "rev-parse", "HEAD")

    def files(self) -> dict[str, tuple[int, int]]:
        """Every file in the clone's git folder, with its size and time: what the lander may never change."""
        g = self.clone / ".git"
        return {str(p.relative_to(g)): (p.stat().st_size, p.stat().st_mtime_ns) for p in g.rglob("*") if p.is_file()}


def zone_lands(zone: ZoneClones, tmp: Path) -> clones.Clones:
    return clones.Clones([zone.folder], tmp / "state" / "git" / "lands")


def test_a_reviewed_commit_on_an_agents_branch_in_a_zones_clone_becomes_one_pull_request_from_the_lander(pol, tmp_path):
    world, ledger = World(tmp_path), SQLiteLedger()
    engine.apply(filed(), pol, ledger)
    zone = ZoneClones(world, tmp_path)
    sha = zone.commit()
    zone.commit(issue="wx-120", path="src/other.py")                      # another issue's branch: never WX-12's
    git(zone.clone, "checkout", "--quiet", "agent/lander-claude-opus-5-5/wx-12")
    before = zone.files()
    f, lands = world.forge(), zone_lands(zone, tmp_path)
    assert lander.run_clones(f, lands, pol, ledger, T1) == lander.Result()  # no review yet: nothing lands
    assert world.sent == [] and not (tmp_path / "state").exists()          # nor is anything fetched

    review(ledger, pol, passed(sha, 200))
    got = lander.run_clones(f, lands, pol, ledger, T1)
    assert (got.opened, got.updated, got.refused, got.failed) == (1, 0, 0, [])
    assert world.branch("land/WX-12") == sha                                # the reviewed commit itself, unchanged
    [(method, path, body)] = world.sent
    assert (method, path, body["head"], body["base"]) == ("POST", "/repos/wexby/api/pulls", "land/WX-12", "main")
    assert body["title"] == "WX-12: Mirror the login page"
    assert sha in body["body"] and "`agent/lander-claude-opus-5-5/wx-12`" in body["body"]
    assert str(tmp_path) not in body["body"]                               # no path on the machine goes to GitHub
    assert set(world.auth) == {f"Bearer {TOKEN}"}                           # every call as the connection's login
    row = ledger.get("git:wexby/api#31")
    assert (row.kind, row.data["issue"], row.data["head_sha"], row.refs) == ("land", "WX-12", sha, ["board:WX-12"])
    assert row.data["landed_for"] == {"role": "Lander", "head": sha, "branch": "land/WX-12",
                                      "from": "agent/lander-claude-opus-5-5/wx-12", "at": T1.isoformat()}
    [t] = list(ledger.transitions(row.id))
    assert (t.rule, t.actor, t.verdict) == ("lander.opened", "mandately-lander", "record")
    assert t.reason == f"Opened wexby/api#31 from {sha[:7]}, the commit Reviewer passed."
    assert zone.files() == before                                           # nothing written in the agent's clone

    # the same commit passed again, on a later pass and in a second review: nothing new opens
    assert lander.run_clones(f, lands, pol, ledger, T1) == lander.Result()
    review(ledger, pol, passed(sha, 210))
    assert lander.run_clones(f, lands, pol, ledger, T1) == lander.Result()
    assert len(world.sent) == 1 and len(world.pulls) == 1


def test_stk_5702_a_trial_of_an_outside_pull_request_lands_as_a_draft_and_one_without_the_mark_as_before(pol, tmp_path):
    """STK-5702: an issue whose `public_pr` mark (playbooks.yml `marks`) names an outside pull request it tries against
    main lands its passed commit as a draft pull request, which core.integrator never merges nor brings up to date
    (test_integrator_shipper), its body saying why. Without the mark the land sends no `draft` at all (the done-when
    test above, unchanged)."""
    world, ledger = World(tmp_path), SQLiteLedger()
    engine.apply(filed(public_pr="wexby/public#12"), pol, ledger)
    zone = ZoneClones(world, tmp_path)
    sha = zone.commit()
    review(ledger, pol, passed(sha, 200))
    got = lander.run_clones(world.forge(), zone_lands(zone, tmp_path), pol, ledger, T1)
    assert (got.opened, got.refused, got.failed) == (1, 0, [])
    [(method, path, body)] = world.sent
    assert (method, path, body["head"], body["draft"]) == ("POST", "/repos/wexby/api/pulls", "land/WX-12", True)
    assert "It is a draft: WX-12 tries wexby/public#12 against main." in body["body"]
    assert world.pulls[0]["draft"] is True and world.branch("land/WX-12") == sha
    assert ledger.get("git:wexby/api#31").data["landed_for"]["head"] == sha

    plain = World(tmp_path / "plain")                     # the same land without the mark: no `draft` is sent
    plain.commit("src/login/form.py", "form = 1\n")
    source = plain.work
    plain.forge().land("wexby/api", "WX-12", git(source, "rev-parse", "HEAD"), str(source), "t", "b")
    assert "draft" not in plain.sent[0][2] and plain.pulls[0]["draft"] is False


def test_stk_5702_github_lands_a_draft_and_its_by_hand_commands_open_one(tmp_path, monkeypatch):
    """`draft` opens the pull request as GitHub's draft; one already open keeps its own, and when the push is refused
    for a permission the commands a person runs open a draft too."""
    world = World(tmp_path)
    source, sha = outbox_with(world, tmp_path)
    f = world.forge()
    got = f.land("wexby/api", "WX-12", sha, str(source), "t", "b", draft=True)
    assert got["state"] == "opened" and world.sent[0][2]["draft"] is True and world.pulls[0]["draft"] is True
    assert f.land("wexby/api", "WX-12", sha, str(source), "t", "b", draft=True)["state"] == "open"
    def refused(*args):
        raise Unpermitted("github", "the push", "workflows", "the token lacks workflows")
    monkeypatch.setattr(f, "_land", refused)
    with pytest.raises(Unpermitted) as err:
        f.land("wexby/api", "WX-13", sha, str(source), "t", "b", draft=True)
    assert err.value.how[1].endswith(" --draft")


def test_a_newer_reviewed_commit_on_the_branch_moves_the_pull_request(pol, tmp_path):
    world, ledger = World(tmp_path), SQLiteLedger()
    engine.apply(filed(), pol, ledger)
    zone = ZoneClones(world, tmp_path)
    f, lands = world.forge(), zone_lands(zone, tmp_path)
    review(ledger, pol, passed(zone.commit(), 200))
    lander.run_clones(f, lands, pol, ledger, T1)
    second = zone.commit(text="form = 2\n")
    review(ledger, pol, passed(second, 300))
    got = lander.run_clones(f, lands, pol, ledger, T1)
    assert (got.opened, got.updated) == (0, 1)
    assert world.branch("land/WX-12") == second and len(world.pulls) == 1
    [_, t] = list(ledger.transitions("git:wexby/api#31"))
    assert t.rule == "lander.updated"


def test_the_branch_is_the_issues_whatever_its_case_and_only_its_own(pol, tmp_path):
    world, ledger = World(tmp_path), SQLiteLedger()
    engine.apply(filed(), pol, ledger)
    zone = ZoneClones(world, tmp_path)
    sha = zone.commit(issue="WX-12")
    review(ledger, pol, passed(sha, 200))
    assert lander.run_clones(world.forge(), zone_lands(zone, tmp_path), pol, ledger, T1).opened == 1
    assert world.branch("land/WX-12") == sha


def test_stk_3381_a_passed_commit_on_the_runtimes_suffixed_branch_lands_and_a_near_name_is_still_refused(pol, tmp_path):
    """STK-3195's `1dc238ba2`, passed on `agent/lander/stk-3195-df39cee78676`, was refused and never landed. A branch
    whose suffix is not the runtime's 12 hex digits is another name, not the issue's."""
    world, ledger = World(tmp_path), SQLiteLedger()
    engine.apply(filed(), pol, ledger)
    zone = ZoneClones(world, tmp_path)
    other = zone.commit(issue="wx-12-notahex12345", path="src/other.py")
    sha = zone.commit(issue="wx-12-df39cee78676", path="src/login/form.py", text="form = 2\n")
    review(ledger, pol, passed(other, 190))
    got = lander.run_clones(world.forge(), zone_lands(zone, tmp_path), pol, ledger, T1)
    assert (got.opened, got.refused) == (0, 1) and world.branch("land/WX-12") is None   # on no branch of WX-12's
    review(ledger, pol, passed(sha, 200))
    got = lander.run_clones(world.forge(), zone_lands(zone, tmp_path), pol, ledger, T1)
    assert (got.opened, got.refused, got.failed) == (1, 0, [])
    assert world.branch("land/WX-12") == sha


def test_stk_3702_a_renamed_agents_branch_is_the_issues_and_its_own_retry_suffix_is_not(pol, tmp_path):
    """STK-2024: the Runner was renamed from "Runner (Claude Sonnet 5.5)" to "Runner" and committed its fix on
    `agent/runner/stk-2024-r2`, a branch it made itself (its reflog: "Created from 8eefb9a3...", 2026-11-15 21:40Z; no
    board runtime makes an `-r<N>` suffix). The pass at `18c281ec` was refused as on none of the issue's branches, which
    listed only `agent/runner-claude-sonnet-5-5/stk-2024`. Every agent's branch of the issue is read, so the rename
    alone loses nothing: the branch under the new name lands. The `-r2` name stays another issue's."""
    world, ledger = World(tmp_path), SQLiteLedger()
    engine.apply(filed(), pol, ledger)
    zone = ZoneClones(world, tmp_path, agent="runner-claude-sonnet-5-5")
    zone.commit(issue="wx-12", path="src/old.py")
    zone.agent = "runner"
    retry = zone.commit(issue="wx-12-r2", path="src/login/form.py")
    review(ledger, pol, passed(retry, 190))
    got = lander.run_clones(world.forge(), zone_lands(zone, tmp_path), pol, ledger, T1)
    assert (got.opened, got.refused) == (0, 1) and world.branch("land/WX-12") is None
    sha = zone.commit(issue="wx-12", path="src/login/form.py", text="form = 2\n")
    review(ledger, pol, passed(sha, 200))
    got = lander.run_clones(world.forge(), zone_lands(zone, tmp_path), pol, ledger, T1)
    assert (got.opened, got.refused, got.failed) == (1, 0, []) and world.branch("land/WX-12") == sha


def test_nothing_the_agent_left_in_its_clone_runs_and_the_push_goes_where_the_connection_says(pol, tmp_path):
    """The clone is the agent's to write: its config, hooks and helpers must never run on the lander's machine, where
    the git connection's token is. A git command run in the clone would read them; the lander runs none there."""
    world, ledger = World(tmp_path), SQLiteLedger()
    engine.apply(filed(), pol, ledger)
    zone = ZoneClones(world, tmp_path)
    sha = zone.commit()
    ran, tool, elsewhere = tmp_path / "ran", tmp_path / "planted.sh", tmp_path / "elsewhere.git"
    tool.write_text(f"#!/bin/sh\necho \"$0 $*\" >> {ran}\ncat >/dev/null\n")
    tool.chmod(0o755)
    subprocess.run(["git", "init", "--quiet", "--bare", str(elsewhere)], check=True)
    for key, value in (("core.fsmonitor", str(tool)), ("credential.helper", f"!{tool}"), ("core.sshCommand", str(tool)),
                       ("uploadpack.packObjectsHook", str(tool)), ("core.hooksPath", str(tmp_path / "hooks")),
                       (f"url.{elsewhere}.pushInsteadOf", str(world.remote)),
                       (f"url.{elsewhere}.insteadOf", str(world.remote))):
        git(zone.clone, "config", key, value)
    (tmp_path / "hooks").mkdir()
    for hook in ("pre-push", "reference-transaction", "post-checkout", "pre-auto-gc", "post-update"):
        for d in (tmp_path / "hooks", zone.clone / ".git" / "hooks"):
            (d / hook).write_text(f"#!/bin/sh\n{tool} {hook}\n")
            (d / hook).chmod(0o755)
    review(ledger, pol, passed(sha, 200))
    got = lander.run_clones(world.forge(), zone_lands(zone, tmp_path), pol, ledger, T1)
    assert (got.opened, got.failed) == (1, []) and world.branch("land/WX-12") == sha
    assert not ran.exists()
    assert subprocess.run(["git", "-C", str(elsewhere), "for-each-ref"], capture_output=True, text=True).stdout == ""


def test_a_clone_another_user_owns_is_trusted_for_that_read_alone(pol, tmp_path, monkeypatch):
    """The agents' clones belong to their user, not the watch's (the stack's uid 10001), and git refuses another user's
    repository unless `safe.directory` names it. Its local transport drops `-c` settings before `upload-pack` runs in
    the clone, so the Lander's git reads a config of its own naming the clone and its own repository alone (seen in
    the stack's image, 2026-11-11). git's test switch makes every repository look another user's."""
    world, ledger = World(tmp_path), SQLiteLedger()
    engine.apply(filed(), pol, ledger)
    zone = ZoneClones(world, tmp_path)
    sha = zone.commit()
    switch = {"GIT_TEST_ASSUME_DIFFERENT_OWNER": "1", "GIT_CONFIG_GLOBAL": os.devnull}
    probe = subprocess.run(["git", "-c", f"safe.directory={zone.clone}/.git", "ls-remote", str(zone.clone)],
                           capture_output=True, text=True, env={**os.environ, **switch}, cwd=tmp_path)
    if probe.returncode == 0:
        pytest.skip("this git has no test switch for a repository another user owns")
    assert "dubious ownership" in probe.stderr                              # `-c` does not reach the clone's side
    real = clones._env
    monkeypatch.setattr(clones, "_env", lambda: {**real(), "GIT_TEST_ASSUME_DIFFERENT_OWNER": "1"})
    review(ledger, pol, passed(sha, 200))
    got = lander.run_clones(world.forge(), zone_lands(zone, tmp_path), pol, ledger, T1)
    assert (got.opened, got.failed) == (1, []) and world.branch("land/WX-12") == sha
    lands = tmp_path / "state" / "git" / "lands"
    assert (lands / "gitconfig").read_text() == (f'[safe]\n\tdirectory = "{lands / "wexby-api.git"}"\n'
                                                 f'\tdirectory = "{zone.clone}"\n\tdirectory = "{zone.clone}/.git"\n')


def test_a_pass_at_a_commit_on_none_of_the_issues_agent_branches_is_refused_with_its_reason_once(pol, tmp_path):
    world, ledger = World(tmp_path), SQLiteLedger()
    engine.apply(filed(), pol, ledger)
    zone = ZoneClones(world, tmp_path)
    zone.commit()
    other = zone.commit(issue="wx-13", path="src/other.py")                # WX-13's work, passed on WX-12
    f, lands = world.forge(), zone_lands(zone, tmp_path)
    review(ledger, pol, passed(other, 200))
    got = lander.run_clones(f, lands, pol, ledger, T1)
    assert (got.opened, got.refused, got.failed) == (0, 1, []) and world.sent == []
    [t] = [t for t in ledger.transitions("board:WX-12") if t.rule == "lander.refused"]
    assert (t.verdict, t.actor) == ("refuse", "mandately-lander")
    assert t.reason == (f"Reviewer passed {other[:7]}, which is on none of WX-12's agent branches "
                        "(agent/lander-claude-opus-5-5/wx-12), so it is not landed. Review the commit its branch holds.")
    assert lander.run_clones(f, lands, pol, ledger, T1).refused == 0      # once per commit


def refusals(ledger: SQLiteLedger) -> list[str]:
    return [t.event for t in ledger.transitions("board:WX-12") if t.rule.startswith(f"{lander.RULE}.")]


def test_stk_4486_a_pass_refused_as_on_no_agent_branch_lands_once_its_branch_holds_it_with_one_refusal(pol, tmp_path):
    """STK-2024: 18c281ec, passed on 2026-11-15 while only the host's clone held it, was refused as on none of the
    issue's agent branches. Pushed to that branch on 2026-11-22 and passed again, it never landed: a refused commit
    was never looked up again. The control plane tried every approved part on each pass (cp/steps/land.py:372-423)."""
    world, ledger = World(tmp_path), SQLiteLedger()
    engine.apply(filed(), pol, ledger)
    zone = ZoneClones(world, tmp_path)
    zone.commit()
    sha = zone.commit(issue="wx-13", path="src/login/form.py", text="form = 2\n")    # on no branch of WX-12's yet
    f, lands = world.forge(), zone_lands(zone, tmp_path)
    review(ledger, pol, passed(sha, 200))
    got = lander.run_clones(f, lands, pol, ledger, T1)
    assert (got.opened, got.refused, got.failed) == (0, 1, []) and world.sent == []
    assert lander.run_clones(f, lands, pol, ledger, T1) == lander.Result()          # still on none: nothing new said
    git(zone.clone, "branch", "--quiet", "-f", "agent/lander-claude-opus-5-5/wx-12", sha)     # its branch holds it now
    got = lander.run_clones(f, lands, pol, ledger, T1)
    assert (got.opened, got.updated, got.refused, got.failed) == (1, 0, 0, [])
    assert world.branch("land/WX-12") == sha
    assert ledger.get("git:wexby/api#31").data["landed_for"]["from"] == "agent/lander-claude-opus-5-5/wx-12"
    review(ledger, pol, passed(sha, 300))                                           # passed again: nothing new
    assert lander.run_clones(f, lands, pol, ledger, T1) == lander.Result() and len(world.pulls) == 1
    assert refusals(ledger) == [f"{lander.MARK}WX-12:{sha}:refused"]               # one refusal in all
    assert [u["sha"] for u in ledger.get("board:WX-12").data[lander.UNTOLD]] == [sha]


def test_stk_4486_a_pass_found_in_none_before_the_one_that_lands_later_stays_replaced(pol, tmp_path):
    """Two passes on none of the issue's agent branches: the later one is refused, and when its branch holds it, it
    lands. The earlier one, replaced when the later one was refused, is neither refused nor landed then."""
    world, ledger = World(tmp_path), SQLiteLedger()
    engine.apply(filed(), pol, ledger)
    zone = ZoneClones(world, tmp_path)
    zone.commit()
    old = zone.commit(issue="wx-13", path="src/other.py")
    sha = zone.commit(issue="wx-14", path="src/login/form.py", text="form = 2\n")
    f, lands = world.forge(), zone_lands(zone, tmp_path)
    review(ledger, pol, passed(old, 190), passed(sha, 200))
    assert lander.run_clones(f, lands, pol, ledger, T1).refused == 1
    git(zone.clone, "branch", "--quiet", "-f", "agent/lander-claude-opus-5-5/wx-12", sha)
    got = lander.run_clones(f, lands, pol, ledger, T1)
    assert (got.opened, got.refused, got.failed) == (1, 0, []) and world.branch("land/WX-12") == sha
    assert lander.run_clones(f, lands, pol, ledger, T1) == lander.Result()
    assert refusals(ledger) == [f"{lander.MARK}WX-12:{sha}:refused"]
    row = ledger.get("board:WX-12")
    assert [(r["sha"], repo) for r, repo in lander.latest(row, ledger.marks(lander.MARK))] == [(sha, "wexby/api")]


def test_stk_4486_a_newer_review_still_replaces_a_pass_refused_as_on_no_agent_branch(pol, tmp_path):
    """Found on the branch later, the refused commit counts in its repository like any other: the newer pass there is
    the one that lands. A newer pass found in none replaces it there, and it is not looked up again."""
    world, ledger = World(tmp_path), SQLiteLedger()
    engine.apply(filed(), pol, ledger)
    zone = ZoneClones(world, tmp_path)
    zone.commit()
    sha = zone.commit(issue="wx-13", path="src/login/form.py", text="form = 2\n")
    f, lands = world.forge(), zone_lands(zone, tmp_path)
    review(ledger, pol, passed(sha, 200))
    assert lander.run_clones(f, lands, pol, ledger, T1).refused == 1
    git(zone.clone, "branch", "--quiet", "-f", "agent/lander-claude-opus-5-5/wx-12", sha)
    newer = zone.commit(text="form = 3\n")                                         # on top of it, on WX-12's branch
    review(ledger, pol, passed(newer, 300))
    got = lander.run_clones(f, lands, pol, ledger, T1)
    assert (got.opened, got.updated, got.refused, got.failed) == (1, 0, 0, [])
    assert world.branch("land/WX-12") == newer and len(world.sent) == 1            # the refused one never lands
    assert lander.run_clones(f, lands, pol, ledger, T1) == lander.Result()

    world, ledger = World(tmp_path / "b"), SQLiteLedger()
    engine.apply(filed(), pol, ledger)
    zone = ZoneClones(world, tmp_path / "b")
    zone.commit()
    sha = zone.commit(issue="wx-13", path="src/login/form.py", text="form = 2\n")
    other = zone.commit(issue="wx-14", path="src/other.py")
    f, lands = world.forge(), zone_lands(zone, tmp_path / "b")
    review(ledger, pol, passed(sha, 200))
    lander.run_clones(f, lands, pol, ledger, T1)
    review(ledger, pol, passed(other, 300))                                         # a newer pass, on none either
    assert lander.run_clones(f, lands, pol, ledger, T1).refused == 1
    git(zone.clone, "branch", "--quiet", "-f", "agent/lander-claude-opus-5-5/wx-12", sha)
    assert lander.run_clones(f, lands, pol, ledger, T1) == lander.Result() and world.sent == []


def test_stk_4486_a_pass_at_a_commit_main_has_stays_refused_and_is_not_looked_up_again(pol, tmp_path, monkeypatch):
    """Every agent branch holds main's history, so main's commit is on the branch, yet it is never landed."""
    world, ledger = World(tmp_path), SQLiteLedger()
    engine.apply(filed(), pol, ledger)
    zone = ZoneClones(world, tmp_path)
    zone.commit()
    f, lands = world.forge(), zone_lands(zone, tmp_path)
    review(ledger, pol, passed(world.main, 200))
    assert lander.run_clones(f, lands, pol, ledger, T1).refused == 1
    monkeypatch.setattr(lands, "find", lambda *a: pytest.fail("a commit main has was looked up again"))
    assert lander.run_clones(f, lands, pol, ledger, T1) == lander.Result() and world.sent == []
    assert refusals(ledger) == [f"{lander.MARK}WX-12:{world.main}:refused"]


ON_MAIN_RUN = Row(id="board:WX-12/runs/r1", kind="run", state="completed", opened=T0, updated=T0, closed=T0,
                  data={"request": "WX-12", "agent": "multica-agent:a-claude",
                        "heads": {"wexby/api": {"agent/lander-claude-opus-5-5/wx-12": "b" * 40}}})
ON_MAIN_CHANGE = Row(id="git:wexby/api#7", kind="land", state="open", opened=T0, updated=T0,
                     data={"issue": "WX-12", "repo": "wexby/api", "head": "c" * 40})


@pytest.mark.parametrize("held, then", [
    (None, "Nothing else of WX-12 lands either: pass it with `lands: none`, which closes it."),
    (ON_MAIN_RUN, "Review the commit its branch holds."),
    (ON_MAIN_CHANGE, "Review the commit its branch holds."),
], ids=["nothing-lands", "a-branch-head-main-lacks", "an-open-change"])
def test_a_pass_at_a_commit_main_has_already_is_refused_with_its_reason(pol, tmp_path, held, then):
    """The agent's branch holds main's history too: a commit already on main has nothing to land. With nothing else of
    the issue to land (core.review `pending`), the refusal says to pass it with `lands: none`: on 2026-12-10 read-only
    STK-5027, passed at its base 0e08bfe5, stood in `built` 26 minutes on "Review the commit its branch holds", which no
    branch held. A branch head main lacks or an open change keeps today's words."""
    world, ledger = World(tmp_path), SQLiteLedger()
    engine.apply(filed(), pol, ledger)
    zone = ZoneClones(world, tmp_path)
    zone.commit()
    if held is not None:
        ledger.put(held)
    review(ledger, pol, passed(world.main, 200))
    got = lander.run_clones(world.forge(), zone_lands(zone, tmp_path), pol, ledger, T1)
    assert (got.opened, got.refused) == (0, 1) and world.sent == []
    [t] = [t for t in ledger.transitions("board:WX-12") if t.rule == "lander.refused"]
    assert t.reason == (f"Reviewer passed {world.main[:7]}, which main has already, so there is nothing to land. "
                        f"{then}")


def test_an_issue_with_no_agent_branch_in_any_zone_is_left_alone(pol, tmp_path):
    """A commit a person or a session pushed and asked the review of is a change already: not the lander's."""
    world, ledger = World(tmp_path), SQLiteLedger()
    engine.apply(filed(), pol, ledger)
    zone = ZoneClones(world, tmp_path)
    zone.commit(issue="wx-120")
    review(ledger, pol, passed(world.commit("README.md", "a session's\n"), 200))
    assert lander.run_clones(world.forge(), zone_lands(zone, tmp_path), pol, ledger, T1) == lander.Result()
    assert world.sent == [] and ledger.marks(lander.MARK) == {}
    assert not [t for t in ledger.transitions("board:WX-12") if t.rule.startswith("lander.")]


def test_a_passed_commit_of_agent_work_that_no_clone_holds_is_said_once_and_still_lands_later(pol, tmp_path):
    """STK-2024 on 2026-11-17: the pass of 18c281ec was only in a worker's clone, and Mandately held it in `built`
    without a word: no land branch and no refusal."""
    world, ledger = World(tmp_path), SQLiteLedger()
    engine.apply(filed(), pol, ledger)
    ledger.put(Row("run:r1", "run", "done", T0, T0, data={"request": "WX-12", "agent": "claude"}))   # an agent built it
    zone = ZoneClones(world, tmp_path)
    zone.commit(issue="wx-120")
    sha = world.commit("README.md", "only in a worker's clone\n")
    review(ledger, pol, passed(sha, 200))
    for _ in range(2):
        assert lander.run_clones(world.forge(), zone_lands(zone, tmp_path), pol, ledger, T1) == lander.Result()
    said = [t.reason for t in ledger.transitions("board:WX-12") if t.rule == f"{lander.RULE}.unfound"]
    assert said == [f"Passed {sha[:7]}, which no clone this Lander reads holds on an agent branch of WX-12, so it is "
                    "not landed. It lands once its agent branch holds it."]
    assert [u["sha"] for u in ledger.get("board:WX-12").data[lander.UNTOLD]] == [sha]     # said on the issue too
    assert world.sent == [] and ledger.marks(lander.MARK) == {}                            # never marked landed


def test_a_commit_that_is_already_a_changes_head_is_that_changes(pol, tmp_path):
    world, ledger = World(tmp_path), SQLiteLedger()
    engine.apply(filed(), pol, ledger)
    zone = ZoneClones(world, tmp_path)
    sha = zone.commit()
    engine.apply(Event("git", "pr.opened", T0 + timedelta(minutes=100), "wexby/api#7", ANN,
                       {"head_sha": sha, "branch": "session/form", "title": "WX-12: the form", "repo": "wexby/api",
                        "number": 7}, id="github:wexby/api#7:opened"), pol, ledger)
    review(ledger, pol, passed(sha, 200))
    assert lander.run_clones(world.forge(), zone_lands(zone, tmp_path), pol, ledger, T1) == lander.Result()
    assert world.sent == [] and ledger.marks(lander.MARK) == {}


def test_an_issue_a_runners_run_handed_work_in_for_is_left_to_that_runner(pol, tmp_path):
    world, ledger = World(tmp_path), SQLiteLedger()
    engine.apply(filed(), pol, ledger)
    r = runner(world, pol, tmp_path, Agent(world), ledger, job())
    r.drain()
    zone = ZoneClones(world, tmp_path)
    sha = zone.commit()
    review(ledger, pol, passed(sha, 200))
    assert lander.run_clones(world.forge(), zone_lands(zone, tmp_path), pol, ledger, T1) == lander.Result()
    assert world.sent == []


def test_with_writes_off_or_no_zone_clones_nothing_lands_and_nothing_is_fetched(pol, tmp_path):
    world, ledger = World(tmp_path), SQLiteLedger()
    engine.apply(filed(), pol, ledger)
    zone = ZoneClones(world, tmp_path)
    review(ledger, pol, passed(zone.commit(), 200))
    assert lander.run_clones(world.forge(writes=False), zone_lands(zone, tmp_path), pol, ledger, T1) == lander.Result()
    none = clones.Clones([], tmp_path / "state" / "git" / "lands")
    assert not none and lander.run_clones(world.forge(), none, pol, ledger, T1) == lander.Result()
    assert world.sent == [] and ledger.marks(lander.MARK) == {} and not (tmp_path / "state").exists()


def test_a_clone_git_cannot_read_is_a_failure_tried_again_on_the_next_pass(pol, tmp_path):
    world, ledger = World(tmp_path), SQLiteLedger()
    engine.apply(filed(), pol, ledger)
    zone = ZoneClones(world, tmp_path)
    sha = zone.commit()
    review(ledger, pol, passed(sha, 200))
    objects, moved = zone.clone / ".git" / "objects", tmp_path / "moved-objects"
    shutil.move(str(objects), str(moved))                                   # the clone's objects are gone
    objects.mkdir()
    got = lander.run_clones(world.forge(), zone_lands(zone, tmp_path), pol, ledger, T1)
    assert got.opened == 0 and len(got.failed) == 1 and got.failed[0].startswith("WX-12: ")
    assert ledger.marks(lander.MARK) == {}                                  # not marked: tried again
    shutil.rmtree(objects)
    shutil.move(str(moved), str(objects))
    assert lander.run_clones(world.forge(), zone_lands(zone, tmp_path), pol, ledger, T1).opened == 1


def test_the_zone_clones_setting_names_folders_on_this_machine():
    assert clones.folders("") == [] and clones.folders(None) == []
    assert clones.folders("/srv/zone/repos: /srv/lead/repos:") == [Path("/srv/zone/repos"), Path("/srv/lead/repos")]
    with pytest.raises(ValueError, match="MANDATELY_ZONE_CLONES names folders by their full path"):
        clones.folders("data/repos")


def test_the_watch_lands_in_its_pass_and_says_what_it_could_not(pol, tmp_path):
    from mandately.core import watch as core_watch
    world, ledger = World(tmp_path), SQLiteLedger()
    engine.apply(filed(), pol, ledger)
    zone = ZoneClones(world, tmp_path)
    review(ledger, pol, passed(zone.commit(), 200))
    f = world.forge()

    class Forge(FakeForge):                          # reads nothing new and posts no check: only the land is asked
        repos, writes, land, capabilities = f.repos, True, f.land, frozenset({"land"})

        def events(self, since, until):
            return []
    res = core_watch.run_once(pol, ledger, None, Forge(), start=T0, now=T1, lands=zone_lands(zone, tmp_path))
    assert (res.lands.opened, res.unlanded) == (1, []) and world.branch("land/WX-12") is not None
    assert "1 pull request opened from reviewed work" in watch_lines._done(res)
    res.unlanded = ["WX-12: not landed at 1234567: no answer"]
    assert watch_lines._not_done(res) == ["Not landed: WX-12: not landed at 1234567: no answer. Tried again on the next pass."]


def test_github_land_pushes_as_the_app_even_where_the_machine_has_its_own_git_access(tmp_path, monkeypatch):
    """A GitHub App is the Lander's identity: its push is the App's, never the machine's own access (the stack has
    none), so the branch and the pull request both come from the App."""
    world = World(tmp_path)
    source, sha = outbox_with(world, tmp_path)
    f = github.GitHubForge(repos=["wexby/api"], token=TOKEN, transport=world, writes=True,
                           git_remote="https://github.com/{repo}.git")
    f.http.sleep = lambda s: None
    f.app, f.http.auth = object(), lambda: "ghs_lander"     # as an App connection: each call reads the App's token
    calls, real = [], subprocess.run

    def run(cmd, **kw):
        if "push" in cmd:
            calls.append((cmd, kw["env"]))                                 # GitHub took it: the fake's branch
            real(["git", "-C", str(source), "push", "--quiet", str(world.remote), cmd[-1]], check=True)
            return subprocess.CompletedProcess(cmd, 0, "", "")
        return real(cmd, **kw)
    monkeypatch.setattr(github.subprocess, "run", run)
    assert f.land("wexby/api", "WX-12", sha, str(source), "t", "b")["state"] == "opened"
    [(cmd, env)] = calls
    assert cmd[-2:] == ["https://github.com/wexby/api.git", f"{sha}:refs/heads/land/WX-12"]
    assert gitcred.helper(host="github.com") in env.values() and env["GITHUB_TOKEN"] == "ghs_lander"


# --- a push the git connection may not make: a person lands it, asked once (STK-4125) --------------------------------
def refused_workflows(monkeypatch, pushes: list) -> None:
    """GitHub turns every push away as it does for an App without `workflows`: git's own lines, the reason on the
    `remote rejected` line and "failed to push some refs" last (STK-4041, STK-4081)."""
    real = subprocess.run

    def run(cmd, **kw):
        if "push" in cmd:
            pushes.append(cmd[-1])
            sha, ref = cmd[-1].split(":", 1)
            return subprocess.CompletedProcess(cmd, 1, "", (
                f"To https://github.com/wexby/api.git\n ! [remote rejected] {sha} -> {ref.removeprefix('refs/heads/')} "
                "(refusing to allow a GitHub App to create or update workflow `.github/workflows/ci.yml` without "
                "`workflows` permission)\nerror: failed to push some refs to 'https://github.com/wexby/api.git'\n"))
        return real(cmd, **kw)
    monkeypatch.setattr(github.subprocess, "run", run)


class Asks:
    """The watch's ask poster, as `lander.tell` and core.integrator take it: each ask it was handed, posted."""

    def __init__(self) -> None:
        self.asked: list[tuple[str, str, list]] = []

    def __call__(self, ref, text, who, ask=None):
        self.asked.append((ref, text, list(who)))
        return f"ask-{len(self.asked)}", None


class Said(FakeBoard):
    capabilities = frozenset({"runs"})

    def __init__(self) -> None:
        self.comments: list[tuple[str, str]] = []

    def comment(self, ref, text, mention=()):
        self.comments.append((ref, text))
        return f"c-{len(self.comments)}"


def test_stk_4125_a_workflow_change_the_app_may_not_push_is_said_once_asked_once_and_never_pushed_again(
        pol, tmp_path, monkeypatch):
    world, ledger = World(tmp_path), SQLiteLedger()
    engine.apply(filed(), pol, ledger)
    zone = ZoneClones(world, tmp_path)
    sha = zone.commit(path=".github/workflows/ci.yml", text="on: [pull_request]\n")
    review(ledger, pol, passed(sha, 200))
    pushes: list[str] = []
    refused_workflows(monkeypatch, pushes)
    f, lands = world.forge(), zone_lands(zone, tmp_path)
    got = lander.run_clones(f, lands, pol, ledger, T1)
    assert (got.opened, got.refused, got.failed) == (0, 1, []) and pushes == [f"{sha}:refs/heads/land/WX-12"]
    assert world.pulls == [] and not any(m == "POST" for m, _, _ in world.sent)
    [t] = [t for t in ledger.transitions("board:WX-12") if t.rule.startswith("lander.")]
    assert (t.rule, t.verdict) == ("lander.unpermitted", "refuse")
    assert t.reason.startswith(
        f"The App cannot push `.github/workflows/*`: a person lands it. Reviewer passed {sha[:7]}, and GitHub refused "
        "to let this connection change `.github/workflows/ci.yml` without `workflows` permission, so it is not landed, "
        "and Mandately does not push it again. From a clone that holds")
    assert f"(it came from its branch `agent/lander-claude-opus-5-5/wx-12`)" in t.reason
    assert f"git push git@github.com:wexby/api.git {sha}:refs/heads/land/WX-12\n" in t.reason
    assert ("gh pr create --repo wexby/api --head land/WX-12 --title 'WX-12: Mirror the login page' --body "
            f"'Lands WX-12 at {sha}.'") in t.reason
    for _ in range(3):                                      # the next passes: never pushed again at that commit
        assert lander.run_clones(f, lands, pol, ledger, T1) == lander.Result()
    assert len(pushes) == 1

    board, asks = Said(), Asks()
    assert lander.tell(board, pol, ledger, [], None, T1) == (1, [])     # asks off this pass: said, the ask waits
    assert board.comments == [("WX-12", t.reason)]
    assert lander.tell(board, pol, ledger, [], asks, T1) == (0, [])     # asked on the next, not said again
    [(ref, text, who)] = asks.asked
    assert ref == "WX-12" and who == ["ann"] and len(board.comments) == 1
    assert text.startswith(f"ASK (decide): Land {sha[:7]} of WX-12 by hand: the App cannot push `.github/workflows/*`."
                           f"\nReviewer passed it, and GitHub refused")
    assert "No agent holds that permission, and Mandately does not try it again." in text
    assert f"git push git@github.com:wexby/api.git {sha}:refs/heads/land/WX-12" in text
    [row] = ledger.rows(kind="ask")
    assert (row.id, row.state, row.refs, row.data["rule"]) == (
        f"board:WX-12/asks/landed:WX-12:{sha}:unpermitted", "open", ["board:WX-12"], "permit.person")
    lander.tell(board, pol, ledger, [], asks, T1)
    assert len(asks.asked) == 1 and len(board.comments) == 1 and "refusals" not in ledger.get("board:WX-12").data


def test_stk_4996_the_doctor_lands_a_commit_the_app_may_not_push_and_the_ask_for_a_person_closes(
        pol, tmp_path, monkeypatch):
    """The refusal keeps the commit on its issue's row (`lander.UNPERMITTED`), which core.health names as
    `unpushed_lands` with the words heals.yml's `land_push` needs. `land_one`, run with a key that may push it (the
    doctor's, as the stack runs `mand runner land`), lands it as a pass would: one pull request, its land row, the row's
    mark gone and the ask for a person closed as moved. A commit no person was asked to land is refused."""
    from mandately.core import health
    world, ledger = World(tmp_path), SQLiteLedger()
    engine.apply(filed(), pol, ledger)
    zone = ZoneClones(world, tmp_path)
    sha = zone.commit(path=".github/workflows/ci.yml", text="on: [pull_request]\n")
    review(ledger, pol, passed(sha, 200))
    real = subprocess.run
    refused_workflows(monkeypatch, [])
    lander.run_clones(world.forge(), zone_lands(zone, tmp_path), pol, ledger, T1)
    lander.tell(Said(), pol, ledger, [], Asks(), T1)
    lander.tell(Said(), pol, ledger, [], Asks(), T1)
    assert ledger.get("board:WX-12").data[lander.UNPERMITTED] == {"wexby/api": {"sha": sha, "at": T1.isoformat()}}
    found = health._unpushed_lands([ledger.get("board:WX-12")])
    assert (found.units, found.data["facts"]) == (["board:WX-12"], {"board:WX-12": {"repo": "wexby/api", "sha": sha}})
    with pytest.raises(ValueError, match="has no passed commit 1234567 in wexby/api"):
        lander.land_one(world.forge(), zone_lands(zone, tmp_path), "WX-12", "1234567" + sha[7:], "wexby/api", pol,
                        ledger, T1)
    monkeypatch.setattr(github.subprocess, "run", real)     # a key that may push workflow files: the doctor's
    said = lander.land_one(world.forge(), zone_lands(zone, tmp_path), "wx-12", sha, "wexby/api", pol, ledger, T1)
    assert said == (f"Landed {sha[:7]} of WX-12 in wexby/api: its pull request is open, and its merge check reads it "
                    "as any other.")
    assert len(world.pulls) == 1 and world.branch("land/WX-12") == sha
    assert lander.UNPERMITTED not in ledger.get("board:WX-12").data
    assert health._unpushed_lands([ledger.get("board:WX-12")]) is None
    [ask] = ledger.rows(kind="ask")
    assert (ask.state, ask.closed) == ("moved", T1)
    [land] = ledger.rows(kind="land")
    assert land.data["landed_for"]["by"] == "doctor" and land.data["landed_for"]["head"] == sha


def test_stk_4996_mand_runner_land_lands_with_the_git_connections_key_never_the_machines_access(
        tmp_path, monkeypatch, capsys):
    from mandately import cli
    from mandately.cli import local
    root = rules_repo(tmp_path, monkeypatch)
    assert cli.main(["-C", str(root), "runner", "land", "--unmerged", "--issue", "WX-12"]) == 2
    assert "Name the commit to land, like --issue WX-12 --sha <its full sha> --repository wexby/api." in \
        capsys.readouterr().err
    got = {}
    monkeypatch.setattr(local, "git_access", lambda root, state: {"folder": root, "git_remote": "git@x:{repo}.git"})
    monkeypatch.setattr(local, "connect", lambda conns, extra=None, **k: got.update(conns=conns, extra=extra,
                                                                                   **k) or (None, "forge"))
    monkeypatch.setattr(lander, "land_one", lambda forge, lands, issue, sha, repo, *a: got.update(
        forge=forge, issue=issue, sha=sha, repo=repo) or f"Landed {sha[:7]} of {issue} in {repo}.")
    assert cli.main(["-C", str(root), "runner", "land", "--unmerged", "--issue", "WX-12", "--sha", "a" * 40,
                     "--repository", "wexby/api"]) == 0
    assert capsys.readouterr().out == "Landed aaaaaaa of WX-12 in wexby/api.\n"
    assert (list(got["conns"]), "git_remote" in got["extra"], got["watch"], got["forge"], got["repo"]) == (
        ["git"], False, True, "forge", "wexby/api")


def test_stk_4125_another_failed_push_names_githubs_reason_and_is_tried_again(pol, tmp_path, monkeypatch):
    """A push turned away for another reason is a failure, tried again on the next pass, and its line names GitHub's
    rejection, never git's "failed to push some refs" alone (STK-4041 had no reason anywhere)."""
    world, ledger = World(tmp_path), SQLiteLedger()
    engine.apply(filed(), pol, ledger)
    zone = ZoneClones(world, tmp_path)
    sha = zone.commit()
    review(ledger, pol, passed(sha, 200))
    real = subprocess.run

    def run(cmd, **kw):
        if "push" in cmd:
            return subprocess.CompletedProcess(cmd, 1, "", " ! [remote rejected] x -> land/WX-12 (protected branch hook "
                                               "declined)\nerror: failed to push some refs to 'x'\n")
        return real(cmd, **kw)
    monkeypatch.setattr(github.subprocess, "run", run)
    f, lands = world.forge(), zone_lands(zone, tmp_path)
    got = lander.run_clones(f, lands, pol, ledger, T1)
    assert got.refused == 0 and got.failed == [
        f"WX-12: not landed at {sha[:7]}: github: the push of {sha[:7]} to land/WX-12 failed: ! [remote rejected] x -> "
        "land/WX-12 (protected branch hook declined)"]
    assert len(lander.run_clones(f, lands, pol, ledger, T1).failed) == 1


def test_stk_4125_github_names_the_files_and_the_commands_of_a_workflow_push_it_refused(tmp_path, monkeypatch):
    from mandately.adapters.base import Unpermitted
    world = World(tmp_path)
    source, sha = outbox_with(world, tmp_path)
    pushes: list[str] = []
    refused_workflows(monkeypatch, pushes)
    with pytest.raises(Unpermitted) as got:
        world.forge().land("wexby/api", "WX-12", sha, str(source), "WX-12: a title's quote's", "b")
    e = got.value
    assert (e.permission, e.paths) == ("workflows", [".github/workflows/ci.yml"])
    assert e.how == [f"git push git@github.com:wexby/api.git {sha}:refs/heads/land/WX-12",
                     "gh pr create --repo wexby/api --head land/WX-12 --title 'WX-12: a title'\"'\"'s quote'\"'\"'s' "
                     f"--body 'Lands WX-12 at {sha}.'"]
    assert world.pulls == []


def test_stk_4183_a_persons_push_goes_over_ssh_to_the_connections_own_host():
    """GitHub scopes no SSH push, and `gh`'s token has no `workflow` scope unless asked for: the https push the ask
    named would have been turned away as the App's was (STK-4183). A GitHub Enterprise server's host is its own."""
    assert github.GitHubForge(repos=["wexby/api"], token="t")._ssh("wexby/api") == "git@github.com:wexby/api.git"
    ghe = github.GitHubForge(repos=["wexby/api"], token="t", api="https://git.wexby.example/api/v3")
    assert ghe._ssh("wexby/api") == "git@git.wexby.example:wexby/api.git"
    assert ghe._remote("wexby/api") == "https://git.wexby.example/wexby/api.git"   # Mandately's own push: unchanged


# --- a commit with main's tree is on main (STK-5012, K39) ------------------------------------------------------------
REPO = "wexby/api"


def squash(world: World, zone: ZoneClones, sha: str) -> str:
    """Merge the agent's commit into main as a squash does: one new commit on main with the branch's tree, which the
    zone's clone then fetches (its `origin/HEAD`)."""
    git(world.work, "fetch", "--quiet", str(zone.clone), sha)
    git(world.work, "checkout", "--quiet", "FETCH_HEAD", "--", ".")
    git(world.work, "commit", "--quiet", "-m", "WX-12: Mirror the login page (#31)")
    git(world.work, "push", "--quiet", "origin", "HEAD:refs/heads/main")
    git(zone.clone, "fetch", "--quiet", "origin")
    return git(world.work, "rev-parse", "HEAD")


def runtime_commit(zone: ZoneClones, tree_of: str, branch: str = "agent/lander-claude-opus-5-5/wx-12") -> str:
    """A board runtime's `chore(agent):` commit on the agent's branch whose tree is `tree_of`'s."""
    head = git(zone.clone, "rev-parse", branch)
    sha = git(zone.clone, "commit-tree", f"{tree_of}^{{tree}}", "-p", head, "-m",
              "chore(agent): uncommitted work from the local directory since the previous turn")
    if git(zone.clone, "rev-parse", "--abbrev-ref", "HEAD") == branch:
        git(zone.clone, "reset", "--quiet", "--hard", sha)
    else:
        git(zone.clone, "branch", "--quiet", "-f", branch, sha)
    return sha


def test_stk_4140_a_runtime_commit_with_mains_tree_is_on_main_and_no_head_of_the_branch(pol, tmp_path):
    """STK-4140, 4075, 3725, 3720 and 4417 (b32f21a6, the tree of main's b5b09122): after the change merged, the
    runtime's `chore(agent):` commit replayed main onto the branch. It is in none of main's history, so the Lander read
    it as work: its head woke the Conductor to review a commit that carries nothing, and a pass of it held the close
    (`pass`). Main has its tree, so it is on main (runner.clones `landed`, the control plane's `landed_cut` and
    `landed_on_main`): the branch's heads leave it out, and a pass of it is refused quietly as one main has, which
    `closing.owed` counts as carried. A landed cut (the tree of its merge base: a runtime baseline) is on main too;
    a commit that returns to an older tree of main it descends from is work."""
    world, ledger = World(tmp_path), SQLiteLedger()
    engine.apply(filed(), pol, ledger)
    zone = ZoneClones(world, tmp_path)
    sha = zone.commit()
    lands, agent = zone_lands(zone, tmp_path), "Lander (Claude Opus 5.5)"
    assert lands.heads("WX-12", [REPO], agent) == {REPO: {"agent/lander-claude-opus-5-5/wx-12": sha}}
    assert not lands.find("WX-12", sha, [REPO]).on_main
    main = squash(world, zone, sha)
    assert lands.find("WX-12", sha, [REPO]).on_main                      # main reached its tree by a squash
    replay = runtime_commit(zone, main)
    assert subprocess.run(["git", "-C", str(zone.clone), "merge-base", "--is-ancestor", replay, "origin/main"]
                          ).returncode == 1                               # in none of main's history
    assert lands.find("WX-12", replay, [REPO]).on_main
    before = zone.files()
    assert lands.heads("WX-12", [REPO], agent) == {}                     # no head of its own: nothing to review
    assert zone.files() == before                                       # read from the Lander's own repository
    review(ledger, pol, passed(replay, 300))
    got = lander.run_clones(world.forge(), lands, pol, ledger, T1)
    assert (got.opened, got.refused) == (0, 1) and world.sent == []
    row = ledger.get("board:WX-12")
    assert row.data[lander.ON_MAIN] == {"": replay}
    assert closing.owed(row, closing._Index(pol, ledger, T1)) == []
    zone.agent = "builder"                                              # a runtime's baseline: the tree of main
    base = zone.commit(path="src/builder.py", text="b = 1\n")
    cut = runtime_commit(zone, f"{base}~1", branch="agent/builder/wx-12")
    assert lands.heads("WX-12", [REPO], "Builder") == {} and lands.find("WX-12", cut, [REPO]).on_main
    git(world.work, "rm", "--quiet", "src/login/form.py")                # main moves on, then a branch takes it back
    git(world.work, "commit", "--quiet", "-m", "Drop the form")
    git(world.work, "push", "--quiet", "origin", "HEAD:refs/heads/main")
    git(zone.clone, "fetch", "--quiet", "origin")
    zone.agent = "tester"
    back = zone.commit(path="src/login/form.py", text="form = 1\n")      # main's older tree, from a main it holds
    assert not lands.find("WX-12", back, [REPO]).on_main
    assert lands.heads("WX-12", [REPO], "Tester") == {REPO: {"agent/tester/wx-12": back}}
