"""STK-3854: `brief` and `bounds` read only the consent the merge check binds.

A `## Consent` block binds as the description held it when the work was released or started (core.engine
`_take_consent`), and the merge check reads that from the watch's ledger (`consent_of`). The board's history gives every
event the description as it is now, so a replay of it (core.brief `read`) took a block written after the start as if it
had been there from the filing: on 2026-11-16 the brief listed five `scope:` lines for STK-3442, released at 15:17:26Z
on 2026-11-13, whose block an agent wrote at 15:21:10Z, and the watch had taken none. Now the session takes the
consent the watch's ledger holds where it has one, and from the board alone dates the description by its last change
(the Multica connection's `described`): a block that may have come after the start binds nothing in the brief.

Through the real Multica connection on a board in memory: WX-7, class D, is filed, given to the agent, started by its
move to in progress, and then its description changes."""
from __future__ import annotations

import shutil
from datetime import timedelta
from pathlib import Path

import pytest

from fake_http import T0, Fake, at, entry, issue, multica_routes
from mandately.adapters import multica
from mandately.core import brief, engine, policy, tools, watch
from mandately.core.ledger import SQLiteLedger

PACK = Path(__file__).resolve().parents[1] / "src" / "mandately" / "packs" / "default"
ANN = "ann@wexby.example"
PLAIN = "Mirror the login page.\n"
BLOCKED = "Mirror the login page.\n\n## Consent\nscope: wexby/api:src/*\nkeys: none\n"
FILED = [entry("g1", 0, "member", "u-ann", "created"),
         entry("g2", 5, "member", "u-ann", "assignee_changed", details={"to_id": "a-claude", "to_type": "agent"}),
         entry("g3", 10, "agent", "a-claude", "status_changed", details={"from": "todo", "to": "in_progress"})]
LATE = entry("g4", 15, "agent", "a-claude", "description_updated")     # STK-3442's: an agent writes the block


@pytest.fixture
def pol(tmp_path: Path) -> policy.PolicySet:
    d = tmp_path / ".mandately"
    shutil.copytree(PACK, d)
    (d / "people.yml").write_text(f"owner: [{ANN}]\nroles:\n  release: [{ANN}]\n  go: [{ANN}]\n  ship: [{ANN}]\n"
                                  "agents: [multica-agent:a-claude]\n")
    return policy.load(d)


def connect(tl: list[dict], description: str) -> multica.MulticaBoard:
    """The board as it stands once `tl` happened, WX-7's description now `description`."""
    last = max((multica._ts(e["created_at"]) - T0).total_seconds() / 60 for e in tl)
    one = issue("WX-7", last, created=0, labels=[{"name": "impact-d"}], description=description)
    fake = Fake({**multica_routes(), "/api/issues": lambda q: {"issues": [one] if q.get("offset") == "0" else []},
                 "/api/issues/WX-7": one, "/api/issues/WX-7/timeline": tl, "/api/issues/WX-7/task-runs": []})
    return multica.MulticaBoard(workspace="wexby", server="https://board.example", token="mul_x", writes=False,
                                transport=fake)


def watched(pol, *passes: tuple[list[dict], str, float]) -> SQLiteLedger:
    """The watch's ledger after one pass per (timeline, description, minutes): each pass reads the board as it stood
    then, up to that minute."""
    led, since = SQLiteLedger(), T0 - timedelta(minutes=5)
    for tl, description, minutes in passes:
        now = T0 + timedelta(minutes=minutes)
        watch.run_once(pol, led, connect(tl, description), start=since, now=now)
        since = now
    return led


def scope(pol, board, ledger) -> list[str] | None:
    """The scope the session hears: from `brief.read`, and the `brief` tool's, which must agree."""
    row, replayed = brief.read(board, "WX-7", pol, ledger=ledger)
    c = engine.consent_of("WX-7", pol, replayed)
    ctx = tools.Context(policy=pol, board=board, repo="wexby/api", on=True, ledger=ledger)
    told = tools._brief(ctx, {"issue": "WX-7"}).data["consent"]["scope"]
    got = None if c is None or c.scope is None else [f"{r}:{p}" for r, p in c.scope]
    assert told == got
    return got


def test_a_block_written_after_the_start_binds_nothing_and_the_session_hears_none(pol):
    """STK-3442's shape: the watch took no block, so neither the brief nor `bounds` names one, with the watch's ledger
    or from the board alone: `bounds` says the issue has no scope line, as the merge check reads it."""
    led = watched(pol, (FILED, PLAIN, 12), ([*FILED, LATE], BLOCKED, 60))
    assert led.get("board:WX-7").consent.get("description") is None          # what the merge check reads
    assert engine.consent_of("WX-7", pol, led).scope is None
    now = connect([*FILED, LATE], BLOCKED)
    assert scope(pol, now, led) is None
    assert scope(pol, now, None) is None
    ctx = tools.Context(policy=pol, board=now, repo="wexby/api", on=True, ledger=led)
    said = tools._bounds(ctx, {"issue": "WX-7", "paths": ["src/login.py"]}).text
    assert "WX-7 has no scope line, so only your rules' sensitive paths bound it." in said      # as the merge check


def test_a_block_there_before_the_start_still_binds_and_the_session_hears_it(pol):
    """A block filed with the issue, or written before its start, binds, and the brief says so either way."""
    early = entry("g0", 3, "member", "u-ann", "description_updated")
    for tl, first in (([*FILED], BLOCKED), ([FILED[0], early, *FILED[1:]], PLAIN)):
        led = watched(pol, (tl[:1], first, 2), (tl, BLOCKED, 60))
        assert led.get("board:WX-7").consent["description"] == "scope: wexby/api:src/*\nkeys: none"
        now = connect(tl, BLOCKED)
        assert scope(pol, now, led) == scope(pol, now, None) == ["wexby/api:src/*"]


def test_with_the_watchs_ledger_the_session_reads_the_block_it_took_whatever_the_board_says_now(pol):
    """The board cannot say what a description held before its last change: an edit after the start leaves the brief
    from the board alone with no block, while the watch's ledger holds the one it took at the start, which binds."""
    other = BLOCKED.replace("src/*", "docs/*")
    led = watched(pol, (FILED, BLOCKED, 12), ([*FILED, LATE], other, 60))
    assert led.get("board:WX-7").consent["description"] == "scope: wexby/api:src/*\nkeys: none"
    now = connect([*FILED, LATE], other)
    assert scope(pol, now, led) == ["wexby/api:src/*"]
    assert scope(pol, now, None) is None


def test_the_multica_connection_dates_the_description_by_its_last_change_whoever_made_it():
    board = connect([*FILED, LATE], BLOCKED)
    assert {e.data.get("described") for e in board.history("WX-7")} == {at(15)}
    assert all("described" not in e.data for e in connect(FILED, BLOCKED).history("WX-7"))
