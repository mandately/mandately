"""The review of 3 Nov (STK-2615, comment 01a1a241), lane A's findings, each as the probe that showed it."""
from __future__ import annotations

import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from mandately.core import commands, engine, gate, policy
from mandately.core.events import Actor, Event
from mandately.core.ledger import SQLiteLedger

PACK = Path(__file__).resolve().parents[1] / "src" / "mandately" / "packs" / "default"
T0 = datetime(2026, 11, 16, 9, 0, tzinfo=timezone.utc)
ANN, DEV, BEA = Actor("ann", "Ann"), Actor("dev", "Dev"), Actor("bea", "Bea")
AGENT_ANN = Actor("ann", "ann", "agent")          # an agent named like the owner


@pytest.fixture
def pol(tmp_path: Path) -> policy.PolicySet:
    d = tmp_path / ".mandately"
    shutil.copytree(PACK, d)
    (d / "people.yml").write_text("owner: [ann]\nroles:\n  release: [ann]\n  go: [ann, bea]\n  ship: [ann]\n"
                                  "agents: [claude]\n")
    return policy.load(d)


def ev(kind, ref, actor=DEV, minutes=0, eid="", **data):
    src = "board" if kind.startswith("issue") else "git"
    return Event(src, kind, T0 + timedelta(minutes=minutes), ref, actor, data, id=eid)


# --- 2: a re-read records nothing and never rolls a row back ---------------------------------------------------
def test_an_overlap_re_read_records_each_event_once(pol):
    led = SQLiteLedger()
    events = [ev("issue.created", "WX-1", eid="c", status="todo"), ev("issue.comment", "WX-1", minutes=1, eid="m", text="hi"),
              ev("issue.status", "WX-1", minutes=2, eid="s", to="in_progress")]
    for e in events + events[1:]:                   # the watch's overlap reads the last two again
        engine.apply(e, pol, led)
    assert [t.event for t in led.transitions("board:WX-1")] == ["c", "m", "s"]


def test_an_older_event_read_late_never_moves_the_row_back(pol):
    led = SQLiteLedger()
    engine.apply(ev("issue.created", "WX-1", eid="c", status="todo"), pol, led)
    engine.apply(ev("issue.status", "WX-1", minutes=5, eid="done", to="done"), pol, led)
    engine.apply(ev("issue.status", "WX-1", minutes=2, eid="ip", to="in_progress"), pol, led)
    row = led.get("board:WX-1")
    assert row.state == "done" and row.outcome == "done" and "reopened" not in row.data
    engine.apply(ev("issue.status", "WX-1", minutes=9, eid="re", to="in_progress"), pol, led)
    row = led.get("board:WX-1")
    assert row.state == "in_progress" and row.closed is None and row.outcome is None     # reopened
    assert row.data["reopened"] == 1                # counted: a reopened item is a new occurrence (core.shift)


# --- 3: a sentence that starts with a command word is no command ----------------------------------------------
@pytest.mark.parametrize("text", ["Go through the logs first", "Release notes are in the description", "Hold on, checking",
                                  "Ship it once CI is green?", "go, thanks"])
def test_a_sentence_is_no_command(text):
    assert commands.parse(text) is None


# --- 4: an approval belongs to the commit it approved, and to a change's own issue ----------------------------
def _issue(led, pol, ref="WX-1", impact="C"):
    engine.apply(ev("issue.created", ref, eid=f"{ref}c", status="todo", impact=impact), pol, led)


def test_a_push_after_the_go_needs_a_new_go(pol):
    led = SQLiteLedger()
    _issue(led, pol)
    engine.apply(ev("pr.opened", "api#1", minutes=1, eid="o", issue="WX-1", sha="aaa"), pol, led)
    engine.apply(ev("pr.comment", "api#1", ANN, minutes=2, eid="g", text="go"), pol, led)
    assert gate.merge_check("api#1", ["src/x.py"], pol, led, issue="WX-1").conclusion == "success"
    engine.apply(ev("pr.head", "api#1", minutes=3, eid="p", sha="bbb"), pol, led)    # the watch saw a new head
    assert gate.merge_check("api#1", ["src/x.py"], pol, led, issue="WX-1").conclusion == "pending"


