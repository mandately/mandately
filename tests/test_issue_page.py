"""The issue page (STK-2980; UI3, boards 17 and 25): one issue as the ledger holds it (core.issues), its lineage as one
tree, an open ask answered in place, your words as buttons, its runs and cost, reviews, the pull request and where a go
counts, the timeline for the issue or its lineage, and the trail to export; and oversight hours from their stated rule
(core.metrics `oversight`).

The lineage, as the watch records it: WX-1, a request in the project Launch, released by Ann; under it WX-2, a build
the Builder works on (a run of 41 minutes), with the Builder's ask to widen its consent, two pull requests (wexby/api#4
names WX-2 by its branch, wexby/api#5 only in its description) and the Reviewer's request for changes; and WX-3, a
second build."""
from __future__ import annotations

import dataclasses
import json
import re
import shutil
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit

import pytest

from mandately.cli import admin, signin
from mandately.core import asks, engine, issues, metrics, policy, watch, words
from mandately.core.events import Actor, Event
from mandately.core.ledger import Row, SQLiteLedger
from mandately.evidence import chain
from conftest import FakeBoard

ANN = Actor("ann@wexby.test", "Ann Smith")
BO = Actor("bo@wexby.test", "Bo Lind")
BUILDER = Actor("builder@wexby.test", "Builder", "agent")
REVIEWER = Actor("reviewer@wexby.test", "Reviewer", "agent")
SHA = "4c1d9e0" + "0" * 33
# issue.js time(): a stamp of another day than the browser's today carries its date, so a word said at 23:59Z and
# read after midnight shows "13 November, 23:59" (STK-3520)
AT = r"(?:\d{1,2} [A-Z][a-z]+, )?\d\d:\d\d"
ASK = ("ASK (decide): Widen WX-2's consent by deploy/compose.yml?\nWhy yours: the file is outside its consent.\n\n"
       "Options:\n- `widen`: the Builder changes it (recommended)\n- `keep it out`: the Builder finds another way\n\n"
       "If no answer: kept out.\nReply: `widen` or `keep it out`.\n\n" + asks.TOOL_MARK)
PEOPLE = """\
format: 1
owner: [ann@wexby.test]
roles:
  release: [bo]
  go: [bo]
  ship: []
agents: [builder@wexby.test, reviewer@wexby.test]
aliases:
  bo@wexby.test: bo
"""


class Quiet(FakeBoard):
    """A board for the watch's pass that has nothing new and takes no write: the pass reads only the page's words."""
    name, writes = "multica", False


def lineage(pol: policy.PolicySet, led: SQLiteLedger, t0: datetime) -> SQLiteLedger:
    """The lineage above, recorded as the watch records it: each event through the engine, then the ask's tracking."""
    pol = dataclasses.replace(pol, reviewers=("reviewer@wexby.test",))
    n = [0]

    def rec(kind, m, ref, actor=ANN, source="board", **data):
        n[0] += 1
        e = Event(source, kind, t0 + timedelta(minutes=m), ref, actor, data, id=f"e{n[0]}")
        t = engine.apply(e, pol, led)
        asks.track(e, t, pol, led)

    rec("issue.created", 0, "WX-1", title="Setting Mandately up from nothing", project="Launch", impact="C")
    rec("issue.comment", 5, "WX-1", text="release")
    rec("issue.created", 10, "WX-2", BUILDER, title="Rehearsal fixes", parent="WX-1", project="Launch", impact="C",
        metadata={"kind": "defect", "playbook": "change"})
    rec("issue.created", 11, "WX-3", BUILDER, title="The rehearsal from nothing", parent="WX-1", project="Launch")
    rec("run.started", 20, "WX-2/runs/t1", BUILDER, job_id="t1", request="WX-2", agent="builder@wexby.test")
    rec("run.finished", 61, "WX-2/runs/t1", BUILDER, job_id="t1", request="WX-2", agent="builder@wexby.test",
        outcome="ok", minutes=41, usage=[{"model": "claude-opus-5-5", "input_tokens": 1000, "output_tokens": 200}])
    rec("issue.comment", 62, "WX-2", BUILDER, text=ASK)
    rec("pr.opened", 63, "wexby/api#4", BUILDER, "git", repo="wexby/api", number=4, title="Rehearsal fixes",
        branch="agent/builder/wx-2", issue="WX-2", issue_from="branch", paths=["app/a.py"],
        author="builder@wexby.test", author_type="agent", head_sha=SHA)
    rec("pr.opened", 64, "wexby/api#5", BUILDER, "git", repo="wexby/api", number=5, title="Tidy the docs",
        issue="WX-2", issue_from="body", paths=["docs/a.md"], author="builder@wexby.test", author_type="agent")
    rec("issue.comment", 70, "WX-2", REVIEWER, text=f"Review asks for changes at {SHA}")
    return led


@pytest.fixture
def pol(tmp_path) -> policy.PolicySet:
    d = tmp_path / ".mandately"
    shutil.copytree(policy.DEFAULT_PACK, d)
    (d / "people.yml").write_text(PEOPLE)
    return policy.load(d)


T0 = datetime(2026, 11, 23, 9, tzinfo=timezone.utc)


