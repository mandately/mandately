# SPDX-License-Identifier: BUSL-1.1
"""Enforcement: pure decisions over the policy and the ledger.

`decide` says what the policy would decide for an event. `apply` records the event on the ledger with that verdict:
in the watch week it changes nothing outside the ledger, it only records, beside what the team did, what the policy
says, and whether the two agree. The rules-on week uses the same verdicts to ask, hold or let work proceed.

Consent is decided here at two words (STK-3326): a person's `release` of work whose filing lacks a part (its consent
lines among them, core.intake `filing`, STK-3605) is refused, for each issue it is for (`filing_gaps`, classes.yml
`consent_enforce`), and a `widen` on the
merge check's consent ask writes the lines that ask names into the work's consent (`_take_widen`). At the merge, a
held path named exactly in the consent the owner released stands for the owner's go on it (`owners_consent`, classes.yml
`consent_stands_for_owner_go`).

A `hold` stands on the work until a word that lifts it (`held`, lifecycle.yml `hold.lifted_by`). One given as the
reply to an ask for a `go` or a `ship` holds what that ask asked, and that ask's own word lifts it too (ANSWERS,
core.asks `bind`, STK-5335).
"""
from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from functools import cache

from mandately.core import agents, commands, consent, plans, playbooks, skills, steps
from mandately.core.events import NAMES_ISSUE, Actor, Event
from mandately.core.ledger import Ledger, Row, Transition, copy_for, forwarded, given_in
from mandately.core import reads, review, seats, selection, steward
from mandately.core.policy import ALONE, REVIEW, SESSION, ImpactClass, PolicySet, lifts_hold
from mandately.evidence import chain, redact

HOLD = "command.hold"       # a `hold`: nothing more of the work starts until a word that lifts it (`held`)
LIFT = "command.lift"       # Mandately's lift of its own appetite hold (core.appetite `LIFTED`)
HELD_BY = "held_by"         # a hold Mandately said itself: the loop that said it, in its data (core.appetite `HOLDER`,
#                             core.phases `AGAIN_HOLDER`); none on a person's
DRAFT = "command.draft"     # a person's `draft` before a request's release (core.dispatch `drafts`): it starts nothing
DRAFT_RUN = "plans.drafting"    # an agent's move to the start state after a `draft`, before the release: starts nothing

CLASS_WORD = "command.class"    # `class <name>`, or a team word with a class said for released work: it lifts no hold
ANSWERS = "hold.answers"    # beside a `hold` given as the reply to an ask for a `go` or a `ship` (core.asks `bind`):
#                             that hold holds what its ask asked, and the ask's own word lifts it (`standing`)
ASKED = "lifted_by"         # its data's key: the ask's word, which lifts that hold; `hold` names the hold's event id


@dataclass(frozen=True)
class Verdict:
    verdict: str            # proceed, ask, refuse, record
    rule: str = ""          # the policy line, with its version
    reason: str = ""        # one sentence a person can read
    needs: str | None = None    # the role whose word was needed, when the verdict is ask


def _source_opened(event: Event) -> datetime | None:
    """When the unit was created at its source (an adapter's `opened`, ISO), if the event says."""
    raw = event.data.get("opened")
    if not raw:
        return None
    try:
        at = raw if isinstance(raw, datetime) else datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
    except ValueError:
        return None
    return at.astimezone(timezone.utc) if at.tzinfo else None


def _row_id(event: Event) -> str:
    return f"{event.source}:{event.ref}"


def _impact(event: Event, policy: PolicySet, ledger: Ledger) -> str:
    """A board unit carries its class; a change or an agent's run takes the class of the issue it is for, else the
    default."""
    if event.kind.startswith(("run.", "step.")):
        req = event.data.get("request")
        row = ledger.get(f"board:{req}") if req else None
        return row.impact if row and row.impact else policy.default_class
    if event.source == "board":
        if _marked(event, policy):             # a class a person confirmed holds until the board marks another
            d = event.data
            return plans.kept(ledger.get(_row_id(event)), "class", policy.impact_of(
                d.get("impact"), d.get("labels"), d.get("first_line"), key=event.ref, title=d.get("title"),
                project=d.get("project"), creator=d.get("creator")))
        row = ledger.get(_row_id(event))         # a status change carries no class: the issue's own
        return row.impact if row and row.impact else policy.default_class
    issue = _issue(event)
    row = ledger.get(f"board:{issue}") if issue else None
    return row.impact if row and row.impact else policy.default_class


def _marked(event: Event, policy: PolicySet) -> bool:
    """Does a board event carry what classifies its issue: an `impact`, labels, a first line when classes.yml reads
    one (`text`), or who filed it when classes.yml names standing work (`standing`), or is it an issue `standing`
    names by key?"""
    return bool(event.data.get("impact") or event.data.get("labels") or
                (policy.class_text is not None and event.data.get("first_line")) or
                (policy.standing and (event.data.get("creator") or policy.standing_key(event.ref))))


def _issue(event: Event) -> str | None:
    """The issue a change is for. A key found only in a pull request's description names it for the record, but
    carries no class and no approval: anyone can write one there (`issue_from`, the connection's word)."""
    issue = event.data.get("issue")
    return issue if issue and event.data.get("issue_from", "title") in NAMES_ISSUE else None


def history(rid: str, ledger: Ledger) -> list[Transition]:
    """A row's transitions, without erasure records: they say what retention removed, not what anyone did or said."""
    if isinstance(ledger, reads.Snapshot) or (isinstance(ledger, reads.Shared) and not ledger.plain):
        # a snapshot holds each row's transitions by its id: read them, never the ledger's all (STK-4742: rebuilding
        # every row's list after each write of the pass was a fifth of its time)
        return [t for t in ledger.transitions(rid) if not chain.is_erasure(t)]
    if getattr(ledger, "memo", None) is not None and getattr(ledger, "db", None) is None:
        # another snapshot-like reader (core.reads): read once; a store keeping a memo (`reads.held`) reads the row's own
        return list(reads.by_row(ledger).get(rid, ()))
    return [t for t in ledger.transitions(rid) if not chain.is_erasure(t)]


def _person(t: Transition, policy: PolicySet) -> bool:
    """A word that can decide comes from a person: never an agent or a bot, whatever its name."""
    return t.actor_type == "person" and not policy.is_agent(t.actor)


def given(row_ids: list[str], words: tuple[str, ...], role: str, policy: PolicySet, ledger: Ledger,
          since: datetime | None = None, but: str | None = None, deputy: bool | str = True) -> str | None:
    """The person holding `role` whose latest word on these rows is one of `words` (a review approval counts as a
    `go`), unless a later `hold` stands. Their id, else None. With `since` (when what a change adds and removes last
    moved, `word_since`), only a word given after it counts: a push after a `go` needs a new one. A word from `but` (the
    person who opened the change, under classes.yml `own_go: false`) is not counted; their `hold` still holds. A word a
    deputy gave for its person (its data's `deputy`, core.deputies) counts unless `deputy` is False, or names that
    deputy's account (the change is its own: core.gate `deputy_may`); its `hold` still holds."""
    approved = policy.change_state("pr.approved")        # a review approval counts as a `go`
    trans = [t for rid in row_ids for t in history(rid, ledger)]
    dismissed = max((t.at for t in trans if t.rule == "review.dismissed"), default=None)
    last: tuple | None = None
    for rid in row_ids:
        for t in history(rid, ledger):
            if t.to_state == approved and t.rule.startswith("review.") or \
                    (dismissed and t.to_state == approved and t.at <= dismissed):
                continue                        # an approval of older code, or one dismissed since
            said = "go" if t.to_state == approved else \
                t.rule.split(".", 1)[1] if t.rule.startswith("command.") else None
            if said is None or t.verdict == "refuse":
                continue
            if said != "hold" and (not _person(t, policy) or (since is not None and t.at < since)):
                continue
            if said != "hold" and but is not None and policy.person(t.actor) == but:
                continue                        # their own change: a second person's word passes it
            if said != "hold" and (t.data or {}).get("deputy") and (deputy is False or t.data["deputy"] == deputy):
                continue                        # a deputy's word where only a person's counts (core.gate)
            if said == "hold" or (said in words and policy.has_role(t.actor, role)):
                if last is None or t.at >= last[0]:
                    last = (t.at, said, t.actor)
    return last[2] if last and last[1] != "hold" else None


def held(row_ids: list[str], ledger: Ledger, policy: PolicySet | None = None,
         also: tuple[str, ...] = (), for_word: str | None = None) -> str | None:
    """Who put these rows on hold, when a `hold` stands: no word that lifts it came later on any of them. The words
    that lift it are lifecycle.yml `hold.lifted_by` (`lifts_hold`; the default pack's, `release` and `appetite`, without
    `policy`), and Mandately's own lift of its appetite hold (core.appetite `LIFTED`). Any other word, a `go`, a `ship`,
    a `draft` or a class word (`CLASS_WORD`), lifts none, as the control plane's hold was cleared only by `release` or
    `appetite` (policy/lifecycle.yml:431, cp/intake.py:1203 `unhold`). One `hold` is narrower: given as the reply to an
    ask for a `go` or a `ship` (ANSWERS, core.asks `bind`), it holds what that ask asked, that merge or that deploy: only
    a reader that names that word (`for_word`: the merge's `go`, core.gate and core.integrator; the deploy's `ship`,
    core.shipper) reads it, and a person's later word the ask asked for lifts it too (STK-5335: a deputy's `hold` on
    STK-5261's merge ask kept it out of `ship all` a day after the owner's `go` merged it; STK-6114: one on its go ask
    kept the Conductor's `changes` from waking its builder). The control plane flagged the ask's child alone,
    cp/intake.py:1853-1856, :1935-1946 `decline_go`, and read no word. `also`: the commands that lift it for this reader
    alone (the merge check's `go`, core.gate). Else None."""
    t = standing(row_ids, ledger, policy, also, for_word=for_word)
    return t.actor if t is not None else None


def standing(row_ids: list[str], ledger: Ledger, policy: PolicySet | None = None, also: tuple[str, ...] = (),
             before: datetime | None = None, for_word: str | None = None) -> Transition | None:
    """The `hold` that stands on these rows (`held`): its transition, so a reader sees who said it and why (its data's
    HELD_BY); with `before`, the one that stood just before that time. A hold given as the reply to an ask (`answers`)
    is passed by unless this reader names that ask's word (`for_word`), and then once that word lifted it, so a hold
    said on the work before it still stands. Else None."""
    words = [t for rid in row_ids for t in history(rid, ledger) if before is None or t.at < before]
    lifted, asked = answers(words, policy), bound(words)
    last = max(reversed([t for t in words if hold_word(t, policy, also) and (
        t.event not in asked or asked[t.event] == for_word and not lifted.get(t.event))]),
        key=lambda t: t.at, default=None)                     # the last of them, the later in `words` on a tie
    return last if last is not None and last.rule == HOLD else None


def answers(words: list[Transition], policy: PolicySet | None = None) -> dict[str, Transition | None]:
    """Each `hold` among `words` (the history of the rows read) given as the reply to an ask for a `go` or a `ship`
    (ANSWERS, core.asks `bind`), by its event id, and the word that lifted it since: a person's word that ask asked,
    said after it on these rows, that stood; None while none has. A reader of that word passes by a lifted one
    (`standing`), and a stop kept for it is restored by it (core.reactions `_lifted`)."""
    asked = bound(words)
    return {t.event: min((w for w in words if w.rule == f"command.{asked[t.event]}" and w.verdict == "proceed"
                          and w.at > t.at and w.actor_type == "person"
                          and (policy is None or not policy.is_agent(w.actor))), key=lambda w: w.at, default=None)
            for t in words if t.rule == HOLD and t.event in asked}


def bound(words: list[Transition]) -> dict[str, str]:
    """Each `hold` among `words` given as the reply to an ask for a `go` or a `ship` (ANSWERS), by its event id: that
    ask's word, the one reader that hold holds (`standing`'s `for_word`)."""
    return {t.data["hold"]: t.data[ASKED] for t in words if t.rule == ANSWERS and t.data and t.data.get(ASKED)}


SAID_ON = re.compile(r" \(said on (?P<ref>[^()]+)\)$")     # `_forward`'s end of a copy's reason


def said_on(t: Transition) -> str:
    """The issue a word was said on, for a person to read: a copy for another issue (`_forward`) names it at the end of
    its reason, Mandately's own text; else the row it is on. Display only: nothing decides by it."""
    m = SAID_ON.search(t.reason or "") if forwarded(t) else None
    return m["ref"] if m else t.row_id.split(":", 1)[-1]


def hold_word(t: Transition, policy: PolicySet | None = None, also: tuple[str, ...] = ()) -> bool:
    """Is `t` a word `held` reads: a `hold` that stands, or a word that lifts one (`also` among them)?"""
    return t.verdict != "refuse" and (t.rule in (HOLD, LIFT) or t.rule.startswith("command.")
                                      and t.rule.split(".", 1)[1] in (*lifts_hold(policy), *also))


def lineage(row_id: str, parent: str | None, ledger: Ledger, depth: int = 10) -> list[str]:
    """An issue's row and its ancestors' rows, nearest first, from `parent` (its parent's key) up: at most `depth`
    levels, ending at a parent the ledger does not hold, never round a cycle."""
    out = [row_id]
    while parent and len(out) <= depth:
        pid = f"board:{parent}"
        row = reads.look(ledger, pid)               # its ids alone: no row of it is changed (STK-4782)
        if row is None or pid in out:
            break
        out.append(pid)
        parent = row.data.get("parent")
    return out


def _released_in(row_id: str, parent: str | None, policy: PolicySet, ledger: Ledger) -> list[str]:
    """The rows whose `release` counts for an issue: its own, and its ancestors' when classes.yml says a release
    covers the sub-issues (`released_with_parent`), up to the first one closed before the issue was filed: a release
    covers what was filed under its issue while that issue was open (the control plane released a child with its
    parent when it was filed, unless the parent was filed or closed then, cp/intake.py:823). Without
    `released_with_parent`, its request's when it is an item of that request's plan that serves an outcome item
    (core.checks `with_request`, STK-3316). `parent` is its parent's key, "" when it has none, None for the one its row
    keeps."""
    if not policy.released_with_parent:
        from mandately.core import checks     # it reads this module
        req = checks.with_request(row_id, parent, policy, ledger)
        return [row_id, req] if req else [row_id]
    row = ledger.get(row_id)
    if parent is None:
        parent = row.data.get("parent") if row else None
    out = [row_id]
    for rid in lineage(row_id, parent, ledger)[1:]:
        up = ledger.get(rid)
        if up is None or up.closed is not None and (row is None or row.opened >= up.closed):
            break                               # an issue not on the ledger yet is being filed now
        out.append(rid)
    return out


def released(row_id: str, parent: str | None, policy: PolicySet, ledger: Ledger, own: bool = True) -> bool:
    """Is the work on row `row_id` released? The one reading of it, for intake's route (core.intake `released`), the
    agreement check on a start (`_agrees`) and the consent that stands for a go (`_inside_consent`): its row, or an
    ancestor whose release covers it (`released_with_parent`, `_released_in`), was released or started (`started`:
    a person's or the Reviewer's release, a host session's take, a move to the start state, after a `draft` a
    person's only, `_starts`). Under `released_with_parent` an ancestor that is standing work (its route starts
    `standing`, core.intake `_start`) covers it too, started or not: standing work is released as it is filed, and so
    is what is filed under it (STK-3387). The control plane read `released_at` on the issue or any ancestor, 6 levels
    up and closed ones too (tools/prodread.py:322 `lineage_released`), and an incident carried one from its `unasked`
    rule (cp/rollback.py:17-18); here the walk is `_released_in`'s, 10 levels and stopping at an ancestor closed
    before the issue was filed. `parent` is its parent's key, "" when it has none, None for the one its row keeps (an
    event's: `parent_of`). With `own` false only the ancestors count; a row's own standing route is read by
    core.intake `released`. Whether a `hold` stands is the caller's to read (`held`)."""
    rows = _released_in(row_id, parent, policy, ledger)
    return any(started(rid, policy, ledger) for rid in (rows if own else rows[1:])) or \
        policy.released_with_parent and any(_standing(rid, ledger) for rid in rows[1:])


