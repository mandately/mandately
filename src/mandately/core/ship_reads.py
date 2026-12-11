# SPDX-License-Identifier: BUSL-1.1
"""Each train from main to users as the Shipper keeps it (STK-5028, from cli/ships.py, which draws them on Work >
Ships): a train's state, the rule that stopped it, the changes it carried and each place's steps, each with its result
(`train`, `place`, `changes`); the departed trains a pinned departure fixed with no `ship` yet, their state from their
release candidates and the words that end a failed one's wait (`departed`); and what waits on main for a person's `ship`
(`waiting`), both as the screen draws them and the menu counts them (`ahead`); and each train that failed while its ask
stands, as its card with the ask's own replies (`failed`, `card`, STK-5394: Overview, Ships and the Inbox draw it). Read
from the ledger as it stands, core.shipper unchanged; every row names the rule that decides it, with its file (`rule`,
UI31).
"""
from __future__ import annotations

import json
from datetime import datetime

from mandately.core import asks, minter, schedule, selection, shipper
from mandately.core.ledger import Ledger, Row
from mandately.core.lines import and_list
from mandately.core.policy import PolicySet
from mandately.core.stands import rule

SHIPPER = "core/shipper.py"
# The rules that stop a train short of failing (core.shipper `_tell_tickets`' `superseded`, `held`, `shipped_elsewhere`):
# a stopped train says which, by its last move's rule
STOPPED_BY = {"shipper.superseded": "superseded", "shipper.held": "held", "shipper.gone": "shipped_elsewhere"}
BAD = ("failed", "not live")    # a check's result that fails its step (core.shipper `_checked`; a live check's `not live`)
# A train's steps on each place, as the board draws them: (step, the checks' prefixes, the rules whose transition dates it,
# the rule a row names when the place has no check of the step).
STEPS = (("Preflight", ("preflight:", "plane:", "candidate:"),
          ("shipper.preflight", "shipper.in_flight", "shipper.candidate", "shipper.planes", "shipper.held"),
          ("ship.yml", "preflight")),
         ("Deploy", ("deploy:",), ("shipper.dispatched", "shipper.conclusion", "shipper.late", "shipper.unknown",
                                   "shipper.none", "shipper.undeployed", "shipper.gone"), ("ship.yml", "deploy")),
         ("Live check", ("smoke:", "check:", "run:"),
          ("shipper.smoke", "shipper.check", "shipper.steps", "shipper.checking", "shipper.shipped"), ("ship.yml", "smoke")))


def trains_of(ledger: Ledger) -> list[Row]:
    return sorted((r for r in ledger.rows(kind="ship") if r.data.get("via") == "train"), key=lambda r: (r.opened, r.id))


def ahead(policy: PolicySet, ledger: Ledger, folder, conns: dict, now: datetime, control: str | None = None,
          forge=None, trains: list[Row] | None = None) -> tuple[list[dict], dict | None]:
    """The departed trains (`departed`) and what waits on main for a person's `ship` past their pins (`waiting`), as
    the screen draws them and the menu counts them (`counted`); `trains` the train rows, read here when not given."""
    gone = departed(policy, ledger, trains_of(ledger) if trains is None else trains, forge, control)
    pins: dict[str, str] = {}
    for d in gone:                              # newest first: the newest pin of each repository
        for repo, sha in d["pins"].items():
            pins.setdefault(repo, sha)
    return gone, waiting(policy, ledger, folder, conns, now, None if gone else control, forge, pins,
                         {d["id"] for d in gone})


