# SPDX-License-Identifier: BUSL-1.1
"""One issue as the ledger holds it: the issue page of the stack's UI (STK-2980; decisions UI3, UI10 and UI12 in
the operating company's docs/operating-company-runbook/11_ui_gaps.md, boards 17 and 25) and its trail, the export of the same.

`page(policy, ledger, key, now)` reads, for a board issue by its key:

- the issue: title, state, its route (core.intake: request, item, ask, step or host work; its class, by name, and
  where the class was read; how it starts and what it waits on), its kind of work and playbook (core.playbooks), its
  consent as it binds (core.consent), its dependencies (`after`) and its plan (core.plans);
- the lineage as one tree: from the topmost issue above it, through every issue under that one (`data.parent`), each
  with its asks (core.asks), its steps, its review rounds (the Reviewer's reviews kept on the row, core.review) and its
  pull requests (the `land` rows that name it), and the board project at the top;
- its open asks, each with its replies, so the page answers it in place through the word path (core.words);
- its words (release, go, ship, hold): who said each last, when, where, and what the rules made of it, with the page's
  words that wait for the next pass;
- the Planner's form (STK-3073, UI10 and UI11): the draft of its playbook, class, kind and consent with what each was
  proposed from, a person's confirmation of it, or one that waits for the next pass (core.plans); before a draft, the
  latest `draft` said on it and who it went to to draft (STK-3118, core.dispatch `drafts`); and what the form
  offers (`form`: the playbooks, the classes by name with the consent lines each needs, the four kinds, who may
  confirm, and what agent runs typically cost a request of each playbook and class, `typical`);
- its agent runs and their cost (core.metrics `counted_runs`, `run_tokens`), with the agent's and skills' versions
  each run had (core.agents, core.skills);
- its pull requests: how each names the issue (`issue_from`: title, branch or the board's run, else only its
  description), and so where a `go` counts (core.gate: on the change, and on the issue it names), and what the rules
  said at its last event;
- oversight: the minutes people spent on it by the rule of oversight hours (core.metrics `oversight`);
- the timeline: every transition of the issue and its asks, runs and changes, or of the whole lineage.

An ask or a review that says what the one before it on the same issue said, but for its round and a clock in it
(`folds`), carries the key of the first of them as `fold`, and the page shows them as one node with their count (STK-4079:
STK-3667 held 5 and 6 passes by the Conductor in a row, and the same ask answered 10 times, on a 30,357 px page). Such a
run, and a run of transitions on the timeline that say the same but for a clock (the page's fold, admin/issue.js
`ipFolds`), counts once toward TREE_MAX and TIMELINE_MAX. A timeline longer than TIMELINE_MAX keeps its first
TIMELINE_FIRST lines and its newest, and says how many lines it leaves out between them (`timeline_gap`), so the earliest
history stays on the page (STK-3667's own had 472 lines on the export of 2026-11-23); the trail holds every one.

`trail(policy, ledger, key, now)` is the export: the same page, with every row of the lineage and every transition,
each with its link in the hash chain (evidence.chain), so a signed export (`mand export`) can vouch for each one.
Nothing here writes.
"""
from __future__ import annotations

import dataclasses
import re
import statistics
from datetime import datetime, timezone

from mandately.core import consent as core_consent
from mandately.core import commands, engine, metrics, plans, playbooks, reads, selection, words
from mandately.core.closing import CLOCK
from mandately.core.ledger import Ledger, Row, Transition, forwarded
from mandately.core.policy import PolicySet
from mandately.evidence import chain

FORMAT = "mandately-trail/1"
TREE_MAX = 300              # lines of the lineage tree (a fold's run one line); a lineage larger than this is cut, and says so
TIMELINE_MAX = 400          # lines on the timeline (a fold's run one line): the first and the newest kept
TIMELINE_FIRST = 50         # of them, the first lines: how the issue was filed, routed and planned
FOLDED = ("ask", "review")  # the nodes of an issue that fold when they say the same in a row
ROUND = re.compile(r"\bround \d+")
UP_MAX = 10                 # issues above this one the tree climbs
WORDS = ("release", "go", "ship", "hold")
BOOKKEEPING = ("mandately",)    # the actor of Mandately's own records


