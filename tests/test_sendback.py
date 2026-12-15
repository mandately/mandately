"""A review that asks for changes sends the work back (STK-3042): as lifecycle.yml's `changes` row says for the issue's
kind, its board status moves to the state where it is built, and the agent it is assigned to is woken, once per review,
with the review's findings and its comment named. Before, nothing woke the builder: two items waited in their review
state for six hours with only the owner's timeout asks, until a person woke the agent by hand.

The control plane's rule: its lifecycle moved `built` to `building` on `changes_needed` (policy/lifecycle.yml 152), and
cp-dispatch mentioned the worker once per send-back with the reasons, unless a run had acted on it since (cp/steps/
dispatch.py `changes` 793-821, `pending_changes` 306-312, `changes_text` 321-323), held by the row's park, hold or
`after` (814-816).

Through `watch.run_once` on test_intake.py's board in memory, with the default pack's rules and register and the row
written here: WX-1 is a request the agent Claude holds, and the Reviewer reviews it."""
from __future__ import annotations

import re
from datetime import timedelta
from pathlib import Path

import pytest

from conftest import format_4

from mandately.core import lander, policy, timeouts, watch
from mandately.core.reactions import sendback
from mandately.core.events import Actor, Event
from mandately.core.ledger import SQLiteLedger
from test_afterlift import CONDUCTOR, REG, Wakes
from test_intake import AGENT, ANN, BO, T0, ev, filed, mins
from test_intake import rules as intake_rules

LINE = "Ready to release (impact D)"
REVIEWER = Actor("agent-review", "Reviewer", "agent")
SHA, SHA2 = "a" * 40, "b" * 40


def pol_with(tmp_path: Path, row: str | None = "  changes: in_progress\n", rounds: int | None = None):
    intake_rules(tmp_path, "default")
    d = tmp_path / ".mandately-default"
    text = (d / "lifecycle.yml").read_text().replace("    in_review: {owner: reviewer}\n",
                                                      "    in_review: {owner: reviewer, timeout_h: 3}\n", 1)
    text = re.sub(r"^  changes: .*\n(?:  # {20,}.*\n)?", "", text, flags=re.M)     # the default pack's, as `row` says
    if row is not None:
        text = text.replace("  done: done ", row + "  done: done ", 1)
    (d / "lifecycle.yml").write_text(format_4(text))
    (d / "people.yml").write_text((d / "people.yml").read_text().replace("agents: [agent-claude]",
                                                                         "agents: [agent-claude, agent-review]"))
    if rounds is not None:
        (d / "classes.yml").write_text((d / "classes.yml").read_text() + f"review_rounds: {rounds}\n")
    pol = policy.load(d)
    pol.reviewers = pol.release_reviewers = ("agent-review",)
    return pol


@pytest.fixture
def pol(tmp_path):
    return pol_with(tmp_path)


class Moves(Wakes):
    """The board, which also moves an issue's status (`move_issue`)."""
    capabilities = Wakes.capabilities | frozenset({"issues"})

    def __init__(self, events, refuse_move=0) -> None:
        super().__init__(events)
        self.moved: list[tuple[str, str]] = []
        self.refuse_move = refuse_move

    def people(self):
        return [*super().people(), REVIEWER]

    queued: list[dict] = []      # the runs the board queued and no daemon started (`queued_runs`)

    def queued_runs(self, running=False):
        return list(self.queued)

    def move_issue(self, ref, status):
        if self.refuse_move:
            self.refuse_move -= 1
            raise RuntimeError("503 from the board")
        self.moved.append((ref, status))


def built(ref: str = "WX-1", **marks) -> list[Event]:
    """An item filed, released, given to the agent Claude, started and handed in for review."""
    return [filed(ref, 0, f"{ref}:f", LINE, assignee=AGENT.id, assignee_type="agent", **marks),
            ev("issue.comment", 0.5, ref, f"{ref}:r", text="release"),
            ev("issue.status", 1, ref, f"{ref}:s1", AGENT, **{"from": "todo", "to": "in_progress"}),
            ev("issue.status", 2, ref, f"{ref}:s2", AGENT, **{"from": "in_progress", "to": "in_review"})]


