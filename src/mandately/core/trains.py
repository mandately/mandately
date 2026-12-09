# SPDX-License-Identifier: BUSL-1.1
"""Each train's record on the ledger (STK-4960): what the Shipper read at each place of a train (its facts), what it
decided there, how the train ended, and each departure's record, kept as rows and transitions, so the export carries
them (evidence.export) and `mand replay` reads them (core.replay `_trains`).

A train is a `ship` row (core.shipper TRAIN) whose `repos` are its places; its record is a row of its own kind,
`train`, beside it (RECORD, `via: record`, `train` its row's id), so the train's own row, its transitions and every
reader of `ship` rows stay as they were. A departure that waits for its release candidates' pass (core.shipper ASKING, a
departure's or a re-pin's) is a record of its own (DEPARTURE, `via: departure`), kept from its first pass to its end and
closed with how it ended (`departure`). Before, its mark was deleted once the departure ended, so none of the 34 trains
from the cutover to 2026-12-05 kept one. A record is `open` (a departure's `waiting`) until its train closes or its
departure ends.
- A fact (FACT): one transition on the record for each place, kind and key, never twice (`fact`): a release candidate of
  the place passed, FAILED or stalled; the place it starts after (connections.yml `after`) shipped, failed or stopped;
  its deploy or its smoke failed; a person said `ship` or `repin` on it (KINDS). core.reactions reads each as the fact
  `train.<kind>`, and `train.fixed` from the ledger's merges, so a rule row says who is asked or woken when something
  happens to a train.
- A decision (DECIDED): what the Shipper did at a place, with the facts it read there (`decided`): asked, waited and on
  what, woke, dispatched, re-pinned, shipped, failed or stopped. Once each time it changes, never every pass.
- An outcome (ENDED): once a train closes, how it ended (shipped, failed, stopped or re-pinned), when, by whose word,
  and the checks and deploys each place ran, on its record (`data.ended`, closed with that outcome) and in one
  transition (`ended`).
The control plane kept a ship's states and transitions as data (its policy/lifecycle.yml:205-217) and timed them as
rows (:574-577: `candidate` stall to the Conductor, `ship_asked` 1440 to the owner, `shipping` dispatched 90 stall),
and a ship task's record was its board issue. A record per place and per decision is new here.
"""
from __future__ import annotations

from datetime import datetime

from mandately.core.events import Actor
from mandately.core.ledger import Ledger, Row, Transition

BOT = Actor("mandately", "Mandately", "bot")
FACT, DECIDED, ENDED = "train.fact", "train.decided", "train.ended"     # the rules of the three records
RECORD = "mandately:record/"            # a train's record: RECORD + its word's event, as its row is TRAIN + it
DEPARTURE = "mandately:departure/"      # a departure's record: DEPARTURE + its event
VIA = "departure"                       # a departure's `via`, beside a train's record's `record`
OPEN, WAITING = "open", "waiting"       # a record's state until its train closes, a departure's until it ends
# Each fact a place of a train records, in words, for its record's reason: `sha`, `after` and `by` from its data
SAYS = {"passed": "its release candidate at {sha} passed its box check",
        "failed": "its release candidate at {sha} FAILED its box check",
        "stalled": "its release candidate at {sha} has no box verdict",
        "after_shipped": "{after}, which it starts after, shipped",
        "after_failed": "{after}, which it starts after, failed",
        "after_stopped": "{after}, which it starts after, stopped",
        "deploy_failed": "its deploy failed",
        "smoke_failed": "its smoke check failed",
        "repin": "{by} said `repin` on it",
        "ship": "{by} said `ship` on it"}
KINDS = tuple(SAYS)
# What a row's `ask holders of <right>` on each fact asks for (core.reactions `_ask`): its replies, each with what it
# does, the one recommended, why, and what happens with no answer. `repin` and `hold` are the Shipper's words
# (core.shipper `_repin`, `_held_since`); `rollback` and `rollforward` too (`_back`), and `ship` a word for the train.
REPIN = ([("repin", "Mandately pins main as it is now, checks it, and asks for a `ship` on it"),
          ("hold", "nothing is deployed until someone says otherwise")], "repin",
         "The train waits on its pinned commit: `repin` makes main as it is now the pin, checks it, and asks for a "
         "`ship` on it.", "the train waits on its pin; the next departure pins main and checks it then.")
SHIP = ([("ship", "Mandately starts the deploy"), ("hold", "nothing is deployed until someone says otherwise")], "ship",
        "A `ship` starts its deploy.", "nothing is deployed; the merged changes wait.")
BACK = ([("rollback", "Mandately puts back the deploy before it"), ("rollforward", "the deploy stays, and the fix ships "
                                                                                   "with the next `ship`"),
         ("hold", "nothing more happens until someone says otherwise")], "rollback",
        "Its deploy failed with its commit live.", "nothing is rolled back; it stays as the deploy left it.")
