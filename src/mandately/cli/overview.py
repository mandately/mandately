# SPDX-License-Identifier: BUSL-1.1
"""Overview on the stack's page (STK-3072, board 23; STK-3713, the canvas's AppOverview; decisions UI2, UI5 and UI12 in
the operating company's docs/operating-company-runbook/11_ui_gaps.md): is everything all right, on one page. Since
STK-5114 (its design canvas, the owner's look of 2026-12-06) the page answers it in one status card, the three numbers
under it, then tabs of cards (What is off, Where work sits, Controls, Said, 2 weeks, Adoption) and a column beside them
(your words, healing, agents today, where the detail lives).

`data(...)` reads it from the ledger the watch writes and the rules the page serves, through the core's own reads, and
counts nothing another way (core.metrics: callers format, never recount):

- watch: the watch's last pass (its cursors, and what it read, recorded, refused and removed as its record keeps
  it: `last_pass`) and whether the rules are on, for the bar.
- words: release, go, ship and hold, each with what waits for it now: the releases this person's Inbox lists
  (core.needs_you `listed_releases`), the open asks for a `go` they may give, the requests the departure would ask a
  `ship` for (core.shipper `waiting`), the issues a `hold` stands on (core.engine `held`); `ship` also says why
  the departure asks for no `ship` yet while its release candidates have no pass (core.shipper `not_asking`).
- failed: each train that failed while its ask stands (core.shipper `failed`), with that ask's own replies.
- levers: the control issue's levers (core.control `levers`) as labelled controls: each one's value, who set it and
  when, its effect in one line, and the words it gives, as a person types them on the board; `summary` says them in
  one line for the folded Controls. A value that stands in for a file's (`split`, `autorelease`, `pot <budget>`,
  STK-4494) names that file and key too (`from`), and a word whose value is typed (`pause until`, `pot`) carries its
  box (`typed`: the pattern its value must match before the word is offered). A word goes through the
  page's word path (`/api/word`, core.words), so the page writes nothing here.
- inbox: how many items wait in this person's Inbox (core.needs_you `count`, None before a pass kept it), for the
  status card's button.
- numbers: the three headline numbers (core.metrics HEADLINE), a tile each: this week, last week, the change between
  them (core.overview_reads `change`) and the baseline (`baseline.json` in the state folder), as `mand report` reads them (core.metrics `recorded`, `rebase`); oversight hours with no person
  acting in a counted window are not measured, and say so (baseline.NO_ACT). Ships per week are Work > Ships'
  (cli/ships.py `deploys`); while the ledger holds no deploy the page asks how the team ships (git `deploys`).
- off: what needs a person (core.health `check`, over the last day), each as `mand health` says it, with the one
  action that clears it (core.overview_reads `ACTIONS`, one row a kind, `action`), on the screen of the app that holds
  its row; a finding that names several units says them as `items`, one each, its line without them. One card per
  subject (core.overview_reads `subjects`, `joined`): the units of a finding about an issue, a check or a seat a more
  urgent card names join that card's `joined`, the rest stay a card of their own, each drawn from the finding cut to its
  units (`narrow`); a card about one issue carries its key, title and state (`about`).
- system: the system-health line (STK-4545, `system`): the finding rows the watch keeps (core.health `keep`) open by
  state, each opening its page (cli/finding.py); the heals of the last week and how many held, the time to heal, the
  escalations and the repeats filed (core.heals, core.repeats). `idle`: today's minutes idle with work waiting, and
  held by each reason a person set, by agent (core.idle `minutes`, core.overview_reads `idle_day`).
- upkeep: Running without a person (STK-5768, its own read `/api/overview-upkeep`): outcome 8's five numbers over the
  last 7 days as core.metrics `upkeep` reads them, each against its target in lifecycle.yml `repeats.targets`, and the
  days in a row every target was met; Flows > Heals draws the same read by heals.yml row.
- asked: in the watch week, what the rules would have asked since it began and how much agreed (core.metrics
  `verdicts`).
- path: where open work sits, by request state (lifecycle.yml's order), each state with its late work and the median
  hours spent in it this week and last (core.metrics `flow`, Reports' read); `builds` the same for builds
  (lifecycle.yml `build.states`), when the ledger holds one.
- links: the board, Hatchet, Grafana and the ledger, with what each holds.

Every row names the rule that decides it, with its file (`rule`, UI31): a finding `health.<kind>`, a lever
`control.<lever>`, a number its definition in core.metrics, a word its right in people.yml, a state its row in
lifecycle.yml. The status card is core.overview_reads `headline`, from the read as served (the header's state, the
setup check and the Inbox's count included); `said_on` shows a word the person gave on a failed ship's card at once
(core.words `waiting`).

The words a control gives and the sentences around them are here, so a test reads the page's words from one place.

Its calls (cli/page.py): `/api/overview` is everything Overview shows for the signed-in person (`data`), with the
header's own read (`bar`, which `/api/watch` gives alone on every other screen) and the setup check. Overview's Adoption
(`/api/adoption`, STK-3397) is what `mand adopt --preview --json` prints (cli/adopt.py `data`, the one read of both):
where the team stands in adopting, and before the adoption the first writing pass, now and once adopted, run on the
watch's board and git connections under the lock its pass holds, every write kept, nothing sent or recorded. It only
reads: the owner's `adopt` stays a word on the control issue.

For a change here: Overview gives each kind of finding (core.health) the one action that clears it, in one table
(core/overview_reads.py `ACTIONS`): a new kind adds its row there, or guard 5.6 in tests/test_admin.py fails (STK-3713,
STK-3737). A person's own word shows on the stored screen through `said_on`. Its tabs are in the address (`?tab=`): with
none it opens on What is off while something is off, else on Where work sits; a tab shows a count only above 0. Its own
board scenarios in the headless check are `OVERVIEW_SEEN` (tests/screens/test_overview.py); Nothing needs you is the
`quiet` made week (tests/stack_page.py `made_weeks`). Its failed ship reads the page over made trains
(tests/stack_page.py `ships`).
"""
from __future__ import annotations

import dataclasses
import hashlib
import json
from datetime import datetime, timedelta
from http import HTTPStatus
from pathlib import Path
from typing import Collection