def changes(n: float, sha: str = SHA, ref: str = "WX-1", eid: str = "multica:c-41") -> Event:
    return ev("issue.comment", n, ref, eid, REVIEWER,
              text=f"Review asks for changes at `{sha}`.\n- the test for the empty list is missing\n- rename `x`")


def a_pass(pol, led, board, n: float, first: bool = False) -> watch.PassResult:
    return watch.run_once(pol, led, board, start=T0 - timedelta(minutes=5) if first else None, now=mins(n),
                          roles=REG)


def sent(led, ref: str = "WX-1") -> list[str]:
    return [t.reason for t in led.transitions(f"board:{ref}") if t.rule == sendback.RULE]


def test_a_review_that_asks_for_changes_moves_the_work_back_and_wakes_its_agent_once(pol):
    board, led = Moves(built()), SQLiteLedger()
    a_pass(pol, led, board, 3, first=True)
    assert led.get("board:WX-1").state == "in_review"
    board.said(changes(4))
    res = a_pass(pol, led, board, 5)
    assert board.moved == [("WX-1", "in_progress")]
    text = ("Reviewer asked for changes on WX-1 at `aaaaaaaaaaaa` (its review comment multica:c-41). Fix them on the "
            "same branch, then hand it in for review again:\n- the test for the empty list is missing\n- rename `x`")
    assert board.woken == [("WX-1", AGENT.id, text)] and res.sent_back == 1
    assert sent(led) == [f"Moved to `in_progress` and woke Claude: {text}"]
    a_pass(pol, led, board, 6)
    assert len(board.woken) == 1 and len(board.moved) == 1             # once per review

    board.said(ev("issue.status", 6.5, "WX-1", "s3", Actor("mandately", "Mandately", "bot"),
                  **{"from": "in_review", "to": "in_progress"}))
    a_pass(pol, led, board, 7)
    row = led.get("board:WX-1")
    assert row.state == "in_progress" and timeouts.wait(row, pol, led) is None    # no review timeout counts now

    board.said(ev("issue.status", 8, "WX-1", "s4", AGENT, **{"from": "in_progress", "to": "in_review"}),
               changes(9, SHA2, eid="multica:c-52"))                           # the next round
    a_pass(pol, led, board, 10)
    assert len(board.woken) == 2 and board.moved[-1] == ("WX-1", "in_progress")


def test_a_changes_in_one_repository_is_sent_back_though_a_pass_in_another_is_newer(pol):
    """STK-3318 (STK-3377): the Reviewer passed one repository's commit and asked for changes on the other's in the
    same minute. Each repository's latest review counts on its own (core.lander `latest`), so the newer pass in the
    second repository does not hide the `changes` in the first."""
    board, led = Moves(built()), SQLiteLedger()
    a_pass(pol, led, board, 3, first=True)
    board.said(changes(4), ev("issue.comment", 4.5, "WX-1", "multica:p-42", REVIEWER,
                              text=f"Review passed at `{SHA2}`."))
    a_pass(pol, led, board, 4.7)                                        # nobody has looked the commits up yet
    assert board.woken == []
    row = led.get("board:WX-1")
    row.data[lander.REPOS] = {SHA: "wexby/web", SHA2: "wexby/api"}      # as a pass of the Lander keeps them
    led.put(row)
    res = a_pass(pol, led, board, 5)
    assert res.sent_back == 1 and board.moved == [("WX-1", "in_progress")]
    assert [w[0] for w in board.woken] == ["WX-1"] and "`aaaaaaaaaaaa`" in board.woken[0][2]
    a_pass(pol, led, board, 6)
    assert len(board.woken) == 1


