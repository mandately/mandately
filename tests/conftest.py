"""Shared by the web surfaces' tests (test_site.py, test_docs.py): a browser, and a static server that answers a clean
address (/install) with its .html file, as Cloudflare Pages does. Shared by the ledger's tests (test_ledger_contract.py,
integration/): a fresh Postgres schema per ledger, when MANDATELY_TEST_POSTGRES_DSN names a database. Shared by the
tests that read a private path (the operating team's own rules, the recorded week, the claims list): `private`, a skip
where the path is absent. Shared by every test that needs a board: `FakeBoard`, the one fake of the board contract."""
from __future__ import annotations

import re

import copy
import dataclasses
import fnmatch
import functools
import gc
import http.server
import io
import json
import os
import socketserver
import tarfile
import threading
import types
import uuid
import warnings
from pathlib import Path

import pytest

from mandately.adapters.base import CAPABILITIES, FORGE_CAPABILITIES, FORGE_WRITES, WRITES, Board, Forge, methods

ROOT = Path(__file__).resolve().parents[1]

# integration/ needs STK-2694's rehearsal stack and never runs in CI: its Postgres legs a database, its Hatchet leg a
# Hatchet server. Without its variable a leg is not collected at all; with it, every test there runs and none skips.
collect_ignore_glob = ([] if os.environ.get("MANDATELY_TEST_POSTGRES_DSN") else ["integration/test_postgres_*"]) + \
    ([] if os.environ.get("MANDATELY_TEST_HATCHET") else ["integration/test_hatchet_*"])


# CI's lanes (scripts/check.sh, STK-2965): `-m pages` the browser cases, `-m "not pages"` the rest, `--shard K/N` one
# of N parts of what is selected. A part's unit is a test file; the browser cases are split by test instead, since
# nearly all of them sit in two files. Every lane together is the whole suite, once.
# The parts are balanced by time (STK-5449): with a record of each unit's seconds (`--durations-from`, a JSON object of
# unit to seconds, which CI's run keeps in its cache and hands every part as one file), each unit goes, longest first,
# to the part with the least time so far; a unit the record lacks counts the median of its kind. Every part reads the
# same record and the same units, so each unit lands in exactly one part. Without a record every unit counts the same,
# and the parts are every N-th unit in sorted order, as before.
def pytest_configure(config):
    global _WORKER
    _WORKER = hasattr(config, "workerinput")      # an xdist worker: its reports reach its controller, which gathers them
    if config.getoption("--private-from"):
        _watch_private(Path(config.getoption("--private-from")))
    config.addinivalue_line("markers", "old_ids: records transitions as a ledger before schema 4 holds them, values only "
                                       "in the event id (`data_as_fill_reads`)")


def pytest_addoption(parser):
    parser.addoption("--shard", default="1/1", help="K/N: run part K of N (CI's lanes, scripts/check.sh)")
    parser.addoption("--durations-from", default="", help="a record of each unit's seconds, to balance the parts by")
    parser.addoption("--durations-to", default="", help="write each unit's seconds in this run to this file")
    parser.addoption("--private-from", default="", metavar="FILE",
                     help="this is a published tree, and FILE the .publish-exclude of the checkout it came from: note "
                          "each case that reads a path FILE keeps out (scripts/check.sh tests, CHECK_PUBLISHED)")
    parser.addoption("--again-to", default="", help="write the ids of the cases the checkout runs again to this file: "
                                                    "each that skipped, and each that read a private path")
    parser.addoption("--collected-to", default="", help="write the ids of every case collected, before --shard, here")
    parser.addoption("--after-published", default="", metavar="DIR",
                     help="the published tree ran, and DIR holds its `again` and `collected`: run those cases again, "
                          "and the cases it did not collect (their part of --shard), nothing else (scripts/check.sh)")


def unit(item) -> str:
    """What a part holds: a browser case by itself, any other case with its whole test file."""
    return item.nodeid if item.get_closest_marker("pages") else item.nodeid.split("::")[0]


def parts(units, n: int, record: dict | None = None) -> list[list[str]]:
    """`units` in `n` parts: longest first, each to the part with the least time so far (the lowest part on a tie). A
    unit the record lacks counts the median of the record's units of its kind (a browser case's id holds `::`), or 1;
    without a record every unit counts 1, so the parts are every n-th unit in sorted order."""
    import statistics
    record = record or {}
    median = {kind: statistics.median(v) if v else 1.0
              for kind in (True, False) for v in [[s for u, s in record.items() if ("::" in u) == kind]]}
    cost = {u: float(record.get(u, median["::" in u] if record else 1.0)) for u in set(units)}
    load, out = [0.0] * n, [[] for _ in range(n)]
    for u in sorted(cost, key=lambda u: (-cost[u], u)):
        i = min(range(n), key=lambda j: (load[j], j))
        load[i] += cost[u]
        out[i].append(u)
    return out


def _record(path: str) -> dict:
    """The record of each unit's seconds at `path`; none where the path is empty or the file is absent."""
    if not path or not Path(path).is_file():
        return {}
    return {str(u): float(s) for u, s in json.loads(Path(path).read_text()).items()}


