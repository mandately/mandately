"""A person's own change is theirs (STK-3042): the Integrator never brings it up to date, opens no recovery job for its
conflict and tells no agent about its red checks, and nobody is woken about it; the Lander never lands a copy of it.

The control plane's rule: a person's session PR merged on CI alone, "no board comment, no wake, no ask"
(gate/gatekeeper.py `session_pass` 257-275, `session_verdict` 223-234; README "Merge gate", live 2026-10-11), and any
person's PR was its author's to rebase, never restacked (cp/steps/land.py 590, 683-697, 721: "A person's PR (its row's
`person`) is its author's to rebase"); its restack and conflict retries were for land PRs only (policy/lifecycle.yml
614-619, `kinds: [land]`). Before, Mandately woke the Lander on people's session changes: it resolved one's conflict on
its own branch and landed the same patch as a second pull request, and spent 590 s waits on heads its clones never
hold.

Through `watch.run_once` on test_integrator_shipper.py's board and forge (a Lander on the board), and lander.run_clones
on test_lander.py's zone clones."""
from __future__ import annotations

import shutil
import subprocess

import pytest

from mandately.core import engine, integrator, lander, policy, selection
from mandately.core.events import Actor
from mandately.core.ledger import SQLiteLedger, Transition
from test_integrator_shipper import A, ANN, C, LANDER, PACKS, Builders, Forge, Logs, at, run_lander
from test_integrator_shipper import pol as ship_pol  # noqa: F401 - the rules fixture
from test_lander import GIT, PACK, T1, World, ZoneClones, filed, passed, review, zone_lands

pol = ship_pol


def mine(forge, n: int, sha: str, who: Actor = ANN, typed: str = "person") -> None:
    """Pull request `n` for WX-22, opened by `who` (`typed` as the forge reads its commits: an agent's co-author line
    makes it `agent`)."""
    forge.pr(n, 1, sha)
    forge.open[n]["author"] = Actor(who.id, who.name, typed)
    forge.open[n]["author_type"] = typed


def left(led, ref: str = "git:wx/api#22") -> list[str]:
    return [t.reason for t in led.transitions(ref) if t.rule == "integrator.refused"]


def test_a_persons_change_behind_main_is_left_to_them_and_merges_once_they_bring_it_up_to_date(pol):  # noqa: F811
    board, forge, led = Builders(), Forge(), SQLiteLedger()
    mine(forge, 22, A)
    forge.refuse[A] = "Head branch is not up to date with the base branch"
    forge.behind.add(A)
    r = run_lander(pol, led, board, forge, 10)
    assert forge.updates == [] and forge.merged == [] and board.woken == [] and r.integrator == 0
    assert left(led) == ["Not merged at aaaaaaa: Head branch is not up to date with the base branch. It is ann's own "
                         "change, so they bring it up to date or resolve it; no agent is woken. A person's own change "
                         "is theirs to bring up to date."]     # the default pack's `refused` row that left it
    run_lander(pol, led, board, forge, 11)
    assert len(left(led)) == 1 and board.woken == []                   # once per head
    forge.refuse.pop(A)
    forge.push(22, 12, C)                                               # ann's own rebase
    run_lander(pol, led, board, forge, 13)
    assert forge.merged == [(22, C)] and board.woken == []


def test_a_persons_change_in_conflict_opens_no_recovery_job(pol):  # noqa: F811
    board, forge, led = Builders(), Forge(), SQLiteLedger()
    mine(forge, 22, A, typed="agent")                                   # a co-author line: still ann's own change
    forge.refuse[A] = "Pull Request is not mergeable"
    forge.conflict[A] = ["src/x.py"]
    run_lander(pol, led, board, forge, 10)
    assert board.woken == [] and forge.updates == []
    assert [t.rule for t in led.transitions("git:wx/api#22") if t.rule.startswith("integrator.")] == \
        ["integrator.refused"]


def test_a_persons_red_check_tells_no_agent(pol):  # noqa: F811
    board, forge, led = Builders(), Logs(), SQLiteLedger()
    mine(forge, 22, A)
    forge.red[A] = ["ci: failure"]
    forge.logs["ci"] = (["Run pytest"], "FAILED")
    run_lander(pol, led, board, forge, 10)
    assert board.woken == [] and forge.read == [] and forge.merged == []
    forge.red[A] = []
    run_lander(pol, led, board, forge, 11)
    assert forge.merged == [(22, A)]


