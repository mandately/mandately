"""A step with `expect:` closes on its reply word only when the reply shows the expected text (STK-4126).

The real case, STK-4048: the step said `expect: buffer-daily`; the owner replied `installed` and pasted the output of
`mand schedule install --with hatchet`, which listed no `buffer-daily`, and the step was taken as done. The job never
ran. Now the reply word without that text gives `step.unmatched`: the step stays open in its state and one note says
what was missing. Through the board's connection (test_steps.py's routes), the core, and `watch.run_once` on
test_intake.py's board in memory."""
from __future__ import annotations

from mandately.core import intake, steps
from mandately.core.events import Actor, Event
from mandately.core.ledger import SQLiteLedger
from mandately.runner import person
from test_intake import AGENT, BO, Board, filed, mins
from test_step_ask import a_pass, pol_with
from test_steps import SINCE, UNANSWERED, UNTIL, board, entry, unassigned_routes

BO_P = Actor(BO, "Bo", "person")
INSTALLED = ("installed\n\nInstalled the Hatchet worker as the systemd service mandately-hatchet-worker.service: watch, "
             "dashboards, follow-main.")         # STK-4048's pasted output: no buffer-daily


def test_lacks_reads_the_text_or_the_runners_word_for_it():
    assert steps.lacks("buffer-daily", INSTALLED)
    assert not steps.lacks("buffer-daily", INSTALLED + " buffer-daily")
    assert not steps.lacks(None, "installed") and not steps.lacks("", "installed")
    said = person.reply({"reply": "installed"}, True, 0, True)
    assert not steps.lacks("buffer-daily", said) and steps.MATCHED in said     # the runner's reply: it checked


def test_an_escaped_paste_is_read_as_the_board_editor_meant_it():
    """The board's editor escapes markdown characters: a correct paste can arrive as `buffer\\-daily`."""
    assert not steps.lacks("buffer-daily", "installed\n\nHatchet runs: watch, buffer\\-daily, follow\\-main.")
    assert not steps.lacks("mandately-hatchet-worker.service",
                           "installed\n\nas the systemd service mandately\\-hatchet\\-worker\\.service")
    assert not steps.lacks("buffer\\-daily", "installed: buffer-daily")         # an escaped `expect:` reads the same
    assert steps.lacks("buffer-daily", "installed\n\nbuffer\\_daily")          # another name still lacks it


# STK-4187's step and its person's two replies, as the board stored them (24 November 2026): the editor's escapes,
# `&amp;`, a line wrapped mid-word and the branch's issue key turned into a mention; names as the other tests' (wexby).
STK_4187_RUN = ("""R=wexby/api; if [ "$(gh pr view 508 -R $R --json state -q .state)" = MERGED ]; then """
                """echo "check=SUCCESS (#508 merged already)"; else id=$(gh run list -R $R --workflow ci --branch """
                """land/WX-12 --limit 1 --json databaseId -q '.[0].databaseId'); gh run view -R $R $id --log-failed | """
                """tail -40; gh run rerun -R $R $id --failed && gh pr checks 508 -R $R --required --watch --json """
                """name,state -q '.[]|.name+"="+.state'; fi""")
STK_4187_FIRST = (
    """rerun  \ndev@box:\\~/api$ R=wexby/api; if \\[ "$(gh pr """
    """view 508 -R $R --json state -q .state)" = MERGED \\]; then echo "check=SUCCESS (#508 merged alread\ny)"; else """
    """id=$(gh run list -R $R --workflow ci --branch land/[WX-12](mention://issue/01a20cff-d633-77fc-b35c-2a45ec174cd1) """
    """--limit 1 --json databaseId -q '.\\[0\\].databaseId'); gh run view -R $R $id --log-failed | tail -40; gh run """
    """rerun -R $R $id --f\nailed &amp;&amp; gh pr checks 508 -R $R --required --watch --json name,state -q """
    """'.\\[\\]|.name+"="+.state'; fi\nrun 45450019124 is still in progress; logs will be available when it is """
    """complete\nrun 45450019124 cannot be rerun; This workflow is already running""")
STK_4187_SECOND = (
    """rerun  \ndev@box:\\~/api$ gh pr checks 508 -R wexby/api """
    """--required --json name,state -q '.\\[\\]|.name+"="+.state'  \ncheck=SUCCESS  \nmandately/merge-check=SUCCESS""")


