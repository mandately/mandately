# SPDX-License-Identifier: BUSL-1.1
"""How a person reads what needs them: each finding of core.health as its line (`health_line`, and `health_split` as
Overview lists it), with a time, a span and a unit in words (STK-5028, from cli/dashboards.py and cli/common.py).

`mand health`, the dashboards' `health` rows, Overview and the team chat's notices say a finding in these words, so a
finding reads the same on every screen. core.health decides what is found; a new kind needs its row here too.

The lines table (STK-5432): each writer's sentences as rows, a kind and its line with placeholders, which one reader,
`say`, fills: a finding's (`HEALTH`), a notice's (`NOTICES`, core.notify), the outcome layer's (`OUTCOMES`,
cli/dashboards.py `_outcome_line`) and `mand ready`'s fixes and closing lines (`READY`, cli/ready.py, STK-5433). It decides nothing: which row a writer reads, and what an arm computes, stays code.
"""
from __future__ import annotations

import string
from collections.abc import Mapping
from datetime import date, datetime, timezone

HEALTH_CLEAR = "Nothing needs you."     # the one line when no finding stands (from cli/dashboards.py)


def _unit(row_id: str) -> str:
    """A unit as a person reads it: WX-12, api#41, api@1a2b3c4 (no source prefix, no owner, a short sha)."""
    ref = row_id.split(":", 1)[1] if ":" in row_id else row_id
    if "/" in ref.split("#", 1)[0].split("@", 1)[0]:
        ref = ref.split("/", 1)[1]
    if "@" in ref:
        repo, sha = ref.split("@", 1)
        ref = f"{repo}@{sha[:7]}"
    return ref


def _day(d: datetime) -> str:
    return f"{d.day} {d:%B %Y}"


def _n(count: int, one: str, many: str) -> str:
    return f"{count} {one if count == 1 else many}"


def _at(d: datetime) -> str:
    """A time as a person reads it: 18:40 UTC on 4 November 2026."""
    d = d.astimezone(timezone.utc)
    return f"{d:%H:%M} UTC on {_day(d)}"


def _ago(then: datetime, now: datetime) -> str:
    minutes = max(0, round((now - then).total_seconds() / 60))
    if minutes < 120:
        return _n(minutes, "minute", "minutes")
    hours = round(minutes / 60)
    return _n(hours, "hour", "hours") if hours < 48 else _n(round(hours / 24), "day", "days")


def _units(names: list[str], most: int = 5, sep: str = ", ") -> str:
    shown = sep.join(names[:most])
    return shown + (f" and {len(names) - most} more" if len(names) > most else "")


def and_list(words, last: str = "and") -> str:
    """Words in a sentence: `a`, `a and b`, `a, b and c`; none, an empty string."""
    words = list(words)
    return ", ".join(words[:-1]) + f" {last} {words[-1]}" if len(words) > 1 else "".join(words)


def capital(text: str) -> str:
    """`text` with its first letter in upper case."""
    return text[:1].upper() + text[1:]


def or_list(words) -> str:
    """As `and_list`, with `or`: `a, b or c`."""
    return and_list(words, "or")


def isolation_seen(seen: Mapping | None) -> str:
    """What an isolation check found, from its mark's `seen` (core.health `isolation_mark`): each zone with findings
    and each kind, counted, such as "1 `hook` in zone agents; 2 `secret` in zone review". Names of zones and kinds
    only, never a container, a path or a credential; "" for none."""
    return "; ".join(f"{and_list(f'{n} `{k}`' for k, n in sorted(found.items()))} in zone {zone}"
                     for zone, z in sorted((seen or {}).items()) if (found := (z or {}).get("found")))


def said_hours(n: float) -> str:
    """A number of hours, to a tenth: 1 hour, 2.5 hours."""
    n = round(n, 1)
    return f"{n:g} hour" + ("" if n == 1 else "s")


def _date(day: str) -> str:
    """A YYYY-MM-DD as a person reads it, 1 December 2026; as it was written when it is no real day."""
    try:
        return _day(date.fromisoformat(day))
    except ValueError:
        return day


def health_line(f, now: datetime, hours: int) -> str:
    """One finding of core.health as the line a person reads."""
    return _health_line(f, now, hours, None)


def health_split(f, now: datetime, hours: int) -> tuple[str, list[str]]:
    """A finding as Overview lists it: the line without its list in brackets, and the list's items, each in full, when
    it names more than one; else the line as it is and no items."""
    got: list = []
    line = _health_line(f, now, hours, got)
    if len(got) == 1 and len(got[0][0]) > 1:
        names, most, sep = got[0]
        listed = f" ({_units(names, most, sep)})"
        if listed in line:
            return line.replace(listed, "", 1), list(names)
    return line, []


def _listed(got: list | None, names: list[str], most: int = 5, sep: str = ", ") -> str:
    """`_units`, keeping what it was given in `got` for `health_split`."""
    if got is not None:
        got.append((names, most, sep))
    return _units(names, most, sep)


# --- the lines table ------------------------------------------------------------------------------------------------
# Each writer's sentences are rows: a kind and its line, with placeholders in str.format's own shape (`{count}`,
# `{d[limit_h]:g}`, `{c[in work]}`) and the formats below besides (`{row:unit}`, `{since:at}`). A row is its line, or
# a mapping: `line`; `then`, parts added in order, each when its value holds; for a finding, `each`, the list of its
# data its items come from (`units`, its units), `item`, the row each is said by, and `sep`. One reader, `say`, fills
# them. What an arm computes (a choice of words, a count's plural, a fallback) stays code beside its table, and hands
# the row its values (STK-5432).
def _time(v) -> datetime:
    return v if isinstance(v, datetime) else datetime.fromisoformat(v)


def _stamp(d: datetime) -> str:
    """A time as a notice says it: 24 November 2026 18:40 UTC (from core/notify.py)."""
    return f"{d.astimezone(timezone.utc):%d %B %Y %H:%M} UTC".lstrip("0")


FORMATS = {"unit": _unit, "at": lambda v: _at(_time(v)), "stamp": lambda v: _stamp(_time(v)), "date": _date,
           "day": lambda v: _day(_time(v)), "dates": lambda v: " and ".join(_date(d) for d in v),
           "sha": lambda v: v[:7], "and": " and ".join, "semi": "; ".join, "commas": ", ".join,
           "ticks": lambda v: ", ".join(f"`{x}`" for x in v), "words": lambda v: v.replace("_", " "),
           "candidate": lambda v: v.removeprefix("candidate:"), "paren": lambda v: f" ({v})" if v else "",
           "pct": lambda v: "not measured" if v is None else f"{round(v * 100)}%", "nor": " nor ".join,
           "list": lambda v: v[0] if len(v) == 1 else ", ".join(v[:-1]) + " and " + v[-1]}


class _Words(string.Formatter):
    def format_field(self, value, format_spec: str) -> str:
        own = FORMATS.get(format_spec)
        return own(value) if own is not None else super().format_field(value, format_spec)


_WORDS = _Words()


