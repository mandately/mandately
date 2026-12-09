# SPDX-License-Identifier: BUSL-1.1
"""The rules files' one definition (STK-3325): each file's JSON Schema in `admin/schemas/<file>.json`. The page draws
its form from it (json-editor), and `check` holds the file to it when the file loads, so a key and its shape are said
once. A mistake names the file and the path, such as `lifecycle.yml: cracks.after_min: ...`.

The checker reads the keywords the schemas use, and no more: `type` (one or a list; `integer` is never true or false,
and `string` takes a YAML date only where the node takes a date, `format: date` or `date-time`, or `x-date`), `enum`, `const`, `properties`, `required`,
`additionalProperties`, `items`, `minItems`, `maxItems`, `uniqueItems`, `minimum`, `maximum`, `exclusiveMinimum` (a
number, or json-editor's `true` beside `minimum`), `exclusiveMaximum`, `minLength`, `maxLength`, `pattern`, `oneOf`,
`anyOf`, `allOf`, `not` (`uniqueItems` beside `format: checkbox` is json-editor's, which draws such a list as boxes
only then; the engine reads a kind named twice once) and `$ref` to `#/definitions/...` (the node's own keys, such as its `title`, over the shape
it names; the page reads each schema with them written out, `expanded`). `format`, `options`, `title`, `description` and `default` are
the page's, and so is `x-unset`, what the key unset means, which a setting says after "not set" (STK-4103). A `pattern` is found anywhere in the text, as JSON Schema reads it, and its `$` holds only at the very end
(`_regex`). Four keywords are Mandately's own:
- `x-map` (with `x-map-value`): the file keeps a mapping (`models: {claude-opus-5-5: {...}}`) that the page shows as a
  table, one row per key, its column `x-map` the key. A mapping is checked row by row: its key against that column, its
  value against the `x-map-value` column, or against the row's other columns when there is none. A list there is a
  mistake: only the page holds the rows.
- `x-says`: the sentence a mistake under this node says after the file's name, where the node's own words fit better
  than a generic one: one sentence, or a mapping from the keyword that failed (`additionalProperties`, `type`, ...) to
  its sentence, `*` for any other and for a mistake under the node; a key's own `required` sentence says it is missing.
  `{path}` in it is the path that failed, `{key}` the
  last mapping key on it, `{at}` the node's own path, `{parent}` the path above the one that failed, `{value}` the value
  that failed and `{n}` the last list entry on the path, counted from 1.
- `x-date`: a text that YAML may read as a date (`since: 2026-11-01`), which the page writes as its text.
- `x-empty`: the value a key with nothing after it holds, where nothing is a value of its own rather than unset
  (`signature:` with `x-empty: ""` signs nothing, where a file without the key signs with the default pack's line).

A null value counts as an unset key: the engine reads `key:` with nothing after it as absent (unless its node has
`x-empty`), and a table's row with nothing after it as an empty row (`settled`). A key the shape does not know is kept
with nothing after it, so a shape that takes no other keys refuses it: `{when: [], then: x, why: B4: a, b}` gives `b` as
such a key, which once cut the `why` short with no word (STK-3765 item 10). An empty entry of a list (`- ` with nothing after it) is a mistake. A
mapping key is text: a key YAML reads as a number or a date is a mistake, but for a bare `on` that names a key.

While the coverage test records (`READS`), `read` gives mappings that note each key read, each key the schema names
that `items()` or `values()` hands over, and a copy of one by `dict()`, `{**m}`, `update`, `|` or `keys()` (`COPY`);
`over` and `plain` are the two ways to hand a mapping on; `tracked` notes the reads of a document checked elsewhere (a
role's, an agent's or a skill's front matter), and `noted` one a loader makes before `read`. `oneOf` passes when any
branch does: its branches are shapes (one value, or a list), so at most one fits a value.
"""
from __future__ import annotations

import contextlib
import datetime
import functools
import json
import re
import sys
from pathlib import Path
from typing import Any

DIR = Path(__file__).resolve().parent.parent / "admin" / "schemas"
DATES = ("date", "date-time")
TYPES = {"string": "text", "integer": "whole number", "number": "number", "boolean": "true or false",
         "object": "mapping", "array": "list", "null": "nothing"}


