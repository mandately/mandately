# SPDX-License-Identifier: BUSL-1.1
"""A step: one thing only a person can do, written on the board as an issue's `## Step` section.

    ## Step
    do: Upload the new APNs key to the dev box.
    run: op read "op://team/apns/key.p8" | ssh dev 'cat > ~/keys/apns.p8'
    expect: saved
    reply: done

`do` is the one thing (required). `run` is the command that does it on the person's own machine, reading its own
secret there, so no secret is ever written on the board. Each field is one line, as `parse` reads it, so the step tool
files only a `run` of one line that the shell can read (`unreadable`), the check the runner makes before it runs one: 5
of 143 steps in 30 days were filed with a command of several lines in backticks, read back as its first line with a
stray backtick, which no shell reads (STK-3996, STK-4434, STK-4437, STK-4485, STK-4837). `expect` is text its output
contains when it worked. `returns` names the files the command makes that its filer needs back, comma separated
(`returns`, at most MAX_RETURNS of MAX_RETURN_BYTES each): the step shows them before its person runs it, and after a
run that worked their runner attaches those files, and only those, to the request the step serves (`sends_back`). A
command never attaches a file itself (lifecycle.yml `step.refuse`): 4 of 160 steps did, so the person pressed Run on a
card that never said what left their machine (STK-4645, STK-4710, STK-4796, STK-4837). `reply`
is the word the person answers with to close it (`done` unless the step says otherwise). `action: yes` says the step
carries out the act an `action:` line of its work's consent names (`does_action`): only such a step, done, lets that
work close (core.closing `_action`, STK-5512). The person runner (`mand runner steps`) shows it, runs the command on
the person's yes, checks the output and posts the reply.

A reply typed on the board, with the command's output pasted under it, is checked the same way (`lacks`, STK-4126): on
a step with `expect`, the reply word closes it only when the reply holds the expected text, or is the runner's own reply
that its output held it (`MATCHED`). Else the board's connection gives `step.unmatched` (`UNMATCHED`) instead of
`step.closed`: the step stays open in its state, and intake says once on it what was missing (core.intake
`_unmatched`). STK-4048's `expect: buffer-daily` was taken as done on `installed` with output that never named it.

On the stack's page (the Inbox, STK-3110) the step's person answers it too, kept on the ledger as them:
- Done, on a step with no command: their reply word through the page's word path (core.words), which the watch's next
  pass reads as the `step.closed` the same reply on the board gives. A step with a command closes only from the runner:
  the page never runs a command.
- Run, on a step with a command, while their runner watches (`mand runner steps --watch`, `watching`): the mark
  `step:run:<key>` their runner takes as their `yes` (`ask_run`, STK-4844). The page holds no key and runs nothing.
  A Run stands RUN_LAPSE: one no runner took by then lapses, said on the step as a `ran` with why (`expire`), so a
  runner that comes back days later never runs it on an old yes; until then its person may take it back
  (`withdraw_run`).
  A Run the runner took is kept as `step:taken:<key>` (TAKEN, `take_run`) while its command runs, seen again on each
  of the runner's looks (`keep_running`), so the page says it is running instead of offering Run as if nobody had
  pressed it (STK-5034's ran 10 minutes, 2026-12-06); one its runner stopped seeing says so, and Run is offered again.
  What the runner did lands as the mark `step:ran:<key>` (`ran`: ran and replied, failed, not run and why), which the
  page shows on the step at once and for RAN_KEEP after (`replies`); the step closes on the watch's next pass, from
  the reply the runner posted on the board, as any reply closes it. A run that did not work (`worked`) is kept apart
  as `step:failed:<key>` (FAILED) until a run of it works or it closes: core.health's `failed_steps` reads it while the
  step's command is the one that ran, so the agent that filed the step is woken to fix its command (heals.yml
  `failed_steps`), past RAN_KEEP and a new Run. Neither mark holds any of the output, not even scrubbed: it never
  leaves the person's machine, and whoever wants to see why runs the command again (the owner's decision of
  2026-12-06). Until 2026-12-06 nothing acted on a failed run: STK-4909's (exit 1)
  waited on its person's Inbox, and STK-4984's command wrote its note to a `mktemp` file the board's command line
  refused, and a trailing `; rm -f` made it exit 0. The step tool now refuses those shapes as it files a step
  (lifecycle.yml `step.refuse`, `refused`).
- Not now (`not_now`): the step leaves their Inbox until a time they choose. It is a mark on the ledger,
  `ui:step:later:<key>`, and a `step.not_now` transition on the step's row in the state it is in, so its wait goes on
  and its `timeout_h` still counts (core.timeouts reads only a move into a state). The watch drops the mark once its
  time has come or the step has closed (`expire`).

On the board, every ask says "reply here", so a step's ask posted on its own ask issue (core.reactions' `step.blocks`
row, core.asks `on_child`) is answered there too: the step's reply word, or `failed`, said by the step's own person on
an ask issue under the step is its answer exactly as if said on the step, the same rights and the same record
(`on_ask`, core.engine `apply`: one `step.closed` on the step's row under the comment's own event id, as the board's
connection gives for a reply on the step, adapters.multica `_step_events`). The ask then closes with its step
(core.asks `closed_with_work`).
"""
from __future__ import annotations

