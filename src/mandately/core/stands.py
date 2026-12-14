# SPDX-License-Identifier: BUSL-1.1
"""What holds an issue now and what each node of its tree says (STK-5028, from cli/issue.py, whose issue page draws
them as Now and beside each node): the first that stands of shipped, closed, a hold, an ask that waits for a person, a
change held at the merge check, the release it waits for, work under way, else its state (`stands`); a node's state,
its ask, review or pull request, or the key it waits on (`node`); and the rule that decides each, by its file and key
(`rule`, `cite`, UI31).
"""
from __future__ import annotations

import importlib.util
import re
from datetime import datetime, timezone

from mandately.core import asks, selection
from mandately.core.ledger import Ledger
from mandately.core.policy import FILES, WAIT_MERGE, PolicySet

CITED = re.compile(r"\(([a-z_]+(?:\.[\w:<>/*-]+)+)@[0-9a-f]+\)")     # a verdict's rule in an ask's why
RIGHT_OF = {"draft": "release", "hold": "release", "rollback": "ship", "rollforward": "ship"}


def rule(file: str, key: str) -> dict:
    return {"file": file, "key": key}


def cite(name: str | None, fallback: dict | None = None) -> dict | None:
    """The rule a verdict or a transition names (`classes.B.merge@be614b43`, `command.release`, `plan.drafted`), by
    its file and key: the file and key it names (`prices.yml: caps.team`), a rules file's own key where the name
    opens with the file's name (`sensitive.go_paths`, `ship.smoke`; a class's own keys sit under classes.yml
    `classes`, so `classes.B.merge` is that key whole), a word's right in people.yml for a command, else the name as
    the engine keeps it, in the module that writes it."""
    name = (name or "").split("@", 1)[0]
    if not name:
        return fallback
    if ".yml: " in name:
        file, key = name.split(": ", 1)
        return rule(file, key)
    head, _, rest = name.partition(".")
    if f"{head}.yml" in FILES and rest:
        return rule(f"{head}.yml", name if head == "classes" and "." in rest else rest)
    if head == "command" and rest:
        return {**rule("people.yml", f"roles.{RIGHT_OF.get(rest, rest)}"), "rule": name}
    module = next((m for m in (head, f"{head}s") if importlib.util.find_spec(f"mandately.core.{m}")), None)
    return {**rule(f"core/{module}.py" if rest and module else "core/engine.py", name), "rule": name}


def stands(out: dict, ix, below: list[str], policy: PolicySet, held_by: str | None) -> dict:
    """What holds the issue now, in one line (cli/issue.py draws it as Now): {scenario, head, line, tone, rule, ...}."""
    i, key = out["issue"], out["key"]
    t = out["train"]
    if t is not None and t["state"] == "shipped":
        return {"scenario": "shipped", "tone": "ok", "head": "Closed, shipped" if i["closed"] else "Shipped",
                "train": t["n"], "at": t["at"], "smoke": t["smoke"], "rule": t["smoke_rule"]}
    if i["closed"]:
        by = (out.get("closing") or {}).get("closed_by")          # close on landing: the pass that closed it
        return {"scenario": "closed", "tone": "ok", "head": f"Closed, {i['outcome'] or i['state']}", "at": i["closed"],
                "landed": by, "rule": by["rule"] if by else rule("lifecycle.yml", "states")}
    if held_by:
        hold = out["words"]["last"].get("hold")
        return {"scenario": "hold", "tone": "warn", "head": "Held", "by": held_by, "at": (hold or {}).get("at"),
                "rule": {**rule("lifecycle.yml", "hold.lifted_by"), "rule": "command.hold"}}
    asked = [a for a in out["asks"] if a["open"] and not check_ask(a, ix)]
    if asked:
        a = asked[0]
        return {"scenario": "ask", "tone": "warn", "head": "Waits for an answer", "asks": len(asked),
                "who": sorted({w for x in asked for w in x["who"]}), "ask": a["id"],
                "rule": cite(ask_rule(a, ix), rule("lifecycle.yml", "asks"))}
    held = merge_held(out, ix, below)
    if held is not None:
        return held
    if i["start"] == "release" and not i["released"]:
        if i.get("drafting"):
            g = i["drafting"]
            return {"scenario": "planner", "tone": "", "head": "With the Planner", "since": g.get("at"),
                    "by": g.get("by"), "to": g.get("role") or g.get("name"),
                    "rule": rule("core/dispatch.py", "dispatch.draft")}
        w = i.get("draft_word") or {}
        if not i.get("draft") and (w.get("waiting") or w.get("verdict") == "proceed"):
            return {"scenario": "planner", "tone": "", "head": "Waits for the Planner", "since": w.get("at"),
                    "by": w.get("by"), "to": None, "rule": {**rule("people.yml", "roles.release"),
                                                             "rule": "command.draft"}}
        return {"scenario": "release", "tone": "warn", "head": "Waits for a release", "drafted": bool(i.get("draft")),
                "who": list(i["holders"] or policy.holders("release")),
                "rule": {**rule("people.yml", "roles.release"), "rule": "command.release"}}
    building = [r for k in [key, *below] for r in ix.runs.get(k, []) if r.closed is None]
    if building:
        r = building[-1]
        return {"scenario": "building", "tone": "", "head": "Building", "agent": r.data.get("agent"),
                "since": r.opened.isoformat(), "issue": next((k for k in [key, *below]
                                                              if r in ix.runs.get(k, [])), key),
                "rule": rule("core/metrics.py", "counted_runs")}
    return {"scenario": "state", "tone": "", "head": f"In {i['state'].replace('_', ' ')}", "assignee": i["assignee"],
            "rule": rule("lifecycle.yml", "states")}


