"""Test boxes as the control plane ran them (STK-3459, the cutover's sweep 3, class 7): an issue's `fixture` runs
before its check; a failed check that is the box's and not the change's runs again (`cloud.reruns`); a person's `ready`
holds a box for their look, `done` or `ok` ends it, and a box that went down comes back; a change waiting for a free
box says so once. Each rule is the control plane's (tools/boxminter.py, cited at each test), its numbers a row of the
`cloud:` section. Through `watch.run_once` on test_minter.py's world: WX-7 asks for a check of wx/api#5.

The lines the checks print here are the ones the operating team's own harness prints (its tools/testbox/app-e2e.sh,
app-suite.sh and _lib.sh), and RERUNS is the rows that team's rules name for them."""
from __future__ import annotations

from datetime import timedelta

import pytest

from conftest import aged, blanked, no_filing
from mandately.core import boxes, control, minter
from mandately.core.events import Actor, Event
from test_minter import (ANN, DEV, REF, SHA1, SHA2, Board, Forge, World, change, edited, issue, mins,  # noqa: F401
                         pol, world)

TRANSPORT = (r"\b(?:ECONNRESET|ECONNREFUSED|ECONNABORTED|EPIPE|ETIMEDOUT|EHOSTUNREACH|EAI_AGAIN)\b|socket hang up|"
             r"net::ERR_(?:CONNECTION_(?:RESET|REFUSED|CLOSED|ABORTED)|EMPTY_RESPONSE|NETWORK_CHANGED)|"
             r"Connection reset by peer|Remote end closed connection without response")
ONLY_TRANSPORT = r"^=== transport: (?P<specs>.+)\n(?:=== sign-ups over budget:.*\n)?=== failed: (?P=specs)$"
FIX = "Fix the check, not the change, then give `recheck` a new value."
# The operating team's rows, each the control plane's rule: boxminter.py:145 RATE_LINE (held to the time it names, :1019), :160
# SETUP_LINE (once, SETUP_RETRY_MIN 5 later, :3088), :2832 transport_failure (once; SIGNUP_WINDOW_MIN 60 later when the
# run used its sign-up budget, :2782, :3108)
RERUNS = [
    {"name": "the sign-up limit", "times": "every", "after_min": 5,
     "match": r"RATE-LIMITED:.*?retry after (?P<at>\d{4}-\d{2}-\d{2} \d{2}:\d{2}) UTC"},
    {"name": "its own setup", "match": r"^SETUP-FAIL:\s*(.+)$", "after_min": 5, "then": FIX},
    {"name": "a network error", "after_min": 60,
     "match": [ONLY_TRANSPORT, r"^=== sign-ups: (?P<n>\d+) of at most (?P=n)\b"]},
    {"name": "a network error", "match": ONLY_TRANSPORT},
    {"name": "a network error", "match": r"^=== app-suite: replay switch failed"},
    {"name": "a network error", "match": [TRANSPORT, r"^=== app-e2e: FAIL\b"], "unless": r"^=== failed: "},
]


def cfg(**more) -> boxes.Settings:
    got, _ = boxes.settings({"kind": "memory", "reruns": RERUNS, **more})
    return got


def say(w, n: float, text: str, who: str = ANN, ref: str = "WX-7") -> None:
    w.board.held.append(Event("board", "issue.comment", mins(n), ref, Actor(who, who, "person"), {"text": text},
                              id=f"c:{ref}:{n}"))


def said(w, rule: str, ref: str = "WX-7") -> list[tuple[str, str]]:
    return [(t.verdict, t.reason) for t in w.ledger.transitions(f"board:{ref}") if t.rule == rule]


def rules(w, row) -> list[str]:
    return [t.rule for t in w.ledger.transitions(row.id)]


def posted(w) -> list[str]:
    return [t for _, t in w.board.posted]