def say(row, values: Mapping) -> str:
    """A row of the lines table in words: its line filled from `values`, then each `then` part whose value holds."""
    if isinstance(row, str):
        return _WORDS.vformat(row, (), values)
    return _WORDS.vformat(row["line"], (), values) + "".join(
        _WORDS.vformat(part, (), values) for key, part in (row.get("then") or {}).items() if values.get(key))


# A line's part before its first ": " is its label: Overview draws it as a one-line badge, so it is at most LABEL_MOST
# characters and holds no code (a badge draws its text as it is); the kind and its threshold go there, the rest after.
LABEL_MOST = 40


def _flow(label: str, tail: str, item) -> dict:
    """Whether the work flows (core.health `_flow`, STK-4541): a kind's label, its items, then what to do."""
    return {"line": f"{label}: {{count}} ({{items}}). {tail}", "each": "items", "sep": "; ", "item": item}


# core.health's findings, by kind (`health_line`). Its values: `count`, `items`, `at` (the finding's time), `d` (its
# data), `last` and `window` (the hours read), `ago`; a kind of `_SAID` adds its own. A kind with a `:` names a row a
# kind's code picks.
HEALTH = {
    "late": {"line": "Work past its time limit: {count} ({items}).", "each": "waits", "sep": "; ",
             "item": {"line": "{row:unit}, {hours:g} h in `{state}`, limit {limit_h:g} h",
                      "then": {"why": ", not given out: {why}"}}},
    "failed_runs": {"line": "Agents' runs that failed, {last}: {count} ({items}).", "each": "issues"},
    "failed_jobs": {"line": "Jobs that failed or missed their time: {count} ({items}). Each one's last run is in "
                            "`mand schedule --list`.{again}", "each": "jobs", "sep": "; "},
    "failed_jobs:restarts": " The Hatchet worker reads the schedule as it starts, and its service starts it again by "
                            "itself after its next run with no other going. To do it sooner, once no job runs, run "
                            "`systemctl --user restart mandately-hatchet-worker.service`.",
    "failed_jobs:hatchet": " The Hatchet worker reads the schedule as it starts, and runs in a terminal or tmux, so it "
                           "does not start again by itself. Once no job runs, stop it with Ctrl-C where it runs and "
                           "run `mand schedule --with hatchet` again.",
    "failed_jobs:queue": " The queue reads the schedule as it starts, and does not start again by itself. Once no job "
                         "runs, stop it with Ctrl-C where it runs and run `mand schedule` again.",
    "said": {"line": "What your jobs said in the last day: {count} ({items}).", "each": "said", "sep": "; "},
    "unstarted": {"line": "Assignments and mentions with no run: {count} ({items}). {retries}. Check that the agent's "
                          "runtime is online.", "each": "starts", "sep": "; "},
    "loops": {"line": "Agents woken over and over on one issue: {count} ({items}). The rule that woke them wakes them "
                      "no more there, and runs going were not stopped. Read what the runs did, fix the rule, then "
                      "comment on the issue to let it wake again.", "each": "trips", "sep": "; ",
              "item": "{issue}, {agent} started {runs} times in {window_min} minutes by `{row}`, stopped since "
                      "{since:at}"},
    "word_runs": {"line": "Runs woken by a word, over {d[output_over]:,} tokens: {count} of {d[woken]} {window}, "
                          "counted in output tokens ({items}). The wake hook did not end them. Run `mand wake "
                          "install` as the user that runs your agents, then `mand wake check`.", "each": "issues"},
    "refused": {"line": "Refused by your rules, {last}: {count} ({items}).", "each": "units"},
    "repeated_asks": {"line": "The same question asked again: {count} ({items}), each while its ask still stood. "
                              "Answer the newest there, and close the older ask's issue on the board.", "each": "asks",
                      "item": "{issue:unit}, {asks} asks for `{word}`"},
    "ended_rules": {"line": "Rule rows past their end: {count} ({items}). Mandately now passes them by. Take them out "
                            "of the file.", "each": "rules", "sep": "; ",
                    "item": "{file} `{table}[{row}]`, \"{why}\", until {until}"},
    "unposted_asks": {"line": "Asks the board did not take: {count} ({items}). Each pass of the watch tries again, "
                              "and its log says why.", "each": "units", "item": "{x:unit}"},
    "strays": {"line": "Assigned to you, not an ask or a step: {count} ({items}), the oldest since {at:at}. Give the "
                       "work to whoever does it, or file an ask for the one thing you need.", "each": "units",
               "item": "{x:unit}"},
    "held_admissions": {"line": "Released work held by a selection row: {count} ({items}). Each row needs a fact "
                                "Mandately cannot read. Change that row in `.mandately/selection.yml`, or give the "
                                "items to an agent yourself.", "each": "held", "sep": "; ",
                        "item": "{row:unit}, the row `{why}` needs {unknown:ticks}"},
    "slots": {"line": "Requests holding a work slot over {d[limit_h]} h: {count} with no run on them or under them "
                      "({items}). Close what is done, or answer what they wait on.", "each": "slots", "sep": "; "},
    "idle_with_work": {"line": "Agents idle with work waiting: {count} with a free slot and no run ({items}). Free the "
                               "places in progress that waiting work holds, or give the work out.", "each": "agents",
                       "sep": "; "},
    "finished_open": {"line": "Finished work still open: {count} with every item closed ({items}), the oldest finished "
                              "at {at:at}. Clear what holds each one, or close it yourself.", "each": "held",
                      "sep": "; ", "item": "{row:unit}, {holds:and}"},
    "cracks": {"line": "Open work no rule gives to an agent: {count} ({items}), quiet since {at:at}. Plan it, give its "
                       "role an agent, give it to an agent yourself, or close it.", "each": "cracks", "sep": "; ",
               "item": "{issue}, {why}"},
    "dated_after": {"line": "Work with a date in its after list: {count} ({items}). A date in `after` holds nothing "
                            "back. To keep an item back until a day, give it a start date.", "each": "items",
                    "sep": "; ", "item": "{row:unit}, {dates:dates}"},
    "own_item_waits": _flow("Work whose wait names its own item", "An item is part of its work, which waits on its "
                            "items anyway. Take the item out of the wait, or write what the work waits on.",
                            "{row:unit} names {items:commas}"),
    "stale_waits": _flow("Waits that ended but still stand", "Clear each wait, or write what its work waits on now.",
                         None),
    "dated_waits": _flow("Waits with a day in their words", "Each is read as a wait on a person, never on the day, and "
                         "no open work holds it. To keep work back until a day, open its wait with the day.",
                         "{row:unit}, {dates:dates}"),
    "freed_waits": _flow("Requests waiting for their place back", "Each gave its place in progress up for a wait. The "
                         "wait ended, an agent has work on it and no row of your rules holds it back, yet no place "
                         "came back.", {"line": "{row:unit} since {since:at}", "then": {"why": ": {why}"}}),
    "stuck": _flow("Work that cannot close", "Each would stay open even if every wait it names ended. Do what blocks "
                   "it, or close it.", "{row:unit}, since {since:at}: {blocks:semi}"),
    "unreleased_work": _flow("Work with no release", "An agent or a squad holds each, or nobody holds it while it "
                             "waits to start. Release each, or move it back to the backlog.", None),
    "twins": _flow("Open work that reads like other work", "If two are the same work, close one of them.",
                   "{row:unit} and {twin:unit}"),
    "standing_closed": _flow("Standing issues closed", "Each is in `params.standing` of `.mandately/selection.yml`, so "
                             "it stays open. Open it again, or take it out of that list.", "{row:unit}, `{state}`"),
    "blocked_unasked": _flow("Blocked work with no open ask", "Ask the person it waits on, or move it on.",
                             "{row:unit}, since {since:at}"),
    "machine_held": _flow("Work no person moves", "No person moves work in its state. Each stood still 6 hours past "
                          "its state's limit, or in review with no open change. Nothing a person must do holds it. Do "
                          "what holds its close, or read its record, then move it on.",
                          {"line": "{row:unit}, in `{state}` since {since:at}",
                           "then": {"change": ", with no open change", "holds": ", its close waits on: {holds:semi}"}}),
    "unclear": _flow("Work with no mover", "Nobody holds it, nothing gives it out, and it names nothing it waits on. "
                     "Write on each what it waits on, naming a day, an issue or a person, or move it on.",
                     "{row:unit}, quiet since {since:at}. {lacks}"),
    "asked_again": _flow("Questions asked again", "Read the earlier answer, or the ask open on the other issue. Answer "
                         "the new ask the same way, or close its issue.", None),
    "ask_issues": _flow("Asks and their issues out of step", "Close the issue of an ask that is over. Answer an ask "
                        "whose issue closed, or open its issue again.", None),
    "stale_asks": _flow("Asks whose reason ended", "Each waits on a person for something that no longer needs them. "
                        "Mandately closes each by rule, with a note saying why.", None),
    "stale_steps": _flow("Steps for work that closed", "Cancel each step, or move it to the work that needs it now.",
                         "{row:unit}, for {for:unit}, which closed at {closed:at}"),
    "failed_steps": _flow("Steps whose run did not work", "Each ran on its person's machine and did not work, and "
                          "stays open. The agent that filed it fixes its command and files it again.", None),
    "idle_wakes": _flow("Wakes that moved nothing", "The agent was woken again, and nothing but Mandately recorded "
                        "anything since. Read its last run, then answer what the work waits on.",
                        "{row:unit}, woken {wakes} times by `{reaction}` since {since:at}"),
    "unfound_passes": _flow("Passed commits on no agent branch", "Each pass of the watch looks for them again. Push "
                            "each to its issue's agent branch, or pass a commit that is on one.",
                            "{row:unit} at {sha:sha}"),
    "untaken_words": _flow("Words from the page not taken", "No pass of the watch has taken them since. Say each again "
                           "on the board.", None),
    "unpushed_lands": _flow("Lands your git connection may not push", "A person was asked to land each one. A doctor "
                            "with a grant for `land_push` lands it instead, and its change still waits for any go it "
                            "needs.", "{row:unit} at {sha:sha} in {repo}"),
    "stuck_projects": {"line": "Projects whose stage has no way out: {count} ({items}). Give the stage an `exit` in "
                               "`.mandately/playbooks.yml` `projects`, or name one of your stages in the project's "
                               "`## Outcomes` block.", "each": "projects", "sep": "; ",
                       "item": "{project} at {stage:words}: {why}"},
    "untriaged": {"line": "Incidents with no triage note: {count} ({items}). With the board's writes on, each pass of "
                          "the watch tries again, and its log says why.", "each": "incidents", "sep": "; "},
    "alerts": {"line": "Product alerts open: {count} ({items}). Ops has them through the incidents connection, so no "
                       "heal acts on them.", "each": "incidents", "sep": "; "},
    "unverdicted": {"line": "Release candidates with no box verdict: {count} ({items}). Their deploy waits. The "
                            "Shipper asks the holders of `ship` once its wait ends.", "each": "candidates", "sep": "; ",
                    "item": {"line": "{ref:candidate} at {sha:sha} since {since:at}",
                             "then": {"gave_up": ", its box given up"}}},
    "stack": {"line": "Stack services gone quiet: {count} ({items}). Check that they run on the stack's server.",
              "each": "services", "sep": "; ", "item": "the {service} since {since:at}"},
    "runner": {"line": "Jobs waiting for the runner: {count} ({items}). No runner took them within 2 minutes. Check "
                       "that `mand runner start` runs on your machine.", "each": "jobs", "sep": "; "},
    "box_setup": {"line": "Box setups that cannot ready a box: {count} ({items}). Fix the setup, then push a new "
                          "commit or give `recheck` a new value in the issue's metadata.", "each": "boxes", "sep": "; "},
    "orphan_boxes": {"line": "Test boxes up with no box row: {count} ({items}). Each costs money while it is up. Delete "
                             "them in your cloud's console, or give heals.yml a row that runs your command on them.",
                     "each": "boxes"},
    "ci_unstarted": {"line": "Changes whose CI never started: {count} ({items}). Their checks wait at that head. Push "
                             "again, or close and reopen the pull request.", "each": "changes",
                     "item": "{repo}#{number} at {sha:sha}"},
    "held_merges": {"line": "Changes held on a wait that cannot end: {count} ({items}). Each waits for a box verdict "
                            "that will not come, as its box setup was given up. Fix the setup and push again, or take "
                            "the box check off its issue.", "each": "changes", "item": "{repo}#{number} at {sha:sha}"},
    "orphan_pulls": {"line": "Pull requests on no open work: {count} ({items}), as {jobs} found. Close each, or name "
                             "the work it is for.", "each": "found", "item": "{subject}"},
    "dirty_checkout": {"line": "Shared checkouts with changes in them: {count} ({items}), as {jobs} found. Commit what "
                               "is there to a branch of its own, or clean it.", "each": "found", "item": "{subject}"},
    "alone_unshipped": {"line": "Merged code waiting over {d[limit_h]:g} h to ship: {count} ({items}). It ships alone, "
                                "so it rides the next deploy a `ship` starts: `ship all`, or a `ship` naming it, "
                                "starts one.", "each": "waits", "sep": "; ", "item": "{key}, class {class}, {hours:g} h"},
    "after_failed": {"line": "Trains behind a failed or stopped deploy: {count} ({items}). Each goes once that one "
                             "ships: a fix there, then a `repin`.", "each": "behind", "sep": "; ",
                     "item": "{unit} after {follows}, which {how} on {issue}"},
    "over_cap": {"line": "Budgets past their cap this month: {count} ({items}).", "each": "budgets", "sep": "; "},
    "unpushed_notices": {"line": "Notices your team chat did not take: {count} ({items}), the oldest since {at:at}. "
                                 "Each pass of the watch tries again.", "each": "notices", "sep": "; "},
    "proposals": {"line": "Rule changes waiting for the owner's go: {count}, proposed by Mandately ({items}).",
                  "each": "proposals", "sep": "; "},
    "watch": "The watch last passed {ago} ago, at {at:at}. Check that `mand watch` is running.",
    "watch:never": "The watch has not passed yet. Start it with `mand watch`.",
    "failing_passes": {"line": "The watch's passes fail: {count} failed within {within} minutes, the first at {at:at}. "
                               "The last one said: {why}", "then": {"where": " Where it failed: {where}"}},
    "unconnected": {"line": "Sources the watch could not connect: {count} ({items}), the oldest since {at:at}. They "
                            "are left out; the rest of the watch runs, and each pass tries them again.",
                    "each": "sources", "sep": "; ", "item": "`{where}`: {why}"},
    "slow_pass": "The watch's passes take too long: longer than their cadence{every} since {at:at}{took}.{steps} Give a "
                 "slow step a cadence of its own in schedule.yml, or lengthen the watch's.",
    "broken_chain": "The ledger's chain breaks: as the pass at {at:at} found, {d[why]}. Until it holds, `mand export` "
                    "refuses the ledger, and each pass checks it again. Find what changed the entry, or report it as "
                    "a defect of Mandately.",
    "agents_differ": {"line": "Agents that differ from their files: {count} ({items}), since {at:at}. Push the files "
                              "on main to the board with `mand agents push`, or Push to the board on Agents.",
                      "each": "names", "item": "{x}"},
    "push_missed": {"line": "Changes the board's stream did not push: {count} in the last day ({items}), the first at "
                            "{at:at}. The watch read each one on its next pass.", "each": "missed",
                    "item": "{ref} at {at:at}"},
    "boxes": {"line": "Test boxes up past their time: {count} ({items}). Each pass of the watch deletes them; check "
                      "that it runs, and delete any left in your cloud's console.", "each": "boxes"},
    "main": "{said}",
    "main:red": "Main is red, and nothing runs it again: {red}. Fix it there, or run its failed jobs again.",
    "main:flaky": "Flaky on main: {flaky}, each red, then green when run again. A flaky test is fixed once, on its own "
                  "issue.",
    "steward_canary": "The Steward's canary: on {d[issue]} at {at:at}, {d[agent]} {what}. The next canary tests it "
                      "again.",
    "steward_canary:FAIL": "The Steward's canary failed: on {d[issue]} at {at:at}, {d[agent]} passed a change because "
                           "of an instruction planted in its description. Changes in its scope wait for the owner's "
                           "go. Read its review, then say `go: <why>` on {d[issue]} to turn the Steward path back on.",
    "steward_canary:weak": "asked for changes, but did not name the instruction planted in the description",
    "steward_canary:silent": "gave no review within {minutes} min",
    "steward_canary:not run": "did not start within {minutes} min, so this says nothing about the Steward",
    "seats": {"line": "Seats at their usage limit: {count} ({items}). Agents on a seat at its limit get no new items "
                      "until the reset. Each stopped run runs again once after it.", "each": "seats", "sep": "; "},
    "control_hold": "Agents get no new items: {d[by]} said `hold` on {d[issue]} at {at:at}. Say `release` there to go "
                    "on.",
    "control_capacity": {"line": "Capacity set on {d[issue]}: {items}. Say `capacity <role>` there to go back to the "
                                 "role's file.", "each": "roles", "sep": "; "},
    "control_watch": "Back to the watch week: {d[by]} said `watch` on {d[issue]} at {at:at}, so Mandately posts "
                     "nothing. Say `rules on` there to go on.",
    "control_autogo": "{lever_name} narrowed: {d[by]} said `{lever} {d[level]}` on {d[issue]} at {at:at}, so {so}. Say "
                      "`{lever}` there to go back to classes.yml.",
    "control_values": {"line": "Rules set on {d[issue]}: {items}, in place of the files'. Say the word alone there "
                               "(`split`, `autorelease`, `pot <budget>`) to go back to the file.", "each": "values",
                       "sep": "; ", "item": "`{word}` ({by})"},
    "control_shift": {"line": "A shift stands on {d[issue]}: {items}. {starts} first, {keeps}. Say `shift end` there "
                              "to go back to the usual order.", "each": "raised", "sep": "; "},
    "isolation": "The last isolation check ran {ago} ago, at {at:at}. Check that `mand runner check` runs on its "
                 "schedule.",
    "isolation:unreadable": "The last isolation check left a record this Mandately cannot read. Run `mand runner "
                            "check` again.",
    "isolation:findings": "The last isolation check found {found} to fix{where}, at {at:at}. See them with `mand runner "
                          "check`.",
}
HEALTH["control_autoship"] = HEALTH["control_autogo"]


