# SPDX-License-Identifier: BUSL-1.1
"""Work > Starting on the stack's page (STK-3717; UI31 in the operating company's
docs/operating-company-runbook/11_ui_gaps.md, the canvas's AppStarting): released work in the order the rules start it,
who holds a slot, who waits and why, read from the ledger the watch writes, never decided here.

`data(...)` reads, over the snapshot (core.reads), what core.dispatch keeps and reads:

- slots: each role that takes items, with its agent: its slots (the role file's `capacity`, or the control issue's
  `capacity` word, core.control `slots`) and what holds them, read as dispatch counts them (`_used`): the agent's live
  runs, and the items, drafts and plans given to it that no run of its started on since.
- window: selection.yml's `params` as the live admission reads them (core.control `applied`, so a `split` word stands
  in): its windows in its time zone, open now or the next time one opens, the expedite slots in use of
  `expedite_limit`, the WIP and the split. None without the admission rows (core.policy `selection`).
- hold and mode: the control issue's `hold`, `pause` or `stop` that stands (core.control `levers`), with who said it.
- rows: each open request that is released (core.intake `released`), not standing work with an agent of its own
  (core.dispatch `own_agent`: a `standing` row names it by its key, or finds it and says `own_agent`) nor the control
  issue, with its place: `slot` (it holds an admission slot, core.dispatch `holds_slot`: admitted, or an item given),
  `expedite` (it holds one as expedite, or a shift starts its kind of work first, core.shift), `next` (it waits for a
  slot or its plan), `waits` (a hold, a wait core.waits names, a slot given up while its work waits on no agent, a
  pause) and `held` (a row needs a fact Mandately cannot read, a filing that lacks a part, harness work at its split
  cap). Each says why in one sentence, what it waits on (`waits_on`, the screen's filters: `person`, `agent`, `rule`,
  and for work that waits on no agent what the engine reads now, `date`, `live`, `outside`, `quiet` or `none`, which
  a finding names, with its page as `finding`: core.wait_kinds `KINDS`, STK-4545), and the
  rule that decides it with its file (UI31): the admission's own row of selection.yml by its number (`data.admission`,
  kept by dispatch's `_record`), else the rule the wait reads. `next` says about how long, from the ledger's median time
  a slot is held.

Each request's admission is read as dispatch recorded it on its row, never decided again here. `said_on` reads a
person's `release` given on the page, waiting for the next pass, on top of the stored screen.

Its calls (cli/page.py): `/api/starting` is Work > Starting (STK-3717): each role's slots, the admission's window, and
each released request in the order dispatch starts it, with why it waits and the rule that decides it; the hold's
Release goes through `/api/word`.

For a change here: the recorded week and the made history hold no admission (the default pack has no admission rows, and
the made history's board writes nothing), so Work > Starting is held on `make_starting` (tests/test_reads.py), which
drives dispatch's live admission through `watch.run_once` with the fake Multica of tests/test_plan_dispatch.py to each
of the canvas's four AppStarting scenarios; it files every request before the first pass, as one filed later lacks its
project and playbook and its `release` is refused (selection.yml `filing`), and the `starting` fixture
(tests/screens/test_starting.py) serves it. It is stored per control issue, and a person's own `release` shows through
`said_on`.
"""
from __future__ import annotations

import statistics
from datetime import datetime, timedelta, timezone
from http import HTTPStatus
from zoneinfo import ZoneInfo

from mandately.cli import page
from mandately.cli.common import _and
from mandately.core import control, dispatch, engine, health, intake, metrics, plans, selection, shift, waits
from mandately.core import wait_kinds
from mandately.core import words as core_words
from mandately.core.ledger import Ledger, Row
from mandately.core.policy import PolicySet
from mandately.core.roles import Role, file_name
from mandately.core import names as core_names