def train(row: Row, n: int, moves: list, ledger: Ledger) -> dict:
    """One train as the page draws it: its state and time, its requests and changes, and each place's steps."""
    word, places = row.data.get("word") or {}, row.data.get("repos") or {}
    out = [place(name, spot, [t for t in moves if t.data.get("place") == name], ledger)
           for name, spot in sorted(places.items())]
    ended = row.data.get("rollback") or row.data.get("rollforward")
    last = moves[-1] if moves else None
    return {"id": row.id, "n": n, "state": row.state, "at": row.updated.isoformat(),
            "closed": row.closed.isoformat() if row.closed else None,
            "stopped_by": STOPPED_BY.get(last.rule) if last is not None and row.state == shipper.STOPPED else None,
            "opened": row.opened.isoformat(), "word": word, "issues": row.data.get("issues") or {},
            "requests": list((row.data.get("metadata") or {}).get("train_members") or []),
            "changes": changes(row, ledger), "places": out, "deployed": any(p["deployed"] for p in out),
            "pin": {repo: sha[:7] for repo, sha in (row.data.get("pin") or {}).items()},
            "rolled": [{"word": w, "by": (row.data.get(w) or {}).get("by")} for w in ("rollback", "rollforward")
                       if row.data.get(w)] if ended else [],
            "rule": rule(SHIPPER, "shipper.train"), "state_rule": rule("lifecycle.yml", "ship.states")}


def place(name: str, spot: dict, moves: list, ledger: Ledger) -> dict:
    """One place on a train (a repository, or one of its deploy workflows): its state with why and the rule that set
    it, and its steps (`STEPS`), each with its result, what it said, its time and its rule. The deploy's time is when
    its deploy came back (its `ship` row), else when it was started."""
    checks = spot.get("checks") or []
    last = moves[-1] if moves else None
    back = ledger.get(spot["deploy"]) if spot.get("deploy") else None
    steps = []
    for step, prefixes, rules_, (file, key) in STEPS:
        mine = [c for c in checks if c["check"].startswith(prefixes)]
        at = max((t.at for t in moves if t.rule in rules_), default=None)
        if step == "Deploy" and back is not None:
            at = back.closed or back.updated
        bad = [c for c in mine if c["result"] in BAD]
        started = [t.at for t in moves if t.rule == "shipper.dispatched"]
        if step == "Preflight" and mine and not bad and started:
            at = started[0]                     # it passed when the deploy it held started
        # A place that shipped waits for nothing: a step it kept no check of had none to run (a deploy ship.yml `smoke`
        # names no row for keeps no live check), though `shipper.shipped` dates the step (STK-4095, 2026-11-23)
        result = "failed" if bad else "passed" if mine and all(c["result"] == "passed" for c in mine) \
            else "waits" if mine or (at and spot.get("state") != shipper.SHIPPED) else "none"
        if step == "Deploy" and result == "none" and spot.get("sha"):
            result = "waits"                    # started, not back yet
        steps.append({"step": step, "result": result, "at": at.isoformat() if at else None,
                      "checks": [{"check": c["check"], "result": c["result"], "detail": c.get("detail") or ""}
                                 for c in mine], "said": (bad or mine or [{}])[0].get("detail") or "",
                      "rule": _cited(mine, file, key)})
    return {"place": name, "repo": spot.get("repo") or name, "state": spot.get("state"), "why": spot.get("why") or "",
            "waits": bool(spot.get("waits")),
            "workflow": spot.get("workflow"), "sha": (spot.get("sha") or "")[:7], "deployed": bool(spot.get("sha")),
            "steps": steps, "at": last.at.isoformat() if last else None,
            "rule": rule(SHIPPER, last.rule) if last else rule(SHIPPER, "shipper.train")}


def _cited(checks: list[dict], file: str, key: str) -> dict:
    """The rule a step reads: ship.yml's key for its first check (`preflight.runs`, `candidate`, `planes`,
    `deploy.conclusions`, `deploy.steps`, `smoke`), else the step's own key."""
    first = checks[0]["check"] if checks else ""
    for prefix, k in (("preflight: required", "preflight.checks"), ("preflight: in flight", "preflight.in_flight"),
                      ("preflight:", "preflight.runs"), ("plane:", "planes"), ("candidate:", "candidate"),
                      ("deploy:", "deploy.conclusions"), ("run:", "deploy.steps"), ("smoke:", "smoke"),
                      ("check:", "smoke")):
        if first.startswith(prefix):
            return rule(file, k)
    return rule(file, key)


