"""Spend against caps (STK-2691): once a UTC day, each budget's month to date from the runs' costs, and one ask when it
is about to pass its cap. Against a board in memory: no test touches the network."""
from __future__ import annotations

import dataclasses
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from mandately.core import health, metrics, policy, spend, watch
from mandately.core import lines as core_lines
from mandately.core.events import Actor, Event
from mandately.core.ledger import Row, SQLiteLedger

from test_incidents import ANN, MANDATELY, OPS, Board

PACKS = Path(__file__).resolve().parents[1] / "src" / "mandately" / "packs"
NOV = datetime(2026, 11, 1, tzinfo=timezone.utc)
CAPS = """
caps:
  agents:
    month: 100
    task: 20
  haiku:
    month: 1000
    warn: 0.9
    models: [claude-haiku-*]
"""


def day(n: float, hour: int = 9) -> datetime:
    return NOV + timedelta(days=n - 1, hours=hour)


@pytest.fixture
def pol(tmp_path: Path) -> policy.PolicySet:
    d = tmp_path / ".mandately"
    shutil.copytree(PACKS / "default", d)
    (d / "people.yml").write_text(f"owner: [{ANN}]\nagents: [{MANDATELY.id}, {OPS.id}]\n")
    (d / "prices.yml").write_text((PACKS / "default" / "prices.yml").read_text() + CAPS)
    return policy.load(d)


def ran(led, n: int, at: datetime, cost: float | None, issue: str = "WX-7", model: str = "claude-opus-5-5",
        usage: bool = True) -> None:
    led.put(Row(id=f"board:{issue}/runs/r{n}", kind="run", state="done", opened=at - timedelta(minutes=30), updated=at,
                closed=at, cost=cost, outcome="done", refs=[f"board:{issue}"],
                data={"usage": [{"model": model, "input_tokens": 1}] if usage else []}))


def on_board(board: Board, *issues: str) -> None:
    for i in issues:
        board.held.append(Event("board", "issue.created", NOV, i, Actor(ANN, "Ann"), {"title": i, "status": "todo"},
                                id=f"{i}:created"))


def run(pol, led, board, at: datetime, first: bool = False) -> watch.PassResult:
    board.clock = at
    return watch.run_once(pol, led, board, start=NOV - timedelta(days=1) if first else None, now=at)


def asks_on(board: Board, issue: str) -> list[str]:
    """The asks posted on `issue`, or on an ask issue filed under it (STK-3354)."""
    under = {f["key"] for f in board.filed if f.get("parent") == issue}
    return [t for r, t, _ in board.posted if (r == issue or r in under) and t.startswith("ASK")]


def budgets(board: Board) -> list[dict]:
    """The issues filed for a budget's ask: not an ask issue under the work (a task over its cap asks there)."""
    return [f for f in board.filed if not f.get("parent")]


def test_a_budget_past_its_warn_share_gets_one_ask_a_month(pol):
    board, led = Board(), SQLiteLedger()
    on_board(board, "WX-7")
    ran(led, 1, day(3), 15.0)
    run(pol, led, board, day(20), first=True)         # 15 of 100 by the 20th: open, and its pace stays under
    row = led.get("spend:agents:2026-11")
    assert (row.state, row.data["mtd"], row.cost) == ("open", 15.0, None) and board.filed == []
    for n, c in ((2, 30.0), (3, 30.0)):
        ran(led, n, day(20, 12), c)
    run(pol, led, board, day(21))                     # 75 of 100: past 70%
    row = led.get("spend:agents:2026-11")
    assert row.state == "warned" and row.data["mtd"] == 75.0
    [filed] = budgets(board)
    assert filed["title"] == "Spend: agents at 75% of its cap for November 2026" and filed["assignee"] is None
    [ask] = asks_on(board, filed["key"])
    assert ask.startswith("ASK (owner): The agents budget has spent USD 75.00 of its USD 100.00 cap for November 2026.")
    assert "nobody is asked again about agents in November 2026" in ask
    assert [m for r, t, m in board.posted if r == filed["key"]] == [[ANN]]
    ran(led, 4, day(21, 12), 30.0)
    for d in (22, 23):
        run(pol, led, board, day(d))
    row = led.get("spend:agents:2026-11")
    assert row.state == "past_cap" and len(budgets(board)) == 1 and len(asks_on(board, filed["key"])) == 1
    found = {f.kind: f for f in health.check(pol, led, day(23), day(22))}
    assert core_lines.health_line(found["over_cap"], day(23), 24) == \
        "Budgets past their cap this month: 1 (agents, USD 105.00 of USD 100.00)."
    ran(led, 5, datetime(2026, 12, 1, 8, tzinfo=timezone.utc), 80.0)
    run(pol, led, board, datetime(2026, 12, 2, 9, tzinfo=timezone.utc))   # a new month: a new row, a new ask
    assert led.get("spend:agents:2026-11").state == "closed"
    assert led.get("spend:agents:2026-12").state == "warned" and len(budgets(board)) == 2


