# SPDX-License-Identifier: BUSL-1.1
"""What Work > Starting decides (STK-5394, from cli/starting.py, which draws it), from what core.dispatch keeps and
reads: which requests it lists (`listed`), what holds each role's slots (`slot`, `holding`) and how long a slot is held
(`held_minutes`, `about`), and each request's place (`place`: `slot`, `expedite`, `next`, `waits` or `held`, with why in
one sentence, what it waits on, `FILTERS`, and the rule that decides it), in the order the rules start them (`ORDER`,
`_order`). Each request's admission is read as dispatch recorded it on its row, never decided again here.
"""
from __future__ import annotations

import statistics
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from mandately.core import checks, control, dispatch, engine, intake, metrics, plans, selection, shift, waits
from mandately.core import wait_kinds
from mandately.core.ledger import Ledger, Row
from mandately.core.lines import and_list
from mandately.core.policy import PolicySet
from mandately.core.roles import Role, file_name
from mandately.core.stands import rule

DISPATCH = "core/dispatch.py"
SEL = selection.FILE


MEDIAN_DAYS = 30                # the slots held that closed in this many days give the median time a slot is held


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
    today = checks.instant(now)     # a wait on a time holds until it, as dispatch reads it (STK-5555)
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
            facts = and_list(unknown) if unknown else "a fact"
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