class Invalid(ValueError):
    """A rules file that its schema refuses: the message names the file and the path."""

    def __init__(self, message: str, path: str = ""):
        super().__init__(message)
        self.path = path


@functools.cache
def _load(name: str) -> dict | None:
    p = DIR / f"{name}.json"
    return json.loads(p.read_text()) if p.is_file() else None


def schema(name: str) -> dict | None:
    """A rules file's schema (`lifecycle.yml`, `role.md`), or None where it has none. The same dict on every call:
    never change it."""
    return _load(name)


def expanded(name: str) -> dict | None:
    """A rules file's schema with each `$ref` written out in its place and no `definitions`: the shape the page's form
    reads (admin.js reads `x-map` and `properties` where they stand). A new dict on every call."""
    sch = schema(name)
    if sch is None:
        return None

    def out(node: Any) -> Any:
        if isinstance(node, dict):
            node = _ref(node, sch)
            return {k: out(v) for k, v in node.items() if k != "definitions"}
        if isinstance(node, list):
            return [out(x) for x in node]
        return node
    return out(sch)


def names() -> list[str]:
    """Every file a schema defines, by its name: each `<file>.yml.json` and `<file>.md.json` in admin/schemas/, so a
    JSON file of another kind kept there is never taken for a rules file's schema."""
    return sorted(p.name[:-5] for p in [*DIR.glob("*.yml.json"), *DIR.glob("*.md.json")])


def check(name: str, doc: Any, at: str = "") -> None:
    """Raise Invalid with the first place `doc` breaks the schema of `name` (a file without one passes). `at` puts a
    part of a file in its place, such as `request` for a block read on its own."""
    settled(name, doc, at)


def settled(name: str, doc: Any, at: str = "") -> Any:
    """`doc` checked (`check`), as the engine reads it: a key with nothing after it left out and a row with nothing
    after it empty (`_settled`). Never noting its reads: `read` is the one way a module takes a rules file."""
    sch = schema(name)
    if sch is None:
        return doc
    node = _resolve(sch, sch, at.split(".") if at else [])
    if node is None:
        return doc
    doc = _settled(doc, node, sch)
    problem = _first(doc, node, sch, at, None)
    if problem is not None:
        path, says, _, _ = problem
        raise Invalid(f"{name}: {says}", path)
    return doc


def read(name: str, doc: Any, at: str = "") -> Any:
    """A rules file's document, checked (`check`), as its reader then reads it: the one way a module takes a rules file
    it parsed. A key with nothing after it is left out of what it gives, so `"k" in doc` and `doc.get("k", d)` read it
    as unset, and a row with nothing after it is an empty row (`_settled`). While `reads` records (the coverage test),
    the document notes each key read from it."""
    return tracked(name, settled(name, doc, at), at)


# The keys read, as (file, path), while the coverage test records them (tests/test_schema_coverage.py); None otherwise,
# so a load costs nothing for it.
READS: set[tuple[str, tuple[str, ...]]] | None = None


def noted(name: str, path: tuple[str, ...]) -> None:
    """Note a read of `path` in the file `name` that a loader makes before `read` takes the file (core.policy
    `upgraded` reads each file's `format` first), while `READS` records, where the file's schema names it."""
    if READS is not None and _named(name, tuple(path)):
        READS.add((name, tuple(path)))


def _named(name: str, path: tuple[str, ...]) -> bool:
    """Whether the file's schema names the key, kept while the schema is the same dict (a test that swaps one gets its
    own)."""
    return _named_in(id(schema(name)), name, path)


@functools.lru_cache(maxsize=None)
def _named_in(_: int, name: str, path: tuple[str, ...]) -> bool:
    return at_path(name, list(path)) is not None


