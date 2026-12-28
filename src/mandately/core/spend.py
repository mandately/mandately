# SPDX-License-Identifier: BUSL-1.1
"""Spend against caps (STK-2691): once a UTC day, from prices.yml `run_hour_utc` (0, midnight, unless it says), what
each budget in prices.yml `caps:` has spent this month, read from the ledger, and one ask when it is about to pass its
cap. The day's reading runs on the watch's first pass at or after that hour, so a pass that missed it reads at the
next; the asks still to post go out on every pass (the control plane's tools/cost_watch.py `due`, RUN_HOUR_UTC).

A budget counts the agents' runs that finished this month (UTC) and used one of its `models` (every run when it names
none, no run with `runs: false`), each at its cost from prices.yml, and the bills of the keys a spend connection's
`budgets` gives it (adapters.base `Spend`: a model provider's key, or the bill of a tool the team runs on, STK-3008).
Every bill a connection reads is one `spend` row per key and period (`bill:<connection>:<key>:<YYYY-MM-DD>`, its first
day), whether or not a budget names its key, and whether or not the connection has `budgets` at all (STK-3615: the
control plane's cost_watch.py `fact_rows` wrote each provider's days whatever its pots, EUR apart from USD). Each has
the bill's `cost` and `currency`, its `parts` (the measures beside the cost, such as GitHub's minutes) and, for a key a
budget in `caps` names billed in prices.yml's currency, `data.budget` naming that budget. Any other bill has no
`budget`, so no budget counts it, and core.metrics counts only prices.yml's currency: a budget `budgets` names that
`caps` lacks is a reading, not a failure, its keys' bills recorded and counted by no cap (STK-3858). A connection whose provider reports days (`period
= "day"`) has one row per key and UTC day, and the budget's month is the sum of its days (STK-3597: the control plane's
facts, one row per provider and day); one that keeps the month so far only (OpenRouter, Portkey, LiteLLM) has one row
per key and month. The day's pass reads the bills first, with caps or without, so the reading counts them, and a later
read of the same period replaces the amount, never adds to it, except a whole day of a connection that prices past days
at today's prices (`reprices`, Hetzner's estimate), which is written once (the control plane's `hetzner_facts_at`). A
day connection's read starts on the month's first day, or on the day of its newest row when that is earlier, so the last
day of a month is read whole; its first read, with no day row from it yet, starts on prices.yml `backfill_from` when
that is earlier still, across months, once. A bill in another currency than prices.yml, of a key a budget names, is left
out of that budget and named; its row stays, in its currency. The day's reading is one `spend` row per budget and month
(`spend:<budget>:<YYYY-MM>`): month to date (`mtd`), the straight-line pace to the month's end (from its second day),
the cap, and the runs without a cost, counted and named by issue, so a total with any of them is a lower bound. A month
whose runs all lack a cost has no total: the row says what it needs (`needs`), and is never 0. These rows are
Mandately's own reading and carry no `cost`, so core.metrics never counts them as spend.

The row's state: `open`; `warned` once it passes its `warn` share of the month's cap (0.7 unless it says), or its pace
reaches the cap before the month ends (unless it says `pace: false`), the pace only once prices.yml `pace_min_days` of
the month have passed (1 unless it says; the control plane's ASK_MIN_DAYS, 3); `past_cap` once it reaches the cap;
`unknown` when it has no total, since `unknown_since`, carried from the month before when it ended unknown too; `closed`
when the next month's first reading files the next row. The reading shows the pace from the month's second day. The day's pass also closes each bill row and each seat row of
an earlier month, at that month's end, so retention (`spend:` in lifecycle.yml) removes it in time. A task (a request) whose runs pass a
budget's `task` cap is named on the row (`tasks_over`).

With the board's writes on, the owner gets one ask per budget per month, on an issue filed for it. When it comes is the
budget's `asks`: `warn` (unless it says) asks once the row is `warned` or `past_cap`; `cap` makes the warn share a report
(the row's `warned` transition, no ask) and asks at `past_cap`, or, for a cap with `stops_work: true`, once its pace
reaches the cap (the control plane's REPORT_AT and `assess`). `stops_work` also says in the ask that the provider stops
the work at the cap. A budget `unknown` for prices.yml `unknown_days` (off unless it says) gets ONE ask, the same way:
an ask in an earlier month holds it (the control plane's cp/spendrows.py `judge`, `ask_unknown`). And one ask per task
and budget on the task's own issue. A day's second pass reads nothing
again, and an ask that exists is never posted again. The budget's issue is filed once: a filing whose metadata did
not take (adapters.base `PartlyFiled`) still gives the row its key. With writes off, the rows are recorded and nothing is posted.

Estimates (STK-3601): a spend connection that says `estimates = True` (adapters.base `Spend`) gives what a team
measures itself, never a bill: the AI calls its product logged with their own price (the control plane's llm_logs
reads), or its CI jobs and their hours (its `read_ci_jobs`). The day's pass reads it whether or not prices.yml caps
anything, and writes one `spend` row per key and period (`est:<connection>:<key>:<YYYY-MM-DD>`), state `estimated`,
with the amount in `data.estimate` (None for a measure with no price) and the measures in `parts`. The row carries no
`cost` and no `budget`, so no budget counts it and core.metrics never counts it as spend. A later read of a period
replaces it, as a bill's; a connection whose past days never change says `final = True` too, and is read from the day
after its newest row, so a whole day is read once. Its rows close at their month's end, as bills do.

Each spend connection's last good read is a ledger mark (`spend:read:<connection>`), and with prices.yml
`no_reading_h` set (off unless it says), one that has read no bills for that many hours gets one notice per spell
(`silent`, core.notify's `spend.silent`; the control plane's cp/watch/cost.py `stall`). A connection that counts its
paid requests (`requests`, adapters.base `Spend`) has them kept in a mark too (`spend:requests:<connection>`), given back
before each read, so its caps on requests hold across a restart.

Caps pushed back: with the board's writes on, the day's pass lowers the limit of each key a budget names to the
budget's month cap, starting again each UTC month, when the key has no limit or a higher one. A lower limit a person
set stays. Each limit set is a transition on the key's bill row; the connection's own `writes: true` is needed too
(`set_limit` raises WritesOff until then). A connection whose provider holds no limit (`limits = False`: GitHub
Actions, AWS and Hetzner) is never asked to set one: its budget's cap only asks the owner.

Seats (STK-3041): each subscription in prices.yml `subscriptions:` is one `spend` row per seat and UTC month
(`seat:<seat>:<YYYY-MM>`), written by the same daily pass with or without caps: its `cost` the list price, `data.list`
beside it and `data.billed` what is billed (0 while `covered_by` covers it), each for the days of the month from the
seat's `since` (from the month before this one without it), spread evenly over the month's days. This month's row is
written again each day, so an edit to the file holds for the whole month; an earlier month's row is never rewritten,
nor written again once retention removed it.
core.metrics counts the seats' rows as spend, a day's share of the month each, so a window of a week counts a week;
budgets never count them.

Pots (STK-3343, the control plane's money pots: its policy/delegation.json `pots` and `credit_follows`,
tools/delegation.py `pot_of`, `burn` and `pot_check`). A budget with `counts: approved` is a pot: it counts the paid
steps approved from it, as estimates, never a run or a bill, and `kinds` names the other kinds of paid step that draw
on it (`pot_of`). The default pack has none, so no team spends from a pot by default. A plan names its paid step
(core.plans, the `plan` tool's `spend`), and `named` keeps it as one `spend` row per plan comment
(`pot:<request>:<the comment's event id>`). core.delegation `spends` checks it against the pot (`pot_check`: the
request's lineage root's approved steps plus this one against `task`, the UTC month's plus this one against `month`),
puts it to the Reviewer, or asks the owner, and records the outcome on the row: `spend.over_pot`, `spend.proposal`,
`spend.approved` (the burn) or `spend.declined`. The burn (`burn`) is the sum of the approved rows' `data.approved`. The
rows carry no `cost`, so core.metrics never counts an estimate as spend, and the day's reading of a pot counts them alone
(`mtd`), never beside a run or a bill; a spend connection that names a pot under `budgets` is left out and named.
Neither cap asks the owner from the day's reading: each step over a cap asked already, when it was checked. A
`pot <budget> <month>/<task>` word on the control issue (core.control) sets a pot's caps as any budget's.

A box check can draw on a pot too (STK-4783): a pot's `box_checks` rows each give a regular expression (`match`) over a
box check's command and what one run costs (`per_run`), and the first row found in it, pots in the file's order, prices
the check (`box_pot`). Each run that starts is one `spend` row (`box_run`: `pot:<issue>:box:<key>#started:<n>`,
approved and closed as it is made). A run draws first on the approved steps of the same pot on its issue's lineage root
(`root_of`) approved before it, and `burn` counts it only past them (`counted`, STK-6383): a step of 0.90 and its three
runs of 0.30 count 0.90, and a fourth run 0.30 more. Before its box starts, and before each run on it, core.minter asks
`box_refused`: a run the steps still cover starts; else `pot_check` with what it adds, against the month's approved
rows and the task's. Past either cap, nothing starts, and the issue hears why once a month, naming the pot, what it
spent and its cap. Nobody is asked: the cap is the team's own word.
A row that says `record: true` prices a record run, whose pass never merges its change (core.gate `recorded`,
STK-5667).
"""
from __future__ import annotations

