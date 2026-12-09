# SPDX-License-Identifier: BUSL-1.1
"""`mand admin`: one page on this machine over the repository's `.mandately/` folder (STK-2991).

It lists every rules file (the YAML files, `roles/*.md`, `agents/*.md`), and the default pack's files the folder lacks.
For each file it shows a summary read from the file, its text, the lines that differ from the default pack's file of the
same name, and its versions from the repository's git history, each with its diff.

It edits the files on disk, and nothing else. A save runs the whole folder, with the change in it, through the loaders
every `mand` uses (`policy.load`, `local.load_connections`, the role register and the agent files) on a copy, and writes
only when they pass. A file that changed on disk since the page read it is refused, so two editors never overwrite each
other. It commits nothing: the rules reach the team by pull request, as always.

On a laptop it opens the same app as the stack's page, pointed at the team's stack (UI35, STK-3976, cli/laptop.py): at
`--stack`, else MANDATELY_UI_URL, else the SSH tunnel `mand up` prints. The person signs in to the stack through it with
their Multica token, as on the stack's page, and every screen then reads what the stack's page reads, as that person;
a banner under the header says it is `mand admin` and names the stack. The rules files and their save stay this checkout's (editing rules on
the app is STK-3668's). A stack that does not answer leaves the page reading the rules alone, and a
banner under the header says so once, with what to do.

It listens on 127.0.0.1 only. Every call to its API carries the token printed in the address, and a request whose Host
names another machine than this one (localhost or 127.0.0.1, on any port, so a forwarded port works) is refused, so
another site open in the same browser cannot read or write the folder.

The stack serves the same page to the team (STK-3068, UI13): `mand page` serves it apart from the watch (STK-4709),
over the rules as merged on main, behind a sign-in with each person's Multica token (`cli/signin.py`). There a session cookie
replaces the token in the address, every call sends that session's own token back, a write from another site is
refused by its Origin, and nothing is written. A draft made on the stack's page (Flows' Edit rules, a phase's budget or
whose word, the review of the draft) opens as a pull request instead (`/api/pull-request`, STK-2976): the draft runs
through the same check, must-haves and walk a save runs, on a copy, then the watch's git connection opens one pull
request with every file of it (`Forge.propose_files`, or `propose` for one file), and the owner's go merges it. The
Library's own Save takes the same path (STK-3078): a file's text, its form's changes or its delete go to
`/api/pull-request` as a draft of that one file, and `/api/save` on the stack refuses and says so.

A signed-in person's word, given on the stack's page (`/api/word`, STK-3069, UI12), is kept on the ledger as that
person and recorded by the watch on its next pass, as the same word said on the board (core.words); nothing is posted
on the board. The page checks the right first and refuses, naming who holds it. `/api/words` lists the words on the
ledger, the page's and the board's, each with where it came from. `mand admin` on a laptop takes a word through the
stack, as the signed-in person. Run now on a job of schedule.yml is a word of the same kind (`POST /api/jobs/<name>/run`,
STK-4491): kept on the ledger as the person for the scheduler that runs the job, which takes it once on its next beat
(core.queue `ask` and `take`), after the right the schedule's levers need, and refused in words where nothing would
take it; Loops, Reports, Record and Runner each call it. Stop this run is its twin (`POST /api/jobs/<name>/stop`,
STK-4762, core.queue `stop_run`): kept the same way for the scheduler holding the job's run, which takes it once and
ends that run, or a run left half-done closed as stopped at once; never the board's `stop` lever. A rule forming from repeated answers (`/api/forming`) takes Propose (`/api/propose`, STK-3074), and Not now, Never
propose this and Undo (`POST /api/forming`, STK-3102), each kept on the ledger as the person (core.proposals). The
header's state (`/api/watch`) is read on every screen (cli/overview.py `bar`).

The owner exports the signed record from the stack's page (`/api/record`, STK-3103): the export `mand export` writes
(evidence.export `write`), signed with the key the stack's setting names by its path, handed over as one download, with
one `export` row on the ledger that says who exported it and when (`record`).

A setting a screen lets you change is one pattern (the app's `Setting`, STK-4063): `/api/where?file=&key=` gives the
field from the file's schema at the key's path (its title, help and control, `control`) with where its value comes from
(cli/page.py `origin`, UI30), and refuses a key the schema does not name; `/api/setting` makes the one change on the
file as it is (set where the key is, put where it is not; a file the folder lacks starts from the default pack's) and
says the lines it changes and what the check says; the change then opens through `/api/pull-request` like any draft.
Neither writes, so on a laptop signed in to the stack both are the stack's (cli/laptop.py `LOCAL` names neither).
Go to finds the settings each screen holds (`page.Screen.fields`, `fields`), and `FILES_ONLY` names the keys no screen
holds.

Each screen of the page is its own files (cli/page.py): its calls, what they read and what they keep are its module's,
each named in that module's docstring, and this one finds them (`page.found`), routes them (`GETS`, `POSTS`), serves
the app that draws them at each one's address (`page.app_route`), names what they draw not built yet (`NOT_BUILT`) and keeps their
reads, each read when a page asks for it (`handler`, STK-4782). No list here names a screen.
"""
from __future__ import annotations

import copy
import datetime
import difflib
import functools
import fnmatch
import threading
import time
import hashlib
import hmac
import io
import json
import os
import re
import secrets
import shutil
import subprocess
import tempfile
import zipfile
from http import HTTPStatus
from http.cookies import CookieError, SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, quote, unquote, urlsplit

import yaml

from mandately.cli import goto as goto_cli
from mandately.cli import laptop
from mandately.cli import local
from mandately.cli import overview as overview_cli          # the header's read (`bar`) and the words' names
from mandately.cli import page
from mandately.cli import ready as ready_cli
from mandately.cli import signin
from mandately.cli import skills as skills_cli
from mandately.cli.local import CliError
from mandately.core import agents as core_agents
from mandately.core import control as core_control
from mandately.core import policy as core_policy
from mandately.core import prefs as core_prefs
from mandately.core import proposals as core_proposals
from mandately.core import push as core_push
from mandately.core import queue as core_queue
from mandately.core import reads as core_reads
from mandately.core import roles as core_roles
from mandately.core import schedule as core_schedule
from mandately.core import selection as core_selection
from mandately.core import skills as core_skills
from mandately.core import walk as core_walk
from mandately.core import words as core_words
from mandately.adapters import base as adapters_base
from mandately.adapters.base import WritesOff, offers
from mandately.adapters.http import HttpError, NotConnected, TransportError
from mandately.cli import events as events_cli
from mandately.cli.common import _out, _root
from mandately.core.ledger import Row, Transition
from mandately.core.yamlio import yaml_load
from mandately.core import names as core_names

STATIC = page.STATIC
# The page's own files; each screen's script and stylesheet are served beside them, found (`page.found`), never listed.
EVENTS = "/api/events"
RUN_JOB = re.compile(r"^/api/jobs/(?P<job>[^/]+)/run$")    # a person's Run now on one job (core.queue `ask`)
STOP_JOB = re.compile(r"^/api/jobs/(?P<job>[^/]+)/stop$")  # a person's Stop this run on one job (core.queue `stop_run`)
APP_ASSETS = "/app/assets/"
APP_PAGE = "app/index.html"
# The app's page at `/` (it opens the home view), and the files the app reads at run time, so a token's change reaches it
# without a rebuild; the app's built files (`APP_ASSETS`), the fonts and each view's address are served by `_asset`.
ASSETS = {"/": APP_PAGE, "/tokens.css": "tokens.css", "/favicon.svg": "favicon.svg",
          "/vendor/jsoneditor.js": "vendor/jsoneditor.js"}
TYPES = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8",
         ".js": "text/javascript; charset=utf-8", ".svg": "image/svg+xml", ".woff2": "font/woff2"}
TEXT = (".yml", ".yaml", ".md")
PART = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]*")
# The app's built files (`/app/assets/`): their names carry a hash of what they hold, so a browser keeps them for good,
# and a script or stylesheet goes as its `.gz` (scripts/ui_build.py `--write`) to a browser that takes gzip.
IMMUTABLE = "public, max-age=31536000, immutable"
GZIPPED = (".js", ".css")


def takes_gzip(accept: str) -> bool:
    """Whether an Accept-Encoding header takes gzip: named (or `*`) and not at `q=0`."""
    for part in accept.split(","):
        coding, _, params = part.strip().partition(";")
        if coding.strip().lower() in ("gzip", "*"):
            q = dict(p.strip().partition("=")[::2] for p in params.split(";") if "=" in p).get("q", "1")
            try:
                return float(q) > 0
            except ValueError:
                return False
    return False


FOLDERS = (core_roles.DIR, core_agents.DIR)          # the only folders inside .mandately/ the page reads and writes
MAX_BODY = 1 << 20
LOCAL = re.compile(r"(127\.0\.0\.1|localhost|\[::1\])(:\d{1,5})?")      # a Host on this machine, any port
MAX_VERSIONS = 50
DOCS = "https://mandately.dev"
MAY_MAKE_CONTROL = "Only an owner, or a person who holds `release` in people.yml, makes the control issue."
# What the page draws switched off, with the issue that builds it (STK-3067's rule: every element is drawn): each
# screen's own rows (`page.Screen.not_built`). The page names the
# issue, and links it where the stack knows the board's address (`issue_link`, below).
NOT_BUILT: dict[str, dict[str, str]] = {}
for _screen in page.found():
    for _key, _row in _screen.not_built.items():
        if NOT_BUILT.setdefault(_key, _row) != _row:
            raise RuntimeError(f"{_screen.module} names {_key} not built with another row than another screen's")
# Each rules file's docs page (row 2.118), its page under Reference > Rules files: Settings > Files, a setting, and
# every RuleRef and FileLink that names the file link it (/api/session `rules_docs`). A role's, an agent's and a
# skill's file by its pattern, `<...>` standing for any name (`docs`); a skill in either folder core.skills reads.
RULES_DOCS = {**{f"{name}.yml": f"/reference/rules/{name}" for name in (     # Reference > Rules files (STK-4809)
                  "people", "classes", "sensitive", "lifecycle", "connections", "prices", "zones", "keys", "playbooks",
                  "heals", "selection", "schedule", "shift", "ship", "routing", "guides")},
              f"{core_roles.DIR}/<role>.md": "/agents-and-automation/roles/#a-role-s-file",
              f"{core_agents.DIR}/<agent>.md": "/agents-and-automation/agents-as-files#your-agents-definitions",
              **{f"{d}/<name>/SKILL.md": "/agents-and-automation/skills#your-team-s-skills" for d in core_skills.DIRS}}


Refused = page.Refused


_NAMED_ROW = "a row's name, which other rules and the ledger know it by: a new name is a new row"
_OWN = "Mandately's own rows, read whole from the default pack where the file has none, which no screen holds yet"
# The keys no screen's own list names that no screen draws as a field, each with why (guard 5.4, STK-4076): a screen
# that comes to hold one takes it out of here.
UNHELD = {
    **{("lifecycle.yml", f"{b}.states.[].state"): _NAMED_ROW for b in ("request", "build", "run", "step", "spend",
                                                                      "rotation")},
    ("lifecycle.yml", "reactions.[].name"): _NAMED_ROW, ("playbooks.yml", "playbooks.[].name"): _NAMED_ROW,
    ("schedule.yml", "jobs.[].job"): _NAMED_ROW, ("shift.yml", "triggers.[].trigger"): _NAMED_ROW,
    ("guides.yml", "guides"): "the guides `mand init` offers: their form is Settings > Files' own (STK-4074)",
    ("lifecycle.yml", "ship"): "a ship's states, which Mandately moves itself and no screen holds yet",
    ("lifecycle.yml", "main"): "how the default branch's checks are read, which no screen holds yet",
    ("lifecycle.yml", "hold"): "the commands that lift a hold, which no screen holds yet",
    ("lifecycle.yml", "signature"): "the last line of what Mandately posts, which no screen holds yet",
    ("lifecycle.yml", "landing"): _OWN, ("lifecycle.yml", "waits"): _OWN, ("lifecycle.yml", "verdicts"): _OWN,
    ("lifecycle.yml", "plans"): "the work the plan tool files no plan on, which no screen holds yet",
    ("lifecycle.yml", "cracks"): "how long quiet work waits before it is a crack, which no screen holds yet",
    ("lifecycle.yml", "repeats"): "how often a finding comes back before a request is filed, which no screen holds yet",
    ("lifecycle.yml", "hosts"): "how host-session work is marked and taken, which no screen holds yet",
    ("lifecycle.yml", "learnings"): "the metadata key of the comments a close resolves, which no screen holds yet",
    ("lifecycle.yml", "test_command"): "the command your CI runs the tests with, which no screen holds yet",
    ("heals.yml", "heals"): "what Mandately fixes by itself about a finding, which no screen holds yet: the Overview's "
                            "system-health line shows the heals (STK-4538 item 7)",
    ("heals.yml", "commands"): "the commands of a team's own a heal may run, which no screen holds yet: each run is on "
                               "its finding's record (STK-4665)",
    ("heals.yml", "consents"): "what a person agreed to once, a held rules file's change no screen makes (STK-4665)",
    ("heals.yml", "digest_at"): "when the daily digest of the findings no heal fixed goes, which no screen holds yet "
                                "(STK-4538 item 7)",
}


def _files_only() -> dict[tuple[str, str], str]:
    """The keys no screen draws as a field, each with why: they are changed in Files only (guard 5.4). `format` is the
    file's layout, which `mand upgrade` writes; the rest each screen names for the files it holds
    (`page.Screen.files_only`), and `UNHELD` those no screen names."""
    from mandately.core import schema as core_schema
    return {**{(name, "format"): "the file's layout, which `mand upgrade` writes" for name in core_schema.names()
               if "format" in ((core_schema.schema(name) or {}).get("properties") or {})},
            **UNHELD, **{k: why for s in page.found() for k, why in s.files_only.items()}}


FILES_ONLY = _files_only()


# --- the keys the loaders read (guards 5.3 and 5.16, STK-4076) -----------------------------------------------------
# `admin/reads.json`: each key a load read in some test (core.schema `READS`, gathered over the suite by
# tests/conftest.py and merged by scripts/schema_reads.py), by its place in its file's schema (`canonical`). It sits
# beside admin/schemas/, which holds the rules files' schemas alone (core.schema `names`). A key a schema names that
# neither it nor a key below it is in is read by no loader yet (`loader_reads`): a draft that sets one is refused
# (`_unread`), and guard 5.3 names each. A node that says `x-page` (with why) is read by the page alone, as Files-only
# keys are.
READS_FILE = Path(__file__).resolve().parent.parent / "admin" / "reads.json"
READS_REBUILD = ("MAND_READS_OUT=<folder> python3 -m pytest tests -q -m 'not pages' -n 6 --shard K/12, K from 1 to 12, "
                 "then python3 scripts/schema_reads.py <folder>")
ROW, ENTRY = "[]", "*"          # a row of a list or a table, a named entry of an open mapping (page.Field)
PAGE_ONLY = "x-page"
# The files whose settings go to an adapter whole (cli/local.py `build_adapter`, core.schema `plain`): a key inside a
# connection's setting is read with the setting, unnoted.
WHOLE = {"connections.yml": "a connection's setting goes to its adapter whole, so the keys inside it are read unnoted"}
_EXPANDED: dict[tuple[str, int], Any] = {}


def _expanded(name: str) -> dict | None:
    """core.schema `expanded`, kept while the file's schema is the same dict (a test that swaps one gets its own)."""
    from mandately.core import schema as core_schema
    key = (name, id(core_schema.schema(name)))
    if key not in _EXPANDED:
        _EXPANDED[key] = core_schema.expanded(name)
    return _EXPANDED[key]


def schema_kids(node: Any) -> dict[str, dict]:
    """The keys a schema node holds, each with its node (as cli/settings.py `_kids` walks them): a table's or a list's
    row as `[]`, a mapping's properties (its branches' too) and an open mapping's named entry as `*`. A list's one row
    written alone as a mapping (connections.yml `alerts` as one source) holds the row's keys, under `[]`."""
    if not isinstance(node, dict):
        return {}
    if node.get("x-map") and isinstance(node.get("items"), dict):
        return {ROW: node["items"]}
    out: dict[str, dict] = {}
    for b in [node, *(node.get("oneOf") or ()), *(node.get("anyOf") or ()), *(node.get("allOf") or ())]:
        if isinstance(b, dict) and isinstance(b.get("items"), dict) and ROW not in out:
            out[ROW] = b["items"]
        if isinstance(b, dict) and isinstance(b.get("additionalProperties"), dict) and ENTRY not in out:
            out[ENTRY] = b["additionalProperties"]
        if isinstance(b, dict):
            out.update({k: v for k, v in (b.get("properties") or {}).items() if k not in out})
    row, own = set((out.get(ROW) or {}).get("properties") or {}), node.get("properties") or {}
    return {k: v for k, v in out.items() if k in (ROW, ENTRY) or k in own or k not in row}


def _table_columns(node: Any) -> tuple[str, ...]:
    """A table's name and value columns (`x-map`, `x-map-value`), which its rows hold as their key and their value."""
    return tuple(c for c in (node.get("x-map"), node.get("x-map-value")) if c) if isinstance(node, dict) else ()


def canonical(name: str, path) -> tuple[str, ...]:
    """A key of the file `name`, as a load reads it (`request.states.building.owner`) or a screen names it
    (`board.steps.*`), by its place in the schema: `request.states.[].owner`. A table's row with a value column is its
    value (`words.expedite.class` is `words.[].value.class`). Past what the schema names, the key stays as written."""
    node, out, path = _expanded(name), [], [str(p) for p in path]
    for i, step in enumerate(path):
        ks = schema_kids(node)
        if step in ks and step not in (ROW, ENTRY):
            out.append(step)
            node = ks[step]
        elif isinstance(node, dict) and node.get("x-map") and ROW in ks:      # a table's row, by its name or as `[]`
            table, node = node, ks[ROW]
            out.append(ROW)
            if step != ROW and table.get("x-map-value") and i + 1 < len(path):    # the file holds the row as its value
                out.append(table["x-map-value"])
                node = schema_kids(node).get(table["x-map-value"])
        elif ROW in ks and (step == ROW or step.isdigit()):
            out.append(ROW)
            node = ks[ROW]
        elif ROW in ks and step in schema_kids(ks[ROW]):         # a list's one row written alone as a mapping
            out += [ROW, step]
            node = schema_kids(ks[ROW])[step]
        elif ENTRY in ks:
            out.append(ENTRY)
            node = ks[ENTRY]
        else:
            out.append(step)
            node = None
    return tuple(out)


@functools.cache
def loader_keys() -> dict[str, frozenset[tuple[str, ...]]]:
    """reads.json: {file: the keys a load read, each `canonical`}."""
    doc = json.loads(READS_FILE.read_text()) if READS_FILE.is_file() else {}
    return {name: frozenset(tuple(k) for k in keys) for name, keys in doc.items()}


def _shapes(name: str, key: tuple[str, ...]) -> list[tuple[str, ...]]:
    """A key (`canonical`) as each shape it passes through holds it: its path in the file, then its path in each
    definition of the schema it enters (`#state`, from `$ref: "#/definitions/state"`), the innermost last. A shape the
    schema says once is read once: a state's `limits` read under `request.states` is read under `change.states`."""
    from mandately.core import schema as core_schema
    root = core_schema.schema(name) or {}
    out, node = [list(key)], root
    for i, step in enumerate(key):
        resolved = core_schema._ref(node, root)
        branches = [resolved, *(core_schema._ref(b, root) for many in ("oneOf", "anyOf", "allOf")
                                for b in (resolved.get(many) or ()))]
        node = next((c for b in branches if isinstance(c := _schema_child(b, step), dict)), None)
        if not isinstance(node, dict):
            break
        if isinstance(node.get("$ref"), str) and node["$ref"].startswith("#/definitions/"):
            out.append([f"#{node['$ref'].rsplit('/', 1)[-1]}", *key[i + 1:]])
    return [tuple(p) for p in out]


