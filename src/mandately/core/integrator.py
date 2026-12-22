# SPDX-License-Identifier: BUSL-1.1
"""The Integrator's merge (STK-2689): what passed the gate merges with no person in between.

Once the git connection merges (`merges`, with writes on), each watch pass, after it posts the merge checks, merges
each open change that is not a draft (a draft pull request is its author's until they mark it ready for review, so it
is never merged or brought up to date; STK-3042, 2026-11-11: a person's draft session change passed its check and
was about to merge) whose merge check it posted as `success` at the change's current head, when every check the default
branch requires is green at that head (`Forge.unmet`). It merges in the order the changes passed: when a pass first
posted `success` at that head (a mark `passed:<ref>`, dropped once the check no longer passes there). It merges at that
head only (`Forge.merge`), so a push in between makes the forge refuse. The merge is recorded on the change's land row
(`integrator.merged`), as done by Mandately for the Integrator role; the forge's own `pr.merged` follows on a later
pass. Each record of the Integrator's carries the head it is about in its data's `sha`. A change merges once: a merged
change is no longer open, and the mark `merged:<ref>` keeps a later pass in the same window from asking again. A
required check that is not green yet is waited for: nobody is woken for it. A change of an agent's that has not passed
because its merge check waits on a person's word (`look`, `go`, `consent`: WORD_WAITS) has its required checks read
too, and a red there goes to its builder at once (`_red`, as below), so neither the person nor the builder waits on
the other for a head that fails. When the forge does not let Mandately read
which checks are required, nothing merges: the checks reported so far are not them (right after a push, none has
reported), and each pass says so in one line per head, naming the access needed. A merge the forge refused is tried
again on each pass, so a change the Integrator freed without a new commit still merges.

When the forge refuses, selection.yml's `refused` table decides what is done (`refused`, core.selection OWN, STK-3605;
the default pack's rows where the team's file has none): `update` or `leave`, by the facts `own_change` (a person's own
change, below), `behind` (the forge's `behind` capability: being behind its base is why it would not merge, and it
merges cleanly) and `go_given` (a person's `go` counts for it at its head as the merge check counts one, core.gate
`go_from`, an update kept by classes.yml `update_keeps` included, or a person's `release` was taken on the issue it
names), each read only when a row needs it. The deciding row's `why` ends the land row's record. The default pack's
rows keep what was done before: an agent's change is updated, and a person's own change is left to them. A fact that
cannot be read decides nothing new: on a forge without `behind` the change is left, as `leave` does; a forge that
cannot say yet is asked again on the next pass, with nothing recorded. For an agent's change, `update` is, once per
head (STK-2985), what the control plane's `cp/steps/land.py` restack did for a change behind main:
- a change behind its base that merges cleanly, where being behind is why the forge refused it (the base requires its
  branches to be up to date), is brought up to date through the forge (`Forge.update_branch`, at the head the merge
  check judged), with no agent (`integrator.updated`, the mark `updated:<ref>`). The forge's new head needs its own
  merge check, which keeps the review and the `go` given before the update while the change adds and removes the
  same lines (classes.yml `update_keeps`, core.gate), so an update costs no second review;
- a change in conflict with its base gets one recovery job: the agent of the register's role that may `build` (the role
  named Lander first) is woken on the change's issue, naming the files changed on both sides and the issue's consent
  scope, the bounds it resolves within (`integrator.recovery`, the mark `recovery:<ref>`). Resolving it is judgement.
  Not so a conflict over copies of main's files alone (K36, STK-5115): where the Lander found copies of main a board
  runtime made at the head it landed (`landed_for.echoes`, core.engine `echoes_at`), that head is brought up to date
  by the forge (`Forge.update_echoes`): the commits that only copy main taken out, the base merged in with each copy
  at the base's version, and the merge pushed while the branch is still at that head (`integrator.updated`, as
  above). The new head needs its own merge check like any update: the copies are out of the fingerprint (core.engine
  `change_of`), so a review and a `go` given before it carry over while it adds and removes the same lines, and
  otherwise it waits for a new review. A conflict over any other file goes to the builder, with those files named.
  The control plane's pick skipped a commit that only echoed main (tools/land.py:262-266, `echoes_main` :150-159),
  and a conflict in its restack went to its Integrator (:442-494); the merge over the copies is new.
  A change whose box check runs on its merge with the base (core.minter, `cloud.merged`) can conflict before its
  merge check passes: that check waits on the box, so the forge never refuses it. The Minter's first try then opens
  the same recovery job for that head (`recover`, STK-5233), under the same mark, so none opens here again.
A change whose merge check passed and none of whose required checks started (each `expected`: GitHub runs a pull
request's checks on its merge with the base, so a change in conflict gets none), while the forge started no run of its
checks there (`Forge.started`, read last: a required check that sums the others up, a job that needs every lane, reports
only once they end, so it is expected all the while they run; from 2026-11-15 to 11-17, 44 of the 75 pull request runs
of mandately's CI that were cancelled were running ones the Integrator took for never started, and its update cancelled;
a forge without the read leaves it to the required checks), is not waiting for its checks. Once
lifecycle.yml's `change.unstarted_after_min` has gone since it passed at its head (none: never), it is asked about
once for that head, as above: brought up to date
when it merges cleanly and being behind is why, else, in conflict, one recovery job, naming the files changed on both
sides (the mark `unstarted:<ref>`; a forge that cannot say yet is asked again on the next pass). A person's own change
stays theirs (below). The control plane's rule for land PRs: `held.stale` restacked a land PR main had moved past, 10
minutes on, by a rebase with lease (policy/lifecycle.yml, cp-land's `land.py restack`), and a conflict went to the
Integrator after the restack (STK-3042: two land changes sat in conflict for an hour with their checks never started).
Anything else (a check not green, a review or merge queue the base requires, a forge that cannot update, a change
still refused after its update, a conflict with no agent that may build, or an agent's change a `leave` row leaves), the
Integrator agent is woken on the change's issue through the board's `wake`, with the
forge's reason, once per head (`integrator:<ref>`), and the refusal is recorded on the land row (`integrator.refused`).
Mandately writes no code into a change: the forge's own update merges the base in, and a conflict goes to an agent. A
change that names no issue, or a board that cannot wake an agent, leaves the refusal in the pass's lines, once per head.

A refusal for a required check that "is expected" (adapters.base `Refused.expected`) at a head whose checks are green
is read with the forge's `behind` first (K45, STK-5014). Behind its base, it waits as `behind`, its records saying it
must be brought up to date in place of the forge's words, and the table decides as above: under a strict rule (the
base requires its branches to be up to date) a retry at that head cannot pass (mandately#673 and #676 on 2026-12-06,
"2 of 2 required status checks are expected", each behind with both checks green). Not behind, it waits as `pending`
and is tried again each pass, with no record and nobody woken. A head an agent was woken about, or a recovery job
opened for, is still brought up to date once a head where the forge reads it as behind and a `refused` row says
`update` (`_woken_behind`): STK-4745 and STK-4795 were refused for a rule, main moved, and every later pass skipped
the head until the owner merged main in by hand. The control plane restacked a land PR behind main right before
anyone was asked again (cp/steps/land.py:676-693 `restack`).

A person's own change is theirs (STK-3042): one a person people.yml names opened (the owner, or a holder of a role,
by the login that opened it, as core.engine reads a session's landing, even when an agent's co-author line types its
commits `agent`; `person_of`) is merged once it passes, and nothing else: the Integrator opens no recovery job for its
conflict and tells no agent about its red checks, and under the default pack's `refused` rows never brings it up to
date. A merge the forge refused is recorded once per head on its land row (`integrator.refused`, saying it is theirs),
and nobody is woken. The control plane's rule: a person's session PR merged on CI alone, "no board comment, no wake,
no ask" (gate/gatekeeper.py `session_pass`), and a person's PR was its author's to rebase, never restacked
(cp/steps/land.py, "A person's PR ... is its author's to rebase"); its restack and conflict retries were for land PRs
only (policy/lifecycle.yml `kinds: [land]`). A change from a login people.yml does not name is the agents' as above.
A team's `refused` row may bring a person's own change up to date (`update`, STK-3605): only when the forge says being
behind is why (`Forge.update_branch` refuses otherwise, and it is left), once per head (`updated:<ref>`); the new head
needs its own merge check, and the `go` given before it still counts there while the change adds and removes the same
lines (`update_keeps`), so it merges on a later pass with no person. Its conflict is recorded on its land row as
theirs, naming the files the forge gave: no recovery job, nobody woken. New: the control plane had no such rule (a
person's PR was always its author's to rebase); on 2026-11-14 and 11-15 a session brought 11 of the owner's pull
requests up to date by hand, each with his `go` and green checks, while the session's own landing script does so for
40 minutes at most.

What the control plane's gate does beside this (STK-3031):
- a required check sensitive.yml lists as known red in the change's repository (`known_red`) holds nothing, whatever
  its state: the change merges as if it were green. The merge check itself is never one;
- a required check that came back red (RED_STATES) is told, once per head, to the agent of the role that may `build`
  (the Lander first) on the change's issue, with each red check's failed step and the end of its log, read through the
  forge (`Forge.failures`, redacted before it is written): an agent cannot open a run's log. Under each check, a line
  each, the other jobs of its run that went red, with how they ended, their steps and their logs' end: a check that
  only collects other jobs' results names in its log only which (STK-3587). When the log cannot be read, the note says
  so. It is recorded on the land row (`integrator.red`, the mark `red:<ref>`); with no issue or no
  such agent, the note is in the pass's lines instead. The change still waits for its checks.
  Before it is told, a red head gets a fresh run there (lifecycle.yml `change.red_retry`, on unless `false`;
  STK-3609), since a red main fixed since, or a flaky job, leaves a change red that its own code did not make so
  (STK-3608: #234 sat red 36 hours at two heads, each merging cleanly with a newer main, until an agent merged main
  by hand). A change behind its base that merges cleanly, where being behind is why the forge would refuse it (the
  base requires its branches up to date), is brought up to date through the forge (`Forge.update_branch`, as
  `_update`, recorded as `integrator.fresh`); any other has the failed jobs of the runs behind its red checks run
  again (`Forge.red_runs`, `Forge.rerun_failed`). The update is once per head and never at the head an update of
  Mandately's made (its `made`: the change's first head seen after the update, whatever brought it up to date); the
  failed jobs run again up to lifecycle.yml `change.reruns` times a head (2 by default, the `n` of the mark
  `fresh:<ref>`), and an update spends none of them (STK-4843: mandately#603 sat red 4.5 hours on a flaky test after its
  one fresh run went on an update). Only a red that comes back on the last of them is told. After that, an agent's ask
  through its `rerun` tool (the mark `rerun-ask:<ref>`, `asked_rerun`) runs them again while the head has re-runs
  left, and a red that comes back on that run is told again at the same head (its `red:<ref>` is cleared); the ask is
  refused on the land row once they are spent (`integrator.rerun`), so no person is asked for it.
  A red head in conflict with its base gets none and is told at once (no recovery job: its agent reads the red), as
  is one whose re-run the forge turned away. A re-run turned away for a permission the git connection lacks (GitHub's
  `actions: write`, adapters.base `Unpermitted`) is a person's instead: they are asked once, with the run's page and
  the command they run (core.permits), the fresh run is theirs (`fresh:<ref>`, `how` "person"), and only a red that
  comes back on it is told (STK-4125: STK-3979's re-run waited 4.5 hours for someone to notice; the owner chose a
  person over a new grant, 2026-11-23). With asks off that pass, its agent hears the red, as before. A re-run turned
  away because its run is still going (GitHub's 403 "This workflow is already running", adapters.base RUN_GOING) is a
  wait: nobody is asked, no re-run is counted, and a later pass runs it once the run has ended (STK-4455, STK-4870).
  A person's own change gets none, and a change that waits for main (below) waits first. The control plane had no
  rule for a red that main is not red in: it told the Conductor
  (gate/gatekeeper.py:3571-3579), and restacked only a change held on main's red once main was green
  (policy/lifecycle.yml:632, STK-1036) or a change behind main while no check failed (policy/lifecycle.yml:618,
  `held.stale.retry`, read only while no part fails, cp/landrows.py:142-144). This is new behaviour;
- an issue whose board metadata `land_with` names other issues (keys, such as `WX-12, WX-14`) lands with them: the
  issues named, both ways and on through theirs, are one set, and none of its changes merges until every issue of the
  set has a change open or merged, and every open one has passed its merge check with its required checks green. Then
  they merge in the order they passed. A set that waits is recorded once per head on the land row
  (`integrator.land_with`, the mark `with:<ref>`), naming what it waits for;
- one merge per repository each pass: once a change merged in a repository, the others there wait for the next pass,
  which reads main again (the gate's one merge at a time);
- where lifecycle.yml's `main.holds` rows say `same_check` (`main_holds`: by default, a change no person opened),
  a change whose own red checks are all red on main too (core.mainline
  `red`: by check and by job, read through the forge's `red_jobs` where it has it) waits for main: its agent is not
  told to fix it, the wait is recorded once per head and red (`integrator.main_red`, the mark `mainheld:<ref>`), and
  once main is green again it is brought up to date once, as a change behind its base is; then its own checks
  decide (the control plane's `main_holds` and its restack on a green main, gate/gatekeeper.py:1805, :3574). A change
  green in its own checks is never held by main's red, and a person's own change is theirs.

The Integrator agent is the agent of the register's role that may `land` (core.roles), as the board names it
(core.plans `acts_as`). With either connection's writes off, nothing is merged, updated or woken; with `merges` off,
Mandately merges nothing and only keeps when each change passed.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from mandately.adapters.base import RUN_GOING, NotStarted, Refused, Unpermitted, WritesOff, offers
from mandately.core import checks, engine, gate, mainline, minter, permits, plans, selection, waits
from mandately.core.events import NAMES_ISSUE, Actor
from mandately.core.ledger import Ledger, Row, Transition
from mandately.core.policy import WAITS, PolicySet
from mandately.core.roles import Role
from mandately.evidence import redact

BOT = Actor("mandately", "Mandately", "bot")
PASSED, MERGED, WOKEN = "passed:", "merged:", "integrator:"     # the marks: when it passed, merged, Integrator woken
UPDATED, RECOVERY = "updated:", "recovery:"                     # brought up to date, a recovery job opened
RULE, REFUSED = "integrator.merged", "integrator.refused"
UPDATE_RULE, RECOVERY_RULE = "integrator.updated", "integrator.recovery"
# What stops a change the forge refused for a required check that "is expected" while it reads it as behind its base:
# under a strict rule a retry at that head cannot pass, whatever its checks say (mandately#673 and #676, 2026-12-06)
BEHIND_SAID = "it is behind its base, and a merge at this head cannot pass until it is brought up to date"
RED, WITH = "red:", "with:"                                     # a red check told about, a land set's wait recorded
UNSTARTED = "unstarted:"                # a change whose checks never started, asked about once for its head
NOT_STARTED = "expected"                # a required check that never reported at the head (Forge.unmet)
RED_RULE, WITH_RULE = "integrator.red", "integrator.land_with"
FRESH, FRESH_RULE = "fresh:", "integrator.fresh"   # a head given a fresh run: {sha, how, made, n}, n re-runs a head
RERUN_ASK, RERUN_RULE = "rerun-ask:", "integrator.rerun"    # an agent's ask to re-run its red head: {sha, by, at}
NO_RUN_RULE = "integrator.no_run"       # a change with no run of its checks that Mandately could not start (`_no_run`)
MAIN_RULE = "integrator.main_red"       # a change that waits for main: red only where main is red too
RED_STATES = ("failure", "error", "timed_out", "cancelled", "action_required")  # a check that came back red
VERDICTS = ("failure", "error", "timed_out", "startup_failure")     # the ends that are a verdict, without `main.red`
VOID = "noverdict:"                     # a red head read for a verdict once: {sha, red, void}
AGAIN, AGAIN_RULE = "again:", "integrator.again"    # a told red run again once main moved past a fix: its head
LAND_WITH = re.compile(r"[A-Za-z][A-Za-z0-9_]*-\d+")             # an issue key in metadata `land_with`


@dataclass
class Result:
    merged: int = 0         # changes merged
    woken: int = 0          # Integrator runs started for a refused merge
    updated: int = 0        # changes behind their base brought up to date through the forge
    recovering: int = 0     # recovery jobs opened for a change in conflict with its base
    red: int = 0            # agents told why a required check is red
    fresh: int = 0          # red changes given one fresh run (an update, or their failed jobs again) before that
    failed: list[str] = field(default_factory=list)     # "<ref>: <why>": tried again on the next pass


def may_merge(forge) -> bool:
    """Does this forge merge: the `merge` capability, `merges` on and its writes not off?"""
    return offers(forge, "merge") and bool(forge.merges) and forge.writes is not False


def run(forge, board, changes: list[dict], passing: list[dict], policy: PolicySet, ledger: Ledger,
        register: list[Role], now: datetime, post: permits.Post | None = None) -> Result:
    """One pass: keep when each of `passing` (the open `changes` whose posted merge check is `success` at their head)
    passed, then merge them in that order, waking the Integrator about each refusal. `post`: the watch's ask poster,
    for a write only a person can make (core.permits); None while asks are off."""
    res = Result()
    order = _passed(changes, passing, ledger, now)
    if not may_merge(forge):
        return res
    merged, woken = ledger.marks(MERGED), ledger.marks(WOKEN)
    updated, recovering = ledger.marks(UPDATED), ledger.marks(RECOVERY)
    told, waited = ledger.marks(RED), ledger.marks(WITH)
    asked, passed = ledger.marks(UNSTARTED), ledger.marks(PASSED)
    waits = ledger.marks(mainline.HELD)
    fresh = _made(changes, ledger)
    mains: dict[str, dict] = {}                 # repo -> what is red on its main now, read once a pass
    words = _word_waits(changes, passing, told, policy, ledger)
    reads: dict[str, list[str] | Exception] = _unmet_many(
        forge, policy, [c for c in order if not c.get("draft") and merged.get(MERGED + c["ref"]) != c["sha"]] + words)
    def unmet(c: dict) -> list[str] | Exception:    # each change's required checks, read once a pass
        if c["ref"] not in reads:
            reads[c["ref"]] = _unmet(forge, policy, c)
        return reads[c["ref"]]
    for c in words:                             # red under a person's word: its builder hears now, not after the word
        _red_under_word(c, unmet(c), mains, forge, board, policy, ledger, register, now, res)
    sets = _land_sets(ledger) if order else {}
    done: set[str] = set()                      # the repositories a change merged in this pass
    for c in order:
        ref, sha = c["ref"], c["sha"]
        if c.get("draft"):
            continue                            # a draft is its author's: never merged or updated until it is ready
        if merged.get(MERGED + ref) == sha:
            continue                            # merged already
        stop = _held(c, policy, ledger, now)
        if stop:                                # its work is held: nothing merges, updates or wakes until a release
            _wait(c, "held", stop, policy, ledger, now)
            continue
        if c["repo"] in done:
            continue                            # one merge per repository a pass: the next pass reads main again
        got = unmet(c)
        if isinstance(got, PermissionError):    # the requirements are unreadable: what reported so far is not them
            res.failed.append(f"{ref}: did not merge at {sha[:7]}: {got}")
            continue
        if isinstance(got, Exception):
            res.failed.append(f"{ref}: could not read its required checks: {got}")
            continue
        if got:
            red = [u for u in got if _state(u) in RED_STATES]
            logs = Logs(forge, c, red)          # each red check's failures, read once a pass and only when needed
            if not red:
                _ran(c, fresh, ledger)          # a person's re-run started: a red after it goes to the agent
            if red and main_holds(c, policy) == "same_check":
                if c["repo"] not in mains:
                    mains[c["repo"]] = mainline.red(c["repo"], ledger)
                state = _on_main(c, red, mains[c["repo"]], waits, forge, board, policy, ledger, register, now, res,
                                 logs)
                if state:
                    continue                    # it waits for main, or was brought up to date now main is green
            mine = person_of(c.get("author"), policy) is None     # a person reads their own CI: no log is read
            void = bool(red) and mine and _no_verdict(c, red, logs, policy, ledger)
            if not (not red and all(_state(u) == NOT_STARTED for u in got) and _waits_why(c, ledger) == "no_run"):
                _wait(c, "no_verdict" if void else "red" if red else "pending", "; ".join(red or got), policy, ledger,
                      now)                      # `no_run` stays while no check of its head has reported
            if void and mine:                   # a job that ended with no verdict: CI's re-run, never its builder
                if policy.red_retry:
                    _fresh(c, red, fresh, forge, policy, ledger, now, res, post)
            elif red and told.get(RED + ref) != sha and mine:
                if not (policy.red_retry and _fresh(c, red, fresh, forge, policy, ledger, now, res, post)):
                    _red(c, red, forge, board, policy, ledger, register, now, res, logs)   # a person reads their own CI
            elif red and mine and asked_rerun(c, red, fresh, forge, policy, ledger, now, res):
                pass                            # its agent asked for its failed jobs again, within the commit's cap
            elif red and mine and policy.red_retry and ledger.marks(AGAIN).get(AGAIN + ref) != sha:
                _again(c, red, forge, policy, ledger, now, res)     # told already: once more after main's fix
            elif policy.unstarted_after is not None and all(_state(u) == NOT_STARTED for u in got) and \
                    asked.get(UNSTARTED + ref) != sha and \
                    sha not in (updated.get(UPDATED + ref), recovering.get(RECOVERY + ref)) and \
                    now - datetime.fromisoformat(json.loads(passed.get(PASSED + ref) or "{}").get("at") or
                                                 now.isoformat()) >= policy.unstarted_after and \
                    not _started(forge, c, res):
                before, who = len(res.failed), person_of(c.get("author"), policy)
                if who is not None or not _update(c, forge, board, policy, ledger, register, now, res):
                    _no_run(c, who, board, policy, ledger, register, now, res)   # nothing Mandately can start it by
                if len(res.failed) == before:
                    ledger.set_mark(UNSTARTED + ref, sha)
            continue                            # a required check is not green yet: it waits
        set_waits = _set_waits(c, sets.get(_issue(c) or "", set()), changes, passing, unmet, merged, policy, ledger)
        if set_waits:                           # its own name: `waits` holds main's HELD marks for the whole loop
            if waited.get(WITH + ref) != sha:
                _set_wait(c, set_waits, policy, ledger, now)
            _wait(c, "land_set", "; ".join(set_waits), policy, ledger, now)
            continue                            # its land set has not passed yet
        try:
            commit = forge.merge(c["repo"], c["number"], sha)
        except (WritesOff, NotImplementedError):
            return res                          # writes are off, or this forge cannot merge: nothing changes
        except Refused as r:
            who = person_of(c.get("author"), policy)
            if sha in (woken.get(WOKEN + ref), recovering.get(RECOVERY + ref)):
                if updated.get(UPDATED + ref) != sha:   # the table still reads it: behind, it is brought up to date
                    _woken_behind(c, who, r.why, forge, board, policy, ledger, register, now, res)
                continue                        # an agent has heard about this head already: it is tried again
            unsure: list[str] = []
            back = _behind(forge, c, unsure) if getattr(r, "expected", False) else selection.NOT_COMPARED
            if back is False:                   # a required check has not reported, and it is not behind: it waits
                _wait(c, "pending", r.why, policy, ledger, now)
                continue                        # tried again on the next pass, and nobody is woken
            known = back if isinstance(back, bool) else None    # behind, read once; else the table reads it
            verdict, why, later = refused(c, who, forge, policy, ledger, known) if not unsure else ("", "", True)
            if later:                           # the forge cannot say yet whether being behind is why: next pass
                res.failed.append(f"{ref}: did not merge at {sha[:7]} ({r.why.rstrip('.')}), and the forge cannot "
                                  "say yet whether being behind its base is why: asked again on the next pass")
                continue
            if verdict == "update" and updated.get(UPDATED + ref) != sha and \
                    _update(c, forge, board, policy, ledger, register, now, res, why, who, r.why):
                continue                        # brought up to date, its conflict recovered or theirs, or tried again
            said = why if verdict != "update" else ""    # an update the forge would not make: as before, no row's why
            words = BEHIND_SAID if known else r.why     # behind: what stops it, in place of the forge's words
            if who is not None:
                _theirs(c, words, who, policy, ledger, now, said, behind=bool(known))
                woken[WOKEN + ref] = sha
                continue                        # a person's own change: theirs to bring up to date or resolve
            _refused(c, words, forge, board, policy, ledger, register, now, res, said)
            _wait(c, "behind" if known else "rule" if getattr(r, "rule", False) else "refused", words, policy, ledger,
                  now)
            continue
        except Exception as err:  # noqa: BLE001 - a merge the forge did not make is tried again on the next pass
            res.failed.append(f"{ref}: {err}")
            continue
        res.merged += 1
        done.add(c["repo"])
        ledger.set_mark(MERGED + ref, sha)
        merged[MERGED + ref] = sha
        row = _land_row(c, policy, ledger, now)
        j = row.data.get("judged") or {}
        check = {"check": dict(j)} if j.get("sha") == sha else {}  # what its check required at the head (STK-3280)
        row.data["merged_for"] = {"role": "Integrator", "head": sha, "commit": commit, "at": now.isoformat(), **check}
        ledger.put(row)
        ledger.record(Transition(row.id, now, row.state, BOT.id, BOT.type, from_state=row.state,
                                 event=f"{WOKEN}{ref}:{sha}:merged", verdict="record", rule=RULE,
                                 reason=f"Merged at {sha[:7]} for the Integrator: its merge check passed and its "
                                        "required checks are green.",
                                 data={"sha": sha, **check}))
    return res


def _passed(changes: list[dict], passing: list[dict], ledger: Ledger, now: datetime) -> list[dict]:
    """Keep when each passing change first passed at its head, drop the marks of changes that no longer pass or are
    no longer open, and give the passing changes in the order they passed."""
    marks = ledger.marks(PASSED)
    at: dict[str, str] = {}
    for c in passing:
        name, held = PASSED + c["ref"], json.loads(marks.get(PASSED + c["ref"]) or "{}")
        if held.get("sha") != c["sha"]:
            held = {"sha": c["sha"], "at": now.isoformat()}
            ledger.set_mark(name, json.dumps(held))
        at[c["ref"]] = held["at"]
    for name in marks.keys() - {PASSED + r for r in at}:
        ledger.set_mark(name, None)
    open_refs = {c["ref"] for c in changes}
    for prefix in (MERGED, WOKEN, UPDATED, RECOVERY, RED, WITH, UNSTARTED, FRESH, VOID, AGAIN, minter.AGAIN,
                   mainline.HELD):
        for name in ledger.marks(prefix).keys() - {prefix + r for r in open_refs}:
            ledger.set_mark(name, None)         # merged or closed: its mark goes with it
    return sorted(passing, key=lambda c: (at[c["ref"]], c["ref"]))


def _unmet(forge, policy: PolicySet, c: dict) -> list[str] | Exception:
    """The required checks not green at change `c`'s head, each "<name>: <state>", less those sensitive.yml lists as
    known red in its repository (the merge check itself never is); the error when the forge could not read them."""
    try:
        got = forge.unmet(c["repo"], c["sha"]) if offers(forge, "unmet") else []
    except Exception as err:  # noqa: BLE001 - a failed read must not stop the pass
        return err
    return _less_known(forge, policy, c, got)


def _less_known(forge, policy: PolicySet, c: dict, got: list[str]) -> list[str]:
    own = forge.check_context
    return [u for u in got if _name(u) == own or not policy.known_red(c["repo"], _name(u))]


def _unmet_many(forge, policy: PolicySet, changes: list[dict]) -> dict[str, list[str] | Exception]:
    """`_unmet` for each of `changes` by its ref, from a forge that reads several heads in one call (`unmet_many`):
    the changes a pass may merge, read before it goes through them, so the pass does not wait for one forge answer
    after another. {} from a forge without it, or when the call itself failed: each is then read as it comes."""
    if not offers(forge, "unmet") or not changes:
        return {}
    try:
        got = forge.unmet_many([(c["repo"], c["sha"]) for c in changes])
    except Exception:  # noqa: BLE001 - a failed read must not stop the pass; `_unmet` reads each and says why
        return {}
    out: dict[str, list[str] | Exception] = {}
    for c in changes:
        r = got.get((c["repo"], c["sha"]))
        if isinstance(r, Exception):
            out[c["ref"]] = r
        elif r is not None:
            out[c["ref"]] = _less_known(forge, policy, c, list(r))
    return out


def _name(unmet: str) -> str:
    return unmet.rsplit(": ", 1)[0]


def _state(unmet: str) -> str:
    return unmet.rsplit(": ", 1)[-1]


def person_of(author, policy: PolicySet) -> str | None:
    """The person whose own change it is: the login that opened it (an Actor, or its id), as people.yml names them
    (the owner, or a holder of a role), even when an agent's co-author line types it `agent`; None for an agent's, a
    bot's or a login people.yml does not name. Also a commit's author address, by people.yml's aliases."""
    login = author.id if isinstance(author, Actor) else author
    if not login or isinstance(author, Actor) and author.type == "bot":
        return None
    who = policy.person(str(login))
    if policy.is_agent(who):
        return None
    return who if who in policy.owner or any(who in held for held in policy.roles.values()) else None


