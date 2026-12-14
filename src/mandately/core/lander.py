# SPDX-License-Identifier: BUSL-1.1
"""The Lander's land (STK-3029): a commit the Reviewer passed becomes a pull request, for an agent that may not push.

An agent in a zone that may not push (zones.yml `push: false`, the default) holds no push credential, so its commits
stay on the runner's machine: the runner reads them into its outbox when the run ends (runner.outbox), and the run row
names the commit (`head`) and its repository (`repo`). Nothing is approved twice: the approval is the Reviewer's review,
"Review passed at `<sha>`" on the issue (core.review), which the engine keeps on the issue's row (`reviews`).

Each pass of the runner (`Runner.land`) then lands, for each issue and each repository its reviewed commits are in,
the commit that repository's latest review passed (STK-3409, below), that commit itself: the git connection pushes it
unchanged to `land/<issue>` and opens the pull request as its own login, the Lander's identity, which no agent holds
(Forge `land`). Pushing the reviewed commit itself keeps the review counting: the merge check counts a review only at
a change's head (core.gate), so a land that made a new commit (a rebase, a trailer) would void it. A change behind its
base is the Integrator's to bring up to date (core.integrator), not this step's.

- One pull request per commit. The commit landed for an issue in a repository is a mark (`landed:<issue>:<repo>`,
  `mark`), so a second review at the same commit opens nothing; the forge also finds the pull request open on the
  branch before it opens one. A review at a new commit moves that pull request's branch to it.
- Each repository on its own (STK-3409). A review names a commit, never a repository, so a pass looks each reviewed
  commit up once (the run that handed it in, or the zones' clones) and keeps where it found it on the issue's row
  (`review_repos`; "" for a commit found in none). The reviews then count per repository (`latest`): a later review
  there, pass or changes, replaces the one before it, and a review in another repository never does. Before, the
  newest review of the issue won whatever its repository, so a pass in a second repository dropped the first without a
  word (STK-3318: its commit in the first repository was never landed, and the issue closed on the other's merge). The
  control plane landed every repository its approval named (its cp/steps/land.py over the approval's `parts`,
  cp/lands.py `missing_lands` and `unlanded`). A mark from before marks were per repository (`landed:<issue>`) stands
  for every review up to its commit's, so nothing landed under it lands again. A passed commit that is not landed yet
  holds its issue's close (core.closing `owed`). An issue that closed is landed no more.
- Only a commit a run produced. A review passing a commit that no run of this runner on that issue handed in is
  refused, once per commit, on the issue's row (`lander.refused`), with the reason, which the watch then says on the
  issue (`tell`). An issue with no run of this runner
  that handed in work is not this runner's to land: it is left alone.
- The pull request is recorded on its land row (`git:<repo>#<n>`, as core.integrator keeps it), with `lander.opened` or
  `lander.updated`. A refusal by the forge (a commit that was an earlier pull request's head) is recorded the same way
  as `lander.refused`; a failure (no answer, a push turned away) is a line in the pass's result and tried again on the
  next pass.
- A push the forge turns away for a permission the git connection lacks (adapters.base `Unpermitted`: a GitHub App
  without `workflows` may not push a change to `.github/workflows/*`) is no failure to try again: it is recorded once
  per commit on the issue's row (`lander.unpermitted`), said on the issue once ("the App cannot push
  `.github/workflows/*`: a person lands it", with the commands a person runs from the forge) and asked of a person once
  (core.permits), and never pushed again at that commit (STK-4125: STK-4041 sat 3.5 hours with no word, STK-4081's push
  failed on every pass for 38 minutes). The owner chose a person over a new grant (2026-11-23).

With the git connection's writes off, or a forge without `land`, nothing is landed and nothing is recorded.

Runs a board's own daemon starts (STK-3042 B23, `run_clones`). A team whose board starts the agents' runs itself (a
self-hosted Multica's daemon) runs no runner, so no run hands work in: each agent commits on `agent/<agent>/<issue>`
in its zone's clone, a folder of clones on the runner's machine (runner.clones, MANDATELY_ZONE_CLONES). The watch's
pass then lands, for each issue and repository, the commit its latest review passed, read from the clone into the
Lander's own repository and pushed from there, the same way and with the same records, its land row naming the branch
it came from (`landed_for.from`). Only from the issue's own branches:
- A commit on one of the issue's agent branches lands, once per commit (the same mark).
- A commit on none of them, while the issue has some, is refused once with its reason, as is a commit main has already.
  The first is not final (`_unlanded`, STK-4486): while it is its issue's latest passed review found in no repository,
  each pass looks it up again, and it lands once an agent branch holds it, with no second refusal. The control plane
  tried every approved part on each pass (cp/steps/land.py:372-423 `approved`, `land_part`), skipping only a part main
  had or whose pick had failed, and asked its Conductor of any other refusal (:480-486); a commit refused here was never
  looked up again, so STK-2024's pass at 18c281ec, pushed to its branch a week after its refusal, never landed.
  A commit that is, or was, the head of a change (`heads_of`) is neither: it is that change already, so a pass at the
  head a change had before the Integrator brought it up to date is left alone (it was refused each time: STK-3195,
  STK-3314, STK-3316, STK-3345 on 2026-11-13).
- An issue with no agent branch in any clone is not this Lander's: a person's or a session's change that asked for the
  review is a change already, as is a commit that is already a change's head on the ledger, and an issue a runner's run
  handed work in for is that runner's (`run`). Each is left alone, with nothing recorded; but a passed commit of work
  an agent's run worked on is said once, on the row (`lander.unfound`) and the issue, and still lands once its agent
  branch holds it (`_nowhere`, STK-2024).
- A commit whose author people.yml names as a person (core.integrator `person_of`, by its aliases) is that person's
  work, as an agent's rebase of their change keeps them as its author: it is refused once with its reason and never
  landed, so the Lander never opens a second change copying a person's own (STK-3042: it landed a copy of a person's
  session change after resolving that change's conflict on its own branch).
- A commit whose range still carries files outside its issue in a board runtime's own commits (runner.clones
  `Clones.strays`, STK-3548) is refused once, naming them: the backstop of the hand-in's wait for them (core.reactions
  `keep_strays`), so a review given anyway never lands another session's files.
- A clone git cannot read is a line in the pass's result, tried again on the next pass.
- A passed commit whose range holds a board runtime's commits that only copy main's files (K36, STK-5115) lands
  without them (`_without_echoes`): the head pushed is a new commit no review saw, which waits at the merge check for
  a review of its own, while the mark keeps the passed commit landed.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timezone

from mandately.adapters.base import Refused, Unpermitted, WritesOff, offers
from mandately.core import agents as core_agents, asks, engine, integrator, permits, reads
from mandately.core.events import Actor
from mandately.core.ledger import Ledger, Row, Transition
from mandately.core.playbooks import WAIT_MARKS
from mandately.core.policy import PolicySet
from mandately.core import review as core_review
from mandately.core.review import PASS
from mandately.core.roles import Role

LANDER = Actor("mandately-lander", "Mandately lander", "bot")
MARK = "landed:"                    # the commit landed for an issue in a repository, or refused for it (`mark`)
AGAIN = "relanded:"                 # a change that closed unmerged, looked at once more: its row id (`relands`)
ON_MAIN = "on_main"                 # on an issue's row: {its repository: a passed commit main has already} (`_refuse`)
RULE = "lander"                     # lander.opened, lander.updated, lander.refused
REPOS = "review_repos"              # on an issue's row: {a reviewed commit: the repository it was found in, "" none}
NONE = "-"                          # the repository part of the mark of a commit found in no repository
UNTOLD = "refusals"                 # on an issue's row: the refusals its issue has not been told yet (`tell`)
UNPERMITTED = "unpermitted"         # on an issue's row: {its repository: {sha, at}}, a passed commit the git
#                                     connection may not push, until it lands (core.health `unpushed_lands`, `land_one`)
# What a worker does with the files a board runtime's commits carry outside its issue (runner.clones `Clones.strays`):
# the base is main's tip, never the branch before the runtime's commit, which a worker read "back to base" as (STK-4049)
SET_TO_MAIN = "set these paths to main's version (`git show origin/main:<path>`, or remove one main does not have)"


def heads_of(land: Row) -> set[str]:
    """Every commit that is, or was, the head of the change on `land`: its latest, each one before it (core.engine
    `_learn`), the commit landed as it and the one it merged at. A review of any of them is a review of that change."""
    return {str(h).lower() for d in (land.data,) for h in (d.get("head_sha"), *(d.get("heads") or []),
                                                          (d.get("landed_for") or {}).get("head"),
                                                          (d.get("merged_for") or {}).get("head")) if h}


def mark(issue: str, repo: str | None) -> str:
    """The mark that keeps the commit last landed, or refused, for `issue` in `repo` (None or "": found in none). A
    mark from before marks were per repository is `landed:<issue>` (`latest` reads it)."""
    return f"{MARK}{issue}:{repo or NONE}"


def by_hand(key: str) -> tuple[str, str] | None:
    """The issue and commit of a person's ask to land a commit the git connection may not push, read from the key
    `_land` raised it under (`landed:<issue>:<sha>:unpermitted`, core.permits); None for any other key."""
    issue, _, rest = key.removeprefix(MARK).partition(":") if key.startswith(MARK) else ("", "", "")
    sha, _, end = rest.partition(":")
    return (issue, sha) if issue and end == "unpermitted" and re.fullmatch(r"[0-9a-f]{7,40}", sha) else None


def latest(row: Row, marks: dict[str, str]) -> list[tuple[dict, str | None]]:
    """The reviews of the issue on `row` that count now, each with its repository: the latest review of each
    repository its reviewed commits were found in (`REPOS`, kept by a pass of the Lander: "" for a commit found in
    none), and the latest of those no pass has looked up yet (None). A later review in one repository, pass or
    changes, replaces the one before it there; a review in another repository never does. A mark from before marks
    were per repository (`landed:<issue>`: the one commit landed or refused then) stands for every review up to that
    commit's, so nothing landed under it is looked at again. A commit refused as found in none and found in a
    repository since (`_unlanded`) still replaces the reviews found in none before it, as it did when it was refused."""
    found = row.data.get(REPOS) or {}
    gone = marks.get(mark(row.id.removeprefix("board:"), ""))
    out: dict[str | None, dict] = {}
    for r in _counted(row, marks):
        out[found.get(r["sha"])] = r
        if r["sha"] == gone and found.get(gone):
            out.pop("", None)
    return [(r, repo) for repo, r in out.items()]


def _counted(row: Row, marks: dict[str, str]) -> list[dict]:
    """The row's reviews that still count, oldest first: those after the commit of a mark from before marks were per
    repository, all of them without one."""
    reviews = sorted(row.data.get("reviews") or [], key=lambda x: x["at"])
    old = marks.get(MARK + row.id.removeprefix("board:"))
    at = max((i for i, r in enumerate(reviews) if r["sha"] == old), default=None) if old else None
    return reviews if at is None else reviews[at + 1:]


def _unknown(row: Row, marks: dict[str, str]) -> list[dict]:
    """The reviews that count whose commit no pass has looked up yet: a review of either word, since a `changes`
    replaces the pass before it in its own repository only."""
    found = row.data.get(REPOS) or {}
    return [r for r in _counted(row, marks) if r["sha"] not in found]


def _unlanded(row: Row, marks: dict[str, str]) -> list[dict]:
    """The latest passed review found in no repository (`latest`) whose commit the Lander refused as on none of its
    issue's agent branches (its mark, `mark`), unless main has it (`ON_MAIN`): looked up again on each pass, so it lands
    once a branch holds it. A newer review found in none replaces it; one found in a repository replaces it there once
    it is found (`latest`)."""
    return [r for r, repo in latest(row, marks) if repo == "" and r["word"] == PASS and
            marks.get(mark(row.id.removeprefix("board:"), repo)) == r["sha"] != (row.data.get(ON_MAIN) or {}).get("")]


def _waits(row: Row, marks: dict[str, str], again: dict | None = None) -> bool:
    """Is there anything for a pass to do on the row: a passed commit to land, or one to look up first?"""
    return bool(_due(row, marks, again)) or any(r["word"] == PASS for r in _unknown(row, marks))


def _due(row: Row, marks: dict[str, str], again: dict | None = None) -> list[tuple[dict, str | None]]:
    """The reviews of `latest` that passed a commit the Lander has neither landed nor refused, or one to land again
    (`again`, `relands`)."""
    issue = row.id.removeprefix("board:")
    return [(r, repo) for r, repo in latest(row, marks)
            if r["word"] == PASS and (repo is None or marks.get(mark(issue, repo)) != r["sha"] or
                                      (again or {}).get((issue, repo), (None,))[0] == r["sha"])]


def moves_to(change: Row, issue_row: Row | None, ledger: Ledger) -> str | None:
    """The newer commit a pass of the Lander moves the open change on `change` to, or None: the change is one it opened
    (`landed_for`), and the latest review of its issue in its repository passed a commit that is no head of it
    (`heads_of`) and that it has neither landed nor refused (`_due`). A pass not looked up yet (`_unknown`) counts too,
    as the pass that looks it up lands it, unless it was said found on no agent branch (`_nowhere`). core.reactions'
    `passed_newer` hold reads it (STK-4278).

    Why: on 2026-11-25 `reactions.red` woke STK-4070's builder on mandately#497's conflict at 08:21:18Z (seq 148388)
    though the Conductor had passed its resolution at 08:20:54Z; `lander.updated` moved the pull request to it one record
    later, in the same pass (seq 148389). STK-4068's #498 went the same way at 08:57:18Z (seqs 148432, 148433). The
    control plane's gate held the approval's part as pending when a newer approval came (gate/gatekeeper.py:657-678
    `update_pending`, :3916-3918), but not its red wake (:3571-3573) nor its conflict wake (:3610-3627)."""
    if change.closed is not None or issue_row is None or issue_row.closed is not None or \
            not change.data.get("landed_for"):
        return None
    issue, heads, repo = issue_row.id.removeprefix("board:"), heads_of(change), str(change.data.get("repo") or "")
    unfound = {t.event for t in ledger.transitions(issue_row.id) if t.rule == f"{RULE}.unfound"}
    for review, where in _due(issue_row, ledger.marks(MARK)):
        sha = str(review["sha"])
        if sha.lower() not in heads and (where == repo or where is None and
                                         f"{MARK}{issue}:{sha}:unfound" not in unfound):
            return sha
    return None


def relands(policy: PolicySet, ledger: Ledger) -> dict[tuple[str, str], tuple[str, str]]:
    """The changes the Lander lands once more: (issue, repository) -> (the commit, its closed change's row id). A change
    it opened (`landed_for`) closed unmerged, while another change of its open issue merged and none of the issue is
    open in that repository, looked at once (`AGAIN`). Ported from the control plane's `recheck` (cp/steps/land.py:333-345,
    :821-824, STK-2237): a merged set's land PR closed unmerged got its unlanded pass once, at the close: landed again,
    or noted as on main, else its refusal asked. Mandately lands the reviewed commit unchanged, so the forge reopens its
    pull request (Forge `land`); the control plane picked it onto main again."""
    merged, closed, done = ({policy.change_state("pr.merged"), policy.change_state("push.main")} - {None},
                            policy.change_state("pr.closed"), ledger.marks(AGAIN))
    by: dict[str, list[Row]] = {}
    for r in ledger.rows(kind="land"):
        if r.data.get("issue"):
            by.setdefault(str(r.data["issue"]).upper(), []).append(r)
    out = {}
    for key, rows in by.items():
        work = ledger.get(f"board:{key}")
        if work is None or work.closed is not None or not any(r.state in merged for r in rows):
            continue
        for r in rows:
            head, repo = (r.data.get("landed_for") or {}).get("head"), r.data.get("repo")
            if r.state == closed and head and AGAIN + r.id not in done and not any(
                    x.closed is None and x.data.get("repo") == repo for x in rows) and \
                    not _closed_by_person(r, policy, ledger):
                out[(str(r.data["issue"]), str(repo))] = (str(head), r.id)
    return out


def lands_again(row: Row, policy: PolicySet, ledger: Ledger) -> bool:
    """Is the closed change on `row` one the Lander lands again (`relands`), or looked at once more already? The hold
    `lands_again` (core.reactions), so a `closed` row naming it gives that close one notice, the Lander's, not two."""
    return row.kind == "land" and (AGAIN + row.id in ledger.marks(AGAIN) or
                                   row.id in {rid for _, rid in relands(policy, ledger).values()})


