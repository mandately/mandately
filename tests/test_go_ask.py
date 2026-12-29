"""The merge check's go ask (STK-3326, its go-ask part), ported from the control plane's gate:

1. One ask issue for a change and its word. A later ask for the same change and word, on a new diff, is asked on that
   same issue: moved back out of done when it was closed, given to the one person again, with one more comment that
   says it is asked again and why (cp/asks.py:203-247 `open_child`, its reopen at :221-222 and :242-243;
   gate/gatekeeper.py:447-472 `ask_target`, :419-420 "Asked again: no `go` carries to this new head"). The ledger keeps
   each asking as its own row, each pointing at that one issue. Its question opens with that line and the new head, so
   it is never the question a person answered at an earlier head, and core.health `_asked_again` passes it by
   (STK-5112: STK-6009's `go` was asked at three heads and the third read as asked again). A commit that only brings the change up to date asks
   nothing (classes.yml `update_keeps`, mandately#267 and #275): the operating team's #1534 had eight heads of one
   change, asked once on main; its #1565 had four heads of two changes, asked twice.
2. The ask names the change's latest commit, links its diff (the forge's `files_url`) and says who passed it there, from
   the ledger (gate/gatekeeper.py:416 "at head `ae51fce1`", :435 "review it at <PR>/files", :440 `steward_quote`).
3. A change that names no issue is asked on an ask issue under the control issue, assigned to the one person (the
   operating team's #1563 waited from 14:11Z on 2026-11-14 with its ask in GitHub's check alone). Each word the ask
   offers, `go` or `hold`, said there is that word on that pull request, by the same rights as anywhere, and nothing
   else: no other change, no lever, no other ask under the control issue. The control
   plane had no such ask: a person's pull request that named no issue failed its check and was told to name one
   (gate/gatekeeper.py:3477-3500 `person_stray`), and a session's passed on CI alone (:223-234 `session_verdict`).
4. After a no or a closed ask issue, the change is asked again on its next new diff only, as the control plane did: a no
   is an answer, never asked again at the same head (:787-811 `reask_due`, :760-769 `declined_at`, STK-2053), and a
   closed ask issue with no go bound leaves the ask waiting (cp/intake.py:1720-1723, STK-1442).

Through `watch.run_once`, with test_merge_check's GitHub fake (recorded-shape responses, no network) and a board that
files, closes and reopens ask issues as the board's own events, read on the next pass."""
from __future__ import annotations

import shutil
from dataclasses import replace
from datetime import timedelta
from pathlib import Path

import pytest

from mandately.adapters import github
from mandately.adapters.base import WritesOff
from mandately.core import asks, control, engine, gate, health, inboxes, ledger, policy, review, watch
from mandately.core.events import Actor, Event
from mandately.core.ledger import SQLiteLedger
from fake_http import AGENTS, T0, Pages, board as multica_board, issue, multica_routes
from test_merge_check import PACK, A, B, REF, Repo, Writing, connect

ANN, BEA, CY = Actor("ann", "Ann"), Actor("bea", "Bea"), Actor("cy", "Cy")
REVIEWER = Actor("multica-agent:a-rev", "Reviewer", "agent")
MANDATELY = Actor("mandately", "Mandately", "bot")
A2, B2 = "d" * 40, "e" * 40         # A and B brought up to date with main: each the same change at a new head
HELD = ".mandately/connections.yml"   # #1534's one file: a path that always needs the owner's go
ASK_MD = {"ledger_kind": "ask"}
DIFF = "https://github.com/wx/api/pull/21/files"
FINDING = "Reads well: the alerts block holds the old numbers."
AGAIN = ("Asked again at `bbbbbbb`: the change has a new commit, and no `go` carries to it. A `go` carries over only an "
         "update that adds and removes the same lines.")
ASKED = "Merging [wx/api#21](https://github.com/wx/api/pull/21) waits for the owner's `go`."


def files(line: str) -> list[dict]:
    """The pull request's one file as GitHub lists it: HELD, adding `line` under `board:`."""
    return [{"filename": HELD, "status": "modified", "additions": 1, "deletions": 0, "sha": f"blob-{line}",
             "patch": f"@@ -1,2 +1,3 @@\n board:\n+  {line}\n   writes: true"}]


FIRST, SECOND, THIRD = (files(f"alerts: {{down_after: {n}}}") for n in (5, 10, 15))


