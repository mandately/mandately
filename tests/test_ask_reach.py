"""STK-3557, gap 1: which asks reach a person is a rule, rows of lifecycle.yml `asks.reach` read by the selection rows'
evaluator (core.selection `decide`): `inbox` posts the ask on its own issue for its one person, `page` keeps it on the
stack's Inbox alone. The engine supplies the facts (core.asks `facts`); the old `asks.quiet: [r]` reads as the rows
`{when: [needs_r, not expedite], then: page}` before them, and `mand upgrade` names it.

The control plane's rule is the spec (its README "Inbox = asks only", STK-190): every ASK was an assignment and one
comment, scripts' and agents' alike (an appetite hold's, cp/steps/admit.py:330-333; the expedite ask and the Reviewer's
objection, tools/release_guard.py:1215-1217 and :1321-1323; the merge gate's go ask with its consent lines,
gate/gatekeeper.py:398-445 and :829-836; an agent's, cp/asks.py:203-247); a release decision it never asked about,
work waiting for its release, stayed off the Inbox on STK-697 (cp/steps/needs_you.py:466-467).

The live cases, each in small with the made-up team: STK-3326 (2026-11-14, held at 61 agent runs 92 seconds after the
owner's `go` on its change, its release ask kept off his Inbox four hours), STK-493 (2026-11-15, released by him 35
days before its hold), STK-3548 (2026-11-15, the merge check's consent ask for a change kept off his Inbox), and the
open quiet appetite asks of STK-3289 and STK-3239, raised before asks kept their hold."""
from __future__ import annotations

import shutil
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

import pytest

from conftest import OWN, private_pack
from mandately.core import appetite, asks, engine, gate, policy, selection, watch
from mandately.core.events import Actor, Event
from mandately.core.ledger import Row, SQLiteLedger, Transition, copy_for
from test_appetite import PERSON, PLANNER, Board, holds, planned, ran
from test_appetite import _pack as appetite_pack
from test_appetite import run as appetite_run
from test_ask_issues import Filing, a_pass, asked, started
from test_intake import ANN, BO, filed, mins
from test_intake import rules as intake_rules

PACKS = Path(__file__).resolve().parents[1] / "src" / "mandately" / "packs"
HEAD = "asks:\n  metadata: {ledger_kind: ask}\n"
DEFAULT_ROW = "  reach:\n    - {when: [], then: inbox, why: every ask reaches its person}\n"
# The control plane's table as rows (the operating team's own pack holds the same rows, citing its lines)
CP_ROWS = """  reach:
    - {when: [expedite], then: inbox, why: work filed as expedite}
    - {when: [holds_work], then: inbox, why: a hold that stops work}
    - {when: [blocks_merge], then: inbox, why: a change that cannot merge}
    - {when: [agent_ask], then: inbox, why: an agent's ask}
    - {when: [proposed], then: inbox, why: the Reviewer did not agree}
    - {when: [needs_release], then: page, why: a release decision}
    - {when: [], then: inbox, why: every other ask}
"""
# The one-line switch a team may make: only a hold of work a person approved reaches the inbox
APPROVED_ROWS = CP_ROWS.replace("[holds_work], then: inbox, why: a hold that stops work",
                                "[holds_approved_work], then: inbox, why: a hold of work a person approved")
# The brief's shape, with no row for an agent's ask or a declined proposal
FOUR_ROWS = """  reach:
    - {when: [expedite], then: inbox, why: work filed as expedite}
    - {when: [needs_release, holds_work], then: inbox, why: a hold that stops work}
    - {when: [needs_release], then: page, why: a release decision}
    - {when: [], then: inbox, why: every other ask}
"""
REVIEWER = Actor("agent-reviewer", "Reviewer", "agent")
UTC = timezone.utc


def with_rows(d: Path, reach: str | None = None, quiet: str | None = None) -> policy.PolicySet:
    """The rules in `d` with `reach` in place of the default pack's one row (None: kept), and `quiet`, the old key."""
    life = d / "lifecycle.yml"
    text = life.read_text()
    assert DEFAULT_ROW in text, "the default pack posts every ask with one row"
    text = text.replace(DEFAULT_ROW, DEFAULT_ROW if reach is None else reach)
    if quiet is not None:
        text = text.replace(HEAD, HEAD + f"  quiet: {quiet}\n", 1)
    life.write_text(text)
    return policy.load(d)


