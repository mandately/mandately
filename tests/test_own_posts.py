"""Mandately never reads a comment it posted as a word (STK-5239, core.commands `unsaid`): known by its id, kept when
the watch's pass posts it (core.rerun `Gated`), or by its last line, lifecycle.yml `signature`; never by its account,
which host sessions post from too. In 30 days to 2026-12-08 the watch refused seven of its own box replies as `up` and
`down` said by an agent, each a false `refused` finding. Through `watch.run_once` with test_personal's box on WX-50."""
from __future__ import annotations

import shutil
from datetime import timedelta
from pathlib import Path

import pytest
import yaml

from mandately.core import commands, policy
from mandately.core.events import Actor, Event
from mandately.core.ledger import base_of
from test_minter import ANN, PACKS
from test_personal import BOX, DEV, HOURS, OPS, Team, at

ACCOUNT = "mandately@wexby.example"     # the account the watch posts as, listed under `agents` as people.yml asks
SIGNED = "- posted by Mandately"         # a team's own lifecycle.yml `signature`, as boards hold it

# Mandately's own replies the watch refused as words, as the board holds them (2026-11-12 to 2026-12-08); the first,
# from before the board signed, is known by its id alone.
REFUSED = [
    ("01a1cfe1", "`up`: the box runs until 16:06 on 12 November (UTC). Made box mandately-42e8888e39 "
                 "(i-037476b83eb2638e0). It boots now, in a few minutes.\n"),
    ("01a20da4", "`up`: the box runs until 17:59 on 24 November (UTC). Box test-dev is running. It answers at "
                 f"63.185.77.154.\n\n{SIGNED}"),
    ("01a21301", "`up`: the box runs until 17:57 on 25 November (UTC). Box test-dev is running. It answers at "
                 f"54.93.180.88.\n\n{SIGNED}"),
    ("01a22ccd", "`up`: the box runs until 15:12 on 30 November (UTC). Box test-dev is running. It answers at "
                 f"3.76.34.162.\n\n{SIGNED}"),
    ("01a22cfb", "`down`: the box stops now. Box test-dev is stopping. Its disk is kept, and `up` starts it again."
                 f"\n\n{SIGNED}"),
    ("01a2356c", "`up`: allocated host h-0d6f0244a3350f052 (mac2-m2.metal in eu-central-1a) for dev. The Mac "
                 "mandately-058afada7c (i-07a1d588bc880b53c) starts on it now, from purpose=mac-manual; its address "
                 f"follows once the cloud gives it.\n\n{SIGNED}"),
    ("01a254d7", "`up`: allocated host h-0745dbd04c19dfceb (mac2-m2.metal in eu-central-1a) for dev. It is "
                 "released at 08:48 on 9 December (UTC), the end of its 24 hours or of the hours asked, and costs "
                 "until then. The Mac mandately-058afada7c (i-0ca1cd2f02f820991) starts on it now, from "
                 f"purpose=mac-manual; its address follows once the cloud gives it.\n\n{SIGNED}"),
]


@pytest.fixture
def pol(tmp_path) -> policy.PolicySet:
    d = tmp_path / ".mandately"
    shutil.copytree(PACKS / "default", d)
    (d / "people.yml").write_text(yaml.safe_dump({
        "owner": [ANN], "roles": {"release": [ANN], "go": [ANN], "ship": [ANN], "box": [OPS], "accept": [DEV]},
        "agents": ["agent-claude", ACCOUNT], "boxes": {DEV: HOURS}}, sort_keys=False))
    life = d / "lifecycle.yml"
    life.write_text(life.read_text().replace("\nsignature: Posted by Mandately.\n", f"\nsignature: '{SIGNED}'\n"))
    return policy.load(d)


def ours(when, text: str, cid: str) -> Event:
    """A comment from the account the watch posts as, as the board gives it back: `memory:<id>`."""
    return Event("board", "issue.comment", when, BOX, Actor(ACCOUNT, "Mandately"), {"text": text, "edited": False},
                 id=f"memory:{cid}")


def words(t: Team) -> list[tuple[str, str, str]]:
    return [(tr.rule, tr.verdict, tr.actor) for tr in t.ledger.transitions(f"board:{BOX}") if tr.rule.startswith("box.")]


def test_the_policy_signs_with_the_teams_own_line(pol):
    assert pol.signature == SIGNED


