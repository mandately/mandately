"""The board contract (STK-3621): what every board does, what it declares, and the capabilities it offers whole
(adapters/base.py `Board`, `CAPABILITIES`), held by conformance.check_board capability by capability; callers ask
`offers`, and no code in src/ probes a board with getattr or hasattr. The forge contract the same way (STK-3707):
adapters/base.py `Forge`, `FORGE_CAPABILITIES`, conformance.check_forge, and no probe of a forge either."""
from __future__ import annotations

import ast
import re
from datetime import timedelta
from pathlib import Path

import pytest

from conftest import FakeBoard, FakeForge
from mandately.adapters import base, github, multica
from mandately.adapters.base import (CAPABILITIES, FORGE_CAPABILITIES, FORGE_WRITES, WRITES, Board, Forge, WritesOff,
                                     methods, offers)
from mandately.adapters.conformance import CALLS, FORGE_CALLS, check_board, check_forge
from mandately.core import adoption, rerun
from mandately.core.events import Actor, Event
from mandately.core.ledger import SQLiteLedger
from fake_http import SINCE, UNTIL, T0, board as multica_board, forge as github_fake

SRC = Path(__file__).resolve().parents[1] / "src"
ANN = Actor("ann@wexby.example", "Ann", "person")


class Minimal(Board):
    """A board with the core alone and no capability: two events of WX-1, writes off."""
    name, writes = "minimal", False

    def events(self, since, until=None):
        return [e for e in self._all() if since <= e.at and (until is None or e.at < until)]

    def _all(self):
        return [Event("board", "issue.created", T0, "WX-1", ANN, {"title": "Search"}, id="m:1"),
                Event("board", "issue.status", T0 + timedelta(hours=3), "WX-1", ANN, {"from": "todo", "to": "doing"},
                      id="m:2")]

    def history(self, ref):
        return [e for e in self._all() if e.ref == ref]

    def current_run(self, ref, env):
        return None

    def open_steps(self, person, closed=()):
        return []

    def people(self):
        return [ANN]

    def comment(self, ref, text, mention=()):
        raise WritesOff("minimal", "board")

    def link(self, key):
        return key

    def issue(self, ref):
        if ref != "WX-1":
            return None
        return Event("board", "issue.edited", T0 + timedelta(hours=3), "WX-1", ANN,
                     {"metadata": {}, "parent": None, "start_date": None}, id="m:read")

    def children(self, ref):
        return []


def refusing(name: str):
    """A write of a capability's that refuses while writes are off, as the contract asks."""
    def write(self, *args, **kwargs):
        raise WritesOff("minimal", "board")
    return write


def offering(*caps: str, lacking: tuple[str, ...] = (), writing: tuple[str, ...] = ()) -> Board:
    """The minimal board declaring `caps`, with each of their methods but `lacking`; the writes in `writing` write
    while writes are off. Each read answers empty."""
    body: dict = {"capabilities": frozenset(caps)}
    for cap in caps:
        for m in methods(cap):
            if m in lacking:
                continue
            if m in WRITES[cap]:
                body[m] = (lambda self, *a, **k: "written") if m in writing else refusing(m)
            else:
                body[m] = lambda self, *a, empty=({} if m == "project_blocks" else []), **k: empty
    return type("Offering", (Minimal,), body)()


def test_a_minimal_board_with_no_capability_passes_the_core_checks():
    assert check_board(Minimal(), SINCE, UNTIL) == []
    assert not any(offers(Minimal(), c) for c in CAPABILITIES) and not offers(None, "runs")


def test_multica_declares_every_capability_and_passes_each_ones_checks():
    b, _ = multica_board()
    assert b.capabilities == frozenset(CAPABILITIES) and isinstance(b, Board)
    assert all(callable(getattr(b, m)) for c in CAPABILITIES for m in methods(c))
    assert check_board(b, SINCE, UNTIL) == []


@pytest.mark.parametrize("cap", sorted(CAPABILITIES))
def test_a_capability_declared_without_one_of_its_methods_fails_naming_both(cap):
    gone = methods(cap)[-1]
    problems = check_board(offering(cap, lacking=(gone,)), SINCE, UNTIL)
    assert problems == [f"declares the capability {cap!r} but lacks {gone}()"]
    assert check_board(offering(cap), SINCE, UNTIL) == []


