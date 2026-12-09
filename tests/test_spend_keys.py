"""The spend reading's keys (STK-3341), carried over from the control plane's cost watch at b01add45: prices.yml
`run_hour_utc` (tools/cost_watch.py `due`), `pace_min_days` (ASK_MIN_DAYS), a budget's `asks` and `stops_work`
(REPORT_AT and `assess`), `no_reading_h` (cp/watch/cost.py `stall`), `unknown_days` (cp/spendrows.py `judge`) and the
aws_costs connection's `max_requests_month` (CE_MAX_MONTH). Each key's default is the behaviour before it. Every test
runs `spend.run` with a source, a board and a clock of its own: no test touches the network."""
from __future__ import annotations

import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from mandately.adapters.base import Bill
from mandately.core import notify, policy, spend
from mandately.core.ledger import SQLiteLedger

from test_incidents import ANN, MANDATELY, OPS, Board
from test_notify import CHAT_URL, SLACK_URL, hooks, slack
from test_spend import NOV, PACKS, day, ran
from test_spend_bills import FakeCostExplorer, aws

OCT = datetime(2026, 10, 1, tzinfo=timezone.utc)
DEC = datetime(2026, 12, 1, tzinfo=timezone.utc)


def rules(tmp_path: Path, caps: str = "", top: str = "") -> policy.PolicySet:
    d = tmp_path / ".mandately"
    if d.exists():
        shutil.rmtree(d)
    shutil.copytree(PACKS / "default", d)
    (d / "people.yml").write_text(f"owner: [{ANN}]\nagents: [{MANDATELY.id}, {OPS.id}]\n")
    (d / "prices.yml").write_text((PACKS / "default" / "prices.yml").read_text() + top + "caps:\n" +
                                  (caps or "  agents:\n    month: 100\n"))
    return policy.load(d)


def post_to(board: Board):
    def post(ref, text, who, ask=None):
        return board.comment(ref, text, who), None
    return post


def a_pass(pol, led, board, at: datetime, sources=(), writes: bool = True) -> list[str]:
    board.clock = at
    return spend.run(board, pol, led, at, post_to(board), writes, sources=sources)


def asks(board: Board) -> list[tuple[str, str]]:
    return [(r, t) for r, t, _ in board.posted if t.startswith("ASK")]


class Bills:
    """A spend connection in memory: one key's bill, or a read that fails."""

    name, limits = "ci", False

    def __init__(self, cost: float = 1.0, fails: bool = False) -> None:
        self.budgets, self.cost, self.fails, self.reads = {"agents": "acme"}, cost, fails, 0

    def usage(self, since, until):
        self.reads += 1
        if self.fails:
            raise RuntimeError("the provider gave no answer")
        return [Bill(key="acme", since=since, until=until, cost=self.cost, currency="USD")]

    def set_limit(self, key, amount):
        raise NotImplementedError


# --- the rules -----------------------------------------------------------------------------------------------------
def test_each_key_has_the_default_of_the_behaviour_before_it(tmp_path):
    pol = rules(tmp_path)
    assert pol.spend_rules == {"run_hour_utc": 0, "pace_min_days": 1.0, "no_reading_h": None, "unknown_days": None,
                               "backfill_from": None}
    assert (pol.caps["agents"]["asks"], pol.caps["agents"]["stops_work"]) == ("warn", False)
    pol = rules(tmp_path, "  agents:\n    month: 100\n    asks: cap\n    stops_work: true\n",
                "run_hour_utc: 5\npace_min_days: 3\nno_reading_h: 48\nunknown_days: 30\nbackfill_from: 2026-10-01\n")
    assert pol.spend_rules == {"run_hour_utc": 5, "pace_min_days": 3.0, "no_reading_h": 48.0, "unknown_days": 30.0,
                               "backfill_from": "2026-10-01"}
    assert (pol.caps["agents"]["asks"], pol.caps["agents"]["stops_work"]) == ("cap", True)


@pytest.mark.parametrize("caps, top, says", [
    ("", "run_hour_utc: 24\n", "prices.yml: run_hour_utc is the hour of the day"),
    ("", "run_hour_utc: true\n", "prices.yml: run_hour_utc is the hour of the day"),
    ("", "pace_min_days: 0\n", "prices.yml: pace_min_days is the days of the month"),
    ("", "pace_min_days: 28\n", "under 28"),
    ("", "no_reading_h: -1\n", "prices.yml: no_reading_h is the hours a spend connection"),
    ("", "unknown_days: soon\n", "prices.yml: unknown_days is the days a budget"),
    ("", "backfill_from: last month\n", "prices.yml: backfill_from is a date"),
    ("  agents:\n    month: 100\n    asks: always\n", "", "prices.yml: caps.agents.asks is warn"),
    ("  agents:\n    month: 100\n    stops_work: yes please\n", "",
     "prices.yml: caps.agents.stops_work is true or false"),
])
def test_a_mistake_in_a_key_names_its_file_and_key(tmp_path, caps, top, says):
    with pytest.raises(policy.PolicyError, match=says):
        rules(tmp_path, caps, top)


