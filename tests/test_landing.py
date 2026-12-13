"""Every merge is recorded on the work it is for (STK-3409): an item whose change merged leaves the state where it
waited for its review, closes once nothing under it is open, and lets what comes `after` it start. Each case is one
the operating team's ledger holds, replayed against a board and a forge in memory."""
from __future__ import annotations

import json
import shutil
from dataclasses import replace
from datetime import timedelta
from pathlib import Path

import pytest

from mandately.adapters.base import WritesOff
from mandately.core import checks, closing, engine, lander, old_rules
from mandately.core.events import Actor, Event
from mandately.core.roles import Role
from mandately.core.ledger import SQLiteLedger, Transition
from mandately.core.policy import PolicyError, load
from mandately.runner import clones
from test_closing import AGENT, ANN, MANDATELY, PACKS, Board, Forge, change, closes, ev, filed, item, mins, plan, run
from conftest import FakeBoard, FakeForge

MERGED = ("    in_review: {owner: reviewer, timeout_h: 1}\n"
          "    merged: {owner: team}\n")


# The default pack's ask issue (lifecycle.yml `asks.metadata`): the board here closes issues (`issues`) but files
# none, so its rules mark no ask issue and each ask is a comment on its work.
ASK_ISSUE = "  metadata: {ledger_kind: ask}\n"


def rules(tmp_path: Path, merged: bool = True, landing: str | None = None):
    """The default pack; with `merged`, a request has a `merged` state a merged change moves it to, and its review
    wait has a time limit of 1 hour; `landing` replaces the pack's `landing:` block."""
    d = tmp_path / ".mandately"
    shutil.copytree(PACKS / "default", d)
    (d / "people.yml").write_text(f"owner: [{ANN.id}]\nroles:\n  release: [{ANN.id}]\n  go: [{ANN.id}]\n"
                                  f"  ship: [{ANN.id}]\nagents: [agent-claude, {MANDATELY.id}]\n")
    text = (d / "lifecycle.yml").read_text()
    text = text.replace(ASK_ISSUE, "", 1)              # its board files no ask issue
    if merged:
        text = text.replace("  done: done ", "  merged: merged\n  done: done ", 1)
        text = text.replace("    in_review: {owner: reviewer, category: started}\n", MERGED, 1)
    if landing is not None:
        head, _, rest = text.partition("\nlanding:\n")
        tail = rest[rest.index("\n\n"):] if "\n\n" in rest else ""
        text = f"{head}\n{landing}{tail}"
    (d / "lifecycle.yml").write_text(text)
    return load(d)


@pytest.fixture
def pol(tmp_path: Path):
    return rules(tmp_path)


def records(led, ref: str, rule: str) -> list:
    return [t for t in led.transitions(f"board:{ref}") if t.rule == rule]


def in_review(n: float, key: str) -> list:
    return [ev("issue.status", n, f"b-{key}", key, who=AGENT, **{"from": "todo", "to": "in_progress"}),
            ev("issue.status", n + 1, f"r-{key}", key, who=AGENT, **{"from": "in_progress", "to": "in_review"})]


def test_stk_3195_an_item_its_parents_plan_does_not_list_closes_on_its_merge_and_what_comes_after_it_starts(pol):
    """STK-3195 (its change #1485, merged 2026-11-13 11:38Z): an item filed under STK-3191 before its plan, which lists
    only STK-3254. Its merge was read onto the change's row and the item stayed in `built` until a person closed it;
    STK-3251, STK-3197 and STK-3198, each `after` it, never started. The control plane closed a build when its own
    change landed, whatever its parent's plan (policy/lifecycle.yml `{kinds: [build], state: landed, after: 0}`)."""
    tl = [ev("issue.created", 0, "r1", "WX-1", status="in_progress", impact="D", title="The own PDF"),
          item(1, "WX-9", "WX-1"), item(2, "WX-7", "WX-1"), plan(3, "WX-1", "WX-7"),
          ev("issue.created", 4, "i-10", "WX-10", status="todo", impact="D", parent="WX-1", title="Item WX-10",
             metadata={"after": "WX-9"}),
          *in_review(5, "WX-9")]
    board, forge = Board(tl), Forge(change(85, "WX-9", 10, 40))
    led = SQLiteLedger()
    run(pol, led, board, forge, 30, first=True)
    today = mins(30).date().isoformat()
    assert checks.wait_of(led.get("board:WX-10"), pol, led, today).issues == ("WX-9",)
    r = run(pol, led, board, forge, 45)
    assert r.landed == ["WX-9"] and board.moved == ["WX-9"]
    (t,) = closes(led, "WX-9")
    assert t.rule == "close.landed" and t.to_state == "done"
    assert checks.wait_of(led.get("board:WX-10"), pol, led, today) is None      # its `after` closed: it may start
    assert led.get("board:WX-1").closed is None                                 # the request closes by its items


def test_stk_3228_a_merged_item_a_persons_step_holds_leaves_review_and_says_what_it_waits_on(pol):
    """STK-3228 (its change #223, merged 2026-11-12 23:24Z) and STK-3194 (its change #1471): each had a person's step open
    under it (STK-3324, STK-3223), so neither closed. Each sat in `built`, the review's state, and its time limit asked
    the reviewer hours after the merge. The control plane moved the row to `merged` (policy/lifecycle.yml:160) and
    recorded why it was not done, once per merge and reason (gate/gatekeeper.py:3188 `settle_merged`, `not_done`)."""
    tl = [*filed("WX-7", "WX-8"), *in_review(6, "WX-7"), *in_review(6, "WX-8"),
          ev("step.opened", 8, "s1", "WX-4", step_id="WX-4", request="WX-7", person=ANN.id, what="Run the check")]
    board, forge = Board(tl), Forge(change(23, "WX-7", 10, 20))
    led = SQLiteLedger()
    run(pol, led, board, forge, 15, first=True)
    assert led.get("board:WX-7").state == "in_review"
    r = run(pol, led, board, forge, 25)
    row = led.get("board:WX-7")
    assert (row.state, row.closed, r.landed) == ("merged", None, [])
    (moved,) = records(led, "WX-7", "close.merged")
    assert (moved.from_state, moved.to_state) == ("in_review", "merged")
    assert moved.reason == "Its change wexby/api#23 merged as 0000023. Moved to `merged`: it no longer waits for a review."
    (held,) = records(led, "WX-7", "close.held")
    assert held.reason == "Not closed after wexby/api#23 merged: WX-4 is open."
    for n in (60, 120, 300):                             # hours on: recorded once, and the review's limit asks nobody
        run(pol, led, board, forge, n)
    assert len(records(led, "WX-7", "close.held")) == 1 and len(records(led, "WX-7", "close.merged")) == 1
    assert not [t for t in led.transitions("board:WX-7") if t.rule.startswith("timeout.")]
    assert [t for t in led.transitions("board:WX-8") if t.rule.startswith("timeout.")]     # WX-8 does wait for one
    tl.append(ev("step.closed", 310, "s2", "WX-4", step_id="WX-4", request="WX-7", result="ok"))
    r = run(pol, led, board, forge, 320)
    assert r.landed[:1] == ["WX-7"]
    (t,) = closes(led, "WX-7")
    assert (t.from_state, t.to_state, t.rule) == ("merged", "done", "close.landed")


