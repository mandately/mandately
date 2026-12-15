# SPDX-License-Identifier: BUSL-1.1
"""Settings > Company on the stack's page (STK-3734; UI30 in the operating company's
docs/operating-company-runbook/11_ui_gaps.md, the canvas's AppSettings): the company's settings as one screen, each
field with where its value comes from. It is the home of what the Library's People, Impact classes, Models and prices,
Connections and Zones showed. People and rights and Impact classes are edited here (STK-4064): every key of people.yml
and classes.yml is a setting (`FIELDS`, the one pattern of shell.js `setting`, read from /api/where, `edits`), and the
People table's switches, Add a person and Add a right make their lines through the same change, a pull request. The
owner's paths and keys, prices and budgets, zones and words are edited in place too (STK-4065): each value is the same
pattern, read in its section's own call (`settings`), and a new model, budget, seat, zone or word is the same pattern
on a new key. Every section's Edit rules still opens today's editor (the Library's screens, and Files), kept until item
15 reads its parity. Nothing here writes: a change opens through /api/pull-request.

Notes: its seven items under Settings > Company in the menu are sections of its one view (`area:company:<section>`),
so the page frames it once; each section is its own address (/settings/company/<section>) and its own read (STK-5474,
`ROUTES`: /api/company for People, /api/company-<section> for each other), the part of the one stored read it draws
(`part`), so a section reads none of another's. The Library's People, Impact classes,
Models and prices and Connections have no place in the menu of their own: they draw under the section they edit
(shell.js `UNDER`), opened from its Edit rules, and a test opens them with `test_signin._view`, which calls `go` for a
view no menu item names. Where a value comes from is the loader's (core.policy `load`, `PACK_ROWS`): a key the loader
reads another way needs its row there, or this screen says the wrong layer counts.

`data(policy, folder, now)` reads the rules files as the loaders do, never a count of its own:

- people: people.yml, each person with the three rights and any the team adds (`roles`), the owner, the ids they also
  sign in as (`aliases`), the accounts that are agents (`agents`, which never sign in) and what each right beyond the
  three lets a person do (`rights`);
- classes: classes.yml `classes` in order, each with its name, whose word starts its work, lets its change merge and
  ships it, and the consent lines its issues name;
- paths: sensitive.yml, the paths that always need the owner's go, those no consent gives it, the free paths and the
  credential names a change adds only with its consent (`keys`);
- prices: prices.yml, each model's prices, each budget's caps (a pot where it `counts: approved`) and each seat;
- zones: zones.yml, each zone's containers, credentials by name, the places it may write and whether it may push;
- words: lifecycle.yml `words`, each team word and the command it stands for, with the right that command needs;
- connections: connections.yml, each connection's settings, never a secret's value;
- settings: what `/api/where` answers for each setting the four files edited in place hold (`held`, and each row of
  their tables, `rows`), read in the call of each one's section (`settings`), its own file's alone, so a section draws
  every field from its one read.

- edits: for people.yml and classes.yml, the settings the screen draws (`setting_keys`: a key, a row of a table the
  file holds, a block's keys) and the parts its tables change as the file writes them (`EDIT_DOC`), with `choices`,
  the values a picker offers where the schema leaves a text open, and each file's hash, so a change made on an older
  text is refused.

Every field says where its value comes from (`from`, UI30), as core.policy `load` reads it: the team's file counts.
people.yml, classes.yml, sensitive.yml and lifecycle.yml are required (core.policy `FILES`), so the default pack's file
is never read whole for them: a key the team's file leaves out is the engine's own default, except people.yml's per-key
rows (core.policy `PACK_ROWS`) and classes.yml `levels` (`PACK_KEYS`), which take the default pack's value. prices.yml is the one file here that falls back to
the default pack's whole, where the team has none. `counts` names the layer whose value counts, or None where neither
does and Mandately's own default applies (the field's `help` says it), named by the file and the constant it comes from
(`own_default`, `OWN_DEFAULTS`). That read is cli/page.py's (`layers`, `origin`), which every screen and the one
setting pattern share (STK-4063). A company layer above the team's waits for a second team (UI30), so no file holds
one yet; a person's own settings are the stack's database's (UI20), on Settings > You. Every row names the rule that
decides it, with its file and key (`rule`, UI31).
"""
from __future__ import annotations