@pytest.fixture
def pol(tmp_path: Path) -> policy.PolicySet:
    """The default pack: ann owns; ann and bea give a go; cy holds nothing; the Reviewer is an agent with its file."""
    d = tmp_path / ".mandately"
    shutil.copytree(PACK, d)
    (d / "people.yml").write_text("owner: [ann]\nroles:\n  release: [ann]\n  go: [ann, bea]\n  ship: [ann]\n"
                                  "agents: [Reviewer]\naliases:\n  multica-agent:a-rev: Reviewer\n")
    (d / "agents").mkdir()
    (d / "agents" / "reviewer.md").write_text("---\nname: Reviewer\nrole: Reviews each change.\n---\nReview it.\n")
    return policy.load(d)


class Board(Writing):
    """WX-21 (class C, test_merge_check's), with each ask issue Mandately files, closes or reopens written as the
    board's own events at the pass's time (`now`), so the next pass reads them as it would a real board's."""
    capabilities = Writing.capabilities | frozenset({"inbox", "issues"})

    def __init__(self, control_issue: str | None = None) -> None:
        super().__init__()
        self.now = T0
        self.filed: list[dict] = []
        self.reopened: list[tuple[str, str, str | None]] = []
        self.closed: list[str] = []
        if control_issue:
            self.said.append(Event("board", "issue.created", T0, control_issue, ANN,
                                   {"status": "todo", "title": control.TITLE, "metadata": dict(control.TAG),
                                    "labels": []}, id="ctrl:created"))
        self.said.append(Event("board", "issue.comment", T0 + timedelta(minutes=1), "WX-21", ANN,
                               {"text": "## Consent\nscope: wx/api:.mandately/*"}, id="b:consent"))

    def _event(self, kind: str, ref: str, n: int, **data) -> None:
        self.said.append(Event("board", kind, self.now, ref, MANDATELY, data, id=f"{ref}:{kind}:{n}"))

    def file_issue(self, title, description, project=None, assignee=None, metadata=None, parent=None, status=None):
        key = f"WX-{30 + len(self.filed)}"
        self.filed.append({"key": key, "title": title, "description": description, "assignee": assignee,
                           "metadata": dict(metadata or {}), "parent": parent, "status": status})
        self._event("issue.created", key, 0, title=title, status=status or "todo", metadata=dict(metadata or {}),
                    labels=[], parent=parent, assignee=assignee, assignee_type="person")
        return key

    def reopen(self, ref, person, status=None):
        self.reopened.append((ref, person, status))
        n = len(self.reopened)
        self._event("issue.status", ref, n, **{"from": "done", "to": status or "todo"})
        self._event("issue.assigned", ref, n, assignee=person, assignee_type="person")
        return True

    def close_issue(self, ref, status=None):
        self.closed.append(ref)
        self._event("issue.status", ref, 100 + len(self.closed), **{"from": "todo", "to": "done"})
        return True

    def unassign(self, ref, person, own=True):
        return False

    def unsubscribe(self, ref, person):
        return False

    def on(self, minutes: float, ref: str, text: str, who: Actor = ANN) -> None:
        """A comment by `who` on `ref` (an ask issue) at `minutes`."""
        self.said.append(Event("board", "issue.comment", T0 + timedelta(minutes=minutes), ref, who, {"text": text},
                               id=f"b:{ref}:{minutes}"))

    def shut(self, minutes: float, ref: str, who: Actor = ANN) -> None:
        """`who` closes `ref` on the board at `minutes`, with no word."""
        self.said.append(Event("board", "issue.status", T0 + timedelta(minutes=minutes), ref, who,
                               {"from": "todo", "to": "done"}, id=f"b:{ref}:shut:{minutes}"))

    def comments(self, ref: str) -> list[str]:
        return [text for r, text, _ in self.posted if r == ref]


DEPUTY = Actor("multica-agent:a-dep", "Ann's deputy", "agent")
STATUSES = {"statuses": [{"key": "backlog", "name": "Backlog", "category": "backlog"},
                         {"key": "todo", "name": "Todo", "category": "todo"},
                         {"key": "done", "name": "Done", "category": "done"}]}


def alerts(line: str) -> list[dict]:
    """`infra/alerts.yml`, a held path inside Ann's standing consent, as GitHub lists it with `line` added."""
    return [{"filename": "infra/alerts.yml", "status": "modified", "additions": 1, "deletions": 0,
             "sha": f"blob-{line}", "patch": f"@@ -1,2 +1,3 @@\n alerts:\n+  {line}\n   on: true"}]


