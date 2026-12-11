# SPDX-License-Identifier: Apache-2.0
"""A cloud account's machines (base.Machines) as the Cloud the Minter uses (core.minter): the cloud makes, lists and
deletes the machines, and Mandately reaches each one over SSH to run its scripts and move its files. Hetzner, AWS and
Azure (`hetzner.py`, `aws.py`, `azure.py`) are each a MachineCloud over their own Machines (STK-3010).

A machine's first boot runs `user_data`: it lets Mandately's SSH key in as root, writes the box's startup script to
~/mandately/startup.sh and runs it once in the work folder, ~/mandately/work, keeping its output and its exit code
beside it. Until that exit code is there, `run`, `put`, `files` and `get` raise NotReady; when it is not 0, the
machine is deleted and they raise BoxLost with the script's output. A machine SSH does not reach is still booting for
BOOT_SECONDS after it was made or started again, and a machine that does not answer after that is an error, which the
Minter counts as a setup failure and tries again.

`stop` and `start` read the machine's state first, so each counts once whatever the cloud's own rules for a second
call: a machine stopping or stopped is stopped, one starting or running is started, and one between states (booting
when asked to stop, stopping when asked to start) raises NotReady. A stopped machine keeps its disk, and with it the
startup script's exit code, so it takes scripts again once SSH reaches it.

The SSH key is MANDATELY_BOX_KEY on the machine that runs the watch, else ~/.ssh/mandately_boxes, with its public key
beside it (`.pub`). Each box's host key is kept the first time SSH reaches it, in a file of its own beside the key
(`<key>.hosts/<box>`), or in the folder MANDATELY_BOX_HOSTS names (the stack's state volume, where the key is mounted
read-only, STK-3042 B31), so a later call to that box goes only to the same machine; the file goes with the box.
"""
from __future__ import annotations

import base64
import io
import json
import os
import shlex
import subprocess
import tarfile
from datetime import datetime, timezone
from pathlib import Path
from typing import BinaryIO, Callable, Collection, Iterable, Mapping, Protocol

from mandately.adapters.base import (GONE, RUNNING, STARTING, STOPPED, STOPPING, BoxLost, Machine, Machines, NotAllowed,
                                     NotReady, Ran, refuse)
from mandately.adapters import needs
from mandately.adapters.http import HttpError, NotConnected

HOME = "mandately"              # the box's folder in root's home: the startup script, its output and its exit code
WORK = f"{HOME}/work"           # where every script runs, and every path of `put` and `get` starts
BOOT_SECONDS = 900              # how long a machine SSH does not reach counts as booting
KEY_ENV, KEY = "MANDATELY_BOX_KEY", Path("~/.ssh/mandately_boxes")
BOX_KEY = needs.File(KEY_ENV, str(KEY), pair=".pub", what="the box key", without="the watch starts no test box",
                     make="ssh-keygen -t ed25519 -N '' -f {path}")   # what every cloud over machines needs (needs.py)
HOSTS_ENV = "MANDATELY_BOX_HOSTS"   # where each box's host key is kept, when not beside the key
PROBE = f"cat {HOME}/startup.exit 2>/dev/null || echo booting; tail -c 4000 {HOME}/startup.out 2>/dev/null"
PUT_SECONDS = 600               # moving a commit's files to a box
MARGIN = 30                     # what SSH may take beyond a script's own timeout


# --- what the clouds' Machines share (hetzner.py, aws.py, azure.py, STK-5435) --------------------------------------
def json_error(e: HttpError) -> tuple[str, str]:
    """A cloud's error code and message from a failed answer in JSON, `{"error": {"code", "message"}}`: Azure's and
    Hetzner's."""
    try:
        err = json.loads(e.body or b"{}").get("error") or {}
    except (ValueError, AttributeError):
        err = {}
    return str(err.get("code") or ""), str(err.get("message") or "")


def not_allowed(e: HttpError, code: str, said: str, cloud: str, what: str, refused: Collection[str]) -> None:
    """NotAllowed, naming `what` the login may not touch, for an answer that says it may not: a code of `refused`, or
    a 401 or 403. Else nothing, and the caller raises the answer."""
    if code in refused or e.status in (401, 403):
        raise NotAllowed(cloud, f"{what} ({code or e.status}: {said})") from e


