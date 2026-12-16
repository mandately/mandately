# SPDX-License-Identifier: BUSL-1.1
"""The numbers, one definition each, over a ledger and a window [since, until).

The baseline (a team's history replayed into a ledger through `engine.apply`) and the trial's reports call these same
functions, so a before-and-after compares like with like. Callers format; they never recount. The definitions follow
The operating team's own baseline (scripts/era_baseline.py) where one exists.

- merged change: a land row whose first move to `merged` falls in the window.
- agent-made: a merged change whose author is an agent or a bot (the row's `author_type`, the policy's agents, a
  `[bot]` login, else the actor type of the row's first transition).
- issue done: a request row whose last move to `done` falls in the window.
- release to done: per issue done, from its go-ahead to done. The go-ahead is the latest standing `release` command
  before done, else the latest move into the policy's start state.
- filed to done: per issue done, from the row's opening (when it was filed at its source) to done.
- open to merge: per merged change, from opened (its `open` transition, else the row's opening) to merged.
- review wait: per change whose first review by someone other than its author falls in the window, from opened to it.
- touches: every transition in the window made by a person (after aliases); owner touches are the owner's own;
  decisions are the subset that are a person's word (a command that stood, or a review approval). A word said for
  other rows (`release STK-2 STK-3`) is one touch, where it was said: its copies on those rows are not counted.
- cost per merged change: the window's spend rows over its merged changes: each bill for the part of its period in it (a
  month so far up to its last read), and each seat's monthly list price (prices.yml `subscriptions`, core.spend) for the
  days of the window it covers; when the window has none, the cost of the agent runs that finished in it (usage times
  prices.yml) instead, never both, so nothing is counted twice (a seat's runs priced at the API's prices are what the
  seat already pays for). None until either exists. Only rows in prices.yml's currency count (a row that names none
  counts too): a bill in another currency is left out, and `spend_other_currency` gives the window's total of each such
  currency. `unpriced_runs` counts the finished runs with no price: while it is above 0, the cost is a lower bound.
- counted runs (`counted_runs`): agents' runs, without those woken only by a person's word (`woken_by: word`, marked
  by the engine): such a run has nothing to do, so no count of runs includes it. Its cost, if it spent anything, is
  still in the cost per merged change.
- deploys: deploys that succeeded in the window (see `dora`), None while the ledger holds no deploy.
- oversight hours: the time people spend answering asks, doing their steps and reviewing changes, per merged change,
  by one stated rule over the ledger's times (`oversight`, its caps in OVERSIGHT_CAPS, in minutes). An ask counts from
  when it reached the person (its `waiting_since`, else its opening) to their answer, at most 15 minutes; an ask issue
  (lifecycle.yml `asks:`) from its filing to the first word a person gave on it, at most 15; a step from its opening to
  its closing, at most 60; a person's review of a change (a review on the pull request, or a review comment on its
  issue) from when the change got the commit reviewed (its opening, else its head) to the review, at most 30. The
  ledger holds when a person acted, not how long they looked, so a longer wait counts as the cap: waiting is not work.
  Each counts in the window its answer, closing or review falls in, once, by the person who gave it (never an agent
  or a bot); the hours are their sum over the window's merged changes, None when nothing merged or when no person's
  act fell in the window: not measured, never 0 (`oversight_acts` counts the acts).
- training records (`literacy`): per person and topic, the latest record dated before the window's end; current while
  its valid-until date is after the end, due from that date on.
- escapes: of the changes merged in the window, those a later revert or reopened issue found wrong, by class, craft
  and the gate's word at the merge; incidents beside them (see `escapes`).
- learning: new versions of the rules, rule proposals merged, and the skills and agents changed after a run (`learning`).
- scripts' value: moves by Mandately's scripts against the agents', and the tokens the scripts avoided (`scripts`).
- upkeep (`upkeep`): whether Mandately runs without a person stepping in: escape lines, repeat requests opened again,
  heals that hold, fixes by hand by a person and the owner's answers, a day and over 7 days, each against its target.
- a playbook phase's numbers (`phases`), over the requests of one playbook: the releases that end its first phase,
  the counted runs of its plan and build, its merged changes as `measure` counts them, and incidents (see `phases`).
- a failed run (`run_failed`): one that ended `failed` or `timed_out`, or in the state lifecycle.yml gives a failed
  run; a run a usage limit stopped is deferred work, not a failure.
- an agent's runs (`agent_runs`): per agent, its counted runs that started in the window, how they ended, the issues
  they worked on, and their minutes, tokens and cost; the runs a person's word woke are counted apart.
- a project stage's numbers (`stages`), over the projects' stays (`stays`: from a project's start, and each move a
  person's word made, to its next move): the projects at the stage in the window, the median days of the stays at it
  that ended in the window, and the projects that came back to it from the next stage.
- a slice (`Slice`, `sliced`): the requests with one value of one fact: their project, kind of work, impact class or
  playbook, each their own else the nearest issue's above them (a playbook, else the pack's default), or the agents
  whose counted runs worked on them. A request with no value is in the slice whose value is None. The slice's
  changes, runs, deploys, incidents, asks and steps are those of its requests. `measure`, `verdicts`, `flow` and
  `dora` read one slice with `by`, each number counted as above over the slice's rows. A row that names no issue (a
  change with no issue, a bill, a seat) counts only in the whole, so a slice's cost per merged change is its runs'.

- issue age (`age`): the requests open at a time (opened before it and not closed by it; an ask issue left out), by
  how long each had been open then, in AGE's buckets, with their median days open. With `by`, the slice's requests.
- a number's rows (`rows`): the rows it counts, each with the values it reads, from the same function that counts the
  number (`measure`, `flow`, `verdicts`, `age`, each with `found`): a count's rows, a median's spans, a share's rows,
  and a ratio's numerator's rows (its denominator is merged changes, whose rows are its own).

`table(policy, ledger, since, until, period)` lays the same numbers out as rows, one per period and key, for a store
the dashboards read: `measure`, `flow`, `dora`, `verdicts`, `escapes`, `learning` and `scripts` for each day or week,
never counted another way. HEADLINE names the three numbers a team reads first, COUNTED_BY the count each number is a
median, share or ratio of.
"""
from __future__ import annotations

import statistics
from dataclasses import dataclass
from fnmatch import fnmatchcase
from datetime import datetime, timedelta, timezone
from typing import Iterable, Iterator

from mandately.core import incidents as incident_rows
from mandately.core import reads
from mandately.core.ledger import Ledger, Row, Transition, forwarded
from mandately.core.policy import PolicySet
from mandately.core.roles import Role
from mandately.evidence import chain

MEASURES = [
    ("merged_changes", "Merged changes"),
    ("merged_per_week", "Merged changes per week"),
    ("agent_made_share", "Share made by agents"),
    ("issues_done", "Issues done"),
    ("issues_done_per_week", "Issues done per week"),
    ("release_to_done_median_h", "Release to done, median hours"),
    ("filed_to_done_median_h", "Filed to done, median hours"),
    ("open_to_merge_median_h", "Opened to merged, median hours"),
    ("review_wait_median_h", "Wait for a first review, median hours"),
    ("person_touches_per_merged", "Person touches per merged change"),
    ("owner_touches_per_merged", "Owner touches per merged change"),
    ("decisions_per_merged", "Decisions per merged change"),
    ("cost_per_merged_change", "Cost per merged change"),
    ("oversight_hours_per_merged", "Oversight hours per merged change"),
    ("deploys", "Deploys"),
]

# The headline: what a team reads first, in MEASURES order.
HEADLINE = ("release_to_done_median_h", "cost_per_merged_change", "oversight_hours_per_merged")

# The count behind a number: how many spans a median is of, how many merged changes a share or a ratio is over.
COUNTED_BY = {
    "merged_per_week": "merged_changes", "agent_made_share": "merged_changes",
    "issues_done_per_week": "issues_done", "release_to_done_median_h": "release_to_done_n",
    "filed_to_done_median_h": "issues_done", "open_to_merge_median_h": "open_to_merge_n",
    "review_wait_median_h": "review_wait_n", "person_touches_per_merged": "merged_changes",
    "owner_touches_per_merged": "merged_changes", "decisions_per_merged": "merged_changes",
    "cost_per_merged_change": "merged_changes", "oversight_hours_per_merged": "merged_changes",
}


def _in(at: datetime, since: datetime, until: datetime) -> bool:
    return since <= at < until


def _median_h(spans: Iterable[float]) -> float | None:
    xs = list(spans)
    return round(statistics.median(xs), 1) if xs else None


def _per(a: float | int, b: float | int, nd: int = 2) -> float | None:
    return round(a / b, nd) if b else None


def _hours(a: datetime, b: datetime) -> float:
    return (b - a).total_seconds() / 3600


def _by_row(ledger: Ledger) -> dict[str, list[Transition]]:
    """Each row's transitions, without erasure records: a row id that comes back after retention removed it starts
    again, and its old record is no state it was in."""
    if getattr(ledger, "memo", None) is not None:   # a snapshot of the ledger (core.reads): read once, shared
        return reads.by_row(ledger)
    out: dict[str, list[Transition]] = {}
    for t in ledger.transitions():
        if not chain.is_erasure(t):
            out.setdefault(t.row_id, []).append(t)
    return out


def _agent_made(row: Row, ts: list[Transition], policy: PolicySet) -> bool:
    kind = row.data.get("author_type")
    if kind in ("agent", "bot"):
        return True
    if kind == "person":
        return False
    author = row.data.get("author")
    if author:
        return policy.is_agent(author) or str(author).endswith("[bot]")
    return bool(ts) and ts[0].actor_type in ("agent", "bot")


def _go_ahead(ts: list[Transition], done_at: datetime, policy: PolicySet) -> datetime | None:
    before = [t for t in ts if t.at <= done_at]
    releases = [t for t in before if t.rule == "command.release" and t.verdict == "proceed"]
    if releases:
        return releases[-1].at
    starts = [t for t in before if t.to_state == policy.start_state]
    return starts[-1].at if starts else None


def woken_by_word(row: Row) -> bool:
    """A run woken only by a person's word, as the engine marks it."""
    return row.data.get("woken_by") == "word"


def counted_runs(ledger: Ledger) -> list[Row]:
    """The runs a count of runs includes: the ledger's `run` rows without those woken by a word."""
    return list(reads.memo(ledger, "counted_runs",
                           lambda: [r for r in reads.peek(ledger, "run") if not woken_by_word(r)]))


def run_issue(row: Row) -> str:
    """The issue a run worked on, by its key upper-cased: its `request`, else its first board ref; "" for none."""
    return str(row.data.get("request") or next((x.removeprefix("board:") for x in row.refs), "")).upper()


def change_issues(row: Row) -> set[str]:
    """The issues a change names, by their keys upper-cased: the one its title or branch names (`data.issue`) and its
    board refs."""
    keys = {str(row.data["issue"]).upper()} if row.data.get("issue") else set()
    return keys | {ref.removeprefix("board:").upper() for ref in row.refs if ref.startswith("board:")}



# --- slices (UI26) ---------------------------------------------------------------------------------------------------
FACTS = ("project", "kind", "class", "playbook", "agent")


@dataclass(frozen=True)
class Slice:
    """One slice of the work a report can be read for: the requests whose `fact` (one of FACTS) is `value`, or with
    `value` None those that have none. `sliced` says which rows it keeps."""
    fact: str
    value: str | None

    def __post_init__(self) -> None:
        if self.fact not in FACTS:
            raise ValueError(f"a slice is by one of {', '.join(FACTS)}, not {self.fact!r}")


def _kept(keep: set[str] | None, row: Row) -> bool:
    return keep is None or row.id in keep


def above(row: Row | None, requests: dict[str, Row]) -> Iterable[Row]:
    """`row`, then each request above it by `data.parent` (`requests`, by id), each once."""
    seen: set[str] = set()
    while row is not None and row.id not in seen:
        seen.add(row.id)
        yield row
        parent = row.data.get("parent")
        row = requests.get(f"board:{str(parent).upper()}") if parent else None


def sliced(policy: PolicySet, ledger: Ledger, by: Slice) -> set[str]:
    """The ids of the rows a slice keeps, of every kind; `measure`, `verdicts`, `flow` and `dora` count only these.

    A request (a board issue) is in the slice when its fact is the slice's value:
    - project: its board project, else the nearest issue's above it (`data.parent`).
    - kind: its kind of work, else the nearest issue's above it (core.outcomes `kind_of`).
    - class: its impact class (the row's `impact`), else the nearest issue's above it.
    - playbook: its playbook, else the nearest issue's above it, else the pack's `default` (core.zoom `playbook_of`).
    - agent: each agent whose counted runs (`counted_runs`) worked on the issue itself, by the id its runs carry
      (`data.agent`). An issue two agents worked on is in both slices.
    A request with no value for the fact (an issue in no project, one never typed, an old row with no playbook while
    the pack names no default, an issue no agent ran on) is in the slice whose value is None, never in another. So the
    slices of one fact, None's included, hold every request once (by agent: when one agent worked each).

    The other rows follow their issue: a change (land row) that names a request in the slice (`change_issues`); a run
    whose issue is in it (`run_issue`), by agent only the agent's own; a deploy that carried a change in it (its
    commits, as `carried` keeps them); an incident whose issue is in it, or that a change or request in it names
    (core.incidents `named`); and any other row whose board issue is in it (an ask, a step). A row that names no issue
    (a change with no issue, a bill, a seat, a repeat deploy that carried nothing) is in no slice: it counts only in a
    report read whole."""
    from mandately.core import outcomes, zoom      # both read the metrics
    from mandately.core.playbooks import NOT_TYPED
    requests = {r.id: r for r in ledger.rows(kind="request")}

    def agent(run: Row) -> str | None:
        return str(run.data.get("agent") or "") or None

    ran: dict[str, set[str | None]] = {}
    for r in counted_runs(ledger):
        ran.setdefault(run_issue(r), set()).add(agent(r))

    def values(row: Row) -> set[str | None]:
        if by.fact == "agent":
            return ran.get(row.id.removeprefix("board:").upper()) or {None}
        if by.fact == "kind":
            kind = outcomes.kind_of(row, ledger)
            return {None if kind == NOT_TYPED else kind}
        if by.fact == "playbook":
            book = zoom.playbook_of(row, policy, ledger)
            return {book.name if book else None}
        field = (lambda r: r.impact) if by.fact == "class" else (lambda r: r.data.get("project"))
        return {next((str(field(r)) for r in above(row, requests) if field(r)), None)}

    mine = [r for r in requests.values() if by.value in values(r)]
    keys = {r.id.removeprefix("board:").upper() for r in mine}
    changes = [r for r in ledger.rows(kind="land") if change_issues(r) & keys]
    shas = {r.data["merged_sha"] for r in changes if r.data.get("merged_sha")}
    by_row = _by_row(ledger)
    kept_commits = carried(ledger, by_row)
    incidents = incident_rows.incidents(ledger)
    keep = {r.id for r in [*mine, *changes]}
    keep |= {r.id for r in ledger.rows(kind="run")
             if run_issue(r) in keys and (by.fact != "agent" or agent(r) == by.value)}
    keep |= {d.id for _, d in _deploys(ledger, by_row) if _shas(d, kept_commits) & shas}
    keep |= {found.id for unit in [*mine, *changes] for name in incident_rows.named(unit.data)
             if (found := incident_rows.find(incidents, name)) is not None}
    for r in ledger.rows():
        if r.kind not in ("request", "land", "run", "ship") and r.id not in keep and \
                str(_issue_key(r) or "").upper() in keys:
            keep.add(r.id)
    return keep


