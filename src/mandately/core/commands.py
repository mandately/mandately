# SPDX-License-Identifier: BUSL-1.1
"""The words a person types on the board or a pull request to decide: `release`, `go`, `hold`, `ship`, after a
deploy that failed, `rollback` and `rollforward` (core.shipper), `appetite <n>` (core.appetite), and before a request's
release, `draft` (core.dispatch `drafts`).

A command is the word alone on a comment's first line, in any case, with or without the backticks or bold it was
copied with (`go` and **go** count), and may end in `.` or `!`. A note follows on the same line after a colon or a
spaced hyphen (`go: looks right`, `hold - checking the logs`), or on the lines below. A sentence that only starts with
the word is no command: "Go through the logs", "Release notes are in" and "Hold on" decide nothing.

The word may name the issues it is for, by key, separated by spaces or commas, before any note: `release STK-2699
STK-2700` said on one issue is said for each of them (`targets`). Anything else after the word is still a sentence:
"release STK-12 notes are in" decides nothing. A key the board stored as a link (Multica keeps a typed `STK-144` as
`[STK-144](mention://issue/...)`) reads as the key, and the bold or italic an editor puts around a key or a comma
(`STK-1**,** STK-2`, `_STK-1_`) is read through (STK-3317: a release of four issues on STK-151 decided nothing). `ship` may also name changes, by the ledger's ref
(`ship acme/api#12`, `ship acme/api@0123456789ab` for a commit no pull request brought: `changes`): a change whose
title and branch name no issue is its own request at `ship` (core.shipper). `ship all` names no issue: it is a `ship`
for every request that waits for one when it is said (`every`, core.shipper `heard`), the control plane's `ship all`
(its cp/grammar.py:93); "ship all of it" is a sentence.

`class <name>` sets the class of the work it is said on (`klass`, core.engine): `class expedite`, typed `class:
expedite` too, the colon read as the space, and a hyphen in the name as its underscore (`fixed-date`). Which names it
takes are the team's rules (classes.yml `work_classes`), checked by the engine; it needs the right to `class`
(`release` while people.yml names no `class`, core.policy `RIGHTS`). The control plane's `class <c>` (its
tools/inbox_keeper.py:85). Without a name it is a sentence.

`widen` answers the merge check's consent ask (core.gate): the lines it names, the paths or keys a change needs beyond
its issue's consent, join that consent as the speaker's own, written by Mandately (core.engine `_take_widen`). It
needs the right to `release`, and is said on the issue the ask waits on, on the ask's own issue, or naming that issue
as `release` does. With no such ask open there it is refused, and widens nothing (STK-3326, the owner 2026-11-14:
"to widen it later, on a held path, the ask's reply is one word ... and the system writes the lines").

`rollback` and `rollforward` may also be typed as two words (`roll back`, `roll forward`); they need the right to
`ship`, and may name the issues whose deploy they are for, as `release` does (`rollback STK-12`). "Roll back the
migration first" is a sentence, and decides nothing.

`repin`, with ship.yml `pin`, needs the right to `ship` too: said on the issue a `ship` was said on (or its ask
issue), or naming it (`repin STK-12`), main as it is now becomes the pin of that `ship`'s repositories none of whose
deploys started, and the `ship` is asked again; said on the issue of an ask that offered it, it is for the train that
ask is about (core.shipper `_repin`, `_repin_issues`; the control plane's `repin`, its tools/shipper.py:601-657). Only a person says
it: an agent may say `hold` alone (core.engine), so the control plane's Conductor, which set it as metadata, has no way
to here.

`appetite` takes a whole number of agent runs after it (`appetite 20`, `n`), and needs the right to `appetite`
(`release` while people.yml names no `appetite`, core.policy `RIGHTS`): it gives the request it is said on that many
runs from then (core.appetite). Without a number it is a sentence, and so
is "appetite for more"; `appetite 0` is read, and the engine refuses it.

`draft` needs the right to `release` too: on a request that is not released yet, it gives the request to the Planner
once, to draft its playbook, class, kind and consent (core.plans), the one exception to "only released work is
assigned to an agent" (decision UI16, STK-3118). It starts no work and lifts no hold. The Planner's own draft comment
("Draft for WX-7, for ...") is a sentence, and decides nothing.

A team may name its own words for a command (lifecycle.yml `words:`, such as `expedite` for `release`); the engine
passes them in, and the command is the one the word stands for. Said by its own word, a command needs the right of
that word's name (`expedite`), which is the command's own right while people.yml names no such role (core.policy
`right`): the control plane gave `expedite` as a right of its own (policy/people.json:10).

`hold` needs the right to `hold`, which is anyone people.yml names (the owner or anyone a role lists) while it names no
`hold` role, and an agent may say it too (core.engine).

A comment whose first word is a command word that `parse` reads as a sentence is a near miss (`near_miss`): the word
and the text after it that could not be read, for the one reply that says so (core.intake).

A phase's own exit word (playbooks.yml `exit`: `ok`, `changes`, `on`, `stay_off`, `park`, `drop`, `adopt`, `stay`,
`stop`, or a team's own) is no command: `answer` reads it with the same grammar, given the words the issue's playbook
ends a phase on (core.phases `answer`). A word written with an underscore may be typed with a space (`stay off`).

A comment Mandately posted itself is no word for any reader, whatever its first line (`unsaid`, STK-5239): its box
replies open with `` `up`: `` and `` `down`: ``, and seven were refused as words in 30 days, each a false `refused`
finding. It is known by its id, kept as a POSTED mark when the watch's pass posts it (core.rerun `Gated`), or by its
last line, lifecycle.yml `signature`; never by its account, which host sessions post from too.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, replace

from mandately.core.events import Event

COMMANDS = {
    "release": "release",   # start work that needs a person's release
    "go": "go",             # approve a held change, or an ask
    "hold": "hold",         # stop: nothing new starts until a word lifecycle.yml `hold.lifted_by` names
    "ship": "ship",         # ship to users
    "rollback": "ship",     # after a failed deploy: put back what ran before it (core.shipper)
    "rollforward": "ship",  # after a failed deploy: keep it, and ship the fix with the next `ship`
    "repin": "ship",        # with ship.yml `pin`: main as it is now becomes the pin of a `ship` none of whose deploys
    #                         started (core.shipper `_repin`)
    "appetite": "appetite",  # `appetite <n>`: n more agent runs for the request, from now (core.appetite)
    "draft": "release",     # before its release: the request goes to the Planner once, to draft it (core.dispatch)
    "class": "class",       # `class <name>`: the class of the work it is said on (core.engine), from classes.yml
    "widen": "release",     # on the merge check's consent ask: the lines it names join the issue's consent (core.engine)
}
_STRIP = re.compile(r"^[\s*_`~.!]+|[\s*_`~]+$")
_FIRST = re.compile(r"^[\s*_`~>]*(?P<word>[A-Za-z]+)[*_`~]*[.!]*(?P<rest>.*)$")
KEY = r"[A-Z][A-Z0-9_]*-\d+"
CHANGE = r"[A-Za-z0-9][\w.-]*(?:/[\w.-]+)?(?:#\d+|@[0-9a-f]{7,40})"     # a change: <repo>#<n>, <repo>@<sha>
_EM = r"[*_]*"                  # an editor's bold or italic around a key or a comma: STK-1**,** or _STK-1_
_SEP = rf"(?:\s*{_EM}\s*,\s*{_EM}\s*|\s+)"
_TARGETS = re.compile(rf"^(?P<keys>{_EM}{KEY}{_EM}(?:{_SEP}{_EM}{KEY}{_EM})*)(?!\w)[.!]*\s*(?P<rest>.*)$")
_ANY = rf"(?:{CHANGE}|{KEY})"
_SHIP_TARGETS = re.compile(rf"^(?P<keys>{_EM}{_ANY}{_EM}(?:{_SEP}{_EM}{_ANY}{_EM})*)(?!\w)[.!]*\s*(?P<rest>.*)$")
_KEY_LINK = re.compile(rf"\[(?P<key>{KEY})\]\([^)\s]*\)")   # [STK-144](mention://issue/...) -> STK-144
_ROLL = re.compile(r"^\s+(?P<way>back|forward)\b(?P<rest>.*)$", re.I)     # `roll back`, `roll forward`
_RUNS = re.compile(r"^(?P<n>\d+)\b[*_`~]*[.!]*\s*(?P<rest>.*)$")          # `appetite 20`, **appetite 20**
_ALL = re.compile(r"^all\b[*_`~]*[.!]*\s*(?P<rest>.*)$", re.I)            # `ship all`
_CLASS = re.compile(r"^:?\s*[*_`~]*(?P<name>[A-Za-z][\w-]*)\b[*_`~]*[.!]*\s*(?P<rest>.*)$")   # `class expedite`


@dataclass(frozen=True)
class Command:
    word: str               # one of COMMANDS
    right: str              # the right it needs (core.policy `right` reads it): the command's, or a team word's
    note: str = ""
    targets: tuple[str, ...] = ()   # the issues it names, by key, when it is said for them on another one
    changes: tuple[str, ...] = ()   # the changes a `ship` names, by ref: <repo>#<n> or <repo>@<sha>
    n: int | None = None            # `appetite`: the agent runs it gives
    every: bool = False             # `ship all`: every request that waits for a `ship` when it is said
    klass: str | None = None        # `class <name>`: the name, lower case, a hyphen read as `_`


POSTED = "posted:"   # a mark per comment the watch's pass posted, by the board's id of it, until the pass reads it back


def unsaid(event: Event, policy, ledger) -> Event:
    """`event` as the pass's readers take it (core.watch `run_once`): a comment Mandately posted itself without its
    text, so none takes a word, an ask's reply, a look or a consent block from it; its own record stands. Its id's
    POSTED mark is dropped as it is read: an event read again is recorded already, so no reader takes it twice."""
    mark = POSTED + event.id.partition(":")[2]      # the board's event id is `<board>:<comment id>`
    signed = str(event.data.get("text") or "").strip().rsplit("\n", 1)[-1].strip() == policy.signature   # None: none
    if event.kind != "issue.comment" or not (signed or ledger.marks(mark).get(mark)):
        return event
    ledger.set_mark(mark, None)
    return replace(event, data={**event.data, "text": ""})


def parse(text: str, words: dict[str, str] | None = None) -> Command | None:
    """The command a comment carries, or None. `words` maps a team's own word to the command it stands for."""
    return _read(text, words)[1]