@pytest.mark.parametrize("cap,write", sorted((c, w) for c in CAPABILITIES for w in WRITES[c]))
def test_each_write_of_a_declared_capability_refuses_while_writes_are_off(cap, write):
    """A board class whose write would write with writes off still refuses: the contract refuses for every write a
    class that subclasses `Board` defines (adapters/base.py `refuse`, STK-3622), so conformance finds nothing, and the
    write raises WritesOff before its own body runs. A board beside the contract is still named (test_adapters)."""
    board = offering(cap, writing=(write,))
    assert check_board(board, SINCE, UNTIL) == []
    with pytest.raises(WritesOff, match="minimal: writes are off"):
        getattr(board, write)(*CALLS[cap][write])
    board.writes = True
    assert getattr(board, write)(*CALLS[cap][write]) == "written"


def test_each_capabilitys_writes_are_its_own_methods_and_conformance_calls_each_one():
    for cap in CAPABILITIES:
        assert set(WRITES[cap]) <= set(methods(cap)), cap
        assert list(CALLS[cap]) == list(WRITES[cap]), cap
    assert set(WRITES) == set(CAPABILITIES) == set(CALLS)


def test_a_board_written_for_0_1_that_declares_issues_still_passes_and_offers_no_set_project():
    """A connection a team wrote for 0.1.x declares `issues` with the methods it had then. `set_project`, which the
    Planner's draft uses to put a request in its project (STK-5446), is a capability of its own, so that connection
    still passes `check_board` after an upgrade, and Mandately leaves the project unset on it. A method added to
    `issues` would fail every such connection: add a capability instead."""
    assert methods("issues") == ("file_issue", "file_step", "set_metadata", "close_issue", "close_step", "move_issue",
                                 "reopen", "set_description", "resolve_comment", "comment_files", "comment_images",
                                 "reply")
    old = offering("issues")
    assert check_board(old, SINCE, UNTIL) == [] and not offers(old, "set_project")
    assert methods("set_project") == ("set_project",) and check_board(offering("issues", "set_project"), SINCE,
                                                                      UNTIL) == []


def test_the_adoption_preview_keeps_every_write_of_the_contract():
    """The preview's board sends no write (core.adoption `Kept`): its list is the contract's, so a write added to a
    capability is kept too. Before STK-3621 its own list lacked `reopen`, `reply`, `create_agent`, `add_mcp_server` and
    `give_mcp_server`, which a preview would have sent."""
    assert set(adoption.BOARD_WRITES) == {"comment", *(w for ws in WRITES.values() for w in ws)}
    kept = adoption.Kept(FakeBoard(), "board")
    assert kept.reopen("WX-1", "ann") is True and kept.reply("WX-1", "c1", "Noted") == "preview-2"
    assert [w.write for w in kept.kept] == ["reopen", "reply"]


def test_a_board_outside_the_contract_is_named_by_what_it_lacks():
    class Loose:
        name, writes = "loose", False

        def events(self, since, until=None):
            return []
    assert check_board(Loose(), SINCE, UNTIL) == [
        "lacks capabilities, signature, change_link, account, issue_prefix, workspace, server, truncated, history, "
        "current_run, open_steps, people, comment, link, issue, children, statuses, estimate, usage of the Board "
        "contract (adapters/base.py): a board subclasses Board, which gives each declared member its default"]

    class Unwritten(Board):
        name, writes = "unwritten", False
    assert check_board(Unwritten(), SINCE, UNTIL)[0].startswith("lacks events, history, current_run")


def test_an_unknown_capability_or_a_writes_that_is_no_bool_is_named():
    odd = type("Odd", (Minimal,), {"capabilities": frozenset({"teleport"}), "writes": "yes"})()
    assert check_board(odd, SINCE, UNTIL) == [
        "`writes` is true or false, not 'yes'",
        "declares the capability 'teleport', which the Board contract has not: one of issues, projects, runs, inbox, "
        "agents, stream, set_project"]
    with pytest.raises(KeyError, match="teleport"):
        offers(Minimal(), "teleport")