def first_free(cloud: str, what: str, make: Callable[..., str], tries: Iterable[tuple[str, tuple]],
               error: Callable[[HttpError], tuple[str, str]], busy: Collection[str], refused: Collection[str],
               none: str) -> str:
    """What `make` gives for the first of `tries` (each a label and `make`'s arguments) the cloud has room for: an
    answer whose code (`error` reads it) is in `busy` tries the next; one the login may not is NotAllowed
    (`not_allowed`); any other raises. With no room in any, RuntimeError `none`, naming each it tried."""
    tried = []
    for label, args in tries:
        try:
            return make(*args)
        except HttpError as e:
            code, said = error(e)
            if code not in busy:
                not_allowed(e, code, said, cloud, what, refused)
                raise
            tried.append(label)
    raise RuntimeError(f"{cloud}: {none}: {', '.join(tried)}")


class Shell(Protocol):
    """How Mandately reaches a machine: run `command` with root's shell in its home folder, `stdin` on standard input
    (closed when None; a binary file is read from where it stands, as it goes, never whole into memory), and give
    (exit code, standard output and standard error together). 255 when it did not reach the machine, as ssh does."""

    def __call__(self, box: str, address: str, command: str, stdin: bytes | BinaryIO | None,
                 timeout: float) -> tuple[int, bytes]:
        ...

    def forget(self, box: str) -> None:
        """Drop what it kept about the box, its host key: the box is deleted."""
        ...


class SSH:
    """The `ssh` command, in batch mode, as root, with the box key and a known-hosts file for each box."""

    def __init__(self, key: Path, hosts: Path | None = None) -> None:
        self.key, self.hosts = key, hosts or key.with_name(key.name + ".hosts")

    def __call__(self, box: str, address: str, command: str, stdin: bytes | BinaryIO | None,
                 timeout: float) -> tuple[int, bytes]:
        self.hosts.mkdir(mode=0o700, parents=True, exist_ok=True)
        args = ["ssh", "-i", str(self.key), "-o", "BatchMode=yes", "-o", "IdentitiesOnly=yes",
                "-o", "StrictHostKeyChecking=accept-new", "-o", f"UserKnownHostsFile={self._hosts(box)}",
                "-o", "ConnectTimeout=10", "-o", "ServerAliveInterval=15", "-o", "ServerAliveCountMax=2",
                "-o", "LogLevel=ERROR", *(["-n"] if stdin is None else []), f"root@{address}", command]
        try:
            # a file goes to ssh as its standard input itself, so ssh reads it as it sends it (STK-3042 B33)
            given = {"input": stdin} if stdin is None or isinstance(stdin, bytes) else {"stdin": stdin}
            p = subprocess.run(args, **given, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=timeout)
        except subprocess.TimeoutExpired as e:
            return 124, e.output or b""
        return p.returncode, p.stdout

    def forget(self, box: str) -> None:
        self._hosts(box).unlink(missing_ok=True)

    def _hosts(self, box: str) -> Path:
        return self.hosts / "".join(c if c.isalnum() or c in "-_." else "_" for c in box)


def box_key(env: Mapping[str, str] | None = None) -> tuple[Path, str]:
    """(the private key's path, the public key) Mandately reaches its boxes with. Raises NotConnected saying how to
    make one when there is none."""
    env = os.environ if env is None else env
    key = Path(env.get(KEY_ENV) or KEY).expanduser()
    pub = key.with_name(key.name + ".pub")
    if not key.is_file() or not pub.is_file():
        raise NotConnected(f"no SSH key for test boxes at {key}. Make one with `ssh-keygen -t ed25519 -N '' -f {key}`, "
                           f"or name another in {KEY_ENV}")
    return key, pub.read_text().strip()


def user_data(startup: str, key: str) -> str:
    """The script a machine runs once at its first boot: Mandately's key for root, then `startup` in the work folder,
    its output and exit code kept. A line for the same key that the cloud's own setup wrote (one that says "log in as
    another user") is replaced by a plain one."""
    body = key.split()[1] if len(key.split()) > 1 else key
    return ("#!/bin/bash\n"
            "# A Mandately test box: Mandately's key for root, then the box's startup script, run once in its work\n"
            "# folder, with its output and exit code kept beside it.\n"
            "set -u\n"
            'H=${MANDATELY_HOME:-/root}\n'
            f'mkdir -p "$H/.ssh" "$H/{WORK}" && chmod 700 "$H/.ssh"\n'
            f'{{ grep -vF {shlex.quote(body)} "$H/.ssh/authorized_keys" 2>/dev/null; echo {shlex.quote(key)}; }} '
            '> "$H/.ssh/keys.new" && mv "$H/.ssh/keys.new" "$H/.ssh/authorized_keys" '
            '&& chmod 600 "$H/.ssh/authorized_keys"\n'
            f'echo {base64.b64encode(startup.encode()).decode()} | base64 -d > "$H/{HOME}/startup.sh"\n'
            f'cd "$H/{WORK}" && bash ../startup.sh </dev/null >../startup.out 2>&1\n'
            f'echo $? > "$H/{HOME}/startup.exit.new" && mv "$H/{HOME}/startup.exit.new" "$H/{HOME}/startup.exit"\n')