def measure(policy: PolicySet, ledger: Ledger, since: datetime, until: datetime, by: Slice | None = None,
            found: dict | None = None) -> dict:
    """Every measure in MEASURES, plus the counts behind each, for the window; with `by`, over the slice's rows. With
    `found`, the rows each number counts, put in it as they are counted (`rows`)."""
    weeks = (until - since).total_seconds() / (7 * 86400)
    keep = None if by is None else sliced(policy, ledger, by)
    whole = _by_row(ledger)
    by_row = whole if keep is None else {rid: ts for rid, ts in whole.items() if rid in keep}
    rows = {r.id: r for r in ledger.rows()}

    merged, agent_made, open_to_merge, review_wait = _lands(policy, by_row, rows, since, until, found=found)

    done, release_to_done, filed_to_done = 0, [], []
    for rid, ts in by_row.items():
        row = rows.get(rid)
        if not row or row.kind != "request":
            continue
        dones = [t for t in ts if t.to_state == policy.done_state]
        if not dones or not _in(dones[-1].at, since, until):
            continue
        done_at = dones[-1].at
        done += 1
        filed_to_done.append(_hours(row.opened, done_at))
        go = _go_ahead(ts, done_at, policy)
        if go:
            release_to_done.append(_hours(go, done_at))
        if found is not None:
            found.setdefault("done", []).append(_unit(row, done_at, filed_to_done_h=filed_to_done[-1],
                                                      release_to_done_h=release_to_done[-1] if go else None))

    touches = owner_touches = decisions = 0
    for t, decided in _touches(policy, by_row, since, until):
        touches += 1
        owner_touches += t.actor in policy.owner
        decisions += decided
        if found is not None:
            found.setdefault("touches", []).append(_unit(rows.get(t.row_id), t.at, row_id=t.row_id, who=t.actor,
                                                         rule=t.rule, owner=t.actor in policy.owner,
                                                         decision=bool(decided)))

    deploy_rows = _deploys(ledger, whole)
    spent: list[tuple[Row, float, str]] = []         # each cost counted: its row, its part in the window, what it is
    other: dict[str, float] = {}
    for r in ledger.rows(kind="spend"):
        if r.cost is None or r.data.get("seat") or not _kept(keep, r) or (cost := _bill_cost(r, since, until)) is None:
            continue
        cur = r.data.get("currency")
        if cur and cur != policy.currency:      # never two currencies in one sum: kept apart, by currency
            other[cur] = round(other.get(cur, 0.0) + cost, 6)
        else:
            spent.append((r, cost, "bill"))
    spent += [(r, c, "seat") for r in ledger.rows(kind="spend") if r.data.get("seat") and _kept(keep, r)
              if (c := _seat_cost(r, since, until))]
    runs = [r for r in ledger.rows(kind="run") if r.closed and _in(r.closed, since, until) and _kept(keep, r)]
    if not spent:
        spent = [(r, r.cost, "run") for r in runs if r.cost is not None]
    spend = [c for _, c, _ in spent]
    unpriced = sum(1 for r in runs if r.cost is None and r.data.get("usage") and not woken_by_word(r))
    n = len(merged)
    acts = [o for o in oversight(policy, ledger, since, until) if keep is None or o["row"] in keep]
    oversight_min = sum(o["minutes"] for o in acts)
    if found is not None:
        found["spend"] = [_unit(r, r.closed or r.updated, cost=round(c, 6), paid_for=what) for r, c, what in spent]
        found["oversight"] = [{**o, "title": (rows[o["row"]].data.get("title") or "") if o["row"] in rows else ""}
                              for o in acts]
        found["deploys"] = [_unit(d, at, repo=d.data.get("repo"), environment=d.data.get("environment"),
                                  sha=d.data.get("sha")) for at, d in deploy_rows
                            if _in(at, since, until) and _succeeded(d) and _kept(keep, d)]
    return {
        "since": since.isoformat(), "until": until.isoformat(), "weeks": round(weeks, 2),
        "merged_changes": n, "merged_per_week": _per(n, weeks, 1),
        "agent_made": agent_made, "agent_made_share": _per(agent_made, n),
        "issues_done": done, "issues_done_per_week": _per(done, weeks, 1),
        "release_to_done_median_h": _median_h(release_to_done), "release_to_done_n": len(release_to_done),
        "filed_to_done_median_h": _median_h(filed_to_done),
        "open_to_merge_median_h": _median_h(open_to_merge), "open_to_merge_n": len(open_to_merge),
        "review_wait_median_h": _median_h(review_wait), "review_wait_n": len(review_wait),
        "person_touches": touches, "person_touches_per_merged": _per(touches, n),
        "owner_touches": owner_touches, "owner_touches_per_merged": _per(owner_touches, n),
        "decisions": decisions, "decisions_per_merged": _per(decisions, n),
        "cost_per_merged_change": _per(sum(spend), n) if spend else None,
        "spend_other_currency": dict(sorted(other.items())),
        "unpriced_runs": unpriced,
        "oversight_minutes": round(oversight_min, 1), "oversight_acts": len(acts),
        "oversight_hours_per_merged": _per(oversight_min / 60, n) if acts else None,
        "deploys": sum(_in(at, since, until) and _succeeded(d) and _kept(keep, d) for at, d in deploy_rows)
        if deploy_rows else None,
    }


def _touches(policy: PolicySet, by_row: dict[str, list[Transition]], since: datetime,
             until: datetime) -> Iterable[tuple[Transition, bool]]:
    """Each touch in the window (this module's doc: a person's transition, never a copy of a word said for other rows),
    and whether it is a decision: a command that stood, or a review that passes. `measure` and `upkeep` count these."""
    approved = policy.change_state("pr.approved")
    for ts in by_row.values():
        for t in ts:
            if _in(t.at, since, until) and t.actor_type == "person" and not policy.is_agent(t.actor) and \
                    not forwarded(t):
                yield t, (t.rule.startswith("command.") and t.verdict == "proceed") or (approved is not None and
                                                                                        t.to_state == approved)


# The rule behind oversight hours, in minutes: the most one act of a person counts for. The ledger records when a
# person answered, closed or reviewed, not how long they spent on it, so a wait longer than this counts as this.
OVERSIGHT_CAPS = {"ask": 15, "step": 60, "review": 30}


def _person_said(actor: str | None, policy: PolicySet, actor_type: str = "person") -> bool:
    return bool(actor) and actor_type == "person" and not policy.is_agent(str(actor)) and \
        not str(actor).endswith("[bot]")


def _minutes(kind: str, start: datetime | None, end: datetime) -> float:
    cap = float(OVERSIGHT_CAPS[kind])
    span = (end - start).total_seconds() / 60 if start else cap
    return round(min(max(span, 0.0), cap), 1)


def _issue_key(row: Row) -> str | None:
    """The board issue a row is for: its own key for a board row, else the first board issue it refs."""
    if row.id.startswith("board:") and "/" not in row.id[6:]:
        return row.id[6:]
    ref = next((r for r in row.refs if r.startswith("board:")), None)
    return row.data.get("issue") or (ref[6:].split("/", 1)[0] if ref else None)


def _unit(row: Row | None, at: datetime, row_id: str | None = None, **cols) -> dict:
    """A row a number counts (`rows`): its id, the board issue it is for, its title, when it counted, and the values the
    number reads of it (`cols`)."""
    return {"row": row.id if row is not None else row_id, "issue": _issue_key(row) if row is not None else None,
            "title": str(row.data.get("title") or "") if row is not None else "", "at": at.isoformat(), **cols}


def oversight(policy: PolicySet, ledger: Ledger, since: datetime | None = None,
              until: datetime | None = None) -> list[dict]:
    """Each act of a person that oversight hours count, by the rule in this module's docstring (OVERSIGHT_CAPS): an
    answered ask, a closed step and a person's review, as {kind, row, issue, who, at, minutes}, oldest first. With
    `since` and `until`, only those that fell in [since, until)."""
    by_row = _by_row(ledger)
    rows = {r.id: r for r in ledger.rows()}
    out: list[dict] = []

    def add(kind: str, row: Row, who: str, at: datetime, start: datetime | None, issue: str | None = None) -> None:
        if (since is None or at >= since) and (until is None or at < until):
            out.append({"kind": kind, "row": row.id, "issue": issue or _issue_key(row), "who": who,
                        "at": at.isoformat(), "minutes": _minutes(kind, start, at)})

    approved = policy.change_state("pr.approved")
    review_states = {policy.change_state("pr.review"), approved} - {None}
    for row in rows.values():
        ts = by_row.get(row.id, [])
        if row.kind == "ask" and row.state in ("answered", "held") and _person_said(row.data.get("by"), policy):
            at = _when(row.data.get("said_at")) or row.closed
            if at is not None:
                add("ask", row, policy.person(str(row.data["by"])), at,
                    _when(row.data.get("waiting_since")) or row.opened)
        elif row.kind == "request" and policy.is_ask(row.data):
            word = next((t for t in ts if t.rule.startswith("command.") and t.verdict == "proceed"
                         and not forwarded(t) and _person_said(t.actor, policy, t.actor_type)), None)
            if word is not None:
                add("ask", row, word.actor, word.at, row.opened)
        elif row.kind == "step" and row.closed is not None and row.data.get("result") != "cancelled":
            who = row.data.get("person")
            if who and not policy.is_agent(str(who)):
                add("step", row, policy.person(str(who)), row.closed, row.opened)
        elif row.kind == "land":
            opened = next((t.at for t in ts if t.to_state == policy.change_state("pr.opened")), row.opened)
            author = policy.person(str(row.data["author"])) if row.data.get("author") else None
            for t in ts:
                if t.to_state in review_states and t.rule not in ("review.stale", "review.dismissed") and \
                        t.actor != author and _person_said(t.actor, policy, t.actor_type) and not forwarded(t):
                    add("review", row, t.actor, t.at, opened)
        if row.kind == "request":
            for r in row.data.get("reviews") or []:     # the Reviewer's review comments, when a person gave them
                if _person_said(r.get("by"), policy) and _when(r.get("at")):
                    start = _when(r.get("pushed")) or (rows[r["change"]].opened if r.get("change") in rows else None)
                    add("review", row, policy.person(str(r["by"])), _when(r["at"]), start, row.id[6:])
    return sorted(out, key=lambda o: (o["at"], o["row"]))


def _lands(policy: PolicySet, by_row: dict[str, list[Transition]], rows: dict[str, Row], since: datetime,
           until: datetime, issues: set[str] | None = None,
           found: dict | None = None) -> tuple[list[str], int, list[float], list[float]]:
    """The changes `measure` counts (land rows; with `issues`, those that name one of them, `change_issues`): the
    merged ones' ids, how many of those agents made, opened to merged per merged change, and the review waits. With
    `found`, each change counted as its row (`_unit`), under `merged` and `review` (`rows`)."""
    merged_states = {policy.change_state("pr.merged"), policy.change_state("push.main")} - {None}
    open_state, approved = policy.change_state("pr.opened"), policy.change_state("pr.approved")
    review_states = {policy.change_state("pr.review"), approved} - {None}
    merged, agent_made, open_to_merge, review_wait = [], 0, [], []
    for rid, ts in by_row.items():
        row = rows.get(rid)
        if not row or row.kind != "land" or issues is not None and not change_issues(row) & issues:
            continue
        first_merge = next((t for t in ts if t.to_state in merged_states), None)
        opened = next((t for t in ts if t.to_state == open_state), None)
        author = policy.person(str(row.data.get("author"))) if row.data.get("author") else (opened.actor if opened
                                                                                             else None)
        review = next((t for t in ts if t.to_state in review_states and t.actor != author), None)
        opened_at = opened.at if opened else row.opened
        if review and _in(review.at, since, until):
            review_wait.append(_hours(opened_at, review.at))
            if found is not None:
                found.setdefault("review", []).append(_unit(row, review.at, review_wait_h=review_wait[-1],
                                                            reviewer=review.actor))
        if first_merge and _in(first_merge.at, since, until):
            merged.append(rid)
            made = _agent_made(row, ts, policy)
            agent_made += made
            span = _hours(opened_at, first_merge.at) if first_merge.at > opened_at else None
            if span is not None:
                open_to_merge.append(span)
            if found is not None:
                found.setdefault("merged", []).append(_unit(row, first_merge.at, agent_made=made, open_to_merge_h=span))
    return merged, agent_made, open_to_merge, review_wait


