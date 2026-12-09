# SPDX-License-Identifier: BUSL-1.1
"""Reports > Spend on the stack's page (STK-3730; the canvas's AppSpend): each budget this month, read from the rows
core.spend's daily reading keeps on the ledger, never counted here.

`data(...)` reads, over the snapshot (core.reads):

- budgets: each budget of prices.yml `caps`, in the file's order, with this month's reading (core.spend `current`, one
  row per budget and month, in prices.yml's currency, STK-3615): spent so far (`mtd`), the warn line (its `warn` share
  of the month's cap), the cap and the pace to the month's end, its state (`open`, `warned`, `past_cap`, `unknown`, or
  none yet before the day's first reading), the ask that went to the owner past a line (prices.yml `caps.<b>.asks`),
  the spend connections whose `budgets` name it (connections.yml `spend`) and whether it counts the agents' runs; a
  budget that counts no run and that no connection names has no source. Each value says where it comes from (UI30):
  the team's prices.yml or the default pack's, the file and the key, and whether the file sets it;
- sources: each spend connection connections.yml names, with the budgets it feeds; one that feeds none is "not used by
  your rules": its bills are kept on the ledger and no budget counts them (core.spend);
- bills: this month's bill of each key a spend connection read, as core.spend keeps it (`bill:<connection>:<key>:<day>`,
  summed over a day connection's days): its cost in its own currency, the budget that counts it or none, and why none;
- over_cap: on each budget, whether `mand health` names it past its cap (core.health `over_cap`: `past_cap`, never a
  pot, whose steps past a cap were asked about one by one), so the banner says what health says;
- tasks_over: the tasks whose runs passed a budget's `task` cap this month (core.spend `tasks_over`), each with the
  ask on its issue and that ask's state;
- unpriced: the runs that finished this month with no cost, a model prices.yml does not list (core.metrics `measure`'s
  `unpriced_runs`), and the issues the budgets name for them;
- seats: each subscription of prices.yml `subscriptions` this month at list price beside what is billed (STK-3041).

Every row names the rule that decides it, with its file (`rule`, UI31).

Its calls (cli/page.py): `/api/spend` is Spend (STK-3730): each budget this month with its spend, warn line, cap and
pace, the spend connections with each key's bill, the tasks over their cap and the seats.

For a change here: it reads core.spend's daily rows and is held on `make_spend` (tests/test_reads.py), which drives that
reading through `watch.run_once` with an in-memory spend connection to the canvas's two AppSpend scenarios, served by
`spend_srv` (tests/screens/test_spend.py); a budget that counts no run and that no connection names reads "no source",
whatever its row's state, as core.spend writes it at 0.
"""
from __future__ import annotations

from datetime import datetime
from http import HTTPStatus

from mandately.cli import integrations as integrations_cli
from mandately.cli import page
from mandately.cli import local
from mandately.cli.local import CliError
from mandately.core import asks, metrics, spend
from mandately.core import policy as core_policy
from mandately.core.events import Event
from mandately.core.ledger import Ledger
from mandately.core.policy import PolicySet
from mandately.core.yamlio import yaml_load
from mandately.core import names as core_names

FILE, CONNECTIONS, METRICS = "prices.yml", "connections.yml", "core/metrics.py"
TEAM, PACK = page.TEAM, page.PACK           # where a value comes from, as every screen says it (cli/page.py)


def rule(file: str, key: str) -> dict:
    return {"file": file, "key": key}


def _at(layer: str, file: str, key: str, given: bool) -> dict:
    return {"layer": layer, "file": file, "key": key, "set": given}


def _raw(policy: PolicySet) -> tuple[dict, str]:
    """prices.yml as the team's folder holds it, else the default pack's, and which it is."""
    text, layer = policy.source.get(FILE), TEAM
    if text is None:
        text, layer = (core_policy.DEFAULT_PACK / FILE).read_text(), PACK
    doc = yaml_load(text) or {}
    return (doc if isinstance(doc, dict) else {}), layer


def sources(conns: dict, caps: dict) -> list[dict]:
    """Each spend connection connections.yml names, in its order: its kind, its name as Integrations gives it, where it
    is in the file, the budgets of prices.yml it feeds, and whether any does ("not used by your rules")."""
    try:
        entries = local.spend_entries(conns["spend"]) if isinstance(conns, dict) and conns.get("spend") else []
    except CliError:
        entries = []
    out = []
    for where, cfg in entries:
        kind = str(cfg["kind"])
        name = integrations_cli.CARDS.get(kind, (None, kind))[1]
        fed = [b for b in (cfg.get("budgets") or {}) if b in caps]
        out.append({"kind": kind, "name": name, "where": where, "budgets": fed, "used": bool(fed),
                    "bill": name if name.endswith(("bill", "costs", "jobs")) else f"{name} bill",
                    "rule": rule(CONNECTIONS, f"{where}.budgets")})
    return out


