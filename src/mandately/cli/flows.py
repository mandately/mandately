# SPDX-License-Identifier: BUSL-1.1
"""Flows · Issues on the stack's page (STK-2976, board 26; decisions UI4, UI8, UI10 and UI11 in the operating company's
docs/operating-company-runbook/11_ui_gaps.md): how each playbook phase performed over the last 14 days.

`data(...)` reads it from the ledger the watch writes and counts nothing itself: each number is core.metrics' (`phases`,
`flow`, `dora`: callers format, never recount), over one playbook's requests. An item belongs to the playbook its
request runs (`data.playbook` on the request's row, core.engine; core.checks `request_of`), and a phase shows numbers
only where the ledger attributes work to it:

- the playbook's first phase when a `release` ends it (release, shape, question): `phases`' released, release wait
  and waiting release;
- plan and build: `phases`' items and runs per item, and, for build, the open requests past that phase's appetite now
  (core.appetite `counts`);
- review: `flow`'s time in the state the board's `in_review` maps to;
- merge: `phases`' merged changes and opened to merged, `measure`'s own over the playbook's changes;
- ship: `dora`'s deploys and failed runs, of every playbook's work;
- alert and close (incident): `phases`' incidents opened, and closed with the time from opened to closed.

Every other phase (design, check, switch on, follow ups, a measurement's measure, read and decide, an incident's
diagnose, act and fix, a rollout's collect, pin, verify and live check, and a team's own) is read through the core's
one phase definition (core.phases `evidence`, STK-3113): the items whose phase ended in the window by its own word or
result, their median time in it, the items in it now, and how many each exit word ended (`changes`, which sends a phase
back, as "Sent back"). A phase with nothing recorded in the window has an empty list, and the page says so. Items with
no playbook are counted apart, as `untyped`: no phase counts them. A pack with a `default` playbook (playbooks.yml)
leaves none without one: they run it (STK-3179).

Beside the window, the canvas's AppFlowsIssues (STK-3722) reads two more things, both through the same phase
definition. Each phase's items ended per week (`by_week`): `evidence` over each of the window's two weeks, each read as the
window is. And, while the control issue's `watch` lever stands (core.control
`levers`), what the rules would have decided at each phase since it was said (`would`): every decision the engine
judged on an issue of the playbook (a transition with `agrees` set, verdict proceed or ask: core.engine `_agrees`),
placed at the phase the issue was in when it was made (`_phase_at`, from `where`'s ends), with how many would have gone
ahead alone, how many would have asked, how many times the team did the same, and the rules that judged them.

Beside them, how many rows of each kind sit in each state now (`states`: requests, builds, runs and steps by their
state on the ledger), for the lifecycle editor under Advanced.

What it changes (STK-4066, outcome 2's item 4): playbooks.yml and lifecycle.yml's `request`, `build`, `run` and `step`
blocks, each value one setting in place (shell.js `setting`, STK-4063), whose change opens as a pull request. `FIELDS`
names each key it draws, a row's part as `[]` and a key under a mapping of named entries as `*` (cli/goto.py's walk),
and `FILES_ONLY` each key of those files it draws as no field, with why. Flows > Projects holds the stages
(cli/stages.py). The Flows > Issues before it (`flow:request-today`, whose edits went into the one draft) has no
address since mandately d65db2f9 (STK-4288, after outcome 2's parity read, STK-4077): Settings > Files is each file's
page, and a setting here is how a key changes.

What it changes (STK-4067, outcome 2's item 5): selection.yml under each phase's Advanced, each key one setting in
place (shell.js `setting`, STK-4063). A rule table is one setting whose field is the rules field (cli/admin.py `_rules`:
its facts, terms and verdicts from the schema, guard 5.5's lists; its must-haves from `LOCKED`), so a change across a
table opens as one pull request, refused in words where a must-have moves, a fact is no table's, or a class of work no
longer gets through (`must_have_problem`, `walk`); each value of `params` and `order` a table reads sits under it.
`FIELDS` names every key of the file but `format` (cli/admin.py `FILES_ONLY`). studio.js's draft of a table went with
today's page at mandately d65db2f9 (STK-4288): a table's change is its setting here, and selection.yml's page is
Settings > Files'.

Its calls (cli/page.py): `/api/flows` reads each playbook phase's last 14 days from the ledger for Flows > Issues, and
in the watch week what the rules would have decided at each phase.

For a change here: Flows > Issues (reworked to the canvas's AppFlowsIssues by STK-3722) is stored per control issue: it
reads the watch week's decisions per phase while the control issue's `watch` stands (core.flow_reads `judged`), and each
phase's weeks through core.phases `evidence`; its board's Watch week test backdates the `watch` word to the made week's
start (`_watch_since_the_week_began`, tests/screens/test_flows.py), since the harness says it after the week. The
studio's draft made on its flow (studio.js) is tested there too.
"""
from __future__ import annotations

