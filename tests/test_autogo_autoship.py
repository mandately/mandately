"""Automatic go and automatic ship (STK-3001): `autogo off|D|D+C` and `autoship off|D|D+C` on the control issue say
which impact classes merge and ship as classes.yml says; every other class waits for a person's `go` or `ship`. The
control plane's words (its `tools/delegation.py`), with its coverage. Each word is one transition on the control issue,
a refused one changes nothing, and with no word said the files alone decide.

Through `watch.run_once` on test_integrator_shipper.py's board and forge: WX-21 is class C and WX-22 class D, each with
the consent `scope: wx/api:src/*`; WX-1 is the control issue. The Integrator merges a change once its check passes."""
from __future__ import annotations

import shutil
from datetime import timedelta
from pathlib import Path

import pytest

from conftest import aged

from mandately.core import control, engine, minter, policy, watch
from mandately.core.events import Event
from mandately.core.ledger import Row, SQLiteLedger
from fake_http import T0
from test_integrator_shipper import A, ANN, B, BEA, CY, N, PACKS, Board, Forge, at, merged_c

CONTROL = "WX-1"


@pytest.fixture
def pol(tmp_path: Path) -> policy.PolicySet:
    """test_integrator_shipper.py's rules, with consent standing for a go: a change inside its released issue's consent
    merges without one, so automatic go has something to narrow for class C."""
    d = tmp_path / ".mandately"
    shutil.copytree(PACKS / "default", d)
    (d / "people.yml").write_text("owner: [ann]\nroles:\n  release: [ann]\n  go: [ann, bea]\n  ship: [ann, cy]\n"
                                  "agents: [Integrator, claude]\naliases:\n  multica-agent:a-int: Integrator\n")
    (d / "classes.yml").write_text((d / "classes.yml").read_text() + "consent_stands_for_go: true\n")
    return policy.load(d)


class Steered(Board):
    """The board with WX-1, the control issue, and WX-21 and WX-22 released."""

    def __init__(self) -> None:
        super().__init__()
        self.said.insert(0, Event("board", "issue.created", T0, CONTROL, ANN, {"status": "todo", "title": "Control"},
                                  id="b:control"))
        self.say(0.5, "release", ref="WX-21")
        self.say(0.6, "release", ref="WX-22")

    def steer(self, minutes: float, text: str, by=ANN) -> None:
        self.say(minutes, text, by, ref=CONTROL)


def steered(pol, led, board, forge, minutes: float) -> watch.PassResult:
    return watch.run_once(pol, led, board, forge, start=T0 - timedelta(minutes=5),
                          now=at(minutes), control_issue=CONTROL)


def words(led) -> list[tuple[str, str, str]]:
    return [(t.rule, t.verdict, t.reason) for t in led.transitions(f"board:{CONTROL}")
            if t.rule.startswith("control.")]


# --- the words -------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("text,lever,n,level", [
    ("autogo D", "autogo", "D", "D"), ("autogo d+c", "autogo", "d+c", "D+C"),
    ("**Autogo** off", "autogo", "off", "off"), ("autoship D + C: the weekend", "autoship", "D + C", "D+C"),
    ("autoship OFF - quiet week", "autoship", "OFF", "off"),
    ("autogo", "autogo", None, None), ("autoship X", "autoship", "X", None),
])
def test_autogo_and_autoship_are_read_from_the_first_line(text, lever, n, level, pol):
    w = control.parse(text)
    assert (w.lever, w.said, w.n, control.level(w.n, pol)) == (lever, lever, n, level)


@pytest.mark.parametrize("text", ["autogoD", "autoship-off", "Auto go D", "automatic ship off"])
def test_a_run_together_or_other_word_is_no_lever_word(text):
    assert control.parse(text) is None


def test_the_new_words_are_no_command_anywhere():
    for word in ("autogo", "autoship"):
        assert word not in engine.commands.COMMANDS


# --- with no word said, nothing changes ------------------------------------------------------------------------------
def test_with_no_word_said_the_files_alone_decide(pol):
    board, forge, led = Steered(), Forge(), SQLiteLedger()
    forge.pr(22, 1, A)                                      # class D: merges alone
    forge.pr(21, 2, B, issue="WX-21")                       # class C, inside its released consent: no go needed
    r = steered(pol, led, board, forge, 10)
    assert len(forge.merged) == 1 and r.levers == []        # one merge in wx/api a pass (STK-3031)
    steered(pol, led, board, forge, 11)
    assert sorted(forge.merged) == [(21, B), (22, A)]
    lv = control.levers(CONTROL, led)
    assert (lv.autogo, lv.autoship, lv.go_covers("E", pol), lv.ship_covers("E", pol)) == (None, None, True, True)
    assert words(led) == []


