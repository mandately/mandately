"""A step's reply word is read through the board editor's markup, and a step with `expect` asks for the output
(STK-4172).

The real case, STK-4154: the step's footer printed its reply word in backticks, and the owner replied
`` `installed` `` as it showed. The first word read was `` `installed` ``, neither the reply word nor `failed`, so the
step stayed open with no note until its request's time limit fired. Through the board's connection (test_steps.py's
routes), the step's ask issue (test_ask_words.py's case) and the `step` tool (test_mcp.py's server)."""
from __future__ import annotations

import pytest

from mandately.core import asks, intake, steps
from test_ask_words import step_case, step_said
from test_intake import mins
from test_mcp import call, filed, server, text
from test_mcp import pol as mcp_pol  # noqa: F401 - a fixture, used by name
from test_step_ask import DO, a_pass
from test_steps import SINCE, UNANSWERED, UNTIL, board, entry, unassigned_routes

MARKED = ["`installed`", "**installed**", "installed\\.", "_installed_: it runs", "`installed`\n\n```\nok\n```"]


@pytest.mark.parametrize("said", MARKED)
def test_the_first_word_is_read_through_the_editors_markup(said):
    assert steps.word(said) == "installed"
    assert steps.closes("installed", said) == "ok"
    assert steps.closes("done", "**Failed**: the key was refused") == "failed"


def test_markup_inside_a_word_is_kept():
    assert steps.word("stay_off") == "stay_off" and steps.plain("buffer\\-daily") == "buffer-daily"
    assert steps.closes("done", "doneness is fine") is None


def test_an_asks_reply_is_read_through_it_too():
    assert asks.norm("**ok**.") == "ok" and asks.norm("`go` now") == "go now" and asks.norm("ok\\.") == "ok"
    assert asks.takes("**ok**", "ok") and asks._words("**No**\\. not yet") == ["no", "not", "yet"]


def routes(reply: str, expect: str | None):
    """WX-7, Dev's step with reply word `installed`, expecting `expect`, and Dev's reply `reply` on it."""
    got = unassigned_routes(UNANSWERED + [entry("s4", 60, "member", "u-dev", content=reply)])
    listed = got["/api/issues"]({"offset": "0"})["issues"][0]
    listed["description"] = "## Step\ndo: Install the schedule\n" + (f"expect: {expect}\n" if expect else "") + \
        "reply: installed"
    got["/api/issues"] = lambda q: {"issues": [listed] if q.get("offset") == "0" else [], "total": 1}
    return got


@pytest.mark.parametrize("said", ["`installed`", "**installed**", "installed\\."])
def test_stk_4154_the_reply_word_as_the_step_prints_it_closes_a_step_that_expects_nothing(said):
    b, _ = board(routes(said, None))
    assert [(e.kind, e.data.get("result")) for e in b.events(SINCE, UNTIL)] == [("step.opened", None),
                                                                              ("step.closed", "ok")]
    assert b.open_steps("dev@wexby.example") == []


def test_stk_4154_the_marked_word_without_the_expected_text_gives_one_unmatched_note():
    b, _ = board(routes("`installed`", "buffer-daily"))
    _, unmatched = b.events(SINCE, UNTIL)
    assert (unmatched.kind, unmatched.id) == (steps.UNMATCHED, "multica:s4")
    assert unmatched.data == {"step_id": "WX-7", "request": "WX-1", "reply": "installed", "expected": "buffer-daily"}
    b, _ = board(routes("`installed`\n\nHatchet runs: watch, buffer\\-daily.", "buffer-daily"))
    assert [e.kind for e in b.events(SINCE, UNTIL)] == ["step.opened", "step.closed"]


@pytest.mark.parametrize("said", ["`done`", "**done**", "done\\."])
def test_on_the_steps_ask_issue_the_marked_word_closes_the_step(tmp_path, said):
    pol, board_, led = step_case(tmp_path)
    step_said(board_, 5, said)
    a_pass(pol, led, board_, 6)
    s = led.get("board:WX-31")
    assert (s.closed, s.data["result"]) == (mins(5), "ok")


def test_on_the_steps_ask_issue_the_marked_word_without_the_expected_text_says_so_once(tmp_path):
    pol, board_, led = step_case(tmp_path)
    row = led.get("board:WX-31")
    row.data["expected"] = "buffer-daily"
    led.put(row)
    step_said(board_, 5, "`done`")
    a_pass(pol, led, board_, 6)
    a_pass(pol, led, board_, 7)
    assert led.get("board:WX-31").closed is None
    assert [(r, t) for r, t, _ in board_.posted if t.startswith("This step stays open")] == \
        [("WX-30", intake.unmatched_text("done", "buffer-daily"))]


@pytest.mark.parametrize("expect, footer", [
    (None, "For WX-7. Reply `installed` when it is done, or `failed` with what happened."),
    ("buffer-daily", "For WX-7. Reply `installed` with the output that shows `buffer-daily` when it is done, or "
                     "`failed` with what happened."),
])
def test_the_steps_footer_asks_for_the_output_only_when_it_expects_some(mcp_pol, expect, footer):  # noqa: F811
    s, fake = server(mcp_pol)
    r = call(s, "step", {"issue": "WX-7", "do": DO, "reply": "installed", **({"expect": expect} if expect else {})})
    assert not r["isError"], text(r)
    (body,) = filed(fake)
    assert body["description"].splitlines()[-1] == footer