class _Map(dict):
    """A mapping that notes each key read from it, by its path in its file. A copy the engine would read instead
    (`dict(m)`, `{**m}`, `x.update(m)`, `m | x`, `m.keys()`) reads its keys unseen, so it is noted as a copy by the line
    that made it (`COPY`), and the coverage fails on it: read the mapping itself, or `m.copy()`, which notes its reads
    as the mapping does."""
    __slots__ = ("_file", "_path", "_given")

    def _note(self, key: Any) -> tuple[str, ...]:
        path = (*self._path, _key(key))
        if READS is not None and key not in self._given:
            READS.add((self._file, path))
        return path

    def _copied(self) -> None:
        if READS is not None:
            READS.add((self._file, (*self._path, f"{COPY}{_caller()}>")))

    def __getitem__(self, key):
        return _tracked(dict.__getitem__(self, key), self._file, self._note(key))

    def get(self, key, default=None):
        path = self._note(key)
        return _tracked(dict.__getitem__(self, key), self._file, path) if dict.__contains__(self, key) else default

    def __contains__(self, key):
        self._note(key)
        return dict.__contains__(self, key)

    def pop(self, key, *default):
        path = self._note(key)
        return _tracked(dict.pop(self, key, *default), self._file, path)

    def setdefault(self, key, default=None):
        path = self._note(key)
        return _tracked(dict.setdefault(self, key, default), self._file, path)

    def copy(self):
        return over(self)

    def __iter__(self):         # its own, so `dict(m)` and `{**m}` take its keys through `keys` and never past it
        return dict.__iter__(self)

    def keys(self):
        self._copied()
        return dict.keys(self)

    def __or__(self, other):
        self._copied()
        return dict.__or__(self, other)

    def __ror__(self, other):
        self._copied()
        return dict.__ror__(self, other)

    def _handed(self) -> None:
        """`items` and `values` hand each key over, so each is read: noted where the schema names it (a value handed
        over whole, such as a deploy workflow's inputs, holds keys of its own, which no loader reads as rules)."""
        if READS is not None:
            for k in dict.keys(self):
                if _named(self._file, (*self._path, _key(k))):
                    self._note(k)

    def items(self):
        self._handed()
        return [(k, _tracked(v, self._file, (*self._path, _key(k)))) for k, v in dict.items(self)]

    def values(self):
        self._handed()
        return [_tracked(v, self._file, (*self._path, _key(k))) for k, v in dict.items(self)]


class _List(list):
    """A list whose items note the keys read from them, under the list's path and `[]`."""
    __slots__ = ("_file", "_path")

    def __getitem__(self, i):
        got = list.__getitem__(self, i)
        if isinstance(i, slice):
            return [_tracked(x, self._file, (*self._path, "[]")) for x in got]
        return _tracked(got, self._file, (*self._path, "[]"))

    def __iter__(self):
        return (_tracked(x, self._file, (*self._path, "[]")) for x in list.__iter__(self))


# The last step of a noted path that is a copy, not a key: `<copied at core/policy.py:1454>`.
COPY = "<copied at "


def _caller() -> str:
    """The first line on the stack outside this module, such as `core/policy.py:1454`."""
    f = sys._getframe(1)
    while f is not None and f.f_code.co_filename == __file__:
        f = f.f_back
    if f is None:
        return "?"
    p = Path(f.f_code.co_filename)
    with contextlib.suppress(ValueError):
        p = p.relative_to(DIR.parent.parent)
    return f"{p.as_posix()}:{f.f_lineno}"


def tracked(name: str, doc: Any, at: str = "") -> Any:
    """`doc`, a document of the file `name` read already (`read`, or the default pack's), noting the keys read from it
    while `READS` records, as `read` gives it."""
    if READS is None or not isinstance(doc, (dict, list)):
        return doc
    return _tracked(doc, name, tuple(at.split(".")) if at else ())


def over(doc: dict, **given: Any) -> dict:
    """A copy of `doc`, a mapping of a rules file, with `given`'s keys over its own: values the engine gives a row, not
    the file. Reading the copy notes the file's keys as `doc` does, and never a given one."""
    if not isinstance(doc, _Map):
        return {**doc, **given}
    out = _Map(dict.items(doc))
    out.update(given)
    out._file, out._path, out._given = doc._file, doc._path, doc._given | frozenset(given)
    return out


