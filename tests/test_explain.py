"""STK-3053: explaining a difference. `mand explain` and the agents' `explain` tool record why the rows and the control
plane differed on an issue, through core.proposals `explain` (core.selection `explain` beneath it), and the widening on
evidence (STK-3002) then counts that difference as explained. The ledgers hold the comparisons as test_widening.py
makes them; the tool runs on test_mcp.py's recorded-shape Multica board, in the agent's run on WX-7."""
from __future__ import annotations

from pathlib import Path

import pytest

from mandately import cli
from mandately.cli import local
from mandately.core import engine, mcp, proposals, tools
from mandately.core.events import Event
from mandately.core.ledger import SQLiteLedger
from mandately.evidence import chain
from test_mcp import RUN, call, connect, posts, text, timeline
from test_widening import ANN, agreeing, compared, mins, rules

WHY = "The control plane read a release from before the board kept its stamp."


def explained(led: SQLiteLedger, issue: str) -> list:
    return [t for t in led.transitions(f"board:{issue}") if t.rule.endswith(".explained")]


# --- the core ---------------------------------------------------------------------------------------------------------
def test_one_difference_is_explained_once_and_the_widening_counts_it(tmp_path):
    pol, led = rules(tmp_path), SQLiteLedger()
    agreeing(led, 19)
    eid = compared(led, "WX-50", 30, "disagree")
    assert proposals.widenings(pol, led) == []
    (d,) = proposals.differences(led, "WX-50")
    assert (d.event, d.table, d.by) == (eid, "admission", None)

    done = proposals.explain(led, "wx-50", None, ANN, "person", WHY, mins(40))    # its one difference, unnamed
    assert (done.recorded, done.waiting, done.difference.by, done.difference.why) == (True, 0, ANN, WHY)
    (p,) = proposals.widenings(pol, led)
    assert (p.evidence.compared, p.evidence.explained, p.evidence.unexplained) == (20, [("WX-50", ANN, WHY)], [])

    again = proposals.explain(led, "WX-50", eid, "bob@wexby.example", "person", "Another reason.", mins(41))
    assert (again.recorded, again.difference.by) == (False, ANN)
    assert len(explained(led, "WX-50")) == 1 and chain.verify(led.chain()) == []


def test_the_difference_an_explanation_explains_is_its_data_s_never_read_from_its_event_id(tmp_path):
    """STK-3335: the explanation carries the comparison it explains as its data's `base`: the widening and the list of
    differences read the same once its own id says nothing, and on a ledger from before schema 4, whose data the step
    to 4 filled from the id."""
    from conftest import aged
    pol, led = rules(tmp_path), SQLiteLedger()
    agreeing(led, 19)
    eid = compared(led, "WX-50", 30, "disagree")
    proposals.explain(led, "WX-50", None, ANN, "person", WHY, mins(40))
    (t,) = explained(led, "WX-50")
    assert t.data == {"base": eid}

    def read(ledger) -> tuple:
        (d,) = proposals.differences(ledger, "WX-50")
        (p,) = proposals.widenings(pol, ledger)
        return (d.event, d.by, d.why), p.evidence.explained, p.evidence.unexplained
    want = ((eid, ANN, WHY), [("WX-50", ANN, WHY)], [])
    assert read(led) == want
    assert read(aged(led, tmp_path / "old.db")) == want
    led.db.execute("UPDATE transitions SET event = 'x:' || seq WHERE rule LIKE 'selection.%.explained'")
    assert read(led) == want


def test_an_agreement_an_empty_reason_and_an_unknown_event_are_refused(tmp_path):
    led = SQLiteLedger()
    compared(led, "WX-1", 1)
    with pytest.raises(ValueError, match="The watch judged no admission or class difference on WX-1"):
        proposals.explain(led, "WX-1", None, ANN, "person", WHY, mins(2))
    eid = compared(led, "WX-2", 2, "disagree")
    with pytest.raises(ValueError, match="Say why"):
        proposals.explain(led, "WX-2", eid, ANN, "person", "  ", mins(3))
    with pytest.raises(ValueError, match=f"WX-2:nothing is none of the differences .* Name one of these: {eid} "):
        proposals.explain(led, "WX-2", "WX-2:nothing", ANN, "person", WHY, mins(3))
    assert explained(led, "WX-1") == explained(led, "WX-2") == []


