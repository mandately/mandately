"""The board's and git's HTTP answers, made up in the shapes Multica's API and GitHub's REST API returned on 2026-11-03:
a fake transport (`Fake`) serving canned routes, Multica's (`multica_routes`, `board`) and GitHub's (`GH`, `forge`).

The adapter tests (test_adapters.py) read them, and so do the tests of everything that reads a board or a forge. They
live here, not in test_adapters.py, so a test that takes them imports only the two connections, never what
test_adapters.py's own tests import (STK-3765).
"""
from __future__ import annotations

import hashlib
import json
import urllib.parse
from datetime import datetime, timedelta, timezone

from mandately.adapters import github, multica

T0 = datetime(2026, 11, 16, 9, 0, tzinfo=timezone.utc)
SINCE, UNTIL = T0, T0 + timedelta(days=1)
# A read of the fixture's history happens a year after it. A GitHub forge reads open pull requests' heads only when the
# window holds its clock's now (github.py `_heads`), and its clock defaults to the real one, so on 2026-11-16 the real
# now fell inside SINCE..UNTIL and 7 tests read heads they did not expect (STK-3691).
LATER = T0 + timedelta(days=365)


def github_forge(**kw) -> github.GitHubForge:
    """Every GitHub forge of these tests: its clock stands at LATER, unless a live-read test passes its own."""
    kw.setdefault("clock", lambda: LATER)
    return github.GitHubForge(**kw)


def at(minutes: float) -> str:
    return (T0 + timedelta(minutes=minutes)).strftime("%Y-%m-%dT%H:%M:%SZ")