class NotRead(LookupError):
    """The ledger holds no issue by that key yet."""


def _iso(dt: datetime | None) -> str | None:
    return dt.astimezone(timezone.utc).isoformat() if dt else None


def _key(row_id: str) -> str:
    """`board:WX-7` -> `WX-7`; `git:acme/api#4` -> `acme/api#4`; a sub-row (`board:WX-7/asks/x`) keeps its path."""
    return row_id.split(":", 1)[1] if ":" in row_id else row_id


def _board(row: Row) -> bool:
    """A board issue's own row: `board:<key>`, never an ask or a run under it."""
    return row.id.startswith("board:") and "/" not in row.id[6:]


class _Index:
    """The ledger's rows, read once, by what an issue page asks of them."""

    def __init__(self, ledger: Ledger):
        self.rows = {r.id: r for r in ledger.rows()}
        self.under: dict[str, list[Row]] = {}       # an issue's key -> the board issues under it
        self.asks: dict[str, list[Row]] = {}        # -> the asks on it
        self.runs: dict[str, list[Row]] = {}        # -> the agents' runs on it
        self.changes: dict[str, list[Row]] = {}     # -> the pull requests that name it
        for r in self.rows.values():
            if _board(r):
                parent = r.data.get("parent") or (r.data.get("request") if r.kind == "step" else None)
                if parent:
                    self.under.setdefault(str(parent).upper(), []).append(r)
            elif r.kind == "ask":
                for ref in r.refs[:1]:
                    self.asks.setdefault(_key(ref), []).append(r)
            elif r.kind == "run":
                key = r.data.get("request") or next((_key(x) for x in r.refs if x.startswith("board:")), None)
                if key:
                    self.runs.setdefault(str(key).upper(), []).append(r)
            elif r.kind == "land":
                named = {r.data["issue"]} if r.data.get("issue") else set()
                named |= {_key(x) for x in r.refs if x.startswith("board:")}
                for key in named:
                    self.changes.setdefault(str(key).upper(), []).append(r)
        for group in (self.under, self.asks, self.runs, self.changes):
            for rows in group.values():
                rows.sort(key=lambda r: (r.opened, r.id))

    def get(self, key: str) -> Row | None:
        return self.rows.get(f"board:{key}")

    def top(self, row: Row) -> tuple[Row, list[str]]:
        """The topmost issue above `row` the ledger holds (at most UP_MAX up), and the keys on the way, top first."""
        path, cur, seen = [_key(row.id)], row, {row.id}
        while len(path) <= UP_MAX:
            parent = cur.data.get("parent") or (cur.data.get("request") if cur.kind == "step" else None)
            up = self.get(str(parent).upper()) if parent else None
            if up is None or up.id in seen:
                break
            seen.add(up.id)
            path.insert(0, _key(up.id))
            cur = up
        return cur, path


def _route(row: Row) -> dict:
    return row.data.get("route") or {}


def _kind(row: Row) -> str:
    """What the issue is, as intake routed it: request, item, ask, step or host; a step's own row is a step."""
    if row.kind == "step":
        return "step"
    return _route(row).get("kind") or ("item" if row.data.get("parent") else "request")


def _class(row: Row, policy: PolicySet) -> dict | None:
    key = _route(row).get("klass") or row.impact
    if not key:
        return None
    c = policy.classes.get(key)
    return {"key": key, "name": c.name if c else key, "read": _route(row).get("read")}