# --- the page's reading of the ledger ----------------------------------------------------------------------------------
def test_the_lineage_is_one_tree_from_the_project_down_with_asks_reviews_and_pull_requests(pol):
    led = lineage(pol, SQLiteLedger(), T0)
    for key in ("WX-1", "WX-2", "WX-3"):                       # the same tree from any issue in it
        p = issues.page(pol, led, key)
        assert [(n["level"], n["kind"], n["key"].split("/asks/")[0]) for n in p["tree"]] == [
            (0, "project", "Launch"), (1, "request", "WX-1"), (2, "item", "WX-2"), (3, "ask", "board:WX-2"),
            (3, "review", f"WX-2/reviews/{(T0 + timedelta(minutes=70)).isoformat()}"), (3, "change", "wexby/api#4"),
            (3, "change", "wexby/api#5"), (2, "item", "WX-3")]
        assert [n["key"] for n in p["tree"] if n.get("here")] == [key]
    p = issues.page(pol, led, "wx-2")
    ask = next(n for n in p["tree"] if n["kind"] == "ask")
    assert (ask["open"], ask["replies"], ask["title"]) == (True, ["widen", "keep it out", "hold"],
                                                           "Widen WX-2's consent by deploy/compose.yml?")
    assert next(n for n in p["tree"] if n["key"] == "WX-2")["open"]          # the issue an open ask waits on
    review = next(n for n in p["tree"] if n["kind"] == "review")
    assert (review["state"], review["title"], review["by"], review["sha"]) == ("changes", "round 1", "Reviewer", SHA)
    i = p["issue"]
    assert (i["title"], i["kind"], i["parent"], i["filed_by"], i["class"]["key"], i["class"]["name"]) == \
        ("Rehearsal fixes", "item", "WX-1", "builder@wexby.test", "C", pol.classes["C"].name)
    assert (i["work_kind"], i["playbook"]) == ("defect", "change")
    assert p["reviews"]["rounds"] == 1 and p["reviews"]["cap"] == pol.review_rounds
    with pytest.raises(issues.NotRead):
        issues.page(pol, led, "WX-9")


def test_an_open_ask_carries_its_replies_and_whom_it_asks(pol):
    led = lineage(pol, SQLiteLedger(), T0)
    (a,) = issues.page(pol, led, "WX-2")["asks"]
    assert (a["on"], a["agent"], a["asked_by"], a["who"], a["recommended"], a["open"]) == \
        ("WX-2", True, "builder@wexby.test", ["ann@wexby.test"], "widen", True)
    assert issues.page(pol, led, "WX-1")["asks"] == []


def test_the_page_names_each_agent_that_acts_by_its_role_and_a_person_by_their_id(pol, tmp_path):
    """STK-3905: who asked, ran, filed and holds the issue, and its timeline, say an agent by the role it acts as, as
    Starting does: the role dispatch gave it the issue as, else the register's role whose agent people.yml's alias
    names. A person keeps their id for the names a sign-in gives, and an agent nothing names keeps its own."""
    from mandately.cli import issue as issue_cli
    from mandately.core import roles
    led = lineage(pol, SQLiteLedger(), T0)
    now = T0 + timedelta(minutes=80)
    register = roles.load(tmp_path / ".mandately")
    plain = issue_cli.by_role(issue_cli.data(pol, led, "WX-2", now, led), pol, register, led)
    assert plain["asks"][0]["asked_by"] == "builder@wexby.test"          # no role names it: its id
    row = led.get("board:WX-2")
    row.data["dispatched"] = {"agent": "builder@wexby.test", "role": "Builder", "at": T0.isoformat()}
    led.put(row)
    out = issue_cli.by_role(issue_cli.data(pol, led, "WX-2", now, led), pol, register, led)
    (a,) = out["asks"]
    assert (a["asked_by"], a["who"]) == ("Builder", ["ann@wexby.test"])       # a list the page compares keeps its ids
    assert [r["agent"] for r in out["runs"]["items"]] == ["Builder"] and out["agents"][0]["agent"] == "Builder"
    assert out["issue"]["filed_by"] == "Builder"
    who = {t["who"] for t in [*out["timeline"]["here"], *out["timeline"]["lineage"]]}
    assert "Builder" in who and "builder@wexby.test" not in who and "ann@wexby.test" in who
    aliased = dataclasses.replace(pol, aliases={**pol.aliases, "Reviewer": "reviewer@wexby.test"})
    out = issue_cli.by_role(issue_cli.data(aliased, led, "WX-2", now, led), aliased, register, led)
    assert [r["by"] for r in out["reviews"]["items"]] == ["Reviewer"]          # the register's role its alias names


def test_a_pull_request_says_where_a_go_counts_by_how_it_names_the_issue(pol):
    led = lineage(pol, SQLiteLedger(), T0)
    assert led.get("git:wexby/api#4").data["issue_from"] == "branch"           # the change keeps how it was named
    by = {c["ref"]: c for c in issues.page(pol, led, "WX-2")["changes"]}
    assert (by["wexby/api#4"]["via"], by["wexby/api#4"]["go_counts_on"]) == ("branch", ["wexby/api#4", "WX-2"])
    assert (by["wexby/api#5"]["via"], by["wexby/api#5"]["counts_here"], by["wexby/api#5"]["go_counts_on"]) == \
        ("body", False, ["wexby/api#5"])                                       # its description names it: no go here


def test_runs_and_cost_and_the_words_said(pol):
    led = lineage(pol, SQLiteLedger(), T0)
    r = issues.page(pol, led, "WX-2")["runs"]
    assert (r["count"], r["minutes"], r["agents"], r["unpriced"]) == (1, 41.0, ["builder@wexby.test"], 0)
    assert r["cost"] == pytest.approx(0.008) and r["items"][0]["tokens"] == 1200   # 1,000 in at 4, 200 out at 20
    w = issues.page(pol, led, "WX-1")["words"]["last"]
    assert (w["release"]["by"], w["release"]["from"], w["go"]) == ("ann@wexby.test", "board", None)