def test_only_a_difference_the_widening_counts_is_listed_or_explained(tmp_path):
    """The widening reads admission and class (proposals.DECISIONS): a difference under another selection table widens
    nothing, so it is neither listed nor explained, and the message that the widening counts it stays true."""
    pol, led = rules(tmp_path), SQLiteLedger()
    agreeing(led, 19)
    other = compared(led, "WX-50", 30, "disagree", table="auto_rule")
    assert proposals.differences(led, "WX-50") == []
    with pytest.raises(ValueError, match="The watch judged no admission or class difference on WX-50, and only those "):
        proposals.explain(led, "WX-50", None, ANN, "person", WHY, mins(31))
    with pytest.raises(ValueError, match="no admission or class difference on WX-50"):
        proposals.explain(led, "WX-50", other, ANN, "person", WHY, mins(31))
    assert explained(led, "WX-50") == []
    eid = compared(led, "WX-50", 32, "disagree")                  # an admission difference beside it is the one taken
    (d,) = proposals.differences(led, "WX-50")
    assert (d.event, d.table) == (eid, "admission")
    assert proposals.explain(led, "WX-50", None, ANN, "person", WHY, mins(33)).difference.event == eid


def test_several_differences_need_the_event_named(tmp_path):
    led = SQLiteLedger()
    first = compared(led, "WX-3", 1, "disagree")
    second = compared(led, "WX-3", 2, "disagree", table="class")
    with pytest.raises(ValueError, match=f"WX-3 holds 2 differences without an explanation. .*{first} .*{second} "):
        proposals.explain(led, "WX-3", None, ANN, "person", WHY, mins(3))
    done = proposals.explain(led, "WX-3", second, ANN, "person", WHY, mins(3))
    assert (done.recorded, done.difference.table, done.waiting) == (True, "class", 1)
    assert proposals.explain(led, "WX-3", None, ANN, "person", WHY, mins(4)).difference.event == first


# --- mand explain -----------------------------------------------------------------------------------------------------
def watched(tmp_path: Path) -> tuple[Path, Path, str]:
    """A repository with the widening's rules, and the watch's ledger in its state folder: 19 agreements and WX-50's
    one difference. The difference's event."""
    repo, state = tmp_path / "repo", tmp_path / "state"
    rules(repo)
    state.mkdir()
    led = SQLiteLedger(local.new_ledger_file(state / "ledger.db"))
    agreeing(led, 19)
    eid = compared(led, "WX-50", 30, "disagree")
    led.db.close()
    return repo, state, eid


def test_mand_explain_records_once_and_the_widening_counts_it(tmp_path, capsys):
    repo, state, eid = watched(tmp_path)
    args = ["-C", str(repo), "explain", "--unmerged", "--state", str(state), "--by", ANN]
    assert cli.main([*args, "WX-50", WHY]) == 0
    assert capsys.readouterr().out.strip() == (f"Recorded {ANN}'s explanation of the difference on WX-50 ({eid}, "
                                               "admission). The widening on evidence counts it as explained.")
    led = SQLiteLedger(state / "ledger.db")
    (t,) = explained(led, "WX-50")
    assert (t.actor, t.actor_type, t.reason, t.event) == (ANN, "person", WHY, f"{eid}#explained")
    (p,) = proposals.widenings(rules(repo), led)
    assert p.evidence.explained == [("WX-50", ANN, WHY)] and p.evidence.unexplained == []
    led.db.close()

    assert cli.main([*args, "WX-50", "Again.", "--event", eid]) == 0
    assert capsys.readouterr().out.strip() == (f"The difference on WX-50 ({eid}, admission) is explained already, by "
                                               f"{ANN}: {WHY} Nothing was recorded.")
    led = SQLiteLedger(state / "ledger.db")
    assert len(explained(led, "WX-50")) == 1 and chain.verify(led.chain()) == []


def test_mand_explain_refuses_an_agreement_an_empty_reason_and_no_ledger(tmp_path, capsys):
    repo, state, _ = watched(tmp_path)
    args = ["-C", str(repo), "explain", "--unmerged", "--state", str(state), "--by", ANN]
    assert cli.main([*args, "WX-1", WHY]) == 2
    assert capsys.readouterr().err.strip() == ("mand explain: The watch judged no admission or class difference on "
                                               "WX-1, and only those count for the widening on evidence. Nothing was "
                                               "recorded.")
    assert cli.main([*args, "WX-50", " "]) == 2
    assert "Say why the rows and your control plane differed." in capsys.readouterr().err
    led = SQLiteLedger(state / "ledger.db")
    assert explained(led, "WX-50") == []
    led.db.close()
    empty = tmp_path / "empty"
    assert cli.main(["-C", str(repo), "explain", "--unmerged", "--state", str(empty), "--by", ANN, "WX-50", WHY]) == 1
    assert "No ledger yet." in capsys.readouterr().err and not (empty / "ledger.db").exists()


