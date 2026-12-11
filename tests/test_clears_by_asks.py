"""What clears each kind of finding about asks, admissions, the board's agents, lands and refusals (STK-5364): the
default pack's rows `repeated_asks`, `ask_issues`, `stale_asks`, `asked_again`, `held_admissions`, `agents_differ`,
`unpushed_lands` and `refused`, each act of their `clears_by` proven on a made ledger the watch finds the kind on, by
tests/test_clears_by.py's `proves`: the doctor sorts it through the `heal` tool, a wake's role makes the one move on
the board the wake asks of it, a `run` is its job as the stack runs it, and the next pass finds nothing of the kind on
that subject.

A `look again` drops a read Mandately keeps, so what the next pass reads again is the board (`Case.then` of that act).
It clears `agents_differ` only where the board's copy was made to match the file on main by an edit the ledger keeps no
push of, so only a read of the board sees it; the `agents` row reads it again by itself `after_min` (20 minutes) after
its last read, and after `mand agents push` the next pass clears it with no act at all. Each case is built for its act,
so the act has something to do. The acts these rows named that clear nothing are out of them, and the tool refuses
each (`REFUSED`). Every name and time here is made up for the test."""
from __future__ import annotations

import pytest

from mandately.core import agents, asks, control, lander, policy, reactions, roles, watch
from mandately.core.events import Actor
from mandately.core.ledger import Row
from test_afterlift import CONDUCTOR
from test_clears_by import NOW, Board, Case, move, pairs, proves, refuses, start
from test_filing import work
from test_heals import CONTROL, issue
from test_doctor import MEDIC
from test_intake import ANN, BO, ev, mins

QUESTION = {"needs": "decide", "shape": {"what": "Ship the copy as it is?"}}
SHA = "18c281ec" * 5


def ask(led, rid: str, on: str, at: float, closed: float | None = None, **data) -> Row:
    """An ask on issue `on`, opened at minute `at`, answered at minute `closed` when given."""
    row = Row(id=rid, kind="ask", state="answered" if closed is not None else "open", opened=mins(at),
              updated=mins(closed if closed is not None else at), closed=mins(closed) if closed is not None else None,
              outcome="yes" if closed is not None else None, owner=str(data.get("needs") or ""),
              refs=[f"board:{on}", *([f"board:{data['child']}"] if data.get("child") else [])], data=data)
    led.put(row)
    return row


def granted(tmp_path, line: str, lifecycle: dict[str, str] | None = None):
    """`start`, with `line` as the doctor Medic's standing consent in people.yml: (the rules, the register, the ledger,
    the board)."""
    _, _, led, _ = start(tmp_path, lifecycle)
    d = tmp_path / ".mandately-default"
    (d / "people.yml").write_text((d / "people.yml").read_text() + f'consent:\n  {MEDIC.id}:\n    - "{line}"\n')
    pol, reg = policy.load(d), roles.load(d)
    return pol, reg, led, Board(pol, led)


# --- the cases, by default row ----------------------------------------------------------------------------------------
def repeated_asks(tmp_path, act: str) -> Case:
    """WX-1 asked the same question twice, two hours and one hour ago, each ask on an issue of its own, both open."""
    pol, reg, led, board = start(tmp_path)
    for key in ("WX-1", "WX-11", "WX-12"):
        issue(led, key, metadata={})
    ask(led, "board:WX-1/asks/e1", "WX-1", NOW - 120, child="WX-11", **QUESTION)
    ask(led, "board:WX-1/asks/e2", "WX-1", NOW - 60, child="WX-12", **QUESTION)
    return Case(pol, reg, led, board, "repeated_asks", "board:WX-1")


def ask_issues(tmp_path, act: str) -> Case:
    """WX-1's ask was answered an hour ago, and its own issue WX-11 is still open."""
    pol, reg, led, board = start(tmp_path)
    for key in ("WX-1", "WX-11"):
        issue(led, key, metadata={})
    ask(led, "board:WX-1/asks/e1", "WX-1", NOW - 180, NOW - 60, child="WX-11", by=ANN, **QUESTION)
    return Case(pol, reg, led, board, "ask_issues", "board:WX-11")