def _seat_cost(row: Row, since: datetime, until: datetime) -> float:
    """The part of a seat's month (a `spend` row core.spend writes) that falls in [since, until): its list price
    spread evenly over the days of the month it covers."""
    part = None if row.cost is None else _spread(row.cost, row.opened, datetime.fromisoformat(row.data["until"]),
                                                 since, until)
    return part or 0.0


def _bill_cost(row: Row, since: datetime, until: datetime) -> float | None:
    """The part of a bill (a `spend` row core.spend writes) that falls in [since, until), None when none does: its cost
    spread evenly over the period it covers, up to its last read (a month so far is read again each day). A row with no
    period counts whole in the window it was last written in."""
    if "until" not in row.data:
        return row.cost if _in(row.updated, since, until) else None
    return _spread(row.cost, row.opened, min(datetime.fromisoformat(row.data["until"]), row.updated), since, until)


def _spread(cost: float, lo: datetime, hi: datetime, since: datetime, until: datetime) -> float | None:
    """The part of `cost`, spread evenly over [lo, hi), that falls in [since, until); None when none does."""
    span, inside = (hi - lo).total_seconds(), (min(hi, until) - max(lo, since)).total_seconds()
    return None if span <= 0 or inside <= 0 else cost if inside >= span else cost * inside / span


def verdicts(policy: PolicySet, ledger: Ledger, since: datetime, until: datetime, by: Slice | None = None,
             found: dict | None = None) -> dict:
    """What the rules said in the window: verdict counts, asks that agreed with what happened and that did not, and
    the disagreements by rule: how many times (`disagreed`), the units they concern (`units`, each once) and how many
    of those there are of each row kind (`units_by_kind`: a start judged again on each return to work is one issue).
    A word's copies on the rows it was said for are not counted again. With `by`, the words on the slice's rows
    (`sliced`). With `found`, each word counted as its row, under `verdict.<verdict>` (`rows`)."""
    keep = None if by is None else sliced(policy, ledger, by)
    counts = {"proceed": 0, "ask": 0, "refuse": 0, "record": 0}
    agreed = disagreed = 0
    by_rule: dict[str, dict] = {}
    kinds: dict[str, str] = {}
    for t in ledger.transitions(since=since):
        if (not _in(t.at, since, until) or forwarded(t) or keep is not None and t.row_id not in keep
                or chain.is_erasure(t)):      # a removal is no rule's word on work
            continue
        counts[t.verdict] = counts.get(t.verdict, 0) + 1
        if found is not None:
            found.setdefault(f"verdict.{t.verdict}", []).append(_unit(ledger.get(t.row_id), t.at, row_id=t.row_id,
                                                                     rule=t.rule, who=t.actor, reason=t.reason))
        if t.agrees is True and t.verdict == "ask":
            agreed += 1
        if t.agrees is False:
            disagreed += 1
            rule = t.rule.split("@", 1)[0] or "(none)"
            entry = by_rule.setdefault(rule, {"disagreed": 0, "units": [], "units_by_kind": {}})
            entry["disagreed"] += 1
            if t.row_id not in entry["units"]:
                entry["units"].append(t.row_id)
                if t.row_id not in kinds:
                    row = ledger.get(t.row_id)
                    kinds[t.row_id] = row.kind if row else "unit"
                kind = kinds[t.row_id]
                entry["units_by_kind"][kind] = entry["units_by_kind"].get(kind, 0) + 1
    return {"counts": counts, "asks_agreed": agreed, "disagreed": disagreed,
            "by_rule": dict(sorted(by_rule.items(), key=lambda kv: -kv[1]["disagreed"]))}


def flow(policy: PolicySet, ledger: Ledger, since: datetime, until: datetime,
         only: Iterable[str] | None = None, by: Slice | None = None, found: dict | None = None) -> dict:
    """Flow measures for request rows (the Flow Framework's load and time, read from the ledger):

    - wip_at_end: requests started (moved into the policy's start state) before `until` and not yet in a terminal
      state at `until`: the work in progress when the window closes.
    - time_in_state_median_h: per state, the median hours a request spent in it, over the spells that ended inside
      the window. A spell runs from the first transition into a state to the first transition into a different one;
      comments and assignments in between record the same state and neither start nor end it.
    - flow_velocity_per_week and flow_time_median_h are `measure`'s issues_done_per_week and release_to_done_median_h.

    With `by`, over the slice's requests (`sliced`). With `found`, each spell counted as its row, under
    `state.<state>`, and each request in progress at the end under `wip` (`rows`).
    """
    # `only`, when given, keeps the request rows whose ids it holds: one playbook's, for Flows (cli/flows.py). The
    # docstring above is the definition docs/insights/how-reports-are-derived.md was written from (tests/test_docs.py
    # DEFINITIONS).
    by_row = _by_row(ledger)
    keep = None if only is None else set(only)
    if by is not None:
        keep = sliced(policy, ledger, by) & (keep if keep is not None else {r.id for r in ledger.rows(kind="request")})
    rows = {r.id: r for r in ledger.rows(kind="request") if keep is None or r.id in keep}
    wip = 0
    spells: dict[str, list[float]] = {}
    for rid, ts in by_row.items():
        if rid not in rows:
            continue
        before = [t for t in ts if t.at < until]
        started = any(t.to_state == policy.start_state for t in before)
        current = before[-1].to_state if before else None
        if started and current is not None and not policy.terminal(current):
            wip += 1
            if found is not None:
                found.setdefault("wip", []).append(_unit(rows[rid], before[-1].at, state=current))
        entry = ts[0] if ts else None
        for nxt in ts[1:]:
            if nxt.to_state == entry.to_state:
                continue
            if _in(nxt.at, since, until):
                spells.setdefault(entry.to_state, []).append(_hours(entry.at, nxt.at))
                if found is not None:
                    found.setdefault(f"state.{entry.to_state}", []).append(
                        _unit(rows[rid], nxt.at, entered=entry.at.isoformat(), hours=spells[entry.to_state][-1]))
            entry = nxt
    return {"since": since.isoformat(), "until": until.isoformat(), "wip_at_end": wip,
            "time_in_state_median_h": {s: _median_h(v) for s, v in sorted(spells.items())},
            "time_in_state_n": {s: len(v) for s, v in sorted(spells.items())}}


def phases(policy: PolicySet, ledger: Ledger, since: datetime, until: datetime, register: list[Role] | None = None,
           only: Iterable[str] | None = None) -> dict:
    """A playbook phase's numbers, where the ledger attributes work to a phase, over the request rows `only` holds
    (one playbook's, for Flows · Issues), else every request. A request here is a board issue (no `/` in its key):

    - requests_seen: the requests whose row changed in the window.
    - released: the requests that are no sub-issue of other work (core.intake `sub_issue`: with no parent, or under
      one that plans nothing) whose first release (core.engine's release word: a person's `release` the engine took,
      or the Reviewer's on a proposal) falls in the window; release_wait_median_h: per such request, from filed to
      that release; waiting_release: those still open that nobody has released or started yet, on their own row or
      with their parent (core.engine `released`: a request under taken host-session work is released with it).
    - plan_items and build_items: the requests with a counted run (`counted_runs`) opened in the window and runs in
      that phase (core.zoom `runs_by_phase`); plan_runs_per_item_median and build_runs_per_item_median: per such
      request, its counted runs in the phase, median.
    - merged_changes, open_to_merge_median_h and open_to_merge_n: `measure`'s, over the changes that name one of the
      requests (`change_issues`).
    - incidents_opened and incidents_closed: incident rows opened, and closed, in the window;
      incident_open_to_close_median_h: per incident closed in it, from opened to closed. An incident is its own unit:
      `only` keeps every one.

    The time a phase's request spends in review is `flow`'s time in state; a ship's are `dora`'s deploys and
    failed_runs, of all the team's work.
    """
    from mandately.core import engine, intake, zoom     # all reach the metrics (zoom's runs, engine's through asks)
    by_row = _by_row(ledger)
    keep = None if only is None else set(only)
    mine = [r for r in zoom._boards(ledger) if keep is None or r.id in keep]
    keys = {zoom._key(r).upper() for r in mine}

    seen = sum(1 for r in mine if _in(r.updated, since, until))
    waits, waiting = [], 0
    for r in mine:
        if intake.sub_issue(r):
            continue
        at = next((t.at for t in by_row.get(r.id, ()) if engine._release_word(t)), None)
        if at is not None and _in(at, since, until):
            waits.append(_hours(r.opened, at))
        waiting += r.closed is None and not engine.released(r.id, r.data.get("parent") or "", policy, ledger)

    ran = {run_issue(r) for r in counted_runs(ledger) if _in(r.opened, since, until)} & keys
    runs: dict[str, list[int]] = {"plan": [], "build": []}
    for (issue, phase), n in zoom.runs_by_phase(policy, ledger, register or []).items():
        if issue in ran:
            runs[phase].append(n)

    merged, _, open_to_merge, _ = _lands(policy, by_row, {r.id: r for r in ledger.rows(kind="land")}, since, until,
                                         issues=None if keep is None else keys)

    incidents = list(ledger.rows(kind="incident"))
    closed = [r for r in incidents if r.closed is not None and _in(r.closed, since, until)]
    return {"since": since.isoformat(), "until": until.isoformat(), "requests_seen": seen,
            "released": len(waits), "release_wait_median_h": _median_h(waits), "waiting_release": waiting,
            **{f"{p}_items": len(v) for p, v in runs.items()},
            **{f"{p}_runs_per_item_median": round(statistics.median(v), 1) if v else None for p, v in runs.items()},
            "merged_changes": len(merged), "open_to_merge_median_h": _median_h(open_to_merge),
            "open_to_merge_n": len(open_to_merge),
            "incidents_opened": sum(1 for r in incidents if _in(r.opened, since, until)),
            "incidents_closed": len(closed),
            "incident_open_to_close_median_h": _median_h(_hours(r.opened, r.closed) for r in closed)}


# --- a project's stages (STK-3108) -----------------------------------------------------------------------------------
def stays(ledger: Ledger, project: str | None = None) -> dict[str, list[dict]]:
    """Each project's stays at a stage, by project (`project` alone, when given), oldest first, from its row's
    transitions (core.checks `PROJECT`): {stage, since, until, came_from}. A stay begins at the project's start
    (`projects.started`) or a move a person's word made (`projects.moved`, never one refused), and ends at the next
    such move; `until` is None while the project is there, and `came_from` the stage it left, None at its start."""
    from mandately.core import checks, projects     # projects reads the metrics; checks, the ledger alone
    starts = (checks.STARTED, projects.MOVED)
    rows = [checks.PROJECT + project] if project is not None else [r.id for r in ledger.rows(kind="project")]
    out: dict[str, list[dict]] = {}
    for row_id in rows:
        came = [t for t in sorted(ledger.transitions(row_id), key=lambda t: t.at)
                if t.rule.partition("@")[0] in starts and t.verdict != "refuse"]
        mine = out.setdefault(row_id.removeprefix(checks.PROJECT), [])
        for i, t in enumerate(came):
            mine.append({"stage": t.to_state, "since": t.at, "until": came[i + 1].at if i + 1 < len(came) else None,
                         "came_from": t.from_state})
    return {k: v for k, v in out.items() if v}


def stages(policy: PolicySet, ledger: Ledger, since: datetime, until: datetime) -> dict[str, dict]:
    """Each stage's evidence, by stage of the pack's path (playbooks.yml `projects.stages`), from the projects' stays
    (`stays`):

    - projects: the projects at the stage at any time in the window.
    - median_days: per stay at the stage that ended in the window, the days from its start to the move that ended it,
      median, to one decimal; None while none ended. stays_n counts those stays.
    - back: the projects that came back to the stage from the next one on the path in the window: a move whose `from`
      is the stage after it and whose `to` is the stage.
    """
    path = [st.name for st in policy.playbooks.projects] if policy.playbooks else []
    out = {s: {"projects": set(), "days": [], "back": set()} for s in path}
    for project, mine in stays(ledger).items():
        for s in mine:
            n = out.get(s["stage"])
            if n is None:
                continue
            if s["since"] < until and (s["until"] is None or s["until"] >= since):
                n["projects"].add(project)
            if s["until"] is not None and _in(s["until"], since, until):
                n["days"].append((s["until"] - s["since"]).total_seconds() / 86400)
            i = path.index(s["stage"])
            if s["came_from"] in path[i + 1:i + 2] and _in(s["since"], since, until):
                n["back"].add(project)
    return {s: {"since": since.isoformat(), "until": until.isoformat(), "projects": len(n["projects"]),
                "median_days": round(statistics.median(n["days"]), 1) if n["days"] else None,
                "stays_n": len(n["days"]), "back": len(n["back"])} for s, n in out.items()}


# --- each agent's runs ---------------------------------------------------------------------------------------------
FAILED_OUTCOMES = ("failed", "timed_out")


def run_failed(policy: PolicySet, row: Row) -> bool:
    """Did this run end failed: closed with the outcome `failed` or `timed_out`, or in the state lifecycle.yml gives a
    failed run? A run a usage limit stopped (core.seats `stopped`) did not fail: it is deferred work."""
    from mandately.core import seats             # seats reaches the ledger only, never the metrics
    states = {policy.run_state("run.finished", o) for o in FAILED_OUTCOMES} - {None}
    return (row.closed is not None and (row.data.get("outcome") in FAILED_OUTCOMES or row.state in states)
            and not seats.stopped(row))


