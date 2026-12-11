"""A worker's run that ends with a commit on its issue's agent branch and leaves no note wakes the Conductor to review
it (STK-3356, `run.committed`): the control plane woke its review on the builder's typed `done` (cp/request.py:906-909),
whether or not the builder moved its issue, and here such a commit sat unreviewed. Through `watch.run_once` on
test_intake.py's board in memory, with the default pack's rules and register, the empty run's wake of
test_reactions.py's `WORK`, the row below, and a fake of the zones' clones whose heads each test sets; one case reads a
real clone. WX-1 is an item the agent Claude holds and has started (`in_progress`)."""
from __future__ import annotations

from datetime import timedelta
from types import SimpleNamespace

from conftest import FakeForge
from mandately.core import control, gate, lander, reactions, watch
from mandately.core.events import Actor
from mandately.core.ledger import Row, SQLiteLedger
from mandately.runner import clones as zone_clones
from test_afterlift import CONDUCTOR, REG, Wakes
from test_intake import T0, ev, mins
from test_reactions import CONTROL, WORK, held, move, pol_with
from test_runends import finished, started
from test_sendback import REVIEWER

ROW = ("  committed: {on: run.committed, states: [done, cancelled], work: [in_progress], wake: Conductor,\n"
       "              after_min: 12, unless: [paused, on_hold, run_going]}\n")
REPO, BRANCH = "wexby/api", "agent/claude/wx-1"
SHA1, SHA2, SHA3 = "1a" * 20, "2b" * 20, "3c" * 20


class Git(FakeForge):
    """The git connection: its repositories, and nothing new to read."""
    repos = [REPO]
    capabilities = frozenset()                      # it gives no capability's methods

    def events(self, since, until):
        return []


class Clones:
    """The zones' clones: the heads of each issue's agent branches, as the test sets them, and each read made, with the
    name of the agent it was for: only that agent's branches (`agent/<agent>/<issue>`) are answered."""

    def __init__(self, folders: bool = True) -> None:
        self.at: dict[str, dict[str, dict[str, str]]] = {}
        self.reads: list[str] = []
        self.named: list[str] = []
        self.folders = folders

    def __bool__(self) -> bool:
        return self.folders

    def heads(self, issue, repos, agent):
        self.reads.append(issue)
        self.named.append(agent)
        return {r: mine for r, b in self.at.get(issue, {}).items() if r in repos
                and (mine := {n: h for n, h in b.items() if n.split("/")[1] == zone_clones.branch_name(agent)})}


def a_pass(pol, led, board, n: float, lands=None, first: bool = False) -> watch.PassResult:
    return watch.run_once(pol, led, board, Git(), start=T0 - timedelta(minutes=5) if first else None, now=mins(n),
                          roles=REG, control_issue=CONTROL, lands=lands)


def building(rows: str = ROW, wakes: str = WORK, tmp_path=None):
    """WX-1 held by Claude and started, the rules, a ledger and the clones, after a first pass."""
    pol, led, lands = pol_with(tmp_path, rows=rows, wakes=wakes), SQLiteLedger(), Clones()
    board = Wakes([*held("WX-1"), move("WX-1", 1, "in_progress", "todo")])
    a_pass(pol, led, board, 2.5, lands, first=True)
    return pol, led, board, lands


def text(task: str, sha: str, state: str = "done") -> str:
    return (f"Claude's run {task} on WX-1 ended `{state}` with commit `{sha[:12]}` on `{BRANCH}` in {REPO}, and no "
            "note: review it, or start the run again.")


def committed(led, task: str) -> list[tuple[str, str]]:
    return [(t.event, t.reason) for t in led.transitions(f"board:WX-1/runs/{task}") if t.rule == "run.committed"]


