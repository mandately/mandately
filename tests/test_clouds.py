"""The cloud adapters (STK-3010): test boxes on Hetzner, AWS and Azure through one contract (base.Machines), made a
cloud by machines.MachineCloud, which reaches each box over SSH.

No test touches a cloud or the network. Each provider is a stand-in that answers in the shapes its API reference
documents (Hetzner Cloud API, EC2 API version 2016-11-15, Azure Resource Manager compute 2024-07-01 and the Microsoft
identity platform's token endpoint); the contents are made up. `ssh` is a stand-in too, first on the PATH: each box is
a folder on this machine, its user data run there at the first call, and every command run there in bash, so the real
SSH wrapper, user data and scripts run as they would on a box.
"""
from __future__ import annotations

import base64
import json
import subprocess
import sys
import time
import urllib.parse
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from fake_cloud import DOCKER, FakeCloud
from mandately.adapters import aws, azure, hetzner, machines
from mandately.adapters.base import (COST, GONE, KEEP, RUNNING, STOPPED, UNTIL, BoxLost, Cloud, Machines, NotAllowed,
                                     NotReady, WritesOff, stamp, tags, until_of)
from mandately.adapters.conformance import CHECK_KEY, CHECK_LABELS, check_cloud, check_machines
from mandately.adapters.http import NotConnected
from mandately.core import boxes, minter
from test_minter import T0, World, mins, pol, world  # noqa: F401 - `pol` is the Minter tests' policy fixture

ROOT = Path(__file__).resolve().parents[1]
NOW = datetime(2026, 12, 7, 9, 0, tzinfo=timezone.utc)

SSH = r'''#!{python}
"""A stand-in for ssh: `root@<address>` is the folder $FAKE_HOSTS/<address>, its user data run there first."""
import json, os, subprocess, sys
args, i, null = sys.argv[1:], 0, False
while args[i].startswith("-"):
    if args[i] == "-n":
        null, i = True, i + 1
    else:
        i += 2
address, command = args[i].split("@", 1)[1], args[i + 1]
hosts = os.environ["FAKE_HOSTS"]
with open(os.path.join(hosts, "ssh.log"), "a") as f:
    f.write(json.dumps(args) + "\n")
home, booting = os.path.join(hosts, address), os.path.join(hosts, address + ".booting")
if not os.path.isfile(home + ".user_data"):
    print("ssh: connect to host %s port 22: Connection refused" % address, file=sys.stderr)
    sys.exit(255)
if os.path.isfile(booting):
    left = int(open(booting).read() or 0)
    if left > 0:
        open(booting, "w").write(str(left - 1))
        print("ssh: connect to host %s port 22: Connection refused" % address, file=sys.stderr)
        sys.exit(255)
if not os.path.isdir(home):
    os.makedirs(home)
    subprocess.run(["bash", home + ".user_data"], env={**os.environ, "MANDATELY_HOME": home},
                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
p = subprocess.run(["bash", "-c", command], cwd=home, env={**os.environ, "HOME": home},
                   stdin=subprocess.DEVNULL if null else None)
sys.exit(p.returncode)
'''


class Hosts:
    """The boxes' folders, and the stand-ins for `ssh` and `docker` first on the PATH."""

    def __init__(self, root: Path, monkeypatch) -> None:
        self.root = root
        root.mkdir(parents=True, exist_ok=True)
        (root / "bin").mkdir(exist_ok=True)
        for name, text in (("ssh", SSH), ("docker", DOCKER)):
            (root / "bin" / name).write_text(text.replace("{python}", sys.executable))
            (root / "bin" / name).chmod(0o755)
        (root / "behaviour.json").write_text("{}")
        key = root / "box_key"
        key.write_text("not a real private key\n")
        key.with_name("box_key.pub").write_text(CHECK_KEY + "\n")
        self.key = key
        monkeypatch.setenv("PATH", f"{root / 'bin'}:{__import__('os').environ['PATH']}")
        monkeypatch.setenv("FAKE_HOSTS", str(root))
        monkeypatch.setenv("FAKE_BEHAVIOUR", str(root / "behaviour.json"))
        monkeypatch.setenv("FAKE_LOG", str(root / "docker.log"))
        self.n = 0

    def boot(self, user_data: str) -> str:
        """A new box's address; its user data waits for its first SSH call."""
        self.n += 1
        address = f"203.0.113.{self.n}"
        (self.root / f"{address}.user_data").write_text(user_data)
        return address

    def gone(self, address: str) -> None:
        (self.root / f"{address}.user_data").unlink(missing_ok=True)

    def settle(self, seconds: float = 30) -> None:
        """Wait until each check started on a box has its `done`."""
        began = time.monotonic()
        while time.monotonic() - began < seconds:
            jobs = [d for d in self.root.glob("*/mandately/work/out/job") if d.is_dir()]
            if all((d / "done").is_file() for d in jobs):
                return
            time.sleep(0.05)
        raise AssertionError("a check on a box did not finish")

    def ssh_log(self) -> list[list[str]]:
        p = self.root / "ssh.log"
        return [json.loads(line) for line in p.read_text().splitlines()] if p.is_file() else []


def answer(status: int, body: object, headers: dict | None = None) -> tuple[int, dict, bytes]:
    raw = body if isinstance(body, bytes) else json.dumps(body).encode() if body is not None else b""
    return status, {"content-type": "application/json", **(headers or {})}, raw


