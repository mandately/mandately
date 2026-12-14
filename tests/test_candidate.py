"""The release-candidate box (STK-3459): with a `candidate` row in ship.yml, the commit a deploy is about to ship is
checked on a test box first. A person's `ship` stands while the Minter checks it, and the deploy follows the pass; a
FAIL, or no verdict within the row's `wait_min`, stops the place and asks the holders of `ship`. The box runs the
carried requests' own `fixture`, `verify` and `shots`, then the row's own `verify`. A pass carries over while the deploy
carries the same changes, and the daily departure asks for the check ahead of the word.

The control plane's rule is the spec: tools/boxminter.py:282 candidates (one box at main once the request's builds
merged, the requests' combined checks, the app suite last) and tools/shipper.py:1408 app_suite_gate ("your word stands
and the dispatch follows its pass"). End to end through `watch.run_once`, with test_integrator_shipper's board and
forge and the Minter's cloud in memory."""
from __future__ import annotations

import json
from datetime import timedelta

import pytest

from fake_cloud import FakeCloud
from mandately.core import boxes, minter, policy, shipper, watch
from mandately.core.events import Event
from mandately.core.ledger import SQLiteLedger
from mandately.core.ledger import Row, Transition
from test_integrator_shipper import (ANN, APP_AFTER_WEB, M, N, P, T0, Board, Forge, HubForge, at,  # noqa: F401
                                     both_paths, dispatched, hub, merged_c, pol, run, trains, with_ship)
from test_minter import TREE, tar

ROW = "candidate:\n  - {wait_min: 120}\n"
UNIT = "candidate:wx/api"


class BoxForge(Forge):
    """The stand-in forge, giving each commit's files for a box."""
    capabilities = Forge.capabilities | {"tree"}

    def tree(self, repo, sha):
        return tar(TREE)


class World:
    def __init__(self, tmp_path, pol_, **meta) -> None:
        self.pol, self.board, self.forge, self.led = pol_, Board(), BoxForge(), SQLiteLedger()
        self.cloud = FakeCloud(tmp_path / "cloud")
        self.cfg = boxes.Settings(idle_hours=0.5)
        self.asks(1, **meta)

    def asks(self, minutes: float, ref: str = "WX-21", **meta) -> None:
        self.board.said.append(Event("board", "issue.edited", at(minutes), ref, ANN,
                                     {"action": "metadata_updated", "metadata": meta}, id=f"m:{ref}:{minutes}"))

    def run(self, minutes: float) -> watch.PassResult:
        res = watch.run_once(self.pol, self.led, self.board, self.forge, start=T0 - timedelta(minutes=5),
                             now=at(minutes), cloud=self.cloud, box_settings=self.cfg)
        self.cloud.settle()
        return res

    def passes(self, start: float, n: int = 4) -> None:
        for k in range(n):
            self.run(start + k)

    def spot(self) -> dict:
        return trains(self.led)[0].data["repos"]["wx/api"]

    def posted(self, ref: str = "WX-21") -> list[str]:
        return [t for r, t, _ in self.board.comments if r == ref]


@pytest.fixture
def shipping(with_ship, tmp_path):  # noqa: F811
    def make(text: str = ROW, **meta) -> World:
        w = World(tmp_path, with_ship(text), **meta)
        merged_c(w.forge)                                   # WX-21's change, merged at minute 5 as commit M
        w.board.say(6, "ship")
        return w
    return make