def test_a_review_that_passes_or_a_rules_folder_without_the_row_sends_nothing_back(tmp_path):
    for pol, text in ((pol_with(tmp_path), f"Review passed at `{SHA}`."),
                      (pol_with(tmp_path / "none", row=None), f"Review asks for changes at `{SHA}`.")):
        board, led = Moves(built()), SQLiteLedger()
        a_pass(pol, led, board, 3, first=True)
        board.said(ev("issue.comment", 4, "WX-1", "c-1", REVIEWER, text=text))
        a_pass(pol, led, board, 5)
        assert board.moved == [] and board.woken == [] and sent(led) == []


@pytest.mark.parametrize("trial, woken", [("wexby/public#9", 0), ("", 1)], ids=["trial", "empty public_pr"])
def test_stk_5786_a_changes_review_on_a_trial_sends_nothing_back(pol, trial, woken):
    """STK-5786 (on STK-5758): a trial of an outside pull request (its `public_pr` mark) carries the contributor's head
    and nothing else, and its findings reach them through the public mirror. Its `changes` once woke the Runner with
    "Fix them on the same branch", and it put a private commit on their head. Now it moves nothing and wakes nobody;
    with the mark empty, the work is sent back as any other."""
    board, led = Moves(built(metadata={"public_pr": trial})), SQLiteLedger()
    a_pass(pol, led, board, 3, first=True)
    board.said(changes(4))
    res = a_pass(pol, led, board, 5)
    a_pass(pol, led, board, 6)
    assert len(board.woken) == len(board.moved) == res.sent_back == len(sent(led)) == woken


def test_a_round_past_the_cap_is_a_persons_to_decide_and_sends_nothing_back(tmp_path):
    pol = pol_with(tmp_path, rounds=1)
    board, led = Moves(built()), SQLiteLedger()
    a_pass(pol, led, board, 3, first=True)
    board.said(changes(4))
    a_pass(pol, led, board, 5)
    board.said(ev("issue.status", 5.5, "WX-1", "s3", Actor("mandately", "Mandately", "bot"),     # the watch's move
                  **{"from": "in_review", "to": "in_progress"}),
               ev("issue.status", 6, "WX-1", "s4", AGENT, **{"from": "in_progress", "to": "in_review"}),  # handed in
               changes(7, SHA2, eid="multica:c-52"))
    a_pass(pol, led, board, 8)
    assert len(board.woken) == 1                                         # the second round asks a person instead


@pytest.mark.parametrize("word, woken", [("release", 2), ("hold", 1), ("go", 1)])
def test_stk_4197_a_round_past_the_cap_a_person_released_wakes_the_builder_once_with_its_findings(tmp_path, word,
                                                                                                  woken):
    """STK-4197 (on STK-4068), STK-4213 (on STK-4066): the rounds ask offers `release` as "another round: the builder
    answers the findings", but a round past the cap was never counted, so its `changes` woke nobody after the person's
    `release`. Now the release hands it on once, from the time of the word, so the builder's run before it does not
    drop the wake; `go` and `hold` hand nothing on."""
    pol = pol_with(tmp_path, rounds=1)
    board, led = Moves(built()), SQLiteLedger()
    a_pass(pol, led, board, 3, first=True)
    board.said(changes(4))
    a_pass(pol, led, board, 5)
    board.said(ev("issue.status", 5.5, "WX-1", "s3", Actor("mandately", "Mandately", "bot"),
                  **{"from": "in_review", "to": "in_progress"}),
               ev("issue.status", 6, "WX-1", "s4", AGENT, **{"from": "in_progress", "to": "in_review"}),
               changes(7, SHA2, eid="multica:c-52"),
               Event("board", "run.started", mins(7.5), "WX-1/runs/t-9", AGENT,   # the builder's run before the word
                     {"job_id": "t-9", "request": "WX-1", "agent": AGENT.id, "runner": "multica"}, id="run:t-9"))
    a_pass(pol, led, board, 8)
    assert len(board.woken) == 1
    board.said(ev("issue.comment", 9, "WX-1", f"w-{word}", Actor(ANN, "Ann"), text=word))
    a_pass(pol, led, board, 10)
    a_pass(pol, led, board, 11)
    assert len(board.woken) == woken
    if word == "release":
        ref, who, text = board.woken[-1]
        assert (ref, who) == ("WX-1", AGENT.id) and "`bbbbbbbbbbbb` (its review comment multica:c-52)" in text and \
            "- the test for the empty list is missing" in text