def test_a_change_people_yml_does_not_name_is_still_the_agents_to_recover(pol):  # noqa: F811
    board, forge, led = Builders(), Forge(), SQLiteLedger()
    mine(forge, 22, A, who=Actor("dev", "dev", "person"))
    forge.refuse[A] = "Pull Request is not mergeable"
    forge.conflict[A] = ["src/x.py"]
    run_lander(pol, led, board, forge, 10)
    assert [(ref, who) for ref, who, _ in board.woken] == [("WX-22", LANDER.id)]


def test_the_lander_never_lands_a_commit_a_person_wrote(tmp_path):
    """A commit whose author people.yml names as a person is that person's work: an agent's rebase of their change keeps
    them as its author. It is refused once, with its reason, and never landed as a second change."""
    d = tmp_path / "rules"
    shutil.copytree(PACK, d)
    (d / "people.yml").write_text("owner: [ann]\nroles:\n  release: [ann]\n  go: [ann]\n  ship: [ann]\n"
                                  "agents: [Reviewer, claude]\naliases:\n  multica-agent:a-rev: Reviewer\n"
                                  "  ann@wexby.example: ann\n")
    (d / "agents").mkdir()
    (d / "agents" / "reviewer.md").write_text("---\nname: Reviewer\nrole: Reviews each change before it merges.\n"
                                              "---\nReview what you are asked.\n")
    pol = policy.load(d)
    world, ledger = World(tmp_path), SQLiteLedger()
    engine.apply(filed(), pol, ledger)
    zone = ZoneClones(world, tmp_path)
    zone.commit()
    path = zone.clone / "src" / "login" / "form.py"
    path.write_text("form = 2\n")
    subprocess.run([*GIT, "-C", str(zone.clone), "add", "-A"], check=True, capture_output=True)
    subprocess.run([*GIT, "-C", str(zone.clone), "-c", "user.name=Ann", "-c", "user.email=ann@wexby.example",
                    "commit", "--quiet", "--author", "Ann <ann@wexby.example>", "-m", "WX-12: ann's change, rebased"],
                   check=True, capture_output=True)
    sha = subprocess.run([*GIT, "-C", str(zone.clone), "rev-parse", "HEAD"], check=True, capture_output=True,
                         text=True).stdout.strip()
    f, lands = world.forge(), zone_lands(zone, tmp_path)
    review(ledger, pol, passed(sha, 200))
    got = lander.run_clones(f, lands, pol, ledger, T1)
    assert (got.opened, got.updated, got.refused) == (0, 0, 1) and world.sent == []
    [t] = [t for t in ledger.transitions("board:WX-12") if t.rule == "lander.refused"]
    assert t.reason == (f"Reviewer passed {sha[:7]}, which ann wrote: a person's own work is theirs to land, so the "
                        "Lander does not land a copy of it.")
    assert lander.run_clones(f, lands, pol, ledger, T1) == lander.Result()     # once


# --- selection.yml `refused` (STK-3605): a person's change that is only behind, with their word, is brought up to date
# New: the control plane had no such rule. On 2026-11-14 and 11-15 a session brought 11 of the owner's pull requests up
# to date by hand, each with his `go` and green checks. The default pack's rows keep the above; these are the operating
# team's.
ROWS = """refused:
  - {when: ["not own_change"], then: update, why: "An agent's change is brought up to date"}
  - {when: [behind, go_given], then: update, why: "A person's go stands while a change is only brought up to date"}
  - {when: [], then: leave, why: "A person's own change is theirs"}
"""
BEHIND = "Head branch is not up to date with the base branch"
FILES = [{"path": "src/x.py", "status": "modified", "patch": "@@ -1 +1 @@\n-x = 1\n+x = 2"}]


def team(tmp_path, rows: str = ROWS) -> policy.PolicySet:
    """test_integrator_shipper's rules, with `rows` as the team's selection.yml."""
    d = tmp_path / ".mandately"
    shutil.copytree(PACKS / "default", d)
    (d / "people.yml").write_text("owner: [ann]\nroles:\n  release: [ann]\n  go: [ann, bea]\n  ship: [ann, cy]\n"
                                  "agents: [Integrator, claude]\naliases:\n  multica-agent:a-int: Integrator\n")
    (d / "selection.yml").write_text(rows)
    return policy.load(d)


class Behind(set):
    """The heads behind main that merge cleanly (test_integrator_shipper's `Forge.behind`), read too as the forge's
    optional `behind(repo, number, sha)`: True for one of them, False for a head in conflict or not behind, None for a
    head the forge has not worked out yet (`unknown`)."""

    def __init__(self, forge) -> None:
        super().__init__()
        self.forge, self.unknown, self.asked = forge, set(), []

    def __call__(self, repo, number, sha):
        self.asked.append(sha)
        if sha in self.unknown:
            return None
        return sha in self and sha not in self.forge.conflict