# --- autogo ----------------------------------------------------------------------------------------------------------
def test_autogo_d_lets_d_merge_without_a_go_and_holds_c_inside_its_consent(pol):
    board, forge, led = Steered(), Forge(), SQLiteLedger()
    board.steer(1, "autogo D")
    forge.pr(22, 2, A)
    forge.pr(21, 3, B, issue="WX-21")
    r = steered(pol, led, board, forge, 10)
    assert forge.merged == [(22, A)] and (B, "pending") in forge.statuses
    assert r.levers == ["Automatic go: ann said `autogo D` on WX-1, so Mandately merges class D as classes.yml says "
                        "and every other class on a person's `go`, until `autogo` there."]
    assert words(led) == [("control.autogo", "proceed",
                           "Automatic go covers class D, which merges as classes.yml says. Every other class waits for "
                           "a person's `go`, even inside its consent. Before, classes.yml alone decided.")]

    board.say(11, "go", ref="WX-21")                        # a person's go lets it merge
    steered(pol, led, board, forge, 12)
    assert forge.merged == [(22, A), (21, B)]


def test_autogo_off_holds_every_class_and_autogo_alone_goes_back_to_the_files(pol):
    board, forge, led = Steered(), Forge(), SQLiteLedger()
    board.steer(1, "autogo off")
    forge.pr(22, 2, A)
    steered(pol, led, board, forge, 10)
    assert forge.merged == [] and forge.statuses == [(A, "pending")]
    board.steer(11, "autogo")
    steered(pol, led, board, forge, 12)
    assert forge.merged == [(22, A)]
    assert [(rule, verdict) for rule, verdict, _ in words(led)] == [("control.autogo", "proceed")] * 2
    assert words(led)[1][2] == ("Automatic go goes back to classes.yml: each class merges as its row says. Before, "
                                "`autogo off` stood.")
    assert control.levers(CONTROL, led).autogo is None


def test_the_merge_verdict_names_the_lever_and_waits_for_a_persons_go(pol):
    board, forge, led = Steered(), Forge(), SQLiteLedger()
    board.steer(1, "autogo off")
    steered(pol, led, board, forge, 5)
    v = engine.decide(Event("git", "pr.merged", at(6), "wx/api#22", ANN,
                            {"repo": "wx/api", "paths": ["src/x.py"], "issue": "WX-22"}), pol, led)
    assert (v.verdict, v.rule, v.needs) == ("ask", "control.autogo", "go")
    assert v.reason == "Class D changes wait for a person's `go`: ann said `autogo off` on WX-1."


def test_autogo_d_plus_c_covers_c_only_on_its_passed_box_check(pol, monkeypatch):
    board, forge, led = Steered(), Forge(), SQLiteLedger()
    board.steer(1, "autogo D+C")
    steered(pol, led, board, forge, 5)
    change = Event("git", "pr.merged", at(6), "wx/api#21", ANN,
                   {"repo": "wx/api", "paths": ["src/x.py"], "issue": "WX-21", "head_sha": A})
    want = minter.Want("wx/api#21", "wx/api", A, "WX-21", "bash verify.sh", None, "", 60)
    for box, verdict in ((None, "ask"), ((want, None), "ask"), ((want, False), "ask"), ((want, True), "proceed"),
                         ((minter.Want("wx/api#21", "wx/api", A, "WX-21", None, "shots", "", 60), True), "ask")):
        monkeypatch.setattr(minter, "verdict_of", lambda change, ledger, policy=None, box=box: box)
        v = engine.decide(change, pol, led)
        assert v.verdict == verdict, box
    assert v.reason == ("Class C changes wait for a person's `go`: ann said `autogo D+C` on WX-1. Class C goes on "
                        "without one once the box check its issue asks for with `verify` passes at its head.")
    e = Event("git", "pr.merged", at(6), "wx/api#9", ANN, {"repo": "wx/api", "paths": ["src/x.py"]})
    assert engine.decide(e, pol, led).verdict == "ask"      # no issue: the default class C, no box check