def agent_runs(policy: PolicySet, ledger: Ledger, since: datetime, until: datetime) -> dict[str, dict]:
    """Each agent's runs that started in the window, by the actor id its runs carry (`data.agent`, as
    `multica-agent:<id>`), for the Agents screen:

    - runs: its counted runs (`counted_runs`) opened in the window; of them, finished (closed and not failed), failed
      (`run_failed`), stopped (closed on a usage limit, core.seats `stopped`) and running (not closed yet).
    - issues: the issues they worked on (`run_issue`), each once, the one its newest run worked on first (by key
      where two runs started at once).
    - minutes: their minutes as the board reported them; tokens: their tokens (`run_tokens`), over the runs that
      reported usage, None when none did; cost: their cost, over the priced runs, None when none was priced, with
      `unpriced` the runs that reported usage and have no price.
    - woken: its runs woken only by a person's word, opened in the window, counted apart, as every count of runs
      leaves them out.
    - last: when its newest counted run in the window started, None for none.
    """
    from mandately.core import seats
    out: dict[str, dict] = {}

    def one(agent: str) -> dict:
        return out.setdefault(agent, {"runs": 0, "finished": 0, "failed": 0, "stopped": 0, "running": 0,
                                      "issues": {}, "minutes": 0.0, "tokens": None, "cost": None, "unpriced": 0,
                                      "woken": 0, "last": None})
    for r in ledger.rows(kind="run"):
        agent = str(r.data.get("agent") or "")
        if not agent or not _in(r.opened, since, until):
            continue
        a = one(agent)
        if woken_by_word(r):
            a["woken"] += 1
            continue
        a["runs"] += 1
        if r.closed is None:
            a["running"] += 1
        elif seats.stopped(r):
            a["stopped"] += 1
        elif run_failed(policy, r):
            a["failed"] += 1
        else:
            a["finished"] += 1
        if key := run_issue(r):
            a["issues"][key] = max(a["issues"].get(key) or r.opened, r.opened)
        a["minutes"] += float(r.data.get("minutes") or 0)
        if (n := run_tokens(r)) is not None:
            a["tokens"] = (a["tokens"] or 0) + n
        if r.cost is not None:
            a["cost"] = (a["cost"] or 0.0) + r.cost
        elif r.data.get("usage"):
            a["unpriced"] += 1
        a["last"] = max(a["last"] or r.opened, r.opened)
    for a in out.values():
        a.update(issues=sorted(a["issues"], key=lambda k: (-a["issues"][k].timestamp(), k)), minutes=round(a["minutes"], 1),
                 cost=None if a["cost"] is None else round(a["cost"], 2),
                 last=a["last"].isoformat() if a["last"] else None)
    return out


# --- delivery: DORA's four keys ------------------------------------------------------------------------------------

def _when(raw) -> datetime | None:
    if not raw:
        return None
    try:
        at = raw if isinstance(raw, datetime) else datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
    except ValueError:
        return None
    return at if at.tzinfo else None


def _deploys(ledger: Ledger, by_row: dict[str, list[Transition]]) -> list[tuple[datetime, Row]]:
    """Every deploy with the time it finished, oldest first: a `ship` row the git connection reported, with its state,
    never a train (core.shipper's record of a person's `ship`). A ledger with trains alone holds no deploy, so its
    `deploys` is not measured (STK-3765: Overview read it so, `mand report` as 0)."""
    out = [(by_row[r.id][0].at if by_row.get(r.id) else r.updated, r) for r in ledger.rows(kind="ship")
           if r.data.get("state") and r.data.get("via") != "train"]
    return sorted(out, key=lambda x: x[0])


def _succeeded(d: Row) -> bool:
    return d.data.get("state") == "success"


def _repeats(d: Row) -> bool:
    """A deploy repeats when it succeeded at the same sha as the deploy before it in its stream (another service
    deployed at the same commit, or a retry): it counts as a deploy and ships nothing new."""
    return _succeeded(d) and d.data.get("direction") == "identical"


def _ships(d: Row) -> bool:
    """A deploy ships something when it succeeded and its sha differs from the last one."""
    return _succeeded(d) and not _repeats(d)


def _shas(d: Row, kept: dict[str, list[dict]] | None = None) -> set[str]:
    return {c.get("sha") for c in _commits(d, kept) if c.get("sha")}


def _commits(d: Row, kept: dict[str, list[dict]] | None = None) -> list[dict]:
    """The commits deploy `d` carried: as `carried` keeps them, else as the forge listed them."""
    return kept[d.id] if kept is not None and d.id in kept else list(d.data.get("commits") or [])


def carried(ledger: Ledger, by_row: dict[str, list[Transition]] | None = None) -> dict[str, list[dict]]:
    """The deploys whose commits are not the forge's list (a `ship` row's id -> the commits it carried, each as the
    forge lists one): the forge lists a deploy's commits from its stream's last success (its repository and
    environment) to its own commit, both as it reports them, but a deploy the Shipper started behind main (a pinned
    one, or one after another workflow) came back at main's head at its dispatch and built an earlier commit
    (core.shipper `built`). It carried only what merged by its `shipped.cut`, as core.shipper `_covers` reads it (a
    commit's merge time where the ledger holds its change, else its own time), and the next forward deploy in its stream
    carries the rest beside its own. A deployment its run created beside such a deploy carries the same
    `shipped` (core.shipper `_same_run`). Every other deploy carries the forge's list as it is. Once per snapshot."""
    by_row = _by_row(ledger) if by_row is None else by_row
    return reads.memo(ledger, "metrics.carried", lambda: _carried(ledger, by_row))


def _carried(ledger: Ledger, by_row: dict[str, list[Transition]]) -> dict[str, list[dict]]:
    merged = {r.data["merged_sha"]: r.closed or r.updated for r in reads.peek(ledger, "land") if r.data.get("merged_sha")}

    def by(c: dict, cut: datetime) -> bool:
        at = merged.get(c.get("sha")) or _when(c.get("committed") or c.get("authored"))
        return at is None or at <= cut
    out: dict[str, list[dict]] = {}
    tail: dict[tuple, list[dict]] = {}          # each stream's commits its last success listed past what it built
    for _, d in _deploys(ledger, by_row):
        stream = (d.data.get("repo"), str(d.data.get("environment") or "").lower())
        own = list(d.data.get("commits") or [])
        forward = d.data.get("direction") not in ("behind", "identical")    # a rollback, a repeat: its own list
        shas = {c.get("sha") for c in own}
        listed = [c for c in (tail.get(stream, []) if forward else []) if c.get("sha") not in shas] + own
        cut = _when((d.data.get("shipped") or {}).get("cut"))
        mine = [c for c in listed if by(c, cut)] if cut else listed
        if mine != own:
            out[d.id] = mine
        if _succeeded(d) and forward:
            tail[stream] = [c for c in listed if not by(c, cut)] if cut else []
    return out


def dora(policy: PolicySet, ledger: Ledger, since: datetime, until: datetime, by: Slice | None = None,
         found: dict | None = None) -> dict:
    """DORA's four keys, from deploys (`deploy.finished`, a `ship` row each) joined to the changes they shipped:

    - deploys, deploys_per_week: deploys that succeeded in the window, rollbacks and repeats included, as DORA's
      deployment frequency counts them. `repeat_deploys` counts the repeats: a success at the same sha as the deploy
      before it in its stream (each repo and environment is its own stream), which ships nothing new;
      `deploys_with_new_changes` counts those that did ship something new. The rate runs from the first deploy the
      ledger holds when the window starts before it (`deploys_from`, else None): a source keeps deploys only so far
      back, and the weeks before it would read as weeks without a deploy.
    - change_lead_time_median_h: per change a deploy in the window shipped first, from the change's opening to that
      deploy. A change is a land row whose merge commit is among the deploy's commits; commits that join no change
      (a pull request's own commits under a merge commit, or history a merge brought in) are counted, not timed:
      `unjoined_commits` for those committed inside the window, `unjoined_before_window` for older ones (a window's
      first deploy ships changes merged before the window, which the ledger never read).
    - change_fail_rate: of the deploys in the window that shipped new changes (not rollbacks), the share that failed.
      A deploy failed when a later deploy rolled back from it, a change it shipped was reverted, an incident's fix
      names it, or the next deploy that shipped new changes carried a fix: a change marked as one by the policy's
      `fixes` (a label, a board project or a metadata value), on the change or on the board issue it names. Later
      rows count: a deploy in the window can be found failed by a revert after it.
    - an incident's fix: a change that names the incident (`fixes_incident`, core.incidents `named`: on its land row,
      or on a board issue it names, as Ops sets it on the fix it files), or that a person named on the incident
      (`fix`, core.incidents `fixed_on`). The deploy that shipped the first of its
      fixes is the incident's fix deploy; in that deploy's stream, the last deploy that shipped new changes before the
      incident opened is the failed change. A change that names an incident counts this way only, never as the next
      deploy's fix; one that names no incident on the ledger is a fix mark like any other.
    - fix_marks_seen: how many changes and issues on the whole ledger carry the policy's fix mark or name an incident.
      While it is 0, the team's fixes are not marked (or the mark names nothing it uses), so only reverts and
      rollbacks can show a failure: change_fail_rate is None (no signal) when they show none, and a floor
      (`change_fail_rate_is_floor`) when they show some.
    - recovery_median_h: per failed deploy, from it to the first later deploy that fixed it (the rollback, the deploy
      that shipped the revert, or the one that shipped the hotfix). For a deploy an incident's fix names, from the
      first of its incidents' opening to the first deploy after that which fixed it, its fix deploy included.
      `unrecovered` counts those with none yet.
    - incidents: incidents (smoke tests left out) that opened in the window; `incidents_fixed` those whose fix shipped
      and named a failed change. `incidents_waiting` those still open with no fix that is open or merged, and those
      with a fix still to merge or ship: while it is above 0, a failed change may be still to name, so
      change_fail_rate and recovery_median_h are None (open). An incident closed with no fix named, or whose every fix
      closed without merging, is no change failure. `by_incident` gives each incident with its issue, `counted`,
      `waiting` or `not counted`, and why; `open_because` says why the two are open.
    - failed_runs: deploys in the window that did not succeed (a failed run, which DORA does not count as a change
      failure).

    With `by`, the slice's deploys (`sliced`: those that carried a change of it), the slice's changes among what they
    shipped, and its incidents. Whether a deploy failed is read from all the team's work: a deploy that carried two
    slices' changes counts, and fails, in each. fix_marks_seen stays the whole ledger's.

    With `found`, each as its row: the deploys under `deploys`, each change timed under `lead`, each deploy that shipped
    new changes under `shipped` (`failed` or not) and each failed one under `failed`, with its time to recover.
    """
    by_row = _by_row(ledger)
    kept = carried(ledger, by_row)                  # a deploy behind main: what it built, not to main's head
    keep = None if by is None else sliced(policy, ledger, by)    # the slice: which deploys, changes, incidents count
    lands = list(ledger.rows(kind="land"))
    by_sha = {r.data["merged_sha"]: r for r in lands if r.data.get("merged_sha")}
    reverted_state = policy.change_state("change.reverted")
    reverts = {}                        # land row id -> (when it was reverted, the revert's commit)
    for r in lands:
        t = next((t for t in by_row.get(r.id, []) if t.to_state == reverted_state), None)
        if t:
            reverts[r.id] = (t.at, r.data.get("reverted_by_sha"), r.data.get("reverted_sha") or r.data.get("merged_sha"))

    requests = {r.id: r for r in ledger.rows(kind="request")}
    incidents = [r for r in incident_rows.incidents(ledger) if not r.data.get("smoke")]

    def names(unit: Row) -> list[str]:
        """The incidents a change names as the ones it fixes, on itself or on an issue it names."""
        out = incident_rows.named(unit.data)
        for r in unit.refs if unit.kind == "land" else []:
            out += [n for n in incident_rows.named(requests[r].data) if n not in out] if r in requests else []
        return out

    fixed_by: dict[str, list[Row]] = {}             # incident row id -> the changes, else the issues, that name it
    for unit in [*lands, *requests.values()]:
        for name in names(unit):
            inc = incident_rows.find(incidents, name)
            if inc is not None and unit not in fixed_by.setdefault(inc.id, []):
                fixed_by[inc.id].append(unit)
    for inc in incidents:                           # a fix a person named on the incident (core.incidents `fix`)
        fixed_by.setdefault(inc.id, []).extend(u for u in incident_rows.fixed_on(inc, ledger)
                                               if u not in fixed_by[inc.id])
    linked = {u.id for us in fixed_by.values() for u in us if u.kind == "land"}

    def is_fix(change: Row) -> bool:
        """Is a change marked as a fix, on itself or on an issue it names? A fix is often marked on the board. A change
        that names an incident on the ledger counts through its incident instead."""
        if change.id in linked:
            return False
        return policy.marks_fix(change.data) or bool(names(change)) or any(
            policy.marks_fix(requests[r].data) for r in change.refs if r in requests)

    def changes(d: Row) -> list[Row]:
        return [by_sha[s] for s in sorted(_shas(d, kept)) if s in by_sha]

    def fixes(d: Row, r: Row) -> bool:
        """Does deploy r fix deploy d?"""
        if r.data.get("direction") == "behind" and r.data.get("previous_sha") == d.data.get("sha"):
            return True
        shipped = {c.id for c in changes(d)} | _shas(d, kept)
        for rid, (_, by_sha_, reverted_sha) in reverts.items():
            if (rid in shipped or reverted_sha in shipped) and by_sha_ and by_sha_ in _shas(r, kept):
                return True
        return False

    all_rows = _deploys(ledger, by_row)
    streams: dict[tuple, list[tuple[datetime, Row]]] = {}
    for at, d in all_rows:
        if _ships(d):
            streams.setdefault((d.data.get("repo"), d.data.get("environment")), []).append((at, d))

    opened_at: dict[str, list[datetime]] = {}      # failed deploy row id -> the openings of the incidents naming it
    fix_deploys: dict[str, set[str]] = {}           # failed deploy row id -> the deploys that shipped their fixes
    by_incident = []
    for inc in incidents:
        state, why, failed_deploy, fix_deploy = _incident_fix(inc, fixed_by.get(inc.id, []), streams, changes)
        if failed_deploy is not None:
            opened_at.setdefault(failed_deploy.id, []).append(inc.opened)
            fix_deploys.setdefault(failed_deploy.id, set()).add(fix_deploy.id)
        if _in(inc.opened, since, until) and _kept(keep, inc):
            by_incident.append({"incident": inc.id, "issue": inc.data.get("issue"), "opened": inc.opened.isoformat(),
                                "state": state, "why": why,
                                "failed_deploy": failed_deploy.id if failed_deploy else None,
                                "fix_deploy": fix_deploy.id if fix_deploy else None})

    lead, unjoined, unjoined_before, new_deploys, failed, recovery, unrecovered = [], 0, 0, 0, 0, [], 0
    for seq in streams.values():
        seen: set[str] = set()
        for i, (at, d) in enumerate(seq):
            rollback = d.data.get("direction") == "behind"
            fresh = [c for c in changes(d) if c.id not in seen]
            seen.update(c.id for c in fresh)
            if not _in(at, since, until) or not _kept(keep, d):
                continue
            if rollback:
                continue
            new_deploys += 1
            timed = [(c, _hours(c.opened, at)) for c in fresh if c.opened <= at and _kept(keep, c)]
            lead += [h for _, h in timed]
            if found is not None:
                found.setdefault("lead", []).extend(_unit(c, at, deploy=d.id, hours=h) for c, h in timed)
            joined = {c.data["merged_sha"] for c in changes(d)}
            for c in _commits(d, kept) if by is None else []:   # a commit no change joins names no issue: the whole's
                if c.get("sha") and c["sha"] not in joined:
                    made = _when(c.get("committed") or c.get("authored"))
                    if made is not None and made < since:
                        unjoined_before += 1
                    else:
                        unjoined += 1
            later = seq[i + 1:]
            reverted = any(c.id in reverts or c.data.get("merged_sha") in {v[2] for v in reverts.values()}
                           for c in changes(d))
            rolled_back = any(r.data.get("direction") == "behind" and r.data.get("previous_sha") == d.data.get("sha")
                              for _, r in later)
            nxt = next(((t, r) for t, r in later if r.data.get("direction") != "behind"), None)
            hot = nxt is not None and any(is_fix(c) for c in changes(nxt[1]))
            named = opened_at.get(d.id)
            broke = bool(reverted or rolled_back or hot or named)
            if found is not None:
                found.setdefault("shipped", []).append(_unit(d, at, repo=d.data.get("repo"),
                                                             environment=d.data.get("environment"), failed=broke))
            if not broke:
                continue
            failed += 1
            began = min(named) if named else at         # an incident says when it broke, else the deploy does
            fix = next((t for t, r in later if t >= began and (fixes(d, r) or (hot and r is nxt[1])
                                                               or r.id in fix_deploys.get(d.id, ()))), None)
            if fix is None:
                unrecovered += 1
            else:
                recovery.append(_hours(began, fix))
            if found is not None:
                found.setdefault("failed", []).append(_unit(d, at, repo=d.data.get("repo"),
                                                            environment=d.data.get("environment"),
                                                            recovery_h=recovery[-1] if fix is not None else None))
    counted = [(at, d) for at, d in all_rows if _in(at, since, until) and _kept(keep, d)]
    deploys = sum(_succeeded(d) for _, d in counted)
    if found is not None:
        found["deploys"] = [_unit(d, at, repo=d.data.get("repo"), environment=d.data.get("environment"),
                                  sha=d.data.get("sha")) for at, d in counted if _succeeded(d)]
    repeats = sum(_repeats(d) for _, d in counted)
    first = all_rows[0][0] if all_rows else None
    start = min(first, until) if first and first > since else since       # the weeks the source holds deploys for
    failed_runs = sum(d.data.get("state") in ("failure", "error") for _, d in counted)
    marks = sum(policy.marks_fix(r.data) or bool(incident_rows.named(r.data))
                for r in [*lands, *requests.values()])
    rate = _per(failed, new_deploys)
    waiting = [i for i in by_incident if i["state"] == "waiting"]
    return {"since": since.isoformat(), "until": until.isoformat(),
            "deploys": deploys, "deploys_per_week": _per(deploys, (until - start).total_seconds() / (7 * 86400), 1),
            "deploys_from": first.isoformat() if start > since else None, "repeat_deploys": repeats,
            "change_lead_time_median_h": _median_h(lead), "change_lead_time_n": len(lead),
            "unjoined_commits": unjoined, "unjoined_before_window": unjoined_before,
            "change_fail_rate": None if waiting or marks == 0 and failed == 0 else rate, "failed_deploys": failed,
            "change_fail_rate_is_floor": marks == 0, "fix_marks_seen": marks,
            "deploys_with_new_changes": new_deploys,
            "recovery_median_h": None if waiting else _median_h(recovery), "recovery_n": len(recovery),
            "unrecovered": unrecovered,
            "incidents": len(by_incident), "incidents_fixed": sum(i["state"] == "counted" for i in by_incident),
            "incidents_waiting": len(waiting), "by_incident": by_incident, "open_because": _open_because(waiting),
            "failed_runs": failed_runs,
            "truncated_deploys": sum(bool(d.data.get("commits_truncated")) for _, d in counted)}