def refused(c: dict, who: str | None, forge, policy: PolicySet, ledger: Ledger,
            behind: bool | None = None) -> tuple[str, str, bool]:
    """What selection.yml's `refused` table (core.selection OWN, the default pack's where the team's file has none)
    says of open change `c`, whose merge check passed, whose required checks are green and whose merge the forge
    refused: (`update` or `leave`, the deciding row's `why`, later). `who` is the person whose own change it is
    (`person_of`), or None. Its facts, each read only when a row needs it: `own_change`, `behind` (the forge's
    `behind` capability) and `go_given` (`go_given`). A row a fact left unread could make hold decides nothing new:
    `leave`, its why saying which fact, for a forge without that read; `later` true, for a forge that has it and cannot
    say yet (None, or a failed read), so the change is asked about again on the next pass with nothing recorded, as
    `_update` asks again a forge that cannot say yet. `behind`: the fact as the caller read it already, else None.
    Without the table, as before: an agent's change is updated and a person's left."""
    rows, _ = policy.refused or ((), {})
    if not rows:
        return ("update" if who is None else "leave"), "", False
    unsure: list[str] = []                      # the facts a read the forge has could not settle yet
    got, row, unread = selection.decide(list(rows), selection.Facts({
        "own_change": lambda: who is not None,
        "behind": lambda: _behind(forge, c, unsure) if behind is None else behind,
        "go_given": lambda: go_given(c, who, policy, ledger)}))
    if got is selection.NOT_COMPARED:
        why = f"{str(row['why']).rstrip('.')}, but {', '.join(unread)} could not be read, so it is left"
        return "leave", why, bool(set(unread) & set(unsure))
    return str(got), str(row["why"]), False


