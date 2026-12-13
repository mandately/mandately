"""Consent: the bounds an issue's `## Consent` block sets, read as a person typed them (core/consent.py), and kept on
the request's row the way it stood when the work was released or started."""
from __future__ import annotations

import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from mandately.core import asks, brief, consent, engine, policy
from mandately.core.events import Actor, Event
from mandately.core.ledger import SQLiteLedger

PACK = Path(__file__).resolve().parents[1] / "src" / "mandately" / "packs" / "default"
T0 = datetime(2026, 11, 16, 9, 0, tzinfo=timezone.utc)
ANN, DEV = Actor("ann", "Ann"), Actor("dev", "Dev")
CLAUDE = Actor("claude", "Claude", "agent")


def test_a_block_reads_as_typed_escapes_and_bold_included():
    c = consent.parse("- scope: mandately:src/mandately/runner/\\*\n**scope:** **api:Dockerfile\\***\n"
                      "- keys: GITHUB\\_TOKEN\nvisual: https://example.org (the page)")
    assert c.scope == (("mandately", "src/mandately/runner/*"), ("api", "Dockerfile*"))
    assert c.keys == ("GITHUB_TOKEN",) and c.other == (("visual", "https://example.org (the page)"),)
    assert c.covers("acme/mandately", "src/mandately/runner/run.py") and not c.covers("mandately", "core/x.py")


def test_no_scope_line_binds_no_path_and_keys_none_binds_every_key():
    c = consent.parse("keys: none")
    assert c.scope is None and c.covers("api", "anything.py")
    assert c.keys == () and c.keys_outside(["X"]) == ["X"]
    assert consent.parse("").keys_outside(["X"]) == []


def test_blocks_add_up():
    c = consent.parse("scope: api:a/*") | consent.parse("scope: api:b/*\nkeys: K")
    assert c.covers("api", "a/1") and c.covers("api", "b/1") and c.keys == ("K",)


def test_stk_5509_a_parenthesised_part_of_a_path_is_kept_and_a_note_in_parentheses_after_it_is_dropped():
    """An Expo route group `(tabs)` is part of its path: `parse` cut every `(...)`, as the control plane's
    `scope_entries` did (tools/preapproval.py:429), so STK-5508's line for one file bound all of `app/app/`."""
    c = consent.parse("scope: acme/app:app/app/(tabs)/play.tsx")
    assert c.scope == (("acme/app", "app/app/(tabs)/play.tsx"),)
    assert c.covers("app", "app/app/(tabs)/play.tsx") and not c.covers("app", "app/app/game/round.tsx")
    assert consent.parse("scope: acme/app:a/b.py (why)").scope == (("acme/app", "a/b.py"),)
    assert consent.parse("scope: `acme/app:app/(tabs)/*` (the tabs), acme/app:a.py;(kept out) acme/app:b.py\n"
                         "keys: none (no key)").scope == (("acme/app", "app/(tabs)/*"), ("acme/app", "a.py"),
                                                          ("acme/app", "b.py"))
    assert consent.parse("keys: none (why)").keys == () and consent.parse("keys: K (the test one)").keys == ("K",)
    glob = consent.parse("scope: acme/app:app/app/?tabs?/index.tsx")       # the workaround on STK-4728, STK-5508
    assert glob.covers("app", "app/app/(tabs)/index.tsx") and not glob.covers("app", "app/app/x.tsx")
    assert consent.bounds_reply("scope +acme/app:app/app/(tabs)/play.tsx") == \
        "scope: acme/app:app/app/(tabs)/play.tsx"
    parent = consent.of_row({"description": "## Consent\nscope: acme/app:app/app/(tabs)/*\nkeys: none"})
    assert consent.inside(parent, "app", "app/app/(tabs)/play.tsx")       # as intake's `_widens` reads a child
    assert not consent.inside(parent, "app", "app/app/game/round.tsx")


def test_owner_names_must_match_repos_exactly_when_both_have_owners():
    c = consent.parse("scope: acme/api:src/*")
    assert c.covers("acme/api", "src/x") and not c.covers("other/api", "src/x") and c.covers("api", "src/x")


@pytest.fixture
def pol(tmp_path: Path) -> policy.PolicySet:
    d = tmp_path / ".mandately"
    shutil.copytree(PACK, d)
    (d / "people.yml").write_text("owner: [ann]\nroles:\n  release: [ann]\n  go: [ann]\n  ship: [ann]\nagents: [claude]\n")
    return policy.load(d)