# --- Hetzner: the API's shapes (https://docs.hetzner.cloud/reference/cloud) ------------------------------------------
class HetznerAPI:
    """Hetzner Cloud's /v1 for servers and SSH keys, in memory."""

    def __init__(self, hosts: Hosts) -> None:
        self.hosts, self.servers, self.keys, self.calls = hosts, {}, {}, []
        self.unavailable: set[str] = set()      # server types with none free
        self.limit = False                      # the account's server limit is reached
        self.n = 41

    def __call__(self, method, url, headers, body):
        u = urllib.parse.urlsplit(url)
        assert u.netloc == "api.hetzner.cloud" and headers["Authorization"] == "Bearer hc_token"
        q = dict(urllib.parse.parse_qsl(u.query))
        path, data = u.path.removeprefix("/v1"), json.loads(body) if body else None
        self.calls.append((method, path))
        if path == "/ssh_keys" and method == "GET":
            return answer(200, {"ssh_keys": [k for k in self.keys.values() if k["fingerprint"] == q.get("fingerprint")],
                                "meta": {"pagination": {"page": 1, "per_page": 25, "previous_page": None,
                                                        "next_page": None, "last_page": 1, "total_entries": 1}}})
        if path == "/ssh_keys" and method == "POST":
            key = {"id": 2323, "name": data["name"], "fingerprint": hetzner.fingerprint(data["public_key"]),
                   "public_key": data["public_key"], "labels": data["labels"], "created": "2026-12-07T09:00:00+00:00"}
            self.keys[key["id"]] = key
            return answer(201, {"ssh_key": key})
        if path == "/servers" and method == "POST":
            return self._create(data)
        if path == "/servers" and method == "GET":
            want = dict(p.split("==", 1) for p in (q.get("label_selector") or "").split(",") if p)
            listed = [s for s in self.servers.values() if all(s["labels"].get(k) == v for k, v in want.items())]
            return answer(200, {"servers": listed, "meta": {"pagination": {
                "page": 1, "per_page": 50, "previous_page": None, "next_page": None, "last_page": 1,
                "total_entries": len(listed)}}})
        if "/actions/" in path:
            return self._action(method, path)
        sid = int(path.rsplit("/", 1)[-1])
        if sid not in self.servers:
            return answer(404, {"error": {"code": "not_found", "message": "server with ID '%d' not found" % sid,
                                          "details": None}})
        if method == "GET":
            return answer(200, {"server": self.servers[sid]})
        server = self.servers.pop(sid)
        self.hosts.gone(server["public_net"]["ipv4"]["ip"])
        return answer(200, {"action": {"id": 13, "command": "delete_server", "status": "running", "progress": 0,
                                       "started": "2026-12-07T09:00:00+00:00", "finished": None,
                                       "resources": [{"id": sid, "type": "server"}], "error": None}})

    def _action(self, method, path):
        assert method == "POST"
        sid, action = path.removeprefix("/servers/").split("/actions/")
        server = self.servers.get(int(sid))
        if server is None:
            return answer(404, {"error": {"code": "not_found", "message": "server not found", "details": None}})
        assert action in ("shutdown", "poweron")
        server["status"] = "off" if action == "shutdown" else "running"
        return answer(201, {"action": {"id": 14, "command": f"{action}_server", "status": "running", "progress": 0,
                                       "started": "2026-12-07T09:00:00+00:00", "finished": None,
                                       "resources": [{"id": int(sid), "type": "server"}], "error": None}})

    def _create(self, data):
        if self.limit:
            return answer(403, {"error": {"code": "resource_limit_exceeded", "message": "server limit exceeded",
                                          "details": {"limits": [{"name": "server_limit"}]}}})
        if data["server_type"] in self.unavailable:
            return answer(412, {"error": {"code": "resource_unavailable", "message": "server type %s unavailable in "
                                          "%s" % (data["server_type"], data["location"]), "details": None}})
        assert data["ssh_keys"] == [2323] and data["public_net"] == {"enable_ipv4": True, "enable_ipv6": False}
        self.n += 1
        address = self.hosts.boot(data["user_data"])
        server = {"id": self.n, "name": data["name"], "status": "running", "created": "2026-12-07T09:00:00+00:00",
                  "public_net": {"ipv4": {"id": 4711, "ip": address, "blocked": False, "dns_ptr": "static.example"},
                                 "ipv6": None, "floating_ips": [], "firewalls": []},
                  "private_net": [], "server_type": {"id": 1, "name": data["server_type"], "cores": 4},
                  "datacenter": {"id": 1, "name": data["location"] + "-dc14",
                                 "location": {"id": 1, "name": data["location"]}},
                  "image": {"id": 1, "type": "system", "name": data["image"]}, "labels": data["labels"],
                  "protection": {"delete": False, "rebuild": False}}
        self.servers[self.n] = server
        return answer(201, {"server": server, "action": {"id": 1, "command": "create_server", "status": "running"},
                            "next_actions": [], "root_password": None})


def hetzner_cloud(hosts: Hosts, writes: bool = True, api: HetznerAPI | None = None, **kw):
    api = api or HetznerAPI(hosts)
    cloud = hetzner.HetznerCloud(writes=writes, transport=api, env={"HCLOUD_TOKEN": "hc_token",
                                                                    "MANDATELY_BOX_KEY": str(hosts.key)}, **kw)
    return cloud, api


# --- AWS: EC2's query API (https://docs.aws.amazon.com/AWSEC2/latest/APIReference/) --------------------------------
EC2_NS = "http://ec2.amazonaws.com/doc/2016-11-15/"


def _xml(action: str, inner: str) -> bytes:
    return (f'<?xml version="1.0" encoding="UTF-8"?>\n<{action}Response xmlns="{EC2_NS}">'
            f"<requestId>59dbff89-35bd-4eac-99ed-be587EXAMPLE</requestId>{inner}</{action}Response>").encode()


def _ec2_error(code: str, message: str, status: int = 400):
    return status, {"content-type": "text/xml"}, (
        f'<?xml version="1.0" encoding="UTF-8"?>\n<Response><Errors><Error><Code>{code}</Code><Message>{message}'
        "</Message></Error></Errors><RequestID>ea966190-f9aa-478e-9ede-example</RequestID></Response>").encode()


