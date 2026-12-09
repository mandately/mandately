"""A wake that loops is stopped, then told to a person once (STK-3356, the owner's correction of 2026-11-15: stop the
leak first, then escalate). From 23:21:51Z on 2026-11-14 to 00:40:46Z, a time limit whose acts went unrecorded (part 2,
fixed by mandately#310) woke the Conductor on every pass: 51 runs on STK-3373, 17 on STK-3321 and 8 on STK-3312, and
nobody heard of it for an hour. Before a row wakes an agent, selection.yml's `loop` table (the default pack's here)
reads the agent's runs on the item from the `run` rows and stops the row's wakes there once more than 5 started within
60 minutes (core.reactions `_breaker`); the trip is recorded once on the item, `mand health` names it, and one notice
goes per trip (core.notify `run.loop`).

Tonight's runs on the three issues are below as the ledger held them (its `run` rows: issue, whose, opened, closed),
moved onto test_intake.py's clock: 23:00Z is its T0. `C` is the Conductor, `o` another agent. The old part 2 behaviour
is simulated by a limit row whose acts are never recorded, so it wakes on every pass, as tonight; each wake comes back
as a comment by Mandately's board account, as Multica's does. Passes run one a minute over the whole span."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from conftest import aged
from mandately.cli import loops as loops_cli
from mandately.core import health, notify, policy, reactions, watch
from mandately.core.events import Actor
from mandately.core.ledger import SQLiteLedger
from test_afterlift import CONDUCTOR, REG, Wakes
from test_intake import AGENT, ANN, T0, ev, mins
from test_job_notices import Chat
from test_reactions import CONTROL, MAND, held, move, pol_with
from test_runends import finished, started

LOOPING = "  looping: {on: state.entered, kinds: [request], states: [in_progress], wake: Conductor, after_min: 1}\n"
NIGHT = datetime(2026, 11, 14, 23, 0, tzinfo=timezone.utc)      # T0 on test_intake.py's clock
RUNS = """\
STK-3312 C 23:21:51 23:24:17|STK-3321 C 23:21:51 23:24:55|STK-3373 C 23:21:52 23:25:50|STK-3312 o 23:24:23 23:29:45
STK-3321 o 23:24:48 00:20:21|STK-3373 C 23:26:53 23:27:13|STK-3373 C 23:27:50 23:29:07|STK-3312 C 23:29:16 23:32:15
STK-3373 C 23:29:50 23:30:19|STK-3373 C 23:30:50 23:31:23|STK-3373 C 23:31:48 23:32:17|STK-3312 C 23:32:50 23:33:12
STK-3373 C 23:32:50 23:33:04|STK-3312 C 23:33:49 23:34:12|STK-3373 C 23:33:49 23:34:01|STK-3312 C 23:34:48 23:36:09
STK-3373 C 23:34:49 23:35:03|STK-3373 C 23:35:50 23:36:01|STK-3312 C 23:36:50 23:37:06|STK-3373 C 23:37:06 23:37:20
STK-3373 C 23:37:55 23:38:07|STK-3373 C 23:38:48 23:38:59|STK-3373 C 23:39:50 23:40:04|STK-3373 C 23:40:49 23:41:02
STK-3373 C 23:41:50 23:42:04|STK-3373 C 23:42:48 23:43:00|STK-3373 C 23:43:48 23:44:03|STK-3373 C 23:44:49 23:45:00
STK-3373 C 23:45:48 23:46:01|STK-3373 C 23:46:48 23:47:01|STK-3373 C 23:47:47 23:47:59|STK-3373 C 23:48:47 23:48:59
STK-3373 C 23:49:48 23:49:59|STK-3373 C 23:50:46 23:50:56|STK-3373 C 23:51:47 23:52:00|STK-3373 C 23:52:47 23:52:58
STK-3373 C 23:53:48 23:54:00|STK-3373 C 23:54:49 23:54:59|STK-3373 C 23:55:47 23:56:01|STK-3373 C 23:56:48 23:56:59
STK-3373 C 23:57:48 23:58:02|STK-3373 C 23:58:47 23:59:00|STK-3373 C 23:59:48 00:00:00|STK-3373 C 00:00:49 00:01:01
STK-3373 C 00:12:33 00:12:51|STK-3373 C 00:13:42 00:13:55|STK-3373 C 00:14:56 00:15:09|STK-3373 C 00:15:39 00:15:49
STK-3373 C 00:16:35 00:16:48|STK-3373 C 00:17:35 00:17:46|STK-3321 C 00:18:22 00:19:15|STK-3373 C 00:18:56 00:19:09
STK-3312 o 00:19:21 00:22:31|STK-3373 C 00:19:43 00:19:53|STK-3373 C 00:20:36 00:20:47|STK-3321 C 00:21:34 00:21:52
STK-3373 C 00:21:48 00:21:59|STK-3312 C 00:22:23 00:25:09|STK-3321 C 00:22:35 00:22:47|STK-3373 C 00:22:47 00:22:57
STK-3321 C 00:23:36 00:24:31|STK-3373 C 00:23:36 00:24:50|STK-3321 C 00:25:35 00:25:51|STK-3373 C 00:25:36 00:25:48
STK-3321 C 00:26:36 00:27:03|STK-3373 C 00:27:03 00:27:16|STK-3312 C 00:27:34 00:27:57|STK-3321 C 00:27:44 00:28:30
STK-3373 C 00:27:57 00:28:07|STK-3373 C 00:28:37 00:28:49|STK-3321 C 00:29:35 00:29:44|STK-3321 C 00:30:33 00:30:43
STK-3321 C 00:31:27 00:31:36|STK-3321 C 00:32:25 00:32:36|STK-3321 C 00:33:23 00:33:34|STK-3321 C 00:34:23 00:34:39
STK-3321 C 00:35:24 00:36:01|STK-3321 C 00:36:24 00:37:24|STK-3321 C 00:38:23 00:39:21|STK-3321 o 00:39:43 00:39:55
STK-3373 o 00:40:31 00:40:37|STK-3312 o 00:40:46 00:40:54"""
ISSUES = ("STK-3373", "STK-3312", "STK-3321")
TRIPS = {"STK-3373": "23:31:48", "STK-3312": "23:36:50", "STK-3321": "00:26:36"}     # the 6th Conductor run in 60 min
OFF = "loop:\n  - {when: [], then: act, why: the rest wakes as its rule says}\n"


def n_of(hms: str) -> float:
    """Tonight's time of day as minutes on test_intake.py's clock (`mins`): 23:00Z is 0, and past midnight goes on."""
    h, m, s = map(int, hms.split(":"))
    at = NIGHT.replace(hour=h, minute=m, second=s) + (timedelta(days=1) if h < 12 else timedelta(0))
    return (at - NIGHT).total_seconds() / 60


def runs(only=ISSUES, until: str | None = None) -> list:
    """Tonight's runs on `only`, as the board's run events, up to `until`'s start."""
    out = []
    for i, line in enumerate(RUNS.replace("\n", "|").split("|")):
        issue, who, opened, closed = line.split()
        if issue in only and (until is None or n_of(opened) <= n_of(until)):
            agent = CONDUCTOR if who == "C" else AGENT
            out += [started(issue, f"r{i}", n_of(opened), agent), finished(issue, f"r{i}", n_of(closed), "ok", agent)]
    return out