def test_a_merge_read_in_the_pass_its_review_limit_runs_out_asks_nobody(pol):
    """The merge is recorded before the time limits are read: STK-3194's `built` ask came 46 minutes after its merge."""
    tl = [*filed("WX-7", "WX-8"), *in_review(6, "WX-7"),
          ev("step.opened", 8, "s1", "WX-4", step_id="WX-4", request="WX-7", person=ANN.id, what="Run the check")]
    board, forge = Board(tl), Forge(change(23, "WX-7", 10, 80))
    led = SQLiteLedger()
    run(pol, led, board, forge, 15, first=True)
    run(pol, led, board, forge, 85)                      # 78 minutes in review, past its hour, and merged at 80
    assert led.get("board:WX-7").state == "merged"
    assert not [t for t in led.transitions("board:WX-7") if t.rule.startswith("timeout.")]


def test_a_merged_item_sent_back_is_not_moved_again_by_the_same_merge(pol):
    """The control plane's merged -> building on a send-back of the open half (policy/lifecycle.yml:168): the merge
    that moved the row once never moves it back."""
    tl = [*filed("WX-7"), *in_review(6, "WX-7"),
          ev("step.opened", 8, "s1", "WX-4", step_id="WX-4", request="WX-7", person=ANN.id, what="Run the check")]
    board, forge = Board(tl), Forge(change(23, "WX-7", 10, 20))
    led = SQLiteLedger()
    run(pol, led, board, forge, 15, first=True)
    run(pol, led, board, forge, 25)
    assert led.get("board:WX-7").state == "merged"
    tl.append(ev("issue.status", 30, "back", "WX-7", **{"from": "in_review", "to": "in_progress"}))
    for n in (35, 90):
        run(pol, led, board, forge, n)
    assert led.get("board:WX-7").state == "in_progress" and len(records(led, "WX-7", "close.merged")) == 1


def test_work_in_a_state_the_merged_row_does_not_move_from_stays_there(tmp_path):
    """The control plane moved a row to `merged` from its released states on, never from `filed`
    (policy/lifecycle.yml:144-147): a request still in the backlog that a merged change names keeps its state."""
    pol = rules(tmp_path)
    d = tmp_path / ".mandately" / "lifecycle.yml"
    d.write_text(d.read_text().replace("  merged: merged\n", "  merged: {to: merged, from: [in_progress, in_review]}\n"))
    pol = load(tmp_path / ".mandately")
    assert (pol.merged_to, pol.merged_from) == ({"request": "merged"}, {"request": ("in_progress", "in_review")})
    tl = [ev("issue.created", 0, "r1", "WX-1", status="backlog", impact="D", title="The export"),
          item(1, "WX-7", "WX-1"), *filed("WX-8")[1:], *in_review(6, "WX-8"),
          ev("step.opened", 8, "s1", "WX-4", step_id="WX-4", request="WX-8", person=ANN.id, what="Run the check")]
    board, forge = Board(tl), Forge(change(23, "WX-1", 10, 20) + change(24, "WX-8", 10, 20))
    led = SQLiteLedger()
    run(pol, led, board, forge, 15, first=True)
    run(pol, led, board, forge, 25)
    assert led.get("board:WX-1").state == "backlog" and not records(led, "WX-1", "close.merged")
    assert len(records(led, "WX-1", "close.held")) == 1
    assert led.get("board:WX-8").state == "merged"


def test_without_a_merged_state_the_item_stays_where_it_is_and_still_says_what_it_waits_on(tmp_path):
    pol = rules(tmp_path, merged=False)
    tl = [*filed("WX-7"), *in_review(6, "WX-7"),
          ev("step.opened", 8, "s1", "WX-4", step_id="WX-4", request="WX-7", person=ANN.id, what="Run the check")]
    board, forge = Board(tl), Forge(change(23, "WX-7", 10, 20))
    led = SQLiteLedger()
    run(pol, led, board, forge, 15, first=True)
    run(pol, led, board, forge, 25)
    assert led.get("board:WX-7").state == "in_review" and not records(led, "WX-7", "close.merged")
    assert [t.reason for t in records(led, "WX-7", "close.held")] == [
        "Not closed after wexby/api#23 merged: WX-4 is open."]


@pytest.mark.parametrize("mark", ["true", "land/wx-20"])
def test_more_lands_holds_the_close_until_the_second_change_lands(pol, mark):
    """The control plane's `more_lands` (cp/lineage.py:667; STK-3131 and STK-3154 on 2026-11-10, "First of two
    lands"): the Conductor's mark that another change lands later holds the close and the record that the set is whole
    (`pair_landed`, gate/gatekeeper.py:3257). A mark that names a branch which is not the item's own, or any other
    word, holds until it is taken off; the item's own land branch, until a change on it merged."""
    tl = [*filed("WX-7"), *in_review(6, "WX-7"),
          ev("issue.edited", 9, "m1", "WX-7", metadata={"more_lands": mark})]
    fl = change(31, "WX-7", 10, 20)
    board, forge = Board(tl), Forge(fl)
    led = SQLiteLedger()
    run(pol, led, board, forge, 15, first=True)
    r = run(pol, led, board, forge, 25)
    assert r.landed == [] and led.get("board:WX-7").state == "merged"
    assert [t.reason for t in records(led, "WX-7", "close.held")] == [
        "Not closed after wexby/api#31 merged: its `more_lands` mark says another change lands later."]
    assert not records(led, "WX-7", "close.complete")
    fl += change(32, "WX-7", 30, 40)
    run(pol, led, board, forge, 45)
    assert led.get("board:WX-7").closed is None          # the second change merged; the mark still stands
    tl.append(ev("issue.edited", 50, "m2", "WX-7", metadata={}))
    r = run(pol, led, board, forge, 55)
    assert r.landed[:1] == ["WX-7"]
    (whole,) = records(led, "WX-7", "close.complete")
    assert whole.reason == "Every change for it is on main: wexby/api#31, wexby/api#32."