ASKS = {"passed": SHIP, "failed": REPIN, "stalled": REPIN, "fixed": REPIN, "after_shipped": SHIP,
        "after_failed": REPIN, "after_stopped": REPIN, "deploy_failed": BACK, "smoke_failed": BACK, "repin": SHIP,
        "ship": SHIP}
DEPLOYS = ("shipper.conclusion", "shipper.steps")      # a failed place's rules that mean its deploy failed
SMOKES = ("shipper.smoke", "shipper.check")            # its smoke or a workflow check of its smoke
SETTLED = ("shipped", "failed", "stopped")             # core.shipper SHIPPED, FAILED, STOPPED


def record_of(train: Row, now: datetime, ledger: Ledger) -> Row:
    """The record of the train on `train` (RECORD), made on its first fact or decision."""
    rid = RECORD + train.id.split("/", 1)[-1]
    row = ledger.get(rid)
    if row is None:
        row = Row(id=rid, kind="train", state=OPEN, opened=now, updated=now, refs=[train.id, *train.refs[:1]],
                  data={"via": "record", "train": train.id})
        ledger.put(row)
    return row


def row_of(rec: dict, ledger: Ledger, now: datetime) -> Row | None:
    """The record a word's (that of its train, `train`) or a departure's (DEPARTURE) facts and decisions go on; None
    before it has one."""
    if rec.get("train"):
        train = ledger.get(rec["train"])
        return record_of(train, now, ledger) if train is not None else None
    return ledger.get(DEPARTURE + str(rec.get("event") or ""))


def fact(row: Row | None, place: str, kind: str, issue: str, now: datetime, ledger: Ledger, key: str = "",
         said: str = "", **data) -> bool:
    """Record the fact `kind` (KINDS) about `place` on a train's or departure's record `row`, acted on at the train
    issue `issue`, once for each `key` (a check's key, a deploy's id), in the words `said` (the Shipper's own line on
    the place), else its kind's (SAYS): False when it was recorded already, or there is no record (a word noted before
    trains)."""
    if row is None:
        return False
    event = f"{row.id}#fact:{place}:{kind}" + (f":{key}" if key else "")
    if any(t.event == event for t in ledger.transitions(row.id)):
        return False
    data = {k: v for k, v in data.items() if v is not None}
    said = said or f"{place}: " + SAYS[kind].format(sha=str(data.get("sha") or "")[:7], after=data.get("after", ""),
                                                    by=data.get("by", "")) + "."
    ledger.record(Transition(row.id, now, row.state, BOT.id, BOT.type, from_state=row.state, event=event,
                             verdict="record", rule=FACT, reason=said,
                             data={"place": place, "fact": kind, "issue": issue, **data}))
    return True


def facts(row: Row, ledger: Ledger, place: str | None = None) -> list[Transition]:
    """The facts recorded on `row`, oldest first; with `place`, that place's alone."""
    return [t for t in ledger.transitions(row.id) if t.rule == FACT and (place is None or t.data.get("place") == place)]


def read(row: Row, place: str, ledger: Ledger) -> dict:
    """What a decision at `place` read: the place's state, whether it waits, its checks' results and the facts recorded
    about it, in order."""
    train = ledger.get(str(row.data.get("train") or "")) if row.data.get("train") else None
    spot = ((train.data.get("repos") or {}) if train is not None else {}).get(place) or {}
    out = {"state": spot.get("state"), "waits": bool(spot.get("waits")) or None,
           "checks": {c["check"]: c["result"] for c in spot.get("checks") or ()} or None,
           "facts": list(dict.fromkeys(t.data["fact"] for t in facts(row, ledger, place))) or None}
    return {k: v for k, v in out.items() if v is not None}


def decided(row: Row | None, place: str, decision: str, on: str, now: datetime, ledger: Ledger, why: str = "",
            **more) -> bool:
    """Record what the Shipper decided at `place` (`decision`, and `on` what, such as `waited` on `candidate`) with the
    facts it read there (`read`), once each time it changes: the last one is kept on the row (`data.decided`)."""
    if row is None:
        return False
    kept = row.data.setdefault("decided", {})
    if (kept.get(place) or {}).get("decision") == decision and kept[place].get("on") == on:
        return False
    n = sum(1 for t in ledger.transitions(row.id) if t.rule == DECIDED and t.data.get("place") == place) + 1
    kept[place] = {"decision": decision, "on": on, "at": now.isoformat()}
    row.updated = max(row.updated, now)
    ledger.put(row)
    said = f"{place or 'The departure'}: {decision}" + (f" on {on}" if on else "") + "."
    ledger.record(Transition(row.id, now, row.state, BOT.id, BOT.type, from_state=row.state,
                             event=f"{row.id}#decided:{place}:{n}", verdict="record", rule=DECIDED,
                             reason=f"{said} {why}".strip(),
                             data={"place": place, "decision": decision, "on": on, "facts": read(row, place, ledger),
                                   **{k: v for k, v in more.items() if v is not None}}))
    return True


