# SPDX-License-Identifier: BUSL-1.1
"""Every reply an ask offers is heard on the issue the ask is posted on (STK-4116).

The asks are read from the code itself: each `Ask(...)` the package builds, its replies where they are written there
(a literal, a module's constant, a list assigned in the same function, a list each caller of the function passes, or
the options of each instance of the class whose method builds it). A reply is heard where the ask is posted when:
- it is a command (core.commands `parse`, a team's own words aside): core.engine reads it on any issue, and on an ask's
  own issue carries it to the work the ask is about (`_for`), as core.shipper does (`_work_issue`, `_repin_issues`);
- the ask is a `decide` or `test` ask (its `needs` or its head word): any reply closes it (core.asks `track`, `took`);
- or the ask's replies are its own (`own_replies`): its row keeps them and is closed on its own issue by one of them.
An ask whose replies this cannot read fails, until it is named in UNREAD with what reads its replies. Before, the
Conductor's ask on STK-3947 offered `repin`, which the shipper read on a train's issue alone, and nothing caught it.
"""
from __future__ import annotations

import ast
from pathlib import Path

import pytest

import mandately
from mandately.core import commands

SRC = Path(mandately.__file__).parent
# Asks whose replies are not in the code, each with what reads them where it is posted
UNREAD = {
    ("core/asks.py", "from_row"): "an ask rebuilt from its own row: the replies it was posted with, checked where built",
    ("core/asks.py", "track"): "an agent's ask, opened from the comment the `ask` tool posted: read by `took`",
    ("core/tools.py", "_ask"): "an agent's ask: a decide or test ask takes any reply, a word ask its word (`took`)",
    ("core/timeouts.py", "ask_for"): "a time limit's own replies (lifecycle.yml `ask_replies`), read on its own "
                                        "issue by core.asks `_limit_reply`",
    ("core/timeouts.py", "_stalled_ask"): "the same time limit's own replies, read by core.asks `_limit_reply`",
    ("core/reactions.py", "*"): "a reaction row's ask (`host.blocks`): `go` or `hold` by default, a pack's own "
                                "options read by core.asks `_takes_own` on its own issue",
}
DECIDE = ("decide", "test")


def _texts(node: ast.AST, mod: "Module", fn: ast.FunctionDef | None, depth: int = 0) -> list[str] | None:
    """The texts a reply's expression starts with: a string; an f-string up to its first value, either branch of a
    leading `x if c else y`; a module's constant, or a name bound once in `fn`; what a function of the module returns.
    None when it cannot be read."""
    if depth > 5:
        return None
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return [node.value]
    if isinstance(node, ast.JoinedStr) and node.values:
        head = node.values[0]
        if isinstance(head, ast.Constant):
            return [head.value]
        if isinstance(head, ast.FormattedValue) and isinstance(head.value, ast.IfExp):
            out = [_texts(b, mod, fn, depth + 1) for b in (head.value.body, head.value.orelse)]
            return None if any(o is None for o in out) else [x for o in out for x in o]
        return None
    if isinstance(node, ast.Name):
        bound = _bound(node.id, fn) if fn is not None else []
        if len(bound) == 1:
            return _texts(bound[0], mod, fn, depth + 1)
        return _texts(mod.consts[node.id], mod, None, depth + 1) if node.id in mod.consts else None
    if isinstance(node, ast.IfExp):
        out = [_texts(b, mod, fn, depth + 1) for b in (node.body, node.orelse)]
        return None if any(o is None for o in out) else [x for o in out for x in o]
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in mod.functions:
        f = mod.functions[node.func.id]
        out = [_texts(r.value, mod, f, depth + 1) for r in ast.walk(f) if isinstance(r, ast.Return) and r.value]
        return None if not out or any(o is None for o in out) else [x for o in out for x in o]
    return None


def _bound(name: str, fn: ast.FunctionDef | None) -> list[ast.AST]:
    """What `name` is bound to in `fn`: `name = x`, or its place in `a, name = x, y`."""
    out = []
    for n in ast.walk(fn) if fn is not None else ():
        for t in n.targets if isinstance(n, ast.Assign) else ():
            if isinstance(t, ast.Name) and t.id == name:
                out.append(n.value)
            elif isinstance(t, ast.Tuple) and isinstance(n.value, ast.Tuple) and len(t.elts) == len(n.value.elts):
                out += [v for k, v in zip(t.elts, n.value.elts) if isinstance(k, ast.Name) and k.id == name]
    return out


