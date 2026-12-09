"""A change's clocks and work whose change merged (STK-3356 part 2), through `watch.run_once` on the boards and forges
in memory that test_integrator_shipper.py, test_review_check.py and test_landing.py use. The merge check names why it
passes or waits (core.gate `Check.why`); the watch keeps it on the change's row with since when (`data.judged`), and a
`change.waits` row wakes someone on the change's issue once it stood there `after_min`, once per head and reason. A land
closed unmerged wakes once (`state.entered` on a `land` row). Merged work keeps what holds its close by name
(`data.held`), and a limit reads it (`held`, `ask_held`). A state's time limit's ask may name its own replies
(`ask_replies`), which the watch acts on. No test touches the network."""
from __future__ import annotations

from datetime import timedelta

import pytest

from conftest import format_4

from mandately.core import health, policy, reactions, review, timeouts
from mandately.core.events import Actor, Event
from mandately.core.ledger import SQLiteLedger
from fake_http import T0
from test_afterlift import CONDUCTOR, Wakes
from test_integrator_shipper import A, B, F, Board as Forum, Forge, at
from test_intake import ANN as OWNER
from test_reactions import move, said
from test_state_limits import ADMITTED, BUILT, a_pass, asked, handed_in, held, limited, wake_text

ANN = Actor("ann", "Ann", "person")

READY = "  ready: {on: change.waits, why: [passed], after_min: 40, wake: Conductor}\n"
REVIEW = "  review: {on: change.waits, why: [review], after_min: 30, max: 3, wake: Reviewer, unless: [run_going]}\n"
CLOSED = "  closed: {on: state.entered, kinds: [land], states: [closed], wake: Conductor, within_h: 24}\n"


def rows(pol_dir, text: str) -> policy.PolicySet:
    f = pol_dir / "lifecycle.yml"
    f.write_text(format_4(f.read_text().replace("\nreactions:\n", "\nreactions:\n" + text, 1)))
    return policy.load(pol_dir)


@pytest.fixture
def forum(tmp_path):
    """test_integrator_shipper.py's rules (WX-22 is class D: its change merges alone), with the rows above."""
    d = tmp_path / ".mandately"
    from test_integrator_shipper import PACKS
    import shutil
    shutil.copytree(PACKS / "default", d)
    (d / "people.yml").write_text("owner: [ann]\nroles:\n  release: [ann]\n  go: [ann, bea]\n  ship: [ann, cy]\n"
                                  "agents: [Integrator, claude, Conductor]\naliases:\n  multica-agent:a-int: Integrator\n")
    return rows(d, READY + CLOSED)


class Board(Forum):
    def people(self):
        return [*super().people(), CONDUCTOR]


def run(pol, led, board, forge, minutes: float):
    from mandately.core import watch
    return watch.run_once(pol, led, board, forge, start=T0 - timedelta(minutes=5), now=at(minutes))


def woken(board) -> list[tuple[str, str]]:
    return [(ref, who) for ref, who, _ in board.woken]


# --- A. a change's clock --------------------------------------------------------------------------------------------
def test_stk_1562_a_passed_change_the_forge_gives_no_reason_for_wakes_the_conductor_once_per_head(forum):
    """The operating team's change #1562 on 2026-11-14: its merge check passed at 12:58Z, a required check the rules
    never receive held it, nothing tried again, and a person brought it up to date at 15:18Z. The control plane stalled
    to its Conductor 40 minutes after every part passed (policy/lifecycle.yml:624). Here Mandately merges nothing
    (`merges` off), so no forge reason is kept: `passed` stands, and its row reads it, without asking anyone to merge."""
    board, forge, led = Board(), Forge(merges=None), SQLiteLedger()
    forge.pr(22, 1, A)
    run(forum, led, board, forge, 10)                       # passed at 10: since then
    assert led.get("git:wx/api#22").data["judged"] == {"sha": A, "conclusion": "success", "why": "passed",
                                                       "since": at(10).isoformat(), "box": {"asked": False}}
    for n in (20, 49):
        run(forum, led, board, forge, n)
    assert board.woken == []
    run(forum, led, board, forge, 50)
    run(forum, led, board, forge, 51)
    assert woken(board) == [("WX-22", CONDUCTOR.id)]
    assert board.woken[0][2] == (
        "wx/api#22 passed its merge check at `aaaaaaa` 40 minutes ago and has not merged, and the forge gave no reason "
        "Mandately reads (lifecycle.yml reactions.ready). The Integrator recorded nothing on it since. Say on WX-22 "
        "what holds it.")
    assert led.get("git:wx/api#22").data["judged"]["since"] == at(10).isoformat()     # an unchanged check keeps it
    forge.push(22, 60, B)                                   # a new head starts anew
    run(forum, led, board, forge, 61)
    run(forum, led, board, forge, 100)
    assert len(board.woken) == 1
    run(forum, led, board, forge, 101)
    assert woken(board) == [("WX-22", CONDUCTOR.id)] * 2 and "`bbbbbbb`" in board.woken[1][2]