from collections import Counter
from datetime import datetime, timedelta
from http import HTTPStatus

from mandately.cli import page
from mandately.core import appetite, control, flow_reads, metrics, phases, reads, selection
from mandately.core.ledger import Ledger
from mandately.core.policy import PolicySet
from mandately.core.roles import Role

DAYS = 14
WEEK = 7                        # the window's weeks, each a bar of `by_week`
START = ("release",)            # the exit word that makes a playbook's first phase its start
RUNS = ("plan", "build")        # the phases core.zoom attributes runs to
# What each exit word did, as the page says it beside its count; a team's own word reads "Said <word>".
SAID = {"ok": "Said ok", "changes": "Sent back", "on": "Switched on", "stay_off": "Stayed off", "release": "Released",
        "park": "Parked", "drop": "Dropped", "adopt": "Adopted", "stay": "Stayed", "stop": "Stopped"}


def span(hours: float | None) -> str:
    """A duration as the page says it: minutes under an hour, hours under two days, else days."""
    if hours is None:
        return "none yet"
    if hours < 1:
        return f"{max(1, round(hours * 60))} min"
    return f"{hours:.1f} h" if hours < 48 else f"{hours / 24:.1f} d"



def _phase(p: phases.Performance | None, exit_words: tuple[str, ...]) -> list[list[str]]:
    """One phase's window as the page shows it, from core.phases `evidence`; [] when nothing is recorded."""
    if p is None or not p.recorded:
        return []
    rows = [["Median time in it", span(p.median_h)], ["Ended", str(p.ended)], ["In it now", str(p.now)]]
    for w in exit_words:
        n = p.again if w in phases.AGAIN else p.by.get(w, 0)
        rows.append([SAID.get(w, f"Said {w.replace('_', ' ')}"), str(n)])
    return rows




