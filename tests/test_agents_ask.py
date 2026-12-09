"""Agents on the board that differ from their files merged on main ask the owner to push them, once per episode
(STK-3326): a row of core.reactions, `{on: agents.differ, after_min: 20, ask: owner}`, ported from the control plane's
`agents` check (tools/hygiene.py:825-857 and 2003-2030, STK-1553). Before it, a merged change ran on the board's old
instructions for about 10 hours (STK-1410).

The real case, 2026-11-14: the operating team's change merged at 15:21:04Z and changed seven agents' files; the seven
then differed from main on the board, the owner pushed by hand at about 15:50Z, and Mandately asked nobody. Through
`watch.run_once` on test_ask_issues.py's board in memory, which files an ask issue, given the workspace's agents as
Multica's connection reads them, with the default pack, the row written here and the seven files in its agents/: WX-9
is the control issue, and the ask goes on its sub-issue, as the control plane's did."""
from __future__ import annotations

import dataclasses
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from conftest import format_4

from mandately.core import agents, control, engine, policy, watch
from mandately.core.events import Actor, Event
from mandately.core.ledger import SQLiteLedger
from mandately.core.policy import Writes
from test_ask_issues import ASK_MD, Filing
from test_ask_issues import rules as ask_rules
from test_intake import ANN

PUSH = "cd ~/team && mand agents push"
ROW = f"  agents: {{on: agents.differ, after_min: 20, ask: owner, details: '{PUSH}'}}\n"
CONTROL = "WX-9"
MERGED = datetime(2026, 11, 14, 15, 21, 4, tzinfo=timezone.utc)     # the change that changed the seven files
SEVEN = ("Builder Azure", "Chief of staff", "Conductor", "Lander", "Planner", "Runner", "Scout")
OLD = {n: f"You are {n}. Consent is read at the release.\n" for n in SEVEN}
NEW = {n: f"You are {n}. Consent is set at filing and agreed by the release.\n" for n in SEVEN}
WHAT = "Push the agent files merged on main to the board."
OWNER = Actor(ANN, "Ann", "person")


def at(n: float) -> datetime:
    return MERGED + timedelta(minutes=n)


class Agents(Filing):
    """test_ask_issues.py's board, with the workspace's agents as Multica's connection reads them (`agents`, each read
    counted), its skills (none), and an ask issue filed at the pass's own time; `refuse` refuses that many filings."""
    capabilities = Filing.capabilities | frozenset({"agents", "issues"})

    def __init__(self, events: list[Event], live: dict[str, str]) -> None:
        super().__init__(events)
        self.live, self.reads, self.refuse_filing, self.clock = dict(live), 0, 0, MERGED

    def agents(self) -> list[dict]:
        self.reads += 1
        return [{"id": f"a{i}", "actor": f"multica-agent:a{i}", "name": n, "instructions": text, "description": "",
                 "model": "", "skills": []} for i, (n, text) in enumerate(sorted(self.live.items()))]

    def skills(self) -> list[dict]:
        return []

    def file_issue(self, title, description, **kw):
        if self.refuse_filing:
            self.refuse_filing -= 1
            raise RuntimeError("503 from the board")
        key = super().file_issue(title, description, **kw)
        self.held[-1] = dataclasses.replace(self.held[-1], at=self.clock)
        return key


def write(d: Path, texts: dict[str, str]) -> None:
    folder = d / "agents"
    folder.mkdir(exist_ok=True)
    for name, text in texts.items():
        (folder / f"{name.lower().replace(' ', '-')}.md").write_text(f"---\nname: {name}\n---\n{text}")


def pol_with(tmp_path: Path, texts: dict[str, str], row: str = ROW) -> policy.PolicySet:
    """The default pack, Ann the owner, `row` in its `reactions:` and `texts` as its agents' files."""
    d = tmp_path / ".mandately-default"
    if not d.exists():
        ask_rules(tmp_path)
        life = d / "lifecycle.yml"
        life.write_text(format_4(life.read_text().replace("\nreactions:\n", "\nreactions:\n" + row, 1)))
    write(d, texts)
    return policy.load(d)