class EC2:
    """EC2 in eu-central-1, in memory: images, and instances run, described and terminated."""

    def __init__(self, hosts: Hosts) -> None:
        self.hosts, self.instances, self.tokens, self.calls = hosts, {}, {}, []
        self.unavailable: set[str] = set()      # instance types EC2 has no capacity for
        self.limit = False
        self.drop = 0                           # RunInstances that make the instance and then answer 503
        self.n = 0
        self.image = "ami-0new"                 # the image RunInstances expects
        self.own: list[tuple[str, str, dict, int]] = []     # the account's own images: id, made, tags, disk GB

    def __call__(self, method, url, headers, body):
        assert method == "POST" and url == "https://ec2.eu-central-1.amazonaws.com/"
        auth = headers["Authorization"]
        assert auth.startswith("AWS4-HMAC-SHA256 Credential=AKIDEXAMPLE/") and "/eu-central-1/ec2/aws4_request" in auth
        assert "SignedHeaders=content-type;host;x-amz-date," in auth and headers["X-Amz-Date"].endswith("Z")
        p = {k: v[0] for k, v in urllib.parse.parse_qs(body.decode()).items()}
        assert p.pop("Version") == "2016-11-15"
        action = p.pop("Action")
        self.calls.append(action)
        return getattr(self, action)(p)

    def DescribeImages(self, p):
        if p.get("Owner.1") == "self":
            filters, n = [], 1
            while f"Filter.{n}.Name" in p:
                filters.append((p[f"Filter.{n}.Name"], p[f"Filter.{n}.Value.1"]))
                n += 1
            assert ("state", "available") in filters and len(p) == 1 + 2 * len(filters)

            def carries(tags):
                return all(tags.get(v) is not None if k == "tag-key" else tags.get(k.removeprefix("tag:")) == v
                           for k, v in filters if k != "state")
            items = "".join(f"<item><imageId>{i}</imageId><imageState>available</imageState><creationDate>{d}"
                            "</creationDate><rootDeviceName>/dev/sda1</rootDeviceName><blockDeviceMapping><item>"
                            f"<deviceName>/dev/sda1</deviceName><ebs><volumeSize>{gb}</volumeSize></ebs></item>"
                            "</blockDeviceMapping></item>" for i, d, tags, gb in self.own if carries(tags))
            return 200, {}, _xml("DescribeImages", f"<imagesSet>{items}</imagesSet>")
        assert p == {"Owner.1": aws.CANONICAL, "Filter.1.Name": "name", "Filter.1.Value.1": aws.UBUNTU,
                     "Filter.2.Name": "state", "Filter.2.Value.1": "available"}
        items = "".join(f"<item><imageId>{i}</imageId><imageState>available</imageState><creationDate>{d}"
                        "</creationDate><rootDeviceName>/dev/sda1</rootDeviceName></item>"
                        for i, d in (("ami-0old", "2026-10-01T00:00:00.000Z"), ("ami-0new", "2026-11-20T00:00:00.000Z")))
        return 200, {}, _xml("DescribeImages", f"<imagesSet>{items}</imagesSet>")

    def RunInstances(self, p):
        if p["ClientToken"] in self.tokens:
            return 200, {}, self._run_answer(self.instances[self.tokens[p["ClientToken"]]])
        if self.limit:
            return _ec2_error("VcpuLimitExceeded", "You have requested more vCPU capacity than your current vCPU "
                                                   "limit allows")
        if p["InstanceType"] in self.unavailable:
            return _ec2_error("InsufficientInstanceCapacity", "We currently do not have sufficient capacity")
        kept = any(p.get(f"TagSpecification.1.Tag.{n}.Key") == KEEP and p.get(f"TagSpecification.1.Tag.{n}.Value") ==
                   "true" for n in range(1, 20))
        assert (p["ImageId"], p["MetadataOptions.HttpTokens"], p["InstanceInitiatedShutdownBehavior"]) == \
            (self.image, "required", "stop" if kept else "terminate")
        assert p["BlockDeviceMapping.1.DeviceName"] == "/dev/sda1" and \
            p["BlockDeviceMapping.1.Ebs.DeleteOnTermination"] == "true"
        n, out = 1, {}
        while f"TagSpecification.1.Tag.{n}.Key" in p:
            out[p[f"TagSpecification.1.Tag.{n}.Key"]] = p[f"TagSpecification.1.Tag.{n}.Value"]
            n += 1
        assert p["TagSpecification.2.ResourceType"] == "volume"
        self.n += 1
        iid = f"i-0{self.n:016x}"
        self.instances[iid] = {"id": iid, "type": p["InstanceType"], "state": "running", "tags": out,
                               "ip": self.hosts.boot(base64.b64decode(p["UserData"]).decode()),
                               "shutdown": p["InstanceInitiatedShutdownBehavior"],
                               "disk": p["BlockDeviceMapping.1.Ebs.VolumeSize"]}
        self.tokens[p["ClientToken"]] = iid
        if self.drop:
            self.drop -= 1
            return _ec2_error("InternalError", "An internal error has occurred", 503)
        return 200, {}, self._run_answer(self.instances[iid])

    def _item(self, i):
        tagset = "".join(f"<item><key>{k}</key><value>{v}</value></item>" for k, v in i["tags"].items())
        code = {"pending": 0, "running": 16, "shutting-down": 32, "terminated": 48, "stopping": 64,
                "stopped": 80}[i["state"]]
        ip = f"<ipAddress>{i['ip']}</ipAddress>" if i["state"] == "running" else ""
        return (f"<item><instanceId>{i['id']}</instanceId><imageId>ami-0new</imageId><instanceState><code>{code}"
                f"</code><name>{i['state']}</name></instanceState><instanceType>{i['type']}</instanceType>"
                f"<launchTime>2026-12-07T09:00:00.000Z</launchTime><privateIpAddress>10.0.0.9</privateIpAddress>"
                f"{ip}<tagSet>{tagset}</tagSet></item>")

    def _run_answer(self, i):
        return _xml("RunInstances", f"<reservationId>r-1</reservationId><ownerId>111122223333</ownerId>"
                                    f"<instancesSet>{self._item(i)}</instancesSet>")

    def DescribeInstances(self, p):
        if "InstanceId.1" in p:
            if p["InstanceId.1"] not in self.instances:
                return _ec2_error("InvalidInstanceID.NotFound", f"The instance ID '{p['InstanceId.1']}' does not exist")
            found = [self.instances[p["InstanceId.1"]]]
        else:
            states = [v for k, v in p.items() if k.startswith("Filter.1.Value.")]
            assert p["Filter.1.Name"] == "instance-state-name" and "terminated" not in states
            want = {p[k].removeprefix("tag:"): p[k.replace("Name", "Value.1")] for k in p
                    if k.endswith(".Name") and p[k].startswith("tag:")}
            found = [i for i in self.instances.values() if i["state"] in states
                     and all(i["tags"].get(k) == v for k, v in want.items())]
        items = "".join(f"<item><reservationId>r-1</reservationId><instancesSet>{self._item(i)}</instancesSet></item>"
                        for i in found)
        return 200, {}, _xml("DescribeInstances", f"<reservationSet>{items}</reservationSet>")

    def StopInstances(self, p):
        return self._power(p, "running", "stopped", "StopInstances", 80)

    def StartInstances(self, p):
        return self._power(p, "stopped", "running", "StartInstances", 0)

    def _power(self, p, was, now, action, code):
        i = self.instances.get(p["InstanceId.1"])
        if i is None:
            return _ec2_error("InvalidInstanceID.NotFound", f"The instance ID '{p['InstanceId.1']}' does not exist")
        if i["state"] != was:
            return _ec2_error("IncorrectInstanceState", f"The instance '{i['id']}' is not in a state from which it "
                                                        f"can be {'stopped' if now == 'stopped' else 'started'}.")
        i["state"] = now
        return 200, {}, _xml(action, f"<instancesSet><item><instanceId>{i['id']}</instanceId><currentState><code>"
                                     f"{code}</code><name>{now}</name></currentState><previousState><code>16</code>"
                                     f"<name>{was}</name></previousState></item></instancesSet>")

    def TerminateInstances(self, p):
        i = self.instances.get(p["InstanceId.1"])
        if i is None:
            return _ec2_error("InvalidInstanceID.NotFound", f"The instance ID '{p['InstanceId.1']}' does not exist")
        before, i["state"] = i["state"], "terminated"
        self.hosts.gone(i["ip"])
        return 200, {}, _xml("TerminateInstances", f"<instancesSet><item><instanceId>{i['id']}</instanceId>"
                                                   f"<currentState><code>32</code><name>shutting-down</name>"
                                                   f"</currentState><previousState><code>16</code><name>{before}"
                                                   "</name></previousState></item></instancesSet>")


