# SPDX-License-Identifier: BUSL-1.1
"""Each open change as the merge check and the Integrator left it (STK-5028, from cli/pulls.py, which draws them on Work
> Pull requests): why it stands where it does in one sentence, who or what clears it and whom it waits on (a person, an
agent or a rule, `WAITS`), its CI, Review and Go marks, and a change the forge would not merge (`STUCK`), each with the
rule that decides it (`change`, `opened` in the list's order); the four numbers on top (`counts`, `merges`); the
Integrator's records (`records`); the known red checks (`known_red`); the changes whose checks never started
(`unstarted`); and the rule proposals waiting for a go (`proposed`). Read from the ledger the watch writes, never judged
again: it never calls core.gate `merge_check`.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta

from mandately.core import engine, integrator, mainline, metrics, proposals, reads, review, selection, steward
from mandately.core.asks import holders
from mandately.core.ledger import Ledger, Row, Transition
from mandately.core.policy import WAIT_MERGE, PolicySet

GATE, INTEGRATOR = "core/gate.py", "core/integrator.py"
WAITS = ("person", "agent", "rule")             # whom a change waits on, in the order the list shows them
RECORDS_DAYS, RECORDS = 7, 30                   # the Integrator's records the list shows: of these days, at most these
# The forge's reasons a change whose merge check passed did not merge (core/policy.py FORGE_WAITS) that no mark of
# the Integrator's tells: the change says them in the forge's words. `pending`, `red`, `main_red` and `land_set` are
# its marks' (`_ci`).
STUCK = ("behind", "conflict", "rule", "refused", "held", "own", "no_verdict", "no_run")


def rule(file: str, key: str) -> dict:
    return {"file": file, "key": key}


def read(policy: PolicySet, ledger: Ledger, now: datetime, roles: dict[str, str] | None = None) -> dict:
    """Work > Pull requests as cli/pulls.py draws it, from the snapshot `ledger`: the open changes in the list's order,
    each joined to the rule proposal its own pull request is, the counts, the proposals left on their own, the known
    red checks, the changes whose checks never started and the Integrator's records; `roles` each agent's role by its
    id, by which an agent that clears a change is named."""
    marks = marks_of(ledger)
    changes = opened(policy, ledger, marks, integrator._land_sets(ledger), roles)
    rows = [r for r in ledger.rows(kind="land", open_only=True) if _open(r)]
    found = proposed(ledger)
    branches = {r.id.removeprefix("git:"): str(r.data.get("branch") or "") for r in rows}
    for c in changes:                           # a rule proposal's own pull request names it (core.proposals)
        c["proposal"] = next((p for p in found if p["pull_request"] == c["ref"] or
                              p["branch"] and p["branch"] == branches[c["ref"]]), None)
    joined = {c["proposal"]["id"] for c in changes if c["proposal"]}
    return {"read": True, "changes": changes, "counts": counts(changes, policy, ledger, now),
            "proposals": [p for p in found if p["id"] not in joined],
            "known_red": known_red(policy, changes), "unstarted": unstarted(changes, ledger, marks),
            "records": records(policy, ledger, now),
            "rules": {"merges": rule("core/metrics.py", "merged"), "known_red": rule("sensitive.yml", "known_red"),
                      "records": rule(INTEGRATOR, "run"),
                      "unstarted": rule("lifecycle.yml", "change.unstarted_after_min"),
                      "word": rule("people.yml", "roles.go")}}


def marks_of(ledger: Ledger) -> dict[str, dict[str, str]]:
    return {p: ledger.marks(p) for p in (integrator.PASSED, integrator.RED, integrator.WITH, integrator.UNSTARTED,
                                         mainline.HELD)}


def opened(policy: PolicySet, ledger: Ledger, marks: dict, sets: dict | None = None,
           roles: dict[str, str] | None = None) -> list[dict]:
    """Each open change as the list draws it (`change`), in its order: what the screen lists and the menu counts
    (`counted`). `sets` (core.integrator `_land_sets`) and `roles` (core.open_changes' callers read them with cli/common.py `agent_roles`) only name what a
    change says, so the count goes without them, and without reading every request."""
    asks = {}
    for a in ledger.rows(kind="ask", open_only=True):           # the open ask each change's merge check formed (core.watch)
        if a.closed is None and a.data.get("change"):
            asks.setdefault(str(a.data["change"]), a)
    rows = [r for r in ledger.rows(kind="land", open_only=True) if _open(r)]
    return sorted((change(r, policy, ledger, marks, asks, sets or {}, roles) for r in rows),
                  key=lambda c: (WAITS.index(c["waits_on"]) if c["waits_on"] in WAITS else len(WAITS),
                                 c["since"] or "", -c["number"]))


def proposed(ledger: Ledger) -> list[dict]:
    """Each rule proposal whose pull request waits for the owner's go (core.proposals `open_proposals`): its title, its
    pull request and branch, the issues and counts behind it (the asks answered the same way, the phases ended the
    same way, or the comparisons that agreed), the file it changes and its rule."""
    out = []
    for r in proposals.open_proposals(ledger):
        d = r.data
        asked = [ledger.get(a) for a in d.get("asks") or []]
        issues = list(dict.fromkeys([_key(a.refs[0] if a.refs else a.id) for a in asked if a is not None] or
                                    [str(a.get("issue")) for a in d.get("answers") or [] if a.get("issue")]))
        e = d.get("evidence")
        behind = (f"{e['agreed']} of {e['compared']} comparisons of its decision agreed" if e else
                  f"{d.get('word') or 'the same answer'} was answered the same way on {_and(issues)}" if issues else
                  "the same answer was given 3 times")
        out.append({"id": r.id, "title": d.get("title") or "", "pull_request": d.get("pull_request"),
                    "branch": d.get("branch"), "path": d.get("path"), "issues": issues,
                    "count": e["compared"] if e else len(issues),
                    "says": f"Mandately proposed it: {behind}. It changes one line of {d.get('path') or 'a rules file'}.",
                    "merges": _merges(r, ledger), "rule": rule("core/proposals.py", "forming")})
    return out


def _merges(r: Row, ledger: Ledger) -> str | None:
    """What decides the proposal's merge, as Mandately recorded it when it opened the pull request: the row's `held`
    (core.proposals `_record`: the owner's go where sensitive.yml holds the rules file, else the merge check); on a row
    recorded before it kept one, the one of core.proposals' two sentences its `policy.proposed` reason says, matched
    whole, never a sentence of its title; None where neither says. A proposal whose change is on the list reads its own
    verdict instead."""
    if isinstance(r.data.get("held"), bool):
        return proposals.OWNERS_GO if r.data["held"] else proposals.MERGE_CHECK
    for t in reversed(list(ledger.transitions(r.id))):
        if t.rule == "policy.proposed":
            return next((s for s in (proposals.OWNERS_GO, proposals.MERGE_CHECK) if f". {s}" in t.reason), None)
    return None


def _key(row_id: str) -> str:
    return row_id.removeprefix("board:").split("/", 1)[0]


def _and(xs: list[str]) -> str:
    return xs[0] if len(xs) == 1 else f"{', '.join(xs[:-1])} and {xs[-1]}"


def _open(r: Row) -> bool:
    """An open pull request: a change row with its number, not closed, and not merged by the Integrator or the forge."""
    return r.closed is None and r.data.get("number") is not None and not r.data.get("merged_for") \
        and not r.data.get("merged_sha")


def change(r: Row, policy: PolicySet, ledger: Ledger, marks: dict, asks: dict, sets: dict,
           roles: dict[str, str] | None = None) -> dict:
    """One open change as the list draws it; `roles` each agent's role by its id (core.open_changes' callers read them with cli/common.py `agent_roles`)."""
    ref, head = r.id.removeprefix("git:"), str(r.data.get("head_sha") or "")
    issue = r.data.get("issue")
    work = ledger.get(f"board:{issue}") if issue else None
    letter = r.impact or (work.impact if work else None) or policy.default_class
    klass = policy.classes.get(letter)
    j = r.data.get("judged") or {}
    at_head = j.get("sha") == head and bool(head)
    why = j.get("why") if at_head else None
    out = {"ref": ref, "repo": r.data.get("repo"), "number": int(r.data["number"]), "title": r.data.get("title") or "",
           "issue": issue, "issue_title": (work.data.get("title") if work else None) or "",
           "class": letter, "class_name": getattr(klass, "name", None), "sha": head[:7],
           "verdict": j.get("conclusion") if at_head else None, "why": why, "since": j.get("since") if at_head else None,
           "lands_with": sorted(sets.get((issue or "").upper(), set()) - {(issue or "").upper()})}
    ask = asks.get(ref)
    stuck = j.get("waits") if why == "passed" and (j.get("waits") or {}).get("why") in STUCK else None
    ci = _ci(ref, head, marks, ledger, stuck) if why == "passed" else {"mark": "none"}
    out.update(_why(out, head, why, ci, ask, klass, policy, ledger, work, roles or {}))
    out["marks"] = {"ci": ci["mark"], "review": _review_mark(out, head, klass, policy, ledger),
                    "go": "wait" if why in ("go", "rounds", "steward") else "no" if why == "hold"
                    else "ok" if why == "passed" and klass is not None and klass.merge not in ("alone", "review")
                    else "none"}
    return out


def _ci(ref: str, head: str, marks: dict, ledger: Ledger, stuck: dict | None = None) -> dict:
    """What the Integrator kept of change `ref`'s required checks at its head: red there (`integrator.red`), red only
    where main is (`mainheld:`), never started (`unstarted:`), green and waiting for its land set (`with:`), not merged
    for a reason the forge gave (`stuck`, its row's `data.judged.waits`), or running while it waits to merge
    (`passed:`)."""
    def said(rule_: str) -> Transition | None:
        return next((t for t in reversed(list(ledger.transitions(f"git:{ref}")))
                     if t.rule == rule_ and t.data.get("sha") == head), None)
    held = json.loads(marks[mainline.HELD].get(mainline.HELD + ref) or "{}")
    if marks[integrator.RED].get(integrator.RED + ref) == head:
        t = said(integrator.RED_RULE)
        names = [x[2:].split(": ", 1)[0] for x in (t.reason.splitlines()[1:] if t else []) if x.startswith("- ")]
        return {"mark": "no", "how": "red", "names": names, "rule": rule(INTEGRATOR, integrator.RED_RULE)}
    if held.get("sha") == head:
        return {"mark": "no", "how": "main", "names": list(held.get("names") or []),
                "rule": rule("lifecycle.yml", "main.holds")}
    if marks[integrator.UNSTARTED].get(integrator.UNSTARTED + ref) == head:
        return {"mark": "wait", "how": "unstarted", "rule": rule("lifecycle.yml", "change.unstarted_after_min")}
    if marks[integrator.WITH].get(integrator.WITH + ref) == head:
        t = said(integrator.WITH_RULE)
        return {"mark": "ok", "how": "with", "said": t.reason.split(": ", 1)[-1] if t else "",
                "rule": rule(INTEGRATOR, integrator.WITH_RULE)}
    if stuck is not None and str(stuck.get("detail") or "").startswith("pending:"):
        # a person's own change the forge did not merge while its checks ran (`own`, "pending: <check>: in_progress",
        # integrator `_wait`): running, not red (a change on 2026-12-07 read "CI red" with nothing failed)
        return {"mark": "wait", "how": "running", "said": str(stuck["detail"]), "rule": rule(INTEGRATOR, integrator.RULE)}
    if stuck is not None:
        return {"mark": "no", "how": "refused", "why": stuck["why"], "said": str(stuck.get("detail") or ""),
                "rule": rule("selection.yml", "refused")}
    passed = json.loads(marks[integrator.PASSED].get(integrator.PASSED + ref) or "{}")
    if passed.get("sha") == head:
        return {"mark": "wait", "how": "running", "rule": rule(INTEGRATOR, integrator.RULE)}
    return {"mark": "none", "how": "", "rule": rule(GATE, "gate.merge_check")}


def _why(c: dict, head: str, why: str | None, ci: dict, ask: Row | None, klass, policy: PolicySet, ledger: Ledger,
         work: Row | None, roles: dict[str, str]) -> dict:
    """Why the change stands where it does, in one sentence, who or what clears it (an agent by its role, `roles`),
    whom it waits on, the word a person may give here, and the rule that decides it."""
    issue, merge = c["issue"], f"classes.{c['class']}.merge"
    who = list(ask.data.get("who") or []) if ask is not None else []
    needs = str(ask.data.get("needs") or "") if ask is not None else ""
    go = {"word": "go", "issue": _where(c, ask), "text": "go", "right": "owner" if needs == "owner" else "go"}
    out = {"says": "", "clears": [], "waits_on": None, "word": None, "rule": rule(GATE, "gate.merge_check"),
           "round": None, "ci_how": ci.get("how") or ""}
    if why == "passed":
        out["rule"] = ci["rule"]
        passed = _passed_review(issue, head, klass, policy, ledger)
        if ci["how"] == "red":
            out.update(says=f"A required check is red at {c['sha']}: {', '.join(ci['names']) or 'its CI'}. Its builder "
                            "was told what failed.", clears=_builder(work, policy, roles), waits_on="agent")
        elif ci["how"] == "main":
            out.update(says=f"Red only where main is red too: {', '.join(ci['names'])}. It waits for main.",
                       waits_on="rule")
        elif ci["how"] == "unstarted":
            out["says"] = f"Its required checks never started at {c['sha']}."
        elif ci["how"] == "with":
            out.update(says=f"Lands together with {', '.join(c['lands_with'])}: {ci['said']}".rstrip(),
                       waits_on="rule")
        elif ci["how"] == "refused":            # the forge's words, as the Integrator kept them (core.integrator)
            said = ci["said"].rstrip(".") or "the forge gave no reason"
            out.update(says=f"{passed}Not merged at {c['sha']}: {said}."
                            + (" It is its author's own change to bring up to date or resolve." if ci["why"] == "own"
                               else ""),
                       waits_on="person" if ci["why"] == "own" else "rule")
        elif ci["how"] == "running":
            out["says"] = f"{passed}Merges when its required checks are green."
        elif _stewards(issue, head, ledger):
            out.update(says=f"{passed}{_stewards(issue, head, ledger)}The merge check passed. It merges on the "
                            "watch's next pass.", rule=rule("sensitive.yml", "steward"))
        else:
            out.update(says=f"{passed}The merge check passed. It merges on the watch's next pass.",
                       rule=rule("classes.yml", merge))
    elif why == "go":
        sent = steward.passed(issue, head, ledger) if needs == "owner" else None
        if sent is not None and sent.get("word") == review.CHANGES:   # core.gate: the owner's go, the Steward's line
            out.update(says=f"{sent.get('name') or 'The Steward'} asked for changes at {c['sha']}, so its owner's "
                            f"paths wait for the owner's go. {_owners(ask)}", rule=rule("sensitive.yml", "steward"))
        elif needs == "owner":
            out.update(says=_owners(ask), rule=rule("sensitive.yml", "go_paths"))
        else:
            out.update(says=f"Waits for a go from {_or(who or holders(policy, klass.merge if klass else 'go'))}.",
                       rule=rule("classes.yml", merge))
        out.update(clears=_people(who or holders(policy, needs or (klass.merge if klass else "go")), policy),
                   waits_on="person", word=go if go["issue"] else None)
    elif why in ("review", "changes", "rounds"):
        step, _, n = _review(issue, head, klass, policy, ledger)
        out["round"] = {"n": n, "of": step.rounds} if step is not None and n else None
        if why == "review":
            names = policy.reviewers_of(engine._kind(issue, ledger), step) if step is not None else ()
            by = [as_agent(n_, roles, policy) for n_ in names]
            out.update(says=f"Waits for a review from {_or([x['name'] for x in by]) or 'the Reviewer'} at {c['sha']}.",
                       clears=by, waits_on="agent",
                       rule=rule("classes.yml", merge))
        elif why == "changes":
            out.update(says=f"Changes asked, round {n or 1} of {step.rounds if step else '?'}.",
                       clears=_builder(work, policy, roles), waits_on="agent",
                       rule=rule("classes.yml", "review_rounds"))
        else:
            out.update(says=f"Round {n} of changes is past its {step.rounds if step else ''} rounds: a person decides. "
                            "`release` gives one more round; `go` lets it merge.",
                       clears=_people(who or holders(policy, "release"), policy), waits_on="person",
                       word=go if go["issue"] else None, rule=rule("classes.yml", "review_rounds"))
    elif why == "consent":
        # its ask's lines (core.gate `lines_of`) tell a credential name sensitive.yml `keys` finds from a scope path
        lines = list(ask.data.get("lines") or []) if ask is not None else []
        keys = bool(lines) and all(x.startswith("keys:") for x in lines)
        out.update(says=f"Outside its issue's consent: {', '.join(f'`{x}`' for x in lines) or 'a path or a key'}. "
                        "`widen` on the issue lets it in.",
                   clears=_people(who or holders(policy, "release"), policy), waits_on="person",
                   word={**go, "word": "widen", "text": "widen", "right": "release"} if go["issue"] else None,
                   rule=rule("sensitive.yml", "keys") if keys else rule("classes.yml", "consent_scope"))
    elif why == "hold":
        by = engine.held([f"git:{c['ref']}"] + ([f"board:{issue}"] if issue else []), ledger, policy, also=("go",))
        out.update(says=f"On hold: {by or 'someone'} said `hold`. It merges after a `go` or `release`.",
                   clears=_people(holders(policy, "go"), policy), waits_on="person",
                   word=go if go["issue"] else None, rule=rule("lifecycle.yml", "hold.lifted_by"))
    elif why == "steward":
        agent = as_agent(policy.steward.agent, roles, policy) if policy.steward is not None else \
            {"name": "the Steward", "kind": "agent"}
        out.update(says=f"Waits for {agent['name']}'s pass at {c['sha']}, or the owner's go.",
                   clears=[agent], waits_on="agent", rule=rule("sensitive.yml", "steward"))
    elif why in WAIT_MERGE:                         # lifecycle.yml `waits.merge`'s verdicts; the day its mark holds
        day = str(((work.data.get("metadata") or {}) if work else {}).get(selection.marks_of(policy)["land_after"])
                  or "")[:10]
        out.update(says={"parked": f"{issue} is parked, so its change waits until the park ends.",
                         "cancelled": f"{issue} was cancelled, so its change does not merge.",
                         "land_after": f"{issue} holds the merge until {day or 'its day'}."}[why],
                   waits_on="rule", rule=rule("lifecycle.yml", "waits.merge"))
    elif why == "box":
        out.update(says="Its test box check failed at this head, or has not answered yet.", waits_on="rule",
                   rule=rule("core/minter.py", "verdict_of"))
    elif why == "unjudged":
        out.update(says="Not judged yet: what the merge check needs was not read. It is judged on the next pass.",
                   waits_on="rule", rule=rule("core/watch.py", "UNJUDGED"))
    else:
        out["says"] = "The watch has not judged this head yet."
    return out


def _stewards(issue: str | None, head: str, ledger: Ledger) -> str:
    """"<name>, the Steward, passed it at <sha>. " for a change of `issue` whose head the Steward passed (core.steward
    `passed`), else ""."""
    r = steward.passed(issue, head, ledger)
    return f"{r.get('name') or 'The Steward'}, the Steward, passed it at {str(r['sha'])[:7]}. " \
        if r is not None and r.get("word") == review.PASS else ""


def _review(issue: str | None, head: str, klass, policy: PolicySet, ledger: Ledger):
    """(the review state a change of `issue` at `head` waits at, else its last, that state's latest review, the rounds
    of changes asked there so far: core.engine `through` and `rounds`)."""
    steps = engine.review_steps(issue, klass, policy, ledger) if issue else ()
    if not steps:
        return None, None, 0
    _, st, last = engine.through(issue, head, steps, policy, ledger)
    st = st or steps[-1]
    row = ledger.get(f"board:{issue}")
    kind = engine._kind(issue, ledger)
    kept = [r for r in ((row.data.get("reviews") or []) if row else []) if engine.step_of(r, kind, policy).state ==
            st.state]
    began = engine.acted(reads.named(ledger, f"board:{issue}/runs/"), list(ledger.transitions(f"board:{issue}")),
                         policy)
    return st, last, len(engine.rounds(kept, began))


def _passed_review(issue: str | None, head: str, klass, policy: PolicySet, ledger: Ledger) -> str:
    """"The review passed it at <sha>. " for a change whose class merges on its review states once the last of them
    passed it at its head (core.engine `through`), else ""."""
    if klass is None or klass.merge != "review" or not issue:
        return ""
    steps = engine.review_steps(issue, klass, policy, ledger)
    passes, waits, _ = engine.through(issue, head, steps, policy, ledger) if steps else ([], None, None)
    return f"The review passed it at {str(passes[-1]['sha'])[:7]}. " if passes and waits is None else ""


def _review_mark(c: dict, head: str, klass, policy: PolicySet, ledger: Ledger) -> str:
    """The Review mark: passed at the head, sent back, waiting, or none for a class that merges on no review."""
    if klass is None or klass.merge != "review" or not c["issue"]:
        return "none"
    if c["why"] == "passed":
        return "ok"
    _, last, _ = _review(c["issue"], head, klass, policy, ledger)
    return "no" if c["why"] in ("changes", "rounds") or (last and last.get("word") == review.CHANGES) else "wait"


def _owners(ask: Row | None) -> str:
    """The owner's go a held path waits for, with the paths its ask named (core.gate: "N file(s) always need ...")."""
    said = str(((ask.data.get("shape") or {}).get("why") or "") if ask is not None else "")
    first = said.split("\n", 1)[0]
    if "always need the owner's go: " in first:
        paths = first.split("always need the owner's go: ", 1)[1].split(" (")[0].rstrip(".")
        return f"An owner's path: {paths}. It waits for the owner's go."
    return "It waits for the owner's go."


def _where(c: dict, ask: Row | None) -> str | None:
    """The issue a word for the change is said on: its own, else the ask issue filed for it under the control issue."""
    return c["issue"] or (str(ask.data.get("child")) if ask is not None and ask.data.get("child") else None)


def _people(ids: list[str], policy: PolicySet) -> list[dict]:
    return [{"name": p, "kind": "person"} for p in dict.fromkeys(ids) if not policy.is_agent(p)]


def _builder(work: Row | None, policy: PolicySet, roles: dict[str, str]) -> list[dict]:
    """The agent the issue is given to on the board, its builder, by its role: the one dispatch gave it the issue as,
    else the one `roles` holds for it, its id kept beside it; [] when none is."""
    who = str((work.data.get("assignee") if work is not None else None) or "")
    if not who or not (work.data.get("assignee_type") == "agent" or policy.is_agent(who)):
        return []
    given = work.data.get("dispatched") or {}
    if given.get("role") and policy.person(str(given.get("agent") or "")) == policy.person(who):
        roles = {**roles, policy.person(who): str(given["role"])}
    return [as_agent(who, roles, policy)]


def _or(xs: list[str]) -> str:
    xs = list(dict.fromkeys(xs))
    return xs[0] if len(xs) == 1 else f"{', '.join(xs[:-1])} or {xs[-1]}" if xs else ""


def counts(changes: list[dict], policy: PolicySet, ledger: Ledger, now: datetime) -> dict:
    """The four numbers on top: held for a person's word (the oldest since when), checking, changes asked (the highest
    round), and merges today, alone or on a go."""
    held = [c for c in changes if c["waits_on"] == "person"]
    asked = [c for c in changes if c["why"] in ("changes", "rounds")]
    top = max((c["round"] for c in asked if c["round"]), key=lambda r: (r["n"], -r["of"]), default=None)
    return {"held": {"n": len(held), "oldest": min((c["since"] for c in held if c["since"]), default=None)},
            "checking": {"n": sum(c["marks"]["ci"] == "wait" for c in changes),
                         "unstarted": sum(c["ci_how"] == "unstarted" for c in changes)},
            "asked": {"n": len(asked), "round": top},
            "merges": merges(policy, ledger, now)}


def merges(policy: PolicySet, ledger: Ledger, now: datetime) -> dict:
    """The changes merged today (UTC), by their first merge, as core.metrics counts a merged change: alone, or on a
    person's `go` said on the change or its issue between its opening and its merge; of those alone, the ones the
    Steward passed at the head that merged (`steward`, core.steward `passed`)."""
    day = now.replace(hour=0, minute=0, second=0, microsecond=0)
    merged = {policy.change_state("pr.merged"), policy.change_state("push.main")} - {None}
    by_row = metrics._by_row(ledger)          # memoized on a snapshot (core.reads `by_row`)
    alone = on_go = by_steward = 0
    for r in ledger.rows(kind="land"):
        ts = by_row.get(r.id, [])
        first = next((t.at for t in ts if t.to_state in merged), None)
        if first is None and r.data.get("merged_for"):
            first = datetime.fromisoformat(r.data["merged_for"]["at"])
        if first is None or not day <= first <= now:
            continue
        went = _on_go(r, first, by_row)
        on_go += went
        alone += not went
        by_steward += not went and _by_steward(r, ledger)
    return {"n": alone + on_go, "alone": alone, "on_go": on_go, "steward": by_steward, "since": day.isoformat()}


def _on_go(r: Row, at: datetime, by_row: dict) -> bool:
    """Did change row `r` merge at `at` on a person's `go`, said on the change or its issue between its opening and
    then (core.metrics counts a merged change so)?"""
    rows = [r.id] + [x for x in r.refs if x.startswith("board:")]
    return any(t.rule == "command.go" and t.actor_type == "person" and t.verdict != "refuse"
               and r.opened <= t.at <= at for x in rows for t in by_row.get(x, []))


def _by_steward(r: Row, ledger: Ledger, head: str | None = None) -> bool:
    """Did change row `r` merge at a head the Steward passed (core.steward `passed`, on its issue's row): `head`, else
    the one the Integrator merged, else its last?"""
    head = head or str((r.data.get("merged_for") or {}).get("head") or r.data.get("head_sha") or "")
    found = steward.passed(r.data.get("issue"), head, ledger) if head else None
    return found is not None and found.get("word") == review.PASS


def records(policy: PolicySet, ledger: Ledger, now: datetime) -> dict:
    """What the Integrator recorded on each change in the last RECORDS_DAYS days, newest first, at most RECORDS of
    them (`more` the rest): each of its transitions on a land row (core/integrator.py, a rule `integrator.*`) with its
    reason as recorded, never worded again here, the head it names, and for a merge whether it merged alone, on a
    person's `go` or on the Steward's pass (`by`)."""
    since = now - timedelta(days=RECORDS_DAYS)
    by_row = metrics._by_row(ledger)          # memoized on a snapshot (core.reads `by_row`)
    found = []
    for r in ledger.rows(kind="land"):
        for t in by_row.get(r.id, []):
            if not t.rule.startswith("integrator.") or not since <= t.at <= now:
                continue
            sha = str(t.data.get("sha") or "")
            by = None
            if t.rule == integrator.RULE:
                by = "go" if _on_go(r, t.at, by_row) else "steward" if _by_steward(r, ledger, sha) else "alone"
            found.append({"ref": r.id.removeprefix("git:"), "number": r.data.get("number"), "issue": r.data.get("issue"),
                          "at": t.at.isoformat(), "sha": sha[:7], "kind": t.rule.removeprefix("integrator."),
                          "says": t.reason, "by": by, "rule": rule(INTEGRATOR, t.rule)})
    found.sort(key=lambda x: x["at"], reverse=True)
    return {"rows": found[:RECORDS], "more": max(0, len(found) - RECORDS), "days": RECORDS_DAYS,
            "since": since.isoformat()}


def known_red(policy: PolicySet, changes: list[dict]) -> list[dict]:
    """Each check sensitive.yml lists as known red in a repository with an open change, with the issue that makes it
    green and the changes there it holds nothing of (core.integrator `_less_known`)."""
    out = []
    for repo, check, issue in policy.known_reds:
        mine = [c for c in changes if policy.known_red(c["repo"], check) == issue and c["repo"]]
        if mine:
            out.append({"repo": repo, "check": check, "issue": issue, "changes": [f"#{c['number']}" for c in mine],
                        "rule": rule("sensitive.yml", "known_red")})
    return out


def unstarted(changes: list[dict], ledger: Ledger, marks: dict) -> list[dict]:
    """Each open change asked about once because its required checks never started (core.integrator `unstarted:`),
    with when its merge check passed at that head and what was done: brought up to date, or its builder woken."""
    out = []
    for c in changes:
        sha = marks[integrator.UNSTARTED].get(integrator.UNSTARTED + c["ref"])
        if not sha:
            continue
        done = {t.rule: t.at.isoformat() for t in ledger.transitions(f"git:{c['ref']}")
                if t.data.get("sha") == sha and t.rule in (integrator.UPDATE_RULE, integrator.RECOVERY_RULE)}
        passed = json.loads(marks[integrator.PASSED].get(integrator.PASSED + c["ref"]) or "{}")
        out.append({"ref": c["ref"], "number": c["number"], "sha": sha[:7], "at_head": sha[:7] == c["sha"],
                    "passed_at": passed.get("at") if passed.get("sha") == sha else None,
                    "updated_at": done.get(integrator.UPDATE_RULE), "woken_at": done.get(integrator.RECOVERY_RULE),
                    "rule": rule("lifecycle.yml", "change.unstarted_after_min")})
    return out

def as_agent(agent: str, roles: dict[str, str], policy) -> dict:
    """An agent as a screen lists who acts: by its role (cli/common.py `agent_roles`), its id kept beside it (`id`)."""
    return {"name": roles.get(policy.person(agent)) or agent, "kind": "agent", "id": agent}
