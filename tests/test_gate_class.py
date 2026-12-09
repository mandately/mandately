"""The merge gate's class (STK-3385), each case from a ledger or a board: a review and a go stand over a clean update
of the change (the control plane's gate/gatekeeper.py:992 `carry_review`, :1603 `restack_carries`, gate/facts.py:176
`go_carried`); a change is judged on what it changes against its base branch's tip, never on files that equal it
(STK-3403, STK-3405); a session's change to a held path waits for the owner's own go, the owner's session included
(STK-3406, STK-3408); a sub-issue is bound by its parents' consent (gatekeeper.py:1141 `consent_chain`); and, where a
team's rules say so, the go of the person who opened a change does not pass it (gatekeeper.py:2491 `evaluate_person`).
Through the watch on recorded-shape GitHub responses (test_merge_check.py's): no test touches the network."""
from __future__ import annotations

import shutil
from datetime import timedelta
from pathlib import Path

import pytest

from mandately.core import engine, gate, policy, review
from mandately.core.events import Actor, Event
from mandately.core.ledger import Row, SQLiteLedger
from fake_http import T0
from test_merge_check import A, B, C, M, PACK, REF, ROW, SESSIONS, Board as GoBoard, connect, every_path, judged
from test_review_check import ANN, REVIEWER, Board, rules, run

MERGE = "mandately/merge-check"


def files(repo, blobs: dict[str, str | None], patches: dict[str, str | None] | None = None) -> None:
    """The pull request's files as GitHub lists them, each with its blob at the head (None: removed there) and its
    patch: one line changed to the blob's name, unless `patches` gives the file's (None: GitHub gives none)."""
    repo.paths = list(blobs)
    given = patches or {}
    repo.fake.routes["/repos/wx/api/pulls/21/files"] = lambda q: [
        {"filename": p, "status": "modified" if s else "removed", "sha": s, "additions": 1,
         "patch": given[p] if p in given else f"@@ -1 +1 @@\n-a\n+{s}"} for p, s in blobs.items()]


def keeps(tmp_path: Path, line: str) -> policy.PolicySet:
    d = rules(tmp_path)
    (d / "classes.yml").write_text((d / "classes.yml").read_text() + line)
    return policy.load(d)


@pytest.fixture
def pol(tmp_path: Path) -> policy.PolicySet:
    return policy.load(rules(tmp_path))


# --- a review and a go stand over a clean update ----------------------------------------------------------------------
def test_a_review_stands_when_the_change_is_brought_up_to_date_and_its_own_files_did_not_move(pol):
    """mandately#231 (STK-3316), 2026-11-13: 9 updates of one land change and 10 reviews of it in 8.5 hours, each
    update a merge of main that left what it adds and removes as it was."""
    board, led = Board(), SQLiteLedger()
    repo, forge = connect()
    files(repo, {"src/search.py": "s1"})
    run(pol, led, board, repo, forge, 10)
    board.say(12, review.text(review.PASS, A, []), REVIEWER)
    run(pol, led, board, repo, forge, 15)
    assert repo.statuses()[-1][:2] == (A, "success") and len(board.woken) == 1

    repo.push(B)                                                # main merged in: the same files, the same content
    run(pol, led, board, repo, forge, 20)
    sha, state, line = repo.statuses()[-1]
    assert (sha, state) == (B, "success") and line.startswith("Reviewer passed it at aaaaaaa")
    assert len(board.woken) == 1                                # nobody is asked for a second review
    assert led.get(ROW).data["same"]["heads"] == [A, B]
    probe = Event("git", "pr.merged", T0 + timedelta(minutes=21), REF, Actor("dev", "dev", "person"),
                  {"repo": "wx/api", "number": 21, "issue": "WX-21", "paths": ["src/search.py"]}, id="m")
    assert engine.decide(probe, pol, led).verdict == "proceed"  # the engine reads it as the check does

    files(repo, {"src/search.py": "s2"})                        # its own file moved: the pass was for older code
    repo.push(C)
    run(pol, led, board, repo, forge, 25)
    assert repo.statuses()[-1] == (C, "pending", "Waits for a review from Reviewer at ccccccc.")
    assert [w[2].split("`")[1] for w in board.woken] == [A, C]


