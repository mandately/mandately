"""No team's metadata word in the engine (STK-3626): what routes on an issue's board metadata is a row of the team's
rules, a term of the one metadata operator (core.selection OPERATOR) or a mark the pack names (playbooks.yml `marks`),
never a key the engine's code reads by name. The keys the engine reads by name are its own (ENGINE_KEYS), each
documented as Mandately's; core.old_rules keeps the words of an older format, read once.

The check reads every module's syntax for a key read by name from an issue's metadata: `md.get("x")`, `md["x"]`,
`(row.data.get("metadata") or {}).get("x")` and the like, on a mapping named `md`, `meta` or `metadata`, one from
`.get("metadata")` or `["metadata"]`, `_md(...)`, or a conditional that gives one of these. Adapters read an outside system's own shapes (AGENTS.md rule 2:
code for an adapter reading a new outside shape), so they are not read."""
from __future__ import annotations

import ast
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src" / "mandately"
SKIP = ("adapters/", "core/old_rules.py")
NAMES = {"md", "meta", "metadata"}
# Mandately's own keys: written by the engine, by its agents' playbooks or by a person through its commands, each named
# in the docs as Mandately's.
ENGINE_KEYS = {
    "verify", "shots", "recheck", "fixture", "verify_timeout",   # the box check an issue asks for (core.minter)
    "verify_with",                                               # the issues whose check it runs as parts (STK-4124)
    "land_with", "fixes_incident", "learnings",                  # core.integrator, core.incidents, the learnings drain
    "train_members",                                             # a train's issue lists its requests (core.shipper)
    "impact",                                                    # an issue's impact class (classes.yml)
    "ledger_kind",                                               # the ask and step mark
    "class",                                                     # its class of work, as a person's word writes it
    "role",                                                      # the role a plan item names (core.plans)
    "check",                                                     # an item's own look, owed whatever it touches (core.gate)
}
# What is left to move, by file: the keys read by name that are another item's (STK-3297's plan). Empty since STK-3280
# moved the last five (`type`, `released_at`, `release_pos`, `signature`, `severity`) into the pack's marks: it stays
# empty.
LEFT: dict[str, set[str]] = {}


def _metadata(n: ast.AST) -> bool:
    """Does the expression hold an issue's metadata mapping?"""
    if isinstance(n, ast.Name):
        return n.id in NAMES
    if isinstance(n, ast.BoolOp):                       # (row.data.get("metadata") or {})
        return any(_metadata(v) for v in n.values)
    if isinstance(n, ast.IfExp):                        # ((w.data.get("metadata") or {}) if w else {})
        return _metadata(n.body) or _metadata(n.orelse)
    if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "get" and n.args:
        return isinstance(n.args[0], ast.Constant) and n.args[0].value == "metadata"
    if isinstance(n, ast.Subscript):
        return isinstance(n.slice, ast.Constant) and n.slice.value == "metadata"
    return isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "_md"


def reads(tree: ast.AST) -> set[str]:
    """The metadata keys the module reads by name."""
    out = set()
    for n in ast.walk(tree):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "get" and n.args and \
                isinstance(n.args[0], ast.Constant) and isinstance(n.args[0].value, str) and _metadata(n.func.value):
            out.add(n.args[0].value)
        elif isinstance(n, ast.Subscript) and isinstance(n.slice, ast.Constant) and isinstance(n.slice.value, str) \
                and isinstance(n.ctx, ast.Load) and _metadata(n.value):
            out.add(n.slice.value)
        elif isinstance(n, ast.Compare) and isinstance(n.left, ast.Constant) and str(n.left.value).isidentifier() and \
                any(isinstance(o, (ast.In, ast.NotIn)) for o in n.ops) and any(_metadata(c) for c in n.comparators):
            out.add(n.left.value)
    return out


def found() -> dict[str, set[str]]:
    out = {}
    for p in sorted(SRC.rglob("*.py")):
        rel = str(p.relative_to(SRC))
        if rel.startswith(SKIP):
            continue
        words = reads(ast.parse(p.read_text(), str(p))) - ENGINE_KEYS
        if words:
            out[rel] = words
    return out


def test_no_team_metadata_word_is_read_by_name_in_the_engine():
    assert found() == LEFT, {f: (found().get(f), LEFT.get(f)) for f in set(found()) | set(LEFT)
                             if found().get(f) != LEFT.get(f)}


def test_the_check_finds_each_kind_of_read():
    cases = {'md.get("host_session")': {"host_session"}, 'md["size"]': {"size"}, '"due" in md': {"due"},
             '(row.data.get("metadata") or {}).get("kind")': {"kind"}, '_md(row).get("type")': {"type"},
             'r.data["metadata"]["x"]': {"x"}, 'md.get(marks["parked"])': set(), 'data.get("start_date")': set(),
             'event.data.get("size")': set(),
             '((w.data.get("metadata") or {}) if w else {}).get("land_after")': {"land_after"}}
    for code, want in cases.items():
        assert reads(ast.parse(code)) == want, code
