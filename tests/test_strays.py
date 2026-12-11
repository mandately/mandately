"""A board runtime's own commit on a worker's branch that carries files outside its issue (STK-3857, STK-3548): the
worker is told to set those paths to main's version before the review is asked for, and the Lander never lands them. On
2026-11-17 Multica's `chore(agent): uncommitted work from the local directory since the previous turn` carried another
session's files (`.mandately/lifecycle.yml`, `renderer/AGENTS.md`, `renderer/tests/test_own_pdf.py` ...) into two
workers' branches, and the Conductor was woken to review them as they were.

The repositories are real git repositories in a temporary folder, shaped on those two commits; the board is
test_intake.py's in memory, with the default pack's rules and the `built` row as the packs write it (test_reactions.py
`HELD`). Every name and value is made up for the test."""
from __future__ import annotations

import subprocess
from datetime import timedelta
from pathlib import Path

from conftest import FakeForge
from mandately.core import engine, lander, reactions, watch
from mandately.core.ledger import Row, SQLiteLedger
from mandately.runner import clones
from test_afterlift import CONDUCTOR, REG, Wakes
from test_intake import AGENT, T0, mins
from test_lander import ZoneClones, World, git, passed, pol  # noqa: F401 - `pol`: a fixture, used by name
from test_lander import filed as lander_filed
from test_reactions import CONTROL, HELD, held, move, pol_with

GIT = ["git", "-c", "user.name=Claude", "-c", "user.email=claude@wexby.example", "-c", "init.defaultBranch=main",
       "-c", "maintenance.auto=false"]
REPO = "wexby/app"
BRANCH = "agent/claude/wx-1"
SCOPE = "scope: app:docs/x/*\nkeys: none"
CARRY = "chore(agent): uncommitted work from the local directory since the previous turn"
BASELINE = "chore(agent): baseline - the task worktree started here"
FOREIGN = [".mandately/lifecycle.yml", "renderer/AGENTS.md", "renderer/tests/test_own_pdf.py"]
REVIEW_IT = "WX-1 is in_review: review it."


class Repo:
    """The team's repository (a bare remote with main) and a zone's clone of it, where Claude commits on its branch."""

    def __init__(self, tmp: Path, name: str = "app") -> None:
        self.remote = tmp / "remotes" / f"{name}.git"
        self.remote.mkdir(parents=True)
        subprocess.run([*GIT, "-C", str(self.remote), "init", "--quiet", "--bare"], check=True, capture_output=True)
        seed = tmp / ("seed" if name == "app" else f"seed-{name}")
        subprocess.run([*GIT, "clone", "--quiet", str(self.remote), str(seed)], check=True, capture_output=True)
        self.seed = seed
        self.commit(seed, "Seed", {p: "main\n" for p in [*FOREIGN, "docs/plans/cutover.md", "README.md"]})
        self.run(seed, "push", "--quiet", "origin", "HEAD:refs/heads/main")
        self.folder = tmp / "zone" / "repos"
        self.clone = self.folder / name
        subprocess.run([*GIT, "clone", "--quiet", str(self.remote), str(self.clone)], check=True, capture_output=True)
        self.run(self.clone, "checkout", "--quiet", "-b", BRANCH, "origin/main")
        self.lands = clones.Clones([self.folder], tmp / "state" / "git" / "lands")

    def run(self, where: Path, *args: str) -> str:
        return subprocess.run([*GIT, "-C", str(where), *args], check=True, capture_output=True,
                              text=True).stdout.strip()

    def commit(self, where: Path, subject: str, files: dict[str, str]) -> str:
        for path, text in files.items():
            (where / path).parent.mkdir(parents=True, exist_ok=True)
            (where / path).write_text(text)
            self.run(where, "add", path)
        self.run(where, "commit", "--quiet", "--allow-empty", "-m", subject)
        return self.run(where, "rev-parse", "HEAD")

    def work(self, subject: str, files: dict[str, str]) -> str:
        """Claude's commit on its branch in the zone's clone."""
        return self.commit(self.clone, subject, files)

    def main_moves(self, files: dict[str, str]) -> None:
        """Another change merges on main, and the zone's clone fetches it (its `origin/HEAD`)."""
        self.commit(self.seed, "Another session's change", files)
        self.run(self.seed, "push", "--quiet", "origin", "HEAD:refs/heads/main")
        self.run(self.clone, "fetch", "--quiet", "origin")

    def strays(self, sha: str, covers) -> list[str]:
        return self.lands.strays(self.lands.find("WX-1", sha, [REPO]), sha, covers)

    def stk_3548(self) -> str:
        """The branch as STK-3548 left it: the runtime's baseline, the worker's own commit in its scope, then the
        runtime's carry of another session's files (with one of the worker's own, inside the scope)."""
        self.work(BASELINE, {})
        self.work("WX-1: the guide", {"docs/x/guide.md": "the guide\n"})
        return self.work(CARRY, {**{p: "another session's\n" for p in FOREIGN}, "docs/x/notes.md": "notes\n",
                                 "docs/plans/cutover.md": "main\n"})

    def put_back(self) -> str:
        return self.work("WX-1: put back what the runtime carried", {p: "main\n" for p in FOREIGN})