# --- the fixture (boxminter.py:208 with_fixture) -------------------------------------------------------------------
def test_an_issues_fixture_runs_before_its_verify_and_is_part_of_the_check(tmp_path, pol):  # noqa: F811
    w = world(tmp_path, pol, fixture="echo seeded > ../rows.txt", verify="grep -q seeded ../rows.txt")
    res = w.check(2)
    assert (res.passed, res.failed) == (1, 0)
    [text] = w.verdicts()
    assert "`fixture`, then `verify`: `( echo seeded > ../rows.txt ) && grep -q seeded ../rows.txt`, exit 0." in text
    [row] = w.box_rows()
    assert "WX-7 asks for a box check of wx/api#5: fixture and verify." in [t.reason for t in
                                                                           w.ledger.transitions(row.id)]
    w.board.held.append(edited(10, fixture="echo other > ../rows.txt", verify="grep -q seeded ../rows.txt"))
    res = w.check(11)                                                   # a changed fixture is another check
    assert (res.passed, res.failed) == (0, 1) and len(w.verdicts()) == 2


def test_a_fixture_that_fails_is_the_checks_fail_and_one_alone_asks_for_no_check(tmp_path, pol):  # noqa: F811
    w = world(tmp_path, pol, fixture="echo no rows; exit 4", verify="true")
    w.check(2)
    assert w.verdicts()[0].startswith("Verified on box: FAIL (exit 4)")
    alone = world(tmp_path / "alone", pol, fixture="true")
    assert alone.check(2).created == 0 and alone.board.posted == []


def test_a_fixture_runs_before_the_shots_when_the_issue_has_no_verify(tmp_path, pol):  # noqa: F811
    w = world(tmp_path, pol, fixture="echo seeded > ../rows.txt", shots="/ @ 390")
    res = w.check(2)
    assert res.passed == 1
    assert "`fixture`: `echo seeded > ../rows.txt`, exit 0." in w.verdicts()[0] and "Shots: 1 frames" in w.verdicts()[0]


def test_a_check_without_a_fixture_keeps_the_key_it_had():
    plain = minter.Want(REF, "wx/api", SHA1, "WX-7", "true", None, "", 1500)
    assert plain.key == "2bec344704670c29" and plain.command == "true"   # the key main gives it today (15d7e3d3)
    assert minter.Want(REF, "wx/api", SHA1, "WX-7", "true", None, "", 1500, fixture="seed").key != plain.key


# --- a failed check that runs again (boxminter.py:145, :160, :2832) ------------------------------------------------
ONCE = "test -f ../ran || {{ touch ../ran; {first}; }}"


def test_a_setup_fail_runs_again_once_five_minutes_later_and_its_pass_is_the_verdict(tmp_path, pol):  # noqa: F811
    first = "echo 'SETUP-FAIL: s6-e2e: no studio worker'; exit 2"
    w = world(tmp_path, pol, cfg=cfg(), verify=ONCE.format(first=first))
    res = w.check(2)
    assert (res.passed, res.failed, res.again) == (0, 0, [REF]) and w.verdicts() == []
    [line] = posted(w)
    assert line.startswith("No box verdict yet for wx/api@111111111111: its check failed (exit 2) on its own setup: "
                           "`SETUP-FAIL: s6-e2e: no studio worker`. This is not a FAIL. It runs again by itself after "
                           "09:09 UTC and not before. A pass then is the verdict, and a failure then is the FAIL.")
    [row] = w.box_rows()
    assert row.data["job"] is None and row.data["rerun"]["at"] == mins(9).isoformat()
    assert rules(w, row)[-1] == "minter.rerun"
    assert w.run(8).running == [REF] and w.cloud.docker_log("fake-1").count(["compose", "version"]) <= 1
    w.check(9)                                                          # due: the same check, on the same box
    assert len(w.cloud.made) == 1 and len(w.verdicts()) == 1
    assert w.verdicts()[0].startswith("Verified on box: pass (exit 0) for wx/api@111111111111")
    started = [t.reason for t in w.ledger.transitions(row.id) if t.rule == "minter.started"]
    assert "the re-run after its own setup" in started[-1]
    assert w.ledger.get(row.id).data["rerun"] is None