def deputy_pol(root: Path) -> policy.PolicySet:
    """The default pack: ann owns, and her deputy, an agent on the board, stands for her inside `wx/api:src/*` and
    `wx/api:infra/*`."""
    d = root / ".mandately"
    shutil.copytree(PACK, d)
    (d / "people.yml").write_text(
        "owner: [ann]\nroles:\n  release: [ann]\n  go: [ann, bea]\n  ship: [ann]\nagents: [Reviewer]\n"
        "aliases:\n  multica-agent:a-rev: Reviewer\n"
        "consent:\n  ann:\n    - \"scope: wx/api:src/*\"\n    - \"scope: wx/api:infra/*\"\n    - \"keys: none\"\n"
        "deputy:\n  ann: {board: multica-agent:a-dep, zone: deputies, seat: ann-deputy}\n")
    (d / "agents").mkdir()
    (d / "agents" / "reviewer.md").write_text("---\nname: Reviewer\nrole: Reviews each change.\n---\nReview it.\n")
    return policy.load(d)


class Deputies(Board):
    """The board with Ann's deputy on it, an agent, WX-21's consent `wx/api:infra/*`, and its `reopen` and `wake` the
    Multica adapter's own, on its recorded-shape fake: the ask issue WX-30 as the board holds it once the first ask is
    answered, done and nobody's."""
    capabilities = Board.capabilities | frozenset({"runs"})

    def __init__(self) -> None:
        super().__init__()
        self.said[-1] = Event("board", "issue.comment", T0 + timedelta(minutes=1), "WX-21", ANN,
                              {"text": "## Consent\nscope: wx/api:infra/*\nkeys: none"}, id="b:consent")
        routes = {**multica_routes(), "/api/issue-statuses": STATUSES,
                  "/api/agents": [*AGENTS, {"id": "a-dep", "name": "Ann's deputy"}],
                  "/api/issues/WX-30": {**issue("WX-30", 50, status="done"), "assignee_type": None,
                                        "assignee_id": None}}
        self.multica, self.fake = multica_board(routes, writes=True)
        self.woken: list[tuple[str, str, str]] = []

    def people(self) -> list[Actor]:
        return [*super().people(), DEPUTY]

    def file_issue(self, title, description, project=None, assignee=None, metadata=None, parent=None, status=None):
        key = super().file_issue(title, description, project, assignee, metadata, parent, status)
        if assignee == DEPUTY.id:
            self.said[-1] = Event("board", "issue.created", self.said[-1].at, key, self.said[-1].actor,
                                  {**self.said[-1].data, "assignee_type": "agent"}, id=self.said[-1].id)
        return key

    def reopen(self, ref, person, status=None):
        self.multica.reopen(ref, person, status)
        return super().reopen(ref, person, status)

    def wake(self, ref, agent, text):
        self.woken.append((ref, agent, text))
        return self.multica.wake(ref, agent, text)

    def runs_since(self, ref, since):
        return []


def head(repo: Repo, sha: str, listed: list[dict]) -> None:
    """A push of `sha` with `listed`, GitHub's list of the pull request's files at that head."""
    repo.push(sha, [f["filename"] for f in listed])
    repo.fake.routes["/repos/wx/api/pulls/21/files"] = lambda q: listed


def a_pass(pol, led, board, repo, forge, minutes: float, **kw) -> watch.PassResult:
    """A pass at `minutes`, with the board's asks on and its other writes off unless `writes` says otherwise."""
    repo.now = board.now = T0 + timedelta(minutes=minutes)
    return watch.run_once(pol, led, board, forge, start=T0 - timedelta(minutes=5), now=repo.now,
                          writes=kw.pop("writes", policy.Writes(asks=True)), **kw)


def rows(led, change: str = REF) -> list:
    return sorted((r for r in led.rows(kind="ask") if r.data.get("change") == change), key=lambda r: r.opened)


# --- 1. one ask issue for a change and its word -----------------------------------------------------------------------
def test_stk_1534_a_change_brought_up_to_date_seven_times_is_asked_once(pol):
    """The operating team's #1534, 2026-11-13: 7f92d15 (the Lander's), then seven merges of main (4c9fdd9 to
    495d7f1), every head the one change to `.mandately/connections.yml` (fingerprint 3ca827037dda8cac, read from
    GitHub's compare at each head). Before mandately#267 it was asked eight times (STK-3425, 3433, 3444, 3450, 3453,
    3466, 3475, 3480); main asks once, and the owner's one `go` carries to every update. Green on main too: the check
    that update_keeps holds on the real sequence."""
    board, led = Board(), SQLiteLedger()
    repo, forge = connect()
    head(repo, A, FIRST)
    a_pass(pol, led, board, repo, forge, 10)
    board.on(11, "WX-30", "go")
    a_pass(pol, led, board, repo, forge, 12)
    for n, sha in enumerate(["1" * 40, "2" * 40, "3" * 40, "4" * 40, "5" * 40, "6" * 40, "7" * 40], 13):
        head(repo, sha, FIRST)                                   # each a merge of main: the same change
        a_pass(pol, led, board, repo, forge, n)
    assert repo.statuses()[-1][:2] == ("7" * 40, "success")
    assert [r.state for r in rows(led)] == ["answered"] and len(board.filed) == 1
    assert len(board.comments("WX-30")) == 1