def test_a_hold_waits_and_a_run_that_started_since_needs_no_wake(pol):
    board, led = Moves([*built("WX-1"), *built("WX-2")]), SQLiteLedger()
    a_pass(pol, led, board, 3, first=True)
    board.said(ev("issue.comment", 3.5, "WX-1", "h1", Actor(ANN, "Ann"), text="hold"),
               changes(4), changes(4, ref="WX-2", eid="multica:c-60"),
               Event("board", "run.started", mins(4.5), "WX-2/runs/t-9", AGENT,
                     {"job_id": "t-9", "request": "WX-2", "agent": AGENT.id, "runner": "multica"}, id="run:t-9"))
    a_pass(pol, led, board, 5)
    assert board.woken == [] and board.moved == [("WX-2", "in_progress")]
    assert sent(led, "WX-2") == ["Moved to `in_progress`; a run started on it after the review, so nobody is woken."]
    assert sent(led) == []                                               # held: it waits
    board.said(ev("issue.comment", 6, "WX-1", "r2", Actor(ANN, "Ann"), text="release"))
    a_pass(pol, led, board, 7)
    assert [(ref, who) for ref, who, _ in board.woken] == [("WX-1", AGENT.id)]


def test_a_move_the_board_refused_is_tried_again_and_a_review_before_the_rule_wakes_nobody(pol):
    board, led = Moves(built(), refuse_move=1), SQLiteLedger()
    board.said(changes(2.5))                                             # before the rule's first pass
    a_pass(pol, led, board, 3, first=True)
    assert board.woken == [] and sent(led) == ["The review came before this rule first ran on this ledger, so it "
                                               "sends nothing back."]
    board.said(changes(5, SHA2, eid="multica:c-52"))
    res = a_pass(pol, led, board, 6)
    assert board.moved == [] and board.woken == [] and res.unposted == ["WX-1: the move back to `in_progress`: 503 "
                                                                       "from the board"]
    a_pass(pol, led, board, 7)
    assert board.moved == [("WX-1", "in_progress")] and len(board.woken) == 1


@pytest.mark.parametrize("row,says", [
    ("  changes: nowhere\n", "lifecycle.yml: request.changes `nowhere` is not a state"),
    ("  changes: done\n", "lifecycle.yml: request.changes `done` is a terminal state: a review that asks for changes "
                          "sends work back to the state where it is built"),
])
def test_a_mistake_in_the_row_names_its_key(tmp_path, row, says):
    with pytest.raises(policy.PolicyError) as e:
        pol_with(tmp_path, row=row)
    assert str(e.value) == says


def test_multica_moves_an_issues_status():
    from mandately.adapters.base import WritesOff
    from fake_http import WS, board as multica_board
    b, fake = multica_board(writes=True)
    b.move_issue("DL-3", "in_progress")
    assert fake.sent[-1] == ("PUT", "/api/issues/DL-3", {"workspace_id": WS}, {"status": "in_progress"})
    with pytest.raises(WritesOff):
        multica_board()[0].move_issue("DL-3", "in_progress")


# --- STK-3702: a `changes` review starts the builder's run, or says on the issue why not ------------------------------
BUILDER = Actor("agent-builder", "Builder", "agent")     # the default register's Builder role (may: build)


class Team(Moves):
    """The board, which also lists the Builder."""

    def people(self):
        return [*super().people(), BUILDER]


def run(ref: str, n: float, who: Actor, task: str, kind: str = "run.started") -> Event:
    return Event("board", kind, mins(n), f"{ref}/runs/{task}", who,
                 {"job_id": task, "request": ref, "agent": who.id, "runner": "multica"}, id=f"run:{task}:{kind}")