# --- run_hour_utc ----------------------------------------------------------------------------------------------------
def test_the_reading_runs_from_midnight_unless_run_hour_utc_says_and_a_missed_hour_reads_at_the_next_pass(tmp_path):
    led, board = SQLiteLedger(), Board()
    a_pass(rules(tmp_path), led, board, day(10, 0), writes=False)       # the default: the first pass of the UTC day
    assert led.marks(spend.DAY) == {spend.DAY: "2026-11-10"} and led.get("spend:agents:2026-11") is not None

    pol, led, src = rules(tmp_path, top="run_hour_utc: 5\n"), SQLiteLedger(), Bills()
    for hour in (0, 3, 4):
        a_pass(pol, led, board, day(10, hour) + timedelta(minutes=59), [src], writes=False)
    assert (led.marks(spend.DAY), led.get("spend:agents:2026-11"), src.reads) == ({}, None, 0)
    a_pass(pol, led, board, day(10, 7), [src], writes=False)            # no pass at 05:xx: the next one reads
    assert led.marks(spend.DAY) == {spend.DAY: "2026-11-10"} and src.reads == 1
    a_pass(pol, led, board, day(10, 8), [src], writes=False)            # once a day
    assert src.reads == 1


def test_an_ask_still_to_post_goes_out_on_a_pass_before_the_reading_hour(tmp_path):
    pol, led, board = rules(tmp_path, top="run_hour_utc: 5\n"), SQLiteLedger(), Board()
    ran(led, 1, day(10, 1), 80.0)
    a_pass(pol, led, board, day(10, 6), writes=False)                   # the reading, with the board's writes off
    assert led.get("spend:agents:2026-11").state == "warned" and asks(board) == []
    a_pass(pol, led, board, day(11, 2))                                 # before 05:00: no reading, but the ask posts
    assert led.marks(spend.DAY) == {spend.DAY: "2026-11-10"}
    assert len(asks(board)) == 1


# --- pace_min_days ---------------------------------------------------------------------------------------------------
def test_the_pace_warns_from_the_second_day_unless_pace_min_days_says_and_the_reading_shows_it_either_way(tmp_path):
    for top, warned_on in (("", 2), ("pace_min_days: 3\n", 4)):
        pol, led, board = rules(tmp_path, top=top), SQLiteLedger(), Board()
        ran(led, 1, day(1, 12), 20.0)                                   # 20 of 100: a pace of 197 on day 4
        states = {}
        for n in (2, 3, 4):
            a_pass(pol, led, board, day(n, 1), writes=False)
            row = led.get("spend:agents:2026-11")
            states[n] = row.state
            assert row.data["pace"] is not None                         # shown from the month's second day
        assert states == {n: "warned" if n >= warned_on else "open" for n in (2, 3, 4)}, (top, states)


# --- asks and stops_work ---------------------------------------------------------------------------------------------
def test_by_default_the_warn_share_asks(tmp_path):
    pol, led, board = rules(tmp_path, "  agents:\n    month: 100\n    pace: false\n"), SQLiteLedger(), Board()
    ran(led, 1, day(10, 1), 75.0)
    a_pass(pol, led, board, day(10, 9))
    [(issue, text)] = asks(board)
    assert "Your rules ask you at 70% of the cap (prices.yml: caps.agents@" in text and "stops the work" not in text


def test_asks_cap_reports_the_warn_share_and_asks_once_at_the_cap_never_again_that_month(tmp_path):
    pol = rules(tmp_path, "  agents:\n    month: 100\n    asks: cap\n")
    led, board = SQLiteLedger(), Board()
    ran(led, 1, day(10, 1), 75.0)
    a_pass(pol, led, board, day(10, 9))
    assert led.get("spend:agents:2026-11").state == "warned" and asks(board) == [] and board.filed == []
    assert [t.to_state for t in led.transitions("spend:agents:2026-11")] == ["warned"]   # the report, on the ledger
    ran(led, 2, day(10, 12), 30.0)
    a_pass(pol, led, board, day(11, 9))
    assert led.get("spend:agents:2026-11").state == "past_cap"
    [(issue, text)] = asks(board)
    assert issue == board.filed[0]["key"] and "Your rules ask you at the cap (prices.yml: caps.agents@" in text
    ran(led, 3, day(11, 12), 5.0)
    for at in (day(11, 18), day(12, 9), day(20, 9)):                    # the next pass, the next days
        a_pass(pol, led, board, at)
    assert len(asks(board)) == 1 and len(board.filed) == 1


