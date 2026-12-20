"""The Planner is given a request to draft before its release, on a person's word (STK-3118; decision UI16 in the operating company's
docs/operating-company-runbook/11_ui_gaps.md): `draft` from someone who may release, and the watch's dispatch assigns the
request to the Planner once (core.dispatch `drafts`), the one exception to "only released work is assigned to an agent".

End to end on test_plan_dispatch.py's Multica-shaped board: WX-7 is class C, waiting for Ann's release, in todo and
assigned to nobody. No agent runs on it until a test says so."""
from __future__ import annotations

from datetime import timedelta

import pytest

from conftest import no_filing
from mandately.adapters.multica import MulticaBoard
from mandately.core import commands, dispatch, engine, intake, issues, plans, words
from mandately.core.ledger import SQLiteLedger
from fake_http import T0
from test_plan_dispatch import (ANN, CONSENT, ITEMS, Board, assigned, pass_, planner_call, pol, reg,  # noqa: F401
                                refused, rules, text)
from test_planner_form import DRAFT, call, posted


@pytest.fixture
def board() -> Board:
    return Board()


def drafts(led: SQLiteLedger, key: str = "WX-7") -> list:
    return [t for t in led.transitions(f"board:{key}") if t.rule == dispatch.DRAFT_RULE]


def said(led: SQLiteLedger, key: str = "WX-7") -> list:
    return [t for t in led.transitions(f"board:{key}") if t.rule == engine.DRAFT]


# --- the word ------------------------------------------------------------------------------------------------------
def test_draft_is_a_word_that_needs_release_and_the_planners_own_draft_comment_is_no_word():
    assert commands.parse("draft") == commands.Command("draft", "release")
    assert commands.parse("**Draft**: the footer, please").note == "the footer, please"
    assert commands.parse("draft WX-7 WX-8").targets == ("WX-7", "WX-8")
    for sentence in ("Draft for WX-7, for a person who may release to confirm:\nPlaybook: change", "Draft it later",
                     "drafting now"):
        assert commands.parse(sentence) is None, sentence


# --- the watch gives it once ---------------------------------------------------------------------------------------
def test_a_request_goes_to_the_planner_once_on_a_draft_and_never_without_one(pol, reg, board):
    b, led = board, SQLiteLedger()
    pass_(pol, reg, b, led, first=True)
    assert assigned(b) == [] and drafts(led) == []                  # nothing on its own: no `draft`, no run
    b.say("WX-7", "draft")
    res = pass_(pol, reg, b, led)
    assert res.assigned == 1 and assigned(b) == [("WX-7", "a-planner", None)]     # todo already: no status move
    (t,) = said(led)
    assert (t.verdict, t.actor, t.reason) == ("proceed", "ann@wexby.example", "ann@wexby.example said `draft`: the "
                                              "Planner is given it once, to draft it before its release.")
    (given,) = drafts(led)
    assert (given.actor, given.reason) == ("mandately", "Gave WX-7 to Planner, as Planner, to draft it before its "
                                                        "release, on ann@wexby.example's `draft`: 1 of 1 at once.")
    row = led.get("board:WX-7")
    assert {k: row.data["drafting"][k] for k in ("name", "role", "by")} == {
        "name": "Planner", "role": "Planner", "by": "ann@wexby.example"}
    assert not engine.released(row.id, None, pol, led)              # being given to draft starts no work
    assert "multica-agent:a-planner" in row.data["starts"]          # a run of the Planner is expected there

    # once: a later pass and a second `draft` give it no more, and the second is refused with why
    assert pass_(pol, reg, b, led).assigned == 0
    b.say("WX-7", "draft")
    assert pass_(pol, reg, b, led).assigned == 0 and len(assigned(b)) == 1
    assert [t.verdict for t in said(led)] == ["proceed", "refuse"]
    assert said(led)[-1].reason == ("ann@wexby.example said `draft`: WX-7 went to Planner to draft already, and a "
                                    "request goes once. Its draft shows on the request when it is posted.")

    # the Planner's run drafts it, and its draft is kept as before
    b.run("WX-7", "t-plan", "a-planner")
    r = call(pol, reg, b, {"issue": "WX-7", "draft": DRAFT})
    assert not r["isError"], text(r)
    pass_(pol, reg, b, led)
    assert plans.draft(led.get("board:WX-7"))["name"] == "Planner"
    assert issues.page(pol, led, "WX-7")["issue"]["drafting"]["name"] == "Planner"