def _standing(rid: str, ledger: Ledger, starts: tuple[str, ...] = ("standing",)) -> bool:
    """Is the work on row `rid` standing work, as intake routed it (its route starts `standing`), or with `starts`, does
    its route start in one of those ways?"""
    row = ledger.get(rid)
    return row is not None and (row.data.get("route") or {}).get("start") in starts


def released_at(row_id: str, parent: str | None, policy: PolicySet, ledger: Ledger) -> datetime | None:
    """When the work on row `row_id` was released, as `released` reads it: the earliest release or start on its row
    or on an ancestor whose release covers it; None while it is not released."""
    at = [t for rid in _released_in(row_id, parent, policy, ledger) for t in [started_at(rid, policy, ledger)] if t]
    return min(at, default=None)


def parent_of(event: Event) -> str | None:
    """The parent an event says its issue has, as `released` reads it: its key, "" when the board said it has none (a
    parent removed is none from that event on, though `decide` reads the row before `apply` updates it), None when the
    event does not say (the row's then)."""
    if "parent" not in event.data:
        return None
    return str(event.data["parent"] or "")


def _host(event: Event, policy: PolicySet, ledger: Ledger) -> bool:
    """Is the issue a board event is about a person's host-session work (lifecycle.yml `hosts`)? Read from the marks
    the event carries (its metadata and first line), else from its row: the metadata it keeps, and the route intake
    gave it (core.intake kind `host`)."""
    if event.source != "board" or not (policy.host_metadata or policy.host_line):
        return False
    if "metadata" in event.data or "first_line" in event.data:
        return policy.is_host(event.data)
    row = ledger.get(_row_id(event))
    return row is not None and (policy.is_host(row.data) or (row.data.get("route") or {}).get("kind") == "host")


def _inside_consent(event: Event, paths: list[str], policy: PolicySet, ledger: Ledger) -> bool:
    """Does a change stay inside the consent its issue was released with (classes.yml `consent_stands_for_go`)? The
    issue was released or started (`released`: on itself, or on an ancestor per `released_with_parent`), its consent
    bounds paths (a `scope:` line), and every path of the change is inside them. A change whose paths or repository
    are not known is not inside."""
    issue = _issue(event)
    if not policy.consent_stands_for_go or not issue or not paths:
        return False
    rid = f"board:{issue}"
    row = ledger.get(rid)
    if row is None or not released(rid, row.data.get("parent") or "", policy, ledger):
        return False
    bounds = consent_of(issue, policy, ledger)
    repo = _repo(event, ledger)
    return bounds is not None and bounds.scope is not None and bool(repo) and \
        all(bounds.covers(str(repo), p) or policy.free([p], repo) for p in paths)


def _repo(event: Event, ledger: Ledger) -> str | None:
    """The repository of a change: the event's, else the one its row learned; None when neither names one."""
    change = ledger.get(_row_id(event))
    return event.data.get("repo") or (change.data.get("repo") if change else None)


def outside_consent(issue: str | None, repo: str | None, paths: list[str], policy: PolicySet,
                    ledger: Ledger) -> list[str]:
    """The paths of a change in `repo` that the consent of `issue` (the issue its title or branch names) binds
    (`policy.scope_binds`: under classes.yml `consent_scope: held`, only the paths that always need the owner's go) and
    does not cover (`consent_of`). [] when no issue is named, the ledger does not hold it, or its consent has no
    `scope:` line."""
    bounds = consent_of(issue, policy, ledger) if repo else None
    if bounds is None or bounds.scope is None:
        return []
    return [p for p in policy.scope_binds(paths, repo) if not bounds.covers(str(repo), p)]


def consent_of(issue: str | None, policy: PolicySet, ledger: Ledger) -> consent.Consent | None:
    """The consent that binds a change of `issue`: every block on its row, the description's and those a person who
    may release posted, and the bounds replies above it (`consent_of_row`), added up, and under classes.yml
    `consent_with_parent` (on unless a team turns it off) each parent's above it the same way. A sub-issue filed with
    no block of its own is bound by its request's, as the control plane's gate read a lineage's consent
    (gate/gatekeeper.py:1141 `consent_chain`, "A child inherits its lineage's consent"). None when the ledger does not
    hold the issue."""
    row = ledger.get(f"board:{issue}") if issue else None
    if row is None:
        return None
    out = consent_of_row(row, ledger)
    if policy.consent_with_parent:
        for rid in lineage(row.id, row.data.get("parent"), ledger)[1:]:
            up = ledger.get(rid)
            out = out | consent_of_row(up, ledger) if up is not None else out
    return out


def covers_of(issue: str, repo: str, policy: PolicySet, ledger: Ledger):
    """The paths of `repo` a change of `issue` may touch (`consent_of`), as a test of one path; None when no `scope:`
    line binds it (runner.clones `Clones.strays` then reads the range's own commits)."""
    bounds = consent_of(issue, policy, ledger)
    return None if bounds is None or bounds.scope is None else lambda path: bounds.covers(repo, path)


# SESSION (core.policy) is the role whose holders' own sessions land their work without a go (people.yml
# `roles.session`): a person's session pushes or merges under their login, so the change is theirs, even when an
# agent's co-author line types it `agent`.
FINDINGS = 4000         # a kept review's findings, at most: what a send-back quotes (core.reactions)
PASSED_ON = "review.passed"     # a pass moved its work to the next review state, or the kind's `passed` (`_passed_on`)
AGAIN = "review.again"          # a push its reviews do not carry moved its work back to the step it waits at (`back_to`)


def _lander(event: Event, policy: PolicySet, ledger: Ledger) -> str | None:
    """Whose login landed a change, from what only that login could have done, as the person it is (aliases): a pull
    request's author (the account that opened it, the event's, else the one its row learned), a push's pusher
    (`pushed_by`, the account the forge says pushed). Never a commit's own author: whoever pushes can write any name
    and address there, so a push the connection cannot name a pusher for has no lander."""
    if event.kind == "push.main":
        who = event.data.get("pushed_by")
    else:
        who = event.data.get("author")
        if not who:
            row = ledger.get(_row_id(event))
            who = row.data.get("author") if row else None
    return policy.person(str(who)) if who else None


def session_of(event: Event, policy: PolicySet, ledger: Ledger) -> str | None:
    """The person whose own session landed a change (`_lander`) when they hold `session`, else None: their change
    needs no go (`_merge`), and its issue's consent does not bind it (core.gate). An agent people.yml lists never
    holds it, whatever its row says."""
    who = _lander(event, policy, ledger)
    return who if who is not None and not policy.is_agent(who) and policy.has_role(who, SESSION) else None


def _autogo(event: Event, impact: str, right: str, policy: PolicySet, ledger: Ledger) -> Verdict | None:
    """The person's word a change waits for when the control issue's `autogo` stands and does not cover its class
    (core.control); None when no `autogo` stands or it covers the class, which then merges as its row says. A class
    with classes.yml `autogo_on_check` is covered only on its automated acceptance: the box check its issue asks for
    with metadata `verify` passed at the change's head (core.minter)."""
    from mandately.core import control, minter      # both reach the engine through core.asks
    issue = control.at_issue(ledger)
    lv = control.levers(issue, ledger)
    if lv.autogo is None:
        return None
    level, word = lv.autogo
    checked = control.on_check(impact, policy) and impact in policy.levels.get(level, ())
    accepted = False
    if checked:
        change = ledger.get(_row_id(event))
        data = change.data if change else {}
        head = event.data.get("head_sha") or data.get("head_sha")
        box = minter.verdict_of({"ref": event.ref, "repo": event.data.get("repo") or data.get("repo"), "sha": head,
                                 "issue": _issue(event), "issue_from": event.data.get("issue_from"),
                                 "paths": event.data.get("paths") or data.get("paths") or [],
                                 **minter.as_read(change, head)}, ledger, policy)   # as the Minter read it (STK-5021)
        accepted = box is not None and (box[0].verify is not None or bool(box[0].parts)) and box[1] is True
    if lv.go_covers(impact, policy, accepted):
        return None
    why = f" Class {impact} goes on without one once the box check its issue asks for with `verify` passes at its " \
        "head." if checked else ""
    return Verdict("ask", control.AUTOGO, f"Class {impact} changes wait for a person's `go`: {word.actor} said "
                   f"`autogo {level}` on {issue}.{why}", right if right not in (ALONE, REVIEW) else "go")


def _steward_passed(event: Event, paths: list[str], impact: str, policy: PolicySet, ledger: Ledger) -> dict | None:
    """The Steward's pass that decides a change's owner's paths (core.steward), else None: a pull request every path of
    which is inside the Steward's scope, of a class the control issue's `autogo` covers, passed by the Steward at its
    head, while the canary has not turned the path off."""
    if steward_may(event, paths, impact, policy, ledger) is not None:
        return None
    change = ledger.get(_row_id(event))
    head = event.data.get("head_sha") or (change.data.get("head_sha") if change else None)
    r = steward.passed(_issue(event), head, ledger, kept(change, head, "review", policy))
    return r if r is not None and r["word"] == review.PASS else None


def steward_may(event: Event, paths: list[str], impact: str | None, policy: PolicySet, ledger: Ledger) -> str | None:
    """Why the Steward may not decide a change's owner's paths, in one sentence; None when its pass at the head would
    (core.steward). `impact` None: the class of the issue the change names."""
    from mandately.core import control      # control reaches the engine through core.asks
    if policy.steward is None:
        return "No Steward is set up in sensitive.yml."
    if event.kind != "pr.merged" or not paths:
        return "Only a pull request goes to the Steward."
    out = steward.outside(paths, _repo(event, ledger), policy)
    if out:
        return f"{len(out)} path(s) are outside the Steward's scope: {', '.join(out[:3])}."
    failed = steward.off(policy, ledger)
    if failed is not None:
        return (f"The Steward's canary failed on {failed.data.get('issue')}, and the owner has not said `go` there "
                "since.")
    impact = impact or _impact(event, policy, ledger)
    if control.levers(control.at_issue(ledger), ledger).autogo is None or \
            _autogo(event, impact, ALONE, policy, ledger) is not None:
        return f"`autogo` does not cover class {impact}."
    return None


# --- the verdicts as rows (STK-3636): lifecycle.yml `verdicts`, read by core.selection `decide` -----------------------
VERDICT_TABLES = {"issue.status": "start", "pr.merged": "merge", "push.main": "merge", "issue.comment": "comment",
                  "pr.comment": "comment"}     # the table an event's verdict is read from; any other is recorded


def decide(event: Event, policy: PolicySet, ledger: Ledger) -> Verdict:
    """What Mandately decides on `event`: lifecycle.yml's `verdicts` rows, the table of its kind (VERDICT_TABLES), over
    the facts they name (`_verdict_facts`)."""
    table = VERDICT_TABLES.get(event.kind)
    return _read_verdicts(table, _verdict_facts(event, policy, ledger), policy) if table else Verdict("record")


def _read_verdicts(table: str, got: selection.Facts, policy: PolicySet) -> Verdict:
    """The verdict of the first row of `table` that holds: its `then`, or the verdict a value holds whole (`{land}`),
    its `rule`, `say` and `needs` filled with the values they name."""
    then, row, _ = selection.decide(policy.verdicts[table], got)
    if selection.VALUE.match(then) is not None:
        return selection.fill(then, got)
    return Verdict(then, *(selection.fill(row.get(k, d), got) for k, d in (("rule", ""), ("say", ""), ("needs", None))))