def test_more_lands_naming_the_items_own_land_branch_clears_when_a_change_on_it_merges(pol):
    tl = [*filed("WX-7"), *in_review(6, "WX-7"),
          ev("issue.edited", 9, "m1", "WX-7", metadata={"more_lands": "land/WX-7"})]
    first = change(31, "WX-7", 10, 20)
    board, forge = Board(tl), Forge(first)
    led = SQLiteLedger()
    run(pol, led, board, forge, 15, first=True)
    assert run(pol, led, board, forge, 25).landed == []
    second = change(32, "WX-7", 30, 40)
    for e in second:
        e.data["branch"] = "land/wx-7"
    forge.held += second
    assert run(pol, led, board, forge, 45).landed[:1] == ["WX-7"]


def test_a_set_recorded_whole_is_voided_when_more_lands_is_marked_after(pol):
    """gate/gatekeeper.py:3257 `settle_pair_fact`: a fact recorded before the mark was set was recorded too early, and
    is voided (`pair_voided`, STK-1796: STK-1438's first land)."""
    tl = [*filed("WX-7"), *in_review(6, "WX-7"),
          ev("step.opened", 8, "s1", "WX-4", step_id="WX-4", request="WX-7", person=ANN.id, what="Run the check")]
    board, forge = Board(tl), Forge(change(31, "WX-7", 10, 20))
    led = SQLiteLedger()
    run(pol, led, board, forge, 15, first=True)
    run(pol, led, board, forge, 25)
    assert len(records(led, "WX-7", "close.complete")) == 1
    tl.append(ev("issue.edited", 30, "m1", "WX-7", metadata={"more_lands": "true"}))
    run(pol, led, board, forge, 35)
    (void,) = records(led, "WX-7", "close.voided")
    assert void.reason == ("Not whole after all: its `more_lands` mark says another change lands later. The record "
                           "that every change for it is on main no longer stands.")
    tl.append(ev("issue.edited", 40, "m2", "WX-7", metadata={}))
    run(pol, led, board, forge, 45)
    assert len(records(led, "WX-7", "close.complete")) == 2


def passed(led, ref: str, sha: str, n: float, word: str = "pass", repo: str | None = None) -> None:
    """A review kept on the issue's row, as core.engine `_take_review` keeps it; `repo`: where the Lander found it."""
    row = led.get(f"board:{ref}")
    row.data.setdefault("reviews", []).append({"sha": sha, "word": word, "name": "Reviewer", "by": "agent-reviewer",
                                               "at": mins(n).isoformat(), "event": f"rv-{sha[:6]}-{n}"})
    if repo is not None:
        row.data.setdefault(lander.REPOS, {})[sha] = repo
    led.put(row)


def test_stk_3318_a_commit_passed_in_a_second_repository_holds_the_close_until_it_lands(pol):
    """STK-3318: the Conductor passed `bd5996d2` in one repository at 02:11Z and `5abe5a25` in a second later. The
    second's change #233 merged, STK-3318 and its request STK-3290 closed, and the first commit was never landed
    (STK-3375). The control
    plane held `landed` while a repository its approval named had no merged land (cp/lands.py:259 `unlanded`,
    gate/gatekeeper.py:3232 "the land set is not complete")."""
    a, b = "a" * 40, "b" * 40
    tl = [*filed("WX-7"), *in_review(6, "WX-7")]
    fl = change(33, "WX-7", 12, 20)
    for e in fl:
        e.data["head_sha"] = b
    board, forge = Board(tl), Forge(fl)
    led = SQLiteLedger()
    run(pol, led, board, forge, 9, first=True)
    passed(led, "WX-7", a, 10, repo="wexby/web")         # the Lander found it in wexby/web, and it was not landed
    passed(led, "WX-7", b, 11)                           # in wexby/api: wexby/api#33's head
    r = run(pol, led, board, forge, 25)
    assert r.landed == [] and led.get("board:WX-7").state == "merged"
    assert [t.reason for t in records(led, "WX-7", "close.held")] == [
        "Not closed after wexby/api#33 merged: aaaaaaa passed and is not landed in wexby/web."]
    assert not records(led, "WX-7", "close.complete")
    led.set_mark(lander.mark("WX-7", "wexby/web"), a)    # the Lander landed it as wexby/web#5
    forge.held += [replace(e, ref="wexby/web#5", data={**e.data, "repo": "wexby/web", "head_sha": a})
                   for e in change(5, "WX-7", 30, 40)]
    assert run(pol, led, board, forge, 35).landed == []  # open: its change holds it now
    passed(led, "WX-7", "d" * 40, 36)                    # a pass no Lander has looked up yet holds it too
    assert run(pol, led, board, forge, 45).landed == []
    assert closing.owed(led.get("board:WX-7"), closing._Index(pol, led)) == ["ddddddd passed and is not landed"]
    passed(led, "WX-7", "e" * 40, 46, word="changes")    # and a later review replaces it
    assert run(pol, led, board, forge, 50).landed[:1] == ["WX-7"]


def test_a_later_review_in_the_same_repository_owes_nothing_for_the_one_before_it(pol):
    """A `changes` after a pass in one repository cancels that pass; a pass in another repository never does."""
    a, a2, b = "a" * 40, "c" * 40, "b" * 40
    tl = [*filed("WX-7"), *in_review(6, "WX-7")]
    fl = change(33, "WX-7", 12, 20)
    for e in fl:
        e.data["head_sha"] = b
    board, forge = Board(tl), Forge(fl)
    led = SQLiteLedger()
    run(pol, led, board, forge, 9, first=True)
    passed(led, "WX-7", a, 10, repo="wexby/web")
    passed(led, "WX-7", b, 11)
    passed(led, "WX-7", a2, 12, word="changes", repo="wexby/web")
    assert run(pol, led, board, forge, 25).landed[:1] == ["WX-7"]