import calendar
import fnmatch
import json
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Callable, Iterable

from mandately.adapters.base import Bill, WritesOff, offers
from mandately.core import asks, said
from mandately.core.events import Event
from mandately.core.ledger import Ledger, Row, Transition
from mandately.core.policy import PolicySet
from mandately.evidence import chain

DAY = "spend:day"           # the mark: the UTC day of the last reading
READ = "spend:read:"        # a mark per spend connection: its last good read and its first try ({ok, tried})
EST = "est:"                # an estimate's row: est:<connection>:<key>:<its period's first day>
REQUESTS = "spend:requests:"    # a mark per spend connection that counts its paid requests: the counts it keeps
KEEP_NAMED = 10             # the unpriced runs' issues and the tasks over their cap a row names at most

Post = Callable[..., tuple]     # the watch's ask poster: (ref, text, who, ask)


def row_id(budget: str, month: str) -> str:
    return f"spend:{budget}:{month}"


def seat_id(seat: str, month: str) -> str:
    return f"seat:{seat}:{month}"


def month_of(at: datetime) -> tuple[datetime, datetime]:
    """The UTC month `at` is in: [its first moment, the next month's)."""
    at = at.astimezone(timezone.utc)
    first = at.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    days = calendar.monthrange(first.year, first.month)[1]
    return first, first + timedelta(days=days)


def _models(row: Row) -> list[str]:
    return [str(u.get("model") or "") for u in row.data.get("usage") or [] if isinstance(u, dict)]


def is_pot(spec: dict) -> bool:
    """Does the budget `spec` count the paid steps approved from it (a pot), rather than runs and bills?"""
    return spec.get("counts") == "approved"


def counts(run: Row, spec: dict) -> bool:
    """Does the budget `spec` count this run? Every run, unless it names `models`, then a run that used one of them, or
    says `runs: false`, then none."""
    if spec.get("runs") is False:
        return False
    globs = spec.get("models") or []
    return not globs or any(fnmatch.fnmatchcase(m, g) for m in _models(run) for g in globs)


def _issue(run: Row) -> str | None:
    ref = next((r for r in run.refs if r.startswith("board:")), None)
    return ref.split(":", 1)[1] if ref else None


def _runs(n: int, verb: str = "") -> str:
    """`1 run has`, `2 runs have`: a count of runs with its verb."""
    words = {"has": ("has", "have")}.get(verb)
    return f"{n} run" + ("" if n == 1 else "s") + (f" {words[n != 1]}" if words else "")


def _money(amount: float, currency: str) -> str:
    return f"{currency} {amount:,.2f}".strip()


def budget_state(spec: dict, row: Row | None, fed: bool) -> str:
    """The state a budget of prices.yml `caps` is in, as Spend shows it (STK-5028, from cli/spend_page.py): a budget no
    spend connection feeds (`fed`) that counts no run and is no pot reads 0 every day, so it has no source
    (`no_source`) whatever its row says; else its row's state, or `not_read` before its first reading."""
    if not fed and not spec["runs"] and not is_pot(spec):
        return "no_source"
    return row.state if row is not None else "not_read"


def over_cap(spec: dict, row: Row | None) -> bool:
    """Whether a budget is past its cap this month: its row says `past_cap` and it is no pot (core.health
    `over_cap`'s own test)."""
    return row is not None and row.state == "past_cap" and not is_pot(spec)


def current(policy: PolicySet, ledger: Ledger, now: datetime) -> list[Row]:
    """This month's reading of each budget, as the last pass left it: for core.health and reports."""
    month = f"{month_of(now)[0]:%Y-%m}"
    return [r for r in (ledger.get(row_id(b, month)) for b in policy.caps) if r is not None]


# --- a pass ---------------------------------------------------------------------------------------------------------------
def run(board, policy: PolicySet, ledger: Ledger, now: datetime, post: Post, writes: bool,
        sources: Iterable = ()) -> list[str]:
    """Read once a UTC day (each spend connection in `sources`, then the budgets), lower the keys' limits, then post
    the asks still to post. What a connection or the board did not take, as "<what>: <why>"."""
    sources = list(sources)
    if not policy.caps and not policy.subscriptions and not sources:
        _forget(sources, ledger)                # nothing reads a connection: none has a read to miss
        return []
    day = f"{now.astimezone(timezone.utc):%Y-%m-%d}"
    failed: list[str] = []
    due = now.astimezone(timezone.utc).hour >= policy.spend_rules["run_hour_utc"]     # cost_watch.py `due`
    if ledger.marks(DAY).get(DAY) != day and due:
        seats(policy, ledger, now)
        _forget(sources, ledger)
        for source in sources:                  # every connection, whether or not a budget names its keys
            if _estimates(source):
                failed += estimate(source, policy, ledger, now)
            else:
                failed += bill(source, policy, ledger, now)
        if policy.caps:
            read(policy, ledger, now)
            for source in sources if writes else ():
                if getattr(source, "limits", True) is not False and not _estimates(source):
                    failed += push_caps(source, policy, ledger, now)    # a provider with no limit to set: the cap asks
        _close_months(month_of(now)[0], ledger)
        ledger.set_mark(DAY, day)
    if writes and board is not None:
        for row in current(policy, ledger, now):
            if is_pot(policy.caps.get(row.data.get("budget"), {})):
                continue                        # each step over a pot's cap was asked about when it was checked
            _ask_month(row, board, policy, ledger, now, post, failed)
            for task in row.data.get("tasks_over") or []:
                _ask_task(row, task, policy, ledger, now, post, failed)
    return failed