def test_the_timeline_reads_the_issue_or_its_whole_lineage(pol):
    led = lineage(pol, SQLiteLedger(), T0)
    tl = issues.page(pol, led, "WX-2")["timeline"]
    assert {x["unit"] for x in tl["here"]} == {"WX-2", "wexby/api#4", "wexby/api#5"}
    assert {x["unit"] for x in tl["lineage"]} == {"WX-1", "WX-2", "WX-3", "wexby/api#4", "wexby/api#5"}
    assert [x["at"] for x in tl["lineage"]] == sorted(x["at"] for x in tl["lineage"])
    said = next(x for x in tl["lineage"] if x["unit"] == "WX-1" and x["rule"] == "command.release")
    assert (said["who"], said["from"]) == ("ann@wexby.test", "board")
    assert any(x["what"] == "Builder asked ann@wexby.test: Widen WX-2's consent by deploy/compose.yml?"
               for x in tl["here"])
    assert next(x for x in tl["here"] if x["unit"] == "wexby/api#4")["what"] == "opened, in open"


def test_the_trail_holds_the_lineage_rows_and_transitions_each_with_its_chain_link(pol):
    led = lineage(pol, SQLiteLedger(), T0)
    t = issues.trail(pol, led, "WX-3", T0 + timedelta(hours=2))
    assert (t["format"], t["issue"], t["page"]["key"]) == ("mandately-trail/1", "WX-3", "WX-3")
    ids = {r["id"] for r in t["rows"]}
    assert ids == {"board:WX-1", "board:WX-2", "board:WX-3", "board:WX-2/runs/t1", "git:wexby/api#4",
                   "git:wexby/api#5", next(r.id for r in led.rows(kind="ask"))}
    links = {seq: x.hash for seq, x in led.chain()}
    assert t["transitions"] and all(e["hash"] == links[e["seq"]] and e["row_id"] in ids for e in t["transitions"])
    assert len(t["transitions"]) == sum(1 for _, x in led.chain() if x.row_id in ids)
    assert chain.verify(led.chain()) == []
    json.dumps(t)



def _passes(led: SQLiteLedger, key: str, n: int, start: datetime) -> None:
    """`n` passes by the Reviewer on `key`, one a minute from `start`, as core.review keeps them on the row."""
    row = led.get(f"board:{key}")
    row.data["reviews"] = [*(row.data.get("reviews") or []), *({"sha": SHA, "word": "pass", "by": "reviewer@wexby.test",
                                                                "at": (start + timedelta(minutes=i)).isoformat()}
                                                               for i in range(n))]
    led.put(row)


def test_reviews_that_say_the_same_in_a_row_are_one_line_of_the_tree_and_count_once(pol, monkeypatch):
    # STK-3667's tree held 5 and 6 passes by the Conductor in a row, and the same ask answered 10 times, and was cut at
    # TREE_MAX before its last items (STK-4079): such a run carries the key of its first node and is one line
    led = lineage(pol, SQLiteLedger(), T0)
    _passes(led, "WX-2", 5, T0 + timedelta(minutes=80))
    monkeypatch.setattr(issues, "TREE_MAX", 9)            # the project, 3 issues, an ask, 2 pull requests, 2 runs of reviews
    p = issues.page(pol, led, "WX-2")
    reviews = [n for n in p["tree"] if n["kind"] == "review"]
    assert [(n["state"], n.get("fold")) for n in reviews] == [("changes", None)] + [("pass", reviews[1]["key"])] * 5
    assert issues._folds({**reviews[1], "title": "round 2"}) == issues._folds(reviews[1])   # the round apart: one run
    assert next(n for n in p["tree"] if n["kind"] == "ask")["open"] and "fold" not in next(
        n for n in p["tree"] if n["kind"] == "ask")                        # an open ask never folds
    assert (p["tree"][-1]["key"], p["tree_cut"]) == ("WX-3", False)
    monkeypatch.setattr(issues, "TREE_MAX", 8)
    p = issues.page(pol, led, "WX-2")
    assert ("WX-3" in [n["key"] for n in p["tree"]], p["tree_cut"]) == (False, True)



def test_a_cut_tree_never_folds_an_ask_into_a_run_across_one_it_left_out(pol, monkeypatch):
    # The Conductor's review of STK-4079: with the cut at A1, A2 (another word) is left out, and A3 (A1's words) must not
    # join A1's run as "2 in a row" across it; nor does it below the cut, where A2 stands between them
    led = lineage(pol, SQLiteLedger(), T0)
    m = lambda x: T0 + timedelta(minutes=x)                                   # noqa: E731
    for n, needs in (("a1", "release"), ("a2", "go"), ("a3", "release")):
        led.put(Row(id=f"board:WX-3/asks/appetite.hold:{n}", kind="ask", state="answered", opened=m(90), updated=m(95),
                    closed=m(95), refs=["board:WX-3"], data={"needs": needs, "by": "ann@wexby.test"}))
    asks_of = lambda p: [(n["key"].rsplit(":", 1)[-1], n.get("fold")) for n in p["tree"]   # noqa: E731
                         if n["kind"] == "ask" and n["issue"] == "WX-3"]
    p = issues.page(pol, led, "WX-3")
    assert (asks_of(p), p["tree_cut"]) == ([("a1", None), ("a2", None), ("a3", None)], False)
    monkeypatch.setattr(issues, "TREE_MAX", 9)            # the project, 3 issues, WX-2's ask, review, 2 pull requests, A1
    p = issues.page(pol, led, "WX-3")
    assert (asks_of(p), p["tree_cut"]) == ([("a1", None)], True)


