# SPDX-License-Identifier: BUSL-1.1
"""Zones: where agents run on a team's machine, and what each place may hold, as `.mandately/zones.yml`.

    zones:
      worker:
        match: {label: mandately.zone=worker}   # the containers that are this zone: a docker label, or {name: <glob>}
        keys: [ANTHROPIC_API_KEY, MULTICA_TOKEN]  # the credentials it may hold, by name; no value is ever written here
        writes: [/home/agent/repos, /home/agent/multica_workspaces]  # the only places inside it that it may write
        push: false                               # whether it may hold a push credential (default false)

A mistake names the file and the key, as the other rules files do.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml

from mandately.core import schema
from mandately.core.policy import PolicyError
from mandately.core.yamlio import yaml_load

FILE = "zones.yml"


@dataclass(frozen=True)
class Zone:
    name: str
    label: str | None = None            # key=value: a container carrying this label is in the zone
    pattern: str | None = None          # a glob over container names
    keys: tuple[str, ...] = ()
    writes: tuple[str, ...] = ()
    push: bool = False


def load(directory: str | Path) -> list[Zone]:
    """The zones in `directory/zones.yml`; empty when the team has not named any."""
    p = Path(directory) / FILE
    if not p.is_file():
        return []
    try:
        doc = yaml_load(p.read_text()) or {}
    except yaml.YAMLError as e:
        raise PolicyError(f"{FILE}: not valid YAML ({e})") from e
    try:
        doc = schema.read(FILE, doc)        # each key's shape: admin/schemas/zones.yml.json
    except schema.Invalid as e:
        raise PolicyError(str(e)) from None
    # the schema reads a list there as the page's rows; a zone with nothing after it is a zone without `match`
    if isinstance(doc["zones"], list):
        raise PolicyError(f"{FILE}: `zones` maps each zone's name to what it may hold")
    out = []
    for name, spec in doc["zones"].items():
        match = spec["match"]
        if len(match) != 1:
            raise PolicyError(f"{FILE}: zones.{name}.match is one of {{label: key=value}} or {{name: <glob>}}")
        out.append(Zone(str(name), label=match.get("label"), pattern=match.get("name"),
                        keys=tuple(spec.get("keys") or ()), writes=tuple(spec.get("writes") or ()),
                        push=bool(spec.get("push"))))
    return out
