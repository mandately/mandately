"""The merge check on GitHub (STK-2677): with writes on, each watch pass posts the merge verdict on every open pull
request's head commit. Pending names who can give the word, a `go` after the head passes it, a push makes it pending
again, and a path outside the issue's consent fails it until a person who may release widens the consent. Against
recorded-shape GitHub responses (fake_http.py's): no test touches the network. The control plane's refusals
and holds (STK-2968) are tested at the gate and through the watch. The fixtures set classes.yml `consent_scope: all`,
where any path outside the scope fails; the default, `held`, is tested at the end (STK-3353)."""
from __future__ import annotations

import hashlib
import json
import shutil
from datetime import timedelta
from pathlib import Path

import pytest

from mandately.adapters import github
from mandately.cli import inbox
from mandately.core import asks, consent, engine, gate, policy, watch
from mandately.core.events import Actor, Event
from mandately.core.ledger import Row, SQLiteLedger, Transition
from fake_http import T0, App, Fake, Pages, at
from conftest import FakeBoard

PACK = Path(__file__).resolve().parents[1] / "src" / "mandately" / "packs" / "default"
ANN = Actor("ann", "Ann")
A, B, C = ("a" * 40, "b" * 40, "c" * 40)
REF, ROW = "wx/api#21", "git:wx/api#21"


def every_path(d: Path) -> None:
    """The pack's classes.yml with `consent_scope: all`: an issue's scope binds every path at the merge."""
    c = d / "classes.yml"
    c.write_text(c.read_text().replace("consent_scope: held", "consent_scope: all"))


def rules_in(tmp_path: Path) -> Path:
    """The test rules, written in `tmp_path`: the default pack with `consent_scope: all` and ann and bea."""
    d = tmp_path / ".mandately"
    shutil.copytree(PACK, d)
    every_path(d)
    (d / "people.yml").write_text("owner: [ann]\nroles:\n  release: [ann]\n  go: [ann, bea]\n  ship: [ann]\n"
                                  "agents: [claude]\n")
    return d


@pytest.fixture
def pol(tmp_path: Path) -> policy.PolicySet:
    return policy.load(rules_in(tmp_path))


class Board(FakeBoard):
    """WX-21, class C, its consent `scope: wx/api:src/*`; `say` adds what a person writes on it."""
    writes = False                      # it has no write of its own

    def __init__(self) -> None:
        self.said = [Event("board", "issue.created", T0, "WX-21", ANN,
                           {"status": "todo", "title": "Search", "labels": ["impact-c"],
                            "consent_block": "scope: wx/api:src/\\*\nkeys: none"}, id="b:created")]

    def say(self, minutes: float, text: str) -> None:
        self.said.append(Event("board", "issue.comment", T0 + timedelta(minutes=minutes), "WX-21", ANN,
                               {"text": text}, id=f"b:{minutes}"))

    def events(self, since, until=None):
        return [e for e in self.said if since <= e.at < until]


class Repo:
    """wx/api with one open pull request, #21 for WX-21, whose head and files move as the test pushes."""

    def __init__(self) -> None:
        self.head, self.paths, self.now, self.moved = A, ["src/search.py"], T0, None
        self.open = True
        self.fake = Fake({
            "/repos/wx/api": {"default_branch": "main"},
            "/repos/wx/api/issues/comments": [],
            "/repos/wx/api/pulls": lambda q: Pages([self.pr()] if self.open else []),
            "/repos/wx/api/pulls/21/files": lambda q: [{"filename": p} for p in self.paths],
            "/repos/wx/api/pulls/21/commits": [{"commit": {"message": "Search"}}],
            "/repos/wx/api/pulls/21/reviews": [],
            "/repos/wx/api/commits": [], "/repos/wx/api/deployments": [], "/repos/wx/api/activity": [],
            "/repos/wx/api/events": lambda q: list(reversed(self.pushes))})       # GitHub lists the newest first
        self.pushes: list[dict] = []        # the repository's push events, oldest first
        self.refuse = 0                     # status posts still to answer 502
        self.login = "dev"                  # who opened the pull request

    def pr(self) -> dict:
        return {"number": 21, "title": "WX-21 search", "body": "", "user": {"login": self.login, "type": "User"},
                "labels": [], "base": {"ref": "main", "repo": {"id": 101}},
                "head": {"ref": "wx-21-search", "sha": self.head, "repo": {"id": 101}},
                "created_at": at(-3 * 24 * 60 if self.moved else 1),
                "updated_at": (self.moved or self.now).strftime("%Y-%m-%dT%H:%M:%SZ"), "merged_at": None,
                "closed_at": None, "merge_commit_sha": None}

    def __call__(self, method, url, headers, body):
        if method == "POST" and "/statuses/" in url and self.refuse:
            self.refuse -= 1
            return 502, {}, b'{"message": "Server Error"}'
        return self.fake(method, url, headers, body)

    def push(self, sha: str, paths: list[str] | None = None, minutes: float | None = None) -> None:
        """A push of `sha` to the pull request's branch; at `minutes`, GitHub's events list it, else it never does."""
        self.head, self.paths = sha, paths or self.paths
        if minutes is not None:
            self.pushes.append({"id": str(len(self.pushes) + 1), "type": "PushEvent", "created_at": at(minutes),
                                "payload": {"ref": "refs/heads/wx-21-search", "head": sha}})

    def statuses(self) -> list[tuple[str, str, str]]:
        return [(path.rsplit("/", 1)[1], body["state"], body["description"])
                for method, path, _, body in self.fake.sent if "/statuses/" in path]

    def runs(self) -> list[tuple[str, str]]:
        """The check runs posted (an App's merge check): each one's commit and status."""
        return [(body["head_sha"], body["status"]) for method, path, _, body in self.fake.sent
                if method == "POST" and path.endswith("/check-runs")]


def connect(writes: bool = True, moved=None) -> tuple[Repo, github.GitHubForge]:
    repo = Repo()
    repo.moved = moved                      # when the pull request last moved; None: on every pass
    f = github.GitHubForge(repos=["wx/api"], token="ghp_x", transport=repo, issue_prefix="WX", writes=writes,
                           clock=lambda: repo.now)
    f.http.sleep = lambda s: None
    return repo, f


def run(pol, led, board, repo, forge, minutes: float) -> watch.PassResult:
    repo.now = T0 + timedelta(minutes=minutes)
    return watch.run_once(pol, led, board, forge, start=T0 - timedelta(minutes=5), now=repo.now)


def test_a_pull_request_waits_passes_on_a_go_waits_after_a_push_and_fails_outside_its_consent(pol):
    board, led = Board(), SQLiteLedger()
    repo, forge = connect()

    r = run(pol, led, board, repo, forge, 10)                    # head A: waits, naming who can say go
    assert (r.checks, r.unchecked) == (1, [])
    assert repo.statuses() == [(A, "pending", "Waits for a go from ann or bea.")]
    assert run(pol, led, board, repo, forge, 11).checks == 0     # nothing changed: nothing posted
    assert len(repo.statuses()) == 1

    board.say(12, "go")                                          # a go on the issue, after head A
    run(pol, led, board, repo, forge, 15)
    assert repo.statuses()[-1][:2] == (A, "success") and "ann gave the go" in repo.statuses()[-1][2]

    repo.push(B)                                                 # a push: the go was for older code
    run(pol, led, board, repo, forge, 20)
    assert repo.statuses()[-1] == (B, "pending", "Waits for a go from ann or bea.")
    row = led.get(ROW)
    seen = T0 + timedelta(minutes=20, microseconds=-1)           # the pass that first saw B
    assert row.data["head_sha"] == B and row.data["head_at"] == seen.isoformat()

    repo.push(C, ["src/search.py", "README.md"])                 # a file outside WX-21's consent
    run(pol, led, board, repo, forge, 25)
    assert repo.statuses()[-1] == (C, "failure", "Outside WX-21's consent: needs scope: wx/api:README.md.")
    board.say(26, "go")                                          # a go alone changes nothing
    assert run(pol, led, board, repo, forge, 28).checks == 0
    assert repo.statuses()[-1][1] == "failure"

    board.say(30, "## Consent\nscope: wx/api:README.md")         # a person who may release widens it
    run(pol, led, board, repo, forge, 32)
    assert repo.statuses()[-1][:2] == (C, "success")             # the go after head C now counts
    assert "check" not in led.get(ROW).data                      # the row's shape is unchanged
    assert len(repo.statuses()) == 5


def test_the_owners_go_on_the_issue_reaches_an_agents_pull_request_through_its_run(pol):
    """STK-3065, STK-2807's run 2: Builder's pull request was on Multica's branch `agent/builder/c9730e5b6dd9`, its
    title named no key, and the go on the issue never counted. The board's runs name the issue of the branch's run; a
    change that names none says where a go counts."""
    board, led = Board(), SQLiteLedger()
    repo, forge = connect()
    pr = repo.pr
    repo.pr = lambda: {**pr(), "title": "Search", "head": {**pr()["head"], "ref": "agent/builder/c9730e5b6dd9"}}
    run(pol, led, board, repo, forge, 10)                        # no board joined: the change names no issue
    assert repo.statuses()[-1] == (A, "pending", "Waits for a go from ann or bea on this pull request, which names "
                                                 "no issue.")            # the line GitHub shows says where it counts
    c, = forge.open_changes()
    check = gate.merge_check(c["ref"], c["paths"], pol, led, c["issue"], c["author"], c["issue_from"], c["sha"])
    where = gate.no_issue("a `go`")
    assert check.summary.splitlines()[1] == where
    assert where == ("This change names no issue, so a `go` counts only on this pull request. Start its title with "
                     "the issue's key, and a `go` on the issue counts too.")
    board.say(12, "go")                                          # the owner's go on WX-21 does not reach it
    run(pol, led, board, repo, forge, 15)
    assert repo.statuses()[-1][1] == "pending"
    forge.run_issue = lambda agent, end: "WX-21" if (agent, end) == ("builder", "c9730e5b6dd9") else None
    c, = forge.open_changes()
    assert (c["issue"], c["issue_from"]) == ("WX-21", "run")
    board.say(16, "go")
    run(pol, led, board, repo, forge, 20)                        # read through the run, the go on WX-21 counts
    assert repo.statuses()[-1][:2] == (A, "success") and "ann gave the go" in repo.statuses()[-1][2]


def test_a_go_after_the_push_counts_before_the_next_pass_sees_it(pol):
    board, led = Board(), SQLiteLedger()
    repo, forge = connect()
    run(pol, led, board, repo, forge, 10)                        # head A: waits
    repo.push(B, minutes=11)                                     # pushed at 11, seen by the pass at 15
    board.say(12, "go")                                          # the owner's go, a minute after the push
    run(pol, led, board, repo, forge, 15)
    assert repo.statuses()[-1][:2] == (B, "success")             # counted on the first go (MP-12 needed a second)
    row = led.get(ROW)
    assert row.data["head_sha"] == B and row.data["head_at"] == (T0 + timedelta(minutes=11)).isoformat()


def test_a_go_before_the_push_is_held(pol):
    board, led = Board(), SQLiteLedger()
    repo, forge = connect()
    run(pol, led, board, repo, forge, 10)
    board.say(11, "go")                                          # a go for head A
    repo.push(B, minutes=12)                                     # then a push, both inside one pass
    run(pol, led, board, repo, forge, 15)
    assert repo.statuses()[-1] == (B, "pending", "Waits for a go from ann or bea.")


def test_a_push_older_than_the_window_is_dated_at_its_start(pol):
    board, led = Board(), SQLiteLedger()
    repo, forge = connect()
    repo.push(B, minutes=-60)                                    # pushed before the watch began
    run(pol, led, board, repo, forge, 10)
    assert led.get(ROW).data["head_at"] == (T0 - timedelta(minutes=5)).isoformat()      # the first pass's start


def test_a_head_back_at_an_older_commit_is_dated_when_seen_unless_its_latest_push_is_listed(pol):
    board, led = Board(), SQLiteLedger()
    repo, forge = connect()
    run(pol, led, board, repo, forge, 10)                        # head A, never listed as pushed
    repo.push(B, minutes=11)
    board.say(12, "go")
    run(pol, led, board, repo, forge, 15)
    repo.push(A, minutes=16)                                     # back at A, pushed at 16
    run(pol, led, board, repo, forge, 20)
    board.say(21, "go")                                          # a go for A
    run(pol, led, board, repo, forge, 22)
    assert repo.statuses()[-1][:2] == (A, "success")
    repo.push(B, minutes=23)                                     # B again, which GitHub does not list yet
    repo.pushes.pop()
    run(pol, led, board, repo, forge, 25)                        # B's listed push (11) is not the branch's latest
    assert led.get(ROW).data["head_at"] == (T0 + timedelta(minutes=25, microseconds=-1)).isoformat()
    assert repo.statuses()[-1] == (B, "pending", "Waits for a go from ann or bea.")    # the go at 21 was for A


def test_a_new_head_is_never_dated_before_the_head_it_replaces(pol):
    led = SQLiteLedger()

    def head(minutes, sha, eid):
        engine.apply(Event("git", "pr.head", T0 + timedelta(minutes=minutes), REF, github.SEER,
                           {"repo": "wx/api", "number": 21, "sha": sha}, id=eid), pol, led)
    head(10, A, "a")
    head(5, B, "b")                                              # a forge whose clock is behind
    assert led.get(ROW).data == {**led.get(ROW).data, "head_sha": B, "head_at": (T0 + timedelta(minutes=10)).isoformat()}


def test_a_pull_request_the_ledger_holds_no_row_for_is_posted_once_per_verdict(pol, monkeypatch):
    board, led = Board(), SQLiteLedger()
    repo, forge = connect(moved=T0 - timedelta(days=2))          # opened and last moved before the watch began
    monkeypatch.setattr(forge, "_heads", lambda *a: [])          # and no head seen: a forge without pr.head events
    for minutes in (10, 11, 12):                                 # three passes, the same verdict
        r = run(pol, led, board, repo, forge, minutes)
        assert r.unchecked == [] and led.get(ROW) is None        # no row: nothing in the window moved it
    assert repo.statuses() == [(A, "pending", "Waits for a go from ann or bea.")]
    assert [r.id for r in led.rows()] == ["board:WX-21"]         # the mark is no row a report counts

    board.say(13, "go")                                          # a go changes the verdict: posted once more
    run(pol, led, board, repo, forge, 15)
    run(pol, led, board, repo, forge, 16)
    assert [s[:2] for s in repo.statuses()] == [(A, "pending"), (A, "success")]
    assert led.get(ROW) is None and list(led.marks("check:")) == [f"check:{REF}"]

    repo.open = False                                            # merged or closed: its mark goes
    assert run(pol, led, board, repo, forge, 20).checks == 0
    assert led.marks("check:") == {}


def test_a_switch_to_an_app_posts_its_check_run_once_on_a_change_judged_while_the_check_was_a_status(pol):
    board, led = Board(), SQLiteLedger()
    repo, forge = connect()
    run(pol, led, board, repo, forge, 10)                        # judged with a token: a commit status and its mark
    assert repo.statuses() == [(A, "pending", "Waits for a go from ann or bea.")] and repo.runs() == []
    mark = led.marks("check:")[f"check:{REF}"]
    before = hashlib.sha256(json.dumps([A, "pending", "Waits."]).encode()).hexdigest()[:16]
    assert watch._mark(A, "pending", "Waits.") == before         # a status's mark is as before (tests/fixtures/upgrade)
    assert watch._mark(A, "pending", "Waits.", "run") != before
    assert run(pol, led, board, repo, forge, 11).checks == 0     # a token with the same mark posts nothing
    assert len(repo.statuses()) == 1 and repo.runs() == []

    forge.app = App(7)                                           # the connection posts as Mandately's App now
    first = run(pol, led, board, repo, forge, 12)
    assert (first.checks, first.unchecked) == (1, []) and repo.runs() == [(A, "in_progress")]
    assert led.marks("check:")[f"check:{REF}"] != mark
    assert run(pol, led, board, repo, forge, 13).checks == 0     # the next pass posts nothing
    assert repo.runs() == [(A, "in_progress")] and len(repo.statuses()) == 1


def test_the_failure_names_the_first_missing_line_and_how_many_more(pol):
    board, led = Board(), SQLiteLedger()
    repo, forge = connect()
    repo.push(A, ["src/search.py", "README.md", "docs/a.md", "web/x.ts"])
    run(pol, led, board, repo, forge, 10)
    assert repo.statuses() == [(A, "failure", "Outside WX-21's consent: needs scope: wx/api:README.md, and 2 more "
                                              "paths.")]


