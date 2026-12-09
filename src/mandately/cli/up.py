# SPDX-License-Identifier: BUSL-1.1
"""`mand up`: Mandately's central stack on this server, from the installed package alone (STK-2681). `cli/__init__.py`
only registers it.

The stack is deploy/ in the repository, shipped in the wheel as `mandately.stack` (pyproject.toml). `mand up` writes its
files into one folder (`~/.local/share/mandately/stack`, else $MANDATELY_HOME/stack, else --dir), with the image's build
context beside them made from the installed package (`image/`, laid out as the repository is, so deploy/Dockerfile
serves both), then starts it with docker compose: postgres, hatchet, mandately (the watch), page, dashboards and
grafana. A stack whose page ran in the watch (`mand watch --ui`, before STK-4709) moves to the page service at its next
`mand up`, as each run writes compose.yml and the override anew.

It never starts, installs or changes Multica:
- Multica on this server, run by its self-host compose file, is found by its backend container. The stack keeps off
  its ports (Grafana's 3000, Hatchet's 8888 and Postgres's 5432 move to free ones when taken), and the watch joins its
  network in
  compose.override.yml, so `docker compose run` and a recreated container keep it. Both projects have a service called
  postgres, so on that network the watch reaches its own as `mandately-postgres`.
- The watch reads that Multica at its service's name on that network (`http://backend:8080`): the host's
  MULTICA_SERVER_URL is a loopback address, which inside the container is the container (STK-3019: every pass failed,
  "connection refused"). The host's own `mand` keeps the loopback address. docker compose takes a variable of its own
  environment over the stack's .env, so it runs with each key the .env sets taken out of its environment.
- With Multica Cloud, or Multica on another server, it joins nothing.

The stack's .env holds every setting, mode 0600: the keys the stack makes itself, the tokens from
~/.config/mandately/env or a hidden prompt, never from argv. The keys it makes (its database and sign-in passwords, the
page's session key) are the default pack's keys.yml rows with `made` (STK-3860, `settings`): each made as its row says,
read by the services the row says hold it, and never carried from the tokens file. A second run keeps the .env and the
volumes, and fills only what is missing: a database volume whose .env lost a key Postgres holds stops it, since a new
password would lock the stack out of its own data (`passwords`). One run starts all six services: the watch, the
page and the dashboards wait, healthy, until the rules are merged on main (deploy/entrypoint.sh, cli/watch.py
`cmd_page`), then start themselves.

Every key a service of the stack holds reaches it one way (STK-3321, `carry`): each run reads the keys' registry,
keys.yml on main laid over the default pack's rows of the stack's own keys (evidence.rotation), and writes each key whose
row says `held_by: stack:<service>`, but those the stack makes (above), from the tokens file into that service's env
file (deploy/compose.yml `env_file`: connections.env the watch's, dashboards.env the dashboards', grafana.env
Grafana's), in the stack's folder, mode 0600.
How a key goes is its declaration's (adapters/needs.py): a connection's variable (the team chat's webhook, the cloud's
keys, each alerts and spend source's token) as MANDATELY_<KIND>_<NAME>, its value from the tokens file under that name,
else its plain one, so two connections that read one name (the boxes' AWS keys and the AWS bill's) each keep their own
and the watch hands each its own (needs.kind_env); a file or folder by its own variable, mounted read-only at its path
for each service that holds it: the GitHub App's key (STK-3202, its ID and installation only beside it), the box key
and its public half (each box's host key goes in the state volume), the people's own board tokens
(MANDATELY_INBOX_TOKENS, core.inboxes), the seats' keys (MANDATELY_SEAT_TOKENS, core.seats), and the folders of the
zones' clones (MANDATELY_ZONE_CLONES, STK-3042 B23), each with its group, so the watch's user reads a pack the agents'
git made readable by its group only, and lands the work the Reviewer passed from there (core.lander `run_clones`).
Each is named, never read; the services' user reads a file through one ACL entry, which the run checks. Any other key
goes under its own name: the GitHub token and the Multica token, as this run decided them (below), into the watch's and
the dashboards' files. While the team's keys.yml names no holder, the watch holds what the connections its rules turn on
declare and Grafana what the team's datasources name (cli/grafana.py). Run outside a checkout of the rules, only the
stack's own keys are carried, and the connections' stay as they were.

The one setting a later run replaces in the .env is GITHUB_TOKEN. With no token in the environment or the
tokens file, the stack runs on the gh sign-in (STK-3079): GITHUB_TOKEN is `gh auth token`'s, and
MANDATELY_GITHUB_SOURCE=gh says so, for Integrations' GitHub card (cli/integrations.py `github_source`), so a later run
takes the sign-in's token again when it changed. A token of Mandately's own replaces it only on an owner's word
(STK-3116, `switch_token`): a GITHUB_TOKEN in ~/.config/mandately/env other than the stack's is one, which each run
brings to the stack as MANDATELY_OWN_GITHUB_TOKEN for Integrations' Test. Once an owner chose Use its own token there
(kept on the stack's ledger), the next run makes it the stack's GITHUB_TOKEN, empties MANDATELY_GITHUB_SOURCE, and
compose restarts the watch and the dashboards on it, as their env files changed. The agents push with their own
sign-in, which this never touches.

One watch and one ledger on the server, the stack's (STK-3013): Postgres is published on 127.0.0.1 only, and
`mand up` writes MANDATELY_LEDGER_URL for it into Mandately's tokens file, which every `mand` here loads
(`local.load_env_file`); a URL already there is never rewritten. A SQLite ledger in this checkout's state folder is
copied in once (`local.open_ledger`), after Postgres starts and before the watch does, and nothing opens it after. The
schedule leaves the stack's verbs (core.schedule `STACK_VERBS`) to the stack (cli/schedule.py), and `mand up` stops a
watch timer an earlier `mand schedule install` left. The host's `mand` reads that ledger with psycopg, so `mand up`
asks for it before it starts anything.

The schedule's Hatchet worker on this server (`mand schedule install --with hatchet`, STK-3203) reaches the stack's
Hatchet on 127.0.0.1 at HATCHET_GRPC_PORT: once Hatchet answers, `mand up` makes a client token for it with
`hatchet-admin token create`, as Hatchet's docs say for a self-hosted Hatchet, and writes it into the tokens file with
the address and TLS off (`worker_settings`), never printed. A token already there is kept, and so are the address and
TLS beside it.

Each run that started the stack writes what it was built from into `built-from` in the stack's folder (STK-3350,
`built_from`): the commit pip recorded when this package was installed from git, else its version. `mand up --follow
CHECKOUT` (cli/follow.py), a schedule job, compares it with a Mandately checkout's main and, behind, installs main and
runs `mand up --no-prompt`, which never asks at a prompt: what it would ask for stops it, named. It also leaves this
machine's schedule and wake hook as they are: the job runs inside the schedule's Hatchet worker, which `leave_watch`
would start again, the job with it.
"""
from __future__ import annotations

import base64
import copy
import contextlib
import getpass
import json
import os
import pwd
import re
import secrets
import shutil
import socket
import subprocess
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from importlib import metadata
from pathlib import Path
from typing import Callable

import yaml

from mandately.cli import grafana as grafana_cli
from mandately.cli import local
from mandately.cli.common import Ending
from mandately.cli.local import OVERRIDE, WATCH_EVERY, WATCH_STARTED, CliError, stack_dir
from mandately.core.yamlio import yaml_load
from mandately.core import lines as core_lines

PROJECT = "mandately"                   # compose.yml `name`
SERVICES = ("postgres", "hatchet", "mandately", "page", "dashboards", "grafana")
PAGE = "page"                           # Mandately's page, apart from the watch (STK-4709): it holds what the watch holds
LEDGER_HOST = "mandately-postgres"      # the stack's postgres, as the watch reaches it on Multica's network
PORTS = {"GRAFANA_PORT": 3000, "HATCHET_PORT": 8888, "HATCHET_GRPC_PORT": 7077, "POSTGRES_PORT": 5432,
         "MANDATELY_PORT": 8780}
DATABASE = "stack:postgres"             # a made key Postgres holds is in its volume too: never made again beside it
# The stack's files, from deploy/: what the folder holds, and what goes under image/deploy/ for the image's build.
FILES = ("compose.yml", "postgres-init.sh", ".env.example", "README.md", "backup.sh", "restore.sh", "rehearse.sh",
         "lib.sh", "state_backup.py", "mandately-backup.service", "mandately-backup.timer", "mandately-backup.cron")
TREES = ("grafana/provisioning", "grafana/dashboards")
IMAGE_FILES = ("Dockerfile", "Dockerfile.dockerignore", "entrypoint.sh", "state_backup.py")
EXECUTABLE = {"postgres-init.sh", "backup.sh", "restore.sh", "rehearse.sh", "state_backup.py", "entrypoint.sh"}
HEADER = """\
# Written by mand up on each run: where the mandately image is built from, and the network of a Multica on this
# server. Change a setting in .env, never here.
"""