def test_stk_5021_autogo_reads_the_box_check_at_the_paths_the_merge_check_kept_not_the_events(pol, monkeypatch):
    """Conductor's review of STK-5021 (1c): autogo read the event's paths, before main's copies were taken out, and no
    file count, so a copy of main could keep a part the Minter left out, miss the check's pass and ask for a `go`. It
    reads the change as the merge check kept it at that head (core.minter `as_read`); at a head it has not read, the
    event's paths."""
    board, forge, led = Steered(), Forge(), SQLiteLedger()
    board.steer(1, "autogo D+C")
    steered(pol, led, board, forge, 5)
    row = led.get("git:wx/api#21") or Row(id="git:wx/api#21", kind="land", state="open", opened=at(5), updated=at(5),
                                          data={"repo": "wx/api", "issue": "WX-21"})
    assert minter.keep_seen(row, {"sha": A, "paths": ["src/x.py"], "files": [{}] * 3, "listed": 4})
    led.put(row)
    read: list[dict] = []
    want = minter.Want("wx/api#21", "wx/api", A, "WX-21", "bash verify.sh", None, "", 60)
    monkeypatch.setattr(minter, "verdict_of", lambda change, ledger, policy=None: read.append(change) or
                        (want, change["paths"] == ["src/x.py"]))
    data = {"repo": "wx/api", "paths": ["src/x.py", "src/copy.py"], "issue": "WX-21", "head_sha": A}
    assert engine.decide(Event("git", "pr.merged", at(6), "wx/api#21", ANN, data), pol, led).verdict == "proceed"
    assert (read[-1]["paths"], read[-1]["listed"]) == (["src/x.py"], 4)
    assert engine.decide(Event("git", "pr.merged", at(6), "wx/api#21", ANN, {**data, "head_sha": B}), pol,
                         led).verdict == "ask"
    assert read[-1]["paths"] == ["src/x.py", "src/copy.py"] and "listed" not in read[-1]


def test_class_e_and_any_other_class_wait_for_a_go_under_every_level(pol):
    lv = control.Levers(CONTROL)
    for level in pol.levels:
        lv.autogo = lv.autoship = (level, None)
        assert not any(lv.go_covers(k, pol, accepted=True) or lv.ship_covers(k, pol) for k in ("A", "B", "E", "X"))
    assert lv.go_covers("D", pol) and not lv.go_covers("C", pol) and lv.go_covers("C", pol, accepted=True) and \
        lv.ship_covers("C", pol)


def test_a_person_landing_from_their_own_session_needs_no_go_under_autogo_off(tmp_path):
    d = tmp_path / ".mandately"
    shutil.copytree(PACKS / "default", d)
    (d / "people.yml").write_text("owner: [ann]\nroles:\n  release: [ann]\n  go: [ann]\n  session: [ann]\n")
    pol = policy.load(d)
    board, forge, led = Steered(), Forge(), SQLiteLedger()
    board.steer(1, "autogo off")
    steered(pol, led, board, forge, 5)
    push = Event("git", "push.main", at(6), "wx/api@" + N, ANN, {"repo": "wx/api", "paths": ["src/x.py"],
                                                                "pushed_by": "ann"})
    assert engine.decide(push, pol, led).verdict == "proceed"


# --- autoship --------------------------------------------------------------------------------------------------------
def test_autoship_off_holds_the_next_deploy_for_a_ship_on_each_request(pol):
    board, forge, led = Steered(), Forge(), SQLiteLedger()
    board.steer(0.8, "autoship off")
    merged_c(forge)                                         # WX-21, class C, merged at 5 as M
    forge.pr(22, 2, B)
    forge.landed(22, 6, N, "WX-22")                         # WX-22, class D: ships alone without the word
    board.say(7, "ship", ANN, ref="WX-21")                  # carries WX-22 too, which now needs its own
    r = steered(pol, led, board, forge, 10)
    assert forge.deploys == [] and r.shipped == 0
    (ask,) = [text for ref, text, _ in board.comments if ref == "WX-21" and text.startswith("ASK (")]
    assert ask.startswith("ASK (ship): The deploy of wx/api waits for a `ship`: 1 request.\n"
                          "It carries WX-22, which has no `ship` since its changes merged. A deploy that carries class "
                          "D work waits for a `ship` from a person who holds `ship`, given after its changes merged, "
                          "while ann's `autoship off` stands on WX-1. (control.autoship)")
    assert r.levers == ["Automatic ship: ann said `autoship off` on WX-1, so Mandately ships every request on a "
                        "person's `ship`, until `autoship` there."]

    board.say(11, "ship WX-22", CY, ref="WX-21")            # the holder's word naming it
    steered(pol, led, board, forge, 12)
    assert forge.deploys == ["wx/api"]