import datetime
import functools
import hashlib
from contextlib import nullcontext
from pathlib import Path

from mandately.cli import page
from mandately.core import commands, schema
from mandately.core import policy as core_policy
from mandately.core.policy import PolicySet

TEAM, PACK, OWN_DEFAULT = page.TEAM, page.PACK, page.OWN_DEFAULT
PEOPLE, CLASSES, SENSITIVE, PRICES, ZONES, LIFECYCLE, GUIDES, CONNECTIONS = (
    "people.yml", "classes.yml", "sensitive.yml", "prices.yml", "zones.yml", "lifecycle.yml", "guides.yml",
    "connections.yml")
# The sections in the canvas's order, each with its file; Connections last, the Library's fifth screen.
SECTIONS = (("people", PEOPLE), ("classes", CLASSES), ("paths", SENSITIVE), ("prices", PRICES), ("zones", ZONES),
            ("words", LIFECYCLE), ("guides", GUIDES), ("connections", CONNECTIONS))
# The keys a section draws as its own table: every other key of the file is a field of its own.
TABLED = {PEOPLE: ("owner", "roles", "agents", "aliases", "rights"), CLASSES: ("classes",),
          PRICES: ("models", "caps", "subscriptions"), ZONES: ("zones",), GUIDES: ("guides",)}
SKIP = ("format",)                  # the file's layout, `mand upgrade`'s
# What the Library's Connections showed for each connection a file names, set or not (studio.js `lib:connections`): each
# stays here, beside any other key the file sets.
SHOWN = {"board": ("kind", "workspace", "control", "writes"),
         "git": ("kind", "repos", "issue_prefix", "deploys", "merges", "environments", "workflows", "writes"),
         "alerts": ("kind", "url", "project"), "cloud": ("kind", "writes")}
THREE = ("release", "go", "ship")
# Mandately's own default for each key a section draws as a field, and the keys the loader takes from the default pack
# whole: cli/page.py's, where every screen reads where a value comes from (tests/test_own_default.py holds them).
OWN_DEFAULTS, PACK_KEYS = page.OWN_DEFAULTS, page.PACK_KEYS
# The files edited in place, each with its section (STK-4065): every key their schema names is a setting here (`held`),
# but the file's `format` and, of lifecycle.yml, all but `words`, which other screens hold.
IN_PLACE = ((SENSITIVE, "paths"), (PRICES, "prices"), (ZONES, "zones"), (LIFECYCLE, "words"))
ONLY = {LIFECYCLE: ("words",)}


def rule(file: str, key: str) -> dict:
    return {"file": file, "key": key}


def version(policy: PolicySet, folder: Path) -> str:
    """What the screen is stored by: the rules' version and the two files it reads that the version leaves out."""
    extra = "".join(_text(folder, n) or "" for n in (ZONES, CONNECTIONS))
    return f"{policy.version} {hashlib.sha256(extra.encode()).hexdigest()[:16]}"


def _hash(text: str | None) -> str | None:
    """A file's hash as the setting pattern reads it (cli/admin.py `digest`): a change made on an older text is refused."""
    return None if text is None else hashlib.sha256(text.encode()).hexdigest()


