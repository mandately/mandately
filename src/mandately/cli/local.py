# SPDX-License-Identifier: BUSL-1.1
"""Where things live on the team's machine: the repository, its main branch, the merged rules, the ledger.

The rules Mandately runs are the ones merged on the main branch, read from git, not the files in a working copy: a
pull request that changes them takes effect when it merges, and an unmerged change never runs. The ledger and the
baseline live outside the repository (`git clean` cannot touch them), in one folder per repository.
"""
from __future__ import annotations

import copy
import dataclasses
import functools
import hashlib
import importlib
import inspect
import json
import os
import re
import shutil
import subprocess
import time
from pathlib import Path
from typing import Callable

import yaml

from mandately.adapters import needs
from mandately.adapters.base import offers
from mandately.adapters.http import NotConnected
from mandately.core import policy as core_policy
from mandately.core import schema
from mandately.core.yamlio import yaml_load

DIR = ".mandately"
CONNECTIONS = "connections.yml"
RULE_FILES = (*core_policy.FILES, CONNECTIONS)
OPTIONAL_FILES = ("prices.yml", "zones.yml", "schedule.yml",   # read when the team has them: run prices, the
                  "selection.yml", "keys.yml",                  # runner's zones, its own schedule, its control
                  "ship.yml", "playbooks.yml", "shift.yml",     # plane's selection rows (core.selection), its keys
                  "routing.yml", "standards.yml",               # (evidence.rotation), its deploy planes, its
                  "heals.yml")                                  # playbooks (core.playbooks), its shift (core.shift),
                                                                # its routing: lanes and seats (core.routing), its
                                                                # standards mapping, which Record draws (STK-4073),
                                                                # and its heals (core.heals, STK-4540)
# What a connection takes from code, never from a rules file: a connection without its own SETTINGS refuses these.
RESERVED = ("token", "env", "transport", "home", "headers")


class CliError(Exception):
    """Something the person running `mand` can fix; the message says what happened and what to do."""

    def __init__(self, message: str, code: int = 1) -> None:
        super().__init__(message)
        self.code = code


class Unconnected(CliError):
    """A connection this machine cannot make now (the adapter's NotConnected: its token is not here, or it
    does not take its section), as distinct from a mistake the core finds in the file."""


# --- Mandately's tokens on this machine --------------------------------------------------------------------------
ENV_FILE = Path("~/.config/mandately/env")      # where the install guide keeps them, readable by this user only
# What a job reads from the environment to reach the board and git, and the Hatchet worker to reach Hatchet (its
# client settings, which `mand up` writes for the stack's Hatchet). A schedule started in tmux drops the ones of the
# shell or the tmux server it starts from, so its jobs read the file, or the sign-ins, as systemd's jobs do.
HATCHET_KEYS = ("HATCHET_CLIENT_TOKEN", "HATCHET_CLIENT_HOST_PORT", "HATCHET_CLIENT_TLS_STRATEGY")
TOKEN_KEYS = ("MULTICA_TOKEN", "MULTICA_SERVER_URL", "MULTICA_WORKSPACE_ID", "GITHUB_TOKEN", "GH_TOKEN",
              "GITHUB_API_URL", "MANDATELY_GITHUB_APP_ID", "MANDATELY_GITHUB_APP_KEY",
              "MANDATELY_GITHUB_APP_INSTALLATION", *HATCHET_KEYS)
FROM_FILE: set[str] = set()                     # the keys this process took from the file


def env_file() -> Path:
    """The file of Mandately's tokens: $MANDATELY_ENV_FILE, else ~/.config/mandately/env."""
    return Path(os.environ.get("MANDATELY_ENV_FILE") or ENV_FILE).expanduser()


def read_env_file(path: Path) -> dict[str, str]:
    """KEY=value lines, as systemd's EnvironmentFile reads them: blank lines and # comments skipped, one pair of quotes
    around a value taken off. {} when there is no file or it cannot be read."""
    try:
        lines = path.read_text().splitlines()
    except (OSError, UnicodeDecodeError):
        return {}
    out = {}
    for line in lines:
        line = line.strip()
        if not line or line.startswith(("#", ";")) or "=" not in line:
            continue
        k, v = (x.strip() for x in line.split("=", 1))
        if len(v) >= 2 and v[0] == v[-1] and v[0] in "'\"":
            v = v[1:-1]
        if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", k):
            out[k] = v
    return out


def load_env_file(environ=None) -> set[str]:
    """Each key of `env_file()` the environment lacks, set from the file: every `mand`, run by hand, by a job or by an
    agent's tools, reads the tokens the schedule reads (STK-2804). A key set in the shell wins. The keys taken."""
    environ = os.environ if environ is None else environ
    taken = set()
    for k, v in read_env_file(env_file()).items():
        if k not in environ:
            environ[k] = v
            taken.add(k)
    FROM_FILE.update(taken)
    return taken


# --- git -------------------------------------------------------------------------------------------------------
FETCH_TIMEOUT = 120         # seconds a git command that reaches origin may take before Mandately gives up on it


def git_env(root: Path | None = None) -> dict[str, str]:
    """The environment of every git command Mandately runs. Git never stops to ask for a user name or password on the
    terminal: `mand schedule` waited on one for good, watch and all, when a fetch had no access (STK-2798). Nor does
    ssh, for a passphrase or a new host key: it runs in batch mode, with the ssh command the checkout names
    (`core.sshCommand`, such as a deploy key's) kept. The fetch fails at once instead, and Mandately says so. Run it with
    stdin closed too (`quiet`)."""
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
    if not env.get("GIT_SSH"):
        ssh = env.get("GIT_SSH_COMMAND") or _ssh_command(str(root) if root else None) or "ssh"
        env["GIT_SSH_COMMAND"] = ssh if "batchmode" in ssh.lower() else f"{ssh} -o BatchMode=yes"
    return env


@functools.lru_cache(maxsize=16)
def _ssh_command(root: str | None) -> str:
    """The ssh command git config names for `root` (or this folder), else ""."""
    r = subprocess.run(["git", *(["-C", root] if root else []), "config", "--get", "core.sshCommand"],
                       capture_output=True, text=True, stdin=subprocess.DEVNULL)
    return r.stdout.strip() if r.returncode == 0 else ""