def test_stk_4594_a_rebuild_over_main_keeps_the_review_and_a_new_source_line_asks_again(tmp_path):
    """mandately#571 (STK-4503) at e9a8f7c5, "Merge main ...: the app rebuilt over both sides": outside its 107 built
    files the change was the one at b1ff2cc4. With classes.yml `built` naming them, the rebuilt head keeps the review;
    a head that also changes a source is reviewed again."""
    d = rules(tmp_path)
    (d / "classes.yml").write_text((d / "classes.yml").read_text() + "built:\n  - {name: app, "
                                   "paths: ['wx/api:src/app/*'], from: ['wx/api:src/ui/*'], build: make app, "
                                   "check: make check-app}\n")
    pol = policy.load(d)
    board, led = Board(), SQLiteLedger()
    repo, forge = connect()
    files(repo, {"src/ui/search.ts": "s1", "src/app/search-Ab12.js": "Ab12"})
    run(pol, led, board, repo, forge, 10)
    board.say(12, review.text(review.PASS, A, []), REVIEWER)
    run(pol, led, board, repo, forge, 15)
    assert repo.statuses()[-1][:2] == (A, "success") and len(board.woken) == 1
    files(repo, {"src/ui/search.ts": "s1", "src/app/search-Cd34.js": "Cd34"})    # main merged in, the app rebuilt
    repo.push(B)
    run(pol, led, board, repo, forge, 20)
    sha, state, line = repo.statuses()[-1]
    assert (sha, state) == (B, "success") and line.startswith("Reviewer passed it at aaaaaaa")
    assert len(board.woken) == 1                                # nobody is asked for a second review
    files(repo, {"src/ui/search.ts": "s2", "src/app/search-Ef56.js": "Ef56"})    # a source moved too
    repo.push(C)
    run(pol, led, board, repo, forge, 25)
    assert repo.statuses()[-1] == (C, "pending", "Waits for a review from Reviewer at ccccccc.")
    assert len(board.woken) == 2


# mandately#231's docs/rules/playbooks.md at 2133e5681 and at 9d865b4d4, the merge of main after it: main had added four
# lines higher up, so the file's blob and the hunk's place moved, and the change's own lines did not.
BEFORE = ("@@ -364,7 +364,8 @@ ship or an outside party\n a check of its own\n one more\n the line before\n"
          "-A check that fails asks once.\n+A check that fails asks the people who may release, once.\n+It never asks "
          "twice.\n the line after\n and on\n and on again")
AFTER = BEFORE.replace("@@ -364,7 +364,8 @@", "@@ -368,7 +368,8 @@").replace(" a check of its own", " a check main reworded")


def reviewed_then(pol, blob: str, patch: str | None, first: str | None = BEFORE):
    """A change reviewed at head A, then brought to head B with its file at `blob` and `patch`: the last status."""
    board, led = Board(), SQLiteLedger()
    repo, forge = connect()
    files(repo, {"docs/rules/playbooks.md": "p1"}, {"docs/rules/playbooks.md": first})
    run(pol, led, board, repo, forge, 10)
    board.say(12, review.text(review.PASS, A, []), REVIEWER)
    files(repo, {"docs/rules/playbooks.md": blob}, {"docs/rules/playbooks.md": patch})
    repo.push(B)
    run(pol, led, board, repo, forge, 20)
    return repo.statuses()[-1], board


