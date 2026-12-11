# SPDX-License-Identifier: BUSL-1.1
"""Standing consent and a person's deputy (STK-4843; the owner's decision "a person's deputy", 2026-12-04).

Standing consent. people.yml `consent`, under a person or an agent people.yml names, holds consent lines of the kinds a
`## Consent` block takes that bind work (`KINDS`: `scope`, `keys`, `spend`, `action`), read by core.consent `parse` as an
issue's block is and checked when the rules load (`parse_standing`): a scope line names `<repo>:<path>`, a spend line
an amount, and an action line its exact object, `run <command>` (a step's command, read word by word, a `*` in a word for
any characters of one plain word, never an operator or a substitution, `run_line`, and never `*` alone) or `heal <command> on <finding kind>` (an agent's, the doctor's: what heals.yml `consents` held, STK-4666, which
core.policy checks and core.doctor reads: it runs its command as the doctor, never as the stack). It is what a person agreed to once for whatever acts for them, and nothing reads it
as an issue's: an issue's own block still binds its work.

The deputy. people.yml `deputy`, under a person, names the agent that acts for them: its board account (`board`, the id
its comments come from, as aliases map it), its container's zone (`zone`, zones.yml) and its seat (`seat`, a file among
MANDATELY_SEAT_TOKENS, which core.seats never lends). Its keys are files among MANDATELY_DEPUTY_TOKENS on the stack's
machine (`<person>.board`, `<person>.github`, `<person>.ssh`), read by the runner that acts for it (`tokens`). Its board
holds the asks and steps routed to it (`board_ids`, core.watch `_deliver`, the `ask` tool; `mand runner steps --for`).
A team with no `deputy` row works as before: every reader here is a no-op without one.

Its words. A comment of the deputy's board account is read before the engine records it (`stand_in`, core.watch's pass
and core.brief's replay): when its word may count, it is recorded as its person's word, its transition's data naming the
deputy and what allowed it (`given_in`), so every reader counts it as the person's; otherwise it stays the deputy's own
word, which counts for nothing, and the ask stays with its person. Either way a row `deputy:<event>` records the act
(kind `deputy`, state `counted` or `refused`), with the word, its issue, the standing consent lines or the rule that
decided, and whether the daily digest shows it in full (`sampled`, 1 in 10, picked by the act's own id). It may count
only when, in this order (`judge`):
- the deputy's row stands: not set back after an escape (`back`) since its row in people.yml last changed;
- it is a word the rules read (a command, an open ask's reply, its person's step's reply) said for its own issue alone;
- only the words a person's deputy gives (`WORDS`: `release`, `go`, `hold`, `draft`), an ask's reply (never to an
  ask about spend past a cap, nor a reply that widens consent) or its person's step's reply;
- never `ship` or a word that needs the `ship` right, never on work of the highest class (class A, first in
  classes.yml's order, `top`), never on work whose consent names
  people.yml, classes.yml or sensitive.yml, and never on its own act (work it filed, a change it opened, an ask it
  asked): `NEVER`, in code, whatever the rules say;
- its person holds the word's right, as the engine reads rights from people.yml, classes.yml and playbooks.yml;
- the work's own consent is inside its person's standing consent: each scope entry inside its scope (core.consent
  `inside`), each key among its keys, each spend no larger than its spend, each action one of its actions (`within`).
  A step's reply counts when its person's standing consent runs the step's command (`run_line`).
At the merge, a `go` a deputy gave passes nothing on a change that touches the rules' power files or a workflow the
workflow check did not clear, nor on a change that deputy opened (core.gate `deputy_may`), and a change a deputy opened
is held to its person's standing consent as well as its issue's (core.gate `merge_check`).

The record. Who answered is a person, `alone` (the rules), or now `deputy`: the act's row and its transition say which.
Every act is in the next daily digest (core.notify `digest`), its sampled ones in full. An ask that goes to a person's
deputy (`routed`) keeps the deputy's board account on its row (`data.deputy`, core.asks `Posted`), so the ledger lists the
asks a deputy held without reading the board (`went_to`; an ask from before STK-4985 by its own issue's assignee or a
deputy act on it). A comment of the deputy's on the issue an ask that went to it was asked on (core.asks `own_issue`)
that says no word is a decline (`left`): a row `deputy:<event>` in the state `left`, its first line the reason and the
rest what it checked, whatever its wording; a comment with no word anywhere else is left as it is. A decline said
before the watch read it (before STK-4985, or while the watch was down) is caught once, from the ask's issue's history
on the board (`catch_up`). What a person's deputy did for them, ask by ask, over the last `SHOWN` days, is `record`,
which the Inbox's Your deputy tab draws (cli/inbox.py `deputy_items`, STK-4985).

An escape. A change the deputy passed that a person later sent back: a person's `changes` or `hold` on the issue the
deputy's counted word was on, or a revert of a change of that issue. Its person's deputy is set back at once (the mark
`deputy:back:<person>`, with the escape): its words count as nothing until its row in people.yml changes. New: the
control plane had no deputy and no standing consent (its working agreements' consent block was per issue only).
"""
from __future__ import annotations

import fnmatch
import hashlib
import json
import re
import shlex
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from pathlib import Path

from mandately.core import consent
from mandately.core.events import Actor, Event
from mandately.core.ledger import ALLOWED_BY, DEPUTY, Ledger, Row, Transition