def test_autoship_d_ships_d_as_today_and_says_c_still_waits_for_its_ship(pol):
    board, forge, led = Steered(), Forge(), SQLiteLedger()
    board.steer(0.8, "autoship D+C")
    board.steer(0.9, "autoship D")
    merged_c(forge)
    forge.pr(22, 2, B)
    forge.landed(22, 6, N, "WX-22")
    board.say(7, "ship", ANN, ref="WX-21")
    steered(pol, led, board, forge, 10)
    assert forge.deploys == ["wx/api"]
    assert words(led) == [
        ("control.autoship", "proceed", "Automatic ship covers classes D and C, which ship as classes.yml says. Every "
                                        "other class waits for a person's `ship`. Class C still waits for a `ship`, as "
                                        "classes.yml says. Before, classes.yml alone decided."),
        ("control.autoship", "proceed", "Automatic ship covers class D, which ships as classes.yml says. Every other "
                                        "class waits for a person's `ship`. Before, `autoship D+C` stood."),
    ]


# --- who may say them ------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("text,by,reason", [
    ("autogo X", ANN, "`X` is no level of `autogo`, so nothing changed. Say `autogo off`, `autogo D` or `autogo D+C`."),
    ("autoship D-C", ANN, "`D-C` is no level of `autoship`, so nothing changed. Say `autoship off`, `autoship D` or "
                          "`autoship D+C`."),
    ("autogo off", BEA, "bea said `autogo` without holding `release`, so it changes nothing."),
    ("autoship off", CY, "cy said `autoship` without holding `release`, so it changes nothing."),
])
def test_a_refused_word_is_one_transition_and_changes_nothing(pol, text, by, reason):
    board, forge, led = Steered(), Forge(), SQLiteLedger()
    board.steer(1, text, by)
    forge.pr(22, 2, A)
    r = steered(pol, led, board, forge, 10)
    steered(pol, led, board, forge, 11)                     # recorded once across passes
    assert words(led) == [(f"control.{text.split()[0]}", "refuse", reason)]
    assert forge.merged == [(22, A)] and r.levers == []
    lv = control.levers(CONTROL, led)
    assert (lv.autogo, lv.autoship) == (None, None)


def test_a_refused_word_leaves_the_level_that_stood(pol):
    board, forge, led = Steered(), Forge(), SQLiteLedger()
    board.steer(1, "autogo off")
    board.steer(2, "autogo D", BEA)
    board.steer(3, "autogo maybe")
    forge.pr(22, 4, A)
    steered(pol, led, board, forge, 10)
    assert control.levers(CONTROL, led).autogo[0] == "off" and forge.merged == []
    assert [v for _, v, _ in words(led)] == ["proceed", "refuse", "refuse"]


def test_the_levers_table_reads_an_old_ledger_as_one_recorded_at_schema_4(pol, tmp_path):
    """STK-3335: core.replay `levers` after each record on the control issue, on the ledger as recorded (values in
    data) and on the same ledger made old and migrated (values filled from the event ids): the same, record by
    record."""
    from mandately.core import replay
    board, forge, led = Steered(), Forge(), SQLiteLedger(tmp_path / "new.db")
    for n, text in enumerate(("autogo D+C", "autoship off", "capacity builder 2", "split 60/40", "autorelease D/E",
                              "pause until 18:00", "resume", "autogo", "capacity builder", "split"), start=1):
        board.steer(n, text)
    steered(pol, led, board, forge, 12)
    new = list(replay._levers(pol, led))
    assert len(new) >= 10 and {d["holds"]["autoship"] for d in new} == {None, "off"}
    assert list(replay._levers(pol, aged(led, tmp_path / "old.db"))) == new


def test_the_level_is_read_from_the_data_never_the_reason_or_the_event_id(pol, tmp_path):
    board, forge, led = Steered(), Forge(), SQLiteLedger()
    board.steer(1, "autogo D+C")
    board.steer(2, "autoship off")
    steered(pol, led, board, forge, 5)
    old = aged(led, tmp_path / "old.db")            # recorded before schema 4: the step fills each level from its id
    assert (control.levers(CONTROL, old).autogo[0], control.levers(CONTROL, old).autoship[0]) == ("D+C", "off")
    led.db.execute("UPDATE transitions SET reason = 'Automatic go is off.', event = 'said:' || seq")
    led.db.commit()
    lv = control.levers(CONTROL, led)
    assert (lv.autogo[0], lv.autoship[0]) == ("D+C", "off")