def ev(kind, actor=DEV, minutes=0, eid="", ref="WX-1", **data):
    return Event("board", kind, T0 + timedelta(minutes=minutes), ref, actor, data, id=eid)


def test_the_description_binds_as_it_stood_at_the_start_and_a_release_holder_widens_it(pol):
    led = SQLiteLedger()
    engine.apply(ev("issue.created", eid="c", status="todo", consent_block="scope: api:src/a/*"), pol, led)
    engine.apply(ev("issue.status", minutes=1, eid="s", to="in_progress", consent_block="scope: api:src/a/*"), pol, led)
    engine.apply(ev("issue.comment", minutes=2, eid="x", text="edit", consent_block="scope: api:*"), pol, led)
    engine.apply(ev("issue.comment", minutes=3, eid="d", text="## Consent\nscope: api:src/b/\\*"), pol, led)
    engine.apply(ev("issue.comment", ANN, minutes=4, eid="a", text="## Consent\nscope: api:src/c/\\*"), pol, led)
    c = consent.of_row(led.get("board:WX-1").consent)
    assert c.covers("api", "src/a/1.py") and c.covers("api", "src/c/1.py")
    assert not c.covers("api", "src/b/1.py") and not c.covers("api", "other.py")


# STK-3196's consent comments as the board stores them (2026-11-11 and 12), the names reworded: the editor joined
# `scope:` to the heading, moved the path three lines down, and escaped the key's underscore.
STK_3196 = ("## Consent scope:\n\n\n\n acme-studio/web:renderer/AGENTS.md",
            "## Consent\nscope: web:renderer/AGENTS.md",
            "## Consent\n\nkeys: INFO\\_KEY")


def test_stk_3196s_blocks_as_stored_parse_to_their_lines(pol):
    led = SQLiteLedger()
    engine.apply(ev("issue.created", eid="c", status="todo", consent_block="scope: web:renderer/tests/*\n"
                                                                           "keys: none"), pol, led)
    for n, text in enumerate(STK_3196, 1):
        engine.apply(ev("issue.comment", ANN, minutes=n, eid=f"a{n}", text=text), pol, led)
    first = consent.parse(consent.section(STK_3196[0]))
    assert first.scope == (("acme-studio/web", "renderer/AGENTS.md"),) and first.keys is None
    c = consent.of_row(led.get("board:WX-1").consent)
    assert c.scope == (("web", "renderer/tests/*"), ("acme-studio/web", "renderer/AGENTS.md"),
                       ("web", "renderer/AGENTS.md"))
    assert c.keys == ("INFO_KEY",)


@pytest.mark.parametrize("block", [
    "*scope*: api:a/\\*\n_keys_: A\\_KEY",                       # italic around the kind
    "scope**:** api:a/\\*\nkeys*:* A\\_KEY",                     # bold or italic around the separator
    "scope\\_:\\_ api:a/\\*\n**keys**: A\\_KEY",
    "scope: **api:a/\\***\nkeys: **A\\_KEY**",                   # bold around a path or a key
    "scope: *api:a/\\**\nkeys: _A\\_KEY_",                       # italic around them
    "scope: \\_api:a/\\*\\_\nkeys: \\*A\\_KEY\\*",
    "**scope:**\n\napi:a/\\*\n\n*keys:*\n\nA\\_KEY",             # a line the editor split
    "scope:\n- api:a/\\*\n\nkeys:\n- **A\\_KEY**",               # its entries as a list below it
])
def test_a_line_reads_through_the_editors_markup(block):
    c = consent.parse(block)
    assert c.scope == (("api", "a/*"),) and c.keys == ("A_KEY",), block


def test_a_split_line_takes_the_lines_below_it_up_to_a_blank_line_or_the_next_kind():
    c = consent.parse("scope:\n\napi:a/*\napi:b/*\n\nThe rest is prose: api:c/*.\nkeys:\nscope: api:d/*")
    assert c.scope == (("api", "a/*"), ("api", "b/*"), ("api", "d/*")) and c.keys is None
    assert consent.parse(consent.section("## Consent (agreed on the call)\nscope: api:a/*")).scope == (("api", "a/*"),)
    assert consent.parse(consent.section("## **Consent** keys: none")).keys == ()


# STK-3492: a block a person who may release posts on an ask's own sub-issue counts for the work the ask is for, as a
# word said there does (STK-3474 and STK-3479 under STK-3387, 2026-11-13: both blocks were dropped).
WIDER = "## Consent\nscope: api:.github/workflows/\\*"
HELD = ".github/workflows/ci.yml"         # a path the default pack's go_paths hold, so the merge check reads scope


