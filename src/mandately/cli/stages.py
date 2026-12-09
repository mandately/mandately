# SPDX-License-Identifier: BUSL-1.1
"""Flows > Projects on the stack's page (STK-3721; UI7, UI8, UI9, UI25 and UI30 in the operating company's
docs/operating-company-runbook/11_ui_gaps.md, the canvas's AppFlowsProjects): the stages every project moves through,
each value with where it comes from. A stage's exit words, whose word they are by class, what it turns on and how long a
project may stay are each a setting in place (shell.js `setting`, STK-4066), shown by Edit rules: a change is a pull
request of playbooks.yml (`HELD`); a stage's name and order change in Files. Nothing here writes.

`data(policy, ledger, now)` reads, over the snapshot (core.reads), what the rules say and the watch keeps, never a count
of its own:

- stages: playbooks.yml `projects.stages` in order (core.projects `stages`): each stage's exit words, whose word they
  are for each class of classes.yml (`who`, read for every class, as core.playbooks reads it), the optional phases it
  turns on, the days a project may stay and the stage it moves on to. Each of those fields says where its value comes
  from (`from`, UI30): its layer (`team`, the team's own playbooks.yml; `default pack`, the default pack's file, read
  when the team has none; Mandately's own default, the path core/playbooks.py `PATH` gives a file without `projects`),
  its file and its key, and whether that key is set there;
- at each stage, the projects there now (`now`, core.checks `stage`, of the projects the watch read a block for) and its
  last 90 days (`evidence`, core.metrics `stages`: the projects at it, the median days of the stays that ended);
- connect: the projects the watch read a `## Outcomes` block for (each opens its row at the stage the block names,
  core.checks `STARTED`), how many of those carry an outcome list, and how many are at a stage the path does not name,
  with those stages (`elsewhere_at`): the line names them, since the card above it shows the stage drawn, never a
  project's block (STK-3975: the made week's projects are at `build`, which the default pack lacks, and the line read
  as wrong beside the card's `stage: new development`);
- classes: classes.yml's, in order, each with its name, for the class switch.

`ledger` None is mand admin on a laptop: the rules only, `read` False. Every row names the rule that decides it, with
its file (`rule`, UI31).

Its calls (cli/page.py): `/api/flows-projects` is Flows > Projects (STK-3721): the stages every project moves through,
read-only, each field with where its value comes from, the projects at each stage now and its last 90 days; `mand admin`
on a laptop reads the rules alone.

For a change here: it reads the stages, each field with where its value comes from (`origins`: the team's
playbooks.yml, the default pack's file when the team has none, or Mandately's own default, core/playbooks.py `PATH`,
for a file without `projects`); a stage's field is the one setting (`/api/where`, `/api/setting`) at its place in the
list, `projects.stages.<n>.<key>`, so a test of a stage's edit asks those (tests/screens/test_stages.py). A file
without `projects` has no list to change: Edit rules says so and opens Files. It is stored per rules version, not per
control issue.
"""
from __future__ import annotations

from datetime import datetime, timezone

from mandately.cli import page
from mandately.core import checks, metrics
from mandately.core import playbooks as core_playbooks
from mandately.core import policy as core_policy
from mandately.core import projects
from mandately.core.ledger import Ledger
from mandately.core.policy import PolicySet
from mandately.core.yamlio import yaml_load

FILE = core_playbooks.FILE
FIELDS = ("exit", "who", "turns_on", "stay")
TEAM, PACK, OWN_DEFAULT = page.TEAM, page.PACK, page.OWN_DEFAULT
ENGINE = "core/playbooks.py"     # a team file without `projects`: the path is the engine's `PATH`, turning nothing on


def rule(file: str, key: str) -> dict:
    return {"file": file, "key": key}


def data(policy: PolicySet, ledger: Ledger | None, now: datetime) -> dict:
    """Everything Flows > Projects shows (above); `ledger` None reads the rules alone."""
    path = projects.stages(policy)
    where = origins(policy, [s["name"] for s in path])
    out = {"read": ledger is not None, "classes": [{"key": k, "name": c.name} for k, c in policy.classes.items()],
           "stages": [{**s, "who": projects.who_ends(policy, s), "from": where[s["name"]]} for s in path],
           "rules": {"stages": rule(FILE, "projects.stages"), "moved": rule("core/projects.py", projects.MOVED),
                     "stay": rule("core/projects.py", "projects.stay"), "block": rule("core/checks.py", checks.STARTED),
                     "evidence": rule("core/metrics.py", "stages"), "classes": rule("classes.yml", "classes")}}
    if ledger is None:
        return out
    names = projects.names(ledger)
    at = {n: checks.stage(n, ledger) for n in names}
    evidence = metrics.stages(policy, ledger, now - projects.WINDOW, now)
    for s in out["stages"]:
        s["now"] = sum(1 for st in at.values() if st == s["name"])
        s["evidence"] = evidence.get(s["name"])
    off = [st for st in at.values() if st and st not in {s["name"] for s in path}]
    out["connect"] = {"projects": len(names), "listed": sum(1 for n in names if checks.outcome_list(n, ledger)),
                      "elsewhere": len(off), "elsewhere_at": sorted(set(off))}
    return out