def _ask(row: Row, policy: PolicySet) -> dict:
    """An ask as the page shows it and answers it: what, its replies (its own, else the options it was asked with, as
    the Inbox draws them, cli/inbox.py `_replies`, else the word for a rule's ask; `hold` beside them), an `appetite
    <n>` option as the number to allow (`appetite`), which one is recommended, the people it asks (`who`, core.asks
    `whom`) and the people who may answer it (`may`, its row's `who`: an owner it was not given to among them)."""
    from mandately.core import asks
    d = row.data
    shape = d.get("shape") or {}
    options = [str(o[0]) for o in shape.get("options") or []]
    appetite = None
    if d.get("replies"):
        replies = list(d["replies"])
    elif options:
        replies = [o for o in options if not o.endswith("<n>")]
        appetite = next((n for o in shape["options"] if (n := asks.counted(o)) is not None), None)
    else:
        replies = [asks.word(d.get("needs") or "go")]
    replies += [] if "hold" in [asks.norm(r) for r in replies] else ["hold"]
    agent = bool(d.get("asked_by"))
    on = _key(row.refs[0]) if row.refs else ""
    what = d.get("what") or f"{on} waits for {asks.wanted(d.get('needs') or 'go')}."
    rec = d.get("recommended") or shape.get("recommended")
    return {"id": row.id, "on": on, "what": what, "needs": d.get("needs"), "replies": replies, "appetite": appetite,
            "recommended": rec if rec in replies else None,
            "who": asks.whom(d), "may": list(d.get("who") or []), "asked_by": d.get("asked_by"), "agent": agent,
            "since": d.get("waiting_since") or _iso(row.opened), "state": row.state,
            "open": row.closed is None and row.state in ("open", "unposted"), "word": d.get("word"),
            "by": d.get("by"), "said_at": d.get("said_at"), "own_replies": bool(d.get("replies")) and not agent}


def _said(t: Transition) -> dict:
    return {"word": t.rule.split(".", 1)[1].replace("_", " "), "by": t.actor, "at": _iso(t.at), "verdict": t.verdict,
            "reason": t.reason, "from": words.came_from(t), "for": forwarded(t)}


def _words(row: Row, ts: list[Transition], ledger: Ledger) -> dict:
    """The last of each word said on the issue (a copy said for it elsewhere counts too, marked `for`), and the page's
    words on it that wait for the next pass."""
    last: dict[str, dict | None] = {w: None for w in WORDS}
    for t in ts:
        if t.rule.startswith("command.") and t.actor_type == "person":
            w = t.rule.split(".", 1)[1]
            if w in last:
                last[w] = _said(t)
    key = _key(row.id)
    waiting = [{"word": s.text.splitlines()[0], "by": s.actor, "name": s.name, "at": _iso(s.at)}
               for _, s in words.waiting(ledger) if s.ref == key]
    return {"last": last, "waiting": waiting}


def _run(r: Row) -> dict:
    d = r.data
    return {"id": r.id, "job": d.get("job_id") or r.id.rsplit("/", 1)[-1], "agent": d.get("agent"), "state": r.state,
            "outcome": r.outcome or d.get("outcome"), "minutes": d.get("minutes"), "cost": r.cost,
            "tokens": metrics.run_tokens(r), "started": _iso(r.opened), "ended": _iso(r.closed),
            "agent_version": d.get("agent_version"), "skill_versions": d.get("skill_versions") or {},
            "seat": d.get("seat"), "woken_by_word": metrics.woken_by_word(r), "zone": d.get("zone")}


def _runs(rows: list[Row], policy: PolicySet) -> dict:
    items = [_run(r) for r in rows]
    counted = [i for i in items if not i["woken_by_word"]]
    priced = [i["cost"] for i in items if i["cost"] is not None]
    return {"count": len(counted), "minutes": round(sum(float(i["minutes"] or 0) for i in items), 1),
            "cost": round(sum(priced), 6) if priced else None, "currency": policy.currency,
            "unpriced": sum(1 for r in rows if r.cost is None and r.data.get("usage") and not metrics.woken_by_word(r)),
            "agents": sorted({str(i["agent"]) for i in counted if i["agent"]}), "items": items}


