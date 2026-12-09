# SPDX-License-Identifier: Apache-2.0
"""Sentry's issues as alerts: the unresolved issues in one environment that are new, regressed or escalating now, and
those that began and were resolved between two passes. Its one write is the resolve, with a token of its own.

Connection (`.mandately/connections.yml`, section `alerts`, kind `sentry`; these keys, beside the incident settings
core.incidents reads):
    org          the organisation's slug, as in its Sentry address
    url          the Sentry the team expects; checked, never followed: the token goes only to SENTRY_URL (else
                 https://sentry.io), the server it was issued for, and a different `url` here stops the connection
    environment  the environment read, `production` unless the team says otherwise. A development, test or local
                 environment stops the connection: its errors never fire
    projects     the project slugs read, such as [api, web]; else every project of the organisation
    since        a time, such as 2026-11-16: an issue that began firing before it opens nothing, until it regresses or
                 escalates. The baseline, set to the day the team starts
The token is SENTRY_AUTH_TOKEN, a token that may read the organisation, its projects and their issues (scopes
org:read, project:read, event:read), with SENTRY_URL beside it when it is not sentry.io, both on the machine and never
in the repository. The resolve's is SENTRY_RESOLVE_TOKEN (Issue & Event: write), never the read token, sent to the same
server: optional, as the reads work without it (core.incidents names it once when resolving fails for want of it).

What it reads:
    firing      /api/0/organizations/<org>/issues/ (is:unresolved, the environment, the last 24 hours): each issue whose
                substatus is new, regressed or escalating fires, keyed `sentry:<issue id>`. It starts when Sentry first
                saw it (new), or at its newest regression or escalation, read from the issue's activity
                (/api/0/organizations/<org>/issues/<id>/). It stops when the issue is resolved or archived, when Sentry
                calls it ongoing again (7 days after it was new or regressed, or once an escalation passes), or after
                24 hours without an event. `rules` is the number of projects read
    cleared     the same list, is:resolved, with an event inside the window: each issue that began firing and was
                resolved inside it, so a short one between two passes is still seen
Each alert carries the issue's short id and title, its level as the severity, its culprit, the labels project,
environment, level and substatus, and its link in Sentry.

What it writes (`resolves`, adapters.base Alerts):
    resolve     /api/0/organizations/<org>/issues/<id>/ PUT status resolved in the next release, or plainly when the
                project has no release to base that on (Sentry answers 400), so a comeback arrives as `regressed`.
                core.incidents calls it when an incident closes as done (CP tools/sentry_alerts.py:18-22, :231-247
                `put_resolve`, STK-2059)

Carried over from the control plane's Sentry poller, which keeps memory between passes; a source keeps none:
    baseline    issues already unresolved at the start open nothing until they regress: here `since`, a setting
    burst       more than 3 new issues in one pass opening one incident for all of them: the incident settings'
                `max_open` (core.incidents), off by default, so each issue is its own incident

A failed read raises: a read that fails is never an empty one.
"""
from __future__ import annotations

import os
import urllib.parse
from datetime import date, datetime, time, timezone
from typing import Iterator, Mapping

from mandately.adapters.base import Alert, Reading
from mandately.adapters.http import Client, HttpError, NotConnected, Transport, origin
from mandately.adapters import needs

ADAPTER = "SentryAlerts"
SETTINGS = ("org", "url", "environment", "projects", "since")   # connections.yml's keys for the source; never a token
NEEDS = (needs.Variable("SENTRY_AUTH_TOKEN"), needs.Variable("SENTRY_URL", required=False),     # adapters/needs.py
         needs.Variable("SENTRY_RESOLVE_TOKEN", required=False))
HOME = "https://sentry.io"
ENVIRONMENT = "production"
QUIET = ("dev", "development", "test", "testing", "local")      # environments that never fire
FIRING = ("new", "regressed", "escalating")                     # the substatuses that fire
STARTS = {"regressed": "set_regression", "escalating": "set_escalating"}     # the activity that starts each firing
PERIOD = "24h"              # an issue with no event in this long stops firing
LIMIT = 100                 # issues per page
MAX_PAGES = 10              # pages per list: 1,000 issues, past which the read stops rather than run on


def _ts(s: object) -> datetime | None:
    if not s:
        return None
    t = datetime.fromisoformat(str(s).replace("Z", "+00:00"))
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def _since(v: object) -> datetime | None:
    """The `since` setting as a time with its timezone: a date is its start, in UTC."""
    if v is None:
        return None
    if isinstance(v, datetime):
        return v if v.tzinfo else v.replace(tzinfo=timezone.utc)
    if isinstance(v, date):
        return datetime.combine(v, time(), timezone.utc)
    try:
        return _since(datetime.fromisoformat(str(v).replace("Z", "+00:00")))
    except ValueError:
        raise NotConnected("sentry: `since` is a date or a time, such as 2026-11-16") from None


