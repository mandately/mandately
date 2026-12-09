"""Rule proposals (STK-2687): the same ask answered the same way on three issues becomes one pull request that changes
that one line of `.mandately/classes.yml`, opened once through the git connection; with its writes off it is recorded
and nothing is opened. Against a board and a forge in memory: no test touches the network."""
from __future__ import annotations

import dataclasses

import difflib
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from mandately.adapters.base import WritesOff
from mandately.core import health, policy, proposals, watch
from mandately.core.events import Actor, Event
from mandately.core.ledger import Row, SQLiteLedger
from mandately.evidence import chain
from mandately.core import lines as core_lines
from conftest import FakeBoard, FakeForge

PACKS = Path(__file__).resolve().parents[1] / "src" / "mandately" / "packs"
T0 = datetime(2026, 11, 23, 9, 0, tzinfo=timezone.utc)
ANN, DEV = "ann@wexby.example", "dev@wexby.example"
AGENT = Actor("agent-claude", "Claude", "agent")
REPO = "wexby/rules"
START = "classes.C.start@abcdef12"


def mins(n: float) -> datetime:
    return T0 + timedelta(minutes=n)


class Board(FakeBoard):
    """A board in memory: the events it holds, its members, and the comments posted on it."""
    name = "memory"
    writes = True

    def __init__(self, events: list[Event]) -> None:
        self.held, self.posted = events, []

    def events(self, since, until=None):
        return [e for e in self.held if since <= e.at < until]

    def people(self):
        return [Actor(ANN, "Ann"), Actor(DEV, "Dev"), AGENT]

    def comment(self, ref, text, mention=()):
        self.posted.append((ref, text, list(mention)))
        return f"c{len(self.posted)}"


class Forge(FakeForge):
    """A git connection in memory: the events it holds, and the pull requests `propose` opened."""
    name = "memory"
    capabilities = frozenset({"propose"})

    def __init__(self, writes: bool = True, refuse: Exception | None = None) -> None:
        self.held: list[Event] = []
        self.writes, self.refuse, self.opened = writes, refuse, []

    def events(self, since, until=None):
        return [e for e in self.held if since <= e.at < until]

    def propose(self, repo, path, text, title, body, branch):
        if not self.writes:
            raise WritesOff("memory", "git")
        if self.refuse is not None:
            raise self.refuse
        if any(o["branch"] == branch for o in self.opened):
            raise ValueError(f"the branch {branch} is there already: an equal proposal is open")
        self.opened.append({"repo": repo, "path": path, "text": text, "title": title, "body": body, "branch": branch})
        n = len(self.opened)
        return {"ref": f"{repo}#{n}", "url": f"https://git.example/{repo}/pull/{n}", "branch": branch, "number": n}


@pytest.fixture
def pol(tmp_path: Path) -> policy.PolicySet:
    d = tmp_path / ".mandately"
    shutil.copytree(PACKS / "default", d)
    (d / "people.yml").write_text(f"owner: [{ANN}]\nroles:\n  release: [{ANN}, {DEV}]\n  go: [{ANN}]\n"
                                  f"  ship: [{ANN}]\nagents: [agent-claude]\n")
    return policy.load(d)


def ev(kind: str, n: float, eid: str, ref: str, who: Actor = Actor(ANN, "Ann"), **data) -> Event:
    return Event("board", kind, mins(n), ref, who, data, id=eid)


def started(ref: str, n: float) -> list[Event]:
    """`ref`, class C: Ann files it, the agent starts it with nobody's release, so the watch asks for one."""
    return [ev("issue.created", n, f"{ref}:c", ref, status="todo", impact="C", title=f"Work {ref}"),
            ev("issue.status", n + 1, f"{ref}:s", ref, AGENT, **{"from": "todo", "to": "in_progress"})]


def released(ref: str, n: float, who: Actor = Actor(ANN, "Ann"), word: str = "release") -> Event:
    return ev("issue.comment", n, f"{ref}:r{n:g}", ref, who, text=word)


def git(kind: str, n: float, number: int, **data) -> Event:
    return Event("git", kind, mins(n), f"{REPO}#{number}", Actor(ANN, "Ann"), {"repo": REPO, "number": number, **data},
                 id=f"git:{kind}:{number}")


def run(pol, led, board, forge, n: float, first: bool = False) -> watch.PassResult:
    return watch.run_once(pol, led, board, forge, start=T0 - timedelta(minutes=5) if first else None, now=mins(n),
                          rules_repo=REPO)


def asked_and_released(issues: list[str], at: float) -> list[Event]:
    """Each issue started by the agent at `at`, then released by Ann 20 minutes later."""
    out = []
    for i, ref in enumerate(issues):
        out += started(ref, at + i)
    return out + [released(ref, at + 20 + i) for i, ref in enumerate(issues)]


def changed_lines(before: str, after: str) -> list[str]:
    return [ln for ln in difflib.unified_diff(before.splitlines(), after.splitlines(), lineterm="", n=0)
            if ln[:1] in "+-" and not ln.startswith(("+++", "---"))]