LISTED = 60                     # rows the screen shows, in the order they start; the rest are counted
MEDIAN_DAYS = 30                # the slots held that closed in this many days give the median time a slot is held
DISPATCH = "core/dispatch.py"
SEL = selection.FILE
ORDER = {"slot": 0, "expedite": 0, "next": 1, "waits": 2, "held": 3}
# A selection.yml fact a row needs, in words, as the board says it (core.selection `_facts`): each the watch may find it
# cannot read only when it cannot read who filed the issue (`unasked`). Any other fact is said by its name.
FACTS = {"rule_class": "who filed it, which sets its class",
         "released": "who filed it, which decides whether it needs a release",
         "row_released": "who filed it, which decides whether it needs a release",
         "row_filed": "who filed it, which decides whether it needs a release",
         "holder_self": "which issue of its lineage was released", "lineage_waits": "what its lineage waits on",
         "due_date": "a due date",
         "impact_alone": "its impact class", "impact_on_word": "its impact class"}


def rule(file: str, key: str) -> dict:
    return {"file": file, "key": key}


def data(policy: PolicySet, ledger: Ledger, register: list[Role], control_issue: str | None, now: datetime) -> dict:
    """Everything Work > Starting shows (above), from the snapshot `ledger`; `register` the role register, and
    `control_issue` the control issue, where `hold`, `release` and `capacity` are said."""
    lv = control.levers(control_issue, ledger)
    sel = control.applied(policy, lv).selection if policy.selection else None
    st = shift.standing(control_issue, ledger, policy.shift or shift.Rules(), lv)
    roles_ = [r for r in register if r.takes_items and r.agent]
    agents = _agents(ledger)
    slots = [slot(r, lv, agents, policy, ledger, now) for r in roles_]
    median = held_minutes(policy, ledger, now)
    reqs = [r for r in ledger.rows(kind="request") if listed(r, policy, ledger, control_issue)]
    wip = [s for r in reqs if dispatch.holds_slot(r, ledger) and dispatch._class_of(r, ledger) != "expedite"
           and (s := started(r, ledger)) is not None]
    oldest = min(wip).isoformat() if wip else None          # the WIP slot held longest, which frees first
    rows = [place(r, policy, ledger, register, sel, lv, st, slots, (median, oldest), now) for r in reqs]
    rows.sort(key=lambda r: (ORDER[r["place"]], r["order"]))
    for r in rows:
        r.pop("order")
    counts = {k: sum(1 for r in rows if k == "all" or r["waits_on"] == k) for k in FILTERS}
    found = {}                                  # the open finding that names a request its wait left: its page
    for f in health.standing(ledger):
        found.setdefault(str(f.data.get("subject") or ""), f.id.removeprefix(health.FINDING))
    for r in rows:
        if r["waits_on"] == "none" and f"board:{r['key']}" in found:
            r["finding"] = found[f"board:{r['key']}"]
    holds = [r for r in rows if r["holds"]]
    return {"read": True, "rows": rows[:LISTED], "more": max(0, len(rows) - LISTED), "counts": counts,
            "nothing_waits": len(holds) == len(rows), "slots": slots,
            "window": window(sel, holds, lv, now) if sel else None, "hold": hold(lv, control_issue),
            "mode": mode(lv, policy), "shift": list(st.starts_first) if st.standing else None,
            "control": control_issue,
            "rules": {"capacity": rule("core/control.py", "control.capacity"),
                      "hold": rule("core/control.py", "control.hold")}}


def listed(req: Row, policy: PolicySet, ledger: Ledger, control_issue: str | None) -> bool:
    """Does Starting list the request: open, routed a request, released, and neither standing work with an agent of its
    own (core.dispatch `own_agent`: work a row finds by who filed it and its title, without `own_agent`, is planned and
    started as any) nor the control issue?"""
    route = req.data.get("route") or {}
    key = req.id.removeprefix("board:")
    if req.closed is not None or route.get("kind") != "request" or dispatch.own_agent(req, policy) or \
            (control_issue and key.upper() == control_issue.upper()):
        return False
    return intake.released(req, policy, ledger)


