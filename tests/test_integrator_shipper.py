"""The Integrator and the Shipper (STK-2689), end to end through `watch.run_once` with a stand-in board and forge: what
passed the merge check merges at its head, once, in the order it passed; a push after the check, or a red required
check, keeps it open; a merge the forge refuses wakes the Integrator once per head, unless the change is behind main,
which the forge brings up to date with no agent, or in conflict with it, which opens one recovery job for the agent
that may build, within the issue's consent (STK-2985). A holder's `ship` dispatches the
team's deploy once, at the newest merge the ledger holds, and the deploy that comes back at that commit is one `ship`
row naming what it carried; a merge the ledger has not read yet makes the deploy wait; an agent's or a non-holder's
`ship` dispatches nothing; a deploy that carries a class C request without its `ship` waits and asks. Requirements
GitHub will not show merge nothing.
With writes off, or in the watch week, nothing is merged or dispatched. Both packs validate with the new `ship` key.
The ship path (STK-2967): one `ship` puts every request its deploy carries on one train, a `ship` row that DORA does not
count; a plane that needs a word stops it and asks until the holder says go, and a `hold` ends it there; a red
preflight fails it before any dispatch; a deploy that never comes back, or comes back cancelled, stops it; a failed
deploy or smoke fails it and offers `rollback` and `rollforward`, which only a person's word runs; ship.yml is optional
and a mistake names its key. Several deploy workflows (STK-3033): a ship of a change under app/ dispatches the app
workflow with its inputs, a team script's among them, through GitHub's own adapter; changes on both paths start both,
and each is retried on its own; one workflow's success never ships what another still owes, so the next `ship` starts
only the one that failed; a failed live check (a workflow after the deploy) leaves the train failed and offers
rollback, and two checks of one workflow each read their own run. No test touches the network."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from datetime import timedelta
from pathlib import Path

import pytest

from conftest import FakeBoard, FakeForge, OWN, pack_folder
from mandately.adapters.base import RUN_GOING, NotStarted, Refused, Unpermitted, WritesOff
from mandately.core import engine, health, metrics, policy, shipper, watch
from mandately.core.events import Actor, Event
from mandately.core.ledger import Row, SQLiteLedger
from mandately.core.waits import change_live
from fake_http import T0

PACKS = Path(__file__).resolve().parents[1] / "src" / "mandately" / "packs"
ANN, BEA, CY = Actor("ann", "Ann", "person"), Actor("bea", "Bea", "person"), Actor("cy", "Cy", "person")
INTEGRATOR = Actor("multica-agent:a-int", "Integrator", "agent")
CLAUDE = Actor("claude", "claude", "agent")
DEV, BOT = Actor("dev", "dev", "person"), Actor("github-actions[bot]", "github-actions[bot]", "bot")
A, B, C, M, N, F, G = ("a" * 40, "b" * 40, "c" * 40, "1" * 40, "2" * 40, "f" * 40, "3" * 40)


@pytest.fixture
def pol(tmp_path: Path) -> policy.PolicySet:
    d = tmp_path / ".mandately"
    shutil.copytree(PACKS / "default", d)
    (d / "people.yml").write_text("owner: [ann]\nroles:\n  release: [ann]\n  go: [ann, bea]\n  ship: [ann, cy]\n"
                                  "agents: [Integrator, claude]\naliases:\n  multica-agent:a-int: Integrator\n")
    return policy.load(d)


def at(minutes: float):
    return T0 + timedelta(minutes=minutes)


class Board(FakeBoard):
    """WX-21 (class C) and WX-22 (class D), each with the consent `scope: wx/api:src/*`."""
    capabilities = frozenset({"runs"})

    def __init__(self, writes: bool = True) -> None:
        self.writes = writes
        self.said = [Event("board", "issue.created", T0, key, ANN,
                           {"status": "todo", "title": key, "labels": [label],
                            "consent_block": "scope: wx/api:src/\\*\nkeys: none"}, id=f"b:{key}")
                     for key, label in (("WX-21", "impact-c"), ("WX-22", "impact-d"))]
        self.comments: list[tuple[str, str, tuple]] = []
        self.woken: list[tuple[str, str, str]] = []

    def say(self, minutes: float, text: str, by: Actor = ANN, ref: str = "WX-21") -> None:
        self.said.append(Event("board", "issue.comment", at(minutes), ref, by, {"text": text}, id=f"b:{minutes}"))

    def events(self, since, until=None):
        return [e for e in self.said if since <= e.at < until]

    def people(self):
        return [ANN, BEA, CY, INTEGRATOR, CLAUDE]

    def comment(self, ref, text, mention=()):
        if not self.writes:
            raise WritesOff("fake", "board")
        self.comments.append((ref, text, tuple(mention)))
        return f"c-{len(self.comments)}"

    def wake(self, ref, agent, text):
        if not self.writes:
            raise WritesOff("fake", "board")
        self.woken.append((ref, agent, text))
        return "c-wake"


class Crash(BaseException):
    """The process stopping in the middle of a call: nothing after it in the pass runs."""


class Forge(FakeForge):
    """wx/api: open pull requests (`open`), the checks at each head (`red`), what GitHub refuses (`refuse`), and the
    events a pass reads (`said`). `merges` and `writes` as the connection sets them."""
    name = "fake-git"
    capabilities = frozenset({"unmet", "merge", "deploy"})

    def __init__(self, writes: bool = True, merges: str | None = "squash") -> None:
        self.writes, self.merges = writes, merges
        self.said: list[Event] = []
        self.open: dict[int, dict] = {}
        self.red: dict[str, list[str]] = {}         # sha -> required checks not green there
        self.refuse: dict[str, str] = {}            # sha -> GitHub's reason for not merging it
        self.behind: set[str] = set()               # heads behind main that merge cleanly: the forge updates them
        self.conflict: dict[str, list[str]] = {}    # heads in conflict with main -> the files changed on both sides
        self.updates: list[tuple[int, str]] = []
        self.moved: set[str] = set()                # heads pushed past since open_changes read them
        self.statuses: list[tuple[str, str]] = []
        self.merged: list[tuple[int, str]] = []
        self.deploys: list[str] = []
        self.crash = False
        self.head = M                               # main's head

    def pr(self, n: int, minutes: float, sha: str, issue: str | None = "WX-22", where: str = "title") -> None:
        """Pull request `n` opened, naming `issue` in its title, or `where` else (body: only its description names it),
        or naming none."""
        named = {"issue": issue, "issue_from": where} if issue else {}
        title = f"{issue} work" if issue and where == "title" else "work"
        self.open[n] = {"ref": f"wx/api#{n}", "repo": "wx/api", "number": n, "sha": sha, "title": title,
                        "paths": ["src/x.py"], **named, "author": DEV, "author_type": "person"}
        self.said.append(Event("git", "pr.opened", at(minutes), f"wx/api#{n}", DEV,
                               {"repo": "wx/api", "number": n, "title": title, "paths": ["src/x.py"], **named,
                                "head_sha": sha}, id=f"g:{n}:opened"))

    def push(self, n: int, minutes: float, sha: str) -> None:
        self.open[n]["sha"] = sha
        self.said.append(Event("git", "pr.head", at(minutes), f"wx/api#{n}", Actor("github", "GitHub", "bot"),
                               {"repo": "wx/api", "number": n, "sha": sha}, id=f"g:{n}:head:{sha}"))

    def landed(self, n: int, minutes: float, sha: str, issue: str | None, where: str = "title",
               paths: tuple[str, ...] = ("src/x.py",)) -> None:
        """Pull request `n` for `issue` merged at `minutes` as commit `sha`, as GitHub reports it; main is at `sha`."""
        self.open.pop(n, None)
        self.head = sha
        named = {"issue": issue, "issue_from": where} if issue else {}
        self.said.append(Event("git", "pr.merged", at(minutes), f"wx/api#{n}", DEV,
                               {"repo": "wx/api", "number": n, "title": f"{issue} work" if issue and where == "title"
                                else "work", "paths": list(paths), "merged_by": "dev", "sha": sha, **named},
                               id=f"g:{n}:merged"))

    def deployed(self, n: int, minutes: float, sha: str, state: str = "success", began: float | None = None) -> None:
        self.said.append(Event("git", "deploy.finished", at(minutes), f"wx/api/deployments/{n}", BOT,
                               {"repo": "wx/api", "environment": "production", "sha": sha, "state": state,
                                "via": "deployment", "opened": at(began if began is not None else minutes)
                                .strftime("%Y-%m-%dT%H:%M:%SZ")}, id=f"g:deploy:{n}"))

    def events(self, since, until=None):
        return [e for e in self.said if since <= e.at < until]

    def open_changes(self):
        return [dict(c) for c in sorted(self.open.values(), key=lambda c: -c["number"])]   # newest first

    def check(self, repo, sha, verdict, summary):
        if not self.writes:
            raise WritesOff("fake-git", "git")
        self.statuses.append((sha, verdict))

    def comment(self, ref, text, mention=()):
        return None

    def unmet(self, repo, sha):
        return list(self.red.get(sha, []))

    def merge(self, repo, number, sha):
        if not self.writes:
            raise WritesOff("fake-git", "git")
        if not self.merges:
            raise NotImplementedError("merges are off")
        if sha in self.moved:
            raise RuntimeError("Head branch was modified. Review and try the merge again.")
        if sha in self.refuse:
            raise Refused("fake-git", f"{repo}#{number}", self.refuse[sha])
        self.merged.append((number, sha))
        self.head = F                               # main moves now; GitHub reports the merge on a later pass
        return F

    def update_branch(self, repo, number, sha):
        if not self.writes:
            raise WritesOff("fake-git", "git")
        if not self.merges:
            raise NotImplementedError("merges are off")
        if sha in self.conflict:
            return {"state": "conflict", "files": list(self.conflict[sha])}
        if sha not in self.behind:
            raise Refused("fake-git", f"{repo}#{number}", "it is neither behind main nor in conflict with it",
                          "updated")
        self.updates.append((number, sha))
        return {"state": "updated"}

    def deploy(self, repo, sha):
        if not self.writes:
            raise WritesOff("fake-git", "git")
        if sha != self.head:
            raise Refused("fake-git", repo, f"main is at {self.head[:7]}, not at {sha[:7]}", "deployed")
        self.deploys.append(repo)
        if self.crash:
            raise Crash()
        return {"sha": sha, "workflow": "deploy.yml", "branch": "main"}


def run(pol, led, board, forge, minutes: float) -> watch.PassResult:
    return watch.run_once(pol, led, board, forge, start=T0 - timedelta(minutes=5), now=at(minutes))


def deploys(led) -> list:
    """The deploys that came back: the `ship` rows that are not a train."""
    return [r for r in led.rows(kind="ship") if r.data.get("via") != "train"]


def trains(led) -> list:
    return [r for r in led.rows(kind="ship") if r.data.get("via") == "train"]


# --- the Integrator ---------------------------------------------------------------------------------------------------
def test_a_change_whose_merge_check_passed_merges_at_its_head_once(pol):
    board, forge, led = Board(), Forge(), SQLiteLedger()
    forge.pr(22, 1, A)                                      # WX-22, class D: merges alone

    r = run(pol, led, board, forge, 10)
    assert forge.statuses == [(A, "success")] and forge.merged == [(22, A)] and r.merged == 1
    row = led.get("git:wx/api#22")
    assert row.data["merged_for"]["head"] == A
    t = [x for x in led.transitions(row.id) if x.rule == "integrator.merged"]
    assert len(t) == 1 and t[0].actor == "mandately" and t[0].reason == (
        "Merged at aaaaaaa for the Integrator: its merge check passed and its required checks are green.")

    assert run(pol, led, board, forge, 11).merged == 0 and forge.merged == [(22, A)]    # still listed: never twice


@pytest.mark.parametrize("verify", [None, "pytest -q tests/test_pdf.py"])
def test_stk_3280_the_merge_keeps_what_its_check_required_at_the_merged_head_the_box_check_included(pol, verify):
    """The operating team's #1568 (STK-3374, 2026-11-14) and #1595 (STK-3531, 11-16) merged with no box verdict, and the ledger
    cannot say whether their issues asked one (`verify`) when they merged: the change's row kept the check's conclusion
    and reason alone, and the issue's metadata has moved since. The control plane's gate judged a box part at each head
    (gate/gatekeeper.py:2680 `needs_box_verdict`). The check's parts are kept at each head it judges (`judged.box`:
    whether a box check was asked, what, and its verdict), and the merge keeps the judgement at the merged head
    (`merged_for.check`, the `integrator.merged` record's data)."""
    from mandately.core import minter
    from mandately.core.ledger import Transition
    board, forge, led = Board(), Forge(), SQLiteLedger()
    if verify:
        board.said[1] = Event("board", "issue.created", T0, "WX-22", ANN,
                              {**board.said[1].data, "metadata": {"verify": verify}}, id="b:WX-22")
    forge.pr(22, 1, A)
    run(pol, led, board, forge, 10)
    row = led.get("git:wx/api#22")
    if verify:
        want = minter.wanted({"ref": "wx/api#22", "repo": "wx/api", "sha": A, "issue": "WX-22"}, led)
        assert forge.merged == [] and row.data["judged"]["box"] == {"asked": True, "verify": verify, "shots": None,
                                                                    "verdict": None, "key": want.key}
        led.record(Transition(row.id, at(15), row.state, "mandately", "bot", from_state=row.state,
                              event=f"box:{want.key}#verdict", verdict="record", rule="minter.verdict",
                              reason=f"{minter.VERIFIED}: {minter.PASS} (exit 0) for wx/api@{A[:12]}"))
        run(pol, led, board, forge, 20)
    row = led.get("git:wx/api#22")
    box = {"asked": True, "verify": verify, "shots": None, "verdict": "pass", "key": want.key} if verify else \
        {"asked": False}
    assert forge.merged == [(22, A)] and row.data["merged_for"]["check"]["box"] == box
    assert row.data["merged_for"]["check"]["sha"] == A and row.data["merged_for"]["check"]["why"] == "passed"
    (t,) = [x for x in led.transitions(row.id) if x.rule == "integrator.merged"]
    assert t.data["check"]["box"] == box


def test_a_draft_is_never_merged_or_brought_up_to_date_until_it_is_ready(pol):
    """STK-3042 (2026-11-11): a person's draft session change, turning a flag on in prod, passed its merge check and
    was about to merge on the next pass. A draft is its author's: its check is posted, and nothing merges or updates
    it until they mark it ready for review."""
    board, forge, led = Builders(), Forge(), SQLiteLedger()
    forge.pr(22, 1, A)
    forge.open[22]["draft"] = True
    forge.refuse[A] = "Head branch is not up to date with the base branch"
    forge.behind.add(A)
    r = run_lander(pol, led, board, forge, 10)
    assert forge.statuses == [(A, "success")] and forge.merged == [] and forge.updates == []
    assert r.merged == 0 and board.woken == []
    forge.open[22]["draft"] = False                         # marked ready for review
    forge.refuse.pop(A)
    assert run_lander(pol, led, board, forge, 11).merged == 1 and forge.merged == [(22, A)]


def test_stk_5702_a_trial_of_an_outside_pull_request_never_merges_as_a_draft_or_once_ready(pol):
    """STK-5702: an issue whose `public_pr` mark names an outside pull request it tries against main lands its change
    as a draft (test_lander), and its merge check holds pending "Trial" at every head (lifecycle.yml `waits.merge`),
    so the Integrator leaves it, a draft or marked ready, and nothing reaches main before the public merge. WX-22 is
    class D, which merges alone: without the mark it merges as before (the test above)."""
    board, forge, led = Builders(), Forge(), SQLiteLedger()
    e = board.said[1]
    board.said[1] = Event(e.source, e.kind, e.at, e.ref, e.actor,
                          {**e.data, "metadata": {"public_pr": "wx/public#12"}}, id=e.id)
    forge.pr(22, 1, A)
    forge.open[22]["draft"] = True
    forge.behind.add(A)
    r = run_lander(pol, led, board, forge, 10)
    assert forge.statuses == [(A, "pending")] and forge.merged == [] and forge.updates == [] and r.merged == 0
    assert led.get("git:wx/api#22").data["judged"]["why"] == "trial"
    forge.open[22]["draft"] = False                         # a person marks it ready: the check still holds it
    forge.push(22, 11, B)
    forge.behind.add(B)
    assert run_lander(pol, led, board, forge, 12).merged == 0
    assert forge.statuses[-1] == (B, "pending") and forge.merged == [] and forge.updates == []
    assert led.get("git:wx/api#22").data["judged"]["why"] == "trial"


def test_a_push_after_the_check_or_a_red_required_check_keeps_it_open(pol):
    board, forge, led = Board(), Forge(), SQLiteLedger()
    forge.pr(21, 1, A, issue="WX-21")                       # WX-21, class C: merges on a go
    board.say(2, "go")
    forge.red[A] = ["ci: failure"]
    run(pol, led, board, forge, 10)
    assert forge.statuses == [(A, "success")] and forge.merged == []        # passed, but a required check is red

    forge.push(21, 11, B)                                   # a push after the check: the go was for older code
    run(pol, led, board, forge, 12)
    assert forge.statuses[-1] == (B, "pending") and forge.merged == []

    board.say(13, "go")
    forge.red[B] = ["ci: pending"]
    run(pol, led, board, forge, 14)
    assert forge.statuses[-1] == (B, "success") and forge.merged == []      # still waits for its checks
    forge.red[B] = []
    run(pol, led, board, forge, 15)
    assert forge.merged == [(21, B)]


def test_a_head_that_moved_before_the_merge_is_not_merged_and_nobody_is_woken(pol):
    board, forge, led = Board(), Forge(), SQLiteLedger()
    forge.pr(22, 1, A)
    forge.moved.add(A)
    r = run(pol, led, board, forge, 10)
    assert forge.merged == [] and board.woken == []
    assert r.unmerged == ["wx/api#22: Head branch was modified. Review and try the merge again."]


def test_changes_merge_in_the_order_they_passed(pol):
    board, forge, led = Board(), Forge(), SQLiteLedger()
    forge.pr(21, 1, A, issue="WX-22")
    forge.red[A] = ["ci: pending"]
    run(pol, led, board, forge, 10)                         # #21 passes first
    forge.pr(22, 11, B)
    forge.red[B] = ["ci: pending"]
    run(pol, led, board, forge, 12)                         # #22 passes later
    forge.red = {}
    run(pol, led, board, forge, 14)                         # open_changes lists #22 first
    assert forge.merged == [(21, A)]                        # one merge in wx/api a pass: #22 waits for main
    run(pol, led, board, forge, 15)
    assert forge.merged == [(21, A), (22, B)]


def test_a_merge_the_forge_refuses_wakes_the_integrator_once_per_head(pol):
    board, forge, led = Board(), Forge(), SQLiteLedger()
    forge.pr(22, 1, A)
    forge.refuse[A] = "Pull Request is not mergeable"
    r = run(pol, led, board, forge, 10)
    assert forge.merged == [] and r.integrator == 1
    assert [(ref, who) for ref, who, _ in board.woken] == [("WX-22", INTEGRATOR.id)]
    assert board.woken[0][2] == (
        "wx/api#22 did not merge at `" + A + "`: Pull Request is not mergeable.\n"
        "Its merge check passed at this commit. What stops it is yours to resolve on its branch: bring it up to "
        "date with its base branch, or resolve the conflict. Write no new code: a change that needs a fix goes back "
        "to the agent that wrote it.\nA new commit needs its merge check to pass again, and then Mandately merges it.")
    refused = [x for x in led.transitions("git:wx/api#22") if x.rule == "integrator.refused"]
    assert [x.reason for x in refused] == ["Did not merge at aaaaaaa: Pull Request is not mergeable"]

    assert run(pol, led, board, forge, 11).integrator == 0 and len(board.woken) == 1    # once per head
    forge.push(22, 12, C)
    forge.refuse[C] = "Head branch is not up to date with the base branch"
    run(pol, led, board, forge, 13)
    assert len(board.woken) == 2 and "not up to date" in board.woken[1][2]
    del forge.refuse[C]
    run(pol, led, board, forge, 14)
    assert forge.merged == [(22, C)]



def test_a_refused_change_before_a_red_one_leaves_mains_held_marks_to_the_red_one(pol, monkeypatch):
    """2026-11-16 from about 14:05Z every merge-check pass failed whole ('list' object has no attribute 'get'): a
    green change the forge refused (behind main, its Integrator woken at that head already) went through the land
    set's waits, whose list then stood in the name `waits` that holds main's held marks, and the next change, an
    agent's, red in a required check, reached `_on_main` with that list."""
    from mandately.core import integrator
    seen: list[type] = []
    on_main = integrator._on_main

    def spy(c, red, main, waits, *rest):
        seen.append(type(waits))
        return on_main(c, red, main, waits, *rest)
    monkeypatch.setattr(integrator, "_on_main", spy)
    board, forge, led = Board(), Forge(), SQLiteLedger()
    forge.pr(22, 1, A)
    forge.refuse[A] = "Head branch is not up to date with the base branch"
    run(pol, led, board, forge, 10)                         # refused: the Integrator is woken once at this head
    assert forge.merged == [] and len(board.woken) == 1
    forge.pr(23, 11, B)
    forge.red[B] = ["replay-guard: failure"]
    r = run(pol, led, board, forge, 12)                     # #22 first (it passed first), then the red #23
    assert forge.merged == [] and seen == [dict]            # #23 went through `_on_main` with the held marks
    assert r.unmerged == ["wx/api#23: a required check is red at bbbbbbb: replay-guard: failure; log not readable"]

# --- K45 (STK-5014): a refusal for a check that "is expected" on a change behind main -----------------------------------
EXPECTED = "2 of 2 required status checks are expected."   # GitHub's refusal of mandately#673, word for word


class Heads(set):
    """The heads behind main that merge cleanly (`Forge.behind`), read too as the forge's `behind(repo, number, sha)`."""

    def __init__(self) -> None:
        super().__init__()
        self.asked: list[str] = []

    def __call__(self, repo, number, sha):
        self.asked.append(sha)
        return sha in self


class Strict(Forge):
    """main's ruleset requires its branches to be up to date (`strict_required_status_checks_policy: true`), as on
    mandately on 2026-12-06: the forge reads whether a head is behind (`behind`), and its refusals carry the flags
    GitHub's adapter sets from its words (`rule`, `expected`)."""
    capabilities = Forge.capabilities | {"behind"}

    def __init__(self) -> None:
        super().__init__()
        self.behind = Heads()

    def merge(self, repo, number, sha):
        from mandately.adapters import github
        try:
            return super().merge(repo, number, sha)
        except Refused as r:
            raise Refused("fake-git", f"{repo}#{number}", r.why, rule=bool(github.RULE_SAID.search(r.why)),
                          expected=bool(github.EXPECTED_SAID.search(r.why))) from None


def waits(led, n: int = 22) -> tuple[str, str]:
    w = led.get(f"git:wx/api#{n}").data["judged"]["waits"]
    return w["why"], w["detail"]


@pytest.mark.parametrize("said, expected", [
    ("2 of 2 required status checks are expected.", True),
    ("Repository rule violations found\n\nRequired status check \"check\" is expected.", True),
    ("Required status check ci is expected", True),
    ("At least 1 approving review is required by reviewers with write access.", False),
    ("Pull Request is not mergeable", False),
])
def test_k45_github_flags_a_refusal_for_a_required_check_that_is_expected(said, expected):
    """K45: of the refusals for a rule (RULE_SAID), the adapter flags those for a required check not reported at the
    head, which core.integrator reads with the forge's `behind`."""
    from mandately.adapters import github
    assert bool(github.EXPECTED_SAID.search(said)) is expected
    assert not expected or github.RULE_SAID.search(said)


def test_k45_an_expected_refusal_behind_main_waits_as_behind_not_rule_and_is_brought_up_to_date(pol):
    """mandately#673 and #676 (2026-12-06) were refused with "2 of 2 required status checks are expected" though both
    checks were green at the head: under a strict rule GitHub says this of a branch behind main. It is brought up to
    date as the `refused` table says; when the forge will not make the update, it waits as `behind`, and its record
    says what stops it, not GitHub's words."""
    board, forge, led = Builders(), Strict(), SQLiteLedger()
    forge.pr(22, 1, A)
    forge.refuse[A] = EXPECTED
    forge.behind.add(A)
    r = run_lander(pol, led, board, forge, 10)
    assert forge.updates == [(22, A)] and forge.merged == [] and board.woken == [] and r.integrator == 0
    assert waits(led) == ("behind", "brought up to date: its new commit needs its own merge check")
    forge.push(22, 11, C)                                   # GitHub's update: a new head, its checks run again
    run_lander(pol, led, board, forge, 12)
    assert forge.merged == [(22, C)]

    board, forge, led = Builders(), Strict(), SQLiteLedger()
    forge.pr(22, 1, A)
    forge.refuse[A] = EXPECTED
    forge.behind.add(A)
    forge.update_branch = lambda repo, number, sha: (_ for _ in ()).throw(
        Refused("fake-git", f"{repo}#{number}", "the update was turned away", "updated"))
    run_lander(pol, led, board, forge, 10)
    assert waits(led) == ("behind", "it is behind its base, and a merge at this head cannot pass until it is brought "
                                    "up to date")
    assert [x.reason for x in led.transitions("git:wx/api#22") if x.rule == "integrator.refused"] == [
        "Did not merge at aaaaaaa: it is behind its base, and a merge at this head cannot pass until it is brought up "
        "to date"]
    assert [who for _, who, _ in board.woken] == [INTEGRATOR.id]


def test_k45_a_persons_own_change_behind_main_says_it_must_be_brought_up_to_date(pol):
    """A person's own change refused for an expected check while behind main: its record and its wait say it is
    behind and must be brought up to date, in place of GitHub's words. The default pack's rows leave it to them."""
    board, forge, led = Builders(), Strict(), SQLiteLedger()
    forge.pr(22, 1, A)
    forge.open[22].update(author=ANN, author_type="person")
    forge.refuse[A] = EXPECTED
    forge.behind.add(A)
    run_lander(pol, led, board, forge, 10)
    assert forge.updates == [] and board.woken == [] and forge.merged == []
    assert [x.reason for x in led.transitions("git:wx/api#22") if x.rule == "integrator.refused"] == [
        "Not merged at aaaaaaa: it is behind its base, and a merge at this head cannot pass until it is brought up to "
        "date. It is ann's own change, so they bring it up to date or resolve it; no agent is woken. A person's own "
        "change is theirs to bring up to date."]
    assert waits(led) == ("own", "behind: it is behind its base, and a merge at this head cannot pass until it is "
                                 "brought up to date")


def test_k45_a_head_its_integrator_was_woken_about_is_still_brought_up_to_date_once_main_moves(pol):
    """STK-4745 (mandately#611) and STK-4795 (#612): refused for a rule, the Integrator woken at the head; main moved,
    and every later pass skipped the head, so the `refused` table never read `behind` until the owner merged main in
    by hand. The table still reads it there: the change is brought up to date once a head, and nobody is woken again."""
    board, forge, led = Builders(), Strict(), SQLiteLedger()
    forge.pr(22, 1, A)
    forge.refuse[A] = "At least 1 approving review is required by reviewers with write access."
    run_lander(pol, led, board, forge, 10)
    assert [who for _, who, _ in board.woken] == [INTEGRATOR.id] and waits(led)[0] == "rule"
    run_lander(pol, led, board, forge, 11)                  # not behind: it waits as it was
    assert forge.updates == [] and len(board.woken) == 1
    forge.refuse[A] = EXPECTED                              # main moved: the branch is behind it now
    forge.behind.add(A)
    run_lander(pol, led, board, forge, 12)
    assert forge.updates == [(22, A)] and len(board.woken) == 1
    assert waits(led)[0] == "behind"
    run_lander(pol, led, board, forge, 13)                  # once a head
    assert forge.updates == [(22, A)] and len(board.woken) == 1


def test_k45_an_expected_refusal_not_behind_waits_as_pending_and_is_tried_again_with_no_wake(pol):
    """A required check not reported at a head that is not behind: a retry there can pass once it reports, so it waits
    as `pending`, is tried again each pass, and nobody is woken or recorded."""
    board, forge, led = Builders(), Strict(), SQLiteLedger()
    forge.pr(22, 1, A)
    forge.refuse[A] = EXPECTED
    for minutes in (10, 11):
        r = run_lander(pol, led, board, forge, minutes)
        assert r.integrator == 0 and r.unmerged == []
    assert board.woken == [] and forge.updates == [] and forge.behind.asked == [A, A]
    assert waits(led) == ("pending", EXPECTED)
    assert [x for x in led.transitions("git:wx/api#22") if x.rule == "integrator.refused"] == []
    forge.refuse.pop(A)                                     # it reported
    run_lander(pol, led, board, forge, 12)
    assert forge.merged == [(22, A)]


LANDER = Actor("multica-agent:a-land", "Lander", "agent")


class Builders(Board):
    """The board with a Lander on it too."""

    def people(self):
        return [*super().people(), LANDER]


def with_lander() -> list:
    from mandately.core import roles
    return [*roles.pack(), roles.Role("roles/lander.md", "Lander", "Builds from briefs.", ("build", "ask"), "",
                                      agent="Lander")]


def run_lander(pol, led, board, forge, minutes: float) -> watch.PassResult:
    return watch.run_once(pol, led, board, forge, start=T0 - timedelta(minutes=5), now=at(minutes),
                          roles=with_lander())


def test_a_change_behind_main_is_brought_up_to_date_with_no_agent(pol):
    board, forge, led = Builders(), Forge(), SQLiteLedger()
    forge.pr(22, 1, A)
    forge.refuse[A] = "Head branch is not up to date with the base branch"
    forge.behind.add(A)
    r = run_lander(pol, led, board, forge, 10)
    assert forge.updates == [(22, A)] and forge.merged == [] and board.woken == []
    assert r.integrator == 0 and r.unmerged == []
    t = [x for x in led.transitions("git:wx/api#22") if x.rule == "integrator.updated"]
    assert [(x.actor, x.reason) for x in t] == [("mandately", "Brought up to date with its base at aaaaaaa for the "
                                                 "Integrator: the new commit needs its own merge check. An agent's "
                                                 "change is brought up to date, or its conflict gets one recovery "
                                                 "job.")]       # the default pack's `refused` row that updated it

    forge.push(22, 11, C)                                   # GitHub's update: a new head, merging cleanly
    run_lander(pol, led, board, forge, 12)
    assert forge.statuses[-1] == (C, "success") and forge.merged == [(22, C)] and forge.updates == [(22, A)]


def test_a_change_still_refused_after_its_update_wakes_the_integrator_once(pol):
    board, forge, led = Builders(), Forge(), SQLiteLedger()
    forge.pr(22, 1, A)
    forge.refuse[A] = "Head branch is not up to date with the base branch"
    forge.behind.add(A)
    run_lander(pol, led, board, forge, 10)
    run_lander(pol, led, board, forge, 11)                  # the update made no new head: the Integrator hears of it
    run_lander(pol, led, board, forge, 12)
    assert forge.updates == [(22, A)]
    assert [(ref, who) for ref, who, _ in board.woken] == [("WX-22", INTEGRATOR.id)]
    assert "not up to date" in board.woken[0][2]


def test_a_conflict_opens_one_recovery_job_within_the_issues_consent(pol):
    board, forge, led = Builders(), Forge(), SQLiteLedger()
    forge.pr(22, 1, A)
    forge.refuse[A] = "Pull Request is not mergeable"
    forge.conflict[A] = ["src/x.py", "src/y.py"]
    r = run_lander(pol, led, board, forge, 10)
    assert forge.updates == [] and forge.merged == [] and r.integrator == 0
    assert [(ref, who) for ref, who, _ in board.woken] == [("WX-22", LANDER.id)]
    assert board.woken[0][2] == (
        "wx/api#22 conflicts with its base branch at `" + A + "`. Its merge check passed at this commit, and the "
        "forge cannot bring it up to date on its own.\n"
        "Changed on both sides since it left its base: `src/x.py`, `src/y.py`.\n"
        "Resolve the conflict on its branch. Stay within the consent of WX-22: `wx/api:src/*`. Write no new feature: "
        "a change that needs more goes back to its issue.\n"
        "A new commit needs its merge check to pass again, and then Mandately merges it.")
    t = [x for x in led.transitions("git:wx/api#22") if x.rule == "integrator.recovery"]
    assert [(x.actor, x.reason) for x in t] == [("mandately", "Conflicts with its base at aaaaaaa: a recovery job for "
                                                 "Lander on WX-22. Changed on both sides: src/x.py, src/y.py. An "
                                                 "agent's change is brought up to date, or its conflict gets one "
                                                 "recovery job.")]

    run_lander(pol, led, board, forge, 11)                  # one job per head
    assert len(board.woken) == 1
    assert len([x for x in led.transitions("git:wx/api#22") if x.rule == "integrator.recovery"]) == 1
    forge.push(22, 12, C)                                   # the agent's resolution
    run_lander(pol, led, board, forge, 13)
    assert forge.merged == [(22, C)] and len(board.woken) == 1


def test_a_conflict_with_no_agent_that_may_build_wakes_the_integrator(pol):
    board, forge, led = Board(), Forge(), SQLiteLedger()   # the default pack: no role builds
    forge.pr(22, 1, A)
    forge.refuse[A] = "Pull Request is not mergeable"
    forge.conflict[A] = ["src/x.py"]
    r = run(pol, led, board, forge, 10)
    assert [(ref, who) for ref, who, _ in board.woken] == [("WX-22", INTEGRATOR.id)] and r.integrator == 1
    assert [x.rule for x in led.transitions("git:wx/api#22") if x.rule.startswith("integrator.")] == \
        ["integrator.refused"]


def test_an_update_the_forge_cannot_answer_yet_is_tried_again_and_wakes_nobody(pol):
    board, forge, led = Builders(), Forge(), SQLiteLedger()
    forge.pr(22, 1, A)
    forge.refuse[A] = "Pull Request is not mergeable"
    unknown = True

    def update_branch(repo, number, sha):
        if unknown:
            raise RuntimeError("github: GitHub has not worked out yet whether wx/api#22 merges")
        return {"state": "conflict", "files": []}
    forge.update_branch = update_branch
    r = run_lander(pol, led, board, forge, 10)
    assert board.woken == [] and r.unmerged == [
        "wx/api#22: could not bring it up to date at aaaaaaa: github: GitHub has not worked out yet whether wx/api#22 "
        "merges"]
    unknown = False
    run_lander(pol, led, board, forge, 11)
    assert [who for _, who, _ in board.woken] == [LANDER.id]
    assert "The forge named no file changed on both sides." in board.woken[0][2]


@pytest.mark.parametrize("writes, merges", [(False, "squash"), (True, None)])
def test_with_writes_or_merges_off_nothing_merges(pol, writes, merges):
    board, forge, led = Board(), Forge(writes=writes, merges=merges), SQLiteLedger()
    forge.pr(22, 1, A)
    forge.refuse[A] = "Head branch is not up to date with the base branch"
    forge.behind.add(A)
    r = run(pol, led, board, forge, 10)
    assert forge.merged == [] and forge.updates == [] and r.merged == 0 and board.woken == []


# --- what the control plane's gate does beside it (STK-3031) ----------------------------------------------------------
class Logs(Forge):
    """The forge with each red check's failed steps and log tail (`logs`), as GitHub's `failures` reads them."""
    capabilities = Forge.capabilities | {"failures"}

    def __init__(self) -> None:
        super().__init__()
        self.logs: dict[str, tuple[list[str], str | None]] = {}
        self.read: list[tuple[str, list[str]]] = []

    def failures(self, repo, sha, names):
        self.read.append((sha, list(names)))
        return {n: self.logs.get(n, ([], None)) for n in names}


def known_red(tmp_path: Path) -> policy.PolicySet:
    """The test's rules with `e2e` listed as known red in wx/api until WX-9 makes it green."""
    d = tmp_path / ".mandately"
    (d / "sensitive.yml").write_text((d / "sensitive.yml").read_text()
                                     + "known_red:\n  - {repo: wx/api, check: e2e, issue: WX-9}\n")
    return policy.load(d)


def test_a_required_check_listed_as_known_red_holds_no_merge(pol, tmp_path):
    pol = known_red(tmp_path)
    board, forge, led = Builders(), Logs(), SQLiteLedger()
    forge.pr(22, 1, A)
    forge.red[A] = ["e2e: failure", "ci: pending"]
    run_lander(pol, led, board, forge, 10)
    assert forge.merged == [] and board.woken == [] and forge.read == []    # ci still runs; e2e is never told about
    forge.red[A] = ["e2e: failure"]
    run_lander(pol, led, board, forge, 11)
    assert forge.merged == [(22, A)]
    forge.pr(23, 12, B)
    forge.red[B] = ["mandately/merge-check: posted by claude, not gate"]   # the merge check itself is never known red
    forge.check_context = "mandately/merge-check"
    run_lander(pol, led, board, forge, 13)
    assert forge.merged == [(22, A)]


def test_a_red_required_check_tells_the_lander_its_failed_step_and_log_tail_once_per_head(pol):
    board, forge, led = Builders(), Logs(), SQLiteLedger()
    forge.pr(22, 1, A)
    forge.red[A] = ["ci: failure", "lint: failure", "e2e: pending"]
    forge.logs["ci"] = (["Run pytest"], "FAILED tests/test_x.py::test_y | error: token=ghp_" + "a" * 36)
    r = run_lander(pol, led, board, forge, 10)
    assert forge.merged == [] and forge.read == [(A, ["ci", "lint"])]      # a pending check has no log yet
    assert [(ref, who) for ref, who, _ in board.woken] == [("WX-22", LANDER.id)] and r.integrator == 0
    note = board.woken[0][2]
    assert note.startswith("wx/api#22 has a required check that is red at `" + A + "`:\n"
                           "- ci: failure at step `Run pytest`; log tail: FAILED tests/test_x.py::test_y | error: ")
    assert "ghp_" not in note and "[redacted:" in note                      # a secret in a log never travels
    assert "- lint: failure; log not readable\n" in note
    assert note.endswith("A new commit needs its merge check to pass again, and then Mandately merges it.")
    t = [x for x in led.transitions("git:wx/api#22") if x.rule == "integrator.red"]
    assert len(t) == 1 and t[0].reason.startswith("A required check is red at aaaaaaa:\n- ci: failure at step")

    run_lander(pol, led, board, forge, 11)                  # once per head
    assert len(board.woken) == 1 and len(forge.read) == 1
    forge.push(22, 12, C)
    forge.red[C], forge.logs = ["ci: failure"], {}
    run_lander(pol, led, board, forge, 13)
    assert len(board.woken) == 2 and "- ci: failure; log not readable" in board.woken[1][2]
    forge.red[C] = []
    run_lander(pol, led, board, forge, 14)
    assert forge.merged == [(22, C)]


def test_a_red_required_check_under_a_go_wait_tells_the_lander_at_once_not_after_the_word(pol):
    """mandately#618 (STK-4799): an agent's change whose merge check waits on a person's `go` and whose required check
    is red tells its builder at that head, not only once the `go` comes; the go then finds it fixed or still red."""
    board, forge, led = Builders(), Logs(), SQLiteLedger()
    forge.pr(21, 1, A, issue="WX-21")                       # WX-21, class C: waits for a go
    forge.red[A] = ["ci: failure"]
    forge.logs["ci"] = (["Run pytest"], "FAILED tests/test_x.py::test_y")
    run_lander(pol, led, board, forge, 10)
    assert forge.merged == [] and led.get("git:wx/api#21").data["judged"]["why"] == "go"
    assert [(ref, who) for ref, who, _ in board.woken] == [("WX-21", LANDER.id)]
    assert board.woken[0][2].startswith("wx/api#21 has a required check that is red at `" + A + "`:\n"
                                        "- ci: failure at step `Run pytest`")
    assert len([x for x in led.transitions("git:wx/api#21") if x.rule == "integrator.red"]) == 1

    run_lander(pol, led, board, forge, 11)                  # once per head, the go included
    board.say(12, "go")
    run_lander(pol, led, board, forge, 13)
    assert len(board.woken) == 1 and forge.merged == []
    forge.push(21, 14, C)
    forge.red[C] = ["ci: failure"]
    run_lander(pol, led, board, forge, 15)                  # a new head: told again
    assert len(board.woken) == 2


def test_the_pull_requests_page_reads_the_head_an_integrator_record_is_about_from_its_data(pol, tmp_path):
    """STK-3335: each record of the Integrator's carries its head in its data's `sha`, and Work > Pull requests
    (core.open_changes `_ci`) finds the red record at the change's head by it: the same once the record's id says
    nothing, and on a ledger from before schema 4, whose data the step to 4 filled from the id."""
    from conftest import aged
    from mandately.core import open_changes
    from mandately.core import integrator, mainline
    board, forge, led = Builders(), Logs(), SQLiteLedger()
    forge.pr(22, 1, A)
    forge.red[A] = ["ci: failure", "lint: failure"]
    run_lander(pol, led, board, forge, 10)
    (t,) = [x for x in led.transitions("git:wx/api#22") if x.rule == integrator.RED_RULE]
    assert t.data == {"sha": A}

    def ci(ledger) -> dict:
        marks = {p: ledger.marks(p) for p in (integrator.PASSED, integrator.RED, integrator.WITH, integrator.UNSTARTED,
                                              mainline.HELD)}
        return open_changes._ci("wx/api#22", A, marks, ledger)
    want = ci(led)
    assert (want["how"], want["names"]) == ("red", ["ci", "lint"])
    assert ci(aged(led, tmp_path / "old.db")) == want
    led.db.execute("UPDATE transitions SET event = 'x:' || seq WHERE rule LIKE 'integrator.%'")
    assert ci(led) == want


def test_an_own_change_the_forge_did_not_merge_while_its_checks_ran_reads_running_not_red():
    """A person's own change that passed its merge check and that the forge did not merge while a check still ran keeps
    `own` with the forge's "pending: ..." (core.integrator `_wait`): its CI reads running, not red (a change on
    2026-12-07 read "CI red, merge refused" with its compiler check in progress); any other reason stays refused."""
    from mandately.core import open_changes
    from mandately.core import integrator, mainline
    led = SQLiteLedger()
    marks = {p: led.marks(p) for p in (integrator.PASSED, integrator.RED, integrator.WITH, integrator.UNSTARTED,
                                       mainline.HELD)}
    running = open_changes._ci("wx/api#22", A, marks, led, {"why": "own", "detail": "pending: compiler: in_progress"})
    assert (running["mark"], running["how"]) == ("wait", "running")
    behind = open_changes._ci("wx/api#22", A, marks, led, {"why": "own", "detail": "behind: its base moved"})
    assert (behind["mark"], behind["how"]) == ("no", "refused")


def test_a_red_check_that_only_collects_other_jobs_names_each_red_job_under_it(pol):
    """STK-3587: the note quotes, under the red check, each red job of its run by name with its steps and log tail,
    redacted; the pass line, with no agent that may build, says the same on one line."""
    board, forge, led = Builders(), Logs(), SQLiteLedger()
    forge.pr(22, 1, A)
    forge.red[A] = ["check: failure"]
    forge.logs["check"] = (["test"], "LINT: cancelled | TESTS: failure", [
        ("lint", "cancelled (time limit)", ["Run lint"], "error: exceeded the maximum execution time of 15 minutes."),
        ("tests (2/2)", "failure", ["Run tests"], "FAILED tests/test_z.py | token=ghp_" + "a" * 36),
        ("pages", "cancelled", [], None)])
    run_lander(pol, led, board, forge, 10)
    note = board.woken[0][2]
    assert "- check: failure at step `test`; log tail: LINT: cancelled | TESTS: failure\n" \
           "  - `lint` cancelled (time limit) at step `Run lint`; log tail: error: exceeded the maximum execution " \
           "time of 15 minutes.\n  - `tests (2/2)` failure at step `Run tests`; log tail: FAILED tests/test_z.py " \
           "| " in note
    assert "\n  - `pages` cancelled; log not readable\n" in note and "ghp_" not in note
    t = [x for x in led.transitions("git:wx/api#22") if x.rule == "integrator.red"]
    assert "\n  - `lint` cancelled (time limit) at step `Run lint`" in t[0].reason

    board, forge, led = Board(), forge, SQLiteLedger()      # the default pack: no role builds
    r = run(pol, led, board, forge, 11)
    assert r.unmerged == ["wx/api#22: a required check is red at aaaaaaa: check: failure at step `test`; log tail: "
                          "LINT: cancelled | TESTS: failure; `lint` cancelled (time limit) at step `Run lint`; log "
                          "tail: error: exceeded the maximum execution time of 15 minutes.; `tests (2/2)` failure at "
                          "step `Run tests`; log tail: FAILED tests/test_z.py | token=[redacted:github-token]; `pages` "
                          "cancelled; log not readable"]


def test_a_red_check_with_no_agent_that_may_build_is_named_in_the_pass_once(pol):
    board, forge, led = Board(), Logs(), SQLiteLedger()    # the default pack: no role builds
    forge.pr(22, 1, A)
    forge.red[A] = ["ci: failure"]
    forge.logs["ci"] = (["test"], "1 failed")
    r = run(pol, led, board, forge, 10)
    assert board.woken == [] and r.unmerged == [
        "wx/api#22: a required check is red at aaaaaaa: ci: failure at step `test`; log tail: 1 failed"]
    assert run(pol, led, board, forge, 11).unmerged == []


# --- one fresh run before a red is told (STK-3609) --------------------------------------------------------------------
D = "d" * 40


class Fresh(Logs):
    """The forge with the GitHub Actions run behind each red check (`runs`: sha -> {check: run}), whose failed jobs it
    runs again (`reruns`), as GitHub's `red_runs` and `rerun_failed` do. `turned_away`: GitHub refuses the re-run."""
    capabilities = Logs.capabilities | {"rerun_failed"}

    def __init__(self) -> None:
        super().__init__()
        self.runs: dict[str, dict[str, int]] = {}
        self.reruns: list[int] = []
        self.turned_away = False

    def red_runs(self, repo, sha, names):
        return sorted({run for n, run in self.runs.get(sha, {}).items() if n in names})

    def rerun_failed(self, repo, run):
        if not self.writes:
            raise WritesOff("fake-git", "git")
        if self.turned_away:
            raise NotStarted("fake-git", repo, f"GitHub turned the re-run of run {run}'s failed jobs away")
        self.reruns.append(run)


def fresh_rows(led) -> list[str]:
    return [x.reason for x in led.transitions("git:wx/api#22") if x.rule == "integrator.fresh"]


def test_a_red_change_behind_a_main_it_merges_with_is_brought_up_to_date_once_and_the_new_head_keeps_its_reruns(pol):
    """STK-3608: #234 sat red for 36 hours on a red main had fixed since, merging cleanly with it, until an agent merged
    main by hand. A change red at its head, behind a main it merges with cleanly and not red on main, is brought up to
    date once and its Lander is not told at that head. STK-4843: mandately#603's one fresh run went on that update and
    it sat red 4.5 hours on a flaky test. The head the update made is never brought up to date again, however far main
    moves, but its failed jobs run again up to twice (`change.reruns`) before the Lander hears its red."""
    board, forge, led = Builders(), Fresh(), SQLiteLedger()
    forge.pr(22, 1, A)
    forge.red[A], forge.runs[A] = ["ci: failure"], {"ci": 7}
    forge.behind.add(A)
    r = run_lander(pol, led, board, forge, 10)
    assert forge.updates == [(22, A)] and forge.reruns == [] and board.woken == [] and r.unmerged == []
    assert fresh_rows(led) == ["Red at aaaaaaa in ci, and behind its base: brought up to date for a fresh run before "
                               "its agent is told. The new commit gets its own re-runs."]
    assert [x.rule for x in led.transitions("git:wx/api#22") if x.rule == "integrator.red"] == []

    forge.push(22, 11, C)                                   # GitHub's update: the fresh run, red again
    forge.red[C], forge.runs[C] = ["ci: failure"], {"ci": 8}
    forge.behind.add(C)                                     # and main moved on again
    run_lander(pol, led, board, forge, 12)
    assert forge.updates == [(22, A)] and forge.reruns == [8] and board.woken == []
    assert fresh_rows(led)[-1] == ("Red at ccccccc in ci, on the commit an update made: the failed jobs of run 8 run "
                                   "again (1 of 2 for this commit) before its agent is told. A red on that run is run "
                                   "again once more.")
    run_lander(pol, led, board, forge, 13)                  # red again: the second re-run
    assert forge.reruns == [8, 8] and board.woken == []
    assert fresh_rows(led)[-1].endswith("(2 of 2 for this commit) before its agent is told. A red on that run goes to "
                                        "the agent.")
    run_lander(pol, led, board, forge, 14)                  # red a third time: the Lander hears it, once
    assert [(ref, who) for ref, who, _ in board.woken] == [("WX-22", LANDER.id)]
    assert board.woken[0][2].startswith("wx/api#22 has a required check that is red at `" + C + "`:\n- ci: failure")
    run_lander(pol, led, board, forge, 15)
    assert len(board.woken) == 1 and forge.updates == [(22, A)] and forge.reruns == [8, 8] and len(fresh_rows(led)) == 3
    forge.red[C] = []
    run_lander(pol, led, board, forge, 16)
    assert forge.merged == [(22, C)]


def test_a_red_change_not_behind_runs_its_failed_jobs_again_twice_per_head_then_its_lander_hears(pol):
    """Not behind its base: the failed jobs of the runs behind its red checks run again up to twice at that head
    (lifecycle.yml `change.reruns`, STK-4843). Red again after the second goes to the Lander, with no third; a new
    commit of the agent's is a new head and gets its own."""
    board, forge, led = Builders(), Fresh(), SQLiteLedger()
    forge.pr(22, 1, A)
    forge.red[A], forge.runs[A] = ["check: failure", "lint: failure"], {"check": 77, "lint": 77}
    run_lander(pol, led, board, forge, 10)
    assert forge.reruns == [77] and forge.updates == [] and board.woken == []
    assert fresh_rows(led) == ["Red at aaaaaaa in check, lint, and not behind its base: the failed jobs of run 77 run "
                               "again (1 of 2 for this commit) before its agent is told. A red on that run is run "
                               "again once more."]
    forge.red[A] = ["check: pending"]                       # the re-run goes
    run_lander(pol, led, board, forge, 11)
    assert board.woken == [] and forge.reruns == [77]
    forge.red[A] = ["check: failure"]                       # and comes back red: the second re-run
    run_lander(pol, led, board, forge, 12)
    assert board.woken == [] and forge.reruns == [77, 77] and len(fresh_rows(led)) == 2
    run_lander(pol, led, board, forge, 13)                  # red after the second: the Lander hears it
    assert [(ref, who) for ref, who, _ in board.woken] == [("WX-22", LANDER.id)] and forge.reruns == [77, 77]
    run_lander(pol, led, board, forge, 14)
    assert len(board.woken) == 1 and forge.reruns == [77, 77]

    forge.push(22, 15, D)                                   # the Lander's fix, red too
    forge.red[D], forge.runs[D] = ["check: failure"], {"check": 78}
    run_lander(pol, led, board, forge, 16)
    assert forge.reruns == [77, 77, 78] and len(board.woken) == 1
    forge.red[D] = []
    run_lander(pol, led, board, forge, 17)
    assert forge.merged == [(22, D)]


def test_change_reruns_sets_the_cap_and_0_tells_the_lander_at_once(pol, tmp_path):
    d = tmp_path / ".mandately"
    (d / "lifecycle.yml").write_text((d / "lifecycle.yml").read_text().replace("reruns: 2", "reruns: 0"))
    off = policy.load(d)
    assert pol.reruns == 2 and off.reruns == 0
    board, forge, led = Builders(), Fresh(), SQLiteLedger()
    forge.pr(22, 1, A)
    forge.red[A], forge.runs[A] = ["ci: failure"], {"ci": 7}
    run_lander(off, led, board, forge, 10)
    assert forge.reruns == [] and [who for _, who, _ in board.woken] == [LANDER.id]
    (d / "lifecycle.yml").write_text((d / "lifecycle.yml").read_text().replace("reruns: 0", "reruns: -1"))
    with pytest.raises(policy.PolicyError, match="change.reruns is a whole number"):
        policy.load(d)


def rerun_tool(pol, led, key: str = "WX-22", **args):
    """The `rerun` tool's call, on the watch's ledger `led`, from a run of the Lander's on `key`."""
    from mandately.core import tools

    class Run:
        def current_run(self, issue, env):
            return LANDER

    ctx = tools.Context(policy=pol, board=Run(), on=True, ledger=led, now=at(20))
    return tools._rerun(ctx, {"issue": key, **args})


def test_an_agents_rerun_ask_is_honoured_within_the_cap_and_refused_once_it_is_spent(pol, tmp_path):
    """STK-4794: mandately#603 sat red on a flaky test, and the Lander, which could not ask for a re-run, filed a step
    for a person. Its `rerun` tool asks the Integrator instead: honoured on the next pass while the commit has re-runs
    left, recorded on the land row, and refused once they are spent, by the tool and by the Integrator alike. A red
    that comes back on an asked run is told again at the same head, as the tool says (the Conductor's review of
    dc57474d, 9)."""
    d = tmp_path / ".mandately"
    (d / "lifecycle.yml").write_text((d / "lifecycle.yml").read_text().replace("red_retry: true", "red_retry: false"))
    from mandately.core import tools
    told = policy.load(d)                                   # no re-run of the Integrator's own: the agent hears at once
    board, forge, led = Builders(), Fresh(), SQLiteLedger()
    forge.pr(22, 1, A)
    forge.red[A], forge.runs[A] = ["ci: failure"], {"ci": 7}
    run_lander(told, led, board, forge, 10)
    assert forge.reruns == [] and [who for _, who, _ in board.woken] == [LANDER.id]

    got = rerun_tool(told, led)
    assert got.data == {"issue": "WX-22", "change": "wx/api#22", "sha": A, "rerun": 1, "of": 2}
    assert got.text.startswith("Asked: the Integrator runs the failed jobs of wx/api#22 at aaaaaaa again")
    run_lander(told, led, board, forge, 11)
    assert forge.reruns == [7] and len(board.woken) == 1
    assert fresh_rows(led) == ["Red at aaaaaaa in ci, on " + told.person(LANDER.id) + "'s ask: the failed jobs of run 7 "
                               "run again (1 of 2 for this commit). "]
    run_lander(told, led, board, forge, 12)                 # the asked run comes back red: told again, same head
    assert forge.reruns == [7] and [who for _, who, _ in board.woken] == [LANDER.id, LANDER.id]
    assert len([x for x in led.transitions("git:wx/api#22") if x.rule == "integrator.red"]) == 2
    run_lander(told, led, board, forge, 13)                 # the ask is taken once, and the red told once
    assert forge.reruns == [7] and len(board.woken) == 2

    rerun_tool(told, led)
    run_lander(told, led, board, forge, 14)
    assert forge.reruns == [7, 7]
    with pytest.raises(tools.Refused, match="ran again 2 time\\(s\\), and your rules allow 2 a commit"):
        rerun_tool(told, led)
    run_lander(told, led, board, forge, 15)                 # red after the second: told a third time
    assert len(board.woken) == 3
    led.set_mark("rerun-ask:wx/api#22", json.dumps({"sha": A, "by": "Lander"}))     # an ask past the cap, as kept
    run_lander(told, led, board, forge, 16)
    assert forge.reruns == [7, 7] and len(board.woken) == 3
    [refused] = [x for x in led.transitions("git:wx/api#22") if x.rule == "integrator.rerun"]
    assert refused.verdict == "refuse" and refused.reason.startswith("Lander asked for the failed jobs at aaaaaaa to run "
                                                                     "again, and this commit's 2 re-run(s) are spent")

    forge.push(22, 17, D)                                   # an ask at a head that is gone is dropped
    led.set_mark("rerun-ask:wx/api#22", json.dumps({"sha": A, "by": "Lander"}))
    forge.red[D], forge.runs[D] = ["ci: failure"], {"ci": 9}
    run_lander(told, led, board, forge, 18)                 # its red is told first, then the old ask dropped
    run_lander(told, led, board, forge, 19)
    assert forge.reruns == [7, 7] and led.marks("rerun-ask:") == {} and len(board.woken) == 4


def test_the_rerun_tool_names_the_change_and_refuses_without_one_or_a_ledger(pol):
    from mandately.core import tools
    led = SQLiteLedger()
    with pytest.raises(tools.Refused, match="WX-22 has no open change"):
        rerun_tool(pol, led)
    for n in (22, 23):
        led.put(Row(id=f"git:wx/api#{n}", kind="land", state="open", opened=at(1), updated=at(1),
                    data={"issue": "WX-22", "head_sha": A}))
    with pytest.raises(tools.Refused, match=r"2 open changes \(wx/api#22, wx/api#23\): name one in `change`"):
        rerun_tool(pol, led)
    assert rerun_tool(pol, led, change="wx/api#23").data["change"] == "wx/api#23"
    ctx = tools.Context(policy=pol, board=None, on=True, ledger=None, no_ledger="no ledger here")
    with pytest.raises(tools.Refused, match="no ledger here"):
        tools._rerun(ctx, {"issue": "WX-22"})

    class Container:                            # the Lander's run where agents run: the board, and no ledger (STK-4971)
        def __init__(self) -> None:
            self.posted: list[tuple[str, str]] = []

        def current_run(self, issue, env):
            return LANDER

        def comment(self, ref, text, mention=()):
            self.posted.append((ref, text))
            return f"c{len(self.posted)}"

    run = Container()
    led.set_mark("rerun-ask:wx/api#23", None)  # the ask above, taken
    got = tools._rerun(tools.Context(policy=pol, board=run, on=True, ledger=None, no_ledger="no ledger here"),
                       {"issue": "WX-22", "change": "wx/api#23"})
    assert got.data["sent"] == "rerun" and led.marks("rerun-ask:") == {}      # sent: the watch's ledger takes it
    e = Event("board", "issue.comment", at(21), "WX-22", LANDER, {"text": run.posted[0][1]}, id="WX-22:c1")
    assert tools.heard(e, engine.apply(e, pol, led), pol, led)
    assert tools.answer(run, pol, led, None, None, at(22)) == []
    assert json.loads(led.marks("rerun-ask:")["rerun-ask:wx/api#23"])["sha"] == A
    assert run.posted[-1][1].startswith("Mandately's watch ran Lander's `rerun` from the comment above. Asked: the "
                                        "Integrator runs the failed jobs of wx/api#23")


def test_a_red_change_in_conflict_with_main_is_told_at_once_and_opens_no_recovery_job(pol):
    board, forge, led = Builders(), Fresh(), SQLiteLedger()
    forge.pr(22, 1, A)
    forge.red[A], forge.runs[A] = ["ci: failure"], {"ci": 7}
    forge.conflict[A] = ["src/x.py"]
    run_lander(pol, led, board, forge, 10)
    assert forge.updates == [] and forge.reruns == [] and fresh_rows(led) == []
    assert [(ref, who) for ref, who, _ in board.woken] == [("WX-22", LANDER.id)]
    assert board.woken[0][2].startswith("wx/api#22 has a required check that is red at `" + A + "`")
    assert [x.rule for x in led.transitions("git:wx/api#22") if x.rule == "integrator.recovery"] == []


def test_a_re_run_github_turns_away_tells_the_lander_at_once_and_says_why_in_the_pass(pol):
    board, forge, led = Builders(), Fresh(), SQLiteLedger()
    forge.pr(22, 1, A)
    forge.red[A], forge.runs[A], forge.turned_away = ["ci: failure"], {"ci": 7}, True
    r = run_lander(pol, led, board, forge, 10)
    assert [who for _, who, _ in board.woken] == [LANDER.id] and fresh_rows(led) == []
    assert r.unmerged == ["wx/api#22: could not run the failed jobs of run 7 again: fake-git: the deploy of wx/api did "
                          "not start: GitHub turned the re-run of run 7's failed jobs away"]


class NoActions(Fresh):
    """GitHub turns every re-run away as it does for an App without `actions: write` (STK-3979)."""

    def rerun_failed(self, repo, run):
        self.reruns.append(-run)
        raise Unpermitted("fake-git", f"the re-run of {repo}'s run {run}", "actions: write",
                          f"GitHub turned the re-run of run {run}'s failed jobs away: it needs write access to actions",
                          how=[f"gh run rerun {run} --failed --repo {repo}"],
                          url=f"https://github.com/{repo}/actions/runs/{run}")


def test_stk_4125_a_re_run_the_app_may_not_make_asks_a_person_once_and_the_change_waits_for_their_run(pol):
    """STK-3979: the Integrator's App had no `actions: write`, and the re-run of mandately#450's failed jobs waited 4.5
    hours for someone to notice. A re-run turned away for a permission is a person's: asked once, with the run's page
    and the command, and the change waits for their run; a red that comes back after it goes to the Lander."""
    board, forge, led = Builders(), NoActions(), SQLiteLedger()
    forge.pr(22, 1, A)
    forge.red[A], forge.runs[A] = ["ci: failure"], {"ci": 7}
    r = run_lander(pol, led, board, forge, 10)
    assert forge.reruns == [-7] and board.woken == [] and r.unmerged == []
    [(ref, text, mention)] = [c for c in board.comments if c[1].startswith("ASK")]
    assert ref == "WX-22" and mention == (ANN.id,)
    assert text.startswith("ASK (decide): Run the failed jobs of run 7 on wx/api#22 again: the git connection may not "
                           "re-run CI.\nwx/api#22 is red at aaaaaaa in ci, and GitHub turned the re-run of run 7's "
                           "failed jobs away: it needs write access to actions.")
    assert "Where: https://github.com/wx/api/actions/runs/7\n```\ngh run rerun 7 --failed --repo wx/api\n```" in text
    assert fresh_rows(led) == ["Red at aaaaaaa in ci, and not behind its base: the git connection may not run the "
                               "failed jobs of run 7 again, so a person is asked to, once. A red on that run goes to "
                               "the agent."]
    for n in (11, 12):                                      # still red at the old run: it waits for the person's
        run_lander(pol, led, board, forge, n)
    assert forge.reruns == [-7] and board.woken == [] and len([c for c in board.comments if c[1].startswith("ASK")]) == 1
    forge.red[A] = ["ci: pending"]                          # the person's re-run goes
    run_lander(pol, led, board, forge, 13)
    forge.red[A] = ["ci: failure"]                          # and comes back red: the Lander hears it, once
    run_lander(pol, led, board, forge, 14)
    run_lander(pol, led, board, forge, 15)
    assert [(ref, who) for ref, who, _ in board.woken] == [("WX-22", LANDER.id)] and forge.reruns == [-7]


def test_stk_4125_a_re_run_the_app_may_not_make_with_asks_off_tells_the_lander_as_before(pol):
    from mandately.core import integrator
    board, forge, led = Builders(), NoActions(), SQLiteLedger()
    c = {"ref": "wx/api#22", "repo": "wx/api", "number": 22, "sha": A, "issue": "WX-22", "issue_from": "title"}
    forge.pr(22, 1, A)
    forge.runs[A] = {"ci": 7}
    res = integrator.Result()
    assert integrator._fresh(c, ["ci: failure"], {}, forge, pol, led, at(10), res, None) is False
    assert res.failed == ["wx/api#22: could not run the failed jobs of run 7 again: fake-git: the re-run of wx/api's run "
                          "7 was turned away: GitHub turned the re-run of run 7's failed jobs away: it needs write "
                          "access to actions"]
    assert list(led.rows(kind="ask")) == []


class Going(Fresh):
    """GitHub turns the re-run away while `going` holds, as it does for a run that still goes (STK-4870)."""

    def __init__(self) -> None:
        super().__init__()
        self.going = True

    def rerun_failed(self, repo, run):
        if self.going:
            self.reruns.append(-run)
            raise NotStarted("fake-git", repo, f"run {run} is still going, so GitHub runs its failed jobs again only "
                             "once it has ended: HTTP 403 {\"message\":\"This workflow is already running\"}",
                             kind=RUN_GOING)
        super().rerun_failed(repo, run)


def test_stk_4870_a_re_run_of_a_run_still_going_asks_nobody_counts_nothing_and_runs_once_it_has_ended(pol):
    """STK-4455, STK-4870: GitHub's 403 "This workflow is already running" was read as a missing `actions: write`,
    and a person was asked to re-run a run that was going. It is a wait: nobody is asked, the Lander is not told, no
    re-run is counted against `change.reruns`, and a later pass runs the failed jobs again once the run has ended."""
    board, forge, led = Builders(), Going(), SQLiteLedger()
    forge.pr(22, 1, A)
    forge.red[A], forge.runs[A] = ["ci: failure"], {"ci": 7}
    for n in (10, 11):
        r = run_lander(pol, led, board, forge, n)
        assert board.woken == [] and r.unmerged == [] and fresh_rows(led) == []
    assert forge.reruns == [-7, -7] and list(led.rows(kind="ask")) == []
    assert [c for c in board.comments if c[1].startswith("ASK")] == []
    forge.going = False                                     # the run has ended: its failed jobs run again
    run_lander(pol, led, board, forge, 12)
    assert forge.reruns == [-7, -7, 7] and board.woken == []
    assert fresh_rows(led) == ["Red at aaaaaaa in ci, and not behind its base: the failed jobs of run 7 run again (1 "
                               "of 2 for this commit) before its agent is told. A red on that run is run again once "
                               "more."]


def test_a_persons_own_red_change_gets_no_fresh_run_and_red_retry_false_tells_the_lander_at_once(pol, tmp_path):
    board, forge, led = Builders(), Fresh(), SQLiteLedger()
    forge.pr(22, 1, A)
    forge.open[22]["author"] = ANN                          # ann's own change: she reads her own CI
    forge.red[A], forge.runs[A] = ["ci: failure"], {"ci": 7}
    forge.behind.add(A)
    run_lander(pol, led, board, forge, 10)
    assert forge.updates == [] and forge.reruns == [] and board.woken == [] and fresh_rows(led) == []

    d = tmp_path / ".mandately"
    (d / "lifecycle.yml").write_text((d / "lifecycle.yml").read_text().replace("red_retry: true", "red_retry: false"))
    off = policy.load(d)
    assert pol.red_retry is True and off.red_retry is False
    board, forge, led = Builders(), Fresh(), SQLiteLedger()
    forge.pr(22, 1, A)
    forge.red[A], forge.runs[A] = ["ci: failure"], {"ci": 7}
    forge.behind.add(A)
    run_lander(off, led, board, forge, 10)
    assert forge.updates == [] and forge.reruns == [] and [who for _, who, _ in board.woken] == [LANDER.id]

    (d / "lifecycle.yml").write_text((d / "lifecycle.yml").read_text().replace("red_retry: false", "red_retry: soon"))
    with pytest.raises(policy.PolicyError, match="change.red_retry is true or false"):
        policy.load(d)


def test_the_preview_keeps_a_re_run_of_failed_jobs_and_sends_nothing():
    from mandately.core import adoption
    forge = Fresh()
    kept = adoption.Kept(forge, "git")
    assert kept.rerun_failed("wx/api", 77) is None and forge.reruns == []
    assert [(w.connection, w.write, w.ref) for w in kept.kept] == [("git", "rerun_failed", "wx/api")]


def land_with(board: Board, issue: str, others: str) -> None:
    """The board's `issue` carries metadata `land_with: <others>` from its filing."""
    next(e for e in board.said if e.ref == issue).data["metadata"] = {"land_with": others}


def test_changes_that_land_together_merge_only_once_each_has_passed(pol):
    board, forge, led = Board(), Forge(), SQLiteLedger()
    land_with(board, "WX-22", "wx-21")                      # either side may name it, in any case
    forge.pr(22, 1, A)                                      # WX-22, class D: passes alone
    r = run(pol, led, board, forge, 10)
    assert forge.statuses == [(A, "success")] and forge.merged == [] and r.unmerged == []
    t = [x.reason for x in led.transitions("git:wx/api#22") if x.rule == "integrator.land_with"]
    assert t == ["Passed at aaaaaaa, and waits to land with its set: WX-21 has no change open or merged."]
    assert led.get("git:wx/api#22").data["judged"]["waits"] == {
        "why": "land_set", "detail": "WX-21 has no change open or merged", "since": at(10).isoformat()}  # STK-3700

    forge.pr(21, 11, B, issue="WX-21")                      # WX-21, class C: waits for a go
    run(pol, led, board, forge, 12)
    assert forge.merged == []
    assert len([x for x in led.transitions("git:wx/api#22") if x.rule == "integrator.land_with"]) == 1   # per head
    board.say(13, "go")
    forge.red[B] = ["ci: pending"]
    run(pol, led, board, forge, 14)
    assert forge.merged == []                               # WX-21 passed, its checks still run: the set waits
    forge.red = {}
    run(pol, led, board, forge, 15)
    assert forge.merged == [(22, A)]                        # in the order they passed, one in wx/api a pass
    run(pol, led, board, forge, 16)
    assert forge.merged == [(22, A), (21, B)]


def test_a_set_whose_other_change_merged_already_lands_the_rest(pol):
    board, forge, led = Board(), Forge(), SQLiteLedger()
    land_with(board, "WX-21", "WX-22, WX-404")              # WX-404 is no issue the ledger holds: it waits too
    forge.landed(5, 1, N, "WX-22")
    forge.pr(21, 2, B, issue="WX-21")
    board.say(3, "go")
    run(pol, led, board, forge, 10)
    assert forge.merged == []
    assert [x.reason for x in led.transitions("git:wx/api#21") if x.rule == "integrator.land_with"] == [
        "Passed at bbbbbbb, and waits to land with its set: WX-404 has no change open or merged."]
    land_with(board, "WX-21", "WX-22")
    board.said.append(Event("board", "issue.updated", at(11), "WX-21", ANN, {"metadata": {"land_with": "WX-22"}},
                            id="b:meta"))
    run(pol, led, board, forge, 12)
    assert forge.merged == [(21, B)]


# --- the Shipper ------------------------------------------------------------------------------------------------------
def merged_c(forge: Forge) -> None:
    """WX-21's change, class C, merged at minute 5 as commit M."""
    forge.pr(21, 1, A, issue="WX-21")
    forge.landed(21, 5, M, "WX-21")


def test_a_holders_ship_dispatches_once_and_the_deploy_is_one_ship_row(pol):
    board, forge, led = Board(), Forge(), SQLiteLedger()
    merged_c(forge)
    board.say(6, "ship")
    r = run(pol, led, board, forge, 10)
    assert forge.deploys == ["wx/api"] and r.shipped == 1
    said = [x for x in led.transitions("board:WX-21") if x.rule == "shipper.dispatched"]
    assert [x.reason for x in said] == ["Started the deploy of wx/api at 1111111 (deploy.yml) for ann's `ship`: "
                                        "1 request and 1 change."]
    assert run(pol, led, board, forge, 11).shipped == 0 and forge.deploys == ["wx/api"]     # never twice

    forge.deployed(1, 13, M, began=11)
    run(pol, led, board, forge, 15)
    ships = deploys(led)
    assert len(ships) == 1 and ships[0].outcome == "success" and ships[0].data["sha"] == M
    shipped = ships[0].data["shipped"]
    assert shipped["requests"] == [{"key": "WX-21", "class": "C", "ship_by": "ann"}]
    assert shipped["changes"] == ["wx/api#21"] and shipped["sha"] == M and shipped["workflow"] == "deploy.yml"
    assert shipped["word"] == {"by": "ann", "at": at(6).isoformat(), "issue": "WX-21", "event": "b:6"}
    recorded = [x for x in led.transitions(ships[0].id) if x.rule == "shipper.recorded"]
    assert [x.reason for x in recorded] == [f"Carried 1 request and 1 change for ann's `ship` on WX-21 at "
                                            f"{at(6).isoformat()}: success at 1111111."]
    assert {k for k in ships[0].data if k != "shipped"} == {"repo", "environment", "sha", "state", "via"}

    board.say(16, "ship")                                   # shipped already: one reply, no deploy
    run(pol, led, board, forge, 20)
    run(pol, led, board, forge, 21)
    assert forge.deploys == ["wx/api"]
    assert board.comments == [("WX-21", "Nothing to ship for WX-21: none of its changes merged since the last deploy, "
                                        "so no deploy started.", ())]


@pytest.mark.parametrize("who", [CLAUDE, BEA])
def test_an_agents_or_a_non_holders_ship_dispatches_nothing(pol, who):
    board, forge, led = Board(), Forge(), SQLiteLedger()
    merged_c(forge)
    board.say(6, "ship", who)
    r = run(pol, led, board, forge, 10)
    assert forge.deploys == [] and r.shipped == 0 and board.comments == []
    assert [x.verdict for x in led.transitions("board:WX-21") if x.rule == "command.ship"] == ["refuse"]
    assert led.marks("ship:") == {}


def test_a_deploy_that_carries_a_class_c_request_without_its_ship_waits_and_asks(pol):
    board, forge, led = Board(), Forge(), SQLiteLedger()
    merged_c(forge)
    forge.pr(22, 2, B)
    forge.landed(22, 6, N, "WX-22")                         # WX-22, class D, ships alone
    board.say(7, "ship", CY, ref="WX-22")                   # carries WX-21 too, which has no ship
    r = run(pol, led, board, forge, 10)
    assert forge.deploys == [] and r.shipped == 0
    assert len(board.comments) == 1
    ref, text, mention = board.comments[0]
    assert ref == "WX-22" and list(mention) == ["ann"]          # one of the two who may ship (STK-3354)
    text, _, details = text.partition("\n\nDetails: ")
    assert text == (
        "ASK (ship): The deploy of wx/api waits for a `ship`: 1 request.\n"
        "It carries WX-21, which has no `ship` since its changes merged. A deploy that carries class C work waits for "
        f"a `ship` from a person who holds `ship`, given after its changes merged. (classes.C.ship@{pol.version[:8]})"
        "\n\nOptions:\n- `ship all`: the deploy of wx/api starts, with all the merged work that waits when you answer "
        "(recommended)\n"
        "- `hold`: nothing is deployed until someone says otherwise\n\n"
        "If no answer: nothing is deployed to wx/api; the merged changes wait.\nReply: `ship all` or `hold`.")
    assert details.startswith("What this `ship` deploys, as the ledger read at 16 November 09:10 UTC:\n- The train: "
                              "1 request and 1 change: WX-21, class C.\n")         # the ship summary (STK-4844)
    run(pol, led, board, forge, 11)
    assert len(board.comments) == 1 and forge.deploys == []                 # one ask

    board.say(12, "ship WX-21", ANN, ref="WX-22")           # naming it, the narrower reply, still answers
    run(pol, led, board, forge, 15)
    assert forge.deploys == ["wx/api"]
    ask = [row for row in led.rows(kind="ask")]
    assert [(a.state, a.data.get("word")) for a in ask] == [("answered", "ship")]


def with_dl23(board: Board) -> Board:
    """WX-23, a second class C request, beside WX-21."""
    board.said.append(Event("board", "issue.created", T0, "WX-23", ANN,
                            {"status": "todo", "title": "WX-23", "labels": ["impact-c"],
                             "consent_block": "scope: wx/api:src/\\*\nkeys: none"}, id="b:WX-23"))
    return board


def ship_asks(led) -> list[tuple[str, str]]:
    """Each ship ask's state and the requests it named (its reply is `ship all`, STK-3326)."""
    return sorted((a.state, " ".join(a.data.get("named") or [])) for a in led.rows(kind="ask")
                  if a.data.get("recommended") == shipper.EVERY)


def test_one_ship_ask_per_range_that_stands_while_a_deploy_or_a_code_change_moves_it(pol, with_ship):
    """One ask per range, keyed by what runs and the code a deploy would carry (STK-3042 B41). A deploy that came back
    since, or a code change that merged, moves the key, and the ask stands: its reply, `ship all`, ships what waits when
    it is answered, so nothing is posted again (STK-3326: STK-3182's ask was posted 14 times on 12 November 2026, once
    per move). The Shipper starts no deploy for an ask: a person's `ship` does."""
    pol = with_ship("never_deploys:\n  match: ['^docs/', '\\.md$']\n")
    board, forge, led = with_dl23(Board()), Forge(), SQLiteLedger()
    merged_c(forge)                                         # WX-21, class C, merged at minute 5
    forge.pr(22, 2, B)
    forge.landed(22, 6.5, N, "WX-22")                       # WX-22, class D, ships alone
    forge.pr(23, 3, C, issue="WX-23")
    forge.landed(23, 7, G, "WX-23")                         # WX-23, class C
    board.say(8, "ship", CY, ref="WX-22")
    run(pol, led, board, forge, 10)
    assert ship_asks(led) == [("open", "WX-21 WX-23")] and len(board.comments) == 1

    forge.deployed(1, 11, M, began=6)                       # began after WX-21 merged, before WX-23 did
    run(pol, led, board, forge, 12)
    forge.landed(24, 14, "4" * 40, "WX-22", paths=("docs/deploy.md",))     # docs: no code joined
    forge.landed(25, 16, "5" * 40, "WX-22")                 # code joined the range
    run(pol, led, board, forge, 17)
    run(pol, led, board, forge, 18)
    assert ship_asks(led) == [("open", "WX-21 WX-23")] and len(board.comments) == 1 and forge.deploys == []

    board.say(19, "ship all", ANN, ref="WX-22")             # the reply to the ask that stands
    run(pol, led, board, forge, 20)
    assert forge.deploys == ["wx/api"] and ship_asks(led) == [("answered", "WX-21 WX-23")]


def test_with_asks_again_departure_a_moved_ship_ask_closes_and_nothing_is_posted_until_the_departure(pol, with_ship):
    """ship.yml `asks_again: departure` (STK-3042 B64: STK-3182's ask was posted 16 times in a day, once for each code
    change that merged): a ship ask whose range moved closes and none takes its place, as the control plane's train
    members never asked on their own (tools/shipper.py 519-521); the team's departure names what waits. The default
    is `change`, the test above."""
    pol = with_ship("asks_again: departure\n")
    board, forge, led = with_dl23(Board()), Forge(), SQLiteLedger()
    merged_c(forge)
    forge.pr(22, 2, B)
    forge.landed(22, 6.5, N, "WX-22")
    forge.pr(23, 3, C, issue="WX-23")
    forge.landed(23, 7, G, "WX-23")
    board.say(8, "ship", CY, ref="WX-22")
    run(pol, led, board, forge, 10)
    assert ship_asks(led) == [("open", "WX-21 WX-23")] and len(board.comments) == 1
    forge.landed(25, 11, "5" * 40, "WX-22")                 # code joined the range
    run(pol, led, board, forge, 12)
    run(pol, led, board, forge, 13)
    assert ship_asks(led) == [("moved", "WX-21 WX-23")] and len(board.comments) == 1
    (moved,) = led.rows(kind="ask")
    assert [t.reason for t in led.transitions(moved.id) if t.rule == "ask.moved"] == [
        "What a deploy of wx/api carries changed since this ask. Asked again by the next departure, which names what "
        "waits: WX-21 and WX-23."]


def test_ship_yml_asks_again_is_change_or_departure(with_ship):
    assert with_ship("never_deploys:\n  match: ['^docs/']\n").ship["asks_again"] == "change"
    with pytest.raises(policy.PolicyError, match="asks_again is one of change, departure, not `daily`"):
        with_ship("asks_again: daily\n")


def test_an_ask_from_before_ship_all_is_asked_again_once_with_ship_all(pol):
    """An ask a Mandately before STK-3326 raised named keys in its reply, and one before B41 kept no key: the first pass
    asks it again once, for the range it has now, with `ship all`."""
    board, forge, led = Board(), Forge(), SQLiteLedger()
    merged_c(forge)
    forge.pr(22, 2, B)
    forge.landed(22, 5.5, N, "WX-22")
    board.say(6, "ship", CY, ref="WX-22")
    run(pol, led, board, forge, 10)
    (ask,) = led.rows(kind="ask")
    del ask.data["ship_key"], ask.data["named"]
    ask.data["recommended"] = "ship WX-21"
    led.put(ask)
    run(pol, led, board, forge, 11)
    run(pol, led, board, forge, 12)
    assert sorted((a.state, a.data["recommended"]) for a in led.rows(kind="ask")) == [
        ("moved", "ship WX-21"), ("open", "ship all")] and len(board.comments) == 2


# An open ship ask closes, with one settled line, once nothing in it still needs a reply: either everything it asked
# about shipped (a deploy by hand took it all), or none of its requests waits for a `ship` any more. Each: when WX-22
# landed, when `ship` was said, the deploy that settled it (sha, began), how many passes it takes to read as moved, the
# settled line, and whether a further `ship` still dispatches (the "none waits" case needs no more words to deploy).
SETTLED = (
    ("everything it asked about shipped", 5.5, 6, N, 9, 1,
     "The ask for a `ship` on WX-21 is settled: everything it asked about has shipped, and nothing waits to deploy "
     "on wx/api.", False),
    ("none of its requests waits any more", 7, 8, M, 6, 2,
     "The ask for a `ship` on WX-21 is settled: none of the requests a deploy of wx/api carries waits for a `ship` "
     "now. A `ship` deploys it without further words.", True),
)


@pytest.mark.parametrize("name, landed_at, said_at, deploy_sha, began, passes, settled, ships_again",
                         SETTLED, ids=[row[0] for row in SETTLED])
def test_a_ship_ask_settles_and_closes_with_one_line(pol, name, landed_at, said_at, deploy_sha, began, passes, settled,
                                                     ships_again):
    board, forge, led = Board(), Forge(), SQLiteLedger()
    merged_c(forge)
    forge.pr(22, 2, B)
    forge.landed(22, landed_at, N, "WX-22")
    board.say(said_at, "ship", CY, ref="WX-22")
    run(pol, led, board, forge, 10)
    assert ship_asks(led) == [("open", "WX-21")]
    forge.deployed(1, 11, deploy_sha, began=began)
    for i in range(passes):
        run(pol, led, board, forge, 12 + i)
    assert ship_asks(led) == [("moved", "WX-21")]
    assert board.comments[1:] == [("WX-22", settled, ())]
    if ships_again:
        assert forge.deploys == []
        board.say(14, "ship", CY, ref="WX-22")          # a person's next `ship` is what deploys
        run(pol, led, board, forge, 16)
        assert forge.deploys == ["wx/api"]


@pytest.mark.parametrize("issue, where", [("WX-22", "body"), (None, None)])
def test_a_change_whose_title_and_branch_name_no_issue_is_its_own_request_at_its_class(pol, issue, where):
    """Its description naming WX-22 (class D, ships alone) makes it no part of WX-22: anyone can write a key there. It
    and a change that names no issue are judged at their own class, the default C, and wait for a `ship` naming them."""
    board, forge, led = Board(), Forge(), SQLiteLedger()
    forge.pr(23, 1, A, issue=issue, where=where)
    forge.landed(23, 5, M, issue, where)
    board.say(6, "ship", CY, ref="WX-22")                   # WX-22 has no change of its own: nothing to ship
    run(pol, led, board, forge, 10)
    assert forge.deploys == [] and board.comments == [
        ("WX-22", "Nothing to ship for WX-22: none of its changes merged since the last deploy, so no deploy started.",
         ())]
    row = led.get("git:wx/api#23")
    assert row.impact == "C" and "issue" not in row.data and row.refs == ([f"board:{issue}"] if issue else [])

    forge.pr(22, 11, B)
    forge.landed(22, 12, N, "WX-22")
    board.say(13, "ship", CY, ref="WX-22")                  # now it carries #23 too, which has no ship
    run(pol, led, board, forge, 15)
    assert forge.deploys == [] and len(board.comments) == 2
    ref, text, mention = board.comments[1]
    assert ref == "WX-22" and list(mention) == ["ann"]          # one of the two who may ship (STK-3354)
    assert text.startswith("ASK (ship): The deploy of wx/api waits for a `ship`: 1 request.\n"
                           "It carries wx/api#23, which has no `ship` since its changes merged. A deploy that carries "
                           "class C work waits for a `ship` from a person who holds `ship`")
    assert "Reply: `ship all` or `hold`." in text

    board.say(16, "ship wx/api#23", ANN, ref="WX-22")       # the reply names the change
    run(pol, led, board, forge, 20)
    assert forge.deploys == ["wx/api"]
    held = json.loads(next(iter(led.marks("deploy:").values())))
    assert held["requests"] == [{"key": "WX-22", "class": "D", "ship_by": None},
                                {"key": "wx/api#23", "class": "C", "ship_by": "ann"}]
    assert [(x.actor, x.verdict) for x in led.transitions("git:wx/api#23") if x.rule == "command.ship"] == \
        [("ann", "proceed")]


def test_the_integrators_land_row_takes_its_request_from_the_title_or_branch_only(pol):
    from mandately.core import integrator
    led = SQLiteLedger()
    run(pol, led, Board(), Forge(), 1)                      # WX-22, class D, on the ledger
    c = {"ref": "wx/api#9", "repo": "wx/api", "number": 9, "sha": A, "issue": "WX-22", "issue_from": "body"}
    row = integrator._land_row(c, pol, led, at(2))
    assert (row.impact, row.refs, "issue" in row.data) == ("C", ["board:WX-22"], False)
    row = integrator._land_row({**c, "issue_from": "branch"}, pol, led, at(2))
    assert (row.impact, row.refs, row.data["issue"]) == ("D", ["board:WX-22"], "WX-22")


def test_a_ship_said_before_the_change_merged_does_not_carry_it(pol):
    board, forge, led = Board(), Forge(), SQLiteLedger()
    forge.pr(21, 1, A, issue="WX-21")
    board.say(2, "ship")                                    # on WX-21, before its change merged: a reply, no deploy
    forge.landed(21, 5, M, "WX-21")
    forge.pr(22, 2, B)
    forge.landed(22, 6, N, "WX-22")
    board.say(7, "ship", CY, ref="WX-22")                   # carries WX-21, whose only ship came before its merge
    run(pol, led, board, forge, 10)
    assert forge.deploys == []
    assert [(ref, text.split(":", 1)[0]) for ref, text, _ in board.comments] == [
        ("WX-21", "Nothing to ship for WX-21"), ("WX-22", "ASK (ship)")]
    assert "It carries WX-21, which has no `ship` since its changes merged." in board.comments[1][1]


@pytest.mark.parametrize("board_writes, git_writes", [(False, True), (True, False)])
def test_with_writes_off_nothing_is_dispatched(pol, board_writes, git_writes):
    board, forge, led = Board(writes=board_writes), Forge(writes=git_writes), SQLiteLedger()
    merged_c(forge)
    board.say(6, "ship")
    r = run(pol, led, board, forge, 10)
    assert forge.deploys == [] and r.shipped == 0 and board.comments == [] and led.marks("ship:") == {}


def test_a_crash_after_the_dispatch_never_dispatches_the_word_again(pol):
    board, forge, led = Board(), Forge(), SQLiteLedger()
    merged_c(forge)
    board.say(6, "ship")
    forge.crash = True
    with pytest.raises(Crash):
        run(pol, led, board, forge, 10)
    forge.crash = False
    run(pol, led, board, forge, 11)
    run(pol, led, board, forge, 12)
    assert forge.deploys == ["wx/api"]
    unknown = [x.reason for x in led.transitions("board:WX-21") if x.rule == "shipper.unknown"]
    assert unknown == [UNKNOWN]
    assert led.marks("ship:") == {}


UNKNOWN = ("The deploy of wx/api for ann's `ship` may not have started: Mandately stopped, or got no clear answer, "
           "while it was starting it. Say `ship` again if no deploy comes.")
DISPATCH = "/repos/wx/api/actions/workflows/deploy.yml/dispatches"


@pytest.mark.parametrize("answer, why", [
    (502, "POST api.github.com/repos/wx/api/actions/workflows/deploy.yml/dispatches: HTTP 502 {\"message\": \"no\"}"),
    ("timeout", "POST api.github.com/repos/wx/api/actions/workflows/deploy.yml/dispatches: no answer (timed out)")])
def test_a_dispatch_that_got_no_answer_or_a_5xx_is_never_sent_again(pol, answer, why):
    """GitHub's workflow_dispatch may have started the run: one `ship` never starts two deploys."""
    board, forge, led = Board(), Forge(), SQLiteLedger()
    merged_c(forge)
    board.say(6, "ship")
    fake, gh = hub(fail={("POST", DISPATCH): answer})
    forge.deploy = gh.deploy
    r = run(pol, led, board, forge, 10)
    assert r.shipped == 0 and r.unshipped == [f"wx/api: the deploy for ann's `ship` on WX-21 may have started: {why}"]
    assert run(pol, led, board, forge, 11).shipped == 0 and run(pol, led, board, forge, 12).shipped == 0
    assert fake.posts == 1
    assert [x.reason for x in led.transitions("board:WX-21") if x.rule == "shipper.unknown"] == [UNKNOWN]
    assert led.marks("ship:") == {} and led.marks("deploy:") == {}


@pytest.mark.parametrize("where, answer, why", [
    (("GET", "/repos/wx/api/git/ref/heads/main"), 500,
     "github: the deploy of wx/api did not start: could not read its default branch's head: "
     "GET api.github.com/repos/wx/api/git/ref/heads/main: HTTP 500 {\"message\": \"no\"}"),
    (("POST", DISPATCH), 422,
     "github: the deploy of wx/api did not start: GitHub turned the dispatch away: "
     "POST api.github.com/repos/wx/api/actions/workflows/deploy.yml/dispatches: HTTP 422 {\"message\": \"no\"}")])
def test_a_dispatch_that_surely_did_not_start_is_tried_again(pol, where, answer, why):
    """A failed read of main's head comes before any write, and a 4xx is GitHub turning the dispatch away."""
    board, forge, led = Board(), Forge(), SQLiteLedger()
    merged_c(forge)
    board.say(6, "ship")
    fail = {where: answer}
    fake, gh = hub(fail=fail)
    forge.deploy = gh.deploy
    r = run(pol, led, board, forge, 10)
    assert r.shipped == 0 and r.unshipped == [f"wx/api: the deploy for ann's `ship` on WX-21: {why}"]
    fail.clear()
    assert run(pol, led, board, forge, 11).shipped == 1
    assert fake.posts == (2 if where[0] == "POST" else 1)
    assert [x.rule for x in led.transitions("board:WX-21") if x.rule.startswith("shipper.")] == ["shipper.dispatched"]
    assert led.marks("ship:") == {}


def test_a_repository_with_no_deploy_gets_one_reply(pol):
    board, forge, led = Board(), Forge(), SQLiteLedger()
    merged_c(forge)
    board.say(6, "ship")

    def none(repo, sha):
        raise ValueError(f"the git connection names no deploy for {repo} under `deploy_workflows`")
    forge.deploy = none
    run(pol, led, board, forge, 10)
    run(pol, led, board, forge, 11)
    assert board.comments == [("WX-21", "wx/api was not deployed: the git connection names no deploy for wx/api under "
                                        "`deploy_workflows`.", ())]


class TwoRepos(Forge):
    """wx/api, which the git connection deploys (`deploy.yml`), and wx/site, which it names no deploy workflow for, as
    GitHub's `workflows` reads `deploy_workflows`."""
    capabilities = Forge.capabilities | {"workflows"}

    def __init__(self) -> None:
        super().__init__()
        self.flows = {"wx/api": ["deploy.yml"]}

    def workflows(self, repo, paths=None):
        return list(self.flows.get(repo, []))

    def deploy(self, repo, sha, workflow=None, paths=None):
        return super().deploy(repo, sha)

    def landed_in(self, repo: str, n: int, minutes: float, sha: str, issue: str) -> None:
        """Pull request `n` for `issue` merged in `repo` at `minutes` as commit `sha`; wx/api's main stays put."""
        self.said.append(Event("git", "pr.merged", at(minutes), f"{repo}#{n}", DEV,
                               {"repo": repo, "number": n, "title": f"{issue} work", "paths": ["src/x.py"],
                                "merged_by": "dev", "sha": sha, "issue": issue, "issue_from": "title"},
                               id=f"g:{repo}:{n}:merged"))


UNDEPLOYED = "wx/site has no deploy workflow in the rules, so this `ship` starts nothing there."


def test_a_ship_asks_and_starts_only_where_the_git_connection_deploys(pol):
    """STK-3359 (STK-3182's `ship` asked about 222 requests in a repository nothing deploys): a word whose requests
    merged in two repositories asks and starts only in the one `deploys` says yes to. The other gets one line on the
    issue and the train, no ask, no place on the train and no dispatch, as the control plane's shipper shipped only its
    own deploy's repository (tools/shipper.py)."""
    board, forge, led = Board(), TwoRepos(), SQLiteLedger()
    forge.pr(22, 2, B)
    forge.landed(22, 5, M, "WX-22")                         # WX-22, class D, in wx/api
    forge.landed_in("wx/site", 7, 5.5, C, "WX-22")          # and in wx/site
    forge.landed_in("wx/site", 8, 6, G, "WX-21")            # WX-21, class C with no `ship`: an ask, were it deployed
    board.say(7, "ship", CY, ref="WX-22")
    run(pol, led, board, forge, 10)
    run(pol, led, board, forge, 11)
    assert forge.deploys == ["wx/api"] and list(led.rows(kind="ask")) == []
    assert board.comments == [("WX-22", UNDEPLOYED, ())]
    assert [x.rule for x in led.transitions("board:WX-22") if x.rule.startswith("shipper.")] == [
        "shipper.undeployed", "shipper.dispatched"]
    (train,) = trains(led)
    assert set(train.data["repos"]) == {"wx/api"} and train.data["metadata"]["train_members"] == ["WX-22"]
    assert [x.reason for x in led.transitions(train.id) if x.rule == "shipper.undeployed"] == [UNDEPLOYED]
    assert train.state == "riding" and led.marks("ship:") == {}

    forge.deployed(1, 13, M, began=11)
    run(pol, led, board, forge, 15)
    (train,) = trains(led)
    assert train.outcome == "shipped"                       # the skipped repository never stops the train


def test_a_ship_whose_changes_merged_only_where_nothing_deploys_gets_that_one_line(pol):
    board, forge, led = Board(), TwoRepos(), SQLiteLedger()
    forge.landed_in("wx/site", 8, 6, G, "WX-21")
    board.say(7, "ship", CY)
    run(pol, led, board, forge, 10)
    run(pol, led, board, forge, 11)
    assert board.comments == [("WX-21", UNDEPLOYED, ())]   # not `Nothing to ship`, and no ask
    assert forge.deploys == [] and list(led.rows(kind="ask")) == [] and trains(led) == []
    assert [x.rule for x in led.transitions("board:WX-21") if x.rule.startswith("shipper.")] == ["shipper.undeployed"]
    assert led.marks("ship:") == {}


def test_an_open_ship_ask_for_a_repository_nothing_deploys_closes_as_moved_with_one_line(pol):
    """The ask STK-3182 still holds for a repository nothing deploys: posted while the pass asked about every repository,
    it closes on the first pass that reads `deploys` say no, and nothing takes its place."""
    board, forge, led = Board(), TwoRepos(), SQLiteLedger()
    forge.flows["wx/site"] = ["deploy.yml"]                 # the ask is posted while wx/site reads as deployed
    forge.landed_in("wx/site", 7, 5.5, C, "WX-22")
    forge.landed_in("wx/site", 8, 6, G, "WX-21")
    board.say(7, "ship", CY, ref="WX-22")
    run(pol, led, board, forge, 10)
    assert ship_asks(led) == [("open", "WX-21")] and len(board.comments) == 1

    del forge.flows["wx/site"]
    run(pol, led, board, forge, 12)
    run(pol, led, board, forge, 13)
    settled = ("The ask for a `ship` on WX-21 is settled: wx/site has no deploy workflow in the rules, so a `ship` "
               "starts nothing there.")
    assert ship_asks(led) == [("moved", "WX-21")] and board.comments[1:] == [("WX-22", settled, ())]
    (ask,) = led.rows(kind="ask")
    assert [x.reason for x in led.transitions(ask.id) if x.rule == "ask.moved"] == [settled]
    assert forge.deploys == []


def test_a_class_c_change_merged_in_the_same_pass_as_a_class_d_ship_does_not_deploy(pol):
    """The Integrator merges WX-21 (class C, no `ship`) in the pass that works through a `ship` on WX-22 (class D): main
    now holds WX-21's change, which the ledger learns of only on a later pass, so nothing is deployed until it is
    judged, and then it waits for its own `ship`."""
    board, forge, led = Board(), Forge(), SQLiteLedger()
    forge.pr(22, 1, B)
    forge.landed(22, 5, N, "WX-22")                         # WX-22, class D, ships alone
    forge.pr(21, 2, A, issue="WX-21")
    board.say(3, "go")                                      # WX-21 may merge, but no `ship` is said on it
    board.say(6, "ship", CY, ref="WX-22")
    r = run(pol, led, board, forge, 10)
    assert forge.merged == [(21, A)] and forge.head == F    # merged in this pass
    assert forge.deploys == [] and r.shipped == 0
    assert r.unshipped == ["wx/api: the deploy for cy's `ship` on WX-22 waits for the next pass: main is at fffffff, "
                           "not at 2222222"]

    forge.landed(21, 10, F, "WX-21")                        # GitHub reports the merge
    run(pol, led, board, forge, 12)
    assert forge.deploys == [] and [t.split("\n", 1)[0] for _, t, _ in board.comments] == [
        "ASK (ship): The deploy of wx/api waits for a `ship`: 1 request."]
    board.say(13, "ship WX-21", ANN, ref="WX-22")
    run(pol, led, board, forge, 15)
    assert forge.deploys == ["wx/api"]
    held = json.loads(next(iter(led.marks("deploy:").values())))
    assert held["sha"] == F and held["changes"] == ["wx/api#21", "wx/api#22"]


def test_a_head_that_moved_after_the_ledgers_read_waits_and_the_next_pass_dispatches(pol):
    board, forge, led = Board(), Forge(), SQLiteLedger()
    merged_c(forge)
    board.say(6, "ship")
    forge.pr(22, 2, B)
    forge.landed(22, 10, G, "WX-22")                        # merged on GitHub as the pass reads: not among its events
    r = run(pol, led, board, forge, 10)
    assert forge.deploys == [] and r.unshipped == [
        "wx/api: the deploy for ann's `ship` on WX-21 waits for the next pass: main is at 3333333, not at 1111111"]
    assert led.marks("ship:") != {} and led.marks("deploy:") == {}         # the word waits

    r = run(pol, led, board, forge, 11)                     # the merge is read: WX-22 is class D, it ships alone
    assert forge.deploys == ["wx/api"] and r.shipped == 1 and r.unshipped == []
    held = json.loads(next(iter(led.marks("deploy:").values())))
    assert held["sha"] == G and held["changes"] == ["wx/api#21", "wx/api#22"]


def test_a_ship_row_at_another_commit_is_not_linked_to_the_word(pol):
    board, forge, led = Board(), Forge(), SQLiteLedger()
    merged_c(forge)
    board.say(6, "ship")
    run(pol, led, board, forge, 10)                         # started at M
    forge.deployed(1, 13, N, began=11)                      # a deploy at another commit, started by hand
    assert run(pol, led, board, forge, 15).shipped == 0
    assert ["shipped" in r.data for r in deploys(led)] == [False]
    forge.deployed(2, 17, M, began=12)                      # the deploy the word started
    run(pol, led, board, forge, 18)
    linked = {r.data["sha"]: "shipped" in r.data for r in deploys(led)}
    assert linked == {N: False, M: True} and led.marks("deploy:") == {}


# --- the `ship` right of a class -------------------------------------------------------------------------------------
def test_the_watch_week_merges_and_deploys_nothing_and_keeps_no_ship(pol):
    board, forge, led = Board(), Forge(), SQLiteLedger()
    merged_c(forge)
    forge.pr(22, 2, A)                                      # WX-22, class D: merges alone once its check is posted
    board.say(3, "watch", ref="WX-1")                       # the control issue (STK-2682)
    board.say(6, "ship")
    r = watch.run_once(pol, led, board, forge, start=T0 - timedelta(minutes=5), now=at(10), control_issue="WX-1")
    assert forge.statuses == [] and forge.merged == [] and forge.deploys == [] and (r.merged, r.shipped) == (0, 0)
    assert led.marks("ship:") == {}                         # a `ship` said in the watch week is not kept

    board.say(11, "rules on", ref="WX-1")
    r = watch.run_once(pol, led, board, forge, now=at(12), control_issue="WX-1")
    assert forge.merged == [(22, A)] and forge.deploys == [] and r.levers == []


def test_both_packs_validate_with_their_ship_rights(tmp_path):
    for pack, want in (("default", {"A": "ship", "B": "ship", "C": "ship", "D": "alone", "E": "alone"}),
                       (OWN, {"A": "ship", "B": "alone", "C": "ship", "D": "alone", "E": "alone"})):
        d = tmp_path / pack
        shutil.copytree(pack_folder(pack), d)
        p = policy.load(d)
        assert {k: c.ship for k, c in p.classes.items()} == want, pack


def test_a_class_without_ship_ships_alone_and_a_wrong_ship_is_refused(tmp_path):
    d = tmp_path / ".mandately"
    shutil.copytree(PACKS / "default", d)
    text = (d / "classes.yml").read_text()
    (d / "classes.yml").write_text(text.replace(", ship: ship,", ","))
    assert {c.ship for c in policy.load(d).classes.values()} == {"alone"}      # absent: alone, no format bump
    line = "C: {name: what users see, start: release, merge: go, ship: ship, depth: accept, autogo_on_check: true}"
    for bad in ("review", "nobody"):
        (d / "classes.yml").write_text(text.replace(line, line.replace("ship: ship", f"ship: {bad}")))
        with pytest.raises(policy.PolicyError) as e:
            policy.load(d)
        assert str(e.value) == f"classes.yml: classes.C.ship: `{bad}` is neither `alone` nor a role in people.yml"


def test_the_ask_and_the_deploy_record_hold_no_text_a_person_did_not_write(pol):
    """The dispatch record kept until the deploy comes back is the word's facts, never its comment's text."""
    board, forge, led = Board(), Forge(), SQLiteLedger()
    merged_c(forge)
    board.say(6, "ship: the release notes are in")
    run(pol, led, board, forge, 10)
    held = json.loads(next(iter(led.marks("deploy:").values())))
    assert "release notes" not in json.dumps(held) and held["word"]["by"] == "ann"


# --- the ship path: the train, planes, preflight, a real conclusion, smoke, roll forward or back (STK-2967) ----------
P = "9" * 40                                                # what ran before: an earlier deploy's commit


class RollingForge(Forge):
    """A forge that also rolls back: the team's own rollback, started at an earlier deploy's commit."""
    capabilities = Forge.capabilities | {"rollback"}

    def __init__(self) -> None:
        super().__init__()
        self.rolled: list[tuple[str, str]] = []

    def rollback(self, repo, sha):
        self.rolled.append((repo, sha))
        return {"sha": sha, "workflow": "rollback.yml"}


@pytest.fixture
def with_ship(pol, tmp_path):
    """The test policy with a ship.yml of the given text."""
    def make(text: str) -> policy.PolicySet:
        (tmp_path / ".mandately" / "ship.yml").write_text(text)
        return policy.load(tmp_path / ".mandately")
    return make


def ask_text(what: str, why: str, options: list[str], no_answer: str, kind: str = "ship") -> str:
    return (f"ASK ({kind}): {what}\n{why}\n\nOptions:\n" + "\n".join(options) + f"\n\nIf no answer: {no_answer}\nReply: "
            + " or ".join(o.split(":", 1)[0].removeprefix("- ") for o in options) + ".")


def test_one_ship_puts_every_request_its_deploy_carries_on_one_train(pol):
    board, forge, led = Board(), Forge(), SQLiteLedger()
    merged_c(forge)
    forge.pr(22, 2, B)
    forge.landed(22, 6, N, "WX-22")
    board.say(7, "ship WX-21 WX-22")
    run(pol, led, board, forge, 10)
    assert forge.deploys == ["wx/api"]
    [train] = trains(led)
    assert (train.id, train.state, train.closed) == ("mandately:train/b:7", "riding", None)
    assert train.data["metadata"] == {"train_members": ["WX-21", "WX-22"]}      # a train, as core.selection reads one
    assert [(m["key"], m["class"], m["repos"]) for m in train.data["requests"]] == [("WX-21", "C", ["wx/api"]),
                                                                                    ("WX-22", "D", ["wx/api"])]
    assert train.data["word"] == {"by": "ann", "at": at(7).isoformat(), "issue": "WX-21", "event": "b:7"}

    forge.deployed(1, 13, N, began=11)
    run(pol, led, board, forge, 15)
    [train] = trains(led)
    assert (train.state, train.outcome) == ("shipped", "shipped") and train.closed == at(15)
    assert [(t.rule, t.to_state, t.reason) for t in led.transitions(train.id)] == [
        ("shipper.train", "riding", "ann's `ship` on WX-21 put 2 requests on one train to wx/api: WX-21 and WX-22."),
        ("shipper.dispatched", "riding", "Started the deploy of wx/api at 2222222 (deploy.yml) for ann's `ship`: "
                                         "2 requests and 2 changes."),
        ("shipper.shipped", "shipped", "The deploy of wx/api at 2222222 succeeded.")]
    assert not {"state", "repo", "sha"} & set(train.data)                       # no deploy to DORA
    dora = metrics.dora(pol, led, T0 - timedelta(days=1), at(60))
    assert (dora["deploys"], dora["failed_runs"]) == (1, 0)


def test_a_plane_that_needs_a_word_stops_the_train_and_asks_until_its_holder_says_go(with_ship):
    pol = with_ship("planes:\n  migrations: {paths: ['migrations/*'], needs: owner}\n  images: {paths: [Dockerfile]}\n")
    board, forge, led = Board(), Forge(), SQLiteLedger()
    forge.pr(22, 2, B)
    forge.landed(22, 6, N, "WX-22", paths=("migrations/001.sql", "Dockerfile"))     # class D: ships alone
    board.say(7, "ship", CY, ref="WX-22")                   # cy holds `ship`, not the owner's word
    run(pol, led, board, forge, 10)
    assert forge.deploys == []
    [train] = trains(led)
    assert (train.state, train.closed) == ("stopped", None)
    assert train.data["repos"]["wx/api"]["why"] == "The deploy of wx/api waits for a word on its migrations plane."
    assert board.comments == [("WX-22", ask_text(
        "The deploy of wx/api waits for the owner's `go` on its migrations plane.",
        "Changes on the migrations plane ship once the owner says `go` or `ship` after they merged. "
        f"(ship.planes.migrations.needs@{pol.version[:8]})",
        ["- `go WX-22`: the deploy of wx/api starts on the next pass (recommended)",
         "- `hold`: nothing is deployed until someone says otherwise"],
        "nothing is deployed to wx/api; the merged changes wait.", "go"), ("ann",))]
    run(pol, led, board, forge, 11)
    assert len(board.comments) == 1 and forge.deploys == []                  # one ask

    board.say(12, "go", ANN, ref="WX-22")
    run(pol, led, board, forge, 15)
    assert forge.deploys == ["wx/api"]
    [train] = trains(led)
    assert train.state == "riding" and [t.rule for t in led.transitions(train.id)][-2:] == ["shipper.planes",
                                                                                             "shipper.dispatched"]
    assert [(a.state, a.data.get("word")) for a in led.rows(kind="ask")] == [("answered", "go")]


def test_a_hold_on_a_waiting_plane_ends_the_train_there_and_unseen_paths_are_on_every_plane(with_ship):
    pol = with_ship("planes:\n  migrations: {paths: ['migrations/*'], needs: owner}\n  images: {paths: [Dockerfile]}\n")
    board, forge, led = Board(), Forge(), SQLiteLedger()
    forge.pr(22, 2, B)
    forge.landed(22, 6, N, "WX-22", paths=("migrations/001.sql",))
    board.say(7, "ship", CY, ref="WX-22")
    run(pol, led, board, forge, 10)
    board.say(12, "hold", ANN, ref="WX-22")
    run(pol, led, board, forge, 15)
    run(pol, led, board, forge, 16)
    [train] = trains(led)
    assert forge.deploys == [] and (train.state, train.outcome) == ("stopped", "stopped") and led.marks("ship:") == {}
    change = led.get("git:wx/api#22")
    assert change.data["paths"] == ["migrations/001.sql"] and shipper.planes(change, pol) == ["migrations"]
    change.data.pop("paths")                                # merged while the Shipper was off: its paths unseen
    assert shipper.planes(change, pol) == ["images", "migrations"]


def test_a_red_preflight_fails_the_train_before_any_dispatch_and_asks(with_ship):
    pol = with_ship("preflight: {checks: required}\n")
    board, forge, led = Board(), Forge(), SQLiteLedger()
    merged_c(forge)
    forge.red[M] = ["ci: failure"]
    board.say(6, "ship")
    run(pol, led, board, forge, 10)
    assert forge.deploys == []
    [train] = trains(led)
    assert (train.state, train.outcome) == ("failed", "failed")
    assert train.data["repos"]["wx/api"]["why"] == ("The preflight of wx/api at 1111111 failed. Required checks are "
                                                    "not green at 1111111: ci: failure.")
    assert board.comments == [("WX-21", ask_text(
        "The deploy of wx/api did not start: its preflight failed.",
        f"Required checks are not green at 1111111: ci: failure. (ship.preflight.checks@{pol.version[:8]})",
        ["- `ship WX-21`: Mandately runs the preflight again and starts the deploy once it passes (recommended)",
         "- `hold`: nothing is deployed until someone says otherwise"],
        "nothing is deployed to wx/api; the merged changes wait."), ("ann",))]

    forge.red.clear()                                       # the checks went green; the reply is a new word
    board.say(12, "ship WX-21")
    run(pol, led, board, forge, 15)
    assert forge.deploys == ["wx/api"] and sorted(t.state for t in trains(led)) == ["failed", "riding"]


@pytest.mark.parametrize("said", ["ship", "ship all"])
def test_a_preflight_red_again_after_a_new_ship_asks_again_naming_the_answer_and_asked_again_passes_it_by(
        with_ship, said):
    """STK-5112: a `ship` that answers the preflight's ask is a new word, whose train asks again when the preflight
    fails again. Its question names that answer and the train it started, so `asked_again` reads it as the new ask it
    is; the same question asked again with no new word is still found."""
    pol = with_ship("preflight: {checks: required}\n")
    board, forge, led = Board(), Forge(), SQLiteLedger()
    merged_c(forge)
    forge.red[M] = ["ci: failure"]
    board.say(6, said)
    run(pol, led, board, forge, 10)
    board.say(12, said)                                     # the answer: still red
    run(pol, led, board, forge, 15)
    assert forge.deploys == [] and sorted(t.state for t in trains(led)) == ["failed", "failed"]
    first, second = sorted(led.rows(kind="ask"), key=lambda a: a.opened)
    assert (first.state, first.data["by"], second.closed) == ("answered", "ann", None)
    what = "The deploy of wx/api did not start: its preflight failed."
    assert first.data["shape"]["what"] == what
    assert second.data["shape"]["what"] == (f"Asked again: ann's `{said}` at 16 November 09:12 UTC answered the same "
                                            f"ask, and the train it started ended the same way. {what}")
    assert [c[1].split("\n", 1)[0] for c in board.comments] == [f"ASK (ship): {what}",
                                                                f"ASK (ship): {second.data['shape']['what']}"]
    assert health._asked_again(led) is None
    second.data["shape"] = {**second.data["shape"], "what": what}       # the same question with no new word
    led.put(second)
    assert health._asked_again(led).data["items"] == [{"row": "board:WX-21", "word": "ship", "reply": "ship",
                                                       "by": "ann", "at": at(12).isoformat()}]


def test_an_ask_asked_again_after_a_hold_names_the_hold_and_the_new_word(with_ship):
    """A `hold` that answered the ask, then a person's new `ship`: the second ask names both."""
    pol = with_ship("preflight: {checks: required}\n")
    board, forge, led = Board(), Forge(), SQLiteLedger()
    merged_c(forge)
    forge.red[M] = ["ci: failure"]
    board.say(6, "ship")
    run(pol, led, board, forge, 10)
    board.say(12, "hold")
    run(pol, led, board, forge, 13)
    board.say(20, "ship")
    run(pol, led, board, forge, 25)
    asked = sorted(led.rows(kind="ask"), key=lambda a: a.opened)
    assert [a.state for a in asked] == ["held", "open"]
    assert asked[1].data["shape"]["what"] == (
        "Asked again: ann said `hold` to the same ask at 16 November 09:12 UTC. The train of ann's `ship` at "
        "16 November 09:20 UTC ended the same way. The deploy of wx/api did not start: its preflight failed.")
    assert health._asked_again(led) is None


@pytest.mark.parametrize("comes_back, said", [("never", "ship"), ("cancelled", "ship"), ("cancelled", "ship all")])
def test_a_deploy_with_no_real_conclusion_stops_the_train_and_asks(with_ship, comes_back, said):
    """Its reply is the word that started the train: `ship` naming its requests, or `ship all` again (STK-3326: a
    train of 33 requests would otherwise ask for 33 keys typed out)."""
    pol = with_ship("deploy: {within_min: 30}\n")
    board, forge, led = Board(), Forge(), SQLiteLedger()
    merged_c(forge)
    board.say(6, said)
    run(pol, led, board, forge, 10)
    if comes_back == "never":                               # a deploy job that was skipped makes no deploy at all
        run(pol, led, board, forge, 39)
        assert trains(led)[0].state == "riding" and board.comments == []
        run(pol, led, board, forge, 41)
        what = "The deploy of wx/api has not come back after 30 minutes."
        why = (f"Mandately started it at 1111111 for ann's `ship`. A deploy job that was skipped or cancelled never "
               f"comes back. (ship.deploy.within_min@{pol.version[:8]})")
        options = ["- `ship WX-21`: Mandately starts the deploy of wx/api again (recommended)",
                   "- `hold`: nothing more is deployed until someone says otherwise"]
    else:
        forge.deployed(1, 13, M, state="cancelled", began=11)
        run(pol, led, board, forge, 15)
        what = "The deploy of wx/api came back cancelled, which is no real conclusion."
        why = ("It was skipped or cancelled, or it stopped before its end. A real conclusion is success, failure or "
               f"error. (ship.deploy.conclusions@{pol.version[:8]})")
        options = [f"- `{'ship all' if said == 'ship all' else 'ship WX-21'}`: Mandately starts the deploy of wx/api "
                   "again (recommended)", "- `hold`: nothing more is deployed until someone says otherwise"]
    [train] = trains(led)
    assert (train.state, train.outcome) == ("stopped", "stopped") and train.data["repos"]["wx/api"]["why"] == what
    assert board.comments == [("WX-21", ask_text(what, why, options, "nothing more is deployed to wx/api; the merged "
                                                 "changes wait."), ("ann",))]
    run(pol, led, board, forge, 45)
    assert len(board.comments) == 1                         # one ask
    if comes_back == "never":                               # it came back after all: linked, and the train settles
        forge.deployed(1, 50, M, began=11)
        run(pol, led, board, forge, 51)
        assert trains(led)[0].state == "shipped" and led.marks("deploy:") == {}


@pytest.mark.parametrize("rolls", [True, False])
def test_a_failed_smoke_fails_the_train_and_rollback_is_a_persons_word(with_ship, monkeypatch, rolls):
    pol = with_ship("smoke:\n  - {url: 'https://api.example.com/health', status: 200}\n"
                    "  - {url: 'https://web.example.com/', repo: wx/web}\n")
    fetched: list[str] = []
    monkeypatch.setattr(shipper, "fetch", lambda url: fetched.append(url) or 503)
    board, forge, led = Board(), RollingForge() if rolls else Forge(), SQLiteLedger()
    forge.deployed(0, 0.5, P, began=0)                      # what ran before the train
    merged_c(forge)
    board.say(6, "ship")
    run(pol, led, board, forge, 10)
    forge.deployed(1, 13, M, began=11)
    run(pol, led, board, forge, 15)
    assert fetched == ["https://api.example.com/health"]    # wx/web's check is not wx/api's
    [train] = trains(led)
    assert (train.state, train.outcome) == ("failed", "failed")
    assert board.comments == [("WX-21", ask_text(
        "The smoke check of wx/api failed after its deploy.",
        "https://api.example.com/health answered 503, not 200. Nothing rolls back on its own. "
        f"(ship.smoke@{pol.version[:8]})",
        ["- `rollback`: Mandately puts back 9999999, the deploy before it (recommended)",
         "- `rollforward`: the deploy stays, and the fix ships with the next `ship`",
         "- `hold`: nothing more happens until someone says otherwise"],
        "nothing is rolled back; wx/api stays as the deploy left it."), ("ann",))]
    run(pol, led, board, forge, 16)
    assert getattr(forge, "rolled", []) == [] and len(board.comments) == 1  # nothing rolls back on its own

    board.say(17, "rollback", CLAUDE)                       # an agent's word: refused, nothing moves
    run(pol, led, board, forge, 18)
    assert getattr(forge, "rolled", []) == [] and led.marks("back:") == {}
    board.say(19, "Roll back")
    run(pol, led, board, forge, 20)
    run(pol, led, board, forge, 21)
    [train] = trains(led)
    rolled = train.data["rollback"]["wx/api"]
    assert (rolled["by"], rolled["to"], rolled["event"]) == ("ann", P, "b:19")
    if rolls:
        assert forge.rolled == [("wx/api", P)] and rolled["state"] == "started"     # once
        assert len(board.comments) == 1
    else:
        assert rolled["state"] == "by hand" and board.comments[1:] == [
            ("WX-21", "Roll wx/api back to 9999999 by hand: the git connection does not roll back.", ())]
    assert [(a.state, a.data.get("word"), a.data.get("by")) for a in led.rows(kind="ask")] == [
        ("answered", "rollback", "ann")]
    assert led.marks("back:") == {}


def test_a_failed_deploy_asks_and_rollforward_keeps_it_with_no_ship_yml(pol):
    assert pol.ship is None
    board, forge, led = Board(), Forge(), SQLiteLedger()
    merged_c(forge)
    board.say(6, "ship")
    run(pol, led, board, forge, 10)
    forge.deployed(1, 13, M, state="failure", began=11)
    run(pol, led, board, forge, 15)
    [train] = trains(led)
    assert (train.state, train.outcome) == ("failed", "failed")
    assert board.comments == [("WX-21", ask_text(
        "The deploy of wx/api at 1111111 failed.", "The git connection reports it as `failure`. Nothing rolls back on "
        "its own.", ["- `rollback`: Mandately puts back the deploy before it (recommended)",
                     "- `rollforward`: the deploy stays, and the fix ships with the next `ship`",
                     "- `hold`: nothing more happens until someone says otherwise"],
        "nothing is rolled back; wx/api stays as the deploy left it."), ("ann",))]
    board.say(16, "Roll forward: the fix is in review", CY)
    run(pol, led, board, forge, 17)
    [train] = trains(led)
    assert train.data["rollforward"] == {"by": "cy", "at": at(16).isoformat(), "event": "b:16", "issue": "WX-21"}
    assert board.comments[1:] == [("WX-21", "Rolling forward on wx/api: nothing is rolled back, and the fix ships "
                                            "with the next `ship`.", ())]
    assert [(a.state, a.data.get("word")) for a in led.rows(kind="ask")] == [("answered", "rollforward")]
    assert led.marks("back:") == {} and led.marks("deploy:") == {}


def test_a_rollback_with_no_train_behind_it_gets_one_reply(pol):
    board, forge, led = Board(), Forge(), SQLiteLedger()
    board.say(6, "rollback")
    run(pol, led, board, forge, 10)
    run(pol, led, board, forge, 11)
    assert board.comments == [("WX-21", "Nothing to roll back for WX-21: no deploy Mandately started for it has come "
                                        "back.", ())]


@pytest.mark.parametrize("state", ["success", "failure"])
def test_a_rollback_that_comes_back_leaves_the_changes_it_took_out_unshipped(with_ship, monkeypatch, state):
    """The team's rollback, after a deploy whose smoke check failed or that failed itself, comes back as an ordinary
    success at the commit it put back, begun after every merge it took out. It shipped only what that commit holds:
    WX-21's change is no longer live, so the departure names it again, as the `ship` said before the rollback shipped
    nothing that runs, and the next `ship` carries it."""
    pol = with_ship("smoke:\n  - {url: 'https://api.example.com/health', status: 200}\n")
    monkeypatch.setattr(shipper, "fetch", lambda url: 503)
    board, forge, led = Board(), RollingForge(), SQLiteLedger()
    forge.deployed(0, 0.5, P, began=0)                      # what ran before the train
    merged_c(forge)
    board.say(6, "ship")
    run(pol, led, board, forge, 10)
    forge.deployed(1, 13, M, state=state, began=11)
    run(pol, led, board, forge, 15)
    assert len(shipper.unshipped("wx/api", led, forge)) == (state == "failure")    # a success at M shipped it
    board.say(19, "rollback")
    run(pol, led, board, forge, 20)
    assert forge.rolled == [("wx/api", P)]
    forge.deployed(2, 25, P, began=24)                      # the rollback comes back: a success at P
    run(pol, led, board, forge, 26)
    assert [r.data["merged_sha"] for r in shipper.unshipped("wx/api", led, forge)] == [M]
    assert change_live(led.get("git:wx/api#21"), led) == (at(13) if state == "success" else None)    # never live at P
    assert [r["key"] for r in shipper.waiting(pol, led, forge)] == ["WX-21"]
    board.say(27, "ship")
    run(pol, led, board, forge, 30)
    assert forge.deploys == ["wx/api", "wx/api"]


@pytest.mark.parametrize("before", ["deployed", "merged"])
def test_a_deploy_of_an_earlier_commit_ships_only_what_that_commit_holds(pol, before):
    """A deploy at an earlier commit begins after every merge that commit does not hold: P deployed again after M (a
    rollback, then the same rollback run again), or P put back though it was merged and never deployed. WX-21's
    change is not live, so it stays unshipped and the departure names it, whatever the ledger held before at P."""
    board, forge, led = Board(), Forge(), SQLiteLedger()
    if before == "deployed":
        forge.deployed(0, 0.5, P, began=0)
    else:
        forge.landed(20, 0.5, P, "WX-22")                   # P merged; no deploy row holds it
    merged_c(forge)
    forge.deployed(1, 13, M, began=11)                      # M deployed by hand
    run(pol, led, board, forge, 15)
    assert shipper.unshipped("wx/api", led, forge) == []
    forge.deployed(2, 25, P, began=24)                      # P put back
    if before == "deployed":
        forge.deployed(3, 31, P, began=30)                  # and deployed again
    run(pol, led, board, forge, 32)
    assert [r.data["merged_sha"] for r in shipper.unshipped("wx/api", led, forge)] == [M]
    assert [r["key"] for r in shipper.waiting(pol, led, forge)] == ["WX-21"]


@pytest.mark.parametrize("text, message", [
    ("planes: [migrations]", "ship.yml: `planes` maps a plane's name to its `paths` and `needs`"),
    ("planes:\n  migrations: {paths: []}", "ship.yml: planes.migrations.paths is a list of path patterns"),
    ("planes:\n  migrations: {paths: [x], needs: dba}",
     "ship.yml: planes.migrations.needs: `dba` is neither `alone` nor a role in people.yml"),
    ("preflight: {checks: all}", "ship.yml: preflight.checks: `all` is `required` or `none`"),
    ("deploy: {within_min: 0}", "ship.yml: deploy.within_min is a number of minutes above 0"),
    ("smoke:\n  - {url: api.example.com}", "ship.yml: smoke[0].url is an http or https address"),
    ("rollout: {}", "ship.yml: `rollout` is not a key here (planes, preflight, deploy, smoke, candidate, never_deploys, asks_again, pin, alone_wait_h, train)"),
    ("never_deploys: ['^docs/']",
     "ship.yml: `never_deploys` takes `match` and `unless`, each a list of regular expressions"),
    ("never_deploys: {unless: ['^docs/api/']}",
     "ship.yml: `never_deploys` takes `match` and `unless`, each a list of regular expressions"),
    ("never_deploys: {match: '^docs/'}", "ship.yml: never_deploys.match is a list of regular expressions"),
    ("never_deploys: {match: ['^(docs/']}",
     "ship.yml: never_deploys.match: `^(docs/` is not a regular expression (missing ), unterminated subpattern at "
     "position 1)"),
    ("alone_wait_h: 0", "ship.yml: alone_wait_h is a number of hours above 0"),
])
def test_ship_yml_is_optional_and_a_mistake_names_its_key(pol, with_ship, text, message):
    assert pol.ship is None
    got = with_ship("planes:\n  migrations: {paths: ['migrations/*'], needs: owner}\npreflight: {checks: required}\n"
                    "deploy: {within_min: 45}\nsmoke:\n  - {url: 'https://api.example.com/health'}\n")
    assert got.ship == {"planes": {"migrations": {"paths": ["migrations/*"], "needs": "owner"}}, "checks": "required",
                        "within_min": 45, "conclusions": ("success", "failure", "error"),
                        "smoke": [{"url": "https://api.example.com/health", "status": 200, "when": []}],
                        "never_deploys": None, "asks_again": "change", "in_flight": "none", "wait_min": None,
                        "recommend": "rollback", "steps": [], "owed": None, "candidate": [], "nothing": None,
                        "runs": [], "pin": False, "train": None, "alone_wait_h": None}
    assert with_ship("never_deploys:\n  match: ['^(docs/|scripts/(?!release/))', '\\.md$']\n  unless: "
                     "['^docs/legal/']\n").ship["never_deploys"] == {
        "match": ("^(docs/|scripts/(?!release/))", "\\.md$"), "unless": ("^docs/legal/",)}
    assert got.version != pol.version and "ship.yml" in got.source
    with pytest.raises(policy.PolicyError) as e:
        with_ship(text)
    assert str(e.value) == message


def test_roll_back_and_roll_forward_are_words_and_a_sentence_is_not():
    from mandately.core import commands
    assert (commands.parse("roll back").word, commands.parse("**Rollforward**: fix is in").word) == \
        ("rollback", "rollforward")
    cmd = commands.parse("rollback WX-21: smoke red")
    assert (cmd.word, cmd.right, cmd.targets, cmd.note) == ("rollback", "ship", ("WX-21",), "smoke red")
    assert commands.parse("Roll back the migration first") is None and commands.parse("roll") is None


# --- GitHub: merge, the required checks, the deploy -------------------------------------------------------------------
def hub(writes: bool = True, merges="squash", flows=None, refuse: int | None = None, protection=None,
        hidden: bool = False, fail: dict | None = None, routes: dict | None = None, folder=None):
    """GitHub for wx/api. `fail` maps (method, path) to the status it answers, or "timeout" for no answer; the test may
    clear it between passes. `fake.posts` counts the deploy dispatches sent."""
    from mandately.adapters import github
    from mandately.adapters.http import TransportError
    from fake_http import Fake

    fake = Fake({
        "/repos/wx/api": {"default_branch": "main"},
        "/repos/wx/api/rules/branches/main": [],
        "/repos/wx/api/branches/main/protection/required_status_checks": protection or {"contexts": ["ci", "lint"]},
        f"/repos/wx/api/commits/{A}/status": {"statuses": [{"context": "ci", "state": "success"},
                                                           {"context": "mandately/merge-check", "state": "pending"}]},
        f"/repos/wx/api/commits/{A}/check-runs": {"check_runs": [
            {"id": 1, "name": "lint", "status": "completed", "conclusion": "failure"},
            {"id": 2, "name": "lint", "status": "completed", "conclusion": "success"},     # the re-run
            {"id": 3, "name": "e2e", "status": "in_progress", "conclusion": None}]},
        f"/repos/wx/api/commits/{C}/status": {"statuses": []},                  # just pushed: nothing reported yet
        f"/repos/wx/api/commits/{C}/check-runs": {"check_runs": []},
        "/repos/wx/api/git/ref/heads/main": {"object": {"sha": M}},
        ("PUT", "/repos/wx/api/pulls/21/merge"): {"sha": "f" * 40, "merged": True}, **(routes or {})})

    fake.posts = 0

    def transport(method, url, headers, body):
        path = url.split("?")[0].removeprefix("https://api.github.com")
        fake.posts += method == "POST" and path.endswith("/dispatches")
        answer = (fail or {}).get((method, path))
        if answer == "timeout":
            raise TransportError(method, url, "timed out")
        if answer:
            return answer, {}, b'{"message": "no"}'
        if method == "PUT" and refuse:
            return refuse, {}, b'{"message": "Pull Request is not mergeable"}'
        if hidden and url.split("?")[0].endswith("/protection/required_status_checks"):   # a token without admin
            return 403, {}, b'{"message": "Resource not accessible by integration"}'
        return fake(method, url, headers, body)
    f = github.GitHubForge(repos=["wx/api"], token="ghp_x", transport=transport, writes=writes, merges=merges,
                           deploy_workflows=flows if flows is not None else {"wx/api": "deploy.yml"}, folder=folder)
    f.http.sleep = lambda s: None
    return fake, f


def test_github_merges_at_the_head_only_by_its_method_and_names_a_refusal():
    fake, f = hub()
    assert f.merge("wx/api", 21, A) == "f" * 40
    assert fake.sent == [("PUT", "/repos/wx/api/pulls/21/merge", {}, {"sha": A, "merge_method": "squash"})]
    _, f = hub(refuse=405)
    with pytest.raises(Refused) as e:
        f.merge("wx/api", 21, A)
    assert e.value.why == "Pull Request is not mergeable" and e.value.rule is False
    _, f = hub(writes=False)
    with pytest.raises(WritesOff):
        f.merge("wx/api", 21, A)
    _, f = hub(merges=False)
    with pytest.raises(NotImplementedError):
        f.merge("wx/api", 21, A)


@pytest.mark.parametrize("said, rule", [
    ("Repository rule violations found\n\nRequired status check \"check\" is expected.", True),
    ("At least 1 approving review is required by reviewers with write access.", True),
    ("2 of 3 required status checks are expected.", True),
    ("Changes must be made through a protected branch merge queue.", True),
    ("Pull Request is not mergeable", False),
    ("Base branch was modified. Review and try the merge again.", False),
])
def test_github_names_a_refusal_a_rule_of_the_branch_when_its_words_name_one(said, rule):
    """STK-3700: a merge GitHub refused for a rule of its base branch is kept as `rule`, any other as `refused`."""
    from mandately.adapters import github
    assert bool(github.RULE_SAID.search(said)) is rule


def pull(sha: str = A, mergeable: bool | None = True, ahead: int = 2, mine=("src/x.py", "src/y.py"),
         theirs=("src/y.py", "README.md"), state: str | None = None) -> dict:
    """The routes `update_branch` reads for pull request 21: the pull request, and main's compares with its head."""
    return {"/repos/wx/api/pulls/21": {"number": 21, "head": {"sha": sha}, "base": {"ref": "main"},
                                       "mergeable": mergeable, "mergeable_state": state or (
                                           "dirty" if mergeable is False else "behind" if ahead else "blocked")},
            f"/repos/wx/api/compare/{A}...main": {"ahead_by": ahead, "files": [{"filename": f} for f in theirs]},
            f"/repos/wx/api/compare/main...{A}": {"files": [{"filename": f} for f in mine]}}


def test_github_brings_a_change_behind_main_up_to_date_at_its_head_only():
    fake, f = hub(routes=pull())
    assert f.update_branch("wx/api", 21, A) == {"state": "updated"}
    assert fake.sent == [("PUT", "/repos/wx/api/pulls/21/update-branch", {}, {"expected_head_sha": A})]


def test_github_updates_a_branch_behind_main_only_when_being_behind_is_why_the_merge_was_refused():
    """GitHub says `behind` only when main requires branches to be up to date. A change behind a main that does not
    was refused for another reason (`blocked`: a review, a ruleset, a merge queue): an update would void its check and
    every review and `go`, each time main moves, so nothing is sent. A strict rule, in protection or a ruleset, makes
    being behind the reason, whatever state GitHub reports."""
    no_rule = "main does not require its branches to be up to date"
    for state in ("clean", "blocked"):                      # behind, with no up-to-date rule
        fake, f = hub(routes=pull(state=state))
        with pytest.raises(Refused, match=no_rule):
            f.update_branch("wx/api", 21, A)
        assert fake.sent == []
    strict = {"contexts": ["ci"], "strict": True}
    ruleset = {"/repos/wx/api/rules/branches/main": [{"type": "required_status_checks", "parameters": {
        "required_status_checks": [{"context": "ci"}], "strict_required_status_checks_policy": True}}]}
    for protection, routes in ((strict, {}), (None, ruleset)):
        fake, f = hub(protection=protection, routes={**pull(state="blocked"), **routes})
        assert f.update_branch("wx/api", 21, A) == {"state": "updated"}
        assert fake.sent == [("PUT", "/repos/wx/api/pulls/21/update-branch", {}, {"expected_head_sha": A})]
    fake, f = hub(protection=strict, routes=pull(ahead=0, state="blocked"))     # strict, but not behind: no update
    with pytest.raises(Refused, match="neither behind main nor in conflict"):
        f.update_branch("wx/api", 21, A)
    assert fake.sent == []
    fake, f = hub(hidden=True, routes=pull(state="blocked"))    # protection unreadable, no ruleset: not the reason
    with pytest.raises(Refused, match=no_rule):
        f.update_branch("wx/api", 21, A)
    assert fake.sent == []


def test_github_names_the_files_changed_on_both_sides_of_a_conflict():
    fake, f = hub(routes=pull(mergeable=False))             # GitHub says it does not merge: nothing is written
    assert f.update_branch("wx/api", 21, A) == {"state": "conflict", "files": ["src/y.py"]}
    assert fake.sent == []
    _, f = hub(routes=pull(), refuse=422)                   # it merges, by GitHub's word, and the update is refused
    assert f.update_branch("wx/api", 21, A) == {"state": "conflict", "files": ["src/y.py"]}


def test_github_updates_nothing_it_should_not():
    for routes, raised, why in ((pull(sha=B), Refused, "its head moved to bbbbbbb"),
                                (pull(ahead=0), Refused, "it is neither behind main nor in conflict with it"),
                                (pull(mergeable=None), RuntimeError, "has not worked out yet whether wx/api#21")):
        fake, f = hub(routes=routes)
        with pytest.raises(raised, match=why):
            f.update_branch("wx/api", 21, A)
        assert fake.sent == []
    _, f = hub(writes=False, routes=pull())
    with pytest.raises(WritesOff):
        f.update_branch("wx/api", 21, A)
    _, f = hub(merges=False, routes=pull())
    with pytest.raises(NotImplementedError):
        f.update_branch("wx/api", 21, A)


def test_github_says_whether_being_behind_is_why_with_the_reading_update_branch_makes_and_writes_nothing():
    """`behind` (STK-3605) is `update_branch`'s own reading with no write: True exactly where the update would be sent,
    False for a conflict, a moved head, a change not behind or one behind a base that does not require it, None while
    GitHub has not worked out whether it merges. It reads with writes and merges off too."""
    strict = {"contexts": ["ci"], "strict": True}
    for kwargs, want in ((dict(routes=pull()), True),
                         (dict(routes=pull(state="blocked"), protection=strict), True),
                         (dict(routes=pull(state="blocked")), False),          # behind, and no up-to-date rule
                         (dict(routes=pull(state="clean")), False),
                         (dict(routes=pull(ahead=0, state="blocked"), protection=strict), False),
                         (dict(routes=pull(mergeable=False)), False),
                         (dict(routes=pull(state="dirty")), False),
                         (dict(routes=pull(sha=B)), False),
                         (dict(routes=pull(mergeable=None)), None),
                         (dict(routes=pull(), writes=False, merges=False), True)):
        fake, f = hub(**kwargs)
        assert f.behind("wx/api", 21, A) is want, kwargs
        assert fake.sent == []
    _, f = hub(routes=pull())
    with pytest.raises(ValueError, match="not one of this connection's repos"):
        f.behind("other/repo", 21, A)
    with pytest.raises(ValueError, match="a read names its head by a full commit sha"):
        f.behind("wx/api", 21, "abc")


def test_github_names_the_required_checks_not_green_at_a_commit():
    _, f = hub()
    assert f.unmet("wx/api", A) == []                       # ci green, lint's re-run green; e2e is not required
    _, f = hub(protection={"contexts": ["ci", "lint", "e2e", "build"]})
    assert f.unmet("wx/api", A) == ["build: expected", "e2e: in_progress"]


def test_github_reads_several_heads_side_by_side_and_what_main_requires_once_a_pass():
    """On the stack the Integrator's read was 3 requests for each open change, one after the other, 19 seconds of every
    pass for 16 changes (2026-11-14). What main requires is read once a pass, and the heads side by side."""
    fake, f = hub(protection={"contexts": ["ci", "lint", "e2e", "build"]}, routes={"/repos/wx/api/pulls": []})
    rules = "/repos/wx/api/rules/branches/main"
    assert f.unmet_many([("wx/api", A), ("wx/api", C), ("wx/api", A)]) == {
        ("wx/api", A): ["build: expected", "e2e: in_progress"],
        ("wx/api", C): ["build: expected", "ci: expected", "e2e: expected", "lint: expected"]}
    assert f.unmet("wx/api", A) == ["build: expected", "e2e: in_progress"]      # the same answer one at a time
    assert fake.paths().count(rules) == 1                     # once, for three reads
    f.open_changes()                                        # the next pass: what main requires is read again
    f.unmet("wx/api", A)
    assert fake.paths().count(rules) == 2
    assert f.unmet_many([]) == {} and f.unmet_many([("wx/api", A)]) == {("wx/api", A): ["build: expected",
                                                                                       "e2e: in_progress"]}


def test_github_gives_each_head_its_own_error_when_read_side_by_side():
    from mandately.adapters.http import HttpError
    _, f = hub(protection={"contexts": ["ci", "lint"]}, fail={("GET", f"/repos/wx/api/commits/{C}/check-runs"): 500})
    got = f.unmet_many([("wx/api", A), ("wx/api", C)])
    assert got[("wx/api", A)] == [] and isinstance(got[("wx/api", C)], HttpError)
    _, f = hub(hidden=True)                                 # the requirements unreadable: each head says so
    got = f.unmet_many([("wx/api", A), ("wx/api", C)])
    assert all(isinstance(e, PermissionError) for e in got.values()) and len(got) == 2


def test_the_integrator_reads_the_changes_it_may_merge_in_one_call(pol):
    """A forge that reads several heads at once is asked once a pass for every change that may merge (a draft and a
    merged one never), and a forge without it one at a time, with the same merges."""
    class Many(Forge):
        def __init__(self):
            super().__init__()
            self.asked, self.single = [], []

        def unmet_many(self, heads):
            self.asked.append(sorted(heads))
            return {(repo, sha): list(self.red.get(sha, [])) for repo, sha in heads}

        def unmet(self, repo, sha):
            self.single.append(sha)
            return super().unmet(repo, sha)
    board, forge, led = Board(), Many(), SQLiteLedger()
    forge.pr(21, 1, A, issue="WX-22")
    forge.pr(22, 2, B)
    forge.pr(23, 3, C, issue="WX-22")
    forge.open[23]["draft"] = True
    forge.red[B] = ["ci: pending"]
    run(pol, led, board, forge, 10)
    assert forge.asked == [[("wx/api", A), ("wx/api", B)]] and forge.single == []      # the draft is not read
    assert forge.merged == [(21, A)]
    forge.red = {}
    run(pol, led, board, forge, 12)
    assert forge.merged == [(21, A), (22, B)] and forge.single == [] and forge.asked[-1] == [("wx/api", B)]


def test_a_forge_whose_one_call_fails_is_read_one_change_at_a_time(pol):
    class Broken(Forge):
        def unmet_many(self, heads):
            raise RuntimeError("no answer")
    board, forge, led = Board(), Broken(), SQLiteLedger()
    forge.pr(21, 1, A, issue="WX-22")
    forge.pr(22, 2, B)
    run(pol, led, board, forge, 10)
    assert forge.merged == [(21, A)]


def test_github_reads_no_check_when_main_requires_only_the_merge_check():
    """With nothing required but the merge check, which the watch judged already, no status or check run is read: a
    token without read access to checks still merges (STK-2697: the rehearsal's change waited, its check green). One
    more required check, and they are read."""
    from mandately.adapters.http import HttpError
    runs = ("GET", f"/repos/wx/api/commits/{A}/check-runs")
    for only in ({"contexts": ["mandately/merge-check"]}, {"contexts": []}):
        _, f = hub(protection=only, fail={runs: 403})
        assert f.unmet("wx/api", A) == []
    _, f = hub(protection={"contexts": ["mandately/merge-check", "ci"]}, fail={runs: 403})
    assert f.unmet("wx/api", A) == []                       # ci is a status: no check run is read (STK-3019)
    _, f = hub(protection={"contexts": ["ci", "lint"]}, fail={runs: 500})
    with pytest.raises(HttpError):
        f.unmet("wx/api", A)


def test_a_fine_grained_token_reads_the_checks_of_github_actions_from_its_workflow_runs():
    """STK-3019: a fine-grained token cannot hold the Checks permission at all, so the check runs read gets 403 and no
    merge check ever posted in the rehearsal from nothing. The check runs of GitHub Actions are read from the commit's
    workflow runs instead (read access to actions); a token that may read neither is told so."""
    runs = ("GET", f"/repos/wx/api/commits/{A}/check-runs")
    flows = {"/repos/wx/api/actions/runs": {"workflow_runs": [{"id": 7}, {"id": 9}]},
             "/repos/wx/api/actions/runs/7/jobs": {"jobs": [
                 {"id": 1, "name": "lint", "status": "completed", "conclusion": "failure"},
                 {"id": 3, "name": "e2e", "status": "in_progress", "conclusion": None}]},
             "/repos/wx/api/actions/runs/9/jobs": {"jobs": [
                 {"id": 2, "name": "lint", "status": "completed", "conclusion": "success"}]}}     # the re-run
    _, f = hub(fail={runs: 403}, routes=flows)
    assert f.unmet("wx/api", A) == []                       # ci a green status, lint green on its re-run
    _, f = hub(protection={"contexts": ["ci", "lint", "e2e", "build"]}, fail={runs: 403}, routes=flows)
    assert f.unmet("wx/api", A) == ["build: expected", "e2e: in_progress"]
    _, f = hub(fail={runs: 403, ("GET", "/repos/wx/api/actions/runs"): 403}, routes=flows)
    with pytest.raises(PermissionError, match="read access to actions"):
        f.unmet("wx/api", A)


LOG = ("2026-11-09T05:00:00.0000000Z ##[group]Run pytest\n"
       "2026-11-09T05:00:01.0000000Z \x1b[31mFAILED tests/test_x.py::test_y\x1b[0m\n"
       "2026-11-09T05:00:01.0000000Z ##[error]Process completed with exit code 1.\n"
       "2026-11-09T05:00:02.0000000Z Post job cleanup.\n")


def test_github_reads_a_red_jobs_failed_steps_and_log_tail_without_sending_the_token_to_the_logs_host():
    """STK-3031: an agent cannot open a run's log, so the failed step and the end of the log are read for it (read
    access to actions). GitHub answers the log with a redirect to its storage on another host, fetched with none of the
    connection's headers; a log or a run the token may not read gives no tail, never an error."""
    flows = {"/repos/wx/api/actions/runs": {"workflow_runs": [{"id": 7}]},
             "/repos/wx/api/actions/runs/7/jobs": {"jobs": [
                 {"id": 1, "name": "lint", "status": "completed", "conclusion": "failure", "steps": [
                     {"name": "Set up job", "conclusion": "success"}, {"name": "Run pytest", "conclusion": "failure"}]},
                 {"id": 4, "name": "e2e", "status": "completed", "conclusion": "failure", "steps": []}]}}
    _, f = hub(routes=flows)
    inner, sent = f.http.transport, []

    def transport(method, url, headers, body):
        if url.endswith("/actions/jobs/1/logs"):
            return 302, {"location": "https://results.example.net/logs/1?sig=x"}, b""
        if url.endswith("/actions/jobs/4/logs"):
            return 403, {}, b'{"message": "Must have admin rights to Repository."}'
        if url.startswith("https://results.example.net/"):
            sent.append(headers)
            return 200, {}, LOG.encode()
        return inner(method, url, headers, body)
    f.http.transport = transport
    assert f.failures("wx/api", A, ["lint", "e2e", "ci"]) == {
        "lint": (["Run pytest"], "Run pytest | FAILED tests/test_x.py::test_y", []),     # e2e has its own entry
        "e2e": ([], None, []),
        "ci": ([], None, [])}
    assert sent == [{"User-Agent": "mandately"}]            # the token stays with api.github.com, each log read once

    _, f = hub(routes=flows, fail={("GET", "/repos/wx/api/actions/runs"): 403})
    assert f.failures("wx/api", A, ["lint"]) == {"lint": ([], None, [])}


def collector_run(f) -> None:
    """Run 7 at commit A as mandately's CI: `check` only collects `lint`, `tests (1/2)`, `tests (2/2)` and `pages`,
    whose log says only which went red (#234 at 2c8cb0cc). `lint` hit its time limit and `tests (2/2)` failed."""
    logs = {1: "##[group]Run scripts/check.sh lint\nok tests/publish_test.sh step 11\n"
               "##[error]The job running on runner GitHub Actions 3 has exceeded the maximum execution time of 15 "
               "minutes.\n##[error]The operation was canceled.\n",
            3: "##[group]Run scripts/check.sh tests 2/2\nFAILED tests/test_gate.py::test_z - AssertionError\n"
               "1 failed, 1302 passed\n##[error]Process completed with exit code 1.\n",
            5: "##[group]Run test\nCHANGES: success | LINT: cancelled | TESTS: failure\n"
               "##[error]Process completed with exit code 1.\n"}
    inner = f.http.transport

    def transport(method, url, headers, body):
        job = re.search(r"/actions/jobs/(\d+)/logs$", url.split("?")[0])
        if job:
            return 200, {}, logs[int(job.group(1))].encode()
        return inner(method, url, headers, body)
    f.http.transport = transport


COLLECTED = {"/repos/wx/api/actions/runs": {"workflow_runs": [{"id": 7}]},
             "/repos/wx/api/actions/runs/7/jobs": {"jobs": [
                 {"id": 1, "run_id": 7, "run_attempt": 1, "name": "lint", "status": "completed",
                  "conclusion": "cancelled", "steps": [{"name": "Set up job", "conclusion": "success"},
                                                       {"name": "Run lint", "conclusion": "cancelled"}]},
                 {"id": 2, "run_id": 7, "run_attempt": 1, "name": "tests (1/2)", "status": "completed",
                  "conclusion": "success", "steps": [{"name": "Run tests", "conclusion": "success"}]},
                 {"id": 3, "run_id": 7, "run_attempt": 1, "name": "tests (2/2)", "status": "completed",
                  "conclusion": "failure", "steps": [{"name": "Run tests", "conclusion": "failure"}]},
                 {"id": 4, "run_id": 7, "run_attempt": 1, "name": "pages", "status": "completed",
                  "conclusion": "skipped", "steps": []},
                 {"id": 5, "run_id": 7, "run_attempt": 1, "name": "check", "status": "completed",
                  "conclusion": "failure", "steps": [{"name": "test", "conclusion": "failure"}]}]}}


def test_a_red_check_that_only_collects_other_jobs_brings_each_red_jobs_steps_and_log_tail():
    """STK-3587: `check` only collects the other jobs, so its own log says only which went red. Each job of its run
    that failed, was cancelled or timed out comes with it, by name: `lint` cancelled at its time limit, `tests (2/2)`
    failed. A green or skipped job does not."""
    _, f = hub(routes=COLLECTED)
    collector_run(f)
    steps, tail, jobs = f.failures("wx/api", A, ["check"])["check"]
    assert (steps, tail) == (["test"], "Run test | CHANGES: success | LINT: cancelled | TESTS: failure")
    assert jobs == [
        ("lint", "cancelled (time limit)", ["Run lint"],
         "Run scripts/check.sh lint | ok tests/publish_test.sh step 11 | error: The job running on runner GitHub "
         "Actions 3 has exceeded the maximum execution time of 15 minutes. | error: The operation was canceled."),
        ("tests (2/2)", "failure", ["Run tests"],
         "Run scripts/check.sh tests 2/2 | FAILED tests/test_gate.py::test_z - AssertionError | 1 failed, 1302 passed")]
    got = f.failures("wx/api", A, ["check", "lint"])            # lint required too: its own entry, once
    assert [j for j, *_ in got["check"][2]] == ["tests (2/2)"] and got["lint"][0] == ["Run lint"]


def test_a_job_of_another_attempt_or_a_timed_out_conclusion_is_told_apart():
    """Only the jobs of the attempt the check's job ran in come with it; GitHub's `timed_out` is a time limit too."""
    flows = {**COLLECTED, "/repos/wx/api/actions/runs/7/jobs": {"jobs": [
        {**j, "run_attempt": 2 if j["name"] == "check" else 1 if j["name"] == "lint" else 2,
         "conclusion": "timed_out" if j["name"] == "tests (2/2)" else j["conclusion"]}
        for j in COLLECTED["/repos/wx/api/actions/runs/7/jobs"]["jobs"]]}}
    _, f = hub(routes=flows)
    collector_run(f)
    assert [(j, ended) for j, ended, _, _ in f.failures("wx/api", A, ["check"])["check"][2]] == \
        [("tests (2/2)", "cancelled (time limit)")]


def test_a_log_tail_is_the_jobs_own_end_on_one_line():
    from mandately.adapters import github
    assert github.log_tail(LOG) == "Run pytest | FAILED tests/test_x.py::test_y"
    assert github.log_tail("a\nb\n##[error]boom\nlater") == "a | b | error: boom"
    assert github.log_tail("\n".join(f"line {i}" for i in range(40))).startswith("line 10 | ")
    assert github.log_tail("x" * 900) == "..." + "x" * 800


def test_github_starts_the_deploy_workflow_only_while_the_default_branch_is_at_the_judged_commit():
    fake, f = hub()
    assert f.deploy("wx/api", M) == {"sha": M, "workflow": "deploy.yml", "branch": "main"}
    assert fake.sent == [("POST", "/repos/wx/api/actions/workflows/deploy.yml/dispatches", {}, {"ref": "main"})]
    fake, f = hub()
    with pytest.raises(Refused) as e:                       # main moved past what the Shipper judged
        f.deploy("wx/api", N)
    assert str(e.value) == ("github: wx/api was not deployed: main is at 1111111, a commit Mandately has not read yet, "
                            "not at 2222222, the newest merge it judged")
    assert fake.sent == []
    fake, f = hub(flows={})
    with pytest.raises(ValueError, match="names no deploy for wx/api under `deploy_workflows`"):
        f.deploy("wx/api", M)
    assert fake.sent == []
    from mandately.adapters.base import NotStarted
    from mandately.adapters.http import HttpError, TransportError
    for where, answer, raised in ((("GET", "/repos/wx/api/git/ref/heads/main"), 500, NotStarted),
                                  (("POST", DISPATCH), 404, NotStarted), (("POST", DISPATCH), 503, HttpError),
                                  (("POST", DISPATCH), "timeout", TransportError)):
        fake, f = hub(fail={where: answer})
        with pytest.raises(raised) as e:                    # NotStarted: surely not started; else it may have
            f.deploy("wx/api", M)
        assert type(e.value) is raised and fake.posts == (where[0] == "POST")     # a dispatch is never sent twice


def test_github_merges_nothing_when_the_required_checks_cannot_be_read(pol):
    """Branch protection answers 403 to a token without admin, and the change was just pushed: no check has reported,
    so the checks reported so far (none) are not taken for the required ones."""
    from mandately.core import integrator
    fake, f = hub(hidden=True)
    with pytest.raises(PermissionError):
        f.unmet("wx/api", C)
    change = {"ref": "wx/api#21", "repo": "wx/api", "number": 21, "sha": C, "issue": "WX-22", "issue_from": "title"}
    led = SQLiteLedger()
    res = integrator.run(f, None, [change], [change], pol, led, [], at(10))
    assert fake.sent == [] and res.merged == 0
    assert res.failed == ["wx/api#21: did not merge at ccccccc: github: could not read which checks wx/api requires "
                          "on main, so nothing merges there. Reading its branch protection needs a token with read "
                          "access to administration"]


@pytest.mark.parametrize("settings, message", [
    ({"merges": True}, "github: `merges` is false or one of squash, merge, rebase, not True"),
    ({"deploy_workflows": {"wx/web": "deploy.yml"}}, "github: `deploy_workflows` names wx/web, which is not one of "
                                                     "`repos`"),
    ({"deploy_workflows": {"wx/api": ""}}, "github: `deploy_workflows` maps a repository (owner/name) to its deploy "
                                           "workflow's file")])
def test_github_refuses_a_merge_or_deploy_setting_it_cannot_use(settings, message):
    from mandately.adapters import github
    from mandately.adapters.http import NotConnected
    with pytest.raises(NotConnected) as e:
        github.GitHubForge(repos=["wx/api"], token="ghp_x", transport=lambda *a: (200, {}, b"{}"), **settings)
    assert str(e.value) == message


def test_ship_names_changes_by_ref_and_no_other_word_does():
    from mandately.core import commands
    cmd = commands.parse("ship WX-21, wx/api#23 wx/api@0123456789ab: after the fix")
    assert (cmd.targets, cmd.changes, cmd.note) == (("WX-21",), ("wx/api#23", "wx/api@0123456789ab"), "after the fix")
    assert commands.parse("go wx/api#23") is None and commands.parse("ship wx/api#23 now") is None


# --- more than one deploy workflow, their inputs, a check after the deploy (STK-3033) ---------------------------------
APP_AND_WEB = {"wx/api": [
    {"workflow": "app.yml", "paths": ["app/*", "packages/*"], "environment": "app-store",
     "inputs": {"sha": "{sha}", "mode": "ota", "native": False}},
    {"workflow": "web.yml", "environment": "production"}]}


class HubForge(Forge):
    """The stand-in forge's events, with GitHub's own `workflows` and `deploy` behind it (`hub`), so a pass dispatches
    through the real adapter and the test reads what GitHub was sent."""
    capabilities = Forge.capabilities | {"workflows", "run_workflow"}

    def __init__(self, gh) -> None:
        super().__init__()
        self.gh, self.fail = gh, set()          # `fail`: workflows whose dispatch GitHub turns away once

    def workflows(self, repo, paths=None):
        return self.gh.workflows(repo, paths)

    def deploy(self, repo, sha, workflow=None, paths=None, behind=False, **given):
        if workflow in self.fail:
            self.fail.discard(workflow)
            from mandately.adapters.base import NotStarted
            raise NotStarted("fake-git", repo, "GitHub turned the dispatch away: HTTP 422")
        self.deploys.append(workflow)
        return self.gh.deploy(repo, sha, workflow, paths, behind=behind, **given)

    def environment(self, repo, workflow):
        return self.gh.environment(repo, workflow)

    def after(self, repo, workflow):
        return self.gh.after(repo, workflow)

    def run_workflow(self, repo, workflow):
        return self.gh.run_workflow(repo, workflow)

    def workflow_run(self, repo, workflow, since, run=None, skip=()):
        return self.gh.workflow_run(repo, workflow, since, run=run, skip=skip)

    def came_back(self, n: int, minutes: float, sha: str, environment: str, state: str = "success",
                  began: float = 11) -> None:
        self.said.append(Event("git", "deploy.finished", at(minutes), f"wx/api/deployments/{n}", BOT,
                               {"repo": "wx/api", "environment": environment, "sha": sha, "state": state,
                                "via": "deployment", "opened": at(began).strftime("%Y-%m-%dT%H:%M:%SZ")},
                               id=f"g:deploy:{n}"))


def dispatched(fake) -> list[tuple[str, dict]]:
    return [(path.split("/")[-2], body) for method, path, _, body in fake.sent if path.endswith("/dispatches")]


def test_an_app_rollback_keeps_its_change_waiting_after_the_web_deploys_a_newer_commit(pol):
    """Each deploy workflow ships its own changes: the app's rollback to P takes WX-21's change out of the app, and the
    web's later deploy of a newer commit ships none of the app's. WX-21 waits for a `ship` again, though the `ship`
    said before the rollback came after its merge and the repository's newest success holds its commit."""
    fake, gh = hub(flows=APP_AND_WEB)
    board, forge, led = Board(), HubForge(gh), SQLiteLedger()
    forge.came_back(0, 0.5, P, "app-store", began=0)
    forge.came_back(1, 0.6, P, "production", began=0.1)
    forge.pr(21, 1, A, issue="WX-21")
    forge.landed(21, 5, M, "WX-21", paths=("app/screens/home.tsx",))
    board.say(6, "ship")
    run(pol, led, board, forge, 10)
    forge.came_back(2, 13, M, "app-store", began=11)
    run(pol, led, board, forge, 15)
    assert shipper.unshipped("wx/api", led, forge) == []
    forge.came_back(3, 25, P, "app-store", began=24)        # the app rolled back to P
    forge.landed(22, 27, B, "WX-22", paths=("web/x.py",))
    forge.came_back(4, 31, B, "production", began=30)       # the web deploys a newer commit
    run(pol, led, board, forge, 32)
    assert [r.data["merged_sha"] for r in shipper.unshipped("wx/api", led, forge)] == [M]
    assert [r["key"] for r in shipper.waiting(pol, led, forge)] == ["WX-21"]


def test_a_ship_of_a_change_under_app_dispatches_the_app_workflow_with_its_inputs(pol, tmp_path, monkeypatch):
    script = tmp_path / "services.sh"
    script.write_text('printf "%s|%s" "$MANDATELY_PATHS" "${GITHUB_TOKEN:-no token}"\n')
    monkeypatch.setenv("GITHUB_TOKEN", "ghp_secret")         # the machine's token never reaches a team script
    flows = {"wx/api": [dict(APP_AND_WEB["wx/api"][0], inputs={**APP_AND_WEB["wx/api"][0]["inputs"],
                                                                  "services": {"run": f"sh {script}"}}),
                        APP_AND_WEB["wx/api"][1]]}
    fake, gh = hub(flows=flows)
    board, forge, led = Board(), HubForge(gh), SQLiteLedger()
    forge.pr(21, 1, A, issue="WX-21")
    forge.landed(21, 5, M, "WX-21", paths=("app/screens/home.tsx",))
    board.say(6, "ship")
    run(pol, led, board, forge, 10)
    assert dispatched(fake) == [("app.yml", {"ref": "main", "inputs": {
        "sha": M, "mode": "ota", "native": "false", "services": "app/screens/home.tsx|no token"}})]
    [train] = trains(led)
    assert train.data["repos"] == {"wx/api (app.yml)": {
        "state": "riding", "repo": "wx/api", "sha": M, "workflow": "app.yml",
        "why": "Started the deploy of wx/api (app.yml) at 1111111, with the inputs mode, native, services and sha, "
               "for ann's `ship`: 1 request and 1 change."}}
    run(pol, led, board, forge, 11)
    assert forge.deploys == ["app.yml"]                      # once

    forge.came_back(1, 12, M, "production")                  # a web deploy at the same commit, started by hand
    forge.came_back(2, 13, M, "app-store")
    run(pol, led, board, forge, 15)
    [train] = trains(led)
    assert train.state == "shipped" and train.data["repos"]["wx/api (app.yml)"]["deploy"] == "git:wx/api/deployments/2"
    [linked] = [r for r in deploys(led) if "shipped" in r.data]
    assert linked.data["environment"] == "app-store" and linked.data["shipped"]["workflow"] == "app.yml"
    assert linked.data["shipped"]["inputs"] == ["mode", "native", "services", "sha"]      # names, never values


def test_a_run_input_gets_the_last_shipped_commit_and_the_requests_it_carries_with_their_metadata(pol, tmp_path):
    """A team script that decides how to ship (the operating team's app mode, STK-3042 B20) reads the range from the workflow's
    last successful deploy (MANDATELY_BASE, unset before the first) and the requests the deploy carries with their
    metadata (MANDATELY_REQUESTS, JSON): the control plane's shipper read `rides: binary` there (tools/shipper.py
    rides_binary) and diffed the range from the last shipped commit (last_shipped)."""
    script = tmp_path / "mode.sh"
    script.write_text('printf "%s|%s" "${MANDATELY_BASE:-none}" "$MANDATELY_REQUESTS"\n')
    flows = {"wx/api": [dict(APP_AND_WEB["wx/api"][0], inputs={**APP_AND_WEB["wx/api"][0]["inputs"],
                                                                  "mode": {"run": f"sh {script}"}}),
                        APP_AND_WEB["wx/api"][1]]}
    head = {"object": {"sha": M}}
    fake, gh = hub(flows=flows, routes={"/repos/wx/api/git/ref/heads/main": head})
    board, forge, led = Board(), HubForge(gh), SQLiteLedger()
    next(e for e in board.said if e.ref == "WX-22").data["metadata"] = {"rides": "binary"}
    forge.pr(21, 1, A, issue="WX-21")
    forge.landed(21, 5, M, "WX-21", paths=("app/screens/home.tsx",))
    board.say(6, "ship")
    run(pol, led, board, forge, 10)
    base, reqs = dispatched(fake)[0][1]["inputs"]["mode"].split("|", 1)
    assert base == "none" and json.loads(reqs) == [{"issue": "WX-21", "metadata": {}}]
    forge.came_back(2, 13, M, "app-store")
    run(pol, led, board, forge, 15)                          # app.yml shipped M
    forge.pr(22, 16, B, issue="WX-22")
    forge.head = head["object"]["sha"] = N
    forge.landed(22, 20, N, "WX-22", paths=("app/ios/Podfile",))
    board.say(21, "ship", ref="WX-22")
    run(pol, led, board, forge, 25)
    base, reqs = dispatched(fake)[-1][1]["inputs"]["mode"].split("|", 1)
    assert base == M and json.loads(reqs) == [{"issue": "WX-22", "metadata": {"rides": "binary"}}]


def test_a_run_input_that_fails_says_its_last_line_of_errors(tmp_path):
    """A team script that stops a deploy says why on its standard error (the operating team's app ship mode: "the App Store
    released 1.3.3; bump `version` first", STK-3042 B20). Its last line reaches the issue's note; before, only its exit."""
    from mandately.adapters import github
    script = tmp_path / "mode.sh"
    script.write_text('echo "first" >&2\necho "app ship mode: bump version above 1.3.3 first" >&2\nexit 1\n')
    with pytest.raises(ValueError, match=r"exited 1: app ship mode: bump version above 1\.3\.3 first$"):
        github.run_input(f"sh {script}", {"PATH": "/usr/bin:/bin"})


def test_a_run_inputs_files_are_brought_at_the_commit_and_the_base_before_it_runs(tmp_path):
    """In the stack's blobless checkout a file's contents come from the remote on first read, which a run input,
    given no token, cannot do: the files it names (`files:`) are brought first, at the commit and the base, with the
    watch's own access (STK-3042 B20: app/app.config.ts and app/eas.json for the web-only and submit-only exceptions)."""
    from mandately.adapters import github
    origin, clone = tmp_path / "origin", tmp_path / "clone"
    (origin / "app").mkdir(parents=True)
    git = lambda d, *a: subprocess.run(["git", "-C", str(d), "-c", "user.name=t", "-c", "user.email=t@x", *a],  # noqa: E731
                                       check=True, capture_output=True, text=True).stdout.strip()
    (origin / "app" / "app.config.ts").write_text("v1\n")
    git(origin, "init", "-q", "-b", "main"), git(origin, "add", "-A"), git(origin, "commit", "-qm", "v1")
    git(origin, "config", "uploadpack.allowFilter", "true")
    subprocess.run(["git", "clone", "-q", "--filter=blob:none", f"file://{origin}", str(clone)], check=True,
                   capture_output=True)
    shas = []
    for v in ("v2", "v3"):
        (origin / "app" / "app.config.ts").write_text(f"{v}\n")
        git(origin, "commit", "-qam", v)
        shas.append(git(origin, "rev-parse", "HEAD"))
    git(clone, "fetch", "-q", "origin")
    missing = lambda: [x for x in git(clone, "rev-list", "--objects", "--missing=print", "origin/main").split()  # noqa: E731
                       if x.startswith("?")]
    assert len(missing()) == 2                               # both versions' contents are remote
    gh = github.GitHubForge(repos=["wx/api"], token="ghp_x", transport=lambda *a: None, folder=clone,
                            deploy_workflows={"wx/api": [{"workflow": "app.yml", "inputs": {
                                "mode": {"run": "echo ota", "files": ["app/app.config.ts"]}}}]})
    flow = gh.deploy_workflows["wx/api"][0]
    assert gh._inputs("wx/api", shas[1], flow, ["app/app.config.ts"], base=shas[0]) == {"mode": "ota"}
    assert missing() == []                                   # brought before the command ran, which read none
    with pytest.raises(github.NotConnected, match="`files:` lists the repository's files"):
        github.GitHubForge(repos=["wx/api"], token="ghp_x", transport=lambda *a: None, deploy_workflows={
            "wx/api": [{"workflow": "app.yml", "inputs": {"mode": {"run": "echo ota", "files": "app.json"}}}]})


APP_AFTER_WEB = {"wx/api": [dict(APP_AND_WEB["wx/api"][0], after="web.yml"), APP_AND_WEB["wx/api"][1]]}


def both_paths(forge) -> None:
    forge.pr(21, 1, A, issue="WX-21")
    forge.landed(21, 5, M, "WX-21", paths=("app/x.tsx", "src/x.py"))


def test_a_workflow_after_another_starts_once_that_one_shipped_and_at_its_commit(pol):
    """One `ship` sends the app after the api, not beside it: an app usually needs the api it just shipped. A
    deploy_workflows entry's `after` holds its deploy until the one it names shipped on the same word, then starts it at
    the commit that one shipped, though main moved meanwhile: its inputs carry that commit."""
    fake, gh = hub(flows=APP_AFTER_WEB)
    board, forge, led = Board(), HubForge(gh), SQLiteLedger()
    both_paths(forge)
    board.say(6, "ship")
    run(pol, led, board, forge, 10)
    assert [w for w, _ in dispatched(fake)] == ["web.yml"]
    [train] = trains(led)
    assert train.data["repos"]["wx/api (app.yml)"]["state"] == "riding"
    assert train.data["repos"]["wx/api (app.yml)"]["why"] == "Starts after web.yml has shipped, at its commit."
    run(pol, led, board, forge, 11)
    assert [w for w, _ in dispatched(fake)] == ["web.yml"] and led.marks("ship:")      # still waits, still kept

    forge.pr(26, 11, C, issue="WX-22")
    forge.landed(26, 12, G, "WX-22", paths=("app/y.tsx",))   # main moves on while the api deploys
    fake.routes["/repos/wx/api/git/ref/heads/main"] = {"object": {"sha": G}}
    forge.came_back(1, 14, M, "production", began=11)
    run(pol, led, board, forge, 15)
    assert dispatched(fake)[1] == ("app.yml", {"ref": "main", "inputs": {"sha": M, "mode": "ota", "native": "false"}})
    assert led.marks("ship:") == {}
    forge.came_back(2, 17, M, "app-store", began=15)
    run(pol, led, board, forge, 18)
    [train] = trains(led)
    assert train.state == "shipped"
    assert [r.data["merged_sha"] for r in shipper.unshipped("wx/api", led, forge)] == [G]   # merged after M


def test_a_workflow_after_one_that_failed_stops_with_one_note(pol):
    fake, gh = hub(flows=APP_AFTER_WEB)
    board, forge, led = Board(), HubForge(gh), SQLiteLedger()
    both_paths(forge)
    board.say(6, "ship")
    run(pol, led, board, forge, 10)
    forge.came_back(1, 14, M, "production", state="failure", began=11)
    run(pol, led, board, forge, 15)
    run(pol, led, board, forge, 16)
    assert [w for w, _ in dispatched(fake)] == ["web.yml"] and led.marks("ship:") == {}
    note = ("wx/api (app.yml) did not start: it goes after web.yml, whose deploy failed. Say `ship` again once "
            "web.yml has shipped.")
    assert [c for c in board.comments if c[1] == note] == [("WX-21", note, ())]
    [train] = trains(led)
    assert train.data["repos"]["wx/api (app.yml)"]["state"] == "stopped" and train.state == "failed"


def test_a_workflow_after_one_that_owes_nothing_starts_at_once(pol):
    fake, gh = hub(flows=APP_AFTER_WEB)
    board, forge, led = Board(), HubForge(gh), SQLiteLedger()
    forge.pr(21, 1, A, issue="WX-21")
    forge.landed(21, 5, M, "WX-21", paths=("app/x.tsx",))   # only the app's paths: web.yml has nothing to ship
    board.say(6, "ship")
    run(pol, led, board, forge, 10)
    assert [w for w, _ in dispatched(fake)] == ["app.yml"]


def test_a_run_input_runs_in_the_repositorys_folder_wherever_mand_itself_runs(pol, tmp_path, monkeypatch):
    """The stack runs `mand -C /work/rules watch` from /work, so a command named as the docs name it, relative to the
    repository, ran in /work and was never found (STK-3042 B20). It runs in the folder `-C` names (`git_access`)."""
    repo = tmp_path / "repo"
    (repo / ".mandately" / "scripts").mkdir(parents=True)
    (repo / ".mandately" / "scripts" / "mode.sh").write_text('printf "%s|%s" "binary" "$(basename "$PWD")"\n')
    (tmp_path / "elsewhere").mkdir()
    monkeypatch.chdir(tmp_path / "elsewhere")
    flows = {"wx/api": [dict(APP_AND_WEB["wx/api"][0], inputs={**APP_AND_WEB["wx/api"][0]["inputs"],
                                                                  "mode": {"run": "sh .mandately/scripts/mode.sh"}}),
                        APP_AND_WEB["wx/api"][1]]}
    fake, gh = hub(flows=flows, folder=repo)
    board, forge, led = Board(), HubForge(gh), SQLiteLedger()
    forge.pr(21, 1, A, issue="WX-21")
    forge.landed(21, 5, M, "WX-21", paths=("app/ios/Podfile",))
    board.say(6, "ship")
    run(pol, led, board, forge, 10)
    assert dispatched(fake) == [("app.yml", {"ref": "main", "inputs": {"sha": M, "mode": "binary|repo",
                                                                         "native": "false"}})]


def test_changes_on_both_paths_start_both_workflows_and_each_is_retried_on_its_own(pol):
    fake, gh = hub(flows=APP_AND_WEB)
    board, forge, led = Board(), HubForge(gh), SQLiteLedger()
    forge.pr(21, 1, A, issue="WX-21")
    forge.landed(21, 5, M, "WX-21", paths=("app/x.tsx", "src/x.py"))
    forge.fail = {"web.yml"}
    board.say(6, "ship")
    r = run(pol, led, board, forge, 10)
    assert [w for w, _ in dispatched(fake)] == ["app.yml"]
    assert any("wx/api (web.yml): the deploy for ann's `ship` on WX-21: " in f for f in r.unshipped)
    run(pol, led, board, forge, 11)                          # GitHub took it this time; app.yml is not sent again
    assert [w for w, _ in dispatched(fake)] == ["app.yml", "web.yml"] and led.marks("ship:") == {}
    assert dispatched(fake)[1][1] == {"ref": "main"}         # web.yml has no inputs
    forge.came_back(1, 13, M, "app-store")
    run(pol, led, board, forge, 14)
    assert trains(led)[0].state == "riding"                  # web.yml has not come back yet
    forge.came_back(2, 15, M, "production", state="failure")
    run(pol, led, board, forge, 16)
    [train] = trains(led)
    assert train.state == "failed"
    assert {u: s["state"] for u, s in train.data["repos"].items()} == {"wx/api (app.yml)": "shipped",
                                                                      "wx/api (web.yml)": "failed"}
    assert board.comments[0][1].startswith("ASK (ship): The deploy of wx/api (web.yml) at 1111111 failed.")


def test_one_workflows_success_never_ships_what_another_still_owes(pol):
    """A ship carries A (app/) and B (src/, the web's). app.yml fails and web.yml succeeds: B is shipped, A is not, and
    the next `ship` carries A again and starts only app.yml."""
    fake, gh = hub(flows=APP_AND_WEB, routes={"/repos/wx/api/git/ref/heads/main": {"object": {"sha": N}}})
    board, forge, led = Board(), HubForge(gh), SQLiteLedger()
    forge.pr(21, 1, A, issue="WX-21")
    forge.landed(21, 5, M, "WX-21", paths=("app/x.tsx",))
    forge.pr(23, 2, C, issue="WX-21")
    forge.landed(23, 6, N, "WX-21", paths=("src/y.py",))
    board.say(7, "ship")
    run(pol, led, board, forge, 10)
    assert [w for w, _ in dispatched(fake)] == ["app.yml", "web.yml"]
    forge.came_back(1, 13, N, "app-store", state="failure")
    forge.came_back(2, 14, N, "production")
    run(pol, led, board, forge, 15)
    assert trains(led)[0].state == "failed" and "`rollforward`" in board.comments[-1][1]
    assert [r.data["merged_sha"] for r in shipper.unshipped("wx/api", led, forge)] == [M]
    assert [r.data["merged_sha"] for r in shipper.unshipped("wx/api", led)] == []    # one deploy: any success ships
    board.say(20, "ship")
    run(pol, led, board, forge, 21)
    assert [w for w, _ in dispatched(fake)] == ["app.yml", "web.yml", "app.yml"]
    again = led.get("mandately:train/b:20")
    assert again.data["repos"] == {"wx/api (app.yml)": {
        "state": "riding", "repo": "wx/api", "sha": N, "workflow": "app.yml",
        "why": "Started the deploy of wx/api (app.yml) at 2222222, with the inputs mode, native and sha, for ann's "
               "`ship`: 1 request and 1 change."}}


def test_each_workflow_starts_with_its_own_changes_requests_and_paths(pol, tmp_path):
    """A ship carries WX-21's change under app/ and WX-22's under src/: each workflow starts with the changes it
    carries, as one that starts after another does, so its line counts its own, its input's command gets its own paths
    (MANDATELY_PATHS) and its mark keeps its own requests. The `ship` each request needs is still read across the
    repository, before any start."""
    script = tmp_path / "paths.sh"
    script.write_text('printf "%s" "$MANDATELY_PATHS" | tr "\\n" ","\n')
    flows = {"wx/api": [dict(APP_AND_WEB["wx/api"][0], inputs={"paths": {"run": f"sh {script}"}}),
                        dict(APP_AND_WEB["wx/api"][1], inputs={"paths": {"run": f"sh {script}"}})]}
    fake, gh = hub(flows=flows, routes={"/repos/wx/api/git/ref/heads/main": {"object": {"sha": N}}})
    board, forge, led = Board(), HubForge(gh), SQLiteLedger()
    forge.pr(21, 1, A, issue="WX-21")
    forge.landed(21, 5, M, "WX-21", paths=("app/x.tsx", "packages/copy.json"))
    forge.pr(22, 2, C, issue="WX-22")
    forge.landed(22, 6, N, "WX-22", paths=("src/y.py",))
    board.say(7, "ship WX-21 WX-22")
    run(pol, led, board, forge, 10)
    assert dispatched(fake) == [("app.yml", {"ref": "main", "inputs": {"paths": "app/x.tsx,packages/copy.json"}}),
                                ("web.yml", {"ref": "main", "inputs": {"paths": "src/y.py"}})]
    [train] = trains(led)
    assert [train.data["repos"][f"wx/api ({w})"]["why"] for w in ("app.yml", "web.yml")] == [
        f"Started the deploy of wx/api ({w}) at 2222222, with the inputs paths, for ann's `ship`: 1 request and 1 "
        "change." for w in ("app.yml", "web.yml")]
    marks = {m["unit"]: m for m in map(json.loads, led.marks("deploy:").values())}
    assert {u: ([r["key"] for r in m["requests"]], m["changes"]) for u, m in marks.items()} == {
        "wx/api (app.yml)": (["WX-21"], ["wx/api#21"]), "wx/api (web.yml)": (["WX-22"], ["wx/api#22"])}
    assert marks["wx/api (app.yml)"]["requests"][0]["ship_by"] == "ann"


def test_a_turned_away_workflow_is_started_on_the_next_pass_though_another_shipped_meanwhile(pol):
    fake, gh = hub(flows=APP_AND_WEB)
    board, forge, led = Board(), HubForge(gh), SQLiteLedger()
    forge.pr(21, 1, A, issue="WX-21")
    forge.landed(21, 5, M, "WX-21", paths=("app/x.tsx", "src/x.py"))
    forge.fail = {"web.yml"}
    board.say(6, "ship")
    run(pol, led, board, forge, 10)
    forge.came_back(1, 10.5, M, "app-store", began=10)      # the app's deploy is back before web.yml is tried again
    run(pol, led, board, forge, 11)
    assert [w for w, _ in dispatched(fake)] == ["app.yml", "web.yml"] and led.marks("ship:") == {}
    forge.came_back(2, 12, M, "production")
    run(pol, led, board, forge, 13)
    [train] = trains(led)
    assert train.state == "shipped" and shipper.unshipped("wx/api", led, forge) == []


def test_a_turned_away_workflow_a_deploy_by_hand_shipped_meanwhile_starts_nothing(pol):
    fake, gh = hub(flows=APP_AND_WEB)
    board, forge, led = Board(), HubForge(gh), SQLiteLedger()
    forge.pr(21, 1, A, issue="WX-21")
    forge.landed(21, 5, M, "WX-21", paths=("app/x.tsx", "src/x.py"))
    forge.fail = {"web.yml"}
    board.say(6, "ship")
    run(pol, led, board, forge, 10)
    forge.came_back(1, 10.5, M, "production", began=10)     # web.yml, started by hand before the retry
    run(pol, led, board, forge, 11)
    assert [w for w, _ in dispatched(fake)] == ["app.yml"] and led.marks("ship:") == {}
    [train] = trains(led)
    assert train.data["repos"]["wx/api (web.yml)"] == {
        "state": "stopped", "repo": "wx/api", "why": "Another deploy shipped wx/api (web.yml)'s changes before this "
                                                     "train started it, so it starts nothing there."}


def test_two_checks_of_one_workflow_started_together_each_read_their_own_run(with_ship):
    pol = with_ship("smoke:\n  - {workflow: live.yml}\n")
    runs = [{"id": 7, "status": "completed", "conclusion": "success", "created_at": "2026-11-16T09:15:10Z",
             "html_url": "u7"},
            {"id": 8, "status": "in_progress", "created_at": "2026-11-16T09:15:20Z", "html_url": "u8"}]
    fake, gh = hub(flows=APP_AND_WEB, routes={
        "/repos/wx/api/actions/workflows/live.yml/runs": lambda q: {"workflow_runs": list(runs)},
        "/repos/wx/api/actions/runs/8": lambda q: runs[1]})
    board, forge, led = Board(), HubForge(gh), SQLiteLedger()
    forge.pr(21, 1, A, issue="WX-21")
    forge.landed(21, 5, M, "WX-21", paths=("app/x.tsx", "src/x.py"))
    board.say(6, "ship")
    run(pol, led, board, forge, 10)
    forge.came_back(1, 13, M, "app-store")
    forge.came_back(2, 14, M, "production")
    run(pol, led, board, forge, 15)                          # both deploys succeeded: live.yml starts twice
    assert [w for w, _ in dispatched(fake)] == ["app.yml", "web.yml", "live.yml", "live.yml"]
    run(pol, led, board, forge, 16)
    [mark] = [json.loads(m) for m in led.marks("live:").values()]
    assert mark["unit"] == "wx/api (web.yml)" and mark["flows"][0]["run"] == 8          # 7 is the app's
    runs[1].update(status="completed", conclusion="failure")
    runs.append({"id": 9, "status": "completed", "conclusion": "success", "created_at": "2026-11-16T09:15:05Z",
                 "html_url": "u9"})                          # a run started by hand, earlier still: never read for it
    run(pol, led, board, forge, 17)
    [train] = trains(led)
    assert {u: s["state"] for u, s in train.data["repos"].items()} == {"wx/api (app.yml)": "shipped",
                                                                      "wx/api (web.yml)": "failed"}
    assert train.data["repos"]["wx/api (web.yml)"]["why"] == (
        "The check of wx/api (web.yml) at 1111111 failed: live.yml concluded failure (u8).")


def test_a_change_no_workflow_is_for_gets_one_reply_and_nothing_starts(pol):
    fake, gh = hub(flows={"wx/api": [{"workflow": "app.yml", "paths": ["app/*"], "environment": "app-store"},
                                     {"workflow": "web.yml", "paths": ["web/*"], "environment": "production"}]})
    board, forge, led = Board(), HubForge(gh), SQLiteLedger()
    merged_c(forge)                                          # src/x.py: neither app/ nor web/
    board.say(6, "ship")
    run(pol, led, board, forge, 10)
    run(pol, led, board, forge, 11)
    assert fake.sent == [] and board.comments == [
        ("WX-21", "wx/api was not deployed: none of its deploy workflows is for the paths its changes touch.", ())]
    assert trains(led)[0].state == "stopped"


class CheckingForge(Forge):
    """A forge that also runs a workflow after a deploy, whose run answers `answer` once started."""
    capabilities = Forge.capabilities | {"run_workflow"}

    def __init__(self) -> None:
        super().__init__()
        self.ran: list[tuple[str, str]] = []
        self.answer: dict | None = None

    def run_workflow(self, repo, workflow):
        self.ran.append((repo, workflow))
        return {"workflow": workflow, "branch": "main"}

    def workflow_run(self, repo, workflow, since, run=None, skip=()):
        return self.answer


@pytest.mark.parametrize("ends", ["failure", "late", "success"])
def test_a_failed_live_check_leaves_the_ship_failed_and_offers_rollback(with_ship, monkeypatch, ends):
    pol = with_ship("deploy: {within_min: 30}\nsmoke:\n  - {url: 'https://api.example.com/health'}\n"
                    "  - {workflow: live-check.yml}\n  - {workflow: other.yml, deploy: app.yml}\n")
    monkeypatch.setattr(shipper, "fetch", lambda url: 200)
    board, forge, led = Board(), CheckingForge(), SQLiteLedger()
    forge.deployed(0, 0.5, P, began=0)
    merged_c(forge)
    board.say(6, "ship")
    run(pol, led, board, forge, 10)
    forge.deployed(1, 13, M, began=11)
    run(pol, led, board, forge, 15)
    [train] = trains(led)
    assert train.state == "riding" and train.data["repos"]["wx/api"]["why"] == (
        "The deploy of wx/api at 1111111 succeeded, and 1 smoke check passed; it has shipped once live-check.yml "
        "concludes success.")
    assert forge.ran == [("wx/api", "live-check.yml")]       # other.yml follows app.yml, not deploy.yml
    forge.answer = {"state": "running", "url": "https://github.com/wx/api/actions/runs/7"}
    run(pol, led, board, forge, 20)
    assert trains(led)[0].state == "riding" and forge.ran == [("wx/api", "live-check.yml")] and board.comments == []
    if ends != "late":
        forge.answer = {"state": ends, "url": "https://github.com/wx/api/actions/runs/7"}
    run(pol, led, board, forge, 46)
    [train] = trains(led)
    assert led.marks("live:") == {}
    if ends == "success":
        assert (train.state, train.data["repos"]["wx/api"]["why"]) == (
            "shipped", "The deploy of wx/api at 1111111 succeeded, and 2 smoke checks passed.")
        assert board.comments == []
        return
    red = ("live-check.yml concluded failure (https://github.com/wx/api/actions/runs/7)" if ends == "failure" else
           "live-check.yml did not conclude within 30 minutes")
    assert (train.state, train.outcome) == ("failed", "failed")
    assert board.comments == [("WX-21", ask_text(
        "The check of wx/api failed after its deploy.",
        f"{red}. Nothing rolls back on its own. (ship.smoke@{pol.version[:8]})",
        ["- `rollback`: Mandately puts back 9999999, the deploy before it (recommended)",
         "- `rollforward`: the deploy stays, and the fix ships with the next `ship`",
         "- `hold`: nothing more happens until someone says otherwise"],
        "nothing is rolled back; wx/api stays as the deploy left it."), ("ann",))]
    board.say(50, "rollback")
    run(pol, led, board, forge, 51)
    assert trains(led)[0].data["rollback"]["wx/api"]["to"] == P


def test_a_live_check_the_git_connection_cannot_run_fails_the_ship(with_ship):
    pol = with_ship("smoke:\n  - {workflow: live-check.yml}\n")
    board, forge, led = Board(), Forge(), SQLiteLedger()
    merged_c(forge)
    board.say(6, "ship")
    run(pol, led, board, forge, 10)
    forge.deployed(1, 13, M, began=11)
    run(pol, led, board, forge, 15)
    run(pol, led, board, forge, 16)
    [train] = trains(led)
    assert train.state == "failed" and train.data["repos"]["wx/api"]["why"] == (
        "The check of wx/api at 1111111 failed: live-check.yml not run: the git connection does not run a workflow.")


def test_github_chooses_its_deploy_workflows_by_the_changed_paths():
    _, gh = hub(flows={"wx/api": [{"workflow": "app.yml", "paths": ["app/*"], "environment": "app-store"},
                                  {"workflow": "web.yml", "environment": "production"},
                                  {"workflow": "docs.yml", "paths": ["docs/*", "app/README.md"], "environment": "docs"}]})
    assert gh.workflows("wx/api", ["app/x.tsx"]) == ["app.yml"]
    assert gh.workflows("wx/api", ["src/x.py"]) == ["web.yml"]                  # the rest
    assert gh.workflows("wx/api", ["app/README.md"]) == ["app.yml", "docs.yml"]
    assert gh.workflows("wx/api", ["app/x.tsx", "src/x.py"]) == ["app.yml", "web.yml"]
    assert gh.workflows("wx/api", None) == ["app.yml", "web.yml", "docs.yml"]    # paths unseen: every one
    assert gh.workflows("wx/web", ["src/x.py"]) == []
    assert (gh.environment("wx/api", "docs.yml"), gh.environment("wx/api", "ios.yml")) == ("docs", None)
    _, one = hub()
    assert one.workflows("wx/api", []) == one.workflows("wx/api", ["anything"]) == ["deploy.yml"]
    assert one.environment("wx/api", "deploy.yml") is None    # one workflow: it needs no environment of its own


def test_github_sends_a_deploys_inputs_and_names_a_workflow_when_it_has_several(tmp_path):
    fake, gh = hub(flows=APP_AND_WEB)
    assert gh.deploy("wx/api", M, "app.yml", ["app/x.tsx"]) == {
        "sha": M, "workflow": "app.yml", "branch": "main", "inputs": ["mode", "native", "sha"],
        "values": {"mode": "ota", "native": "false", "sha": M}, "environment": "app-store"}
    assert fake.sent == [("POST", "/repos/wx/api/actions/workflows/app.yml/dispatches", {},
                          {"ref": "main", "inputs": {"sha": M, "mode": "ota", "native": "false"}})]
    for workflow, message in ((None, "the git connection names 2 deploy workflows for wx/api, so a deploy names the one "
                                     "it starts"),
                              ("ios.yml", "the git connection names no deploy workflow ios.yml for wx/api")):
        with pytest.raises(ValueError) as e:
            gh.deploy("wx/api", M, workflow)
        assert str(e.value) == message
    (tmp_path / "fail.sh").write_text("exit 3\n")
    fake, gh = hub(flows={"wx/api": [{"workflow": "deploy.yml", "inputs": {"services": {"run": f"sh {tmp_path}/fail.sh"}}}]})
    with pytest.raises(ValueError) as e:
        gh.deploy("wx/api", M)
    assert str(e.value) == f"the input `services` of deploy.yml has no value: `sh {tmp_path}/fail.sh` exited 3"
    assert fake.sent == [] and fake.calls == []                 # before any read of GitHub
    with pytest.raises(ValueError) as e:                        # the same inputs, read before a deploy starts
        gh.inputs("wx/api", M)
    assert str(e.value) == f"the input `services` of deploy.yml has no value: `sh {tmp_path}/fail.sh` exited 3"
    fake, gh = hub(flows=APP_AND_WEB, writes=False)             # a read, with writes off too
    assert gh.inputs("wx/api", M, "app.yml", ["app/x.tsx"]) == {"sha": M, "mode": "ota", "native": "false"}
    assert gh.inputs("wx/api", M, "web.yml") == {} and fake.sent == [] and fake.calls == []
    with pytest.raises(ValueError, match="names 2 deploy workflows for wx/api, so a deploy names the one it starts"):
        gh.inputs("wx/api", M)


def test_github_runs_a_check_workflow_and_reads_the_first_run_it_started():
    from mandately.adapters.base import NotStarted
    from datetime import timezone
    since = at(20)
    runs = [{"id": 9, "status": "in_progress", "created_at": "2026-11-16T09:25:00Z", "html_url": "u9"},
            {"id": 8, "status": "completed", "conclusion": "failure", "created_at": "2026-11-16T09:21:00Z",
             "html_url": "u8"},
            {"id": 7, "status": "completed", "conclusion": "success", "created_at": "2026-11-16T09:10:00Z",
             "html_url": "u7"}]
    fake, gh = hub(routes={"/repos/wx/api/actions/workflows/live.yml/runs": lambda q: {"workflow_runs": runs},
                           "/repos/wx/api/actions/runs/9": lambda q: runs[0]})
    assert gh.run_workflow("wx/api", "live.yml") == {"workflow": "live.yml", "branch": "main"}
    assert fake.sent == [("POST", "/repos/wx/api/actions/workflows/live.yml/dispatches", {}, {"ref": "main"})]
    assert gh.workflow_run("wx/api", "live.yml", since) == {"id": 8, "state": "failure", "url": "u8"}
    path, query = fake.calls[-1]
    assert query == {"event": "workflow_dispatch", "created": ">=2026-11-16T09:20:00Z", "per_page": "100"}
    assert gh.workflow_run("wx/api", "live.yml", since, skip=[8]) == {"id": 9, "state": "running", "url": "u9"}
    assert gh.workflow_run("wx/api", "live.yml", since, skip=[8, 9]) is None     # each run claimed by another check
    assert gh.workflow_run("wx/api", "live.yml", since, run=9) == {"id": 9, "state": "running", "url": "u9"}
    assert fake.calls[-1][0] == "/repos/wx/api/actions/runs/9"
    runs[1].update(status="queued", conclusion=None)
    assert gh.workflow_run("wx/api", "live.yml", since) == {"id": 8, "state": "running", "url": "u8"}
    assert gh.workflow_run("wx/api", "live.yml", since.astimezone(timezone.utc) + timedelta(hours=1)) is None
    fake, gh = hub(fail={("POST", "/repos/wx/api/actions/workflows/live.yml/dispatches"): 422})
    with pytest.raises(NotStarted):
        gh.run_workflow("wx/api", "live.yml")
    _, off = hub(writes=False)
    with pytest.raises(WritesOff):
        off.run_workflow("wx/api", "live.yml")


@pytest.mark.parametrize("flows, message", [
    ({"wx/api": []}, "github: `deploy_workflows` maps a repository (owner/name) to its deploy workflow's file"),
    ({"wx/api": [{"workflow": "a.yml", "on": "push"}]},
     "github: deploy_workflows.wx/api[0] takes `workflow`, `paths`, `inputs`, `environment` and `after`"),
    ({"wx/api": [{"paths": ["app/*"]}]}, "github: deploy_workflows.wx/api[0].workflow is the workflow's file"),
    ({"wx/api": [{"workflow": "a.yml", "paths": "app/*"}]}, "github: deploy_workflows.wx/api[0].paths is a list of "
                                                             "path patterns"),
    ({"wx/api": [{"workflow": "a.yml", "inputs": {"x": {"run": ""}}}]},
     "github: deploy_workflows.wx/api[0].inputs.x is a value, or `run:` and the command that prints it"),
    ({"wx/api": [{"workflow": "a.yml", "inputs": {"x": [1]}}]},
     "github: deploy_workflows.wx/api[0].inputs.x is a value, or `run:` and the command that prints it"),
    ({"wx/api": [{"workflow": "a.yml", "environment": ""}]},
     "github: deploy_workflows.wx/api[0].environment names the deployment environment its deploy comes back from"),
    ({"wx/api": ["a.yml", {"workflow": "a.yml", "paths": ["app/*"]}]}, "github: deploy_workflows.wx/api names a.yml "
                                                                        "twice"),
    ({"wx/api": [{"workflow": "app.yml", "paths": ["app/*"], "environment": "app-store"}, "web.yml"]},
     "github: deploy_workflows.wx/api lists 2 workflows, so each names the `environment` its deploy comes back from, "
     "and web.yml names none"),
    ({"wx/api": [{"workflow": "app.yml", "paths": ["app/*"], "environment": "production"},
                 {"workflow": "web.yml", "environment": "Production"}]},
     "github: deploy_workflows.wx/api names the environment production twice, so a deploy there could not be told "
     "apart")])
def test_github_names_the_mistake_in_a_deploy_workflow_list(flows, message):
    from mandately.adapters import github
    from mandately.adapters.http import NotConnected
    with pytest.raises(NotConnected) as e:
        github.GitHubForge(repos=["wx/api"], token="ghp_x", transport=lambda *a: (200, {}, b"{}"),
                           deploy_workflows=flows)
    assert str(e.value) == message


@pytest.mark.parametrize("text, message", [
    ("smoke:\n  - {workflow: live.yml, status: 200}", "ship.yml: smoke[0]: a `workflow` check takes no `url`, "
                                                     "`status`, `json`, `tries` or `timeout`"),
    ("smoke:\n  - {workflow: ''}", "ship.yml: smoke[0].workflow names the workflow file the git connection runs, such "
                                   "as smoke.yml"),
    ("smoke:\n  - {workflow: live.yml, deploy: 3}", "ship.yml: smoke[0].deploy names one deploy workflow, such as "
                                                    "deploy.yml"),
    ("smoke:\n  - {workflow: live.yml, after: web.yml}", "ship.yml: smoke[0] takes `url`, `status`, `json`, `tries`, "
                                                         "`timeout`, `workflow`, `repo`, `deploy` and `when`")])
def test_a_smoke_check_may_be_a_workflow_for_one_deploy_workflow(with_ship, text, message):
    got = with_ship("smoke:\n  - {workflow: live.yml, repo: wx/web}\n  - {url: 'https://x.example.com', deploy: app.yml}\n")
    assert got.ship["smoke"] == [{"workflow": "live.yml", "when": ["repo_wx/web"]},
                                 {"url": "https://x.example.com", "status": 200, "when": ["deploy_app.yml"]}]
    with pytest.raises(policy.PolicyError) as e:
        with_ship(text)
    assert str(e.value) == message