# --- the watch opens it once --------------------------------------------------------------------------------------
def test_three_issues_released_the_same_way_open_one_pull_request_and_a_second_pass_opens_nothing(pol, tmp_path):
    board, forge = Board(asked_and_released(["WX-1", "WX-2", "WX-3"], 0)), Forge()
    path = tmp_path / "ledger.db"
    led = SQLiteLedger(path)
    r = run(pol, led, board, forge, 15, first=True)          # three asks posted, nobody answered yet
    assert r.posted == 3 and forge.opened == [] and r.proposals.proposed == 0

    r = run(pol, led, board, forge, 40)                       # Ann releases all three
    assert r.answered == 3 and r.proposals.proposed == 1
    (pr,) = forge.opened
    assert (pr["repo"], pr["path"], pr["title"]) == \
        (REPO, ".mandately/classes.yml", "Class C work starts without a release")
    source = pol.source["classes.yml"]
    assert changed_lines(source, pr["text"]) == [
        "-  C: {name: what users see, start: release, merge: go, ship: ship, depth: accept, autogo_on_check: true}",
        "+  C: {name: what users see, start: alone, merge: go, ship: ship, depth: accept, autogo_on_check: true}"]
    assert "# Impact classes: how much a piece of work can do" in pr["text"]       # comments kept
    assert pr["body"].startswith("Your rules ask for a `release` before class C work starts. On 3 issues, the answer "
                                 "was `release`:\n\n- WX-1: `release` from ann@wexby.example, 09:20 UTC on 23 November "
                                 "2026\n- WX-2: ")
    assert "Before: `C: {name: what users see, start: release, merge: go, ship: ship, depth: accept, autogo_on_check: " \
           "true}`\nAfter: `C: {name: what users see, start: alone, merge: go, ship: ship, depth: accept, " \
           "autogo_on_check: true}`" in pr["body"]
    assert "Your sensitive.yml holds this file for the owner's go, so this merges when the owner says `go`." \
        in pr["body"]
    assert pr["branch"].startswith("mandately/policy-classes-c-start-")

    row = led.get("policy:classes.C.start/1")
    assert (row.kind, row.state, row.closed, row.owner) == ("proposal", "open", None, "owner")
    assert row.refs == ["board:WX-1", "board:WX-2", "board:WX-3"]
    assert (row.data["pull_request"], row.data["round"], row.data["word"]) == (f"{REPO}#1", 1, "release")
    (t,) = led.transitions("policy:classes.C.start/1")
    assert (t.rule, t.to_state, t.actor_type) == ("policy.proposed", "open", "bot")
    assert t.reason == f"Proposed {REPO}#1: Class C work starts without a release. It merges on the owner's go."

    # a second pass, a later one, and a restart on the same file: nothing more
    run(pol, led, board, forge, 41)
    run(pol, led, board, forge, 300)
    run(pol, SQLiteLedger(path), board, forge, 310)
    assert len(forge.opened) == 1 and len(list(led.rows(kind="proposal"))) == 1
    assert chain.verify(led.chain()) == []


def test_with_writes_off_it_is_recorded_once_and_opened_when_they_come_on(pol):
    board, forge = Board(asked_and_released(["WX-1", "WX-2", "WX-3"], 0)), Forge(writes=False)
    led = SQLiteLedger()
    run(pol, led, board, forge, 15, first=True)
    r = run(pol, led, board, forge, 40)
    assert (r.proposals.proposed, r.proposals.shadow) == (0, 1) and forge.opened == []
    row = led.get("policy:classes.C.start/1")
    assert (row.state, row.data["pull_request"]) == ("shadow", None)
    (t,) = led.transitions(row.id)
    assert (t.rule, t.reason) == ("policy.would_propose", "Would propose: Class C work starts without a release. "
                                                          "Nothing was opened: the git connection's writes are off.")
    run(pol, led, board, forge, 50)
    assert len(list(led.transitions(row.id))) == 1 and forge.opened == []

    forge.writes = True                                       # the rules-on week
    r = run(pol, led, board, forge, 60)
    assert r.proposals.proposed == 1 and len(forge.opened) == 1
    row = led.get(row.id)
    assert (row.state, row.data["pull_request"]) == ("open", f"{REPO}#1")
    assert [(t.from_state, t.to_state, t.rule) for t in led.transitions(row.id)] == \
        [(None, "shadow", "policy.would_propose"), ("shadow", "open", "policy.proposed")]


def test_with_no_rules_repository_nothing_is_opened(pol):
    board, forge = Board(asked_and_released(["WX-1", "WX-2", "WX-3"], 0)), Forge()
    led = SQLiteLedger()
    watch.run_once(pol, led, board, forge, start=T0 - timedelta(minutes=5), now=mins(15))
    watch.run_once(pol, led, board, forge, now=mins(40))
    assert forge.opened == [] and led.get("policy:classes.C.start/1").state == "shadow"
    (t,) = led.transitions("policy:classes.C.start/1")
    assert t.reason.endswith("Nothing was opened: the rules' repository is on no git connection.")