# --- each role's slots ------------------------------------------------------------------------------------------------
def _agents(ledger: Ledger) -> dict[str, set[str]]:
    """The board ids of each role's agent, by role name, from what dispatch gave out (an item's `dispatched`, a
    request's `drafting` and `planning`, each with its role)."""
    out: dict[str, set[str]] = {}
    for row in ledger.rows(kind="request"):
        for given in (row.data.get("dispatched"), plans.drafting(row), dispatch.planning(row)):
            if given and given.get("agent") and given.get("role"):
                out.setdefault(str(given["role"]), set()).add(str(given["agent"]))
    return out


def holding(agent: str, policy: PolicySet, ledger: Ledger) -> list[dict]:
    """What holds the agent's slots, as core.dispatch `_used` counts them: each live run (its issue, when it started),
    and each item, draft or plan given to it that no run of its started on since, still open and not parked."""
    runs = [r for r in metrics.counted_runs(ledger) if policy.person(str(r.data.get("agent") or "")) == agent]
    out = [{"key": metrics.run_issue(r), "at": r.opened.isoformat(), "how": "run",
            "request": _request_of(metrics.run_issue(r), ledger)} for r in runs if r.closed is None]
    for row in ledger.rows(kind="request"):
        key = row.id.removeprefix("board:")
        for how, given, over in (("item", row.data.get("dispatched"), row.state == policy.first_state),
                                 ("draft", plans.drafting(row), plans.draft(row)),
                                 ("plan", dispatch.planning(row), row.data.get("plan"))):
            if not given or over or row.closed is not None or policy.person(str(given.get("agent") or "")) != agent:
                continue
            since = datetime.fromisoformat(given["at"])
            if not any(r.data.get("request") == key and r.opened >= since for r in runs):
                out.append({"key": key, "at": given["at"], "how": how,
                            "request": _request_of(key, ledger) if how == "item" else None})
    return sorted(out, key=lambda h: (h["at"], h["key"]))


def _request_of(key: str | None, ledger: Ledger) -> str | None:
    """The request an item is part of, by its parent on the board; None for a request itself or an issue not read."""
    row = ledger.get(f"board:{key}") if key else None
    parent = str((row.data.get("parent") if row is not None else None) or "")
    return parent.removeprefix("board:").upper() or None


def slot(role: Role, lv: control.Levers, agents: dict[str, set[str]], policy: PolicySet, ledger: Ledger,
         now: datetime) -> dict:
    """One role's slots now: how many its agent takes at once, who set that, and what holds each."""
    held = [h for a in sorted(agents.get(role.name, ())) for h in holding(policy.person(a), policy, ledger)]
    stood = lv.capacity.get(file_name(role.name))
    return {"role": role.name, "agent": role.agent, "n": len(held), "of": lv.slots(role), "file_n": role.slots,
            "holders": held, "oldest": min((h["at"] for h in held), default=None),
            "set": {"by": stood[1].actor, "at": stood[1].at.isoformat()} if stood else None,
            "rule": rule("core/control.py", "control.capacity") if stood else rule(f"roles/{file_name(role.name)}",
                                                                                    "capacity")}


def held_minutes(policy: PolicySet, ledger: Ledger, now: datetime) -> float | None:
    """The median minutes a request held its slot, over those that closed in the last MEDIAN_DAYS days: from its
    admission (or its first item given) to its close. None when none did."""
    since = now - timedelta(days=MEDIAN_DAYS)
    out = []
    for req in ledger.rows(kind="request"):
        if req.closed is None or req.closed < since:
            continue
        start = started(req, ledger)
        if start is not None and start <= req.closed:
            out.append((req.closed - start).total_seconds() / 60)
    return statistics.median(out) if out else None


def started(req: Row, ledger: Ledger) -> datetime | None:
    """When a request took its slot: its admission, else its first item given; None for neither."""
    adm = req.data.get("admission") or {}
    if adm.get("verdict") == "admit" and adm.get("at"):
        return datetime.fromisoformat(adm["at"])
    given = [d["at"] for i in plans.items(req) if (r := ledger.get(f"board:{i.key}")) is not None
             and (d := r.data.get("dispatched"))]
    return datetime.fromisoformat(min(given)) if given else None