def origins(policy: PolicySet, names: list[str]) -> dict[str, dict]:
    """Where each stage's fields come from (UI30): {stage: {field: {layer, file, key, set}}}, and for `who` the key of
    each class (`who.<class>`, or `who.*` where the stage gives no line for it)."""
    raw = policy.source.get(FILE)
    layer = TEAM
    if raw is None:                             # the team has none: the default pack's file is read whole
        raw, layer = (core_policy.DEFAULT_PACK / FILE).read_text(), PACK
    doc = yaml_load(raw) or {}
    stages = (doc.get("projects") or {}).get("stages") if isinstance(doc.get("projects"), dict) else None
    old = doc.get("stages") if isinstance(doc.get("stages"), dict) else None
    out = {}
    for i, name in enumerate(names):
        if isinstance(stages, list):            # the file's own path: each field where the file has it
            spec = next((s for s in stages if isinstance(s, dict) and s.get("name") == name), {})
            at = f"projects.stages[{i}]"
            out[name] = {f: _at(layer, FILE, f"{at}.{f}", f in spec) for f in FIELDS}
            given = spec.get("who")                 # by class, or one line for every class
            out[name]["who_by"] = {k: _at(layer, FILE, f"{at}.who" if isinstance(given, str) else
                                          f"{at}.who.{k if k in given else '*'}", True) if given else
                                   _at(layer, FILE, f"{at}.who", False) for k in policy.classes}
            continue
        # No `projects`: the engine's path (core/playbooks.py PATH), an old `stages` mapping naming what each turns on.
        at = f"PATH.{name}"
        out[name] = {f: _at(OWN_DEFAULT, ENGINE, f"{at}.{f}", f in core_playbooks.PATH.get(name, {})) for f in FIELDS}
        out[name]["who_by"] = {k: _at(OWN_DEFAULT, ENGINE, f"{at}.who.*", "who" in core_playbooks.PATH.get(name, {}))
                               for k in policy.classes}
        if old is not None:
            out[name]["turns_on"] = _at(layer, FILE, f"stages.{name}", name in old)
    return out


def _at(layer: str, file: str, key: str, given: bool) -> dict:
    return {"layer": layer, "file": file, "key": key, "set": given}


# --- the page's calls (cli/page.py) ------------------------------------------------------------------------------------
def kept(pg, policy: PolicySet):
    """Flows > Projects as the page keeps it (core.reads), with the rules' version alone."""
    return "flows-projects", lambda snap, now: data(policy, snap, now)


def api_flows_projects(call) -> dict:
    """GET /api/flows-projects: Flows > Projects (`data`), the stages read-only with where each value comes from, and
    on the stack the projects at each and its last 90 days. `mand admin` on a laptop reads the rules alone (`read`
    False)."""
    pg = call.page
    if pg.team is None:
        return data(pg.rules_here(), None, datetime.now(timezone.utc))
    policy = pg.team.rules()
    with pg.opened() as led:
        return call.served(led, kept(pg, policy), policy.version)


# Each stage's settings (STK-4066), a row of the list as `[]`, drawn for the stage chosen while Edit rules is on; its name
# is Files only (cli/flows.py `FILES_ONLY`).
HELD = tuple(page.Field(FILE, ("projects", "stages", "[]", *k), "area:flows-projects", part="stage")
             for k in (("exit",), ("who", "[]"), ("turns_on",), ("stay",)))

SCREEN = page.Screen("stages", paths={"area:flows-projects": "/flows/projects"},
                     views=("area:flows-projects",), get={"/api/flows-projects": api_flows_projects},
                     kept=(page.Kept(kept, "/api/flows-projects"),), fields=HELD,
                     not_built={"milestones": {"what": "milestones, a follow-up of the plan", "issue": "STK-3822"}})