def quiet(argv: list[str], root: Path | None = None, timeout: float | None = FETCH_TIMEOUT,
          text: bool = True) -> subprocess.CompletedProcess:
    """A git command that may reach origin: no prompt (`git_env`), stdin closed, and a time limit. A command that
    could not start or ran out of time comes back as exit 128 with the reason, as git's own failures do."""
    try:
        return subprocess.run(argv, capture_output=True, text=text, env=git_env(root), stdin=subprocess.DEVNULL,
                              timeout=timeout)
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(argv, 128, "", f"no answer from origin in {int(timeout or 0)} seconds")
    except OSError as e:
        return subprocess.CompletedProcess(argv, 128, "", str(e))


def git(root: Path, *args: str, check: bool = True) -> str:
    r = quiet(["git", "-C", str(root), *args], root)
    if check and r.returncode != 0:
        raise CliError(f"git {' '.join(args[:2])} failed: {(r.stderr or r.stdout).strip()}")
    return r.stdout.strip() if r.returncode == 0 else ""


def tree(root: Path, ref: str, folder: str, recursive: bool = False) -> list[str]:
    """The paths of the files in `folder` at `ref`, as git stores them: listed NUL-separated, because git's plain
    listing quotes a name with an accent, a tab or a quote in it (core.quotePath), and that quoted string names no
    file. [] when the folder or the ref is not there."""
    r = subprocess.run(["git", "-C", str(root), "ls-tree", "-z", "--name-only", *(["-r"] if recursive else []), ref,
                        f"{folder}/"], capture_output=True)
    return [os.fsdecode(p) for p in r.stdout.split(b"\0") if p] if r.returncode == 0 else []


def show(root: Path, ref: str, path: str) -> bytes:
    """The bytes of the file at `path` (a path from `tree`) as it is at `ref`."""
    r = subprocess.run(["git", "-C", str(root), "show", f"{ref}:{path}"], capture_output=True)
    if r.returncode != 0:
        said = os.fsdecode(r.stderr or r.stdout).strip().rstrip(".")
        raise CliError(f"Could not read {path} from {ref}. Git said: {said}. "
                       "Run git fetch origin, then run this again.")
    return r.stdout


def repo_root(start: Path) -> Path | None:
    if not shutil.which("git"):
        return None
    out = git(start, "rev-parse", "--show-toplevel", check=False)
    return Path(out) if out else None


def has_origin(root: Path) -> bool:
    return bool(git(root, "remote", "get-url", "origin", check=False))


def main_branch(root: Path) -> str:
    """The name of the main branch on origin (main, master or whatever origin's HEAD names)."""
    ref = git(root, "symbolic-ref", "--short", "refs/remotes/origin/HEAD", check=False)
    if ref.startswith("origin/"):
        return ref.split("/", 1)[1]
    for name in ("main", "master"):
        if git(root, "rev-parse", "--verify", "--quiet", f"refs/remotes/origin/{name}", check=False):
            return name
    out = git(root, "ls-remote", "--symref", "origin", "HEAD", check=False)
    m = re.search(r"ref: refs/heads/(\S+)\s+HEAD", out)
    return m.group(1) if m else "main"


def github_repo(root: Path) -> str | None:
    """`owner/name` when origin is on GitHub."""
    url = git(root, "remote", "get-url", "origin", check=False)
    m = re.search(r"github\.com[:/]([^/]+)/([^/]+?)(?:\.git)?/?$", url)
    return f"{m.group(1)}/{m.group(2)}" if m else None


def repository_urls(git: dict) -> dict[str, str]:
    """{owner/name: its clone URL} for each repository of the git connection `git` (connections.yml): on github.com,
    or on the host of its `api` (GitHub Enterprise)."""
    import urllib.parse
    api = str(git.get("api") or "https://api.github.com")
    parts = urllib.parse.urlsplit(api)
    host = "github.com" if parts.hostname == "api.github.com" else parts.netloc
    return {str(r): f"{parts.scheme or 'https'}://{host}/{r}.git" for r in git.get("repos") or []}


# --- the rules ---------------------------------------------------------------------------------------------------
RULES_FOLDERS = ("roles", "agents")
KEEP_REPLACED = 3600    # seconds a copy of the rules stays once a newer one replaced it, for a command still reading it


def merged_rules(root: Path, into: Path, fetch: bool = True,
                 warn: Callable[[str | None], None] | None = None) -> Path:
    """The rules as merged on origin's main branch, in a folder of their own, which is returned: a command reads that
    one copy to its end. `into` is a link to the newest copy. A copy is written beside the old one, under a name taken
    from the merged files, then swapped in by one rename of the link, so a command that starts while another writes
    the rules reads the old copy or the new, never half of one (STK-3042 B39: jobs that start on the same minute). An
    unchanged merge reuses its copy, and a copy no link names goes an hour after it was replaced, so a week of passes
    leaves one or two. Raises CliError when they are not merged. `warn` hears a failed fetch (the rules are then the
    ones last fetched), and None once a fetch works again."""
    if not has_origin(root):
        raise CliError("This repository has no origin, so there is no merged version of your rules. "
                       "Push it to GitHub, or run with --unmerged to try the files in .mandately/.")
    branch = main_branch(root)
    if fetch:
        r = quiet(["git", "-C", str(root), "fetch", "--quiet", "origin", branch], root)
        if warn:
            warn(None if r.returncode == 0 else
                 f"Could not fetch {branch} from origin ({(r.stderr or r.stdout).strip() or 'no reason given'}), "
                 "so these are your rules as last fetched. A rule merged since then is not used yet.")
    ref = f"origin/{branch}"
    if not git(root, "rev-parse", "--verify", "--quiet", f"{ref}:{DIR}/people.yml", check=False):
        raise CliError(f"Your rules are not on {branch} yet. Merge the pull request from mand init, "
                       "then run this again.")
    names = (*RULE_FILES, *OPTIONAL_FILES, "README.md")
    # the copy's name: the merged folder's git tree and what this Mandately copies, so an upgrade that copies one
    # more file never reuses a copy without it
    merged = git(root, "rev-parse", f"{ref}:{DIR}")
    into.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    key = hashlib.sha256("\0".join((merged, *names, *RULES_FOLDERS)).encode()).hexdigest()[:16]
    copy = into.parent / f".{into.name}-{key}"
    try:
        os.utime(copy)                  # in use again: the sweep keeps it
    except FileNotFoundError:
        _write_rules_copy(root, ref, names, copy)
    _point_at(into, copy)
    if not copy.is_dir():               # an hour-old copy chosen again as another command swept it
        _write_rules_copy(root, ref, names, copy)
    _sweep_rules_copies(into)
    brought = into.parent / f".{into.name}.brought"      # the merged tree whose files are in the repository already
    try:
        done = brought.read_text().strip() == merged
    except OSError:
        done = False
    if not done and _bring_rules_folder(root, ref):
        fd = os.open(brought, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)    # a record, not a rules file
        with os.fdopen(fd, "w") as f:
            f.write(merged)
    return copy


