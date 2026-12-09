# SPDX-License-Identifier: BUSL-1.1
"""Release by delegation (STK-3000): work of a class that starts alone (the operating team's D and E) starts after one Reviewer
check instead, as the control plane runs it (release_guard `auto_release` and `settle_proposals`,
policy/delegation.json). On with selection.yml `params.delegated_release: true` (core.selection `delegates`); without
the file or the switch nothing here runs, and a class that starts alone starts alone.

With the switch on, intake routes such work `review` (core.intake): it starts once the Reviewer agrees to its release,
or on a person's `release`. Each pass with the board's writes on, after intake and before dispatch, the watch:

1. reads the `auto_pass` rows: `no_config` (no `params.auto_release`), `autorelease_off` (`params.autorelease` is
   `off`), `proposal_waits`, `mode_run` (false while the control issue's `hold` stands, core.control) and `window_open`
   (`params.windows`). `idle` does nothing; `settle` settles; `propose` settles, then proposes.
2. settles the proposal that waits, by the Reviewer's first answer after it, as the watch recorded it (core.selection
   `_review`: within `review_timeout_min`, in a comment not edited since, the reading the comparison uses). `agree`
   releases the request: `selection.released`, by the Reviewer, with its impact class and the class the `class` rows
   give it, and one comment on the issue that mentions nobody. An objection, an answer past the timeout, or no answer
   within it asks the people who hold `release` once (core.asks), recorded as `selection.release_ask`, so the rows
   never propose it again; whether that ask reaches the person's board Inbox or waits on the stack's Inbox alone is
   lifecycle.yml `asks.reach`'s (core.asks `reach`: its work was `proposed`). A proposal whose request closed, or that
   a person released or held since, is settled already: the person decided.
3. proposes one request, while none waits: an open request routed `review`, waiting on nothing and not on hold, that
   the `auto_candidate` rows (`auto_rule` beneath them) make a candidate, read by core.selection `auto_candidate`, the
   evaluator the comparison of a control plane's proposal calls too. The first in the `order.auto_release` order
   (its project's last proposal longest ago, then the oldest), then in the `order.auto_candidates` order among those
   it puts level (the oldest). The Reviewer is asked on the issue through the board's `wake`, in the control plane's
   proposal shape, and the proposal is recorded once it was asked
   (`selection.auto_candidate.proposed`, under core.selection PROPOSED, so `_review` finds it). A board that could not
   ask is tried again on the next pass.

Consent decides too (STK-3326, the owner 2026-11-14: consent is set at filing and agreed by the release). A request
whose filing lacks a part, its consent lines among them (core.engine `filing_gaps`, core.intake `filing`, STK-3605), or
whose first phase's own rows say it waits (playbooks.yml `exit_check`, core.engine `exit_waits`), is
never proposed: its fix comes first (core.intake wakes classes.yml `consent_fix`, or tells whoever filed it), as a
person's release of it would be refused. One whose block
holds what only a person agrees to (policy `for_person`: a line classes.yml `consent_delegated` does not name, or a
scope entry on a sensitive.yml `go_paths` path) is never proposed either: it gets ONE release ask at once
(`consent_asks`), which lists those lines alone and says the rest is in the block, and the person's `release` agrees to
the whole block (core.engine takes it at the release). Work with only ordinary lines is proposed as before, and nobody
is asked about its consent.

A request the rows never make a candidate (an item, not filed ready, a person assigned, one a release ask went out for)
waits for a person's `release`, as on the control plane, and is listed in the inbox of each person who holds it
(core.intake `waiting_release`, the `inbox` tool) until a proposal of Mandately's or an open release ask carries it. Each proposal, release and ask is
recorded once; a pass in which nothing changed records nothing.

The Reviewer here is the agent of a role people.yml `release_by` names (policy `release_reviewers`, core.review
`by_release_reviewer`); without it, of any role that may review, whatever `review_by` names for a change's review. Only
its `reviewed: agree` releases, and the proposal wakes the first of them on the board in the policy's order (`reviewer`),
never the board's. The operating team's rules give a change's review to its Conductor (STK-3030) and this check to its
Reviewer alone, as its control plane does (release_guard `REVIEWER`, `review_of`; STK-3345).

The same proposal path puts a plan's paid step to the Reviewer (STK-3343, the control plane's release_guard `spends`
and README "Money pots"): `spends`, in each pass with every board write on and before dispatch, settles each step that
waits, then, while the control issue holds nothing and the mode is `run`, checks the oldest step a plan named on each
request where none waits (one waits per issue) against its pot (core.spend `pot_check`). Over a cap, or with no pot for
its kind, it records `spend.over_pot` and asks the owner once (core.asks, needs `owner`: `go` approves it, `hold`
declines it and holds the request). Inside, the Reviewer is woken on the request as for a release, with the step's
proposal (`spend_text`), and it records `spend.proposal`; the Reviewer's first answer is read as a release proposal's
(core.selection `_review`, rules `spend.reviewed.*`). `agree`, with the pot checked again, records `spend.approved`,
the burn, by the Reviewer, and one note on the request that mentions nobody; an objection, a late answer, no answer
within `review_timeout_min`, or a pot past its cap by then records `spend.declined` and asks the owner. The owner's
`go` records `spend.approved` by them. core.dispatch gives no item of that plan before (core.spend `holds`).

The agents' tools read the same release from the board (STK-3219): their runs reach the board and never this ledger, so
a replay of the board (core.brief `replay`) records the proposal from the comment the watch posted for it (`replayed`),
and the Reviewer's answer is read there as here. A comment in the proposal's shape from anyone but the account the watch
posts as proposes nothing.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from mandately.adapters.base import offers
from mandately.core import asks, consent, engine, review, selection, spend
from mandately.core.events import Actor, Event
from mandately.core.ledger import Ledger, Row, Transition, base_of
from mandately.core.policy import PolicySet, agent_entry

BOT = Actor("mandately", "Mandately", "bot")
R = selection.RULE
ANSWERS = (f"{R}.reviewed.agree", f"{R}.reviewed.object", f"{R}.reviewed.late")   # the first of these answers it
SETTLED = (selection.RELEASED, selection.ASKED)
MENTION = re.compile(r"\[@[^\]]+\]\(mention://agent/[^)\s]+\)")     # the line a board's `wake` may put first


@dataclass
class Result:
    proposed: list[str] = field(default_factory=list)   # requests put to the Reviewer this pass
    released: list[str] = field(default_factory=list)   # requests the Reviewer's agree released
    asked: list[str] = field(default_factory=list)      # requests whose release went to a person
    failed: list[str] = field(default_factory=list)     # "<issue>: <why>": a write the board did not take
    approved: list[str] = field(default_factory=list)   # paid steps approved this pass, by their row's id


@dataclass(frozen=True)
class Proposal:
    row: Row
    at: datetime            # when it was proposed
    event: str              # its transition's event id
    rule: str               # `impact D`, `size S`


def timeout(params: dict) -> timedelta:
    """How long a proposal waits for the Reviewer: `review_timeout_min`, 60 by default (core.selection `_review`)."""
    return timedelta(minutes=int(params.get("review_timeout_min") or 60))


def waiting(ledger: Ledger) -> list[Proposal]:
    """Mandately's own proposals not settled yet: no release or release ask recorded since, the request open, and no
    person's `release` or `hold` on it since."""
    out = []
    for row in ledger.rows(kind="request", open_only=True):
        if row.closed is not None:
            continue
        hist = engine.history(row.id, ledger)
        p = max((t for t in hist if t.rule == selection.PROPOSED_HERE), key=lambda t: t.at, default=None)
        if p is None or any(t.at >= p.at and (t.rule in SETTLED or t.rule in ("command.release", "command.hold")
                                              and t.verdict == "proceed") for t in hist):
            continue
        out.append(Proposal(row, p.at, p.event, str((row.data.get("proposal") or {}).get("rule") or "")))
    return out