def _reviews(row: Row, policy: PolicySet, runs: list[Row], ts: list[Transition]) -> dict:
    """The reviews on `row`, each with its round of changes (core.engine `rounds`, over what acted on them: the
    issue's `runs` and its transitions `ts`, core.engine `acted`)."""
    kept = sorted(row.data.get("reviews") or [], key=lambda r: r["at"])
    starts = engine.rounds(kept, engine.acted(runs, ts, policy))
    out = []
    for r in kept:
        at = datetime.fromisoformat(r["at"])
        n = sum(1 for s in starts if s <= at)
        out.append({"word": r["word"], "by": r.get("by"), "name": r.get("name"), "sha": r.get("sha"),
                    "at": r["at"], "round": n, "change": _key(r["change"]) if r.get("change") else None})
    return {"rounds": len(starts), "cap": policy.review_rounds, "items": out}


def _verdict(ts: list[Transition]) -> dict | None:
    """What the rules said at a change's last event they judged: its verdict, rule and reason."""
    judged = [t for t in ts if t.verdict in ("proceed", "ask", "refuse") and t.rule and not forwarded(t)]
    t = judged[-1] if judged else None
    return {"verdict": t.verdict, "rule": t.rule, "reason": t.reason, "at": _iso(t.at)} if t else None


def _change(r: Row, key: str, ts: list[Transition]) -> dict:
    """A pull request linked to the issue `key`: how it names it, and so where a `go` for it counts (core.gate: on the
    change, and on the issue it names by its title, its branch or the board's run its branch names)."""
    counts = str(r.data.get("issue") or "").upper() == key
    via = (r.data.get("issue_from") or "title") if counts else "body"
    return {"id": r.id, "ref": _key(r.id), "title": r.data.get("title"), "state": r.state, "outcome": r.outcome,
            "issue": r.data.get("issue"), "via": via, "counts_here": counts,
            "go_counts_on": [_key(r.id), key] if counts else [_key(r.id)],
            "author": r.data.get("author"), "author_type": r.data.get("author_type"), "branch": r.data.get("branch"),
            "head": r.data.get("head_sha"), "merged_sha": r.data.get("merged_sha"), "opened": _iso(r.opened),
            "closed": _iso(r.closed), "verdict": _verdict(ts)}


FIRST = {"request": "filed", "step": "filed", "run": "started", "land": "opened", "ask": "asked"}


def _what(t: Transition, kind: str | None) -> str:
    """The transition in a few words: its reason, else what it did to its row's state."""
    if t.reason:
        return t.reason
    if t.from_state is None:
        return f"{FIRST.get(kind or '', 'recorded')}, in {t.to_state}"
    if t.from_state != t.to_state:
        return f"moved from {t.from_state} to {t.to_state}"
    return f"recorded, still in {t.to_state}"


def _unit(row_id: str) -> str:
    """The issue a row's line is about: a board issue's key for it and its asks, else the row's own key."""
    return _key(row_id).split("/", 1)[0] if row_id.startswith("board:") else _key(row_id)


def _line(t: Transition, rows: dict[str, Row]) -> dict:
    row = rows.get(t.row_id)
    return {"at": _iso(t.at), "who": t.actor, "type": t.actor_type, "what": _what(t, row.kind if row else None),
            "unit": _unit(t.row_id),
            "row": t.row_id, "kind": row.kind if row else None, "rule": t.rule, "verdict": t.verdict,
            "from": words.came_from(t) if t.rule.startswith(("command.", "control.")) else None}


def _replies(row: Row, ledger: Ledger) -> list[dict]:
    """The bounds replies that join the issue's consent (core.engine `_take_bounds`): on it and on the rows above it,
    each with who said it, when, and the issue it was recorded on."""
    out = []
    for rid in engine.lineage(row.id, row.data.get("parent"), ledger):
        up = row if rid == row.id else ledger.get(rid)
        out += [{"by": x.get("by"), "at": x.get("at"), "on": _key(rid)}
                for x in (up.consent.get("replies") or [] if up else [])]
    return out


