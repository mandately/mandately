# SPDX-License-Identifier: BUSL-1.1
"""Now > Issue page on the stack's page (STK-3715; UI3, UI10, UI11 and UI16 in the operating company's
docs/operating-company-runbook/11_ui_gaps.md, the canvas's AppIssue): one issue as the ledger holds it, read by index
(core.reads `Keeper.part`, `read_lineage`) in the request, as of that moment, never counted here.

`data(policy, part, key, now, live)` is core.issues `page` (the lineage as one tree, the asks, the words, the
Planner's draft and its confirmation, the consent as it binds, runs and cost, reviews, the pull requests and the
timeline) with what the canvas draws on top of it:

- stands: one line for what holds the issue (the page's Now, core.stands `stands`), the first that stands of: shipped on
  a train (core.shipper, its live check's results, ship.yml `smoke`), closed, a hold (core.engine `held`), an ask that
  waits for a person, the release it waits for (with the Planner since a person's `draft`, core.dispatch `drafts`; its
  draft waiting for a person who may release, `plan.drafted`; or no draft), a change held at the merge check (the
  watch's verdict kept on the change's row, core.watch `_judged`, and the ask it posted, naming whose word it waits for:
  an owner's path is sensitive.yml `go_paths`), work under way (an agent's open run), else its state;
- the class as it starts and merges (classes.yml `start` and `merge`), the phase it is in (core.phases `where`), and
  spend as core.spend keeps it: the consent's `spend:` line as written, and each budget's `task` cap with whether this
  issue passed it, and the month to date against the month's cap, its pace and warn share (`_spend`);
- runs and cost per agent (core.metrics `counted_runs`, `run_tokens`), and the review steps: the Reviewer's last
  review, the merge check's verdict and the last `go`;
- each node of the tree with what it says (this, building, waits on a key, to you, passed) and the rule that sets it
  (core.stands `node`).

Every row names the rule that decides it, with its file (core.stands `rule`, UI31); a verdict's own rule
(`classes.B.merge@<ver>`) is cited by its file and key (core.stands `cite`). Nothing here writes.

Its calls (cli/page.py), the issue page (STK-2980, UI3; the canvas's AppIssue, STK-3715): `/api/issue?key=WX-7` is one
issue as the ledger holds it (`data` over core.issues `page`, read by index as of now): its lineage as one tree with
what each node says, its open asks with their replies, its words, runs and cost per agent, reviews and pull requests
with where a `go` counts, what holds it now (`now`), its class, phase and spend, the minutes people spent on it, and its
timeline, every row with its rule and file; and `wish`, the issue's description as the board gives it to the signed-in
person's own token (None when it gives nothing, STK-3105). `/api/trail?key=WX-7` is the ledger's part with every row and
transition of its lineage, each with its link in the hash chain, for the page's Export the trail. An ask is answered in
place through `/api/word`, as any word. The Planner's form on it (STK-3073, UI11): `/api/confirm` takes a person's
confirmation of the request's draft, as drafted or as they edited it, and keeps it on the ledger as their word
(core.plans `confirmation`): `release`, their consent block and their values, recorded on the watch's next pass like the
same comment on the board. Only a person who may release confirms; a refusal names who may.

For a change here: the issue page (core/issues.py, this module, admin/issue.js) reads one issue and its lineage from the
ledger, and exports its trail; this module adds what the canvas's AppIssue draws on top of core.issues `page` (Now as
`stands`, the class's start and merge, the phase, spend against its cap, runs per agent, the review steps, and each
row's rule with its file), read by index in the request (`Keeper.part`), with the trains and deploys beside it for
core.phases `where` (STK-3715). Its five AppIssue scenarios (waits for a release, with the Planner, held at the merge
check on an owner's path, shipped, read only) are `make_issues` (tests/test_reads.py), after `make_trains`' first,
served by the `issues` fixture (tests/screens/test_issue.py).

What the commands and the engine know of the issue (STK-4496, section 2 rows 2.11, 2.94, 2.96, 2.98, 2.100 and 2.107
to 2.112) is `_readings`, from its row and transitions in the part, each with its rule and file: What an agent hears is
core.brief `facts` and `brief_text` over the part with the plans' paid steps beside it (`_Lineage`), so its words are
`mand brief`'s; the plan's planners and the review rounds' roles read the register `data` is given. The ledger
`make_issues` writes holds none of the rarer facts (a take, a land, a close on landing, a missed start), so the
`known` fixture adds WX-90, WX-91 and WX-92 as each module keeps them (`_known`), with `released_with_parent` on.
"""
from __future__ import annotations

import functools
import re
from datetime import datetime
from http import HTTPStatus

from mandately.cli import page
from mandately.cli.common import agent_roles, ask_state, by_role as _by_role, renamed_in
from mandately.core import (checks, closing, engine, environment, intake, lander, phases, plans, playbooks, reads,
                            selection, ship_reads, spend, stands, starts, twins)
from mandately.core import brief as core_brief
from mandately.core import issues as core_issues
from mandately.core.ledger import Ledger, Row
from mandately.core.policy import PolicySet
from mandately.core.stands import cite, rule
from mandately.evidence import chain