def decision(state: str, rule: str, waits: bool) -> tuple[str, str]:
    """A place's move as a decision (`decided`): its state, and what it waits on, re-pinned or dispatched by its rule."""
    on = rule.removeprefix("shipper.")
    if rule == "shipper.repin":
        return "re-pinned", ""
    if rule == "shipper.dispatched":
        return "dispatched", ""
    if waits or state == "riding" or rule == "shipper.waits":
        return "waited", "ship" if rule == "shipper.waits" else on
    return state, on


def moved(train: Row, place: str, state: str, rule: str, waits: bool, issue_of, now: datetime,
          ledger: Ledger) -> None:
    """A place of the train on `train` moved (core.shipper `_move`): on its record, its decision, the facts the move is
    (its deploy or its smoke failed; the place it starts after ended, for each place that waits on it), and the train's
    outcome once it closed. `issue_of(place)` is a place's train issue."""
    row, spot = record_of(train, now, ledger), train.data["repos"][place]
    decided(row, place, *decision(state, rule, waits), now, ledger, why=str(spot.get("why") or ""), rule=rule,
            moved=state, waits=waits or None)       # the move it read again by `decision` (core.replay `_trains`)
    kind = "smoke_failed" if state == "failed" and rule in SMOKES else \
        "deploy_failed" if state == "failed" and rule in DEPLOYS else None
    if kind is not None:
        fact(row, place, kind, issue_of(place), now, ledger, key=str(spot.get("deploy") or spot.get("sha") or ""),
             said=str(spot.get("why") or ""), sha=spot.get("sha"))
    if state in SETTLED and not waits:
        for unit, s in train.data["repos"].items():
            if s.get("after") == place and s.get("state") == "riding":
                fact(row, unit, f"after_{state}", issue_of(unit), now, ledger, after=place)
    if train.closed is not None:
        ended(train, row, now, ledger)


def ended(train: Row, row: Row, now: datetime, ledger: Ledger) -> bool:
    """Keep how the train on `train` ended on its record `row`, once it closed, and close the record with it:
    `re-pinned` when a `repin` ended one of its places, else its outcome; when; by whose word (the `repin`'s, else the
    `ship`'s); and each place's checks and deploy. Once."""
    if row.closed is not None:
        return False
    repinned = [t for t in facts(row, ledger) if t.data.get("fact") == "repin"]
    places, word = train.data.get("repos") or {}, train.data.get("word") or {}
    out = {"outcome": "re-pinned" if any((d or {}).get("decision") == "re-pinned"
                                         for d in (row.data.get("decided") or {}).values())
           else train.outcome or train.state,
           "at": now.isoformat(), "word": word.get("event"),
           "by": repinned[-1].data.get("by") if repinned else word.get("by"),
           "checks": {u: s["checks"] for u, s in places.items() if s.get("checks")},
           "deploys": {u: s["deploy"] for u, s in places.items() if s.get("deploy")}}
    frm = row.state
    row.data["ended"], row.state, row.closed, row.outcome = out, out["outcome"], now, out["outcome"]
    row.updated = max(row.updated, now)
    ledger.put(row)
    ledger.record(Transition(row.id, now, row.state, BOT.id, BOT.type, from_state=frm, event=f"{row.id}#ended",
                             verdict="record", rule=ENDED, reason=f"The train ended {out['outcome']}, by "
                             f"{out['by'] or 'nobody'}'s word.", data={"place": "", **out}))
    return True


def departure(rec: dict, now: datetime, ledger: Ledger, ended: str | None = None, why: str = "") -> Row:
    """Keep the record of a departure that waits for its release candidates' pass (core.shipper ASKING: a departure's or
    a re-pin's) on its own row, as it is now; with `ended`, how it ended (`asked`, `superseded`, `held`,
    `nothing_left`), why, and the row closed with that outcome. A transition records its start and its end."""
    rid = DEPARTURE + str(rec["event"])
    row = ledger.get(rid)
    if row is None:
        row = Row(id=rid, kind="train", state=WAITING, opened=now, updated=now, refs=[f"board:{rec['issue']}"],
                  data={"via": VIA})
        ledger.put(row)
        ledger.record(Transition(rid, now, WAITING, BOT.id, BOT.type, event=f"{rid}#waits", verdict="record",
                                 rule=DECIDED, reason=f"The {rec.get('kind') or 'departure'} waits for its release "
                                 "candidates' pass.", data={"place": "", "decision": "waited", "on": "candidate"}))
    if row.closed is not None:
        return row
    row.data["record"], row.updated = dict(rec), max(row.updated, now)
    if ended:
        frm = row.state
        row.state, row.closed, row.outcome = ended, now, ended
        row.data["ended"] = {"outcome": ended, "at": now.isoformat(), "why": why}
        ledger.put(row)
        ledger.record(Transition(rid, now, ended, BOT.id, BOT.type, from_state=frm, event=f"{rid}#ended",
                                 verdict="record", rule=ENDED, reason=why or f"It ended {ended}.",
                                 data={"place": "", "outcome": ended}))
        return row
    ledger.put(row)
    return row