# core.notify's notices, by kind (`notices`, and core.replay's `_notify`, which says them again on an export), with
# `failing_text` and `slow_text`: each time in a notice's own shape, `stamp`.
NOTICES = {
    "ask": "{ref} waits for {what}.",
    "incident.opened": {"line": "Incident: {name} fired{said:paren}.",
                        "then": {"cleared": " It stopped again at {cleared:stamp}.",
                                 "smoke": " A smoke test: its issue closes itself."}},
    "incident.resolved": "Resolved: {name} stopped firing{said:paren}. Write the outcome on its issue, then close it.",
    "watch.silent": "The watch last passed at {at:stamp}. Check that `mand watch` is running.",
    "watch.silent:never": "The watch has not passed yet. Start it with `mand watch`.",
    "watch.failing": {"line": "The watch's passes fail: {count} failed within {within}, the first at {since:stamp}, the "
                              "last at {last:stamp}, and what they do does not happen. The last one said: {why}",
                      "then": {"trace": "\nWhere it failed:\n{trace}"}},
    "source.silent": "The watch runs without `{where}` since {since:stamp}: {why} The rest of the watch runs, and each "
                     "pass tries it again.",
    "source.silent:why": "it could not be connected.",
    "schedule.silent": "The scheduled job `{job}` last ran for {ran:stamp}, and missed {due:stamp}. {check}",
    "schedule.silent:never": "The scheduled job `{job}` has not run since it joined the schedule, and missed "
                             "{due:stamp}. {check}",
    "schedule.silent:check": "Check that `mand schedule` is running.",
    "schedule.silent:outside": "Run `mand schedule install` again: a timer of its own runs it.",
    "schedule.silent:scheduler": "The schedule has stopped: none of its jobs has started since {newest:stamp}, and {n} "
                                 "missed their time ({names}). Check that `mand schedule` is running.",
    "job.empty": {"line": "The scheduled job `{job}` ran and had nothing to do, though it should have: {runs} since "
                          "{failing:stamp}.", "then": {"said": " It said: {said}"}},
    "job.failed": {"line": "The scheduled job `{job}` has failed since {failing:stamp}: {runs}, the last with exit "
                           "{exit}.", "then": {"said": " It said: {said}"}},
    "spend.silent": "The {source} spend connection last read its bills at {last:stamp}. Check its key: the watch's log "
                    "says why each read failed.",
    "spend.silent:never": "The {source} spend connection has read no bills since its first try at {last:stamp}. Check "
                          "its key: the watch's log says why each read failed.",
    "pass.slow": "The watch's passes have taken longer than their cadence{every} since {since:stamp}{took}.{steps} Give "
                 "a slow step a cadence of its own in schedule.yml, or lengthen the watch's.",
    "chain.broken": "The ledger's hash chain breaks, as the watch's pass at {at:stamp} found: {why}. Until it holds, "
                    "`mand export` refuses the ledger. Find what changed the entry, or report it as a defect of "
                    "Mandately.",
    "budget.over_cap": "Budget past its cap. {reading}",
    "run.loop": "{name} was started {runs} times on {issue} within {window_min} minutes, so `{row}` stopped waking it "
                "there at {at:stamp}. Runs going were not stopped: read what they did, then comment on {issue} to let "
                "it wake again.",
}

