"""Reports > Spend (ui/src/screens/spend/, cli/spend_page.py): its tests, its place in the menu and its rows of the headless
check (cli/page.py)."""
from __future__ import annotations

import threading
from datetime import timedelta

import pytest

from mandately.cli import admin
from mandately.core import health, policy, spend
from mandately.core.ledger import SQLiteLedger
from stack_page import SCHEMES, WIDTHS, _Frames, _listed, _shots, _team_rules, pinned
from test_signin import ENV, current, multica, sign_in  # noqa: F401 - fixtures

PLACES = {"area:spend": ("Reports", "Spend", 20)}
FRAMED = {"area:spend": ("Reports", _listed("Reports"))}
FRAMED_AT = {"area:spend": 220}


@pytest.fixture
def spend_srv(request, tmp_path, monkeypatch, multica):  # noqa: F811
    """The stack's page over the spend `make_spend` leaves for the scenario `request.param`, signed in as Ann."""
    from test_reads import PINNED, SPEND_CONNECTIONS, SPEND_PRICES, make_spend
    name = getattr(request, "param", "Warned")
    work = _team_rules(tmp_path, monkeypatch, {"connections.yml": SPEND_CONNECTIONS, "prices.yml": SPEND_PRICES})
    state = tmp_path / "state"
    state.mkdir()
    led = SQLiteLedger(state / "ledger.db")
    try:
        _, last = make_spend(work, led, name, PINNED)
    finally:
        led.db.close()
    srv = admin.serve_team(work, state / "ui-rules", "127.0.0.1:0", {**ENV, "MULTICA_SERVER_URL": multica.url},
                           announce=lambda _: None, ledger=lambda: SQLiteLedger(state / "ledger.db"))
    srv.ledger, srv.rules, srv.name, srv.token = state / "ledger.db", work / ".mandately", name, "tok-ann"
    pinned(srv, last)                                   # month to date at the replay's clock, never across a month's end
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv
    srv.shutdown()
    srv.server_close()


SPEND_SEEN = {  # each scenario's agents budget: its state's words, the line under its meter
    "Warned": ("warned", "412 USD spent this month · on pace for "),
    "Past its cap": ("past its cap", "512 USD spent this month · on pace for "),
}


@pytest.mark.parametrize("spend_srv", list(SPEND_SEEN), indirect=True)
def test_spend_equals_the_days_reading_mand_health_and_each_bill_and_seat_on_the_ledger(spend_srv):
    """Section 2's rows 2.99 and 2.106 (STK-4503): each budget is core.spend's reading of the month as the watch left it
    (month to date, pace, cap, its state, the tasks over their cap), the budgets first as past their cap are the ones
    `mand health` names (`over_cap`), each key's bill is its rows summed in its own currency with the budget that counts
    it, and each seat is its row's list price beside what is billed; every row names its rule with its file."""
    status, _, data = current(spend_srv, "/api/spend", headers=sign_in(spend_srv, "tok-ann")[0])
    assert status == 200, data
    pol, now = policy.load(spend_srv.rules), spend_srv.keeper.clock()
    led = SQLiteLedger(spend_srv.ledger)
    try:
        rows = {r.data["budget"]: r for r in spend.current(pol, led, now)}
        found = [f for f in health.check(pol, led, now, now - timedelta(days=7)) if f.kind == "over_cap"]
        first, end = spend.month_of(now)
        bills = {}
        for r in led.rows(kind="spend"):
            if r.id.startswith("bill:") and first <= r.opened < end:
                b = bills.setdefault(f"{r.data['source']}:{r.data['key']}", [0.0, r.data["currency"], r.data.get("budget")])
                b[0] += r.cost
        seats = {r.data["seat"]: r for r in led.rows(kind="spend") if r.id.startswith("seat:")
                 and r.data["month"] == data["month"]}
    finally:
        led.db.close()
    by = {b["name"]: b for b in data["budgets"]}
    assert rows and set(rows) <= set(by) and list(by) == list(pol.caps)
    for name, r in rows.items():
        b = by[name]
        assert (b["mtd"], b["pace"], b["cap"], b["read_state"]) == (r.data.get("mtd"), r.data.get("pace"),
                                                                    r.data.get("cap"), r.state), name
        assert b["state"] in (r.state, "no_source") and b["line"] == spend.reading(r)
        assert [t["issue"] for t in data["tasks_over"] if t["budget"] == name] == \
            [t["issue"] for t in r.data.get("tasks_over") or []]
    over = [b["budget"] for f in found for b in f.data["budgets"]]
    assert [b["name"] for b in data["budgets"] if b["over_cap"]] == over == \
        (["agents"] if spend_srv.name == "Past its cap" else [])
    assert {f"{b['source']}:{b['key']}": [b["cost"], b["currency"], b["budget"]] for b in data["bills"]} == bills
    assert bills == {"openrouter:key-agents": [400.0 if spend_srv.name == "Past its cap" else 300.0, "USD", "agents"]}
    assert {s["name"]: (s["list"], s["billed"], s["covered_by"]) for s in data["seats"]} == \
        {k: (r.data["list"], r.data["billed"], r.data["covered_by"]) for k, r in seats.items()}
    rules = [*(b["rule"] for b in data["bills"]), *(s["rule"] for s in data["seats"]), data["rules"]["over_cap"],
             *(r for b in data["budgets"] for r in (b["rule"], b["state_rule"], b["ask_rule"]))]
    assert all(r["file"] and r["key"] for r in rules), rules