@pytest.hookimpl(wrapper=True)
def pytest_collection_modifyitems(config, items):
    """A browser case is a test that uses the `browser` fixture, directly or through another fixture: marked `pages`
    before `-m` selects; the shard is taken after, from what `-m` and `-k` left."""
    for item in items:
        if "browser" in getattr(item, "fixturenames", ()):
            item.add_marker(pytest.mark.pages)
    if config.getoption("--collected-to") and _first_worker(config):     # all of it, and every worker collects the same
        Path(config.getoption("--collected-to")).write_text("".join(f"{i.nodeid}\n" for i in items))
    yield
    k, _, n = config.getoption("--shard").partition("/")
    if not (k.isdigit() and n.isdigit() and 1 <= int(k) <= int(n)):
        raise pytest.UsageError(f"--shard {config.getoption('--shard')}: give K/N, K from 1 to N")
    k, n = int(k), int(n)
    keep = [True] * len(items)
    after = config.getoption("--after-published")
    if after:      # what the published tree's part ran again, whole, and what that tree did not collect, sharded below
        again, there = (set(Path(after, f).read_text().split("\n")) if Path(after, f).is_file() else set()
                        for f in ("again", "collected"))
        ignored = [f"tests/{g}" for g in collect_ignore_glob]     # a file check.sh names that is ignored without it
        keep = [i.nodeid in again or i.nodeid not in there and not any(
            fnmatch.fnmatch(i.nodeid.split("::")[0], g) for g in ignored) for i in items]
        rest = [i for i, kept in zip(items, keep) if kept and i.nodeid not in again]
    else:
        again, rest = set(), items
    if n > 1:
        mine = set(parts({unit(i) for i in rest}, n, _record(config.getoption("--durations-from")))[k - 1])
        keep = [kept and (i.nodeid in again or unit(i) in mine) for i, kept in zip(items, keep)]
    config.hook.pytest_deselected(items=[i for i, kept in zip(items, keep) if not kept])
    items[:] = [i for i, kept in zip(items, keep) if kept]


def _first_worker(config) -> bool:
    return getattr(config, "workerinput", {}).get("workerid", "gw0") == "gw0"


# Each unit's seconds in this run (setup, call and teardown, summed over its cases) and the ids of the cases the
# checkout runs again (`_AGAIN`: each that skipped, and each that read a private path, below), gathered where the
# reports arrive: the controller under xdist, the one process without it.
_SECONDS: dict[str, float] = {}
_AGAIN: dict[str, None] = {}
_WORKER = False


def pytest_runtest_logreport(report):
    if _WORKER:
        return                                                # a worker's own: its controller gathers it
    pages = "pages" in report.keywords
    u = report.nodeid if pages else report.nodeid.split("::")[0]
    _SECONDS[u] = _SECONDS.get(u, 0.0) + report.duration
    read = any(k == READ_PRIVATE for k, _ in report.user_properties)
    if report.skipped and not hasattr(report, "wasxfail") or read:
        _AGAIN[report.nodeid] = None


def _write_run(config) -> None:
    if _WORKER:
        return
    if config.getoption("--durations-to"):
        Path(config.getoption("--durations-to")).write_text(
            json.dumps({u: round(s, 2) for u, s in sorted(_SECONDS.items())}, indent=0) + "\n")
    if config.getoption("--again-to"):
        Path(config.getoption("--again-to")).write_text("".join(f"{i}\n" for i in _AGAIN))


# The published tree's run (scripts/check.sh tests with CHECK_PUBLISHED, STK-5449) runs each case once, and the
# checkout's run after it only what that run could not settle: a case that skipped there, a case it did not collect (a
# test file the tree lacks or skips whole at collection, a parameter only the checkout has), and a case that read a path
# .publish-exclude keeps out, or .git, and went on without it. Such a case passes there checking less (the own rules'
# rows and schedule did, `if OWN_RULES.is_dir()`), so whatever way it reads, it runs again in the checkout: with
# `--private-from`, a stat of such a path that finds nothing (`exists`, `is_file`, `os.path.*`), an open of one, a
# listing of a folder that holds one (a glob, `iterdir`) and a process started in the tree (git, a script) each mark the
# case running, every case that uses a module's or a session's fixture whose setup read it, or, at import, its whole
# test file. The one read it cannot see is a value cached by one case and read by another: keep a private read out of a
# cache, or behind `private()`.
READ_PRIVATE = "reads_private"
_READ: set[str] = set()             # in this process: the cases, `fixture:<name>`s and test files that read one
_NOW: list[str] = [""]              # the case running, or the test file importing


def _watch_private(listed: Path) -> None:
    import sys
    specs = [s.rstrip("/") for s in (line.strip() for line in listed.read_text().splitlines())
             if s and not s.startswith("#")] + [".git"]
    root = str(ROOT)

    def rel(path) -> str | None:
        """`path` from the tree's root, or None where it is outside it (or no path)."""
        if isinstance(path, int):
            return None
        path = os.path.abspath(os.fsdecode(os.fspath(path)))
        return os.path.relpath(path, root) if path == root or path.startswith(root + os.sep) else None

    def holds(r: str) -> bool:
        return any(fnmatch.fnmatchcase(r, s) or fnmatch.fnmatchcase(r, s + "/*") for s in specs)

    # a folder of the package is listed on every load of a pack, and a file the package keeps private (a pack's
    # standards.yml) is read by its name (core/standards.py), which the stat sees: a listing counts outside src/ only
    folders = [s.split("/") for s in specs if not s.startswith("src/")]

    def above(r: str) -> bool:
        parts = [] if r == "." else r.split("/")
        return any(len(parts) < len(sp) and all(map(fnmatch.fnmatchcase, parts, sp)) for sp in folders)

    def seen() -> None:
        if _NOW[0]:
            _READ.add(_NOW[0])
            frame = sys._getframe(1)        # the shared fixtures being set up, once for every case that uses them
            while frame:                    # (their hook, pytest_fixture_setup, passes this conftest by)
                fixture = frame.f_locals.get("fixturedef") if frame.f_code.co_filename.endswith(
                    f"_pytest{os.sep}fixtures.py") else None
                if fixture is not None and fixture.scope != "function":
                    _READ.add(f"fixture:{fixture.argname}")
                frame = frame.f_back

    def same(real, call):
        for kind in (os.supports_dir_fd, os.supports_fd, os.supports_follow_symlinks):
            if real in kind:
                kind.add(call)          # shutil and pathlib ask these sets what a call takes
        return call

    def missed(real):
        def stat(path, *args, **kwargs):
            try:
                return real(path, *args, **kwargs)
            except OSError:
                if _NOW[0] and (r := rel(path)) is not None and holds(r):
                    seen()
                raise
        return same(real, stat)
    os.stat, os.lstat = missed(os.stat), missed(os.lstat)

    def check(event: str, args: tuple) -> None:
        if not _NOW[0]:
            return
        try:
            if event == "open":
                r = rel(args[0])
                hit = r is not None and holds(r)
            elif event == "subprocess.Popen":     # started in the tree, given a path of it, or git asking its repo
                words = [args[1]] if isinstance(args[1], (str, bytes, os.PathLike)) else list(args[1] or ())
                words = [os.fsdecode(os.fspath(w)) for w in words if isinstance(w, (str, bytes, os.PathLike))]
                cwd = args[2] if args[2] is not None else os.getcwd()
                git, base, verb = bool(words) and os.path.basename(words[0]) == "git", cwd, ""
                rest = iter(words[1:] if git else ())
                for w in rest:                  # git's own options, `-C` its folder, before the command
                    if w in ("-C", "-c"):
                        value = next(rest, "")
                        base = os.path.join(base, value) if w == "-C" else base
                    elif not w.startswith("-"):
                        verb = w
                        break
                hit = args[2] is not None and rel(cwd) is not None or any(
                    rel(os.path.join(base, w)) is not None for w in words[1:]
                    if os.sep in w and ":" not in w and not w.startswith("-")) or (   # a path, not a URL or an option
                    git and rel(base) is not None and verb not in ("init", "clone"))  # those make a repo of their own
            else:                       # not the import system's: importlib.metadata lists each folder on sys.path
                r = rel(args[0] if args[0] is not None else ".")
                hit = r is not None and above(r) and not _importing(sys._getframe(2))
        except Exception:                   # a watch that raises would fail the read it watches
            return
        if hit:
            seen()

    # each read wrapped where it is looked up, not an audit hook: Python audits every `id()`, millions a run
    def wrapped(event: str, real, args_of):
        def call(*args, **kwargs):
            if _NOW[0]:
                try:
                    read = args_of(*args, **kwargs)
                except TypeError:           # a call the real one refuses, as it will
                    read = None
                if read is not None:
                    check(event, read)
            return real(*args, **kwargs)
        return same(real, call)
    import builtins
    import io
    import subprocess
    builtins.open = io.open = wrapped("open", io.open, lambda file, *a, **k: (file,))
    os.listdir = wrapped("os.listdir", os.listdir, lambda path=None: (path,))
    os.scandir = wrapped("os.scandir", os.scandir, lambda path=None: (path,))
    popen = subprocess.Popen.__init__
    subprocess.Popen.__init__ = wrapped("subprocess.Popen", popen, lambda self, args, *a, cwd=None, **k: (
        k.get("executable"), args, a[8] if len(a) > 8 else cwd))


