# SPDX-License-Identifier: Apache-2.0
"""Grafana's alerts, read only: the alert rules firing now, and those that fired and cleared between two passes.

Connection (`.mandately/connections.yml`, section `alerts`, kind `grafana`; these keys, beside the incident settings
core.incidents reads):
    url         the Grafana the team expects; checked, never followed: the token goes only to GRAFANA_URL, the server
                it was issued for, and a different `url` here stops the connection
    key_labels  the labels that tell one alert of a rule from another, such as [environment]; else every label but
                Grafana's own (alertname, grafana_folder and those starting with `__`)
The token is GRAFANA_TOKEN, a service account's token that may read alert rules, with GRAFANA_URL beside it, both on
the machine and never in the repository.

What it reads:
    firing      /api/prometheus/grafana/api/v1/rules: each rule instance in state Alerting or Error (Alerting
                (NoData) and Error (Error) included), keyed by the rule's uid and its labels
    cleared     /api/v1/rules/history: each instance that went into Alerting or Error and back inside the window, so a
                short alert between two passes is still seen. An exit with no entry before it (the history can lose a
                line) counts too, with no start
Each alert carries its rule's name, the `severity` label, the `summary` annotation (else `description`), its labels,
and links: the rule in Grafana, its dashboard panel, and `runbook_url` when the rule has one.

A failed read raises: Grafana Cloud wakes a hibernating instance on a request and answers 503 meanwhile, which the
client retries, and a read that still fails is never an empty one.
"""
from __future__ import annotations

import os
import urllib.parse
from datetime import datetime, timezone
from typing import Iterable, Mapping

from mandately.adapters.base import Alert, Reading
from mandately.adapters.http import Client, NotConnected, Transport, origin
from mandately.adapters import needs

ADAPTER = "GrafanaAlerts"
SETTINGS = ("url", "key_labels")         # connections.yml's keys for the source; never a token
NEEDS = (needs.Variable("GRAFANA_URL"), needs.Variable("GRAFANA_TOKEN"))     # adapters/needs.py
FIRING = ("Alerting", "Error")           # instance states; "Alerting (NoData)" starts with Alerting
OWN_LABELS = ("alertname", "grafana_folder")
HISTORY_LIMIT = 1000


def _ts(s: str | None) -> datetime | None:
    """A Grafana time, or None for none (Grafana writes 0001-01-01 for an instance that never fired)."""
    if not s or s.startswith("0001-"):
        return None
    t = datetime.fromisoformat(s.replace("Z", "+00:00"))
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def _ms(ms: int) -> datetime:
    return datetime.fromtimestamp(ms / 1000, timezone.utc)


def _firing(state: object) -> bool:
    return str(state or "").startswith(FIRING)


