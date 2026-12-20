"""The two escapes STK-5570 files on the team's `reactions.look` row (`.mandately/lifecycle.yml`), each read as a pass
reads it:

A. STK-5188, 2026-12-07: mandately#720, a host session's change whose check is visual, waited 53 minutes at its merge
   check for the look (19:00 to 19:53Z) with no ask in anyone's Inbox. The row woke nobody at 19:32:32 ("It is
   assigned to no agent, and no agent that builds has run on it", seq 195665): a session is no agent the board wakes.
   The merge check now asks the look itself for host-session work (core.gate `_host_look`).
B. STK-5469, 2026-12-12: the row woke the Lander on mandately#803 at 09:45 at `0008e8e`, though the Conductor had
   passed `115ab1c` at 09:44 and the Lander moved the change there at about 09:45. A `change.waits` fact at a head the
   change is leaving is read no more (core.reactions `leaving`).

No test touches the network."""
from __future__ import annotations

import shutil
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from mandately.core import asks, gate, lander, policy, reactions, watch
from mandately.core.events import Actor, Event
from mandately.core.ledger import Row, SQLiteLedger
from fake_http import T0
from test_merge_check import A, B, Writing, asked, connect, every_path

PACK = Path(__file__).resolve().parents[1] / "src" / "mandately" / "packs" / "default"
# The team's row as it reads on 2026-12-12 (.mandately/lifecycle.yml:431), its target a role here: this test reads no
# board's agents
LOOK = ("  look: {when: [change_waits, waits is look, not run_going, not ask_open], then: wake Builder, why: a visual "
        "change that waits for a look nobody was asked wakes its builder to ask it, after_min: 30, max: 2}\n")
HOSTS = "\nhosts:\n  metadata: {host_session: [\"true\", \"1\", \"yes\"]}\n"


def rules(tmp_path: Path) -> policy.PolicySet:
    """The default pack with the team's `look` row, its `hosts` marks, and ann (the owner) and bea."""
    d = tmp_path / ".mandately"
    shutil.copytree(PACK, d)
    every_path(d)
    (d / "people.yml").write_text("owner: [ann]\nroles:\n  release: [ann]\n  go: [ann, bea]\n  ship: [ann]\n"
                                  "agents: [claude]\n")
    f = d / "lifecycle.yml"
    f.write_text(f.read_text().replace("\nreactions:\n", "\nreactions:\n" + LOOK, 1) + HOSTS)
    return policy.load(d)


@pytest.fixture
def pol(tmp_path: Path) -> policy.PolicySet:
    return rules(tmp_path)


def decided(pol, led, now: datetime) -> list[tuple]:
    """The `look` row's decision on each fact it reads now."""
    (r,) = [r for r in pol.reactions if r.key == "reactions.look"]
    x = reactions.reading(pol, led, now)
    return [reactions.verdict(r, f, x, T0 - timedelta(days=1)) for f in reactions.FACTS[r.on].read(r, x)]


def wakes(v: tuple) -> bool:
    """The verdict got past every hold to whom it wakes: `act`, or with no register to read the role from, the failure
    that names it (`_target`)."""
    return v[0] == "act" or v[0] == "failed" and "no role of your register" in v[1]


# --- A. host-session work: the merge check asks the look ------------------------------------------------------------
def host_board(host: bool = True) -> Writing:
    """WX-21 with `check: visual` in its consent; with `host`, marked as host-session work."""
    board = Writing()
    board.said[0].data["consent_block"] = "scope: wx/api:src/\\*\nkeys: none\ncheck: visual"
    if host:
        board.said[0].data["metadata"] = {"host_session": "true"}
    return board


def go_given(pol, led, board, repo, forge) -> None:
    """A pass at head A (minute 10), which asks the class's `go`; ann's `go` (11); a pass that judges it (12)."""
    asked(pol, led, board, repo, forge, 10)
    board.say(11, "go")
    asked(pol, led, board, repo, forge, 12)


