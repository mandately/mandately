"""Likely twins (STK-3040): a request admitted while other open work reads like it gets one note naming that work, never
a refusal. The rule is the control plane's `cp/sameness.py` (STK-2236), its keys the board's: the cases below
are its own pairs, renamed.

The note end to end through `watch.run_once`, with the real Multica connection on test_plan_dispatch.py's board, with
and without a selection.yml (admission by the rows, or the first item given)."""
from __future__ import annotations

from datetime import datetime, timezone

import pytest

from conftest import no_filing
from mandately.core import repeats, twins
from mandately.core.ledger import Row, SQLiteLedger
from mandately.core.policy import PolicySet
from test_plan_dispatch import (CONSENT, ITEMS, assigned, pass_, planner_call, pol, reg, released,  # noqa: F401
                                rules, selecting, text)

AT = datetime(2026, 11, 16, 9, 0, tzinfo=timezone.utc)


def row(key: str, title: str, **data) -> Row:
    return Row(id=f"board:{key}", kind="request", state="todo", opened=AT, updated=AT, data={"title": title, **data})


def pair(led: SQLiteLedger, pol: PolicySet, a: Row, b: Row) -> bool:
    for r in (a, b):
        led.put(r)
    return [r.id for r in twins.twins(a, pol, led)] == [b.id]


@pytest.mark.parametrize("a, b", [
    ("Drain the learnings queue into the catalog", "Drain the learnings queue into the catalogue"),     # title
    ("Turnstile: read the token on signup", "Read the signup token from Turnstile"),                   # source, below
])
def test_two_issues_read_alike_by_title_or_by_the_issue_both_cite(pol, a, b):
    led = SQLiteLedger()
    cites = {} if a.startswith("Drain") else {"cites": ["WX-940"]}
    assert pair(led, pol, row("WX-170", a, **cites), row("WX-183", b, **cites))
    assert twins.alike(row("WX-170", a, **cites), row("WX-183", b, **cites)) == ("title" if not cites else "source")
    # the same two titles citing different issues, or none, read as two pieces of work
    if cites:
        led = SQLiteLedger()
        assert not pair(led, pol, row("WX-170", a, cites=["WX-940"]), row("WX-183", b, cites=["WX-941"]))


@pytest.mark.parametrize("a, b, why", [
    (row("WX-1", "Class fix for the asks", metadata={"signature": "host/asks"}),
     row("WX-2", "Class fix for the asks", metadata={"signature": "gate/asks"}), "signature"),
    (row("WX-1", "Ship the api through the rollout"), row("WX-2", "Follow-ups: ship the api through the rollout"),
     "follow-ups"),
    (row("WX-1", "Ship the api through the rollout"), row("WX-2", "Ship the api through the rollout", parent="WX-1"),
     "lineage"),
    (row("WX-1", "WX-40 host: ship through the rollout"), row("WX-2", "WX-41 host: ship through the rollout"),
     "subject"),
    (row("WX-1", "Submit 1.3.1 build 28 for review"), row("WX-2", "Submit 1.3.1 build 29 for review"), "numbers"),
])
def test_what_tells_two_alike_issues_apart(pol, a, b, why):
    led = SQLiteLedger()
    assert twins.alike(a, b) is not None and twins.told_apart(a, b, led, pol) == why
    assert not pair(led, pol, a, b)


def test_two_children_of_one_request_doing_one_job_are_twins_and_asks_steps_and_closed_work_never(pol):
    led = SQLiteLedger()
    led.put(row("WX-1", "Fix the one CI collection failure"))
    assert pair(led, pol, row("WX-2", "Fix the one CI collection failure", parent="WX-1"),
                row("WX-3", "Fix the one CI collection failure", parent="WX-1"))
    for other in (row("WX-3", "Fix the one CI collection failure", route={"kind": "ask"}),
                  row("WX-3", "Fix the one CI collection failure", route={"kind": "step"})):
        assert not pair(led, pol, row("WX-2", "Fix the one CI collection failure", parent="WX-1"), other)
    closed = row("WX-3", "Fix the one CI collection failure")
    closed.closed = AT
    assert not pair(led, pol, row("WX-2", "Fix the one CI collection failure", parent="WX-1"), closed)



# --- Mandately's own repeat requests (STK-4972) ----------------------------------------------------------------------
def repeat(led: SQLiteLedger, key: str, kind: str, cause: str = "", rnd: int = 1, signed: bool = False) -> Row:
    """A request core.repeats filed for `kind` and `cause`, with its `repeat:*` row; `signed`: filed since STK-4972,
    with the signature mark, else before it, with none."""
    led.put(Row(id=f"repeat:{':'.join(filter(None, (kind, cause)))}/{rnd}", kind="repeat", state="open", opened=AT,
                updated=AT, refs=[f"board:{key}"], data={"kind": kind, "round": rnd, "issue": key,
                                                         **({"cause": cause} if cause else {})}))
    what = f"{kind} ({cause})" if cause else kind
    return row(key, f"A finding keeps coming back: {what}, 2 times in 14 days",
               metadata={"kind": "defect", **({"signature": repeats.signature(kind, cause)} if signed else {})})


@pytest.mark.parametrize("signed", [False, True])
@pytest.mark.parametrize("a, b", [(("twins", ""), ("failed_jobs", "")), (("twins", ""), ("main", "")),
                                  (("refused", "command.release"), ("refused", "command.go"))])