# What a merge of main onto a reviewed change does to its review: a page main also touched, with the change's own
# lines untouched, keeps the review; a merge that moved the change's own lines, or the line beside them, asks again.
# Each row's patch replaces AFTER's own-lines hunk; the expected (sha, state), the status line (its start, all of it,
# or None: not read) and the count of wake-ups.
MERGE_OVER_REVIEW = (
    # mandately#231's 9 updates from main: 8 left what it adds and removes as it was, and 1 of the 9 left its files'
    # whole content as it was: main's other changes move the same pages. The review is of the change.
    ("a review stands when main changed the same file somewhere else", AFTER,
     (B, "success"), ("Reviewer passed it at aaaaaaa", "start"), 1),
    # mandately#217 at be1cf1035, "Merge main into agent/lander/stk-3227 (conflicts ...)": an agent resolved a
    # conflict in the line the change edits, so the head holds lines nobody reviewed.
    ("a merge that moved the change's own lines is reviewed again",
     AFTER.replace("+It never asks twice.", "+It asks once more."),
     (B, "pending"), ("Waits for a review from Reviewer at bbbbbbb.", "all"), 2),
    # mandately#225 at 9aa6b03b7: the same lines added and removed, beside another neighbour. A merge of main that
    # needed no hand leaves the neighbours alone, so this one was resolved by hand.
    ("a merge that moved the line next to the change is reviewed again",
     AFTER.replace(" the line before", " another line before"), (B, "pending"), None, 2),
)


@pytest.mark.parametrize("name, patch, want, says, woken", MERGE_OVER_REVIEW, ids=[row[0] for row in MERGE_OVER_REVIEW])
def test_a_merge_of_main_keeps_the_review_unless_it_moved_the_changes_own_lines(pol, name, patch, want, says, woken):
    (sha, state, line), board = reviewed_then(pol, "p2", patch)
    assert (sha, state) == want
    if says is not None:
        assert (line[:len(says[0])] if says[1] == "start" else line) == says[0]
    assert len(board.woken) == woken


def test_a_file_the_forge_gives_no_patch_for_counts_by_its_whole_content():
    """A binary, or a diff too long for the forge to give: nothing says which lines moved, so the file must be the
    same file (such a file waits for the owner's go besides, as the merge check cannot read it for keys)."""
    binary = {"path": "logo.png", "status": "modified", "sha": "p1", "patch": None}
    at = lambda **f: engine.change_of({"files": [{**binary, **f}], "paths": ["logo.png"]})  # noqa: E731
    assert at() == at() is not None
    assert at(sha="p2") != at()
    assert at(sha=None) is None


def test_the_fingerprint_reads_runs_with_their_neighbours_and_no_line_numbers():
    assert engine.lines_of(BEFORE) == engine.lines_of(AFTER) == [
        [" the line before", ["-A check that fails asks once.", "+A check that fails asks the people who may release, once.",
                              "+It never asks twice."], " the line after"]]
    end = "@@ -9,2 +9,2 @@\n kept\n-last\n\\ No newline at end of file\n+last"
    assert engine.lines_of(end) == [[" kept", ["-last", "\\ No newline at end of file", "+last"], None]]
    assert engine.lines_of(end) != engine.lines_of(end.replace("\n\\ No newline at end of file", ""))
    two = "@@ -1,3 +1,3 @@\n-a\n+b\n same\n@@ -40,2 +40,3 @@\n same\n+c"
    assert engine.lines_of(two) == [[None, ["-a", "+b"], " same"], [" same", ["+c"], None]]
    one = {"files": [{"path": "a.py", "status": "modified", "sha": "s1", "patch": BEFORE}], "paths": ["a.py"]}
    assert engine.change_of(one) == engine.change_of({**one, "files": [{**one["files"][0], "sha": "s2", "patch": AFTER}]})
    assert engine.change_of(one) != engine.change_of({**one, "files": [{**one["files"][0], "status": "added"}]})
    assert engine.change_of({"files": [{"path": "a.py", "status": "modified"}]}) is None
    assert engine.change_of({"files": []}) is None


