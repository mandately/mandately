# SPDX-License-Identifier: BUSL-1.1
"""The isolation check: does each zone hold only what `zones.yml` says it may?

For every container of a zone it reads `docker inspect` and reports, by name and never by value:
    docker-socket       the Docker socket mounted: the whole machine, in any zone
    credentials-folder  a folder of credentials mounted (~/.ssh, ~/.aws, ~/.config/gh, ...)
    privileged          run privileged, on the host's network or process space, or with a capability that reaches
                        past the container (SYS_ADMIN, NET_ADMIN, SYS_PTRACE, ALL)
    push                a push credential (GITHUB_TOKEN, a deploy key, ...) in a zone that may not push
    secret              a credential the zone does not list under `keys`
    write               a place it may write that the zone does not list under `writes`
And in each workspace it can write (a bind mount, read from the host as plain files; no git command runs there):
    hook                a git hook that is not a sample, which a later git command in that clone would run, or a git
                        setting that can have one run a program (`core.fsmonitor`, `core.sshCommand`, a pager, an
                        editor, `diff.external`, a diff driver's command, a textconv, a filter but Git LFS's own) or
                        read another config file (`include.path`); in the clone's .git/config, a config.worktree, or a
                        submodule's config under .git/modules (its hooks are not read)
    hooks-path          `core.hooksPath` pointing anywhere but the repository's own `.githooks` or nowhere
Values never leave `docker inspect`'s output in memory: an environment entry is split at its first `=` and only the
name is kept, and a container's command line is never read.
"""
from __future__ import annotations

import fnmatch
import glob
import json
import os
import re
import subprocess
from dataclasses import dataclass
from pathlib import PurePosixPath
from typing import Callable, Iterable

from mandately.evidence.redact import SECRET_KEY
from mandately.runner.zones import Zone

CREDENTIAL_FOLDERS = (".ssh", ".aws", ".azure", ".gnupg", ".kube", ".docker", ".config/gh", ".config/gcloud",
                      ".netrc", ".git-credentials", ".multica")
PUSH_NAME = re.compile(r"^(?:GH_TOKEN|GITHUB_TOKEN|GH_ENTERPRISE_TOKEN|GITLAB_TOKEN|GL_TOKEN|CI_JOB_TOKEN"
                       r"|BITBUCKET_\w*TOKEN|\w*_PAT|\w*DEPLOY_KEY\w*|GIT_\w*(?:TOKEN|PASSWORD))$", re.I)
WIDE_CAPS = {"SYS_ADMIN", "NET_ADMIN", "SYS_PTRACE", "ALL", "CAP_SYS_ADMIN", "CAP_NET_ADMIN", "CAP_SYS_PTRACE"}
SCAN_DEPTH, SCAN_LIMIT = 6, 50_000      # how far into a workspace to look for clones, and how many folders at most
CONFIG_LIMIT = 256_000                  # how much of a git config file the check reads; a longer one is a finding
BOOLEAN = ("", "true", "false", "yes", "no", "on", "off", "1", "0")     # a value git reads as a switch
RUNS = ("fsmonitor", "sshcommand", "pager", "editor", "askpass", "external", "textconv")   # a key naming a program
NAMES = {"filter": ("clean", "smudge", "process"), "diff": ("command",), "include": ("path",),   # ... in a section
         "includeif": ("path",)}
GIT_LFS = ("git-lfs clean -- %f", "git-lfs smudge -- %f", "git-lfs filter-process")     # what `git lfs install` sets
HEADER = re.compile(r'\s*\[\s*([\w.-]+)\s*(?:"((?:[^"\\]|\\.)*)"\s*)?\]')
SETTING = re.compile(r"\s*([a-z][\w-]*)\s*(?:=(.*)|[#;].*)?$", re.I)


@dataclass(frozen=True)
class Finding:
    kind: str
    container: str
    what: str               # a name or a path, never a value
    text: str               # one sentence: what was found and what to do


def env_names(inspect: dict) -> list[str]:
    """The names in a container's environment; each value is dropped as it is read."""
    return [str(entry).partition("=")[0] for entry in ((inspect.get("Config") or {}).get("Env") or [])]