def data(policy: PolicySet, folder: Path, now: datetime.datetime | None = None) -> dict:
    """Everything Settings > Company shows (above). It reads the rules only: `now` is the Keeper's, unused."""
    files = {name: _layers(folder, name) for _, name in SECTIONS}
    out = {"files": {name: {"own": f["own"], "pack": f["pack"] is not None, "counts": f["counts"],
                            "pack_file": f"packs/default/{name}", "hash": _hash(_text(folder, name))}
                     for name, f in files.items()},
           "fields": {name: fields(name, f, TABLED.get(name, ()) if name not in (LIFECYCLE, SENSITIVE, PRICES) else None)
                      for name, f in files.items() if name != LIFECYCLE},
           "people": people(policy, files[PEOPLE]),
           "classes": classes(policy, files[CLASSES]),
           "prices": prices(policy, files[PRICES]),
           "zones": zones(files[ZONES]),
           "words": words(policy, files[LIFECYCLE]),
           "guides": guides(files[GUIDES]),
           "rules": {"people": rule(PEOPLE, "roles"), "owner": rule(PEOPLE, "owner"), "agents": rule(PEOPLE, "agents"),
                     "aliases": rule(PEOPLE, "aliases"), "classes": rule(CLASSES, "classes"),
                     "paths": rule(SENSITIVE, "go_paths"), "models": rule(PRICES, "models"),
                     "caps": rule(PRICES, "caps"), "zones": rule(ZONES, "zones"), "words": rule(LIFECYCLE, "words"),
                     "guides": rule(GUIDES, "guides"), "connections": rule(CONNECTIONS, "board"), "load": rule("core/policy.py", "load")}}
    out["fields"][CONNECTIONS] = connections(files[CONNECTIONS])
    out["choices"] = choices(policy)
    out["edits"] = {name: edits(name, files[name]) for name in EDITED}
    return out


# --- where a value comes from (UI30) ---------------------------------------------------------------------------------
_text, _yaml, _layers, _get, plain = page.text_of, page.yaml_of, page.layers, page.get, page.plain
own_default, origin = page.own_default, page.origin


def _titled(node: dict | None) -> tuple[str, str]:
    node = node or {}
    return str(node.get("title") or ""), str(node.get("description") or "")


def fields(name: str, f: dict, tabled: tuple[str, ...] | None) -> list[dict]:
    """Each top-level key of `name`'s schema the section draws as a field (the tabled ones and `format` left out):
    its title and help from the schema (core.schema, the one definition of its keys), its value and where it comes
    from."""
    if tabled is None:
        return []
    props = (schema.expanded(name) or {}).get("properties") or {}
    out = []
    for key, node in props.items():
        if key in SKIP or key in tabled:
            continue
        title, help_ = _titled(node)
        out.append({"key": key, "title": title or key, "help": help_, **origin(name, f, key)})
    return out


# --- the sections ----------------------------------------------------------------------------------------------------
def people(policy: PolicySet, f: dict) -> dict:
    """Each person people.yml names, the owner first: the rights they hold (the owner every one of the three), the ids
    they also sign in as, and the agents' accounts, which never sign in. `rights` lists the three, then each right
    `roles` adds, with what it lets a person do (`rights`)."""
    rights = list(dict.fromkeys([*THREE, *policy.roles]))
    agents = set(policy.agents)
    names = [p for p in dict.fromkeys([*policy.owner, *(n for r in policy.roles.values() for n in r)])
             if p not in agents]
    also = {}
    for alias, who in policy.aliases.items():
        also.setdefault(who, []).append(alias)
    about = (f["team"] if f["own"] else f["pack"] or {}).get("rights") or {}
    rows = [{"id": p, "owner": p in policy.owner, "holds": [r for r in rights if p in policy.holders(r)],
             "signs_in_as": [p, *also.get(p, [])], "rule": rule(PEOPLE, "owner" if p in policy.owner else "roles")}
            for p in names]
    return {"rights": [{"right": r, "about": str(about.get(r) or ""), "rule": rule(PEOPLE, f"roles.{r}")}
                       for r in rights],
            "people": rows,
            "agents": [{"id": a, "also": also.get(a, []), "rule": rule(PEOPLE, "agents")} for a in policy.agents],
            "from": {k: origin(PEOPLE, f, k) for k in TABLED[PEOPLE]}}