def test_a_ship_waits_for_its_release_candidates_pass_and_the_deploy_follows_it(shipping):
    w = shipping(verify="./check.sh")
    w.run(10)
    [train] = trains(w.led)
    assert w.forge.deploys == [] and train.state == "riding"
    assert w.spot()["why"] == (f"The deploy of wx/api waits for the box check of its release candidate at {M[:7]}. The "
                               "word stands, and the deploy starts on its pass.")
    held = json.loads(w.led.marks(minter.CANDIDATE)[UNIT])
    assert (held["sha"], held["verify"], held["parts"], held["issue"]) == (M, None, [["WX-21", "./check.sh", 1500]],
                                                                         "WX-21")
    assert minter.candidate_want(UNIT, held).command == "./check.sh"
    w.passes(11)
    [verdict] = [t for t in w.posted() if t.startswith("Verified on box:")]
    assert verdict.startswith(f"Verified on box: pass (exit 0) for wx/api@{M[:12]}")
    assert "The release candidate of wx/api: the commit its deploy ships, checked before the deploy starts." in verdict
    assert w.forge.deploys == ["wx/api"]
    assert w.spot()["checks"][0]["check"] == "candidate: box check" and w.spot()["checks"][0]["result"] == "passed"
    assert f"passed on a test box at {M[:7]}, after" in w.spot()["checks"][0]["detail"]
    rules = [t.rule for t in w.led.transitions(trains(w.led)[0].id)]
    assert rules.count("shipper.candidate") == 1 and "shipper.dispatched" in rules        # the wait is said once
    assert UNIT not in w.led.marks(minter.CANDIDATE)
    [box] = [r for r in w.led.rows(kind="box")]
    assert box.refs == [f"git:{UNIT}", "board:WX-21"]
    assert list(w.led.transitions(box.id))[0].reason == (
        f"The deploy of wx/api waits for a box check of its release candidate, wx/api@{M[:12]}: verify.")
    w.run(20)                                               # the deploy started: its box goes like any box, idle
    assert len(w.cloud.up()) == 1
    w.run(50)
    assert w.cloud.up() == [] and "unused for" in list(w.led.transitions(box.id))[-1].reason


def test_a_release_candidate_that_fails_stops_the_deploy_and_asks_the_holders(shipping):
    w = shipping(verify="echo broke; exit 3")
    w.passes(10, 5)
    assert w.forge.deploys == [] and trains(w.led)[0].state == "failed"
    assert w.spot()["why"] == (f"The deploy of wx/api did not start: its release candidate at {M[:7]} failed its box "
                               "check. The verdict is on WX-21.")
    assert w.spot()["checks"] == [{"check": "candidate: box check", "result": "failed",
                                   "detail": f"the release candidate failed on a test box at {M[:7]}"}]
    [ask] = [t for t in w.posted() if t.startswith("ASK (ship):")]
    assert "give `recheck` a new value" in ask and "Reply: `ship WX-21`" in ask
    w.passes(20, 3)
    assert len([t for t in w.posted() if t.startswith("ASK (ship):")]) == 1 and w.forge.deploys == []
    w.asks(30, verify="echo broke; exit 3", recheck="2")    # a new `recheck` and a new word: checked again
    w.board.say(31, "ship")
    w.passes(32, 5)
    assert len([t for t in w.posted() if t.startswith("Verified on box: FAIL")]) == 2


def test_the_box_runs_each_carried_requests_fixture_and_checks_then_the_rows_own_last(shipping):
    w = shipping("candidate:\n  - {verify: 'bash suite.sh', timeout: 3000, wait_min: 120}\n", fixture="seed", verify="check 21",
                 shots="/ @ 390", recheck="r1", verify_timeout="2000")
    w.forge.pr(23, 2, "c" * 40, issue="WX-22")
    w.forge.landed(23, 5.5, N, "WX-22")
    w.asks(1.5, ref="WX-22", verify="check 22", shots="/login; / @ 390")
    w.run(10)
    carried = shipper.unshipped("wx/api", w.led, w.forge)
    want, row = shipper.candidate("wx/api", "wx/api", None, N, carried, "WX-21", w.forge, w.pol, w.led)
    assert want.command == "( ( seed ) && check 21 ) && ( check 22 ) && ( bash suite.sh )"
    assert want.names == ["WX-21", "WX-22", minter.ROW_PART]
    assert (want.shots, want.recheck, want.timeout, want.sha, want.candidate) == ("/ @ 390; /login", "r1", 6500, N, True)
    assert row["verify"] == "bash suite.sh"


def test_stk_5737_an_entry_written_two_ways_is_framed_once(shipping):
    """The requests' `shots` merge by their pages (core.boxes `pages`), not by an entry's text: `/a @ 390` and
    `/a@390` frame one page, and an entry whose pages an earlier one frames already is left out, in either request.
    An entry that adds a width is kept, in the order the entries first come."""
    w = shipping(ROW, verify="check 21", shots="/ @ 390; /a@390; /a @ 390")
    w.forge.pr(23, 2, "c" * 40, issue="WX-22")
    w.forge.landed(23, 5.5, N, "WX-22")
    w.asks(1.5, ref="WX-22", verify="check 22", shots="/a @ 390; /login; / @ 390,768")
    w.run(10)
    carried = shipper.unshipped("wx/api", w.led, w.forge)
    want, _ = shipper.candidate("wx/api", "wx/api", None, N, carried, "WX-21", w.forge, w.pol, w.led)
    assert want.shots == "/ @ 390; /a@390; /login; / @ 390,768"