def looks(led) -> list[Row]:
    return sorted((r for r in led.rows(kind="ask") if r.data.get("needs") == "test"), key=lambda r: r.opened)


def test_stk_5188_a_host_sessions_visual_change_asks_its_look_in_the_persons_inbox_and_merges_on_the_ok(pol):
    board, led = host_board(), SQLiteLedger()
    repo, forge = connect()
    go_given(pol, led, board, repo, forge)
    assert led.get("board:WX-21").data["route"]["kind"] == "host"
    assert repo.statuses()[-1] == (A, "pending", "It waits for the look: ok on WX-21.")
    (issue, text, mention), = board.posted[1:]                  # one ask, on the work, to the person whose work it is
    assert (issue, mention) == ("WX-21", ["ann"])
    assert text.splitlines()[0] == "ASK (test): Does [wx/api#21](https://github.com/wx/api/pull/21) at `aaaaaaa` look right?"
    assert text.splitlines()[-1] == "Details: Its frames are the session's: on [wx/api#21](https://github.com/wx/api/pull/21) or on WX-21."
    row, = looks(led)
    assert (row.state, row.data["who"], row.data["rule"], row.data[asks.LOOK]) == ("open", ["ann"], watch.CHECK_RULE,
                                                                                   True)
    assert row.data["replies"] == ["ok", "changes: <what to fix>"]
    # the team's row: an ask is open, so nobody is woken, the 30 minutes past or not
    assert [v[:2] for v in decided(pol, led, T0 + timedelta(minutes=45))] == [("held", "ask_open")]

    assert asked(pol, led, board, repo, forge, 13).posted == 0  # asked once: the same head asks nothing more
    board.say(14, "ok")                                          # ann's reply, as she gives an agent's look
    asked(pol, led, board, repo, forge, 15)
    row, = looks(led)
    assert (row.state, asks.answer_of(row), row.data["by"]) == ("answered", "ok", "ann")
    assert repo.statuses()[-1][:2] == (A, "success")
    assert len(board.posted) == 2


def test_a_changes_reply_keeps_it_waiting_and_a_push_with_new_lines_asks_the_look_again(pol):
    board, led = host_board(), SQLiteLedger()
    repo, forge = connect()
    go_given(pol, led, board, repo, forge)
    board.say(13, "changes: the button is cut off")
    asked(pol, led, board, repo, forge, 14)
    assert [(r.state, asks.answer_of(r)) for r in looks(led)] == [("answered", "changes: <what to fix>")]
    assert repo.statuses()[-1][:2] == (A, "pending") and len(board.posted) == 2     # no new ask at the same head
    repo.push(B, minutes=15)                                     # the session's fix
    asked(pol, led, board, repo, forge, 16)
    board.say(17, "go")
    asked(pol, led, board, repo, forge, 18)
    assert [r.state for r in looks(led)] == ["answered", "open"]
    first = board.posted[-1][1].splitlines()[0]                  # asked again: its question says so first (STK-6083)
    assert first.startswith("ASK (test): Asked again at `bbbbbbb`: the change has a new commit") and \
        "Does [wx/api#21](https://github.com/wx/api/pull/21) at `bbbbbbb`" in first


def test_work_that_is_no_host_sessions_asks_no_look_and_its_builder_is_woken_as_before(pol):
    board, led = host_board(host=False), SQLiteLedger()
    repo, forge = connect()
    go_given(pol, led, board, repo, forge)
    assert repo.statuses()[-1] == (A, "pending", "It waits for the look: ok on WX-21.")
    assert looks(led) == [] and len(board.posted) == 1          # the go's ask alone
    assert gate.visual("board:WX-21", led) == ["board:WX-21"]
    (v,) = decided(pol, led, T0 + timedelta(minutes=45))
    assert wakes(v)