def classes(policy: PolicySet, f: dict) -> list[dict]:
    """classes.yml's classes in order, each with whose word starts its work, lets its change merge and ships it (as the
    engine read them: `review` where a merge reaches a state), and the consent lines its issues' blocks name."""
    return [{"key": k, "name": c.name, "start": c.start, "merge": c.merge, "ship": c.ship, "reach": c.reach,
             "consent": list(policy.consent_kinds.get(k, ())),
             "default": k == policy.default_class, "rule": rule(CLASSES, f"classes.{k}"),
             "from": origin(CLASSES, f, f"classes.{k}")}
            for k, c in policy.classes.items()]


def prices(policy: PolicySet, f: dict) -> dict:
    """prices.yml as the loader read it: the currency, each model's prices with where each was read and when, each
    budget's caps (a pot counts the paid steps approved from it, core.spend `is_pot`) and each seat."""
    doc = f["team"] if f["own"] else f["pack"] or {}
    models = doc.get("models") if isinstance(doc.get("models"), dict) else {}
    caps = doc.get("caps") if isinstance(doc.get("caps"), dict) else {}
    seats = doc.get("subscriptions") if isinstance(doc.get("subscriptions"), dict) else {}
    keep = lambda spec, keys: {k: plain(spec.get(k)) for k in keys if isinstance(spec, dict)}     # noqa: E731
    return {"currency": policy.currency,
            "models": [{"model": str(m), **keep(p, (*core_policy.PRICE_KINDS, "source", "as_of")),
                        "rule": rule(PRICES, f"models.{m}")} for m, p in models.items()],
            "caps": [{"budget": str(b), **keep(c, ("month", "task", "warn", "counts")),
                      "pot": isinstance(c, dict) and c.get("counts") == "approved", "rule": rule(PRICES, f"caps.{b}")}
                     for b, c in caps.items()],
            "seats": [{"seat": str(s), **keep(c, ("list", "billed", "provider", "plan")), "rule": rule(PRICES, f"subscriptions.{s}")}
                      for s, c in seats.items()],
            "from": {k: origin(PRICES, f, k) for k in TABLED[PRICES]}}


def zones(f: dict) -> dict:
    """zones.yml's zones: which containers each is, the credentials it may hold by name, where it may write and
    whether it may push. The default pack has none: agents run wherever their runtime starts them."""
    doc = f["team"] if f["own"] else f["pack"] or {}
    zs = doc.get("zones") if isinstance(doc.get("zones"), dict) else {}
    rows = []
    for z, spec in zs.items():
        spec = spec if isinstance(spec, dict) else {}
        match = spec.get("match") if isinstance(spec.get("match"), dict) else {}
        rows.append({"zone": str(z), "label": match.get("label"), "name": match.get("name"),
                     "keys": [str(k) for k in spec.get("keys") or []], "writes": [str(w) for w in spec.get("writes") or []],
                     "push": spec.get("push") is True, "rule": rule(ZONES, f"zones.{z}")})
    return {"zones": rows, "from": origin(ZONES, f, "zones")}


def words(policy: PolicySet, f: dict) -> dict:
    """lifecycle.yml `words`: each team word, the command it stands for and the class of work it sets, with the right
    that command needs (people.yml), as core.commands reads a word."""
    rows = []
    for w, cmd in sorted((policy.words or {}).items()):
        right = policy.right(w)
        rows.append({"word": w, "command": cmd, "class": policy.word_class.get(w),
                     "right": right, "holders": policy.holders(w) if right is not None else [],
                     "rule": rule(LIFECYCLE, f"words.{w}")})
    return {"words": rows, "own": sorted(commands.COMMANDS), "from": origin(LIFECYCLE, f, "words")}