def rules(tmp_path: Path, reach: str | None = None, quiet: str | None = None) -> policy.PolicySet:
    """The default pack; Ann owns; Ann and Bo release, give their go and ship (test_ask_issues' people)."""
    intake_rules(tmp_path, "default")
    d = tmp_path / ".mandately-default"
    (d / "people.yml").write_text(f"owner: [{ANN}]\nroles:\n  release: [{ANN}, {BO}]\n  go: [{ANN}, {BO}]\n"
                                  f"  ship: [{ANN}, {BO}]\nagents: [agent-claude, agent-reviewer]\n")
    return with_rows(d, reach, quiet)


def appetite_rules(tmp_path: Path, reach: str | None = None, quiet: str | None = None) -> policy.PolicySet:
    """test_appetite's: the default pack with the change playbook's appetites cut to 1 to plan and 2 to build."""
    appetite_pack(tmp_path, {"plan": 1, "build": 2})
    return with_rows(tmp_path / ".mandately", reach, quiet)


def release_ask(ref: str, **more) -> asks.Ask:
    return asks.Ask(ref=ref, needs="release", who=[ANN], what=f"{ref} waits for a `release`.", why="(rule)",
                    options=[("release", "it starts"), ("hold", "it waits")], recommended="release",
                    if_no_answer="it waits.", **more)


def at(s: str) -> datetime:
    return datetime.fromisoformat(s).replace(tzinfo=UTC)


def word(led, rid: str, when: str, rule: str, actor: str = ANN, kind: str = "person", eid: str | None = None,
         verdict: str = "proceed", data: dict | None = None) -> Transition:
    row = led.get(rid)
    t = Transition(rid, at(when), row.state, actor, kind, from_state=row.state, event=eid or f"{rid}:{rule}:{when}",
                   verdict=verdict, rule=rule, reason=f"{actor} said it.", data=data or {})
    led.record(t)
    return t


def request(led, key: str, opened: str, **md) -> Row:
    row = Row(id=f"board:{key}", kind="request", state="building", opened=at(opened), updated=at(opened),
              owner=None, impact="D", refs=[], data={"metadata": md})
    led.put(row)
    return row


def change(led, ref: str, issue: str, opened: str, closed: str | None = None) -> Row:
    row = Row(id=f"git:{ref}", kind="land", state="merged" if closed else "open", opened=at(opened),
              updated=at(closed or opened), owner=None, impact=None, refs=[f"board:{issue}"],
              closed=at(closed) if closed else None, data={"issue": issue})
    led.put(row)
    return row


def held(led, key: str, when: str) -> Transition:
    """The appetite's hold, as core.appetite `hold` records it (its data says the appetite said it, STK-3335)."""
    return word(led, f"board:{key}", when, "command.hold", "mandately", "bot",
                eid=f"{appetite.HOLD}{key}@{at(when).isoformat()}", data={engine.HELD_BY: appetite.HOLDER})


def fact(pol, ask, led, name, now=None, since=None):
    return asks.facts(pol, ask, led, [name], now, since)[name]


# --- the rows load, and a bad one is refused naming its key -----------------------------------------------------------
def test_the_default_pack_posts_every_ask_with_one_row_and_keeps_no_old_form(tmp_path):
    pol = rules(tmp_path)
    assert pol.ask_reach == ({"when": [], "then": "inbox", "why": "every ask reaches its person"},)
    assert pol.ask_quiet == ()
    assert asks.reach(pol, release_ask("WX-1"))[0] == "inbox" and not asks.quiet(pol, release_ask("WX-1"))


def test_every_fact_the_engine_supplies_loads(tmp_path):
    rows = ("  reach:\n    - {when: [needs_release, needs_go, needs_ship, needs_owner, needs_decide, needs_test, "
            "needs_appetite, not expedite, holds_work, holds_approved_work, blocks_merge, agent_ask, proposed, "
            "waited_0h, not waited_24h], then: page, why: all of them}\n"
            "    - {when: [], then: inbox, why: the rest}\n")
    pol = rules(tmp_path, rows)
    assert pol.ask_reach[0]["when"][:2] == ["needs_release", "needs_go"] and pol.ask_reach[1]["then"] == "inbox"


