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
"""
from __future__ import annotations

import re

ISSUE = re.compile(r"^[A-Za-z][A-Za-z0-9]*-\d+$")
MAIN = "main"                   # the finding of main's checks: its units are the check's runs, its subject the check
WEEK = 7                        # the watch week's days, as the header counts them

# What broke, drawn red: a run, a job or a check that failed, a budget past its cap, the watch or the runner's check
# not answering. Late work and a seat at its limit are amber, as everything else is (the canvas's OffCard board).
BROKE = ("failed_runs", "failed_jobs", "untriaged", "over_cap", "watch", "failing_passes", "unconnected", "slow_pass",
         "isolation", "main", "steward_canary")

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