def test_the_same_ask_folds_whatever_rule_raised_it_and_each_keeps_its_own_rule(pol):
    # STK-3667's 10 release asks took 6 lines, as `playbooks.appetite` and `playbooks.again` raised them in turn
    # (STK-4086): a run of the same ask on one issue is one line whatever rule raised each, and the page names each
    # one's rule; another state (moved) still stands apart
    from mandately.cli import issue as issue_cli
    led = lineage(pol, SQLiteLedger(), T0)
    m = lambda x: T0 + timedelta(minutes=x)                                   # noqa: E731
    for i, (n, raised, st) in enumerate((("a1", "appetite.hold", "answered"), ("a2", "phases.again", "answered"),
                                         ("a3", "appetite.hold", "answered"), ("a4", "phases.again", "moved"))):
        led.put(Row(id=f"board:WX-3/asks/{raised}:{n}", kind="ask", state=st, opened=m(90 + i), updated=m(95 + i),
                    closed=m(95 + i), refs=["board:WX-3"], data={"needs": "release", "by": "ann@wexby.test", "rule": raised}))
    tree = issue_cli.data(pol, led, "WX-3", T0 + timedelta(hours=2), led)["tree"]
    mine = [n for n in tree if n["kind"] == "ask" and n["issue"] == "WX-3"]
    head = mine[0]["key"]
    assert [(n["key"].rsplit(":", 1)[-1], n.get("fold")) for n in mine] == [
        ("a1", head), ("a2", head), ("a3", head), ("a4", None)]
    assert [n["rule"]["rule"] for n in mine[:3]] == ["appetite.hold", "phases.again", "appetite.hold"]


def test_a_run_of_lines_counts_once_on_the_timeline_and_a_long_one_keeps_its_first_lines(pol, monkeypatch):
    # A row a watch pass on WX-2 pushed its filing off What happened before the page folded them (STK-4079): the run is
    # one line of TIMELINE_MAX, and a timeline longer than that keeps its first lines, saying how many it leaves out
    from mandately.core import closing
    from mandately.core.ledger import Transition
    led = lineage(pol, SQLiteLedger(), T0)
    lines = len(issues.page(pol, led, "WX-2")["timeline"]["here"])          # no two in a row say the same yet
    row = led.get("board:WX-2")
    for n in range(30):
        led.record(Transition(row.id, T0 + timedelta(minutes=90 + n), row.state, "mandately", "agent",
                              from_state=row.state, event=f"{row.id}@held:{n}", rule=closing.HELD,
                              reason=f"Not closed after wexby/api#4 merged: WX-3 closed {n} min ago."))
    monkeypatch.setattr(issues, "TIMELINE_MAX", lines + 1)
    p = issues.page(pol, led, "WX-2")
    assert (len(p["timeline"]["here"]), p["timeline_gap"]["here"]) == (lines + 30, None)
    filed = p["timeline"]["here"][0]
    monkeypatch.setattr(issues, "TIMELINE_MAX", lines - 1)
    monkeypatch.setattr(issues, "TIMELINE_FIRST", 2)
    p = issues.page(pol, led, "WX-2")
    here, gap = p["timeline"]["here"], p["timeline_gap"]["here"]
    assert gap == {"at": 2, "lines": 2, "transitions": 2}
    assert (here[0], len(here), sum(x["rule"] == closing.HELD for x in here)) == (filed, lines + 28, 30)


# --- an ask answered in place ---------------------------------------------------------------------------------------
def test_an_agents_ask_is_answered_from_the_page_and_closed_by_the_next_pass(pol):
    led = lineage(pol, SQLiteLedger(), T0)
    with pytest.raises(words.NoRight, match=r"^`widen` answers an ask put to ann@wexby.test, so nothing was recorded\. "
                                            r"ann@wexby.test may say it\.$"):
        words.check(pol, "bo@wexby.test", "WX-2", "widen", led, None)
    with pytest.raises(words.Refused, match="answers the merge check's consent ask, and none waits on WX-1"):
        words.check(pol, "ann@wexby.test", "WX-1", "widen", led, None)      # no ask on WX-1 offers it, and `widen` is
        #                                                                     a word of its own since STK-3326
    assert words.check(pol, "ann@wexby.test", "wx-2", "Keep it out. We will move the file", led, None) == \
        ("keep it out", "WX-2")
    with pytest.raises(words.Refused, match="is no word Mandately reads"):   # a reply followed by a comma qualifies
        words.check(pol, "ann@wexby.test", "wx-2", "Keep it out, we will move the file", led, None)   # it (STK-4116)
    at = T0 + timedelta(minutes=80)
    words.say(led, "ann@wexby.test", "Ann Smith", "WX-2", "widen", at)
    assert issues.page(pol, led, "WX-2")["words"]["waiting"] == [
        {"word": "widen", "by": "ann@wexby.test", "name": "Ann Smith", "at": at.isoformat()}]
    watch.run_once(pol, led, Quiet(), start=at - timedelta(minutes=5), now=at + timedelta(minutes=1))
    (a,) = issues.page(pol, led, "WX-2")["asks"]
    assert (a["open"], a["state"], a["word"], a["by"]) == (False, "answered", "widen", "ann@wexby.test")
    assert issues.page(pol, led, "WX-2")["oversight"]["here"] == [
        {"kind": "ask", "row": a["id"], "issue": "WX-2", "who": "ann@wexby.test", "at": at.isoformat(), "minutes": 15.0}]


