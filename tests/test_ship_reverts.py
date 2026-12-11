"""A train reread against main (STK-5251): a change reverted before it shipped leaves with its revert, as no deploy
carries either; a pinned train with a change main reverted after its pin, or whose deploy's inputs could not be read,
is asked for a `repin`, never `ship all`; a `repin` there pins main, and a train left with nothing that waits for a
`ship` ends `nothing_left`, its ask closed with why. STK-5190: the app train of 2026-12-07 asked for a `ship all` at
3d69c82 after #1938 had reverted #1780, and while its `mode` input could not be read. The watch reads each repository's
reverts back once (STK-5268): #1938 merged before GitHub's connection read its `Reverts <sha>` line, so no pass had read
it as a revert. No test touches the network."""
from __future__ import annotations

from mandately.core import engine, shipper, ship_reads, watch
from mandately.core.events import Event
from mandately.core.ledger import SQLiteLedger
from fake_http import Fake, GH, github_forge
from test_departure import merged
from test_integrator_shipper import ANN, DEV, M, N, Forge, at, pol, with_ship  # noqa: F401
from test_ship_train import Filing, Inputs, asks_on, depart, go, rules  # noqa: F401
from test_ship_waits import PIN

R = "5" * 40                                    # the revert's merge commit


def reverted(forge: Forge, minutes: float, n: int = 21) -> None:
    """Pull request 40, which names no issue, merged at `minutes` as R and reverts wx/api#`n`, as GitHub reads it."""
    forge.pr(40, minutes - 0.5, "e" * 40, issue=None)
    forge.landed(40, minutes, R, None)
    learned(forge, minutes, n)


def learned(forge: Forge, minutes: float, n: int = 21) -> None:
    forge.said.append(Event("git", "change.reverted", at(minutes), f"wx/api#{n}", DEV,
                            {"repo": "wx/api", "by": "wx/api#40", "by_sha": R}, id=f"g:40:reverts:{n}"))


def open_asks(led) -> list:
    return [r for r in led.rows(kind="ask", open_only=True) if r.closed is None]


def test_a_change_reverted_before_it_shipped_leaves_with_its_revert_and_a_pin_before_the_revert_keeps_it(rules):
    pol = rules(PIN)
    board, forge, led = Filing(), Forge(), SQLiteLedger()
    merged(forge, "WX-21", "WX-23")
    reverted(forge, 8)
    go(pol, led, board, forge, 9)
    assert [c.id for c in shipper.unshipped("wx/api", led, forge)] == ["git:wx/api#23"]
    assert [c.id for c in shipper.unshipped("wx/api", led, forge, N)] == ["git:wx/api#21", "git:wx/api#23"]
    assert [(c.id, by) for c, by in shipper._stale("wx/api", N, led, forge)] == [("git:wx/api#21", "wx/api#40")]
    assert shipper._stale("wx/api", R, led, forge) == []
    assert [r["key"] for r in shipper.waiting(pol, led, forge)] == ["WX-23"]


def test_a_revert_of_a_change_that_shipped_stays_to_ship(rules):
    pol = rules(PIN)
    board, forge, led = Filing(), Forge(), SQLiteLedger()
    merged(forge, "WX-21")
    forge.deployed(1, 6, M, began=5.5)
    reverted(forge, 8)
    go(pol, led, board, forge, 9)
    assert [c.id for c in shipper.unshipped("wx/api", led, forge)] == ["git:wx/api#40"]


