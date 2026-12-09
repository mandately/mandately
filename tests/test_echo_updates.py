"""K36's rest (STK-5115): a change whose only conflicts with main are a board runtime's copies of main's files is
brought up to date by Mandately, and the commits that only copy main drop out before a land.

STK-4862's shape throughout: the runtime copied a file of main as main had it when the run started (`guide v2`), and
main changed it again before the change could merge (`guide v3`), so the copy conflicts with main. The repositories are
real git repositories in a temporary folder; GitHub's API is a stand-in (fake_http), and so is the board. Every name
and value is made up for the test."""
from __future__ import annotations

import os
import shutil
import subprocess
from datetime import timedelta
from pathlib import Path

import pytest

from mandately.adapters import github, gitwork
from mandately.adapters.base import Refused, WritesOff
from mandately.core import engine, integrator, lander, policy
from mandately.core.ledger import SQLiteLedger
from mandately.runner import clones
from fake_http import Fake, github_forge
from test_integrator_shipper import A, C, LANDER, Builders, Forge, at, pol, run_lander, waits  # noqa: F401 - `pol`: a fixture
from test_lander import ZoneClones, World, filed, passed
from test_lander import PACK, git as lander_git
from test_lander import T0 as LANDER_T0

GIT = ["git", "-c", "user.name=Claude", "-c", "user.email=claude@wexby.example", "-c", "init.defaultBranch=main"]
CARRY = "chore(agent): uncommitted work from the local directory since the previous turn"
GUIDE = "docs/guide.md"


def git(where: Path, *args: str) -> str:
    return subprocess.run([*GIT, "-C", str(where), *args], check=True, capture_output=True, text=True).stdout.strip()


def commit(where: Path, subject: str, files: dict[str, str]) -> str:
    for path, text in files.items():
        (where / path).parent.mkdir(parents=True, exist_ok=True)
        (where / path).write_text(text)
        git(where, "add", path)
    git(where, "commit", "--quiet", "-m", subject)
    return git(where, "rev-parse", "HEAD")


class Shape:
    """wx/api on a bare remote: main, and the change's branch `land/WX-22` with the builder's two commits around the
    runtime's copy of main's guide (`carry`), while main changed the guide twice."""

    def __init__(self, tmp: Path) -> None:
        self.remote = tmp / "remotes" / "wx" / "api"
        self.remote.mkdir(parents=True)
        git(self.remote, "init", "--quiet", "--bare")
        self.work = tmp / "work"
        subprocess.run([*GIT, "clone", "--quiet", str(self.remote), str(self.work)], check=True, capture_output=True)
        commit(self.work, "Seed", {"README.md": "readme\n", GUIDE: "guide v1\n"})
        git(self.work, "push", "--quiet", "origin", "HEAD:refs/heads/main")
        git(self.work, "checkout", "--quiet", "-b", "land/WX-22")
        self.x = commit(self.work, "WX-22: x", {"src/x.py": "x = 1\n"})
        self.main(GUIDE, "guide v2\n")
        self.carry = commit(self.work, CARRY, {GUIDE: "guide v2\n"})
        self.y = commit(self.work, "WX-22: y", {"src/y.py": "y = 1\n"})
        git(self.work, "push", "--quiet", "origin", "land/WX-22")
        self.tip = self.main(GUIDE, "guide v3\n")

    def main(self, path: str, text: str) -> str:
        """Another change merges on main."""
        git(self.work, "checkout", "--quiet", "main")
        sha = commit(self.work, f"Another change: {path}", {path: text})
        git(self.work, "push", "--quiet", "origin", "main")
        git(self.work, "checkout", "--quiet", "land/WX-22")
        return sha

    def show(self, sha: str, path: str) -> str | None:
        r = subprocess.run(["git", "-C", str(self.remote), "show", f"{sha}:{path}"], capture_output=True, text=True)
        return r.stdout if r.returncode == 0 else None

    def forge(self, tmp: Path, head: str | None = None, writes: bool = True) -> github.GitHubForge:
        fake = Fake({"/repos/wx/api/pulls/22": {"number": 22, "base": {"ref": "main"}, "head": {
            "sha": head or self.y, "ref": "land/WX-22", "repo": {"full_name": "wx/api"}}}})
        return github_forge(repos=["wx/api"], token="ghp_x", transport=fake, writes=writes, merges="squash",
                            clones=tmp / "clones", git_remote=str(tmp / "remotes" / "{repo}"))