# --- oversight hours: the stated rule ---------------------------------------------------------------------------------
def test_oversight_hours_count_each_persons_answer_step_and_review_up_to_its_cap(pol):
    led = SQLiteLedger()
    m = lambda x: T0 + timedelta(minutes=x)                                   # noqa: E731
    led.put(Row(id="board:WX-1", kind="request", state="in_progress", opened=m(0), updated=m(0)))
    for rid, by, since, said, state in [("quick", "ann@wexby.test", 0, 4, "answered"),       # 4 min: 4
                                        ("slow", "ann@wexby.test", 0, 600, "held"),          # 10 h: 15
                                        ("agent", "builder@wexby.test", 0, 5, "answered"),   # an agent's: none
                                        ("gone", None, 0, 5, "withdrawn")]:                  # nobody's: none
        led.put(Row(id=f"board:WX-1/asks/{rid}", kind="ask", state=state, opened=m(since), updated=m(said),
                    closed=m(said), refs=["board:WX-1"], data={"waiting_since": m(since).isoformat(), "by": by,
                                                                **({"said_at": m(said).isoformat()} if by else {})}))
    led.put(Row(id="board:WX-5", kind="step", state="done", opened=m(10), updated=m(30), closed=m(30),
                data={"person": "ann@wexby.test", "request": "WX-1", "result": "ok"}))                  # 20
    led.put(Row(id="board:WX-6", kind="step", state="cancelled", opened=m(10), updated=m(300), closed=m(300),
                data={"person": "ann@wexby.test", "request": "WX-1", "result": "cancelled"}))           # none
    engine.apply(Event("git", "pr.opened", m(0), "wexby/api#4", BUILDER, {"repo": "wexby/api", "number": 4,
                       "issue": "WX-1", "paths": ["a.py"], "author": "builder@wexby.test"}, id="p1"), pol, led)
    engine.apply(Event("git", "pr.review", m(12), "wexby/api#4", BO, {"state": "approved", "issue": "WX-1"},
                       id="p2"), pol, led)                                                              # 12
    engine.apply(Event("git", "pr.merged", m(20), "wexby/api#4", BUILDER, {"repo": "wexby/api", "number": 4,
                       "issue": "WX-1", "paths": ["a.py"], "sha": "m4"}, id="p3"), pol, led)
    row = led.get("board:WX-1")
    row.data["reviews"] = [{"sha": SHA, "word": "pass", "by": "ann@wexby.test", "at": m(100).isoformat(),
                            "pushed": m(30).isoformat(), "change": None},                              # 70 min: 30
                           {"sha": SHA, "word": "pass", "by": "reviewer@wexby.test", "at": m(100).isoformat()}]
    led.put(row)
    got = metrics.oversight(pol, led)
    assert [(o["kind"], o["who"], o["minutes"]) for o in got] == [         # oldest first, by when each was given
        ("ask", "ann@wexby.test", 4.0), ("review", "bo", 12.0), ("step", "ann@wexby.test", 20.0),
        ("review", "ann@wexby.test", 30.0), ("ask", "ann@wexby.test", 15.0)]
    assert {o["issue"] for o in got} == {"WX-1", "WX-5"}
    assert metrics.OVERSIGHT_CAPS == {"ask": 15, "step": 60, "review": 30}
    window = metrics.oversight(pol, led, m(10), m(31))                         # by when each act fell
    assert [o["kind"] for o in window] == ["review", "step"]
    out = metrics.measure(pol, led, m(0), m(24 * 60))
    assert (out["oversight_minutes"], out["merged_changes"], out["oversight_hours_per_merged"]) == (81.0, 1, 1.35)
    assert metrics.measure(pol, SQLiteLedger(), m(0), m(60))["oversight_hours_per_merged"] is None   # nothing merged


def test_an_ask_issue_counts_from_its_filing_to_the_first_persons_word_on_it(tmp_path):
    d = tmp_path / ".mandately"
    shutil.copytree(policy.DEFAULT_PACK, d)
    (d / "people.yml").write_text(PEOPLE)
    (d / "lifecycle.yml").write_text((d / "lifecycle.yml").read_text() + "asks:\n  metadata: {ledger_kind: ask}\n")
    pol = policy.load(d)
    led = SQLiteLedger()
    engine.apply(Event("board", "issue.created", T0, "WX-4", BUILDER, {"title": "Look at the guide", "parent": "WX-1",
                                                                       "metadata": {"ledger_kind": "ask"}}, id="a1"), pol, led)
    engine.apply(Event("board", "issue.comment", T0 + timedelta(minutes=9), "WX-4", ANN, {"text": "go"}, id="a2"),
                 pol, led)
    assert [(o["kind"], o["issue"], o["minutes"]) for o in metrics.oversight(pol, led)] == [("ask", "WX-4", 9.0)]


# --- the stack's page: /api/issue, /api/trail and the screen ------------------------------------------------------------
from test_signin import ENV, call, multica, sh, sign_in  # noqa: E402,F401
from stack_page import address, open_view  # noqa: E402
from test_signin import repo as _repo  # noqa: E402,F401

CONNECTIONS = "board:\n  kind: multica\n  workspace: wexby\n  control: WX-100\ngit:\n  kind: github\n"
# WX-2's description on the board, the wish: markup in it is the asker's words, drawn as text
WISH = ("The rehearsal from nothing fails at the second step.\n\n<b>Fix it</b> so a new team gets through, "
        "**as written**.\n<img src=x onerror=\"window.hit=1\">")


@pytest.fixture
def stack(_repo, tmp_path, multica):
    multica.issues.update({"WX-2": {"id": "i2", "identifier": "WX-2", "description": WISH},
                           "WX-3": {"id": "i3", "identifier": "WX-3", "description": ""}})
    (_repo / ".mandately" / "people.yml").write_text(PEOPLE)
    (_repo / ".mandately" / "connections.yml").write_text(CONNECTIONS)
    sh(_repo, "git", "commit", "--quiet", "-am", "The issue page's rules")
    sh(_repo, "git", "push", "--quiet", "origin", "HEAD:main")
    state = tmp_path / "state"
    state.mkdir()
    led = SQLiteLedger(state / "ledger.db")
    lineage(policy.load(_repo / ".mandately"), led, datetime.now(timezone.utc) - timedelta(hours=3))
    led.db.close()
    srv = admin.serve_team(_repo, state / "ui-rules", "127.0.0.1:0", {**ENV, "MULTICA_SERVER_URL": multica.url},
                           announce=lambda _: None, ledger=lambda: SQLiteLedger(state / "ledger.db"))
    srv.ledger, srv.rules = state / "ledger.db", _repo / ".mandately"
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv
    srv.shutdown()
    srv.server_close()