def _consent(row: Row, policy: PolicySet, ledger: Ledger) -> dict:
    """The issue's consent as the merge check reads it (core.engine `consent_of`): its blocks, each parent's under
    classes.yml `consent_with_parent`, and the `widen` and bounds replies on it and on the rows above it, each reply
    listed by who said it and when."""
    c = engine.consent_of(_key(row.id), policy, ledger) or core_consent.Consent()
    check = row.data.get("consent_check") or {}
    missing = list(check.get("missing") or [])
    if plans.confirmed(row):                    # a person's block counts too: what binds now, against its class
        blocks = [row.consent.get("description"), *[x.get("text") for x in row.consent.get("comments") or []]]
        missing = core_consent.missing("\n".join(b for b in blocks if b), policy.consent_of(row.impact or "") or ())
    return {"scope": [f"{repo}:{path}" for repo, path in c.scope] if c.scope is not None else None,
            "keys": list(c.keys) if c.keys is not None else None, "other": [list(o) for o in c.other],
            "from": "description" if (row.consent or {}).get("description") else None,
            "comments": [{"by": x.get("by"), "at": x.get("at")} for x in (row.consent or {}).get("comments") or []],
            "replies": _replies(row, ledger),
            "missing": missing}


def _draft(row: Row, policy: PolicySet, ledger: Ledger) -> dict:
    """The Planner's form: its draft, as the page shows it (the class by name, the consent as its lines), a person's
    confirmation, and a confirmation given on the page that waits for the next pass."""
    d = plans.draft(row)
    if d is not None:
        c = core_consent.parse(d.get("consent"))
        k = policy.classes.get(d.get("class") or "")
        d = {**d, "class_name": k.name if k else d.get("class"),
             "scope": [f"{repo}:{path}" for repo, path in c.scope or ()], "keys": list(c.keys or ()),
             "lines": [list(o) for o in c.other]}
    done = plans.confirmed(row)
    if done is not None:
        k = policy.classes.get(done.get("class") or "")
        done = {key: v for key, v in done.items() if key != "board"} | {"class_name": k.name if k else done.get("class")}
    key = _key(row.id)
    waiting = next(({"by": s.actor, "name": s.name, "at": _iso(s.at), **plans.confirmed_values(s.text)}
                    for _, s in words.waiting(ledger) if s.ref == key and plans.confirmed_values(s.text)), None)
    given = plans.drafting(row)
    return {"draft": d, "confirmed": done, "confirming": waiting,
            "drafting": {k: given.get(k) for k in ("name", "role", "at", "by")} if given else None,
            "draft_word": _draft_word(row, key, policy, ledger)}


def _draft_word(row: Row, key: str, policy: PolicySet, ledger: Ledger) -> dict | None:
    """The latest `draft` said on the request (STK-3118): one given on the page that waits for the next pass, else the
    last the ledger recorded, with what the engine made of it; None."""
    for _, s in reversed(words.waiting(ledger)):
        c = commands.parse(s.text, policy.words) if s.ref == key else None
        if c is not None and c.word == "draft":
            return {"by": s.name, "at": _iso(s.at), "waiting": True, "verdict": None, "reason": ""}
    t = max((t for t in ledger.transitions(row.id) if t.rule == engine.DRAFT and t.actor_type == "person"),
            key=lambda t: t.at, default=None)
    return {"by": t.actor, "at": _iso(t.at), "waiting": False, "verdict": t.verdict, "reason": t.reason} if t else None


def form(policy: PolicySet, ix: "_Index", known: dict | None = None) -> dict:
    """What the Planner's form offers a person who edits it: the playbooks (with when each runs and the kind it makes
    plain), the classes by name with the consent lines each needs, the four kinds, who may confirm, and what is typical
    for each playbook and class."""
    books = policy.playbooks.playbooks if policy.playbooks else {}
    return {"playbooks": [{"name": n, "when": b.when, "kind": plans.plain_kind(n)} for n, b in books.items()],
            "classes": [{"key": k, "name": c.name, "needs": list(policy.consent_of(k) or ())}
                        for k, c in policy.classes.items()],
            "kinds": list(playbooks.KINDS), "holders": words.holders(policy, "release"),
            "typical": typical(policy, ix) if known is None else known, "typical_min": TYPICAL_MIN}