def _behind(forge, c: dict, unsure: list[str]):
    """The fact `behind`: the forge says being behind its base is why it would not merge change `c` at its head, and it
    merges cleanly (`Forge.behind`). NOT_COMPARED from a forge without that read; NOT_COMPARED, named in `unsure`, from
    one that cannot say yet (None) or whose read failed."""
    if not offers(forge, "behind"):
        return selection.NOT_COMPARED
    try:
        got = forge.behind(c["repo"], c["number"], c["sha"])
    except Exception:  # noqa: BLE001 - a forge that cannot say yet is asked again on the next pass
        got = None
    if got is None:
        unsure.append("behind")
        return selection.NOT_COMPARED
    return bool(got)


def go_given(c: dict, who: str | None, policy: PolicySet, ledger: Ledger) -> bool:
    """The fact `go_given`: a person's `go` counts for change `c` at its head, as the merge check counts one
    (core.gate `go_from`, a go kept through an update by classes.yml `update_keeps` included), for either right a merge
    waits for, the owner's (a held path) or `go`, with `who`'s own go not counted for `go` under `own_go: false`; or a
    person's `release` the engine took on the issue `c` names (`command.release`, never an agent's, so never the
    Reviewer's delegated agree nor the release recorded on it, core.selection RELEASES). A change that names no issue
    counts the go on the change alone."""
    issue = _issue(c)
    if any(gate.go_from(c["ref"], issue, c["sha"], right, policy, ledger, who) for right in ("owner", "go")):
        return True
    return bool(issue) and any(t.rule == "command.release" and t.verdict == "proceed" and engine._person(t, policy)
                               for t in engine.history(f"board:{issue}", ledger))


def _woken_behind(c: dict, who: str | None, refusal: str, forge, board, policy: PolicySet, ledger: Ledger,
                  register: list[Role], now: datetime, res: Result) -> None:
    """A merge the forge refused again at a head an agent was woken about, or a recovery job opened for, and not
    brought up to date at yet: the `refused` table is still read, so a change the forge reads as behind its base
    (`_behind`) is brought up to date where its row says `update`, once a head (`updated:<ref>`). Anything else waits
    as it was, and nobody is woken again.

    Why: STK-4745 (mandately#611) and STK-4795 (mandately#612) were refused for a rule, their Integrator woken; main
    moved, and every later pass skipped the head, so the table never read `behind` and the owner merged main in by
    hand (K45, STK-5014). Port: cp/steps/land.py:676-693 `restack`, which restacked a land PR behind main
    (`restacked`, :605) right before anyone was asked again."""
    if _behind(forge, c, []) is not True:
        return
    verdict, why, _ = refused(c, who, forge, policy, ledger, True)
    if verdict == "update":
        _update(c, forge, board, policy, ledger, register, now, res, why, who, refusal)


def _because(why: str) -> str:
    """The deciding `refused` row's why, as the last sentence of a land row's reason; "" without one."""
    return f" {why.rstrip('.')}." if why else ""