def _carries(w, *asked: tuple[str, str]) -> None:
    """More requests the deploy carries, each (its `verify`, its `verify_timeout`), merged after WX-21 as WX-22 on."""
    for k, (verify, seconds) in enumerate(asked):
        n, ref = 22 + k, f"WX-{22 + k}"
        w.forge.pr(n, 2, f"{k + 4}" * 40, issue=ref)
        w.forge.landed(n, 5.5 + k / 10, N, ref)
        w.asks(1.5 + k / 10, ref=ref, verify=verify, verify_timeout=seconds)


def _want(w) -> minter.Want:
    want, _ = shipper.candidate("wx/api", "wx/api", None, N, shipper.unshipped("wx/api", w.led, w.forge), "WX-21",
                                w.forge, w.pol, w.led)
    return want


# Each row carries WX-21's own `verify`/`verify_timeout`, zero or more other issues' metadata added by `w.asks`
# (`verify_with` names them so their check runs though their own request was not carried), and what the candidate's
# `want` comes out as: its names, its one combined command, and its seconds. `want_names` is None where the old test
# did not check it.
CANDIDATE_PARTS = (
    ("a candidate of one request gets that request's seconds", dict(verify="check 21", verify_timeout="2400"),
     (), None, "check 21", 2400),
    # a request carried alone that names another issue's check runs that part too, after its own, once
    ("a part named by verify_with runs even when its issue is not carried, and once",
     dict(verify="check 21", verify_with="WX-30, wx-30"),
     ((0.5, dict(ref="WX-30", verify="check 30", verify_timeout="600")),),
     ["WX-21", "WX-30"], "( check 21 ) && ( check 30 )", 2100),
    # STK-4590 (STK-3374, STK-3195, STK-3401 here as WX-30 to WX-32): parts with an equal command run once, timed by
    # the largest of their seconds; an equal verify after another fixture (WX-33) stays a part of its own.
    ("a candidate's parts with an equal command run once within the largest of their seconds (STK-4590)",
     dict(verify="check 21", verify_with="WX-30, WX-31, WX-32, WX-33"),
     ((0.5, dict(ref="WX-30", verify="bash pictures.sh", verify_timeout="2400")),
      (0.6, dict(ref="WX-31", verify="bash pictures.sh", verify_timeout="3000")),
      (0.7, dict(ref="WX-32", verify="bash pictures.sh")),
      (0.8, dict(ref="WX-33", fixture="seed", verify="bash pictures.sh", verify_timeout="600"))),
     ["WX-21", "WX-30 (also WX-31, WX-32)", "WX-33"],
     "( check 21 ) && ( bash pictures.sh ) && ( ( seed ) && bash pictures.sh )",
     minter.VERIFY_TIMEOUT + 3000 + 600),
)


@pytest.mark.parametrize("name, kw, asks, want_names, want_command, want_timeout",
                         CANDIDATE_PARTS, ids=[row[0] for row in CANDIDATE_PARTS])
def test_a_candidates_parts_are_named_once_each_and_timed_by_what_they_add(shipping, name, kw, asks, want_names,
                                                                           want_command, want_timeout):
    w = shipping(**kw)
    for minutes, ask_kw in asks:
        w.asks(minutes, **ask_kw)
    w.run(10)
    want = _want(w)
    if want_names is not None:
        assert want.names == want_names
    assert want.command == want_command
    assert want.timeout == want_timeout