def test_a_refused_post_is_not_kept_and_the_next_pass_posts_it_once(pol):
    board, led = Board(), SQLiteLedger()
    repo, forge = connect()
    repo.refuse = 5                                              # every try of this pass's post: 502
    r = run(pol, led, board, repo, forge, 10)
    assert r.checks == 0 and len(r.unchecked) == 1 and r.unchecked[0].startswith(f"{REF}: ")
    assert repo.statuses() == [] and led.marks("check:") == {}
    again = run(pol, led, board, repo, forge, 11)
    assert (again.checks, again.unchecked) == (1, []) and len(repo.statuses()) == 1
    assert run(pol, led, board, repo, forge, 12).checks == 0 and len(repo.statuses()) == 1


def test_with_writes_off_nothing_is_posted_and_no_open_change_is_read(pol, monkeypatch):
    board, led = Board(), SQLiteLedger()
    repo, forge = connect(writes=False)

    def unread():
        raise AssertionError("open_changes read with writes off")
    monkeypatch.setattr(forge, "open_changes", unread)
    r = run(pol, led, board, repo, forge, 10)
    assert r.recorded and r.checks == 0 and r.unchecked == [] and repo.fake.sent == []


def test_a_long_list_of_holders_fits_what_github_shows(tmp_path):
    d = tmp_path / ".mandately"
    shutil.copytree(PACK, d)
    names = [f"person-with-a-long-name-{i}" for i in range(12)]
    (d / "people.yml").write_text(f"owner: [ann]\nroles:\n  release: [ann]\n  go: [{', '.join(names)}]\n"
                                  "  ship: [ann]\nagents: [claude]\n")
    board, led = Board(), SQLiteLedger()
    repo, forge = connect()
    run(policy.load(d), led, board, repo, forge, 10)
    (_, state, line), = repo.statuses()
    assert state == "pending" and len(line) <= 140 and line.startswith("Waits for a go from ann, person-with")
    assert line.endswith(" more.")


# --- the control plane's refusals (STK-2968) ---------------------------------------------------------------------
M, P = "d" * 40, "e" * 40
OWNER_WAITS = "Waits for the owner's `go` from ann."      # GitHub's status shows it without the backticks


def rules(tmp_path: Path, sensitive: str) -> policy.PolicySet:
    """The test's people with this sensitive.yml (its go_paths kept)."""
    d = tmp_path / ".mandately"
    shutil.copytree(PACK, d)
    (d / "people.yml").write_text("owner: [ann]\nroles:\n  release: [ann]\n  go: [ann, bea]\n  ship: [ann]\n"
                                  "agents: [claude]\n")
    (d / "sensitive.yml").write_text('go_paths: [".mandately/*"]\n' + sensitive)
    return policy.load(d)


def judged(pol, led, forge, **more) -> "gate.Check":
    """The merge check of the open change as the forge reads it now, its files included."""
    c, = forge.open_changes()
    return gate.merge_check(c["ref"], c["paths"], pol, led, c["issue"], c["author"], c["issue_from"], c["sha"],
                            files=c["files"], **more)


def test_a_credential_name_outside_the_issues_keys_fails_it_until_a_consent_names_it(pol):
    board, led = Board(), SQLiteLedger()                         # WX-21's consent: `keys: none`
    repo, forge = connect()
    repo.fake.routes["/repos/wx/api/pulls/21/files"] = lambda q: [
        {"filename": "src/search.py", "status": "modified", "additions": 2,
         "patch": "@@ -1 +1,2 @@\n-x = 1\n+key = os.environ['STRIPE_SECRET_KEY']\n+DL_DEPLOY_TOKEN = None"}]
    run(pol, led, board, repo, forge, 10)
    check = judged(pol, led, forge)
    assert check.conclusion == "failure"
    assert check.summary.splitlines()[0] == "Outside WX-21's consent: needs `keys: STRIPE_SECRET_KEY`, and 1 more name."
    assert "- `keys: DL_DEPLOY_TOKEN`" in check.summary and "A `go` changes nothing here." in check.summary
    board.say(12, "go")
    run(pol, led, board, repo, forge, 13)
    assert judged(pol, led, forge).conclusion == "failure"
    board.say(14, "## Consent\nkeys: STRIPE_SECRET_KEY, DL_DEPLOY_TOKEN")      # a person who may release widens it
    run(pol, led, board, repo, forge, 15)
    assert judged(pol, led, forge).conclusion == "success"       # and the go after the head counts again


def test_keys_names_and_pattern_come_from_sensitive_yml(tmp_path):
    pol = rules(tmp_path, 'keys:\n  names: [DSN]\n  pattern: ""\n')
    assert pol.credentials("+url = DSN\n+API_TOKEN = 1\n+NODSN") == ["DSN"]
    assert policy.load(tmp_path / ".mandately").key_pattern is None
    assert rules(tmp_path / "b", "").credentials("A_SECRET_KEY and API_TOKEN, ok_token") == ["A_SECRET_KEY",
                                                                                             "API_TOKEN"]


@pytest.mark.parametrize("text, why", [
    ("keys: [A]\n", "`keys` holds `names`"),
    ("keys:\n  names: [lower]\n", "credential names in capitals"),
    ("keys:\n  pattern: '('\n", "not a regular expression"),
    ("keys:\n  pattern: '(A)'\n", "no groups"),
    ("generated: dist\n", "`generated` is a list"),
    ("max_blob_mb: 0\n", "above 0"),
    ("max_blob_mb: true\n", "above 0"),
    ("known_red: e2e\n", "`known_red` is a list of entries"),
    ("known_red:\n  - {repo: api, check: e2e}\n", "Entry 1 is not one"),
    ("known_red:\n  - {repo: api, check: e2e, issue: soon}\n", "`issue` is an issue's key")])
def test_a_wrong_merge_rule_names_its_key(tmp_path, text, why):
    with pytest.raises(policy.PolicyError) as e:
        rules(tmp_path, text)
    assert why in str(e.value) and str(e.value).startswith("sensitive.yml: ")


def test_generated_output_waits_for_the_owners_go_and_consent_never_covers_it(tmp_path):
    pol = rules(tmp_path, 'generated: ["*node_modules/*", "dist/*"]\n')
    board, led = Board(), SQLiteLedger()
    repo, forge = connect()
    repo.push(A, ["src/node_modules/x/index.js"])                # inside WX-21's scope, and generated
    run(pol, led, board, repo, forge, 10)
    assert repo.statuses()[-1] == (A, "pending", OWNER_WAITS.replace("`", ""))
    board.say(11, "go")                                          # ann holds go and is the owner
    run(pol, led, board, repo, forge, 12)
    assert repo.statuses()[-1][:2] == (A, "success")
    repo.fake.routes["/repos/wx/api/pulls/21/files"] = lambda q: [
        {"filename": "src/node_modules/x/index.js", "status": "removed", "patch": "@@ -1 +0,0 @@\n-x"}]
    repo.push(B)                                                 # removing generated output is no owner's path
    run(pol, led, board, repo, forge, 14)
    assert judged(pol, led, forge).summary.splitlines()[0] == "Waits for a `go` from ann or bea."


class Graphql(Repo):
    """Repo with the blob sizes GitHub's GraphQL gives, by `<sha>:<path>`."""

    def __init__(self, sizes: dict[str, int]) -> None:
        super().__init__()
        self.sizes, self.asked = sizes, []

    def __call__(self, method, url, headers, body):
        if method == "POST" and url.endswith("/graphql") and b"byteSize" in body:
            v = json.loads(body)["variables"]
            self.asked.append(v)
            got = {f"f{k[1:]}": ({"byteSize": self.sizes[e]} if e in self.sizes else None)
                   for k, e in v.items() if k.startswith("e")}
            return 200, {}, json.dumps({"data": {"repository": got}}).encode()
        return super().__call__(method, url, headers, body)


def test_a_file_over_the_blob_limit_waits_for_the_owners_go(tmp_path):
    pol = rules(tmp_path, "max_blob_mb: 2\n")
    board, led = Board(), SQLiteLedger()
    repo = Graphql({f"{A}:src/model.bin": 5 * 1024 * 1024, f"{A}:src/search.py": 900})
    forge = github.GitHubForge(repos=["wx/api"], token="ghp_x", transport=repo, issue_prefix="WX", writes=True,
                               clock=lambda: repo.now)
    repo.paths = ["src/search.py", "src/model.bin", "src/gone.py"]
    run(pol, led, board, repo, forge, 10)
    c, = forge.open_changes()
    sizes = forge.sizes("wx/api", c["sha"], c["paths"])
    assert sizes == {"src/model.bin": 5 * 1024 * 1024, "src/search.py": 900}         # gone.py is no file there
    assert repo.asked[0]["e1"] == f"{A}:src/model.bin" and repo.asked[0]["owner"] == "wx"
    files = [{**f, "size": sizes.get(f["path"])} for f in c["files"]]
    check = gate.merge_check(c["ref"], c["paths"], pol, led, "WX-21", c["author"], "title", A, files=files)
    assert (check.conclusion, check.summary.splitlines()[0]) == ("pending", OWNER_WAITS)
    assert "src/model.bin (5.0 MB, over the 2 MB limit)" in check.summary
    assert gate.merge_check(c["ref"], c["paths"], rules(tmp_path / "b", ""), led, "WX-21", c["author"], "title", A,
                            files=files).conclusion == "pending"            # no limit: it waits for a go, as before


def test_without_graphql_a_files_size_is_read_from_its_contents(tmp_path):
    repo = Repo()
    repo.fake.routes.update({"/repos/wx/api/contents/src/a.bin": {"type": "file", "size": 7},
                             "/repos/wx/api/contents/src": {"type": "dir"}})
    forge = github.GitHubForge(repos=["wx/api"], token="ghp_x", transport=repo, graphql=False)
    assert forge.sizes("wx/api", A, ["src/a.bin", "src", "src/gone.py"]) == {"src/a.bin": 7}


def test_a_file_whose_added_lines_github_did_not_give_waits_for_the_owner_when_keys_are_bound(pol):
    board, led = Board(), SQLiteLedger()
    repo, forge = connect()
    repo.fake.routes["/repos/wx/api/pulls/21/files"] = lambda q: [
        {"filename": "src/big.py", "status": "modified", "additions": 4000},          # a diff too large to show
        {"filename": "src/logo.png", "status": "added", "additions": 0}]              # binary: nothing to read
    run(pol, led, board, repo, forge, 10)
    check = judged(pol, led, forge)
    assert check.summary.splitlines()[0] == OWNER_WAITS
    assert "src/big.py (its added lines could not be read for credential names)" in check.summary
    assert "logo.png" not in check.summary


def main_routes(repo: Repo, at_head: list[dict]) -> None:
    repo.fake.routes.update({
        "/repos/wx/api/commits/main": {"sha": M, "parents": [{"sha": P}]},
        "/repos/wx/api/rules/branches/main": [],
        "/repos/wx/api/branches/main/protection/required_status_checks": {"contexts": ["ci", "mandately/merge-check"]},
        f"/repos/wx/api/commits/{M}/status": {"statuses": at_head},
        f"/repos/wx/api/commits/{M}/check-runs": {"check_runs": [
            {"id": 1, "name": "lint", "status": "completed", "conclusion": "failure"}]}})         # not required


def state(forge, check: str = "ci") -> str:
    return forge.main_checks("wx/api")["checks"][check]["state"]


def test_a_red_main_holds_no_change_at_the_merge_check(pol):
    """STK-3385: the check used to hold every change while main was red ("Waits for main: ci is red there"), a green
    one included. The control plane held only a change red in main's own job (gate/gatekeeper.py:1805 `main_holds`):
    that wait is the Integrator's now (tests/test_mainline.py), and the check reads main for the known red line."""
    board, led = Board(), SQLiteLedger()
    repo, forge = connect()
    run(pol, led, board, repo, forge, 10)
    board.say(11, "go")
    run(pol, led, board, repo, forge, 12)
    assert repo.statuses()[-1][:2] == (A, "success")
    main_routes(repo, [{"context": "ci", "state": "failure"}, {"context": "mandately/merge-check", "state": "error"}])
    got = forge.main_checks("wx/api")
    assert got["sha"] == M and list(got["checks"]) == ["ci"]     # the merge check and an unrequired check left out
    assert state(forge) == "failure"
    assert judged(pol, led, forge, main_red=["ci"]).conclusion == "success"
    main_routes(repo, [{"context": "ci", "state": "pending"}])
    assert state(forge) == "running"                             # read again while it is not green
    main_routes(repo, [{"context": "ci", "state": "success"}])
    assert state(forge) == "success"


def test_main_is_read_for_no_check_run_when_its_statuses_or_the_merge_check_alone_answer(pol):
    """STK-3019: main was read for its check runs before it was known what main requires, and a fine-grained token,
    which cannot hold the Checks permission, got 403 there, so no merge check ever posted. Only the merge check
    required: nothing more is read. A required check a status names: the check runs are not read."""
    repo, forge = connect()
    main_routes(repo, [{"context": "ci", "state": "failure"}])
    read: list[str] = []
    repo.fake.routes[f"/repos/wx/api/commits/{M}/check-runs"] = lambda q: read.append("runs") or {"check_runs": []}
    assert state(forge) == "failure" and read == []
    repo.fake.routes["/repos/wx/api/branches/main/protection/required_status_checks"] = {
        "contexts": ["mandately/merge-check"]}
    repo.fake.routes[f"/repos/wx/api/commits/{M}/status"] = lambda q: read.append("statuses") or {"statuses": []}
    forge._required.clear()                                      # the next pass: what main requires is read again
    assert forge.main_checks("wx/api") == {"sha": M, "checks": {}, "required": True} and read == []


def test_a_check_listed_as_known_red_on_main_holds_no_change_and_names_its_issue(tmp_path):
    """STK-3031, the control plane's gate/baseline-red.txt: a check the team lists as known red, with the issue that
    makes it green, holds nothing in its repository; the summary says so below its first line. Another red still
    holds, and the list is per repository."""
    pol = rules(tmp_path, "known_red:\n  - {repo: api, check: e2e, issue: wx-9}\n")
    assert (pol.known_red("wx/api", "e2e"), pol.known_red("wx/web", "e2e"), pol.known_red(None, "e2e")) == \
        ("WX-9", None, None)
    board, led = Board(), SQLiteLedger()
    repo, forge = connect()
    run(pol, led, board, repo, forge, 10)
    board.say(11, "go")
    run(pol, led, board, repo, forge, 12)
    check = judged(pol, led, forge, main_red=["e2e"])
    assert check.conclusion == "success" and check.summary.splitlines()[0] == judged(pol, led, forge).summary
    assert check.summary.splitlines()[-1] == "Known red on main, holding nothing: e2e (until WX-9)."
    check = judged(pol, led, forge, main_red=["ci", "e2e"])                  # another red holds nothing here either
    assert check.conclusion == "success" and check.summary.splitlines()[-1].endswith("e2e (until WX-9).")
    assert rules(tmp_path / "b", "").known_reds == ()


def identified(statuses: list[dict], runs: list[dict] | None = None, **ids) -> github.GitHubForge:
    fake = Fake({
        "/repos/wx/api": {"default_branch": "main"},
        "/repos/wx/api/rules/branches/main": [],
        "/repos/wx/api/branches/main/protection/required_status_checks": {"contexts": ["ci", "mandately/merge-check"]},
        f"/repos/wx/api/commits/{A}/statuses": statuses,
        f"/repos/wx/api/commits/{A}/check-runs": {"check_runs": runs or []}})
    ids = ids or {"gate": "mand-gate[bot]", "lander": "mand-lander[bot]", "agents": ["wx-agents[bot]", "claude-dev"]}
    return github.GitHubForge(repos=["wx/api"], token="ghp_x", transport=fake, identities=ids)


def test_a_status_from_another_identity_counts_for_nothing():
    gate_ok = {"context": "mandately/merge-check", "state": "success", "creator": {"login": "mand-gate[bot]"}}
    ci_ok = {"context": "ci", "state": "success", "creator": {"login": "github-actions[bot]"}}
    assert identified([gate_ok, ci_ok]).unmet("wx/api", A) == []
    forged = {"context": "mandately/merge-check", "state": "success", "creator": {"login": "wx-agents[bot]"}}
    assert identified([forged, gate_ok, ci_ok]).unmet("wx/api", A) == [   # newest first: the agent's is the latest
        "mandately/merge-check: posted by wx-agents[bot], not mand-gate[bot]"]
    by_agent = {"context": "ci", "state": "success", "creator": {"login": "claude-dev"}}
    assert identified([gate_ok, by_agent]).unmet("wx/api", A) == ["ci: expected"]
    run = {"id": 1, "name": "ci", "status": "completed", "conclusion": "success", "app": {"slug": "wx-agents"}}
    assert identified([gate_ok], [run]).unmet("wx/api", A) == ["ci: expected"]
    assert identified([gate_ok], [{**run, "app": {"slug": "github-actions"}}]).unmet("wx/api", A) == []
    assert identified([], gate="mand-gate[bot]").unmet("wx/api", A) == [
        "mandately/merge-check: posted by nobody, not mand-gate[bot]", "ci: expected"]