AWS_ENV = {"AWS_ACCESS_KEY_ID": "AKIDEXAMPLE", "AWS_SECRET_ACCESS_KEY": "wJalrXUtnFEMI/K7MDENG+bPxRfiCYEXAMPLEKEY"}


def aws_cloud(hosts: Hosts, writes: bool = True, api: EC2 | None = None, **kw):
    api = api or EC2(hosts)
    cloud = aws.AwsCloud(writes=writes, region="eu-central-1", transport=api,
                         env={**AWS_ENV, "MANDATELY_BOX_KEY": str(hosts.key)}, **kw)
    return cloud, api


# --- Azure: Resource Manager and the identity platform's token endpoint ---------------------------------------------
SUB, GROUP = "00000000-0000-0000-0000-00000000c0de", "mandately-boxes"
SUBNET = f"/subscriptions/{SUB}/resourceGroups/net/providers/Microsoft.Network/virtualNetworks/boxes/subnets/default"
AZURE_ENV = {"AZURE_TENANT_ID": "tenant-1", "AZURE_CLIENT_ID": "client-1", "AZURE_CLIENT_SECRET": "s3cret"}


class ARM:
    """Azure Resource Manager for one resource group's virtual machines, network interfaces and public addresses, and
    the token endpoint. Like Azure, it names the interface and address it makes from a machine's configurations itself
    (`nic-0001`, `pip-0001`), never by the configurations' names, so an adapter that guesses a name finds nothing."""

    def __init__(self, hosts: Hosts) -> None:
        self.hosts, self.vms, self.calls, self.tokens = hosts, {}, [], 0
        self.network: dict[str, dict] = {}      # "/Microsoft.Network/<type>/<name>": the resource
        self.made = 0
        self.unavailable: set[str] = set()      # sizes with none free
        self.limit = False

    def __call__(self, method, url, headers, body):
        u = urllib.parse.urlsplit(url)
        if u.netloc == "login.microsoftonline.com":
            form = dict(urllib.parse.parse_qsl(body.decode()))
            assert u.path == "/tenant-1/oauth2/v2.0/token" and form == {
                "grant_type": "client_credentials", "client_id": "client-1", "client_secret": "s3cret",
                "scope": "https://management.azure.com/.default"}
            self.tokens += 1
            return answer(200, {"token_type": "Bearer", "expires_in": 3599, "ext_expires_in": 3599,
                                "access_token": f"eyJ0eXAi.token{self.tokens}"})
        assert u.netloc == "management.azure.com" and headers["Authorization"].startswith("Bearer eyJ0eXAi.token")
        q = dict(urllib.parse.parse_qsl(u.query))
        group = f"/subscriptions/{SUB}/resourceGroups/{GROUP}/providers"
        assert u.path.startswith(group), u.path
        path = u.path.removeprefix(group)
        self.calls.append((method, path))
        if path.startswith("/Microsoft.Network/"):
            assert q["api-version"] == azure.NETWORK and method == "GET"
            if path not in self.network:
                return self._missing(*path.removeprefix("/").rsplit("/", 1))
            return answer(200, self.network[path])
        assert q["api-version"] == azure.COMPUTE
        if path == "/Microsoft.Compute/virtualMachines":
            return answer(200, {"value": [self._vm(v, q.get("$expand") == "instanceView") for v in self.vms.values()]})
        if method == "POST":
            name, action = path.removeprefix("/Microsoft.Compute/virtualMachines/").split("/")
            if name not in self.vms:
                return self._missing("Microsoft.Compute/virtualMachines", name)
            assert action in ("deallocate", "start")
            self.vms[name]["power"] = "deallocated" if action == "deallocate" else "running"
            return answer(202, None, {"location": "https://management.azure.com/operations/2"})
        name = path.rsplit("/", 1)[-1]
        if method == "PUT":
            return self._put(name, json.loads(body))
        if name not in self.vms:
            return self._missing("Microsoft.Compute/virtualMachines", name)
        if method == "GET":
            return answer(200, self._vm(self.vms[name], q.get("$expand") == "instanceView"))
        vm = self.vms.pop(name)
        for made in vm["network"]:          # deleteOption: Delete
            self.network.pop(made, None)
        self.hosts.gone(vm["ip"])
        return answer(202, None, {"location": "https://management.azure.com/operations/1"})

    def _missing(self, kind, name):
        return answer(404, {"error": {"code": "ResourceNotFound", "message": f"The Resource '{kind}/{name}' under "
                                                                             f"resource group '{GROUP}' was not found."}})

    def _put(self, name, body):
        props = body["properties"]
        if self.limit:
            return answer(409, {"error": {"code": "OperationNotAllowed", "message": "Operation could not be completed "
                                          "as it results in exceeding approved standardDASv5Family Cores quota."}})
        if props["hardwareProfile"]["vmSize"] in self.unavailable:
            return answer(409, {"error": {"code": "SkuNotAvailable", "message": "The requested VM size is currently "
                                          "not available in location 'westeurope'."}})
        nic = props["networkProfile"]["networkInterfaceConfigurations"][0]
        assert props["storageProfile"]["osDisk"]["deleteOption"] == "Delete" == nic["properties"]["deleteOption"]
        ipc = nic["properties"]["ipConfigurations"][0]["properties"]
        public = ipc.get("publicIPAddressConfiguration")
        assert ipc["subnet"]["id"] == SUBNET and (public is None or public["properties"]["deleteOption"] == "Delete")
        assert props["osProfile"]["linuxConfiguration"]["ssh"]["publicKeys"][0]["keyData"] == CHECK_KEY
        user_data = base64.b64decode(props["osProfile"]["customData"]).decode()
        ip = self.hosts.boot(user_data)
        self.made += 1
        nic_path, pip_path = (f"/Microsoft.Network/{kind}/{prefix}-{self.made:04d}"
                              for kind, prefix in (("networkInterfaces", "nic"), ("publicIPAddresses", "pip")))
        config = {"privateIPAddress": ip if public is None else f"10.0.0.{3 + self.made}",
                  "privateIPAllocationMethod": "Dynamic", "subnet": {"id": SUBNET}}
        if public is not None:
            config["publicIPAddress"] = {"id": self._id(pip_path)}
            self.network[pip_path] = {"name": pip_path.rsplit("/", 1)[-1], "id": self._id(pip_path), "properties": {
                "provisioningState": "Succeeded", "ipAddress": ip, "publicIPAllocationMethod": "Static"}}
        self.network[nic_path] = {"name": nic_path.rsplit("/", 1)[-1], "id": self._id(nic_path), "properties": {
            "provisioningState": "Succeeded", "primary": True,
            "ipConfigurations": [{"name": "ip", "properties": config}]}}
        self.vms[name] = {"name": name, "tags": body["tags"], "size": props["hardwareProfile"]["vmSize"], "ip": ip,
                          "network": [nic_path, pip_path] if public is not None else [nic_path],
                          "created": "2026-12-07T09:00:00.1234567+00:00", "power": "running"}
        return answer(201, self._vm(self.vms[name], False, "Creating"), {"azure-asyncoperation": "https://x/op"})

    def _vm(self, v, expand, state="Succeeded"):
        props = {"vmId": "6f8bd4f0-0000-0000-0000-" + v["name"][-12:].rjust(12, "0"),
                 "hardwareProfile": {"vmSize": v["size"]}, "provisioningState": state, "timeCreated": v["created"],
                 "networkProfile": {"networkInterfaces": [
                     {"id": self._id(v["network"][0]), "properties": {"primary": True, "deleteOption": "Delete"}}]}}
        if expand:
            props["instanceView"] = {"statuses": [
                {"code": "ProvisioningState/succeeded", "level": "Info", "displayStatus": "Provisioning succeeded"},
                {"code": f"PowerState/{v['power']}", "level": "Info", "displayStatus": f"VM {v['power']}"}]}
        return {"name": v["name"], "id": self._id(f"/Microsoft.Compute/virtualMachines/{v['name']}"),
                "type": "Microsoft.Compute/virtualMachines", "location": "westeurope", "tags": v["tags"],
                "properties": props}

    @staticmethod
    def _id(path):
        return f"/subscriptions/{SUB}/resourceGroups/{GROUP}/providers{path}"