class Lands(FakeForge):
    """A forge that lands, in memory: each land is a pull request of its repository on the issue's land branch."""
    name, writes, capabilities = "memory", True, frozenset({"land"})

    def __init__(self, repos: list[str]) -> None:
        self.repos, self.landed = repos, []

    def land(self, repo, issue, sha, source, title, body):
        was = [x for x in self.landed if x[:2] == (repo, issue)]
        self.landed.append((repo, issue, sha))
        n = 1 + list(dict.fromkeys(x[0] for x in self.landed)).index(repo)     # numbered as first landed
        state = "reopened" if (repo, issue, sha) in was else "updated" if was else "opened"
        return {"state": state, "ref": f"{repo}#{n}", "number": n, "branch": f"land/{issue}"}


class Zones:
    """The zones' clones, in memory: which repository holds each commit."""

    def __init__(self, where: dict[str, str]) -> None:
        self.where, self.asked = where, []

    def __bool__(self) -> bool:
        return True

    def find(self, issue, sha, repos):
        self.asked.append(sha)
        repo = self.where.get(sha)
        if repo is None:
            return clones.Found(branches=["agent/lander/wx-7"])
        return clones.Found(repo=repo, source=Path("/nowhere"), branch="agent/lander/wx-7")

    def strays(self, found, sha, covers):
        return []                       # no runtime commit carries anything here (test_strays.py)


def reviewed(pol, *reviews: tuple) -> SQLiteLedger:
    led = SQLiteLedger()
    board = Board(filed("WX-7"))
    run(pol, led, board, Forge([]), 5, first=True)
    for sha, n, word in reviews:
        passed(led, "WX-7", sha, n, word)
    return led


def test_stk_3318_the_lander_lands_the_latest_pass_of_each_repository(pol):
    """core.lander took the newest review of an issue whatever its repository, so the pass in the second repository
    replaced the first, which was dropped without a word. The control plane landed each repository its approval named
    (cp/steps/land.py, the approval's `parts`; cp/lands.py:306 `missing_lands`)."""
    a, b = "a" * 40, "b" * 40
    led = reviewed(pol, (a, 10, "pass"), (b, 11, "pass"))
    forge, zones = Lands(["wexby/api", "wexby/web"]), Zones({a: "wexby/web", b: "wexby/api"})
    res = lander.run_clones(forge, zones, pol, led, mins(20))
    assert sorted(forge.landed) == [("wexby/api", "WX-7", b), ("wexby/web", "WX-7", a)] and res.opened == 2
    assert led.marks(lander.MARK) == {"landed:WX-7:wexby/api": b, "landed:WX-7:wexby/web": a}
    assert led.get("board:WX-7").data[lander.REPOS] == {a: "wexby/web", b: "wexby/api"}
    res = lander.run_clones(forge, zones, pol, led, mins(21))
    assert len(forge.landed) == 2 and (res.opened, res.updated, res.refused) == (0, 0, 0)
    assert len(zones.asked) == 2                         # each commit's repository is read once


def test_a_changes_in_one_repository_cancels_its_pass_and_never_the_other_repositorys(pol):
    a, a2, b = "a" * 40, "c" * 40, "b" * 40
    led = reviewed(pol, (a, 10, "pass"), (b, 11, "pass"), (a2, 12, "changes"))
    forge = Lands(["wexby/api", "wexby/web"])
    lander.run_clones(forge, Zones({a: "wexby/web", a2: "wexby/web", b: "wexby/api"}), pol, led, mins(20))
    assert forge.landed == [("wexby/api", "WX-7", b)]


def ended(led, ref: str, state: str, by: Actor = Actor("wexby-bot[bot]", "wexby-bot[bot]", "bot")) -> None:
    """The change `ref` ended in `state` (merged or closed) by `by`, as its event records it."""
    row = led.get(f"git:{ref}")
    was, row.state, row.closed = row.state, state, mins(25)
    led.put(row)
    led.record(Transition(row.id, mins(25), state, by.id, by.type, from_state=was, event=f"{ref}:{state}",
                          verdict="record", rule="", reason=""))


@pytest.mark.parametrize("merged, on_main, person", [(True, False, False), (True, True, False), (False, False, False),
                                                     (True, False, True)])
def test_stk_2237_a_land_closed_unmerged_in_a_merged_set_is_landed_again_once_at_its_close(pol, merged, on_main,
                                                                                          person):
    """The control plane looked again once, at the close, at a land PR of a merged set closed unmerged whose repository
    its approval named with no merged land, no `on_main` and no other land PR open (cp/steps/land.py:333-345 `recheck`,
    :821-824, STK-2237: STK-2037's api land PR #134 closed at 17:46, superseded, and nothing looked again): it landed
    it again, or noted that main carried it, else asked. Mandately woke the Conductor alone. The Lander lands the same
    commit again here: the forge reopens its pull request; a commit main has already is a note that wakes nobody. A
    change closed while nothing of the issue merged is left to the `closed` row, as the control plane left it (its
    `gated` stall, policy/lifecycle.yml:543), and so is one a person closed: new, the control plane read no closer."""
    a, b = "a" * 40, "b" * 40
    led = reviewed(pol, (a, 10, "pass"), (b, 11, "pass"))
    forge, zones = Lands(["wexby/api", "wexby/web"]), Zones({a: "wexby/web", b: "wexby/api"})
    lander.run_clones(forge, zones, pol, led, mins(20))
    ended(led, "wexby/api#2", "merged" if merged else "closed")
    ended(led, "wexby/web#1", "closed", *([ANN] if person else []))     # a person's close stands (new)
    if on_main:
        zones.find = lambda issue, sha, repos: clones.Found(repo="wexby/web", on_main=True)
    res = lander.run_clones(forge, zones, pol, led, mins(30))
    lander.run_clones(forge, zones, pol, led, mins(31))                 # once
    again = [x for x in forge.landed[2:]]
    relanded = merged and not on_main and not person
    assert again == ([("wexby/web", "WX-7", a)] if relanded else [])
    row = led.get("git:wexby/web#1")
    if relanded:
        assert res.opened == 1 and (row.state, row.closed) == ("open", None)
        (t,) = [t for t in led.transitions(row.id) if t.rule == "lander.reopened"]
        assert t.reason == f"Reopened wexby/web#1 at {a[:7]}, the commit Reviewer passed: it closed unmerged while " \
            "another change of WX-7 merged."
    else:
        assert row.state == "closed"
    refused = [t.reason for t in led.transitions("board:WX-7") if t.rule == "lander.refused"]
    assert refused == ([f"Reviewer passed {a[:7]}, which main has already, so there is nothing to land. Nothing else "
                        "of WX-7 lands either: pass it with `lands: none`, which closes it."] if on_main else [])