def test_stk_4094s_candidate_runs_each_part_once_by_name_and_is_timed_by_their_sum_stk_4124(shipping):
    """STK-4094's train on 2026-11-23: STK-3064 (WX-21 here), and STK-4028 and STK-4051 (WX-22, WX-23), which pasted
    STK-3064's tests into their own `verify`, so the candidate ran them three times. Each now names it in `verify_with`:
    STK-3064's part runs once, and the check may run the sum of the three parts' seconds, under the ceiling."""
    w = shipping(verify="pytest renderer/tests", verify_timeout="3600")
    _carries(w, ("pytest api/tests/test_x.py", "1800"), ("( cd api && pytest a ); ( cd api && pytest b )", "2400"))
    w.asks(2, ref="WX-22", verify="pytest api/tests/test_x.py", verify_timeout="1800", verify_with="WX-21")
    w.asks(2.1, ref="WX-23", verify="( cd api && pytest a ); ( cd api && pytest b )", verify_timeout="2400",
           verify_with="WX-21")
    w.run(10)
    want = _want(w)
    assert want.names == ["WX-21", "WX-22", "WX-23"] and want.verify is None
    assert want.command == ("( pytest renderer/tests ) && ( pytest api/tests/test_x.py ) && "
                            "( ( cd api && pytest a ); ( cd api && pytest b ) )")
    assert want.command.count("pytest renderer/tests") == 1
    assert want.timeout == 3600 + 1800 + 2400 <= minter.MAX_CANDIDATE_TIMEOUT


def test_a_candidates_key_is_the_key_its_chain_of_the_same_commands_had(shipping):
    """Parts read as one chain for the key, so a candidate asked for before STK-4124 keeps its verdict."""
    w = shipping("candidate:\n  - {verify: 'bash suite.sh', wait_min: 120}\n", verify="check 21")
    _carries(w, ("check 22", "1500"))
    w.run(10)
    want = _want(w)
    old = minter.Want(want.ref, want.repo, want.sha, want.issue, "( check 21 ) && ( check 22 ) && ( bash suite.sh )",
                      want.shots, want.recheck, want.timeout, candidate=True)
    assert want.key == old.key and want.command == old.command


# Each row carries other requests through `_carries` (merged after WX-21, each as its own `verify`/`verify_timeout`),
# runs the candidate, and checks what of its names/command/timeout the old test checked (None where it did not).
CANDIDATE_SUMS = (
    # STK-4098: train STK-4094's chain was cut at 3,600 s, the largest part's, while its parts added up to more
    ("STK-4098 a candidate's seconds are the sum of its requests' checks, since they run one after another",
     None, dict(verify="check 21", verify_timeout="3600"), (("check 22", "3600"), ("check 23", "1500")),
     None, "( check 21 ) && ( check 22 ) && ( check 23 )", 8700),
    ("a candidate's seconds stop at the ceiling",
     "candidate:\n  - {verify: 'bash suite.sh', timeout: 3600, wait_min: 120}\n",
     dict(verify="check 21", verify_timeout="3600"), (("check 22", "3600"), ("check 23", "3600")),
     None, None, minter.MAX_CANDIDATE_TIMEOUT),
    # a verify that pasted another request's command runs whole, as its own part: only naming it runs it once
    ("an old pasted verify still runs as one part", None, dict(verify="check 21"),
     (("check 21 && check 22", "1500"),), ["WX-21", "WX-22"], "( check 21 ) && ( check 21 && check 22 )", None),
)


@pytest.mark.parametrize("name, row_text, kw, carries, want_names, want_command, want_timeout",
                         CANDIDATE_SUMS, ids=[row[0] for row in CANDIDATE_SUMS])
def test_a_candidates_seconds_sum_the_requests_it_carries(shipping, name, row_text, kw, carries, want_names,
                                                          want_command, want_timeout):
    w = shipping(row_text, **kw) if row_text else shipping(**kw)
    _carries(w, *carries)
    w.run(10)
    want = _want(w)
    if want_names is not None:
        assert want.names == want_names
    if want_command is not None:
        assert want.command == want_command
    if want_timeout is not None:
        assert want.timeout == want_timeout
    assert minter.MAX_CANDIDATE_TIMEOUT == 3 * minter.MAX_VERIFY_TIMEOUT


def test_a_single_issues_check_is_still_cut_at_one_checks_limit(shipping):
    w = shipping(verify="check 21", verify_timeout="9000")
    w.run(10)
    assert minter.asks_of({"verify": "check 21", "verify_timeout": "9000"})[4] == minter.MAX_VERIFY_TIMEOUT == 3600
    assert _want(w).timeout == 3600


