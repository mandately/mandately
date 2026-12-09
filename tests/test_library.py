"""A rules change on the stack (STK-3078): its Save opens a pull request through the watch's git connection (POST
/api/pull-request), after the check and the walk, with nothing written on the server; a state renamed reaches the file
as a rename (STK-3121). The Overview's How do you ship? answer opens a one-line pull request the same way.

The stack is test_signin.py's (Ann the owner, Bo with release, go and deploy, Cara with no right), with a class C whose
ship needs `deploy`, so a change to people.yml can leave a request with nobody to ship it, and a git connection that
opens a pull request of several files (test_proposals.py's Forge, with `propose_files`)."""
from __future__ import annotations

import threading

import pytest
import yaml

from mandately.cli import admin
from mandately.core import policy
from mandately.core.ledger import SQLiteLedger
from test_proposals import REPO, Forge
from test_signin import ENV, PEOPLE, _signed_in, call, multica, repo, sh, sign_in  # noqa: F401

DEPLOY = PEOPLE.replace("  ship: []\n", "  ship: []\n  deploy: [bo]\n")
NOBODY = DEPLOY.replace("deploy: [bo]", "deploy: []")
CLASSES = (policy.DEFAULT_PACK / "classes.yml").read_text().replace(
    "C: {name: what users see, start: release, merge: go, ship: ship,",
    "C: {name: what users see, start: release, merge: go, ship: deploy,")
CONNECTIONS = "board:\n  kind: multica\n  workspace: wexby\ngit:\n  kind: github\n  repos: [wexby/rules]\n"
HELPER = "---\nname: Helper\ndoes: Reads the rules and says what they mean.\nmay: [read]\nidentity: mandately\n---\nIt reads.\n"


class ManyForge(Forge):
    """test_proposals.py's git connection in memory, which also opens one pull request of several files, as GitHub's."""
    capabilities = frozenset({"propose", "propose_files"})

    def propose_files(self, repo, files, title, body, branch):
        if any(o["branch"] == branch for o in self.opened):
            raise ValueError(f"the branch {branch} is there already: an equal proposal is open")
        self.opened.append({"repo": repo, "files": files, "title": title, "body": body, "branch": branch})
        n = len(self.opened)
        return {"ref": f"{repo}#{n}", "url": f"https://git.example/{repo}/pull/{n}", "branch": branch}


def push(repo, files: dict[str, str]) -> None:  # noqa: F811
    for path, text in files.items():
        f = repo / ".mandately" / path
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text)
    sh(repo, "git", "add", ".")
    sh(repo, "git", "commit", "--quiet", "-m", "The rules")
    sh(repo, "git", "push", "--quiet", "origin", "HEAD:main")
    sh(repo, "git", "fetch", "--quiet", "origin")


@pytest.fixture
def library(repo, tmp_path, multica):  # noqa: F811
    """`mand page` over these rules, merged on main before it starts, with a ledger and the git connection."""
    push(repo, {"people.yml": DEPLOY, "classes.yml": CLASSES, "connections.yml": CONNECTIONS, "roles/helper.md": HELPER})
    state = tmp_path / "state"
    state.mkdir()
    SQLiteLedger(state / "ledger.db").db.close()
    forge, lock = ManyForge(), threading.Lock()
    srv = admin.serve_team(repo, state / "ui-rules", "127.0.0.1:0", {**ENV, "MULTICA_SERVER_URL": multica.url},
                           announce=lambda _: None, ledger=lambda: SQLiteLedger(state / "ledger.db"),
                           git=lambda: (forge, REPO, lock))
    srv.forge, srv.rules, srv.ledger = forge, state / "ui-rules", lambda: SQLiteLedger(state / "ledger.db")
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv
    srv.shutdown()
    srv.server_close()


def entry(srv, h, path, **change):
    status, _, f = call(srv, "GET", f"/api/file?path={path}", headers=h)
    assert status == 200
    return {"path": path, "hash": f["hash"], **change}