def test_a_block_on_an_ask_issue_widens_the_work_it_asks_for(pol):
    led = SQLiteLedger()
    events = [ev("issue.created", eid="c1", status="todo", consent_block="scope: api:src/\\*\nkeys: none"),
              ev("issue.created", ANN, 1, "c2", "WX-2", status="todo", title="WX-1 ask: may it change CI?",
                 metadata={"ledger_kind": "ask"}, parent="WX-1"),
              ev("issue.comment", ANN, 2, "a1", "WX-2", text=f"Yes.\n\n{WIDER}")]
    for e in events:
        engine.apply(e, pol, led)
    work = led.get("board:WX-1")
    assert [(c["by"], c["event"], c["text"]) for c in work.consent["comments"]] == [
        ("ann", "a1", "scope: api:.github/workflows/\\*")]
    assert engine.consent_of("WX-1", pol, led).covers("api", HELD)
    assert engine.outside_consent("WX-1", "api", [HELD, "infra/x.tf"], pol, led) == ["infra/x.tf"]
    assert "api:.github/workflows/*" in brief.bounds("WX-1", work, led, pol)
    # the brief's own replay of the board's histories (core.brief `read`) reads it the same way
    replayed = brief.replay(events, pol)
    assert "api:.github/workflows/*" in brief.bounds("WX-1", replayed.get("board:WX-1"), replayed, pol)
    # recorded twice, it is there once
    engine.apply(events[-1], pol, led)
    engine._take_consent(events[-1], led.get("board:WX-2"), pol, led)
    assert len(led.get("board:WX-1").consent["comments"]) == 1


def test_an_agents_ask_on_an_issue_with_no_parent_widens_the_work_its_for_line_names(pol):
    led = SQLiteLedger()
    ask = asks.Ask(ref="WX-2", needs="go", who=["ann"], what="May it change CI?", why="It is a held path.",
                   options=[("go", "it changes CI")], recommended="go", if_no_answer="It waits.", tool=True,
                   about="WX-1")
    events = [ev("issue.created", eid="c1", status="todo", consent_block="scope: api:src/\\*"),
              ev("issue.created", ANN, 1, "c2", "WX-2", status="todo", title="WX-1 ask: may it change CI?",
                 metadata={"ledger_kind": "ask"}),
              ev("issue.comment", CLAUDE, 2, "q1", "WX-2", text=ask.text()),
              ev("issue.comment", ANN, 3, "a1", "WX-2", text=WIDER)]
    for e in events:
        asks.track(e, engine.apply(e, pol, led), pol, led)
    assert [c["event"] for c in led.get("board:WX-1").consent["comments"]] == ["a1"]
    assert engine.consent_of("WX-1", pol, led).covers("api", HELD)


@pytest.mark.parametrize("actor, edited", [
    (CLAUDE, False),                    # an agent's block
    (DEV, False),                       # a person without `release`
    (ANN, True),                        # an edited comment
])
def test_a_block_on_an_ask_issue_from_anyone_else_or_edited_adds_nothing_to_the_work(pol, actor, edited):
    led = SQLiteLedger()
    for e in [ev("issue.created", eid="c1", status="todo", consent_block="scope: api:src/\\*"),
              ev("issue.created", ANN, 1, "c2", "WX-2", status="todo", title="WX-1 ask: may it change CI?",
                 metadata={"ledger_kind": "ask"}, parent="WX-1"),
              ev("issue.comment", actor, 2, "a1", "WX-2", text=WIDER, edited=edited)]:
        engine.apply(e, pol, led)
    assert not led.get("board:WX-1").consent.get("comments")
    assert not engine.consent_of("WX-1", pol, led).covers("api", HELD)
    assert engine.outside_consent("WX-1", "api", [HELD], pol, led) == [HELD]


def test_a_block_on_a_sub_issue_that_is_no_ask_stays_on_it(pol):
    led = SQLiteLedger()
    for e in [ev("issue.created", eid="c1", status="todo", consent_block="scope: api:src/\\*"),
              ev("issue.created", ANN, 1, "c2", "WX-2", status="todo", title="Build the form", parent="WX-1"),
              ev("issue.comment", ANN, 2, "a1", "WX-2", text=WIDER)]:
        engine.apply(e, pol, led)
    assert not led.get("board:WX-1").consent.get("comments")
    assert [c["event"] for c in led.get("board:WX-2").consent["comments"]] == ["a1"]