def check_ask(a: dict, ix) -> bool:
    """Is the ask one the merge check posted for a change (its row's `change`)? Its line is the change's."""
    r = ix.rows.get(a["id"])
    return bool(r is not None and r.data.get("change"))


def ask_rule(a: dict, ix) -> str | None:
    r = ix.rows.get(a["id"])
    if r is None:
        return None
    found = CITED.search(str((r.data.get("shape") or {}).get("why") or ""))
    return found[1] if found else r.data.get("rule")


def merge_held(out: dict, ix, below: list[str]) -> dict | None:
    """A change of the issue or of a build under it that the merge check holds: the verdict the watch kept on its row
    (`judged`: pending or failed at its head), the ask it posted with whose word it waits for, and the rule it cites
    (an owner's path: sensitive.yml `go_paths`)."""
    keys = [out["key"], *below]
    for k in keys:
        for c in reversed(ix.changes.get(k, [])):
            j = c.data.get("judged") or {}
            if c.closed is not None or j.get("conclusion") not in ("pending", "failure"):
                continue
            ref = c.id.removeprefix("git:")
            ask = next((a for kk in keys for a in ix.asks.get(kk, [])
                        if a.closed is None and a.data.get("change") == ref), None)
            why = str(((ask.data.get("shape") or {}).get("why")) or "") if ask is not None else ""
            named = CITED.search(why)
            owner = j.get("why") == "steward" or bool(named and named[1].startswith("sensitive.go_paths"))
            return {"scenario": "merge_check", "tone": "warn", "head": "Held at the merge check", "change": ref,
                    "issue": k, "why": j.get("why"), "failed": j.get("conclusion") == "failure",
                    "needs": ask.data.get("needs") if ask is not None else None,
                    "who": asks.whom(ask.data) if ask is not None else [],
                    "owner": owner, "said": CITED.sub("", why.split("\n", 1)[0]).strip() if why else "",
                    "since": j.get("since"), "rule": cite(named[1] if named else None, why_rule(j.get("why")))}
    return None


WHY_RULES = {"go": ("classes.yml", "merge"), "steward": ("sensitive.yml", "go_paths"),
             "consent": ("classes.yml", "consent_scope"), "review": ("lifecycle.yml", "review"),
             "changes": ("lifecycle.yml", "review"), "rounds": ("classes.yml", "review_rounds"),
             "hold": ("lifecycle.yml", "hold.lifted_by"), "box": ("core/gate.py", "box"),
             **{w: ("lifecycle.yml", "waits.merge") for w in WAIT_MERGE}}     # the merge waits' verdicts


def why_rule(why: str | None) -> dict:
    return rule(*WHY_RULES.get(why or "", ("core/gate.py", "merge_check")))


def node(n: dict, ix, ledger: Ledger, policy: PolicySet, today: str = "") -> dict:
    """What a node of the tree says beside its name, and the rule that sets it: this, building, waits on a key, done;
    an ask's state; a review passed or changes; a pull request's state; a step that waits, what for ("waits: after
    WX-12", core.steps `waiting` at `today`, an instant or YYYY-MM-DD, the clock's when "")."""
    if n["kind"] == "project":
        return {"says": "", "rule": rule("playbooks.yml", "projects")}
    if n["kind"] == "ask":
        r = ix.rows.get(n["key"])
        return {"says": "open" if n["open"] else n["state"].replace("_", " "),
                "who": asks.whom(r.data) if r is not None else [],
                "rule": cite(ask_rule({"id": n["key"]}, ix), rule("lifecycle.yml", "asks")) if r is not None
                else rule("lifecycle.yml", "asks")}
    if n["kind"] == "review":
        return {"says": "passed" if n["state"] == "pass" else "changes", "rule": rule("lifecycle.yml", "review")}
    if n["kind"] == "change":
        c = ix.rows.get(f"git:{n['key']}")
        j = (c.data.get("judged") or {}) if c is not None else {}
        says = c.outcome if c is not None and c.outcome else \
            {"success": "passes", "pending": "held", "failure": "fails"}.get(j.get("conclusion") or "", n["state"])
        ask = next((a for a in ix.rows.values() if a.kind == "ask" and a.closed is None
                    and a.data.get("change") == n["key"]), None) if j and c.closed is None else None
        named = ask_rule({"id": ask.id}, ix) if ask is not None else None
        return {"says": says, "rule": cite(named, why_rule(j.get("why"))) if j else rule("lifecycle.yml", "changes")}
    r = ix.get(n["key"])
    if r is None:
        return {"says": n["state"], "rule": rule("lifecycle.yml", "states")}
    if r.closed is not None:
        return {"says": r.outcome or r.state, "rule": rule("lifecycle.yml", "states")}
    if r.kind == "step":
        from mandately.core import checks, steps     # core.steps reads core.engine, which reads more: read at the call
        words = steps.waiting(r, policy, ledger, today or checks.instant(datetime.now(timezone.utc)))
        return {"says": f"waits: {words}", "rule": rule("lifecycle.yml", "waits.holds")} if words else \
            {"says": r.state.replace("_", " "), "rule": rule("lifecycle.yml", "states")}
    after = str((r.data.get("metadata") or {}).get(selection.marks_of(policy)["after"]) or "")
    waits = [a.strip().upper() for a in re.split(r"[,\s]+", after) if a.strip()]
    open_ = [a for a in waits if (ix.get(a) is None or ix.get(a).closed is None)]
    if open_:
        return {"says": f"waits on {open_[0]}", "after": open_[0], "rule": rule("lifecycle.yml", "waits.after")}
    if any(x.closed is None for x in ix.runs.get(n["key"], [])):
        return {"says": "building", "rule": rule("core/metrics.py", "counted_runs")}
    return {"says": r.state.replace("_", " "), "rule": rule("lifecycle.yml", "states")}
