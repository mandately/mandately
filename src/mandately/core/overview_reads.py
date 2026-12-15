# SPDX-License-Identifier: BUSL-1.1
"""What Overview decides (STK-5114, the design canvas the owner looked at on 2026-12-06), which cli/overview.py draws:

- `subjects`: what a finding of core.health is about, each issue it names by its key (`issue:WX-3`), each check on main
  by its repository and name (`check:api/ci`), each seat (`seat:build`), and any other unit as it is; none for a
  finding about the system itself (the watch, a slow pass).
- `joined`: What is off, one card per subject: the rows most urgent first (`BROKE`, then the rest, each in core.health
  KINDS order), and a row's units whose subject an earlier card names join that card's detail, never a card of its own
  (STK-4677 showed twice on 6 December, the flaky check on main 4 times, the build seat twice). Its other units stay a
  card of their own, so a card or a join keeps at least one unit (`keep`, the units' places; `narrow` cuts a finding
  to them). A row whose units are not its subjects one for one (`each`) cannot be cut: with any subject an earlier card
  names, it joins that card whole, and its other subjects are that card's from then on. A row about no subject, or
  about none an earlier card names, is a card of its own.
- `headline`: the status card's one sentence, its line and whether it opens the Inbox, first that holds: a ship
  failed, a hold stands, the first run, the watch week, something off, nothing off (with the Inbox empty or not).
- `change`: a number against last week's, signed, for its tile; None where either is not measured.

And, since STK-5394 (from cli/overview.py, which draws them): the header's state and banners (`header`); what waits for
`go` and `hold` (`go_asks`, `held_issues`); the one action that clears each kind of finding (`ACTIONS`, `action`, and a
finding page's `finding_action`); the open work (`open_work`) and where it sits by state (`path`); what happens next to
a kind and its normal time (`history`); the system-health line (`system`, `finding`); the day's minutes idle by agent
(`idle_day`, Reports' too); and whether ships are measured (`ships_measured`).
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta
from typing import Collection

from mandately.core import asks, engine, health, lines, metrics, reactions, repeats, setup_check, stack_reads
from mandately.core.ledger import Ledger
from mandately.core.policy import PolicySet, catches
from mandately.core.stands import rule

ISSUE = re.compile(r"^[A-Za-z][A-Za-z0-9]*-\d+$")
MAIN = "main"                   # the finding of main's checks: its units are the check's runs, its subject the check
WEEK = 7                        # the watch week's days, as the header counts them
LOOP = "area:loops:schedule:"   # a schedule job's own page on Flows > Loops (cli/loops.py `job`: `schedule:<job>`)
HEALTH = "core/health.py"
METRICS = "core/metrics.py"
BOARD_PIECE = "multica"        # the setup check's board piece (cli/ready.py): `unread` says the board did not answer

# What broke, drawn red: a run, a job or a check that failed, a budget past its cap, the watch or the runner's check
# not answering. Late work and a seat at its limit are amber, as everything else is (the canvas's OffCard board).
BROKE = ("failed_runs", "failed_jobs", "untriaged", "over_cap", "watch", "failing_passes", "unconnected", "slow_pass",
         "broken_chain", "isolation", "main", "steward_canary")

CLEARS = "Clears when a pass of the watch no longer finds it."
OFF_ONE, OFF_MANY = "1 thing is off", "{n:,} things are off"
CLEAR_ALL, CLEAR_OFF = "Nothing needs you", "Nothing is off"


def _n(count: int, one: str, many: str) -> str:
    return f"{count:,} {one if count == 1 else many}"


def _issue(unit: str) -> str | None:
    """The issue a unit names, by its key: `board:WX-3`, `board:WX-3/abc`, `request:org/api#WX-3`, `ask:WX-3`, `WX-3`;
    None for any other unit."""
    ref = unit.split(":", 1)[1] if ":" in unit else unit
    ref = ref.rsplit("#", 1)[-1].split("/", 1)[0] if "#" in ref else ref.split("/", 1)[0]
    return ref.upper() if ISSUE.match(ref) else None


def _subject(u: str, beside: str | None) -> str:
    key = _issue(u) or (_issue(str(beside)) if beside else None)
    return f"issue:{key}" if key else u if ":" in u else f"unit:{u}"


def subjects(kind: str, units: list[str], data: dict) -> list[str]:
    """What a finding is about, each once, in its order (the module's docstring): `issue:<key>`, `check:<repo>/<check>`
    for main's checks, `seat:<name>`, else the unit as it is. A unit that names no issue takes the issue its finding's
    `issues` gives it in the same place (an agent's run that failed, by its run's id)."""
    if kind == MAIN:
        named = [f"check:{c.get('repo')}/{c.get('check')}" for c in [*data.get("red", ()), *data.get("flaky", ())]]
        return list(dict.fromkeys(named))
    beside = list(data.get("issues") or ())
    if not units:
        return list(dict.fromkeys(f"issue:{k}" for k in (_issue(str(i)) for i in beside if i) if k))
    return list(dict.fromkeys(_subject(str(u), beside[i] if i < len(beside) else None) for i, u in enumerate(units)))


def each(kind: str, count: int, units: list[str], data: dict) -> list[str] | None:
    """The subject of each unit, in the units' order, where a finding's units are its subjects one for one and it
    counts them (`joined` may cut it); None where they are not (main's checks name their runs, a finding with no units
    or counting something else)."""
    if kind == MAIN or not units or count != len(units):
        return None
    beside = list(data.get("issues") or ())
    return [_subject(str(u), beside[i] if i < len(beside) else None) for i, u in enumerate(units)]


def narrow(count: int, units: list[str], data: dict, keep: list[int] | None) -> tuple[int, list[str], dict]:
    """A finding cut to the units at `keep` (`joined`): its count, its units and each list of its data that holds one
    entry a unit (core.health's findings list them in the units' order); the finding as it is for None."""
    if keep is None:
        return count, units, data
    n = len(units)
    return len(keep), [units[i] for i in keep], {
        k: [v[i] for i in keep] if isinstance(v, list) and len(v) == n else v for k, v in data.items()}


def urgent(kind: str) -> bool:
    """Whether a finding of `kind` is something that broke: red, and first on What is off."""
    return kind in BROKE


def joined(rows: list[dict]) -> list[dict]:
    """What is off, one card per subject (the module's docstring): each row a dict with its `kind`, `subjects` and
    `each` (None where it cannot be cut), the rows in core.health KINDS order. Returns the cards, most urgent first,
    each the row with `keep` (the places of the units it keeps, None for all), its `subjects` those units', and
    `joined`, the rows (each with its own `keep`) that joined it, in their order."""
    order = sorted(rows, key=lambda r: not urgent(r["kind"]))          # sorted is stable: KINDS order within each
    cards: list[dict] = []
    on: dict[str, dict] = {}                                             # each subject, the card that names it
    for row in order:
        subs, per = list(row.get("subjects") or ()), row.get("each")
        hit = [on[s] for s in subs if s in on]
        if not hit:
            card = {**row, "keep": None, "joined": []}
            cards.append(card)
            on.update((s, card) for s in subs)
            continue
        if per is None:                                                  # it cannot be cut: the first card it names
            hit[0]["joined"].append({**row, "keep": None})
            on.update((s, hit[0]) for s in subs if s not in on)
            continue
        into: dict[int, list[int]] = {}                                  # each card it joins, by its place: the units
        rest: list[int] = []
        for i, s in enumerate(per):
            if s in on:
                into.setdefault(cards.index(on[s]), []).append(i)
            else:
                rest.append(i)
        for at, keep in sorted(into.items()):
            cards[at]["joined"].append({**row, "keep": None if len(keep) == len(per) else keep})
        if rest:
            card = {**row, "keep": rest, "subjects": list(dict.fromkeys(per[i] for i in rest)), "joined": []}
            cards.append(card)
            on.update((s, card) for s in card["subjects"])
    return cards


def change(this: float | None, last: float | None) -> float | None:
    """This week's number less last week's; None where either is not measured."""
    return None if this is None or last is None else this - last


def headline(d: dict, inbox: int | None) -> dict:
    """The status card (the canvas's Main and Clear boards), from Overview's read as served (`watch` the header's,
    `setup` the setup check's, `off` its cards) and the Inbox's count for this person (core.needs_you `count`, None
    before a pass kept it), first that holds: a ship failed, a hold stands, the first run (the watch has not read the
    board yet, or the header's `first`), the watch week, something off, nothing off. `n` is how many cards What is off
    draws, the setup check's line among them; `inbox` opens the Inbox with its count, and is left out when nothing is
    off and the Inbox is empty."""
    w, off_, base = d.get("watch") or {}, d["off"], d.get("baseline") or {}
    on = off_.get("on_time", 0)
    on_time = _n(on, "open issue", "open issues")
    button = {"inbox": inbox}
    if d.get("failed"):
        f = d["failed"][0]
        return {"key": "failed", "tone": "bad", "title": "A ship failed",
                "sub": f"{f['head']} Nothing changes until you choose."}
    if w.get("state") == "hold":
        hold = w.get("hold") or {}
        return {"key": "hold", "tone": "warn", "title": "Hold: agents get no new work", "at": hold.get("at"),
                "by": hold.get("by"), "sub": "Work already started goes on."}
    if not w.get("at"):
        return {"key": "first", "tone": "", "title": "Your first week has started",
                "sub": ("The baseline is measuring. " if not base.get("recorded") else "") +
                       "The watch reads your board on its first pass, and nothing is asked before it."}
    if w.get("first"):
        return {"key": "first", "tone": "", "title": "Your first week has started",
                "sub": "The baseline is measuring. Nothing is asked this week."}
    if w.get("state") == "watch":
        return {"key": "watch", "tone": "", "title": f"Watching: day {w.get('day') or 1} of {w.get('week') or WEEK}",
                "sub": "Mandately records what your rules would decide and changes nothing."}
    setup = d.get("setup") or {}
    n = len(off_["rows"]) + (1 if setup.get("missing") or setup.get("unread") else 0)   # as What is off draws it
    moving = f"{on_time} {'is' if on == 1 else 'are'}"
    # with no open issue on time, no "0 open issues" sentence (the owner's look of 2026-12-07)
    if n:
        return {"key": "off", "tone": "warn", "n": n, "title": OFF_ONE if n == 1 else OFF_MANY.format(n=n),
                "sub": f"Everything else is moving: {moving} on time." if on else "", **button}
    if inbox == 0:
        return {"key": "clear", "tone": "ok", "n": 0, "title": CLEAR_ALL,
                "sub": "Nothing is off, and nothing waits in your Inbox." + (f" {moving} moving on time." if on else "")}
    return {"key": "calm", "tone": "ok", "n": 0, "title": CLEAR_OFF,
            "sub": f"{moving[:1].upper()}{moving[1:]} moving on time." if on else "", **button}


def ago(then: datetime | None, now: datetime) -> str:
    """How long ago, as the bar says it: "just now", "4 minutes ago"."""
    if then is None:
        return "never"
    if (now - then).total_seconds() < 60:
        return "just now"
    return f"{lines._ago(then, now)} ago"




BOARD_PIECE = "multica"        # the setup check's board piece (cli/ready.py): `unread` says the board did not answer


def header(ledger: Ledger, lv, conns: dict, now: datetime, *, gate, last_pass: dict, after: timedelta | None = None,
           control_issue: str | None = None, names: dict[str, str] | None = None,
           readings: list[dict] | None = None, measured: bool = True) -> dict:
    """The header's state and its banners (the shell's header, UI29; the canvas's AppShell), their one source: /api/watch
    and Overview's `watch` both give it (`bar`). One state, first that holds: `hold` (the control issue's
    `hold` stands: who said it and when, and Release beside it), `watch` (its `watch` lever stands: the day of the watch
    week, or Watch only once it was said after a `rules on`, `Levers.back`; its first run, `first`, while the history
    pass, the baseline, is not `measured` yet: the canvas's "the first pass is reading your history", with the setup
    check's first missing piece, `missing`, which every screen's first run note puts on top: shell.js `firstNote`), else `on` (the watch's last read of the board, late past schedule.yml's
    `limits.watch`). The banners, each naming what it reads: `watch` when the last read is late, `board` when the
    newest setup check found the board did not answer after the watch's last pass, and when the rules are on and the
    watch's own write gate holds every write (core.writing `outside`): `adopt` while they wait for the
    owner's `adopt`, else `writes`, connections.yml keeping the board's writes off (STK-3765: the header said Rules on
    with nothing more through the `adopt` wait). The team and repositories are connections.yml's `board.workspace`
    and `git.repos`; `pass` the watch's last pass, as its record keeps it (`last_pass`, said by cli/overview.py). `lv`
    are the control issue's levers (core.control `levers`) and `gate` the watch's own write gate as the screen reads it
    from connections.yml (core.writing `outside`). Times are ISO: the page says them in the viewer's clock."""
    last = stack_reads.watch_passed(ledger)
    late = health.silent_watch(ledger, now, *([after] if after is not None else [])) is not None
    board, git = conns.get("board") or {}, conns.get("git") or {}
    read = f"the watch read the board {ago(last, now)}" if last else "the watch has not read the board yet"
    out: dict = {"team": board.get("workspace"), "repos": [str(r) for r in git.get("repos") or ()],
                 "control": control_issue, "late": late, "at": last.isoformat() if last else None, "hold": None,
                 "day": None, "first": False, "missing": None, "banners": [],
                 "pass": last_pass}
    if lv.held is not None:
        who = (names or {}).get(lv.held.actor) or lv.held.actor
        out.update(state="hold", badge="Hold · new work waits", hold={"by": who, "at": lv.held.at.isoformat()})
    elif lv.watching is not None:
        day = (now - lv.watching.at).days + 1
        out.update(state="watch", day=day, week=WEEK, first=not measured,
                   sub="recording, changing nothing" if measured else "the first pass is reading your history",
                   badge="Watch only" if lv.back else f"Watch week · day {day} of {WEEK}" if day <= WEEK else
                   f"Watch week · day {day}")
        if not measured:
            setup = setup_check.setup(readings or [])
            if setup["first"]:
                out["missing"] = {k: setup["first"][k] for k in ("key", "fix", "command")} | {
                    "says": setup["says"], "rule": f"{setup_check.READY} `check`, by the setup check (`mand ready`)"}
    else:
        out.update(state="on", badge="Rules on",
                   sub=f"the watch last read the board {ago(last, now)}" if late and last else read)
    if late:
        out["banners"].append({"key": "watch", "ago": ago(last, now) if last else None,
                               "rule": "schedule.yml `limits.watch`"})
    unread = next((dict(p, at=r["at"]) for r in readings or () for p in r.get("pieces") or ()
                   if p.get("key") == BOARD_PIECE), None)                   # the newest reading of the board
    if unread and unread.get("state") == "unread" and (last is None or datetime.fromisoformat(unread["at"]) > last):
        out["banners"].append({"key": "board", "at": unread["at"], "read": out["at"],
                               "rule": "connections.yml `board`, by the setup check (`mand ready`)"})
    if lv.watching is None and gate.holds is not None:
        out["banners"].append({"key": "adopt", "why": gate.holds, "rule": "connections.yml `board.adopt`"}
                              if gate.adopting else {"key": "writes", "rule": "connections.yml `board.writes`"})
    return out


def held_issues(policy: PolicySet, ledger: Ledger, skip: str | None) -> list[str]:
    """The open requests a `hold` stands on (core.engine `held`), but `skip`, the control issue's row: what `hold`
    counts on Overview."""
    return [r.id for r in ledger.rows(kind="request", open_only=True) if r.closed is None and r.id != skip
            and not policy.is_ask(r.data) and engine.held([r.id], ledger, policy) is not None]


def go_asks(ledger: Ledger, person: str) -> list[str]:
    """The open asks for a `go` (or the owner's word) that name `person`: what `go` counts on Overview."""
    return [r.id for r in ledger.rows(kind="ask", open_only=True) if r.closed is None
            and (r.data.get("needs") in ("go", "owner")) and person in asks.whom(r.data)]


# The one action that clears each kind of finding (core.health KINDS, every one; guard 5.6 reads this table):
# (how, where, the action's words). `issue` opens the first issue it names on the board ("Open WX-3"), `view` a screen
# of the app (a view of the menu, a loop's own page `area:loops:<loop>`, or a view with the setting it opens at,
# `?setting=`), `job` a job's own page on Flows > Loops (the job `where` names, else the first the finding names),
# `here` a section of this page, `word` a word on the control issue, `out` one of the stack's links. Each lands on the
# screen of the app that holds the finding's row (STK-4493): a link out only where no screen holds it.
ACTIONS = {
    "late": ("issue", "", "Open"), "failed_runs": ("issue", "", "Open"), "failed_jobs": ("job", "", "Loops"),
    "said": ("job", "", "Loops"), "unstarted": ("issue", "", "Open"), "loops": ("issue", "", "Open"),
    "word_runs": ("view", "area:agents", "Agents"), "refused": ("issue", "", "Open"),
    "repeated_asks": ("view", "area:inbox", "Inbox"), "unposted_asks": ("view", "area:inbox", "Inbox"),
    "strays": ("view", "area:inbox", "Inbox"), "held_admissions": ("view", "flow:request", "Issues"),
    "slots": ("view", "flow:request", "Issues"), "idle_with_work": ("view", "area:agents", "Agents"),
    "finished_open": ("issue", "", "Open"),
    "cracks": ("issue", "", "Open"), "dated_after": ("issue", "", "Open"),
    **dict.fromkeys(("own_item_waits", "stale_waits", "dated_waits", "stuck", "unreleased_work", "twins",
                     "standing_closed", "blocked_unasked", "machine_held", "stale_steps", "failed_steps",
                     "idle_wakes", "unfound_passes", "untaken_words", "unpushed_lands", "unclear"), ("issue", "", "Open")),
    "agents_differ": ("view", "area:agents", "Agents"),
    "freed_waits": ("view", "flow:request", "Issues"), "asked_again": ("view", "area:inbox", "Inbox"),
    "ask_issues": ("view", "area:inbox", "Inbox"), "stale_asks": ("view", "area:inbox", "Inbox"),
    "stuck_projects": ("view", "area:projects", "Projects"), "ended_rules": ("view", "area:files", "Files"),
    "untriaged": ("view", "area:incidents", "Incidents"), "alerts": ("view", "area:incidents", "Incidents"),
    "alone_unshipped": ("view", "area:ships", "Ships"), "after_failed": ("issue", "", "Open"),
    "unverdicted": ("view", "area:ships", "Ships"), "stack": ("view", "area:loops", "Loops"),
    "runner": ("view", "area:runner", "Runner"), "box_setup": ("view", "area:pull-requests", "Pull requests"),
    "orphan_boxes": ("view", "area:runner", "Runner"), "ci_unstarted": ("view", "area:pull-requests", "Pull requests"),
    "held_merges": ("view", "area:pull-requests", "Pull requests"), "orphan_pulls": ("job", "", "Loops"),
    "dirty_checkout": ("job", "", "Loops"),
    "over_cap": ("view", "area:spend", "Spend"), "unpushed_notices": ("view", "area:integrations", "Integrations"),
    "proposals": ("view", "area:inbox", "Inbox"), "watch": ("job", "watch", "Loops"),
    "failing_passes": ("job", "watch", "Loops"), "unconnected": ("view", "area:integrations", "Integrations"),
    "slow_pass": ("job", "watch", "Loops"), "broken_chain": ("job", "watch", "Loops"), "push_missed": ("view", "area:integrations", "Integrations"),
    "isolation": ("view", "area:runner", "Runner"),
    "boxes": ("view", "area:runner", "Runner"), "main": ("view", "area:pull-requests", "Pull requests"),
    "steward_canary": ("view", "area:flows-pull-requests?setting=sensitive.yml steward.canary.issue", "Steward"),
    "seats": ("view", "area:runner", "Runner"), "control_hold": ("word", "release", "Release"),
    "control_capacity": ("here", "controls", "Controls"), "control_watch": ("here", "controls", "Controls"),
    "control_autogo": ("here", "controls", "Controls"), "control_autoship": ("here", "controls", "Controls"),
    "control_values": ("here", "controls", "Controls"), "control_shift": ("here", "controls", "Controls"),
}


def issue_of(f: health.Finding) -> str | None:
    """The issue a finding's `issue` action opens: the first `board:` unit's key, else the first of its `issues`."""
    for u in f.units:
        if u.startswith("board:"):
            return u.split(":", 1)[1].split("/", 1)[0]
    issues = [i for i in (f.data.get("issues") or []) if i]
    return issues[0] if issues else None


def job_of(f: health.Finding, listed: Collection[str]) -> str | None:
    """The schedule job a finding names first that Flows > Loops lists (`listed`): a job that failed or missed its
    time, the job that said something, or the check that found it (core.said `found`). A job only past runs or a `mand
    notice --job` name, which the schedule lacks, has no page there."""
    named = f.units if f.kind == "failed_jobs" else [s.get("job") for s in f.data.get("said") or f.data.get("found") or ()]
    return next((j for j in named if j and j in listed), None)


def action(f: health.Finding, listed: Collection[str]) -> tuple[str, str, str]:
    """The one action that clears `f` (`ACTIONS`), as What is off draws it: (how, where, its words). An `issue` action
    opens the issue it names (`issue_of`), else the board; a `job` action opens its job's page on Flows > Loops only
    where Loops lists the job (`listed`), its own (`where`) or the first the finding names (`job_of`), else Loops
    itself; a kind with no row links out to Grafana."""
    how, where, label = ACTIONS.get(f.kind, ("out", "grafana", "Grafana"))
    if how == "issue":
        where = issue_of(f) or ""
        how, where, label = ("issue", where, f"Open {where}") if where else ("out", "board", "Board")
    elif how == "job":
        job = (where if where in listed else None) if where else job_of(f, listed)
        how, where = "view", f"{LOOP}{job}" if job else "area:loops"
    return how, where, label


def finding_action(kind: str, subject: str) -> tuple[str, str | None, str, str | None]:
    """The one action a finding row's page gives its kind (`ACTIONS`), and the issue its subject names: (how, where,
    its words, the issue). An `issue` action opens the `board:` subject's issue, else the board; a `job` action opens
    Loops, as the row names no job of its own."""
    how, where, label = ACTIONS.get(kind, ("out", "grafana", "Grafana"))
    issue = subject.removeprefix("board:").split("/", 1)[0] if subject.startswith("board:") else None
    if how == "issue":
        how, where, label = ("issue", issue, f"Open {issue}") if issue else ("out", "board", "Board")
    elif how == "job":
        how, where = "view", "area:loops"
    return how, where, label, issue


def open_work(policy: PolicySet, ledger: Ledger) -> list:
    """The open requests that are not asks: what Overview counts as open work, on time or late."""
    return [r for r in ledger.rows(kind="request", open_only=True) if r.closed is None and not policy.is_ask(r.data)]


def history(policy: PolicySet, ledger: Ledger, kind: str, kept: dict, now: datetime | None = None) -> dict:
    """What What is off says of a kind beside its line (STK-5011): its normal time from its own history, as the
    watch's last pass kept it (core.repeats `normal_times`), with how many of its times cleared on their own; what
    happens next, its heals.yml row's `does`, or who hears of it another way; and its repeat request while one is
    open (core.repeats). A kind with several causes shows the cause seen most. The row is the one that acts on the
    kind's open finding row (core.reactions `acting`), else the first that names the kind."""
    conf = policy.repeats or {}
    days, least = conf.get("days") or 14, int((conf.get("normal") or {}).get("spells") or 5)   # the window and the
    #                                          spells core.repeats `run` works the normal times out over, not a row's
    causes = list((kept.get(kind) or {}).values())
    spells, own = sum(c["spells"] for c in causes), sum(c["own"] for c in causes)
    most = max(causes, key=lambda c: c["spells"], default={})
    window = f"in the last {days} days"
    if not spells:
        normal = f"No normal time yet: not found before {window}."
    elif most.get("min") is None:
        normal = (f"No normal time yet: {own:,} of {_n(spells, 'time', 'times')} {window} cleared on their own, and a "
                  f"normal time needs {least}.")
    else:
        normal = (f"Normal time {repeats.span(most['min'])}: {own:,} of {_n(spells, 'time', 'times')} {window} cleared "
                  "on their own.")
    row = reactions.acting(live, policy, ledger, now) if now is not None and (live := next(
        (r for r in ledger.rows(kind="finding", open_only=True) if r.closed is None and r.data.get("kind") == kind),
        None)) is not None else next((r for r in sorted(policy.heals, key=catches) if kind in r.kinds), None)
    then = "Ops has it, through the incidents connection." if kind in health.OPS else \
        "A word a person said: it stands until they lift it." if kind in health.LEVERS else \
        "A notice of its own tells a person." if kind in health.TOLD else \
        row.does if row is not None and row.does else "No rule acts on it. It stays here until it clears."
    issue = next((str(r.data.get("issue")) for r in ledger.rows(kind=repeats.KIND, open_only=True)
                  if r.closed is None and r.state == repeats.OPEN and r.data.get("issue") and
                  r.id.removeprefix(f"{repeats.KIND}:").split("/")[0].split(":")[0] == kind), None)
    return {"normal": normal, "next": f"Next: {then}", "repeat": issue,
            "next_rule": rule("heals.yml", row.key) if row is not None and kind not in (*health.OPS, *health.LEVERS,
                                                                                         *health.TOLD) else None}


def path(policy: PolicySet, ledger: Ledger, control_issue: str | None, late: list[str] = (),
         kind: str = "request", times: tuple[dict, dict] | None = None) -> list[dict]:
    """Where open work sits: the open rows of `kind` (request, or build) in each state lifecycle.yml names for it, in
    its order, each with how many of them are `late` (core.health) and its rule; with `times` (this week's and last
    week's core.metrics `flow`, as Reports reads it), the median hours a request spent in each state each week
    (`median_h`, `median_last_h`, None where no spell ended in the week)."""
    skip, late = f"board:{control_issue}" if control_issue else None, set(late)
    states = policy.build_states if kind == "build" and policy.build_states else policy.states
    counts: dict[str, int] = {}
    lates: dict[str, int] = {}
    for r in ledger.rows(kind=kind, open_only=True):
        if r.closed is None and r.id != skip and not policy.is_ask(r.data):
            counts[r.state] = counts.get(r.state, 0) + 1
            if r.id in late:
                lates[r.state] = lates.get(r.state, 0) + 1
    block = "build" if kind == "build" and policy.build_states else "request"
    week, before = ((t or {}).get("time_in_state_median_h") or {} for t in times or ({}, {}))
    steps = [{"state": s, "n": counts.pop(s, 0), "late": lates.pop(s, 0),
              "rule": rule("lifecycle.yml", f"{block}.states.{s}"),
              **({"median_h": week.get(s), "median_last_h": before.get(s)} if times else {})}
             for s, conf in states.items() if not conf.get("terminal")]
    if counts:
        steps.append({"state": "elsewhere", "n": sum(counts.values()), "late": sum(lates.values()),
                      "rule": rule("lifecycle.yml", f"{block}.states")})
    return steps


HEALTH_DAYS = 7                # heals, escalations and repeats: the last week
LISTED = 30                    # the open findings the line lists, longest open first by kind; the rest are counted


def finding(row) -> dict:
    """One finding row as the line and its page name it: its address (`key`, the row's id less core.health FINDING),
    kind, subject, state, since when, attempts and spell."""
    return {"key": row.id.removeprefix(health.FINDING), "kind": row.data.get("kind"), "subject": row.data.get("subject")
            or "", "state": row.state, "since": row.data.get("since") or row.opened.isoformat(),
            "attempts": int(row.data.get("attempts") or 0), "spell": int(row.data.get("spell") or 1)}


def system(ledger: Ledger, now: datetime) -> dict:
    """The system-health line (STK-4545): the open finding rows (core.health `standing`) by state, each with its page;
    over the last HEALTH_DAYS days, the heals tried (core.heals HEALING), how many spells a heal acted in cleared, the
    median minutes from such a spell's first sight to its clearing (time to heal), the escalations (core.heals
    ESCALATED) and the repeats filed (core.repeats FILED), with the repeats whose request is open now. Read when the page
    asks, never in the pass: the open rows through their index, the week's transitions, and each cleared row's own."""
    from mandately.core import heals, repeats
    open_ = health.standing(ledger)
    week = [t for t in ledger.transitions(since=now - timedelta(days=HEALTH_DAYS)) if t.rule.startswith(metrics.FINDINGS)]
    healed = []
    for t in week:
        if t.rule != health.CLEARED:
            continue
        spell = [s for s in ledger.transitions(t.row_id) if s.at <= t.at]
        seen = max((s.at for s in spell if s.rule == health.SEEN), default=None)
        if seen is not None and any(s.rule == heals.HEALING and s.at >= seen and not s.data.get(heals.NOTHING)
                                    for s in spell):            # a heal that changed nothing held nothing (STK-5745)
            healed.append((t.at - seen).total_seconds() / 60)
    return {"states": {s: sum(1 for r in open_ if r.state == s) for s in health.STATES if s != health.RESOLVED},
            "open": [finding(r) for r in open_[:LISTED]], "more": max(0, len(open_) - LISTED),
            "heals": sum(1 for t in week if t.rule == heals.HEALING), "held": len(healed),
            "time_to_heal": metrics._median_h(healed), "days": HEALTH_DAYS,
            "escalations": sum(1 for t in week if t.rule == heals.ESCALATED),
            "repeats": sum(1 for t in week if t.rule == repeats.FILED),
            "repeats_open": sum(1 for r in ledger.rows(kind=repeats.KIND, open_only=True) if r.state == repeats.OPEN),
            "rules": {"states": rule(HEALTH, "keep"), "heals": rule("core/heals.py", "verify"),
                      "escalations": rule("core/heals.py", "escalate"), "repeats": rule("lifecycle.yml", "repeats")}}


def idle_day(ledger: Ledger, day: str) -> list[dict]:
    """The day's minutes idle with work waiting, and held by each reason a person set or a limit (core.idle `minutes`,
    the measure its `record` keeps on each pass), by agent: its role, the minutes idle and each reason's minutes, the
    reason in words (core.idle SAID)."""
    from mandately.core import idle
    return [{"agent": agent, "role": a["role"], "idle": round(a["idle"]),
             "held": [{"reason": r, "says": idle.SAID[r], "min": round(m)} for r, m in sorted(a["held"].items())
                      if round(m)]}
            for agent, a in sorted(idle.minutes(ledger, day).items(), key=lambda kv: kv[1]["role"])]


def ships_measured(ledger: Ledger) -> bool:
    """Whether ships are measured: the ledger holds a deploy (core.metrics `measure`'s `deploys` is None until then)."""
    return bool(metrics._deploys(ledger, metrics._by_row(ledger)))       # by_row is memoized on a snapshot