def test_a_run_that_committed_and_left_no_note_wakes_the_conductor_once_per_head_over_many_passes(tmp_path):
    """One pass a minute, well past `after_min`: the Conductor is woken once at 12 minutes for each new head, with the
    head and its branch, each act recorded on its run under its own event; the empty run's wake never fires for a run
    that committed; a third run that ended at the same head committed nothing, so it is the empty run's wake."""
    pol, led, board, lands = building(tmp_path=tmp_path)
    lands.at["WX-1"] = {REPO: {BRANCH: SHA1, "agent/claude/wx-1-0123456789ab": SHA1}}   # one commit on two branches
    board.said(started("WX-1", "t-1", 3), finished("WX-1", "t-1", 5, "ok"))
    woken_at = []
    for n in range(6, 61):
        before = len(board.woken)
        a_pass(pol, led, board, n, lands)
        woken_at += [n] * (len(board.woken) - before)
    assert board.woken == [("WX-1", CONDUCTOR.id, text("t-1", SHA1))] and woken_at == [17]
    event = f"board:WX-1/runs/t-1#committed@{REPO}:{SHA1}"
    assert committed(led, "t-1") == [(event, f"Woke Conductor: {text('t-1', SHA1)}")]
    assert lands.reads == ["WX-1"]                                  # read once, when the run ended
    assert led.get("board:WX-1/runs/t-1").data[reactions.HEADS] == {REPO: {BRANCH: SHA1,
                                                                           "agent/claude/wx-1-0123456789ab": SHA1}}

    lands.at["WX-1"] = {REPO: {BRANCH: SHA2}}       # a failed run that committed: its own wake alone, at once
    board.said(started("WX-1", "t-2", 61), finished("WX-1", "t-2", 70, "failed"))
    for n in range(71, 100):
        before = len(board.woken)
        a_pass(pol, led, board, n, lands)
        woken_at += [n] * (len(board.woken) - before)
    lands.at["WX-1"] = {REPO: {BRANCH: SHA3}}                       # a later run commits again
    board.said(started("WX-1", "t-3", 100), finished("WX-1", "t-3", 104, "ok"))
    board.said(started("WX-1", "t-4", 130), finished("WX-1", "t-4", 134, "ok"))     # and one that commits nothing
    for n in range(100, 181):
        before = len(board.woken)
        a_pass(pol, led, board, n, lands)
        woken_at += [n] * (len(board.woken) - before)
    assert board.woken[1:] == [
        ("WX-1", CONDUCTOR.id, "Claude's run t-2 on WX-1 ended `failed`, and no run is going on it now. Start it again "
                               "or park the issue. Its error: no error text"),
        ("WX-1", CONDUCTOR.id, text("t-3", SHA3)),
        ("WX-1", CONDUCTOR.id, "Claude's run t-4 on WX-1 ended `done` with nothing from it on the issue since it "
                               "started, and no run is going on it now. Read what it left, then start it again or park "
                               "the issue.")]
    assert woken_at == [17, 71, 116, 146] and lands.reads == ["WX-1"] * 3 and lands.named == ["Claude"] * 3
    assert committed(led, "t-2") == [] and reactions.HEADS not in led.get("board:WX-1/runs/t-2").data   # no read
    assert [e for e, _ in committed(led, "t-3")] == [f"board:WX-1/runs/t-3#committed@{REPO}:{SHA3}"]
    assert committed(led, "t-4") == []
    assert [t.rule for t in led.transitions("board:WX-1/runs/t-1") if t.rule.startswith("run.")] == ["run.committed"]


def test_only_the_runs_own_agents_branch_counts(tmp_path):
    """The clones hold one branch per agent per issue (`agent/<agent>/<issue>`, the agent's board name as Multica writes
    it in a branch): another agent's unreviewed head on the issue (here the Conductor's) is never the worker's commit.
    Its run's end wakes once, for its own branch, and keeps only that branch's head."""
    pol, led, board, lands = building(tmp_path=tmp_path)
    lands.at["WX-1"] = {REPO: {BRANCH: SHA1, "agent/conductor/wx-1": SHA2}}
    board.said(started("WX-1", "t-1", 3), finished("WX-1", "t-1", 5, "ok"))
    for n in range(6, 40):
        a_pass(pol, led, board, n, lands)
    assert board.woken == [("WX-1", CONDUCTOR.id, text("t-1", SHA1))]
    assert [e for e, _ in committed(led, "t-1")] == [f"board:WX-1/runs/t-1#committed@{REPO}:{SHA1}"]
    assert lands.named == ["Claude"] and led.get("board:WX-1/runs/t-1").data[reactions.HEADS] == {REPO: {BRANCH: SHA1}}