@pytest.mark.parametrize("ids, why", [
    ({"gate": "g", "agents": ["G"]}, "also the gate's or the lander's"),
    ({"lander": "l", "agents": ["l"]}, "also the gate's or the lander's"),
    ({"gate": "a b"}, "`identities.gate` is one GitHub login"),
    ({"agents": "a"}, "`identities.agents` lists"),
    ({"reviewer": "r"}, "`gate`, `lander` and `agents`")])
def test_the_identities_are_checked_when_connecting(ids, why):
    from mandately.adapters.http import NotConnected
    with pytest.raises(NotConnected) as e:
        github.GitHubForge(repos=["wx/api"], token="ghp_x", transport=Fake({}), identities=ids)
    assert why in str(e.value)


# --- the four through the watch: what a pass posts (STK-2968) ------------------------------------------------------
def test_through_the_watch_a_credential_name_outside_the_keys_fails_the_posted_check(pol):
    board, led = Board(), SQLiteLedger()                         # WX-21's consent: `keys: none`
    repo, forge = connect()
    repo.fake.routes["/repos/wx/api/pulls/21/files"] = lambda q: [
        {"filename": "src/search.py", "status": "modified", "additions": 1,
         "patch": "@@ -1 +1 @@\n-x = 1\n+key = os.environ['STRIPE_SECRET_KEY']"}]
    board.say(1, "go")
    run(pol, led, board, repo, forge, 10)
    assert repo.statuses() == [(A, "failure", "Outside WX-21's consent: needs keys: STRIPE_SECRET_KEY.")]
    board.say(12, "## Consent\nkeys: STRIPE_SECRET_KEY")         # a person who may release widens it
    board.say(13, "go")
    run(pol, led, board, repo, forge, 15)
    assert repo.statuses()[-1][:2] == (A, "success")


def test_through_the_watch_a_file_over_the_blob_limit_waits_for_the_owner_and_its_size_is_read_once(tmp_path):
    pol = rules(tmp_path, "max_blob_mb: 2\n")
    board, led = Board(), SQLiteLedger()
    repo = Graphql({f"{A}:src/model.bin": 5 * 1024 * 1024, f"{A}:src/search.py": 900})
    forge = github.GitHubForge(repos=["wx/api"], token="ghp_x", transport=repo, issue_prefix="WX", writes=True,
                               clock=lambda: repo.now)
    repo.fake.routes["/repos/wx/api/pulls/21/files"] = lambda q: [
        {"filename": "src/search.py", "status": "modified", "additions": 1, "patch": "@@ -0,0 +1 @@\n+x = 2"},
        {"filename": "src/model.bin", "status": "added", "additions": 0},
        {"filename": "src/gone.py", "status": "removed", "additions": 0, "patch": "@@ -1 +0,0 @@\n-x"}]
    run(pol, led, board, repo, forge, 10)
    assert repo.statuses() == [(A, "pending", OWNER_WAITS.replace("`", ""))]
    assert [sorted(v) for v in repo.asked] == [["e0", "e1", "name", "owner"]]       # gone.py's size is not asked
    run(pol, led, board, repo, forge, 11)
    assert len(repo.asked) == 1                                  # a commit's sizes are read once
    board.say(12, "go")                                          # ann, the owner
    run(pol, led, board, repo, forge, 13)
    assert repo.statuses()[-1][:2] == (A, "success")


def test_a_file_whose_size_github_did_not_give_waits_for_the_owner_and_its_size_is_read_again(tmp_path):
    pol = rules(tmp_path, "max_blob_mb: 2\n")
    board, led = Board(), SQLiteLedger()
    repo = Graphql({f"{A}:src/model.bin": None, f"{A}:src/search.py": 900})     # a blob with a null byteSize
    forge = github.GitHubForge(repos=["wx/api"], token="ghp_x", transport=repo, issue_prefix="WX", writes=True,
                               clock=lambda: repo.now)
    repo.fake.routes["/repos/wx/api/pulls/21/files"] = lambda q: [
        {"filename": "src/search.py", "status": "modified", "additions": 1, "patch": "@@ -0,0 +1 @@\n+x = 2"},
        {"filename": "src/model.bin", "status": "added", "additions": 0},
        {"filename": "src/gone.py", "status": "modified", "additions": 0}]                 # no file at the head
    assert forge.sizes("wx/api", A, ["src/model.bin", "src/search.py", "src/gone.py"]) == {
        "src/model.bin": None, "src/search.py": 900}             # unread, not taken for no file
    run(pol, led, board, repo, forge, 10)
    assert repo.statuses() == [(A, "pending", OWNER_WAITS.replace("`", ""))]
    c, = forge.open_changes()
    files = [{"path": "src/model.bin", "status": "added", "size": None, "size_unread": True}]
    check = gate.merge_check(c["ref"], c["paths"], pol, led, "WX-21", c["author"], "title", A, files=files)
    assert "src/model.bin (its size could not be read)" in check.summary
    asked = len(repo.asked)
    repo.sizes[f"{A}:src/model.bin"] = 900                       # GitHub gives it on a later pass
    run(pol, led, board, repo, forge, 11)
    assert len(repo.asked) > asked                               # an unread size is read again
    assert repo.statuses()[-1] == (A, "pending", "Waits for a go from ann or bea.")
    board.say(12, "go")
    run(pol, led, board, repo, forge, 13)
    assert repo.statuses()[-1][:2] == (A, "success")


def test_through_the_watch_a_red_main_is_a_row_and_an_unread_main_stops_no_check(pol):
    board, led = Board(), SQLiteLedger()
    repo, forge = connect()
    run(pol, led, board, repo, forge, 10)
    board.say(11, "go")
    main_routes(repo, [{"context": "ci", "state": "failure"}])
    run(pol, led, board, repo, forge, 12)
    assert repo.statuses()[-1][:2] == (A, "success")             # a red main holds no change at the merge check
    (row,) = led.rows(kind="main")
    assert (row.state, row.data["check"], row.data["sha"]) == ("red", "ci", M)   # a status: no run to start again
    main_routes(repo, [{"context": "ci", "state": "success"}])  # a re-run passes at the same head of main
    run(pol, led, board, repo, forge, 13)
    assert led.get(row.id).outcome == "flaky"
    repo.fake.routes["/repos/wx/api/commits/main"] = lambda q: 1 / 0     # main unreadable: the changes are still judged
    repo.push(B)
    r = run(pol, led, board, repo, forge, 14)
    assert r.checks == 1 and [u for u in r.unchecked if u.startswith("wx/api: could not read main's checks")]


def test_through_the_watch_a_status_from_the_wrong_identity_is_ignored(pol):
    from mandately.cli import local
    board, led = Board(), SQLiteLedger()
    repo = Repo()
    section = {"kind": "github", "repos": ["wx/api"], "issue_prefix": "WX", "writes": True, "merges": "squash",
               "identities": {"gate": "mand-gate[bot]", "lander": "mand-lander[bot]", "agents": ["wx-agents[bot]"]}}
    forge = local.build_adapter("git", section, {"token": "ghp_x", "transport": repo, "clock": lambda: repo.now})
    forge.http.sleep = lambda s: None
    assert (forge.gate, forge.agents) == ("mand-gate[bot]", ["wx-agents[bot]"])     # read from connections.yml
    others: list[dict] = []                                      # statuses posted by anyone but the watch, oldest first

    def listed(q):                                               # newest first, each naming its poster
        gate_ = [{"context": "mandately/merge-check", "state": st, "creator": {"login": "mand-gate[bot]"}}
                 for sha, st, _ in repo.statuses() if sha == A]
        return list(reversed(gate_ + others))
    repo.fake.routes.update({
        "/repos/wx/api/rules/branches/main": [],
        "/repos/wx/api/branches/main/protection/required_status_checks": {"contexts": ["ci", "mandately/merge-check"]},
        f"/repos/wx/api/commits/{A}/statuses": listed,
        f"/repos/wx/api/commits/{A}/check-runs": {"check_runs": []},
        ("PUT", "/repos/wx/api/pulls/21/merge"): {"sha": "f" * 40, "merged": True}})
    run(pol, led, board, repo, forge, 10)
    board.say(11, "go")
    others.append({"context": "ci", "state": "success", "creator": {"login": "wx-agents[bot]"}})
    r = run(pol, led, board, repo, forge, 12)
    assert repo.statuses()[-1][:2] == (A, "success") and r.merged == 0     # an agent's green ci counts for nothing
    assert not any(m == "PUT" for m, *_ in repo.fake.sent)
    others.append({"context": "ci", "state": "success", "creator": {"login": "github-actions[bot]"}})
    others.append({"context": "mandately/merge-check", "state": "success", "creator": {"login": "wx-agents[bot]"}})
    assert run(pol, led, board, repo, forge, 13).merged == 0     # the newest merge check is not the gate's
    others.pop()
    assert run(pol, led, board, repo, forge, 14).merged == 1
    assert [p for m, p, *_ in repo.fake.sent if m == "PUT"] == ["/repos/wx/api/pulls/21/merge"]


# --- STK-3313: the paths every change may touch, and a test's names that are no credentials ---------------------------
def test_an_agents_notes_file_outside_the_scope_passes_consent(pol):
    """STK-3289 instance 3: `renderer/AGENTS.md` on #1448 and #1468, the agent keeping its notes true, failed consent.
    The pack's sensitive.yml `free_paths` puts an AGENTS.md at any depth in every issue's consent; any other path
    outside the scope still fails."""
    assert pol.free(["AGENTS.md", "renderer/AGENTS.md", "renderer/NOTAGENTS.md", "AGENTS.md.bak"]) == [
        "AGENTS.md", "renderer/AGENTS.md"]
    board, led = Board(), SQLiteLedger()                         # WX-21's consent: `scope: wx/api:src/*`
    repo, forge = connect()
    repo.push(A, ["src/search.py", "renderer/AGENTS.md", "AGENTS.md"])
    run(pol, led, board, repo, forge, 10)
    assert repo.statuses()[-1] == (A, "pending", "Waits for a go from ann or bea.")
    repo.push(B, ["src/search.py", "renderer/AGENTS.md", "renderer/NOTES.md"])
    run(pol, led, board, repo, forge, 15)
    assert repo.statuses()[-1] == (B, "failure", "Outside WX-21's consent: needs scope: wx/api:renderer/NOTES.md.")


# B23's tests (STK-3042, test_lander.py): names a test sets or reads, none a credential the change adds.
B23_TEST = ('env = {**os.environ, "GIT_CONFIG_KEY_1": "safe.directory"}', 'monkeypatch.setenv("ZONE_TOKEN", "x")',
            'assert env.get("GIT_CONFIG_KEY_0") == "http.extraheader"', 'os.environ["MANDATELY_ZONE_TOKEN"] = "t"')


def b23(path: str) -> list[dict]:
    return [{"filename": path, "status": "modified", "additions": len(B23_TEST),
             "patch": "@@ -1 +1,5 @@\n x = 1\n" + "".join(f"+{line}\n" for line in B23_TEST)}]


def test_a_tests_names_are_no_credentials_through_keys_reads_and_the_same_reads_in_code_still_are(tmp_path):
    """STK-3289 instance 4 (pins: #208's `keys.reads` holds both). Under tests/ the names B23's tests set and read are
    no credentials, on an issue whose consent says `keys: none`; the same lines in the package read two from the
    environment, and fail `keys`."""
    from test_credential_reads import READS
    pol = rules(tmp_path, READS)
    board, led = Board(), SQLiteLedger()
    repo, forge = connect()
    board.say(1, "## Consent\nscope: wx/api:tests/*")            # WX-21's consent: src/*, tests/*, `keys: none`
    repo.fake.routes["/repos/wx/api/pulls/21/files"] = lambda q: b23("tests/test_lander.py")
    repo.push(A, ["tests/test_lander.py"])
    run(pol, led, board, repo, forge, 10)
    assert judged(pol, led, forge).summary.splitlines()[0] == "Waits for a `go` from ann or bea."
    repo.fake.routes["/repos/wx/api/pulls/21/files"] = lambda q: b23("src/zones.py")
    repo.push(B, ["src/zones.py"])
    run(pol, led, board, repo, forge, 15)
    check = judged(pol, led, forge)
    assert check.conclusion == "failure"
    assert check.summary.splitlines()[0] == ("Outside WX-21's consent: needs `keys: MANDATELY_ZONE_TOKEN`, and 1 more "
                                             "name.")
    assert "- `keys: GIT_CONFIG_KEY_0`" in check.summary


# --- STK-3313: the asks a merge check forms, posted on the change's issue --------------------------------------------
class Writing(Board):
    """WX-21's board with its asks written: who is on it, and each comment posted (issue, text, the ids mentioned)."""
    writes = True

    def __init__(self) -> None:
        super().__init__()
        self.posted: list[tuple[str, str, list[str]]] = []

    def people(self) -> list[Actor]:
        return [Actor("ann", "Ann"), Actor("bea", "Bea"), Actor("cy", "Cy"), Actor("claude", "Claude", "agent")]

    def comment(self, ref: str, text: str, mention=()) -> str:
        self.posted.append((ref, text, list(mention)))
        return f"c{len(self.posted)}"


def asked(pol, led, board, repo, forge, minutes: float) -> watch.PassResult:
    """A pass with the board's asks on, its other writes off."""
    repo.now = T0 + timedelta(minutes=minutes)
    return watch.run_once(pol, led, board, forge, start=T0 - timedelta(minutes=5), now=repo.now,
                          writes=policy.Writes(asks=True))


def ask_rows(led, state: str | None = None) -> list:
    return sorted((r for r in led.rows(kind="ask") if r.data.get("change") == REF and state in (None, r.state)),
                  key=lambda r: r.opened)


@pytest.fixture
def releasers(tmp_path: Path) -> policy.PolicySet:
    """The test's people, with cy beside ann among those who may release."""
    d = tmp_path / ".mandately"
    shutil.copytree(PACK, d)
    every_path(d)
    (d / "people.yml").write_text("owner: [ann]\nroles:\n  release: [ann, cy]\n  go: [ann, bea]\n  ship: [ann]\n"
                                  "agents: [claude]\n")
    return policy.load(d)


def test_a_change_outside_its_consent_asks_the_release_holders_once_for_each_set_of_lines(releasers):
    """STK-3289 instance 10: #1483, #178, #186 and #1468 each failed their consent with the lines in GitHub's check
    alone, relayed to the owner by hand (the control plane's intake note did it, STK-2634). One ask on the issue, to
    the people who may release, names the change and the lines; the same lines ask nothing again, new ones ask
    anew."""
    pol, board, led = releasers, Writing(), SQLiteLedger()
    repo, forge = connect()
    repo.push(A, ["src/search.py", "README.md"])                 # README.md: outside WX-21's `scope: wx/api:src/*`
    r = asked(pol, led, board, repo, forge, 10)
    assert repo.statuses()[-1] == (A, "failure", "Outside WX-21's consent: needs scope: wx/api:README.md.")
    (issue, text, mention), = board.posted
    assert (issue, mention, r.posted) == ("WX-21", ["ann"], 1)
    assert text.splitlines()[0] == ("ASK (consent): Merging [wx/api#21](https://github.com/wx/api/pull/21) needs 1 line that WX-21's consent does not hold: "
                                    "`scope: wx/api:README.md`.")
    assert "- `widen`: the line joins the consent of WX-21's request, as yours, and " \
           "[wx/api#21](https://github.com/wx/api/pull/21) passes this part of its merge check (recommended)" in text
    assert "The reply `scope +wx/api:README.md`, or a `## Consent` block on WX-21 with the line, does it too" in text
    assert text.splitlines()[-1] == "Reply: `widen` or `hold`."     # STK-3326: one word, and Mandately writes the line
    row, = ask_rows(led)
    assert (row.state, row.data["who"], row.data["rule"]) == ("open", ["ann", "cy"], gate.CONSENT_RULE)
    assert row.data["lines"] == ["scope: wx/api:README.md"]     # what a `widen` writes
    # it was asked of Ann (`to`), so it is on her Inbox alone (STK-5443); Cy may still answer it
    item, = [i for i in inbox.data(pol, led, person="ann", control_issue=None, now=repo.now)["now"] if i["id"] == row.id]
    assert row.id not in [i["id"] for i in inbox.data(pol, led, person="cy", control_issue=None, now=repo.now)["now"]]
    assert (item["tag"], item["issue"]) == ("Ask", "WX-21")
    assert item["text"].startswith("Merging wx/api#21 needs 1 line")
    assert [(w["word"], w["primary"]) for w in item["words"]] == [("widen", True), ("hold", False)]

    assert asked(pol, led, board, repo, forge, 12).posted == 0  # a second pass at the same head asks nothing
    repo.push(B, ["src/search.py", "README.md"])                 # a new head, the same line: nothing either
    asked(pol, led, board, repo, forge, 14)
    board.say(15, "go")                                          # a go widens no consent: the ask stands
    asked(pol, led, board, repo, forge, 16)
    assert len(board.posted) == 1 and ask_rows(led)[0].state == "open"

    repo.push(C, ["src/search.py", "README.md", "docs/a.md"])    # a new line: a new ask, the old one moved
    asked(pol, led, board, repo, forge, 20)
    assert len(board.posted) == 2 and "`scope: wx/api:README.md`, `scope: wx/api:docs/a.md`" in board.posted[1][1]
    old, new = ask_rows(led)
    assert (old.state, new.state) == ("moved", "open")

    board.say(22, "## Consent\nscope: wx/api:README.md wx/api:docs/*")   # a person who may release widens it
    asked(pol, led, board, repo, forge, 24)
    assert repo.statuses()[-1] == (C, "pending", "Waits for a go from ann or bea.")
    assert [(r.data["rule"], r.state) for r in ask_rows(led)] == [
        (gate.CONSENT_RULE, "moved"), (gate.CONSENT_RULE, "moved"), (watch.CHECK_RULE, "open")]
    assert len(board.posted) == 3 and board.posted[2][1].startswith("ASK (go): Merging [wx/api#21](https://github.com/wx/api/pull/21) waits for a `go`.")
    assert board.posted[2][2] == ["ann"]                         # the class's word, from one who holds it