# --- the git connection's update: github.py `update_echoes` ----------------------------------------------------------
def test_stk_4862_a_change_whose_only_conflict_is_a_copy_of_main_is_brought_up_to_date_without_its_copy(tmp_path):
    """The commit that only copies main is taken out, the builder's later commit made again with its author and message,
    main's tip merged in with the guide at main's version, and the merge pushed to the change's branch."""
    shape = Shape(tmp_path)
    got = shape.forge(tmp_path).update_echoes("wx/api", 22, shape.y, [GUIDE])
    head = got["sha"]
    assert got == {"state": "updated", "sha": head, "dropped": [shape.carry]}
    assert git(shape.remote, "rev-parse", "land/WX-22") == head
    mine, tip = git(shape.remote, "rev-list", "--parents", "-n1", head).split()[1:]
    assert tip == shape.tip and mine != shape.y
    assert git(shape.remote, "rev-list", "--parents", "-n1", mine).split()[1:] == [shape.x]    # x kept as it was
    assert git(shape.remote, "log", "-1", "--format=%an %ae|%s", mine) == "Claude claude@wexby.example|WX-22: y"
    assert shape.carry not in git(shape.remote, "rev-list", head).split()
    assert [shape.show(head, p) for p in (GUIDE, "src/x.py", "src/y.py")] == ["guide v3\n", "x = 1\n", "y = 1\n"]
    assert git(shape.remote, "diff", "--name-only", shape.tip, head).split() == ["src/x.py", "src/y.py"]


def test_a_conflict_over_a_file_that_is_no_copy_of_main_pushes_nothing_and_names_it(tmp_path):
    shape = Shape(tmp_path)
    assert shape.forge(tmp_path).update_echoes("wx/api", 22, shape.y, ["README.md"]) == {
        "state": "conflict", "files": [GUIDE]}
    assert git(shape.remote, "rev-parse", "land/WX-22") == shape.y


def test_the_update_over_copies_writes_nothing_at_another_head_or_with_writes_off(tmp_path):
    shape = Shape(tmp_path)
    with pytest.raises(Refused, match="its head moved"):
        shape.forge(tmp_path, head=shape.x).update_echoes("wx/api", 22, shape.y, [GUIDE])
    with pytest.raises(WritesOff):
        shape.forge(tmp_path, writes=False).update_echoes("wx/api", 22, shape.y, [GUIDE])
    assert git(shape.remote, "rev-parse", "land/WX-22") == shape.y


def test_a_commit_that_also_changes_a_file_a_kept_commit_changes_stays(tmp_path):
    """A later runtime commit copies the guide again with a file that is no copy: that commit stays, and taking the
    first copy out would make its version of the guide again on another one, so the range stays as it is
    (adapters.gitwork `drop`)."""
    shape = Shape(tmp_path)
    later = commit(shape.work, CARRY, {GUIDE: "guide v3\n", "src/z.py": "z = 1\n"})

    def run(*args, input=None, env=None):
        return subprocess.run(["git", "-C", str(shape.work), *args], input=input, capture_output=True, text=True,
                              env=None if env is None else {**os.environ, **env})
    assert gitwork.drop(run, later, "main", [GUIDE]) == (later, [])


LINES = "one\ntwo\nthree\nfour\nfive\n"
THEN = LINES.replace("one", "ONE")                  # main's first change to the guide
NOW = THEN.replace("five", "FIVE")                  # main's tip: another hunk of it


class MergedShape(Shape):
    """The review's shape (STK-5115): base M0, main's M1 edits the guide; on the branch the builder's commit, the
    runtime's copy of the guide at M1, a merge of M1, the builder's next commit; main's tip M2 edits another hunk."""

    def __init__(self, tmp: Path) -> None:  # noqa: super-init-not-called - another history on Shape's remote
        self.remote = tmp / "remotes" / "wx" / "api"
        self.remote.mkdir(parents=True)
        git(self.remote, "init", "--quiet", "--bare")
        self.work = tmp / "work"
        subprocess.run([*GIT, "clone", "--quiet", str(self.remote), str(self.work)], check=True, capture_output=True)
        commit(self.work, "Seed", {"README.md": "readme\n", GUIDE: LINES})
        git(self.work, "push", "--quiet", "origin", "HEAD:refs/heads/main")
        git(self.work, "checkout", "--quiet", "-b", "land/WX-22")
        self.x = commit(self.work, "WX-22: x", {"src/x.py": "x = 1\n"})
        self.then = self.main(GUIDE, THEN)
        self.carry = commit(self.work, CARRY, {GUIDE: THEN})
        git(self.work, "merge", "--quiet", "--no-edit", self.then)
        self.y = commit(self.work, "WX-22: y", {"src/y.py": "y = 1\n"})
        git(self.work, "push", "--quiet", "origin", "land/WX-22")
        self.tip = self.main(GUIDE, NOW)