def azure_cloud(hosts: Hosts, writes: bool = True, api: ARM | None = None, **kw):
    api = api or ARM(hosts)
    cloud = azure.AzureCloud(writes=writes, subscription=SUB, resource_group=GROUP, location="westeurope",
                             subnet=SUBNET, transport=api, env={**AZURE_ENV, "MANDATELY_BOX_KEY": str(hosts.key)}, **kw)
    return cloud, api


CLOUDS = {"hetzner": hetzner_cloud, "aws": aws_cloud, "azure": azure_cloud}


@pytest.fixture
def hosts(tmp_path, monkeypatch) -> Hosts:
    return Hosts(tmp_path / "hosts", monkeypatch)


# --- the contract --------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("kind", CLOUDS)
def test_each_clouds_machines_conform(hosts, kind):
    api = None

    def make(writes):
        nonlocal api
        cloud, api = CLOUDS[kind](hosts, writes, api)
        return cloud.machines
    assert check_machines(make) == []


@pytest.mark.parametrize("kind", CLOUDS)
def test_each_cloud_conforms_as_the_minters_cloud_over_ssh(hosts, kind):
    api = None

    def make(writes):
        nonlocal api
        cloud, api = CLOUDS[kind](hosts, writes, api)
        return cloud
    assert check_cloud(make) == []
    commands = [a[-1] for a in hosts.ssh_log()]
    assert all(a[a.index("-i") + 1] == str(hosts.key) and "BatchMode=yes" in a and "StrictHostKeyChecking=accept-new"
               in a for a in hosts.ssh_log())
    assert commands[0] == machines.PROBE and any(c.startswith("cd mandately/work && exec timeout") for c in commands)


def test_ssh_reads_an_archive_in_a_file_as_it_sends_it_and_never_into_memory(tmp_path, monkeypatch):
    seen = {}

    def run(args, **kw):
        seen.update(kw)
        return subprocess.CompletedProcess(args, 0, b"")
    monkeypatch.setattr(machines.subprocess, "run", run)
    with (tmp_path / "files.tar").open("w+b") as f:
        machines.SSH(tmp_path / "key")("box-1", "203.0.113.1", "tar -x", f, 60)
        assert seen["stdin"] is f and "input" not in seen               # STK-3042 B33: ssh reads the file itself
    machines.SSH(tmp_path / "key")("box-1", "203.0.113.1", "tar -x", b"bytes", 60)
    assert seen["input"] == b"bytes"


def test_the_contract_and_a_label_every_cloud_takes():
    assert isinstance(hetzner.HetznerMachines(token="t"), Machines)
    assert stamp(datetime(2026, 12, 7, 11, 0, 5, 9, tzinfo=timezone.utc)) == "20261207T110005Z"
    assert until_of({UNTIL: "20261207T110005Z"}) == datetime(2026, 12, 7, 11, 0, 5, tzinfo=timezone.utc)
    assert until_of({UNTIL: "tomorrow"}) is None and until_of(None) is None
    assert tags(CHECK_LABELS) == CHECK_LABELS
    for bad, says in (({**CHECK_LABELS, "team": "Acme Labs"}, "not one every cloud takes"),
                      ({k: v for k, v in CHECK_LABELS.items() if k != COST}, "cost tag"),
                      ({**CHECK_LABELS, UNTIL: "2026-12-07T11:00:00+00:00"}, "until")):
        with pytest.raises(ValueError, match=says):
            tags(bad)


def test_the_user_data_lets_the_key_in_as_root_once_and_replaces_a_stub_line_for_it(tmp_path):
    home = tmp_path / "root"
    (home / ".ssh").mkdir(parents=True)
    body = CHECK_KEY.split()[1]
    (home / ".ssh" / "authorized_keys").write_text(
        f'no-pty,command="echo \'Please login as the user \\"mandately\\"\';exit 142" ssh-ed25519 {body} x\n'
        "ssh-ed25519 AAAAother person@laptop\n")
    import subprocess
    subprocess.run(["bash", "-c", machines.user_data("echo hi; pwd; exit 4", CHECK_KEY)], check=True,
                   env={"MANDATELY_HOME": str(home), "PATH": "/usr/bin:/bin"})
    assert (home / ".ssh" / "authorized_keys").read_text() == f"ssh-ed25519 AAAAother person@laptop\n{CHECK_KEY}\n"
    assert (home / "mandately" / "startup.exit").read_text() == "4\n"
    assert (home / "mandately" / "startup.out").read_text() == f"hi\n{home / 'mandately' / 'work'}\n"


# --- booting, and a box that is gone --------------------------------------------------------------------------------
def test_a_box_ssh_does_not_reach_yet_is_booting_and_one_that_never_answers_is_an_error(hosts):
    clock = [NOW]
    cloud, api = hetzner_cloud(hosts, clock=lambda: clock[0])
    box = cloud.create("mandately-a", "true", CHECK_LABELS)
    (hosts.root / "203.0.113.1.booting").write_text("2")
    for _ in range(2):
        with pytest.raises(NotReady):
            cloud.run(box, "true", 10)
    assert cloud.run(box, "echo up", 10).output == "up\n"
    (hosts.root / "203.0.113.1.booting").write_text("1")
    cloud._booted.clear()
    clock[0] = NOW + timedelta(seconds=machines.BOOT_SECONDS)       # past its boot time: no answer is an error now
    api.servers[int(box)]["created"] = NOW.isoformat()
    with pytest.raises(ConnectionError, match="did not answer over SSH"):
        cloud.run(box, "true", 10)
    cloud.delete(box)
    with pytest.raises(BoxLost):
        cloud.get(box, "repo", 10)