def plain(v: Any) -> Any:
    """A rules value handed out of the engine whole (a connection's settings to its adapter, which holds what it takes
    in `SETTINGS`): a plain copy, its reads no longer noted."""
    if isinstance(v, dict):
        return {k: plain(x) for k, x in dict.items(v)}
    if isinstance(v, list):
        return [plain(x) for x in list.__iter__(v)]
    return v


def _tracked(v: Any, file: str, path: tuple[str, ...]) -> Any:
    if READS is None or isinstance(v, (_Map, _List)):
        return v
    if isinstance(v, dict):
        out = _Map(v)
        out._given = frozenset()
    elif isinstance(v, list):
        out = _List(v)
    else:
        return v
    out._file, out._path = file, path
    return out


def at_path(name: str, path: list[str]) -> dict | None:
    """The schema node a path of keys reaches in a file (`['run', 'wakes', 'stopped', 'after_min']`), each mapping key
    an `x-map` table takes as its row; None where the schema names no such key."""
    sch = schema(name)
    return None if sch is None else _resolve(sch, sch, path)


# --- the walk ---------------------------------------------------------------------------------------------------------
def _ref(node: dict, root: dict) -> dict:
    """The node a `$ref` names, with the referring node's own keys (a `title`, a `description`, an `x-says`) over it:
    one shape, used in several places under their own words."""
    seen = 0
    while isinstance(node, dict) and "$ref" in node and seen < 20:
        ref = node["$ref"]
        if not ref.startswith("#/"):
            raise ValueError(f"only local references: {ref}")
        target: Any = root
        for part in ref[2:].split("/"):
            target = target[part]
        node, seen = {**target, **{k: v for k, v in node.items() if k != "$ref"}}, seen + 1
    return node


def _child(node: dict, key: str, root: dict, value: Any = None) -> dict | None:
    """The node a mapping key reaches from `node`: a property, a row of an `x-map` table, `additionalProperties`, or a
    branch of a `oneOf` / `anyOf` / `allOf` that names it."""
    node = _ref(node, root)
    if not isinstance(node, dict):
        return None
    if node.get("x-map") and isinstance(node.get("items"), dict):
        return _row_value(node, root)
    props = node.get("properties") or {}
    if key in props:
        return _ref(props[key], root)
    for many in ("oneOf", "anyOf", "allOf"):
        for b in node.get(many) or ():
            found = _child(b, key, root)
            if found is not None:
                return found
    extra = node.get("additionalProperties")
    if isinstance(extra, dict):
        return _ref(extra, root)
    return None


def _row_value(node: dict, root: dict) -> dict:
    items = _ref(node["items"], root)
    val = node.get("x-map-value")
    if val:
        return _ref((items.get("properties") or {}).get(val) or {}, root)
    rest = {k: v for k, v in (items.get("properties") or {}).items() if k != node["x-map"]}
    return {**items, "properties": rest, "required": [r for r in items.get("required") or () if r != node["x-map"]]}


def _resolve(node: dict, root: dict, path: list[str]) -> dict | None:
    for key in path:
        node = _ref(node, root)
        if key == "[]" or key.isdigit():
            if isinstance(node, dict) and node.get("x-map") and key == "[]":
                node = _row_value(node, root)
                continue
            items = node.get("items") if isinstance(node, dict) else None
            if not isinstance(items, dict):
                for many in ("oneOf", "anyOf"):
                    for b in node.get(many) or ():
                        b = _ref(b, root)
                        if isinstance(b.get("items"), dict):
                            items = b["items"]
                            break
                    if items is not None:
                        break
            if not isinstance(items, dict):
                return None
            node = _ref(items, root)
            continue
        found = _child(node, key, root)
        if found is None:
            return None
        node = found
    return _ref(node, root)


@functools.cache
def _regex(pattern: str) -> re.Pattern:
    """A schema's `pattern` as JSON Schema reads it: found anywhere in the text, and `$` only at its very end, as in
    JavaScript, where Python's `$` also holds before a last newline (so `^[a-z]+$` never takes "zap\\n")."""
    out, i, cls = [], 0, False
    while i < len(pattern):
        c = pattern[i]
        if c == "\\":
            out.append(pattern[i:i + 2])
            i += 2
            continue
        if c == "[" and not cls:
            cls = True
        elif c == "]" and cls:
            cls = False
        out.append(r"\Z" if c == "$" and not cls else c)
        i += 1
    return re.compile("".join(out))


