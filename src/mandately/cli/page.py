# SPDX-License-Identifier: BUSL-1.1
"""The parts every screen of the stack's page is built from (STK-3927): how a screen is found, what it reads from, what
one call to it gives, and the refusal it answers with.

A screen is its own files, and no list elsewhere names it, so a new screen edits no shared file:

- the module of cli/ that reads it declares `SCREEN = Screen(...)` at its top level: the screen's name (its files'),
  its views and their addresses (`paths`), its calls (`get`, `post`), the reads the page keeps for it (`kept`, which
  this module serves where it is all the call does: `Kept`, `serve`), what
  it draws not built yet (`not_built`) and the `mand` verbs and board words it does or gives (`verbs`, `words`). Its
  notes, what a person changing it must know, open that module's docstring.
- its folder of ui/src/screens/ draws it in the app on the kit: `screen.json` declares each view's address (the same as
  `paths`), its place in the menu and how its count reads, and `index.tsx` is the screen.
- `admin/<name>.md`, when it has one, is its part of docs/workspace-management/the-app.md, which scripts/build_web.py puts in place, with its
  items of the table of areas and of the menu's counts (`<!-- area: ... -->`, `<!-- counted: ... -->`).
- tests/screens/test_<name>.py holds its tests, its place in the menu (`PLACES`) and its rows of the headless check
  (`FRAMED`).

Where a value comes from (UI30) is read through here too, so every screen and the one setting pattern (the app's
`Setting`, cli/admin.py `/api/where`) say it alike: `layers` reads a rules file as the team holds it and as the default
pack does, and `origin` names the layer whose value counts for one key, as core.policy `load` reads it, else Mandately's
own default (`own_default`). They are core.origins' since STK-5394, which decides them; this module gives them to the
screens, and not cli/admin.py, which imports every screen's module as it loads.

cli/admin.py finds them (`found`): every module of cli/ that declares a `SCREEN`. It serves the app at each view's
address (`paths`, `app_route`), routes their calls and keeps their reads, each read again when a page asks for it
after the ledger moved (core.reads `Keeper.screen`).
"""
from __future__ import annotations

import functools
import importlib
import re
import threading
from contextlib import contextmanager, nullcontext
from dataclasses import dataclass, field
from datetime import datetime
from http import HTTPStatus
from pathlib import Path
from typing import Any, Callable

from mandately.core import names as core_names
from mandately.core.origins import (  # noqa: F401 - where a value comes from, as every screen reads it here
    TEAM, PACK, OWN_DEFAULT, COMPANY, OWN_DEFAULTS, COLUMN_DEFAULTS, PACK_KEYS, OWN_ONLY, FRONT, column_default,
    doc_of, get, kind_of, layers, origin, own_default, path_of, plain, text_of, yaml_of)

CLI = Path(__file__).resolve().parent
STATIC = CLI.parent / "admin"
DECLARES = re.compile(r"^SCREEN = ", re.M)       # a module of cli/ that declares a screen, at its top level


class Refused(ValueError):
    """A request the page cannot do, with the words it shows."""

    def __init__(self, message: str, status: HTTPStatus = HTTPStatus.BAD_REQUEST):
        super().__init__(message)
        self.status = status