def _incident_fix(inc: Row, named_by: list[Row], streams: dict, changes) -> tuple[str, str, Row | None, Row | None]:
    """(state, why, the failed deploy, the fix deploy) of an incident, from the changes and issues that name it:
    `counted` once its fix shipped and a deploy before it names the failed change, else `waiting` or `not counted`.
    Each wait ends: with no fix named, or every fix named closed without merging, it waits while it is open and is not
    counted once it closes; with a fix still open, it waits until that fix merges or every fix closes; with a fix
    merged, it waits until a deploy ships it."""
    fixes = [u for u in named_by if u.kind == "land"]
    issues = [u.id.split(":", 1)[-1] for u in named_by if u.kind != "land"]
    shown = ", ".join([f.id.split(":", 1)[-1] for f in fixes] or issues)
    if not named_by:
        return (("waiting", "no change or issue names it as its fix yet", None, None) if inc.closed is None else
                ("not counted", "it closed with no fix named, so no change failure is counted", None, None))
    ids = {f.id for f in fixes}
    shipped = sorted(((t, key, r) for key, seq in streams.items() for t, r in seq
                      if r.data.get("direction") != "behind" and any(c.id in ids for c in changes(r))),
                     key=lambda x: x[0])
    if not shipped:
        if any(f.data.get("merged_sha") for f in fixes):
            return "waiting", f"its fix {shown} merged and has not shipped yet", None, None
        if any(u.closed is None for u in named_by):
            return "waiting", f"its fix {shown} has not merged yet", None, None
        return (("waiting", f"its fix {shown} closed without merging and nothing else names it as its fix yet",
                 None, None) if inc.closed is None else
                ("not counted", f"its fix {shown} closed without merging", None, None))
    at, key, fix = shipped[0]
    if at < inc.opened:
        return "not counted", f"its fix {shown} shipped before it opened", None, None
    before = [r for t, r in streams[key] if t <= inc.opened and r.data.get("direction") != "behind"]
    if not before:
        where = " ".join(str(k) for k in key if k)
        return "not counted", f"no deploy to {where} shipped new changes before it opened", None, fix
    return "counted", f"its fix {shown} shipped, so the deploy live when it opened failed", before[-1], fix


def _open_because(waiting: list[dict]) -> str | None:
    """Why the change fail rate and the time to recover are open: the incidents that wait for a fix."""
    if not waiting:
        return None
    each = "; ".join(f"{i['issue'] or i['incident']}: {i['why']}" for i in waiting)
    head = "1 incident waits for its fix" if len(waiting) == 1 else f"{len(waiting)} incidents wait for their fixes"
    return f"{head} ({each})"


# --- training records ----------------------------------------------------------------------------------------------

def _date(raw) -> datetime | None:
    """A record's date: a datetime, or ISO text; a bare date, or a time without a zone, is read as UTC."""
    if not raw:
        return None
    try:
        at = raw if isinstance(raw, datetime) else datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
    except ValueError:
        return None
    return at if at.tzinfo else at.replace(tzinfo=timezone.utc)


_FOREVER = datetime.max.replace(tzinfo=timezone.utc)


def literacy(policy: PolicySet, ledger: Ledger, since: datetime, until: datetime) -> dict:
    """Who is current and who is due on their training, at the window's end, from the `literacy` rows.

    A row is one training record; its data holds `person`, `topic`, `date` (when it was done, else the row's opening),
    `evidence` (a reference to the proof: a certificate's id, a document's path) and `valid_until`. The team's own
    record says when a training lapses: nothing here sets a period. Per person (after aliases) and topic, the latest
    record dated before `until` counts, a renewal replacing the one before it:

    - current: its `valid_until` is after `until`, or it names none (`valid_until` None).
    - due: its `valid_until` is at or before `until`, from that date on.
    - no_record: the people people.yml names (the owner and every role, agents left out) with no record at all.
    - incomplete: rows dated before `until` that name no person, or carry a date or a `valid_until` that does not
      read as one: counted, never guessed.

    `current` and `due` list people: a person is due when any of their topics is. `since` is unused, the signature is
    every measure's."""
    latest: dict[tuple[str, str], tuple[datetime, datetime | None, Row]] = {}
    incomplete = 0
    for r in ledger.rows(kind="literacy"):
        d = r.data or {}
        at = _date(d.get("date")) if d.get("date") else r.opened
        if at is not None and at >= until:
            continue
        valid = _date(d.get("valid_until"))
        if at is None or not d.get("person") or d.get("valid_until") and valid is None:
            incomplete += 1
            continue
        key = (policy.person(str(d["person"])), str(d.get("topic") or ""))
        held = latest.get(key)
        if held is None or (at, valid or _FOREVER) > (held[0], held[1] or _FOREVER):
            latest[key] = (at, valid, r)
    records = []
    for (person, topic), (at, valid, r) in sorted(latest.items()):
        due = valid is not None and valid <= until
        records.append({"person": person, "topic": topic, "date": at.isoformat(),
                        "valid_until": valid.isoformat() if valid else None,
                        "evidence": (r.data or {}).get("evidence"), "state": "due" if due else "current",
                        "row": r.id})
    due = sorted({e["person"] for e in records if e["state"] == "due"})
    current = sorted({e["person"] for e in records} - set(due))
    named = {policy.person(p) for p in [*policy.owner, *(m for ms in policy.roles.values() for m in ms or [])]}
    no_record = sorted(p for p in named if not policy.is_agent(p) and p not in {e["person"] for e in records})
    return {"at": until.isoformat(), "records": records, "current": current, "due": due, "no_record": no_record,
            "incomplete": incomplete}


# --- quality and escapes, learning, scripts' value (STK-2979) ------------------------------------------------------

NO_CLASS, NO_CRAFT = "no class", "not known"


def _moves(ts: list[Transition]) -> list[Transition]:
    """A row's moves between states: the transitions into a state other than the one before."""
    out, state = [], None
    for t in ts:
        if t.to_state != state:
            out.append(t)
            state = t.to_state
    return out


def _repo(change: Row) -> str | None:
    """A change's repository: its row's `repo`, else the one its id names (`git:wexby/api#41` is wexby/api)."""
    ref = change.id.split(":", 1)[-1]
    return change.data.get("repo") or (ref.split("#", 1)[0].split("@", 1)[0] if "#" in ref or "@" in ref else None)