def _tuples(node: ast.AST | None, fn: ast.FunctionDef | None = None) -> list[ast.AST] | None:
    """The first element of each `(reply, what it does)` of a literal list or tuple, a name bound to one in `fn`
    included, else None."""
    if not isinstance(node, (ast.List, ast.Tuple)):
        return None
    out = []
    for e in node.elts:
        if isinstance(e, ast.Name) and len(bound := _bound(e.id, fn)) == 1:
            e = bound[0]
        if not isinstance(e, ast.Tuple) or not e.elts:
            return None
        out.append(e.elts[0])
    return out


class Module:
    def __init__(self, path: Path):
        self.path, self.name = path, path.relative_to(SRC).as_posix()
        self.tree = ast.parse(path.read_text())
        self.consts = {t.id: n.value for n in self.tree.body if isinstance(n, ast.Assign)
                       for t in n.targets if isinstance(t, ast.Name)}
        self.parents: dict[ast.AST, ast.AST] = {c: p for p in ast.walk(self.tree) for c in ast.iter_child_nodes(p)}
        self.functions = {n.name: n for n in self.tree.body if isinstance(n, ast.FunctionDef)}

    def enclosing(self, node: ast.AST, kind) -> ast.AST | None:
        while node in self.parents:
            node = self.parents[node]
            if isinstance(node, kind):
                return node
        return None

    def calls(self, name: str) -> list[ast.Call]:
        return [n for n in ast.walk(self.tree) if isinstance(n, ast.Call)
                and (getattr(n.func, "id", None) == name or getattr(n.func, "attr", None) == name)]


def _arg(call: ast.Call, fn: ast.FunctionDef, name: str) -> ast.AST | None:
    """The argument `call` passes for `fn`'s parameter `name`."""
    for k in call.keywords:
        if k.arg == name:
            return k.value
    names = [a.arg for a in fn.args.args]
    i = names.index(name) if name in names else -1
    return call.args[i] if 0 <= i < len(call.args) else None


def _narrows(value: ast.AST, name: str) -> bool:
    """Is `value` some of `name` itself (`options[:1]`, `[o for o in options if ...]`), which offers nothing new?"""
    if isinstance(value, ast.Subscript):
        return getattr(value.value, "id", None) == name
    return isinstance(value, ast.ListComp) and getattr(value.generators[0].iter, "id", None) == name


def _resolve(expr: ast.AST | None, at: ast.AST, mod: Module, depth: int = 0) -> list[list[ast.AST]] | None:
    """Each list of replies `expr` (an Ask's `options`, read at the node `at`) can be, or None when it cannot be read
    from the code: a literal, its slice, a list assigned in the same function, a list each caller passes for a
    parameter (followed through callers that pass on their own), or each instance's options of the class whose method
    reads `self.options`."""
    if expr is None or depth > 5:
        return None
    fn = mod.enclosing(at, (ast.FunctionDef,))
    got = _tuples(expr, fn)
    if got is not None:
        return [got]
    if isinstance(expr, ast.Subscript) and isinstance(expr.slice, ast.Slice):     # `options[:1]`: fewer of them
        return _resolve(expr.value, at, mod, depth + 1)
    if isinstance(expr, ast.IfExp):                    # `[a, b] if x else [b, a]`: either
        out = [_resolve(v, at, mod, depth + 1) for v in (expr.body, expr.orelse)]
        return None if any(o is None for o in out) else [x for o in out for x in o]
    if isinstance(expr, ast.Name) and fn is not None:
        assigned = [v for v in _bound(expr.id, fn) if not _narrows(v, expr.id)]
        if assigned:
            out = [_resolve(v, v, mod, depth + 1) for v in assigned]
            return None if any(o is None for o in out) else [x for o in out for x in o]
        if expr.id in [a.arg for a in fn.args.args]:     # a parameter: what each caller passes
            out = [_resolve(_arg(c, fn, expr.id), c, mod, depth + 1) for c in mod.calls(fn.name)]
            return None if not out or any(o is None for o in out) else [x for o in out for x in o]
    if isinstance(expr, ast.Call) and getattr(expr.func, "id", None) == "list" and expr.args and \
            isinstance(expr.args[0], ast.Attribute) and getattr(expr.args[0].value, "id", None) == "self":
        cls, attr = mod.enclosing(at, (ast.ClassDef,)), expr.args[0].attr       # each instance's options
        fields = [n.target.id for n in cls.body if isinstance(n, ast.AnnAssign)] if cls is not None else []
        out = []
        for c in mod.calls(cls.name) if cls is not None else []:
            given = next((k.value for k in c.keywords if k.arg == attr), None)
            if given is None and attr in fields and fields.index(attr) < len(c.args):
                given = c.args[fields.index(attr)]
            out.append(_resolve(given, c, mod, depth + 1))
        return None if not out or any(o is None for o in out) else [x for o in out for x in o]
    return None


