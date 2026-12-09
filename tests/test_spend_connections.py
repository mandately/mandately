"""The spend connections are read (STK-3051): connections.yml's `spend` section, one source or a list of them, is
checked with the other sections, and the watch passes its sources to the day's spend reading, so a key's bill becomes
a `spend` row and the budget's cap its limit. Against OpenRouter's routes in memory: no test touches the network."""
from __future__ import annotations

import sys
import types
from pathlib import Path

import pytest

from mandately.adapters import http, openrouter
from mandately.adapters.base import Bill
from mandately.cli import local
from mandately.core import watch
from mandately.core.ledger import SQLiteLedger

from test_incidents import Board
from test_spend import NOV, PROVISIONING, day, on_board, pol, three_keys  # noqa: F401 - pol is a fixture

BOARD = "board:\n  kind: multica\n  workspace: wexby\n  writes: true\n"
SPEND = "spend:\n  kind: openrouter\n  budgets: {agents: mandately-agents}\n  writes: true\n"


def connections(d: Path, text: str) -> dict:
    (d / local.CONNECTIONS).write_text(text)
    return local.load_connections(d)


@pytest.fixture
def router(monkeypatch):
    """OpenRouter in memory, reached by the connection connections.yml builds: its transport and its key."""
    fake = three_keys(250.0, "daily")
    monkeypatch.setattr(http, "urllib_transport", fake)
    monkeypatch.setenv("OPENROUTER_PROVISIONING_KEY", PROVISIONING)
    monkeypatch.delenv("OPENROUTER_API_URL", raising=False)
    return fake


def sources(conns: dict, at=None) -> list:
    out = local.connect_spend(conns)
    for s in out:
        s.clock = lambda: at or day(10)      # OpenRouter knows this month so far: the test's month, not today's
    return out


def test_a_spend_section_gives_the_watchs_daily_pass_bills_and_pushes_the_cap(pol, router, tmp_path):  # noqa: F811
    conns = connections(tmp_path, BOARD + SPEND)
    [source] = sources(conns)
    assert isinstance(source, openrouter.OpenRouterSpend) and source.budgets == {"agents": "mandately-agents"}
    board, led = Board(), SQLiteLedger()
    on_board(board, "WX-7")
    board.clock = day(10)
    res = watch.run_once(pol, led, board, start=NOV, now=day(10), spending=[source])
    assert res.unfiled == []
    row = led.get("bill:openrouter:mandately-agents:2026-11-01")
    assert (row.kind, row.state, row.cost, row.data["budget"]) == ("spend", "billed", 30.0, "agents")
    assert led.get("spend:agents:2026-11").data["mtd"] == 30.0
    [(path, body)] = router.patches()                                  # the cap, pushed back as the key's limit
    assert path == f"/api/v1/keys/{router.keys[0]['hash']}" and body == {"limit": 100, "limit_reset": "monthly"}
    assert led.get(row.id).data["limit"] == 100.0
    calls = len(router.calls)
    board.clock = day(10, 15)
    watch.run_once(pol, led, board, now=day(10, 15), spending=sources(conns))
    assert len(router.calls) == calls                                  # the day's second pass reads nothing again


def test_with_writes_off_the_bills_are_read_and_no_limit_is_set(pol, router, tmp_path):  # noqa: F811
    conns = connections(tmp_path, BOARD.replace("true", "false") + SPEND)
    board, led = Board(writes=False), SQLiteLedger()
    board.clock = day(10)
    watch.run_once(pol, led, board, start=NOV, now=day(10), spending=sources(conns))
    assert led.get("bill:openrouter:mandately-agents:2026-11-01").cost == 30.0
    assert router.patches() == []


def test_without_a_spend_section_there_is_no_source(tmp_path):
    assert local.connect_spend(connections(tmp_path, BOARD)) == []


@pytest.fixture
def bills(monkeypatch):
    """A second spend source, under a real module name, for the list form."""
    class Bills:
        name = "bills"

        def __init__(self, budgets=None):
            self.budgets = budgets or {}

        def usage(self, since, until):
            return [Bill("ci", since, until, 4.0, "USD")]
    mod = types.ModuleType("mandately.adapters.bills")
    mod.ADAPTER, mod.Bills = "Bills", Bills
    monkeypatch.setitem(sys.modules, "mandately.adapters.bills", mod)
    return Bills


def test_a_list_of_sources_is_read_in_its_order(pol, router, bills, tmp_path):  # noqa: F811
    conns = connections(tmp_path, BOARD + "spend:\n  - kind: openrouter\n    budgets: {agents: mandately-agents}\n"
                                          "  - kind: bills\n    budgets: {haiku: ci}\n")
    found = sources(conns)
    assert [s.name for s in found] == ["openrouter", "bills"]
    board, led = Board(), SQLiteLedger()
    board.clock = day(10)
    watch.run_once(pol, led, board, start=NOV, now=day(10), spending=found)
    assert led.get("spend:agents:2026-11").data["mtd"] == 30.0
    assert led.get("spend:haiku:2026-11").data["mtd"] == 4.0


@pytest.mark.parametrize("text, said", [
    ("spend: {budgets: {agents: k}}\n", "`spend.kind` names the spend source"),
    ("spend: openrouter\n", "`spend.kind` names the spend source"),
    ("spend:\n  - kind: openrouter\n  - writes: true\n", r"`spend\[1\].kind` names the spend source"),
    ("spend:\n  - openrouter\n", r"`spend\[0\].kind` names the spend source"),
    ("spend: []\n", "`spend` lists no source"),
    ("spend:\n  - kind: openrouter\n  - kind: openrouter\n", "`spend` names openrouter twice"),
])
def test_a_broken_spend_section_is_refused_by_file_and_key(tmp_path, text, said):
    with pytest.raises(local.CliError, match=f"^connections.yml: {said}"):
        connections(tmp_path, BOARD + text)


@pytest.mark.parametrize("text, said", [
    ("spend: {kind: gitlab}\n", "`spend.kind` is gitlab, which this version of Mandately does not connect to"),
    ("spend: {kind: openrouter, token: sk-or-v1-x}\n", "`spend.token` is not a setting of the openrouter connection"),
    ("spend:\n  - kind: openrouter\n    budget: {agents: k}\n",
     r"`spend\[0\].budget` is not a setting of the openrouter connection"),
    ("spend: {kind: noread}\n", "`spend.kind` is noread, which reads no bills"),
])
def test_an_entry_the_connection_cannot_take_is_refused_when_the_watch_connects(tmp_path, router, monkeypatch, text,
                                                                                said):
    mod = types.ModuleType("mandately.adapters.noread")
    mod.ADAPTER, mod.NoRead = "NoRead", type("NoRead", (), {"name": "noread"})
    monkeypatch.setitem(sys.modules, "mandately.adapters.noread", mod)
    conns = connections(tmp_path, BOARD + text)
    with pytest.raises(local.CliError, match=f"^connections.yml: {said}"):
        local.connect_spend(conns)


def test_a_missing_key_stops_the_connection_and_names_the_variable(tmp_path, monkeypatch):
    monkeypatch.delenv("OPENROUTER_PROVISIONING_KEY", raising=False)
    conns = connections(tmp_path, BOARD + SPEND)
    with pytest.raises(local.CliError, match="Set OPENROUTER_PROVISIONING_KEY"):
        local.connect_spend(conns)
