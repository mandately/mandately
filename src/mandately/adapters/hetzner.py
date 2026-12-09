# SPDX-License-Identifier: Apache-2.0
"""Test boxes on Hetzner Cloud: each box is a server in the team's project, made, listed and deleted through Hetzner's
API (https://docs.hetzner.cloud), and reached over SSH (machines.MachineCloud). STK-3010, from the control plane's
`tools/testbox.sh`.

Connection (`.mandately/connections.yml`, section `cloud`, kind `hetzner`; these keys beside the core's):
    writes      false unless it says true; true lets Mandately make and delete servers
    type        the server type, or a list of them tried in order while Hetzner has none free; cx33 by default
    location    the location, or a list of them, tried in order for each type; hel1 by default
    image       the image; ubuntu-24.04 by default
    firewall    the id of a firewall of yours to put each server behind: it must let the machine that runs the watch
                reach port 22
    network     the id of a private network of yours to put each server in, for `address: private`
    address     `public` (the default: each server gets a public IPv4 address, and no IPv6) or `private` (no public
                address: SSH goes to its address in `network`, so the watch runs inside that network)
The token is HCLOUD_TOKEN, a read and write API token of the project, on the machine and never in the repository.

What it reads and writes:
    make        POST /servers, the type and location candidates in order: only `resource_unavailable` (Hetzner has no
                such server free there) moves on to the next. The server gets Mandately's box key as an SSH key of the
                project (GET /ssh_keys by fingerprint, else POST /ssh_keys once), so Hetzner emails no root password
    machine     GET /servers/{id}; `running` is RUNNING, `stopping` STOPPING, `off` STOPPED, `deleting` GONE, every
                other status STARTING
    machines    GET /servers with a label selector, page by page
    stop        POST /servers/{id}/actions/shutdown: the operating system shuts down, and the server and its disk stay.
                Hetzner bills a server that is off in full, so stopping a person's own box by its hours saves nothing
                here; it saves on AWS and Azure
    start       POST /servers/{id}/actions/poweron
    reset       POST /servers/{id}/actions/reset: a hard power cycle, as a person's `reset` on a down incident asks
                (core.incidents, STK-3347; the control plane's tools/prod_watch.py:197-202)
    find        the server an alerts entry's `server` names: GET /servers/{id} for an id, else GET /servers and the one
                whose public IPv4 address it is (tools/prod_watch.py:204-209 `server_of`)
    delete      DELETE /servers/{id}; a server Hetzner no longer has (404) counts as deleted
Labels are Hetzner labels, the cost tag and the `until` among them. An account limit (`resource_limit_exceeded`) or a
token that may not write (`forbidden`, `token_readonly`) raises NotAllowed.
"""
from __future__ import annotations

import base64
import binascii
import hashlib
import json
import os
from datetime import datetime
from typing import Mapping

from mandately.adapters.base import GONE, RUNNING, STARTING, STOPPED, STOPPING, Machine, NotAllowed, refuse, tags
from mandately.adapters import needs
from mandately.adapters.http import Client, HttpError, NotConnected, Transport
from mandately.adapters.machines import BOX_KEY, MachineCloud, Shell

ADAPTER = "HetznerCloud"
SETTINGS = ("writes", "type", "location", "image", "firewall", "network", "address")   # never a token
API = "https://api.hetzner.cloud/v1"
TOKEN = "HCLOUD_TOKEN"
NEEDS = (needs.Variable(TOKEN), BOX_KEY)        # adapters/needs.py
TYPE, LOCATION, IMAGE = "cx33", "hel1", "ubuntu-24.04"
NO_CAPACITY = "resource_unavailable"
REFUSED = ("forbidden", "unauthorized", "token_readonly", "resource_limit_exceeded")
MAX_PAGES = 50


def _words(v: object, what: str) -> list[str]:
    """A setting that is one word or a list of them."""
    items = v if isinstance(v, list) else [v]
    if not items or not all(isinstance(x, str) and x.strip() for x in items):
        raise NotConnected(f"hetzner: `cloud.{what}` is a name, or a list of names")
    return [x.strip() for x in items]