def _verdict_facts(event: Event, policy: PolicySet, ledger: Ledger) -> selection.Facts:
    """The facts lifecycle.yml's `verdicts` rows read in `when`, and the values their `then`, `rule`, `say` and `needs`
    name (policy VERDICT_FACTS), each read once, when a row reads it."""
    from mandately.core import phases, words      # both read this module
    actor, text, rid = policy.person(event.actor.id), str(event.data.get("text", "")), _row_id(event)
    person = event.actor.type == "person" and not policy.is_agent(actor)
    impact = cache(lambda: _impact(event, policy, ledger))
    klass = cache(lambda: policy.classes[impact()])
    paths = cache(lambda: list(event.data.get("paths") or []))
    cleared = set(event.data.get("cleared") or ())     # the workflows the merge check's workflow check cleared
    held_paths = cache(lambda: [p for p in policy.sensitive(paths(), _repo(event, ledger)) if p not in cleared])
    session = cache(lambda: session_of(event, policy, ledger) is not None)
    consented = cache(lambda: None if session() else owners_consent(_issue(event), _repo(event, ledger), held_paths(),
                                                                     policy, ledger))
    by = cache(lambda: _steward_passed(event, paths(), impact(), policy, ledger))
    start_right = cache(lambda: "release" if klass().start == ALONE and _awaits_review(event, policy, ledger)
                        else klass().start)
    rv = cache(lambda: review.parse(text) if event.kind == "issue.comment" else None)
    cmd = cache(lambda: commands.parse(text, policy.words))
    word_class = cache(lambda: policy.word_class.get(cmd().right) if cmd().word != "class" else None)
    class_named = cache(lambda: cmd().klass or policy.word_class.get(cmd().right))
    widened = cache(lambda: widening(event, cmd(), policy, ledger))
    gaps = cache(lambda: filing_gaps(rid, policy, ledger, event.at))
    listed = cache(lambda: [f"`{c}`" for c in policy.work_classes])

    @cache
    def passes() -> tuple:              # (the passes, what waits, the review steps, the head) of the change's issue
        change = ledger.get(rid)
        head = event.data.get("head_sha") or (change.data.get("head_sha") if change else None)
        steps = review_steps(_issue(event), klass(), policy, ledger)
        return (*through(_issue(event), head, steps, policy, ledger, kept(change, head, "review", policy))[:2], steps,
                head)

    @cache
    def past() -> tuple:                # (the round past the cap or None, the review step) of a `changes` review
        step = step_at(ledger.get(rid), event.actor.id, policy)
        return over_rounds(event.ref, policy, ledger, {"sha": rv().sha, "word": rv().word, "at": event.at.isoformat(),
                                                       "state": step.state, **change_at(event.ref, rv().sha, ledger)},
                           step), step

    @cache
    def found() -> tuple | None:        # (the row, the playbook, the phase, the word) of a phase's exit word
        row = ledger.get(rid)
        if event.kind != "issue.comment" or row is None or row.kind != "request" or event.data.get("edited") or \
                words.ask_reply(event.ref, text, ledger) is not None:
            return None
        f = phases.answer(row, text, policy, ledger)
        return None if f is None else (row, *f)
    may = cache(lambda: phases.may_answer(policy, found()[1], found()[2], impact(), actor, person))
    waits = cache(lambda: phases.waiting(found()[0], found()[2], policy, ledger))
    got = selection.Facts({
        "actor": lambda: actor, "ref": lambda: event.ref, "impact": impact, "version": lambda: policy.version[:8],
        # start
        "start_state": lambda: policy.state_for(str(event.data.get("to", ""))) == policy.start_state,
        "draft_run": lambda: (a := _asked_to_draft(history(rid, ledger), policy)) is not None and event.at >= a and
        not person and not released(rid, parent_of(event), policy, ledger),
        "host_take": lambda: _host(event, policy, ledger),
        # its class starts alone, or its route does (core.intake `released`, which dispatch reads; STK-5599)
        "starts_alone": lambda: klass().start == ALONE or _standing(rid, ledger, ("standing", "alone")),
        "awaits_review": lambda: _awaits_review(event, policy, ledger),
        "released": lambda: released(rid, parent_of(event), policy, ledger), "start_right": start_right,
        "holds_start": lambda: person and policy.has_role(actor, start_right()),
        # merge
        "sensitive_path": lambda: bool(held_paths()), "held_n": lambda: len(held_paths()),
        "held_first": lambda: ", ".join(held_paths()[:3]), "owner_consent": lambda: consented() is not None,
        "consent_by": lambda: " and ".join(consented()[1]), "consent_lines": lambda: "; ".join(consented()[0]),
        "steward_passed": lambda: by() is not None, "steward_name": lambda: by()["name"],
        "steward_sha": lambda: by()["sha"][:7], "land": lambda: _read_verdicts("land", got, policy),
        "land_proceeds": lambda: got["land"].verdict == "proceed", "land_reason": lambda: got["land"].reason,
        # land: the class's own merge
        "lever": lambda: None if session() else _autogo(event, impact(), klass().merge, policy, ledger),
        "merge_alone": lambda: klass().merge == ALONE, "session": session,
        "author": lambda: _lander(event, policy, ledger), "merge_by_review": lambda: klass().merge == REVIEW,
        "review_passed": lambda: passes()[1] is None and bool(passes()[0]),
        "review_passes": lambda: ", then ".join(f"{r['name']} passed it at {r['sha'][:7]}{carried(r, passes()[3])}"
                                                for r in passes()[0]),
        "review_who": lambda: "the Reviewer passes" if len(passes()[2]) == 1 else " and then ".join(
            " or ".join(policy.reviewers_of(_kind(_issue(event), ledger), s)) or s.state for s in passes()[2]) + " pass",
        "inside_consent": lambda: _inside_consent(event, paths(), policy, ledger), "merge_right": lambda: klass().merge,
        "paths_n": lambda: len(paths()),
        # comment
        "judged": lambda: (j := selection.judge(event, policy, ledger) if event.kind == "issue.comment" else None) and
        Verdict(j.verdict, j.rule, j.reason),
        "review": lambda: rv() is not None, "edited": lambda: bool(event.data.get("edited")),
        "steward_review": lambda: rv() is not None and rv().word != review.NONE and steward.is_steward(event.actor,
                                                                                                         policy),
        "by_reviewer": lambda: review.by_reviewer(event.actor, policy), "name": lambda: event.actor.name or actor,
        "review_word": lambda: rv().word, "review_sha": lambda: rv().sha, "review_sha7": lambda: rv().sha[:7],
        "review_said": lambda: "passed" if rv().word == review.PASS else "asked for changes at",
        "past_rounds": lambda: rv().word == review.CHANGES and past()[0] is not None,
        "nothing_lands": lambda: rv().word == review.NONE,
        "lands_pending": lambda: "; ".join(review.pending(event.ref, policy, ledger)),
        "round_n": lambda: past()[0], "rounds": lambda: past()[1].rounds,
        "take": lambda: event.kind == "issue.comment" and policy.is_take(text) and _host(event, policy, ledger),
        "command": lambda: cmd() is not None, "word": lambda: cmd().word, "said_right": lambda: cmd().right,
        "right": lambda: policy.right(cmd().right), "right_or_role": lambda: policy.right(cmd().right) or "a role",
        "by_agent": lambda: not person, "word_hold": lambda: cmd().word == "hold",
        "holds_word": lambda: policy.has_role(actor, cmd().right), "word_class": word_class,
        "class_word_released": lambda: bool(word_class()) and _released_already(event, cmd(), policy, ledger),
        "draft": lambda: cmd().word == "draft",
        "undraftable": lambda: (r := ledger.get(rid)) is not None and plans.undraftable(r, policy, ledger) or None,
        "appetite": lambda: cmd().word == "appetite", "appetite_n": lambda: cmd().n,
        "class_cmd": lambda: cmd().word == "class", "class_named": class_named,
        "class_known": lambda: class_named() in policy.work_classes,
        "classes_listed": lambda: "the classes of work your rules name are " + " and ".join(
            [", ".join(listed()[:-1]), listed()[-1]] if len(listed()) > 1 else listed()) + "." if listed() else
        "your rules name no class of work (classes.yml `work_classes`).",
        "widen": lambda: cmd().word == "widen", "widens": lambda: bool(widened()),
        "widened": lambda: "; ".join(ln for _, lines in widened() for ln in lines),
        "widen_on": lambda: ", ".join(cmd().targets) or event.ref,
        "own": lambda: (not cmd().targets or event.ref.upper() in cmd().targets) and
        _on_ask(event, policy, ledger) is not True,
        "release_word": lambda: cmd().word == "release", "filing_gaps": lambda: bool(gaps()),
        "refusal": lambda: refusal(event.ref, gaps(), policy, ledger),
        "issue_comment": lambda: event.kind == "issue.comment",
        "exit_waits": lambda: exit_waits(rid, cmd().word, policy, ledger),
        # answer: a phase's exit word
        "answer": lambda: _read_verdicts("answer", got, policy), "answer_found": lambda: found() is not None,
        "answer_ok": lambda: may()[0], "answer_who": lambda: may()[1],
        "answer_held": lambda: may()[0] and found()[3] not in phases.AGAIN and waits() is not None,
        "answer_refusal": lambda: phases.refusal(event.ref, found()[3], waits(), policy),
        "answer_rule": lambda: phases.answer_rule(found()[1], found()[2], found()[3]), "answer_word": lambda: found()[3],
        "phase_name": lambda: found()[2].replace("_", " "), "book": lambda: found()[1],
        "whose": lambda: "the owner" if may()[1] == "owner" else f"whoever holds `{may()[1]}`" if may()[1] in (
            "release", "go", "ship") or may()[1] in policy.roles else f"the {may()[1]}",
    })
    return got


def _released_already(event: Event, cmd: commands.Command, policy: PolicySet, ledger: Ledger) -> bool:
    """Is all the work a word is for released already (`released`): the issues it names, else its own issue, or an
    ask issue's work (as `_for` reads it)? A team word that carries a command and a class (lifecycle.yml `words`,
    `expedite: {command: release, class: expedite}`) said for such work only sets the class (`CLASS_WORD`): no second
    release, no hold lifted, as the control plane's `expedite` on a released row only set its class flag
    (cp/intake.py:1840-1847)."""
    if cmd.targets:
        rows = [f"board:{k}" for k in cmd.targets]
    else:
        row = ledger.get(_row_id(event))
        data = row.data if row is not None else {}
        marks = {k: event.data.get(k, data.get(k)) for k in ("metadata", "title")}
        parent = event.data["parent"] if "parent" in event.data else data.get("parent")
        rows = [f"board:{parent}"] if parent and policy.is_ask(marks) else [_row_id(event)]
    return all(ledger.get(r) is not None and released(r, None, policy, ledger) for r in rows)


def _awaits_review(event: Event, policy: PolicySet, ledger: Ledger) -> bool:
    """With the release by delegation on, does the issue's route wait for the Reviewer's release (core.intake `review`)
    rather than start alone?"""
    row = ledger.get(_row_id(event)) if selection.delegates(policy) else None
    return row is not None and (row.data.get("route") or {}).get("start") == "review"


def _agrees(event: Event, v: Verdict, policy: PolicySet, ledger: Ledger) -> bool | None:
    """Watch mode: did what the team did match the verdict? None when there is nothing to judge."""
    if v.rule.startswith(f"{selection.RULE}."):         # the selection rows against the control plane's own decision
        return selection.agrees(v.rule, v.verdict)
    if v.verdict in ("record",):
        return None
    if v.verdict == "proceed":
        return True
    # an ask: the work went ahead; it agrees only if a person holding the right made it happen or approved it
    if v.verdict == "refuse":
        return None
    if event.kind == "issue.status":
        if event.actor.type == "person" and policy.has_role(event.actor.id, v.needs or ""):
            return True
        rid = _row_id(event)
        return released(rid, parent_of(event), policy, ledger) and \
            held(_released_in(rid, parent_of(event), policy, ledger), ledger, policy) is None
    if event.kind == "pr.merged":
        merged_by = event.data.get("merged_by", event.actor.id)
        needs = "go" if v.needs == REVIEW else v.needs     # a person's go passes a change that waits for a review
        if needs and policy.has_role(merged_by, needs):
            return True
        issue = _issue(event)
        rows = [_row_id(event)] + ([f"board:{issue}"] if issue else [])
        return given(rows, ("go",), needs or "go", policy, ledger,
                     since=word_since(ledger.get(_row_id(event)), policy)) is not None
    if event.kind == "push.main":
        return False
    return None


def _next_state(event: Event, policy: PolicySet, row: Row | None) -> tuple[str, str]:
    """The row kind and the state an event moves it to."""
    if event.kind.startswith("run."):           # an agent's run: lifecycle.yml's `run:`, else the connection's word
        outcome = event.data.get("outcome")
        word = str(outcome) if event.kind == "run.finished" and outcome else event.kind.split(".", 1)[1]
        return "run", policy.run_state(event.kind, outcome) or word
    if event.kind in (steps.UNMATCHED, steps.PERSON):   # a reply that lacks what the step expects, or its person set
        #                                                  anew: it stays where it is
        return "step", row.state if row else policy.step_state("step.opened") or "opened"
    if event.kind.startswith("step."):          # a person's step: lifecycle.yml's `step:`, else the connection's word
        result = event.data.get("result")
        word = str(result) if event.kind == "step.closed" and result else event.kind.split(".", 1)[1]
        return "step", policy.step_state(event.kind, result) or word
    if event.source == "board":
        if event.kind == "issue.status":
            return "request", policy.state_for(str(event.data.get("to", ""))) or str(event.data.get("to", ""))
        if event.kind == "issue.created":       # an unmapped status keeps the board's own word
            status = str(event.data.get("status") or "")
            return "request", policy.state_for(status) or status or (row.state if row else policy.first_state)
        return "request", row.state if row else policy.first_state
    if event.kind == "deploy.finished":         # a deploy's state is the connection's word: success, failure, error
        return "ship", str(event.data.get("state") or "unknown")
    key = "pr.approved" if event.kind == "pr.review" and event.data.get("state") == "approved" else event.kind
    state = policy.change_state(key) or (row.state if row else policy.change_state("pr.opened"))
    return "land", state


# What a row keeps from the event that opens it. `author` and `author_type` (person, agent, bot) say who made a
# change, which the metrics read for agent-made (a forge adapter sets both on pr.opened, pr.merged and push.main);
# `branch`, a pull request's, finds a rule proposal's pull request when only its branch was recorded (core.proposals).
# A board unit also keeps its parent's key (`parent`), where a release may have been given for it, its latest
# assignee (`assignee`, `assignee_type`: person, agent or squad), whom a late wait in an `owner: assignee` state is on,
# and who filed it (`creator`, as the connection names them), which the checks read (core.checks), and its stage and
# place on the board (`stage`, `position`), in whose order an adopted plan lists it (core.plans `adopt`).
ROW_DATA = ("title", "repo", "number", "branch", "author", "author_type", "labels", "project", "metadata", "parent",
            "assignee", "assignee_type", "due_date", "start_date", "creator", "stage", "position")
BOARD_MARKS = ("labels", "project", "metadata", "parent", "assignee", "assignee_type", "due_date", "start_date",
               "creator", "stage", "position")
# A deploy (a `ship` row) keeps what the metrics need for DORA's keys: which commits it shipped and what came before it.
DEPLOY_DATA = ("repo", "environment", "sha", "state", "via", "tag", "workflow", "previous_sha", "direction", "commits",
               "commits_truncated", "run")
# An agent's run (a `run` row) keeps who ran it, for which request, what woke it (the comment, by its event id, and
# the comments it was given), and, once finished, how long and what it used. With a routing.yml, `apply` also stamps the
# seat its agent's runs use (`seat`, core.routing), once: the lender's while a lend stood when it started (core.seats).
RUN_DATA = ("job_id", "request", "agent", "runner", "trigger", "attempt", "zone", "trigger_comment", "delivered")
# head and repo: the commit a run handed in for the Lander, and its repository; bundle: why a bundle it left was not
# taken (runner.outbox, STK-3029)
RUN_FINISH = ("outcome", "minutes", "usage", "error", "head", "repo", "bundle")
# A person's step (a `step` row) keeps whose it is, what it asks, who filed it, what waits on it (`blocks`, its board
# metadata: core.reactions `step.blocks`), whether it does its work's action (`action`, core.steps `does_action`), its
# board metadata (`metadata`: the marks it waits on, core.steps `waiting`) and, once closed, how it ended.
STEP_DATA = ("step_id", "request", "person", "what", "command", "expected", "returns", "reply", "filed_by", "title",
             "blocks", "action", "metadata")


def _refs(event: Event) -> list[str]:
    """The rows an event's unit belongs to: a change's issue, a run's request."""
    unit = event.data.get("request") if event.kind.startswith(("run.", "step.")) else event.data.get("issue")
    return [f"board:{unit}"] if unit else []


def reviewed(issue: str | None, head: str | None, ledger: Ledger, also: tuple[str, ...] = ()) -> dict | None:
    """The latest review the Reviewer gave on `issue` at the commit `head` (core.review): {sha, word, name, by, at,
    event, state}, else None. A review of another commit is never it, but one of `also`: the earlier heads that hold
    the same change (`kept`)."""
    return max(_at_head(issue, head, ledger, also), key=lambda r: r["at"], default=None)


def _at_head(issue: str | None, head: str | None, ledger: Ledger, also: tuple[str, ...] = (),
             work: Row | None = None) -> list[dict]:
    row = (work or ledger.get(f"board:{issue}")) if issue and head else None
    return [r for r in (row.data.get("reviews") or []) if any(review.at(r["sha"], h) for h in (head, *also))] \
        if row else []


def _kind(issue: str | None, ledger: Ledger) -> str:
    """The kind of the work `issue` names, as its review states read it: a build's, else a request's."""
    row = ledger.get(f"board:{issue}") if issue else None
    return row.kind if row is not None and row.kind == "build" else "request"


def review_steps(issue: str | None, klass: ImpactClass | None, policy: PolicySet, ledger: Ledger) -> tuple:
    """The review states a change of `issue` passes before it merges, in order (core.policy `review_through`): those
    of its work's kind before the state the class's `merge:` names, every one for `merge: review` (STK-3590)."""
    return policy.review_through(_kind(issue, ledger), klass.reach if klass is not None else "")


def step_of(r: dict, kind: str, policy: PolicySet):
    """The review state a kept review `r` counts for: the one it was given in (`state`, kept since STK-3590), else the
    first whose role the reviewer acts as, else the first."""
    steps = policy.review_states(kind)
    return next((s for s in steps if s.state == r.get("state")), None) or \
        next((s for s in steps if policy.is_reviewer(str(r.get("by") or ""), policy.reviewers_of(kind, s))), steps[0])


def step_at(row: Row | None, actor: str, policy: PolicySet):
    """The review state a review by `actor` given now on the work `row` counts for: the state the work is in, when it
    is a review state the actor reviews, else the first the actor reviews, else the first (STK-3590)."""
    kind = row.kind if row is not None and row.kind == "build" else "request"
    steps = policy.review_states(kind)
    mine = [s for s in steps if policy.is_reviewer(actor, policy.reviewers_of(kind, s))]
    return next((s for s in mine if row is not None and s.state == row.state), None) or (mine or steps)[0]