class Loops(Wakes):
    """Wakes, whose wake also comes back as a comment by Mandately's board account a second later, as on Multica, and
    keeps the pass it was made in."""
    capabilities = Wakes.capabilities | frozenset({"runs"})

    def __init__(self, events) -> None:
        super().__init__(events)
        self.n, self.at = 0.0, []

    def wake(self, ref, agent, text):
        self.at.append((ref, self.n))
        self.held.append(ev("issue.comment", self.n + 1 / 60, ref, f"wake:{ref}@{self.n}", MAND, text=text))
        return super().wake(ref, agent, text)


@pytest.fixture
def unrecorded(monkeypatch):
    """Part 2's bug: the limit's acts are never recorded, so it acts on every pass, as tonight."""
    real = reactions._record
    monkeypatch.setattr(reactions, "_record", lambda f, event, rule, reason, x:
                        None if rule == "state.entered" else real(f, event, rule, reason, x))


def night(tmp_path, own: str | None = None, only=ISSUES):
    """The three issues held by Claude, moved to `in_progress` at 23:20 so the limit wakes from 23:21, as tonight."""
    pol = pol_with(tmp_path, rows=LOOPING)
    if own is not None:
        d = tmp_path / ".mandately-default"
        (d / "selection.yml").write_text(own)
        pol = policy.load(d)
        pol.reviewers = pol.release_reviewers = ("agent-review",)
    board = Loops([e for i, ref in enumerate(only) for e in (*held(ref, i), move(ref, 20, "in_progress", "todo"))])
    led, chat = SQLiteLedger(), Chat()
    passes(pol, led, board, chat, [0.5 + k for k in range(0, 20)], first=True)
    return pol, led, board, chat


def passes(pol, led, board, chat, at, first: bool = False) -> None:
    """One pass of the watch at each minute of `at`, and the notices after it."""
    for k, n in enumerate(at):
        board.n = n
        watch.run_once(pol, led, board, start=T0 - timedelta(minutes=5) if first and k == 0 else None, now=mins(n),
                       roles=REG, control_issue=CONTROL)
        notify.run([chat], notify.Settings(), pol, led, mins(n), on=True)