def test_two_repeat_requests_for_different_kinds_or_causes_are_not_twins(pol, signed, a, b):
    led = SQLiteLedger()
    ra, rb = repeat(led, "WX-4939", *a, signed=signed), repeat(led, "WX-4943", *b, signed=signed)
    assert twins.alike(ra, rb) == "title" and twins.told_apart(ra, rb, led, pol) == "signature"
    assert not pair(led, pol, ra, rb)


@pytest.mark.parametrize("signed", [False, True])
def test_two_repeat_requests_for_one_kind_and_cause_still_are(pol, signed):
    led = SQLiteLedger()
    assert pair(led, pol, repeat(led, "WX-4939", "refused", "command.go", signed=signed),
                repeat(led, "WX-4943", "refused", "command.go", rnd=2, signed=signed))


def test_a_repeat_request_and_another_issue_that_reads_alike_are_still_twins(pol):
    led = SQLiteLedger()
    assert pair(led, pol, repeat(led, "WX-4939", "twins"),
                row("WX-50", "A finding keeps coming back: twins, 2 times in 14 days"))


# --- the note at admission -------------------------------------------------------------------------------------------
def file_request(pol, reg, b, title: str, item: str, first_line: str = "") -> str:
    """A released request with its Planner's run, planned into one item for the Builder."""
    key = b.file(title, f"{first_line or title}.\n\n## Consent\n{CONSENT}\n", {"impact": "C"}, ("member", "u-ann"),
                 status="todo")
    b.say(key, "release")
    b.run(key, f"t-plan-{key}", "a-planner")
    r = planner_call(pol, reg, b, {"issue": key, "items": [{"title": item, "brief": "Build it.", "role": "Builder"}]},
                     task=f"t-plan-{key}")
    assert not r["isError"], text(r)
    return key


def notes(b) -> list[tuple[str, str]]:
    """The twin notes the board took: (issue, text), in the order posted."""
    posted = sorted((e["created_at"], k, e["content"]) for k, tl in b.timelines.items() for e in tl
                    if "was admitted. It reads like" in e.get("content", ""))
    return [(k, c) for _, k, c in posted]


def test_without_selection_yml_the_first_item_given_admits_and_a_twin_gets_one_note(rules, released):
    pol, reg = selecting(rules, None)
    no_filing(pol)                          # not about the filing check
    b, led = released, SQLiteLedger()
    planner_call(pol, reg, b, {"issue": "WX-7", "items": ITEMS[:1]})
    one = file_request(pol, reg, b, "Mirror the login form on the web", "Copy the markup")
    pass_(pol, reg, b, led, first=True)
    assert notes(b) == []                         # filed alone: nothing reads like it
    two = file_request(pol, reg, b, "Mirror the login form on the web (again)", "Port the styles")
    pass_(pol, reg, b, led)
    assert notes(b) == [(two, f"{two} was admitted. It reads like an open issue: {one}, Mirror the login form on the "
                              "web. If it is the same work, close one of them. Mandately changes nothing either way.\n\n"
                              f"{pol.signature}")]
    (t,) = [t for t in led.transitions(f"board:{two}") if t.rule == twins.RULE]
    assert t.actor == "mandately" and t.verdict == "record" and t.reason == notes(b)[0][1].removesuffix(f"\n\n{pol.signature}")
    assert led.get(f"board:{one}").data["twins"]["keys"] == []         # checked once, at its own admission
    for _ in range(2):
        pass_(pol, reg, b, led)
    assert len(notes(b)) == 1                     # never repeated


def test_with_selection_yml_the_rows_admission_is_the_moment_and_a_refused_note_is_posted_later(rules, released):
    pol, reg = selecting(rules, {"wip": 3})
    b, led = released, SQLiteLedger()
    cite = "From WX-940's reading"
    one = file_request(pol, reg, b, "Read the signup token from Turnstile", "Read it", first_line=cite)
    two = file_request(pol, reg, b, "Turnstile token on signup", "Check it", first_line=cite)
    real = type(b)._write

    def no_comments(self, method, parts, data, by):
        if parts[3:4] == ["comments"] and "was admitted" in data["content"]:
            raise RuntimeError("the board is down")
        return real(self, method, parts, data, by)
    b._write = no_comments.__get__(b)
    res = pass_(pol, reg, b, led, first=True)
    assert [t.rule for t in led.transitions(f"board:{two}") if t.rule.startswith(("selection.admit", "admission"))] \
        == ["selection.admit.admit", twins.RULE]
    assert notes(b) == [] and [u.split(":")[0] for u in res.unassigned if "the note on a likely twin" in u] == [
        one, two]
    b._write = real.__get__(b)
    pass_(pol, reg, b, led)
    # admitted in one pass, each reads like the other: one note on each
    assert [k for k, _ in notes(b)] == [one, two] and two in notes(b)[0][1] and one in notes(b)[1][1]
    assert led.get(f"board:{two}").data["cites"] == ["WX-940"]
    pass_(pol, reg, b, led)
    assert len(notes(b)) == 2


def test_with_writes_off_nothing_is_admitted_noted_or_posted(rules, released):
    pol, reg = selecting(rules, None)
    b, led = released, SQLiteLedger()
    file_request(pol, reg, b, "Mirror the login form on the web", "Copy the markup")
    file_request(pol, reg, b, "Mirror the login form on the web (again)", "Port the styles")
    pass_(pol, reg, b, led, writes=False, first=True)
    assert notes(b) == [] and assigned(b) == []
    assert not any(t.rule == twins.RULE for t in led.transitions())