def read(policy: PolicySet, ledger: Ledger, now: datetime) -> list[Row]:
    """The day's reading of every budget: one row each for this month, the month before closed."""
    first, end = month_of(now)
    month = f"{first:%Y-%m}"
    runs = [r for r in ledger.rows(kind="run") if r.closed is not None and first <= r.closed < now]
    bills = [r for r in ledger.rows(kind="spend") if r.cost is not None and r.data.get("budget")
             and not r.data.get("reading") and first <= r.opened < min(end, now)]     # in the month its period began
    elapsed = (now - first).total_seconds() / 86400
    out = []
    for budget, spec in policy.caps.items():
        mine = [r for r in runs if counts(r, spec)]
        priced = [r for r in mine if r.cost is not None]
        unpriced = [r for r in mine if r.cost is None]
        billed = [r for r in bills if r.data["budget"] == budget]
        if is_pot(spec):                        # a pot counts its approved steps alone, never a run or a bill
            mtd = burn(budget, ledger, month=month)
        else:
            mtd = None if unpriced and not priced and not billed else \
                round(sum(r.cost for r in priced) + sum(r.cost for r in billed), 6)
        pace = round(mtd / elapsed * (end - first).days, 2) if mtd is not None and elapsed >= 1 else None
        cap = spec.get("month")
        paced = bool(spec.get("pace", True) and pace is not None and cap is not None and pace >= cap
                     and elapsed >= policy.spend_rules["pace_min_days"])
        if mtd is None:
            state = "unknown"
        elif cap is not None and mtd >= cap:
            state = "past_cap"
        elif cap is not None and (mtd >= spec["warn"] * cap or paced):
            state = "warned"
        else:
            state = "open"
        needs = None
        if mtd is None:
            no_usage = sum(1 for r in unpriced if not r.data.get("usage"))
            models = sorted({m for r in unpriced for m in _models(r)} - {""})
            needs = (f"a price in prices.yml for {', '.join(models)}" if models else "") + \
                (" and " if models and no_usage else "") + \
                (f"the token usage of {_runs(no_usage)}, which your board does not report" if no_usage else "")
        row = ledger.get(row_id(budget, month))
        before = row.state if row is not None else None
        if row is None:
            row = Row(id=row_id(budget, month), kind="spend", state=state, opened=first, updated=now, owner="owner")
        prior = dict(row.data)
        since = None
        if state == "unknown":
            since = prior.get("unknown_since") if before == "unknown" else \
                _unknown_since(budget, month_of(first - timedelta(days=1))[0], ledger) if before is None else None
            since = since or now.isoformat()
        row.state, row.updated = state, now
        row.data = {**prior, "reading": True, "budget": budget, "month": month, "currency": policy.currency,
                    "mtd": mtd, "pace": pace, "paced": paced, "unknown_since": since, "cap": cap,
                    "task_cap": spec.get("task"), "warn": spec["warn"],
                    "runs": len(mine), "unpriced": len(unpriced),
                    "unpriced_issues": sorted({i for i in map(_issue, unpriced) if i})[:KEEP_NAMED],
                    "needs": needs, "day": f"{now:%Y-%m-%d}", "tasks_over": _tasks_over(spec, mine, ledger, prior)}
        ledger.put(row)
        if state != before:
            ledger.record(Transition(row.id, now, state, asks.ASKER.id, asks.ASKER.type, from_state=before,
                                     event=f"{row.id}@{now:%Y-%m-%d}", verdict="record",
                                     rule=policy.rule(f"prices.yml: caps.{budget}"), reason=reading(row)))
        _close_before(budget, month, first, ledger)
        out.append(row)
    return out


def _unknown_since(budget: str, first: datetime, ledger: Ledger) -> str | None:
    """When the budget's row for the month that starts at `first` became `unknown`, if that month's reading ended
    there: a spell that goes on into the next month keeps its start."""
    row = ledger.get(row_id(budget, f"{first:%Y-%m}"))
    return row.data.get("unknown_since") if row is not None and row.data.get("mtd", 0) is None else None


# --- the seats -------------------------------------------------------------------------------------------------------
def seats(policy: PolicySet, ledger: Ledger, now: datetime) -> list[Row]:
    """Each subscription's row for this month, and for each earlier month from its `since` (else the month before
    this one) that has none yet: the rows written."""
    this, end = month_of(now)
    out = []
    for seat, spec in policy.subscriptions.items():
        since = datetime.fromisoformat(spec["since"]).replace(tzinfo=timezone.utc) if spec.get("since") else \
            month_of(this - timedelta(days=1))[0]
        if since >= end:
            continue                            # a seat that starts after this month
        first = month_of(since)[0]
        while first <= this:
            nxt = month_of(first)[1]
            row = ledger.get(seat_id(seat, f"{first:%Y-%m}"))
            if first == this or row is None and not _erased(seat_id(seat, f"{first:%Y-%m}"), ledger):
                out.append(_seat(seat, spec, max(first, since), nxt, row, policy, ledger, now))
            first = nxt
    return out


def _erased(rid: str, ledger: Ledger) -> bool:
    """Did retention remove this row? Its erasure record stays under its id."""
    return any(chain.is_erasure(t) for t in ledger.transitions(rid))


def _seat(seat: str, spec: dict, lo: datetime, end: datetime, row: Row | None, policy: PolicySet, ledger: Ledger,
          now: datetime) -> Row:
    """One seat's row for the month that ends at `end`, from `lo`: its list and billed prices for those days."""
    first, _ = month_of(lo)
    month, share = f"{first:%Y-%m}", (end - lo).days / (end - first).days
    rid = seat_id(seat, month)
    new = row is None
    if new:
        row = Row(id=rid, kind="spend", state="seat", opened=lo, updated=now, owner="owner")
    row.opened, row.updated = lo, now
    row.cost = round(spec["list"] * share, 6)
    row.data = {**row.data, "seat": seat, "month": month, "currency": policy.currency,
                "list": row.cost, "billed": round(spec["billed"] * share, 6), "covered_by": spec.get("covered_by"),
                "list_month": spec["list"], "billed_month": spec["billed"], "provider": spec.get("provider"),
                "plan": spec.get("plan"), "since": lo.isoformat(), "until": end.isoformat()}
    ledger.put(row)
    if new:
        ledger.record(Transition(rid, now, "seat", asks.ASKER.id, asks.ASKER.type, event=f"{rid}#seat",
                                 verdict="record", rule=policy.rule(f"prices.yml: subscriptions.{seat}"),
                                 reason=seat_line(row)))
    return row