def kept(srv) -> list[words.Said]:
    led = SQLiteLedger(srv.ledger)
    try:
        return [s for _, s in words.waiting(led)]
    finally:
        led.db.close()


def watch_pass(srv) -> None:
    led = SQLiteLedger(srv.ledger)
    try:
        now = datetime.now(timezone.utc)
        watch.run_once(policy.load(srv.rules), led, Quiet(), start=now - timedelta(minutes=5), now=now,
                       control_issue="WX-100")
    finally:
        led.db.close()


def test_the_api_gives_an_issue_and_its_trail_to_a_signed_in_person_only(stack, _repo):
    assert call(stack, "GET", "/api/issue?key=WX-2")[0] == 401                       # signed out
    h, _ = sign_in(stack, "tok-cara")                                                # read-only: reading is fine
    status, _, data = call(stack, "GET", "/api/issue?key=wx-2", headers=h)
    assert status == 200 and data["key"] == "WX-2" and data["control"] == "WX-100"
    assert data["pr_link"] == "https://github.com/{repo}/pull/{number}"
    assert call(stack, "GET", "/api/issue?key=WX-2", headers={"Cookie": h["Cookie"]})[0] == 403   # no session token
    assert call(stack, "GET", "/api/issue?key=WX-9", headers=h)[:3:2] == (404, {
        "error": "Mandately has not read WX-9 on your board yet. It shows an issue once the watch's next pass has "
                 "read it."})
    assert call(stack, "GET", "/api/issue?key=nope", headers=h)[:3:2] == (400, {
        "error": "NOPE is no issue key. Name the issue as your board does, such as WX-7."})
    assert "timeline" not in data                                   # What happened is a read of its own (STK-5472)
    status, _, happened = call(stack, "GET", "/api/issue-history?key=WX-2", headers=h)
    assert status == 200 and set(happened["timeline"]) == {"here", "lineage"} and happened["key"] == "WX-2"
    status, _, t = call(stack, "GET", "/api/trail?key=WX-1", headers=h)
    assert status == 200 and (t["as_of"], t["reading"]) == (None, True)      # built behind the page, in the queue
    stack.keeper.settle()
    status, _, t = call(stack, "GET", "/api/trail?key=WX-1", headers=h)
    assert status == 200 and t["format"] == issues.FORMAT and len(t["rows"]) == 7 and t["reading"] is False
    assert call(stack, "GET", "/api/trail?key=WX-9", headers=h)[0] == 404          # nothing queued for it
    laptop = admin.serve(_repo, 0, token="t0ken", announce=lambda _: None)        # mand admin reads no ledger
    threading.Thread(target=laptop.serve_forever, daemon=True).start()
    try:
        assert call(laptop, "GET", "/api/issue?key=WX-2", headers={"X-Mand-Token": "t0ken"})[:3:2] == (404, {
            "error": "The issue page reads your ledger, on your stack's page, where you sign in with Multica. Here, "
                     "mand admin shows your rules only."})
    finally:
        laptop.shutdown()
        laptop.server_close()


def test_the_wish_is_read_with_the_persons_own_token_and_another_workspaces_gets_nothing(stack, multica):
    describe = signin.multica_describe(multica.url, "wexby")
    assert describe("tok-ann", "WX-2") == WISH and describe("tok-ann", "WX-3") == ""
    assert describe("tok-elsewhere", "WX-2") is None            # a token that reads another workspace
    assert describe("tok-ann", "WX-9") is None and describe("tok-nobody", "WX-2") is None   # not on the board; refused
    h, _ = sign_in(stack, "tok-cara")                           # read-only: she sees what her board shows her
    status, _, data = call(stack, "GET", "/api/issue?key=WX-2", headers=h)
    assert status == 200 and data["wish"] == WISH
    assert call(stack, "GET", "/api/issue?key=WX-1", headers=h)[2]["wish"] is None    # the board gave nothing
    assert "wish" not in call(stack, "GET", "/api/trail?key=WX-2", headers=h)[2]      # never on the ledger's trail
    multica.moved.add("tok-cara")                               # her token now reads another workspace only
    status, _, data = call(stack, "GET", "/api/issue?key=WX-2", headers=h)
    said = json.dumps(data)
    assert status == 200 and data["wish"] is None and "error" not in data
    assert "rehearsal from nothing fails" not in said and "ws-other" not in said and "Other" not in said


def _page(stack, browser, token="tok-ann", width=1280):
    """Signed in on the app, at Overview (the UI kit's inventory, decision 1: tests open real addresses)."""
    page = browser.new_page(viewport={"width": width, "height": 900}, accept_downloads=True)
    page.errors = []
    page.on("pageerror", lambda e: page.errors.append(str(e)))
    page.goto(stack.url.rstrip("/") + address("area:overview"))
    page.fill("#mand-token", token)
    page.click("button[type=submit]")
    page.wait_for_selector("[data-main][data-shown] .studio h1")
    page.on("console", lambda m: m.type == "error" and page.errors.append(m.text))
    return page


def _open(page, key):
    page.wait_for_selector(f"[data-issue-page='{key}'] .ip-grid")
    return page.locator(f"[data-issue-page='{key}']")