def _closed_by_person(r: Row, policy: PolicySet, ledger: Ledger) -> bool:
    """Did a person close the change on `r`: the actor of its move into its closed state (core.engine `_person`), never
    an agent or a bot? Its close stands: a team's `closed` reaction row tells someone of it. New: the control
    plane's recheck read no closer (cp/steps/land.py:333-345; its land row's close kept none, cp/landrows.py:610)."""
    t = next((t for t in reversed(list(ledger.transitions(r.id))) if t.to_state == r.state and t.from_state != r.state),
             None)
    return t is not None and engine._person(t, policy)


def _found(row: Row, sha: str, repo: str | None, ledger: Ledger) -> None:
    """Keep where a reviewed commit was found on its issue's row, so each commit is looked up once."""
    row.data.setdefault(REPOS, {})[sha] = repo or ""
    ledger.put(row)


@dataclass
class Result:
    opened: int = 0         # pull requests opened
    updated: int = 0        # open pull requests moved to a newer reviewed commit
    refused: int = 0        # reviews refused: a commit no run handed in, or one the forge would not land
    failed: list[str] = field(default_factory=list)     # "<issue>: <why>": tried again on the next pass


def may_land(forge) -> bool:
    """Does this forge land: the `land` capability, and its writes not off?"""
    return offers(forge, "land") and forge.writes is not False