ISSUE_KINDS = ("request", "item", "step", "host")       # the tree's nodes that are issues of their own


def data(policy: PolicySet, part: Ledger, key: str, now: datetime, live: Ledger | None = None,
         register: list | None = None) -> dict:
    """The issue page for `key` (above), from `part`, the ledger's part its lineage holds; `live`, the ledger itself,
    for the trains and the plans' paid steps (a few rows the lineage does not index); `register`, the roles, for who
    may plan and review. core.issues NotRead when the ledger holds no such issue."""
    out = core_issues.page(policy, part, key, now)
    key = out["key"]
    row = part.get(f"board:{key}")
    ix = core_issues._Index(part)
    below = _below(out["tree"], key)
    ships = [r for r in (live or part).rows(kind="ship")] if live is not None else []
    train = _train(ships, live, {key, *_above(ix, row)})
    out.update(as_of=now.isoformat(), reading=False, train=train,
               klass=_klass(out["issue"], policy), phase=_phase(row, policy, _Lineage.of(part, ships), now),
               spend=_spend(out, policy, part, now), agents=_agents(out["runs"]),
               rules=_rules(out["issue"], policy), work_class=_work_class(row, policy))
    ts = [t for t in part.transitions(row.id) if not chain.is_erasure(t)] if row is not None else []
    if row is not None:                         # what the commands and the engine know of it (STK-4496)
        out.update(_readings(out, row, ts, ix, policy, part, live, register or []))
    held_by = engine.held([row.id], part, policy) if row is not None else None
    out["stands"] = stands.stands(out, ix, below, policy, held_by)
    out["steps"] = _steps(out, policy)
    for n in out["tree"]:
        n.update(stands.node(n, ix, part, policy, checks.instant(now)))
    for c in out["form"]["classes"]:                # how each class the form offers starts and merges
        k = policy.classes.get(c["key"])
        if k is not None:
            c.update(start=k.start, merge=k.merge, reach=k.reach)
    for a in out["asks"]:
        a["rule"] = cite(stands.ask_rule(a, ix), rule("lifecycle.yml", "asks"))
        r = part.get(a["id"])
        a["status"] = ask_state(r) if r is not None else None   # each state with its rule (2.86)
    for k in below:                 # the builds' pull requests, each linked to the build it names
        for c in ix.changes.get(k, []):
            if all(x["id"] != c.id for x in out["changes"]):
                ts = [t for t in part.transitions(c.id) if not chain.is_erasure(t)]
                out["changes"].append({**core_issues._change(c, k, ts), "on": k})
    for c in out["changes"]:
        c.setdefault("on", key)
        c["rule"] = cite((c.get("verdict") or {}).get("rule"), rule("lifecycle.yml", "changes"))
    for line in [*out["timeline"]["here"], *out["timeline"]["lineage"]]:
        line["cite"] = cite(line.get("rule"))
    return out


NAMED = ("by", "filed_by", "asked_by", "said_by", "assignee", "who")     # a person's id, said by name
SAID = ("what", "reason")                                                   # sentences that name a person by id
COMPARED = ("who", "holders")               # the lists of ids the page compares with the signed-in person's
ACTS = ("agent", "asked_by", "by", "filed_by", "assignee", "who", "to")     # who acts: an agent by its role (`by_role`)


def renamed(out: dict, names: dict[str, str]) -> dict:
    """The issue page as read (`data`), with each person by name where `names` (people.yml's id or an email -> the
    name the board gives, cli/common.py `renamed_in`) has one: who filed it, said a word, drafted, confirmed or holds
    it, and each sentence of its timeline. The lists the page compares with the signed-in person's id (an ask's `who`,
    the holders of `release`) keep their ids, with `names` beside them for the page to say each by name."""
    found = renamed_in(out, names, keys=NAMED, texts=SAID)
    nodes = [out.get("issue") or {}, out.get("form") or {}, out.get("stands") or {}, *(out.get("tree") or []),
             *(out.get("asks") or []), *(out.get("changes") or [])]
    ids = {p for n in nodes for k in COMPARED if isinstance(n.get(k), list) for p in n[k]}
    found["names"] = {p: names[p] for p in sorted(ids) if names.get(p)}
    return found


def by_role(out: dict, policy: PolicySet, register: list | None, part: Ledger | None = None) -> dict:
    """The issue page as read (`data`), with each agent that acts on it by its role, as Starting names it (cli/common.py
    `agent_roles`, over the register and what dispatch gave out in `part`): who asked, ran, builds, reviewed, drafted,
    holds it, and each line of its timeline; a review kept under the agent's board name too. A person keeps their id
    for `renamed`, and an agent no role names keeps its own."""
    roles = agent_roles(policy, register, part.rows() if part is not None else ())
    for rv in (out.get("reviews") or {}).get("items") or []:
        if rv.get("name") and roles.get(policy.person(str(rv.get("by") or ""))):
            roles.setdefault(rv["name"], roles[policy.person(str(rv["by"]))])
    draft = (out.get("issue") or {}).get("draft")
    if isinstance(draft, dict) and roles.get(policy.person(str(draft.get("by") or ""))):
        draft["name"] = roles[policy.person(str(draft["by"]))]
    return _by_role(out, policy, roles, ACTS)


