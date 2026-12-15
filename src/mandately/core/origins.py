# SPDX-License-Identifier: BUSL-1.1
"""Where a value of the rules comes from (UI30; STK-5394, from cli/page.py, which every screen and the one setting
pattern read it through): `layers` reads a rules file as the team holds it and as the default pack does, and `origin`
names the layer whose value counts for one key, as core.policy `load` reads it, else Mandately's own default
(`own_default`, `OWN_DEFAULTS`; a table row's column, `column_default`, `COLUMN_DEFAULTS`). A key the loader takes from
the default pack whole where the team's file leaves it out is `PACK_KEYS`; a file the loader reads from the team's
folder alone, `OWN_ONLY`.
"""
from __future__ import annotations

import functools
import importlib
import re
from pathlib import Path
from typing import Any

from mandately.core.yamlio import yaml_load


# Where a value comes from (UI30), the layer every screen names: the team's own file; the default pack's, a file of
# packs/default/; or Mandately's own default, a value the engine supplies itself where neither sets the key, named by the
# file and the constant it comes from (`core/policy.py`, `ROUNDS`), never as the default pack (STK-3967).
TEAM, PACK, OWN_DEFAULT = "team", "default pack", "Mandately's own default"


COMPANY = "company"     # the layer above the team's: named, and empty until a second team (UI30)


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
    ("zones.yml", "hooks"): "runner/isolation.py KNOWN",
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
        "after", "waits_on", "parked", "until", "more_lands", "land_after", "after_kind", "public_pr")},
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