def test_the_watchs_gated_board_passes_the_contract_on_and_declares_what_the_board_declares(tmp_path):
    class Runs(FakeBoard):
        capabilities = frozenset({"runs"})
        woken: list = []

        def wake(self, ref, agent, text):
            self.woken.append(ref)
            return "c1"
    inner = Runs()
    gated = rerun.gated(inner, SQLiteLedger(tmp_path / "l.db"))
    assert isinstance(gated, Board) and gated.capabilities == inner.capabilities and offers(gated, "runs")
    assert gated.wake("WX-1", "a", "go") == "c1" and inner.woken == ["WX-1"]
    gated.signature = "Mandately"
    assert inner.signature == "Mandately" and gated.link("WX-2") == "WX-2"
    assert rerun.gated(None, SQLiteLedger(tmp_path / "m.db")) is None
    with pytest.raises(AttributeError):
        gated.http                                  # noqa: B018 - a member the contract does not name is not passed


PROBE = re.compile(r"(?:get|has)attr\(\s*(?:[A-Za-z_][\w.]*\.)?_?(?:board|forge)\b")    # `board`, `_forge`, `<x>.board`
NAMES = ("board", "_board", "forge", "_forge")


def _connection(node: ast.AST, aliases: set[str]) -> bool:
    """A board or a forge by its spelling: the name `board`, `_board`, `forge`, `_forge` or a local alias of one, or any
    attribute so named (`self.forge`, `ctx.forge`)."""
    return isinstance(node, ast.Name) and (node.id in NAMES or node.id in aliases) or \
        isinstance(node, ast.Attribute) and node.attr in NAMES


def _probes(path: Path, root: Path = SRC) -> list[str]:
    """Each getattr or hasattr whose object is a board or a forge (`_connection`), by AST and by the grep; a local alias
    is a name assigned one in the same function (`b = x.board`, `f = ctx.forge`)."""
    text = path.read_text()
    where = path.relative_to(root).as_posix()
    out = [f"{where}:{n}" for n, line in enumerate(text.splitlines(), 1) if PROBE.search(line)]
    tree = ast.parse(text)
    for scope in [tree, *(n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)))]:
        aliases = {t.id for n in ast.walk(scope) if isinstance(n, ast.Assign) and _connection(n.value, set())
                   for t in n.targets if isinstance(t, ast.Name)}
        for node in ast.walk(scope):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and \
                    node.func.id in ("getattr", "hasattr") and node.args and _connection(node.args[0], aliases):
                out.append(f"{where}:{node.lineno}")
    return sorted(set(out), key=lambda p: int(p.rsplit(":", 1)[1]))


def test_no_code_probes_the_board_or_the_forge_with_getattr_or_hasattr():
    """Callers ask `offers(connection, capability)` and read the declared members (STK-3621, STK-3707): 120 probes on
    the board at 9049de17, and 8 more on the watch's `x.board` in core/reactions.py at 733f0da5; 61 on the forge at
    02be90a1, `getattr(ctx.forge, "propose", None)` in core/tools.py among them."""
    found = [p for f in sorted(SRC.rglob("*.py")) for p in _probes(f)]
    assert found == []


def test_the_probe_check_finds_a_probe(tmp_path):
    fake = tmp_path / "probe.py"
    fake.write_text("def f(board, ctx):\n    return getattr(board, 'wake', None), hasattr( ctx.board, 'x')\n"
                    "def g(self):\n    return getattr(self.board, 'wake', None)\n"
                    "def h(x):\n    return callable(getattr(x.board, 'wake', None))\n"
                    "def i(self):\n    return getattr(self._board, 'move_issue', None)\n"
                    "def j(x):\n    b = x.board\n    return getattr(b, 'cancel_run', None)\n"
                    "def k(dashboard, x):\n    return getattr(dashboard, 'name'), getattr(x.boards, 'n')\n")
    assert _probes(fake, tmp_path) == ["probe.py:2", "probe.py:4", "probe.py:6", "probe.py:8", "probe.py:11"]