def _tab(page, key, tab):
    """The issue's page on one of its tabs, opened by its address (`?tab=`), as a link to it would."""
    at, _, own = page.url.partition("#")                                 # mand admin's token stays in the fragment
    page.goto(at.split("?")[0] + ("" if tab == "overview" else f"?tab={tab}") + (f"#{own}" if own else ""))
    page.wait_for_selector(f"[data-issue-page='{key}'] [data-panel={tab}]")
    return page.locator(f"[data-issue-page='{key}']")


def _goto(page, typed):
    """Go to (shell.js), in the header of every screen, opens an issue by its key: typed as a person types, then its
    row, once the search's read is in (AGENTS.md). On a phone it is a button that opens the field first."""
    if page.locator("[data-goto-open]").is_visible():
        page.locator("[data-goto-open]").click()
    box = page.locator("[data-goto] input")
    box.click()
    box.fill("")
    box.press_sequentially(typed)
    page.locator(f"[data-goto-group=issue] .goto-r[data-goto-key='{typed.upper()}']").click()


def test_the_issue_page_fires_every_control(stack, browser):
    page = _page(stack, browser)
    try:
        # Go to opens an issue by its key from Overview, and the menu shows it under Flows, Issues
        _goto(page, "wx-2")
        ip = _open(page, "WX-2")
        assert page.locator("[data-main]").get_attribute("data-shown") == "issue:page:WX-2"
        assert urlsplit(page.url).path == "/issues/WX-2"
        assert page.locator(".studio h1").inner_text() == "Rehearsal fixes"
        assert page.locator(".side [data-view='flow:request']").get_attribute("aria-current") == "page"
        assert page.locator(".studio .lbl").first.text_content() == "Issues · WX-2"
        assert ip.locator("[data-now]").inner_text() == "Waits for an answer"
        ip = _tab(page, "WX-2", "work")                                # runs and cost, and the pull requests, on Work
        assert "1 run, 41 min, 0.008 USD" == ip.locator("[data-runs]").inner_text()
        assert "Linked to WX-2 by its branch. Where a go counts: on WX-2 or on the pull request." == \
            ip.locator("[data-change='wexby/api#4'] [data-go-counts]").inner_text()
        assert "Where a go counts: on the pull request only." in \
            ip.locator("[data-change='wexby/api#5'] [data-go-counts]").inner_text()
        assert ip.locator("[data-change='wexby/api#4'] a[href*='/pull/']").get_attribute("href") == \
            "https://github.com/wexby/api/pull/4"
        assert page.locator("[data-open-board]").get_attribute("href") == "https://multica.example/wexby/issues/WX-2"
        ip = _tab(page, "WX-2", "overview")

        # the Planner's form: a build released with its request has no draft, so it shows what binds it now
        # (the draft, its confirmation and Edit: test_planner_form.py)
        binds = ip.locator("[data-binds]")
        assert "defect" in binds.inner_text() and "change" in binds.inner_text()
        assert binds.locator("[data-form-state]").inner_text() == "as it binds now"
        assert binds.locator("[data-form-note]").inner_text() == ("A build carries its request's consent. The Planner "
                                                                  "drafts the request, never its builds.")
        assert binds.locator("button").count() == 0 and binds.locator("[data-not-built]").count() == 0
        assert "null" not in binds.inner_text() and "[object" not in binds.inner_text()

        # what was asked: who and when from the ledger; the wish, the description, from the board, as text
        asked = ip.locator("[data-asked]")
        assert asked.locator(".lbl").text_content().startswith("Asked by builder@wexby.test, ")
        assert asked.locator("[data-wish]").text_content() == WISH
        assert asked.locator("[data-wish] *").count() == 0 and page.evaluate("window.hit") is None
        assert asked.locator("[data-wish-from]").inner_text() == \
            "Typed as a wish on the board. No syntax: the Planner reads it and drafts the rest."
        assert asked.locator("[data-not-built]").count() == 0

        # the tree: an ask on this issue is shown where it sits; a pull request too; the project opens Projects
        ip.locator(".node[data-kind=ask]").click()
        page.wait_for_selector(".ip-ask.lit")
        ip.locator(".node[data-node='wexby/api#4']").click()                # its tab, Work, then the row lit
        page.wait_for_selector("[data-change='wexby/api#4'].lit")
        assert "tab=work" in page.url
        ip = _tab(page, "WX-2", "overview")
        ip.locator(".node[data-kind=review]").click()
        page.wait_for_selector("[data-col=reviews].lit")

        # what happened: this issue, then the whole lineage
        ip = _tab(page, "WX-2", "happened")
        tl = ip.locator(".ip-tl")
        assert tl.locator("[data-unit=WX-1]").count() == 0
        tl.get_by_role("radio", name="Whole lineage").click()
        page.wait_for_selector(".ip-tl [data-unit=WX-1]")
        assert "scope=lineage" in page.url and tl.get_by_role("radio", name="Whole lineage").get_attribute("aria-checked") == "true"
        page.locator(".ip-tl").get_by_role("radio", name="This issue").click()
        page.wait_for_function("document.querySelectorAll('.ip-tl [data-unit=\"WX-1\"]').length === 0")

        # the ask answered in place: Cancel says nothing, then widen is kept as Ann's word
        ip = _tab(page, "WX-2", "overview")
        ask = ip.locator(".ip-ask")
        box = ask.locator("[data-word=widen]")
        box.get_by_role("button", name="widen", exact=True).click()
        assert box.locator(".confirm .q").inner_text() == \
            "Say widen on WX-2? It answers the ask with widen, the reply it recommends."
        box.get_by_role("button", name="Cancel").click()
        assert kept(stack) == []
        for r in ("keep it out", "hold"):
            assert ask.locator(f"[data-word='{r}'] button").count() == 1
        box.get_by_role("button", name="widen", exact=True).click()
        box.locator(".confirm").get_by_role("button", name="widen", exact=True).click()
        waits = page.locator(".ip-ask [data-ask-waits]")
        waits.wait_for()
        assert re.fullmatch(rf"Ann Smith said widen at {AT}\. Mandately records it on its next pass, and the ask "
                            r"closes\.", waits.inner_text())
        assert [(s.ref, s.text, s.actor) for s in kept(stack)] == [("WX-2", "widen", "ann@wexby.test")]

        # your words: release, go, ship and hold, each through the word pattern
        for w in ("release", "go", "ship", "hold"):
            cell = page.locator(f"[data-word-on={w}]")
            cell.get_by_role("button", name=w, exact=True).click()
            assert cell.locator(".confirm .q").inner_text().startswith(f"Say {w} on WX-2? ")
            cell.locator(".confirm").get_by_role("button", name=w, exact=True).click()
            page.wait_for_selector(f"[data-word-on={w}] >> text=waits for the next pass, said by Ann Smith")
        assert [s.text for s in kept(stack)] == ["widen", "release", "go", "ship", "hold"]

        # the watch's next pass records them: the ask closes, and the page reads it again
        watch_pass(stack)
        page.reload()
        ip = _open(page, "WX-2")
        assert ip.locator(".ip-ask").count() == 0
        assert "said by Ann Smith at" in page.locator("[data-word-on=release]").inner_text()
        assert ip.locator(".node[data-kind=ask] .badge").inner_text() == "answered"
        ip = _tab(page, "WX-2", "work")
        assert ip.locator("[data-oversight]").inner_text() != "None yet"
        ip = _tab(page, "WX-2", "overview")

        # Export the trail: the lineage's rows and transitions, as a file
        with page.expect_download() as dl:
            page.locator("[data-export]").click()
        assert dl.value.suggested_filename == "trail-WX-2.json"
        trail = json.loads(Path(dl.value.path()).read_text())
        assert trail["issue"] == "WX-2" and trail["transitions"]
        assert re.fullmatch(r"Exported \d+ rows and \d+ transitions, each with its link in the ledger's chain\.",
                            page.locator("[data-trail-status]").inner_text())

        # another issue in the tree opens its page; the project opens Projects (STK-3075)
        ip.locator(".node[data-node='WX-1']").click()
        _open(page, "WX-1")
        assert page.locator(".studio h1").inner_text() == "Setting Mandately up from nothing"
        asked = page.locator("[data-issue-page='WX-1'] [data-asked]")       # the board shows Ann no description of it
        assert asked.locator("[data-wish]").count() == 0
        assert asked.locator("[data-wish-from]").inner_text() == "Your board shows you no description of it."
        page.locator("[data-issue-page='WX-1'] .node[data-kind=project]").click()
        page.wait_for_selector("[data-main][data-shown='area:projects'] :is([data-project], [data-projects-none])")
        assert page.errors == []
    finally:
        page.close()