def data(policy: PolicySet, ledger: Ledger, register: list[Role], now: datetime,
         control_issue: str | None = None) -> dict:
    """Each playbook's phases with evidence in the last DAYS days: {"playbooks": {book: {phase: [[label, value],
    ...]}}}, the items with no playbook (`untyped`), each phase's items ended per week (`by_week`, over `weeks`), and,
    while the control issue's `watch` stands (`watching`, when it was said), what the rules would have decided at each
    phase since (`would`, `judged`). `recorded` says, per phase, whether anything was counted for it in the window:
    the page reads it, never its rows' words, to say "Nothing recorded"."""
    since, until = now - timedelta(days=DAYS), now
    default = policy.playbooks.default if policy.playbooks else None
    books = policy.playbooks.playbooks if policy.playbooks else {}
    ids = flow_reads.books(policy, ledger, register, default)

    out: dict[str, dict[str, list[list[str]]]] = {b: {} for b in books}
    recorded: dict[str, dict[str, bool]] = {b: {} for b in books}   # anything counted for the phase, from its counts
    untyped = metrics.phases(policy, ledger, since, until, register, only=ids.get(None, set()))["requests_seen"]
    review = policy.state_for("in_review")
    ships = metrics.dora(policy, ledger, since, until)
    counts = appetite.counts(policy, ledger, register)
    seen = phases.seen(ledger)                          # read once, for the window, its weeks and the watch week
    perf = phases.evidence(policy, ledger, since, until, seen)
    weeks = [(since + timedelta(days=WEEK * i), min(since + timedelta(days=WEEK * (i + 1)), until))
             for i in range(DAYS // WEEK)]
    per_week = [phases.evidence(policy, ledger, a, b, seen) for a, b in weeks]
    lever = control.levers(control_issue, ledger).watching
    for b, pb in books.items():
        n = metrics.phases(policy, ledger, since, until, register, only=ids.get(b, set()))
        first = pb.phases[0] if pb.phases else None
        if first is not None and set(first.exit) & set(START):
            out[b][first.name] = [["Median wait for release", span(n["release_wait_median_h"])],
                                  ["Released", str(n["released"])], ["Waiting now", str(n["waiting_release"])]]
            recorded[b][first.name] = bool(n["released"] or n["waiting_release"])
        for phase in RUNS:
            if pb.phase(phase) is None:
                continue
            per = n[f"{phase}_runs_per_item_median"]
            out[b][phase] = [["Items", str(n[f"{phase}_items"])],
                             ["Runs per item", "none yet" if per is None else f"{per:.1f}"]]
            recorded[b][phase] = bool(n[f"{phase}_items"])
            if phase == "build":
                mine = [c for c in counts.values() if c.playbook == b and c.phase(phase) is not None]
                out[b][phase].append(["Past their appetite now",
                                      f"{sum(1 for c in mine if c.phase(phase).passed)} of {len(mine)}"])
                recorded[b][phase] = bool(n[f"{phase}_items"] or mine)
        if review and pb.phase("review") is not None:
            f = metrics.flow(policy, ledger, since, until, only=ids.get(b, set()))
            out[b]["review"] = [["Median in review", span(f["time_in_state_median_h"].get(review))],
                                ["Reviews", str(f["time_in_state_n"].get(review, 0))]]
            recorded[b]["review"] = bool(f["time_in_state_n"].get(review, 0))
        if pb.phase("merge") is not None:
            out[b]["merge"] = [["Merged", str(n["merged_changes"])],
                               ["Median from opened to merged", span(n["open_to_merge_median_h"])]]
            recorded[b]["merge"] = bool(n["merged_changes"])
        if pb.phase("ship") is not None:
            out[b]["ship"] = [["Ships, of all your work", str(ships["deploys"])], ["Failed", str(ships["failed_runs"])]]
            recorded[b]["ship"] = bool(ships["deploys"] or ships["failed_runs"])
        if pb.phase("alert") is not None:
            out[b]["alert"] = [["Incidents opened", str(n["incidents_opened"])]]
            recorded[b]["alert"] = bool(n["incidents_opened"])
        if pb.phase("close") is not None:
            out[b]["close"] = [["Closed", str(n["incidents_closed"])],
                               ["Median from opened to closed", span(n["incident_open_to_close_median_h"])]]
            recorded[b]["close"] = bool(n["incidents_closed"])
        for ph in pb.phases:
            if ph.name not in out[b]:
                out[b][ph.name] = _phase(perf.get((b, ph.name)), ph.exit)
                recorded[b][ph.name] = bool(out[b][ph.name])        # core.phases `Performance.recorded`
    by_week = {b: {ph.name: [w[(b, ph.name)].ended if (b, ph.name) in w else 0 for w in per_week]
                   for ph in pb.phases} for b, pb in books.items()}
    return {"days": DAYS, "since": since.isoformat(), "until": until.isoformat(), "untyped": untyped,
            "playbooks": out, "weeks": [[a.isoformat(), b.isoformat()] for a, b in weeks], "by_week": by_week,
            "watching": lever.at.isoformat() if lever else None,
            "would": flow_reads.judged(policy, ledger, max(lever.at, since), until, seen) if lever else {},
            "recorded": recorded, "states": in_states(ledger)}


def in_states(ledger: Ledger) -> dict[str, dict[str, int]]:
    """How many rows of each kind the lifecycle editor edits sit in each state now: {kind: {state: n}}, once per
    snapshot."""
    def make() -> dict[str, dict[str, int]]:
        return {k: dict(Counter(r.state for r in ledger.rows(kind=k))) for k in BLOCKS}
    return reads.memo(ledger, ("flows", "in_states"), make)


# --- the page's calls (cli/page.py) ------------------------------------------------------------------------------------
def kept(pg, policy: PolicySet):
    """Flows > Issues as the page keeps it (core.reads), with the control issue: the watch week's decisions."""
    return "flows", lambda snap, now: data(policy, snap, pg.register(), now, pg.control(snap))


def api_flows(call) -> dict:
    """GET /api/flows: each playbook phase's last 14 days, read from the ledger (`data`), with what the rules would have
    decided while the control issue's `watch` stands, so it is read with the control issue."""
    pg = call.page
    if pg.team is None:
        raise page.Refused("Each phase's last 14 days are on your stack's page, which reads your ledger. Here, mand "
                           "admin shows your rules only.", HTTPStatus.NOT_FOUND)
    policy = pg.team.rules()
    with pg.opened() as led:
        return call.served(led, kept(pg, policy), page.read_with(policy, pg.control(led)))


# --- what it changes (STK-4066) --------------------------------------------------------------------------------------
PB, LC, ROW, NAMED = "playbooks.yml", "lifecycle.yml", "[]", "*"
BLOCKS = ("request", "build", "run", "step")    # lifecycle.yml's blocks the lifecycle editor edits
PHASE = ("playbooks", ROW, "phases", ROW)
# Each state's keys it draws as a field, a block's own and the events each moves to a state.
STATE = ("owner", "terminal", "category", "timeout_h", "repeat_h", "escalate_to", "close_after_h", "close_to", "ask",
         "ask_routes", "ask_held", "ask_replies", "unless", ("review", "by"), ("review", "rounds"))
OWN_KEYS = {"request": ("start", "done", ("board_status", ROW), "changes", "passed"),
            "build": (("board_status", ROW), "changes", "passed"),
            "run": (("starts", "within_min"), ("starts", "retries"), ("starts", "every_min")), "step": ()}
EVENTS = {"run": ("run.queued", "run.started", "run.refused", ("run.finished", "ok"), ("run.finished", "failed"),
                  ("run.finished", "cancelled"), ("run.finished", "timed_out")),
          "step": ("step.opened", ("step.closed", "ok"), ("step.closed", "failed"), ("step.closed", "cancelled"))}
MARKS = ("kind", "playbook", "serves", "due", "after", "waits_on", "parked", "until", "more_lands", "land_after",
         "after_kind", "zoom", "type", "released_at", "held_at", "release_pos", "signature", "severity", ("ship", ROW),
         ("host", ROW))


def _keys(*parts) -> tuple[str, ...]:
    return tuple(x for p in parts for x in (p if isinstance(p, tuple) else (p,)))


# --- what it changes (STK-4067) --------------------------------------------------------------------------------------
SEL = "selection.yml"
# Every table of selection.yml, the control plane's and Mandately's own, each a setting where its phase's Advanced
# draws it (flows.js `SEL_AT`), and each value of `params` and `order` a table reads (flows.js `SEL_PARAMS`).
SEL_KEYS = (
    *((t,) for t in (*selection.TABLES, *selection.OWN)),
    *(("order", k) for k in selection.ORDER_KEYS),
    *(("params", "auto_release", k) for k in ("projects", "exclude", "parked", "defects_only", "sizes")),
    *(("params", k) for k in ("standing", "autorelease", "review_timeout_min", "unasked", "control_plane", "timezone",
                              "windows", "wip", "expedite_limit", "split", "harness_projects", "delegated_release",
                              "slot_limit_h")),
    *(("params", "widen", k) for k in ("compared", "unexplained")),
    *(("params", "waits_on_no_agent", k) for k in ("states", "kinds", "changes", "rows")),
    *(("params", "loop", k) for k in selection.LOOP),
    ("params", "filing", "needs", "*"),         # the chosen playbook's template, under `filing`
)
FIELDS = (                       # a phase's, a table's and the lifecycle editor's on the phase that holds it, its fold open
    *(page.Field(PB, _keys("marks", m), "flow:request") for m in MARKS),
    page.Field(PB, ("checks",), "flow:request", part="phase"), page.Field(PB, ("checks", ROW, "why"), "flow:request", part="phase"),
    page.Field(PB, ("default",), "flow:request"),
    *(page.Field(PB, ("playbooks", ROW, k), "flow:request") for k in ("when", "standing", "done")),
    *(page.Field(PB, _keys(PHASE, k), "flow:request", part="phase") for k in ("produces", "appetite", "exit", ("who", ROW), "optional")),
    page.Field(PB, ("mix", "intent", ROW), "flow:request"),
    *(page.Field(PB, ("zoom", *k), "flow:request") for k in (("sensitive_d",), ("rework", "window"), ("rework", NAMED))),
    *(page.Field(LC, _keys(b, "states", ROW, k), "flow:request", part="phase") for b in BLOCKS for k in STATE),
    *(page.Field(LC, _keys(b, k), "flow:request", part="phase") for b in BLOCKS for k in OWN_KEYS[b]),
    *(page.Field(LC, _keys(b, "events", e), "flow:request", part="phase") for b in EVENTS for e in EVENTS[b]),
    *(page.Field(SEL, k, "flow:request", part="phase") for k in SEL_KEYS),
)
TABLE = "a table of when / then / why rows, which the page edits as one draft once the rule tables do (STK-4067)"
FILES_ONLY = {
    (PB, "kinds"): "Mandately's own four kinds of work: a pack names all four or none, and never adds or removes one",
    (PB, "playbooks.[].phases.[].name"): "a phase's name, which the ledger's items name: a new name is a new phase",
    (PB, "playbooks.[].phases.[].exit_check"): TABLE, (PB, "playbooks.[].phases.[].again"): TABLE,
    (PB, "projects.stages.[].name"): "a stage's name, which each project's `## Outcomes` block names",
    **{(LC, f"{b}.states.[].limits"): "a state's time limits, each a row of its own" for b in BLOCKS},
    **{(LC, f"{b}.merged"): "a state, or the states a merge moves work from and to" for b in ("request", "build")},
    (LC, "run.wakes"): "who a run's end wakes: a table of rows, each with its own, read on Flows > Loops",
    (LC, "step.refuse"): "the commands the step tool refuses to file, each a pattern and why, which no screen holds yet",
    (LC, "holders"): TABLE, (LC, "adoption"): TABLE,
}

SCREEN = page.Screen("flows", paths={"flow:request": "/flows/issues", "flow:request:advanced": "/flows/issues/advanced"},
                     views=("flow:request", "flow:request-today"), get={"/api/flows": api_flows},
                     kept=(page.Kept(kept, "/api/flows", control=True),), fields=FIELDS, files_only=FILES_ONLY)