def test_stk_1565_a_new_diff_is_asked_again_on_the_same_ask_issue_reopened_and_an_update_asks_nothing(pol, tmp_path):
    """The operating team's #1565, 2026-11-14: 4f83d70, 5a49f42 (the same change), 031d134 (a new test file: a new
    change), 3685cc6 (the same as 031d134): asked at 15:44Z (STK-3532) and at 15:56Z (STK-3535), on two issues.
    Here: one issue, asked again on it, reopened once it was closed, assigned to the owner again, one comment for each
    asking; and where the first asking went to the owner's deputy, an agent, reopened for the deputy through the Multica
    adapter's own `reopen` (STK-6238)."""
    board, led = Board(), SQLiteLedger()
    repo, forge = connect()
    head(repo, A, FIRST)
    r = a_pass(pol, led, board, repo, forge, 10)
    (child,) = board.filed
    assert (r.posted, child["key"], child["parent"], child["assignee"]) == (1, "WX-30", "WX-21", "ann")
    assert child["title"] == "WX-21 ask: Merging wx/api#21 waits for the owner's `go`."
    (first,) = board.comments("WX-30")
    assert "Asked again" not in first

    board.on(11, "WX-30", "go")
    a_pass(pol, led, board, repo, forge, 12)
    assert repo.statuses()[-1][:2] == (A, "success")
    board.shut(13, "WX-30", MANDATELY)                           # the keeper closes the answered ask's issue

    head(repo, A2, FIRST)                                        # an update: the same change, nothing asked
    assert a_pass(pol, led, board, repo, forge, 14).posted == 0
    assert repo.statuses()[-1][:2] == (A2, "success") and board.reopened == []

    head(repo, B, SECOND)                                        # a new diff: asked again, on WX-30
    r = a_pass(pol, led, board, repo, forge, 16)
    assert (r.posted, len(board.filed), board.reopened) == (1, 1, [("WX-30", "ann", None)])
    once, again = board.comments("WX-30")
    assert again.splitlines()[0] == f"ASK (go): {AGAIN} {ASKED}" and again.count("Asked again") == 1
    old, new = rows(led)
    assert (old.state, new.state) == ("answered", "open")
    assert (new.data["child"], new.refs) == ("WX-30", ["board:WX-21", "board:WX-30"])
    assert new.data["shape"]["what"] != old.data["shape"]["what"] and health._asked_again(led) is None

    head(repo, B2, SECOND)                                       # an update of the new diff: nothing more
    assert a_pass(pol, led, board, repo, forge, 17).posted == 0
    board.on(18, "WX-30", "go")
    a_pass(pol, led, board, repo, forge, 19)
    assert repo.statuses()[-1][:2] == (B2, "success")
    assert [(r.state, r.data.get("word")) for r in rows(led)] == [("answered", "go"), ("answered", "go")]
    assert len(board.filed) == 1 and len(board.comments("WX-30")) == 2

    head(repo, "f" * 40, THIRD)                                  # STK-6009's third head, asked after the second's go
    assert a_pass(pol, led, board, repo, forge, 20).posted == 1 and health._asked_again(led) is None
    asks.moot(rows(led)[-1], f"{REF} no longer waits for this.", T0 + timedelta(minutes=21), "another-ask", led)
    a_pass(pol, led, board, repo, forge, 22)                     # moved by another ask: asked again at the same head
    whats = [r.data["shape"]["what"] for r in rows(led)]
    assert [r.state for r in rows(led)] == ["answered", "answered", "moved", "open"] and len(set(whats)) == 4
    assert whats[3] == ("Asked again at `fffffff`: another ask about this change closed, and it still waits for a "
                        "`go`. Merging wx/api#21 waits for the owner's `go`.")
    assert health._asked_again(led) is None
    a_pass(pol, led, board, repo, forge, 23)                     # nothing new: not asked again (`check.once`)
    assert len(rows(led)) == 4 and len(board.comments("WX-30")) == 4
    same = rows(led)[1]                                          # truly asked again, the question answered at B:
    led.put(replace(same, id=f"{same.id}:same", state="open", opened=T0 + timedelta(minutes=24), closed=None))
    assert health._asked_again(led).data["items"] == [{"row": "board:WX-21", "word": "owner", "reply": "go",
                                                       "by": "ann", "at": same.closed.isoformat()}]

    # STK-6238, 28 December 2026: the first asking went to the owner's deputy, an agent, and the board's `reopen` found
    # a member alone, so each new head's go ask stayed unposted and nobody was asked for 2 h 18 min (STK-5570).
    pol, board, led = deputy_pol(tmp_path / "deputy"), Deputies(), SQLiteLedger()
    repo, forge = connect()
    head(repo, A, alerts("down_after: 5"))
    a_pass(pol, led, board, repo, forge, 10)
    assert [(c["key"], c["assignee"]) for c in board.filed] == [("WX-30", DEPUTY.id)]
    board.on(11, "WX-30", "go")
    a_pass(pol, led, board, repo, forge, 12)
    assert repo.statuses()[-1][:2] == (A, "success")
    board.shut(13, "WX-30", MANDATELY)
    head(repo, B, alerts("down_after: 10"))                     # a new diff: the deputy is asked again, on WX-30
    r = a_pass(pol, led, board, repo, forge, 16)
    assert (r.posted, r.unposted, len(board.filed), board.reopened) == (1, [], 1, [("WX-30", DEPUTY.id, None)])
    assert [body for m, p, _, body in board.fake.sent if m == "PUT"] == [
        {"status": "todo", "assignee_type": "agent", "assignee_id": "a-dep"}]
    first, again = board.woken                                   # each asking's one comment wakes the deputy
    assert [w[:2] for w in board.woken] == [("WX-30", DEPUTY.id)] * 2
    assert "Asked again" not in first[2] and "Asked again at `bbbbbbb`" in again[2]
    posts = [body for m, p, _, body in board.fake.sent if m == "POST" and p == "/api/issues/WX-30/comments"]
    assert len(posts) == 2 and posts[-1]["content"].startswith("[@Ann's deputy](mention://agent/a-dep)")
    old, new = rows(led)
    assert (old.state, new.state, new.data["child"], new.data["deputy"]) == ("answered", "open", "WX-30", DEPUTY.id)
    sent = len(board.fake.sent)                                  # an actor the board does not know: refused, unwritten
    with pytest.raises(ValueError, match="multica-agent:a-gone is not a member or an agent"):
        board.multica.reopen("WX-30", "multica-agent:a-gone")
    assert len(board.fake.sent) == sent