import hashlib
import html
import json
import re
import shutil
import subprocess
from collections.abc import Collection
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from mandately.core.events import Event
from mandately.core.ledger import VIA, Ledger, Row, Transition
from mandately.core.lines import and_list
from mandately.core.policy import PolicySet

KEYS = {"do": "what", "run": "command", "expect": "expected", "returns": "returns", "reply": "reply",
        "action": "action"}
UNMATCHED = "step.unmatched"    # the reply word, without the text `expect` names: data step_id, request, reply, expected
PERSON = "step.person"          # its person set on the board after it was filed: data as `step.opened`'s; the
#                                 step stays where it is, and its row names them (core.engine, STK-5344)
MATCHED = "its output contained the expected text"     # the runner's reply says it (runner/person.py `reply`)
ESCAPE = re.compile(r"\\([\\`*_{}\[\]()#+\-.!|<>~])")      # what a board's editor adds before a markdown character
EMPHASIS = re.compile(r"(?<!\w)[*_~]+|[*_~]+(?!\w)")      # bold, italic or struck out around a word, never in one
LEAD = 8                        # the characters before an expected text that tell the pasted command from its output
MAX_RETURNS, MAX_RETURN_BYTES = 8, 10_000_000       # the files a step sends back (`returns`), and each one's size


@dataclass(frozen=True)
class Step:
    what: str
    command: str | None = None
    expected: str | None = None
    reply: str = "done"
    returns: str | None = None
    action: str | None = None


def _value(raw: str) -> str:
    """A field as written: a value in backticks is a code span, which takes no escape in markdown, so it is read as it
    stands and a backslash in it is the command's own (jq's `\\(`, grep's `\\|`); plain text without the escapes the
    board's editor adds (`ESCAPE`), then without backticks around it. Until STK-4911 every value lost them: its check
    `--jq '"doctor can push: \\(.permissions.push)"'` printed its own jq text and could never show `doctor can push:
    true`. 7 of 147 `run` lines on the board held a backslash in backticks, each the command's own."""
    v = raw.strip()
    if len(v) >= 2 and v[0] == v[-1] == "`":
        return v[1:-1].strip()
    v = ESCAPE.sub(r"\1", v)
    if len(v) >= 2 and v[0] == v[-1] == "`":
        v = v[1:-1].strip()
    return v


def parse(text: str | None) -> Step | None:
    """The step in a `## Step` section's lines; None when it has no `do`."""
    fields: dict[str, str] = {}
    for line in (text or "").splitlines():
        key, sep, rest = line.strip().lstrip("-* ").partition(":")
        name = KEYS.get(_value(key).lower())
        if sep and name and name not in fields and _value(rest):
            fields[name] = _value(rest)
    if "what" not in fields:
        return None
    return Step(**fields)


def does_action(row: Row) -> bool:
    """Does the step on `row` say it carries out its work's action (its `action` field, `yes`)? Any other step, a dry
    run or a setup step before the act included, does not: STK-5494, the dry run that blocked STK-5373, was done after
    its merge, and the publish its consent named was still to come."""
    return str(row.data.get("action") or "").strip().lower() in ("yes", "true")


def returned(raw: str | None) -> list[str]:
    """The files a step's `returns` names, as written, in order: paths, comma separated, each relative to the folder its
    command runs in (the runner's checkout) unless it starts with `/` or `~`."""
    return list(dict.fromkeys(p.strip() for p in str(raw or "").split(",") if p.strip()))


def sends_back(returns: str | None, request: str | None, key: str) -> str | None:
    """What a step's card and its runner say before it runs, when its `returns` names files: which files leave the
    person's machine and where they go. None when it names none."""
    files = returned(returns)
    if not files:
        return None
    return f"After a run that worked, your runner attaches {named(files)} to {request or key}. Nothing else it makes " \
           "or prints leaves your machine."


def named(files: Collection[str]) -> str:
    """Files by name, as code, in a sentence: `a`, `b` and `c`."""
    return and_list(f"`{f}`" for f in files)