KEY, DEPUTY_KEY = "consent", "deputy"       # people.yml's keys
KINDS = ("scope", "keys", "spend", "action")
KIND = "deputy"                             # a deputy's act: row `deputy:<event id>`
BACK = "deputy:back:"                       # a deputy set back after an escape: deputy:back:<person> -> {at, ref, why, row}
COUNTED, REFUSED, LEFT = "counted", "refused", "left"
RULE, ESCAPE_RULE, LEFT_RULE = "deputy.word", "deputy.escape", "deputy.left"
READ = "deputy:read:"                       # an ask whose issue's history was read once for a decline: <ask row id>
KEEP = timedelta(days=14)                   # how old an open ask may be for `catch_up` to read its issue's history
SHOWN = timedelta(days=7)                   # what a person's deputy did for them, as the Inbox's Your deputy tab lists
                                            # it: the week, and any ask still waiting; older acts are on the Record
                                            # (the owner's look of 2026-12-07: 14 days of acts read as everything)
OWN_LEAD = re.compile(r"^[*_]*left for [^:\n]{1,80}:[*_]*\s*", re.I)   # a deputy's own "Left for <name>:", not its reason
SAMPLE = 10                                 # 1 in SAMPLE of a deputy's counted acts is shown in full in the digest
POWER = ("people.yml", "classes.yml", "sensitive.yml",     # the rules a deputy never changes, in the rules folder:
         "zones.yml", "routing.yml", "keys.yml")             # who holds what, and the reach (zone, seat, keys) it has
NEVER_RIGHT = "ship"                        # the right whose words stay a person's
WORDS = ("release", "go", "hold", "draft")  # the board words a deputy gives; never `class`, `widen`, `appetite` or a
#                                             ship word: a class or consent it set would widen what it may do
SPEND = ("prices.yml", "spend")             # an ask raised by these rules is about spend past a cap: a person's
SETTING = "MANDATELY_DEPUTY_TOKENS"         # the deputies' keys: `<person>.board`, `.github`, `.ssh`, `:`-separated
TOKENS = ("board", "github", "ssh")
ACTION = re.compile(r"^(?:run\s+(?P<run>\S.*)|heal\s+(?P<heal>[\w.-]+)\s+on\s+(?P<kind>[\w.-]+))$", re.I)
AMOUNT = re.compile(r"(\d+(?:\.\d+)?)")
OPERATORS = ";&|<>()"                       # what the shell reads as an operator: never a word a `*` stands for
OPERATOR_WORDS = {";", ";;", "&", "&&", "|", "||", "|&", "(", ")"}  # after one of these comes a command's name
UNSAFE = re.compile(r"[;&|<>()$`\\\n]")         # in a word a `*` never stands for: an operator, a substitution
BOT = Actor("mandately", "Mandately", "bot")


class StandingError(ValueError):
    """A people.yml `consent` or `deputy` entry that does not read: its message names the key."""


@dataclass(frozen=True)
class Deputy:
    person: str             # whom it acts for, as people.yml names them
    board: str              # its board account, as people.yml and the board name it
    zone: str               # its container's zone, zones.yml
    seat: str               # its seat, a file among MANDATELY_SEAT_TOKENS: never lent

    def text(self) -> str:
        return json.dumps({"board": self.board, "zone": self.zone, "seat": self.seat}, sort_keys=True)


@dataclass(frozen=True)
class Judged:
    counted: bool
    word: str               # what it said: a command word, an ask's reply, or a step's reply
    by: str                 # what decided: the standing consent lines that allowed it, or the rule that refused it
    why: str                # in a sentence
    ref: str
    step: Row | None = None     # its person's step, when it is the step's reply


# --- the rules ------------------------------------------------------------------------------------------------------
def parse_standing(raw, named: set[str]) -> dict[str, tuple[str, ...]]:
    """people.yml `consent`: {person or agent: their lines}, each line checked (the module docstring); `named` holds
    everyone people.yml names. Raises StandingError naming the entry."""
    out: dict[str, tuple[str, ...]] = {}
    for who, lines in (raw or {}).items():
        at = f"people.yml: consent.{who}"
        if str(who) not in named:
            raise StandingError(f"{at}: `{who}` is no one people.yml names. Name a person under owner or roles, or an "
                                "agent under agents")
        if isinstance(lines, str):
            lines = [lines]
        kept = []
        for i, line in enumerate(lines or ()):
            problem = _line_problem(str(line))
            if problem:
                raise StandingError(f"{at}[{i}]: {problem}")
            kept.append(" ".join(str(line).split()))
        out[str(who)] = tuple(kept)
    return out


def _line_problem(line: str) -> str | None:
    m = consent.LINE.match(line)
    kind = m["kind"].lower() if m else ""
    if kind not in KINDS:
        return f"`{line}` is no standing consent line: each is `<kind>: <bound>`, the kind one of {', '.join(KINDS)}"
    got = consent.parse(line)
    if kind == "scope" and not got.scope:
        return f"`{line}` names no `<repo>:<path>`"
    if kind == "keys" and got.keys is None:
        return f"`{line}` names no key: name each, or `none`"
    bound = m["bound"].strip()
    if kind == "spend" and not AMOUNT.search(bound):
        return f"`{line}` names no amount, such as `spend: 20 EUR a month`"
    if kind == "action":
        a = ACTION.match(bound.strip("` "))
        if a is None:
            return f"`{line}` is no action: write `action: run <command>` or `action: heal <command> on <kind>`"
        if a["run"] is not None and not a["run"].strip("*? "):
            return f"`{line}` names no exact object: an action names the command it runs"
        if a["run"] is not None and (problem := _run_problem(a["run"])):
            return f"`{line}` {problem}"
    return None


def _run_problem(command: str) -> str | None:
    """Why a run line's command cannot be read word by word (`run_line`), or None: it splits as the shell does, and
    each `*` stands in a plain word, never beside an operator or a substitution, nor for a whole command's name."""
    got = words(command)
    if got is None:
        return "does not read as one command: close each quote"
    for i, w in enumerate(got):
        if "*" not in w:
            continue
        if UNSAFE.search(w.replace("*", "")):
            return f"has `{w}`: a `*` stands for one plain word, never beside an operator or a substitution"
        if (i == 0 or got[i - 1] in OPERATOR_WORDS) and not w.strip("*?"):
            return f"has `{w}` where a command's name goes: name the command it runs"
    return None


