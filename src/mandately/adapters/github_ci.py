# SPDX-License-Identifier: Apache-2.0
"""The CI jobs a team ran on GitHub Actions, by UTC day: the jobs on each runner of your own and their hours, and the
jobs GitHub hosted with the minutes GitHub bills for them, by workflow (STK-3601). Measures, never a bill: GitHub's
bill is the github_actions connection's.

Connection (`.mandately/connections.yml`, section `spend`, kind `github_ci`; these keys):
    repos       the repositories whose workflow runs are read, as owner/name, such as [acme/app, acme/api]
    runners     optional: each runner of your own by a name of your own and the start of its jobs' labels, such as
                {azure: azure}: a job with a label that starts so ran there. Every other job ran on a runner GitHub
                hosts
The token is the GitHub App's when MANDATELY_GITHUB_APP_ID and MANDATELY_GITHUB_APP_KEY are set, as the git
connection's (adapters/github.py), so the read keeps to the App's own rate limit; else GITHUB_TOKEN, else GH_TOKEN, with
GITHUB_API_URL beside it (else https://api.github.com), on the machine and never in the repository. It needs read
access to the repositories' Actions.

What it reads:
    usage       for each whole UTC day that ends inside [since, until): each repository's completed workflow runs
                created that day (GET /repos/{repo}/actions/runs, split until each read is under GitHub's cap of 1000)
                and each run's jobs (GET /repos/{repo}/actions/runs/{id}/jobs), AT_ONCE runs at a time; a read that
                fails stops the reads still to start. A skipped job, or one with no start or end, is not counted. An
                estimate per day for each of `runners` (its key, with `jobs` and `hours`, the jobs' time from start to
                end, 0 on a day with none), and one for each workflow that ran on GitHub's runners (key
                `github:<the workflow's name>`, with `jobs` and `minutes`, each job's time rounded up to the minute, as
                GitHub bills it). No price: the cost is None. A day is read once, when it is whole
                (`final = True`), so a run still going when its day was read is not counted
    set_limit   none: a measure has no limit (`limits = False`)

Mined from the control plane's cost watch (its `tools/cost_watch.py` at its retirement: `read_ci_jobs` :1259 and
`_ci_runs` :1243 the read, `ci_lanes` :1073 the lanes, :1652-1664 the facts `ci_jobs`, `ci_hours` and `ci_min`). It read
the 24 hours before its 05:00 act and dated them the day before; this reads that day whole, so a day's figures are the
UTC day's. It read every repository of its organization that was not archived; here your rules name them. Its runner
label `azure` was code; here it is your rules.
"""
from __future__ import annotations

import math
import os
import re
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from typing import Callable, Mapping, Sequence

from mandately.adapters.base import Bill, utc_days
from mandately.adapters.http import Client, NotConnected, Transport, next_link
from mandately.adapters import needs

ADAPTER = "GitHubCISpend"
SETTINGS = ("repos", "runners")                 # connections.yml's keys for the source; never a token
NEEDS = (needs.Variable("GITHUB_TOKEN", also=("GH_TOKEN",), required=False),
         needs.Variable("GITHUB_API_URL", required=False),
         needs.Permission("actions", "read", ("GET /repos/{repo}/actions/runs",
                                              "GET /repos/{repo}/actions/runs/{id}/jobs")))
API = "https://api.github.com"
REPO = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
CAP = 1000                                      # GitHub gives at most this many results for one search of runs
PER_PAGE = 100
HOSTED = "github:"                              # the key of a workflow's jobs on GitHub's runners: github:<workflow>
# The runs whose jobs are read at once. One at a time, a day of about 600 runs held the watch's pass 10 minutes, and
# its first read, 6 days, an hour (2026-11-17: 3,759 calls, 0.98 s each). GitHub's own client (octokit's throttling
# plugin) runs at most 10 at once; at about a second a call, 8 make some 480 a minute, under the 900 points a minute
# of GitHub's secondary limit. A limit reached is waited out by the client (adapters/http.py).
AT_ONCE = 8


def _at(text: object) -> datetime | None:
    try:
        at = datetime.fromisoformat(str(text or "").replace("Z", "+00:00"))
    except ValueError:
        return None
    return at if at.tzinfo else at.replace(tzinfo=timezone.utc)


