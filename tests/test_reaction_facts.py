"""The facts a change's reaction rows read, and what runs again by itself after a fix (STK-4129, the engine side of
STK-4119), each from the operating team's events of 2026-11-20 to 11-23:

1. A red that is no verdict: mandately#450 (11-20 18:08, `tests (1/2)` cancelled) and #474 (11-23 01:11, 02:27 and
   03:26, `pages (2/2)` cancelled) were red only through a job that was cancelled, which the merge check's summing-up
   `check` reported as `failure`, and their builder was told to fix it three times. Such a red is the change's wait
   `no_verdict`: CI's re-run, never its builder (core.integrator `_no_verdict`).
2. A red that is not the change's own: the product's #1678 (11-23 11:38) and #1679 were red in the same
   `test_sentry_setup` tests from a library release; the hold `red_elsewhere` keeps a row from waking the builder for
   it, and the red runs again once main moves past a merged change (core.integrator `_again`).
3. A box check whose verdict is still to come: STK-4097's change was woken at 18:31 ("all 4 in use") and at 21:05 (its
   second run due) though no FAIL stood; the holds `box_due` and `box_queued`.
4. An `after` met once the fix is live: STK-4094's train waited for STK-4098's close at 21:26, two hours after it merged
   (19:25) and was live (19:30); the wait fact `after_live` (core.waits).
5. A box FAIL run again once after a fix: STK-3920's check failed on the J4 flake and each run after needed a person's
   `recheck`, the last after STK-4097's fix merged (core.minter `again`).
No test touches the network."""
from __future__ import annotations

import json
from datetime import timedelta

import pytest

from conftest import format_4
from mandately.core import integrator, mainline, minter, policy, reactions, waits
from mandately.core.events import Actor, Event
from mandately.core.ledger import Row, SQLiteLedger, Transition
from fake_http import T0
from test_integrator_shipper import A, B, C, F, LANDER, PACKS, Board, Fresh, at, with_lander

ANN = Actor("ann", "Ann", "person")
TEST_LINE = r"'^(?:FAILED|ERROR|\s*\d+\) \[\w+\] ›)\s+(\S+)'"   # pytest's failures and errors, and Playwright's


class Lands(Board):
    """The board with the Lander on it, and WX-23 (class D) beside WX-21 and WX-22, each a change's issue."""

    def __init__(self, meta: dict | None = None):
        super().__init__()
        self.said.append(Event("board", "issue.created", T0, "WX-23", ANN,
                               {"status": "todo", "title": "WX-23", "labels": ["impact-d"],
                                "consent_block": "scope: wx/api:src/\\*\nkeys: none"}, id="b:WX-23"))
        if meta:
            self.said = [Event(e.source, e.kind, e.at, e.ref, e.actor, {**e.data, "metadata": meta}, id=e.id)
                         if e.ref == "WX-22" else e for e in self.said]

    def people(self):
        return [*super().people(), LANDER]


def rules(tmp_path, red_row: str | None = None, extra: str = "") -> policy.PolicySet:
    """The default pack with the Lander as the role that builds, the test line of pytest and Playwright, and the
    `change.waits` rows as a team writes them: `red_row` in place of the default `red` row, and `extra` more."""
    import shutil
    d = tmp_path / ".mandately"
    shutil.copytree(PACKS / "default", d)
    (d / "people.yml").write_text("owner: [ann]\nroles:\n  release: [ann]\n  go: [ann, bea]\n  ship: [ann, cy]\n"
                                  "agents: [Integrator, claude, Lander]\naliases:\n"
                                  "  multica-agent:a-int: Integrator\n  multica-agent:a-land: Lander\n")
    f = d / "lifecycle.yml"
    text = f.read_text().replace("then: wake Builder,", "then: wake Lander,")
    text = text.replace("  test_line: '^(?:FAILED|FAIL:?|--- FAIL:)\\s+(\\S+)'", f"  test_line: {TEST_LINE}", 1)
    if red_row is not None:
        start = text.index("  red: {when: [change_waits,")
        end = text.index("\n  refused: {", start)
        text = text[:start] + red_row + text[end:]
    f.write_text(format_4(text.replace("\nreactions:\n", "\nreactions:\n" + extra, 1)))
    return policy.load(d)


def go(pol, led, board, forge, minutes: float):
    from mandately.core import watch
    return watch.run_once(pol, led, board, forge, start=T0 - timedelta(minutes=5), now=at(minutes),
                          roles=with_lander())


def kept(led, n: int = 22) -> dict:
    return led.get(f"git:wx/api#{n}").data["judged"].get("waits") or {}


