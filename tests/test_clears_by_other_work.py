"""What clears a finding about work and runs that heals.yml's `other_kinds` read until STK-5364: for each of its kinds,
on a made ledger where the watch's pass finds it, which of that row's old `clears_by` (`look again`, `wake Conductor`,
`wait`, ACTS) the next pass then finds no more, and which it still finds. On 2026-12-09 a `word_runs` finding, a count
of the day's runs, was sorted `wake Conductor` and stood 23 hours.

A pair that clears is proven as tests/test_clears_by.py proves a row's act (`proves`): the watch finds the kind, the
`heal` tool takes the act, the woken Conductor's run makes the one move on the board its words ask, and the next pass
finds it no more and resolves its row. Those kinds are read by the row `moves` now, whose `clears_by` is that wake
(READ_BY). Every other pair is refused by the row that reads its kind (`refuses`): no one act clears every kind
`other_kinds` reads, so it names none, though a wake and a wait clear review work sent back (`machine_held sent back`).
The kinds that count what happened in the last day clear only at the window's end, whatever is done (`WINDOWED`): the
row `counts` reads them, and sends them to the owner's digest. The `machine_held` findings here are the ones the
`machine_held` row's `held in [...]` leaves to `other_kinds`. Every name and time here is made up for the test."""
from __future__ import annotations

import json
from typing import Callable

import pytest

from mandately.core import engine, health, lander, policy, push, reactions, review, words
from mandately.core.events import Actor, Event
from mandately.core.ledger import Row, Transition
from test_afterlift import CONDUCTOR
from test_clears_by import NOW, PACK, Case, found, move, proves, refuses, row_of, start
from test_heals import issue
from test_intake import mins

ACTS = ("look again", "wake Conductor", "wait")         # what `other_kinds` named before STK-5364
OWNER = "ann@wexby.example"                 # the default pack's owner on a made team (test_intake.py's ANN)
ANN = Actor(OWNER, "Ann", "person")


def run(pol, led, key: str, task: str, at: float, **data) -> str:
    """An agent's run on issue `key`, started 30 minutes before minute `at` and finished then: its row id."""
    common = {"job_id": task, "request": key, "agent": "agent-claude", **{k: v for k, v in data.items()
                                                                          if k not in ("outcome", "usage")}}
    ref = f"{key}/runs/{task}"
    engine.apply(Event("board", "run.started", mins(at - 30), ref, CONDUCTOR, common, id=f"run:{task}:started"), pol,
                 led)
    engine.apply(Event("board", "run.finished", mins(at), ref, CONDUCTOR, {**common, **data},
                       id=f"run:{task}:finished"), pol, led)
    return f"board:{ref}"


def created(pol, led, key: str, at: float = 0, status: str = "todo") -> None:
    engine.apply(Event("board", "issue.created", mins(at), key, CONDUCTOR, {"status": status}, id=f"{key}:created"),
                 pol, led)


def keep(led, key: str, **data) -> None:
    """Issue `key`'s row as the watch's next read of the board keeps it after a write of the board's (an assignment)."""
    row = led.get(f"board:{key}")
    row.data.update(data)
    led.put(row)


# --- the cases ------------------------------------------------------------------------------------------------------
def failed_runs(tmp_path, act: str) -> Case:
    """WX-1's run t1 failed two hours ago."""
    pol, reg, led, board = start(tmp_path)
    created(pol, led, "WX-1", status="in_progress")
    rid = run(pol, led, "WX-1", "t1", NOW - 120, outcome="failed")
    return Case(pol, reg, led, board, "failed_runs", rid, issue="WX-1",
                says={"wake Conductor": "WX-1's run t1 failed. Start it again."},
                then={"wake Conductor": lambda: run(pol, led, "WX-1", "t2", NOW + 1, outcome="ok")})