TYPICAL_MIN = 3             # closed requests of one playbook and class before the form says what is typical for them


def typical(policy: PolicySet, ix: "_Index") -> dict[str, dict]:
    """What agent runs cost the closed requests of each playbook and class, with their builds (`<playbook>/<class>`):
    how many requests, and the middle half of their costs (the 25th to the 75th percentile, in the rules' currency)
    once there are TYPICAL_MIN. A request with no priced run is left out; so is a run woken only by a word."""
    def cost(key: str) -> float | None:
        priced = [r.cost for r in ix.runs.get(key, []) if r.cost is not None and not metrics.woken_by_word(r)]
        return sum(priced) if priced else None
    groups: dict[str, list[float]] = {}
    for r in ix.rows.values():
        if not _board(r) or r.closed is None or _kind(r) != "request":
            continue                            # a request under a parent counts as its own, never in the parent's
        key = _key(r.id)
        builds = [b for b in ix.under.get(key, []) if _kind(b) != "request"]
        parts = [c for c in [cost(key), *(cost(_key(b.id)) for b in builds)] if c is not None]
        book = playbooks.book_of(r.data.get("playbook"), policy.playbooks)
        if parts and book and r.impact:
            groups.setdefault(f"{book}/{r.impact}", []).append(sum(parts))
    out = {}
    for k, costs in groups.items():
        q = statistics.quantiles(costs, n=4, method="inclusive") if len(costs) >= TYPICAL_MIN else None
        out[k] = {"n": len(costs), "low": round(q[0], 2) if q else None, "high": round(q[2], 2) if q else None,
                  "currency": policy.currency}
    return out


def _folds(n: dict) -> tuple | None:
    """What a node says for its fold: an ask or a review, closed, by its issue, place, kind, who, state and words but for
    its round and a clock in them; None for a node that never folds. The rule that raised an ask is no part of it: the
    same release ask that `appetite.hold` and `phases.again` raised in turn is one run (STK-4086: STK-3667's 10 took 6
    lines), and the page names each one's rule under Show all."""
    if n["kind"] not in FOLDED or n["open"]:
        return None
    return (n["issue"], n["level"], n["kind"], n.get("by"), n["state"], ROUND.sub("round #", CLOCK.sub("#", n["title"])))


def _tree(ix: _Index, row: Row, policy: PolicySet, by_row: dict[str, list[Transition]]) -> tuple[list[dict], bool]:
    """The lineage as one tree, top first: the board project, the topmost issue, and everything under it (`by_row`:
    each row's transitions), at most TREE_MAX lines, with whether it was cut. A run of nodes that say the same
    (`_folds`) is one line: each of them carries the key of the first as `fold`."""
    top, _ = ix.top(row)
    nodes: list[dict] = []
    lines, cut, last = [0], [False], [None]

    def add(n: dict) -> bool:
        if cut[0]:                                          # once a line is left out, nothing after it joins a run
            return False
        said = _folds(n)
        if said is not None and said == last[0]:            # the run before it goes on: no new line
            head = nodes[-1].setdefault("fold", nodes[-1]["key"])
            nodes.append({**n, "fold": head})
            return True
        if lines[0] >= TREE_MAX:
            cut[0] = True
            return False
        lines[0] += 1
        last[0] = said
        nodes.append(n)
        return True

    if top.data.get("project"):
        add({"level": 0, "kind": "project", "key": str(top.data["project"]), "title": "", "state": "",
             "issue": None, "open": False})
    base = len(nodes)
    seen: set[str] = set()

    def walk(r: Row, level: int) -> None:
        if r.id in seen:
            return
        seen.add(r.id)
        key = _key(r.id)
        asks = [_ask(a, policy) for a in ix.asks.get(key, [])]
        if not add({"level": level, "kind": _kind(r), "key": key, "title": r.data.get("title") or "",
                    "state": r.state, "closed": r.closed is not None, "issue": key,
                    "open": any(a["open"] for a in asks), "here": r.id == row.id}):
            return
        for a in asks:
            add({"level": level + 1, "kind": "ask", "key": a["id"], "title": a["what"],
                 "state": a["state"], "issue": key, "open": a["open"], "replies": a["replies"]})
        for rv in _reviews(r, policy, ix.runs.get(key, []), by_row.get(r.id, []))["items"]:
            add({"level": level + 1, "kind": "review", "key": f"{key}/reviews/{rv['at']}",
                 "title": f"round {rv['round']}" if rv["round"] else "", "state": rv["word"],
                 "issue": key, "open": False, "by": rv.get("name") or rv.get("by"), "sha": rv.get("sha")})
        for c in ix.changes.get(key, []):
            add({"level": level + 1, "kind": "change", "key": _key(c.id), "title": c.data.get("title") or "",
                 "state": c.state, "issue": key, "open": False,
                 "counts": str(c.data.get("issue") or "").upper() == key})
        for child in ix.under.get(key, []):
            walk(child, level + 1)

    walk(top, base)
    return nodes, cut[0]