class Fake:
    """A transport serving canned JSON by path. A route is a value, or a function of the query; a GitHub list route
    may be a list of pages, linked by `page`. GitHub's GraphQL query for pull requests is answered from the same REST
    routes, as GitHub would answer it, so every GitHub test reads the same history either way."""

    def _all(self, path, q=None):
        r = self.routes.get(path)
        r = r(q or {}) if callable(r) else r
        return [x for page in r.pages for x in page] if isinstance(r, Pages) else (r or [])

    def graphql(self, req):
        v = req["variables"]
        repo = f"{v['owner']}/{v['name']}"
        if "history(" in req["query"]:
            return self._history(repo)
        if "deployments(" in req["query"]:
            return self._deployments(repo)
        rows = self._all(f"/repos/{repo}/pulls", {"state": "all"})
        start = int(v.get("after") or 0)
        page = rows[start:start + v["first"]]
        return {"data": {"repository": {"pullRequests": {
            "nodes": [self._node(repo, pr) for pr in page],
            "pageInfo": {"hasNextPage": start + len(page) < len(rows), "endCursor": str(start + len(page))}}}}}

    def _deployments(self, repo):
        def who(u):
            return None if not u else {"__typename": "Bot" if u.get("type") == "Bot" else "User",
                                       "login": u["login"].removesuffix("[bot]")}
        nodes = [{"databaseId": d["id"], "environment": d.get("environment"), "commitOid": d.get("sha"),
                  "createdAt": d.get("created_at"), "creator": who(d.get("creator")),
                  "statuses": {"nodes": [{"state": st["state"].upper(), "createdAt": st["created_at"],
                                          "logUrl": st.get("log_url")}
                                         for st in self._all(f"/repos/{repo}/deployments/{d['id']}/statuses")]}}
                 for d in self._all(f"/repos/{repo}/deployments")]
        return {"data": {"repository": {"deployments": {"nodes": nodes,
                                                         "pageInfo": {"hasNextPage": False, "endCursor": None}}}}}

    def _history(self, repo):
        nodes = []
        for c in self._all(f"/repos/{repo}/commits"):
            a, git = c.get("author"), c["commit"]["author"]
            bot = bool(a) and a.get("type") == "Bot"
            nodes.append({
                "oid": c["sha"], "committedDate": c["commit"]["committer"]["date"], "message": c["commit"]["message"],
                "author": {"email": f"7+{a['login']}@users.noreply.github.com" if bot else git.get("email"),
                           "name": git.get("name"), "user": {"login": a["login"]} if a and not bot else None},
                "parents": {"nodes": [{"oid": p["sha"]} for p in (c.get("parents") or [])[:1]]},
                "associatedPullRequests": {"nodes": [
                    {"mergedAt": p.get("merged_at"), "baseRefName": (p.get("base") or {}).get("ref")}
                    for p in self._all(f"/repos/{repo}/commits/{c['sha']}/pulls")]}})
        return {"data": {"repository": {"ref": {"target": {"history": {
            "nodes": nodes, "pageInfo": {"hasNextPage": False, "endCursor": None}}}}}}}

    def _node(self, repo, pr):
        n = pr["number"]

        def who(u):
            if not u:
                return None
            bot = u.get("type") == "Bot"
            return {"__typename": "Bot" if bot else "User",
                    "login": u["login"].removesuffix("[bot]") if bot else u["login"]}
        files = self._all(f"/repos/{repo}/pulls/{n}/files")
        commits = self._all(f"/repos/{repo}/pulls/{n}/commits")
        reviews = self._all(f"/repos/{repo}/pulls/{n}/reviews")
        events = self._all(f"/repos/{repo}/issues/{n}/events")
        detail = self.routes.get(f"/repos/{repo}/pulls/{n}") or {}
        issue = self.routes.get(f"/repos/{repo}/issues/{n}") or {}
        timeline = [{"__typename": "ReviewDismissedEvent", "createdAt": e["created_at"], "actor": who(e.get("actor")),
                     "review": {"databaseId": e["dismissed_review"]["review_id"]}}
                    for e in events if e.get("event") == "review_dismissed"]
        if pr.get("closed_at") and not pr.get("merged_at"):
            timeline.append({"__typename": "ClosedEvent", "createdAt": pr["closed_at"],
                             "actor": who(issue.get("closed_by"))})
        return {"number": n, "title": pr["title"], "body": pr.get("body"), "createdAt": pr["created_at"],
                "updatedAt": pr["updated_at"], "mergedAt": pr.get("merged_at"), "closedAt": pr.get("closed_at"),
                "baseRefName": pr["base"]["ref"], "headRefName": pr["head"]["ref"], "headRefOid": pr["head"]["sha"],
                "mergeCommit": {"oid": pr["merge_commit_sha"]} if pr.get("merged_at") else None,
                "author": who(pr.get("user")), "mergedBy": who(detail.get("merged_by")),
                "labels": {"nodes": [{"name": lb["name"]} for lb in pr.get("labels") or []]},
                "files": {"totalCount": len(files), "nodes": [
                    {"path": f["filename"], "changeType": "RENAMED" if f.get("previous_filename") else "MODIFIED"}
                    for f in files[:100]]},
                "commits": {"totalCount": len(commits),
                            "nodes": [{"commit": {"message": c["commit"]["message"]}} for c in commits[:100]]},
                "reviews": {"totalCount": len(reviews), "nodes": [
                    {"databaseId": r["id"], "state": r["state"], "submittedAt": r.get("submitted_at"),
                     "commit": {"oid": r["commit_id"]} if r.get("commit_id") else None, "author": who(r.get("user"))}
                    for r in reviews[:100]]},
                "timelineItems": {"totalCount": len(timeline), "nodes": timeline[-50:]}}

    def __init__(self, routes: dict, headers: dict | None = None) -> None:
        self.routes, self.headers, self.calls = routes, headers or {}, []
        self.sent: list[tuple] = []         # writes: (method, path, query, JSON body)
        self.uploads: list[tuple] = []      # forms: (path, query, the form's bytes)

    def __call__(self, method, url, headers, body):
        u = urllib.parse.urlsplit(url)
        q = dict(urllib.parse.parse_qsl(u.query))
        self.calls.append((u.path, q))
        assert "Authorization" in headers
        if method == "POST" and u.path == "/graphql":                 # a read, answered from the REST routes
            return 200, {}, json.dumps(self.graphql(json.loads(body))).encode()
        if method != "GET" and str(headers.get("Content-Type", "")).startswith("multipart/form-data; boundary="):
            self.uploads.append((u.path, q, body))
            answer = self.routes.get((method, u.path), {"id": f"att-{len(self.uploads)}"})
            answer = answer(len(self.uploads)) if callable(answer) else answer
            if isinstance(answer, int):
                return answer, {}, b'{"error": "refused"}'
            return 200, {}, json.dumps(answer).encode()
        if method != "GET":
            assert headers.get("Content-Type") == "application/json"
            self.sent.append((method, u.path, q, json.loads(body)))
            return 201, {}, json.dumps(self.routes.get((method, u.path), {"id": len(self.sent)})).encode()
        if u.path not in self.routes:
            return 404, {}, b'{"message": "Not Found"}'
        r = self.routes[u.path]
        r = r(q) if callable(r) else r
        hdrs = dict(self.headers.get(u.path, {}))
        if isinstance(r, Pages):
            page = int(q.get("page", 1))
            if page < len(r.pages):
                nq = urllib.parse.urlencode({**q, "page": page + 1})
                hdrs["link"] = f'<{u.scheme}://{u.netloc}{u.path}?{nq}>; rel="next"'
            r = r.pages[page - 1]
        return 200, hdrs, json.dumps(r).encode()

    def paths(self) -> list[str]:
        return [p for p, _ in self.calls]


