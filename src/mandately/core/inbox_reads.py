# SPDX-License-Identifier: BUSL-1.1
"""What the Inbox decides (STK-5394, from cli/inbox.py, which draws each item; what waits on a person and its order are
core.needs_you's):

- `cited`: the rule an ask was raised under (its row's `rule`), as a file and a key in it, from the lines `EXACT` names,
  a `<file>.yml: <key>` line, a timeout's line or a first part `FILES` names, each held to its file's schema
  (`in_file`); else lifecycle.yml `asks` (`ASKS`): no file is ever made up from the line.
- `deadline`: when an open ask stops waiting quietly, with the rule that sets it.
- `consent_line`: whether a release may go in one word with others, and what it says: the note a person's `release`
  of it would be refused with now (core.engine `release_refused`, the word's own read), else what its consent says.
- `failed_run`: a step's last run that did not work, while the watch's finding on it is open.
- `holds`: whether a person may release a row; `delegated` and `after_waits`, what settles on its own for them (work
  put to the Reviewer, work after open issues), in `settled_order`.
- `ahead`: the open work an ask is about.
- `coming`: the work whose wait is the person's from a day to come, an issue once, by that day.
"""
from __future__ import annotations

from datetime import datetime, timedelta

from mandately.core import (appetite, checks, delegation, engine, gate, health, incidents, intake, needs_you, phases,
                            plans, projects, reactions, selection, steps, timeouts, watch)
from mandately.core import schema as core_schema
from mandately.core.checks import ISSUE
from mandately.core.ledger import Ledger, Row
from mandately.core.needs_you import _key
from mandately.core.overview_reads import _n
from mandately.core.policy import PolicySet
from mandately.core.stands import rule


ASKS = rule("lifecycle.yml", "asks")            # how an ask reaches its person, and the ask Mandately raises itself


def clock(at: datetime, policy: PolicySet) -> str:
    """A time a person reads: "18:00 on 9 November", in the team's time zone."""
    local = at.astimezone(policy.tz) if policy.tz else at
    return f"{local:%H:%M} on {local.day} {local:%B}"


# Each rule line an ask row can carry (its `rule`, given to core.asks `post`, `opened` or `turned_away`), by the whole
# line: the rules file and key that decide it, or the code that does where no rules key does (UI31).
EXACT = {
    intake.FILING_ASK: rule("selection.yml", "filing"),                        # what a filing lacks, asked once
    selection.ASKED: rule("selection.yml", "params.delegated_release"),        # a release by delegation's ask
    appetite.RULE: rule("playbooks.yml", "playbooks[].phases[].appetite"),     # past a phase's agent runs
    phases.AGAIN_ASK: rule("playbooks.yml", "playbooks[].phases[].again"),     # work shaped again, to release
    projects.STAYED: rule("playbooks.yml", "projects.stages[].stay"),          # a project past its stage's stay
    incidents.SERVER: rule("lifecycle.yml", "incident"), "incident.no_ops": rule("lifecycle.yml", "incident"),
    watch.CHECK_RULE: rule("core/gate.py", "merge_check"),                     # a word the merge check needs
    gate.CONSENT_RULE: rule("core/gate.py", "merge_check"),                    # consent lines it misses
    "checks.serves_outcome": rule("core/checks.py", "evaluate"),               # work that serves no outcome
    **{r: rule("lifecycle.yml", "reactions") for r in reactions.RULES.values()},     # a reaction row's ask
}


# By the line's first part, the rest its key in that file: `classes.C.merge` is classes.yml `C.merge` (a class by its
# letter, under `classes`), `retention.ask` lifecycle.yml `retention.ask`, `zoom.budget` playbooks.yml `zoom`.
FILES = {"classes": "classes.yml", "people": "people.yml", "sensitive": "sensitive.yml", "lifecycle": "lifecycle.yml",
         "ship": "ship.yml", "shift": "shift.yml", "retention": "lifecycle.yml", "zoom": "playbooks.yml"}


WHOLE = {"retention"}                          # the first part stays in the key


ALONE = {"zoom"}                               # the file's one key, whatever follows


def in_file(file: str, key: str) -> bool:
    """Does `key` name a key of the rules file `file` (its schema, core.schema `at_path`; `[]` any row of a list)? A
    class's own key (`C.merge`, a class and one of its keys) reads under `classes`."""
    path = key.replace("[]", ".[]").split(".")
    return core_schema.at_path(file, path) is not None or \
        file == "classes.yml" and len(path) > 1 and core_schema.at_path(file, ["classes", *path]) is not None


