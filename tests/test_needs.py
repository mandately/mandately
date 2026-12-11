"""What each connection needs (adapters/needs.py, STK-3224): the GitHub adapter names a permission for every API call
it makes, read from its source, so the next call made without one fails here and not on a team's box; and the clouds
and chats declare the variables and files `mand ready` checks and `mand up` carries."""
from __future__ import annotations

import ast
import re
from pathlib import Path

import pytest

from mandately.adapters import github, needs

SRC = Path(github.__file__)
HTTP = {"get": "GET", "pages": "GET", "conditional": "GET", "download": "GET", "request": None, "send": None,
        "_listing": "GET", "_keep": "GET"}
PART = re.compile(r"\{[^{}]*\}")


def _text(node, scope: dict) -> str | None:
    """A string the source builds, each part it does not know as {}: a literal, an f-string, a name assigned one in
    the same function, or the first f-string inside a call (`" ".join(f"..." for ...)`)."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        out = []
        for v in node.values:
            if isinstance(v, ast.Constant):
                out.append(str(v.value))
            else:
                inner, known = v.value, None
                built = scope.get(inner.id) if isinstance(inner, ast.Name) else None
                if isinstance(built, ast.JoinedStr) or (isinstance(built, ast.Call) and isinstance(
                        built.func, ast.Attribute) and built.func.attr == "join"):
                    known = _text(built, scope)        # a part of a query the function builds, such as its fields
                out.append(known if known is not None and not known.startswith("/") else "{}")
        return "".join(out)
    if isinstance(node, ast.Name) and node.id in scope:
        return _text(scope[node.id], scope)
    if isinstance(node, ast.Name) and node.id.isupper():
        return _text(MODULE.get(node.id), scope) if node.id in MODULE else None
    if isinstance(node, ast.Call):
        if isinstance(node.func, ast.Attribute) and node.func.attr == "url" and node.args:
            return _text(node.args[0], scope)
        for arg in node.args:
            for sub in ast.walk(arg):
                if isinstance(sub, (ast.JoinedStr, ast.Constant)) and isinstance(getattr(sub, "value", ""), (str, list)):
                    got = _text(sub, scope)
                    if got:
                        return got
    return None


TREE = ast.parse(SRC.read_text())
MODULE = {t.id: n.value for n in TREE.body if isinstance(n, ast.Assign) for t in n.targets if isinstance(t, ast.Name)}


def graphql_fields(query: str) -> set[str]:
    """The repository's fields a GraphQL query selects: `pullRequests`, `deployments`, `object` (an alias left out)."""
    at = query.find("repository(")
    if at < 0:
        return set()
    i = query.index("{", at) + 1
    depth, parens, out = 1, 0, set()
    while i < len(query) and depth:
        c = query[i]
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
        elif c == "(":
            parens += 1
        elif c == ")":
            parens -= 1
        elif depth == 1 and not parens and (c.isalpha() or c == "_"):
            m = re.match(r"[A-Za-z_][\w{}]*", query[i:])
            word, i = m.group(0), i + len(m.group(0))
            if not re.match(r"\s*:", query[i:]):
                out.add(word)
            continue
        i += 1
    return out


def calls() -> set[str]:
    """Every API call the GitHub adapter's source makes: `GET /repos/{}/deployments`, `graphql repository.ref`, and
    `? <what>` for a call whose path the source does not show (which fails the guard until it does)."""
    found: set[str] = set()
    for fn in ast.walk(TREE):
        if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        scope = {t.id: n.value for n in ast.walk(fn) if isinstance(n, ast.Assign) for t in n.targets
                 if isinstance(t, ast.Name)}
        for node in ast.walk(fn):
            if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
                continue
            attr, owner = node.func.attr, ast.unparse(node.func.value)
            if attr == "query" and owner in ("self", "forge") and node.args:
                text = _text(node.args[0], scope)
                found |= {f"graphql repository.{f}" for f in graphql_fields(text or "")} or {f"? {ast.unparse(node)}"}
            elif attr in HTTP and owner.endswith("http") or (attr in ("_listing", "_keep") and owner == "self"):
                if fn.name in ("_listing", "_keep", "query"):
                    continue                    # passes on the path its caller gives, read at that caller
                method = HTTP[attr]
                args = list(node.args)[2:] if attr == "_keep" else list(node.args)   # (repo, commit, path, ...)
                if attr == "send":
                    method, args = _text(args[0], scope), args[1:]
                elif attr == "request" and len(args) > 1:
                    method = _text(args[1], scope)
                path = _text(args[0], scope) if args else None
                if path is not None and path.startswith("http") or ast.unparse(args[0]) == "self.graphql_url":
                    continue                    # the GraphQL endpoint, read as its queries above; a log's own host
                if not path or not path.startswith("/"):
                    found.add(f"? {ast.unparse(node)[:80]}")
                    continue
                found.add(f"{method or 'GET'} {PART.sub('{}', path)}")
    return found