class Pages:
    def __init__(self, *pages) -> None:
        self.pages = pages


class Tagged:
    """`fake` (a Fake, or a transport over one) answering as GitHub does with ETags (STK-4775): each GET's answer
    carries the ETag of its body, and a GET whose If-None-Match names it is answered 304, with no body. The open query
    (github.OPEN_QUERY) is answered from the REST routes: the default branch's commits (`/commits`, newest first) and
    each open pull request's head, with the check runs (`/commits/<sha>/check-runs`) and statuses
    (`/commits/<sha>/status`) the routes give there. `asked` keeps each request: (method, path, conditional, status)."""

    def __init__(self, fake) -> None:
        self.fake = fake
        self.asked: list[tuple[str, str, bool, int]] = []

    @property
    def routes(self) -> dict:
        return self._base().routes

    def _base(self) -> Fake:
        return self.fake if isinstance(self.fake, Fake) else self.fake.fake

    def __call__(self, method, url, headers, body):
        path = urllib.parse.urlsplit(url).path
        if method == "POST" and path == "/graphql" and "checkSuites" in json.loads(body)["query"]:
            self.asked.append((method, "graphql:open", False, 200))
            return 200, {}, json.dumps(self.open(json.loads(body)["variables"])).encode()
        status, hdrs, raw = self.fake(method, url, headers, body)
        conditional = "If-None-Match" in headers
        if method == "GET" and status == 200:
            tag = f'W/"{hashlib.sha1(raw).hexdigest()}"'
            hdrs = {**hdrs, "etag": tag}
            if headers.get("If-None-Match") == tag:
                status, raw = 304, b""
        self.asked.append((method, path, conditional, status))
        return status, hdrs, raw

    def open(self, v: dict) -> dict:
        fake, repo = self._base(), f"{v['owner']}/{v['name']}"
        branch = (fake.routes.get(f"/repos/{repo}") or {}).get("default_branch") or "main"

        def checks(sha: str) -> dict:
            runs = fake.routes.get(f"/repos/{repo}/commits/{sha}/check-runs") or {}
            runs = runs({}) if callable(runs) else runs
            status = fake.routes.get(f"/repos/{repo}/commits/{sha}/status") or {}
            status = status({}) if callable(status) else status
            return {"oid": sha, "status": {"contexts": [{"context": st["context"], "state": st["state"].upper()}
                                                        for st in status.get("statuses") or []]},
                    "checkSuites": {"nodes": [{"checkRuns": {"nodes": [
                        {"databaseId": r.get("id"), "name": r["name"], "status": r["status"].upper(),
                         "conclusion": (r.get("conclusion") or "").upper() or None}
                        for r in runs.get("check_runs") or []]}}]}}
        main = [c["sha"] for c in fake._all(f"/repos/{repo}/commits")][:v["recent"]]
        heads = [pr["head"]["sha"] for pr in fake._all(f"/repos/{repo}/pulls", {"state": "open"})]
        return {"data": {"repository": {
            "defaultBranchRef": {"name": branch, "target": {"history": {"nodes": [checks(c) for c in main]}}},
            "pullRequests": {"pageInfo": {"hasNextPage": False, "endCursor": None},
                             "nodes": [{"commits": {"nodes": [{"commit": checks(h)}]}} for h in heads]}}}}

    def since(self, n: int) -> list[tuple[str, str, bool, int]]:
        """The requests after the first `n`."""
        return self.asked[n:]