def _importing(frame) -> bool:
    """Whether the code that asked for a listing, past pathlib, os and glob, is the import system's: at a test file's
    import every frame above it is, so only the one that asked counts."""
    while frame and frame.f_code.co_filename.endswith((f"{os.sep}pathlib.py", f"{os.sep}os.py", f"{os.sep}glob.py")):
        frame = frame.f_back
    name = frame.f_code.co_filename if frame else ""
    return f"importlib{os.sep}metadata" in name or name.endswith(f"{os.sep}pkgutil.py")


@pytest.hookimpl(wrapper=True)
def pytest_make_collect_report(collector):
    if not isinstance(collector, pytest.Module):
        return (yield)
    _NOW[0] = collector.nodeid
    try:
        return (yield)
    finally:
        _NOW[0] = ""


@pytest.hookimpl(wrapper=True)
def pytest_runtest_makereport(item, call):
    report = yield
    if _READ and (item.nodeid in _READ or item.nodeid.split("::")[0] in _READ
                  or any(f"fixture:{f}" in _READ for f in getattr(item, "fixturenames", ()))):
        report.user_properties.append((READ_PRIVATE, True))
    return report


def private(path: Path) -> Path:
    """The path, or a skip when it is absent: a path .publish-exclude keeps out of the public repo (the operating team's
    own rules, the recorded week of its board, the claims list, .publish-exclude itself) is tested here and skipped
    there (STK-2954; the tests lane runs the published tree's tests, scripts/check.sh)."""
    if not path.exists():
        pytest.skip(f"{path.relative_to(ROOT).as_posix()} is not in this copy: it stays private")
    return path


# The operating team's own rules, as the copy that runs (its `.mandately/` at a pinned commit, tests/own/rules/README.md):
# a test fixture under tests/own/, which .publish-exclude keeps private, and never a pack of the product (STK-3325).
OWN_RULES = ROOT / "tests" / "own" / "rules"
# Its name in a test: a pack name no tree ships, so no published file names the team (scripts/names_check.py, STK-3042).
OWN = "own"


def private_pack() -> Path:
    """The operating team's own rules (`OWN_RULES`), or a skip where they are absent: the public tree has none."""
    return private(OWN_RULES)


def pack_folder(name: str) -> Path:
    """A pack's folder by name: a shipped pack's, or the operating team's own rules for `OWN` (a skip where absent)."""
    return private_pack() if name == OWN else ROOT / "src" / "mandately" / "packs" / name


def own_roles():
    """The operating team's own register, as core.roles `pack` reads a shipped pack's (a skip where absent)."""
    from mandately.core import roles
    return roles.register({}, roles.files(private_pack() / roles.DIR, roles.DIR))


def own_people(folder: Path, owner: list[str], roles: dict[str, list[str]], agents: list[str] = (),
               aliases: dict[str, str] | None = None) -> None:
    """The people.yml of a copy of the operating team's own rules at `folder`, with made-up people in place of the team's:
    its other keys (whose review passes a change, whose check releases by delegation) stay as the team wrote them."""
    import yaml
    doc = yaml.safe_load((folder / "people.yml").read_text())
    for key in ("ask_to", "waiting", "boxes"):          # each names the team's own people
        doc.pop(key, None)
    doc.update(owner=list(owner), roles=dict(roles), agents=list(agents), aliases=dict(aliases or {}))
    (folder / "people.yml").write_text(yaml.safe_dump(doc, sort_keys=False))