def seat_line(row: Row) -> str:
    """A seat's month as one line a person reads."""
    d, cur = row.data, row.data.get("currency") or ""
    covered = f", covered by {d['covered_by']}" if d.get("covered_by") else ""
    return (f"{d['seat']}: {_money(d['list'], cur)} at list price for {_month_name(d['month'])}, "
            f"{_money(d['billed'], cur)} billed{covered}.")


# --- the spend connections ---------------------------------------------------------------------------------------------
def bill_id(source: str, key: str, since: datetime) -> str:
    """A bill's row, named by its period's first day: a day's own, or a month's first. A connection that moves from
    month bills to day bills rewrites the month's row as its first day's, so nothing counts twice."""
    return f"bill:{source}:{key}:{since.astimezone(timezone.utc):%Y-%m-%d}"


def estimate_id(source: str, key: str, since: datetime) -> str:
    """An estimate's row, named by its period's first day, as a bill's."""
    return f"{EST}{source}:{key}:{since.astimezone(timezone.utc):%Y-%m-%d}"


def _daily(source) -> bool:
    return getattr(source, "period", "month") == "day"


def _estimates(source) -> bool:
    """Does the connection give estimates of its own (`estimates = True`), never a bill a budget counts?"""
    return getattr(source, "estimates", False) is True


def _since(source, policy: PolicySet, ledger: Ledger, first: datetime) -> datetime:
    """Where a connection's read starts: the month's first day, and for a day connection the day of its newest day row
    when that is earlier (the days it left partial), or prices.yml `backfill_from` on its first read, when that is
    earlier. A day connection whose past days never change (`final = True`) starts the day after its newest row."""
    if not _daily(source):
        return first
    head = f"{EST if _estimates(source) else 'bill:'}{source.name}:"
    days = [r.opened for r in ledger.rows(kind="spend") if r.id.startswith(head) and r.data.get("period") == "day"]
    if days and getattr(source, "final", False) is True:
        return max(days) + timedelta(days=1)
    if days:
        return min(first, max(days))
    back = policy.spend_rules.get("backfill_from")
    return min(first, datetime.fromisoformat(back).replace(tzinfo=timezone.utc)) if back else first


def _keys(source, policy: PolicySet) -> tuple[dict[str, str], list[str]]:
    """{key: budget} for the budgets the connection names that prices.yml caps, and a line for each that is a pot. A
    budget the caps lack is a reading, not a failure (STK-3858): its key's bills are recorded, counted by no cap."""
    out, failed = {}, []
    for budget, key in dict(getattr(source, "budgets", None) or {}).items():
        if budget in policy.caps and is_pot(policy.caps[budget]):
            failed.append(f"spend {source.name}: `budgets` names {budget}, a pot, which counts the paid steps approved "
                          "from it and never a bill")
        elif budget in policy.caps:
            out[key] = budget
    return out, failed


def bill(source, policy: PolicySet, ledger: Ledger, now: datetime) -> list[str]:
    """This month's bills from one spend connection, by day where it reports days: a `spend` row for every bill it
    returns, in its own currency. A bill in prices.yml's currency of a key a budget names carries `data.budget`, and
    that budget counts it; any other carries none, and no budget counts it. A read that fails changes no row. What a
    budget left out, as "<what>: <why>"."""
    keys, failed = _keys(source, policy)
    first = _since(source, policy, ledger, month_of(now)[0])
    counted = isinstance(getattr(source, "requests", None), dict)
    if counted:                                 # the requests it made before this process, as the ledger keeps them
        kept = said._read(ledger.marks(REQUESTS + source.name).get(REQUESTS + source.name)) or {}
        source.requests = {**{str(k): int(v) for k, v in kept.items()},
                           **{k: max(v, int(kept.get(k, 0))) for k, v in source.requests.items()}}
    try:
        bills = source.usage(first, now)
    except Exception as err:  # noqa: BLE001 - a failed read is tried again on the next day's pass, never taken as 0
        _read(source.name, False, ledger, now)
        return failed + [f"spend {source.name}: the bills were not read: {err}"]
    finally:
        if counted:
            ledger.set_mark(REQUESTS + source.name, json.dumps(source.requests, sort_keys=True))
    _read(source.name, True, ledger, now)
    billed = {b.key for b in bills if isinstance(b, Bill)}
    failed += [f"spend {source.name}: no bill for {key}, the key `budgets` names for {budget}: check its name"
               for key, budget in keys.items() if key not in billed]
    for b in bills:
        if not isinstance(b, Bill):
            continue
        budget = keys.get(b.key)
        if budget is not None and b.currency != policy.currency:
            line = (f"spend {source.name}: {b.key} bills in {b.currency}, and prices.yml counts in "
                    f"{policy.currency or 'no currency'}, so its bill is left out of {budget}")
            failed += [] if line in failed else [line]      # once a key, not once a day
            budget = None                       # recorded in its own currency, counted by no budget
        rid = bill_id(source.name, b.key, b.since)
        row = ledger.get(rid)
        new = row is None
        if new and _erased(rid, ledger):
            continue                            # retention removed it: never written again
        if not new and getattr(source, "reprices", False) and row.data.get("period") == "day" \
                and datetime.fromisoformat(row.data["until"]) - row.opened >= timedelta(days=1):
            continue                            # a whole day priced already: today's prices never reprice it
        if new:
            row = Row(id=rid, kind="spend", state="billed", opened=b.since, updated=now, owner="owner")
        row.cost, row.updated = round(float(b.cost), 6), now
        row.data = {**{k: v for k, v in row.data.items() if k != "budget"}, **({"budget": budget} if budget else {}),
                    "source": source.name, "key": b.key, "currency": b.currency,
                    "since": b.since.isoformat(), "until": b.until.isoformat(), "limit": b.limit, "reset": b.reset,
                    "period": "day" if _daily(source) else "month",
                    "parts": {k: round(float(v), 6) for k, v in b.parts.items()} if b.parts else None}
        ledger.put(row)
        if new:
            ledger.record(Transition(rid, now, "billed", asks.ASKER.id, asks.ASKER.type, event=f"{rid}#billed",
                                     verdict="record",
                                     rule=policy.rule(f"prices.yml: caps.{budget}") if budget else "spend.billed",
                                     reason=f"{source.name} bills {b.key} to the {budget} budget." if budget else
                                     f"{source.name} bills {b.key} in {b.currency}, which no budget counts."))
    return failed