def _stamp(at: datetime) -> str:
    return at.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class GitHubCISpend:
    name = "github-ci"
    estimates = True                            # measures of the team's own, never a bill a budget counts
    final = True                                # a whole day's runs are read once
    limits = False                              # no limit to set
    period = "day"                              # an estimate per UTC day
    budgets: Mapping[str, str] = {}

    def __init__(self, repos: Sequence[str] | None = None, runners: Mapping[str, str] | None = None,
                 transport: Transport | None = None, env: Mapping[str, str] | None = None,
                 clock: Callable[[], datetime] | None = None) -> None:
        env = os.environ if env is None else env
        if not isinstance(repos, (list, tuple)) or not repos or not all(isinstance(r, str) and REPO.match(r)
                                                                         for r in repos):
            raise NotConnected("github_ci: `repos` lists the repositories whose CI jobs are read, as owner/name, "
                               "like [acme/app]")
        runners = {} if runners is None else runners
        if not isinstance(runners, Mapping) or not all(isinstance(k, str) and k and not k.startswith(HOSTED)
                                                       and isinstance(v, str) and v for k, v in runners.items()):
            raise NotConnected("github_ci: `runners` maps each runner of your own, by a name of your own, to the "
                               "start of its jobs' labels, like {azure: azure}")
        from mandately.adapters.github import APP_ID, GitHubApp    # the git connection's App, when it has one
        api = (env.get("GITHUB_API_URL") or API).rstrip("/")
        app, token = None, env.get("GITHUB_TOKEN") or env.get("GH_TOKEN")
        if env.get(APP_ID):
            app, token = GitHubApp.from_env(env, api, transport), "github-app"
            app.repo = str(repos[0])
        if not token:
            raise NotConnected("github_ci: no token. Give Mandately the GitHub App, or set GITHUB_TOKEN, a token "
                               "that may read the repositories' Actions, with GITHUB_API_URL beside it for GitHub "
                               "Enterprise")
        self.repos, self.runners = [str(r) for r in repos], dict(runners)
        self.http = Client(api, {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
                                 "X-GitHub-Api-Version": "2022-11-28"}, transport)
        # the App's token, read before each call; the reads run at once, so one near its end may be made twice, and
        # both hold
        self.http.auth = app.token if app is not None else None
        self.clock = clock or (lambda: datetime.now(timezone.utc))

    # --- reading -------------------------------------------------------------------------------------------------
    def usage(self, since: datetime, until: datetime) -> list[Bill]:
        """The jobs of each whole UTC day that starts inside [since, until) and ended by now, by runner and by
        workflow."""
        end = min(until, self.clock())
        out = []
        pool = ThreadPoolExecutor(AT_ONCE, thread_name_prefix="github-ci")
        try:
            for lo, hi in utc_days(since, end):
                if hi - lo < timedelta(days=1):
                    continue                    # a day not yet whole: read once it is
                runs = [(repo, run) for repo in self.repos for run in self._runs(repo, lo, hi - timedelta(seconds=1))]
                out += self._day([j for jobs in pool.map(lambda r: self._jobs(*r), runs) for j in jobs], lo, hi)
        finally:
            pool.shutdown(cancel_futures=True)  # after a read that failed, the reads still to start never do
        return sorted(out, key=lambda b: (b.since, b.key))

    def set_limit(self, key: str, amount: float) -> float:
        raise NotImplementedError("github_ci: a measure has no limit")

    # --- the parts -----------------------------------------------------------------------------------------------
    def _day(self, jobs: list[dict], lo: datetime, hi: datetime) -> list[Bill]:
        """One day's jobs as estimates: each runner of the rules (`runners`) with its jobs and hours, and each workflow
        on GitHub's runners with its jobs and billed minutes (the control plane's `ci_lanes`)."""
        own = {k: [0, 0.0] for k in self.runners}
        hosted: dict[str, list] = {}
        for j in jobs:
            start, done = _at(j.get("started_at")), _at(j.get("completed_at"))
            if j.get("conclusion") == "skipped" or start is None or done is None:
                continue
            sec = max(0.0, (done - start).total_seconds())
            labels = [str(lb) for lb in j.get("labels") or []]
            runner = next((k for k, pre in self.runners.items() if any(lb.startswith(pre) for lb in labels)), None)
            if runner is not None:
                own[runner][0] += 1
                own[runner][1] += sec / 3600
            else:
                h = hosted.setdefault(HOSTED + str(j.get("workflow") or "?"), [0, 0])
                h[0] += 1
                h[1] += math.ceil(sec / 60)
        return [Bill(key=k, since=lo, until=hi, cost=None, currency="USD", parts={"jobs": n, "hours": round(h, 6)})
                for k, (n, h) in own.items()] + \
            [Bill(key=k, since=lo, until=hi, cost=None, currency="USD", parts={"jobs": n, "minutes": m})
             for k, (n, m) in hosted.items()]

    def _items(self, path: str, field: str, params: dict, cap: int | None = None) -> list[dict]:
        """Every item under `field` of a list GitHub pages by Link header, up to `cap`."""
        url: str | None = self.http.url(path, {**params, "per_page": PER_PAGE})
        out: list[dict] = []
        while url:
            data, headers = self.http.request(url)
            got = (data or {}).get(field) if isinstance(data, dict) else None
            if not isinstance(got, list):
                raise RuntimeError(f"github_ci: {path} answered with no {field}")
            out += [x for x in got if isinstance(x, dict)]
            if cap is not None and len(out) >= cap:
                return out[:cap]
            url = next_link(headers.get("link"))
        return out

    def _runs(self, repo: str, first: datetime, last: datetime) -> list[dict]:
        """The completed runs created in the inclusive range of seconds, split until each read is under GitHub's cap
        (the control plane's `_ci_runs`)."""
        runs = self._items(f"/repos/{repo}/actions/runs", "workflow_runs",
                           {"status": "completed", "created": f"{_stamp(first)}..{_stamp(last)}"}, CAP)
        if len(runs) < CAP:
            return runs
        seconds = int((last - first).total_seconds())
        if seconds <= 0:
            raise RuntimeError(f"github_ci: {repo} has {len(runs)} workflow runs in {_stamp(first)}, GitHub's cap: "
                               "the count would be too low")
        mid = first + timedelta(seconds=seconds // 2)
        return self._runs(repo, first, mid) + self._runs(repo, mid + timedelta(seconds=1), last)

    def _jobs(self, repo: str, run: dict) -> list[dict]:
        """A run's jobs, each with its workflow's name."""
        jobs = self._items(f"/repos/{repo}/actions/runs/{urllib.parse.quote(str(run.get('id')), safe='')}/jobs",
                           "jobs", {})
        return [{**j, "workflow": run.get("name") or "?"} for j in jobs]