def _write_rules_copy(root: Path, ref: str, names: tuple[str, ...], copy: Path) -> None:
    """The merged rules written into a folder of their own beside `copy`, then renamed to it: a reader finds `copy`
    whole or not at all. When another command renamed the same copy into place first, its files are these."""
    part = copy.with_name(f"{copy.name}.part-{os.getpid()}-{os.urandom(4).hex()}")
    part.mkdir(mode=0o700)
    try:
        for name in names:
            r = subprocess.run(["git", "-C", str(root), "show", f"{ref}:{DIR}/{name}"], capture_output=True,
                               text=True)
            if r.returncode == 0:
                write_private(part / name, r.stdout)
        # the team's register (core.roles), which a playbook's `who` names, and its agent files (core.agents), which
        # say who may review on `merge: review` (policy `reviewers`) and which the stack's page shows (STK-3077)
        for folder in RULES_FOLDERS:
            for p in tree(root, ref, f"{DIR}/{folder}"):
                if p.endswith(".md"):
                    (part / folder).mkdir(exist_ok=True, mode=0o700)
                    write_private(part / folder / p.rsplit("/", 1)[-1], show(root, ref, p).decode())
        try:
            os.rename(part, copy)
        except OSError:
            if not copy.is_dir():
                raise
    finally:
        shutil.rmtree(part, ignore_errors=True)


def _bring_rules_folder(root: Path, ref: str) -> bool:
    """Read every file of the rules folder at `ref`, the ones no copy holds too (a team's scripts under .mandately/),
    so their contents are in the repository: in a blobless clone (the stack's) a file's contents come from the remote on
    their first read, which only this command's own access can do. A deploy input's `run:` command reads its script at
    the commit with no token (STK-3042 B20), so it finds the contents here or not at all. merged_rules does it once for
    each merged tree, an upgrade's first pass included, and records the tree only when this returns True: every file
    read. A read that failed is tried again by the next command."""
    paths = tree(root, ref, DIR, recursive=True)
    if not paths:
        return True
    r = subprocess.run(["git", "-C", str(root), "cat-file", "--batch"], input="".join(f"{ref}:{p}\n" for p in paths)
                       .encode(), capture_output=True)
    return r.returncode == 0 and b" missing\n" not in r.stdout


def _point_at(into: Path, copy: Path) -> None:
    """`into` made a link to `copy` by one rename. A folder an older Mandately rewrote in place is set aside first,
    once, and only when it holds nothing but rules files. The copy it replaces is marked replaced now (its time), so
    the sweep keeps it for a command reading it."""
    if into.is_symlink() and os.readlink(into) == copy.name:
        return
    if into.is_dir() and not into.is_symlink():
        rules = {*RULE_FILES, *OPTIONAL_FILES, "README.md", *RULES_FOLDERS}
        if any(p.name not in rules for p in into.iterdir()):
            raise CliError(f"{into} holds files that are not your rules, so Mandately leaves it as it is. Move it, "
                           "then run this again.")
        aside = into.with_name(f".{into.name}.old-{os.getpid()}-{os.urandom(4).hex()}")
        try:
            os.rename(into, aside)
        except FileNotFoundError:
            pass                        # another command set it aside first
        else:
            aside.unlink() if aside.is_symlink() else shutil.rmtree(aside, ignore_errors=True)
    old = os.readlink(into) if into.is_symlink() else None
    link = into.with_name(f".{into.name}.link-{os.getpid()}-{os.urandom(4).hex()}")
    os.symlink(copy.name, link)         # relative, so the state folder reads the same wherever it is mounted
    os.replace(link, into)
    if old and old != copy.name:
        try:
            os.utime(into.parent / old)
        except OSError:
            pass                        # swept, or never there


def _sweep_rules_copies(into: Path) -> None:
    """Remove the copies of the rules beside `into` that its link does not name and that no command started on or
    replaced in the last KEEP_REPLACED seconds, with what a stopped command left half done."""
    current = os.readlink(into) if into.is_symlink() else None
    mine = re.compile(rf"\.{re.escape(into.name)}(-[0-9a-f]{{16}}(\.part-.+)?|\.(link|old)-.+)")
    cutoff = time.time() - KEEP_REPLACED
    for p in into.parent.iterdir():
        if p.name == current or not mine.fullmatch(p.name):
            continue
        try:
            if p.lstat().st_mtime >= cutoff:
                continue
            if p.is_symlink() or not p.is_dir():
                p.unlink()
            else:                       # renamed first, so a reader finds a copy whole or not at all
                gone = p.with_name(f".{into.name}.old-{os.getpid()}-{os.urandom(4).hex()}")
                os.rename(p, gone)
                shutil.rmtree(gone, ignore_errors=True)
        except OSError:
            pass                        # another command's sweep took it first


