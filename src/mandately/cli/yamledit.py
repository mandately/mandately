# SPDX-License-Identifier: BUSL-1.1
"""Edits to a policy file that keep its comments and layout.

`mand init` writes the team's answers as a change to the pack's own text, never a file from scratch, so the pull
request shows the few lines the team changed and nothing else. Each edit replaces one key's value and is checked by
reading the file back.
"""
from __future__ import annotations

import json
import re
from typing import Any

import yaml

from mandately.core.yamlio import yaml_load

_KEY = re.compile(r"^(\s*)([^\s#:'\"][^#:]*?|'[^']*'|\"[^\"]*\")\s*:(?=\s|$)")


class EditError(ValueError):
    """The edit could not be placed or did not read back as intended; the message names the key."""


def _content(line: str) -> bool:
    s = line.strip()
    return bool(s) and not s.startswith("#")


def _indent(line: str) -> int:
    return len(line) - len(line.lstrip(" "))


def _key(line: str) -> str | None:
    m = _KEY.match(line)
    return m.group(2).strip("'\"") if m else None


def _end(lines: list[str], start: int, indent: int) -> int:
    """One past the last line of the value under the key at `start`."""
    last = start
    for j in range(start + 1, len(lines)):
        ln = lines[j]
        if not _content(ln):
            continue
        ind = _indent(ln)
        if ind > indent or (ind == indent and ln.lstrip().startswith("- ")):
            last = j
            continue
        break
    return last + 1


def _dash(line: str) -> bool:
    return line.lstrip().startswith("- ")


def _undash(line: str) -> str:
    """A block list item's first line as the line of its first key: `  - name: x` reads as `    name: x`."""
    return line.replace("- ", "  ", 1) if _dash(line) else line


def _find(lines: list[str], path: tuple[str, ...]) -> tuple[int, int, int]:
    """(first line, one past the last line, indent) of the key at `path`. A number in the path is an item of a block
    list (`phases.3`, STK-2976): its lines from its `- ` on, at the indent of its keys; a key on the item's first line
    is found there, as if the `- ` were spaces."""
    lo, hi = 0, len(lines)
    start = indent = -1
    item = None                                 # the first line of the item the path is in, when it just stepped in
    for depth, key in enumerate(path):
        body = [i for i in range(lo, hi) if _content(lines[i])]
        if not body:
            raise EditError(f"`{'.'.join(path[:depth + 1])}` not found")
        seen = lambda i: _undash(lines[i]) if i == item else lines[i]
        child = min(_indent(seen(i)) for i in body)
        dashes = [i for i in body if _indent(seen(i)) == child and _dash(seen(i))]
        if key.isdigit() and dashes:
            if int(key) >= len(dashes):
                raise EditError(f"`{'.'.join(path[:depth + 1])}` not found")
            start, indent = dashes[int(key)], child + 2
            lo, hi, item = start, _item_end(lines, start, child), start
            continue
        for i in body:
            if _indent(seen(i)) == child and _key(seen(i)) == key:
                start, indent = i, child
                break
        else:
            raise EditError(f"`{'.'.join(path[:depth + 1])}` not found")
        lo, hi, item = start + 1, _end(lines, start, indent), None
    return start, hi, indent


def _item_end(lines: list[str], start: int, indent: int) -> int:
    """One past the last line of the block list item whose `- ` is at `indent` on line `start`."""
    last = start
    for j in range(start + 1, len(lines)):
        if not _content(lines[j]):
            continue
        if _indent(lines[j]) <= indent:
            break
        last = j
    return last + 1


def _flow_item(text: str, path: tuple[str, ...]) -> int | None:
    """Where `path` goes into a list item written on one line (`- {name: plan, appetite: 3}`): the length of the path
    to that item, or None. A key inside such an item has no line of its own, so the edit is made to the item."""
    lines = text.splitlines(keepends=True)
    for n in range(1, len(path)):
        if not path[n - 1].isdigit():
            continue
        try:
            start, _, _ = _find(lines, path[:n])
        except EditError:
            return None
        if _dash(lines[start]) and lines[start].lstrip()[2:].lstrip().startswith("{"):
            return n
    return None


def _in_item(text: str, path: tuple[str, ...], n: int, change) -> str:
    """The edit to a key inside a one-line list item, made as a change to the whole item (`set_value` on it)."""
    item = _get(yaml_load(text), path[:n])
    if not isinstance(item, dict):
        raise EditError(f"`{'.'.join(path[:n])}` is no mapping")
    new = json.loads(json.dumps(item, default=str))
    inner = new
    for k in path[n:-1]:
        inner = inner[int(k)] if isinstance(inner, list) else inner[k]
    change(inner, path[-1])
    return set_value(text, path[:n], new)