WS = "0b8e0000-0000-4000-8000-000000000001"
MEMBERS = [{"user_id": "u-ann", "email": "Ann@Wexby.example", "name": "Ann"},
           {"user_id": "u-dev", "email": "dev@wexby.example", "name": "Dev"}]
AGENTS = [{"id": "a-claude", "name": "claude"}]


def issue(ident: str, updated: float, **kw) -> dict:
    return {"id": f"id-{ident}", "identifier": ident, "title": f"Title {ident}", "status": kw.get("status", "todo"),
            "project_id": "p-1", "labels": kw.get("labels", []), "metadata": kw.get("metadata", {}),
            "updated_at": at(updated), "created_at": at(kw.get("created", -600)),
            "description": kw.get("description", "")}


def entry(eid: str, minutes: float, actor_type: str, actor_id: str, action: str | None = None, **kw) -> dict:
    e = {"type": "comment" if action is None else "activity", "id": eid, "actor_type": actor_type,
         "actor_id": actor_id, "created_at": at(minutes)}
    if action is None:
        e["content"] = kw.get("content", "")
    else:
        e["action"], e["details"] = action, kw.get("details", {})
    return e


TIMELINE_1 = [
    entry("e1", 60, "member", "u-ann", "created"),
    entry("e2", 90, "member", "u-ann", content="release\nplease start"),
    entry("e3", 100, "member", "u-ann", "assignee_changed", details={"to_id": "a-claude", "to_type": "agent"}),
    entry("e4", 120, "agent", "a-claude", "status_changed", details={"from": "todo", "to": "in_progress"}),
    entry("e5", 180, "member", "u-dev", "description_updated"),
    entry("e6", 240, "agent", "a-claude", "task_completed"),
    entry("e7", 300, "system", "", "status_changed", details={"from": "in_progress", "to": "done"}),
    entry("e8", 300, "member", "u-gone", content="late note"),
    entry("e9", 1500, "member", "u-ann", content="after the window"),
]
DL1_DESCRIPTION = ("Ready to release (impact C)\n\nWhat: the mirror.\n\n## Consent\n"
                   "scope: api:src/mirror/\\*\nkeys: none\n\n## Notes\nnot consent")
TIMELINE_3 = [entry("f1", -30, "member", "u-dev", "created"),
              entry("f2", 30, "member", "u-dev", "status_changed", details={"from": "backlog", "to": "todo"})]