def _theirs(c: dict, why: str, who: str, policy: PolicySet, ledger: Ledger, now: datetime, said: str = "",
            files: list[str] | None = None, behind: bool = False) -> None:
    """A merge the forge refused for `who`'s own change: recorded on its land row, once for its head, with the files
    changed on both sides when the forge found it in conflict (`files`) and the `refused` row's why (`said`), and kept
    as the wait `behind` when the forge read it as behind its base (`behind`). Nothing is updated and nobody is woken:
    it is theirs."""
    ref, sha = c["ref"], c["sha"]
    ledger.set_mark(WOKEN + ref, sha)
    row = _land_row(c, policy, ledger, now)
    ledger.put(row)
    both = f" Changed on both sides: {', '.join(files) or 'none named'}." if files is not None else ""
    ledger.record(Transition(row.id, now, row.state, BOT.id, BOT.type, from_state=row.state,
                             event=f"{WOKEN}{ref}:{sha}:theirs", verdict="record", rule=REFUSED,
                             reason=f"Not merged at {sha[:7]}: {why.rstrip('.')}. It is {who}'s own change, so they "
                                    f"bring it up to date or resolve it; no agent is woken.{both}{_because(said)}",
                             data={"sha": sha}))
    _wait(c, "conflict" if files is not None else "behind" if behind else "refused", why if files is None else
          f"changed on both sides: {', '.join(files) or 'none named'}", policy, ledger, now)


def _wait(c: dict, why: str, said: str, policy: PolicySet, ledger: Ledger, now: datetime) -> None:
    """Keep on change `c`'s land row why it passed its merge check and has not merged, as the forge said it this pass
    (`data.judged.waits`: the reason by name, core.policy FORGE_WAITS, the forge's words `said`, and since when), the
    time anew only when the reason changes at its head: a `change.waits` row reads it in place of `passed` (core.reactions
    `waits_why`), so the role that can act on it is woken, and nobody for a reason no row names. A person's own change
    keeps `own`, the forge's reason in its words, but for `held`: it is theirs, and nobody is woken. Nothing when the
    row's merge check is no longer `passed` at this head (core.watch `_judged` keeps that, before this pass reads it).
    A person's own change that is red keeps `own_red`, which a row may say on its issue: still nobody is woken.
    New: the control plane's land row stalled to its Conductor 40 minutes after every part passed, whatever held it
    (policy/lifecycle.yml:624), and read no forge reason there."""
    row = ledger.get(f"git:{c['ref']}")
    j = (row.data.get("judged") or {}) if row is not None else {}
    if j.get("sha") != c["sha"] or j.get("why") != "passed":
        return
    if why != "held" and person_of(c.get("author"), policy) is not None:
        why, said = "own_red" if why == "red" else "own", f"{why}: {said}"
    was = j.get(WAITS) or {}
    if (was.get("why"), was.get("detail")) == (why, said):
        return
    j[WAITS] = {"why": why, "detail": said, "since": was["since"] if was.get("why") == why else now.isoformat()}
    ledger.put(row)


def _waits_why(c: dict, ledger: Ledger) -> str | None:
    """The reason `_wait` keeps on change `c`'s land row at its head, by name, or None."""
    row = ledger.get(f"git:{c['ref']}")
    j = (row.data.get("judged") or {}) if row is not None else {}
    return (j.get(WAITS) or {}).get("why") if j.get("sha") == c["sha"] else None


def _held(c: dict, policy: PolicySet, ledger: Ledger, now: datetime) -> str:
    """Why change `c` waits for its work, in a few words, or "": a `hold` stands on the change, its issue or an issue
    above it (core.engine `held`, a `go` lifting it for the change as the merge check reads one), or its issue or one
    above it is parked as lifecycle.yml's `waits.merge` rows read a park (core.waits `merge`). The merge check reads a
    hold on the change and its issue, and a park of its issue, itself (core.gate); this reads the work above them too,
    as a `hold` stops a tree (STK-3600 on 2026-11-16: its request's appetite hold stood, and its passed change woke the
    Conductor). New: the control plane's land row read no hold above its issue."""
    issue = _issue(c)
    row = ledger.get(f"board:{issue}") if issue else None
    if row is None:
        return ""
    tree = engine.lineage(row.id, row.data.get("parent"), ledger)
    who = engine.held([f"git:{c['ref']}", *tree], ledger, policy, also=("go",), for_word="go")
    if who:
        return f"{who} said `hold` on {issue} or an issue above it"
    for rid in tree:                            # a park the merge rows hold, on its issue or above it
        up = ledger.get(rid)
        got = waits.merge(up, policy, ledger, checks.instant(now), ("parked",)) if up is not None and \
            (up.closed is None or rid == row.id) else None
        if got is not None:
            return got[1] if rid == row.id else f"{rid.removeprefix('board:')} above it {got[1]}"
    return ""


def main_holds(c: dict, policy: PolicySet) -> str:
    """The verdict of lifecycle.yml's `main.holds` rows on change `c`: `same_check` (a change red only where main is
    red waits for main), or `none`. Its fact: `own_change`, a person people.yml names opened it (`person_of`)."""
    got = selection.Facts({"own_change": lambda: person_of(c.get("author"), policy) is not None})
    return str(selection.decide(policy.main.holds, got)[0])


def _issue(c: dict) -> str | None:
    """The issue change `c` is for: the one its title, its branch or the board's run its branch names."""
    return c.get("issue") if c.get("issue_from", "title") in NAMES_ISSUE else None


# The merge check's waits on a person's word (core.gate `Check.why`): a red required check under one goes to its
# builder at once, as a passed change's does (`_red`), not once the word is given. mandately#618 (STK-4799) waited on
# the owner's look on 2026-12-04 while two of its checks were red, and nobody was told until a session read them. So
# does one under a box wait whose verdict is in (core.minter `verdict_in`): the product's #2111 (STK-5887) was red in
# `parent-tests` from 22:54Z on 2026-12-16 under its box FAIL, then its record pass, and nobody was told (STK-5968).
WORD_WAITS = ("look", "go", "consent")


def _word_waits(changes: list[dict], passing: list[dict], told: dict[str, str], policy: PolicySet,
                ledger: Ledger) -> list[dict]:
    """The open changes of agents (a person's own change is theirs) that are not drafts, have not passed, wait on a
    person's word at their head (WORD_WAITS, as core.watch `_judged` keeps the merge check's reason, or once their box
    check passes: `then`, core.gate `_box_waits`) or on a box check whose verdict is in (a FAIL or a record run's pass:
    core.minter `verdict_in`), and whose red there nobody was told of yet. The control plane's gate judged CI's part
    beside the box's at each head, so a red CI failed its check whatever the box said (gate/gatekeeper.py:2710-2711,
    :2794-2795)."""
    ids, out = {c["ref"] for c in passing}, []
    for c in changes:
        if c.get("draft") or c["ref"] in ids or told.get(RED + c["ref"]) == c["sha"] or \
                person_of(c.get("author"), policy) is not None:
            continue
        row = ledger.get(f"git:{c['ref']}")
        j = (row.data.get("judged") or {}) if row is not None else {}
        if j.get("sha") == c["sha"] and (j.get("why") in WORD_WAITS or j.get("then") in WORD_WAITS
                                          or minter.verdict_in(j)):
            out.append(c)
    return out


def _red_under_word(c: dict, got: list[str] | Exception, mains: dict[str, dict], forge, board, policy: PolicySet,
                    ledger: Ledger, register: list[Role], now: datetime, res: Result) -> None:
    """Tell change `c`'s builder (`_red`) when a required check is red at its head (`got`, its unmet checks) while its
    merge check waits on a person's word. A red that main has too, or one only through jobs that ended with no verdict,
    waits for the word as before: after it, the passed change waits for main or for CI's re-run (`run`)."""
    red = [u for u in got if _state(u) in RED_STATES] if isinstance(got, list) else []
    if not red:
        return
    if c["repo"] not in mains:
        mains[c["repo"]] = mainline.red(c["repo"], ledger)
    logs = Logs(forge, c, red)
    if all(_name(u) in mains[c["repo"]] for u in red) or _no_verdict(c, red, logs, policy, ledger):
        return
    _red(c, red, forge, board, policy, ledger, register, now, res, logs)


def _red(c: dict, red: list[str], forge, board, policy: PolicySet, ledger: Ledger, register: list[Role],
         now: datetime, res: Result, logs: "Logs | None" = None) -> None:
    """A required check of change `c` came back red: tell the agent of a role that may build, on its issue, which step
    failed and how its log ends, once for its head and again after each re-run its agent asked for. The record keeps
    the failed tests its logs name (`tests`, by lifecycle.yml `main.test_line`), which `shared` compares with other
    reds."""
    ref, sha, logs = c["ref"], c["sha"], logs or Logs(forge, c, red)
    n = reruns_at(json.loads(ledger.marks(FRESH).get(FRESH + ref) or "{}"), sha)    # a red after an asked re-run
    got = logs.got()
    lines = [f"- {u}{_clause(*got.get(_name(u), ([], None)))}" for u in red]     # with its jobs below it, "  - ..."
    tests = logs.tests(policy)
    row = _land_row(c, policy, ledger, now)
    ledger.put(row)
    ledger.record(Transition(row.id, now, row.state, BOT.id, BOT.type, from_state=row.state,
                             event=f"{WOKEN}{ref}:{sha}:red{f':{n}' if n else ''}", verdict="record", rule=RED_RULE,
                             reason=f"A required check is red at {sha[:7]}:\n" + "\n".join(lines),
                             data={"sha": sha, **({"tests": tests} if tests else {})}))
    ledger.set_mark(RED + ref, sha)
    _wait(c, "red", "; ".join(red), policy, ledger, now)
    issue = _issue(c)
    wakes = offers(board, "runs")       # the watch gives the board only where the gate writes (core.writing)
    try:
        agent = _builder(board, policy, register) if wakes and issue else None
    except Exception as err:  # noqa: BLE001 - a failed read is tried again on the next pass
        res.failed.append(f"{ref}: could not read who is on the board: {err}")
        ledger.set_mark(RED + ref, None)
        return
    if agent is None:
        res.failed.append(f"{ref}: a required check is red at {sha[:7]}: "
                          + "; ".join(x[2:].replace("\n  - ", "; ") for x in lines))
        return
    try:
        board.wake(issue, agent.id, red_text(ref, sha, lines))
    except NotImplementedError:
        return                                  # this board cannot: recorded, nobody told
    except Exception as err:  # noqa: BLE001 - a request the board refused is tried again on the next pass
        res.failed.append(f"{ref}: the note about its red check: {err}")
        ledger.set_mark(RED + ref, None)
        return
    res.red += 1


def _on_main(c: dict, red: list[str], main: dict, waits: dict[str, str], forge, board, policy: PolicySet,
             ledger: Ledger, register: list[Role], now: datetime, res: Result, logs: "Logs | None" = None) -> bool:
    """Change `c` is red in `red` (its required checks, "<name>: <state>"). True when it waits for main: every check
    it is red in is red on main too (`main`: core.mainline `red`), or every failed test its logs name failed on main
    too (`main_tests`: main's jobs and the change's can differ by name alone, as `tests (2/3)` and `tests (1/1)` do
    when a pull request runs fewer test files, STK-4129), recorded once for its head and those reds. True too when it
    waited at this head and main is green again: it is brought up to date once (`_update`). False when the red is its
    own: its agent hears it as before."""
    ref, sha = c["ref"], c["sha"]
    mark = json.loads(waits.get(mainline.HELD + ref) or "{}")
    names = [_name(u) for u in red]
    if main and offers(forge, "red_jobs"):
        try:
            names = list(forge.red_jobs(c["repo"], sha)) or names
        except Exception:  # noqa: BLE001 - judged by its required checks alone
            pass
    names = [n for n in names if not policy.known_red(c["repo"], n)]
    tests = (logs or Logs(forge, c, red)).tests(policy) if main and names and not all(n in main for n in names) \
        else []
    on_main = main_tests(main)
    if main and tests and set(tests) <= set(on_main):
        names = sorted({on_main[t] for t in tests})     # the jobs of main's that failed them
    if main and names and all(n in main for n in names):
        rows = sorted({main[n].id for n in names})
        if mark.get("sha") != sha or mark.get("rows") != rows:
            ledger.set_mark(mainline.HELD + ref, json.dumps({"sha": sha, "rows": rows, "names": names}))
            at = sorted({str(main[n].data.get("latest") or main[n].data.get("sha"))[:7] for n in names})
            row = _land_row(c, policy, ledger, now)
            ledger.put(row)
            ledger.record(Transition(row.id, now, row.state, BOT.id, BOT.type, from_state=row.state,
                                     event=f"{WOKEN}{ref}:{sha}:main:{'+'.join(rows)}", verdict="record", rule=MAIN_RULE,
                                     reason=f"Red at {sha[:7]} only where main is red too: {', '.join(names)} (main at "
                                            f"{', '.join(at)}). It waits for main: nobody is told to fix it, and it is "
                                            "brought up to date once main is green.",
                                     data={"sha": sha}))
        _wait(c, "main_red", ", ".join(names), policy, ledger, now)
        return True
    if mark.get("sha") != sha:
        return False
    before = len(res.failed)                    # main is green again where it waited: one update, then its own checks
    done = _update(c, forge, board, policy, ledger, register, now, res)
    if len(res.failed) == before:
        ledger.set_mark(mainline.HELD + ref, None)
    return done