def rules_dir(root: Path, unmerged: bool, into: Path, fetch: bool = True,
              warn: Callable[[str | None], None] | None = None) -> Path:
    if unmerged:
        d = root / DIR
        if not (d / "people.yml").is_file():
            raise CliError(f"No rules in {d}. Run mand init first.")
        return d
    return merged_rules(root, into, fetch, warn)


def load_rules(directory: Path) -> core_policy.PolicySet:
    try:
        return core_policy.load(directory)
    except core_policy.NewerRules as e:
        raise CliError(f"Your rules are newer than this Mandately: {e}.") from e
    except core_policy.PolicyError as e:
        raise CliError(f"Your rules have a mistake in {e}. Fix it by pull request, then run this again.") from e


def load_keys(directory: Path, policy: core_policy.PolicySet):
    """The team's keys.yml (evidence.rotation), checked like the other rules files, and held against the rest of the
    rules (`rotation.check`, STK-3321): each holder a service of the stack or a zone of zones.yml that lists the key,
    and, once the team names holders, a row for each variable and file the connections the rules turn on read."""
    from mandately.adapters import needs
    from mandately.evidence import rotation
    from mandately.runner import zones
    try:
        keys = rotation.load(directory, policy)
        listed = zones.load(directory) if (Path(directory) / zones.FILE).is_file() else None
        declared = needs.named(connection_sections(load_connections(directory))) \
            if (Path(directory) / CONNECTIONS).is_file() else {}
        rotation.check(keys, declared, carried_services(),
                       None if listed is None else {z.name: z.keys for z in listed})
        return keys
    except core_policy.PolicyError as e:
        raise CliError(f"Your rules have a mistake in {e}. Fix it by pull request, then run this again.") from e


# --- the stack's files: what `mand up` writes out, and the env file each service reads (STK-3321) ---------------
CONNECTIONS_ENV = "connections.env"     # the watch's env file in the stack (cli/up.py `carry`)
# compose.yml's env files, for where its file is not: the image `mand up` builds leaves the stack's files out
# (cli/up.py `write_image`), and the watch there still checks keys.yml's holders. tests/test_deploy.py holds it to
# compose.yml.
ENV_FILES = {"mandately": CONNECTIONS_ENV, "dashboards": "dashboards.env", "grafana": "grafana.env"}


OVERRIDE = "compose.override.yml"       # docker compose reads it beside compose.yml by itself
WATCH_STARTED = "watch-started"         # in the state folder: when the watch that keeps passing started, for `stale`
WATCH_EVERY = "watch-every"             # beside it: the seconds between its passes' starts, from schedule.yml's
                                        # `watch` job (cli `_Pace`, STK-3309), for cli/up.py `stale`


