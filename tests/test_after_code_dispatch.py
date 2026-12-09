"""An item whose `after_kind` mark is `code` is given out once the code of what its `after` names is live, not once
that closes (STK-4278, STK-4170 finding D): dispatch's own `after` check (core.dispatch `gate`) held a sibling until its
close and the request itself until its own land, and read no `after_kind`, so the `waits` row STK-4169 wrote for such an
item (`[after_open, mark.after_kind is code, not after_live]`) never decided. Live case: STK-4261, planned at 17:40Z on
2026-11-25 under STK-4233 (planned onto itself) as `after: STK-4233`, `after_kind: code`; its dispatch said "it waits
for STK-4233 to close (its `after`)" (seq 149815).

End to end on test_plan_dispatch.py's Multica-shaped board, as test_plan_handoff.py runs it, with the `waits` rows a team
writes for such items (STK-4169)."""
from __future__ import annotations

import json
from datetime import timedelta
from pathlib import Path

import pytest

from mandately.core import dispatch, engine, policy
from mandately.core.events import Actor, Event
from mandately.core.ledger import Row, SQLiteLedger
from fake_http import T0
from test_plan_dispatch import ITEMS, assigned, planner_call, reg, rules  # noqa: F401
from test_plan_handoff import board, pass_  # noqa: F401

CODE_WAITS = """waits:
  holds:
    - {when: [after_open, mark.after_kind is code, not after_live], then: after, why: it waits for its after's code}
    - {when: [after_open, not mark.after_kind is code], then: after, why: an issue its after mark names is still open}
    - {when: [day_to_come], then: date, why: its day is still to come}
    - {when: [parked_mark, not released_since_park], then: parked, why: it is parked}
    - {when: [person_wait, not released_since_wait, not named_closed], then: person, why: it waits on someone}
    - {when: [above_waits], then: above, why: open work above it waits}
    - {when: [], then: none, why: nothing holds it}
"""
WHO = Actor("agent-claude", "Claude", "agent")


@pytest.fixture
def pol(rules: Path) -> policy.PolicySet:  # noqa: F811 - the rules with the code row
    f = rules / "lifecycle.yml"
    text = f.read_text()
    start = text.index("\nwaits:\n")
    f.write_text(text[:start + 1] + CODE_WAITS + text[text.index("  box:", start):])
    return policy.load(rules)


def merge(pol, led, b, issue: str, n: int, sha: str) -> None:
    """`issue`'s change wexby/api#`n` opens and merges as `sha`."""
    at = T0 + timedelta(minutes=b.clock + 1)
    data = {"repo": "wexby/api", "number": n, "title": f"{issue}: the change", "issue": issue, "issue_from": "title",
            "author": "agent-claude", "author_type": "agent", "paths": ["src/form.py"]}
    engine.apply(Event("git", "pr.opened", at, f"wexby/api#{n}", WHO, data, id=f"gh:{n}:opened"), pol, led)
    engine.apply(Event("git", "pr.merged", at, f"wexby/api#{n}", WHO, {**data, "sha": sha}, id=f"gh:{n}:merged"),
                 pol, led)


def live(led, b, sha: str) -> None:
    """The stack runs `sha` from now (follow-main's mark, core.waits RUNS)."""
    led.set_mark("runs:wexby/api", json.dumps({"commit": sha,
                                               "at": (T0 + timedelta(minutes=b.clock)).isoformat()}))


def waits_said(led, key: str) -> list[str]:
    return [t.reason for t in led.transitions(f"board:{key}") if t.rule == dispatch.WAITS_RULE]


def test_stk_4261_an_item_after_its_own_request_for_its_code_waits_for_that_code_live_not_its_merge(pol, reg, board):
    """STK-4261's events: the request planned onto itself (item 1), the item after it with `after_kind: code`. Its
    own merge is not enough: the item is given once the stack runs that merge."""
    b, led = board, SQLiteLedger()
    pass_(pol, reg, b, led, first=True)
    b.say("WX-7", "release")
    pass_(pol, reg, b, led)
    b.run("WX-7", "t-plan", "a-planner")
    r = planner_call(pol, reg, b, {"issue": "WX-7", "items": [{"key": "WX-7", "role": "Builder"},
                                                              {**ITEMS[1], "after": [1], "after_kind": "code"}]})
    assert not r["isError"], r
    (tester,) = r["structuredContent"]["filed"]
    assert b.issues[tester]["metadata"]["after_kind"] == "code"
    pass_(pol, reg, b, led)
    assert ("WX-7", "a-builder", None) in assigned(b) and tester not in [k for k, _, _ in assigned(b)]
    merge(pol, led, b, "WX-7", 41, "0000041aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa")
    b.tick(2)
    pass_(pol, reg, b, led)
    assert tester not in [k for k, _, _ in assigned(b)]             # merged, not live
    assert waits_said(led, tester)[-1] == "Not given out: it waits for WX-7's code to be live (its `after`)."
    live(led, b, "0000041aaaaa")
    b.tick(2)
    pass_(pol, reg, b, led)
    assert (tester, "a-tester", None) in assigned(b)


def test_an_item_after_a_sibling_for_its_code_is_given_once_that_code_is_live_while_the_sibling_is_open(pol, reg, board):
    """A sibling's merged change, live where it runs, lets the item go while the sibling stays open (here a person's
    step on it holds its close); an item after it with no `after_kind` keeps waiting for the close."""
    b, led = board, SQLiteLedger()
    pass_(pol, reg, b, led, first=True)
    b.say("WX-7", "release")
    pass_(pol, reg, b, led)
    b.run("WX-7", "t-plan", "a-planner")
    r = planner_call(pol, reg, b, {"issue": "WX-7", "items": [ITEMS[0], {**ITEMS[1], "after": [1], "after_kind": "code"},
                                                              {**ITEMS[2], "after": [1]}]})
    assert not r["isError"], r
    first, tester, plain = r["structuredContent"]["filed"]
    pass_(pol, reg, b, led)
    assert [k for k, _, _ in assigned(b) if k != "WX-7"] == [first]
    at = T0 + timedelta(minutes=b.clock)                             # a person's step on it keeps it open
    led.put(Row("board:WX-90", "step", "filed", at, at, refs=[f"board:{first}"], data={"blocks": first}))
    merge(pol, led, b, first, 42, "0000042bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb")
    b.tick(2)
    pass_(pol, reg, b, led)
    assert tester not in [k for k, _, _ in assigned(b)]             # merged, not live
    live(led, b, "0000042bbbbb")
    b.tick(2)
    pass_(pol, reg, b, led)
    assert led.get(f"board:{first}").closed is None                 # the sibling is still open
    assert (tester, "a-tester", None) in assigned(b)
    assert plain not in [k for k, _, _ in assigned(b)]              # a plain `after` waits for the close