def _under(path: str, roots: Iterable[str]) -> bool:
    p = PurePosixPath(path)
    return any(p == PurePosixPath(r) or PurePosixPath(r) in p.parents for r in roots)


def _credentials_folder(source: str) -> str | None:
    parts = PurePosixPath(source).parts
    for folder in CREDENTIAL_FOLDERS:
        want = PurePosixPath(folder).parts
        for i in range(len(parts) - len(want) + 1):
            if parts[i:i + len(want)] == want:
                return folder
    return None


def findings(inspect: dict, zone: Zone) -> list[Finding]:
    """What one container of `zone` holds that the zone does not allow."""
    c = str(inspect.get("Name") or inspect.get("Id", "?")[:12]).lstrip("/")
    hc = inspect.get("HostConfig") or {}
    out: list[Finding] = []
    for m in inspect.get("Mounts") or []:
        src, dst, rw = str(m.get("Source") or ""), str(m.get("Destination") or ""), bool(m.get("RW"))
        if src.endswith("docker.sock") or dst.endswith("docker.sock"):
            out.append(Finding("docker-socket", c, dst, f"{c} can reach the Docker socket at {dst}, and with it the "
                               "whole machine. Remove the mount."))
        elif _credentials_folder(src):
            out.append(Finding("credentials-folder", c, src, f"{c} mounts {src}, a folder of credentials. Remove the "
                               "mount; give the zone the one key it needs under `keys`."))
        elif rw and not _under(dst, zone.writes):
            out.append(Finding("write", c, dst, f"{c} can write {dst}, which zone {zone.name} does not list under "
                               "`writes`. Mount it read-only, or add it to zones.yml by pull request."))
    wide = [cap for cap in (hc.get("CapAdd") or []) if str(cap).upper() in WIDE_CAPS]
    for flag, what in ((hc.get("Privileged"), "privileged"), (hc.get("NetworkMode") == "host", "network: host"),
                       (hc.get("PidMode") == "host", "pid: host"), (wide, "cap_add: " + ", ".join(map(str, wide)))):
        if flag:
            out.append(Finding("privileged", c, what, f"{c} runs with `{what}`, which reaches past its container. "
                               "Remove it."))
    for name in env_names(inspect):
        if PUSH_NAME.match(name) and not zone.push:
            out.append(Finding("push", c, name, f"{c} holds {name}, a push credential, and zone {zone.name} may not "
                               "push. Remove it, or let the zone push (`push: true`) by pull request."))
        elif SECRET_KEY.match(name) and name not in zone.keys:
            out.append(Finding("secret", c, name, f"{c} holds {name}, which zone {zone.name} does not list under "
                               "`keys`. Remove it, or add it to zones.yml by pull request."))
    return out


def _clones(root: str) -> Iterable[str]:
    """Every `.git` folder under `root`, a few levels down, without following a link."""
    stack, seen = [(root, 0)], 0
    while stack and seen < SCAN_LIMIT:
        path, depth = stack.pop()
        seen += 1
        try:
            entries = list(os.scandir(path))
        except OSError:
            continue
        for e in entries:
            if not e.is_dir(follow_symlinks=False):
                continue
            if e.name == ".git":
                yield e.path
            elif depth < SCAN_DEPTH and not e.name.startswith(".") and e.name != "node_modules":
                stack.append((e.path, depth + 1))


def _configs(gitdir: str) -> Iterable[str]:
    """The config files git reads in a `.git` folder: its own, a worktree's, and each submodule's under `modules`."""
    yield from (os.path.join(gitdir, name) for name in ("config", "config.worktree"))
    yield from sorted(glob.glob(os.path.join(glob.escape(gitdir), "worktrees", "*", "config.worktree")))
    for top, dirs, files in os.walk(os.path.join(gitdir, "modules")):
        if "config" in files:       # a submodule's own .git folder: only its own submodules lie further down
            yield os.path.join(top, "config")
            dirs[:] = ["modules"] if "modules" in dirs else []