def parse(raw, persons: set[str], agents: set[str]) -> tuple[Deputy, ...]:
    """people.yml `deputy`: {person: {board, zone, seat}}, checked: the person is one people.yml gives a right (never
    an agent), and each deputy has its own board account and seat. Raises StandingError naming the entry."""
    out: list[Deputy] = []
    for who, row in (raw or {}).items():
        at = f"people.yml: deputy.{who}"
        if str(who) not in persons or str(who) in agents:
            raise StandingError(f"{at}: `{who}` is no person people.yml gives a right. A deputy acts for the owner or "
                                "a person under roles")
        if not isinstance(row, dict):
            raise StandingError(f"{at}: name its board account, its zone and its seat, such as {{board: "
                                "deputy-ann@wexby.example, zone: deputies, seat: ann}")
        got = {k: str(row.get(k) or "").strip() for k in ("board", "zone", "seat")}
        for k, v in got.items():
            if not v:
                raise StandingError(f"{at}.{k}: name its {'board account' if k == 'board' else k}")
        if got["board"] in persons:
            raise StandingError(f"{at}.board: `{got['board']}` is a person's account. A deputy has its own")
        for d in out:
            if d.board == got["board"] or d.seat == got["seat"]:
                raise StandingError(f"{at}: {d.person}'s deputy has the same {'board account' if d.board == got['board'] else 'seat'}. "
                                    "Each deputy has its own")
        out.append(Deputy(str(who), got["board"], got["zone"], got["seat"]))
    return tuple(out)


def standing(policy, who: str | None) -> consent.Consent | None:
    """The standing consent of `who` (people.yml's name for them), or None when people.yml gives them none."""
    lines = policy.standing_consent.get(policy.person(who)) if who else None
    return consent.parse("\n".join(lines)) if lines else None


def heal_consents(standing_lines: dict[str, tuple[str, ...]], agents: set[str]) -> list[tuple[str, str]]:
    """The (command, finding kind) pairs an agent's `action: heal <command> on <kind>` lines grant: heals.yml
    `consents` as standing consent (STK-4666's grants, now the doctor's lines)."""
    out = []
    for who, lines in standing_lines.items():
        if who not in agents:
            continue
        for line in lines:
            a = ACTION.match(line.split(":", 1)[1].strip().strip("` "))
            if line.lower().startswith("action") and a is not None and a["heal"]:
                out.append((a["heal"], a["kind"]))
    return out


def top(policy) -> str | None:
    """The highest impact class, first in classes.yml's order (core.zoom `_rank`): irreversible or external work,
    whose acts stay a person's."""
    return next(iter(policy.classes), None)


def of_actor(policy, actor_id: str | None) -> Deputy | None:
    """The deputy whose board account `actor_id` is (as people.yml's aliases map it), else None."""
    if not actor_id or not policy.deputies:
        return None
    who = policy.person(actor_id)
    return next((d for d in policy.deputies if who in (d.board, policy.person(d.board)) or actor_id == d.board), None)


def of_person(policy, person: str | None) -> Deputy | None:
    if not person or not policy.deputies:
        return None
    return next((d for d in policy.deputies if d.person == policy.person(person)), None)


def seats(policy) -> set[str]:
    """The deputies' seats, which core.seats never lends."""
    return {d.seat for d in policy.deputies}


def back(ledger: Ledger, d: Deputy) -> dict | None:
    """The escape that set `d` back to its person, while it stands: its row in people.yml has not changed since."""
    mark = json.loads(ledger.marks(BACK).get(BACK + d.person) or "{}")
    return mark if mark and mark.get("row") == d.text() else None


def stands(policy, ledger: Ledger | None, person: str | None) -> Deputy | None:
    """The deputy of `person` while it acts for them: people.yml names one and no escape set it back."""
    d = of_person(policy, person)
    return d if d is not None and (ledger is None or back(ledger, d) is None) else None


def tokens(person: str, kind: str, setting: str | None) -> str:
    """The deputy of `person`'s key of `kind` (board, github or ssh): the file `<person>.<kind>` among those
    MANDATELY_DEPUTY_TOKENS names (`setting`, `:`-separated full paths). Raises LookupError naming what is missing."""
    files = [Path(p.strip()) for p in (setting or "").split(":") if p.strip()]
    found = [f for f in files if f.name == f"{person}.{kind}"]
    if not found:
        raise LookupError(f"{SETTING} names no {person}.{kind}" if files else f"{SETTING} names no file")
    try:
        got = found[0].read_text().strip()
    except OSError as e:
        raise LookupError(f"{found[0]} could not be read ({e.strerror})") from e
    if not got:
        raise LookupError(f"{found[0]} is empty")
    return got


# --- what may count ---------------------------------------------------------------------------------------------------
def _amount(text: str) -> float | None:
    m = AMOUNT.search(text)
    return float(m[1]) if m else None


