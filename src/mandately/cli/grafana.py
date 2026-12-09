# SPDX-License-Identifier: BUSL-1.1
"""A team's own Grafana pages and datasources in the stack's Grafana, beside Mandately's, and its accounts (STK-3042
B54). The stack's own pages and datasource stay as deploy/grafana has them; the team's come from its rules.

Pages: every `.json` file under `.mandately/grafana/dashboards/` on main, at any depth. Each pass of the stack's
dashboards service writes them (`pass_pages`, `sync`) into the folder MANDATELY_TEAM_GRAFANA names, the stack's
team_grafana volume, which Grafana reads read-only through a provider of its own
(deploy/grafana/provisioning/dashboards/team.yml): a folder there is a folder in Grafana, a file at the top goes in
General. Only what is merged is drawn, read at origin's main as the rules are; a page taken off main goes at the next
pass, and a file that is not a JSON object is left out and said. Grafana refuses an edit made in it: a change is a pull
request.

Datasources: `.mandately/grafana/datasources/*.yml` on main, in Grafana's own provisioning format. `mand up` writes them
into the stack's provisioning folder as `team-<file>` (`datasources`), since a datasource needs what only `mand up`
carries: its secret and its network. A secret is named, never written: each value in `secureJsonData` is `${NAME}`, and
NAME's value goes from Mandately's tokens file into grafana.env in the stack's folder, which compose gives Grafana alone:
the one way a key reaches a service of the stack, by its keys.yml row `held_by: stack:grafana` (cli/up.py `carry`,
STK-3321; while the team's keys.yml names no holder, each NAME a datasource names). MANDATELY_GRAFANA_NETWORKS in the tokens file names the docker networks on this
server Grafana joins to reach them. A team's datasource is never the default (the stack's Mandately source is), never
the stack's own by uid or name, and names no setting of the stack's own. One that breaks a rule is left out, with why.
Grafana reads provisioned datasources at its start, so `mand up` restarts it when they changed.

Accounts: `mand up --users` makes a Grafana account for each person people.yml names (`accounts`): the owner an Admin,
everyone else under `roles` or `boxes` a Viewer, never an `agents` entry; the login is the id in lower case, an email's
part before the @. An account that exists is left as it is. Each new one-time password goes to the terminal only, never
to the output or a file; without a terminal nothing is made.
"""
from __future__ import annotations

import json
import os
import re
import secrets
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from mandately.cli import local
from mandately.cli.local import CliError
from mandately.core.yamlio import yaml_load

TEAM_ENV = "MANDATELY_TEAM_GRAFANA"     # the folder the dashboards service writes the team's pages into
PAGES = f"{local.DIR}/grafana/dashboards"
SOURCES = f"{local.DIR}/grafana/datasources"
WRITTEN = "team-"                       # the prefix of a team datasource's file in the stack's provisioning folder
GRAFANA_ENV = "grafana.env"             # the secrets of the team's datasources, in the stack's folder: Grafana's env_file
ENV_PREFIX = "MANDATELY_GRAFANA_"       # B54's names for them in the stack's .env, emptied; no datasource's NAME starts so
NETWORKS = "MANDATELY_GRAFANA_NETWORKS"     # the tokens file's setting: the docker networks Grafana joins
OWN = {"uid": "mandately", "name": "mandately"}     # the stack's datasource (deploy/grafana/provisioning/datasources)
REF = re.compile(r"\$\{(?P<a>[A-Za-z_][A-Za-z0-9_]*)\}|\$(?P<b>[A-Za-z_][A-Za-z0-9_]*)")
SECRET_FIELDS = ("secureJsonData", "password", "basicAuthPassword")   # where a datasource keeps a secret


def main_ref(root: Path, fetch: bool = False) -> str:
    """origin's main branch, where the merged rules are; fetched first when `fetch` (a failed fetch reads it as last
    fetched)."""
    branch = local.main_branch(root)
    if fetch:
        local.quiet(["git", "-C", str(root), "fetch", "--quiet", "origin", branch], root)
    return f"origin/{branch}"


def _files(root: Path, ref: str | None, folder: str) -> dict[str, bytes]:
    """{the path below `folder`: its bytes}, at `ref`, or in the working tree when `ref` is None."""
    if ref is None:
        top = root / folder
        return {p.relative_to(top).as_posix(): p.read_bytes() for p in sorted(top.rglob("*")) if p.is_file()} \
            if top.is_dir() else {}
    return {p[len(folder) + 1:]: local.show(root, ref, p) for p in local.tree(root, ref, folder, recursive=True)}