def private_names(text: str) -> list[str]:
    """The lines of the private names list (.publish-names, scripts/names_check.py) that `text` matches, as written;
    none where the list is absent."""
    import re
    listed = ROOT / ".publish-names"
    found = []
    for line in (listed.read_text().splitlines() if listed.exists() else ()):
        m = re.match(r"^(.*?)(?:\s+allow:.*)?$", line.split("#", 1)[0].strip())
        if m and m.group(1) and re.search(m.group(1), text, re.I):
            found.append(m.group(1))
    return found


def no_default(pol):
    """`pol` with no `default` playbook (playbooks.yml, STK-3179): an item with none stays without one."""
    pol.playbooks = dataclasses.replace(pol.playbooks, default=None)
    return pol


def every_filing(pol):
    """`pol` whose `filing` rows check every open issue: its rows without the `before_rule` row (selection.yml,
    STK-3605), as a team that takes it out, so a filing a test's first pass reads is checked."""
    rows, needs = pol.filing
    pol.filing = (tuple(r for r in rows if "before_rule" not in (r.get("when") or [])), needs)
    return pol


def no_filing(pol):
    """`pol` with no `filing` rows (selection.yml, STK-3605): for a test about something else whose issues are filed, or
    edited, after the watch's first pass without a project, a playbook or an outcome item, which the default pack's rows
    would name and hold (tests/test_filing.py is about them)."""
    pol.filing = ((), {})
    return pol


@functools.lru_cache(maxsize=None)
def _named(file: str, path: tuple[str, ...]) -> bool:
    from mandately.core import schema
    return schema.at_path(file, list(path)) is not None


@pytest.fixture(autouse=True)
def reads_have_a_schema(monkeypatch):
    """Every key a test's rules read from a rules file has a path in that file's schema (core.schema `READS`, STK-3325):
    a field the engine reads with no schema fails the test that reads it, as tests/test_schema_coverage.py says."""
    from mandately.core import schema
    noted: set = set()
    monkeypatch.setattr(schema, "READS", noted)
    if os.environ.get("MAND_READS_OUT"):            # gathering admin/reads.json: no draft is refused by the old one
        from mandately.cli import admin
        monkeypatch.setattr(admin, "loader_reads", lambda *a, **k: True)
    yield
    # what was read, as one copy: a stack page's request thread an earlier test left running may still load rules and
    # add to the set while this reads it ("Set changed size during iteration", #491's pages 2/3 in tests/test_site.py)
    noted = noted.copy()
    copied = sorted(f"{f}: {'.'.join(p[:-1]) or 'the file'}, {p[-1][1:-1]}" for f, p in noted
                    if p and p[-1].startswith(schema.COPY))
    assert not copied, f"a rules mapping copied, so its reads go unchecked (read it in place): {'; '.join(copied)}"
    missing = sorted(f"{f}: {'.'.join(p)}" for f, p in noted if not _named(f, p))
    assert not missing, f"read with no path in its file's schema (admin/schemas/): {', '.join(missing)}"
    from mandately.cli import admin             # each read, by its place in the schema, is in admin/reads.json (5.3)
    keys = {(f, _canonical(f, p)) for f, p in noted}
    if os.environ.get("MAND_READS_OUT"):
        GATHERED.update(keys)
        return
    unlisted = sorted(f"{f} {json.dumps(list(k))}" for f, k in keys if k not in admin.loader_keys().get(f, ()))
    assert not unlisted, (f"read and not in src/mandately/admin/reads.json: {', '.join(unlisted)}. Add each under its "
                          f"file, or rebuild the file: {admin.READS_REBUILD}")


# Every test's reads while MAND_READS_OUT names a folder: each worker writes them there (scripts/schema_reads.py).
GATHERED: set = set()


@functools.lru_cache(maxsize=None)
def _canonical(file: str, path: tuple[str, ...]) -> tuple[str, ...]:
    from mandately.cli import admin
    return admin.canonical(file, path)


def pytest_sessionfinish(session):
    _write_run(session.config)
    out = os.environ.get("MAND_READS_OUT")
    if out and GATHERED:
        Path(out).mkdir(parents=True, exist_ok=True)
        name = f"{os.environ.get('PYTEST_XDIST_WORKER', 'main')}-{os.getpid()}.json"
        (Path(out) / name).write_text(json.dumps(sorted([f, list(k)] for f, k in GATHERED)))


@pytest.fixture(autouse=True)
def pass_reads_the_store(monkeypatch):
    """Every pass of the watch in a test ends by comparing its one read of the ledger (core.reads `Shared`) with the
    store, row by row: a step that changes a row it read without putting it back, or reads past a write, fails there
    (STK-3484)."""
    monkeypatch.setenv("MANDATELY_CHECK_SHARED", "1")


def aged(led, path):
    """The SQLite ledger `led`, written to `path` as a ledger before schema 4 holds it (no `data`, schema 3: each value
    only in its event id), and opened again, which migrates it: what the step to 4 makes of an old ledger (STK-3335).
    Its hashes stay as recorded, so where a transition was recorded with data its chain does not verify: it is read
    for its values (a test of the chain records as the pre-release did, `old_ids`)."""
    import sqlite3
    from mandately.core.ledger import SQLiteLedger
    dst = sqlite3.connect(str(path))
    led.db.backup(dst)
    for (name,) in dst.execute("SELECT name FROM sqlite_master WHERE type = 'trigger'").fetchall():
        dst.execute(f"DROP TRIGGER {name}")         # the page's read triggers name `data` (core.reads): made again
    dst.execute("ALTER TABLE transitions DROP COLUMN data")
    dst.execute("UPDATE meta SET value = '3' WHERE key = 'schema'")
    dst.commit()
    dst.close()
    return SQLiteLedger(path)


def blanked(led, path, rule: str | None = None):
    """A copy of the SQLite ledger `led` at `path`, every event id (or those of the transitions of `rule`) replaced by
    one that carries no value, `x:<seq>`: a reader that reads the same from it reads its values from `data`, never
    from an id (STK-3335)."""
    import sqlite3
    from mandately.core.ledger import SQLiteLedger
    dst = sqlite3.connect(str(path))
    led.db.backup(dst)
    dst.execute("UPDATE transitions SET event = 'x:' || seq" + (" WHERE rule = ?" if rule else ""),
                (rule,) if rule else ())
    dst.commit()
    dst.close()
    return SQLiteLedger(path)


