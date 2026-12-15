"""A `stale_waits` heal that holds (STK-5803): in the 14 days to 2026-12-14 its finding came back 12 times within a
day of the heal. Two causes, each a case here, built from the class and not from the issues it was seen on.

1. A reply read as the wait's end. A person the wait names comments on the work, and a `wait.replied` reaction wakes
   the work's owner to read it, or the comment's own mention of that owner did. The reply is the owner's to read, so
   the wait stands until the owner moves the work on. A word of that person's that took effect still ends it.
2. A wait dated too early. The board sends an issue's metadata as it is when read with every event of the window it
   reads, so a wait written in the same run after its ask was filed is dated at the window's first event, before that
   ask and before the reply the run answered (core.health `_written`).
3. A new wait counted as the old one back. A second, different wait that ends after the first one's heal is something
   new that ended, not that heal undone (core.metrics `heal_holds`, core.health WHAT).

Every name and time here is made up for the test."""
from __future__ import annotations

from datetime import timedelta

from mandately.core import health, metrics, repeats
from mandately.core.events import Actor
from mandately.core.ledger import SQLiteLedger
from test_afterlift import CONDUCTOR, Wakes
from test_flow_findings import ago, issue
from test_flow_findings import NOW as FLOW_NOW
from test_headline_health import pol, rules  # noqa: F401 - `pol`, `rules` are fixtures
from test_intake import ANN, BO, ev, filed, mins
from test_reactions import REPLY, a_pass, pol_with, reply
from test_upkeep import healed

WORDS = "Ann's pick of the two covers"


def stale(pol, led, n: float) -> list[dict]:
    """`stale_waits`' items as the watch's pass at minute `n` reads them."""
    f = next((f for f in health.check(pol, led, mins(n), mins(n) - health.WINDOW) if f.kind == "stale_waits"), None)
    return f.data["items"] if f is not None else []


def test_a_reply_the_owner_is_woken_to_read_leaves_the_wait_on_and_a_word_of_its_person_ends_it(tmp_path):
    """Ann, whom the wait names, replies on the work. With a `wait.replied` row the reply wakes the Conductor to read
    it, and the wait stands for it; without one nobody reads it, and her reply ends the wait, as before. Her `release` of
    the work ends it either way."""
    for rows, wakes in ((REPLY, 1), ("", 0)):
        pol, led = pol_with(tmp_path / str(wakes), rows=rows), SQLiteLedger()
        board = Wakes([filed("WX-1", 0, "a1", metadata={"waiting_on": WORDS})])
        a_pass(pol, led, board, 1, first=True)
        board.said(reply("WX-1", 2, "The blue one, and make the title larger."))
        a_pass(pol, led, board, 3)
        assert len([w for w in board.woken if w[1] == CONDUCTOR.id]) == wakes
        assert stale(pol, led, 3) == ([] if wakes else [{"row": "board:WX-1", "acted": ANN, "at": mins(2).isoformat()}])
        board.said(reply("WX-1", 4, "release"))
        a_pass(pol, led, board, 5)
        assert stale(pol, led, 5) == [{"row": "board:WX-1", "acted": ANN, "at": mins(4 if wakes else 2).isoformat()}]


def test_a_reply_that_mentions_the_woken_agent_or_comes_edited_leaves_the_wait_on(tmp_path):
    """Ann, whom the wait names, replies with a mention of the Conductor, the agent the `wait.replied` row wakes: her
    mention woke it already, so core.intake records no reply (`_mentions_woken`). Then a reply first read already
    edited, which it records as none either. Both are for the owner to read, as any reply is: the wait stands,
    and her `release` still ends it."""
    pol, led = pol_with(tmp_path, rows=REPLY), SQLiteLedger()
    board = Wakes([filed("WX-1", 0, "a1", metadata={"waiting_on": WORDS})])
    a_pass(pol, led, board, 1, first=True)
    board.said(reply("WX-1", 2, f"[@Conductor](mention://agent/{CONDUCTOR.id}) The blue one, here is my look.",
                     mentions=[{"id": CONDUCTOR.id, "name": CONDUCTOR.name}]),
               reply("WX-1", 2.5, "The blue one, larger title.", edited=True))
    a_pass(pol, led, board, 3)
    assert [t for t in led.transitions("board:WX-1") if t.rule == "intake.replied"] == []
    assert stale(pol, led, 3) == []
    board.said(reply("WX-1", 4, "release"))
    a_pass(pol, led, board, 5)
    assert stale(pol, led, 5) == [{"row": "board:WX-1", "acted": ANN, "at": mins(4).isoformat()}]