from mandately.cli.common import SETTLED, _fmt, _week, _window
from mandately.cli import local, page, watch_lines
from mandately.core import control, health, metrics, needs_you, passes, reads, repeats, shift, shipper, writing
from mandately.core import overview_reads, report_reads, ship_reads
from mandately.core.ledger import Ledger, Transition
from mandately.core.policy import PolicySet
from mandately.core.roles import Role, file_name
from mandately.core import lines as core_lines
from mandately.core import names as core_names
from mandately.core import schedule as core_schedule
from mandately.core import setup_check

HOURS = 24                     # what is off: runs, refusals and asks of the last day, as `mand health` reads them
HEALTH, METRICS = overview_reads.HEALTH, overview_reads.METRICS
# How a team ships, as the git connection's `deploys` names it (adapters/github.py), and the board's options.
SHIPS = (("deployments", "GitHub deployments to production"), ("releases", "GitHub releases"),
         ("workflow", "A workflow run named deploy"), ("none", "We ship from somewhere else"))
STEPS = 9                       # the most items at once a capacity control steps to


def _n(count: int, one: str, many: str) -> str:
    return f"{count:,} {one if count == 1 else many}"


def _day(at: datetime) -> str:
    return f"{at.day} {at:%B}"


def _by(t: Transition) -> str:
    """Who said a word and when: "by ann@wexby.test on 7 November"."""
    return f"by {t.actor} on {_day(t.at)}"


def header(ledger: Ledger, lv: control.Levers, conns: dict, now: datetime, *, after: timedelta | None = None,
           control_issue: str | None = None, names: dict[str, str] | None = None,
           readings: list[dict] | None = None, policy: PolicySet, measured: bool = True) -> dict:
    """The header's state and its banners (core.overview_reads `header`, which decides them), with the watch's own write
    gate read from connections.yml (core.writing `outside`) and its last pass as the bar says it (`last_pass`)."""
    gate = writing.outside(policy, local.board_writes(conns), lv, ledger, local.board_adopt(conns))
    return overview_reads.header(ledger, lv, conns, now, gate=gate, last_pass=last_pass(reads.readings(ledger)["pass"]),
                                 after=after, control_issue=control_issue, names=names, readings=readings,
                                 measured=measured)


def last_pass(kept: dict | None) -> dict:
    """The watch's last pass as the bar says it (STK-4493), from the record the pass keeps (core.reads `readings`,
    core.passes `pass:last`, STK-4492): what it read and recorded, the units of work the rules refused, and the
    credentials it removed before recording, by kind and field, never a value, in the words `mand watch` prints for
    them (cli/watch_lines.py `removed`). The bar says every count, none included; `mand watch` only those above none. `state`, first that holds: `none` no pass kept yet ("Not read yet"), `broke` the
    chain's check over what it recorded does not hold, `removed` it removed a credential, `read` the rest, and `timed`
    a record with its time alone (kept before the counts were, or on a ledger that is not a store). `at` is ISO."""
    rule_ = rule("core/passes.py", "pass:last")
    if not kept:
        return {"state": "none", "at": None, "says": "Not read yet.", "rule": rule_}
    if kept.get("read") is None:
        return {"state": "timed", "at": kept.get("at"), "says": None, "rule": rule_}
    read, recorded, refused = int(kept["read"]), int(kept.get("recorded") or 0), int(kept.get("refused") or 0)
    n = int(kept.get("redactions") or 0)
    says = (f"Read {_n(read, 'event', 'events')}, recorded {recorded:,} new, refused "
            f"{_n(refused, 'unit', 'units')} of work and removed {_n(n, 'credential', 'credentials')}")
    says += f" {watch_lines.removed(kept)}" if n else "."
    check = kept.get("chain") or {}
    broke = check.get("holds") is False
    if broke:
        says += f" The ledger's chain does not hold ({check.get('why')})."
    return {"state": "broke" if broke else "removed" if n else "read", "at": kept.get("at"), "says": says,
            "read": read, "recorded": recorded, "refused": refused, "removed": n, "rule": rule_}


def words(policy: PolicySet, ledger: Ledger, person: str, control_issue: str | None, now: datetime,
          forge=None) -> list[dict]:
    """The four words, each with what waits for it now: `release` the releases the Inbox lists (core.needs_you
    `listed_releases`), `ship` the requests the departure would ask a `ship` for (core.shipper `waiting` with the
    watch's git connection `forge`: only in the repositories it deploys)."""
    ready = needs_you.listed_releases(policy, ledger, person, now, control_issue)
    held = overview_reads.go_asks(ledger, person)
    main = shipper.waiting(policy, ledger, forge)
    holds = overview_reads.held_issues(policy, ledger, f"board:{control_issue}" if control_issue else None)
    why = shipper.not_asking(ledger)        # the departure waits for its release candidates' pass
    out = [{"word": "release", "means": "Start work that needs a person", "n": len(ready),
            "count": f"{len(ready)} ready" if ready else "Nothing ready", "says": "ready to start"},
           {"word": "go", "means": "Let a held change merge", "n": len(held),
            "count": f"{len(held)} held" if held else "Nothing held", "says": "held changes"},
           {"word": "ship", "means": "Put changes in front of users", "n": len(main),
            "count": f"{len(main)} on main" if main else "Nothing to ship", "says": "on main",
            **({"why": why} if why else {})},
           {"word": "hold", "means": "Stop something until your next word", "n": len(holds),
            "count": f"{len(holds)} on hold" if holds else "Nothing on hold", "says": "on hold"}]
    return [{**w, "rule": rule("people.yml", f"roles.{w['word']}")} for w in out]


# --- the controls ----------------------------------------------------------------------------------------------------
def _w(word: str, label: str, does: str, **extra) -> dict:
    return {"word": word, "label": label, "does": does, **extra}


rule = overview_reads.rule


LEVER = "core/control.py"