def pushed(led, texts: dict[str, str], n: float) -> None:
    """What `mand agents push` keeps on the ledger once the board took each agent's file (core.agents `pushed`)."""
    for i, (name, text) in enumerate(sorted(texts.items())):
        d = agents.parse(f"agents/{name}.md", f"---\nname: {name}\n---\n{text}")
        agents.pushed(d, f"multica-agent:a{i}", "0123456789ab", at(n), OWNER, led)


def control_issue() -> Event:
    return Event("board", "issue.created", at(-60), CONTROL, OWNER,
                 {"status": "backlog", "title": "Mandately control", "metadata": {}, "labels": [],
                  "first_line": "Ready to release (impact D)", "consent_block": "scope: api:src/x.py\nkeys: none"},
                 id="ctl")


def case(tmp_path: Path, row: str = ROW):
    """Before the merge: the seven files, the board and the ledger's last push all at the old instructions."""
    led = SQLiteLedger()
    pushed(led, OLD, -120)
    return pol_with(tmp_path, OLD, row), led, Agents([control_issue()], OLD)


def a_pass(pol, led, board, n: float, first: bool = False, writes: Writes | None = None) -> watch.PassResult:
    board.clock = at(n)
    return watch.run_once(pol, led, board, start=at(-65) if first else None, now=at(n), writes=writes,
                          control_issue=CONTROL)


def asked(board) -> list[tuple[str, str]]:
    return [(ref, text) for ref, text, _ in board.posted if text.startswith("ASK (")]


def records(led) -> list:
    return [t for t in led.transitions(f"board:{CONTROL}") if t.rule == "agents.asked"]


def reply(board, word: str, n: float, child: str = "WX-30") -> None:
    board.held.append(Event("board", "issue.comment", at(n), child, OWNER,
                            {"text": word, "parent": CONTROL, "metadata": ASK_MD, "title": f"{CONTROL} ask: {WHAT}"},
                            id=f"reply@{n}"))


def test_the_case_of_2026_11_14_asks_the_owner_once_20_minutes_after_the_merge(tmp_path):
    pol, led, board = case(tmp_path)
    a_pass(pol, led, board, -30, first=True)
    pol = pol_with(tmp_path, NEW)                       # the change merged: the watch reads the new files
    for n in (1, 11, 20):
        a_pass(pol, led, board, n)
    assert asked(board) == [] and board.filed == [] and records(led) == []
    a_pass(pol, led, board, 21)
    ((ref, said),) = asked(board)
    (child,) = board.filed
    assert (ref, child["parent"], child["assignee"], child["title"]) == ("WX-30", CONTROL, ANN,
                                                                        f"{CONTROL} ask: {WHAT}")
    assert said.startswith(
        f"ASK (done): {WHAT}\nOnly a person runs the push, and until then Builder Azure, Chief of staff, Conductor, "
        "Lander, Planner, Runner and Scout run on their old instructions. (lifecycle.yml reactions.agents)\n")
    assert "\n- `keep`: they keep their old instructions for now: say why\n" in said
    assert "\n- `done`: " in said and "Reply: `done` or `keep`." in said and "`hold`" not in said
    assert said.endswith(f"\n\nDetails: {PUSH}")
    (t,) = records(led)
    assert t.event == f"agents.differ@{at(1).isoformat()}"
    assert t.reason == ("Asked the owner to push the agent files merged on main: Builder Azure, Chief of staff, "
                        "Conductor, Lander, Planner, Runner and Scout differ from theirs on the board.")
    a_pass(pol, led, board, 22)
    restarted = Agents(list(board.held), board.live)
    a_pass(pol, led, restarted, 23)
    reply(restarted, "keep: the Planner is mid-review", 24)
    for n in (25, 45, 70):
        a_pass(pol, led, restarted, n)
    assert len(asked(board)) == 1 and asked(restarted) == [] and restarted.filed == [] and len(records(led)) == 1
    # `keep` is no command: it moves no lever and answers nothing, so the ask stays open until the agents match; it is
    # one of the ask's own replies, so it is no reply that answers nothing either: not kept on its row, nobody told
    # (core.asks `_takes_own`, STK-3326)
    assert control.levers(CONTROL, led).held is None and engine.held([f"board:{CONTROL}"], led, pol) is None
    (row,) = led.rows(kind="ask")
    assert row.state == "open" and row.data.get("heard") is None
    restarted.live = dict(NEW)                          # pushed by hand
    a_pass(pol, led, restarted, 91)
    assert led.get(row.id).state == "moved" and len(asked(board)) == 1 and asked(restarted) == []