def guides(f: dict) -> dict:
    """guides.yml's guides, the team's file else the default pack's (cli/init.py `load_guides`), in order: each one's
    name, title and description, and its starter files by path, never their text (STK-5766)."""
    doc = f["team"] if f["own"] else f["pack"] or {}
    rows = doc.get("guides") if isinstance(doc.get("guides"), list) else []
    return {"guides": [{"name": str(g.get("name") or ""), "title": str(g.get("title") or ""),
                        "starter": [str(p) for p in g.get("starter") or {}], "rule": rule(GUIDES, f"guides.{i}")}
                       for i, g in enumerate(rows) if isinstance(g, dict)],
            "from": origin(GUIDES, f, "guides")}


def connections(f: dict) -> list[dict]:
    """connections.yml one level down: each connection's settings as fields, the Library's (`SHOWN`) whether set or not,
    never a secret's value (the file names each by its environment variable only)."""
    props = (schema.expanded(CONNECTIONS) or {}).get("properties") or {}
    doc = f["team"] if f["own"] else f["pack"] or {}
    out = []
    for block, node in props.items():
        if block in SKIP or not isinstance(doc.get(block), dict):
            continue
        title, _ = _titled(node)
        inner = node.get("properties") or {}
        for key in dict.fromkeys([*SHOWN.get(block, ()), *doc[block]]):
            sub = inner.get(key) or {}
            t, help_ = _titled(sub)
            out.append({"block": block, "block_title": title or block, "key": f"{block}.{key}", "title": t or key,
                        "help": help_, **origin(CONNECTIONS, f, f"{block}.{key}")})
    return out


# --- what the screen changes (STK-4064): people.yml and classes.yml, each key a setting ----------------------------------
EDITED = (PEOPLE, CLASSES)
# The parts of a file the screen's own tables change in place (a right's switch, Add a person, the standing rows), as
# the file writes them: each change is made on the file as it is, so a table reads the lists it changes from here.
EDIT_DOC = {PEOPLE: ("owner", "roles", "aliases", "agents", "rights"), CLASSES: ("levels", "standing")}


def schema_keys(name: str) -> tuple[str, ...]:
    """The keys of `name`'s schema a screen holds: every one but the file's layout (`SKIP`, Files only)."""
    return tuple(k for k in (schema.expanded(name) or {}).get("properties") or {} if k not in SKIP)


def setting_keys(name: str, f: dict) -> list[list[str]]:
    """The settings the screen draws for `name`, each a key's path as /api/where takes it: a key the field draws whole;
    a table of `x-map` rows one setting per row the file holds where its value counts (`roles.release`, `classes.C`,
    `levels.D` from the default pack while the file has no `levels`), and people.yml `rights` a row for each right
    `roles` adds beyond the three, said or not; a block its keys (`consent_fix.role`)."""
    out = []
    for key in schema_keys(name):
        node = schema.at_path(name, [key]) or {}
        if node.get("x-map"):
            value = origin(name, f, key)["value"]
            rows = [str(e) for e in (value if isinstance(value, dict) else {})]
            if (name, key) == (PEOPLE, "rights"):                  # each right the team adds, said or not yet
                roles = origin(name, f, "roles")["value"]
                rows += [str(r) for r in (roles if isinstance(roles, dict) else {}) if r not in THREE and str(r) not in rows]
            out += [[key, r] for r in rows]
        elif node.get("type") == "object" and node.get("properties"):
            out += [[key, str(k)] for k in node["properties"]]
        else:
            out.append([key])
    return out


def edits(name: str, f: dict) -> dict:
    """What the screen needs to change `name` in place: the settings it draws (`setting_keys`) and the parts its own
    tables change, as the team's file writes them (`EDIT_DOC`; None where the file leaves a key out)."""
    doc = f["team"] if f["own"] else {}
    return {"keys": setting_keys(name, f), "doc": {k: plain(doc.get(k)) for k in EDIT_DOC[name]}}