def changes(row: Row, ledger: Ledger) -> list[str]:
    """The changes a train carried: its deploys' own (`shipped.changes`, kept when each came back), else, for a train
    whose deploys did not come back, its members' merges in its repositories up to its word and pin (`_carried`)."""
    places = row.data.get("repos") or {}
    out = {c for spot in places.values() if spot.get("deploy")
           for c in ((ledger.get(spot["deploy"]) or Row(id="", kind="ship")).data.get("shipped") or {}).get("changes")
           or []}
    if out:
        return sorted(out)
    members = set((row.data.get("metadata") or {}).get("train_members") or [])
    repos = {spot.get("repo") or name for name, spot in places.items()}
    said = datetime.fromisoformat((row.data.get("word") or {}).get("at") or row.opened.isoformat())
    pins = row.data.get("pin") or {}
    for r in ledger.rows(kind="land"):
        repo, sha = r.data.get("repo"), r.data.get("merged_sha")
        if not sha or repo not in repos or shipper.request(r)[0] not in members or shipper._merged_at(r) > said:
            continue
        if repo in pins and not shipper._at_pin(r, repo, pins[repo], ledger):
            continue
        out.add(r.id.removeprefix("git:"))
    return sorted(out)


def departed(policy: PolicySet, ledger: Ledger, trains: list[Row], forge=None, control: str | None = None) -> list[dict]:
    """Each train a pinned departure fixed that has no `ship` yet (above), newest first: the departure's ask that waits
    for its release candidates' pass (core.shipper `ASKING`), its asks that stand open with its `pin` (one, or one per
    train once some were asked about alone, `units`), both found by the departure's event (core.asks `raised_by`).
    One whose `ship` was said already is its train row's (`trains`, or a word still to work through at its pins), and
    one with nothing left at its pins is left out. `control`: the control issue, where `hold` is the lever (`_waits`)."""
    found: dict[str, dict] = {}
    for _, rec in shipper._pending_marks(ledger):
        if rec.get("kind") == "departure" and rec.get("pins"):
            found[rec["event"]] = {"rec": rec, "asks": []}
    for a in ledger.rows(kind="ask", open_only=True):
        if a.closed is None and a.data.get("departure") and isinstance(a.data.get("pin"), dict) and a.data["pin"]:
            found.setdefault(str(asks.raised_by(a)), {"rec": None, "asks": []})["asks"].append(a)
    said = [r.data.get("pin") for r in trains] + [json.loads(raw).get("pin")
                                                  for raw in ledger.marks(shipper.WORD).values()]
    out = [_departed(event, got["rec"], sorted(got["asks"], key=lambda a: a.opened), policy, ledger, forge, control)
           for event, got in found.items()]
    return sorted((d for d in out if d is not None and d["pins"] not in said), key=lambda d: d["at"], reverse=True)