def _scalar(v: Any) -> str:
    return yaml.safe_dump([v], default_flow_style=True, width=10_000, sort_keys=False).strip()[1:-1]


def _in_line(line: str, old: dict, new: dict) -> str | None:
    """The lines of a mapping written in braces (`built: {owner: reviewer, timeout_h: 1}`, or one that goes on over the
    next lines) with only the changed values replaced, every other character kept: spacing, quoting, `12.50`, the
    comments and where the lines break. A key is looked for outside the comments. None when keys came or went, or a
    value is not one token."""
    if set(old) != set(new):
        return None
    out = line
    for k, v in new.items():
        if old[k] == v:
            continue
        if isinstance(v, (dict, list)) or isinstance(old[k], (dict, list)):
            return None
        hits = list(re.finditer(r"([{,]\s*" + re.escape(str(k)) + r"\s*:[ \t]*)(" + _VALUE + r")([ \t]*\n?\s*[,}])",
                                _uncommented(out)))
        if len(hits) != 1:
            return None
        m = hits[0]
        out = out[:m.start(2)] + _scalar(v) + out[m.end(2):]
    return out


# One value in braces: quoted (which may hold brackets and commas, as a pattern does), or a plain token.
_VALUE = r"""'(?:[^'\n]|'')*'|"(?:[^"\\\n]|\\.)*"|[^,{}\[\]\n]*?"""


def _uncommented(text: str) -> str:
    """The text with every comment blanked to spaces, so a search never lands in one and its offsets still fit."""
    out = []
    for line in text.splitlines(keepends=True):
        col, comment = _comment(line)
        if comment:
            line = line[:col] + " " * len(comment) + line[col + len(comment):]
        out.append(line)
    return "".join(out)


def _comment(line: str) -> tuple[int, str]:
    """The comment at the end of a key line, as (its column, its text), or (0, '')."""
    head = _KEY.match(line)
    off = head.end() if head else 0
    quote, start, i = None, True, off   # `start`: where a value may begin, so a quote there opens a quoted text
    while i < len(line):
        ch = line[i]
        if quote == "'":                # '' is a quote inside single quotes
            if ch == "'":
                if line[i + 1:i + 2] == "'":
                    i += 1
                else:
                    quote, start = None, False
        elif quote == '"':              # \" is a quote inside double quotes
            if ch == "\\":
                i += 1
            elif ch == '"':
                quote, start = None, False
        elif ch in "'\"" and start:
            quote = ch
        elif ch == "#" and (i == 0 or line[i - 1] in " \t"):
            return i, line[i:].rstrip("\n")
        elif ch not in " \t":           # an apostrophe inside a plain text (`don't`) opens nothing
            start = ch in "[{," or (ch in ":-?" and line[i + 1:i + 2] in ("", " ", "\t", "\n"))
        i += 1
    return 0, ""


def _with(head: str, comment: tuple[int, str]) -> str:
    """A line with the comment kept at its column, or two spaces after the value when the value is longer."""
    col, text = comment
    return f"{head}{' ' * max(2, col - len(head))}{text}\n" if text else f"{head}\n"


Item = Any  # a value, or (value, comment) to write a comment beside a list item


def _plain(v: Any) -> Any:
    if isinstance(v, tuple):
        return _plain(v[0])
    if isinstance(v, list):
        return [_plain(x) for x in v]
    if isinstance(v, dict):
        return {k: _plain(x) for k, x in v.items()}
    return v


def _hkey(v: Any) -> Any:
    """An item as a key: itself when it can be one, else its JSON with sorted keys (a mapping item, a list item)."""
    return json.dumps(v, sort_keys=True, default=str) if isinstance(v, (dict, list)) else v


def _items(lines: list[str]) -> dict:
    """The block-list item lines of a value, by the item they hold (`_hkey`), so an item that stays keeps its lines: a
    `- {when: [...], then: x,` item that goes on over the next lines keeps them all, comments and all."""
    out, cur = {}, []

    def close():
        if not cur:
            return
        try:
            got = yaml_load("".join(ln.strip() + "\n" for ln in cur))
        except yaml.YAMLError:
            return
        if isinstance(got, list) and len(got) == 1 and isinstance(got[0], (str, int, float, dict, list)):
            out.setdefault(_hkey(got[0]), "".join(cur))
    for ln in lines:
        if ln.lstrip().startswith("- "):
            close()
            cur = [ln]
        elif cur and ln.strip() and not ln.lstrip().startswith("#") and len(ln) - len(ln.lstrip()) > len(cur[0]) - len(cur[0].lstrip()):
            cur.append(ln)              # the item goes on over this line
        else:
            close()
            cur = []
    close()
    return out