def in_scope(path: str) -> bool:
    return engine.consent.parse(SCOPE).covers(REPO, path)


# --- the files: runner.clones `Clones.strays` -------------------------------------------------------------------------
def test_a_runtime_commit_carrying_another_sessions_files_names_exactly_those_outside_the_scope(tmp_path):
    """STK-3548's shape: the carry's files outside `app:docs/x/*` are named; its file inside the scope, the
    worker's own commit and a file the carry left as main has it (`docs/plans/cutover.md`) are not."""
    repo = Repo(tmp_path)
    head = repo.stk_3548()
    assert repo.strays(head, in_scope) == sorted(FOREIGN)
    assert repo.strays(repo.put_back(), in_scope) == []         # put back to base: nothing left to name


def test_an_echo_of_main_names_nothing(tmp_path):
    """The carry wrote what main has since merged (tools/land.py:150-159 `echoes_main`): the merge takes nothing from
    it, so nothing is named."""
    repo = Repo(tmp_path)
    repo.main_moves({p: "merged on main\n" for p in FOREIGN})
    head = repo.work(CARRY, {p: "merged on main\n" for p in FOREIGN})
    assert repo.strays(head, in_scope) == []


# --- a head that only adds main's files: runner.clones `Clones.echoes` (STK-4049) -------------------------------------
def test_a_runtime_commit_of_mains_newer_files_makes_the_same_change_as_the_reviewed_commit(tmp_path):
    """STK-4028's fbcd343b9 and e1f4e351b: the runtime copied main's newer files onto the branch after the review. Each
    equals main's tip, so the head makes the reviewed commit's change: `echoes` names that commit. A copy that differs
    from main's, or one that sets a file the change had edited back to main's (its doc lines dropped, as on
    `21a6ff7e2`), makes another change: none. A commit outside the branch's history is never named."""
    repo = Repo(tmp_path)
    reviewed = repo.work("WX-1: the guide", {"docs/x/guide.md": "the guide\n", "README.md": "main, and mine\n"})
    repo.main_moves({p: "merged on main\n" for p in FOREIGN})
    head = repo.work(CARRY, {p: "merged on main\n" for p in FOREIGN})

    def echoes(sha: str, earlier: list[str]) -> str | None:
        return repo.lands.echoes(repo.lands.find("WX-1", sha, [REPO]), sha, earlier)
    assert echoes(head, ["0" * 40, reviewed]) == reviewed and echoes(reviewed, [reviewed]) is None
    assert echoes(repo.work(CARRY, {"README.md": "main\n"}), [reviewed, head]) is None      # the change's own edit lost
    repo.work("WX-1: the edit back", {"README.md": "main, and mine\n"})
    assert echoes(repo.work(CARRY, {FOREIGN[0]: "another session's\n"}), [reviewed]) is None