@pytest.mark.parametrize("rows, says", [
    ("  reach:\n    - {when: [shiny], then: inbox, why: x}\n    - {when: [], then: inbox, why: y}\n",
     "lifecycle.yml: `asks.reach[0]`.when: `shiny` is no fact."),
    ("  reach:\n    - {when: [waited_xh], then: inbox, why: x}\n    - {when: [], then: inbox, why: y}\n",
     "lifecycle.yml: `asks.reach[0]`.when: `waited_xh` is no fact."),
    ("  reach:\n    - {when: [waited_2], then: inbox, why: x}\n    - {when: [], then: inbox, why: y}\n",
     "lifecycle.yml: `asks.reach[0]`.when: `waited_2` is no fact."),
    ("  reach:\n    - {when: [not needs_nobody], then: inbox, why: x}\n    - {when: [], then: inbox, why: y}\n",
     "lifecycle.yml: `asks.reach[0]`.when: `not needs_nobody` is no fact."),
    ("  reach:\n    - {when: [needs_release], then: page, why: x}\n",
     "lifecycle.yml: `asks.reach`: the last row catches all (`when: []`)"),
    ("  reach:\n    - {when: [], then: board, why: x}\n",
     "lifecycle.yml: `asks.reach[0]`.then is `inbox` (posted for its person) or `page`"),
    ("  reach:\n    - {when: [], then: inbox}\n", "lifecycle.yml: `asks.reach[0]`.why says why"),
    ("  reach:\n    - {when: [], then: inbox, why: x, quiet: true}\n",
     "lifecycle.yml: `asks.reach[0]` takes `when`, `then` and `why`"),
    ("  reach: []\n", "lifecycle.yml: `asks.reach` is a list of rows"),
])
def test_a_bad_row_is_refused_naming_its_key(tmp_path, rows, says):
    with pytest.raises(policy.PolicyError) as got:
        rules(tmp_path, rows)
    assert str(got.value).startswith(says), str(got.value)


# --- the old key -----------------------------------------------------------------------------------------------------
def test_the_old_quiet_key_alone_reads_as_today(tmp_path):
    """`quiet: [release]`, the operating team's live rules until its rows land: a release ask on the page, unless it is
    the expedite ask or its work is of the class expedite; any other ask posted; the ask's reason as today's."""
    pol = rules(tmp_path, quiet="[release]")
    assert pol.ask_quiet == ("release",)
    assert [r["then"] for r in asks.rows(pol)] == ["page", "inbox"]
    assert asks.rows(pol)[0]["when"] == ["needs_release", "not expedite"]
    led = SQLiteLedger()
    request(led, "WX-1", "2026-11-16T09:00:00")
    request(led, "WX-2", "2026-11-16T09:00:00", **{"class": "expedite"})
    assert asks.reach(pol, release_ask("WX-1"), led)[0] == "page"
    assert asks.reach(pol, release_ask("WX-1", urgent=True), led)[0] == "inbox"     # the expedite ask
    assert asks.reach(pol, release_ask("WX-2"), led)[0] == "inbox"                  # work of the class expedite
    go = replace(release_ask("WX-1"), needs="owner", word="go")
    assert asks.reach(pol, go, led)[0] == "inbox"
    board, led = Filing(started()), SQLiteLedger()
    a_pass(pol, led, board, 3, first=True)
    assert board.filed == [] and asked(board) == []
    (row,) = led.rows(kind="ask")
    assert row.data["quiet"] is True
    assert list(led.transitions(row.id))[0].reason == (
        f"Waits for a `release` from {ANN}, {BO} on the stack's Inbox, not posted on the board (lifecycle.yml "
        "asks.quiet).")


def test_a_file_with_both_reads_quiet_first(tmp_path):
    pol = rules(tmp_path, "  reach:\n    - {when: [needs_release], then: inbox, why: every release}\n"
                          "    - {when: [], then: page, why: the rest}\n", quiet="[release]")
    assert asks.reach(pol, release_ask("WX-1"), SQLiteLedger())[1]["why"] == asks.OLD_WHY.format(right="release")
    assert asks.reach(pol, replace(release_ask("WX-1"), needs="ship"), SQLiteLedger())[0] == "page"