def _flow(line: str) -> bool:
    """Whether the key on this line holds a mapping written on the line itself: `built: {owner: reviewer}`."""
    head = _KEY.match(line)
    return bool(head) and line[head.end():].lstrip().startswith("{")


def _render(key: str, value: Any, indent: int, comment: tuple[int, str], block: bool,
            kept: dict | None = None, flow: bool = False) -> list[str]:
    pad, inner = " " * indent, " " * (indent + 2)
    kept = kept or {}
    if flow and isinstance(value, dict) and value:
        return [_with(f"{pad}{key}: {_scalar(_plain(value))}", comment)]
    if isinstance(value, list):
        commented = any(isinstance(x, tuple) for x in value)
        if not value or not (block or commented):
            return [_with(f"{pad}{key}: [{', '.join(_scalar(_plain(x)) for x in value)}]", comment)]
        out = [_with(f"{pad}{key}:", comment)]
        for x in value:
            v, note = (x[0], f"  # {x[1]}") if isinstance(x, tuple) and x[1] else (_plain(x), "")
            out.append(kept[_hkey(v)] if not note and _hkey(v) in kept else f"{inner}- {_scalar(v)}{note}\n")
        return out
    if isinstance(value, dict):
        if not value:
            return [_with(f"{pad}{key}: {{}}", comment)]
        out = [_with(f"{pad}{key}:", comment)]
        for k, v in value.items():
            if isinstance(v, dict) and v and all(isinstance(x, dict) for x in v.values()):
                out += _render(str(k), v, indent + 2, (0, ""), False)     # a mapping of mappings: one entry a line
            else:
                out.append(f"{inner}{_scalar(str(k))}: {_scalar(v)}\n")
        return out
    return [_with(f"{pad}{key}: {_scalar(value)}", comment)]


def _get(doc: Any, path: tuple[str, ...]) -> Any:
    for key in path:
        doc = doc[int(key)] if isinstance(doc, list) and key.isdigit() else doc[key]
    return doc


def set_value(text: str, path: tuple[str, ...] | str, value: Any, block: bool = False) -> str:
    """`text` with the value at `path` replaced by `value`, comments and every other line kept.

    A list is written in flow style (`[a, b]`) unless `block` is set, an item carries a comment, or it was written one
    item a line (then each item that stays keeps its line, comment and all); a mapping is written as a block, or on its
    line when it was written there (`built: {owner: reviewer}`). Raises EditError when
    the key is missing or the result does not read back.
    """
    path = tuple(path.split(".")) if isinstance(path, str) else path
    n = _flow_item(text, path)
    if n is not None:
        return _in_item(text, path, n, lambda inner, k: inner.__setitem__(k, _plain(value)))
    lines = text.splitlines(keepends=True)
    if lines and not lines[-1].endswith("\n"):
        lines[-1] += "\n"
    start, end, indent = _find(lines, path)
    if path[-1].isdigit() and _dash(lines[start]):
        return _set_item(text, lines, path, start, end, indent, value)
    want = _plain(value)
    if isinstance(want, dict):
        want = {str(k): v for k, v in want.items()}
    try:
        if _get(yaml_load(text), path) == want:
            return text                     # already says this: no change, so no line in the delta
    except (yaml.YAMLError, KeyError, TypeError, IndexError):
        pass
    try:
        before = _get(yaml_load(text), path)
    except (yaml.YAMLError, KeyError, TypeError, IndexError):
        before = None
    narrow = (_in_line("".join(lines[start:end]), before, want) if not block and _flow(lines[start])
              and isinstance(before, dict) and isinstance(want, dict) else None)
    if narrow is not None:              # the values replaced in place, on the lines they are on: kept when it reads back
        try:
            if _get(yaml_load("".join(lines[:start] + [narrow] + lines[end:])), path) != want:
                narrow = None
        except (yaml.YAMLError, KeyError, TypeError, IndexError):
            narrow = None
    if isinstance(want, list) and any(ln.lstrip().startswith("- ") for ln in lines[start + 1:end]):
        block = True                    # a list written one item a line stays so: unchanged items keep their lines
    rendered = [narrow] if narrow is not None else _render(path[-1], value, indent, _comment(lines[start]), block,
                                                             _items(lines[start + 1:end]), flow=not block and _flow(lines[start]))
    if narrow is None and _dash(lines[start]):         # a key on an item's first line keeps the item's `- `
        rendered[0] = rendered[0][:indent - 2] + "- " + rendered[0][indent:]
    out = "".join(lines[:start] + rendered + lines[end:])
    try:
        got = _get(yaml_load(out), path)
    except (yaml.YAMLError, KeyError, TypeError, IndexError) as e:
        raise EditError(f"`{'.'.join(path)}`: the edit does not read back ({e})") from e
    if got != want and not (got is None and want == []):
        raise EditError(f"`{'.'.join(path)}`: wrote {want!r} but it reads back as {got!r}")
    return out