def trips_on(led, issue: str) -> list:
    return [t for t in led.transitions(f"board:{issue}") if t.rule == reactions.TRIPPED]


def test_tonights_loop_trips_at_the_sixth_conductor_run_within_an_hour_and_wakes_nobody_after(tmp_path, unrecorded):
    """One pass a minute from 23:20 to 00:45 on tonight's runs: each issue's breaker trips at its 6th Conductor run
    within 60 minutes, recorded once on its row; no wake is made there after it, though the Conductor's runs go on; the
    other agent's runs reset nothing; `mand health` names the three trips, and each is pushed once."""
    pol, led, board, chat = night(tmp_path)
    board.said(*runs())
    passes(pol, led, board, chat, [20.5 + k for k in range(0, 106)])
    for issue, hms in TRIPS.items():
        got = trips_on(led, issue)
        assert [reactions._trip(t)["at"] for t in got] == [mins(n_of(hms))], issue
        assert got[0].event == f"loop@{mins(n_of(hms)).isoformat()}#reactions.looping#agent-conductor#Conductor"
        last = mins(n_of(hms))                          # said as a person reads a time, STK-3867
        assert got[0].reason == (f"Conductor was started 6 times on {issue} within 60 minutes, the last at "
                                 f"{last:%H:%M} UTC on {last.day} {last:%B}: more than 5. reactions.looping wakes nobody more "
                                 "there until a person speaks on it or something else happens to it.")
        woke = [n for ref, n in board.at if ref == issue]
        assert woke and min(woke) < 22, issue                           # it woke every pass before
        assert all(n < n_of(hms) for n in woke), (issue, [n for n in woke if n > n_of(hms)])   # none after it
    found = {f.kind: f for f in health.check(pol, led, mins(106), mins(0))}
    assert found["loops"].data["trips"] == [
        {"issue": i, "agent": "Conductor", "row": "reactions.looping", "runs": 6, "window_min": 60,
         "since": mins(n_of(TRIPS[i])).isoformat()} for i in ("STK-3373", "STK-3312", "STK-3321")]
    pushed = [n for n in chat.got if n.kind == "run.loop"]
    assert sorted(n.ref for n in pushed) == sorted(ISSUES) and len({n.key for n in pushed}) == 3
    assert pushed[0].text.startswith("Conductor was started 6 times on STK-3373 within 60 minutes, so "
                                     "`reactions.looping` stopped waking it there at ")


def test_a_persons_comment_or_a_move_resets_it_and_the_conductors_own_runs_do_not(tmp_path, unrecorded):
    """STK-3373 trips at 23:31:48. The Conductor's runs and comments after it change nothing. Ann's comment at 23:50
    resets it: the next pass wakes again, the notice's mark goes, and only the runs after her comment count, so it trips
    again at the 6th of those. A move of STK-3312's state resets its trip too."""
    pol, led, board, chat = night(tmp_path, only=("STK-3373", "STK-3312"))
    board.said(*runs(("STK-3373", "STK-3312"), until="23:45:00"),
               ev("issue.comment", n_of("23:40:30"), "STK-3373", "c:conductor", CONDUCTOR, text="Looked at it again."))
    passes(pol, led, board, chat, [20.5 + k for k in range(0, 29)])                     # to 23:49:30
    assert [n for ref, n in board.at if ref == "STK-3373" and n > n_of("23:32:00")] == []
    assert len(trips_on(led, "STK-3373")) == 1 and len(trips_on(led, "STK-3312")) == 1
    assert {n.ref for n in chat.got if n.kind == "run.loop"} == {"STK-3373", "STK-3312"}

    board.said(ev("issue.comment", n_of("23:50:00"), "STK-3373", "c:ann", Actor(ANN, "Ann"), text="Stop, I look."),
               move("STK-3312", n_of("23:50:00"), "in_review", "in_progress", Actor(ANN, "Ann")),
               move("STK-3312", n_of("23:50:10"), "in_progress", "in_review", Actor(ANN, "Ann")))
    passes(pol, led, board, chat, [50.5, 51.5])
    # its new spell in `in_progress` began at the move back: the limit acts a minute on
    assert [(ref, n) for ref, n in board.at if n > 50] == [("STK-3373", 50.5), ("STK-3373", 51.5), ("STK-3312", 51.5)]
    assert reactions.trips(pol, led) == []
    assert not [k for k in led.marks(notify.MARK) if ":run.loop:" in k]                 # the notices' marks go with them

    board.said(*[e for k, hms in enumerate(("23:52:00", "23:53:00", "23:54:00", "23:55:00", "23:56:00", "23:57:00"))
                 for e in (started("STK-3373", f"n{k}", n_of(hms), CONDUCTOR),
                           finished("STK-3373", f"n{k}", n_of(hms) + 0.2, "ok", CONDUCTOR))])
    passes(pol, led, board, chat, [52.5 + k for k in range(0, 10)])
    assert [reactions._trip(t)["at"] for t in trips_on(led, "STK-3373")] == [mins(n_of("23:31:48")),
                                                                              mins(n_of("23:57:00"))]
    assert max(n for ref, n in board.at if ref == "STK-3373") == 56.5           # the pass that read the 6th trips it
    assert [n.ref for n in chat.got if n.kind == "run.loop"].count("STK-3373") == 2     # a new trip, a new notice