def lines(board, ref: str = "WX-1") -> list[str]:
    return [text for on, text, _ in board.posted if on == ref and "changes asked for" in text]


def test_stk_3702_a_hold_past_a_day_keeps_the_wake_and_says_so_once_and_the_lift_sends_it(pol):
    """STK-3702 cause 1: the row read no `changes` older than 24 hours, so a hold that outlasted a day lost the wake for
    good. The control plane retried every pass with no window while the row was building, and held the fix run on the
    row's park, hold or `after` (cp/steps/dispatch.py:793-821, STK-1161)."""
    board, led = Moves([*built("WX-1"), *built("WX-2")]), SQLiteLedger()
    a_pass(pol, led, board, 3, first=True)
    board.said(ev("issue.comment", 3.5, "WX-1", "h1", Actor(ANN, "Ann"), text="hold"),
               ev("issue.edited", 3.5, "WX-2", "p1", metadata={"parked": "the design comes first"}),
               changes(4), changes(4, ref="WX-2", eid="multica:c-60"))
    a_pass(pol, led, board, 5)
    a_pass(pol, led, board, 6)
    assert board.woken == [] and board.moved == [] and sent(led) == sent(led, "WX-2") == []
    assert lines(board) == ["The changes asked for at `aaaaaaaaaaaa` (review comment multica:c-41) wait: "
                            "ann@wexby.example said `hold` on it or on an issue above it. Claude is woken once that "
                            "lifts."]
    assert lines(board, "WX-2") == ["The changes asked for at `aaaaaaaaaaaa` (review comment multica:c-60) wait: "
                                    "parked: the design comes first. Claude is woken once that lifts."]     # once each
    day = 26 * 60
    board.said(ev("issue.comment", day, "WX-1", "r2", Actor(ANN, "Ann"), text="release"),
               ev("issue.edited", day, "WX-2", "p2", metadata={}))
    a_pass(pol, led, board, day + 1)
    assert sorted((ref, who) for ref, who, _ in board.woken) == [("WX-1", AGENT.id), ("WX-2", AGENT.id)]
    a_pass(pol, led, board, day + 2)
    assert len(board.woken) == 2 and len(lines(board)) == len(lines(board, "WX-2")) == 1     # once per review


def nobody(why: str) -> list[str]:
    return [f"Nobody is woken to make the changes asked for at `aaaaaaaaaaaa` (review comment multica:c-41): {why}."]


def assigned(**to) -> list[Event]:
    return [filed("WX-1", 0, "WX-1:f", LINE, **to), ev("issue.comment", 0.5, "WX-1", "WX-1:r", text="release")]