def test_without_a_scope_the_ranges_other_commits_decide(tmp_path):
    """No `scope:` line: a carried file another commit of the range changes is the worker's; the rest is named."""
    repo = Repo(tmp_path)
    repo.work("WX-1: the guide", {"docs/x/guide.md": "the guide\n"})
    head = repo.work(CARRY, {"docs/x/guide.md": "the guide, more\n", "renderer/AGENTS.md": "another session's\n"})
    assert repo.strays(head, None) == ["renderer/AGENTS.md"]
    assert repo.strays(repo.work("WX-1: no runtime commit after", {"docs/x/b.md": "b\n"}), None) == \
        ["renderer/AGENTS.md"]


def test_k37_stk_4531_a_file_the_builders_own_commit_changed_is_never_named_with_a_scope_too(tmp_path):
    """STK-4531 and STK-4614 (K37): the builder's own commit changed a file outside its `scope:` lines
    (`docs/plans/cutover.md`, which its plan asked for), and the runtime's carry touched it too; the builder was told to
    set its own edit back to main. A file a commit of the range that is not the runtime's changed is the builder's,
    scope or none: only the carried files no such commit changed are named."""
    repo = Repo(tmp_path)
    repo.work(BASELINE, {})
    repo.work("WX-1: the plan and the guide", {"docs/plans/cutover.md": "the plan\n", "docs/x/guide.md": "the guide\n"})
    head = repo.work(CARRY, {**{p: "another session's\n" for p in FOREIGN}, "docs/plans/cutover.md": "the plan, more\n"})
    assert repo.strays(head, in_scope) == sorted(FOREIGN)
    assert repo.strays(head, None) == sorted(FOREIGN)
    repo.work(CARRY, {"docs/plans/cutover.md": "the plan, and more\n"})      # a carry of the builder's file alone
    assert repo.strays(repo.put_back(), in_scope) == []


def test_k36_stk_4862_a_copy_of_mains_file_at_an_older_commit_is_an_echo(tmp_path):
    """STK-4862 (K36): the runtime copied main's files as main had them when the run started (`b120528d3`), and main
    changed two of them again before the check read them. A file whose content is main's at one of its newest 300
    commits is an echo (runner.clones `echoes_main`, the control plane's tools/runtime_commits.py:37-61 `main_echo`):
    never named, and listed as a copy of main (`main_echoes`); a copy of main's tip is in no change at all. A file main
    never held so is named, and is no copy."""
    repo = Repo(tmp_path)
    repo.main_moves({p: "main, then\n" for p in FOREIGN})
    repo.main_moves({FOREIGN[0]: "main, now\n", FOREIGN[1]: "main, now\n"})
    head = repo.work(CARRY, {**{p: "main, then\n" for p in FOREIGN}, "docs/x/notes.md": "notes\n"})
    assert repo.strays(head, in_scope) == []
    found = repo.lands.find("WX-1", head, [REPO])
    assert repo.lands.main_echoes(found, head) == sorted(FOREIGN[:2])
    other = repo.work(CARRY, {FOREIGN[0]: "never main's\n"})
    assert repo.strays(other, in_scope) == [FOREIGN[0]]
    assert repo.lands.main_echoes(repo.lands.find("WX-1", other, [REPO]), other) == [FOREIGN[1]]


def test_k19_a_runtime_copy_of_an_older_main_or_of_a_merged_file_makes_the_reviewed_commits_change(tmp_path):
    """STK-3800 and STK-4268 (K19): the runtime's commit after the review copied main's files as main had them some
    commits back, and a file the change had also edited, with main's later lines merged in (STK-4049, STK-4268). Each
    copy is main's at a recent commit, and the merged file is what a clean three-way merge of the reviewed commit and
    main makes: the head makes the reviewed commit's change (`echoes`). A merged file with other lines does not."""
    repo = Repo(tmp_path)
    repo.main_moves({"docs/x/guide.md": "one\ntwo\nthree\n"})
    repo.run(repo.clone, "merge", "--quiet", "origin/main")       # the branch takes main's guide first
    reviewed = repo.work("WX-1: the guide's first line", {"docs/x/guide.md": "ONE\ntwo\nthree\n"})
    repo.main_moves({FOREIGN[0]: "main, then\n"})
    repo.main_moves({FOREIGN[0]: "main, now\n", "docs/x/guide.md": "one\ntwo\nTHREE\n"})
    head = repo.work(CARRY, {FOREIGN[0]: "main, then\n", "docs/x/guide.md": "ONE\ntwo\nTHREE\n"})

    def echoes(sha: str, earlier: list[str]) -> str | None:
        return repo.lands.echoes(repo.lands.find("WX-1", sha, [REPO]), sha, earlier)
    assert echoes(head, [reviewed]) == reviewed
    assert echoes(repo.work(CARRY, {"docs/x/guide.md": "ONE\nTWO\nTHREE\n"}), [reviewed]) is None