def estimate(source, policy: PolicySet, ledger: Ledger, now: datetime) -> list[str]:
    """This month's estimates from one connection that gives them (`estimates = True`), by day where it reports days,
    as `spend` rows no budget counts: no `cost`, the amount in `data.estimate`. A read that fails changes no row. What
    went wrong, as "<what>: <why>"."""
    since = _since(source, policy, ledger, month_of(now)[0])
    if since >= now:
        return []                               # a whole day read once already: nothing new before tomorrow
    try:
        got = source.usage(since, now)
    except Exception as err:  # noqa: BLE001 - a failed read is tried again on the next day's pass, never taken as 0
        _read(source.name, False, ledger, now)
        return [f"spend {source.name}: the estimates were not read: {err}"]
    _read(source.name, True, ledger, now)
    rule = policy.rule(f"connections.yml: spend {source.name}")
    for b in got:
        if not isinstance(b, Bill):
            continue
        rid = estimate_id(source.name, b.key, b.since)
        row = ledger.get(rid)
        new = row is None
        if new and _erased(rid, ledger):
            continue                            # retention removed it: never written again
        if new:
            row = Row(id=rid, kind="spend", state="estimated", opened=b.since, updated=now, owner="owner")
        row.cost, row.updated = None, now       # an estimate is never spend: no budget and no measure counts it
        row.data = {**row.data, "estimate": None if b.cost is None else round(float(b.cost), 6), "source": source.name,
                    "key": b.key, "currency": b.currency, "since": b.since.isoformat(), "until": b.until.isoformat(),
                    "period": "day" if _daily(source) else "month",
                    "parts": {k: round(float(v), 6) for k, v in b.parts.items()} if b.parts else None}
        ledger.put(row)
        if new:
            ledger.record(Transition(rid, now, "estimated", asks.ASKER.id, asks.ASKER.type, event=f"{rid}#estimated",
                                     verdict="record", rule=rule,
                                     reason=f"{source.name} estimates {b.key} for {b.since:%Y-%m-%d}, never a bill."))
    return []


def _read(name: str, ok: bool, ledger: Ledger, now: datetime) -> None:
    """Keep a read of the connection `name`: its last good read and its first try."""
    was = said._read(ledger.marks(READ + name).get(READ + name)) or {}
    ledger.set_mark(READ + name, json.dumps({"ok": now.isoformat() if ok else was.get("ok"),
                                             "tried": was.get("tried") or now.isoformat()}))


def _forget(sources: list, ledger: Ledger) -> None:
    """Drop the marks of a connection the rules no longer read bills from: it has no read to miss."""
    named = {s.name for s in sources}
    for prefix in (READ, REQUESTS):
        for name in ledger.marks(prefix):
            if name.removeprefix(prefix) not in named:
                ledger.set_mark(name, None)


def silent(policy: PolicySet, ledger: Ledger, now: datetime) -> list[tuple[str, datetime | None, datetime]]:
    """The spend connections that have read no bills for prices.yml `no_reading_h`: (its name, its last good read or
    None, the start of the silence: that read, else its first try). [] while the key is off."""
    hours = policy.spend_rules.get("no_reading_h")
    if not hours:
        return []
    out = []
    for name, raw in sorted(ledger.marks(READ).items()):
        d = said._read(raw) or {}
        ok = datetime.fromisoformat(d["ok"]) if d.get("ok") else None
        last = ok or (datetime.fromisoformat(d["tried"]) if d.get("tried") else None)
        if last is not None and now - last >= timedelta(hours=hours):
            out.append((name.removeprefix(READ), ok, last))
    return out


def push_caps(source, policy: PolicySet, ledger: Ledger, now: datetime) -> list[str]:
    """Lower each named key's limit to its budget's month cap, when the key has no limit or a higher one, as this
    month's bill row shows it. What the provider did not take, as "<what>: <why>"."""
    keys, failed = _keys(source, policy)
    first, _ = month_of(now)
    for key, budget in keys.items():
        row = ledger.get(bill_id(source.name, key, first))
        cap = policy.caps[budget].get("month")
        if row is None or cap is None or row.data.get("currency") != policy.currency:
            continue                            # no bill this month to read the limit from, or one left out
        was = row.data.get("limit")
        if was is not None and was <= cap:
            continue                            # a limit as low as the cap, or lower, stays
        try:
            held = source.set_limit(key, cap)
        except (WritesOff, NotImplementedError):
            return failed
        except Exception as err:  # noqa: BLE001 - a limit the provider refused is tried again on the next day's pass
            failed.append(f"spend {source.name}: the limit of {key} was not set: {err}")
            continue
        row.data = {**row.data, "limit": held, "reset": "monthly", "limit_set": now.isoformat()}
        row.updated = now
        ledger.put(row)
        cur = policy.currency
        ledger.record(Transition(row.id, now, row.state, asks.ASKER.id, asks.ASKER.type, from_state=row.state,
                                 event=f"{row.id}#limit@{now:%Y-%m-%d}", verdict="record",
                                 rule=policy.rule(f"prices.yml: caps.{budget}"),
                                 reason=f"Set the {source.name} key {key}'s limit to {_money(held, cur)} a month, the "
                                        f"{budget} budget's cap. It was "
                                        f"{'none' if was is None else _money(was, cur)}."))
    return failed


def _tasks_over(spec: dict, runs: list[Row], ledger: Ledger, prior: dict) -> list[dict]:
    """The tasks with a run this month whose runs, all of them, cost more than the budget's task cap."""
    cap = spec.get("task")
    if cap is None:
        return []
    asked = {t["issue"]: t for t in prior.get("tasks_over") or []}
    issues = sorted({i for i in map(_issue, runs) if i})
    every = [r for r in ledger.rows(kind="run") if counts(r, spec)]
    out = []
    for issue in issues:
        mine = [r for r in every if _issue(r) == issue]
        cost = round(sum(r.cost for r in mine if r.cost is not None), 6)
        if cost > cap:
            out.append({**asked.get(issue, {}), "issue": issue, "cost": cost, "runs": len(mine),
                        "unpriced": sum(1 for r in mine if r.cost is None)})
    return out


def _close_before(budget: str, month: str, first: datetime, ledger: Ledger) -> None:
    for row in ledger.rows(kind="spend", open_only=True):
        if row.data.get("reading") and row.data.get("budget") == budget and row.data.get("month", "") < month \
                and row.closed is None:
            frm = row.state
            row.state, row.closed, row.outcome, row.updated = "closed", first, "month ended", max(row.updated, first)
            ledger.put(row)
            ledger.record(Transition(row.id, first, "closed", asks.ASKER.id, asks.ASKER.type, from_state=frm,
                                     event=f"{row.id}#closed", verdict="record", rule="spend.closed",
                                     reason=f"{row.data['month']} ended."))


def _close_months(first: datetime, ledger: Ledger) -> None:
    """Close each bill, estimate and seat row of a month before this one, at the end of its month: a bill is read for
    this month's days (and the day its newest row left partial) and an earlier month's seat row is never rewritten, so
    neither changes again, and retention can remove it (STK-3012)."""
    for row in ledger.rows(kind="spend", open_only=True):
        if row.id.startswith(("bill:", "seat:", EST)) and row.closed is None and row.opened < first:
            frm, end = row.state, month_of(row.opened)[1]
            row.state, row.closed, row.outcome, row.updated = "closed", end, "month ended", max(row.updated, end)
            ledger.put(row)                     # recorded no earlier than the row: a month written after it ended
            ledger.record(Transition(row.id, row.updated, "closed", asks.ASKER.id, asks.ASKER.type, from_state=frm,
                                     event=f"{row.id}#closed", verdict="record", rule="spend.closed",
                                     reason=f"{_month_name(f'{row.opened:%Y-%m}')} ended."))