def _schema_child(node: dict, step: str) -> Any:
    """The node one step reaches in a schema node as written: its row (`[]`), its named entry (`*`) or a property."""
    if step == ROW:
        return node.get("items")
    return node.get("additionalProperties") if step == ENTRY else (node.get("properties") or {}).get(step)


@functools.cache
def _read_shapes(name: str, reads: frozenset) -> frozenset[tuple[str, ...]]:
    """Each shape the keys read pass through, and every key above one; a table's row read reads its name and value
    columns (`state`, the name of a row of `spend.states`, is the same key of a state of `main.states`)."""
    keys = set(reads)
    for k in reads:
        if k and k[-1] == ROW:
            node = _expanded(name)
            for step in k[:-1]:
                node = schema_kids(node).get(step)
            keys |= {(*k, c) for c in _table_columns(node)}
    return frozenset(s[:n] for k in keys for s in _shapes(name, k) for n in range(1, len(s) + 1))


def loader_reads(name: str, key, reads: dict | None = None) -> bool:
    """Whether a loader reads the key (`canonical`) of `name`: reads.json (or `reads`) holds it or a key below it, in
    the file or in a shape both pass through (`_shapes`); a table's row, its name and value columns and a list's plain
    items count as the table or the list; a node that says `x-page`, or one above it, is the page's. A file with no
    schema counts as read."""
    from mandately.core import schema as core_schema
    if core_schema.schema(name) is None:
        return True
    got = (loader_keys() if reads is None else reads).get(name, frozenset())
    key, node, nodes = tuple(key), _expanded(name), []
    for step in key:
        nodes.append(node)
        node = schema_kids(node).get(step)
    if any(isinstance(n, dict) and n.get(PAGE_ONLY) for n in [*nodes[1:], node]):
        return True
    while key and (key[-1] == ROW or (len(key) > 1 and key[-2] == ROW
                                      and key[-1] in _table_columns(nodes[len(key) - 2]))):
        key = key[:-1] if key[-1] == ROW else key[:-2]
    if name in WHOLE:                               # a connection's setting: `alerts.[].control`, `cloud.size`
        key = key[:3] if key[1:2] == (ROW,) else key[:2]
    return not key or _shapes(name, key)[-1] in _read_shapes(name, frozenset(got))


def keys_set(before: Any, after: Any, at: tuple[str, ...] = ()) -> list[tuple[str, ...]]:
    """The keys a change sets, each as its path in the file: those `after` holds with another value than `before`, to
    their ends (a list of rows row by row, by its place)."""
    if isinstance(after, dict):
        was = before if isinstance(before, dict) else {}
        return [k for key, v in after.items() if key not in was or was[key] != v
                for k in keys_set(was.get(key), v, (*at, str(key)))]
    if isinstance(after, list) and any(isinstance(x, dict) for x in after):
        was = before if isinstance(before, list) else []
        return [k for i, v in enumerate(after) for k in keys_set(was[i] if i < len(was) else None, v, (*at, str(i)))]
    return [at] if at else []


def _registered() -> tuple[tuple[page.Screen, page.Field], ...]:
    """Every screen's settings (`page.Screen.fields`), each a key its file's schema names, or a mistake, named."""
    from mandately.core import schema as core_schema
    out = []
    for s in page.found():
        for f in s.fields:
            if core_schema.at_path(schema_name(f.file), list(f.key)) is None:
                raise RuntimeError(f"{s.module} draws {f.file} {'.'.join(f.key)} as a field, a key the file's schema "
                                   "does not name")
            out.append((s, f))
    return tuple(out)


def _calls(kind: str) -> dict:
    """Each screen's calls of one kind (`get`, `post`; `page.Screen`), {path: function}: a path two screens answer is
    a mistake, named."""
    out: dict = {}
    for s in page.found():
        for path, call in getattr(s, kind).items():
            if path in out:
                raise RuntimeError(f"{s.module} answers {path}, which another screen answers")
            out[path] = call
    return out


GETS, POSTS = _calls("get"), _calls("post")


# --- the folder ----------------------------------------------------------------------------------------------------
def rel(path: str) -> str:
    """A rules file's path inside .mandately/, checked: `lifecycle.yml` or `roles/builder.md`, never anything else."""
    path = path if isinstance(path, str) else ""
    parts = path.split("/")
    ok = (len(parts) == 1 or (len(parts) == 2 and parts[0] in FOLDERS)) and all(PART.fullmatch(p) for p in parts)
    if not ok or not path.endswith(TEXT) or ".." in path:
        raise Refused(f"{path or 'That path'} is no rules file. A rules file is a .yml or .md file in .mandately/, "
                      f"or a .md file in its roles/ or agents/ folder.")
    return path


def files(folder: Path) -> list[str]:
    """Every rules file in the folder, as paths inside it, sorted: the top level first, then each subfolder."""
    if not folder.is_dir():
        return []
    out = [p.name for p in folder.iterdir() if p.is_file() and p.suffix in TEXT]
    for sub in FOLDERS:
        if (folder / sub).is_dir():
            out += [f"{sub}/{p.name}" for p in (folder / sub).iterdir() if p.is_file() and p.suffix in TEXT]
    return sorted(out, key=lambda p: (p.count("/"), p))


def pack_files() -> list[str]:
    return files(core_policy.DEFAULT_PACK)


def pack_text(path: str) -> str | None:
    p = core_policy.DEFAULT_PACK / path
    return p.read_text() if p.is_file() else None


# The rules files the engine reads only when the folder holds one, and no pack ships: each is listed, and its form
# starts it from nothing, so a team adds one on the page (STK-3325). connections.yml is mand init's, and selection.yml
# is added as text (docs/workspace-management/the-app.md): every table of it is required, so a form started from nothing would fill them all.
ADDABLE = ("routing.yml", "ship.yml", "zones.yml", "keys.yml")


# The rules files with no schema in admin/schemas/, each with why (guard 5.2): every other file a loader reads has one.
NO_SCHEMA = {
    "notify.yml": "a copy of connections.yml's `notify` section kept beside the rules, to be pasted in: no loader "
                  "reads it, because the watch reads that section in connections.yml, whose schema holds it",
}


# --- nothing hidden in commands (guards 5.7 and 5.8, STK-4490) ------------------------------------------------------
# Every `mand` verb (cli/__init__.py `HOMES`: VERBS, and `check`, which the hooks of earlier versions run) and every
# board word (core/commands.py `COMMANDS` and core/control.py's levers): the screen whose own `SCREEN` declares it
# (`page.Screen.verbs`, `words`, with the view that holds it), or `terminal-only:` / `board-only:` and why. A verb's
# part is `<verb> <part>`, a word's form `<word> <form>`, each in place of the whole or beside it. A later item that
# moves one to a screen says so here and makes its screen declare it. Literals only: scripts/build_web.py reads both
# without importing the package, for the app's docs page's "What stays in the terminal" and "What stays on the board".
VERB_SCREENS = {
    "init": "terminal-only: it writes your first rules before any stack exists, and they change on their screens "
            "since, each change a pull request",
    "ready": "settings",
    "start": "terminal-only: it makes or moves the stack and the files this page is served from, before or beneath it",
    "up": "terminal-only: it makes or moves the stack and the files this page is served from, before or beneath it; Setup check shows each of its services",
    "baseline": "terminal-only: it measures your team's history once, before the watch starts, as the schedule's "
                "job; Reports reads the result, when it was measured and over what window",
    "watch": "terminal-only: the stack runs it as a daemon, and the page reads what it records",
    "page": "terminal-only: the stack runs it as a service, and it is the page itself",
    "report": "reports",
    "ledger": "settings",
    "ledger --kind": "record",
    "headline": "reports",
    "health": "overview",
    "dashboards": "terminal-only: it is a service of the stack, beneath this page, which writes your Grafana's "
                  "database; Setup check shows its last write",
    "brief": "issue",
    "runner check": "runner",
    "runner steps": "inbox",
    "look": "look",
    "runner start": "terminal-only: it runs on the runner's machine, with its keys, so Runner shows the jobs it took "
                    "and its refusals, and starts nothing",
    "runner queue": "terminal-only: it runs on the runner's machine, with its keys, so Runner shows the queue that "
                    "waits for it, and queues nothing",
    "wake": "terminal-only: Claude Code's hook runs it on the machine that runs your agents, where it is installed",
    "wake install": "terminal-only: it writes the hook into Claude Code's settings on the machine that runs your "
                    "agents, beneath this page; Setup check shows whether it is there",
    "wake check": "settings",
    "mcp": "terminal-only: your agents' runtime starts it for each run, as their MCP server, beneath this page; "
           "Setup check shows whether each agent has it",
    "agents": "agents",
    "skills": "agents",
    "retention": "record",
    "retention --apply": "record",
    "export": "record",
    "verify": "terminal-only: it checks an export on the auditor's machine, where the stack is not, against your "
              "published key; Record's Export tab names it",
    "leaks": "record",
    "training": "record",
    "replay": "terminal-only: it runs where the stack is not, over an export of your ledger",
    "explain": "terminal-only: it is an agent's own record, made from its session",
    "departure": "terminal-only: the schedule runs it as a job, which Loops shows",
    "preflight": "terminal-only: the schedule runs it as a job on your own machine, which Loops shows",
    "notice": "terminal-only: it is a script's own record, what your script must tell a person",
    "defaults": "terminal-only: the schedule runs it as a monthly job, which Loops shows",
    "inbox": "terminal-only: the schedule runs it as a job, which Loops shows; the Inbox is the page's own",
    "upgrade": "settings",
    "upgrade --apply": "terminal-only: it migrates the ledger and rewrites the rules this page is served from, on "
                       "your server; Upgrade shows what it changes",
    "adopt": "overview",
    "schedule": "terminal-only: it is the scheduler, which runs the jobs on this machine; Loops shows each job, runs "
                "one now and lists them as `mand schedule --list` does",
    "schedule --list": "loops",
    "admin": "terminal-only: it is the page",
    "check": "terminal-only: the hooks of earlier versions run it in a person's Claude Code session, as the hook runs "
             "`mand brief` now, after a compaction; the issue page shows the same brief",
}
WORD_CONTROLS = {
    "release": "issue",
    "go": "issue",
    "hold": "issue",
    "ship": "issue",
    "rollback": "ships",
    "rollforward": "ships",
    "repin": "ships",
    "appetite": "inbox",
    "draft": "issue",
    "class": "issue",
    "widen": "pulls",
    "watch": "overview",
    "rules on": "overview",
    "adopt": "board-only: it is the owner's word on the control issue, as Overview's Adoption says",
    "shift": "overview",
    "shift end": "overview",
    "pause": "overview",
    "pause until": "overview",
    "stop": "overview",
    "resume": "overview",
    "capacity": "overview",
    "autogo": "overview",
    "autoship": "overview",
    "split": "overview",
    "autorelease": "overview",
    "pot": "overview",
    "project": "inbox",
    "debt": "inbox",
}
TERMINAL_ONLY, BOARD_ONLY = "terminal-only:", "board-only:"


def not_placed(names: list[str], mapped: dict[str, str], declared: str, reason: str) -> list[str]:
    """Guards 5.7 and 5.8: each of `names` (the verbs, or the words) `mapped` (VERB_SCREENS, WORD_CONTROLS) gives
    neither a screen nor a `reason` (`terminal-only:`, `board-only:`) with its why; a screen it names whose `declared`
    (`verbs`, `words`) lacks it, or holds it at a view the screen has not; a reason for one a screen declares; and a
    name in either that is no verb or word, or no part of one. Each named, `[]` when every one has its place."""
    screens = {s.name: s for s in page.found()}
    holders = {n: [s for s in screens.values() if n in getattr(s, declared)] for n in mapped}
    known = lambda n: n in names or any(n.startswith(f"{w} ") for w in names)       # noqa: E731
    out = [f"{n}: neither a screen nor {reason} and why" for n in names
           if n not in mapped and not any(k.startswith(f"{n} ") for k in mapped)]
    out += [f"{n}: mapped, and it is no verb or word, nor a part of one" for n in mapped if not known(n)]
    for s in screens.values():
        for n, view in getattr(s, declared).items():
            if not known(n):
                out.append(f"{n}: {s.module} declares it, and it is no verb or word, nor a part of one")
            elif view not in (*s.views, *s.paths):
                out.append(f"{n}: {s.module} holds it at {view}, which is none of its views")
            elif n not in mapped:
                out.append(f"{n}: {s.module} declares it, and the map lacks it")
    for n, place in mapped.items():
        if place.startswith(reason):
            if not place[len(reason):].strip():
                out.append(f"{n}: {reason} with no why")
            out += [f"{n}: {reason}, and {s.module} declares it" for s in holders[n]]
        elif place not in screens:
            out.append(f"{n}: the map names the screen {place}, and there is none")
        elif n not in getattr(screens[place], declared):
            out.append(f"{n}: the map names the screen {place}, and {screens[place].module} does not declare it")
    return out


def base_text(path: str) -> str | None:
    """What a change to a file the folder lacks starts from: the pack's file, or nothing for one it may add."""
    theirs = pack_text(path)
    return "" if theirs is None and path in ADDABLE else theirs


def digest(text: str | None) -> str | None:
    return None if text is None else hashlib.sha256(text.encode()).hexdigest()


# The list: the functions the rules serve, in the docs' order (docs/workspace-management/how-rules-work.md), and in each the capabilities a team
# sets, named for what they decide rather than for the file that keeps them. Roles and Agents are one capability each,
# kept in one file per role or agent; every other capability is kept in one file.
SECTIONS: tuple[tuple[str, tuple[tuple[str, str], ...]], ...] = (
    ("Who decides", (("people.yml", "People and rights"), ("classes.yml", "Impact classes"),
                     ("sensitive.yml", "The owner's paths"))),
    ("How work moves", (("lifecycle.yml", "Lifecycle"), ("playbooks.yml", "Playbooks"),
                        ("selection.yml", "What starts next"), ("routing.yml", "Routing"), ("ship.yml", "The ship path"),
                        ("shift.yml", "The shift"), ("schedule.yml", "Schedule"))),
    ("Who does the work", ((core_roles.DIR, "Roles"), (core_agents.DIR, "Agents"))),
    ("Connections and costs", (("connections.yml", "Connections"), ("zones.yml", "Zones"), ("keys.yml", "Keys"),
                               ("prices.yml", "Prices"), ("guides.yml", "Guides"))),
    ("Other", ()),
)
NAMED = {f: (i, j, title) for i, (_, rows) in enumerate(SECTIONS) for j, (f, title) in enumerate(rows)}
SECTION_OF = {name: i for i, (name, _) in enumerate(SECTIONS)}


def capability(path: str) -> str:
    """The capability a file keeps: its folder for a role or an agent, else the file itself."""
    return path.split("/", 1)[0] if "/" in path else path


def place(path: str, text: str | None) -> tuple[int, int, str]:
    """Where the file sits in the list: its section's index, its capability's place in the section and its title (a
    role or agent by its own `name:`)."""
    cap = capability(path)
    if cap == path and path in NAMED:
        return NAMED[path]
    if cap != path and cap in NAMED:
        section, order, _ = NAMED[cap]
        name = (summary(path, text or "").get("front") or {}).get("name")
        return section, order, name.strip() if isinstance(name, str) and name.strip() else path.rsplit("/", 1)[-1][:-3]
    return SECTION_OF["Other"], 0, path.rsplit(".", 1)[0]


def rules_docs() -> dict[str, str]:
    """Each file `RULES_DOCS` names with its page's whole address, as /api/session gives the app."""
    return {name: DOCS + page for name, page in RULES_DOCS.items()}


_DOCS_AT = [(re.compile("^" + re.sub(r"<[^>]+>", ".+", re.escape(name)) + "$"), page)
            for name, page in RULES_DOCS.items()]


def docs(path: str) -> str | None:
    """A rules file's docs page (`RULES_DOCS`), by its path in `.mandately/` or a pack's folder (a skill's from the
    repository's root), or None for a file with none: the app's `docsOf` (ui/src/kit/link.tsx) reads them alike."""
    path = re.sub(r"^(\.mandately|packs/[^/]+)/", "", path)
    return next((DOCS + page for at, page in _DOCS_AT if at.match(path)), None)


def schema(path: str) -> dict | None:
    """The form's schema for a rules file: its own (`lifecycle.yml.json`), or the one for every role or agent file."""
    from mandately.core import schema as core_schema
    return core_schema.expanded(schema_name(path))


DAY = re.compile(r"\d{4}-\d{2}-\d{2}")


def value_at(text: str, key: list) -> Any:
    """The value at `key` in a YAML text, or None; a row of a list by its place (`phases.0`)."""
    try:
        doc = yaml_load(text)
        for k in key:
            doc = doc[int(k)] if isinstance(doc, list) and str(k).isdigit() else doc[k]
        return doc
    except (yaml.YAMLError, KeyError, TypeError, IndexError):
        return None


def schema_name(path: str) -> str:
    """The schema a rules file is held to: its own (`lifecycle.yml`), or the one for every role, agent or skill file
    (a skill's SKILL.md, `skills/<name>/SKILL.md`: its front matter, STK-4071)."""
    if path.rsplit("/", 1)[-1] == core_skills.MAIN:
        return SKILL_SCHEMA
    return {core_roles.DIR: "role.md", core_agents.DIR: "agent.md"}.get(capability(path), path)


SKILL_SCHEMA = "skill.md"
# The file a screen's field names for every role, agent or skill file (page.Field `file`, cli/agents.py `ROLE`, ...),
# by its schema: guard 5.4 and Settings > Files read a front matter key's field through it.
KIND_FILES = {"role.md": "roles/<role>.md", "agent.md": "agents/<agent>.md", SKILL_SCHEMA: "skills/<name>/SKILL.md"}
SKILL_FILE = re.compile(r"^(?P<folder>(?:%s)/(?P<name>[a-z0-9]+(?:-[a-z0-9]+)*))/%s$"
                        % ("|".join(re.escape(d) for d in core_skills.DIRS), re.escape(core_skills.MAIN)))


def skill_at(path: object) -> tuple[str, str] | None:
    """(the skill's name, its folder) for a skill's SKILL.md as the page names it, `skills/testing/SKILL.md` or
    `.claude/skills/testing/SKILL.md` (core.skills `DIRS`); None for any other path."""
    m = SKILL_FILE.match(path) if isinstance(path, str) else None
    return (m["name"], m["folder"]) if m else None


def dated(value: Any, was: Any, name: str = "", key: tuple = ()) -> Any:
    """The page sends a date as its text (`2026-11-03`): where the schema of `name` takes a date at `key` (core.schema
    `takes_date`), a whole day goes back as a date, so the file writes it unquoted, as YAML reads a date. Anywhere else
    it stays text, quoted where YAML would read it as a date, so the file passes its own check. A file without a schema
    keeps a date where it held one."""
    if isinstance(value, dict):
        return {k: dated(v, was.get(k) if isinstance(was, dict) else None, name, (*key, str(k))) for k, v in value.items()}
    if isinstance(value, list):
        return [dated(v, was[i] if isinstance(was, list) and i < len(was) else None, name, (*key, str(i)))
                for i, v in enumerate(value)]
    if isinstance(value, str) and DAY.fullmatch(value):
        from mandately.core import schema as core_schema
        if core_schema.schema(name) is None:
            date = isinstance(was, datetime.date)
        else:
            date = core_schema.takes_date(core_schema.at_path(name, list(key)))
        if date:
            try:
                return datetime.date.fromisoformat(value)
            except ValueError:
                return value
    return value