def word_runs(tmp_path, act: str) -> Case:
    """Ann's `go` on WX-1 woke Claude, whose run read its brief: 9,000 output tokens on a one-word reply."""
    pol, reg, led, board = start(tmp_path)
    created(pol, led, "WX-1")
    engine.apply(Event("board", "issue.comment", mins(NOW - 240), "WX-1", ANN, {"text": "go"}, id="multica:c-go"),
                 pol, led)
    rid = run(pol, led, "WX-1", "w1", NOW - 180, outcome="ok", trigger="comment", trigger_comment="multica:c-go",
              delivered=["multica:c-go"], usage=[{"model": "claude-big", "output_tokens": 9000}])
    return Case(pol, reg, led, board, "word_runs", rid, issue="WX-1",
                says={"wake Conductor": "A run woken by Ann's word on WX-1 read its brief. Finish WX-1."},
                then={"wake Conductor": lambda: move(pol, led, "WX-1", "done", mins(NOW + 1))})


def unposted_asks(tmp_path, act: str) -> Case:
    """The board took no post of WX-1's ask for a `go` an hour ago."""
    pol, reg, led, board = start(tmp_path)
    created(pol, led, "WX-1", status="in_review")
    led.put(Row(id="board:WX-1/asks/e1", kind="ask", state="unposted", opened=mins(NOW - 60),
                updated=mins(NOW - 60), owner="go", refs=["board:WX-1"], data={"needs": "go"}))
    return Case(pol, reg, led, board, "unposted_asks", "board:WX-1",
                says={"wake Conductor": "WX-1's ask for a `go` was never posted. Put it to the owner."},
                then={"wake Conductor": lambda: board.comment("WX-1", "WX-1 waits for the owner's `go`.")})


def strays(tmp_path, act: str) -> Case:
    """WX-1, neither an ask nor a step, was assigned to the owner Ann an hour ago."""
    pol, reg, led, board = start(tmp_path)
    issue(led, "WX-1", assignee=OWNER, assignee_type="person",
          stray={"at": mins(NOW - 60).isoformat(), "event": "e-a1", "owner": OWNER, "comment": None})
    return Case(pol, reg, led, board, "strays", "board:WX-1",
                says={"wake Conductor": "WX-1 is assigned to the owner and is neither an ask nor a step. Assign it "
                                        "to whoever does it."},
                then={"wake Conductor": lambda: keep(led, "WX-1", assignee="agent-claude", assignee_type="agent")})


def unreleased_work(tmp_path, act: str) -> Case:
    """WX-1, a request nobody released, sits in `todo` with nobody holding it."""
    pol, reg, led, board = start(tmp_path)
    issue(led, "WX-1", route={"kind": "request", "start": "release"})
    return Case(pol, reg, led, board, "unreleased_work", "board:WX-1",
                says={"wake Conductor": "Nobody released WX-1. Move it to backlog, where it waits for its release."},
                then={"wake Conductor": lambda: move(pol, led, "WX-1", "backlog", mins(NOW + 1))})


def twins(tmp_path, act: str) -> Case:
    """WX-2's admission found it reads like WX-1, and both are open."""
    pol, reg, led, board = start(tmp_path)
    issue(led, "WX-1")
    issue(led, "WX-2", twins={"keys": ["WX-1"], "at": mins(NOW - 120).isoformat(), "posted": True})
    return Case(pol, reg, led, board, "twins", "board:WX-2",
                says={"wake Conductor": "WX-2 does WX-1's work. Cancel it as a duplicate of WX-1."},
                then={"wake Conductor": lambda: board.close_issue("WX-2", "cancelled")})


def standing_closed(tmp_path, act: str) -> Case:
    """WX-79, a standing issue (classes.yml `standing`), was closed an hour ago."""
    pol, reg, led, board = start(tmp_path)
    pol.standing = [*pol.standing, policy.Standing(klass="E", issue="WX-79")]
    created(pol, led, "WX-79")
    move(pol, led, "WX-79", "done", mins(NOW - 60))
    return Case(pol, reg, led, board, "standing_closed", "board:WX-79",
                says={"wake Conductor": "WX-79 is a standing issue, and it was closed. Open it again."},
                then={"wake Conductor": lambda: move(pol, led, "WX-79", "todo", mins(NOW + 1))})