def test_closed_without_a_merge_waits_for_three_new_answers(pol):
    tl = asked_and_released(["WX-1", "WX-2", "WX-3"], 0)
    board, forge = Board(tl), Forge()
    led = SQLiteLedger()
    run(pol, led, board, forge, 15, first=True)
    run(pol, led, board, forge, 40)
    forge.held.append(git("pr.closed", 45, 1))
    r = run(pol, led, board, forge, 50)
    row = led.get("policy:classes.C.start/1")
    assert r.proposals.closed == 1 and (row.state, row.outcome, row.closed) == ("declined", "declined", mins(45))
    assert list(led.transitions(row.id))[-1].reason == (f"{REPO}#1 closed without a merge. The rule is proposed again "
                                                        "after 3 more answers like these.")
    assert len(forge.opened) == 1

    tl += asked_and_released(["WX-4", "WX-5"], 60)            # two new answers: not yet
    run(pol, led, board, forge, 70)
    run(pol, led, board, forge, 90)
    assert len(forge.opened) == 1 and led.get("policy:classes.C.start/2") is None

    tl += asked_and_released(["WX-6"], 100)                   # the third: proposed again, on a branch of its own
    run(pol, led, board, forge, 110)
    run(pol, led, board, forge, 130)
    assert len(forge.opened) == 2 and forge.opened[0]["branch"] != forge.opened[1]["branch"]
    second = led.get("policy:classes.C.start/2")
    assert second.state == "open" and second.refs == ["board:WX-4", "board:WX-5", "board:WX-6"]


def test_merged_closes_it_and_the_rule_reading_alone_proposes_nothing(pol, tmp_path):
    board, forge = Board(asked_and_released(["WX-1", "WX-2", "WX-3"], 0)), Forge()
    led = SQLiteLedger()
    run(pol, led, board, forge, 15, first=True)
    run(pol, led, board, forge, 40)
    forge.held.append(git("pr.merged", 45, 1, paths=[".mandately/classes.yml"]))
    run(pol, led, board, forge, 50)
    row = led.get("policy:classes.C.start/1")
    assert (row.state, row.closed) == ("merged", mins(45))
    assert list(led.transitions(row.id))[-1].rule == "policy.merged"

    d = tmp_path / ".mandately"                               # the rules as merged
    (d / "classes.yml").write_text(forge.opened[0]["text"])
    now_alone = policy.load(d)
    assert now_alone.classes["C"].start == "alone"
    assert proposals.due(now_alone, led) == []


def test_the_rules_reading_alone_close_an_open_proposal_whose_merge_was_not_seen(pol, tmp_path):
    board, forge = Board(asked_and_released(["WX-1", "WX-2", "WX-3"], 0)), Forge()
    led = SQLiteLedger()
    run(pol, led, board, forge, 15, first=True)
    run(pol, led, board, forge, 40)
    d = tmp_path / ".mandately"
    (d / "classes.yml").write_text(forge.opened[0]["text"])
    run(policy.load(d), led, board, forge, 50)
    row = led.get("policy:classes.C.start/1")
    assert row.state == "merged" and list(led.transitions(row.id))[-1].reason == \
        "Your rules read `alone` already: Class C work starts without a release."


def test_a_branch_there_already_counts_as_proposed_and_another_refusal_is_tried_again(pol):
    led = seeded(["WX-1", "WX-2", "WX-3"])
    r = proposals.run(pol, led, Forge(refuse=ValueError("the branch x is there already: an equal proposal is open")),
                      REPO, mins(100))
    assert (r.proposed, r.failed) == (1, [])
    assert led.get("policy:classes.C.start/1").state == "open"

    led = seeded(["WX-1", "WX-2", "WX-3"])
    r = proposals.run(pol, led, Forge(refuse=RuntimeError("502 from the forge")), REPO, mins(100))
    assert (r.proposed, r.failed) == (0, ["classes.C.start: 502 from the forge"])
    assert led.get("policy:classes.C.start/1") is None
    forge = Forge()
    assert proposals.run(pol, led, forge, REPO, mins(105)).proposed == 1 and len(forge.opened) == 1


class Lost(Forge):
    """A forge that opens the pull request, then answers as if its branch were there already: a pass that stopped
    between opening it and recording it."""

    def propose(self, repo, path, text, title, body, branch):
        super().propose(repo, path, text, title, body, branch)
        raise ValueError(f"the branch {branch} is there already: an equal proposal is open")


def test_a_pull_request_recorded_by_its_branch_only_is_found_by_it_and_closes(pol):
    tl = asked_and_released(["WX-1", "WX-2", "WX-3"], 0)
    board, forge = Board(tl), Lost()
    led = SQLiteLedger()
    run(pol, led, board, forge, 15, first=True)
    r = run(pol, led, board, forge, 40)
    row = led.get("policy:classes.C.start/1")
    assert r.proposals.proposed == 1 and (row.state, row.data["pull_request"]) == ("open", None)
    (pr,) = forge.opened
    assert list(led.transitions(row.id))[-1].reason == \
        f"Proposed {pr['branch']}: Class C work starts without a release. It merges on the owner's go."

    forge.held.append(git("pr.opened", 41, 1, title=pr["title"], branch=pr["branch"], paths=[pr["path"]]))
    run(pol, led, board, forge, 42)
    assert led.get(row.id).data["pull_request"] == f"{REPO}#1"           # health names it now

    forge.held.append(git("pr.closed", 45, 1))
    r = run(pol, led, board, forge, 50)
    row = led.get(row.id)
    assert r.proposals.closed == 1 and (row.state, row.closed) == ("declined", mins(45))
    assert list(led.transitions(row.id))[-1].reason == (f"{REPO}#1 closed without a merge. The rule is proposed again "
                                                        "after 3 more answers like these.")

    forge = Forge()
    tl += asked_and_released(["WX-4", "WX-5", "WX-6"], 60)    # three new answers: round 2
    run(pol, led, board, forge, 70)
    run(pol, led, board, forge, 90)
    assert len(forge.opened) == 1 and led.get("policy:classes.C.start/2").state == "open"