def split_md(text: str) -> tuple[str | None, str]:
    """A Markdown file's front matter (the YAML between its opening `---` lines, or None) and its body."""
    m = re.match(r"---\n(.*?\n)?---\n?(.*)", text, re.S)
    return ((m.group(1) or ""), m.group(2)) if m else (None, text)


def check_folder(folder: Path, path: str | None = None, text: str | None = None, delete: bool = False,
                 changes: dict[str, str | None] | None = None) -> str | None:
    """None when the folder, with `path` set to `text` (or deleted), or with every change in `changes` (a path and its
    new text, None to delete it), passes every loader `mand` uses; else the first mistake, in the loader's words. Runs
    on a copy: the folder itself is never touched."""
    changes = dict(changes or {})
    if path is not None:
        changes[path] = None if delete else (text or "")
    with tempfile.TemporaryDirectory(prefix="mand-admin-") as tmp:
        d = Path(tmp) / local.DIR
        if folder.is_dir():
            shutil.copytree(folder, d, ignore=shutil.ignore_patterns(".git"))
        else:
            d.mkdir()
        _write_changes(d, changes)
        return _load_problem(d)


def _write_changes(d: Path, changes: dict[str, str | None]) -> None:
    for p, t in changes.items():
        target = d / p
        if t is None:
            target.unlink(missing_ok=True)
        else:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(t)


def _load_problem(d: Path) -> str | None:
    """The first mistake any loader `mand` runs finds in the folder `d`: policy.load's files, and each file a module
    loads on its own (connections.yml, keys.yml, schedule.yml, zones.yml, guides.yml, standards.yml, the roles and
    agents), so the page saves only what `mand` loads. One more is the page's own: an owner people.yml also lists as an
    agent's account, which the loader lets stand."""
    from mandately.cli import init
    from mandately.core import schedule as core_schedule
    from mandately.core import standards as core_standards
    from mandately.evidence import rotation
    from mandately.runner import zones as runner_zones
    try:
        pol = core_policy.load(d)
        agent_owner = [n for n in pol.owner if n in pol.agents]
        if agent_owner:                     # the page's own check: core.policy `load` lets it stand (STK-4064)
            return (f"people.yml: owner names `{agent_owner[0]}`, which `agents` lists as an agent's account. The "
                    "owner is a person: an agent's word never counts as a person's")
        if (d / local.CONNECTIONS).is_file():
            local.load_connections(d)
        rotation.load(d, pol)
        core_schedule.load(d)
        runner_zones.load(d)
        if (d / init.GUIDES).is_file():
            init.load_guides(d)
        core_standards.load(d)
        core_roles.load(d)
        core_agents.load(core_roles.files(d / core_agents.DIR, core_agents.DIR))
        for name in files(d):
            if name.endswith((".yml", ".yaml")):
                yaml_load((d / name).read_text())
    except (core_policy.PolicyError, CliError) as e:
        return str(e).replace(f"{d}/", "")       # a loader that names its file by its path names the copy's
    except yaml.YAMLError as e:
        return f"not valid YAML ({e})"
    return None


# --- git -----------------------------------------------------------------------------------------------------------
def _git(root: Path, *args: str) -> str | None:
    try:
        out = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return out.stdout if out.returncode == 0 else None


def versions(root: Path, path: str, rev: str = "HEAD") -> list[dict]:
    """The commits up to `rev` that changed the file, newest first: sha, short sha, date, author and subject."""
    out = _git(root, "log", f"-n{MAX_VERSIONS}", "--format=%H%x1f%h%x1f%aI%x1f%an%x1f%s", rev, "--",
               f"{local.DIR}/{path}") or ""
    keys = ("sha", "short", "at", "author", "subject")
    return [dict(zip(keys, line.split("\x1f"))) for line in out.splitlines() if line.count("\x1f") == 4]


def at(root: Path, sha: str, path: str) -> str | None:
    """The file's text at a commit, or None when the commit does not hold it."""
    if not re.fullmatch(r"[0-9a-f]{7,40}|HEAD", sha):
        raise Refused(f"{sha} is no commit.")
    return _git(root, "show", f"{sha}:{local.DIR}/{path}")


def diff(before: str | None, after: str | None, a: str, b: str) -> list[str]:
    """The unified diff from `before` to `after`, three lines of context, as lines without their newlines."""
    return [line.rstrip("\n") for line in difflib.unified_diff((before or "").splitlines(True),
                                                               (after or "").splitlines(True), a, b, n=3)]


# --- what the page reads -------------------------------------------------------------------------------------------
def counts(folder: Path) -> dict[str, int]:
    """The menu's counts from the rules alone: each screen's that has one (`page.Screen.counts`)."""
    out: dict[str, int] = {}
    for s in page.found():
        if s.counts is not None:
            out.update(s.counts(folder))
    return out


def library_counts(folder: Path) -> dict[str, int]:
    """People, impact classes, models and connections, for the Company screens' menu counts (cli/company.py `counted`),
    from the folder's file or the default pack's, each read as core.policy reads a rules file. A file that does not
    read, or breaks its schema, counts none."""
    def doc(name: str) -> dict:
        mine = folder / name
        try:
            return core_policy.document(name, mine.read_text() if mine.is_file() else pack_text(name) or "")
        except core_policy.PolicyError:
            return {}

    def size(d: dict, key: str) -> int:
        return len(d[key]) if isinstance(d.get(key), dict) else 0

    pe = doc("people.yml")
    named = [*(pe.get("owner") or []), *(n for v in (pe.get("roles") or {}).values() for n in v or ())]
    conns = doc("connections.yml")
    out = {"lib:people": len({str(n) for n in named}), "lib:classes": size(doc("classes.yml"), "classes"),
           "lib:models": size(doc("prices.yml"), "models"),
           "lib:connections": sum(1 for k, v in conns.items() if k != "format" and isinstance(v, (dict, list)))}
    return out


def rules_mark(folder: Path) -> tuple:
    """What the rules files are now, cheaply (each file's name, size and time): what is read from the rules alone is
    read again only when it moves."""
    found = []
    for d in (folder, *(folder / f for f in FOLDERS)):
        try:
            found += [(e.path, e.stat().st_size, e.stat().st_mtime_ns) for e in os.scandir(d) if e.is_file()]
        except OSError:
            continue
    return tuple(sorted(found))


def summary(path: str, text: str) -> dict:
    """What the page draws above the text: the parsed YAML, or an .md file's front matter and its body."""
    if path.endswith(".md"):
        m = re.match(r"---\n(.*?)\n---\n?(.*)", text, re.S)
        try:
            front = yaml_load(m.group(1)) if m else None
        except yaml.YAMLError:
            front = None
        return {"kind": "markdown", "front": _plain(front) if isinstance(front, dict) else None,
                "body": m.group(2) if m else text}
    try:
        doc = yaml_load(text)
    except yaml.YAMLError as e:
        return {"kind": "error", "message": f"not valid YAML ({e})"}
    return {"kind": "yaml", "doc": _plain({} if doc is None and not text.strip() else doc)}   # a file not started: {}


# Each lifecycle block's states with their category (UI30, STK-3899), for Flows > Issues' Advanced: the kinds whose states
# close work, as core/policy.py `load` categorises them (tests/test_admin.py holds the two the same).
CLOSES = ("request", "build", "change", "run", "step")


def categories(text: str | None, theirs: str | None) -> dict[str, dict[str, dict]]:
    """lifecycle.yml's states by block, each with its category and where it comes from: the team's block, else the
    default pack's, as the page reads the states, categorised by core.policy `categorised`, the one place the default is
    said. A category the block's file sets names that file and the state's key; one it leaves out is Mandately's own
    default. A file that does not read leaves the default pack's blocks."""
    def doc(t: str | None) -> dict:
        try:
            d = yaml_load(t) if t else None
        except yaml.YAMLError:
            return {}
        return d if isinstance(d, dict) else {}

    mine, pack = doc(text), doc(theirs)
    out: dict[str, dict[str, dict]] = {}
    for kind in dict.fromkeys([*mine, *pack]):
        block, layer = (mine[kind], page.TEAM) if mine.get(kind) else (pack.get(kind), page.PACK)
        states = block.get("states") if isinstance(block, dict) else None
        if not isinstance(states, dict) or not all(v is None or isinstance(v, dict) for v in states.values()):
            continue
        status = block.get("board_status") if kind in ("request", "build") else None
        named = {str(k): v or {} for k, v in states.items()}
        cats = core_policy.categorised(named, status if isinstance(status, dict) else None, kind in CLOSES)
        out[str(kind)] = {}
        for name, spec in cats.items():
            key, given = f"{kind}.states.{name}.category", bool(named[name].get("category"))
            out[str(kind)][name] = {"category": spec["category"], "set": given, "rule": key,
                                    "from": {"layer": layer, "file": "lifecycle.yml", "key": key, "set": True} if given
                                    else {"layer": page.OWN_DEFAULT, "file": "core/policy.py", "key": "categorised",
                                          "set": False}}
    return out


def _plain(v):
    """YAML's values as JSON's: dates and other scalars as their text, and a key as the schema names it (a bare `on`,
    which YAML 1.1 reads as true, is `on`: core.schema `_key`)."""
    if isinstance(v, dict):
        from mandately.core import schema as core_schema
        return {core_schema.key_name(k): _plain(x) for k, x in v.items()}
    if isinstance(v, list):
        return [_plain(x) for x in v]
    return v if v is None or isinstance(v, (str, int, float, bool)) else str(v)


def _put(text: str, key: list, op: dict, name: str = "") -> str:
    """A set or put of one key in the file `name`. A key inside a mapping written on one line
    (`C: {name: x, merge: go}`) has no line of its own: the whole mapping is set with the key changed in it."""
    from mandately.cli import yamledit
    after = op.get("after") if isinstance(op.get("after"), str) else None
    try:
        return yamledit.put(text, tuple(key), dated(op.get("value"), value_at(text, key), name, tuple(key)), after=after)
    except yamledit.EditError:
        parent = value_at(text, key[:-1]) if len(key) > 1 else None
        if not isinstance(parent, dict):
            raise
        return yamledit.put(text, tuple(key[:-1]),
                            {**parent, key[-1]: dated(op.get("value"), parent.get(key[-1]), name, tuple(key))})


# --- a setting (UI21, UI30, STK-4063) -----------------------------------------------------------------------------
def control(name: str, key: list[str], node: dict | None) -> dict | None:
    """The field a key is drawn as, from its schema node: a number or a whole number with its least and most, a text
    with its pattern, a switch for true or false, a pick of its values, a date where the node takes one, a list of texts
    as chips, a table of `when / then / why` rows (`_rules`), a list of path patterns that may name their repository as rows of a repository and a path (`paths`,
    sensitive.yml's form, STK-3004), a list of rows as its columns, each row named by its title (`rows`), and a row of an
    `x-map` table, or of a list by its place (`smoke.0`), as its columns, an object among them as its own columns (a
    zone's `match`), as is a block whose every key a field draws. A value that is one of two shapes is the wider: a text
    or a list of texts is the list (a reaction's `then`), and a pick or a row whose column takes the same values is the
    row, written as that one value while it holds no other (`short`: a word and its command), and one of a set of names
    or a list (`_named_or_listed`) a pick. A text that may also be a number or true or false says which (`typed`: a
    service's target, a board field's value, a job's `day`), and the page writes it as one only where the file held one
    (shell.js `settingTyped`); a table of names each with one value (`x-map-value`: lifecycle.yml
    `fixes.metadata`) is its pairs, a name and a value a line (`pairs`). None where no field fits its shape: it is
    changed in Files."""
    from mandately.core import schema as core_schema
    if not isinstance(node, dict):
        return None
    if isinstance(node.get("enum"), list):
        return {"kind": "pick", "options": list(node["enum"])}
    if core_schema.takes_date(node):
        return {"kind": "date"}
    for many in ("oneOf", "anyOf"):
        if isinstance(node.get(many), list):
            return _either(name, key, [b for b in node[many] if isinstance(b, dict)])
    kinds = node.get("type") if isinstance(node.get("type"), list) else [node.get("type")]
    kinds = [k for k in kinds if k and k != "null"]
    if sorted(kinds) == ["array", "string"]:        # one word or a list of them (an exit word, what a phase produces)
        kinds = ["array"]                           # is the list, written as one
    if "string" in kinds and len(kinds) > 1 and set(kinds) <= {"string", "number", "integer", "boolean"}:
        return {"kind": "text", "pattern": node.get("pattern"), "min": node.get("minLength"),
                "max": node.get("maxLength"), "typed": True}
    kind = kinds[0] if len(kinds) == 1 else None
    if kind == "boolean":
        return {"kind": "switch"}
    if kind in ("integer", "number"):
        low, high = node.get("minimum"), node.get("maximum")
        above = node.get("exclusiveMinimum")
        if isinstance(above, (int, float)) and not isinstance(above, bool):
            low = above + 1 if kind == "integer" else above
        elif above is True and low is not None and kind == "integer":
            low += 1                                    # json-editor's `exclusiveMinimum: true` beside `minimum`
        return {"kind": kind, "min": low, "max": high}
    if kind == "string":
        return {"kind": "text", "pattern": node.get("pattern"), "min": node.get("minLength"),
                "max": node.get("maxLength")}
    if kind == "array":
        items = node.get("items") if isinstance(node.get("items"), dict) else {}
        rules = _rules(name, key, items)
        if rules is not None:
            return rules
        if items.get("type") == "string" and _names_repo(items.get("pattern")):
            return {"kind": "paths", "pattern": items.get("pattern")}
        if items.get("type") == "string" or isinstance(items.get("enum"), list):
            return {"kind": "chips", "options": list(items["enum"]) if isinstance(items.get("enum"), list) else None,
                    "pattern": items.get("pattern")}
        if items.get("type") == "object" and not node.get("x-map"):       # a list of rows: classes.yml `standing`
            columns = _columns(name, [*key, "0"], items, "[]")
            row = core_schema.at_path(name, [*key, "0"]) or items           # a row's title names it: "Check 2"
            return {"kind": "rows", "columns": columns, "row": str(row.get("title") or "Row")} if columns else None
        cols = items.get("properties") or {}
        if node.get("x-map") in cols and node.get("x-map-value") in cols:      # a name and its one value a line
            title = lambda c: str((cols[c] or {}).get("title") or c)  # noqa: E731
            return {"kind": "pairs", "name": title(node["x-map"]), "value": title(node["x-map-value"])}
        return None
    parent = core_schema.at_path(name, key[:-1]) if len(key) > 1 else None
    if kind == "object" and isinstance(parent, dict) and (parent.get("x-map") or
                                                          parent.get("type") == "array" and key[-1].isdigit()):
        columns = _columns(name, key, node, "*" if parent.get("x-map") else "[]", inner=bool(parent.get("x-map")))
        return {"kind": "row", "columns": columns} if columns else None
    if kind == "object" and node.get("properties") and not isinstance(node.get("additionalProperties"), dict):
        columns = _columns(name, key, node, inner=False)    # a block of a few values that go together (deploy.owed)
        return {"kind": "row", "columns": columns} if len(columns) == len(node["properties"]) else None
    return None


def _columns(name: str, key: list[str], node: dict, row: str | None = None, inner: bool = False) -> list[dict]:
    """The columns of a row at `key`: each of its keys a field draws, with Mandately's own default where the loader
    fills the column the row leaves out (cli/page.py `column_default`, by its path with the row as `row`: `*` for an
    `x-map` table's, `[]` for a list's; a block has none). With `inner` (an `x-map` table's row), an object among them
    is its own columns, one level down (a zone's `match`, STK-4065); any other row inside a row is left to Files."""
    from mandately.core import schema as core_schema
    columns = []
    for col, given in (node.get("properties") or {}).items():
        sub = core_schema.at_path(name, [*key, col]) or given
        drawn = control(name, [*key, col], sub)
        if inner and isinstance(sub, dict) and sub.get("properties") and (drawn is None or drawn["kind"] == "row"):
            nested = _columns(name, [*key, col], sub)
            drawn = {"kind": "row", "columns": nested} if nested else None
        elif drawn is not None and drawn["kind"] in ("row", "rows", "pairs", "rules"):     # a table inside a row: in Files
            drawn = None
        if drawn is not None:
            own = page.column_default(name, [*key[:-1], row, col]) if row else None
            columns.append({"key": col, "title": str((sub or {}).get("title") or col),
                            "help": str((sub or {}).get("description") or ""), **drawn,
                            **({"default": own} if own else {})})
    return columns


def _either(name: str, key: list[str], branches: list[dict]) -> dict | None:
    """A value of one of two shapes, drawn as the wider (`control`): a text or a list of texts is the list (ship.yml
    `deploy.steps` `is`, a reaction's `then`), a pick or a row whose column takes the same values is the row, `short`
    naming that column (lifecycle.yml `words`), and a text or a list of rows the rows, the text being one row of its
    first column alone (`text_is`: connections.yml a repository's one deploy workflow is its `workflow`), which the
    screen draws as that row and writes back as the text while the list is that one row of that one column; two sets of
    values are one pick of both (schedule.yml a job's `day`: a weekday or a day of the month, each branch with its own
    refusal, STK-4156). None where neither holds the other."""
    drawn = [control(name, key, b) for b in branches]
    if len(drawn) != 2 or None in drawn:
        return None
    kinds = sorted(d["kind"] for d in drawn)
    if kinds == ["pick", "pick"]:
        return {"kind": "pick", "options": [*drawn[0]["options"], *drawn[1]["options"]]}
    if kinds in (["chips", "text"], ["paths", "text"]):
        return next(d for d in drawn if d["kind"] != "text")
    if kinds == ["pick", "row"]:
        pick, row = sorted(drawn, key=lambda d: d["kind"])
        short = next((c["key"] for c in row["columns"] if c["kind"] == "pick" and c["options"] == pick["options"]),
                     None)
        return {**row, "short": short} if short else None
    if kinds == ["rows", "text"]:
        rows = next(d for d in drawn if d["kind"] == "rows")
        return {**rows, "text_is": rows["columns"][0]["key"]}
    return _named_or_listed(branches)


def _named_or_listed(branches: list) -> dict | None:
    """A value that is one of a set of names or a list of its own (selection.yml a window's `days`: daily, weekdays,
    weekends, or a list of days, STK-4067), drawn as a pick of the names; a list the file holds stays its value, and is
    changed in Files. None where a name is also one item of the list."""
    named = [b for b in branches if isinstance(b, dict) and isinstance(b.get("enum"), list)]
    listed = [b for b in branches if isinstance(b, dict) and b.get("type") == "array"]
    if len(named) != 1 or len(listed) != 1 or len(branches) != 2:
        return None
    items = listed[0].get("items") if isinstance(listed[0].get("items"), dict) else {}
    one = lambda v: v in items["enum"] if isinstance(items.get("enum"), list) else (   # noqa: E731
        not items.get("pattern") or re.search(items["pattern"], str(v)) is not None)
    if any(one(v) for v in named[0]["enum"]):
        return None                     # a name is one item of the list (ship.yml smoke `when`): the list is the wider
    return {"kind": "pick", "options": list(named[0]["enum"])}