def _join(path: str, key: Any) -> str:
    return f"{path}[{key}]" if isinstance(key, int) else (f"{path}.{key}" if path else str(key))


def takes_date(node: dict | None) -> bool:
    """Whether a node takes a YAML date as its text (`format: date` or `date-time`, or `x-date`)."""
    return isinstance(node, dict) and (node.get("format") in DATES or node.get("x-date") is True)


def _type_ok(v: Any, t: str, node: dict | None = None) -> bool:
    if t == "string":           # a YAML date is text only where the node takes a date: `2026-01-01` is no name
        return isinstance(v, str) or (isinstance(v, datetime.date) and takes_date(node))
    if t == "integer":
        return isinstance(v, int) and not isinstance(v, bool)
    if t == "number":
        return isinstance(v, (int, float)) and not isinstance(v, bool)
    if t == "boolean":
        return isinstance(v, bool)
    if t == "object":
        return isinstance(v, dict)
    if t == "array":
        return isinstance(v, list)
    if t == "null":
        return v is None
    return True


def _says(node: dict, path: str, key: str | None, generic: str, at: str | None = None,
          value: Any = None, kw: str = "*") -> tuple[str, str]:
    """The sentence for a mistake at `path`: the node's `x-says` with `{path}`, `{key}`, `{at}` (the node's own path),
    `{parent}` (the path above the one that failed), `{value}` (the value that failed) and `{n}` (the last list entry on
    the path, counted from 1) filled in, else the path and
    the generic words."""
    says = node.get("x-says") if isinstance(node, dict) else None
    if isinstance(says, dict):          # by the keyword that failed, `*` for any other and for what failed under it
        says = says.get(kw) or says.get("*")
    if says:
        parent = re.sub(r"(\[\d+\]|\.[^.\[]*)$", "", path)
        n = re.findall(r"\[(\d+)\]", path)
        says = says.replace("{n}", str(int(n[-1]) + 1) if n else "1")
        if "{value}" in says:
            says = says.replace("{value}", str(_plain(value)) if isinstance(value, (str, int, float, datetime.date))
                                else json.dumps(value, default=str))
        return path, says.replace("{path}", path).replace("{key}", str(key) if key is not None else path).replace(
            "{at}", at if at is not None else path).replace("{parent}", parent)
    return path, f"{path}: {generic}" if path else generic


def _shown(v: Any) -> str:
    if isinstance(v, bool):
        return f"`{json.dumps(v)}`"
    return f"`{_plain(v)}`" if isinstance(v, (str, int, float, datetime.date)) else "this value"


def _first(v: Any, node: dict, root: dict, path: str, key: str | None) -> tuple[str, str, bool, Any] | None:
    """(path, sentence, whether a node's own words say it, the value that failed) for the first place `v` breaks
    `node`, or None. A node with `x-says` speaks for everything under it that no node nearer the mistake speaks for."""
    node = _ref(node, root)
    if not isinstance(node, dict) or v is None:
        return None
    found = _inner(v, node, root, path, key)
    if found is None:
        return None
    fpath, says, own, bad = found
    if not own and _has_says(node, "*"):
        return (*_says(node, fpath, key, says, path, bad), True, bad)
    return found


def _has_says(node: dict, kw: str) -> bool:
    says = node.get("x-says")
    return bool(says.get(kw) or says.get("*")) if isinstance(says, dict) else bool(says)


def _fail(kw: str, node: dict, v: Any, path: str, key: str | None, generic: str,
          at: str | None = None) -> tuple[str, str, bool, Any]:
    p, s = _says(node, path, key, generic, at, v, kw)
    return p, s, _has_says(node, kw), v