def test_a_draft_from_someone_without_release_or_on_released_work_gives_nothing(pol, reg, board):
    b, led = board, SQLiteLedger()
    b.say("WX-7", "draft", by=("member", "u-dev"))
    pass_(pol, reg, b, led, first=True)
    (t,) = said(led)
    assert (t.verdict, t.reason) == ("refuse", "dev@wexby.example said `draft` without holding `release`.")
    assert assigned(b) == [] and drafts(led) == []
    b.say("WX-7", "release")
    b.say("WX-7", "draft")
    pass_(pol, reg, b, led)
    assert said(led)[-1].verdict == "refuse" and said(led)[-1].reason == (
        "ann@wexby.example said `draft`: WX-7 is released already, so its consent is the one it was released with.")
    assert drafts(led) == [] and assigned(b) == [("WX-7", "a-planner", None)]   # released: given to plan (B28), not draft


def test_a_draft_lifts_no_hold_and_waits_for_the_planners_free_slot(pol, reg, board):
    b, led = board, SQLiteLedger()
    b.say("WX-7", "hold: not yet")
    b.say("WX-7", "draft")
    pass_(pol, reg, b, led, first=True)
    assert engine.held(["board:WX-7"], led) == "ann@wexby.example"   # the `draft` after it starts nothing
    assert assigned(b) == []
    b.say("WX-7", "release")                                       # lifts the hold, and releases: no draft any more
    pass_(pol, reg, b, led)
    assert drafts(led) == [] and assigned(b) == [("WX-7", "a-planner", None)]   # released: given to plan (B28), not draft
    assert [t.rule for t in led.transitions("board:WX-7") if t.rule.startswith("dispatch.")] == [dispatch.PLAN_RULE]

    b, led = Board(), SQLiteLedger()
    b.file("Footer", "Tidy the footer.", {"impact": "C"}, ("member", "u-ann"), key="WX-8", status="todo")
    b.run("WX-8", "t-busy", "a-planner")                           # the Planner's one slot is taken
    b.say("WX-7", "draft")
    pass_(pol, reg, b, led, first=True)
    assert assigned(b) == [] and said(led)[0].verdict == "proceed"
    b.run("WX-8", "t-busy", "a-planner", done=True)
    pass_(pol, reg, b, led)
    assert assigned(b) == [("WX-7", "a-planner", "todo")]          # back from backlog, where nobody's release left it


def test_a_request_in_backlog_moves_to_todo_with_its_draft_and_a_build_is_never_drafted(pol, reg, board):
    b, led = board, SQLiteLedger()
    b.file("Footer", "Tidy the footer.", {"impact": "C"}, ("member", "u-ann"), key="WX-8")       # backlog
    b.file("Footer links", "One build.", {"impact": "C"}, ("member", "u-ann"), key="WX-9", parent="id-WX-8")
    b.say("WX-9", "draft")
    pass_(pol, reg, b, led, first=True)
    assert said(led, "WX-9")[0].reason == ("ann@wexby.example said `draft`: WX-9 is no request. The Planner drafts a "
                                           "request, and its builds carry its consent.")
    b.say("WX-8", "draft")
    pass_(pol, reg, b, led)
    assert assigned(b) == [("WX-8", "a-planner", "todo")]          # an agent's issue in backlog would park


def test_with_writes_off_a_draft_is_recorded_and_nothing_is_given(pol, reg, board):
    b, led = board, SQLiteLedger()
    b.say("WX-7", "draft")
    sent = len(b.sent)
    pass_(pol, reg, b, led, writes=False, first=True)
    assert said(led)[0].verdict == "proceed" and len(b.sent) == sent and drafts(led) == []


def edit(b: Board, key: str, block: str) -> None:
    """A person edits the request's description to carry consent block `block`."""
    b.issues[key]["description"] = f"Move the login page.\n\n## Consent\n{block}\n"
    b._log(key, ("member", "u-ann"), "description_updated")