def _rules(name: str, key: list[str], items: dict) -> dict | None:
    """A table of `when / then / why` rows (core.selection `decide`'s one shape, STK-4067) as one field: the facts its
    `when` takes, each with its title (a `not` form is the field's to make), the pattern of the terms over an issue's
    metadata where it takes them too, its verdicts with their titles (none: a text, such as `train_file`'s project),
    whether its last row catches all, and the must-have rows' terms with why each is one (core.selection `LOCKED`,
    which `must_have_problem` holds a draft to) for a table of selection.yml the control plane keeps. None for any other
    list, and for another file's rows, which its own screen draws as a list of rows (shift.yml's triggers, STK-4068)."""
    props = items.get("properties") or {}
    if name != core_selection.FILE:     # another file's rows (shift.yml triggers) are its own screen's list of rows
        return None
    if items.get("type") != "object" or not {"when", "then", "why"} <= set(props) or set(props) - {"when", "then", "why", "until"}:
        return None                     # a row's `until` (core.ends, STK-4127) is kept, and changed in Files
    term = props["when"].get("items") or {}
    facts, terms = [], None
    for branch in term.get("anyOf") if isinstance(term.get("anyOf"), list) else [term]:
        if isinstance(branch.get("enum"), list):
            titles = (branch.get("options") or {}).get("enum_titles") or branch["enum"]
            facts += [[f, str(t)] for f, t in zip(branch["enum"], titles) if not str(f).startswith(core_selection.NOT)]
        elif branch.get("pattern"):
            terms = branch["pattern"]
    then = props["then"]
    titles = (then.get("options") or {}).get("enum_titles") or then.get("enum") or []
    held = name == core_selection.FILE and len(key) == 1 and key[0] in core_selection.TABLES
    return {"kind": "rules", "rule": f"{name} {'.'.join(key)}", "facts": facts, "terms": terms,
            "verdicts": [[v, str(t)] for v, t in zip(then.get("enum") or [], titles)],
            "then_says": str(then.get("description") or ""), "catch_all": not props["when"].get("minItems"),
            "locks": dict(core_selection.LOCKED) if held else {}}


def typed(node: dict, value: Any) -> Any:
    """A value as its key takes it: a list of one where the key takes a text or a list (a reaction's `then`) its one
    text. A text that may be a number is the page's to write (shell.js `settingTyped`)."""
    texts = any(isinstance(b, dict) and b.get("type") == "string" for b in node.get("anyOf") or node.get("oneOf") or ())
    if texts and isinstance(value, list) and len(value) == 1 and isinstance(value[0], str):
        return value[0]
    return value


def _fold(ops: list[dict], lists: dict[str, list]) -> list[dict]:
    """The changes under each list block of `lists` made on its rows, by their place (`writes.6.why`), and the block
    put once with them, its other rows and their order kept (`Admin._from_pack`); the other changes as they are."""
    import copy
    rows = {b: copy.deepcopy(v) for b, v in lists.items()}
    rest = []
    for o in ops:
        b, key = str(o["key"][0]), [str(k) for k in o["key"][1:]]
        if b not in rows:
            rest.append(o)
            continue
        if not key:                     # the whole block: its new rows, or none
            rows[b] = o.get("value") if o.get("op") != "remove" else []
            continue
        node = rows[b]
        for k in key[:-1]:
            node = node[int(k)] if isinstance(node, list) else node.setdefault(k, {})
        last = int(key[-1]) if isinstance(node, list) else key[-1]
        if o.get("op") == "remove":
            del node[last]
        elif isinstance(node, list) and last == len(node):
            node.append(o.get("value"))
        else:
            node[last] = o.get("value")
    return [*({"op": "put", "key": [b], "value": v} for b, v in rows.items()), *rest]


def _names_repo(pattern: str | None) -> bool:
    """Does a path pattern's text take a repository's name and a colon before the path, as well as a path alone
    (sensitive.yml's `api:alembic/*` beside `infra/*`, STK-3004), the colon being the repository's mark only (a
    pattern that takes any text, such as keys.reads `files`, names none)?"""
    try:
        return bool(pattern) and all(re.search(pattern, p) for p in ("api:alembic/*", "alembic/*")) \
            and not re.search(pattern, "api:alembic:*")
    except re.error:
        return False


def key_of(key: Any) -> list[str]:
    """A setting's key as the page sends it: its parts as a list (in an address, as JSON), or a text with dots
    (cli/page.py `path_of`)."""
    if isinstance(key, str) and key.startswith("["):
        try:
            key = json.loads(key)
        except ValueError:
            key = None
    parts = list(page.path_of(key)) if isinstance(key, (str, list)) else []
    if not parts or not all(isinstance(k, str) and k for k in parts) or (isinstance(key, list) and
                                                                       not all(isinstance(k, str) for k in key)):
        raise Refused("A setting names its key, as a list of names or a text with dots.")
    return parts


def known(name: str, key: Any) -> tuple[list[str], dict]:
    """The key and its schema node; refused where the file's schema does not name it (guard 5.3's seam), naming the
    file and the path, as a load would."""
    from mandately.core import schema as core_schema
    parts = key_of(key)
    if core_schema.schema(schema_name(name)) is None:
        raise Refused(f"{name} has no schema, so no screen draws a field of it: change it in Files.",
                      HTTPStatus.NOT_FOUND)
    node = core_schema.at_path(schema_name(name), parts)
    if node is None:
        raise Refused(f"{name}: {'.'.join(parts)} is no key of {name}, so there is no field for it.",
                      HTTPStatus.NOT_FOUND)
    return parts, node


def layer_line(name: str, at: str, found: dict) -> str:
    """Where a setting's value comes from, in one line (UI30): the team's file, the default pack's, Mandately's own
    default by its file and constant, or not set."""
    if found["counts"] == page.TEAM:
        return f"team · {name} · {at} · this one counts"
    if found["counts"] == page.PACK:
        return f"the default pack · packs/default/{name} · {at}"
    own = found["own_default"]
    return f"{page.OWN_DEFAULT} · {own['file']} · {own['key']}" if own else "not set"


def missing_says(path: str, in_folder: bool) -> str | None:
    """What a change to a file the folder lacks does, in words: it writes the default pack's file with the change."""
    if in_folder:
        return None
    if pack_text(path) is None:
        return f"Your folder has no {path}: this adds it with your change."
    return f"Your folder has no {path}: this writes the default pack's with your change."


def changed_lines(before: str | None, after: str | None) -> list[str]:
    """The lines a change takes out and puts in, with no context: a setting's one-line diff. A change that only moves
    one block of lines (a table's row moved up or down) is that block once, under a line saying the move (`moved`)."""
    a, b = (before or "").splitlines(True), (after or "").splitlines(True)
    return moved(a, b) or [line.rstrip("\n") for line in difflib.unified_diff(a, b, n=0)
                           if not line.startswith(("---", "+++", "@@"))]


def moved(a: list[str], b: list[str]) -> list[str] | None:
    """Lines `b` as lines `a` with one block of them moved, said once: a header (`@@ moves down 2 lines @@`, drawn
    muted as a diff's hunk line is) and the block's lines as they stand; difflib's lines take it out and put it in again,
    which read as two changes (STK-4144). Two blocks of one size swapped are said as the sentence over the diff says
    them (ui/src/lib/setting-words.ts `rulesSays`): the earlier one moves down. None for any other change."""
    ops = [o for o in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes() if o[0] != "equal"]
    if len(ops) != 2 or sorted(o[0] for o in ops) != ["delete", "insert"]:
        return None
    (first, i1, i2, j1, j2), (_, k1, k2, l1, l2) = ops
    block, again = (b[j1:j2], a[k1:k2]) if first == "insert" else (a[i1:i2], b[l1:l2])
    if block != again:
        return None
    up = first == "insert"
    passed = a[i1:k1] if up else a[i2:k1]           # the lines it moves past
    if up and len(passed) == len(block):
        block, passed, up = passed, block, False
    n = len(passed)
    return [f"@@ moves {'up' if up else 'down'} {n} line{'' if n == 1 else 's'} @@", *(" " + x.rstrip("\n") for x in block)]


def _remove(text: str, key: list) -> str:
    """A remove of one key. A key inside a mapping written on one line (`claude-opus-5-5: {input: 4, ...}`) has no line
    of its own: the whole mapping is set without it, as `_put` sets one with a key changed."""
    from mandately.cli import yamledit
    try:
        return yamledit.remove(text, tuple(key))
    except yamledit.EditError:
        parent = value_at(text, key[:-1]) if len(key) > 1 else None
        if not isinstance(parent, dict) or key[-1] not in parent:
            raise
        return yamledit.put(text, tuple(key[:-1]), {k: v for k, v in parent.items() if k != key[-1]})


def edited(path: str, text: str, ops: list, body: Any = None) -> str:
    """A file's text with `ops` made on it, each {op: set | put | rename | remove, key: [..], value, after, to}, on its
    text so its comments and layout stay; a Markdown file's on its front matter, and `body` (a text) replacing what
    follows it. Refused, naming the file, where a change does not fit it."""
    from mandately.cli import yamledit
    md = path.endswith(".md")
    front, rest = split_md(text) if md else (None, text)
    out = (front or "") if md else text
    for op in ops:
        key = op.get("key") if isinstance(op, dict) else None
        if not isinstance(key, list) or not key or not all(isinstance(k, str) and k for k in key):
            raise Refused("Each change names its key, as a list of names.")
        try:
            if op.get("op") == "remove":
                out = _remove(out, key)
            elif op.get("op") == "rename":
                out = yamledit.rename(out, tuple(key), op.get("to"))
            elif op.get("op") in ("set", "put"):
                out = _put(out, key, op, schema_name(path))
            else:
                raise Refused(f"{op.get('op')} is no change this page makes: set, put, rename or remove.")
        except yamledit.EditError as e:
            raise Refused(f"Nothing was changed. {path}: {e}", HTTPStatus.UNPROCESSABLE_ENTITY) from e
    if md:
        out = (f"---\n{out}---\n" if front is not None else "") + (body if isinstance(body, str) else rest)
    return out