def reading(row: Row) -> str:
    """The day's reading as one line a person reads."""
    d, cur = row.data, row.data.get("currency") or ""
    if d.get("mtd") is None:
        return f"{d['budget']}: no total for {d['month']}. It needs {d.get('needs') or 'the cost of its runs'}."
    text = f"{d['budget']}: {_money(d['mtd'], cur)} spent in {d['month']}"
    if d.get("cap") is not None:
        text += f" of its {_money(d['cap'], cur)} cap"
    if d.get("pace") is not None:
        text += f", {_money(d['pace'], cur)} at this pace by the month's end"
    text += "."
    if d.get("unpriced"):
        text += f" {_runs(d['unpriced'], 'has')} no cost, so this is a lower bound."
    return text


# --- the asks ----------------------------------------------------------------------------------------------------------
def _month_name(month: str) -> str:
    return datetime.strptime(month, "%Y-%m").strftime("%B %Y")


def _day_name(at: str) -> str:
    day = datetime.fromisoformat(at).astimezone(timezone.utc)
    return f"{day.day} {day:%B %Y}"


def _ask_month(row: Row, board, policy: PolicySet, ledger: Ledger, now: datetime, post: Post,
               failed: list[str]) -> None:
    """One ask per budget and month, on an issue filed for it, once the budget is past its warn share or its pace
    (`asks: warn`), or at its cap or a pace that reaches a cap that stops the work (`asks: cap`); or the one ask for a
    budget `unknown` for `unknown_days`."""
    d = row.data
    if row.state == "unknown":
        _ask_unknown(row, board, policy, ledger, now, post, failed)
        return
    spec = policy.caps.get(d["budget"], {})
    at_cap, stops = spec.get("asks", "warn") == "cap", bool(spec.get("stops_work"))
    due = row.state == "past_cap" or row.state == "warned" and (not at_cap or stops and d.get("paced"))
    if not due or d.get("ask") or not offers(board, "issues"):
        return                                  # not yet, asked already, or a board that cannot file an issue
    who = [p for p in policy.owner if not policy.is_agent(p)]
    cur, month = d.get("currency") or "", _month_name(d["month"])
    pace = f" At this pace it spends {_money(d['pace'], cur)} by the end of the month." if d.get("pace") else ""
    lower = f" {_runs(d['unpriced'], 'has')} no cost, so the total is a lower bound." if d.get("unpriced") else ""
    share = round(100 * d["mtd"] / d["cap"]) if d.get("cap") else 0
    if not d.get("ask_issue"):
        if asks.issue_for(board, d, "ask_issue", f"Spend: {d['budget']} at {share}% of its cap for {month}",
                          f"{reading(row)}\n\nFiled by Mandately from the daily spend reading. The ask below waits for "
                          "the owner.", failed, f"spend {d['budget']}") is None:
            return
        ledger.put(row)
    issue = d["ask_issue"]
    rule = policy.rule(f"prices.yml: caps.{d['budget']}")
    paces = spec.get("pace", True)
    when = (f"at the cap{', or when the pace reaches it' if paces and stops else ''}" if at_cap else
            f"at {round(100 * d['warn'])}% of the cap{', or when the pace reaches it' if paces else ''}")
    stop = " At the cap, the provider stops the work until the next month." if stops else ""
    ask = asks.Ask(ref=issue, needs="owner", who=who, on_issue=True,
                   what=f"The {d['budget']} budget has spent {_money(d['mtd'], cur)} of its {_money(d['cap'], cur)} "
                        f"cap for {month}.{pace}{lower}{stop}",
                   why=f"Your rules ask you {when} ({rule}).",
                   move=(f"change `caps.{d['budget']}` in prices.yml by pull request", "the next reading uses it"),
                   options=[("go", "the work goes on at this pace, and this ask closes")], recommended="go",
                   if_no_answer=("the work goes on until the cap, where the provider stops it. " if stops else
                                 "the work goes on. ")
                                + f"Spend is read again each day, and nobody is asked again about {d['budget']} in "
                                  f"{month}.")
    made = asks.tried(ask, Event("board", "spend", now, issue, asks.ASKER, id=f"{row.id}#ask"), rule, now, post,
                      ledger, failed)
    if made is not None:
        d["ask"] = made.id
        ledger.put(row)


def _ask_unknown(row: Row, board, policy: PolicySet, ledger: Ledger, now: datetime, post: Post,
                 failed: list[str]) -> None:
    """The one ask for a budget with no total for prices.yml `unknown_days`, on an issue filed for it: never again
    once a row of the budget, this month's or an earlier one's, holds such an ask."""
    d, days = row.data, policy.spend_rules.get("unknown_days")
    if days is None or not d.get("unknown_since") or d.get("unknown_ask") \
            or now - datetime.fromisoformat(d["unknown_since"]) < timedelta(days=days) \
            or not offers(board, "issues"):
        return                                  # off, not yet, asked already, or a board that cannot file an issue
    if any(r.data.get("unknown_ask") for r in ledger.rows(kind="spend")
           if r.data.get("reading") and r.data.get("budget") == d["budget"]):
        return                                  # asked in an earlier month: one ask, not one a month
    if not d.get("unknown_issue"):
        if asks.issue_for(board, d, "unknown_issue", f"Spend: {d['budget']} has no total",
                          f"{reading(row)}\n\nFiled by Mandately from the daily spend reading. The ask below waits for "
                          "the owner.", failed, f"spend {d['budget']}") is None:
            return
        ledger.put(row)
    issue, n = d["unknown_issue"], f"{days:g}"
    rule = policy.rule("prices.yml: unknown_days")
    ask = asks.Ask(ref=issue, needs="owner", who=[p for p in policy.owner if not policy.is_agent(p)], on_issue=True,
                   what=f"The {d['budget']} budget has had no total since {_day_name(d['unknown_since'])}. It "
                        f"needs {d.get('needs') or 'the cost of its runs'}.",
                   why=f"Your rules ask you once a budget has no total for {n} days ({rule}).",
                   move=("give it what it needs, such as a price in prices.yml by pull request",
                         "the next reading counts it"),
                   options=[("go", "the budget stays without a total, and this ask closes")], recommended="go",
                   if_no_answer=f"nothing changes. Each day's reading names what {d['budget']} needs, and nobody is "
                                "asked about it again.")
    made = asks.tried(ask, Event("board", "spend", now, issue, asks.ASKER, id=f"{row.id}#unknown"), rule, now, post,
                      ledger, failed)
    if made is not None:
        d["unknown_ask"] = made.id
        ledger.put(row)