def options(verb, _rules_opts) -> None:
    p = verb("up")
    p.add_argument("--dir", metavar="DIR", help="the stack's folder (default: ~/.local/share/mandately/stack)")
    p.add_argument("--rules-repo", metavar="URL",
                   help="the https URL of the repository that holds your rules (default: this checkout's origin)")
    p.add_argument("--admin-email", metavar="EMAIL",
                   help="your sign-in to Hatchet's dashboard (default: git's user.email)")
    p.add_argument("--follow", metavar="CHECKOUT",
                   help="the schedule's job: when the stack runs older code than this Mandately checkout's main, "
                        "install main and recreate the stack; a change that needs a person is said once")
    p.add_argument("--no-prompt", action="store_true",
                   help="never ask at a prompt: a setting it would ask for stops it, named; and leave this machine's "
                        "schedule and wake hook as they are, since the schedule's own job runs it")
    p.add_argument("--users", action="store_true",
                   help="only make a Grafana account for each person people.yml names, the owner an Admin and the "
                        "rest Viewers, each one-time password on your terminal; starts nothing")
    p.add_argument("--stop", action="store_true",
                   help="stop the stack's services on this server, their data kept; mand up starts them again")


@dataclass
class Io:
    """What `mand up` reads from and says to the outside, swappable in tests."""
    run: Callable[[list[str]], subprocess.CompletedProcess] = None      # a docker command whose output it reads
    stream: Callable[[list[str]], int] = None       # docker compose up, its progress on the terminal
    secret: Callable[[str], str] = None             # a hidden prompt: what is typed is never shown
    ask: Callable[[str], str] = None                # a visible prompt
    out: Callable[[str], None] = None
    free: Callable[[int], bool] = None              # whether a port on 127.0.0.1 is free
    ledger: Callable[[str], object] = None          # the stack's ledger at a URL, for Use its own token
    grafana: Callable = None                        # Grafana's admin API, (admin, url) -> call, for --users
    terminal: Callable = None                       # opens this terminal for --users' passwords; None without one
    long: Callable = None                           # pip and the new mand up, for --follow: (argv, timeout) -> done

    def __post_init__(self):
        self.run = self.run or _run
        self.stream = self.stream or (lambda argv: subprocess.run(argv).returncode)
        self.secret = self.secret or hidden
        self.ask = self.ask or _ask
        self.out = self.out or (lambda s="": print(s, flush=True))
        self.free = self.free or _free
        self.ledger = self.ledger or _ledger
        self.grafana = self.grafana or grafana_cli.http
        self.terminal = self.terminal or grafana_cli.terminal
        self.long = self.long or (lambda argv, timeout: subprocess.run(argv, capture_output=True, text=True,
                                                                       timeout=timeout, stdin=subprocess.DEVNULL))


def unattended(io: Io) -> Io:
    """`io` whose prompts stop the run instead (`--no-prompt`): a setting it would ask for is named, never waited on."""
    def stop(prompt: str) -> str:
        raise CliError(f"mand up needs an answer it would ask for at a prompt ({prompt.strip().rstrip(':')}), and runs "
                       f"with --no-prompt. Put it in {_home(local.env_file())} or the stack's .env, then run mand up.")
    io.secret, io.ask = stop, stop
    return io


def _ledger(url: str):
    from mandately.adapters import postgres
    return postgres.PostgresLedger(url)


def hidden(prompt: str) -> str:
    """A line typed at a prompt that never shows it: getpass turns the terminal's echo off."""
    try:
        return getpass.getpass(prompt).strip()
    except EOFError:
        return ""


def _ask(prompt: str) -> str:
    try:
        return input(prompt).strip()
    except EOFError:
        return ""


def _run(argv: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(argv, capture_output=True, text=True, timeout=60)


def _free(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        try:
            s.bind(("127.0.0.1", port))
        except OSError:
            return False
    return True


# --- where things are ------------------------------------------------------------------------------------------
def compose(d: Path, *args: str) -> list[str]:
    return ["docker", "compose", "--project-directory", str(d), "-f", str(d / "compose.yml"), "-f", str(d / OVERRIDE),
            *args]


# --- the files ---------------------------------------------------------------------------------------------------
def _copy(src: Path, dest: Path, top: Path) -> None:
    """One file, readable by the containers' own users (postgres and grafana read their mounts as themselves), and
    each folder between it and `top` too, whatever the umask."""
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, dest)
    os.chmod(dest, 0o755 if dest.name in EXECUTABLE else 0o644)
    for folder in dest.relative_to(top).parents:
        if folder != Path("."):
            os.chmod(top / folder, 0o755)


BUILT_FROM = "built-from"        # in the stack's folder: what the running stack was built from (STK-3350)


def source_of(dist) -> str:
    """What the installed package was built from: the commit pip recorded for an install from git (direct_url.json's
    vcs_info), else `version <version>`."""
    try:
        raw = dist.read_text("direct_url.json")
        commit = (json.loads(raw).get("vcs_info") or {}).get("commit_id") if raw else None
    except (ValueError, AttributeError):
        commit = None
    return commit or f"version {dist.version}"


def built_from(d: Path) -> str:
    """What the stack in `d` was last started from by `mand up` (`source_of`); "" when it never said."""
    try:
        return (d / BUILT_FROM).read_text().strip()
    except OSError:
        return ""


def write_files(d: Path, src: Path) -> None:
    """The stack's files from the package, written again on each run so an upgraded package brings its own. The .env
    and anything else in the folder, such as a backup key, stay."""
    d.mkdir(parents=True, exist_ok=True)
    os.chmod(d, 0o700)                  # the .env is in it
    for name in FILES:
        _copy(src / name, d / name, d)
    for tree in TREES:
        for f in sorted((src / tree).rglob("*")):
            if f.is_file():
                _copy(f, d / f.relative_to(src), d)


def pyproject(dist) -> str:
    """A pyproject.toml for the installed package, from its own metadata: its name, version, dependencies, extras and
    commands, so the image installs what pipx installed."""
    deps, extras = [], {}
    for r in dist.requires or []:
        req, _, marker = r.partition(";")
        extra = re.fullmatch(r"\s*extra\s*==\s*[\"']([^\"']+)[\"']\s*", marker) if marker else None
        if extra:
            extras.setdefault(extra[1], []).append(req.strip())
        else:
            deps.append(r.strip())
    scripts = {e.name: e.value for e in dist.entry_points if e.group == "console_scripts"}
    q = json.dumps                      # a JSON string is a TOML string
    return "\n".join([
        "# Written by mand up from the installed package's metadata: the image's build of it (deploy/Dockerfile).",
        "[build-system]", 'requires = ["setuptools>=77"]', 'build-backend = "setuptools.build_meta"', "",
        "[project]", f"name = {q(dist.metadata['Name'])}", f"version = {q(dist.version)}", 'readme = "README.md"',
        f"requires-python = {q(dist.metadata['Requires-Python'] or '>=3.11')}", f"dependencies = {q(deps)}", "",
        "[project.optional-dependencies]", *(f"{k} = {q(v)}" for k, v in sorted(extras.items())), "",
        "[project.scripts]", *(f"{k} = {q(v)}" for k, v in sorted(scripts.items())), "",
        "[tool.setuptools.packages.find]", 'where = ["src"]', "",
        "[tool.setuptools.package-data]", '"*" = ["*", "*/*", "*/*/*", "*/*/*/*"]', ""])


def write_image(dest: Path, src: Path, pkg: Path, dist) -> None:
    """The image's build context, made new on each run: the package under src/, its pyproject.toml, README.md and
    LICENSE, and the entrypoint's files under deploy/, where deploy/Dockerfile and its .dockerignore look for them."""
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(pkg, dest / "src" / "mandately",
                    ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "stack"))
    for name in IMAGE_FILES:
        _copy(src / name, dest / "deploy" / name, dest)
    (dest / "pyproject.toml").write_text(pyproject(dist))
    meta = dist.read_text("METADATA") or ""
    (dest / "README.md").write_text(meta.split("\n\n", 1)[1] if "\n\n" in meta else "# Mandately\n")
    licence = dist.read_text("licenses/LICENSE") or dist.read_text("LICENSE")
    expression = dist.metadata.get("License-Expression") or "see the package"
    (dest / "LICENSE").write_text(licence or f"License: {expression}\n")