class Admin:
    """The folder the page works on, and every call its API answers."""

    def __init__(self, root: Path, folder: Path | None = None, rev: str = "HEAD"):
        self.root = root
        self.folder = folder or root / local.DIR      # the stack's page: its own copy of the rules merged on main
        self.rev = rev                                # whose history the versions come from: origin's main in the stack
        self.git = _git(root, "rev-parse", "--is-inside-work-tree") is not None
        self._skills_read: tuple[str, dict] | None = None     # main's skills, by the commit they were read at
        self._state: tuple[tuple, dict] | None = None          # `state()`, with what it was read from

    def changed(self) -> set[str] | None:
        """The rules files that differ from the last commit, untracked ones included; None outside git."""
        if not self.git:
            return None
        out = _git(self.root, "status", "--porcelain=v1", "-z", "--untracked-files=all", "--", local.DIR) or ""
        prefix = f"{local.DIR}/"
        return {e[3:][len(prefix):] for e in out.split("\0") if len(e) > 3 and e[3:].startswith(prefix)}

    def state(self) -> dict:
        """Every file in the list, in its section and order: the folder's own, and the pack's files it lacks. Read
        again only when the folder's files, the uncommitted ones or the branch moved: it reads every file, checks the
        whole folder and counts the Library, 1.9 s on the stack's rules (STK-4288), and the rules move a few times a
        day. A copy, so no caller changes what the next one reads."""
        changed = self.changed()
        branch = ((_git(self.root, "rev-parse", "--abbrev-ref", "HEAD") or "").strip() or None) if self.git else None
        key = (rules_mark(self.folder), None if changed is None else frozenset(changed), branch)
        if self._state is None or self._state[0] != key:
            self._state = (key, self._read_state(changed, branch))
        return copy.deepcopy(self._state[1])

    def _read_state(self, changed: set[str] | None, branch: str | None) -> dict:
        team, pack = files(self.folder), pack_files()
        rows = []
        lacked = [p for p in pack if p not in team and p != "README.md"]
        for p in team + lacked + [p for p in ADDABLE if p not in team and p not in pack]:
            mine = p in team
            text = (self.folder / p).read_text() if mine else base_text(p)
            theirs = pack_text(p)
            section, order, title = place(p, text)
            front = summary(p, text or "").get("front") or {} if p.endswith(".md") else {}
            rows.append({"path": p, "title": title, "section": SECTIONS[section][0], "capability": capability(p),
                         "does": front.get("does") if isinstance(front.get("does"), str) else None, "in_folder": mine,
                         "front": front or None,
                         "in_pack": theirs is not None, "new": not mine and theirs is None,
                         "differs_from_pack": None if not mine or theirs is None else theirs != text,
                         "uncommitted": None if changed is None or not mine else p in changed, "docs": docs(p),
                         "_key": (section, order, title.lower(), p)})
        rows.sort(key=lambda r: r.pop("_key"))
        return {"root": str(self.root), "folder": str(self.folder), "has_folder": self.folder.is_dir(),
                "git": self.git, "branch": branch, "sections": [name for name, _ in SECTIONS],
                "capabilities": {cap: title for _, caps in SECTIONS for cap, title in caps},
                "files": rows, "check": check_folder(self.folder),
                "selection": {"tables": {n: {"facts": list(s["facts"]), "verdicts": list(s["verdicts"])} for n, s in core_selection.TABLES.items()},
                              "compared": list(core_selection.COMPARED), "order_keys": {k: list(v) for k, v in core_selection.ORDER_KEYS.items()},
                              "locked_facts": list(core_selection.LOCKED_FACTS), "locked_why": core_selection.LOCKED},
                "schedule": {"must": core_schedule.must_jobs(self.folder)}}

    def file(self, path: str) -> dict:
        path = rel(path)
        mine = self.folder / path
        text = mine.read_text() if mine.is_file() else None
        theirs = pack_text(path)
        if text is None and base_text(path) is None:
            raise Refused(f"{path} is neither in .mandately/ nor in the default pack.", HTTPStatus.NOT_FOUND)
        shown = text if text is not None else base_text(path)
        section, _, title = place(path, shown)
        return {"path": path, "title": title, "section": SECTIONS[section][0], "capability": capability(path),
                "docs": docs(path),
                "in_folder": text is not None, "new": text is None and theirs is None,
                "text": text, "hash": digest(text), "pack_text": theirs, "summary": summary(path, shown),
                "schema": schema(path),
                "schema_file": f"admin/schemas/{schema_name(path)}.json" if schema(path) is not None else None,
                "pack_doc": summary(path, theirs).get("doc") if theirs is not None and not path.endswith(".md") else None,
                "categories": categories(text, theirs) if path == "lifecycle.yml" else None,
                "pack_diff": diff(theirs, text, f"default pack/{path}", f".mandately/{path}")
                if text is not None and theirs is not None and text != theirs else [],
                "versions": versions(self.root, path, self.rev) if self.git else []}

    def version(self, path: str, sha: str) -> dict:
        """One version of the file, and its diff from the version before it and to the file on disk now."""
        path = rel(path)
        then = at(self.root, sha, path)
        if then is None:
            raise Refused(f"{path} is not in commit {sha[:7]}.", HTTPStatus.NOT_FOUND)
        before = (_git(self.root, "rev-parse", "--verify", "-q", f"{sha}^") or "").strip()
        parent = at(self.root, before, path) if before else None
        mine = self.folder / path
        now = mine.read_text() if mine.is_file() else None
        return {"path": path, "sha": sha, "text": then,
                "diff": diff(parent, then, f"{path} before {sha[:7]}", f"{path} at {sha[:7]}"),
                "to_now": diff(then, now, f"{path} at {sha[:7]}", f"{path} on disk")}

    def where(self, file: str, key: str) -> dict:
        """GET /api/where?file=&key=: one setting as the page draws it (shell.js `setting`): its title, help and field
        from the file's schema at the key's path (`control`), its value and where it comes from, each layer that holds
        the file with the company's named and empty until a second team (UI30), its docs page, the hash of the file
        as the page read it and, for a file the folder lacks, what a change does. A key the schema does not name is
        refused, naming the file and the path."""
        skill = skill_at(file)
        name = file if skill else rel(file)
        parts, node = known(name, key)
        at = ".".join(parts)
        text = self._skill_text(file) if skill else page.text_of(self.folder, name)
        found = page.origin(name, self._skill_layers(name, text) if skill else page.layers(self.folder, name), parts)
        company = {"layer": page.COMPANY, "file": None, "key": at, "set": False, "value": None, "counts": False}
        drawn = control(schema_name(name), parts, node)
        if drawn is not None and drawn["kind"] == "paths":      # the repositories a path may name: connections.yml's
            git = (page.yaml_of(page.text_of(self.folder, local.CONNECTIONS)) or {}).get("git")
            repos = git.get("repos") if isinstance(git, dict) else None
            drawn = {**drawn, "repos": [str(r) for r in repos] if isinstance(repos, list) else []}
        value = found["value"]
        if drawn is not None and drawn["kind"] == "chips" and isinstance(value, str):
            value = [value]                     # one text where a list may stand: the list of it (`typed` writes it back)
        return {"file": name, "key": parts, "at": at, "title": str(node.get("title") or parts[-1]),
                "help": str(node.get("description") or ""), "unset": node.get("x-unset"), "control": drawn,
                "value": value, "counts": found["counts"], "own_default": found["own_default"],
                "line": layer_line(name, at, found),
                "layers": [*(x for x in found["layers"] if x["layer"] == page.PACK), company,
                           *(x for x in found["layers"] if x["layer"] == page.TEAM)],      # the nearest last
                "rule": {"file": name, "key": at}, "docs": docs(name), "hash": digest(text),
                "in_folder": text is not None, "missing": None if skill else missing_says(name, text is not None)}

    def _skill_text(self, path: str) -> str | None:
        """A skill's SKILL.md as merged on main, None for a skill main lacks (a new one)."""
        name, folder = skill_at(path)
        try:
            found_name, found_folder, found = self._skill_files(name)
        except Refused as e:
            if e.status == HTTPStatus.NOT_FOUND:
                return None
            raise
        return found[core_skills.MAIN] if found_folder == folder else None

    @staticmethod
    def _skill_layers(path: str, text: str | None) -> dict:
        """Where a skill's value comes from (UI30): the team's skill on main, its front matter; no pack layer, since a
        pack's skill reaches the team only as a copy `mand init` writes (cli/init.py `load_role_skills`)."""
        return {"team": page.doc_of(path, text) or {}, "own": text is not None, "pack": None,
                "counts": page.TEAM if text is not None else None}

    def where_all(self, file: str, keys: str) -> dict:
        """GET /api/where?file=&keys=: several settings of one file in one read (`where` for each), as a screen that
        draws many fields reads them, each key as `where` takes it; `keys` is a JSON list."""
        try:
            wanted = json.loads(keys)
        except ValueError:
            wanted = None
        if not isinstance(wanted, list) or not wanted:
            raise Refused("A read of several settings names their keys, as a JSON list.")
        return {"where": [self.where(file, k) for k in wanted]}

    def setting(self, body: dict) -> dict:
        """POST /api/setting {file, key, value, hash} or {file, ops, hash}: the one change a setting makes, on the file
        as the page read it (refused when it changed since: its hash), set where the key is and put where it is not, a
        row's changed columns each on its own line, and `null` taking the key out (a row's column too, cleared or left
        out of its value); a screen that changes several lines
        of one file at once passes its `ops`, each key one its schema names. It answers the draft entry
        /api/pull-request opens, the lines it changes, what the check says of the folder with it, and, for a file the
        folder lacks, what it does in words. Nothing is written."""
        if skill_at(body.get("file")):
            return self._skill_setting(body)
        name = rel(body.get("file"))
        if isinstance(body.get("create"), str):         # a new file (New agent, New role): its whole text
            return self._made(name, body)
        if isinstance(body.get("body"), str):           # a role's or an agent's text below its front matter
            if not name.endswith(".md"):
                raise Refused(f"{name} has no text below a front matter: change its keys.")
            ops = []
        elif body.get("ops") is not None:
            ops = body["ops"]
            if not isinstance(ops, list) or not ops or not all(isinstance(o, dict) for o in ops):
                raise Refused("A setting's changes are a list of changes.")
            ops = [{**o, "key": known(name, o.get("key"))[0]} for o in ops]
        else:
            parts, node = known(name, body.get("key"))
            ops = self._ops(name, parts, typed(node, body.get("value")))
        ops = self._from_pack(name, ops)
        block = next((f"Your {name} has no {o['key'][0]} of its own: this writes the default pack's with your change."
                      for o in ops if o.get("op") == "put" and len(o["key"]) == 1
                      and o["key"][0] in self._pack_blocks(name)), None)
        entry = {"path": name, "hash": body.get("hash"), "ops": ops}
        if isinstance(body.get("body"), str):
            entry["body"] = body["body"]
        path, before, after = self._apply(entry) if ops or "body" in entry else (name, None, None)
        base = before if before is not None else base_text(name)
        if not (ops or "body" in entry) or after == base:
            return {"entry": entry, "lines": [], "changed": False, "ok": True, "problem": None, "missing": None}
        problem, walked = self._inspect({path: after})
        stuck = [w for w in walked if w["stuck"]]
        if problem is None and stuck:
            problem = f"A request of class {stuck[0]['class']} gets stuck at {stuck[0]['stuck']}: {stuck[0]['why']}."
        return {"entry": entry, "lines": changed_lines(base, after), "changed": True, "ok": problem is None,
                "problem": problem, "missing": missing_says(path, before is not None) or block}

    def _ops(self, name: str, key: list[str], value: Any, doc: dict | None = None) -> list[dict]:
        """The changes one value makes at `key`, read on the file as it is (the pack's where the folder has none), a
        block the loader reads whole from the pack where the file lacks it read as the pack's (`_from_pack`), or on
        `doc` (a skill's front matter as merged on main)."""
        if doc is None:
            mine = self.folder / name
            doc = page.doc_of(name, mine.read_text() if mine.is_file() else base_text(name)) or {}
            for block, held in self._pack_blocks(name).items():
                doc.setdefault(block, held)
        now, there = page.get(doc, key)
        if value is None:
            return [{"op": "remove", "key": key}] if there else []
        if isinstance(value, dict) and there and isinstance(now, dict):      # a row: each changed column alone
            return [*({"op": "set" if col in now else "put", "key": [*key, str(col)], "value": v}
                      for col, v in value.items() if v is not None and page.plain(now.get(col)) != v),
                    *({"op": "remove", "key": [*key, str(col)]}               # a column cleared, or left out
                      for col in now if value.get(str(col)) is None)]
        if not there:                   # a new key under a block the file lacks: the block, holding it (a first word)
            node = doc
            for i, part in enumerate(key[:-1]):
                if not isinstance(node, dict) or isinstance(node.get(part), list):
                    break                       # a row of a list past its end: a list's new row is the list's change
                if not isinstance(node.get(part), dict):
                    for outer in reversed(key[i + 1:]):
                        value = {outer: value}
                    return [{"op": "set" if isinstance(node, dict) and part in node else "put", "key": key[:i + 1],
                             "value": value}]
                node = node[part]
        return [{"op": "set" if there else "put", "key": key, "value": value}]

    def _made(self, name: str, body: dict) -> dict:
        """POST /api/setting {file, create}: a new role's or agent's file (New role, New agent, STK-4071), its whole
        text, checked with the folder as a setting is. The entry it answers opens through /api/pull-request; refused
        for a file of any other folder, or one the folder holds already. Nothing is written."""
        if capability(name) not in FOLDERS:
            raise Refused(f"{name} is no role's or agent's file: a new file here is one in {core_roles.DIR}/ or "
                          f"{core_agents.DIR}/.")
        if (self.folder / name).is_file():
            raise Refused(f"{name} is in .mandately/ already: change it in place.", HTTPStatus.CONFLICT)
        entry = {"path": name, "hash": None, "create": body["create"]}
        path, _, after = self._apply(entry)
        problem, walked = self._inspect({path: after})
        stuck = [w for w in walked if w["stuck"]]
        if problem is None and stuck:
            problem = f"A request of class {stuck[0]['class']} gets stuck at {stuck[0]['stuck']}: {stuck[0]['why']}."
        theirs = pack_text(path)
        return {"entry": entry, "lines": changed_lines(theirs, after), "changed": True, "ok": problem is None,
                "problem": problem, "missing": f"Your folder has no {path}: this adds it"
                + (", in place of the default pack's." if theirs is not None else ".")}

    def _skill_setting(self, body: dict) -> dict:
        """POST /api/setting on a skill's SKILL.md (STK-4071): one key of its front matter (`key` and `value`, or `ops`),
        its text below it (`body`), or a new skill's whole SKILL.md (`create`), made on the skill as merged on main and
        checked as `mand skills` reads it (core.skills `parse`, with the skill's other files). The entry it answers
        names the skill, and /api/pull-request opens it as a change of the skill's files. Nothing is written."""
        path = body["file"]
        name, folder = skill_at(path)
        before = self._skill_text(path)
        if isinstance(body.get("create"), str):
            if before is not None:
                raise Refused(f"{folder} is a skill on main already: change its text there.", HTTPStatus.CONFLICT)
            others, after = {}, body["create"]
        else:
            if before is None:
                raise Refused(f"{folder} is no skill on main. A skill is a folder in {core_skills.DIR}/ or "
                              f"{core_skills.DIRS[1]}/ with its {core_skills.MAIN}.", HTTPStatus.NOT_FOUND)
            if digest(before) != body.get("hash"):
                raise Refused(f"{folder}/{core_skills.MAIN} changed on main since this page read it. Discard your "
                              "change and open it again.", HTTPStatus.CONFLICT)
            others = {p: t for p, t in self._skill_files(name)[2].items() if p != core_skills.MAIN}
            if isinstance(body.get("body"), str):
                ops = []
            elif body.get("ops") is not None:
                ops = body["ops"]
                if not isinstance(ops, list) or not ops or not all(isinstance(o, dict) for o in ops):
                    raise Refused("A setting's changes are a list of changes.")
                ops = [{**o, "key": known(path, o.get("key"))[0]} for o in ops]
            else:
                ops = self._ops(path, known(path, body.get("key"))[0], body.get("value"), page.doc_of(path, before) or {})
            if split_md(before)[0] is None:
                raise Refused(f"{folder}/{core_skills.MAIN} has no block between two `---` lines to change: change "
                              "its text instead.", HTTPStatus.UNPROCESSABLE_ENTITY)
            after = edited(path, before, ops, body.get("body"))
        entry = {"skill": name, "folder": folder, "path": core_skills.MAIN, "hash": digest(before), "text": after,
                 **({"new": True} if before is None else {})}
        if after == before:
            return {"entry": entry, "lines": [], "changed": False, "ok": True, "problem": None, "missing": None}
        try:
            core_skills.parse(folder, {core_skills.MAIN: after.encode(), **{p: t.encode() for p, t in others.items()}})
            problem = None
        except core_policy.PolicyError as e:
            problem = str(e)
        return {"entry": entry, "lines": changed_lines(before, after), "changed": True, "ok": problem is None,
                "problem": problem, "missing": f"Main has no {folder}: this adds the skill." if before is None else None}

    def _pack_blocks(self, name: str) -> dict[str, Any]:
        """The blocks of `name` the loader reads whole from the default pack because the team's file lacks them
        (cli/page.py `PACK_KEYS`: lifecycle.yml's `change`, `incident`, `asks`), each as the pack writes it; none where
        the folder has no such file (a change then starts from the pack's whole file)."""
        mine = self.folder / name
        if not mine.is_file():
            return {}
        doc, pack = page.yaml_of(mine.read_text()) or {}, page.yaml_of(pack_text(name)) or {}
        return {b: pack[b] for b in page.PACK_KEYS.get(name, ()) if b not in doc and b in pack}

    def _from_pack(self, name: str, ops: list[dict]) -> list[dict]:
        """A change under a block the team's file lacks, which the loader reads whole from the default pack: the pack's
        block is written first, then the change in it, so the rest of the block still counts (a lifecycle.yml with
        only `change.states.open.timeout_h` would lose the pack's events)."""
        blocks = self._pack_blocks(name)
        first = [b for b in dict.fromkeys(str(o["key"][0]) for o in ops) if b in blocks]
        lists = [b for b in first if isinstance(blocks[b], list)]
        if lists:   # a list block (`writes`): its changes made on the pack's rows first, a row of it has no line yet
            ops, blocks = _fold(ops, {b: blocks[b] for b in lists}), {b: v for b, v in blocks.items() if b not in lists}
            first = [b for b in first if b not in lists]
        return [*({"op": "put", "key": [b], "value": blocks[b]} for b in first), *ops]

    def check(self, body: dict) -> dict:
        path = rel(body.get("path"))
        problem = self._refusal({path: None if body.get("delete") else (body.get("text") or "")})
        return {"ok": problem is None, "problem": problem}

    def edit(self, body: dict) -> dict:
        """A tool's changes to one YAML file, made on its text so its comments and layout stay: `ops` is a list of
        {op: set | put | rename | remove, key: [..], value, after, to}. Returns the lines that change and what the check says;
        with `save: true` it writes the file too, as `save` does (refused when the check fails or the file changed on
        disk since the page read it)."""
        from mandately.cli import yamledit
        path = rel(body.get("path"))
        md = path.endswith(".md")
        mine = self.folder / path
        now = mine.read_text() if mine.is_file() else base_text(path)
        if now is None:
            raise Refused(f"{path} is neither in .mandately/ nor in the default pack.", HTTPStatus.NOT_FOUND)
        if digest(mine.read_text() if mine.is_file() else None) != body.get("hash"):
            raise Refused(f"{path} changed on disk since this page opened it. Open it again to see the change, then "
                          f"make your edit there.", HTTPStatus.CONFLICT)
        ops = body.get("ops") or []
        new_body = body.get("body")
        if not isinstance(ops, list) or not (ops or (md and isinstance(new_body, str))):
            raise Refused("An edit sends its changes.")
        if md:                                  # the changes go to the front matter; `body` replaces the text below it
            front, rest = split_md(now)
            if front is None and ops:
                raise Refused(f"{path} has no front matter to change: change its text instead.")
            text = front or ""
        else:
            text = now
        for op in ops:
            key = op.get("key") if isinstance(op, dict) else None
            if not isinstance(key, list) or not key or not all(isinstance(k, str) and k for k in key):
                raise Refused("Each change names its key, as a list of names.")
            try:
                if op.get("op") == "remove":
                    text = _remove(text, key)
                elif op.get("op") == "rename":
                    text = yamledit.rename(text, tuple(key), op.get("to"))
                elif op.get("op") in ("set", "put"):
                    text = _put(text, key, op, schema_name(path))
                else:
                    raise Refused(f"{op.get('op')} is no change this page makes: set, put, rename or remove.")
            except yamledit.EditError as e:
                raise Refused(f"Nothing was changed. {path}: {e}", HTTPStatus.UNPROCESSABLE_ENTITY) from e
        if md:
            body_text = new_body if isinstance(new_body, str) else rest
            text = (f"---\n{text}---\n" if front is not None else "") + body_text
        problem = self._refusal({path: text})
        out = {"path": path, "text": text, "diff": diff(now, text, f".mandately/{path} now", f".mandately/{path} after"),
               "ok": problem is None, "problem": problem, "saved": False}
        if body.get("save"):
            if problem:
                raise Refused(f"Nothing was saved. {problem}", HTTPStatus.UNPROCESSABLE_ENTITY)
            self.save({"path": path, "text": text, "hash": body.get("hash")}, checked=True)
            out.update(saved=True, hash=digest(text))
        return out

    def _apply(self, entry: dict) -> tuple[str, str | None, str | None]:
        """One file of a draft: (path, its text now, its text after; None after for a delete). Refused when the file
        changed on disk since the page read it."""
        if not isinstance(entry, dict):
            raise Refused("Each file of a draft is an object.")
        path = rel(entry.get("path"))
        mine = self.folder / path
        on_disk = mine.read_text() if mine.is_file() else None
        if digest(on_disk) != entry.get("hash"):
            raise Refused(f"{path} changed on disk since this page read it. Discard the draft and open it again.",
                          HTTPStatus.CONFLICT)
        if entry.get("delete"):
            if on_disk is None:
                raise Refused(f"{path} is not in .mandately/.", HTTPStatus.NOT_FOUND)
            return path, on_disk, None
        if isinstance(entry.get("text"), str):          # a file's whole text, from the Library's Text tab (STK-3078)
            return path, on_disk, entry["text"]
        if isinstance(entry.get("create"), str):
            if on_disk is not None:
                raise Refused(f"{path} is in .mandately/ already.", HTTPStatus.CONFLICT)
            return path, None, entry["create"]
        base = on_disk if on_disk is not None else base_text(path)
        if base is None:
            raise Refused(f"{path} is neither in .mandately/ nor in the default pack.", HTTPStatus.NOT_FOUND)
        return path, on_disk, edited(path, base, entry.get("ops") or [], entry.get("body"))

    def proposed(self, body: dict) -> tuple[dict[str, str | None], list[dict]]:
        """A draft that opens as a pull request (STK-2976): every file's new text (None for a delete), and the lines
        each changes, after the check, the must-haves and the walk a save runs, on a copy. Refused, with nothing
        opened, when one fails or the draft changes nothing. Nothing is written to the folder."""
        entries = body.get("files")
        if not isinstance(entries, list) or not entries:
            raise Refused("A draft sends the files it changes.")
        made = [self._apply(e) for e in entries]
        if len({p for p, _, _ in made}) != len(made):
            raise Refused("A draft names each file once.")
        made = [(p, before, after) for (p, before, after), e in zip(made, entries)    # the pack's text, where the folder
                if after != (before if before is not None else base_text(p))         # has none; a file written into
                or (before is None and isinstance(e.get("create"), str))]            # the folder as it is (Files)
        if not made:
            raise Refused("The draft changes nothing, so there is no pull request to open.")
        changes = {p: after for p, _, after in made}
        problem, walked = self._inspect(changes)
        if problem:
            raise Refused(f"Nothing was opened. {problem}", HTTPStatus.UNPROCESSABLE_ENTITY)
        stuck = [w for w in walked if w["stuck"]]
        if stuck:
            raise Refused(f"Nothing was opened. A request of class {stuck[0]['class']} gets stuck at "
                          f"{stuck[0]['stuck']}: {stuck[0]['why']}.", HTTPStatus.UNPROCESSABLE_ENTITY)
        return changes, [{"path": p, "diff": diff(before, after, f".mandately/{p} now", f".mandately/{p} after")}
                         for p, before, after in made]

    def _refusal(self, changes: dict[str, str | None]) -> str | None:
        """What refuses the folder with `changes` in it (a path and its new text, None to delete it), as the stack's
        pull request refuses it (`_inspect`): the first mistake or must-have, else the first class whose request gets
        stuck; None when it passes. A save to disk on a laptop is held to the same."""
        problem, walked = self._inspect(changes)
        stuck = next((w for w in walked if w["stuck"]), None)
        if problem is None and stuck:
            problem = f"A request of class {stuck['class']} gets stuck at {stuck['stuck']}: {stuck['why']}."
        return problem

    def _unread(self, changes: dict[str, str | None]) -> str | None:
        """Guard 5.16: the first key the draft sets in a rules file that no loader reads yet (`loader_reads`), against
        the file as the loaders read it now (the default pack's blocks it lacks, `_pack_blocks`); None when each is
        read. A key a schema names before a loader reads it would change nothing."""
        for path, text in changes.items():
            name = schema_name(path)
            if text is None or not path.endswith((".yml", ".yaml")):
                continue
            mine = self.folder / path
            before = dict(page.doc_of(path, mine.read_text() if mine.is_file() else base_text(path)) or {})
            for block, held in self._pack_blocks(path).items():
                before.setdefault(block, held)
            for key in keys_set(before, page.doc_of(path, text) or {}):
                if not loader_reads(name, canonical(name, key)):
                    return f"No loader reads {name} {'.'.join(key)} yet, so it would change nothing. Leave it out."
        return None

    def _inspect(self, changes: dict[str, str | None]) -> tuple[str | None, list[dict]]:
        """The check, the must-haves and the walk, on one copy of the folder with the draft in it."""
        with tempfile.TemporaryDirectory(prefix="mand-admin-") as tmp:
            d = Path(tmp) / local.DIR
            if self.folder.is_dir():
                shutil.copytree(self.folder, d, ignore=shutil.ignore_patterns(".git"))
            else:
                d.mkdir()
            _write_changes(d, changes)
            problem = core_schedule.schedule_problem(self.folder, d) if "schedule.yml" in changes else None
            problem = problem or _load_problem(d)       # a must-have job first: without `watch`, its `with` jobs fail
            problem = problem or self._unread(changes)
            if problem is None and "selection.yml" in changes:
                read = lambda f: yaml_load(f.read_text()) if f.is_file() else None
                problem = core_selection.must_have_problem(read(self.folder / "selection.yml"),
                                                           read(d / "selection.yml"))
            for f, check in ((f, c) for s in page.found() for f, c in s.checks.items()):
                paths = [p for p in changes if fnmatch.fnmatchcase(p, f)]
                if paths:   # the page's own checks of a file a screen holds (`page.Screen.checks`), by its pattern
                    problem = problem or check(d, paths)
            for keep in (k for s in page.found() for f, k in s.keeps.items() if f in changes):
                problem = problem or keep(self.folder, d)   # what a screen's file must keep (`page.Screen.keeps`)
            return problem, ([] if problem else core_walk.walk(d))

    def save(self, body: dict, checked: bool = False) -> dict:
        """Write one file after the check passes, as a pull request's (`_refusal`; `checked` when the caller ran it on
        this text just before). `hash` is the text the page opened (None for a new file): a file that changed on disk
        since then is refused. `delete: true` removes the file instead."""
        path = rel(body.get("path"))
        delete = bool(body.get("delete"))
        text = body.get("text")
        if not delete and not isinstance(text, str):
            raise Refused("A save sends the file's text.")
        mine = self.folder / path
        now = mine.read_text() if mine.is_file() else None
        if digest(now) != body.get("hash"):
            raise Refused(f"{path} changed on disk since this page opened it. Open it again to see the change, then "
                          f"make your edit there.", HTTPStatus.CONFLICT)
        if delete and now is None:
            raise Refused(f"{path} is not in .mandately/.", HTTPStatus.NOT_FOUND)
        problem = None if checked else self._refusal({path: None if delete else text})
        if problem:
            raise Refused(f"Nothing was saved. {problem}", HTTPStatus.UNPROCESSABLE_ENTITY)
        if delete:
            mine.unlink()
            return {"saved": path, "deleted": True}
        mine.parent.mkdir(parents=True, exist_ok=True)
        tmp = mine.with_name(f".{mine.name}.mand-admin")
        tmp.write_text(text)
        tmp.replace(mine)                     # one rename: a reader sees the old file or the new one, never half
        return {"saved": path, "deleted": False, "hash": digest(text)}


    def skill(self, name: object) -> dict:
        """One of the team's skills as merged on main, for Change its text: each of its files with its text and the
        hash a change sends back, SKILL.md first; and the agents whose file names it."""
        name, folder, found = self._skill_files(name)
        paths = sorted(found, key=lambda x: (x != core_skills.MAIN, x))
        return {"name": name, "path": folder, "holders": self._holders(name),
                "files": [{"path": x, "text": found[x], "hash": digest(found[x])} for x in paths]}

    def _skill_files(self, name: object) -> tuple[str, str, dict[str, str]]:
        """(the skill's name, its folder, {path in its folder: text}) as merged on main: in skills/, or in .claude/skills/
        (core.skills `DIRS`). Refused when main has no such skill."""
        if not isinstance(name, str) or not core_skills.NAME.match(name):
            raise Refused(f"{name if isinstance(name, str) and name else 'That'} is no skill's name. A skill is a "
                          f"folder in {core_skills.DIR}/ or {core_skills.DIRS[1]}/, named in lower case letters, digits "
                          f"and hyphens.")
        sha = main_at(self)
        if sha is None or self._skills_read is None or self._skills_read[0] != sha:
            try:
                every, _ = skills_cli.files(self.root, False)
            except CliError as e:
                raise Refused(f"Your skills on main did not read: {str(e).strip().rstrip('.')}.",
                              HTTPStatus.SERVICE_UNAVAILABLE) from e
            self._skills_read = None if sha is None else (sha, every)
        else:
            every = self._skills_read[1]
        for folder in (f"{d}/{name}" for d in core_skills.DIRS):
            found = {}
            for p, data in every.items():
                at = core_skills.folder_of(p)
                if at and at[0] == folder:
                    try:
                        found[at[1]] = data.decode("utf-8")
                    except UnicodeDecodeError:
                        continue                # core.skills refuses the skill; the change below says so
            if core_skills.MAIN in found:
                return name, folder, found
        raise Refused(f"{core_skills.DIR}/{name} is no skill on main. A skill is a folder in {core_skills.DIR}/ or "
                      f"{core_skills.DIRS[1]}/ with its {core_skills.MAIN}.", HTTPStatus.NOT_FOUND)

    def _holders(self, name: str) -> list[str]:
        """The agents whose file on main names the skill `name`."""
        try:
            defs = core_agents.load({p: t for p, (t, _) in local.agent_files(self.root, False).items()})
        except (core_policy.PolicyError, CliError):
            return []
        return sorted(d.name for d in defs if name in (d.skills or ()))

    def skill_proposed(self, body: dict) -> tuple[str, dict[str, str], list[dict], list[str]]:
        """A change to a skill's text that opens as a pull request: (its name, {repository path: new text} for each file
        it changes, the lines each changes, the agents whose file names it). Each file is one the skill has on main,
        sent with the hash the page read; the skill, with the change in it, must read as `mand skills` reads it (core.skills
        `parse`). Refused, with nothing opened, when it does not, a file changed on main since, or nothing changes."""
        try:
            name, folder, found = self._skill_files(body.get("skill"))
        except Refused as e:                    # a new skill (New skill, STK-4071): its SKILL.md alone, in skills/
            if e.status != HTTPStatus.NOT_FOUND or not body.get("create"):
                raise
            name, folder, found = body["skill"], f"{core_skills.DIR}/{body['skill']}", {}
        entries = body.get("files")
        if not isinstance(entries, list) or not entries:
            raise Refused("A change to a skill sends the files it changes.")
        after, made = dict(found), []
        for e in entries:
            path = e.get("path") if isinstance(e, dict) else None
            parts = path.split("/") if isinstance(path, str) else []
            if not parts or not all(PART.fullmatch(x) for x in parts) or not isinstance(e.get("text"), str):
                raise Refused("Each file of a skill's change is its path in the skill's folder and its text.")
            if path not in found and not (not found and path == core_skills.MAIN):
                raise Refused(f"{folder}/{path} is not in the skill on main. Change its text changes "
                              "the files it has.", HTTPStatus.NOT_FOUND)
            if path in {m[0] for m in made}:
                raise Refused("A change names each file once.")
            if digest(found.get(path)) != e.get("hash"):
                raise Refused(f"{folder}/{path} changed on main since this page read it. Discard "
                              "your change and open it again.", HTTPStatus.CONFLICT)
            if e["text"] != found.get(path):
                after[path] = e["text"]
                made.append((path, found.get(path), e["text"]))
        if not made:
            raise Refused("The change leaves the skill as it is, so there is no pull request to open.")
        try:
            core_skills.parse(folder, {p: t.encode() for p, t in after.items()})
        except core_policy.PolicyError as e:
            raise Refused(f"Nothing was opened. {e}.", HTTPStatus.UNPROCESSABLE_ENTITY) from e
        return name, {f"{folder}/{p}": t for p, _, t in made}, \
            [{"path": f"{folder}/{p}", "diff": diff(b, t, f"{folder}/{p} now", f"{folder}/{p} after")}
             for p, b, t in made], self._holders(name)