def test_mand_upgrade_names_the_old_quiet_key_with_the_rows_to_write_and_changes_nothing(tmp_path):
    from mandately.cli import upgrade
    intake_rules(tmp_path, "default")
    d = tmp_path / ".mandately-default"
    life = d / "lifecycle.yml"
    assert upgrade.quiet_rows(d) is None
    life.write_text(life.read_text().replace(HEAD, HEAD + "  quiet: [release, ship]\n", 1))
    before = life.read_text()
    said = upgrade.quiet_rows(d)
    assert said == (
        "Rules: lifecycle.yml keeps the asks for `release` and `ship` off the board with `asks.quiet`, the old form "
        "of `asks.reach`. Your rules read it as these rows, before your `reach` rows:\n"
        "    - {when: [needs_release, not expedite], then: page, why: \"`release` asks wait on the stack's Inbox\"}\n"
        "    - {when: [needs_ship, not expedite], then: page, why: \"`ship` asks wait on the stack's Inbox\"}\n"
        "To write them yourself, open a pull request that puts them first under `asks.reach` in "
        ".mandately/lifecycle.yml and removes `quiet`. Applying leaves lifecycle.yml as it is.")
    assert life.read_text() == before
    rows = said.split("rows:\n", 1)[1].split("\nTo write", 1)[0]
    pol = with_rows(d, "  reach:\n" + rows + "\n" + DEFAULT_ROW.split("\n", 1)[1])
    assert [r["when"] for r in pol.ask_reach[:2]] == [["needs_release", "not expedite"], ["needs_ship", "not expedite"]]


# --- STK-3326 and STK-493, replayed from the live ledger's facts -----------------------------------------------------
def stk_3326(led) -> asks.Ask:
    """STK-3326 as the ledger held it on 2026-11-14: released by the owner on 12 November, its class expedite; its
    change open, the owner's `go` on it at 17:52:23 (said on the change's ask issue STK-3543, so recorded on the work
    and the change); held by the appetite at 17:53:55, 92 seconds later."""
    request(led, "WX-3326", "2026-11-12T21:51:01", **{"class": "expedite", "impact": "D"})
    word(led, "board:WX-3326", "2026-11-12T21:52:36", "command.release")
    change(led, "wexby/api#1572", "WX-3326", "2026-11-14T17:50:23")
    for rid, key in (("board:WX-3326", "WX-3326"), ("git:wexby/api#1572", "wexby/api#1572")):     # its copies
        eid, data = copy_for("c1572-go", key)
        word(led, rid, "2026-11-14T17:52:23", "command.go", eid=eid, data=data)
    hold = held(led, "WX-3326", "2026-11-14T17:53:55.471962")
    return release_ask("WX-3326", holds=hold.event)


def test_stk_3326_the_hold_92_seconds_after_the_owners_go_reaches_the_inbox(tmp_path):
    led = SQLiteLedger()
    ask = stk_3326(led)
    pol = rules(tmp_path, CP_ROWS)
    facts = asks.facts(pol, ask, led, ["expedite", "holds_work", "holds_approved_work", "needs_release",
                                         "blocks_merge"])
    assert [facts[n] for n in ("expedite", "holds_work", "holds_approved_work", "needs_release", "blocks_merge")] == \
        [True, True, True, True, False]
    assert asks.reach(pol, ask, led) == ("inbox", {"when": ["expedite"], "then": "inbox",
                                                   "why": "work filed as expedite"})
    plain = SQLiteLedger()                      # the same, filed as standard: the hold's own row decides
    ask = stk_3326(plain)
    plain.put(replace(plain.get("board:WX-3326"), data={"metadata": {"class": "standard"}}))
    assert asks.reach(pol, ask, plain)[1]["why"] == "a hold that stops work"
    assert asks.reach(rules(tmp_path / "approved", APPROVED_ROWS), ask, plain)[1]["why"] == \
        "a hold of work a person approved"
    old = rules(tmp_path / "old", quiet="[release]")
    assert asks.reach(old, ask, plain)[0] == "page"         # what the live rules did on 2026-11-14


def test_stk_493_a_release_35_days_before_the_hold_makes_it_approved_work(tmp_path):
    led = SQLiteLedger()
    request(led, "WX-493", "2026-10-09T15:39:48", impact="C")
    word(led, "board:WX-493", "2026-10-11T08:57:30", "command.release")
    hold = held(led, "WX-493", "2026-11-15T00:11:59.473188")
    ask = release_ask("WX-493", holds=hold.event)
    approved = rules(tmp_path, APPROVED_ROWS)
    assert fact(approved, ask, led, "holds_approved_work") is True
    assert asks.reach(approved, ask, led)[1]["why"] == "a hold of work a person approved"
    assert asks.reach(rules(tmp_path / "cp", CP_ROWS), ask, led)[1]["why"] == "a hold that stops work"
    word(led, "board:WX-493", "2026-11-15T00:17:36", "command.release")     # his release lifts the hold
    assert fact(approved, ask, led, "holds_work") is False