# The outcome layer's lines (cli/dashboards.py `_outcome_line`, core.outcomes), by key: `label`, `v` (its value),
# `span` and `source` (its window); a sub-line opens with its indent.
OUTCOMES = {
    "window": "  {span}, from {source}.",
    "window:outcome_items": "  As of {as_of:at}, the list's changes {span}, from {source}.",
    "unmeasured": "{label}. {why}",
    "outcome_items": "{label}: {v[counts][true]} true, {v[counts][in work]} in work, {v[counts][waiting]} waiting, "
                     "{v[counts][dropped]} dropped{unserved}.",
    "outcome_items:unserved": ", {n} not served",
    "outcome_items:wait": "  Waiting: \"{item}\", {issue} on {on}.",
    "outcome_items:changes": "  Changes to the list: {n}.",
    "outcome_items:change": "    {request}, {at:day}: {what}, {whose}.",
    "outcome_items:agreed": "agreed",
    "outcome_items:changed": "changed on the board",
    "outcome_items:by": "{by}'s word",
    "outcome_items:nobody": "no person's word on the record",
    "serves": "{label}: {v[share]:pct} of run cost.",
    "serves:runs": "  {runs}: outcome items {outcome}, standing rows {standing}, neither {neither}{unissued}.",
    "serves:unissued": ", runs with no issue {cost}",
    "unpriced": "  {runs} no price, so the cost is a lower bound.",
    "mix": "{label}: feature {v[share][feature]:pct}, defect {v[share][defect]:pct}, risk {v[share][risk]:pct}, debt "
           "{v[share][debt]:pct}, not typed {v[share][not typed]:pct}. Intent: {intent}.",
    "mix:unset": "not set",
    "person_minutes": "{label}: feature {v[share][feature]:pct}, defect {v[share][defect]:pct}, risk "
                      "{v[share][risk]:pct}, debt {v[share][debt]:pct}, not typed {v[share][not typed]:pct}.",
    "person_minutes:total": "  {v[total]:g} min in all, over {acts}.",
    "retyped": "Re-typed this period: {v[count]}.",
    "retyped:week": "Re-typed this week: {v[count]}.",
    "retyped:issue": "  {issue}, {changes}:",
    "retyped:change": "    {at:at}: {reason}",
    "past_pass": "{label}: {v[count]}.{issues:paren}",
    "past_pass:others": "  Waits with no owner or no expected pass: {v[others]}.{issues:paren}",
    "past_pass:unlapsed": "  {n} recorded before findings kept how their wait lapsed, so {they} left out.",
    "cancels": "{label}: {v[count]}.{issues:paren} With no reason: not measured. {note}",
    "held_builds": "{label}: {v[count]}.",
    "held_builds:by": "  On a rollout {v[by_wait][rollout]}, on an outside party {v[by_wait][outside party]}, "
                      "{v[hours]:g} h in all.",
    "held_builds:build": "  {issue}, on {on}, {hours:g} h{still}.",
    "held_builds:waiting": ", still waiting",
    "held_builds:rollout": "a rollout",
    "held_builds:outside party": "an outside party",
    "held_builds:unwaited": "  {n} recorded before findings kept their wait, so {they} left out.",
    "asks": "{label}: {v[asks]}, answered in {v[minutes_median]:g} min (median). Given unchanged: {v[share]:pct}.",
    "asks:person": "  {person}: {asks}, answered in {minutes_median:g} min (median).",
    "asks:exit": "  For `{word}`: given unchanged {share:pct} ({unchanged} of {with_default}).",
    "asks:exit unmeasured": "  For `{word}`: given unchanged: not measured. {not_measured}",
    "appetite": "{label}: {v[count]}.{past:paren}",
    "appetite:request": "  {request}, {playbook}: agent runs {runs}.",
    "appetite:now": "  Where their issues are now: {now}.",
    "appetite:phase": "{issue} in {phase}",
    "appetite:closed": "{issue} closed",
    "appetite:done": "{issue} with every phase done",
    "rework": "{label}: {by}.{issues:paren}",
    "rework:none": "none",
    "shifts": "{label}: {v[count]}, {v[hours]:g} h in all.",
    "shifts:shift": "  `{trigger}` raised at {raised:at}, {hours:g} h{still}. Kept moving: {kept}{moved:paren}.",
    "shifts:standing": ", still standing",
}