def _answer(p: Proposal, ledger: Ledger) -> Transition | None:
    """The Reviewer's first answer to the proposal, as the watch recorded it."""
    return min((t for t in engine.history(p.row.id, ledger) if t.at >= p.at and t.rule in ANSWERS),
               key=lambda t: t.at, default=None)


def proposes(policy: PolicySet) -> bool:
    """Do the `auto_pass` rows let a pass propose at all, while no proposal waits, the control issue holds nothing and
    the window is open? False without the switch, or with `params.auto_release` unset or `params.autorelease: off`:
    then no candidate is ever proposed, and a person releases it (core.intake `waiting_release`)."""
    if not selection.delegates(policy):
        return False
    sel = policy.selection
    params = sel.get("params") or {}
    given = {"no_config": not params.get("auto_release"), "autorelease_off": params.get("autorelease") == "off",
             "proposal_waits": False, "mode_run": True, "window_open": True}
    return selection.decide(sel["auto_pass"], selection.Facts({}, given))[0] == "propose"


def run(board, policy: PolicySet, ledger: Ledger, now: datetime, held: bool, post) -> Result:
    """One pass (module docstring). `held`: the control issue's `hold` stands; `post(ref, text, who)`: the watch's ask
    poster. Nothing without the switch, or on a board that does not write."""
    res = Result()
    if not selection.delegates(policy) or board is None:
        return res
    sel = policy.selection
    params = sel.get("params") or {}

    def pass_verdict(waits: bool | None = None):
        given = {"no_config": not params.get("auto_release"), "autorelease_off": params.get("autorelease") == "off",
                 "proposal_waits": bool(waiting(ledger)) if waits is None else waits, "mode_run": not held,
                 "window_open": selection.in_window(now, params)}
        return selection.decide(sel["auto_pass"], selection.Facts({}, given))[0]
    if pass_verdict() == "idle":
        return res
    for p in waiting(ledger):
        _settle(p, board, policy, ledger, now, post, res)
    if pass_verdict(waits=False) == "propose":      # where a proposal could go now, a waiting one aside: not on hold
        consent_asks(policy, ledger, now, post, res)
    if pass_verdict() == "propose":
        _propose(board, policy, ledger, now, res)
    return res


# --- consent only a person agrees to (STK-3326) ----------------------------------------------------------------------
EXIT = "exit_check"          # in `held_back`'s gaps: the rows of the phase a release ends say it waits (STK-3605)