def test_an_answer_from_someone_the_ask_does_not_ask_is_refused_naming_who_may(stack, browser):
    page = _page(stack, browser, "tok-bo", width=390)
    try:
        open_view(page, stack.url, "issue:page:WX-2")
        ip = _open(page, "WX-2")
        assert "It asks ann@wexby.test. An answer from you is refused, and says who may give it." in \
            ip.locator(".ip-ask").inner_text()
        box = ip.locator(".ip-ask [data-word=widen]")
        box.get_by_role("button", name="widen", exact=True).click()
        box.locator(".confirm").get_by_role("button", name="widen", exact=True).click()
        assert box.get_by_role("alert").inner_text() == ("widen answers an ask put to ann@wexby.test, so nothing was "
                                                         "recorded. ann@wexby.test may say it.")         # widen as code
        assert kept(stack) == [] and page.evaluate("document.documentElement.scrollWidth") <= 390
        _goto(page, "WX-3")                              # from an issue page; WX-3 was filed with no description
        assert _open(page, "WX-3").locator("[data-wish-from]").inner_text() == \
            "It was filed with no description, so its title is what was asked."
        open_view(page, stack.url, "issue:page:WX-9")    # a key the ledger holds no issue for: Go to finds none
        page.wait_for_selector("[data-issue-error]")
        assert page.locator("[data-issue-error]").inner_text().startswith("Mandately has not read WX-9")
        assert [e for e in page.errors if not e.startswith("Failed to load resource")] == []    # the 403 and 404
    finally:
        page.close()


def test_an_owner_the_ask_was_not_given_to_is_told_their_answer_counts(stack, browser):
    """STK-5443: WX-2's ask given to Bo (`to`), as STK-5412's was, with Ann the owner among those who may answer it
    (`who`): it asks Bo, and Ann's answer is recorded, not refused."""
    led = SQLiteLedger(stack.ledger)
    (row,) = led.rows(kind="ask")
    row.data.update({"to": BO.id, "who": [ANN.id, BO.id]})
    led.put(row)
    led.db.close()
    page = _page(stack, browser)
    try:
        open_view(page, stack.url, "issue:page:WX-2")
        said = _open(page, "WX-2").locator(".ip-ask").inner_text()
        assert f", to {BO.id}." in said and "Your answer is recorded on the ledger as you" in said
        assert "An answer from you is refused" not in said and page.errors == []
    finally:
        page.close()


def test_overviews_record_of_words_opens_the_issue_each_was_said_on(stack, browser):
    page = _page(stack, browser)
    try:
        page.locator("[data-overview] [data-tab=said]").click()        # the Said, 2 weeks tab (STK-5114)
        row = page.locator("[data-words-list] [data-said]").first
        row.wait_for()
        row.locator("[data-open-issue]").click()
        _open(page, "WX-1")
        assert page.errors == []
    finally:
        page.close()