def test_a_longer_chain_extends_the_wait_for_its_verdict_by_what_it_may_run_past_one_check(shipping):
    """The row's `wait_min` was sized for one check of up to 3,600 s: a chain of 7,200 s waits 60 minutes more."""
    w = shipping("candidate:\n  - {verify: 'bash suite.sh', timeout: 3600, wait_min: 120}\n", verify="check 21",
                 verify_timeout="3600")
    w.cloud.writes = False                                  # no box can start: no verdict comes
    w.run(10)
    w.run(140)
    w.run(189)
    assert trains(w.led)[0].state == "riding" and w.forge.deploys == []
    w.run(191)
    assert trains(w.led)[0].state == "stopped" and w.forge.deploys == []
    assert w.spot()["why"] == (f"The deploy of wx/api did not start: its release candidate at {M[:7]} had no box "
                               "verdict, after 180 minutes.")


def test_a_deploy_with_nothing_to_check_starts_as_it_did(shipping):
    w = shipping()                                          # the row asks for the requests' checks, and WX-21 has none
    w.run(10)
    assert w.forge.deploys == ["wx/api"] and w.led.marks(minter.CANDIDATE) == {} and w.cloud.up() == []
    assert "checks" not in w.spot()


def test_a_pass_carries_over_while_the_deploy_carries_the_same_changes(shipping):
    w = shipping(ROW + "never_deploys:\n  match: ['^docs/']\n", verify="./check.sh")
    w.passes(10)
    assert w.forge.deploys == ["wx/api"]
    carried = shipper.unshipped("wx/api", w.led, w.forge)
    first, _ = shipper.candidate("wx/api", "wx/api", None, M, carried, "WX-21", w.forge, w.pol, w.led)
    docs = [*carried, _docs_change(w, carried[0])]
    later, _ = shipper.candidate("wx/api", "wx/api", None, N, docs, "WX-21", w.forge, w.pol, w.led)
    assert first.own == later.own and first.key != later.key                 # the same changes, at another commit
    assert minter._clean(later, first.sha, first.key, first.own, w.cfg)      # so the Minter carries the pass over
    code = [*carried, _docs_change(w, carried[0], path="src/b.py")]
    moved, _ = shipper.candidate("wx/api", "wx/api", None, N, code, "WX-21", w.forge, w.pol, w.led)
    assert moved.own != first.own                                            # a code change joined: checked again


def _docs_change(w, like, path: str = "docs/a.md"):
    data = {**like.data, "merged_sha": N, "paths": [path], "issue": "WX-22"}
    return Row("git:wx/api#99", "land", like.state, like.opened, like.updated, data=data)


def test_a_candidate_with_no_verdict_in_time_stops_the_place_and_asks_once(shipping):
    w = shipping(verify="./check.sh")
    w.cloud.writes = False                                  # no box can start: no verdict comes
    w.run(10)
    w.run(100)
    assert w.forge.deploys == [] and trains(w.led)[0].state == "riding"
    w.run(131)
    w.run(140)
    assert trains(w.led)[0].state == "stopped" and w.forge.deploys == []
    assert w.spot()["why"] == (f"The deploy of wx/api did not start: its release candidate at {M[:7]} had no box "
                               "verdict, after 120 minutes.")
    assert len([t for t in w.posted() if t.startswith("ASK (ship):")]) == 1
    assert w.led.marks(minter.CANDIDATE) == {}


def test_the_departure_asks_for_the_check_ahead_of_the_word(with_ship, tmp_path):  # noqa: F811
    w = World(tmp_path, with_ship(ROW), verify="./check.sh")
    merged_c(w.forge)
    w.run(10)
    posts: list = []
    got = shipper.depart("WX-1", w.forge, w.pol, w.led, at(11), lambda ref, text, who, ask=None: (posts.append(ref)
                                                                                                  or "c-1", None))
    assert got.asked and json.loads(w.led.marks(minter.CANDIDATE)[UNIT])["issue"] == "WX-1"
    w.passes(12)
    assert [r for r, t, _ in w.board.comments if t.startswith("Verified on box: pass")] == ["WX-1"]
    w.board.say(20, "ship")                                 # the word finds the pass: the deploy starts at once
    w.run(21)
    assert w.forge.deploys == ["wx/api"] and len(w.cloud.made) == 1