def _folder(path: str) -> str:
    """A path in the work folder, checked: relative, without `..`."""
    parts = [p for p in path.split("/") if p not in ("", ".")]
    if not parts or path.startswith("/") or ".." in parts:
        raise ValueError(f"{path!r} is not a folder inside the box's work folder")
    return "/".join(parts)


def _tail(out: bytes, n: int = 2000) -> str:
    return out.decode("utf-8", "replace").strip()[-n:]


class MachineCloud:
    """base.Cloud over a cloud account's machines: `machines` makes, lists and deletes them, `shell` reaches them."""

    def __init__(self, machines: Machines, shell: Shell | None = None, public_key: str | None = None,
                 env: Mapping[str, str] | None = None, clock: Callable[[], datetime] | None = None) -> None:
        """`shell` and `public_key` default to `SSH` with the box key (`box_key`); a stand-in gives both."""
        self.machines = machines
        self.name = machines.name
        if shell is None:
            key, public_key = box_key(env)
            hosts = (os.environ if env is None else env).get(HOSTS_ENV)
            shell = SSH(key, Path(hosts).expanduser() if hosts else None)
        if not public_key:
            raise ValueError("a shell of your own needs the public key it reaches the boxes with")
        self.shell, self.public_key = shell, public_key
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        self._booted: set[str] = set()      # boxes whose startup script this process saw finish well
        self._started: dict[str, datetime] = {}     # boxes this process started again, and when

    @property
    def writes(self) -> bool:
        return self.machines.writes

    def _write(self) -> None:
        refuse(self, "cloud")

    # --- the contract --------------------------------------------------------------------------------------------
    def create(self, name: str, startup: str, labels: Mapping[str, str]) -> str:
        self._write()
        return self.machines.make(name, user_data(startup, self.public_key), labels, self.public_key)

    def run(self, box: str, script: str, timeout: int) -> Ran:
        self._write()
        m = self._ready(box)
        command = f"cd {WORK} && exec timeout -k 5 {int(timeout)} bash -c {shlex.quote(script)} </dev/null 2>&1"
        code, out = self._call(m, command, None, timeout + MARGIN, reach=False)
        return Ran(code, out.decode("utf-8", "replace"))

    def put(self, box: str, archive: bytes | BinaryIO, into: str) -> None:
        self._write()
        q = shlex.quote(_folder(into))
        m = self._ready(box)
        if not isinstance(archive, bytes):
            archive.seek(0)                         # from its start, however often it is put
        command = f"cd {WORK} && rm -rf -- {q} && mkdir -p -- {q} && tar -x --no-same-owner -f - -C {q}"
        code, out = self._call(m, command, archive, PUT_SECONDS)
        if code != 0:
            raise RuntimeError(f"{self.name}: the files did not go to {into} on box {box} (exit {code}): {_tail(out)}")

    def files(self, box: str, folder: str) -> dict[str, int]:
        return self._list(self._ready(box), box, folder)

    def get(self, box: str, folder: str, most: int, only: Collection[str] | None = None) -> dict[str, bytes | None]:
        m = self._ready(box)
        sizes = self._list(m, box, folder)
        if only is not None:
            wanted = set(only)
            sizes = {p: n for p, n in sizes.items() if p in wanted}
        out: dict[str, bytes | None] = {p: None for p, n in sizes.items() if n > most}
        small = sorted(p for p, n in sizes.items() if n <= most)
        if small:
            names = "\0".join(small).encode() + b"\0"
            code, archive = self._call(m, f"cd {self._where(folder)} && tar -c -f - --null -T -", names, 120)
            if code != 0:
                raise RuntimeError(f"{self.name}: could not read {folder} on box {box} (exit {code})")
            with tarfile.open(fileobj=io.BytesIO(archive)) as t:
                for member in t.getmembers():
                    f = t.extractfile(member) if member.isfile() else None
                    if f is not None:
                        out[member.name.removeprefix("./")] = f.read()
        return dict(sorted(out.items()))

    def stop(self, box: str) -> None:
        self._write()
        m = self._known(box)
        if m.state in (STOPPING, STOPPED):
            return
        if m.state != RUNNING:
            raise NotReady(f"{self.name}: box {box} is starting; it is stopped on a later pass")
        self.machines.stop(box)
        self._booted.discard(box)

    def start(self, box: str) -> None:
        self._write()
        m = self._known(box)
        if m.state in (STARTING, RUNNING):
            return
        if m.state == STOPPING:
            raise NotReady(f"{self.name}: box {box} is stopping; it is started on a later pass")
        self.machines.start(box)
        self._booted.discard(box)
        self._started[box] = self.clock()

    def delete(self, box: str) -> None:
        self._write()
        self.machines.delete(box)
        self._booted.discard(box)
        self._started.pop(box, None)
        self.shell.forget(box)

    def boxes(self, labels: Mapping[str, str]) -> list[dict]:
        return [{"id": m.id, "name": m.name, "labels": dict(m.labels), "created": m.created}
                for m in self.machines.machines(labels) if m.state != GONE]

    def machine(self, ref: str) -> dict | None:
        """The machine `ref` names, by its id, else by its name among every machine of the account: {id, name, state,
        address}; None when the account has none. ValueError when several carry that name: name it by its id."""
        m = self.machines.machine(ref)
        if m is None or m.state == GONE:
            named = [x for x in self.machines.machines({}) if x.name == ref and x.state != GONE]
            if len(named) > 1:
                raise ValueError(f"{self.name}: {len(named)} machines are named {ref}; name it by its id")
            m = named[0] if named else None
        return None if m is None else {"id": m.id, "name": m.name, "state": m.state, "address": m.address}

    # --- the parts -----------------------------------------------------------------------------------------------
    @staticmethod
    def _where(folder: str) -> str:
        return f"{WORK}/{shlex.quote(_folder(folder))}"

    def _list(self, m: Machine, box: str, folder: str) -> dict[str, int]:
        """Each file's size in bytes under `folder`, by its path in it, read with `find` and none of its bytes."""
        command = f"cd {self._where(folder)} 2>/dev/null || exit 0; find . -type f -printf '%s %P\\0'"
        code, listing = self._call(m, command, None, 60)
        if code != 0:
            raise RuntimeError(f"{self.name}: could not list {folder} on box {box} (exit {code}): {_tail(listing)}")
        sizes = {}
        for entry in listing.split(b"\0"):
            if entry:
                size, _, path = entry.partition(b" ")
                sizes[path.decode("utf-8", "replace")] = int(size)
        return sizes

    def _young(self, m: Machine) -> bool:
        since = max(m.created, self._started.get(m.id, m.created))
        return (self.clock() - since).total_seconds() < BOOT_SECONDS

    def _known(self, box: str) -> Machine:
        m = self.machines.machine(box)
        if m is None or m.state == GONE:
            raise BoxLost(f"{self.name}: there is no box {box}")
        return m

    def _call(self, m: Machine, command: str, stdin: bytes | BinaryIO | None, timeout: float,
              reach: bool = True) -> tuple[int, bytes]:
        """Run `command` on the box. 255 is SSH not reaching it, except from `run` (`reach` False), where a script
        may exit 255 itself: NotReady while the box is young, else ConnectionError."""
        code, out = self.shell(m.id, m.address or "", command, stdin, timeout)
        if code == 255 and reach:
            if self._young(m):
                raise NotReady(f"{self.name}: box {m.id} does not take SSH yet")
            raise ConnectionError(f"{self.name}: box {m.id} at {m.address} did not answer over SSH: {_tail(out, 200)}")
        return code, out

    def _ready(self, box: str) -> Machine:
        """The box, booted and its startup script finished well. NotReady while it boots, BoxLost when it is gone or
        its startup script failed (the box is deleted then)."""
        m = self._known(box)
        if m.state in (STOPPING, STOPPED):
            raise NotReady(f"{self.name}: box {box} is stopped; start it first")
        if m.state == STARTING or not m.address:
            raise NotReady(f"{self.name}: box {box} is starting")
        if box in self._booted:
            return m
        code, out = self._call(m, PROBE, None, 60)
        said, _, output = out.decode("utf-8", "replace").partition("\n")
        if code != 0 or said.strip() in ("", "booting"):
            raise NotReady(f"{self.name}: box {box} is running its startup script")
        if said.strip() != "0":
            try:
                self.delete(box)
            except Exception:  # noqa: BLE001 - BoxLost still says why; the Minter deletes what is left
                pass
            raise BoxLost(f"{self.name}: the startup script of box {box} failed (exit {said.strip()}): "
                          f"{output.strip()[-2000:]}")
        self._booted.add(box)
        return m
