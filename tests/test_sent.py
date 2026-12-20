"""A call made where the server holds no ledger (STK-4971): an agent's run never holds the watch's ledger, its container
reaching the board alone, so the tools whose record is that ledger (core.tools KEPT: `explain`, `heal`, `rerun`) post
the call on the issue (`_send`), and the watch's pass keeps it as it records the comment (`heard`) and runs it as that
agent with its own ledger and board (`answer`), the way it records what `ask`, `review` and `plan` post.

The class: every tool, called from an agent's run with no ledger, as a container runs it, on a Multica board in memory;
then the doctor's `heal`, `wait` and `person`, sent from its run and sorted by the watch, on test_doctor.py's made team.
Every name and time here is made up for the test."""
from __future__ import annotations

import json
from dataclasses import replace

import pytest

from mandately.core import engine, mcp, tools, watch
from mandately.core import roles as core_roles
from mandately.core.events import Actor
from test_doctor import MEDIC, Clinic, sorts, team, went_on
from test_heals import CONTROL, issue, ledger
from test_intake import ANN, ev, mins
from test_mcp import GOOD_ASK, RUN, call, connect, posts, text, timeline
from test_mcp import pol  # noqa: F401 - the fixture: the default pack, Ann the owner, the run's agent

WHERE = "there is none in /home/agent/.local/share/mandately/wexby-api"     # what `mand mcp` finds in a container
ARGS = {"brief": {"issue": "WX-7"},
        "bounds": {"issue": "WX-7", "paths": ["src/login.py"]},
        "ask": GOOD_ASK,
        "step": {"issue": "WX-7", "do": "Sign in to the store's console."},
        "note": {"issue": "WX-7", "summary": "Mirrored the login page."},
        "propose": {"issue": "WX-7", "path": "docs/login.md", "text": "The login page.", "why": "It moved."},
        "inbox": {},
        "review": {"issue": "WX-7", "sha": "a" * 40, "verdict": "pass"},
        "plan": {"issue": "WX-7"},
        "explain": {"issue": "WX-7", "reason": "The release came before the board kept its stamp."},
        "heal": {"issue": "WX-7", "sort": "wait", "says": "the next daily copy of the ledger"},
        "rerun": {"issue": "WX-7"}}
READS = ("inbox",)          # reads the watch's ledger and writes nothing: no record to send, so it says it has none
NO_LEDGER = "the ledger `mand watch` keeps"


def test_every_tool_works_from_an_agents_run_with_no_ledger_and_each_kept_one_sends_its_call(pol):  # noqa: F811
    assert set(ARGS) == {t.name for t in tools.TOOLS}, "a new tool: give it a call here, and say what it needs"
    assert set(tools.KEPT) <= set(ARGS) and not set(tools.KEPT) & set(READS)
    for t in tools.TOOLS:
        board, fake = connect(timeline())
        agent = board.current_run("WX-7", RUN)
        reg = [replace(r, agent=agent.name) if r.name == "Doctor" else r for r in core_roles.pack()]
        ctx = tools.Context(policy=pol, board=board, env=RUN, repo="wexby/api", on=True, roles=reg, ledger=None,
                            no_ledger=WHERE)
        r = call(mcp.Server(tools.TOOLS, lambda: ctx, tools.INSTRUCTIONS, "0.0.0"), t.name, ARGS[t.name])
        if t.name in READS:
            assert r["isError"] and NO_LEDGER in text(r), (t.name, text(r))
            continue
        assert NO_LEDGER not in text(r) and WHERE not in text(r), (t.name, text(r))
        if t.name in tools.KEPT:
            assert not r["isError"] and text(r).startswith("Sent to Mandately's watch on WX-7: "), (t.name, text(r))
            [sent] = posts(fake, "/api/issues/WX-7/comments")
            e = ev("issue.comment", 30, "WX-7", f"WX-7:{t.name}", who=agent, text=sent["content"])
            led = ledger()
            assert tools.heard(e, engine.apply(e, pol, led), pol, led)
            [kept] = led.marks(tools.SENT_MARK).values()
            call_ = json.loads(kept)
            assert (call_["tool"], call_["issue"], json.loads(call_["call"])) == (
                t.name, "WX-7", {k: v for k, v in ARGS[t.name].items() if k != "issue"})