def test_a_copy_dropped_before_a_merge_of_main_keeps_what_the_merge_brought(tmp_path):
    """The Lander's call (runner.clones `without_echoes`, the base main's tip): the copy is taken out, and the merge
    made again brings main's M1 guide, so the head holds the guide as its merge-base with main does, and merging main
    puts back none of main's old lines (STK-5115's review: the head had M0's guide and merged cleanly to it)."""
    shape = MergedShape(tmp_path)

    def run(*args, input=None, env=None):
        return subprocess.run(["git", "-C", str(shape.work), *args], input=input, capture_output=True, text=True,
                              env=None if env is None else {**os.environ, **env})
    head, dropped = gitwork.drop(run, shape.y, "main", [GUIDE])
    assert dropped == [shape.carry] and shape.carry not in git(shape.work, "rev-list", head).split()
    assert git(shape.work, "show", f"{head}:{GUIDE}") + "\n" == THEN
    assert git(shape.work, "merge-base", head, "main") == shape.then
    tree = git(shape.work, "merge-tree", "--write-tree", head, "main")
    assert git(shape.work, "show", f"{tree}:{GUIDE}") + "\n" == NOW
    assert git(shape.work, "diff", "--name-only", "main", tree).split() == ["src/x.py", "src/y.py"]


@pytest.mark.parametrize("ours, theirs, made", [
    ("a", "b", "b"), ("b", "a", "b"), ("b", "b", "b"), (None, "a", None), ("a", None, None), ("b", "c", "conflict"),
], ids=["main changed it", "the branch changed it", "both alike", "branch removed", "main removed", "both differ"])
def test_a_merge_made_again_carries_each_file_taken_out_as_a_three_way_merge(ours, theirs, made):
    """`drop` carries each file taken out through a merge of main as git's three-way merge would from the merge-base's
    version ("a"), and takes nothing out when both sides changed it differently."""
    side = (lambda v: {} if v is None else {GUIDE: ("100644", v)})
    assert gitwork._three(side(ours), side("a"), side(theirs)) == (None if made == "conflict" else side(made))


def test_the_update_over_copies_keeps_what_a_merge_of_main_on_the_branch_brought(tmp_path):
    """The update over the review's shape: the commit before main's tip is merged in (`mine`) already holds the guide
    as main's M1 did, so the update's merge does not lean on setting each copy to the tip."""
    shape = MergedShape(tmp_path)
    got = shape.forge(tmp_path).update_echoes("wx/api", 22, shape.y, [GUIDE])
    head = got["sha"]
    assert got == {"state": "updated", "sha": head, "dropped": [shape.carry]}
    mine, tip = git(shape.remote, "rev-list", "--parents", "-n1", head).split()[1:]
    assert tip == shape.tip and shape.show(mine, GUIDE) == THEN and shape.show(head, GUIDE) == NOW
    assert git(shape.remote, "diff", "--name-only", shape.tip, head).split() == ["src/x.py", "src/y.py"]


# --- the Integrator: core.integrator `_update` -----------------------------------------------------------------------
class Echoing(Forge):
    """test_integrator_shipper.py's forge, with `update_echoes`: what it is asked, and what it answers (`echo`)."""
    capabilities = Forge.capabilities | {"update_echoes"}

    def __init__(self) -> None:
        super().__init__()
        self.asked: list[tuple[int, str, list[str]]] = []
        self.echo: dict = {"state": "updated", "sha": C, "dropped": ["e" * 40]}

    def update_echoes(self, repo, number, sha, echoes):
        if not self.writes:
            raise WritesOff("fake-git", "git")
        self.asked.append((number, sha, list(echoes)))
        return dict(self.echo)


def landed(pol, led, echoes: list[str]) -> None:
    """The Lander opened wx/api#22 at A, with the copies of main it found there (`landed_for.echoes`)."""
    c = {"ref": "wx/api#22", "repo": "wx/api", "number": 22, "sha": A, "title": "WX-22 work", "issue": "WX-22",
         "issue_from": "title"}
    row = integrator._land_row(c, pol, led, at(1))
    row.data["landed_for"] = {"role": "Lander", "head": A, "echoes": echoes}
    led.put(row)