NO_WAKE = "Moved to `in_progress`; a run started on it after the review, so nobody is woken."
NO_AGENT = "it is assigned to no agent, and no agent that builds has run on it"
GONE = "it is assigned to agent-gone, which is no agent on your board"
# Who a `changes` review wakes, or what the issue says when it wakes nobody (STK-3702). Each row: the board's events
# and kind, what is said at minute 4 with the runs queued then, a pass at 5 and at 6, then who is woken (a woken row is
# sent back at 5), what the issue says and what the ledger keeps, by issue (None: not read).
WAKES = (
    # cause 2: `run_since` counted every agent's run on the issue, so the reviewer's own run, or a Conductor's, could
    # stand for the builder's. Only a run of the agent the wake reaches counts now.
    ("STK-3702 the reviewer's own run, started before the review", Moves, built(), None,
     [run("WX-1", 3.8, REVIEWER, "t-r"), changes(4), run("WX-1", 4.3, CONDUCTOR, "t-c")],
     [{"id": "t-q", "ref": "WX-1", "agent": REVIEWER.id, "status": "queued"}], [("WX-1", AGENT.id)], None, None),
    ("STK-3702 the reviewer's own run, started after it", Moves, built(), None,
     [run("WX-1", 4.2, REVIEWER, "t-r"), changes(4), run("WX-1", 4.3, CONDUCTOR, "t-c")],
     [{"id": "t-q", "ref": "WX-1", "agent": REVIEWER.id, "status": "queued"}], [("WX-1", AGENT.id)], None, None),
    ("STK-3702 the builder's own run or queued run after the review needs no wake", Moves,
     [*built("WX-1"), *built("WX-2")], None,
     [run("WX-1", 3.9, AGENT, "t-0"), changes(4), changes(4, ref="WX-2", eid="multica:c-60"),
      run("WX-1", 4.2, AGENT, "t-1")],
     [{"id": "t-q", "ref": "WX-2", "agent": AGENT.id, "status": "queued"}], [],
     {"WX-1": [], "WX-2": []}, {"WX-1": [NO_WAKE], "WX-2": [NO_WAKE]}),
    # STK-2024: the Runner built it on mentions and it was assigned to nobody, so the `changes` reviews of 2026-11-12
    # and 2026-11-15 were recorded as "assigned to no agent, so nobody is woken", and nothing said so on the issue. The
    # control plane mentioned the agent of the row's newest run (cp/steps/dispatch.py:806, `run_agent`); a later run
    # of the Conductor, who builds nothing, does not count.
    ("STK-3702 work assigned to no agent wakes the agent that built it", Team,
     [*assigned(), run("WX-1", 1, BUILDER, "t-b"), run("WX-1", 2, BUILDER, "t-b", "run.finished"),
      run("WX-1", 2.5, CONDUCTOR, "t-c")], None, [changes(4)], [], [("WX-1", BUILDER.id)], {"WX-1": []}, None),
    ("STK-3702 no agent", Moves, assigned(), None, [changes(4)], [], [], {"WX-1": nobody(NO_AGENT)},
     {"WX-1": [f"Moved to `in_progress`; {NO_AGENT}, so nobody is woken."]}),
    ("STK-3702 an agent the board lacks", Moves,
     [*assigned(assignee="agent-gone", assignee_type="agent"), run("WX-1", 1, AGENT, "t-a")], None, [changes(4)], [],
     [], {"WX-1": nobody(GONE)}, {"WX-1": [f"Moved to `in_progress`; {GONE}, so nobody is woken."]}),
    # A person took the item over from the agent that built it: a `changes` review on it is theirs, and the builder is
    # not woken to fix it on its own branch next to them (dispatch's `givable` leaves a person's item alone too).
    ("STK-3702 work a person holds wakes nobody, not its builder", Team,
     [*assigned(assignee=BO, assignee_type="person"), run("WX-1", 1, BUILDER, "t-b"),
      run("WX-1", 2, BUILDER, "t-b", "run.finished")], None, [changes(4)], [], [],
     {"WX-1": nobody("it is assigned to a person")}, None),                                        # no email
    ("STK-3702 a board that cannot start a run", Moves, built(), frozenset({"issues"}), [changes(4)], [], [],
     {"WX-1": nobody("this board cannot start an agent's run")}, None),
)


@pytest.mark.parametrize("name, kind, events, capabilities, said, queued, woken, says, kept", WAKES,
                         ids=[row[0] for row in WAKES])
def test_a_changes_review_wakes_the_agent_that_builds_or_says_once_why_nobody(pol, name, kind, events, capabilities,
                                                                              said, queued, woken, says, kept):
    board, led = kind(events), SQLiteLedger()
    if capabilities is not None:
        board.capabilities = capabilities
    a_pass(pol, led, board, 3, first=True)
    board.said(*said)
    board.queued = queued
    res = a_pass(pol, led, board, 5)
    a_pass(pol, led, board, 6)
    assert [(ref, who) for ref, who, _ in board.woken] == woken
    assert not woken or res.sent_back == 1
    for ref, want in (says or {}).items():
        assert lines(board, ref) == want, ref
    for ref, want in (kept or {}).items():
        assert sent(led, ref) == want, ref