def records(led, rule: str, n: int = 22) -> list[Transition]:
    return [t for t in led.transitions(f"git:wx/api#{n}") if t.rule == rule]


# --- 1. a red that is no verdict -------------------------------------------------------------------------------------
NV = ("  nv: {when: [change_waits, waits is no_verdict], then: wake note, why: a red of cancelled jobs is noted, "
      "after_min: 90}\n")
SUMS = "Run echo \"changes=$CHANGES lint=$LINT tests=$TESTS pages=$PAGES\""


@pytest.mark.parametrize("job, tail", [
    ("tests (1/2)", "........ [ 62%] | error: The operation was canceled."),           # mandately#450, 11-20
    ("pages (2/2)", "........ [ 94%] | error: The operation was canceled."),           # mandately#474, 11-23
    ("lint", "error: The job running on runner 3 has exceeded the maximum execution time of 15 minutes."),
])
def test_mandately_450_and_474_a_red_of_cancelled_jobs_runs_again_and_never_wakes_its_builder(tmp_path, job, tail):
    """The summing-up `check` ended `failure` for a job that was cancelled (by GitHub, or at its time limit): no
    verdict. Its failed jobs run again, as a fresh run does, up to twice a commit (STK-4843, `change.reruns`); red again
    after that, it waits as `no_verdict`, which no row
    of the default pack reads, so neither the Integrator's note nor `reactions.red` an hour on reaches the Lander. A
    team's row on `no_verdict` notes it, mentioning nobody."""
    pol = rules(tmp_path, extra=NV)
    board, forge, led = Lands(), Fresh(), SQLiteLedger()
    forge.pr(22, 1, A)
    forge.red[A], forge.runs[A] = ["check: failure"], {"check": 77}
    forge.logs["check"] = (["Run echo"], f"{SUMS} | CHANGES: success | LINT: success",
                           [(job, "cancelled (time limit)" if job == "lint" else "cancelled", [f"Run {job}"], tail)])
    go(pol, led, board, forge, 10)
    assert forge.reruns == [77] and board.woken == [] and records(led, "integrator.red") == []
    assert kept(led) == {"why": "no_verdict", "detail": "check: failure", "since": at(10).isoformat()}
    for n in (11, 40, 71, 72, 99):                          # red again so: a second re-run, no third, nobody woken
        go(pol, led, board, forge, n)
    assert forge.reruns == [77, 77] and board.woken == [] and kept(led)["since"] == at(10).isoformat()
    assert len(forge.read) == 1                             # the logs are read once for the head and its red
    go(pol, led, board, forge, 100)
    (note,) = [(ref, text, mention) for ref, text, mention in board.comments if "has not merged" in text]
    assert note[0] == "WX-22" and note[2] == () and "a required check ended with no verdict (a job was cancelled, " \
        "or stopped at its time limit) for 90 minutes (check: failure)" in note[1]
    forge.red[A] = []                                       # a re-run by hand goes green: it merges
    go(pol, led, board, forge, 101)
    assert forge.merged == [(22, A)]


@pytest.mark.parametrize("red, logs, told", [
    (["check: cancelled"], {}, False),                      # the check itself was cancelled
    (["check: failure"], {"check": (["Run echo"], "TESTS: failure", [            # a job failed beside the cancelled
        ("tests (2/2)", "failure", ["Run tests"], "FAILED tests/test_z.py::test_y - assert"),
        ("pages", "cancelled", [], None)])}, True),
    (["tests (1/3): failure"], {"tests (1/3)": (["Run tests"], "FAILED tests/test_z.py::test_y", [
        ("tests (2/3)", "cancelled", [], None)])}, True),   # a matrix job failed, its siblings cancelled (fail-fast)
    (["ci: failure"], {}, True),                            # a red whose log cannot be read is the change's own
])
def test_only_a_red_with_no_verdict_in_any_job_is_kept_from_the_builder(tmp_path, red, logs, told):
    pol = rules(tmp_path)
    board, forge, led = Lands(), Fresh(), SQLiteLedger()
    forge.pr(22, 1, A)
    forge.red[A], forge.logs = red, logs
    go(pol, led, board, forge, 10)
    assert [who for _, who, _ in board.woken] == ([LANDER.id] if told else [])
    assert kept(led)["why"] == ("red" if told else "no_verdict")


# --- 2. a red that is not the change's own ---------------------------------------------------------------------------
SENTRY = ("ERROR tests/scanml/test_sentry_setup.py::test_non_terminal_best_effort_events_are_filtered[_load_anchors] - "
          "assert False is True | +  where False = <function init_sentry>() | ERROR tests/scanml/test_sentry_setup.py::"
          "test_otel_exporter_failure_is_filtered - assert False is True | 2162 passed, 79 skipped, 11 errors")