def stale_steps(tmp_path, act: str) -> Case:
    """Ann's step WX-7, filed blocking WX-1, is still open an hour after WX-1 closed (the closer's cancel refused)."""
    pol, reg, led, board = start(tmp_path)
    created(pol, led, "WX-1")
    move(pol, led, "WX-1", "done", mins(NOW - 60))
    led.put(Row(id="board:WX-7", kind="step", state="filed", opened=mins(0), updated=mins(0), refs=["board:WX-1"],
                data={"request": "WX-1", "blocks": "WX-1", "person": OWNER}))
    return Case(pol, reg, led, board, "stale_steps", "board:WX-7",
                says={"wake Conductor": "WX-1 closed, and Ann's step WX-7 for it is open. Tell her it may close."},
                then={"wake Conductor": lambda: board.comment("WX-7", "WX-1 closed: this step may close.")})


def unfound_passes(tmp_path, act: str) -> Case:
    """The Reviewer passed abc1234 on WX-1 three hours ago, and the Lander found it on none of WX-1's agent
    branches."""
    pol, reg, led, board = start(tmp_path)
    issue(led, "WX-1", state="in_review", reviews=[{"sha": "abc1234", "word": "pass",
                                                    "at": mins(NOW - 180).isoformat()}],
          review_repos={"abc1234": ""})
    led.set_mark(lander.mark("WX-1", ""), "abc1234")
    return Case(pol, reg, led, board, "unfound_passes", "board:WX-1",
                says={"wake Conductor": "The passed commit abc1234 of WX-1 is on none of its branches. Send it back "
                                        "to its builder to push it."},
                then={"wake Conductor": lambda: move(pol, led, "WX-1", "in_progress", mins(NOW + 1))})


def untaken_words(tmp_path, act: str) -> Case:
    """Ann said `continue` on WX-1 on the stack's page an hour ago, and the watch's pass since has not taken it."""
    pol, reg, led, board = start(tmp_path)
    created(pol, led, "WX-1")
    words.say(led, OWNER, "Ann", "WX-1", "continue", at=mins(NOW - 60))
    led.set_cursor("watch:board", mins(NOW - 30))
    return Case(pol, reg, led, board, "untaken_words", "board:WX-1",
                says={"wake Conductor": "Ann's `continue` on WX-1 was not taken. Move WX-1 on as she asked."},
                then={"wake Conductor": lambda: move(pol, led, "WX-1", "in_progress", mins(NOW + 1))})


def push_missed(tmp_path, act: str) -> Case:
    """The board's stream missed 10 comments on WX-1 12 minutes ago, the pack's `limits.push_missed`, which the poll
    read."""
    pol, reg, led, board = start(tmp_path)
    created(pol, led, "WX-1")
    led.set_mark(push.MARK, json.dumps({"missed": [{"ref": "WX-1", "kind": "issue.comment",
                                                    "at": mins(NOW - 12).isoformat()}] * 10}))
    return Case(pol, reg, led, board, "push_missed", "", issue="WX-9",
                says={"wake Conductor": "The board's stream missed a change on WX-1. Read WX-1 again."},
                then={"wake Conductor": lambda: board.comment("WX-1", "Read again.")})


def riding(tmp_path, act: str) -> Case:
    """A deploy `riding` 7 hours: a `machine_held` finding about no issue, holding nothing the row's `held` names."""
    pol, reg, led, board = start(tmp_path)
    led.put(Row(id="ship:t1", kind="ship", state="riding", opened=mins(NOW - 480), updated=mins(NOW - 420)))
    led.record(Transition("ship:t1", mins(NOW - 420), "riding", "mandately", "bot", from_state="", event="e-riding"))
    return Case(pol, reg, led, board, "machine_held", "ship:t1", issue="WX-9",
                says={"wake Conductor": "The deploy ship:t1 has ridden 7 hours. Find out why it has not come back."},
                then={"wake Conductor": lambda: board.comment("WX-9", "ship:t1 has not come back.")})


def sent_back(tmp_path, act: str) -> Case:
    """WX-1 in review two hours, held by an agent with no change, and the Reviewer sent it back an hour ago: a
    `machine_held` finding that holds nothing the `machine_held` row's `held` names (its review is neither to come nor
    left unpassed), so that row leaves it out."""
    pol, reg, led, board = start(tmp_path)
    issue(led, "WX-1", state="in_review", assignee="agent-claude", assignee_type="agent",
          reviews=[{"sha": "abc1234", "word": review.CHANGES, "at": mins(NOW - 60).isoformat()}])
    led.record(Transition("board:WX-1", mins(NOW - 120), "in_review", "agent-claude", "agent",
                          from_state="in_progress", event="e-review"))
    return Case(pol, reg, led, board, "machine_held", "board:WX-1",
                says={"wake Conductor": "The Reviewer sent WX-1 back, and it stood in review since. Move it back to "
                                        "its builder."},
                then={"wake Conductor": lambda: move(pol, led, "WX-1", "in_progress", mins(NOW + 1))})