def conditioned(what: str, rows) -> str | None:
    """Why the step tool refuses a `do` that opens with a condition when the step names no `after` and no day: the
    `why` of the first row of lifecycle.yml `step.conditions` (core.policy `step_conditions`, each a compiled pattern
    and its why) whose pattern `what` holds, else None. 39 of 228 steps filed from 2026-11-11 opened with "After" or
    "Once": each reached its person when filed, its due time running, before what it waited for (STK-5655)."""
    return next((why for pattern, why in rows if pattern.search(what)), None)


def refused(command: str, rows) -> str | None:
    """Why the step tool refuses to file `command`: the `why` of the first row of lifecycle.yml `step.refuse` (core.policy
    `step_refuse`, each a compiled pattern and its why) whose pattern it holds, else None. Each says what to write
    instead: STK-4984's command handed the board's command line a file outside the folder it ran in, which it refuses,
    and a trailing `; rm -f` made the whole command exit 0."""
    return next((why for pattern, why in rows if pattern.search(command)), None)


def unreadable(command: str) -> str | None:
    """Why the shell cannot read `command` (`bash -n`, else `sh -n`, which run nothing), or None when it reads: the
    check the step tool makes before it files a step and the runner before it runs one (runner/person.py)."""
    shell_ = shutil.which("bash") or shutil.which("sh") or "/bin/sh"
    r = subprocess.run([shell_, "-n", "-c", command], capture_output=True, text=True)
    if r.returncode == 0:
        return None
    said = " ".join((r.stderr or r.stdout or "").split())
    return said.split(": ", 1)[-1] if said else f"{shell_.rsplit('/', 1)[-1]} -n exited {r.returncode}"


# --- a step that waits (STK-5655) -------------------------------------------------------------------------------------
WAITS = ("after", "date")       # the verdicts of lifecycle.yml `waits.holds` a step reads: an `after`, a day to come


def waiting(row: Row, policy: PolicySet, ledger: Ledger, today: str) -> str | None:
    """What the open step on `row` waits for before it is offered, in a few words ("after WX-12"), or None once it is:
    a step that waits is in no Inbox (core.needs_you `own_steps`), not listed or run by `mand runner steps`, and its
    time limits wait (core.reactions `waits_elsewhere`). Its marks are work's, read from the step issue's metadata as the
    board's connection reads them for work: `after` (issue keys), `after_kind` (`code`: also until their code is live
    where it runs) and a day (the `until` mark), and lifecycle.yml `waits.holds`' `after` and `date` rows read them as
    they read work's (core.waits `read`, `after_left`). `today`: YYYY-MM-DD, or an instant (core.checks `instant`).
    The request the step is for and the issues above it stay open while the step is (a step that does its work's
    action holds it open, core.closing `_action`), so an `after` on one of them waits for its merge instead, or for
    its code where the step waits for code (`_own_met`), as core.dispatch `_after_met` waits for a request's own land.
    New: the control plane listed a person's step for the owner when filed, an assigned ask child or an `owner_step`
    mark, with no `after` or date read (cp/steps/needs_you.py:425-430 `bucket`), and held only host-session work until
    its start date (:431 `future_start`), so a step that opened "After STK-N has merged" reached its person at once."""
    from mandately.core import waits       # core.waits reads core.engine, which reads this module: read at the call
    if row.closed is not None:
        return None
    own = _own(row, ledger)
    got = waits.read(policy.waits_holds, row, policy, ledger, today, WAITS, mine=own)
    if got is not None:
        return got[1]
    code = waits.for_code(row, policy)
    left = [k for k in _after_keys(row, policy) if k in own and _own_met(k, code, ledger) is None]
    if not left:
        return None
    return f"after the code of {and_list(left)} is live" if code else f"after {and_list(left)} merges"


def offered(row: Row, policy: PolicySet, ledger: Ledger, today: str) -> datetime | None:
    """When the open step on `row` was offered to its person, or None while it waits (`waiting`): the latest of its
    filing, each `after` met (an issue's close, a merge of its own request, or the code live where it waits for code)
    and its day. Its due time counts from then: the Inbox reads its age from it."""
    from mandately.core import checks, waits     # read at the call, as `waiting`
    if waiting(row, policy, ledger, today) is not None:
        return None
    own, code = _own(row, ledger), waits.for_code(row, policy)
    times = [row.opened]
    for k in _after_keys(row, policy):
        r = ledger.get(f"board:{k}")
        times.append(_own_met(k, code, ledger) if k in own else waits.code_met(k, ledger) if code else
                     r.closed if r is not None else None)
    day = checks.DAY.findall(str((row.data.get("metadata") or {}).get(_marks(policy)["until"]) or ""))[:1]
    times += [datetime.fromisoformat(day[0]).replace(tzinfo=timezone.utc)] if day else []
    return max(t for t in times if t is not None)


