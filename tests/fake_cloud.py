"""A cloud in memory for the Minter's tests (STK-2690): each box is a folder on this machine, and its scripts run in
bash there, standard input closed, with a stand-in `docker` first on the PATH. No test touches a real cloud.

A box boots on its first call after `create`: the calls before it raise NotReady `boot` times, then the startup script
runs. A failed startup deletes the box and raises BoxLost, as a real cloud does. `stop` keeps the box's folder, its
disk, and `run`, `put`, `files` and `get` raise NotReady until `start`; `between` sets how many stop or start calls
each box answers NotReady first, as a box still booting or stopping does.

The stand-in `docker` does what the Minter asks of the real one: `compose version`, `compose ... up` (its exit is
`behaviour["compose_exit"]`), and the shots' `run`, which writes a frame per route and width and the result.json the
real shots script writes. `behaviour["overflow"]` lists `<route>@<width>` frames whose page is too wide,
`behaviour["broken"]` routes that answer 500. Every docker command is kept in `<box>.docker.log`, beside the boxes.

Dedicated hosts (a team's host box, core.personal): `check_host` raises Missing while `missing_image` is set, as a cloud
with no such image does; `allocate_host` past `host_quota` raises NotAllowed, as an account's host quota does; `run_on_host` puts a machine on one, booted at once, which `machine` reads with `address`; and
`release_host` answers NotReady `scrub` times, as a host still taking its machine away does, then releases it.
"""
from __future__ import annotations

import io
import json
import os
import shutil
import signal
import subprocess
import sys
import tarfile
import time
from datetime import datetime, timezone
from pathlib import Path

from mandately.adapters.base import BoxLost, Missing, NotAllowed, NotReady, Ran, WritesOff, tags

DOCKER = r'''#!{python}
import json, os, sys
args = sys.argv[1:]
work = os.getcwd()
behaviour = json.load(open(os.environ["FAKE_BEHAVIOUR"]))
log = os.environ["FAKE_LOG"]
with open(log, "a") as f:
    f.write(json.dumps(args) + "\n")
if args[:2] == ["compose", "version"]:
    print("Docker Compose version v2.30.0")
    sys.exit(0)
if args[:1] == ["compose"] and "up" in args:
    print("Container mandately-web-1  Healthy")
    sys.exit(behaviour.get("compose_exit", 0))
if args[:1] == ["run"]:
    mounts = {}
    for i, a in enumerate(args):
        if a == "-v":
            host, inside = args[i + 1].split(":")[:2]
            mounts[inside] = host
    plan = json.load(open(os.path.join(mounts["/kit"], "shots.json")))
    out = mounts["/out"]
    results = []
    for i, shot in enumerate(plan["shots"]):
        for w in shot["widths"]:
            name = "%02d-%d.png" % (i + 1, w)
            broken = shot["route"] in behaviour.get("broken", [])
            over = "%s@%d" % (shot["route"], w) in behaviour.get("overflow", [])
            open(os.path.join(out, name), "wb").write(b"\x89PNG fake " + name.encode())
            results.append({"route": shot["route"], "selector": shot["selector"], "width": w, "file": name,
                            "ok": not broken, "overflow": over, "width_px": w + 22 if over else w,
                            "error": "HTTP 500" if broken else ""})
    if not behaviour.get("no_result"):
        json.dump(results, open(os.path.join(out, "result.json"), "w"))
    print("took %d frames" % len(results))
    sys.exit(0)
sys.exit(0)
'''