def test_stk_5115_a_conflict_over_copies_of_main_alone_is_brought_up_to_date_and_its_new_head_waits(pol):
    board, forge, led = Builders(), Echoing(), SQLiteLedger()
    forge.pr(22, 1, A)
    landed(pol, led, [GUIDE])
    forge.refuse[A] = "Pull Request is not mergeable"
    forge.conflict[A] = [GUIDE]
    run_lander(pol, led, board, forge, 10)
    assert forge.asked == [(22, A, [GUIDE])] and board.woken == [] and forge.merged == []
    [t] = [x for x in led.transitions("git:wx/api#22") if x.rule == "integrator.updated"]
    assert t.reason == ("Brought up to date with its base at aaaaaaa for the Integrator, each copy of main's files at "
                        f"main's version ({GUIDE}), and its 1 commits that only copied them taken out: the new commit "
                        "needs its own merge check. An agent's change is brought up to date, or its conflict gets one "
                        "recovery job.")
    assert waits(led) == ("behind", "brought up to date: its new commit needs its own merge check")
    forge.push(22, 11, C)                                   # the head it pushed: its own merge check, then the merge
    run_lander(pol, led, board, forge, 12)
    assert forge.statuses[-1] == (C, "success") and forge.merged == [(22, C)]
    assert len(forge.asked) == 1 and board.woken == []


@pytest.mark.parametrize("echoes, answer, asked, files", [
    ([GUIDE], {"state": "conflict", "files": ["src/x.py"]}, True, "src/x.py"),
    ([], None, False, f"{GUIDE}, src/x.py"),
], ids=["a file that is no copy conflicts too", "no copies of main at its head"])
def test_a_conflict_over_a_file_that_is_no_copy_of_main_still_goes_to_the_builder(pol, echoes, answer, asked, files):
    board, forge, led = Builders(), Echoing(), SQLiteLedger()
    forge.pr(22, 1, A)
    landed(pol, led, echoes)
    forge.refuse[A] = "Pull Request is not mergeable"
    forge.conflict[A] = [GUIDE, "src/x.py"]
    forge.echo = answer
    run_lander(pol, led, board, forge, 10)
    assert bool(forge.asked) is asked and forge.merged == []
    assert [(ref, who) for ref, who, _ in board.woken] == [("WX-22", LANDER.id)]
    assert f"Changed on both sides: {files}." in [x.reason for x in led.transitions("git:wx/api#22")
                                                  if x.rule == "integrator.recovery"][0]


def test_the_copies_count_only_at_the_head_the_lander_landed(pol):
    led = SQLiteLedger()
    landed(pol, led, [GUIDE])
    row = led.get("git:wx/api#22")
    assert engine.echoes_at(row, A) == [GUIDE] and engine.echoes_at(row, C) == [] and engine.echoes_at(None, A) == []


# --- the Lander: core.lander `run_clones` ----------------------------------------------------------------------------
def lander_rules(tmp: Path) -> policy.PolicySet:
    """test_lander.py's rules: the default pack, with its Reviewer."""
    d = tmp / "rules"
    shutil.copytree(PACK, d)
    (d / "people.yml").write_text("owner: [ann]\nroles:\n  release: [ann]\n  go: [ann]\n  ship: [ann]\n"
                                  "agents: [Reviewer, claude]\naliases:\n  multica-agent:a-rev: Reviewer\n")
    (d / "agents").mkdir()
    (d / "agents" / "reviewer.md").write_text("---\nname: Reviewer\nrole: Reviews each change before it merges.\n"
                                              "---\nReview what you are asked.\n")
    return policy.load(d)