def _work(lv: control.Levers, tz) -> dict:
    words_, value = [], "On"
    effect = ("Hold stops new work: agents finish what they hold and take nothing new. Asks, the merge check and "
              "timeouts go on.")
    if lv.held:
        value = f"On hold, {_by(lv.held)}"
        effect = "Agents finish what they hold and take nothing new. Release lets them take new work again."
        words_.append(_w("release", "Release", "Agents get new items again."))
    else:
        words_.append(_w("hold", "Hold", "Agents get no new items until release there."))
    if lv.mode == "stop":
        value = f"Stopped, {_by(lv.stopped)}"
        effect = "Nothing starts, expedite work included, and runs not started yet are cancelled until resume."
        words_ = [w for w in words_ if w["word"] == "release"] + [
            _w("resume", "Resume", "Work starts again, and the runs a pause or a stop cancelled run again.")]
    elif lv.mode == "pause":
        until = f" until {control.clock(lv.until, tz)}" if lv.until else " until resume"
        value = f"Paused{until}, {_by(lv.stopped)}"
        effect = "Only expedite work starts. Runs not started yet were cancelled, and run again at resume."
        words_ = [w for w in words_ if w["word"] == "release"] + [
            _w("resume", "Resume", "Work starts again, and the runs a pause or a stop cancelled run again.")]
    else:
        words_.append(_w("pause", "Pause", "Only expedite work starts until resume. Other runs not started yet are "
                         "cancelled."))
        words_.append(_w("pause until", "Pause until", "Only expedite work starts until that time, or until resume. "
                         "Other runs not started yet are cancelled.",
                         typed=_typed("Pause until", "18:00", r"^\d{1,2}[:.]\d{2}$", "pause until {}",
                                      "Say the time of day, such as 18:00.")))
    return {"key": "work", "name": "Agents take new work", "value": value, "effect": effect, "words": words_}


def _typed(label: str, example: str, pattern: str, text: str, missing: str) -> dict:
    """A word whose value the person types (`pause until 18:00`, `pot agents 300/20`): its box's label and example,
    the pattern a value must match before the word is offered (a JavaScript and a Python regular expression alike),
    the word with `{}` for the value, and what the box says until the value matches."""
    return {"label": label, "example": example, "pattern": pattern, "text": text, "missing": missing}


def _capacity(role: Role, lv: control.Levers) -> dict:
    n, stood = lv.slots(role), lv.capacity.get(file_name(role.name))
    if stood:
        effect = f"{stood[1].reason} {stood[1].actor} changed it on {_day(stood[1].at)}."
        value = f"Set {_by(stood[1])}; its role file says {role.slots}"
    else:
        effect = f"{role.name} takes {_n(n, 'item', 'items')} at once, as its role file says."
        value = "As its role file says"
    back = [_w(f"capacity {role.name}", "Back to its role file",
               f"{role.name} takes {_n(role.slots, 'item', 'items')} at once again, as its role file says.")] \
        if stood else []
    return {"key": f"capacity:{file_name(role.name)}", "name": f"{role.name}: items at once", "value": value,
            "effect": effect, "role": role.name, "n": n, "file_n": role.slots, "most": max(STEPS, n), "words": back,
            "will": f"{role.name} will take {{items}} at once, now {n}. More at once finishes sooner and spends more "
                    "seat time.",
            "does": f"{role.name} takes {{items}} at once, in place of the {role.slots} its role file says."}


def _rules(lv: control.Levers, writes: bool) -> dict:
    effect = "The rules decide and asks reach people. Watch only records what they would decide and asks nobody."
    if lv.watching:
        words_ = [_w("rules on", "Rules on", "Mandately posts again where connections.yml turns writes on.")] \
            if writes else []
        return {"key": "rules", "name": "Rules", "value": f"Watch only, {_by(lv.watching)}", "effect": effect,
                "words": words_}
    if not writes:                          # as the header says it (`header`, its `writes` banner)
        return {"key": "rules", "name": "Rules", "value": "On, writes off for the board",
                "effect": "connections.yml keeps the board's writes off, so Mandately posts nothing. Writes on needs "
                          "`writes: true` there, by pull request.", "words": []}
    return {"key": "rules", "name": "Rules", "value": "On", "effect": effect,
            "words": [_w("watch", "Watch only", "Back to the watch week: Mandately records and posts nothing until "
                                                "rules on.")]}


def _shift(policy: PolicySet, ledger: Ledger, lv: control.Levers, issue: str) -> dict:
    rules = policy.shift or shift.Rules()
    st = shift.standing(issue, ledger, rules, lv)
    kinds = shift._kinds_phrase(rules.starts_first, capital=False)
    if st.standing:
        who = f", {_by(st.word)}" if st.word else ", raised by your rules"
        return {"key": "shift", "name": "Shift", "value": f"{shift._kinds_phrase(st.starts_first)} first{who}",
                "effect": "Admission takes these kinds of work first until the shift ends.",
                "words": [_w("shift end", "End the shift", "Admission goes back to its usual order.")]}
    return {"key": "shift", "name": "Shift", "value": "None",
            "effect": f"In a shift, {kinds} first, until it ends.",
            "words": [_w("shift", "Start a shift", f"Admission takes the kinds of work in shift.yml first, until shift "
                                                   f"end: {kinds} first.")]}


def _runs(ledger: Ledger, lv: control.Levers) -> dict:
    running = sum(1 for r in ledger.rows(kind="run", open_only=True) if r.closed is None)
    value = _n(running, "run going", "runs going") if running else "No runs going"
    if lv.mode == "stop":
        return {"key": "runs", "name": "Agent runs", "value": value,
                "effect": "Stopped: nothing starts until resume. Runs already going finish their turn.",
                "words": [_w("resume", "Resume", "Work starts again, and the runs a pause or a stop cancelled run "
                                                 "again.")]}
    return {"key": "runs", "name": "Agent runs", "value": value,
            "effect": "Stop starts nothing, expedite work included, and cancels the runs not started yet, until "
                      "resume. Runs already going finish their turn. For when something is going wrong.",
            "words": [_w("stop", "Stop runs", "Nothing starts, expedite work included, until resume. Runs not started "
                                              "yet are cancelled.")]}


def _auto(lv: control.Levers, lever: str, policy: PolicySet) -> dict:
    name, merge = ("Automatic go", "merge") if lever == "autogo" else ("Automatic ship", "ship")
    word = "go" if lever == "autogo" else "ship"
    stood = getattr(lv, lever)
    if stood:
        level, t = stood
        value = f"{_capital(_classes(policy.levels.get(level, ())))} as classes.yml says, {_by(t)}"
    else:
        value = "As classes.yml says"
    levels = [_w(f"{lever} {lv_}", lv_, f"{_capital(_classes(ks))} "
                 f"{merge if len(ks) > 1 else merge + 's'} as classes.yml says; every other class "
                 f"waits for a person's `{word}`.", level=lv_) for lv_, ks in policy.levels.items()]
    back = [_w(lever, "Back to classes.yml", f"classes.yml alone decides which classes {merge} again.")] \
        if stood else []
    return {"key": lever, "name": name, "value": value,
            "effect": f"Narrows which impact classes {merge} as classes.yml says. It never widens what the file lets "
                      "through.", "levels": levels, "words": back}


