# SPDX-License-Identifier: Apache-2.0
"""Uptime probes as alerts, read only: each public address that does not answer as expected fires.

Connection (`.mandately/connections.yml`, section `alerts`, kind `probe`; these keys, beside the incident settings
core.incidents reads):
    probes     the addresses to probe, each an address or {url, status, expect, name}: `status` the answer expected
               (200 unless the team says otherwise), `expect` a piece of text the answer's first 64 KB must hold, `name`
               what its incident is called (else "<url> is down")
    control    an address outside the team's own, such as https://www.cloudflare.com/cdn-cgi/trace, probed when a probe
               fails, as an address or {url, status, expect}: when it fails too, this machine reaches nothing, and the
               read raises. A read that sees nothing is never "all clear"
    tries      how many times in a row a probe must fail in one read before it fires; 3 unless the team says otherwise,
               5 seconds apart
    timeout    seconds each try waits for an answer; 10 unless the team says otherwise
No token: a probe reads a public address, sends no credential, and follows a redirect only within its own host.

What it reads:
    firing     each probe, keyed `probe:<url>`, fires once it failed `tries` times in a row: no answer, another
               status, or the answer without the `expect` text. `rules` is the number of probes
    cleared    none: a probe sees only the moment it runs, so an outage between two passes is never seen. `between`
               says so (adapters.base `Alerts`)

Carried over from the control plane's prod watch, which keeps up and down counts between passes; a source keeps none,
so the counts are the incident settings' (core.incidents), kept on the ledger:
    down       3 failed passes before prod counts as down: the incident settings' `down_after`, 1 by default. `tries`
               is the failed tries inside one read before it fires: the two multiply
    up         2 good passes before it counts as up again: the incident settings' `resolve_after`, 2 by default
    reask      the owner asked again every 30 minutes while it is down: the incident settings' `reask_min`
    reopen     down again within 30 minutes of the recovery reopens the same incident: `reopen_min`
    blind      a failing probe with the control failing too counts nothing: the read raises
    replies    the owner's `reset`, `start` or `wait` on the down ask, sent to Hetzner: the incident settings' `server`
               and the people.yml right `prod` (core.incidents, STK-3347)
"""
from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor
from typing import Callable

from mandately.adapters.base import Alert, Reading
from mandately.adapters.http import NotConnected, Transport, urllib_transport

ADAPTER = "ProbeAlerts"
SETTINGS = ("probes", "control", "tries", "timeout")   # connections.yml's keys for the source
TRIES = 3
PAUSE = 5.0                 # seconds between two tries of a failing probe
TIMEOUT = 10.0
READ = 64 * 1024            # the bytes of an answer `expect` is looked for in
KEYS = ("url", "status", "expect", "name")


def _probe(item: object, what: str) -> dict:
    """A probe as the rules write it, checked: {url, status, expect, name}."""
    if isinstance(item, str):
        item = {"url": item}
    if not isinstance(item, dict):
        raise NotConnected(f"probe: {what} is an address, or {{url, status, expect, name}}")
    unknown = sorted(set(item) - set(KEYS))
    if unknown:
        raise NotConnected(f"probe: {what} has `{unknown[0]}`, which a probe does not take (it takes "
                           f"{', '.join(KEYS)})")
    url, status, expect = item.get("url"), item.get("status", 200), item.get("expect")
    if not isinstance(url, str) or not url.startswith(("https://", "http://")):
        raise NotConnected(f"probe: {what} needs its `url`, an address starting with https://")
    if isinstance(status, bool) or not isinstance(status, int) or not 100 <= status <= 599:
        raise NotConnected(f"probe: {what} has `status` {status!r}: an HTTP status, such as 200")
    if expect is not None and (not isinstance(expect, str) or not expect):
        raise NotConnected(f"probe: {what} has `expect`, the text its answer must hold, such as healthy")
    name = item.get("name")
    if name is not None and (not isinstance(name, str) or not name.strip()):
        raise NotConnected(f"probe: {what} has `name`, what its incident is called")
    return {"url": url, "status": status, "expect": expect, "name": (name or "").strip() or f"{url} is down"}


class ProbeAlerts:
    name = "probe"
    between = False         # cleared() is always empty: an outage between two passes is never seen

    def __init__(self, probes: list | None = None, control: object = None, tries: int = TRIES,
                 timeout: float = TIMEOUT, transport: Transport | None = None, pause: float = PAUSE,
                 sleep: Callable[[float], None] = time.sleep) -> None:
        if not isinstance(probes, list) or not probes:
            raise NotConnected("probe: `probes` lists the addresses to probe, such as [https://acme.example/health]")
        self.probes = [_probe(p, f"probe {n + 1}") for n, p in enumerate(probes)]
        urls = [p["url"] for p in self.probes]
        if len(set(urls)) != len(urls):
            raise NotConnected("probe: `probes` names one address twice: each address once")
        self.control = None if control is None else _probe(control, "`control`")
        if isinstance(tries, bool) or not isinstance(tries, int) or tries < 1:
            raise NotConnected("probe: `tries` is a whole number, 1 or more")
        if isinstance(timeout, bool) or not isinstance(timeout, (int, float)) or timeout <= 0:
            raise NotConnected("probe: `timeout` is a number of seconds, more than 0")
        self.tries, self.timeout, self.pause, self.sleep = tries, float(timeout), pause, sleep
        self.transport = transport or (lambda m, u, h, b: urllib_transport(m, u, h, b, timeout=self.timeout))

    # --- reading -------------------------------------------------------------------------------------------------
    def firing(self) -> Reading:
        failing = {p["url"]: "" for p in self.probes}     # every probe, until it answers as expected
        for attempt in range(self.tries):
            if attempt:
                self.sleep(self.pause)
            todo = [p for p in self.probes if p["url"] in failing]
            with ThreadPoolExecutor(max_workers=min(8, len(todo))) as pool:
                for p, why in zip(todo, pool.map(self._try, todo)):
                    if why is None:
                        failing.pop(p["url"])
                    else:
                        failing[p["url"]] = why
            if not failing:
                break
        if failing and self.control is not None:
            why = self._try(self.control)
            if why is not None:
                raise RuntimeError(f"probe: {len(failing)} of {len(self.probes)} probes failed, and so did the "
                                   f"control {self.control['url']} ({why}). This machine reaches nothing, so the read "
                                   "says nothing about your service")
        alerts = [self._alert(p, failing[p["url"]]) for p in self.probes if p["url"] in failing]
        return Reading(sorted(alerts, key=lambda a: a.key), len(self.probes))

    def cleared(self, since, until) -> list[Alert]:
        return []

    # --- the parts -----------------------------------------------------------------------------------------------
    def _try(self, p: dict) -> str | None:
        """None when the address answered as expected, else what it did instead."""
        try:
            status, _, body = self.transport("GET", p["url"], {"User-Agent": "mandately-probe"}, None)
        except Exception as e:  # noqa: BLE001 - no answer is the finding
            return f"no answer ({str(e)[:160]})"
        if status != p["status"]:
            return f"answered {status}, expected {p['status']}"
        if p["expect"] and p["expect"] not in (body or b"")[:READ].decode("utf-8", "replace"):
            return f"answered {status} without \"{p['expect']}\""
        return None

    def _alert(self, p: dict, why: str) -> Alert:
        return Alert(key=f"probe:{p['url']}", name=p["name"], summary=f"{p['url']} {why}, {self.tries} tries in a row.",
                     labels={"url": p["url"]}, links=[p["url"]])
