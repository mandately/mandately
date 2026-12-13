# SPDX-License-Identifier: BUSL-1.1
"""Consent: what a piece of work may touch, agreed before it starts, in its issue's own words.

A `## Consent` section in the issue's description, or in a comment by a person who may release work, holds lines of
`kind: bound` (`## Pre-approved` is read as the same heading, its older name in the control plane). Two kinds bind here:

    scope: <repo>:<path or glob>     the files the work may change; one entry or more per line
    keys: <NAME>, ... | none         the credentials it may use

A person who may release can also widen it with a one-line reply to the merge check's consent ask (`bounds_reply`):
`scope +<repo>:<path>` or `keys +<NAME>`, several entries to a line, one line after another. Its lines are recorded on
the request at the top of the issue's work, apart from its blocks, and it and every issue below it read them for each
kind their own blocks bind, so a reply never narrows (core.engine `consent_of_row`).

Other kinds (`visual:`, `copy:`, `spend:`, ...) are kept as written for the people who read them. `KINDS` lists every
kind a class may require in classes.yml `consent` (core.intake checks a filing for them, `missing`). No `scope:` line
anywhere means no path is bound: the class rules and the sensitive paths still apply. Blocks add up: a later comment
widens what an earlier block allowed, it never narrows it.

A board editor escapes markdown in what a person types (`runner/*` arrives as `runner/\\*`); the escapes are dropped
before anything is read. Its bold and italic (`**`, `*`, `_`) around a kind, a separator, a path or a key are read
through, and so is a line it split (STK-3196, 2026-11-11): a kind with nothing after it (`scope:` alone, or joined to
the heading, `## Consent scope:`) takes the lines below it, up to a blank line or the next kind's line.

What only a person agrees to (`for_person`, STK-3326): a release by delegation agrees to the kinds of line classes.yml
`consent_delegated` names, and to no scope entry that names or covers a path sensitive.yml `go_paths` holds (`overlaps`,
a glob read wide). Every other line waits for a person's release. Ported from the control plane's auto-release, which
recorded only `scope` and `keys`, never a held path, a spend or an action (tools/preapproval.py:761 `AUTO_KINDS`, :765
`_scope_why`, :399 `globs_overlap`).
"""
from __future__ import annotations

import fnmatch
import re
from dataclasses import dataclass

HEADING = re.compile(r"^\s{0,3}#{2,3}\s*\**\s*(?:consent|pre-approved)\b[\s*_:]*(?P<tail>.*)$", re.I)
NEXT_HEADING = re.compile(r"^\s{0,3}#{1,6}\s")
LINE = re.compile(r"^\s*(?:[-*+]|\d+[.)])?\s*[*_]*\s*(?P<kind>[A-Za-z][\w-]*?)\s*[*_]*\s*:\s*(?P<bound>.*?)\s*$")
ITEM = re.compile(r"^\s*(?:[-*+]\s+|\d+[.)]\s+)?")   # a list item's mark, on a line a split kind takes
MD_ESCAPE = re.compile(r"\\([\\`*_{}\[\]()#+.!-])")
# The kinds of line a consent block holds, as the control plane names them (its skills/consent/SKILL.md "The
# lines, per impact class", and the older kinds it still reads): what classes.yml `consent` may require.
KINDS = ("scope", "keys", "visual", "copy", "check", "spend", "action", "decide", "test", "go")
ENTRY = re.compile(r"^(?P<repo>[A-Za-z0-9][\w.-]*(?:/[\w.-]+)?):(?P<path>[^\s:]+)$")
# A bounds reply's line: `scope +<repo>:<path>` or `keys +<NAME>`, each entry after a `+` (the control plane's
# cp/grammar.py BOUNDS_LINE, STK-2388).
BOUNDS = re.compile(r"^(?:[-*+]\s+)?(?P<kind>scope|keys)\s*(?P<rest>(?:\+\s*[^\s+]+\s*)+)$", re.I)