def test_a_budget_issue_whose_metadata_failed_keeps_its_key_and_is_filed_once(pol):
    board, led = Board(), SQLiteLedger()
    on_board(board, "WX-7")
    ran(led, 1, day(20, 12), 75.0)
    board.metadata_fails = 1                          # the issue is filed, then the board fails on its metadata
    r = run(pol, led, board, day(21), first=True)
    [filed] = budgets(board)
    assert led.get("spend:agents:2026-11").data["ask_issue"] == filed["key"]
    assert [u for u in r.unfiled if filed["key"] in u] and len(asks_on(board, filed["key"])) == 1
    for d in (22, 23):
        run(pol, led, board, day(d))
    assert len(budgets(board)) == 1 and len(asks_on(board, filed["key"])) == 1


def test_a_pace_that_reaches_the_cap_before_the_month_ends_asks(pol):
    board, led = Board(), SQLiteLedger()
    on_board(board, "WX-7")
    ran(led, 1, day(4), 18.0)
    run(pol, led, board, day(5, 0), first=True)       # 18 in 4 days: 135 by the 30th
    row = led.get("spend:agents:2026-11")
    assert row.state == "warned" and row.data["pace"] == 135.0
    assert "At this pace it spends USD 135.00 by the end of the month." in asks_on(board, board.filed[0]["key"])[0]


def test_no_pace_on_the_first_day(pol):
    board, led = Board(), SQLiteLedger()
    ran(led, 1, day(1, 1), 5.0)
    run(pol, led, board, day(1, 2), first=True)
    assert led.get("spend:agents:2026-11").data["pace"] is None and board.filed == []


def test_a_task_over_its_cap_gets_one_ask_on_its_issue(pol):
    board, led = Board(), SQLiteLedger()
    on_board(board, "WX-7", "WX-8")
    run(pol, led, board, day(9), first=True)
    for n in range(3):
        ran(led, n, day(9, 10 + n), 8.0, issue="WX-8")
    ran(led, 9, day(9, 10), 1.0, issue="WX-7")
    run(pol, led, board, day(10))
    [ask] = asks_on(board, "WX-8")
    assert ask.startswith("ASK (owner): The agents' runs on WX-8 have cost USD 24.00, past the agents cap of "
                          "USD 20.00 for one task.")
    assert asks_on(board, "WX-7") == []
    for d in (11, 12):
        run(pol, led, board, day(d))
    assert len(asks_on(board, "WX-8")) == 1
    assert led.get("spend:agents:2026-11").data["tasks_over"][0]["issue"] == "WX-8"


def test_unpriced_runs_are_named_and_a_month_of_them_has_no_total(pol):
    board, led = Board(), SQLiteLedger()
    ran(led, 1, day(2), 10.0)
    ran(led, 2, day(2), None, issue="WX-9", model="gpt-9")
    run(pol, led, board, day(3), first=True)
    row = led.get("spend:agents:2026-11")
    assert (row.data["mtd"], row.data["unpriced"], row.data["unpriced_issues"]) == (10.0, 1, ["WX-9"])
    assert "1 run has no cost, so this is a lower bound." in spend.reading(row)
    hai = led.get("spend:haiku:2026-11")
    assert (hai.state, hai.data["mtd"]) == ("open", 0.0)          # no haiku runs: nothing spent, and that is known
    led2 = SQLiteLedger()
    ran(led2, 1, day(2), None, model="gpt-9")
    ran(led2, 2, day(2), None, issue="WX-9", usage=False)
    run(pol, led2, Board(), day(3), first=True)
    row = led2.get("spend:agents:2026-11")
    assert (row.state, row.data["mtd"]) == ("unknown", None)
    assert row.data["needs"] == "a price in prices.yml for gpt-9 and the token usage of 1 run, which your board " \
                                "does not report"


def test_a_days_second_pass_does_nothing(pol):
    board, led = Board(), SQLiteLedger()
    on_board(board, "WX-7")
    ran(led, 1, day(3), 80.0)
    run(pol, led, board, day(5), first=True)
    def mine():
        return [t for t in led.transitions() if t.row_id.startswith("spend:") or "/asks/" in t.row_id]
    seen = (len(mine()), len(board.filed), len(board.posted), led.get("spend:agents:2026-11").updated)
    ran(led, 2, day(5, 10), 10.0)                     # a run later the same day: read tomorrow
    run(pol, led, board, day(5, 11))
    assert (len(mine()), len(board.filed), len(board.posted), led.get("spend:agents:2026-11").updated) == seen
    run(pol, led, board, day(6))
    assert led.get("spend:agents:2026-11").data["mtd"] == 90.0


def test_with_writes_off_the_readings_are_recorded_and_nothing_is_posted(pol):
    board, led = Board(writes=False), SQLiteLedger()
    ran(led, 1, day(3), 99.0)
    run(pol, led, board, day(5), first=True)
    assert led.get("spend:agents:2026-11").state == "warned" and board.filed == [] and board.posted == []