def through(issue: str | None, head: str | None, steps: tuple, policy: PolicySet, ledger: Ledger,
            also: tuple[str, ...] = (), work: Row | None = None) -> tuple[list[dict], object | None, dict | None]:
    """How far a change of `issue` at its head `head` (or one of `also`, the heads that hold the same change) went
    through its review states `steps`, in order (STK-3590): (each state's pass, the state it waits at, else None, and
    that state's latest review, else None). A state counts the latest review given for it after the pass before it,
    so a pass given before the state before it passed counts for nothing, and a push asks every state again from the
    first: a review counts only at the head. The control plane's gate read the Conductor's approval, then the
    Reviewer's verdict at the same head (gate/gatekeeper.py :2972 `request_review`, policy/lifecycle.yml:374). `work`:
    the issue's row as a review being kept holds it, not yet put."""
    found, kind = _at_head(issue, head, ledger, also, work), _kind(issue, ledger)
    passes: list[dict] = []
    since = None
    for st in steps:
        mine = [r for r in found if step_of(r, kind, policy).state == st.state and
                (since is None or datetime.fromisoformat(r["at"]) > since)]
        last = max(mine, key=lambda r: r["at"], default=None)
        if last is None or last["word"] != review.PASS:
            return passes, st, last
        passes.append(last)
        since = datetime.fromisoformat(last["at"])
    return passes, None, None


def waiting(issue: str | None, policy: PolicySet, ledger: Ledger,
            work: Row | None = None) -> list[tuple[str, str, str | None, dict | None]]:
    """Each open change of `issue` whose head the ledger knows, as the merge check reads it (STK-3590): (its ref, its
    head, the review state it waits at, None once every state its class reaches passed it, and that state's latest
    review, None when none was given there at that head). An issue may have more than one change (two repositories, a
    submodule and its parent): each head goes through the review states on its own (`through`). `work`: the issue's
    row, when the caller holds it changed and not yet put."""
    if not issue:
        return []
    row = work or ledger.get(f"board:{issue}")
    klass = policy.classes.get(row.impact if row is not None and row.impact else policy.default_class)
    steps = review_steps(issue, klass, policy, ledger)
    out = []
    for c in sorted(ledger.rows(kind="land"), key=lambda c: c.id):
        sha = str(c.data.get("head_sha") or "").lower()
        if c.closed is not None or c.data.get("issue") != issue or not sha:
            continue
        _, st, last = through(issue, sha, steps, policy, ledger, kept(c, sha, "review", policy), row)
        out.append((c.id.removeprefix("git:"), sha, st.state if st is not None else None, last))
    return out


# What a change keeps when it is brought up to date with its base and adds and removes what it did (classes.yml
# `update_keeps`, STK-3385). The control plane kept a review over a head whose exact change was the one reviewed
# (gate/gatekeeper.py:992 `carry_review`, :1603 `restack_carries`; STK-2144: one land change restacked five times, each
# identical head a new approval run) and the owner's go the same way (gate/facts.py:176 `go_carried`, STK-2058), by the
# patch of each commit: "the same commits in the same order, each with the same added and removed lines and paths,
# whitespace kept", and the proof that nobody edited the head by hand. Mandately's update is the forge's merge of the
# base, so the fingerprint is the change against its base as the forge lists it at each head (`change_of`): the same
# files, each adding and removing the same lines beside the same neighbours. Measured on every merge of main into a
# land change from 2026-11-11 to 11-13, in the two repositories that run on it (104): of the 76 the forge made, 75 kept
# it (the one was a change main had taken half of), and of the 76 in this repository the 24 that did not were each an
# agent's own merge, made to resolve a conflict. Whole files with the same content (core.minter `own_of`, the box
# check's rule) stood over 13 of those 76: other changes on main move the same files (one land change kept its
# review over 1 of its 9 updates that way, and keeps it over 8 this way). The merge check keeps the run of
# heads that share the fingerprint on the change's row (`same`: `own`, the fingerprint; `heads`, oldest first; `since`,
# when the first of them came). The files a classes.yml `built` row names are left out of it (STK-4594): a committed
# build named by its content conflicts on every merge of main into two changes to its sources, and the merge that
# resolves it rebuilds it with new bytes (mandately#534 and #571, 19 look asks over 8 changes from 2026-11-24 to 12-02).
# The control plane had no built files to leave out: it carried by each commit's patch (`carry_review`), a merge commit
# carried nothing, and no repository it ran committed a build.
# A file the head held as main's tip held it on some pass is a copy of main, not a change (STK-4635): the row keeps
# those paths for its head and the fingerprint without them (`same.copied`), and an update whose own fingerprint is
# that one holds the same change. A board runtime's commits copy main's newer files onto an agent's branch; once main
# changed one again the head's copy was its own, its merge of main took it out again, and the look was asked for a
# second time (STK-4355, STK-4612 and STK-4247 on 2026-12-02). The control plane had no answer: its patches carried a
# runtime's commit of main's files as a commit of the change's own, and a merge commit carried nothing.
LISTED_AT_MOST = 3000           # a forge lists at most this many files of a change: a longer list may be cut


def lines_of(patch: str) -> list[list]:
    """What a file's patch adds and removes, run by run: the unchanged line before the run, its added and removed
    lines, the unchanged line after it. Line numbers and the rest of the context are left out: main moves them when it
    changes the same file elsewhere. The lines next to a run are kept, since a merge that left them alone left the run
    where it was (a merge of two changes to neighbouring lines is a conflict, which someone resolves by hand)."""
    runs: list[list] = []
    before, run = None, None
    for line in patch.split("\n"):
        mark = line[:1]
        if mark == "@":                         # a new hunk: a run never spans two
            before, run = None, None
        elif mark in ("+", "-") or (mark == "\\" and run is not None):
            if run is None:
                run = [before, [], None]
                runs.append(run)
            run[1].append(line)
        elif mark != "\\":                      # an unchanged line closes the run before it and may open the next
            if run is not None:
                run[2] = line
            before, run = line, None
    return runs


MAIN_ECHOES = "main_echoes"   # on a change as the merge check reads it: the files that are copies of main (`change_of`)


def echoes_at(row: Row | None, sha: str | None) -> list[str]:
    """The files of the change on land row `row` the Lander found to be copies of main at the head it landed (core.lander
    `_echoes`, kept in `landed_for`), while `sha`, its head now, is that head; [] for any other head."""
    landed = (row.data.get("landed_for") or {}) if row is not None else {}
    return list(landed.get("echoes") or []) if sha and str(landed.get("head") or "") == sha else []



def change_of(change: dict, policy: PolicySet | None = None, drawn: bool = False) -> str | None:
    """The fingerprint of what a change does to its base, as the forge lists it at its head (`files`: each path, its
    status, its `patch` against the merge base and its blob; `paths` also names a renamed file's earlier path). Two
    heads with the same fingerprint add and remove the same lines in the same files, beside the same neighbours,
    whatever main did around them. A file the forge gives no patch for counts by its blob: the whole file must be the
    same. The merge check reads a diff too long to show from git first (core.watch `_patched`, STK-5197), so that is a
    binary or a diff it could not read. None when the forge lists no files, a file with neither, or so many that
    the list may be cut: then nothing carries. With `policy`, a file its classes.yml `built` rows name is left out
    (`PolicySet.unbuilt`): a merge of main that only rebuilt them holds the same change (STK-4594). So is a file
    `MAIN_ECHOES` names: a copy of main at one of its recent commits that the Lander found at the head it landed
    (core.lander `_echoes`), so a look carries over a runtime copy of main though main changed it again since (K36,
    STK-4979; the control plane's tools/runtime_commits.py:37-61 `main_echo`). With `drawn`, only the files
    sensitive.yml `look_paths` holds count (core.policy `looked`): what a look is of (`note_change`'s `same.drawn`,
    STK-6081); None while it sets none."""
    if len(change.get("files") or ()) >= LISTED_AT_MOST or drawn and (policy is None or policy.look_paths is None):
        return None                             # the list may be cut, built files or not
    change = policy.unbuilt(change) if policy is not None else change
    if (echo := set(change.get(MAIN_ECHOES) or ())) or drawn:
        out = lambda p: str(p) in echo or drawn and not policy.looked([str(p)], change.get("repo"))  # noqa: E731
        change = {**change, "files": [f for f in change.get("files") or () if not isinstance(f, dict)
                                      or not out(f.get("path"))],
                  "paths": [p for p in change.get("paths") or () if not out(p)]}
    files = change.get("files")
    if not isinstance(files, list) or not files:
        return None
    listed = []
    for f in files:
        if not isinstance(f, dict) or not f.get("path"):
            return None
        patch, status = f.get("patch"), str(f.get("status") or "")
        if isinstance(patch, str) and patch:
            what = lines_of(patch)
        elif f.get("sha") or status == "removed":
            what = str(f.get("sha") or "")
        else:
            return None
        listed.append([str(f["path"]), status, what])
    paths = sorted({str(p) for p in change.get("paths") or []})
    return hashlib.sha256(json.dumps([sorted(listed, key=lambda x: x[0]), paths]).encode()).hexdigest()[:16]


def note_change(row: Row | None, sha: str | None, own: str | None, change: dict | None = None,
                policy: PolicySet | None = None, key: str = "same") -> bool:
    """Keep on a change's row which heads hold the same change as its head `sha`, whose fingerprint is `own` (None: the
    forge listed no blobs, so nothing is kept and nothing carries to it). True when the row changed. The run's `since` is
    when its first head came (`head_at`), or when the row opened for a row that holds a head and no time for it: the
    row the Lander opens, whose first head no event dates (mandately#274 and one more: the run began with no
    `since`, so a go given before the first update counted from the update's own time and was asked for again).

    A head the run holds keeps it when it is read again with another fingerprint, or none: the commit is the same, so
    it holds the same change. What moved is main under it (core.watch `_net` takes out the files main's tip has since
    taken as they are) or the forge's list; the run takes the fingerprint read now, which the next update is compared
    with. Before, it began a new run at that same head: mandately#542's `ok` at 79b5cd98 carried to its update
    cd0a02f9, and was lost at 23:54 when main's 15b727a5 removed 34 files the change removes too (STK-4386).

    `change`: the change `own` was read from, less the files equal to main's tip (core.minter `net`, which names them
    `same_as_base`). Each pass at a head adds those paths to the head's copies of main (`same.copied`: `at`, the head;
    `paths`; `own`, the fingerprint less them, read with `policy` as `own` is). Main's tip is never behind the head's
    merge base, so each is a copy of main at a commit after it, not a change. An update whose fingerprint is that one
    holds the same change, though main changed a copy again since the run took its `own` (STK-4635). A file whose
    content main's tip never held while it was the head (an edit, a revert to an older main) stays in.

    With sensitive.yml `look_paths` set, the run keeps a run of its own of what the change draws (`same.drawn`, `key`
    `drawn`: the same rules, its fingerprint `change_of`'s `drawn`, its copies the drawn ones), which the look reads
    (core.gate `look_since`): a move outside those paths keeps it, though the whole run begins again, and a new run of
    the whole carries it over. A look is of what the change draws, so a non-drawn move kept no `ok`: runtime copies of
    main left the diff (STK-5993, STK-6001) and main moved a docs file's own lines (STK-6081). A drawn run begun inside
    a whole run that holds the head (a row kept before `drawn` was) takes that run's `since` and heads: the same whole
    change draws the same lines, so an `ok` it carried stays; only a drawn fingerprint that differs begins at
    `head_at`. Without `look_paths`, or with no drawn file, there is none, and the
    look reads the whole run as before."""
    if row is None or (on := row.data if key == "same" else row.data.get("same")) is None or not sha \
            or row.data.get("head_sha") != sha:
        return False
    was = json.dumps(row.data.get("same"), sort_keys=True)
    held = on.get(key)
    prior = (held or {}).get("copied") or {}
    if held and sha in held.get("heads", ()) and own != held.get("own"):
        held["own"] = own or held["own"]
    elif own is None:
        on.pop(key, None)
    elif held and (held.get("own") == own or (prior.get("at") != sha and prior.get("own") == own)):
        held["own"] = own
        if not held.get("since"):               # kept before this was read: no head of the row was dated, so its first
            held["since"] = row.opened.isoformat()
        if sha not in held["heads"]:
            held["heads"] = [*held["heads"], sha][-HEADS:]
    else:
        held = on[key] = {"own": own, "since": row.data.get("head_at") or row.opened.isoformat(), "heads": [sha],
                          **({"drawn": held["drawn"]} if held and held.get("drawn") else {}),
                          **({"since": on.get("since") or row.opened.isoformat(), "heads": [*on["heads"]]}
                             if key == "drawn" and not held and sha in on.get("heads", ()) else {})}
    if own is not None and change is not None and held is on.get(key):
        _copies(held, sha, change, policy, key == "drawn")
        if key == "same":
            note_change(row, sha, change_of(change, policy, drawn=True), change, policy, "drawn")
    return json.dumps(row.data.get("same"), sort_keys=True) != was


def _copies(held: dict, sha: str, change: dict, policy: PolicySet | None, drawn: bool = False) -> None:
    """Keep on the run `held` the files its head `sha` held as main's tip held them, this pass's (`change`'s
    `same_as_base`) and the earlier passes' at the same head, with the fingerprint of `change` less them
    (`note_change`; `drawn`: of the drawn files alone). Nothing when there are none."""
    prior = held.get("copied") or {}
    paths = set(change.get("same_as_base") or ()) | (set(prior.get("paths") or ()) if prior.get("at") == sha else set())
    if not paths:
        held.pop("copied", None)
        return
    files = [f for f in change.get("files") or () if str(f.get("path")) not in paths]
    bare = change_of({**change, "files": files, "paths": [p for p in change.get("paths") or () if p not in paths]},
                     policy, drawn) if files else None
    held["copied"] = {"at": sha, "paths": sorted(paths), "own": bare}


def kept(row: Row | None, head: str | None, what: str, policy: PolicySet) -> tuple[str, ...]:
    """The earlier heads of change `row` at which `what` (`review` or `go`, classes.yml `update_keeps`) given there
    counts at its head `head` too: those that hold the same change. () when the rules keep none, or `head` is not the
    head the row's `same` was kept for."""
    same = row.data.get("same") if row is not None else None
    return () if what not in policy.update_keeps or not same or head not in same.get("heads", ()) else \
        tuple(h for h in same["heads"] if h != head)


def carried(r: dict, head: str | None) -> str:
    """What a verdict adds after a review `r` given at an earlier head than `head`: why it still counts."""
    return "" if not head or review.at(r["sha"], head) else \
        f", and {str(head)[:7]} holds the same change, brought up to date"


def word_since(row: Row | None, policy: PolicySet, head: str | None = None) -> datetime | None:
    """From when a person's word counts for change `row` at its head `head` (None: the one its row keeps): since its
    added and removed lines last moved (`same.since`) under `update_keeps: [go]`, else since its latest commit
    (`head_at`). A head the row has not learned yet (pushed since the pass read its events) keeps nothing: `head_at`
    then."""
    same = row.data.get("same") if row is not None else None
    if "go" in policy.update_keeps and same and same.get("since") and row.data.get("head_sha") in same.get("heads", ()) \
            and head in (None, row.data.get("head_sha")):
        return datetime.fromisoformat(same["since"])
    return head_at(row)