def held_back(row: Row, policy: PolicySet, ledger: Ledger) -> tuple[list[str], list[str]]:
    """(the parts its filing lacks, core.engine `filing_gaps`: its consent lines among them, else EXIT while the rows of
    the phase its release ends say it waits, core.engine `exit_waits`; the lines of its consent only a person agrees
    to, policy `for_person`) of the request on `row`: what keeps a release by delegation from it."""
    key = row.id.removeprefix("board:")
    bound = engine.consent_of(key, policy, ledger) or consent.Consent()
    gaps = engine.filing_gaps(row.id, policy, ledger)
    if not gaps and engine.exit_waits(row.id, "release", policy, ledger) is not None:
        gaps = [EXIT]
    return gaps, policy.for_person(bound)


def consent_ask(key: str, lines: list[str], bound: consent.Consent, policy: PolicySet) -> asks.Ask:
    """The one release ask for a request whose consent holds what only a person agrees to: those lines, each on its own
    line (a path that always needs the owner's go said so), and one line saying the rest is in the issue's block,
    never printed (the owner, 2026-11-14: "the release ask shows only what needs a person")."""
    who = [h for h in asks.holders(policy, "release") if not policy.is_agent(h)]
    shown = [f"- {ln}" + (_held_note(ln.removeprefix("scope: "), policy) if ln.startswith("scope: ") else "")
             for ln in lines]
    paths = len([e for e in bound.scope or () if f"scope: {e[0]}:{e[1]}" not in lines])
    rest = [f"{paths} path{'s' if paths != 1 else ''}"] if paths else []
    rest += ["its keys"] if bound.keys is not None and not any(ln.startswith("keys: ") for ln in lines) else []
    tail = (f"The rest ({' and '.join(rest)}) is what a release by delegation may agree to, and is in its `## Consent` "
            "block. " if rest else "")
    return asks.Ask(ref=key, needs="release", who=who,
                    what=f"{key} is ready to start, and its consent holds what only a person agrees to, so it is not "
                         "released by delegation.",
                    why="Your `release` agrees to:\n" + "\n".join(shown) + f"\n{tail}It agrees to the whole block as "
                        f"it stands in {key}'s description, and the block is recorded with it. (classes.yml "
                        "`consent_delegated`)",
                    options=[("release", f"{key} starts, bound by its block"),
                             ("hold", "it stays unreleased, and it is not proposed again")],
                    recommended="release", if_no_answer="it stays unreleased, and nothing of it starts.")


def _held_note(entry: str, policy: PolicySet) -> str:
    """What the owner's `release` does for a scope entry on a held path: it gives the owner's go on a path it names
    exactly, where classes.yml `consent_stands_for_owner_go` is on and sensitive.yml `never_consent` does not name it
    (core.engine `owners_consent`); otherwise the go is asked at the merge as well."""
    repo, _, path = entry.partition(":")
    exact = not engine.WILD.search(path) and not path.endswith("/")
    if policy.consent_stands_for_owner_go and exact and not policy.never_consented(path, repo):
        return " (it needs the owner's go, which the owner's `release` gives)"
    return " (it needs the owner's go at the merge as well)"


def consent_asks(policy: PolicySet, ledger: Ledger, now: datetime, post, res: Result) -> None:
    """ONE release ask, at once, for each request the rows would put to the Reviewer whose block holds what only a
    person agrees to (`held_back`): a path in sensitive.yml `go_paths`, a spend, an action, any line classes.yml
    `consent_delegated` does not name. A person's `release` agrees to the whole block. Recorded as the release ask the
    rows read (`release_asked`), so it is asked once and never proposed. Designed here: the control plane's auto-release
    went ahead and recorded only the block's `scope` and `keys` (tools/preapproval.py:776 `auto_lines`), so a held path
    or a spend was asked again after the work was built (STK-3381, STK-3477; the owner, 2026-11-14)."""
    for row, _, _ in candidates(policy, ledger, now, person=True):
        key = row.id.removeprefix("board:")
        if any(t.rule == selection.ASKED for t in engine.history(row.id, ledger)):
            continue
        lines = held_back(row, policy, ledger)[1]
        ask = consent_ask(key, lines, engine.consent_of(key, policy, ledger) or consent.Consent(), policy)
        raised = Event("board", "delegation.consent", now, key, asks.ASKER, id=f"{row.id}#consent_ask")
        made, unposted = asks.post(ask, raised, selection.ASKED, now, post, ledger)
        if made is None:
            return                              # the board does not write: the next pass asks
        ledger.record(Transition(row.id, now, row.state, BOT.id, BOT.type, from_state=row.state, event=raised.id,
                                 verdict="record", rule=selection.ASKED,
                                 reason="Asked for a `release`: its consent holds what only a person agrees to: "
                                        + "; ".join(lines) + "."))
        res.asked.append(key)
        if unposted:
            res.failed.append(f"{key}: the consent's release ask: {unposted}")