def declared(kind: str = "github") -> set[str]:
    return {c if c.startswith("graphql") else PART.sub("{}", c) for n in needs.of(kind)
            if isinstance(n, needs.Permission) for c in n.calls}


def test_the_github_adapter_names_a_permission_for_every_call_it_makes():
    """The class of STK-3212's first two instances: GraphQL `deployments` without Deployments: read, every pass for
    25 minutes, and `issues/{n}` without Issues: read. A call no Permission names fails here; so does a named call the
    source no longer makes, which `mand ready` would ask a person to grant for nothing."""
    made, named = calls(), declared()
    assert not {c for c in made if c.startswith("?")}, "a call whose path the guard cannot read: write it as a literal"
    assert made - named == set(), "calls with no permission declared in github.NEEDS"
    assert named - made == set(), "permissions declared for calls github.py no longer makes"


@pytest.mark.parametrize("call,permission", [
    ("GET /repos/{}/deployments", ("deployments", "read")),
    ("graphql repository.deployments", ("deployments", "read")),
    ("GET /repos/{}/issues/{}", ("issues", "read")), ("GET /repos/{}/issues/{}/events", ("issues", "read")),
    ("GET /repos/{}/issues/comments", ("issues", "read")),
    ("POST /repos/{}/check-runs", ("checks", "write"))])
def test_the_calls_of_the_instances_name_their_permissions(call, permission):
    by = {PART.sub("{}", c): (n.name, n.level) for n in needs.of("github") if isinstance(n, needs.Permission)
          for c in n.calls}
    assert by[call] == permission


def test_the_guard_reads_a_call_the_declaration_does_not_name():
    """The guard itself: a source with one more call finds it."""
    tree = ast.parse("class F:\n    def f(self, repo):\n        return self.http.get(f'/repos/{repo}/secret-scanning/"
                     "alerts')\n")
    global TREE
    kept, TREE = TREE, tree
    try:
        assert calls() == {"GET /repos/{}/secret-scanning/alerts"}
    finally:
        TREE = kept


def test_what_the_github_connection_needs_follows_its_settings():
    base = {"kind": "github", "repos": ["dl/api"]}
    assert needs.permissions("github", base, "app") == {
        "metadata": "read", "contents": "read", "pull_requests": "read", "issues": "read", "deployments": "read"}
    assert "deployments" not in needs.permissions("github", {**base, "deploys": "releases"}, "app")
    assert needs.permissions("github", {**base, "deploys": "workflow"}, "app")["actions"] == "read"
    on = needs.permissions("github", {**base, "writes": True}, "app")
    assert on["checks"] == "write" and on["contents"] == "write" and on["pull_requests"] == "write"
    assert on["statuses"] == "read"                  # the checks main requires, as commit statuses
    assert needs.permissions("github", {**base, "writes": True}, "token")["statuses"] == "write"
    assert needs.permissions("github", {**base, "writes": True, "deploy_workflows": {"dl/api": "deploy.yml"}},
                             "app")["actions"] == "write"
    assert needs.lacking({"deployments": "read", "checks": "write"}, {"checks": "read", "metadata": "read"}) == {
        "deployments": "read", "checks": "write"}
    assert needs.lacking({"contents": "read"}, {"contents": "write"}) == {}


# The cloud keys and the box key `mand up` carries into the stack's watch (STK-3042 B31), read from the declaration
# (STK-3225; STK-3321, cli/up.py `carry`), not a list of their own.
CARRIED = {"AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_SESSION_TOKEN", "AWS_REGION", "HCLOUD_TOKEN",
           "AZURE_TENANT_ID", "AZURE_CLIENT_ID", "AZURE_CLIENT_SECRET"}