def test_a_hold_of_work_released_by_delegation_alone_is_no_approved_work(tmp_path):
    """Never an agent's word, a release by delegation or the Reviewer's agree: under the approved rows its hold waits on
    the page; under the control plane's every hold asks."""
    led = SQLiteLedger()
    request(led, "WX-9", "2026-11-14T09:00:00")
    word(led, "board:WX-9", "2026-11-14T09:30:00", selection.RELEASED, REVIEWER.id, "agent")
    word(led, "board:WX-9", "2026-11-14T09:31:00", "command.release", "agent-claude", "agent")
    word(led, "board:WX-9", "2026-11-14T09:32:00", "command.go", BO, verdict="refuse")     # a refused word
    hold = held(led, "WX-9", "2026-11-14T12:00:00")
    ask = release_ask("WX-9", holds=hold.event)
    approved = rules(tmp_path, APPROVED_ROWS)
    assert (fact(approved, ask, led, "holds_work"), fact(approved, ask, led, "holds_approved_work")) == (True, False)
    assert asks.reach(approved, ask, led) == ("page", {"when": ["needs_release"], "then": "page",
                                                      "why": "a release decision"})
    assert asks.reach(rules(tmp_path / "cp", CP_ROWS), ask, led)[0] == "inbox"


def test_a_persons_word_above_the_work_counts_and_a_go_on_a_closed_change_does_not(tmp_path):
    led = SQLiteLedger()
    request(led, "WX-1", "2026-11-14T09:00:00")
    led.put(replace(request(led, "WX-2", "2026-11-14T09:05:00"), data={"metadata": {}, "parent": "WX-1"}))
    change(led, "wexby/api#7", "WX-2", "2026-11-14T10:00:00", closed="2026-11-14T11:00:00")
    word(led, "git:wexby/api#7", "2026-11-14T10:30:00", "command.go")
    hold = held(led, "WX-2", "2026-11-14T12:00:00")
    ask = release_ask("WX-2", holds=hold.event)
    pol = rules(tmp_path, APPROVED_ROWS)
    assert fact(pol, ask, led, "holds_approved_work") is False      # its change closed: nothing it holds
    word(led, "board:WX-1", "2026-11-14T09:10:00", "command.release")     # the request above it, released by Ann
    assert fact(pol, ask, led, "holds_approved_work") is True


# --- through the watch ------------------------------------------------------------------------------------------------
def spent(b: Board, pol, led, before: float = 4) -> watch.PassResult:
    """test_appetite's `spent`, in steps: WX-7 planned, WX-30 given, one plan run and three build runs (one past the
    build's 2), WX-30 done; the pass at `before` holds it."""
    planned(b)
    appetite_run(pol, led, b, 2, first=True)
    ran(b, "WX-7", "r1", 3, agent="Planner")
    for i, h in enumerate((3.2, 3.3, 3.4), 2):
        ran(b, "WX-30", f"r{i}", h)
    b.add("issue.status", "WX-30", 3.6, PLANNER, **{"from": "todo", "to": "done"})
    return appetite_run(pol, led, b, before)


def release_asks(b: Board) -> list:
    return [p for p in b.posted if p[1].startswith("ASK (release): WX-7 has passed")]


def test_stk_3326_through_the_watch_the_hold_and_its_ask_reach_the_owner_in_the_same_pass(tmp_path):
    pol = appetite_rules(tmp_path, APPROVED_ROWS)
    b, led = Board(), SQLiteLedger()
    b.add("issue.comment", "WX-7", 4 - 92 / 3600, PERSON, text="go")     # 92 seconds before the pass that holds it
    r = spent(b, pol, led)
    assert r.held == ["WX-7: 3 of 2 to build"]
    (go,) = [t for t in led.transitions("board:WX-7") if t.rule == "command.go"]
    assert (go.verdict, go.actor) == ("proceed", ANN)
    ((ref, _, who),) = release_asks(b)
    assert (ref, who) == ("WX-7", [ANN])
    (row,) = led.rows(kind="ask")
    assert "quiet" not in row.data and row.data["holds"] == holds(led)[0].event
    assert list(led.transitions(row.id))[0].reason == f"Asked {ANN} for a `release`."
    quiet = appetite_rules(tmp_path / "old", quiet="[release]")
    b, led = Board(), SQLiteLedger()
    b.add("issue.comment", "WX-7", 4 - 92 / 3600, PERSON, text="go")
    spent(b, quiet, led)
    (row,) = led.rows(kind="ask")
    assert release_asks(b) == [] and row.data["quiet"] is True        # the live rules of 2026-11-14