def test_stk_5115_a_commit_that_only_copies_main_drops_out_before_the_land(tmp_path):
    """test_lander.py's world: the builder's commit, then the runtime's copy of main's README as main had it before it
    changed it again. The Lander lands the passed commit less the copy, keeps where it came from, and marks the passed
    commit landed, so the head it made waits at the merge check for a review of its own."""
    pol, world, ledger = lander_rules(tmp_path), World(tmp_path), SQLiteLedger()
    engine.apply(filed(), pol, ledger)
    zone = ZoneClones(world, tmp_path)
    mine = zone.commit()
    for text in ("main, then\n", "main, now\n"):           # main changes the README twice
        world.commit("README.md", text)
        lander_git(world.work, "push", "--quiet", "origin", "HEAD:refs/heads/main")
    lander_git(zone.clone, "fetch", "--quiet", "origin")
    (zone.clone / "README.md").write_text("main, then\n")
    lander_git(zone.clone, "commit", "--quiet", "-am", CARRY)
    carry = lander_git(zone.clone, "rev-parse", "HEAD")
    sha = zone.commit(path="src/login/page.py", text="page = 1\n")    # the builder's commit after the copy
    f, lands = world.forge(), clones.Clones([zone.folder], tmp_path / "state" / "git" / "lands")
    engine.apply(passed(sha, 200), pol, ledger)
    got = lander.run_clones(f, lands, pol, ledger, LANDER_T0 + timedelta(minutes=210))
    assert (got.opened, got.refused, got.failed) == (1, 0, [])
    head = world.branch("land/WX-12")
    assert head not in (sha, None) and lander_git(world.remote, "rev-parse", f"{head}^") == mine
    assert lander_git(world.remote, "show", f"{head}:README.md") == "Wexby's api"      # as the branch had it
    assert lander_git(world.remote, "show", f"{head}:src/login/page.py") == "page = 1"
    assert lander_git(world.remote, "log", "-1", "--format=%s", head) == "wx-12: change src/login/page.py"
    row = ledger.get(f"git:{world.pulls[0]['html_url'].split('github.com/')[1].replace('/pull/', '#')}")
    assert {k: row.data["landed_for"][k] for k in ("head", "passed", "dropped", "echoes")} == {
        "head": head, "passed": sha, "dropped": [carry], "echoes": ["README.md"]}
    assert world.pulls[0]["head"]["sha"] == head
    [t] = [x for x in ledger.transitions(row.id) if x.rule == "lander.opened"]
    assert t.reason == (f"Opened wexby/api#31 from {sha[:7]} less its commits that only copy main's files "
                        f"({head[:7]}), the commit Reviewer passed.")
    assert ledger.marks(lander.MARK)[lander.mark("WX-12", "wexby/api")] == sha
    again = lander.run_clones(f, lands, pol, ledger, LANDER_T0 + timedelta(minutes=220))
    assert (again.opened, again.updated, again.refused) == (0, 0, 0)


def test_stk_5115_a_copy_taken_out_before_a_merge_of_main_lands_with_what_the_merge_brought(tmp_path):
    """The review's shape through the Lander: the builder's commit, the runtime's copy of main's README at M1, a merge
    of M1, the builder's next commit, and main's tip changing another hunk. The head it lands is without the copy and
    holds M1's README, as its merge-base with main does, so landing it puts back none of main's old lines."""
    pol, world, ledger = lander_rules(tmp_path), World(tmp_path), SQLiteLedger()
    engine.apply(filed(), pol, ledger)
    world.commit("README.md", LINES)
    lander_git(world.work, "push", "--quiet", "origin", "HEAD:refs/heads/main")
    zone = ZoneClones(world, tmp_path)
    mine = zone.commit()
    m1 = world.commit("README.md", THEN)
    lander_git(world.work, "push", "--quiet", "origin", "HEAD:refs/heads/main")
    lander_git(zone.clone, "fetch", "--quiet", "origin")
    (zone.clone / "README.md").write_text(THEN)
    lander_git(zone.clone, "commit", "--quiet", "-am", CARRY)
    carry = lander_git(zone.clone, "rev-parse", "HEAD")
    lander_git(zone.clone, "merge", "--quiet", "--no-edit", m1)
    sha = zone.commit(path="src/login/page.py", text="page = 1\n")
    world.commit("README.md", NOW)
    lander_git(world.work, "push", "--quiet", "origin", "HEAD:refs/heads/main")
    lander_git(zone.clone, "fetch", "--quiet", "origin")       # the Lander reads main as the clone last fetched it
    f, lands = world.forge(), clones.Clones([zone.folder], tmp_path / "state" / "git" / "lands")
    engine.apply(passed(sha, 200), pol, ledger)
    got = lander.run_clones(f, lands, pol, ledger, LANDER_T0 + timedelta(minutes=210))
    assert (got.opened, got.refused, got.failed) == (1, 0, [])
    head = world.branch("land/WX-12")
    row = ledger.get(f"git:{world.pulls[0]['html_url'].split('github.com/')[1].replace('/pull/', '#')}")
    assert row.data["landed_for"]["dropped"] == [carry] and row.data["landed_for"]["echoes"] == ["README.md"]
    assert carry not in lander_git(world.remote, "rev-list", head).split()
    assert lander_git(world.remote, "rev-list", "-n1", "--parents", f"{head}^").split()[1:] == [mine, m1]  # the merge
    assert lander_git(world.remote, "show", f"{head}:README.md") + "\n" == THEN
    assert lander_git(world.remote, "merge-base", head, "main") == m1
    tree = lander_git(world.remote, "merge-tree", "--write-tree", head, "main")
    assert lander_git(world.remote, "show", f"{tree}:README.md") + "\n" == NOW