def test_a_builders_own_revert_to_an_older_main_is_the_change_never_a_copy(tmp_path):
    """A file the builder's own commit set back to an older main is its change: no copy of main (`main_echoes`), and a
    head with such a commit after the review makes another change than the reviewed one (`echoes`)."""
    repo = Repo(tmp_path)
    repo.main_moves({"README.md": "main, then\n"})
    repo.main_moves({"README.md": "main, now\n"})
    reviewed = repo.work("WX-1: the guide", {"docs/x/guide.md": "the guide\n"})
    head = repo.work("WX-1: README back to how main had it", {"README.md": "main, then\n"})
    found = repo.lands.find("WX-1", head, [REPO])
    assert repo.lands.main_echoes(found, head) == []
    assert repo.lands.echoes(found, head, [reviewed]) is None


def test_k19_a_branch_left_behind_the_changes_head_is_found_behind_it(tmp_path):
    """STK-3800 (K19): a run's branch stayed at the builder's older commit, which the change's head descends from
    (`Clones.behind`); a head the Lander's repository lacks, or one the commit does not lead to, is passed by."""
    repo = Repo(tmp_path)
    old = repo.work("WX-1: the guide", {"docs/x/guide.md": "the guide\n"})
    new = repo.work("WX-1: the guide, fixed", {"docs/x/guide.md": "the guide, fixed\n"})
    found = repo.lands.find("WX-1", new, [REPO])
    assert repo.lands.behind(found, old, ["0" * 40, new]) == new
    assert repo.lands.behind(found, new, [old, new]) is None


def test_k35_a_branch_the_runtime_alone_moved_past_the_changes_head_is_carried_past_it(tmp_path):
    """K35: a branch past the change's head by the runtime's own commits alone is still that change
    (`Clones.carried_past`); a commit of the builder's own since makes it the builder's new head."""
    repo = Repo(tmp_path)
    head = repo.work("WX-1: the guide", {"docs/x/guide.md": "the guide\n"})
    carry = repo.work(CARRY, {p: "another session's\n" for p in FOREIGN})
    assert repo.lands.carried_past(repo.lands.find("WX-1", carry, [REPO]), carry, ["0" * 40, head]) == head
    fixed = repo.work("WX-1: the guide, as the review asked", {"docs/x/guide.md": "the guide, fixed\n"})
    again = repo.work(CARRY, {})
    for sha in (fixed, again):
        assert repo.lands.carried_past(repo.lands.find("WX-1", sha, [REPO]), sha, [head]) is None


# --- the hand-in: core.reactions `keep_strays` and the `built` row's wake --------------------------------------------
class Git(FakeForge):
    """The git connection: its repository, and nothing new to read."""
    capabilities = frozenset()
    repos = [REPO]

    def events(self, since, until):
        return []


def a_pass(pol, led, board, n: float, lands, first: bool = False) -> watch.PassResult:
    return watch.run_once(pol, led, board, Git(), start=T0 - timedelta(minutes=5) if first else None, now=mins(n),
                          roles=REG, control_issue=CONTROL, lands=lands)


def handing_in(tmp_path):
    """WX-1 (consent `app:docs/x/*`) held by Claude and started, its branch, and a first pass."""
    pol, led, repo = pol_with(tmp_path, rows=HELD), SQLiteLedger(), Repo(tmp_path)
    board = Wakes([*held("WX-1", block=SCOPE), move("WX-1", 1, "in_progress", "todo")])
    a_pass(pol, led, board, 1.5, repo.lands, first=True)
    return pol, led, board, repo