def closed_set(pol, by: Actor | None = None, on_main: bool = False):
    """WX-7's merged set: its api change merged and its web change at `a` closed unmerged (by `by`, a bot without it)."""
    a, b = "a" * 40, "b" * 40
    led = reviewed(pol, (a, 10, "pass"), (b, 11, "pass"))
    forge, zones = Lands(["wexby/api", "wexby/web"]), Zones({a: "wexby/web", b: "wexby/api"})
    lander.run_clones(forge, zones, pol, led, mins(20))
    ended(led, "wexby/api#2", "merged")
    ended(led, "wexby/web#1", "closed", *([by] if by else []))
    if on_main:
        zones.find = lambda issue, sha, repos: clones.Found(repo="wexby/web", on_main=True)
    return led, forge, zones


@pytest.mark.parametrize("by, holds", [(None, True), (ANN, False)])
def test_stk_3280_the_closed_rows_wake_waits_while_the_lander_lands_the_change_again(tmp_path, by, holds):
    """One notice, not two: a change the Lander lands again at its close (`relands`) is the hold `lands_again`, which a
    `closed` row names in its `unless`, before the Lander's pass and after it; a person's close is none, and the row
    wakes the Conductor on it as before."""
    from mandately.core import reactions
    pol = rules(tmp_path)
    d = tmp_path / ".mandately" / "lifecycle.yml"
    d.write_text(d.read_text().replace("\nreactions:\n", "\nreactions:\n  closed: {when: [state_entered, kind is land, "
                                       "state is closed, not lands_again], then: wake Conductor, why: a change closed "
                                       "unmerged, within_h: 24}\n", 1))
    pol = load(tmp_path / ".mandately")
    led, forge, zones = closed_set(pol, by)
    row = led.get("git:wexby/web#1")
    for n in (26, 31):                                  # read before the Lander's pass, and after it
        got = reactions.standing(row, ("lands_again",), reactions.reading(pol, led, mins(n)))
        assert got == ("the Lander lands it again" if holds else None)
        lander.run_clones(forge, zones, pol, led, mins(n))


@pytest.mark.parametrize("by, on_main, owed", [(None, False, True), (ANN, False, True), (None, True, False)])
def test_stk_3280_a_passed_commit_whose_change_closed_unmerged_holds_the_close_until_it_lands(pol, by, on_main, owed):
    """The control plane's set was not complete while a repository its approval named had neither a merged land PR nor
    `on_main` (cp/lands.py:247-255 `unlanded`), open PR or none, and its owner was asked 120 minutes into `merged`
    (policy/lifecycle.yml:563 `unless: lands_complete_or_gated`). core.closing `owed` counted a closed change's head as
    carried, so a merged set whose other land closed closed whole. It is owed (`pass`) until it lands again (a reopened
    change carries it) or main has it, and a person's close of the change leaves it owed until a person closes the
    work."""
    a = "a" * 40
    led, forge, zones = closed_set(pol, by, on_main)
    work = led.get("board:WX-7")
    left = ["aaaaaaa passed and is not landed in wexby/web"]
    assert closing.owed(work, closing._Index(pol, led, mins(26))) == left
    lander.run_clones(forge, zones, pol, led, mins(30))
    work = led.get("board:WX-7")
    assert closing.owed(work, closing._Index(pol, led, mins(31))) == (left if by else [])
    assert ("pass", "aaaaaaa passed and is not landed in wexby/web") in \
        closing.holds(work, closing._Index(pol, led, mins(31))) if owed and by else True
    assert forge.landed[2:] == ([("wexby/web", "WX-7", a)] if not by and not on_main else [])


def test_an_issue_landed_under_the_old_mark_is_not_landed_again(pol):
    """A mark kept before marks were per repository (`landed:<issue>`) stands for every review up to its commit's."""
    a, b = "a" * 40, "b" * 40
    led = reviewed(pol, (a, 10, "pass"), (b, 11, "pass"))
    led.set_mark("landed:WX-7", b)
    forge, zones = Lands(["wexby/api", "wexby/web"]), Zones({a: "wexby/web", b: "wexby/api"})
    res = lander.run_clones(forge, zones, pol, led, mins(20))
    assert forge.landed == [] and zones.asked == [] and res.opened == 0
    passed(led, "WX-7", "d" * 40, 30)
    zones.where["d" * 40] = "wexby/web"
    lander.run_clones(forge, zones, pol, led, mins(40))
    assert forge.landed == [("wexby/web", "WX-7", "d" * 40)]


def test_a_pass_on_none_of_the_issues_branches_is_refused_once_and_owes_nothing(pol):
    a = "a" * 40
    led = reviewed(pol, (a, 10, "pass"))
    forge, zones = Lands(["wexby/api"]), Zones({})
    for n in (20, 21):
        lander.run_clones(forge, zones, pol, led, mins(n))
    assert len(records(led, "WX-7", "lander.refused")) == 1 and forge.landed == []
    assert closing.owed(led.get("board:WX-7"), closing._Index(pol, led)) == []


def test_a_pass_main_has_already_is_refused_once_under_its_own_repository(pol):
    """A commit found on a branch, then on main by another road: its refusal is kept under the repository its review
    counts in, so the next pass asks nothing again."""
    a = "a" * 40
    led = reviewed(pol, (a, 10, "pass"))
    row = led.get("board:WX-7")
    row.data[lander.REPOS] = {a: "wexby/web"}
    led.put(row)

    class OnMain(Zones):
        def find(self, issue, sha, repos):
            self.asked.append(sha)
            return clones.Found(on_main=True, branches=["agent/lander/wx-7"])
    forge, zones = Lands(["wexby/web"]), OnMain({})
    for n in (20, 21, 22):
        lander.run_clones(forge, zones, pol, led, mins(n))
    assert len(zones.asked) == 1 and len(records(led, "WX-7", "lander.refused")) == 1
    assert led.marks(lander.MARK) == {"landed:WX-7:wexby/web": a}


