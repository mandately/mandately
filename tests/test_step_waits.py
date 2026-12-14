"""A step waits as work does (STK-5655): one filed with `after`, `after_kind: code` or a day reaches its person's Inbox,
`mand runner steps` and its due time on the first pass after that is met, not when it is filed. Of 228 steps filed from
2026-11-11, 39 opened with "After" or "Once" and were offered at once: STK-5653's command would have stopped at its
download while STK-5648's pull request was open. A `do` that opens with a condition and names no mark is refused
(lifecycle.yml `step.conditions`)."""
from __future__ import annotations

import json
import re
import shutil
from argparse import Namespace
from datetime import timedelta

import pytest

from mandately.cli import runner as runner_cli
from mandately.core import checks, engine, needs_you, policy, steps, tools, waits
from mandately.core.events import Actor, Event
from mandately.core.ledger import SQLiteLedger
from mandately.runner import person
from test_mcp import ANN as M_ANN, call, server, text
from test_mcp import rules as mcp_rules
from test_steps import T0, Board, a_step, rules

ANN = Actor("ann@wexby.example", "Ann")
WHO = Actor("dev-bot", "Claude", "agent")
MERGE = "0000042bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"


def at(n: float):
    return T0 + timedelta(minutes=n)


def issue(pol, led, key: str, n: float = 0) -> None:
    engine.apply(Event("board", "issue.created", at(n), key, ANN, {"status": "todo"}, id=f"{key}:c"), pol, led)


def close(pol, led, key: str, n: float) -> None:
    engine.apply(Event("board", "issue.status", at(n), key, ANN, {"from": "todo", "to": "done"}, id=f"{key}:d"),
                 pol, led)


def merge(pol, led, key: str, n: float, number: int = 42, sha: str = MERGE) -> None:
    """`key`'s change wexby/api#`number` opens and merges as `sha`; `key` stays open."""
    data = {"repo": "wexby/api", "number": number, "title": f"{key}: the change", "issue": key, "issue_from": "title",
            "author": "agent-claude", "author_type": "agent", "paths": ["src/form.py"]}
    engine.apply(Event("git", "pr.opened", at(n), f"wexby/api#{number}", WHO, data, id=f"gh:{number}:o"), pol, led)
    engine.apply(Event("git", "pr.merged", at(n), f"wexby/api#{number}", WHO, {**data, "sha": sha},
                       id=f"gh:{number}:m"), pol, led)


def step(pol, led, n: float = 5, **marks) -> None:
    """Step WX-7 for Ann under request WX-1, filed at minute `n` with the marks it waits on in its metadata."""
    data = {"step_id": "WX-7", "request": "WX-1", "person": ANN.id, "what": "Upload the key", "command": "upload",
            "reply": "done", "filed_by": "dev-bot", "metadata": {"ledger_kind": "step", **marks}}
    engine.apply(Event("board", "step.opened", at(n), "WX-7", WHO, data, id="s1"), pol, led)


def inbox(pol, led, n: float) -> list[str]:
    return [i["issue"] for i in needs_you.own_steps(pol, led, ANN.id, {}, checks.instant(at(n)))]


def waiting(pol, led, n: float) -> str | None:
    return steps.waiting(led.get("board:WX-7"), pol, led, checks.instant(at(n)))


@pytest.fixture
def pol(tmp_path) -> policy.PolicySet:
    return rules(tmp_path)


def test_a_step_with_no_marks_is_offered_when_filed_as_before(pol):
    led = SQLiteLedger()
    issue(pol, led, "WX-1")
    step(pol, led)
    assert waiting(pol, led, 6) is None and inbox(pol, led, 6) == ["WX-7"]
    assert steps.offered(led.get("board:WX-7"), pol, led, checks.instant(at(6))) == at(5)