def over_rounds(issue: str | None, policy: PolicySet, ledger: Ledger, also: dict | None = None,
                step=None) -> int | None:
    """The round of changes on `issue` past the cap that still waits for a person: its number, else None. Each review
    state counts its own (`step`, the first without one): its reviews alone, against its `rounds` (classes.yml
    `review_rounds` when it names none; STK-3590). A round is one send-back (`rounds`), counted over the reviews kept
    on the issue's row and `also`, one not kept yet, and what acted on them (`acted`). A `release` from a person who
    holds it answers every round past the cap that began before it was said, each with one more round (core.review
    `rounds_ask`), so the round that waits is the first past the cap that began after the latest such release. Before,
    a release answered only the round it was said in, and a release said once a later round had begun left the earlier
    one waiting for good (STK-3590). A later review, a pass included, answers none: past the cap the change is a
    person's to decide, as the control plane's Conductor asked the owner after two review round-trips (control-plane
    agents/conductor.md:113)."""
    if not issue:
        return None
    row = ledger.get(f"board:{issue}")
    kind = row.kind if row is not None and row.kind == "build" else "request"
    step = step or policy.review_states(kind)[0]
    kept = [r for r in [*((row.data.get("reviews") or []) if row else []), *([also] if also else [])]
            if step_of(r, kind, policy).state == step.state]
    ts = list(ledger.transitions(f"board:{issue}"))
    past = rounds(kept, acted(reads.named(ledger, f"board:{issue}/runs/"), ts, policy))[step.rounds:]
    said = released_since(ts, past[0], policy) if past else None
    return next((n for n, at in enumerate(past, step.rounds + 1) if said is None or at > said), None)


def rounds(kept: list[dict], began: Sequence[datetime] = ()) -> list[datetime]:
    """When each round of changes began, over an issue's reviews. A round is one send-back: the Reviewer's `changes`
    until the work acts on them, however many changes and commits they name (an issue whose changes land together:
    two repositories, a submodule and its parent). A `changes` starts the next round when, since the round began, a run
    or a hand-in on the issue came that is not the Reviewer's (`began`: when each came, from `acted`), its change got
    that commit (`pushed`: the builder answered), or the round already sent that change back; else it is the same
    send-back. One at a commit already asked about counts again nowhere. The control plane's send-back stood until a
    worker's run started on it or the work was built again, and one more meanwhile was folded into it
    (cp/steps/dispatch.py:306-312 `pending_changes`, :300-302). A review whose change is unknown (`change_at`: under the
    Lander a change opens only at a commit the Reviewer passed, so no `changes` names one) is told apart by what acted
    alone: before, each such review was a round of its own, and two reviews of one send-back, one per repository,
    counted two (STK-3590, STK-3325, STK-3548)."""
    starts: list[datetime] = []
    seen, sent = set(), set()
    for r in sorted(kept, key=lambda r: r["at"]):
        if r["word"] != review.CHANGES or r["sha"] in seen:
            continue
        seen.add(r["sha"])
        at = datetime.fromisoformat(r["at"])
        change, pushed = r.get("change"), r.get("pushed")
        if not starts or change in sent or (pushed and datetime.fromisoformat(pushed) > starts[-1]) \
                or any(starts[-1] < b < at for b in began):
            starts.append(at)
            sent = set()
        if change is not None:
            sent.add(change)
    return starts


def acted(runs: Iterable[Row], moves: Iterable[Transition], policy: PolicySet) -> list[datetime]:
    """When the work on an issue acted on a send-back, oldest first: each run on it that began (`runs`, the issue's run
    rows, `board:<issue>/runs/<id>`), one waiting to start (lifecycle.yml `run.events` `run.queued`) or refused before
    it started (the runner's `refused`) aside, and each hand-in, a move of the issue by an agent (`moves`, its
    transitions; the watch's own move comes back from the board's member account, never an agent). The Reviewer's
    never count (`is_reviewer`). The control plane's send-back stood until a worker's run started on it or the work was
    built again (`run_started`, `built`: cp/steps/dispatch.py:306-312 `pending_changes`)."""
    waiting = policy.run_state("run.queued")
    began = [r.opened for r in runs if r.kind == "run" and r.state != waiting and r.outcome != "refused"
             and not policy.is_reviewer(str(r.data.get("agent") or ""))]
    handed = [t.at for t in moves if t.actor_type == "agent" and t.from_state is not None
              and t.from_state != t.to_state and not policy.is_reviewer(t.actor)]
    return sorted([*began, *handed])


def change_at(issue: str | None, sha: str, ledger: Ledger) -> dict:
    """The change of `issue` that has or had the commit `sha` as its head (core.lander `heads_of`), as a review keeps
    it: its row id (`change`) and, while that commit is still its head, when it got it (`pushed`); else both None.
    Before, only a change's latest head matched. No change has a commit the Lander has not landed: it opens a change
    only at a commit the Reviewer passed, so a `changes` on its work names none (`rounds` reads the runs instead)."""
    from mandately.core.lander import heads_of      # core.lander reads core.engine through core.integrator
    row = next((r for r in ledger.rows(kind="land") if issue and r.data.get("issue") == issue
                and sha in heads_of(r)), None)
    head = row is not None and str(row.data.get("head_sha") or "").lower() == sha
    return {"change": row.id if row else None, "pushed": row.data.get("head_at") if head else None}


def released_since(ts: list[Transition], since: datetime, policy: PolicySet) -> datetime | None:
    """When a person who holds `release` last said it among an issue's transitions `ts` from `since`, a word said for
    it on another issue included (`_forward`); None when nobody did. It answers a round past the cap (`over_rounds`),
    and hands that round's findings to the builder (core.reactions `review.changes`)."""
    return max((t.at for t in ts if t.at >= since and t.rule == "command.release" and t.verdict == "proceed"
                and t.actor_type == "person" and not policy.is_agent(t.actor) and policy.has_role(t.actor, "release")),
               default=None)


def _take_review(event: Event, t: Transition, row: Row, policy: PolicySet, ledger: Ledger) -> Transition | None:
    """A review the Reviewer gave (`reviewer.*`, proceed, or a round past the cap) kept on its issue's row, so the
    merge check finds it by its commit, with the change that has or had that commit as its head and when it got it
    (`change`, `pushed`, `change_at`, for `rounds`; both None for a commit no change has had yet, as every `changes`
    on work the Lander lands): the transition says the same in words."""
    r = review.parse(str(event.data.get("text", "")))
    counted = t.verdict == "proceed" or t.rule.startswith(f"{review.ROUNDS}@")
    if r is not None and r.word == review.NONE:     # nothing to land: kept apart, as no change reads it (core.review)
        if t.verdict == "proceed" and (row.data.get(review.NOTHING) or {}).get("event") != event.id:
            row.data[review.NOTHING] = {"name": event.actor.name or t.actor, "by": t.actor, "at": event.at.isoformat(),
                                        "event": event.id, **({"sha": r.sha} if r.sha else {})}
        return None
    if r is None or not counted or any(x.get("event") == event.id for x in row.data.get("reviews") or []):
        return None
    findings = [ln.rstrip() for ln in str(event.data.get("text", "")).strip().splitlines()[1:] if ln.strip()]
    row.data.setdefault("reviews", []).append({"sha": r.sha, "word": r.word, "name": event.actor.name or t.actor,
                                               "by": t.actor, "at": event.at.isoformat(), "event": event.id,
                                               "state": step_at(row, event.actor.id, policy).state,
                                               **({"findings": "\n".join(findings)[:FINDINGS]} if findings else {}),
                                               **change_at(event.ref, r.sha, ledger)})
    return _passed_on(event, t, row, r, policy, ledger)


def _passed_on(event: Event, t: Transition, row: Row, r, policy: PolicySet, ledger: Ledger) -> Transition | None:
    """The move a pass makes (STK-3590): work in the review state the pass was given for goes to the next review state,
    after the last to the kind's `passed` state (core.policy `review_next`), so the state's clocks stop on work that
    passed it. The board's status stays: no status need mean the next state, as `merged` (core.closing). The control
    plane's approve moved built to approved at once (its policy/lifecycle.yml:151). Work with more than one open change
    moves once none of them waits at that state or before it (`waiting`): the pass of one head leaves the work where
    the other head is still reviewed, so that state's entry wake and limits stay with it, and the next state's entry
    wake names every head it reviews (core.reactions `named`)."""
    state = row.data["reviews"][-1]["state"]
    to = policy.review_next(row.kind, state) if r.word == review.PASS and t.verdict == "proceed" else None
    if to is None or row.state != state or row.closed is not None:
        return None
    names = [s.state for s in policy.review_states(row.kind)]
    if any(w in names[:names.index(state) + 1] for _, _, w, _ in waiting(event.ref, policy, ledger, row)):
        return None
    row.state = to
    return Transition(row.id, event.at, to, t.actor, t.actor_type, from_state=state, event=f"{event.id}#passed",
                      verdict="record", rule=PASSED_ON,
                      reason=f"{event.actor.name or t.actor} passed it at {r.sha[:7]}: from `{state}` to `{to}`.")


def back_to(issue: str | None, state: str, ref: str, sha: str, at: datetime, actor: Actor, policy: PolicySet,
            ledger: Ledger) -> Transition | None:
    """The move back a push makes (STK-3590): the merge check of change `ref` at its head `sha` waits at the review
    state `state` ("" for the first), and the work of `issue` sits in a later review state or the kind's `passed`
    state, because a push came that its reviews do not carry. The work goes back to `state`, so that state's entry wake
    and limits ask its role, and the later state's limits stay silent: the work's state and the step the check waits at
    are one. Recorded once per head (`review.again`); None when nothing moves, as for one review state that names no
    state (the default pack's). New: the control plane had no such push, its request stayed `gated` through a land's
    restack (its policy/lifecycle.yml:162) and a new version came back through `changes_needed` (:163), while its land
    row re-asked the review its gate waited for (:621)."""
    row = ledger.get(f"board:{issue}") if issue else None
    if row is None or row.closed is not None or row.kind not in ("request", "build"):
        return None
    names = [s.state for s in policy.review_states(row.kind)]
    state = state or names[0]
    if not state or state not in names:
        return None
    later = {*names[names.index(state) + 1:], policy.passed_to.get(row.kind) or policy.passed_to.get("request")}
    if row.state not in later - {None}:
        return None
    t = Transition(row.id, at, state, actor.id, actor.type, from_state=row.state, event=f"{ref}#again@{sha}",
                   verdict="record", rule=AGAIN,
                   reason=f"{ref} is at {sha[:7]}, which its reviews do not carry: from `{row.state}` back to `{state}`, "
                          "the first review step not passed there.")
    if not ledger.record(t):
        return None
    row.state = state
    ledger.put(row)
    return t


def head_at(row: Row | None) -> datetime | None:
    """When a change last got new commits: a word given before it approved older code."""
    raw = (row.data.get("head_at") if row else None)
    return datetime.fromisoformat(raw) if raw else None


def _stale_review(event: Event, row: Row | None) -> bool:
    """An approval of a commit the change has since moved past."""
    head = row.data.get("head_sha") if row else None
    sha = event.data.get("commit_id")
    return event.kind == "pr.review" and event.data.get("state") == "approved" and bool(head and sha) and sha != head


HEADS = 100                     # how many of a change's heads its row keeps


def _learn(event: Event, data: dict) -> None:
    """What an event teaches a change's row: its latest commit and when it came (`head_sha`, `head_at`; `heads`: every
    commit that was its latest, oldest first), the commit its merge made and the paths it brought (`paths`, in the same
    write that records the merge: a step after it kept them before, and every direct push since 2026-11-13 reached
    the ledger without them, so each train that carried one went to every plane), the issue its title, branch or the
    board's run names (`issue`: the request it is for, and `issue_from`: which of the three; a key only its description
    names stays in `refs`, for the record), its latest labels, its revert, the incident it says it fixes."""
    head = event.data.get("head_sha") or (event.data.get("sha") if event.kind in ("pr.opened", "pr.head") else None)
    if head and event.kind.startswith("pr.") and head != data.get("head_sha"):
        # every head it had (`heads`, the newest HEADS kept): a review of an earlier one is of this change (core.lander)
        data["heads"] = list(dict.fromkeys([*(data.get("heads") or []), *filter(None, [data.get("head_sha")]),
                                            head]))[-HEADS:]
        # never dated before the head it replaces: a go given between the two was for the older one
        before = data.get("head_at")
        data["head_sha"] = head
        data["head_at"] = max(event.at, datetime.fromisoformat(before)).isoformat() if before else event.at.isoformat()
    if event.kind in ("pr.merged", "push.main") and event.data.get("sha"):
        data["merged_sha"] = event.data["sha"]
        data.setdefault("merged_at", event.at.isoformat())     # kept past a revert, which reopens the row (core.shipper)
    if event.kind in ("pr.merged", "push.main") and isinstance(event.data.get("paths"), list):
        data["paths"] = sorted({str(x) for x in event.data["paths"]})   # the planes it is on (core.shipper `planes`)
    if _issue(event):                           # the request it is for: never a key only its description names
        data["issue"] = _issue(event)
        data["issue_from"] = event.data.get("issue_from", "title")    # where it was named, for the issue page
    if "labels" in event.data and event.kind.startswith("pr."):
        data["labels"] = list(event.data["labels"] or [])
    if event.data.get("fixes_incident") and event.kind.startswith(("pr.", "push.")):
        data["fixes_incident"] = event.data["fixes_incident"]   # the incident it fixes, as core.incidents `named` reads
    if event.kind == "change.reverted":
        for k, to in (("by", "reverted_by"), ("by_sha", "reverted_by_sha"), ("reverted_sha", "reverted_sha")):
            if event.data.get(k):
                data[to] = event.data[k]


MERGE_TIMES = "merge-times-kept"    # a mark: the changes a revert reopened before `merged_at` was kept hold it


def keep_merge_times(policy: PolicySet, ledger: Ledger, now: datetime) -> list[str]:
    """Give each change a revert reopened before the engine kept `merged_at` (STK-5251) its merge's own time, the
    transition that merged it, once a ledger (STK-5268): the revert moved its row, so the Shipper read it as merged at
    the revert (core.shipper `_merged_at`), after any pin. Returns the rows given it; none once MERGE_TIMES is marked."""
    if ledger.marks(MERGE_TIMES).get(MERGE_TIMES):
        return []
    merged = {policy.change_state("pr.merged"), policy.change_state("push.main")} - {None}
    out = []
    for row in ledger.rows(kind="land"):
        if not row.data.get("reverted_by") or not row.data.get("merged_sha") or row.data.get("merged_at"):
            continue
        at = min((t.at for t in history(row.id, ledger) if t.to_state in merged and t.from_state not in merged),
                 default=None)
        if at is not None:
            row.data["merged_at"] = at.isoformat()
            ledger.put(row)
            out.append(row.id)
    ledger.set_mark(MERGE_TIMES, now.isoformat())
    return out


APPETITE_MARK = "appetite:"     # a ledger mark per `appetite <n>` that stood, by its event id: n (core.appetite)
REDACTOR = Actor("mandately", "Mandately", "bot")     # Mandately's own records: never a person's touch or agent work

# A board unit's kind of work and playbook (core.playbooks): the board mark, the key on the row, and the rule and event
# suffix of the transition a later change of it adds.
WORK_MARKS = (("kind", "work_kind", "kinds.retyped", "retyped"), ("playbook", "playbook", "playbooks.changed",
                                                                  "playbook"))