def test_a_quiet_ask_whose_work_gets_a_persons_go_after_the_hold_is_posted_on_the_next_pass_once(tmp_path):
    """Under the approved rows a hold of work nobody approved waits on the page; a person's `go` on its open change
    after the hold (said on the pull request, so the ask stays open) makes it approved work, and the next pass posts it,
    once: its row loses `quiet` and gains one transition naming the row. An ask in the inbox never goes back."""
    pol = appetite_rules(tmp_path, APPROVED_ROWS)
    b, led = Board(), SQLiteLedger()
    spent(b, pol, led)
    (row,) = led.rows(kind="ask")
    assert release_asks(b) == [] and row.data["quiet"] is True
    assert list(led.transitions(row.id))[0].reason.endswith(
        "not posted on the board (lifecycle.yml asks.reach: a release decision).")
    appetite_run(pol, led, b, 5)
    assert release_asks(b) == []                                # nothing changed: still on the page
    change(led, "wexby/api#41", "WX-7", "2026-11-09T12:00:00")
    word(led, "git:wexby/api#41", "2026-11-09T13:30:00", "command.go")
    appetite_run(pol, led, b, 6)
    ((ref, text, who),) = release_asks(b)
    assert (ref, who) == ("WX-7", [ANN]) and text.startswith("ASK (release): WX-7 has passed its build appetite of 2")
    row = led.get(row.id)
    assert (row.state, "quiet" in row.data, row.closed) == ("open", False, None)
    (moved,) = [t for t in led.transitions(row.id) if t.rule == asks.REACHED]
    assert (moved.from_state, moved.to_state, moved.actor) == ("open", "open", "mandately")
    assert moved.reason == (f"Asked {ANN} for a `release` now (lifecycle.yml asks.reach: a hold of work a person "
                            "approved).")
    assert asks.on_page(led) == []
    appetite_run(pol, led, b, 7)
    assert len(release_asks(b)) == 1 and len([t for t in led.transitions(row.id) if t.rule == asks.REACHED]) == 1


def test_an_ask_that_grew_old_reaches_the_inbox(tmp_path):
    """`waited_<n>h`: a release decision on the page for 4 hours is posted on the first pass after."""
    rows = ("  reach:\n    - {when: [needs_release, waited_4h], then: inbox, why: a release waited 4 hours}\n"
            "    - {when: [needs_release], then: page, why: a release decision}\n"
            "    - {when: [], then: inbox, why: every other ask}\n")
    pol, board, led = rules(tmp_path, rows), Filing(started()), SQLiteLedger()
    a_pass(pol, led, board, 3, first=True)
    assert board.filed == [] and asked(board) == []
    a_pass(pol, led, board, 3 + 239)
    assert board.filed == []
    a_pass(pol, led, board, 3 + 241)
    ((ref, text, _),) = asked(board)
    assert ref == "WX-30" and text.startswith("ASK (release): Work on WX-1 waits for a `release`.")
    (row,) = led.rows(kind="ask")
    assert (row.data["child"], "quiet" in row.data) == ("WX-30", False)


def test_a_release_decision_with_no_hold_stays_on_the_page_and_names_its_row(tmp_path):
    pol, board, led = rules(tmp_path, CP_ROWS), Filing(started()), SQLiteLedger()
    a_pass(pol, led, board, 3, first=True)
    a_pass(pol, led, board, 4)
    assert board.filed == [] and asked(board) == []
    (row,) = led.rows(kind="ask")
    assert row.data["quiet"] is True
    assert list(led.transitions(row.id))[0].reason == (
        f"Waits for a `release` from {ANN}, {BO} on the stack's Inbox, not posted on the board (lifecycle.yml "
        "asks.reach: a release decision).")


def test_an_expedite_ask_and_work_of_the_class_expedite_reach_the_inbox(tmp_path):
    pol = rules(tmp_path, FOUR_ROWS)
    assert asks.reach(pol, release_ask("WX-1", urgent=True))[1]["why"] == "work filed as expedite"
    events = started()
    events[0] = filed("WX-1", 0, "a1", "Ready to release (impact C)", metadata={"class": "expedite"})
    board, led = Filing(events), SQLiteLedger()
    a_pass(pol, led, board, 3, first=True)
    ((ref, text, _),) = asked(board)
    assert ref == "WX-30" and text.startswith("ASK (release): Work on WX-1 waits for a `release`.")