def _departed(event: str, rec: dict | None, open_: list[Row], policy: PolicySet, ledger: Ledger,
              forge=None, control: str | None = None) -> dict | None:
    """One departed train: when it departed (`at`, its `ASKING` record's, else `_departed_at`; with neither, when its
    first open ask was posted, `when` saying which), its pins (`pin`, each short), its changes at them, its requests,
    its board issues, each place with its release candidate (`_candidate`), its open asks with the issue each is
    answered on, and its state: `failed` once a release candidate failed or got no box, else `checking` while one runs,
    else `passed`; once failed, the words that end its wait (`_waits`), and those words in place of `ship all` while its
    ask asks for a `repin` (core.shipper `_stuck`).
    A train it asked about alone already (its `ASKING` record's `asked`) is left out, with its issue, and its pin and
    changes where no other place is in its repository: its own ask, then its train row, shows it at its own commit, which
    a `repin` of the departure does not move (core.shipper `_repin`). 2026-12-04: after a `repin` for the waiting app
    train, the web train riding at its own commit showed at the new one, "Candidate checking, waits for a box".
    None when nothing waits at its pins any more."""
    first = open_[0] if open_ else None
    pins = dict((rec or {}).get("pins") or first.data["pin"])
    issue = str(rec["issue"]) if rec else first.refs[0].removeprefix("board:")
    issues = {u: k for a in open_ for u, k in (a.data.get("issues") or {}).items()}
    issues.update((rec or {}).get("issues") or {})
    alone = set((rec or {}).get("asked") or ())     # asked about alone: its own ask, then its train row, at its commit
    wants = {unit: (want, row) for unit, want, row in
             shipper._needed({"pins": pins, "issue": issue, "issues": issues}, forge, policy, ledger)}
    places = [{"place": unit, "repo": repo, "pin": pins[repo][:7], "issue": issues.get(unit),
               "candidate": _candidate(*wants[unit], ledger) if unit in wants else None}
              for unit, repo, _, _ in shipper._places_at(pins, forge, ledger) if unit not in alone]
    shown = {repo: sha for repo, sha in pins.items() if any(p["repo"] == repo for p in places)} if alone else pins
    changes = sorted(c.id.removeprefix("git:") for repo, pin in shown.items()
                     for c in shipper.unshipped(repo, ledger, forge, pin))
    if not changes:
        return None
    every = [p["place"] for p in places]
    asked = [{"issue": asks.own_issue(a) or a.refs[0].removeprefix("board:"), "units": a.data.get("units") or every,
              "at": a.opened.isoformat(), "text": shipper.EVERY} for a in open_ if a.data.get("recommended") != "repin"]
    repin = next((asks.own_issue(a) or a.refs[0].removeprefix("board:") for a in open_
                  if a.data.get("recommended") == "repin"), None)     # its `ship` cannot deploy its pin (`_stuck`)
    states = {p["candidate"]["state"] for p in places if p["candidate"]}
    state = "failed" if states & {"failed", "no box"} else "checking" if "checking" in states else "passed"
    at = rec["at"] if rec else _departed_at(event, [issue, *issues.values()], ledger)
    return {"id": event, "at": at or first.opened.isoformat(), "when": "departed" if at else "asked", "state": state,
            "checked": bool(states), "pins": pins, "pin": {repo: sha[:7] for repo, sha in sorted(shown.items())},
            "changes": changes, "requests": list((rec or {}).get("named") or first.data.get("named") or []),
            "issue": issue, "issues": {u: k for u, k in issues.items() if u not in alone}, "places": places,
            "asks": asked,
            **(_waits(shipper._train_issue(rec, ledger) if rec else issue, control) if state == "failed" else
               _waits(repin, control) if repin else {}),
            "rules": {"pin": rule(SHIPPER, "shipper.pin"), "ask": rule(SHIPPER, "shipper.told"),
                      "candidate": rule("ship.yml", "candidate"), "issue": rule("selection.yml", "train_file"),
                      "departure": rule("schedule.yml", "jobs.departure.at"), "ship": rule("people.yml", "roles.ship")}}


def _waits(on: str, control: str | None) -> dict:
    """A departed train whose candidate failed waits for a fix and a `repin`, a `hold`, or the next departure
    (core.shipper `_waiting_asks`): `repin` and `hold`, each said on the train's issue (core.shipper `_train_issue`),
    where both end the wait. `hold` on the control issue is its lever, which stops agents getting new work and ends no
    wait (core.shipper `_held_since`), so there it is left out, and `held_out` says so."""
    words = [{"word": "repin", "label": "Repin", "issue": on, "text": "repin", "primary": True,
              "does": "Main as it is now becomes the train's pin, its candidate is checked there, and the ship is "
                      "asked again once it passes."}]
    if on != control:
        words.append({"word": "hold", "label": "Hold", "issue": on, "text": "hold",
                      "does": "The train asks for no ship, and its changes wait for the next departure."})
    return {"on": on, "words": words, "held_out": None if on != control else
            f"Hold on {on} is your control issue's lever and ends no wait, so this train waits for a repin or the "
            "next departure.", "repin_rule": rule("core/commands.py", "repin")}