def _below(tree: list[dict], key: str) -> list[str]:
    """The issues under `key` in the tree, every level down."""
    at = next((i for i, n in enumerate(tree) if n.get("here")), None)
    if at is None:
        return []
    out = []
    for n in tree[at + 1:]:
        if n["level"] <= tree[at]["level"]:
            break
        if n["kind"] in ISSUE_KINDS:
            out.append(n["key"])
    return out


def _above(ix, row: Row | None) -> list[str]:
    return ix.top(row)[1] if row is not None else []


class _Lineage(reads.Part):
    """The issue's part of the ledger with every ship row beside it (trains and deploys), for core.phases `where`, which
    reads them: it keeps what it derives once, as a snapshot does, and reads a row's transitions it does not hold from
    the ledger."""
    memo = reads.Snapshot.memo

    @classmethod
    def of(cls, part: Ledger, ships: list[Row]) -> Ledger:
        if not isinstance(part, reads.Part):
            return part                         # the whole ledger: it holds the ship rows itself
        pad = type(next((k for _, k in part._order.values()), 0))()     # the store's order: rowid or id
        rows, order = dict(part._rows), dict(part._order)
        for r in ships:
            rows.setdefault(r.id, r)
            order.setdefault(r.id, (r.opened, pad))
        return cls(rows, order, part._by_row, part.live, part.given)

    def transitions(self, row_id=None, since=None):
        if row_id and row_id not in self._by_row and self.live is not None:
            return self.live.transitions(row_id, since)
        return super().transitions(row_id, since)


def _train(ships: list[Row], ledger: Ledger | None, keys: set[str]) -> dict | None:
    """The latest train that carries the issue or a request above it (its `train_members`, or the issue its `ship` was
    said on), as Work > Ships draws it (core.ship_reads `train`): its number, state, time and live check."""
    rows = sorted((r for r in ships if r.data.get("via") == "train"), key=lambda r: (r.opened, r.id))
    mine = [(i + 1, r) for i, r in enumerate(rows)
            if keys & {str(k).upper() for k in [*((r.data.get("metadata") or {}).get("train_members") or []),
                                                (r.data.get("word") or {}).get("issue")] if k}]
    if not mine:
        return None
    n, r = mine[-1]
    t = ship_reads.train(r, n, list(ledger.transitions(r.id)), ledger)
    live = [c for p in t["places"] for s in p["steps"] if s["step"] == "Live check" for c in s["checks"]]
    return {"n": n, "state": t["state"], "at": t["at"], "changes": t["changes"],
            "smoke": {"passed": sum(1 for c in live if c["result"] == "passed"), "of": len(live)},
            "rule": t["rule"], "smoke_rule": rule("ship.yml", "smoke")}


def _klass(issue: dict, policy: PolicySet) -> dict | None:
    """The issue's class as it starts and merges (classes.yml), each with its key."""
    c = issue.get("class")
    k = policy.classes.get(c["key"]) if c else None
    if k is None:
        return None
    return {"key": c["key"], "name": k.name, "start": k.start, "merge": k.merge,
            "reach": k.reach, "rule": rule("classes.yml", f"classes.{c['key']}"),
            "read": c.get("read")}


def _work_class(row: Row | None, policy: PolicySet) -> dict | None:
    """`class <name>` on the issue (core.commands, core.engine `_take_class`): the classes of work classes.yml
    `work_classes` names, to pick one from, and the one the issue has now (its metadata `class`, core.selection
    `CLASS_KEY`), with who set it by a word and when (`class_word`). None while the rules name no class of work, as the
    engine then refuses the word."""
    if not policy.work_classes or row is None:
        return None
    word = row.data.get("class_word") or {}
    now = (row.data.get("metadata") or {}).get(selection.CLASS_KEY)
    return {"choices": list(policy.work_classes), "now": now if now in policy.work_classes else None,
            "by": word.get("by") if word.get("class") == now else None,
            "at": word.get("at") if word.get("class") == now else None,
            "rule": rule("classes.yml", "work_classes"), "right": policy.right("class"),
            "right_rule": {**rule("people.yml", f"roles.{policy.right('class')}"), "rule": "command.class"}}


def _phase(row: Row | None, policy: PolicySet, ledger: Ledger, now: datetime) -> dict | None:
    """Where the issue is in its playbook's phases (core.phases `where`), or None where it names no playbook."""
    if row is None:
        return None
    w = phases.where(row, policy, ledger, now)
    if w is None:
        return None
    return {"playbook": w.playbook, "now": w.now, "closed": w.closed,
            "steps": [{"name": s.name, "state": s.state} for s in w.steps],
            "rule": rule("playbooks.yml", f"playbooks.{w.playbook}.phases")}