def test_a_step_after_an_open_issue_is_in_no_inbox_until_the_first_pass_after_it_closes(pol):
    led = SQLiteLedger()
    issue(pol, led, "WX-1")
    issue(pol, led, "WX-2")
    step(pol, led, after="WX-2")
    assert waiting(pol, led, 6) == "after WX-2" and inbox(pol, led, 6) == []
    close(pol, led, "WX-2", 30)
    assert waiting(pol, led, 31) is None and inbox(pol, led, 31) == ["WX-7"]
    # its due time counts from when it was offered, not from its filing
    assert steps.offered(led.get("board:WX-7"), pol, led, checks.instant(at(31))) == at(30)


def test_a_step_after_its_own_request_waits_for_that_requests_merge_not_its_close(pol):
    """The request stays open while its step does (a step that does the work's action holds it open, STK-5512): a step
    after it is offered once its change merged, as STK-5653 waited for STK-5648's merge."""
    led = SQLiteLedger()
    issue(pol, led, "WX-1")
    step(pol, led, after="WX-1")
    assert waiting(pol, led, 6) == "after WX-1 merges" and inbox(pol, led, 6) == []
    merge(pol, led, "WX-1", 40)
    assert led.get("board:WX-1").closed is None
    assert waiting(pol, led, 41) is None and inbox(pol, led, 41) == ["WX-7"]
    assert steps.offered(led.get("board:WX-7"), pol, led, checks.instant(at(41))) == at(40)


def test_a_step_after_code_is_offered_once_that_code_is_live_where_it_runs(pol):
    led = SQLiteLedger()
    issue(pol, led, "WX-1")
    issue(pol, led, "WX-2")
    step(pol, led, after="WX-2", after_kind="code")
    merge(pol, led, "WX-2", 20)
    close(pol, led, "WX-2", 21)                       # closed at its merge, its code not running yet
    assert waiting(pol, led, 22) == "after WX-2" and inbox(pol, led, 22) == []
    led.set_mark(f"{waits.RUNS}wexby/api", json.dumps({"commit": MERGE, "at": at(50).isoformat()}))
    assert waiting(pol, led, 51) is None and inbox(pol, led, 51) == ["WX-7"]
    assert steps.offered(led.get("board:WX-7"), pol, led, checks.instant(at(51))) == at(50)


def test_a_step_after_its_own_requests_code_waits_past_the_merge_until_it_is_live(pol):
    led = SQLiteLedger()
    issue(pol, led, "WX-1")
    step(pol, led, after="WX-1", after_kind="code")
    merge(pol, led, "WX-1", 20)
    assert waiting(pol, led, 21) == "after the code of WX-1 is live"
    led.set_mark(f"{waits.RUNS}wexby/api", json.dumps({"commit": MERGE, "at": at(50).isoformat()}))
    assert waiting(pol, led, 51) is None and inbox(pol, led, 51) == ["WX-7"]


def test_a_step_with_a_day_is_offered_on_that_days_first_pass(pol):
    led = SQLiteLedger()
    issue(pol, led, "WX-1")
    day = (T0 + timedelta(days=2)).date().isoformat()
    step(pol, led, start_date=day)
    assert waiting(pol, led, 60) == f"starts on {day}" and inbox(pol, led, 60) == []
    assert waiting(pol, led, 2 * 24 * 60) is None and inbox(pol, led, 2 * 24 * 60) == ["WX-7"]
    assert steps.offered(led.get("board:WX-7"), pol, led, checks.instant(at(2 * 24 * 60))).date().isoformat() == day


def test_a_mark_set_on_the_board_after_the_filing_reaches_the_steps_row(pol):
    led = SQLiteLedger()
    issue(pol, led, "WX-1")
    issue(pol, led, "WX-2")
    step(pol, led)
    data = {"step_id": "WX-7", "request": "WX-1", "person": ANN.id, "metadata": {"ledger_kind": "step", "after": "WX-2"}}
    engine.apply(Event("board", steps.PERSON, at(10), "WX-7", WHO, data, id="s1@10"), pol, led)
    assert waiting(pol, led, 11) == "after WX-2" and inbox(pol, led, 11) == []