def _ask_task(row: Row, task: dict, policy: PolicySet, ledger: Ledger, now: datetime, post: Post,
              failed: list[str]) -> None:
    """One ask per task and budget, on the task's own issue, once its runs pass the budget's task cap."""
    issue, d = task["issue"], row.data
    raised = Event("board", "spend", now, issue, asks.ASKER, id=f"spend:{d['budget']}:task:{issue}")
    if ledger.get(asks.row_id(issue, raised)) is not None or ledger.get(f"board:{issue}") is None:
        return                                  # asked already, or an issue the ledger does not hold
    cur = d.get("currency") or ""
    rule = policy.rule(f"prices.yml: caps.{d['budget']}.task")
    lower = f" {_runs(task['unpriced'], 'has')} no cost, so this is a lower bound." if task.get("unpriced") else ""
    ask = asks.Ask(ref=issue, needs="owner", who=[p for p in policy.owner if not policy.is_agent(p)],
                   what=f"The agents' runs on {issue} have cost {_money(task['cost'], cur)}, past the "
                        f"{d['budget']} cap of {_money(d['task_cap'], cur)} for one task.{lower}",
                   why=f"Your rules cap what one task may spend ({rule}).",
                   options=[("hold", "its changes wait to merge until a later word, and this ask closes"),
                            ("go", "its work goes on, and this ask closes")],
                   recommended="hold", if_no_answer=f"work on {issue} goes on. Nobody is asked again about it.")
    asks.tried(ask, raised, rule, now, post, ledger, failed)


# --- the pots (STK-3343) -----------------------------------------------------------------------------------------------
POT = "pot:"                    # a paid step's row: pot:<request>:<the plan comment's event id>
NAMED = "spend.named"           # a plan named a paid step: it waits for the pot check
OVER = "spend.over_pot"         # the control plane's `spend over pot`: past a cap, or no pot, so the owner is asked
PROPOSAL = "spend.proposal"     # its `proposal spend`: inside the caps, so the Reviewer is asked
BOX_RUN = "spend.box_run"       # a paid box check's run, recorded against its pot as it starts (`box_run`)
BOX_OVER = "spend.box_over"     # a paid box check refused before it starts: its pot's cap would pass (`box_refused`)
APPROVED = "spend.approved"     # its `spend approved`: the burn
DECLINED = "spend.declined"     # its `spend declined`: the Reviewer objected or did not answer, or the owner held it
REVIEWED = ("spend.reviewed.agree", "spend.reviewed.object", "spend.reviewed.late")   # the Reviewer's answer
WAITING = ("named", "proposal", "over_pot", "declined")     # an open step's states: settled is closed
LINE = re.compile(r"^SPEND \((?P<kind>[a-z0-9][a-z0-9-]*)\): (?:(?P<currency>[A-Z]{3}) )?(?P<usd>\d{1,6}(?:\.\d{1,2})?)"
                  r": (?P<what>\S.{0,199})$")


@dataclass(frozen=True)
class Step:
    kind: str                   # the pot, or a kind of paid step that draws on one
    usd: float                  # the estimate, in prices.yml's currency
    what: str                   # what it buys, one line


def line(step: Step, currency: str) -> str:
    """A plan's paid step as its comment holds it: the control plane's `SPEND (<kind>): ...` shape."""
    return f"SPEND ({step.kind}): {(currency + ' ') if currency else ''}{step.usd:.2f}: {step.what}"


def parse(body: str | None) -> Step | None:
    """The paid step a plan comment names (`line`), or None."""
    for ln in (body or "").splitlines():
        m = LINE.match(ln.strip())
        if m:
            return Step(m["kind"], float(m["usd"]), m["what"].strip())
    return None


def pot_of(kind: str, policy: PolicySet) -> str | None:
    """The pot a paid step of `kind` draws on: a budget with `counts: approved` by that name, or the one whose `kinds`
    lists it (tools/delegation.py `pot_of`); None when none does."""
    pots = {b: c for b, c in policy.caps.items() if is_pot(c)}
    if kind in pots:
        return kind
    return next((b for b, c in pots.items() if kind in c.get("kinds") or ()), None)


def step_id(request: str, comment: str) -> str:
    return f"{POT}{request}:{comment}"


def steps(ledger: Ledger) -> list[Row]:
    """Every paid step a plan named, oldest first."""
    return sorted((r for r in ledger.rows(kind="spend") if r.id.startswith(POT)), key=lambda r: (r.opened, r.id))


def burn(pot: str, ledger: Ledger, root: str | None = None, month: str | None = None) -> float:
    """What was approved from `pot` (tools/delegation.py `burn`): on the request `root` and/or in the UTC month `month`
    (YYYY-MM) of its approval. Estimates as approved, never bills; a box check's run only past its request's steps
    (`counted`)."""
    total = 0.0
    for r, usd in counted(pot, ledger)[0]:
        d = r.data
        if month and not str(d.get("approved_at", "")).startswith(month):
            continue
        if root and d.get("root") != root:
            continue
        total += usd
    return round(total, 2)


def counted(pot: str, ledger: Ledger) -> tuple[list[tuple[Row, float]], dict[str, float]]:
    """Each approved row of `pot`, in the order of approval, with what it counts, and what each request's approved
    steps still cover: a plan's step counts its whole amount, and a box check's run draws on its request's steps
    approved before it, counting only what they no longer cover (STK-6383: a step and its runs counted once)."""
    out, left = [], {}
    for r in sorted((r for r in steps(ledger) if r.state == "approved" and r.data.get("pot") == pot),
                    key=lambda r: (str(r.data.get("approved_at", "")), r.id)):
        root, usd = r.data.get("root"), float(r.data.get("usd") or 0)
        drawn = min(usd, left.get(root, 0.0)) if r.data.get("box") else -usd
        left[root] = round(left.get(root, 0.0) - drawn, 2)
        out.append((r, round(usd - max(drawn, 0.0), 2)))
    return out, left


def pot_check(policy: PolicySet, ledger: Ledger, kind: str, usd: float, root: str,
              now: datetime) -> tuple[bool, str | None, str, dict]:
    """Does a paid step of `usd` on the request `root` fit its pot now (tools/delegation.py `pot_check`)? (ok, the pot,
    why not, the figures: the task's and the month's burn after it, beside their caps, None where the pot has no
    such cap)."""
    pot = pot_of(kind, policy)
    cur = policy.currency
    if pot is None:
        named = sorted(b for b, c in policy.caps.items() if is_pot(c))
        return False, None, (f"no pot pays for `{kind}`: prices.yml has " +
                             (f"the pots {', '.join(named)}" if named else "no pot")), {}
    caps = policy.caps[pot]
    task_after = round(burn(pot, ledger, root=root) + usd, 2)
    month_after = round(burn(pot, ledger, month=f"{now.astimezone(timezone.utc):%Y-%m}") + usd, 2)
    figures = {"task": task_after, "task_cap": caps.get("task"), "month": month_after, "month_cap": caps.get("month")}
    if caps.get("task") is not None and task_after > caps["task"]:
        return False, pot, (f"the task would reach {_money(task_after, cur)} of its {_money(caps['task'], cur)} "
                            "cap"), figures
    if caps.get("month") is not None and month_after > caps["month"]:
        return False, pot, (f"the month would reach {_money(month_after, cur)} of the {_money(caps['month'], cur)} "
                            "pot"), figures
    return True, pot, "", figures