def test_widen_on_the_consent_ask_writes_its_lines_and_nobody_pastes_a_block(releasers):
    """STK-3326 (the owner, 2026-11-14: "to widen it later, on a held path, the ask's reply is one word ... and the
    system writes the lines"; on 2026-11-13 he was asked to copy a block eight times, and three were dropped). A
    `widen` from a person who may release writes the lines the open consent ask names into the issue's consent as
    theirs, answers the ask, and the change passes that part of its check; with no ask open it widens nothing."""
    pol, board, led = releasers, Writing(), SQLiteLedger()
    repo, forge = connect()
    board.say(1, "widen")                                        # no ask yet: refused, nothing widened
    repo.push(A, ["src/search.py", "README.md", "docs/a.md"])
    asked(pol, led, board, repo, forge, 10)
    (said,) = [t for t in led.transitions("board:WX-21") if t.rule == "command.widen"]
    assert said.verdict == "refuse" and said.reason == ("ann said `widen`, and no merge check's consent ask waits on "
                                                         "WX-21: it widens nothing.")
    (row,) = ask_rows(led)
    assert row.data["lines"] == ["scope: wx/api:README.md", "scope: wx/api:docs/a.md"]
    row.data.pop("lines")                                        # an ask raised before asks kept their lines
    led.put(row)
    asked(pol, led, board, repo, forge, 11)
    assert ask_rows(led)[0].data["lines"] == ["scope: wx/api:README.md", "scope: wx/api:docs/a.md"]
    assert len(board.posted) == 1                                # kept on the row, not asked again
    board.say(12, "widen")
    asked(pol, led, board, repo, forge, 14)
    assert repo.statuses()[-1] == (A, "pending", "Waits for a go from ann or bea.")
    (row,) = ask_rows(led, "answered")
    assert (row.data["word"], row.data["by"]) == ("widen", "ann")
    issue = led.get("board:WX-21")
    assert engine.consent_of_row(issue, led).covers("wx/api", "docs/a.md")    # kept as a bounds reply's lines are
    (widened,) = [t for t in led.transitions("board:WX-21") if t.rule == engine.WIDENED]
    assert widened.reason == ("ann widened the consent of WX-21 with `widen`, the answer to the merge check's ask about "
                              "wx/api#21 on WX-21: scope: wx/api:README.md; scope: wx/api:docs/a.md.")
    assert len(board.posted) == 2 and board.posted[1][1].startswith("ASK (go)")    # the class's word, as before


def test_widen_on_a_held_path_writes_its_line_and_the_owners_go_still_decides_the_merge(tmp_path):
    """The owner's case: under `consent_scope: held` (the default) only a path that always needs the owner's go is bound
    by the scope; one outside it fails the check, and `widen` writes its line. The path still waits for the owner's
    `go` at the merge, as every `go_paths` path does."""
    d = tmp_path / ".mandately"
    shutil.copytree(PACK, d)
    (d / "people.yml").write_text("owner: [ann]\nroles:\n  release: [ann, cy]\n  go: [ann, bea]\n  ship: [ann]\n"
                                  "agents: [claude]\n")
    pol, board, led = policy.load(d), Writing(), SQLiteLedger()
    repo, forge = connect()
    repo.push(A, ["src/search.py", "README.md", ".github/workflows/ci.yml"])     # README.md binds nothing here
    asked(pol, led, board, repo, forge, 10)
    assert repo.statuses()[-1] == (A, "failure", "Outside WX-21's consent: needs scope: wx/api:.github/workflows/ci.yml.")
    assert ask_rows(led)[0].data["lines"] == ["scope: wx/api:.github/workflows/ci.yml"]
    board.say(12, "widen")
    asked(pol, led, board, repo, forge, 14)
    assert ask_rows(led)[0].data["word"] == "widen"
    assert repo.statuses()[-1][1] == "pending" and "owner" in repo.statuses()[-1][2]


def test_a_change_that_waits_on_a_persons_word_keeps_an_open_ask_through_a_hold_and_its_lift(tmp_path):
    """mandately#416 on 2026-11-19: its go ask moved when its consent ask was wanted, the consent was widened, and
    Mandately's own `hold` on its issue then held it: a hold verdict asked nothing, and an ask once moved was never asked
    again at the same head. From 13:46Z to its merge at 15:57Z no ask named it. A held change asks for the `go` that
    merges it, and an ask another one moved is asked again when it is wanted back."""
    d = tmp_path / ".mandately"
    shutil.copytree(PACK, d)
    (d / "people.yml").write_text("owner: [ann]\nroles:\n  release: [ann, cy]\n  go: [ann, bea]\n  ship: [ann]\n"
                                  "agents: [claude]\n")
    pol, board, led = policy.load(d), Writing(), SQLiteLedger()
    repo, forge = connect()
    repo.push(A, ["src/search.py", ".github/workflows/ci.yml"])
    asked(pol, led, board, repo, forge, 10)                       # outside the consent: the consent ask
    board.say(12, "widen")
    asked(pol, led, board, repo, forge, 14)                       # the owner's go on the held path: its ask
    go = ask_rows(led, "open")
    assert [r.data["needs"] for r in go] == ["owner"]
    led.record(Transition("board:WX-21", T0 + timedelta(minutes=15), "in_progress", "mandately", "bot",
                          event="appetite:hold", rule=engine.HOLD, reason="Mandately said `hold`."))
    asked(pol, led, board, repo, forge, 16)                       # held: the go that merges it is still asked
    assert repo.statuses()[-1][1:] == ("pending", "mandately said hold; it merges after a go or release.")
    assert [r.id for r in ask_rows(led, "open")] == [go[0].id]
    led.record(Transition("board:WX-21", T0 + timedelta(minutes=17), "in_progress", "mandately", "bot",
                          event="appetite:lift", rule=engine.LIFT, reason="Mandately lifted its `hold`."))
    asked(pol, led, board, repo, forge, 18)                       # lifted: the same ask stands
    assert [r.id for r in ask_rows(led, "open")] == [go[0].id]
    board.say(20, "hold")                                         # a person's hold stands, asking nothing more
    asked(pol, led, board, repo, forge, 22)
    repo.push(B, ["src/search.py", ".github/workflows/ci.yml", "src/more.py"])
    asked(pol, led, board, repo, forge, 24)                       # a new commit under it: no `go` asked again
    assert ask_rows(led, "open") == [] and not [p for p in board.posted if p[1].startswith("ASK (go)")][1:]


def test_an_ask_another_ask_moved_is_asked_again_when_the_change_wants_it_back(tmp_path):
    """The control plane re-asked a go ask that waited on nobody (policy/lifecycle.yml:622 `cp:go_due`, STK-2797);
    Mandately's merge check asked a word once at a head, so an ask another ask had moved was never asked again."""
    d = tmp_path / ".mandately"
    shutil.copytree(PACK, d)
    (d / "people.yml").write_text("owner: [ann]\nroles:\n  release: [ann]\n  go: [ann]\n  ship: [ann]\n"
                                  "agents: [claude]\n")
    pol, board, led = policy.load(d), Writing(), SQLiteLedger()
    repo, forge = connect()
    repo.push(A, ["src/search.py", ".github/workflows/ci.yml"])
    asked(pol, led, board, repo, forge, 10)
    board.say(12, "widen")
    asked(pol, led, board, repo, forge, 14)
    (go,) = ask_rows(led, "open")
    asks.moot(go, f"{REF} no longer waits for this.", T0 + timedelta(minutes=15), "another-ask", led)
    asked(pol, led, board, repo, forge, 16)                       # it still waits for the owner's go: asked again
    (again,) = ask_rows(led, "open")
    assert again.id == f"{go.id}{watch.AGAIN}1" and again.data["needs"] == "owner"
    assert ("ASK (go): Asked again at `aaaaaaa`: another ask about this change closed, and it still waits for a `go`. "
            "Merging") in board.posted[-1][1]
    asked(pol, led, board, repo, forge, 18)
    assert [r.id for r in ask_rows(led, "open")] == [again.id]   # once
    work = led.get("board:WX-21")                                 # its issue closes while the change stays open:
    work.state, work.closed = "done", T0 + timedelta(minutes=19)  # its ask closes with it, and none is asked again
    led.put(work)
    for n in (20, 22):
        asked(pol, led, board, repo, forge, n)
    assert ask_rows(led, "open") == [] and not [r for r in ask_rows(led) if r.id.endswith(f"{watch.AGAIN}2")]


# --- the owner's go on a held path, given by the consent the owner released (STK-3326) ------------------------------
CY = Actor("cy", "Cy")
LIFECYCLE = ".mandately/lifecycle.yml"


@pytest.fixture
def owner_go(tmp_path: Path) -> policy.PolicySet:
    """The pack with consent standing for a class's go and for the owner's go on a held path it names exactly (classes.yml
    `consent_stands_for_owner_go`, the control plane's policy/consent.yml `gate: "on"`); `scope:` binds held paths only;
    cy may release and is not the owner."""
    d = tmp_path / ".mandately"
    shutil.copytree(PACK, d)
    (d / "people.yml").write_text("owner: [ann]\nroles:\n  release: [ann, cy]\n  go: [ann, bea]\n  ship: [ann]\n"
                                  "agents: [claude]\n")
    c = d / "classes.yml"
    c.write_text(c.read_text().replace("consent_stands_for_owner_go: false", "consent_stands_for_owner_go: true")
                 + "consent_stands_for_go: true\n")
    return policy.load(d)


def filed_with(block: str) -> Writing:
    """WX-21 on the board with `block` as its description's `## Consent`."""
    board = Writing()
    board.said[0].data["consent_block"] = block
    return board


def said(board: Writing, minutes: float, text: str, who: Actor = ANN, **data) -> None:
    kind = "issue.edited" if "consent_block" in data else "issue.comment"
    board.said.append(Event("board", kind, T0 + timedelta(minutes=minutes), "WX-21", who,
                            {"text": text, **data} if text else data, id=f"b:{minutes}"))


def test_a_held_file_named_in_the_block_the_owner_released_merges_with_no_go_ask(owner_go):
    """The owner's case (STK-3326, 2026-11-14: his `release` records his agreement to all of the block; consent is
    never an ask that comes afterwards). The control plane's gate: a held file the consent names is a delegated go
    citing the line (policy/consent.yml `gate: "on"`, tools/preapproval.py `gate_verdict`)."""
    board, led = filed_with(f"scope: wx/api:{LIFECYCLE}\nscope: wx/api:src/*\nkeys: none"), SQLiteLedger()
    repo, forge = connect()
    said(board, 1, "release")                                    # ann, the owner
    repo.push(A, ["src/search.py", LIFECYCLE])
    asked(owner_go, led, board, repo, forge, 10)
    (sha, state, line) = repo.statuses()[-1]
    assert (sha, state) == (A, "success") and "named in the consent ann released" in line, line
    assert board.posted == []                                    # no go ask, no consent ask


def test_a_held_file_named_in_the_block_still_waits_for_the_reviewer_when_its_class_merges_on_review(owner_go, tmp_path):
    """Consent stands for the owner's go on the held file it names, never for the Reviewer's review: the class's own
    merge still decides the rest (lifecycle.yml `verdicts.merge`, the owner's consent with a `land` that does not
    proceed: `land` whole)."""
    c = tmp_path / ".mandately" / "classes.yml"
    c.write_text(c.read_text().replace("start: release, merge: go, ship: ship, depth: accept",
                                       "start: release, merge: review, ship: ship, depth: accept"))
    pol = policy.load(tmp_path / ".mandately")
    assert pol.classes["C"].merge == "review"
    board, led = filed_with(f"scope: wx/api:{LIFECYCLE}\nscope: wx/api:src/*\nkeys: none"), SQLiteLedger()
    repo, forge = connect()
    said(board, 1, "release")
    repo.push(A, ["src/search.py", LIFECYCLE])
    asked(pol, led, board, repo, forge, 10)
    (sha, state, line) = repo.statuses()[-1]
    assert (sha, state) == (A, "pending") and "named in the consent" not in line, line
    v = engine.decide(Event("git", "pr.merged", T0 + timedelta(minutes=11), REF, ANN,
                            {"paths": ["src/search.py", LIFECYCLE], "issue": "WX-21", "head_sha": A, "repo": "wx/api"}),
                      pol, led)
    assert (v.verdict, v.needs, v.rule.split("@")[0]) == ("ask", "review", "classes.C.merge"), v


def test_the_same_block_released_by_a_releaser_who_is_not_the_owner_still_asks_the_owner(owner_go):
    board, led = filed_with(f"scope: wx/api:{LIFECYCLE}\nscope: wx/api:src/*\nkeys: none"), SQLiteLedger()
    repo, forge = connect()
    said(board, 1, "release", CY)                                # cy may release, but the go on it is the owner's
    repo.push(A, ["src/search.py", LIFECYCLE])
    asked(owner_go, led, board, repo, forge, 10)
    assert repo.statuses()[-1][:2] == (A, "pending") and "owner" in repo.statuses()[-1][2]


def test_a_block_that_names_only_the_directory_still_asks_the_owner(owner_go):
    board, led = filed_with("scope: wx/api:.mandately/*\nscope: wx/api:src/*\nkeys: none"), SQLiteLedger()
    repo, forge = connect()
    said(board, 1, "release")
    repo.push(A, ["src/search.py", LIFECYCLE])
    asked(owner_go, led, board, repo, forge, 10)
    assert repo.statuses()[-1][:2] == (A, "pending") and "owner" in repo.statuses()[-1][2]


def test_a_path_consent_never_covers_still_asks_the_owner_however_it_is_named(owner_go):
    """sensitive.yml `never_consent` (the control plane's policy/consent.yml `never`: what CI runs, ...)."""
    board, led = filed_with("scope: wx/api:.github/workflows/ci.yml\nscope: wx/api:src/*\nkeys: none"), SQLiteLedger()
    repo, forge = connect()
    said(board, 1, "release")
    repo.push(A, ["src/search.py", ".github/workflows/ci.yml"])
    asked(owner_go, led, board, repo, forge, 10)
    assert repo.statuses()[-1][:2] == (A, "pending") and "owner" in repo.statuses()[-1][2]


def test_a_held_file_outside_the_block_fails_and_the_owners_widen_then_passes_it(owner_go):
    board, led = filed_with("scope: wx/api:src/*\nkeys: none"), SQLiteLedger()
    repo, forge = connect()
    said(board, 1, "release")
    repo.push(A, ["src/search.py", LIFECYCLE])
    asked(owner_go, led, board, repo, forge, 10)
    assert repo.statuses()[-1] == (A, "failure", f"Outside WX-21's consent: needs scope: wx/api:{LIFECYCLE}.")
    said(board, 12, "widen")                                     # the owner's one word writes the line
    asked(owner_go, led, board, repo, forge, 14)
    assert repo.statuses()[-1][:2] == (A, "success"), repo.statuses()[-1]
    # cy's `widen` writes a line too, and the go on it stays the owner's
    board2, led2 = filed_with("scope: wx/api:src/*\nkeys: none"), SQLiteLedger()
    repo2, forge2 = connect()
    said(board2, 1, "release")
    repo2.push(A, ["src/search.py", LIFECYCLE])
    asked(owner_go, led2, board2, repo2, forge2, 10)
    said(board2, 12, "widen", CY)
    asked(owner_go, led2, board2, repo2, forge2, 14)
    assert repo2.statuses()[-1][:2] == (A, "pending") and "owner" in repo2.statuses()[-1][2]


