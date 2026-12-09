# SPDX-License-Identifier: BUSL-1.1
"""The parts every screen of the stack's page is built from (STK-3927): how a screen is found, what it reads from, what
one call to it gives, and the refusal it answers with.

A screen is its own files, and no list elsewhere names it, so a new screen edits no shared file:

- the module of cli/ that reads it declares `SCREEN = Screen(...)` at its top level: the screen's name (its files'),
  its views and their addresses (`paths`), its calls (`get`, `post`), the reads the page keeps for it (`kept`), what
  it draws not built yet (`not_built`) and the `mand` verbs and board words it does or gives (`verbs`, `words`). Its
  notes, what a person changing it must know, open that module's docstring.
- its folder of ui/src/screens/ draws it in the app on the kit: `screen.json` declares each view's address (the same as
  `paths`), its place in the menu and how its count reads, and `index.tsx` is the screen.
- `admin/<name>.md`, when it has one, is its part of docs/workspace-management/the-app.md, which scripts/build_web.py puts in place, with its
  items of the table of areas and of the menu's counts (`<!-- area: ... -->`, `<!-- counted: ... -->`).
- tests/screens/test_<name>.py holds its tests, its place in the menu (`PLACES`) and its rows of the headless check
  (`FRAMED`).

Where a value comes from (UI30) is read here too, so every screen and the one setting pattern (the app's `Setting`,
cli/admin.py `/api/where`) say it alike: `layers` reads a rules file as the team holds it and as the default pack does,
and `origin` names the layer whose value counts for one key, as core.policy `load` reads it, else Mandately's own
default (`own_default`). It sits here and not in cli/admin.py, which imports every screen's module as it loads.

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
from http import HTTPStatus
from pathlib import Path
from typing import Any, Callable

from mandately.core.yamlio import yaml_load
from mandately.core import names as core_names

CLI = Path(__file__).resolve().parent
STATIC = CLI.parent / "admin"
DECLARES = re.compile(r"^SCREEN = ", re.M)       # a module of cli/ that declares a screen, at its top level
# Where a value comes from (UI30), the layer every screen names: the team's own file; the default pack's, a file of
# packs/default/; or Mandately's own default, a value the engine supplies itself where neither sets the key, named by the
# file and the constant it comes from (`core/policy.py`, `ROUNDS`), never as the default pack (STK-3967).
TEAM, PACK, OWN_DEFAULT = "team", "default pack", "Mandately's own default"
COMPANY = "company"     # the layer above the team's: named, and empty until a second team (UI30)


class Refused(ValueError):
    """A request the page cannot do, with the words it shows."""

    def __init__(self, message: str, status: HTTPStatus = HTTPStatus.BAD_REQUEST):
        super().__init__(message)
        self.status = status


@dataclass(frozen=True)
class Kept:
    """A read the page keeps for a screen (core.reads): `read(page, policy)`, or `read(page, policy, person)` with
    `people` for each person people.yml names, gives its key and its `compute(snapshot, now)`. It is read with the rules'
    version, with `control` the control issue too, or with `version(page, policy, ledger)` where the rules' version
    does not hold what it reads. `route` is the call that serves it."""
    read: Callable[..., tuple[str, Callable]]
    route: str
    people: bool = False
    control: bool = False
    version: Callable[..., str] | None = None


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


@dataclass(frozen=True)
class Screen:
    """One screen of the page, as the module that reads it declares it. `name` is its files' (its folder of
    ui/src/screens/, its part of the docs `admin/<name>.md`);
    `views` the page's views it registers; `get` and `post` its calls, {path: function(call)} and {path:
    function(call, body)}; `kept` the reads the page keeps for it; `not_built` what it draws switched off, {key: {what,
    issue}} (the app's `NotBuilt`); `counts(folder)` the count beside a view in the menu from the rules alone, {view: n},
    where it has one before its own read (cli/admin.py `counts`, /api/counts); `fields` the settings it draws with the
    setting pattern (`Field`); `files_only` the keys of the files it holds that it draws as no field, {(file, key):
    why}, a row's part as `[]` (`playbooks.[].phases.[].name`): changed in Files only (cli/admin.py `FILES_ONLY`);
    `checks` the page's own checks of a file it holds, {file or pattern: check(folder, paths)}, each a mistake in words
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
    5.8)."""
    name: str
    views: tuple[str, ...] = ()
    get: dict[str, Callable] = field(default_factory=dict)
    post: dict[str, Callable] = field(default_factory=dict)
    kept: tuple[Kept, ...] = ()
    not_built: dict[str, dict[str, str]] = field(default_factory=dict)
    counts: Callable[[Path], dict[str, int]] | None = None
    fields: tuple[Field, ...] = ()
    files_only: dict[tuple[str, str], str] = field(default_factory=dict)
    checks: dict[str, Callable[[Path, list[str]], str | None]] = field(default_factory=dict)
    keeps: dict[str, Callable[[Path, Path], str | None]] = field(default_factory=dict)
    paths: dict[str, str] = field(default_factory=dict)
    counted: Callable[["Call", Any], dict[str, int | None]] | None = None
    verbs: dict[str, str] = field(default_factory=dict)
    words: dict[str, str] = field(default_factory=dict)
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
        declared[screen.name] = Screen(**{**screen.__dict__, "module": f"cli/{path.name}"})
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


def _pattern(path: str) -> re.Pattern:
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
    return tuple((view, _pattern(path)) for view, path in found_paths)


def view_at(path: str) -> str | None:
    """The view the app shows at an address (`/issues/WX-3`: `issue:page:WX-3`), None where it shows none."""
    for view, pattern in _patterns():
        m = pattern.fullmatch(path)
        if m:
            return PARAM.sub(lambda p: m.group(p.group(1)), view)
    return None


def address_of(view: str) -> str | None:
    """A view's address in the app (`issue:page:WX-3`: `/issues/WX-3`), the other way of `view_at`; None for a view
    with none (the editors of today's page, which have none since mandately d65db2f9, STK-4288)."""
    found = paths()
    if view in found:
        return found[view]
    for pattern, path in found.items():
        if "<" not in pattern:
            continue
        m = _pattern(pattern.replace(":", "\x00")).fullmatch(view.replace(":", "\x00"))
        if m:
            return PARAM.sub(lambda p: m.group(p.group(1)).replace("\x00", ":"), path)
    return None


def app_route(path: str) -> bool:
    """Whether the server answers an address with the app's page: a view's or a kit page's, and never one with a part
    that climbs out (`..`) or is empty."""
    parts = path.split("/")[1:]
    return all(p not in ("", ".", "..") for p in parts) and view_at(path) is not None


# --- where a value comes from (UI30) ---------------------------------------------------------------------------------
_POLICY, _GITHUB, _PLAYBOOKS = "core/policy.py", "adapters/github.py", "core/playbooks.py"
# Mandately's own default for each key a screen draws as a field, where neither the team's file nor the default pack's
# sets it (STK-3967): the file and the constant the engine takes it from, or where the default is no constant, the
# function that gives it (`_timezone`: the machine's time zone). None: the file must set the key (a load without it is
# refused), the connection's kind decides it, or the default pack's row is its only default (`_people_default` reads
# the pack: with no row there, the engine has no value). A key the loader takes from the default pack has no row here
# (`PACK_KEYS`, core.policy `PACK_ROWS`); tests/test_own_default.py holds each row to a name its file defines, and to a
# value that never comes from the pack.
OWN_DEFAULTS: dict[tuple[str, str], str | None] = {
    **{("people.yml", k): f"{_POLICY} {v}" for k, v in (
        ("ask_to", "_ask_to"), ("review_by", "_reviewers"), ("release_by", "_reviewers"), ("timezone", "_timezone"),
        ("waiting", "_waiting"), ("waiting_order", "WAITING_MOVES"), ("waiting_link", "load"))},
    ("people.yml", "session_hours"): None, ("people.yml", "session_recheck_min"): None,
    ("people.yml", "boxes"): "core/personal.py parse",
    ("people.yml", "consent"): "core/deputies.py parse_standing", ("people.yml", "deputy"): "core/deputies.py parse",
    ("classes.yml", "default"): None,
    **{("classes.yml", k): f"{_POLICY} {v}" for k, v in (
        ("labels", "load"), ("text", "_pattern"), ("standing", "_standing"),
        ("released_with_parent", "load"), ("consent_stands_for_go", "load"), ("consent_stands_for_owner_go", "load"),
        ("consent_scope", "HELD"), ("consent_with_parent", "load"), ("own_go", "load"),
        ("consent_delegated", "DELEGATED"), ("consent_enforce", "REFUSE"), ("consent_enforce_since", "load"),
        ("consent_fix", "load"), ("review_rounds", "ROUNDS"), ("update_keeps", "KEEPS"), ("built", "_built"),
        ("work_classes", "load"))},
    **{("sensitive.yml", k): f"{_POLICY} {v}" for k, v in (
        ("go_paths", "load"), ("never_consent", "load"), ("never_deputy", "load"), ("free_paths", "load"), ("look_paths", "load"),
        ("generated", "_merge_rules"), ("max_blob_mb", "_merge_rules"), ("keys", "CREDENTIAL"), ("steward", "_steward"),
        ("known_red", "load"), ("keys.pattern", "CREDENTIAL"), ("steward.canary.every_days", "_steward"),
        ("steward.canary.timeout_min", "_steward"))},
    ("prices.yml", "currency"): None,
    **{("prices.yml", k): f"{_POLICY} {v}" for k, v in (
        ("run_hour_utc", "RUN_HOUR_UTC"), ("pace_min_days", "PACE_MIN_DAYS"), ("no_reading_h", "_spend_rules"),
        ("unknown_days", "_spend_rules"), ("backfill_from", "BACKFILL_FROM"))},
    **{("connections.yml", k): None for k in ("board.kind", "board.workspace", "git.kind", "git.repos", "alerts.kind",
                                              "alerts.url", "alerts.project", "cloud.kind")},
    ("connections.yml", "board.control"): "core/control.py resolve",
    ("connections.yml", "board.writes"): "cli/local.py board_writes",
    **{("connections.yml", f"git.{k}"): f"{_GITHUB} GitHubForge" for k in ("issue_prefix", "deploys", "merges",
                                                                             "environments", "writes")},
    ("connections.yml", "git.workflows"): f"{_GITHUB} _ship_workflows",
    ("connections.yml", "cloud.writes"): "adapters/base.py refusal",
    **{("playbooks.yml", f"marks.{k}"): f"{_PLAYBOOKS} MARKS" for k in (
        "kind", "playbook", "serves", "due", "type", "released_at", "held_at", "release_pos", "signature", "severity")},
    **{("playbooks.yml", f"marks.{k}"): f"{_PLAYBOOKS} WAIT_MARKS" for k in (
        "after", "waits_on", "parked", "until", "more_lands", "land_after", "after_kind")},
    ("playbooks.yml", "marks.zoom"): f"{_PLAYBOOKS} ZOOM_MARK", ("playbooks.yml", "checks"): f"{_PLAYBOOKS} PLAN_CHECKS",
    # a role's, an agent's and routing.yml's keys the loaders fill (core.roles `Role.slots`, core.routing), as Agents
    # names them (STK-4071): a role's file and an agent's by their schema's name (`kind_of`)
    ("role.md", "capacity"): "core/roles.py Role.slots",
    ("routing.yml", "lane.metadata"): "core/routing.py LANE_KEY",
    # ship.yml's keys the loader fills where the file leaves them out (core.policy `_ship`), as Flows > Ships names them
    **{("ship.yml", k): f"{_POLICY} _ship {k}" for k in ("preflight.checks", "preflight.in_flight", "deploy.recommend",
                                                         "deploy.conclusions", "asks_again", "pin")},
    # schedule.yml's `limits` each file leaves out (core.schedule `parse`), as Flows > Loops names them
    **{("schedule.yml", f"limits.{k}"): "core/schedule.py LIMITS" for k in ("silent", "failing", "slow", "watch")},
    ("schedule.yml", "limits.watch_failing"): "core/schedule.py WATCH_FAILING",
}
# Mandately's own default for each column of a table's row the loader fills where the row leaves it out (STK-4065), by
# its table and column with the row as `*` (a row of a list by its place as `[]`, STK-4069): the file and the constant or
# function it comes from, as `OWN_DEFAULTS` names them, and the value it gives (None: it is no one value, and `says`
# says what it is). A setting's row draws an unset column as this value, marked as Mandately's own, and writes nothing
# for it (cli/admin.py `_columns`); tests/screens/test_company.py and test_shiprules.py hold each value to what the
# loader reads.
COLUMN_DEFAULTS: dict[tuple[str, str], tuple[str, Any, str | None]] = {
    ("ship.yml", "planes.*.needs"): (f"{_POLICY} ALONE", "alone", None),
    ("ship.yml", "smoke.[].status"): (f"{_POLICY} _ship", 200, None),
    ("ship.yml", "candidate.[].requests"): (f"{_POLICY} _ship_candidates", True, None),
    ("ship.yml", "deploy.steps.[].miss"): (f"{_POLICY} _ship_steps", "failed", None),
    ("routing.yml", "lend.[].max_hours"): ("core/routing.py LEND_HOURS", 5, None),
    ("prices.yml", "caps.*.warn"): (f"{_POLICY} WARN_SHARE", 0.7, None),
    **{("prices.yml", f"caps.*.{k}"): (f"{_POLICY} _caps", v, None) for k, v in (
        ("pace", True), ("runs", True), ("asks", "warn"), ("stops_work", False), ("counts", "usage"))},
    ("prices.yml", "subscriptions.*.billed"): (f"{_POLICY} _subscriptions", None,
                                               "the list price, or 0 where Covered by says"),
    ("prices.yml", "subscriptions.*.since"): ("core/spend.py seats", None, "the first day of last month"),
    ("zones.yml", "zones.*.push"): ("runner/zones.py load", False, None),
}


def kind_of(name: str) -> str:
    """The name a file's rows go by here: a role's, an agent's or a skill's file by its schema's (`role.md`,
    `agent.md`, `skill.md`: every one of them holds the same keys), any other file by its own."""
    if name.rsplit("/", 1)[-1] == "SKILL.md":
        return "skill.md"
    return {"roles": "role.md", "agents": "agent.md"}.get(name.split("/", 1)[0] if "/" in name else "", name)


def column_default(name: str, key) -> dict | None:
    """Mandately's own default for a row's column (`COLUMN_DEFAULTS`), {layer, file, key, value, says}, by the
    column's path with its row as `*`; None where the loader gives it none."""
    found = COLUMN_DEFAULTS.get((kind_of(name), ".".join(path_of(key))))
    if found is None:
        return None
    at, value, says = found
    file, constant = at.split(" ", 1)
    return {"layer": OWN_DEFAULT, "file": file, "key": constant, "value": value, "says": says}


# The keys the loader takes from the default pack whole where the team's file leaves them out, beside core.policy
# `PACK_ROWS` (which also take the pack's row for an empty value): classes.yml `levels` (core.policy `_levels`).
# lifecycle.yml's `build`, `run`, `step`, `change`, `incident`, `asks`, `reactions`, `writes`, `spend` and `rotation`
# blocks are each read whole from the pack where the team's file has none (core.policy `_default_block`, `_table`;
# evidence.rotation `_states`): a key under one counts as the pack's then, and a setting's change to it writes the
# pack's whole block with the change (cli/admin.py `_from_pack`).
PACK_KEYS: dict[str, tuple[str, ...]] = {"classes.yml": ("levels",),
                                         "lifecycle.yml": ("build", "run", "step", "change", "incident", "asks",
                                                           "reactions", "writes", "spend", "rotation")}
# The rules files the loader reads from the team's folder alone: without one, nothing counts, and the default pack's
# file is only where a change starts from (core.policy: shift.yml, "Without one, no trigger raises a shift").
OWN_ONLY = ("shift.yml",)


def text_of(folder: Path, name: str) -> str | None:
    """A rules file's text in `folder`, or None where it has none."""
    p = Path(folder) / name
    return p.read_text() if p.is_file() else None


def yaml_of(text: str | None) -> dict | None:
    """A rules file as written, for where a value comes from only (what it means is the loaders'). Each text is parsed
    once (`_parsed`): lifecycle.yml took half a second, and a screen asks for each of its fields (STK-4066). The caller
    gets its own copy."""
    import copy
    return None if text is None else copy.deepcopy(_parsed(text))


@functools.lru_cache(maxsize=32)
def _parsed(text: str) -> dict:
    import yaml
    try:
        doc = yaml_load(text)
    except yaml.YAMLError:
        return {}
    return doc if isinstance(doc, dict) else {}


FRONT = re.compile(r"---\n(.*?\n)?---\n?(.*)", re.S)      # a Markdown file's front matter and its body (cli/admin.py)


def doc_of(name: str, text: str | None) -> dict | None:
    """A rules file as written, for where a value comes from: a role's, an agent's or a skill's Markdown file by its
    front matter, the block between its `---` lines (STK-4071); any other file whole (`yaml_of`)."""
    if text is not None and name.endswith(".md"):
        m = FRONT.match(text)
        text = (m.group(1) or "") if m else ""
    return yaml_of(text)


def layers(folder: Path, name: str) -> dict:
    """The team's file and the default pack's, as written (a Markdown file's front matter, `doc_of`). The team's counts
    where it has one; with none, the pack's counts where it has one, as the loader reads it in its place (core.policy
    `default_document`, core.roles `register`: a role's file the folder lacks is the pack's; a required file, core.policy
    `FILES`, is never missing from a folder that loads), but for a file the loader reads only from the team's folder
    (`OWN_ONLY`), where nothing counts."""
    from mandately.core import policy as core_policy
    team, pack = doc_of(name, text_of(folder, name)), doc_of(name, text_of(core_policy.DEFAULT_PACK, name))
    return {"team": team or {}, "own": team is not None, "pack": pack,
            "counts": TEAM if team is not None else PACK if pack is not None and name not in OWN_ONLY else None}


def path_of(key) -> tuple[str, ...]:
    """A key's path: `request.states.in_review.timeout_h`, or its parts as a list (a part that holds a dot, such as a
    model's name, comes only as a list)."""
    return tuple(str(k) for k in key) if isinstance(key, (list, tuple)) else tuple(str(key).split("."))


def get(doc, key) -> tuple[Any, bool]:
    """The value at `key` in a file as written, and whether the file sets it."""
    node = doc
    for part in path_of(key):
        if isinstance(node, list) and part.isdigit() and int(part) < len(node):      # a row of a list, by its place
            node = node[int(part)]
            continue
        if not isinstance(node, dict) or part not in node:
            return None, False
        node = node[part]
    return node, True


def plain(v):
    """A value as the page reads it: dates as their day, any other odd scalar as its text."""
    import datetime
    if isinstance(v, dict):
        return {str(k): plain(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [plain(x) for x in v]
    if isinstance(v, (datetime.date, datetime.datetime)):
        return v.isoformat()
    return v if v is None or isinstance(v, (str, int, float, bool)) else str(v)


def own_default(name: str, key) -> dict | None:
    """Mandately's own default for `key` of `name` (`OWN_DEFAULTS`), {layer, file, key, value}: the file and the
    constant it comes from, and the value where that constant gives the key one (`_own_value`); None where the file must
    set the key, the connection's kind decides it, or no screen named it yet."""
    at = OWN_DEFAULTS.get((kind_of(name), ".".join(path_of(key))))
    if at is None:
        return None
    file, constant = at.split(" ", 1)
    return {"layer": OWN_DEFAULT, "file": file, "key": constant, "value": _own_value(kind_of(name), at, path_of(key))}


@functools.cache
def _own_value(kind: str, at: str, key: tuple[str, ...]) -> Any:
    """The value Mandately's own default gives `key` (STK-4103: "0, was 2, Mandately's own default"), as the file would
    hold it: the constant itself (`ROUNDS`), or its entry for the key where it is a table of the keys around it
    (`MARKS`, by the key's last part), and only where that value passes the key's schema; None where the default is a
    function (`load`, `_timezone`), a class, or a constant in another form than the file's (`LIMITS` counts seconds where
    schedule.yml says "15 minutes")."""
    from mandately.core import schema as core_schema
    file, constant = at.split(" ", 1)
    if not file.endswith(".py") or " " in constant or "." in constant:
        return None
    module = importlib.import_module("mandately." + file[:-3].replace("/", "."))
    v = getattr(module, constant, None)
    if callable(v):
        return None
    if isinstance(v, dict):
        v = v.get(key[-1])
    v = v.pattern if isinstance(v, re.Pattern) else plain(v)
    if v is None:
        return None
    try:
        core_schema.check(kind, v, ".".join(key))
    except core_schema.Invalid:
        return None
    return v


def origin(name: str, f: dict, key) -> dict:
    """Where one key's value comes from: each layer that holds the file, with whether it sets the key and its value
    there, and the layer that counts (None: neither does, and Mandately's own default applies, `own_default` naming its
    file and constant where the engine gives the key one). A per-key row of the
    default pack (core.policy `PACK_ROWS`) counts where the team's file gives the key no value, as the loader reads it
    (`_people_value`, `_waiting_order`), and a key of `PACK_KEYS`, or a key inside it, where the team's file leaves
    it out (`_levels`: `levels.D` reads the pack's while the file has no `levels`; `_default_block`: lifecycle.yml's
    blocks)."""
    from mandately.core import policy as core_policy
    at = ".".join(path_of(key))
    found = []
    if f["pack"] is not None:
        v, given = get(f["pack"], key)
        found.append({"layer": PACK, "file": f"packs/default/{name}", "key": at, "set": given,
                      "value": plain(v) if given else None})
    if f["own"]:
        v, given = get(f["team"], key)
        found.append({"layer": TEAM, "file": name, "key": at, "set": given, "value": plain(v) if given else None})
    shown = next((x for x in found if x["layer"] == f["counts"]), None)
    counts = f["counts"] if shown and shown["set"] else None
    pack = next((x for x in found if x["layer"] == PACK), None)
    if at in core_policy.PACK_ROWS.get(name, ()) and (counts is None or not shown["value"]) and pack and pack["set"]:
        counts, shown = PACK, pack          # the team's file gives it no value: the loader reads the pack's row
    elif counts is None and pack and pack["set"] and any(
            (at == k or at.startswith(f"{k}.")) and not (f["own"] and get(f["team"], k)[1]) for k in PACK_KEYS.get(name, ())):
        counts, shown = PACK, pack          # the team's file leaves it (or the key it is in) out: the loader reads the pack's
    for x in found:
        x["counts"] = x["layer"] == counts
    return {"layers": found, "counts": counts, "file": name, "key": at,
            "value": shown["value"] if counts else None, "own_default": None if counts else own_default(name, key)}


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

    def screen(self, led, kept: tuple[str, Callable], version: str, said=None) -> tuple[Any, str]:
        """A kept read as stored (core.reads `Keeper.screen`), and when it was read."""
        key, compute = kept
        return self.page.keeper.screen(led, key, version, compute, said=said)

    def served(self, led, kept: tuple[str, Callable], version: str, said=None) -> dict:
        """A kept read as the page serves it: as stored, with its "as of" and whether a re-read is on its way."""
        out, at = self.screen(led, kept, version, said)
        return {**out, "as_of": at, "reading": self.page.keeper.reading(kept[0])}

    def read_only(self) -> None:
        """Refused for a person who holds no right in people.yml: the page is read-only for them."""
        if self.person.read_only:
            raise Refused(f"You hold no right in people.yml, so this page is read-only for you. To change that, the "
                          f"owner adds {self.person.id} there.", HTTPStatus.FORBIDDEN)