def run(forge, source: str, runner: str, policy: PolicySet, ledger: Ledger, now: datetime) -> Result:
    """One pass: land the latest passed review of each repository, for each issue that runs of `runner` handed work in
    for, from the outbox repository `source`."""
    res = Result()
    if not may_land(forge):
        return res
    handed: dict[str, list[Row]] = {}
    for r in ledger.rows("run"):
        if r.data.get("runner") == runner and r.data.get("head") and r.data.get("request"):
            handed.setdefault(f"board:{r.data['request']}", []).append(r)
    marks, again = ledger.marks(MARK), relands(policy, ledger)
    repos = list(forge.repos)
    for rid, runs in sorted(handed.items()):
        issue_row = ledger.get(rid)
        if issue_row is None or not _waits(issue_row, marks, again):
            continue
        issue = rid.removeprefix("board:")
        newest = sorted(runs, key=lambda r: r.updated, reverse=True)
        for review in _unknown(issue_row, marks):  # each reviewed commit's repository: its run's, kept on the row
            by = next((r for r in newest if r.data["head"] == review["sha"]), None)
            _found(issue_row, review["sha"], _repo(str(by.data.get("repo") or ""), repos) if by is not None else None,
                   ledger)
        for review, repo in sorted(_due(issue_row, marks, again), key=lambda x: x[0]["at"]):
            sha = review["sha"]
            _looked(again, issue, repo, ledger)
            by = next((r for r in newest if r.data["head"] == sha), None)
            if by is None:
                _refuse(issue_row, issue, sha, repo, f"{review['name']} passed {sha[:7]}, which no run on {issue} "
                                                     "handed in, so it is not landed. Review the commit the run made.",
                        ledger, now, res)
            elif not repo:
                _refuse(issue_row, issue, sha, repo, f"The run that made {sha[:7]} names the repository "
                                                     f"{by.data.get('repo') or 'none'}, which the git connection does "
                                                     "not name, so it is not landed.", ledger, now, res)
            elif not _land(forge, str(source), repo, issue, sha, review, issue_row, {"run": by.id}, sha,
                           f"from its run ({by.id.rsplit('/', 1)[-1]})", policy, ledger, now, res):
                return res
    return res