def test_the_keeper_leaves_open_the_ask_issue_asked_on_again_in_the_same_pass(pol):
    """The pass that reads the owner's go also asks again on a new diff (pushed in between): the answered ask's issue
    is the one the new ask reopened, so the Inbox keeper (core.inboxes) neither closes it nor takes the owner off it."""
    board, led = Board(), SQLiteLedger()
    repo, forge = connect()
    keep = inboxes.Keep({}, lambda person: {})
    head(repo, A, FIRST)
    a_pass(pol, led, board, repo, forge, 10, writes=None, inbox=keep)
    board.on(11, "WX-30", "go")
    head(repo, B, SECOND)
    a_pass(pol, led, board, repo, forge, 12, writes=None, inbox=keep)
    old, new = rows(led)
    assert (old.state, new.state, new.data["child"]) == ("answered", "open", "WX-30")
    assert board.closed == [] and len(board.comments("WX-30")) == 2


# --- 2. the head, the diff and who passed it --------------------------------------------------------------------------
def test_the_ask_names_the_head_links_the_diff_and_says_who_passed_it(pol):
    """The control plane's go ask named the head, linked `<PR>/files` and quoted the verdict that let it come this far
    (STK-2709). Here the Reviewer's pass at the head, with the first line of its findings, and over an update the head
    that holds the same change; at a new diff with no review yet, that too."""
    board, led = Board(), SQLiteLedger()
    repo, forge = connect()
    board.said.append(Event("board", "issue.comment", T0 + timedelta(minutes=5), "WX-21", REVIEWER,
                            {"text": review.text(review.PASS, A, [FINDING])},
                            id="b:review"))
    head(repo, A, FIRST)
    a_pass(pol, led, board, repo, forge, 10)
    (text,) = board.comments("WX-30")
    lines = text.splitlines()
    assert lines[1].startswith("1 path(s) always need the owner's go: .mandately/connections.yml.")
    assert lines[2] == f"Its latest commit is `aaaaaaa`. Read the diff at {DIFF}."
    assert lines[3] == f'Reviewer passed it at aaaaaaa: "{FINDING}"'
    assert len(text.split("\n\nDetails: ", 1)[0].split()) <= asks.ASK_WORDS
    check = judged(pol, led, forge)                              # the check's own text carries the same
    assert f"Read the diff at {DIFF}." in check.summary

    head(repo, A2, FIRST)                                        # an update: the pass carries, and the check says so
    a_pass(pol, led, board, repo, forge, 12)
    assert "Reviewer passed it at aaaaaaa, and ddddddd holds the same change, brought up to date: " in \
        judged(pol, led, forge).summary

    head(repo, B, SECOND)                                        # a new diff nobody reviewed yet
    a_pass(pol, led, board, repo, forge, 14)
    again = board.comments("WX-30")[-1].splitlines()
    assert again[2] == f"Its latest commit is `bbbbbbb`. Read the diff at {DIFF}."
    assert again[3] == "No review passed it at bbbbbbb yet."