def test_a_budget_counts_its_own_models_and_the_bills_a_connection_writes(pol):
    led = SQLiteLedger()
    ran(led, 1, day(2), 3.0, model="claude-haiku-5-5")
    ran(led, 2, day(2), 7.0)
    led.put(Row(id="bill:haiku:1", kind="spend", state="billed", opened=day(2), updated=day(2), cost=4.0,
                data={"budget": "haiku"}))
    rows = {r.data["budget"]: r for r in spend.read(pol, led, day(3))}
    assert rows["haiku"].data["mtd"] == 7.0 and rows["agents"].data["mtd"] == 10.0


def test_the_readings_are_never_counted_as_spend_by_the_measures(pol):
    led = SQLiteLedger()
    ran(led, 1, day(2), 7.0)
    before = metrics.measure(pol, led, NOV, day(10))
    spend.read(pol, led, day(3))
    assert metrics.measure(pol, led, NOV, day(10)) == before


def test_malformed_caps_are_refused_naming_the_file_and_key(tmp_path):
    for caps, said in (("caps: [1]", "prices.yml: `caps` maps a budget's name"),
                       ("caps:\n  Agents: {month: 1}", "prices.yml: caps.Agents: a budget's name"),
                       ("caps:\n  agents: {warn: 0.5}", "prices.yml: caps.agents: give a `month` cap"),
                       ("caps:\n  agents: {month: 0}", "prices.yml: caps.agents.month is an amount"),
                       ("caps:\n  agents: {month: 5, warn: 2}", "prices.yml: caps.agents.warn is the share"),
                       ("caps:\n  agents: {month: 5, models: claude}", "prices.yml: caps.agents.models is a list"),
                       ("caps:\n  agents: {month: 5, per: day}", "prices.yml: caps.agents: `per` is not a key here")):
        d = tmp_path / str(abs(hash(caps)))
        shutil.copytree(PACKS / "default", d)
        (d / "prices.yml").write_text((PACKS / "default" / "prices.yml").read_text() + caps + "\n")
        with pytest.raises(policy.PolicyError, match=said.replace("`", ".")):
            policy.load(d)


def test_the_default_prices_set_no_caps(tmp_path):
    d = tmp_path / "d"
    shutil.copytree(PACKS / "default", d)
    assert policy.load(d).caps == {}



# --- seats: each subscription at list price beside what is billed (STK-3041) -------------------------------------------
SUBS = """
subscriptions:
  claude-ann: {list: 100, covered_by: credits, plan: Max 5x, source: "https://claude.com/pricing", as_of: 2026-10-19}
  claude-ops: {list: 100, since: 2026-10-14, source: "https://claude.com/pricing", as_of: 2026-10-19}
  github: {list: 21, billed: 4, covered_by: a discount, since: 2026-11-01, source: "our contract", as_of: 2026-11-01}
"""


def with_subs(tmp_path: Path, extra: str = "") -> policy.PolicySet:
    d = tmp_path / ".mandately"
    shutil.copytree(PACKS / "default", d, dirs_exist_ok=True)
    (d / "people.yml").write_text(f"owner: [{ANN}]\nagents: [{MANDATELY.id}, {OPS.id}]\n")
    (d / "prices.yml").write_text((PACKS / "default" / "prices.yml").read_text() + SUBS + extra)
    return policy.load(d)


def seat_rows(led) -> dict[str, tuple]:
    return {r.id: (r.cost, r.data["billed"], r.data["covered_by"]) for r in led.rows(kind="spend") if r.data.get("seat")}


def test_a_fixture_month_gives_one_spend_row_per_subscription_with_its_list_and_billed_prices(tmp_path):
    pol, led = with_subs(tmp_path), SQLiteLedger()
    assert spend.run(None, pol, led, day(8), None, False) == []          # no caps: the seats are still written
    assert seat_rows(led) == {
        "seat:claude-ann:2026-10": (100.0, 0.0, "credits"),              # no `since`: from the month before this one
        "seat:claude-ann:2026-11": (100.0, 0.0, "credits"),
        "seat:claude-ops:2026-10": (pytest.approx(100 * 18 / 31), pytest.approx(100 * 18 / 31), None),  # from the 14th
        "seat:claude-ops:2026-11": (100.0, 100.0, None),
        "seat:github:2026-11": (21.0, 4.0, "a discount")}
    row = led.get("seat:claude-ann:2026-11")
    assert (row.kind, row.state, row.opened, row.data["list"], row.data["until"]) == \
        ("spend", "seat", NOV, 100.0, "2026-12-01T00:00:00+00:00")
    [said] = [t.reason for t in led.transitions() if t.row_id == row.id]
    assert said == "claude-ann: USD 100.00 at list price for November 2026, USD 0.00 billed, covered by credits."
    assert spend.read(with_subs(tmp_path, CAPS), led, day(8))[0].data["mtd"] == 0        # budgets never count seats


