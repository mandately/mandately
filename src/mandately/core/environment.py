# SPDX-License-Identifier: BUSL-1.1
"""A plan's environment: what each item's brief says about running the tests, read against the team's own test command
(STK-3040). A note on the plan, never a refusal: a brief may name a narrower command on purpose, and a text match
cannot tell.

Mined from the control plane's `cp/brief_env.py`, where each constraint of the environment that a brief did
not read cost a worker round: a brief that named a narrower pytest than CI's (its STK-1531), and one that named the test
files to run with no command at all (its STK-1169), so CI found the tests the worker never ran. There CI's command is
read from the workflow file; here it is the team's rule, lifecycle.yml `test_command` (core.policy), the one command CI
runs the tests with, such as `python -m pytest tests -q`. Without it nothing is read and nothing is noted.

- `check_parts`: the parts of a brief that say how its work is checked: each section under a heading that names it
  ("## Checks (L1)", "## Done when") and each labelled paragraph ("- **Tests:** ...") to the next blank line or label.
  A brief quotes the commands that went wrong elsewhere, so the rest is not read.
- `narrower`: each mention of the command's program (`pytest` in `python -m pytest tests -q`; else its first word) in
  those parts that names a test path (a path or file name with `test` or `spec` in it) and not the command's arguments.
  A command with no arguments (`scripts/check.sh`) is never narrower.
- `bare`: the test paths a checks part names outside any mention of the program, when no checks part gives the whole
  command: the checks name the files to run, not the suite.

The control plane reads two more rules there: its prod reads' column policy and the copies its studio sync script makes.
Mandately holds no rule of either kind a machine can read, so neither is carried over.

Where it runs (core.watch): the board connection sends a brief with its issue's filing (`issue.created`,
`description`). When the watch records the filing of an issue under another (`parent`), `heard` keeps what its brief
gives on its row (`environment`, one short line each, redacted). When a plan names such items (core.plans `track`),
`planned` records their lines once on the request (`plan.environment`, with the items it covers in
`data.environment_notes`), and with the board's `dispatch` writes on, outside the watch week, `post` puts them there as
one note, mentioning nobody. A later plan comment that adds items gets a note of its own for those. A note the board
did not take is posted on a later pass.
"""
from __future__ import annotations

import re
import shlex
from datetime import datetime

from mandately.core import plans
from mandately.core.events import Actor, Event
from mandately.core.ledger import Ledger, Row, Transition
from mandately.core.policy import PolicySet
from mandately.evidence import redact

BOT = Actor("mandately", "Mandately", "bot")
KEY = "environment"             # an item's lines, as its row keeps them
NOTES = "environment_notes"     # a request's: {items: the keys its notes cover, notes: [{text, at, posted}]}
RULE = "plan.environment"
END = re.compile(r"\.\s|;|\n\s*\n")
HEADING = re.compile(r"^\s{0,3}#{1,6}\s", re.M)
CHECK_WORD = re.compile(r"\b(?:layer|L[0-3]|checks?|verif\w*|tests?|done[- ]when)\b", re.I)
LABEL = re.compile(r"^\W*(?:\*\*)?([^:*\n|]{1,40}?)(?:\*\*)?\s*:")
TOKEN = re.compile(r"[\w./:-]+")
RUNNERS = {"uv", "poetry", "pipenv", "pdm", "hatch", "rye"}     # `<runner> run <program>`
EXECS = {"npx", "bunx", "pnpx"}                                  # `<exec> <program>`
SPAN = 200                      # how far after a mention its command is read, at most


def _words(command: str) -> list[str]:
    try:
        words = shlex.split(command)
    except ValueError:
        words = command.split()
    while words and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*=.*", words[0]):
        words = words[1:]                       # VAR=value before the command
    return words


def program(command: str) -> tuple[str, str]:
    """(the program, its arguments) of a test command: `python -m pytest tests -q` -> ("pytest", "tests -q"),
    `uv run pytest` -> ("pytest", ""), `scripts/check.sh` -> ("scripts/check.sh", "")."""
    words = _words(command)
    if len(words) > 2 and words[0] in RUNNERS and words[1] == "run":
        words = words[2:]
    if len(words) > 1 and words[0] in EXECS:
        words = words[1:]
    if len(words) > 2 and re.fullmatch(r"python[0-9.]*", words[0]) and words[1] == "-m":
        words = words[2:]
    return (words[0], " ".join(words[1:])) if words else ("", "")


def _flat(text: str) -> str:
    return " ".join((text or "").replace("`", " ").split())


def paths_in(text: str) -> list[tuple[int, str]]:
    """(where, the path) of each test path in `text`: a token with `test` or `spec` in it that is a path (a `/`), a file
    (an extension) or a test id (`::`), never a link."""
    out = []
    for m in TOKEN.finditer(text or ""):
        tok = m.group(0).rstrip(".:,-")
        if "://" in tok or not re.search(r"test|spec", tok, re.I):
            continue
        if "/" in tok or "::" in tok or re.search(r"\.[A-Za-z]{1,5}$", tok):
            out.append((m.start(), tok))
    return out


def check_parts(text: str) -> list[str]:
    """The parts of a brief that say how its work is checked (see the module's docstring)."""
    out, cur, on_head = [], [], False
    for ln in (text or "").splitlines():
        head = HEADING.match(ln)
        label = LABEL.match(ln)
        if head or label or not ln.strip():
            if cur:
                out.append("\n".join(cur))
            cur = []
            if head:
                on_head = bool(CHECK_WORD.search(ln))
                continue
        if on_head or (label and CHECK_WORD.search(label.group(1))) or cur:
            if ln.strip():
                cur.append(ln)
    if cur:
        out.append("\n".join(cur))
    return out