def test_the_draft_runs_move_to_the_start_state_starts_nothing_and_a_release_still_does(pol, reg, board):
    no_filing(pol)                 # not about the filing check (core.intake `filing`, STK-3605)
    b, led = board, SQLiteLedger()
    b.say("WX-7", "draft")
    pass_(pol, reg, b, led, first=True)
    b.run("WX-7", "t-plan", "a-planner")
    b.move("WX-7", "in_progress", by=("agent", "a-planner"))       # a Multica run's first step
    pass_(pol, reg, b, led)
    moved = [t for t in led.transitions("board:WX-7") if t.to_state == "in_progress"]
    assert [(t.verdict, t.rule) for t in moved] == [("record", engine.DRAFT_RUN)]
    row = led.get("board:WX-7")
    assert not engine.released(row.id, None, pol, led) and not intake.released(row, pol, led)
    assert row in intake.waiting_release(pol, led, ANN)             # still on Ann's list to release
    edited = "scope: wexby/api:src/login/*\nkeys: none"
    edit(b, "WX-7", edited)
    pass_(pol, reg, b, led)
    row = led.get("board:WX-7")
    assert row.consent["description"] == edited                     # the consent still follows the description
    assert not engine.released(row.id, None, pol, led) and row in intake.waiting_release(pol, led, ANN)  # an edit
    assert refused(planner_call(pol, reg, b, {"issue": "WX-7", "items": ITEMS})) == (
        "Refused, nothing filed: WX-7 is not released yet. Its class C starts on a `release` from a person who holds "
        "it, so plan it once they say it.")

    b.say("WX-7", "release")                                       # a person's release starts it, as before
    pass_(pol, reg, b, led)
    row = led.get("board:WX-7")
    assert engine.released(row.id, None, pol, led) and intake.released(row, pol, led)
    assert row.id not in [r.id for r in intake.waiting_release(pol, led, ANN)]
    edit(b, "WX-7", CONSENT)
    pass_(pol, reg, b, led)
    assert led.get("board:WX-7").consent["description"] == edited  # bound at the release
    r = planner_call(pol, reg, b, {"issue": "WX-7", "items": ITEMS})
    assert not r["isError"], text(r)


# --- the stack's page keeps the word ---------------------------------------------------------------------------------
def test_the_page_takes_a_draft_once_and_refuses_one_that_gives_nothing(pol, reg, board):
    b, led = board, SQLiteLedger()
    pass_(pol, reg, b, led, first=True)
    with pytest.raises(words.NoRight, match="`draft` needs `release` in people.yml"):
        words.check(pol, "dev@wexby.example", "WX-7", "draft", led, None)
    assert words.check(pol, "ann@wexby.example", "WX-7", "draft", led, None) == ("draft", "WX-7")
    words.say(led, "ann@wexby.example", "Ann", "WX-7", "draft", at=T0 + timedelta(minutes=b.clock))
    with pytest.raises(words.Refused, match="A draft on WX-7 waits for the next pass already"):
        words.check(pol, "ann@wexby.example", "WX-7", "draft", led, None)
    assert issues.page(pol, led, "WX-7")["issue"]["draft_word"] == {
        "by": "Ann", "at": (T0 + timedelta(minutes=b.clock)).isoformat(), "waiting": True, "verdict": None,
        "reason": ""}
    pass_(pol, reg, b, led)                                        # the page's word, recorded and acted on
    assert assigned(b) == [("WX-7", "a-planner", None)]
    assert [c.split(", by ")[0] for c in posted(b)] == ["Said on the page for WX-7: `draft`"]    # its echo alone
    with pytest.raises(words.Refused, match="WX-7 went to Planner to draft already, and a request goes once"):
        words.check(pol, "ann@wexby.example", "WX-7", "draft", led, None)


# --- the filing's project, playbook and class, set from the Planner's draft (STK-5446) -----------------------------
class Projects(Board):
    """The board, which also moves an issue to another project, as Multica's issue update does."""

    def _write(self, method, parts, data, by):
        if method == "PUT" and parts[:2] == ["api", "issues"] and len(parts) == 3 and "project_id" in data:
            self.issues[self.key_of(parts[2])]["project_id"] = data["project_id"]
        return super()._write(method, parts, data, by)


def bare(b: Board, metadata: dict | None = None, project: str | None = None) -> str:
    """WX-31, a request Ann files with only the metadata `metadata` and in the project `project` (none by default)."""
    key = b.file("Footer", "Tidy the footer.\n", metadata or {}, ("member", "u-ann"), status="todo")
    b.issues[key]["project_id"] = project
    return key


def fields(b: Board, key: str) -> tuple[str | None, dict]:
    return b.issues[key]["project_id"], b.issues[key]["metadata"]


def writes(b: Board) -> list[tuple[str, dict]]:
    """Each write of an issue's metadata or project that reached the board."""
    return [(p, d) for m, p, _, d in b.sent if m == "PUT" and ("/metadata/" in p or "project_id" in d)]