def note(paths: list[str]) -> str:
    return ("The runtime's own commits on your branch of WX-1 carry files outside it. Set these paths to main's "
            "version (`git show origin/main:<path>`, or remove one main does not have): "
            f"{', '.join(f'`{p}`' for p in paths)} in {REPO}. Commit that on the same branch, and keep the runtime's "
            "commits: never rebase or reset past them. The review waits for a head that carries none of them.")


def test_a_hand_in_whose_head_carries_them_tells_the_worker_once_and_wakes_the_conductor_only_at_a_clean_head(tmp_path):
    """Handed in with the carry: the worker is told once, whatever the passes, and the Conductor is not woken. Put
    back at 100 minutes, past the row's `within_h: 1` from the hand-in: the Conductor is woken once, then, and once
    more by the `machine_held` heal when its review has not come in `cracks.after_min` (STK-5240)."""
    pol, led, board, repo = handing_in(tmp_path)
    repo.stk_3548()
    board.said(move("WX-1", 3, "in_review", "in_progress"))
    for n in range(4, 100, 3):
        a_pass(pol, led, board, n, repo.lands)
    assert board.woken == [("WX-1", AGENT.id, note(sorted(FOREIGN)))]
    row = led.get("board:WX-1")
    assert row.data[reactions.STRAYS]["files"] == {REPO: sorted(FOREIGN)}
    assert [t.reason for t in led.transitions("board:WX-1") if t.rule == reactions.STRAYED] == \
        [f"Told Claude: {note(sorted(FOREIGN))}"]

    repo.put_back()
    for n in range(100, 124, 3):
        a_pass(pol, led, board, n, repo.lands)
    assert board.woken[1:] == [("WX-1", CONDUCTOR.id, REVIEW_IT)]
    assert led.get("board:WX-1").data[reactions.STRAYS]["files"] == {}
    for n in range(124, 160, 3):
        a_pass(pol, led, board, n, repo.lands)
    assert [w[:2] for w in board.woken[2:]] == [("WX-1", CONDUCTOR.id)] and \
        "Its close waits on its review, with no open change" in board.woken[2][2]


def test_a_new_head_that_still_carries_them_is_told_again_once(tmp_path):
    pol, led, board, repo = handing_in(tmp_path)
    repo.stk_3548()
    board.said(move("WX-1", 3, "in_review", "in_progress"))
    for n in range(4, 20, 3):
        a_pass(pol, led, board, n, repo.lands)
    repo.work("WX-1: put one back", {"renderer/AGENTS.md": "main\n"})
    for n in range(20, 40, 3):
        a_pass(pol, led, board, n, repo.lands)
    rest = sorted(set(FOREIGN) - {"renderer/AGENTS.md"})
    assert board.woken == [("WX-1", AGENT.id, note(sorted(FOREIGN))), ("WX-1", AGENT.id, note(rest))]


def test_an_echo_of_main_or_a_clean_branch_wakes_the_conductor_at_the_hand_in(tmp_path):
    for case in ("echo", "clean"):
        pol, led, board, repo = handing_in(tmp_path / case)
        if case == "echo":
            repo.main_moves({p: "merged on main\n" for p in FOREIGN})
            repo.work(CARRY, {p: "merged on main\n" for p in FOREIGN})
        repo.work("WX-1: the guide", {"docs/x/guide.md": "the guide\n"})
        board.said(move("WX-1", 3, "in_review", "in_progress"))
        for n in range(4, 20, 3):
            a_pass(pol, led, board, n, repo.lands)
        assert board.woken == [("WX-1", CONDUCTOR.id, REVIEW_IT)], case
        assert led.get("board:WX-1").data[reactions.STRAYS]["files"] == {}, case


