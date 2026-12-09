# SPDX-License-Identifier: Apache-2.0
"""Test boxes on AWS: each box is an EC2 instance in the team's account, made, listed and deleted through EC2's query
API (https://docs.aws.amazon.com/AWSEC2/latest/APIReference/), signed with Signature Version 4, and reached over SSH
(machines.MachineCloud). STK-3010, from the control plane's `tools/testbox-aws.sh`.

Connection (`.mandately/connections.yml`, section `cloud`, kind `aws`; these keys beside the core's):
    writes          false unless it says true; true lets Mandately run and terminate instances
    region          the region, such as eu-central-1; else AWS_REGION on the machine
    type            the instance type, or a list of them tried in order while EC2 has no capacity; m7a.xlarge by
                    default
    image           an AMI id; or `{tags: [<key>=<value>, <key>]}`, the newest available image this account owns that
                    carries every tag (a `<key>` alone: with any value), read again for each box, so a team's own image
                    refreshed under the same tags is taken from the next box on (STK-3042 B29: a team's golden image,
                    `{tags: [role=test-box, golden]}`); else the newest Ubuntu 24.04 image Canonical publishes for
                    x86_64 in the region
    subnet          the subnet, or a list of them tried in order for each type; else the default VPC's
    security_group  the security group each instance gets: it must let the machine that runs the watch reach port 22
    address         `public` (the default: SSH goes to the instance's public IPv4 address) or `private` (its private
                    address, so the watch runs inside the VPC)
    disk_gb         the size of each instance's disk, in GB; 80 by default, and never smaller than the image's own
                    disk, which EC2 would refuse
The credentials are AWS_ACCESS_KEY_ID and AWS_SECRET_ACCESS_KEY, with AWS_SESSION_TOKEN for temporary ones, on the
machine and never in the repository: a user or role that may run, describe, stop, start and terminate instances and
describe images (ec2:RunInstances, ec2:CreateTags, ec2:DescribeInstances, ec2:StopInstances, ec2:StartInstances,
ec2:TerminateInstances, ec2:DescribeImages). A team's host box (core.personal, kind `mac_host`) also needs its
dedicated host allocated, read and released (ec2:AllocateHosts, ec2:DescribeHosts, ec2:ReleaseHosts),
ec2:RunInstances on that host, and, with `subnet`, the subnets' zones read (ec2:DescribeSubnets).

What it reads and writes:
    make        RunInstances with a client token, so a retry after no answer makes no second instance: IMDSv2 only, no
                instance role, a gp3 disk deleted with the instance, `terminate` on shutdown (an instance that powers
                itself off is deleted, never left billing for its disk), and the labels as tags of the instance and its
                disk, with `Name`. A person's own box (the label KEEP) gets `stop` on shutdown instead: powered off
                from inside, it stops and keeps its disk. Only no capacity (`InsufficientInstanceCapacity`,
                `Unsupported`) moves on to the next type and subnet
    machine     DescribeInstances by id; `running` is RUNNING, `stopping` STOPPING, `stopped` STOPPED,
                `shutting-down` and `terminated` GONE
    machines    DescribeInstances by tag, page by page
    stop        StopInstances: the disk stays, and a stopped instance bills only that disk
    start       StartInstances; its public address may change, which `machine` reads again
    delete      TerminateInstances; an instance EC2 no longer has counts as deleted
An account limit (`VcpuLimitExceeded`, `InstanceLimitExceeded`) or a login that may not (`UnauthorizedOperation`)
raises NotAllowed.

A dedicated host, for a machine that runs only on one (a Mac: `mac2-m2.metal`), billed from its allocation whether a
machine runs on it or not, and released no sooner than its minimum (24 hours for a Mac):
    hosts           DescribeHosts by tag: every host not released, oldest first
    check_host      before a host is allocated, reads only: the image `image` names (DescribeImages) and, with
                    `subnet`, the subnets in the host's zone (DescribeSubnets); either missing raises Missing, so
                    nothing is allocated that could not start a machine
    allocate_host   AllocateHosts, one host of the type in the zone, auto-placement off, with a client token and the
                    labels as its tags; the account's host quota (`HostLimitExceeded`) raises NotAllowed
    run_on_host     RunInstances on that host (`Placement.HostId`), from an AMI id or the newest image of this account
                    carrying the tags `image` names (`role=mac-host`, a comma between several), with no startup script
                    (the image carries what the machine needs), `stop` on shutdown, and the labels as tags. With
                    `subnet`, it runs in the first of them in the host's zone, as `make` pairs `security_group` and
                    `address` with a subnet (the next only when one has no free address); without, in the default
                    VPC's subnet of that zone. A host not ready to take it raises NotReady
    release_host    ReleaseHosts; a host EC2 does not release yet (a machine on it still being removed, its minimum not
                    over) raises NotReady with EC2's reason, and a host EC2 no longer has counts as released
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import os
import secrets
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from typing import Callable, Mapping

from mandately.adapters.base import (GONE, KEEP, RUNNING, STARTING, STOPPED, STOPPING, Machine, Missing, NotAllowed,
                                     NotReady, refuse, tags)
from mandately.adapters import needs
from mandately.adapters.http import Client, HttpError, NotConnected, Transport
from mandately.adapters.machines import BOX_KEY, MachineCloud, Shell

ADAPTER = "AwsCloud"
SETTINGS = ("writes", "region", "type", "image", "subnet", "security_group", "address", "disk_gb")   # never a token
NEEDS = (needs.Variable("AWS_ACCESS_KEY_ID"), needs.Variable("AWS_SECRET_ACCESS_KEY"),     # adapters/needs.py
         needs.Variable("AWS_SESSION_TOKEN", required=False),
         needs.Variable("AWS_REGION", when=lambda s: not s.get("region"), also=("AWS_DEFAULT_REGION",)), BOX_KEY)
VERSION = "2016-11-15"
TYPE, DISK_GB = "m7a.xlarge", 80
CANONICAL = "099720109477"      # the account Canonical publishes Ubuntu's images from
UBUNTU = "ubuntu/images/hvm-ssd-gp3/ubuntu-noble-24.04-amd64-server-*"
NO_CAPACITY = ("InsufficientInstanceCapacity", "Unsupported")
REFUSED = ("UnauthorizedOperation", "AuthFailure", "Blocked", "OptInRequired", "VcpuLimitExceeded",
           "InstanceLimitExceeded", "PendingVerification")
NOT_FOUND = ("InvalidInstanceID.NotFound", "InvalidInstanceID.Malformed")
NO_ADDRESS = ("InsufficientFreeAddressesInSubnet",)          # a subnet full: the next one in the zone
SUBNET_NOT_FOUND = ("InvalidSubnetID.NotFound", "InvalidSubnetID.Malformed")
LISTED = ("pending", "running", "stopping", "stopped")       # every state but shutting-down and terminated
HOSTS = ("available", "under-assessment", "pending", "permanent-failure")   # every host state but the released ones
HOST_NOT_FOUND = ("InvalidHostID.NotFound", "InvalidHostId.NotFound", "InvalidHostID.Malformed",
                  "InvalidHostId.Malformed", "Client.InvalidHostID.NotFound")
HOST_BUSY = ("IncorrectHostState", "InvalidHostState", "IncorrectState", "InsufficientHostCapacity",
             "InsufficientCapacityOnHost")     # a host still pending or scrubbed: a later pass asks again
MAX_PAGES = 50


def _words(v: object, what: str) -> list[str]:
    items = v if isinstance(v, list) else [v]
    if not items or not all(isinstance(x, str) and x.strip() for x in items):
        raise NotConnected(f"aws: `cloud.{what}` is a name, or a list of names")
    return [x.strip() for x in items]


# --- Signature Version 4 -------------------------------------------------------------------------------------------
def _hmac(key: bytes, text: str) -> bytes:
    return hmac.new(key, text.encode(), hashlib.sha256).digest()


def sign(method: str, url: str, headers: Mapping[str, str], body: bytes, key_id: str, secret: str, region: str,
         service: str, at: datetime) -> dict[str, str]:
    """The headers that sign a request with AWS Signature Version 4: `headers` (each one signed), X-Amz-Date and
    Authorization. The secret is used, never sent or kept in a message."""
    u = urllib.parse.urlsplit(url)
    amz = at.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    signed = {k.lower(): " ".join(str(v).split()) for k, v in headers.items()}
    signed.update({"host": u.netloc, "x-amz-date": amz})
    names = ";".join(sorted(signed))
    query = "&".join(sorted(f"{urllib.parse.quote(k, safe='-_.~')}={urllib.parse.quote(v, safe='-_.~')}"
                            for k, v in urllib.parse.parse_qsl(u.query, keep_blank_values=True)))
    canonical = "\n".join([method, urllib.parse.quote(u.path or "/", safe="/-_.~"), query,
                           "".join(f"{k}:{signed[k]}\n" for k in sorted(signed)), names,
                           hashlib.sha256(body).hexdigest()])
    scope = f"{amz[:8]}/{region}/{service}/aws4_request"
    to_sign = "\n".join(["AWS4-HMAC-SHA256", amz, scope, hashlib.sha256(canonical.encode()).hexdigest()])
    k = _hmac(_hmac(_hmac(_hmac(f"AWS4{secret}".encode(), amz[:8]), region), service), "aws4_request")
    signature = hmac.new(k, to_sign.encode(), hashlib.sha256).hexdigest()
    return {**{k: v for k, v in headers.items() if k.lower() != "host"}, "X-Amz-Date": amz,
            "Authorization": f"AWS4-HMAC-SHA256 Credential={key_id}/{scope}, SignedHeaders={names}, "
                             f"Signature={signature}"}


# --- EC2's answers -------------------------------------------------------------------------------------------------
def _strip(tree: ET.Element) -> ET.Element:
    """The answer with its XML namespace taken off every tag, so `find` reads plain names."""
    for el in tree.iter():
        el.tag = el.tag.rsplit("}", 1)[-1]
    return tree


def _text(el: ET.Element | None, path: str) -> str | None:
    found = el.find(path) if el is not None else None
    return found.text if found is not None and found.text else None


def _error(e: HttpError) -> tuple[str, str]:
    """EC2's error code and message from a failed answer."""
    try:
        tree = _strip(ET.fromstring(e.body or b""))
    except ET.ParseError:
        return "", ""
    err = tree.find(".//Error")
    return _text(err, "Code") or "", _text(err, "Message") or ""