def box_pot(command: str | None, policy: PolicySet, record: bool = False) -> tuple[str, float] | None:
    """The pot a box check whose command is `command` draws on, and what one run costs: the first row of a pot's
    `box_checks` whose `match` is found in it, pots in prices.yml's order (STK-4783); None for a check no row prices.
    With `record`, None too when that row does not say it records (`record: true`, core.gate `recorded`, STK-5667)."""
    got = next(((name, each, rec) for name, c in policy.caps.items() for pattern, each, rec in c.get("box_checks") or ()
                if pattern.search(command)), None) if command else None
    return got[:2] if got and (got[2] or not record) else None


def root_of(issue: str, ledger: Ledger) -> str:
    """The key of the root of issue `issue`'s lineage: the request a task cap counts on."""
    from mandately.core import engine           # the engine reads the plans, which read this module
    row = ledger.get(f"board:{issue}")
    return engine.lineage(row.id, row.data.get("parent"), ledger)[-1].removeprefix("board:") if row else issue


def box_refused(issue: str, pot: str, usd: float, policy: PolicySet, ledger: Ledger, now: datetime) -> str | None:
    """Why a run of a paid box check on `issue`, of `usd` from `pot`, may not start now, in a sentence that names the
    pot, what it spent so far and its cap (`pot_check`: this month's runs and steps plus what this one adds past
    `month`, or the task's past `task`); None when it fits. A run its request's approved steps still cover adds
    nothing and starts (`counted`, STK-6383)."""
    root = root_of(issue, ledger)
    adds = round(max(usd - counted(pot, ledger)[1].get(root, 0.0), 0.0), 2)
    ok, _, _, fig = pot_check(policy, ledger, pot, adds, root, now)
    if ok or not adds:
        return None
    cur = policy.currency
    over = "month" if fig.get("month_cap") is not None and fig["month"] > fig["month_cap"] else "task"
    spent, cap = _money(round(fig[over] - adds, 2), cur), _money(fig[f"{over}_cap"], cur)
    of = f"its {cap} cap for {now.astimezone(timezone.utc):%B %Y}" if over == "month" else \
        f"its {cap} cap for one task, on {root}"
    return f"the {pot} pot has spent {spent} of {of}, and a run costs {_money(usd, cur)}"


def box_run(issue: str, run: str, pot: str, usd: float, what: str, policy: PolicySet, ledger: Ledger,
            now: datetime) -> Row | None:
    """Record a paid box check's run against its pot as it starts, once (`run`: its start's event id): one `spend` row,
    approved and closed, which `burn` counts past what its request's approved steps cover (STK-4783, STK-6383). None
    when it is kept already."""
    rid = step_id(issue, run)
    if ledger.get(rid) is not None:
        return None
    row = Row(id=rid, kind="spend", state="approved", opened=now, updated=now, owner="owner",
              refs=[f"board:{issue}"], closed=now, outcome="approved",
              data={"request": issue, "root": root_of(issue, ledger), "comment": run, "kind": pot, "usd": usd,
                    "what": what, "pot": pot, "currency": policy.currency, "by": asks.ASKER.id,
                    "approved_at": now.isoformat(), "approved_by": asks.ASKER.id, "box": True})
    ledger.put(row)
    ledger.record(Transition(rid, now, "approved", asks.ASKER.id, asks.ASKER.type, event=f"{run}#spend",
                             verdict="record", rule=BOX_RUN,
                             reason=f"A box check's run of {_money(usd, policy.currency)} from the {pot} pot: "
                                    f"{what}."))
    return row


def figures_text(fig: dict, currency: str) -> str:
    """The figures after a step, as a person reads them."""
    parts = [f"the task at {_money(fig[k], currency)} of {_money(fig[f'{k}_cap'], currency)}" if k == "task" else
             f"the month at {_money(fig[k], currency)} of {_money(fig[f'{k}_cap'], currency)}"
             for k in ("task", "month") if fig.get(f"{k}_cap") is not None]
    return " and ".join(parts) or "no cap"


def named(event: Event, request: Row, step: Step, policy: PolicySet, ledger: Ledger) -> Row | None:
    """Keep the paid step a planner's plan comment `event` names on request `request`, once: its row (state `named`,
    one `spend.named` transition), which core.delegation `spends` checks against the pot. None when it is kept
    already."""
    key = request.id.removeprefix("board:")
    rid = step_id(key, event.id)
    if ledger.get(rid) is not None:
        return None
    from mandately.core import engine           # the engine reads the plans, which read this module
    root = engine.lineage(request.id, request.data.get("parent"), ledger)[-1].removeprefix("board:")
    row = Row(id=rid, kind="spend", state="named", opened=event.at, updated=event.at, owner="owner",
              impact=request.impact, refs=[request.id],
              data={"request": key, "root": root, "comment": event.id, "kind": step.kind, "usd": step.usd,
                    "what": step.what, "pot": pot_of(step.kind, policy), "currency": policy.currency,
                    "by": policy.person(event.actor.id)})
    ledger.put(row)
    ledger.record(Transition(rid, event.at, "named", policy.person(event.actor.id), event.actor.type,
                             event=f"{event.id}#spend", verdict="record", rule=NAMED,
                             reason=f"{event.actor.name}'s plan names a paid step of "
                                    f"{_money(step.usd, policy.currency)} ({step.kind}) for {step.what}."))
    return row


def of_comment(request: str, comment: str | None, ledger: Ledger) -> Row | None:
    """The paid step the plan comment `comment` on `request` named, or None."""
    return ledger.get(step_id(request, comment)) if comment else None


REPLAN = "so only a new plan starts it"     # `holds` of a declined step: an agent's new plan ends it (core.dispatch)


def holds(request: Row, item: str, ledger: Ledger) -> str | None:
    """Why the plan item `item` of `request` is not given yet: the plan comment that listed it named a paid step that
    is not approved (core.dispatch, the control plane's `spend_wait`). Only that comment's own step counts: another
    plan's approval starts nothing (STK-1337). None when it holds nothing."""
    key = request.id.removeprefix("board:")
    comment = next((i.get("comment") for i in request.data.get("plan") or [] if i.get("key") == item), None)
    row = of_comment(key, comment, ledger)
    if row is None or row.state == "approved":
        return None
    d = row.data
    said = {"named": "waits for the pot check", "proposal": "waits for the Reviewer's agree",
            "over_pot": "waits for the owner's `go`", "declined": "waits for the owner's `go`"}.get(row.state, "")
    money = _money(d["usd"], d.get("currency") or "")
    if row.closed is not None:
        said = f"was declined ({d.get('declined') or 'no reason kept'}), {REPLAN}"
    return f"its plan's paid step of {money} ({d['kind']}) {said}"