# core.control `_value` refuses `split` and `autorelease` where policy.selection is None: no selection.yml, or one of
# Mandately's own tables alone (the default pack's)
UNUSED = "{} changes nothing here: your selection.yml has no admission tables of your own."
SPLITS = tuple(f"{p}/{100 - p}" for p in range(100, -1, -10))     # the splits a control offers: product/harness


def _split(policy: PolicySet, lv: control.Levers) -> dict:
    """`split <product>/<harness>` (core.control `_value`): the share of selection.yml's `wip` slots harness work may
    hold while product work waits, in place of selection.yml's `params.split` until `split` alone."""
    params, stood = (policy.selection or {}).get("params") or {}, lv.split
    file, wip = params.get("split"), params.get("wip")
    said = f"selection.yml says {file}" if file is not None else "selection.yml sets none"
    value = f"{stood[0]} (product/harness), {_by(stood[1])}; {said}" if stood else \
        f"{file} (product/harness), as selection.yml says" if file is not None else "None set"
    holds = f"of selection.yml's {wip} slots" if wip is not None else \
        "of the slots; with no `wip` in selection.yml it holds nothing back"
    if not policy.selection:
        return {"key": "split", "name": "Split", "value": "Not used", "words": [],
                "from": rule("selection.yml", "params.split"), "effect": UNUSED.format("A split")}
    levels = [_w(f"split {v}", v, f"Product and harness work share the slots {v} from the next admission, in place "
                 f"of what selection.yml says.", level=v) for v in dict.fromkeys([*SPLITS, *([file] if file else [])])]
    back = [_w("split", "Back to selection.yml", f"The split goes back to selection.yml: {file or 'none'}.")] \
        if stood else []
    return {"key": "split", "name": "Split", "value": value, "levels": levels, "words": back,
            "pick": {"label": "Split: product/harness", "none": "Choose a split"},
            "effect": f"Product and harness work share {holds}: harness work holds at most its share while product "
                      "work waits.", "from": rule("selection.yml", "params.split")}


def _autorelease(policy: PolicySet, lv: control.Levers) -> dict:
    """`autorelease off`, or the classes that start alone (core.control `_value`, core.policy `release_level`): the
    release by delegation's level, in place of selection.yml's `params.autorelease` until `autorelease` alone."""
    params, stood = (policy.selection or {}).get("params") or {}, lv.autorelease
    file = params.get("autorelease")
    if not policy.selection:
        return {"key": "autorelease", "name": "Release by delegation", "value": "Not used", "words": [],
                "from": rule("selection.yml", "params.autorelease"), "effect": UNUSED.format("Autorelease")}
    said = f"selection.yml says {file}" if file is not None else "selection.yml sets none"
    value = f"{stood[0]}, {_by(stood[1])}; {said}" if stood else \
        f"{file}, as selection.yml says" if file is not None else "None set"
    levels = [_w(f"autorelease {w}", w, "No request starts on the Reviewer's agree: each waits for a person's "
                 "release." if w == "off" else f"{_capital(_classes(tuple(w.split('/'))))} start on the Reviewer's "
                 "agree, as selection.yml's rows read it.", level=w) for w in control._level_words(policy).values()]
    back = [_w("autorelease", "Back to selection.yml", f"Release by delegation goes back to selection.yml: "
               f"{file if file is not None else 'none'}.")] if stood else []
    return {"key": "autorelease", "name": "Release by delegation", "value": value, "levels": levels, "words": back,
            "effect": "Which classes the Reviewer's agree starts, without a person's release. It never starts a "
                      "class that does not start alone.", "from": rule("selection.yml", "params.autorelease")}


AMOUNT = r"\$?\d{1,6}(\.\d{1,2})?"         # an amount as core.control `_AMOUNT` reads it


def _pot(budget: str, caps: dict, lv: control.Levers, currency: str) -> dict:
    """`pot <budget> <month>/<task>` (core.control `_pot`): a budget's caps in place of prices.yml's `caps`, until
    `pot <budget>` alone."""
    keys = [k for k in ("month", "task") if caps.get(k) is not None]
    file = {k: caps[k] for k in keys}
    stood = lv.pots.get(budget)
    unit = f" {currency}" if currency else ""
    said = " and ".join(f"{control.amount(v)}{unit} a {k}" for k, v in file.items()) or "no cap"
    value = f"{control._caps_said(stood[0], currency)}, {_by(stood[1])}; prices.yml says {said}" if stood else \
        f"{_capital(said)}, as prices.yml says"
    example = control.typed(file) or "300/20"
    words_ = [_w(f"pot {budget}", "Set the caps", f"The {budget} budget's caps from the next reading, in "
                 "place of prices.yml's.", typed=_typed(f"{_capital(budget)}: its caps", example,
                                                       rf"^{AMOUNT}\s*/\s*{AMOUNT}$" if len(keys) == 2 else
                                                       rf"^{AMOUNT}$", f"pot {budget} {{}}",
                                                       f"Say {' and '.join(f'the {k} cap' for k in keys)} in "
                                                       f"{currency or 'your currency'}, such as {example}."))]
    if stood:
        words_.append(_w(f"pot {budget}", "Back to prices.yml", f"The {budget} budget's caps go back to prices.yml: "
                         f"{said}."))
    return {"key": f"pot:{budget}", "name": f"Budget {budget}", "value": value, "words": words_,
            "effect": f"What the {budget} budget may spend: the day's spend reading holds runs and bills to its caps.",
            "from": rule("prices.yml", f"caps.{budget}")}


def _classes(keys: tuple[str, ...]) -> str:
    return control._classes(keys)


def _capital(text: str) -> str:
    return text[:1].upper() + text[1:]


def levers(policy: PolicySet, ledger: Ledger, register: list[Role], issue: str | None, writes: bool) -> dict:
    """The controls, on the control issue `issue`; none without one."""
    if not issue:
        return {"issue": None, "rows": [],
                "missing": "There is no control issue yet, so no control works. The first mand agents push with the rules "
                           "on makes it, or make it here."}
    lv = control.levers(issue, ledger)
    rows = [_work(lv, policy.tz), *(_capacity(r, lv) for r in register if r.takes_items), _rules(lv, writes),
            _shift(policy, ledger, lv, issue), _runs(ledger, lv), _auto(lv, "autogo", policy),
            _auto(lv, "autoship", policy), _split(policy, lv), _autorelease(policy, lv),
            *(_pot(b, c, lv, policy.currency) for b, c in sorted(policy.caps.items()))]
    rows = [{**r, "rule": rule(LEVER, f"control.{LEVERS.get(r['key'].split(':')[0], r['key'].split(':')[0])}")}
            for r in rows]
    own = [f"`{w}` for `{c}`" for w, c in sorted(policy.words.items())]
    return {"issue": issue, "rows": rows, "missing": None, "summary": _summary(rows, issue),
            "own_words": f"Your own words count too on the board: {', '.join(own)}." if own else None}