def within(standing_c: consent.Consent | None, work: consent.Consent | None,
           lines: tuple[str, ...]) -> tuple[bool, str]:
    """Is the work's consent `work` inside the standing consent `standing_c` (its `lines` as written)? (yes, the standing
    lines that cover it) or (no, why)."""
    if standing_c is None:
        return False, "its person has no standing consent (people.yml `consent`)"
    if work is None:
        return False, "the work carries no consent to hold to its person's standing consent"
    used: list[str] = []
    if work.scope is None:
        return False, "the work's consent binds no path, so no standing scope covers it"
    for r, p in work.scope:
        if not consent.inside(standing_c, r, p):
            return False, f"`scope: {r}:{p}` is outside its person's standing consent"
        used += [ln for ln in lines if ln.startswith("scope") and consent.inside(consent.parse(ln), r, p)][:1]
    if work.keys:
        if standing_c.keys is None or [k for k in work.keys if k not in standing_c.keys]:
            out = [k for k in work.keys if standing_c.keys is None or k not in standing_c.keys]
            return False, f"`keys: {', '.join(out)}` is outside its person's standing consent"
        used += [ln for ln in lines if ln.startswith("keys")][:1]
    for kind, bound in work.other:
        if kind == "spend":
            mine = [(ln, _amount(ln)) for ln in lines if ln.startswith("spend")]
            want = _amount(bound)
            ok = [ln for ln, have in mine if have is not None and want is not None and want <= have]
            if not ok:
                return False, f"`spend: {bound}` is more than its person's standing consent allows"
            used.append(ok[0])
        elif kind == "action":
            same = [ln for ln in lines if ln.startswith("action") and
                    " ".join(ln.split(":", 1)[1].split()).strip("` ") == " ".join(bound.split()).strip("` ")]
            if not same:
                return False, f"`action: {bound}` is no action its person's standing consent names"
            used.append(same[0])
    return True, "; ".join(f"`{ln}`" for ln in dict.fromkeys(used)) or "its standing consent"


def words(command: str) -> list[str] | None:
    """`command` as the shell splits it into words and operators (`;`, `&&`, `|`, a redirect, `(`), quotes kept, so
    `'a b'` is one word and `"$(x)"` stays a substitution; None when it does not split (an open quote)."""
    lex = shlex.shlex(command, posix=False, punctuation_chars=OPERATORS)
    lex.whitespace_split, lex.commenters = True, ""
    try:
        return list(lex)
    except ValueError:
        return None


def _any(word: str) -> bool:
    """May a `*` of a run line stand for `word`: a plain word, never an operator, a substitution or a variable?"""
    return not UNSAFE.search(word)


def run_line(lines: tuple[str, ...], command: str | None) -> str | None:
    """The standing consent line that runs a step's `command` unasked (`action: run <command>`), else None. Read word
    by word (`words`): each word of the line is the command's word, and a `*` in one stands for any characters of one
    plain word, never an operator or a substitution (`_any`). A command that is not one line runs on no line."""
    if not command or "\n" in command.strip():
        return None
    said = words(command)
    if said is None:
        return None
    for ln in lines:
        if not ln.lower().startswith("action"):
            continue
        a = ACTION.match(ln.split(":", 1)[1].strip().strip("` "))
        want = words(a["run"]) if a is not None and a["run"] else None
        if want and len(want) == len(said) and all(
                w == s if "*" not in w else _any(s) and fnmatch.fnmatchcase(s, w) for w, s in zip(want, said)):
            return ln
    return None


def _power(c: consent.Consent | None, policy) -> list[tuple[str, str]]:
    """The scope entries of `c`, as (repo, path), that name or cover a power file of the rules (`POWER`) or a path
    sensitive.yml `never_deputy` names."""
    if c is None:
        return []
    return [(r, p) for r, p in c.scope or () if power_held(r, p, policy)]


def power_held(repo: str, path: str, policy) -> list[str]:
    """What the scope entry `repo:path` names or covers that a deputy never answers for: each power file of the rules
    (`POWER`, as `<rules folder><file>`) and each sensitive.yml `never_deputy` pattern it could hold a path of."""
    from mandately.core.policy import RULES
    return [f"{RULES}{f}" for f in POWER if consent.overlaps(path, f"{RULES}{f}")] + \
        [g for g in policy.never_deputy if _overlaps(g, repo, path)]


def _overlaps(entry: str, repo: str, path: str) -> bool:
    """Could the sensitive.yml pattern `entry` (`<repo>:<glob>` or a bare glob) hold a path of the scope entry
    `repo:path`?"""
    m = consent.ENTRY.match(entry)
    if m is None:
        return consent.overlaps(path, entry)
    return consent._same_repo(m["repo"], repo) and consent.overlaps(path, m["path"])


def power_paths(paths: list[str], policy, repo: str | None = None) -> list[str]:
    """The paths of a change a deputy's go never passes: a power file of the rules (`POWER`), in any repository's
    rules folder, or a path sensitive.yml `never_deputy` names (read as `go_paths` are)."""
    from mandately.core.policy import RULES, holds
    return [p for p in paths if any(p == f"{RULES}{f}" or p.endswith(f"/{RULES}{f}") for f in POWER)
            or any(holds(g, p, repo) for g in policy.never_deputy)]


def _own(d: Deputy, row: Row | None, ask: Row | None, policy, ledger: Ledger) -> bool:
    """Is the work or the ask the deputy's own act: it filed the issue, opened one of its changes, or asked the ask?"""
    mine = {d.board, policy.person(d.board)}
    if ask is not None and (ask.data.get("asker_id") in mine or ask.data.get("asked_by") in mine):
        return True
    if row is None:
        return False
    if any(policy.person(str(row.data.get(k) or "")) in mine for k in ("creator", "filed_by")):
        return True                             # an issue it filed, or a step
    key = row.id.removeprefix("board:")
    return any(str(c.data.get("issue") or "").upper() == key and policy.person(str(c.data.get("author") or "")) in mine
               for c in ledger.rows(kind="land", open_only=True))