class Logs:
    """Why change `c`'s red checks are red, read through the forge's `failures` once, when first needed (`got`): {check:
    (steps, tail, jobs)}, {} from a forge without it or a read that failed (the note then says the log was not
    readable)."""

    def __init__(self, forge, c: dict, red: list[str]):
        self.forge, self.c, self.red, self._got = forge, c, red, None

    def got(self) -> dict:
        if self._got is None:
            try:
                self._got = self.forge.failures(self.c["repo"], self.c["sha"], [_name(u) for u in self.red]) \
                    if offers(self.forge, "failures") else {}
            except Exception:  # noqa: BLE001 - said in the note: the log was not readable
                self._got = {}
        return self._got

    def tests(self, policy: PolicySet) -> list[str]:
        """The failed tests the red checks' logs and their jobs' name (core.mainline `tests_in`), sorted."""
        out: set[str] = set()
        for steps, tail, *more in self.got().values():
            out.update(mainline.tests_in(tail, policy))
            for _, _, _, t in (more[0] if more else []):
                out.update(mainline.tests_in(t, policy))
        return sorted(out)


def verdicts(policy: PolicySet) -> tuple[str, ...]:
    """The ends that are a verdict on a check: lifecycle.yml `main.red`, else VERDICTS. Any other end (cancelled, at
    its time limit too, skipped) is none, as core.mainline reads main."""
    return policy.main.red or VERDICTS


def _no_verdict(c: dict, red: list[str], logs: Logs, policy: PolicySet, ledger: Ledger) -> bool:
    """Is change `c` red at its head only through jobs that ended with no verdict (`verdicts`)? Each red check ended so
    itself (`cancelled`), or ended with a verdict while the jobs of its run that went red beside it all ended with none
    and its own log names no failed test (a check that sums other jobs up fails for them, STK-3587). Read once for a
    head and its reds (the mark `noverdict:<ref>`), since it reads the logs. mandately#450 on 2026-11-20 (`tests (1/2)`
    cancelled) and #474 on 11-23 (`pages (2/2)` cancelled, twice) were red so, and their builders were told to fix a
    red that was no verdict at all: the merge check's summing-up `check` ended `failure` for them."""
    ref, sha, said = c["ref"], c["sha"], sorted(red)
    mark = json.loads(ledger.marks(VOID).get(VOID + ref) or "{}")
    if (mark.get("sha"), mark.get("red")) == (sha, said):
        return bool(mark.get("void"))
    ends, got = verdicts(policy), None
    void = True
    for u in red:
        if _state(u) not in ends:
            continue                            # cancelled itself: no verdict
        got = logs.got() if got is None else got
        steps, tail, *more = got.get(_name(u), ([], None))
        jobs = more[0] if more else []
        if not jobs or mainline.tests_in(tail, policy) or \
                any(str(ended).split(" ", 1)[0] in ends for _, ended, _, _ in jobs):
            void = False
            break
    ledger.set_mark(VOID + ref, json.dumps({"sha": sha, "red": said, "void": void}))
    return void


def main_tests(main: dict[str, Row]) -> dict[str, str]:
    """{test: the job of main's that failed it} for each failed test the open red rows of main keep (`main`: core.
    mainline `red`, by check and job)."""
    out: dict[str, str] = {}
    for row in {r.id: r for r in main.values()}.values():
        for job, f in (row.data.get("failed") or {}).items():
            for t in f.get("tests") or []:
                out.setdefault(str(t), str(job) if job in main else str(row.data.get("check")))
    return out


def shared(repo: str, ref: str, tests: list[str], since: datetime, policy: PolicySet, ledger: Ledger) -> list[str]:
    """The failed tests of `tests` (a red of change `ref` in `repo`) that failed somewhere else since `since`: in a red
    another change of the repository was told (its `integrator.red` record's `tests`, `_red`), in a box check of another
    change that failed (core.minter `failed_tests`), or on main (a `main` row's failed jobs, open or closed since).
    Such a red is not the change's own making: STK-4119, the product's #1678 and #1679 on 2026-11-23, red in the
    same eleven `test_sentry_setup.py` tests from a library release that broke main's tests too, though main ran none of
    them after it. [] when the change kept no test."""
    want = set(tests)
    if not want:
        return []
    seen: set[str] = set()
    for row in ledger.rows(kind="land"):       # a change closed before `since` was told nothing since
        if row.data.get("repo") != repo or row.id == f"git:{ref}" or (row.closed is not None and row.closed < since):
            continue
        for t in ledger.transitions(row.id):
            if t.rule == RED_RULE and t.at >= since:
                seen.update(want & set(t.data.get("tests") or ()))
    seen.update(want & set(minter.failed_tests(repo, since, ledger, policy, besides=ref)))
    for row in ledger.rows(kind="main"):
        if row.data.get("repo") == repo and (row.closed is None or row.closed >= since):
            seen.update(want & {t for f in (row.data.get("failed") or {}).values() for t in f.get("tests") or ()})
    return sorted(seen)


def fixed(repo: str, ref: str, tests: list[str], since: datetime, policy: PolicySet,
          ledger: Ledger) -> tuple[str, str] | None:
    """What shows that the fix of `tests` (failed in a red or a box check of change `ref` at `since`) is on main now,
    the first to come since: (the change or main's row that shows it, why in a few words), else None. Only a merge
    that shows the fix spends the one run after it (`again_due`, core.minter `again`): a merged change that changed the
    file of one of them (`tests/x.py::test_y`, `e2e/j4.spec.ts:12`), a merged change that failed one of them itself, or
    the tests stopped failing elsewhere (main's red row naming one closed by a pass, or another change that failed one
    passes since). Any other merge is not it: on 2026-11-23 the product's #1678 would have run again on an unrelated
    merge and stayed red, its one run spent before the library's pin merged (STK-4129's review)."""
    want, files = set(tests), test_files(tests)
    if not want:
        return None
    start = since - timedelta(days=policy.main.flaky_days)
    found: list[tuple[datetime, str, str]] = []
    for row in ledger.rows(kind="land"):
        if row.data.get("repo") != repo or row.id == f"git:{ref}" or (row.closed is not None and row.closed <= since):
            continue
        name, merged = row.id.removeprefix("git:"), bool(row.data.get("merged_sha")) and row.closed is not None
        if merged and files & set(row.data.get("paths") or ()):
            found.append((row.closed, row.id, f"{name} changed their file"))
            continue
        red, box = _failed_in(row, want, start, policy, ledger)
        if merged and (red or box):
            found.append((row.closed, row.id, f"{name} failed them too, and merged"))
            continue
        j = row.data.get("judged") or {}
        green = [datetime.fromisoformat(j["since"])] if red and j.get("conclusion") == "success" and \
            j.get("since") and datetime.fromisoformat(j["since"]) > red else []
        green += [t.at for t in ledger.transitions(row.id) if box and t.at > box and t.rule == "minter.verdict"
                  and t.reason.startswith(f"{minter.VERIFIED}: {minter.PASS}")]
        if green := [g for g in green if g > since]:
            found.append((min(green), row.id, f"{name} failed them too, and passes since"))
    for row in ledger.rows(kind="main"):
        if row.data.get("repo") == repo and row.closed is not None and row.closed > since and \
                not row.data.get("no_pass") and \
                want & {t for f in (row.data.get("failed") or {}).values() for t in f.get("tests") or ()}:
            found.append((row.closed, row.id, f"main's red in them closed ({row.data.get('check')})"))
    return min(found)[1:] if found else None


def _failed_in(row: Row, want: set[str], start: datetime, policy: PolicySet,
               ledger: Ledger) -> tuple[datetime | None, datetime | None]:
    """When change `row` last failed one of `want` since `start`: in a red its agent was told (`_red`), and in a box
    check (core.minter's verdict, by its last lines); None where it did not."""
    red = box = None
    for t in ledger.transitions(row.id):
        if t.at < start:
            continue
        if t.rule == RED_RULE and want & set(t.data.get("tests") or ()):
            red = t.at
        elif t.rule == "minter.verdict" and t.data.get("lines") and not t.reason.startswith(
                f"{minter.VERIFIED}: {minter.PASS}") and want & set(mainline.tests_in("\n".join(t.data["lines"]),
                                                                                       policy)):
            box = t.at
    return red, box


def told_at(ref: str, sha: str, ledger: Ledger) -> Transition | None:
    """The record that told change `ref`'s builder of its red at head `sha` (`_red`), or None."""
    return next((t for t in reversed(list(ledger.transitions(f"git:{ref}"))) if t.rule == RED_RULE
                 and t.data.get("sha") == sha), None)


def again_due(ref: str, repo: str, sha: str, policy: PolicySet, ledger: Ledger) -> tuple[str, list[str], str] | None:
    """Is a red told at change `ref`'s head `sha` due its one run after a fix: since it was told, something shows the
    fix of its failed tests is on main (`fixed`)? (the change or row that shows it, the tests, why) or None."""
    t = told_at(ref, sha, ledger)
    tests = list(t.data.get("tests") or ()) if t is not None else []
    got = fixed(repo, ref, tests, t.at, policy, ledger) if tests else None
    return (got[0], tests, got[1]) if got is not None else None


def test_files(tests: list[str]) -> set[str]:
    """The files failed tests are in: `tests/x.py::test_y` and `e2e/j4.spec.ts:12:3` name theirs first."""
    return {t.split("::", 1)[0].split(":", 1)[0] for t in tests}