def test_the_clouds_declare_the_keys_and_the_box_key_the_stack_carries():
    names = {n.name for kind in ("aws", "hetzner", "azure") for n in needs.of(kind) if isinstance(n, needs.Variable)}
    assert names == CARRIED
    for kind in ("aws", "hetzner", "azure"):
        files = [n for n in needs.of(kind) if isinstance(n, needs.File)]
        assert [(f.variable, f.default, f.pair) for f in files] == [("MANDATELY_BOX_KEY", "~/.ssh/mandately_boxes",
                                                                     ".pub")]
    aws = {"kind": "aws"}
    assert [n.name for n in needs.applying("aws", aws) if isinstance(n, needs.Variable)] == [
        "AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY", "AWS_REGION"]
    assert "AWS_REGION" not in [n.name for n in needs.applying("aws", {**aws, "region": "eu-central-1"})
                                if isinstance(n, needs.Variable)]


def test_a_chat_declares_the_variable_its_setting_names_within_its_own_prefix():
    slack, = needs.of("slack")
    assert needs.variable(slack, {}) == "SLACK_WEBHOOK_URL"
    assert needs.variable(slack, {"webhook": "SLACK_WEBHOOK_OPS"}) == "SLACK_WEBHOOK_OPS"
    assert needs.variable(slack, {"webhook": "AWS_SECRET_ACCESS_KEY"}) == "SLACK_WEBHOOK_URL"
    chat, = needs.of("googlechat")
    assert needs.variable(chat, {"webhook": "GOOGLE_CHAT_TEAM"}) == "GOOGLE_CHAT_TEAM"
    assert needs.of("no_such_connection") == ()


# --- what mand up carries: the one way a connection's secrets reach the stack (STK-3225) ----------------------------
def test_the_board_and_git_credentials_are_the_stacks_own_and_never_carried():
    for kind in ("github", "multica"):
        own = [n for n in needs.of(kind) if isinstance(n, (needs.Variable, needs.File)) and n.stack]
        assert own, kind
    assert all(n.stack for n in needs.of("github") if isinstance(n, (needs.Variable, needs.File)))
    every = {"MULTICA_TOKEN": "m", "MULTICA_SERVER_URL": "u", "GITHUB_TOKEN": "g", "GH_TOKEN": "h",
             "MANDATELY_GITHUB_APP_ID": "7"}
    sections = [("multica", {"kind": "multica"}), ("github", {"kind": "github"})]
    assert needs.carried(every, sections) == ({}, [])
    assert [n.variable for n in needs.files(sections)] == ["MANDATELY_INBOX_TOKENS"]


def test_the_board_declares_the_peoples_tokens_and_the_stack_the_seats_keys_as_lists_of_files():
    """The seats' keys are core.seats' to read (STK-3623): the stack's own, carried by their keys.yml row, never the
    board's."""
    from mandately.adapters import multica
    from mandately.core import inboxes, seats
    assert multica.INBOX_FILES == inboxes.SETTING            # one name, read by core.inboxes, carried by the board's
    files = {n.variable: n for n in needs.of("multica") if isinstance(n, needs.File)}
    assert set(files) == {multica.INBOX_FILES}
    assert all(f.many and not f.required and not f.stack for f in files.values())
    (seat,) = [n for n in needs.STACK if n.variable == seats.SETTING]
    assert seat.many and not seat.required and seat.stack and not seat.folder
    assert {n.variable for n in needs.declared_files()} == {"MANDATELY_BOX_KEY", seats.SETTING,
                                                           multica.INBOX_FILES, "GCP_BILLING_CREDENTIALS",
                                                           # the stack's own (STK-3321)
                                                           "MANDATELY_GITHUB_APP_KEY", "MANDATELY_ZONE_CLONES"}


def test_the_stacks_own_needs_are_the_default_rows_and_the_zones_clones_are_the_runners_setting():
    """STK-3321: what no connection carries for itself, the stack's own, is held by the default pack's keys.yml rows;
    a connection's variable is never one of them, so it goes under its kind's name. The seats' keys are core.seats'
    (STK-3623)."""
    from mandately.core import seats
    from mandately.evidence import rotation
    from mandately.runner import clones
    folder, keys = needs.STACK
    assert folder.variable == clones.SETTING and folder.folder and folder.many
    assert keys.variable == seats.SETTING and not keys.folder and keys.many
    rows = {k.name for k in rotation.defaults().keys if "stack:mandately" in k.held_by}
    assert needs.own() - {"GH_TOKEN", "GITHUB_API_URL", "MULTICA_SERVER_URL"} <= rows
    assert not needs.own() & {"AWS_ACCESS_KEY_ID", "SENTRY_AUTH_TOKEN", "MANDATELY_BOX_KEY"}