def _spend(out: dict, policy: PolicySet, ledger: Ledger, now: datetime) -> dict:
    """The issue's spend as core.spend keeps it, never derived here: the consent's `spend:` line as written (core.consent
    keeps it for people; nothing enforces it), and for each budget of prices.yml `caps` (a pot apart) its reading this
    month (core.spend `read`, the row `spend:<budget>:<month>`): the `task` cap and whether this issue's own runs that
    the budget counts passed it (`tasks_over`, as that reading's day left it), and the month to date against the month's
    cap, its pace and its `warn` share, which is the month's alone. Before the month's first reading, the caps as
    prices.yml sets them, with no reading."""
    i, key = out["issue"], out["key"]
    lines = [*(i["consent"].get("other") or []), *(((i.get("draft") or {}).get("lines")) or [])]
    month = f"{spend.month_of(now)[0]:%Y-%m}"
    budgets = []
    for name, spec in policy.caps.items():
        if spend.is_pot(spec):
            continue                            # a pot counts the paid steps approved from it, never a run
        r = ledger.get(spend.row_id(name, month))
        d = r.data if r is not None else {}
        over = next((t for t in d.get("tasks_over") or [] if str(t.get("issue") or "").upper() == key), None)
        budgets.append({"budget": name, "read": r is not None, "day": d.get("day"), "state": r.state if r else None,
                        "task_cap": d.get("task_cap") if r is not None else spec.get("task"),
                        "over": {k: over.get(k) for k in ("cost", "runs", "unpriced")} if over else None,
                        "mtd": d.get("mtd"), "pace": d.get("pace"),
                        "cap": d.get("cap") if r is not None else spec.get("month"),
                        "warn": d.get("warn") if r is not None else spec.get("warn"),
                        "task_rule": rule("prices.yml", f"caps.{name}.task"),
                        "month_rule": rule("prices.yml", f"caps.{name}.month")})
    return {"said": next((str(b) for k, b in lines if k == "spend"), None), "currency": policy.currency,
            "said_rule": rule(f"{key} ## Consent", "spend"), "budgets": budgets,
            "rule": rule("prices.yml", "caps")}


def _agents(runs: dict) -> list[dict]:
    """Runs and cost per agent, the dearest first; a run woken only by a word is not counted."""
    by: dict[str, dict] = {}
    for r in runs["items"]:
        if r["woken_by_word"]:
            continue
        a = by.setdefault(str(r["agent"] or "an agent"), {"agent": str(r["agent"] or "an agent"), "runs": 0,
                                                           "cost": None, "minutes": 0.0})
        a["runs"] += 1
        a["minutes"] = round(a["minutes"] + float(r["minutes"] or 0), 1)
        if r["cost"] is not None:
            a["cost"] = round((a["cost"] or 0) + r["cost"], 6)
    return sorted(by.values(), key=lambda a: (-(a["cost"] or 0), -a["runs"], a["agent"]))


def _steps(out: dict, policy: PolicySet) -> list[dict]:
    """The steps a change of the issue passes, as the board draws them: the Reviewer's last review, the merge check's
    verdict on its latest change (or on a build's change it holds, as Now says), and the last `go`."""
    rv = out["reviews"]["items"][-1] if out["reviews"]["items"] else None
    ch = out["changes"][-1] if out["changes"] else None
    held = out["stands"] if out["stands"]["scenario"] == "merge_check" else None     # a build's change the check holds
    go = out["words"]["last"].get("go")
    k = (out.get("klass") or {}).get("key") or ((out["issue"].get("class") or {}).get("key"))
    merge = rule("classes.yml", f"classes.{k}.merge") if k else rule("classes.yml", "default")
    return [{"step": "Reviewer", "state": ("passed" if rv["word"] == "pass" else "changes") if rv else "none",
             "by": (rv.get("name") or rv.get("by")) if rv else None, "sha": (rv.get("sha") or "")[:7] if rv else None,
             "at": rv["at"] if rv else None, "rule": rule("lifecycle.yml", "review")},
            {"step": "Merge check", "state": ("failed" if held["failed"] else "waits") if held else _verdict(ch),
             "change": held["change"] if held else ch["ref"] if ch else None,
             "at": held["since"] if held else (ch.get("verdict") or {}).get("at") if ch else None,
             "rule": held["rule"] if held else cite((ch.get("verdict") or {}).get("rule"), merge) if ch else merge},
            {"step": "Go", "state": "said" if go else "none", "by": go["by"] if go else None,
             "at": go["at"] if go else None, "rule": rule("people.yml", "roles.go")}]


def _verdict(ch: dict | None) -> str:
    if ch is None:
        return "none"
    if ch.get("outcome") == "merged":
        return "merged"
    v = (ch.get("verdict") or {}).get("verdict")
    return {"proceed": "passed", "ask": "waits", "refuse": "failed"}.get(v or "", "none")


