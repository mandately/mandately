"""No code reads a value back out of an event id (STK-3335). A transition's values travel in its `data`; its event id is
only what the ledger's dedupe needs (`UNIQUE (row_id, event, to_state)`), and an ask row's `data["event"]` only the id
it was raised under. The ids of a ledger recorded before schema 4 are read once, by the step that fills their `data`
(core/migrations.py, the one place the old shapes stay).

The check reads every module's syntax: a split, a prefix or substring test, a slice or a regex over an expression that
holds an event id (a `.event`, a `["event"]`, a `.get("event")`), and any use of `FORWARDED` but building an id. An
`in` over a tuple that holds an id (`x not in (None, word["event"])`) reads as a parse too: compare with `!=` (STK-5630).
To match an id, build it whole and compare with `==`."""
from __future__ import annotations

import ast
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src" / "mandately"
OLD_SHAPES = {"core/migrations.py"}     # the fill: the old id shapes, read once
PARSE = {"split", "rsplit", "partition", "rpartition", "startswith", "endswith", "removeprefix", "removesuffix", "find",
         "rfind", "index", "rindex", "count", "replace"}
REGEX = {"search", "match", "fullmatch", "findall", "finditer", "sub", "subn"}
ID_KEYS = {"event"}
ID_NAMES = {"event", "eid", "event_id", "wait_key"}    # a variable that holds an id (an `Event` has no split)


def _holds_id(node: ast.AST) -> bool:
    """Does the expression hold an event id: a `.event`, a `["event"]` or a `.get("event")` anywhere in it, or is it a
    variable named for one (`event.kind` is an `Event`'s kind, not an id)?"""
    if isinstance(node, ast.Name) and node.id in ID_NAMES:
        return True
    for n in ast.walk(node):
        if isinstance(n, ast.Attribute) and n.attr == "event":
            return True
        if isinstance(n, ast.Subscript) and isinstance(n.slice, ast.Constant) and n.slice.value in ID_KEYS:
            return True
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "get" and n.args and \
                isinstance(n.args[0], ast.Constant) and n.args[0].value in ID_KEYS:
            return True
    return False


def _forwarded(node: ast.AST) -> bool:
    return (isinstance(node, ast.Name) and node.id == "FORWARDED") or \
        (isinstance(node, ast.Attribute) and node.attr == "FORWARDED")


def parses(tree: ast.AST) -> list[int]:
    """The lines that read a value out of an event id."""
    out = []
    for n in ast.walk(tree):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute):
            if n.func.attr in PARSE and _holds_id(n.func.value):
                out.append(n.lineno)
            elif n.func.attr in REGEX and any(_holds_id(a) for a in n.args):
                out.append(n.lineno)
            elif any(_forwarded(a) for a in n.args):
                out.append(n.lineno)
        elif isinstance(n, ast.Compare) and any(isinstance(o, (ast.In, ast.NotIn)) for o in n.ops):
            if _forwarded(n.left) or any(_holds_id(c) for c in n.comparators):
                out.append(n.lineno)
        elif isinstance(n, ast.Subscript) and isinstance(n.slice, ast.Slice) and \
                isinstance(n.value, (ast.Attribute, ast.Subscript, ast.Name, ast.Call)) and _holds_id(n.value):
            out.append(n.lineno)
    return sorted(set(out))


def found() -> dict[str, list[int]]:
    out = {}
    for p in sorted(SRC.rglob("*.py")):
        rel = str(p.relative_to(SRC))
        if rel in OLD_SHAPES:
            continue
        lines = parses(ast.parse(p.read_text(), str(p)))
        if lines:
            out[rel] = lines
    return out


# What is left to move onto `data`, by file: the count of lines. It only shrinks; empty when STK-3335 is done.
LEFT: dict[str, int] = {}


def test_no_code_reads_a_value_back_out_of_an_event_id():
    got = {f: len(lines) for f, lines in found().items()}
    assert got == LEFT, {f: found().get(f) for f in set(got) | set(LEFT) if got.get(f) != LEFT.get(f)}


def test_the_check_finds_each_kind_of_parse():
    cases = {
        't.event.split("#", 1)[0]': 1, 'FORWARDED in t.event': 1, '_SET.search(t.event)': 1, 't.event[3:]': 1,
        'str(row.data.get("event") or "").startswith(x)': 1, 'x.split(FORWARDED, 1)': 1, '"#a" in rv["event"]': 1,
        't.event == x': 0, 'event.kind.startswith("run.")': 0, 'f"{e.id}{FORWARDED}{k}"': 0, 't.data["base"]': 0,
    }
    for code, n in cases.items():
        assert len(parses(ast.parse(code))) == n, code