def run_clones(forge, clones, policy: PolicySet, ledger: Ledger, now: datetime) -> Result:
    """One pass for the runs a board's own daemon starts: land the latest passed review of each repository, for each
    issue, from its agent branches in the zones' clones (`clones`: runner.clones `Clones`)."""
    res = Result()
    if not may_land(forge) or not clones:
        return res
    marks, again = ledger.marks(MARK), relands(policy, ledger)
    # read through core.reads `peek`: only the issues it may land are copied, to change (STK-4782)
    due = [reads.mine(ledger, row) for row in reads.peek(ledger, "request", open_only=True)
           if row.data.get("reviews") and row.closed is None and (_waits(row, marks, again) or _unlanded(row, marks))]
    if not due:
        return res
    runs = [r for r in reads.peek(ledger, "run") if r.data.get("request")]
    handed = {f"board:{r.data['request']}" for r in runs if r.data.get("head")}
    built = {str(r.data["request"]).upper() for r in runs}      # issues an agent's run worked on (`_nowhere`)
    heads = {h: str(r.data.get("repo") or "") for r in reads.peek(ledger, "land") for h in heads_of(r)}
    repos = list(forge.repos)
    for issue_row in due:
        issue = issue_row.id.removeprefix("board:")
        if issue_row.id in handed:
            continue                            # a runner's to land
        where: dict[str, object] = {}           # each commit looked up in this pass: where the clones hold it
        for review in _unknown(issue_row, marks) + _unlanded(issue_row, marks):     # the second: looked up again
            sha = review["sha"]
            if sha in heads:                    # a change already: its repository is its change's
                _found(issue_row, sha, heads[sha], ledger)
                continue
            try:
                where[sha] = clones.find(issue, sha, repos)
            except Exception as err:  # noqa: BLE001 - a clone git could not read is tried again on the next pass
                res.failed.append(f"{issue}: the zones' clones could not be read: {err}")
                break
            if where[sha].repo is None and not where[sha].on_main and not where[sha].branches:
                if review["word"] == PASS and issue.upper() in built:
                    _nowhere(issue_row, issue, sha, ledger, now)
                break                           # no agent branch of the issue in any clone: not this Lander's
            _found(issue_row, sha, where[sha].repo, ledger)
        for review, repo in sorted(_due(issue_row, marks, again), key=lambda x: x[0]["at"]):
            sha = review["sha"]
            if repo is None or (sha in heads and again.get((issue, repo), (None,))[0] != sha):
                continue                        # not this Lander's, or a change already
            _looked(again, issue, repo, ledger)
            try:
                found = where.get(sha) or clones.find(issue, sha, repos)
            except Exception as err:  # noqa: BLE001 - a clone git could not read is tried again on the next pass
                res.failed.append(f"{issue}: the zones' clones could not be read: {err}")
                continue
            if found.on_main:
                _refuse(issue_row, issue, sha, repo, _on_main(review, issue, sha, policy, ledger), ledger, now, res,
                        quiet=True)
            elif found.repo is None:
                _refuse(issue_row, issue, sha, repo, f"{review['name']} passed {sha[:7]}, which is on none of "
                                                     f"{issue}'s agent branches ({', '.join(found.branches)}), so it "
                                                     "is not landed. Review the commit its branch holds.",
                        ledger, now, res)
            elif (who := integrator.person_of(found.author, policy)) is not None:
                _refuse(issue_row, issue, sha, repo, f"{review['name']} passed {sha[:7]}, which {who} wrote: a "
                                                           "person's own work is theirs to land, so the Lander does "
                                                           "not land a copy of it.", ledger, now, res)
            elif strays := _strays(clones, found, issue, sha, policy, ledger, res):
                _refuse(issue_row, issue, sha, repo, f"{review['name']} passed {sha[:7]}, whose runtime commits on "
                                                     f"`{found.branch}` carry files outside {issue}: "
                                                     f"{', '.join(f'`{p}`' for p in strays)}. It is not landed: "
                                                     f"{SET_TO_MAIN} on that branch, then ask for a review again.",
                                                     ledger, now, res)
            elif strays is None:
                continue                        # a clone git could not read: tried again on the next pass
            elif not _land(forge, str(found.source), found.repo, issue, sha, review, issue_row,
                           *_without_echoes(clones, found, sha), f"from its branch `{found.branch}`", policy, ledger,
                           now, res):
                return res
    return res