def about(median: float | None, oldest: str | None, now: datetime) -> str:
    """", about 40 min": the median time a slot is held less how long the oldest holder has held it; "" when the ledger
    has no median, nothing holds a slot, or the time has passed."""
    if median is None or oldest is None:
        return ""
    left = median - (now - datetime.fromisoformat(oldest)).total_seconds() / 60
    if left < 1:
        return ""
    return f", about {round(left)} min" if left < 120 else f", about {round(left / 60)} h"


# --- the window -------------------------------------------------------------------------------------------------------
def window(sel: dict, holds: list[dict], lv: control.Levers, now: datetime) -> dict:
    """The admission's window as selection.yml's `params` set it: each window, the days it opens, open now or when it
    opens next, the expedite slots in use of `expedite_limit`, the WIP in use and the split, with who set it where a
    `split` word stands in place of the file's (`split_rule`)."""
    params = sel.get("params") or {}
    tz = params.get("timezone")
    shown = [{"days": list(selection.DAY_SETS[w["days"]]) if isinstance(w["days"], str)
              else [d.lower()[:3] for d in w["days"]], "from": w["from"], "to": w["to"]}
             for w in params.get("windows") or []]
    is_open = selection.in_window(now, params)
    exp = sum(1 for r in holds if r["work_class"] == "expedite")
    return {"windows": shown, "days": sorted({d for w in shown for d in w["days"]}, key=selection.DAYS.index)
            if shown else list(selection.DAYS), "timezone": tz, "open": is_open,
            "next": None if is_open else opens(params, now), "expedite": {"n": exp, "of": int(params.get(
                "expedite_limit", 1))}, "wip": {"n": len(holds) - exp, "of": params["wip"]} if params.get("wip")
            is not None else None, "split": params.get("split"),
            "split_set": {"by": lv.split[1].actor, "at": lv.split[1].at.isoformat()} if lv.split else None,
            "rules": {"windows": rule(SEL, "params.windows"), "expedite": rule(SEL, "params.expedite_limit"),
                      "wip": rule(SEL, "params.wip"), "split": split_rule(lv)}}


def split_rule(lv: control.Levers) -> dict:
    """The rule the split is read from: the control issue's `split` word while one stands (core.control `applied`
    puts it in place of the file's), else selection.yml's `params.split`."""
    return rule("core/control.py", control.SPLIT) if lv.split else rule(SEL, "params.split")