def near_miss(text: str, words: dict[str, str] | None = None) -> tuple[str, str] | None:
    """(the word as typed, in lower case, `rollback` for `roll back`; the text after it that could not be read) when a
    comment's first word is a command word, a team's own included, and `parse` reads the comment as a sentence:
    "release this once the tests pass". Else None."""
    said, cmd, unread = _read(text, words)
    return (said, unread) if said and cmd is None else None


def _read(text: str, words: dict[str, str] | None) -> tuple[str, Command | None, str]:
    """(the first word as typed when it stands for a command, else ""; the command read, or None; the text after the
    word that made the comment a sentence). What `parse` and `near_miss` both read, so they never differ."""
    lines = [ln for ln in (text or "").strip().splitlines() if ln.strip()]
    if not lines:
        return "", None, ""
    m = _FIRST.match(_KEY_LINK.sub(r"\g<key>", lines[0]).strip())
    said = m.group("word").lower() if m else ""
    rest = m.group("rest") or "" if m else ""
    roll = _ROLL.match(rest) if said == "roll" else None
    if roll:
        said, rest = f"roll{roll.group('way').lower()}", roll.group("rest")
    word = said if said in COMMANDS else (words or {}).get(said, "")
    if word not in COMMANDS:
        return "", None, ""
    right = said if said != word else COMMANDS[word]    # a team's own word needs the right of its name
    rest = _STRIP.sub("", rest).strip()
    targets: tuple[str, ...] = ()
    changes: tuple[str, ...] = ()
    n = None
    every, klass = False, None
    if word == "appetite":
        runs = _RUNS.match(rest)
        if runs is None:
            return said, None, rest             # `appetite` with no number: a sentence
        n, rest = int(runs.group("n")), runs.group("rest")
    if word == "class" and said == "class":
        named = _CLASS.match(rest)
        if named is None:
            return said, None, rest             # `class` with no name: a sentence
        klass, rest = named.group("name").lower().replace("-", "_"), named.group("rest")
    if word == "ship" and said == "ship" and (alone := _ALL.match(rest)):
        if alone.group("rest") and not alone.group("rest").startswith((":", "- ")):
            return said, None, rest             # "ship all of it": a sentence
        every, rest = True, alone.group("rest")
    named = None if word in ("appetite", "class") or every else \
        (_SHIP_TARGETS if word == "ship" else _TARGETS).match(rest)
    if named:
        keys = [x.strip("*_") for x in re.split(r"[\s,]+", named.group("keys"))]
        targets = tuple(dict.fromkeys(x for x in keys if re.fullmatch(KEY, x)))
        changes = tuple(dict.fromkeys(x for x in keys if x and not re.fullmatch(KEY, x)))
        rest = named.group("rest")
    if rest and not (rest.startswith(":") or rest.startswith("- ")):
        return said, None, rest                 # the word starts a sentence: no command
    note = " ".join([rest.lstrip(":-").strip(), *[ln.strip() for ln in lines[1:]]]).strip()
    return said, Command(word, right, note, targets, changes, n, every, klass), ""