def test_the_probe_check_finds_a_probe_on_the_forge(tmp_path):
    fake = tmp_path / "probe.py"
    fake.write_text("def f(forge):\n    return callable(getattr(forge, 'land', None))\n"
                    "def g(self):\n    return hasattr(self.forge, 'merge')\n"
                    "def h(ctx):\n    return getattr(ctx.forge, 'propose', None)\n"
                    "def i(self):\n    return getattr(self._forge, 'tree', None)\n"
                    "def j(x):\n    git = x.forge\n    return getattr(git, 'deploy', None)\n"
                    "def k(forge):\n    return getattr(forge.app, 'permissions', None)\n"
                    "def m(forger, x):\n    return getattr(forger, 'n'), getattr(x.forges, 'n')\n")
    assert _probes(fake, tmp_path) == ["probe.py:2", "probe.py:4", "probe.py:6", "probe.py:8", "probe.py:11",
                                       "probe.py:13"]


class Bare(Board):
    """test_intake.py's board in memory with the core alone: no capability, and none of a capability's methods (the
    shared fake has them all, refusing), as a second board's author may write it."""
    name, writes = "bare", True

    def __init__(self, events) -> None:
        from test_intake import Board as Plain
        self.inner = Plain(events)

    def events(self, since, until=None):
        return self.inner.events(since, until)

    def history(self, ref):
        return self.inner.history(ref)

    def current_run(self, ref, env):
        return None

    def open_steps(self, person, closed=()):
        return []

    def people(self):
        return self.inner.people()

    def comment(self, ref, text, mention=()):
        return self.inner.comment(ref, text, mention)

    def link(self, key):
        return key

    def issue(self, ref):
        return None

    def children(self, ref):
        return []


def test_a_board_with_no_capability_through_the_gate_takes_the_cannot_path_and_fails_no_write(tmp_path):
    """Mandately's `x.board` in a reactions pass is the watch's gated board (core/rerun.py `Gated`), which has every
    capability's methods on its class: so a reaction asks `offers`, never the method (at 733f0da5 a probe found the
    gated `move_issue`, the board raised AttributeError, and the pass kept it as a refused write, tried every pass). A
    board with no capability gets a send-back (a `move` and an agent's wake): nothing is moved, nobody is woken, the
    record says the board cannot, the issue is told so once (STK-3702), and no write is refused."""
    from test_sendback import a_pass, built, changes, pol_with
    pol, led, board = pol_with(tmp_path), SQLiteLedger(), Bare(built())
    gated = rerun.gated(board, led)
    assert not any(offers(gated, c) for c in CAPABILITIES) and not hasattr(board, "move_issue")
    with pytest.raises(AttributeError):
        gated.move_issue("WX-1", "in_progress")
    a_pass(pol, led, board, 3, first=True)
    before = list(board.inner.posted)                           # the release's note
    board.inner.held.append(changes(4))
    res = a_pass(pol, led, board, 5)
    assert (res.unposted, res.unlifted, res.unfiled) == ([], [], []) and res.sent_back == 1
    assert board.inner.posted == [*before, ("WX-1", "Nobody is woken to make the changes asked for at `aaaaaaaaaaaa` "
                                              "(review comment multica:c-41): this board cannot start an agent's "
                                              "run.", [])]
    assert led.get("board:WX-1").state == "in_review"
    assert [t.reason for t in led.transitions("board:WX-1") if t.rule == "review.sent_back"] == [
        "Left where it is; this board cannot start an agent's run, so nobody is woken."]
    assert a_pass(pol, led, board, 6).unposted == [] and len(board.inner.posted) == len(before) + 1


def test_the_comment_block_of_optional_methods_is_gone_from_the_contract():
    text = (SRC / "mandately" / "adapters" / "base.py").read_text()
    assert "read with getattr, so a board without them" not in text
    assert "read with getattr, so a forge without" not in text and "#   propose(repo" not in text
    assert set(base.CORE) | set(base.DECLARED_READS) <= set(vars(Board))
    assert set(base.FORGE_CORE) | set(base.FORGE_DECLARED_READS) <= set(vars(Forge))
    assert multica.MulticaBoard.capabilities == frozenset(CAPABILITIES)


# --- the forge (STK-3707) -------------------------------------------------------------------------------------------
DEV = Actor("dev", "Dev", "person")