def test_work_an_agent_started_before_the_owners_release_does_not_give_his_go(owner_go):
    """The block stands for the owner's go only when his own `release` started the work: the block is taken at the
    first start, and an agent's move into the start state started this one first."""
    board, led = filed_with(f"scope: wx/api:{LIFECYCLE}\nscope: wx/api:src/*\nkeys: none"), SQLiteLedger()
    repo, forge = connect()
    board.said.append(Event("board", "issue.status", T0 + timedelta(minutes=1), "WX-21", Actor("claude", "Claude", "agent"),
                            {"from": "todo", "to": "in_progress"}, id="b:moved"))
    said(board, 2, "release")
    repo.push(A, ["src/search.py", LIFECYCLE])
    asked(owner_go, led, board, repo, forge, 10)
    assert repo.statuses()[-1][:2] == (A, "pending") and "owner" in repo.statuses()[-1][2]
    assert engine.owners_consent("WX-21", "wx/api", [LIFECYCLE], owner_go, led) is None


def test_a_path_added_to_the_description_after_the_release_still_asks(owner_go):
    board, led = filed_with("scope: wx/api:src/*\nkeys: none"), SQLiteLedger()
    repo, forge = connect()
    said(board, 1, "release")
    said(board, 2, "", consent_block=f"scope: wx/api:{LIFECYCLE}\nscope: wx/api:src/*\nkeys: none", title="Search",
         labels=["impact-c"])                                   # an edit after the release binds nothing
    repo.push(A, ["src/search.py", LIFECYCLE])
    asked(owner_go, led, board, repo, forge, 10)
    assert repo.statuses()[-1][:2] == (A, "failure")


def test_a_hold_answers_a_consent_ask_and_a_closed_change_closes_it(releasers):
    pol, board, led = releasers, Writing(), SQLiteLedger()
    repo, forge = connect()
    repo.push(A, ["README.md"])
    asked(pol, led, board, repo, forge, 10)
    board.say(11, "hold")
    asked(pol, led, board, repo, forge, 12)
    row, = ask_rows(led)
    assert (row.state, row.data["word"]) == ("held", "hold")
    repo.push(B, ["docs/a.md"])
    asked(pol, led, board, repo, forge, 14)
    repo.open = False                                            # closed unmerged: its open ask goes with it
    asked(pol, led, board, repo, forge, 16)
    assert [r.state for r in ask_rows(led)] == ["held", "moved"] and len(board.posted) == 2


def test_a_change_on_the_owners_path_asks_the_owner_on_its_issue_once_per_head(pol):
    """STK-3289 (#1487 waited from about 14:10Z on 2026-11-12, #1477 the same): the owner's `go` ask was in GitHub's
    check alone. It is posted on the change's issue, naming the owner and the pull request, once per head commit; it
    closes on the go, and a change that names no issue keeps it in its check."""
    board, led = Writing(), SQLiteLedger()
    repo, forge = connect()
    board.say(1, "## Consent\nscope: wx/api:.mandately/*")      # inside WX-21's consent, on the owner's path
    repo.push(A, ["src/search.py", ".mandately/people.yml"])
    r = asked(pol, led, board, repo, forge, 10)
    assert repo.statuses()[-1][1:] == ("pending", OWNER_WAITS.replace("`", ""))
    (issue, text, mention), = board.posted
    assert (issue, mention, r.posted) == ("WX-21", ["ann"], 1)
    assert text.startswith("ASK (go): Merging [wx/api#21](https://github.com/wx/api/pull/21) waits for the owner's "
                           "`go`.\n")
    row, = ask_rows(led)
    assert (row.data["needs"], row.data["who"], row.data["rule"]) == ("owner", ["ann"], watch.CHECK_RULE)

    assert asked(pol, led, board, repo, forge, 12).posted == 0  # (g) the same head: nothing more
    assert len(board.posted) == 1

    repo.push(B)                                                 # (h) a new head with the same wait: once more
    asked(pol, led, board, repo, forge, 14)
    assert asked(pol, led, board, repo, forge, 15).posted == 0
    assert len(board.posted) == 2 and board.posted[1][:1] == ("WX-21",)
    old, new = ask_rows(led)
    assert (old.state, new.state) == ("moved", "open")

    board.say(16, "go")                                          # the owner's go on the issue answers it
    asked(pol, led, board, repo, forge, 18)
    assert repo.statuses()[-1][:2] == (B, "success")
    assert (ask_rows(led)[-1].state, ask_rows(led)[-1].data["word"]) == ("answered", "go")
    assert len(board.posted) == 2


def test_a_change_that_names_no_issue_keeps_its_ask_in_its_check(pol):
    board, led = Writing(), SQLiteLedger()
    repo, forge = connect()
    pr = repo.pr
    repo.pr = lambda: {**pr(), "title": "Search", "head": {**pr()["head"], "ref": "search"}}
    repo.push(A, [".mandately/people.yml"])
    asked(pol, led, board, repo, forge, 10)
    assert repo.statuses()[-1][1] == "pending" and board.posted == [] and ask_rows(led) == []


# --- STK-3352 (B69): a session holder's own change, judged on CI alone ------------------------------------------------
# The control plane's gate judged a person's session PR on CI alone, nothing else (gate/gatekeeper.py:44,
# `session_verdict` 223-234, `session_allowed` 236-239); mandately#220, the owner's own session branch, failed its
# check for `keys: MANDATELY_SESSION_KEY` outside STK-3042's consent instead.
SESSIONS = ("owner: [ann]\nroles:\n  release: [ann]\n  go: [ann, bea]\n  ship: [ann]\n"
            "  session: [ann, dee, ann-session]\nagents: [claude, ann-session]\n")
SESSION_FILES = [{"filename": "src/search.py", "status": "modified", "additions": 1,
                  "patch": "@@ -1 +1,2 @@\n x = 1\n+key = os.environ[\"MANDATELY_SESSION_KEY\"]"},
                 {"filename": "deploy/compose.yml", "status": "added", "additions": 1, "patch": "@@ -0,0 +1 @@\n+x: 1"}]


@pytest.fixture
def sessions(tmp_path: Path) -> policy.PolicySet:
    """The test's people, with ann (the owner) and dee holding `session`; claude and ann-session are agents, and the
    session row names ann-session too."""
    d = tmp_path / ".mandately"
    shutil.copytree(PACK, d)
    every_path(d)
    (d / "people.yml").write_text(SESSIONS)
    return policy.load(d)


def opened_by(pol, login: str, files: list[dict]) -> tuple:
    """WX-21's pull request (class C, `scope: wx/api:src/*`, `keys: none`) opened by `login`, with `files`, after one
    pass of the watch."""
    board, led = Board(), SQLiteLedger()
    repo, forge = connect()
    repo.login = login
    repo.fake.routes["/repos/wx/api/pulls/21/files"] = lambda q: files
    repo.push(A, [f["filename"] for f in files])
    run(pol, led, board, repo, forge, 10)
    return board, led, repo, forge


@pytest.mark.parametrize("login", ["ann", "dee"])
def test_a_session_holders_own_change_outside_its_consent_and_keys_passes_on_the_session_rule(sessions, login):
    """(a) mandately#220's shape: a credential read and a path outside WX-21's consent, opened by the owner or another
    session holder. The consent binds no session holder's own change, as `engine.decide` asks them for no go."""
    _, led, repo, forge = opened_by(sessions, login, SESSION_FILES)
    check = judged(sessions, led, forge)
    assert check.conclusion == "success" and check.ask is None and check.title == f"Session change by {login}"
    first, why = check.summary.splitlines()[:2]
    assert first.startswith(f"{login} landed it from their own session, which needs no go. (people.roles.session@")
    assert why == f"{login} holds `session`, so WX-21's consent does not bind their own change: CI alone decides."
    assert repo.statuses()[-1][:2] == (A, "success")


@pytest.mark.parametrize("login", ["claude", "ann-session", "bea"])
def test_anyone_elses_change_outside_its_consent_still_fails(sessions, login):
    """(b) an agent (claude; ann-session, the person's agent account, which the session row names too, is still an
    agent), and (c) a person without `session` (bea): judged as before, outside the scope and outside the keys."""
    _, led, repo, forge = opened_by(sessions, login, SESSION_FILES)
    check = judged(sessions, led, forge)
    assert check.conclusion == "failure"
    assert check.summary.splitlines()[0] == "Outside WX-21's consent: needs `scope: wx/api:deploy/compose.yml`."
    _, led, repo, forge = opened_by(sessions, login, SESSION_FILES[:1])
    check = judged(sessions, led, forge)
    assert check.conclusion == "failure"
    assert check.summary.splitlines()[0] == "Outside WX-21's consent: needs `keys: MANDATELY_SESSION_KEY`."


def test_a_session_holders_change_to_the_owners_path_still_waits_for_the_owners_go(sessions):
    """(d) dee holds `session` but is not the owner: a path in go_paths still waits for ann's go, outside the consent
    too; and so does the owner's own session (STK-3406: a session pushes as its person), until ann says go."""
    files = [{"filename": ".mandately/people.yml", "status": "modified", "additions": 1,
              "patch": "@@ -1 +1,2 @@\n x: 1\n+y: 2"}]
    _, led, repo, forge = opened_by(sessions, "dee", files)
    check = judged(sessions, led, forge)
    assert check.conclusion == "pending" and check.summary.splitlines()[0] == "Waits for the owner's `go` from ann."
    assert "dee holds `session`, so WX-21's consent does not bind their own change." in check.summary
    assert "CI alone" not in check.summary
    board, led, repo, forge = opened_by(sessions, "ann", files)
    assert judged(sessions, led, forge).summary.splitlines()[0] == "Waits for the owner's `go` from ann."
    board.say(11, "go")
    run(sessions, led, board, repo, forge, 12)
    assert judged(sessions, led, forge).conclusion == "success"


# --- STK-3353: `scope:` binds the paths that need the owner's go only, by default (classes.yml `consent_scope`) --------
@pytest.fixture
def held(tmp_path: Path) -> policy.PolicySet:
    """The test's people with the pack's classes.yml as it is: `consent_scope: held`."""
    d = tmp_path / ".mandately"
    shutil.copytree(PACK, d)
    (d / "people.yml").write_text("owner: [ann]\nroles:\n  release: [ann]\n  go: [ann, bea]\n  ship: [ann]\n"
                                  "agents: [claude]\n")
    return policy.load(d)


def test_under_held_a_path_outside_the_scope_that_needs_no_owners_go_goes_on_to_its_classs_word(held):
    """STK-3195's renderer/AGENTS.md, STK-3236's username_service.py: an ordinary file outside the scope. The control
    plane's gate read scope only on a change that asked the owner's go (its policy/consent.yml:21-30), so the check
    does not fail: WX-21 is class C, so it waits for a go, as any change of its class, and asks no one to widen it."""
    assert held.consent_scope == "held"
    board, led = Board(), SQLiteLedger()                         # WX-21's consent: `scope: wx/api:src/*`
    repo, forge = connect()
    repo.push(A, ["src/search.py", "README.md", "docs/search.md"])
    run(held, led, board, repo, forge, 10)
    assert repo.statuses()[-1] == (A, "pending", "Waits for a go from ann or bea.")
    check = judged(held, led, forge)
    assert check.conclusion == "pending" and not (check.once or "").startswith("consent:")    # no consent ask
    board.say(12, "go")
    run(held, led, board, repo, forge, 15)
    assert repo.statuses()[-1][:2] == (A, "success")


def test_under_held_a_path_that_needs_the_owners_go_outside_the_scope_fails_naming_its_line(held):
    board, led = Board(), SQLiteLedger()
    repo, forge = connect()
    repo.push(A, ["src/search.py", "README.md", ".github/workflows/ci.yml"])
    run(held, led, board, repo, forge, 10)
    assert repo.statuses()[-1] == (A, "failure", "Outside WX-21's consent: needs scope: wx/api:.github/workflows/ci.yml.")
    check = judged(held, led, forge)
    assert "- `scope: wx/api:.github/workflows/ci.yml`" in check.summary and "README.md" not in check.summary
    assert check.ask is not None and check.ask.word == "consent"


def test_under_all_any_path_outside_the_scope_fails_as_before(tmp_path, held):
    d = tmp_path / ".mandately"
    every_path(d)
    pol = policy.load(d)
    assert pol.consent_scope == "all"
    board, led = Board(), SQLiteLedger()
    repo, forge = connect()
    repo.push(A, ["src/search.py", "README.md"])
    run(pol, led, board, repo, forge, 10)
    assert repo.statuses()[-1] == (A, "failure", "Outside WX-21's consent: needs scope: wx/api:README.md.")


@pytest.mark.parametrize("scope", ["held", "all"])
def test_a_credential_name_outside_the_keys_fails_under_either_value(tmp_path, held, scope):
    d = tmp_path / ".mandately"
    if scope == "all":
        every_path(d)
    pol = policy.load(d)
    board, led = Board(), SQLiteLedger()                         # WX-21's consent: `keys: none`
    repo, forge = connect()
    repo.fake.routes["/repos/wx/api/pulls/21/files"] = lambda q: [
        {"filename": "src/search.py", "status": "modified", "additions": 1,
         "patch": "@@ -1 +1 @@\n-x = 1\n+key = os.environ['STRIPE_SECRET_KEY']"}]
    run(pol, led, board, repo, forge, 10)
    check = judged(pol, led, forge)
    assert check.conclusion == "failure"
    assert check.summary.splitlines()[0] == "Outside WX-21's consent: needs `keys: STRIPE_SECRET_KEY`."


def test_without_the_row_scope_binds_held_paths_and_a_wrong_value_is_named(tmp_path, held):
    d = tmp_path / ".mandately"
    c = d / "classes.yml"
    c.write_text("".join(line for line in c.read_text().splitlines(True) if not line.startswith("consent_scope:")))
    assert "consent_scope" not in c.read_text()
    assert policy.load(d).consent_scope == "held"
    c.write_text(c.read_text() + "consent_scope: every\n")
    with pytest.raises(policy.PolicyError) as e:
        policy.load(d)
    assert e.value.args[0] == "classes.yml: `consent_scope` is `held` or `all`"


# --- the look of a visual change (STK-4087) ---------------------------------------------------------------------------
LOOK_WAITS = "Waits for the look: `ok` on WX-950"
PATCH = [{"filename": "src/search.py", "status": "modified", "additions": 1, "patch": "@@ -1 +1 @@\n-x = 1\n+x = 2"}]


def visual_board() -> Board:
    """WX-21 with `check: visual` in its consent."""
    board = Board()
    board.said[0].data["consent_block"] = "scope: wx/api:src/\\*\nkeys: none\ncheck: visual"
    return board


def look(led, minutes: float, word: str | None = "ok", on: str = "WX-21", asked: float = 0) -> None:
    """The `ASK (test)` on `on`, asked at minute `asked` on its ask issue WX-950, with `word` from ann at `minutes`
    (None: no answer yet), as core.asks `track` keeps a reply."""
    from mandately.core.ledger import Row
    when = T0 + timedelta(minutes=minutes)
    said = {"took": word, "word": word, "by": "ann", "said_at": when.isoformat()} if word else {}
    led.put(Row(f"board:{on}/asks/b:look{minutes}", "ask", "answered" if word else "open",
                T0 + timedelta(minutes=asked), when,
                closed=when if word else None, refs=[f"board:{on}", "board:WX-950"],
                data={"needs": "test", "child": "WX-950", "to": "ann", **said}))


def test_a_visual_change_waits_for_the_looks_ok_after_its_head_and_merges_on_it(pol):
    """STK-3997 and STK-4079 merged before their look's `ok` (the owner's decision of 2026-11-22, STK-4019: the merge
    waits for it). A visual change that may merge otherwise waits for the look and says where its `ok` counts; one
    that waits for a go says it waits for the look too; an `ok` after its head lets it merge. An ask open since before
    its head asks nobody to look at it, so the check names no ask issue for it (STK-5570: STK-6497's look waited on
    STK-6501, an older iPhone try)."""
    board, led = visual_board(), SQLiteLedger()
    repo, forge = connect()
    look(led, 0, None)                                           # asked before the head, and nobody answered
    run(pol, led, board, repo, forge, 10)
    lines = judged(pol, led, forge).summary.splitlines()
    assert lines[:2] == ["Waits for a `go` from ann or bea.", "It waits for the look: `ok` on WX-21 too."]
    look(led, 10.5, None, asked=10.5)                            # the look is asked at the head
    lines = judged(pol, led, forge).summary.splitlines()
    assert lines[:2] == ["Waits for a `go` from ann or bea.", "It waits for the look: `ok` on WX-950 too."]
    board.say(12, "go")
    run(pol, led, board, repo, forge, 15)
    check = judged(pol, led, forge)
    assert (check.conclusion, check.title, check.why) == ("pending", LOOK_WAITS, "look")
    assert check.summary == (f"It waits for the look: `ok` on WX-950.\nIts issue says `check: visual`, and nobody said "
                             f"`ok` to its look at {A[:7]} yet.")
    assert repo.statuses()[-1] == (A, "pending", "It waits for the look: ok on WX-950.")
    look(led, 16)
    run(pol, led, board, repo, forge, 20)
    assert judged(pol, led, forge).conclusion == "success"
    assert repo.statuses()[-1][:2] == (A, "success")