def test_a_review_asked_for_before_the_update_is_not_asked_for_again_and_its_pass_counts_after_it(pol):
    board, led = Board(), SQLiteLedger()
    repo, forge = connect()
    files(repo, {"src/search.py": "s1"})
    run(pol, led, board, repo, forge, 10)                       # asked at A
    repo.push(B)
    run(pol, led, board, repo, forge, 12)                       # brought up to date while the Reviewer reads A
    assert repo.statuses()[-1][:2] == (B, "pending") and len(board.woken) == 1
    board.say(13, review.text(review.PASS, A, []), REVIEWER)    # the pass names the commit it was asked about
    run(pol, led, board, repo, forge, 15)
    assert repo.statuses()[-1][:2] == (B, "success")


def test_changes_at_the_older_head_still_stand_after_a_clean_update(pol):
    board, led = Board(), SQLiteLedger()
    repo, forge = connect()
    files(repo, {"src/search.py": "s1"})
    run(pol, led, board, repo, forge, 10)
    board.say(12, review.text(review.CHANGES, A, ["Rename it."]), REVIEWER)
    repo.push(B)
    run(pol, led, board, repo, forge, 15)
    assert repo.statuses()[-1][:2] == (B, "pending") and "asked for changes" in repo.statuses()[-1][2]
    assert len(board.woken) == 1                                # the same change: no second review of it


def test_a_persons_go_stands_over_a_clean_update_and_not_over_a_changed_file(tmp_path):
    """The control plane's `go_carried` (STK-2058: three gos each for one diff on STK-2007 and STK-2027)."""
    d = tmp_path / ".mandately"
    shutil.copytree(PACK, d)
    (d / "people.yml").write_text("owner: [ann]\nroles:\n  release: [ann]\n  go: [ann, bea]\n  ship: [ann]\n")
    pol = policy.load(d)
    board, led = GoBoard(), SQLiteLedger()                      # WX-21, class C: merges on a go
    repo, forge = connect()
    files(repo, {"src/search.py": "s1"})
    run(pol, led, board, repo, forge, 10)
    board.say(11, "go")
    run(pol, led, board, repo, forge, 12)
    assert repo.statuses()[-1][:2] == (A, "success")
    repo.push(B)
    run(pol, led, board, repo, forge, 20)
    assert repo.statuses()[-1][:2] == (B, "success") and "ann gave the go" in repo.statuses()[-1][2]
    files(repo, {"src/search.py": "s2"})
    repo.push(C)
    run(pol, led, board, repo, forge, 25)
    assert repo.statuses()[-1] == (C, "pending", "Waits for a go from ann or bea.")


def test_a_go_stands_over_the_first_update_of_a_change_the_lander_opened(tmp_path):
    """Two land changes on 2026-11-14 (mandately#274 one), read on the stack an hour after this class went live: the row
    the Lander opens holds the head commit and no time for it, so the run of heads began with no `since`, and the
    go given before the first update counted from the update's own time. Such a run began when the row opened."""
    d = tmp_path / ".mandately"
    shutil.copytree(PACK, d)
    (d / "people.yml").write_text("owner: [ann]\nroles:\n  release: [ann]\n  go: [ann, bea]\n  ship: [ann]\n")
    pol = policy.load(d)
    board, led = GoBoard(), SQLiteLedger()
    repo, forge = connect()
    files(repo, {"src/search.py": "s1"})
    run(pol, led, board, repo, forge, 10)
    row = led.get(ROW)
    del row.data["head_at"], row.data["same"]                   # as the Lander's row is: a head, and no time for it
    led.put(row)
    run(pol, led, board, repo, forge, 11)
    assert led.get(ROW).data["same"]["since"] == row.opened.isoformat()
    board.say(12, "go")
    repo.push(B)
    run(pol, led, board, repo, forge, 20)
    assert repo.statuses()[-1][:2] == (B, "success") and "ann gave the go" in repo.statuses()[-1][2]