def override(multica: "Multica | None", carried: "Carried | None" = None, grafana_nets: list[str] = ()) -> str:
    """compose.override.yml: the image built from image/, and with a Multica on this server, its network for the
    watch, which reaches the stack's own postgres by a name Multica's network lacks; for each service the files and
    folders it holds (`carry`: the App's key, the box key and its pair, the people's own board tokens, the seats' keys,
    the zones' clones), each mounted read-only at its own path, a folder with its group; with the networks of the
    team's Grafana datasources (cli/grafana.py), Grafana's. The page gets the watch's own (its env file is the
    watch's, deploy/compose.yml), so a stack whose page ran in the watch moves to it at its next mand up."""
    services: dict = {"mandately": {"build": {"context": "./image"}}, "dashboards": {"build": {"context": "./image"}}}
    doc: dict = {"services": services}
    for service, paths in (carried.mounts.items() if carried else ()):
        if paths:
            services.setdefault(service, {})["volumes"] = [f"{p}:{p}:ro" for p in paths]
        if carried.groups.get(service):
            services.setdefault(service, {})["group_add"] = carried.groups[service]
    if multica:
        services["postgres"] = {"networks": {"default": {"aliases": [LEDGER_HOST]}}}
        services["mandately"]["networks"] = ["default", "multica"]
        services["mandately"]["environment"] = {
            "MANDATELY_LEDGER_URL": f"postgresql://mandately:${{MANDATELY_DB_PASSWORD}}@{LEDGER_HOST}:5432/mandately"
                                    "?sslmode=disable"}
        doc["networks"] = {"multica": {"name": multica.network, "external": True}}
    services[PAGE] = copy.deepcopy(services["mandately"])
    grafana_cli.override(doc, list(grafana_nets))
    return HEADER + yaml.safe_dump(doc, sort_keys=False)


# --- the settings ------------------------------------------------------------------------------------------------
ENV_HEADER = """\
# Mandately's stack: its settings, written by mand up and readable by you only. A later mand up keeps every value here
# and fills only what is missing. A change takes effect at the next mand up, or docker compose up -d in this folder.
"""


def render_env(example: str, values: dict[str, str]) -> str:
    """.env.example with each value filled in: its comments say what every setting is. Its opening lines, which say
    how to make a .env by hand, give way to ENV_HEADER."""
    lines = example.splitlines()
    while lines and lines[0].startswith("#"):
        lines.pop(0)
    out, done = ENV_HEADER.splitlines(), set()
    for line in lines:
        m = re.match(r"^([A-Z_][A-Z0-9_]*)=", line)
        if m:
            done.add(m[1])
            line = f"{m[1]}={values.get(m[1], '')}"
        out.append(line)
    out += [f"{k}={v}" for k, v in values.items() if k not in done]
    return "\n".join(out) + "\n"


def set_env(path: Path, changes: dict[str, str]) -> None:
    """Each setting in `changes` written into the .env at `path`, in place, every other line kept; mode 0600."""
    lines = path.read_text().splitlines() if path.is_file() else []
    left = dict(changes)
    for i, line in enumerate(lines):
        m = re.match(r"^([A-Z_][A-Z0-9_]*)=", line)
        if m and m[1] in left:
            lines[i] = f"{m[1]}={left.pop(m[1])}"
    lines += [f"{k}={v}" for k, v in left.items()]
    local.write_private(path, "\n".join(lines) + "\n")


def https_url(root: Path) -> str | None:
    """This checkout's origin as an https URL, which the stack clones with its token."""
    own = local.github_repo(root)
    if own:
        return f"https://github.com/{own}.git"
    url = local.git(root, "remote", "get-url", "origin", check=False)
    return url if url.startswith("https://") else None


def ledger_url(values: dict[str, str]) -> str:
    """The stack's ledger as every `mand` on this server reaches it: the mandately role, on the port Postgres is
    published on, on loopback."""
    return (f"postgresql://mandately:{values['MANDATELY_DB_PASSWORD']}@127.0.0.1:{values['POSTGRES_PORT']}/mandately"
            "?sslmode=disable")


def has_psycopg() -> bool:
    import importlib.util
    return importlib.util.find_spec("psycopg") is not None


COMPOSE_VAR = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)(?:(:?[-+?])([^}]*))?\}")


def watch_environ(d: Path | None = None) -> dict[str, str] | None:
    """What the stack's watch reads from its environment, as this server sees it, for `mand ready` (STK-3224): each
    variable compose.yml gives the `mandately` service, its value from the stack's .env as compose reads it, each
    connection's variable in connections.env as MANDATELY_<KIND>_<NAME> (STK-3225, needs.kind_env reads it), and a
    file compose mounts for the watch (`${NAME:+/run/mandately/...}`) as the .env's own path, the file on this server.
    A variable compose gives the watch is a key here, empty when the .env holds none; one it does not give is no key.
    None when mand up set up no stack here; {} when its compose.yml cannot be read."""
    d = d or stack_dir()
    if not (d / ".env").is_file() or not (d / OVERRIDE).is_file():
        return None
    values = local.read_env_file(d / ".env")
    try:
        doc = yaml_load((d / "compose.yml").read_text()) or {}
        given = ((doc.get("services") or {}).get("mandately") or {}).get("environment") or {}
    except (OSError, yaml.YAMLError, AttributeError):
        return {}
    if isinstance(given, list):
        given = dict(str(x).split("=", 1) if "=" in str(x) else (str(x), None) for x in given)
    if not isinstance(given, dict):
        return {}

    def value(m: re.Match) -> str:
        name, op, alt = m.group(1), m.group(2) or "", m.group(3) or ""
        have = values.get(name)
        if op.endswith("+"):                    # a mounted file: its path on this server is the .env's own
            return (have or "") if (have if op == ":+" else have is not None) else ""
        if op.endswith("-"):
            return have if (have if op == ":-" else have is not None) else alt
        return have or ""
    out = {str(k): ("" if v is None else COMPOSE_VAR.sub(value, str(v)).replace("$$", "$")) for k, v in given.items()}
    out.update(local.read_env_file(d / CONNECTIONS_ENV) if (d / CONNECTIONS_ENV).is_file() else {})   # STK-3225
    return out


# --- Docker and Multica ------------------------------------------------------------------------------------------
@dataclass
class Multica:
    project: str        # its compose project
    container: str      # its backend container
    network: str
    port: int
    service: str = "backend"    # its compose service, a name every container on its network reaches it by

    @property
    def url(self) -> str:
        """Multica as the stack's containers reach it on its network."""
        return f"http://{self.service}:{self.port}"


def check_docker(run) -> None:
    try:
        r = run(["docker", "version", "--format", "{{.Server.Version}}"])
    except FileNotFoundError as e:
        raise CliError("Docker is not installed. Install Docker Engine and its compose plugin, as Docker's guide says, "
                       "then run mand up again.") from e
    if r.returncode != 0:
        why = (r.stderr or r.stdout).strip().splitlines()
        if "permission denied" in (r.stderr or "").lower():
            raise CliError("Docker refused this user. Add it to the docker group with sudo usermod -aG docker $USER, "
                           "sign in again, then run mand up again.")
        raise CliError(f"Docker did not answer ({why[0] if why else 'no reason given'}). Start it, then run mand up "
                       "again.")
    if run(["docker", "compose", "version"]).returncode != 0:
        raise CliError("Docker's compose plugin is missing. Install it as Docker's guide says, then run mand up again.")


def find_multica(run) -> Multica | None:
    """Multica on this server: a running backend container of its self-host compose project, and its network."""
    r = run(["docker", "ps", "--filter", "label=com.docker.compose.service=backend", "--format",
             '{{.Names}}\t{{.Image}}\t{{.Label "com.docker.compose.project"}}'])
    for line in (r.stdout or "").splitlines() if r.returncode == 0 else []:
        name, image, project = (line.split("\t") + ["", ""])[:3]
        if "multica" not in image and project != "multica":
            continue
        i = run(["docker", "inspect", "--format", "{{json .NetworkSettings}}", name])
        try:
            settings = json.loads(i.stdout) if i.returncode == 0 else {}
        except ValueError:
            settings = {}
        networks = list(settings.get("Networks") or {})
        if not networks:
            continue
        ports = [int(k.split("/")[0]) for k in (settings.get("Ports") or {}) if k.endswith("/tcp")]
        network = f"{project}_default" if f"{project}_default" in networks else networks[0]
        return Multica(project, name, network, 8080 if 8080 in ports or not ports else ports[0])
    return None


def docker_ports(run) -> set[int]:
    """The host ports Docker's containers publish: a port published without its userland proxy is free to a bind."""
    r = run(["docker", "ps", "--format", "{{.Ports}}"])
    return {int(p) for p in re.findall(r":(\d+)->", r.stdout or "")} if r.returncode == 0 else set()


def pick_port(want: int, taken: set[int], free: Callable[[int], bool]) -> int:
    for port in range(want, want + 100):
        if port not in taken and free(port):
            return port
    raise CliError(f"Ports {want} to {want + 99} on 127.0.0.1 are all taken. Free one, or set its port in .env, then "
                   "run mand up again.")