def test_an_ok_before_the_head_does_not_count_and_one_after_it_does(pol):
    board, led = visual_board(), SQLiteLedger()
    repo, forge = connect()
    run(pol, led, board, repo, forge, 10)
    look(led, 11)                                                # the look of head A
    repo.push(B, minutes=12)                                     # a push with new lines: the look was of older code
    board.say(13, "go")
    run(pol, led, board, repo, forge, 15)
    check = judged(pol, led, forge)
    assert (check.conclusion, check.title) == ("pending", "Waits for the look: `ok` on WX-21")
    look(led, 16)
    run(pol, led, board, repo, forge, 20)
    assert judged(pol, led, forge).conclusion == "success"


def test_changes_after_an_ok_keeps_it_waiting_until_a_new_ok(pol):
    board, led = visual_board(), SQLiteLedger()
    repo, forge = connect()
    run(pol, led, board, repo, forge, 10)
    board.say(11, "go")
    look(led, 12)
    look(led, 13, "changes")                                     # a later look sends it back
    run(pol, led, board, repo, forge, 15)
    check = judged(pol, led, forge)
    assert (check.conclusion, check.why) == ("pending", "look")
    assert check.summary.splitlines()[1] == f"ann replied `changes` to its look at {A[:7]}; it waits for a new look."
    look(led, 16)
    run(pol, led, board, repo, forge, 20)
    assert judged(pol, led, forge).conclusion == "success"


def test_a_requests_check_visual_binds_its_item_and_the_ok_on_the_request_counts(pol):
    from mandately.core.ledger import Row
    board, led = Board(), SQLiteLedger()                         # WX-21's own consent says no check
    repo, forge = connect()
    run(pol, led, board, repo, forge, 10)
    row = led.get("board:WX-21")
    row.data["parent"] = "WX-20"
    led.put(row)
    led.put(Row("board:WX-20", "request", "open", T0, T0,
                consent={"description": "scope: wx/api:src/*\nkeys: none\ncheck: visual"}))
    board.say(11, "go")
    run(pol, led, board, repo, forge, 15)
    check = judged(pol, led, forge)
    assert (check.conclusion, check.title) == ("pending", "Waits for the look: `ok` on WX-21")
    assert check.summary.splitlines()[1] == f"Its request says `check: visual`, and nobody said `ok` to its look at " \
                                            f"{A[:7]} yet."
    look(led, 16, on="WX-20")
    run(pol, led, board, repo, forge, 20)
    assert judged(pol, led, forge).conclusion == "success"


def test_a_change_whose_check_is_auto_or_unsaid_never_waits_for_a_look(pol):
    for block in ("scope: wx/api:src/\\*\nkeys: none\ncheck: auto", "scope: wx/api:src/\\*\nkeys: none"):
        board, led = Board(), SQLiteLedger()
        board.said[0].data["consent_block"] = block
        repo, forge = connect()
        run(pol, led, board, repo, forge, 10)
        board.say(11, "go")
        run(pol, led, board, repo, forge, 15)
        assert judged(pol, led, forge).conclusion == "success"


def test_the_ok_holds_for_the_looked_head_brought_up_to_date_and_not_for_new_lines(pol):
    """The control plane asked the look once per ship task and read no head (tools/shipper.py:971-991 `looked`), so a
    head that adds and removes the same lines as the looked one (core.engine `note_change`) keeps its `ok`, whatever
    classes.yml `update_keeps` says; a head with new lines asks for a new look."""
    board, led = visual_board(), SQLiteLedger()
    repo, forge = connect()
    repo.fake.routes["/repos/wx/api/pulls/21/files"] = lambda q: PATCH
    run(pol, led, board, repo, forge, 10)
    board.say(11, "go")
    look(led, 12)
    run(pol, led, board, repo, forge, 15)
    assert judged(pol, led, forge).conclusion == "success"
    repo.push(B, minutes=16)                                     # main merged in: the same lines
    board.say(17, "go")                                          # a go, as classes.yml `update_keeps` may not keep it
    run(pol, led, board, repo, forge, 20)
    assert judged(pol, led, forge).conclusion == "success"
    repo.fake.routes["/repos/wx/api/pulls/21/files"] = lambda q: [{**PATCH[0], "patch": "@@ -1 +1 @@\n-x = 1\n+x = 3"}]
    repo.push(C, minutes=21)                                     # new lines: the look was of other code
    board.say(22, "go")
    run(pol, led, board, repo, forge, 25)
    check = judged(pol, led, forge)
    assert (check.conclusion, check.why) == ("pending", "look")


def test_stk_4386_the_ok_holds_at_the_update_when_main_later_takes_files_of_the_change_as_they_are(pol):
    """mandately#542: ann's `ok` at 79b5cd98 carried to Mandately's merge of main, cd0a02f9; at 23:52 main's 15b727a5
    removed 34 files the change removes too, so the merge check took them out of cd0a02f9's list (core.watch `_net`),
    its fingerprint moved at the same head, and the look was asked for again."""
    board, led = visual_board(), SQLiteLedger()
    repo, forge = connect()
    gone = {"filename": "src/old.js.gz", "status": "removed", "sha": "o1", "additions": 0}
    repo.fake.routes["/repos/wx/api/pulls/21/files"] = lambda q: [*PATCH, gone]
    run(pol, led, board, repo, forge, 10)
    board.say(11, "go")
    look(led, 12)
    repo.push(B, minutes=16)                                     # main merged in: the same lines
    board.say(17, "go")
    run(pol, led, board, repo, forge, 20)
    assert judged(pol, led, forge).conclusion == "success"
    main_routes(repo, [])                                        # main removes the file the change removes
    repo.fake.routes[f"/repos/wx/api/compare/{B}...{M}"] = {"ahead_by": 1, "files": [
        {"filename": "src/old.js.gz", "status": "removed"}]}
    run(pol, led, board, repo, forge, 25)
    assert judged(pol, led, forge).conclusion == "success"
    assert led.get(ROW).data["same"]["heads"] == [A, B]
    repo.fake.routes["/repos/wx/api/pulls/21/files"] = lambda q: [{**PATCH[0], "patch": "@@ -1 +1 @@\n-x = 1\n+x = 3"}]
    repo.push(C, minutes=26)                                     # new lines: the look was of other code
    board.say(27, "go")
    run(pol, led, board, repo, forge, 30)
    check = judged(pol, led, forge)
    assert (check.conclusion, check.why) == ("pending", "look")


def at_tip(repo: Repo, tip: str, behind: dict[str, dict[str, str]]) -> None:
    """Main's tip is `tip`, and for each head in `behind`, the files main changed since that head left it (path: its
    blob at the tip), as GitHub's compare of the head with the tip lists them."""
    main_routes(repo, [])
    repo.fake.routes.update({"/repos/wx/api/commits/main": {"sha": tip, "parents": [{"sha": P}]},
                             f"/repos/wx/api/commits/{tip}/status": {"statuses": []},
                             f"/repos/wx/api/commits/{tip}/check-runs": {"check_runs": []}})
    for head, files in behind.items():
        repo.fake.routes[f"/repos/wx/api/compare/{head}...{tip}"] = {"ahead_by": len(files) or 1, "files": [
            {"filename": f, "sha": blob, "status": "modified"} for f, blob in files.items()]}


def listed(repo: Repo, blobs: dict[str, str]) -> None:
    """The pull request's files: each path with its blob at the head, and a patch that sets its one line to the blob."""
    repo.fake.routes["/repos/wx/api/pulls/21/files"] = lambda q: [
        {"filename": f, "status": "modified", "sha": blob, "additions": 1, "patch": f"@@ -1 +1 @@\n-x\n+{blob}"}
        for f, blob in blobs.items()]


def test_stk_4635_the_ok_holds_when_the_update_takes_mains_change_to_a_file_the_branch_held_a_copy_of(pol):
    """STK-4247's land change on 2026-12-02: the runtime's commits copied main's newer docs onto the branch, equal to
    main's tip, so the change was its own files and ann's `ok` stood. Main changed one of them again (STK-4355), so the
    head's copy differed from the tip and the run took the fingerprint with it; Mandately's merge of main took it out
    again, and the look was asked for a second time, at a head whose own lines were the looked ones."""
    board, led = visual_board(), SQLiteLedger()
    repo, forge = connect()
    listed(repo, {"src/search.py": "s1", "src/guide.md": "g1"})     # g1: the runtime's copy of main's guide
    at_tip(repo, M, {A: {"src/guide.md": "g1"}})
    run(pol, led, board, repo, forge, 10)
    board.say(11, "go")
    look(led, 12)
    run(pol, led, board, repo, forge, 15)
    assert judged(pol, led, forge).conclusion == "success"
    moved = "f" * 40                                            # main changes the guide again
    at_tip(repo, moved, {A: {"src/guide.md": "g2"}})
    run(pol, led, board, repo, forge, 17)
    assert led.get(ROW).data["same"]["copied"]["paths"] == ["src/guide.md"]
    listed(repo, {"src/search.py": "s1", "src/guide.md": "g2"})     # main merged in: the guide is main's again
    at_tip(repo, moved, {B: {"src/guide.md": "g2"}})
    repo.push(B, minutes=18)
    run(pol, led, board, repo, forge, 20)
    assert judged(pol, led, forge).conclusion == "success"
    assert led.get(ROW).data["same"]["heads"] == [A, B]


def test_stk_4635_an_own_edit_to_a_file_main_changed_is_a_new_change_when_the_update_resolves_it(pol):
    """The branch's guide is its own edit (h1), never main's content; main changes the guide too, and the update
    resolves the two by taking main's side. The guide leaves the change as a copy would, but the head before held no
    copy of main there: what it adds and removes moved, and the look is asked for again."""
    board, led = visual_board(), SQLiteLedger()
    repo, forge = connect()
    listed(repo, {"src/search.py": "s1", "src/guide.md": "h1"})
    at_tip(repo, M, {A: {"src/guide.md": "m1"}})
    run(pol, led, board, repo, forge, 10)
    board.say(11, "go")
    look(led, 12)
    run(pol, led, board, repo, forge, 15)
    assert judged(pol, led, forge).conclusion == "success" and "copied" not in led.get(ROW).data["same"]
    listed(repo, {"src/search.py": "s1", "src/guide.md": "m1"})     # the resolution: main's guide
    at_tip(repo, M, {B: {"src/guide.md": "m1"}})
    repo.push(B, minutes=16)
    board.say(17, "go")
    run(pol, led, board, repo, forge, 20)
    check = judged(pol, led, forge)
    assert (check.conclusion, check.why) == ("pending", "look")
    assert led.get(ROW).data["same"]["heads"] == [B]


def test_k36_stk_4862_the_ok_holds_at_a_head_whose_runtime_copy_is_of_an_older_main(pol):
    """STK-4862 (K36): the Lander moved the change to a head whose runtime commit copied main's guide as main had it a
    few commits back (g1); main's tip had changed it since (g2), so the copy was never the tip's while it was the head
    and the fingerprint took it in: the look was asked for again (STK-4979). The Lander keeps the copies it found at the
    head it landed (core.lander `_echoes`, `landed_for.echoes`), and the fingerprint leaves them out, so ann's `ok`
    holds; at a head the Lander did not find them at, the look is asked again, as before."""
    for kept in (True, False):
        board, led = visual_board(), SQLiteLedger()
        repo, forge = connect()
        listed(repo, {"src/search.py": "s1"})
        at_tip(repo, M, {A: {}})
        run(pol, led, board, repo, forge, 10)
        board.say(11, "go")
        look(led, 12)
        run(pol, led, board, repo, forge, 15)
        assert judged(pol, led, forge).conclusion == "success"
        listed(repo, {"src/search.py": "s1", "src/guide.md": "g1"})     # g1: main's guide a few commits back
        at_tip(repo, M, {B: {"src/guide.md": "g2"}})
        row = led.get(ROW)
        row.data["landed_for"] = {"role": "Lander", "head": B, **({"echoes": ["src/guide.md"]} if kept else {})}
        led.put(row)
        repo.push(B, minutes=16)
        board.say(17, "go")
        run(pol, led, board, repo, forge, 20)
        check = judged(pol, led, forge)
        if kept:
            assert check.conclusion == "success" and led.get(ROW).data["same"]["heads"] == [A, B]
        else:
            assert (check.conclusion, check.why) == ("pending", "look")


@pytest.mark.parametrize("own", ["s1", "s2"], ids=["its own lines as looked at", "its own lines moved"])
def test_stk_5115_the_head_the_update_over_copies_makes_keeps_the_ok_only_for_the_same_change(pol, own):
    """K36's rest: the Integrator brought STK-4862's head B up to date over its copy of main's guide (core.integrator
    `_update`, the forge's `update_echoes`), so the guide is main's again and the change is its own files at the new
    head C. C is a new head: its merge check carries ann's `ok` over it while its own lines are the ones she looked at
    (classes.yml `update_keeps`, the copies left out of the fingerprint), and asks for the look again otherwise."""
    board, led = visual_board(), SQLiteLedger()
    repo, forge = connect()
    listed(repo, {"src/search.py": "s1"})
    at_tip(repo, M, {A: {}})
    run(pol, led, board, repo, forge, 10)
    board.say(11, "go")
    look(led, 12)
    listed(repo, {"src/search.py": "s1", "src/guide.md": "g1"})
    at_tip(repo, M, {B: {"src/guide.md": "g2"}})
    row = led.get(ROW)
    row.data["landed_for"] = {"role": "Lander", "head": B, "echoes": ["src/guide.md"]}
    led.put(row)
    repo.push(B, minutes=16)
    board.say(17, "go")
    run(pol, led, board, repo, forge, 20)
    assert judged(pol, led, forge).conclusion == "success"
    listed(repo, {"src/search.py": own})                # the merge of main: the guide is main's again
    at_tip(repo, M, {C: {}})
    repo.push(C, minutes=21)
    board.say(22, "go")
    run(pol, led, board, repo, forge, 25)
    check = judged(pol, led, forge)
    if own == "s1":
        assert check.conclusion == "success" and led.get(ROW).data["same"]["heads"] == [A, B, C]
    else:
        assert (check.conclusion, check.why) == ("pending", "look")


# A site page's diff as the build stamps its frame (STK-5204): a frame line, the stable last line of its header, the
# page's own lines, the stable first line of its footer.
FRAME = "@@ -{n} +{n} @@\n >{frame}</a\n ></header>\n-<p>{was}</p>\n+<p>{now}</p>\n <footer class=\"foot\"\n"


@pytest.mark.parametrize("frame, now", [("Docs", "Security"), ("Docs and guides", "Security"),
                                        ("Docs", "Security and data")],
                         ids=["main changed its tests elsewhere", "the frame re-stamped beside its lines",
                              "its own lines moved"])
def test_stk_5197_the_ok_holds_over_a_merge_of_main_that_moves_a_file_github_lists_without_its_diff(pol, frame, now):
    """mandately#684 (STK-4817): ann's `ok` at 2f53ed2f was asked again at 3 of Mandately's merges of main (4bad5b26,
    d6d56c26, 77cc1002), though the change added and removed the same lines. 14 of its site pages each had a patch of
    84 KB (the frame, one line of 21 KB, as context), so GitHub left the patch of tests/test_site.py out, and it
    counted by its blob: main changed it elsewhere at each of the 3 and at none of the merges that kept the `ok`. The
    merge check reads such a diff from git (`patches`, ending in a newline as git's does, where GitHub's own patch does
    not), so the `ok` holds while the change's own lines and their neighbours are the looked ones. A re-stamped frame
    held one of those neighbours while it was one line (#684's 5 conflict merges asked again); stacked on short lines,
    the page's own lines border its header's last line and its footer's first, which no frame change moves, so the `ok`
    holds over it too (STK-5204), and the look is asked again once a page's hand-written part moved."""
    board, led = visual_board(), SQLiteLedger()
    repo, forge = connect()
    diffs = {A: FRAME.format(n=31, frame="Docs", was="Privacy", now="Security"),
             B: FRAME.format(n=33, frame=frame, was="Privacy", now=now)}
    forge.patches = lambda r, sha, paths: {p: diffs[sha] for p in paths}

    def listed_whole(blob: str, page: str | None = None) -> None:     # past GitHub's diff budget: the blob alone
        repo.fake.routes["/repos/wx/api/pulls/21/files"] = lambda q: [
            {"filename": f, "status": "modified", "sha": f"{blob}-{f}", "additions": 1,
             **({"patch": page} if page and f.endswith(".html") else {})}
            for f in ("src/site/security.html", "src/tests/test_site.py")]
    listed_whole("at-A", page=diffs[A].rstrip("\n"))   # GitHub shows the page's diff here, and not at B
    at_tip(repo, M, {A: {}})
    run(pol, led, board, repo, forge, 10)
    board.say(11, "go")
    look(led, 12)
    run(pol, led, board, repo, forge, 15)
    assert judged(pol, led, forge).conclusion == "success"
    listed_whole("at-B")                            # main merged in: its tests changed elsewhere, both listed whole
    at_tip(repo, M, {B: {}})
    repo.push(B, minutes=16)
    board.say(17, "go")
    run(pol, led, board, repo, forge, 20)
    check = judged(pol, led, forge)
    if now == "Security":                       # its own lines as looked at, moved down, the frame above them or not
        assert check.conclusion == "success" and led.get(ROW).data["same"]["heads"] == [A, B]
    else:
        assert (check.conclusion, check.why) == ("pending", "look")