def test_a_run_of_heads_kept_with_no_since_gets_the_time_its_row_opened():
    """The rows the first hour wrote on the stack: `since` is None and the run already holds two heads."""
    row = Row("git:wx/api#21", "land", "opened", T0, T0, data={
        "head_sha": B, "head_at": (T0 + timedelta(hours=1)).isoformat(),
        "same": {"own": "f1", "since": None, "heads": [A, B]}})
    assert engine.note_change(row, B, "f1") is True
    assert row.data["same"] == {"own": "f1", "since": T0.isoformat(), "heads": [A, B]}
    assert engine.note_change(row, B, "f1") is False
    assert engine.word_since(row, policy.load(PACK)) == T0


def test_a_head_the_run_holds_keeps_it_when_main_moves_its_fingerprint():
    """STK-4386, mandately#542 at cd0a02f9: main took files of the change as they are, so the same head read with
    another fingerprint. The commit is the same: it keeps the run, and the next update is compared with the new one."""
    since = (T0 + timedelta(minutes=5)).isoformat()
    row = Row("git:wx/api#21", "land", "opened", T0, T0, data={
        "head_sha": B, "head_at": (T0 + timedelta(hours=1)).isoformat(),
        "same": {"own": "f1", "since": since, "heads": [A, B]}})
    assert engine.note_change(row, B, None) is False             # the forge listed nothing this time
    assert engine.note_change(row, B, "f2") is True
    assert row.data["same"] == {"own": "f2", "since": since, "heads": [A, B]}
    assert engine.note_change(row, B, "f2") is False
    row.data["head_sha"] = C
    assert engine.note_change(row, C, "f2") is True             # an update that adds and removes the same
    assert row.data["same"] == {"own": "f2", "since": since, "heads": [A, B, C]}
    row.data["head_sha"] = "9" * 40
    assert engine.note_change(row, "9" * 40, "f3") is True      # a new head with new lines: a new run
    assert row.data["same"]["heads"] == ["9" * 40] and row.data["same"]["since"] == row.data["head_at"]


def test_update_keeps_names_what_stands_and_an_empty_list_keeps_nothing(tmp_path):
    assert policy.load(rules(tmp_path / "a")).update_keeps == ("review", "go")
    pol = keeps(tmp_path / "b", "update_keeps: []\n")
    board, led = Board(), SQLiteLedger()
    repo, forge = connect()
    files(repo, {"src/search.py": "s1"})
    run(pol, led, board, repo, forge, 10)
    board.say(12, review.text(review.PASS, A, []), REVIEWER)
    repo.push(B)
    run(pol, led, board, repo, forge, 20)
    assert repo.statuses()[-1][:2] == (B, "pending") and len(board.woken) == 2
    with pytest.raises(policy.PolicyError, match="update_keeps"):
        keeps(tmp_path / "c", "update_keeps: [reviews]\n")


def test_a_forge_that_names_no_blobs_carries_nothing(pol):
    board, led = Board(), SQLiteLedger()
    repo, forge = connect()                                     # the files route names paths only
    run(pol, led, board, repo, forge, 10)
    board.say(12, review.text(review.PASS, A, []), REVIEWER)
    repo.push(B)
    run(pol, led, board, repo, forge, 20)
    assert repo.statuses()[-1][:2] == (B, "pending") and "same" not in led.get(ROW).data


# --- judged on what it changes against its base branch's tip ----------------------------------------------------------
def behind(repo, head: str, on_main: dict[str, str | None]) -> None:
    """Main's tip is M, and since the change left it main changed `on_main` (path: its blob there, None: removed)."""
    repo.fake.routes.update({
        "/repos/wx/api/commits/main": {"sha": M, "parents": []},
        "/repos/wx/api/rules/branches/main": [],
        "/repos/wx/api/branches/main/protection/required_status_checks": {"contexts": [MERGE]},
        f"/repos/wx/api/compare/{head}...{M}": {"ahead_by": len(on_main) or 1, "files": [
            {"filename": p, "sha": s, "status": "modified" if s else "removed"} for p, s in on_main.items()]}})