def _cut(ts: list[Transition], rows: dict[str, Row]) -> tuple[list[Transition], dict | None]:
    """A timeline of transitions `ts`, oldest first, at most TIMELINE_MAX lines: a run of transitions that say the same
    but for a clock (the page's fold, admin/issue.js `ipFolds`: the same rule, actor and issue) is one line, kept
    whole. A longer one keeps its first TIMELINE_FIRST lines and its newest, and the gap says where it leaves lines
    out (`at`: the transitions kept before it) and how many (`lines`, `transitions`)."""
    starts, last = [], None                      # the index where each line starts
    for i, t in enumerate(ts):
        row = rows.get(t.row_id)
        said = (t.rule, t.actor, _unit(t.row_id), CLOCK.sub("#", _what(t, row.kind if row else None)))
        if said != last:
            starts.append(i)
            last = said
    if len(starts) <= TIMELINE_MAX:
        return ts, None
    first = min(TIMELINE_FIRST, TIMELINE_MAX // 2)       # the newest lines keep half the page at least
    head, tail = starts[first], starts[len(starts) - (TIMELINE_MAX - first)]
    return ts[:head] + ts[tail:], {"at": head, "lines": len(starts) - TIMELINE_MAX, "transitions": tail - head}


def _rows_of(ix: _Index, key: str) -> list[str]:
    """The rows that are one issue's own: its row, its asks, its runs and its pull requests."""
    return [f"board:{key}", *(r.id for r in ix.asks.get(key, [])), *(r.id for r in ix.runs.get(key, [])),
            *(r.id for r in ix.changes.get(key, []))]


def page(policy: PolicySet, ledger: Ledger, key: str, now: datetime | None = None) -> dict:
    """Everything the issue page shows for the board issue `key`, from the ledger alone. NotRead when the ledger
    holds no issue by that key."""
    key = (key or "").strip().upper()
    ix = _Index(ledger)
    row = ix.get(key)
    if row is None:
        raise NotRead(key)
    by_row: dict[str, list[Transition]] = {}
    for t in ledger.transitions():
        if not chain.is_erasure(t):
            by_row.setdefault(t.row_id, []).append(t)
    ts = by_row.get(row.id, [])
    tree, cut = _tree(ix, row, policy, by_row)
    lineage_keys = [n["issue"] for n in tree if n["kind"] not in ("project", "ask", "review", "change")]
    mine = _rows_of(ix, key)
    every = [rid for k in lineage_keys for rid in _rows_of(ix, k)]
    kind, book = playbooks.marked(row.data.get("metadata"), policy.playbooks)
    filed = next((t for t in ts if t.actor not in BOOKKEEPING), ts[0] if ts else None)
    route = _route(row)
    oversight = metrics.oversight(policy, ledger)
    asks = [_ask(a, policy) for a in ix.asks.get(key, [])]

    def timeline(ids: list[str]) -> tuple[list[dict], dict | None]:
        kept, gap = _cut(sorted((t for rid in dict.fromkeys(ids) for t in by_row.get(rid, [])),
                                key=lambda t: (t.at, t.row_id)), ix.rows)
        return [_line(t, ix.rows) for t in kept], gap

    here, lineage = timeline(mine), timeline(every)

    return {
        "key": key,
        "now": _iso(now or datetime.now(timezone.utc)),
        "issue": {"key": key, "title": row.data.get("title") or "", "kind": _kind(row), "state": row.state,
                  "outcome": row.outcome, "owner": row.owner, "opened": _iso(row.opened), "closed": _iso(row.closed),
                  "filed_by": filed.actor if filed else None, "filed_at": _iso(filed.at) if filed else None,
                  "class": _class(row, policy), "start": route.get("start"), "holders": route.get("holders") or [],
                  "wait": route.get("wait"), "wait_on": route.get("on"), "parent": row.data.get("parent"),
                  "project": row.data.get("project"), "assignee": row.data.get("assignee"),
                  "work_kind": playbooks.work_kind(row.data.get("work_kind") or kind),
                  "playbook": row.data.get("playbook") or book or playbooks.book_of(None, policy.playbooks) or None,
                  "released": engine.released(row.id, row.data.get("parent"), policy, ledger),
                  "held": bool(engine.held([row.id], ledger, policy)),
                  "after": (row.data.get("metadata") or {}).get(selection.marks_of(policy)["after"]),
                  "host": route.get("kind") == "host" or policy.is_host(row.data),
                  "plan": [{k: i.get(k) for k in ("key", "title", "role", "order", "after")}
                           for i in row.data.get("plan") or []],
                  "consent": _consent(row, policy, ledger), **_draft(row, policy, ledger)},
        "form": form(policy, ix, reads.given(ledger, "issues.typical")),
        "tree": tree, "tree_cut": cut,
        "asks": asks,
        "words": _words(row, ts, ledger),
        "runs": _runs(ix.runs.get(key, []), policy),
        "reviews": _reviews(row, policy, ix.runs.get(key, []), ts),
        "changes": [_change(c, key, by_row.get(c.id, [])) for c in ix.changes.get(key, [])],
        "oversight": {"caps": dict(metrics.OVERSIGHT_CAPS),
                      "here": [o for o in oversight if o["issue"] == key],
                      "lineage": [o for o in oversight if o["issue"] in lineage_keys]},
        "timeline": {"here": here[0], "lineage": lineage[0]},
        "timeline_gap": {"here": here[1], "lineage": lineage[1]},
    }


def trail(policy: PolicySet, ledger: Ledger, key: str, now: datetime | None = None) -> dict:
    """The trail of an issue and its lineage, to export: the page's reading of it, every row of the lineage as the
    ledger holds it, and every transition with its link in the hash chain, oldest first."""
    now = now or datetime.now(timezone.utc)
    p = page(policy, ledger, key, now)
    ix = _Index(ledger)
    keys = [n["issue"] for n in p["tree"] if n["kind"] not in ("project", "ask", "review", "change")]
    ids = list(dict.fromkeys(rid for k in keys for rid in _rows_of(ix, k)))
    rows = [{k: _iso(v) if isinstance(v, datetime) else v for k, v in dataclasses.asdict(ix.rows[i]).items()}
            for i in ids if i in ix.rows]
    wanted = set(ids)
    entries = [{"seq": seq, **{k: _iso(v) if isinstance(v, datetime) else v for k, v in dataclasses.asdict(t).items()}}
               for seq, t in ledger.chain() if not isinstance(t, chain.Erased) and t.row_id in wanted]
    return {"format": FORMAT, "issue": p["key"], "exported_at": _iso(now), "page": p, "rows": rows,
            "transitions": entries}