def _instance(item: ET.Element, address: str) -> Machine:
    labels = {_text(t, "key") or "": _text(t, "value") or "" for t in item.findall("tagSet/item")}
    state = _text(item, "instanceState/name")
    return Machine(id=_text(item, "instanceId") or "", name=labels.pop("Name", ""), labels=labels,
                   created=datetime.fromisoformat((_text(item, "launchTime") or "").replace("Z", "+00:00")),
                   state={"running": RUNNING, "stopping": STOPPING, "stopped": STOPPED, "shutting-down": GONE,
                          "terminated": GONE}.get(str(state), STARTING),
                   address=_text(item, "ipAddress" if address == "public" else "privateIpAddress"))


class AwsMachines:
    """base.Machines over an AWS account's EC2 instances in one region."""
    name = "aws"

    def __init__(self, writes: bool = False, region: str | None = None, type: str | list[str] = TYPE,
                 image: str | dict | None = None, subnet: str | list[str] | None = None,
                 security_group: str | None = None, address: str = "public", disk_gb: int = DISK_GB,
                 transport: Transport | None = None, env: Mapping[str, str] | None = None,
                 clock: Callable[[], datetime] | None = None) -> None:
        env = os.environ if env is None else env
        if not isinstance(writes, bool):
            raise NotConnected("aws: `cloud.writes` is true or false")
        if address not in ("public", "private"):
            raise NotConnected("aws: `cloud.address` is public or private")
        if isinstance(disk_gb, bool) or not isinstance(disk_gb, int) or not 8 <= disk_gb <= 16384:
            raise NotConnected("aws: `cloud.disk_gb` is a whole number of GB, from 8 to 16384")
        self.writes, self.address, self.disk_gb = writes, address, disk_gb
        self.types = _words(type, "type")
        self.subnets: list[str | None] = _words(subnet, "subnet") if subnet is not None else [None]
        self.image, self.tags = _image_setting(image)
        self.security_group = _words(security_group, "security_group")[0] if security_group is not None else None
        self.region = region or env.get("AWS_REGION") or env.get("AWS_DEFAULT_REGION")
        if not self.region:
            raise NotConnected("aws: no region. Name one in `cloud.region`, or set AWS_REGION")
        self._key_id, self._secret = env.get("AWS_ACCESS_KEY_ID"), env.get("AWS_SECRET_ACCESS_KEY")
        self._session = env.get("AWS_SESSION_TOKEN")
        if not self._key_id or not self._secret:
            raise NotConnected("aws: no credentials. Set AWS_ACCESS_KEY_ID and AWS_SECRET_ACCESS_KEY (and "
                               "AWS_SESSION_TOKEN for temporary ones) for a login that may run, describe and terminate "
                               "instances")
        self.url = f"https://ec2.{self.region}.amazonaws.com/"
        self.http = Client(self.url, {}, transport)
        self.clock = clock or (lambda: datetime.now(timezone.utc))
        self._root: tuple[str, str, int] | None = None  # (image, its root device, its disk's GB or 0)

    # --- the contract --------------------------------------------------------------------------------------------
    def make(self, name: str, user_data: str, labels: Mapping[str, str], key: str) -> str:
        labels = tags(labels)
        refuse(self, "cloud")
        params = {**self._run_params(name, labels, self._image()),
                  "UserData": base64.b64encode(user_data.encode()).decode()}
        tried = []
        for typ in self.types:
            for subnet in self.subnets:
                try:
                    tree = self._call("RunInstances", {**params, **self._net(subnet), "InstanceType": typ})
                except HttpError as e:
                    code, said = _error(e)
                    if code in NO_CAPACITY:
                        tried.append(f"{typ} in {subnet or 'the default subnet'}")
                        continue
                    if code in REFUSED or e.status in (401, 403):
                        raise NotAllowed("aws", f"instances ({code or e.status}: {said})") from e
                    raise
                return _text(tree, "instancesSet/item/instanceId") or ""
        raise RuntimeError(f"aws: no capacity: {', '.join(tried)}")

    def machine(self, id: str) -> Machine | None:
        if not id.startswith("i-"):
            return None
        try:
            tree = self._call("DescribeInstances", {"InstanceId.1": id})
        except HttpError as e:
            if _error(e)[0] in NOT_FOUND:
                return None
            raise
        item = tree.find("reservationSet/item/instancesSet/item")
        return _instance(item, self.address) if item is not None else None

    def machines(self, labels: Mapping[str, str]) -> list[Machine]:
        params = {"Filter.1.Name": "instance-state-name", "MaxResults": "100",
                  **{f"Filter.1.Value.{i}": s for i, s in enumerate(LISTED, 1)}}
        for n, (k, v) in enumerate(sorted(labels.items()), 2):
            params[f"Filter.{n}.Name"], params[f"Filter.{n}.Value.1"] = f"tag:{k}", v
        out, token = [], None
        for _ in range(MAX_PAGES):
            tree = self._call("DescribeInstances", {**params, **({"NextToken": token} if token else {})})
            out += [_instance(i, self.address) for i in tree.findall("reservationSet/item/instancesSet/item")]
            token = _text(tree, "nextToken")
            if not token:
                break
        else:
            raise RuntimeError(f"aws: the instance list ran past {MAX_PAGES} pages")
        mine = [m for m in out if m.state != GONE and all(m.labels.get(k) == v for k, v in labels.items())]
        return sorted(mine, key=lambda m: m.created)

    def stop(self, id: str) -> None:
        self._act("StopInstances", id)

    def start(self, id: str) -> None:
        self._act("StartInstances", id)

    def delete(self, id: str) -> None:
        if not id.startswith("i-"):
            refuse(self, "cloud")
            return
        self._act("TerminateInstances", id, gone_ok=True)

    # --- dedicated hosts -----------------------------------------------------------------------------------------
    def hosts(self, labels: Mapping[str, str]) -> list[dict]:
        """Every host carrying all of `labels` that is not released, oldest first: {id, state, type, zone, allocated,
        machines, labels}, `machines` the ids of the instances on it."""
        params = {"Filter.1.Name": "state", **{f"Filter.1.Value.{i}": s for i, s in enumerate(HOSTS, 1)}}
        for n, (k, v) in enumerate(sorted(labels.items()), 2):
            params[f"Filter.{n}.Name"], params[f"Filter.{n}.Value.1"] = f"tag:{k}", v
        out, token = [], None
        for _ in range(MAX_PAGES):
            tree = self._call("DescribeHosts", {**params, **({"NextToken": token} if token else {})})
            out += [_host(i) for i in tree.findall("hostSet/item")]
            token = _text(tree, "nextToken")
            if not token:
                break
        else:
            raise RuntimeError(f"aws: the host list ran past {MAX_PAGES} pages")
        mine = [h for h in out if h["state"] in HOSTS and all(h["labels"].get(k) == v for k, v in labels.items())]
        return sorted(mine, key=lambda h: h["allocated"])

    def allocate_host(self, type: str, zone: str, labels: Mapping[str, str]) -> str:
        """Allocate one dedicated host of `type` in `zone`, with `labels` as its tags: its id."""
        labels = tags(labels)
        refuse(self, "cloud")
        params = {"AvailabilityZone": zone, "InstanceType": type, "Quantity": "1", "AutoPlacement": "off",
                  "ClientToken": secrets.token_hex(16), "TagSpecification.1.ResourceType": "dedicated-host"}
        for i, (k, v) in enumerate(sorted(labels.items()), 1):
            params[f"TagSpecification.1.Tag.{i}.Key"], params[f"TagSpecification.1.Tag.{i}.Value"] = k, v
        try:
            tree = self._call("AllocateHosts", params)
        except HttpError as e:
            code, said = _error(e)
            if code in (*REFUSED, "HostLimitExceeded") or e.status in (401, 403):
                raise NotAllowed("aws", f"dedicated hosts ({code or e.status}: {said})") from e
            raise
        host = _text(tree, "hostIdSet/item")
        if not host:
            raise RuntimeError(f"aws: AllocateHosts gave no host of {type} in {zone}")
        return host

    def check_host(self, image: str, zone: str) -> str:
        """What a machine on a host in `zone` needs, read before the host is allocated: the subnets of `subnet` in
        `zone`, then the image `image` names: its AMI id. Missing names what is not there."""
        self._zone_subnets(zone)
        return self._image(*_host_image(image))[0]

    def run_on_host(self, host: str, name: str, image: str, type: str, zone: str, labels: Mapping[str, str]) -> str:
        """Run one instance of `type` on the host `host` in `zone`, from `image` (an AMI id, or the tags of this
        account's own image, `<key>=<value>` with a comma between several), in the first subnet of `subnet` in `zone`:
        its id. No startup script: the image holds it all."""
        labels = tags(labels)
        refuse(self, "cloud")
        own = _host_image(image)
        params = {**self._run_params(name, {**labels, KEEP: "true"}, self._image(*own)), "InstanceType": type,
                  "Placement.HostId": host, "Placement.Tenancy": "host"}
        tried = []
        for subnet in self._zone_subnets(zone):
            try:
                tree = self._call("RunInstances", {**params, **self._net(subnet)})
            except HttpError as e:
                code, said = _error(e)
                if code in HOST_BUSY:
                    raise NotReady(f"aws: host {host} takes no machine yet ({code}: {said})") from e
                if code in NO_ADDRESS:
                    tried.append(str(subnet))
                    continue
                if code in REFUSED or e.status in (401, 403):
                    raise NotAllowed("aws", f"instances ({code or e.status}: {said})") from e
                raise
            return _text(tree, "instancesSet/item/instanceId") or ""
        raise RuntimeError(f"aws: no free address for a machine on host {host}: {', '.join(tried)}")

    def release_host(self, id: str) -> None:
        """Release the host. One EC2 does not release yet raises NotReady with its reason; one it no longer has counts
        as released."""
        refuse(self, "cloud")
        try:
            tree = self._call("ReleaseHosts", {"HostId.1": id})
        except HttpError as e:
            code, said = _error(e)
            if code in HOST_NOT_FOUND:
                return
            if code in REFUSED or e.status in (401, 403):
                raise NotAllowed("aws", f"dedicated hosts ({code or e.status}: {said})") from e
            raise
        if id in [i.text for i in tree.findall("successful/item")]:
            return
        for item in tree.findall("unsuccessful/item"):
            code = _text(item, "error/code") or ""
            if code in HOST_NOT_FOUND:
                return
            raise NotReady(f"aws: host {id} is not released yet ({code}: {_text(item, 'error/message') or ''})")
        raise NotReady(f"aws: EC2 did not say whether host {id} is released")

    # --- the parts -----------------------------------------------------------------------------------------------
    def _net(self, subnet: str | None) -> dict[str, str]:
        """RunInstances' network: the subnet with `security_group` and a public address per `address`; without one,
        the default VPC's, with `security_group`."""
        if subnet is None:
            return {"SecurityGroupId.1": self.security_group} if self.security_group else {}
        net = {"NetworkInterface.1.DeviceIndex": "0", "NetworkInterface.1.SubnetId": subnet,
               "NetworkInterface.1.AssociatePublicIpAddress": str(self.address == "public").lower()}
        if self.security_group:
            net["NetworkInterface.1.SecurityGroupId.1"] = self.security_group
        return net

    def _zone_subnets(self, zone: str) -> list[str | None]:
        """The subnets of `subnet` in `zone`, in their order; [None], the default VPC's, without `subnet`. Missing when
        none of them is in `zone`."""
        if self.subnets == [None]:
            return [None]
        named = ", ".join(str(s) for s in self.subnets)
        try:
            tree = self._call("DescribeSubnets", {f"SubnetId.{i}": str(s) for i, s in enumerate(self.subnets, 1)})
        except HttpError as e:
            code, said = _error(e)
            if code in SUBNET_NOT_FOUND:
                raise Missing(f"aws: a subnet of `cloud.subnet` ({named}) is not in {self.region} ({said})") from e
            if code in REFUSED or e.status in (401, 403):
                raise NotAllowed("aws", f"subnets ({code or e.status}: {said})") from e
            raise
        zones = {_text(i, "subnetId"): _text(i, "availabilityZone") for i in tree.findall("subnetSet/item")}
        out: list[str | None] = [s for s in self.subnets if zones.get(s) == zone]
        if not out:
            raise Missing(f"aws: no subnet of `cloud.subnet` ({named}) is in {zone}, the host's zone")
        return out

    def _run_params(self, name: str, labels: Mapping[str, str], image: tuple[str, str, int]) -> dict[str, str]:
        """RunInstances' parameters but the type and the network: the image, a client token, IMDSv2 only, the disk,
        and the labels with `Name` as the tags of the instance and its disk."""
        image_id, root, image_gb = image
        params = {"ImageId": image_id, "MinCount": "1", "MaxCount": "1", "ClientToken": secrets.token_hex(16),
                  "InstanceInitiatedShutdownBehavior": "stop" if labels.get(KEEP) == "true" else "terminate",
                  "MetadataOptions.HttpTokens": "required", "MetadataOptions.HttpPutResponseHopLimit": "1",
                  "MetadataOptions.HttpEndpoint": "enabled",
                  "BlockDeviceMapping.1.DeviceName": root,
                  "BlockDeviceMapping.1.Ebs.VolumeSize": str(max(self.disk_gb, image_gb)),
                  "BlockDeviceMapping.1.Ebs.VolumeType": "gp3", "BlockDeviceMapping.1.Ebs.DeleteOnTermination": "true"}
        named = {**labels, "Name": name}
        for n, kind in enumerate(("instance", "volume"), 1):
            params[f"TagSpecification.{n}.ResourceType"] = kind
            for i, (k, v) in enumerate(sorted(named.items()), 1):
                params[f"TagSpecification.{n}.Tag.{i}.Key"], params[f"TagSpecification.{n}.Tag.{i}.Value"] = k, v
        return params

    def _act(self, action: str, id: str, gone_ok: bool = False) -> None:
        """Stop, start or terminate one instance."""
        refuse(self, "cloud")
        try:
            self._call(action, {"InstanceId.1": id})
        except HttpError as e:
            code, said = _error(e)
            if code in NOT_FOUND and gone_ok:
                return
            if code in REFUSED or e.status in (401, 403):
                raise NotAllowed("aws", f"instances ({code or e.status}: {said})") from e
            raise

    def _call(self, action: str, params: Mapping[str, str]) -> ET.Element:
        """One EC2 action, signed: its answer, namespace taken off. Every action here is safe to send again (a
        RunInstances carries its client token), so a server failure is retried."""
        body = urllib.parse.urlencode({"Action": action, "Version": VERSION, **params},
                                      quote_via=urllib.parse.quote).encode()
        headers = {"Content-Type": "application/x-www-form-urlencoded; charset=utf-8"}
        if self._session:
            headers["X-Amz-Security-Token"] = self._session
        signed = sign("POST", self.url, headers, body, self._key_id or "", self._secret or "", self.region or "",
                      "ec2", self.clock())
        raw, _ = self.http.raw(self.url, "POST", body, signed)
        return _strip(ET.fromstring(raw))

    def _image(self, image: str | None = None, own: tuple[tuple[str, str | None], ...] = ()) -> tuple[str, str, int]:
        """(the image, its root device name, its root disk's size in GB, 0 when EC2 does not say): the image `image` or
        `own` names (a host box's), else the connection's: `image`, the newest available image of this account carrying
        the tags `image` names, read again each time, else the newest Ubuntu 24.04 of Canonical's for x86_64."""
        if image or own:
            return self._find_image(image, own)
        if self._root is None or self.tags:
            self._root = self._find_image(self.image, self.tags)
        return self._root

    def _find_image(self, image: str | None, own: tuple[tuple[str, str | None], ...]) -> tuple[str, str, int]:
        if own:
            params = {"Owner.1": "self", "Filter.1.Name": "state", "Filter.1.Value.1": "available"}
            for n, (k, v) in enumerate(own, 2):
                params[f"Filter.{n}.Name"], params[f"Filter.{n}.Value.1"] = \
                    (f"tag:{k}", v) if v is not None else ("tag-key", k)
        elif image:
            params = {"ImageId.1": image}
        else:
            params = {"Owner.1": CANONICAL, "Filter.1.Name": "name", "Filter.1.Value.1": UBUNTU,
                      "Filter.2.Name": "state", "Filter.2.Value.1": "available"}
        items = self._call("DescribeImages", params).findall("imagesSet/item")
        if not items:
            if own:
                named = ", ".join(k if v is None else f"{k}={v}" for k, v in own)
                raise Missing(f"aws: no image of this account carries {named} in {self.region}")
            raise Missing(f"aws: no image {image or UBUNTU} in {self.region}")
        newest = max(items, key=lambda i: _text(i, "creationDate") or "")
        root = _text(newest, "rootDeviceName") or "/dev/sda1"
        size = next((_text(m, "ebs/volumeSize") for m in newest.findall("blockDeviceMapping/item")
                     if _text(m, "deviceName") == root), None)
        return _text(newest, "imageId") or "", root, int(size) if size and size.isdigit() else 0