def has_database(run) -> bool:
    r = run(["docker", "volume", "ls", "-q", "--filter", f"name={PROJECT}_postgres_data"])
    return f"{PROJECT}_postgres_data" in (r.stdout or "").split()


# --- the command -------------------------------------------------------------------------------------------------
def passwords() -> tuple[str, ...]:
    """The keys the stack makes that Postgres holds (`DATABASE`): a new one would lock the stack out of its own data."""
    from mandately.evidence import rotation
    return tuple(k.name for k in rotation.made() if DATABASE in k.held_by)


def make(m) -> str:
    """A key as its row's `made` says (evidence.rotation `Made`): hex keeps a password to letters and digits, which a
    connection URL takes as it is; base64url is a seal as Fernet reads one."""
    raw = secrets.token_bytes(m.bytes)
    return m.prefix + (raw.hex() if m.as_ == "hex" else base64.urlsafe_b64encode(raw).decode())


def settings(have: dict[str, str], io: Io, root: Path | None, args, multica: Multica | None) -> dict:
    """The settings the .env lacks, made or asked for; a setting it holds is never changed, but for a loopback
    MULTICA_SERVER_URL beside a same-server Multica, which no container reaches (STK-3019). The keys the stack makes are
    the default pack's rows with `made` (STK-3860)."""
    from mandately.evidence import rotation
    new: dict[str, str] = {}

    def lacks(key: str) -> bool:
        return not have.get(key) and key not in new

    for k in rotation.made():
        if lacks(k.name):
            new[k.name] = make(k.made)
    if lacks("HATCHET_ADMIN_EMAIL"):
        email = args.admin_email or (local.git(root, "config", "user.email", check=False) if root else "")
        new["HATCHET_ADMIN_EMAIL"] = email or io.ask("Your email address, for your sign-in to Hatchet's dashboard: ")
        if not new["HATCHET_ADMIN_EMAIL"]:
            raise CliError("Hatchet needs an email address for your sign-in. Give one with --admin-email, then run "
                           "mand up again.")
    taken = docker_ports(io.run)
    for key, want in PORTS.items():
        if lacks(key):
            new[key] = str(pick_port(want, taken, io.free))
            taken.add(int(new[key]))
    for key, url in (("HATCHET_URL", "HATCHET_PORT"), ("GRAFANA_URL", "GRAFANA_PORT")):
        if lacks(key):
            new[key] = f"http://localhost:{have.get(url) or new[url]}"
    if lacks("HATCHET_COOKIE_DOMAIN"):
        new["HATCHET_COOKIE_DOMAIN"] = "localhost"
    if lacks("MANDATELY_RULES_REPO"):
        repo = args.rules_repo or (https_url(root) if root else None) or io.ask(
            "The https URL of the repository that holds your rules: ")
        if not repo:
            raise CliError("The watch needs the repository that holds your rules. Run mand up in its checkout, or give "
                           "its https URL with --rules-repo.")
        new["MANDATELY_RULES_REPO"] = repo
    if lacks("MULTICA_SERVER_URL") or (multica and loopback(have["MULTICA_SERVER_URL"])):
        url = multica.url if multica else os.environ.get("MULTICA_SERVER_URL", "")
        if url:
            new["MULTICA_SERVER_URL"] = url
    if lacks("MULTICA_APP_URL") and os.environ.get("MULTICA_APP_URL"):
        new["MULTICA_APP_URL"] = os.environ["MULTICA_APP_URL"]     # where people open it: mand start writes it
    if lacks("MULTICA_TOKEN"):
        from mandately.adapters import multica as multica_adapter
        token = (os.environ.get("MULTICA_TOKEN") or multica_adapter.cli_login().get("token")
                 or io.secret("The Mandately account's Multica token, mul_... (hidden): "))
        if token:
            new["MULTICA_TOKEN"] = token
    if lacks("GITHUB_TOKEN"):
        token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
        signin = "" if token else gh_token()
        token = token or signin or io.secret("Mandately's GitHub token (hidden): ")
        if token:
            new["GITHUB_TOKEN"] = token
            if signin:
                new[SOURCE] = GH
    elif have.get(SOURCE) == GH:
        signin = gh_token()                 # the sign-in's token after a gh auth login again
        if signin and signin != have.get("GITHUB_TOKEN"):
            new["GITHUB_TOKEN"] = signin
    return new


SOURCE, GH = "MANDATELY_GITHUB_SOURCE", "gh"     # where the stack's GITHUB_TOKEN came from: the gh sign-in, or ""


def gh_token() -> str:
    """The token of this user's gh sign-in, or "" (no gh, or not signed in)."""
    gh = shutil.which("gh")
    if not gh:
        return ""
    try:
        r = subprocess.run([gh, "auth", "token", "--hostname", "github.com"], capture_output=True, text=True,
                           timeout=30, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return ""
    return r.stdout.strip() if r.returncode == 0 else ""


OWN = "MANDATELY_OWN_GITHUB_TOKEN"      # cli/integrations.py OWN_SECRET: the token of its own, until it is used


def switch_token(have: dict[str, str], new: dict[str, str], io: Io,
                 now: datetime | None = None) -> tuple[list[str], Callable[[], None] | None]:
    """Use its own token (STK-3116): GITHUB_TOKEN in Mandately's tokens file, when it is not the stack's, is a token of
    Mandately's own. It goes into the .env changes `new` as MANDATELY_OWN_GITHUB_TOKEN, for the page's Test; once an
    owner chose Use its own token for it (the stack's ledger, core.token_choice `chosen`), as GITHUB_TOKEN, the one
    explicit replace a later run makes. A token that changed after the choice drops it, so only a tested token is used.
    Read from the file only, never argv or a prompt. (the lines to say, never the token; what to keep on the ledger
    once the .env is written, or None)"""
    from mandately.core import token_choice
    home = _home(local.env_file())
    filed = local.read_env_file(local.env_file()).get("GITHUB_TOKEN", "").strip()
    used = new.get("GITHUB_TOKEN") or have.get("GITHUB_TOKEN", "")
    carried = have.get(OWN, "")
    if not filed or filed == used:
        if carried:
            new[OWN] = ""                   # nothing waits any more
        return [], None
    now = now or datetime.now(timezone.utc)
    url = ledger_url(have) if have.get("POSTGRES_PORT") and have.get("MANDATELY_DB_PASSWORD") else None

    def keep(state: str, why: str = "") -> None:
        try:
            with _opened(io, url) as led:
                if led is not None:
                    token_choice.settle(led, state, now, why)
        except Exception:  # noqa: BLE001 - the mark is the record of it; the .env decides which token is used
            pass

    try:
        with _opened(io, url) as led:
            choice = token_choice.chosen(led) if led is not None else None
    except Exception:  # noqa: BLE001 - a stack that is down keeps the choice for the next run
        choice = None
    if choice and choice["state"] == "chosen" and filed == carried:
        new["GITHUB_TOKEN"], new[OWN], new[SOURCE] = filed, "", ""
        return [f"Mandately's posts and reads now use its own GitHub token, from {home}, as {choice['name']} chose. "
                "Your agents' pushes stay on your sign-in."], lambda: keep("done")
    if filed != carried:
        new[OWN] = filed
    if choice and choice["state"] == "chosen":
        keep("dropped", f"The token in {home} changed after {choice['name']} chose it. Test it, then use it again.")
    return [f"A GitHub token of Mandately's own is in {home}. To use it, test it on Integrations' GitHub card and "
            "choose Use its own token there. Then run mand up again."], None


# The one carrier (STK-3321): every key a service of the stack holds reaches that service one way, its env file, from
# the keys' registry (keys.yml, evidence.rotation: the default pack's rows of the stack's own keys under the team's),
# never from a list of its own here. deploy/compose.yml gives each service that holds keys its env file (`env_file`):
# connections.env the watch's, dashboards.env the dashboards' and grafana.env Grafana's (cli/local.py
# `carried_services`). A key's value comes from the tokens file, but for the stack's own that this run decides
# (`DECIDED`: the GitHub token after the gh sign-in and an owner's Use its own token, the Multica token), from the .env. How a key goes is what declares it
# (adapters/needs.py): a connection's variable as MANDATELY_<KIND>_<NAME>, so two connections that read one name (the
# boxes' AWS keys and the AWS bill's) each keep their own and the watch hands each its own (needs.kind_env); a file or a
# folder by its own variable, mounted read-only at its path for each service that holds it, a folder with its group;
# any other key under its own name. Each file is named, never read; the services' user reads it through one ACL entry,
# which the run checks. While the team's keys.yml names no holder, the watch holds what the connections its rules turn
# on declare, and Grafana what its datasources name, as before the registry.
CONNECTIONS_ENV = local.CONNECTIONS_ENV
WATCH = "mandately"                   # the service that runs the watch
DECIDED = ("GITHUB_TOKEN", "MULTICA_TOKEN", OWN)
# What the stack's .env held before: the cloud's keys under B31's names, the box key's pair, the people's board tokens
# and the seats' keys (STK-3042 B31, B35, B38), the App's three settings (STK-3202) and the zones' clones (B23). Emptied:
# compose reads none of them now, each goes in its service's env file.
LEGACY = (*(f"MANDATELY_CLOUD_{k}" for k in ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_SESSION_TOKEN",
                                              "AWS_REGION", "HCLOUD_TOKEN", "AZURE_TENANT_ID", "AZURE_CLIENT_ID",
                                              "AZURE_CLIENT_SECRET")),
          "MANDATELY_BOX_KEY", "MANDATELY_BOX_PUB", "MANDATELY_INBOX_TOKENS", "MANDATELY_SEAT_TOKENS",
          "MANDATELY_GITHUB_APP_ID", "MANDATELY_GITHUB_APP_KEY", "MANDATELY_GITHUB_APP_INSTALLATION",
          "MANDATELY_ZONE_CLONES")