# --- A2. why a passed change has not merged, from the forge (STK-3700) ------------------------------------------------
class RuleForge(Forge):
    """A forge whose merge a rule of the base branch refuses, in GitHub's words for one."""

    def merge(self, repo, number, sha):
        from mandately.adapters.base import Refused
        raise Refused("fake-git", f"{repo}#{number}", "At least 1 approving review is required by reviewers with "
                      "write access.", rule=True)


class Lands(Board):
    """The board with the Lander, the Integrator and the Conductor on it, where WX-22 is an item of request WX-20."""

    def __init__(self):
        super().__init__()
        self.said.insert(0, Event("board", "issue.created", T0, "WX-20", ANN,
                                  {"status": "todo", "title": "WX-20", "labels": ["impact-d"]}, id="b:WX-20"))
        self.said = [Event(e.source, e.kind, e.at, e.ref, e.actor, {**e.data, "parent": "WX-20"}, id=e.id)
                     if e.ref == "WX-22" else e for e in self.said]

    def people(self):
        from test_integrator_shipper import LANDER
        return [*super().people(), LANDER]


@pytest.fixture
def lands(tmp_path):
    """The default pack's `change.waits` rows, with the Lander as the role that builds, and a team's `ready` row of
    2026-11-18 (a passed change wakes the Conductor after 40 minutes) beside them: no forge reason reaches it."""
    d = tmp_path / ".mandately"
    from test_integrator_shipper import PACKS
    import shutil
    shutil.copytree(PACKS / "default", d)
    f = d / "lifecycle.yml"
    f.write_text(f.read_text().replace("then: wake Builder,", "then: wake Lander,"))
    (d / "people.yml").write_text("owner: [ann]\nroles:\n  release: [ann]\n  go: [ann, bea]\n  ship: [ann, cy]\n"
                                  "agents: [Integrator, claude, Conductor, Lander]\naliases:\n"
                                  "  multica-agent:a-int: Integrator\n  multica-agent:a-land: Lander\n")
    return rows(d, READY)


def go(pol, led, board, forge, minutes: float):
    from mandately.core import watch
    from test_integrator_shipper import with_lander
    return watch.run_once(pol, led, board, forge, start=T0 - timedelta(minutes=5), now=at(minutes),
                          roles=with_lander())


def kept(led) -> dict:
    return led.get("git:wx/api#22").data["judged"].get("waits") or {}