LEVERS = {"work": "hold", "rules": "watch", "runs": "stop"}       # a control's row -> the lever it moves


def _summary(rows: list[dict], issue: str) -> str:
    """The controls folded, in one line: whether agents take new work, and the roles' items at once."""
    work = rows[0]
    roles = [r for r in rows if "role" in r]
    if not roles:
        return f"{work['name']}: {work['value']}"
    set_, n = sum(1 for r in roles if r["value"] != "As its role file says"), len(roles)
    if not set_:
        said = "1 role at its file's number" if n == 1 else f"{_n(n, 'role', 'roles')} at their files' numbers"
    elif set_ == n:
        said = f"{_n(n, 'role', 'roles')} set on {issue}"
    else:
        said = f"{_n(n, 'role', 'roles')}: {set_} set on {issue}, the rest at their files' numbers"
    return f"{work['name']}: {work['value']} · {said}"


# --- the numbers -----------------------------------------------------------------------------------------------------
NOUNS = {"release_to_done_n": ("issue", "issues"), "merged_changes": ("merged change", "merged changes")}
NO_ACT = "no person acted in a counted window yet"     # baseline.NO_ACT, as a tile says it


def settled(ledger: Ledger, end: datetime) -> bool:
    """Is what the ledger holds of the time before `end` final? Once a pass ran SETTLED after it: events are recorded
    at their own time (core.engine), so a watch down over a week's end records that week's last moves late, on the
    first pass back (core.passes `last`, kept as the pass ends, beside a snapshot's store)."""
    return ((at := (passes.last(getattr(ledger, "live", None) or ledger) or {}).get("at")) is not None
            and datetime.fromisoformat(at) - end >= SETTLED)


def numbers(policy: PolicySet, ledger: Ledger, base: dict | None, now: datetime,
            keep=lambda key, make: make()) -> list[dict]:
    """The three headline numbers (core.metrics HEADLINE): this week so far, the whole week before and the baseline,
    each with the count behind it and its definition (`rule`), as `mand report` reads them (cli/report.py
    `report_data`): its weeks, a last week with nothing recorded not measured (core.metrics `recorded`). Oversight
    hours with nobody acting in a counted window are "not measured", never 0 (baseline.NO_ACT). What a past week reads
    never changes once it settled (`settled`), so last week's and the baseline's numbers are made once through
    `keep(key, make)` (the page keeps each once, STK-5472)."""
    from mandately import baseline as baseline_
    (since, until, _), (lsince, luntil, _) = _week(None, False, now), _week(None, True, now)
    past = keep if settled(ledger, luntil) else (lambda key, make: make())
    this, seen = metrics.measure(policy, ledger, since, until), metrics.recorded(ledger, lsince, luntil)
    last = past(f"once:week:{lsince.isoformat()}",
                lambda: metrics.measure(policy, ledger, lsince, luntil)) if seen else {}
    deploys = this.get("deploys") is not None
    said = hashlib.sha256(json.dumps(base, sort_keys=True, default=str).encode()).hexdigest()[:16]
    base = past(f"once:baseline:{said}:{deploys}",
                lambda: metrics.rebase(policy, ledger, base, _window(base), deploys)[0])
    labels, cur = dict(metrics.MEASURES), policy.currency
    out = []
    for key in metrics.HEADLINE:
        counted = metrics.COUNTED_BY[key]
        v = this.get(key)
        why = metrics.why_missing(key, this)
        sub = [f"{'median of ' if key.endswith('_h') else ''}{_n(this.get(counted) or 0, *NOUNS[counted])}, this week"
               if v is not None else NO_ACT if why == baseline_.NO_ACT.get(key) else why.rstrip("."),
               f"last week {_fmt(key, last.get(key), cur)}"]
        if base is not None:
            sub.append(f"baseline {_fmt(key, base.get(key), cur)}")
        if key == "cost_per_merged_change" and this.get("unpriced_runs"):
            sub.append(f"a lower bound: {_n(this['unpriced_runs'], 'run has', 'runs have')} no price")
        if key == "cost_per_merged_change" and this.get("spend_other_currency"):
            sub.append("left out: " + ", ".join(f"{v:g} {c}" for c, v in this["spend_other_currency"].items()) +
                       " in another currency")
        was = last.get(key)
        out.append({"key": key, "label": TILES.get(key, labels[key].replace(", median hours", "")), "value": v,
                    "text": _fmt(key, v, cur) if v is not None else "Not measured", "sub": " · ".join(sub),
                    "line": LINES.get(key) or sub[0], "last": _fmt(key, was, cur) if was is not None else None,
                    "change": _change(key, overview_reads.change(v, was), cur),
                    "base": _fmt(key, base.get(key), cur) if base is not None and base.get(key) is not None
                    else None, "rule": rule(METRICS, key)})
    return out


TILES = {"oversight_hours_per_merged": "Oversight hours"}        # a tile's label, where it is not the measure's
LINES = {"oversight_hours_per_merged": "Per merged change"}       # the line under a tile's number, where it is not its count


def _change(key: str, d: float | None, cur: str) -> str | None:
    """A number's change from last week, as its tile says it: "1.5 h less than last week"; None where either week is
    not measured."""
    if d is None:
        return None
    if not round(d, 2):
        return "Same as last week"
    return f"{_fmt(key, round(abs(d), 2), cur)} {'more' if d > 0 else 'less'} than last week"


def _workflows(git: dict) -> str:
    """The deploy workflows a git connection names, as a sentence says them: its `workflows`, else the files its
    `deploy_workflows` names."""
    named = [str(w) for w in git.get("workflows") or []]
    if not named:
        for spec in (git.get("deploy_workflows") or {}).values():
            for e in [spec] if isinstance(spec, str) else spec or []:
                named.append(str(e if isinstance(e, str) else e.get("workflow") or ""))
    names = list(dict.fromkeys(w for w in named if w)) or ["deploy"]
    return ", ".join(names[:-1]) + (" or " if len(names) > 1 else "") + names[-1]