def judged(pol, led, forge):
    c, = forge.open_changes()
    return gate.merge_check(c["ref"], list(c["paths"]), pol, led, c.get("issue"), c.get("author"),
                            c.get("issue_from") or "title", c["sha"], files=c["files"],
                            diff=watch._files_url(forge, c["ref"]))


def test_github_gives_the_files_view_of_its_own_pull_requests_only():
    _, f = connect()
    assert f.files_url("wx/api#12") == "https://github.com/wx/api/pull/12/files"
    assert f.files_url("other/repo#3") is None and f.files_url("wx/api") is None
    ghe = github.GitHubForge(repos=["wx/api"], token="ghp_x", transport=Repo(), api="https://git.corp.example/api/v3")
    assert ghe.files_url("wx/api#12") == "https://git.corp.example/wx/api/pull/12/files"


# --- 3. a change that names no issue ----------------------------------------------------------------------------------
class TwoPrs(Repo):
    """wx/api with #21 and #22 open, neither naming an issue: #1563's shape (a session's change to
    `.github/workflows/ci.yml`, title "CI: the browser suite reports under one name ...", branch
    session/web-check-name)."""

    def __init__(self) -> None:
        super().__init__()
        listed = [{"filename": ".github/workflows/ci.yml", "status": "modified", "additions": 1, "sha": "blob-ci",
                   "patch": "@@ -1 +1,2 @@\n name: ci\n+permissions: {checks: write}"}]   # held: the workflow check
        #                                                                     (STK-4843) clears no added permission
        self.fake.routes.update({
            "/repos/wx/api/pulls": lambda q: Pages([self.pr(), self.pr22()] if self.open else [self.pr22()]),
            "/repos/wx/api/pulls/21/files": lambda q: listed, "/repos/wx/api/pulls/22/files": lambda q: listed,
            "/repos/wx/api/pulls/22/commits": [{"commit": {"message": "CI"}}], "/repos/wx/api/pulls/22/reviews": []})
        self.paths = [".github/workflows/ci.yml"]

    def pr(self) -> dict:
        return {**super().pr(), "title": "CI: the browser suite reports under one name",
                "head": {"ref": "session/web-check-name", "sha": self.head, "repo": {"id": 101}}}

    def pr22(self) -> dict:
        return {**super().pr(), "number": 22, "title": "CI names",
                "head": {"ref": "ci-names", "sha": "f" * 40, "repo": {"id": 101}}}


def unnamed(pol):
    board, led = Board(control_issue="WX-1"), SQLiteLedger()
    repo = TwoPrs()
    forge = github.GitHubForge(repos=["wx/api"], token="ghp_x", transport=repo, issue_prefix="WX", writes=True,
                               clock=lambda: repo.now)
    forge.http.sleep = lambda s: None
    led.set_mark(control.MARK, "WX-1")
    return board, led, repo, forge


def test_stk_1563_a_change_that_names_no_issue_is_asked_under_the_control_issue(pol):
    board, led, repo, forge = unnamed(pol)
    a_pass(pol, led, board, repo, forge, 10, control_issue="WX-1")
    assert [f["title"] for f in board.filed] == ["WX-1 ask: Merging wx/api#21 waits for the owner's `go`.",
                                                 "WX-1 ask: Merging wx/api#22 waits for the owner's `go`."]
    assert {(f["parent"], f["assignee"]) for f in board.filed} == {("WX-1", "ann")}
    first, second = rows(led), rows(led, "wx/api#22")
    assert (first[0].refs, second[0].refs) == (["board:WX-1", "board:WX-30"], ["board:WX-1", "board:WX-31"])
    check = judged_unnamed(pol, led, forge)
    assert check.summary.splitlines()[1] == ("This change names no issue, so the owner's `go` is asked on an ask issue "
                                             "under WX-1, the control issue. It counts there or on this pull request. "
                                             "Start its title with the issue's key, and the owner's `go` on the issue "
                                             "counts too.")


def judged_unnamed(pol, led, forge, number: int = 21):
    c = next(c for c in forge.open_changes() if c["number"] == number)
    return gate.merge_check(c["ref"], list(c["paths"]), pol, led, c.get("issue"), c.get("author"),
                            c.get("issue_from") or "title", c["sha"], files=c["files"])


