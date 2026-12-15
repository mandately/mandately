# SPDX-License-Identifier: BUSL-1.1
"""The isolation check: does each zone hold only what `zones.yml` says it may?

For every container of a zone it reads `docker inspect` and reports, by name and never by value:
    docker-socket       the Docker socket mounted, or a folder above it (/, /run, /var/run): the whole machine, in
                        any zone
    credentials-folder  a folder of credentials mounted (~/.ssh, ~/.aws, ~/.config/gh, the runner's keys, ...), a file
                        MANDATELY_SEAT_TOKENS or MANDATELY_DEPUTY_TOKENS names, or a folder above one (/, /home, a
                        home folder), even read-only
    privileged          run privileged, on the host's network or process space, or with a capability that reaches
                        past the container (SYS_ADMIN, NET_ADMIN, SYS_PTRACE, ALL)
    push                a push credential (GITHUB_TOKEN, a deploy key, ...) in a zone that may not push
    secret              a credential the zone does not list under `keys`
    write               a place it may write that the zone does not list under `writes`
And in each workspace it can write (a bind mount, read from the host as plain files; no git command runs there):
    hook                a git hook that is not a sample, which a later git command in that clone would run
    hooks-path          `core.hooksPath` pointing anywhere but the repository's own `.githooks` or nowhere
A hook your team's own tooling writes is no finding: a file of a known hook's name whose body is that hook's, its
blank lines left out (`digest`). Mandately knows the Multica daemon's Co-authored-by hook (KNOWN), and a team adds its
own under zones.yml `hooks` (runner.zones `hooks`). A file that copies such a hook's header and runs anything else is
still a `hook`.
Values never leave `docker inspect`'s output in memory: an environment entry is split at its first `=` and only the
name is kept, and a container's command line is never read.
"""
from __future__ import annotations

import fnmatch
import json
import os
import re
import subprocess
from dataclasses import dataclass
from hashlib import sha256
from pathlib import PurePosixPath
from typing import Callable, Iterable, Sequence

from mandately.evidence.redact import SECRET_KEY
from mandately.runner import keys as key_files
from mandately.runner.zones import KnownHook, Zone

CREDENTIAL_FOLDERS = (".ssh", ".aws", ".azure", ".gnupg", ".kube", ".docker", ".config/gh", ".config/gcloud",
                      ".netrc", ".git-credentials", ".multica", ".config/mandately")
HOMES = ("/home", "/Users")             # each folder in one is a person's home, with its folders of credentials
SOCKETS = ("/run/docker.sock", "/var/run/docker.sock")
TOKEN_FILES = ("MANDATELY_SEAT_TOKENS", "MANDATELY_DEPUTY_TOKENS")  # core.seats, core.deputies: `:`-separated key files
PUSH_NAME = re.compile(r"^(?:GH_TOKEN|GITHUB_TOKEN|GH_ENTERPRISE_TOKEN|GITLAB_TOKEN|GL_TOKEN|CI_JOB_TOKEN"
                       r"|BITBUCKET_\w*TOKEN|\w*_PAT|\w*DEPLOY_KEY\w*|GIT_\w*(?:TOKEN|PASSWORD))$", re.I)
WIDE_CAPS = {"SYS_ADMIN", "NET_ADMIN", "SYS_PTRACE", "ALL", "CAP_SYS_ADMIN", "CAP_NET_ADMIN", "CAP_SYS_PTRACE"}
SCAN_DEPTH, SCAN_LIMIT = 6, 50_000      # how far into a workspace to look for clones, and how many folders at most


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


def _holds_credentials(source: str) -> bool:
    """A home folder, the runner's keys folder or anything in it, a key file TOKEN_FILES names, or a folder above one,
    such as `/`, `/home` or `/home/runner`. Only a host path counts: a tmpfs has no source. /Users/Shared and a
    file that sits in /home or /Users are no one's home."""
    if not PurePosixPath(source).is_absolute():
        return False
    tokens = [p.strip() for name in TOKEN_FILES for p in os.environ.get(name, "").split(":") if p.strip()]
    home = str(PurePosixPath(source).parent) in HOMES and source != "/Users/Shared" and not os.path.isfile(source)
    keys = str(key_files.folder())
    return home or _under(source, [keys]) or any(_under(str(place), [source]) for place in (
        *HOMES, "/root", os.path.expanduser("~"), keys, *tokens))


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
        elif any(_under(s, [src]) for s in SOCKETS):
            out.append(Finding("docker-socket", c, src, f"{c} mounts {src}, which holds the Docker socket, and with it "
                               "reaches the whole machine. Remove the mount."))
        elif _credentials_folder(src) or _holds_credentials(src):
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