# --- the API -------------------------------------------------------------------------------------------------------
def test_a_library_save_opens_one_pull_request_with_the_files_text_and_writes_nothing(library, repo):
    h, _ = sign_in(library, "tok-ann")
    text = DEPLOY.replace("deploy: [bo]", "deploy: [bo, ann@wexby.test]")
    status, _, got = call(library, "POST", "/api/pull-request", {
        "files": [entry(library, h, "people.yml", text=text)], "title": "Change people.yml", "from": "library"}, h)
    assert status == 200, got
    assert (got["pull_request"], got["title"], got["held"]) == (f"{REPO}#1", "Rules: Change people.yml", True)
    opened = library.forge.opened[0]
    assert opened["files"] == {".mandately/people.yml": text}
    assert "Ann Smith opened it from Mandately's page, with a file's own Save." in opened["body"]
    assert opened["body"].endswith("It merges on the owner's go.")
    assert (repo / ".mandately" / "people.yml").read_text() == DEPLOY                # nothing written on the server
    assert (library.rules / "people.yml").read_text() == DEPLOY


def test_a_library_save_the_walk_refuses_opens_nothing_and_says_why(library):
    h, _ = sign_in(library, "tok-ann")
    status, _, got = call(library, "POST", "/api/pull-request", {
        "files": [entry(library, h, "people.yml", text=NOBODY)], "title": "Change people.yml", "from": "library"}, h)
    assert status == 422
    assert got["error"] == "Nothing was opened. A request of class C gets stuck at ship: nobody holds deploy."
    assert library.forge.opened == []


def test_a_new_file_and_a_delete_open_as_pull_requests_and_an_unchanged_text_opens_none(library):
    h, _ = sign_in(library, "tok-bo")
    pack = (policy.DEFAULT_PACK / "guides.yml").read_text()
    status, _, got = call(library, "POST", "/api/pull-request", {"files": [entry(library, h, "guides.yml", text=pack)]}, h)
    assert status == 400 and got["error"] == "The draft changes nothing, so there is no pull request to open."
    status, _, got = call(library, "POST", "/api/pull-request",
                          {"files": [entry(library, h, "guides.yml", text=pack + "# ours\n")], "from": "library"}, h)
    assert status == 200 and library.forge.opened[0]["files"] == {".mandately/guides.yml": pack + "# ours\n"}
    status, _, got = call(library, "POST", "/api/pull-request",
                          {"files": [entry(library, h, "roles/helper.md", delete=True)], "title": "Delete roles/helper.md"}, h)
    assert status == 200 and library.forge.opened[1]["files"] == {".mandately/roles/helper.md": None}
    assert "with Edit rules" in library.forge.opened[1]["body"]                   # no `from`: as Edit rules says it


def test_a_save_on_the_stack_writes_nothing_and_says_save_opens_a_pull_request(library, repo):
    h, _ = sign_in(library, "tok-bo")
    status, _, got = call(library, "POST", "/api/save", entry(library, h, "people.yml", text=NOBODY), h)
    assert status == 403 and got == {"error": "Nothing is written on your stack's server: Save opens a pull request "
                                              "instead, and the owner's go merges it."}
    status, _, got = call(library, "POST", "/api/pull-request", {"files": [entry(library, h, "people.yml", text=NOBODY)]},
                          sign_in(library, "tok-cara")[0])
    assert status == 403 and "read-only for you" in got["error"]
    assert (repo / ".mandately" / "people.yml").read_text() == DEPLOY and library.forge.opened == []
    assert "save" not in admin.NOT_BUILT and "ship_answer" not in admin.NOT_BUILT