@pytest.mark.parametrize("cid,text", REFUSED, ids=[c for c, _ in REFUSED])
def test_each_of_the_seven_refused_replies_is_read_as_no_word(tmp_path, pol, cid, text):
    t = Team(tmp_path, pol)
    t.run(at(0, 9))
    t.say(at(0, 9, 1), "up 2")
    t.run(at(0, 9, 2))
    if SIGNED not in text:                              # unsigned: its id, kept as the watch posted it
        t.ledger.set_mark(f"{commands.POSTED}{cid}", BOX)
    t.board.held.append(ours(at(0, 9, 3), text, cid))
    t.run(at(0, 9, 4))
    assert words(t) == [("box.up", "proceed", DEV)]     # Dev's `up` alone: Mandately's reply is no word
    assert any(base_of(tr) == f"memory:{cid}" for tr in t.ledger.transitions(f"board:{BOX}"))   # still recorded
    assert f"{commands.POSTED}{cid}" not in t.ledger.marks(commands.POSTED)    # read: its mark is dropped


def test_the_account_is_not_the_test_a_host_sessions_word_from_it_is_read_as_before(tmp_path, pol):
    t = Team(tmp_path, pol)
    t.run(at(0, 9))
    t.board.held.append(ours(at(0, 9, 1), "up 2", "host-session"))     # unsigned, and no id the watch kept
    t.run(at(0, 9, 2))
    assert words(t) == [("box.up", "refuse", ACCOUNT)]  # the agents' account says no word, as before STK-5239


def test_a_reply_posted_by_the_pass_is_known_by_its_id_unsigned(tmp_path, pol):
    t = Team(tmp_path, pol)
    t.run(at(0, 9))
    t.say(at(0, 9, 1), "up 2")
    t.run(at(0, 9, 2))
    (note,) = t.notes()                                 # the memory board signs nothing: the id alone tells it
    assert t.ledger.marks(commands.POSTED) == {f"{commands.POSTED}c1": BOX}
    t.board.held.append(ours(at(0, 9, 3), note, "c1"))
    t.run(at(0, 9, 4))
    assert words(t) == [("box.up", "proceed", DEV)]


def scenario(t: Team, back: bool) -> set[str]:
    """Dev's `up` and OPS's `down`, the working day's ends and starts, over two days; with `back`, every comment the
    watch posts comes back from the board half a minute after the pass that posted it, as Multica gives it: signed,
    from the account the watch posts as, under its id. The event ids that came back."""
    said = {at(0, 9, 1): ("up 2", DEV), at(0, 20): ("up 24", DEV), at(0, 21): ("down", OPS), at(1, 7): ("up", DEV)}
    fed: set[str] = set()
    for now in [at(0, 9), at(0, 9, 2), at(0, 12), at(0, 15, 1), at(0, 20, 1), at(0, 21, 1), at(1, 6, 1), at(1, 7, 1),
                at(1, 15, 1), at(1, 16)]:
        for when, (text, who) in said.items():
            if now - timedelta(hours=4) < when < now and not any(e.at == when for e in t.board.held):
                t.say(when, text, who=who)
        before = len(t.board.posted)
        t.run(now)
        if back:
            for n, (ref, text) in enumerate(t.board.posted[before:], before + 1):
                e = Event("board", "issue.comment", now + timedelta(seconds=30), ref, Actor(ACCOUNT, "Mandately"),
                          {"text": f"{text.rstrip()}\n\n{SIGNED}", "edited": False}, id=f"memory:c{n}")
                t.board.held.append(e)
                fed.add(e.id)
    return fed


def test_every_reply_the_watch_posts_read_back_by_every_reader_changes_nothing(tmp_path, pol):
    """Each comment the watch posts, read back through every reader of the next pass, records its own comment and
    nothing else: the same posts, rows and words as a run that never reads them back."""
    (tmp_path / "alone").mkdir(), (tmp_path / "back").mkdir()
    alone, back = Team(tmp_path / "alone", pol), Team(tmp_path / "back", pol)
    scenario(alone, back=False)
    fed = scenario(back, back=True)
    assert len(fed) >= 6 and back.board.posted == alone.board.posted
    kinds = {text.split(" ", 1)[0] for _, text in back.board.posted}
    assert {"`up`:", "`down`:", "The"} <= kinds         # the replies to words and the day's own notes
    own = [tr for tr in back.ledger.transitions() if base_of(tr) in fed]
    assert own and all(tr.verdict == "record" and not tr.rule.startswith("box.") for tr in own), \
        [(tr.rule, tr.verdict, tr.reason) for tr in own if tr.verdict != "record" or tr.rule.startswith("box.")]

    def kept(t: Team):
        return ([(tr.row_id, tr.rule, tr.verdict, tr.reason) for tr in t.ledger.transitions() if base_of(tr) not in fed],
                sorted((r.id, r.state) for r in t.ledger.rows()))
    assert kept(back) == kept(alone)
    assert back.ledger.marks(commands.POSTED) == {}     # each was read, and its mark dropped