# --- the expedite ask ----------------------------------------------------------------------------------------------
def expedite(board, policy: PolicySet, ledger: Ledger, now: datetime, post) -> Result:
    """One ask for a `release`, at once, for each open request selection.yml's `expedite_ask` rows say to ask about
    (STK-3042 B45), so work filed as expedite reaches a person who may release it, instead of waiting for someone to
    look. The rows decide, read live as the admission's are: a fact the core cannot read asks nothing. Its record on
    the request (`release_asked`, rule ASKED) keeps it to one. Nothing without the rows, or on a board that does not
    write."""
    res = Result()
    sel = getattr(policy, "selection", None) or {}
    rows = sel.get("expedite_ask")
    if not rows or board is None:
        return res
    params = sel.get("params") or {}
    for row in ledger.rows(kind="request", open_only=True):
        if row.closed is not None:
            continue
        key = row.id.removeprefix("board:")
        route = row.data.get("route") or {}
        own = {"first_line_class": route.get("klass")} if route.get("read") == "first line" else {}
        got, decided, _ = selection.decide(rows, selection.Facts(selection.issue_facts(key, now, policy, ledger,
                                                                                       params, own)))
        if got is selection.NOT_COMPARED or got != "ask":
            continue
        if engine.exit_waits(row.id, "release", policy, ledger) is not None:
            continue                            # the phase its release ends waits on what it produces (STK-3605)
        why = str((decided or {}).get("why") or "selection.yml expedite_ask")
        title = str(row.data.get("title") or "").strip()
        who = [h for h in asks.holders(policy, "release") if not policy.is_agent(h)]
        ask = asks.Ask(ref=key, needs="release", who=who,
                       what=f"{key} is filed with a recommended class of expedite" + (f": {title}." if title else "."),
                       why=f"Only a person who may release it starts it, and work filed as expedite is asked about at "
                           f"once. ({why})",
                       options=[("release", f"{key} starts now"),
                                ("hold", "it stays unreleased until someone says otherwise")],
                       recommended="release", if_no_answer="it waits unreleased until a person answers.",
                       urgent=True)             # the fact `expedite` (lifecycle.yml asks.reach, core.asks `facts`)
        raised = Event("board", "selection.expedite", now, key, asks.ASKER, id=f"{row.id}#expedite_ask")
        made, unposted = asks.post(ask, raised, selection.ASKED, now, post, ledger)
        if made is None:
            return res                          # the board does not write: the next pass asks
        ledger.record(Transition(row.id, now, row.state, BOT.id, BOT.type, from_state=row.state, event=raised.id,
                                 verdict="record", rule=selection.ASKED,
                                 reason=f"Asked for a `release` at once: it is filed as expedite ({why})."))
        res.asked.append(key)
        if unposted:
            res.failed.append(f"{key}: the expedite ask: {unposted}")    # on the ledger: the watch posts it later
    return res