def _kw(call: ast.Call, name: str) -> ast.AST | None:
    return next((k.value for k in call.keywords if k.arg == name), None)


OWN_WORD = "<its word>"          # `word(needs)`: the word the ask asks for, which closes it (core.asks `_word_answers`)


def offered() -> list[tuple[str, int, str | None, str | None]]:
    """(module, the reply's line, reply, the ask's head word where written) for each reply each ask in the package
    offers, but an ask whose replies are its own (`own_replies`: its row keeps them, read on its own issue); a reply
    None for an ask whose replies cannot be read and UNREAD does not name."""
    out: list = []
    for mod in (Module(p) for p in sorted(SRC.rglob("*.py"))):
        for call in mod.calls("Ask"):
            fn = mod.enclosing(call, (ast.FunctionDef,))
            own = _kw(call, "own_replies")
            if not call.keywords or (mod.name, fn.name if fn else "") in UNREAD or (mod.name, "*") in UNREAD or \
                    own is not None and not (isinstance(own, ast.Constant) and own.value is False):
                continue
            needs = _kw(call, "needs")
            heads = [_texts(x, mod, fn) for x in (_kw(call, "word"), needs) if x is not None]
            head = next((h[0] for h in heads if h), None)
            found = _resolve(_kw(call, "options"), call, mod)
            if found is None:
                out.append((mod.name, call.lineno, None, head))
                continue
            for r in (r for replies in found for r in replies):
                if isinstance(r, ast.Call) and getattr(r.func, "id", None) == "word" and needs is not None and \
                        [ast.unparse(a) for a in r.args] == [ast.unparse(needs)]:
                    out.append((mod.name, r.lineno, OWN_WORD, head))
                    continue
                texts = _texts(r, mod, mod.enclosing(r, (ast.FunctionDef,)))
                out += [(mod.name, r.lineno, t, head) for t in texts] if texts else [(mod.name, r.lineno, None, head)]
    return out


# Words that are no command, each with what reads it where its ask is posted, for the work the ask is about
READERS = {
    "drop": "core.checks `_heard`: on the ask's own issue for its work (core.asks `works_of`)",
}


def unheard(reply: str, head: str | None) -> str | None:
    """Why `reply` is not heard where its ask is posted, or None when it is."""
    if head in DECIDE or reply == OWN_WORD or reply in READERS:
        return None
    if commands.parse(reply.replace("<n>", "1")) is not None:
        return None
    return f"`{reply}` is no word anything reads where the ask is posted"


def test_stk_4116_every_reply_an_ask_offers_is_heard_where_the_ask_is_posted():
    got = offered()
    unread = [f"{m}:{n}" for m, n, r, _ in got if r is None]
    assert unread == [], f"asks whose replies cannot be read: name each in UNREAD with what reads them: {unread}"
    wrong = [f"{m}:{n}: {why}" for m, n, r, head in got if (why := unheard(r, head))]
    assert wrong == []
    assert len(got) > 30 and {"repin", "ship all", "widen", "release", "go", "hold", "drop"} <= {r for *_, r, _ in got}


def test_the_check_fails_on_an_ask_that_offers_a_word_nothing_reads(tmp_path, monkeypatch):
    planted = tmp_path / "mandately"
    planted.mkdir()
    (planted / "x.py").write_text(
        'EVERY = "deploy now"\n'
        'def ask_it(issue):\n'
        '    return Ask(ref=issue, needs="ship", who=[], what="w", why="y", recommended=EVERY,\n'
        '               options=[(EVERY, "it deploys"), ("hold", "nothing")], if_no_answer="n")\n'
        'def unread(issue, options):\n'
        '    return Ask(ref=issue, needs="ship", who=[], what="w", why="y", recommended="x", options=options,\n'
        '               if_no_answer="n")\n'
        'def caller(issue, rows):\n'
        '    return unread(issue, [(r, "it") for r in rows])\n')
    monkeypatch.setattr(__import__(__name__), "SRC", planted)
    got = offered()
    assert [(m, r) for m, _, r, _ in got] == [("x.py", "deploy now"), ("x.py", "hold"), ("x.py", None)]
    assert [unheard(r, head) for _, _, r, head in got[:2]] == [
        "`deploy now` is no word anything reads where the ask is posted", None]
    assert unheard("deploy now", "decide") is None


@pytest.mark.parametrize("reply", ["repin", "repin STK-12", "ship all", "appetite <n>", "widen", "rollback"])
def test_a_command_offered_on_an_ask_is_heard(reply):
    assert unheard(reply, "ship") is None