def test_asks_cap_asks_on_the_pace_only_for_a_cap_that_stops_work_and_the_ask_says_it_stops(tmp_path):
    for stops in (False, True):
        pol = rules(tmp_path, f"  agents:\n    month: 100\n    asks: cap\n    stops_work: {str(stops).lower()}\n",
                    "pace_min_days: 3\n")
        led, board = SQLiteLedger(), Board()
        ran(led, 1, day(1, 12), 20.0)                                   # under the warn share, its pace past the cap
        a_pass(pol, led, board, day(3, 9))                              # before pace_min_days: open, no ask
        assert led.get("spend:agents:2026-11").state == "open" and asks(board) == []
        a_pass(pol, led, board, day(4, 9))
        assert led.get("spend:agents:2026-11").state == "warned"
        if not stops:
            assert asks(board) == []
            continue
        [(_, text)] = asks(board)
        assert "At the cap, the provider stops the work until the next month." in text
        assert "Your rules ask you at the cap, or when the pace reaches it (prices.yml: caps.agents@" in text
        assert "If no answer: the work goes on until the cap, where the provider stops it." in text
        a_pass(pol, led, board, day(5, 9))
        assert len(asks(board)) == 1


# --- no_reading_h ----------------------------------------------------------------------------------------------------
def silent(pol, led, at) -> list:
    return [n for n in notify.notices(notify.Settings(), pol, led, at) if n.kind == "spend.silent"]


def test_a_failed_read_is_a_line_of_the_pass_and_no_notice_unless_no_reading_h_says(tmp_path):
    pol, led, board, src = rules(tmp_path), SQLiteLedger(), Board(), Bills(fails=True)
    for n in range(10, 15):
        failed = a_pass(pol, led, board, day(n, 5), [src])
        assert failed == ["spend ci: the bills were not read: the provider gave no answer"]
    assert silent(pol, led, day(15)) == []


def test_a_connection_with_no_good_read_for_no_reading_h_gets_one_notice_a_silence(tmp_path):
    pol, led, board, src = rules(tmp_path, top="no_reading_h: 48\n"), SQLiteLedger(), Board(), Bills()
    a_pass(pol, led, board, day(10, 5), [src])                         # a good read
    src.fails = True
    a_pass(pol, led, board, day(11, 5), [src])
    assert silent(pol, led, day(12, 4)) == []                          # 47 hours since the good read
    a_pass(pol, led, board, day(12, 5), [src])
    [n] = silent(pol, led, day(12, 5))
    assert n.text == ("The ci spend connection last read its bills at 10 November 2026 05:00 UTC. Check its key: the "
                      "watch's log says why each read failed.")
    s, _ = hooks()
    chats = [slack(s)]
    conf = notify.settings({"rules": [{"id": "spend", "when": ["kind_spend.silent"], "then": "push", "why": "t"}]})
    for at in (day(12, 5), day(12, 6), day(13, 5)):                    # pushed once in the silence: a push rule
        a_pass(pol, led, board, at, [src])                             # without `every_h` (none: other_every_h)
        notify.run(chats, conf, pol, led, at, True)
    assert [t for t in s.texts() if "spend connection" in t] == [n.text]
    src.fails = False
    a_pass(pol, led, board, day(14, 5), [src])                         # it reads again: the silence ends
    assert silent(pol, led, day(14, 6)) == []
    assert SLACK_URL not in n.text and CHAT_URL not in n.text


def test_a_connection_that_never_read_counts_its_silence_from_its_first_try_and_a_removed_one_is_forgotten(tmp_path):
    pol, led, board, src = rules(tmp_path, top="no_reading_h: 48\n"), SQLiteLedger(), Board(), Bills(fails=True)
    for n in (10, 11, 12):
        a_pass(pol, led, board, day(n, 5), [src])
    [n] = silent(pol, led, day(12, 5))
    assert n.key == "spend.silent:ci:2026-11-10T05:00:00+00:00" and "since its first try at 10 November" in n.text
    a_pass(pol, led, board, day(13, 5), [])                            # the rules no longer read it
    assert silent(pol, led, day(13, 6)) == []