def test_a_draft_on_a_request_without_its_project_playbook_and_class_sets_all_three(pol, reg):
    b, led = Projects(), SQLiteLedger()
    pass_(pol, reg, b, led, first=True)             # the filing check runs from here: what is filed next is read whole
    key = bare(b)
    pass_(pol, reg, b, led)
    lacks = intake.filing(led.get(f"board:{key}"), pol, led).missing
    assert {"project", "playbook", "class"} <= set(lacks)
    b.run(key, "t-plan", "a-planner")

    assert refused(call(pol, reg, b, {"issue": key, "draft": DRAFT})) == (
        f"Refused, nothing posted: {key} is in no board project, and Mandately puts it in the one your draft names. "
        "Name the project whose work it is in `project`, one your board lists: `Internal product`.")
    assert refused(call(pol, reg, b, {"issue": key, "draft": {**DRAFT, "project": "Shop"}})) == (
        "Refused, nothing posted: `Shop` is no project on your board. It lists: `Internal product`.")
    assert writes(b) == [] and not [c for c in posted(b) if c.startswith("Draft for")]

    r = call(pol, reg, b, {"issue": key, "draft": {**DRAFT, "project": "internal product"}})
    assert not r["isError"], text(r)
    assert r["structuredContent"]["filled"] == ["project", "playbook", "class"]
    assert "Mandately set its project, playbook and class on the board from it, which its filing lacked." in text(r)
    assert fields(b, key) == ("p-1", {"playbook": "change", "impact": "C"})
    assert [c for c in posted(b) if c.startswith("Draft for")][0].splitlines()[1] == "Project: Internal product"

    pass_(pol, reg, b, led)                         # the watch reads them on the board, as a person's would be
    row = led.get(f"board:{key}")
    assert not {"project", "playbook", "class"} & set(intake.filing(row, pol, led).missing)
    assert plans.draft(row)["project"] == "Internal product"


def test_a_part_set_already_is_kept_and_only_the_missing_one_is_set(pol, reg):
    b = Projects()
    key = bare(b, {"impact": "B"}, project="p-1")
    b.run(key, "t-plan", "a-planner")
    r = call(pol, reg, b, {"issue": key, "draft": DRAFT})       # class C drafted, and no project named: none needed
    assert not r["isError"], text(r)
    assert r["structuredContent"]["filled"] == ["playbook"]
    assert fields(b, key) == ("p-1", {"impact": "B", "playbook": "change"})
    assert [p for p, _ in writes(b)] == [f"/api/issues/{key}/metadata/playbook"]

    b = Projects()
    key = bare(b, {"impact": "C", "playbook": "epic"}, project="p-1")
    b.run(key, "t-plan", "a-planner")
    r = call(pol, reg, b, {"issue": key, "draft": DRAFT})
    assert not r["isError"], text(r)
    assert r["structuredContent"]["filled"] == [] and writes(b) == []
    assert "Mandately set" not in text(r)


def test_a_draft_after_a_persons_draft_sets_nothing(pol, reg):
    b = Projects()
    key = bare(b)
    b.say(key, "draft")                             # Ann asks for a draft: it stays a proposal for her
    b.run(key, "t-plan", "a-planner")
    r = call(pol, reg, b, {"issue": key, "draft": DRAFT})       # no project needed, as nothing is set from it
    assert not r["isError"], text(r)
    assert r["structuredContent"]["filled"] == [] and writes(b) == []
    assert fields(b, key) == (None, {})


def test_a_board_without_set_project_gets_the_playbook_and_class_and_is_told_the_project_is_not_set(pol, reg, monkeypatch):
    """A board written for 0.1.x declares `issues` and not `set_project` (adapters/base.py `SetProject`): the draft
    still sets the playbook and the class, and names the project it could not set, so the run sets it by hand."""
    monkeypatch.setattr(MulticaBoard, "capabilities", MulticaBoard.capabilities - {"set_project"})
    b = Projects()
    key = bare(b)
    b.run(key, "t-plan", "a-planner")
    r = call(pol, reg, b, {"issue": key, "draft": {**DRAFT, "project": "Internal product"}})
    assert not r["isError"], text(r)
    assert r["structuredContent"]["filled"] == ["playbook", "class"]
    assert ("Mandately set its playbook and class on the board from it, which its filing lacked. Its project is not "
            "set: your board does not let Mandately put an issue in a project.") in text(r)
    assert fields(b, key) == (None, {"playbook": "change", "impact": "C"})