@dataclass
class Carried:
    """What the carrier wrote: each service's env file, and what the override gives each service."""
    files: dict[str, dict[str, str]] = field(default_factory=dict)     # {service: its env file's {NAME: value}}
    mounts: dict[str, list[str]] = field(default_factory=dict)         # {service: paths mounted read-only at their own}
    groups: dict[str, list[str]] = field(default_factory=dict)         # {service: the groups of its folders}
    lines: list[str] = field(default_factory=list)


def held_environ(d: Path | None = None) -> dict[str, tuple[str, dict[str, str]]] | None:
    """{each service the carrier writes an env file for (`local.carried_services`, as the stack's compose.yml names
    them): (that file's name, what it holds on this server, {} when it is not there)}, for `mand ready` to name a key a row
    says a service holds and its file lacks (STK-3321). None when mand up set up no stack here."""
    d = d or stack_dir()
    if not (d / ".env").is_file() or not (d / OVERRIDE).is_file():
        return None
    try:
        compose = yaml_load((d / "compose.yml").read_text()) or {}
    except (OSError, yaml.YAMLError):
        compose = None
    services = local.carried_services(compose) if isinstance(compose, dict) else local.carried_services()
    return {s: (name, local.read_env_file(d / name)) for s, name in services.items()}


def stack_settings(d: Path | None = None) -> dict[str, str] | None:
    """The stack's .env as this server holds it, for `mand ready` to name a key the stack makes that it lacks
    (STK-3860). None when mand up set up no stack here."""
    d = d or stack_dir()
    if not (d / ".env").is_file() or not (d / OVERRIDE).is_file():
        return None
    return local.read_env_file(d / ".env")


def write_secrets(f: Path, values: dict[str, str]) -> bool:
    """The env file `f` one of the stack's services reads (`env_file`), from `values`, private (0600) as the .env is: a
    NAME=value line each, a value with a line break left out. True when it changed."""
    text = "".join(f"{k}={v}\n" for k, v in sorted(values.items()) if "\n" not in v)
    try:
        if f.read_text() == text:
            return False
    except OSError:
        pass
    local.write_private(f, text)
    return True


def _rules(root: Path | None):
    """(the connections the rules on origin's main turn on, as (kind, its section), and the keys' registry there); or
    (None, the default pack's rows alone, why) when this is no checkout of the rules, or they cannot be read."""
    from mandately.evidence import rotation
    alone = rotation.Keys(rotation.defaults().keys)
    if root is None:
        return None, alone, "mand up ran outside a checkout of your rules"
    try:
        folder = local.merged_rules(root, local.state_dir(root) / "up-rules")
        return (local.connection_sections(local.load_connections(folder)), local.load_keys(folder, None), "")
    except (CliError, OSError) as e:
        return None, alone, f"Your rules on main cannot be read ({str(e).rstrip('.')})"


def carry(d: Path, root: Path | None, have: dict[str, str], new: dict[str, str], found, filed: dict[str, str],
          home: str) -> Carried:
    """Each service's env file from the registry (above), written; the .env's old names emptied into `new`. Says which
    connection variables the watch reads when they change, each new file and folder a service has, never a value; each
    one the rules need that the tokens file lacks; and why nothing of the connections was carried when the rules cannot
    be read, their files and mounts then left as they were. `found` is the team's Grafana datasources
    (cli/grafana.py `datasources`)."""
    from mandately.adapters import needs
    for k in LEGACY:
        if have.get(k):
            new[k] = ""
    grafana_cli.legacy(have, new)
    sections, keys, why = _rules(root)
    values = {**have, **new}
    source = {**filed, **{k: values.get(k, "") for k in DECIDED}}
    declared = needs.named(sections) if sections is not None else {}
    own, out, lacked = needs.own(), Carried(), set()

    made = {k.name for k in keys.keys if k.made is not None}       # the stack makes them: never carried (STK-3860)

    def holds(service: str, name: str) -> bool:
        row = keys.row(name)
        if name in made:
            return False
        if row is not None or keys.registered:
            return row is not None and f"stack:{service}" in row.held_by
        return (service == WATCH and name in declared) or (service == "grafana" and name in found.names)

    if sections is None:
        out.lines.append(f"{why}, so mand up carried no connection's variables: {_home(d / CONNECTIONS_ENV)} keeps "
                         "them as it had them. Run mand up in a checkout of your rules to carry them.")
    for n, ds in found.names.items():
        if not holds("grafana", n):
            out.lines.append(f"The datasource {ds} names {n}, which keys.yml holds for no stack:grafana, so it cannot "
                             f"sign in. Add `{n}: {{held_by: stack:grafana}}` to keys.yml by pull request.")
        elif not source.get(n):
            out.lines.append(f"The datasource {ds} names {n}, which {home} lacks, so it cannot sign in. Put it there, "
                             "then run mand up again.")
    for service, name in local.carried_services().items():
        f = d / name
        before = local.read_env_file(f) if f.is_file() else {}
        vals: dict[str, str] = {}
        decided: set[str] = set()
        files = [n for n in needs.declared_files() if holds(service, n.variable)
                 and (n.stack or (sections is not None and n in needs.files(sections)))]
        for n in files:
            decided |= {n.variable, *n.goes_with}
            if n.goes_with and not source.get(n.goes_with[0]):
                continue                        # no App in the tokens file: neither its key nor its settings go
            kept, said = _carry_file(n, source, home)
            out.lines += said
            if not kept:
                continue
            vals[n.variable] = ":".join(kept)
            vals.update({g: source[g] for g in n.goes_with if source.get(g)})
            if any(before.get(k) != vals.get(k) for k in (n.variable, *n.goes_with)):
                out.lines.append(n.said.format(paths=", ".join(kept), **{g: vals.get(g, "") for g in n.goes_with})
                                 if n.said else f"The watch has {n.what} {', '.join(kept)}, mounted read-only.")
        if sections is not None:
            got, lacking = needs.carried(source, sections, lambda v, s=service: holds(s, v))
            vals.update(got)
            out.lines += [f"Your rules turn on a connection that reads {v}, which {home} lacks, so the watch goes "
                          "without it. Put it there, then run mand up again." for v in lacking if v not in lacked]
            lacked |= set(lacking)
            earlier = {k: v for k, v in before.items() if k.startswith(needs.ENV_PREFIX) and k not in own
                       and k not in decided}
            if service == WATCH and got != earlier:
                out.lines.append(
                    f"The watch reads {len(got)} variable{'' if len(got) == 1 else 's'} of your connections from "
                    f"{_home(f)}, taken from the tokens file: {', '.join(sorted(got))}." if got else
                    f"The tokens file {home} holds nothing your rules' connections read, so the watch reads none from "
                    f"{_home(f)}.")
        rows = [k.name for k in keys.keys if f"stack:{service}" in k.held_by and k.name not in made]
        if not keys.registered and service == "grafana":
            rows += [v for v in found.names if keys.row(v) is None]
        for v in rows:
            if v in decided or (v in declared and v not in own):
                continue                        # a file, or a connection's variable: carried above
            decided.add(v)
            if source.get(v):
                vals[v] = source[v]
        if sections is None:                    # the connections' own stay as they were
            vals = {**{k: v for k, v in before.items() if k not in decided}, **vals}
        write_secrets(f, vals)
        out.files[service] = vals
        out.mounts[service], out.groups[service] = mounts(vals)
    out.lines = list(dict.fromkeys(out.lines))  # a file two services hold is said once
    return out