def test_stk_1563_the_owners_go_on_its_ask_issue_merges_that_change_alone_and_no_right_does_nothing(pol):
    board, led, repo, forge = unnamed(pol)
    ship = asks.Ask(ref="WX-1", needs="ship", who=["ann"], what="Merged work waits for a `ship`: WX-9.", why="",
                    options=[("ship all", "it deploys"), ("hold", "it waits")], recommended="ship all",
                    if_no_answer="it waits.")
    asks.opened(ship, Event("board", "issue.comment", T0, "WX-1", MANDATELY, {}, id="departure"), "classes.C.ship@x",
                "c-ship", T0, led)                               # the departure's ship ask on the control issue
    a_pass(pol, led, board, repo, forge, 10, control_issue="WX-1")
    board.on(11, "WX-30", "go", CY)                              # no right at all: refused
    board.on(12, "WX-30", "go", BEA)                             # a `go`, but not the owner's
    a_pass(pol, led, board, repo, forge, 13, control_issue="WX-1")
    assert {s[1] for s in repo.statuses()} == {"pending"}
    assert [r.state for r in rows(led)] == ["open"]

    board.on(14, "WX-30", "go")                                  # the owner's go on #21's ask issue
    a_pass(pol, led, board, repo, forge, 15, control_issue="WX-1")
    assert judged_unnamed(pol, led, forge).conclusion == "success"
    assert judged_unnamed(pol, led, forge, 22).conclusion == "pending"
    assert [(r.state, r.data.get("word")) for r in rows(led)] == [("answered", "go")]
    assert [r.state for r in rows(led, "wx/api#22")] == ["open"]
    assert led.get(asks.row_id("WX-1", Event("board", "x", T0, "WX-1", MANDATELY, {}, id="departure"))).state == "open"
    assert [t for t in led.transitions("board:WX-1") if t.rule.startswith("command.")] == []


def test_stk_1563_hold_on_its_ask_issue_holds_that_change_alone_and_moves_no_lever(pol):
    """Each word the ask offers, `go` and `hold`, said on its ask issue under the control issue, is for that pull
    request alone: never recorded as the control issue's word, where `hold` is the lever that stops agents getting new
    work (core.control) and either word would answer the departure's ship ask waiting there."""
    board, led, repo, forge = unnamed(pol)
    raised = Event("board", "issue.comment", T0, "WX-1", MANDATELY, {}, id="departure")
    asks.opened(asks.Ask(ref="WX-1", needs="ship", who=["ann"], what="Merged work waits for a `ship`: WX-9.", why="",
                         options=[("ship all", "it deploys"), ("hold", "it waits")], recommended="ship all",
                         if_no_answer="it waits."), raised, "classes.C.ship@x", "c-ship", T0, led)
    a_pass(pol, led, board, repo, forge, 10, control_issue="WX-1")
    board.on(11, "WX-30", "hold")
    a_pass(pol, led, board, repo, forge, 12, control_issue="WX-1")
    held = judged_unnamed(pol, led, forge)
    assert (held.conclusion, held.title) == ("pending", "On hold")
    assert judged_unnamed(pol, led, forge, 22).title == "Waits for the owner's `go`"
    assert [(r.state, r.data.get("word")) for r in rows(led)] == [("held", "hold")]
    assert control.levers("WX-1", led).held is None
    assert [t for t in led.transitions("board:WX-1") if t.rule.startswith(("command.", "control."))] == []
    assert led.get(asks.row_id("WX-1", raised)).state == "open"

    board.on(13, "WX-30", "go")                                  # the go lifts that hold and merges that change
    a_pass(pol, led, board, repo, forge, 14, control_issue="WX-1")
    assert judged_unnamed(pol, led, forge).conclusion == "success"
    assert judged_unnamed(pol, led, forge, 22).conclusion == "pending"
    assert control.levers("WX-1", led).held is None and led.get(asks.row_id("WX-1", raised)).state == "open"


def test_without_a_control_issue_a_change_that_names_no_issue_keeps_its_ask_in_its_check(pol):
    board, led = Board(), SQLiteLedger()
    repo = TwoPrs()
    forge = github.GitHubForge(repos=["wx/api"], token="ghp_x", transport=repo, issue_prefix="WX", writes=True,
                               clock=lambda: repo.now)
    a_pass(pol, led, board, repo, forge, 10)
    assert board.filed == [] and rows(led) == []
    assert "counts only on this pull request" in judged_unnamed(pol, led, forge).summary