def choices(policy: PolicySet) -> dict:
    """The values a picker offers where the schema leaves a text open: whose word starts, merges and ships a class
    (`alone`, the owner and each right people.yml names; a merge also `review`), a class by its key, and the rights.
    A value the file holds that is none of these stays among them on the screen, so nothing is lost; a lifecycle.yml
    state a class merges at is written in Files."""
    rights = list(dict.fromkeys([*THREE, *policy.roles]))
    return {"start": [core_policy.ALONE, "owner", *rights], "merge": [core_policy.ALONE, core_policy.REVIEW, "owner", *rights],
            "ship": [core_policy.ALONE, "owner", *rights], "class": list(policy.classes), "right": rights,
            "agents": list(policy.agents)}


# Every key of people.yml and classes.yml is a setting on its section (guard 5.4 reads them; `format` is Files only,
# cli/admin.py `FILES_ONLY`); a class's opens under its row's Change.
FIELDS = tuple(page.Field(name, (key,), "area:company", section, part="row" if (name, key) == (CLASSES, "classes") else "")
               for section, name in (("people", PEOPLE), ("classes", CLASSES)) for key in schema_keys(name))


# --- the settings edited in place (STK-4065) --------------------------------------------------------------------------
def held(name: str) -> list[tuple[tuple[str, ...], bool]]:
    """Each key of `name`'s schema the screen draws as a setting, in the schema's order, with whether it is a table
    (`x-map`) whose rows are each a setting: a block's keys one by one (sensitive.yml `steward.canary.issue`), never the
    file's `format`, and of lifecycle.yml its `words` only (`ONLY`)."""
    out: list[tuple[tuple[str, ...], bool]] = []

    def walk(node: dict, at: tuple[str, ...]) -> None:
        for key, sub in (node.get("properties") or {}).items():
            if not at and (key in SKIP or key not in ONLY.get(name, (key,))):
                continue
            path = (*at, key)
            sub = schema.at_path(name, list(path)) or sub
            if sub.get("type") == "object" and sub.get("properties") and not sub.get("x-map"):
                walk(sub, path)
            else:
                out.append((path, bool(sub.get("x-map"))))
    walk(schema.expanded(name) or {}, ())
    return out


def rows(name: str, f: dict, table: tuple[str, ...]) -> list[tuple[str, ...]]:
    """Each row of a table as the loader reads it (the team's file, else the default pack's), as a setting's key."""
    doc = f["team"] if f["own"] else f["pack"] or {}
    found, _ = _get(doc, table)
    return [(*table, str(k)) for k in found] if isinstance(found, dict) else []


key_of = page.key_of               # a setting's place in `settings`: `JSON.stringify([file, ...key])`
_SETTINGS: dict = {}


def settings(admin, folder: Path, stored: str, name: str) -> dict:
    """What `/api/where` (cli/admin.py `Admin.where`) answers for each setting of `name`, a file edited in place
    (`IN_PLACE`), and each row of its tables, by `key_of`: one read for its section, kept while the rules are the same
    (`stored`; cli/page.py `wheres`)."""
    return page.wheres(admin, lambda: [(name, at) for key, table in held(name)
                                       for at in (rows(name, _layers(folder, name), key) if table else [key])],
                       (id(admin), stored), _SETTINGS.setdefault(name, {}))


# --- the page's calls (cli/page.py) ------------------------------------------------------------------------------------
# Each section its own read at its own route (STK-5474): People at /api/company, each other at /api/company-<section>,
# each the part of the one stored read it draws (`part`): beside its file's entry and rules, its own part (`DRAWS`).
ROUTES = {sec: "/api/company" + ("" if sec == "people" else f"-{sec}") for sec, _ in SECTIONS}
DRAWS = {"people": ("people", "choices", "edits"), "classes": ("classes", "choices", "edits"), "prices": ("prices",),
         "zones": ("zones",), "words": ("words",), "guides": ("guides",), "connections": ("fields",)}


def kept(pg, policy: PolicySet):
    """Settings > Company as the page keeps it (core.reads): the rules alone, stored by `version`."""
    return "company", lambda snap, now: data(policy, pg.folder, now)


