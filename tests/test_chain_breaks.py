"""A chain that stops holding (STK-5810). `ask.withdrawn` recorded the word that withdrew an ask under the word's own id
with no data: a word given on the stack's page is a bare `ui:<id>`, which the step to schema 4's fill reads as
`{via: ui}`, so the chain's check refused the entry and the signed export the whole ledger (10 such entries on
one team's stack, 2026-12-11 to 12-13). Each transition core.asks records holds under the check, the step to schema 6
mends a ledger that holds such an entry, and a pass whose check does not hold is a finding told once."""
from __future__ import annotations

import shutil
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from mandately.core import asks, health, ledger, migrations, notify, passes, policy, timeouts
from mandately.core.events import Actor, Event
from mandately.core.ledger import SQLiteLedger, Transition
from mandately.evidence import chain

T0 = datetime(2026, 12, 13, 12, 42, tzinfo=timezone.utc)
ANN = "ann"
PACKS = Path(__file__).resolve().parents[1] / "src" / "mandately" / "packs"


def mins(n: float) -> datetime:
    return T0 + timedelta(minutes=n)


def holds(led) -> tuple[int, str] | None:
    return chain.first_break(led.chain(), migrations.fill)


def an_ask(n: int) -> asks.Ask:
    return asks.Ask(ref=f"WX-{n}", needs="go", who=[ANN], what="Merging wexby/api#41 waits for a `go`.", why="",
                    options=[("go", "it merges"), ("hold", "it waits")], recommended="go", if_no_answer="it waits.")


def raised(n: int, minute: float) -> Event:
    return Event("board", "issue.comment", mins(minute), f"WX-{n}", Actor(ANN, "Ann", "person"), id=f"ui:a{n}")


def a_word(led, n: int, word: str, minute: float, event: str | None = None) -> Transition:
    """A word given on the stack's page (core.words): its own id a bare `ui:<id>`, and `via: ui` in its data."""
    t = Transition(f"board:WX-{n}", mins(minute), "todo", ANN, "person", event=event or f"ui:w{n}", verdict="proceed",
                   rule=f"command.{word}", data={ledger.VIA: "ui"})
    led.record(t)
    return t


# --- 1. each transition core.asks records holds, with a word given on the page as its event -----------------------
def test_each_transition_core_asks_records_holds_under_the_chains_check_with_a_word_given_on_the_page():
    led = SQLiteLedger()
    asks.opened(an_ask(1), raised(1, 0), "ask.go", asks.Posted("c1"), mins(0), led)                     # opened
    row = asks.turned_away(an_ask(2), raised(2, 0), "ask.go", "503", mins(0), led)                       # unposted
    asks.posted(row, asks.Posted("c2"), mins(1), led)                                                    # posted
    row = asks.turned_away(an_ask(3), raised(3, 0), "ask.go", "503", mins(0), led)
    asks.withdrawn(row, "Ann said `go` first.", mins(2), "ui:w3", led)                                   # STK-5810
    last = list(led.transitions(row.id))[-1]
    assert (last.event, last.data) == ("ui:w3#withdrawn", {ledger.BASE: "ui:w3"})
    row = asks.turned_away(an_ask(5), raised(5, 0), "ask.go", "503", mins(0), led)
    asks.moot(row, "What it asked about changed.", mins(3), "ui:w5", led)                                # withdrawn
    row = asks.turned_away(an_ask(6), raised(6, 0), "ask.go", "503", mins(0), led)
    asks.answered_by(row, a_word(led, 6, "ship", 3), "Shipped.", mins(4), led)                           # withdrawn
    row = asks.opened(an_ask(7), raised(7, 0), "ask.go", asks.Posted("c7"), mins(0), led)
    asks.answered(row, a_word(led, 7, "go", 4), led)                                                     # answered
    row = asks.opened(an_ask(8), raised(8, 0), "ask.go", asks.Posted("c8"), mins(0), led)
    asks.answered_by(row, a_word(led, 8, "ship", 4), "Shipped.", mins(5), led)                           # answered
    row = asks.opened(an_ask(9), raised(9, 0), "ask.go", asks.Posted("c9"), mins(0), led)
    asks.moot(row, "WX-9 closed.", mins(5), f"{row.id}#closed", led)                                     # moved
    row = asks.opened(an_ask(10), raised(10, 0), "ask.go", asks.Posted("c10"), mins(0), led,
                      data={"timeout": {"state": "in_review", "wait": "board:WX-10#timeout"}})
    timeouts.moved(row, a_word(led, 10, "hold", 6), led)                                                 # a timeout's
    assert list(led.transitions(row.id))[-1].data == {ledger.VIA: "ui"}
    rules = {t.rule for t in led.transitions() if t.row_id.startswith("board:WX-") and "/asks/" in t.row_id}
    assert rules == {"ask.opened", "ask.unposted", "ask.withdrawn", "ask.go", "ask.ship", "ask.moved"}
    assert holds(led) is None