def test_stk_4187_the_command_pasted_above_its_output_is_not_its_output():
    """STK-4187's command echoes `check=SUCCESS` itself, so its first reply, the command line and "already running",
    closed the step ten minutes before the job passed. The command's own text no longer counts as its output."""
    assert steps.lacks("check=SUCCESS", STK_4187_FIRST, STK_4187_RUN)
    assert not steps.lacks("check=SUCCESS", STK_4187_SECOND, STK_4187_RUN)
    merged = STK_4187_FIRST.rsplit("\nrun ", 2)[0] + "\ncheck=SUCCESS (#508 merged already)"
    assert not steps.lacks("check=SUCCESS", merged, STK_4187_RUN)        # the command, then what it printed
    assert not steps.lacks("check=SUCCESS", "rerun\n\ncheck=SUCCESS (#508 merged already)", STK_4187_RUN)   # output only
    assert steps.lacks("check=SUCCESS", "rerun\n\nrun 45450019124 cannot be rerun", STK_4187_RUN)
    assert steps.lacks("buffer-daily", INSTALLED, "mand schedule install") and \
        not steps.lacks("buffer-daily", INSTALLED + " buffer-daily", "mand schedule install")   # a command without it


def test_the_boards_reply_word_without_the_expected_text_leaves_the_step_open():
    lacking = UNANSWERED + [entry("s4", 60, "member", "u-dev", content="done\n\nRan it: exit code 0.")]
    b, _ = board(unassigned_routes(lacking))              # STEP_DESCRIPTION expects `saved`
    opened, unmatched = b.events(SINCE, UNTIL)
    assert (unmatched.kind, unmatched.id, unmatched.actor.id) == (steps.UNMATCHED, "multica:s4", "dev@wexby.example")
    assert unmatched.data == {"step_id": "WX-7", "request": "WX-1", "reply": "done", "expected": "saved"}
    assert [s["ref"] for s in b.open_steps("dev@wexby.example")] == ["WX-7"]     # still offered


def test_the_runners_reply_closes_it():
    said = person.reply({"reply": "done"}, True, 0, True)
    b, _ = board(unassigned_routes(UNANSWERED + [entry("s4", 60, "member", "u-dev", content=said)]))
    assert [e.kind for e in b.events(SINCE, UNTIL)] == ["step.opened", "step.closed"]


def expecting(ref: str = "WX-31", expected: str = "buffer-daily") -> Event:
    data = {"step_id": ref, "request": "WX-1", "person": BO, "title": "Install the schedule", "what": "Install it",
            "command": None, "expected": expected, "reply": "installed", "filed_by": AGENT.id}
    return Event("board", "step.opened", mins(1), ref, AGENT, data, id=f"{ref}:opened")


def unmatched(n: float, eid: str, ref: str = "WX-31") -> Event:
    return Event("board", steps.UNMATCHED, mins(n), ref, BO_P,
                 {"step_id": ref, "request": "WX-1", "reply": "installed", "expected": "buffer-daily"}, id=eid)


def notes(board) -> list[tuple[str, str]]:
    return [(r, t) for r, t, _ in board.posted if t.startswith("This step stays open")]


def test_stk_4048_the_step_stays_open_and_one_note_says_what_was_missing(tmp_path):
    pol, led = pol_with(tmp_path, ""), SQLiteLedger()
    board = Board([filed("WX-1", 0, "a1"), expecting(), unmatched(2, "c-1")])
    a_pass(pol, led, board, 3, first=True)
    row = led.get("board:WX-31")
    assert row.closed is None and row.state == pol.step_state("step.opened")
    assert notes(board) == [("WX-31", intake.unmatched_text("installed", "buffer-daily"))]
    assert "`buffer-daily`" in notes(board)[0][1] and "`failed`" in notes(board)[0][1]
    a_pass(pol, led, board, 4)                            # once per reply
    assert len(notes(board)) == 1
    board.held.append(unmatched(5, "c-2"))                # a second reply that still lacks it: its own note
    a_pass(pol, led, board, 6)
    assert len(notes(board)) == 2
    board.held.append(Event("board", "step.closed", mins(7), "WX-31", BO_P,
                            {"step_id": "WX-31", "request": "WX-1", "result": "ok"}, id="c-3"))
    a_pass(pol, led, board, 8)                            # the reply that shows it closes it
    assert led.get("board:WX-31").closed == mins(7)


def test_a_reply_on_the_steps_ask_issue_is_checked_the_same_way(tmp_path):
    from test_ask_words import step_case, step_said
    pol, board, led = step_case(tmp_path)                 # WX-31 a step for Bo, its ask on WX-30
    row = led.get("board:WX-31")
    row.data["expected"] = "buffer-daily"
    led.put(row)
    step_said(board, 5, "done, and the worker runs")
    a_pass(pol, led, board, 6)
    assert led.get("board:WX-31").closed is None
    assert notes(board) == [("WX-30", intake.unmatched_text("done", "buffer-daily"))]     # under the reply, there
    step_said(board, 7, "done\n\nHatchet runs 4 jobs: watch, buffer\\-daily, notices, follow\\-main.")   # escaped
    a_pass(pol, led, board, 8)
    assert led.get("board:WX-31").closed == mins(7) and len(notes(board)) == 1