def _again(c: dict, red: list[str], forge, policy: PolicySet, ledger: Ledger, now: datetime, res: Result) -> bool:
    """Change `c` was told its red at this head (`_red`), and since then something shows the fix of the failed tests it
    was told is on main (`again_due`): one fresh run, once for the head (the mark `again:<ref>`, set only then), as
    `_fresh` gives one: brought up to date when it is behind its base and merges cleanly, else its failed jobs run
    again. A red on that run is told to nobody again at this head; a new head is told as any. New: the control plane
    restacked only a change held on main's red once main was green (policy/lifecycle.yml:632, STK-1036); the product's
    #1678 kept a stale red on 2026-11-23 because its one fresh run came before the library's fix (STK-4119), and three
    box checks of STK-3920 needed a person's `recheck` each."""
    ref, sha = c["ref"], c["sha"]
    due = again_due(ref, c["repo"], sha, policy, ledger)
    if due is None:
        return False
    fix, tests, why = due
    ledger.set_mark(AGAIN + ref, sha)
    names, how = [_name(u) for u in red], ""
    try:
        got = forge.update_branch(c["repo"], c["number"], sha) if offers(forge, "merge") else {}
    except (WritesOff, NotImplementedError, Refused):
        got = {}
    except Exception as err:  # noqa: BLE001 - a forge that cannot say yet is asked again on the next pass
        ledger.set_mark(AGAIN + ref, None)
        res.failed.append(f"{ref}: could not bring it up to date at {sha[:7]}: {err}")
        return True
    if got.get("state") == "updated":           # the head it makes is that fresh run: no `_fresh` more there
        how = "brought up to date"
        ledger.set_mark(UPDATED + ref, sha)
        ledger.set_mark(FRESH + ref, json.dumps({"sha": sha, "how": "updated", "made": None}))
        _wait(c, "behind", "brought up to date: its new commit needs its own merge check", policy, ledger, now)
        res.updated += 1
    elif got.get("state") != "conflict" and offers(forge, "rerun_failed"):
        try:
            runs = [int(r) for r in forge.red_runs(c["repo"], sha, names)]
            for r in runs:
                forge.rerun_failed(c["repo"], r)
        except NotStarted as err:
            if err.kind != RUN_GOING:
                res.failed.append(f"{ref}: could not run its failed jobs again after a fix "
                                  f"({why}): {redact.text(str(err))[0]}")
                return False
            ledger.set_mark(AGAIN + ref, None)  # the run still goes: tried again once it has ended (STK-4870)
            return True
        except Exception as err:  # noqa: BLE001 - nothing ran again: the red stands, and its agent heard it
            res.failed.append(f"{ref}: could not run its failed jobs again after a fix "
                              f"({why}): {redact.text(str(err))[0]}")
            return False
        how = f"the failed jobs of run {', '.join(map(str, runs))} run again" if runs else ""
    if not how:
        return False
    res.fresh += 1
    row = _land_row(c, policy, ledger, now)
    ledger.put(row)
    ledger.record(Transition(row.id, now, row.state, BOT.id, BOT.type, from_state=row.state,
                             event=f"{WOKEN}{ref}:{sha}:again", verdict="record", rule=AGAIN_RULE,
                             reason=f"Red at {sha[:7]} in {', '.join(tests[:5])}"
                                    + (f" and {len(tests) - 5} more" if len(tests) > 5 else "")
                                    + f" when its agent was told, and since then {why}: {how}, once.",
                             data={"sha": sha, "fix": fix, "tests": tests}))
    return True


def _clause(steps: list[str], tail: str | None, jobs: list[tuple] | None = None) -> str:
    """What a red check's note says after its name: the steps that failed, and the end of its log, redacted. Then, a
    line each, the other jobs of its run that went red (`Forge.failures`), each by its name and how it ended with its
    own steps and log: a check that only collects other jobs' results names in its log only which (STK-3587)."""
    return (f" at step {', '.join(f'`{s}`' for s in steps)}" if steps else "") \
        + (f"; log tail: {redact.text(tail)[0]}" if tail else "; log not readable") \
        + "".join(f"\n  - `{job}` {ended}{_clause(s, t)}" for job, ended, s, t in jobs or [])


def red_text(ref: str, sha: str, lines: list[str]) -> str:
    """What the agent that may build hears about a change whose required check came back red."""
    return (f"{ref} has a required check that is red at `{sha}`:\n" + "\n".join(lines) + "\n"
            "Fix it on its branch, within its issue's consent. A known red check holds nothing: when this one is red "
            "on main too, say so on the issue instead.\n"
            "A new commit needs its merge check to pass again, and then Mandately merges it.")


def _land_sets(ledger: Ledger) -> dict[str, set[str]]:
    """{issue: every issue it lands with}: the issues each board row's metadata `land_with` names, both ways and on
    through theirs. Only issues in a set are keys."""
    links: dict[str, set[str]] = {}
    for kind in ("request", "build"):
        for row in ledger.rows(kind):
            meta = row.data.get("metadata")
            named = str(meta.get("land_with") or "") if isinstance(meta, dict) else ""
            me = row.id.removeprefix("board:").upper()
            for other in {m.group(0).upper() for m in LAND_WITH.finditer(named)} - {me}:
                links.setdefault(me, set()).add(other)
                links.setdefault(other, set()).add(me)
    sets: dict[str, set[str]] = {}
    for start in links:
        if start in sets:
            continue
        seen, todo = set(), [start]
        while todo:
            at = todo.pop()
            if at not in seen:
                seen.add(at)
                todo += links.get(at, set()) - seen
        for k in seen:
            sets[k] = seen
    return sets


def _set_waits(c: dict, issues: set[str], changes: list[dict], passing: list[dict], unmet, merged: dict[str, str],
               policy: PolicySet, ledger: Ledger) -> list[str]:
    """[line] what change `c`'s land set waits for: an issue with no change open or merged, or an open change that has
    not passed its merge check or whose required checks are not green. [] when it may merge, or is in no set."""
    if not issues:
        return []
    passed = {x["ref"] for x in passing}
    out = []
    for issue in sorted(issues):
        mine = [x for x in changes if (_issue(x) or "").upper() == issue]
        if not mine and not _landed(issue, policy, ledger):
            out.append(f"{issue} has no change open or merged")
        for x in mine:
            if x["ref"] == c["ref"] or merged.get(MERGED + x["ref"]) == x["sha"]:
                continue
            if x["ref"] not in passed:
                out.append(f"{x['ref']} ({issue}) has not passed its merge check")
            elif unmet(x):
                out.append(f"{x['ref']} ({issue}) waits for its required checks")
    return out


def _landed(issue: str, policy: PolicySet, ledger: Ledger) -> bool:
    """Has a change for `issue` merged, as the forge reported it or the Integrator merged it?"""
    state = policy.change_state("pr.merged")
    return any((r.data.get("issue") or "").upper() == issue and (r.state == state or "merged_for" in r.data)
               for r in ledger.rows("land"))


def _set_wait(c: dict, waits: list[str], policy: PolicySet, ledger: Ledger, now: datetime) -> None:
    """Record, once for its head, that change `c` waits for its land set."""
    ref, sha = c["ref"], c["sha"]
    row = _land_row(c, policy, ledger, now)
    ledger.put(row)
    ledger.record(Transition(row.id, now, row.state, BOT.id, BOT.type, from_state=row.state,
                             event=f"{WOKEN}{ref}:{sha}:land_with", verdict="record", rule=WITH_RULE,
                             reason=f"Passed at {sha[:7]}, and waits to land with its set: " + "; ".join(waits) + ".",
                             data={"sha": sha}))
    ledger.set_mark(WITH + ref, sha)


def _started(forge, c: dict, res: Result) -> bool:
    """Whether the forge started change `c`'s checks at its head (`Forge.started`, a run queued included), though every
    check its base requires is still expected there. False for a forge without the capability `started`; True, with a
    line, when it cannot say, so the next pass asks again."""
    if not offers(forge, "started"):
        return False
    try:
        return bool(forge.started(c["repo"], c["sha"]))
    except Exception as err:  # noqa: BLE001 - a forge that cannot say yet is asked again on the next pass
        res.failed.append(f"{c['ref']}: could not read whether its checks started at {c['sha'][:7]}: {err}")
        return True


def _update(c: dict, forge, board, policy: PolicySet, ledger: Ledger, register: list[Role], now: datetime,
            res: Result, said: str = "", who: str | None = None, refusal: str = "") -> bool:
    """The forge would not merge change `c`: bring it up to date with its base, or open one recovery job for its
    conflict; for `who`'s own change, its conflict is recorded as theirs instead (`_theirs`, with the forge's
    `refusal`). `said` is the `refused` row's why the records end with. False when neither applies and the Integrator
    is to hear about it, or the change is left to `who`."""
    ref, sha = c["ref"], c["sha"]
    if not offers(forge, "merge"):
        return False
    try:
        got = forge.update_branch(c["repo"], c["number"], sha)
    except (WritesOff, NotImplementedError, Refused):
        return False                            # not behind, nor in conflict, or the forge cannot update it
    except Exception as err:  # noqa: BLE001 - a forge that cannot say yet is asked again on the next pass
        res.failed.append(f"{ref}: could not bring it up to date at {sha[:7]}: {err}")
        return True
    if got.get("state") == "conflict":
        files = list(got.get("files") or [])
        if who is not None:                     # a person's own conflict: theirs to resolve, nobody woken
            _theirs(c, refusal, who, policy, ledger, now, said, files)
            return True
        echoes = engine.echoes_at(ledger.get(f"git:{ref}"), sha)
        if echoes and offers(forge, "update_echoes"):     # a conflict over main's copies alone is no builder's work
            try:
                got = forge.update_echoes(c["repo"], c["number"], sha, echoes)
            except (WritesOff, NotImplementedError, Refused):
                got = {}
            except Exception as err:  # noqa: BLE001 - a merge git could not make is tried again on the next pass
                res.failed.append(f"{ref}: could not bring it up to date over its copies of main at {sha[:7]}: {err}")
                return True
            if got.get("state") == "updated":
                dropped = len(got.get("dropped") or [])
                _updated(c, UPDATE_RULE, f"Brought up to date with its base at {sha[:7]} for the Integrator, each copy "
                                         f"of main's files at main's version ({', '.join(echoes)})"
                                         f"{f', and its {dropped} commits that only copied them taken out' if dropped else ''}"
                                         f": the new commit needs its own merge check.{_because(said)}",
                         policy, ledger, now, res)
                return True
            files = list(got.get("files") or files)
        return _recover(c, files, board, policy, ledger, register, now, res, said)
    if got.get("state") != "updated":
        return False
    _updated(c, UPDATE_RULE, f"Brought up to date with its base at {sha[:7]} for the Integrator: the new commit needs "
                             f"its own merge check.{_because(said)}", policy, ledger, now, res)
    return True


def _updated(c: dict, rule: str, reason: str, policy: PolicySet, ledger: Ledger, now: datetime, res: Result) -> None:
    """The forge took change `c`'s update at its head: recorded on its land row, once for the head (`updated:<ref>`).
    The head the update makes is a fresh run on the base as it is now, so a red there gets none more (`fresh:<ref>`,
    its `made` kept by `_made`)."""
    ref, sha = c["ref"], c["sha"]
    res.updated += 1
    ledger.set_mark(UPDATED + ref, sha)
    ledger.set_mark(FRESH + ref, json.dumps({"sha": sha, "how": "updated", "made": None}))
    row = _land_row(c, policy, ledger, now)
    ledger.put(row)
    ledger.record(Transition(row.id, now, row.state, BOT.id, BOT.type, from_state=row.state,
                             event=f"{WOKEN}{ref}:{sha}:{'updated' if rule == UPDATE_RULE else 'fresh'}",
                             verdict="record", rule=rule, reason=reason, data={"sha": sha}))
    if rule == UPDATE_RULE:
        _wait(c, "behind", "brought up to date: its new commit needs its own merge check", policy, ledger, now)


def _made(changes: list[dict], ledger: Ledger) -> dict[str, str]:
    """The `fresh:` marks, each update's kept with the head it made: the first head of the change seen after it."""
    fresh = ledger.marks(FRESH)
    for c in changes:
        name = FRESH + c["ref"]
        mark = json.loads(fresh.get(name) or "{}")
        if mark.get("how") == "updated" and not mark.get("made") and mark.get("sha") != c["sha"]:
            mark["made"] = c["sha"]
            fresh[name] = json.dumps(mark)
            ledger.set_mark(name, fresh[name])
    return fresh