def _set_item(text: str, lines: list[str], path: tuple[str, ...], start: int, end: int, indent: int, value: Any) -> str:
    """`set_value` on a list item by its number: a one-line `- {...}` item keeps every character but the values that
    changed; any other item is written on one line, `- {...}`."""
    want = _plain(value)
    before = _get(yaml_load(text), path)
    if before == want:
        return text
    item = "".join(lines[start:end])
    flow = item.lstrip()[2:].lstrip().startswith("{")
    narrow = _in_line(item, before, want) if flow and isinstance(before, dict) and isinstance(want, dict) else None
    whole = _with(f"{' ' * (indent - 2)}- {_scalar(want)}", _comment(item) if end == start + 1 else (0, ""))
    out = "".join(lines[:start] + [narrow or whole] + lines[end:])
    try:
        got = _get(yaml_load(out), path)
    except (yaml.YAMLError, KeyError, TypeError, IndexError) as e:
        raise EditError(f"`{'.'.join(path)}`: the edit does not read back ({e})") from e
    if got != want:
        raise EditError(f"`{'.'.join(path)}`: wrote {want!r} but it reads back as {got!r}")
    return out


def put(text: str, path: tuple[str, ...] | str, value: Any, after: str | None = None) -> str:
    """`set_value`, or the key added when the file does not have it yet: a top-level key above the first key (below the
    file's opening comments), a key in a block at the end of that block, or right after its sibling `after` when that
    is given and there. A new mapping is written on its line when the siblings around it are (`review: {owner: x}`).
    Raises EditError when its parent is missing or written on one line, or the result does not read back."""
    path = tuple(path.split(".")) if isinstance(path, str) else path
    n = _flow_item(text, path)
    if n is not None:
        return _in_item(text, path, n, lambda inner, k: inner.__setitem__(k, _plain(value)))
    lines = text.splitlines(keepends=True)
    if lines and not lines[-1].endswith("\n"):
        lines[-1] += "\n"
    added = _appended(lines, path, value) if path[-1].isdigit() else None
    if added is not None:
        return _read_back(added, path, value)
    try:
        _find(lines, path)
    except EditError:
        pass
    else:       # a list of rows (mappings) is written one row a line, as a table reads (STK-3634's rules step),
        rows = isinstance(value, list) and bool(value) and all(isinstance(x, dict) for x in value)
        try:    # but in a mapping written on one line, in its line
            return set_value(text, path, value, block=rows)
        except EditError:
            if not rows:
                raise
            return set_value(text, path, value)
    flow = False
    if len(path) == 1:
        at, indent = next((i for i, ln in enumerate(lines) if _content(ln) and ln.strip() != "---"), len(lines)), 0
        if after is not None:
            try:
                _, at, _ = _find(lines, (after,))
            except EditError:
                pass
    else:
        start, at, _ = _find(lines, path[:-1])
        body = [i for i in range(start + 1, at) if _content(lines[i])]
        if not body:
            raise EditError(f"`{'.'.join(path[:-1])}` is written on one line, so `{path[-1]}` cannot be added to it")
        indent = min(_indent(lines[i]) for i in body)
        siblings = [i for i in body if _indent(lines[i]) == indent and _key(lines[i])]
        flow = bool(siblings) and all(_flow(lines[i]) for i in siblings)
        if after is not None:
            try:
                _, at, _ = _find(lines, path[:-1] + (after,))
            except EditError:
                pass
            else:                               # the block's comments right after the sibling stay with the next key
                while at > start + 1 and not _content(lines[at - 1]):
                    at -= 1
    return _read_back("".join(lines[:at] + _render(path[-1], value, indent, (0, ""), False, flow=flow) + lines[at:]),
                      path, value)


