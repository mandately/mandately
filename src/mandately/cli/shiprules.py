# SPDX-License-Identifier: BUSL-1.1
"""Flows > Ships on the stack's page (STK-3724; UI4 and UI30 in the operating company's
docs/operating-company-runbook/11_ui_gaps.md, the canvas's AppFlowsShips): how merged work reaches users, each value
with where it comes from. ship.yml is edited in place (STK-4069, outcome 2's item 7): each of its values is the one
setting pattern (shell.js `setting`, STK-4063), whose change opens as a pull request; nothing here writes, and
core.shipper, which runs it, is read only through the rules it reads.

`data(policy, folder, conns, ledger, now)` reads what the rules say and, on the stack, what the watch keeps over the
snapshot (core.reads), never a count of its own:

- the path: merged on main, the daily departure (schedule.yml `jobs.departure`, `schedule.load`: the team's file, else
  the default pack's), a person's `ship` (classes.yml `ship` for each class, whose holders are people.yml's), the
  preflight (ship.yml `preflight`), the deploy (connections.yml `git.deploy_workflows`) and the live check (ship.yml
  `smoke`);
- the planes (ship.yml `planes`): each one's paths, whose word its changes need (`needs`, `word`), its deploy workflow
  and that workflow's environment (connections.yml), and the live checks read for it (`smoke` rows for its workflow or
  for every one);
- decide: the departure's time, how long a deploy has (`deploy.within_min`), what an ask after a failure recommends
  (`deploy.recommend`); connect: where deploys run (connections.yml `git`: each repository's deploy workflows, and the
  environments a deployment counts in);
- advanced, read-only: selection.yml's train tables (core.selection TRAIN_ISSUE, the team's own: the default pack has
  none), ship.yml `candidate`, `deploy.owed`, `deploy.steps`, `never_deploys`, `pin`, `asks_again` and `train.kinds`;
- on the stack, the trains on the ledger in each state now (lifecycle.yml `ship.states`) and the requests that wait on
  main for a `ship` (core.shipper `waiting` with the watch's git connection, cli/page.py `Page.forge`: only in the
  repositories it deploys, as Work > Ships and the departure count them).

Each value says where it comes from (`from`, UI30): its layer (`team`, the team's own file; `default pack`, the default
pack's file, read where the team has none; Mandately's own default, the engine's, named by its file and constant, such
as core/policy.py `ALONE`), its file, its key, and whether that key is set there. Every row names the rule that
decides it, with its file (`rule`, UI31). `ledger` None is mand admin on a laptop: the rules only, `read` False.

Its calls (cli/page.py): `/api/flows-ships` is Flows > Ships (STK-3724): the ship path, the planes, the departure,
preflight, deploy and live check, read-only, each value with where it comes from, and the trains in each state now.

What it changes (`FIELDS`, a row's part as `[]`): a plane's paths, whose word, its note and its deploy workflow;
the preflight's checks, waits and runs; a deploy's minutes, its words for an end, the rows its run must show, what is
owed and what a failed live check recommends; each live check; the release candidates; never_deploys, pin, asks_again,
alone_wait_h and the train's kinds; `FILES_ONLY` names each key of ship.yml it draws as no field, with why. A row of a table is
one setting (cli/admin.py `control`: an `x-map` row, or a list's row by its place, `smoke.0`), Add a plane is the
setting on a new key, and a new row of a list (Add a live check, a run, a step, a candidate) is the setting of that row
whose change sets the whole list (`ops`). `settings` is what `/api/where` answers for each key the screen draws, read in
the call and kept while ship.yml and connections.yml are the same, so the screen draws every field from one read. The
page's check refuses a row that names a deploy workflow the git connection lacks (`lacking`, `page.Screen.checks`),
which no loader reads: ship.yml and connections.yml load apart. The departure's time is schedule.yml's (Flows > Loops,
item 8), each class's `ship` is Settings > Company's and the deploy workflows are Settings > Integrations': each links
there. Edit rules under Advanced opens ship.yml's page in Settings > Files, its file's own; the editor before this
screen has no address since mandately d65db2f9 (STK-4288, after outcome 2's parity read, STK-4077).

For a change here: it reads ship.yml, schedule.yml's departure, classes.yml `ship`, connections.yml's deploy workflows
and selection.yml's train tables, read-only, stored per rules version like Flows > Projects; the default pack has no
ship.yml, so the headless check frames its empty state, and its tests give a scenario a team's own files by
parametrizing `scenario_files` directly (`FLOWS_SHIP_FILES`, tests/screens/test_shiprules.py). A connections.yml
repository's `deploy_workflows` is a file or a list of entries, never one mapping: the schema refuses `{workflow: ...}`
alone.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import yaml

from mandately.cli import page
from mandately.core import schedule, selection, shipper
from mandately.core import policy as core_policy
from mandately.core.ledger import Ledger
from mandately.core.policy import PolicySet
from mandately.core.yamlio import yaml_load

TEAM, PACK, OWN_DEFAULT = page.TEAM, page.PACK, page.OWN_DEFAULT
SHIP, SCHEDULE, CLASSES, SELECTION, CONNECTIONS = "ship.yml", schedule.FILE, "classes.yml", "selection.yml", \
    "connections.yml"
ENGINE = "core/policy.py"           # ship.yml's defaults where the file leaves a key out (`_ship`)
ENVIRONMENTS = ["production"]       # adapters/github.py: the deployment environments that are deploys, by default


def rule(file: str, key: str) -> dict:
    return {"file": file, "key": key}


def _at(layer: str, file: str, key: str, given: bool) -> dict:
    return {"layer": layer, "file": file, "key": key, "set": given}


def _has(doc, key: str) -> bool:
    node = doc
    for part in key.split("."):
        if not isinstance(node, dict) or part not in node:
            return False
        node = node[part]
    return True


def _yaml(text: str | None) -> dict:
    """A rules file as written, for where a value comes from only (what it means is the loaders')."""
    try:
        doc = yaml_load(text) if text else None
    except yaml.YAMLError:
        return {}
    return doc if isinstance(doc, dict) else {}


def data(policy: PolicySet, folder: Path, conns: dict, ledger: Ledger | None, now: datetime, forge=None) -> dict:
    """Everything Flows > Ships shows (above); `ledger` None reads the rules alone, and `forge` is the watch's git
    connection, which says what a deploy owes."""
    ship = policy.ship
    doc, classes = _yaml(policy.source.get(SHIP)), _yaml(policy.source.get(CLASSES))
    at = lambda key, engine=False: (_at(TEAM, SHIP, key, True) if _has(doc, key)        # noqa: E731
                                    else _at(OWN_DEFAULT, ENGINE, f"_ship {key}", True) if engine
                                    else _at(TEAM, SHIP, key, False))
    s = ship or {"checks": "none", "in_flight": "none", "wait_min": None, "runs": [], "within_min": None,
                 "recommend": "rollback", "conclusions": core_policy.CONCLUSIONS, "steps": [], "smoke": [],
                 "planes": {}, "candidate": [], "owed": None, "never_deploys": None, "pin": False,
                 "asks_again": "change", "train": None, "nothing": None}
    git = conns.get("git") if isinstance(conns.get("git"), dict) else {}
    flows = workflows(git)
    smoke = [{"url": c.get("url"), "status": c.get("status"), "workflow": c.get("workflow"), **_named(c["when"]),
              "when": list(c["when"]), "tries": c.get("tries")} for c in s["smoke"]]
    out = {
        "read": ledger is not None, "has": ship is not None,
        "written": [".".join(k) for k in WRITTEN if _has(doc, ".".join(k))],     # where a new row of a list goes
        # whose word a plane's changes may need (core.policy `load`'s rights, less `review`): its Whose word's picks
        "rights": list(dict.fromkeys([core_policy.ALONE, "owner", "release", "go", "ship",
                                      *(str(r) for r in policy.roles if r != core_policy.REVIEW)])),
        "departure": departure(folder, now),
        "classes": [{"key": k, "name": c.name, "ship": c.ship,
                     "from": _at(TEAM, CLASSES, f"classes.{k}.ship", True) if _has(classes, f"classes.{k}.ship")
                     else _at(OWN_DEFAULT, ENGINE, f"ALONE classes.{k}.ship", True)}    # a class without one: alone
                    for k, c in policy.classes.items()],
        "preflight": {"checks": s["checks"], "in_flight": s["in_flight"], "wait_min": s["wait_min"],
                      "runs": [{**{k: r[k] for k in ("name", "run", "limit_s", "wait_min", "usd")},
                                "deploy": _named(r["when"])["deploy"], "when": list(r["when"])} for r in s["runs"]],
                      "from": {"checks": at("preflight.checks", True), "in_flight": at("preflight.in_flight", True),
                               "wait_min": at("preflight.wait_min"), "runs": at("preflight.runs")}},
        "deploy": {"within_min": s["within_min"], "recommend": s["recommend"],
                   "conclusions": list(s["conclusions"]), "steps": len(s["steps"]),
                   "from": {"within_min": at("deploy.within_min"), "recommend": at("deploy.recommend", True),
                            "conclusions": at("deploy.conclusions", True), "steps": at("deploy.steps")}},
        "smoke": smoke, "smoke_from": at("smoke"),
        "planes": [plane(name, p, flows, smoke, at) for name, p in s["planes"].items()],
        "planes_from": at("planes"),
        "connect": {"kind": git.get("kind"), "repos": [str(r) for r in git.get("repos") or []], "workflows": flows,
                    "environments": [str(e) for e in git.get("environments") or ENVIRONMENTS],
                    "from": {"workflows": _at(TEAM, CONNECTIONS, "git.deploy_workflows", bool(flows)),
                             "environments": _at(TEAM, CONNECTIONS, "git.environments", True) if "environments" in git
                             else _at(OWN_DEFAULT, "adapters/github.py", "GitHubForge environments", True)}},
        "advanced": advanced(policy, s, at),
        "rules": {"path": rule("core/shipper.py", "shipper.train"), "departure": rule(SCHEDULE, "jobs.departure.at"),
                  "ship": rule(CLASSES, "ship"), "holders": rule("people.yml", "roles.ship"),
                  "preflight": rule(SHIP, "preflight"), "deploy": rule(CONNECTIONS, "git.deploy_workflows"),
                  "live": rule(SHIP, "smoke"), "planes": rule(SHIP, "planes"),
                  "within": rule(SHIP, "deploy.within_min"), "recommend": rule(SHIP, "deploy.recommend"),
                  "trains": rule(SELECTION, "train_file"), "states": rule("lifecycle.yml", "ship.states"),
                  "waiting": rule("core/shipper.py", "shipper.owed")}}
    if ledger is None:
        return out
    trains = [r for r in ledger.rows(kind="ship") if r.data.get("via") == "train"]
    out["now"] = {"trains": {st: sum(1 for r in trains if r.state == st and r.closed is None)
                             for st in policy.ship_states if not policy.ship_states[st].get("terminal")},
                  "waiting": len(shipper.waiting(policy, ledger, forge))}
    return out


def departure(folder: Path, now: datetime) -> dict:
    """The daily departure as the schedule says it (core.schedule `departure`: its time, cadence and next run), with
    where its time comes from: the team's schedule.yml, else the default pack's, which `schedule.load` reads in its
    place."""
    own = (Path(folder) / SCHEDULE).is_file()
    where = _at(TEAM if own else PACK, SCHEDULE, "jobs.departure.at", True)
    found = schedule.departure(folder, now)
    if found is None:
        return {"time": None, "from": {**where, "set": False}}
    return {**found, "from": where}


def workflows(git: dict) -> list[dict]:
    """Each repository's deploy workflows as connections.yml `git.deploy_workflows` names them: a file, a list of
    files, or entries with `workflow`, `environment` and `paths` (adapters/github.py `_flows` checks them)."""
    out = []
    for repo, spec in (git.get("deploy_workflows") or {}).items() if isinstance(git.get("deploy_workflows"), dict) \
            else ():
        for i, e in enumerate([spec] if isinstance(spec, (str, dict)) else spec or []):
            entry = {"workflow": e} if isinstance(e, str) else e if isinstance(e, dict) else {}
            if entry.get("workflow"):
                out.append({"repo": str(repo), "workflow": str(entry["workflow"]),
                            "environment": entry.get("environment"), "paths": list(entry.get("paths") or []),
                            "from": _at(TEAM, CONNECTIONS, f"git.deploy_workflows.{repo}"
                                        + (f"[{i}]" if isinstance(spec, list) else ""), True)})
    return out


def _named(when: list[str]) -> dict:
    """The repository and the deploy workflow a ship.yml row's `when` names (core.policy `_ship_when`: `repo_<name>`,
    `deploy_<file>`), shown as the row's; None for one it does not name."""
    return {k: next((t[len(f):] for t in when if t.startswith(f)), None)
            for k, f in (("repo", core_policy.SHIP_REPO), ("deploy", core_policy.SHIP_DEPLOY))}


def plane(name: str, p: dict, flows: list[dict], smoke: list[dict], at) -> dict:
    """One plane: its paths, whose word its changes need, the workflow that deploys it with that workflow's
    environment, and the live checks read after it."""
    key = f"planes.{name}"
    deploy = p.get("deploy")
    env = next((f["environment"] for f in flows if f["workflow"] == deploy and f["environment"]), None)
    return {"name": name, "paths": p["paths"], "unless": p.get("unless") or [], "needs": p["needs"],
            "word": p.get("word"), "rollback": p.get("rollback"), "note": p.get("note"), "deploy": deploy,
            "environment": env,
            "live": shipper.read_rows(smoke, selection.NOT_COMPARED, deploy, selection.NOT_COMPARED) if deploy
            else smoke,
            "from": {"paths": at(f"{key}.paths"), "needs": at(f"{key}.needs", True), "deploy": at(f"{key}.deploy"),
                     "word": at(f"{key}.word")},
            "rule": rule(SHIP, key)}


def advanced(policy: PolicySet, s: dict, at) -> dict:
    """The ship path's rows, read-only: selection.yml's train tables (each row's when, then and why; the team's own,
    else none) and ship.yml's candidate, owed, steps, never_deploys, pin, asks_again and train kinds."""
    own = _yaml(policy.source.get(SELECTION))
    tables = policy.trains
    trains = [{"table": t, "rows": [{"when": list(r.get("when") or []), "then": r.get("then"), "why": r.get("why", "")}
                                    for r in tables[t]],
               "from": _at(TEAM, SELECTION, t, _has(own, t))} for t in selection.TRAIN_ISSUE] if tables else []
    owed = s["owed"]
    return {"trains": trains, "trains_from": _at(TEAM, SELECTION, "train_file", bool(tables)),
            "candidate": [{**_named(c["when"]), "when": list(c["when"]),
                           **{k: c.get(k) for k in ("requests", "verify", "timeout", "wait_min", "wake", "stall_min")}}
                          for c in s["candidate"]],
            "candidate_from": at("candidate"),
            "owed": {k: owed[k] for k in ("every_min", "tries", "within_min")} if owed else None,
            "owed_from": at("deploy.owed"),
            "steps": [{"job": r["job"], "step": r["step"], "is": list(r["is"]), "miss": r["miss"],
                       "deploy": _named(r["when"])["deploy"], "when": list(r["when"])} for r in s["steps"]],
            "never": {k: list(v) for k, v in s["never_deploys"].items()} if s["never_deploys"] else None,
            "never_from": at("never_deploys"),
            "pin": s["pin"], "pin_from": at("pin", True),
            "asks_again": s["asks_again"], "asks_again_from": at("asks_again", True),
            "kinds": dict(s["train"]["kinds"]) if s["train"] else {}, "kinds_from": at("train.kinds"),
            "rules": {"trains": rule("core/shipper.py", "_file_trains"), "candidate": rule("core/shipper.py", "_candidate"),
                      "owed": rule("core/shipper.py", "shipper.owed")}}


# --- what it changes (STK-4069) ----------------------------------------------------------------------------------------
VIEW, ROW = "area:flows-ships", "[]"
# Each list of rows in ship.yml, a row a setting, and the columns each holds as a field.
LISTS = {("preflight", "runs"): ("name", "run", "limit_s", "wait_min", "usd", "repo", "deploy"),
         ("deploy", "steps"): ("job", "step", "is", "miss", "repo", "deploy"),
         ("smoke",): ("url", "status", "tries", "timeout", "workflow", "repo", "deploy"),
         ("candidate",): ("repo", "deploy", "when", "requests", "verify", "timeout", "wait_min", "wake", "stall_min")}
PLANE = ("paths", "unless", "needs", "word", "rollback", "note", "deploy")
# The blocks and lists a new row is put in: the list where the file has it, else the list, else its block (`written`).
WRITTEN = (("planes",), ("preflight",), ("deploy",), *LISTS)
# The blocks whose keys go together, each one setting of its keys (what is owed needs all three; a deploy that rolls
# nothing its input and value; the paths no deploy ships their match), and each key the screen draws as one setting of
# its own, in the screen's order.
BLOCKS = {("deploy", "owed"): ("every_min", "tries", "within_min"), ("deploy", "nothing"): ("input", "is", "repo", "deploy"),
          ("never_deploys",): ("match", "unless")}
ONE = (("preflight", "checks"), ("preflight", "in_flight"), ("preflight", "wait_min"), ("deploy", "within_min"),
       ("deploy", "recommend"), *BLOCKS, ("deploy", "conclusions"), ("pin",), ("asks_again",), ("alone_wait_h",))
FIELDS = (*(("planes", ROW, k) for k in PLANE), *(k for k in ONE if k not in BLOCKS),
          *((*at, k) for at, cols in BLOCKS.items() for k in cols),
          *((*at, ROW, k) for at, cols in LISTS.items() for k in cols), ("train", "kinds", ROW))
WHEN = ("which deploys read the row, as facts (`repo_`, `deploy_`, `rolled`, `nothing`, each maybe `not`): its "
        "Repository and Deploy workflow columns say the two most rows need")
FILES_ONLY = {
    (SHIP, "planes.[].name"): "a plane's name, its key in `planes`: Add a plane names a new one, and a new name is a "
                              "new plane",
    **{(SHIP, ".".join((*at, ROW, "when"))): WHEN for at in LISTS if "when" not in LISTS[at]},
    (SHIP, "smoke.[].json"): "the values a live check's answer must hold: a table inside the check's row",
}


def lacking(folder: Path, paths: list[str] | None = None) -> str | None:
    """The page's own check of ship.yml (`page.Screen.checks`): the first row that names a deploy workflow the git
    connection lacks (connections.yml `git.deploy_workflows`, `workflows`), in words; None where each it names is one,
    or with no git connection to read them from. No loader reads the two files together."""
    git = (page.yaml_of(page.text_of(folder, CONNECTIONS)) or {}).get("git")
    if not isinstance(git, dict):
        return None
    have = sorted({f["workflow"] for f in workflows(git)})
    for at, name in named_deploys(page.yaml_of(page.text_of(folder, SHIP)) or {}):
        if name not in have:
            listed = f"it has {' and '.join(have)}" if have else "it names none"
            return (f"ship.yml: {at} names the deploy workflow `{name}`, which connections.yml's git connection lacks: "
                    f"{listed}")
    return None


def named_deploys(doc: dict) -> list[tuple[str, str]]:
    """Each deploy workflow ship.yml names, with its key: a plane's `deploy`, each row's of `LISTS`,
    `deploy.nothing.deploy` and each key of `train.kinds`."""
    rows = lambda v: v if isinstance(v, list) else []          # noqa: E731
    out = [(f"planes.{n}.deploy", p.get("deploy")) for n, p in (doc.get("planes") or {}).items() if isinstance(p, dict)]
    for at in LISTS:
        found, _ = page.get(doc, at)
        out += [(f"{'.'.join(at)}[{i}].deploy", r.get("deploy")) for i, r in enumerate(rows(found)) if isinstance(r, dict)]
    nothing, _ = page.get(doc, ("deploy", "nothing"))
    out.append(("deploy.nothing.deploy", nothing.get("deploy") if isinstance(nothing, dict) else None))
    kinds, _ = page.get(doc, ("train", "kinds"))
    out += [(f"train.kinds.{k}", k) for k in (kinds if isinstance(kinds, dict) else {})]
    return [(at, str(n).strip()) for at, n in out if isinstance(n, str) and n.strip()]


def drawn(folder: Path) -> list[tuple[str, ...]]:
    """Each key the screen draws as a setting, in its order: each plane's row, each key and block of `ONE`, each row of
    each list and the row after its last (a new row), and each deploy workflow's word in `train.kinds`, those it names
    and those the git connection has."""
    doc = page.yaml_of(page.text_of(folder, SHIP)) or {}
    planes, _ = page.get(doc, ("planes",))
    out: list[tuple[str, ...]] = [("planes", str(n)) for n in (planes if isinstance(planes, dict) else {})]
    out += list(ONE)
    for at in LISTS:
        found, _ = page.get(doc, at)
        out += [(*at, str(i)) for i in range(len(found) if isinstance(found, list) else 0)]
        out.append((*at, str(len(found) if isinstance(found, list) else 0)))
    git = (page.yaml_of(page.text_of(folder, CONNECTIONS)) or {}).get("git")
    kinds, _ = page.get(doc, ("train", "kinds"))
    flows = [*(kinds if isinstance(kinds, dict) else {}), *(f["workflow"] for f in workflows(git if isinstance(git, dict)
                                                                                                else {}))]
    out += [("train", "kinds", str(f)) for f in dict.fromkeys(flows)]
    return out


def key_of(key) -> str:
    """A setting's place in `settings`, as the page names it: `JSON.stringify([file, ...key])`."""
    return json.dumps([SHIP, *key], separators=(",", ":"))


_SETTINGS: dict = {}


def settings(admin, folder: Path) -> dict:
    """What `/api/where` (cli/admin.py `Admin.where`) answers for each key the screen draws (`drawn`), by `key_of`: one
    read for the whole screen, kept while ship.yml and connections.yml say the same."""
    texts = (id(admin), page.text_of(folder, SHIP), page.text_of(folder, CONNECTIONS))
    if _SETTINGS.get("texts") != texts:
        out = {key_of(k): admin.where(SHIP, list(k)) for k in drawn(folder)}
        _SETTINGS.clear()
        _SETTINGS.update(texts=texts, settings=out)
    return _SETTINGS["settings"]


# --- the page's calls (cli/page.py) ------------------------------------------------------------------------------------
def kept(pg, policy: PolicySet):
    """Flows > Ships as the page keeps it (core.reads), with the rules' version alone, read through the watch's git
    connection."""
    return "flows-ships", lambda snap, now: data(policy, pg.folder, pg.connections(), snap, now, pg.forge())


def api_flows_ships(call) -> dict:
    """GET /api/flows-ships: Flows > Ships (`data`), the ship path read-only with where each value comes from, and on
    the stack the trains in each state now and what waits for a `ship`, and each setting the screen draws (`settings`).
    `mand admin` on a laptop reads the rules alone (`read` False)."""
    pg = call.page
    if pg.team is None:
        return {**data(pg.rules_here(), pg.folder, pg.connections(), None, datetime.now(timezone.utc)),
                "settings": settings(pg.admin, pg.folder)}
    policy = pg.team.rules()
    with pg.opened() as led:
        out = call.served(led, kept(pg, policy), policy.version)
    return {**out, "settings": settings(pg.admin, pg.folder)}


SCREEN = page.Screen("shiprules", paths={"area:flows-ships": "/flows/ships"},
                     views=("area:flows-ships",), get={"/api/flows-ships": api_flows_ships},
                     kept=(page.Kept(kept, "/api/flows-ships"),),
                     fields=tuple(page.Field(SHIP, k, VIEW, part="tab") for k in FIELDS), files_only=FILES_ONLY,
                     checks={SHIP: lacking})