def _rules(issue: dict, policy: PolicySet) -> dict:
    """The rules the draft's rows and the words read, by file and key."""
    k = (issue.get("class") or {}).get("key")
    return {"playbook": rule("playbooks.yml", "playbooks"), "kind": rule("core/playbooks.py", "KINDS"),
            "class": rule("classes.yml", f"classes.{k}" if k else "default"),
            "scope": rule("sensitive.yml", "go_paths"), "keys": rule("keys.yml", "keys"),
            "done": {**rule("core/plans.py", "plan.drafted"), "rule": "plan.drafted"},
            "release": {**rule("people.yml", "roles.release"), "rule": "command.release"},
            "draft": {**rule("people.yml", "roles.release"), "rule": "command.draft"},
            "consent": rule("classes.yml", "consent_with_parent"), "timeline": rule("core/issues.py", "timeline"),
            "trail": rule("evidence/chain.py", "chain"), "runs": rule("core/metrics.py", "counted_runs"),
            "oversight": rule("core/metrics.py", "OVERSIGHT_CAPS"), "kind_of": rule("core/intake.py", "route"),
            "wish": rule("connections.yml", "board"), "words": rule("people.yml", "roles"),
            "go_counts": rule("core/gate.py", "counted"), "versions": rule("core/skills.py", "skill_versions")}


# --- what the commands and the engine know of it (STK-4496; section 2 rows 2.11, 2.94, 2.96, 2.98, 2.100, 2.107 to 2.112)
def _readings(out: dict, row: Row, ts: list, ix, policy: PolicySet, part: Ledger, live: Ledger | None,
              register: list) -> dict:
    """The rows the terminal and the engine hold for the issue, each from the ledger and with its rule and file: what
    an agent hears (`hears`), the consent as read (`consent_read`), the plan (`plan`), kind and playbook (`typed`),
    checked starts (`starts`), host-session work (`host`), `after` (`after`), close on landing (`closing`), the landing
    (`landing`) and the review rounds (`rounds`). The runs' versions are core.issues' (`runs`)."""
    key = out["key"]
    return {"hears": _hears(key, row, policy, part, live), "consent_read": _consent_read(row, ts, policy, part),
            "plan": _plan(key, row, ix, policy, register), "typed": _typed(out["issue"], row, ts, policy),
            "starts": _starts(row, ts), "host": _host(key, row, ix, ts, policy, part),
            "after": _after(row, ix, ts, policy), "closing": _closing(row, ts),
            "landing": _landing(key, row, ix, ts, part), "rounds": _rounds(key, row, ix, ts, policy, part, register)}


def _at(t) -> str:
    return t.at.isoformat()


def _lines(ts: list, rules: tuple, by: str | None = None) -> list[dict]:
    """The transitions under `rules`, oldest first: when, what the engine said and its rule, named in `by`, the module
    that records it, where its name does not say it (`close.landed` is core/closing.py's)."""
    return [{"at": _at(t), "said": t.reason or "", "by": t.actor,
             "rule": {**rule(by, name), "rule": name} if by else cite(t.rule)} for t in ts
            if (name := t.rule.split("@", 1)[0]) in rules]


def _hears(key: str, row: Row, policy: PolicySet, part: Ledger, live: Ledger | None) -> dict:
    """What an agent hears (2.11): the brief as the `brief` tool and `mand brief` give it (core.brief `facts`,
    `brief_text`), over the watch's ledger: the lineage, with the plans' paid steps, which it does not index."""
    led = _Lineage.of(part, reads.named(live, spend.POT)) if live is not None else part
    return {**core_brief.facts(key, row, policy, led), "words": core_brief.brief_text(key, None, row, policy, led),
            "rule": rule("core/tools.py", "brief"), "words_rule": rule("core/brief.py", "brief_text")}


def _consent_read(row: Row, ts: list, policy: PolicySet, ledger: Ledger) -> dict:
    """The consent as read (2.94): the description's `## Consent` block as the watch read it (it stands as read once the
    work was released or started, core.engine `_take_consent`), the blocks a person who may release posted since, and
    what its filing lacked, each time the filing check read it (core.intake `incomplete`) and what it lacks now."""
    c = row.consent or {}
    fixed = engine.started_at(row.id, policy, ledger)
    check = row.data.get(intake.CHECKED) or {}
    k = (row.data.get("route") or {}).get("klass") or row.impact or policy.default_class
    return {"block": c.get("description"), "fixed": fixed.isoformat() if fixed else None,
            "comments": [{"by": x.get("by"), "at": x.get("at"), "text": x.get("text")} for x in c.get("comments") or []],
            "filing": _lines(ts, (intake.INCOMPLETE,), "core/intake.py"), "checked": bool(check), "lacks": list(check.get("parts") or []),
            "parent": row.data.get("parent") if policy.consent_with_parent else None,
            "rule": rule("core/consent.py", "of_row"), "filing_rule": rule("selection.yml", "filing"),
            "needs_rule": rule("classes.yml", f"classes.{k}.consent"),
            "parent_rule": rule("classes.yml", "consent_with_parent")}