QUIET_RED = ("  red: {when: [change_waits, \"waits in [red, conflict]\", not run_going, not red_elsewhere], "
             "then: wake Lander, why: a red of its own goes back to its builder, after_min: 60}")


def two_reds(forge: Fresh, second: bool = True) -> None:
    forge.pr(22, 1, A)
    forge.red[A], forge.runs[A] = ["parent-tests: failure"], {"parent-tests": 7}
    forge.logs["parent-tests"] = (["Script and scanml tests"], SENTRY)
    if second:
        forge.pr(23, 2, B, issue="WX-23")
        forge.red[B], forge.runs[B] = ["parent-tests: failure"], {"parent-tests": 8}


@pytest.mark.parametrize("second", [True, False], ids=["red elsewhere too", "its own"])
def test_the_products_1678_a_red_in_tests_another_change_failed_too_wakes_nobody_an_hour_on(tmp_path, second):
    """The product's #1678 (STK-3668) was told its red at 10:38 and woken again at 11:38 by `reactions.red`, though
    #1679 had been told the same eleven failed tests at 10:54: a library release broke them, not either change. The
    red's record keeps its failed tests (`main.test_line`, read from the forge's ` | `-joined tail), and a row with
    `not red_elsewhere` wakes nobody for it. A red of its own still wakes the builder an hour on."""
    pol = rules(tmp_path, red_row=QUIET_RED)
    board, forge, led = Lands(), Fresh(), SQLiteLedger()
    two_reds(forge, second)
    go(pol, led, board, forge, 10)                          # each red gets its fresh runs first: two a commit
    go(pol, led, board, forge, 11)
    assert sorted(forge.reruns) == ([7, 7, 8, 8] if second else [7, 7]) and board.woken == []
    go(pol, led, board, forge, 12)                          # red again: each builder is told once, by the Integrator
    told = sorted(ref for ref, _, _ in board.woken)
    assert told == (["WX-22", "WX-23"] if second else ["WX-22"])
    (t,) = records(led, "integrator.red")
    assert t.data["tests"] == [
        "tests/scanml/test_sentry_setup.py::test_non_terminal_best_effort_events_are_filtered[_load_anchors]",
        "tests/scanml/test_sentry_setup.py::test_otel_exporter_failure_is_filtered"]
    for n in (40, 72, 73, 120):
        go(pol, led, board, forge, n)
    assert sorted(ref for ref, _, _ in board.woken) == told + ([] if second else ["WX-22"])
    woke = [t.reason for t in led.transitions("git:wx/api#22") if t.rule == "change.waits"]
    assert woke == ([] if second else [woke[0]]) and (second or woke[0].startswith("Woke Lander: wx/api#22 passed"))


def told_red(led, n: int, tests: list[str], minutes: float) -> None:
    """Change wx/api#<n> told a red in `tests` at `minutes` (`integrator._red`'s record)."""
    row = led.get(f"git:wx/api#{n}") or Row(f"git:wx/api#{n}", "land", "opened", at(0), at(0), data={"repo": "wx/api"})
    led.put(row)
    led.record(Transition(row.id, at(minutes), row.state, "mandately", "bot", from_state=row.state, event=f"e:red:{n}",
                          verdict="record", rule=integrator.RED_RULE, data={"sha": F, "tests": tests}))


def test_the_products_1678_a_red_shared_with_another_change_runs_again_once_the_fix_merges_not_on_any_merge(tmp_path):
    """#1678 kept a stale red after the library's pin merged, its one fresh run having come before it. A merge that
    shows nothing of the fix (a docs change, 10:50) runs nothing and sets no mark, so the run is still there when the
    pin merges having failed the same tests itself: then the red runs once more, brought up to date
    (`integrator.again`), once for its head."""
    pol = rules(tmp_path)
    board, forge, led = Lands(), Fresh(), SQLiteLedger()
    two_reds(forge)
    for n in (10, 11, 12):                                  # two fresh runs a commit, then its builder is told
        go(pol, led, board, forge, n)
    assert records(led, "integrator.again") == [] and forge.updates == []
    tests = records(led, "integrator.red")[0].data["tests"]
    forge.landed(29, 15, C, None, paths=("docs/upgrade.md",))          # unrelated: main moves past it
    forge.behind.update({A, B})
    for n in (16, 17):
        go(pol, led, board, forge, n)
    assert records(led, "integrator.again") == [] and forge.updates == []
    assert led.marks(integrator.AGAIN) == {}
    told_red(led, 30, tests[:1], 18)                    # the pin's own change was red in them before its fix commit
    forge.landed(30, 20, F, "WX-21", paths=("requirements.txt",))
    go(pol, led, board, forge, 21)
    go(pol, led, board, forge, 22)
    (t,) = records(led, "integrator.again")
    assert sorted(forge.updates) == [(22, A), (23, B)] and t.data["fix"] == "git:wx/api#30"
    assert t.reason.startswith("Red at aaaaaaa in tests/scanml/test_sentry_setup.py::") and \
        t.reason.endswith("when its agent was told, and since then wx/api#30 failed them too, and merged: brought up "
                          "to date, once.")
    for n in (23, 30):
        go(pol, led, board, forge, n)
    assert sorted(forge.updates) == [(22, A), (23, B)] and len(records(led, "integrator.again")) == 1