def test_a_train_whose_change_main_reverted_after_its_pin_asks_for_a_repin_and_with_nothing_left_ends(rules):
    """The ask the departure posted offers `ship all` at M; #40 then reverts WX-21's change: the next pass closes that
    ask and asks for a `repin` in its place, with the list naming the revert; the `repin` pins main, where WX-21 left
    with its revert, and the train ends `nothing_left`, its issue closed with one line."""
    pol = rules(PIN)
    board, forge, led = Filing(), Forge(), SQLiteLedger()
    merged(forge, "WX-21")
    go(pol, led, board, forge, 6)
    depart(pol, led, board, forge, 7)
    [first] = open_asks(led)
    assert (first.refs[0], first.data["recommended"]) == ("board:WX-901", "ship all")
    reverted(forge, 8)
    go(pol, led, board, forge, 9)
    assert led.get(first.id).state == "moved"
    [ask] = open_asks(led)
    assert (ask.refs[0], ask.data["recommended"], ask.data["pin"]) == ("board:WX-901", "repin", {"wx/api": M})
    text = asks_on(board, "WX-901")[-1]
    assert text.startswith("ASK (ship): the wx/api train (WX-21): a `repin` before its `ship`.\nIts `ship` cannot "
                           "deploy the list above as it stands. The wx/api train (WX-901): wx/api#21 was reverted on "
                           "main by wx/api#40 after 1111111, so a `ship` deploys what main no longer carries. The train "
                           "waits on its pinned commit: `repin` makes main as it is now the pin")
    assert "`ship all`" not in text and "- `repin`: " in text and "(recommended)" in text.split("- `repin`")[1]
    assert "- Reverted on main after 1111111: WX-21 (wx/api#21), by wx/api#40." in board.filed["WX-901"]["description"]
    go(pol, led, board, forge, 10)              # the note is posted once
    assert sum(t.startswith("Reverted on main after 1111111: WX-21") for t in board.on("WX-901")) == 1
    [d] = ship_reads.departed(pol, led, [], forge)
    assert d["asks"] == [] and [w["word"] for w in d["words"]] == ["repin", "hold"] and d["on"] == "WX-901"
    board.say(11, "repin", ANN, ref="WX-901")
    go(pol, led, board, forge, 12)
    assert led.get(ask.id).closed is not None and open_asks(led) == []
    assert "Re-pinned the train's commit to 5555555 by ann" in board.on("WX-901")[-2]
    assert board.on("WX-901")[-1] == ("Nothing waits for a `ship` at its commit any more, so it asks nothing. This "
                                      "train starts nothing more.")
    assert board.closed == ["WX-901"] and forge.deploys == []


def test_after_the_repin_the_train_is_read_again_and_asks_for_a_ship_of_what_is_left(rules):
    pol = rules(PIN)
    board, forge, led = Filing(), Forge(), SQLiteLedger()
    merged(forge, "WX-21", "WX-23")
    go(pol, led, board, forge, 7)
    depart(pol, led, board, forge, 7.5)
    reverted(forge, 8)
    go(pol, led, board, forge, 9)
    board.say(10, "repin", ANN, ref="WX-901")
    go(pol, led, board, forge, 11)
    [ask] = open_asks(led)
    assert (ask.data["recommended"], ask.data["pin"], ask.data["named"]) == ("ship all", {"wx/api": R}, ["WX-23"])
    assert board.filed["WX-901"]["title"].endswith(": WX-23")
    assert "- Left the train: WX-21 (wx/api#21), reverted by wx/api#40 before either shipped" in \
        board.filed["WX-901"]["description"]
    board.say(12, "ship all", ANN, ref="WX-901")
    go(pol, led, board, forge, 13)
    assert forge.deploys == ["wx/api"]


def test_a_revert_learned_after_the_ask_takes_both_out_and_the_empty_train_ends_with_its_ask_closed(rules):
    pol = rules(PIN)
    board, forge, led = Filing(), Forge(), SQLiteLedger()
    merged(forge, "WX-21")
    forge.pr(40, 5.5, "e" * 40, issue=None)
    forge.landed(40, 6, R, None)                # the revert merged; GitHub's reading of it comes later
    go(pol, led, board, forge, 6.5)
    depart(pol, led, board, forge, 7)
    [ask] = open_asks(led)
    assert ask.data["named"] == ["WX-21", "wx/api#40"]
    learned(forge, 8)
    go(pol, led, board, forge, 9)
    assert (led.get(ask.id).state, open_asks(led)) == ("moved", [])
    line = ("WX-21 (wx/api#21) left the train, reverted by wx/api#40 before either shipped, and nothing else in it "
            "waits for a `ship`.")
    assert led.get(ask.id).data.get("waiting_since") and line in [t.reason for t in led.transitions(ask.id)]
    go(pol, led, board, forge, 10)
    assert board.on("WX-901")[-1] == f"{line} This train starts nothing more." and board.closed == ["WX-901"]