def test_work_a_person_reopened_is_recorded_whole_again_by_its_next_change(pol):
    tl = [*filed("WX-7", "WX-8"), *in_review(6, "WX-7")]
    board, forge = Board(tl), Forge(change(31, "WX-7", 10, 20))
    led = SQLiteLedger()
    run(pol, led, board, forge, 15, first=True)
    assert run(pol, led, board, forge, 25).landed == ["WX-7"]
    tl.append(ev("issue.status", 30, "again", "WX-7", **{"from": "done", "to": "in_progress"}))
    forge.held += change(32, "WX-7", 31, 40)
    assert run(pol, led, board, forge, 45).landed == ["WX-7"]
    assert [t.reason for t in records(led, "WX-7", "close.complete")] == [
        "Every change for it is on main: wexby/api#31.", "Every change for it is on main: wexby/api#32."]


def recorded_before_rows_kept_their_issue(pol, led, events: list[Event]) -> None:
    """Changes as the watch recorded them before a change's row kept its issue (mandately aaae481b, 2026-11-06): its
    `engine.apply`, with the issue the change names only in the row's `refs`."""
    for e in events:
        engine.apply(e, pol, led)
        row = led.get(f"git:{e.ref}")
        for k in ("issue", "issue_from"):
            row.data.pop(k, None)
        led.put(row)


def old_change(n: int, key: str, merged: float, title: str | None = None, branch: str | None = None,
               issue_from: str = "title") -> list[Event]:
    """Change `n` naming `key`, opened a minute before it merged, with its own title and branch."""
    events = change(n, key, merged - 1, merged, issue_from=issue_from)
    for e in events:
        e.data["title"] = title if title is not None else f"{key}: the export"
        if branch is not None:
            e.data["branch"] = branch
    return events


def test_stk_3231_a_change_recorded_before_its_row_kept_the_issue_moves_its_work_to_merged_and_closes_nothing(pol):
    """STK-2625 (its change #1321), STK-2286 (#1092) and STK-1880 (#923) merged under the control plane, and each still
    read `built` with a time-limit ask to the owner: 2,387 merged change rows, recorded before a change's row kept its
    issue, carry it only in `refs`, so no merge was recorded on any work (STK-3409's note on STK-3216). The adoption
    carries the issue onto each row whose title or branch names it, once, as core.engine `_issue` reads a change today
    (a key only its description named stays in `refs`), and the merge then moves its work to `merged` and says what
    holds it, as the control plane's gate recorded a merge on its row (gate/gatekeeper.py:3050 `record_merges`). Such a
    merge closes nothing: the old system judged it and left the work open (STK-2845, its change #1309 merged on
    2026-11-05, waits on the app's store release). A merge since closes as always."""
    tl = [*filed("WX-7", "WX-8", "WX-9"), *in_review(6, "WX-7"), *in_review(6, "WX-8"), *in_review(6, "WX-9"),
          ev("step.opened", 7, "s1", "WX-4", step_id="WX-4", request="WX-8", person=ANN.id, what="Run the check")]
    led = SQLiteLedger()
    recorded_before_rows_kept_their_issue(pol, led, [
        *old_change(23, "WX-7", 10), *old_change(24, "WX-8", 11, title="The check", branch="ann/wx-8-check"),
        *old_change(25, "WX-9", 12, title="The export, again", issue_from="body")])
    assert [led.get(f"git:wexby/api#{n}").data.get("issue") for n in (23, 24, 25)] == [None, None, None]
    board, forge = Board(tl), Forge([])
    run(pol, led, board, forge, 15, first=True)
    assert [(led.get(f"git:wexby/api#{n}").data.get("issue"), led.get(f"git:wexby/api#{n}").data.get("issue_from"))
            for n in (23, 24, 25)] == [("WX-7", "title"), ("WX-8", "branch"), (None, None)]
    assert [led.get(f"board:{k}").state for k in ("WX-7", "WX-8", "WX-9")] == ["merged", "merged", "in_review"]
    assert [t.reason for t in records(led, "WX-8", "close.held")] == [
        "Not closed after wexby/api#24 merged: WX-4 is open."]
    assert led.get("board:WX-8").data["held"] == ["step"] and "held" not in led.get("board:WX-7").data
    assert board.moved == [] and closes(led, "WX-7") == []          # the old system's merge closes nothing
    tl.append(ev("step.closed", 20, "s2", "WX-4", step_id="WX-4", request="WX-8", result="ok"))
    for n in (25, 200):
        run(pol, led, board, forge, n)
    assert board.moved == [] and [led.get(f"board:{k}").state for k in ("WX-7", "WX-8")] == ["merged", "merged"]
    assert [led.get(f"git:wexby/api#{n}").data["carried"] for n in (23, 24)] == [mins(15).isoformat()] * 2
    forge.held += change(26, "WX-7", 201, 210)                      # a merge since closes as always
    assert run(pol, led, board, forge, 215).landed == ["WX-7"] and board.moved == ["WX-7"]


def test_stk_3231_a_planned_requests_own_merge_moves_it_to_merged_and_it_closes_by_its_items(pol):
    """STK-2625, STK-2286 and STK-1880 each have a plan (adopted, STK-3230), and their own changes were their plans'
    shaping commits ("STK-2625: plan: ..."). The control plane recorded a merge on any row in review whatever its plan
    (gate/gatekeeper.py:3050 `record_merges`) and closed a planned request only by its items (cp/steps/close.py): so
    the work a merge leaves to its items (lifecycle.yml `landing.leaves` `planned`, `epic`) moves to `merged` and says
    what holds it, and still closes only by its items."""
    tl = [ev("issue.created", 0, "r1", "WX-1", status="in_progress", impact="D", title="The export"),
          item(1, "WX-7", "WX-1"), plan(3, "WX-1", "WX-7"),
          ev("issue.status", 4, "rv", "WX-1", who=AGENT, **{"from": "in_progress", "to": "in_review"})]
    board, forge = Board(tl), Forge(change(41, "WX-1", 10, 20))
    led = SQLiteLedger()
    run(pol, led, board, forge, 5, first=True)
    run(pol, led, board, forge, 30)
    row = led.get("board:WX-1")
    assert (row.state, row.closed, row.data["held"]) == ("merged", None, ["sub_issue"])
    assert [t.reason for t in records(led, "WX-1", "close.held")] == [
        "Not closed after wexby/api#41 merged: WX-7 is open."]
    assert board.moved == []
    forge.held += change(42, "WX-7", 31, 40)
    run(pol, led, board, forge, 45)
    run(pol, led, board, forge, 170)
    assert board.moved == ["WX-7", "WX-1"] and [t.rule for t in closes(led, "WX-1")] == ["close.items"]


