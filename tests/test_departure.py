"""The departure (STK-3227): at the team's cadence, one `ship` ask about the control issue to the people who hold
`ship`, naming each request merged and not shipped whose class waits for their `ship`. Class A and C merged without a
deploy: one ask naming both, which its reply `ship all` answers and ships; class D (ships alone), a held request, a
repository the git connection deploys nothing in, and work already shipped are not named, and with nothing to name no
ask comes; while the ask is open and anything waits, a second departure asks nothing, since `ship all` ships what
waits when it is said (STK-3326); with nothing left, it closes and none comes. `mand departure` asks the same way, only with the
board's asks and shipping writes on, a git connection that deploys, and outside the watch week. Through
`watch.run_once` and `shipper.depart` with the stand-ins of tests/test_integrator_shipper.py; no test touches the
network."""
from __future__ import annotations

import shutil
from datetime import timedelta

import pytest

from conftest import FakeForge
from mandately.core import ship_summary, shipper, watch
from mandately.core.events import Event
from mandately.core.ledger import SQLiteLedger
from mandately.core import lines as core_lines
from fake_http import T0
from test_integrator_shipper import ANN, PACKS, A, B, Board, C, Forge, M, N, at, pol, with_ship  # noqa: F401

G3 = "4" * 40


class Team(Board):
    """The shipper tests' board, with WX-23 (class A) and the control issue WX-1."""

    def __init__(self, writes: bool = True) -> None:
        super().__init__(writes)
        self.said += [Event("board", "issue.created", T0, "WX-23", ANN,
                            {"status": "todo", "title": "WX-23", "labels": ["impact-a"],
                             "consent_block": "scope: wx/api:src/\\*\nkeys: none"}, id="b:WX-23"),
                      Event("board", "issue.created", T0, "WX-1", ANN,
                            {"status": "todo", "title": "Mandately control", "labels": ["impact-e"]}, id="b:WX-1")]

    def asks(self) -> list[tuple[str, str, tuple]]:
        return [c for c in self.comments if c[1].startswith("ASK (")]


def merged(forge: Forge, *which: str) -> None:
    """The changes of WX-21 (class C, minute 5), WX-23 (class A, minute 6) and WX-22 (class D, minute 7) merged."""
    for n, issue, head, sha, when in ((21, "WX-21", A, M, 5), (23, "WX-23", B, N, 6), (22, "WX-22", C, G3, 7)):
        if issue in which:
            forge.pr(n, when - 3, head, issue=issue)
            forge.landed(n, when, sha, issue)


def run(pol, led, board, forge, minutes: float) -> watch.PassResult:
    return watch.run_once(pol, led, board, forge, start=T0 - timedelta(minutes=5), now=at(minutes),
                          control_issue="WX-1")


def depart(pol, led, board, forge, minutes: float) -> shipper.Departure:
    return shipper.depart("WX-1", forge, pol, led, at(minutes),
                          lambda ref, text, who, a=None: watch._post(ref, text, list(who), board, pol, a, led))


def test_class_a_and_c_work_merged_and_not_shipped_gets_one_ask_and_its_reply_ships_it(pol):
    board, forge, led = Team(), Forge(), SQLiteLedger(":memory:")
    merged(forge, "WX-21", "WX-23", "WX-22")
    run(pol, led, board, forge, 10)
    got = depart(pol, led, board, forge, 11)
    assert (got.named, got.asked, got.stands, got.failed) == (["WX-21", "WX-23"], True, None, [])   # not WX-22
    assert got.alone == ["WX-22"]                           # which ships alone, and is named as such
    (ref, text, mention), = board.asks()
    assert ref == "WX-1" and list(mention) == ["ann"]
    v = pol.version[:8]
    assert text == (
        "ASK (ship): Merged work waits for a `ship`: 2 requests.\n"
        "They are WX-21 and WX-23, class A or C work, merged and not deployed. Each ships on a `ship` from a person "
        "who holds `ship`, given after its last change merged. Merged code that ships alone waits for a deploy too: "
        "WX-22, class D work, which rides the next deploy a `ship` starts. "
        f"(classes.C.ship@{v}, classes.A.ship@{v})\n\n"
        "Options:\n- `ship all`: Mandately deploys all the merged work that waits when you answer, these and any "
        "merged since (recommended)\n\n"
        "If no answer: nothing is deployed, and the merged work waits. This ask stays open until it is answered or "
        "nothing waits.\n"
        "Reply: `ship all`.\n\n"
        "Details: What this `ship` deploys, as the ledger read at 16 November 09:11 UTC:\n"   # the ship summary
        "- The train: 2 requests and 2 changes: WX-21, class C; WX-23, class A.\n"
        "- Looks: no change in it asked for one.\n"
        "- Config and workflow changes: none. No change in it touches a path sensitive.yml `go_paths` holds, nor a "
        "workflow.\n"
        "- Escapes so far: no change merged in the last 30 days came back (3 merged). No deputy was set back in the "
        "last 30 days.")
    ask, = led.rows(kind="ask")
    assert ask.data["summary"]["requests"][0] == {"key": "WX-21", "class": "C", "title": "WX-21",
                                                  "changes": ["wx/api#21"]}
    assert (ask.state, ask.data["needs"], ask.data["recommended"], ask.data["named"]) == (
        "open", "ship", "ship all", ["WX-21", "WX-23"])

    again = depart(pol, led, board, forge, 12)              # the ask is open: no second one
    assert (again.named, again.asked, again.stands, again.moved) == (["WX-21", "WX-23"], False, ask.id, [])
    assert len(board.asks()) == 1

    board.say(13, "ship all", ANN, ref="WX-1")              # the reply is the word that ships them
    run(pol, led, board, forge, 15)
    assert forge.deploys == ["wx/api"]
    assert [(a.state, a.data.get("word")) for a in led.rows(kind="ask")] == [("answered", "ship")]
    assert depart(pol, led, board, forge, 16).named == []   # their `ship` came after they merged: nothing waits

    forge.deployed(1, 17, G3, began=15)                     # the deploy comes back: all of it shipped
    run(pol, led, board, forge, 18)
    assert (depart(pol, led, board, forge, 19).named, len(board.asks())) == ([], 1)