def test_an_open_quiet_appetite_ask_from_before_asks_kept_their_hold_reaches_the_inbox_once_the_rows_change(tmp_path):
    """The live rows of STK-3289 and STK-3239: open, quiet, raised before an ask kept the hold it is for. The appetite's
    pass names the hold on them, and the pass after posts each once."""
    old = appetite_rules(tmp_path, quiet="[release]")
    b, led = Board(), SQLiteLedger()
    spent(b, old, led)
    (row,) = led.rows(kind="ask")
    row.data.pop("holds", None)
    led.put(row)
    d = tmp_path / ".mandately"
    life = d / "lifecycle.yml"
    life.write_text(life.read_text().replace("  quiet: [release]\n", "").replace(DEFAULT_ROW, CP_ROWS))
    pol = policy.load(d)
    appetite_run(pol, led, b, 5)
    appetite_run(pol, led, b, 6)
    assert len(release_asks(b)) == 1 and led.get(row.id).data["holds"] == holds(led)[0].event
    appetite_run(pol, led, b, 7)
    assert len(release_asks(b)) == 1


# --- the merge check's consent ask: blocks_merge (STK-3548, the change #1583 on 2026-11-15) -------------------------
def consent_check(pol, ref: str = "wexby/api#41") -> gate.Check:
    return gate._outside(ref, "WX-1", "wexby/api", ["src/billing.py"], pol)


def test_the_merge_checks_consent_ask_for_an_open_change_reaches_the_inbox(tmp_path):
    for reach, quiet, posted in ((CP_ROWS, None, True), (None, "[release]", False)):
        pol = rules(tmp_path / str(posted), reach, quiet)
        board, led = Filing(started()), SQLiteLedger()
        a_pass(pol, led, board, 1, first=True)
        change(led, "wexby/api#41", "WX-1", "2026-11-16T09:01:00")
        res = watch.PassResult()
        watch._check_asks([({"ref": "wexby/api#41", "issue": "WX-1"}, consent_check(pol))], {"wexby/api#41"},
                          board, pol, led, mins(2), res)
        (row,) = [r for r in led.rows(kind="ask") if r.data.get("change")]
        assert (row.data["merges"], bool(row.data.get("quiet"))) == ("wexby/api#41", not posted)
        assert (len(asked(board, "ASK (consent)")) == 1) is posted
        ask = asks.from_row(row)
        assert fact(pol, ask, led, "blocks_merge") is True
        change(led, "wexby/api#41", "WX-1", "2026-11-16T09:01:00", closed="2026-11-16T09:03:00")
        assert fact(pol, ask, led, "blocks_merge") is False


def test_a_consent_ask_from_before_asks_kept_their_change_reads_it_from_its_row(tmp_path):
    led = SQLiteLedger()
    request(led, "WX-1", "2026-11-16T09:00:00")
    change(led, "wexby/api#1583", "WX-1", "2026-11-16T09:01:00")
    pol = rules(tmp_path, CP_ROWS)
    ask = replace(consent_check(pol, "wexby/api#1583").ask, ref="WX-1")
    raised = Event("git", "check.ask", mins(2), "wexby/api#1583", asks.ASKER, id="check:wexby/api#1583:x")
    row = asks.opened(ask, raised, gate.CONSENT_RULE, asks.Posted(None, quiet=True, why="x"), mins(2), led,
                      {"change": "wexby/api#1583"})
    row.data.pop("merges", None)
    assert fact(pol, asks.from_row(row), led, "blocks_merge") is True


# --- the agent's ask, through the `ask` tool --------------------------------------------------------------------------
def tool_rules(tmp_path: Path, reach: str | None = None, quiet: str | None = None) -> policy.PolicySet:
    d = tmp_path / ".mandately"
    shutil.copytree(PACKS / "default", d)
    (d / "people.yml").write_text(f"owner: [{ANN}]\nroles:\n  release: [{ANN}]\n  go: [{ANN}]\n  ship: [{ANN}]\n"
                                  "agents: [multica-agent:a-claude, mandately@wexby.example]\n")
    return with_rows(d, reach, quiet)