def escapes(policy: PolicySet, ledger: Ledger, since: datetime, until: datetime, found: dict | None = None) -> dict:
    """Changes that passed the gate and came back: the gate's word at each merge against what happened after it.

    - merged: changes merged in the window, as `measure` counts them (a land row's first move to `merged`).
    - escaped: of those, the ones a later row found wrong, on the whole ledger, as `dora`'s fail rate reads later rows:
      a change merged in the window can come back after it. A change comes back when it was `reverted` (it moved to
      the policy's reverted state after its merge) or `reopened` (the issue it is for, its `issue`, left the done state
      for one that is not terminal after the merge). `escape_rate` is escaped over merged, None while nothing merged.
    - by_class, by_craft, by_gate: merged and escaped per impact class (the change's, else its issue's, else "no
      class"), per craft (the change's repository, else its issue's board project, else "not known") and per verdict the
      gate gave at the merge (`proceed`: the rules let it through; `ask`: it needed a person's word; `record`: the
      rules only recorded it, as in the watch week).
    - changes: each change that came back, with its class, craft, gate verdict and what found it, with when.
    - incidents: incidents (`incident` rows, smoke tests left out) that opened in the window. The ledger links no alert
      to the change behind it, so they stand beside the escapes, never in them.
    - by_repeat: each class with a repeat request filed before `until` (core.repeats), whether its fixes hold
      (`_fixes_hold`).
    With `found`, each change merged in the window as its row under `escape`, and each incident under `incident`.
    """
    kept = found                                # `found` names what came back, below
    by_row = _by_row(ledger)
    rows = {r.id: r for r in ledger.rows()}
    merged_states = {policy.change_state("pr.merged"), policy.change_state("push.main")} - {None}
    reverted_state = policy.change_state("change.reverted")
    reopens: dict[str, list[datetime]] = {}         # request row id -> when it left done for work again
    for rid, ts in by_row.items():
        row = rows.get(rid)
        if row is None or row.kind != "request":
            continue
        moves = _moves(ts)
        reopens[rid] = [b.at for a, b in zip(moves, moves[1:])
                        if a.to_state == policy.done_state and not policy.terminal(b.to_state)]

    def bump(into: dict, key: str, escaped: bool) -> None:
        entry = into.setdefault(key, {"merged": 0, "escaped": 0})
        entry["merged"] += 1
        entry["escaped"] += escaped

    merged = 0
    by_class: dict[str, dict] = {}
    by_craft: dict[str, dict] = {}
    by_gate: dict[str, dict] = {}
    changes, reverted, reopened = [], 0, 0
    fixes: list[tuple[datetime, Row]] = []      # every change merged before `until`, for `_fixes_hold`
    for rid, ts in by_row.items():
        row = rows.get(rid)
        if row is None or row.kind != "land":
            continue
        merge = next((t for t in ts if t.to_state in merged_states), None)
        fixes += [(merge.at, row)] if merge is not None and merge.at < until else []
        if merge is None or not _in(merge.at, since, until):
            continue
        merged += 1
        issue = rows.get(f"board:{row.data['issue']}") if row.data.get("issue") else None
        found = []
        back = next((t for t in ts if reverted_state and t.to_state == reverted_state and t.at > merge.at), None)
        if back:
            found.append({"by": "reverted", "at": back.at.isoformat()})
        again = next((at for at in reopens.get(issue.id, []) if at > merge.at), None) if issue else None
        if again:
            found.append({"by": "reopened", "at": again.isoformat(), "issue": issue.id})
        klass = row.impact or (issue.impact if issue else None) or NO_CLASS
        craft = _repo(row) or (issue.data.get("project") if issue else None) or NO_CRAFT
        bump(by_class, klass, bool(found))
        bump(by_craft, str(craft), bool(found))
        bump(by_gate, merge.verdict, bool(found))
        if kept is not None:
            kept.setdefault("escape", []).append(_unit(row, merge.at, klass=klass, gate=merge.verdict,
                                                       came_back=bool(found), reverted=bool(back), reopened=bool(again)))
        if found:
            reverted += bool(back)
            reopened += bool(again)
            changes.append({"row": rid, "class": klass, "craft": craft, "gate": merge.verdict,
                            "rule": merge.rule.split("@", 1)[0], "merged": merge.at.isoformat(), "found": found})
    opened = [r for r in ledger.rows(kind="incident") if not r.data.get("smoke") and _in(r.opened, since, until)]
    incidents = len(opened)
    if kept is not None:
        kept["incident"] = [_unit(r, r.opened, severity=r.data.get("severity"), state=r.state) for r in opened]
    escaped = len(changes)
    return {"since": since.isoformat(), "until": until.isoformat(), "merged": merged, "escaped": escaped,
            "escape_rate": _per(escaped, merged), "reverted": reverted, "reopened": reopened,
            "by_class": dict(sorted(by_class.items())), "by_craft": dict(sorted(by_craft.items())),
            "by_gate": dict(sorted(by_gate.items())),
            "changes": sorted(changes, key=lambda c: c["merged"]), "incidents": incidents,
            "by_repeat": _fixes_hold(policy, ledger, rows, fixes, until)}


def _fixes_hold(policy: PolicySet, ledger: Ledger, rows: dict[str, Row], fixes: list[tuple[datetime, Row]],
               until: datetime) -> dict[str, dict]:
    """Whether the fixes of each class with a repeat request hold (STK-5622: of 27 such requests done from 3 to 12
    December 2026, 5 came back after their fix), by its class: {class: {issue, fixes: the changes merged before `until`
    for its request or any work under it, back: the times its class came back after the first of them merged and
    counted, as core.repeats counts them on the finding rows its request lists (None before a fix merged),
    engine_lines: the net lines those changes add to lifecycle.yml `repeats.engine`'s files, the lines added less those
    deleted, below 0 where they left the engine shorter, as the merge check last read each (core.minter `keep_seen`'s
    `added` and `deleted`; None where one was read before it kept both), the number the review's repeat gate reads
    (core.review `engine_lines`, STK-5854)}}. The monthly escapes review
    reads it from `mand report`."""
    from mandately.core import engine, minter, repeats     # each reads this module
    filed = [r for r in ledger.rows(kind=repeats.KIND) if r.data.get("issue") and r.opened < until]
    if not filed:
        return {}
    conf, out = policy.repeats or {}, {}
    hands = getattr(policy.repeat_sources.get("hand_fixes"), "times", 0) >= 1
    kept = repeats.normals(ledger)
    under: dict[str, set[str]] = {}             # each change's issues and the issues above them
    for _, c in fixes:
        under[c.id] = {i.removeprefix("board:") for k in change_issues(c) for i in engine.lineage(
            f"board:{k}", (rows[f"board:{k}"].data.get("parent") if f"board:{k}" in rows else None), ledger)}
    for r in filed:
        key = str(r.data["issue"]).upper()
        mine = sorted((at, c) for at, c in fixes if key in under[c.id])
        net = [None if s.get("added") is None or s.get("deleted") is None else
               {p: s["added"].get(p, 0) - s["deleted"].get(p, 0) for p in {*s["added"], *s["deleted"]}}
               for s in (c.data.get(minter.SEEN) or {} for _, c in mine)]
        cls, back = repeats.row_class(r), None
        if mine:
            found = [s for got in repeats.spells(ledger, mine[0][0], ops=True, ids=list(r.data.get("rows") or ()))
                     .values() for s in got if s.cls == cls and mine[0][0] < s.seen < until and
                     not s.out(conf, repeats.normal_of(ledger, s.kind, s.cause, kept), until, hands)]
            back = repeats.times(found)
        out[cls] = {"issue": key, "fixes": len(mine), "back": back, "engine_lines": None if None in net else sum(
            n for a in net for p, n in a.items() if any(fnmatchcase(p, g) for g in conf.get("engine") or ()))}
    return dict(sorted(out.items()))


def _version(rule: str) -> str | None:
    return rule.rsplit("@", 1)[1] if "@" in rule else None


def _after_a_run(pushes: list[dict], i: int, runs: list[Row], held) -> bool:
    """Did a run that held the version before push `i` (`held(run)`: the version it had) finish between that version's
    push and push `i`?"""
    start, at = datetime.fromisoformat(pushes[i - 1]["at"]), datetime.fromisoformat(pushes[i]["at"])
    return any(start <= r.closed <= at and held(r) == pushes[i - 1].get("version") for r in runs if r.closed)


def learning(policy: PolicySet, ledger: Ledger, since: datetime, until: datetime, found: dict | None = None) -> dict:
    """What the team changed in how it works, from the ledger:

    - rule_versions: versions of the rules first cited by a verdict in the window (the `@<version>` of a transition's
      rule), the first version the ledger holds left out: it is where the record starts, not a change.
    - proposals_merged: rule changes Mandately proposed because an ask kept getting the same answer (`proposal` rows,
      a widening on evidence left out) that merged in the window: decisions that became policy.
    - skill_changes: pushes of a new version of one of the team's skills in the window (`skills.push`, the first push
      of each skill left out); `skill_changes_after_runs`, those that came after a run of an agent that held the
      version before (its `skill_versions`), finished between that version's push and this one: learning from runs.
    - agent_changes and agent_changes_after_runs: the same for the agents' definitions (`agents.push`, a run's
      `agent_version`).
    With `found`, each as its row: under `version`, `proposal`, `skill` and `agent`.
    """
    first: dict[str, datetime] = {}
    for t in ledger.transitions():
        v = _version(t.rule)
        if v and not chain.is_erasure(t) and (v not in first or t.at < first[v]):
            first[v] = t.at
    start = min(first.values(), default=None)
    versions = sorted((at, v) for v, at in first.items() if at != start and _in(at, since, until))

    proposals = 0
    for r in ledger.rows(kind="proposal"):
        if r.data.get("evidence"):
            continue                            # a widening on evidence (core.proposals): no ask repeated
        merged = next((t for t in ledger.transitions(r.id) if t.to_state == "merged"), None)
        proposals += bool(merged and _in(merged.at, since, until))
        if found is not None and merged and _in(merged.at, since, until):
            found.setdefault("proposal", []).append(_unit(r, merged.at))

    runs = [r for r in counted_runs(ledger) if r.closed]

    def changes(kind: str, held_by) -> tuple[list[dict], int]:
        """Each push in the window of a new version of a `kind` row, and how many came after a run. `held_by(row)`
        is the version a run had of that row's skill or agent."""
        out = []
        for row in ledger.rows(kind=kind):
            pushes, held = row.data.get("pushes") or [], held_by(row)
            for i in range(1, len(pushes)):
                if pushes[i].get("version") != pushes[i - 1].get("version") and \
                        _in(datetime.fromisoformat(pushes[i]["at"]), since, until):
                    out.append({"row": row.id, "name": row.data.get("name") or row.id.split(":", 1)[1],
                                "at": pushes[i]["at"], "version": pushes[i].get("version"),
                                "after_a_run": _after_a_run(pushes, i, runs, held)})
        return sorted(out, key=lambda c: c["at"]), sum(c["after_a_run"] for c in out)

    def skill_held(row: Row):
        name = row.data.get("name") or row.id.split(":", 1)[1]
        return lambda run: (run.data.get("skill_versions") or {}).get(name)

    def agent_held(row: Row):
        agent = row.id.split(":", 1)[1]
        return lambda run: run.data.get("agent_version") if run.data.get("agent") == agent else None

    skills, skills_after = changes("skill", skill_held)
    agents, agents_after = changes("agent", agent_held)
    if found is not None:
        found["version"] = [{"at": at.isoformat(), "version": v} for at, v in versions]
        found["skill"], found["agent"] = skills, agents
    return {"since": since.isoformat(), "until": until.isoformat(),
            "rule_versions": len(versions), "versions": [{"version": v, "at": at.isoformat()} for at, v in versions],
            "proposals_merged": proposals,
            "skill_changes": len(skills), "skill_changes_after_runs": skills_after, "skills": skills,
            "agent_changes": len(agents), "agent_changes_after_runs": agents_after, "agents": agents}


SCRIPT = "mandately"            # the actor of a move Mandately makes as code (core.roles MANDATELY)
# Mandately's own records, which are no move on the work: a redaction, a kind of work or a playbook read from the board,
# a project's start read from the board, or a finding seen or cleared (core.health `keep`).
FINDINGS = "findings."           # the rules a finding row's transitions are recorded under (core.health `keep`)
NOT_MOVES = ("evidence.", "kinds.", "playbooks.", "projects.started", FINDINGS)
TOKEN_KINDS = ("input_tokens", "output_tokens", "cache_read_tokens", "cache_write_tokens")


def run_tokens(row: Row) -> int | None:
    """The tokens a run used, every kind added up; None when its usage was not reported."""
    usage = [u for u in row.data.get("usage") or [] if isinstance(u, dict)]
    return sum(int(u.get(k) or 0) for u in usage for k in TOKEN_KINDS) if usage else None


def _family(rule: str) -> str:
    """The part of Mandately a rule belongs to: `minter.started@1a2b` is the minter's, `prices.yml: caps.x` prices'."""
    return rule.split("@", 1)[0].split(".", 1)[0].split(":", 1)[0] or "(none)"


def scripts(policy: PolicySet, ledger: Ledger, since: datetime, until: datetime, found: dict | None = None) -> dict:
    """What Mandately's scripts did against what the agents did, in the window:

    - script_moves: the transitions Mandately made as code (actor `mandately`) on any row but a run's, without its own
      records (NOT_MOVES), erasures and a word's copies; `by_script`, the moves and the units moved per part of
      Mandately, named by its rules (`minter`, `shipper`, `integrator`, `ask`).
    - model_moves: the transitions agents made on the same rows (actor type `agent`, or an agent people.yml names).
    - deterministic_first_share: script moves over script and model moves (`moves_n`); None while there are neither.
    - run_tokens_median: the median tokens of the agents' counted runs that finished in the window (`run_tokens`), over
      the `runs_n` runs with usage.
    - tokens_avoided: per part, the units it moved times the median tokens of the run that would have moved them
      instead, one run per unit: the runs of the agent named like that part (an `agent` row whose name is the part's,
      as an agent Integrator is `integrator`'s), else every agent's runs; `equivalent` names which. None without runs
      with usage in the window; the total adds up the parts that have one, over `units_moved`.
    With `found`, each move as its row under `move` (`by` a script or an agent), each run with usage under `tokens`
    and each part under `part`.
    """
    kinds = {r.id: r.kind for r in ledger.rows()}
    by_script: dict[str, dict] = {}
    model = 0
    for t in ledger.transitions(since=since):
        if (not _in(t.at, since, until) or forwarded(t) or chain.is_erasure(t)
                or kinds.get(t.row_id) in (None, "run")):
            continue
        if t.actor == SCRIPT and t.actor_type == "bot":
            if not t.rule.startswith(NOT_MOVES):
                entry = by_script.setdefault(_family(t.rule), {"moves": 0, "units": set()})
                entry["moves"] += 1
                entry["units"].add(t.row_id)
                if found is not None:
                    found.setdefault("move", []).append(_unit(ledger.get(t.row_id), t.at, row_id=t.row_id, by="script",
                                                              who=t.actor, rule=t.rule))
        elif t.actor_type == "agent" or policy.is_agent(t.actor):
            model += 1
            if found is not None:
                found.setdefault("move", []).append(_unit(ledger.get(t.row_id), t.at, row_id=t.row_id, by="agent",
                                                          who=t.actor, rule=t.rule))

    used = [(r, n) for r in counted_runs(ledger) if r.closed and _in(r.closed, since, until)
            and (n := run_tokens(r)) is not None]
    names = {str(r.data.get("name") or "").lower(): r.id.split(":", 1)[1] for r in ledger.rows(kind="agent")}

    def median(xs: list[int]) -> int | None:
        return round(statistics.median(xs)) if xs else None

    parts = {}
    for family, e in sorted(by_script.items()):
        agent = names.get(family)
        own = [n for r, n in used if agent and r.data.get("agent") == agent]
        per_run = median(own or [n for _, n in used])
        units = len(e["units"])
        parts[family] = {"moves": e["moves"], "units": units, "equivalent": agent if own else "any agent",
                         "run_tokens_median": per_run, "tokens_avoided": None if per_run is None else units * per_run}
    script = sum(p["moves"] for p in parts.values())
    avoided = [p["tokens_avoided"] for p in parts.values() if p["tokens_avoided"] is not None]
    if found is not None:
        found["tokens"] = [_unit(r, r.closed, agent=r.data.get("agent"), tokens=n) for r, n in used]
        found["part"] = [{"part": f, **{k: p[k] for k in ("units", "equivalent", "run_tokens_median", "tokens_avoided")}}
                         for f, p in parts.items() if p["tokens_avoided"] is not None]
    return {"since": since.isoformat(), "until": until.isoformat(), "script_moves": script, "model_moves": model,
            "moves_n": script + model, "deterministic_first_share": _per(script, script + model),
            "run_tokens_median": median([n for _, n in used]), "runs_n": len(used),
            "tokens_avoided": sum(avoided) if avoided else None,
            "units_moved": sum(p["units"] for p in parts.values()), "by_script": parts}