@pytest.mark.parametrize("text, message", [
    ("candidate: {verify: x}\n", "`candidate` is a list of rows"),
    ("candidate:\n  - {suite: x}\n", r"candidate\[0\] takes `repo`, `deploy`, `when`, `requests`, `verify`, "
                                     "`timeout`, `wait_min`, `wake` and `stall_min`"),
    ("candidate:\n  - {requests: false, wait_min: 60}\n", r"candidate\[0\] checks nothing"),
    ("candidate:\n  - {verify: suite}\n", r"candidate\[0\].wait_min is a number of minutes above 0: how long"),
    ("candidate:\n  - {timeout: 0}\n", r"candidate\[0\].timeout is a whole number of seconds"),
    ("candidate:\n  - {wait_min: 0}\n", r"candidate\[0\].wait_min is a number of minutes above 0"),
    ("candidate:\n  - {deploy: 3}\n", r"candidate\[0\].deploy names one deploy workflow"),
])
def test_a_candidate_row_is_checked_and_a_mistake_names_its_key(with_ship, text, message):  # noqa: F811
    with pytest.raises(policy.PolicyError, match="ship.yml: " + message):
        with_ship(text)


def test_a_row_for_one_deploy_workflow_leaves_the_others_unchecked(with_ship):  # noqa: F811
    p = with_ship("candidate:\n  - {deploy: app.yml, verify: suite, wait_min: 60}\n")
    assert p.ship["candidate"] == [{"when": ["deploy_app.yml"], "requests": True, "verify": "suite",
                                    "timeout": None, "wait_min": 60}]
    led = SQLiteLedger()
    assert shipper.candidate("wx/api", "wx/api (web.yml)", "web.yml", M, [], "WX-21", None, p, led) is None


def verdict(led, name: str, passed: bool, minutes: float) -> None:
    """The Minter's verdict for the candidate the mark `name` asks for, as its pass records it."""
    want = minter.candidate_want(name, json.loads(led.marks(minter.CANDIDATE)[name]))
    row = Row(f"box:{name}/1", "box", "up", at(minutes), at(minutes), refs=[f"git:{name}", f"board:{want.issue}"],
              data={"issue": want.issue})
    led.put(row)
    led.record(Transition(row.id, at(minutes), "up", "mandately", "bot", event=f"box:{want.key}#verdict",
                          verdict="record", rule="minter.verdict",
                          reason=f"Verified on box: {'pass (exit 0)' if passed else 'FAIL (exit 1)'} for {want.at}"))


def test_each_deploy_workflow_is_judged_by_its_own_candidate_and_one_that_starts_after_another_waits_for_both(
        with_ship):  # noqa: F811
    """The app's deploy runs its own suite and the web's the requests' checks, each on a box of its own, asked for at
    the word. The app, which starts after the web, is checked while the web deploys, and starts only on both: its own
    pass, and the web shipped (the control plane's split_checks, tools/boxminter.py:430: a red app suite never held the
    web train)."""
    p = with_ship("candidate:\n  - {deploy: app.yml, verify: 'bash suite.sh', wait_min: 120}\n"
                  "  - {deploy: web.yml, wait_min: 120}\n")
    fake, gh = hub(flows=APP_AFTER_WEB)
    board, forge, led = Board(), HubForge(gh), SQLiteLedger()
    board.said.append(Event("board", "issue.edited", at(1), "WX-21", ANN,
                            {"action": "metadata_updated", "metadata": {"verify": "check 21"}}, id="m:1"))
    both_paths(forge)
    board.say(6, "ship")
    run(p, led, board, forge, 10)
    app, web = "candidate:wx/api (app.yml)", "candidate:wx/api (web.yml)"
    marks = {k: json.loads(v) for k, v in led.marks(minter.CANDIDATE).items()}
    assert minter.candidate_want(app, marks[app]).command == "( check 21 ) && ( bash suite.sh )"
    assert minter.candidate_want(web, marks[web]).command == "check 21"
    assert dispatched(fake) == []
    [train] = trains(led)
    assert train.data["repos"]["wx/api (app.yml)"]["why"] == "Starts after web.yml has shipped, at its commit."
    verdict(led, web, True, 20)
    run(p, led, board, forge, 21)
    assert [w for w, _ in dispatched(fake)] == ["web.yml"]              # the web goes; the app's suite still runs
    forge.came_back(1, 24, M, "production", began=22)                   # the web shipped before the app's box is done
    run(p, led, board, forge, 25)
    assert [w for w, _ in dispatched(fake)] == ["web.yml"]
    assert "waits for the box check of its release candidate" in trains(led)[0].data["repos"]["wx/api (app.yml)"]["why"]
    verdict(led, app, True, 30)
    run(p, led, board, forge, 31)
    assert [w for w, _ in dispatched(fake)] == ["web.yml", "app.yml"]
    checks = trains(led)[0].data["repos"]["wx/api (app.yml)"]["checks"]
    assert [c["detail"] for c in checks if c["check"] == "candidate: box check"] == [
        f"the release candidate passed on a test box at {M[:7]}, after 21 minutes"]      # whole minutes