def _mentions(text: str, prog: str) -> list[tuple[int, int, str]]:
    """(start, end, the command as written) for each mention of `prog` in `text`: to the end of its code span when it
    opens one, else to the end of its sentence or the next mention, whichever comes first."""
    found = list(re.finditer(rf"(?<![\w/.-]){re.escape(prog)}(?![\w/-])", text))
    out = []
    for n, m in enumerate(found):
        stop = found[n + 1].start() if n + 1 < len(found) else len(text)
        rest = text[m.end():min(stop, m.end() + SPAN)]
        cut = rest.find("`") if text[m.start() - 1:m.start()] == "`" else -1
        if cut < 0:
            end_ = END.search(rest)
            cut = end_.start() if end_ else len(rest)
        end = m.end() + cut
        out.append((m.start(), end, " ".join(text[m.start():end].replace("`", " ").split())))
    return out


def has_command(text: str, command: str) -> bool:
    """Does the text give the whole command (its program, then its arguments; backticks and line breaks aside)?"""
    prog, args = program(command)
    return any(not args or args in _flat(span[len(prog):]) for _, _, span in _mentions(_flat(text), prog))


def narrower(text: str, command: str) -> list[str]:
    """The commands in `text` that run the program on test paths without the command's arguments."""
    prog, args = program(command)
    if not prog or not args:
        return []
    return [span for _, _, span in _mentions(text, prog)
            if paths_in(span[len(prog):]) and args not in _flat(span[len(prog):])]


def bare(text: str, command: str) -> list[str]:
    """The test paths `text` names outside any mention of the program."""
    prog, _ = program(command)
    inside = [(a, b) for a, b, _ in _mentions(text, prog)] if prog else []
    return [p for at, p in paths_in(text) if not any(a <= at < b for a, b in inside)]


def findings(brief: str, command: str | None) -> list[str]:
    """What a brief's checks say against the team's test command, one short line each; [] without a command."""
    if not command:
        return []
    parts = check_parts(brief)
    out = [f"runs `{span}`" for part in parts for span in narrower(part, command)]
    if not any(has_command(part, command) for part in parts):
        out += [f"names `{p}` without it" for part in parts for p in bare(part, command)]
    return [redact.text(line)[0] for line in dict.fromkeys(out)]


def heard(event: Event, t: Transition | None, policy: PolicySet, ledger: Ledger) -> None:
    """After the watch recorded an issue's filing: keep what its brief gives on its row, when it is filed under
    another issue and the team has a test command."""
    if t is None or event.kind != "issue.created" or not event.data.get("parent") or not policy.test_command:
        return
    row = ledger.get(f"board:{event.ref}")
    found = findings(str(event.data.get("description") or ""), policy.test_command)
    if row is None or not found or row.data.get(KEY) == found:
        return
    row.data[KEY] = found
    ledger.put(row)


def planned(req: Row | None, at: datetime, policy: PolicySet, ledger: Ledger) -> bool:
    """After core.plans kept a plan on `req`: record the lines of the items it names that no note covered yet, once.
    True when it recorded a note."""
    if req is None or not policy.test_command:
        return False
    kept = req.data.get(NOTES) or {"items": [], "notes": []}
    lines = {}
    for i in plans.items(req):
        row = ledger.get(f"board:{i.key}")
        if i.key not in kept["items"] and row is not None and row.data.get(KEY):
            lines[i.key] = row.data[KEY]
    if not lines:
        return False
    text = note(req.id.removeprefix("board:"), lines, policy.test_command)
    kept = {"items": [*kept["items"], *lines], "notes": [*kept["notes"], {"text": text, "at": at.isoformat(),
                                                                          "posted": None}]}
    req.data[NOTES] = kept
    ledger.put(req)
    ledger.record(Transition(req.id, at, req.state, BOT.id, BOT.type, from_state=req.state,
                             event=f"{req.id}#{NOTES}:{','.join(lines)}", verdict="record", rule=RULE, reason=text))
    return True


def note(request: str, lines: dict[str, list[str]], command: str) -> str:
    """One note for a plan's items whose checks differ from the team's test command."""
    said = "; ".join(f"{key} {', '.join(found)}" for key, found in lines.items())
    return (f"The checks in the plan for {request} differ from your test command, `{command}` (lifecycle.yml "
            f"`test_command`): {said}. CI runs the whole command. Name it in each brief, or say why the item runs "
            "less. "
            "Nothing waits on this note.")


def post(board, ledger: Ledger) -> list[str]:
    """Post each recorded note not posted yet, mentioning nobody: "<request>: <why>" for each the board did not take."""
    failed = []
    for req in ledger.rows(kind="request", open_only=True):
        kept = req.data.get(NOTES)
        if not kept or req.closed is not None:
            continue
        changed = False
        for n in kept.get("notes") or []:
            if n.get("posted"):
                continue
            try:
                n["posted"] = board.comment(req.id.removeprefix("board:"), n["text"]) or True
            except NotImplementedError:
                return failed                   # this board cannot write: it waits
            except Exception as err:  # noqa: BLE001 - a note the board refused is posted on a later pass
                failed.append(f"{req.id.removeprefix('board:')}: the plan's environment note: {err}")
                continue
            changed = True
        if changed:
            ledger.put(req)
    return failed
