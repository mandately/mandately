"""Every name read off one of Mandately's own modules under src/ is one the module has: a function a change deletes
keeps no caller (STK-6056: the Starting screen still called `wait_kinds.held_kind` after it was deleted, and only the
browser lane drove it)."""
from __future__ import annotations

import ast
import importlib
from pathlib import Path


def test_every_name_read_off_a_module_of_ours_is_one_it_has():
    """A name a file assigns or takes as an argument is not a module there; a read behind `hasattr(module, "name")`
    is one the file expects may be gone (core.replay's older shift)."""
    root = Path(__file__).resolve().parents[1] / "src"
    missing = []
    for p in sorted((root / "mandately").rglob("*.py")):
        source = p.read_text()
        tree = ast.parse(source)
        mods = {}
        for n in ast.walk(tree):
            if isinstance(n, ast.ImportFrom) and n.level == 0 and (n.module or "").startswith("mandately"):
                for a in n.names:
                    try:
                        mods[a.asname or a.name] = importlib.import_module(f"{n.module}.{a.name}")
                    except ImportError:
                        pass                    # a function or a constant, not a module
            elif isinstance(n, ast.Import):
                mods.update({a.asname: importlib.import_module(a.name) for a in n.names
                             if a.asname and a.name.startswith("mandately")})
        local = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)} | {
            a.arg for n in ast.walk(tree) if isinstance(n, ast.arguments) for a in (*n.posonlyargs, *n.args, *n.kwonlyargs)}
        missing += [f"{p.relative_to(root)}:{n.lineno} {n.value.id}.{n.attr}" for n in ast.walk(tree)
                    if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id in mods
                    and n.value.id not in local and not hasattr(mods[n.value.id], n.attr)
                    and f'hasattr({n.value.id}, "{n.attr}")' not in source]
    assert not missing, missing