@dataclass(frozen=True)
class Kept:
    """A read the page keeps for a screen (core.reads): `read(page, policy)`, or `read(page, policy, person)` with
    `people` for each person people.yml names, gives its key and its `compute(snapshot, now)`; or, declared, its `key`
    and `compute(page, policy, snapshot, now)` (`of` gives either). It is read with the rules' version, with `control`
    the control issue too, or with `version(page, policy, ledger)` where the rules' version does not hold what it reads
    (`kept_with`). `route` is the call that serves it: the screen's own `get`, else `serve` here, which answers with no
    stack `refused`, else the read of the rules here with no ledger, and on the stack the read as stored, with
    `said(found, policy, ledger, person)` on top (the person's own words that wait for the next pass, `said_at`) and
    each person named by `renamed(found, names)` (`known` the names by email too, `Page.known`; else `Page.names`).
    `reads` names what of the ledger it reads, so the page's push names its route only when that changed (core.reads
    `touches`, STK-5469): kinds of row, `*` for every kind (a read of every transition is one), `mark:<prefix>` for the
    marks it reads, on top of its stored read too; None, everything. tests/test_reads_declared.py holds each to what its
    read touches on the fixture ledger. A slow part of a page is `behind` (STK-5472): served as kept however far the
    ledger moved, read again in the keeper's queue, and with nothing kept yet answered with no value while it is read
    there (core.reads `Keeper.screen`, `wait`), so a page draws it once the push says it is kept. Several routes may
    serve one read, each its part of it (`pick(found, call)`): a section of a page, or one item of a list."""
    read: Callable[..., tuple[str, Callable]] | None = None
    route: str = ""
    people: bool = False
    control: bool = False
    version: Callable[..., str] | None = None
    key: str = ""
    compute: Callable[..., Any] | None = None
    refused: str = ""
    said: Callable[..., dict] | None = None
    renamed: Callable[[dict, dict], dict] | None = None
    known: bool = False
    reads: tuple[str, ...] | None = None
    behind: bool = False
    pick: Callable[[dict, "Call"], dict] | None = None

    def __post_init__(self):
        if not self.route or (self.read is None) == (self.compute is None):
            raise ValueError(f"a kept read names its route and either its read or its key and compute: {self.route}")

    def of(self, pg, policy, *person) -> tuple[str, Callable]:
        if self.read is not None:
            return self.read(pg, policy, *person)
        return ":".join((self.key, *person)), lambda snap, now: self.compute(pg, policy, snap, now, *person)

    def kept_with(self, pg, policy, led) -> str:
        return self.version(pg, policy, led) if self.version else read_with(policy, pg.control(led)) \
            if self.control else policy.version


def on_stack(name: str) -> str:
    """What a screen of the ledger answers with no stack (`Kept.refused`)."""
    return (f"{name} reads your ledger, on your stack's page, where you sign in with Multica. Here, mand admin shows "
            "your rules only.")


def serve(kept: Kept, call: "Call") -> dict:
    """GET at a kept read's route (`Kept`): as stored, with its "as of" and whether a re-read is on its way."""
    from datetime import datetime, timezone
    pg = call.page
    if pg.team is None:
        if kept.refused:
            raise Refused(kept.refused, HTTPStatus.NOT_FOUND)
        return (kept.pick or (lambda o, _: o))(kept.of(pg, pg.rules_here())[1](None, datetime.now(timezone.utc)), call)
    policy = pg.team.rules()
    person = call.who(policy) if kept.people or kept.said else None
    mine = kept.of(pg, policy, person) if kept.people else kept.of(pg, policy)
    said = (lambda v, led_, _: kept.said(v, policy, led_, person)) if kept.said else None
    with pg.opened() as led:
        out = call.served(led, mine, kept.kept_with(pg, policy, led), said=said, moved=not kept.behind,
                          wait=not kept.behind)
        if out["as_of"] is None:                        # built behind: nothing kept yet
            return out
        out = kept.renamed(out, pg.known(policy, led) if kept.known else pg.names(policy)) if kept.renamed else out
    return {**kept.pick(out, call), "as_of": out["as_of"], "reading": out["reading"]} if kept.pick else out


def said_at(*paths: str) -> Callable[..., dict]:
    """A screen's `Kept.said` where each word a person gives sits at one of `paths` of its read (dots, `[]` for each
    row: `failed.[].words.[]`), as its `issue` and `text`: as stored, with each the person gave that waits for the next
    pass marked `said_at`, so it shows given, never as a button to give again (core.words `waiting`)."""
    def said(found: dict, policy, ledger, person: str) -> dict:
        from mandately.core import words as core_words
        given = {(s.ref, s.text): s.at.isoformat() for _, s in core_words.waiting(ledger)
                 if policy.person(s.actor) == person}

        def mark(x, path: list[str]):
            if not path:
                hit = isinstance(x, dict) and (x.get("issue"), x.get("text")) in given
                return {**x, "said_at": given[x["issue"], x["text"]]} if hit else x
            if path[0] == "[]":
                return [mark(v, path[1:]) for v in x] if isinstance(x, list) else x
            return {**x, path[0]: mark(x[path[0]], path[1:])} if isinstance(x, dict) and path[0] in x else x
        for p in paths if given else ():
            found = mark(found, p.split("."))
        return found
    return said