def _plan(key: str, row: Row, ix, policy: PolicySet, register: list) -> dict:
    """The plan (2.96): its items in order with their state, the place of an item in its request's plan, the roles
    that may plan (roles/*.md `may: plan`) and the three checks every plan change runs, with what each found open on
    this issue (core.checks, playbooks.yml `checks`)."""
    def item(i: dict) -> dict:
        r = ix.get(str(i.get("key") or "").upper())
        return {**{k: i.get(k) for k in ("key", "title", "role", "order", "after")},
                "state": r.state if r is not None else None, "closed": r is not None and r.closed is not None}
    parent = ix.get(str(row.data.get("parent") or "").upper())
    mine = [i for i in (parent.data.get("plan") or []) if str(i.get("key") or "").upper() == key] if parent else []
    rows = list(policy.playbooks.checks if policy.playbooks else playbooks.PLAN_CHECKS)
    found = [f for f in (row.data.get(checks.OPEN) or {}).values() if isinstance(f, dict)]
    return {"items": [item(i) for i in row.data.get("plan") or []],
            "of": {"request": parent.id.removeprefix("board:"), "order": mine[0].get("order"),
                   "items": len(parent.data.get("plan") or [])} if mine else None,
            "planners": [{"role": r.name, "agent": r.agent} for r in register if "plan" in r.may],
            "checks": [{"check": c, "why": next((str(x.get("why") or "") for x in rows
                                                 if x.get("then") == playbooks.CHECK_ASKS[c]), ""),
                        "found": [str(f.get("found") or "") for f in found if f.get("check") == c]}
                       for c in playbooks.CHECKS],
            "rule": rule("core/plans.py", "items"), "planners_rule": rule("roles/*.md", "may"),
            "checks_rule": rule("playbooks.yml", "checks")}


def _typed(issue: dict, row: Row, ts: list, policy: PolicySet) -> dict:
    """Kind and playbook (2.98): each with where it was read (a person's confirmation of the Planner's draft, the
    board's mark, the default pack's or Mandately's own default) and a re-typed item's history (`kinds.retyped`,
    `playbooks.changed`)."""
    done = plans.confirmed(row) or {}
    marks = policy.playbooks.marks if policy.playbooks else playbooks.MARKS

    def where(field: str, key: str, mark: str) -> dict:
        if done.get(field):
            return {"from": "confirmed", "rule": rule("core/plans.py", "confirmation")}
        if row.data.get(key):
            return {"from": "board", "rule": rule("playbooks.yml", f"marks.{mark}"), "mark": marks.get(mark)}
        if field == "playbook" and issue.get("playbook"):
            return {"from": "default", "rule": rule("playbooks.yml", "default")}
        return {"from": "none", "rule": rule("core/playbooks.py", "NOT_TYPED")}
    return {"kind": {"value": issue.get("work_kind"), **where("kind", "work_kind", "kind")},
            "playbook": {"value": issue.get("playbook"), **where("playbook", "playbook", "playbook")},
            "history": _lines(ts, ("kinds.retyped", "playbooks.changed"), "core/engine.py")}


def _starts(row: Row, ts: list) -> dict:
    """Checked starts (2.107): each run of an agent the issue waits for, given it or mentioned by an agent, and each
    that started none (core.starts, lifecycle.yml `run.starts`); a likely twin named at its admission (core.twins);
    and its plan's environment, read against lifecycle.yml `test_command` (core.environment)."""
    tw = row.data.get(twins.KEY) or {}
    notes = row.data.get(environment.NOTES) or {}
    return {"waiting": [{"agent": a, "name": e.get("name"), "via": e.get("via"), "since": e.get("since"),
                         "missed": e.get("missed"), "tries": starts.tries(e)}
                        for a, e in sorted((row.data.get(starts.KEY) or {}).items(), key=lambda x: x[1].get("since"))],
            "missed": _lines(ts, (starts.NONE, starts.RETRIED), "core/starts.py"),
            "twins": {"keys": list(tw.get("keys") or []), "at": tw.get("at")} if tw.get("keys") else None,
            "environment": [str(x) for x in row.data.get(environment.KEY) or []],
            "notes": [str(n.get("text") or "") for n in notes.get("notes") or [] if isinstance(n, dict)],
            "rule": rule("lifecycle.yml", "run.starts"), "twins_rule": rule("core/twins.py", "TITLE_RATIO"),
            "environment_rule": rule("lifecycle.yml", "test_command")}


def _host(key: str, row: Row, ix, ts: list, policy: PolicySet, ledger: Ledger) -> dict:
    """Host-session work (2.108): a person's take, which starts it (core.engine `TAKEN`, lifecycle.yml `hosts.note`),
    and the issues under it the take covers (classes.yml `released_with_parent`); on an issue under host-session work,
    the take that covers it. A take covers what a release of the issue would (core.engine `_released_in`): every issue
    under it with classes.yml `released_with_parent`, else its plan's items that serve an outcome item."""
    def take(r: Row) -> dict | None:
        t = next((t for t in reversed(list(ledger.transitions(r.id)) if r is not row else ts)
                  if t.rule == engine.TAKEN and t.verdict == "proceed"), None)
        return {"by": t.actor, "at": _at(t)} if t is not None else None
    host = (row.data.get("route") or {}).get("kind") == "host" or policy.is_host(row.data)
    covers = [c.id.removeprefix("board:") for c in ix.under.get(key, [])
              if host and row.id in engine._released_in(c.id, None, policy, ledger)]
    by = None
    for rid in ([] if host else engine.lineage(row.id, row.data.get("parent"), ledger)[1:]):
        up = ix.rows.get(rid) or ledger.get(rid)
        if up is not None and ((up.data.get("route") or {}).get("kind") == "host" or policy.is_host(up.data)):
            got = take(up)
            if got and rid in engine._released_in(row.id, None, policy, ledger):
                by = {**got, "issue": rid.removeprefix("board:")}
            break
    return {"host": host, "take": take(row) if host else None, "covers": covers, "covered_by": by,
            "rule": rule("lifecycle.yml", "hosts.note"),
            "covers_rule": rule("classes.yml", "released_with_parent") if policy.released_with_parent
            else rule("core/checks.py", "with_request")}