def test_an_approval_of_an_older_commit_does_not_count(pol):
    led = SQLiteLedger()
    _issue(led, pol)
    engine.apply(ev("pr.opened", "api#1", minutes=1, eid="o", issue="WX-1", sha="aaa"), pol, led)
    engine.apply(ev("pr.head", "api#1", minutes=2, eid="p", sha="bbb"), pol, led)
    engine.apply(ev("pr.review", "api#1", BEA, minutes=3, eid="r", state="approved", commit_id="aaa"), pol, led)
    assert gate.merge_check("api#1", ["src/x.py"], pol, led, issue="WX-1").conclusion == "pending"
    assert led.get("git:api#1").state != pol.change_state("pr.approved")


def test_a_key_in_the_description_carries_no_class(pol):
    led = SQLiteLedger()
    _issue(led, pol, "WX-9", impact="E")
    probe = ev("pr.merged", "api#2", paths=["src/payments.py"], issue="WX-9", issue_from="body")
    assert engine.decide(probe, pol, led).verdict == "ask"              # the default class, not E
    probe = ev("pr.merged", "api#2", paths=["src/payments.py"], issue="WX-9", issue_from="branch")
    assert engine.decide(probe, pol, led).verdict == "proceed"


# --- 5: only a person decides, and only in their own unedited words -------------------------------------------
def test_an_agent_named_like_the_owner_decides_nothing(pol):
    led = SQLiteLedger()
    v = engine.decide(ev("pr.comment", "api#1", AGENT_ANN, text="go"), pol, led)
    assert v.verdict == "refuse"
    assert engine.decide(ev("pr.comment", "api#1", AGENT_ANN, text="hold"), pol, led).verdict == "proceed"


def test_a_command_in_an_edited_comment_is_refused(pol):
    v = engine.decide(ev("pr.comment", "api#1", ANN, text="go", edited=True), pol, SQLiteLedger())
    assert (v.verdict, v.rule) == ("refuse", "command.edited")


# --- 6: a sensitive path needs the owner's own go ------------------------------------------------------------
def test_a_sensitive_path_needs_the_owner_not_any_go_holder(pol):
    led = SQLiteLedger()
    _issue(led, pol)
    engine.apply(ev("pr.opened", "api#3", minutes=1, eid="o", issue="WX-1", sha="aaa"), pol, led)
    engine.apply(ev("pr.comment", "api#3", BEA, minutes=2, eid="b", text="go"), pol, led)
    assert gate.merge_check("api#3", [".mandately/connections.yml"], pol, led, issue="WX-1").conclusion == "pending"
    engine.apply(ev("pr.comment", "api#3", ANN, minutes=3, eid="a", text="go"), pol, led)
    assert gate.merge_check("api#3", [".mandately/connections.yml"], pol, led, issue="WX-1").conclusion == "success"


def test_a_dismissed_approval_no_longer_counts(pol):
    led = SQLiteLedger()
    _issue(led, pol)
    engine.apply(ev("pr.opened", "api#1", minutes=1, eid="o", issue="WX-1", sha="aaa"), pol, led)
    engine.apply(ev("pr.review", "api#1", BEA, minutes=2, eid="r", state="approved", commit_id="aaa"), pol, led)
    assert gate.merge_check("api#1", ["src/x.py"], pol, led, issue="WX-1").conclusion == "success"
    engine.apply(ev("pr.review", "api#1", ANN, minutes=3, eid="d", state="dismissed"), pol, led)
    assert gate.merge_check("api#1", ["src/x.py"], pol, led, issue="WX-1").conclusion == "pending"


def test_a_right_given_to_an_alias_is_named_not_lost(tmp_path):
    d = tmp_path / ".mandately"
    shutil.copytree(PACK, d)
    (d / "people.yml").write_text("owner: [annlogin]\naliases: {annlogin: ann}\n")
    with pytest.raises(policy.PolicyError, match="owner names `annlogin`, an alias of `ann`"):
        policy.load(d)
