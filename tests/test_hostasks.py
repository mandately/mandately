"""The host-session ask (STK-3042 B49): host-session work that released work waits on, and that no session has taken,
asks the owner at once, once, for a session, as lifecycle.yml `hosts.ask: blocking` says. A session's take ends the
ask. Through `watch.run_once` on test_intake.py's board in memory, on the default pack with a `hosts` block written
here: WX-1 is a released request, WX-2 its host-session sub-issue."""
from __future__ import annotations

from datetime import timedelta
from pathlib import Path

import pytest

from conftest import format_4

from mandately.core import policy, watch
from mandately.core.reactions import hostasks
from mandately.core.events import Actor
from mandately.core.ledger import SQLiteLedger
from test_intake import ANN, T0, Board, ev, filed, mins
from test_intake import rules as intake_rules

DEV = Actor("dev@wexby.example", "Dev", "person")
HOST_MD = {"host_session": "true"}
HOSTS = ("hosts:\n  metadata: {host_session: [\"true\"]}\n"
         "  note: '(?i)^\\s*(/note\\s+)?taken by a host session'\n")


def pol_with(tmp_path: Path, ask: str | None = "blocking") -> policy.PolicySet:
    intake_rules(tmp_path, "default")
    d = tmp_path / ".mandately-default"
    (d / "lifecycle.yml").write_text(format_4((d / "lifecycle.yml").read_text() + HOSTS
                                     + (f"  ask: {ask}\n" if ask is not None else "")))
    return policy.load(d)


def lineage(**host) -> list:
    """WX-1, a released request, and WX-2, host-session work under it."""
    md = {**HOST_MD, **host.pop("metadata", {})}
    return [filed("WX-1", 0, "a1", "Ready to release (impact C)"),
            ev("issue.comment", 1, "WX-1", "a2", text="release"),
            filed("WX-2", 2, "a3", "Ready to release (impact C)", parent="WX-1", metadata=md, **host)]


def a_pass(pol, led, board, n: float, first: bool = False) -> watch.PassResult:
    return watch.run_once(pol, led, board, start=T0 - timedelta(minutes=5) if first else None,
                          now=mins(n))


def asks_on(board, ref: str) -> list[tuple[str, list[str]]]:
    return [(text, list(who)) for r, text, who in board.posted if r == ref and text.startswith("ASK (go)")]


def test_host_work_released_work_waits_on_asks_the_owner_at_once_and_once_and_a_take_ends_it(tmp_path):
    pol, board, led = pol_with(tmp_path), Board(lineage()), SQLiteLedger()
    a_pass(pol, led, board, 3, first=True)
    ((text, who),) = asks_on(board, "WX-2")
    assert text.startswith("ASK (go): WX-2 is host-session work that WX-1 waits on, and no session has taken it.\n")
    assert who == [ANN]
    assert [t.rule for t in led.transitions("board:WX-2") if t.rule == hostasks.RULE] == [hostasks.RULE]
    a_pass(pol, led, board, 4)
    assert len(asks_on(board, "WX-2")) == 1                 # once
    board.held.append(ev("issue.comment", 5, "WX-2", "a4", DEV, text="/note Taken by a host session (Dev)",
                         parent="WX-1", metadata=HOST_MD))
    a_pass(pol, led, board, 6)
    assert [a.state for a in led.rows(kind="ask")] == ["moved"]


@pytest.mark.parametrize("events", [
    [filed("WX-1", 0, "a1", "Ready to release (impact C)"),                       # its request is not released
     filed("WX-2", 2, "a3", "Ready to release (impact C)", parent="WX-1", metadata=HOST_MD)],
    lineage(metadata={"after": "WX-9"}) + [filed("WX-9", 0, "a9")],              # it waits on open work
    lineage(assignee=DEV.id, assignee_type="member"),                             # a person holds it
    lineage(metadata={"parked": "until the review"}),                             # parked
])
def test_host_work_nothing_waits_on_yet_asks_nothing(tmp_path, events):
    pol, board, led = pol_with(tmp_path), Board(events), SQLiteLedger()
    a_pass(pol, led, board, 3, first=True)
    assert asks_on(board, "WX-2") == []


def test_without_the_rule_nothing_is_asked(tmp_path):
    pol, board, led = pol_with(tmp_path, ask=None), Board(lineage()), SQLiteLedger()
    a_pass(pol, led, board, 3, first=True)
    assert asks_on(board, "WX-2") == [] and not any(r.key == "hosts.ask" for r in pol.reactions)


def test_a_mistake_in_the_rule_names_its_key(tmp_path):
    with pytest.raises(policy.PolicyError, match="lifecycle.yml: hosts.ask is `blocking`, or leave it out"):
        pol_with(tmp_path, ask="always")