def _inner(v: Any, node: dict, root: dict, path: str, key: str | None) -> tuple[str, str, bool, Any] | None:
    t = node.get("type")
    if t is not None:
        ts = t if isinstance(t, list) else [t]
        if not any(_type_ok(v, x, node) for x in ts):
            if "array" in ts and node.get("x-map") and isinstance(v, dict):
                pass                                     # a mapping the page shows as a table
            elif node.get("x-map") and ts == ["array"]:
                return _fail("type", node, v, path, key, "must be a mapping")
            else:
                shapes = " or ".join(TYPES.get(x, x) if x in ("boolean", "null") else f"a {TYPES.get(x, x)}" for x in ts)
                return _fail("type", node, v, path, key, f"must be {shapes}")
        elif node.get("x-map") and ts == ["array"] and isinstance(v, list):
            return _fail("type", node, v, path, key, "must be a mapping")   # the file keeps a mapping, never rows
    if "enum" in node and _plain(v) not in [_plain(x) for x in node["enum"]]:
        return _fail("enum", node, v, path, key, f"{_shown(v)} is not one of {', '.join(str(x) for x in node['enum'])}")
    if "const" in node and _plain(v) != _plain(node["const"]):
        return _fail("const", node, v, path, key, f"must be {node['const']}")
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        lo, hi = node.get("minimum"), node.get("maximum")
        ex_lo, ex_hi = node.get("exclusiveMinimum"), node.get("exclusiveMaximum")
        if isinstance(ex_lo, bool):
            ex_lo = lo if ex_lo else None
        if isinstance(ex_hi, bool):
            ex_hi = hi if ex_hi else None
        if ex_lo is not None and v <= ex_lo:
            return _fail("minimum", node, v, path, key, f"must be above {ex_lo}")
        if lo is not None and v < lo:
            return _fail("minimum", node, v, path, key, f"must be {lo} or more")
        if ex_hi is not None and v >= ex_hi:
            return _fail("maximum", node, v, path, key, f"must be below {ex_hi}")
        if hi is not None and v > hi:
            return _fail("maximum", node, v, path, key, f"must be {hi} or less")
    if isinstance(v, str):
        if "minLength" in node and len(v.strip()) < node["minLength"]:
            return _fail("minLength", node, v, path, key, "must not be empty" if node["minLength"] == 1 else
                         f"must be at least {node['minLength']} characters")
        if "maxLength" in node and len(v) > node["maxLength"]:
            return _fail("maxLength", node, v, path, key, f"must be at most {node['maxLength']} characters")
        if "pattern" in node and not _regex(node["pattern"]).search(v):
            return _fail("pattern", node, v, path, key, f"{_shown(v)} is not in the form it takes")
    if node.get("x-map") and isinstance(v, dict):
        found = _rows(v, node, root, path)
        if found is not None:
            return found
    elif isinstance(v, list):
        if "minItems" in node and len(v) < node["minItems"]:
            return _fail("minItems", node, v, path, key, "must not be empty" if node["minItems"] == 1 else
                         f"must hold at least {node['minItems']} entries")
        if "maxItems" in node and len(v) > node["maxItems"]:
            return _fail("maxItems", node, v, path, key, f"must hold at most {node['maxItems']} entries")
        if node.get("uniqueItems") and node.get("format") != "checkbox" and \
                len({json.dumps(_plain(x), sort_keys=True, default=str) for x in v}) != len(v):
            return _fail("uniqueItems", node, v, path, key, "lists an entry twice")
        if isinstance(node.get("items"), dict):
            items = _ref(node["items"], root)
            for i, x in enumerate(v):
                kinds = items.get("type")
                if x is None and kinds is not None and "null" not in (kinds if isinstance(kinds, list) else [kinds]):
                    shapes = " or ".join(TYPES.get(t, t) if t in ("boolean", "null") else f"a {TYPES.get(t, t)}"
                                         for t in (kinds if isinstance(kinds, list) else [kinds]))
                    return _join(path, i), f"{_join(path, i)}: must be {shapes}", True, None    # an empty entry
                found = _first(x, items, root, _join(path, i), key)
                if found is not None:
                    return found
    if isinstance(v, dict) and not node.get("x-map"):
        found = _keys_text(v, node, path, set(node.get("properties") or ()))
        if found is not None:
            return found
        v = {_key(k): x for k, x in v.items()}
        for r in node.get("required") or ():
            if v.get(r) is None:
                own = _ref((node.get("properties") or {}).get(r) or {}, root)
                if isinstance(own.get("x-says"), dict) and own["x-says"].get("required"):   # the key's own words
                    return _fail("required", own, None, _join(path, r), r, "", path)
                return _fail("required", node, v, path, key, f"missing `{r}`")
        props = node.get("properties") or {}
        extra = node.get("additionalProperties", True)
        for k, x in v.items():
            if k in props:
                found = _first(x, props[k], root, _join(path, k), str(k))
            elif extra is False:
                allowed = ", ".join(f"`{p}`" for p in props)
                return _fail("additionalProperties", node, k, _join(path, k), k, f"is not a key here. It takes {allowed}" if props else
                             "is not a key here", path)
            elif isinstance(extra, dict):
                found = _bare(x, extra, root, _join(path, k), str(k)) or _first(x, extra, root, _join(path, k), str(k))
            else:
                found = None
            if found is not None:
                return found
    for b in node.get("allOf") or ():
        found = _first(v, b, root, path, key)
        if found is not None:
            return found
    for many in ("oneOf", "anyOf"):
        branches = node.get(many)
        if not branches:
            continue
        results = [_first(v, b, root, path, key) for b in branches]
        if any(r is None for r in results):
            continue
        shaped = [r for b, r in zip(branches, results) if _shape_fits(v, _ref(b, root))]
        if shaped:
            return shaped[0]
        return _fail("oneOf", node, v, path, key, "is not in a shape it takes")
    if "not" in node and _first(v, node["not"], root, path, key) is None:
        return _fail("not", node, v, path, key, "is not in a shape it takes")
    return None