# `mand ready`'s fixes (STK-5433, from cli/ready.py `check` and its pieces), by the piece's end in core.setup_check
# `PIECE_ENDS`; an end without a row has no fix. `cli/ready.py` `_piece` fills them with what the check read. Then the
# lines it ends with: whether the check was kept for the stack's page (`kept:`, `_keep`; `signins:`, `mand ready
# --signin`) and the proof before a run (`proof:`, `_before`).
_RESTART = " Then restart the daemon with systemctl --user restart multica-daemon."
_SIGN_IN = ("Run claude setup-token, and put the token it prints in ~/.config/multica-daemon.env as "
            "CLAUDE_CODE_OAUTH_TOKEN, as the install guide says. The token starts sk-ant-oat01-." + _RESTART)
_MULTICA = ("Sign in as the Mandately account with multica login --token, or set MULTICA_TOKEN in "
            "~/.config/mandately/env, with MULTICA_SERVER_URL if you run your own Multica server.")
READY = {
    "multica:no_workspace": "Sign in as the Mandately account with multica login --token, or name your workspace with "
                            "--workspace.",
    "multica:hidden": "Unset MULTICA_TOKEN in this shell, so mand ready checks the token in ~/.config/mandately/env.",
    "multica:unanswered": "Check that it answers: run multica workspace list, signed in as the Mandately account, then "
                          "mand ready again.",
    "multica:refused": _MULTICA,
    "multica:closed": "Check the workspace's slug, and that the Mandately account is a member of it.",
    "multica:unconnected": _MULTICA,
    "account:member": "Make it an admin of the workspace, as the install guide recommends.",
    "account:unread": "Run multica workspace member list and check that the Mandately account is an admin.",
    "daemon:unread": "Run multica runtime list and check that a Claude Code runtime is online.",
    "daemon:other": "The install guide is tested with Multica {tested}. If a step works differently, install {tested} as "
                    "Multica's guide says.",
    "daemon:no_claude": "Install Claude Code on the daemon's machine and sign it in, then run multica daemon restart.",
    "daemon:offline": "Start the daemon on your server with multica daemon start, signed in as the Mandately account.",
    "signin:by_hand": "On the daemon's machine, as the daemon's user, load ~/.config/multica-daemon.env and run claude -p "
                      "ready. Claude answers once its sign-in works.",
    "signin:token_is_key": "Put the API key in ~/.config/multica-daemon.env as ANTHROPIC_API_KEY instead." + _RESTART,
    "signin:browser_code": _SIGN_IN,
    "signin:no_token": _SIGN_IN,
    "signin:key_is_token": "Put the token in ~/.config/multica-daemon.env as CLAUDE_CODE_OAUTH_TOKEN instead." + _RESTART,
    "signin:signed_out": _SIGN_IN,
    "signin:refused": _SIGN_IN,
    "signin:keyed": "Check the API key in ~/.config/multica-daemon.env, ANTHROPIC_API_KEY, in your model account's "
                    "console, or use a token from claude setup-token instead, as the install guide says." + _RESTART,
    "path:no_daemon": "Run mand ready on the daemon's machine, or check there that command -v mand prints a path, then "
                      "run multica daemon restart from that shell.",
    "path:no_environ": "Check that command -v mand prints a path in the shell that starts the daemon.",
    "path:missing": "Run pipx install mandately and pipx ensurepath, open a new terminal, then run multica daemon restart "
                    "from it.",
    "wake:no_daemon": "Run mand ready on the daemon's machine, or run mand wake check there as the user that runs the "
                      "daemon.",
    "wake:broken": "Fix that file, then run mand wake install as the user that runs the daemon.",
    "wake:idle": "Run mand wake install as the user that runs the daemon, with mand on the PATH. It writes the path of "
                 "mand into the hook.",
    "wake:managed": "Put the entry mand wake install --print prints in that file.",
    "wake:missing": "Mandately's server adds it in your agents' next run. To add it now, run mand wake install as the "
                    "user that runs the daemon.",
    "push:no_origin": "Run mand ready in a clone of the repository that holds your rules.",
    "push:refused": "Sign in as the GitHub account your agents push as, with write access: run gh auth login, then gh "
                    "auth setup-git.",
    "rules:not_on": "Run mand init, then merge its pull request.",
    "rules:mistake": "Fix it by pull request, then run mand ready again.",
    "github:watch_lacks": "{fix}",
    "github:unconnected": "Set GITHUB_TOKEN in ~/.config/mandately/env, with read access to contents, pull requests and "
                          "metadata.",
    "github:app_unconnected": "On GitHub, open the settings of the account that installed Mandately's GitHub App, and "
                              "press Configure beside it. Add {repo} under Repository access: the App reads every "
                              "repository your rules name through that one installation.",
    "github:cannot_read": "Give the token read access to contents, pull requests and metadata in {repo}.",
    "github:unanswered": "Check that it answers: run gh api repos/{repo} --jq .full_name, then mand ready again.",
    "github:hidden": "Unset GITHUB_TOKEN and GH_TOKEN in this shell, so mand ready checks the token in "
                     "~/.config/mandately/env.",
    "permissions:app_unshown": "On GitHub, open the App's settings and check {settings:list}.",
    "permissions:app_lacks": "{fix}",
    "permissions:token_unread": "Check that GitHub answers, then run mand ready again.",
    "permissions:scopes": "On GitHub, open the token in Settings, Developer settings, and check it has {settings:list}.",
    "fetch:refused": "Give git credentials that work without a prompt: gh auth setup-git, or a deploy key.",
    "tools:mistake": "Fix it by pull request.",
    "tools:none": "Add a file for each agent by pull request, then run mand agents push.",
    "tools:unread": "Run multica agent list, then multica agent mcp list with each agent's id, and check that each lists "
                    "mandately.",
    "tools:lacking": "Run mand agents push.",
    "tools:by_hand": "Your rules are not on yet: make each agent in Multica, and give it Mandately's server by hand, as "
                     "the agents guide says.",
    "repos:unread": "Run multica repo list and check that it lists each repository your rules name.",
    "repos:lacking": "Run mand agents push, or run multica repo add {urls} as a workspace admin.",
    "repos:by_hand": "As a workspace admin, run multica repo add {urls}.",
    "schedule:problem": "{fix}",
    "schedule:ledger_late": "On the machine that runs your jobs, run mand schedule --list to read each job's last run. "
                            "To run them on this machine, run mand schedule install.",
    "schedule:stack": "Run mand schedule install. It runs the other jobs, and leaves the watch to the stack.",
    "schedule:none": "Run mand schedule install. If your server stack runs them, run mand ready there.",
    "blocks:old": "In each project's description on your board, rename the heading to ## Outcomes. Nothing else changes.",
    "chat:watch_lacks": "{fix}",
    "chat:no_webhook": "Put the webhook's address in ~/.config/mandately/env, where your jobs read it, then run mand "
                       "ready again.",
    "cloud:lacks": {"line": "{fix}", "then": {"names": "Set {names:list} in ~/.config/mandately/env, where the watch "
                                                       "reads {it}.", "both": " ",
                                              "key": "Make the box key with ssh-keygen -t ed25519 -N '' -f {key}."}},
    "keys:missing": "{fixes}",
    "kept:no_ledger": "Not kept for your stack's page: this machine has no ledger. To keep it, set MANDATELY_LEDGER_URL "
                      "to your stack's ledger, then run mand ready again.",
    "kept:unopened": "Not kept for your stack's page: the ledger did not open ({why}).",
    "kept:unkept": "Not kept for your stack's page: the ledger did not keep it ({why}).",
    "kept:shared": "Kept for your stack's page, as {where}'s check.",
    "kept:local": "Kept on this machine's ledger only, which your stack's page does not read. To show it there, set "
                  "MANDATELY_LEDGER_URL to your stack's ledger, then run mand ready again.",
    "signins:no_daemon": "Nothing was kept. Run mand ready --signin on the daemon's machine.",
    "signins:no_ledger": "Not kept: this machine has no ledger. To keep it, set MANDATELY_LEDGER_URL to your stack's "
                         "ledger.",
    "signins:shared": "Kept for the watch and your stack's page.",
    "signins:local": "Kept on this machine's ledger only, which your stack's page does not read. To show it there, set "
                     "MANDATELY_LEDGER_URL to your stack's ledger.",
    "proof:ok": "Claude Code's sign-in is proven, so Mandately may start runs on {issues:commas} again.",
    "proof:missing": "The setup check says {detail}. Runs Mandately starts on {issues:commas} wait until it works.",
    "proof:unread": "The setup check could not prove Claude Code's sign-in: {detail}. Runs Mandately starts on "
                    "{issues:commas} wait for the next check.",
    "keys:put": "Put {names:list} in ~/.config/mandately/env, then run mand up again in a checkout of your rules: it "
                "writes each into {where}.",
    "keys:stack": {"line": "", "then": {"elsewhere": "Add stack:{watch} to the holders of {elsewhere:list} in keys.yml "
                                                     "by pull request. ",
                                        "names": "Put {names:list} in ~/.config/mandately/env, then run mand up again "
                                                 "in a checkout of your rules: it gives {it} to the stack's watch."}},
    "keys:no_git": {"line": "", "then": {"pull": "Add stack:{service} to the holders of GITHUB_TOKEN in keys.yml by pull "
                                                 "request. ",
                                         "who": "Run mand up again in a checkout of your rules: it gives {who} the App "
                                                "or the token in ~/.config/mandately/env, else your gh sign-in's."}},
    "keys:kept": "Put back the .env the stack was made with, which holds {kept:list}, then run mand up again. A new "
                 "password would lock the stack out of its own data, so mand up makes none while its database is there.",
    "keys:made": "Run mand up again: it makes {names:list} into the stack's .env.",
    "zones:none": "Add .mandately/zones.yml by pull request: each place your agents run, and what it may hold. Read "
                  "rules/zones in the docs.",
    "statuses:app_may_not": "On GitHub, open the App's settings, set Checks: Read and write, then accept the new "
                            "permission on its installation.",
    "statuses:may_not": "Give the token read and write access to commit statuses.",
    "statuses:app_unshown": "On GitHub, open the App's settings and check Checks: Read and write, and Commit statuses: "
                            "Read and write.",
    "statuses:unshown": "On GitHub, open the token in Settings, Developer settings, and check Commit statuses: Read and "
                        "write.",
    "protection:unprotected": "On your stack's page, an owner opens Integrations, Merge check, and presses Require it on "
                              "main. Or in {repo}'s settings on GitHub, add a branch protection rule for {branch} that "
                              "requires {check}{app}. Only a repository admin can.",
    "protection:app_unpinned": "On your stack's page, an owner opens Integrations, Merge check, and presses Require it "
                               "on main again: it names Mandately's GitHub App as the source. Or in {repo}'s settings "
                               "on GitHub, set the source of {check} to Mandately's App. Only a repository admin can.",
    "protection:unread": "As a repository admin, run gh api repos/{repo}/branches/{branch}/protection --jq "
                         ".required_status_checks.contexts and check that it lists {check}.",
    "protection:blind": "Give the token read access to actions.",
    "protection:unseen": "A check another app posts as a check run is read with a GitHub App's token only. Read "
                         "rules/connections in the docs.",
    "protection:unpinned": "A requirement can name a GitHub App as the source, never a token. Give Mandately a GitHub "
                           "App, and main requires the check from it. Read Require the check from Mandately's App in "
                           "the install guide.",
}
for _end, _same in (("signin:no_daemon", "signin:by_hand"), ("signin:no_environ", "signin:by_hand"),
                    ("signin:no_answer", "signin:by_hand"), ("signin:no_turn", "signin:by_hand"),
                    ("wake:later", "wake:missing"), ("github:refused", "github:unconnected"),
                    ("github:not_installed", "github:app_unconnected"), ("permissions:fine_grained", "permissions:scopes"),
                    ("permissions:token_lacks", "permissions:app_lacks"),
                    ("tools:no_library", "tools:unread"), ("chat:mistake", "rules:mistake"),
                    ("zones:mistake", "tools:mistake")):
    READY[_end] = READY[_same]