class MinimalForge(Forge):
    """A forge with the core alone and no capability: wx/api#1 opened and closed in the window, writes off."""
    name, writes, repos = "minimal-git", False, ["wx/api"]

    def events(self, since, until=None):
        return [e for e in self._all() if since <= e.at and (until is None or e.at < until)]

    def _all(self):
        return [Event("git", "pr.opened", T0, "wx/api#1", DEV, {"repo": "wx/api", "number": 1, "paths": ["a.py"],
                                                                 "author": "dev", "author_type": "person"}, id="g:1"),
                Event("git", "pr.closed", T0 + timedelta(hours=3), "wx/api#1", DEV, {"repo": "wx/api", "number": 1},
                      id="g:2")]

    def open_changes(self):
        return []

    def check(self, repo, sha, verdict, summary):
        raise WritesOff("minimal-git", "git")

    def comment(self, ref, text, mention=()):
        raise WritesOff("minimal-git", "git")


def forge_offering(*caps: str, lacking: tuple[str, ...] = (), writing: tuple[str, ...] = ()) -> Forge:
    """The minimal forge declaring `caps`, with each of their methods but `lacking`; the writes in `writing` write
    while writes are off. Each read answers None."""
    body: dict = {"capabilities": frozenset(caps)}
    for cap in caps:
        for m in methods(cap):
            if m in lacking:
                continue
            if m in FORGE_WRITES.get(cap, ()):
                body[m] = (lambda self, *a, **k: "written") if m in writing else refusing(m)
            else:
                body[m] = lambda self, *a, **k: None
    return type("ForgeOffering", (MinimalForge,), body)()


def test_a_minimal_forge_with_no_capability_passes_the_core_checks():
    assert check_forge(MinimalForge(), SINCE, UNTIL) == []
    assert not any(offers(MinimalForge(), c) for c in FORGE_CAPABILITIES) and not offers(None, "land")
    assert MinimalForge().link("wx/api#1") == "wx/api#1" and MinimalForge().files_url("wx/api#1") is None
    assert (MinimalForge().estimate(SINCE, UNTIL), MinimalForge().usage(), MinimalForge().app) == (None, None, None)


def test_github_declares_every_capability_but_a_rollback_and_passes_each_ones_checks():
    f, _ = github_fake(issue_prefix="WX")
    assert f.capabilities == frozenset(FORGE_CAPABILITIES) - {"rollback"} and isinstance(f, Forge)
    assert all(callable(getattr(f, m)) for c in f.capabilities for m in methods(c))
    assert check_forge(f, SINCE, UNTIL) == []


@pytest.mark.parametrize("cap", sorted(FORGE_CAPABILITIES))
def test_a_forge_capability_declared_without_one_of_its_methods_fails_naming_both(cap):
    gone = methods(cap)[-1]
    problems = check_forge(forge_offering(cap, lacking=(gone,)), SINCE, UNTIL)
    assert problems == [f"declares the capability {cap!r} but lacks {gone}()"]
    assert check_forge(forge_offering(cap), SINCE, UNTIL) == []


@pytest.mark.parametrize("cap,write", sorted((c, w) for c, ws in FORGE_WRITES.items() for w in ws))
def test_each_write_of_a_declared_forge_capability_must_refuse_while_writes_are_off(cap, write):
    """A forge refuses each write itself (adapters/base.py `refuse` at the top of the write): conformance calls each
    write of each capability the forge declares, with writes off, and names one that wrote."""
    problems = check_forge(forge_offering(cap, writing=(write,)), SINCE, UNTIL)
    assert problems == [f"{write}() wrote while writes are off; it must raise WritesOff until `writes: true`"]


def test_each_forge_capabilitys_writes_are_its_own_methods_and_conformance_calls_each_one():
    for cap, ws in FORGE_WRITES.items():
        assert set(ws) <= set(methods(cap)), cap
        assert list(FORGE_CALLS[cap]) == list(ws), cap
    assert set(FORGE_CALLS) == set(FORGE_WRITES) <= set(FORGE_CAPABILITIES)
    assert base.GIT_WRITES == ("check", "comment", *(w for ws in FORGE_WRITES.values() for w in ws))