def part(found: dict, sec: str) -> dict:
    """What section `sec` draws of Company as stored: its file's `files` entry and `rules`, and its parts (`DRAWS`),
    `fields` and `edits` its file's alone."""
    file = dict(SECTIONS)[sec]
    mine = lambda v: {k: x for k, x in v.items() if file in (k, isinstance(x, dict) and x.get("file"))}  # noqa: E731
    return {"files": mine(found["files"]), "rules": mine(found["rules"]),
            **{k: mine(found[k]) if k in ("fields", "edits") else found[k] for k in DRAWS.get(sec, ())}}


def named(found: dict, names: dict[str, str], agents: dict[str, str]) -> dict:
    """Company as stored, with each person named as the header names them (`names`: cli/page.py `Page.known`, by
    core.names `name_of`'s rule, "Ann", never the login "annsmith") and each agent's account by the name the stack
    knows it by (`agents`: core.names `agent_names`, "Lander"), each keeping its id; `name` is None where neither knows one."""
    p = found["people"]
    return {**found, "people": {**p, "people": [{**r, "name": names.get(r["id"])} for r in p["people"]],
                                "agents": [{**a, "name": agents.get(a["id"])} for a in p["agents"]]}}


def api_company(call, sec: str = "people") -> dict:
    """GET /api/company and each section's route (`ROUTES`): a section of Settings > Company (`part` of `data`), read-only
    with where each value comes from, stored per `version`. People's each person and agent's account also carries its
    name (`named`), and a section edited in place the settings of its file (`settings`), each read in the request;
    whether this person may change a rule the page answers from their session (admin/shell.js `mayUse`, STK-3975).
    `mand admin` on a laptop reads the rules alone, and names by people.yml's `aliases` alone."""
    from mandately.core import names as core_names
    pg, file = call.page, dict(SECTIONS)[sec]
    policy = pg.rules_here() if pg.team is None else pg.team.rules()
    stored = version(policy, pg.folder)
    with nullcontext() if pg.team is None else pg.opened() as led:
        out = data(policy, pg.folder) if led is None else call.served(led, kept(pg, policy), stored)
        if sec == "people":
            out = named(out, pg.known(policy, led) if led else {r["id"]: core_names.name_of(policy, r["id"], r["id"])
                                                                 for r in out["people"]["people"]},
                        core_names.agent_names(policy, led))
    return {**part(out, sec), "read": led is not None, **{k: out[k] for k in ("as_of", "reading") if k in out},
            **({"settings": settings(pg.admin, pg.folder, stored, file)} if file in dict(IN_PLACE) else {})}


def counted(call, _ledger=None) -> dict:
    """The number beside each counted section in the menu (/api/counts, cli/page.py `Screen.counted`): the rules' own
    counts the Library's screens gave before (cli/admin.py `counts`, company.js before the kit)."""
    from mandately.cli import admin as admin_cli
    have = admin_cli.library_counts(call.page.folder)
    return {f"area:company:{sec}": have.get(lib) for sec, lib in (("people", "lib:people"), ("classes", "lib:classes"),
                                                                  ("prices", "lib:models"),
                                                                  ("connections", "lib:connections"))}


SCREEN = page.Screen("company", counted=counted, paths={f"area:company:{s}": f"/settings/company/{s}" for s, _ in SECTIONS},
                     views=("area:company",), get={r: functools.partial(api_company, sec=s) for s, r in ROUTES.items()},
                     fields=FIELDS + tuple(page.Field(name, key, "area:company", section, part="row" if table else "")
                                           for name, section in IN_PLACE for key, table in held(name))
                     + (page.Field(GUIDES, ("guides", "[]"), "area:company", "guides"),),     # each guide, at rest
                     kept=tuple(page.Kept(kept, r, version=lambda pg, policy, led: version(policy, pg.folder),
                                          reads=("agent", "mark:ui:word:") if s == "people" else ())
                                for s, r in ROUTES.items()))