def main_at(admin: Admin) -> str | None:
    """The commit of main the page's rules are copied from (origin's main on the stack), or None outside git."""
    sha = (_git(admin.root, "rev-parse", "--verify", "-q", admin.rev) or "").strip() if admin.git else ""
    return sha or None


# --- the signed record (STK-3103) -----------------------------------------------------------------------------------
# The stack's setting names the signing key by its path on the server, and the signer; never the key itself, which stays
# the team's file. Only its path goes to ssh-keygen, through evidence.export `write`, as with `mand export`.
NO_SIGNING = ("Your stack has no signing key set. Set MANDATELY_EXPORT_KEY and MANDATELY_EXPORT_SIGNER in deploy/.env, "
              "then recreate the mandately service.")
EXPORTED = "export:"                    # the id of each export's row: EXPORTED + when it was made


def signing_from(env: dict) -> tuple[Path, str] | None:
    """(the signing key's path, the signer) from the stack's setting, or None while either is unset."""
    key = (env.get("MANDATELY_EXPORT_KEY") or "").strip()
    signer = (env.get("MANDATELY_EXPORT_SIGNER") or "").strip()
    return (Path(key), signer) if key and signer else None


def record(ledger, key: Path, signer: str, actor: str, name: str,
           now: datetime.datetime) -> tuple[str, bytes, dict]:
    """The signed record as one download: (its file name, the zip, the manifest). The export is written into a folder of
    its own, which goes when the call ends, and zipped as that folder with its 4 files; then one `export` row says who
    exported it and when. Refused, with nothing recorded, when the key is not there or the export cannot be signed."""
    from mandately.evidence import export
    if not key.is_file():
        raise Refused(f"No signing key at {key} on the server. MANDATELY_EXPORT_KEY in deploy/.env names its path.",
                      HTTPStatus.SERVICE_UNAVAILABLE)
    stem = f"mandately-record-{now:%Y-%m-%d-%H%M%S}"
    with tempfile.TemporaryDirectory(prefix="mand-record-") as tmp:
        folder = Path(tmp) / stem
        try:
            m = export.write(ledger, folder, signer, key=key, now=now)
        except export.ExportError as e:
            raise Refused(str(e), HTTPStatus.SERVICE_UNAVAILABLE) from e
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            for f in sorted(folder.iterdir()):
                z.write(f, f"{stem}/{f.name}")
    rid = f"{EXPORTED}{now.isoformat()}"
    rows = f"{m['rows']} {'row' if m['rows'] == 1 else 'rows'}"
    moves = f"{m['transitions']} {'transition' if m['transitions'] == 1 else 'transitions'}"
    ledger.put(Row(id=rid, kind="export", state="exported", opened=now, updated=now, closed=now, outcome="exported",
                   data={"by": actor, "signer": signer, "rows": m["rows"], "transitions": m["transitions"],
                         "chain_last": m["chain_last"], "file": f"{stem}.zip"}))
    ledger.record(Transition(rid, now, "exported", actor, "person", event=rid, rule="export.signed",
                             reason=f"{name} exported the signed record: {rows} and {moves}, signed by {signer}."))
    return f"{stem}.zip", buf.getvalue(), m


# --- the server ----------------------------------------------------------------------------------------------------
def _check(root: Path, state: Path | None) -> list:
    """The setup check, run where the page runs (cli/ready.py `check`), in the watch's state folder or a scratch one."""
    if state is not None:
        return ready_cli.check(root, state, ready_cli.Env())
    with tempfile.TemporaryDirectory() as d:
        return ready_cli.check(root, Path(d), ready_cli.Env())


def issue_link(team: signin.Team) -> str | None:
    """The address of an issue on the team's board, with {ref} where its key goes, as `notify.link` takes it: the board's
    address (MULTICA_APP_URL), its workspace, then `issues/`. None when the stack has no board address, and the page then
    names an issue without a link."""
    board = (team.links or {}).get("board")
    return f"{board.rstrip('/')}/{quote(team.workspace, safe='')}/issues/{{ref}}" if board else None


def tokens_link(team: signin.Team) -> str | None:
    """The address of the team's Multica settings, where a person makes the token they sign in with (API Tokens): the
    board's address (MULTICA_APP_URL), its workspace, then `settings`. None when the stack has no board address, and
    the sign-in names the place without a link."""
    board = (team.links or {}).get("board")
    return f"{board.rstrip('/')}/{quote(team.workspace, safe='')}/settings" if board else None


WRITES = ("/api/save", "/api/edit")      # the calls that write .mandately/ (edit with save)
TITLE = 100                     # a pull request's title from the page, at most this many characters
PR_FROM = {"library": "with a file's own Save", "setting": "with a setting's field"}   # where on the page a pull request was asked for, when not Edit rules


def pr_text(title: object, notes: object, paths: list[str], by: str, held: bool,
            where: object = None) -> tuple[str, str]:
    """The title and body of a pull request a draft opens: the page's title for the draft (`Rules: ...`), what each
    change means as the page said it, the files, who asked and where (`PR_FROM`, else Edit rules), and who merges it."""
    how = PR_FROM.get(where, "with Edit rules") if isinstance(where, str) else "with Edit rules"
    t = " ".join(str(title).split())[:TITLE] if isinstance(title, str) and title.strip() else "a change made on the page"
    t = t if t.startswith("Rules: ") else f"Rules: {t}"
    said = [" ".join(str(n).split()) for n in notes if isinstance(n, str) and n.strip()] if isinstance(notes, list) else []
    lines = ["What it changes:", *[f"- {n}" for n in said[:50]], ""] if said else []
    lines += [f"Files: {', '.join(f'`{p}`' for p in paths)}.", "",
              f"{by} opened it from Mandately's page, {how}. Mandately checked that it loads and that a "
              "request of each impact class still reaches done.",
              "It merges on the owner's go." if held else "The merge check decides the merge."]
    return t, "\n".join(lines)


def skill_pr_text(name: str, title: object, notes: object, paths: list[str], by: str, held: bool,
                  holders: list[str]) -> tuple[str, str]:
    """The title and body of the pull request a skill's text change opens (`Skills: ...`): what each change means as
    the page said it, the files, that the skill is an instruction to every agent that holds it and which agents do, who
    asked, and who merges it."""
    t = " ".join(str(title).split())[:TITLE] if isinstance(title, str) and title.strip() else f"{name}'s text changes"
    t = t if t.startswith("Skills: ") else f"Skills: {t}"
    said = [" ".join(str(n).split()) for n in notes if isinstance(n, str) and n.strip()] if isinstance(notes, list) else []
    lines = ["What it changes:", *[f"- {n}" for n in said[:50]], ""] if said else []
    held_by = (f"Its holders, by their files on main: {', '.join(holders)}. Each gets the new text with the next push "
               "once this merges.") if holders else "No agent's file names it yet, so no agent holds it."
    lines += [f"Files: {', '.join(f'`{p}`' for p in paths)}.", "",
              f"A skill is an instruction to every agent that holds it. {held_by}", "",
              f"{by} opened it from Mandately's page, on Agents. Mandately checked that the skill still reads as "
              "`mand skills push` reads it.",
              "It merges on the owner's go." if held else "The merge check decides the merge."]
    return t, "\n".join(lines)


def branch_for(changes: dict[str, str | None], kind: str = "rules") -> str:
    """The pull request's branch, from the draft's files and texts: an equal draft opens once."""
    key = json.dumps(sorted(changes.items(), key=lambda x: x[0]), sort_keys=True)
    return f"mandately/{kind}-{hashlib.sha256(key.encode()).hexdigest()[:12]}"


# what a screen reads from, shared with every screen's module (cli/page.py)
_opened, _register, key_names = page.opened, page.register, page.key_names
forge_link, control_issue, read_with = page.forge_link, page.control_issue, page.read_with


PULL = re.compile(r"^([\w.-]+/[\w.-]+)#(\d+)$")


def pull_url(ref: str | None) -> str | None:
    """The address of the pull request a proposal's ref (`owner/name#12`) names on GitHub, where the rules' repository
    is (`local.github_repo`); None for any other ref."""
    m = PULL.match(ref or "")
    return f"https://github.com/{m[1]}/pull/{m[2]}" if m else None


FIELDS = _registered()


def fields() -> dict:
    """Every setting a screen holds (`page.Screen.fields`), for Go to (`_goto`): its file, key, title, screen, the
    view and section that draw it and the part of the view that holds it (`page.Field.part`); and the keys no screen
    holds, changed in Files only, each with why (`FILES_ONLY`)."""
    from mandately.core import schema as core_schema
    out = []
    for s, f in FIELDS:
        node = core_schema.at_path(schema_name(f.file), list(f.key)) or {}
        out.append({"file": f.file, "key": ".".join(f.key), "path": list(f.key), "title": str(node.get("title") or f.key[-1]),
                    "help": str(node.get("description") or "").split(". ")[0].rstrip("."), "screen": s.name,
                    "view": f.view, "section": f.section, "place": f.place, "part": f.part})
    return {"fields": out, "files_only": [{"file": n, "key": k, "why": why} for (n, k), why in sorted(FILES_ONLY.items())]}