def _on_main(review: dict, issue: str, sha: str, policy: PolicySet, ledger: Ledger) -> str:
    """Why a pass at `sha`, a commit main has already, is not landed: with nothing of `issue` to land (core.review
    `pending` empty: no change open, no agent branch with a commit main lacks), to pass it with `lands: none`, which
    closes it; else to review the commit its branch holds. Why: on 2026-12-10 the Conductor passed read-only STK-5027
    at its base 0e08bfe5 at 09:49Z; the refusal said to review the commit its branch holds, no branch held one, and it
    stood in `built` until a `lands: none` pass at 10:15Z. The control plane took such a pass as landed with no pull
    request (its cp/steps/land.py:407-411, `on_main` at :441-447)."""
    said = f"{review['name']} passed {sha[:7]}, which main has already, so there is nothing to land."
    if core_review.pending(issue, policy, ledger):
        return f"{said} Review the commit its branch holds."
    return f"{said} Nothing else of {issue} lands either: pass it with `lands: none`, which closes it."


def _without_echoes(clones, found, sha: str) -> tuple[dict, str]:
    """(what the land keeps in `landed_for`, the head it lands) for the passed commit `sha` that `found` holds: its
    branch and its copies of main (`_echoes`), and where its commits that only copy main were taken out (runner.clones
    `Clones.without_echoes`), the head made without them, with the commit passed (`passed`) and those taken out
    (`dropped`). A head no review saw waits at the merge check for a review of its own, like an update: it is the
    passed range with those commits skipped. `sha` itself when git could not make it (landed as it is, as before).

    Why: a runtime commit that only copies an older main conflicts with main once main changed the file again, and
    went to its builder for a recovery job (K36: STK-4049, 4603, 4247, 4862, 4635). Ported from the control plane's
    tools/land.py:262-266, whose pick skipped each commit `echoes_main` (:150-159) read as an echo of main."""
    made = {"from": found.branch, **_echoes(clones, found, sha)}
    try:
        head, dropped = clones.without_echoes(found, sha, made.get("echoes") or [])
    except Exception:  # noqa: BLE001 - landed as it is, as before
        return made, sha
    return ({**made, "passed": sha, "dropped": dropped}, head) if dropped else (made, sha)


def _echoes(clones, found, sha: str) -> dict:
    """{"echoes": the files of `sha` that are copies of main} (runner.clones `Clones.main_echoes`), kept in the change's
    `landed_for`, which the merge check leaves out of its fingerprint (core.engine `change_of`, `MAIN_ECHOES`), so a
    look or a review carries over a runtime copy of main (K36); {} for none, or when git could not read them (the
    change is then read whole, as before).

    Why: a board runtime's copy of main's files, which main changed again before the check read them, changed the
    look's fingerprint and cost a second look (STK-4979) on STK-4862. Ported from the control plane's
    tools/runtime_commits.py:37-61 `main_echo` and tools/land.py:150-159 `echoes_main`, which dropped such commits
    before the land."""
    try:
        got = clones.main_echoes(found, sha)
    except Exception:  # noqa: BLE001 - read whole, as before
        return {}
    return {"echoes": got} if got else {}