MORE = "more"   # on a word's record: its comment carries more than the word (`more`), so its run has work to do
_BARE = re.compile(rf"#?\d+|[0-9a-f]{{7,40}}|{CHANGE}|{KEY}", re.I)     # a number, a sha, a change, an issue key


def more(rest: str, policy) -> bool:
    """Does `rest`, what a comment says after the word Mandately read in it (a command's `note`, or what follows the
    reply an ask took: core.asks `_rest`), hold anything for an agent? Only issue keys, a number, a class (the work's,
    classes.yml `work_classes`, or an impact class) or a sha leave it the word alone, as the agents' rule reads "only a
    word"; findings under a `go`, or the points of a `changes:`, are the agent's to read (STK-5973: two Conductor's
    runs on such a `changes:` were counted as runs the wake hook failed to end, `word_runs`). The control plane's bare
    command (tools/inbox_keeper.py:113-119 `script_command`, which its appetite count left out) took no prose after the
    word on its line, and read no line below it; here the lines below count too, as the agents' rule reads them."""
    words = (w.strip("*_`~.,!:;()-") for w in _KEY_LINK.sub(r"\g<key>", rest).split())
    return any(w and not _BARE.fullmatch(w) and w.lower() not in policy.work_classes and w.upper() not in policy.classes
               for w in words)


def answer(text: str, words: set[str] | tuple[str, ...]) -> tuple[str, str] | None:
    """(the word, its note) when a comment's first line is one of `words` alone, a phase's exit words that are no
    command, as `parse` reads a command; else None. `stay off` and `stay_off` are both `stay_off`."""
    lines = [ln for ln in (text or "").strip().splitlines() if ln.strip()]
    m = _FIRST.match(lines[0].strip()) if lines else None
    if m is None:
        return None
    said, rest = m.group("word").lower(), m.group("rest") or ""
    two = re.match(r"^[\s_]*(?P<second>[A-Za-z]+)\b[*_`~]*[.!]*(?P<rest>.*)$", rest)
    if two and f"{said}_{two.group('second').lower()}" in words:
        said, rest = f"{said}_{two.group('second').lower()}", two.group("rest")
    if said not in words or said in COMMANDS:
        return None
    rest = _STRIP.sub("", rest).strip()
    if rest and not (rest.startswith(":") or rest.startswith("- ")):
        return None                             # the word starts a sentence: "Ok, I will look" decides nothing
    return said, " ".join([rest.lstrip(":-").strip(), *[ln.strip() for ln in lines[1:]]]).strip()