def test_the_agent_tools_release_ask_reads_the_same_rows(tmp_path):
    """An agent's ask was an assignment and one comment on the control plane (agents/_ask.md:25-27, cp/asks.py:203-247):
    the `agent_ask` row posts it; rows without one keep its release on the page, and the tool says which row."""
    from test_ask_replies import RELEASE_ASK, tool_server
    from test_mcp import call, filed as filed_issues, posts, text
    s, fake = tool_server(tool_rules(tmp_path, CP_ROWS), SQLiteLedger())
    r = call(s, "ask", RELEASE_ASK)
    assert not r["isError"] and len(filed_issues(fake)) == 1 and len(posts(fake)) == 1, text(r)
    led = SQLiteLedger()
    s, fake = tool_server(tool_rules(tmp_path / "four", FOUR_ROWS), led)
    r = call(s, "ask", RELEASE_ASK)
    assert filed_issues(fake) == [] and posts(fake) == []
    assert text(r).startswith(f"Asked {ANN} on the stack's Inbox, not on the board: your rules keep this ask off it "
                              "(lifecycle.yml asks.reach: a release decision).")
    (row,) = led.rows(kind="ask")
    assert row.data["quiet"] is True and asks.facts(tool_rules(tmp_path / "f2", FOUR_ROWS), asks.from_row(row), led,
                                                    ["agent_ask"])["agent_ask"] is True


# --- the Reviewer's objection: `proposed` -----------------------------------------------------------------------------
def test_a_release_ask_after_the_reviewer_did_not_agree_reaches_the_inbox(tmp_path):
    """tools/release_guard.py:1305-1323: an objection or no answer in time asked the owner, assigned to him."""
    led = SQLiteLedger()
    request(led, "WX-5", "2026-11-14T22:00:00")
    word(led, "board:WX-5", "2026-11-14T23:24:33", selection.PROPOSED_HERE, "mandately", "bot", verdict="record")
    pol = rules(tmp_path, CP_ROWS)
    assert asks.reach(pol, release_ask("WX-5"), led)[1]["why"] == "the Reviewer did not agree"
    request(led, "WX-6", "2026-11-14T22:00:00")
    assert asks.reach(pol, release_ask("WX-6"), led)[1]["why"] == "a release decision"


# --- the operating team's own rows -----------------------------------------------------------------------------------
def test_the_operating_teams_rows_send_every_hold_merge_agent_and_declined_release_ask_to_the_inbox(tmp_path):
    private_pack()
    pol = intake_rules(tmp_path, OWN)
    assert pol.ask_quiet == () and [r["then"] for r in pol.ask_reach] == ["inbox"] * 5 + ["page", "inbox"]
    assert [r["when"] for r in pol.ask_reach] == [["expedite"], ["holds_work"], ["blocks_merge"], ["agent_ask"],
                                                   ["proposed"], ["needs_release"], []]
    led = SQLiteLedger()
    ask = stk_3326(led)
    assert asks.reach(pol, ask, led)[0] == "inbox"
    request(led, "WX-7", "2026-11-14T09:00:00")
    assert asks.reach(pol, release_ask("WX-7"), led)[0] == "page"


# --- a review past its rounds: the merge check holds its change for a person -------------------------------------------
def test_a_review_past_its_rounds_names_its_open_change_so_it_reaches_the_inbox(tmp_path):
    """agents/conductor.md:113: past two rounds of changes the Conductor asked the owner, an assigned ask
    (cp/asks.py:203-247). Mandately's own ask for it names the open change the merge check now holds for a person
    (core.gate), so `blocks_merge` holds and the control plane's rows post it; the old key keeps it on the page."""
    from test_merge_check import A, B, C, REF
    from test_review_check import Asking, connect, rounds
    from test_review_check import rules as review_rules
    from test_review_check import run as review_run
    for reach, quiet, posted in ((CP_ROWS, None, True), (None, "[release]", False)):
        pol = with_rows(review_rules(tmp_path / str(posted)), reach, quiet)
        board, led = Asking(), SQLiteLedger()
        repo, forge = connect()
        rounds(pol, led, board, repo, forge, [A, B, C])
        review_run(pol, led, board, repo, forge, 40)
        (row,) = [r for r in led.rows(kind="ask") if r.data["rule"].startswith("classes.review_rounds@")]
        assert (row.data["merges"], bool(row.data.get("quiet"))) == (REF, not posted)
        assert bool([t for _, t in board.posted if t.startswith("ASK (release): The review of WX-21")]) is posted
