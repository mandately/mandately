"""STK-5344: what is about a person's work goes to that person, where people.yml `ask_to` names `filer`, by the rule
core.asks `to` gives its asks: the root's filer (or who released it, when an agent filed it), when they hold the right
the reply needs (and `asks`, where people.yml lists it); else the owner, as before. The owner, 9 December 2026: what a
person filed or released is theirs. Five paths did not go through `to`, each read on the team's ledger that day, where a
second person who may release filed work:

1. a host session's ask, and the Inbox's host rows (STK-5290, the ask for host work under that person's STK-5168, went
   to the owner, and its filer could not answer it);
2. the Inbox's Release rows (STK-5293 was listed to both its filer and the owner, its release ask to one);
3. a request an agent filed and no person has released yet (STK-5293, filed by the Conductor from STK-5214 and
   STK-5216, both that person's, had no filer);
4. a step the agent names no person for (8 of the 9 steps on that person's work in 14 days went to the owner);
5. a step handed to another person on the board (STK-5292's `step_person` set to its filer stayed on the owner's
   Inbox).

Each with a filer who holds the right, one who does not, and rules with no `filer` in `ask_to` (no change). Through
`watch.run_once` on test_intake.py's board in memory (1 to 3), the `step` tool on test_mcp.py's board (4) and the
board's connection on test_steps.py's routes (5)."""
from __future__ import annotations

from datetime import timedelta

import pytest

from conftest import format_4

from mandately.core import asks, engine, intake, needs_you, policy, steps, watch
from mandately.core.events import Actor, Event
from mandately.core.ledger import SQLiteLedger
from mandately.core.reactions import hostasks
from test_intake import AGENT, ANN, BO, T0, Board, ev, filed, mins
from test_intake import rules as intake_rules
from test_mcp import ANN as M_ANN, DEV as M_DEV, RUN, call, family, mcp, text, tools
from test_mcp import filed as filed_on
from test_mcp import rules as mcp_rules
from test_steps import SINCE, UNANSWERED, UNTIL, board, unassigned_routes
from test_steps import rules as step_rules

CY = "cy@wexby.example"                 # holds `release` and no other right
FILER = f'ask_to: {{"*": [filer, {ANN}]}}\n'
HOST_MD = {"host_session": "true"}
HOSTS = ("hosts:\n  metadata: {host_session: [\"true\"]}\n"
         "  note: '(?i)^\\s*(/note\\s+)?taken by a host session'\n  ask: blocking\n  dismiss: true\n")


def rules(tmp_path, ask_to: str = FILER, roles: str = "") -> policy.PolicySet:
    """The default pack with a `hosts` block: Ann owns; Bo holds `release`, `go` and `ship`; Cy only `release`."""
    intake_rules(tmp_path, "default")
    d = tmp_path / ".mandately-default"
    (d / "lifecycle.yml").write_text(format_4((d / "lifecycle.yml").read_text() + HOSTS))
    (d / "people.yml").write_text(f"owner: [{ANN}]\nroles:\n  release: [{BO}, {CY}]\n  go: [{BO}]\n  ship: [{BO}]\n"
                                  f"{roles}{ask_to}agents: [agent-claude]\n")
    return policy.load(d)


def a_pass(pol, led, board_, n: float, first: bool = False) -> watch.PassResult:
    return watch.run_once(pol, led, board_, start=T0 - timedelta(minutes=5) if first else None, now=mins(n))


# --- 1. a host session's ask -----------------------------------------------------------------------------------------
def host_work(filer: str) -> list[Event]:
    """WX-1, which `filer` filed and Ann released, and WX-2, host-session work under it (STK-5168 and STK-5218)."""
    return [filed("WX-1", 0, "a1", "Ready to release (impact C)", creator=filer),
            ev("issue.comment", 1, "WX-1", "a2", Actor(ANN, "Ann"), text="release"),
            filed("WX-2", 2, "a3", "Ready to release (impact C)", parent="WX-1", metadata=HOST_MD, creator=AGENT.id)]


def host_asks(board_) -> list[list[str]]:
    return [list(who) for r, text_, who in board_.posted if r == "WX-2" and text_.startswith("ASK (go)")]


def test_a_host_ask_goes_to_the_works_filer_who_holds_go_and_their_go_answers_it(tmp_path):
    pol, board_, led = rules(tmp_path), Board(host_work(BO)), SQLiteLedger()
    assert asks.host_person(pol, "WX-2", led) is None           # the ledger does not say yet
    a_pass(pol, led, board_, 3, first=True)
    assert host_asks(board_) == [[BO]]
    (ask,) = led.rows(kind="ask")
    assert (ask.data["needs"], ask.data["who"], ask.data["to"]) == ("go", [BO], BO)
    assert asks.host_person(pol, "WX-2", led) == BO
    # the Inbox lists the host work to Bo, and no longer to the owner
    assert [n["issue"] for n in needs_you.hosts(pol, led, BO)] == ["WX-2"] and needs_you.hosts(pol, led, ANN) == []
    did = [t.reason for t in led.transitions("board:WX-2") if t.rule == hostasks.RULE]
    assert did and did[0].startswith(f"Asked {BO} for a host session: WX-1 waits on it.")
    board_.held.append(ev("issue.comment", 4, "WX-2", "a4", text="go", parent="WX-1", metadata=HOST_MD))
    a_pass(pol, led, board_, 5)
    (ask,) = led.rows(kind="ask")
    assert (ask.state, ask.data["word"], ask.data["by"]) == ("answered", "go", BO)


