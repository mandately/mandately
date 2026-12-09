"""The engine's readings of a row's lineage and history are public names (STK-3294): `engine.lineage`, `started`,
`started_at` and `history`, with no private alias left. A module that still reads an old name fails only when that line
runs: `_released_by_owner`, which main gained while the rename was on its branch, called `_started_at` until 83eaf721,
and only the merge check's owner tests (tests/test_merge_check.py) walk it. This reads every module's source instead.

Other modules keep functions of their own with some of these names (core/checks.py `_lineage` and `_started`,
core/incidents.py `_started`, core/zoom.py `_started_at`, adapters/conformance.py `_history`, `self._started` in the
adapters): a name a module binds itself, or another module's attribute, is not the engine's."""
from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src" / "mandately"
OLD = ("_lineage", "_started", "_started_at", "_history")


def _bound(tree: ast.Module) -> set[str]:
    """Every name the module binds itself, at any depth: its functions and classes, what it assigns, its arguments and
    what it imports."""
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.add(node.name)
        elif isinstance(node, ast.Name) and not isinstance(node.ctx, ast.Load):
            names.add(node.id)
        elif isinstance(node, ast.arg):
            names.add(node.arg)
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            names.update((a.asname or a.name).split(".")[0] for a in node.names)
    return names


def _old_names(path: Path) -> list[str]:
    """`file:line: name` for each read of an old engine name in the module at `path`: a bare name it does not bind,
    `engine.<name>`, or an import of the name from the engine."""
    tree = ast.parse(path.read_text(), str(path))
    own, rel, found = _bound(tree), path.relative_to(ROOT).as_posix(), []
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Load) and node.id in OLD and node.id not in own:
            found.append(f"{rel}:{node.lineno}: {node.id}")
        elif isinstance(node, ast.Attribute) and node.attr in OLD and isinstance(node.value, ast.Name) and \
                node.value.id == "engine":
            found.append(f"{rel}:{node.lineno}: engine.{node.attr}")
        elif isinstance(node, ast.ImportFrom) and (node.module or "").split(".")[-1] == "engine":
            found += [f"{rel}:{node.lineno}: {a.name} imported from the engine" for a in node.names if a.name in OLD]
    return found


def test_no_module_reads_an_old_private_engine_name():
    found = [hit for p in sorted(SRC.rglob("*.py")) for hit in _old_names(p)]
    assert not found, "The engine names these lineage, started, started_at and history now:\n" + "\n".join(found)