def test_a_session_a_person_started_with_no_ledger_is_refused_as_before(pol):  # noqa: F811
    for name in tools.KEPT:
        board, fake = connect(timeline())
        reg = [replace(r, agent=None) if r.name == "Doctor" else r for r in core_roles.pack()]
        ctx = tools.Context(policy=pol, board=board, env={}, repo="wexby/api", on=True, roles=reg, no_ledger=WHERE)
        r = call(mcp.Server(tools.TOOLS, lambda: ctx, tools.INSTRUCTIONS, "0.0.0"), name, ARGS[name])
        assert r["isError"] and not posts(fake, "/api/issues/WX-7/comments"), (name, text(r))
        assert name == "heal" or text(r) == (f"`{name}` records on {NO_LEDGER}, and {WHERE}. It works where the watch "
                                             "keeps its ledger, or with `mand mcp --state` set to that folder. Nothing "
                                             "was recorded."), (name, text(r))


# --- the doctor's heal, sent ------------------------------------------------------------------------------------------
def container(pol, reg, board):
    """The doctor's run as Multica's daemon starts it in the agents' container: no ledger, the board alone."""
    return tools.Context(policy=pol, board=board, env={}, on=True, ledger=None, roles=reg, control=CONTROL,
                         no_ledger=WHERE)


def send(pol, reg, board, **args):
    return next(t for t in tools.TOOLS if t.name == "heal").run(container(pol, reg, board), args)


def heard(pol, led, board, n: float, who: Actor = MEDIC, **data) -> bool:
    """The comment the doctor's run posted last, recorded by the watch's pass at minute `n`."""
    ref, said, _ = board.posted[-1]
    e = ev("issue.comment", n, ref, f"{ref}:c{n}", who=who, text=said, **data)
    return tools.heard(e, engine.apply(e, pol, led), pol, led)


@pytest.mark.parametrize("sort,says,did,meta", [
    ("wait", "WX-4, the next daily copy of the ledger, at 00:00 UTC",
     "Recorded what WX-1 waits on, in its `waiting_on` mark: closed WX-4: WX-4, the next daily copy of the ledger, at "
     "00:00 UTC", [("WX-1", {"waiting_on": "closed WX-4: WX-4, the next daily copy of the ledger, at 00:00 UTC"})]),
    ("person", "Ann must point the doctor at the watch's ledger",
     "Doctor sorted `cracks` as a person's piece: Ann must point the doctor at the watch's ledger. It goes to the "
     "owner in the next digest.", []),
])
def test_the_doctors_heal_from_a_run_with_no_ledger_is_sent_and_the_watch_sorts_it_as_the_doctor(tmp_path, sort, says,
                                                                                                 did, meta):
    pol, reg = team(tmp_path)
    led, board = ledger(), Clinic()
    issue(led, "WX-1", metadata={})
    rid = went_on(pol, reg, led, board, "cracks", "WX-1")
    r = send(pol, reg, board, issue="WX-1", sort=sort, says=says)
    assert not r.error and r.text.startswith("Sent to Mandately's watch on WX-1: this server holds no ledger, so the "
                                             "watch runs your `heal` on its next pass, as you,"), r.text
    assert sorts(led, rid) == [] and board.meta == []                       # nothing recorded from the run itself
    [(ref, said, mention)] = board.posted
    assert (ref, mention) == ("WX-1", []) and said.startswith(tools.SENT.format(tool="heal"))
    assert heard(pol, led, board, 12)
    assert tools.answer(board, pol, led, reg, CONTROL, mins(13)) == []
    [t] = sorts(led, rid)
    assert (t.actor, t.actor_type, t.data["sort"], t.data["says"]) == (MEDIC.id, "agent", sort, says)
    assert board.meta == meta
    assert board.posted[-1] == ("WX-1", f"Mandately's watch ran Medic's `heal` from the comment above. {did}", [])
    assert led.marks(tools.SENT_MARK) == {}
    assert tools.answer(board, pol, led, reg, CONTROL, mins(14)) == [] and len(board.posted) == 2   # once