def _host(item: ET.Element) -> dict:
    """One dedicated host as `hosts` gives it."""
    labels = {_text(t, "key") or "": _text(t, "value") or "" for t in item.findall("tagSet/item")}
    allocated = _text(item, "allocationTime")
    return {"id": _text(item, "hostId") or "", "state": _text(item, "state") or "",
            "type": _text(item, "hostProperties/instanceType"), "zone": _text(item, "availabilityZone"),
            "allocated": datetime.fromisoformat(allocated.replace("Z", "+00:00")) if allocated else None,
            "machines": [i for i in (_text(x, "instanceId") for x in item.findall("instances/item")) if i],
            "labels": labels}


def _host_image(image: str) -> tuple[str | None, tuple[tuple[str, str | None], ...]]:
    """(an AMI id, the tags of the team's own image) from a host box's `image`: an id (`ami-...`), or tags,
    `<key>=<value>` or `<key>`, a comma between several."""
    image = (image or "").strip()
    if image.startswith("ami-"):
        return image, ()
    return _image_setting({"tags": [t.strip() for t in image.split(",")]})


def _image_setting(image: object) -> tuple[str | None, tuple[tuple[str, str | None], ...]]:
    """(an AMI id, the tags of the team's own image) from `cloud.image`: an id, or `{tags: [<key>=<value>, <key>]}`."""
    if image is None:
        return None, ()
    if isinstance(image, str) and image.strip():
        return image.strip(), ()
    tags = image.get("tags") if isinstance(image, dict) and set(image) == {"tags"} else None
    out = []
    for t in tags if isinstance(tags, list) else []:
        key, sep, value = t.partition("=") if isinstance(t, str) else ("", "", "")
        if not key.strip():
            out = []
            break
        out.append((key.strip(), value.strip() if sep else None))
    if not out:
        raise NotConnected("aws: `cloud.image` is an AMI id, or the tags of your own image as "
                           "{tags: [<key>=<value>, <key>]}: the newest image of this account carrying every tag")
    return None, tuple(out)