def handler(admin: Admin, token: str, team: signin.Team | None = None, refresh=None, ledger=None, git=None,
            state: Path | None = None, ready=None, board=None, signing: tuple[Path, str] | None = None,
            keeper: core_reads.Keeper | None = None, stack: laptop.Stack | None = None):
    """The page's requests. Without `team`, this machine's page: the token from the address on every call. With it, the
    stack's: a person signs in with Multica, their session's own token goes with every call, and nothing is written.
    With `stack`, this machine's page pointed at the team's stack (cli/laptop.py): the person signs in to the stack
    through it, and once signed in every call but the rules files' (`laptop.LOCAL`) is the stack's.
    `refresh()`, when given, brings the rules up to date before a call reads them. `ledger()` opens the ledger the
    watch writes, for a word given on the page (core.words) and for Overview. `git()` gives the watch's git connection,
    the rules' repository and the lock the watch holds while a pass uses them, for a Propose (core.proposals). `board()`
    gives the watch's board connection, which of its writes are on and the same lock, for Try again now (core.watch
    `retry`). `state` is the watch's state folder, where Overview reads the baseline. `ready()` runs the setup check
    where the page runs (cli/ready.py `check`). `signing` is the stack's signing setting (`signing_from`), for the
    signed record. `keeper` is the ledger's read side (core.reads): the rules forming and each screen's kept reads go
    through it, each as stored until the ledger moved, then read at the next request as of the new position (one read
    for requests at once, `Keeper.screen`); nothing reads a screen after a pass (STK-4782): `passed()` says the ledger
    moved (the watch's pass, in this process), the push tells every page and each asks again for the screen it shows.
    Each screen's own calls are its module's (`page.found`), given what it reads from (`page.Page`) and the call
    (`page.Call`). At most `page.READS` of the page's reads hold a ledger
    connection at once (`page.Cap`); the queue's one re-read and `passed` are not held by it."""
    keeper = keeper or core_reads.Keeper()
    if ledger is not None and keeper.opened is None:
        keeper.opened = lambda: _opened(ledger)         # the queue's own connection: a SQLite one serves one thread

    cap = page.Cap()
    pg = page.Page(admin, team, ledger=ledger, keeper=keeper, git=git, board=board,
                   ready=ready or (lambda: _check(admin.root, state)), state=state, signing=signing, cap=cap)
    RULES_COUNTS: dict = {}                     # the menu's counts from the rules alone, with the files' mark
    hub = events_cli.Hub()                      # the page's push (/api/events): each read the keeper keeps anew
    keeper.listeners.append(hub.stored)
    shared: dict[str, events_cli.Shared] = {}   # each person's menu counts, read once for all their streams
    shared_lock = threading.Lock()

    # --- the reads the page keeps, for a request and for the watch's pass alike (core.reads) ------------------------
    def forming_of(policy):
        def compute(snap, now):
            forge, repo, _ = git() if git else (None, None, None)
            found = core_proposals.forming(policy, snap, forge, repo, judge=True)
            return {"repo": repo, "forming": [{
                "rule": f.rule, "klass": f.klass, "right": f.right, "needs": f.needs, "word": f.word,
                "title": f.title, "count": f.count, "of": f.of, "issues": f.issues, "state": f.state,
                "evidence": f.evidence, "playbook": f.playbook, "phase": f.phase, "path": f.path,
                "pull_request": f.pull_request, "url": pull_url(f.pull_request),
                "why": f.why, "by": f.by, "at": f.at.isoformat() if f.at else None} for f in found]}
        return "forming", compute

    def people_of(policy) -> list[str]:
        """Everyone people.yml names but agents: a person's kept read is kept for each."""
        return sorted({policy.person(p) for p in [*policy.owner, *(m for ms in policy.roles.values() for m in ms or [])]
                       if not policy.is_agent(policy.person(p))})

    routes_at: dict[str, dict[str, str]] = {}

    def route_of(key: str) -> str | None:
        """The call that serves a kept read, by its key (a person's read's key names them): /api/events says the route,
        never the key."""
        policy = team.rules()
        found = routes_at.get(policy.version)
        if found is None:
            found = {forming_of(policy)[0]: "/api/forming"}
            for kept in (k for s in page.found() for k in s.kept):
                for k, _ in ([kept.read(pg, policy, p) for p in people_of(policy)] if kept.people
                             else [kept.read(pg, policy)]):
                    found[k] = kept.route
            routes_at.clear()
            routes_at[policy.version] = found
        return found.get(key)

    def passed() -> bool:
        """The watch's pass moved the ledger, said in this process (core.reads `Keeper.passed`; on the stack the watch
        says it apart, `mand watch --page-reads`, and the page hears it through `Keeper.follow`): every open stream says
        so, and each page asks again for the screen it shows. No screen is read here. Whether it was said."""
        if ledger is None:
            return False
        with _opened(ledger) as led:
            return keeper.passed(led, team.rules().version if team is not None else "")

    rules_seen: list[str | None] = [None]       # the rules' version the page last read (`refreshed`)

    def refreshed() -> None:
        """The rules merged on main copied again (`refresh`): when their version moved, said as a pass is (`passed`),
        since a merge of the rules moves no row, yet changes what a screen says; a request reads its screen anew and
        tells nobody (core.reads `Keeper.refresh`), so this is what has every other page ask again."""
        refresh()
        if team is None:
            return
        version = team.rules().version
        if rules_seen[0] is not None and version != rules_seen[0]:
            passed()
        rules_seen[0] = version

    class Handler(BaseHTTPRequestHandler):
        server_version = "mand-admin"
        sys_version = ""
        session = person = None             # the signed-in person's, on the stack's page

        def log_message(self, *_):           # quiet: the terminal shows the address and the stop line only
            pass

        def _send(self, status: HTTPStatus, body: bytes, ctype: str, cache: bool | str = False,
                  extra: dict | None = None) -> None:
            """`cache`: False, no-store; True, no-cache (kept but asked again); or the Cache-Control value itself."""
            self.send_response(status)
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", cache if isinstance(cache, str) else "no-cache" if cache else "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("X-Frame-Options", "DENY")
            # Styles may be inline: json-editor sets style attributes on what it draws. Scripts stay to this page's own.
            self.send_header("Content-Security-Policy", "default-src 'self'; style-src 'self' 'unsafe-inline'; "
                                                        "img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; "
                                                        "form-action 'none'")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, status: HTTPStatus, data: dict, extra: dict | None = None) -> None:
            self._send(status, json.dumps(data).encode(), "application/json; charset=utf-8", extra=extra)

        def _allowed(self) -> bool:
            host = self.headers.get("Host", "").lower()
            if not (LOCAL.fullmatch(host) or (team is not None and host in team.hosts)):
                self._json(HTTPStatus.FORBIDDEN, {"error": "This page answers on its own address only."})
                return False
            return True

        def _sid(self) -> str | None:
            try:
                jar = SimpleCookie(self.headers.get("Cookie", ""))
            except CookieError:
                return None
            return jar[signin.COOKIE].value if signin.COOKIE in jar else None

        def _token_ok(self) -> bool:
            return hmac.compare_digest(self.headers.get("X-Mand-Token", ""), token)

        def _api_allowed(self) -> bool:
            if team is None:
                if not self._token_ok():
                    self._json(HTTPStatus.FORBIDDEN, {"error": "The page's token is missing or wrong. Open the "
                                                               "address mand admin printed."})
                    return False
                return True
            found = team.session(self._sid())
            if found is None:
                self._json(HTTPStatus.UNAUTHORIZED, {"error": "You are signed out. Sign in with Multica again.",
                                                     "signed_in": False, "scenario": "signed_out"})
                return False
            self.session, self.person = found
            if not team.csrf_ok(self.session, self.headers.get("X-Mand-Token", "")):
                self._json(HTTPStatus.FORBIDDEN, {"error": "This page's session changed. Reload it."})
                return False
            return True

        def _same_origin(self) -> bool:
            """A write from the stack's page only: a browser names the page that sent it in Origin."""
            sent = self.headers.get("Origin")
            if team is None or sent is None or urlsplit(sent).netloc.lower() == self.headers.get("Host", "").lower():
                return True
            self._json(HTTPStatus.FORBIDDEN, {"error": "This page answers on its own address only."})
            return False

        def _whoami(self, person: signin.Person | None, session=None) -> dict:
            out = {"mode": "team", "workspace": team.workspace, "links": team.links, "not_built": NOT_BUILT,
                   "rules_docs": rules_docs(),
                   "issue_link": issue_link(team), "tokens_link": tokens_link(team),
                   "multica": signin.host_of(team.server) if team.server else None, "signed_in": person is not None,
                   "record": {"signer": signing[1] if signing else None}, "keeps": team.keeps(),
                   "paths": page.paths()}       # each view's address in the app on the kit, for an old `#view=` link
            if person is not None:
                # who may give each right, and each word's right (cli/goto.py `words`): a word a person may not say is
                # drawn switched off, naming who may (shell.js `mayNot`); and their own theme (core.prefs), which the
                # page applies on load in any browser they sign in from
                out.update(person={**person.json(), "called": signin.called(team.rules(), person)},
                           token=session.csrf, theme=self._theme(session),
                           rights=core_names.holders(team.rules(), team.names()),
                           words={w["word"]: {"right": w["right"], "rule": w["rule"]}
                                  for w in goto_cli.words(team.rules())})
            return out

        def _theme(self, session) -> str | None:
            """The signed-in person's own theme, kept on the stack (core.prefs); None when the store did not answer, so
            the page draws as the system says."""
            if ledger is None or session is None:
                return None
            try:
                with pg.opened() as led:
                    return core_prefs.get(led, session.email).theme
            except Exception:               # noqa: BLE001 - the sign-in never waits on a person's theme
                return None

        def _session_call(self) -> None:
            """GET /api/session: who is signed in, for the page to draw the sign-in or the shell. Needs no token, but on
            this machine's page pointed at a stack the stack's answer goes to the page's token only."""
            if team is None and stack is not None and self._token_ok():
                return self._stack_session()
            if team is None:
                return self._json(HTTPStatus.OK, {"mode": "local", "not_built": NOT_BUILT, "issue_link": None,
                                                  "rules_docs": rules_docs(), "paths": page.paths()})
            found = team.session(self._sid())
            if found is None:
                return self._json(HTTPStatus.UNAUTHORIZED, self._whoami(None))
            self._json(HTTPStatus.OK, self._whoami(found[1], found[0]))

        # --- this machine's page pointed at the stack (cli/laptop.py) ---------------------------------------------------
        def _laptop(self, data: dict) -> dict:
            """The stack's answer about the session as this page gives it: this page's own token for the page to send,
            and the stack's address for the header."""
            return {**data, **({"token": token} if data.get("token") else {}), "laptop": {"stack": stack.url}}

        def _stack_session(self) -> None:
            status, data = stack.session()
            if data is None:
                return self._json(HTTPStatus.OK, {"mode": "local", "not_built": NOT_BUILT, "issue_link": None,
                                                  "rules_docs": rules_docs(), "laptop": stack.down(),
                                                  "paths": page.paths()})
            self._json(status, self._laptop(data))

        def _stack_sign_in(self, raw: bytes) -> None:
            status, data = stack.sign_in(raw)
            self._json(status, self._laptop(data))

        def _forward(self, method: str, body: bytes | None) -> None:
            status, headers, raw = stack.forward(method, self.path, body)
            ctype = headers.pop("content-type", "application/octet-stream")
            self._send(status, raw, ctype, extra=headers)

        def _to_stack(self, path: str) -> bool:
            """A call the stack answers: on this machine's page pointed at a stack, signed in there, any call but the
            rules files'."""
            return stack is not None and path not in laptop.LOCAL and stack.signed_in

        def _sign_in(self, body: dict) -> None:
            try:
                sid, person = team.sign_in(body.get("token"))
            except signin.SignInRefused as e:
                return self._json(HTTPStatus.UNAUTHORIZED, {"error": str(e), "signed_in": False,
                                                            "scenario": e.scenario})
            self._json(HTTPStatus.OK, self._whoami(person, team.session(sid)[0]), {"Set-Cookie": team.cookie(sid)})

        def _sign_out(self) -> None:
            team.sign_out(self._sid())
            self._json(HTTPStatus.OK, {"signed_in": False}, {"Set-Cookie": team.cookie("", 0)})

        def _no_write(self, path: str, body: dict) -> bool:
            """In the stack nothing is written: a save is refused in words that say why, for this person."""
            if team is None or path not in WRITES or (path != "/api/save" and not body.get("save")):
                return False
            if self.person.read_only:
                msg = (f"You hold no right in people.yml, so this page is read-only for you. To change that, the "
                       f"owner adds {self.person.id} there.")
            else:
                msg = ("Nothing is written on your stack's server: Save opens a pull request instead, and the owner's "
                       "go merges it.")
            self._json(HTTPStatus.FORBIDDEN, {"error": msg})
            return True

        def do_GET(self):  # noqa: N802 (the standard library's name)
            if not self._allowed():
                return
            url = urlsplit(self.path)
            if not url.path.startswith("/api/"):
                return self._asset(url.path)
            if refresh is not None:
                refreshed()
            if url.path == "/api/session":
                return self._session_call()
            if not self._api_allowed():
                return
            with cap.reads():                   # every read a GET makes counts against the page's cap (page.Cap)
                return self._get(url)

        def _get(self, url) -> None:
            if url.path == EVENTS:
                return self._stream_from_stack() if self._to_stack(url.path) else self._events()
            if self._to_stack(url.path):
                return self._forward("GET", None)
            q = {k: v[0] for k, v in parse_qs(url.query).items()}
            routes = {"/api/state": lambda: admin.state(),
                      "/api/file": lambda: admin.file(q.get("path", "")),
                      "/api/version": lambda: admin.version(q.get("path", ""), q.get("sha", "")),
                      "/api/words": self._words, "/api/forming": self._forming, "/api/watch": self._watch,
                      "/api/goto": lambda: self._goto(q.get("q", "")),
                      "/api/where": lambda: (admin.where_all(q.get("file", ""), q["keys"]) if "keys" in q
                                             else admin.where(q.get("file", ""), q.get("key", ""))),
                      "/api/counts": self._counts}
            screen = GETS.get(url.path)
            self._answer(routes.get(url.path) or (screen and (lambda: screen(self._call(q)))))

        def do_POST(self):  # noqa: N802
            if not self._allowed() or not self._same_origin():
                return
            if refresh is not None:
                refreshed()
            url = urlsplit(self.path)
            if team is not None and url.path == "/api/sign-out":
                return self._sign_out()
            if stack is not None and url.path == "/api/sign-out":
                if self._api_allowed():
                    stack.sign_out()
                    self._json(HTTPStatus.OK, {"signed_in": False})
                return
            if not self.headers.get("Content-Type", "").startswith("application/json"):
                return self._json(HTTPStatus.UNSUPPORTED_MEDIA_TYPE, {"error": "Send JSON."})
            signing_in = team is not None and url.path == "/api/sign-in"
            if not signing_in and not self._api_allowed():
                return
            size = int(self.headers.get("Content-Length") or 0)
            if size > MAX_BODY:
                return self._json(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, {"error": "A rules file is under 1 MB."})
            try:
                body = json.loads(self.rfile.read(size) or b"{}")
            except ValueError:
                return self._json(HTTPStatus.BAD_REQUEST, {"error": "Send JSON."})
            if not isinstance(body, dict):
                return self._json(HTTPStatus.BAD_REQUEST, {"error": "Send a JSON object."})
            if signing_in:
                return self._sign_in(body)
            if stack is not None and url.path == "/api/sign-in":
                return self._stack_sign_in(json.dumps(body).encode())
            if self._to_stack(url.path):
                return self._forward("POST", json.dumps(body).encode())
            if self._no_write(url.path, body):
                return
            if url.path == "/api/record":
                return self._record()
            run_job = RUN_JOB.fullmatch(url.path)
            if run_job is not None:
                return self._answer(lambda: self._run_job(unquote(run_job["job"])))
            stop_job = STOP_JOB.fullmatch(url.path)
            if stop_job is not None:
                return self._answer(lambda: self._stop_job(unquote(stop_job["job"])))
            call = {"/api/check": admin.check, "/api/save": admin.save, "/api/edit": admin.edit,
                    "/api/word": self._say,
                    "/api/propose": self._propose, "/api/forming": self._decide,
                    "/api/control/make": self._make_control, "/api/pull-request": self._pull_request,
                    "/api/setting": admin.setting}.get(url.path)
            screen = POSTS.get(url.path)
            if call is None and screen is not None:
                call = lambda body: screen(self._call({}), body)    # noqa: E731
            self._answer(call and (lambda: call(body)))

        def _say(self, body: dict) -> dict:
            """POST /api/word {issue, text}: the signed-in person's word, kept on the ledger as them for the watch's next
            pass, after the same check of their right a board word gets (core.words), at the clock the page reads at
            (`keeper.clock`: the real one, or the one a test sets, so a pass at that clock takes the word)."""
            if team is None:
                raise Refused("A word is given on your stack's page, where you sign in with Multica. Here, mand "
                              "admin shows your rules only.", HTTPStatus.FORBIDDEN)
            ref, text = body.get("issue"), body.get("text")
            if not isinstance(ref, str) or not isinstance(text, str):
                raise Refused("Send the issue and the word.")
            actor = self.session.email.strip().lower()     # as the board names a member (adapters.multica)
            with pg.opened() as led:
                try:
                    said, ref = core_words.check(team.rules(), actor, ref, text, led, control_issue(admin.folder, led))
                except core_words.NoRight as e:
                    raise Refused(str(e), HTTPStatus.FORBIDDEN) from e
                except core_words.Refused as e:
                    raise Refused(str(e)) from e
                s = core_words.say(led, actor, self.session.name, ref, text, keeper.clock())
            core_push.nudge(pg.state)                   # the watch starts a pass for it within seconds
            return {"id": f"{core_words.EVENT}{s.id}", "word": said, "issue": s.ref, "at": s.at.isoformat()}

        def _run_job(self, job: str) -> dict:
            """POST /api/jobs/<name>/run: the signed-in person's Run now on one job of schedule.yml as merged, kept on
            the ledger as them for the scheduler's next beat (core.queue `ask`), at the clock the page reads at; a
            refusal in its words, the right's naming who holds it, keeps nothing."""
            if team is None:
                raise Refused("A job runs now from your stack's page, where you sign in with Multica. Here, mand admin "
                              "shows your rules only.", HTTPStatus.FORBIDDEN)
            try:
                jobs = core_schedule.load(admin.folder)
            except core_policy.PolicyError as e:
                raise Refused(f"Your rules have a mistake in {e}. Fix it by pull request, then ask again.") from e
            with pg.opened() as led:
                try:
                    a = core_queue.ask(team.rules(), led, jobs, job, self.session.email.strip().lower(),
                                       self.session.name, keeper.clock())
                except core_queue.NoRight as e:
                    raise Refused(str(e), HTTPStatus.FORBIDDEN) from e
                except core_queue.NotNow as e:
                    raise Refused(str(e), HTTPStatus.CONFLICT) from e
            return {"job": a.job, "by": a.by, "name": a.name, "at": a.at.isoformat()}

        def _stop_job(self, job: str) -> dict:
            """POST /api/jobs/<name>/stop: the signed-in person's Stop this run on one job of schedule.yml as merged,
            kept on the ledger as them for the scheduler holding its run (core.queue `stop_run`), or a run left
            half-done closed as stopped at once (`closed`), at the clock the page reads at; a refusal in its words, the
            right's naming who holds it, keeps nothing. Never the board's `stop` lever."""
            if team is None:
                raise Refused("A job's run is stopped from your stack's page, where you sign in with Multica. Here, "
                              "mand admin shows your rules only.", HTTPStatus.FORBIDDEN)
            try:
                jobs = core_schedule.load(admin.folder)
            except core_policy.PolicyError as e:
                raise Refused(f"Your rules have a mistake in {e}. Fix it by pull request, then ask again.") from e
            with pg.opened() as led:
                try:
                    a, closed = core_queue.stop_run(team.rules(), led, jobs, job, self.session.email.strip().lower(),
                                                    self.session.name, keeper.clock())
                except core_queue.NoRight as e:
                    raise Refused(str(e), HTTPStatus.FORBIDDEN) from e
                except core_queue.NotNow as e:
                    raise Refused(str(e), HTTPStatus.CONFLICT) from e
            return {"job": a.job, "by": a.by, "name": a.name, "at": a.at.isoformat(), "closed": closed}

        def _record(self) -> None:
            """POST /api/record: the signed record as one zip, for the owner only (`record`)."""
            try:
                if team is None:
                    raise Refused("The signed record is exported on your stack's page, where you sign in with Multica. "
                                  "Here, mand export writes it.", HTTPStatus.FORBIDDEN)
                if not self.person.owner:
                    owners = ", ".join(team.rules().owner)
                    raise Refused(f"Only the owner exports the signed record: people.yml names {owners}.",
                                  HTTPStatus.FORBIDDEN)
                if signing is None:
                    raise Refused(NO_SIGNING, HTTPStatus.SERVICE_UNAVAILABLE)
                with pg.opened() as led:
                    name, data, _ = record(led, signing[0], signing[1], self.session.email.strip().lower(),
                                           self.person.name, datetime.datetime.now(datetime.timezone.utc))
            except Refused as e:
                return self._json(e.status, {"error": str(e)})
            self._send(HTTPStatus.OK, data, "application/zip",
                       extra={"Content-Disposition": f'attachment; filename="{name}"'})

        def _forming(self) -> dict:
            """GET /api/forming: the rule changes the answers are forming, each with its count toward the bar, its state
            and, once opened, its pull request (core.proposals `forming`)."""
            if team is None:
                return {"forming": [], "repo": None}
            policy = team.rules()
            key, compute = forming_of(policy)
            with pg.opened() as led:
                out, at = keeper.screen(led, key, policy.version, compute, said=lambda v, led_, since: {**v, "forming": [
                    {**f, "url": pull_url(f["pull_request"])}
                    for f in core_proposals.said_on(v["forming"], led_, since)]})
            return {"repo": out["repo"], "as_of": at, "reading": keeper.reading(key), "forming": [{
                **f, "can_propose": f["state"] in ("ready", "deferred") and f["why"] is None and not self.person.read_only,
                "can_decide": not self.person.read_only} for f in out["forming"]]}

        def _decide(self, body: dict) -> dict:
            """POST /api/forming {rule, word, say}: the signed-in person's Not now (`not_now`), Never propose this
            (`never`) or Undo (`undo`) on one pattern, kept on the ledger as them; the watch's pass reads it
            (core.proposals `decide`). `word` is "" for a widening on evidence."""
            if team is None:
                raise Refused("Not now and never propose this are said on your stack's page, where you sign in with "
                              "Multica. Here, mand admin shows your rules only.", HTTPStatus.FORBIDDEN)
            if self.person.read_only:
                raise Refused(f"You hold no right in people.yml, so this page is read-only for you. To change that, "
                              f"the owner adds {self.person.id} there.", HTTPStatus.FORBIDDEN)
            rule, word, say = body.get("rule"), body.get("word") or "", body.get("say")
            if not isinstance(rule, str) or not isinstance(word, str) or say not in core_proposals.SAYS:
                raise Refused("Send the rule, its word and what you say: not_now, never or undo.")
            _, _, lock = git() if git else (None, None, threading.Lock())
            with lock, pg.opened() as led:
                try:
                    mark = core_proposals.decide(team.rules(), led, rule, word, say,
                                                 self.session.email.strip().lower(), self.person.name,
                                                 datetime.datetime.now(datetime.timezone.utc))
                except ValueError as e:
                    raise Refused(str(e), HTTPStatus.CONFLICT) from e
            return {"rule": mark.rule, "word": mark.word, "state": mark.state, "by": mark.by, "at": mark.at.isoformat()}

        def _propose(self, body: dict) -> dict:
            """POST /api/propose {rule}: open the pull request the watch would open for the rule, now (core.proposals
            `propose_one`). The person only approves it, on the board and on GitHub."""
            if team is None:
                raise Refused("A rule change is proposed on your stack's page, where you sign in with Multica. Here, "
                              "mand admin shows your rules only.", HTTPStatus.FORBIDDEN)
            if self.person.read_only:
                raise Refused(f"You hold no right in people.yml, so this page is read-only for you. To change that, "
                              f"the owner adds {self.person.id} there.", HTTPStatus.FORBIDDEN)
            rule = body.get("rule")
            if not isinstance(rule, str):
                raise Refused("Send the rule.")
            forge, repo, lock = git() if git else (None, None, threading.Lock())
            with lock, pg.opened() as led:
                try:
                    done = core_proposals.propose_one(team.rules(), led, forge, repo, rule,
                                                      datetime.datetime.now(datetime.timezone.utc), self.person.name)
                except ValueError as e:
                    raise Refused(str(e), HTTPStatus.CONFLICT) from e
            return {"rule": done.rule, "title": done.title, "pull_request": done.ref,
                    "url": done.url or pull_url(done.ref), "held": done.held}

        def _pull_request(self, body: dict) -> dict:
            """POST /api/pull-request {files, title, notes}: the change opened as one pull request on the rules'
            repository, through the watch's git connection (STK-2976). Checked first as a save is (`Admin.proposed`);
            nothing is written to disk, and the owner's go merges it."""
            if team is None:
                raise Refused("A pull request opens from your stack's page, where you sign in with Multica. Here, Save "
                              "writes the files to .mandately/; commit them and open a pull request.",
                              HTTPStatus.FORBIDDEN)
            if self.person.read_only:
                raise Refused(f"You hold no right in people.yml, so this page is read-only for you. To change that, "
                              f"the owner adds {self.person.id} there.", HTTPStatus.FORBIDDEN)
            entries = body.get("files") if isinstance(body.get("files"), list) else []
            skilled = [e for e in entries if isinstance(e, dict) and e.get("skill")]
            if skilled:                         # a skill's setting (STK-4071): its SKILL.md, as a change of the skill
                if len(entries) != 1:
                    raise Refused("A skill's change opens alone: one skill's files, never beside rules files.")
                e = skilled[0]
                body = {**body, "skill": e["skill"], "create": bool(e.get("new")),
                        "files": [{"path": e.get("path"), "hash": e.get("hash"), "text": e.get("text")}]}
            if body.get("skill") is not None:
                return self._skill_pull_request(body)
            changes, files = admin.proposed(body)
            forge, repo, lock, many, one = self._forge(changes)
            paths = [f"{local.DIR}/{p}" for p in changes]
            held = bool(team.rules().sensitive(paths))
            title, text = pr_text(body.get("title"), body.get("notes"), paths, self.session.name or self.person.id,
                                  held, body.get("from"))
            branch = branch_for(changes)
            pr = self._open(repo, lock, many, one, dict(zip(paths, changes.values())), title, text, branch)
            ref = pr.get("ref")
            return {"pull_request": ref, "url": pr.get("url") or pull_url(ref), "branch": pr.get("branch") or branch,
                    "title": title, "held": held, "files": files}

        def _forge(self, changes: dict[str, str | None]):
            """(the watch's git connection, the rules' repository, the lock around its pass, its many-file and its
            one-file open) for a draft of `changes`; Refused, with nothing opened, when it cannot open one."""
            forge, repo, lock = git() if git else (None, None, threading.Lock())
            many = forge.propose_files if offers(forge, "propose_files") else None
            one = forge.propose if offers(forge, "propose") else None
            why = core_proposals._cannot(forge, repo)
            if why is None and not callable(many) and (len(changes) > 1 or None in changes.values()):
                why = "the git connection opens a pull request of one changed file only"
            if why is not None:
                raise Refused(f"Nothing was opened: {why}. Your draft stays on this page.", HTTPStatus.CONFLICT)
            return forge, repo, lock, many, one

        @staticmethod
        def _open(repo, lock, many, one, files: dict[str, str | None], title: str, text: str, branch: str) -> dict:
            """Open one pull request of `files` ({repository path: text}) on `branch`, under the watch's lock."""
            with lock:
                try:
                    if callable(many):
                        return many(repo, files, title, text, branch)
                    path, after = next(iter(files.items()))
                    return one(repo, path, after, title=title, body=text, branch=branch)
                except WritesOff as e:
                    raise Refused("Nothing was opened: the git connection's writes are off. Your draft stays on "
                                  "this page.", HTTPStatus.CONFLICT) from e
                except ValueError as e:
                    raise Refused(f"Nothing was opened: {e}.", HTTPStatus.CONFLICT) from e
                except Exception as e:  # noqa: BLE001 - the forge's own words, for the person who asked
                    raise Refused(f"The git connection refused it: {e}. Nothing new was opened; try again.",
                                  HTTPStatus.BAD_GATEWAY) from e

        def _skill_pull_request(self, body: dict) -> dict:
            """POST /api/pull-request {skill, files: [{path, hash, text}], title, notes}: a change to the text of the
            team's skill opened as one pull request of its files in its own folder (in skills/ or .claude/skills/),
            checked first as `mand skills` reads it (`Admin.skill_proposed`). It opens on its own branch, never in the
            Library's shared draft: a skill is no rules file, and the shared draft's check is the rules' loaders. The
            default pack's go paths hold `skills/*` and `.claude/skills/*`, so the owner's go merges a change in
            either."""
            name, changes, files, holders = admin.skill_proposed(body)
            _, repo, lock, many, one = self._forge(changes)
            paths = list(changes)
            held = bool(team.rules().sensitive(paths))
            title, text = skill_pr_text(name, body.get("title"), body.get("notes"), paths,
                                        self.session.name or self.person.id, held, holders)
            branch = branch_for(changes, f"skill-{name}")
            pr = self._open(repo, lock, many, one, changes, title, text, branch)
            ref = pr.get("ref")
            return {"pull_request": ref, "url": pr.get("url") or pull_url(ref), "branch": pr.get("branch") or branch,
                    "title": title, "held": held, "files": files, "skill": name, "holders": holders}

        def _goto(self, q: str) -> dict:
            """GET /api/goto?q=: what Go to finds for `q` (cli/goto.py): the ledger's issues from their stored read (core.reads),
            the board's own search as this person only for a text the ledger holds no issue for, the settings by
            their schemas' titles and keys, each a screen holds with its place there (`page.Screen.fields`), and
            the words with what each does. Screens and files are the page's."""
            if team is None:
                raise Refused("Go to reads your ledger, on your stack's page, where you sign in with Multica.",
                              HTTPStatus.NOT_FOUND)
            q = goto_cli.clean(q)
            policy = team.rules()
            with pg.opened() as led:
                kept, at = keeper.screen(led, goto_cli.KEY, policy.version, goto_cli.data)
            out = {"q": q, "issue": goto_cli.issues(kept["issues"], q) if q else [], "board": None,
                   "setting": goto_cli.matching_settings(q, held=[
                       {"file": f["file"], "key": f["key"], "title": f["title"], "help": f["help"], "place": f["place"]}
                       for f in fields()["fields"]]) if q else [],
                   "word": goto_cli.matching_words(goto_cli.words(policy), q) if q else [], "as_of": at,
                   "reading": keeper.reading(goto_cli.KEY)}
            if q and not out["issue"] and len(q) >= goto_cli.MIN_BOARD and team.reader is not None:
                try:                                    # a title the ledger lacks: the board's search, as this person
                    out["issue"], out["board"] = goto_cli.board_issues(team.reader(self.session.token), q), "searched"
                except (HttpError, TransportError, NotConnected, ValueError):
                    out["board"] = ("Mandately could not search your board just now, so only the issues the ledger "
                                    "holds are found.")
            return out

        def _words(self) -> dict:
            """GET /api/words: the words on the ledger in the last two weeks, the page's and the board's, those that
            wait for the watch's next pass first, each person by name where people.yml or the board gives one, and
            the control issue."""
            if team is None:
                return {"control": None, "words": []}
            policy = team.rules()
            with pg.opened() as led:
                # The recorded words from the page's snapshot, moved on by the feed when the keeper's lock is free,
                # else as the last screen read left it, read through this call's own connection: never wait for the
                # lock, which a screen's read holds while it computes, as every page asks again for its header and its
                # screen right after a pass (STK-4288, STK-4782). A word waiting for the pass is the ledger's, shown at
                # once.
                snap = keeper.moved_on(led)[0]
                said = core_words.trail(led, datetime.datetime.now(datetime.timezone.utc), history=snap.over(led))
                return {"control": control_issue(admin.folder, led),
                        "words": overview_cli.said(said, core_names.names(policy, led, team.names()))}

        def _watch(self) -> dict:
            """GET /api/watch: the bar's status, rules on or watch only and the watch's last pass (cli/overview.py)."""
            if team is None:
                raise Refused("The watch's last pass is on your stack's page.", HTTPStatus.NOT_FOUND)
            with pg.opened() as led:
                return overview_cli.bar(pg, led, control_issue(admin.folder, led), team.rules())

        def _make_control(self, body: dict) -> dict:
            """POST /api/control/make: Make the control issue, for a person who may release. The tagged issue on the
            board is found first, so a second press files nothing; else one is filed (core.control `ensure`) and its
            key kept on the ledger. Holds the watch's lock; needs the board's writes on."""
            if team is None:
                raise Refused("The control issue is made from your stack's page.", HTTPStatus.FORBIDDEN)
            policy = team.rules()
            who = policy.person(self.session.email.strip().lower())
            if who not in policy.owner and not policy.has_role(self.session.email.strip().lower(), "release"):
                raise Refused(MAY_MAKE_CONTROL, HTTPStatus.FORBIDDEN)
            conn, _, lock = board() if board else (None, None, threading.Lock())
            if conn is None:
                raise Refused("The watch has not reached your board yet, so nothing was made. Try again after its next "
                              "pass.", HTTPStatus.SERVICE_UNAVAILABLE)
            with lock, pg.opened() as led:
                try:
                    key, did, others = core_control.ensure(conn, led, control_issue(admin.folder, led))
                except WritesOff as e:
                    raise Refused(f"Your rules are not on yet, so Mandately posts nothing to your board. {e}. Nothing "
                                  "was made.", HTTPStatus.CONFLICT) from e
                except adapters_base.NotAllowed as e:
                    raise Refused("Multica refused this login a new issue. Nothing was made.",
                                  HTTPStatus.CONFLICT) from e
                except (ValueError, HttpError, TransportError) as e:
                    raise Refused(f"Your board did not take it: {str(e).rstrip('.')}.", HTTPStatus.BAD_GATEWAY) from e
            if key is None:
                raise Refused("Your board cannot file an issue from here. Name one as the board's control in "
                              "connections.yml, by pull request.", HTTPStatus.CONFLICT)
            return {"control": key, "did": did, "others": others}

        # --- the menu's counts and the page's push (the UI kit's plan, STK-4284, step 1) ---------------------------------------------
        def _counts(self) -> dict:
            """GET /api/counts: the number beside each item of the menu, every one at once, so each shows before its
            screen is opened: the rules' own (`counts`, each screen's `Screen.counts`), then each
            screen's own small read (`Screen.counted`), all on one read of the ledger (`page.Page.counting`), never a
            stored screen (STK-4782). A screen whose read is refused here (one that reads the ledger, on mand admin
            with no stack) counts nothing; one that failed is named in `failed`.
            {"counts": {view: n or None}, "failed": {screen: why}}."""
            mark = rules_mark(admin.folder)
            if RULES_COUNTS.get("mark") != mark:            # the rules alone: read again only when a file moved
                RULES_COUNTS.update(mark=mark, counts=counts(admin.folder))
            out = dict(RULES_COUNTS["counts"])
            failed, call = {}, self._call({})
            with pg.counting() as led:
                for s in page.found():
                    if s.counted is None:
                        continue
                    try:
                        out.update(s.counted(call, led))
                    except Refused:
                        continue
                    except Exception as e:      # noqa: BLE001 - one screen's count never hides the others'
                        failed[s.name] = str(e) or type(e).__name__
            return {"counts": out, "failed": failed}

        def _events(self) -> None:
            """GET /api/events: the page's push (cli/events.py), on the stack's page; with no stack, nothing streams
            (204)."""
            if team is None:
                return self._send(HTTPStatus.NO_CONTENT, b"", "text/plain; charset=utf-8")
            sid = self._sid()

            def signed_out() -> dict | None:
                if team.session(sid) is not None:
                    return None
                return {"error": "You are signed out. Sign in with Multica again.", "signed_in": False,
                        "scenario": "signed_out"}
            with shared_lock:
                mine = shared.setdefault(self.person.id if self.person else "", events_cli.Shared(hub))
            self._stream_head()
            try:
                events_cli.stream(self._write_line, hub, route_of, lambda: mine(lambda: self._counts()["counts"]),
                                  signed_out, gone=lambda: events_cli.reader_gone(self.connection))
            except (BrokenPipeError, ConnectionResetError, OSError):
                return                          # the page went away

        def _stream_from_stack(self) -> None:
            """/api/events on this machine's page pointed at the stack: the stack's stream, line by line."""
            self._stream_head()
            try:
                stack.stream(self.path, self._write_line)
            except (BrokenPipeError, ConnectionResetError, OSError):
                return

        def _stream_head(self) -> None:
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Accel-Buffering", "no")         # a proxy in front passes each line as it comes
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.end_headers()
            self.wfile.flush()

        def _write_line(self, data: bytes) -> None:
            self.wfile.write(data)
            self.wfile.flush()

        def _call(self, query: dict) -> page.Call:
            """One call to a screen, as its module reads it (`page.Call`)."""
            return page.Call(pg, self.session, self.person, query, self._sid())

        def _answer(self, call) -> None:
            if call is None:
                return self._json(HTTPStatus.NOT_FOUND, {"error": "No such call."})
            try:
                self._json(HTTPStatus.OK, call())
            except Refused as e:
                self._json(e.status, {"error": str(e)})

        def _asset(self, path: str) -> None:
            name = ASSETS.get(path)
            if name is None and path.startswith("/fonts/") and PART.fullmatch(path[7:]) and path.endswith(".woff2"):
                name = path[1:]
            if name is None and path.startswith(APP_ASSETS) and PART.fullmatch(path[len(APP_ASSETS):]):
                name = path[len("/"):]              # the app's built files (ui/, `npm run build`), by their hashed name
            elif name is None and page.app_route(path):
                name = APP_PAGE                     # an address of the app: its one page, which routes it
            f = STATIC / name if name else None
            if f is None or not f.is_file():
                return self._send(HTTPStatus.NOT_FOUND, b"Not found", "text/plain; charset=utf-8")
            body = f.read_bytes()
            ctype, cache, extra = TYPES.get(f.suffix, "application/octet-stream"), True, None
            if name.startswith(APP_ASSETS[1:]):
                # a built file's name carries its content's hash: a new build is a new name, so it is kept for good;
                # the app's page (index.html) stays no-cache, so a new build is seen at once
                cache = IMMUTABLE
                gz = f.with_name(f.name + ".gz")
                if f.suffix in GZIPPED and gz.is_file():
                    extra = {"Vary": "Accept-Encoding"}
                    if takes_gzip(self.headers.get("Accept-Encoding", "")):
                        body, extra["Content-Encoding"] = gz.read_bytes(), "gzip"   # gzipped once, at build
            self._send(HTTPStatus.OK, body, ctype, cache=cache, extra=extra)

    Handler.passed = staticmethod(passed)
    Handler.keeper, Handler.cap = keeper, cap
    return Handler