@pytest.mark.parametrize("to,state,reason", [
    ("alone", "merged", "Your rules read `alone` already: Class C work starts without a release."),
    ("go", "declined", "Not proposed: Class C work starts without a release. Your rules ask for a `go` now, not a "
                       "`release`."),
], ids=["alone", "another-word"])
def test_a_shadow_proposal_whose_rule_was_changed_by_hand_closes(pol, tmp_path, to, state, reason):
    board, forge = Board(asked_and_released(["WX-1", "WX-2", "WX-3"], 0)), Forge(writes=False)
    led = SQLiteLedger()
    run(pol, led, board, forge, 15, first=True)
    run(pol, led, board, forge, 40)
    assert led.get("policy:classes.C.start/1").state == "shadow"

    d = tmp_path / ".mandately"
    (d / "classes.yml").write_text(pol.source["classes.yml"].replace(
        "C: {name: what users see, start: release, merge: go, ship: ship,",
        f"C: {{name: what users see, start: {to}, merge: go, ship: ship,"))
    forge.writes = True
    r = run(policy.load(d), led, board, forge, 50)
    row = led.get("policy:classes.C.start/1")
    assert r.proposals.closed == 1 and (row.state, row.closed) == (state, mins(50)) and forge.opened == []
    t = list(led.transitions(row.id))[-1]
    assert (t.from_state, t.to_state, t.rule, t.reason) == ("shadow", state, f"policy.{state}", reason)
    assert chain.verify(led.chain()) == []


# --- what counts --------------------------------------------------------------------------------------------------
def answer(led, issue: str, n: int, word: str = "release", rule: str = START, needs: str = "release",
           state: str = "answered", by: str = ANN, reply: str | None = None, said: str | None = None, **data) -> None:
    """An ask on `issue` raised under `rule`, closed in `state` by `by` saying `word` at minute `n`: `reply` the id of
    the transition that answered it, `said` the word's own (core.asks `reply_base`)."""
    at = mins(n)
    led.put(Row(id=f"board:{issue}/asks/e{n}", kind="ask", state=state, opened=at - timedelta(minutes=5),
                updated=at, closed=at, outcome=word, owner=needs, refs=[f"board:{issue}"],
                data={"needs": needs, "who": [ANN], "rule": rule, "event": f"e{n}", "comment": f"c{n}",
                      "waiting_since": (at - timedelta(minutes=6)).isoformat(), "word": word, "by": by,
                      "said_at": at.isoformat(), "reply": reply or f"say{n}", "reply_base": said or reply or f"say{n}",
                      **data}))


def seeded(issues: list[str], **kw) -> SQLiteLedger:
    led = SQLiteLedger()
    for i, issue in enumerate(issues):
        answer(led, issue, 10 + i, **kw)
    return led


def due(pol, led) -> list[str]:
    return [p.rule for p in proposals.due(pol, led)]


@pytest.mark.parametrize("times,due_at", [(2, 2), (4, 4), (0, None)])
def test_the_answers_row_of_lifecycle_yml_repeats_sets_the_count(pol, times, due_at):
    """One counter for every source (STK-5011): the answers that propose a rule change are lifecycle.yml
    `repeats.sources`' `answers` row's `times`, 3 in the default pack; 0 proposes nothing."""
    assert proposals.bar(pol) == 3 == pol.repeat_sources["answers"].times
    own = dataclasses.replace(pol, repeat_sources={**pol.repeat_sources, "answers": dataclasses.replace(
        pol.repeat_sources["answers"], times=times)})
    led = SQLiteLedger()
    for i in range(4):
        assert due(own, led) == (["classes.C.start"] if due_at and i >= due_at else []), i
        answer(led, f"WX-{i + 1}", 10 + i)
    assert [f.of for f in proposals.forming(own, led)] == ([times] if times else [])


def test_two_answers_on_one_issue_count_once(pol):
    led = seeded(["WX-1", "WX-1", "WX-2"])
    assert due(pol, led) == []
    answer(led, "WX-3", 20)
    assert due(pol, led) == ["classes.C.start"]


def test_different_words_do_not_combine(pol):
    led = seeded(["WX-1", "WX-2"])
    answer(led, "WX-3", 20, word="go")
    assert due(pol, led) == []
    answer(led, "WX-4", 21)
    (p,) = proposals.due(pol, led)
    assert p.word == "release" and [r.refs[0] for r in p.asks] == ["board:WX-1", "board:WX-2", "board:WX-4"]