def _strays(clones, found, issue: str, sha: str, policy: PolicySet, ledger: Ledger, res: Result) -> list[str] | None:
    """The files a passed commit's range still carries outside its issue in a board runtime's own commits
    (runner.clones `Clones.strays`): the backstop of the hand-in's wait for them (core.reactions `keep_strays`), so a
    review given anyway never lands them. None when git could not read them, said in the pass's result."""
    try:
        return clones.strays(found, sha, engine.covers_of(issue, str(found.repo), policy, ledger))
    except Exception as err:  # noqa: BLE001 - a clone git could not read is tried again on the next pass
        res.failed.append(f"{issue}: the files {sha[:7]} carries outside it could not be read: {err}")
        return None


def _land(forge, source: str, repo: str, issue: str, sha: str, latest: dict, issue_row: Row, made: dict, head: str,
          where: str, policy: PolicySet, ledger: Ledger, now: datetime, res: Result) -> bool:
    """Land `sha` of `repo` from the repository `source` for `issue`: the forge's push of `head` (`sha`, or `sha` less
    its commits that only copy main, `_without_echoes`) and pull request, then its land row and transition (`made`:
    where the commit came from, kept in `landed_for`; `where`: the same, in the body). False when the forge's writes
    are off or it cannot land: the pass stops, and nothing changes.

    An issue that tries an outside pull request (its `public_pr` mark, playbooks.yml `marks`) lands as a draft
    (`Forge.land`'s `draft`), which core.integrator never merges nor brings up to date, and its merge check holds
    pending "Trial" (lifecycle.yml `waits.merge`, core.gate `_issue_waits`): nothing reaches main before the public
    merge, and the import brings it in after. New (STK-5702): the control plane had no outside change to try."""
    title = f"{issue}: {issue_row.data.get('title') or 'the reviewed change'}"
    less = (f", less its {len(made['dropped'])} commits that only copy main's files, which wait for a review at "
            f"`{head}`: the passed range with those commits skipped" if head != sha else "")
    trial = _trial(issue_row, policy)
    body = (f"Lands {issue} at `{head}`: `{sha}`, the commit {latest['name']} passed{less}.\n\n"
            f"The agent that made it may not push, so Mandately opened this pull request {where}."
            + (f"\n\nIt is a draft: {issue} tries {trial} against main. The import brings it in once {trial} "
               "merges." if trial else ""))
    try:
        got = forge.land(repo, issue, head, source, title, body, **({"draft": True} if trial else {}))
    except (WritesOff, NotImplementedError):
        return False                            # writes are off, or this forge cannot land: nothing changes
    except Unpermitted as err:                  # the connection may not push it: a person lands it, asked once
        _refuse(issue_row, issue, sha, repo, _by_hand(issue, sha, latest, where, err), ledger, now, res,
                ask={"key": f"{MARK}{issue}:{sha}:unpermitted",
                     "what": f"Land {sha[:7]} of {issue} by hand: {_cannot(err)}.",
                     "why": f"{latest['name']} passed it, and {err.why}.", "how": list(err.how),
                     "if_no_answer": f"{issue}'s passed commit stays unlanded, so {issue} stays open."})
        return True
    except (Refused, ValueError) as err:        # the forge's own reason, before any write
        _refuse(issue_row, issue, sha, repo, f"Not landed at {sha[:7]}: {getattr(err, 'why', None) or err}", ledger,
                now, res)
        return True
    except Exception as err:  # noqa: BLE001 - a land the forge did not make is tried again on the next pass
        res.failed.append(f"{issue}: not landed at {sha[:7]}: {err}")
        return True
    ledger.set_mark(mark(issue, repo), sha)
    _pushed(issue_row, issue, sha, repo, ledger, now)
    if got.get("state") == "open":
        return True                             # open at this commit already: nothing new
    if got.get("state") == "reopened":
        _reopened(got, sha, latest, issue, policy, ledger, now, res)
        return True
    opened = got.get("state") == "opened"
    res.opened += opened
    res.updated += not opened
    c = {"ref": got["ref"], "repo": repo, "number": got["number"], "sha": head, "title": title, "issue": issue,
         "issue_from": "title"}
    row = integrator._land_row(c, policy, ledger, now)
    row.data["landed_for"] = {"role": "Lander", "head": head, "branch": got.get("branch"), **made,
                              "at": now.isoformat()}
    ledger.put(row)
    less = f" less its commits that only copy main's files ({head[:7]})" if head != sha else ""
    ledger.record(Transition(row.id, now, row.state, LANDER.id, LANDER.type, from_state=row.state,
                             event=f"{MARK}{issue}:{sha}", verdict="record",
                             rule=f"{RULE}.{'opened' if opened else 'updated'}",
                             reason=(f"Opened {got['ref']} from {sha[:7]}{less}, the commit {latest['name']} passed."
                                     if opened else f"Moved {got['ref']} to {sha[:7]}{less}, the newer commit "
                                     f"{latest['name']} passed.")))
    return True


def _trial(row: Row, policy: PolicySet) -> str:
    """The outside pull request issue row `row` tries against main: its `public_pr` mark (playbooks.yml `marks`), else
    ""."""
    marks = policy.playbooks.waits if policy.playbooks else WAIT_MARKS
    return str((row.data.get("metadata") or {}).get(marks["public_pr"]) or "").strip()


def _looked(again: dict, issue: str, repo: str | None, ledger: Ledger) -> None:
    """Keep that the closed change `relands` names for `issue` in `repo` was looked at once more, whatever comes of it."""
    if (issue, repo) in again:
        ledger.set_mark(AGAIN + again.pop((issue, repo))[1], "looked")