def _after(row: Row, ix, ts: list, policy: PolicySet) -> dict:
    """`after` (2.109): each issue it names with its state, what lifts it (lifecycle.yml `reactions.after`: once each
    closed, its holder is woken, `after.lifted`), and a date in it, which holds nothing (core.checks `dates_of`; Overview
    names it, core.health `dated_after`)."""
    said = checks.after_of(row, policy)
    named = list(dict.fromkeys(k.upper() for k in checks.ISSUE.findall(said.upper())))
    return {"said": said or None,
            "names": [{"key": k, "state": r.state if (r := ix.get(k)) is not None else None,
                       "closed": r is not None and r.closed is not None, "read": r is not None} for k in named],
            "dates": checks.dates_of(row, policy), "lifted": _lines(ts, ("after.lifted",), "core/reactions.py"),
            "rule": rule("lifecycle.yml", "waits.holds"), "lift_rule": rule("lifecycle.yml", "reactions.after"),
            "dates_rule": rule("core/health.py", "dated_after")}


def _closing(row: Row, ts: list) -> dict:
    """Close on landing (2.110): the pass that closed it, an item on its change's merge (`close.landed`) or a request
    after its last item (`close.items`); while it is open, what holds its close (`close.held`, lifecycle.yml
    `landing.holds`)."""
    closed = _lines(ts, (closing.ITEM, closing.REQUEST), "core/closing.py")
    held = _lines(ts, (closing.HELD,), "core/closing.py")
    return {"closed_by": closed[-1] if closed and row.closed is not None else None,
            "held": held[-1] if held and row.closed is None else None,
            "merged": _lines(ts, (closing.MERGED,), "core/closing.py"),
            "rule": rule("core/closing.py", "due"), "holds_rule": rule("lifecycle.yml", "landing.holds")}


def _landing(key: str, row: Row, ix, ts: list, ledger: Ledger) -> dict:
    """The landing (2.111): for an agent that may not push, each commit the Reviewer passed that the Lander pushed
    unchanged to `land/<issue>`, with the pull request it opened or moved (core.lander), and each commit it did not
    land, with why (`lander.refused`, `lander.unfound`, `lander.unpermitted`)."""
    out = []
    for c in ix.changes.get(key, []):
        made = c.data.get("landed_for") or {}
        if not made:
            continue
        how = next((t for t in reversed(list(ledger.transitions(c.id))) if t.rule.startswith(f"{lander.RULE}.")), None)
        out.append({"change": c.id.removeprefix("git:"), "head": made.get("head"), "branch": made.get("branch"),
                    "from": made.get("from"), "at": made.get("at"), "said": how.reason if how is not None else "",
                    "rule": cite(how.rule if how is not None else None, rule("core/lander.py", "lander.opened"))})
    return {"lands": out, "refused": _lines(ts, tuple(f"{lander.RULE}.{w}" for w in ("refused", "unfound", "unpermitted")),
                                            "core/lander.py"),
            "rule": rule("core/lander.py", "lander.opened"), "zone_rule": rule("zones.yml", "push")}


def _rounds(key: str, row: Row, ix, ts: list, policy: PolicySet, ledger: Ledger, register: list) -> list[dict]:
    """The review rounds (2.112): each review state its change passes, in order (core.engine `review_steps`), with the
    roles whose review counts there, the rounds of changes it sent back against its cap, and the round past the cap
    that waits for a person (core.engine `over_rounds`)."""
    k = policy.classes.get(row.impact or policy.default_class)
    kind = "build" if row.kind == "build" else "request"
    kept = row.data.get("reviews") or []
    acted = engine.acted(ix.runs.get(key, []), ts, policy)
    reviews = [r.name for r in register if "review" in r.may]
    out = []
    for st in engine.review_steps(key, k, policy, ledger):
        mine = [r for r in kept if engine.step_of(r, kind, policy).state == st.state]
        out.append({"state": st.state, "by": list(st.by) or reviews, "rounds": len(engine.rounds(mine, acted)),
                    "cap": st.rounds, "over": engine.over_rounds(key, policy, ledger, step=st),
                    "rule": rule("lifecycle.yml", f"states.{st.state}.review.rounds")
                    if st.state and st.rounds != policy.review_rounds else rule("classes.yml", "review_rounds"),
                    "by_rule": rule("lifecycle.yml", f"states.{st.state}.review.by") if st.by
                    else rule("people.yml", "review_by")})
    return out


# --- the page's calls (cli/page.py) ------------------------------------------------------------------------------------
HISTORY = ("timeline", "timeline_gap")   # What happened: the issue's history, a read of its own (STK-5472)
TRAIL = "/api/trail?"                   # an issue's trail is kept by its own address, so the push names it