def test_this_months_seat_follows_an_edit_and_an_earlier_month_stays_as_written(tmp_path):
    pol, led = with_subs(tmp_path), SQLiteLedger()
    spend.run(None, pol, led, day(8), None, False)
    spend.run(None, pol, led, day(8, 18), None, False)                    # the day's second pass reads nothing again
    ann = {**pol.subscriptions["claude-ann"], "list": 200.0, "billed": 200.0, "covered_by": None}    # credits ran out
    pol = dataclasses.replace(pol, subscriptions={**pol.subscriptions, "claude-ann": ann})
    spend.run(None, pol, led, day(9), None, False)
    rows = seat_rows(led)
    assert rows["seat:claude-ann:2026-11"] == (200.0, 200.0, None)
    assert rows["seat:claude-ann:2026-10"] == (100.0, 0.0, "credits")
    said = [(t.row_id, t.to_state, t.at) for t in led.transitions() if t.row_id.startswith("seat:")]
    assert len(said) == 7                                     # one per row, when it opened; October's two closed
    assert [(i, at) for i, to, at in said if to == "closed"] == [("seat:claude-ann:2026-10", day(8)),
                                                                 ("seat:claude-ops:2026-10", day(8))]
    assert led.get("seat:claude-ann:2026-10").closed == NOV       # at its month's end, recorded when it was written


def test_the_cost_per_merged_change_counts_the_seats_by_the_days_of_its_window_beside_the_bills(tmp_path):
    from mandately.core import engine
    pol, led = with_subs(tmp_path), SQLiteLedger()
    bot = Actor(MANDATELY.id, "Mandately")
    for n in (1, 2):
        engine.apply(Event("git", "pr.merged", day(n + 2), f"o/api#{n}", bot,
                           {"paths": ["src/a.py"], "sha": str(n) * 40}), pol, led)
    ran(led, 1, day(3), 50.0)                       # priced at the API's prices: what a seat already pays for
    before = metrics.measure(pol, led, NOV, day(11, 0))
    assert before["merged_changes"] == 2 and before["cost_per_merged_change"] == 25.0      # the runs, with no spend
    spend.run(None, pol, led, day(8), None, False)
    led.put(Row(id="bill:or:k:2026-11-01", kind="spend", state="billed", opened=NOV, updated=day(8), cost=6.0,
                data={"budget": "agents"}))
    seats = 100 * 10 / 30 + 100 * 10 / 30 + 21 * 10 / 30          # ten of November's thirty days, at list price
    m = metrics.measure(pol, led, NOV, day(11, 0))
    assert m["cost_per_merged_change"] == round((seats + 6.0) / 2, 2)
    october = metrics.measure(pol, led, datetime(2026, 10, 1, tzinfo=timezone.utc), NOV)
    assert october["cost_per_merged_change"] is None and october["merged_changes"] == 0


def test_the_default_prices_list_no_subscriptions_and_malformed_ones_are_refused(tmp_path):
    d = tmp_path / "d"
    shutil.copytree(PACKS / "default", d)
    assert policy.load(d).subscriptions == {}
    for subs, said in (("subscriptions: [1]", "prices.yml: `subscriptions` maps a seat's name"),
                       ("subscriptions:\n  Ann: {list: 1}", "prices.yml: subscriptions.Ann: a seat's name"),
                       ("subscriptions:\n  ann: {source: x, as_of: 2026-11-01}", "subscriptions.ann.list is an amount"),
                       ("subscriptions:\n  ann: {list: -1, source: x, as_of: 2026-11-01}",
                        "subscriptions.ann.list is an amount"),
                       ("subscriptions:\n  ann: {list: 1, billed: yes, source: x, as_of: 2026-11-01}",
                        "subscriptions.ann.billed is an amount"),
                       ("subscriptions:\n  ann: {list: 1}", "subscriptions.ann: `source` says where"),
                       ("subscriptions:\n  ann: {list: 1, since: soon, source: x, as_of: 2026-11-01}",
                        "subscriptions.ann.since is a date"),
                       ("subscriptions:\n  ann: {list: 1, per: year, source: x, as_of: 2026-11-01}",
                        "subscriptions.ann: `per` is not a key here")):
        d = tmp_path / str(abs(hash(subs)))
        shutil.copytree(PACKS / "default", d)
        (d / "prices.yml").write_text((PACKS / "default" / "prices.yml").read_text() + subs + "\n")
        with pytest.raises(policy.PolicyError, match=said.replace("`", ".")):
            policy.load(d)


# --- the spend connection: OpenRouter's bills and key limits (STK-2981) ------------------------------------------------
# The response shapes follow OpenRouter's API reference for GET /api/v1/keys and PATCH /api/v1/keys/{hash}; the contents
# are made up, and no test calls OpenRouter.
import json
import re
import urllib.parse

from mandately.adapters import openrouter
from mandately.adapters.base import Bill, WritesOff
from mandately.adapters.conformance import check_spend
from mandately.adapters.http import NotConnected

OR = "https://openrouter.ai/api/v1"
PROVISIONING = "sk-or-v1-provisioning-made-up"