def test_a_waiting_steps_time_limit_holds_until_it_is_offered(tmp_path):
    """Its `timeout_h` counts from when it is offered: until then the step's `waits_elsewhere` hold stands."""
    from mandately.core import reactions, timeouts
    d = tmp_path / "own"
    shutil.copytree(policy.DEFAULT_PACK, d)
    f = d / "lifecycle.yml"
    f.write_text(f.read_text().replace("    opened: {owner: owner, category: unstarted}",
                                       "    opened: {owner: owner, category: unstarted, timeout_h: 1}", 1))
    (d / "people.yml").write_text("owner: [ann@wexby.example]\nroles:\n  release: [ann@wexby.example]\nagents: []\n")
    pol, led = policy.load(d), SQLiteLedger()
    issue(pol, led, "WX-1")
    issue(pol, led, "WX-2")
    step(pol, led, after="WX-2")
    row = led.get("board:WX-7")
    assert timeouts.holds(row, pol)[:1] == ("waits_elsewhere",)
    x = reactions.reading(pol, led, at(300))
    assert timeouts.held_by(row, x) == "its person sees it after WX-2"
    close(pol, led, "WX-2", 301)
    assert timeouts.held_by(led.get("board:WX-7"), reactions.reading(pol, led, at(302))) is None


# --- the step tool --------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("do", ["Once WX-6 has merged, upload the key.", "After WX-6 is merged: upload the key.",
                                "**When** the deploy is done, upload the key.", "As soon as WX-6 lands, upload it."])
def test_a_step_whose_do_opens_with_a_condition_and_names_no_mark_is_refused_with_the_mark_to_set(tmp_path, do):
    s, fake = server(mcp_rules(tmp_path))
    r = call(s, "step", {"issue": "WX-7", "do": do})
    assert r["isError"] and text(r).startswith("Refused, nothing filed: `do` opens with what the step waits for")
    assert "Set `after` to the issues it waits for" in text(r) and "`day`" in text(r)
    assert [m for m, *_ in fake.sent] == []


def test_a_step_with_after_is_filed_with_its_marks_in_its_metadata(tmp_path):
    s, fake = server(mcp_rules(tmp_path))
    r = call(s, "step", {"issue": "WX-7", "do": "Once WX-6 has merged, upload the key.", "after": "wx-6",
                         "after_kind": "code"})
    assert not r["isError"], text(r)
    assert r["structuredContent"] == {"issue": "WX-7", "step": "WX-31", "person": M_ANN, "reply": "done",
                                      "after": "WX-6", "after_kind": "code"}
    assert "It shows in their Inbox and on their runner after WX-6's code is live" in text(r)
    marked = {p.rsplit("/", 1)[1]: b["value"] for m, p, _, b in fake.sent if m == "PUT"}
    assert marked == {"ledger_kind": "step", "step_person": M_ANN, "after": "WX-6", "after_kind": "code"}


def test_a_step_with_a_day_is_filed_with_its_until_mark_and_a_day_off_the_calendar_is_refused(tmp_path):
    s, fake = server(mcp_rules(tmp_path))
    r = call(s, "step", {"issue": "WX-7", "do": "When the quarter starts, rotate the key.", "day": "2027-01-04"})
    assert not r["isError"] and r["structuredContent"]["day"] == "2027-01-04"
    assert {p.rsplit("/", 1)[1]: b["value"] for m, p, _, b in fake.sent if m == "PUT"}["start_date"] == "2027-01-04"
    r = call(s, "step", {"issue": "WX-7", "do": "Rotate the key.", "day": "2027-02-30"})
    assert r["isError"] and "no day on the calendar" in text(r)
    r = call(s, "step", {"issue": "WX-7", "do": "Rotate the key.", "after_kind": "code"})
    assert r["isError"] and "waits for the code of no issue" in text(r)
    r = call(s, "step", {"issue": "WX-7", "do": "Rotate the key.", "after": "the deploy"})
    assert r["isError"] and "`after` names no issue" in text(r)


