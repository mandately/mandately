# SPDX-License-Identifier: BUSL-1.1
"""The ship summary (STK-4844): what a ship ask names beside the requests that wait, so a `ship all` is read with what
each change did. Every ship ask carries it (core.shipper's departure's, a train issue's, a deploy's own and a re-pin's):
in its text, after its shape (`Ask.details`), and on its row (`data.summary`), the copy an ask posted later reads
(core.watch `_reread`).

It names, as the ledger reads when the ask is raised (`at`):
- the train: each request the `ship` deploys, its class and title, and its merged changes that no deploy shipped yet
  (core.shipper `_requests` keeps their ids on each request, `changes`);
- the looks: for each change whose check is visual (core.gate `visual`), every reply to its look (an `ASK (test)` on its
  issue or its request), the word, who gave it and whether a person or their deputy did (the deputy's act row,
  core.deputies, `deputy:<the reply's event>`), and whether a look is still open; a visual change with no reply says so;
- each change to a path that always needs the owner's go (sensitive.yml `go_paths`, core.policy `sensitive`: a team's
  config, such as `infrastructure/*`) and each change to a workflow (core.workflows `is_workflow`), with its paths;
- the escapes so far: the changes that came back in the last `ESCAPE_DAYS` (core.metrics `escapes`: reverted, or their
  issue reopened), and each deputy set back after an escape (core.deputies `BACK`) in those days, or still set back:
  one whose row in people.yml changed since acts again (core.deputies `back`, the mark's `row`), and is said so.

The posted copy says when the ledger was read (`text`); the Inbox works it out again each time it reads the ask
(core.shipper `summary_now`), as a `ship all` deploys what waits when it is said, not what waited when it was asked.

New: the control plane's ship ask named the train's tasks and their range (its tools/shipper.py:3580-3629) and nothing
of their looks, held paths or escapes; it had no deputy.
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

from mandately.core import asks, deputies, gate, metrics
from mandately.core.ledger import Ledger, Row
from mandately.core.policy import PolicySet
from mandately.core.workflows import is_workflow

ESCAPE_DAYS = 30                # the escapes so far: the changes that came back in this many days
MOST = 12                       # the changes a line names before it counts the rest


def _ref(change: Row) -> str:
    return change.id.removeprefix("git:")


def at_time(at: datetime) -> str:
    """A time as the ship texts say it: 16 November 09:11 UTC."""
    at = at.astimezone(timezone.utc)
    return f"{at.day} {at:%B %H:%M} UTC"


def _issue_rows(change: Row) -> str:
    issue = change.data.get("issue")
    return f"board:{issue}" if issue else change.id


def _looks(change: Row, tests: list[Row], policy: PolicySet, ledger: Ledger) -> dict | None:
    """The look of a visual change: each reply to its `ASK (test)`, oldest first, and how many stand open. None for a
    change whose check is not visual, or whose paths no look covers (core.gate `visual`)."""
    seen = gate.visual(_issue_rows(change), ledger, policy, change.data.get("paths"), change.data.get("repo"))
    if not seen:
        return None
    mine = [a for a in tests if any(x in a.refs for x in seen)]
    said = sorted((a for a in mine if a.data.get("said_at") and a.state in ("answered", "held")),
                  key=lambda a: str(a.data["said_at"]))
    out = []
    for a in said:
        act = ledger.get(f"{deputies.KIND}:{a.data.get('reply')}") if a.data.get("reply") else None
        by_deputy = act is not None and act.state == deputies.COUNTED
        out.append({"ask": a.id, "word": asks.said_word(a),
                    "by": str((act.data.get("person") if by_deputy else None) or a.data.get("by") or "someone"),
                    "deputy": str(act.data.get("deputy")) if by_deputy else None,
                    "at": str(a.data["said_at"]), "on": a.data.get("child") or a.refs[0].removeprefix("board:")})
    return {"change": _ref(change), "request": str(change.data.get("issue") or _ref(change)), "looks": out,
            "open": sum(a.state == "open" for a in mine)}


def summary(due: list[dict], policy: PolicySet, ledger: Ledger, now: datetime) -> dict:
    """The summary of the requests `due` (core.shipper `_requests`' entries, each with its `changes`), as the ledger
    reads at `now`: {requests, changes, looks, held, escapes}."""
    changes: list[Row] = []
    requests = []
    for r in due:
        mine = [c for cid in dict.fromkeys(r.get("changes") or []) if (c := ledger.get(cid)) is not None]
        changes += [c for c in mine if c not in changes]
        row = ledger.get(r["row"]) if r.get("row") else None
        requests.append({"key": r["key"], "class": r.get("class"), "changes": [_ref(c) for c in mine],
                         "title": " ".join(str((row.data.get("title") if row is not None else None)
                                               or (mine[0].data.get("title") if mine else "") or "").split())[:140]})
    tests = [a for a in ledger.rows(kind="ask") if a.data.get("needs") == "test"]
    looks = [x for c in changes if (x := _looks(c, tests, policy, ledger)) is not None]
    held = []
    for c in changes:
        paths = [str(p) for p in c.data.get("paths") or []]
        flows = [p for p in paths if is_workflow(p)]
        config = [p for p in policy.sensitive(paths, c.data.get("repo")) if p not in flows]
        if flows or config:
            held.append({"change": _ref(c), "request": str(c.data.get("issue") or _ref(c)), "config": config,
                         "workflows": flows})
    came = metrics.escapes(policy, ledger, now - timedelta(days=ESCAPE_DAYS), now)
    back = []
    for name, raw in sorted(ledger.marks(deputies.BACK).items()):
        try:
            mark = json.loads(raw or "{}")
            at = datetime.fromisoformat(str(mark["at"]))
        except (ValueError, KeyError, TypeError):
            continue
        who = name.removeprefix(deputies.BACK)
        d = deputies.of_person(policy, who)
        stands = "gone" if d is None else "stands" if mark.get("row") == d.text() else "changed"  # deputies `back`
        if stands == "stands" or now - at <= timedelta(days=ESCAPE_DAYS):
            back.append({"person": who, "at": at.isoformat(), "why": mark.get("why"), "stands": stands})
    return {"at": now.isoformat(), "requests": requests, "changes": len(changes), "looks": looks, "held": held,
            "escapes": {"days": ESCAPE_DAYS, "merged": came["merged"], "escaped": came["escaped"],
                        "changes": [{"change": c["row"].removeprefix("git:"),
                                     "by": [f["by"] for f in c["found"]]} for c in came["changes"]],
                        "deputies": back}}


def _some(items: list[str]) -> str:
    shown = items[:MOST]
    more = f" and {len(items) - MOST} more" if len(items) > MOST else ""
    return ("; ".join(shown) if len(shown) > 1 else shown[0] if shown else "") + more


def _named(what: str, paths: list[str]) -> str:
    return f"{what}{'s' if len(paths) > 1 else ''} {', '.join(paths)}" if paths else ""


def _look_line(x: dict) -> str:
    said = [f"`{y['word']}` by {y['by']}" + (f"'s deputy, {y['deputy']}," if y["deputy"] else "")
            + f" on {y['on']}, {at_time(datetime.fromisoformat(y['at']))}" for y in x["looks"]]
    head = x["request"] if x["request"] == x["change"] else f"{x['request']} ({x['change']})"
    if not said:
        return f"{head}: no reply to its look yet" + (f", {x['open']} open" if x["open"] else "")
    return f"{head}: " + ", then ".join(said) + (f"; {x['open']} more open" if x["open"] else "")


def lines(s: dict) -> list[str]:
    """The summary as the lines of a ship ask's text, in words a person reads."""
    reqs = s["requests"]
    train = [f"{r['key']}, class {r['class']}" + (f": {r['title']}" if r["title"] and r["title"] != r["key"] else "")
             + (f" ({len(r['changes'])} changes)" if len(r["changes"]) > 1 else "") for r in reqs]
    out = [f"- The train: {len(reqs)} request{'s' if len(reqs) != 1 else ''} and {s['changes']} "
           f"change{'s' if s['changes'] != 1 else ''}: {_some(train) or 'none'}."]
    looks = [_look_line(x) for x in s["looks"]]
    out.append(f"- Looks: {_some(looks)}." if looks else "- Looks: no change in it asked for one.")
    held = [f"{h['change']} ({h['request']}) changes "
            + " and ".join(x for x in (_named("the held path", h["config"]), _named("the workflow", h["workflows"])) if x)
            for h in s["held"]]
    out.append(f"- Config and workflow changes: {_some(held)}." if held else
               "- Config and workflow changes: none. No change in it touches a path sensitive.yml `go_paths` holds, "
               "nor a workflow.")
    e = s["escapes"]
    came = [f"{c['change']} ({' and '.join(c['by'])})" for c in e["changes"]]
    said = (f"in the last {e['days']} days, {e['escaped']} of {e['merged']} merged changes came back: {_some(came)}"
            if came else f"no change merged in the last {e['days']} days came back ({e['merged']} merged)")
    deps = [f"{d['person']}'s deputy was set back"
            + (f" {at_time(datetime.fromisoformat(d['at']))}" if d.get("at") else "")
            + (f": {d['why']}" if d.get("why") else "")
            + {"changed": ", and acts again since its row in people.yml changed",
               "gone": ", and people.yml names no deputy for them now"}.get(d.get("stands"), "")
            for d in e["deputies"]]
    out.append(f"- Escapes so far: {said}. " + (f"{_some(deps)}." if deps else
                                               f"No deputy was set back in the last {e['days']} days."))
    return out


def text(s: dict) -> str:
    """The summary as a ship ask's details: its lines under one heading line that says when the ledger was read."""
    at = f" at {at_time(datetime.fromisoformat(s['at']))}" if s.get("at") else ""
    return f"What this `ship` deploys, as the ledger read{at}:\n" + "\n".join(lines(s))