def test_what_holds_a_close_and_what_a_merge_leaves_are_rows_of_the_rules(tmp_path):
    """lifecycle.yml `landing`: take `step` out of `holds` and a person's open step no longer holds the close; take
    `planned` out of `leaves` and a merge that names a request with a plan closes it."""
    holds = old_rules.rows_3("landing.holds", ["change", "pass", "more_lands", "sub_issue", "ask"])
    leaves = old_rules.rows_3("landing.leaves", ["host", "parked", "planned", "epic"])
    pol = rules(tmp_path / "a", landing=f"landing:\n  holds: {json.dumps(holds)}\n  leaves: {json.dumps(leaves)}\n")
    tl = [*filed("WX-7"), *in_review(6, "WX-7"),
          ev("step.opened", 8, "s1", "WX-4", step_id="WX-4", request="WX-7", person=ANN.id, what="Run the check")]
    board, forge = Board(tl), Forge(change(23, "WX-7", 10, 20))
    led = SQLiteLedger()
    run(pol, led, board, forge, 15, first=True)
    assert run(pol, led, board, forge, 25).landed[:1] == ["WX-7"]
    default = rules(tmp_path / "b")
    assert default.landing_holds == tuple(old_rules.rows_3("landing.holds", [
        "change", "pass", "more_lands", "sub_issue", "step", "action", "ask", "run", "quiet", "exit_check"]))
    assert default.landing_leaves == tuple(old_rules.rows_3("landing.leaves", [
        "host", "parked", "planned", "epic", "unreleased"]))
    assert default.landing_quiet == timedelta(minutes=120)
    assert default.landing_keeps_open == ("sub_issue", "run", "change", "pass")
    assert pol.landing_quiet == timedelta(0) and pol.landing_keeps_open == default.landing_keeps_open   # no quiet row


@pytest.mark.parametrize("block, why", [
    ("landing:\n  holds: [{when: [weather], then: change, why: x}, {when: [], then: none, why: y}]\n",
     "lifecycle.yml: `landing.holds[0]`.when: `weather` is no fact"),
    ("landing:\n  leaves: [{when: [epic], then: guests, why: x}, {when: [], then: none, why: y}]\n",
     ".then is `host`, `parked`, `planned`, `epic`, `unreleased` or `none`"),
    ("landing:\n  holds: step\n", "`landing.holds` is a list of rows, the last with `when: []`"),
    ("landing:\n  keeps: [step]\n", "lifecycle.yml: `landing` takes `holds`, `leaves`, `refused`, `quiet_min` and "
                                    "`keeps_open`"),
    ("landing:\n  keeps_open: [weather]\n", "lifecycle.yml: landing.keeps_open: `weather` is not one of"),
    ("landing:\n  quiet_min: -5\n", "lifecycle.yml: landing.quiet_min is a whole number of minutes, 0 or more"),
    ("landing:\n  refused: Reviewer\n", "lifecycle.yml: landing.refused names the role"),
])
def test_a_mistake_in_the_landing_rows_names_its_file_and_key(tmp_path, block, why):
    with pytest.raises(PolicyError) as err:
        rules(tmp_path, landing=block)
    assert why in str(err.value)


def test_the_merged_state_is_a_state_of_the_work_that_is_not_terminal(tmp_path):
    d = tmp_path / ".mandately"
    shutil.copytree(PACKS / "default", d)
    text = (d / "lifecycle.yml").read_text()
    text = text.replace(ASK_ISSUE, "", 1)              # its board files no ask issue
    (d / "lifecycle.yml").write_text(text.replace("  done: done ", "  merged: shipped\n  done: done ", 1))
    with pytest.raises(PolicyError) as err:
        load(d)
    assert "lifecycle.yml: request.merged `shipped` is not a state" in str(err.value)
    (d / "lifecycle.yml").write_text(text.replace("  done: done ", "  merged: done\n  done: done ", 1))
    with pytest.raises(PolicyError) as err:
        load(d)
    assert "lifecycle.yml: request.merged `done` is a terminal state" in str(err.value)
    (d / "lifecycle.yml").write_text(text.replace("  done: done ", "  merged: {to: todo, from: [done]}\n  done: done ", 1))
    with pytest.raises(PolicyError) as err:
        load(d)
    assert "lifecycle.yml: request.merged.from is a list of states that are not terminal" in str(err.value)



# --- STK-3381: the runtime's suffixed branch, a change's earlier heads, and a refusal said on its issue

@pytest.mark.parametrize("ref, issue", [
    ("agent/lander/stk-3195", "STK-3195"),
    ("agent/lander/stk-3195-df39cee78676", "STK-3195"),      # the runtime's branch for one run: 12 hex of its id
    ("agent/Lander/STK-3195-DF39CEE78676", "STK-3195"),
    ("agent/lander/stk-31950", "STK-31950"),                  # another issue, never STK-3195
    ("agent/lander/stk-3195-notahex12345", "STK-3195-NOTAHEX12345"),
    ("agent/lander/stk-3195-df39cee7", "STK-3195-DF39CEE7"),  # not the runtime's 12
    ("agent/runner/stk-2024-r2", "STK-2024-R2"),              # an agent's own retry name (STK-3702), never the issue's
    ("agent/lander/x/stk-3195", None),
    ("land/stk-3195", None),
])
def test_stk_3381_the_runtimes_suffixed_branch_is_the_issues_and_no_other_name_is(ref, issue):
    """STK-3195: `1dc238ba2` was passed on `agent/lander/stk-3195-df39cee78676` at 23:22Z on 2026-11-12 and refused as
    on none of the issue's branches, as was `f595f6d7b` on `-5cfdb8a86d4c` the next morning."""
    assert clones._issue_of(f"refs/heads/{ref}") == issue