def test_a_look_the_session_asked_itself_stands_and_the_merge_check_asks_none(pol):
    """A session may ask its look with the `ask` tool, frames attached: that ask is the look's, so no second one."""
    board, led = host_board(), SQLiteLedger()
    repo, forge = connect()
    asked(pol, led, board, repo, forge, 10)
    board.say(11, "go")
    board.said.append(Event("board", "issue.comment", T0 + timedelta(minutes=11.5), "WX-21", Actor("ann", "Ann"),
                            {"text": asks.Ask(ref="WX-21", needs="test", who=[], what="Do the frames look right?",
                                              why="It is visual.", options=[("ok", "it merges")], recommended="ok",
                                              if_no_answer="It waits.", tool=True).text()}, id="b:11.5"))
    asked(pol, led, board, repo, forge, 12)
    (own,) = looks(led)
    assert own.data.get("asked_by") and len(board.posted) == 1  # the go's ask alone


# --- B. a head the change is leaving --------------------------------------------------------------------------------
OLD, NEW = "0008e8e6" * 5, "115ab1c9" * 5
REPO = "acme/mandately"


def stk_5469(led: SQLiteLedger) -> tuple[Row, Row]:
    """STK-5469 and its #803, opened by the Lander at OLD, which waits for its look there since 09:00."""
    at = T0.replace(hour=9)
    issue = Row("board:STK-5469", "request", "built", T0, T0, data={
        "reviews": [{"sha": OLD, "word": "pass", "name": "Conductor", "by": "multica-agent:conductor",
                     "at": at.isoformat()}], lander.REPOS: {OLD: REPO}})
    change = Row(f"git:{REPO}#803", "land", "opened", T0, T0, refs=["board:STK-5469"], data={
        "repo": REPO, "issue": "STK-5469", "head_sha": OLD,
        "landed_for": {"role": "Lander", "head": OLD, "at": T0.isoformat()},
        "judged": {"sha": OLD, "conclusion": "pending", "why": "look", "since": at.isoformat()}})
    led.put(issue)
    led.put(change)
    led.set_mark(lander.mark("STK-5469", REPO), OLD)
    return issue, change


def test_stk_5469_the_look_wakes_nobody_at_a_head_the_lander_moves_on_from_until_the_check_judges_the_new_one(pol):
    led = SQLiteLedger()
    issue, change = stk_5469(led)
    woke = T0.replace(hour=9, minute=45, second=39)
    (v,) = decided(pol, led, woke)
    assert wakes(v)                                             # 45 minutes at OLD and nothing newer: the wake
    issue.data["reviews"].append({"sha": NEW, "word": "pass", "name": "Conductor", "by": "multica-agent:conductor",
                                  "at": woke.replace(minute=44, second=0).isoformat()})
    led.put(issue)
    assert lander.moves_to(change, issue, led) == NEW
    assert decided(pol, led, woke) == []                        # passed newer: the Lander moves it, nobody is woken
    led.set_mark(lander.mark("STK-5469", REPO), NEW)            # moved: its head is NEW, not judged yet
    change.data.update(head_sha=NEW, heads=[OLD])
    led.put(change)
    assert reactions.leaving(change, change.data["judged"], issue, led)
    assert decided(pol, led, woke + timedelta(minutes=1)) == []
    judged = woke + timedelta(minutes=2)                        # the check judges NEW: it waits for its own look
    watch._judged(f"{REPO}#803", NEW, "pending", "look", led, judged)
    change = led.get(change.id)
    assert not reactions.leaving(change, change.data["judged"], issue, led)
    assert [v[0] for v in decided(pol, led, judged + timedelta(minutes=29))] == ["wait"]
    (v,) = decided(pol, led, judged + timedelta(minutes=30))
    assert wakes(v)


def test_a_change_whose_row_keeps_no_head_is_read_at_the_head_its_check_judged(pol):
    """A row with no `head_sha` (one written before the forge gave it) is read at its judged head, as before."""
    led = SQLiteLedger()
    issue, change = stk_5469(led)
    change.data.pop("head_sha")
    led.put(change)
    assert not reactions.leaving(change, change.data["judged"], issue, led)
    (v,) = decided(pol, led, T0.replace(hour=9, minute=45))
    assert wakes(v)