# --- unknown_days ----------------------------------------------------------------------------------------------------
def test_a_budget_with_no_total_asks_nobody_unless_unknown_days_says(tmp_path):
    pol, led, board = rules(tmp_path), SQLiteLedger(), Board()
    ran(led, 1, day(1, 1), None, model="mystery-model")
    for n in range(2, 31):
        a_pass(pol, led, board, day(n, 9))
    assert led.get("spend:agents:2026-11").state == "unknown" and asks(board) == [] and board.filed == []


def test_a_budget_unknown_for_unknown_days_gets_one_ask_and_an_earlier_months_ask_holds_it(tmp_path):
    pol, led, board = rules(tmp_path, top="unknown_days: 10\n"), SQLiteLedger(), Board()
    ran(led, 1, OCT + timedelta(days=24), None, model="mystery-model")
    a_pass(pol, led, board, OCT + timedelta(days=25, hours=9))         # 26 October: unknown from here
    for month, first in ((NOV, 1), (DEC, 1)):                          # a run with no cost early in each month
        ran(led, 10 + first + month.month, month + timedelta(hours=1), None, model="mystery-model")
    for n in range(1, 5):
        a_pass(pol, led, board, day(n, 9))
    assert asks(board) == []                                           # 9 days and some hours by 4 November
    a_pass(pol, led, board, day(5, 9))                                 # 10 days: the spell went on across the month
    [(issue, text)] = asks(board)
    assert board.filed[0]["title"] == "Spend: agents has no total" and issue == board.filed[0]["key"]
    assert text.startswith("ASK (owner): The agents budget has had no total since 26 October 2026. It needs a price "
                           "in prices.yml for mystery-model.")
    assert "Your rules ask you once a budget has no total for 10 days (prices.yml: unknown_days@" in text
    for at in (day(6, 9), day(30, 9), DEC + timedelta(days=20, hours=9)):   # the next day, month: never again
        a_pass(pol, led, board, at)
    assert led.get("spend:agents:2026-12").state == "unknown" and len(asks(board)) == 1 and len(board.filed) == 1


# --- aws_costs max_requests_month ------------------------------------------------------------------------------------
AWS_CAPS = "  aws:\n    month: 0.5\n    warn: 1\n    pace: false\n    runs: false\n"


def test_aws_makes_as_many_requests_a_month_as_its_days_allow_unless_max_requests_month_says():
    fake = FakeCostExplorer()
    src = aws(fake)
    for n in range(1, 31):                                              # a day each: no month cap
        src.clock = lambda n=n: day(n)
        src.usage(NOV, day(n))
    assert len(fake.calls) == 30 and src.max_month is None


def test_aws_max_requests_month_holds_across_a_new_adapter_instance(tmp_path):
    pol, led, board, fake = rules(tmp_path, AWS_CAPS), SQLiteLedger(), Board(), FakeCostExplorer()
    first = aws(fake, at=day(10), max_requests_month=2)
    assert a_pass(pol, led, board, day(10, 9), [first]) == []
    first.clock = lambda: day(11)
    assert a_pass(pol, led, board, day(11, 9), [first]) == []
    again = aws(fake, at=day(12), max_requests_month=2)                 # a restart: a new process, the same ledger
    failed = a_pass(pol, led, board, day(12, 9), [again])
    assert failed == ["spend aws: the bills were not read: aws_costs: 2 Cost Explorer requests this month already, "
                      "at $0.01 each (`max_requests_month`): no more until next month (UTC)"]
    assert len(fake.calls) == 2
    nxt = aws(fake, at=DEC + timedelta(hours=9), max_requests_month=2)
    assert a_pass(pol, led, board, DEC + timedelta(hours=9), [nxt]) == [] and len(fake.calls) == 3   # a new month


def test_the_day_cap_holds_across_a_new_adapter_instance_too(tmp_path):
    fake, led = FakeCostExplorer(), SQLiteLedger()
    pol = rules(tmp_path, AWS_CAPS)
    for _ in range(4):                                                  # 4 restarts in one day, a read each
        spend.bill(aws(fake, at=day(10)), pol, led, day(10))
    assert spend.bill(aws(fake, at=day(10)), pol, led, day(10))[0].endswith("no more until tomorrow (UTC)")
    assert len(fake.calls) == 4


def test_max_requests_month_is_a_whole_number_above_0():
    from mandately.adapters.http import NotConnected
    for bad in (0, -1, 2.5, True, "60"):
        with pytest.raises(NotConnected, match="`max_requests_month` is the Cost Explorer requests a UTC month"):
            aws(FakeCostExplorer(), max_requests_month=bad)