@pytest.fixture
def scoped(tmp_path: Path) -> policy.PolicySet:
    """Class C merges on a go; WX-21's scope (`wx/api:src/*`) binds every path; `.mandately/*` needs the owner."""
    d = tmp_path / ".mandately"
    shutil.copytree(PACK, d)
    every_path(d)
    (d / "people.yml").write_text("owner: [ann]\nroles:\n  release: [ann]\n  go: [ann, bea]\n  ship: [ann]\n")
    (d / "sensitive.yml").write_text('go_paths: [".mandately/*"]\n')
    return policy.load(d)


def test_a_change_behind_main_is_not_refused_for_files_that_equal_mains_tip(scoped):
    """STK-3373, its land change at 000ecf51d against main e83387e03: 33 files in the forge's list, 16 of them another
    lineage's, equal to main's tip since that work merged, and a consent ask for 16 `scope:` lines."""
    board, led = GoBoard(), SQLiteLedger()
    repo, forge = connect()
    files(repo, {"src/search.py": "s1", "tools/box.sh": "t1", ".mandately/lifecycle.yml": "l1", "old/gone.py": None})
    behind(repo, A, {"tools/box.sh": "t1", ".mandately/lifecycle.yml": "l1", "old/gone.py": None, "docs/x.md": "d1"})
    run(scoped, led, board, repo, forge, 10)
    assert repo.statuses()[-1] == (A, "pending", "Waits for a go from ann or bea.")     # no consent failure, no owner
    assert not [r for r in led.rows(kind="ask") if "consent" in str(r.data.get("rule"))]


def test_a_path_that_differs_from_mains_tip_is_still_judged(scoped):
    board, led = GoBoard(), SQLiteLedger()
    repo, forge = connect()
    files(repo, {"src/search.py": "s1", "tools/box.sh": "t2", ".mandately/lifecycle.yml": "l1"})
    behind(repo, A, {"tools/box.sh": "t1", ".mandately/lifecycle.yml": "l1"})
    run(scoped, led, board, repo, forge, 10)
    assert repo.statuses()[-1] == (A, "failure", "Outside WX-21's consent: needs scope: wx/api:tools/box.sh.")

    files(repo, {"src/search.py": "s1", ".mandately/lifecycle.yml": "l2"})      # an owner's path that differs
    behind(repo, B, {".mandately/lifecycle.yml": "l1"})
    repo.push(B)
    board.said[0].data["consent_block"] += "\nscope: wx/api:.mandately/\\*"
    led2 = SQLiteLedger()
    run(scoped, led2, board, repo, forge, 10)
    assert repo.statuses()[-1][1:] == ("pending", "Waits for the owner's go from ann.")


def test_a_dropped_path_is_judged_again_once_main_moves_on(scoped):
    board, led = GoBoard(), SQLiteLedger()
    repo, forge = connect()
    files(repo, {"src/search.py": "s1", "tools/box.sh": "t1"})
    behind(repo, A, {"tools/box.sh": "t1"})
    run(scoped, led, board, repo, forge, 10)
    assert repo.statuses()[-1][:2] == (A, "pending")
    moved = "f" * 40                                            # main moves: the file differs from its tip now
    repo.fake.routes["/repos/wx/api/commits/main"] = {"sha": moved, "parents": [{"sha": M}]}
    repo.fake.routes[f"/repos/wx/api/compare/{A}...{moved}"] = {"ahead_by": 2, "files": [
        {"filename": "tools/box.sh", "sha": "t9", "status": "modified"}]}
    run(scoped, led, board, repo, forge, 12)
    assert repo.statuses()[-1][:2] == (A, "failure")