def test_a_deploy_after_another_starts_at_that_ones_commit_though_its_own_candidate_passes_late(with_ship):  # noqa: F811
    """The train of 13 November 2026 in small: the web shipped M, main moved on, and the app's candidate passed after
    that. The app starts at M, the commit the web shipped, not at main's head."""
    from test_integrator_shipper import C, G
    p = with_ship("candidate:\n  - {deploy: app.yml, verify: 'bash suite.sh', wait_min: 120}\n")
    fake, gh = hub(flows=APP_AFTER_WEB)
    board, forge, led = Board(), HubForge(gh), SQLiteLedger()
    both_paths(forge)
    board.say(6, "ship")
    run(p, led, board, forge, 10)
    assert [w for w, _ in dispatched(fake)] == ["web.yml"]
    forge.came_back(1, 14, M, "production", began=11)
    forge.pr(26, 14, C, issue="WX-22")
    forge.landed(26, 15, G, "WX-22", paths=("src/y.py",))               # main moves on, by a web change
    fake.routes["/repos/wx/api/git/ref/heads/main"] = {"object": {"sha": G}}
    run(p, led, board, forge, 16)
    verdict(led, "candidate:wx/api (app.yml)", True, 20)
    run(p, led, board, forge, 21)
    assert [w for w, _ in dispatched(fake)] == ["web.yml", "app.yml"]
    assert dispatched(fake)[1][1]["inputs"]["sha"] == M


def test_a_red_suite_holds_only_its_own_deploy(with_ship):  # noqa: F811
    p = with_ship("candidate:\n  - {deploy: app.yml, verify: 'bash suite.sh', wait_min: 120}\n")
    fake, gh = hub(flows=APP_AFTER_WEB)
    board, forge, led = Board(), HubForge(gh), SQLiteLedger()
    both_paths(forge)
    board.say(6, "ship")
    run(p, led, board, forge, 10)
    assert [w for w, _ in dispatched(fake)] == ["web.yml"]              # no row for the web: it starts as it did
    verdict(led, "candidate:wx/api (app.yml)", False, 20)
    forge.came_back(1, 21, M, "production", began=11)
    run(p, led, board, forge, 22)
    run(p, led, board, forge, 23)
    places = trains(led)[0].data["repos"]
    assert places["wx/api (app.yml)"]["state"] == "failed" and places["wx/api (web.yml)"]["state"] == "shipped"
    assert [w for w, _ in dispatched(fake)] == ["web.yml"]


def test_a_re_run_row_for_candidates_runs_a_candidates_failed_check_again(shipping):
    """A release candidate whose check failed on the suite's specs runs again once before a FAIL (the control plane's
    tools/boxminter.py:2767, STK-970: one flaky spec cost a train a whole re-check)."""
    w = shipping(verify="test -f ../ran || { touch ../ran; echo '=== failed: e2e/j20.spec.ts:8'; exit 1; }")
    w.cfg, _ = boxes.settings({"idle_hours": 0.5, "reruns": [{"name": "a failed spec", "only": "candidate",
                                                              "match": "^=== failed: (?P<specs>.+)$"}]})
    w.passes(10, 7)
    assert [t[:26] for t in w.posted() if t.startswith(("Verified", "No box verdict"))] == [
        "No box verdict yet for wx/", "Verified on box: pass (exi"]
    assert w.forge.deploys == ["wx/api"]