def stale_asks(tmp_path, act: str) -> Case:
    """An open ask to Ann on WX-1, raised two hours ago; WX-1 closed an hour ago."""
    pol, reg, led, board = start(tmp_path)
    issue(led, "WX-1", metadata={})
    ask(led, "board:WX-1/asks/e1", "WX-1", NOW - 120, who=[ANN], **QUESTION)
    move(pol, led, "WX-1", "done", mins(NOW - 60))
    return Case(pol, reg, led, board, "stale_asks", "board:WX-1/asks/e1", issue="WX-1")


def asked_again(tmp_path, act: str) -> Case:
    """Ann answered WX-8's question five hours ago, and WX-8 asks it again on its own issue WX-80, open two hours."""
    pol, reg, led, board = start(tmp_path)
    for key in ("WX-8", "WX-80"):
        issue(led, key, metadata={})
    ask(led, "board:WX-8/asks/e1", "WX-8", NOW - 360, NOW - 300, by=ANN, **QUESTION)
    ask(led, "board:WX-8/asks/e2", "WX-8", NOW - 120, child="WX-80", **QUESTION)
    return Case(pol, reg, led, board, "asked_again", "board:WX-8",
                says={"wake Conductor": "Ann answered this question on WX-8 five hours ago. Cancel the ask's issue "
                                        "WX-80, quoting her answer."},
                then={"wake Conductor": lambda: (move(pol, led, "WX-80", "cancelled", mins(NOW + 1), CONDUCTOR),
                                                 asks.closed_on_board(pol, led, mins(NOW + 1)))})


def held_admissions(tmp_path, act: str) -> Case:
    """WX-7, released, is held at its admission two hours: the row `A4: not released` needs whether it is released,
    which Mandately cannot read, as it does not know who filed it (STK-2986). The watch read WX-7 from the board
    once."""
    pol, reg, led, board = start(tmp_path)
    issue(led, "WX-7", metadata={}, start_date=None, route={"kind": "request", "start": "release"},
          admission={"verdict": "not_compared", "why": "A4: not released", "table": "admission",
                     "unknown": ["released"], "at": mins(NOW - 120).isoformat()})
    led.set_mark(f"{watch.READ}WX-7", mins(NOW - 180).isoformat())
    return Case(pol, reg, led, board, "held_admissions", "board:WX-7",
                says={"wake Conductor": "WX-7 waits at its admission: the row `A4: not released` needs who filed it, "
                                        "which Mandately cannot read. Ask Bo to say `release` on it."},
                # the Conductor's one move: no agent may release it, so it records the wait on Bo's word
                then={"wake Conductor": lambda: board.set_metadata("WX-7", {"waiting_on": f"{BO}'s `release`"})})


OLD = "You are Builder. Consent is read at the release.\n"
NEW = "You are Builder. Consent is set at filing and agreed by the release.\n"
AGENTS_ROW = "  # agents: {when: [agents_differ], then: ask owner, why: the board's agents differ from their files, " \
             "after_min: 20}"


class Agents(Board):
    """The board, with the workspace's agents as the board connection reads them (`agents`), and no skills."""
    capabilities = Board.capabilities | frozenset({"agents"})

    def __init__(self, pol, led, text: str) -> None:
        super().__init__(pol, led)
        self.text = text

    def agents(self) -> list[dict]:
        return [{"id": "a0", "actor": "multica-agent:a0", "name": "Builder", "instructions": self.text,
                 "description": "", "model": "", "skills": []}]

    def skills(self) -> list[dict]:
        return []


def agents_differ(tmp_path, act: str) -> Case:
    """Builder's file on main changed after its last push: the board runs on its old instructions, as lifecycle.yml's
    `agents` row read 30 minutes ago."""
    line = "action: heal agents_push on agents_differ"
    pol, reg, led, _ = granted(tmp_path, line, {AGENTS_ROW: AGENTS_ROW.replace("# ", "", 1)})
    d = tmp_path / ".mandately-default"
    (d / "agents").mkdir(exist_ok=True)
    (d / "agents" / "builder.md").write_text(f"---\nname: Builder\n---\n{NEW}")
    pol, reg = policy.load(d), roles.load(d)
    agents.pushed(agents.parse("agents/Builder.md", f"---\nname: Builder\n---\n{OLD}"), "multica-agent:a0",
                  "0123456789ab", mins(NOW - 300), Actor(ANN, "Ann", "person"), led)
    board = Agents(pol, led, OLD)
    row = next(r for r in pol.reactions if r.on == "agents.differ")

    def read(n: float) -> None:
        """The `agents` row's reading in the watch's pass at minute `n` (core.reactions `_differs`)."""
        x = reactions._Pass(board, pol, led, reg, mins(n), control.Levers(), CONTROL, None, None, None, None)
        reactions._differs(row, x)

    def push() -> None:
        """`mand agents push`: the board takes the file on main, kept on the ledger (core.agents `pushed`)."""
        board.text = NEW
        agents.pushed(agents.parse("agents/Builder.md", f"---\nname: Builder\n---\n{NEW}"), "multica-agent:a0",
                      "0123456789ab", mins(NOW + 1), MEDIC, led)
        read(NOW + 1)

    read(NOW - 30)
    if act == "look again":
        board.text = NEW                    # the board's copy edited to match, with no push on the ledger
    return Case(pol, reg, led, board, "agents_differ", "", then={"look again": lambda: read(NOW + 1),
                                                                "run agents_push": push})