def test_every_rules_file_of_the_pack_links_its_page_in_the_docs():
    """The Files tab's Read about this file (11_ui_gaps "Rules help"): each file the default pack holds, and the optional
    files the rules docs describe, link a page or a heading that is in the built docs."""
    root = policy.DEFAULT_PACK.parents[3] / "docs"
    for path in [p.name for p in policy.DEFAULT_PACK.glob("*.yml") if p.name != "standards.yml"] + [
            "connections.yml", "zones.yml", "selection.yml", "keys.yml", "ship.yml", "routing.yml"]:
        url = admin.docs(path)
        assert url and url.startswith(admin.DOCS), path
        page, _, anchor = url[len(admin.DOCS):].partition("#")
        html = root / f"{page.strip('/')}.html"                         # /rules/people, or /rules/ and its index
        html = html if html.is_file() else root / page.strip("/") / "index.html"
        assert html.is_file(), (path, html)
        assert not anchor or f'id="{anchor}"' in html.read_text(), (path, anchor)


def test_how_do_you_ship_opens_a_one_line_pull_request_to_connections_yml(library, browser):
    page = _signed_in(library, browser, width=1280)
    try:
        q = page.locator("[data-ship-question]")
        q.wait_for()
        options = q.locator("[data-option]").evaluate_all("els => els.map((e) => [e.dataset.option, e.disabled])")
        assert options == [["deployments", True], ["releases", False], ["workflow", False], ["none", False]]
        q.locator("[data-option=releases]").click()
        assert q.locator(".confirm .q").inner_text() == ("Open this as a pull request? It changes .mandately/connections.yml. "
                                                        "Nothing is saved here; the owner's go merges it.")
        q.get_by_role("button", name="Open the pull request").click()
        q.locator("[data-pr-opened]").wait_for()
        opened = library.forge.opened[0]
        assert opened["title"] == "Rules: Count a GitHub release as a ship"
        assert opened["files"] == {".mandately/connections.yml": CONNECTIONS + "  deploys: releases\n"}
        assert page.errors == []
    finally:
        page.close()


def test_a_state_renamed_keeps_its_place_and_every_event_that_names_it(library, repo):
    """Board 6: the rename reaches the file as a rename, so the state keeps its place on the main line."""
    ann, _ = sign_in(library, "tok-ann")
    events = yaml.safe_load((repo / ".mandately" / "lifecycle.yml").read_text())["change"]["events"]
    ops = [{"op": "rename", "key": ["change", "states", "open"], "to": "opened"},
           {"op": "set", "key": ["change", "events"], "value": {k: "opened" if v == "open" else v for k, v in events.items()}}]
    status, _, got = call(library, "POST", "/api/pull-request",
                          {"files": [entry(library, ann, "lifecycle.yml", ops=ops)], "title": "open is called opened"}, ann)
    assert status == 200, got
    change = yaml.safe_load(library.forge.opened[0]["files"][".mandately/lifecycle.yml"])["change"]
    assert list(change["states"]) == ["opened", "reviewed", "approved", "merged", "closed", "reverted"]
    assert change["events"]["pr.opened"] == "opened" and "open" not in change["events"].values()


def test_a_key_inside_a_mapping_on_one_line_is_set_with_its_mapping(library):
    """A change's edits name one key (STK-3121); where its mapping is written on one line, the whole line is set."""
    ann, _ = sign_in(library, "tok-ann")
    ops = [{"op": "set", "key": ["classes", "C", "merge"], "value": "alone"}]
    status, _, got = call(library, "POST", "/api/pull-request",
                          {"files": [entry(library, ann, "classes.yml", ops=ops)], "title": "C merges alone"}, ann)
    assert status == 200, got
    text = library.forge.opened[0]["files"][".mandately/classes.yml"]
    assert yaml.safe_load(text)["classes"]["C"] == {"name": "what users see", "start": "release", "merge": "alone", "ship": "deploy",
                                                     "depth": "accept", "autogo_on_check": True}
    assert [x for x in text.splitlines() if x.strip().startswith("C:")] == [
        "  C: {name: what users see, start: release, merge: alone, ship: deploy, depth: accept, autogo_on_check: true}"]