def reruns_at(mark: dict, sha: str) -> int:
    """How many times the failed jobs of head `sha` ran again, by its `fresh:` mark: a person's re-run counts as one,
    an update as none (the head it made starts at none)."""
    if mark.get("sha") != sha or mark.get("how") not in ("rerun", "person"):
        return 0
    return int(mark.get("n") or 1)


def _fresh(c: dict, red: list[str], fresh: dict[str, str], forge, policy: PolicySet, ledger: Ledger, now: datetime,
           res: Result, post: permits.Post | None = None, asked: str | None = None) -> bool:
    """Change `c` is red at its head in `red` (its required checks, "<name>: <state>"), and does not wait for main: a
    fresh run there before its agent is told. Brought up to date when it is behind its base and merges cleanly
    (`Forge.update_branch`, as `_update`, but never a recovery job: a red head in conflict is told as a red), once for a
    head and never at the head an update of Mandately's made; else the failed jobs of the runs behind its red checks
    run again (`Forge.red_runs`, `Forge.rerun_failed`), up to lifecycle.yml `change.reruns` times for a head (`n` of
    its `fresh:<ref>` mark). An update spends none of them: the head it makes gets its own (STK-4843, mandately#603 sat
    red 4.5 hours on a flaky test after its one fresh run went on an update). `asked`: the agent whose ask
    (`RERUN_ASK`, the `rerun` tool) this is, which runs the failed jobs again and never updates. True when the fresh run
    started, a person was asked to start it (a re-run the git connection may not make, `_by_hand`), a run behind its
    red is still going (adapters.base RUN_GOING), or the forge could not say yet whether it merges (asked again on the
    next pass); False when its agent hears the red now.

    A run that still goes is a wait: no mark is set, so no re-run is counted against `change.reruns` and nobody is
    asked, and the next pass reads the checks again and runs its failed jobs once it has ended. Why: GitHub turns a
    re-run of a run that still goes away with a 403 ("This workflow is already running"), which was read as a missing
    `actions: write` and asked a person to re-run a run that was going (STK-4455, STK-4870). New: the control plane
    had no answer: it never re-ran CI itself (a re-run needed `actions: write`, STK-3979, STK-4118)."""
    ref, sha = c["ref"], c["sha"]
    mark = json.loads(fresh.get(FRESH + ref) or "{}")
    at = mark.get("sha") == sha
    if at and mark.get("how") == "person" and not mark.get("ran") and \
            any((a := ledger.get(x)) is not None and a.closed is None for x in mark.get("asks") or []):
        return True                             # a person is asked to re-run it: it waits for their run
    if at and mark.get("how") in ("person", "updated"):
        return False                            # their re-run came back red, or this head was updated away
    made, done = mark.get("made") == sha, reruns_at(mark, sha)
    names = [_name(u) for u in red]
    if not (at or made or asked):               # its first fresh run at this head: brought up to date when behind
        try:
            got = forge.update_branch(c["repo"], c["number"], sha) if offers(forge, "merge") else {}
        except (WritesOff, NotImplementedError, Refused):
            got = {}                            # not behind, or being behind is not why: its failed jobs run again
        except Exception as err:  # noqa: BLE001 - a forge that cannot say yet is asked again on the next pass
            res.failed.append(f"{ref}: could not bring it up to date at {sha[:7]}: {err}")
            return True
        if got.get("state") == "conflict":
            return False                        # it does not merge cleanly: its agent hears the red, as before
        if got.get("state") == "updated":
            res.fresh += 1
            _updated(c, FRESH_RULE, f"Red at {sha[:7]} in {', '.join(names)}, and behind its base: brought up to date "
                                    "for a fresh run before its agent is told. The new commit gets its own re-runs.",
                     policy, ledger, now, res)
            return True
    if done >= policy.reruns or not offers(forge, "rerun_failed"):
        return False
    try:
        runs = list(forge.red_runs(c["repo"], sha, names))
    except Exception as err:  # noqa: BLE001 - its agent hears the red as before
        res.failed.append(f"{ref}: could not read the runs behind its red checks at {sha[:7]}: {err}")
        return False
    started, theirs, asks_, going = [], [], [], []
    for run in runs:
        try:
            forge.rerun_failed(c["repo"], int(run))
        except (WritesOff, NotImplementedError):
            return False
        except Unpermitted as err:              # the git connection may not: a person re-runs it, asked once
            if (got := _by_hand(c, names, int(run), err, policy, ledger, now, res, post)):
                theirs.append(int(run))
                asks_.append(got)
            else:
                res.failed.append(f"{ref}: could not run the failed jobs of run {run} again: "
                                  f"{redact.text(str(err))[0]}")
        except NotStarted as err:               # the run still goes: a wait, tried again once it has ended
            if err.kind == RUN_GOING:
                going.append(int(run))
            else:
                res.failed.append(f"{ref}: could not run the failed jobs of run {run} again: "
                                  f"{redact.text(str(err))[0]}")
        except Exception as err:  # noqa: BLE001 - a re-run the forge turned away: its agent hears the red
            res.failed.append(f"{ref}: could not run the failed jobs of run {run} again: {redact.text(str(err))[0]}")
        else:
            started.append(int(run))
    n = done + 1
    if theirs and not started:
        res.fresh += 1
        ledger.set_mark(FRESH + ref, json.dumps({"sha": sha, "how": "person", "runs": theirs, "asks": asks_, "n": n}))
        row = _land_row(c, policy, ledger, now)
        ledger.put(row)
        ledger.record(Transition(row.id, now, row.state, BOT.id, BOT.type, from_state=row.state,
                                 event=f"{WOKEN}{ref}:{sha}:fresh:{n}", verdict="record", rule=FRESH_RULE,
                                 reason=f"Red at {sha[:7]} in {', '.join(names)}, and not behind its base: the git "
                                        f"connection may not run the failed jobs of run {', '.join(map(str, theirs))} "
                                        "again, so a person is asked to, once. A red on that run goes to the agent.",
                                 data={"sha": sha}))
        return True
    if not started:
        return bool(going)                      # no mark: the next pass reads its checks and runs them again
    res.fresh += 1
    ledger.set_mark(FRESH + ref, json.dumps({"sha": sha, "how": "rerun", "runs": started, "n": n}))
    row = _land_row(c, policy, ledger, now)
    ledger.put(row)
    why = f"on {asked}'s ask" if asked else "and not behind its base" if not made else "on the commit an update made"
    last = "A red on that run goes to the agent." if n >= policy.reruns else "A red on that run is run again once more."
    ledger.record(Transition(row.id, now, row.state, BOT.id, BOT.type, from_state=row.state,
                             event=f"{WOKEN}{ref}:{sha}:fresh:{n}", verdict="record", rule=FRESH_RULE,
                             reason=f"Red at {sha[:7]} in {', '.join(names)}, {why}: the failed jobs of run "
                                    f"{', '.join(map(str, started))} run again ({n} of {policy.reruns} for this "
                                    f"commit)" + (". " if asked else " before its agent is told. ") +
                                    ("" if asked else last),
                             data={"sha": sha, "rerun": n, **({"asked_by": asked} if asked else {})}))
    return True


def asked_rerun(c: dict, red: list[str], fresh: dict[str, str], forge, policy: PolicySet, ledger: Ledger,
                now: datetime, res: Result) -> bool:
    """An agent asked through its `rerun` tool for the failed jobs of change `c`'s red head to run again (the mark
    `rerun-ask:<ref>`, at that head): honoured while the head has re-runs left (lifecycle.yml `change.reruns`), else
    refused on the land row; the ask is taken once either way, and an ask at an older head is dropped. True when it ran
    them again."""
    ref, sha = c["ref"], c["sha"]
    ask = json.loads(ledger.marks(RERUN_ASK).get(RERUN_ASK + ref) or "{}")
    if not ask:
        return False
    if ask.get("sha") != sha:
        ledger.set_mark(RERUN_ASK + ref, None)  # asked at a head that is gone: a new commit runs its checks afresh
        return False
    ledger.set_mark(RERUN_ASK + ref, None)
    by = str(ask.get("by") or "an agent")
    if _fresh(c, red, fresh, forge, policy, ledger, now, res, asked=by):
        # a red that comes back on it is told again, at the same head; a run still going is run on a later pass
        ledger.set_mark(RED + ref, None)
        return True
    row = _land_row(c, policy, ledger, now)
    ledger.put(row)
    ledger.record(Transition(row.id, now, row.state, BOT.id, BOT.type, from_state=row.state,
                             event=f"{WOKEN}{ref}:{sha}:rerun-refused", verdict="refuse", rule=RERUN_RULE,
                             reason=f"{by} asked for the failed jobs at {sha[:7]} to run again, and this commit's "
                                    f"{policy.reruns} re-run(s) are spent, or none could start: a new commit gets "
                                    "its own.", data={"sha": sha, "asked_by": by}))
    return False


def _ran(c: dict, fresh: dict[str, str], ledger: Ledger) -> None:
    """Change `c` is not red at its head now: a re-run a person was asked for has started there, so the red that
    comes back after it goes to the agent (`_fresh`)."""
    name = FRESH + c["ref"]
    mark = json.loads(fresh.get(name) or "{}")
    if mark.get("how") == "person" and mark.get("sha") == c["sha"] and not mark.get("ran"):
        mark["ran"] = True
        fresh[name] = json.dumps(mark)
        ledger.set_mark(name, fresh[name])


def _by_hand(c: dict, names: list[str], run: int, err: Unpermitted, policy: PolicySet, ledger: Ledger, now: datetime,
             res: Result, post: permits.Post | None) -> str | None:
    """Ask a person once to run the failed jobs of `run` again, which the git connection may not (core.permits), on
    change `c`'s issue, with the run's page and the command: the ask's row id. None with no issue or no poster: its
    agent hears the red, as before. The change waits for that run while the ask is open (`_fresh`)."""
    issue = _issue(c)
    if not issue or post is None:
        return None
    key = f"rerun:{c['ref']}:{c['sha']}:{run}"
    asked, why = permits.ask(
        issue, key, f"Run the failed jobs of run {run} on {c['ref']} again: the git connection may not re-run CI.",
        f"{c['ref']} is red at {c['sha'][:7]} in {', '.join(names)}, and {err.why}.", err.how,
        f"{c['ref']} stays red at {c['sha'][:7]}, and its agent is not told while this ask is open: a new commit on it "
        "starts its checks afresh.", policy, ledger, now, post, url=err.url)
    if why:
        res.failed.append(f"{c['ref']}: the ask to re-run run {run}: {why}")
    return permits.row_id(issue, key) if asked else None


def recover(ref: str, sha: str, issue: str, files: list[str], board, policy: PolicySet, ledger: Ledger,
            register: list[Role], now: datetime) -> tuple[bool, list[str]]:
    """Change `ref`'s box check cannot set up at head `sha` because it does not merge onto its base (core.minter
    `Conflicted`): its merge check waits on that box, so the forge never refuses a merge and `_update` never runs.
    The same recovery job a refused merge in conflict gets (`_recover`, the mark `recovery:<ref>`), for `issue`, once
    for the head, so the Integrator opens no second one there. A person's own change stays theirs (`person_of`, as
    `_update` leaves it): nobody is woken. (whether a job stands for this head, the lines of a request the board
    refused, tried again on the next pass). New: the control plane stopped a box at a branch that did not merge onto
    main and never retried it (tools/boxminter.py:2291-2298, CONFLICT_EXPIRE :1311), and its land PR's conflict went to
    the Integrator's restack through the gate's conflict note (:1299-1300); here the Minter hands it to this job."""
    if ledger.marks(RECOVERY + ref).get(RECOVERY + ref) == sha:
        return True, []
    row = ledger.get(f"git:{ref}")
    data = row.data if row is not None else {}
    if person_of(data.get("author"), policy) is not None:
        return False, []
    res = Result()
    c = {"ref": ref, "sha": sha, "issue": issue, "repo": data.get("repo"), "number": data.get("number")}
    _recover(c, files, board, policy, ledger, register, now, res, BOX_SAID, box=True)
    return ledger.marks(RECOVERY + ref).get(RECOVERY + ref) == sha, res.failed