def _appended(lines: list[str], path: tuple[str, ...], value: Any) -> str | None:
    """A block list's new last item, at the place one past its end (`guides.2` of a list of 2: Settings > Company's Add
    a guide), on one line of its own after the last item; None where `path` names no such place."""
    try:
        start, end, _ = _find(lines, path[:-1])
    except EditError:
        return None
    body = [i for i in range(start + 1, end) if _content(lines[i])]
    dashes = [i for i in body if _dash(lines[i]) and _indent(lines[i]) == min(_indent(lines[j]) for j in body)]
    if not dashes or len(dashes) != int(path[-1]):
        return None
    at = _item_end(lines, dashes[-1], _indent(lines[dashes[-1]]))
    return "".join(lines[:at] + [f"{' ' * _indent(lines[dashes[-1]])}- {_scalar(_plain(value))}\n"] + lines[at:])


def _read_back(out: str, path: tuple[str, ...], value: Any) -> str:
    """`out`, once the value at `path` reads back as written; EditError naming the key where it does not."""
    try:
        got = _get(yaml_load(out), path)
    except (yaml.YAMLError, KeyError, TypeError, IndexError) as e:
        raise EditError(f"`{'.'.join(path)}`: the edit does not read back ({e})") from e
    if got != _plain(value):
        raise EditError(f"`{'.'.join(path)}`: wrote {_plain(value)!r} but it reads back as {got!r}")
    return out


NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_.-]*")         # a plain key: a state, or an event such as pr.opened


def rename(text: str, path: tuple[str, ...] | str, to: str) -> str:
    """`text` with the key at `path` called `to` (a state's new name, STK-3121): its value, its comments and its place
    among its siblings kept, on its own line. Raises EditError when the key is missing, `to` is no plain name or is
    there already, or the result does not read back as the same mapping with the one key renamed."""
    path = tuple(path.split(".")) if isinstance(path, str) else path
    if not isinstance(to, str) or not NAME.fullmatch(to):
        raise EditError(f"`{to}` is no name: letters, digits, _, . and -, starting with a letter")
    doc = yaml_load(text)
    parent = _get(doc, path[:-1]) if len(path) > 1 else doc
    if not isinstance(parent, dict) or path[-1] not in parent:
        raise EditError(f"`{'.'.join(path)}` not found")
    if to in parent:
        raise EditError(f"`{'.'.join(path[:-1] + (to,))}` is there already")
    lines = text.splitlines(keepends=True)
    start, _, _ = _find(lines, path)
    m = _KEY.match(_undash(lines[start]))              # `- ` read as spaces keeps every offset
    lines[start] = lines[start][:m.start(2)] + to + lines[start][m.end(2):]
    out = "".join(lines)
    want = {(to if k == path[-1] else k): v for k, v in parent.items()}
    try:
        got = _get(yaml_load(out), path[:-1]) if len(path) > 1 else yaml_load(out)
    except (yaml.YAMLError, KeyError, TypeError, IndexError) as e:
        raise EditError(f"`{'.'.join(path)}`: the file does not read back renamed ({e})") from e
    if not isinstance(got, dict) or list(got.items()) != list(want.items()):
        raise EditError(f"`{'.'.join(path)}`: the file does not read back with only that key renamed")
    return out


def remove(text: str, path: tuple[str, ...] | str) -> str:
    """`text` without the key at `path` and its value; every other line, comments included, kept. Raises EditError
    when the key is missing or the result still holds it."""
    path = tuple(path.split(".")) if isinstance(path, str) else path
    n = _flow_item(text, path)
    if n is not None:
        return _in_item(text, path, n, lambda inner, k: inner.pop(k) if k in inner else None)
    lines = text.splitlines(keepends=True)
    if lines and not lines[-1].endswith("\n"):
        lines[-1] += "\n"
    start, end, _ = _find(lines, path)
    out = "".join(lines[:start] + lines[end:])
    try:
        parent = _get(yaml_load(out), path[:-1])     # a list item's key too (`phases.2.optional`)
    except (yaml.YAMLError, KeyError, TypeError, IndexError) as e:
        raise EditError(f"`{'.'.join(path)}`: the file does not read back without it ({e})") from e
    if isinstance(parent, dict) and path[-1] in parent:
        raise EditError(f"`{'.'.join(path)}` is still there after removing it")
    return out