def test_a_word_said_for_several_issues_counts_once(pol):
    led = SQLiteLedger()
    for i, issue in enumerate(["WX-1", "WX-2", "WX-3"]):          # `release WX-1 WX-2 WX-3`, said once on WX-1
        answer(led, issue, 10 + i, reply="say1" + ("" if i == 0 else f"#for:{issue}"), said="say1")
    assert due(pol, led) == []


@pytest.mark.parametrize("kw", [
    {"state": "held", "word": "hold"},
    {"state": "withdrawn"},
    {"state": "moved"},
    {"timeout": {"row": "board:WX-1", "state": "in_review", "wait": "g2#timeout"}},
    {"asked_by": "agent-claude"},
], ids=["hold", "withdrawn", "moved", "timeout", "agent"])
def test_holds_withdrawn_moved_timeout_and_agent_asks_are_not_counted(pol, kw):
    assert due(pol, seeded(["WX-1", "WX-2", "WX-3"], **kw)) == []


def test_a_go_path_and_a_class_above_the_default_are_never_proposed(pol):
    assert due(pol, seeded(["WX-1", "WX-2", "WX-3"], rule="sensitive.go_paths@abcdef12", needs="owner",
                           word="go")) == []
    for klass in ("A", "B"):
        assert due(pol, seeded(["WX-1", "WX-2", "WX-3"], rule=f"classes.{klass}.start@abcdef12")) == []
    assert due(pol, seeded(["WX-1", "WX-2", "WX-3"])) == ["classes.C.start"]   # the default itself is proposed


def test_a_right_that_changed_since_the_asks_is_not_proposed(pol):
    assert due(pol, seeded(["WX-1", "WX-2", "WX-3"], rule="classes.D.start@abcdef12")) == []    # D starts alone
    assert due(pol, seeded(["WX-1", "WX-2", "WX-3"], needs="ship", word="ship")) == []          # C starts on release


def test_a_merge_ask_proposes_its_merge_line(pol):
    (p,) = proposals.due(pol, seeded(["WX-1", "WX-2", "WX-3"], rule="classes.C.merge@abcdef12", needs="go",
                                     word="go"))
    assert p.title == "Class C changes merge without a go"
    assert changed_lines(pol.source["classes.yml"], p.text) == [
        "-  C: {name: what users see, start: release, merge: go, ship: ship, depth: accept, autogo_on_check: true}",
        "+  C: {name: what users see, start: release, merge: alone, ship: ship, depth: accept, autogo_on_check: true}"]


def test_without_the_rules_in_sensitive_yml_the_merge_check_decides(pol, tmp_path):
    d = tmp_path / ".mandately"
    (d / "sensitive.yml").write_text("go_paths: [infra/*]\n")
    (p,) = proposals.due(policy.load(d), seeded(["WX-1", "WX-2", "WX-3"]))
    assert not p.held and "Your merge check decides the merge." in p.body() and "owner" not in p.body()


def test_the_edit_reads_a_class_written_as_a_block_and_keeps_its_comments():
    text = ("classes:\n  C:\n    name: what users see   # the default\n    start: release\n"
            "    merge: \"go\"          # a go from Ann\n  D: {name: internal, start: alone, merge: go}\ndefault: C\n")
    got, before, after = proposals.edit(text, "C", "merge", "go", "alone")
    assert (before, after) == ('    merge: "go"          # a go from Ann',
                               '    merge: "alone"          # a go from Ann')
    assert changed_lines(text, got) == [f"-{before}", f"+{after}"]
    assert proposals.edit(text, "C", "merge", "release", "alone") is None


# --- health -------------------------------------------------------------------------------------------------------
def test_an_open_proposal_is_a_line_in_health(pol):
    board, forge = Board(asked_and_released(["WX-1", "WX-2", "WX-3"], 0)), Forge()
    led = SQLiteLedger()
    run(pol, led, board, forge, 15, first=True)
    run(pol, led, board, forge, 40)
    found = {f.kind: f for f in health.check(pol, led, mins(41), mins(41) - timedelta(hours=24))}
    assert found["proposals"].units == ["policy:classes.C.start/1"]
    assert core_lines.health_line(found["proposals"], mins(41), 24) == \
        f"Rule changes waiting for the owner's go: 1, proposed by Mandately ({REPO}#1, Class C work starts without a " \
        "release)."
    forge.held.append(git("pr.closed", 45, 1))
    run(pol, led, board, forge, 50)
    assert "proposals" not in {f.kind for f in health.check(pol, led, mins(51), mins(51) - timedelta(hours=24))}


# --- what is forming, and a person's Propose (STK-3074) ------------------------------------------------------------
def formed(pol, led, **kw) -> list[tuple]:
    return [(f.rule, f.word, f.count, f.of, f.state, f.issues) for f in proposals.forming(pol, led, **kw)]