def _never(d: Deputy, key: str, rows: list[Row | None], ask: Row | None, policy, ledger: Ledger) -> str | None:
    """Why a word of deputy `d` on the work `key` (its `rows`: the issue, or a step and its request) never counts, in
    code (`NEVER`): work of the highest class, a consent that names a power file, or its own act. None otherwise."""
    from mandately.core import engine
    for r in rows:
        if r is not None and r.impact and r.impact == top(policy):
            return f"{r.id.removeprefix('board:')} is class {r.impact}, the highest, whose acts are always a person's"
    if power := _power(engine.consent_of(key, policy, ledger), policy):
        return f"{key}'s consent names {', '.join(p for _, p in power)}, a change only a person agrees to"
    if any(_own(d, r, ask if i == 0 else None, policy, ledger) for i, r in enumerate(rows)):
        return "it is its own act, which it never approves"
    return None


def judge(e: Event, d: Deputy, policy, ledger: Ledger) -> Judged | None:
    """Whether deputy `d`'s comment `e` counts as its person's word (the module docstring), or None when it says no
    word the rules read."""
    from mandately.core import commands, engine, words
    from mandately.core import steps as core_steps
    text, ref = str(e.data.get("text") or ""), e.ref
    step = core_steps.step_row(ledger, ref)
    cmd = commands.parse(text, policy.words)
    reply = None if cmd is not None else words.ask_reply(ref, text, ledger)
    said = core_steps.result(step, text) if step is not None and cmd is None else None
    if cmd is None and reply is None and said is None:
        return None
    word = cmd.word if cmd is not None else reply[0] if reply is not None else said
    refuse = lambda by, why: Judged(False, word, by, why, ref)      # noqa: E731
    if (gone := back(ledger, d)) is not None:
        return refuse(ESCAPE_RULE, f"its deputy was set back to {d.person} after an escape on {gone.get('ref')}, "
                                   "until its row in people.yml changes")
    row = ledger.get(f"board:{ref}")
    if step is not None and said is not None:   # its person's step: the never checks first, on the step's request
        key = str(step.data.get("request") or "").strip().upper() or ref
        if (no := _never(d, key, [step, ledger.get(f"board:{key}")], None, policy, ledger)) is not None:
            return refuse(RULE, no)
        if core_steps.owner(policy, step) != d.person:
            return refuse(RULE, f"the step is not {d.person}'s")
        if not step.data.get("command"):
            return refuse(RULE, "the step has no command, so it is a person's hand, which no standing consent line "
                                "runs")
        line = run_line(policy.standing_consent.get(d.person, ()), step.data.get("command"))
        if line is None:
            return refuse(RULE, f"no standing consent line of {d.person}'s runs its command")
        return Judged(True, word, f"`{line}`", "its person's step", ref, step)
    if cmd is not None and cmd.targets:
        return refuse(RULE, "it was said for other issues, which a deputy never does")
    right = cmd.right if cmd is not None else (reply[1].data.get("needs") or "decide")
    if right == NEVER_RIGHT or policy.right(right) == NEVER_RIGHT:
        return refuse(RULE, "`ship` is always a person's")
    if cmd is not None and cmd.word not in WORDS:
        return refuse(RULE, f"`{cmd.word}` is always a person's: a deputy says only {', '.join(WORDS)}")
    if consent.bounds_reply(text) is not None:
        return refuse(RULE, "widening consent is always a person's")
    from mandately.core import asks
    if any(str(a.data.get("rule") or "").startswith(SPEND) for a in asks.waiting(ref, ledger)):
        return refuse(RULE, "an ask about spend past a cap is open on it, and that spend is always a person's")
    if (no := _never(d, ref, [row], reply[1] if reply is not None else None, policy, ledger)) is not None:
        return refuse(RULE, no)
    work = engine.consent_of(ref, policy, ledger)
    if cmd is not None and cmd.word not in ("hold",) and not policy.has_role(d.person, policy.right(right) or right):
        return refuse(RULE, f"{d.person} does not hold `{right}`")
    if reply is not None and d.person not in (reply[1].data.get("who") or []) and \
            not policy.has_role(d.person, policy.right(right) or right):
        return refuse(RULE, f"the ask is not {d.person}'s")
    ok, by = within(standing(policy, d.person), work, policy.standing_consent.get(d.person, ()))
    return Judged(True, word, by, f"inside {d.person}'s standing consent", ref) if ok else refuse(RULE, by)


def sampled(event_id: str) -> bool:
    """Is the act shown in full in the digest: 1 in SAMPLE, picked by its event's own id, so a replay picks the same."""
    return int(hashlib.sha256(event_id.encode()).hexdigest(), 16) % SAMPLE == 0


def stand_in(e: Event, policy, ledger: Ledger, record: bool = True) -> Event:
    """Deputy `e`: the event as its person's word when it counts, its data naming the deputy and what allowed it, else
    as it came. Records the act once (`record`; a replay of the board, core.brief, records nothing of its own)."""
    if not policy.deputies or e.source != "board" or e.kind != "issue.comment" or e.data.get("edited"):
        return e
    d = of_actor(policy, e.actor.id)
    if d is None:
        return e
    got = judge(e, d, policy, ledger)
    if got is None:
        if record:
            leave(e, d, policy, ledger)         # no word: on an ask that went to it, a decline
        return e
    if record:
        _record(e, d, got, ledger)
    if not got.counted:
        return e
    person = Actor(d.person, d.person, "person")
    if got.step is not None:                    # the step's reply: what its person's own reply gives (core.steps)
        from mandately.core import steps as core_steps
        step, text = got.step, str(e.data.get("text") or "")
        key, base = step.id.removeprefix("board:"), {"step_id": step.id.removeprefix("board:"),
                                                     "request": step.data.get("request"), DEPUTY: d.board,
                                                     ALLOWED_BY: got.by}
        if got.word == "ok" and core_steps.lacks(step.data.get("expected"), text, step.data.get("command")):
            return Event("board", core_steps.UNMATCHED, e.at, key, person,
                         {**base, "reply": str(step.data.get("reply") or "done"),
                          "expected": step.data["expected"]}, id=e.id)
        return Event("board", "step.closed", e.at, key, person, {**base, "result": got.word}, id=e.id)
    return replace(e, actor=person, data={**e.data, DEPUTY: d.board, ALLOWED_BY: got.by})