def opens(params: dict, now: datetime) -> str | None:
    """When a window opens next after `now` (ISO, with the time zone's offset), the first minute `selection.in_window`
    reads open; None when none opens within a week."""
    tz = ZoneInfo(params["timezone"]) if params.get("timezone") else timezone.utc
    local = now.astimezone(tz)
    found = []
    for d in range(8):
        day = (local + timedelta(days=d)).date()
        for w in params.get("windows") or []:
            hh, mm = int(w["from"][:2]), int(w["from"][3:])
            at = datetime(day.year, day.month, day.day, hh % 24, mm, tzinfo=tz) + timedelta(days=hh // 24)
            if at > now and selection.in_window(at, params):
                found.append(at)
    return min(found).isoformat() if found else None


# --- the levers -------------------------------------------------------------------------------------------------------
def hold(lv: control.Levers, issue: str | None) -> dict | None:
    """The `hold` that stands on the control issue: who said it, when, and where `release` lifts it."""
    if lv.held is None:
        return None
    return {"by": lv.held.actor, "at": lv.held.at.isoformat(), "issue": issue, "rule": rule("core/control.py",
                                                                                            "control.hold")}


def mode(lv: control.Levers, policy: PolicySet) -> dict | None:
    """A `pause` or `stop` that stands: which, who said it and when, and when a pause lifts itself."""
    if lv.mode == "run" or lv.stopped is None:
        return None
    return {"mode": lv.mode, "by": lv.stopped.actor, "at": lv.stopped.at.isoformat(),
            "until": lv.until.isoformat() if lv.until else None, "rule": rule("core/control.py", lv.stopped.rule)}


# --- each request's place ---------------------------------------------------------------------------------------------
def _same(row_why, why: str | None) -> bool:
    """Is `why` as dispatch recorded it the row whose `why` is `row_why`: the same, or with the wait it skipped for
    after it in brackets ("A1: a task for a person (waits on WX-3)", core.selection `admissions`' `skip`)?"""
    return bool(row_why) and why is not None and (why == row_why or why.startswith(f"{row_why} ("))


def numbered(sel: dict | None, table: str, why: str | None) -> dict:
    """The rule of a selection.yml row by its table and number: `admit row 2`, read by the row's `why` (`_same`); the
    table alone when no row has it now (the rows changed since)."""
    rows = (sel or {}).get(table) or []
    n = next((i + 1 for i, r in enumerate(rows) if _same(r.get("why"), why)), None)
    return {**rule(SEL, f"{table} row {n}" if n else table), "why": why or ""}


def fact_words(fact: str) -> str:
    """A fact a selection.yml row reads, in words (`FACTS`), never its name: `rule_class` is "who filed it, which sets
    its class". A metadata term on its holder is not read only while the holder is not known."""
    o = selection.operand(fact)
    return FACTS["holder_self"] if o is not None and o["holder"] else FACTS.get(fact) or fact.replace("_", " ")


def _row_of(sel: dict | None, table: str, why: str | None) -> dict:
    return next((r for r in (sel or {}).get(table) or [] if _same(r.get("why"), why)), {})


FILTERS = ("all", "person", "agent", "rule", "date", "live", "outside", "quiet", "none")


def _role_of(req: Row, register: list[Role]) -> Role | None:
    """The role whose agent takes the request's next item: the first item of its plan not given yet that names one."""
    for item in plans.items(req):
        if item.role and (r := plans.role(item.role, register)) is not None:
            return r
    return None


def place(req: Row, policy: PolicySet, ledger: Ledger, register: list[Role], sel: dict | None, lv: control.Levers,
          st: shift.Shift, slots: list[dict], ages: tuple[float | None, str | None], now: datetime) -> dict:
    """One released request on Starting: its place, why in one sentence, whom it waits on, who holds it and since
    when, and the rule that decides it with its file. `ages`: the median minutes a slot is held, and when the WIP slot
    held longest was taken."""
    median, wip_oldest = ages
    key = req.id.removeprefix("board:")
    letter = str((req.data.get("route") or {}).get("klass") or policy.default_class)
    klass = policy.classes.get(letter)
    work_class = dispatch._class_of(req, ledger)
    kind = req.data.get("work_kind")
    adm = req.data.get("admission") or {}
    out = {"key": key, "title": str(req.data.get("title") or ""), "impact": letter,
           "class_name": getattr(klass, "name", None) or letter, "work_class": work_class, "holds": False,
           "who": None, "at": None, "order": _order(sel, key, work_class, policy, ledger, st)}

    def put(where: str, waits_on: str, why: str, rule_: dict, **more) -> dict:
        return {**out, "place": where, "waits_on": waits_on, "why": why, "rule": rule_, **more}

    if dispatch.holds_slot(req, ledger):
        given = sorted((d for i in plans.items(req) if (r := ledger.get(f"board:{i.key}")) is not None
                        and (d := r.data.get("dispatched"))), key=lambda d: d["at"])
        took = given[0] if given else None
        at = adm.get("at") if adm.get("verdict") == "admit" else took["at"] if took else None
        who = {"name": took["role"], "kind": "agent"} if took else None
        if adm.get("verdict") == "admit":
            rule_ = numbered(sel, adm.get("table") or "admit", adm.get("why"))
        else:
            rule_ = rule(DISPATCH, dispatch.RULE)
        if work_class == "expedite":
            return put("expedite", "agent", f"In progress as expedite, outside the in-progress limit{_since(took)}.", rule_,
                       holds=True, who=who, at=at)
        if st.standing and st.group(work_class, kind) == 1:
            return put("expedite", "agent", f"Starts first: {kind} during the shift{_since(took)}.",
                       rule("shift.yml", "starts_first"), holds=True, who=who, at=at)
        return put("slot", "agent", f"{took['role']} took it at {_clock(took['at'], policy, now)}." if took else
                   "Admitted: an item of it goes to an agent next.", rule_, holds=True, who=who, at=at)
    if lv.held is not None:         # the control issue's hold: nothing is given out until its release (dispatch)
        return put("waits", "person", "Waits while the hold stands, until someone says release.",
                   rule("core/control.py", control.HOLD), who={"name": lv.held.actor, "kind": "person"})
    freed = req.data.get("freed")
    if freed:                       # what its work waits on now, never the words kept when it gave its slot up
        kind, why = wait_kinds.wait_kind(key, now, policy, ledger)
        said = f"Gave its slot up while its work waits on no agent: {why}." if why else \
            "Gave its slot up, and nothing holds its work now: it takes a slot back, or a finding names it."
        return put("waits", kind, said, numbered(sel, "admission", _freed_why(sel)), at=freed.get("at"))
    who_held = engine.held(engine.lineage(req.id, req.data.get("parent"), ledger), ledger, policy)
    if who_held:
        return put("waits", "person", f"On hold by {who_held} until someone says release on it.",
                   rule("core/engine.py", "command.hold"), who={"name": who_held, "kind": "person"})
    today = now.date().isoformat()
    got = waits.read(policy.waits_holds, req, policy, ledger, today)
    if got is not None:
        name, why = got
        said = f"Waits on {why.removeprefix('after ')} to close first." if name == "after" else f"{_capital(why)}."
        kind = "agent" if name == "after" else wait_kinds.kind_of(key, now, policy, ledger) if name == "above" else \
            wait_kinds.held_kind(name, req, policy, ledger, today)
        return put("waits", kind, said, rule("lifecycle.yml", f"waits.holds {name}"))
    lacks = intake.filing(req, policy, ledger)
    if lacks is not None and lacks.missing and lacks.needs != intake.BEFORE:
        return put("held", "rule", f"Its filing lacks {intake.lacking(lacks, letter)}.", rule(SEL, "filing"))
    if not req.data.get("plan"):
        planning = dispatch.planning(req)
        if planning:
            return put("next", "agent", f"{planning.get('role') or 'Its planner'} plans it, given at "
                                        f"{_clock(planning['at'], policy, now)}.", rule("lifecycle.yml", "reactions.plan"),
                       who={"name": planning.get("role") or planning.get("name") or "", "kind": "agent"})
        role = dispatch.planning_role(register)
        name = role.name if role else "the role that plans"
        mine = next((s for s in slots if role and s["role"] == role.name), None)
        return put("next", "agent", f"Waits for its plan: {name} takes it when its slot frees"
                                    f"{about(median, mine and mine['oldest'], now)}.",
                   rule("lifecycle.yml", "reactions.plan"), who={"name": name, "kind": "agent"} if role else None)
    if not lv.may_start(work_class):
        return put("waits", "person", f"Only expedite work starts while the {lv.mode} stands, until resume."
                   if lv.mode == "pause" else "Nothing starts while the stop stands, until resume.",
                   rule("core/control.py", lv.stopped.rule if lv.stopped else "control.pause"))
    first = st.standing and st.group(work_class, kind) == 1
    role = _role_of(req, register)
    mine = next((s for s in slots if role and s["role"] == role.name), None)
    taker = {"name": role.name, "kind": "agent"} if role else None
    if adm and sel is not None:
        verdict, why = adm.get("verdict"), adm.get("why")
        row = _row_of(sel, adm.get("table") or "admit", why)
        when = [str(w).removeprefix(selection.NOT) for w in row.get("when") or []]
        if verdict == "not_compared":
            unknown = list(dict.fromkeys(fact_words(f) for f in adm.get("unknown") or []))
            facts = _and(unknown) if unknown else "a fact"
            return put("held", "rule", f"A row needs a fact Mandately cannot read: {facts}.",
                       {**numbered(sel, adm.get("table") or "admit", why), "reads": list(adm.get("unknown") or [])})
        if verdict == "hold" or "share_full" in when:
            said = f", set by {lv.split[1].actor} at {_clock(lv.split[1].at.isoformat(), policy, now)}" \
                if lv.split else ""
            return put("held", "rule", f"{_capital(_bare(why))}: the split is "
                                       f"{(sel.get('params') or {}).get('split')}{said}.",
                       {**split_rule(lv), "why": why or ""},
                       who={"name": lv.split[1].actor, "kind": "person"} if lv.split else None)
        if verdict == "skip" and adm.get("table") == "admission":   # a row that leaves it out, with the wait it read;
            # the `admit` table's skips (expedite_full, a lever) are read by their facts below
            return put("waits", "rule", f"{_capital(_bare(why))}.", numbered(sel, "admission", why))
        if verdict == "admit":
            return put("next", "agent", f"Admitted: when a {role.name if role else 'free'} slot frees"
                                        f"{about(median, mine and mine['oldest'], now)}.",
                       mine["rule"] if mine else numbered(sel, "admit", why), who=taker)
        if "window_open" in when:
            at = opens(sel.get("params") or {}, now)
            return put("next", "rule", f"Outside the window: it starts when the window opens"
                                       f"{' at ' + _clock(at, policy, day=True) if at else ''}.",
                       {**rule(SEL, "params.windows"), "why": why or ""})
        if "wip_full" in when:
            wip = (sel.get("params") or {}).get("wip")
            return put("expedite" if first else "next", "agent",
                       f"Starts first when one in progress ends: {kind} during the shift{about(median, wip_oldest, now)}."
                       if first else f"Next when one in progress ends{about(median, wip_oldest, now)}: {wip} of {wip} in "
                                     "progress.",
                       rule("shift.yml", "starts_first") if first else {**rule(SEL, "params.wip"), "why": why or ""},
                       who=taker)
        if "expedite_full" in when:
            return put("next", "agent", f"Next when an expedite slot frees: {_bare(why)}.",
                       {**rule(SEL, "params.expedite_limit"), "why": why or ""}, who=taker)
        if "mode_run" in when or "mode_stop" in when:   # recorded under a lever that no longer stands (`lv` above)
            return put("next", "rule", "The last pass held it for a hold, a pause or a stop, which no longer stands: "
                                       "the next pass admits it again.", numbered(sel, adm.get("table") or "admit", why))
        return put("next", "agent", f"{_capital(_bare(why))}.", numbered(sel, adm.get("table") or "admit", why),
                   who=taker)
    if first:
        return put("expedite", "agent", f"Starts first: {kind} during the shift"
                                        f"{about(median, mine and mine['oldest'], now)}.",
                   rule("shift.yml", "starts_first"), who=taker)
    if role is None:
        return put("held", "rule", "Its plan names no role in your register that takes items.",
                   rule(DISPATCH, "item_role"))
    return put("next", "agent", f"Next when a {role.name} slot frees{about(median, mine and mine['oldest'], now)}: "
                                f"{role.name} takes {mine['of'] if mine else role.slots} at once.",
               mine["rule"] if mine else rule(f"roles/{file_name(role.name)}", "capacity"), who=taker)


def _order(sel: dict | None, key: str, work_class, policy: PolicySet, ledger: Ledger, st: shift.Shift) -> tuple:
    """The order dispatch takes requests in: selection.yml `order.admission` with a shift's group first, else the
    shift's group and when it was released."""
    if sel is not None:
        return selection._order(sel, key, work_class, policy, ledger, st if st.standing else None)
    row = ledger.get(f"board:{key}")
    return (st.group(work_class, row.data.get("work_kind") if row else None), selection._released_at(key, ledger, policy), key)


def _freed_why(sel: dict | None) -> str | None:
    """The `why` of the admission row that gives a slot up (`freed`, A6), for its number."""
    return next((r.get("why") for r in (sel or {}).get("admission") or [] if r.get("then") == "freed"), None)


def _bare(why: str | None) -> str:
    """A row's `why` without its id: "A14: every WIP slot is held" says "every WIP slot is held"."""
    text = str(why or "")
    head, _, rest = text.partition(": ")
    return rest if rest and " " not in head else text


def _capital(text: str) -> str:
    return text[:1].upper() + text[1:]


def _since(took: dict | None) -> str:
    return f", taken by {took['role']}" if took else ""


def _clock(iso: str, policy: PolicySet, now: datetime | None = None, day: bool = False) -> str:
    """A time as a person reads it in the team's time zone, as the page's `startingAt` says it: the clock alone on the
    day of `now` ("10:20"), else with its day ("10:20 on 16 November"); with `day`, a time to come within the week
    ("08:00 Monday")."""
    at = datetime.fromisoformat(iso)
    local = at.astimezone(policy.tz) if policy.tz else at
    if day:
        return f"{local:%H:%M} {local:%A}"
    today = (now.astimezone(policy.tz) if policy.tz else now).date() if now is not None else local.date()
    return f"{local:%H:%M}" if local.date() == today else f"{local:%H:%M} on {local.day} {local:%B}"


def said_on(found: dict, policy: PolicySet, ledger: Ledger, person: str, names: dict[str, str] | None = None) -> dict:
    """Starting as stored (`data`), as the person reads it: who said the hold, the pause or the stop, and who put a
    request on hold, by their name (`names`, by id: core.names `names`), and their own `release` on the control
    issue that waits for the next pass (`said_at` on the hold), so the hold's Release shows given, never as a button
    to give again (core.words `waiting`)."""
    out, names = dict(found), names or {}
    for lever in ("hold", "mode"):
        if out.get(lever) and names.get(out[lever]["by"]):
            out[lever] = {**out[lever], "by": names[out[lever]["by"]]}
    named = lambda st: {**st, "by": names.get(st["by"], st["by"])} if st else st       # noqa: E731
    out["slots"] = [{**sl, "set": named(sl.get("set"))} for sl in out.get("slots") or []]
    if out.get("window"):
        out["window"] = {**out["window"], "split_set": named(out["window"].get("split_set"))}
    out["rows"] = [{**r, "who": {**r["who"], "name": names[r["who"]["name"]]},
                    "why": r["why"].replace(r["who"]["name"], names[r["who"]["name"]])}
                   if r["who"] and r["who"]["kind"] == "person" and names.get(r["who"]["name"]) else r
                   for r in out.get("rows") or []]
    hold_ = out.get("hold")
    if not hold_:
        return out
    given = [s.at for _, s in core_words.waiting(ledger) if policy.person(s.actor) == person
             and str(s.ref).upper() == str(hold_.get("issue") or "").upper() and s.text.strip().lower() == "release"]
    return {**out, "hold": {**hold_, "said_at": max(given).isoformat()}} if given else out


# --- the page's calls (cli/page.py) ------------------------------------------------------------------------------------
def kept(pg, policy: PolicySet):
    """Work > Starting as the page keeps it (core.reads), with the control issue."""
    return "starting", lambda snap, now: data(policy, snap, pg.register(), pg.control(snap), now)


def api_starting(call) -> dict:
    """GET /api/starting: Work > Starting, each role's slots, the window and each released request with why it waits and
    its rule (`data`), with the signed-in person's own `release` that waits for the next pass read on top
    (`said_on`)."""
    pg = call.page
    if pg.team is None:
        raise page.Refused("Starting reads your ledger, on your stack's page, where you sign in with Multica. Here, "
                           "mand admin shows your rules only.", HTTPStatus.NOT_FOUND)
    policy = pg.team.rules()
    person = call.who(policy)
    with pg.opened() as led:
        return call.served(led, kept(pg, policy), page.read_with(policy, pg.control(led)),
                           said=lambda v, led_, _: said_on(v, policy, led_, person,
                                                           core_names.names(policy, led_, pg.team.names())))


SCREEN = page.Screen("starting", paths={"area:starting": "/work/starting"},
                     views=("area:starting",), get={"/api/starting": api_starting},
                     kept=(page.Kept(kept, "/api/starting", control=True),), words={"release": "area:starting"})