def test_an_open_ask_stands_while_work_waits_though_what_waits_changes(pol):
    """Its reply, `ship all`, ships what waits when it is said (STK-3326): a request shipped from its own issue and a
    later merge leave the open ask standing, and nothing more is asked (the departure of 13 November 2026 named 8
    requests at 17:30Z; 11 waited by 21:02Z)."""
    board, forge, led = Team(), Forge(), SQLiteLedger(":memory:")
    merged(forge, "WX-21")
    run(pol, led, board, forge, 10)
    assert depart(pol, led, board, forge, 11).asked
    first, = led.rows(kind="ask")
    board.say(12, "ship", ANN, ref="WX-21")                 # shipped from its own issue, not by the ask's reply
    run(pol, led, board, forge, 13)
    assert forge.deploys == ["wx/api"]
    forge.deployed(1, 14, M, began=13)
    forge.pr(23, 15, B, issue="WX-23")                      # WX-23 (class A) merges after
    forge.landed(23, 16, N, "WX-23")
    run(pol, led, board, forge, 17)
    got = depart(pol, led, board, forge, 18)
    assert (got.named, got.asked, got.stands, got.moved, got.failed) == (["WX-23"], False, first.id, [], [])
    assert led.get(first.id).state == "open" and len(board.asks()) == 1
    board.say(19, "ship all", ANN, ref="WX-1")
    run(pol, led, board, forge, 20)
    assert forge.deploys == ["wx/api", "wx/api"] and led.get(first.id).state == "answered"


def test_a_departure_ask_whose_reply_named_keys_is_replaced_once_by_one_whose_reply_is_ship_all(pol):
    board, forge, led = Team(), Forge(), SQLiteLedger(":memory:")
    merged(forge, "WX-21", "WX-23")
    run(pol, led, board, forge, 10)
    assert depart(pol, led, board, forge, 11).asked
    old, = led.rows(kind="ask")
    old.data["recommended"] = "ship WX-21 WX-23"            # as a departure before `ship all` asked
    del old.data["named"]
    led.put(old)
    got = depart(pol, led, board, forge, 12)
    assert (got.asked, got.moved) == (True, ["WX-21", "WX-23"]) and led.get(old.id).state == "moved"
    assert list(led.transitions(old.id))[-1].reason == ("It named WX-21 and WX-23, and its reply was their keys: a new "
                                                     "ask, whose reply is `ship all`, takes its place.")
    assert depart(pol, led, board, forge, 13).stands is not None and len(board.asks()) == 2


def test_an_open_ask_whose_work_all_shipped_closes_and_no_new_one_comes(pol):
    board, forge, led = Team(), Forge(), SQLiteLedger(":memory:")
    merged(forge, "WX-21", "WX-23")
    run(pol, led, board, forge, 10)
    assert depart(pol, led, board, forge, 11).named == ["WX-21", "WX-23"]
    ask, = led.rows(kind="ask")
    forge.deployed(1, 13, N, began=12)                      # a deploy began after both merged, started elsewhere
    run(pol, led, board, forge, 14)
    got = depart(pol, led, board, forge, 15)
    assert (got.named, got.asked, got.stands, got.moved) == ([], False, None, ["WX-21", "WX-23"])
    assert led.get(ask.id).state == "moved" and len(board.asks()) == 1
    assert list(led.transitions(ask.id))[-1].reason == ("It named WX-21 and WX-23, and nothing waits for a `ship` any "
                                                  "more.")
    assert depart(pol, led, board, forge, 16) == shipper.Departure()