def test_k35_stk_4530_strays_are_read_at_the_open_changes_head_and_a_clean_one_tells_nobody(tmp_path):
    """STK-4530 and STK-4049 (K35): the change was open at the worker's clean commit, and a later runtime commit on its
    branch carried another session's files; the worker was told to put them back though the change carried none, and
    the review waited. A branch past the open change's head by the runtime's commits alone is read at the change's
    head (its land row's `head_sha`): a clean head tells nobody, and a head that carries them is told as before."""
    for case in ("clean", "carries"):
        pol, led, board, repo = handing_in(tmp_path / case)
        repo.work(BASELINE, {})
        clean = repo.work("WX-1: the guide", {"docs/x/guide.md": "the guide\n"})
        carry = repo.work(CARRY, {p: "another session's\n" for p in FOREIGN})
        led.put(Row("git:wexby/app#7", "land", "opened", mins(2), mins(2),
                    data={"issue": "WX-1", "repo": REPO, "head_sha": clean if case == "clean" else carry}))
        board.said(move("WX-1", 3, "in_review", "in_progress"))
        for n in range(4, 20, 3):
            a_pass(pol, led, board, n, repo.lands)
        told = [w for w in board.woken if w[1] == AGENT.id]
        if case == "clean":
            assert told == [] and led.get("board:WX-1").data[reactions.STRAYS]["files"] == {}
        else:
            assert told == [("WX-1", AGENT.id, note(sorted(FOREIGN)))]


def test_k35_a_branch_the_builder_moved_past_the_passed_head_is_read_and_its_strays_told(tmp_path):
    """After a `changes` round the builder committed its fix past the change's passed head, and a runtime commit then
    carried another session's files: the branch's head is read, not the change's, and the worker is told."""
    pol, led, board, repo = handing_in(tmp_path)
    repo.work(BASELINE, {})
    clean = repo.work("WX-1: the guide", {"docs/x/guide.md": "the guide\n"})
    led.put(Row("git:wexby/app#7", "land", "opened", mins(2), mins(2),
                data={"issue": "WX-1", "repo": REPO, "head_sha": clean}))
    repo.work("WX-1: the guide, as the review asked", {"docs/x/guide.md": "the guide, fixed\n"})
    head = repo.work(CARRY, {p: "another session's\n" for p in FOREIGN})
    board.said(move("WX-1", 3, "in_review", "in_progress"))
    for n in range(4, 20, 3):
        a_pass(pol, led, board, n, repo.lands)
    assert [w for w in board.woken if w[1] == AGENT.id] == [("WX-1", AGENT.id, note(sorted(FOREIGN)))]
    assert led.get("board:WX-1").data[reactions.STRAYS]["heads"] == {REPO: {BRANCH: head}}


def test_k38_a_second_repository_with_no_open_change_is_still_read(tmp_path):
    """The work has changes in two repositories, and only the first has an open change, at a clean head: the second's
    branch, whose runtime commit carried another session's files, is read at its own head, and the worker is told."""
    web = "wexby/web"

    class TwoRepos(Git):
        repos = [REPO, web]

    def a_pass2(n: float) -> None:
        watch.run_once(pol, led, board, TwoRepos(), start=T0 - timedelta(minutes=5) if n < 2 else None, now=mins(n),
                       roles=REG, control_issue=CONTROL, lands=repo.lands)
    pol, led, repo = pol_with(tmp_path, rows=HELD), SQLiteLedger(), Repo(tmp_path)
    other = Repo(tmp_path, "web")
    board = Wakes([*held("WX-1", block=SCOPE), move("WX-1", 1, "in_progress", "todo")])
    a_pass2(1.5)
    clean = repo.work("WX-1: the guide", {"docs/x/guide.md": "the guide\n"})
    led.put(Row("git:wexby/app#7", "land", "opened", mins(2), mins(2),
                data={"issue": "WX-1", "repo": REPO, "head_sha": clean}))
    carry = other.work(CARRY, {p: "another session's\n" for p in FOREIGN})
    board.said(move("WX-1", 3, "in_review", "in_progress"))
    for n in range(4, 20, 3):
        a_pass2(n)
    kept = led.get("board:WX-1").data[reactions.STRAYS]
    assert kept["heads"] == {REPO: {"land/wx-1": clean}, web: {BRANCH: carry}}
    assert kept["files"] == {web: sorted(FOREIGN)}
    told = [w for w in board.woken if w[1] == AGENT.id]
    assert len(told) == 1 and told[0][2] == note(sorted(FOREIGN)).replace(f"in {REPO}.", f"in {web}.")