def _read(call, trail: bool = False, history: bool = False) -> dict:
    """GET /api/issue?key=WX-7: one issue as the ledger holds it (`data`, over core.issues `page`), read by index as of
    now, but its history. GET /api/issue-history?key=WX-7 (`history`): What happened, its history and its lineage's
    alone (`HISTORY`). GET /api/trail?key=WX-7 (`trail`): the ledger's part with every row and transition of the
    issue's lineage, each with its link in the hash chain, for the page's Export the trail (core.issues `trail`): built
    in the keeper's queue (11 to 12 s on the stack, STK-5450), so the answer says it reads until it is kept, and the
    push names `/api/trail?<key>` then (cli/admin.py `route_of`)."""
    from mandately.core import commands as core_commands
    pg = call.stack("The issue page reads your ledger, on your stack's page, where you sign in with Multica. "
                    "Here, mand admin shows your rules only.")
    key = call.query.get("key", "").strip().upper()
    if not re.fullmatch(core_commands.KEY, key):
        raise page.Refused(f"{key or 'That'} is no issue key. Name the issue as your board does, such as WX-7.")
    policy = pg.team.rules()
    with pg.opened() as led:
        try:
            if trail:
                if led.get(f"board:{key}") is None:     # an issue the ledger lacks is never queued
                    raise core_issues.NotRead(key)
                asked = pg.keeper.asked(TRAIL + key)
                out, at = pg.keeper.screen(led, TRAIL + key, policy.version, wait=False,
                                           compute=lambda snap, _now: core_issues.trail(policy, snap, key))
                return {**(out or {}), "as_of": at, "reading": pg.keeper.reading(TRAIL + key, since=asked)}
            else:           # the issue's lineage, read by index (core.reads)
                part = pg.keeper.part(led, key, policy)
                if part is None:
                    raise core_issues.NotRead(key)
                register = pg.register()
                out = renamed(by_role(data(policy, part, key, pg.keeper.clock(), led, register), policy, register,
                                      part), pg.known(policy, led))
        except core_issues.NotRead as e:
            raise page.Refused(f"Mandately has not read {key} on your board yet. It shows an issue once the watch's "
                               "next pass has read it.", HTTPStatus.NOT_FOUND) from e
        ctl = pg.control(led)
    if history:
        return {"key": out["key"], **{k: out[k] for k in HISTORY}, "as_of": out["as_of"], "reading": False}
    # the wish: the description, read from the board with this person's own token, never kept on the ledger
    out.update(control=ctl, pr_link=page.forge_link(pg.folder), wish=pg.team.describe(call.session.token, key))
    out["form"].update(keys=page.key_names(pg.folder) or [],
                       may_release=pg.team.rules().has_role(call.actor, "release"))
    return {k: v for k, v in out.items() if k not in HISTORY}


def api_confirm(call, body: dict) -> dict:
    """POST /api/confirm {issue, playbook, class, kind, scope, keys, lines}: the signed-in person's confirmation of a
    request's draft, kept on the ledger as their word for the watch's next pass (core.plans `confirmation`)."""
    from mandately.core import plans as core_plans
    from mandately.core import push as core_push
    from mandately.core import words as core_words
    pg = call.stack("A draft is confirmed on your stack's page, where you sign in with Multica. Here, mand admin "
                    "shows your rules only.", HTTPStatus.FORBIDDEN)
    ref = body.get("issue")
    lists = [body.get(k, []) for k in ("scope", "keys", "lines")]
    if not isinstance(ref, str) or not all(isinstance(body.get(k), str) for k in ("playbook", "class", "kind")) \
            or not all(isinstance(v, list) for v in lists) or \
            not all(isinstance(x, list) and len(x) == 2 for x in lists[2]):
        raise page.Refused("Send the issue, the playbook, the class, the kind, the paths, the keys and the lines.")
    actor = call.actor     # as the board names a member (adapters.multica)
    with pg.opened() as led:
        try:
            ref, text = core_plans.confirmation(pg.team.rules(), actor, ref, body, led, page.key_names(pg.folder))
        except core_plans.NoRight as e:
            raise page.Refused(str(e), HTTPStatus.FORBIDDEN) from e
        except core_plans.Invalid as e:
            raise page.Refused(str(e)) from e
        s = core_words.say(led, actor, call.session.name, ref, text, pg.keeper.clock())    # the page's clock
    core_push.nudge(pg.state)                           # the watch starts a pass for it within seconds
    return {"id": f"{core_words.EVENT}{s.id}", "word": "release", "issue": s.ref, "at": s.at.isoformat()}


SCREEN = page.Screen("issue", paths={"issue:page:<key>": "/issues/<key>"},
                     views=("issue:page",),
                     get={"/api/issue": _read, "/api/issue-history": functools.partial(_read, history=True),
                          "/api/trail": functools.partial(_read, trail=True)},
                     reads={"/api/issue": (page.BY_ISSUE, "mark:ui:word:"), "/api/issue-history": (page.BY_ISSUE,)},
                     post={"/api/confirm": api_confirm},
                     words={w: "issue:page" for w in ("release", "go", "hold", "ship", "draft", "class")},
                     verbs={"brief": "issue:page"})        # What an agent hears; the hook that runs it stays `check`'s