def _record(e: Event, d: Deputy, got: Judged, ledger: Ledger) -> None:
    rid = f"{KIND}:{e.id}"
    if ledger.get(rid) is not None:
        return
    state = COUNTED if got.counted else REFUSED
    row = Row(id=rid, kind=KIND, state=state, opened=e.at, updated=e.at, closed=e.at, refs=[f"board:{got.ref}"],
              data={"person": d.person, "deputy": d.board, "word": got.word, "ref": got.ref, "by": got.by,
                    "why": got.why, "answered_by": "deputy", "sampled": got.counted and sampled(e.id),
                    "text": str(e.data.get("text") or "")[:500]})
    ledger.put(row)
    ledger.record(Transition(rid, e.at, state, e.actor.id, "agent", event=e.id, verdict="proceed" if got.counted
                             else "refuse", rule=RULE, reason=f"{d.board} said `{got.word}` on {got.ref} for "
                             f"{d.person}: " + (f"counted as {d.person}'s word, allowed by {got.by}." if got.counted
                                                else f"it counts for nothing, and the work stays {d.person}'s: "
                                                     f"{got.why}."),
                             data={"deputy": d.board, "person": d.person, "by": got.by}))


# --- the asks that went to it ----------------------------------------------------------------------------------------
def went_to(ask: Row, policy, ledger: Ledger) -> str | None:
    """The board account of the deputy `ask` went to (`routed`), as its row keeps it (`data.deputy`); for an ask from
    before rows kept it, the deputy its own issue is assigned to, or one whose act is on that issue while it was open.
    None for an ask that went to its person."""
    if ask.data.get(DEPUTY):
        return str(ask.data[DEPUTY])
    if not policy.deputies:
        return None
    from mandately.core import asks
    on = asks.own_issue(ask)
    held = ledger.get(f"board:{ask.data['child']}") if ask.data.get("child") else None
    d = of_actor(policy, str(held.data.get("assignee") or "")) if held is not None else None
    if d is None and on:
        d = next((of_person(policy, str(a.data.get("person"))) for a in ledger.rows(kind=KIND)
                  if str(a.data.get("on") or a.data.get("ref") or "").upper() == on.upper() and a.opened >= ask.opened
                  and (ask.closed is None or a.opened <= ask.closed)), None)
    return d.board if d is not None else None


def asked_of(d: Deputy, ref: str, policy, ledger: Ledger) -> Row | None:
    """The newest open ask that went to deputy `d` and was asked on issue `ref` (core.asks `own_issue`), else None."""
    from mandately.core import asks
    found = [r for r in ledger.rows(kind="ask", open_only=True) if r.closed is None and r.state == "open"
             and str(asks.own_issue(r) or "").upper() == ref.upper() and went_to(r, policy, ledger) == d.board]
    return max(found, key=lambda r: (r.opened, r.id)) if found else None


def leave(e: Event, d: Deputy, policy, ledger: Ledger) -> Row | None:
    """Deputy `d`'s comment `e`, which says no word, on the issue an ask that went to it was asked on: a decline, the
    act `left`, its first line the reason (`why`) and the rest what it checked (`checked`), whatever its wording. The
    ask stays open with its person; a leading "Left for <name>:" (`OWN_LEAD`) is dropped from the reason, which every
    screen puts after its own words. None, recording nothing, for a comment anywhere else, one recorded before, or one
    a Mandately tool posted (core.asks `TOOLS_MARKS`: an ask or a plan is the tool's, never a decline, STK-5303)."""
    from mandately.core import asks
    ask = asked_of(d, e.ref, policy, ledger)
    rid = f"{KIND}:{e.id}"
    text = str(e.data.get("text") or "").strip()
    if ask is None or ledger.get(rid) is not None or asks.from_tool(text, asks.TOOLS_MARKS):
        return None
    first, _, rest = text.partition("\n")
    why = OWN_LEAD.sub("", " ".join(first.split()), count=1).rstrip(".") or "it said no word"
    work = ask.refs[0].removeprefix("board:") if ask.refs else e.ref
    row = Row(id=rid, kind=KIND, state=LEFT, opened=e.at, updated=e.at, closed=e.at,
              refs=list(dict.fromkeys([f"board:{work}", f"board:{e.ref}"])),
              data={"person": d.person, "deputy": d.board, "word": None, "ref": work, "on": e.ref, "ask": ask.id,
                    "by": LEFT_RULE, "why": why[:300], "checked": rest.strip()[:2000], "answered_by": "deputy",
                    "sampled": False, "text": text[:500]})
    ledger.put(row)
    ledger.record(Transition(rid, e.at, LEFT, e.actor.id, "agent", event=e.id, verdict="record", rule=LEFT_RULE,
                             reason=f"{d.board} left the ask on {work} for {d.person}: {why}. It stays {d.person}'s.",
                             data={"deputy": d.board, "person": d.person, "ask": ask.id}))
    return row


def catch_up(board, policy, ledger: Ledger, now: datetime) -> int:
    """A decline said before the watch read it: for each open ask that went to a deputy in the last `KEEP` days, read
    the history of the issue it was asked on once (the mark `READ`), and record each comment of that deputy's since
    the ask opened that says no word (`leave`). Reads the board only; how many it recorded."""
    if not policy.deputies:
        return 0
    from mandately.core import asks
    read, n = ledger.marks(READ), 0
    for ask in list(ledger.rows(kind="ask", open_only=True)):
        on = asks.own_issue(ask)
        if ask.closed is not None or ask.state != "open" or not on or READ + ask.id in read or \
                ask.opened < now - KEEP:
            continue
        d = next((x for x in policy.deputies if x.board == went_to(ask, policy, ledger)), None)
        if d is None:
            continue
        try:
            said = board.history(on)
        except NotImplementedError:
            said = []
        except Exception:  # noqa: BLE001 - a board that did not answer is asked again on the next pass
            continue
        for e in said:
            if e.kind == "issue.comment" and not e.data.get("edited") and e.at >= ask.opened and \
                    of_actor(policy, e.actor.id) == d and judge(e, d, policy, ledger) is None:
                n += leave(e, d, policy, ledger) is not None
        ledger.set_mark(READ + ask.id, now.isoformat())
    return n