def test_a_hold_on_the_asks_issue_closes_it_as_held_and_moves_no_lever(tmp_path):
    """`hold` is no reply the ask offers, and a command: said on the ask's issue it closes the ask as held (core.watch
    `_close`) and is carried nowhere else (core.engine `_change_alone`, STK-3326): the control issue is not held, and
    the lever that stops agents getting new work, which reads only a word said on the control issue itself
    (core.control `levers`), stays off."""
    pol, led, board = case(tmp_path)
    a_pass(pol, led, board, -30, first=True)
    pol = pol_with(tmp_path, NEW)
    a_pass(pol, led, board, 1)
    a_pass(pol, led, board, 21)
    reply(board, "hold", 24)
    for n in (25, 45, 70):
        a_pass(pol, led, board, n)
    assert len(asked(board)) == 1 and len(board.filed) == 1 and len(records(led)) == 1
    (row,) = led.rows(kind="ask")
    assert (row.state, row.outcome, row.data["by"]) == ("held", "hold", ANN)
    assert [t.rule for t in led.transitions(row.id) if t.to_state == "held"] == ["ask.hold"]
    assert control.levers(CONTROL, led).held is None
    assert engine.held([f"board:{CONTROL}"], led, pol) is None


@pytest.mark.parametrize("recorded", [True, False], ids=["mand agents push", "by hand on the board"])
def test_a_push_inside_the_20_minutes_asks_nothing_ever(tmp_path, recorded):
    pol, led, board = case(tmp_path)
    a_pass(pol, led, board, -30, first=True)
    pol = pol_with(tmp_path, NEW)
    a_pass(pol, led, board, 1)
    board.live = dict(NEW)
    if recorded:
        pushed(led, NEW, 10)
    for n in (11, 21, 41, 90):
        a_pass(pol, led, board, n)
    assert asked(board) == [] and records(led) == [] and list(led.rows(kind="ask")) == []


@pytest.mark.parametrize("recorded, closes", [(True, 30), (False, 41)], ids=["mand agents push", "by hand"])
def test_the_ask_closes_itself_once_the_agents_match_and_a_later_change_asks_anew(tmp_path, recorded, closes):
    """Pushed through `mand agents push`, the ledger says so on the next pass; by hand, the next read of the board, the
    row's 20 minutes after the one before."""
    pol, led, board = case(tmp_path)
    a_pass(pol, led, board, -30, first=True)
    pol = pol_with(tmp_path, NEW)
    a_pass(pol, led, board, 1)
    a_pass(pol, led, board, 21)
    board.live = dict(NEW)                              # the owner pushed at about 15:50Z
    if recorded:
        pushed(led, NEW, 29)
    for n in [m for m in (30, 35, 40) if m < closes]:
        a_pass(pol, led, board, n)
    assert [a.state for a in led.rows(kind="ask")] == ["open"]
    a_pass(pol, led, board, closes)
    (row,) = led.rows(kind="ask")
    assert row.state == "moved"
    assert [t.reason for t in led.transitions(row.id) if t.rule == "ask.moved"] == [
        "The agents on the board match their files merged on main, so nothing waits for the push."]
    pol = pol_with(tmp_path, {"Conductor": "You are Conductor. Plans come first.\n"})      # a later change
    a_pass(pol, led, board, 61)
    a_pass(pol, led, board, 81)
    assert len(asked(board)) == 2 and len(board.filed) == 2
    assert "until then Conductor runs on its old instructions." in asked(board)[1][1]
    assert [t.event for t in records(led)] == [f"agents.differ@{at(n).isoformat()}" for n in (1, 61)]


def test_the_board_is_read_only_when_a_file_changed_since_its_push_or_a_difference_stands(tmp_path):
    pol, led, board = case(tmp_path)
    for n in (-30, -20, -10, 0):                        # every file at its pushed version: nothing to read
        a_pass(pol, led, board, n, first=n == -30)
    assert board.reads == 0
    pol = pol_with(tmp_path, NEW)
    reads = {}
    for n in (1, 5, 10, 20, 21, 30, 41):
        a_pass(pol, led, board, n)
        reads[n] = board.reads
    assert reads == {1: 1, 5: 1, 10: 1, 20: 1, 21: 2, 30: 2, 41: 3}    # the change, then each 20 minutes it stands
    board.live = dict(NEW)                              # pushed by hand: the ledger does not know
    for n in (45, 61, 70, 100, 200):
        a_pass(pol, led, board, n)
    assert board.reads == 4                             # the read at 61 found them alike; nothing changed since