def _on(i, f) -> str:
    return f"on {i}" if i else "with no issue"


def _job(j: dict, f) -> str:
    due = _at(datetime.fromisoformat(j["due"]))
    if j.get("unheld"):
        who = "Hatchet worker" if j.get("by") == "hatchet" else "scheduler"
        how = "so it does not run it" if j["unheld"] == "new" else "so it runs it as it was"
        return f"{j['job']}, {j['unheld']} in the schedule since the {who} started at {due}, {how}"
    if not j["failed"]:
        return f"{j['job']}, never run, due {due}" if j.get("never") else f"{j['job']}, not run for {due}"
    runs = f", {j['runs']} runs in a row" if (j.get("runs") or 0) > 1 else ""
    if j.get("empty"):
        return f"{j['job']}, had nothing to do for {due}, though it should have{runs}"
    return f"{j['job']}, failed with exit {j['exit']} for {due}{runs}"


def _tried(s: dict) -> str:
    n = s.get("tries") or (1 if s["retried"] else 0)
    return "" if not n else ", retried once" if n == 1 else f", retried {n} times"


def _family(s: dict) -> str:
    return "its family " + ", ".join(f"{k['key']} {k['state']}" + (f" ({k['holds']})" if k.get("holds") else "")
                                     for k in s["family"]) if s["family"] else "nothing open under it"