def ship_question(conns: dict, measured: bool) -> dict | None:
    """How do you ship: asked while ships are not measured (Work > Ships counts them per week), with what the rules say
    now."""
    if measured:
        return None
    git = conns.get("git")
    now_ = str(git.get("deploys") or "deployments") if git else None
    return {"options": [{"value": v, "label": label, "now": v == now_} for v, label in SHIPS], "now": now_,
            "says": ("Your rules count GitHub deployments to "
                     f"{', '.join(git.get('environments') or ['production'])} as a ship, and none has reached the "
                     "ledger yet." if now_ == "deployments" else
                     "Your rules count published GitHub releases as a ship, and none has reached the ledger yet."
                     if now_ == "releases" else
                     f"Your rules count a run of {_workflows(git)} on your main branch as a ship, and none has "
                     "reached the ledger yet." if now_ == "workflow" else
                     "Your rules count no ship, so nothing is measured.")
            if git else "Your rules name no git connection, so Mandately reads no ship."}


def loop_jobs(folder: Path) -> frozenset[str]:
    """The schedule's jobs as Flows > Loops lists each on its own page (cli/loops.py `_jobs`: the team's schedule.yml,
    else the default pack's, the stack's own jobs included); none when the file has a mistake."""
    from mandately.core import schedule as core_schedule
    from mandately.core.policy import PolicyError
    try:
        return frozenset(j.name for j in core_schedule.load(folder))
    except PolicyError:
        return frozenset()


def off(policy: PolicySet, ledger: Ledger, now: datetime, jobs, register: list[Role] | None = None,
        listed: Collection[str] = ()) -> dict:
    """What needs a person, as `mand health` says it, each with the one action that clears it (`ACTIONS`) and its rule
    (`health.<kind>`); and how much moves on time. A `job` action opens its job's page on Flows > Loops only where it
    lists the job (`listed`, `loop_jobs`), else Loops itself. `late` are the late units, for where work sits, and
    `failed_jobs` how many of the schedule's jobs failed, missed their time or overran, for the link to Hatchet."""
    found = health.check(policy, ledger, now, now - timedelta(hours=HOURS), jobs=jobs, register=register)
    kept = repeats.normals(ledger)

    def drawn(f: health.Finding, keep: list[int] | None) -> dict:
        """A card, or a row that joined one, for `f` cut to the units at `keep` (core.overview_reads `narrow`)."""
        count, units, data = overview_reads.narrow(f.count, list(f.units), f.data, keep)
        f = dataclasses.replace(f, count=count, units=units, data=data)
        how, where, label = overview_reads.action(f, listed)
        line, items = core_lines.health_split(f, now, HOURS)
        return {"kind": f.kind, "cls": "bad" if overview_reads.urgent(f.kind) else "warn", "line": line,
                "items": items, "how": how, "where": where, "label": label,
                "rule": rule(HEALTH, f"health.{f.kind}"), "since": f.at.isoformat() if f.at else None}

    found_rows = [{"kind": f.kind, "subjects": overview_reads.subjects(f.kind, list(f.units), f.data),
                   "each": overview_reads.each(f.kind, f.count, list(f.units), f.data), "f": f} for f in found]
    rows = [{**drawn(c["f"], c["keep"]), **about(ledger, c["subjects"]),
             **overview_reads.history(policy, ledger, c["kind"], kept, now),
             "joined": [{k: drawn(j["f"], j["keep"])[k] for k in JOINS} for j in c["joined"]]}
            for c in overview_reads.joined(found_rows)]
    late = list(next((f.units for f in found if f.kind == "late"), []))
    moving = sum(1 for r in overview_reads.open_work(policy, ledger) if r.id not in late)
    return {"rows": rows, "clear": core_lines.HEALTH_CLEAR if not rows else None, "late": late, "on_time": moving,
            "clears": overview_reads.CLEARS,
            "failed_jobs": next((f.count for f in found if f.kind == "failed_jobs"), 0),
            "moving": f"Only exceptions. {_n(moving, 'open issue is', 'open issues are')} moving on time."}


JOINS = ("kind", "cls", "line", "items", "rule")     # what a row that joined a card keeps, in its detail


def about(ledger: Ledger, subjects: list[str]) -> dict:
    """A card's subjects (core.overview_reads `subjects`), and for a card about one issue its key, title and state, from
    its row on the ledger (`board:<key>`), as the Inbox's card heads one."""
    out: dict = {"subjects": subjects, "issue": None, "title": None, "state": None}
    if len(subjects) == 1 and subjects[0].startswith("issue:"):
        key = subjects[0].removeprefix("issue:")
        row = ledger.get(f"board:{key}")
        out.update(issue=key, title=row.data.get("title") if row else None, state=row.state if row else None)
    return out


# --- the watch week: what the rules would have asked -------------------------------------------------------------------
def asked(policy: PolicySet, ledger: Ledger, lv: control.Levers, now: datetime) -> dict | None:
    """While the watch week stands: of the decisions the rules made since it began, how many would have waited for a
    person (an `ask`), and how many of those asks agree with what the team did (core.metrics `verdicts`)."""
    if lv.watching is None:
        return None
    v = metrics.verdicts(policy, ledger, lv.watching.at, now)
    n, of, agreed = v["counts"].get("ask", 0), sum(v["counts"].values()), v["asks_agreed"]
    return {"asks": n, "of": of, "agreed": agreed, "rule": rule(METRICS, "verdicts"),
            "rows": [{"kind": "asks", "label": "Asks",
                      "line": f"{n:,} of {_n(of, 'decision', 'decisions')} would have waited for a person this week.",
                      "how": "view", "where": "area:inbox", "action": "See them"},
                     {"kind": "agreed", "label": "Agreed",
                      "line": f"{agreed:,} of the {n:,} match what your team did." if n else
                              "Nothing would have waited, so there is nothing to compare yet.",
                      "how": "view", "where": "area:reports", "action": "Open Reports"}]}


# Overview as stored (`data`), with each word the person gave on a failed ship's card that waits for the next pass
# (`said_at`).
said_on = page.said_at("failed.[].words.[]")


# --- links out -------------------------------------------------------------------------------------------------------
GRAFANA = Path("/opt/mandately/grafana")    # what Grafana serves, mounted read-only into the watch and the page (compose.yml)