def _id(v: object, what: str) -> int | None:
    if v is None:
        return None
    if isinstance(v, bool) or not str(v).isdigit():
        raise NotConnected(f"hetzner: `cloud.{what}` is the number Hetzner gives it, such as 12345")
    return int(v)


def _error(e: HttpError) -> tuple[str, str]:
    """Hetzner's error code and message from a failed answer."""
    try:
        err = json.loads(e.body or b"{}").get("error") or {}
    except (ValueError, AttributeError):
        err = {}
    return str(err.get("code") or ""), str(err.get("message") or "")


def fingerprint(key: str) -> str:
    """An OpenSSH public key's MD5 fingerprint, as Hetzner lists it (aa:bb:...)."""
    try:
        blob = base64.b64decode(key.split()[1], validate=True)
    except (IndexError, binascii.Error) as e:
        raise ValueError("the box key is not an OpenSSH public key") from e
    digest = hashlib.md5(blob, usedforsecurity=False).digest()      # Hetzner's fingerprint of a public key
    return ":".join(f"{b:02x}" for b in digest)


class HetznerMachines:
    """base.Machines over a Hetzner Cloud project."""
    name = "hetzner"

    def __init__(self, writes: bool = False, type: str | list[str] = TYPE, location: str | list[str] = LOCATION,
                 image: str = IMAGE, firewall: int | str | None = None, network: int | str | None = None,
                 address: str = "public", token: str | None = None, transport: Transport | None = None,
                 env: Mapping[str, str] | None = None) -> None:
        env = os.environ if env is None else env
        if not isinstance(writes, bool):
            raise NotConnected("hetzner: `cloud.writes` is true or false")
        if address not in ("public", "private"):
            raise NotConnected("hetzner: `cloud.address` is public or private")
        self.writes, self.address = writes, address
        self.types, self.locations = _words(type, "type"), _words(location, "location")
        self.image = _words(image, "image")[0]
        self.firewall, self.network = _id(firewall, "firewall"), _id(network, "network")
        if address == "private" and self.network is None:
            raise NotConnected("hetzner: `cloud.address: private` needs `cloud.network`, the private network the "
                               "servers join and the watch reaches them in")
        token = token if token is not None else env.get(TOKEN)
        if not token:
            raise NotConnected(f"hetzner: no token. Set {TOKEN}, a read and write API token of the project your "
                               "test boxes or your server run in")
        self.http = Client(API, {"Authorization": f"Bearer {token}"}, transport)
        self._keys: dict[str, int] = {}

    # --- the contract --------------------------------------------------------------------------------------------
    def make(self, name: str, user_data: str, labels: Mapping[str, str], key: str) -> str:
        labels = tags(labels)
        refuse(self, "cloud")
        body = {"name": name, "image": self.image, "user_data": user_data, "labels": labels,
                "ssh_keys": [self._key(key)], "start_after_create": True,
                "public_net": {"enable_ipv4": self.address == "public", "enable_ipv6": False}}
        if self.firewall is not None:
            body["firewalls"] = [{"firewall": self.firewall}]
        if self.network is not None:
            body["networks"] = [self.network]
        tried = []
        for typ in self.types:
            for loc in self.locations:
                try:
                    made = self.http.send("POST", "/servers", {**body, "server_type": typ, "location": loc})
                except HttpError as e:
                    code, said = _error(e)
                    if code == NO_CAPACITY:
                        tried.append(f"{typ} in {loc}")
                        continue
                    if code in REFUSED or e.status in (401, 403):
                        raise NotAllowed("hetzner", f"servers ({code or e.status}: {said})") from e
                    raise
                return str(made["server"]["id"])
        raise RuntimeError(f"hetzner: no server free: {', '.join(tried)}")

    def machine(self, id: str) -> Machine | None:
        try:
            body = self.http.get(f"/servers/{int(id)}")
        except ValueError:
            return None
        except HttpError as e:
            if e.status == 404:
                return None
            raise
        return self._machine(body["server"])

    def machines(self, labels: Mapping[str, str]) -> list[Machine]:
        selector = ",".join(f"{k}=={v}" for k, v in sorted(labels.items()))
        out = [self._machine(s) for s in self._servers(selector)]
        mine = [m for m in out if m.state != GONE and all(m.labels.get(k) == v for k, v in labels.items())]
        return sorted(mine, key=lambda m: m.created)

    def stop(self, id: str) -> None:
        self._action(id, "shutdown")

    def start(self, id: str) -> None:
        self._action(id, "poweron")

    def reset(self, id: str) -> None:
        """A hard power cycle of the server, running or not: what a person's `reset` on a down incident asks."""
        self._action(id, "reset")

    def find(self, ref: str) -> Machine | None:
        """The server `ref` names: its id, or its public IPv4 address; None when the project has no such server."""
        ref = str(ref).strip()
        if ref.isdigit():
            return self.machine(ref)
        for s in self._servers():
            if ((s.get("public_net") or {}).get("ipv4") or {}).get("ip") == ref:
                return self._machine(s)
        return None

    def delete(self, id: str) -> None:
        refuse(self, "cloud")
        try:
            self.http.request(self.http.url(f"/servers/{int(id)}"), "DELETE")
        except ValueError:
            return
        except HttpError as e:
            if e.status == 404:
                return
            code, said = _error(e)
            if code in REFUSED or e.status in (401, 403):
                raise NotAllowed("hetzner", f"servers ({code or e.status}: {said})") from e
            raise

    # --- the parts -----------------------------------------------------------------------------------------------
    def _servers(self, selector: str = "") -> list[dict]:
        """Every server of the project Hetzner lists, with `selector` its label selector, page by page."""
        out, page = [], 1
        for _ in range(MAX_PAGES):
            body = self.http.get("/servers", {"label_selector": selector or None, "page": page, "per_page": 50}) or {}
            out += list(body.get("servers") or [])
            page = ((body.get("meta") or {}).get("pagination") or {}).get("next_page")
            if not page:
                return out
        raise RuntimeError(f"hetzner: the server list ran past {MAX_PAGES} pages")

    def _action(self, id: str, action: str) -> None:
        refuse(self, "cloud")
        try:
            self.http.send("POST", f"/servers/{int(id)}/actions/{action}", {}, idempotent=True)
        except HttpError as e:
            code, said = _error(e)
            if code in REFUSED or e.status in (401, 403):
                raise NotAllowed("hetzner", f"servers ({code or e.status}: {said})") from e
            raise

    def _machine(self, s: dict) -> Machine:
        status = s.get("status")
        if self.address == "public":
            address = ((s.get("public_net") or {}).get("ipv4") or {}).get("ip")
        else:
            address = next((n.get("ip") for n in s.get("private_net") or [] if n.get("network") == self.network), None)
        return Machine(id=str(s["id"]), name=str(s.get("name") or ""), labels=dict(s.get("labels") or {}),
                       created=datetime.fromisoformat(str(s["created"]).replace("Z", "+00:00")),
                       state={"running": RUNNING, "stopping": STOPPING, "off": STOPPED, "deleting": GONE}.get(
                           str(status), STARTING),
                       address=address or None)

    def _key(self, key: str) -> int:
        """The id of the project's SSH key holding `key`, added once."""
        fp = fingerprint(key)
        if fp not in self._keys:
            found = (self.http.get("/ssh_keys", {"fingerprint": fp}) or {}).get("ssh_keys") or []
            if found:
                self._keys[fp] = int(found[0]["id"])
            else:
                made = self.http.send("POST", "/ssh_keys", {"name": "mandately-" + fp.replace(":", "")[:12],
                                                            "public_key": key, "labels": {"mandately": "box-key"}})
                self._keys[fp] = int(made["ssh_key"]["id"])
        return self._keys[fp]


class HetznerCloud(MachineCloud):
    """The `cloud` connection of kind `hetzner`: test boxes as servers in a Hetzner Cloud project."""

    def __init__(self, writes: bool = False, type: str | list[str] = TYPE, location: str | list[str] = LOCATION,
                 image: str = IMAGE, firewall: int | str | None = None, network: int | str | None = None,
                 address: str = "public", token: str | None = None, transport: Transport | None = None,
                 env: Mapping[str, str] | None = None, shell: Shell | None = None,
                 public_key: str | None = None, clock=None) -> None:
        super().__init__(HetznerMachines(writes, type, location, image, firewall, network, address, token, transport,
                                         env), shell, public_key, env, clock)