def mounts(held: dict[str, str]) -> tuple[list[str], list[str]]:
    """Each file or folder an env file names by a declared File's variable that is one on this server, with a file's
    pair: the read-only mounts at their own paths that the override gives its service, and the folders' groups."""
    from mandately.adapters import needs
    out: list[str] = []
    groups: list[str] = []
    for n in needs.declared_files():
        for part in (held.get(n.variable) or "").split(":"):
            if not part:
                continue
            if n.folder:
                if Path(part).is_dir() and part not in out:
                    out.append(part)
                    groups.append(str(Path(part).stat().st_gid))
                continue
            for q in ([part, part + n.pair] if n.pair else [part]):
                if Path(q).is_file() and q not in out:
                    out.append(q)
    return out, sorted(set(groups))


def _carry_file(n, filed: dict[str, str], home: str) -> tuple[list[str], list[str]]:
    """The files (or, `folder`, folders) the File need `n` reads that are on this server, by the path the tokens file
    `filed` names (`many`: `:`-separated full paths), else its default; each file with its `pair` beside it. Each is
    named, never read. What to say: a named path that is none, a missing pair, and what the stack's services cannot read
    (the one ACL entry they need). (the paths, the lines to say)"""
    named = str(filed.get(n.variable) or "").strip()
    parts = [x.strip() for x in named.split(":") if x.strip()] if n.many else [named or n.default]
    kept, lines = [], []
    if n.goes_with and not named:
        return [], [f"{n.variable} in {home} names no file, so {n.without}. Set it to the path of {n.what}, then run "
                    "mand up again."]
    kind = "folder" if n.folder else "file"
    for part in parts:
        f = Path(part).expanduser() if part else None
        if f is None or not f.is_absolute() or not (f.is_dir() if n.folder else f.is_file()):
            if named:
                lines.append(f"{n.variable} in {home} names {part}, which is not a {kind} on this server, so "
                             f"{n.without}.")
            continue
        if n.pair and not f.with_name(f.name + n.pair).is_file():
            fix = f"Make the pair with {n.make.format(path=f)}" if n.make else f"Put {f}{n.pair} there"
            lines.append(f"{n.what[:1].upper()}{n.what[1:]} {f} has no {f}{n.pair} beside it, so {n.without}. {fix}, "
                         "then run mand up again.")
            continue
        kept.append(str(f.resolve()))
        if not n.folder:
            lines += _stack_reads(f, n.what, n.unread or n.without)
    return kept, lines


def _stack_reads(path: Path, what: str, until: str) -> list[str]:
    """What to say when the stack's services cannot read the secret file `path` ("{what} {path}"), or when their uid
    is someone's on this server, so a grant to it would be that account's too: nothing when they read it and the uid is
    free. `until` says what does not happen meanwhile."""
    from mandately.adapters import github
    account = stack_account()
    if account and readable_by_stack(path):
        return [f"The stack's services run as uid {github.STACK_UID}, the account {account} on this server, so "
                f"{account} can read {what} {path} too. Unless {account} is the stack's own account, take that back "
                f"with setfacl -x u:{github.STACK_UID} {path}, and give {account} another uid."]
    if account:
        return [f"The stack's services run as uid {github.STACK_UID}, which cannot read {what} {path}. On this server "
                f"that uid is the account {account}, so letting the services read it would let {account} read it too. "
                f"Give {account} another uid first, until getent passwd {github.STACK_UID} prints nothing, then run "
                f"mand up again. Until then {until}."]
    if not readable_by_stack(path):
        return [f"The stack's services run as uid {github.STACK_UID}, which cannot read {what} {path}. Let them read "
                f"it, and nobody else: setfacl -m u:{github.STACK_UID}:r {path}. Until then {until}."]
    return []


def stack_account() -> str | None:
    """The name of this server's account with the stack's uid, or None while the uid is free. A grant to the uid is
    a grant to that account too, so mand up never tells anyone to make one while the uid is someone's (STK-3202)."""
    from mandately.adapters import github
    try:
        return pwd.getpwuid(github.STACK_UID).pw_name
    except KeyError:
        return None


def readable_by_stack(key: Path) -> bool:
    """Whether the stack's user may read the key: it owns it, or the key's ACL names it with read. A key it cannot
    read, its owner's alone, is the usual case; the mode is never widened for it (adapters/github.py `shared_with`)."""
    from mandately.adapters import github
    if key.stat().st_uid == github.STACK_UID:
        return True
    return bool((github.acl_users(key) or {}).get(github.STACK_UID, 0) & 0o4)


@contextlib.contextmanager
def _opened(io: Io, url: str | None):
    """The stack's ledger at `url` for one read or write, closed after; None when there is no URL."""
    led = io.ledger(url) if url else None
    try:
        yield led
    finally:
        if led is not None:
            getattr(led, "close", lambda: None)()


def loopback(url: str) -> bool:
    """Whether `url` names this machine's loopback, which inside a container is the container itself."""
    import urllib.parse
    host = (urllib.parse.urlsplit(url if "://" in url else f"http://{url}").hostname or "").lower()
    return host in ("localhost", "::1") or host.startswith("127.")


@contextlib.contextmanager
def stack_env(env: Path):
    """docker compose with each key the stack's .env sets taken out of its environment, so the .env's value is the one
    it puts in the containers: compose takes its own environment's over the .env's, and every `mand` here has the
    tokens file's MULTICA_SERVER_URL, a loopback address, in its environment."""
    keys = set(local.read_env_file(env))
    kept = {k: os.environ.pop(k) for k in sorted(keys) if k in os.environ}
    try:
        yield
    finally:
        os.environ.update(kept)


def claude_key(io: Io, ask: bool = True) -> bool:
    """The Claude key for the agents the runner beside your daemon starts (`mand runner start --model-key
    ANTHROPIC_API_KEY`), kept in Mandately's tokens file; Enter skips it, and `mand start`, whose daemon has Claude
    Code's sign-in, skips the question (`ask` False). True when one was added."""
    if not ask or os.environ.get("ANTHROPIC_API_KEY") or local.read_env_file(local.env_file()).get("ANTHROPIC_API_KEY"):
        return False
    key = io.secret("Your Claude key, for the agents your runner starts (hidden; press Enter to skip): ")
    if not key:
        return False
    f = local.env_file()
    f.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    set_env(f, {"ANTHROPIC_API_KEY": key})
    return True


def _home(p: Path) -> str:
    return "~/" + str(p.relative_to(Path.home())) if p.is_relative_to(Path.home()) else str(p)


def stop(d: Path, io: Io) -> int:
    """`mand up --stop`: the stack's services stopped with docker compose, their volumes and the folder kept, so `mand
    up` starts them as they were. The watch ends the pass in hand first (deploy/compose.yml `stop_grace_period`). Settings
    > Setup check names it beside `mand up`: the page is served by the stack, so it starts and stops nothing itself."""
    if not (d / "compose.yml").is_file() or not (d / OVERRIDE).is_file():
        raise CliError(f"No stack in {_home(d)} to stop. To start one, run mand up.")
    check_docker(io.run)
    with stack_env(d / ".env"):
        stopped = io.stream(compose(d, "stop", *SERVICES))
    if stopped != 0:
        raise CliError(f"docker compose could not stop the stack. Its messages are above. To see each service, run "
                       f"docker compose ps in {_home(d)}.")
    io.out(f"Mandately's stack in {_home(d)} is stopped, its data kept. To start it again, run mand up.")
    return 0


