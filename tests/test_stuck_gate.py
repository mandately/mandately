"""`stuck` reads dispatch's own gate (STK-5838): work dispatch holds back is never named as work that nothing it names
holds, unless only an agent's fix ends the reason, and then `blocks` says the reason.

The watch's `stuck` came back twice in 14 days on work dispatch held correctly: a reopened request waiting for a person's
`release` (STK-5243, which STK-5676 then read alone in core.health `_named_wait`) and an item whose `after` stood only on
its plan comment (STK-5767, which core.waits reads only from metadata). `_named_wait` kept its own list of waits beside
dispatch's. These walk every reason dispatch's `shut_why` and `held_back` hold work back for (each `Quiet` or `Held` they
return), read from their code, so a reason added to them later is walked too and fails here until its case is built.

Every name and time here is made up for the test."""
from __future__ import annotations

import ast
import inspect
import re
import textwrap

import pytest

from mandately.core import control, dispatch, needs_you, spend
from mandately.core.ledger import Row, SQLiteLedger, Transition
from test_flow_findings import ANN, NOW, ago, held, issue, said
from test_headline_health import pol, rules  # noqa: F401 - `pol`, `rules` are fixtures

RELEASE = {"start": "release", "holders": [ANN]}
CONTROL = "WX-99"


def reasons() -> list[tuple[str, int, re.Pattern | None]]:
    """(function, place, the words it says) for each reason `shut_why` and `held_back` return: every `Quiet(...)` and
    `Held(...)` of their code, an f-string's `{...}` read as any words, each side of an `if`/`else` apart, and words a
    `+` adds as there or not.
    A reason given by a name (a paid step's, from core.spend) says None: a case whose words no other reason says is
    its."""
    out = []
    for fn in (dispatch.shut_why, dispatch.held_back):
        tree = ast.parse(textwrap.dedent(inspect.getsource(fn)))
        calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and
                 n.func.id in ("Quiet", "Held")]
        for place, call in enumerate(sorted(calls, key=lambda n: n.lineno)):
            words = _words(call.args[0])
            out += [(fn.__name__, place, None)] if words is None else \
                [(fn.__name__, place, re.compile(w)) for w in words]
    return out


def _words(node) -> list[str] | None:
    if isinstance(node, ast.Constant):
        return [re.escape(node.value)]
    if isinstance(node, ast.JoinedStr):
        return ["".join(re.escape(v.value) if isinstance(v, ast.Constant) else ".+?" for v in node.values)]
    if isinstance(node, ast.IfExp):
        return [*_words(node.body), *_words(node.orelse)]
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):     # words added on: one reason, either way
        return [f"{a}(?:{'|'.join(_words(node.right))})" for a in _words(node.left)]
    return None


def entered(led, key: str, h: float = 7) -> None:
    """`key` entered `backlog` `h` hours ago: past MACHINE_AFTER with no time limit there (its owner is no one the
    Inbox lists it for), so `machine_held` reads it."""
    led.record(Transition(f"board:{key}", ago(h), "backlog", ANN, "person", from_state="todo", event=f"e-{key}"))


def released(led, key: str) -> None:
    said(led, f"board:{key}", ago(8), ANN, rule="command.release", verdict="proceed", event=f"r-{key}")


def planned(led, item: dict | None = None, req: dict | None = None, **row) -> str:
    """WX-7, released, planned onto its item WX-31 (its fields `item`), in `backlog` seven hours: the item's row."""
    issue(led, "WX-7", state="building", route={"kind": "request", **RELEASE},
          plan=[{"key": "WX-31", "title": "Build it", "role": "Builder", "order": 1, **(item or {})}], **(req or {}))
    released(led, "WX-7")
    issue(led, "WX-31", state="backlog", parent="WX-7", route={"kind": "item", "start": "parent"}, **row)
    entered(led, "WX-31")
    return "board:WX-31"


def case_ledger() -> SQLiteLedger:
    """A ledger whose Inbox was kept an hour ago: work it does not list is on no person's (core.timeouts
    `on_a_person`)."""
    led = SQLiteLedger()
    led.set_mark(needs_you.KEPT, ago(1).isoformat())
    return led


def alone(led, route: dict) -> str:
    """WX-1, a request with no plan, in `backlog` seven hours."""
    issue(led, "WX-1", state="backlog", route={"kind": "request", **route})
    entered(led, "WX-1")
    return "board:WX-1"


def unreleased(pol, led) -> str:               # STK-5243: a person's `release` ends it
    return alone(led, RELEASE)


def unreleasable(pol, led) -> str:             # no one may release it: only an agent's fix moves it
    return alone(led, {"start": "release", "holders": []})


