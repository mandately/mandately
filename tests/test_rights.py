"""Each right the control plane gave a person is a people.yml role the engine reads (STK-3318).

The spec is the control plane's capabilities (its policy/people.json:9-23): `hold`, `expedite`,
`appetite`, `pause`, `stop`, `resume`, `accept` and `decide` beside `release`, `go` and `ship`. For each, a people.yml
that names the role grants it to the person it lists and refuses it to one it does not, even one who holds the right
it stood for; the owner holds it whatever the file says; and a file that does not name it keeps what it had, the right
it stood for (core.policy `RIGHTS`). Each is checked where the engine reads it: a command (core.engine), a lever word
on the control issue (core.control), a reply to an agent's ask (core.asks) and a word on the page (core.words).
`class` is the right to say `class <name>` (STK-3326), `release` while unnamed; `asks` has no engine meaning yet: a role
of that name changes no verdict."""
from __future__ import annotations

import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from mandately.core import asks, control, engine, policy, words
from mandately.core.events import Actor, Event
from mandately.core.ledger import SQLiteLedger

PACK = Path(__file__).resolve().parents[1] / "src" / "mandately" / "packs" / "default"
T0 = datetime(2026, 11, 16, 9, 0, tzinfo=timezone.utc)
ANN, BEN, CAT, DAN = (Actor(x, x.title()) for x in ("ann", "ben", "cat", "dan"))   # owner; given; release; named
BOT = Actor("claude", "Claude", "agent")
CONTROL = "WX-1"
NAMED = ("hold", "expedite", "appetite", "pause", "stop", "resume", "accept", "decide")


def rules(tmp_path: Path, name: str | None) -> policy.PolicySet:
    """Ann the owner; Cat holds `release`, `go` and `ship`; Dan holds only `box`; with `name`, Ben holds that right."""
    d = tmp_path / ".mandately"
    shutil.copytree(PACK, d)
    own = f"  {name}: [ben]\n" if name else ""
    (d / "people.yml").write_text(f"owner: [ann]\nroles:\n  release: [cat]\n  go: [cat]\n  ship: [cat]\n  box: [dan]\n"
                                  f"{own}agents: [claude]\n")
    (d / "lifecycle.yml").write_text((d / "lifecycle.yml").read_text() + "words:\n  expedite: release\n")
    return policy.load(d)


def ev(ref: str, actor: Actor, minutes: int = 0, kind: str = "issue.comment", **data) -> Event:
    return Event("board", kind, T0 + timedelta(minutes=minutes), ref, actor, data)


def said(pol: policy.PolicySet, actor: Actor, text: str, ref: str = "WX-7"):
    """The engine's verdict on `text` said by `actor` on an issue it knows."""
    led = SQLiteLedger()
    engine.apply(ev(ref, ANN, kind="issue.created", status="todo", labels=["impact-c"]), pol, led)
    t = engine.apply(ev(ref, actor, 1, text=text), pol, led)
    return t.verdict, t.rule


def lever(pol: policy.PolicySet, actor: Actor, word: str) -> str:
    """The verdict on a lever word `actor` says on the control issue."""
    led = SQLiteLedger()
    engine.apply(ev(CONTROL, ANN, kind="issue.created", status="todo"), pol, led)
    e = ev(CONTROL, actor, 1, text=word)
    out = control.track(e, engine.apply(e, pol, led), pol, led, [], CONTROL)
    return out.verdict


def answers(pol: policy.PolicySet, kind: str, actor: Actor) -> bool:
    """Does `actor`'s reply close an agent's ask of `kind` (`test` or `decide`)?"""
    led = SQLiteLedger()
    engine.apply(ev("WX-7", ANN, kind="issue.created", status="todo", labels=["impact-c"]), pol, led)
    ask = asks.Ask(ref="WX-7", needs=kind, who=[], what="Is the page right?", why="Only a person can look.",
                   options=[("yes", "it ships"), ("no", "it goes back")], recommended="yes",
                   if_no_answer="it waits.", tool=True)
    e = ev("WX-7", BOT, 1, text=ask.text())
    assert asks.track(e, engine.apply(e, pol, led), pol, led) is not None
    e = ev("WX-7", actor, 2, text="yes")
    return asks.track(e, engine.apply(e, pol, led), pol, led) is not None


# --- the policy reads each right under its own name, and as the right it stood for until it has one ------------------
@pytest.mark.parametrize("name", NAMED)
def test_a_named_right_is_granted_to_whom_it_lists_and_to_the_owner_only(tmp_path, name):
    pol = rules(tmp_path, name)
    assert pol.right(name) == name
    assert pol.has_role("ben", name) and pol.has_role("ann", name)
    assert not pol.has_role("cat", name) and not pol.has_role("dan", name)
    assert pol.holders(name) == ["ann", "ben"]


@pytest.mark.parametrize("name,stood_for,holders", [
    ("hold", None, ["ann", "cat", "dan"]),          # anyone people.yml names
    ("expedite", "release", ["ann", "cat"]),        # lifecycle.yml words: the command's right
    ("appetite", "release", ["ann", "cat"]),
    ("pause", "release", ["ann", "cat"]),
    ("stop", "release", ["ann", "cat"]),
    ("resume", "release", ["ann", "cat"]),
    ("accept", "owner", ["ann"]),
    ("decide", "owner", ["ann"]),
])
def test_a_right_the_file_does_not_name_is_the_one_it_stood_for(tmp_path, name, stood_for, holders):
    pol = rules(tmp_path, None)
    assert pol.right(name) == stood_for
    assert pol.holders(name) == holders
    assert [p for p in "ann ben cat dan".split() if pol.has_role(p, name)] == holders