def test_a_pattern_is_counted_toward_three_and_the_third_answer_makes_it_ready(pol):
    led = seeded(["WX-1", "WX-1"])
    assert formed(pol, led) == [("classes.C.start", "release", 1, 3, "forming", ["WX-1"])]
    answer(led, "WX-2", 20)
    assert formed(pol, led) == [("classes.C.start", "release", 2, 3, "forming", ["WX-1", "WX-2"])]
    answer(led, "WX-3", 21)
    (f,) = proposals.forming(pol, led)
    assert (f.count, f.of, f.state, f.issues) == (3, proposals.REPEATS, "ready", ["WX-1", "WX-2", "WX-3"])
    assert (f.klass, f.right, f.needs, f.title) == ("C", "start", "release", "Class C work starts without a release")
    assert due(pol, led) == ["classes.C.start"]


def test_other_words_other_rules_and_what_is_never_proposed_are_counted_apart_or_not_at_all(pol):
    led = seeded(["WX-1", "WX-2"])
    answer(led, "WX-3", 20, word="hold")
    answer(led, "WX-4", 21, rule="classes.C.merge@abcdef12", needs="go", word="go")
    answer(led, "WX-5", 22, rule="classes.A.start@abcdef12")             # class A stays with a person
    answer(led, "WX-6", 23, state="withdrawn")
    answer(led, "WX-7", 24, by="agent-claude", asked_by="agent")
    assert formed(pol, led) == [("classes.C.merge", "go", 1, 3, "forming", ["WX-4"]),
                                ("classes.C.start", "hold", 1, 3, "forming", ["WX-3"]),
                                ("classes.C.start", "release", 2, 3, "forming", ["WX-1", "WX-2"])]


def test_an_open_proposal_reads_open_with_its_pull_request_and_the_count_starts_again_after_it_closes(pol):
    board, forge = Board(asked_and_released(["WX-1", "WX-2", "WX-3"], 0)), Forge()
    led = SQLiteLedger()
    run(pol, led, board, forge, 15, first=True)
    assert proposals.forming(pol, led) == []                            # three asks posted, nobody answered yet
    run(pol, led, board, forge, 40)
    (f,) = proposals.forming(pol, led)
    assert (f.state, f.count, f.pull_request) == ("open", 3, f"{REPO}#1")
    forge.held = [git("pr.closed", 50, 1, merged=False)]
    run(pol, led, board, forge, 61)
    assert led.get("policy:classes.C.start/1").state == "declined"
    assert formed(pol, led) == []                                       # answered before it closed: not counted again


def test_propose_opens_the_pull_request_the_watch_opens_and_records_it_the_same_way(pol):
    issues = ["WX-1", "WX-2", "WX-3"]
    # the watch's own: three releases, one pass that can open it
    board, watch_forge = Board(asked_and_released(issues, 0)), Forge()
    watched = SQLiteLedger()
    run(pol, watched, board, watch_forge, 15, first=True)
    run(pol, watched, board, watch_forge, 40)
    # the page's: the same answers, the pass's writes off (so the proposal is only a shadow), then Propose
    board2, page_forge = Board(asked_and_released(issues, 0)), Forge(writes=False)
    paged = SQLiteLedger()
    run(pol, paged, board2, page_forge, 15, first=True)
    run(pol, paged, board2, page_forge, 40)
    assert page_forge.opened == [] and paged.get("policy:classes.C.start/1").state == "shadow"
    page_forge.writes = True
    (f,) = proposals.forming(pol, paged, page_forge, REPO, judge=True)
    assert (f.state, f.count, f.why) == ("ready", 3, None)
    done = proposals.propose_one(pol, paged, page_forge, REPO, "classes.C.start", mins(41), by="Ann")
    assert page_forge.opened == watch_forge.opened                       # the same repo, path, text, title, body, branch
    assert (done.ref, done.title, done.held) == (f"{REPO}#1", "Class C work starts without a release", True)
    assert done.url == f"https://git.example/{REPO}/pull/1"
    a, b = watched.get("policy:classes.C.start/1"), paged.get("policy:classes.C.start/1")
    assert (a.state, a.data) == (b.state, b.data)
    ta, tb = list(watched.transitions(a.id))[-1], list(paged.transitions(b.id))[-1]
    assert (ta.rule, ta.to_state) == (tb.rule, tb.to_state) == ("policy.proposed", "open")
    assert tb.reason == ta.reason + " Ann asked for it on the page."
    run(pol, paged, board2, page_forge, 42)                              # the watch's next pass opens nothing more
    assert len(page_forge.opened) == 1
    assert chain.verify(paged.chain()) == []


def test_propose_with_no_shadow_row_records_the_proposal_and_a_second_propose_says_it_is_open(pol):
    led, forge = seeded(["WX-1", "WX-2", "WX-3"]), Forge()
    done = proposals.propose_one(pol, led, forge, REPO, "classes.C.start", mins(30))
    assert done.ref == f"{REPO}#1" and led.get("policy:classes.C.start/1").state == "open"
    with pytest.raises(ValueError, match=rf"proposed already: {REPO}#1 waits for the owner's go"):
        proposals.propose_one(pol, led, forge, REPO, "classes.C.start", mins(31))
    assert len(forge.opened) == 1