def bills(ledger: Ledger, first: datetime, end: datetime) -> list[dict]:
    """This month's bill of each key a spend connection read (core.spend `bill`), by connection and key: a month
    connection's one row, a day connection's days summed, in the bill's own currency; the budget that counts it (the
    row's `budget`), or none, with why: no budget names its key, or it bills in another currency than prices.yml."""
    out: dict[tuple, dict] = {}
    for r in ledger.rows(kind="spend"):
        d = r.data
        if not r.id.startswith("bill:") or not first <= r.opened < end or r.cost is None:
            continue
        b = out.setdefault((str(d.get("source")), str(d.get("key")), str(d.get("currency") or "")), {
            "source": d.get("source"), "key": d.get("key"), "currency": d.get("currency") or "", "cost": 0.0,
            "budget": d.get("budget"), "period": d.get("period"), "days": 0, "read": None,
            "rule": rule("core/spend.py", "bill")})
        b["cost"] = round(b["cost"] + r.cost, 6)
        b["days"] += 1 if d.get("period") == "day" else 0
        b["budget"] = b["budget"] or d.get("budget")
        b["read"] = max(b["read"] or "", r.updated.isoformat())
    return [out[k] for k in sorted(out)]


def data(policy: PolicySet, ledger: Ledger, conns: dict, now: datetime) -> dict:
    """Everything Spend shows (above), from the snapshot `ledger`; `conns` the rules' connections.yml."""
    first, end = spend.month_of(now)
    month = f"{first:%Y-%m}"
    rows = {r.data.get("budget"): r for r in spend.current(policy, ledger, now)}
    doc, layer = _raw(policy)
    raw_caps = doc.get("caps") if isinstance(doc.get("caps"), dict) else {}
    feeds = sources(conns, policy.caps)
    names = core_names.names(policy, ledger)
    owners = [p for p in policy.owner if not policy.is_agent(p)]
    budgets, tasks = [], []
    for name, spec in policy.caps.items():
        r = rows.get(name)
        d = r.data if r is not None else {}
        given = raw_caps.get(name) if isinstance(raw_caps.get(name), dict) else {}
        fed = [s for s in feeds if name in s["budgets"]]
        pot = spend.is_pot(spec)
        counts_runs = bool(spec["runs"]) and not pot
        cap = spec.get("month")
        state = spend.budget_state(spec, r, bool(fed))
        key = f"caps.{name}"
        for t in d.get("tasks_over") or []:
            asked = ledger.get(asks.row_id(t["issue"], Event("board", "spend", now, t["issue"], asks.ASKER,
                                                             id=f"spend:{name}:task:{t['issue']}")))
            tasks.append({"issue": t["issue"], "budget": name, "cost": t["cost"], "cap": spec.get("task"),
                          "runs": t["runs"], "unpriced": t.get("unpriced", 0),
                          "ask": {"state": asked.state, "open": asked.closed is None} if asked is not None else None,
                          "rule": rule(FILE, f"{key}.task")})
        ask = ledger.get(d["ask"]) if d.get("ask") else None
        budgets.append({
            "name": name, "state": state, "read_state": r.state if r is not None else None, "currency": d.get("currency") or policy.currency, "month": month,
            "mtd": d.get("mtd"), "cap": cap, "warn": spec["warn"],
            "warn_at": round(cap * spec["warn"], 2) if cap is not None else None, "pace": d.get("pace"),
            "paced": bool(d.get("paced")), "task_cap": spec.get("task"), "runs": d.get("runs", 0),
            "unpriced": d.get("unpriced", 0), "needs": d.get("needs"), "day": d.get("day"),
            "line": spend.reading(r) if r is not None else None, "counts_runs": counts_runs, "pot": pot,
            "models": list(spec.get("models") or []), "sources": [s["name"] for s in fed],
            "asks": spec.get("asks", "warn"), "stops_work": bool(spec.get("stops_work")),
            "ask": {"issue": d.get("ask_issue"), "state": ask.state if ask is not None else None,
                    "open": ask is not None and ask.closed is None, "ids": owners,
                    "who": [names.get(p) or p for p in owners]} if d.get("ask_issue") else None,
            "from": {"cap": _at(layer, FILE, f"{key}.month", "month" in given),
                     "warn": _at(layer, FILE, f"{key}.warn", "warn" in given),
                     "task": _at(layer, FILE, f"{key}.task", "task" in given),
                     "pace": _at(layer, FILE, f"{key}.pace", "pace" in given),
                     "sources": [_at(TEAM, CONNECTIONS, f"{s['where']}.budgets.{name}", True) for s in fed]},
            "over_cap": spend.over_cap(spec, r),
            "rule": rule(FILE, key), "state_rule": rule("core/spend.py", "spend.read"),
            "ask_rule": rule(FILE, f"{key}.asks")})
    month_runs = metrics.measure(policy, ledger, first, min(end, now)) if budgets or policy.subscriptions else {}
    named = sorted({i for b in budgets for i in (rows[b["name"]].data.get("unpriced_issues") or [])
                    if b["name"] in rows})
    return {"read": True, "month": month, "currency": policy.currency, "budgets": budgets, "sources": feeds,
            "bills": bills(ledger, first, end), "tasks_over": tasks,
            "unpriced": {"runs": month_runs.get("unpriced_runs", 0), "issues": named,
                         "rule": rule(METRICS, "unpriced_runs"), "models_rule": rule(FILE, "models")},
            "seats": seats(policy, ledger, month, layer),
            "layer": layer,
            "rules": {"caps": rule(FILE, "caps"), "spend": rule(CONNECTIONS, "spend"),
                      "subscriptions": rule(FILE, "subscriptions"), "reading": rule("core/spend.py", "spend.read"),
                      "over_cap": rule("core/health.py", "over_cap")}}