def test_stk_4635_a_copy_carries_from_the_head_it_was_seen_at_and_a_revert_to_an_older_main_does_not():
    """note_change alone: the copies are the head's, kept over its passes; an update matches the fingerprint less them.
    A head whose file main's tip never held while it was the head keeps it in, so an update that drops it is new."""
    row = Row("git:wx/api#21", "land", "opened", T0, T0, data={"head_sha": A, "head_at": T0.isoformat()})
    own, copy = ({"path": "src/search.py", "status": "modified", "sha": "s1", "patch": "@@ -1 +1 @@\n-x\n+s1"},
                 {"path": "src/guide.md", "status": "modified", "sha": "g1", "patch": "@@ -1 +1 @@\n-x\n+g1"})
    alone = {"files": [own], "paths": ["src/search.py"]}
    netted = {**alone, "same_as_base": ["src/guide.md"]}
    whole = {"files": [own, copy], "paths": ["src/search.py", "src/guide.md"]}
    assert engine.note_change(row, A, engine.change_of(netted), netted) is True
    assert row.data["same"]["copied"] == {"at": A, "paths": ["src/guide.md"], "own": engine.change_of(alone)}
    assert engine.note_change(row, A, engine.change_of(whole), whole) is True      # main moved: the copy is listed
    assert row.data["same"]["copied"]["own"] == engine.change_of(alone) != row.data["same"]["own"]
    assert engine.note_change(row, A, engine.change_of(whole), whole) is False
    row.data["head_sha"] = B
    assert engine.note_change(row, B, engine.change_of(netted), netted) is True    # the update: the same change
    assert row.data["same"]["heads"] == [A, B] and row.data["same"]["copied"]["at"] == B

    fresh = Row("git:wx/api#22", "land", "opened", T0, T0, data={"head_sha": A, "head_at": T0.isoformat()})
    assert engine.note_change(fresh, A, engine.change_of(whole), whole) is True    # never main's tip while the head
    fresh.data["head_sha"] = B
    assert engine.note_change(fresh, B, engine.change_of(netted), netted) is True
    assert fresh.data["same"]["heads"] == [B]


# classes.yml `built` (STK-4594): an app built from ui/ and committed, named by its content, as Mandately's own is
BUILT = "built:\n  - {name: app, paths: ['wx/api:app/*'], from: ['wx/api:ui/*'], build: cd ui && npm run build,\n" \
        "     check: python3 scripts/ui_build.py --check}\n"


def built_files(repo: Repo, source: str, bundle: str) -> None:
    """The pull request's files: its source `ui/search.ts` with the line `source` added, and the app built from it,
    whose bundle's name and blob are `bundle`."""
    repo.fake.routes["/repos/wx/api/pulls/21/files"] = lambda q: [
        {"filename": "ui/search.ts", "status": "modified", "sha": f"u-{source}", "additions": 1,
         "patch": f"@@ -1 +1,2 @@\n x = 1\n+{source}"},
        {"filename": f"app/assets/search-{bundle}.js", "status": "added", "sha": bundle, "additions": 1,
         "patch": f"@@ -0,0 +1 @@\n+{bundle}"},
        {"filename": "app/manifest.json", "status": "modified", "sha": f"m-{bundle}", "additions": 1,
         "patch": f"@@ -1 +1 @@\n-{{}}\n+{{\"search\": \"{bundle}\"}}"}]


def test_stk_4594_a_rebuild_over_main_keeps_the_look_and_the_go_and_a_new_source_line_keeps_neither(tmp_path):
    """mandately#534 (STK-4291) at ffb55cf2, "Merge main ...: the built app rebuilt from the merged ui/": outside its
    82 built files the change was the one at f4d29f92, and its look was asked for again. The files a `built` row names
    leave the fingerprint (core.engine `change_of`), so the rebuilt head keeps the `ok` and the go; a head that also
    adds a source line keeps neither."""
    d = tmp_path / ".mandately"
    shutil.copytree(PACK, d)
    every_path(d)
    (d / "people.yml").write_text("owner: [ann]\nroles:\n  release: [ann]\n  go: [ann, bea]\n  ship: [ann]\n"
                                  "agents: [claude]\n")
    (d / "classes.yml").write_text((d / "classes.yml").read_text() + BUILT)
    pol = policy.load(d)
    assert [(b.name, b.paths, b.sources) for b in pol.built] == [("app", ("wx/api:app/*",), ("wx/api:ui/*",))]
    board, led = visual_board(), SQLiteLedger()
    board.said[0].data["consent_block"] = "scope: wx/api:ui/\\*\nscope: wx/api:app/\\*\nkeys: none\ncheck: visual"
    repo, forge = connect()
    built_files(repo, "y = 2", "Ab12")
    run(pol, led, board, repo, forge, 10)
    board.say(11, "go")
    look(led, 12)
    run(pol, led, board, repo, forge, 15)
    assert judged(pol, led, forge).conclusion == "success"
    built_files(repo, "y = 2", "Cd34")                          # main merged in: the app rebuilt with new bytes
    repo.push(B, minutes=16)
    run(pol, led, board, repo, forge, 20)
    check = judged(pol, led, forge)
    assert (check.conclusion, check.title) == ("success", "Go from ann")
    assert led.get(ROW).data["same"]["heads"] == [A, B]
    built_files(repo, "y = 3", "Ef56")                          # a new source line, and its build
    repo.push(C, minutes=21)
    run(pol, led, board, repo, forge, 25)
    assert (judged(pol, led, forge).conclusion, judged(pol, led, forge).why) == ("pending", "go")
    board.say(26, "go")                                         # the go at the new lines: the look is still owed
    run(pol, led, board, repo, forge, 30)
    check = judged(pol, led, forge)
    assert (check.conclusion, check.why) == ("pending", "look")
    engine_alone = engine.change_of({"repo": "wx/api", "files": [
        {"path": "ui/search.ts", "status": "modified", "sha": "u", "patch": "@@ -1 +1,2 @@\n x = 1\n+y = 2"},
        {"path": "app/a.js", "status": "added", "sha": "Ab12"}], "paths": ["ui/search.ts", "app/a.js"]}, pol)
    assert engine_alone == engine.change_of({"repo": "wx/api", "files": [
        {"path": "ui/search.ts", "status": "modified", "sha": "u2", "patch": "@@ -4 +4,2 @@\n x = 1\n+y = 2"},
        {"path": "app/b.js", "status": "added", "sha": "Cd34"}], "paths": ["ui/search.ts", "app/b.js"]}, pol)
    assert engine.change_of({"repo": "wx/web", "files": [{"path": "app/a.js", "status": "added", "sha": "Ab12"}],
                             "paths": ["app/a.js"]}, pol) is not None    # another repository's app/ is its own


def asked_at(led, opened: float, said: float | None, text: str = "ok", took: str | None = "ok",
             heads: tuple[str, ...] = (A,), ran: float | None = None) -> None:
    """The builder's run on WX-21 that ended at `ran` (a minute before the ask, by default) with `heads` on its branch,
    then the look's `ASK (test)` opened at `opened`, answered with `text` at `said` as its row keeps it (`took`)."""
    from mandately.core.ledger import Row
    ended = T0 + timedelta(minutes=(opened - 1) if ran is None else ran)
    led.put(Row("board:WX-21/runs/r1", "run", "done", ended - timedelta(minutes=5), ended, closed=ended,
                refs=["board:WX-21"], data={"request": "WX-21", "agent": "multica-agent:lander",
                                            "heads": {"wx/api": {f"agent/lander/wx-21-{i}": h
                                                                 for i, h in enumerate(heads)}}}))
    when = T0 + timedelta(minutes=said) if said is not None else None
    reply = {"took": took, "word": took or text, "text": text, "by": "ann", "said_at": when.isoformat(),
             "asked_by": "multica-agent:conductor", "replies": ["ok", "changes"]} if when else {}
    led.put(Row(f"board:WX-21/asks/b:frames{opened}", "ask", "answered" if when else "open",
                T0 + timedelta(minutes=opened), when or T0 + timedelta(minutes=opened), closed=when,
                refs=["board:WX-21", "board:WX-950"], data={"needs": "test", "child": "WX-950", "to": "ann", **reply}))


def test_stk_4116_an_ok_given_before_the_land_opened_counts_at_the_commit_its_look_was_asked_at(pol):
    """mandately#485: the looker said `ok` on STK-4092 at 20:09:28 to the frames of 10ef39f, and Mandately opened the land
    from that same commit at 20:10:37; the look counted only since the row opened, so it waited for an `ok` already
    given. The look counts for a head its ask was asked at (`looked_at`: the builder's run that ended before it), and a
    later commit still needs a new look."""
    board, led = visual_board(), SQLiteLedger()
    repo, forge = connect()
    asked_at(led, -20, -1)                                       # asked at A, `ok` a minute before the land opens
    run(pol, led, board, repo, forge, 10)
    board.say(11, "go")
    run(pol, led, board, repo, forge, 15)
    assert judged(pol, led, forge).conclusion == "success"
    repo.fake.routes["/repos/wx/api/pulls/21/files"] = lambda q: [{**PATCH[0], "patch": "@@ -1 +1 @@\n-x = 1\n+x = 3"}]
    repo.push(B, minutes=16)                                     # new lines: the frames were of A
    board.say(17, "go")
    run(pol, led, board, repo, forge, 20)
    check = judged(pol, led, forge)
    assert (check.conclusion, check.why) == ("pending", "look")


def test_an_ok_given_before_the_land_at_another_commit_does_not_count(pol):
    board, led = visual_board(), SQLiteLedger()
    repo, forge = connect()
    asked_at(led, -20, -1, heads=(C,))                           # the frames came from C; the land opens at A
    run(pol, led, board, repo, forge, 10)
    board.say(11, "go")
    run(pol, led, board, repo, forge, 15)
    check = judged(pol, led, forge)
    assert (check.conclusion, check.why) == ("pending", "look")
    assert check.summary.splitlines()[1] == f"Its issue says `check: visual`, and nobody said `ok` to its look at " \
                                            f"{A[:7]} yet."


def test_stk_4116_a_run_that_ended_after_the_ask_does_not_name_the_looked_commit(pol):
    board, led = visual_board(), SQLiteLedger()
    repo, forge = connect()
    asked_at(led, -20, -1, ran=-15)                              # A came after the look was asked
    run(pol, led, board, repo, forge, 10)
    board.say(11, "go")
    run(pol, led, board, repo, forge, 15)
    assert judged(pol, led, forge).why == "look"


def test_stk_4116_an_ok_ended_by_a_full_stop_kept_unread_before_counts_as_the_ok(pol):
    """mandately#481: the looker's reply on STK-4093, "ok. Three small follow-ups for a new item:", was kept with `took:
    None`, so the change "waits for a new look". The reply is read again from its row (core.asks `answer_of`); "ok, but
    change the colour" takes none and keeps it waiting."""
    board, led = visual_board(), SQLiteLedger()
    repo, forge = connect()
    run(pol, led, board, repo, forge, 10)
    board.say(11, "go")
    asked_at(led, 11, 12, text="ok, but change the colour", took=None)
    run(pol, led, board, repo, forge, 15)
    check = judged(pol, led, forge)
    assert (check.conclusion, check.why) == ("pending", "look")
    assert check.summary.splitlines()[1] == f"ann replied `ok, but change the colour` to its look at {A[:7]}; it " \
                                            "waits for a new look."
    asked_at(led, 16, 17, text="ok. Three small follow-ups for a new item:", took=None)
    run(pol, led, board, repo, forge, 20)
    assert judged(pol, led, forge).conclusion == "success"


def test_stk_4116_a_stored_look_answered_ok_and_stops_counts_and_the_check_does_not_raise(pol):
    """A stored answered look whose text is "ok ..." is read again on every pass (`answer_of`); `takes` read `norm`'s
    `ok ` as an empty word and raised IndexError at 364c106, so the merge check raised on every pass."""
    board, led = visual_board(), SQLiteLedger()
    repo, forge = connect()
    run(pol, led, board, repo, forge, 10)
    board.say(11, "go")
    asked_at(led, 11, 12, text="ok ...", took=None)
    run(pol, led, board, repo, forge, 15)
    assert judged(pol, led, forge).conclusion == "success"


# --- sensitive.yml `look_paths` (STK-4722, STK-4724) ------------------------------------------------------------------
DRAWS_NOTHING = ["src/mandately/core/gate.py", "docs/rules/paths.md"]
NO_LOOK = "Its issue says `check: visual`, and it touches no path in sensitive.yml `look_paths`, so no look is asked."
# A team's `reactions.look` row, as the first team writes it: a change that waits for a look nobody was asked wakes
# its builder
LOOK_ROW = ("  look: {when: [change_waits, waits is look, not run_going, not ask_open], then: wake assignee, "
            "why: a visual change that waits for a look nobody was asked wakes its builder to ask it, after_min: 30, "
            "max: 2}\n")


def looking(tmp_path: Path, entries: str | None = '["ui/*", "wx/web:src/*"]') -> policy.PolicySet:
    """The test rules with sensitive.yml `look_paths` set to `entries` (None: unset, as the pack has it) and
    a team's `reactions.look` row (`LOOK_ROW`)."""
    d = rules_in(tmp_path)
    if entries is not None:
        (d / "sensitive.yml").write_text((d / "sensitive.yml").read_text() + f"look_paths: {entries}\n")
    f = d / "lifecycle.yml"
    f.write_text(f.read_text().replace("\nreactions:\n", "\nreactions:\n" + LOOK_ROW, 1))
    return policy.load(d)


def wide_visual_board() -> Board:
    """WX-21 with `check: visual`, its scope its code, its docs and its screens."""
    board = Board()
    board.said[0].data["consent_block"] = ("scope: wx/api:src/\\*\nscope: wx/api:docs/\\*\nscope: wx/api:ui/\\*\n"
                                           "keys: none\ncheck: visual")
    return board


def look_facts(pol, led, minutes: float) -> list:
    """What `reactions.look` reads at `minutes`: the changes that wait for a look."""
    from mandately.core import reactions
    (r,) = [r for r in pol.reactions if r.key == "reactions.look"]
    return list(reactions.FACTS[r.on].read(r, reactions.reading(pol, led, T0 + timedelta(minutes=minutes))))


def test_stk_4724_a_visual_change_that_touches_no_look_path_merges_with_no_look_and_says_so(tmp_path):
    """STK-4708's mandately#597 changed the page server's code, its tests and a docs paragraph, and waited 35 minutes
    for a look under its request's `check: visual`. Under `look_paths`, a change that touches none of them asks no look:
    its check names the key, and `reactions.look` (which reads `waits is look`) wakes nobody for it. So does an item's
    copy of its request's `check:` line (`plan` copies the consent onto every item); an item whose own `check` mark
    says `visual` waits for its look whatever it touches (the owner's `item` on STK-6514: STK-6496's colour
    corrections merged with the look of its sheet owed)."""
    from mandately.core.ledger import Row
    pol, board, led = looking(tmp_path), wide_visual_board(), SQLiteLedger()
    repo, forge = connect()
    repo.paths = DRAWS_NOTHING
    run(pol, led, board, repo, forge, 10)
    row = led.get("board:WX-21")                                  # an item, its request's consent copied onto it
    row.data["parent"] = "WX-20"
    led.put(row)
    led.put(Row("board:WX-20", "request", "open", T0, T0, consent=row.consent))
    check = judged(pol, led, forge)
    assert check.summary.splitlines()[:2] == ["Waits for a `go` from ann or bea.", NO_LOOK]
    assert check.why != "look"
    row.data["metadata"] = {**(row.data.get("metadata") or {}), "check": "visual"}    # its own look is owed
    led.put(row)
    check = judged(pol, led, forge)
    assert check.summary.splitlines()[:2] == ["Waits for a `go` from ann or bea.", "It waits for the look: `ok` on WX-21 too."]
    row.data["metadata"] = {k: v for k, v in row.data["metadata"].items() if k != "check"}
    led.put(row)
    board.say(11, "go")
    run(pol, led, board, repo, forge, 15)
    check = judged(pol, led, forge)
    assert (check.conclusion, check.title, check.why) == ("success", "Go from ann", "passed")
    assert check.summary.splitlines()[1] == NO_LOOK
    assert led.get(ROW).data["judged"]["why"] == "passed"
    assert look_facts(pol, led, 60) == []