CASES: dict[str, Callable[..., Case]] = {
    "failed_runs": failed_runs, "word_runs": word_runs, "unposted_asks": unposted_asks, "strays": strays,
    "unreleased_work": unreleased_work, "twins": twins, "standing_closed": standing_closed,
    "stale_steps": stale_steps, "unfound_passes": unfound_passes, "untaken_words": untaken_words,
    "push_missed": push_missed, "machine_held riding": riding, "machine_held sent back": sent_back}
READ_BY = {**dict.fromkeys(("strays", "unreleased_work", "twins", "standing_closed"), "moves"),
           **dict.fromkeys(("failed_runs", "word_runs", "push_missed"), "counts")}     # else `other_kinds`
CLEARS = {("strays", "wake Conductor"), ("unreleased_work", "wake Conductor"), ("twins", "wake Conductor"),
          ("standing_closed", "wake Conductor")}
SENT_BACK = "it clears it, but `other_kinds` reads kinds no one act clears, so it names none: a defect of the " \
    "`machine_held` row, whose `held` names nothing for review work sent back"
RUN = "the run's row stays closed failed in the window; "
NO_READ = "no `marks` in its facts, so it drops at most its issue's board read, which changes nothing it reads"
NO_WAIT = "its detector reads no wait"
CLEARS_NOT = {
    ("failed_runs", "look again"): f"{NO_READ}: health.py:570 counts runs closed failed in the window",
    ("failed_runs", "wake Conductor"): RUN + "a run started again that ends ok is another row, never this one",
    ("failed_runs", "wait"): f"{NO_WAIT}: health.py:570 counts closed runs, whatever their issue waits on",
    ("word_runs", "look again"): f"{NO_READ}: health.py:644 counts runs a word woke over 2,000 output tokens",
    ("word_runs", "wake Conductor"): "a past run's tokens stay spent: even its work closed, the run counts in the "
                                     "window",
    ("word_runs", "wait"): f"{NO_WAIT}: health.py:644 counts closed runs",
    ("unposted_asks", "look again"): f"{NO_READ}: health.py:1628 reads the ask row's state `unposted`",
    ("unposted_asks", "wake Conductor"): "the ask row moves only by Mandately's own post, retried each pass "
                                         "(watch.py:632), or its withdrawal; a comment of the Conductor's posts no ask",
    ("unposted_asks", "wait"): f"{NO_WAIT}: health.py:1628 reads every open ask row in `unposted`",
    ("strays", "look again"): f"{NO_READ}: intake reads a stray's holder from the board each pass already "
                              "(intake.py:2039)",
    ("strays", "wait"): f"{NO_WAIT}: intake.py:2039 reads the holder only",
    ("unreleased_work", "look again"): f"{NO_READ}: health.py:1075 reads its holder, state and release",
    ("unreleased_work", "wait"): f"{NO_WAIT}: health.py:1075 reads its holder, state and release",
    ("twins", "look again"): f"{NO_READ}: health.py:1091 reads the admission's twins and what tells them apart",
    ("twins", "wait"): f"{NO_WAIT}: health.py:1091 reads both open",
    ("standing_closed", "look again"): f"{NO_READ}: health.py:1106 reads the standing issue's close",
    ("standing_closed", "wait"): f"{NO_WAIT}: health.py:1106 reads its close",
    ("stale_steps", "look again"): f"{NO_READ}: health.py:1454 reads the open step and its closed work",
    ("stale_steps", "wake Conductor"): "the step is a person's: only they, or Mandately's `cancel step`, close it; "
                                       "the Conductor's word to them moves nothing",
    ("stale_steps", "wait"): f"{NO_WAIT}: health.py:1454 reads the step open while its work is closed",
    ("unfound_passes", "look again"): f"{NO_READ}: health.py:1522 reads the Lander's mark, looked up each pass",
    ("unfound_passes", "wake Conductor"): "a send-back keeps the pass and the Lander's mark; it clears once a branch "
                                          "holds the commit (the builder's push) or a newer review replaces it",
    ("unfound_passes", "wait"): f"{NO_WAIT}: health.py:1522 reads the reviews and the Lander's mark",
    ("untaken_words", "look again"): f"{NO_READ}: health.py:1555 reads the page's word mark, which only the "
                                     "watch's pass takes",
    ("untaken_words", "wake Conductor"): "the word is a person's, taken only by the watch's pass (words.py "
                                         "`taken`); the Conductor's move does not take it",
    ("untaken_words", "wait"): f"{NO_WAIT}: health.py:1555 reads the word mark",
    ("push_missed", "look again"): "refused: it names no issue and keeps no read; health.py:1836 counts the "
                                   "stream's misses in the window",
    ("push_missed", "wake Conductor"): "the misses stay counted for 24 hours (push.py:117); the poll read them "
                                       "already",
    ("push_missed", "wait"): "refused: it names no issue to wait on",
    ("machine_held riding", "look again"): "refused: a deploy is no issue and keeps no read",
    ("machine_held riding", "wake Conductor"): "a riding deploy is the shipper's state (health.py:1245): no board "
                                               "move of the Conductor's ends it",
    ("machine_held riding", "wait"): "refused: a deploy is no issue to wait on",
    ("machine_held sent back", "look again"): f"{NO_READ}: health.py:1148 reads its state, its runs and its "
                                              "review",
    ("machine_held sent back", "wake Conductor"): SENT_BACK,
    ("machine_held sent back", "wait"): SENT_BACK,
}
# The kinds that count what happened in the last day, by the minute it happened: they clear only when it leaves the
# window (core.health WINDOW, push WINDOW), whatever is done meanwhile.
WINDOWED = {"failed_runs": NOW - 120, "word_runs": NOW - 180, "push_missed": NOW - 12}
# The kinds that stand days on with nothing done: only a fix of what they read clears them.
STANDS = ("unposted_asks", "strays", "unreleased_work", "twins", "standing_closed", "stale_steps", "unfound_passes",
          "untaken_words")