@pytest.mark.parametrize("state, why, said, first, later", [
    ("pending", "pending", "ci: queued", [], []),
    ("red", "red", "ci: failure", ["Lander"], ["Lander"]),
    ("behind", "behind", "brought up to date: its new commit needs its own merge check", [], []),
    ("conflict", "conflict", "a recovery job for Lander; changed on both sides: src/x.py", ["Lander"], ["Lander"]),
    ("refused", "refused", "Pull Request is not mergeable", ["Integrator"], ["Integrator"]),
    ("rule", "rule", "At least 1 approving review is required by reviewers with write access.", ["Integrator"],
     ["Integrator"]),
    ("held", "held", "ann said `hold` on WX-22 or an issue above it", [], []),
])
def test_a_passed_change_keeps_the_forges_reason_and_wakes_only_the_role_that_can_act_on_it(lands, state, why, said,
                                                                                               first, later):
    """mandately#332, #333, #331 and #328 on 2026-11-15 (STK-3638): each passed its merge check, did not merge, and
    woke the Conductor 40 minutes on, who could neither merge nor read the forge. Now the Integrator keeps the forge's
    reason on the land row (`data.judged.waits`), and a `change.waits` row on that reason wakes the role that acts on
    it: the Lander for a red check or a conflict, the Integrator for a branch rule or a refusal, nobody for a check
    still running, a change brought up to date or a held one. The Conductor is woken on none of them."""
    from test_integrator_shipper import LANDER
    board, forge, led = Lands(), (RuleForge if state == "rule" else Forge)(), SQLiteLedger()
    forge.pr(22, 1, A)
    if state == "pending":
        forge.red[A] = ["ci: queued"]
    if state == "red":
        forge.red[A] = ["ci: failure"]
    if state == "behind":
        forge.refuse[A] = "Head branch is not up to date with the base branch"
        forge.behind.add(A)
    if state == "conflict":
        forge.refuse[A] = "Pull Request is not mergeable"
        forge.conflict[A] = ["src/x.py"]
    if state == "refused":
        forge.refuse[A] = "Pull Request is not mergeable"
    if state == "held":
        go(lands, led, board, forge, 0)
        board.say(0.5, "hold", ANN, ref="WX-20")            # its request is held, as STK-3600's was at 23:35Z
    go(lands, led, board, forge, 10)
    names = {INTEGRATOR_ID: "Integrator", LANDER.id: "Lander", CONDUCTOR.id: "Conductor"}
    assert kept(led) == {"why": why, "detail": said, "since": at(10).isoformat()}
    assert [names[who] for _, who, _ in board.woken] == first
    if state == "behind":                                   # the forge's update is a new head, which merges
        assert forge.updates == [(22, A)]
        forge.push(22, 10.5, B)
    for n in (11, 50, 69):
        go(lands, led, board, forge, n)
        if state == "behind" and n == 11:                   # it merged at B: GitHub reports it on the next pass
            assert forge.merged == [(22, B)]
            forge.landed(22, 11.5, F, "WX-22")
    assert [names[who] for _, who, _ in board.woken] == first
    go(lands, led, board, forge, 70)                        # an hour on: the row's own wake
    go(lands, led, board, forge, 71)
    assert [names[who] for _, who, _ in board.woken] == first + later
    if later:
        assert board.woken[-1][2].startswith(f"wx/api#22 passed its merge check at `aaaaaaa` and has not merged: ")
        assert f"for 60 minutes ({said.rstrip('.')}) (lifecycle.yml reactions." in board.woken[-1][2]
    for n in (99, 100, 101, 200):
        go(lands, led, board, forge, n)
    assert CONDUCTOR.id not in [who for _, who, _ in board.woken] and len(board.woken) == len(first + later)
    notes = [(ref, text, mention) for ref, text, mention in board.comments if "has not merged" in text]
    if state == "pending":                                  # one note at 90 minutes, mentioning nobody
        assert notes == [("WX-22", "wx/api#22 passed its merge check at `aaaaaaa` and has not merged: a required "
                          "check has not finished for 90 minutes (ci: queued) (lifecycle.yml reactions.pending). "
                          "Nobody is woken: Mandately merges it once the check is green. A check that stays queued "
                          "points at the runners.", ())]
        (t,) = [t for t in led.transitions("git:wx/api#22") if t.rule == "change.waits"]
        assert t.reason.startswith("Posted a note on WX-22, mentioning nobody: wx/api#22 passed")
    else:
        assert notes == []
    assert forge.merged == ([(22, B)] if state == "behind" else [])
    assert state != "behind" or led.get("git:wx/api#22").closed is not None


INTEGRATOR_ID = "multica-agent:a-int"


def test_a_passed_change_that_merges_keeps_no_reason_and_wakes_nobody(lands):
    board, forge, led = Lands(), Forge(), SQLiteLedger()
    forge.pr(22, 1, A)
    go(lands, led, board, forge, 10)
    assert forge.merged == [(22, A)] and kept(led) == {} and board.woken == []


def test_a_held_change_merges_after_the_release_lifts_the_hold(lands):
    """A `hold` on the request stops its tree (STK-3600, 2026-11-16 00:00Z): its passed change merges nothing and wakes
    nobody, and a `release` there lets it merge on the next pass."""
    board, forge, led = Lands(), Forge(), SQLiteLedger()
    forge.pr(22, 1, A)
    go(lands, led, board, forge, 0)
    board.say(0.5, "hold", ANN, ref="WX-20")
    go(lands, led, board, forge, 10)
    assert forge.merged == [] and kept(led)["why"] == "held"
    board.say(20, "release", ANN, ref="WX-20")
    go(lands, led, board, forge, 21)
    assert forge.merged == [(22, A)] and board.woken == []


def test_a_new_reason_at_the_same_head_starts_its_clock_anew_and_the_same_one_keeps_it(lands):
    board, forge, led = Lands(), Forge(), SQLiteLedger()
    forge.pr(22, 1, A)
    forge.red[A] = ["ci: queued"]
    go(lands, led, board, forge, 10)
    forge.red[A] = ["ci: in_progress"]                      # the same reason, in the forge's new words
    go(lands, led, board, forge, 20)
    assert kept(led) == {"why": "pending", "detail": "ci: in_progress", "since": at(10).isoformat()}
    forge.red[A] = ["ci: failure"]
    go(lands, led, board, forge, 30)
    assert kept(led)["why"] == "red" and kept(led)["since"] == at(30).isoformat()