def test_an_open_ask_whose_work_a_train_said_elsewhere_shipped_closes_as_answered_by_it(pol):
    """A `ship` said on a request's own issue, not as the ask's reply, ships all the departure's ask named: once that
    train's place shipped and nothing waits, the ask closes as answered by the train, with one line saying which,
    and the next departure asks nothing (core.shipper `_shipped_asks`, STK-3458)."""
    board, forge, led = Team(), Forge(), SQLiteLedger(":memory:")
    merged(forge, "WX-21", "WX-23")
    run(pol, led, board, forge, 10)
    assert depart(pol, led, board, forge, 11).asked
    ask, = led.rows(kind="ask")
    board.say(12, "ship WX-21 WX-23", ANN, ref="WX-21")
    run(pol, led, board, forge, 13)
    assert forge.deploys == ["wx/api"] and led.get(ask.id).state == "open"
    forge.deployed(1, 14, N, began=13)
    run(pol, led, board, forge, 15)
    ask = led.get(ask.id)
    assert (ask.state, ask.closed, ask.data["word"], ask.data["by"]) == ("answered", at(15), "ship", "ann")
    assert list(led.transitions(ask.id))[-1].reason == (
        f"Shipped by the train of ann's `ship` at {ship_summary.at_time(at(12))} on WX-21, at 2222222: "
        "nothing waits for a `ship` here any more.")
    assert depart(pol, led, board, forge, 16) == shipper.Departure() and len(board.asks()) == 1


def test_class_d_work_alone_gets_no_ask_and_the_departure_names_it(pol):
    board, forge, led = Team(), Forge(), SQLiteLedger(":memory:")
    merged(forge, "WX-22")                                   # class D ships alone
    run(pol, led, board, forge, 10)
    assert [r.data["issue"] for r in shipper.unshipped("wx/api", led)] == ["WX-22"]
    assert depart(pol, led, board, forge, 11) == shipper.Departure(alone=["WX-22"]) and board.asks() == []
    [t] = [t for t in led.transitions("board:WX-1") if t.rule == "shipper.alone"]
    assert t.reason == ("Merged code that ships alone waits for a deploy to carry it: WX-22. It rides the next deploy "
                        "a `ship` starts: `ship all`, or a `ship` naming it, starts one.")


# --- work that ships alone and changes code (STK-4180) ---------------------------------------------------------------
# On 2026-11-15 a team's rules made class C ship alone. Alone work rides only a deploy a word for other work starts, so
# with every class but A alone the departure named nothing, and nothing shipped until 11-19, when B and C went back on
# `ship`. The departure names such work, and Health says so once it waited past ship.yml `alone_wait_h`.
def test_alone_code_past_its_limit_raises_a_health_line_and_a_deploy_that_carries_it_clears_it(with_ship):
    from mandately.core import health
    pol = with_ship("alone_wait_h: 24\n")
    board, forge, led = Team(), Forge(), SQLiteLedger(":memory:")
    merged(forge, "WX-22")
    run(pol, led, board, forge, 10)
    assert depart(pol, led, board, forge, 11).alone == ["WX-22"]
    kinds = lambda minutes: [f for f in health.check(pol, led, at(minutes), at(minutes) - timedelta(days=1))  # noqa
                             if f.kind == "alone_unshipped"]
    assert kinds(23 * 60) == []                             # within its 24 h
    [f] = kinds(30 * 60)
    assert (f.units, f.at, f.data["limit_h"]) == (["board:WX-22"], at(7), 24)
    assert core_lines.health_line(f, at(30 * 60), 24) == (
        "Merged code waiting over 24 h to ship: 1 (WX-22, class D, 29.9 h). It ships alone, so it rides the "
        "next deploy a `ship` starts: `ship all`, or a `ship` naming it, starts one.")
    forge.deployed(1, 31 * 60, G3, began=30 * 60)           # a deploy carries it: the pass keeps that
    run(pol, led, board, forge, 31 * 60 + 1)
    assert kinds(31 * 60 + 2) == [] and shipper.alone_waits(led) == []