def test_a_second_setup_fail_at_the_same_commit_is_the_fail_and_says_what_to_fix(tmp_path, pol):  # noqa: F811
    w = world(tmp_path, pol, cfg=cfg(), verify="echo 'SETUP-FAIL: landing-mosaic: no Playwright'; exit 2")
    w.check(2)
    res = w.check(9)
    assert (res.failed, res.again) == (1, [])
    [text] = w.verdicts()
    assert text.startswith("Verified on box: FAIL (exit 2)")
    assert f"It failed on its own setup again after 1 re-run, so this FAIL stands. {FIX}" in text
    assert w.check(20).started == 0                                     # one verdict: nothing runs a third time


@pytest.mark.parametrize("how", ["blank", "aged"])
def test_a_checks_re_runs_and_starts_are_read_from_their_data_and_a_ledger_from_before_reads_alike(tmp_path, pol,
                                                                                                   how):  # noqa: F811
    """STK-3335: a re-run and a start carry their check's key and the re-run row as data. The second SETUP-FAIL is the
    FAIL as above, with no value in the re-run's event id, or from the same ledger made old and migrated."""
    w = world(tmp_path, pol, cfg=cfg(), verify="echo 'SETUP-FAIL: landing-mosaic: no Playwright'; exit 2")
    w.check(2)
    [row] = w.box_rows()
    key = minter.wanted(change(), w.ledger).key
    assert [t.data for t in w.ledger.transitions(row.id) if t.rule in ("minter.started", "minter.rerun")] == [
        {"key": key, "n": 1}, {"key": key, "row": "its-own-setup", "n": 1, "at": mins(9).isoformat()}]
    w.ledger = blanked(w.ledger, tmp_path / "copy.db", "minter.rerun") if how == "blank" else \
        aged(w.ledger, tmp_path / "copy.db")
    res = w.check(9)
    assert (res.failed, res.again) == (1, [])
    assert f"It failed on its own setup again after 1 re-run, so this FAIL stands. {FIX}" in w.verdicts()[0]
    assert [t.data for t in w.ledger.transitions(row.id) if t.rule == "minter.started"][-1] == {"key": key, "n": 1,
                                                                                               "rerun": 1}


def test_a_rate_limited_check_waits_for_the_time_it_names_however_often_and_its_box_is_not_idle(tmp_path,
                                                                                                 pol):  # noqa: F811
    limited = ("echo 'RATE-LIMITED: Supabase sign-up 429 from 3.70.1.2; retry after 2026-12-07 10:30 UTC'; "
               "echo '=== app-e2e: RATE-LIMITED, 46 spec(s), 3 failing'; exit 75")
    w = world(tmp_path, no_filing(pol), cfg=cfg(idle_hours=0.5), verify=limited)    # not about the filing check
    w.check(2)
    assert "on the sign-up limit: `RATE-LIMITED: Supabase" in posted(w)[0]
    assert "after 10:30 UTC and not before. A pass then is the verdict." in posted(w)[0]
    w.board.held.append(edited(20, verify=limited, recheck="again"))    # whatever changes: nothing before its time
    res = w.run(60)                                                     # 09:00 + 60: idle for 56 minutes
    assert (res.started, res.deleted, w.cloud.up()) == (0, 0, ["fake-1"])
    w.check(91)                                                         # 10:31: the changed ask is a check of its own
    assert len(posted(w)) == 2 and w.verdicts() == []                   # limited again: again no FAIL
    [row] = w.box_rows()
    assert [t.event.rsplit(":", 1)[-1] for t in w.ledger.transitions(row.id) if t.rule == "minter.rerun"] == ["1", "1"]