# --- pages, each pass of the dashboards --------------------------------------------------------------------------
@dataclass
class Synced:
    pages: int = 0                      # the team's pages Grafana draws now
    written: int = 0                    # new or changed this pass
    removed: int = 0                    # taken off main since the last pass
    refused: list[str] = field(default_factory=list)    # what is left out, a sentence each


def sync(root: Path, ref: str | None, dest: Path) -> Synced:
    """The team's pages at `ref` written into `dest`/dashboards, the folders kept, so it holds those and nothing else;
    a file written only when it changed, by one rename, so Grafana never reads half of one."""
    out = Synced()
    pages = dest / "dashboards"
    pages.mkdir(parents=True, exist_ok=True)
    want: dict[str, bytes] = {}
    for rel, body in _files(root, ref, PAGES).items():
        if not rel.endswith(".json"):
            continue
        try:
            ok = isinstance(json.loads(body), dict)
        except ValueError:
            ok = False
        if not ok:
            out.refused.append(f"{PAGES}/{rel} is not a JSON object, so Grafana does not draw it.")
            continue
        want[rel] = body
    for rel, body in want.items():
        p = pages / rel
        if p.is_file() and p.read_bytes() == body:
            continue
        p.parent.mkdir(parents=True, exist_ok=True)
        part = p.with_name(f".{p.name}.part-{secrets.token_hex(4)}")
        part.write_bytes(body)
        os.chmod(part, 0o644)
        os.replace(part, p)
        out.written += 1
    for p in sorted(pages.rglob("*"), reverse=True):        # the deepest first: an emptied folder goes after its files
        rel = p.relative_to(pages).as_posix()
        if p.is_file() and rel not in want:
            p.unlink()
            out.removed += 1
        elif p.is_dir() and not any(p.iterdir()):
            p.rmdir()
    out.pages = len(want)
    return out


def pass_pages(root: Path, ref: str | None) -> Synced | None:
    """One pass's write of the team's pages, into the folder MANDATELY_TEAM_GRAFANA names; None without it (a `mand
    dashboards` outside the stack has no Grafana to give them to)."""
    dest = os.environ.get(TEAM_ENV)
    return sync(root, ref, Path(dest)) if dest else None


def said(got: Synced) -> str:
    return (f"Grafana draws {got.pages} of your pages from main: {got.written} written, {got.removed} taken away.")


# --- datasources, at mand up -------------------------------------------------------------------------------------
@dataclass
class Sources:
    files: dict[str, str] = field(default_factory=dict)     # {file name in the provisioning folder: its text}
    names: dict[str, str] = field(default_factory=dict)     # {the secret's NAME: the datasource that names it}
    lines: list[str] = field(default_factory=list)          # what to say


def _refs(value) -> list[str] | None:
    """The NAMEs a secret's value names, when it is only `${NAME}` or `$NAME` references; None when it writes one."""
    if isinstance(value, dict):
        got = [_refs(v) for v in value.values()]
        return None if any(g is None for g in got) else [n for g in got for n in g]
    text = "" if value is None else str(value)
    if REF.sub("", text).strip():
        return None
    return [m.group("a") or m.group("b") for m in REF.finditer(text)]


def _secrets(ds: dict) -> tuple[list[str], str | None]:
    """(the NAMEs `ds`'s secrets name, the first key whose secret is written)."""
    names: list[str] = []
    for key in SECRET_FIELDS:
        if key not in ds:
            continue
        items = ds[key].items() if key == "secureJsonData" and isinstance(ds[key], dict) else [(None, ds[key])]
        for sub, v in items:
            got = _refs(v)
            if got is None:
                return names, f"{key}.{sub}" if sub else key
            names += got
    return names, None


def stack_names(compose: dict) -> set[str]:
    """The settings the stack's Grafana has of its own (deploy/compose.yml), which no team secret may take."""
    return set(((compose.get("services") or {}).get("grafana") or {}).get("environment") or {})