def _rows(v: dict, node: dict, root: dict, path: str) -> tuple[str, str, bool, Any] | None:
    items = _ref(node.get("items") or {}, root)
    props = items.get("properties") or {}
    col = node["x-map"]
    if "minItems" in node and len(v) < node["minItems"]:
        return _fail("minItems", node, v, path, None, "must not be empty" if node["minItems"] == 1 else
                     f"must hold at least {node['minItems']} entries")
    found = _keys_text(v, node, path, set())
    if found is not None:
        return found
    key_node = props.get(col)
    value_node = _row_value(node, root)
    for k, x in v.items():
        where = _join(path, k)
        if key_node is not None:
            found = _first(str(k), {kk: vv for kk, vv in _ref(key_node, root).items() if kk != "type"}, root, where,
                           str(k))
            if found is not None:
                return found
        found = _bare(x, value_node, root, where, str(k)) or _first(x, value_node, root, where, str(k))
        if found is not None:
            return found
    return None


def _kinds(node: Any, root: dict) -> set[str] | None:
    """The types `node` takes, from its `type` or from every branch of its `oneOf` / `anyOf`; None where a node says
    none, so it takes anything."""
    node = _ref(node, root) if isinstance(node, dict) else None
    if node is None:
        return None
    t = node.get("type")
    if t is not None:
        return set(t if isinstance(t, list) else [t])
    for many in ("oneOf", "anyOf"):
        branches = node.get(many)
        if branches:
            each = [_kinds(b, root) for b in branches]
            return None if any(k is None for k in each) else set().union(*each)
    return None


def _bare(x: Any, node: Any, root: dict, path: str, key: str | None) -> tuple[str, str, bool, Any] | None:
    """A named entry left with nothing after it (`zz:` as an alias, a word, a workflow's kind): a mistake, as an empty
    list entry is. A row whose kind is a mapping or a list is that row empty already (`_settled`), so only a kind of
    plain values, or one of several kinds, is still nothing here; a kind that takes null or anything passes."""
    if x is not None:
        return None
    kinds = _kinds(node, root)
    if not kinds or "null" in kinds:
        return None
    shapes = " or ".join(TYPES.get(t, t) if t == "boolean" else f"a {TYPES.get(t, t)}" for t in sorted(kinds))
    return _fail("type", _ref(node, root), x, path, key, f"must be {shapes}")