def test_work_that_only_rides_along_keeps_no_train_once_its_member_left(rules):
    pol = rules(PIN)
    board, forge, led = Filing(), Forge(), SQLiteLedger()
    merged(forge, "WX-21", "WX-22")             # WX-22 is class D: it ships alone, riding a deploy a word starts
    go(pol, led, board, forge, 7.5)
    depart(pol, led, board, forge, 7.6)
    reverted(forge, 8)
    go(pol, led, board, forge, 9)
    board.say(10, "repin", ANN, ref="WX-901")
    go(pol, led, board, forge, 11)
    go(pol, led, board, forge, 12)
    assert open_asks(led) == [] and "WX-901" in board.closed and forge.deploys == []


def test_a_ship_ask_whose_deploy_inputs_cannot_be_read_asks_for_a_repin_not_ship_all(rules):
    pol = rules(PIN)
    board, forge, led = Filing(), Inputs(fails=True), SQLiteLedger()
    merged(forge, "WX-21")
    go(pol, led, board, forge, 6)
    depart(pol, led, board, forge, 7)
    [ask] = open_asks(led)
    assert (ask.data["recommended"], ask.data["offers"]) == ("repin", ["repin", "hold"])
    [text] = asks_on(board, "WX-901")
    assert "`ship all`" not in text and ("the inputs its deploy would be sent at 1111111 could not be read (the input "
                                         "`services` of deploy.yml has no value: `ship_services.py` exited 1), so its "
                                         "deploy cannot start") in text
    assert "If no answer: the train waits on its pin; the next departure pins main and checks it then." in text
    got = depart(pol, led, board, forge, 8)    # the next departure pins main again: a new ask takes its place
    assert got.moved == ["WX-21"] and led.get(ask.id).state == "moved"
    assert "It asked for a `repin` of WX-21" in [t.reason for t in led.transitions(ask.id)][-1]


def test_a_readable_train_still_asks_for_ship_all(rules):
    pol = rules(PIN)
    board, forge, led = Filing(), Inputs(), SQLiteLedger()
    merged(forge, "WX-21")
    go(pol, led, board, forge, 6)
    depart(pol, led, board, forge, 7)
    go(pol, led, board, forge, 8)
    [ask] = open_asks(led)
    assert ask.data["recommended"] == "ship all" and ask.data["offers"] == ["ship all"]


def test_github_reads_a_revert_written_as_a_line_that_opens_reverts_and_a_sha():
    full = "f277a74a6555592c317fa060c79e5bc07a554fdf"
    fake = Fake({**GH, "/repos/wx/api/commits/f277a74a6": {"sha": full},
                 f"/repos/wx/api/commits/{full}/pulls": [{"number": 17, "merged_at": "2026-12-07T00:16:14Z",
                                                          "base": {"ref": "main"}, "created_at": "2026-11-30T20:00:47Z"}]})
    f = github_forge(repos=["wx/api"], token="ghp_x", transport=fake)
    body = ("Reverts f277a74a6 (#17, WX-12). Its Swift was the only native change since the binary.\n\n"
            "- The record's hash is the binary's again.")
    [e] = f._reverts("wx/api", "wx/api#18", R, at(9), DEV, [body], "2026-12-07T18:39:53Z")
    assert (e.kind, e.ref, e.data["by"], e.data["reverted_sha"]) == ("change.reverted", "wx/api#17", "wx/api#18", full)
    assert f._reverts("wx/api", "wx/api#18", R, at(9), DEV, ["It reverts nothing: deadbeefcafe is a sha."], "2026-12-07T18:39:53Z") == []