# --- hooks your own tools write (zones.yml `hooks`) -------------------------------------------------------------------
HOOK_LIMIT = 64_000                     # how much of a hook the check reads; a longer one is never a known hook
BLANK = re.compile(rb"[ \t\v\f\r]*")     # a line `grep '^[[:space:]]*$'` reads as blank: the shell runs nothing on it
PATH = re.compile(rb"'[^'\n]*'|\"[^\"$`\\\n]*\"|[\w./@+:-]+")    # a path quoted or plain, which expands to nothing else
# The Multica daemon's Co-authored-by hook (`# multica:prepare-commit-msg:co-authored-by`), which it writes into the
# clones it makes (Mandately sets the daemon up, STK-2804): its body as the daemon's own strings hold it (multica of
# 2026-11-22, read for STK-5774), its STATE_FILE the one line that differs by machine.
KNOWN = (KnownHook("the Multica daemon's Co-authored-by trailer", "prepare-commit-msg",
                   "fbbe21eff1d3a43db09e242f26a104b28b2f9d64833ae81e683c2b4b73559d7a", vary="STATE_FILE="),)


def digest(body: bytes, vary: str = "") -> str:
    """A hook's sha256 without its blank lines, as `grep -v '^[[:space:]]*$' <hook> | sha256sum` gives it, so the line
    breaks between its parts change nothing. A line that starts with `vary` and names a path (PATH) counts as `vary`
    alone, so a machine's own path changes nothing either; any other line counts as it is."""
    want = vary.encode()
    lines = [want if want and line.startswith(want) and PATH.fullmatch(line[len(want):]) else line
             for line in body.split(b"\n") if not BLANK.fullmatch(line)]
    return sha256(b"".join(line + b"\n" for line in lines)).hexdigest()


def known(f: Finding, rows: Sequence[KnownHook]) -> bool:
    """Is `f` a hook a row of `rows` knows: a file in a clone's hooks folder, of the row's name, whose `digest` is the
    row's. A file the check cannot read, or longer than HOOK_LIMIT, is no known hook."""
    path = PurePosixPath(f.what)
    mine = [r for r in rows if r.hook == path.name]
    if f.kind != "hook" or path.parent.name != "hooks" or not mine:
        return False
    try:
        with open(f.what, "rb") as fh:
            body = fh.read(HOOK_LIMIT + 1)
    except OSError:
        return False
    return len(body) <= HOOK_LIMIT and any(digest(body, r.vary) == r.sha256 for r in mine)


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


def planted(container: str, workspace: str) -> list[Finding]:
    """Git hooks a later command in a clone of `workspace` would run: read as files, never through git."""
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
        try:
            with open(os.path.join(gitdir, "config"), "rb") as f:
                config = f.read(256_000).decode("utf-8", "replace")
        except OSError:
            config = ""
        for value in re.findall(r"(?im)^\s*hookspath\s*=\s*(.+?)\s*$", config):
            if value.strip("\"'") not in (".githooks", "/dev/null"):
                out.append(Finding("hooks-path", container, f"{repo}/.git/config", f"{repo} runs its git hooks from "
                                   f"{value}, outside the repository's own .githooks. Check who set it."))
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


def check(zones: list[Zone], docker: Docker = docker_cli, hooks: Sequence[KnownHook] = KNOWN) -> list[Result]:
    """Every zone's containers, what each holds that it should not, and the hooks in what it can write, but those
    `hooks` knows (`known`)."""
    out = []
    for zone in zones:
        found, names = [], []
        for c in containers(zone, docker):
            name = str(c.get("Name") or "").lstrip("/")
            names.append(name)
            found += findings(c, zone)
            for m in c.get("Mounts") or []:
                if m.get("Type") == "bind" and m.get("RW") and m.get("Source"):
                    found += [f for f in planted(name, str(m["Source"])) if not known(f, hooks)]
        out.append(Result(zone.name, names, found))
    return out