def unescape(text: str | None) -> str:
    return MD_ESCAPE.sub(r"\1", text or "")


def section(text: str | None) -> str | None:
    """The lines under a `## Consent` (or `## Pre-approved`) heading, up to the next heading; None when there is
    none."""
    lines = (text or "").splitlines()
    for i, line in enumerate(lines):
        if m := HEADING.match(line):
            tail = LINE.match(unescape(m["tail"]))       # `## Consent scope:`: the editor joined a line to it
            body = [m["tail"]] if tail and tail["kind"].lower() in KINDS else []
            for rest in lines[i + 1:]:
                if NEXT_HEADING.match(rest):
                    break
                body.append(rest)
            return "\n".join(body).strip("\n")
    return None


def outside(text: str | None) -> str:
    """A description's lines outside its `## Consent` sections, its headings left out: the brief itself, apart from
    the block the `plan` tool copies from its request into each item it files (core.tools `_plan`)."""
    out, inside = [], False
    for line in (text or "").splitlines():
        if HEADING.match(line) or NEXT_HEADING.match(line):
            inside = bool(HEADING.match(line))
            continue
        if not inside:
            out.append(line)
    return "\n".join(out)


def brief(text: str | None) -> str | None:
    """The `scope:` lines of a description outside its `## Consent` sections (`outside`), a split one joined, one to a
    line; None when it has none. What the brief itself says its work reaches: read for the box checks an issue is
    asked for (core.intake `_covered`), never as consent."""
    lines = [x for x in _lines(unescape(outside(text))) if (m := LINE.match(x)) and m["kind"].lower() == "scope"]
    return "\n".join(lines) or None


@dataclass(frozen=True)
class Consent:
    scope: tuple[tuple[str, str], ...] | None = None    # (repo, path or glob); None: no `scope:` line, nothing bound
    keys: tuple[str, ...] | None = None                 # None: no `keys:` line; (): `keys: none`
    other: tuple[tuple[str, str], ...] = ()             # the other kinds, as written

    def covers(self, repo: str, path: str) -> bool:
        """May the work change `path` in `repo`? A repo matches by its short name or as owner/name."""
        if self.scope is None:
            return True
        path = path.lstrip("./") if path.startswith("./") else path
        return any(_same_repo(r, repo) and (p == path or fnmatch.fnmatch(path, p) or
                                            (p.endswith("/") and path.startswith(p)))
                   for r, p in self.scope)

    def keys_outside(self, names: list[str]) -> list[str]:
        """The credential names the work would hold that its consent does not name ([] when no `keys:` line)."""
        if self.keys is None:
            return []
        return [n for n in names if n not in self.keys]

    def __or__(self, other: "Consent") -> "Consent":
        def join(a, b):
            if a is None:
                return b
            if b is None:
                return a
            return tuple(dict.fromkeys((*a, *b)))
        return Consent(join(self.scope, other.scope), join(self.keys, other.keys),
                       tuple(dict.fromkeys((*self.other, *other.other))))


def _same_repo(a: str, b: str) -> bool:
    if "/" in a and "/" in b:
        return a.lower() == b.lower()
    return a.rsplit("/", 1)[-1].lower() == b.rsplit("/", 1)[-1].lower()


def _unbold(bound: str) -> str:
    """A bound without the bold that closes before it (`**scope:** x`) or around it from before its kind
    (`**scope: x**`), never a glob's own `*` (`runner/*` stays `runner/*`). Bold or italic that opens on the bound
    itself is each entry's (`_plain`)."""
    b = re.sub(r"^[*_]+\s+", "", bound.strip())
    return b[:-2].rstrip() if b.endswith("**") and b[:1] not in ("*", "_") else b