def paused(pol, led) -> str:
    led.set_mark(control.MARK, CONTROL)
    issue(led, CONTROL, state="todo", route={"kind": "control"})
    said(led, f"board:{CONTROL}", ago(9), ANN, rule=control.PAUSE, verdict="proceed")
    rid = alone(led, RELEASE)
    released(led, "WX-1")
    return rid


def unadmitted(pol, led) -> str:
    pol.selection = {"params": {}}
    return planned(led)


def roleless(pol, led) -> str:
    return planned(led, {"role": ""})


def being_planned(pol, led) -> str:
    return planned(led, planning={"agent": "agent-claude", "at": ago(7).isoformat()})


def item_unreleased(pol, led) -> str:          # an item that waits for a release of its own
    rid = planned(led, {"serves": "2"}, {"outcomes": {"agreed": ["1"]}})
    issue(led, "WX-31", state="backlog", parent="WX-7", route={"kind": "item", **RELEASE})
    return rid


def after_close(pol, led) -> str:              # STK-5767: its `after` stands on the plan comment alone
    issue(led, "WX-40", state="in_progress")
    return planned(led, {"after": ["WX-40"]})


def after_code(pol, led) -> str:
    issue(led, "WX-40", state="in_progress")
    return planned(led, {"after": ["WX-40"]}, md={"after_kind": "code"})


def unserved(pol, led) -> str:                 # its outcome item is not on the agreed list: an ask waits on a person
    rid = planned(led, {"serves": "2"}, {"outcomes": {"agreed": ["1"]}})
    issue(led, "WX-31", state="backlog", parent="WX-7", route={"kind": "item", "start": "alone"})
    return rid


def _paid(led, state: str, closed: bool = False) -> str:
    rid = planned(led, {"comment": "c-1"})
    at = ago(8)
    led.put(Row(spend.step_id("WX-7", "c-1"), "spend", state, at, at, closed=at if closed else None,
                      data={"usd": 40.0, "kind": "gpu", "declined": "too dear"}))
    return rid


def unpaid(pol, led) -> str:                   # its paid step waits for the owner's `go`
    return _paid(led, "over_pot")


def declined(pol, led) -> str:                 # its paid step was declined: only a new plan starts it
    return _paid(led, "declined", closed=True)


def person_held(pol, led) -> str:              # STK-5872: `holders` keeps it for the person holding it, not the plan's
    return planned(led, assignee=ANN, assignee_type="person")


CASES = [unreleased, unreleasable, paused, unadmitted, roleless, being_planned, item_unreleased, after_close,
         after_code, unserved, unpaid, declined, person_held]


def gate(pol, led, rid: str) -> str | None:
    """Why dispatch holds the work back, as its pass reads it (core.dispatch `why_held`)."""
    levers = control.levers(control.at_issue(led), led)
    return dispatch.why_held(led.get(rid), pol, led, None, NOW, levers)


@pytest.mark.parametrize("case", CASES, ids=lambda c: c.__name__)
def test_work_dispatch_holds_back_is_stuck_only_for_an_agents_fix_and_then_says_why(pol, case):
    led = case_ledger()
    rid = case(pol, led)
    why = gate(pol, led, rid)
    assert isinstance(why, dispatch.Held) and why.ends in dispatch.ENDS, why     # whose act ends it is chosen
    found = [i for i in held(pol, led) if i["row"] == rid]
    if why.ends != "agent":
        assert found == [], why                 # a wait something named holds: neither stuck nor machine-held
    else:
        assert [i.get("blocks") for i in found] == [[
            "nothing it names holds it, and it stood still in `backlog` with no run on it",
            f"dispatch holds it back: {why}"]]


def test_each_reason_dispatch_holds_work_back_for_has_its_case(rules):
    """Every reason of `shut_why` and `held_back` (`reasons`) is the reason of a case above: a reason added to them
    without a case, and so without a choice of whose act ends it, fails here."""
    from mandately.core import policy
    said_by = {}
    for case in CASES:
        pol, led = policy.load(rules), case_ledger()
        why = gate(pol, led, case(pol, led))
        said_by[case.__name__] = why
    walked = reasons()
    assert len(walked) >= 10                    # the walk reads their code: nine places, one of them two reasons
    left = []
    for fn, place, words in walked:
        if words is not None:
            hit = [c for c, why in said_by.items() if why and words.fullmatch(why)]
        else:                                   # a name's reason: one no reason with words says
            hit = [c for c, why in said_by.items() if why and not any(
                w is not None and w.fullmatch(why) for _, _, w in walked)]
        if not hit:
            left.append(f"{fn} #{place}: {words.pattern if words else 'a reason given by a name'}")
    assert left == [], "a reason dispatch holds work back for with no case here"