def test_a_red_runs_again_only_on_what_shows_its_fix(tmp_path):
    """Each kind of evidence that the fix of a red's failed tests is on main, and a merge that shows none."""
    pol = rules(tmp_path)
    led = SQLiteLedger()
    tests = ["tests/test_x.py::t"]
    told_red(led, 22, tests, 10)
    assert integrator.again_due("wx/api#22", "wx/api", F, pol, led) is None
    told_red(led, 23, tests, 12)                        # it failed elsewhere too: still no fix
    led.put(Row("git:wx/api#29", "land", "merged", at(1), at(15), closed=at(15),
                data={"repo": "wx/api", "merged_sha": C, "paths": ["src/app.py"]}))
    assert integrator.again_due("wx/api#22", "wx/api", F, pol, led) is None
    row = led.get("git:wx/api#23")                      # the change that shared them passes since
    row.data["judged"] = {"sha": B, "conclusion": "success", "why": "passed", "since": at(20).isoformat()}
    led.put(row)
    assert integrator.again_due("wx/api#22", "wx/api", F, pol, led) == (
        "git:wx/api#23", tests, "wx/api#23 failed them too, and passes since")
    row.data["judged"]["since"] = at(11).isoformat()    # a pass before it failed them is no fix
    led.put(row)
    assert integrator.again_due("wx/api#22", "wx/api", F, pol, led) is None
    led.put(Row("main:wx/api:tests:f", "main", "flaky", at(9), at(18), closed=at(18),
                data={"repo": "wx/api", "check": "tests", "failed": {"tests (1/2)": {"tests": tests}}}))
    assert integrator.again_due("wx/api#22", "wx/api", F, pol, led) == (
        "main:wx/api:tests:f", tests, "main's red in them closed (tests)")
    led.put(Row("git:wx/api#30", "land", "merged", at(1), at(16), closed=at(16),
                data={"repo": "wx/api", "merged_sha": F, "paths": ["tests/test_x.py"]}))     # the first to come wins
    assert integrator.again_due("wx/api#22", "wx/api", F, pol, led) == (
        "git:wx/api#30", tests, "wx/api#30 changed their file")


def test_a_red_of_its_own_gets_no_run_after_a_merge():
    led = SQLiteLedger()
    row = Row("git:wx/api#22", "land", "opened", at(1), at(1), data={"repo": "wx/api"})
    led.put(row)
    led.record(Transition(row.id, at(10), "opened", "mandately", "bot", from_state="opened", event="e:red",
                          verdict="record", rule=integrator.RED_RULE, data={"sha": A, "tests": ["tests/test_x.py::t"]}))
    merged = Row("git:wx/api#30", "land", "merged", at(1), at(20), closed=at(20),
                 data={"repo": "wx/api", "merged_sha": F, "paths": ["src/y.py"]})
    led.put(merged)
    pol = policy.load(PACKS / "default")
    assert integrator.again_due("wx/api#22", "wx/api", A, pol, led) is None    # nothing shows its fix
    led.put(Row("git:wx/api#30", "land", "merged", at(1), at(20), closed=at(20),
                data={"repo": "wx/api", "merged_sha": F, "paths": ["tests/test_x.py"]}))
    assert integrator.again_due("wx/api#22", "wx/api", A, pol, led) == (                     # the fix names it
        "git:wx/api#30", ["tests/test_x.py::t"], "wx/api#30 changed their file")