def _marks(policy: PolicySet) -> dict[str, str]:
    from mandately.core import selection     # read at the call, as `waiting`
    return selection.marks_of(policy)


def _after_keys(row: Row, policy: PolicySet) -> list[str]:
    from mandately.core import checks         # read at the call, as `waiting`
    return list(dict.fromkeys(checks.ISSUE.findall(checks.after_of(row, policy).upper())))


def _own(row: Row, ledger: Ledger) -> frozenset:
    """The upper-case keys of the request the step is for and the issues above it."""
    from mandately.core import engine         # core.engine reads this module: read at the call
    req = str(row.data.get("request") or "").upper()
    up = ledger.get(f"board:{req}") if req else None
    return frozenset(r.removeprefix("board:").upper() for r in engine.lineage(
        f"board:{req}", up.data.get("parent") if up is not None else None, ledger)) if req else frozenset()


def _own_met(key: str, code: bool, ledger: Ledger) -> datetime | None:
    """When a step's `after` on its own request or an issue above it (`_own`) was met, None while it waits: for code,
    once its code is live (core.waits `code_met`); else its close, or its merge once every change of it has merged."""
    from mandately.core import waits         # read at the call, as `waiting`
    if code:
        return waits.code_met(key, ledger)
    r, mine = ledger.get(f"board:{key}"), waits.changes(key, ledger)
    if r is not None and r.closed is not None:
        return r.closed
    if mine and all(c.closed is not None for c in mine) and any(c.data.get("merged_sha") for c in mine):
        return max(c.closed for c in mine if c.data.get("merged_sha"))
    return None


# --- a step answered on the stack's page (STK-3110) -------------------------------------------------------------------
LATER = "ui:step:later:"        # a step out of its person's Inbox: ui:step:later:<key> -> {until, by, name, at}
NOT_NOW = "step.not_now"        # the rule on the step row's transition
LATER_HOURS = (1, 4, 24, 72)    # the times Not now offers, in hours from now


class NotYours(ValueError):
    """A step that is another person's: only its own person answers it."""


def lacks(expected: str | None, text: str, command: str | None = None) -> bool:
    """Whether a reply on a step with `expected` misses it: neither the text as output (`_shown`) nor the runner's word
    that its output held it (`MATCHED`). False for a step that expects nothing. Both are read with the board editor's
    escapes taken out, as the step's fields are (`_value`): a pasted `buffer-daily` can arrive as `buffer\\-daily`."""
    want, said = ESCAPE.sub(r"\1", expected or ""), ESCAPE.sub(r"\1", text or "")
    return bool(want) and MATCHED not in said and not _shown(want, said, ESCAPE.sub(r"\1", command or ""))


def _shown(want: str, said: str, command: str) -> bool:
    """Whether `said` holds `want` as what the step's `command` printed, not only inside the command line pasted above
    it: an occurrence the command holds too, after the same `LEAD` characters, is that line. Read without whitespace and
    the board's entities, as the board wraps and escapes a pasted line. STK-4187's command echoes `check=SUCCESS`
    itself, so its first reply, the command and "already running", closed the step ten minutes before the job passed."""
    flat = lambda t: re.sub(r"\s+", "", html.unescape(t))     # noqa: E731
    w, s, c = flat(want), flat(said), flat(command)
    if w not in c:
        return w in s
    return any(s[max(0, m.start() - LEAD):m.end()] not in c for m in re.finditer(re.escape(w), s))


def plain(text: str | None) -> str:
    """A person's reply as they meant it, without the board editor's markup: its escapes taken out (`ESCAPE`), code
    marks as spaces, and bold, italic or strike marks around a word dropped (`stay_off` keeps its `_`). A step's reply
    word is printed in backticks and copied as it shows: `` `installed` `` left STK-4154 open with no note (STK-4172).
    The control plane dropped `*_ around each word alike (tools/asks.py:60 `command_words`)."""
    return EMPHASIS.sub("", ESCAPE.sub(r"\1", text or "").replace("`", " "))


def word(text: str | None) -> str:
    """A reply's first word, lower case, read through the editor's markup (`plain`): what every reader of a reply on
    a step or its ask compares with the step's reply word and `failed` (`result`, adapters.multica `_step_events`)."""
    return re.split(r"[\s:,.;]", plain(text).strip().lower(), maxsplit=1)[0]


def closes(reply: str | None, text: str | None) -> str | None:
    """What a reply closes a step whose reply word is `reply` with: `ok` when its first word (`word`) is that word,
    `failed` on `failed`, else None."""
    first = word(text)
    return "ok" if first == str(reply or "done").lower() else "failed" if first == "failed" else None