def unpushed_lands(tmp_path, act: str) -> Case:
    """WX-3's passed commit in wexby/api, which the git connection may not push: a person was asked to land it an hour
    ago."""
    pol, reg, led, board = granted(tmp_path, "action: heal land_push on unpushed_lands")
    issue(led, "WX-3", metadata={}, **{lander.UNPERMITTED: {"wexby/api": {"sha": SHA,
                                                                          "at": mins(NOW - 60).isoformat()}}})
    return Case(pol, reg, led, board, "unpushed_lands", "board:WX-3",
                then={"run land_push": lambda: lander._pushed(led.get("board:WX-3"), "WX-3", SHA, "wexby/api", led,
                                                              mins(NOW + 1))})


def refused(tmp_path, act: str) -> Case:
    """Bo's `release` of WX-1, filed without its playbook, was refused 50 minutes ago and kept: it takes effect once the
    filing lacks nothing (core.intake `_kept`, STK-4739)."""
    pol, reg, led, board = start(tmp_path)
    board.held.extend([work("WX-1", NOW - 60, "a1", metadata={"playbook": None, "impact": "C"}),
                       ev("issue.comment", NOW - 50, "WX-1", "c1", Actor(BO, "Bo"), text="release")])
    for n, first in ((NOW - 62, mins(NOW - 65)), (NOW - 40, None)):    # the first pass reads nothing: the filing
        watch.run_once(pol, led, board, start=first, now=mins(n), roles=reg, control_issue=CONTROL)   # is checked

    def playbook() -> None:
        """The Conductor sets WX-1's playbook on the board, and the watch's next pass reads the edit."""
        board.held.append(work("WX-1", NOW + 1, "a2", kind="issue.edited", action="metadata_updated",
                               metadata={"impact": "C"}))
        watch.run_once(pol, led, board, now=mins(NOW + 1.5), roles=reg, control_issue=CONTROL)
    return Case(pol, reg, led, board, "refused", "board:WX-1",
                says={"wake Conductor": "Bo's `release` of WX-1 was refused for its playbook alone, and is kept. Set "
                                        "its playbook: the release then takes effect."},
                then={"wake Conductor": playbook})


CASES = {"repeated_asks": repeated_asks, "ask_issues": ask_issues, "stale_asks": stale_asks,
         "asked_again": asked_again, "held_admissions": held_admissions, "agents_differ": agents_differ,
         "unpushed_lands": unpushed_lands, "refused": refused}


# what these rows named that clears nothing (STK-5364), and why
REFUSED = {("repeated_asks", "close ask"): "its subject is the issue, not an ask, and its asks are open, which "
                                           "`close ask` never closes (health.py `_repeated_asks`)",
           ("asked_again", "close ask"): "it finds open asks only, and `close ask` acts on an ask that closed",
           ("held_admissions", "look again"): "the admission's verdict is dispatch's record, never a read of the "
                                              "board (dispatch.py `_record`)",
           ("held_admissions", "wake Conductor"): "the fact the selection row needs is one no agent's move on the "
                                                  "board gives: a person's `release`, or a change of the row"}


@pytest.mark.parametrize("by,act", pairs(CASES))
def test_each_act_its_row_names_clears_its_ask_admission_agent_land_or_refusal_finding(tmp_path, by, act):
    proves(CASES[by](tmp_path, act), by, act)


@pytest.mark.parametrize("by,act", sorted(REFUSED))
def test_each_act_that_cleared_nothing_is_out_of_its_row_and_refused(tmp_path, by, act):
    refuses(CASES[by](tmp_path, act), by, act)