@pytest.fixture(autouse=True)
def data_as_fill_reads(request, monkeypatch):
    """STK-3335: every transition a builder records carries in `data` each value the step to schema 4 would fill from
    its event id (core.migrations `fill`), so a ledger migrated and a ledger recorded at schema 4 read alike. A test
    that records a transition as a ledger before schema 4 holds it, values only in its id, is marked `old_ids`."""
    if request.node.get_closest_marker("old_ids"):
        return
    from mandately.core import ledger, migrations
    from mandately.evidence import chain

    def check(t) -> None:
        want = {k: v for k, v in migrations.fill(t).items() if k != chain.FILLED}
        missing = {k: v for k, v in want.items() if (t.data or {}).get(k) != v}
        assert not missing, f"{t.rule} {t.event!r}: its data {t.data} lacks what its id says: {missing}"

    stores = [ledger.SQLiteLedger]
    try:
        from mandately.adapters import postgres
        stores.append(postgres.PostgresLedger)
    except ImportError:
        pass
    def checked(original):
        @functools.wraps(original)
        def record(self, t):
            check(t)
            return original(self, t)
        return record

    def asked(original):            # an ask's row keeps what its raising event's id says (core.migrations `fill_row`)
        @functools.wraps(original)
        def put(self, row):
            if row.kind == "ask":
                mark = getattr(self, "PLACEHOLDER", "?")

                def made(event_id):
                    r = self.db.execute(f"SELECT data FROM transitions WHERE event = {mark} ORDER BY seq LIMIT 1",
                                        (event_id,)).fetchone()
                    return None if r is None else json.loads(r[0] or "{}")
                want = migrations.fill_row(row.data, made)
                missing = {k: v for k, v in want.items() if row.data.get(k) != v}
                assert not missing, f"ask {row.id}: its data lacks what its event id says: {missing}"
            return original(self, row)
        return put

    for store in stores:
        monkeypatch.setattr(store, "record", checked(store.record))
        monkeypatch.setattr(store, "put", asked(store.put))


@pytest.fixture(autouse=True)
def no_tokens_file(tmp_path_factory, monkeypatch):
    """Every `mand` reads ~/.config/mandately/env (cli/local.py `load_env_file`): a test reads none, so a developer's
    own tokens never reach one."""
    from mandately.cli import local
    monkeypatch.setenv("MANDATELY_ENV_FILE", str(tmp_path_factory.mktemp("no-env") / "env"))
    monkeypatch.setattr(local, "FROM_FILE", set())


@pytest.fixture(autouse=True)
def no_managed_settings(monkeypatch):
    """The wake hook is read from the machine's managed settings where they allow managed hooks only (cli/wake.py
    `MANAGED`): the agents' containers have such a file, CI none, so a test reads none unless it sets one."""
    from mandately.cli import wake
    monkeypatch.setattr(wake, "MANAGED", ())


@pytest.fixture(autouse=True)
def no_ready_ending(monkeypatch):
    """Every setup command ends with `mand ready`'s first missing piece (cli/ready.py `ending`), which reads the board,
    the daemon and Docker: a test of another thing reads none. A test that means the ending sets `ready.ending` itself."""
    from mandately.cli import ready
    monkeypatch.setattr(ready, "ending", lambda root, state, out: None)


@pytest.fixture(autouse=True)
def board_count_settles(monkeypatch):
    """The menu's count of agents reads the board for COUNT_WAIT seconds at most and keeps that read BOARD_FOR seconds
    by the sign-in (cli/agents.py `_board_agents`): a cap for a real board. A test's fake board can answer later than
    that on a loaded runner (CI's 7 for 8 agents, run 46015459949), and every test signs in with the same tokens, so a
    test's stack waits for its board as a page does, and starts with no read kept from another test. A test of the cap
    sets COUNT_WAIT itself."""
    from mandately.cli import agents
    monkeypatch.setattr(agents, "COUNT_WAIT", 15.0)
    monkeypatch.setattr(agents, "_BOARD", {})


@pytest.fixture(autouse=True)
def no_github_login(monkeypatch):
    """`mand init` suggests the owner from `gh api user` (cli/init.py `gh_user`): a test asks no GitHub."""
    from mandately.cli import init
    monkeypatch.setattr(init, "gh_user", lambda: "")


@pytest.fixture(autouse=True)
def no_multica_login(tmp_path_factory, monkeypatch):
    """The Multica adapter takes MULTICA_TOKEN, else the multica CLI's login in ~/.multica: a test sees neither, so one
    that reaches a real board connection fails here as in CI, which has no login (STK-2984). A test that means a login
    sets the variable or passes `home`."""
    from mandately.adapters import multica
    for k in ("MULTICA_TOKEN", "MULTICA_SERVER_URL"):
        monkeypatch.delenv(k, raising=False)
    nobody, login = tmp_path_factory.mktemp("no-login"), multica.cli_login
    monkeypatch.setattr(multica, "cli_login", lambda profile=None, home=None: login(profile, home or nobody))


@pytest.fixture
def postgres_dsn():
    """new() -> the DSN of an empty schema of its own, dropped after the test. Skips when MANDATELY_TEST_POSTGRES_DSN
    is unset (CI has no Postgres); fails when it is set and psycopg or the database is missing, so a run that means to
    test Postgres never passes by skipping."""
    base = os.environ.get("MANDATELY_TEST_POSTGRES_DSN")
    if not base:
        pytest.skip("no Postgres: set MANDATELY_TEST_POSTGRES_DSN to run the Postgres leg")
    import psycopg
    from psycopg.conninfo import make_conninfo
    admin = psycopg.connect(base, autocommit=True)
    made = []

    def new() -> str:
        schema = f"mandately_test_{uuid.uuid4().hex[:12]}"
        admin.execute(f"CREATE SCHEMA {schema}")
        made.append(schema)
        return make_conninfo(base, options=f"-csearch_path={schema}")
    yield new
    for schema in made:
        admin.execute(f"DROP SCHEMA {schema} CASCADE")
    admin.close()