def result(row: Row, text: str) -> str | None:
    """What a reply closes a step with, read as the board's connection reads its person's comment (adapters.multica
    `_step_events`): `closes` with the step's reply word."""
    return closes(row.data.get("reply"), text)


def on_ask(event: Event, row: Row | None, policy: PolicySet, ledger: Ledger) -> Event | None:
    """The `step.closed` a person's comment on a step's ask issue gives: `row` is the issue it was said on, an ask issue
    (lifecycle.yml `asks:`, its marks read as core.engine `_for` reads them) whose parent is an open step on the ledger,
    the comment is the step's own person's, unedited, and its first word is the step's reply word (`ok`) or `failed`
    (`result`), as the board's connection reads a reply on the step itself. None otherwise: a step with no person is
    answered by nobody's reply there either."""
    if event.kind != "issue.comment" or event.data.get("edited") or event.actor.type != "person" or row is None \
            or policy.is_agent(event.actor.id):
        return None
    if not policy.is_ask({k: event.data.get(k, row.data.get(k)) for k in ("metadata", "title")}):
        return None
    step = step_row(ledger, str((event.data["parent"] if "parent" in event.data else row.data.get("parent")) or ""))
    if step is None or step.closed is not None or not step.data.get("person") \
            or owner(policy, step) != policy.person(event.actor.id):
        return None
    text = str(event.data.get("text") or "")
    got = result(step, text)
    if got is None:
        return None
    key = _key(step)
    if got == "ok" and lacks(step.data.get("expected"), text, step.data.get("command")):
        return Event("board", UNMATCHED, event.at, key, event.actor,
                     {"step_id": key, "request": step.data.get("request"),
                      "reply": str(step.data.get("reply") or "done"), "expected": step.data["expected"],
                      "on": event.ref}, id=event.id)       # said on the ask issue: the note goes under it there
    return Event("board", "step.closed", event.at, key, event.actor,
                 {"step_id": key, "request": step.data.get("request"), "result": got}, id=event.id)


def owner(policy: PolicySet, row: Row) -> str | None:
    """Whose step it is, as people.yml names them: the step's `person` (the board's `step_person` metadata, else, for a
    step filed before STK-3435, its assignee); None when it names nobody."""
    who = row.data.get("person")
    return policy.person(str(who)) if who else None


def _key(row: Row) -> str:
    return row.id.removeprefix("board:")


def step_row(ledger: Ledger, ref: str) -> Row | None:
    """The step `ref` as the ledger holds it, else None."""
    row = ledger.get(f"board:{(ref or '').strip().upper()}")
    return row if row is not None and row.kind == "step" else None


def not_now(policy: PolicySet, ledger: Ledger, ref: str, actor: str, name: str, hours: int, now: datetime) -> datetime:
    """A person's Not now on their own open step: it leaves their Inbox for `hours` (one of LATER_HOURS), kept on the
    ledger as `actor` (the board's id for them; `name` in the reason). Its state and its wait stay as they are. The
    time it comes back. NotYours for another person's step, ValueError in words a person reads otherwise; nothing is
    recorded then."""
    row = step_row(ledger, ref)
    if row is None:
        raise ValueError(f"Mandately has no step {ref} on its ledger. Nothing was recorded.")
    key = _key(row)
    if row.closed is not None:
        raise ValueError(f"{key} is closed already. Nothing was recorded.")
    whose, who = owner(policy, row), policy.person(actor)
    if whose != who:
        raise NotYours(f"{key} is a step for {whose or 'nobody yet'}, so nothing was recorded. Only they can say not "
                       "now on it.")
    if hours not in LATER_HOURS:
        raise ValueError(f"Choose one of {', '.join(str(h) for h in LATER_HOURS)} hours. Nothing was recorded.")
    until = now + timedelta(hours=hours)
    ledger.set_mark(f"{LATER}{key}", json.dumps({"until": until.isoformat(), "by": who, "name": name or who,
                                                 "at": now.isoformat()}))
    ledger.record(Transition(row.id, now, row.state, who, "person", from_state=row.state,
                             event=f"ui:not_now:{key}@{now.isoformat()}", data={VIA: "ui"}, verdict="record",
                             rule=NOT_NOW,
                             reason=f"{name or who} said not now on the page: {key} is out of their Inbox for "
                                    f"{hours} {'hour' if hours == 1 else 'hours'}. Its due time still counts."))
    return until


def later(ledger: Ledger, now: datetime) -> dict[str, dict]:
    """The steps out of their person's Inbox at `now`, by key: {until (a datetime), by, name, at}."""
    out = {}
    for name, raw in ledger.marks(LATER).items():
        try:
            mark = json.loads(raw)
            until = datetime.fromisoformat(mark["until"])
        except (ValueError, KeyError, TypeError):
            continue
        if until > now:
            out[name.removeprefix(LATER)] = {**mark, "until": until}
    return out