def _take_work(event: Event, row: Row, policy: PolicySet, created: bool,
               latest: bool) -> list[tuple[str, str | None, str | None]]:
    """Keep a board unit's kind of work and playbook on its row (`work_kind`, `playbook`), from the marks the pack
    names, from its first event that carries its metadata: that is recorded at shaping. Returns (mark, was, now) for
    each that a later event changes, which gets a transition of its own. An event without metadata changes neither,
    and one older than the row only fills a mark the row lacks."""
    if "metadata" not in event.data:
        return []
    kind, book = playbooks.marked(event.data.get("metadata"), policy.playbooks)
    kind, book = plans.kept(row, "kind", kind), plans.kept(row, "playbook", book)   # a person's confirmed values
    out = []
    for (mark, key, _, _), now in zip(WORK_MARKS, (kind, book)):
        was = row.data.get(key)
        if key == "playbook" and was is not None and playbooks.named(was) != was:      # an old name: UI15, STK-3071
            was = row.data[key] = playbooks.named(was)
        if now == was or not latest and was is not None:
            continue
        if now is None:
            row.data.pop(key, None)
        else:
            row.data[key] = now
        if not created and was is not None:
            out.append((mark, was, now))
    return out


def _work_change(mark: str, was: str | None, now: str | None) -> str:
    if mark == "kind":
        return f"Re-typed from {was or playbooks.NOT_TYPED} to {now or playbooks.NOT_TYPED}."
    return f"Playbook changed from {was or 'none'} to {now or 'none'}."


# A change named in an ask issue's title: `<repo>#<n>` or `<owner>/<repo>#<n>`.
CHANGE_REF = re.compile(r"(?<![\w./-])(?P<repo>[A-Za-z0-9][\w.-]*(?:/[\w.-]+)?)#(?P<n>\d+)\b")


def _for(event: Event, t: Transition, row: Row, policy: PolicySet, ledger: Ledger) -> list[str]:
    """The rows a word said in a comment is for besides its own: the issues and the changes it names (`release STK-2
    STK-3`, `ship acme/api#7`), and, when it stood on an ask issue (lifecycle.yml `asks:`), the issue it asks for (its
    parent) and the changes its title names. On an ask issue under the control issue, a word is for that ask alone
    (`_change_alone`): never the control issue's, where `hold` is a lever (core.control) and a word answers the asks
    waiting there."""
    if not t.rule.startswith("command."):
        return []
    cmd = commands.parse(str(event.data.get("text", "")), policy.words)
    rows = [f"board:{k}" for k in cmd.targets] if cmd else []
    for ref in cmd.changes if cmd else ():
        rows += [r.id for r in ledger.rows(kind="land") if names_change(r.id, ref)]
    marks = {k: event.data.get(k, row.data.get(k)) for k in ("metadata", "title")}
    if t.verdict == "proceed" and event.kind == "issue.comment" and policy.is_ask(marks):
        parent = event.data["parent"] if "parent" in event.data else row.data.get("parent")
        alone = _change_alone(event.ref, parent, ledger) if parent else None
        rows += alone if alone is not None else [f"board:{parent}"] if parent else []
        for m in CHANGE_REF.finditer(str(marks["title"] or "")):
            rows += _change_rows(m.group("repo"), m.group("n"), ledger)
    return rows


def _on_ask(event: Event, policy: PolicySet, ledger: Ledger) -> bool | None:
    """Was the word said on an ask issue (lifecycle.yml `asks:`)? Then it is judged on the work it asks about, which
    `_for` carries it to and `_refused_for` checks as on its own issue, never on the ask issue's own row: on 2026-11-19
    the owner's `Release` on STK-3924, STK-3667's release ask, was refused as "STK-3924's shape phase does not end".
    True when it was and that work is known (its parent, or a change its title names, as `_for` reads them); None when
    it was and no work is known: the word is then judged on its own row, as before, never unchecked (a train's own
    issue is such an ask issue, and core.shipper hears its `ship` and `hold` there); False on any other issue."""
    row = ledger.get(_row_id(event))
    marks = {k: event.data.get(k, row.data.get(k) if row is not None else None) for k in ("metadata", "title")}
    if event.kind != "issue.comment" or not policy.is_ask(marks):
        return False
    parent = event.data["parent"] if "parent" in event.data else row.data.get("parent") if row is not None else None
    return True if parent or CHANGE_REF.search(str(marks["title"] or "")) else None


def _change_alone(ask_issue: str, parent: str, ledger: Ledger) -> list[str] | None:
    """The rows a word on `ask_issue` is for alone, when it is an ask issue filed under the control issue `parent`
    (core.control): it answers its own ask there (core.watch `_close`, on the ask issue's own row) and is carried
    nowhere else, never to the control issue, where `hold` is a lever and a word would answer whatever other ask waits
    there. For the merge check's ask issue for a change that names no issue (core.watch `_check_asks`), the change each
    of its ask rows keeps (`data.change`), those the ledger holds; else none. The departure's ship ask hears its
    `ship` on its own ask issue too (core.shipper `heard` reads the comment there, its `_work_issue` the parent).
    None for an ask issue under any other issue, whose word goes to its parent as before."""
    if not _under_control(parent, ledger):
        return None
    key = ask_issue.upper()
    changes = {str(r.data["change"]) for r in ledger.rows(kind="ask")
               if r.data.get("change") and str(r.data.get("child") or "").upper() == key}
    return [f"git:{c}" for c in sorted(changes) if ledger.get(f"git:{c}") is not None]


def _under_control(parent: str | None, ledger: Ledger) -> bool:
    """Is `parent`, an ask issue's parent, the control issue (core.control)? Then the ask issue is for its own ask
    alone: a word said on it (`_change_alone`) and a `## Consent` block posted on it (`_asked_for`) never count for the
    control issue, which is nobody's work and where `hold` is a lever."""
    from mandately.core import control      # control reaches the engine through core.asks
    return bool(parent) and str(parent).upper() == str(control.at_issue(ledger) or "").upper()


def names_change(row_id: str, ref: str) -> bool:
    """Does `ref` (`<repo>#<n>` or `<repo>@<sha>`, as a word names a change) name the change row `row_id`? A short repo
    name matches the change under any owner."""
    rid, ref = row_id.lower(), ref.lower()
    return rid == f"git:{ref}" or rid.startswith("git:") and rid.endswith(f"/{ref}")


def _change_rows(repo: str, n: str, ledger: Ledger) -> list[str]:
    """The ledger's change rows for `<repo>#<n>`: a short repo name matches the change under any owner."""
    if "/" in repo:
        return [f"git:{repo}#{n}"] if ledger.get(f"git:{repo}#{n}") else []
    short, tail = f"git:{repo}#{n}".lower(), f"/{repo}#{n}".lower()
    return [r.id for r in ledger.rows(kind="land") if r.id.lower() == short or r.id.lower().endswith(tail)]


def _forward(event: Event, t: Transition, rows: list[str], ledger: Ledger) -> None:
    """Record a word on each row it was said for: the same verdict, rule and speaker, the row staying where it is. A
    row the ledger does not hold is skipped, and so is one that has the word already."""
    for rid in dict.fromkeys(rows):
        row = ledger.get(rid)
        eid, data = copy_for(event.id, rid.split(':', 1)[1], t)
        if row is None or rid == t.row_id or any(x.event == eid for x in ledger.transitions(rid)):
            continue
        ledger.record(Transition(row_id=rid, at=t.at, to_state=row.state, from_state=row.state, actor=t.actor,
                                 actor_type=t.actor_type, event=eid, verdict=t.verdict, rule=t.rule,
                                 reason=f"{t.reason} (said on {event.ref})", agrees=None, data=data))


def _release_word(t: Transition) -> bool:
    """A release: a person's `release` the engine took, or the Reviewer's on a proposal (a counted `reviewed: agree`, or
    the release core.delegation recorded on it, STK-3000)."""
    return t.rule == "command.release" and t.verdict == "proceed" or t.rule in selection.RELEASES


# A host session's take note (lifecycle.yml `hosts.note`) on host-session work: it starts the work, as a move to the
# start state does, before the board's status moves (the control plane's TAKEN_NOTE, STK-2124).
TAKEN = "host.taken"


def started(rid: str, policy: PolicySet, ledger: Ledger) -> bool:
    """Has the work been released or started (a take note counts)? From then its description's consent no longer
    changes. After a person's `draft` only a person's own move to the start state starts it (`_starts`)."""
    return started_at(rid, policy, ledger) is not None


def started_at(rid: str, policy: PolicySet, ledger: Ledger) -> datetime | None:
    """When the work was first released or started (`started`); None while it was not."""
    hist = history(rid, ledger)
    asked = _asked_to_draft(hist, policy)
    return min((t.at for t in hist if t.to_state == policy.start_state and _starts(t, asked, policy)
                or _release_word(t) or t.rule == TAKEN and t.verdict == "proceed"), default=None)


def _asked_to_draft(hist: list[Transition], policy: PolicySet) -> datetime | None:
    """When a person first said a `draft` the engine took on the request (core.dispatch `drafts`), or None. Read from
    its history, so the board's replay in the `plan` tool (core.tools) reads it as the watch's ledger does."""
    return min((t.at for t in hist if t.rule == DRAFT and t.verdict == "proceed" and _person(t, policy)), default=None)


def _starts(t: Transition, asked: datetime | None, policy: PolicySet) -> bool:
    """Does `t`, a transition into the start state, start the work? Yes, unless a person said `draft` before it
    (`asked`): the request went to the Planner to draft it, and then only a person's own move into the start state
    does. The draft run's move starts nothing, nor does a word or an edit while the issue sits there."""
    return asked is None or t.at < asked or _person(t, policy) and t.from_state != t.to_state


def _take_consent(event: Event, row: Row, policy: PolicySet, ledger: Ledger) -> None:
    """A request's consent (Row.consent): its description's `## Consent` block as it stood when the work was released
    or started, and every block a person who may release posted in a comment since (core/consent.py). A block posted
    on an ask issue (lifecycle.yml `asks:`) counts for the work it asks for too (`_asked_for`), as a word said there
    does (`_for`): recorded on that work's row as well, by the comment's own event id. Never on the control issue's
    row: on an ask issue under it, a block counts only for other work its ask row is about."""
    block = event.data.get("consent_block")
    if block is not None and not started(row.id, policy, ledger):
        row.consent["description"] = block
    if event.kind == "issue.comment" and not event.data.get("edited") and event.actor.type == "person":
        found = consent.section(str(event.data.get("text") or ""))
        who = policy.person(event.actor.id)
        if not found or not policy.has_role(who, "release"):
            return
        for target in [row, *_asked_for(event, row, policy, ledger)]:
            if all(c.get("event") != event.id for c in target.consent.get("comments") or []):
                target.consent.setdefault("comments", []).append(
                    {"by": who, "at": event.at.isoformat(), "event": event.id, "text": found})
                if target is not row:           # `row` is put by `apply`; the work's row is put here
                    ledger.put(target)


def _asked_for(event: Event, row: Row, policy: PolicySet, ledger: Ledger) -> list[Row]:
    """The work row an ask issue asks for, when `row` is one (`policy.is_ask`, its marks read as `_for` reads them):
    its parent, else the work an agent's ask posted there names (core.asks `FOR_LINE`, kept as the first ref of the ask
    row whose refs hold the ask issue). Under the control issue (`_under_control`) the parent is nobody's work: the
    work its ask row is about, when that is not the control issue, and none for the asks about none (the merge check's
    for a change that names no issue, the departure's ship ask, the agents ask), whose block stays on the ask issue's
    own row (STK-3557; new: the control plane filed no ask under its control issue). [] for any other issue, or when
    the ledger holds no such row."""
    marks = {k: event.data.get(k, row.data.get(k)) for k in ("metadata", "title")}
    if not policy.is_ask(marks):
        return []
    parent = event.data["parent"] if "parent" in event.data else row.data.get("parent")
    if parent and not _under_control(parent, ledger):
        work = f"board:{parent}"
    else:
        work = next((r.refs[0] for r in ledger.rows(kind="ask") if row.id in r.refs[1:]), None)
        if parent and work and work.upper() == f"board:{parent}".upper():
            work = None                         # an ask about no work, kept on the control issue: binds nothing
    found = ledger.get(work) if work and work != row.id else None
    return [found] if found is not None and found.kind == "request" else []


WILD = re.compile(r"[*?\[]")    # a glob's wildcard: an entry with one names no path exactly


def owners_consent(issue: str | None, repo: str | None, held: list[str], policy: PolicySet,
                   ledger: Ledger) -> tuple[list[str], list[str]] | None:
    """(the `scope:` lines, the owners who gave them) that stand for the owner's go on each of the `held` paths of a
    change of `issue` in `repo`, or None when one is not given so (classes.yml `consent_stands_for_owner_go`). A held
    path stands when a `scope:` entry names it exactly, never a glob or a folder that only covers it, in consent an
    owner gave: the description's block taken when an owner's own `release` started the work (`_released_by_owner`;
    never the Reviewer's agree, a release by delegation, a person who is not the owner, or an edit after the release),
    or a block an owner posted since (Row.consent `comments`), on the issue or, under `consent_with_parent`, an issue
    above it; or an owner's `widen` or bounds reply (Row.consent `replies`, kept on the request at the top, `_widened`).
    A path sensitive.yml `never_consent` names never stands. The control plane's gate (policy/consent.yml `gate: "on"`,
    tools/preapproval.py:882 `gate_verdict`: "every held path named exactly by a scope line, none under `never`"),
    whose held lines came from a person's release alone (tools/preapproval.py:761 AUTO_KINDS, :776 `auto_lines`: an
    auto-release records no held path)."""
    row = ledger.get(f"board:{issue}") if issue else None
    if not policy.consent_stands_for_owner_go or row is None or not repo or not held or \
            not released(row.id, row.data.get("parent") or "", policy, ledger):
        return None
    rows = lineage(row.id, row.data.get("parent"), ledger) if policy.consent_with_parent else [row.id]
    exact: dict[tuple[str, str], str] = {}
    for rid in rows:
        r = ledger.get(rid)
        if r is None:
            continue
        by = _released_by_owner(rid, policy, ledger)
        blocks = ([(by, r.consent.get("description"))] if by else []) + \
            [(c.get("by"), c.get("text")) for c in r.consent.get("comments") or [] if c.get("by") in policy.owner]
        for who, text in blocks:
            for rp, p in consent.parse(text).scope or ():
                if not WILD.search(p) and not p.endswith("/"):
                    exact.setdefault((rp, p), str(who))
    for rid in lineage(row.id, row.data.get("parent"), ledger):    # widenings are kept on the request at the top
        r = ledger.get(rid)
        for c in (r.consent.get("replies") or []) if r else []:
            for rp, p in (consent.parse(c.get("text")).scope or ()) if c.get("by") in policy.owner else ():
                if not WILD.search(p) and not p.endswith("/"):
                    exact.setdefault((rp, p), str(c.get("by")))
    lines, who = [], []
    for path in held:
        hit = next(((rp, p, w) for (rp, p), w in exact.items() if p == path and consent._same_repo(rp, repo)), None)
        if hit is None or policy.never_consented(path, repo):
            return None
        lines.append(f"scope: {hit[0]}:{path}")
        who.append(hit[2])
    return lines, list(dict.fromkeys(who))


def _released_by_owner(rid: str, policy: PolicySet, ledger: Ledger) -> str | None:
    """The owner whose own `release` started the work on `rid` (its first start, `started_at`), so its description's
    block, taken then (`_take_consent`), is that owner's consent; None when anything else started it first."""
    at = started_at(rid, policy, ledger)
    t = next((t for t in history(rid, ledger) if at is not None and t.at == at and t.rule == "command.release"
              and t.verdict == "proceed" and _person(t, policy)), None)
    who = policy.person(t.actor) if t is not None else None
    return who if who in policy.owner else None