def key(name: str, n: int, monthly: float, limit: float | None = None, reset: str | None = None,
        disabled: bool = False) -> dict:
    return {"hash": f"{n:02d}" + "ab" * 31, "name": name, "label": f"sk-or-v1-{n:02d}a...f{n:02d}", "disabled": disabled,
            "limit": limit, "limit_remaining": None if limit is None else max(0.0, limit - monthly),
            "limit_reset": reset, "include_byok_in_limit": False, "usage": monthly + 100.0, "usage_daily": 1.5,
            "usage_weekly": 9.0, "usage_monthly": monthly, "byok_usage": 0, "byok_usage_daily": 0,
            "byok_usage_weekly": 0, "byok_usage_monthly": 0, "created_at": "2026-09-01T10:00:00Z",
            "updated_at": "2026-10-30T10:00:00Z"}


class FakeOpenRouter:
    """OpenRouter's key routes in memory: the list pages by `offset`, 2 keys a page, and a PATCH changes the key."""

    def __init__(self, *keys: dict) -> None:
        self.keys = [dict(k) for k in keys]
        self.calls: list[tuple[str, str, dict, dict | None]] = []
        self.fail = False

    def __call__(self, method, url, headers, body):
        u = urllib.parse.urlsplit(url)
        q = dict(urllib.parse.parse_qsl(u.query))
        self.calls.append((method, u.path, q, json.loads(body) if body else None))
        if headers.get("Authorization") != f"Bearer {PROVISIONING}":
            return 401, {}, b'{"error": {"code": 401, "message": "No auth credentials found"}}'
        if self.fail:
            return 400, {}, b'{"error": {"code": 400, "message": "made-up refusal"}}'
        if method == "GET" and u.path == "/api/v1/keys":
            shown = [k for k in self.keys if q.get("include_disabled") == "true" or not k["disabled"]]
            start = int(q.get("offset") or 0)
            return 200, {}, json.dumps({"data": shown[start:start + 2]}).encode()
        m = re.fullmatch(r"/api/v1/keys/([0-9a-f]+)", u.path)
        if method == "PATCH" and m:
            k = next((k for k in self.keys if k["hash"] == m.group(1)), None)
            if k is None:
                return 404, {}, b'{"error": {"code": 404, "message": "Not found"}}'
            k.update(json.loads(body))
            return 200, {}, json.dumps({"data": k}).encode()
        return 404, {}, b'{"error": {"code": 404, "message": "Not found"}}'

    def patches(self) -> list:
        return [(path, body) for method, path, _, body in self.calls if method == "PATCH"]


def router(fake: FakeOpenRouter, writes: bool = False, at: datetime | None = None,
           budgets: dict | None = None) -> openrouter.OpenRouterSpend:
    return openrouter.OpenRouterSpend(budgets={"agents": "mandately-agents"} if budgets is None else budgets,
                                      writes=writes, transport=fake, clock=lambda: at or day(10),
                                      env={"OPENROUTER_PROVISIONING_KEY": PROVISIONING})


def three_keys(agents_limit: float | None = None, reset: str | None = None) -> FakeOpenRouter:
    return FakeOpenRouter(key("mandately-agents", 1, 30.0, agents_limit, reset), key("ci", 2, 4.25),
                          key("old", 3, 0.5, disabled=True))


def test_the_openrouter_connection_conforms():
    fake = three_keys()
    assert check_spend(lambda writes: router(fake, writes), NOV, day(10), "mandately-agents") == []


def test_the_conformance_check_finds_a_source_that_writes_while_writes_are_off():
    class Careless(openrouter.OpenRouterSpend):
        def set_limit(self, key, amount):
            self.writes = True
            try:
                return super().set_limit(key, amount)
            finally:
                self.writes = False
    fake = three_keys()
    problems = check_spend(lambda writes: Careless(budgets={"agents": "mandately-agents"}, transport=fake,
                                                   clock=lambda: day(10), env={"OPENROUTER_PROVISIONING_KEY":
                                                                               PROVISIONING}),
                           NOV, day(10), "mandately-agents")
    assert any("wrote while writes are off" in p for p in problems)


def test_openrouter_bills_each_key_for_the_month_so_far_every_page_and_disabled_keys_too():
    fake = three_keys(250.0, "monthly")
    bills = router(fake).usage(NOV, day(10))
    assert [(b.key, b.cost, b.currency, b.limit, b.reset) for b in bills] == [
        ("ci", 4.25, "USD", None, None), ("mandately-agents", 30.0, "USD", 250.0, "monthly"), ("old", 0.5, "USD", None,
                                                                                              None)]
    assert all((b.since, b.until) == (NOV, day(10)) for b in bills)
    assert [q["offset"] for m, _, q, _ in fake.calls] == ["0", "2", "3"]
    assert router(fake).usage(NOV - timedelta(days=30), NOV - timedelta(days=1)) == []   # October: not known