def expire(ledger: Ledger, now: datetime) -> None:
    """Drop each Not now whose time has come, or whose step has closed: the step is back, or gone. Drop each runner's
    word on a Run (`ran`) once RAN_KEEP has passed, and each last run that did not work (FAILED) once its step closed.
    Drop each Run no runner took within RUN_LAPSE, said on its step as a `ran` with why (`lapsed`), and each Run of a
    step that has closed; each taken Run (TAKEN) once its step closed, or RAN_KEEP after its runner last saw it."""
    for name, raw in ledger.marks(RUN).items():
        try:
            mark = json.loads(raw)
            at = datetime.fromisoformat(mark["at"])
        except (ValueError, KeyError, TypeError):
            mark, at = {}, None
        row = step_row(ledger, name.removeprefix(RUN))
        if row is None or row.closed is not None:
            ledger.set_mark(name, None)
        elif at is None or now - at >= RUN_LAPSE:
            ledger.set_mark(name, None)
            if mark.get("by"):
                ran(ledger, name.removeprefix(RUN), str(mark["by"]), "", now, LAPSED, why=LAPSED_WHY)
    for name, raw in ledger.marks(RAN).items():
        try:
            gone = now - datetime.fromisoformat(json.loads(raw)["at"]) >= RAN_KEEP
        except (ValueError, KeyError, TypeError):
            gone = True
        if gone:
            ledger.set_mark(name, None)
    for name in ledger.marks(FAILED):
        row = step_row(ledger, name.removeprefix(FAILED))
        if row is None or row.closed is not None:
            ledger.set_mark(name, None)
    for name, raw in ledger.marks(TAKEN).items():
        try:
            gone = now - datetime.fromisoformat(json.loads(raw)["seen"]) >= RAN_KEEP
        except (ValueError, KeyError, TypeError):
            gone = True
        row = step_row(ledger, name.removeprefix(TAKEN))
        if gone or row is None or row.closed is not None:
            ledger.set_mark(name, None)
    for name, raw in ledger.marks(LATER).items():
        try:
            until = datetime.fromisoformat(json.loads(raw)["until"])
        except (ValueError, KeyError, TypeError):
            until = now
        row = step_row(ledger, name.removeprefix(LATER))
        if until <= now or row is None or row.closed is not None:
            ledger.set_mark(name, None)


# --- Run from the page, for a runner that watches (STK-4843) --------------------------------------------------------
RUN = "step:run:"               # a person's Run of their own step on the page: step:run:<key> -> {by, name, at,
#                                 command: the hash of the command they pressed Run on, `digest`}
RUNNER = "step:runner:"         # a person's runner that watches: step:runner:<person> -> {at, name}, kept each look
RUNNER_FRESH = timedelta(minutes=2)     # a runner that kept its mark within this is connected: the page offers Run
RAN = "step:ran:"               # what a runner did with a Run it took: step:ran:<key> -> {by, at, result, exit,
#                                 matched, why, runner}, which the page shows on the step until RAN_KEEP has passed
RAN_KEEP = timedelta(hours=24)
TAKEN = "step:taken:"           # a Run its runner took, while its command runs: step:taken:<key> -> {by, at, runner,
#                                 seen}, `seen` kept on each look that finds it still going (`keep_running`); `ran` ends it
FAILED = "step:failed:"         # a step's last run that did not work: step:failed:<key> -> its `ran` mark and
#                                 `command`, the hash of the step's command it ran (`digest`); kept until a run of it
#                                 works or it closes (`expire`), past RAN_KEEP and a new Run (core.health `failed_steps`)
RAN_RESULTS = ("ok", "failed", "unposted")      # the runner's results of a run that ran its command
RUN_LAPSE = timedelta(minutes=10)       # a Run no runner took within this lapses: its person's yes was for then
LAPSED = "lapsed"                       # the `ran` result of a Run that lapsed (`expire`)
LAPSED_WHY = f"your runner did not take it within {int(RUN_LAPSE.total_seconds() // 60)} minutes, so it lapsed"
NOT_DONE = "Not done"                   # a failed run's reply opens with it (runner/person.py): no step's word and
#                                         not `failed`, so it closes nothing (`closes`)