def test_a_teams_own_conditions_rows_take_the_place_of_the_default_packs(tmp_path):
    """Data, not code: a new phrasing is a row of `step.conditions`, and `conditions: []` refuses none."""
    d = tmp_path / "own"
    shutil.copytree(policy.DEFAULT_PACK, d)
    f = d / "lifecycle.yml"
    head, _, tail = f.read_text().partition("  conditions:")
    rest = tail[tail.index("  refuse:"):]
    f.write_text(head + "  conditions:\n    - {pattern: '^(?i:later)\\b', why: set a mark.}\n" + rest)
    own = policy.load(d)
    assert steps.conditioned("Later, upload it.", own.step_conditions) == "set a mark."
    assert steps.conditioned("Once WX-6 merged, upload it.", own.step_conditions) is None
    f.write_text(head + "  conditions: []\n" + rest)
    assert policy.load(d).step_conditions == ()
    f.write_text(head + "  conditions:\n    - {pattern: 'once(', why: x}\n" + rest)
    with pytest.raises(policy.PolicyError, match=re.escape("lifecycle.yml: step.conditions[0].pattern is no regular "
                                                           "expression Python reads")):
        policy.load(d)


# --- mand runner steps ------------------------------------------------------------------------------------------------
def test_the_runner_neither_lists_nor_runs_a_step_the_ledger_says_waits(tmp_path, monkeypatch):
    monkeypatch.delenv("MANDATELY_LEDGER_URL", raising=False)
    pol = rules(tmp_path)
    state = tmp_path / "state"
    args = Namespace(state=str(state), unmerged=False)
    assert runner_cli._waiting_steps(args, tmp_path, pol, at(6)) is None       # no ledger here
    led = SQLiteLedger(state / "ledger.db")
    issue(pol, led, "WX-1")
    issue(pol, led, "WX-2")
    step(pol, led, after="WX-2")
    led.db.close()
    waiting_ = runner_cli._waiting_steps(args, tmp_path, pol, at(6))
    assert waiting_ == {"WX-7": "after WX-2"}
    b, ran, said = Board([a_step(person="dev")]), [], []
    out = person.drain(b, pol, "dev", ask=lambda q: "yes", say=said.append, run=lambda c: ran.append(c) or (0, "saved"),
                       hold=lambda st: person.held(st, pol, waiting_, "2026-11-16"))
    assert out == [] and ran == [] and b.posted == []
    assert said == ["WX-7 waits: after WX-2. It is not run yet.", "No other steps wait for you."]


def test_without_a_ledger_the_runner_holds_a_step_whose_metadata_names_an_after_or_a_day_to_come(tmp_path):
    pol = rules(tmp_path)
    after = a_step(person="dev", metadata={"after": "WX-2"})
    dated = a_step(ref="WX-8", person="dev", metadata={"start_date": "2026-11-20"})
    plain = a_step(ref="WX-9", person="dev", metadata={})
    hold = lambda st: person.held(st, pol, None, "2026-11-16")      # noqa: E731
    assert hold(after) == "after WX-2, which only your stack's ledger reads, and this machine has none"
    assert hold(dated) == "from 2026-11-20" and hold(plain) is None
    assert person.held(dated, pol, None, "2026-11-20") is None
    b, ran = Board([after, dated, plain]), []
    out = person.drain(b, pol, "dev", ask=lambda q: "yes", say=lambda _: None,
                       run=lambda c: ran.append(c) or (0, "saved"), hold=hold)
    assert [o.ref for o in out] == ["WX-9"] and len(ran) == 1


def test_the_tools_inbox_lists_only_the_steps_offered(tmp_path):
    led = SQLiteLedger()
    pol = rules(tmp_path)
    issue(pol, led, "WX-1")
    issue(pol, led, "WX-2")
    step(pol, led, after="WX-2")
    ctx = tools.Context(pol, board=None, ledger=led, now=at(6))
    assert "WX-7" not in json.dumps(tools._inbox(ctx, {"person": ANN.id}).data, default=str)
    close(pol, led, "WX-2", 30)
    ctx = tools.Context(pol, board=None, ledger=led, now=at(31))
    assert "WX-7" in json.dumps(tools._inbox(ctx, {"person": ANN.id}).data, default=str)