def test_two_keys_of_one_name_are_told_apart_and_a_budget_naming_that_name_is_refused():
    fake = FakeOpenRouter(key("shared", 1, 1.0), key("shared", 2, 2.0))
    assert [b.key for b in router(fake, budgets={}).usage(NOV, day(10))] == ["shared#01ababab", "shared#02ababab"]
    with pytest.raises(ValueError, match="more than one key is called shared"):
        router(fake, budgets={"agents": "shared"}).usage(NOV, day(10))
    with pytest.raises(ValueError, match="no key called shared"):
        router(fake, writes=True, budgets={}).set_limit("shared", 5)
    assert fake.patches() == []


def test_the_openrouter_key_goes_only_to_its_host_and_a_missing_one_says_what_to_set():
    with pytest.raises(NotConnected, match="OPENROUTER_PROVISIONING_KEY"):
        openrouter.OpenRouterSpend(env={})
    with pytest.raises(NotConnected, match="names https://openrouter.example, but"):
        openrouter.OpenRouterSpend(url="https://openrouter.example/api/v1",
                                   env={"OPENROUTER_PROVISIONING_KEY": PROVISIONING})
    own = openrouter.OpenRouterSpend(url="https://or.acme.dev/api/v1", env={
        "OPENROUTER_PROVISIONING_KEY": PROVISIONING, "OPENROUTER_API_URL": "https://or.acme.dev/api/v1"})
    assert own.http.base == "https://or.acme.dev/api/v1"
    for budgets, said in (({"agents": "k", "haiku": "k"}, "one key for two budgets"), (["k"], "maps each budget")):
        with pytest.raises(NotConnected, match=said):
            openrouter.OpenRouterSpend(budgets=budgets, env={"OPENROUTER_PROVISIONING_KEY": PROVISIONING})


def test_the_bills_of_a_named_key_are_spend_rows_the_budget_counts_replaced_not_added_each_day(pol):
    led, fake = SQLiteLedger(), three_keys()
    ran(led, 1, day(3), 15.0)
    assert spend.run(None, pol, led, day(10), None, False, sources=[router(fake)]) == []
    row = led.get("bill:openrouter:mandately-agents:2026-11-01")
    assert (row.kind, row.state, row.cost, row.opened, row.data["budget"]) == ("spend", "billed", 30.0, NOV, "agents")
    other = led.get("bill:openrouter:ci:2026-11-01")                 # a key no budget names: kept, counted by none
    assert (other.cost, "budget" in other.data) == (4.25, False)
    assert led.get("spend:agents:2026-11").data["mtd"] == 45.0       # the run's 15 and the key's 30
    fake.keys[0]["usage_monthly"] = 42.0
    spend.run(None, pol, led, day(11), None, False, sources=[router(fake, at=day(11))])
    assert led.get("spend:agents:2026-11").data["mtd"] == 57.0       # the month so far, never 30 + 42
    assert [t.to_state for t in led.transitions("bill:openrouter:mandately-agents:2026-11-01")] == ["billed"]


def test_a_bill_row_closes_at_its_months_end_so_retention_removes_it(pol):
    from mandately.core import retention
    led, fake = SQLiteLedger(), three_keys()
    spend.run(None, pol, led, day(10), None, False, sources=[router(fake)])
    nov = led.get("bill:openrouter:mandately-agents:2026-11-01")
    assert nov.closed is None                                    # its month still runs
    dec = datetime(2026, 12, 2, 9, tzinfo=timezone.utc)
    spend.run(None, pol, led, dec, None, False, sources=[router(fake, at=dec)])
    nov = led.get("bill:openrouter:mandately-agents:2026-11-01")
    assert (nov.state, nov.closed, nov.outcome, nov.cost) == ("closed", datetime(2026, 12, 1, tzinfo=timezone.utc),
                                                              "month ended", 30.0)
    assert led.get("bill:openrouter:mandately-agents:2026-12-01").closed is None
    assert [t.to_state for t in led.transitions(nov.id)] == ["billed", "closed"]
    spend.run(None, pol, led, dec + timedelta(days=1), None, False, sources=[router(fake, at=dec + timedelta(days=1))])
    assert len(list(led.transitions(nov.id))) == 2               # closed once
    kept = dataclasses.replace(pol, retention={"spend": 30})
    gone = {r.row_id for r in retention.due(kept, led, now=datetime(2027, 1, 5, tzinfo=timezone.utc))}
    assert nov.id in gone and "bill:openrouter:mandately-agents:2026-12-01" not in gone