def test_any_other_reply_of_the_works_person_dismisses_their_host_ask(tmp_path):
    pol, board_, led = rules(tmp_path), Board(host_work(BO)), SQLiteLedger()
    a_pass(pol, led, board_, 3, first=True)
    board_.held.append(ev("issue.comment", 4, "WX-2", "a4", text="Not this week, thanks.", parent="WX-1",
                          metadata=HOST_MD))
    a_pass(pol, led, board_, 5)
    (ask,) = led.rows(kind="ask")
    assert (ask.state, ask.outcome, ask.data["by"]) == ("answered", "dismissed", BO)


@pytest.mark.parametrize("filer, ask_to", [
    (CY, FILER),                # Cy filed it and cannot say `go`
    (ANN, FILER),               # the owner filed it
    (BO, ""),                   # no `filer` in ask_to: as before
])
def test_a_host_ask_the_works_person_cannot_answer_goes_to_the_owner_as_before(tmp_path, filer, ask_to):
    pol, board_, led = rules(tmp_path, ask_to), Board(host_work(filer)), SQLiteLedger()
    a_pass(pol, led, board_, 3, first=True)
    assert host_asks(board_) == [[ANN]]
    (ask,) = led.rows(kind="ask")
    assert (ask.data["needs"], ask.data["who"]) == ("owner", [ANN])
    assert [n["issue"] for n in needs_you.hosts(pol, led, ANN)] == ["WX-2"] and needs_you.hosts(pol, led, BO) == []


# --- 2. the Inbox's Release rows, and 3. an agent's follow-up ------------------------------------------------------------
def requests() -> list[Event]:
    """WX-5 and WX-6, which Bo filed, and WX-3, the agent's item under WX-5; WX-7, which Cy filed; WX-9, the agent's
    follow-up of WX-5 and WX-3 (STK-5293 of STK-5214 and the Conductor's STK-5216 under it); WX-8, its follow-up of
    Bo's and Cy's; WX-4, its follow-up of nothing; WX-2, its follow-up of WX-9 (cites are not followed twice)."""
    return [filed("WX-5", 0, "a1", "Ready to release (impact C)", creator=BO),
            filed("WX-3", 0.2, "a0", "Ready to release (impact C)", creator=AGENT.id, parent="WX-5"),
            filed("WX-6", 0.5, "a2", "Ready to release (impact C)", creator=BO),
            filed("WX-7", 1, "a3", "Ready to release (impact C)", creator=CY),
            filed("WX-9", 1.5, "a4", "Ready to release (impact C): what WX-5 and WX-3 left", creator=AGENT.id),
            filed("WX-8", 2, "a5", "Ready to release (impact C): what WX-5 and WX-7 left", creator=AGENT.id),
            filed("WX-4", 2.5, "a6", "Ready to release (impact C)", creator=AGENT.id),
            filed("WX-2", 2.7, "a8", "Ready to release (impact C): what WX-9 left", creator=AGENT.id)]


def release_rows(pol, led, person: str) -> list[str]:
    return [r.id.removeprefix("board:") for r in intake.waiting_release(pol, led, person, mins(3))]


def test_an_agents_follow_up_takes_the_one_person_who_filed_all_the_work_it_cites(tmp_path):
    pol, led = rules(tmp_path), SQLiteLedger()
    a_pass(pol, led, Board(requests()), 3, first=True)
    assert led.get("board:WX-9").data["cites"] == ["WX-3", "WX-5"]
    assert asks.filer("WX-9", pol, led) == BO                   # WX-3's filer is its root's, WX-5's: Bo
    assert asks.filer("WX-9", pol, led, cites=False) is None
    assert asks.filer("WX-8", pol, led) is None                 # two filers: as before
    assert asks.filer("WX-4", pol, led) is None                 # it cites nothing
    assert asks.filer("WX-2", pol, led) is None                 # WX-9 has no filer of its own
    assert asks.person_for(pol, "release", [ANN, BO, CY], "WX-9", led) == BO
    assert asks.person_for(pol, "release", [ANN, BO, CY], "WX-8", led) == ANN


def test_a_later_release_by_a_person_still_makes_them_the_filer(tmp_path):
    pol, led = rules(tmp_path), SQLiteLedger()
    board_ = Board(requests() + [ev("issue.comment", 3, "WX-9", "a7", Actor(CY, "Cy"), text="release")])
    a_pass(pol, led, board_, 4, first=True)
    assert asks.filer("WX-9", pol, led) == CY


