# SPDX-License-Identifier: BUSL-1.1
"""Work > Starting on the stack's page (STK-3717; UI31 in the operating company's
docs/operating-company-runbook/11_ui_gaps.md, the canvas's AppStarting): released work in the order the rules start it,
who holds a slot, who waits and why, read from the ledger the watch writes, never decided here.

`data(...)` reads, over the snapshot (core.reads), what core.dispatch keeps and reads, as core.starting_reads decides it
(STK-5394: which requests it lists, what holds each slot, each request's place and their order):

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

from datetime import datetime
from http import HTTPStatus

from mandately.cli import page
from mandately.core import control, dispatch, health, selection, shift
from mandately.core import starting_reads
from mandately.core import words as core_words
from mandately.core.ledger import Ledger
from mandately.core.policy import PolicySet
from mandately.core.roles import Role
from mandately.core import names as core_names

LISTED = 60                     # rows the screen shows, in the order they start; the rest are counted
DISPATCH = "core/dispatch.py"
SEL = selection.FILE


rule = page.rule


def data(policy: PolicySet, ledger: Ledger, register: list[Role], control_issue: str | None, now: datetime) -> dict:
    """Everything Work > Starting shows (above), from the snapshot `ledger`; `register` the role register, and
    `control_issue` the control issue, where `hold`, `release` and `capacity` are said."""
    lv = control.levers(control_issue, ledger)
    sel = control.applied(policy, lv).selection if policy.selection else None
    st = shift.standing(control_issue, ledger, policy.shift or shift.Rules(), lv)
    roles_ = [r for r in register if r.takes_items and r.agent]
    agents = starting_reads._agents(ledger)
    slots = [starting_reads.slot(r, lv, agents, policy, ledger, now) for r in roles_]
    median = starting_reads.held_minutes(policy, ledger, now)
    reqs = [r for r in ledger.rows(kind="request") if starting_reads.listed(r, policy, ledger, control_issue)]
    wip = [s for r in reqs if dispatch.holds_slot(r, ledger) and dispatch._class_of(r, ledger) != "expedite"
           and (s := starting_reads.started(r, ledger)) is not None]
    oldest = min(wip).isoformat() if wip else None          # the WIP slot held longest, which frees first
    rows = [starting_reads.place(r, policy, ledger, register, sel, lv, st, slots, (median, oldest), now) for r in reqs]
    rows.sort(key=lambda r: (starting_reads.ORDER[r["place"]], r["order"]))
    for r in rows:
        r.pop("order")
    counts = {k: sum(1 for r in rows if k == "all" or r["waits_on"] == k) for k in starting_reads.FILTERS}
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
            "next": None if is_open else starting_reads.opens(params, now), "expedite": {"n": exp, "of": int(params.get(
                "expedite_limit", 1))}, "wip": {"n": len(holds) - exp, "of": params["wip"]} if params.get("wip")
            is not None else None, "split": params.get("split"),
            "split_set": {"by": lv.split[1].actor, "at": lv.split[1].at.isoformat()} if lv.split else None,
            "rules": {"windows": rule(SEL, "params.windows"), "expedite": rule(SEL, "params.expedite_limit"),
                      "wip": rule(SEL, "params.wip"), "split": starting_reads.split_rule(lv)}}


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
# Work > Starting as the page keeps it (core.reads), with the control issue.
KEPT = page.Kept(route="/api/starting", key="starting", control=True,
                 compute=lambda pg, policy, snap, now: data(policy, snap, pg.register(), pg.control(snap), now),
                 reads=("ask", "finding", "incident", "land", "request", "rotation", "mark:control:",
                        "mark:initiative:", "mark:reactions:", "mark:ui:word:"))


def api_starting(call) -> dict:
    """GET /api/starting: Work > Starting, each role's slots, the window and each released request with why it waits and
    its rule (`data`), with the signed-in person's own `release` that waits for the next pass read on top
    (`said_on`)."""
    pg = call.stack("Starting reads your ledger, on your stack's page, where you sign in with Multica. Here, "
                    "mand admin shows your rules only.")
    policy = pg.team.rules()
    person = call.who(policy)
    with pg.opened() as led:
        return call.served(led, KEPT.of(pg, policy), KEPT.kept_with(pg, policy, led),
                           said=lambda v, led_, _: said_on(v, policy, led_, person,
                                                           core_names.names(policy, led_, pg.team.names())))


SCREEN = page.Screen("starting", paths={"area:starting": "/work/starting"},
                     views=("area:starting",), get={"/api/starting": api_starting},
                     kept=(KEPT,), words={"release": "area:starting"})