# A test's server stops with `shutdown()`, which waits for `serve_forever` to see the request: half a second at the
# standard library's poll, at every test's end. About 50 tests start one that way and the pages lane stops some 250 a
# worker (mandately#412), so the loop here looks every 50 ms, and a stop costs a twentieth of that.
_serve_forever = socketserver.BaseServer.serve_forever
socketserver.BaseServer.serve_forever = lambda self, poll_interval=0.05: _serve_forever(self, poll_interval)


@pytest.fixture(scope="session")
def browser():
    sync_api = pytest.importorskip("playwright.sync_api", reason="Playwright is not installed: pip install -e '.[site]'")
    try:
        p = sync_api.sync_playwright().start()
        b = p.chromium.launch()
    except Exception as e:  # noqa: BLE001 - no browser on this machine: skip, as check.sh does for shellcheck
        pytest.skip(f"no Chromium for Playwright ({e.__class__.__name__}): python -m playwright install chromium")
    yield b
    b.close()
    p.stop()


class PageLeftOpen(UserWarning):
    """A browser test left a page open in the session's Chromium: `_pages_closed` closed it, and says so."""


@pytest.fixture(autouse=True)
def collector_thawed():
    """After every test, nothing stays set aside from the collector. `mand watch` sweeps and sets aside what is alive
    after each pass but its last (core/reads.py `settle`, `gc.freeze`), and a test that runs it in-process past a pass
    reaches it (six in tests/test_ledger_store.py and tests/test_push.py, STK-4896). A frozen object is out of
    `gc.get_objects()` and a frozen cycle is never freed, so without this the worker's later tests would keep their
    cyclic garbage, and the hung-case report (`_stacks`) would miss a greenlet alive at the freeze."""
    yield
    gc.unfreeze()


@pytest.fixture(autouse=True)
def _pages_closed(request):
    """After every browser test, close each context it left open in the session's Chromium (one Chromium a worker), and
    warn, naming its pages, so a test that leaks one shows in the run's warnings. A page left open on the app keeps its
    push (/api/events) and its reads going at a stack that has stopped; tests/test_ui_shell.py left one a test, 16 in a
    worker, before the pages lane hung (mandately#528). A test closes its own pages: this is the net, not the way."""
    yield
    b = request.node.funcargs.get("browser")
    if b is None or not b.contexts:
        return
    urls = [p.url for c in b.contexts for p in c.pages]
    for c in list(b.contexts):
        try:
            c.close()
        except Exception:  # noqa: BLE001 - a context already going away: nothing left to close
            pass
    warnings.warn(PageLeftOpen(f"{len(urls)} page(s) left open, closed after the test: {', '.join(urls[:5])}"))


# A case still running after HUNG seconds is hung, and fails by name with its stacks in the log: the slowest, a
# Laptop headless case that frames each screen twice, takes 77 s on 4 local cores (about 100 s on CI), and a part's job
# is cancelled at 15 minutes. A hang printed nothing but that cancel (pages 5/6 at 97%, twice, 2026-11-27): the lane
# runs `-q`, so the log named no test, and a Playwright test waits in a greenlet that a thread dump does not show.
# The stacks then went to the log only, above its end, and the merge check posts the log's last 800 characters
# (adapters/github.py `log_tail`), which held "worker 'gw3' crashed" and no stack (pages 5/6 on mandately#532,
# 2026-11-28, STK-4349). So a hung worker also leaves its stacks in a file for the run's controller, which puts them in
# the crash's report: under FAILURES whole, and on its short summary line, the log's last but one, where the case waits.
# Every case is watched, not only the browser ones (STK-4968): the publish lane's step 12 ran the published tree's
# whole pytest inside tests/publish_test.sh (the tests lane runs it since STK-5449), which printed its output only once
# it ended, so `publish (2/2)` was cancelled at its 15-minute limit on main with nothing in the log after `ok 15`
# (cbc7d512, 2026-12-04; `publish (1/2)` alike at 0b5ff2e4, 2026-11-17). The slowest case that is not a browser case
# takes 35 s on 3 local cores, so 240 s is a hang.
HUNG = float(os.environ.get("MANDATELY_TEST_HUNG_AFTER", "240"))
WHERE_CHARS = 600     # the summary line's stack, cut from its outer end: the line's case and the run's count fit in 800


def _ours(filename: str, root: Path) -> bool:
    """A file of the run's own (its rootdir), not of a package installed there."""
    return Path(filename).is_relative_to(root) and not ({"site-packages", "dist-packages"} & set(Path(filename).parts))


def _frame(f, root: Path) -> str:
    """One frame as `file:line function`: a file of the run's own by its path in it, any other from its package."""
    if _ours(f.filename, root):
        return f"{Path(f.filename).relative_to(root).as_posix()}:{f.lineno} {f.name}"
    rest = re.split(r"[/\\](?:site|dist)-packages[/\\]", f.filename)[-1]
    return f"{Path(rest).as_posix() if rest != f.filename else Path(f.filename).name}:{f.lineno} {f.name}"


def _where(stack, root: Path) -> str:
    """A stack (traceback.extract_stack's, outermost first) on one line: its frames of the run's own files, the call they
    made last (as Playwright's `evaluate`) and the innermost frame, wherever it is (what the case waits on), outermost
    first, cut to WHERE_CHARS from the outer end."""
    ours = [i for i, f in enumerate(stack) if _ours(f.filename, root)]
    keep = sorted(set(ours + ([ours[-1] + 1] if ours else []) + [len(stack) - 1]) & set(range(len(stack))))
    parts = [_frame(stack[i], root) for i in keep]
    line = " > ".join(parts)
    while len(line) > WHERE_CHARS and len(parts) > 1:
        parts = parts[1:]
        line = "... > " + " > ".join(parts)
    return line


