# SPDX-License-Identifier: BUSL-1.1
"""Go to (UI36): the one search in the stack page's header, its read and its matching.

It finds four kinds, each from what decides it:
- an issue, by key or title: the ledger's board issues (key, title, state), stored as one screen by core.reads' Keeper
  (`data`, kept as `KEY`) and matched in the request, never read whole there; the board's own search, with the signed-in
  person's own token (cli/signin.py `board_reader`), only for a text the ledger holds no issue for (cli/admin.py);
- a screen, by name: the page's menu (admin/shell.js `AREAS`), matched on the page, so the menu and Go to never differ;
- a setting, by its title or key: each rules file's schema (admin/schemas, `settings`), the settings a screen holds,
  opened there (cli/admin.py `fields`), and the Files list on the page;
- a word, with what it does: Mandately's own (`WORDS`) and the team's own from lifecycle.yml `words` (`words`).
The page groups them issue, screen, setting, word, and Enter opens the first.
"""
from __future__ import annotations

import functools
import re
from datetime import datetime

from mandately.core import commands
from mandately.core import schema as core_schema

KEY = "goto"                # read_store's key for the ledger's issues
LIMIT = 8                   # results a kind shows
MAX_Q = 100                 # characters of a search read
MIN_BOARD = 3               # characters before the board is searched for a title the ledger lacks
DEPTH = 7                   # levels of a schema the settings are read to

# Mandately's own words, each with what it does, as the board reads it (core.commands, core.control).
WORDS = (
    ("release", "Start work that needs a person's word."),
    ("go", "Let a held change merge, or answer an ask for a go."),
    ("hold", "Stop new work until someone says release."),
    ("ship", "Put the changes on main in front of users."),
    ("rollback", "After a failed ship: put back what ran before it."),
    ("rollforward", "After a failed ship: keep it, and ship the fix next."),
    ("appetite", "Give a request more agent runs: appetite and a number."),
    ("draft", "Before its release: the Planner drafts the request once."),
    ("pause", "Only expedite work starts, until resume or the time you name."),
    ("stop", "Nothing starts, and runs not started yet are cancelled until resume."),
    ("resume", "Work starts again, and the runs a pause or a stop cancelled run again."),
)


def data(snap, _now: datetime | None = None) -> dict:
    """What Go to keeps of the ledger: each board issue's key, title and state, the newest first."""
    rows = [r for r in snap.rows() if r.id.startswith("board:") and "/" not in r.id[6:]]
    return {"issues": [{"key": r.id[6:], "title": str(r.data.get("title") or ""), "state": r.state or ""}
                       for r in reversed(rows)]}


def _rank(text: str, q: str) -> int | None:
    """How well `text` matches `q` (lower case): 0 it starts with it, 1 a word starts with it, 2 it holds it, None no
    match. Several words match when each is held."""
    t = text.lower()
    if t.startswith(q):
        return 0
    if re.search(r"(?<![a-z0-9])" + re.escape(q), t):
        return 1
    parts = q.split()
    return 2 if parts and all(p in t for p in parts) else None


def _ranked(items, q: str, *fields: str) -> list[dict]:
    """Every item that matches `q` on one of `fields`, best first: a match on an earlier field ranks before one on a
    later field, then by `_rank`, then in the items' own order."""
    lq, found = q.lower(), []
    for n, it in enumerate(items):
        for f, name in enumerate(fields):
            r = _rank(it[name], lq)
            if r is not None:
                found.append(((3 * f + r, n), it))
                break
    return [dict(i) for _, i in sorted(found, key=lambda x: x[0])]


def issues(kept: list[dict], q: str, limit: int = LIMIT) -> list[dict]:
    """The issues of `kept` that match `q`: its key whole first, then by key (a bare number is a key's), then title."""
    return sorted(_ranked(kept, q, "key", "title"), key=lambda i: i["key"].lower() != q.lower())[:limit]