def dashboard_titles(mounted: Path = GRAFANA) -> list[str]:
    """The dashboards Grafana serves, by title: the stack's, from its files, or where the stack mounts them into the
    watch and the page, whose image holds no stack files (the link said "0 dashboards" until 2026-12-07), and your own
    pages, at any depth, as the dashboards service last wrote them (cli/grafana.py)."""
    try:
        stack = local.source() / "grafana" / "dashboards"
    except local.CliError:
        stack = mounted / "dashboards"
    titles = []
    for p in [*sorted(stack.glob("*.json")), *sorted((mounted / "team" / "dashboards").rglob("*.json"))]:
        try:
            titles.append(json.loads(p.read_text()).get("title") or p.stem)
        except (OSError, ValueError):
            continue                     # a page the dashboards service is writing now: counted on the next read
    return titles


def links(ledger: Ledger, jobs, failed_jobs: int, open_n: int) -> dict:
    """Each link out's one short fact, which fits on one line at 390 px (the owner's look of 2026-12-07 on STK-5114:
    "19 open issues", "6 dashboards"), never cut with an ellipsis."""
    rows = sum(1 for _ in ledger.rows())
    return {"board": _n(open_n, "open issue", "open issues"),
            "hatchet": "a mistake in the schedule" if jobs is None else
            _n(failed_jobs, "job failed, missed or overran", "jobs failed, missed or overran") if failed_jobs else
            _n(len(jobs), "job", "jobs"),
            "grafana": _n(len(titles), "dashboard", "dashboards") if (titles := dashboard_titles()) else None,
            "ledger": _n(rows, "row", "rows")}


# --- the page: its sections, each its own read (STK-5472) ---------------------------------------------------------
def data(policy: PolicySet, ledger: Ledger, *, folder: Path, register: list[Role], person: str, workspace: str,
         control_issue: str | None, state: Path | None, now: datetime, forge=None) -> dict:
    """Overview's own read for `person` (their id under people.yml): the first week, what the rules would have asked,
    how the team ships, your words, healing and the links out. What is everyone's is read once for every person's
    Overview on a snapshot of the ledger (cli/page.py `team`), theirs on top; `forge` is the watch's git connection,
    which the words read what waits for `ship` through. The status card with What is off, the numbers, Where work sits
    and Controls are reads of their own (`OFF`, `NUMBERS`, `SITS`, `CONTROLS`)."""
    shared = page.team(ledger, ("overview", policy.version, str(folder), workspace, control_issue, str(state)), now,
                       lambda: _everyones(policy, ledger, folder, state, now))
    return {"at": now.isoformat(), "words": words(policy, ledger, person, control_issue, now, forge),
            "inbox": needs_you.count(policy, ledger, person, now), **shared,
            "asked": asked(policy, ledger, control.levers(control_issue, ledger), now)}


def _everyones(policy: PolicySet, ledger: Ledger, folder: Path, state: Path | None, now: datetime) -> dict:
    """What Overview's own read shows everyone alike."""
    conns = local.load_connections(folder)
    jobs = core_schedule.jobs_watched(folder)
    failed = health.failed_jobs(ledger, now, jobs, core_schedule.limits_of(jobs).silent, policy.tz)
    base = report_reads.baseline(state)
    return {"baseline": {"recorded": base is not None, "weeks": ((base or {}).get("window") or {}).get("weeks")},
            "ship_question": ship_question(conns, overview_reads.ships_measured(ledger)),
            "system": overview_reads.system(ledger, now),
            "links": links(ledger, jobs, failed.count if failed else 0, len(overview_reads.open_work(policy, ledger)))}


def what_is_off(policy: PolicySet, ledger: Ledger, folder: Path, register: list[Role], now: datetime) -> dict:
    """What is off and the ships that failed, everyone's: the status card's read with its cards (`OFF`)."""
    found = off(policy, ledger, now, core_schedule.jobs_watched(folder), register, loop_jobs(folder))
    return {"at": now.isoformat(), "failed": ship_reads.failed(ledger),
            "off": {k: v for k, v in found.items() if k not in ("late", "failed_jobs")}}


def sits(policy: PolicySet, ledger: Ledger, control_issue: str | None, now: datetime) -> dict:
    """Where work sits (`SITS`): the path of requests, and of builds when the ledger holds one, each state's late work
    (core.health's `late` finding) and its median hours this week and last."""
    late = list(f.units) if (f := health._late(policy, ledger, now)) else []
    builds = any(r.closed is None for r in ledger.rows(kind="build"))
    return {"path": overview_reads.path(policy, ledger, control_issue, late, times=_times(policy, ledger, now)),
            "builds": overview_reads.path(policy, ledger, control_issue, late, "build") if builds else None}


def _times(policy: PolicySet, ledger: Ledger, now: datetime) -> tuple[dict, dict]:
    """This week's flow so far and last week's (core.metrics `flow`), over the weeks the numbers read."""
    (since, until, _), (lsince, luntil, _) = _week(None, False, now), _week(None, True, now)
    return metrics.flow(policy, ledger, since, until), metrics.flow(policy, ledger, lsince, luntil)


# --- the page's calls (cli/page.py) ------------------------------------------------------------------------------------
# Overview's reads as the page keeps them (core.reads): its own for each person, with the control issue; the status
# card with What is off, built behind the page as it is the slowest (`behind`), with each word the person gave on a
# failed ship's card that waits for the next pass (`said_at`); the numbers, a past week's kept once, never read again
# however far the ledger moves (core.reads `Keeper.screen`, `again`); Where work sits; and Controls.
KEPT = page.Kept(route="/api/overview", key="overview", people=True, control=True, refused=page.on_stack("Overview"),
                 compute=lambda pg, policy, snap, now, person: data(
                     policy, snap, folder=pg.folder, register=pg.register(), person=person,
                     workspace=pg.team.workspace, control_issue=pg.control(snap), state=pg.state, now=now,
                     forge=pg.forge()),
                 reads=("*", "mark:"))
OFF = page.Kept(route="/api/overview-off", key="overview-off", behind=True, said=page.said_at("failed.[].words.[]"),
                compute=lambda pg, policy, snap, now: what_is_off(policy, snap, pg.folder, pg.register(), now),
                reads=("*", "mark:"), refused=page.on_stack("Overview"))
NUMBERS = page.Kept(route="/api/overview-numbers", key="overview-numbers", refused=page.on_stack("Overview"),
                    compute=lambda pg, policy, snap, now: {"numbers": numbers(
                        policy, snap, report_reads.baseline(pg.state), now, keep=lambda k, make: pg.keeper.screen(
                            snap.live, k, policy.version, lambda *_: make(), moved=False, again=False)[0]
                        if getattr(snap, "live", None) is not None and getattr(pg, "keeper", None) else make())},
                    reads=("*", "mark:"))