def _settings(config: str) -> Iterable[tuple[str, str]]:
    """Each setting in a git config file, as `section.key` the way `git config -l` names it, with its value unquoted
    and without an inline comment."""
    section = ""
    for line in config.split("\n"):          # git ends a line at a newline only, not at a form feed
        head = HEADER.match(line)
        if head:
            name, sub = head.groups()
            section, line = name.lower() + ("" if sub is None else f".{sub}"), line[head.end():]
        setting = SETTING.match(line)
        if setting:
            value = re.sub(r'"((?:[^"\\]|\\.)*)"|[#;].*', lambda m: m.group(1) or "", setting.group(2) or "")
            yield f"{section}.{setting.group(1).lower()}", value.strip()


def planted(container: str, workspace: str) -> list[Finding]:
    """Git hooks and settings a later command in a clone of `workspace` would run: read as files, never through git."""
    out = []
    for gitdir in _clones(workspace):
        repo = os.path.dirname(gitdir)
        try:
            hooks = [e.name for e in os.scandir(os.path.join(gitdir, "hooks"))
                     if e.is_file(follow_symlinks=False) and not e.name.endswith(".sample")]
        except OSError:
            hooks = []
        for h in sorted(hooks):
            out.append(Finding("hook", container, f"{repo}/.git/hooks/{h}", f"A git hook, {h}, sits in {repo}: the "
                               "next git command there runs it. Remove it unless your team put it there."))
        for path in _configs(gitdir):
            name = os.path.relpath(path, repo)
            try:
                with open(path, "rb") as f:
                    raw = f.read(CONFIG_LIMIT + 1)
            except OSError:
                continue
            config = raw.decode("utf-8-sig", "replace")     # git skips a byte order mark at the start
            if len(raw) > CONFIG_LIMIT:
                out.append(Finding("hook", container, f"{repo}/{name}", f"{repo}'s {name} is longer than the check "
                                   "reads, and git reads all of it. Check what is in it."))
            for setting, value in _settings(config):
                group, key = setting.partition(".")[0], setting.rpartition(".")[2]
                if key == "hookspath":
                    if value.strip("'") not in (".githooks", "/dev/null"):
                        out.append(Finding("hooks-path", container, f"{repo}/{name}", f"{repo} runs its git hooks "
                                           f"from {value}, outside the repository's own .githooks. Check who set it."))
                elif ((key in RUNS or group == "pager") and value.lower() not in BOOLEAN   # a switch, as pager.log
                      or key in NAMES.get(group, ()) and value and value not in GIT_LFS):
                    out.append(Finding("hook", container, f"{repo}/{name}", f"{repo} sets {setting} in its {name}: a "
                                       "later git command there may run a program or read another file it names. "
                                       "Check who set it."))
    return out


# --- reading the machine -------------------------------------------------------------------------------------------
Docker = Callable[[list[str]], str]          # docker's arguments -> its standard output


def docker_cli(args: list[str]) -> str:
    r = subprocess.run(["docker", *args], capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError(f"docker {args[0]} failed: {r.stderr.strip()[:200]}")
    return r.stdout


def containers(zone: Zone, docker: Docker = docker_cli) -> list[dict]:
    """`docker inspect` of every running container of the zone."""
    if zone.label:
        ids = docker(["ps", "-q", "--filter", f"label={zone.label}"]).split()
    else:
        rows = [line.split(" ", 1) for line in docker(["ps", "--format", "{{.ID}} {{.Names}}"]).splitlines() if line]
        ids = [cid for cid, name in rows if fnmatch.fnmatchcase(name, zone.pattern or "")]
    return json.loads(docker(["inspect", *ids])) if ids else []


@dataclass
class Result:
    zone: str
    containers: list[str]
    findings: list[Finding]


def check(zones: list[Zone], docker: Docker = docker_cli) -> list[Result]:
    """Every zone's containers, what each holds that it should not, and the hooks in what it can write."""
    out = []
    for zone in zones:
        found, names = [], []
        for c in containers(zone, docker):
            name = str(c.get("Name") or "").lstrip("/")
            names.append(name)
            found += findings(c, zone)
            for m in c.get("Mounts") or []:
                if m.get("Type") == "bind" and m.get("RW") and m.get("Source"):
                    found += planted(name, str(m["Source"]))
        out.append(Result(zone.name, names, found))
    return out