class FakeCloud:
    """Boxes as folders under `root`. `writes` as a connection's; `behaviour` steers the stand-in docker."""
    name = "fake"

    def __init__(self, root: Path, writes: bool = True, behaviour: dict | None = None) -> None:
        self.root, self.writes = Path(root), writes
        self.behaviour: dict = dict(behaviour or {})
        self.made: dict[str, dict] = {}
        self.calls: list[tuple[str, str]] = []
        self.refuse_delete = 0          # how many deletes to refuse next
        self.boot = 0                   # how many calls each new box answers NotReady before it boots
        self.n = 0
        self.longest = 0.0              # the longest run(), in seconds: the Minter's are short
        self.files_put = 0              # archives put from a file, not bytes (STK-3042 B33)
        self.fetched: list[str] = []    # each file `get` read the bytes of, as `<folder>/<path>` (STK-4281)
        self.between = 0                # how many stop() or start() calls answer NotReady before one acts
        self.hosts_made: dict[str, dict] = {}   # dedicated hosts, by id
        self.host_quota = 1             # how many hosts the account may hold at once
        self.scrub = 0                  # how many release_host() calls answer NotReady before one releases
        self.host_busy = 0              # how many run_on_host() calls answer NotReady before one runs
        self.missing_image = False      # check_host() finds no image
        self.root.mkdir(parents=True, exist_ok=True)
        (self.root / "bin").mkdir(exist_ok=True)
        docker = self.root / "bin" / "docker"
        docker.write_text(DOCKER.replace("{python}", sys.executable))
        docker.chmod(0o755)

    def _write(self) -> None:
        if not self.writes:
            raise WritesOff("fake", "cloud")

    def _box(self, box: str) -> Path:
        b = self.made.get(box)
        if b is None or b["deleted"]:
            raise BoxLost(f"no box {box}")
        if b["stopped"]:
            raise NotReady(f"box {box} is stopped")
        if b["booting"]:
            b["booting"] -= 1
            raise NotReady(f"box {box} is booting")
        if not b["booted"]:
            b["booted"] = True
            r = self._exec(b["dir"], b["startup"], 60)
            if r.exit != 0:
                b["deleted"] = True
                shutil.rmtree(b["dir"])
                raise BoxLost(f"the startup script failed (exit {r.exit}): {r.output.strip()}")
        return b["dir"]

    def create(self, name, startup, labels):
        self._write()
        self.n += 1
        box = f"fake-{self.n}"
        d = self.root / box
        d.mkdir()
        self.made[box] = {"id": box, "name": name, "labels": dict(labels), "dir": d, "deleted": False,
                          "created": datetime.now(timezone.utc), "startup": startup, "booting": self.boot,
                          "booted": False, "stopped": False}
        self.calls.append(("create", box))
        return box

    def _exec(self, d: Path, script: str, timeout: int) -> Ran:
        # Replaced whole, never rewritten in place: a check started on another box may be reading it (STK-3096).
        tmp = self.root / "behaviour.json.tmp"
        tmp.write_text(json.dumps(self.behaviour))
        os.replace(tmp, self.root / "behaviour.json")
        env = {**os.environ, "PATH": f"{self.root / 'bin'}:{os.environ.get('PATH', '')}",
               "FAKE_BEHAVIOUR": str(self.root / "behaviour.json"), "FAKE_LOG": str(self.root / f"{d.name}.docker.log")}
        p = subprocess.Popen(["bash", "-c", script], cwd=d, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, env=env, start_new_session=True)
        try:
            out, _ = p.communicate(timeout=timeout)
            return Ran(p.returncode, out.decode("utf-8", "replace"))
        except subprocess.TimeoutExpired:
            os.killpg(p.pid, signal.SIGKILL)
            out, _ = p.communicate()
            return Ran(124, out.decode("utf-8", "replace"))

    def run(self, box, script, timeout):
        self._write()
        d = self._box(box)
        self.calls.append(("run", box))
        began = time.monotonic()
        r = self._exec(d, script, timeout)
        self.longest = max(self.longest, time.monotonic() - began)
        return r

    def put(self, box, archive, into):
        self._write()
        d = self._box(box) / into
        self.calls.append(("put", box))
        shutil.rmtree(d, ignore_errors=True)
        d.mkdir(parents=True)
        if not isinstance(archive, bytes):
            archive.seek(0)                         # as a cloud reads a file: from its start (STK-3042 B33)
            self.files_put += 1
        with tarfile.open(fileobj=io.BytesIO(archive) if isinstance(archive, bytes) else archive, mode="r|") as t:
            t.extractall(d, **({"filter": "data"} if hasattr(tarfile, "data_filter") else {}))   # 3.11.4 and later

    def files(self, box, folder):
        d = self._box(box) / folder
        if not d.is_dir():
            return {}
        return {p.relative_to(d).as_posix(): p.stat().st_size for p in sorted(d.rglob("*")) if p.is_file()}

    def get(self, box, folder, most, only=None):
        d = self._box(box) / folder
        out = {}
        for name, size in self.files(box, folder).items():
            if only is not None and name not in only:
                continue
            out[name] = None if size > most else (d / name).read_bytes()
            if out[name] is not None:
                self.fetched.append(f"{folder}/{name}")
        return out

    def _power(self, box, stopped: bool) -> None:
        self._write()
        b = self.made.get(box)
        if b is None or b["deleted"]:
            raise BoxLost(f"no box {box}")
        self.calls.append(("stop" if stopped else "start", box))
        if b["stopped"] == stopped:
            return
        if self.between:
            self.between -= 1
            raise NotReady(f"box {box} is between states")
        b["stopped"] = stopped

    def stop(self, box):
        self._power(box, True)

    def start(self, box):
        self._power(box, False)

    def delete(self, box):
        self._write()
        self.calls.append(("delete", box))
        if self.refuse_delete:
            self.refuse_delete -= 1
            raise RuntimeError("503 from the cloud")
        b = self.made.get(box)
        if b and not b["deleted"]:
            b["deleted"] = True
            shutil.rmtree(b["dir"], ignore_errors=True)

    def machine(self, ref):
        """The machine `ref` names, by its id or its name: {id, name, state, address}; None when there is none."""
        found = [b for b in self.made.values() if not b["deleted"] and ref in (b["id"], b["name"])]
        if len(found) > 1:
            raise ValueError(f"fake: {len(found)} machines are named {ref}; name it by its id")
        return {"id": found[0]["id"], "name": found[0]["name"], "address": found[0].get("address"),
                "state": "stopped" if found[0]["stopped"] else "running"} if found else None

    def boxes(self, labels):
        return [{"id": b["id"], "name": b["name"], "labels": dict(b["labels"]), "created": b["created"]}
                for b in self.made.values()
                if not b["deleted"] and all(b["labels"].get(k) == v for k, v in labels.items())]

    # dedicated hosts
    def hosts(self, labels):
        return [{k: h[k] for k in ("id", "state", "type", "zone", "allocated", "machines", "labels")}
                for h in self.hosts_made.values()
                if h["state"] != "released" and all(h["labels"].get(k) == v for k, v in labels.items())]

    def check_host(self, image, zone):
        self.calls.append(("check_host", image))
        if self.missing_image:
            raise Missing(f"fake: no image of this account carries {image} in {zone}")
        return image

    def allocate_host(self, type, zone, labels):
        self._write()
        tags(labels)
        if sum(h["state"] != "released" for h in self.hosts_made.values()) >= self.host_quota:
            raise NotAllowed("fake", "dedicated hosts (HostLimitExceeded: the account's host quota is full)")
        host = f"h-{len(self.hosts_made) + 1:04d}"
        self.hosts_made[host] = {"id": host, "state": "available", "type": type, "zone": zone, "machines": [],
                                 "allocated": self.now or datetime.now(timezone.utc), "labels": dict(labels)}
        self.calls.append(("allocate_host", host))
        return host

    def run_on_host(self, host, name, image, type, zone, labels):
        self._write()
        h = self.hosts_made[host]
        assert h["state"] == "available" and (h["type"], h["zone"]) == (type, zone), h
        if self.host_busy:
            self.host_busy -= 1
            raise NotReady(f"host {host} takes no machine yet")
        box = self.create(name, "true", {**labels})
        b = self.made[box]
        b.update(booted=True, host=host, image=image, address=f"100.64.0.{self.n}")
        h["machines"].append(box)
        self.calls.append(("run_on_host", box))
        return box

    def release_host(self, host):
        self._write()
        h = self.hosts_made.get(host)
        self.calls.append(("release_host", host))
        if h is None or h["state"] == "released":
            return
        if any(not self.made[m]["deleted"] for m in h["machines"]):
            raise NotReady(f"host {host} still has a machine on it")
        if self.scrub:
            self.scrub -= 1
            raise NotReady(f"host {host} is being scrubbed")
        h["state"] = "released"

    now: datetime | None = None         # the time a host is allocated at, for the tests' clock

    # what the tests read
    def settle(self, seconds: float = 30) -> None:
        """Wait until no check started on a box is still running: each box with an `out/job` has its `done`."""
        began = time.monotonic()
        while time.monotonic() - began < seconds:
            if all((v["dir"] / "out" / "job" / "done").is_file() for v in self.made.values()
                   if not v["deleted"] and (v["dir"] / "out" / "job").is_dir()):
                return
            time.sleep(0.05)
        raise AssertionError("a check on a box did not finish")

    def up(self) -> list[str]:
        return [b for b, v in self.made.items() if not v["deleted"]]

    def running(self) -> list[str]:
        return [b for b, v in self.made.items() if not v["deleted"] and not v["stopped"]]

    def docker_log(self, box: str) -> list[list[str]]:
        p = self.root / f"{box}.docker.log"
        return [json.loads(line) for line in p.read_text().splitlines()] if p.is_file() else []