def test_a_persons_own_change_keeps_own_with_the_forges_words_and_wakes_nobody(lands):
    """A person's own change is theirs (core.integrator `person_of`): the forge's reason is kept in its words, under
    `own`, which no row of the default pack reads."""
    from test_integrator_shipper import BEA
    board, forge, led = Lands(), Forge(), SQLiteLedger()
    forge.pr(22, 1, A)
    forge.open[22]["author"] = BEA
    forge.red[A] = ["ci: queued"]
    go(lands, led, board, forge, 10)
    go(lands, led, board, forge, 120)
    assert kept(led) == {"why": "own", "detail": "pending: ci: queued", "since": at(10).isoformat()}
    assert board.woken == [] and board.comments == []


def test_a_persons_own_change_that_is_red_is_noted_on_its_issue_once_after_an_hour_and_wakes_nobody(lands):
    """The operating team's #1824 (STK-4613) sat red on 2026-12-03 from 11:02 to 15:10, and mandately#613 from 23:52 to
    08:55 the next morning: each a person's own change, kept under `own`, which no row reads, so nobody heard while a
    session or the Conductor took them for changes that only had to merge. Red, it keeps `own_red`, and the default
    pack's row says so once on its issue after an hour, mentioning nobody: it is still theirs."""
    from test_integrator_shipper import BEA
    board, forge, led = Lands(), Forge(), SQLiteLedger()
    forge.pr(22, 1, A)
    forge.open[22]["author"] = BEA
    forge.red[A] = ["ci: failure"]
    for n in (10, 69, 70, 71, 200):
        go(lands, led, board, forge, n)
    assert kept(led) == {"why": "own_red", "detail": "red: ci: failure", "since": at(10).isoformat()}
    assert board.woken == [] and board.comments == [(
        "WX-22", "wx/api#22 passed its merge check at `aaaaaaa` and has not merged: a required check is red on a person's "
        "own change for 60 minutes (red: ci: failure) (lifecycle.yml reactions.own_red). It is theirs to fix on its "
        "branch, or to say on WX-22 why it stays red. No agent is woken.", ())]


def test_a_change_that_names_no_issue_wakes_nobody_and_the_record_says_so(forum, tmp_path):
    """A change that names no issue waits for a person's go (core.gate `_word`, `why: go`)."""
    forum = rows(tmp_path / ".mandately", "  goes: {on: change.waits, why: [go], after_min: 40, wake: Conductor}\n")
    board, forge, led = Board(), Forge(), SQLiteLedger()
    forge.pr(23, 1, A, issue=None)
    forge.red[A] = ["ci: pending"]
    for n in (10, 60):
        run(forum, led, board, forge, n)
    assert board.woken == []
    assert [t.reason for t in led.transitions("git:wx/api#23") if t.rule == "change.waits"] == [
        "The change names no issue the ledger holds, so nobody is woken."]


def test_a_land_closed_unmerged_wakes_the_conductor_once_unless_its_issue_is_closed(forum):
    """Sweep gate-land 7: a land pull request closed unmerged had no reader. The control plane had no rule: new."""
    board, forge, led = Board(), Forge(), SQLiteLedger()
    forge.pr(22, 1, A)
    forge.pr(21, 1, B, issue="WX-21")
    forge.red = {A: ["ci: pending"], B: ["ci: pending"]}
    run(forum, led, board, forge, 5)
    board.said.append(Event("board", "issue.status", at(6), "WX-21", ANN, {"from": "todo", "to": "done"}, id="b:d"))
    for n, ref in ((7, 22), (7, 21)):
        forge.open.pop(ref)
        forge.said.append(Event("git", "pr.closed", at(n), f"wx/api#{ref}", Actor("dev", "dev", "person"),
                                {"repo": "wx/api", "number": ref}, id=f"g:{ref}:closed"))
    run(forum, led, board, forge, 8)
    run(forum, led, board, forge, 9)
    assert woken(board) == [("WX-22", CONDUCTOR.id)]
    assert board.woken[0][2] == ("wx/api#22, a change of WX-22, was closed without merging (lifecycle.yml "
                                 "reactions.closed). If WX-22 still needs it, open a new change or reopen this one; "
                                 "else say on WX-22 why it ends here.")