def test_the_forges_one_line_tail_names_each_failed_test(tmp_path):
    """The forge joins a log's lines with ` | ` (adapters/github.py `log_tail`): `main.test_line` starts at a line's
    start, so the tail was read whole and no test was ever kept (main's rows, from 2026-11-17)."""
    pol = rules(tmp_path)
    tail = "...ok | FAILED tests/test_a.py::t1 - AssertionError | FAILED tests/test_b.py::t2 | 2 failed, 9 passed"
    assert mainline.tests_in(tail, pol) == ["tests/test_a.py::t1", "tests/test_b.py::t2"]
    assert mainline.tests_in("  1) [chromium] › e2e/j4.spec.ts:12:3 › J4 flow\n1 failed", pol) == [
        "e2e/j4.spec.ts:12:3"]
    assert mainline.tests_in(None, pol) == []


# --- 3. a box check whose verdict is still to come -------------------------------------------------------------------
BOX = ("  box: {when: [change_waits, waits is box, not run_going, not box_due], then: wake Lander, "
       "why: a failed or timed-out test box goes back to its builder, after_min: 30}\n")


def test_stk_4097_a_box_check_still_to_come_wakes_nobody_and_a_fail_wakes_the_builder_after_30_minutes(tmp_path):
    """STK-4097's change waited for its box check, first queued (18:31, "all 4 in use") then for its second run
    (21:05), and `reactions.box` woke the Lander both times with nothing to fix: the merge check's `box` is pending
    while the verdict is still to come and failed for a FAIL. `not box_due` keeps the row to a FAIL or a check stopped
    at its time limit (a FAIL, exit 124)."""
    pol = rules(tmp_path, extra=BOX)
    board, forge, led = Lands({"verify": "bash tools/testbox/check.sh"}), Fresh(), SQLiteLedger()
    forge.pr(22, 1, A)
    for n in (10, 41, 60, 99):
        go(pol, led, board, forge, n)
    assert led.get("git:wx/api#22").data["judged"]["why"] == "box" and board.woken == []
    box = Row("box:wx/api#22/1", "box", minter.PLANNED, at(10), at(10), refs=["git:wx/api#22", "board:WX-22"])
    led.put(box)
    assert not minter.queued("wx/api#22", led)
    led.record(Transition(box.id, at(11), minter.PLANNED, "mandately", "bot", from_state=minter.PLANNED,
                          event=f"{box.id}#waiting", verdict="record", rule="minter.waiting",
                          reason="wx/api@aaaaaaaaaaaa waits for a free test box: all 4 are in use."))
    x = reactions.reading(pol, led, at(100))
    (r,) = [r for r in pol.reactions if r.key == "reactions.box"]
    (f,) = list(reactions.FACTS[r.on].read(r, x))
    assert reactions.HOLDS["box_due"](f, x) and reactions.HOLDS["box_queued"](f, x)
    want = minter.wanted({"ref": "wx/api#22", "repo": "wx/api", "sha": A, "issue": "WX-22"}, led)
    row = led.get("git:wx/api#22")
    led.record(Transition(row.id, at(100), row.state, "mandately", "bot", from_state=row.state,
                          event=f"box:{want.key}#verdict", verdict="record", rule="minter.verdict",
                          reason=f"{minter.VERIFIED}: {minter.FAIL} (exit 124) for wx/api@{A[:12]}"))
    for n in (101, 129):
        go(pol, led, board, forge, n)
    assert board.woken == []
    go(pol, led, board, forge, 131)
    assert [(ref, who) for ref, who, _ in board.woken] == [("WX-22", LANDER.id)]


# --- 4. an `after` met once the fix is live --------------------------------------------------------------------------
TRAIN_WAITS = """waits:
  holds:
    - {when: [after_open, metadata.train_members, not after_live], then: after, why: a train waits for its fix's code}
    - {when: [after_open, not metadata.train_members], then: after, why: an issue its after mark names is still open}
    - {when: [], then: none, why: nothing holds it}
"""


def train_rules(tmp_path, rows: str = TRAIN_WAITS) -> policy.PolicySet:
    import shutil
    d = tmp_path / ".mandately"
    shutil.copytree(PACKS / "default", d)
    f = d / "lifecycle.yml"
    text = f.read_text()
    start = text.index("\nwaits:\n")
    end = text.index("  box:", start)
    f.write_text(text[:start + 1] + rows + text[end:])
    return policy.load(d)