def test_a_note_a_move_to_review_a_reviewed_or_asked_head_wakes_nobody_and_a_run_going_waits(tmp_path):
    """A note from the run's agent, whatever it says, or its move of the issue to review: nothing, and the empty run's
    wake neither. A head a review names, or the one a review was last asked at: no commit of the run's, so the run left
    nothing and it is the empty run's wake. A run going on the issue (here the Conductor's): the wake waits for its
    end."""
    for case in ("note", "review move", "reviewed", "asked", "going"):
        pol, led, board, lands = building(tmp_path=tmp_path / case.replace(" ", "-"))
        lands.at["WX-1"] = {REPO: {BRANCH: SHA1}}
        if case in ("reviewed", "asked"):
            row = led.get("board:WX-1")
            review = {"sha": SHA1, "word": "changes", "at": mins(2).isoformat(), "name": "Reviewer"}
            row.data.update({"reviews": [review]} if case == "reviewed" else {reactions.REVIEW_ASKED: {REPO: SHA1}})
            led.put(row)
        late = {"note": [ev("issue.comment", 4, "WX-1", "n1", Actor("agent-claude", "Claude", "agent"),
                            text="Still working on the form.")],
                "review move": [move("WX-1", 4.5, "in_review", "in_progress")],
                "going": [started("WX-1", "t-c", 4, CONDUCTOR)]}.get(case, [])
        board.said(started("WX-1", "t-1", 3), *late, finished("WX-1", "t-1", 5, "ok"))
        for n in range(6, 40):
            a_pass(pol, led, board, n, lands)
        if case == "going":
            assert board.woken == []                                # the Conductor's run goes on
            board.said(finished("WX-1", "t-c", 40, "ok", CONDUCTOR))
            for n in range(41, 60):
                a_pass(pol, led, board, n, lands)
            assert board.woken == [("WX-1", CONDUCTOR.id, text("t-1", SHA1))], case
            continue
        assert committed(led, "t-1") == [], case
        empty = "Claude's run t-1 on WX-1 ended `done` with nothing from it on the issue since it started"
        if case == "review move":       # in review, no review 25 minutes on: the `machine_held` heal (STK-5240)
            assert [w[:2] for w in board.woken] == [("WX-1", CONDUCTOR.id)] and \
                "Its close waits on its review, with no open change" in board.woken[0][2], case
        else:
            assert [w[2][:len(empty)] for w in board.woken] == ([empty] if case in ("reviewed", "asked") else []), case
        assert lands.reads == ([] if case == "review move" else ["WX-1"]), case   # no read for work in another state


class EchoClones(Clones):
    """The zones' clones, also answering which reviewed commit a head only adds main's files to (`echo`: {head: that
    commit}), as runner.clones `Clones.echoes` does, with each question asked."""

    def __init__(self) -> None:
        super().__init__()
        self.echo: dict[str, str] = {}
        self.asked: list[tuple[str, list[str]]] = []

    def find(self, issue, sha, repos):
        return zone_clones.Found(repo=repos[0])

    def echoes(self, found, sha, earlier):
        self.asked.append((sha, list(earlier)))
        return self.echo.get(sha) if self.echo.get(sha) in earlier else None