def filing_gaps(rid: str, policy: PolicySet, ledger: Ledger, at: datetime | None = None) -> list[str]:
    """Every part a person's `release` of the work on `rid` is refused for (classes.yml `consent_enforce: refuse`):
    those its filing lacks, as selection.yml's `filing` rows read it (core.intake `filing`: its project, playbook,
    class, outcome item, consent lines and box check, each where its template names it). [] when nothing is refused:
    `consent_enforce` is off, the row is no request or item that waits for a release (an item released with its request
    works inside the request's consent; host-session work, an ask and standing work wait for none), or it was released
    or started already. The control plane's release check (cp/intake.py:1157-1166 `release`, tools/preapproval.py:568
    `release_problems`, policy/consent.yml:20 `enforce: refuse`): a person's release only, never the auto-release's or a
    parent's; it read the consent lines alone, the other parts are new (STK-3605). A release said `at` a day before
    classes.yml `consent_enforce_since` is not refused: the control plane only warned until it refused
    (policy/consent.yml:18-20, since 2026-11-02, STK-2472), so the release it took then stands."""
    from mandately.core import intake           # it reads this module
    row = ledger.get(rid)
    if policy.consent_enforce != "refuse" or row is None or row.kind != "request" or row.closed is not None:
        return []
    if at is not None and policy.consent_enforce_since is not None and at.date() < policy.consent_enforce_since:
        return []
    route = row.data.get("route") or {}
    if route.get("kind") not in ("request", "item") or route.get("start") not in ("release", "review") or \
            released(rid, row.data.get("parent") or "", policy, ledger):
        return []
    f = intake.filing(row, policy, ledger)
    return list(f.missing) if f is not None else []


def exit_waits(rid: str, word: str, policy: PolicySet, ledger: Ledger) -> str | None:
    """Why a person's `word` (`release`, `go` or `ship`) said on the work on `rid` now is refused by the rows of the
    phase it would end (playbooks.yml `exit_check`, core.phases `held`): the note its refusal says; None when nothing
    refuses it. New (STK-3605, the owner 2026-11-15: each phase's `produces` is its exit check): the control plane had
    no playbooks, so no phase's end waited on what it produces."""
    from mandately.core import phases           # it reads this module
    row = ledger.get(rid)
    found = phases.held(row, word, policy, ledger)
    return phases.refusal(rid.removeprefix("board:"), word, found, policy) if found is not None else None


def release_refused(rid: str, policy: PolicySet, ledger: Ledger, at: datetime | None = None,
                    word: str = "release") -> tuple[str | None, bool]:
    """(why a person's `word` of the work on `rid` would be refused now, in the note its refusal says, None when
    nothing refuses it; whether its phase's exit check refused it): the parts its filing lacks first (`filing_gaps`,
    `refusal`), then the rows of the phase it would end (`exit_waits`), in the order the word's rows read them. The
    one read the word said for other work (`_refused_for`) and the Inbox's Release item, its batch and what it would
    be refused for (core.inbox_reads `consent_line`) take, so a refusal added here reaches the Inbox with no second
    edit."""
    gaps = filing_gaps(rid, policy, ledger, at)
    return (refusal(rid.removeprefix("board:"), gaps, policy, ledger), False) if gaps else \
        ((waits := exit_waits(rid, word, policy, ledger)), waits is not None)


def lacking(ref: str, gaps: list[str], policy: PolicySet, ledger: Ledger) -> str:
    """What a person's `release` of `ref` is refused for, as one clause: the parts its filing lacks (`filing_gaps`),
    the consent lines by kind with the class that needs them. `refusal` says it after the word, and the Inbox before
    it (`release_refused`)."""
    from mandately.core import intake           # it reads this module
    row = ledger.get(f"board:{ref}")
    klass = str(((row.data.get("route") or {}).get("klass") if row else None) or policy.default_class)
    f = intake.filing(row, policy, ledger) if row is not None else None
    if f is not None and f.needs == intake.BEFORE:      # old work: its consent alone, in the words of before STK-3605
        named = [f"`{k}`" for k in f.lacks]
        lines = named[0] if len(named) == 1 else ", ".join(named[:-1]) + " and " + named[-1]
        return (f"the `## Consent` block on {ref} lacks {lines}, which class {klass} needs before it starts "
                "(classes.yml `consent_enforce`)")
    found = intake.Filing(f.needs if f else "", f.why if f else "", tuple(gaps), f.lacks if f else (),
                          f.checks if f else (), widens=f.widens if f else (), wide=f.wide if f else ())
    return f"{ref} is filed without {intake.lacking(found, klass)}, which it names before it starts (selection.yml " \
           "`filing`)"


def keeps(gaps: list[str]) -> bool:
    """Is a person's `release` refused for these filing gaps kept until they close (core.intake `HELD`)? Yes when no
    consent line is among them: a playbook, an outcome item or a box check the Conductor fills in changes nothing the
    person agreed to (STK-4739: STK-4722's release came 92 seconds after its filing and was refused). A gap in the
    consent lines is refused as before, since the release agrees to the block as it stands (STK-3326)."""
    return bool(gaps) and "consent" not in gaps


def refusal(ref: str, gaps: list[str], policy: PolicySet, ledger: Ledger) -> str:
    """Why a person's `release` of `ref` was refused: the parts its filing lacks (`filing_gaps`, `lacking`), the control
    plane's "Release refused (policy/consent.yml `enforce: refuse`)" note, and who adds them (classes.yml
    `consent_fix`); a release kept until they are there (`keeps`) says so instead."""
    from mandately.core import intake           # it reads this module
    row = ledger.get(f"board:{ref}")
    f = intake.filing(row, policy, ledger) if row is not None else None
    where = " (the consent lines in its description, or in a `## Consent` comment)" if "consent" in gaps else ""
    fix = ("Mandately asks the agent that plans your work to find it and write it on the issue" if gaps == ["cause"]
           else f"The {policy.consent_fix} is asked to add them" if policy.consent_fix else
           f"Add them to the issue{where}")
    if f is not None and f.needs == intake.BEFORE:      # old work: the words of before STK-3605
        fix = (f"The {policy.consent_fix} is asked to write them into its description" if policy.consent_fix else
               "Add them to its description, or post them in a `## Consent` comment")
    if keeps(gaps):
        return (f"Release waits: {lacking(ref, gaps, policy, ledger)}. {fix}. The `release` is kept: it takes effect "
                "once they are there, with no second `release`.")
    return f"Release refused: {lacking(ref, gaps, policy, ledger)}. {fix}; say `release` again once they are there."


def _refused_for(event: Event, t: Transition, row: Row, policy: PolicySet, ledger: Ledger) -> None:
    """A person's `release`, from someone who holds it, said for other work (the issues it names, or an ask issue's
    work, `_for`): each of those decides on its own, under the event id `_forward` would give it, so the forward
    leaves it so. One whose filing lacks a part (`filing_gaps`), or the rows of whose phase the word ends say it waits
    (`exit_waits`, STK-3605), records the word as refused; the rest as it stood, and
    as said when only its own issue, one it names too, was refused for its filing. The control plane
    refused each issue a release named on its own (cp/intake.py:1157-1166); the rest of the word stands."""
    cmd = commands.parse(str(event.data.get("text", "")), policy.words) if event.kind == "issue.comment" else None
    if t.rule != "command.release" or cmd is None or event.data.get("edited") or not _person(t, policy) or \
            not policy.has_role(policy.person(t.actor), cmd.right):
        return
    for rid in dict.fromkeys(_for(event, t, row, policy, ledger)):
        target = ledger.get(rid)
        eid, data = copy_for(event.id, rid.split(':', 1)[1], t)
        if target is None or rid == t.row_id or any(x.event == eid for x in ledger.transitions(rid)):
            continue
        why = release_refused(rid, policy, ledger, t.at, cmd.word)[0]       # its filing, then its phase's rows
        if why is None and t.verdict == "proceed":
            continue                            # the forward records it as it stood
        ledger.record(Transition(row_id=rid, at=t.at, to_state=target.state, from_state=target.state, actor=t.actor,
                                 actor_type=t.actor_type, event=eid, verdict="refuse" if why else "proceed",
                                 rule=t.rule, reason=f"{why or f'{t.actor} said `{cmd.word}`.'} (said on {event.ref})",
                                 agrees=None, data=data))


CONSENT_ASK = "consent.ask"     # the rule the merge check's consent ask is kept under (core.gate `CONSENT_RULE`)
WIDENED = "consent.widened"     # lines a `widen` or a bounds reply added, on the request at the top (`_widened`)


def widening(event: Event, cmd: commands.Command, policy: PolicySet, ledger: Ledger) -> list[tuple[Row, list[str]]]:
    """(the merge check's consent ask, the lines it names) for each such ask open on the work a `widen` is for, asked
    before it was said: the issues it names, else its own issue, or the work of the ask issue it is said on. The lines
    are those the watch kept on the ask's row (core.watch `_check_asks`, core.gate `lines_of`)."""
    row = ledger.get(_row_id(event))
    if cmd.targets:
        work = [f"board:{k}" for k in cmd.targets]
    elif row is not None and policy.is_ask({k: event.data.get(k, row.data.get(k)) for k in ("metadata", "title")}):
        parent = event.data["parent"] if "parent" in event.data else row.data.get("parent")
        work = [f"board:{parent}"] if parent else []
    else:
        work = [_row_id(event)]
    return [(a, list(a.data["lines"])) for a in ledger.rows(kind="ask", open_only=True)
            if a.closed is None and a.refs[:1] and a.refs[0] in work and a.data.get("rule") == CONSENT_ASK
            and a.data.get("lines") and a.opened <= event.at]


def _take_widen(event: Event, t: Transition, policy: PolicySet, ledger: Ledger) -> None:
    """A person's `widen` that stood (`decide`: they hold `release`, and a consent ask waits on the work): the lines
    each such ask names join the consent of the request at the top of its work as that person's own, the same entry
    and the same `consent.widened` record a bounds reply with those lines makes (`_widened`), and the ask closes,
    answered by the word (core.asks `answered`). Nobody types or pastes the lines: Mandately writes them (STK-3326,
    the owner 2026-11-14). The control plane's one-line bounds reply (cp/intake.py:1875-1915) took the lines typed."""
    from mandately.core import asks              # it reads this module
    if t.rule != "command.widen" or t.verdict != "proceed" or event.kind != "issue.comment":
        return
    cmd = commands.parse(str(event.data.get("text", "")), policy.words)
    who = policy.person(t.actor)
    for ask, lines in widening(event, cmd, policy, ledger) if cmd else []:
        _widened(ask.refs[0], who, event.at, f"{event.id}#{ask.id}", "\n".join(lines),
                 f"with `widen`, the answer to the merge check's ask about {ask.data.get('change') or 'the change'}",
                 ledger)
        asks.answered(ask, t, ledger)


def _widened(work: str, who: str, at: datetime, eid: str, block: str, how: str, ledger: Ledger) -> Transition | None:
    """Add `block` (consent lines) as `who`'s to the consent of the request at the top of `work`'s lineage
    (`Row.consent["replies"]`, kept apart from the blocks so it never binds a kind the request leaves unbound), which
    that row and each row below it read (`consent_of_row`), with one `consent.widened` record there saying who, when,
    the lines and `how`. None when `eid` is recorded there already, or the work is unknown."""
    top = ledger.get(work)
    top = ledger.get(lineage(work, top.data.get("parent") if top else None, ledger)[-1]) if top else None
    if top is None or any(c.get("event") == eid for c in top.consent.get("replies") or []):
        return None
    top.consent.setdefault("replies", []).append({"by": who, "at": at.isoformat(), "event": eid, "text": block})
    ledger.put(top)
    t = Transition(row_id=top.id, at=at, to_state=top.state, from_state=top.state, actor=who, actor_type="person",
                   event=f"{eid}#consent", verdict="record", rule=WIDENED,
                   reason=f"{who} widened the consent of {top.id.removeprefix('board:')} {how} on "
                          f"{work.removeprefix('board:')}: " + "; ".join(block.splitlines()) + ".")
    return t if ledger.record(t) else None


CLASS_SET = "class.set"         # the class of work a person's word set on a row (`_take_class`)


def class_said(event: Event, t: Transition, policy: PolicySet) -> str | None:
    """The class of work a person's word that stood sets: `class <name>`, or a team's word that sets one beside its
    command (lifecycle.yml `words`, `expedite: {command: release, class: expedite}`); None for any other word."""
    if t.verdict != "proceed" or not t.rule.startswith("command.") or event.kind != "issue.comment" or \
            not _person(t, policy):
        return None
    cmd = commands.parse(str(event.data.get("text", "")), policy.words)
    if cmd is None:
        return None
    return (cmd.klass if cmd.word == "class" else None) or policy.word_class.get(cmd.right)


def _take_class(event: Event, t: Transition, klass: str, rows: list[str], policy: PolicySet, ledger: Ledger) -> None:
    """Write the class a person's word set (`class_said`) where admission, the WIP and a `pause` read it: metadata
    `class` on each board row the word stands for (its own, or an ask issue's work, and the issues it names; core.selection
    `lineage_class`), and the admission's class of one admitted already (core.dispatch `_class_of`, the selection's
    slots). Kept on the row as `class_word` with what the board showed then, so a later board event that still shows
    that keeps the word's class (`_keep_class`), and a class set on the board since wins. One `class.set` transition on
    each, Mandately's own record of the word's effect; intake writes the class on the board after the records
    (core.intake `_write_class`). The control plane's: `class <c>` and `expedite` set the row's class flag, the class in
    force (its cp/intake.py:1840-1849, policy/lifecycle.yml:452), and its `board_class` wrote it on the board
    (cp/intake.py:776-793)."""
    for rid in dict.fromkeys(rows):
        row = ledger.get(rid)
        if row is None or not rid.startswith("board:") or policy.is_ask(row.data):
            continue
        md, key = dict(row.data.get("metadata") or {}), selection.CLASS_KEY
        prior = row.data.get("class_word") or {}
        shown = prior.get("board") if prior and prior.get("class") == md.get(key) else md.get(key)
        row.data["class_word"] = {"class": klass, "by": t.actor, "at": event.at.isoformat(), "event": event.id,
                                  "board": shown}
        row.data["metadata"] = {**md, key: klass}
        if row.data.get("admission"):
            row.data["admission"] = {**row.data["admission"], "class": klass}
        ledger.put(row)
        key = rid.removeprefix("board:")
        ledger.record(Transition(rid, event.at, row.state, REDACTOR.id, REDACTOR.type, from_state=row.state,
                                 event=f"{event.id}#class:{key}", verdict="record", rule=CLASS_SET,
                                 reason=f"{t.actor} set its class of work to {klass}"
                                        + (f", on {event.ref}." if key != event.ref else ".")))


def _keep_class(row: Row) -> None:
    """After a board event set the row's marks: the class a person's word set (`_take_class`) stays while the board
    still shows what it showed when the word was said. The bridge until the board's own write is read back
    (core.intake `_write_class`): events later in the word's pass carry the board's metadata as it was read, before
    the write, and in the watch week, or while the board refuses the write, nothing is written. Once written, the
    board shows the word's class (`board` moves to it), so a class set on the board since, or taken off it, wins."""
    kept, md, key = row.data.get("class_word"), row.data.get("metadata") or {}, selection.CLASS_KEY
    if kept and md.get(key) == kept.get("board") and md.get(key) != kept["class"]:
        row.data["metadata"] = {**md, key: kept["class"]}