def test_the_review_is_asked_again_three_times_then_health_names_the_change(tmp_path):
    """The control plane re-asked a review 30 minutes on, 3 times, unless its reviewer was busy (policy/lifecycle.yml
    :621); the merge check's own request is the first ask, once per head."""
    from test_review_check import Board as Reviews, REVIEWER, rules as review_rules
    from test_merge_check import connect
    from mandately.core import watch
    pol = rows(review_rules(tmp_path), REVIEW)
    board, led = Reviews(), SQLiteLedger()
    repo, forge = connect()

    def go(n):
        repo.now = T0 + timedelta(minutes=n)
        watch.run_once(pol, led, board, forge, start=T0 - timedelta(minutes=5), now=repo.now)
    for n in (10, 39, 40, 41, 70, 100, 130, 200):
        go(n)
    texts = [t for _, who, t in board.woken if who == REVIEWER.id]
    assert len(texts) == 4 and texts[1].startswith("Asked again: wx/api#21 has waited 30 minutes for a review at "
                                                   "`aaaaaaa` (lifecycle.yml reactions.review).\nReview wx/api#21 at")
    ((row, since, minutes),) = reactions.spent(pol, led)
    assert (row.id, since, minutes) == ("git:wx/api#21", T0 + timedelta(minutes=10), 90.0)
    assert "git:wx/api#21" in health._late(pol, led, T0 + timedelta(minutes=200)).units
    board.say(201, review.text(review.PASS, A, []), REVIEWER)   # it passes: no longer waits for a review
    go(205)
    assert reactions.spent(pol, led) == []


@pytest.mark.parametrize("row, why", [
    ("{on: change.waits, after_min: 40, wake: Conductor}",
     "lifecycle.yml: reactions.x.why names the merge check's reasons a `change.waits` row reads"),
    ("{on: change.waits, why: [green], wake: Conductor}", "lifecycle.yml: reactions.x.why: `green` is not a reason"),
    ("{on: after.closed, why: [passed], wake: holder}",
     "lifecycle.yml: reactions.x.why names the merge check's reasons a `change.waits` row reads"),
    ("{on: change.waits, why: [passed], ask: owner}", "lifecycle.yml: reactions.x: `on: change.waits` wakes someone"),
    ("{on: state.entered, kinds: [land], states: [closed], held: [pass], wake: Conductor}",
     "lifecycle.yml: reactions.x.held reads what holds the close of merged work"),
])
def test_a_mistake_in_a_change_waits_row_names_its_key(forum, tmp_path, row, why):
    d = tmp_path / ".mandately"
    with pytest.raises(policy.PolicyError, match="^" + why.replace("`", "`").replace(".", r"\.")):
        rows(d, f"  x: {row}\n")


# --- B. work whose change merged ------------------------------------------------------------------------------------
MERGED = ("    in_review: {owner: reviewer, timeout_h: 1}\n"
          "    merged: {owner: team, unless: [paused, on_hold], timeout_h: 2, ask: owner, ask_held: [pass],\n"
          "             limits: [{after_min: 30, when: [held is more_lands], then: wake Conductor, why: more lands},\n"
          "                      {after_min: 45, when: ['held only [exit_check]'], then: wake Conductor,\n"
          "                       why: only its exit check},\n"
          "                      {after_min: 120, when: ['held in [pass, quiet, run]'], then: wake Conductor,\n"
          "                       why: it stays open}]}\n")
# STK-4269's row (STK-4487): merged work its playbook's exit check alone holds open wakes the Conductor 30 minutes on
EXIT = ("    in_review: {owner: reviewer, timeout_h: 1}\n"
        "    merged: {owner: team, unless: [paused, on_hold], timeout_h: 2, ask: owner, ask_held: [pass],\n"
        "             limits: [{after_min: 30, when: ['held only [exit_check]'], then: wake Conductor,\n"
        "                       why: only its exit check}]}\n")


@pytest.fixture
def landing(tmp_path, monkeypatch):
    return merged_rules(tmp_path, monkeypatch, MERGED)


def merged_rules(tmp_path, monkeypatch, merged: str):
    import test_landing
    monkeypatch.setattr(test_landing, "MERGED", merged)
    d = tmp_path / ".mandately"
    pol = test_landing.rules(tmp_path)
    text = (d / "people.yml").read_text().replace("agents: [agent-claude,", "agents: [agent-claude, Conductor,")
    (d / "people.yml").write_text(text)
    return policy.load(d)


class Landed:
    """test_closing.py's board, that wakes an agent and knows the Conductor."""

    def __new__(cls, events):
        from test_closing import Board as Base

        class B(Base):
            capabilities = Base.capabilities | frozenset({"runs"})
            def __init__(self, events):
                super().__init__(events)
                self.woken, self.comments = [], []

            def people(self):
                return [*super().people(), CONDUCTOR]

            def wake(self, ref, agent, text):
                self.woken.append((ref, agent, text))
                return "w"

            def comment(self, ref, text, mention=()):
                self.comments.append((ref, text, tuple(mention)))
                return f"c{len(self.comments)}"
        return B(events)


