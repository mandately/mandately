"""`stuck` reads dispatch's own gate (STK-5838): work dispatch holds back is never named as work that nothing it names
holds, unless only an agent's fix ends the reason, and then `blocks` says the reason.

The watch's `stuck` came back twice in 14 days on work dispatch held correctly: a reopened request waiting for a person's
`release` (STK-5243, which STK-5676 then read alone in core.health `_named_wait`) and an item whose `after` stood only on
its plan comment (STK-5767, which core.waits reads only from metadata). `_named_wait` kept its own list of waits beside
dispatch's. These walk every reason dispatch's `shut_why` and `held_back` hold work back for (each `Quiet` or `Held` they
return), read from their code, so a reason added to them later is walked too and fails here until its case is built.

A hold's end restarts `stuck`'s clock (STK-5838, the 29 December time): STK-5570's `waits_on` time came at 00:30, and
`stuck` named it that minute, from its last move the day before, and nothing woke anyone at the wait's end. So each
case whose hold a person, another issue or Mandately's own pass ends (`ENDED`) also ends it at NOW, after the work stood
still past MACHINE_AFTER while held: `stuck` does not name it that minute, and names it once MACHINE_AFTER has passed
with nothing moving it. A wait in the work's `waits_on` mark is a case for each way one ends (`WAITS`, read from
core.waits ENDS, plus a day or a time), and its end wakes its holder (core.reactions `_wait_answered`): a kind added to
ENDS without its end here fails.

Every name and time here is made up for the test."""
from __future__ import annotations

import ast
import inspect
import re
import textwrap
from datetime import timedelta

from types import SimpleNamespace

import pytest

from mandately.core import control, dispatch, health, needs_you, reactions, spend, waits
from mandately.core.ledger import Row, SQLiteLedger, Transition
from test_flow_findings import ANN, NOW, ago, found, held, issue, said
from test_headline_health import pol, rules  # noqa: F401 - `pol`, `rules` are fixtures

RELEASE = {"start": "release", "holders": [ANN]}
CONTROL = "WX-99"
END = NOW + timedelta(minutes=1)                # when each hold ends (`ENDED`), held at NOW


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


def released(led, key: str, at=None) -> None:
    said(led, f"board:{key}", at or ago(8), ANN, rule="command.release", verdict="proceed", event=f"r-{key}-{at}")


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


def closed(led, key: str) -> None:
    row = led.get(f"board:{key}")
    row.state, row.closed, row.outcome, row.updated = "done", END, "done", END
    led.put(row)


def waiting(kind: str):
    """A case: WX-1, released, whose `waits_on` mark waits on `kind`'s end of WX-50 (a day or a time: END's)."""
    def case(pol, led) -> str:
        issue(led, "WX-50", state="in_progress", route={"kind": "request", **RELEASE})
        rid = alone(led, RELEASE)
        released(led, "WX-1")
        row = led.get(rid)
        row.data["metadata"] = {"waiting_on": "2026-12-02T12:01Z: the export" if kind == "day" else
                                f"{kind} WX-50: its end"}
        led.put(row)
        return rid
    case.__name__ = f"waits_{kind}"
    return case


WAITS = [waiting(k) for k in (*waits.ENDS, "day")]
CASES = [unreleased, unreleasable, paused, unadmitted, roleless, being_planned, item_unreleased, after_close,
         after_code, unserved, unpaid, declined, person_held, *WAITS]


def _admit(pol, led) -> None:
    req = led.get("board:WX-7")
    req.data["admission"] = {"verdict": "admit", "why": "a slot is free", "at": END.isoformat()}
    led.put(req)


def _planned(pol, led) -> None:                # its plan written, the planning agent's run on it ended
    row = led.get("board:WX-31")
    row.data.pop("planning")
    led.put(row)
    led.put(Row(id="board:WX-31/runs/r1", kind="run", state="done", opened=ago(1), updated=END, closed=END,
                data={"request": "WX-31"}))