def datasources(root: Path | None, compose: dict, home: str) -> Sources:
    """The team's datasources at origin's main, as `mand up` writes them (module docstring); none outside a checkout of
    the rules, or before they are on main."""
    out = Sources()
    if root is None or not local.has_origin(root):
        return out
    ref = main_ref(root, fetch=True)
    if not local.git(root, "rev-parse", "--verify", "--quiet", ref, check=False):
        return out
    own = stack_names(compose)
    for rel, body in _files(root, ref, SOURCES).items():
        if "/" in rel or not rel.endswith((".yml", ".yaml")):
            continue
        where = f"{SOURCES}/{rel}"
        try:
            doc = yaml_load(body)
        except yaml.YAMLError:
            doc = None
        listed = doc.get("datasources") if isinstance(doc, dict) else None
        if not isinstance(listed, list) or not all(isinstance(d, dict) and d.get("name") for d in listed):
            out.lines.append(f"{where} is not YAML Grafana reads. Grafana does not get it.")
            continue
        why, names = None, []
        for ds in listed:
            got, written = _secrets(ds)
            taken = [n for n in got if n in own or n.startswith(("GF_", ENV_PREFIX))]
            if written:
                why = (f"writes its secret {written}. Name it as ${{NAME}}, put NAME=<the secret> in the tokens file, "
                       "and commit no secret")
            elif str(ds.get("uid", "")).lower() == OWN["uid"] or str(ds["name"]).lower() == OWN["name"]:
                why = f"takes the stack's own datasource, {OWN['uid']}. Give it its own uid and name"
            elif taken:
                why = f"names {taken[0]}, a setting of the stack's own. Name its secret otherwise"
            if why:
                break
            names += [(n, str(ds["name"])) for n in got]
        if why:
            out.lines.append(f"{where} {why}. Grafana does not get it.")
            continue
        for ds in listed:
            ds["isDefault"] = False             # the stack's Mandately source is the default
        name = WRITTEN + rel.rsplit(".", 1)[0] + ".yml"
        out.files[name] = (f"# Written by mand up from {where} on main. Change it there, never here.\n"
                           + yaml.safe_dump(doc, sort_keys=False))
        for n, ds_name in names:
            out.names.setdefault(n, ds_name)
        for ds in listed:
            mine = [n for n, d in names if d == str(ds["name"])]
            out.lines.append(f"Grafana reads your datasource {ds['name']} ({where})"
                             + (f", with {', '.join(mine)} from {home}." if mine else "."))
    return out


def write_sources(folder: Path, files: dict[str, str]) -> bool:
    """The team's datasource files into the stack's provisioning folder, and none it no longer has; True when that
    changed what Grafana reads."""
    folder.mkdir(parents=True, exist_ok=True)
    changed = False
    for p in folder.glob(f"{WRITTEN}*"):
        if p.name not in files:
            p.unlink()
            changed = True
    for name, text in files.items():
        p = folder / name
        if not p.is_file() or p.read_text() != text:
            p.write_text(text)
            changed = True
        os.chmod(p, 0o644)
    return changed


def legacy(have: dict[str, str], new: dict[str, str]) -> None:
    """B54's MANDATELY_GRAFANA_<NAME> in the stack's .env emptied into the .env changes `new`: each secret goes in
    grafana.env now (cli/up.py `carry`)."""
    for k in have:
        if k.startswith(ENV_PREFIX) and k != NETWORKS and have[k]:
            new[k] = ""


def networks(filed: dict[str, str], run, home: str) -> tuple[list[str], list[str]]:
    """The docker networks MANDATELY_GRAFANA_NETWORKS names that this server has, for Grafana to join. (them, lines)"""
    named = [n for n in re.split(r"[\s,]+", filed.get(NETWORKS) or "") if n]
    kept, lines = [], []
    for n in dict.fromkeys(named):
        if run(["docker", "network", "inspect", n]).returncode == 0:
            kept.append(n)
            lines.append(f"Grafana joins the network {n}.")
        else:
            lines.append(f"{NETWORKS} in {home} names {n}, which is no docker network on this server, so Grafana "
                         "does not join it.")
    return kept, lines


def override(doc: dict, joined: list[str]) -> None:
    """Grafana's part of compose.override.yml: each network it joins."""
    if not joined:
        return
    g = doc["services"].setdefault("grafana", {})
    g["networks"] = ["default", *(f"grafana_{i}" for i in range(1, len(joined) + 1))]
    nets = doc.setdefault("networks", {})
    for i, n in enumerate(joined, 1):
        nets[f"grafana_{i}"] = {"name": n, "external": True}


# --- accounts ---------------------------------------------------------------------------------------------------
def accounts(people: dict) -> list[tuple[str, str]]:
    """(login, role) of each person people.yml names: the owner an Admin, everyone else under `roles` or `boxes` a
    Viewer, never an `agents` entry; the login is the id in lower case, an email's part before the @."""
    owner = [str(p) for p in people.get("owner") or []]
    agents = {str(a).lower() for a in people.get("agents") or []}
    named = owner + [str(p) for v in (people.get("roles") or {}).values() for p in v or []]
    named += [str(p) for p in people.get("boxes") or {}]
    out, seen = [], set()
    owners = {o.lower() for o in owner}
    for p in named:
        login = p.split("@")[0].lower()
        if p.lower() in agents or login in seen:
            continue
        if not re.fullmatch(r"[a-z0-9_.-]+", login):
            raise CliError(f"people.yml names {p!r}, which is no Grafana login. Name the person by an id of letters, "
                           "digits, dots, dashes or underscores.")
        seen.add(login)
        out.append((login, "Admin" if p.lower() in owners else "Viewer"))
    return out