def multica_routes(project_filter: bool = False) -> dict:
    def issues(q):
        rows = [issue("WX-1", 400, created=60, labels=[{"name": "impact-c"}], description=DL1_DESCRIPTION),
                issue("WX-3", 50, created=-30, status="todo"),
                issue("WX-2", -5)]              # last changed before the window: paging stops here
        if project_filter:
            assert q.get("project_id") == "p-1"
        return {"issues": rows if q.get("offset") == "0" else [], "total": 3}
    return {"/api/workspaces": [{"id": WS, "slug": "wexby", "issue_prefix": "WX"}],
            "/api/me": {"id": "u-mand", "email": "Mandately@Wexby.example", "name": "Mandately"},
            f"/api/workspaces/{WS}/members": MEMBERS, "/api/agents": AGENTS,
            "/api/projects": [{"id": "p-1", "title": "Internal product"}],
            "/api/issue-statuses": {"statuses": [{"key": "todo", "name": "Todo", "category": "todo"},
                                                 {"key": "qa", "name": "QA", "category": "in_review"}]},
            "/api/issues": issues, "/api/issues/WX-1/timeline": TIMELINE_1, "/api/issues/WX-3/timeline": TIMELINE_3,
            "/api/issues/WX-1": issue("WX-1", 400, created=60, labels=[{"name": "impact-c"}],
                                      description=DL1_DESCRIPTION),
            "/api/issues/WX-3": issue("WX-3", 50, created=-30, status="todo"),
            "/api/issues/id-WX-1": issue("WX-1", 400, created=60), "/api/agent-task-snapshot": SNAPSHOT}


# Multica's queue across the workspace: the runs no daemon has started are read, the rest left out (STK-3039)
SNAPSHOT = [{"id": "t-3", "issue_id": "id-WX-1", "agent_id": "a-claude", "status": "queued"},
            {"id": "t-4", "issue_id": "id-WX-1", "agent_id": "a-claude", "status": "running"},
            {"id": "t-8", "issue_id": None, "agent_id": "a-claude", "status": "dispatched"},
            {"id": "t-9", "issue_id": "id-WX-1", "agent_id": "a-claude", "status": "cancelled"}]


def board(routes=None, **kw) -> tuple[multica.MulticaBoard, Fake]:
    fake = Fake(routes or multica_routes(), {"/api/issues/WX-3/timeline": {"x-timeline-truncated": "activity"}})
    return multica.MulticaBoard(workspace="wexby", server="https://board.example", token="mul_x", transport=fake,
                                **kw), fake


REPO = {"id": 101, "full_name": "wx/api"}      # the /pulls listing's base and head repository


def pr(n: int, updated: float, created: float, base: str = "main", merged: float | None = None,
       closed: float | None = None, user: str = "dev", title: str = "", branch: str = "feature", body: str = "",
       labels: tuple = ()) -> dict:
    return {"number": n, "title": title or f"Change {n}", "body": body, "user": {"login": user, "type": "User"},
            "labels": [{"name": lb} for lb in labels],
            "base": {"ref": base, "repo": REPO}, "head": {"ref": branch, "sha": f"{n:0>40}", "repo": REPO},
            "created_at": at(created), "updated_at": at(updated),
            "merged_at": at(merged) if merged is not None else None,
            "closed_at": at(closed) if closed is not None else (at(merged) if merged is not None else None),
            "merge_commit_sha": f"m{n}" + "0" * 38}


def commit(sha: str, minutes: float, parent: str | None, login: str | None = "dev", message: str = "edit") -> dict:
    return {"sha": sha, "parents": [{"sha": parent}] if parent else [],
            "author": {"login": login, "type": "User"} if login else None,
            "commit": {"message": message, "committer": {"date": at(minutes)},
                       "author": {"name": "Dev", "email": "Dev@Wexby.example"}}}


def push_activity(before: str, after: str, minutes: float, login: str) -> dict:
    return {"before": before, "after": after, "ref": "refs/heads/main", "timestamp": at(minutes),
            "activity_type": "push", "actor": {"login": login, "type": "User"}}