def _more(event: Event, v: Verdict, policy: PolicySet) -> bool:
    """Does the comment `event`, read as a command (`v`), carry more than its word (core.commands `more`)?"""
    return v.rule.startswith("command.") and event.kind == "issue.comment" and \
        commands.more(getattr(commands.parse(str(event.data.get("text", "")), policy.words), "note", ""), policy)


def word_said(request: str | None, comment: str | None, policy: PolicySet,
              ledger: Ledger) -> tuple[str, str] | None:
    """The word Mandately read in a comment on issue `request` (`comment` is the comment's event id), and who said
    it, when the comment is only that word (core.commands `more`): a command a person gave, standing or refused
    (`command.<word>`), or a person's answer to an agent's ask that took one of its replies (`ask.answered`,
    `ask.hold`). None for a sentence (an answer in the person's own words, which is for the agent to read: core.asks
    `track`, `took` None), a word that carries more for the agent (findings under a `go` or a `changes:`, STK-5973: it
    stands, or answers the ask, all the same), an agent's word, or a comment the ledger does not hold."""
    if not request or not comment:
        return None
    rid = f"board:{request}"
    for t in history(rid, ledger):
        if t.event == comment and t.rule.startswith("command.") and _person(t, policy) and \
                not t.data.get(commands.MORE):
            return t.rule.split(".", 1)[1], t.actor
    for row in ledger.rows(kind="ask"):
        if rid in row.refs and row.data.get("reply") == comment and row.data.get("took", True) is not None and \
                not row.data.get(commands.MORE) and any(
                t.event == comment and t.rule in ("ask.answered", "ask.hold") for t in history(row.id, ledger)):
            return str(row.data.get("word")), str(row.data.get("by"))
    return None


def _woken_by_word(row: Row, policy: PolicySet, ledger: Ledger, actor: Actor, register: list | None) -> None:
    """Mark a run woken only by a person's word (`word_said`): its trigger is that comment and it was given that
    comment alone. Such a run has nothing to do, so run counts leave it out (core.metrics `counted_runs`). Not a run
    the word cues to work (`_cued`), which counts as work."""
    trigger, delivered = row.data.get("trigger_comment"), row.data.get("delivered")
    if row.data.get("trigger") != "comment" or not trigger or list(delivered or []) != [trigger]:
        return
    said = word_said(row.data.get("request"), trigger, policy, ledger)
    if said and not _cued(row, said[0], trigger, actor, policy, ledger, register):
        row.data["woken_by"], row.data["word"] = "word", said[0]


def _cued(row: Row, word: str, trigger: str, actor: Actor, policy: PolicySet, ledger: Ledger,
          register: list | None) -> bool:
    """Is the run `row` one its `word` cues to work, by the wake hook's own test (core.dispatch `cue`, cli/wake.py),
    as the request stood when the comment `trigger` said it: a `release` its planning role's agent plans. The run's
    agent is `actor`, the run event's; `register` the team's roles (the default pack's when not given). STK-5358: the
    Conductor's run on a `release` on STK-5294 filed its six items, and `word_runs` read it as a run the hook failed to
    end. The control plane had no such finding: its appetite count left out every run a person's bare command woke
    (tools/release_guard.py:218-235 `woken_by_a_persons_command`), with no case for a cue, which is new here."""
    from mandately.core import control, dispatch, roles     # both read this module
    key = str(row.data.get("request") or "")
    when = next((t.at for t in history(f"board:{key}", ledger) if t.event == trigger), row.opened)
    agent = actor if actor.type == "agent" else \
        Actor(str(row.data.get("agent") or ""), policy.person(str(row.data.get("agent") or "")), "agent")
    register = roles.pack() if register is None else register
    return dispatch.cue(word, key, agent, policy, ledger, register, control.at_issue(ledger), when) is not None


def _terminal(kind: str, state: str, event: Event, policy: PolicySet) -> bool:
    if kind == "land":
        return bool(policy.change_states.get(state, {}).get("terminal"))
    if kind == "run":                           # without a `run:` block, a finished or refused run is over
        return policy.run_terminal(state) if policy.run_states else event.kind in ("run.finished", "run.refused")
    if kind == "step":
        return bool(policy.step_states.get(state, {}).get("terminal")) if policy.step_states else \
            event.kind == "step.closed"
    return policy.terminal(state)


def apply(event: Event, policy: PolicySet, ledger: Ledger, register: list | None = None) -> Transition | None:
    """Record one event: redact it, upsert its row, decide, append the transition, then one `evidence.redacted`
    transition per credential removed (its kind and field in `data`, never the value: core.passes counts them), then
    one for each change of a board unit's kind of work or playbook (`kinds.retyped`, `playbooks.changed`), then a
    word's copy on each row it was said for. Re-applying the same event changes nothing and returns None. `register`:
    the team's roles, by which a run a word cues to work is not marked as woken by it (`_woken_by_word`)."""
    event, found = redact.event(event)          # first: nothing unredacted reaches a row or a transition
    rid = _row_id(event)
    row = ledger.get(rid)
    if row is not None and event.id and any(t.event == event.id for t in history(rid, ledger)):
        return None                             # read again (an overlap, a re-run baseline): already recorded
    kind, state = _next_state(event, policy, row)
    stale = _stale_review(event, row)
    dismissal = event.kind == "pr.review" and event.data.get("state") == "dismissed"
    if stale or dismissal:
        state = row.state if row else state
    v = decide(event, policy, ledger)
    if dismissal:
        v = Verdict("record", "review.dismissed", "A review was dismissed: approvals before it no longer count.")
    if stale:
        v = Verdict("record", "review.stale", f"The approval was for {str(event.data['commit_id'])[:7]}; the change "
                    f"is now at {str(row.data['head_sha'])[:7]}.")
    agrees = _agrees(event, v, policy, ledger)
    t = Transition(row_id=rid, at=event.at, to_state=state, from_state=row.state if row else None,
                   actor=policy.person(event.actor.id), actor_type=event.actor.type, event=event.id, verdict=v.verdict,
                   rule=v.rule, reason=v.reason, agrees=agrees,
                   data={**given_in(event), **({commands.MORE: True} if _more(event, v, policy) else {})})
    created, latest, moved = row is None, True, None
    if row is None:
        src = _source_opened(event)
        row = Row(id=rid, kind=kind, state=state, opened=min(event.at, src) if src else event.at, updated=event.at,
                  impact=_impact(event, policy, ledger),
                  refs=_refs(event),
                  data={k: event.data[k] for k in {"ship": DEPLOY_DATA, "run": RUN_DATA, "step": STEP_DATA}.get(
                        kind, ROW_DATA)
                        if k in event.data})
        if kind == "land":
            _learn(event, row.data)
    else:
        if row.kind == "land" and row.data.get("merged_sha") and row.closed is not None \
                and "merged_at" not in row.data:    # one merged before `merged_at` was kept: its merge, before a revert
            row.data["merged_at"] = row.closed.isoformat()     # reopens and moves it (core.shipper `_merged_at`)
        latest = event.at >= row.updated        # an older event read late is recorded, never moves the row back
        if latest:
            reopened = row.closed is not None and not _terminal(kind, state, event, policy) and state != row.state
            row.state = state
            if reopened:                        # back to work: no longer closed, and counted (core.shift)
                row.closed, row.outcome = None, None
                row.data["reopened"] = int(row.data.get("reopened") or 0) + 1
        row.updated = max(row.updated, event.at)
        src = _source_opened(event)
        if src and src < row.opened:            # Row.opened is when the unit was filed, not when we first saw it
            row.opened = src
        for k in ("author", "author_type"):     # a change first seen at its merge still learns who made it
            if k in event.data and k not in row.data:
                row.data[k] = event.data[k]
        if row.kind == "land":
            _learn(event, row.data)
            issue = _issue(event)               # a change first seen by its head learns its issue later (core.shipper)
            if issue and f"board:{issue}" not in row.refs:
                row.refs.append(f"board:{issue}")
        if event.source == "board":             # a board unit's marks are its latest: a label added later counts
            for k in BOARD_MARKS:
                if k in event.data:
                    row.data[k] = event.data[k]
            _keep_class(row)                    # a class a person said holds until the board marks another
            if _marked(event, policy):
                row.impact = _impact(event, policy, ledger)
    if event.kind == "issue.status" and latest:    # cancelled as a duplicate: the issue it duplicates (core.checks)
        if event.data.get("duplicate_of"):
            row.data["duplicate_of"] = str(event.data["duplicate_of"]).upper()
        else:
            row.data.pop("duplicate_of", None)
    if kind == "run" and (created or event.kind == "run.started") and "agent_version" not in row.data:
        # which definition the run used: the version pushed last before it started (core.agents)
        version = agents.version_at(row.data.get("agent") or event.data.get("agent"), event.at, ledger)
        if version:
            row.data["agent_version"] = version
        held = skills.versions_at(row.data.get("agent") or event.data.get("agent"), event.at, ledger)
        if held:                                # and which version of each of the team's skills it had (core.skills)
            row.data["skill_versions"] = held
    if kind == "run" and policy.routing is not None and "seat" not in row.data:
        # the seat its runs use, by the agent's name (core.routing): a name only, never a token or a key
        agent = str(row.data.get("agent") or event.data.get("agent") or "")
        seat = policy.routing.seat_of(event.actor.name if event.actor.type == "agent" else "", policy.person(agent))
        if seat and policy.routing.lend:        # a lend that stood when it started: the lender's seat (core.seats)
            seat = seats.at(seat, ledger, row.opened)
        if seat:
            row.data["seat"] = seat
    if kind == "run" and "woken_by" not in row.data:
        for k in ("trigger", "trigger_comment", "delivered"):    # a row opened before the board said what woke it
            if k in event.data and row.data.get(k) is None:
                row.data[k] = event.data[k]
        _woken_by_word(row, policy, ledger, event.actor, register)
    if kind == "run" and event.kind == "run.finished":
        row.data.update({k: event.data[k] for k in RUN_FINISH if k in event.data})
        row.cost = policy.cost_of(list(event.data.get("usage") or []))
    retyped = _take_work(event, row, policy, created, latest) \
        if event.source == "board" and row.kind in ("request", "build") else []
    if event.source == "board" and kind == "request":
        _take_consent(event, row, policy, ledger)
        if t.rule.startswith((f"{review.RULE}.", f"{review.ROUNDS}@")):
            moved = _take_review(event, t, row, policy, ledger)
        elif t.rule.startswith(f"{steward.RULE}."):
            steward.take(event, t, row)
    if kind == "step" and event.kind == steps.PERSON and event.data.get("person") and latest:
        row.data["person"] = event.data["person"]   # handed on: its person's Inbox shows it now (STK-5344)
    if kind == "step" and event.kind == "step.closed" and "result" in event.data and row.closed is None:
        row.data["result"] = event.data["result"]   # what closed it: core.closing's done on the board after a `failed`
        #                                             reads back as `ok`, and turned STK-4916's into ok (2026-12-04)
    if (kind == "ship" or _terminal(kind, state, event, policy)) and row.state == state:
        row.closed = row.closed or event.at
        row.outcome = row.outcome or state
    ledger.put(row)
    if not ledger.record(t):
        return None
    if moved is not None:                       # a review's pass moved its work on (`_passed_on`)
        ledger.record(moved)
    klass = class_said(event, t, policy)
    if klass is not None:                       # `class <name>`, or a team word that sets one (`expedite`)
        _take_class(event, t, klass, [rid, *_for(event, t, row, policy, ledger)], policy, ledger)
    if t.rule == "command.appetite" and t.verdict == "proceed":     # the runs it gives, read by its event id
        cmd = commands.parse(str(event.data.get("text", "")), policy.words)
        ledger.set_mark(f"{APPETITE_MARK}{event.id}", str(cmd.n) if cmd and cmd.n else None)
    _refused_for(event, t, row, policy, ledger)     # before `_forward`: work the release names whose block lacks lines
    _take_widen(event, t, policy, ledger)           # `widen`: the consent ask's lines join the work's consent
    for i, f in enumerate(found, 1):            # the leak record: a bot's, so never a person's touch or agent work
        ledger.record(Transition(
            row_id=rid, at=event.at, to_state=row.state, from_state=row.state, actor=REDACTOR.id,
            actor_type=REDACTOR.type, event=f"{event.id}#redacted" + (f":{i}" if len(found) > 1 else ""),
            verdict="record", rule="evidence.redacted", data={"kind": f.kind, "field": f.where},   # never the value
            reason=f"A credential ({f.kind}) in {f.where} was removed before it was recorded. Rotate it."))
    for mark, was, now in retyped:              # the board says no one: Mandately's record, never a guess at who
        _, _, rule, suffix = next(m for m in WORK_MARKS if m[0] == mark)
        ledger.record(Transition(
            row_id=rid, at=event.at, to_state=row.state, from_state=row.state, actor=REDACTOR.id,
            actor_type=REDACTOR.type, event=f"{event.id}#{suffix}", verdict="record", rule=rule,
            reason=f"{_work_change(mark, was, now)} The board did not record who changed it."))
    _forward(event, t, _for(event, t, row, policy, ledger), ledger)
    _take_bounds(event, rid, policy, ledger)
    answer = steps.on_ask(event, row, policy, ledger)     # a step's reply said on its ask issue answers the step
    if answer is not None:
        apply(answer, policy, ledger)
    return t


def _take_bounds(event: Event, rid: str, policy: PolicySet, ledger: Ledger) -> Transition | None:
    """A bounds reply (core.consent `bounds_reply`: `scope +<repo>:<path>`, `keys +<NAME>`) from a person who may
    release, on an issue the merge check's consent ask waits on or on that ask's own issue, said after the ask: its
    lines join the consent of the request at the top of the issue's lineage (`Row.consent["replies"]`, kept apart from
    the blocks so it never binds a kind the request leaves unbound), which that row and each row below it read
    (`consent_of_row`). Recorded there as `consent.widened`, with who said it, when, and the lines. Ported from the control plane's bounds reply (cp/intake.py:1875-1915). A reply from anyone
    else, an edited one, or one with no consent ask open changes nothing; None then."""
    if event.source != "board" or event.kind != "issue.comment" or event.data.get("edited") or \
            event.actor.type != "person":
        return None
    block = consent.bounds_reply(str(event.data.get("text") or ""))
    who = policy.person(event.actor.id)
    row = ledger.get(rid)
    if block is None or row is None or policy.is_agent(who) or not policy.has_role(who, "release"):
        return None
    work = f"board:{row.data['parent']}" if policy.is_ask(row.data) and row.data.get("parent") else rid
    if not any(a.closed is None and a.refs[:1] == [work] and a.data.get("rule") == CONSENT_ASK
               and datetime.fromisoformat(str(a.data.get("waiting_since") or a.opened.isoformat())) <= event.at
               for a in ledger.rows(kind="ask")):
        return None
    return _widened(work, who, event.at, event.id, block, "in reply to the merge check's ask", ledger)


def consent_of_row(row: Row, ledger: Ledger) -> consent.Consent:
    """A row's consent as the merge check reads it: its own blocks (core.consent `of_row`), and the widenings (a
    `widen`, a bounds reply) recorded on it and on the rows above it (`_widened`), each for a kind the row's own blocks
    bind, so a widening never narrows: a row with no `scope:` line stays unbound."""
    own = consent.of_row(row.consent)
    for rid in lineage(row.id, row.data.get("parent"), ledger):
        up = row if rid == row.id else ledger.get(rid)
        for c in (up.consent.get("replies") or []) if up else []:
            got = consent.parse(c.get("text"))
            own = own | consent.Consent(got.scope if own.scope is not None else None,
                                        got.keys if own.keys is not None else None)
    return own