def test_a_clean_update_of_a_change_that_carried_mains_files_keeps_its_review(pol):
    """Its own files are the ones that differ from main's tip, before the update and after it."""
    board, led = Board(), SQLiteLedger()
    repo, forge = connect()
    files(repo, {"src/search.py": "s1", "tools/box.sh": "t1"})
    behind(repo, A, {"tools/box.sh": "t1"})
    run(pol, led, board, repo, forge, 10)
    board.say(12, review.text(review.PASS, A, []), REVIEWER)
    files(repo, {"src/search.py": "s1"})                        # up to date: main's file is no longer in its list
    behind(repo, B, {})
    repo.fake.routes[f"/repos/wx/api/compare/{B}...{M}"] = {"ahead_by": 0, "files": []}
    repo.push(B)
    run(pol, led, board, repo, forge, 20)
    assert repo.statuses()[-1][:2] == (B, "success")


def test_a_runtime_commit_of_mains_files_keeps_the_review_and_asks_no_owners_go(tmp_path):
    """STK-4049, STK-4028's e1f4e351b: a board runtime's commit copied 16 of main's files onto the branch, among them
    `.mandately/*`, a path that always needs the owner's go. Each equals main's tip, so none is the change's own: the
    review at the head before stands, nobody is asked for another, and the owner is asked for no go."""
    d = rules(tmp_path)
    (d / "sensitive.yml").write_text('go_paths: [".mandately/*"]\n')
    pol = policy.load(d)
    board, led = Board(), SQLiteLedger()
    repo, forge = connect()
    files(repo, {"src/search.py": "s1"})
    behind(repo, A, {".mandately/README.md": "r2"})            # main changed it since the change left main
    run(pol, led, board, repo, forge, 10)
    board.say(12, review.text(review.PASS, A, []), REVIEWER)
    run(pol, led, board, repo, forge, 15)
    assert repo.statuses()[-1][:2] == (A, "success") and len(board.woken) == 1

    files(repo, {"src/search.py": "s1", ".mandately/README.md": "r2"})     # the runtime's copy of main's file
    behind(repo, B, {".mandately/README.md": "r2"})
    repo.push(B)
    run(pol, led, board, repo, forge, 20)
    sha, state, line = repo.statuses()[-1]
    assert (sha, state) == (B, "success") and line.startswith("Reviewer passed it at aaaaaaa")
    assert len(board.woken) == 1 and led.get(ROW).data["same"]["heads"] == [A, B]

    files(repo, {"src/search.py": "s1", ".mandately/README.md": "r3"})     # one that differs from main's is its own
    behind(repo, C, {".mandately/README.md": "r2"})
    repo.push(C)
    run(pol, led, board, repo, forge, 25)
    sha, state, line = repo.statuses()[-1]
    assert (sha, state) == (C, "failure") and ".mandately/README.md" in line


# --- a session's change to a held path waits for the owner's own go ---------------------------------------------------
@pytest.fixture
def sessions(tmp_path: Path) -> policy.PolicySet:
    d = tmp_path / ".mandately"
    shutil.copytree(PACK, d)
    (d / "people.yml").write_text(SESSIONS)
    (d / "sensitive.yml").write_text('go_paths: [".mandately/*"]\n')
    return policy.load(d)


def test_the_owners_own_session_change_to_a_held_path_waits_for_his_go(sessions):
    """STK-3406: a rules change (`.mandately/agents/conductor.md`, `lander.md`) passed with "the owner, landed it from their own
    session": sessions push as the owner. The control plane's `owner_go_always` (policy/constitution.json:12)."""
    board, led = GoBoard(), SQLiteLedger()
    repo, forge = connect()
    repo.login = "ann"
    repo.push(A, [".mandately/agents/conductor.md", ".mandately/agents/lander.md"])
    run(sessions, led, board, repo, forge, 10)
    assert repo.statuses()[-1] == (A, "pending", "Waits for the owner's go from ann.")
    board.say(11, "go")
    run(sessions, led, board, repo, forge, 12)
    assert repo.statuses()[-1][:2] == (A, "success")
    push = Event("git", "push.main", T0, "wx/api@m1", Actor("ann", "ann", "agent"),
                 {"repo": "wx/api", "paths": [".mandately/people.yml"], "pushed_by": "ann"}, id="p")
    v = engine.decide(push, sessions, led)
    assert (v.verdict, v.needs) == ("ask", "owner")