def test_a_connection_takes_its_own_name_first_then_the_plain_one_and_names_what_it_lacks():
    sections = [("aws", {"kind": "aws"}), ("aws_costs", {"kind": "aws_costs"})]
    got, lacking = needs.carried({"AWS_ACCESS_KEY_ID": "boxes", "AWS_SECRET_ACCESS_KEY": "s",
                                  "MANDATELY_AWS_COSTS_AWS_ACCESS_KEY_ID": "bill", "UNRELATED": "x"}, sections)
    assert got == {"MANDATELY_AWS_AWS_ACCESS_KEY_ID": "boxes", "MANDATELY_AWS_AWS_SECRET_ACCESS_KEY": "s",
                   "MANDATELY_AWS_COSTS_AWS_ACCESS_KEY_ID": "bill", "MANDATELY_AWS_COSTS_AWS_SECRET_ACCESS_KEY": "s"}
    assert lacking == ["AWS_REGION"]                             # the cloud's, with no `region` in its section
    environ = {**got, "AWS_ACCESS_KEY_ID": "the backup's"}
    assert needs.kind_env("aws_costs", environ)["AWS_ACCESS_KEY_ID"] == "bill"
    assert needs.kind_env("aws", environ)["AWS_ACCESS_KEY_ID"] == "boxes"
    assert needs.kind_env("sentry", environ)["AWS_ACCESS_KEY_ID"] == "the backup's"   # not its own: left as it is


def test_a_name_read_in_place_of_another_is_carried_as_the_declared_one():
    got, _ = needs.carried({"GH_TOKEN": "gho_x"}, [("github_actions", {"kind": "github_actions"})])
    assert got == {"MANDATELY_GITHUB_ACTIONS_GITHUB_TOKEN": "gho_x"}


def test_a_setting_carries_each_name_it_gives_within_the_connections_prefix_and_nothing_else():
    hz, = needs.of("hetzner_costs")
    assert needs.variables(hz, {}) == ["HCLOUD_TOKEN"]
    assert needs.variables(hz, {"tokens": {"boxes": "HCLOUD_TOKEN_BOXES", "prod": "AWS_SECRET_ACCESS_KEY",
                                           "dev": "HCLOUD_TOKEN"}}) == ["HCLOUD_TOKEN", "HCLOUD_TOKEN_BOXES"]
    chat, = needs.of("googlechat")
    assert needs.variables(chat, {"webhook": "GOOGLE_CHAT_ALERTS_WEBHOOK"}) == ["GOOGLE_CHAT_ALERTS_WEBHOOK"]
    assert needs.variables(chat, {"webhook": "OTHER_SECRET"}) == []          # refused: nothing in its place
    filed = {"OTHER_SECRET": "x", "GOOGLE_CHAT_WEBHOOK_URL": "y", "HCLOUD_TOKEN_BOXES": "z"}
    assert needs.carried(filed, [("googlechat", {"kind": "googlechat", "webhook": "OTHER_SECRET"})]) == ({}, [])
    got, _ = needs.carried(filed, [("hetzner_costs", {"kind": "hetzner_costs",
                                                      "tokens": {"boxes": "HCLOUD_TOKEN_BOXES"}})])
    assert got == {"MANDATELY_HETZNER_COSTS_HCLOUD_TOKEN_BOXES": "z"}


# --- a token's permissions, read one by one: the one list mand ready and the page's token test read (STK-5447) -------
def test_each_permission_a_token_needs_has_one_read_that_shows_it():
    """GitHub shows no fine-grained token's permissions, so each the rules can need is read: a GET of the adapter's,
    or its `probe` where its calls read with another permission too (the comments, with Pull requests alone)."""
    for section in ({"kind": "github"}, {"kind": "github", "writes": True, "deploys": "workflow",
                                         "deploy_workflows": {"a/b": "deploy.yml"}}, {"kind": "github",
                                                                                     "deploys": "releases"}):
        got = needs.probes("github", section, "token")
        assert set(got) == set(needs.permissions("github", section, "token"))
        assert all(path.startswith("/repos/{repo}") for path in got.values()), got
    assert needs.probes("github", {"kind": "github"}, "token") == {
        "metadata": "/repos/{repo}", "pull_requests": "/repos/{repo}/pulls", "contents": "/repos/{repo}/commits",
        "issues": "/repos/{repo}/issues", "deployments": "/repos/{repo}/deployments"}