def test_the_same_shape_from_a_person_or_edited_counts_for_nothing(tmp_path):
    pol, reg = team(tmp_path)
    led, board = ledger(), Clinic()
    issue(led, "WX-1", metadata={})
    rid = went_on(pol, reg, led, board, "cracks", "WX-1")
    send(pol, reg, board, issue="WX-1", sort="wait", says="Ann's copy")
    assert not heard(pol, led, board, 12, who=Actor(ANN, "Ann", "person"))
    assert not heard(pol, led, board, 13, edited=True)
    leaked = json.dumps({"sort": "person", "says": "token ghp_" + "a" * 36})     # past the tool, which refuses one
    board.posted.append(("WX-1", f"{tools.SENT.format(tool='heal')}\n\n```json\n{leaked}\n```", []))
    assert not heard(pol, led, board, 14) and led.marks(tools.SENT_MARK) == {}
    board.posted.pop()
    assert tools.answer(board, pol, led, reg, CONTROL, mins(15)) == []
    assert sorts(led, rid) == [] and board.meta == [] and len(board.posted) == 1


def test_a_write_the_board_refused_waits_for_the_next_pass_and_a_refusal_is_said_once(tmp_path):
    pol, reg = team(tmp_path)
    led, board = ledger(), Clinic()
    issue(led, "WX-1", metadata={})
    issue(led, "WX-2", metadata={"waiting_on": "WX-4 to land"})
    one, two = went_on(pol, reg, led, board, "cracks", "WX-1"), went_on(pol, reg, led, board, "cracks", "WX-2", 2)
    send(pol, reg, board, issue="WX-1", sort="wait", says="answered WX-4: Ann's copy")
    assert heard(pol, led, board, 12)
    board.refusals = 1                                                      # the board refuses the mark once
    assert tools.answer(board, pol, led, reg, CONTROL, mins(13)) == [] and len(board.posted) == 1
    assert sorts(led, one) == [] and len(led.marks(tools.SENT_MARK)) == 1   # kept: tried again on the next pass
    assert tools.answer(board, pol, led, reg, CONTROL, mins(14)) == []
    assert len(sorts(led, one)) == 1 and board.meta == [("WX-1", {"waiting_on": "answered WX-4: Ann's copy"})]
    send(pol, reg, board, issue="WX-2", sort="upkeep", act="look again", says="A cached miss.")
    assert heard(pol, led, board, 15)
    assert tools.answer(board, pol, led, reg, CONTROL, mins(16)) == []
    assert board.posted[-1][1] == ("Mandately's watch ran Medic's `heal` from the comment above. Refused, nothing "
                                   "changed: `look again` is not yours to do on `cracks`: its row `crack` lets a role "
                                   "do `set date` and `wake Conductor`. Sort it `wait`, `person` or `defect` "
                                   "instead.")
    assert sorts(led, two) == [] and led.marks(tools.SENT_MARK) == {}


def test_the_watchs_pass_hears_the_sent_call_and_sorts_the_finding(tmp_path):
    pol, reg = team(tmp_path)
    led, board = ledger(), Clinic()
    issue(led, "WX-1", metadata={})
    rid = went_on(pol, reg, led, board, "cracks", "WX-1")
    send(pol, reg, board, issue="WX-1", sort="wait", says="WX-4, the next daily copy of the ledger")
    board.said(ev("issue.comment", 12, "WX-1", "WX-1:sent", who=MEDIC, text=board.posted[-1][1]))
    watch.run_once(pol, led, board, start=mins(11), now=mins(14), roles=reg, control_issue=CONTROL)
    [t] = sorts(led, rid)
    assert (t.actor, t.data["sort"]) == (MEDIC.id, "wait")
    assert ("WX-1", {"waiting_on": "closed WX-4: WX-4, the next daily copy of the ledger"}) in board.meta
    assert any(said.startswith("Mandately's watch ran Medic's `heal` from the comment above. Recorded what WX-1 "
                               "waits on") for _, said, _ in board.posted)
    assert led.marks(tools.SENT_MARK) == {}                                 # run once: nothing waits