def cmd_up(args, io: Io | None = None, claude_prompt: bool = True) -> int:
    io = io or Io()
    if getattr(args, "follow", None):
        from mandately.cli import follow
        return follow.follow(args, io)
    if getattr(args, "no_prompt", False):
        io, claude_prompt = unattended(io), False
    root = local.repo_root(Path(args.repo).resolve() if args.repo else Path.cwd())
    if getattr(args, "users", False):
        grafana_cli.users(root, local.read_env_file(stack_dir(args.dir) / ".env"), io)
        return 0
    if getattr(args, "stop", False):
        return stop(stack_dir(args.dir), io)
    check_docker(io.run)
    if not has_psycopg():
        raise CliError("Every mand on this server will read the stack's ledger in Postgres, and this mand lacks "
                       "psycopg to reach it. Run pipx inject mandately 'psycopg[binary]', then run mand up again.")
    d = stack_dir(args.dir)
    env = d / ".env"
    have = local.read_env_file(env)
    missing = [k for k in passwords() if not have.get(k)]
    if missing and has_database(io.run):
        raise CliError(f"The stack's database is there, but {_home(env)} lacks {missing[0]}. Put back the .env it was "
                       "made with, then run mand up again: a new password would lock the stack out of its own data.")
    multica = find_multica(io.run)
    src = local.source()
    try:
        dist = metadata.distribution("mandately")
    except metadata.PackageNotFoundError as e:
        raise CliError("Mandately is not installed as a package here. Install it with pipx install mandately, then "
                       "run mand up again.") from e

    new = settings(have, io, root, args, multica)
    switched, chosen = switch_token(have, new, io)
    home, filed = _home(local.env_file()), local.read_env_file(local.env_file())
    sources = grafana_cli.datasources(root, yaml_load((src / "compose.yml").read_text()), home)
    grafana_nets, joined = grafana_cli.networks(filed, io.run, home)
    switched += sources.lines + joined
    keyed = claude_key(io, claude_prompt)
    write_files(d, src)
    carried = carry(d, root, have, new, sources, filed, home)    # STK-3321: every key a service holds, one way
    switched += carried.lines
    restart = grafana_cli.write_sources(d / "grafana" / "provisioning" / "datasources", sources.files)
    write_image(d / "image", src, local.package_dir(), dist)
    (d / OVERRIDE).write_text(override(multica, carried, grafana_nets))
    os.chmod(d / OVERRIDE, 0o644)
    if new or not env.is_file():
        if env.is_file():
            set_env(env, new)
        else:
            local.write_private(env, render_env((src / ".env.example").read_text(), new))
    os.chmod(env, 0o600)
    values = {**have, **new}
    if chosen is not None:
        chosen()                            # the choice is done once the .env holds the token

    if multica:
        io.out(f"Multica runs on this server (compose project {multica.project}). The watch joins its network "
               f"{multica.network} and reads it at {values.get('MULTICA_SERVER_URL')}.")
    else:
        io.out("No Multica runs on this server, so the stack joins no network. The watch reads Multica at "
               f"{values.get('MULTICA_SERVER_URL') or 'Multica Cloud'}.")
    for key, label in (("GRAFANA_PORT", "Grafana"), ("HATCHET_PORT", "Hatchet's dashboard"),
                       ("HATCHET_GRPC_PORT", "Hatchet's port for workers"), ("POSTGRES_PORT", "Postgres"),
                       ("MANDATELY_PORT", "Mandately's page")):
        if key in new and int(new[key]) != PORTS[key]:
            io.out(f"Port {PORTS[key]} is taken, so {label} listens on {new[key]}.")
    if keyed:
        io.out(f"Your Claude key is in {_home(local.env_file())}, for mand runner start --model-key ANTHROPIC_API_KEY.")
    for line in switched:
        io.out(line)
    if new.get(SOURCE) == GH or (values.get(SOURCE) == GH and "GITHUB_TOKEN" in new):
        io.out("Mandately's reads and posts use your gh sign-in. To give it a token of its own, use Integrations' "
               "GitHub card.")
    ours = local.read_env_file(local.env_file()).get("MANDATELY_LEDGER_URL") in (None, "", ledger_url(values))
    io.out(f"Starting the stack in {_home(d)}. The first start builds Mandately's image and takes a few minutes.")
    state = local.state_dir(root) if root and ours else None
    if state and local.ledger_file(state).is_file():
        # Postgres first, so the file is copied in before the stack's watch writes a row
        with stack_env(env):
            started = io.stream(compose(d, "up", "-d", "--wait", "postgres"))
        if started != 0:
            raise CliError(f"docker compose could not start Postgres. Its messages are above. To read its log, run "
                           f"docker compose logs postgres in {_home(d)}.")
        copy_in(state, ledger_url(values), io.out)
        point_ledger(values, io.out)                # at once: no mand here writes the file after its copy
    with stack_env(env):
        started = io.stream(compose(d, "up", "-d", "--build", "--wait", *SERVICES))
    if started != 0:
        raise CliError(f"docker compose could not start the stack. Its messages are above. To read a service's log, "
                       f"run docker compose logs <service> in {_home(d)}.")
    (d / BUILT_FROM).write_text(source_of(dist) + "\n")     # what runs now: for --follow
    if restart:                                     # Grafana reads provisioned datasources at its start
        with stack_env(env):
            io.stream(compose(d, "restart", "grafana"))
    if not (state and local.ledger_file(state).is_file()):
        point_ledger(values, io.out)                # once Postgres answers, never before
    worker_settings(d, values, io)                  # once Hatchet answers: compose waited for its healthcheck
    from mandately.cli import schedule as schedule_cli
    from mandately.cli import wake as wake_cli
    if getattr(args, "no_prompt", False):
        # the schedule's follow-main job runs it, inside the schedule's Hatchet worker: leave_watch would start that
        # worker again, and its job with it, mid-run (STK-3350)
        io.out("Mandately's stack runs. This machine's schedule and wake hook stay as they were: --no-prompt leaves "
               "them.")
        return 0
    schedule_cli.leave_watch(io.out)
    g, h, m = values["GRAFANA_PORT"], values["HATCHET_PORT"], values.get("MANDATELY_PORT") or PORTS["MANDATELY_PORT"]
    io.out("")
    io.out("Mandately's stack runs: Postgres, Hatchet, the watch, Mandately's page, the dashboards and Grafana.")
    io.out(f"Mandately's page listens on 127.0.0.1:{m}, Grafana on 127.0.0.1:{g}, Hatchet's dashboard on "
           f"127.0.0.1:{h}. To open them from your own machine:")
    io.out(f"  ssh -L {m}:127.0.0.1:{m} -L {g}:127.0.0.1:{g} -L {h}:127.0.0.1:{h} you@{socket.gethostname()}")
    io.out(f"Then visit http://localhost:{m} and sign in with your Multica token. What you may do there comes "
           "from people.yml. Until your rules are merged on main, the watch, the dashboards and that page wait for them, "
           "and start by themselves.")
    io.out(f"Grafana is at http://localhost:{g}: sign in as {values.get('GRAFANA_ADMIN_USER') or 'admin'}, with "
           f"GRAFANA_ADMIN_PASSWORD from {_home(env)}. Hatchet's sign-in is HATCHET_ADMIN_EMAIL and "
           "HATCHET_ADMIN_PASSWORD there.")
    io.out("")
    install_here(root, io.out, wake_cli, schedule_cli)
    if root:
        args.ending = Ending(root, local.state_dir(root), io.out)
    return 0


def install_here(root: Path | None, out: Callable[[str], None], wake_cli, schedule_cli) -> None:
    """This machine's half of the setup, done by `mand up` (STK-3080): the wake hook in this user's Claude Code settings,
    and the schedule's jobs. A step that cannot be done says why in one line and the rest goes on."""
    path = wake_cli.settings_path(os.environ)
    out(f"Next, outside the stack: the wake hook in {path}"                         # said first (STK-3225)
        + (", and the schedule's jobs on this machine." if root is not None else "."))
    try:
        if wake_cli.install(path):
            out(f"Added the wake hook to {path}. A run that a person's word wakes is now told to end at once.")
        else:
            out(f"The wake hook is in {path} already.")
    except CliError as e:
        out(f"The wake hook is not installed: {e}. Fix that file, then run mand wake install.")
    if root is not None:
        schedule_cli.install_here(root, out)


def point_ledger(values: dict[str, str], out: Callable[[str], None]) -> bool:
    """MANDATELY_LEDGER_URL in Mandately's tokens file, for the stack's ledger, when the file names none; a URL there
    is in use, so it is never rewritten. True when the file names the stack's ledger. Written once Postgres is up, so a
    stack that failed to start leaves every mand here on the ledger it had."""
    f = local.env_file()
    url = ledger_url(values)
    have = local.read_env_file(f).get("MANDATELY_LEDGER_URL")
    if have == url:
        return True
    if have:
        out(f"The tokens file {_home(f)} names another ledger in MANDATELY_LEDGER_URL, so mand up leaves it, and every "
            "mand here reads that one. To read the stack's ledger here instead, take that line out, then run mand up "
            "again.")
        return False
    f.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    out(f"Next, outside the stack: MANDATELY_LEDGER_URL in the tokens file {_home(f)}.")    # said first (STK-3225)
    set_env(f, {"MANDATELY_LEDGER_URL": url})
    out(f"Every mand on this server now reads the stack's ledger, at 127.0.0.1:{values['POSTGRES_PORT']}: "
        f"MANDATELY_LEDGER_URL in {_home(f)}.")
    return True


# Hatchet seeds this tenant on its first start (its config's seed.defaultTenantId) and makes a token for it when
# `token create` names no other; its token lasts 90 days unless told otherwise, so the worker's is asked for 10 years.
HATCHET_TENANT = "707d0855-80ab-4e1f-a156-f1c4546cbf52"
WORKER_TOKEN = "mandately-worker"
WORKER_TOKEN_LIFE = "87600h"