def drawing(repo: Repo, screen: str = "v1", near: str = "intro", code: str = "g1", *more: str) -> None:
    """The pull request's files: a screen under `look_paths` that sets its line to `screen`, a docs page whose own line
    sits after `near`, a code file that sets its line to `code`, and each code file of `more`, none under them."""
    patch = lambda f, body: {"filename": f, "status": "modified", "additions": 1, "patch": f"@@ -1 +1 @@\n{body}"}  # noqa: E731
    repo.fake.routes["/repos/wx/api/pulls/21/files"] = lambda q: [
        patch("ui/src/screens/overview.tsx", f"-x\n+{screen}"), patch("docs/rules/paths.md", f" {near}\n-x\n+d1"),
        patch("src/mandately/core/gate.py", f"-x\n+{code}"), *(patch(f, "-x\n+y") for f in more)]


def test_stk_4724_a_change_that_touches_a_look_path_waits_for_its_look_and_an_ok_passes_it(tmp_path):
    """Once `ok`, the look carries over every head that adds and removes the same lines under `look_paths`, whatever
    moved outside them (STK-6081: a runtime's copies of main entering or leaving the change, main moving a docs page's
    own lines, an edit of code alone); a line moved under them, or a `changes` since, asks for a new look."""
    pol, board, led = looking(tmp_path), wide_visual_board(), SQLiteLedger()
    repo, forge = connect()
    drawing(repo)
    run(pol, led, board, repo, forge, 10)
    board.say(11, "go")
    run(pol, led, board, repo, forge, 15)
    check = judged(pol, led, forge)
    assert (check.conclusion, check.title, check.why) == ("pending", "Waits for the look: `ok` on WX-21", "look")
    assert NO_LOOK not in check.summary
    assert led.get(ROW).data["judged"]["why"] == "look"
    assert [f.data["why"] for f in look_facts(pol, led, 60)] == ["look"]      # the row's wake reads it
    look(led, 16)
    run(pol, led, board, repo, forge, 20)
    assert judged(pol, led, forge).conclusion == "success"
    repo.push(B, minutes=21)                                      # the same change at B, then its row as kept before
    run(pol, led, board, repo, forge, 22)                         # `same.drawn` was: the `ok` it carried stays
    row = led.get(ROW)
    assert row.data["same"]["heads"] == [A, B] and row.data["same"].pop("drawn")
    led.put(row)
    run(pol, led, board, repo, forge, 23)
    assert judged(pol, led, forge).conclusion == "success"
    assert led.get(ROW).data["same"]["drawn"]["heads"] == [A, B]
    moves = [("1" * 40, ("v1", "intro", "g1", "src/copy.py")),    # (a) a file outside them joins the change
             ("2" * 40, ("v1", "intro", "g1")),                   # (b) and leaves it
             ("3" * 40, ("v1", "moved", "g1")),                   # (c) main moves the docs page's own lines
             ("4" * 40, ("v1", "moved", "g2"))]                   # (d) an edit of code alone, no merge of main
    for n, (sha, files) in enumerate(moves):
        drawing(repo, *files)
        repo.push(sha, minutes=24 + 5 * n)
        board.say(25 + 5 * n, "go")                               # the whole change moved: a go, as review and go
        run(pol, led, board, repo, forge, 28 + 5 * n)             # carry over the whole change alone
        assert judged(pol, led, forge).conclusion == "success", files
    assert led.get(ROW).data["same"]["heads"] == ["4" * 40]
    assert led.get(ROW).data["same"]["drawn"]["heads"] == [A, B, *(sha for sha, _ in moves)]
    drawing(repo, "v2", "moved", "g2")                            # one line of the screen moved
    repo.push("5" * 40, minutes=41)
    board.say(42, "go")
    run(pol, led, board, repo, forge, 45)
    check = judged(pol, led, forge)
    assert (check.conclusion, check.why) == ("pending", "look")
    look(led, 46)
    run(pol, led, board, repo, forge, 47)
    assert judged(pol, led, forge).conclusion == "success"
    look(led, 48, "changes")
    drawing(repo, "v2", "moved", "g3")                            # a `changes` holds across a move outside them
    repo.push("6" * 40, minutes=49)
    board.say(50, "go")
    run(pol, led, board, repo, forge, 55)
    assert (judged(pol, led, forge).conclusion, judged(pol, led, forge).why) == ("pending", "look")


@pytest.mark.parametrize("paths", [DRAWS_NOTHING, [*DRAWS_NOTHING, "ui/src/screens/overview.tsx"]])
def test_stk_4724_without_look_paths_every_visual_change_waits_for_its_look_as_before(tmp_path, paths):
    """With no `look_paths`, the look is of the whole change: an `ok` carries over a head that adds and removes the
    same lines in all of it, and a move in any file asks for a new look (STK-6081 keeps that)."""
    pol, board, led = looking(tmp_path, None), wide_visual_board(), SQLiteLedger()
    assert pol.look_paths is None
    repo, forge = connect()
    listed(repo, {p: "1" for p in paths})
    run(pol, led, board, repo, forge, 10)
    board.say(11, "go")
    run(pol, led, board, repo, forge, 15)
    check = judged(pol, led, forge)
    assert (check.conclusion, check.why) == ("pending", "look")
    assert "look_paths" not in check.summary
    look(led, 16)
    run(pol, led, board, repo, forge, 20)
    assert judged(pol, led, forge).conclusion == "success" and "drawn" not in led.get(ROW).data["same"]
    listed(repo, {**{p: "1" for p in paths}, "docs/rules/paths.md": "2"})     # a docs line moved, nothing drawn
    repo.push(B, minutes=21)
    board.say(22, "go")
    run(pol, led, board, repo, forge, 25)
    assert (judged(pol, led, forge).conclusion, judged(pol, led, forge).why) == ("pending", "look")


def test_stk_4724_a_repositorys_look_path_holds_in_it_alone_and_a_bare_one_in_every_one(tmp_path):
    """`look_paths` is read as `go_paths` is (core.policy `holds`): `wx/web:src/*` holds `src/` in wx/web alone, by
    its short name too, `ui/*` in every repository, and a change with no repository known or no paths known waits, the
    stricter reading."""
    pol = looking(tmp_path)
    assert pol.looked(["src/a.ts", "ui/b.tsx", "README.md"], "wx/web") == ["src/a.ts", "ui/b.tsx"]
    assert pol.looked(["src/a.ts", "ui/b.tsx", "README.md"], "web") == ["src/a.ts", "ui/b.tsx"]
    assert pol.looked(["src/a.ts", "ui/b.tsx", "README.md"], "wx/api") == ["ui/b.tsx"]
    assert pol.looked(["src/a.ts"], "wx/api") == []
    assert pol.looked(["src/a.ts"], None) == ["src/a.ts"]
    assert gate.drawn(pol, ["src/a.ts"], "wx/web") and not gate.drawn(pol, ["src/a.ts"], "wx/api")
    assert gate.drawn(pol, [], "wx/api") and gate.drawn(pol, None, "wx/api")
    unset = policy.load(PACK)
    assert unset.look_paths is None and unset.looked(["src/a.ts"], "wx/api") is None
    assert gate.drawn(unset, ["src/a.ts"], "wx/api")


def test_stk_4724_the_schema_holds_look_paths_the_packs_file_loads_and_the_page_lists_it(tmp_path):
    """The key is in sensitive.yml's schema, read as `free_paths` is; the default pack's file loads with it commented
    out and with its example lines on; a value that is no list of path patterns is refused by name; and the page's
    registry and the Company screen's settings (Settings > Files draws it through the schema) name it."""
    from mandately.cli import company, page
    from mandately.core import schema
    node = schema.schema("sensitive.yml")["properties"]["look_paths"]
    assert node["items"] == schema.schema("sensitive.yml")["properties"]["free_paths"]["items"]
    assert node["title"] and node["description"]
    d = tmp_path / ".mandately"
    shutil.copytree(PACK, d)
    f = d / "sensitive.yml"
    assert policy.load(d).look_paths is None
    text = f.read_text()
    on = text.replace('# look_paths:\n#   - "ui/*"\n#   - "web:src/*"\n', 'look_paths:\n  - "ui/*"\n  - "web:src/*"\n')
    assert on != text
    f.write_text(on)
    assert policy.load(d).look_paths == ["ui/*", "web:src/*"]
    f.write_text(text + 'look_paths: "ui/*"\n')
    with pytest.raises(policy.PolicyError) as e:
        policy.load(d)
    assert "`look_paths` is a list of path patterns" in e.value.args[0]
    assert page.OWN_DEFAULTS[("sensitive.yml", "look_paths")] == "core/policy.py load"
    assert (("look_paths",), False) in company.held("sensitive.yml")


# --- STK-4843: the workflow check clears a workflow change that adds no secret, trigger or permission ---------------
STEP = ("@@ -20,6 +20,8 @@ jobs:\n   test:\n     runs-on: ubuntu-latest\n     steps:\n       - uses: actions/checkout@v4\n"
        "+      - name: Lint\n+        run: ruff check .\n       - run: pytest -q\n")


def workflow(repo, patch: str | None, status: str = "modified", sha: str = A) -> None:
    """The open change's one file, `.github/workflows/ci.yml`, with this diff, at head `sha`."""
    repo.push(sha, [".github/workflows/ci.yml"])
    repo.fake.routes["/repos/wx/api/pulls/21/files"] = lambda q: [
        {"filename": ".github/workflows/ci.yml", "status": status, "additions": 2,
         **({"patch": patch} if patch is not None else {})}]


def test_a_workflow_change_that_adds_a_step_needs_no_owners_go_and_the_check_names_what_it_read(held):
    """STK-4812: STK-4786's passed change waited on a person for a workflow edit. A diff that adds no secret, no
    trigger and no permission is cleared: it goes on to its class's word, and the summary says what was checked. Its
    consent still binds it: outside the scope, it fails until a person widens it."""
    board, led = Board(), SQLiteLedger()
    repo, forge = connect()
    workflow(repo, STEP)
    run(held, led, board, repo, forge, 10)
    assert repo.statuses()[-1][1] == "failure"                   # outside WX-21's `scope: wx/api:src/*`
    board.say(11, "## Consent\nscope: wx/api:.github/workflows/*")
    run(held, led, board, repo, forge, 12)
    assert repo.statuses()[-1] == (A, "pending", "Waits for a go from ann or bea.")
    check = judged(held, led, forge)
    assert check.summary.splitlines()[-1] == (
        "The workflow check read the diff's `secrets`, `on:` and `permissions:` lines: cleared "
        "`.github/workflows/ci.yml` (it changes no secret, trigger or permission).")
    board.say(13, "go")                                          # bea's go would do too: no owner's go is asked
    run(held, led, board, repo, forge, 14)
    assert repo.statuses()[-1][:2] == (A, "success")


@pytest.mark.parametrize("patch, why", [
    ("@@ -30,3 +30,4 @@\n   deploy:\n     uses: ./.github/workflows/deploy.yml\n+    secrets: inherit\n",
     "a secret (`secrets`)"),
    ("@@ -1,4 +1,5 @@\n name: ci\n on:\n   push:\n+  pull_request_target:\n jobs:\n", "a trigger (`on:`)"),
    ("@@ -9,3 +9,4 @@\n+    workflow_dispatch:\n", "a trigger (`workflow_dispatch:`)"),
    ("@@ -3,3 +3,5 @@\n name: ci\n+permissions:\n+  contents: write\n jobs:\n", "a permission (`permissions:`)"),
    ("@@ -12,3 +12,4 @@\n   build:\n+    permissions: write-all\n     runs-on: x\n", "a permission (`permissions:`)"),
    ("@@ -40,3 +40,4 @@\n+      id-token: write\n", "a permission (`id-token: write`)"),
    # the Conductor's review of dc57474d (5, 6): each of these was cleared
    ("@@ -10,3 +10,4 @@\n       - main\n+      - '**'\n", "a trigger's list item, under a key the diff does not show"),
    ("@@ -1,6 +1,4 @@\n name: ci\n-permissions:\n-  contents: read\n on: push\n", "a permission (`permissions:`)"),
    ("@@ -3,5 +3,3 @@\n   pull_request_target:\n-    branches:\n-      - main\n jobs:\n", "a trigger (`branches:`)"),
    ("@@ -20,3 +20,4 @@\n     runs-on: ubuntu-latest\n+      contents: write # why\n", "a permission (`contents: write`)"),
    ("@@ -1 +1 @@\n-{on: push, jobs: {}}\n+{on: pull_request_target, permissions: write-all, jobs: {}}\n",
     "a trigger (`on:`), a permission (`permissions:`)"),
    ("@@ -5,3 +5,4 @@\n+  project_card:\n", "a trigger (`project_card:`)"),
    ("@@ -5,3 +5,4 @@\n+  image_version:\n", "a trigger (`image_version:`)"),
])
def test_a_workflow_diff_that_adds_a_secret_trigger_or_permission_keeps_the_owners_go(held, patch, why):
    board, led = Board(), SQLiteLedger()
    repo, forge = connect()
    workflow(repo, patch)
    board.say(1, "## Consent\nscope: wx/api:.github/workflows/*")
    run(held, led, board, repo, forge, 10)
    check = judged(held, led, forge)
    assert (check.conclusion, check.summary.splitlines()[0]) == ("pending", OWNER_WAITS)
    assert check.summary.splitlines()[-1] == (
        "The workflow check read the diff's `secrets`, `on:` and `permissions:` lines: left to the owner's go "
        f"`.github/workflows/ci.yml` (it changes {why}).")


def test_a_workflow_whose_diff_is_not_given_keeps_the_owners_go_and_a_removed_one_is_cleared(held):
    board, led = Board(), SQLiteLedger()
    repo, forge = connect()
    workflow(repo, None)
    board.say(1, "## Consent\nscope: wx/api:.github/workflows/*")
    run(held, led, board, repo, forge, 10)
    check = judged(held, led, forge)
    assert check.summary.splitlines()[0] == OWNER_WAITS and "(its diff could not be read)" in check.summary
    workflow(repo, "@@ -1,2 +0,0 @@\n-name: ci\n-on: push\n", status="removed", sha=B)
    check = judged(held, led, forge)
    assert check.summary.splitlines()[0] == "Waits for a `go` from ann or bea."
    assert "cleared `.github/workflows/ci.yml` (removed, so it adds nothing)" in check.summary


@pytest.mark.parametrize("status", ["added", "renamed", "copied"])
def test_a_workflow_the_change_adds_renames_or_copies_keeps_the_owners_go_whatever_its_diff(held, status):
    """The Conductor's review of dc57474d (5a, 5b): a file renamed or copied into the folder was read only from its
    edited lines, and an added one from its own, so a new `pull_request_target` workflow could pass. All of it is new."""
    board, led = Board(), SQLiteLedger()
    repo, forge = connect()
    workflow(repo, STEP, status=status)
    board.say(1, "## Consent\nscope: wx/api:.github/workflows/*")
    run(held, led, board, repo, forge, 10)
    check = judged(held, led, forge)
    assert (check.conclusion, check.summary.splitlines()[0]) == ("pending", OWNER_WAITS)
    assert check.summary.splitlines()[-1].endswith(f"left to the owner's go `.github/workflows/ci.yml` ({status}, so "
                                                   "all of it is new).")


def test_the_workflow_check_reads_each_added_line_by_the_keys_above_it():
    from mandately.core import workflows
    assert workflows.added(STEP) == []
    assert workflows.added("@@ -1 +1 @@\n-on: push\n+on: [push, pull_request]\n") == ["a trigger (`on:`)"]
    assert workflows.added("@@ -5,2 +5,2 @@\n on:\n   schedule:\n-    - cron: '0 * * * *'\n") == [
        "a trigger (`on:`)"]                                                            # a removed trigger too
    assert workflows.added("@@ -5,2 +5,3 @@\n+    - cron: '0 3 * * *'\n") == ["a trigger (`cron:`)"]   # key not shown
    assert workflows.added("@@ -5,2 +5,3 @@\n jobs:\n   t:\n+    timeout-minutes: 10\n") == []
    assert workflows.added("@@ -5 +5 @@\n+          uses: x/y@v1 # secrets stay out\n") == []      # a comment
    assert workflows.added("@@ -5 +5 @@\n+          with: {token: '${{ secrets.T }}'}\n") == ["a secret (`secrets`)"]
    assert workflows.added("@@ -5 +5 @@\n-      - run: echo a\n+      - run: echo b\n") == []      # a step's line
    assert workflows.added("@@ -20,4 +20,5 @@\n     needs:\n       - a\n+      - b\n") == []    # its key shown
    assert [r.path for r in workflows.check([], ["src/a.py", ".github/workflows/a.yaml"])] == [
        ".github/workflows/a.yaml"]
    assert workflows.is_workflow("api/.github/workflows/ci.yml") and not workflows.is_workflow(".github/CODEOWNERS")