def seats(policy: PolicySet, ledger: Ledger, month: str, layer: str) -> list[dict]:
    """Each subscription this month (core.spend's `seat:<seat>:<month>` row): its list price beside what is billed for
    the days it covers, and what covers it; the prices.yml values themselves before the day's first reading."""
    out = []
    for name, spec in policy.subscriptions.items():
        r = ledger.get(spend.seat_id(name, month))
        d = r.data if r is not None else {}
        out.append({"name": name, "list": d.get("list"), "billed": d.get("billed"), "list_month": spec["list"],
                    "billed_month": spec["billed"], "covered_by": spec.get("covered_by"), "plan": spec.get("plan"),
                    "provider": spec.get("provider"), "currency": d.get("currency") or policy.currency,
                    "line": spend.seat_line(r) if r is not None else None,
                    "from": _at(layer, FILE, f"subscriptions.{name}", True),
                    "rule": rule(FILE, f"subscriptions.{name}")})
    return out


def renamed(found: dict, names: dict[str, str]) -> dict:
    """Spend as stored, with the people each budget's ask went to named as Multica names them where `names` (people.yml's
    id -> the name the board gives, at a sign-in) has them, as Incidents does."""
    return {**found, "budgets": [{**b, "ask": {**b["ask"], "who": [names.get(i) or w for i, w in zip(b["ask"]["ids"],
                                                                                                b["ask"]["who"])]}}
                                 if b.get("ask") else b for b in found.get("budgets") or []]}


# --- the page's calls (cli/page.py) ------------------------------------------------------------------------------------
def kept(pg, policy: PolicySet):
    """Spend as the page keeps it (core.reads), with the rules' version alone."""
    return "spend", lambda snap, now: data(policy, snap, pg.connections(), now)


def api_spend(call) -> dict:
    """GET /api/spend: Spend, each budget this month with its spend, warn line, cap and pace, the spend connections, the
    tasks over their cap, the runs with no cost and the seats (`data`)."""
    pg = call.page
    if pg.team is None:
        raise page.Refused("Spend reads your ledger, on your stack's page, where you sign in with Multica. Here, mand "
                           "admin shows your rules only.", HTTPStatus.NOT_FOUND)
    policy = pg.team.rules()
    mine = kept(pg, policy)
    with pg.opened() as led:
        out, at = call.screen(led, mine, policy.version)
    return {**renamed(out, pg.names(policy)), "as_of": at, "reading": pg.keeper.reading(mine[0])}


SCREEN = page.Screen("spend", paths={"area:spend": "/reports/spend"},
                     views=("area:spend",), get={"/api/spend": api_spend},
                     kept=(page.Kept(kept, "/api/spend"),))