def worker_settings(d: Path, values: dict[str, str], io: Io) -> bool:
    """The client settings of the schedule's Hatchet worker on this server, in Mandately's tokens file, which the
    worker loads (`local.load_env_file`): a token from the stack's Hatchet, its port on 127.0.0.1 (the token names
    hatchet:7077, which only the stack's network reaches) and TLS off, as the stack's Hatchet serves it. A token there
    already is kept, with the address and TLS beside it. True when the file holds a token."""
    f = local.env_file()
    if local.read_env_file(f).get("HATCHET_CLIENT_TOKEN"):
        return True
    with stack_env(d / ".env"):
        r = io.run(compose(d, "exec", "-T", "hatchet", "/hatchet-admin", "token", "create", "--config", "/config",
                           "--tenant-id", HATCHET_TENANT, "--name", WORKER_TOKEN, "--expiresIn", WORKER_TOKEN_LIFE))
    lines = [ln.strip() for ln in (r.stdout or "").splitlines() if ln.strip()]
    token = lines[-1] if r.returncode == 0 and lines else ""
    if token.count(".") != 2 or " " in token:     # a JWT: anything else is a message, never written as a token
        why = (r.stderr or "").strip().splitlines()
        io.out(f"Hatchet made no token for a worker on this server ({why[0] if why else 'no reason given'}), so mand "
               "schedule install --with hatchet cannot reach it yet. Run mand up again.")
        return False
    port = values.get("HATCHET_GRPC_PORT") or PORTS["HATCHET_GRPC_PORT"]
    f.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    set_env(f, {"HATCHET_CLIENT_TOKEN": token, "HATCHET_CLIENT_HOST_PORT": f"127.0.0.1:{port}",
                "HATCHET_CLIENT_TLS_STRATEGY": "none"})
    io.out(f"A Hatchet worker on this server reaches the stack's Hatchet at 127.0.0.1:{port}, with the token in "
           f"{_home(f)}. To run your jobs on it, run mand schedule install --with hatchet.")
    return True


def copy_in(state: Path, url: str, out: Callable[[str], None]) -> None:
    """The SQLite ledger in `state` copied into the stack's at `url`, once (`local.open_ledger`). A stack's ledger
    that holds rows already takes no copy: the file stays as it was, and nothing opens it again."""
    path = local.ledger_file(state)
    before = os.environ.get("MANDATELY_LEDGER_URL")
    os.environ["MANDATELY_LEDGER_URL"] = url
    try:
        led = local.open_ledger(state, copy=out)
        try:
            copied = bool(led.marks(local.COPIED))
        finally:
            led.close()
    finally:
        if before is None:
            os.environ.pop("MANDATELY_LEDGER_URL", None)
        else:
            os.environ["MANDATELY_LEDGER_URL"] = before
    if not copied:
        out(f"The ledger in {_home(path)} was not copied: the stack's ledger holds records already. The file stays as "
            "it was, and nothing writes to it any more.")


# --- for mand init and mand ready ------------------------------------------------------------------------------
def after_init(root: Path, out: Callable[[str], None]) -> None:
    """When `mand up` set a stack up on this machine: the repository mand init just set up becomes its rules
    repository if it names none, and the person hears that the watch starts on the run of mand up after the merge."""
    env = stack_dir() / ".env"
    if not env.is_file():
        return
    if not local.read_env_file(env).get("MANDATELY_RULES_REPO") and https_url(root):
        set_env(env, {"MANDATELY_RULES_REPO": https_url(root)})
    out("Mandately's stack runs on this server. Once the pull request merges, its watch and dashboards start by "
        "themselves.")


WATCH_PASSED = timedelta(minutes=15)    # at least, whatever schedule.yml's watch cadence: a pass may take minutes


def watch_passed(led) -> datetime | None:
    """When the watch last finished a pass on the ledger `led`: its cursors move only at the end of a pass that read
    every source (core.watch), as `mand health` reads them."""
    passes = [c for c in (led.cursor("watch:board"), led.cursor("watch:git")) if c is not None]
    return max(passes) if passes else None


def last_pass(url: str) -> datetime | None:
    """`watch_passed` on the ledger at `url`."""
    from mandately.adapters import postgres
    led = postgres.PostgresLedger(url)
    try:
        return watch_passed(led)
    finally:
        led.close()


def stale(led, state: Path, every: float | None = None, now: datetime | None = None) -> str | None:
    """Why the watch that keeps `led` has stopped passing, for the stack's healthcheck (`mand ledger --watched`), or
    None: its last pass, or its start while it has not passed since, is older than three of its intervals, and at least
    WATCH_PASSED. The interval is the one the watch wrote in WATCH_EVERY, read from schedule.yml; before it has, the
    default pack's. A watch that waits for the rules to merge is not asked (deploy/compose.yml)."""
    now = now or datetime.now(timezone.utc)
    if every is None:
        every = watch_every(state)
    last = watch_passed(led)
    started = state / WATCH_STARTED
    if started.is_file():
        at = datetime.fromtimestamp(started.stat().st_mtime, timezone.utc)
        last = at if last is None or at > last else last
    after = max(timedelta(seconds=3 * every), WATCH_PASSED)
    if last is None or now - last <= after:
        return None
    return (f"The watch last passed at {core_lines._at(last)}, more than {int(after.total_seconds() // 60)} minutes "
            "ago. Read its messages with docker compose logs mandately.")


def watch_every(state: Path) -> int:
    """The seconds between the starts of the watch's passes, as the watch keeping `state` wrote them (WATCH_EVERY);
    the default pack's watch cadence when it has written none."""
    try:
        return int((state / WATCH_EVERY).read_text().strip())
    except (OSError, ValueError):
        from mandately.core import schedule
        return schedule.every("watch")[0]


def status(run=None, passed: Callable[[str], datetime | None] | None = None,
           now: datetime | None = None) -> tuple[str, str, str] | None:
    """(state, detail, fix) of the stack `mand up` set up on this machine, for `mand ready`; None when there is none.
    Healthy containers are not a working watch (STK-3019: 5 healthy while every pass failed), so it is ok only when the
    watch passed on the stack's ledger in the last WATCH_PASSED."""
    d = stack_dir()
    if not (d / ".env").is_file() or not (d / OVERRIDE).is_file():
        return None
    run = run or _run
    again = f"Run mand up, then docker compose ps in {_home(d)} to see each service."
    try:
        r = run(compose(d, "ps", "--all", "--format", "json"))
    except (OSError, subprocess.SubprocessError) as e:
        return "unread", f"Docker did not answer ({e})", again
    if r.returncode != 0:
        why = (r.stderr or r.stdout).strip().splitlines()
        return "unread", f"Docker did not answer ({why[0] if why else 'no reason given'})", again
    text = (r.stdout or "").strip()
    try:
        rows = json.loads(text) if text.startswith("[") else [json.loads(x) for x in text.splitlines() if x.strip()]
    except ValueError:
        return "unread", "docker compose ps said something it could not read", again
    up = {x.get("Service") for x in rows if x.get("State") == "running" and x.get("Health") in ("", None, "healthy")}
    down = [s for s in SERVICES if s not in up]
    if down:
        names = ", ".join(down[:-1]) + " and " + down[-1] if len(down) > 1 else down[0]
        return "missing", f"{names} {'is' if len(down) == 1 else 'are'} not running and healthy in {_home(d)}", (
            "Run mand up.")
    values = local.read_env_file(d / ".env")
    have = local.read_env_file(local.env_file()).get("MANDATELY_LEDGER_URL")
    if values.get("POSTGRES_PORT") and values.get("MANDATELY_DB_PASSWORD") and have == ledger_url(values):
        logs = f"Read the watch's messages with docker compose logs mandately in {_home(d)}."
        try:
            last = (passed or last_pass)(ledger_url(values))
        except Exception as e:  # noqa: BLE001 - an unreachable or older ledger: the watch is not known from it
            return "unread", f"the watch's last pass could not be read from its ledger ({e})", logs
        now = now or datetime.now(timezone.utc)
        if last is None:
            return "missing", f"{len(SERVICES)} services healthy in {_home(d)}, and the watch has not passed yet", (
                "Its first pass ends a few minutes after it starts. " + logs)
        if now - last > WATCH_PASSED:
            return "missing", (f"{len(SERVICES)} services healthy in {_home(d)}, and the watch last passed "
                               f"{last.astimezone():%d %B %H:%M}"), logs
        return "ok", (f"{len(SERVICES)} services healthy in {_home(d)}, the watch passed at {last.astimezone():%H:%M}, "
                      "and every mand here reads its ledger"), ""
    f = _home(local.env_file())
    if have:
        return "missing", f"every service is healthy, and MANDATELY_LEDGER_URL in {f} names another ledger", (
            f"Take MANDATELY_LEDGER_URL out of {f}, then run mand up again: it names the stack's ledger there.")
    return "missing", "every service is healthy, and mand here reads a ledger of its own, not the stack's", (
        "Run mand up again: it points every mand here at the stack's ledger.")


COMMANDS = {"up": cmd_up}