def test_a_leg_that_failed_only_on_the_network_runs_again_once_and_a_real_failure_does_not(tmp_path,
                                                                                            pol):  # noqa: F811
    net = ("echo '=== app-suite: replay leg'; echo 'apiRequestContext.get: socket hang up'; "
           "echo '=== sign-ups: 2 of at most 3 from this IP'; echo '=== transport: e2e/j10.spec.ts:14'; "
           "echo '=== failed: e2e/j10.spec.ts:14'; echo '=== app-e2e: FAIL, 46 spec(s), 1 failing'; exit 1")
    w = world(tmp_path, pol, cfg=cfg(), verify=net)
    w.check(2)
    assert "on a network error: `=== transport: e2e/j10.spec.ts:14`" in posted(w)[0]
    assert "It runs again by itself on the next pass." in posted(w)[0]
    res = w.check(5)
    assert res.failed == 1 and "It failed on a network error again after 1 re-run, so this FAIL stands." in \
        w.verdicts()[0]

    real = net.replace("echo '=== failed: e2e/j10.spec.ts:14'", "echo '=== failed: e2e/j10.spec.ts:14 e2e/j4.spec.ts:9'")
    w = world(tmp_path / "real", pol, cfg=cfg(), verify=real)           # one spec failed on something else: a FAIL
    assert w.check(2).failed == 1 and "again" not in w.verdicts()[0]

    near = net.replace("2 of at most 3", "3 of at most 3")              # it used its sign-up budget: an hour later
    w = world(tmp_path / "near", pol, cfg=cfg(), verify=near)
    w.check(2)
    assert "after 10:04 UTC and not before" in posted(w)[0]


@pytest.mark.parametrize("output, name", [
    ("=== app-suite: replay leg\n=== app-suite: replay switch failed (llm-replay.sh replay exit 1): the replay leg "
     "did not run\n", "a network error"),
    ("=== app-suite: live leg\nError: connect ECONNREFUSED 127.0.0.1:8002\n=== app-e2e: FAIL, 0 spec(s), 1 failing\n",
     "a network error"),
    ("=== app-suite: live leg\nconnect ECONNREFUSED\n=== failed: e2e/a.spec.ts:3\n=== app-e2e: FAIL, 2 spec(s)\n",
     None),                                                             # a failed spec the harness did not call transport
    ("AssertionError: expected 3 bricks\n", None),
])
def test_the_operating_teams_rows_read_its_harness_lines(output, name):
    hit = next((r.name for r in cfg().reruns if r.hit(output)), None)
    assert hit == name


def test_a_re_run_is_told_so_and_handed_the_output_of_the_run_before(tmp_path, pol):  # noqa: F811
    verify = ('if [ -n "${MANDATELY_RERUN:-}" ]; then echo "$MANDATELY_RERUN" > "$CHECK_OUT/rerun.txt"; '
              'cp "$MANDATELY_RERUN_OF" "$CHECK_OUT/before.txt"; exit 0; fi; echo "SETUP-FAIL: first"; exit 2')
    w = world(tmp_path, pol, cfg=cfg(), verify=verify)
    w.check(2)
    w.check(9)
    out = w.cloud.made["fake-1"]["dir"] / "out" / "check"
    assert (out / "rerun.txt").read_text() == "its own setup\n" and "SETUP-FAIL: first" in (out / "before.txt").read_text()
    assert len(w.verdicts()) == 1 and w.verdicts()[0].startswith("Verified on box: pass")


def test_without_rows_a_failed_check_is_a_fail_as_before_and_a_wrong_row_names_its_key(tmp_path, pol):  # noqa: F811
    w = world(tmp_path, pol, verify="echo 'SETUP-FAIL: x'; exit 2")
    assert w.check(2).failed == 1
    for row, why in (({"match": "x"}, "row 1 needs a `name`"), ({"name": "n"}, "row 1 needs a `match`"),
                     ({"name": "n", "match": "("}, "row 1: `match` is not a regular expression"),
                     ({"name": "n", "match": "x", "times": 0}, "`times` is a whole number, 1 or more, or `every`"),
                     ({"name": "n", "match": "x", "only": "main"}, "`only` is `candidate` or `change`"),
                     ({"name": "n", "match": "x", "often": 1}, "`often` is not one")):
        with pytest.raises(ValueError, match="connections.yml: `cloud.reruns` .*" + why.replace("(", r"\(")):
            boxes.settings({"reruns": [row]})