def test_a_run_whose_runtime_only_copied_mains_files_onto_a_reviewed_commit_asks_no_review(tmp_path):
    """STK-4049, STK-4028's fbcd343b9: the box check's nudge woke the builder, and the runtime committed main's newer
    files onto the branch the Reviewer had passed. That head makes the same change as the reviewed one, so the run
    committed nothing new: no `run.committed` wake asks for its review (the empty run's wake stands, as for a run that
    committed nothing), and a review state's entry reads the pass as standing at it (`handed_heads`). A head that
    changes more is reviewed as before."""
    for case in ("echo", "more"):
        pol, led, board, _ = building(tmp_path=tmp_path / case)
        lands = EchoClones()
        lands.at["WX-1"] = {REPO: {BRANCH: SHA1}}
        board.said(started("WX-1", "t-1", 3), finished("WX-1", "t-1", 5, "ok"))
        for n in range(6, 30):
            a_pass(pol, led, board, n, lands)
        assert board.woken == [("WX-1", CONDUCTOR.id, text("t-1", SHA1))] and lands.asked == [], case
        row = led.get("board:WX-1")
        row.data["reviews"] = [{"sha": SHA1, "word": "pass", "at": mins(30).isoformat(), "name": "Reviewer"}]
        led.put(row)

        lands.at["WX-1"] = {REPO: {BRANCH: SHA2}}
        lands.echo = {SHA2: SHA1} if case == "echo" else {}
        board.said(started("WX-1", "t-2", 40), finished("WX-1", "t-2", 45, "ok"))
        for n in range(46, 80):
            a_pass(pol, led, board, n, lands)
        assert lands.asked == [(SHA2, [SHA1])], case
        run = led.get("board:WX-1/runs/t-2").data
        x = reactions._Pass(None, pol, led, [], mins(80), control.Levers(), None, None, None, None, None)
        if case == "more":
            assert reactions.ECHOES not in run and board.woken[1:] == [("WX-1", CONDUCTOR.id, text("t-2", SHA2))]
            assert reactions.handed_heads(led.get("board:WX-1"), x) == {SHA2: ()}
            continue
        assert run[reactions.ECHOES] == {SHA2: SHA1} and committed(led, "t-2") == []
        [(_, _, woke)] = board.woken[1:]
        assert "ended `done` with nothing from it on the issue since it started" in woke
        assert reactions.handed_heads(led.get("board:WX-1"), x) == {SHA2: (SHA1,)}


class BehindClones(EchoClones):
    """EchoClones that also answer which head of the open change a head is behind (`behind`: {head: the change's head
    it leads to}), as runner.clones `Clones.behind` does."""

    def __init__(self) -> None:
        super().__init__()
        self.back: dict[str, str] = {}

    def behind(self, found, sha, heads):
        return self.back.get(sha) if self.back.get(sha) in heads else None


def test_k19_stk_3800_a_run_whose_branch_was_left_behind_the_passed_change_asks_no_review(tmp_path):
    """STK-3800 and STK-4268 (K19): the Reviewer passed the change at SHA2; a later run of the builder ended on a branch
    left at SHA1, a commit SHA2 descends from, and the Conductor was woken to review it. A run's head behind an open
    change's head is reviewed by that head's review (`handed_heads`, BEHIND): no `run.committed` wake, and the pass
    stands at it. A head the change itself had before (SHA3, the commit the Lander landed first) is read from the
    ledger alone (core.lander `heads_of`)."""
    pol, led, board, _ = building(tmp_path=tmp_path)
    led.put(Row("git:wexby/api#5", "land", "opened", mins(3), mins(3),
                data={"issue": "WX-1", "repo": REPO, "head_sha": SHA2, "heads": [SHA3]}))
    row = led.get("board:WX-1")
    row.data["reviews"] = [{"sha": sha, "word": "pass", "at": mins(n).isoformat(), "name": "Reviewer", "by": REVIEWER.id}
                           for sha, n in ((SHA3, 2), (SHA2, 4))]
    led.put(row)
    lands = BehindClones()
    lands.at["WX-1"] = {REPO: {BRANCH: SHA1, f"{BRANCH}-0123456789ab": SHA3}}
    lands.back = {SHA1: SHA2}
    board.said(started("WX-1", "t-1", 5), finished("WX-1", "t-1", 6, "ok"))
    for n in range(7, 40):
        a_pass(pol, led, board, n, lands)
    run = led.get("board:WX-1/runs/t-1").data
    assert run[reactions.BEHIND] == {SHA1: SHA2} and committed(led, "t-1") == []
    assert not any(text("t-1", SHA1) == w[2] for w in board.woken)
    x = reactions._Pass(None, pol, led, [], mins(40), control.Levers(), None, None, None, None, None)
    work = led.get("board:WX-1")
    assert reactions.handed_heads(work, x) == {SHA2: (), SHA1: (SHA2,), SHA3: (SHA2,)}
    assert reactions._reviewed_at_head(SimpleNamespace(work=work), x, ("pass",)) is True