def stk_4094(led, repo: str = "acme/mandately") -> None:
    """STK-4094, the train of 2026-11-23, after STK-4098; STK-4098's change merged at 19:25 as 524d0e23."""
    day = T0.replace(hour=0, minute=0)
    led.put(Row("board:STK-4098", "request", "merged", day, day))
    led.put(Row("board:STK-4094", "request", "admitted", day, day,
                data={"metadata": {"after": "STK-4098", "train_members": ["STK-4051"]}}))
    led.put(Row("board:STK-4052", "request", "admitted", day, day, data={"metadata": {"after": "STK-4098"}}))
    led.put(Row(f"git:{repo}#483", "land", "merged", day, day.replace(hour=19, minute=25),
                closed=day.replace(hour=19, minute=25), refs=["board:STK-4098"],
                data={"repo": repo, "issue": "STK-4098", "merged_sha": "524d0e237dc97ebd090b3c0cb679fc34b83c7d9e"}))


def test_stk_4094_a_trains_after_is_met_once_its_fix_is_live_and_another_after_keeps_the_close(tmp_path):
    """STK-4094's `after: STK-4098` held the train until STK-4098 closed at 21:26, two hours after its change merged
    (19:25) and went live (19:30; the close waits `quiet_min`, as the control plane's did). With a row of `[after_open,
    metadata.train_members, not after_live]`, the train's wait ends at 19:30, when follow-main's mark says the stack
    runs the merge; an item's plain `after` (STK-4052's) keeps waiting for the close."""
    pol = train_rules(tmp_path)
    led = SQLiteLedger()
    stk_4094(led)
    day = T0.replace(hour=0, minute=0)
    today = day.date().isoformat()
    assert waits.held(led.get("board:STK-4094"), pol, led, today) == "after STK-4098"     # merged, not live
    assert waits.live_at("STK-4098", led) is None
    led.set_mark("runs:acme/mandately", json.dumps({"commit": "524d0e237dc9",
                                                                "at": day.replace(hour=19, minute=30).isoformat()}))
    assert waits.live_at("STK-4098", led) == day.replace(hour=19, minute=30)
    assert waits.held(led.get("board:STK-4094"), pol, led, today) is None
    assert waits.held(led.get("board:STK-4052"), pol, led, today) == "after STK-4098"
    x = reactions.reading(pol, led, day.replace(hour=19, minute=31))
    (r,) = [r for r in pol.reactions if r.on == "after.closed"]
    facts = {f.issue: f for f in reactions.FACTS[r.on].read(r, x)}
    assert set(facts) == {"STK-4094"} and facts["STK-4094"].at == day.replace(hour=19, minute=30)
    assert reactions._after_text(r, facts["STK-4094"], None, x) == (
        "This item came after STK-4098: STK-4098 has its fix merged and live where it runs. It waits on nothing now: "
        "pick it up.")


CODE_WAITS = """waits:
  holds:
    - {when: [after_open, metadata.train_members, not after_live], then: after, why: a train waits for its fix's code}
    - {when: [after_open, mark.after_kind is code, not after_live], then: after, why: it waits for its after's code}
    - {when: [after_open, not metadata.train_members, not mark.after_kind is code], then: after, why: still open}
    - {when: [], then: none, why: nothing holds it}
"""


def test_an_item_whose_after_kind_is_code_waits_for_the_code_not_the_close(tmp_path):
    """STK-4168: STK-4130 found no board mark that says an item waits for another item's code, so only a train's
    `after` could end at `after_live`. The `after_kind` mark (`code`) says it for any item, as the pack names its key."""
    pol = train_rules(tmp_path, CODE_WAITS)
    led = SQLiteLedger()
    stk_4094(led)
    day = T0.replace(hour=0, minute=0)
    led.put(Row("board:STK-4053", "request", "admitted", day, day,
                data={"metadata": {"after": "STK-4098", "after_kind": "code"}}))
    today = day.date().isoformat()
    held = {k: waits.held(led.get(f"board:{k}"), pol, led, today) for k in ("STK-4094", "STK-4053", "STK-4052")}
    assert held == dict.fromkeys(held, "after STK-4098")                  # merged, not live
    led.set_mark("runs:acme/mandately", json.dumps({"commit": "524d0e237dc9",
                                                    "at": day.replace(hour=19, minute=30).isoformat()}))
    held = {k: waits.held(led.get(f"board:{k}"), pol, led, today) for k in held}
    assert held == {"STK-4094": None, "STK-4053": None, "STK-4052": "after STK-4098"}
    f = tmp_path / ".mandately" / "playbooks.yml"
    f.write_text(f.read_text().replace("  after_kind: after_kind ", "  after_kind: waits_for "))
    renamed = policy.load(tmp_path / ".mandately")
    led.put(Row("board:STK-4054", "request", "admitted", day, day,
                data={"metadata": {"after": "STK-4098", "waits_for": "Code"}}))
    assert waits.held(led.get("board:STK-4054"), renamed, led, today) is None
    assert waits.held(led.get("board:STK-4053"), renamed, led, today) == "after STK-4098"    # its key is waits_for now