# --- 4. after a no, or a closed ask issue -----------------------------------------------------------------------------
@pytest.mark.parametrize("answer", ["not yet", None])
def test_after_a_no_or_a_closed_ask_issue_the_change_is_asked_again_on_its_next_new_diff_only(pol, answer):
    """A no declines the ask (the replies part, cp/intake.py:1567-1577) and a closed ask issue leaves it waiting
    (cp/intake.py:1720-1723); either way nothing asks again at that head, nor at an update of it (gate/gatekeeper.py:804
    `declined_at`, STK-2053), and the next new diff asks again on the same issue."""
    board, led = Board(), SQLiteLedger()
    repo, forge = connect()
    head(repo, A, FIRST)
    a_pass(pol, led, board, repo, forge, 10)
    if answer:
        board.on(11, "WX-30", answer)
    else:
        board.shut(11, "WX-30")
    a_pass(pol, led, board, repo, forge, 12)
    (row,) = rows(led)
    assert (row.state, row.outcome) == (("held", "declined") if answer else ("open", None))
    head(repo, A2, FIRST)
    assert a_pass(pol, led, board, repo, forge, 14).posted == 0 and len(board.comments("WX-30")) == 1

    head(repo, B, SECOND)
    a_pass(pol, led, board, repo, forge, 16)
    assert board.reopened == [("WX-30", "ann", None)] and len(board.filed) == 1
    assert board.comments("WX-30")[-1].splitlines()[0] == f"ASK (go): {AGAIN} {ASKED}"
    assert [r.state for r in rows(led)] == (["held", "open"] if answer else ["moved", "open"])


# --- the board's reopen -----------------------------------------------------------------------------------------------
STATUSES = {"statuses": [{"key": "backlog", "name": "Backlog", "category": "backlog"},
                         {"key": "todo", "name": "Todo", "category": "todo"},
                         {"key": "done", "name": "Done", "category": "done"}]}


def test_multica_reopens_a_closed_ask_issue_into_the_status_given_and_gives_it_to_the_member_in_one_write():
    routes = {**multica_routes(), "/api/issue-statuses": STATUSES,
              "/api/issues/WX-30": {**issue("WX-30", 50, status="done"), "assignee_type": None, "assignee_id": None}}
    b, fake = multica_board(routes, writes=True)
    assert b.reopen("WX-30", "ann@wexby.example", status="backlog") is True
    assert [(m, p, body) for m, p, _, body in fake.sent] == [
        ("PUT", "/api/issues/WX-30", {"status": "backlog", "assignee_type": "member", "assignee_id": "u-ann"})]
    b, fake = multica_board(routes, writes=True)
    assert b.reopen("WX-30", "ann@wexby.example") is True    # no status given: the board's first todo status
    assert fake.sent[0][3]["status"] == "todo"


def test_multica_reopen_writes_only_what_differs_and_refuses_before_any_write():
    open_ = {**issue("WX-30", 50, status="backlog"), "assignee_type": "member", "assignee_id": "u-ann"}
    b, fake = multica_board({**multica_routes(), "/api/issue-statuses": STATUSES, "/api/issues/WX-30": open_},
                            writes=True)
    assert b.reopen("WX-30", "ann@wexby.example", status="backlog") is False and fake.sent == []
    assert b.reopen("WX-30", "dev@wexby.example") is True       # open: its status stays, its person changes
    assert fake.sent[-1][3] == {"assignee_type": "member", "assignee_id": "u-dev"}
    b, fake = multica_board({**multica_routes(), "/api/issue-statuses": STATUSES, "/api/issues/WX-30": open_},
                            writes=True)
    with pytest.raises(ValueError, match="no status `parked`"):
        b.reopen("WX-30", "ann@wexby.example", status="parked")
    with pytest.raises(ValueError, match="nobody@wexby.example is not a member"):
        b.reopen("WX-30", "nobody@wexby.example")
    assert fake.sent == []
    with pytest.raises(WritesOff):
        multica_board({**multica_routes(), "/api/issue-statuses": STATUSES})[0].reopen("WX-30", "ann@wexby.example")


def test_an_engine_word_on_a_control_issue_ask_issue_is_for_its_change_alone(pol):
    """core.engine `_for`: on the merge check's ask issue under the control issue, a `go` is recorded on the change and
    never on the control issue, where a word is a lever (core.control) and would answer the asks waiting there."""
    board, led, repo, forge = unnamed(pol)
    a_pass(pol, led, board, repo, forge, 10, control_issue="WX-1")
    board.on(11, "WX-30", "go")
    a_pass(pol, led, board, repo, forge, 12, control_issue="WX-1")
    said = [t for t in led.transitions("git:wx/api#21") if t.rule == "command.go"]
    assert [(t.actor, t.verdict) for t in said] == [("ann", "proceed")]
    assert not [t for t in led.transitions("git:wx/api#22") if t.rule == "command.go"]
    assert ledger.forwarded(said[0]) and said[0].data[ledger.FOR] == "wx/api#21"