def stack_dir(override: str | None = None) -> Path:
    """The stack's folder: --dir, else $MANDATELY_HOME/stack, else the XDG data folder's mandately/stack."""
    if override:
        return Path(override).expanduser().resolve()
    base = os.environ.get("MANDATELY_HOME") or os.path.join(
        os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"), "mandately")
    return Path(base) / "stack"


def here() -> Path | None:
    """The stack `mand up` set up on this machine, or None."""
    d = stack_dir()
    return d if (d / ".env").is_file() and (d / OVERRIDE).is_file() else None


def package_dir() -> Path:
    import mandately
    return Path(mandately.__file__).resolve().parent


def source(pkg: Path | None = None) -> Path:
    """The stack's files: `mandately/stack` in an installed package, deploy/ beside src/ in a checkout."""
    pkg = pkg or package_dir()
    for d in (pkg / "stack", pkg.parent.parent / "deploy"):
        if (d / "compose.yml").is_file():
            return d
    raise CliError("This Mandately has no stack files. Install it with pipx install mandately, then run mand up again.")


def carried_services(compose: dict | None = None) -> dict[str, str]:
    """{each service deploy/compose.yml gives an env file: that file's name}: the services keys.yml's `stack:<service>`
    may name, and where the carrier writes what each holds. A file is the first service's that names it: the page reads
    the watch's (cli/up.py `PAGE`), and holds what it holds. ENV_FILES where this Mandately has no stack files."""
    if compose is None:
        try:
            compose = yaml_load((source() / "compose.yml").read_text()) or {}
        except (CliError, OSError):
            return dict(ENV_FILES)
    out = {}
    for name, svc in (compose.get("services") or {}).items():
        for f in (svc or {}).get("env_file") or []:
            path = f.get("path") if isinstance(f, dict) else f
            if path:
                if str(path) not in out.values():
                    out[str(name)] = str(path)
                break
    return out


# --- connections -------------------------------------------------------------------------------------------------
CORE = {"board": ("control", "adopt")}     # a section's keys the core reads, never its connection: the control
#                                            issue, and whether writes wait for the owner's `adopt` (core.adoption)
def load_connections(directory: Path) -> dict:
    """The board, git, alerts, cloud and spend sections of connections.yml, checked. A mistake names the file and
    key. Checked again only when its text changed: the page's menu counts read it once for each screen that counts,
    six times a call (STK-4288). Each caller gets its own copy."""
    p = directory / CONNECTIONS
    if not p.is_file():
        raise CliError(f"{CONNECTIONS}: missing in your rules. Run mand init, or add it by pull request.")
    return copy.deepcopy(_connections(p.read_text()))


@functools.lru_cache(maxsize=8)
def _connections(text: str) -> dict:
    try:
        doc = yaml_load(text) or {}
    except yaml.YAMLError as e:
        raise CliError(f"{CONNECTIONS}: not valid YAML ({e})") from e
    try:
        doc = schema.read(CONNECTIONS, doc)     # each key's shape: admin/schemas/connections.yml.json
    except schema.Invalid as e:
        raise CliError(str(e)) from None
    out = {s: doc[s] for s in ("board", "git", "alerts", "notify", "cloud", "spend") if doc.get(s) is not None}
    if not ({"board", "git"} & set(out)):
        raise CliError(f"{CONNECTIONS}: name a board, a git provider, or both")
    board = out.get("board")
    if board is not None and board.get("control") is not None:
        board = out["board"] = schema.over(board, control=board["control"].strip().upper())
    if board is not None and board.get("writes") is not None:     # true, false, or one key for each write (STK-2984)
        out["board"] = schema.over(board, writes=core_policy.writes(board["writes"]).value())   # all five on reads as true
    for section, entries, why in (("alerts", alerts_entries, "Name each source once: its incidents are known by its "
                                                             "kind"),
                                  ("spend", spend_entries, "Put its budgets in one entry, so each bill counts once")):
        kinds = [cfg["kind"] for _, cfg in entries(out[section])] if section in out else []
        twice = sorted({k for k in kinds if kinds.count(k) > 1})
        if twice:
            raise CliError(f"{CONNECTIONS}: `{section}` names {twice[0]} twice. {why}")
    if "alerts" in out and "board" not in out:
        raise CliError(f"{CONNECTIONS}: `alerts` files each incident on your board, so it needs a `board` too")
    return out


def connection_sections(conns: dict) -> list[tuple[str, dict]]:
    """Each connection checked connections.yml turns on, as (its kind, its section): the board, git, the team chat, the
    cloud, and each alerts and spend source; what `mand up` carries into the stack for (adapters/needs.py)."""
    out = [(conns[s]["kind"], conns[s]) for s in ("board", "git", "notify", "cloud") if s in conns]
    out += [(cfg["kind"], cfg) for _, cfg in (alerts_entries(conns["alerts"]) if "alerts" in conns else ())]
    alerts = alerts_entries(conns["alerts"]) if "alerts" in conns else []
    out += [("hetzner", {"kind": "hetzner", "server": cfg["server"]})      # its HCLOUD_TOKEN (core.incidents `server`)
            for _, cfg in alerts if cfg.get("server") is not None]
    return out + [(cfg["kind"], cfg) for _, cfg in (spend_entries(conns["spend"]) if "spend" in conns else ())]


def spend_entries(spend) -> list[tuple[str, dict]]:
    """connections.yml's `spend`, one source or a list of them, as (where, its settings): `spend`, or `spend[i]`."""
    many = isinstance(spend, list)
    out = []
    for i, cfg in enumerate(spend if many else [spend]):
        where = f"spend[{i}]" if many else "spend"
        if not isinstance(cfg, dict) or not isinstance(cfg.get("kind"), str) or not cfg["kind"]:
            raise CliError(f"{CONNECTIONS}: `{where}.kind` names the spend source, for example openrouter")
        out.append((where, cfg))
    if many and not out:
        raise CliError(f"{CONNECTIONS}: `spend` lists no source. Name one, for example openrouter, or leave it out")
    return out


def build_adapter(section: str, cfg: dict, extra: dict | None = None):
    """The adapter for one connections.yml section: `mandately.adapters.<kind>` names its class in `ADAPTER`, and
    the class takes the section's other keys as keyword arguments."""
    kind = cfg["kind"]
    try:
        mod = importlib.import_module(f"mandately.adapters.{kind}")
    except ModuleNotFoundError as e:
        if e.name and e.name.startswith("mandately.adapters"):
            raise CliError(f"{CONNECTIONS}: `{section}.kind` is {kind}, which this version of Mandately "
                           "does not connect to.") from e
        raise
    cls = getattr(mod, str(getattr(mod, "ADAPTER", "")), None)
    if cls is None:
        raise CliError(f"The {kind} connection names no adapter class. Update Mandately.")
    given = [k for k in dict.keys(cfg) if k != "kind" and k not in CORE.get(section, ())]
    settings = getattr(mod, "SETTINGS", None)       # what a rules file may set; a token and its host never are
    unknown = sorted(k for k in given if (k not in settings if settings is not None else k in RESERVED))
    if unknown:
        raise CliError(f"{CONNECTIONS}: `{section}.{unknown[0]}` is not a setting of the {kind} connection"
                       + (f" (it takes {', '.join(settings)})" if settings else "")
                       + ". A token is never written here: Mandately reads it on the machine.")
    args = {k: schema.plain(cfg[k]) for k in given}     # each read in place, so its read is noted (cli/admin.py reads)
    accepts = inspect.signature(cls).parameters
    if extra:                                       # what this machine gives a connection, never the rules file
        args.update({k: v for k, v in extra.items()
                     if k in accepts or any(p.kind is p.VAR_KEYWORD for p in accepts.values())})
    # its own variables: in the stack each connection's are held as MANDATELY_<KIND>_<NAME> (connections.env, STK-3225)
    # and it reads them under their plain names, so none clashes with the stack's own or another connection's
    for name in ("env", "environ"):
        if name in accepts:
            given = args.get(name)
            scoped = needs.kind_env(kind, os.environ if given is None else given)
            if given is not None or scoped != dict(os.environ):
                args[name] = scoped
            break
    try:
        return cls(**args)
    except TypeError as e:
        raise CliError(f"{CONNECTIONS}: `{section}` has a key the {kind} connection does not take ({e}).") from e
    except NotConnected as e:               # the adapter could not be made here: its token is not on this machine,
        raise Unconnected(f"{e}.") from e   # or it does not take what the section gives it


def connect(conns: dict, git_extra: dict | None = None, watch: bool = False, build: Callable | None = None):
    """(board, forge) from checked connections; either may be None. `git_extra`: what this machine gives the git
    connection (`git_access`). With some of the board's writes on and others off (`board_writes`), the board writes
    only for `watch`, whose pass turns on each one itself; for every other verb it is off. The forge reads the issue
    of an agent's branch from the board's runs (`run_issue`). `build`: local.build_adapter unless Integrations' Test
    swaps it."""
    build = build or build_adapter
    cfg = conns.get("board")
    if isinstance((cfg or {}).get("writes"), dict):
        cfg = schema.over(cfg, writes=watch)
    board = build("board", cfg) if cfg is not None else None
    forge = build("git", conns["git"], git_extra) if "git" in conns else None
    if forge is not None and offers(board, "runs"):
        forge.run_issue = board.run_issue       # an agent's branch names its run, and the board its issue (STK-3065)
    return board, forge


def board_adopt(conns: dict) -> bool:
    """Do the board's writes wait for the owner's `adopt` (connections.yml `board.adopt`, core.adoption)?"""
    return (conns.get("board") or {}).get("adopt") is True


def board_writes(conns: dict) -> core_policy.Writes:
    """Which of the board's writes checked connections turn on (core.policy `Writes`): none without a board."""
    return core_policy.writes((conns.get("board") or {}).get("writes", False))


def connect_alerts(conns: dict, build: Callable | None = None) -> list:
    """[(an alerts source, its incident settings)] from checked connections, one for each source `alerts` names, in
    the file's order: one source or a list of them (STK-3042 M1); [] without an `alerts` section. Each source's
    incident keys (core.incidents SETTINGS) are the core's; the rest are the source's own. A source with `server` gets
    the Hetzner connection that acts on it (`servers`), with HCLOUD_TOKEN from this machine. `build`:
    local.build_adapter unless Integrations' Test swaps it."""
    return [alert_source(where, cfg, build, servers=True)
            for where, cfg in (alerts_entries(conns["alerts"]) if "alerts" in conns else ())]


def alert_source(where: str, cfg: dict, build: Callable | None = None, servers: bool = False) -> tuple:
    """(an alerts source, its incident settings) for its entry `cfg` at `where` (`connect_alerts`, `Sources`): its
    incident keys (core.incidents SETTINGS) are the core's, the rest the source's own. `servers`: with the Hetzner
    connection that acts on its `server`, made first, as `connect_alerts` gives it."""
    from mandately.core import incidents
    try:
        conf = incidents.settings(cfg["kind"], cfg)
    except ValueError as e:
        raise CliError(f"{CONNECTIONS}: {e}") from e
    if servers and conf.server is not None:
        conf = dataclasses.replace(conf, servers=server_connection(where))
    return (build or build_adapter)(where, {k: v for k, v in cfg.items() if k not in incidents.SETTINGS}), conf


class Sources:
    """The watch's sources beyond the board and git, each connected on its own: the team chat, each alerts source and
    the connection that acts on its `server`, the cloud, each spend source. One that cannot be connected on this
    machine (the adapter's NotConnected: its token is not here) is left out, named in `left` ({where: why}) and tried
    again by the next `connect`; the others are kept as they are, with what they hold from pass to pass. An alerts
    source whose `server` connection is missing still raises its incidents: only the act on the server is left out. A
    mistake in the file itself is no missing connection: it raises CliError as before, and the rules' check names it
    before it is merged.

    Before STK-3484 the watch connected them in one go: on 2026-11-14 a new `alerts[0].server` row, whose Hetzner
    token was not on the watch's machine, ended every pass for 30 minutes and then kept the watch from starting. The
    control plane ran each source as a poller of its own, so one without its token failed alone."""

    def __init__(self, conns: dict, build: Callable | None = None):
        from mandately.core import boxes, notify
        self.conns, self.build = conns, build
        self.chats, self.notice = [], notify.Settings()
        self.cloud, self.box_cfg = None, boxes.Settings()
        self._alerts: dict[str, tuple] = {}
        self._spend: dict[str, object] = {}
        self._order: dict[str, list[str]] = {"alerts": [], "spend": []}
        self.left: dict[str, str] = {}
        self._todo: set[str] | None = None      # None: everything, the first time
        self.connect()

    @property
    def alerts(self) -> list:
        return [self._alerts[w] for w in self._order["alerts"] if w in self._alerts]

    @property
    def spend(self) -> list:
        return [self._spend[w] for w in self._order["spend"] if w in self._spend]

    def connect(self) -> dict[str, str]:
        """Connect everything, the first time; after that, only what was left out. Returns what is left out now."""
        left: dict[str, str] = {}

        def part(where: str, make: Callable[[], None]) -> None:
            if self._todo is not None and where not in self._todo:
                return
            try:
                make()
            except Unconnected as e:
                left[where] = str(e)
        part("notify", self._notify)
        part("cloud", self._connect_cloud)
        for section, entries, one in (("alerts", alerts_entries, self._alert), ("spend", spend_entries, self._spender)):
            if section not in self.conns:
                continue
            found = entries(self.conns[section])
            self._order[section] = [where for where, _ in found]
            for where, cfg in found:
                part(where, lambda where=where, cfg=cfg: one(where, cfg))
                if section == "alerts" and where in self._alerts:
                    part(f"{where}.server", lambda where=where: self._server(where))
        self.left, self._todo = left, set(left)
        return left

    def _notify(self) -> None:
        self.chats, self.notice = connect_notify(self.conns, self.build)

    def _connect_cloud(self) -> None:
        self.cloud, self.box_cfg = connect_cloud(self.conns, self.build)

    def _alert(self, where: str, cfg: dict) -> None:
        self._alerts[where] = alert_source(where, cfg, self.build)
        self._todo = None if self._todo is None else self._todo | {f"{where}.server"}

    def _server(self, where: str) -> None:
        source, conf = self._alerts[where]
        if conf.server is not None and conf.servers is None:
            self._alerts[where] = (source, dataclasses.replace(conf, servers=server_connection(where)))

    def _spender(self, where: str, cfg: dict) -> None:
        self._spend[where] = spend_source(where, cfg, self.build)


def server_connection(where: str):
    """The Hetzner connection an alerts source's `server` is acted on through (adapters/hetzner.py, the one Hetzner
    client): HCLOUD_TOKEN on this machine, held as the hetzner connection's in the stack (needs.kind_env). Its own
    writes are on: the watch's pass decides whether anything is sent (core.incidents `_act`)."""
    from mandately.adapters.hetzner import HetznerMachines
    try:
        return HetznerMachines(writes=True, env=needs.kind_env("hetzner", os.environ))
    except NotConnected as e:
        raise Unconnected(f"{CONNECTIONS}: `{where}.server` is reset and started through Hetzner, and {e}.") from e


def alerts_entries(alerts) -> list[tuple[str, dict]]:
    """connections.yml's `alerts`, one source or a list of them, as (where, its settings): `alerts`, or `alerts[i]`."""
    many = isinstance(alerts, list)
    out = []
    for i, cfg in enumerate(alerts if many else [alerts]):
        where = f"alerts[{i}]" if many else "alerts"
        if not isinstance(cfg, dict) or not isinstance(cfg.get("kind"), str) or not cfg["kind"]:
            raise CliError(f"{CONNECTIONS}: `{where}.kind` names the alerts source, for example grafana")
        out.append((where, cfg))
    if many and not out:
        raise CliError(f"{CONNECTIONS}: `alerts` lists no source. Name one, for example grafana, or leave it out")
    return out


def connect_spend(conns: dict, build: Callable | None = None) -> list:
    """The spend sources (adapters.base `Spend`) from checked connections, in their file's order; [] without `spend:`.
    Each reads its token on this machine, never from the rules."""
    return [spend_source(where, cfg, build) for where, cfg in (spend_entries(conns["spend"]) if "spend" in conns
                                                                 else ())]


def spend_source(where: str, cfg: dict, build: Callable | None = None):
    """One spend source from its entry (spend_entries' `where` and settings), as connect_spend builds each. `build`:
    local.build_adapter unless Integrations' Test swaps it."""
    source = (build or build_adapter)(where, cfg)
    if not callable(getattr(source, "usage", None)):
        raise CliError(f"{CONNECTIONS}: `{where}.kind` is {cfg['kind']}, which reads no bills. Name a spend "
                       "source, for example openrouter")
    return source


def agent_files(root: Path, unmerged: bool) -> dict[str, tuple[str, str | None]]:
    """{path: (text, the commit of main that last changed it)} for each agent file: as merged on origin's main branch,
    or in the working copy with --unmerged (no commit then)."""
    from mandately.core import agents
    folder = f"{DIR}/{agents.DIR}"
    if unmerged:
        return {f"{folder}/{p.name}": (p.read_text(), None) for p in sorted((root / folder).glob("*.md"))}
    ref = f"origin/{main_branch(root)}"
    out = {}
    for path in tree(root, ref, folder):
        if path.endswith(".md"):
            last = git(root, "log", "-1", "--format=%H", ref, "--", f":(literal){path}", check=False)
            out[path] = (show(root, ref, path).decode(), last or None)
    return out


def roles(root: Path, unmerged: bool):
    """The role register as merged on origin's main branch (or in the working copy with --unmerged): the team's
    `.mandately/roles/` over the default pack's, file by file. It names the agent that acts as Ops."""
    from mandately.core import roles as core_roles
    folder = f"{DIR}/{core_roles.DIR}"
    if unmerged:
        team = core_roles.files(root / folder, core_roles.DIR)
    else:
        ref = f"origin/{main_branch(root)}"
        team = {f"{core_roles.DIR}/{p.rsplit('/', 1)[-1]}": show(root, ref, p).decode()
                for p in tree(root, ref, folder) if p.endswith(".md")}
    try:
        return core_roles.register(team, core_roles.files(core_policy.DEFAULT_PACK / core_roles.DIR,
                                                          f"packs/default/{core_roles.DIR}"))
    except core_policy.PolicyError as e:
        raise CliError(f"Your rules have a mistake in {e}. Fix it by pull request, then run this again.") from e


def connect_cloud(conns: dict, build: Callable | None = None):
    """(cloud, settings): the cloud the Minter starts test boxes in, and the core's settings from its section
    (core.boxes); (None, the defaults) when connections.yml has no `cloud:`. `build`: local.build_adapter unless
    Integrations' Test swaps it."""
    from mandately.core import boxes
    if "cloud" not in conns:
        return None, boxes.Settings()
    try:
        cfg, rest = boxes.settings(conns["cloud"])
    except ValueError as e:
        raise CliError(str(e)) from e
    return (build or build_adapter)("cloud", rest), cfg


def connect_notify(conns: dict, build: Callable | None = None):
    """(chats, settings): the team chat connections.yml's `notify` names (adapters.base `Notify`), in the list the
    watch and `mand health --push` give core.notify, and the core's settings from its section (core.notify SETTINGS:
    link, quiet, rules); ([], the defaults) without `notify:`. A mistake names the file and the key. The chat reads its
    webhook's address on this machine, never from the rules. `build`: local.build_adapter unless `mand ready` or
    Integrations' Test swaps it."""
    from mandately.core import notify
    cfg = conns.get("notify")
    if cfg is None:
        return [], notify.Settings()
    try:
        conf = notify.settings(cfg)
    except ValueError as e:
        raise CliError(f"{CONNECTIONS}: {e}") from e
    chat = (build or build_adapter)("notify", {k: v for k, v in cfg.items() if k not in notify.SETTINGS})
    if not callable(getattr(chat, "push", None)):
        raise CliError(f"{CONNECTIONS}: `notify.kind` is {cfg['kind']}, which is not a team chat. Name slack or "
                       "googlechat")
    return [chat], conf


def git_access(root: Path | None, state: Path) -> dict:
    """What this machine gives the git connection: the repository's folder, where a deploy input's `run:` command runs
    (`folder`: the folder `-C` names, which the stack's watch does not run in, STK-3042 B20), where it keeps its
    blobless clones (in the state folder) and how it reaches each repository: the form of this repository's own origin
    (SSH or HTTPS), so it uses the access `git fetch` already has. Only the folder when the origin names no GitHub
    repository, and {} with no repository."""
    if root is None:
        return {}
    url = git(root, "remote", "get-url", "origin", check=False)
    own = github_repo(root)
    if not url or not own or own not in url:
        return {"folder": root}
    return {"folder": root, "clones": state / "git", "git_remote": url.replace(own, "{repo}", 1)}


# --- state on this machine ---------------------------------------------------------------------------------------
def state_dir(root: Path | None, override: str | None = None) -> Path:
    """Where the ledger and the baseline live: $MANDATELY_HOME, else the XDG data folder, one folder per repo."""
    if override:
        d = Path(override).expanduser()
    else:
        base = os.environ.get("MANDATELY_HOME") or os.path.join(
            os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"), "mandately")
        slug = (github_repo(root) if root else None) or (root.name if root else "default")
        d = Path(base) / slug.replace("/", "-")
    return private(d)


def private(folder: Path) -> Path:
    """`folder` readable by this user only: it and every folder in it 0700, every file 0600, what it holds already
    included. The ledger, the baseline and the board cache hold who decided what (review finding 8, STK-2615)."""
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    for p in (folder, *folder.rglob("*")):
        try:
            if not p.is_symlink():
                os.chmod(p, 0o700 if p.is_dir() else 0o600)
        except OSError:
            pass                # not ours, or gone: the folder above is still 0700
    return folder


def write_private(path: Path, text: str) -> None:
    """Write `text` to a file only this user can read, whatever the umask."""
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    os.fchmod(fd, 0o600)        # an existing file keeps its mode through O_CREAT
    with os.fdopen(fd, "w") as f:
        f.write(text)


def new_ledger_file(path: Path) -> Path:
    """Create the ledger's file 0600 before SQLite opens it: SQLite gives its -wal and -shm files the same mode."""
    if not path.exists():
        os.close(os.open(path, os.O_WRONLY | os.O_CREAT, 0o600))
    return path


# --- the ledger: the one place every verb opens it ---------------------------------------------------------------
# The mark a Postgres ledger keeps once the state folder's SQLite file is copied into it, so the copy happens once.
COPIED = "ledger:copied"


def ledger_url() -> str | None:
    """$MANDATELY_LEDGER_URL, the Postgres ledger's libpq URL or connection string; None when it is unset or empty,
    and the ledger is the SQLite file in the state folder."""
    return os.environ.get("MANDATELY_LEDGER_URL") or None


def ledger_file(state: Path) -> Path:
    """The SQLite ledger's file in the state folder: the ledger without the URL, and with it the file a copy reads."""
    return state / "ledger.db"


def ledger_name(state: Path) -> str:
    """Where the ledger is, as a line names it: the SQLite file, or the Postgres URL without its password
    (`evidence.redact`, the rule that keeps a password off the ledger)."""
    url = ledger_url()
    if not url:
        return str(ledger_file(state))
    from mandately.evidence import redact
    return redact.text(url)[0]


class _PostgresErrors:
    """What opening a Postgres ledger can raise, as a CliError: no psycopg, a database that does not answer, a ledger
    at another schema. A driver's message is redacted too, in case it repeats the URL."""

    def __enter__(self):
        return self

    def __exit__(self, kind, e, tb):
        from mandately.core.ledger import SchemaMismatch
        from mandately.evidence import redact
        if e is None or isinstance(e, CliError):
            return False
        if isinstance(e, (ImportError, SchemaMismatch)):
            raise CliError(str(e)) from e
        if type(e).__module__.split(".")[0] == "psycopg":
            raise CliError(f"Could not open the Postgres ledger ({redact.text(str(e).strip())[0]}). Check "
                           "MANDATELY_LEDGER_URL and that Postgres is up.") from e
        return False


def has_ledger(state: Path) -> bool:
    """Whether there is a ledger to read yet, asked without creating one: the Postgres ledger at
    $MANDATELY_LEDGER_URL, or the file in the state folder. A file not yet copied into Postgres counts: opening the
    ledger then says how to copy it."""
    url = ledger_url()
    if not url or (ledger_file(state)).is_file():
        return (ledger_file(state)).is_file()
    from mandately.adapters import postgres
    with _PostgresErrors():
        return postgres.schema_of(url) is not None


def _n(count: int, one: str, many: str) -> str:
    return f"{count} {one if count == 1 else many}"


def open_ledger(state: Path, copy: Callable[[str], None] | None = None):
    """The ledger every verb reads and writes. With $MANDATELY_LEDGER_URL set, the Postgres ledger there
    (`adapters.postgres.PostgresLedger`, created when the database holds none); without it, the SQLite file in the
    state folder, as before.

    With the URL set, an empty Postgres ledger and a `ledger.db` in the state folder, the file is copied in
    (`copy_from_sqlite`) when `copy` is given, which hears one line with the counts; the file is kept. Without `copy`
    (a verb that only reads), it stops and names the verbs that copy: reading the empty one would report nothing."""
    url = ledger_url()
    path = ledger_file(state)
    if not url:
        from mandately.core.ledger import SQLiteLedger
        return SQLiteLedger(new_ledger_file(path))
    from mandately.adapters import postgres
    with _PostgresErrors():
        led = postgres.PostgresLedger(url)
        # the copied mark first, one key: a stack keeps its old file, and this runs on every open (STK-4414)
        if path.is_file() and not led.marks(COPIED) and postgres.empty(led):
            if copy is None:
                led.close()
                raise CliError(f"The ledger is still the file {path}, and the Postgres ledger at {ledger_name(state)} "
                               "is empty. Run mand watch or mand upgrade --apply once to copy the file into it.")
            try:
                copy(_copy_in(path, led, ledger_name(state)))
            except BaseException:
                led.close()
                raise
    return led


def _copy_in(path: Path, led, name: str) -> str:
    from datetime import datetime, timezone

    from mandately.adapters import postgres
    from mandately.core.ledger import SQLiteLedger
    src = SQLiteLedger(path)            # a file at an older schema is brought to this one first, as any open does
    try:
        n = postgres.copy_from_sqlite(src, led)
    except (ValueError, RuntimeError) as e:
        raise CliError(f"The copy of {path} into Postgres stopped: {e}") from e
    finally:
        src.db.close()
    led.set_mark(COPIED, json.dumps({"at": datetime.now(timezone.utc).isoformat(), "from": str(path), **n},
                                    sort_keys=True))
    return (f"Copied the ledger in {path} into the Postgres ledger at {name}: {_n(n['rows'], 'row', 'rows')}, "
            f"{_n(n['transitions'], 'transition', 'transitions')}, {_n(n['meta'], 'meta entry', 'meta entries')} "
            f"and {_n(n['erased'], 'erased entry', 'erased entries')}. The file stays as it was; the ledger is in "
            "Postgres from now on.")