@pytest.mark.parametrize("kind", CLOUDS)
def test_each_cloud_finds_a_machine_by_its_id_or_its_name(hosts, kind):
    """A person's own machine, made in the cloud by hand (people.yml `boxes` `machine`): found by its id or its name,
    with its state and its address; None when the account has no such machine."""
    cloud, api = CLOUDS[kind](hosts)
    box = cloud.create("dev-box", "true", CHECK_LABELS)
    by_id, by_name = cloud.machine(box), cloud.machine("dev-box")
    assert by_id == by_name and (by_id["id"], by_id["name"]) == (box, "dev-box") and "address" in by_id
    assert cloud.machine("no-such-box") is None
    if kind == "aws":                                       # names are not unique on AWS: the id tells them apart
        cloud.create("dev-box", "true", CHECK_LABELS)
        with pytest.raises(ValueError, match="2 machines are named dev-box"):
            cloud.machine("dev-box")


def test_a_box_still_starting_in_its_cloud_is_not_ready(hosts):
    cloud, api = aws_cloud(hosts)
    box = cloud.create("mandately-a", "true", CHECK_LABELS)
    api.instances[box]["state"] = "pending"
    with pytest.raises(NotReady):
        cloud.put(box, b"", "repo")


def test_put_and_get_stay_inside_the_work_folder(hosts):
    cloud, _ = hetzner_cloud(hosts)
    box = cloud.create("mandately-a", "true", CHECK_LABELS)
    for bad in ("/etc", "../x", "a/../../b", ""):
        with pytest.raises(ValueError):
            cloud.get(box, bad, 10)


# --- each cloud's own rules -----------------------------------------------------------------------------------------
def test_hetzner_tries_the_next_type_and_location_while_none_is_free_and_an_account_limit_is_not_allowed(hosts):
    cloud, api = hetzner_cloud(hosts, type=["cx33", "cpx32"], location=["hel1", "fsn1"])
    api.unavailable = {"cx33"}
    box = cloud.create("mandately-a", "true", CHECK_LABELS)
    assert api.servers[int(box)]["server_type"]["name"] == "cpx32"
    assert api.servers[int(box)]["datacenter"]["location"]["name"] == "hel1"
    assert [c for c in api.calls if c == ("POST", "/servers")] == [("POST", "/servers")] * 3
    assert api.calls.count(("POST", "/ssh_keys")) == 1
    cloud.create("mandately-b", "true", CHECK_LABELS)
    assert api.calls.count(("POST", "/ssh_keys")) == 1 and api.calls.count(("GET", "/ssh_keys")) == 1
    api.unavailable = {"cx33", "cpx32"}
    with pytest.raises(RuntimeError, match="cx33 in hel1, cx33 in fsn1, cpx32 in hel1, cpx32 in fsn1"):
        cloud.create("mandately-c", "true", CHECK_LABELS)
    api.unavailable, api.limit = set(), True
    with pytest.raises(NotAllowed, match="resource_limit_exceeded"):
        cloud.create("mandately-d", "true", CHECK_LABELS)


def test_aws_tries_the_next_type_a_retry_makes_no_second_instance_and_a_vcpu_limit_is_not_allowed(hosts):
    cloud, api = aws_cloud(hosts, type=["m7a.xlarge", "m6a.2xlarge"])
    api.unavailable = {"m7a.xlarge"}
    box = cloud.create("mandately-a", "true", CHECK_LABELS)
    assert api.instances[box]["type"] == "m6a.2xlarge" and api.instances[box]["tags"]["Name"] == "mandately-a"
    api.drop = 1                                    # made, then no answer: the retry carries the same client token
    again = cloud.create("mandately-b", "true", CHECK_LABELS)
    assert len(api.instances) == 2 and again in api.instances and api.calls.count("DescribeImages") == 1
    api.limit = True
    with pytest.raises(NotAllowed, match="VcpuLimitExceeded"):
        cloud.create("mandately-c", "true", CHECK_LABELS)
    assert [m.name for m in cloud.machines.machines(CHECK_LABELS)] == ["mandately-a", "mandately-b"]
    cloud.delete(box)
    assert api.instances[box]["state"] == "terminated" and cloud.machines.machine(box).state == GONE


def test_aws_gives_a_persons_own_box_stop_on_shutdown_and_a_test_box_terminate(hosts):
    cloud, api = aws_cloud(hosts)
    kept, plain = (cloud.create(name, "true", labels) for name, labels in
                   (("mine", {**CHECK_LABELS, KEEP: "true"}), ("check", CHECK_LABELS)))
    assert (api.instances[kept]["shutdown"], api.instances[plain]["shutdown"]) == ("stop", "terminate")
    cloud.stop(kept)
    assert api.calls[-1] == "StopInstances" and cloud.machines.machine(kept).state == STOPPED
    calls = len(api.calls)
    cloud.stop(kept)                                    # stopped already: read, never asked again
    assert api.calls[calls:] == ["DescribeInstances"]


def test_each_boxs_host_key_is_kept_in_mandately_box_hosts_when_it_names_a_folder_else_beside_the_key(tmp_path):
    """STK-3042 B31: in the stack the box key is mounted read-only, so the host keys go in the state volume."""
    key = tmp_path / "keys" / "box"
    key.parent.mkdir()
    key.write_text("private")
    key.with_name("box.pub").write_text("ssh-ed25519 AAAA mandately-boxes")

    class Nothing:
        name, writes = "none", False
    hosts = tmp_path / "state" / "box-hosts"
    kept = machines.MachineCloud(Nothing(), env={"MANDATELY_BOX_KEY": str(key), "MANDATELY_BOX_HOSTS": str(hosts)})
    assert kept.shell.hosts == hosts and kept.shell._hosts("i-0abc") == hosts / "i-0abc"
    beside = machines.MachineCloud(Nothing(), env={"MANDATELY_BOX_KEY": str(key)})
    assert beside.shell.hosts == key.with_name("box.hosts")