SITS = page.Kept(route="/api/overview-sits", key="overview-sits", control=True, refused=page.on_stack("Overview"),
                 compute=lambda pg, policy, snap, now: sits(policy, snap, pg.control(snap), now), reads=("*", "mark:"))
# Running without a person (STK-5768): outcome 8's five numbers as core.metrics `upkeep` reads them, each against its
# target, and the days in a row every target was met.
UPKEEP = page.Kept(route="/api/overview-upkeep", key="overview-upkeep", refused=page.on_stack("Overview"),
                   compute=lambda pg, policy, snap, now: metrics.upkeep(policy, snap, now), reads=("*",))
CONTROLS = page.Kept(route="/api/overview-controls", key="overview-controls", control=True,
                     refused=page.on_stack("Overview"), reads=("*", "mark:"),
                     compute=lambda pg, policy, snap, now: {"levers": levers(
                         policy, snap, pg.register(), pg.control(snap), local.board_writes(
                             local.load_connections(pg.folder)).any)})


def bar(pg, led, ci: str | None, policy: PolicySet) -> dict:
    """The header's read, its one source (`header`): the state it draws, the watch's last read, its banners, the team
    and its repositories. Read from the ledger on each call, as the bar always was: it is a few marks, not a screen the
    Keeper stores. /api/watch and Overview's `watch` both give it, at the clock the page reads at (`keeper.clock`)."""
    from mandately.cli import ready as ready_cli
    from mandately.core import schedule as core_schedule
    conns = local.load_connections(pg.folder)
    lv = control.levers(ci, led)
    now = pg.keeper.clock()
    try:
        after = core_schedule.limits_of(core_schedule.load(pg.folder)).watch
    except Exception:  # noqa: BLE001 - a schedule that does not read: health's own floor
        after = None
    return header(led, lv, conns, now, after=after, control_issue=ci,
                  names=core_names.names(policy, led, pg.team.names()),
                  readings=ready_cli.readings(led), policy=policy, measured=report_reads.baseline(pg.state) is not None)


def _now(call, out: dict, idle: bool = True) -> dict:
    """A read of Overview with what is read on each call on top: the header's state (`bar`), the setup check, and with
    `idle` the minutes idle today."""
    from mandately.cli import ready as ready_cli
    pg = call.page
    with pg.opened() as led:
        out["watch"] = bar(pg, led, pg.control(led), pg.team.rules())
        out["setup"] = setup_check.setup(ready_cli.readings(led))
        day = pg.keeper.clock().date().isoformat()          # its marks move the feed no more (core.reads BEATS)
        if idle:
            out["idle"] = {"day": day, "agents": overview_reads.idle_day(led, day)}
    return out


def api_overview(call) -> dict:
    """GET /api/overview: Overview's own read for the signed-in person (`data`), with the header's own read and the
    setup check."""
    return _now(call, page.serve(KEPT, call))


def api_off(call) -> dict:
    """GET /api/overview-off: the status card and What is off (`what_is_off`), with the status card decided on top
    (core.overview_reads `headline`) from the header's state, the setup check, the baseline and this person's Inbox
    count (core.needs_you `count`); with nothing kept yet, it says it reads (`OFF` is built behind)."""
    out, pg = page.serve(OFF, call), call.page
    if out["as_of"] is None:
        return out
    with pg.opened() as led:            # the issue a word that clears a card is said on, and the Inbox's count
        ci, inbox = pg.control(led), needs_you.count(pg.team.rules(), led, call.who(pg.team.rules()), pg.keeper.clock())
    out = {**_now(call, out, idle=False), "control": ci,
           "baseline": {"recorded": report_reads.baseline(pg.state) is not None}}
    return {**out, "headline": overview_reads.headline(out, inbox)}


def api_adoption(call) -> dict:
    """GET /api/adoption: where the team stands in adopting Mandately and, before the adoption, the first writing
    pass, now and once adopted (cli/adopt.py `data`, as `mand adopt --preview --json` prints it). The pass reads the
    board and git through the watch's connections, under the lock its pass holds (`board()` and `git()` give the same
    one), with every write kept and nothing recorded. Adopted, no pass runs."""
    import threading
    from mandately.adapters.http import HttpError, NotConnected, TransportError
    from mandately.cli import adopt as adopt_cli
    from mandately.cli.local import CliError
    from mandately.core import adoption as core_adoption
    pg = call.stack("Adoption reads your ledger, on your stack's page, where you sign in with Multica. Here, "
                    "mand adopt --preview shows the first pass with writes on.")
    conn, _, lock = pg.board() if pg.board else (None, None, threading.Lock())
    forge = pg.forge()
    with lock, pg.opened() as led:
        adopted = core_adoption.at(led) is not None
        if conn is None and not adopted:
            raise page.Refused("The watch has not reached your board yet, so there is no preview. It is ready after "
                               "the watch's next pass.", HTTPStatus.SERVICE_UNAVAILABLE)
        try:
            return adopt_cli.data(pg.team.rules(), pg.folder, led, conn, forge,
                                  roles=local.roles(pg.admin.root, False), preview=not adopted)
        except CliError as e:
            raise page.Refused(str(e), HTTPStatus.SERVICE_UNAVAILABLE) from e
        except (HttpError, TransportError, NotConnected) as e:
            raise page.Refused(f"Mandately could not read your board or your repositories for the preview "
                               f"({str(e).strip().rstrip('.') or 'no answer'}). Read again in a moment.",
                               HTTPStatus.SERVICE_UNAVAILABLE) from e


SCREEN = page.Screen("overview", paths={"area:overview": "/overview"},
                     views=("area:overview",),
                     get={"/api/overview": api_overview, "/api/overview-off": api_off, "/api/adoption": api_adoption},
                     kept=(KEPT, OFF, NUMBERS, SITS, CONTROLS, UPKEEP),
                     verbs={v: "area:overview" for v in ("headline", "health", "adopt")},
                     words={w: "area:overview" for w in ("release", "go", "hold", "ship", "rollback", "rollforward",
                                                         "watch", "rules on", "shift", "shift end", "pause",
                                                         "pause until", "stop", "resume", "capacity", "autogo",
                                                         "autoship", "split", "autorelease", "pot")})