def test_a_later_commit_on_the_stack_or_a_deploy_that_shipped_it_is_live_and_an_older_one_is_not():
    led = SQLiteLedger()
    stk_4094(led, "wx/api")
    day = T0.replace(hour=0, minute=0)
    led.put(Row("git:wx/api#484", "land", "merged", day, day.replace(hour=19, minute=40),
                closed=day.replace(hour=19, minute=40), data={"repo": "wx/api", "merged_sha": "e" * 40}))
    led.put(Row("git:wx/api#482", "land", "merged", day, day.replace(hour=19, minute=10),
                closed=day.replace(hour=19, minute=10), data={"repo": "wx/api", "merged_sha": "d" * 40}))
    led.set_mark("runs:wx/api", json.dumps({"commit": "d" * 40, "at": day.replace(hour=19, minute=30).isoformat()}))
    assert waits.live_at("STK-4098", led) is None             # built before the merge
    led.set_mark("runs:wx/api", json.dumps({"commit": "e" * 12, "at": day.replace(hour=19, minute=50).isoformat()}))
    assert waits.live_at("STK-4098", led) == day.replace(hour=19, minute=50)
    led.set_mark("runs:wx/api", None)
    led.put(Row("git:wx/api/deployments/9", "ship", "success", day.replace(hour=19, minute=31),
                day.replace(hour=19, minute=36), closed=day.replace(hour=19, minute=36),
                data={"repo": "wx/api", "sha": "e" * 40, "state": "success", "via": "deployment", "commits": []}))
    assert waits.live_at("STK-4098", led) == day.replace(hour=19, minute=36)    # it began after the merge
    led.put(Row("git:wx/api#485", "land", "opened", day, day, refs=["board:STK-4098"],
                data={"repo": "wx/api", "issue": "STK-4098"}))
    assert waits.live_at("STK-4098", led) is None             # a change of it still open: its fix is not all live


# --- 5. a box FAIL run again once after a fix ------------------------------------------------------------------------
J4 = ["Running 23 tests using 1 worker", "  1) [chromium] › e2e/j4.spec.ts:12:3 › J4 remake flow", "1 failed"]


def stk_3920(led, pol, n: int, sha: str, issue: str, lines: list[str], minutes: float) -> minter.Want:
    """Change wx/api#<n> of `issue`, which asks for a box check, and a FAIL of it at `minutes` with `lines`."""
    led.put(Row(f"board:{issue}", "request", "building", at(0), at(0),
                data={"metadata": {"verify": "bash tools/testbox/standard-check.sh app"}}))
    row = led.get(f"git:wx/api#{n}") or Row(f"git:wx/api#{n}", "land", "opened", at(0), at(0),
                                              data={"repo": "wx/api", "issue": issue})
    led.put(row)
    want = minter.wanted({"ref": f"wx/api#{n}", "repo": "wx/api", "sha": sha, "issue": issue}, led)
    led.record(Transition(row.id, at(minutes), row.state, "mandately", "bot", from_state=row.state,
                          event=f"box:{want.key}#verdict", verdict="record", rule="minter.verdict",
                          reason=f"{minter.VERIFIED}: {minter.FAIL} (exit 1) for wx/api@{sha[:12]}",
                          data={"lines": lines}))
    return want


class Said:
    def __init__(self):
        self.comments: list[tuple[str, str]] = []

    def comment(self, ref, text, mention=()):
        self.comments.append((ref, text))


def box_pass(led, n: int, sha: str, issue: str, minutes: float) -> None:
    want = minter.wanted({"ref": f"wx/api#{n}", "repo": "wx/api", "sha": sha, "issue": issue}, led)
    row = led.get(f"git:wx/api#{n}")
    led.record(Transition(row.id, at(minutes), row.state, "mandately", "bot", from_state=row.state,
                          event=f"box:{want.key}#verdict", verdict="record", rule="minter.verdict",
                          reason=f"{minter.VERIFIED}: {minter.PASS} for wx/api@{sha[:12]}"))