def test_a_seat_row_closes_at_its_months_end_so_retention_removes_it_and_it_is_not_written_again(tmp_path):
    from mandately.core import retention
    pol, led = with_subs(tmp_path), SQLiteLedger()                # no caps: the seats' rows close all the same
    spend.run(None, pol, led, day(10), None, False)
    nov = "seat:claude-ops:2026-11"
    assert led.get(nov).closed is None                            # its month still runs
    dec = datetime(2026, 12, 2, 9, tzinfo=timezone.utc)
    spend.run(None, pol, led, dec, None, False)
    row = led.get(nov)
    assert (row.state, row.closed, row.outcome, row.cost) == ("closed", datetime(2026, 12, 1, tzinfo=timezone.utc),
                                                              "month ended", 100.0)
    assert led.get("seat:claude-ops:2026-12").closed is None
    assert [t.to_state for t in led.transitions(nov)] == ["seat", "closed"]
    spend.run(None, pol, led, dec + timedelta(days=1), None, False)
    assert len(list(led.transitions(nov))) == 2                   # closed once
    kept = dataclasses.replace(pol, retention={"spend": 30})
    jan = datetime(2027, 1, 5, tzinfo=timezone.utc)
    gone = {r.row_id for r in retention.due(kept, led, now=jan)}
    assert nov in gone and "seat:claude-ops:2026-12" not in gone
    retention.apply(kept, led, now=jan)
    spend.run(None, kept, led, jan + timedelta(days=1), None, False)
    assert led.get(nov) is None and led.get("seat:claude-ops:2026-10") is None    # `since` reaches back, not rewritten
    assert led.get("seat:claude-ops:2027-01") is not None


def test_a_failed_read_changes_no_row_and_says_so(pol):
    led, fake = SQLiteLedger(), three_keys()
    spend.run(None, pol, led, day(10), None, False, sources=[router(fake)])
    fake.fail = True
    failed = spend.run(None, pol, led, day(11), None, False, sources=[router(fake, at=day(11))])
    assert failed and failed[0].startswith("spend openrouter: the bills were not read: GET openrouter.ai/api/v1/keys")
    assert led.get("bill:openrouter:mandately-agents:2026-11-01").cost == 30.0
    assert led.get("spend:agents:2026-11").data["mtd"] == 30.0


def test_a_key_with_no_bill_and_another_currency_are_named_and_left_out(pol):
    led, fake = SQLiteLedger(), three_keys()
    failed = spend.run(None, pol, led, day(10), None, False,
                       sources=[router(fake, budgets={"agents": "renamed", "nope": "ci"})])
    assert failed == ["spend openrouter: no bill for renamed, the key `budgets` names for agents: check its name"]

    class Euros:
        name, budgets = "euros", {"agents": "k"}

        def usage(self, since, until):
            return [Bill("k", since, until, 9.0, "EUR")]
    failed = spend.run(None, pol, SQLiteLedger(), day(10), None, False, sources=[Euros()])
    assert failed == ["spend euros: k bills in EUR, and prices.yml counts in USD, so its bill is left out of agents"]


@pytest.mark.parametrize("capped", [True, False])
def test_a_budget_the_caps_lack_is_a_reading_not_a_failure(pol, tmp_path, capped):
    """STK-3858: a connection naming a budget prices.yml `caps` lacks (an Azure subscription billed in EUR, no cap)
    writes its bills, counted by no budget, and says nothing failed, on a pass with caps and on one without."""
    if not capped:
        d = tmp_path / "bare"
        shutil.copytree(PACKS / "default", d)
        pol = policy.load(d)
        assert pol.caps == {}

    class Azure:
        name, budgets, limits = "azure", {"azure": "sub-1", "cloud": "sub-2"}, False

        def usage(self, since, until):
            return [Bill("sub-1", since, until, 12.5, "EUR"), Bill("sub-2", since, until, 3.0, "USD")]
    led = SQLiteLedger()
    assert spend.run(None, pol, led, day(10), None, True, sources=[Azure()]) == []
    rows = {k: led.get(f"bill:azure:{k}:2026-11-01") for k in ("sub-1", "sub-2")}
    assert {k: (r.cost, r.data["currency"]) for k, r in rows.items()} == {"sub-1": (12.5, "EUR"), "sub-2": (3.0, "USD")}
    assert all("budget" not in r.data for r in rows.values())
    assert led.get("spend:azure:2026-11") is None and led.get("spend:cloud:2026-11") is None


def test_a_cap_lowers_the_limit_of_the_key_its_budget_names(pol):
    led, fake = SQLiteLedger(), three_keys(250.0, "daily")
    assert spend.run(None, pol, led, day(10), None, True, sources=[router(fake, writes=True)]) == []
    [(path, body)] = fake.patches()
    assert path == f"/api/v1/keys/{fake.keys[0]['hash']}" and body == {"limit": 100, "limit_reset": "monthly"}
    assert (fake.keys[0]["limit"], fake.keys[0]["limit_reset"]) == (100, "monthly")
    row = led.get("bill:openrouter:mandately-agents:2026-11-01")
    assert (row.data["limit"], row.data["reset"]) == (100.0, "monthly")
    [t] = [t for t in led.transitions() if t.event.endswith("#limit@2026-11-10")]
    assert t.reason == ("Set the openrouter key mandately-agents's limit to USD 100.00 a month, the agents budget's cap. "
                        "It was USD 250.00.") and t.rule.startswith("prices.yml: caps.agents")
    spend.run(None, pol, led, day(11), None, True, sources=[router(fake, writes=True, at=day(11))])
    assert len(fake.patches()) == 1                                   # the limit holds: nothing to lower again