def ask_run(policy: PolicySet, ledger: Ledger, ref: str, actor: str, name: str, now: datetime) -> None:
    """A person's Run of their own open step, kept as the mark `step:run:<key>` that their runner takes as their `yes`
    (`mand runner steps --watch`, runner/person.py), with the hash of the command as the ledger holds it: the runner
    runs only that command. The page that writes it holds no key and runs nothing (STK-4844).
    NotYours for another person's step, ValueError in words a person reads otherwise; nothing is kept then."""
    row = step_row(ledger, ref)
    if row is None or row.closed is not None:
        raise ValueError(f"{ref} is no open step on Mandately's ledger. Nothing was asked.")
    who = policy.person(actor)
    if owner(policy, row) != who:
        raise NotYours(f"{_key(row)} is a step for {owner(policy, row) or 'nobody yet'}, so only they run it.")
    if not str(row.data.get("command") or "").strip():
        raise ValueError(f"{_key(row)} has no command to run. Do it yourself, then say "
                         f"{row.data.get('reply') or 'done'} on it. Nothing was asked.")
    ledger.set_mark(f"{RUN}{_key(row)}", json.dumps({"by": who, "name": name or who, "at": now.isoformat(),
                                                     "command": row_digest(row)}))
    ledger.set_mark(f"{RAN}{_key(row)}", None)          # a new Run: the runner's word on the last one is gone
    ledger.set_mark(f"{TAKEN}{_key(row)}", None)        # and a run its runner stopped seeing


def withdraw_run(policy: PolicySet, ledger: Ledger, ref: str, actor: str) -> None:
    """A person takes back their Run of their own step before their runner took it: its mark goes, and nothing runs.
    NotYours for another person's Run, ValueError in words a person reads when there is none to take back."""
    row = step_row(ledger, ref)
    key = _key(row) if row is not None else (ref or "").strip().upper()
    raw = ledger.marks(RUN).get(f"{RUN}{key}")
    if not raw:
        raise ValueError(f"No Run waits on {key}: your runner took it already, or it lapsed. Nothing was changed.")
    try:
        by = json.loads(raw).get("by")
    except ValueError:
        by = None
    if by != policy.person(actor):
        raise NotYours(f"The Run on {key} is {by or 'nobody'}'s, so only they take it back.")
    ledger.set_mark(f"{RUN}{key}", None)


def digest(command: str | None, returns: str | None = None) -> str:
    """The hash of a step's command a Run keeps, with the files it sends back (`returns`) where it names any: its runner
    runs that Run only while the step's command, and what it sends back, are still the ones its person pressed Run on
    (runner/person.py). A step that sends nothing back hashes as its command alone, as before `returns`."""
    files = returned(returns)
    text = str(command or "").strip() + ("\nreturns: " + ", ".join(files) if files else "")
    return hashlib.sha256(text.encode()).hexdigest()


def row_digest(row: Row) -> str:
    """`digest` of the step a ledger row holds: its command and what it sends back."""
    return digest(row.data.get("command"), row.data.get("returns"))


def runs_asked(ledger: Ledger, person: str, now: datetime) -> dict[str, dict]:
    """The steps `person` asked their runner to run from the page, by key, each under RUN_LAPSE old at `now`: {by,
    name, at, command}. An older one has lapsed: no runner runs it, and the watch's next pass says so (`expire`)."""
    out = {}
    for name, raw in ledger.marks(RUN).items():
        try:
            mark = json.loads(raw)
            at = datetime.fromisoformat(mark["at"])
        except (ValueError, KeyError, TypeError):
            continue
        if mark.get("by") == person and now - at < RUN_LAPSE:
            out[name.removeprefix(RUN)] = mark
    return out


def take_run(ledger: Ledger, ref: str, person: str | None = None, runner: str | None = None,
             now: datetime | None = None) -> None:
    """The runner took the Run of step `ref`: it runs once. With `person`, kept as TAKEN while its command runs, with
    the `runner`'s name and when (`now`), which the page shows on the step until the runner's word lands (`ran`)."""
    key = ref.strip().upper()
    ledger.set_mark(f"{RUN}{key}", None)
    if person:
        at = (now or datetime.now(timezone.utc)).isoformat()
        ledger.set_mark(f"{TAKEN}{key}", json.dumps({"by": person, "at": at, "runner": runner or "", "seen": at}))


def keep_running(ledger: Ledger, person: str, going: Collection[str], now: datetime) -> None:
    """A watching runner's look: each of `person`'s taken Runs whose command still runs here (`going`, by key) is seen
    now, so the page keeps saying it runs (`runs_taken`)."""
    keys = {k.strip().upper() for k in going}
    for name, raw in ledger.marks(TAKEN).items():
        try:
            mark = json.loads(raw)
        except ValueError:
            continue
        if name.removeprefix(TAKEN) in keys and mark.get("by") == person:
            ledger.set_mark(name, json.dumps({**mark, "seen": now.isoformat()}))