def test_propose_below_three_or_for_no_pattern_opens_nothing(pol):
    led, forge = seeded(["WX-1", "WX-2"]), Forge()
    with pytest.raises(ValueError, match="at 3 same answers, and it has 2 so far"):
        proposals.propose_one(pol, led, forge, REPO, "classes.C.start", mins(30))
    with pytest.raises(ValueError, match="Nothing is forming for classes.C.merge"):
        proposals.propose_one(pol, led, forge, REPO, "classes.C.merge", mins(30))
    assert forge.opened == [] and led.get("policy:classes.C.start/1") is None


@pytest.mark.parametrize("forge,repo,why", [
    (Forge(writes=False), REPO, "the git connection's writes are off"),
    (Forge(), None, "the rules' repository is on no git connection"),
    (None, REPO, "the git connection cannot open a pull request")])
def test_propose_that_cannot_open_says_why_and_leaves_the_proposal_ready(pol, forge, repo, why):
    led = seeded(["WX-1", "WX-2", "WX-3"])
    assert proposals.forming(pol, led, forge, repo, judge=True)[0].why == why
    with pytest.raises(ValueError, match=f"Nothing was opened: {why}"):
        proposals.propose_one(pol, led, forge, repo, "classes.C.start", mins(30))
    assert led.get("policy:classes.C.start/1") is None and due(pol, led) == ["classes.C.start"]


def test_propose_names_a_refusal_and_a_branch_there_already_counts_as_proposed(pol):
    led = seeded(["WX-1", "WX-2", "WX-3"])
    with pytest.raises(ValueError, match="The git connection refused it: no token"):
        proposals.propose_one(pol, led, Forge(refuse=RuntimeError("no token")), REPO, "classes.C.start", mins(30))
    assert led.get("policy:classes.C.start/1") is None
    forge = Forge()
    p = proposals.due(pol, led)[0]
    forge.opened.append({"branch": p.branch})
    done = proposals.propose_one(pol, led, forge, REPO, "classes.C.start", mins(31))
    assert done.ref is None and led.get("policy:classes.C.start/1").state == "open"


# --- a person's Not now, Never propose this and Undo (STK-3102) -------------------------------------------------------
def said(led, rule: str = "classes.C.start", word: str = "release") -> list[tuple]:
    """The transitions of the pattern's row: (from, to, rule, who, as what, when)."""
    return [(t.from_state, t.to_state, t.rule, t.actor, t.actor_type, t.at)
            for t in led.transitions(proposals.pattern_id(rule, word))]


def decide(pol, led, say: str, n: float, rule: str = "classes.C.start", word: str = "release"):
    return proposals.decide(pol, led, rule, word, say, ANN, "Ann", mins(n))


def test_not_now_keeps_a_ready_proposal_from_the_pass_until_the_next_same_answer(pol):
    led, forge = seeded(["WX-1", "WX-2", "WX-3"]), Forge()
    mark = decide(pol, led, "not_now", 30)
    assert (mark.state, mark.by, mark.at) == ("deferred", "Ann", mins(30))
    assert said(led) == [(None, "deferred", "policy.not_now", ANN, "person", mins(30))]
    (t,) = led.transitions("policy:classes.C.start/release")
    assert t.reason == ("Ann said not now on the page: Class C work starts without a release. Mandately opens it "
                        "after the next same answer, or when a person proposes it.")
    (f,) = proposals.forming(pol, led)
    assert (f.state, f.count, f.by, f.at) == ("deferred", 3, "Ann", mins(30))
    (p,) = proposals.due(pol, led)                                        # still counted, and still due for Propose
    assert p.deferred is not None
    for n in (31, 60):
        assert proposals.run(pol, led, forge, REPO, mins(n)).proposed == 0
    assert forge.opened == [] and led.get("policy:classes.C.start/1") is None     # not even a shadow
    answer(led, "WX-2", 40)                                               # the same issue again counts for nothing new
    assert proposals.forming(pol, led)[0].state == "deferred"
    answer(led, "WX-4", 41)                                               # the next same answer, said after Not now
    (f,) = proposals.forming(pol, led)
    assert (f.state, f.count, f.by) == ("ready", 4, None)
    assert proposals.run(pol, led, forge, REPO, mins(42)).proposed == 1 and len(forge.opened) == 1
    assert chain.verify(led.chain()) == []


def test_propose_opens_a_change_set_to_not_now(pol):
    led, forge = seeded(["WX-1", "WX-2", "WX-3"]), Forge()
    decide(pol, led, "not_now", 30)
    done = proposals.propose_one(pol, led, forge, REPO, "classes.C.start", mins(31), by="Ann")
    assert done.ref == f"{REPO}#1" and proposals.forming(pol, led)[0].state == "open"


def test_undo_of_not_now_lets_the_next_pass_open_it(pol):
    led, forge = seeded(["WX-1", "WX-2", "WX-3"]), Forge()
    decide(pol, led, "not_now", 30)
    mark = decide(pol, led, "undo", 35)
    assert (mark.state, mark.at) == ("counting", mins(35))
    assert said(led) == [(None, "deferred", "policy.not_now", ANN, "person", mins(30)),
                         ("deferred", "counting", "policy.undo", ANN, "person", mins(35))]
    assert list(led.transitions("policy:classes.C.start/release"))[-1].reason == \
        "Ann undid not now on the page: Class C work starts without a release. The next pass opens it."
    assert proposals.forming(pol, led)[0].state == "ready"
    assert proposals.run(pol, led, forge, REPO, mins(36)).proposed == 1