def cited(raised: str | None) -> dict:
    """The rule an ask was raised under (its row's `rule`), as a file and a key in it: a line `EXACT` names, then
    `<file>.yml: <key>` (prices.yml `caps.month`), a timeout's `timeout.request.todo` (lifecycle.yml
    `request.states.todo.timeout_h`, `.close` its `close_after_h`), then a first part `FILES` names. A key its file's
    schema does not hold, a line none of these reads, and an ask an agent raised (`ask.agent`) are lifecycle.yml
    `asks`: no file is ever made up from the line."""
    line = str(raised or "").split("@", 1)[0].strip()
    if line in EXACT:
        return EXACT[line]
    if ".yml: " in line:
        file, key = line.split(": ", 1)
        found = rule(file, key.split()[0] if key.split() else key)          # `spend <source>`: the key `spend`
    elif line.startswith("timeout.") and line.count(".") >= 2:
        block, state, *close = line.split(".")[1:]
        found = rule("lifecycle.yml", f"{block}.states.{state}.{'close_after_h' if close else 'timeout_h'}")
    else:
        stem, _, key = line.partition(".")
        if stem not in FILES or not key:
            return ASKS
        found = rule(FILES[stem], stem if stem in ALONE else f"{stem}.{key}" if stem in WHOLE else key)
    return found if in_file(found["file"], found["key"]) else ASKS


def deadline(row: Row, policy: PolicySet, ledger: Ledger, now: datetime) -> dict:
    """When an open ask stops waiting quietly: a timeout's ask by when its work closes on its own (core.needs_you
    `closes_at`); any other by when the work it asks about passes its state's `timeout_h` and is asked about again
    (core.timeouts `wait`). Where neither holds, it has none and waits for its answer; each with the rule that sets
    it, and `none` where it has none (the Inbox's row leaves that line out: an ask waits for its answer)."""
    if row.data.get("timeout"):
        closes = needs_you.closes_at(row, policy, ledger)
        late = ledger.get(str(row.data["timeout"].get("row") or ""))
        key = f"{late.kind}.states.{late.state}.close_after_h" if late is not None else "asks"
        if closes is not None:
            return {"text": f"Closes on its own by {clock(closes, policy)}.", "rule": rule("lifecycle.yml", key)}
        return {"text": "Its wait asks again in its next round.", "rule": rule("lifecycle.yml", key.replace(
            "close_after_h", "repeat_h"))}
    work = ledger.get(row.refs[0]) if row.refs else None
    w = timeouts.wait(work, policy, ledger, now) if work is not None and work.closed is None else None
    if w is not None and not w.stalled:
        due = w.since + timedelta(hours=w.limit)
        key = f"{w.block}.states.{work.state}.timeout_h"
        return {"text": f"{_key(work.id)} is asked about again at {clock(due, policy)}, once it waits "
                        f"{_n(round(w.limit), 'hour', 'hours') if w.limit >= 1 else 'its limit'} in {work.state}.",
                "rule": rule("lifecycle.yml", key) if in_file("lifecycle.yml", key) else ASKS}
    key = f"{timeouts.BLOCKS[work.kind]}.states.{work.state}.timeout_h" if work is not None and \
        work.kind in timeouts.BLOCKS else None
    if key and work.closed is None and in_file("lifecycle.yml", key):
        return {"text": f"No deadline: lifecycle.yml gives {work.state} no time limit, so it waits for an answer.",
                "rule": rule("lifecycle.yml", key), "none": True}
    return {"text": "No deadline: it waits for an answer.", "rule": ASKS, "none": True}