# --- what it did for its person -----------------------------------------------------------------------------------------
@dataclass(frozen=True)
class Entry:
    """One thing a person's deputy did for them, as the Inbox's Your deputy tab shows it: an ask that went to it, with
    the acts it took on it, or an act on no such ask. `state` is the last that holds: `back` (an escape set it back on
    this act), `counted`, `left`, `refused`, or `with` (the ask waits on the deputy, nothing said yet)."""
    state: str
    at: datetime                # its newest moment: its act's, else when the ask opened
    ask: Row | None
    act: Row | None             # the act that decides its state, None while it waits on the deputy
    escape: Transition | None = None    # the escape that set the deputy back on `act`


def _escape(act: Row, ledger: Ledger) -> Transition | None:
    return next((t for t in ledger.transitions(act.id) if t.rule == ESCAPE_RULE), None)


def record(policy, ledger: Ledger, person: str, now: datetime) -> list[Entry]:
    """What `person`'s deputy did for them over the last `SHOWN` days, newest first: each ask that went to it (`went_to`)
    with the acts on the issue it was asked on while it was open, and each act on no such ask. An ask its deputy never
    acted on that closed is left out: it did nothing for them there."""
    d = of_person(policy, person)
    if d is None:
        return []
    from mandately.core import asks
    since = now - SHOWN
    acts = [a for a in ledger.rows(kind=KIND) if a.data.get("person") == d.person]
    used: set[str] = set()
    out: list[Entry] = []
    for ask in ledger.rows(kind="ask"):
        if ask.closed is not None and ask.closed <= since or went_to(ask, policy, ledger) != d.board:
            continue                            # an ask still open is listed however old: it still waits
        on = str(asks.own_issue(ask) or "").upper()
        mine = sorted((a for a in acts if a.data.get("ask") == ask.id or (
            not a.data.get("ask") and str(a.data.get("on") or a.data.get("ref") or "").upper() == on
            and a.opened >= ask.opened and (ask.closed is None or a.opened <= ask.closed))), key=lambda a: (a.opened, a.id))
        used |= {a.id for a in mine}
        if not mine and ask.closed is not None:
            continue
        out.append(_entry(ask, mine, ledger))
    out += [_entry(None, [a], ledger) for a in acts if a.id not in used and a.opened > since]
    return sorted(out, key=lambda x: (x.at, x.ask.id if x.ask else x.act.id), reverse=True)


def _entry(ask: Row | None, mine: list[Row], ledger: Ledger) -> Entry:
    for a in reversed(mine):
        if a.state == COUNTED and (t := _escape(a, ledger)) is not None:
            return Entry("back", t.at, ask, a, t)
    last = next((a for a in reversed(mine) if a.state == COUNTED), None) or (mine[-1] if mine else None)
    if last is None:
        return Entry("with", ask.opened, ask, None)
    return Entry(last.state, last.opened, ask, last)


def left_reason(ask: Row, ledger: Ledger) -> str | None:
    """Why the deputy left `ask` for its person, the newest decline's reason, while the ask waits; else None."""
    if ask.closed is not None:
        return None
    found = [a for a in ledger.rows(kind=KIND) if a.state == LEFT and a.data.get("ask") == ask.id]
    return str(max(found, key=lambda a: (a.opened, a.id)).data.get("why") or "") if found else None


# --- the escape --------------------------------------------------------------------------------------------------------
def escaped(e: Event, policy, ledger: Ledger) -> list[str]:
    """A person sent back what a deputy passed (the module docstring): set each such deputy back to its person at once.
    The people whose deputy it set back."""
    from mandately.core import commands
    if not policy.deputies or of_actor(policy, e.actor.id) is not None or (e.data or {}).get(DEPUTY):
        return []                               # a deputy's own word never sends its own acts back
    refs: set[str] = set()
    if e.kind == "change.reverted":
        row = ledger.get(f"git:{e.ref}")
        issue = str((row.data.get("issue") if row is not None else None) or e.data.get("issue") or "")
        refs = {issue.upper()} if issue else set()
        what = f"the revert of {e.ref}"
    elif e.source == "board" and e.kind == "issue.comment" and e.actor.type == "person":
        text = str(e.data.get("text") or "").strip()
        cmd = commands.parse(text, policy.words)
        first = text.split(None, 1)[0].lower().rstrip(":") if text else ""
        if (cmd is not None and cmd.word == "hold") or first == "changes":
            refs = {e.ref, *((cmd.targets if cmd is not None else ()) or ())}
            what = f"{policy.person(e.actor.id)}'s `{'hold' if first != 'changes' else 'changes'}` on {e.ref}"
    if not refs:
        return []
    out = []
    for act in ledger.rows(kind=KIND):
        if act.state != COUNTED or str(act.data.get("ref") or "").upper() not in {r.upper() for r in refs} or \
                act.opened > e.at:
            continue
        d = of_person(policy, str(act.data.get("person")))
        if d is None or back(ledger, d) is not None or d.person in out:
            continue
        ledger.set_mark(BACK + d.person, json.dumps({"at": e.at.isoformat(), "ref": act.data.get("ref"),
                                                     "why": what, "act": act.id, "row": d.text()}))
        ledger.record(Transition(act.id, e.at, COUNTED, BOT.id, BOT.type, from_state=COUNTED, event=f"{e.id}:escape",
                                 verdict="record", rule=ESCAPE_RULE,
                                 reason=f"An escape: {what} sent back what {d.board} passed for {d.person}. Its words "
                                        f"count as nothing until its row in people.yml changes.",
                                 data={"person": d.person}))
        out.append(d.person)
    return out