# --- 2. the step to schema 6 mends a ledger that holds such an entry ------------------------------------------------
@pytest.mark.old_ids        # records an `ask.withdrawn` as the code before STK-5810 did: a bare `ui:` id, no data
def test_the_step_to_6_fills_an_entry_recorded_with_no_data_its_id_gives_and_the_chain_holds_again(tmp_path):
    led = SQLiteLedger(tmp_path / "ledger.db")
    row = asks.turned_away(an_ask(1), raised(1, 0), "ask.go", "503", mins(0), led)
    led.record(Transition(row.id, mins(2), "withdrawn", asks.ASKER.id, asks.ASKER.type, from_state="unposted",
                          event="ui:9f3c", verdict="record", rule="ask.withdrawn", reason="Not posted: Ann said go."))
    a_word(led, 2, "go", 3)                                         # recorded after it, linked to it
    seq = next(s for s, t in led.chain() if t.event == "ui:9f3c")
    assert holds(led) == (seq, f"seq {seq} holds no data, and its event id says it holds some: a Mandately before "
                               "schema 4 recorded it, or its data was removed")
    links = [(s, t.hash) for s, t in led.chain()]
    led.db.execute("UPDATE meta SET value = '5' WHERE key = 'schema'")      # as a ledger 0.1.2 wrote holds it
    led.db.commit()
    led.db.close()
    again = SQLiteLedger(tmp_path / "ledger.db")                    # opening takes the step to 6
    assert again._version() == ledger.SCHEMA_VERSION == "6"
    assert holds(again) is None and [(s, t.hash) for s, t in again.chain()] == links    # no link moved
    filled = dict(again.chain())[seq]
    assert filled.data == {ledger.VIA: "ui", chain.FILLED: 4}       # outside the hash, read from its id again
    again.db.close()


def test_a_step_may_mend_the_chain_but_never_break_it_or_move_where_it_breaks():
    def snap(problems: list[str]) -> dict:
        return {"counts": {"rows": 1}, "meta": [], "last": (9, "h"), "chain": problems}
    assert migrations._differences(snap(["seq 5 holds no data"]), snap([])) == []                   # mended
    assert migrations._differences(snap([]), snap(["seq 5 holds no data"])) == [
        "the chain check went from holds to ['seq 5 holds no data']"]
    assert migrations._differences(snap(["seq 5 holds no data"]), snap(["seq 7 holds no data"])) == [
        "the chain check went from ['seq 5 holds no data'] to ['seq 7 holds no data']"]


# --- 3. a pass whose chain does not hold is a finding on `mand health`, told once ---------------------------------
@pytest.fixture
def pol(tmp_path: Path) -> policy.PolicySet:
    d = tmp_path / ".mandately"
    shutil.copytree(PACKS / "default", d)
    (d / "people.yml").write_text(f"owner: [{ANN}]\nroles:\n  release: [{ANN}]\n  go: [{ANN}]\n  ship: [{ANN}]\n")
    return policy.load(d)


class Chat:
    name, writes = "slack", True

    def __init__(self) -> None:
        self.pushed: list[notify.Notice] = []

    def push(self, notice) -> None:
        self.pushed.append(notice)


def a_pass(led, minute: float) -> dict:
    """A pass of the watch that records one word, then checks the chain over what it recorded (core.passes)."""
    steps = passes.Steps(led, mins(minute))
    a_word(led, 1, "go", minute, event=f"c-{minute}")
    return steps.end(read=1, recorded=1)["chain"]


def test_a_pass_whose_chain_breaks_is_a_finding_and_its_notice_is_pushed_once(pol, tmp_path):
    led = SQLiteLedger(tmp_path / "ledger.db")
    led.set_cursor("watch:board", mins(24 * 60))                    # the watch passes all along: no silence told
    a_word(led, 1, "go", -1)                                        # what the ledger held before the first pass
    assert a_pass(led, 0)["holds"] and health.broken_chain(led) is None
    seq = passes.last(led)["chain"]["upto"]
    led.db.execute("UPDATE transitions SET reason = 'changed' WHERE seq = ?", (seq,))
    led.db.commit()                                                 # an entry changed after it was recorded
    check = a_pass(led, 10)
    assert not check["holds"] and check["broke"] == seq
    found = [f for f in health.check(pol, led, mins(10), mins(-60)) if f.kind == "broken_chain"]
    assert [(f.count, f.at, f.data["broke"]) for f in found] == [(1, mins(10), seq)]
    why = f"the chain breaks at seq {seq}: the entry, or the one before it, changed after it was recorded"
    assert found[0].data["why"] == why
    chat = Chat()
    notify.run([chat], notify.Settings(), pol, led, mins(10), True)
    assert [(n.kind, n.key) for n in chat.pushed] == [("chain.broken", f"chain.broken:{seq}")]
    assert chat.pushed[0].text == (f"The ledger's hash chain breaks, as the watch's pass at 13 December 2026 12:52 UTC "
                                   f"found: {why}. Until it holds, `mand export` refuses the ledger. Find what changed "
                                   "the entry, or report it as a defect of Mandately.")
    a_pass(led, 20)                                                 # it stands on the next pass: told once
    notify.run([chat], notify.Settings(), pol, led, mins(20), True)
    assert len(chat.pushed) == 1
    con = sqlite3.connect(tmp_path / "ledger.db")                   # explained and put back: it holds again
    con.execute("UPDATE transitions SET reason = '' WHERE seq = ?", (seq,))
    con.commit()
    con.close()
    assert a_pass(led, 30)["holds"] and health.broken_chain(led) is None