@pytest.mark.parametrize("hold, wake_at, ask", [("more_lands", 55, True), ("pass", 145, True), ("change", None, False),
                                                ("step", None, False)])
def test_merged_work_wakes_and_asks_by_what_holds_its_close(landing, hold, wake_at, ask):
    """The control plane's merged rows (policy/lifecycle.yml:562-564): the next land of `more_lands` at 30 minutes; a
    passed commit no change carries at 120, and the owner asked then; an open change or a step, nothing here. WX-7 is
    an item: once its `more_lands` wake did not move it, the default pack's `stalled` table asks once, 30 minutes
    after the wake (STK-3605)."""
    from test_closing import Forge as Git, change, ev, filed, run as go
    from test_landing import in_review, passed
    tl = [*filed("WX-7"), *in_review(6, "WX-7")]
    if hold == "more_lands":
        tl.append(ev("issue.edited", 9, "m1", "WX-7", metadata={"more_lands": "a second change"}))
    fl = change(31, "WX-7", 10, 20)
    if hold == "change":
        fl += change(32, "WX-7", 11, None)
    if hold == "step":
        from test_closing import ANN as Ann
        tl.append(ev("step.opened", 8, "s1", "WX-4", step_id="WX-4", request="WX-7", person=Ann.id, what="Check it"))
    board, forge, led = Landed(tl), Git(fl), SQLiteLedger()
    go(landing, led, board, forge, 15, first=True)
    if hold == "pass":
        passed(led, "WX-7", "a" * 40, 16, repo="wexby/web")
    go(landing, led, board, forge, 25)
    row = led.get("board:WX-7")
    assert row.state == "merged" and hold in row.data["held"]
    seen = {}
    for n in (54, 55, 56, 144, 146, 150):
        go(landing, led, board, forge, n)
        seen[n] = [r for r, _, _ in board.woken]
    assert seen == {n: ["WX-7"] if wake_at and n >= wake_at else [] for n in seen}      # once, at its minute
    assert len([c for c in board.comments if c[1].startswith("ASK (")]) == ask


def test_held_only_reads_the_names_alone_and_loads_as_its_row(landing):
    """`held only [...]`: the row's `held_only`, read when one or more of them hold and nothing else; `held is` keeps
    its meaning, any one of them among others (STK-4564)."""
    from mandately.core.ledger import Row
    rows = {r.name: r for r in landing.reactions if r.limit and r.states == ("merged",)}
    only, lands = rows["merged.wake.45"], rows["merged.wake.30"]
    assert (only.held_only, only.held, lands.held, lands.held_only) == (("exit_check",), (), ("more_lands",), ())
    for held, want in ((["exit_check"], True), (["quiet", "exit_check"], False), (["sub_issue", "exit_check"], False),
                       ([], False)):
        row = Row("board:WX-7", "request", "merged", T0, T0, data={"held": held} if held else {})
        assert timeouts.reads(row, (), landing, only.held, only.held_only) is want, held
        assert timeouts.reads(row, (), landing, lands.held, lands.held_only) is False


@pytest.mark.parametrize("beside, wake_at", [("quiet", 92), ("sub_issue", None)])
def test_stk_4269_exit_check_alone_wakes_once_counted_from_when_it_became_the_only_hold(tmp_path, monkeypatch, beside,
                                                                                       wake_at):
    """STK-4269 merged with [quiet, exit_check] holding its close, then the quiet time ended and its exit check alone
    held it. A limit on `held only [exit_check]` wakes once, 30 minutes after the quiet time ended (pass 61, so 91),
    not 30 after the merge (pass 25, so 55). Beside an open sub-issue it never wakes: the sub-issue has its own clocks.
    The control plane's merged stall (policy/lifecycle.yml:564) is the model; it counted from the state's entry."""
    from mandately.core import closing
    from test_closing import Forge as Git, change, mins, run as go
    from test_landing import in_review
    from test_closing import filed
    pol = merged_rules(tmp_path, monkeypatch, EXIT)
    monkeypatch.setitem(closing.HOLDS, "exit_waits", lambda row, ix: ["its check phase waits"])
    monkeypatch.setitem(closing.HOLDS, "quiet_time", lambda row, ix: ["a sub-issue closed"]
                        if beside == "quiet" and ix.now < mins(60) else [])
    monkeypatch.setitem(closing.HOLDS, "sub_issue_open", lambda row, ix: ["WX-8 is open"] if beside == "sub_issue"
                        else [])
    tl = [*filed("WX-7"), *in_review(6, "WX-7")]
    board, forge, led = Landed(tl), Git(change(31, "WX-7", 10, 20)), SQLiteLedger()
    go(pol, led, board, forge, 15, first=True)
    go(pol, led, board, forge, 25)
    row = led.get("board:WX-7")
    assert row.state == "merged" and row.data["held"] == [beside, "exit_check"]
    seen = {}
    for n in (55, 56, 61, 85, 90, 92, 150, 200):
        go(pol, led, board, forge, n)
        seen[n] = [r for r, _, _ in board.woken]
    assert led.get("board:WX-7").data["held"] == (["exit_check"] if beside == "quiet" else [beside, "exit_check"])
    assert seen == {n: ["WX-7"] if wake_at and n >= wake_at else [] for n in seen}      # once, at its minute
    if wake_at:
        (text,) = [t for _, _, t in board.woken]
        assert "has been `merged` for 31 minutes, since only `exit_check` held its close, and has not moved" in text