def test_five_runs_in_an_hour_trip_nothing(tmp_path, unrecorded):
    pol, led, board, chat = night(tmp_path, only=("STK-3373",))
    board.said(*runs(("STK-3373",), until="23:30:50"))                  # its first five Conductor runs
    passes(pol, led, board, chat, [20.5 + k for k in range(0, 40)])
    assert trips_on(led, "STK-3373") == [] and max(n for _, n in board.at) == 59.5
    assert not [n for n in chat.got if n.kind == "run.loop"]


def test_a_loop_table_of_its_last_row_alone_turns_the_breaker_off(tmp_path, unrecorded):
    pol, led, board, chat = night(tmp_path, own=OFF, only=("STK-3373",))
    assert pol.selection is None and pol.loop.rows == ({"when": [], "then": "act",
                                                        "why": "the rest wakes as its rule says"},)
    board.said(*runs(("STK-3373",)))
    passes(pol, led, board, chat, [20.5 + k for k in range(0, 45)])
    assert trips_on(led, "STK-3373") == [] and max(n for _, n in board.at) == 64.5


def test_stk_3335_a_trip_is_read_from_its_data_and_an_old_ledger_reads_it_alike(tmp_path, unrecorded):
    """The trip's record carries its time, row, agent and the agent's board name in its data: the breaker, the trips
    `mand health` names and the loops page read them with its id changed, and a ledger recorded before schema 4, whose
    data the step fills from the id, reads the same."""
    pol, led, board, chat = night(tmp_path, only=("STK-3373",))
    board.said(*runs(("STK-3373",), until="23:45:00"))
    passes(pol, led, board, chat, [20.5 + k for k in range(0, 15)])
    [t] = trips_on(led, "STK-3373")
    at = mins(n_of(TRIPS["STK-3373"]))
    assert t.data == {"at": at.isoformat(), "row": "reactions.looping", "agent": CONDUCTOR.id, "name": "Conductor"}
    item = led.get("board:STK-3373")
    stands = reactions.tripped(item, "reactions.looping", CONDUCTOR.id, pol, led)
    trips, records = reactions.trips(pol, led), loops_cli._records(pol, led)
    assert stands[0]["at"] == at and len(trips) == 1 and records["reactions.looping"][0]["mark"] == "skipped"
    old = aged(led, tmp_path / "old.db")
    led.db.execute("UPDATE transitions SET event = 'x:' || seq WHERE rule = ?", (reactions.TRIPPED,))
    led.db.commit()
    for lg in (led, old):
        assert reactions.tripped(item, "reactions.looping", CONDUCTOR.id, pol, lg) == stands
        assert reactions.trips(pol, lg) == trips and loops_cli._records(pol, lg) == records


def test_the_default_pack_gives_the_loop_table_to_a_team_without_one_and_a_mistake_names_its_key(tmp_path):
    """A team with no selection.yml gets the default pack's rows and numbers (a file of the control plane's tables
    alone gets them too: tests/own/test_reactions_own.py); `mand init` never copies the default pack's file
    (cli/init.py FROM_DEFAULT)."""
    from mandately.cli import init
    pol = pol_with(tmp_path)
    assert pol.loop.runs == 5 and pol.loop.window_min == 60 and [r["then"] for r in pol.loop.rows] == \
        ["stopped", "trip", "act"] and pol.selection is None
    assert "selection.yml" in init.FROM_DEFAULT
    d = tmp_path / ".mandately-default"
    for text, says in (
            ("loop:\n  - {when: [over_lin], then: trip, why: x}\n  - {when: [], then: act, why: y}\n",
             "selection.yml: loop[0].when: facts of loop: tripped, reset, over_line"),
            ("loop:\n  - {when: [over_line], then: wake, why: x}\n  - {when: [], then: act, why: y}\n",
             "selection.yml: loop[0].then: one of stopped, trip, act"),
            (f"{OFF}params:\n  loop: {{runs: 0, window_min: 60}}\n", "selection.yml: params.loop: `runs`")):
        (d / "selection.yml").write_text(text)
        with pytest.raises(policy.PolicyError) as e:
            policy.load(d)
        assert str(e.value).startswith(says), str(e.value)