# --- the routing ------------------------------------------------------------------------------------------------------
def routed(policy, ledger: Ledger | None, person: str | None, needs: str | None = None,
           impact: str | None = None, ref: str | None = None) -> Deputy | None:
    """The deputy an ask for `person` about issue `ref` goes to on the board instead of them: one stands for them, the
    ask is not for a word a deputy never gives (`ship`, class A), and, where the ledger holds the issue, its consent
    names no power file and is inside their standing consent, so the deputy's answer can count. Else None: it goes to
    the person, as before (`route` says why)."""
    return route(policy, ledger, person, needs, impact, ref)[0]


def route(policy, ledger: Ledger | None, person: str | None, needs: str | None = None,
          impact: str | None = None, ref: str | None = None) -> tuple[Deputy | None, str | None]:
    """(the deputy `routed` gives, None), or (None, why an ask for `person` stays off their deputy) when people.yml names
    one for them: a word only a person gives, class A work, the deputy set back after an escape, a scope line of the
    work's consent that covers a power file or a `never_deputy` path (named), or a consent outside their standing
    consent (`within`'s reason). (None, None) when nobody stands for them. The Inbox shows the reason on the ask's card
    (cli/inbox.py `KEPT_LINE`, STK-5242). New: the control plane had no deputy."""
    d = of_person(policy, person)
    if d is None:
        return None, None
    if needs is not None and (needs == NEVER_RIGHT or policy.right(needs) == NEVER_RIGHT):
        return None, f"it asks for `{needs}`, a word only a person gives"
    if impact is not None and impact == top(policy):
        return None, f"it is class {impact} work, the highest, whose words are always a person's"
    if ledger is not None and (b := back(ledger, d)) is not None:
        return None, f"the deputy was set back after an escape ({str(b.get('why') or '').rstrip('.')}) until its " \
                     "row in people.yml changes"
    if ledger is None or not ref or ledger.get(f"board:{ref}") is None:
        return d, None
    from mandately.core import engine
    work = engine.consent_of(ref, policy, ledger)
    if power := _power(work, policy):
        lines = ", ".join(f"`scope: {r}:{p}`" for r, p in power)
        return None, f"{ref}'s consent has {lines}, which covers a path only a person agrees to (sensitive.yml " \
                     "`never_deputy`, or the rules' power files)"
    ok, why = within(standing(policy, d.person), work, policy.standing_consent.get(d.person, ()))
    return (d, None) if ok else (None, why)


def kept_from(ask: Row, person: str, policy, ledger: Ledger) -> str | None:
    """Why the open ask on `person`'s Inbox stayed off their deputy (`route`), for its card there; None when it went to
    the deputy (`went_to`), nobody stands for them, or it is an ask of a role or one on an issue filed for it alone
    (core.asks `facts`' `deputy` never routes those)."""
    if ask.closed is not None or of_person(policy, person) is None or ask.data.get("to_role") or \
            ask.data.get("on_issue") or went_to(ask, policy, ledger) is not None:
        return None
    work = ledger.get(ask.refs[0]) if ask.refs else None
    return route(policy, ledger, person, ask.data.get("needs"), work.impact if work is not None else ask.impact,
                 ask.refs[0].removeprefix("board:") if ask.refs else None)[1]


def board_ids(board, policy, deputy: Deputy) -> list[str]:
    """The board's id for `deputy`'s account, a member or an agent, when the board has it."""
    return [a.id for a in board.people() if a.id == deputy.board or policy.person(a.id) == deputy.board][:1]


# --- the digest -------------------------------------------------------------------------------------------------------
def acts(ledger: Ledger, since: datetime, until: datetime) -> list[Row]:
    return sorted((r for r in ledger.rows(kind=KIND) if since < r.opened <= until), key=lambda r: (r.opened, r.id))


def digest_lines(ledger: Ledger, since: datetime, until: datetime) -> list[str]:
    """The deputies' acts of the window, by person, for the daily digest: one line each, a sampled one in full, each
    ask a deputy left for its person with the reason, and each escape."""
    rows = acts(ledger, since, until)
    if not rows:
        return []
    out = []
    for person in dict.fromkeys(str(r.data.get("person")) for r in rows):
        mine = [r for r in rows if r.data.get("person") == person]
        n = sum(r.state == COUNTED for r in mine)
        out.append(f"{person}'s deputy acted {len(mine)} time{'s' if len(mine) != 1 else ''}, {n} counted:")
        for r in mine:
            d = r.data
            line = f"- {d.get('ref')}: left for {person}: {d.get('why')}." if r.state == LEFT else \
                f"- {d.get('ref')}: `{d.get('word')}`, " + (f"counted under {d.get('by')}." if r.state == COUNTED
                                                            else f"refused: {d.get('why')}.")
            if d.get("sampled"):
                line += f" In full: {d.get('deputy')} said \"{' '.join(str(d.get('text') or '').split())}\"."
            out.append(line)
    return out


def recent_back(ledger: Ledger, since: datetime) -> list[str]:
    """The escapes since `since`, for the digest."""
    out = []
    for name, value in ledger.marks(BACK).items():
        m = json.loads(value or "{}")
        if m and datetime.fromisoformat(m["at"]) > since:
            out.append(f"- {name.removeprefix(BACK)}'s deputy was set back: {m.get('why')}.")
    return out