def test_never_stops_counting_the_pattern_and_undo_counts_it_again_without_the_answers_given_meanwhile(pol):
    led, forge = seeded(["WX-1", "WX-2"]), Forge()
    answer(led, "WX-9", 12, word="go")                                    # another word: counted apart, untouched
    mark = decide(pol, led, "never", 30)
    assert (mark.state, mark.by, mark.at) == ("never", "Ann", mins(30))
    assert said(led) == [(None, "never", "policy.never", ANN, "person", mins(30))]
    assert list(led.transitions("policy:classes.C.start/release"))[-1].reason == \
        ("Ann said never propose this on the page: Class C work starts without a release. Mandately stops counting "
         "the answer release to this ask.")
    answer(led, "WX-3", 40)
    answer(led, "WX-4", 41)
    assert formed(pol, led) == [("classes.C.start", "go", 1, 3, "forming", ["WX-9"]),
                                ("classes.C.start", "release", 2, 3, "never", ["WX-1", "WX-2"])]  # its count then
    assert due(pol, led) == [] and proposals.run(pol, led, forge, REPO, mins(42)).proposed == 0
    assert forge.opened == [] and led.get("policy:classes.C.start/1") is None
    with pytest.raises(ValueError, match="Ann said never propose this on Class C work starts without a release. "
                                         "Undo it first"):
        proposals.propose_one(pol, led, forge, REPO, "classes.C.start", mins(43))

    decide(pol, led, "undo", 50)
    assert said(led)[-1] == ("never", "counting", "policy.undo", ANN, "person", mins(50))
    assert list(led.transitions("policy:classes.C.start/release"))[-1].reason == \
        "Ann undid never propose this on the page: Class C work starts without a release. Mandately counts it again."
    assert formed(pol, led)[1] == ("classes.C.start", "release", 2, 3, "forming", ["WX-1", "WX-2"])  # WX-3, WX-4 not
    answer(led, "WX-5", 60)
    (f,) = [f for f in proposals.forming(pol, led) if f.word == "release"]
    assert (f.state, f.issues) == ("ready", ["WX-1", "WX-2", "WX-5"])
    assert proposals.run(pol, led, forge, REPO, mins(61)).proposed == 1
    assert led.get("policy:classes.C.start/1").data["asks"] == \
        ["board:WX-1/asks/e10", "board:WX-2/asks/e11", "board:WX-5/asks/e60"]
    assert chain.verify(led.chain()) == []


def test_never_on_a_ready_change_keeps_the_pass_from_opening_it_and_undo_opens_it(pol):
    led, forge = seeded(["WX-1", "WX-2", "WX-3"]), Forge()
    decide(pol, led, "not_now", 20)
    decide(pol, led, "never", 30)                                         # a change set to not now may still be never
    assert formed(pol, led) == [("classes.C.start", "release", 3, 3, "never", ["WX-1", "WX-2", "WX-3"])]
    assert proposals.run(pol, led, forge, REPO, mins(31)).proposed == 0 and forge.opened == []
    decide(pol, led, "undo", 40)
    assert proposals.forming(pol, led)[0].state == "ready"
    assert proposals.run(pol, led, forge, REPO, mins(41)).proposed == 1


def test_a_word_the_state_does_not_take_records_nothing(pol):
    led = seeded(["WX-1", "WX-2"])
    with pytest.raises(ValueError, match="Not now is for a rule change that is ready to propose, and Class C work "
                                         "starts without a release is at 2 of 3"):
        decide(pol, led, "not_now", 30)
    with pytest.raises(ValueError, match="There is nothing to undo on Class C work starts without a release"):
        decide(pol, led, "undo", 30)
    with pytest.raises(ValueError, match="Nothing is forming for classes.C.merge with the answer go"):
        decide(pol, led, "never", 30, rule="classes.C.merge", word="go")
    with pytest.raises(ValueError, match="Say not now, never propose this or undo"):
        decide(pol, led, "maybe", 30)
    assert led.get(proposals.pattern_id("classes.C.start", "release")) is None
    answer(led, "WX-3", 20)
    proposals.propose_one(pol, led, Forge(), REPO, "classes.C.start", mins(31))
    for say in ("not_now", "never"):
        with pytest.raises(ValueError, match="is proposed already"):
            decide(pol, led, say, 32)
    assert led.get(proposals.pattern_id("classes.C.start", "release")) is None


def test_the_pattern_row_is_never_counted_as_a_proposal(pol):
    led = seeded(["WX-1", "WX-2", "WX-3"])
    decide(pol, led, "never", 30)
    row = led.get("policy:classes.C.start/release")
    assert (row.kind, row.state, row.closed, row.refs) == ("proposal", "never", None,
                                                           ["board:WX-1", "board:WX-2", "board:WX-3"])
    assert proposals.open_proposals(led) == [] and proposals._last_closed(led) == {}
    assert "proposals" not in {f.kind for f in health.check(pol, led, mins(31), mins(31) - timedelta(hours=24))}