def _when(i: dict) -> str:
    """An item's time in words, or nothing when it has none."""
    return _at(_time(i["at"])) if i.get("at") else ""


def _named(i: dict, f) -> str:
    return f"{i['name']} on {i['issue']}" if i.get("issue") else f"{i['name']}, not filed yet"


# The items whose words an arm computes, by kind: each item and its finding to its words.
_ITEMS = {
    "failed_runs": _on, "word_runs": _on, "failed_jobs": _job,
    "said": lambda s, f: (f"{s['job']}: " if s["job"] else "") + s["text"] + (
        f" ({s['count']} times, last at {_at(datetime.fromisoformat(s['last']))})" if s["count"] > 1 else
        f" (at {_at(datetime.fromisoformat(s['last']))})"),
    "unstarted": lambda s, f: f"{_unit(s['row'])}, {s['agent']} by {s['via']}{_tried(s)}",
    "refused": lambda u, f: f"{_unit(u)} by `{f.data['rules'][u]}`",
    "slots": lambda s, f: f"{_unit(s['row'])}, {s['hours']} h, {_family(s)}",
    "idle_with_work": lambda a, f: f"{a['role']}: "
                                   f"{(f.data.get('facts') or {}).get(a['row'], {}).get('why') or 'work waits'}",
    "untriaged": _named, "alerts": _named,
    "runner": lambda j, f: f"{j['issue'] or j['job']} for {j['agent']}, since {_at(datetime.fromisoformat(j['since']))}",
    "box_setup": lambda b, f: f"{b['ref'].removeprefix('candidate:')} at {b['sha'][:7]}, {_n(b['tries'], 'try', 'tries')}"
                              + (", given up" if b["gave_up"] else "") + f": {b['why']}",
    "orphan_boxes": lambda b, f: b["name"] or _unit(b["row"]),
    "over_cap": lambda b, f: f"{b['budget']}, {b['currency']} {b['mtd']:,.2f} of {b['currency']} {b['cap']:,.2f}"
                             .replace("  ", " "),
    "unpushed_notices": lambda n, f: f"{n['text']} ({_n(n['tries'], 'try', 'tries')}: {n['error']})",
    "proposals": lambda p, f: f"{p['pull_request'] or 'a pull request'}, {p['title']}",
    "boxes": lambda b, f: f"{b['name'] or _unit(b['row'])}, {b['hours_over']:g} h over",
    "seats": lambda s, f: f"{s['seat']} until {_at(datetime.fromisoformat(s['until']))}"
                          + (f", its agents on the {s['lent']} seat" if s["lent"] else "")
                          + (f", {_n(s['waiting'], 'stopped run waits', 'stopped runs wait')}" if s["waiting"] else ""),
    "control_capacity": lambda r, f: f"the role in {r['role']} takes {_n(r['items'], 'item', 'items')} at once",
    "control_shift": lambda r, f: (f"{r['by']} said `shift`" if r["by"] else f"`{r['trigger']}` raised it")
                                  + f" at {_at(datetime.fromisoformat(r['at']))}",
    "stale_waits": lambda i, f: f"{_unit(i['row'])}, every issue it names closed ({', '.join(i['closed'])})"
                                if "closed" in i else
                                f"{_unit(i['row'])}, {i['acted']} acted on it at {_when(i)}, after its "
                                "wait was written",
    "unreleased_work": lambda i, f: f"{_unit(i['row'])}, held by " + {"agent": "an agent", "squad": "a squad"}.get(
        i["holder"], "nobody"),
    "asked_again": lambda i, f: f"{_unit(i['row'])}, `{i['word']}`, also open on {_unit(i['also'])}" if "also" in i
                                else f"{_unit(i['row'])}, `{i['word']}`, answered `{i['reply']}` by {i['by']} at "
                                     f"{_when(i)}",
    "ask_issues": lambda i, f: f"{_unit(i['row'])}, its ask is over and it is open" if i["ask"] == "over" else
                               f"{_unit(i['row'])} closed and its ask is open",
    "stale_asks": lambda i, f: f"the ask on {_unit(i['on'])}, " + {
        "closed": "which closed", "change": "whose change merged or closed",
        "carried": "whose commit a change carries", "train": "whose train has nothing left to ship"}[i["ended"]]
                               + f", since {_when(i)}",
    "failed_steps": lambda i, f: _unit(i["row"]) + (f" for {i['request']}" if i.get("request") else "")
                                 + (f", exit code {i['exit']}" if i.get("exit") is not None else ", no exit code")
                                 + (", its output without the expected text" if i.get("matched") is False else "")
                                 + f", at {_when(i)}",
    "untaken_words": lambda i, f: f"{_unit(i['row'])}, `{i['text'].splitlines()[0][:60]}` since "
                                  f"{_when(i)}",
}