# --- C. the time limit's ask's own replies ---------------------------------------------------------------------------
DECIDE = BUILT.replace("ask: owner,", "ask: owner, ask_replies: [continue, park, cancel],")


@pytest.mark.parametrize("reply", ["continue", "park until Monday", "cancel"])
def test_the_time_limits_ask_offers_its_own_replies_and_each_does_what_it_says(tmp_path, reply):
    """STK-3512, STK-3513 and STK-3514 (2026-11-14) were headed `ASK (reviewer)` and offered "move X out of built". The
    control plane asked `ASK (decide)`: `continue` (the Conductor carries it on), `park` (it waits; say until when),
    `cancel` (close it), recommended `continue` (cp/steps/timeouts.py:550-558)."""
    pol, led = limited(tmp_path, in_review=DECIDE), SQLiteLedger()
    board = Wakes([*held()])
    board.set_metadata = lambda ref, md: board.marked.append((ref, md))
    board.move_issue = lambda ref, status: board.moved.append((ref, status))
    board.marked, board.moved = [], []
    a_pass(pol, led, board, 1, first=True)
    handed_in(board)
    a_pass(pol, led, board, 64)
    a_pass(pol, led, board, 184)
    ((ref, text, mention),) = asked(board)
    assert text.startswith("ASK (decide): WX-1 has waited 3 hours in `in_review`. Its limit is 3 hours. Decide how it "
                           "goes on.\n")
    assert "- `continue`: Conductor carries it on: it is woken on this work (recommended)\n" in text
    assert "- `cancel`: it moves to `cancelled`, which closes it\n" in text and "Reply: `continue` or `park` or " \
        "`cancel`." in text
    n = len(board.woken)
    board.said(Event("board", "issue.comment", T0 + timedelta(minutes=190), "WX-1", Actor(OWNER, "Ann", "person"),
                     {"text": reply}, id="b:reply"))
    a_pass(pol, led, board, 191)
    a_pass(pol, led, board, 192)
    word = reply.split()[0]
    (ask,) = [r for r in led.rows(kind="ask") if r.data.get("timeout")]
    assert (ask.state, ask.data["took"]) == ("answered", word)
    assert len(board.woken) == n + (word == "continue")
    assert board.marked == ([("WX-1", {"parked": "until Monday"})] if word == "park" else [])
    assert board.moved == ([("WX-1", "cancelled")] if word == "cancel" else [])
    assert len([t for t in led.transitions(ask.id) if t.rule == timeouts.REPLIED]) == 1


@pytest.mark.parametrize("spec, why", [
    ("{owner: reviewer, ask_replies: [continue]}", "ask_replies needs a `timeout_h`"),
    ("{owner: reviewer, timeout_h: 3, ask_replies: [maybe]}", "ask_replies: `maybe` is not a reply Mandately acts on"),
    ("{owner: reviewer, timeout_h: 3, ask_replies: [continue]}", "ask_replies: `continue` wakes the role"),
    ("{owner: reviewer, ask_held: [pass]}", "ask_held reads what holds the close of merged work"),
    ("{owner: reviewer, timeout_h: 3, ask_held: [green]}", "ask_held: `green` is not what may hold"),
    ("{owner: reviewer, limits: [{after_min: 5, wake: Conductor, held: [green]}]}",
     "limits[0].held: `green` is not what may hold"),
])
def test_a_mistake_in_a_states_held_or_replies_names_its_key(tmp_path, spec, why):
    with pytest.raises(policy.PolicyError, match=f"^lifecycle.yml: request.states.in_review.{why.replace('[', '.')}"):
        limited(tmp_path, in_review=spec)