# --- what an independent read of the change found: each a sequence that went wrong before its fix -------------------
def test_a_deploy_that_starts_after_another_is_checked_at_the_commit_it_starts_at(with_ship):  # noqa: F811
    """The app passed at M and waits for the web; an app change merges as G while the web's check still runs, the web
    passes at G and ships G. The app then starts at G only once its own candidate passed there."""
    from test_integrator_shipper import C, G
    p = with_ship("candidate:\n  - {deploy: app.yml, verify: 'bash suite.sh', wait_min: 120}\n"
                  "  - {deploy: web.yml, verify: 'bash web.sh', wait_min: 120}\n")
    fake, gh = hub(flows=APP_AFTER_WEB)
    board, forge, led = Board(), HubForge(gh), SQLiteLedger()
    both_paths(forge)
    board.say(6, "ship")
    run(p, led, board, forge, 10)
    app, web = "candidate:wx/api (app.yml)", "candidate:wx/api (web.yml)"
    verdict(led, app, True, 11)                                         # the app's suite passed at M
    run(p, led, board, forge, 12)
    forge.pr(26, 12, C, issue="WX-22")
    forge.landed(26, 13, G, "WX-22", paths=("app/y.tsx",))              # an app change that ships alone merges
    fake.routes["/repos/wx/api/git/ref/heads/main"] = {"object": {"sha": G}}
    run(p, led, board, forge, 15)
    assert json.loads(led.marks(minter.CANDIDATE)[web])["sha"] == G     # the web is checked at the new head
    verdict(led, web, True, 16)
    run(p, led, board, forge, 17)
    assert [w for w, _ in dispatched(fake)] == ["web.yml"]
    forge.came_back(1, 19, G, "production", began=18)                   # the web shipped G
    run(p, led, board, forge, 20)
    assert [w for w, _ in dispatched(fake)] == ["web.yml"]              # the app does not start at G unchecked
    assert json.loads(led.marks(minter.CANDIDATE)[app])["sha"] == G
    verdict(led, app, True, 21)
    run(p, led, board, forge, 22)
    assert [w for w, _ in dispatched(fake)] == ["web.yml", "app.yml"]
    assert dispatched(fake)[1][1]["inputs"]["sha"] == G


def test_a_word_waiting_for_its_candidate_whose_changes_another_deploy_ships_stops_and_asks_for_no_box(shipping):
    w = shipping(verify="sleep 300")
    w.cloud.writes = False
    w.run(10)
    w.forge.deployed(1, 15, M, began=14)                                # a deploy by hand ships M
    w.run(16)
    w.run(17)
    [train] = trains(w.led)
    assert train.state == "stopped" and "Another deploy shipped wx/api's changes" in w.spot()["why"]
    assert w.led.marks(minter.CANDIDATE) == {} and w.led.marks("ship:") == {}


def test_a_failed_candidates_mark_goes_so_a_later_ready_brings_no_box_for_it(shipping):
    w = shipping(verify="exit 3")
    w.passes(10, 5)
    assert w.led.marks(minter.CANDIDATE) == {} and len(w.cloud.up()) == 1   # judged: the box stays for a look
    w.run(60)
    assert w.cloud.up() == []
    w.board.say(70, "ready")
    w.passes(71, 3)
    assert len(w.cloud.made) == 1


def test_a_new_recheck_runs_a_failed_candidate_again_though_its_requests_ask_no_check(with_ship, tmp_path):  # noqa: F811
    w = World(tmp_path, with_ship("candidate:\n  - {verify: 'exit 3', wait_min: 120}\n"))
    merged_c(w.forge)
    w.board.say(6, "ship")
    w.passes(10, 5)
    assert len([t for t in w.posted() if t.startswith("Verified on box: FAIL")]) == 1
    w.asks(30, recheck="2")                                             # what the ask says to do
    w.board.say(31, "ship")
    w.passes(32, 5)
    assert len([t for t in w.posted() if t.startswith("Verified on box: FAIL")]) == 2


def test_a_candidate_the_minter_gave_up_on_stops_the_place_without_waiting_out_the_time(shipping):
    w = shipping(verify="./check.sh")
    w.cloud.behaviour["compose_exit"] = 1
    for n in (10, 11, 12, 23, 24, 35, 36, 37, 38):                      # three tries to ready the box, all failed
        w.run(n)
    assert trains(w.led)[0].state == "stopped"
    assert w.spot()["why"] == (f"The deploy of wx/api did not start: its release candidate at {M[:7]} had no box "
                               "verdict, its box could not be readied.")
    assert len([t for t in w.posted() if t.startswith("ASK (ship):")]) == 1 and w.led.marks(minter.CANDIDATE) == {}