def test_alone_work_that_changes_no_code_is_not_named_and_without_the_limit_health_says_nothing(with_ship):
    from mandately.core import health
    pol = with_ship("never_deploys:\n  match: ['^docs/']\n")
    board, forge, led = Team(), Forge(), SQLiteLedger(":memory:")
    forge.pr(22, 4, C, issue="WX-22")
    forge.landed(22, 7, G3, "WX-22", paths=("docs/x.md",))   # deploys nothing
    run(pol, led, board, forge, 10)
    assert depart(pol, led, board, forge, 11).alone == []
    forge.pr(24, 12, B, issue="WX-22")
    forge.landed(24, 13, N, "WX-22")                        # its code now: named, but no limit to pass
    run(pol, led, board, forge, 14)
    assert shipper.alone(pol, led, forge)[0]["key"] == "WX-22"
    assert not [f for f in health.check(pol, led, at(9000), at(8000)) if f.kind == "alone_unshipped"]


def test_work_already_shipped_gets_no_ask(pol):
    board, forge, led = Team(), Forge(), SQLiteLedger(":memory:")
    merged(forge, "WX-21", "WX-23")
    forge.deployed(1, 9, N, began=8)                        # a deploy began after both merged
    run(pol, led, board, forge, 10)
    assert [r.data["issue"] for r in led.rows(kind="land")] == ["WX-21", "WX-23"]
    assert shipper.unshipped("wx/api", led) == []
    assert depart(pol, led, board, forge, 11) == shipper.Departure() and board.asks() == []


def test_a_held_request_and_a_repository_with_no_deploy_are_not_named(pol):
    board, forge, led = Team(), Forge(), SQLiteLedger(":memory:")
    merged(forge, "WX-21", "WX-23")
    board.say(8, "hold", ANN, ref="WX-23")
    run(pol, led, board, forge, 10)
    assert depart(pol, led, board, forge, 11).named == ["WX-21"]

    class NoDeploy(Forge):
        capabilities = Forge.capabilities | {"workflows"}

        def workflows(self, repo, paths=None):
            return []                                       # the connection names no deploy for wx/api
    assert shipper.waiting(pol, led, NoDeploy()) == []


def test_a_board_that_refuses_the_ask_keeps_it_for_the_watch_and_no_second_one_is_posted(pol):
    board, forge, led = Team(), Forge(), SQLiteLedger(":memory:")
    merged(forge, "WX-21")
    run(pol, led, board, forge, 10)
    got = shipper.depart("WX-1", forge, pol, led, at(11),
                         lambda ref, text, who, a=None: (None, "the board refused it: 502"))
    assert (got.asked, got.failed) == (True, ["WX-1: the departure's ask: the board refused it: 502"])
    ask, = led.rows(kind="ask")
    assert ask.state == "unposted"
    assert depart(pol, led, board, forge, 12).stands == ask.id and board.asks() == []
    run(pol, led, board, forge, 13)                         # the watch's next pass posts it
    assert [r for r, _, _ in board.asks()] == ["WX-1"] and led.get(ask.id).state == "open"


# --- mand departure ---------------------------------------------------------------------------------------------------
CONNECTIONS = ("board:\n  kind: multica\n  workspace: wx\n  control: WX-1\n  writes: {writes}\n"
               "git:\n  kind: github\n  repos: [wx/api]\n  writes: true\n")


@pytest.fixture
def team(tmp_path, monkeypatch):
    """A team's repository with its rules in the working copy (read with --unmerged), and its rehearsal ledger holding
    WX-21's and WX-23's merges."""
    from mandately.cli import local
    from mandately.core import policy
    from test_lander import git
    monkeypatch.setenv("MANDATELY_HOME", str(tmp_path / "home"))
    root = tmp_path / "rules-repo"
    shutil.copytree(PACKS / "default", root / ".mandately")
    git(root, "init", "--quiet")
    d = root / ".mandately"
    (d / "people.yml").write_text("owner: [ann]\nroles:\n  release: [ann]\n  go: [ann, bea]\n  ship: [ann, cy]\n"
                                  "agents: [Integrator, claude]\naliases:\n  multica-agent:a-int: Integrator\n")
    board, forge = Team(), Forge()
    merged(forge, "WX-21", "WX-23")
    led = SQLiteLedger(local.private(local.state_dir(root) / "rehearsal") / "ledger.db")
    run(policy.load(d), led, board, forge, 10)
    led.db.close()
    monkeypatch.setattr(local, "connect", lambda conns, *a, **k: (board, forge))
    monkeypatch.setattr(local, "git_access", lambda root, state: {})
    return root, board, forge