# --- releases -----------------------------------------------------------------------------------------------------------
def consent_line(row: Row, policy: PolicySet, ledger: Ledger) -> tuple[bool, str, str | None, str]:
    """(it may be released in one word with others, what its sub-line says, what a person's `release` of it would be
    refused for now, the word it offers first). The refusal is the word's own read and note (core.engine
    `release_refused`: its filing's gaps, then the exit check of the phase it would end), so the Inbox never offers a
    `release` the word refuses; one its exit check refuses offers `draft` while the Planner may still shape it
    (core.plans `undraftable`, STK-3669), and `release` again once the check holds. With nothing refusing it, what
    its consent says. The control plane's Release row read its intake's `release_refused`
    (cp/steps/needs_you.py:664-665); it had no playbooks, so no exit check."""
    why, by_exit = engine.release_refused(row.id, policy, ledger)
    if why is not None:
        return False, why, why, "draft" if by_exit and plans.undraftable(row, policy, ledger) is None else "release"
    if not policy.consent_of(row.impact or policy.default_class):
        return True, "Its class needs no consent lines.", None, "release"
    check = row.data.get("consent_check")
    if check is None:
        return False, "Mandately has not read its consent yet.", None, "release"
    if check.get("missing"):
        return False, f"Its consent lacks {', '.join(check['missing'])}. Add them to its description first.", None, \
            "release"
    return True, "Its consent has every line its class needs.", None, "release"


def failed_run(ledger: Ledger, key: str) -> dict | None:
    """The step's last run that did not work (core.steps `failures`) while the watch's `failed_steps` finding on it is
    open (core.health), which outlives the runner's word on it (core.steps RAN_KEEP); else None."""
    row = ledger.get(health.finding_id("failed_steps", f"board:{key}"))
    return steps.failures(ledger).get(key) if row is not None and row.closed is None else None


# --- what settles on its own --------------------------------------------------------------------------------------------
def holds(row: Row, person: str, policy: PolicySet) -> bool:
    """Whether `person` may release `row`: an owner, or one of its route's holders."""
    return person in policy.owner or person in ((row.data.get("route") or {}).get("holders") or [])


def settled_order(items: list[dict]) -> list[dict]:
    """What settles on its own, in its order: the timed first, soonest first, then the rest, each by its id."""
    return sorted(items, key=lambda i: (i.get("when") is None, i.get("when") or "", i["id"]))


def ahead(items: list[dict], policy: PolicySet, ledger: Ledger, control_issue: str | None) -> None:
    """Mark on each item what the Inbox written as text reads beside it: `about`, the work an ask on its own issue
    (`child`), or an ask issue (`parent`), asks about, while that work is open and not standing, which the control
    plane's row held (cp/steps/needs_you.py:654-657). A release item carries its own `refused` (`consent_line`)."""
    for i in items:
        work = i["issue"] if i.get("child") else i.get("parent") if i["kind"] == "ask_issue" else None
        row = ledger.get(f"board:{work}") if work else None
        if row is not None and row.closed is None and not needs_you.standing(row, control_issue):
            i["about"] = work


def delegated(policy: PolicySet, ledger: Ledger, person: str) -> list[tuple]:
    """Work Mandately put to the Reviewer (core.delegation `waiting`) that `person` may release (`holds`), each with
    when its wait ends: its agree starts it, else this person is asked."""
    wait = delegation.timeout((policy.selection or {}).get("params") or {})
    return [(p, p.at + wait) for p in delegation.waiting(ledger) if holds(p.row, person, policy)]


def after_waits(policy: PolicySet, ledger: Ledger, person: str) -> list[tuple[Row, list[str]]]:
    """Released work `person` may release that waits on an `after` naming open issues, each with the open ones, oldest
    first: core.reactions wakes it once they all close. Host-session work is left out: it waits for a session, and
    Needs you lists it once (core.needs_you `hosts`, STK-3502)."""
    out = []
    for row in sorted(ledger.rows(kind="request"), key=lambda r: (r.opened, r.id)):
        if row.closed is not None or (row.data.get("route") or {}).get("kind") == "host" \
                or not holds(row, person, policy):
            continue
        keys = list(dict.fromkeys(k.upper() for k in ISSUE.findall(checks.after_of(row, policy))))
        waiting = [k for k in keys if (r := ledger.get(f"board:{k}")) is not None and r.closed is None]
        if not waiting or not intake.released(row, policy, ledger):
            continue
        out.append((row, waiting))
    return out


def coming(later: list[dict], blocked: dict[str, list[str]], now: datetime, classes: list[str]) -> list[dict]:
    """The work whose wait is the person's from a day to come (core.needs_you `off_needs`), an issue once, as its first
    item, ranked (core.needs_you `rank`) and then by that day and the issue."""
    once: dict[str, dict] = {}
    for i in later:
        once.setdefault(i["issue"], i)
    return sorted(needs_you.rank(list(once.values()), blocked, now, classes),
                  key=lambda i: (i["coming"]["day"], i["issue"]))