def _agreed(pol, led) -> None:                 # a person agreed the outcome item it serves, answering the ask
    req = led.get("board:WX-7")
    req.data["outcomes"] = {"agreed": ["1", "2"]}
    led.put(req)
    led.put(Row(id="ask:WX-31:1", kind="ask", state="answered", opened=ago(7), updated=END, closed=END,
                outcome="ok", refs=["board:WX-31"], data={"needs": "decide"}))


def _approved(pol, led) -> None:
    step = led.get(spend.step_id("WX-7", "c-1"))
    step.state, step.data["approved_at"] = "approved", END.isoformat()
    led.put(step)


# How each case's hold ends at END, by whose act its reason names (`Held.ends` other than an agent's fix)
ENDED = {"unreleased": lambda pol, led: released(led, "WX-1", END),
         "paused": lambda pol, led: said(led, f"board:{CONTROL}", END, ANN, rule=control.RESUME, verdict="proceed"),
         "unadmitted": _admit, "being_planned": _planned,
         "item_unreleased": lambda pol, led: released(led, "WX-31", END),
         "after_close": lambda pol, led: closed(led, "WX-40"),
         "after_code": lambda pol, led: closed(led, "WX-40"),     # no change of it to go live: its close
         "unserved": _agreed, "unpaid": _approved,
         **{f"waits_{k}": {"released": lambda pol, led: released(led, "WX-50", END),
                           "day": lambda pol, led: None}.get(k, lambda pol, led: closed(led, "WX-50"))
            for k in (*waits.ENDS, "day")}}
WAIT_ENDS = {"answered", "released", "closed", "merged", "live", "day"}     # each one's end above, read by kind


def gate(pol, led, rid: str, now=NOW) -> str | None:
    """Why dispatch holds the work back, as its pass reads it (core.dispatch `why_held`)."""
    levers = control.levers(control.at_issue(led), led)
    return dispatch.why_held(led.get(rid), pol, led, None, now, levers)


@pytest.mark.parametrize("case", CASES, ids=lambda c: c.__name__)
def test_work_dispatch_holds_back_is_stuck_only_for_an_agents_fix_and_then_says_why(pol, case):
    led = case_ledger()
    rid = case(pol, led)
    why = gate(pol, led, rid)
    assert isinstance(why, dispatch.Held) and why.ends in dispatch.ENDS, why     # whose act ends it is chosen
    found_ = [i for i in held(pol, led) if i["row"] == rid]
    if why.ends == "agent":
        assert [i.get("blocks") for i in found_] == [[
            "nothing it names holds it, and it stood still in `backlog` with no run on it",
            f"dispatch holds it back: {why}"]]
        return
    assert found_ == [], why                    # a wait something named holds: neither stuck nor machine-held
    ENDED[case.__name__](pol, led)              # its hold ends at END, after it stood still 7 hours while held
    assert getattr(gate(pol, led, rid, END), "ends", "agent") == "agent", gate(pol, led, rid, END)
    stuck = lambda now: [i for k in ("stuck", "machine_held") for i in found(pol, led, k, now)   # noqa: E731
                         if i["row"] == rid]
    assert stuck(END) == [], "named the minute its hold ended"
    assert stuck(END + health.MACHINE_AFTER - timedelta(minutes=1)) == []
    assert [i.get("blocks") for i in stuck(END + health.MACHINE_AFTER)] == [
        ["nothing it names holds it, and it stood still in `backlog` with no run on it"]]
    if case in WAITS:                           # the wait's end wakes its holder, a day or a time included
        kind = case.__name__.removeprefix("waits_")
        assert kind in WAIT_ENDS, f"a wait on {kind} with no end here"
        fact = reactions._wait_answered(led.get(rid), SimpleNamespace(policy=pol, ledger=led, now=END))
        assert fact is not None and fact.at == END, fact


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