def test_a_change_merged_before_its_merge_time_was_kept_keeps_it_when_a_revert_moves_its_row(rules):
    """A land row from before STK-5251 holds no `merged_at`: its revert reopens and moves it, so the Shipper read it as
    merged at the revert, after any pin, and a pinned train left it out of its list while deploying it (#1780 on the
    ledger of 8 December 2026). The engine keeps its close as its merge before the revert moves it."""
    pol = rules(PIN)
    board, forge, led = Filing(), Forge(), SQLiteLedger()
    merged(forge, "WX-21")
    go(pol, led, board, forge, 6)
    row = led.get("git:wx/api#21")
    row.data.pop("merged_at")                   # as an older engine kept it
    led.put(row)
    reverted(forge, 8)
    go(pol, led, board, forge, 9)
    assert led.get("git:wx/api#21").data["merged_at"] == at(5).isoformat()
    assert [(c.id, by) for c, by in shipper._stale("wx/api", M, led, forge)] == [("git:wx/api#21", "wx/api#40")]


class Back(Forge):
    """The wx/api forge with `past_reverts` once `reads_back` is set, as the connection is after STK-5268 deploys: it
    gives GitHub's reading of each revert in `back` that landed before the time asked (`asked`, each call), or raises
    `fails`."""
    repos = ("wx/api",)

    def __init__(self) -> None:
        super().__init__()
        self.back: list[Event] = []
        self.asked: list[tuple] = []
        self.fails: Exception | None = None

    def reads_back(self) -> None:
        self.capabilities = Forge.capabilities | {"past_reverts"}

    def past_reverts(self, before, done=()):
        self.asked.append((before, tuple(done)))
        if self.fails is not None:
            raise self.fails
        return {} if "wx/api" in done else {"wx/api": [e for e in self.back if e.at < before]}


def missed(forge: Back, minutes: float, n: int = 21) -> None:
    """#40 reverts wx/api#`n` at `minutes`, written so that a pass reads its merge and not its revert (#1938
    before STK-5251): only the read-back gives the revert."""
    forge.pr(40, minutes - 0.5, "e" * 40, issue=None)
    forge.landed(40, minutes, R, None)
    forge.back.append(Event("git", "change.reverted", at(minutes), f"wx/api#{n}", DEV,
                            {"repo": "wx/api", "by": "wx/api#40", "by_sha": R}, id=f"g:40:reverts:{n}"))


def test_the_watch_reads_back_a_revert_it_missed_once_and_the_train_asks_for_a_repin(rules):
    """STK-5190 on the ledger of 8 December: #1780 merged and its train asked for a `ship all` at its pin; #1938
    reverted it, and the pass that read #1938's merge read no revert. Once the connection reads reverts back, the next
    pass records #1780 reverted by #1938, and the ask is read again: a `repin` in place of the `ship all`."""
    pol = rules(PIN)
    board, forge, led = Filing(), Back(), SQLiteLedger()
    merged(forge, "WX-21")
    go(pol, led, board, forge, 6)
    depart(pol, led, board, forge, 7)
    missed(forge, 7.5)
    go(pol, led, board, forge, 9)
    [first] = open_asks(led)
    assert first.data["recommended"] == "ship all" and not led.get("git:wx/api#21").data.get("reverted_by")
    forge.reads_back()
    got = go(pol, led, board, forge, 10)
    assert forge.asked == [(at(9) - watch.OVERLAP, ())] and got.unfiled == []
    row = led.get("git:wx/api#21")
    assert (row.data["reverted_by"], row.data["reverted_by_sha"], row.data["merged_at"]) == ("wx/api#40", R,
                                                                                            at(5).isoformat())
    assert led.get(first.id).state == "moved"
    [ask] = open_asks(led)
    assert (ask.data["recommended"], ask.data["pin"]) == ("repin", {"wx/api": M})
    assert led.marks(watch.REVERTS) == {f"{watch.REVERTS}wx/api": at(10).isoformat()}
    go(pol, led, board, forge, 11)              # read back once
    assert len(forge.asked) == 1
    kept = list(led.transitions("git:wx/api#21"))
    led.set_mark(f"{watch.REVERTS}wx/api", None)
    go(pol, led, board, forge, 12)              # again, safely: the pair is on the ledger, so nothing is recorded
    assert len(forge.asked) == 2 and list(led.transitions("git:wx/api#21")) == kept
    assert [a.id for a in open_asks(led)] == [ask.id]


