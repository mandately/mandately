# SPDX-License-Identifier: BUSL-1.1
"""The walk: who is asked for each word a request of an impact class needs, and where such a request stops on its way
from filed to done under a folder of rules, because nobody can take the next step (STK-5028, from cli/admin.py).

The page's draft check shows it beside a draft of the rules (cli/admin.py, `/api/check`), and the class's words on Flows
(`verdicts`); this module decides it, from the rules alone.
"""
from __future__ import annotations

from pathlib import Path

from mandately.core import policy as core_policy
from mandately.core import roles as core_roles


def verdicts(pol, klass: str, paths: list[str]) -> dict:
    """Who is asked for each word a request of class `klass` that changes `paths` needs, under the rules `pol`: None
    where it goes on alone. The owner's paths ask the owner for the go, whatever the class."""
    c = pol.classes.get(klass)
    if c is None:
        return {"error": f"There is no class {klass} in classes.yml."}

    def asked(word: str):
        if word == core_policy.ALONE:
            return None
        if word == "owner":
            return list(pol.owner)
        if word == "review":
            return ["the Reviewer"]
        extra = list(pol.owner) if word in ("release", "go", "ship") else []
        return sorted(set(extra) | set(pol.roles.get(word, [])))
    owner_paths = pol.sensitive(paths)
    return {"release": asked(c.start), "merge": list(pol.owner) if owner_paths else asked(c.merge),
            "owner_paths": owner_paths, "ship": asked(c.ship), "name": c.name}


# A request's way from filed to done: a step it cannot pass stops it. The page shows the steps by these names.
WALK = ("filed", "release", "admit", "plan", "build", "review", "merge", "ship", "done")


def walk(d: Path) -> list[dict]:
    """For each impact class, a request walked from filed to done through the rules in folder `d`: the first step
    nobody can do stops it (`stuck` that step, `why` in a sentence), else it reaches done. Release, merge and ship need
    someone who holds their word; build a role with an agent that takes items (it may build or plan, as core.dispatch
    gives them); review a role that may review or check; admission (with a selection.yml) a row that admits. Plan is
    for large requests only, so it stops nothing. Then a playbook phase or a project stage whose word, for the class,
    is a right nobody holds stops it too (`_unheld`)."""
    pol = core_policy.load(d)
    try:
        roles = core_roles.load(d)
    except (core_policy.PolicyError, ValueError):
        roles = []
    live = [r for r in roles if not getattr(r, "retired", False)]
    may = {"build": [r.name for r in live if r.takes_items and r.agent],          # dispatch gives items to these (core.dispatch)
           "review": [r.name for r in live if set(r.may) & set(core_roles.REVIEWS)]}   # a review or the merge check passes one
    sel = pol.selection
    steps = [s for s in WALK if s != "admit" or sel]
    out = []
    for klass in pol.classes:
        v = verdicts(pol, klass, [])
        c = pol.classes[klass]
        stuck, why = None, ""
        for step in steps:
            if step in ("release", "merge", "ship"):
                word = {"release": c.start, "merge": c.merge, "ship": c.ship}[step]
                if word == "review" and not may["review"]:
                    stuck, why = step, "its go is the Reviewer's pass, and no role may review"
                elif v[step] == []:
                    stuck, why = step, f"nobody holds {word}"
            elif step in may and not may[step]:
                stuck, why = step, ("no role with an agent may build or plan, so nobody takes the work" if step == "build"
                                    else "no role may review or check a change")
            elif step == "admit" and not any(r.get("then") == "admit" for r in sel.get("admit") or []):
                stuck, why = step, "no row in Starts now admits work"
            if stuck:
                break
        if stuck is None:
            stuck, why = _unheld(pol, klass, steps)
        out.append({"class": klass, "name": c.name, "steps": list(steps), "stuck": stuck, "why": why})
    return out


def _unheld(pol, klass: str, steps: list[str]) -> tuple[str | None, str]:
    """The first playbook phase or project stage (playbooks.yml) whose exit words, for work of class `klass`, are a
    right nobody holds, so it never ends: the step of the walk it is (the phase's name where the walk names it, else
    done) and why, naming the playbook and the phase. None where each has someone, or is `alone`, the owner's or a
    role's."""
    books = pol.playbooks
    if books is None:
        return None, ""
    held = lambda w: w in (core_policy.ALONE, "owner") or w not in pol.roles or bool(  # noqa: E731
        pol.roles.get(w) or (pol.owner if w in ("release", "go", "ship") else ()))
    for pb in books.playbooks.values():
        for ph in pb.phases:
            w = (ph.who or {}).get(klass)
            if w is not None and not held(w):
                return (ph.name if ph.name in steps else "done",
                        f"nobody holds {w}, so the {pb.name} playbook's {ph.name.replace('_', ' ')} never ends")
    for st in books.projects:
        w = (st.who or {}).get(klass)
        if w is not None and not held(w):
            return "done", f"nobody holds {w}, so a project never leaves {st.name.replace('_', ' ')}"
    return None, ""