# --- a change waiting for a free box (boxminter.py:21 queue, :1233; cp/steps/box.py:136) ---------------------------
def test_a_change_waiting_for_a_free_box_gets_a_row_and_one_line(tmp_path, pol):  # noqa: F811
    changes = [change(5, "WX-7"), change(6, "WX-8")]
    board = Board([issue("WX-7", verify="true"), issue("WX-8", verify="true")])
    w = World(tmp_path, pol, board, Forge(changes, {SHA1: {"compose.yml": "services: {web: {image: x}}\n"}}),
              cfg=boxes.Settings(max_boxes=1))
    res = w.check(2)
    assert set(res.waiting) == {"wx/api#6"}
    lines = [t for ref, t in w.board.posted if ref == "WX-8"]
    assert lines == ["No test box is free for wx/api@111111111111: all 1 are in use. Its box starts when one is free, "
                     "and nothing is needed from you."]
    row = w.ledger.get("box:wx/api#6/1")
    assert row.state == "planned" and rules(w, row) == ["minter.planned", "minter.waiting"]
    changes[0]["closed"] = True
    w.check(6)
    assert rules(w, w.ledger.get(row.id))[:3] == ["minter.planned", "minter.waiting", "minter.up"]


# --- a person's look (boxminter.py:848 box_claim, :877 claim_hold, :1052 plan) -------------------------------------
def look(tmp_path, pol, **more) -> World:  # noqa: F811
    return world(tmp_path, pol, verify="true", cfg=boxes.Settings(idle_hours=0.5, max_hours=48, **more))


def test_ready_holds_the_box_four_hours_then_one_reminder_then_down_an_hour_later(tmp_path, pol):  # noqa: F811
    w = look(tmp_path, pol)
    w.check(2)
    say(w, 10, "ready")
    w.run(11)
    assert said(w, minter.READY) == [("proceed", f"{ANN} holds the test box of WX-7 for a look, from when it is up.")]
    end = mins(10) + timedelta(hours=4)
    [row] = w.box_rows()
    assert posted(w)[-1] == (f"The test box of WX-7 is {ANN}'s until {control.clock(end, pol.tz)}: 4 hours from when "
                             f"it was up. It is box {row.data['name']}. Say `done` when you have finished, and it "
                             "goes down; `box <hours>` keeps it longer.")
    w.run(120)
    w.run(249)                                                          # idle for hours: held, and said once
    assert w.cloud.up() == ["fake-1"] and len(posted(w)) == 2
    w.run(251)                                                          # the 4 hours ran out: one reminder
    gone = mins(251) + timedelta(hours=1)
    assert posted(w)[-1] == (f"{ANN}'s hold on the test box of WX-7 ran out. The box goes down at "
                             f"{control.clock(gone, pol.tz)} unless you say `box <hours>` here; `done` takes it down "
                             "now.")
    w.run(300)
    assert w.cloud.up() == ["fake-1"] and len(posted(w)) == 3
    w.run(312)                                                          # an hour after the reminder
    assert w.cloud.up() == []
    row = w.ledger.get(row.id)
    assert list(w.ledger.transitions(row.id))[-1].reason == (
        f"Deleted box {row.data['name']}: the hold from `ready` ran out and no `done` came after the reminder; its "
        "verdict stays, and `ready` brings the box back.")
    assert [r for r in rules(w, row) if r in ("minter.held", "minter.reminded")] == ["minter.held", "minter.reminded"]