def _plain(token: str) -> str:
    """A path or a key without the bold or italic around it: as many `*` or `_` at its end as it opened with, so a
    glob's own `*` stays (`*api:a/**` is `api:a/*`). No repository or credential name starts with either."""
    mark = re.match(r"[*_]*", token).group()
    token = token[len(mark):]
    for _ in mark:
        if token[-1:] in ("*", "_"):
            token = token[:-1]
    return token


def _lines(block: str) -> list[str]:
    """The block's lines, a split one joined: a kind with no bound takes the lines below it (their list marks
    dropped), up to a blank line after them or the next line of a kind in KINDS."""
    out: list[str] = []
    split: tuple[str, list[str]] | None = None
    for raw in block.splitlines():
        m = LINE.match(raw)
        if split is not None:
            if raw.strip() and (m is None or m["kind"].lower() not in KINDS):
                split[1].append(ITEM.sub("", raw).strip())
                continue
            if not raw.strip() and not split[1]:
                continue                        # the blank lines between the kind and what the editor moved
            out.append(f"{split[0]}: {', '.join(split[1])}" if split[1] else "")
            split = None
        if m and not m["bound"].strip("*_ "):
            split = (m["kind"], [])
        else:
            out.append(raw)
    if split is not None and split[1]:
        out.append(f"{split[0]}: {', '.join(split[1])}")
    return out


def parse(block: str | None) -> Consent:
    """A block's lines (a section's body, or a whole comment) -> Consent. Lines that are not `kind: bound` are
    ignored; so are scope tokens that are no `<repo>:<path>`. A `(...)` that stands apart (at the bound's start, or
    after whitespace, a comma or a semicolon: a trailing `(why)`, a `(kept out)`) is dropped, and one inside a path is
    kept: `app:app/(tabs)/play.tsx` binds that file, not `app/`. Ported from the control plane's `scope_entries`
    (tools/preapproval.py:425-429, and its keys reader :462), which cut every `(...)`, so an Expo route group widened
    a line to its folder (STK-4728, STK-5508, STK-5509)."""
    scope: list[tuple[str, str]] | None = None
    keys: list[str] | None = None
    other: list[tuple[str, str]] = []
    for raw in _lines(unescape(block)):
        m = LINE.match(raw)
        if not m:
            continue
        kind, bound = m.group("kind").lower(), _unbold(m.group("bound"))
        bound = re.sub(r"(?:^|(?<=[\s,;]))\([^)]*\)", " ", bound.replace("`", " "))
        if kind == "scope":
            scope = scope or []
            for tok in re.split(r"[\s,;]+", bound):
                e = ENTRY.match(_plain(tok.strip().rstrip(".")))
                if e and ".." not in e.group("path").split("/") and not e.group("path").startswith("/"):
                    scope.append((e.group("repo"), re.sub(r"^(?:\./)+", "", e.group("path"))))
        elif kind == "keys":
            keys = keys or []
            toks = [t for t in (_plain(t) for t in re.split(r"[\s,;]+", bound)) if t]
            if [t.lower() for t in toks] != ["none"]:
                keys.extend(toks)
        else:
            other.append((kind, m.group("bound").strip()))
    return Consent(None if scope is None else tuple(dict.fromkeys(scope)),
                   None if keys is None else tuple(dict.fromkeys(keys)), tuple(other))


def bounds_reply(text: str | None) -> str | None:
    """The consent lines a bounds reply gives, one `kind: bound` line per entry, or None when the text is no bounds
    reply: its first line that is not blank must be one (`BOUNDS`), and it is read down to the first line that is not
    (blank lines skipped, the editor's escapes, backticks and bold dropped). An entry `parse` would ignore (a scope
    entry that is no `<repo>:<path>`, `keys +none`) gives no line."""
    found: list[str] = []
    for raw in unescape(text).replace("`", "").splitlines():
        line = raw.strip()
        mark = re.match(r"[*_]*", line).group()      # bold or italic around the line, never a glob's own `*`
        line = line[len(mark):-len(mark)] if mark and line.endswith(mark[::-1]) else line[len(mark):]
        if not line.strip():
            continue
        m = BOUNDS.match(line.strip())
        if not m:
            break
        found += [f"{m['kind'].lower()}: {x}" for e in m["rest"].split("+") if (x := _plain(e.strip().strip(".,;")))]
    got = parse("\n".join(found))
    lines = [f"scope: {r}:{p}" for r, p in got.scope or ()] + [f"keys: {k}" for k in got.keys or ()]
    return "\n".join(lines) or None