@pytest.mark.parametrize("spend_srv", list(SPEND_SEEN), indirect=True)
def test_spend_draws_each_budget_in_each_board_scenario_at_400_and_1280_px_light_and_dark(spend_srv, browser, tmp_path):
    """Each scenario of AppSpend framed at both widths and schemes: a meter per budget with its state and its line, the
    budget past its cap first with the ask that went to the owner by name, the budget with no source, the GitHub Actions
    bill not used by the rules, the task over its cap, the runs with no cost and the seat; every budget naming its rule
    and where its cap comes from; its "as of", no console error and no sideways scroll."""
    status, _, data = current(spend_srv, "/api/spend", headers=sign_in(spend_srv, "tok-ann")[0])
    assert status == 200 and data["budgets"][0]["ask"]["who"] == ["Ann Smith"], data
    into = _shots(tmp_path)
    wrong = {}
    for width in WIDTHS:
        for scheme in SCHEMES:
            frames = _Frames(spend_srv, browser, width, scheme, into)
            try:
                frames.show("area:spend")
                main = frames.page.locator("[data-main]")
                state, line = SPEND_SEEN[spend_srv.name]
                agents = main.locator("[data-budget=agents]")
                assert agents.locator("[data-budget-state]").inner_text() == state
                assert agents.locator("[data-said]").inner_text().startswith(line)
                assert agents.locator("[data-meter]").count() == 1
                assert agents.locator("[data-rule='prices.yml caps.agents']").count() == 1
                assert agents.locator("[data-from='caps.agents.month']").inner_text() == \
                    "cap: team · prices.yml · caps.agents.month"
                past = main.locator("[data-past-cap=agents]")
                if spend_srv.name == "Past its cap":
                    assert past.locator(".banner-h").inner_text() == "agents is past its cap: 512 USD of 500 USD."
                    assert past.locator(".hint").inner_text().startswith("One ask went to Ann Smith on WX-")
                else:
                    assert past.count() == 0
                    assert agents.locator("[data-ask]").inner_text().startswith("One ask went to Ann Smith on WX-")
                assert main.locator("[data-budget=ci] [data-budget-state]").inner_text() == "no source"
                assert main.locator("[data-source=github_actions]").inner_text().startswith(
                    "GitHub Actions bill: not used by your rules")
                assert main.locator("[data-task=WX-56]").inner_text().startswith("WX-56: 14.2 USD of its 10 USD cap")
                assert main.locator("[data-unpriced]").inner_text() == \
                    "2 runs on a model prices.yml does not list: WX-58, WX-60."
                assert main.locator("[data-seat=claude-team]").inner_text().startswith(
                    "claude-team: 150 USD at list price, 0 USD billed, covered by startup credits this month.")
                assert main.locator("[data-seat=claude-team] [data-rule='prices.yml subscriptions.claude-team']").count() == 1
                bill = "400" if spend_srv.name == "Past its cap" else "300"
                assert main.locator("[data-bill='openrouter:key-agents']").inner_text().startswith(
                    f"key-agents (openrouter): {bill} USD this month, counted by agents.")
                if spend_srv.name == "Past its cap":
                    assert past.locator("[data-rule='core/health.py over_cap']").count() == 1
                assert main.locator("[data-as-of]").count() >= 1
                frames.save("area-spend")
                found = frames.check("area:spend")
                if found:
                    wrong[f"{width}-{scheme}"] = found
            finally:
                frames.page.close()
    assert wrong == {}, wrong