def _reopened(got: dict, sha: str, latest: dict, issue: str, policy: PolicySet, ledger: Ledger, now: datetime,
              res: Result) -> None:
    """The forge reopened the closed pull request at `sha` (`relands`): its land row is open again, with
    `lander.reopened`."""
    row = ledger.get(f"git:{got['ref']}")
    if row is None:
        return
    row.state, row.closed = policy.change_state("pr.opened") or "open", None
    ledger.put(row)
    res.opened += 1
    ledger.record(Transition(row.id, now, row.state, LANDER.id, LANDER.type, from_state=policy.change_state("pr.closed"),
                             event=f"{MARK}{issue}:{sha}:reopened@{now.isoformat()}", verdict="record",
                             rule=f"{RULE}.reopened",
                             reason=f"Reopened {got['ref']} at {sha[:7]}, the commit {latest['name']} passed: it closed "
                                    f"unmerged while another change of {issue} merged."))


def _nowhere(row: Row, issue: str, sha: str, ledger: Ledger, now: datetime) -> None:
    """A passed commit of agent work (an agent's run worked on the issue) that no clone this Lander reads holds on an
    agent branch of its issue: said once per commit, on the issue's row (`lander.unfound`) and on the issue (`tell`),
    never marked landed, so it lands once a clone holds it. On STK-2024 on 2026-11-17 the pass of 18c281ec was only in a
    worker's clone, and Mandately held it in `built` without a word. A commit a person or a session pushed, on work no
    agent ran on, is theirs to land, and stays unsaid."""
    event = f"{MARK}{issue}:{sha}:unfound"
    if any(t.event == event for t in ledger.transitions(row.id)):
        return
    why = (f"Passed {sha[:7]}, which no clone this Lander reads holds on an agent branch of {issue}, so it is not "
           "landed. It lands once its agent branch holds it.")
    row.data.setdefault(UNTOLD, []).append({"sha": sha, "why": why, "quiet": False})
    ledger.put(row)
    ledger.record(Transition(row.id, now, row.state, LANDER.id, LANDER.type, from_state=row.state, event=event,
                             verdict="record", rule=f"{RULE}.unfound", reason=why))


def _refuse(row: Row, issue: str, sha: str, repo: str | None, why: str, ledger: Ledger, now: datetime,
            res: Result, quiet: bool = False, ask: dict | None = None) -> None:
    """A review not landed: its reason on the issue's row, once per commit, and kept there for the issue to be told
    (`tell`); `repo` is the repository the commit was found in (the one its review counts under, `latest`), None or
    "" when it was found in none; `quiet`: main has the commit already, which nobody needs waking for; `ask`: the git
    connection may not push it, so a person is asked to land it (core.permits `ask`'s fields), recorded as
    `lander.unpermitted`."""
    res.refused += 1
    row.data.setdefault(UNTOLD, []).append({"sha": sha, "why": why, "quiet": quiet, **({"ask": ask} if ask else {})})
    if ask:                                     # the git connection may not push it: kept until it lands (`_pushed`)
        row.data.setdefault(UNPERMITTED, {})[repo or ""] = {"sha": sha, "at": now.isoformat()}
    if quiet:                                   # main has it: carried, as the control plane's `on_main` (core.closing)
        row.data.setdefault(ON_MAIN, {})[repo or ""] = sha
    ledger.put(row)
    ledger.set_mark(mark(issue, repo), sha)
    ledger.record(Transition(row.id, now, row.state, LANDER.id, LANDER.type, from_state=row.state,
                             event=f"{MARK}{issue}:{sha}:refused", verdict="refuse",
                             rule=f"{RULE}.{'unpermitted' if ask else 'refused'}", reason=why))


def _pushed(row: Row, issue: str, sha: str, repo: str | None, ledger: Ledger, now: datetime) -> None:
    """`sha` of `issue` landed in `repo`: a commit the git connection could not push there before (UNPERMITTED) is kept
    no more, and the ask that a person land it closes as moved (core.permits), whoever pushed it."""
    held = (row.data.get(UNPERMITTED) or {}).get(repo or "")
    if held is None:
        return
    row.data[UNPERMITTED].pop(repo or "")
    if not row.data[UNPERMITTED]:
        row.data.pop(UNPERMITTED)
    ledger.put(row)
    key = f"{MARK}{issue}:{held.get('sha')}:unpermitted"
    a = ledger.get(permits.row_id(issue, key))
    if a is not None and a.closed is None:
        asks.moot(a, f"{sha[:7]} of {issue} is landed, so nobody needs to land it by hand.", now, f"{a.id}#landed", ledger)


def land_one(forge, clones, issue: str, sha: str, repo: str, policy: PolicySet, ledger: Ledger,
             now: datetime) -> str:
    """The doctor's land (heals.yml `land_push`, `mand runner land`): the passed commit `sha` of `issue` in `repo` that
    the git connection could not push (UNPERMITTED), landed as a pass lands one (`_land`), with this process's git
    connection. The stack runs it as the doctor, whose own key stands in for the connection's (core.doctor), so the
    push and the pull request are the doctor's, and the merge check reads the change as any other: a held path, such as
    a workflow file, still waits for the owner's `go`. What it did, in a sentence. ValueError for a commit it may not
    land: one no person was asked to land, or one the zones' clones do not hold."""
    issue = issue.upper()
    row = reads.mine(ledger, ledger.get(f"board:{issue}")) if ledger.get(f"board:{issue}") is not None else None
    held = (row.data.get(UNPERMITTED) or {}).get(repo) if row is not None else None
    if row is None or row.closed is not None or not held or held.get("sha") != sha:
        raise ValueError(f"{issue} has no passed commit {sha[:7]} in {repo} that the git connection may not push, so "
                         "there is nothing to land")
    review = next((r for r in reversed(row.data.get("reviews") or []) if r.get("sha") == sha and r.get("word") == PASS),
                  None)
    if review is None:
        raise ValueError(f"No review passed {sha[:7]} of {issue}, so it is not landed")
    found = clones.find(issue, sha, [repo]) if clones else None
    if found is None or found.repo != repo or found.source is None:
        raise ValueError(f"No clone holds {sha[:7]} of {issue} on an agent branch, so it is not landed")
    res = Result()
    if not _land(forge, str(found.source), repo, issue, sha, review, row,
                 {"from": found.branch, "by": "doctor"}, sha, "from the agents' clones", policy, ledger, now, res):
        raise ValueError("The git connection's writes are off, or it cannot land, so nothing is landed")
    if res.refused:
        return f"{sha[:7]} of {issue} is still not landed: {row.data.get(UNTOLD, [{}])[-1].get('why', '')}"
    if res.failed:
        return f"{sha[:7]} of {issue} is not landed yet: {res.failed[-1]}"
    return f"Landed {sha[:7]} of {issue} in {repo}: its pull request is open, and its merge check reads it as any other."