def _next(link: str | None) -> str | None:
    """The next page of a Sentry list. Sentry always sends a `rel="next"` link, with `results="false"` on the last
    page, so the link alone never ends the list."""
    for part in (link or "").split(","):
        url, _, rest = part.partition(";")
        if 'rel="next"' in rest and 'results="true"' in rest:
            return url.strip().strip("<>")
    return None


class SentryAlerts:
    name = "sentry"
    resolves = True             # it offers `resolve` (adapters.base Alerts)

    def __init__(self, org: str | None = None, url: str | None = None, environment: str = ENVIRONMENT,
                 projects: list | None = None, since: object = None, token: str | None = None,
                 transport: Transport | None = None, env: Mapping[str, str] | None = None,
                 resolve_token: str | None = None) -> None:
        env = os.environ if env is None else env
        if not isinstance(org, str) or not org.strip():
            raise NotConnected("sentry: `org` names your Sentry organisation, by its slug")
        if not isinstance(environment, str) or not environment.strip():
            raise NotConnected("sentry: `environment` is the environment to read, such as production")
        if environment.strip().lower() in QUIET:
            raise NotConnected(f"sentry: `environment` is {environment}. Errors in development, test and local "
                               "environments never become incidents: name the environment your users reach")
        if projects is not None and (not isinstance(projects, list) or not projects or
                                     not all(isinstance(p, str) and p for p in projects)):
            raise NotConnected("sentry: `projects` is a list of project slugs, such as [api, web]")
        self.org, self.environment = org.strip(), environment.strip()
        self.projects = None if projects is None else list(projects)
        self.since = _since(since)
        if token is not None:                       # given in code: the caller pairs it with its server
            home = url or env.get("SENTRY_URL") or HOME
        else:
            token, home = env.get("SENTRY_AUTH_TOKEN"), env.get("SENTRY_URL") or HOME
        if not token:
            raise NotConnected("sentry: no token. Set SENTRY_AUTH_TOKEN, a token that may read your organisation, its "
                               "projects and their issues, and SENTRY_URL when your Sentry is not sentry.io")
        if url and origin(url) != origin(home):
            raise NotConnected(f"sentry: connections.yml names {origin(url)}, but your Sentry token is for "
                               f"{origin(home)}. A token goes only to the server it was issued for: set SENTRY_URL "
                               "with SENTRY_AUTH_TOKEN on this machine")
        self.base = home.rstrip("/")
        self.http = Client(self.base, {"Authorization": f"Bearer {token}"}, transport)
        resolve_token = resolve_token if resolve_token is not None else env.get("SENTRY_RESOLVE_TOKEN")
        self.writer = Client(self.base, {"Authorization": f"Bearer {resolve_token}"}, transport) if resolve_token \
            else None           # the resolve's own token, to the same server; None: nothing is written

    # --- writing -------------------------------------------------------------------------------------------------
    def resolve(self, key: str) -> str:
        """Resolve the Sentry issue of the alert `key` (`sentry:<issue id>`): in the next release, or plainly when its
        project has no release to base that on (Sentry answers 400). -> "in the next release" | "resolved". Raises on
        any other failure, and NotConnected without SENTRY_RESOLVE_TOKEN."""
        if self.writer is None:
            raise NotConnected("sentry: no write token, so nothing was resolved. Set SENTRY_RESOLVE_TOKEN, a token "
                               "that may write your organisation's issues (Issue & Event: write), beside "
                               "SENTRY_AUTH_TOKEN")
        sid = key.removeprefix("sentry:")
        if sid == key or not sid:
            raise ValueError(f"sentry: {key} is no Sentry alert's key")
        url = self.writer.url(f"/api/0/organizations/{self._org()}/issues/{urllib.parse.quote(sid, safe='')}/")
        try:
            self.writer.request(url, "PUT", {"status": "resolved", "statusDetails": {"inNextRelease": True}})
            return "in the next release"
        except HttpError as e:
            if e.status != 400:
                raise
        self.writer.request(url, "PUT", {"status": "resolved", "statusDetails": {}})
        return "resolved"

    # --- reading -------------------------------------------------------------------------------------------------
    def firing(self) -> Reading:
        ids = self._projects()
        out: dict[str, Alert] = {}
        if ids:
            for i in self._issues(ids, {"query": "is:unresolved", "statsPeriod": PERIOD}):
                sub = str(i.get("substatus") or "")
                if sub not in FIRING:
                    continue
                started = self._started(i, sub, None)
                if self.since and started and started < self.since:
                    continue                        # the baseline: it began firing before the team started
                alert = self._alert(i, started, None)
                out.setdefault(alert.key, alert)
        return Reading(sorted(out.values(), key=lambda a: a.key), len(ids))

    def cleared(self, since: datetime, until: datetime) -> list[Alert]:
        ids = self._projects()
        out: dict[str, Alert] = {}
        if ids:
            q = {"query": "is:resolved", "start": since.isoformat(), "end": until.isoformat()}
            for i in self._issues(ids, q):
                activity = self._activity(i)
                ended = _newest(activity, lambda t: t.startswith("set_resolved"), until)
                if ended is None or not since <= ended < until:
                    continue
                started = self._started(i, "", ended, activity)
                if started is None or not since <= started <= ended:
                    continue                        # it began firing before the window: a pass saw it firing
                if self.since and started < self.since:
                    continue
                alert = self._alert(i, started, ended)
                out.setdefault(alert.key, alert)
        return sorted(out.values(), key=lambda a: (a.ended, a.key))

    # --- the parts -----------------------------------------------------------------------------------------------
    def _projects(self) -> list[str]:
        """The ids of the projects read: those named in `projects`, else every one. A named project Sentry does not
        show stops the read: renamed or out of the token's reach, it is never read as quiet."""
        rows = [p for p in self._pages(f"/api/0/organizations/{self._org()}/projects/", {}) if isinstance(p, dict)]
        if self.projects is None:
            return [str(p["id"]) for p in rows if p.get("id") is not None]
        by_slug = {p.get("slug"): str(p["id"]) for p in rows if p.get("id") is not None}
        missing = [s for s in self.projects if s not in by_slug]
        if missing:
            raise RuntimeError(f"sentry: the organisation {self.org} shows no project {', '.join(missing)} to this "
                               "token. Check `projects` in connections.yml and the token's access")
        return [by_slug[s] for s in self.projects]

    def _issues(self, ids: list[str], q: dict) -> Iterator[dict]:
        params = {**q, "environment": self.environment, "project": ids, "sort": "date", "limit": LIMIT}
        for i in self._pages(f"/api/0/organizations/{self._org()}/issues/", params):
            if isinstance(i, dict) and i.get("id") is not None:
                yield i

    def _pages(self, path: str, params: dict) -> Iterator[object]:
        url: str | None = self.http.url(path) + ("?" + urllib.parse.urlencode(params, doseq=True) if params else "")
        for _ in range(MAX_PAGES):
            if not url:
                return
            data, headers = self.http.request(url)
            if not isinstance(data, list):
                raise RuntimeError(f"sentry: {path} did not answer with a list ({str(data)[:200]})")
            yield from data
            url = _next(headers.get("link"))
        if url:
            raise RuntimeError(f"sentry: {path} has more than {MAX_PAGES * LIMIT} rows; name fewer `projects`")

    def _activity(self, issue: dict) -> list:
        body = self.http.get(f"/api/0/organizations/{self._org()}/issues/{urllib.parse.quote(str(issue['id']))}/")
        return list((body or {}).get("activity") or []) if isinstance(body, dict) else []

    def _started(self, issue: dict, substatus: str, before: datetime | None, activity: list | None = None) \
            -> datetime | None:
        """When this firing began: first seen for a new issue, else its newest regression or escalation. For a
        resolved issue (no substatus), whichever came last before it was resolved."""
        first = _ts((issue.get("lifetime") or {}).get("firstSeen") or issue.get("firstSeen"))
        if substatus == "new":
            return first
        if activity is None:
            activity = self._activity(issue)
        kinds = [STARTS[substatus]] if substatus in STARTS else list(STARTS.values())
        again = _newest(activity, lambda t: t in kinds, before)
        if substatus in STARTS:
            return again
        return max((t for t in (first, again) if t is not None), default=None)

    def _org(self) -> str:
        return urllib.parse.quote(self.org, safe="")

    def _alert(self, i: dict, started: datetime | None, ended: datetime | None) -> Alert:
        short = str(i.get("shortId") or i["id"])
        title = str(i.get("title") or "")
        project = (i.get("project") or {}).get("slug") or ""
        labels = {"project": str(project), "environment": self.environment, "level": str(i.get("level") or ""),
                  "substatus": str(i.get("substatus") or i.get("status") or "")}
        return Alert(key=f"sentry:{i['id']}", name=f"{short} {title}".strip()[:200], severity=str(i.get("level") or ""),
                     summary=str(i.get("culprit") or title), labels={k: v for k, v in labels.items() if v},
                     links=[str(i["permalink"])] if i.get("permalink") else [], started=started, ended=ended)


def _newest(activity: list, kind, before: datetime | None) -> datetime | None:
    """The time of the newest activity of a `kind` (a test on its type), at or before `before` when given."""
    times = [t for a in activity if isinstance(a, dict) and kind(str(a.get("type") or ""))
             for t in [_ts(a.get("dateCreated"))] if t is not None and (before is None or t <= before)]
    return max(times, default=None)