BOX_SAID = "Its box check could not set up, because it does not merge onto its base"


def _recover(c: dict, files: list[str], board, policy: PolicySet, ledger: Ledger, register: list[Role],
             now: datetime, res: Result, said: str = "", box: bool = False) -> bool:
    """Change `c` conflicts with its base: wake the agent of a role that may build on its issue, once for its head,
    naming the files changed on both sides and the issue's consent. False when there is no issue or no such agent.
    `box`: found by its box check's setup (`recover`), before its merge check passed."""
    ref, sha = c["ref"], c["sha"]
    issue = c.get("issue") if c.get("issue_from", "title") in NAMES_ISSUE else None
    wakes = offers(board, "runs")       # the watch gives the board only where the gate writes (core.writing)
    if not wakes or not issue:
        return False
    try:
        agent = _builder(board, policy, register)
    except Exception as err:  # noqa: BLE001 - a failed read is tried again on the next pass
        res.failed.append(f"{ref}: could not read who is on the board: {err}")
        return True
    if agent is None:
        return False
    bounds = engine.consent_of(issue, policy, ledger)
    scope = [f"{r}:{p}" for r, p in bounds.scope] if bounds is not None and bounds.scope is not None else None
    try:
        board.wake(issue, agent.id, recovery_text(ref, sha, issue, files, scope, box))
    except NotImplementedError:
        return True                             # this board cannot: it waits
    except Exception as err:  # noqa: BLE001 - a request the board refused is tried again on the next pass
        res.failed.append(f"{ref}: the recovery job's request: {err}")
        return True
    res.recovering += 1
    ledger.set_mark(RECOVERY + ref, sha)
    row = _land_row(c, policy, ledger, now)
    ledger.put(row)
    ledger.record(Transition(row.id, now, row.state, BOT.id, BOT.type, from_state=row.state,
                             event=f"{WOKEN}{ref}:{sha}:recovery", verdict="record", rule=RECOVERY_RULE,
                             reason=f"Conflicts with its base at {sha[:7]}: a recovery job for {agent.name} on "
                                    f"{issue}. Changed on both sides: {', '.join(files) or 'none named'}."
                                    f"{_because(said)}",
                             data={"sha": sha}))
    _wait(c, "conflict", f"a recovery job for {agent.name}; changed on both sides: {', '.join(files) or 'none named'}",
          policy, ledger, now)
    return True


def _no_run(c: dict, who: str | None, board, policy: PolicySet, ledger: Ledger, register: list[Role], now: datetime,
            res: Result) -> None:
    """Change `c` passed its merge check `change.unstarted_after_min` ago with no check its base requires reported
    and no run of its checks started, and nothing Mandately does starts one: it is neither behind its base nor in
    conflict, or it is `who`'s own. Recorded on its land row (`integrator.no_run`) and said on its issue once for its
    head, waking the agent of a role that may build (`_builder`) for an agent's change; a person's own change is a
    comment for them. With no issue, or no board that writes, a line of the pass. mandately#433 sat about 6 hours so
    (STK-3765 item 11): retargeted to main and marked ready, it got no run, since its CI runs on a pull request's
    opened, synchronize and reopened only, and the merge check named nothing. New: the control plane read a land PR
    with no checks as stale and restacked it (policy/lifecycle.yml:618 `held.stale`), and had no word for one that
    was current."""
    ref, sha = c["ref"], c["sha"]
    issue = _issue(c)
    after = int(policy.unstarted_after.total_seconds() // 60) if policy.unstarted_after else 0
    text = no_run_text(ref, sha, after, who)
    row = _land_row(c, policy, ledger, now)
    ledger.put(row)
    ledger.record(Transition(row.id, now, row.state, BOT.id, BOT.type, from_state=row.state,
                             event=f"{WOKEN}{ref}:{sha}:no_run", verdict="record", rule=NO_RUN_RULE,
                             reason=text.split("\n", 1)[0], data={"sha": sha}))
    _wait(c, "no_run", f"no run of its checks {after} minutes after it passed", policy, ledger, now)
    if not issue or board is None:
        res.failed.append(f"{ref}: {text.splitlines()[0]}")
        return
    try:
        agent = _builder(board, policy, register) if who is None and offers(board, "runs") else None
        if agent is not None:
            board.wake(issue, agent.id, text)
        else:
            board.comment(issue, text)
    except NotImplementedError:
        res.failed.append(f"{ref}: {text.splitlines()[0]}")
    except Exception as err:  # noqa: BLE001 - said on the next pass
        res.failed.append(f"{ref}: could not say that no run of its checks started at {sha[:7]}: {err}")


def no_run_text(ref: str, sha: str, after: int, who: str | None) -> str:
    """What a change's issue hears when no run of its checks started at its head (`_no_run`)."""
    start = ("Push a commit to its branch, or close and reopen it, to start them." if who is not None else
             "A new commit on its branch starts them: make one that carries the change as passed, and ask for its "
             "review again. A person can close and reopen it instead.")
    return (f"{ref} has no run of its checks at `{sha}`: none of the checks its base requires reported {after} minutes "
            "after its merge check passed, and the forge started no run there.\n"
            f"{'It may conflict with its base, which gets no run. ' if who is not None else ''}A pull request that "
            "was retargeted or marked ready gets none where CI runs on opened, synchronize and reopened only. "
            f"{start}")


def recovery_text(ref: str, sha: str, issue: str, files: list[str], scope: list[str] | None,
                  box: bool = False) -> str:
    """What the agent of a role that may build hears about a change in conflict with its base. `box`: its box check
    found it, and its merge check waits on that box."""
    both = ("Changed on both sides since it left its base: " + ", ".join(f"`{f}`" for f in files) + "."
            if files else "The forge named no file changed on both sides.")
    bounds = (f"Stay within the consent of {issue}: " + ", ".join(f"`{p}`" for p in scope) + "."
              if scope else f"The consent of {issue} binds no paths: change only what the conflict needs.")
    why = ("Its box check cannot set up at this commit, because it does not merge onto its base, and its merge check "
           "waits on that box." if box else
           "Its merge check passed at this commit, and the forge cannot bring it up to date on its own.")
    return (f"{ref} conflicts with its base branch at `{sha}`. {why}\n"
            f"{both}\n"
            f"Resolve the conflict on its branch. {bounds} Write no new feature: a change that needs more goes back "
            "to its issue.\n"
            "A new commit needs its merge check to pass again, and then Mandately merges it.")


def _refused(c: dict, why: str, forge, board, policy: PolicySet, ledger: Ledger, register: list[Role],
             now: datetime, res: Result, said: str = "") -> None:
    """The forge would not merge change `c`: record it, with the `refused` row's why when one left it (`said`), and
    wake the Integrator on its issue, once for its head."""
    ref, sha = c["ref"], c["sha"]
    issue = c.get("issue") if c.get("issue_from", "title") in NAMES_ISSUE else None
    row = _land_row(c, policy, ledger, now)
    ledger.put(row)
    ledger.record(Transition(row.id, now, row.state, BOT.id, BOT.type, from_state=row.state,
                             event=f"{WOKEN}{ref}:{sha}:refused", verdict="record", rule=REFUSED,
                             reason=f"Did not merge at {sha[:7]}: {why.rstrip('.')}.{_because(said)}" if said
                             else f"Did not merge at {sha[:7]}: {why}",
                             data={"sha": sha}))
    wakes = offers(board, "runs")       # the watch gives the board only where the gate writes (core.writing)
    if not wakes or not issue:
        res.failed.append(f"{ref}: did not merge at {sha[:7]} ({why}); "
                          + ("it names no issue to ask the Integrator on" if not issue
                             else "the board cannot start the Integrator's run"))
        ledger.set_mark(WOKEN + ref, sha)       # once per head
        return
    try:
        agent = _integrator(board, policy, register)
    except Exception as err:  # noqa: BLE001 - a failed read is tried again on the next pass
        res.failed.append(f"{ref}: could not read who is on the board: {err}")
        return
    if agent is None:
        res.failed.append(f"{ref}: did not merge at {sha[:7]} ({why}); no agent on the board acts as a role that "
                          "may land")
        ledger.set_mark(WOKEN + ref, sha)
        return
    try:
        board.wake(issue, agent.id, text(ref, sha, why))
    except NotImplementedError:
        return                                  # this board cannot: it waits
    except Exception as err:  # noqa: BLE001 - a request the board refused is tried again on the next pass
        res.failed.append(f"{ref}: the Integrator's request: {err}")
        return
    res.woken += 1
    ledger.set_mark(WOKEN + ref, sha)


def text(ref: str, sha: str, why: str) -> str:
    """What the Integrator agent hears about a change the forge would not merge."""
    return (f"{ref} did not merge at `{sha}`: {why.rstrip('.')}.\n"
            "Its merge check passed at this commit. What stops it is yours to resolve on its branch: bring it up to "
            "date with its base branch, or resolve the conflict. Write no new code: a change that needs a fix goes "
            "back to the agent that wrote it.\n"
            "A new commit needs its merge check to pass again, and then Mandately merges it.")


def _integrator(board, policy: PolicySet, register: list[Role]):
    """The board's agent that acts as a role that may land, or None."""
    roles = [r for r in register if "land" in r.may and r.agent]
    agents = [a for a in board.people() if a.type == "agent"]
    return next((a for r in roles for a in agents if plans.acts_as(a, r, policy)), None)


def _builder(board, policy: PolicySet, register: list[Role]):
    """The board's agent that acts as a role that may build, the role named Lander first, or None."""
    roles = sorted((r for r in register if "build" in r.may and r.agent), key=lambda r: r.name.lower() != "lander")
    agents = [a for a in board.people() if a.type == "agent"]
    return next((a for r in roles for a in agents if plans.acts_as(a, r, policy)), None)


def _land_row(c: dict, policy: PolicySet, ledger: Ledger, now: datetime) -> Row:
    """The change's land row; a change the ledger does not hold yet gets one, as its `pr.opened` would open it: the
    issue a key in its description names only for the record, the one its title or branch names as its request."""
    rid = f"git:{c['ref']}"
    row = ledger.get(rid)
    if row is not None:
        return row
    issue = c.get("issue")
    request = issue if issue and c.get("issue_from", "title") in NAMES_ISSUE else None
    author = c.get("author")
    return Row(id=rid, kind="land", state=policy.change_state("pr.opened") or "open", opened=now, updated=now,
               impact=_impact(request, policy, ledger), refs=[f"board:{issue}"] if issue else [],
               data={"repo": c.get("repo"), "number": c.get("number"), "title": c.get("title"),
                     "head_sha": c.get("sha"), **({"issue": request} if request else {}),
                     **({"author": author.id} if isinstance(author, Actor) else {}),
                     **({"author_type": c["author_type"]} if c.get("author_type") else {})})


def _impact(request: str | None, policy: PolicySet, ledger: Ledger) -> str:
    """A change's class, as the engine gives it: its request's, else the default."""
    row = ledger.get(f"board:{request}") if request else None
    return row.impact if row and row.impact else policy.default_class