def test_a_key_with_no_limit_gets_the_cap_and_a_lower_limit_a_person_set_stays(pol):
    fake = three_keys()
    spend.run(None, pol, SQLiteLedger(), day(10), None, True, sources=[router(fake, writes=True)])
    assert fake.keys[0]["limit"] == 100
    lower = three_keys(40.0, "monthly")
    spend.run(None, pol, SQLiteLedger(), day(10), None, True, sources=[router(lower, writes=True)])
    assert lower.patches() == [] and lower.keys[0]["limit"] == 40.0


def test_with_writes_off_no_limit_is_set_and_the_bills_are_still_read(pol):
    for writes_on_board, writes_on_spend in ((False, True), (True, False)):
        led, fake = SQLiteLedger(), three_keys()
        failed = spend.run(None, pol, led, day(10), None, writes_on_board,
                           sources=[router(fake, writes=writes_on_spend)])
        assert failed == [] and fake.patches() == [] and fake.keys[0]["limit"] is None
        assert led.get("bill:openrouter:mandately-agents:2026-11-01").cost == 30.0
    with pytest.raises(WritesOff, match="under `spend`"):
        router(three_keys()).set_limit("mandately-agents", 100)


def test_a_limit_the_provider_refused_is_named_and_tried_on_the_next_days_pass(pol):
    led, fake = SQLiteLedger(), three_keys()
    spend.run(None, pol, led, day(10), None, False, sources=[router(fake)])

    class Refusing(openrouter.OpenRouterSpend):
        def set_limit(self, key, amount):
            raise RuntimeError("PATCH openrouter.ai/api/v1/keys/x: HTTP 403 made-up")
    src = Refusing(budgets={"agents": "mandately-agents"}, writes=True, transport=fake, clock=lambda: day(11),
                   env={"OPENROUTER_PROVISIONING_KEY": PROVISIONING})
    assert spend.run(None, pol, led, day(11), None, True, sources=[src]) == [
        "spend openrouter: the limit of mandately-agents was not set: PATCH openrouter.ai/api/v1/keys/x: HTTP 403 made-up"]
    spend.run(None, pol, led, day(12), None, True, sources=[router(fake, writes=True, at=day(12))])
    assert fake.keys[0]["limit"] == 100


def test_the_spend_sources_page_lists_exactly_each_connections_settings_and_its_token():
    from mandately.adapters import (anthropic, aws_costs, azure_costs, azure_openai, gcp_costs, github_actions,
                                    github_ci, hetzner_costs, litellm, openai, portkey, postgres_costs)
    text = (Path(__file__).resolve().parents[1] / "docs" / "integrations" / "spend-sources.md").read_text()
    part, tokens = text.split("\n## Tokens\n", 1)
    for title, mod, kind, names in (
            ("OpenRouter", openrouter, "openrouter", ("OPENROUTER_PROVISIONING_KEY", "OPENROUTER_API_URL")),
            ("GitHub Actions", github_actions, "github_actions", ("GITHUB_TOKEN", "GH_TOKEN", "GITHUB_API_URL")),
            ("AWS", aws_costs, "aws_costs", ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_SESSION_TOKEN")),
            ("Hetzner", hetzner_costs, "hetzner_costs", ("HCLOUD_TOKEN",)),
            ("Portkey", portkey, "portkey", ("PORTKEY_ADMIN_KEY", "PORTKEY_API_URL")),
            ("LiteLLM", litellm, "litellm", ("LITELLM_ADMIN_KEY", "LITELLM_API_URL")),
            ("Azure OpenAI", azure_openai, "azure_openai",
             ("AZURE_TENANT_ID", "AZURE_CLIENT_ID", "AZURE_CLIENT_SECRET")),
            ("Azure", azure_costs, "azure_costs", ("AZURE_TENANT_ID", "AZURE_CLIENT_ID", "AZURE_CLIENT_SECRET")),
            ("Anthropic", anthropic, "anthropic", ("ANTHROPIC_ADMIN_KEY",)),
            ("OpenAI", openai, "openai", ("OPENAI_ADMIN_KEY",)),
            ("Google Cloud", gcp_costs, "gcp_costs", ("GCP_BILLING_CREDENTIALS",)),
            ("Your database's costs", postgres_costs, "postgres_costs", ("DATABASE_URL",)),
            ("CI jobs", github_ci, "github_ci", ("GITHUB_TOKEN", "GH_TOKEN", "GITHUB_API_URL",
                                                 "MANDATELY_GITHUB_APP_ID"))):
        section = part.split(f"\n### {title}\n", 1)[1].split("\n### ", 1)[0]
        rows = re.findall(r"^\| `([a-z_]+)` \|", section, re.M)
        assert set(rows) == {"kind", *mod.SETTINGS}, (title, set(rows) ^ {"kind", *mod.SETTINGS})
        assert f"| `kind` | `{kind}` |" in section and f"kind: {kind}" in section, title
        assert all(f"`{n}`" in tokens for n in names), title