# --- the numbers as rows -------------------------------------------------------------------------------------------

UPKEEP = ("escapes", "reopened", "heals_held", "person_fixes", "owner_answers")    # `upkeep`'s numbers, in order
OTHER = "other"                         # an escape line whose triage word is none of core.heals ESCAPES
UNNAMED = "no row named"                # a heal recorded with no heals.yml row's name (core.reactions REACTION)


def upkeep(policy: PolicySet, ledger: Ledger, until: datetime, days: int = 21, now: datetime | None = None) -> dict:
    """Whether Mandately runs without a person stepping in (outcome 8, STK-5763): five numbers a day over the `days`
    whole UTC days before `until`'s day, over the last 7 against the 7 before, and the first four read against their
    targets (lifecycle.yml `repeats.targets`, each `at_most` or `at_least`). Each is counted as its source counts it:
    - escapes: escape lines kept (core.repeats `heard`), by the day written and by the word each opens with (core.heals
      `triage`: one of ESCAPES, else OTHER), a day's mean against its target.
    - reopened: repeat requests opened again (core.repeats REOPENED) over those filed (FILED), by the day of each.
    - heals_held: of the spells a heals.yml row's heal cleared (core.repeats `Spell.heal`, no fix by hand), by the day
      each cleared, those whose finding row (its kind and subject) began no spell within `repeats.hold_h` hours of the
      clear; one still inside those hours at `now` is `pending`, in no share. By heals.yml row (its REACTION) and in
      all; the target holds each row to it.
    - person_fixes: spells cleared by a fix by hand (HAND_FIX) a person made, as the `hand_fixes` source counts a fix
      by hand (`Spell.out`: a real wait counts none), by the day each cleared; the doctor's and the agents' are not.
    - owner_answers: the owner's decisions, as `measure` counts decisions (`_touches`), a day's mean; no target.
    A share with nothing to share (no request filed, no heal held or back) meets its target while nothing it counts
    happened. Each day's `met` reads the targets over the 7 days that end with it (None before 7 days are read);
    `days_met` is how many days in a row, up to the last, met every target. `now` (default `until`) is when a heal's
    hours are read to."""
    from mandately.core import heals, repeats     # each reads this module
    end = until.astimezone(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    start, now = end - timedelta(days=days), now or until
    conf = policy.repeats or {}
    hold = timedelta(hours=conf.get("hold_h") or 24)        # the default pack's, for rules with no `repeats` block
    rows = {(start + timedelta(days=i)).date().isoformat(): {
        "escapes": dict.fromkeys((*heals.ESCAPES, OTHER), 0), "filed": 0, "reopened": 0, "heals": {},
        "person_fixes": 0, "owner_answers": 0} for i in range(days)}

    def on(at: datetime) -> dict:
        return rows[at.astimezone(timezone.utc).date().isoformat()]

    for got in repeats.spells(ledger, start - timedelta(microseconds=1), heard=repeats.ESCAPE).values():
        for s in got:
            if start <= s.seen < end:
                m = repeats.ESCAPE_LINE.search(s.said)
                word = heals.triage(m["says"]) if m is not None else ""
                on(s.seen)["escapes"][word if word in heals.ESCAPES else OTHER] += 1
    for r in ledger.rows(kind=repeats.KIND, since=start):
        for t in ledger.transitions(r.id):
            if start <= t.at < end and t.rule in (repeats.FILED, repeats.REOPENED):
                on(t.at)["filed" if t.rule == repeats.FILED else "reopened"] += 1
    found: dict[str, list] = {}                 # each finding row's spells, oldest first
    ids = [r.id for r in ledger.rows(kind="finding", since=start)]
    for got in repeats.spells(ledger, None, ops=True, ids=ids).values():
        for s in got:
            if s.kind not in repeats.HEARD:
                found.setdefault(s.row, []).append(s)
    for s in (s for mine in found.values() for s in mine):
        last = s.heal()
        if last is not None and last.data.get(heals.HAND_FIX) and start <= s.cleared < end:
            on(s.cleared)["person_fixes"] += not s.out(conf) and _person_said(last.actor, policy, last.actor_type)
    for s, name, how in heal_holds(found, hold, now):
        if start <= s.cleared < end:
            on(s.cleared)["heals"].setdefault(name, dict.fromkeys(("held", "back", "pending"), 0))[how] += 1
    for t, decided in _touches(policy, _by_row(ledger), start, end):
        on(t.at)["owner_answers"] += decided and t.actor in policy.owner

    targets = conf.get("targets") or {}
    out = [{"day": day, **r} for day, r in rows.items()]
    for i, d in enumerate(out):
        d["met"] = _met(_upkept(out[i - 6:i + 1]), targets)["all"] if i >= 6 else None
    week, before = _upkept(out[-7:]), _upkept(out[-14:-7]) if days >= 14 else None
    met = _met(week, targets)
    in_a_row = next((n for n, d in enumerate(reversed(out)) if not d["met"]), len(out))
    return {"since": start.isoformat(), "until": end.isoformat(), "hold_h": hold.total_seconds() / 3600,
            "days": out, "week": week, "before": before, "targets": met["targets"],
            "met": "met" if met["all"] else "not met", "days_met": in_a_row}


def heal_holds(found: dict[str, list], hold: timedelta, now: datetime) -> Iterator[tuple]:
    """Each spell a heals.yml row's heal cleared (core.repeats `Spell.heal`, no fix by hand), among `found` (each
    finding row's spells), with its row's name (its REACTION, else UNNAMED) and whether it held: `back` when its finding
    row began its next spell within `hold` of the clear on the same thing (`Spell.what`, core.health WHAT, where both
    spells say it), `pending` while it is still inside `hold` at `now`, else `held`. A next spell on another thing is
    something new that ended, not the heal undone: on 2026-12-11 STK-5452 waited on STK-5501, then STK-5502, then
    STK-5503, each written after the one before closed, and each `stale_waits` heal that took one off read as `back`
    (STK-5803). The one definition of a heal that holds: `upkeep` counts by it, and core.repeats files a row that does
    not hold."""
    from mandately.core import heals, reactions     # each reads this module
    for mine in found.values():
        mine = sorted(mine, key=lambda s: s.seen)
        for s, nxt in zip(mine, [*mine[1:], None]):
            last = s.heal()
            if last is None or last.data.get(heals.HAND_FIX):
                continue
            yield s, str(last.data.get(reactions.REACTION) or UNNAMED), \
                "back" if nxt is not None and nxt.seen - s.cleared <= hold and \
                (not s.what or not nxt.what or nxt.what == s.what) else \
                "pending" if s.cleared + hold > now else "held"


def within(target: dict, value: float) -> bool:
    """Is `value` within a lifecycle.yml `repeats.targets` row: at most its `at_most`, else at least its `at_least`."""
    return value <= target["at_most"] if "at_most" in target else value >= target["at_least"]


def _upkept(span: list[dict]) -> dict:
    """`upkeep`'s numbers over the days in `span`."""
    n = len(span)
    words = {w: sum(d["escapes"][w] for d in span) for w in span[0]["escapes"]} if span else {}
    lines, filed, reopened = sum(words.values()), sum(d["filed"] for d in span), sum(d["reopened"] for d in span)
    by_row: dict[str, dict] = {}
    for d in span:
        for name, h in d["heals"].items():
            mine = by_row.setdefault(name, dict.fromkeys(("held", "back", "pending"), 0))
            for k, v in h.items():
                mine[k] += v
    for h in by_row.values():
        h["share"] = _per(h["held"], h["held"] + h["back"])
    held, back = sum(h["held"] for h in by_row.values()), sum(h["back"] for h in by_row.values())
    answers = sum(d["owner_answers"] for d in span)
    return {"days": n, "escapes": _per(lines, n, 1), "escape_lines": lines, "by_class": words,
            "filed": filed, "reopened": reopened, "reopened_share": _per(reopened, filed),
            "heals": {"held": held, "back": back, "pending": sum(h["pending"] for h in by_row.values()),
                      "share": _per(held, held + back), "rows": dict(sorted(by_row.items()))},
            "person_fixes": sum(d["person_fixes"] for d in span),
            "owner_answers": _per(answers, n, 1), "owner_answers_n": answers}


def _met(n: dict, targets: dict) -> dict:
    """Each target of lifecycle.yml `repeats.targets` read on `upkeep`'s numbers `n`: {targets: {name: {its bound,
    value, met}}, all: whether every one is met}. A share with nothing to share is met while nothing it counts came."""
    rows = n["heals"]["rows"]
    value = {"escapes": n["escapes"], "reopened": n["reopened_share"], "heals_held": n["heals"]["share"],
             "person_fixes": n["person_fixes"]}

    def meets(key: str) -> bool:
        if key == "heals_held":                 # each heals.yml row's share, held to it on its own
            return all(within(targets[key], h["share"]) for h in rows.values() if h["share"] is not None)
        return within(targets[key], value[key]) if value[key] is not None else key != "reopened" or not n["reopened"]

    out = {k: {**{b: t[b] for b in ("at_most", "at_least") if b in t}, "value": value[k],
               "met": "met" if meets(k) else "not met"} for k, t in targets.items()}
    if "heals_held" in out:
        low = min(((h["share"], name) for name, h in rows.items() if h["share"] is not None), default=None)
        out["heals_held"]["lowest"] = {"row": low[1], "share": low[0]} if low else None
    return {"targets": out, "all": all(v["met"] == "met" for v in out.values())}


# --- the rows behind each number (STK-5767) -----------------------------------------------------------------------
# Issue age's buckets: the most days open each holds (None: no most), in order, with its words.
AGE = (("day", 1, "Under a day"), ("days", 3, "1 to 3 days"), ("week", 7, "3 to 7 days"), ("weeks", 14, "1 to 2 weeks"),
       ("month", 28, "2 to 4 weeks"), ("older", None, "Over 4 weeks"))


def age(policy: PolicySet, ledger: Ledger, at: datetime, by: Slice | None = None, found: dict | None = None) -> dict:
    """Issue age: the requests open at `at` (opened before it and not closed by it; an ask issue left out), by how long
    each had been open then, in AGE's buckets: each bucket's count, every open request's count and their median days
    open. With `by`, over the slice's requests (`sliced`). With `found`, each request as its row under `age` and
    `age.<bucket>` (`rows`)."""
    keep = None if by is None else sliced(policy, ledger, by)
    counts, days = {k: 0 for k, _, _ in AGE}, []
    for r in sorted(ledger.rows(kind="request"), key=lambda r: (r.opened, r.id)):
        if r.opened >= at or r.closed is not None and r.closed < at or policy.is_ask(r.data) or not _kept(keep, r):
            continue
        d = (at - r.opened).total_seconds() / 86400
        days.append(d)
        bucket = next(k for k, most, _ in AGE if most is None or d < most)
        counts[bucket] += 1
        if found is not None:
            u = _unit(r, r.opened, days_open=d, bucket=bucket, state=r.state, project=r.data.get("project"))
            found.setdefault("age", []).append(u)
            found.setdefault(f"age.{bucket}", []).append(u)
    return {"at": at.isoformat(), "open": len(days), "median_days": round(statistics.median(days), 1) if days else None,
            "buckets": [{"key": k, "label": label, "n": counts[k]} for k, _, label in AGE]}


# The rows each number of MEASURES counts: the group `measure` puts them under, and the value a row must hold to count
# (None: every row of the group). A ratio's rows are its numerator's; its denominator is merged changes, a number too.
MEASURE_ROWS = {"merged_changes": ("merged", None), "merged_per_week": ("merged", None),
                "agent_made_share": ("merged", None), "issues_done": ("done", None),
                "issues_done_per_week": ("done", None), "release_to_done_median_h": ("done", "release_to_done_h"),
                "filed_to_done_median_h": ("done", None), "open_to_merge_median_h": ("merged", "open_to_merge_h"),
                "review_wait_median_h": ("review", None), "person_touches_per_merged": ("touches", None),
                "owner_touches_per_merged": ("touches", "owner"), "decisions_per_merged": ("touches", "decision"),
                "cost_per_merged_change": ("spend", None), "oversight_hours_per_merged": ("oversight", None),
                "deploys": ("deploys", None)}
# The rows each number of Delivery and of the report sections counts (`delivery.<key>`, `<section>.<key>`, as Reports
# names them): the function that counts them, the group it puts them under, and what a row must hold to count: a
# column that is true, (column, value) for one equal to it, or None for every row of the group. A literacy key reads
# its records (`literacy`), each person's who has one, else the people with none.
REPORT_ROWS = {"delivery.deploys": ("dora", "deploys", None), "delivery.deploys_per_week": ("dora", "deploys", None),
               "delivery.change_lead_time_median_h": ("dora", "lead", None),
               "delivery.change_fail_rate": ("dora", "shipped", None),
               "delivery.recovery_median_h": ("dora", "failed", "recovery_h"),
               "escapes.escaped": ("escapes", "escape", "came_back"), "escapes.escape_rate": ("escapes", "escape", None),
               "escapes.reverted": ("escapes", "escape", "reverted"),
               "escapes.reopened": ("escapes", "escape", "reopened"),
               "escapes.incidents": ("escapes", "incident", None),
               "learning.rule_versions": ("learning", "version", None),
               "learning.proposals_merged": ("learning", "proposal", None),
               "learning.skill_changes": ("learning", "skill", None),
               "learning.skill_changes_after_runs": ("learning", "skill", "after_a_run"),
               "learning.agent_changes": ("learning", "agent", None),
               "learning.agent_changes_after_runs": ("learning", "agent", "after_a_run"),
               "scripts.script_moves": ("scripts", "move", ("by", "script")),
               "scripts.model_moves": ("scripts", "move", ("by", "agent")),
               "scripts.deterministic_first_share": ("scripts", "move", None),
               "scripts.run_tokens_median": ("scripts", "tokens", None),
               "scripts.tokens_avoided": ("scripts", "part", None),
               "literacy.current": ("literacy", "training", ("state", "current")),
               "literacy.due": ("literacy", "training", ("state", "due")),
               "literacy.no_record": ("literacy", "training", ("state", "no record"))}
# What a row of each group holds, in order: the columns of its table and its CSV.
COLUMNS = {"merged": ("row", "issue", "title", "at", "agent_made", "open_to_merge_h"),
           "done": ("row", "issue", "title", "at", "filed_to_done_h", "release_to_done_h"),
           "review": ("row", "issue", "title", "at", "reviewer", "review_wait_h"),
           "touches": ("row", "issue", "title", "at", "who", "rule", "owner", "decision"),
           "spend": ("row", "issue", "title", "at", "paid_for", "cost"),
           "oversight": ("row", "issue", "title", "at", "who", "kind", "minutes"),
           "deploys": ("row", "issue", "title", "at", "repo", "environment", "sha"),
           "state": ("row", "issue", "title", "entered", "at", "hours"),
           "wip": ("row", "issue", "title", "at", "state"),
           "verdict": ("row", "issue", "title", "at", "who", "rule", "reason"),
           "age": ("row", "issue", "title", "at", "days_open", "bucket", "state", "project"),
           "lead": ("row", "issue", "title", "at", "deploy", "hours"),
           "shipped": ("row", "issue", "title", "at", "repo", "environment", "failed"),
           "failed": ("row", "issue", "title", "at", "repo", "environment", "recovery_h"),
           "escape": ("row", "issue", "title", "at", "klass", "gate", "came_back", "reverted", "reopened"),
           "incident": ("row", "issue", "title", "at", "severity", "state"),
           "version": ("at", "version"), "proposal": ("row", "issue", "title", "at"),
           "skill": ("row", "name", "at", "version", "after_a_run"), "agent": ("row", "name", "at", "version", "after_a_run"),
           "move": ("row", "issue", "title", "at", "by", "who", "rule"),
           "tokens": ("row", "issue", "title", "at", "agent", "tokens"),
           "part": ("part", "units", "equivalent", "run_tokens_median", "tokens_avoided"),
           "training": ("who", "topic", "at", "valid_until", "state")}


def group_of(key: str) -> str:
    """The group of a number's rows (COLUMNS): a key of MEASURES, `wip`, `state.<state>`, `verdict.<verdict>`, `age`
    or `age.<bucket>`; KeyError for any other."""
    if key in MEASURE_ROWS:
        return MEASURE_ROWS[key][0]
    if key in REPORT_ROWS:
        return REPORT_ROWS[key][1]
    head = key.split(".", 1)[0]
    if key == "wip" or head in ("state", "verdict") and "." in key or key == "age" or \
            head == "age" and key[4:] in {k for k, _, _ in AGE}:
        return head
    raise KeyError(key)


def rows(policy: PolicySet, ledger: Ledger, since: datetime, until: datetime, key: str,
         by: Slice | None = None) -> list[dict]:
    """The rows the number `key` counts in [since, until), over the slice `by`, each as `_unit` gives it with its
    group's columns (COLUMNS), the oldest first: counted by the same function that counts the number, never another
    way (`measure`, `flow`, `verdicts`, `age`, `dora`, `escapes`, `learning` or `scripts`, each with `found`; a
    literacy key from `literacy`'s own records). Issue age is read at `until`. The report sections are the whole
    team's, as they count: `by` slices only what their function slices. KeyError for a key `group_of` does not know."""
    group, found = group_of(key), {}
    if key in MEASURE_ROWS or key in REPORT_ROWS:
        reader, _, only = REPORT_ROWS.get(key) or ("measure", *MEASURE_ROWS[key])
        if reader == "literacy":
            found[group] = trained(literacy(policy, ledger, since, until))
        elif reader in ("measure", "dora"):
            {"measure": measure, "dora": dora}[reader](policy, ledger, since, until, by, found)
        else:
            {"escapes": escapes, "learning": learning, "scripts": scripts}[reader](policy, ledger, since, until, found)
        out = [r for r in found.get(group, []) if only is None or (r.get(only[0]) == only[1] if isinstance(only, tuple)
                                                                    else r.get(only) is not None
                                                                    and r.get(only) is not False)]
    else:
        if group == "verdict":
            verdicts(policy, ledger, since, until, by, found)
        elif group == "age":
            age(policy, ledger, until, by, found)
        else:
            flow(policy, ledger, since, until, by=by, found=found)
        out = found.get(key, [])
    return [{c: round(r.get(c), 3) if isinstance(r.get(c), float) else r.get(c) for c in COLUMNS[group]}
            for r in sorted(out, key=lambda r: (r.get("at") or "", str(r.get("row") or r.get("who") or r.get("part"))))]


def trained(lit: dict) -> list[dict]:
    """The training records' rows, one per person as `literacy` counts people: a person due on any topic is due, with
    the topics that lapsed, the latest date among them and the first day one lapsed; a current person with every topic,
    its latest date and the first day one lapses (None: none lapses); and each person with no record."""
    each: dict[str, list[dict]] = {}
    for e in lit["records"]:
        each.setdefault(e["person"], []).append(e)
    out = []
    for who, es in each.items():
        due = [e for e in es if e["state"] == "due"]
        behind = due or es
        lapse = sorted(e["valid_until"] for e in behind if e["valid_until"])
        out.append({"who": who, "topic": ", ".join(e["topic"] for e in behind if e["topic"]) or None,
                    "at": max(e["date"] for e in behind), "valid_until": lapse[0] if lapse else None,
                    "state": "due" if due else "current"})
    return out + [{"who": p, "topic": None, "at": None, "valid_until": None, "state": "no record"}
                  for p in lit["no_record"]]


PERIODS = ("day", "week")
DELIVERY_KEYS = (("deploys", None), ("deploys_per_week", None),
                 ("change_lead_time_median_h", "change_lead_time_n"),
                 ("change_fail_rate", "deploys_with_new_changes"), ("recovery_median_h", "recovery_n"))
VERDICT_KEYS = ("proceed", "ask", "refuse", "record")
# Each report's keys with the count behind each (None: a count itself), in the order a report shows them.
ESCAPE_KEYS = (("escaped", "merged"), ("escape_rate", "merged"), ("reverted", None), ("reopened", None),
               ("incidents", None))
LEARNING_KEYS = (("rule_versions", None), ("proposals_merged", None), ("skill_changes", None),
                 ("skill_changes_after_runs", "skill_changes"), ("agent_changes", None),
                 ("agent_changes_after_runs", "agent_changes"))
SCRIPT_KEYS = (("script_moves", None), ("model_moves", None), ("deterministic_first_share", "moves_n"),
               ("run_tokens_median", "runs_n"), ("tokens_avoided", "units_moved"))


def recorded(ledger: Ledger, since: datetime, until: datetime) -> bool:
    """Whether the ledger holds anything in [since, until): a window with nothing recorded is not measured, because
    the ledger cannot tell a quiet week from one nobody watched (`mand report`'s and Overview's last week). A finding
    seen or cleared (core.health `keep`) is the watch's own record, not the team's, and holds nothing for it."""
    return any(t.at < until and not chain.is_erasure(t) and not t.rule.startswith(FINDINGS)
               for t in ledger.transitions(since=since))


def rebase(policy: PolicySet, ledger: Ledger, base: dict | None, window: tuple[datetime, datetime] | None,
           deploys: bool) -> tuple[dict | None, dict | None]:
    """The recorded baseline `base` as every reader takes it, and DORA's keys (`dora`) over its `window`: None without
    one, or while the ledger holds no deploy (`deploys` false). A baseline recorded before deploys were counted as
    `dora` counts them (STK-2737) holds an older figure: the ledger's count for its window stands, and the recorded one
    is kept as `deploys_as_recorded` (`mand report` and Overview alike)."""
    delivery = dora(policy, ledger, *window) if deploys and window else None
    if delivery and (base or {}).get("deploys") not in (None, delivery["deploys"]):
        base = {**base, "deploys": delivery["deploys"], "deploys_as_recorded": base.get("deploys")}
    return base, delivery


def periods(since: datetime, until: datetime, period: str) -> list[tuple[datetime, datetime]]:
    """The days (from midnight UTC) or the ISO weeks (from Monday) that meet [since, until), each cut to `until`, so
    the last one may be a period so far. `since` is moved back to the start of its own day or week. `window` is the
    one period [since, until) as given (a baseline's)."""
    if period == "window":
        return [(since, until)] if since < until else []
    if period not in PERIODS:
        raise ValueError(f"a period is one of {(*PERIODS, 'window')}, not {period!r}")
    start = since.astimezone(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    if period == "week":
        start -= timedelta(days=start.weekday())
    step = timedelta(days=1 if period == "day" else 7)
    out = []
    while start < until:
        out.append((start, min(start + step, until)))
        start += step
    return out


def table(policy: PolicySet, ledger: Ledger, since: datetime, until: datetime, period: str) -> list[dict]:
    """Every number for each period of [since, until) (see `periods`), as rows: {period, since, until, key, value, n}.

    Keys: each MEASURES key, with n its COUNTED_BY count; `flow.wip_at_end`, and `flow.time_in_state.<state>` with the
    spells it is a median of; once the ledger holds a deploy, `delivery.<key>` for DORA's four keys; `rules.<verdict>`
    for each verdict's count, `rules.asks_agreed` and `rules.disagreed`; `escapes.<key>` (ESCAPE_KEYS), with
    `escapes.class.<class>` and `escapes.craft.<craft>` the changes that came back of those merged in each;
    `learning.<key>` (LEARNING_KEYS); `scripts.<key>` (SCRIPT_KEYS), with `scripts.part.<part>` each part's moves over
    the units it moved. A value of None is not measured: a dashboard shows it as that, never as 0. Each period's
    numbers are `measure`'s, `flow`'s, `dora`'s, `verdicts`'s, `escapes`', `learning`'s and `scripts`' for it."""
    deploys = bool(_deploys(ledger, {}))
    out: list[dict] = []
    for s, u in periods(since, until, period):
        def row(key: str, value, n=None) -> None:
            out.append({"period": period, "since": s, "until": u, "key": key, "value": value, "n": n})

        m = measure(policy, ledger, s, u)
        for key, _ in MEASURES:
            row(key, m.get(key), m.get(COUNTED_BY[key]) if key in COUNTED_BY else None)
        f = flow(policy, ledger, s, u)
        row("flow.wip_at_end", f["wip_at_end"])
        for state, v in f["time_in_state_median_h"].items():
            row(f"flow.time_in_state.{state}", v, f["time_in_state_n"][state])
        if deploys:
            d = dora(policy, ledger, s, u)
            for key, n in DELIVERY_KEYS:
                row(f"delivery.{key}", d[key], d[n] if n else None)
        v = verdicts(policy, ledger, s, u)
        for key in VERDICT_KEYS:
            row(f"rules.{key}", v["counts"].get(key, 0))
        row("rules.asks_agreed", v["asks_agreed"], v["counts"].get("ask", 0))
        row("rules.disagreed", v["disagreed"])
        for name, keys, got in (("escapes", ESCAPE_KEYS, escapes(policy, ledger, s, u)),
                                ("learning", LEARNING_KEYS, learning(policy, ledger, s, u)),
                                ("scripts", SCRIPT_KEYS, scripts(policy, ledger, s, u))):
            for key, n in keys:
                row(f"{name}.{key}", got[key], got[n] if n else None)
            if name == "escapes":
                for part in ("class", "craft"):
                    for k, e in got[f"by_{part}"].items():
                        row(f"escapes.{part}.{k}", e["escaped"], e["merged"])
            if name == "scripts":
                for k, e in got["by_script"].items():
                    row(f"scripts.part.{k}", e["moves"], e["units"])
    return out


# Why a number is missing when no source can give it yet. Read by a team's owner in `mand baseline` and `mand report`
# (baseline.py reads them here).
NO_SOURCE = {
    "cost_per_merged_change": "No spend source is connected yet, so model and agent costs are not on the ledger.",
    "deploys": "Git shows merges, not deploys. Deploys need your release history, which is not connected yet.",
}
NOTHING_IN_WINDOW = "Nothing happened in this period to measure it from."
NO_PEOPLE_TIME = "No person answered an ask, closed a step or reviewed a change in this window."   # core.outcomes too
# Why a number is missing when there is something to count it over but no person acted in the window: the same line
# the report's mix by people's minutes gives (core.outcomes), so every reader of oversight hours says the same.
NO_ACT = {"oversight_hours_per_merged": NO_PEOPLE_TIME}


def why_missing(key: str, m: dict) -> str:
    """Why a number is None: no person acted in a window with something to count it over (NO_ACT), its source is
    missing (NO_SOURCE), or nothing in the window counts toward it."""
    counted = COUNTED_BY.get(key)
    if key in NO_ACT and m.get(counted):
        return NO_ACT[key]
    if key in NO_SOURCE and (not counted or m.get(counted)):
        return NO_SOURCE[key]
    return NOTHING_IN_WINDOW
