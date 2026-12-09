# SPDX-License-Identifier: Apache-2.0
"""Test boxes on Azure: each box is a virtual machine in one resource group of the team's subscription, made, listed
and deleted through Azure Resource Manager (https://learn.microsoft.com/rest/api/compute/virtual-machines), and
reached over SSH (machines.MachineCloud). STK-3010.

Connection (`.mandately/connections.yml`, section `cloud`, kind `azure`; these keys beside the core's):
    writes          false unless it says true; true lets Mandately make and delete virtual machines
    subscription    the subscription's id
    resource_group  the resource group the machines go in
    location        its region, such as westeurope
    subnet          the resource id of a subnet of yours the machines join; its network security group must let the
                    machine that runs the watch reach port 22
    size            the machine size, or a list of them tried in order while Azure has none free; Standard_D4as_v5
                    by default
    image           an image as publisher:offer:sku:version; Canonical:ubuntu-24_04-lts:server:latest by default
    address         `public` (the default: each machine gets a static public IPv4 address of its own) or `private` (its
                    address in the subnet, so the watch runs inside that network)
    disk_gb         the size of each machine's disk, in GB; 80 by default
The credentials are a service principal's, AZURE_TENANT_ID, AZURE_CLIENT_ID and AZURE_CLIENT_SECRET, on the machine
and never in the repository: one that may make, read, deallocate, start and delete virtual machines, network
interfaces and public addresses in the resource group, and join the subnet.

What it reads and writes:
    make        PUT on the virtual machine: its network interface, its public address and its disk are made with it,
                and each is deleted with it (`deleteOption: Delete`), so a box leaves nothing behind. The labels are
                its tags. A PUT is safe to send again, so a server failure is retried. Only a size Azure has none of
                (`SkuNotAvailable`) moves on to the next
    machine     GET with its instance view: provisioned and `PowerState/running` is RUNNING, `PowerState/stopping`
                and `PowerState/deallocating` STOPPING, `PowerState/stopped` and `PowerState/deallocated` STOPPED,
                `Deleting` GONE; its
                address by the ids Azure answers, never by a name: the network interface the machine names, then the
                public address that interface names (or its address in the subnet); one not there yet (404) is no
                address yet
    machines    GET of the resource group's virtual machines with their instance views, page by page, by tag
    stop        POST deallocate: the disk and the static public address stay, and Azure bills only those. A machine
                powered off from inside is stopped and still billed for its compute until it is deallocated
    start       POST start
    delete      DELETE on the virtual machine; one Azure no longer has (404) counts as deleted
A login that may not (`AuthorizationFailed`) or a quota (`OperationNotAllowed`) raises NotAllowed. The machine's id
is its name, unique in the resource group.
"""
from __future__ import annotations

import base64
import json
import os
import re
import time
import urllib.parse
from datetime import datetime
from typing import Callable, Mapping

from mandately.adapters.base import GONE, RUNNING, STARTING, STOPPED, STOPPING, Machine, NotAllowed, refuse, tags
from mandately.adapters import needs
from mandately.adapters.http import Client, HttpError, NotConnected, Transport
from mandately.adapters.machines import BOX_KEY, MachineCloud, Shell

ADAPTER = "AzureCloud"
SETTINGS = ("writes", "subscription", "resource_group", "location", "subnet", "size", "image", "address", "disk_gb")
NEEDS = (*(needs.Variable(k) for k in ("AZURE_TENANT_ID", "AZURE_CLIENT_ID", "AZURE_CLIENT_SECRET")), BOX_KEY)
ARM, LOGIN = "https://management.azure.com", "https://login.microsoftonline.com"
SCOPE = "https://management.azure.com/.default"
COMPUTE, NETWORK = "2024-07-01", "2024-05-01"       # the API versions read and written
SIZE, IMAGE, DISK_GB = "Standard_D4as_v5", "Canonical:ubuntu-24_04-lts:server:latest", 80
USER = "mandately"              # the machine's admin user Azure requires; Mandately itself signs in as root
NO_CAPACITY = ("SkuNotAvailable",)
REFUSED = ("AuthorizationFailed", "LinkedAuthorizationFailed", "OperationNotAllowed", "QuotaExceeded",
           "InvalidAuthenticationToken")
NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,62}")
MAX_PAGES = 50


def _word(v: object, what: str) -> str:
    if not isinstance(v, str) or not v.strip():
        raise NotConnected(f"azure: `cloud.{what}` is missing; name it in connections.yml")
    return v.strip()


def _error(e: HttpError) -> tuple[str, str]:
    """Azure's error code and message from a failed answer."""
    try:
        err = json.loads(e.body or b"{}").get("error") or {}
    except (ValueError, AttributeError):
        err = {}
    return str(err.get("code") or ""), str(err.get("message") or "")


def _created(vm: dict) -> datetime:
    at = (vm.get("properties") or {}).get("timeCreated") or "1970-01-01T00:00:00+00:00"
    at = re.sub(r"(\.\d{6})\d+", r"\1", str(at).replace("Z", "+00:00"))     # Azure gives seven digits of a second
    return datetime.fromisoformat(at)


class AzureMachines:
    """base.Machines over the virtual machines of one Azure resource group."""
    name = "azure"

    def __init__(self, writes: bool = False, subscription: str | None = None, resource_group: str | None = None,
                 location: str | None = None, subnet: str | None = None, size: str | list[str] = SIZE,
                 image: str = IMAGE, address: str = "public", disk_gb: int = DISK_GB,
                 transport: Transport | None = None, env: Mapping[str, str] | None = None,
                 clock: Callable[[], float] = time.time) -> None:
        env = os.environ if env is None else env
        if not isinstance(writes, bool):
            raise NotConnected("azure: `cloud.writes` is true or false")
        if address not in ("public", "private"):
            raise NotConnected("azure: `cloud.address` is public or private")
        if isinstance(disk_gb, bool) or not isinstance(disk_gb, int) or not 30 <= disk_gb <= 4095:
            raise NotConnected("azure: `cloud.disk_gb` is a whole number of GB, from 30 to 4095")
        self.writes, self.address, self.disk_gb = writes, address, disk_gb
        self.subscription, self.group = _word(subscription, "subscription"), _word(resource_group, "resource_group")
        self.location, self.subnet = _word(location, "location"), _word(subnet, "subnet")
        sizes = size if isinstance(size, list) else [size]
        if not sizes or not all(isinstance(s, str) and s.strip() for s in sizes):
            raise NotConnected("azure: `cloud.size` is a machine size, or a list of them")
        self.sizes = [s.strip() for s in sizes]
        parts = str(image).split(":")
        if len(parts) != 4 or not all(parts):
            raise NotConnected("azure: `cloud.image` is publisher:offer:sku:version, such as " + IMAGE)
        self.image = dict(zip(("publisher", "offer", "sku", "version"), parts))
        self._tenant, self._client = env.get("AZURE_TENANT_ID"), env.get("AZURE_CLIENT_ID")
        self._secret = env.get("AZURE_CLIENT_SECRET")
        if not (self._tenant and self._client and self._secret):
            raise NotConnected("azure: no credentials. Set AZURE_TENANT_ID, AZURE_CLIENT_ID and AZURE_CLIENT_SECRET, a "
                               "service principal that may manage virtual machines in the resource group")
        self.login = Client(LOGIN, {}, transport)
        self.http = Client(ARM, {}, transport)
        self.http.auth = self._token
        self.clock = clock
        self._held: tuple[str, float] | None = None     # (token, when it expires)

    # --- the contract --------------------------------------------------------------------------------------------
    def make(self, name: str, user_data: str, labels: Mapping[str, str], key: str) -> str:
        labels = tags(labels)
        refuse(self, "cloud")
        if not NAME.fullmatch(name):
            raise ValueError(f"azure: {name!r} is not a machine name: letters, digits and '-', at most 63")
        ip = {"subnet": {"id": self.subnet}}
        if self.address == "public":
            ip["publicIPAddressConfiguration"] = {
                "name": f"{name}-ip", "sku": {"name": "Standard"},
                "properties": {"deleteOption": "Delete", "publicIPAllocationMethod": "Static"}}
        body = {"location": self.location, "tags": labels, "properties": {
            "storageProfile": {"imageReference": self.image,
                               "osDisk": {"createOption": "FromImage", "deleteOption": "Delete",
                                          "diskSizeGB": self.disk_gb,
                                          "managedDisk": {"storageAccountType": "StandardSSD_LRS"}}},
            "osProfile": {"computerName": name, "adminUsername": USER,
                          "customData": base64.b64encode(user_data.encode()).decode(),
                          "linuxConfiguration": {"disablePasswordAuthentication": True, "ssh": {"publicKeys": [
                              {"path": f"/home/{USER}/.ssh/authorized_keys", "keyData": key}]}}},
            "networkProfile": {"networkApiVersion": "2022-11-01", "networkInterfaceConfigurations": [
                {"name": f"{name}-nic", "properties": {"primary": True, "deleteOption": "Delete",
                                                       "ipConfigurations": [{"name": "ip", "properties": ip}]}}]}}}
        tried = []
        for size in self.sizes:
            body["properties"]["hardwareProfile"] = {"vmSize": size}
            try:
                self.http.send("PUT", self._vm(name), body, {"api-version": COMPUTE}, idempotent=True)
            except HttpError as e:
                code, said = _error(e)
                if code in NO_CAPACITY:
                    tried.append(size)
                    continue
                if code in REFUSED or e.status in (401, 403):
                    raise NotAllowed("azure", f"virtual machines ({code or e.status}: {said})") from e
                raise
            return name
        raise RuntimeError(f"azure: no machine free in {self.location}: {', '.join(tried)}")

    def machine(self, id: str) -> Machine | None:
        if not NAME.fullmatch(id):
            return None
        try:
            vm = self.http.get(self._vm(id), {"api-version": COMPUTE, "$expand": "instanceView"})
        except HttpError as e:
            if e.status == 404:
                return None
            raise
        m = self._machine(vm)
        if m.state != RUNNING:
            return m
        return Machine(m.id, m.name, m.labels, m.created, m.state, self._address(vm))

    def machines(self, labels: Mapping[str, str]) -> list[Machine]:
        out: list[Machine] = []
        url: str | None = self.http.url(self._group("/providers/Microsoft.Compute/virtualMachines"),
                                        {"api-version": COMPUTE, "$expand": "instanceView"})
        for _ in range(MAX_PAGES):
            body = self.http.request(url or "")[0] or {}
            out += [self._machine(vm) for vm in body.get("value") or []]
            url = body.get("nextLink")
            if not url:
                break
        else:
            raise RuntimeError(f"azure: the machine list ran past {MAX_PAGES} pages")
        mine = [m for m in out if m.state != GONE and all(m.labels.get(k) == v for k, v in labels.items())]
        return sorted(mine, key=lambda m: m.created)

    def stop(self, id: str) -> None:
        self._power(id, "deallocate")

    def start(self, id: str) -> None:
        self._power(id, "start")

    def delete(self, id: str) -> None:
        refuse(self, "cloud")
        if not NAME.fullmatch(id):
            return
        try:
            self.http.request(self.http.url(self._vm(id), {"api-version": COMPUTE}), "DELETE")
        except HttpError as e:
            if e.status == 404:
                return
            code, said = _error(e)
            if code in REFUSED or e.status in (401, 403):
                raise NotAllowed("azure", f"virtual machines ({code or e.status}: {said})") from e
            raise

    # --- the parts -----------------------------------------------------------------------------------------------
    def _power(self, id: str, action: str) -> None:
        refuse(self, "cloud")
        if not NAME.fullmatch(id):
            raise ValueError(f"azure: {id!r} is not a machine name")
        try:
            self.http.request(self.http.url(f"{self._vm(id)}/{action}", {"api-version": COMPUTE}), "POST",
                              retry_failures=True)
        except HttpError as e:
            code, said = _error(e)
            if code in REFUSED or e.status in (401, 403):
                raise NotAllowed("azure", f"virtual machines ({code or e.status}: {said})") from e
            raise

    def _group(self, path: str) -> str:
        return f"/subscriptions/{self.subscription}/resourceGroups/{self.group}{path}"

    def _vm(self, name: str) -> str:
        return self._group(f"/providers/Microsoft.Compute/virtualMachines/{name}")

    def _machine(self, vm: dict) -> Machine:
        props = vm.get("properties") or {}
        provisioned = str(props.get("provisioningState") or "")
        codes = [s.get("code") for s in (props.get("instanceView") or {}).get("statuses") or []]
        if provisioned == "Deleting":
            state = GONE
        elif {"PowerState/stopping", "PowerState/deallocating"} & set(codes):
            state = STOPPING
        elif {"PowerState/stopped", "PowerState/deallocated"} & set(codes):
            state = STOPPED
        elif provisioned == "Succeeded" and (not props.get("instanceView") or "PowerState/running" in codes):
            state = RUNNING
        else:
            state = STARTING
        return Machine(id=str(vm.get("name") or ""), name=str(vm.get("name") or ""),
                       labels=dict(vm.get("tags") or {}), created=_created(vm), state=state)

    def _address(self, vm: dict) -> str | None:
        """The machine's public address, or its address in the subnet, read through the ids in the machine's answer:
        Azure names the network interface and public address it makes from the configurations, so a name is never
        guessed."""
        nics = ((vm.get("properties") or {}).get("networkProfile") or {}).get("networkInterfaces") or []
        nic_id = next((n.get("id") for n in nics if (n.get("properties") or {}).get("primary")), None) or \
            next((n.get("id") for n in nics if n.get("id")), None)
        nic = self._resource(nic_id)
        if nic is None:
            return None
        configs = (nic.get("properties") or {}).get("ipConfigurations") or [{}]
        ip = configs[0].get("properties") or {}
        if self.address == "private":
            return ip.get("privateIPAddress") or None
        public = self._resource((ip.get("publicIPAddress") or {}).get("id"))
        return ((public or {}).get("properties") or {}).get("ipAddress") or None

    def _resource(self, id: object) -> dict | None:
        """A network resource by the id Azure gave it; None for no id or one not there (yet)."""
        if not isinstance(id, str) or not id.startswith("/subscriptions/"):
            return None
        try:
            return self.http.get(id, {"api-version": NETWORK})
        except HttpError as e:
            if e.status == 404:
                return None
            raise

    def _token(self) -> str:
        """A Resource Manager token for the service principal, kept until five minutes before it expires."""
        if self._held is None or self.clock() >= self._held[1]:
            form = urllib.parse.urlencode({"grant_type": "client_credentials", "client_id": self._client,
                                           "client_secret": self._secret, "scope": SCOPE}).encode()
            raw, _ = self.login.raw(f"{LOGIN}/{urllib.parse.quote(self._tenant or '', safe='')}/oauth2/v2.0/token",
                                    "POST", form, {"Content-Type": "application/x-www-form-urlencoded"})
            got = json.loads(raw)
            self._held = (str(got["access_token"]), self.clock() + float(got.get("expires_in") or 3600) - 300)
        return self._held[0]


class AzureCloud(MachineCloud):
    """The `cloud` connection of kind `azure`: test boxes as virtual machines in one Azure resource group."""

    def __init__(self, writes: bool = False, subscription: str | None = None, resource_group: str | None = None,
                 location: str | None = None, subnet: str | None = None, size: str | list[str] = SIZE,
                 image: str = IMAGE, address: str = "public", disk_gb: int = DISK_GB,
                 transport: Transport | None = None, env: Mapping[str, str] | None = None, shell: Shell | None = None,
                 public_key: str | None = None, clock: Callable[[], datetime] | None = None) -> None:
        super().__init__(AzureMachines(writes, subscription, resource_group, location, subnet, size, image, address,
                                       disk_gb, transport, env), shell, public_key, env, clock)