def _settled(v: Any, node: Any, root: dict) -> Any:
    """`v` as the engine reads it: a key of a shape with nothing after it (`retention:`) left out, so its default holds,
    and a row of a table (a name the team gives, such as a class or a wake) with nothing after it given the empty value
    of its kind, `{}` or `[]`, so a row that needs a key says it is missing; a bare `on` that names a key of the shape
    (`key_name`) is that key. A new value; `v` is not changed."""
    node = _ref(node, root) if isinstance(node, dict) else None
    if node is None:
        return v
    if isinstance(v, dict):
        table, props = bool(node.get("x-map")), node.get("properties") or {}
        rows = table or isinstance(node.get("additionalProperties"), dict)
        out = {}
        for k, x in v.items():
            child = _child(node, _key(k), root) if isinstance(k, (str, bool)) else None
            row = table or (rows and _key(k) not in props)
            if x is None:
                empty = _ref(child, root).get("x-empty") if isinstance(child, dict) else None
                if empty is not None:
                    x = empty                   # a key whose nothing is a value of its own (`signature:` signs nothing)
                elif not row and (child is not None or node.get("additionalProperties") is not False):
                    continue
                elif not row:                   # a key the shape does not know, kept so the check refuses it: an
                    pass                        # unquoted comma in `{why: a, b}` makes ` b` one (STK-3765 item 10)
                else:
                    x = _empty(child, root)
            out[_key(k) if isinstance(k, bool) and _key(k) in props else k] = _settled(x, child, root)   # a bare `on`
        return out
    if isinstance(v, list):
        items = _items(node, root)
        return [_settled(x, items, root) for x in v] if items is not None else list(v)
    return v


def _items(node: dict, root: dict) -> dict | None:
    """The node a list's entries take: its `items`, or those of the `oneOf` / `anyOf` branch that is a list."""
    if isinstance(node.get("items"), dict):
        return node["items"]
    for many in ("oneOf", "anyOf"):
        for b in node.get(many) or ():
            b = _ref(b, root)
            if isinstance(b, dict) and b.get("type") == "array" and isinstance(b.get("items"), dict):
                return b["items"]
    return None


def _empty(node: dict | None, root: dict) -> Any:
    """The empty value of a table row's kind: `{}` for a mapping (or a table the file keeps as one), `[]` for a list,
    else None, which the check passes as unset."""
    node = _ref(node, root) if isinstance(node, dict) else None
    if node is None:
        return None
    t = node.get("type")
    ts = t if isinstance(t, list) else [t]
    if "null" in ts:
        return None
    if "object" in ts or (node.get("x-map") and "array" in ts):
        return {}
    if "array" in ts:
        return []
    return None


def _keys_text(v: dict, node: dict, path: str, props: set[str]) -> tuple[str, str, bool, Any] | None:
    """A key that YAML read as something other than text (`2026:` a number, `2026-01-01:` a date, `yes:` true) is a
    mistake where the engine reads names, but for a bare `on` or `off` that names a key of the shape (`key_name`)."""
    for k in v:
        if not isinstance(k, str) and not (isinstance(k, bool) and _key(k) in props):
            if isinstance(k, bool):         # named as YAML read it: the person wrote one of three words
                where = _join(path, json.dumps(k))
                words = "yes, true or on" if k else "no, false or off"
                return where, (f"{where}: YAML reads a key written {words} as {json.dumps(k)}, and a key here is "
                               f"text: write it in quotes"), True, k
            shown = _key(_plain(k)) if k is not None else "null"
            where = _join(path, shown)      # its own words over the node's: a key's shape is said nowhere else
            return where, f"{where}: `{shown}` must be text here: write it in quotes, such as \"{shown}\"", True, k
    return None


def _shape_fits(v: Any, b: dict) -> bool:
    t = b.get("type")
    if t is None:
        return True
    ts = t if isinstance(t, list) else [t]
    return any(_type_ok(v, x, b) for x in ts) or ("array" in ts and b.get("x-map") and isinstance(v, dict))


def key_name(k: Any) -> str:
    """A mapping key as the schema names it: YAML 1.1 reads a bare `on` as true (and `off` as false), as GitHub's
    workflow files know too, so a reaction row's `on:` is `on` here and on the page (cli/admin.py `_plain`)."""
    return "on" if k is True else "off" if k is False else str(k)


_key = key_name


def _plain(v: Any) -> Any:
    if isinstance(v, datetime.date):
        return v.isoformat()
    return v