def reads(forge: Forge) -> Forge:
    forge.behind = Behind(forge)
    forge.capabilities = forge.capabilities | {"behind"}
    return forge


def hers(forge, n: int, sha: str, issue: str) -> None:
    """Ann's pull request `n` for `issue`, with the files GitHub lists: an update that keeps its lines keeps her go."""
    forge.pr(n, 1, sha, issue=issue)
    forge.open[n].update(author=ANN, author_type="person", files=[dict(f) for f in FILES])


def records(led, n: int, rule: str = "integrator.") -> list[tuple[str, str]]:
    return [(t.rule, t.reason) for t in led.transitions(f"git:wx/api#{n}") if t.rule.startswith(rule)]


def test_a_persons_change_behind_main_with_their_go_is_brought_up_to_date_once_and_merges_with_no_person(tmp_path):
    pol, board, forge, led = team(tmp_path), Builders(), reads(Forge()), SQLiteLedger()
    hers(forge, 21, A, "WX-21")                                         # class C: its merge waits for a go
    board.say(2, "go", by=ANN, ref="WX-21")
    forge.refuse[A] = BEHIND
    forge.behind.add(A)
    run_lander(pol, led, board, forge, 10)
    assert forge.updates == [(21, A)] and forge.merged == [] and board.woken == []
    assert records(led, 21) == [("integrator.updated", "Brought up to date with its base at aaaaaaa for the "
                                 "Integrator: the new commit needs its own merge check. A person's go stands while a "
                                 "change is only brought up to date.")]
    run_lander(pol, led, board, forge, 11)                              # once per head: GitHub's new head is to come
    assert forge.updates == [(21, A)] and board.woken == []
    forge.refuse.pop(A)
    forge.push(21, 12, C)                                               # GitHub's update: the same lines on a new base
    forge.open[21]["files"] = [dict(f) for f in FILES]
    run_lander(pol, led, board, forge, 13)
    assert forge.statuses[-1] == (C, "success") and forge.merged == [(21, C)] and board.woken == []


def test_a_persons_change_behind_main_with_no_word_is_left_to_them(tmp_path):
    pol, board, forge, led = team(tmp_path), Builders(), reads(Forge()), SQLiteLedger()
    hers(forge, 22, A, "WX-22")                                         # class D: it merges with nobody's word
    forge.refuse[A] = BEHIND
    forge.behind.add(A)
    run_lander(pol, led, board, forge, 10)
    run_lander(pol, led, board, forge, 11)
    assert forge.updates == [] and board.woken == []
    assert records(led, 22) == [("integrator.refused", f"Not merged at aaaaaaa: {BEHIND}. It is ann's own change, so "
                                 "they bring it up to date or resolve it; no agent is woken. A person's own change is "
                                 "theirs.")]


def test_a_persons_change_in_conflict_with_their_go_is_theirs_and_wakes_nobody(tmp_path):
    """Behind reads False for a conflict, so the operating team's rows leave it. A team whose row updates on the go
    alone asks the forge, which finds the conflict: recorded as theirs, naming the files, and no recovery job."""
    for rows, says in ((ROWS, " A person's own change is theirs."),
                       (ROWS.replace("[behind, go_given]", "[go_given]"),
                        " Changed on both sides: src/x.py. A person's go stands while a change is only brought up to "
                        "date.")):
        pol, board, forge, led = team(tmp_path / str(len(says)), rows), Builders(), reads(Forge()), SQLiteLedger()
        hers(forge, 21, A, "WX-21")
        board.say(2, "go", by=ANN, ref="WX-21")
        forge.refuse[A] = "Pull Request is not mergeable"
        forge.conflict[A] = ["src/x.py"]
        run_lander(pol, led, board, forge, 10)
        run_lander(pol, led, board, forge, 11)
        assert forge.updates == [] and board.woken == [] and forge.merged == []
        assert records(led, 21) == [("integrator.refused", "Not merged at aaaaaaa: Pull Request is not mergeable. "
                                     "It is ann's own change, so they bring it up to date or resolve it; no agent is "
                                     "woken." + says)]