def test_each_case_is_read_by_its_row_and_that_row_names_the_acts_that_clear_it(tmp_path):
    assert {(n, a) for n in CASES for a in ACTS} == CLEARS | set(CLEARS_NOT) and not CLEARS & set(CLEARS_NOT)
    for name, make in CASES.items():
        c = make(tmp_path / name.replace(" ", "_"), "wait")
        assert c.subject in found(c), (name, found(c))
        health.keep(c.pol, c.led, mins(NOW), register=c.reg)
        row = c.led.get(health.finding_id(c.kind, c.subject))
        by = READ_BY.get(name, "other_kinds")
        assert reactions.acting(row, c.pol, c.led, mins(NOW)).name == by, name
        assert set(row_of(PACK, by).clears_by) == {a for n, a in CLEARS if n == name}, name


@pytest.mark.parametrize("name,act", sorted(CLEARS))
def test_each_act_that_clears_clears_for_good(tmp_path, name, act):
    c = CASES[name](tmp_path, act)
    proves(c, READ_BY[name], act)
    assert c.subject not in found(c, NOW + 120)


@pytest.mark.parametrize("name,act", sorted(CLEARS_NOT))
def test_each_act_that_does_not_clear_is_refused_by_the_row_that_reads_it(tmp_path, name, act):
    refuses(CASES[name](tmp_path, act), READ_BY.get(name, "other_kinds"), act)


@pytest.mark.parametrize("name", sorted(WINDOWED))
def test_a_count_of_the_last_day_clears_only_at_the_window_s_end(tmp_path, name):
    c = CASES[name](tmp_path, "wake Conductor")
    c.then["wake Conductor"]()                      # the move a wake would ask for changes nothing it counts
    end = WINDOWED[name] + health.WINDOW.total_seconds() / 60
    assert c.subject in found(c, end - 1) and c.subject not in found(c, end + 1)


@pytest.mark.parametrize("name", STANDS)
def test_a_finding_on_what_stands_is_found_days_on(tmp_path, name):
    c = CASES[name](tmp_path, "wait")
    assert c.subject in found(c, NOW + 3 * 24 * 60)