def test_done_takes_the_box_down_at_once_and_a_box_hours_after_it_keeps_it(tmp_path, pol):  # noqa: F811
    w = look(tmp_path, pol)
    w.check(2)
    say(w, 10, "ready")
    w.run(11)
    say(w, 20, "Done: it looks right")
    w.run(21)
    assert w.cloud.up() == []
    assert said(w, minter.DONE) == [("proceed", f"{ANN} has finished with the test box of WX-7: it goes down.")]
    [row] = w.box_rows()
    assert "its look is finished (`done`)" in list(w.ledger.transitions(row.id))[-1].reason

    w = look(tmp_path / "kept", pol)
    w.check(2)
    say(w, 10, "ready")
    say(w, 20, "done")
    say(w, 21, "box 2")
    w.run(22)
    w.run(100)
    assert w.cloud.up() == ["fake-1"]                                   # the `box 2` holds it, not the `ready`
    w.run(142)
    assert w.cloud.up() == []


def test_ok_ends_the_hold_and_the_box_goes_down_idle(tmp_path, pol):  # noqa: F811
    w = look(tmp_path, pol)
    w.check(2)
    say(w, 10, "ready")
    w.run(11)
    say(w, 20, "ok")
    w.run(21)
    assert said(w, minter.OK)[0][0] == "proceed" and w.cloud.up() == ["fake-1"]
    w.run(40)                                                           # unused for over half an hour
    assert w.cloud.up() == []
    [row] = w.box_rows()
    assert "unused for" in list(w.ledger.transitions(row.id))[-1].reason


def test_ready_from_someone_who_may_not_accept_holds_nothing_and_done_or_ok_alone_are_sentences(tmp_path,
                                                                                               pol):  # noqa: F811
    w = look(tmp_path, pol)
    w.board.held.append(issue("WX-8"))                                  # an issue with no box, now or before
    say(w, 1, "ready", ref="WX-8")
    say(w, 1.5, "ok")                                                   # before any box: a sentence
    w.check(2)
    say(w, 10, "ready", who=DEV)
    say(w, 11, "done")                                                  # no hold of Ann's to end
    w.run(12)
    assert said(w, minter.READY) == [("refuse", f"{DEV} said `ready` without holding `accept`, so the test box of "
                                                "WX-7 is not held.")]
    assert said(w, minter.DONE) == [] and said(w, minter.OK) == [] and said(w, minter.READY, "WX-8") == []
    w.run(40)
    assert w.cloud.up() == []                                           # idle, as before


def test_ready_brings_back_a_box_that_went_down_without_checking_again(tmp_path, pol):  # noqa: F811
    w = look(tmp_path, pol)
    w.check(2)
    w.run(40)
    assert w.cloud.up() == []                                           # checked, idle, down
    say(w, 50, "ready")
    w.run(51)
    assert said(w, minter.READY) == [("proceed", f"{ANN} holds the test box of WX-7 for a look. Its box went down, so "
                                                 "one comes back first, while its change is open; a note here says "
                                                 "when it is up.")]
    res = w.check(52)                                                   # asked for, readied, read
    assert w.cloud.up() == ["fake-2"] and len(w.verdicts()) == 1 and (res.passed, res.failed) == (0, 0)
    back = w.box_rows()[-1]
    assert rules(w, back)[:4] == ["minter.planned", "minter.up", "minter.started", "minter.ready"]
    assert f"{ANN} said `ready` on WX-7, whose box went down" in list(w.ledger.transitions(back.id))[0].reason
    w.run(56)
    end = mins(53) + timedelta(hours=4)                                 # 4 hours from when it was up, at 09:53
    assert posted(w)[-1].startswith(f"The test box of WX-7 is {ANN}'s until {control.clock(end, pol.tz)}")
    w.run(54 + 241)
    w.run(54 + 241 + 61)
    assert w.cloud.up() == []
    w.check(54 + 310)                                                   # the old `ready` holds no later box
    assert len(w.cloud.made) == 2


def test_box_hours_brings_back_a_box_that_went_down(tmp_path, pol):  # noqa: F811
    w = look(tmp_path, pol)
    w.check(2)
    w.run(40)
    say(w, 50, "box 2")
    w.check(51)
    assert w.cloud.up() == ["fake-2"]
    back = w.box_rows()[-1]
    assert posted(w)[-1] == (f"The test box of WX-7 is back up with wx/api@111111111111 on it. It is box "
                             f"{back.data['name']}. It stays up as the `box <hours>` on this issue says.")
    w.run(100)
    assert w.cloud.up() == ["fake-2"]
    w.run(50 + 121)
    assert w.cloud.up() == []