def make_accounts(plan: list[tuple[str, str]], api, tty, out) -> int:
    """Each account of `plan` that Grafana's `api` (method, path, body) -> (status, body) lacks, made with a one-time
    password said on `tty` alone; how many were made."""
    status, _ = api("GET", "/api/health")
    if status != 200:
        raise CliError(f"Grafana's health check answered {status}. Start the stack with mand up, then run this again.")
    status, _ = api("GET", "/api/org")
    if status != 200:
        raise CliError(f"Grafana refused the admin sign-in in the stack's .env ({status}). GRAFANA_ADMIN_PASSWORD sets "
                       "it on Grafana's first start only.")
    made = 0
    for login, role in plan:
        status, _ = api("GET", f"/api/users/lookup?loginOrEmail={login}")
        if status == 200:
            out(f"{login} has a Grafana account already, left as it is.")
            continue
        if status != 404:
            raise CliError(f"Grafana answered {status} when asked for {login}.")
        pw = secrets.token_hex(12) + "Aa1!"
        status, body = api("POST", "/api/admin/users", {"name": login, "login": login, "password": pw})
        if status != 200:
            raise CliError(f"Grafana answered {status} when making {login}'s account.")
        if role != "Viewer":
            status, _ = api("PATCH", f"/api/org/users/{body['id']}", {"role": role})
            if status != 200:
                raise CliError(f"Grafana answered {status} when making {login} {role}: the account is a Viewer.")
        tty(f"Grafana account {login} ({role}): one-time password {pw}. Hand it over now: it is changed at the first "
            "sign-in (Profile, Change password).")
        out(f"{login}'s Grafana account is made, as {role}; its password is on your terminal only.")
        made += 1
    out(f"{made} Grafana account{'' if made == 1 else 's'} made.")
    return made


def http(admin: tuple[str, str], url: str):
    """Grafana's admin API at `url`, signed in as `admin`: (method, path, body) -> (status, the JSON answer)."""
    import base64
    import urllib.error
    import urllib.request
    auth = "Basic " + base64.b64encode(f"{admin[0]}:{admin[1]}".encode()).decode()

    def call(method: str, path: str, body: dict | None = None) -> tuple[int, dict]:
        req = urllib.request.Request(url + path, method=method, headers={"Authorization": auth,
                                                                         "Content-Type": "application/json"},
                                     data=None if body is None else json.dumps(body).encode())
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                return r.status, json.loads(r.read() or b"{}")
        except urllib.error.HTTPError as e:
            return e.code, {}
        except OSError as e:
            raise CliError(f"Grafana is not answering at {url} ({e}). Start the stack with mand up, then run this "
                           "again.") from e
    return call


def terminal():
    """Writes a line to this terminal, never to the output; None without one."""
    try:
        f = open("/dev/tty", "w")       # noqa: SIM115 - held for the run's lines
    except OSError:
        return None
    return lambda line: (f.write(line + "\n"), f.flush())


def people_of(root: Path | None) -> dict:
    """people.yml as merged on main, for `mand up --users`, read as core.policy reads it."""
    from mandately.core import policy as core_policy
    if root is None or not local.has_origin(root):
        raise CliError("mand up --users reads people.yml as merged on main. Run it in a checkout of your rules.")
    path = f"{local.DIR}/people.yml"
    try:
        return core_policy.document("people.yml", local.show(root, main_ref(root, fetch=True), path) or "")
    except core_policy.PolicyError as e:
        raise CliError(f"{path} on main does not read: {e}") from None


def users(root: Path | None, values: dict[str, str], io) -> int:
    """`mand up --users`: the stack Grafana's accounts (module docstring). Starts nothing."""
    tty = io.terminal()
    if tty is None:
        raise CliError("mand up --users needs a terminal: each new account's one-time password goes there, and "
                       "nowhere else. Run it from an interactive shell.")
    admin = (values.get("GRAFANA_ADMIN_USER") or "admin", values.get("GRAFANA_ADMIN_PASSWORD") or "")
    if not admin[1]:
        raise CliError("The stack's .env has no GRAFANA_ADMIN_PASSWORD. Run mand up first.")
    plan = accounts(people_of(root))
    if not plan:
        raise CliError("people.yml names nobody but agents, so there is no account to make.")
    url = f"http://127.0.0.1:{values.get('GRAFANA_PORT') or 3000}"
    return make_accounts(plan, io.grafana(admin, url), tty, io.out)