def test_without_clones_nothing_is_read_and_the_empty_runs_wake_stands(tmp_path):
    """A team with no zones' clones (MANDATELY_ZONE_CLONES names none): no read, no `run.committed`, and the empty run's
    wake as before. Clones with no folders, or no `run.committed` row: no read either."""
    for lands in (None, Clones(folders=False)):
        pol, led, board, _ = building(tmp_path=tmp_path / str(lands is None))
        board.said(started("WX-1", "t-1", 3), finished("WX-1", "t-1", 5, "ok"))
        for n in range(6, 30):
            a_pass(pol, led, board, n, lands)
        assert [w[2].split(" with ")[0] for w in board.woken] == ["Claude's run t-1 on WX-1 ended `done`"]
        assert "nothing from it" in board.woken[0][2] and committed(led, "t-1") == []
        assert lands is None or lands.reads == []
    pol, led, board, lands = building(rows="", tmp_path=tmp_path / "no-row")
    lands.at["WX-1"] = {REPO: {BRANCH: SHA1}}
    board.said(started("WX-1", "t-1", 3), finished("WX-1", "t-1", 5, "ok"))
    for n in range(6, 30):
        a_pass(pol, led, board, n, lands)
    assert lands.reads == [] and reactions.HEADS not in led.get("board:WX-1/runs/t-1").data


def test_a_clone_git_cannot_read_is_said_and_read_again_on_the_next_pass(tmp_path):
    pol, led, board, lands = building(tmp_path=tmp_path)
    fails = [True]

    def heads(issue, repos, agent):
        lands.reads.append(issue)
        if fails and fails.pop():
            raise RuntimeError("git ls-remote failed: not a git repository")
        return {REPO: {BRANCH: SHA1}}
    lands.heads = heads
    board.said(started("WX-1", "t-1", 3), finished("WX-1", "t-1", 5, "ok"))
    res = a_pass(pol, led, board, 6, lands)
    assert res.unlifted == ["WX-1: the heads its run t-1 ended with: the zones' clones could not be read: git "
                            "ls-remote failed: not a git repository"]
    for n in range(7, 30):
        a_pass(pol, led, board, n, lands)
    assert lands.reads == ["WX-1", "WX-1"] and board.woken == [("WX-1", CONDUCTOR.id, text("t-1", SHA1))]


def test_a_board_whose_agents_cannot_be_read_is_said_and_the_heads_read_on_the_next_pass(tmp_path):
    """The branch is the agent's by its name on the board: with no answer from the board, no clone is read, the line
    says why, and the next pass reads it."""
    pol, led, board, lands = building(tmp_path=tmp_path)
    lands.at["WX-1"] = {REPO: {BRANCH: SHA1}}
    board.said(started("WX-1", "t-1", 3), finished("WX-1", "t-1", 5, "ok"))
    a_pass(pol, led, board, 6)                                      # the run's end on the ledger, without the clones

    class Down(Wakes):
        def people(self):
            raise RuntimeError("503 from the board")
    assert reactions.keep_heads(lands, [REPO], Down([]), pol, led, mins(7)) == [
        "WX-1: the heads its run t-1 ended with: the board's agents could not be read: 503 from the board"]
    assert lands.reads == [] and reactions.HEADS not in led.get("board:WX-1/runs/t-1").data
    assert reactions.keep_heads(lands, [REPO], board, pol, led, mins(8)) == [] and lands.named == ["Claude"]
    assert led.get("board:WX-1/runs/t-1").data[reactions.HEADS] == {REPO: {BRANCH: SHA1}}


def test_a_review_request_keeps_the_head_it_was_asked_at_on_the_works_row(tmp_path):
    pol, led, board, _ = building(tmp_path=tmp_path)

    class Board(Wakes):
        def people(self):
            return [*super().people(), REVIEWER]
    asker, res = Board(list(board.held)), watch.PassResult()
    watch._request_review(gate.ReviewRequest(f"{REPO}#31", "WX-1", SHA1, ("Reviewer",)), asker, pol, led, res)
    assert res.reviews == 1 and led.get("board:WX-1").data[reactions.REVIEW_ASKED] == {REPO: SHA1}