def _stacks(nodeid: str, root: Path) -> tuple[str, str]:
    """Every suspended greenlet's and every other thread's stack, as text, and the case's own on one line (`_where`):
    the first stack holding a frame of the case's test file, else of the run's own files, else the main thread's."""
    import gc
    import sys
    import traceback
    found = []                                                # (what, stack), each stack outermost first
    try:
        import greenlet
        found += [("a greenlet", traceback.extract_stack(g.gr_frame)) for g in gc.get_objects()
                  if isinstance(g, greenlet.greenlet) and g.gr_frame is not None]
    except ImportError:
        pass
    me, main = threading.get_ident(), threading.main_thread().ident
    found += [("the main thread" if t == main else f"thread {t:#x}", traceback.extract_stack(f))
              for t, f in sys._current_frames().items() if t != me]
    text = "".join(f"--- {what}\n" + "".join(traceback.format_list(stack)) for what, stack in found)
    own = root / nodeid.split("::")[0]
    picks = [s for _, s in found if any(Path(f.filename) == own for f in s)] + \
            [s for _, s in found if any(_ours(f.filename, root) for f in s)] + \
            [s for what, s in found if what == "the main thread"]
    return text, _where(picks[0], root) if picks else "no stack found"


def _hung_file(folder: str, nodeid: str) -> Path:
    import hashlib
    return Path(folder) / f"{hashlib.sha1(nodeid.encode()).hexdigest()}.json"


def _hung(nodeid: str, config) -> None:
    """Write the hung case's name and every greenlet's and thread's stack to stderr, which the CI log shows (pytest's
    capture, which holds the case's stderr, let go first), and under xdist to the run's folder for the controller, then
    end the process: the case's wait cannot be broken into (Playwright's loop lets neither KeyboardInterrupt nor SIGINT
    through). Under xdist, as CI runs, the run fails the case as the one its worker crashed in, with these stacks
    (`pytest_handlecrashitem`), and goes on with a new worker; in one process the run ends there, named above."""
    import faulthandler
    import sys
    capture = config.pluginmanager.getplugin("capturemanager")
    if capture is not None:
        capture.suspend_global_capture(in_=False)
    err = sys.__stderr__
    err.write(f"\n{nodeid} is still running after {HUNG:.0f} s: taken as hung. Its stacks:\n")
    err.flush()
    try:
        text, where = _stacks(nodeid, Path(config.rootpath).resolve())
    except Exception as e:  # noqa: BLE001 - the stacks are help: the process ends either way
        text, where = "", f"its stacks unread ({e.__class__.__name__}: {e})"
    err.write(text)
    err.flush()
    faulthandler.dump_traceback(file=err, all_threads=True)
    err.write(f"{nodeid} waits at: {where}\n")
    err.flush()
    folder = getattr(config, "workerinput", {}).get("mandately_hung")
    if folder:
        out = _hung_file(folder, nodeid)
        out.with_suffix(".part").write_text(json.dumps({"after": HUNG, "where": where, "stacks": text}))
        out.with_suffix(".part").replace(out)
    os._exit(3)


@pytest.hookimpl(wrapper=True)
def pytest_runtest_protocol(item, nextitem):
    """Watch each case, its setup and teardown included (the last case's teardown ends the session's fixtures)."""
    watch = threading.Timer(HUNG, _hung, [item.nodeid, item.config])
    watch.daemon = True
    watch.start()
    _NOW[0] = item.nodeid                 # whose private reads these are (`_watch_private`)
    try:
        return (yield)
    finally:
        _NOW[0] = ""
        watch.cancel()


@functools.cache
def _hung_folder() -> str:
    """The folder a hung worker leaves its stacks in, one a run, made by its controller (`pytest_unconfigure` clears)."""
    import tempfile
    return tempfile.mkdtemp(prefix="mandately-hung-")


@pytest.hookimpl(optionalhook=True)
def pytest_configure_node(node):
    """xdist, in the controller: each worker is told the run's folder for a hung case's stacks (`_hung`)."""
    node.workerinput["mandately_hung"] = _hung_folder()


class _HungReport:
    """A hung case's report in the controller: its stacks under FAILURES, and on its short summary line where it waits,
    in place of xdist's bare "worker 'gw3' crashed while running ..." (pytest reads that line's words in `reprcrash`)."""

    def __init__(self, crashed: str, seen: dict):
        self.reprcrash = types.SimpleNamespace(message=f"hung, still running after {seen['after']:.0f} s, "
                                                       f"at {seen['where']}")
        self.text = f"{crashed}: still running after {seen['after']:.0f} s, taken as hung. Its stacks:\n" \
                    f"{seen['stacks']}waits at: {seen['where']}"

    def toterminal(self, tw) -> None:
        for line in self.text.splitlines():
            tw.line(line)

    def __str__(self) -> str:
        return self.text


@pytest.hookimpl(optionalhook=True)
def pytest_handlecrashitem(crashitem, report, sched):
    """xdist, in the controller, when a worker ends in a case: a case `_hung` ended gets its stacks in the report."""
    if not _hung_folder.cache_info().currsize:
        return None
    try:
        seen = json.loads(_hung_file(_hung_folder(), crashitem).read_text())
    except (OSError, ValueError):
        return None                                           # a crash of another kind: xdist's own report stands
    report.longrepr = _HungReport(str(report.longrepr), seen)
    return None


def pytest_unconfigure(config):
    if _hung_folder.cache_info().currsize:
        import shutil
        shutil.rmtree(_hung_folder(), ignore_errors=True)


class _Clean(http.server.SimpleHTTPRequestHandler):
    def translate_path(self, path: str) -> str:
        real = super().translate_path(path)
        if not Path(real).exists() and Path(real + ".html").is_file():
            return real + ".html"
        return real

    def log_message(self, *args) -> None:
        pass


@pytest.fixture(scope="session")
def serve():
    """serve(folder) -> its base URL, for the rest of the session: one server per folder, however many tests ask for it.
    A server each time left about 165 on a worker of the pages lane, and their shutdown, half a second each, held the
    lane's end some 45 s (mandately#412)."""
    servers: dict[Path, http.server.ThreadingHTTPServer] = {}

    def start(folder: Path) -> str:
        key = Path(folder).resolve()
        if key not in servers:
            httpd = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(_Clean, directory=str(key)))
            threading.Thread(target=httpd.serve_forever, daemon=True).start()
            servers[key] = httpd
        return f"http://127.0.0.1:{servers[key].server_address[1]}"
    yield start
    for s in servers.values():
        s.shutdown()
        s.server_close()