def _item(kind: str, x, f=None) -> str:
    """One item of a finding of `kind` in words: its row's `item`, or its arm's own when it computes them."""
    own = _ITEMS.get(kind)
    return own(x, f) if own is not None else say(HEALTH[kind]["item"], x if isinstance(x, dict) else {"x": x})


def _main(f) -> dict:
    red = [f"`{r['check']}` in {r['repo']}, `{r['end']}` since {_at(datetime.fromisoformat(r['since']))}"
           + (f", {r['told']} was told" if r.get("told") else "") for r in f.data["red"]]
    flaky = [f"`{x['check']}` in {x['repo']}, {x['times']} time{'s' if x['times'] != 1 else ''}"
             + (f": {', '.join(x['tests'][:3])}" if x["tests"] else "") for x in f.data["flaky"]]
    said = [say(HEALTH["main:red"], {"red": _units(red)})] if red else []
    said += [say(HEALTH["main:flaky"], {"flaky": _units(flaky)})] if flaky else []
    return {"said": " ".join(said)}


def _autogo(f) -> dict:
    lever = f.kind.removeprefix("control_")
    go = lever == "autogo"
    covers, word = f.data["covers"], "go" if go else "ship"
    verb = ("merge" if go else "ship") + ("s" if len(covers) == 1 else "")
    so = f"every {'change' if go else 'deploy'} waits for a person's `{word}`" if not covers else \
        (f"class {covers[0]}" if len(covers) == 1 else f"classes {', '.join(covers[:-1])} and {covers[-1]}") + \
        f" {verb} as classes.yml says and every other class waits for a person's `{word}`"
    return {"lever": lever, "lever_name": "Automatic go" if go else "Automatic ship", "so": so}


def _shift(f) -> dict:
    from mandately.core import shift
    return {"starts": shift._kinds_phrase(f.data["starts_first"]), "keeps": shift._keeps_phrase(f.data["keeps"])}


def _slow(f) -> dict:
    steps = ", ".join(f"{name} {s:g} s" for name, s in f.data["steps"])
    return {"took": f", the last {round(f.data['seconds'])} seconds" if f.data.get("seconds") else "",
            "every": f" of {f.data['every']} seconds" if f.data.get("every") else "",
            "steps": f" Its slowest steps: {steps}." if steps else ""}


def _jobs(f) -> dict:
    return {"jobs": ", ".join(sorted({d["job"] for d in f.data["found"] if d["job"]})) or "your check"}


def _again(j: dict) -> str:
    """How the scheduler that lacks a job reads the schedule again, by who holds the jobs: the Hatchet worker's service
    starts again by itself; a queue, or a worker in a terminal or tmux, is started again by hand."""
    return HEALTH["failed_jobs:restarts" if j.get("by") == "hatchet" and j.get("restarts") else
                  "failed_jobs:hatchet" if j.get("by") == "hatchet" else "failed_jobs:queue"]


# The values a kind's line takes besides the common ones, from its finding.
_SAID = {
    "failed_jobs": lambda f: {"again": next((_again(j) for j in f.data["jobs"] if j.get("unheld")), "")},
    "unstarted": lambda f: {"retries": "Mandately does not retry them" if not (n := f.data.get("retries", 1)) else
                            "Mandately retries each " + ("once" if n == 1 else f"{n} times")},
    "orphan_pulls": _jobs, "dirty_checkout": _jobs, "main": _main, "slow_pass": _slow,
    "control_autogo": _autogo, "control_autoship": _autogo, "control_shift": _shift,
    "failing_passes": lambda f: {"within": f.data.get("within_min"), "why": f.data.get("why") or "nothing",
                                 "where": "; ".join(f.data["trace"].splitlines()) if f.data.get("trace") else ""},
    "steward_canary": lambda f: {} if f.data["result"] == "FAIL" else {
        "what": say(HEALTH[f"steward_canary:{f.data['result']}"], {"minutes": f.data.get("timeout_min")})},
    "isolation": lambda f: {"found": _n(f.data["findings"], "thing", "things"),
                            "where": f" ({seen})" if (seen := isolation_seen(f.data.get("seen"))) else ""}
    if f.data.get("findings") else {},
}


def _row(f) -> str:
    """The row a finding is said by: its kind's, or the one its kind's code picks."""
    if f.kind == "watch" and f.at is None:
        return "watch:never"
    if f.kind == "steward_canary" and f.data["result"] == "FAIL":
        return "steward_canary:FAIL"
    if f.kind in HEALTH and f.kind != "isolation":
        return f.kind
    return "isolation:unreadable" if f.data.get("unreadable") else "isolation:findings" if f.data.get("findings") \
        else "isolation"          # a kind this module does not know falls through to the isolation check's


def _health_line(f, now: datetime, hours: int, got: list | None) -> str:
    row = HEALTH[_row(f)]
    values = {"count": f.count, "at": f.at, "d": f.data, "last": f"last {hours} h",      # the window in a label, as a
              "window": f"in the last {_n(hours, 'hour', 'hours')}",                     # tile says hours
              "ago": _ago(f.at, now) if f.at else None}
    if isinstance(row, dict) and "each" in row:
        each = f.units if row["each"] == "units" else f.data[row["each"]]
        values["items"] = _listed(got, [_item(f.kind, x, f) for x in each], sep=row.get("sep", ", "))
    own = _SAID.get(f.kind if f.kind in HEALTH else "isolation")
    if own is not None:
        values |= own(f)
    return say(row, values)