def test_the_owners_session_change_to_paths_that_are_not_held_still_merges_on_ci_alone(sessions):
    board, led = GoBoard(), SQLiteLedger()
    repo, forge = connect()
    repo.login = "ann"
    repo.push(A, ["docs/a.md"])
    run(sessions, led, board, repo, forge, 10)
    assert repo.statuses()[-1][:2] == (A, "success") and judged(sessions, led, forge).title == "Session change by ann"


# --- a sub-issue is bound by its parents' consent ---------------------------------------------------------------------
class Family(GoBoard):
    """WX-20, with `scope: wx/api:src/*`, and its sub-issue WX-21, filed with no consent of its own."""

    def __init__(self) -> None:
        super().__init__()
        del self.said[0].data["consent_block"]
        self.said[0].data["parent"] = "WX-20"
        self.said.insert(0, Event("board", "issue.created", T0, "WX-20", ANN,
                                  {"status": "todo", "title": "Search, all of it", "labels": ["impact-c"],
                                   "consent_block": "scope: wx/api:src/\\*\nkeys: none"}, id="b:parent"))


def test_a_sub_issue_with_no_consent_is_bound_by_its_parents(scoped):
    """STK-3200: no consent on the item, so nothing bound its change, while its parent holds scope
    lines."""
    board, led = Family(), SQLiteLedger()
    repo, forge = connect()
    repo.push(A, ["src/search.py", "README.md"])
    run(scoped, led, board, repo, forge, 10)
    assert repo.statuses()[-1] == (A, "failure", "Outside WX-21's consent: needs scope: wx/api:README.md.")
    repo.push(B, ["src/search.py"])
    run(scoped, led, board, repo, forge, 12)
    assert repo.statuses()[-1][:2] == (B, "pending")


def test_consent_with_parent_off_leaves_a_sub_issue_to_its_own_consent(tmp_path, scoped):
    d = tmp_path / "off"
    shutil.copytree(tmp_path / ".mandately", d)
    (d / "classes.yml").write_text((d / "classes.yml").read_text() + "consent_with_parent: false\n")
    board, led = Family(), SQLiteLedger()
    repo, forge = connect()
    repo.push(A, ["src/search.py", "README.md"])
    run(policy.load(d), led, board, repo, forge, 10)
    assert repo.statuses()[-1][:2] == (A, "pending")


# --- the go of the person who opened a change -------------------------------------------------------------------------
def test_own_go_off_takes_a_go_from_a_second_person_only(tmp_path):
    """The control plane's person PR: "waits for a go from X (not the author) ... the author's own go does not count"
    (gate/gatekeeper.py:2543). On in the default pack, where one person may be the whole team."""
    d = tmp_path / ".mandately"
    shutil.copytree(PACK, d)
    (d / "people.yml").write_text("owner: [ann]\nroles:\n  release: [ann]\n  go: [ann, bea]\n  ship: [ann]\n")
    assert policy.load(d).own_go is True
    (d / "classes.yml").write_text((d / "classes.yml").read_text() + "own_go: false\n")
    pol = policy.load(d)
    board, led = GoBoard(), SQLiteLedger()
    repo, forge = connect()
    repo.login = "bea"
    run(pol, led, board, repo, forge, 10)
    board.said.append(Event("board", "issue.comment", T0 + timedelta(minutes=11), "WX-21",
                            Actor("bea", "Bea"), {"text": "go"}, id="b:bea"))
    run(pol, led, board, repo, forge, 12)
    assert repo.statuses()[-1] == (A, "pending", "Waits for a go from ann.")
    assert "bea opened it" in judged(pol, led, forge).summary
    board.say(13, "go")                                         # ann, a second person
    run(pol, led, board, repo, forge, 15)
    assert repo.statuses()[-1][:2] == (A, "success")