def words(policy) -> list[dict]:
    """Every word Go to offers: Mandately's own, then each of the team's own (lifecycle.yml `words`), with what it
    does and the right people.yml asks of who says it (`rule`)."""
    out = [{"word": w, "does": does, "own": False, **_right(policy, w)} for w, does in WORDS]
    for w, cmd in sorted((getattr(policy, "words", None) or {}).items()):
        klass = (getattr(policy, "word_class", None) or {}).get(w)
        does = f"Your team's word for {cmd}" + (f", for class {klass} work." if klass else ".")
        out.append({"word": w, "does": does, "own": True, "stands_for": cmd, **_right(policy, w)})
    return out


def _right(policy, word: str) -> dict:
    """The right a word needs and the rule that says so: `roles.<right>` in people.yml, its `owner` for the owner's,
    or anyone people.yml names for a word no right holds (`hold`)."""
    if policy is None:
        return {"right": None, "rule": None}
    name = policy.right(commands.COMMANDS.get(word, word) if word not in policy.words else word)
    rule = ("people.yml: anyone it names" if name is None else "people.yml `owner`" if name == "owner"
            else f"people.yml `roles.{name}`")
    return {"right": name, "rule": rule}


def matching_words(listed: list[dict], q: str, limit: int = LIMIT) -> list[dict]:
    """The words whose name matches `q` first, then those whose `does` does."""
    return _ranked(listed, q, "word", "does")[:limit]


def _walk(node: dict, path: tuple[str, ...], out: list[tuple[tuple[str, ...], str, str]]) -> None:
    """Each titled key under `node`: (its path, its title, its help). A mapping of named entries is `*` in the path."""
    if len(path) > DEPTH or not isinstance(node, dict):
        return
    for branch in node.get("oneOf") or node.get("anyOf") or ():
        if isinstance(branch, dict) and branch.get("type") in ("object", "array"):
            _walk(branch, path, out)
    for k, sub in (node.get("properties") or {}).items():
        if not isinstance(sub, dict):
            continue
        if sub.get("title"):
            out.append(((*path, k), str(sub["title"]), str(sub.get("description") or "")))
        _walk(sub, (*path, k), out)
    extra = node.get("additionalProperties")
    if isinstance(extra, dict):
        _walk(extra, (*path, "*"), out)
    items = node.get("items")
    if isinstance(items, dict):
        _walk(items, path, out)


@functools.lru_cache(maxsize=1)
def settings() -> tuple[dict, ...]:
    """Every setting a rules file has, from its schema (admin/schemas): its file, its key and its title and help. The
    role and agent files' schemas are each file's own, found on the page's Files list."""
    out: list[dict] = []
    for name in sorted(core_schema.names()):
        if name in ("role.md", "agent.md", "skill.md"):
            continue
        sch = core_schema.expanded(name)
        found: list[tuple[tuple[str, ...], str, str]] = []
        _walk(sch or {}, (), found)
        seen = set()
        for path, title, text in found:
            key = ".".join(path)
            if key not in seen:
                seen.add(key)
                out.append({"file": name, "key": key, "title": title, "help": text.split(". ")[0].rstrip(".")})
    return tuple(out)


def matching_settings(q: str, limit: int = LIMIT, held: tuple | list = ()) -> list[dict]:
    """The settings whose title matches `q` first, then those whose key or file does; one a title and file. `held` are
    the settings a screen holds (cli/admin.py `fields`), each with its key and its `place`, which Go to opens: one
    ranks before the schema's own of the same title and file."""
    found, seen = [], set()
    for s in _ranked([*held, *settings()], q, "title", "key", "file"):
        if (s["title"], s["file"]) not in seen:
            seen.add((s["title"], s["file"]))
            found.append(s)
    return found[:limit]


def board_issues(board, q: str, limit: int = 5) -> list[dict]:
    """The board's own search (Multica's `/api/issues/search`), read as the signed-in person: key, title and state,
    each marked as the board's, since the ledger has not read it yet."""
    found = board._get("/api/issues/search", {"q": q, "limit": limit}) or {}
    rows = found.get("issues") if isinstance(found, dict) else found
    return [{"key": str(i.get("identifier") or ""), "title": str(i.get("title") or ""),
             "state": str(i.get("status") or ""), "from": "board"}
            for i in (rows or [])[:limit] if isinstance(i, dict) and i.get("identifier")]


def clean(q: object) -> str:
    """The text searched: one line, its spaces folded, at most MAX_Q characters."""
    return " ".join(str(q or "").split())[:MAX_Q]