def test_a_release_row_is_listed_to_the_one_person_its_release_ask_goes_to(tmp_path):
    pol, led = rules(tmp_path), SQLiteLedger()
    a_pass(pol, led, Board(requests()), 3, first=True)
    assert {k: led.get(f"board:{k}").data["route"]["holders"] for k in ("WX-5", "WX-9")} == \
        {"WX-5": [ANN, BO, CY], "WX-9": [ANN, BO, CY]}
    assert release_rows(pol, led, BO) == ["WX-5", "WX-3", "WX-6", "WX-9"]  # filed by Bo, under his, or citing his
    assert release_rows(pol, led, CY) == ["WX-7"]                          # Cy holds `release`: her own
    assert release_rows(pol, led, ANN) == ["WX-8", "WX-4", "WX-2"]         # no one person's: the owner's


def test_a_release_row_whose_filer_lacks_asks_goes_to_the_owner(tmp_path):
    pol, led = rules(tmp_path, roles=f"  asks: [{BO}]\n"), SQLiteLedger()
    a_pass(pol, led, Board(requests()), 3, first=True)
    assert release_rows(pol, led, CY) == [] and "WX-7" in release_rows(pol, led, ANN)


def test_without_filer_in_ask_to_every_holder_still_has_the_release_row(tmp_path):
    pol, led = rules(tmp_path, ""), SQLiteLedger()
    a_pass(pol, led, Board(requests()), 3, first=True)
    every = ["WX-5", "WX-3", "WX-6", "WX-7", "WX-9", "WX-8", "WX-4", "WX-2"]
    assert release_rows(pol, led, ANN) == release_rows(pol, led, BO) == release_rows(pol, led, CY) == every


# --- 4. a step the agent names no person for -----------------------------------------------------------------------
def step_for(pol, filer: str, **more) -> dict:
    """The `step` tool on WX-7 under WX-6, which `filer` filed and Ann released (STK-5292 for STK-5291): the
    metadata of the step it filed."""
    b, fake = family(filer, releaser="u-ann")
    ctx = tools.Context(policy=pol, board=b, env=RUN, repo="wexby/api", branch_issue=None, on=True)
    r = call(mcp.Server(tools.TOOLS, lambda: ctx, tools.INSTRUCTIONS, "0.0.0"), "step",
             {"issue": "WX-7", "do": "Upload the new key.", **more})
    assert not r["isError"], text(r)
    (body,) = filed_on(fake)
    return body["metadata"]


M_FILER = f'ask_to: {{"*": [filer, {M_ANN}]}}\n'


@pytest.mark.parametrize("more, person", [
    (M_FILER, M_DEV),                                       # Dev filed WX-6: his step
    (f"  asks: [{M_ANN}]\n{M_FILER}", M_ANN),               # the team lists `asks`, and Dev lacks it
    (f"ask_to: {{'*': {M_ANN}}}\n", M_ANN),                 # no `filer`: the owner, as before
])
def test_a_step_with_no_person_named_is_the_works_persons(tmp_path, more, person):
    pol = mcp_rules(tmp_path, more)
    assert step_for(pol, "u-dev")["step_person"] == person


def test_a_person_the_agent_names_still_has_the_step(tmp_path):
    pol = mcp_rules(tmp_path, M_FILER)
    assert step_for(pol, "u-dev", person=M_ANN)["step_person"] == M_ANN


# --- 5. a step handed to another person on the board -----------------------------------------------------------------
def test_a_step_handed_on_moves_to_its_new_persons_inbox(tmp_path):
    """STK-5292: filed for the owner, its `step_person` set to its filer later. The board keeps no entry for a metadata
    set, so the step's change in the window with none says it, and the ledger's step names its new person."""
    routes = unassigned_routes(UNANSWERED)
    listed = routes["/api/issues"]({"offset": "0"})["issues"][0]
    listed["metadata"] = {**listed["metadata"], "step_person": "ann@wexby.example"}
    b, _ = board(routes)
    later = SINCE + timedelta(minutes=50)
    (moved,) = b.events(later, UNTIL)
    assert (moved.kind, moved.data["person"], moved.data["step_id"]) == (steps.PERSON, "ann@wexby.example", "WX-7")
    pol, led = step_rules(tmp_path), SQLiteLedger()
    engine.apply(Event("board", "step.opened", SINCE + timedelta(minutes=10), "WX-7", Actor(M_ANN, "Ann"),
                       {**moved.data, "person": M_DEV, "filed_by": M_ANN}, id="multica:s1"), pol, led)
    assert [n["issue"] for n in needs_you.own_steps(pol, led, M_DEV, {})] == ["WX-7"]
    engine.apply(moved, pol, led)
    row = led.get("board:WX-7")
    assert (row.data["person"], row.state, row.closed) == (M_ANN, "opened", None)
    assert needs_you.own_steps(pol, led, M_DEV, {}) == []
    assert [n["issue"] for n in needs_you.own_steps(pol, led, M_ANN, {})] == ["WX-7"]
    assert engine.apply(moved, pol, led) is None                # read again: nothing changes


def test_a_steps_change_with_an_entry_in_the_window_says_nothing_of_its_person():
    b, _ = board(unassigned_routes(UNANSWERED))
    assert [e.kind for e in b.events(SINCE, UNTIL)] == ["step.opened"]