@pytest.mark.parametrize("how", ["shared", "named", "green"])
def test_stk_3920_a_box_fail_runs_again_once_after_its_fix_and_not_after_an_unrelated_merge(tmp_path, how):
    """STK-3920's check failed on the J4 flake at 14:32, 15:32 and 18:17, and each run needed a person's new `recheck`
    value, the last after STK-4097's fix (the product's #1687) merged. A merge that shows nothing of the fix (`src/app.py`
    of another change) runs nothing and sets no mark. Then what shows it does: #1687 merges having failed the spec in
    its own check (`shared`), or changing its file (`named`), or another change that failed it passes since (`green`).
    The head gets a `recheck` of Mandately's own: a new check, once; a second FAIL at that head stands."""
    pol = rules(tmp_path)
    led, board = SQLiteLedger(), Said()
    want = stk_3920(led, pol, 1683, A, "STK-3920", J4, 30)
    if how in ("shared", "green"):
        stk_3920(led, pol, 1687 if how == "shared" else 1686, B, "STK-4097" if how == "shared" else "STK-4089", J4, 40)
    assert minter.again(want, board, pol, led, at(50)) is None          # main has not moved since
    led.put(Row("git:wx/api#1685", "land", "merged", at(0), at(55), closed=at(55),
                data={"repo": "wx/api", "issue": "STK-4052", "merged_sha": C, "paths": ["src/app.py"]}))
    assert minter.again(want, board, pol, led, at(56)) is None and board.comments == []
    assert led.marks(minter.AGAIN) == {}
    if how == "green":
        box_pass(led, 1686, C, "STK-4089", 60)          # its next head passes
        fix = "git:wx/api#1686"
    else:
        row = led.get("git:wx/api#1687") or Row("git:wx/api#1687", "land", "opened", at(0), at(0))
        row.state, row.closed, row.refs = "merged", at(60), ["board:STK-4097"]
        row.data = {"repo": "wx/api", "issue": "STK-4097", "merged_sha": F,
                    "paths": ["e2e/j4.spec.ts"] if how == "named" else ["src/app.py"]}
        led.put(row)
        fix = "git:wx/api#1687"
    assert minter.again(want, board, pol, led, at(61)) == fix
    again = minter.wanted({"ref": "wx/api#1683", "repo": "wx/api", "sha": A, "issue": "STK-3920"}, led)
    assert again.recheck == f"again:{fix.removeprefix('git:')}" and again.key != want.key
    (t,) = [t for t in led.transitions("git:wx/api#1683") if t.rule == "minter.again"]
    assert t.data["tests"] == ["e2e/j4.spec.ts:12:3"] and board.comments == [("STK-3920", t.reason)]
    assert t.reason.startswith("The box check of wx/api@aaaaaaaaaaaa runs again once by itself: it failed in "
                               f"e2e/j4.spec.ts:12:3, and since then {fix.removeprefix('git:')} ")
    stk_3920(led, pol, 1683, A, "STK-3920", J4, 70)                     # the new check fails too
    assert minter.again(again, board, pol, led, at(80)) is None and len(board.comments) == 1
    assert minter.wanted({"ref": "wx/api#1683", "repo": "wx/api", "sha": C, "issue": "STK-3920"}, led).recheck == ""


def test_a_box_fail_of_its_own_runs_again_for_nobody(tmp_path):
    pol = rules(tmp_path)
    led, board = SQLiteLedger(), Said()
    want = stk_3920(led, pol, 1683, A, "STK-3920", J4, 30)
    led.put(Row("git:wx/api#1687", "land", "merged", at(0), at(60), closed=at(60),
                data={"repo": "wx/api", "merged_sha": F, "paths": ["src/app.py"]}))
    assert minter.again(want, board, pol, led, at(61)) is None and board.comments == []
    plain = stk_3920(led, pol, 1690, C, "STK-4100", ["exit 1"], 30)     # no failed test named: nothing to compare
    assert minter.again(plain, board, pol, led, at(61)) is None


def test_the_box_run_again_mark_goes_with_the_changes_other_marks_once_it_merges(tmp_path):
    """The mark `boxagain:<ref>` (core.minter `again`) stays while its change is open and goes when it merges, as the
    Integrator's own marks do (`_passed`), so none builds up on the ledger."""
    pol = rules(tmp_path)
    board, forge, led = Lands(), Fresh(), SQLiteLedger()
    forge.pr(22, 1, A)
    forge.pr(23, 2, B, issue="WX-23")
    for n in (22, 23):
        led.set_mark(f"{minter.AGAIN}wx/api#{n}", json.dumps({"sha": A, "fix": "wx/api#30", "at": at(5).isoformat()}))
    go(pol, led, board, forge, 10)
    assert set(led.marks(minter.AGAIN)) == {"boxagain:wx/api#22", "boxagain:wx/api#23"}
    forge.landed(22, 11, A, "WX-22")
    go(pol, led, board, forge, 12)
    assert set(led.marks(minter.AGAIN)) == {"boxagain:wx/api#23"}