def test_the_owner_holds_every_right_a_team_names_but_session(tmp_path):
    pol = rules(tmp_path, "qa")
    assert pol.has_role("ann", "qa") and pol.has_role("ann", "box") and pol.has_role("ann", "release")
    assert not pol.has_role("ann", "session") and pol.holders("session") == []


def test_class_is_the_right_to_say_class_and_asks_has_no_engine_meaning(tmp_path):
    for name in ("class", "asks"):
        pol = rules(tmp_path / name, name)
        pol.work_classes = ("expedite",)
        named = name == "class"                                     # Ben holds `class`; else `release` decides
        assert said(pol, BEN, "class expedite") == ("proceed" if named else "refuse", "command.class")
        assert said(pol, CAT, "class expedite") == ("refuse" if named else "proceed", "command.class")
        assert said(pol, BEN, "release")[0] == "refuse" and said(pol, CAT, "release")[0] == "proceed"
        assert not answers(pol, "decide", BEN) and answers(pol, "decide", ANN)


# --- where the engine reads them ------------------------------------------------------------------------------------
@pytest.mark.parametrize("name,text,rule", [
    ("hold", "hold", "command.hold"),
    ("expedite", "expedite", "command.release"),
    ("appetite", "appetite 5", "command.appetite"),
])
def test_a_command_needs_its_own_right_once_people_yml_names_it(tmp_path, name, text, rule):
    pol = rules(tmp_path, name)
    assert said(pol, BEN, text) == ("proceed", rule)
    assert said(pol, ANN, text) == ("proceed", rule)
    assert said(pol, CAT, text) == ("refuse", rule)
    assert said(pol, DAN, text) == ("refuse", rule)


@pytest.mark.parametrize("text,rule,who", [
    ("hold", "command.hold", (ANN, CAT, DAN)),
    ("expedite", "command.release", (ANN, CAT)),
    ("appetite 5", "command.appetite", (ANN, CAT)),
])
def test_without_the_role_a_command_keeps_the_right_it_had(tmp_path, text, rule, who):
    pol = rules(tmp_path, None)
    for actor in (ANN, BEN, CAT, DAN):
        assert said(pol, actor, text) == ("proceed" if actor in who else "refuse", rule), actor


def test_a_refusal_names_the_right_the_word_needs(tmp_path):
    led = SQLiteLedger()
    pol = rules(tmp_path, None)
    engine.apply(ev("WX-7", ANN, kind="issue.created", status="todo", labels=["impact-c"]), pol, led)
    t = engine.apply(ev("WX-7", DAN, 1, text="expedite"), pol, led)
    assert t.reason == "dan said `release` without holding `release`."


def test_an_agent_says_hold_as_before(tmp_path):
    pol = rules(tmp_path, None)
    assert said(pol, BOT, "release")[0] == "refuse"
    assert said(pol, BOT, "hold")[0] == "refuse"            # no role lists it, as before
    d = tmp_path / "listed" / ".mandately"
    shutil.copytree(PACK, d)
    (d / "people.yml").write_text("owner: [ann]\nroles:\n  hold: [claude]\nagents: [claude]\n")
    assert said(policy.load(d), BOT, "hold")[0] == "proceed"    # an agent a `hold` lists may stop work


@pytest.mark.parametrize("word", ["pause", "stop", "resume"])
def test_a_mode_word_needs_its_own_right_once_named(tmp_path, word):
    pol = rules(tmp_path, word)
    assert lever(pol, BEN, word) == "proceed" and lever(pol, ANN, word) == "proceed"
    assert lever(pol, CAT, word) == "refuse" and lever(pol, DAN, word) == "refuse"
    assert lever(pol, BEN, "capacity Builder 2") == "refuse"     # `release`'s lever words stay `release`'s


@pytest.mark.parametrize("word", ["pause", "stop", "resume"])
def test_without_the_role_a_mode_word_is_releases(tmp_path, word):
    pol = rules(tmp_path, None)
    assert lever(pol, CAT, word) == "proceed" and lever(pol, ANN, word) == "proceed"
    assert lever(pol, DAN, word) == "refuse"


@pytest.mark.parametrize("kind,name", [("test", "accept"), ("decide", "decide")])
def test_an_agents_ask_takes_the_reply_of_who_holds_its_right(tmp_path, kind, name):
    pol = rules(tmp_path, name)
    assert answers(pol, kind, BEN) and answers(pol, kind, ANN)
    assert not answers(pol, kind, CAT) and not answers(pol, kind, DAN)


@pytest.mark.parametrize("kind", ["test", "decide"])
def test_without_the_role_an_agents_ask_is_the_owners(tmp_path, kind):
    pol = rules(tmp_path, None)
    assert answers(pol, kind, ANN)
    assert not answers(pol, kind, CAT) and not answers(pol, kind, BEN)


def test_the_page_reads_the_same_rights(tmp_path):
    pol = rules(tmp_path, "pause")
    led = SQLiteLedger()
    engine.apply(ev("WX-7", ANN, kind="issue.created", status="todo", labels=["impact-c"]), pol, led)
    assert words.check(pol, "ben", CONTROL, "pause", led, CONTROL) == ("pause", CONTROL)
    with pytest.raises(words.NoRight) as e:
        words.check(pol, "cat", CONTROL, "pause", led, CONTROL)
    assert "needs `pause` in people.yml" in str(e.value) and "ann and ben may say it" in str(e.value)
    pol = rules(tmp_path / "b", None)
    assert words.check(pol, "cat", CONTROL, "pause", led, CONTROL) == ("pause", CONTROL)
    with pytest.raises(words.NoRight) as e:
        words.check(pol, "dan", "WX-7", "expedite", led, CONTROL)
    assert "needs `release` in people.yml" in str(e.value)