def head(n: int, sha: str, at: float) -> Event:
    return Event("git", "pr.head", mins(at), f"wexby/api#{n}", AGENT,
                 {"repo": "wexby/api", "number": n, "sha": sha, "head_sha": sha}, id=f"gh:{n}:head:{sha[:6]}")


def test_a_pass_at_a_head_the_change_had_before_it_was_brought_up_to_date_is_left_alone(pol):
    """STK-3195 at 10:53Z on 2026-11-13: the Conductor passed `82f5b86`, the head of its change; the Integrator brought
    the change up to date, and the next pass refused `82f5b86` as on none of the issue's branches. So was each of
    STK-3314, STK-3316 and STK-3345 that morning. A commit that was a change's head is that change already."""
    old, new = "a" * 40, "b" * 40
    led = reviewed(pol)
    for e in [*change(33, "WX-7", 12, None), head(33, old, 13), head(33, new, 14)]:
        engine.apply(e, pol, led)
    assert led.get("git:wexby/api#33").data["heads"] == [old, new]
    passed(led, "WX-7", old, 13.5)
    forge, zones = Lands(["wexby/api"]), Zones({})
    res = lander.run_clones(forge, zones, pol, led, mins(20))
    assert (res.refused, forge.landed, zones.asked) == (0, [], [])
    assert not records(led, "WX-7", "lander.refused")
    assert led.get("board:WX-7").data[lander.REPOS] == {old: "wexby/api"}
    assert closing.owed(led.get("board:WX-7"), closing._Index(pol, led)) == []


class Said(FakeBoard):
    """A board that keeps what it is told: comments and wakes, by issue."""
    capabilities = frozenset({"runs"})
    name = "memory"

    def __init__(self, agents: list = (), off: bool = False, refuse: int = 0) -> None:
        self.agents, self.off, self.refuse = list(agents), off, refuse
        self.comments, self.wakes = [], []

    def people(self):
        return self.agents

    def comment(self, ref, text, mention=()):
        if self.off:
            raise WritesOff("memory", "board")
        if self.refuse:
            self.refuse -= 1
            raise RuntimeError("503 from the board")
        self.comments.append((ref, text))

    def wake(self, ref, agent, text):
        if self.off:
            raise WritesOff("memory", "board")
        self.wakes.append((ref, agent, text))


def refused(pol) -> SQLiteLedger:
    led = reviewed(pol, ("a" * 40, 10, "pass"))
    lander.run_clones(Lands(["wexby/api"]), Zones({}), pol, led, mins(20))
    return led


WHY = ("Reviewer passed aaaaaaa, which is on none of WX-7's agent branches (agent/lander/wx-7), so it is not landed. "
       "Review the commit its branch holds.")


def test_stk_3381_a_refusal_is_said_on_its_issue_once(pol):
    """30 refusals on 16 issues in two days reached the ledger only: the issue got no word."""
    led, board = refused(pol), Said()
    assert lander.tell(board, pol, led, []) == (1, [])
    assert board.comments == [("WX-7", WHY)] and board.wakes == []
    lander.run_clones(Lands(["wexby/api"]), Zones({}), pol, led, mins(30))
    assert lander.tell(board, pol, led, []) == (0, []) and len(board.comments) == 1


def test_a_refusal_waits_while_writes_are_off_and_is_tried_again_after_a_refused_comment(pol):
    led = refused(pol)
    assert lander.tell(None, pol, led, []) == (0, [])     # writes off: the watch's gate gives it no board (core.writing)
    told, failed = lander.tell(Said(off=True), pol, led, [])     # a call the gate never saw: the board refuses it
    assert told == 0 and failed == ["WX-7: its refused land at aaaaaaa: memory: writes are off. To turn them on for the "
                                    "rules-on week, set `writes: true` under `board` in .mandately/connections.yml"]
    board = Said(refuse=1)
    told, failed = lander.tell(board, pol, led, [])
    assert told == 0 and failed == ["WX-7: its refused land at aaaaaaa: 503 from the board"]
    assert lander.tell(board, pol, led, []) == (1, []) and board.comments == [("WX-7", WHY)]


# The control plane asked its Conductor about a refused land and mentioned it once (cp/steps/land.py:349 `ask`, :471);
# a commit main already had got a note (:441 `on_main`), never a wake. STK-4601: `Rev (Claude Sonnet 5.5)` on the board
# is the agent Rev (STK-3765); the wake compared the whole name, found no agent and said each refusal as a comment.
# Each row: an optional extra `UNTOLD` entry (a quiet refusal, `None`: not added), the board's name for the agent, what
# `tell` returns, and the wakes and comments it leaves.
REFUSED_ROLE = (
    ("a refusal wakes its agent, and one main has already wakes nobody", "Rev",
     {"sha": "c" * 40, "why": "Reviewer passed ccccccc, which main has already.", "quiet": True}, (2, []),
     [("WX-7", "agent-rev", WHY)], [("WX-7", "Reviewer passed ccccccc, which main has already.")]),
    ("STK-4601 the role's agent named with its model on the board is woken", "Rev (Claude Sonnet 5.5)", None,
     (1, []), [("WX-7", "agent-rev", WHY)], []),
)


@pytest.mark.parametrize("name, actor_name, untold, want_tell, want_wakes, want_comments",
                         REFUSED_ROLE, ids=[row[0] for row in REFUSED_ROLE])
def test_with_a_role_in_the_rules_a_refusal_wakes_its_agent_and_one_main_has_already_wakes_nobody(
        tmp_path, name, actor_name, untold, want_tell, want_wakes, want_comments):
    pol = rules(tmp_path, landing="landing:\n  refused: {role: Reviewer}\n")
    assert pol.landing_refused == "Reviewer"
    led = refused(pol)
    if untold is not None:
        row = led.get("board:WX-7")
        row.data[lander.UNTOLD].append(untold)
        led.put(row)
    register = [Role(file="roles/reviewer.md", name="Reviewer", does="reviews", may=("review",), description="",
                     agent="Rev")]
    board = Said([Actor("agent-rev", actor_name, "agent")])
    assert lander.tell(board, pol, led, register) == want_tell
    assert board.wakes == want_wakes
    assert board.comments == want_comments