def test_aws_makes_each_box_from_the_newest_own_image_carrying_the_tags_it_names_on_a_disk_that_holds_it(hosts):
    api = EC2(hosts)
    golden = {"role": "test-box", "golden": "20261108-0300"}
    api.own = [("ami-0gold1", "2026-11-01T03:00:00.000Z", {**golden, "golden": "20261101-0300"}, 100),
               ("ami-0gold2", "2026-11-08T03:00:00.000Z", golden, 100),
               ("ami-0cand", "2026-11-09T03:00:00.000Z", {"role": "test-box", "golden-candidate": "x"}, 100),
               ("ami-0other", "2026-11-10T03:00:00.000Z", {"golden": "y"}, 100)]
    cloud, _ = aws_cloud(hosts, api=api, image={"tags": ["role=test-box", "golden"]})
    api.image = "ami-0gold2"
    box = cloud.create("mandately-a", "true", CHECK_LABELS)
    assert api.instances[box]["disk"] == "100"              # the image's 100 GB, over the 80 by default
    api.own.append(("ami-0gold3", "2026-11-15T03:00:00.000Z", {**golden, "golden": "20261115-0300"}, 120))
    api.image = "ami-0gold3"                                 # a newer image since: the next box takes it
    again = cloud.create("mandately-b", "true", CHECK_LABELS)
    assert api.instances[again]["disk"] == "120" and api.calls.count("DescribeImages") == 2
    api.own = []
    with pytest.raises(RuntimeError, match="no image of this account carries role=test-box, golden"):
        cloud.create("mandately-c", "true", CHECK_LABELS)
    plain, api = aws_cloud(hosts)
    assert api.instances[plain.create("mandately-d", "true", CHECK_LABELS)]["disk"] == "80"
    for bad in ({"tags": []}, {"tags": "golden"}, {"name": "x"}, ["ami-1"], " ", {"tags": ["=x"]}):
        with pytest.raises(NotConnected, match="`cloud.image` is an AMI id, or"):
            aws_cloud(hosts, image=bad)


def test_aws_signs_as_aws_publishes_it():
    at = datetime(2015, 8, 30, 12, 36, tzinfo=timezone.utc)
    secret = AWS_ENV["AWS_SECRET_ACCESS_KEY"]
    for method, url, headers, body, signature in (
            ("GET", "https://example.amazonaws.com/", {}, b"",
             "5fa00fa31553b73ebf1942676e86291e8372ff2a2260956d9b8aae1d763fbf31"),
            ("GET", "https://example.amazonaws.com/?Param2=value2&Param1=value1", {}, b"",
             "b97d918cfa904a5beff61c982a1b6f458b799221646efd99d3219ec94cdf2500"),
            ("POST", "https://example.amazonaws.com/", {"Content-Type": "application/x-www-form-urlencoded"},
             b"Param1=value1", "ff11897932ad3f4e8b18135d722051e5ac45fc38421b1da7b9d196a0fe09473a")):
        signed = aws.sign(method, url, headers, body, "AKIDEXAMPLE", secret, "us-east-1", "service", at)
        assert signed["Authorization"].endswith(f"Signature={signature}") and signed["X-Amz-Date"] == "20150830T123600Z"
        assert secret not in json.dumps(signed)


def test_azure_takes_one_token_tries_the_next_size_and_a_quota_is_not_allowed(hosts):
    cloud, api = azure_cloud(hosts, size=["Standard_D4as_v5", "Standard_D4s_v5"])
    api.unavailable = {"Standard_D4as_v5"}
    box = cloud.create("mandately-a", "true", CHECK_LABELS)
    assert box == "mandately-a" and api.vms[box]["size"] == "Standard_D4s_v5"
    assert cloud.run(box, "echo hi", 10).output == "hi\n"
    m = cloud.machines.machine(box)
    assert (m.state, m.address, m.created.tzinfo is not None) == (RUNNING, "203.0.113.1", True)
    assert api.tokens == 1
    reads = [p for method, p in api.calls if p.startswith("/Microsoft.Network/")]
    assert reads and set(reads) <= {"/Microsoft.Network/networkInterfaces/nic-0001",
                                    "/Microsoft.Network/publicIPAddresses/pip-0001"}   # Azure's names, never guessed
    api.limit = True
    with pytest.raises(NotAllowed, match="OperationNotAllowed"):
        cloud.create("mandately-b", "true", CHECK_LABELS)
    with pytest.raises(ValueError, match="not a machine name"):
        azure_cloud(hosts, api=api)[0].machines.make("a_b", "true", CHECK_LABELS, CHECK_KEY)


def test_azure_reads_the_address_through_the_ids_it_answers_and_none_until_they_are_there(hosts):
    cloud, api = azure_cloud(hosts, address="private")
    box = cloud.create("mandately-a", "true", CHECK_LABELS)
    assert "publicIPAddressConfiguration" not in json.dumps(api.vms[box]) and api.vms[box]["network"] == [
        "/Microsoft.Network/networkInterfaces/nic-0001"]
    assert cloud.machines.machine(box).address == api.vms[box]["ip"] == "203.0.113.1"   # its address in the subnet
    assert cloud.run(box, "echo hi", 10).output == "hi\n"
    cloud, api = azure_cloud(hosts)
    box = cloud.create("mandately-b", "true", CHECK_LABELS)
    pip = api.network.pop("/Microsoft.Network/publicIPAddresses/pip-0001")
    assert cloud.machines.machine(box).address is None          # the public address is not there yet
    api.network["/Microsoft.Network/publicIPAddresses/pip-0001"] = pip
    nic = api.network.pop("/Microsoft.Network/networkInterfaces/nic-0001")
    assert cloud.machines.machine(box).address is None          # nor its network interface
    api.network["/Microsoft.Network/networkInterfaces/nic-0001"] = nic
    assert cloud.machines.machine(box).address == api.vms[box]["ip"]
    cloud.delete(box)
    assert api.network == {}                                     # each is deleted with the machine


@pytest.mark.parametrize("kind, env, says", [
    ("hetzner", {}, "HCLOUD_TOKEN"),
    ("aws", {"AWS_REGION": "eu-central-1"}, "AWS_ACCESS_KEY_ID and AWS_SECRET_ACCESS_KEY"),
    ("aws", AWS_ENV, "no region"),
    ("azure", {"AZURE_TENANT_ID": "t"}, "AZURE_TENANT_ID, AZURE_CLIENT_ID and AZURE_CLIENT_SECRET"),
])
def test_a_cloud_without_its_credentials_says_which_to_set(kind, env, says, tmp_path):
    cls = {"hetzner": hetzner.HetznerCloud, "aws": aws.AwsCloud, "azure": azure.AzureCloud}[kind]
    kw = {"subscription": SUB, "resource_group": GROUP, "location": "westeurope", "subnet": SUBNET} \
        if kind == "azure" else {}
    with pytest.raises(NotConnected, match=says):
        cls(env=env, **kw)


def test_without_a_box_key_the_cloud_says_how_to_make_one(tmp_path):
    with pytest.raises(NotConnected, match="ssh-keygen -t ed25519"):
        hetzner.HetznerCloud(env={"HCLOUD_TOKEN": "t", "MANDATELY_BOX_KEY": str(tmp_path / "none")})