def serve(root: Path, port: int = 0, token: str | None = None, announce=print, *, bind: str = "127.0.0.1",
          team: signin.Team | None = None, folder: Path | None = None, refresh=None,
          rev: str = "HEAD", ledger=None, git=None, state: Path | None = None, ready=None,
          board=None, signing: tuple[Path, str] | None = None,
          keeper: core_reads.Keeper | None = None, stack: laptop.Stack | None = None) -> ThreadingHTTPServer:
    """The server, bound to `bind` (127.0.0.1 unless the stack's container says otherwise) and not yet serving: the
    caller runs `serve_forever`. Port 0 picks a free one. With `team`, the stack's page (`handler`), with `ledger` the
    ledger it keeps a person's word on and Overview reads, with `git` the git connection a Propose opens a pull request
    through, with `board` the board connection Try again now posts through, with `state` the folder of the watch's
    baseline, with `ready` the setup check the page runs, with `signing` the key the signed record is
    signed with, and with `stack` this machine's page pointed at the team's stack (`handler`, cli/laptop.py)."""
    admin = Admin(root, folder, rev)
    token = token or secrets.token_urlsafe(24)
    srv = ThreadingHTTPServer((bind, port), None)
    real = srv.server_address[1]
    srv.RequestHandlerClass = handler(admin, token, team, refresh, ledger, git, state, ready, board, signing, keeper,
                                      stack)
    srv.passed, srv.keeper = srv.RequestHandlerClass.passed, srv.RequestHandlerClass.keeper
    srv.cap = srv.RequestHandlerClass.cap
    if team is None:
        srv.url = f"http://127.0.0.1:{real}/#token={token}"
        announce(f"Rules in {admin.folder}, your stack at {stack.url}: {srv.url}" if stack else
                 f"Rules in {admin.folder}, on this machine only: {srv.url}")
    else:
        srv.url = f"http://127.0.0.1:{real}/"
        announce(f"The page listens on port {real}, behind a sign-in with Multica.")
    return srv


REFRESH_EVERY = 30.0        # the stack's page copies the merged rules again at most this often, in seconds


def serve_team(root: Path, into: Path, address: str, env: dict, announce=print, ledger=None,
               git=None, state: Path | None = None, ready=None, board=None) -> ThreadingHTTPServer:
    """The stack's page (`mand page`, STK-4709): the rules merged on main in `root`'s origin, copied into `into` (the
    page's own copy, so it never reads the watch's while a pass rewrites it), served at `address` (HOST:PORT) behind the
    Multica sign-in of the workspace connections.yml names. The watch fetches; the page only copies what was fetched.
    `ledger()` opens the watch's ledger, where a person's word given on the page waits for the next pass and which
    Overview reads; `git()` gives a git connection, the rules' repository and the lock around the watch's pass, for a
    Propose; `board()` a board connection, which of its writes are on and the same lock, for Try again now;
    `state` is the watch's state folder, where Overview finds the baseline; `ready()`, in a test, stands in for the
    setup check the page runs. The signed record is signed with the key MANDATELY_EXPORT_KEY names by
    its path, as MANDATELY_EXPORT_SIGNER (`signing_from`)."""
    host, _, port = address.rpartition(":")
    if not host or not port.isdigit():
        raise CliError(f"The page takes an address and a port, like 127.0.0.1:8780, not {address}.")
    team, refresh = _team(root, into, env, state)
    return serve(root, int(port), announce=announce, bind=host.strip("[]"), team=team, folder=into, refresh=refresh,
                 rev=f"origin/{local.main_branch(root)}", ledger=ledger, git=git, state=state, ready=ready, board=board,
                 signing=signing_from(env))


def _team(root: Path, into: Path, env: dict, state: Path | None):
    """(the stack's Team, the `refresh` that copies the rules merged on main into `into` at most every REFRESH_EVERY
    seconds), the rules copied once: `serve_team`'s."""
    lock, last, seen, policy = threading.Lock(), [0.0], [None], [None]

    def refresh(force: bool = False) -> None:
        with lock:
            if not force and time.monotonic() - last[0] < REFRESH_EVERY:
                return
            last[0] = time.monotonic()
            sha = _git(root, "rev-parse", "--verify", "-q", f"origin/{local.main_branch(root)}")
            if sha == seen[0] and policy[0] is not None:
                return                  # nothing merged since the last copy: the files stay as a reader sees them
            try:
                policy[0], seen[0] = local.load_rules(local.merged_rules(root, into, fetch=False)), sha
            except CliError:
                if policy[0] is None:
                    raise

    refresh(force=True)
    return signin.team_from(lambda: policy[0], local.load_connections(into), env, state=state), refresh


def options(verb, _rules_opts) -> None:
    p = verb("admin")
    p.add_argument("--port", type=int, default=8765, help="the port on 127.0.0.1 (default: 8765; 0 picks a free one)")
    p.add_argument("--stack", help="your stack's page address (default: MANDATELY_UI_URL, else "
                                   f"{laptop.DEFAULT}, the SSH tunnel mand up prints)")


def cmd_admin(args) -> int:
    root = _root(args)
    if not (root / local.DIR).is_dir():
        raise CliError(f"No {local.DIR}/ folder in {root}. Run mand init first, or run this in the repository that "
                       f"holds your rules.")
    stack = laptop.Stack(laptop.address(getattr(args, "stack", None), dict(os.environ)))
    try:
        srv = serve(root, args.port, announce=_out, stack=stack)
    except OSError as e:
        raise CliError(f"Port {args.port} on 127.0.0.1 is taken ({e.strerror}). Pass --port with another one, or 0.") \
            from e
    _out("It reads your stack once you sign in with Multica, edits the rules files on disk and commits nothing. "
         "Ctrl+C stops it.")
    try:
        srv.serve_forever()
    finally:
        srv.server_close()
    return 0


COMMANDS = {"admin": cmd_admin}