def runs_taken(ledger: Ledger, person: str, now: datetime) -> dict[str, dict]:
    """`person`'s Runs their runner took and has not told of yet, by step key: {by, at, seen (datetimes), runner,
    going}. `going` while a look saw it within RUNNER_FRESH; else the runner stopped seeing it (it stopped, or lost
    the run), and the page offers Run again."""
    out = {}
    for name, raw in ledger.marks(TAKEN).items():
        try:
            mark = json.loads(raw)
            at, seen = datetime.fromisoformat(mark["at"]), datetime.fromisoformat(mark["seen"])
        except (ValueError, KeyError, TypeError):
            continue
        if mark.get("by") == person:
            out[name.removeprefix(TAKEN)] = {**mark, "at": at, "seen": seen, "going": now - seen < RUNNER_FRESH}
    return out


def ran(ledger: Ledger, ref: str, person: str, runner: str, now: datetime, result: str, exit: int | None = None,
        matched: bool | None = None, why: str | None = None) -> None:
    """The runner's word on a Run it took for `person`, kept as the mark `step:ran:<key>` the page shows on the step
    as soon as it lands, before the watch's next pass reads its reply on the board (STK-4844): `result` as
    runner/person.py's `Outcome` says it (ok, failed, refused, unposted), the command's `exit` and whether its output
    held the expected text (`matched`), and `why` it did not run or post. A run that did not work (`worked`) is kept
    as FAILED too, with the hash of the step's command; a run that worked takes FAILED off. The output stays on the
    person's machine, as on the board."""
    key = ref.strip().upper()
    mark = {"by": person, "at": now.isoformat(), "result": result, "exit": exit, "matched": matched, "why": why,
            "runner": runner}
    ledger.set_mark(f"{RAN}{key}", json.dumps(mark))
    ledger.set_mark(f"{TAKEN}{key}", None)
    did = worked(mark)
    if did is False:
        row = step_row(ledger, key)
        ledger.set_mark(f"{FAILED}{key}", json.dumps({**mark, "command": row_digest(row) if row else None}))
    elif did:
        ledger.set_mark(f"{FAILED}{key}", None)


def worked(mark: dict) -> bool | None:
    """Whether the run a runner's word (`ran`) tells of worked: its command exited 0 and its output held the expected
    text where the step names one. None for a run whose command never ran (refused, lapsed)."""
    if mark.get("result") not in RAN_RESULTS:
        return None
    return mark["result"] != "failed" and mark.get("exit") in (None, 0) and mark.get("matched") is not False


def failures(ledger: Ledger) -> dict[str, dict]:
    """Each step's last run that did not work (FAILED), by step key: {by, at (a datetime), result, exit, matched, why,
    runner, command}. Closed steps' are dropped by `expire`; a reader checks the step is open."""
    out = {}
    for name, raw in ledger.marks(FAILED).items():
        try:
            mark = json.loads(raw)
            out[name.removeprefix(FAILED)] = {**mark, "at": datetime.fromisoformat(mark["at"])}
        except (ValueError, KeyError, TypeError):
            continue
    return out


def replies(ledger: Ledger, person: str, now: datetime) -> dict[str, dict]:
    """What `person`'s runner did with their Runs, by step key, within RAN_KEEP: {by, at (a datetime), result, exit,
    matched, why, runner}."""
    out = {}
    for name, raw in ledger.marks(RAN).items():
        try:
            mark = json.loads(raw)
            at = datetime.fromisoformat(mark["at"])
        except (ValueError, KeyError, TypeError):
            continue
        if mark.get("by") == person and now - at < RAN_KEEP:
            out[name.removeprefix(RAN)] = {**mark, "at": at}
    return out


def runner_of(ledger: Ledger, person: str) -> str | None:
    """The name of the runner that last said it watches for `person` (`keep_watching`), else None."""
    try:
        return json.loads(ledger.marks(RUNNER).get(f"{RUNNER}{person}") or "{}").get("name") or None
    except ValueError:
        return None


def keep_watching(ledger: Ledger, person: str, name: str, now: datetime) -> None:
    """A runner that watches for `person` says it is there (`watching`), each look."""
    ledger.set_mark(f"{RUNNER}{person}", json.dumps({"at": now.isoformat(), "name": name}))


def watching(ledger: Ledger, person: str, now: datetime) -> bool:
    """Is a runner that watches for `person` connected: its mark is under RUNNER_FRESH old? The page offers Run then."""
    try:
        at = datetime.fromisoformat(json.loads(ledger.marks(RUNNER).get(f"{RUNNER}{person}") or "{}")["at"])
    except (ValueError, KeyError, TypeError):
        return False
    return now - at < RUNNER_FRESH