def test_the_clones_heads_are_the_agents_own_branches_of_the_issue_but_one_at_mains_tip(tmp_path):
    """A real zone's clone (test_lander.py's): the heads of the issue's branches of the agent named, its board name as
    Multica writes it in a branch, whatever their case and with a run's suffix, read without a fetch; a branch at main's
    tip holds no commit, and another issue's branch or another agent's is not its."""
    from test_lander import World, ZoneClones, git
    zone = ZoneClones(World(tmp_path), tmp_path)
    sha = zone.commit(issue="wx-12")
    zone.commit(issue="wx-120", path="src/other.py")
    git(zone.clone, "branch", "agent/lander-claude-opus-5-5/WX-12-0123456789ab", "origin/main")
    zone.agent = "builder"
    other = zone.commit(issue="wx-12", path="src/builder.py")
    before = zone.files()
    lands = zone_clones.Clones([zone.folder], tmp_path / "state" / "git" / "lands")
    assert lands.heads("WX-12", [REPO], "Lander (Claude Opus 5.5)") == {
        REPO: {"agent/lander-claude-opus-5-5/wx-12": sha}}
    assert lands.heads("WX-12", [REPO], "Builder") == {REPO: {"agent/builder/wx-12": other}}
    assert lands.heads("WX-12", [REPO], "Reviewer") == {}
    assert lands.heads("WX-12", ["wexby/web"], "Builder") == {} and zone.files() == before


def test_stk_4140_a_head_main_has_is_no_new_head_and_head_on_main_holds_while_every_head_is_on_main(tmp_path):
    """STK-5012, K39 (STK-4140, STK-4417): after the change merged, the runtime's commit with main's tree is no head of
    the branch (runner.clones `Clones.heads` leaves it out), so the run that made it committed nothing new and the
    heads the work was handed in at stay the merged change's. `head_on_main` holds while every
    such head is on main: a merged change's head, or one the Lander found main has (core.lander ON_MAIN)."""
    pol, led, board, lands = building(tmp_path=tmp_path)
    lands.at["WX-1"] = {REPO: {BRANCH: SHA1}}
    board.said(started("WX-1", "t-1", 3), finished("WX-1", "t-1", 5, "ok"))
    for n in range(6, 30):
        a_pass(pol, led, board, n, lands)
    row = led.get("board:WX-1")
    row.data["reviews"] = [{"sha": SHA1, "word": "pass", "at": mins(30).isoformat(), "name": "Reviewer"}]
    led.put(row)

    def x(n):
        return reactions._Pass(None, pol, led, [], mins(n), control.Levers(), None, None, None, None, None)
    assert reactions.standing(led.get("board:WX-1"), ("head_on_main",), x(31)) is None      # not merged yet
    led.put(Row("git:wexby/api#31", "land", pol.change_state("pr.merged"), mins(31), mins(31), closed=mins(31),
                refs=["board:WX-1"], data={"issue": "WX-1", "repo": REPO, "head_sha": SHA1}))
    assert reactions.standing(led.get("board:WX-1"), ("head_on_main",), x(32)) == \
        "every head it was handed in at is on main already"
    lands.at["WX-1"] = {}                                   # the runtime's commit with main's tree: no head of its own
    board.said(started("WX-1", "t-2", 40), finished("WX-1", "t-2", 45, "ok"))
    for n in range(46, 80):
        a_pass(pol, led, board, n, lands)
    assert committed(led, "t-2") == [] and led.get("board:WX-1/runs/t-2").data[reactions.HEADS] == {}
    assert reactions.handed_heads(led.get("board:WX-1"), x(80)) == {SHA1: ()}
    assert reactions.standing(led.get("board:WX-1"), ("head_on_main",), x(80)) == \
        "every head it was handed in at is on main already"
    lands.at["WX-1"] = {REPO: {BRANCH: SHA2}}               # new work on the branch: not on main
    board.said(started("WX-1", "t-3", 90), finished("WX-1", "t-3", 95, "ok"))
    for n in range(96, 130):
        a_pass(pol, led, board, n, lands)
    assert reactions.handed_heads(led.get("board:WX-1"), x(130)) == {SHA2: ()}
    assert reactions.standing(led.get("board:WX-1"), ("head_on_main",), x(130)) is None
    row = led.get("board:WX-1")
    row.data[lander.ON_MAIN] = {"": SHA2}                   # the Lander found main has it (runner.clones `landed`)
    led.put(row)
    assert reactions.standing(led.get("board:WX-1"), ("head_on_main",), x(130)) == \
        "every head it was handed in at is on main already"