def of_row(consent: dict) -> Consent:
    """A request row's consent (`Row.consent`: the description's block and the blocks people with release posted)."""
    out = Consent()
    for block in [consent.get("description"), *[c.get("text") for c in consent.get("comments") or []]]:
        if block:
            out = out | parse(block)
    return out


def missing(block: str | None, required: tuple[str, ...] | list[str]) -> list[str]:
    """The kinds of `required` that the block (a section's body) has no line of, in `required`'s order. A `scope:` line
    counts once it names a `<repo>:<path>`; `keys: none` counts."""
    return lacks(parse(block), required)


def kinds(c: Consent) -> set[str]:
    """The kinds of line a consent holds: `scope` once it names a `<repo>:<path>`, `keys` with `keys: none` too."""
    have = {kind for kind, _ in c.other}
    if c.scope:
        have.add("scope")
    if c.keys is not None:
        have.add("keys")
    return have


def lacks(c: Consent, required: tuple[str, ...] | list[str]) -> list[str]:
    """The kinds of `required` that `c` (the blocks that bind, added up) has no line of, in `required`'s order."""
    have = kinds(c)
    return [k for k in required if k not in have]


def overlaps(a: str, b: str) -> bool:
    """Could one path match both `a` and `b`, each a path or a glob (fnmatch's `*` crosses `/`)? Two globs overlap
    when the part of one before its first wildcard starts the other's: a wide reading, so a glob that may cover a
    held path is read as covering it. The control plane's `globs_overlap` (tools/preapproval.py:399)."""
    wild = re.compile(r"[*?\[]")
    if not wild.search(a):
        return fnmatch.fnmatch(a, b)
    if not wild.search(b):
        return fnmatch.fnmatch(b, a)
    pa, pb = a[:wild.search(a).start()], b[:wild.search(b).start()]
    return pa.startswith(pb) or pb.startswith(pa)


def inside(c: Consent, repo: str, path: str) -> bool:
    """Is the scope entry `repo:path` inside `c`'s scope: a path `c` covers, or a glob whose part before its first
    wildcard starts with that part of one of `c`'s globs in the same repository? The control plane's `_inside`
    (tools/preapproval.py:557), which its release check read so a sub-issue's line only narrows its parent's."""
    if c.covers(repo, path):
        return True
    wild = re.compile(r"[*?\[]")
    at = wild.search(path)
    return at is not None and any(_same_repo(r, repo) and (w := wild.search(p)) is not None and
                                  path[:at.start()].startswith(p[:w.start()]) for r, p in c.scope or ())


def for_person(c: Consent, delegated: tuple[str, ...] | list[str], held) -> list[str]:
    """The lines of `c` only a person agrees to, as `kind: bound` lines in the block's order: each scope entry
    `held(repo, path)` says names or covers a path that always needs the owner's go, and every line of a kind
    `delegated` (classes.yml `consent_delegated`) does not name, a scope or keys line included when it is not named
    there. [] when a release by delegation may agree to all of it."""
    out = [f"scope: {r}:{p}" for r, p in c.scope or () if "scope" not in delegated or held(r, p)]
    if c.keys is not None and "keys" not in delegated:
        out.append(f"keys: {', '.join(c.keys) or 'none'}")
    return out + [f"{kind}: {bound}" for kind, bound in c.other if kind not in delegated]