class AwsCloud(MachineCloud):
    """The `cloud` connection of kind `aws`: test boxes as EC2 instances in one region of an AWS account."""

    def __init__(self, writes: bool = False, region: str | None = None, type: str | list[str] = TYPE,
                 image: str | dict | None = None, subnet: str | list[str] | None = None,
                 security_group: str | None = None, address: str = "public", disk_gb: int = DISK_GB,
                 transport: Transport | None = None, env: Mapping[str, str] | None = None, shell: Shell | None = None,
                 public_key: str | None = None,
                 clock: Callable[[], datetime] | None = None) -> None:
        super().__init__(AwsMachines(writes, region, type, image, subnet, security_group, address, disk_gb, transport,
                                     env, clock), shell, public_key, env, clock)

    # The dedicated hosts a team's host box runs on (base.Cloud's optional `hosts`; AwsMachines has each).
    def hosts(self, labels: Mapping[str, str]) -> list[dict]:
        return self.machines.hosts(labels)

    def allocate_host(self, type: str, zone: str, labels: Mapping[str, str]) -> str:
        return self.machines.allocate_host(type, zone, labels)

    def check_host(self, image: str, zone: str) -> str:
        return self.machines.check_host(image, zone)

    def run_on_host(self, host: str, name: str, image: str, type: str, zone: str, labels: Mapping[str, str]) -> str:
        return self.machines.run_on_host(host, name, image, type, zone, labels)

    def release_host(self, id: str) -> None:
        self.machines.release_host(id)