def test_a_board_capability_and_a_forge_capability_never_share_a_name_and_each_forge_one_is_named_by_its_method():
    """`offers` reads both tables by the name alone, so a board's name asked of a forge is never true, and a name no
    table has is a KeyError."""
    assert not set(CAPABILITIES) & set(FORGE_CAPABILITIES)
    assert all(methods(c)[0] == c for c in FORGE_CAPABILITIES)
    assert not offers(github.GitHubForge(repos=["wx/api"], token="ghp_x"), "runs")
    with pytest.raises(KeyError, match="teleport"):
        offers(MinimalForge(), "teleport")


def test_a_forge_outside_the_contract_is_named_by_what_it_lacks():
    class Loose:
        name, writes = "loose", False

        def events(self, since, until=None):
            return []
    assert check_forge(Loose(), SINCE, UNTIL) == [
        "lacks capabilities, repos, merges, check_context, check_kind, app, run_issue, open_changes, check, comment, "
        "link, files_url, estimate, usage, unread_from of the Forge contract (adapters/base.py): a forge subclasses "
        "Forge, which gives each declared member its default"]

    class Unwritten(Forge):
        name, writes = "unwritten", False
    assert check_forge(Unwritten(), SINCE, UNTIL)[0].startswith("lacks events, open_changes, check, comment of")


def test_an_unknown_forge_capability_or_repos_that_is_no_list_is_named():
    odd = type("Odd", (MinimalForge,), {"capabilities": frozenset({"runs"}), "repos": "wx/api"})()
    assert check_forge(odd, SINCE, UNTIL) == [
        f"declares the capability 'runs', which the Forge contract has not: one of {', '.join(FORGE_CAPABILITIES)}"]
    odd = type("Odd", (MinimalForge,), {"repos": "wx/api"})()
    assert check_forge(odd, SINCE, UNTIL) == ['`repos` is a list of the repositories the connection names ("owner/name")']


def test_the_shared_fake_forge_declares_every_capability_and_conforms():
    class Held(FakeForge):
        events = MinimalForge.events
        _all = MinimalForge._all
    assert Held.capabilities == frozenset(FORGE_CAPABILITIES) and check_forge(Held(), SINCE, UNTIL) == []


def test_the_adoption_preview_keeps_every_write_of_the_forge_contract_and_passes_the_rest_by_name():
    """The preview's forge sends no write (core.adoption `Kept`, which has no `__getattr__` since STK-3707): its list is
    the contract's, so `rerun` and `rollback`, which its own list lacked, are kept too; a read and a declared member are
    the forge's own, set on the preview only, and a member the contract does not name is not passed on."""
    assert "__getattr__" not in vars(adoption.Kept) and adoption.GIT_WRITES == base.GIT_WRITES
    real = type("Rolls", (FakeForge,), {"repos": ["wx/api"], "merges": "squash",
                                         "files_url": lambda self, ref: f"https://git.example/{ref}/files"})()
    kept = adoption.Kept(real, "git")
    assert isinstance(kept, adoption.KeptForge) and kept.writes is True and real.writes is False
    assert kept.rollback("wx/api", "a" * 40) is None and kept.rerun("wx/api", 7, ["e2e"]) is None
    assert kept.deploy("wx/api", "b" * 40)["sha"] == "b" * 40
    assert [(w.connection, w.write, w.ref) for w in kept.kept] == [
        ("git", "rollback", "wx/api"), ("git", "rerun", "wx/api"), ("git", "deploy", "wx/api")]
    assert (kept.repos, kept.merges, kept.capabilities) == (["wx/api"], "squash", real.capabilities)
    assert kept.files_url("wx/api#1") == "https://git.example/wx/api#1/files" and kept.unmet("wx/api", "c") == []
    kept.check_kind = "run"
    assert (kept.check_kind, real.check_kind) == ("run", "status")
    with pytest.raises(AttributeError):
        kept.http                                   # noqa: B018 - a member the contract does not name is not passed
    board = adoption.Kept(FakeBoard(), "board")
    assert isinstance(board, adoption.KeptBoard) and not hasattr(board, "land")