def test_a_read_back_records_only_a_revert_of_a_change_the_ledger_holds_and_has_not_recorded_reverted(rules):
    pol = rules(PIN)
    board, forge, led = Filing(), Back(), SQLiteLedger()
    merged(forge, "WX-21", "WX-23")
    go(pol, led, board, forge, 6)
    reverted(forge, 7, n=23)                    # read when it merged
    go(pol, led, board, forge, 8)
    forge.back = [*forge.said[-1:],             # the same pair again
                  Event("git", "change.reverted", at(7), "wx/api#9", DEV, {"repo": "wx/api", "by": "wx/api#40"},
                        id="g:40:reverts:9")]   # a change the ledger never held
    missed(forge, 7.5)
    go(pol, led, board, forge, 9)               # #40's merge, read as a merge only
    forge.reads_back()
    found, (read, why) = watch._past_reverts(forge, at(9), led)
    assert [e.id for e in found] == ["g:40:reverts:21"] and (read, why) == (["wx/api"], None)
    go(pol, led, board, forge, 10)
    assert led.get("git:wx/api#9") is None and led.get("git:wx/api#21").data["reverted_by"] == "wx/api#40"


def test_a_first_pass_reads_no_reverts_back_and_a_failed_read_is_tried_again(rules):
    pol = rules(PIN)
    board, forge, led = Filing(), Back(), SQLiteLedger()
    forge.reads_back()
    merged(forge, "WX-21")
    go(pol, led, board, forge, 6)               # its ledger holds nothing from before its window
    assert forge.asked == [] and f"{watch.REVERTS}wx/api" in led.marks(watch.REVERTS)
    led.set_mark(f"{watch.REVERTS}wx/api", None)
    forge.fails = RuntimeError("HTTP 502")
    got = go(pol, led, board, forge, 7)
    assert got.unfiled == ["the reverts before the watch's window: HTTP 502. Read again on the next pass."]
    assert led.marks(watch.REVERTS) == {}
    forge.fails = None
    got = go(pol, led, board, forge, 8)
    assert len(forge.asked) == 2 and got.unfiled == [] and led.marks(watch.REVERTS)


def test_a_change_a_revert_reopened_before_its_merge_time_was_kept_gets_it_back_once(rules):
    """A revert that moved a land row before STK-5251 left it without `merged_at`, so the Shipper read it as merged at
    the revert. Once a ledger, the pass gives it back from the transition that merged it."""
    pol = rules(PIN)
    board, forge, led = Filing(), Forge(), SQLiteLedger()
    merged(forge, "WX-21")
    go(pol, led, board, forge, 6)
    reverted(forge, 8)
    go(pol, led, board, forge, 9)
    row = led.get("git:wx/api#21")
    assert row.closed is None and row.data.pop("merged_at") == at(5).isoformat()   # as an older engine left it
    led.put(row)
    assert shipper._merged_at(led.get("git:wx/api#21")) == at(8)
    assert engine.keep_merge_times(pol, led, at(10)) == []          # marked by the first pass already
    led.set_mark(engine.MERGE_TIMES, None)
    assert engine.keep_merge_times(pol, led, at(10)) == ["git:wx/api#21"]
    assert shipper._merged_at(led.get("git:wx/api#21")) == at(5)
    assert [(c.id, by) for c, by in shipper._stale("wx/api", M, led, forge)] == [("git:wx/api#21", "wx/api#40")]
    assert engine.keep_merge_times(pol, led, at(11)) == []