class GrafanaAlerts:
    name = "grafana"

    def __init__(self, url: str | None = None, key_labels: list | None = None, token: str | None = None,
                 transport: Transport | None = None, env: Mapping[str, str] | None = None) -> None:
        env = os.environ if env is None else env
        if key_labels is not None and (not isinstance(key_labels, list) or
                                       not all(isinstance(k, str) and k for k in key_labels)):
            raise NotConnected("grafana: `key_labels` is a list of label names, like [environment]")
        self.key_labels = None if key_labels is None else list(key_labels)
        if token is not None:                       # given in code: the caller pairs it with its server
            home = url or env.get("GRAFANA_URL") or ""
        else:
            token, home = env.get("GRAFANA_TOKEN"), env.get("GRAFANA_URL") or ""
        if not token or not home:
            raise NotConnected("grafana: no token. Set GRAFANA_URL and GRAFANA_TOKEN, a service account's token that "
                               "may read alert rules")
        if url and origin(url) != origin(home):
            raise NotConnected(f"grafana: connections.yml names {origin(url)}, but your Grafana token is for "
                               f"{origin(home)}. A token goes only to the server it was issued for: set GRAFANA_URL "
                               "with GRAFANA_TOKEN on this machine")
        self.base = home.rstrip("/")
        self.http = Client(self.base, {"Authorization": f"Bearer {token}"}, transport)
        self._rules: dict[str, dict] | None = None

    # --- reading -------------------------------------------------------------------------------------------------
    def firing(self) -> Reading:
        groups = self._groups()
        out: dict[str, Alert] = {}
        rules = 0
        for g in groups:
            for r in g.get("rules") or []:
                if r.get("type") not in (None, "alerting"):
                    continue                        # a recording rule never fires
                rules += 1
                for a in r.get("alerts") or []:
                    if _firing(a.get("state")):
                        alert = self._alert(r, a.get("labels") or {}, a.get("annotations") or {},
                                            _ts(a.get("activeAt")), None)
                        out.setdefault(alert.key, alert)
        return Reading(sorted(out.values(), key=lambda x: x.key), rules)

    def cleared(self, since: datetime, until: datetime) -> list[Alert]:
        if self._rules is None:
            self._groups()
        q = {"from": int(since.timestamp()), "to": int(until.timestamp()) + 1, "limit": HISTORY_LIMIT}
        frame = self.http.get("/api/v1/rules/history", q) or {}
        values = (frame.get("data") or {}).get("values") or [[], []]
        entries = sorted(((int(t), ln) for t, ln in zip(values[0], values[1]) if isinstance(ln, dict)),
                         key=lambda e: e[0])
        out: dict[tuple, Alert] = {}
        entered: dict[tuple, datetime] = {}
        for ms, ln in entries:
            at = _ms(ms)
            if not since <= at < until:
                continue
            inst = (ln.get("ruleUID"), ln.get("fingerprint") or "")
            now, before = _firing(ln.get("current")), _firing(ln.get("previous"))
            if now and not before:
                entered[inst] = at
            elif before and not now:
                started = entered.pop(inst, None)
                r = self._rules.get(str(inst[0])) or {"uid": inst[0], "name": ln.get("ruleTitle") or str(inst[0])}
                alert = self._alert(r, ln.get("labels") or {}, {}, started, at)
                out[(alert.key, at)] = alert
        return sorted(out.values(), key=lambda x: (x.ended, x.key))

    # --- the parts -----------------------------------------------------------------------------------------------
    def _groups(self) -> list[dict]:
        body = self.http.get("/api/prometheus/grafana/api/v1/rules") or {}
        if not isinstance(body, dict) or body.get("status") not in (None, "success"):
            raise RuntimeError(f"grafana: the rules read did not succeed ({str(body)[:200]})")
        groups = (body.get("data") or {}).get("groups") or []
        self._rules = {str(r.get("uid")): r for g in groups for r in g.get("rules") or [] if r.get("uid")}
        return groups

    def key(self, uid: str, labels: Mapping[str, str]) -> str:
        """The rule's uid and the labels that tell its alerts apart: `abc12{environment=production}`."""
        names = self.key_labels if self.key_labels is not None else \
            [k for k in labels if k not in OWN_LABELS and not k.startswith("__")]
        shown = ",".join(f"{k}={labels[k]}" for k in sorted(names) if k in labels)
        return f"{uid}{{{shown}}}" if shown else str(uid)

    def _alert(self, rule: dict, labels: dict, annotations: dict, started: datetime | None,
               ended: datetime | None) -> Alert:
        labels = {**(rule.get("labels") or {}), **labels}
        ann = {**(rule.get("annotations") or {}), **annotations}
        uid = str(rule.get("uid") or rule.get("name"))
        return Alert(key=self.key(uid, labels), name=str(rule.get("name") or labels.get("alertname") or uid),
                     severity=str(labels.get("severity") or ""),
                     summary=str(ann.get("summary") or ann.get("description") or ""),
                     labels={str(k): str(v) for k, v in labels.items() if not str(k).startswith("__")},
                     links=list(self._links(uid, ann)), started=started, ended=ended)

    def _links(self, uid: str, ann: Mapping[str, str]) -> Iterable[str]:
        yield f"{self.base}/alerting/grafana/{urllib.parse.quote(uid, safe='')}/view"
        dash = ann.get("__dashboardUid__")
        if dash:
            panel = ann.get("__panelId__")
            yield f"{self.base}/d/{urllib.parse.quote(str(dash), safe='')}" + (f"?viewPanel={panel}" if panel else "")
        if ann.get("runbook_url"):
            yield str(ann["runbook_url"])