def test_a_wait_written_after_the_ask_it_names_counts_from_that_ask(tmp_path):
    """One window of the board's events: Bo's comment, then Ann's reply, then the ask WX-7 its run filed, then the wait
    on Ann's answer to WX-7 that the run wrote. The board sends WX-1's metadata as it is when read, so Bo's comment
    already carries the wait and dates it. Nothing after it ended it: Ann's reply came before the ask, and WX-7 is
    the ask the wait waits on. Ann's next comment, after the ask, ends it as before."""
    pol, led = pol_with(tmp_path), SQLiteLedger()
    wait = {"waiting_on": "Ann: her answer to the ask WX-7"}
    board = Wakes([filed("WX-1", 0, "a1")])
    a_pass(pol, led, board, 1, first=True)
    board.said(ev("issue.comment", 1.5, "WX-1", "c1", text="The covers are in the folder.", metadata=wait),
               ev("issue.comment", 2, "WX-1", "c2", Actor(ANN, "Ann"), text="Which one fits?", metadata=wait),
               filed("WX-7", 2.2, "a7"))
    a_pass(pol, led, board, 3)
    assert led.get("board:WX-1").data["wait_since"] == mins(1.5).isoformat()     # dated at the window's first event
    assert stale(pol, led, 3) == []
    board.said(ev("issue.comment", 4, "WX-1", "c3", Actor(ANN, "Ann"), text="The red one.", metadata=wait))
    a_pass(pol, led, board, 5)
    assert stale(pol, led, 5) == [{"row": "board:WX-1", "acted": ANN, "at": mins(4).isoformat()}]


def test_a_second_different_wait_that_ends_after_the_first_ones_heal_is_no_heal_come_back(pol):
    """WX-1 waits on WX-5; WX-5 closes and the heal takes the wait off. Then its owner waits on WX-6, which closes
    too: the same finding row's next spell, on another wait, within a day. That heal held. The same wait written back
    and found again is the heal come back, and so is a spell kept before its finding said what it found."""
    for second, how in (("WX-6, the push", "held"), ("WX-5, the export", "back"), (None, "back")):
        led = SQLiteLedger()
        issue(led, "WX-5", state="done", closed=ago(5))
        issue(led, "WX-1", md={"waiting_on": "WX-5, the export"})
        health.keep(pol, led, ago(4))
        healed(led, "board:WX-1", ago(4) + timedelta(minutes=1), "stale_waits", kind="stale_waits")
        issue(led, "WX-1")                                      # the heal took the wait off
        health.keep(pol, led, ago(4) + timedelta(minutes=2))
        issue(led, "WX-6", state="done", closed=ago(2))
        issue(led, "WX-1", md={"waiting_on": second or "WX-5, the export"})
        health.keep(pol, led, ago(2))
        rid = health.finding_id("stale_waits", "board:WX-1")
        if second is None:                                      # kept before core.health WHAT
            led.db.execute("UPDATE transitions SET data = '{}' WHERE row_id = ? AND rule = ?", (rid, health.SEEN))
            led.db.commit()
        found = {rid: [s for got in repeats.spells(led, None, ops=True, ids=[rid]).values() for s in got]}
        held = metrics.heal_holds(found, timedelta(hours=24), FLOW_NOW + timedelta(days=1))
        assert [h[1:] for h in held] == [("stale_waits", how)], second
        assert [s.what for s in found[rid]] == (["WX-5, the export", second] if second else ["", ""])