def _departed_at(event: str, issues: list[str], ledger: Ledger) -> str | None:
    """When the departure `event` ran, once its ask is posted (its `ASKING` record gone): the time of the transition it
    recorded on its train's issue when its ask waited for its release candidates' pass (core.shipper `_hold_for_pass`,
    `#waits`), found by that id. None when it kept none (it asked at once, or the issue has no row): the train says when
    its ask was posted then, never a departure time it does not have."""
    waits = f"{event}#waits"
    return next((t.at.isoformat() for issue in dict.fromkeys(issues) for t in ledger.transitions(f"board:{issue}")
                 if t.event == waits), None)


def _candidate(want: minter.Want, row: dict, ledger: Ledger) -> dict:
    """A place's release candidate as the Minter keeps it: `passed`, `failed` with the verdict's lines, `no box` once
    every try to ready one failed, else `checking`, with its box and the time its result is read by (the job the Minter
    started, core.minter `until`); the rule is ship.yml `candidate`."""
    v = minter.verdict_for(want, ledger)
    box = next((r for r in reversed(minter.rows_for(want.ref, ledger))
                if want.key in ((r.data.get("job") or {}).get("key"), (r.data.get("verdict") or {}).get("key"))), None)
    state = "passed" if v else "failed" if v is False else "no box" if minter.gave_up(want, ledger) else "checking"
    job = (box.data.get("job") or {}) if box is not None and state == "checking" else {}
    lines = ((box.data.get("verdict") or {}).get("lines") or []) if box is not None and state == "failed" else []
    return {"state": state, "sha": want.sha[:7], "box": box.data.get("name") if box is not None else None,
            "started": job.get("started"), "read_by": job.get("until"), "said": " ".join(lines),
            "wake": row.get("wake"), "rule": rule("ship.yml", "candidate")}


def waiting(policy: PolicySet, ledger: Ledger, folder, conns: dict, now: datetime, control: str | None = None,
            forge=None, pins: dict[str, str] | None = None, gone: set[str] | None = None) -> dict | None:
    """What waits on main for a person's `ship` (core.shipper `waiting` with the watch's `forge`, the departure's own
    list: only in the repositories it deploys), with the departure that asks for it, its open ask, whose `ship` it waits
    for, its preflight, the deploy workflow of each repository and its live check; None when nothing waits. `pins`: a
    departed train's, whose changes are its own, so only what merged after them waits here; `gone`: the departed
    trains' events, whose asks are theirs."""
    due = shipper.waiting(policy, ledger, forge)
    keys, pins = {d["key"] for d in due}, pins or {}
    mine = [(repo, r) for repo in sorted({x for d in due for x in d["repos"]})
            for r in shipper.unshipped(repo, ledger, forge) if shipper.request(r)[0] in keys
            and (repo not in pins or not shipper._at_pin(r, repo, pins[repo], ledger))]
    if not mine:
        return None
    later = {shipper.request(r)[0] for _, r in mine}
    repos = sorted({repo for repo, _ in mine})
    due = [{**d, "repos": [x for x in d["repos"] if x in repos]} for d in due if d["key"] in later]
    merged = sorted(r.id.removeprefix("git:") for _, r in mine)
    flows = ((conns.get("git") or {}).get("deploy_workflows") or {}) if isinstance(conns, dict) else {}
    ship = policy.ship or {}                  # core.policy flattens `preflight:` into `checks`, `in_flight` and `runs`
    smoke = ship.get("smoke") or []
    open_ = [a for a in ledger.rows(kind="ask", open_only=True) if a.closed is None and a.data.get("departure")
             and asks.raised_by(a) not in (gone or set())]
    ask = max(open_, key=lambda a: a.opened, default=None)
    runs = _read(ship.get("runs") or [], repos, lambda r: r.get("name") or r.get("run"))
    return {"requests": [{"key": d["key"], "class": d["class"], "repos": d["repos"], "rule": d["rule"]} for d in due],
            "changes": merged, "repos": repos,
            "departure": schedule.departure(folder, now),
            "ask": {"issue": ask.data.get("child") or (ask.refs[0].removeprefix("board:") if ask.refs else None),
                    "at": ask.opened.isoformat()} if ask else None, "control": control,
            "deploy": [{"repo": repo, "workflow": _flow(flows.get(repo))} for repo in repos],
            "live": _read(smoke, repos, lambda c: c.get("url") or c.get("workflow")),
            "preflight": (["the required checks"] if ship.get("checks") == "required" else [])
            + (["no deploy in flight"] if ship.get("in_flight") == "wait" else [])
            + runs,
            "preflight_runs": runs,
            "rules": {"waiting": rule(SHIPPER, "shipper.owed"), "departure": rule("schedule.yml", "jobs.departure.at"),
                      "ship": rule("classes.yml", "ship"), "deploy": rule("connections.yml", "git.deploy_workflows"),
                      "live": rule("ship.yml", "smoke"), "preflight": rule("ship.yml", "preflight")}}