def visit(browser, url: str, scheme: str, width: int, js: bool = True, permissions: list[str] | None = None):
    """Open a page; return (page, context, what it asked for, what failed, console errors)."""
    ctx = browser.new_context(viewport={"width": width, "height": 900}, color_scheme=scheme, java_script_enabled=js,
                              permissions=permissions or [])
    page = ctx.new_page()
    asked, bad, errors = [], [], []
    page.on("request", lambda r: asked.append(r.url))
    page.on("response", lambda r: bad.append(f"{r.status} {r.url}") if r.status >= 400 else None)
    page.on("requestfailed", lambda r: bad.append(f"failed {r.url}"))
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(url, wait_until="networkidle")
    page.evaluate("document.fonts.ready")
    return page, ctx, asked, bad, errors


def loaded_fonts(page) -> set[str]:
    fams = page.evaluate("Array.from(document.fonts).filter(f => f.status === 'loaded').map(f => f.family)")
    return {f.strip('"') for f in fams}


# --- the board ------------------------------------------------------------------------------------------------------
class FakeBoard(Board):
    """The one fake of the board contract (adapters/base.py `Board`) every test's board subclasses (STK-3621): each
    core member answers as an empty board does, `link` gives the key as it is, and `comment` cannot write
    (NotImplementedError, the contract's "cannot write at all"). It declares no capability: a test's board declares
    those whose methods it gives (`capabilities = frozenset({"runs"})`). A method of a declared capability the test's
    board leaves out reads as empty and refuses as one it cannot write, as a board without it was read before the
    capabilities; `reply` is a comment, as the contract says a board without it posts one. Writes are on, as a test's
    board was read when it did not say."""
    name = "fake"
    writes = True

    def events(self, since, until=None):
        return []

    def history(self, ref):
        return []

    def current_run(self, ref, env):
        return None

    def open_steps(self, person, closed=()):
        return []

    def people(self):
        return []

    def comment(self, ref, text, mention=()):
        raise NotImplementedError(f"{type(self).__name__} cannot comment")

    def link(self, key):
        return key

    def issue(self, ref):
        return None

    def children(self, ref):
        return []

    def reply(self, ref, to, text):
        return self.comment(ref, text)          # the contract's own fallback: a comment on the issue


_EMPTY = {"task": None, "run_issue": None, "project_block": "", "project_blocks": {}}     # else a read gives []


def _empty(name: str):
    def read(self, *args, **kwargs):
        if name == "with_token":
            return self
        return copy.copy(_EMPTY[name]) if name in _EMPTY else []
    read.__name__ = name
    return read


def _cannot(name: str):
    def write(self, *args, **kwargs):
        raise NotImplementedError(f"{type(self).__name__} cannot {name}")
    write.__name__ = name
    return write


for _cap in CAPABILITIES:
    for _name in methods(_cap):
        if _name not in vars(FakeBoard):
            setattr(FakeBoard, _name, _cannot(_name) if _name in WRITES[_cap] else _empty(_name))


# --- the forge ------------------------------------------------------------------------------------------------------
class FakeForge(Forge):
    """The one fake of the forge contract (adapters/base.py `Forge`) a test's forge subclasses (STK-3707): its core reads
    answer as an empty forge does and its core writes cannot (NotImplementedError, the contract's "cannot write at
    all"). It declares every capability, each read answering empty (`_FORGE_EMPTY`) and each write as one it cannot
    make. A test's forge declares only the capabilities whose methods it gives (`capabilities = frozenset({"merge"})`),
    and says `writes = True` when it writes: writes are off here, as a forge that took no check was read before the
    contract (it posts none)."""
    name = "fake-git"
    writes = False
    capabilities = frozenset(FORGE_CAPABILITIES)

    def events(self, since, until=None):
        return []

    def open_changes(self):
        return []

    def check(self, repo, sha, verdict, summary):
        raise NotImplementedError(f"{type(self).__name__} cannot post a check")

    def comment(self, ref, text, mention=()):
        raise NotImplementedError(f"{type(self).__name__} cannot comment")


def _no_files() -> bytes:
    out = io.BytesIO()
    tarfile.open(fileobj=out, mode="w").close()
    return out.getvalue()


# What each read of a forge capability answers on the shared fake: an empty forge's answer, else [].
_FORGE_EMPTY = {"unmet_many": {}, "behind": None, "started": False, "main_checks": {"sha": None, "checks": {}}, "failures": {},
                "environment": None, "after": None, "inputs": {}, "workflow_run": None, "run_jobs": None,
                "deployment_run": None, "last_deploys": {}, "past_reverts": {}, "sizes": {}, "patches": {}, "merged_tree": None,
                "tree": _no_files()}


def _forge_empty(name: str):
    def read(self, *args, **kwargs):
        return copy.copy(_FORGE_EMPTY[name]) if name in _FORGE_EMPTY else []
    read.__name__ = name
    return read


for _cap in FORGE_CAPABILITIES:
    for _name in methods(_cap):
        if _name not in vars(FakeForge):
            setattr(FakeForge, _name, _cannot(_name) if _name in FORGE_WRITES.get(_cap, ()) else _forge_empty(_name))


def proposing(propose) -> FakeForge:
    """A git connection with writes on whose one capability is `propose`, which `propose` (a function) answers."""
    forge = type("Proposing", (FakeForge,), {"writes": True, "capabilities": frozenset({"propose"})})()
    forge.propose = propose
    return forge


def format_4(text: str) -> str:
    """A lifecycle.yml's text whose reaction rows a test writes as rules format 4 had them (`on`, `unless`, a `wake`):
    read at format 4, so the step to 5 (core.old_rules `to_5`) reads them as the rows they stand for, as a team's file
    of format 4 is read (STK-3635)."""
    return re.sub(r"(?m)^format: \d+", "format: 4", text, count=1)