def test_a_team_that_never_pushed_with_mandately_reads_its_board_once_for_each_change(tmp_path):
    pol, led, board = case(tmp_path)
    led = SQLiteLedger()                                # no push on the ledger: every file is new to it
    for n in (-30, -20, -10):
        a_pass(pol, led, board, n, first=n == -30)
    assert board.reads == 1 and asked(board) == []


def test_with_the_asks_write_off_nothing_is_read_asked_or_recorded(tmp_path):
    off = Writes(intake=True, dispatch=True, timeouts=True, shipping=True)
    pol, led, board = case(tmp_path)
    a_pass(pol, led, board, -30, first=True, writes=off)
    pol = pol_with(tmp_path, NEW)
    for n in (1, 21, 41):
        a_pass(pol, led, board, n, writes=off)
    assert (board.reads, asked(board), records(led), list(led.rows(kind="ask"))) == (0, [], [], [])
    assert led.marks("agents.differ") == {}


def test_an_ask_the_board_refused_is_posted_on_the_next_pass_and_asked_once(tmp_path):
    pol, led, board = case(tmp_path)
    a_pass(pol, led, board, -30, first=True)
    pol = pol_with(tmp_path, NEW)
    a_pass(pol, led, board, 1)
    board.refuse_filing = 1
    res = a_pass(pol, led, board, 21)
    assert asked(board) == [] and [a.state for a in led.rows(kind="ask")] == ["unposted"]
    assert any("503 from the board" in line for line in res.unposted)
    a_pass(pol, led, board, 22)
    assert len(asked(board)) == 1 and [a.state for a in led.rows(kind="ask")] == ["open"] and len(records(led)) == 1


def test_without_the_row_nothing_is_read_or_asked(tmp_path):
    pol, led, board = case(tmp_path, row="")
    a_pass(pol, led, board, -30, first=True)
    pol = pol_with(tmp_path, NEW, row="")
    for n in (1, 21, 41):
        a_pass(pol, led, board, n)
    assert (board.reads, asked(board), records(led)) == (0, [], [])


def test_without_its_details_the_ask_points_at_the_stacks_agents_screen(tmp_path):
    pol, led, board = case(tmp_path, row="  agents: {on: agents.differ, after_min: 20, ask: owner}\n")
    a_pass(pol, led, board, -30, first=True)
    pol = pol_with(tmp_path, NEW)
    a_pass(pol, led, board, 1)
    a_pass(pol, led, board, 21)
    ((_, said),) = asked(board)
    assert said.endswith("\n\nDetails: On your stack's page, open Agents and press Push to the board on each agent "
                         "that differs, or run `mand agents push` in your repository.")


@pytest.mark.parametrize("row, says", [
    ("  x: {on: step.blocks, ask: person, details: run it}\n", "lifecycle.yml: reactions.x.details is for "
     "`on: agents.differ` alone: the text its ask shows under Details, such as the command that pushes your agents"),
    ("  x: {on: agents.differ, ask: owner, details: [run, it]}\n", "lifecycle.yml: reactions.x.details is for "
     "`on: agents.differ` alone: the text its ask shows under Details, such as the command that pushes your agents"),
    ("  x: {on: agents.differ, wake: Conductor}\n", "lifecycle.yml: reactions.x: `on: agents.differ` asks the owner, "
     "alone: give it `ask: owner`"),
])
def test_a_mistake_in_the_row_names_its_key(tmp_path, row, says):
    with pytest.raises(policy.PolicyError) as e:
        pol_with(tmp_path, OLD, row)
    assert str(e.value) == says


def test_the_row_loads_with_its_wait_and_details(tmp_path):
    (r,) = [r for r in pol_with(tmp_path, OLD).reactions if r.on == "agents.differ"]
    assert (r.key, r.after_min, r.ask, r.details) == ("reactions.agents", 20.0, "owner", PUSH)