# --- settling -------------------------------------------------------------------------------------------------------
def _settle(p: Proposal, board, policy: PolicySet, ledger: Ledger, now: datetime, post, res: Result) -> None:
    params = policy.selection.get("params") or {}
    ans = _answer(p, ledger)
    if ans is not None and ans.rule == ANSWERS[0]:
        _release(p, ans, board, policy, ledger, now, res)
    elif ans is not None or now - p.at > timeout(params):
        minutes = int(timeout(params).total_seconds() // 60)
        why = ("the Reviewer objected; its reason is in its comment" if ans is not None and ans.rule == ANSWERS[1]
               else f"the Reviewer answered after the {minutes} min a proposal waits" if ans is not None
               else f"the Reviewer gave no answer within {minutes} min")
        _ask(p, why, policy, ledger, now, post, res)


def _release(p: Proposal, ans: Transition, board, policy: PolicySet, ledger: Ledger, now: datetime,
             res: Result) -> None:
    """Release the request on the Reviewer's agree: recorded as the Reviewer's, with its classes, then said on the
    issue, mentioning nobody, with the consent it bound (core.intake `bound_text`), so a replay of the board keeps its
    description's block past a later edit (core.brief `dated`). Before, the note named no consent, and STK-4351's brief
    dropped its block after an edit; the control plane's auto-release posted the bound block (cp/intake.py:944-974)."""
    from mandately.core import intake           # it reads this module
    sel, row = policy.selection, p.row
    key = row.id.removeprefix("board:")
    klass = selection.class_of(sel, selection.issue_facts(key, now, policy, ledger, sel.get("params") or {}))[0]
    klass = klass if klass in selection.CLASSES else "not known"
    row.data["delegated"] = {"by": ans.actor, "at": now.isoformat(), "rule": p.rule, "impact": row.impact,
                             "class": klass}
    ledger.put(row)
    ledger.record(Transition(row.id, now, row.state, ans.actor, ans.actor_type, from_state=row.state,
                             event=f"{p.event}#released", verdict="record", rule=selection.RELEASED,
                             reason=f"Released by delegation: the Reviewer agreed to the proposal (rule `{p.rule}`). "
                                    f"Impact class {row.impact}, admitted as {klass}."))
    res.released.append(key)
    try:
        board.comment(key, f"Released by delegation: the Reviewer agreed to the proposal (rule `{p.rule}`). It is "
                           f"admitted as {klass} work. `hold` stops it.\n{intake.bound_text(row.consent)}")
    except NotImplementedError:
        return
    except Exception as err:  # noqa: BLE001 - the release stands on the ledger; the note is a courtesy
        res.failed.append(f"{key}: the release note: {err}")


def _ask(p: Proposal, why: str, policy: PolicySet, ledger: Ledger, now: datetime, post, res: Result) -> None:
    """Ask the people who hold `release` once, through core.asks, and record it on the request (`release_asked`)."""
    row = p.row
    key = row.id.removeprefix("board:")
    who = [h for h in asks.holders(policy, "release") if not policy.is_agent(h)]
    ask = asks.Ask(ref=key, needs="release", who=who,
                   what=f"{key} was proposed for release by delegation (rule `{p.rule}`), and {why}.",
                   why=f"A delegated release needs the Reviewer's agree. Without it, the release is a person's "
                       f"({selection.ASKED}).",
                   options=[("release", f"{key} starts as filed"),
                            ("hold", "it stays unreleased, and it is not proposed again")],
                   recommended="hold", if_no_answer="it stays unreleased, and it is not proposed again.")
    raised = Event("board", "delegation.ask", now, key, asks.ASKER, id=f"{p.event}#release_ask")
    proposed = next((t for t in ledger.transitions(row.id) if t.event == p.event), None)
    made, unposted = asks.post(ask, raised, selection.ASKED, now, post, ledger,
                               {"base": base_of(proposed) if proposed is not None else p.event})
    if made is None:
        return                                  # the board does not write: the next pass asks
    ledger.record(Transition(row.id, now, row.state, BOT.id, BOT.type, from_state=row.state, event=raised.id,
                             verdict="record", rule=selection.ASKED,
                             reason=f"Asked for a `release`: {why}."))
    res.asked.append(key)
    if unposted:
        res.failed.append(f"{key}: the release ask: {unposted}")    # on the ledger: the watch posts it later


# --- proposing ------------------------------------------------------------------------------------------------------
def candidates(policy: PolicySet, ledger: Ledger, now: datetime, person: bool = False) -> list[tuple[Row, str, str]]:
    """(row, rule, the deciding row's why) of each open request the rows let be proposed now, in the
    `order.auto_release` order, then the `order.auto_candidates` order, whose filing lacks no part (`held_back`; a
    person's release of it would be refused, so its fix comes first, core.intake `filing`) and holds nothing only a
    person agrees to; with `person`, those whose block holds such a line instead, which get one release ask
    (`consent_asks`). Work that waits (core.waits) is never proposed."""
    from mandately.core import waits         # it reads core.checks, which reads this module through core.intake
    sel = policy.selection
    out = []
    for row in ledger.rows(kind="request", open_only=True):
        route = row.data.get("route") or {}
        lineage = engine.lineage(row.id, row.data.get("parent"), ledger)
        if row.closed is not None or route.get("start") != "review" or route.get("kind") != "request" \
                or waits.held(row, policy, ledger, now.date().isoformat()) or engine.held(lineage, ledger, policy):
            continue
        key = row.id.removeprefix("board:")
        own = {"first_line_class": route.get("klass")} if route.get("read") == "first line" else {}
        got, decided, _, rule, _ = selection.auto_candidate(sel, key, now, policy, ledger, own)
        if got is selection.NOT_COMPARED or got != "candidate" or rule not in ("impact", "size"):
            continue
        gaps, lines = held_back(row, policy, ledger)
        if gaps or bool(lines) != person:
            continue
        md = row.data.get("metadata") or {}
        value = str(md.get("impact") or route.get("klass") or "") if rule == "impact" else \
            selection.rule_value(sel, rule, row.data)
        out.append((row, f"{rule} {value.upper()}", decided["why"]))
    last: dict = {}
    for r in ledger.rows(kind="request"):
        for t in engine.history(r.id, ledger):
            if t.rule == selection.PROPOSED_HERE:
                p = r.data.get("project")
                last[p] = max(last.get(p, t.at), t.at)
    keys = {"project_released_longest_ago": lambda row: (row.data.get("project") in last,
                                                         last.get(row.data.get("project"), row.opened)),
            "oldest": lambda row: row.opened}
    # `order.auto_release` first, then `order.auto_candidates` among those it puts level, as the control plane sorts
    # the candidates by the one (release_guard.py:1148 `auto_candidates`) and takes the first by the other (:1373)
    order = sel.get("order") or {}
    by = (*(order.get("auto_release") or ()), *(order.get("auto_candidates") or ()))
    return sorted(out, key=lambda c: tuple(keys[k](c[0]) for k in by) + (c[0].id,))


def proposal_text(key: str, rule: str, row: Row, policy: PolicySet) -> str:
    """The proposal the Reviewer answers, in the control plane's shape (release_guard proposal_text)."""
    params = policy.selection.get("params") or {}
    minutes = int(timeout(params).total_seconds() // 60)
    k = policy.classes.get(row.impact or policy.default_class)
    name = f": {k.name}" if k is not None and k.name and k.name != k.key else ""
    size = selection.rule_value(policy.selection, "size", row.data)    # what the `size` rule reads
    return (f"PROPOSAL (auto-release): {key} by rule `{rule}` (filed size {size or '-'}, impact "
            f"{row.impact or '-'}{name}).\n"
            "Check once, against the issue's description. Unsure counts as one class higher. Object to anything a "
            "person must decide: a prod write, a credential or grant, an outbound post or email, deleting data, spend, "
            "or the owner's acceptance.\n"
            "Reply with the first line `reviewed: agree` or `reviewed: object: <reason>`, on this issue. "
            f"No answer in {minutes} min: nothing is released, and a person who may release it is asked.")


def reviewer(people: list[Actor], policy: PolicySet) -> str | None:
    """The board id a proposal wakes: the first of policy `release_reviewers` that is on the board, in the policy's
    order (people.yml `release_by`, the roles that do the fewest other things first), never the board's. None when
    none of them is there."""
    for name in policy.release_reviewers:
        entry = agent_entry(name, policy.agents, policy.aliases)
        found = next((a.id for a in people if review.by_release_reviewer(a, policy) and policy.person(a.id) == entry),
                     None)
        if found is not None:
            return found
    return None


def _propose(board, policy: PolicySet, ledger: Ledger, now: datetime, res: Result) -> None:
    found = candidates(policy, ledger, now)
    if not found:
        return
    row, rule, why = found[0]
    key = row.id.removeprefix("board:")
    if not _wake_reviewer(board, policy, key, proposal_text(key, rule, row, policy), "the release proposal", res):
        return
    row.data["proposal"] = {"at": now.isoformat(), "rule": rule}
    ledger.put(row)
    minutes = int(timeout(policy.selection.get("params") or {}).total_seconds() // 60)
    ledger.record(Transition(row.id, now, row.state, BOT.id, BOT.type, from_state=row.state,
                             event=f"delegation:{key}@{now.isoformat()}", verdict="record",
                             rule=selection.PROPOSED_HERE,
                             reason=f"Proposed for release by delegation, by rule `{rule}`: {why}. The Reviewer has "
                                    f"{minutes} min to answer."))
    res.proposed.append(key)


def _wake_reviewer(board, policy: PolicySet, key: str, text: str, what: str, res: Result) -> bool:
    """Wake the Reviewer on issue `key` with `text`, through the board's `wake`: the first of policy
    `release_reviewers` on the board, in the policy's order (`reviewer`). False when it was not woken: a board that
    cannot start its run, or one that did not take it (named in `res.failed` as `what`), tried again on the next pass."""
    if not offers(board, "runs"):               # its writes are the gate's (core.writing), asked by the watch
        return False                            # this board cannot start the Reviewer's run: a person decides
    try:
        who = reviewer(list(board.people()), policy)
    except Exception as err:  # noqa: BLE001 - a failed read must not stop the pass
        res.failed.append(f"{key}: {what}: could not read who is on the board: {err}")
        return False
    if who is None:
        res.failed.append(f"{key}: {what}: no agent on the board is the Reviewer that people.yml lists under agents")
        return False
    try:
        board.wake(key, who, text)
    except NotImplementedError:
        return False
    except Exception as err:  # noqa: BLE001 - a proposal the board refused is made again on the next pass
        res.failed.append(f"{key}: {what}: {err}")
        return False
    return True


# --- the paid steps a plan names (STK-3343) -------------------------------------------------------------------------
def spends(board, policy: PolicySet, ledger: Ledger, now: datetime, held: bool, post) -> Result:
    """One pass of the paid steps (module docstring): settle each that waits, then, unless `held` (the control issue's
    `hold` stands, or its mode is not `run`), check the oldest a plan named on each request where none waits. `post`:
    the watch's ask poster. Nothing on a board that does not write."""
    res = Result()
    if board is None:
        return res
    for row in spend.steps(ledger):
        if row.closed is None and row.state != "named":
            _settle_step(row, board, policy, ledger, now, post, res)
    busy = {r.data["request"] for r in spend.steps(ledger) if r.closed is None and r.state != "named"}
    for row in spend.steps(ledger):
        req = ledger.get(f"board:{row.data['request']}")
        if row.closed is None and (req is None or req.closed is not None):
            _step(row, "closed", spend.DECLINED, f"{row.data['request']} closed first, so nothing is spent.", now,
                  ledger, close="request closed")
            continue
        if held or row.closed is not None or row.state != "named" or row.data["request"] in busy or \
                engine.held(engine.lineage(req.id, req.data.get("parent"), ledger), ledger, policy):
            continue                            # one paid step waits per issue: the next once it is settled
        busy.add(row.data["request"])
        _check_step(row, board, policy, ledger, now, post, res)
    return res


def _params(policy: PolicySet) -> dict:
    """selection.yml's `params`, {} without the file: a paid step's proposal waits `review_timeout_min` as a release's."""
    return (policy.selection or {}).get("params") or {}


def _money(row: Row) -> str:
    return spend._money(row.data["usd"], row.data.get("currency") or "")


def _step(row: Row, state: str, rule: str, reason: str, now: datetime, ledger: Ledger, actor: str = BOT.id,
          actor_type: str = BOT.type, close: str | None = None, **data) -> None:
    """Move the paid step `row` to `state`, with one transition under `rule`; `close`, the outcome it closes with."""
    frm = row.state
    row.state, row.updated = state, now
    row.data.update(data)
    if close:
        row.closed, row.outcome = now, close
    ledger.put(row)
    ledger.record(Transition(row.id, now, state, actor, actor_type, from_state=frm,
                             event=f"{row.id}#{state}@{now.isoformat()}", verdict="record", rule=rule, reason=reason))


def spend_text(row: Row, fig: dict, policy: PolicySet) -> str:
    """The paid step's proposal the Reviewer answers, in the control plane's shape (release_guard `spend_text`)."""
    d = row.data
    minutes = int(timeout(_params(policy)).total_seconds() // 60)
    return (f"PROPOSAL (spend): {_money(row)} from the {d['pot']} pot on {d['request']} for: {d['what']} (request "
            f"{d['root']}: {spend.figures_text(fig, d.get('currency') or '')}, with it).\n"
            "Check once, against the issue and its plan: the estimate is plausible for what it buys, the step serves "
            "the issue, and nothing in it is a person's to decide: a prod write, a credential or grant, an outbound "
            "post or email, deleting data.\n"
            "Reply with the first line `reviewed: agree` or `reviewed: object: <reason>`, on this issue. "
            f"No answer in {minutes} min: nothing is spent, and the owner is asked.")


def _check_step(row: Row, board, policy: PolicySet, ledger: Ledger, now: datetime, post, res: Result) -> None:
    """The pot check of a paid step a plan named: over a cap, the owner is asked; inside, the Reviewer."""
    d = row.data
    ok, pot, why, fig = spend.pot_check(policy, ledger, d["kind"], d["usd"], d["root"], now)
    if not ok:
        _step(row, "over_pot", spend.OVER, f"Not from the pot: {_money(row)} for {d['what']}: {why}.", now, ledger,
              pot=pot, why=why, figures=fig)
        _ask_owner(row, why, policy, ledger, now, post, res)
        return
    row.data["pot"] = pot
    if not _wake_reviewer(board, policy, d["request"], spend_text(row, fig, policy), "the spend proposal", res):
        return                                  # the Reviewer was not woken: the next pass checks it again
    _step(row, "proposal", spend.PROPOSAL, f"Put to the Reviewer: {_money(row)} from the {pot} pot for {d['what']} "
                                          f"({spend.figures_text(fig, d.get('currency') or '')}, with it).", now,
          ledger, figures=fig, proposed_at=now.isoformat())
    res.proposed.append(row.id)


def proposed(request: str, ledger: Ledger) -> datetime | None:
    """When the paid step that waits for the Reviewer on `request` was put to it, or None: the time
    core.selection `_review` reads the Reviewer's answer against."""
    return max((datetime.fromisoformat(r.data["proposed_at"]) for r in spend.steps(ledger)
                if r.closed is None and r.state == "proposal" and r.data.get("request") == request), default=None)


def _settle_step(row: Row, board, policy: PolicySet, ledger: Ledger, now: datetime, post, res: Result) -> None:
    d = row.data
    if row.state == "proposal":
        at = datetime.fromisoformat(d["proposed_at"])
        ans = min((t for t in engine.history(f"board:{d['request']}", ledger) if t.at >= at and
                   t.rule in spend.REVIEWED), key=lambda t: t.at, default=None)
        minutes = int(timeout(_params(policy)).total_seconds() // 60)
        if ans is not None and ans.rule == spend.REVIEWED[0]:
            ok, _, why, fig = spend.pot_check(policy, ledger, d["kind"], d["usd"], d["root"], now)  # moved since?
            if ok:
                _approve(row, ans.actor, ans.actor_type, "the Reviewer", fig, board, policy, ledger, now, res)
                return
            why = f"the Reviewer agreed, and by then {why}"
        elif ans is not None or now - at > timeout(_params(policy)):
            why = ("the Reviewer objected; its reason is in its comment" if ans is not None and
                   ans.rule == spend.REVIEWED[1] else f"the Reviewer answered after the {minutes} min a proposal waits"
                   if ans is not None else f"the Reviewer gave no answer within {minutes} min")
        else:
            return                              # the Reviewer has time yet
        _step(row, "declined", spend.DECLINED, f"Not approved from the pot: {_money(row)} for {d['what']}: {why}.",
              now, ledger, declined=why)
        _ask_owner(row, why, policy, ledger, now, post, res)
        return
    if not d.get("ask"):                        # over the pot or declined, and its ask not made yet
        _ask_owner(row, d.get("declined") or d.get("why") or "", policy, ledger, now, post, res)
        return
    by = asks.reply(d["request"], "owner", datetime.fromisoformat(d["asked_at"]), policy, ledger)
    if by is None:
        return
    if by.rule == "command.hold":
        _step(row, "declined", spend.DECLINED, f"{by.actor} said `hold`: nothing is spent.", by.at, ledger,
              close="declined", declined=f"{by.actor} said hold")
        return
    fig = spend.pot_check(policy, ledger, d["kind"], d["usd"], d["root"], now)[3]
    _approve(row, by.actor, by.actor_type, by.actor, fig, board, policy, ledger, by.at, res)


def _approve(row: Row, actor: str, actor_type: str, who: str, fig: dict, board, policy: PolicySet, ledger: Ledger,
             at: datetime, res: Result) -> None:
    """Record the burn: `spend.approved`, by whoever approved it, with the figures after it; then one note on the
    request, mentioning nobody."""
    d = row.data
    cur = d.get("currency") or ""
    said = spend.figures_text(fig, cur) if fig else "no pot"
    _step(row, "approved", spend.APPROVED, f"Spend approved by {who}: {_money(row)} from the "
                                           f"{d.get('pot') or d['kind']} pot for {d['what']} ({said}).", at, ledger,
          actor=actor, actor_type=actor_type, close="approved", approved_at=at.isoformat(), approved_by=actor,
          figures=fig)
    res.approved.append(row.id)
    try:
        board.comment(d["request"], f"Spend approved by {who}: {_money(row)} from the {d.get('pot') or d['kind']} "
                                    f"pot for {d['what']} ({said}). The plan's items go to their agents.")
    except NotImplementedError:
        return
    except Exception as err:  # noqa: BLE001 - the approval stands on the ledger; the note is a courtesy
        res.failed.append(f"{d['request']}: the spend note: {err}")


def _ask_owner(row: Row, why: str, policy: PolicySet, ledger: Ledger, now: datetime, post, res: Result) -> None:
    """Ask the owner once, through core.asks, for a paid step over its pot or without the Reviewer's agree."""
    d = row.data
    key, pot = d["request"], d.get("pot")
    rule = policy.rule(f"prices.yml: caps.{pot}") if pot else "prices.yml: caps"
    fig = d.get("figures") or {}
    after = f" With it, {spend.figures_text(fig, d.get('currency') or '')}." if fig else ""
    ask = asks.Ask(ref=key, needs="owner", who=[p for p in policy.owner if not policy.is_agent(p)],
                   what=f"{key}'s plan names a paid step of {_money(row)} from the {pot or d['kind']} pot for "
                        f"{d['what']}, and {why}.{after}",
                   why=f"A paid step inside its pot's caps needs the Reviewer's agree; past a cap, or without it, it "
                       f"is the owner's ({rule}).",
                   options=[("go", f"{_money(row)} is approved from the {pot or d['kind']} pot, and the plan's items "
                                   "go to their agents"),
                            ("hold", f"nothing is spent, and {key} is on hold until a later word")],
                   recommended="none", none_because="it turns on whether the step is worth its cost to you",
                   if_no_answer="nothing is spent, and the plan's items are not given to their agents.",
                   word=asks.word("owner"))
    raised = Event("board", "spend", now, key, asks.ASKER, id=f"{row.id}#ask")
    made, unposted = asks.post(ask, raised, rule, now, post, ledger)
    if made is None:
        return                                  # the board does not write: the next pass asks
    row.data.update({"ask": made.id, "asked_at": now.isoformat()})
    ledger.put(row)
    res.asked.append(key)
    if unposted:
        res.failed.append(f"{key}: the spend ask: {unposted}")    # on the ledger: the watch posts it later


# --- the replay of the board (the agents' tools) --------------------------------------------------------------------
def posted(event: Event, policy: PolicySet) -> str | None:
    """The rule (`impact D`) of the proposal the watch posted (`_propose`, through the board's `wake`), when `event` is
    that comment: not edited, by the account the watch posts as (a board member people.yml lists under `agents`, as the
    board connection asks of it), its first line, after the mention a `wake` may put first, the proposal of the issue it
    is on. None for anything else: the same words from a person or an agent propose nothing."""
    if event.kind != "issue.comment" or event.data.get("edited") or event.actor.type != "person" \
            or not policy.is_agent(event.actor.id):
        return None
    lines = [ln.strip() for ln in str(event.data.get("text") or "").splitlines() if ln.strip()]
    if lines and MENTION.fullmatch(lines[0]):
        lines = lines[1:]
    m = selection.PROPOSAL.match(lines[0]) if lines else None
    if m is None or m.group("ref").upper() != str(event.ref).upper():
        return None
    return f"{m.group('rule')} {m.group('value')}"


def replayed(event: Event, t: Transition | None, policy: PolicySet, ledger: Ledger) -> None:
    """In a replay of the board (core.brief `replay`, what the agents' tools read): record the proposal the watch posted
    as `_propose` recorded it, so the Reviewer's answer is read by the same core.selection `_review` (the first answer,
    within the timeout, in a comment not edited) and a counted `agree` releases the request there as here (core.engine
    `started`). Its time is the comment's, a pass's seconds after the watch's own record. Nothing without the switch,
    for an event recorded already, or for a proposal judged as a control plane's (recorded under PROPOSED already)."""
    if t is None or not selection.delegates(policy) or t.rule.startswith(selection.PROPOSED):
        return
    rule = posted(event, policy)
    row = ledger.get(t.row_id) if rule else None
    if row is None:
        return
    row.data["proposal"] = {"at": event.at.isoformat(), "rule": rule}
    ledger.put(row)
    ledger.record(Transition(row.id, event.at, row.state, BOT.id, BOT.type, from_state=row.state,
                             event=f"{event.id}#proposed", verdict="record", rule=selection.PROPOSED_HERE,
                             reason=f"Proposed for release by delegation, by rule `{rule}`: the watch's proposal on "
                                    "the board."))


def spend_replayed(event: Event, t: Transition | None, policy: PolicySet, ledger: Ledger) -> None:
    """In a replay of the board (core.brief): the watch's note that a paid step was approved (`_approve`), posted by the
    account the watch posts as, settles the oldest open step on its issue as approved, as one waits per issue there:
    so a brief never names a wait the watch ended. Nothing for anything else."""
    if t is None or event.kind != "issue.comment" or event.data.get("edited") or event.actor.type != "person" \
            or not policy.is_agent(event.actor.id):
        return
    first = next((ln.strip() for ln in str(event.data.get("text") or "").splitlines() if ln.strip()), "")
    if not first.startswith("Spend approved by "):
        return
    row = next((r for r in spend.steps(ledger) if r.closed is None and r.data.get("request") == str(event.ref)), None)
    if row is not None:
        _step(row, "approved", spend.APPROVED, first, event.at, ledger, close="approved",
              approved_at=event.at.isoformat())