def test_a_new_head_while_a_box_is_held_is_checked_on_it_and_the_hold_stands(tmp_path, pol):  # noqa: F811
    w = look(tmp_path, pol)
    w.check(2)
    say(w, 10, "ready")
    w.run(11)
    w.forge.changes[0]["sha"] = SHA2
    w.check(20)
    assert len(w.verdicts()) == 2 and w.cloud.up() == ["fake-1"]
    w.run(200)
    assert w.cloud.up() == ["fake-1"]


def test_the_hold_and_its_grace_and_how_to_reach_the_box_are_the_teams_rows(tmp_path, pol):  # noqa: F811
    got, _ = boxes.settings({"hold_hours": 2, "grace_hours": 0.5, "look": "Open {name} from {issue}'s tunnel."})
    w = world(tmp_path, pol, verify="true", cfg=got)
    w.check(2)
    say(w, 10, "ready")
    w.run(11)
    [row] = w.box_rows()
    assert f"2 hours from when it was up. Open {row.data['name']} from WX-7's tunnel. Say `done`" in posted(w)[-1]
    w.run(131)
    w.run(160)
    assert w.cloud.up() == ["fake-1"]
    w.run(162)
    assert w.cloud.up() == []
    for key in ("hold_hours", "grace_hours"):
        with pytest.raises(ValueError, match=f"`cloud.{key}` must be a number of hours above 0"):
            boxes.settings({key: 0})


def test_a_row_for_a_release_candidates_check_alone_leaves_a_changes_fail_a_fail(tmp_path, pol):  # noqa: F811
    """The control plane ran a failed app spec again alone only on a release candidate (tools/boxminter.py:2767,
    STK-970); on a build's box it was the FAIL."""
    got, _ = boxes.settings({"reruns": [{"name": "a failed spec", "only": "candidate", "match": "^=== failed: "}]})
    w = world(tmp_path, pol, cfg=got, verify="echo '=== failed: e2e/j20.spec.ts:8'; exit 1")
    assert w.check(2).failed == 1 and len(w.verdicts()) == 1


# --- what an independent read of the change found (STK-3459): each a sequence that went wrong before its fix -------
def test_a_re_run_owed_by_a_box_that_went_down_runs_when_due_on_the_next_box_and_is_not_counted_as_run(tmp_path,
                                                                                                         pol):  # noqa: F811
    first = "echo 'SETUP-FAIL: s6-e2e: no studio worker'; exit 2"
    w = world(tmp_path, pol, cfg=cfg(), verify="test -f ../../ran || { touch ../../ran; %s; }" % first)
    w.check(2)                                                          # no verdict at 09:04, the re-run due 09:09
    say(w, 4.5, "ready")
    say(w, 4.6, "done")
    w.run(5)
    assert w.cloud.up() == []                                           # their `done` took the box down
    res = w.run(6)
    assert (res.created, res.started) == (0, 0) and w.verdicts() == []  # and nothing runs before its time
    w.check(9)
    assert len(w.verdicts()) == 1 and w.verdicts()[0].startswith("Verified on box: pass")
    assert "the re-run after its own setup" in [t.reason for t in w.ledger.transitions(w.box_rows()[-1].id)
                                               if t.rule == "minter.started"][0]
    assert all(not r.data.get("rerun") for r in w.box_rows())