# --- D. the owner is never asked before the agent is woken ------------------------------------------------------------
DECIDED = ADMITTED.replace("ask: owner,", "ask: owner, ask_replies: [continue, park, cancel],")
INSTALL = 30 * 60                       # the limits first run 30 hours after WX-1 entered `todo`


def test_a_time_limits_wake_and_ask_quote_why_a_pass_gave_the_work_to_nobody(tmp_path):
    """STK-3859: the reason dispatch keeps on the row (`passed_over`) is in the limit's wake and in its ask."""
    before, after = limited(tmp_path / "before"), limited(tmp_path / "after", todo=DECIDED)
    led, board = SQLiteLedger(), Wakes([*held("WX-1")])
    a_pass(before, led, board, 1, first=True)
    board.said(move("WX-1", 2, "todo", "backlog"))
    a_pass(before, led, board, 3)
    a_pass(after, led, board, INSTALL)
    row = led.get("board:WX-1")
    row.data["passed_over"] = {"why": "its agent has no free slot", "at": "2026-11-17T00:00:00+00:00"}
    led.put(row)
    a_pass(after, led, board, INSTALL + 61)
    assert board.woken[0][2].endswith(" Not given out: its agent has no free slot (dispatch.waits).")
    a_pass(after, led, board, INSTALL + 181)
    a_pass(after, led, board, INSTALL + 182)
    assert "Its limit is 3 hours. Not given out: its agent has no free slot. Decide how it goes on." in asked(board)[0][1]


@pytest.mark.parametrize("moved", [None, 90])
def test_stk_3418_work_from_before_the_limits_first_ran_wakes_the_conductor_first_and_asks_the_owner_after(tmp_path,
                                                                                                         moved):
    """STK-3418, released at 15:22Z on 2026-11-13 and given to the Conductor to plan, filed no plan and sat in
    `admitted` 30.9 hours. At 22:21Z on 11-14, the pass that first ran its limits recorded the 60-minute wake as from
    before the rule and woke nobody, and in the same pass asked the owner (STK-3550, `ASK (owner)`, "move it out of
    `admitted`"). The control plane woke its Conductor first and asked after (policy/lifecycle.yml:518-519), in its
    own words (cp/steps/timeouts.py:550-558). Here old work gets new work's order: at install nothing asks, the
    Conductor is woken at 60 minutes and the owner asked at 180; WX-4, moved on at 90, asks nobody."""
    before = limited(tmp_path / "before")
    after = limited(tmp_path / "after", todo=DECIDED)
    led, board = SQLiteLedger(), Wakes([*held("WX-1"), *held("WX-4")])
    a_pass(before, led, board, 1, first=True)
    board.said(move("WX-1", 2, "todo", "backlog"), move("WX-4", 2, "todo", "backlog"))
    a_pass(before, led, board, 3)
    a_pass(after, led, board, INSTALL)
    a_pass(after, led, board, INSTALL + 59)
    assert board.woken == [] and asked(board) == []
    assert said(led, "WX-1", "state.entered") == []         # no record "from before": it counts from the first run
    a_pass(after, led, board, INSTALL + 61)
    key = "request.states.todo.limits.wake.60"
    assert board.woken == [(ref, CONDUCTOR.id, wake_text(ref, INSTALL + 59, "todo", key)) for ref in ("WX-1", "WX-4")]
    if moved:
        board.said(move("WX-4", INSTALL + moved, "in_progress", "todo"))
    a_pass(after, led, board, INSTALL + 179)
    assert asked(board) == []
    a_pass(after, led, board, INSTALL + 181)
    a_pass(after, led, board, INSTALL + 182)
    assert [a[0] for a in asked(board)] == ["WX-1"] + ([] if moved else ["WX-4"])
    text = asked(board)[0][1]
    assert text.startswith("ASK (decide): WX-1 has waited 33 hours in `todo`. Its limit is 3 hours. Decide how it goes "
                           "on.\nYour rules let work wait 3 hours in `todo` (lifecycle.yml: request.states.todo."
                           "timeout_h@")
    assert (". The step that owns `todo` did not move it: its time limit woke Conductor on it at 16:01 UTC on 17 "
            "November (lifecycle.yml request.states.todo.limits.wake.60).\n\nOptions:\n- `continue`: Conductor "
            "carries it on: it is woken on this work (recommended)\n") in text
    assert len(board.woken) == 2