TEAM_FOR = 60.0                 # seconds the team's part of a screen serves every person's read on a snapshot (`team`)


def team(ledger, name, now: datetime, make: Callable[[], Any]):
    """The part of a screen that is everyone's, `make()` once per snapshot for every person's read at about `now`
    (TEAM_FOR), each person's own on top (core.reads `memo`, STK-5469): the first to ask makes it, the others wait and
    take it. Else `make()`. Shared: never change it."""
    keep = getattr(ledger, "memo", None)
    if keep is None:
        return make()
    with keep(("team", name), threading.Lock):
        return keep(("team", name, int(now.timestamp() // TEAM_FOR)), make)


def rule(file: str, key: str) -> dict:
    """The rule a row of a screen names: its file and key."""
    return {"file": file, "key": key}


def layer_at(layer: str, file: str, key: str, given: bool) -> dict:
    """Where a value of a screen comes from: its layer (`origin`), file and key, and whether that layer sets it."""
    return {"layer": layer, "file": file, "key": key, "set": given}


def key_of(file: str, key) -> str:
    """A setting's place in a screen's `settings`, as the page names it: `JSON.stringify([file, ...key])`."""
    import json
    return json.dumps([file, *key], separators=(",", ":"))


def wheres(admin, drawn: Callable[[], list], texts: tuple, kept: dict, refused: tuple = ()) -> dict:
    """What `/api/where` (cli/admin.py `Admin.where`) answers for each (file, key) a screen draws (`drawn()`), by
    `key_of`: one read for the screen, kept in `kept` while `texts`, the files it reads, say the same. A key a file
    refuses answers its error where `refused` names the refusal (drawn under its row), else the read is refused."""
    if kept.get("texts") != texts:
        out = {}
        for file, key in drawn():
            try:
                out[key_of(file, key)] = admin.where(file, list(key))
            except refused as e:
                out[key_of(file, key)] = {"error": str(e)}
        kept.clear()
        kept.update(texts=texts, settings=out)
    return kept["settings"]


BY_ISSUE = "issue:key"          # a call's reads (`Screen.reads`): the rows of the issue its `key` names
BY_ROWS = "issue:rows"          # a list's reads: a move of one issue's rows reads its items alone (`?issue=`)


# What of a view holds a setting beyond its folds (`Field.part`), each opened as a person opens it.
PARTS = ("tab", "phase", "stage", "drawer", "item", "row")


@dataclass(frozen=True)
class Field:
    """One setting a screen draws with the setting pattern (the app's `Setting`, STK-4063): the rules file, the key's
    path in it, the view that holds it and its section there (`<view>:<section>`, as the menu opens it), and the part of
    that view that holds it beyond its folds (`part`, one of `PARTS`; none where the view draws it at rest): another
    tab, a phase or a stage, a drawer, an item's own page, or a row of a table that its Change opens. Where the part is
    one of many (a state's tab, a connection's drawer, a loop's or a role's page, a class's row), the key or the file
    names which: a `[]`, `*` or `<role>` stands for whichever the page draws first. Go to opens a setting where a
    screen holds it, its parts and folds as a person opens them (cli/admin.py `fields`, the app's lib/reveal.ts), and
    guard 5.4 reads them."""
    file: str
    key: tuple[str, ...]
    view: str
    section: str = ""
    part: str = ""

    def __post_init__(self):
        if self.part not in ("", *PARTS):
            raise ValueError(f"{self.file} {'.'.join(self.key)}: its part {self.part!r} is none of {', '.join(PARTS)}")

    @property
    def place(self) -> str:
        return f"{self.view}:{self.section}" if self.section else self.view


def keys_at(name: str, at: tuple[str, ...] = ()) -> tuple[tuple[str, ...], ...]:
    """Each key under `at` in the schema `name` (`lifecycle.yml`, `agent.md`) a screen draws as a field, from `at`, in
    the schema's order: a block's keys one by one (`review.by`), a table (`x-map`) or a list whole, and never a key the
    schema names Files only (its `x-files-only`, cli/admin.py `FILES_ONLY`), so a key the schema gains is drawn."""
    from mandately.core import schema as core_schema
    only = (core_schema.schema(name) or {}).get("x-files-only") or {}

    def walk(here: tuple[str, ...]):
        for key in ((*here, k) for k in (core_schema.at_path(name, list(here)) or {}).get("properties") or {}):
            node = core_schema.at_path(name, list(key)) or {}
            if ".".join(key) not in only:
                yield from (walk(key) if node.get("type") == "object" and node.get("properties") and not node.get("x-map")
                            else [key[len(at):]])
    return tuple(walk(at))


@dataclass(frozen=True)
class Screen:
    """One screen of the page, as the module that reads it declares it. `name` is its files' (its folder of
    ui/src/screens/, its part of the docs `admin/<name>.md`);
    `views` the page's views it registers; `get` and `post` its calls, {path: function(call)} and {path:
    function(call, body)}; `kept` the reads the page keeps for it, each served at its route (`serve`) where `get` does
    not answer it; `not_built` what it draws switched off, {key: {what,
    issue}} (the app's `NotBuilt`); `counts(folder)` the count beside a view in the menu from the rules alone, {view: n},
    where it has one before its own read (cli/admin.py `counts`, /api/counts); `fields` the settings it draws with the
    setting pattern (`Field`), a key of a file it holds that it draws as no field named in that file's schema,
    `x-files-only`, with why (cli/admin.py `FILES_ONLY`); `checks` the page's own checks of a file it holds, {file or pattern: check(folder, paths)}, each a mistake in words
    or None, run on a change of a file the pattern matches (`roles/*.md`), with the changed paths it matches, once every
    loader passed (cli/admin.py `Admin._inspect`): a rule two files hold together that no loader reads; `keeps` what a
    change to a file it holds must keep, {file: keep(before, after)} over the folder as it is and the folder with the
    change, each a refusal in words or None, run beside `checks`: a must-have row no loader asks for, as selection.yml's
    are (STK-4070). `paths` the address of each of its views in the app on the kit (ui/, the UI kit's plan, STK-4284), {view: path},
    a part of either in angle brackets standing for the same value in both (`issue:page:<key>`: `/issues/<key>`): the
    server serves the app there (`app_route`), /api/session gives them to the app for an old `#view=` link, and the
    tests open a view at its path (tests/stack_page.py); each screen's folder of ui/src/screens/ declares the same.
    `counted(call, ledger)` the number beside each of its views in the menu, {view: n or None}, a small read of its own
    through the screen's own helpers (STK-4782), never its stored read: `ledger` is the page's read for the counts
    (`Page.counting`), None where the page reads no ledger. /api/counts gives every one at once, beside `counts`, so the
    menu shows each before its screen is opened, and tests/test_counts.py holds each equal to the number its screen
    draws. `verbs` the `mand` verbs it does or reads, a verb's part as `<verb> <part>` (`runner
    steps`, `upgrade --apply`), and `words` the board's words a control of it gives (core/commands.py `COMMANDS`,
    core/control.py's levers, `pause until`), each {name: the view or the address of one (`Screen.paths`) that holds
    it}: cli/admin.py `VERB_SCREENS` and `WORD_CONTROLS` name a screen for each, or why it has none (guards 5.7 and
    5.8). `reads` what of the ledger each of its calls that keeps no read reads, {route: reads}, as `Kept.reads` says
    it, `BY_ISSUE` for the rows of the issue its `key` names (STK-5469): the push names it only when that changed; a
    call it leaves out reads again on every move."""
    name: str
    views: tuple[str, ...] = ()
    get: dict[str, Callable] = field(default_factory=dict)
    post: dict[str, Callable] = field(default_factory=dict)
    kept: tuple[Kept, ...] = ()
    not_built: dict[str, dict[str, str]] = field(default_factory=dict)
    counts: Callable[[Path], dict[str, int]] | None = None
    fields: tuple[Field, ...] = ()
    checks: dict[str, Callable[[Path, list[str]], str | None]] = field(default_factory=dict)
    keeps: dict[str, Callable[[Path, Path], str | None]] = field(default_factory=dict)
    paths: dict[str, str] = field(default_factory=dict)
    counted: Callable[["Call", Any], dict[str, int | None]] | None = None
    verbs: dict[str, str] = field(default_factory=dict)
    words: dict[str, str] = field(default_factory=dict)
    reads: dict[str, tuple[str, ...]] = field(default_factory=dict)
    module: str = ""


@functools.cache
def found() -> tuple[Screen, ...]:
    """Every screen, by its name: each the module of cli/ that declares it (`SCREEN`), which the app draws from its
    folder of ui/src/screens/ (tests/test_ui_kit.py pairs them; the wheel ships no ui/). Two modules that declare the
    same one is a mistake, named."""
    declared: dict[str, Screen] = {}
    for path in sorted(CLI.glob("*.py")):
        if path.stem == "__init__" or not DECLARES.search(path.read_text(encoding="utf-8")):
            continue
        screen = importlib.import_module(f"{__package__}.{path.stem}").SCREEN
        if screen.name in declared:
            raise RuntimeError(f"cli/{path.name} and {declared[screen.name].module} declare the screen {screen.name}")
        served = {k.route: functools.partial(serve, k) for k in screen.kept if k.route not in screen.get}
        declared[screen.name] = Screen(**{**screen.__dict__, "get": {**served, **screen.get},
                                          "module": f"cli/{path.name}"})
    return tuple(declared[name] for name in sorted(declared))


# --- the app on the kit (ui/, built into admin/app/): its addresses ---------------------------------------------------
APP = STATIC / "app"
# The kit's own pages, outside any screen: every part in every state, which reads nothing and needs no sign-in, and its
# sample drawer at an address of its own (ui/src/kit/drawer.tsx).
KIT_PATHS = {"kit:states": "/kit/states", "kit:states:<item>": "/kit/states/<item>"}
PARAM = re.compile(r"<([a-z]+)>")
REST = ("file", "path")         # a part named so takes the rest of the address, slashes and all (`roles/builder.md`)


@functools.cache
def paths() -> dict[str, str]:
    """Every view's address in the app, {view: path}: each screen's (`Screen.paths`), then the kit's own. A path two
    views declare, or a view whose path names another part than it does, is a mistake, named."""
    out: dict[str, str] = {}
    owner: dict[str, str] = {}
    for screen in found():
        for view, path in screen.paths.items():
            if sorted(PARAM.findall(view)) != sorted(PARAM.findall(path)):
                raise RuntimeError(f"{screen.module}: the view {view} and its path {path} name other parts")
            if path in owner:
                raise RuntimeError(f"{screen.module} and {owner[path]} both declare the path {path}")
            owner[path] = screen.module
            out[view] = path
    return {**out, **KIT_PATHS}


def path_pattern(path: str) -> re.Pattern:
    """An address with its `<name>` parts as named groups: a part named so in `REST` takes the rest, slashes and all."""
    out, at = "", 0
    for m in PARAM.finditer(path):
        out += re.escape(path[at:m.start()]) + (r"(?P<%s>.+)" if m.group(1) in REST else r"(?P<%s>[^/]+)") % m.group(1)
        at = m.end()
    return re.compile(out + re.escape(path[at:]))


@functools.cache
def _patterns() -> tuple[tuple[str, re.Pattern], ...]:
    # an address with no part first, so `/agents/roles` is Roles, never a file named `roles`; then the longest fixed
    # start, so `/agents/roles/x.md` is a role's file before `/agents/<file>` reads it as an agent's
    found_paths = sorted(paths().items(), key=lambda kv: ("<" in kv[1], -len(kv[1].split("<")[0]), kv[1]))
    return tuple((view, path_pattern(path)) for view, path in found_paths)


def view_at(path: str) -> str | None:
    """The view the app shows at an address (`/issues/WX-3`: `issue:page:WX-3`), None where it shows none."""
    for view, pattern in _patterns():
        m = pattern.fullmatch(path)
        if m:
            return PARAM.sub(lambda p: m.group(p.group(1)), view)
    return None


def app_route(path: str) -> bool:
    """Whether the server answers an address with the app's page: a view's or a kit page's, and never one with a part
    that climbs out (`..`) or is empty."""
    parts = path.split("/")[1:]
    return all(p not in ("", ".", "..") for p in parts) and view_at(path) is not None


# --- what a screen reads from ----------------------------------------------------------------------------------------
# At most this many of the page's reads hold a ledger connection at once: a person's screen loads a few calls at once and
# the push reads the counts once a pass, while the ledger's 200 serve the watch, the scheduled jobs and the agents
READS = 4
READS_WAIT = 60.0   # seconds a read waits for a free one before the page answers that it is busy


class Cap:
    """At most `n` of the page's reads hold a ledger connection at once: a screen's GET and the push's counts
    (`reads()` marks the thread that serves one), so that, whatever the number of open pages, the ledger's connections
    stay with the watch, the scheduled jobs and the agents. A read past the cap waits for a free one. A person's word or
    action (a POST) is not held by it, and the watch's pass and its word after a pass (`passed`) open the ledger
    beside it: a thread that holds the watch's lock never waits on the page. A read nested in a read uses its slot."""

    def __init__(self, n: int | None = None, wait: float = READS_WAIT):
        self.n, self.wait = n or READS, wait
        self.free = threading.BoundedSemaphore(self.n)
        self.here = threading.local()

    @contextmanager
    def reads(self):
        self.here.capped = True
        try:
            yield
        finally:
            self.here.capped = False

    @contextmanager
    def slot(self):
        here = self.here
        take = getattr(here, "capped", False) and not getattr(here, "held", 0)
        if take and not self.free.acquire(timeout=self.wait):
            raise Refused("The page is busy reading for others. Try again in a moment.", HTTPStatus.SERVICE_UNAVAILABLE)
        here.held = getattr(here, "held", 0) + 1
        try:
            yield
        finally:
            here.held -= 1
            if take:
                self.free.release()


@contextmanager
def opened(ledger, cap: Cap | None = None):
    """The ledger `ledger()` opens, for one call, closed after it: the page answers in its own threads, beside the
    watch's pass, and a SQLite connection serves the thread that opened it only. With `cap`, a read waits for one of
    the page's connections first (`Cap`)."""
    from mandately.cli.local import CliError
    if ledger is None:
        raise Refused("Not read yet: this comes from your stack.", HTTPStatus.NOT_FOUND)   # the app's `NOT_READ`
    with cap.slot() if cap is not None else nullcontext():
        try:
            led = ledger()
        except CliError as e:
            raise Refused(str(e), HTTPStatus.SERVICE_UNAVAILABLE) from e
        try:
            yield led
        finally:
            close = getattr(led, "close", None) or getattr(getattr(led, "db", None), "close", None)
            if close is not None:
                close()


def register(folder: Path) -> list:
    """The role register the page's copy of the rules gives: its `roles/` over the default pack's, as the watch's."""
    from mandately.core import policy as core_policy
    from mandately.core import roles as core_roles
    try:
        return core_roles.register(core_roles.files(folder / core_roles.DIR, core_roles.DIR),
                                   core_roles.files(core_policy.DEFAULT_PACK / core_roles.DIR,
                                                    f"packs/default/{core_roles.DIR}"))
    except (core_policy.PolicyError, ValueError):
        return []


def key_names(folder: Path) -> list[str] | None:
    """The names of the keys keys.yml lists, for the Planner's form; None when it does not read."""
    from mandately.core import policy as core_policy
    from mandately.evidence import rotation
    try:
        return list(rotation.load(folder).listed)                 # the team's own, not the stack's (STK-3321)
    except core_policy.PolicyError:
        return None


def forge_link(folder: Path) -> str | None:
    """The address of a pull request on the rules' git connection, with {repo} and {number} where they go: GitHub's
    shape for a `github` connection, else None (the page then names a pull request without a link)."""
    from mandately.cli import local
    from mandately.cli.local import CliError
    try:
        git = local.load_connections(folder).get("git") or {}
    except CliError:
        return None
    return "https://github.com/{repo}/pull/{number}" if git.get("kind") == "github" else None


def control_issue(folder: Path, led=None) -> str | None:
    """The control issue's key: the board's `control` in the page's own copy of connections.yml, else the one the watch
    found by its tag (the ledger's mark), or None."""
    from mandately.cli import local
    from mandately.cli.local import CliError
    from mandately.core import control as core_control
    try:
        key = (local.load_connections(folder).get("board") or {}).get("control")
    except CliError:
        return None
    return str(key) if key else core_control.at_issue(led) if led is not None else None


def read_with(policy, control: str | None) -> str:
    """What a screen read with the control issue is kept under: the rules, and the control issue, so a control issue
    made on the page shows at once (a screen stored for another is none for this one)."""
    return f"{policy.version} {control or ''}"


class Page:
    """What the page reads a screen from, one for each server: the rules' folder and repository (`admin`, cli/admin.py
    `Admin`), the team signed in with Multica (None for mand admin on a laptop), the ledger the watch writes
    (`ledger()` opens it), its read side (`keeper`), the watch's git and board connections with the lock around its
    pass (`git()`, `board()`), the setup check (`ready()`), the watch's state folder, the stack's signing setting
    (`signing`, cli/admin.py `signing_from`) and a place a screen keeps what it read once (`kept`)."""

    def __init__(self, admin, team=None, *, ledger=None, keeper=None, git=None, board=None, ready=None, state=None,
                 signing=None, cap: Cap | None = None):
        self.admin, self.team, self.ledger, self.keeper = admin, team, ledger, keeper
        self.git, self.board, self.ready, self.state, self.signing = git, board, ready, state, signing
        self.cap = cap
        self.kept: dict[str, Any] = {}
        self._counting, self._counting_lock = None, threading.Lock()

    @property
    def folder(self) -> Path:
        return self.admin.folder

    def opened(self):
        return opened(self.ledger, self.cap)

    @contextmanager
    def counting(self):
        """The ledger as the menu's counts read it (`Screen.counted`, STK-4782): one read kept in memory from call to
        call (core.reads `Shared`, its rows as they are, never copied), started from the keeper's snapshot and moved on
        by the change feed, so a count reads what changed since the last and never a stored screen. The first call
        takes the keeper's snapshot without waiting on its lock (`Keeper.moved_on`, as /api/words does), which a screen
        being read holds: as `advance` last left it while the lock is held, read whole by the counts themselves before
        the keeper has one. When nobody asked for counts for longer than core.reads `KEEP_FEED`, the feed was pruned
        past this read, and the next call reads the whole ledger again. One reader at a time, on one of the page's
        connections. None where the page reads no ledger."""
        if self.ledger is None:
            yield None
            return
        from mandately.core import reads as core_reads
        with self.opened() as led, self._counting_lock:
            if self._counting is None:
                self._counting = core_reads.Shared(led, seed=self.keeper, copies=False)
            yield self._counting.move(led)

    def register(self) -> list:
        return register(self.folder)

    def roles(self):
        """The role register as core.roles `load` reads it, None when it does not read."""
        from mandately.core import policy as core_policy
        from mandately.core import roles as core_roles
        try:
            return core_roles.load(self.folder)
        except core_policy.PolicyError:
            return None

    def connections(self) -> dict:
        """The page's copy of connections.yml, {} when it does not read."""
        from mandately.cli import local
        from mandately.cli.local import CliError
        from mandately.core import policy as core_policy
        try:
            return local.load_connections(self.folder)
        except (CliError, core_policy.PolicyError):
            return {}

    def control(self, led=None) -> str | None:
        return control_issue(self.folder, led)

    def forge(self):
        """The watch's git connection (`git()`), None before its first pass or with no watch beside the page: what a
        screen reads what a deploy owes through, as the Shipper does (core.shipper `waiting`, STK-3765)."""
        return self.git()[0] if self.git else None

    def rules_here(self):
        """The rules on this machine, for mand admin on a laptop: the folder's, else the default pack's."""
        from mandately.core import policy as core_policy
        try:
            return core_policy.load(self.folder)
        except (core_policy.PolicyError, OSError):
            return core_policy.load(core_policy.DEFAULT_PACK)

    def names(self, policy) -> dict:
        """Each person's name as Multica gave it at a sign-in, by their id under people.yml."""
        return {policy.person(k.strip().lower()): v for k, v in self.team.names().items()}

    def known(self, policy, led) -> dict[str, str]:
        """Each person's name where the stack knows one, by their people.yml id and by their Multica email: the names
        Multica gave at a sign-in, over people.yml's and the board's (core.names `names`). A screen says a person by
        it after its stored read, so a person who signed in reads by name and anyone else by their id."""
        given = self.team.names()
        named = core_names.names(policy, led, given)          # by email too, the name the person's id reads by
        return {**{(e := k.strip().lower()): named.get(policy.person(e), v) for k, v in given.items() if v}, **named}

    # the rules' history in git, as the Library reads it (cli/admin.py `versions` and `at`)
    def head(self) -> str:
        from mandately.cli import admin as admin_cli
        return (admin_cli._git(self.admin.root, "rev-parse", self.admin.rev) or "").strip()

    def versions(self, path: str) -> list[dict]:
        from mandately.cli import admin as admin_cli
        return admin_cli.versions(self.admin.root, path, self.admin.rev)

    def text_at(self, sha: str, path: str) -> str | None:
        from mandately.cli import admin as admin_cli
        return admin_cli.at(self.admin.root, sha, path)


def count_on(call: "Call", ledger):
    """The rules a menu's count of the ledger reads with (`Screen.counted`), refused where the page reads no ledger
    (mand admin with no stack): /api/counts then leaves that count out."""
    if call.page.team is None or ledger is None:
        raise Refused("This counts your ledger, on your stack's page.", HTTPStatus.NOT_FOUND)
    return call.page.team.rules()


class Call:
    """One call to a screen: the page, the signed-in person's session, its id (`sid`) and their people.yml standing
    (`person`, None on a laptop), and the address's query."""

    def __init__(self, page: Page, session=None, person=None, query: dict | None = None, sid: str | None = None):
        self.page, self.session, self.person, self.query, self.sid = page, session, person, query or {}, sid
        self.asked: dict[str, int] = {}             # each screen's queued count before this call read it (`reading`)

    @property
    def team(self):
        return self.page.team

    @property
    def actor(self) -> str:
        """The signed-in person as the board names a member (adapters.multica): their email, in lower case."""
        return self.session.email.strip().lower()

    def who(self, policy) -> str:
        """The signed-in person by their id under people.yml."""
        return policy.person(self.actor)

    def stack(self, refused: str, status: HTTPStatus = HTTPStatus.NOT_FOUND) -> "Page":
        """The page, on the stack; with no stack (`mand admin` on a laptop) the call is refused in `refused`'s words."""
        if self.page.team is None:
            raise Refused(refused, status)
        return self.page

    def screen(self, led, kept: tuple[str, Callable], version: str, said=None, **how) -> tuple[Any, str | None]:
        """A kept read as stored (core.reads `Keeper.screen`, `how` its `moved`, `wait` and `again`), and when it was
        read."""
        key, compute = kept
        self.asked.setdefault(key, self.page.keeper.asked(key))
        return self.page.keeper.screen(led, key, version, compute, said=said, **how)

    def reading(self, key: str) -> bool:
        """Whether a re-read of the screen `key` is on its way, a re-read this call queued included, even one the
        keeper's queue already ended (core.reads `Keeper.reading`)."""
        return self.page.keeper.reading(key, since=self.asked.get(key))

    def served(self, led, kept: tuple[str, Callable], version: str, said=None, **how) -> dict:
        """A kept read as the page serves it: as stored, with its "as of" and whether a re-read is on its way."""
        out, at = self.screen(led, kept, version, said, **how)
        return {**(out or {}), "as_of": at, "reading": self.reading(kept[0])}

    def read_only(self) -> None:
        """Refused for a person who holds no right in people.yml: the page is read-only for them."""
        if self.person.read_only:
            raise Refused(f"You hold no right in people.yml, so this page is read-only for you. To change that, the "
                          f"owner adds {self.person.id} there.", HTTPStatus.FORBIDDEN)