M7, D1, R2 = "m7" + "0" * 38, "d1" + "0" * 38, "r2" + "0" * 38
GH = {
    "/repos/wx/api": {"default_branch": "main"},
    "/repos/wx/api/issues/comments": [
        {"id": 31, "user": {"login": "ann", "type": "User"}, "body": "go", "created_at": at(200),
         "html_url": "https://github.com/wx/api/pull/7#issuecomment-31"},
        {"id": 32, "user": {"login": "ann", "type": "User"}, "body": "on an issue", "created_at": at(210),
         "html_url": "https://github.com/wx/api/issues/3#issuecomment-32"}],
    "/repos/wx/api/pulls": lambda q: OPEN_PRS(q) if q.get("state") == "open" else Pages(
        [pr(7, 300, 60, merged=300, title="Login page", branch="wx-12-login"),
         pr(8, 290, 70, base="release-1.2")],
        [pr(9, 280, -100, closed=280, user="dependabot[bot]"), pr(5, -10, -900, merged=-10)],
        [pr(4, -20, -950)]),                     # never read: paging stopped at #5
    "/repos/wx/api/pulls/11/files": [{"filename": "src/search.py"}],
    "/repos/wx/api/pulls/11/commits": [{"commit": {"message": "Search\n\nCo-Authored" + "-By: Claude <x@y>"}}],
    "/repos/wx/api/pulls/12/files": [{"filename": "docs/a.md"}],
    "/repos/wx/api/pulls/12/commits": [{"commit": {"message": "Docs"}}],
    ("POST", "/repos/wx/api/issues/12/comments"): {"id": 901},
    "/repos/wx/api/pulls/7/files": [{"filename": "src/a.py"},
                                    {"filename": ".github/workflows/ci.yml", "previous_filename": "ci.yml"}],
    "/repos/wx/api/pulls/7/commits": [{"commit": {"message": "Login\n\nCo-Authored" + "-By: Claude <noreply@anthropic.com>"}}],
    "/repos/wx/api/pulls/7/reviews": [
        {"id": 41, "user": {"login": "ann", "type": "User"}, "state": "APPROVED", "submitted_at": at(250)},
        {"id": 42, "user": {"login": "ann", "type": "User"}, "state": "PENDING", "submitted_at": None}],
    "/repos/wx/api/pulls/7": {"merged_by": {"login": "ann", "type": "User"}},
    "/repos/wx/api/pulls/9/reviews": [], "/repos/wx/api/pulls/8/reviews": [],
    "/repos/wx/api/issues/9": {"closed_by": {"login": "ann", "type": "User"}},
    "/repos/wx/api/commits": [commit(M7, 300, D1), commit(D1, 150, R2, message="hotfix\n\nno ticket"),
                              commit(R2, 20, "old", login=None), commit("x9" + "0" * 38, 140, R2)],
    f"/repos/wx/api/commits/{D1}/pulls": [],
    f"/repos/wx/api/commits/{R2}/pulls": [{"merged_at": at(20), "base": {"ref": "main"}}],
    f"/repos/wx/api/commits/{D1}": {"files": [{"filename": "README.md"}]},
    "/repos/wx/api/deployments": [],
    "/repos/wx/api/activity": [push_activity(R2, D1, 151, "ann")],
}


def OPEN_PRS(q):                                   # noqa: N802 - a route, named like the others
    rows = [pr(11, 330, 320, user="dev", branch="wx-14-search"), pr(12, 340, 335, user="ann", title="WX-15 docs"),
            pr(13, 345, 345, base="release-1.2")]
    return Pages([p for p in rows if p["base"]["ref"] == q.get("base", p["base"]["ref"])])


H11 = f"{11:0>40}"


def forge(**kw) -> tuple[github.GitHubForge, Fake]:
    fake = Fake(GH)
    return github_forge(repos=["wx/api"], token="ghp_x", transport=fake, **kw), fake


class App:
    """A GitHub App as the forge sees it: its id, with no token minted, so no permissions yet."""

    def __init__(self, ident: int = 7) -> None:
        self.id, self.permissions = ident, None

    def ident(self) -> int:
        return self.id