def test_the_rows_a_page_lists_are_the_declaration_for_a_token():
    rows = needs.rows("github", {"kind": "github", "writes": True}, "token")
    assert [(r["name"], r["needs"]) for r in rows] == [
        ("Metadata", "Read-only"), ("Pull requests", "Read and write"), ("Contents", "Read and write"),
        ("Issues", "Read-only"), ("Deployments", "Read-only"), ("Commit statuses", "Read and write")]
    assert "Checks" not in [r["name"] for r in rows]                 # an App's alone: a token cannot hold it


def test_the_shared_read_names_each_refusal_by_permission_and_repository():
    from mandately.adapters.http import HttpError, TransportError
    asked = []

    def get(path, params=None):
        asked.append((path, params))
        if path == "/repos/wx/web/deployments":
            raise HttpError("GET", f"https://api.github.com{path}", 403, b'{"message": "Resource not accessible"}')
        if path == "/repos/wx/api/issues":
            raise TransportError("GET", f"https://api.github.com{path}", "timed out")
        if path == "/repos/wx/web/issues":
            raise HttpError("GET", f"https://api.github.com{path}", 403, b"rate limit", {"x-ratelimit-remaining": "0"})
        return []
    got = needs.tried(get, "github", {"kind": "github"}, {"wx/api": "main", "wx/web": "release/1"})
    assert {k: v[0] for k, v in got.items()} == {"metadata": "ok", "pull_requests": "ok", "contents": "ok",
                                                 "issues": "unread", "deployments": "missing"}
    assert got["deployments"] == ("missing", "wx/web (HTTP 403)")
    assert got["issues"][1].startswith("wx/api (")                   # no answer, then a rate limit: never missing
    assert ("/repos/wx/api/deployments", {"per_page": 1}) in asked
    with_writes = needs.tried(get, "github", {"kind": "github", "writes": True}, {"wx/api": "release/1"})
    assert with_writes["statuses"] == ("ok", "")
    assert ("/repos/wx/api/commits/release%2F1/statuses", {"per_page": 1}) in asked     # the branch, as one part


def test_a_refused_call_names_its_permission_and_where_to_add_it():
    import json
    from mandately.adapters import github
    from mandately.adapters.http import HttpError
    from mandately.cli import watch
    forbidden = HttpError("POST", "https://api.github.com/graphql", 200, json.dumps([{
        "type": "FORBIDDEN", "path": ["repository", "deployments"],
        "message": "Resource not accessible by personal access token"}]).encode())
    assert github.refused(forbidden) == "graphql repository.deployments"
    assert needs.refusal("github", "graphql repository.deployments") == ("deployments", "read")
    rest = HttpError("GET", "https://api.github.com/repos/wx/api/issues/12/events", 403, b'{"message": "no"}')
    assert github.refused(rest) == "GET /repos/wx/api/issues/12/events"
    assert needs.refusal("github", "GET /repos/wx/api/issues/12/events") == ("issues", "read")
    assert needs.refusal("github", "GET /repos/wx/api/compare/a...b") == ("contents", "read")
    assert needs.refusal("github", "POST /repos/wx/api/statuses/abc") == ("statuses", "write")
    assert needs.refusal("github", "GET /repos/wx/api/secret-scanning/alerts") is None
    limited = HttpError("GET", "https://api.github.com/repos/wx/api/pulls", 403, b"rate limit",
                        {"x-ratelimit-remaining": "0"})
    assert github.refused(limited) is None and github.refused(RuntimeError("down")) is None
    assert github.refused(HttpError("POST", "https://api.github.com/graphql", 200, b'[{"type": "NOT_FOUND"}]')) is None

    class Forge:
        app = None
    assert watch._lacks(forbidden, Forge()) == (
        "the GitHub token lacks Deployments: read, so GitHub refused graphql repository.deployments. On GitHub, open "
        "the token in Settings, Developer settings, set Deployments: Read-only, and save it.")
    Forge.app = object()
    assert watch._lacks(forbidden, Forge()).endswith("set Deployments: Read-only, then accept the new permission on "
                                                     "its installation.")
    assert watch._lacks(limited, Forge()) is None