def _read(rows: list[dict], repos: list[str], name) -> list[str]:
    """The names of a ship.yml list's rows (`smoke`, `preflight.runs`) a deploy of one of `repos` reads."""
    return [name(r) for r in rows if any(shipper.read_rows([r], repo, selection.NOT_COMPARED, selection.NOT_COMPARED)
                                         for repo in repos or [None])]


def _flow(entry) -> str | None:
    """A repository's deploy workflow as connections.yml names it: a file, or a list of them, or entries with one."""
    if isinstance(entry, str):
        return entry
    if isinstance(entry, list):
        names = [e if isinstance(e, str) else (e or {}).get("workflow") for e in entry]
        return ", ".join(str(n) for n in names if n) or None
    if isinstance(entry, dict):
        return entry.get("workflow")
    return None


LABELS = {"rollback": "Roll back", "rollforward": "Roll forward"}      # a reply's button, where it is not the word


def failed(ledger: Ledger) -> list[dict]:
    """Each train that failed while its ask stands (core.shipper `failed`), newest first: the card with the ask's own
    replies, the one it recommends first (STK-5394, from cli/overview.py: Overview's, Ships' and the Inbox's card)."""
    return [card(row, ask) for row, ask in shipper.failed(ledger)]


def card(row: Row, ask: Row) -> dict:
    """A train that failed, as its card: with its ask's own replies, the one it recommends first."""
    spots = {place: s for place, s in (row.data.get("repos") or {}).items() if s.get("state") == shipper.FAILED}
    word, shape = row.data["word"], ask.data.get("shape") or {}
    return {"id": row.id, "issue": word["issue"], "at": row.updated.isoformat(), "repos": sorted(spots),
            "requests": list(row.data["metadata"]["train_members"]),
            "head": f"The ship of {and_list(sorted(spots))} failed at {row.updated:%H:%M} on "
                    f"{row.updated.day} {row.updated:%B}.",
            "why": " ".join(s["why"] for s in spots.values() if s.get("why")), "said_by": word.get("by"),
            "none": shape.get("if_no_answer") or "",
            "words": [{"word": r, "label": LABELS.get(r, _capital(r)), "issue": word["issue"], "text": r,
                       "does": f"{_capital(does)}.", "primary": r == shape.get("recommended")}
                      for r, does in shape.get("options") or []]}


def _capital(text: str) -> str:
    return text[:1].upper() + text[1:]