@pytest.mark.parametrize("writes, said", [
    ("false", "The board's asks or shipping writes are off in connections.yml, so no departure ask is posted."),
    ("{asks: true, shipping: false}", "The board's asks or shipping writes are off in connections.yml, so no "
                                      "departure ask is posted."),
    ("true", "Asked for a `ship` on WX-1: WX-21 and WX-23."),
    ("{asks: true, shipping: true}", "Asked for a `ship` on WX-1: WX-21 and WX-23.")])
def test_mand_departure_asks_only_with_its_writes_on(team, capsys, writes, said):
    from mandately import cli
    root, board, _ = team
    (root / ".mandately" / "connections.yml").write_text(CONNECTIONS.format(writes=writes))
    assert cli.main(["-C", str(root), "departure", "--unmerged"]) == 0
    assert capsys.readouterr().out.strip() == said
    assert len(board.asks()) == (1 if said.startswith("Asked") else 0)
    if board.asks():
        assert cli.main(["-C", str(root), "departure", "--unmerged"]) == 0
        assert capsys.readouterr().out.strip() == ("Waiting for a `ship`: WX-21 and WX-23. The departure's ask on WX-1 "
                                                   "is still open, and its `ship all` ships what waits when it is "
                                                   "answered, so no second one is posted.")
        assert len(board.asks()) == 1


def test_mand_departure_posts_nothing_in_the_watch_week_or_without_a_deploy(team, capsys, monkeypatch):
    from mandately import cli
    from mandately.cli import local
    root, board, forge = team
    (root / ".mandately" / "connections.yml").write_text(CONNECTIONS.format(writes="true"))
    nothing = type("Nothing", (FakeForge,), {"capabilities": frozenset()})()           # a forge that deploys nothing
    monkeypatch.setattr(local, "connect", lambda conns, *a, **k: (board, nothing))
    assert cli.main(["-C", str(root), "departure", "--unmerged"]) == 0
    assert capsys.readouterr().out.strip() == ("Your git connection starts no deploy, so a `ship` would do nothing. No "
                                               "departure ask is posted.")
    monkeypatch.setattr(local, "connect", lambda conns, *a, **k: (board, forge))
    (root / ".mandately" / "connections.yml").write_text(CONNECTIONS.format(writes="true\n  adopt: true"))
    assert cli.main(["-C", str(root), "departure", "--unmerged"]) == 0     # the watch's pass holds its asks: so here
    assert capsys.readouterr().out.strip() == ("No departure ask is posted on WX-1: writes wait for the owner's "
                                               "adopt.")
    (root / ".mandately" / "connections.yml").write_text(CONNECTIONS.format(writes="true"))
    board.say(11, "watch", ANN, ref="WX-1")                 # the watch week, on the control issue
    led = SQLiteLedger(local.state_dir(root) / "rehearsal" / "ledger.db")
    from mandately.core import policy
    run(policy.load(root / ".mandately"), led, board, forge, 12)
    led.db.close()
    assert cli.main(["-C", str(root), "departure", "--unmerged"]) == 0
    assert capsys.readouterr().out.strip() == "No departure ask is posted on WX-1: the watch week writes nothing."
    assert board.asks() == []


def test_mand_departure_with_nothing_waiting_says_so_and_does_not_fail(team, capsys, monkeypatch):
    """On 2026-11-16 nothing merged waited for a `ship`, and the 17:30 job failed in shipper._names([]) (core.lines
    `and_list` since)."""
    from types import SimpleNamespace

    from mandately import cli
    from mandately.core import shipper
    root, board, _ = team
    (root / ".mandately" / "connections.yml").write_text(CONNECTIONS.format(writes="true"))
    monkeypatch.setattr(shipper, "depart", lambda *a, **k: SimpleNamespace(
        named=[], moved=[], on=None, waits=None, stands=None, failed=[], asked=False, trains={}, alone=[]))
    assert cli.main(["-C", str(root), "departure", "--unmerged"]) == 0
    assert capsys.readouterr().out.strip() == "Nothing merged waits for a `ship`. No ask is posted."
    monkeypatch.setattr(shipper, "depart", lambda *a, **k: SimpleNamespace(       # work that ships alone: named
        named=[], moved=[], on=None, waits=None, stands=None, failed=[], asked=False, trains={}, alone=["WX-22"]))
    assert cli.main(["-C", str(root), "departure", "--unmerged"]) == 0
    assert capsys.readouterr().out.strip().splitlines() == [
        "Nothing merged waits for a `ship`. No ask is posted.",
        "Merged code that ships alone waits for a deploy: WX-22. It rides the next deploy a `ship` starts."]
    assert board.asks() == []
    assert core_lines.and_list([]) == ""