def test_a_hold_is_one_changes_box_and_another_box_of_the_issue_going_down_leaves_it(tmp_path, pol):  # noqa: F811
    changes = [change(5, "WX-7"), change(6, "WX-7")]
    w = World(tmp_path, pol, Board([issue("WX-7", verify="true")]), Forge(changes, {SHA1: dict(TREE_ONE)}),
              cfg=boxes.Settings(idle_hours=0.5, max_boxes=4))
    w.check(2)
    say(w, 10, "ready")
    w.run(11)
    changes[0]["closed"] = True                                         # the first change merges: its box goes
    w.run(20)
    assert w.cloud.up() == ["fake-2"]
    w.run(70)                                                           # the other is still theirs
    assert w.cloud.up() == ["fake-2"]
    say(w, 71, "done")
    w.run(72)
    assert w.cloud.up() == [] and said(w, minter.DONE)[0][0] == "proceed"


TREE_ONE = {"compose.yml": "services:\n  web:\n    image: x\n    ports: ['3000:3000']\n"}


def test_a_ready_on_an_issue_whose_change_had_no_box_yet_holds_none_that_comes_later(tmp_path, pol):  # noqa: F811
    w = look(tmp_path, pol)
    w.check(2)
    w.forge.changes[0]["closed"] = True
    w.run(6)
    say(w, 10, "ready")                                                 # after the merge: nothing comes back
    w.run(11)
    w.forge.changes.append({**change(9, "WX-7", SHA2), "at": mins(100)})    # a follow-up change, days later
    w.check(101)
    assert len(w.cloud.up()) == 1
    w.run(101 + 40)                                                     # unused for over half an hour: no old hold
    assert w.cloud.up() == [] and all("is ann" not in t for t in posted(w))


def test_a_look_box_that_cannot_be_readied_goes_at_once_and_a_new_ready_tries_again(tmp_path, pol):  # noqa: F811
    w = look(tmp_path, pol)
    w.check(2)
    w.run(40)
    w.cloud.behaviour["compose_exit"] = 1
    say(w, 50, "ready")
    for n in (51, 52, 53, 64, 65, 76, 77, 78):                          # three tries, 10 minutes apart
        w.run(n)
        w.cloud.settle()
    assert w.cloud.up() == [] and "No test box will come for a look" in posted(w)[-1]
    assert "it could not be readied for a look" in list(w.ledger.transitions(w.box_rows()[-1].id))[-1].reason
    w.cloud.behaviour["compose_exit"] = 0
    say(w, 90, "ready")
    for n in (91, 92, 93, 94):
        w.run(n)
        w.cloud.settle()
    assert len(w.cloud.up()) == 1 and posted(w)[-1].startswith("The test box of WX-7 is ann@wexby.example's until")


def test_a_look_box_lost_while_it_is_readied_is_tried_again(tmp_path, pol):  # noqa: F811
    w = look(tmp_path, pol)
    w.check(2)
    w.run(40)
    w.cloud.boot = 10 ** 6                                              # the look's box never takes a script
    say(w, 50, "ready")
    w.run(51)
    w.run(51 + 16)                                                      # past the boot limit: deleted, one line
    assert w.cloud.up() == [] and "is not up yet: the box did not start within 15 minutes" in posted(w)[-1]
    w.cloud.boot = 0
    for n in (78, 79, 80, 81):
        w.run(n)
        w.cloud.settle()
    assert len(w.cloud.up()) == 1 and "is ann@wexby.example's until" in posted(w)[-1]


def test_a_re_run_that_nothing_starts_keeps_its_box_an_hour_past_its_time_not_to_its_limit(tmp_path, pol):  # noqa: F811
    w = world(tmp_path, pol, cfg=cfg(idle_hours=0.5), verify="echo 'SETUP-FAIL: x'; exit 2")
    w.check(2)                                                          # the re-run is due at 09:09
    w.board.held.append(edited(5))                                      # the issue asks for no check any more
    w.run(60)
    assert w.cloud.up() == ["fake-1"]
    w.run(9 + 61)                                                       # an hour past its time: idle like any box
    assert w.cloud.up() == []


def test_a_row_that_runs_again_every_time_needs_a_least_wait(tmp_path):
    with pytest.raises(ValueError, match="`times: every` needs an `after_min` of 1 or more"):
        boxes.settings({"reruns": [{"name": "n", "match": "x", "times": "every"}]})