def _cannot(err: Unpermitted) -> str:
    """What the git connection may not do, in a few words."""
    if str(err.permission).startswith("workflow"):
        return f"the App cannot push `{permits.WORKFLOWS}*`"
    return f"the git connection may not push it without `{err.permission}`"


def _by_hand(issue: str, sha: str, latest: dict, where: str, err: Unpermitted) -> str:
    """What the issue is told once about a passed commit the git connection may not push: why, and the commands a
    person runs to land it (the forge's `how`)."""
    run = (f" From a clone that holds {sha[:7]} (it came {where}), with your own access, run:\n"
           f"{permits.commands(err.how)}\n" if err.how else " ")
    return (f"{_cannot(err)[:1].upper()}{_cannot(err)[1:]}: a person lands it. {latest['name']} passed {sha[:7]}, and "
            f"{err.why}, so it is not landed, and Mandately does not push it again.{run}"
            f"{'The pull request' if err.how else 'A pull request'} whose title names {issue} is read as any change of "
            f"{issue}.")


def tell(board, policy: PolicySet, ledger: Ledger, register: list[Role], post: permits.Post | None = None,
         now: datetime | None = None) -> tuple[int, list[str]]:
    """Say each refusal on its issue, once (STK-3381): (how many were said, "<issue>: <why>" for each the board did not
    take, tried again on the next pass). A refusal reached the ledger only, so the issue got no word and the commit
    was never landed (30 refusals on 16 issues in two days). The control plane asked its Conductor about every refused
    land but one main already had, which got a note (its cp/steps/land.py `ask` and `on_main`: "a bare /note woke
    nobody"). Here the reason is one comment on the issue; with lifecycle.yml `landing.refused` naming a role of the
    register, it wakes that role's agent there instead, unless main has the commit already or the issue closed. The
    watch calls it with the board when its writes beyond the five are on; with writes off the refusals wait.
    A commit the git connection may not push (`lander.unpermitted`) is a person's to land, which no agent can: its
    reason is a comment, never a wake, and a person is asked once through the watch's ask poster `post` (core.permits);
    with asks off this pass (`post` None) the ask waits for a pass that may ask, and the comment is not said twice."""
    waiting = [reads.mine(ledger, r) for r in reads.peek(ledger, "request") if r.data.get(UNTOLD)]
    if board is None or not waiting:
        return 0, []
    told, failed = 0, []
    role = next((r for r in register if policy.landing_refused and r.name.lower() == policy.landing_refused.lower()
                 and r.agent), None)
    who = None
    if role is not None and offers(board, "runs"):
        try:
            found = core_agents.named(role.agent, board.people(), policy.aliases)
            who = found.id if found else None
        except Exception as err:  # noqa: BLE001 - a failed read is tried again on the next pass
            return 0, [f"landing.refused: could not read who is on the board: {err}"]
    if policy.landing_refused and who is None:
        failed.append(f"landing.refused names {policy.landing_refused}, which no agent on the board acts as: each "
                      "refusal is a comment on its issue")
    for row in waiting:
        issue, left = row.id.removeprefix("board:"), []
        for n, r in enumerate(row.data[UNTOLD]):
            try:
                if r.get("ask"):                # a person lands it: said once, then asked once
                    if not r.get("said"):
                        board.comment(issue, r["why"])
                        r["said"] = True
                        told += 1
                    asked, why = permits.ask(issue, policy=policy, ledger=ledger, now=now or datetime.now(timezone.utc),
                                             post=post, **r["ask"])
                    if why:
                        failed.append(f"{issue}: the ask to land {str(r['sha'])[:7]} by hand: {why}")
                    if not asked:
                        left.append(r)
                    continue
                if who is not None and not r.get("quiet") and row.closed is None:
                    board.wake(issue, who, r["why"])
                else:
                    board.comment(issue, r["why"])
            except NotImplementedError:
                left += row.data[UNTOLD][n:]    # this board cannot write: they wait
                break
            except Exception as err:  # noqa: BLE001 - a comment the board refused is said on the next pass
                failed.append(f"{issue}: its refused land at {str(r['sha'])[:7]}: {err}")
                left.append(r)
                continue
            told += 1
        if left:
            row.data[UNTOLD] = left
        else:
            row.data.pop(UNTOLD)
        ledger.put(row)
    return told, failed


def _repo(name: str, repos: list[str]) -> str | None:
    """The git connection's repository a run names: itself, or the one whose name it is (`api` for `wexby/api`)."""
    if name in repos:
        return name
    named = [r for r in repos if name and r.rsplit("/", 1)[-1] == name]
    return named[0] if len(named) == 1 else None