@pytest.mark.parametrize("kind", CLOUDS)
def test_with_writes_off_a_cloud_makes_and_deletes_nothing(hosts, kind):
    cloud, api = CLOUDS[kind](hosts, writes=False)
    for call in (lambda: cloud.create("mandately-a", "true", CHECK_LABELS), lambda: cloud.delete("x"),
                 lambda: cloud.run("x", "true", 10), lambda: cloud.put("x", b"", "repo")):
        with pytest.raises(WritesOff):
            call()
    assert cloud.boxes(CHECK_LABELS) == [] and isinstance(cloud, Cloud)


# --- the Minter, whichever cloud made the box ----------------------------------------------------------------------
def _minted(tmp_path, pol, monkeypatch, kind):     # noqa: F811 - `pol` is the fixture's value
    hosts = Hosts(tmp_path / kind / "hosts", monkeypatch)
    if kind == "fake":
        cloud, api = FakeCloud(tmp_path / kind / "cloud"), None
    else:
        cloud, api = CLOUDS[kind](hosts, clock=lambda: T0)
    w = world(tmp_path / kind, pol, cloud=cloud, cfg=boxes.Settings(idle_hours=5, max_hours=1, cost="acme-boxes"),
              verify="./check.sh")
    if kind != "fake":
        cloud.settle = hosts.settle
    return w, api


@pytest.mark.parametrize("kind", ["fake", *CLOUDS])
def test_a_box_past_its_until_is_deleted_through_its_cloud(tmp_path, pol, monkeypatch, kind):  # noqa: F811
    w, api = _minted(tmp_path, pol, monkeypatch, kind)
    res = w.check(2)
    assert (res.created, res.passed, res.setup) == (1, 1, [])
    [row] = w.box_rows()
    [b] = w.cloud.boxes(minter.labels(w.ledger))
    assert until_of(b["labels"]) == datetime.fromisoformat(row.data["until"]) == mins(2) + timedelta(hours=1)
    assert b["labels"][COST] == row.data["cost"] == "acme-boxes"
    assert w.run(2 + 59).deleted == 0
    assert w.run(2 + 60).deleted == 1 and w.cloud.boxes(minter.labels(w.ledger)) == []
    assert "up for 1 hour, its limit" in list(w.ledger.transitions(row.id))[-1].reason
    if kind == "hetzner":
        assert ("DELETE", f"/servers/{row.data['id']}") in api.calls
    elif kind == "aws":
        assert api.instances[row.data["id"]]["state"] == "terminated"
    elif kind == "azure":
        assert ("DELETE", f"/Microsoft.Compute/virtualMachines/{row.data['id']}") in api.calls


def test_the_minters_box_rows_are_the_same_whichever_cloud_made_the_box(tmp_path, pol, monkeypatch):  # noqa: F811
    seen = {}
    for kind in ("fake", *CLOUDS):
        w, _ = _minted(tmp_path, pol, monkeypatch, kind)
        w.check(2)
        w.run(2 + 60)
        rows = []
        for row in w.box_rows():
            box = row.data["id"]
            data = {k: v for k, v in row.data.items() if k != "id"}
            data["job"], data["checks"] = data.get("job"), len(data.get("checks") or [])
            trail = [(t.rule, t.from_state, t.to_state, t.event, t.reason.replace(f"({box})", "(<box>)"))
                     for t in w.ledger.transitions(row.id)]       # the cloud's id for the box is its own
            rows.append((row.id, row.kind, row.state, row.refs, row.opened, row.closed, row.outcome, data, trail))
        seen[kind] = rows
        assert w.verdicts() and w.verdicts()[0].startswith("Verified on box: pass (exit 0)")
    assert seen["hetzner"] == seen["aws"] == seen["azure"] == seen["fake"]


# --- connections.yml and the docs ---------------------------------------------------------------------------------
def test_each_cloud_is_built_from_its_connections_section(tmp_path, monkeypatch, hosts):
    from mandately.cli import local
    from mandately.cli.local import CliError
    for k, v in {**AWS_ENV, **AZURE_ENV, "HCLOUD_TOKEN": "hc", "MANDATELY_BOX_KEY": str(hosts.key)}.items():
        monkeypatch.setenv(k, v)

    def connect(cloud: str):
        (tmp_path / "connections.yml").write_text(f"board: {{kind: multica, workspace: wx}}\ncloud:\n{cloud}")
        return local.connect_cloud(local.load_connections(tmp_path))
    cloud, cfg = connect("  kind: hetzner\n  writes: true\n  type: [cx33, cpx32]\n  firewall: 12345\n  cost: acme\n")
    assert isinstance(cloud, hetzner.HetznerCloud) and cloud.writes and cloud.machines.types == ["cx33", "cpx32"]
    assert cfg == boxes.Settings(cost="acme")
    cloud, _ = connect("  kind: aws\n  region: eu-central-1\n  subnet: [subnet-1, subnet-2]\n"
                       "  security_group: sg-1\n  max_hours: 4\n")
    assert isinstance(cloud, aws.AwsCloud) and not cloud.writes and cloud.machines.subnets == ["subnet-1", "subnet-2"]
    cloud, _ = connect(f"  kind: azure\n  subscription: {SUB}\n  resource_group: {GROUP}\n  location: westeurope\n"
                       f"  subnet: {SUBNET}\n")
    assert isinstance(cloud, azure.AzureCloud)
    for text, says in (("  kind: hetzner\n  token: x\n", "`cloud.token` is not a setting"),
                       ("  kind: aws\n  region: eu-central-1\n  disk_gb: 2\n", "`cloud.disk_gb`"),
                       ("  kind: azure\n  location: westeurope\n", "`cloud.subscription`"),
                       ("  kind: hetzner\n  address: private\n", "`cloud.network`")):
        with pytest.raises(CliError, match=says):
            connect(text)


def test_the_docs_name_each_clouds_settings_and_its_credentials():
    page = (ROOT / "docs" / "integrations" / "cloud-for-test-boxes.md").read_text()
    readme = (ROOT / "src" / "mandately" / "adapters" / "README.md").read_text()
    for name in ("HCLOUD_TOKEN", "AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_SESSION_TOKEN", "AZURE_TENANT_ID",
                 "AZURE_CLIENT_ID", "AZURE_CLIENT_SECRET", "MANDATELY_BOX_KEY"):
        assert f"`{name}`" in page, name
    for mod in (hetzner, aws, azure):
        assert f"| `{mod.__name__.rsplit('.', 1)[-1]}` |" in readme
        for key in mod.SETTINGS:
            assert f"`{key}`" in page, (mod.__name__, key)
    assert "| `cost` |" in page and "`cloud.cost`" in (ROOT / "docs" / "work-and-ships" / "test-boxes.md").read_text()