def test_a_forge_that_cannot_say_whether_being_behind_is_why_leaves_it_or_asks_again(tmp_path):
    """A forge without the `behind` read leaves a person's change to them, saying why; one that has not worked it out
    yet is asked again on the next pass, with nothing recorded until it says."""
    pol, board, forge, led = team(tmp_path), Builders(), Forge(), SQLiteLedger()     # `behind` is no read here
    hers(forge, 21, A, "WX-21")
    board.say(2, "go", by=ANN, ref="WX-21")
    forge.refuse[A] = BEHIND
    forge.behind.add(A)
    run_lander(pol, led, board, forge, 10)
    assert forge.updates == [] and board.woken == []
    assert records(led, 21) == [("integrator.refused", f"Not merged at aaaaaaa: {BEHIND}. It is ann's own change, so "
                                 "they bring it up to date or resolve it; no agent is woken. A person's go stands "
                                 "while a change is only brought up to date, but behind could not be read, so it is "
                                 "left.")]

    pol, board, forge, led = team(tmp_path / "later"), Builders(), reads(Forge()), SQLiteLedger()
    hers(forge, 21, A, "WX-21")
    board.say(2, "go", by=ANN, ref="WX-21")
    forge.refuse[A] = BEHIND
    forge.behind.add(A)
    forge.behind.unknown.add(A)
    r = run_lander(pol, led, board, forge, 10)
    assert forge.updates == [] and records(led, 21) == [] and board.woken == []
    assert any("cannot say yet whether being behind its base is why" in x for x in r.unmerged)
    forge.behind.unknown.clear()
    run_lander(pol, led, board, forge, 11)
    assert forge.updates == [(21, A)]


def test_a_persons_release_on_its_issue_counts_and_the_reviewers_delegated_agree_does_not(tmp_path):
    pol, board, forge, led = team(tmp_path), Builders(), reads(Forge()), SQLiteLedger()
    hers(forge, 22, A, "WX-22")
    forge.red[A] = ["ci: in_progress"]                                  # it waits for its checks first
    forge.refuse[A] = BEHIND
    forge.behind.add(A)
    run_lander(pol, led, board, forge, 10)
    row = led.get("board:WX-22")
    reviewer = "multica-agent:a-rev"
    for rule, actor, typed in ((selection.REVIEWS[0], reviewer, "agent"), (selection.RELEASED, reviewer, "agent")):
        led.record(Transition(row.id, at(10.5), row.state, actor, typed, from_state=row.state, event=f"x:{rule}",
                              verdict="proceed", rule=rule, reason="Released by delegation."))
    c = forge.open_changes()[0]
    assert integrator.go_given(c, "ann", pol, led) is False             # the Reviewer's agree and its release: no
    forge.red[A] = []
    run_lander(pol, led, board, forge, 11)
    assert forge.updates == [] and [r for r, _ in records(led, 22)] == ["integrator.refused"]

    forge.push(22, 12, C)                                               # a new head, and ann's release on WX-22
    forge.refuse[C] = BEHIND
    forge.behind.add(C)
    board.say(12.5, "release", by=ANN, ref="WX-22")
    run_lander(pol, led, board, forge, 13)
    assert integrator.go_given(forge.open_changes()[0], "ann", pol, led) is True
    assert forge.updates == [(22, C)] and board.woken == []


def test_the_default_rows_leave_a_persons_change_behind_main_even_with_their_go(pol):  # noqa: F811
    board, forge, led = Builders(), reads(Forge()), SQLiteLedger()
    hers(forge, 21, A, "WX-21")
    board.say(2, "go", by=ANN, ref="WX-21")
    forge.refuse[A] = BEHIND
    forge.behind.add(A)
    run_lander(pol, led, board, forge, 10)
    assert forge.updates == [] and board.woken == [] and forge.behind.asked == []      # `behind` never read
    assert [r for r, _ in records(led, 21)] == ["integrator.refused"]
    assert [r["then"] for r in pol.refused[0]] == ["update", "leave"] and pol.refused[1] == {}


def test_a_mistake_in_the_refused_table_names_its_key(tmp_path):
    for rows, says in (
            ('refused:\n  - {when: [behnd], then: update, why: x}\n  - {when: [], then: leave, why: y}\n',
             "selection.yml: refused[0].when: facts of refused: own_change, behind, go_given"),
            ('refused:\n  - {when: [behind], then: rebase, why: x}\n  - {when: [], then: leave, why: y}\n',
             "selection.yml: refused[0].then: one of update, leave"),
            ('refused:\n  - {when: [behind], then: update, why: x}\n',
             "selection.yml: Refused merges: its last row names facts, so some work matches no row. Make the last row "
             "Otherwise, a row with no facts (`when: []`)")):
        with pytest.raises(policy.PolicyError) as e:
            team(tmp_path / str(len(says) + len(rows)), rows)
        assert str(e.value) == says