def test_without_clones_the_hand_in_wakes_as_before(tmp_path):
    pol, led, board, repo = handing_in(tmp_path)
    repo.stk_3548()
    board.said(move("WX-1", 3, "in_review", "in_progress"))
    for n in range(4, 20, 3):
        a_pass(pol, led, board, n, None)
    assert board.woken == [("WX-1", CONDUCTOR.id, REVIEW_IT)]


# --- the backstop: core.lander `run_clones` ---------------------------------------------------------------------------
def test_the_lander_refuses_a_passed_head_that_still_carries_them_and_lands_the_one_put_back(pol, tmp_path):
    """test_lander.py's world (consent `wexby/api:src/login/*`): a review passed anyway at a head whose runtime commit
    carries another session's files is refused once, naming them, and nothing is pushed; the head that put them back
    lands."""
    world, ledger = World(tmp_path), SQLiteLedger()
    engine.apply(lander_filed(), pol, ledger)
    zone = ZoneClones(world, tmp_path)
    zone.commit()
    (zone.clone / "renderer").mkdir()
    (zone.clone / "renderer" / "AGENTS.md").write_text("another session's\n")
    git(zone.clone, "add", "renderer/AGENTS.md")
    git(zone.clone, "commit", "--quiet", "-m", CARRY)
    sha = git(zone.clone, "rev-parse", "HEAD")
    f, lands = world.forge(), clones.Clones([zone.folder], tmp_path / "state" / "git" / "lands")
    engine.apply(passed(sha, 200), pol, ledger)
    got = lander.run_clones(f, lands, pol, ledger, T0 + timedelta(minutes=210))
    assert (got.opened, got.refused, got.failed) == (0, 1, []) and world.sent == []
    [why] = [t.reason for t in ledger.transitions("board:WX-12") if t.rule == "lander.refused"]
    assert why == (f"Reviewer passed {sha[:7]}, whose runtime commits on `agent/lander-claude-opus-5-5/wx-12` carry "
                   "files outside WX-12: `renderer/AGENTS.md`. It is not landed: set these paths to main's version "
                   "(`git show origin/main:<path>`, or remove one main does not have) on that branch, then ask for a "
                   "review again.")
    assert "back to base" not in why            # STK-4049: the base is main's tip, not the branch before the commit

    git(zone.clone, "rm", "--quiet", "renderer/AGENTS.md")
    git(zone.clone, "commit", "--quiet", "-m", "WX-12: put back what the runtime carried")
    clean = git(zone.clone, "rev-parse", "HEAD")
    engine.apply(passed(clean, 220), pol, ledger)
    got = lander.run_clones(f, lands, pol, ledger, T0 + timedelta(minutes=230))
    assert (got.opened, got.refused, got.failed) == (1, 0, []) and world.branch("land/WX-12") == clean


def test_k36_the_lander_keeps_the_copies_of_main_it_found_at_the_head_it_lands(tmp_path):
    """The Lander keeps in the change's `landed_for` the files of the head it lands that are copies of main
    (core.lander `_echoes`), which the merge check leaves out of the fingerprint (test_merge_check.py
    `test_k36_stk_4862_...`); none when git could not read them, so the change is read whole, as before."""
    repo = Repo(tmp_path)
    repo.main_moves({p: "main, then\n" for p in FOREIGN})
    repo.main_moves({FOREIGN[0]: "main, now\n"})
    head = repo.work(CARRY, {FOREIGN[0]: "main, then\n"})
    found = repo.lands.find("WX-1", head, [REPO])
    assert lander._echoes(repo.lands, found, head) == {"echoes": [FOREIGN[0]]}
    assert lander._echoes(repo.lands, clones.Found(), head) == {}

    class Unreadable:
        def main_echoes(self, found, sha):
            raise RuntimeError("git log failed: no such ref")
    assert lander._echoes(Unreadable(), found, head) == {}