# --- the explain tool -------------------------------------------------------------------------------------------------
def server(tmp_path: Path, led: SQLiteLedger | None, writes: bool = True, env: dict = RUN, fake: list | None = None
           ) -> mcp.Server:
    b, f = connect(timeline(), writes)
    if fake is not None:
        fake.append(f)
    ctx = tools.Context(policy=rules(tmp_path), board=b, env=env, repo="wexby/api", on=writes, ledger=led,
                        no_ledger=None if led else f"there is none in {tmp_path / 'state'}")
    return mcp.Server(tools.TOOLS, lambda: ctx, tools.INSTRUCTIONS, "0.0.0")


def test_the_explain_tool_records_once_and_the_widening_counts_it(tmp_path):
    led = SQLiteLedger()
    agreeing(led, 19)                                           # WX-7, the run's issue, among them: an agreement
    s = server(tmp_path, led)
    r = call(s, "explain", {"issue": "WX-7", "reason": WHY})
    assert r["isError"] and "The watch judged no admission or class difference on WX-7" in text(r)

    eid = compared(led, "WX-7", 30, "disagree")
    r = call(s, "explain", {"reason": WHY, "issue": "WX-7"})
    assert not r["isError"], text(r)
    assert text(r) == (f"Your explanation of the difference on WX-7 ({eid}) is on the ledger. The widening on evidence "
                       "counts it as explained.")
    (t,) = explained(led, "WX-7")
    assert (t.actor_type, t.reason) == ("agent", WHY) and r["structuredContent"]["by"] == t.actor
    (p,) = proposals.widenings(rules(tmp_path), led)
    assert p.evidence.explained == [("WX-7", t.actor, WHY)] and p.evidence.compared == 20

    r = call(s, "explain", {"issue": "WX-7", "reason": "Again.", "event": eid})
    assert not r["isError"] and r["structuredContent"]["recorded"] is False
    assert text(r) == f"The difference on WX-7 ({eid}) is explained already, by {t.actor}. Nothing was recorded."
    assert len(explained(led, "WX-7")) == 1


def test_the_explain_tool_needs_the_watchs_ledger_the_rules_on_a_reason_and_no_credential(tmp_path):
    led = SQLiteLedger()
    compared(led, "WX-7", 30, "disagree")
    r = call(server(tmp_path, None, env={}), "explain", {"issue": "WX-7", "reason": WHY})     # a person's session
    assert r["isError"] and text(r).startswith("`explain` records on the ledger `mand watch` keeps, and there is "
                                               "none in ")
    fake: list = []                             # an agent's run, in a container: sent to the watch (core.tools `_send`)
    r = call(server(tmp_path, None, fake=fake), "explain", {"issue": "WX-7", "reason": WHY})
    assert not r["isError"] and text(r).startswith("Sent to Mandately's watch on WX-7: this server holds no ledger")
    [sent] = posts(fake[0], "/api/issues/WX-7/comments")
    assert sent["content"].startswith("Sent to Mandately's watch through the `explain` tool: ")
    board, posted = connect(timeline())         # the watch's pass: it hears the run's comment and records it as its agent
    agent = board.current_run("WX-7", RUN)
    e = Event("board", "issue.comment", mins(31), "WX-7", agent, {"text": sent["content"]}, id="WX-7:sent")
    kept = SQLiteLedger()
    compared(kept, "WX-7", 30, "disagree")
    assert tools.heard(e, engine.apply(e, rules(tmp_path), kept), rules(tmp_path), kept)
    assert tools.answer(board, rules(tmp_path), kept, None, None, mins(32)) == []
    (t,) = explained(kept, "WX-7")
    assert (t.actor_type, t.reason) == ("agent", WHY)
    [said] = posts(posted, "/api/issues/WX-7/comments")
    assert said["content"].startswith("Mandately's watch ran claude's `explain` from the comment above. Your explanation "
                                      "of the difference on WX-7 (")
    r = call(server(tmp_path, led, writes=False), "explain", {"issue": "WX-7", "reason": WHY})
    assert text(r) == tools.OFF
    r = call(server(tmp_path, led), "explain", {"issue": "WX-7"})
    assert r["isError"]                                         # the schema: a reason is required
    r = call(server(tmp_path, led), "explain", {"issue": "WX-7", "reason": "token ghp_" + "a" * 36})
    assert r["isError"] and "looks like a credential" in text(r)
    assert explained(led, "WX-7") == []
