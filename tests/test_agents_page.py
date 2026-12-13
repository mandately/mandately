"""Agents on the stack's page (STK-3077; UI2 and UI4, from the shell's patterns): every agent of the team once, by name,
each one its file in `.mandately/agents/` names, its register role names or the board has; with its definition, its
roles, where it runs (the board as the watch keeps it after a pass, STK-5469), what differs from its file, the
version last pushed, Claude Code's sign-in as the setup check last read it, and what it did in the last 14 days
(core.metrics `agent_runs`). A change to an agent is a draft of its file, opened as a pull request. Push to the board
does what `mand agents push` does for one agent, through the watch's board connection, and a skill's text changes as a
pull request of its files (STK-3122).

The stack is test_flows.py's (test_signin.py's rules and people, Ann the owner, Cara with no right, the watch's git
connection in memory), with two agent files and a skill merged on main, a board of three agents on two runtimes read
with the person's sign-in, and the watch's board connection in memory (`Board`) for a push."""
from __future__ import annotations

import copy
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from mandately.adapters.base import NotAllowed, WritesOff
from mandately.adapters.http import HttpError
from mandately.cli import admin, local, mcp, ready
from mandately.cli.ready import Piece
from mandately.core import agents, metrics, policy, skills
from mandately.core.events import Actor
from mandately.core.ledger import Row, SQLiteLedger
from mandately.core.policy import Writes
from conftest import FakeBoard, private_pack
from test_flows import changed_lines
from test_library import ManyForge
from test_proposals import REPO, Forge
from test_signin import ENV, _menu, _signed_in, _view, call, multica, repo, sh, sign_in  # noqa: F401
from screens.held import answered, read_lands_under
from stack_page import _own_token, address, keep_board

BUILDER = """---
name: Builder
role: Builds what an issue asks, inside its consent.
model: claude-sonnet-5
skills: [testing]
---
Start with `brief`, naming your issue.
Then build what it asks.
Run the tests you touched.
Commit on the issue's branch.
Open the pull request with the issue's key.
End with `note`.
Ask when a decision is not yours.
"""
REVIEWER = """---
name: Reviewer
role: Reviews each change before it merges.
---
Read the change and its issue, then pass it or ask for changes.
"""
SKILL = """---
name: testing
description: How we test a change before it merges.
---
Run the tests for what you changed.
"""
LIVE = {
    "a-builder": {"name": "Builder", "instructions": BUILDER.split("---\n", 2)[2], "model": "claude-sonnet-5",
                  "description": "Builds what an issue asks, inside its consent.", "skills": [{"name": "testing"}]},
    "a-reviewer": {"name": "Reviewer", "instructions": "Old words.", "model": "", "skills": [],
                   "description": "Reviews each change before it merges."},
    "a-scout": {"name": "Scout", "instructions": "Read the code and say what you found.\n", "model": "gpt-5",
                "description": "Reads the code.", "skills": [{"name": "design"}]},
}
RUNTIMES = [{"id": "r-1", "name": "shop", "status": "online", "provider": "claude",
             "metadata": {"version": "2.1.280 (Claude Code)"}},
            {"id": "r-2", "name": "laptop", "status": "offline", "provider": "codex"}]


def board_routes(multica):  # noqa: F811
    multica.routes.update({
        "/api/agents": [{"id": "a-builder", "name": "Builder", "runtime_id": "r-1"},
                        {"id": "a-reviewer", "name": "Reviewer", "runtime_id": "r-1"},
                        {"id": "a-scout", "name": "Scout", "runtime_id": "r-2"}],
        **{f"/api/agents/{k}": v for k, v in LIVE.items()},
        "/api/runtimes": RUNTIMES,
        "/api/skills": [{"id": "s-1", "name": "testing", "config": {"mandately": {"path": "skills/testing",
                                                                                     "version": "000000000000"}}},
                        {"id": "s-2", "name": "design", "config": {}}],
        "/api/workspaces/ws-wexby/mcp-servers": [{"id": "m-1", "name": mcp.NAME, "config": dict(mcp.SERVER)}],
        "/api/agents/a-builder/mcp-servers": [{"server_id": "m-1"}],
        "/api/agents/a-reviewer/mcp-servers": [],
        "/api/agents/a-scout/mcp-servers": [],
    })


class Board(FakeBoard):
    """The watch's board connection in memory, for Push to the board: LIVE's agents and the board's two skills, each
    write it took (`updated`, `given`, `sent`), its writes (`writes`), and a login Multica refuses the change of an agent
    (`refuse`, as a member's)."""
    capabilities = frozenset({"agents"})

    def __init__(self) -> None:
        self.writes, self.refuse = True, False
        self.updated, self.given, self.sent = [], [], []
        self.live = [{"id": k, "actor": f"multica-agent:{k}", "name": v["name"], "instructions": v["instructions"],
                      "description": v["description"], "model": v["model"], "skills": [x["name"] for x in v["skills"]]}
                     for k, v in LIVE.items()]
        self.listed = [{"id": "s-1", "name": "testing", "config": {"mandately": {"path": "skills/testing",
                                                                                "version": "000000000000"}}},
                       {"id": "s-2", "name": "design", "config": {}}]
        self.servers = {"a-builder": ["m-1"], "a-reviewer": [], "a-scout": []}

    def agents(self):
        return copy.deepcopy(self.live)

    def skills(self):
        return copy.deepcopy(self.listed)

    def mcp_servers(self):
        return [{"id": "m-1", "name": mcp.NAME, "config": dict(mcp.SERVER)}]

    def agent_mcp_servers(self, aid):
        return list(self.servers[aid])

    def _may(self):
        if not self.writes:
            raise WritesOff("multica", "board")
        if self.refuse:
            raise NotAllowed("multica", "this agent")

    def update_agent(self, aid, instructions=None, description=None, model=None, skills=None):
        self._may()
        self.updated.append((aid, {k: v for k, v in (("instructions", instructions), ("description", description),
                                                       ("model", model), ("skills", skills)) if v is not None}))

    def give_mcp_server(self, aid, sid):
        self._may()
        self.given.append((aid, sid))

    def put_skill(self, name, description, content, files, config, sid):
        if not self.writes:
            raise WritesOff("multica", "board")
        self.sent.append((name, config["mandately"]["version"]))
        return sid or f"s-{name}"


def start(repo, tmp_path, multica, forge=None):  # noqa: F811
    """test_flows.py's stack, with the watch's board connection (`srv.board`, all its writes on: `srv.writes`) beside
    its git connection, both under the lock its pass holds."""
    state = tmp_path / "state"
    state.mkdir()
    SQLiteLedger(state / "ledger.db").db.close()
    forge, conn, lock = forge or Forge(), Board(), threading.Lock()
    srv = admin.serve_team(repo, state / "ui-rules", "127.0.0.1:0", {**ENV, "MULTICA_SERVER_URL": multica.url},
                           announce=lambda _: None, ledger=lambda: SQLiteLedger(state / "ledger.db"),
                           git=lambda: (forge, REPO, lock), board=lambda: (srv.board, srv.writes, lock))
    srv.ledger, srv.rules, srv.forge, srv.lock = state / "ledger.db", state / "ui-rules", forge, lock
    srv.board, srv.writes = conn, Writes.every(True)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


@pytest.fixture
def stack(repo, tmp_path, multica):  # noqa: F811
    """The stack over rules with Builder's and Reviewer's files, the skill `testing` in skills/ on main, and the board
    above; on the ledger, Builder's push, its runs and a setup check that proved Claude Code's sign-in."""
    (repo / ".mandately" / "agents").mkdir()
    (repo / ".mandately" / "agents" / "builder.md").write_text(BUILDER)
    (repo / ".mandately" / "agents" / "reviewer.md").write_text(REVIEWER)
    (repo / "skills" / "testing").mkdir(parents=True)
    (repo / "skills" / "testing" / "SKILL.md").write_text(SKILL)
    sh(repo, "git", "add", ".")
    sh(repo, "git", "commit", "--quiet", "-m", "Builder, Reviewer and the testing skill")
    sh(repo, "git", "push", "--quiet", "origin", "HEAD:main")
    sh(repo, "git", "fetch", "--quiet")
    board_routes(multica)
    srv = start(repo, tmp_path, multica)
    now = datetime.now(timezone.utc)
    led = SQLiteLedger(srv.ledger)
    d = agents.parse(".mandately/agents/builder.md", BUILDER)
    agents.pushed(d, "multica-agent:a-builder", "1a2b3c4d5e6f", now - timedelta(days=2), Actor("ann@wexby.test", "Ann"), led)
    for i, (minutes_ago, data) in enumerate([
            (60, {"outcome": "ok", "minutes": 12, "usage": [{"model": "claude-sonnet-5", "input_tokens": 1000,
                                                              "output_tokens": 500}]}),
            (50, {"outcome": "failed", "minutes": 3}),
            (40, {"outcome": "ok", "error": "You've hit your session limit · resets 3pm"}),
            (30, {"woken_by": "word"}),
            (20, {})]):
        at = now - timedelta(minutes=minutes_ago)
        closed = at + timedelta(minutes=5) if data.get("outcome") else None
        led.put(Row(f"board:WX-{7 + i % 2}/runs/t-{i}", "run", data.get("outcome") or "running", at, at, closed=closed,
                    data={"agent": "multica-agent:a-builder", "request": f"WX-{7 + i % 2}", **data}))
    led.put(Row("board:WX-9/runs/old", "run", "ok", now - timedelta(days=20), now - timedelta(days=20),
                closed=now - timedelta(days=20), data={"agent": "multica-agent:a-builder", "request": "WX-9"}))
    for key in ("WX-7", "WX-8"):                                       # the issues the runs worked on
        led.put(Row(f"board:{key}", "request", "in_progress", now - timedelta(hours=2), now - timedelta(hours=2),
                    data={"title": f"Title {key}"}))
    ready.record(led, [Piece("signin", "Claude Code's sign-in", "ok", "signed in for the daemon's user, and Claude "
                             "answered one short turn")], "shop-server", now - timedelta(minutes=5))
    led.db.close()
    keep_board(srv, multica)                                           # the watch kept the board's agents
    yield srv
    srv.shutdown()
    srv.server_close()


def by_name(got: dict) -> dict:
    return {a["name"]: a for a in got["agents"]}


# --- each agent's runs: one definition, in core.metrics ------------------------------------------------------------------
def test_an_agents_runs_count_how_each_ended_and_leave_a_words_wake_apart(tmp_path):
    pol = policy.load(policy.DEFAULT_PACK)
    led = SQLiteLedger()
    t0 = datetime(2026, 11, 16, 9, tzinfo=timezone.utc)

    def run(rid, agent, at, state="ok", closed=True, **data):
        led.put(Row(rid, "run", state, at, at, closed=at + timedelta(minutes=9) if closed else None, cost=data.pop("cost", None),
                    data={"agent": agent, **data}))
    run("r1", "a", t0, outcome="ok", request="WX-2", minutes=10, cost=1.5, usage=[{"input_tokens": 100, "output_tokens": 20}])
    run("r2", "a", t0, outcome="timed_out", request="WX-1", minutes=30)
    run("r3", "a", t0, outcome="failed", request="WX-1", error="You've reached your weekly limit · resets Nov 20")
    run("r4", "a", t0, closed=False, request="WX-3", usage=[{"input_tokens": 7}])
    run("r5", "a", t0, outcome="ok", woken_by="word", request="WX-4")
    run("r6", "a", t0 - timedelta(days=15), outcome="ok", request="WX-5")          # before the window
    run("r7", "b", t0, outcome="ok", request="WX-6")
    got = metrics.agent_runs(pol, led, t0 - timedelta(days=14), t0 + timedelta(hours=1))
    a = got["a"]
    assert (a["runs"], a["finished"], a["failed"], a["stopped"], a["running"], a["woken"]) == (4, 1, 1, 1, 1, 1)
    assert a["issues"] == ["WX-1", "WX-2", "WX-3"] and a["minutes"] == 40.0
    assert (a["tokens"], a["cost"], a["unpriced"]) == (127, 1.5, 1)          # r4 reported usage and has no price
    assert a["last"] == t0.isoformat() and got["b"]["runs"] == 1 and set(got) == {"a", "b"}
    assert metrics.run_failed(pol, led.get("r2")) and not metrics.run_failed(pol, led.get("r3"))   # a limit: deferred


# --- GET /api/agents -----------------------------------------------------------------------------------------------------
def lists(srv, h) -> dict:
    """Agents, Roles and Skills read as one (cli/agents.py `VIEWS`, STK-5473): each list's own read, Agents' last."""
    out = {}
    for route in ("/api/skills", "/api/roles", "/api/agents"):
        status, _, got = call(srv, "GET", route, headers=h)
        assert status == 200, got
        out.update(got)
    return out


def test_every_agent_of_the_register_shows_once_with_its_definition_roles_runtime_and_skills(stack):
    h, _ = sign_in(stack, "tok-ann")
    got = lists(stack, h)
    a = by_name(got)
    register = {r.agent for r in admin._register(stack.rules) if r.agent}
    assert set(a) == {"Builder", "Reviewer", "Scout"} | register        # the files, the register and the board, once
    assert [x["name"] for x in got["agents"]][:2] == ["Builder", "Reviewer"]          # the agents with a file first
    b = a["Builder"]
    assert b["file"] == ".mandately/agents/builder.md" and b["path"] == "agents/builder.md"
    assert (b["definition"]["role"], b["definition"]["model"], b["definition"]["skills"]) == (
        "Builds what an issue asks, inside its consent.", "claude-sonnet-5", ["testing"])
    assert b["board"]["runtime"] == {"id": "r-1", "name": "shop", "status": "online", "provider": "claude",
                                     "version": "2.1.280 (Claude Code)"}
    assert (b["board"]["differs"], b["board"]["tools"]) == ([], True)
    assert b["skills"] == [{"name": "testing", "team": True, "on_board": True, "version": b["skills"][0]["version"]}]
    assert b["pushed"]["version"] == b["definition"]["version"] and b["pushed"]["commit"] == "1a2b3c4d5e6f"
    assert b["signin"]["state"] == "ok" and b["signin"]["where"] == "shop-server"
    assert [x["name"] for x in b["roles"]] == ["Builder"] and b["roles"][0]["may"] == ["build", "ask"]   # the default pack's
    days = b["days"]
    assert (days["runs"], days["finished"], days["failed"], days["stopped"], days["running"], days["woken"]) == \
        (4, 1, 1, 1, 1, 1)
    assert days["issues"] == ["WX-7", "WX-8"] and days["tokens"] == 1500
    r = a["Reviewer"]
    assert [x["name"] for x in r["roles"]] == ["Reviewer"] and r["roles"][0]["may"] == ["review"]
    assert r["board"]["differs"] == ["instructions"] and r["board"]["tools"] is False and r["pushed"] is None
    assert r["days"] is None
    s = a["Scout"]
    assert (s["file"], s["definition"], s["path"], s["draft"]) == (None, None, "agents/scout.md", None)   # the list's
    assert b["definition"]["instructions"] == ""                         # an agent's own read holds its text and draft
    assert by_name(call(stack, "GET", "/api/agent?path=agents/builder.md", headers=h)[2])["Builder"]["definition"][
        "instructions"].strip()
    s = by_name(call(stack, "GET", "/api/agent-settings?path=agents/scout.md", headers=h)[2])["Scout"]
    assert s["draft"] == {"role": "Reads the code.", "model": "gpt-5", "body": "Read the code and say what you found.\n",
                          "text": "---\nname: Scout\nrole: Reads the code.\nmodel: gpt-5\n---\n"
                                  "Read the code and say what you found.\n"}   # Write its file opens it whole (STK-4071)
    assert s["board"]["runtime"]["status"] == "offline" and s["signin"] is None      # not a Claude Code runtime
    p = by_name(call(stack, "GET", "/api/agent?path=agents/planner.md", headers=h)[2])["Planner"]  # named by a role alone
    assert (p["file"], p["board"]) == (None, None) and p["draft"]["body"].startswith("You work on the issue")
    assert {x["name"] for x in got["mandately"]} == {"Merge check", "Shipper", "Minter"}
    assert got["skills"] == [{"name": "testing", "description": "How we test a change before it merges.",
                              "version": got["skills"][0]["version"], "path": "skills/testing", "files": [],
                              "commit": got["skills"][0]["commit"], "holders": ["Builder"], "pushed": None,
                              "on_board": True, "board": "000000000000", "board_holders": ["Builder"]}]
    assert got["board_skills"] == ["design"] and got["board"] == {"read": True, "error": "", "failed": None, "board": True}
    assert [(x["name"], x["agents"]) for x in got["runtimes"]] == [("laptop", ["Scout"]), ("shop", ["Builder", "Reviewer"])]
    assert got["may"]["build"] and got["person_words"] == ["release", "go", "ship"] and got["may_change"] is True


def test_the_menus_count_of_agents_is_every_agent_the_screen_lists(stack):  # noqa: F811
    """The number beside Agents in the menu (/api/counts) is the screen's cards (core/agents.py `listed`): the agent
    files', the register's and the board's own, Scout among them, as the watch kept them; before it kept any, the files'
    and the register's, as the screen lists then."""
    h, _ = sign_in(stack, "tok-ann")
    _, _, got = call(stack, "GET", "/api/agents", headers=h)
    _, _, counts = call(stack, "GET", "/api/counts", headers=h)
    assert counts["counts"]["area:agents"] == len(got["agents"]) == 9 and "Scout" in by_name(got)
    _unkept(stack)
    _, _, got = call(stack, "GET", "/api/agents", headers=h)
    _, _, counts = call(stack, "GET", "/api/counts", headers=h)
    assert counts["counts"]["area:agents"] == len(got["agents"]) == 8 and "Scout" not in by_name(got)


def _unkept(srv) -> None:
    from mandately.cli import agents as agents_cli
    led = SQLiteLedger(srv.ledger)
    led.set_mark(agents_cli.BOARD, None)
    led.db.close()


def test_the_watch_keeps_the_boards_agents_so_agents_and_its_count_call_the_board_on_no_open(stack, multica):  # noqa: F811
    """STK-5469: after a pass the watch keeps what the board holds of the agents (cli/agents.py `keep_board`, with its
    own sign-in, once every BOARD_EVERY seconds), and Agents and its menu count read that, with no call to the board
    (about 30 an open, with each person's own sign-in before); a read that failed keeps the last one's agents with its
    error and since when, and the watch says a new error once; with no board in connections.yml the mark says so.
    Before the watch kept any, the files and the ledger show and the board's part waits for its next pass."""
    from mandately.cli import agents as agents_cli
    from mandately.cli.signin import board_reader
    h, _ = sign_in(stack, "tok-cara")                                     # no right: reads, changes nothing
    multica.calls.clear()
    _, _, got = call(stack, "GET", "/api/agents", headers=h)
    _, _, counts = call(stack, "GET", "/api/counts", headers=h)
    assert multica.calls == [] and counts["counts"]["area:agents"] == len(got["agents"]) == 9
    assert got["board"]["read"] is True and got["may_change"] is False and by_name(got)["Builder"]["board"]
    board, led = board_reader(multica.url, "wexby")("tok-ann"), SQLiteLedger(stack.ledger)
    said: list[str] = []
    at = agents_cli.keep_board(board, led, float("-inf"), said.append)
    assert agents_cli.keep_board(board, led, at, said.append) == at and multica.calls.count("/api/agents") == 1
    multica.routes["/api/runtimes"] = (500, {"error": "down"})
    assert agents_cli.keep_board(board, led, at - agents_cli.BOARD_EVERY, said.append) > at   # read, failed
    failed = agents_cli.board_kept(led)                 # the last read's agents stand, with the error and since when
    assert failed["read"] is True and failed["agents"] and failed["error"].startswith("Mandately could not read")
    assert failed["failed"] and said == [failed["error"]]
    agents_cli.keep_board(board, led, float("-inf"), said.append)   # the same error again: said once, its time kept
    assert said == [failed["error"]] and agents_cli.board_kept(led) == failed
    _, _, got = call(stack, "GET", "/api/agents", headers=h)
    assert got["board"] == {"read": True, "error": failed["error"], "failed": failed["failed"], "board": True}
    agents_cli.keep_board(None, led, float("-inf"), said.append)    # connections.yml names no board
    assert agents_cli.board_kept(led)["board"] is False and len(said) == 1
    _, _, got = call(stack, "GET", "/api/agents", headers=h)
    assert got["board"] == {"read": False, "error": "", "failed": None, "board": False}
    led.db.close()
    _unkept(stack)
    status, _, got = call(stack, "GET", "/api/agents", headers=h)
    assert status == 200 and got["board"]["read"] is False
    assert by_name(got)["Builder"]["definition"] and by_name(got)["Builder"]["board"] is None    # the files still show
    assert by_name(got)["Builder"]["days"]["runs"] == 4


def test_a_mistake_in_an_agent_file_is_said_and_the_rest_shows(stack, repo):  # noqa: F811
    (stack.rules / "agents" / "builder.md").write_text("---\nname: Builder\nmodle: x\n---\nhi\n")
    h, _ = sign_in(stack, "tok-ann")
    status, _, got = call(stack, "GET", "/api/agents", headers=h)
    assert status == 200 and "`modle` is not a key here" in got["problems"][0]
    assert by_name(got)["Builder"]["definition"] is None and by_name(got)["Builder"]["board"]["runtime"]["name"] == "shop"


def test_the_merged_rules_bring_the_agent_files_so_the_reviewer_counts(repo, tmp_path):  # noqa: F811
    """The watch, the MCP server and the stack's page read the rules as merged on main (local.merged_rules): the agent
    files come along, so the Agents screen shows them and the Reviewer's review passes a change on `merge: review`.
    Before STK-3077 the copy left agents/ out, and `reviewers` was empty there while it named Reviewer in the folder."""
    from mandately.cli import local
    from test_signin import PEOPLE
    (repo / ".mandately" / "people.yml").write_text(PEOPLE.replace("agents: [builder@wexby.test]",
                                                                   "agents: [builder@wexby.test, Reviewer]"))
    (repo / ".mandately" / "agents").mkdir()
    (repo / ".mandately" / "agents" / "reviewer.md").write_text(REVIEWER)
    sh(repo, "git", "add", ".")
    sh(repo, "git", "commit", "--quiet", "-m", "Reviewer's file")
    sh(repo, "git", "push", "--quiet", "origin", "HEAD:main")
    into = tmp_path / "state" / "rules"                                     # beside the repository, never in it
    (into / "agents").mkdir(parents=True)
    (into / "agents" / "gone.md").write_text("an old copy")                # taken off main since the last pass
    d = local.merged_rules(repo, into, fetch=False)
    assert sorted(p.name for p in (d / "agents").iterdir()) == ["reviewer.md"]
    assert local.load_rules(d).reviewers == local.load_rules(repo / ".mandately").reviewers == ("Reviewer",)


def test_a_change_to_an_agent_opens_a_pull_request_with_its_file(stack, repo):  # noqa: F811
    h, _ = sign_in(stack, "tok-ann")
    _, _, f = call(stack, "GET", "/api/file?path=agents/builder.md", headers=h)
    entry = {"path": "agents/builder.md", "hash": f["hash"], "ops": [{"op": "set", "key": ["skills"], "value": []}]}
    status, _, got = call(stack, "POST", "/api/pull-request", {"files": [entry], "title": "Builder holds no skill",
                                                               "notes": ["Builder holds no skill"]}, h)
    assert status == 200, got
    [opened] = stack.forge.opened
    assert opened["path"] == ".mandately/agents/builder.md"
    assert changed_lines(BUILDER, opened["text"]) == ["-skills: [testing]", "+skills: []"]


# --- Push to the board (STK-3122) ------------------------------------------------------------------------------------------
def pushes(srv, rid: str) -> list[tuple[str, str]]:
    """(the rule, who) of each transition the ledger keeps on row `rid`."""
    led = SQLiteLedger(srv.ledger)
    try:
        return [(t.rule, f"{t.actor} ({t.actor_type})") for t in led.transitions(rid)]
    finally:
        led.db.close()


def test_push_sends_what_differs_and_keeps_the_push_on_the_ledger_as_the_person(stack):
    h, _ = sign_in(stack, "tok-ann")
    status, _, got = call(stack, "POST", "/api/agents/push", {"agent": "Reviewer"}, h)
    assert status == 200, got
    version = agents.parse("r.md", REVIEWER).version
    assert stack.board.updated == [("a-reviewer", {"instructions": REVIEWER.split("---\n", 2)[2]})]
    assert stack.board.given == [("a-reviewer", "m-1")] and stack.board.sent == []   # Reviewer's file names no skill
    assert got["said"] == [f"Reviewer: pushed version {version} (instructions, Mandately's tools)."]
    assert pushes(stack, "agent:multica-agent:a-reviewer") == [("agents.push", "ann@wexby.test (person)")]
    _, _, read = call(stack, "GET", "/api/agents", headers=h)
    assert by_name(read)["Reviewer"]["pushed"]["version"] == version


def test_push_sends_the_skills_its_file_names_as_mand_skills_push_does(stack):
    h, _ = sign_in(stack, "tok-ann")
    status, _, got = call(stack, "POST", "/api/agents/push", {"agent": "builder"}, h)      # by name, in any case
    assert status == 200, got
    testing = skills.parse("skills/testing", {"SKILL.md": SKILL.encode()}).version
    assert stack.board.updated == [] and stack.board.sent == [("testing", testing)]       # the board's was older
    assert got["said"] == [f"Builder: up to date, version {agents.parse('b.md', BUILDER).version}.",
                           f"testing: pushed version {testing}."]
    assert pushes(stack, "skill:testing") == [("skills.push", "ann@wexby.test (person)")]
    assert len(pushes(stack, "agent:multica-agent:a-builder")) == 1          # the fixture's push: the version holds


def test_a_push_with_the_boards_writes_off_is_refused_and_changes_nothing(stack):
    h, _ = sign_in(stack, "tok-ann")
    stack.writes = Writes(asks=True)                                    # some writes on is not `writes: true`
    status, _, got = call(stack, "POST", "/api/agents/push", {"agent": "Reviewer"}, h)
    assert status == 409 and "needs your board's writes on" in got["error"]
    stack.writes, stack.board.writes = Writes.every(True), False         # the connection's own writes off
    status, _, got = call(stack, "POST", "/api/agents/push", {"agent": "Reviewer"}, h)
    assert status == 409 and got["error"].startswith(f"{stack.board.name}: writes are off") and \
        "Nothing was pushed" in got["error"]
    assert (stack.board.updated, stack.board.given, stack.board.sent) == ([], [], [])
    assert pushes(stack, "agent:multica-agent:a-reviewer") == []


def test_a_login_multica_refuses_says_why_and_records_nothing(stack):
    h, _ = sign_in(stack, "tok-ann")
    stack.board.refuse = True                                           # the watch's login is a member
    status, _, got = call(stack, "POST", "/api/agents/push", {"agent": "Reviewer"}, h)
    assert status == 409, got
    assert got["error"].startswith("Multica refused this login a change to Reviewer: only an agent's owner or a "
                                   "workspace admin may change it.")
    assert "make it an admin of your workspace, then push again" in got["error"]
    assert (stack.board.updated, stack.board.given) == ([], []) and pushes(stack, "agent:multica-agent:a-reviewer") == []


def test_a_push_needs_a_right_an_agent_file_and_the_watchs_board(stack):
    h, _ = sign_in(stack, "tok-cara")
    status, _, got = call(stack, "POST", "/api/agents/push", {"agent": "Reviewer"}, h)
    assert status == 403 and "read-only for you" in got["error"]
    h, _ = sign_in(stack, "tok-ann")
    status, _, got = call(stack, "POST", "/api/agents/push", {"agent": "Scout"}, h)
    assert status == 409 and got["error"] == "No agent file names scout. The files name: Builder, Reviewer"
    stack.board = None                                                   # the watch has not reached the board yet
    status, _, got = call(stack, "POST", "/api/agents/push", {"agent": "Reviewer"}, h)
    assert status == 503 and "nothing was pushed" in got["error"]


# --- a skill's own Push to the board (STK-4501): what `mand skills push` does for that one skill -------------------------
def test_a_skills_push_sends_its_text_and_says_what_mand_skills_push_says_for_it(stack, repo):  # noqa: F811
    """Push to the board on `testing`: the board's version was older, so its text goes, kept on the ledger as Ann. The
    same push by `mand skills push` (cli/skills.py `sync`, the whole command) on a board as the page's was before says
    the same lines and sends the same."""
    from mandately.cli import skills as skills_cli
    h, _ = sign_in(stack, "tok-ann")
    status, _, got = call(stack, "POST", "/api/skills/push", {"skill": "testing"}, h)
    assert status == 200, got
    testing = skills.parse("skills/testing", {"SKILL.md": SKILL.encode()}).version
    assert stack.board.sent == [("testing", testing)] and stack.board.updated == []   # Builder holds it already
    assert got["said"] == [f"testing: pushed version {testing}."]
    assert pushes(stack, "skill:testing") == [("skills.push", "ann@wexby.test (person)")]
    board, said = Board(), []                           # the command, on the board as the page's was before
    skills_cli.sync(repo, repo / ".mandately", "push", lambda: board, lambda: SQLiteLedger(), say=said.append)
    assert said == got["said"] and board.sent == stack.board.sent and board.updated == stack.board.updated


def test_a_skills_push_gives_and_takes_it_by_each_agents_file_and_leaves_every_other_skill(stack):
    """Reviewer's file names no skill, yet the board gave it `testing` by hand: the push takes it off Reviewer, and
    Scout's own skill `design`, which is not the team's, stays as the board has it."""
    h, _ = sign_in(stack, "tok-ann")
    stack.board.live[1]["skills"] = ["testing", "design"]               # Reviewer, given by hand
    status, _, got = call(stack, "POST", "/api/skills/push", {"skill": "testing"}, h)
    assert status == 200, got
    assert stack.board.updated == [("a-reviewer", {"skills": ["design"]})]
    assert got["said"][-1] == "testing: taken off Reviewer."


def test_a_skills_push_names_the_agents_multica_refuses_this_login_each_time(stack):
    h, _ = sign_in(stack, "tok-ann")
    stack.board.live[1]["skills"] = ["testing"]
    stack.board.refuse = True                                           # the watch's login is a member
    status, _, got = call(stack, "POST", "/api/skills/push", {"skill": "testing"}, h)
    assert status == 200, got
    assert "Reviewer: waits to have testing taken off." in got["said"]
    assert got["said"][-1] == ("Mandately pushes with its own Multica account: make it an admin of your workspace, "
                               "then push again.")
    led = SQLiteLedger(stack.ledger)
    try:
        assert led.marks("skills.waiting") == {}           # the command's once-a-set mark is the command's alone
    finally:
        led.db.close()


def test_a_skills_push_needs_writes_on_a_right_and_a_skill_on_main(stack):
    h, _ = sign_in(stack, "tok-cara")
    status, _, got = call(stack, "POST", "/api/skills/push", {"skill": "testing"}, h)
    assert status == 403 and "read-only for you" in got["error"]
    h, _ = sign_in(stack, "tok-ann")
    status, _, got = call(stack, "POST", "/api/skills/push", {"skill": "nope"}, h)
    assert status == 409 and got["error"] == "No skill in skills/ or .claude/skills/ on main is called nope. Your skills: testing."
    stack.writes = Writes(asks=True)                                    # some writes on is not `writes: true`
    status, _, got = call(stack, "POST", "/api/skills/push", {"skill": "testing"}, h)
    assert status == 409 and "needs your board's writes on" in got["error"]
    stack.writes, stack.board.writes = Writes.every(True), False         # the connection's own writes off
    status, _, got = call(stack, "POST", "/api/skills/push", {"skill": "testing"}, h)
    assert status == 409 and got["error"].startswith(f"{stack.board.name}: writes are off.") and \
        got["error"].endswith(" Nothing was pushed for testing."), got
    assert (stack.board.sent, stack.board.updated) == ([], []) and pushes(stack, "skill:testing") == []


def test_each_skill_row_gives_the_boards_version_beside_its_files_and_the_boards_holders(stack):
    h, _ = sign_in(stack, "tok-ann")
    _, _, got = call(stack, "GET", "/api/skills", headers=h)
    [testing] = got["skills"]
    assert (testing["version"], testing["board"]) == (skills.parse("skills/testing", {"SKILL.md": SKILL.encode()}).version,
                                                       "000000000000")
    assert testing["board_holders"] == ["Builder"] and testing["holders"] == ["Builder"]
    assert got["rules"]["skill_push"] == {"file": "cli/skills.py", "key": "sync"}


@pytest.mark.parametrize("width,scheme", [(w, c) for w in (400, 1280) for c in ("light", "dark")],
                         ids=[f"{w}-{c}" for w in (400, 1280) for c in ("light", "dark")])
def test_a_skills_push_from_its_row_at_400_and_1280_px_light_and_dark(stack, browser, width, scheme, tmp_path):
    """Skills: `testing` says its file's version beside the board's, Push to the board asks first, then sends it and
    says what it sent; frames `agents-skill-push-...`, `agents-skill-push-asking-...` and `agents-skill-pushed-...`."""
    from stack_page import _Frames, _shots
    testing = skills.parse("skills/testing", {"SKILL.md": SKILL.encode()}).version
    stack.name, stack.token = "Skill push", "tok-ann"
    frames = _Frames(stack, browser, width, scheme, _shots(tmp_path))
    p = frames.page
    try:
        frames.show("area:skills")
        row = p.locator("[data-main] [data-team-skill=testing]")
        assert row.locator("[data-skill-version]").inner_text() == \
            f"Version {testing} in skills/testing; your board holds 000000000000."
        frames.save("agents-skill-push")
        assert frames.check("area:skills") == []
        push = row.locator("[data-skill-push=testing]")
        push.get_by_role("button", name="Push to the board").click()
        assert push.locator(".confirm .q").inner_text() == (
            f"Push testing to the board? It sends version {testing} from skills/testing on main, and gives it to "
            "Builder. Mandately records the push as yours.")
        frames.save("agents-skill-push-asking")
        push.locator(".confirm").get_by_role("button", name="Push to the board").click()
        done = p.locator("[data-skill-pushed-now=testing]")
        done.wait_for()
        assert done.inner_text().startswith("You pushed testing to the board at ")
        assert f"testing: pushed version {testing}." in done.inner_text()
        assert stack.board.sent == [("testing", testing)]
        frames.save("agents-skill-pushed")
        assert [e for e, _ in frames.errors] == []
    finally:
        p.close()


def test_what_differs_on_each_card_is_what_mand_agents_check_says(stack, repo, multica):  # noqa: F811
    """Each agent's card says what differs from its file and whether it has Mandately's tools; `mand agents check`
    (cli/agents.py `sync`, read with the same sign-in's board) says the same of each, line for line."""
    from mandately.cli import agents as agents_cli
    from mandately.cli import signin
    h, _ = sign_in(stack, "tok-ann")
    _, _, got = call(stack, "GET", "/api/agents", headers=h)
    said: list[str] = []
    code = agents_cli.sync(repo, repo / ".mandately", "check", [], lambda: signin.board_reader(multica.url, "wexby")("tok-ann"),
                           lambda: None, say=said.append)
    cards = [a for a in got["agents"] if a["file"] and a["board"]]
    want = []
    for a in cards:
        b = a["board"]
        want.append(f"{a['name']}: up to date, version {a['definition']['version']}." if not b["differs"] else
                    f"{a['name']}: its {', '.join(b['differs'])} differ from {a['file']}. Run mand agents push.")
        if b["tools"] is False:
            want.append(f"{a['name']}: lacks Mandately's tools. Run mand agents push.")
    assert [ln for ln in said if not ln.startswith("On the board without a file")] == want
    assert {a["name"] for a in cards} == {"Builder", "Reviewer"} and code == 1      # Reviewer's words differ
    assert next(a for a in cards if a["name"] == "Reviewer")["board"]["differs"] == ["instructions"]


# --- Change its text on a skill (STK-3122) ------------------------------------------------------------------------------
NEW_SKILL = SKILL.replace("Run the tests for what you changed.", "Run every test, then the browser cases.")


def test_a_skills_text_opens_one_pull_request_and_says_who_holds_it(stack):
    h, _ = sign_in(stack, "tok-ann")
    status, _, got = call(stack, "GET", "/api/skill?name=testing", headers=h)
    assert status == 200, got
    assert (got["path"], got["holders"]) == ("skills/testing", ["Builder"])
    [f] = got["files"]
    assert (f["path"], f["text"]) == ("SKILL.md", SKILL)
    status, _, pr = call(stack, "POST", "/api/pull-request", {"skill": "testing", "title": "the testing skill's text changes",
                                                              "files": [{"path": "SKILL.md", "hash": f["hash"],
                                                                         "text": NEW_SKILL}]}, h)
    assert status == 200, pr
    [opened] = stack.forge.opened
    assert (opened["path"], opened["text"]) == ("skills/testing/SKILL.md", NEW_SKILL)
    assert opened["branch"].startswith("mandately/skill-testing-") and pr["held"] is True
    assert opened["title"] == "Skills: the testing skill's text changes"
    assert "A skill is an instruction to every agent that holds it. Its holders, by their files on main: Builder." \
        in opened["body"]
    assert "Ann Smith opened it from Mandately's page, on Agents." in opened["body"]
    assert "It merges on the owner's go." in opened["body"]                          # skills/* is an owner's path
    assert pr["files"][0]["path"] == "skills/testing/SKILL.md" and pr["holders"] == ["Builder"]


def test_a_skills_words_and_text_are_settings_of_its_skill_md_opened_as_its_pull_request(stack):
    """STK-4071: a skill's front matter is a setting of its SKILL.md on main (`description`; `name` is Files only, the
    folder's), and its text below it the text pattern; each opens as a change of the skill's files, as Change its text
    does. A new skill (New skill) adds its SKILL.md in skills/."""
    import json
    h, _ = sign_in(stack, "tok-ann")
    file = "skills/testing/SKILL.md"
    status, _, w = call(stack, "GET", f"/api/where?file={file}&key={json.dumps(['description'])}", headers=h)
    assert status == 200, w
    assert (w["value"], w["line"], w["control"]["kind"]) == ("How we test a change before it merges.",
                                                            f"team · {file} · description · this one counts", "text")
    status, _, r = call(stack, "POST", "/api/setting", {"file": file, "hash": w["hash"], "key": ["description"],
                                                        "value": "How we test a change and when."}, h)
    assert status == 200 and r["ok"], r
    assert r["lines"] == ["-description: How we test a change before it merges.", "+description: How we test a change and when."]
    assert (r["entry"]["skill"], r["entry"]["folder"], r["entry"]["path"]) == ("testing", "skills/testing", "SKILL.md")
    status, _, pr = call(stack, "POST", "/api/pull-request", {"files": [r["entry"]], "title": f"{file} description",
                                                              "from": "setting"}, h)
    assert status == 200, pr
    [opened] = stack.forge.opened
    assert (opened["path"], opened["text"]) == (file, SKILL.replace("change before it merges.", "change and when.", 1))
    assert opened["title"] == f"Skills: {file} description" and pr["held"] is True
    body = call(stack, "POST", "/api/setting", {"file": file, "hash": w["hash"], "body": "Run every test.\n"}, h)[2]
    assert body["ok"] and body["lines"] == ["-Run the tests for what you changed.", "+Run every test."]
    empty = call(stack, "POST", "/api/setting", {"file": file, "hash": w["hash"], "key": ["description"], "value": " "}, h)[2]
    assert empty["ok"] is False and "`description` says what the skill does" in empty["problem"]
    new = "---\nname: code-review\ndescription: How we read a change.\n---\nRead it twice.\n"
    made = call(stack, "POST", "/api/setting", {"file": "skills/code-review/SKILL.md", "create": new}, h)[2]
    assert made["ok"] and made["missing"] == "Main has no skills/code-review: this adds the skill."
    assert made["entry"]["new"] is True and made["entry"]["hash"] is None
    status, _, pr = call(stack, "POST", "/api/pull-request", {"files": [made["entry"]], "title": "A new skill"}, h)
    assert status == 200, pr
    assert (stack.forge.opened[-1]["path"], stack.forge.opened[-1]["text"]) == ("skills/code-review/SKILL.md", new)
    status, _, taken = call(stack, "POST", "/api/setting", {"file": file, "create": new}, h)
    assert status == 409 and "is a skill on main already" in taken["error"]


@pytest.mark.parametrize("files, status, says", [
    ([{"path": "SKILL.md", "text": SKILL.replace("name: testing", "name: tests")}], 422, "`name` is the folder's name, testing"),
    ([{"path": "SKILL.md", "text": SKILL.split("---\n", 2)[2]}], 422, "starts with a block between two `---` lines"),
    ([{"path": "SKILL.md", "text": SKILL}], 400, "leaves the skill as it is"),
    ([{"path": "SKILL.md", "text": NEW_SKILL, "hash": "old"}], 409, "changed on main since this page read it"),
    ([{"path": "notes.md", "text": "x"}], 404, "is not in the skill on main"),
    ([{"path": "../people.yml", "text": "x"}], 400, "its path in the skill's folder"),
])
def test_a_skills_change_that_does_not_read_is_refused_and_nothing_opens(stack, files, status, says):
    h, _ = sign_in(stack, "tok-ann")
    _, _, got = call(stack, "GET", "/api/skill?name=testing", headers=h)
    entries = [{"hash": got["files"][0]["hash"], **f} for f in files]
    code, _, pr = call(stack, "POST", "/api/pull-request", {"skill": "testing", "files": entries}, h)
    assert code == status and says in pr["error"], pr
    assert stack.forge.opened == []


def test_a_skill_with_supporting_files_opens_one_pull_request_of_the_files_it_changed(repo, tmp_path, multica):  # noqa: F811
    (repo / "skills" / "testing" / "references").mkdir(parents=True)
    (repo / "skills" / "testing" / "SKILL.md").write_text(SKILL)
    (repo / "skills" / "testing" / "references" / "checklist.md").write_text("- the unit tests\n")
    sh(repo, "git", "add", ".")
    sh(repo, "git", "commit", "--quiet", "-m", "the testing skill")
    sh(repo, "git", "push", "--quiet", "origin", "HEAD:main")
    sh(repo, "git", "fetch", "--quiet")
    srv = start(repo, tmp_path, multica, ManyForge())
    try:
        h, _ = sign_in(srv, "tok-ann")
        _, _, got = call(srv, "GET", "/api/skill?name=testing", headers=h)
        assert [f["path"] for f in got["files"]] == ["SKILL.md", "references/checklist.md"] and got["holders"] == []
        files = [{"path": f["path"], "hash": f["hash"], "text": f["text"] + "One more line.\n"} for f in got["files"]]
        status, _, pr = call(srv, "POST", "/api/pull-request", {"skill": "testing", "files": files}, h)
        assert status == 200, pr
        [opened] = srv.forge.opened
        assert opened["files"] == {"skills/testing/SKILL.md": SKILL + "One more line.\n",
                                   "skills/testing/references/checklist.md": "- the unit tests\nOne more line.\n"}
        assert "No agent's file names it yet, so no agent holds it." in opened["body"]
        h, _ = sign_in(srv, "tok-cara")
        status, _, pr = call(srv, "POST", "/api/pull-request", {"skill": "testing", "files": files}, h)
        assert status == 403 and "read-only for you" in pr["error"] and len(srv.forge.opened) == 1
    finally:
        srv.shutdown()
        srv.server_close()


def test_the_laptop_page_says_where_agents_is(repo):  # noqa: F811
    srv = admin.serve(repo, 0, token="t", announce=lambda _: None)
    import threading
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        status, _, got = call(srv, "GET", "/api/agents?t=t", headers={"X-Mand-Token": "t"})
        assert status == 404 and "mand agents check" in got["error"]
    finally:
        srv.shutdown()
        srv.server_close()



# --- the page in a browser: every control fired --------------------------------------------------------------------------
def _agents(page):
    _view(page, "area:agents")
    page.locator("[data-agent='Builder']").wait_for()


def _no_toast(page) -> None:
    """The toasts of what was just done have gone: on a phone they lie over the foot of the page, and a pointer over one
    holds it, so the pointer moves off first."""
    page.mouse.move(0, 0)
    for _ in range(200):
        if not page.locator(".toast").count():
            return
        page.wait_for_timeout(100)
    raise AssertionError("a toast stayed")


def _agent(page, name: str, tab: str | None = None):
    """An agent's own page (/agents/<file>): its card's link on the list (Agents opened first where the page is not on
    it), or a tab of it by its address (`?tab=work`, Overview the plain address)."""
    from urllib.parse import urlsplit
    view = f"lib:agents:agents/{name.lower()}.md"
    if tab:
        u, token = urlsplit(page.url), _own_token(page.url)
        query = "" if tab == "overview" else f"?tab={tab}"
        page.goto(f"{u.scheme}://{u.netloc}{address(view)}{query}{f'#token={token}' if token else ''}")
    else:
        if not page.locator(f"[data-main] [data-agent='{name}']").count():
            _agents(page)
        page.locator(f"[data-main] [data-agent='{name}']").click()
    shown = page.locator(f"[data-main][data-shown='{view}'] [data-shown-agent='{name}']")
    shown.wait_for()
    return shown


@pytest.mark.parametrize("width", [1280, 390])
def test_agents_fires_every_control_and_names_the_issue_of_each_switched_off_one(stack, browser, width):
    page = _signed_in(stack, browser, width)
    try:
        _agents(page)
        assert page.locator(".studio h1").inner_text() == "Agents"
        assert page.locator(".side [data-view='area:agents'] .count").inner_text() == "9"
        assert page.locator(".ag-items [data-agent]").evaluate_all("els => els.map((e) => e.dataset.agent)")[:2] == \
            ["Builder", "Reviewer"]
        b = _agent(page, "Builder")                                       # a card links to the agent's page
        assert "Online" in b.locator("[data-runtime=online]").inner_text() and "shop" in b.inner_text()
        assert b.locator("[data-signin=ok]").inner_text().startswith("Sign-in proven")
        assert b.locator("[data-tools=true]").count() == 1 and b.locator("[data-differs-line='']").count() == 1
        assert _agent(page, "Builder", "capabilities").locator("[data-skills] .chip").all_inner_texts() == ["testing"]
        assert _agent(page, "Builder", "work").locator("[data-stat=Runs]").inner_text().splitlines()[1] == "4"
        b = _agent(page, "Builder", "overview")
        # Show all the instructions, then fewer
        b.locator("[data-show-all=lines]").click()
        assert "Ask when a decision is not yours." in page.locator("[data-instructions]").inner_text()
        page.locator("[data-show-all=lines]").click()
        assert "Ask when a decision" not in page.locator("[data-instructions]").inner_text()
        assert page.locator("[data-main] [data-not-built]").count() == 0          # nothing on Agents is switched off
        # Push to the board: the word's confirmation, Cancel, then the push and what it sent
        push = page.locator("[data-push='Builder']")
        push.get_by_role("button", name="Push to the board").click()
        assert push.locator(".confirm .q").inner_text() == ("Push Builder to the board? It sends what differs from its "
                                                            "file on main, with the skills its file names. Mandately "
                                                            "records the push as yours.")
        push.get_by_role("button", name="Cancel").click()
        push.get_by_role("button", name="Push to the board").click()
        push.locator(".confirm").get_by_role("button", name="Push to the board").click()
        done = page.locator("[data-pushed-now='Builder']")
        done.wait_for()
        assert done.inner_text().startswith("You pushed Builder to the board at ")
        assert "testing: pushed version" in done.inner_text() and [n for n, _ in stack.board.sent] == ["testing"]
        # a change to its definition, in place (STK-4071): each key of its file a setting, its one line and what it
        # changes in words, opened as its own pull request; a skill picked from the team's and the board's
        page.locator("[data-change-agent='Builder']").click()
        ed = page.locator("[data-agent-editor='Builder']")
        role = ed.locator("[data-ag-key=role]")
        role.locator("[data-setting-layers]").wait_for()
        assert role.locator("[data-setting-layers]").inner_text().splitlines()[-1] == (
            "team · agents/builder.md · Builds what an issue asks, inside its consent. · this one counts")
        role.locator(".s-in").fill("Builds what an issue asks.")
        role.locator("[data-setting-says]").wait_for()
        assert role.locator("[data-setting-says]").inner_text() == (
            "Its description on the board reads: Builds what an issue asks.")
        role.locator("[data-setting-open]").click()
        role.get_by_role("button", name="Open the pull request").click()
        role.locator("[data-pr-opened]").wait_for()
        [opened] = stack.forge.opened
        assert opened["path"] == ".mandately/agents/builder.md"
        assert changed_lines(BUILDER, opened["text"]) == [
            "-role: Builds what an issue asks, inside its consent.", "+role: Builds what an issue asks."]
        model = ed.locator("[data-ag-key=model] select")
        assert "claude-opus-5-5" in model.locator("option").all_inner_texts()          # prices.yml's models
        skills = ed.locator("[data-ag-key=skills]")
        assert skills.locator("[data-chip]").all_inner_texts() == ["testing", "design"]
        skills.locator("[data-chip=design]").click()
        skills.locator("[data-setting-says]").wait_for()
        assert skills.locator(".diff").inner_text().splitlines() == ["-skills: [testing]", "+skills: [testing, design]"]
        skills.locator("[data-setting-discard]").click()                     # a kept box keeps it until Discard
        # its instructions, the text pattern: one pull request with its new text below the front matter
        text = ed.locator("[data-text-editor='agents/builder.md']")
        text.locator("textarea").fill("Start with `brief`.\n")
        text.get_by_role("button", name="Open as a pull request").click()
        assert text.locator(".confirm .q").inner_text() == (
            "Open this as a pull request? It changes .mandately/agents/builder.md. It is what Builder reads before it "
            "starts. Nothing is saved here; the owner's go merges it.")
        text.get_by_role("button", name="Open the pull request").click()
        ed.locator("[data-text-opened='agents/builder.md']").wait_for()
        assert changed_lines(BUILDER, stack.forge.opened[-1]["text"]) == [
            "-Start with `brief`, naming your issue.", "-Then build what it asks.", "-Run the tests you touched.",
            "-Commit on the issue's branch.", "-Open the pull request with the issue's key.", "-End with `note`.",
            "-Ask when a decision is not yours.", "+Start with `brief`."]
        _no_toast(page)
        ed.locator("[data-stop-editing]").click()
        page.locator("[data-agent-editor]").wait_for(state="detached")
        # Change its text on a skill, on the Skills tab (STK-3727): its file, then one pull request, and the question
        # names who holds it
        _agents(page)
        page.get_by_role("navigation", name="Agents, roles, skills and the runner").get_by_role("link", name="Skills").click()
        page.wait_for_selector("[data-main][data-shown='area:skills'] [data-team-skill=testing]")
        assert page.locator("[data-team-skill=testing] [data-holders] .who-n").all_inner_texts() == ["Builder"]
        page.locator("[data-change-skill=testing]").click()
        sk = page.locator("[data-skill-editor=testing]")
        area = sk.get_by_label("The text of skills/testing/SKILL.md")
        area.wait_for()
        assert area.input_value() == SKILL and sk.get_by_role("button", name="Open as a pull request").is_disabled()
        assert "null" not in sk.inner_text() and sk.locator("[data-skill-file]").count() == 0     # one file: no switch
        area.fill(NEW_SKILL)
        sk.get_by_role("button", name="Open as a pull request").click()
        assert sk.locator(".confirm .q").inner_text() == (
            "Open this as a pull request? It changes skills/testing/SKILL.md. It is an instruction to every agent that "
            "holds it: Builder. Nothing is saved here; the owner's go merges it.")
        sk.get_by_role("button", name="Open the pull request").click()
        page.locator("[data-team-skill=testing] [data-skill-opened]").wait_for()
        assert page.locator("[data-skill-editor]").count() == 0
        assert (stack.forge.opened[-1]["path"], stack.forge.opened[-1]["text"]) == ("skills/testing/SKILL.md", NEW_SKILL)
        # change it again, then discard
        page.locator("[data-change-skill=testing]").click()
        text = page.locator("[data-skill-editor=testing] textarea")
        text.press_sequentially("x")
        answered(page, "/api/skills", stack)          # the skills' read lands mid-word: the text keeps the focus,
        page.keyboard.type("y")                       # so the next key stays in it (STK-3765)
        assert text.input_value().endswith("xy")
        page.get_by_role("button", name="Discard the change").click()
        page.locator("[data-skill-editor]").wait_for(state="detached")
        # Advanced on the Roles tab: the rules every agent runs under, read-only
        _view(page, "area:roles")
        page.locator("[data-core=agents] .adv-h").click()
        assert page.locator("[data-core=agents] tr[data-may=build]").count() == 1
        page.locator("[data-core=agents] .adv-h").click()
        assert page.locator("[data-core=agents] tr").count() == 0
        # change it again, then discard; Close
        _agents(page)
        _agent(page, "Builder").locator("[data-change-agent='Builder']").click()
        skills = page.locator("[data-agent-editor='Builder'] [data-ag-key=skills]")
        skills.locator("[data-chip=design]").click()
        skills.locator("[data-setting-says]").wait_for()
        skills.locator("[data-setting-discard]").click()
        assert skills.locator("[data-chip=design]").get_attribute("aria-pressed") == "false"
        page.locator("[data-stop-editing]").click()
        page.locator("[data-agent-editor]").wait_for(state="detached")
        # an agent the board has and no file names: write its file from the board's copy, as a new file; the check
        # refuses a model prices.yml lacks
        _agent(page, "Scout")
        assert page.locator("[data-shown-agent='Scout'] [data-runtime=offline]").count() == 1
        assert page.locator("[data-shown-agent='Scout'] [data-signin]").count() == 0      # not a Claude Code runtime
        page.locator("[data-write-file='agents/scout.md']").click()
        made = page.locator("[data-new-file='agents/scout.md']")
        made.locator("[data-setting-open]").wait_for()
        assert made.locator(".diff").inner_text().splitlines()[:5] == ["+---", "+name: Scout", "+role: Reads the code.",
                                                                     "+model: gpt-5", "+---"]
        assert made.locator("[data-setting-problem]").inner_text().startswith(
            "The check refuses it: agents/scout.md: model is gpt-5, which prices.yml lacks")
        assert made.locator("[data-setting-open]").is_disabled()
        page.locator("[data-shown-agent='Scout'] [data-stop-editing]").click()
        # an agent only a role names; Open Reviewer in Roles marks its row there, whose name opens its file
        _agent(page, "Reviewer")
        assert page.locator("[data-shown-agent='Reviewer'] [data-differs-line=instructions]").count() == 1
        _agent(page, "Reviewer", "capabilities").locator("[data-open-role='Reviewer']").click()
        page.wait_for_selector("[data-main][data-shown='area:roles'] tr[data-role-row='Reviewer'][aria-current=true]")
        page.locator("tr[data-role-row='Reviewer'] [data-open-role-file]").click()
        page.wait_for_selector("[data-main][data-shown='lib:roles:roles/reviewer.md']")
        assert page.locator(".side [data-view='area:roles']").get_attribute("aria-current") == "page"
        _agents(page)
        _agent(page, "Builder")
        page.locator("[data-open-file='agents/builder.md']").click()          # its file, in Settings > Files (decision 4)
        page.wait_for_selector("[data-main][data-shown='file:agents/builder.md']")
        _agent(page, "Scout", "capabilities")                                 # no role names it
        page.get_by_role("button", name="Open Roles", exact=True).click()
        page.wait_for_selector("[data-main][data-shown='area:roles']")
        _agent(page, "Builder", "work").locator("[data-open-issue=WX-7]").click()
        page.wait_for_selector("[data-main][data-shown='issue:page:WX-7']")
        _view(page, "flow:request")                                        # Flows · Issues: the agent behind review
        page.get_by_role("tablist", name="The playbook's phases").locator(".pstep", has_text="review").first.click()
        behind = page.locator("[data-phase=review] [data-behind=Reviewer]")
        behind.wait_for()
        assert "Claude Code on shop, online" in behind.inner_text()
        assert behind.locator("[data-behind-signin=ok]").inner_text().startswith("Sign-in proven")
        _agents(page)
        assert page.evaluate("document.documentElement.scrollWidth") <= width
        assert page.errors == []
    finally:
        page.close()


FAILS = {"500": lambda route: route.fulfill(status=500, json={"error": "The board did not answer."}),
         "dropped": lambda route: route.abort(),
         "401": lambda route: route.fulfill(status=401, json={"error": "Multica refused your sign-in for the board."})}


@pytest.mark.parametrize("fail", FAILS)
def test_a_failed_read_of_the_agents_waits_its_15_s_and_shows_its_error(stack, browser, fail):
    """A failed GET /api/agents is read again no sooner than one that answered: neither Agents nor the agent behind a
    phase of Flows · Issues re-reads it on each render the failed read starts, and Agents keeps its error showing."""
    for view in ("area:agents", "flow:request"):
        page = _signed_in(stack, browser)
        reads = []
        page.route("**/api/agents", lambda route: (reads.append(route.request.url), FAILS[fail](route)))
        try:
            _view(page, view)
            if view == "area:agents":
                said = page.locator(".studio [role=alert]")
            else:
                page.get_by_role("tablist", name="The playbook's phases").locator(".pstep", has_text="review").first.click()
                said = page.locator("[data-phase=review] .status.bad")
            said.wait_for()
            page.wait_for_timeout(3000)
            assert 1 <= len(reads) <= 2, (view, len(reads))
            assert said.inner_text() == {"500": "The board did not answer.",
                                         "dropped": "The page lost Mandately's stack. Reload it in a minute.",
                                         "401": "Multica refused your sign-in for the board."}[fail]
            assert page.locator("[data-agents-none]").count() == 0                   # never read as "No agent yet."
        finally:
            page.close()


def test_the_agents_read_late_keep_an_open_confirmation_on_agents(stack, browser):
    """The read lands while "Open the pull request" asks on Agents: it draws the page again around the chosen agent's
    editor and its pull request, and the question stays (STK-3123's rule: an answer draws only what it read)."""
    page = _signed_in(stack, browser)
    try:
        _agents(page)
        _agent(page, "Builder").locator("[data-change-agent='Builder']").click()
        role = page.locator("[data-agent-editor='Builder'] [data-ag-key=role]")
        role.locator(".s-in").fill("Builds what an issue asks.")
        role.locator("[data-setting-open]").wait_for()
        role.locator("[data-setting-open]").click()
        read_lands_under(page, "/api/agent-settings", stack, role.locator(".confirm"))   # the push: its section reads again
        assert role.locator(".s-in").input_value() == "Builds what an issue asks."
        role.get_by_role("button", name="Open the pull request").click()
        role.locator("[data-pr-opened]").wait_for()
        [opened] = stack.forge.opened
        assert opened["path"] == ".mandately/agents/builder.md"
        assert changed_lines(BUILDER, opened["text"]) == [
            "-role: Builds what an issue asks, inside its consent.", "+role: Builds what an issue asks."]
        assert page.errors == []
    finally:
        page.close()


def test_a_person_without_a_right_changes_nothing_and_each_tab_says_so_once(stack, browser):
    """Cara holds no right in people.yml: New agent, Change its definition, Push to the board, New role and Change its
    text are drawn switched off (shell.js `startsChange`), and each tab says why in one sentence (STK-3975)."""
    page = browser.new_page(viewport={"width": 1280, "height": 900})
    said = ["You hold no right in people.yml, so this page is read-only for you."]
    try:
        page.goto(stack.url)
        page.fill("#mand-token", "tok-cara")
        page.click("button[type=submit]")
        page.wait_for_selector("[data-main][data-shown] .studio h1")
        _agents(page)
        main = page.locator("[data-main]")
        assert main.locator("[data-read-only]").all_inner_texts() == said
        assert main.locator("[data-new-agent]").is_disabled()
        assert _agent(page, "Builder").locator("[data-change-agent='Builder']").is_disabled()
        push = page.locator("[data-push='Builder']")
        assert push.get_by_role("button", name="Push to the board").is_disabled() and "read-only" not in push.inner_text()
        _view(page, "area:roles")
        page.locator("[data-new-role]").wait_for()
        assert main.locator("[data-read-only]").all_inner_texts() == said and main.locator("[data-new-role]").is_disabled()
        _view(page, "area:skills")
        page.locator("[data-change-skill=testing]").wait_for()
        assert main.locator("[data-read-only]").all_inner_texts() == said
        assert main.locator("[data-change-skill=testing]").is_disabled()
    finally:
        page.close()


def test_mand_admin_on_a_laptop_says_where_agents_is(repo, browser):  # noqa: F811
    import threading
    srv = admin.serve(repo, 0, token="t", announce=lambda _: None)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    page = browser.new_page()
    try:
        page.goto(srv.url)
        page.wait_for_selector("[data-main][data-shown='flow:request'] .studio h1")   # mand admin's home: Issues,
        assert page.evaluate("location.pathname") == "/flows/issues"                  # from `/`
        _view(page, "area:agents")
        assert "mand agents check" in page.locator(".nb-area").inner_text()
        # Roles reads the register from the files here (STK-3727): each role, where its file comes from, its capacity
        page.get_by_role("navigation", name="Agents, roles, skills and the runner").get_by_role("link", name="Roles").click()
        page.wait_for_selector("[data-main][data-shown='area:roles'] tr[data-role-row='Builder']")
        builder = page.locator("tr[data-role-row='Builder']")
        assert builder.locator("[data-from]").inner_text() == "default pack · packs/default/roles/builder.md"
        assert builder.locator("[data-at-once-from]").count() == 1
        page.get_by_role("navigation", name="Agents, roles, skills and the runner").get_by_role("link", name="Skills").click()
        page.wait_for_selector("[data-main][data-shown='area:skills']")
        assert "mand skills check" in page.locator(".nb-area").inner_text()
        page.goto(srv.url.split("#")[0].rstrip("/") + address("area:overview") + "#token=t&list=agents")   # the Library's
        page.wait_for_selector("[data-main][data-shown='area:agents']")      # old address: Agents now
    finally:
        page.close()
        srv.shutdown()
        srv.server_close()


# --- each agent once, whatever the board calls it (STK-3180) ----------------------------------------------------------
BOARD_NAMES = {"Scout": "GLM 5.3 Flash", "Lander": "Claude Opus 5.5", "Runner": "Claude Sonnet 5.5",
               "Conductor": "Claude Opus 5.5", "Planner": "Claude Fable 5.1", "Integrator": "Claude Sonnet 5.5",
               "Chief of staff": "Claude Opus 5.5", "Reviewer": "Claude Sonnet 5.5", "Ops": "Claude Opus 5.5",
               "Builder Azure": "GPT-5.6 Sol", "Steward Fable": "Claude Fable 5.1"}


def _board(names: dict[str, str]) -> dict:
    live = [{"id": f"id-{i}", "actor": f"multica-agent:id-{i}", "name": n, "instructions": "", "description": "",
             "model": "", "skills": [], "runtime": None} for i, n in enumerate(names)]
    return {"read": True, "error": "", "agents": live, "runtimes": {}, "skills": [], "tools": None}


def _rules(tmp_path, aliases: dict[str, str], pack: Path | None = None,
           names=("Conductor", "Reviewer", "Steward Fable")) -> Path:
    """A pack (the operating team's pack without one) as the operating team's rules hold it: the shadow files of its three reviewing
    agents (or `names`'), and people.yml's aliases for them, by id (the operating team's .mandately/people.yml)."""
    import shutil
    import yaml
    folder = tmp_path / "rules"
    shutil.copytree(pack or private_pack(), folder)
    people = yaml.safe_load((folder / "people.yml").read_text())
    people.update(agents=sorted(set(aliases.values())), aliases=aliases)
    (folder / "people.yml").write_text(yaml.safe_dump(people))
    shutil.rmtree(folder / agents.DIR, ignore_errors=True)    # the operating team's own files give way to these
    (folder / agents.DIR).mkdir()
    for name in names:
        (folder / agents.DIR / f"{name.lower().replace(' ', '-')}.md").write_text(
            f"---\nname: {name}\nrole: the operating team's {name}.\n---\nIts instructions live in the control plane.\n")
    return folder


def _agents_data(tmp_path, folder: Path, board: dict, ledger=None) -> dict:
    from mandately.cli import agents as agents_cli
    return agents_cli.data(tmp_path, folder, policy.load(folder), ledger or SQLiteLedger(), admin._register(folder),
                           board, [], datetime.now(timezone.utc))


def test_the_private_packs_agents_list_once_whatever_the_board_calls_them(tmp_path):
    """The owner, on STK-3081: "how many agents do we have, 11 or 23?" The files and roles say Conductor, the board says
    Conductor (Claude Opus 5.5): each of the 11 is one row, and the role whose agent the board lacks is one row too."""
    board = _board([f"{n} ({m})" for n, m in BOARD_NAMES.items()])
    ids = {a["name"].split(" (")[0]: a["actor"] for a in board["agents"]}
    folder = _rules(tmp_path, {n: ids[n] for n in ("Reviewer", "Steward Fable", "Conductor")})
    got = _agents_data(tmp_path, folder, board)
    a = by_name(got)
    assert len(got["agents"]) == 13 and set(a) == set(BOARD_NAMES) | {"Builder", "Doctor"}
    assert [x["name"] for x in got["agents"][:3]] == ["Conductor", "Reviewer", "Steward Fable"]    # a file first
    for name, model in BOARD_NAMES.items():
        assert a[name]["board"]["name"] == f"{name} ({model})", name
    assert a["Conductor"]["board"]["actor"] == ids["Conductor"] and a["Conductor"]["roles"][0]["name"] == "Conductor"
    assert a["Builder"]["board"] is None and a["Builder"]["file"] is None and a["Builder"]["roles"]   # the board lacks it
    assert a["Doctor"]["board"] is None and a["Doctor"]["roles"][0]["name"] == "Doctor"   # the default pack's, STK-4543


def test_a_name_joins_its_board_agent_by_the_id_people_yml_or_a_push_gives_it(tmp_path):
    board = _board(["Overseer", "Second look", "Lander (Claude Opus 5.5)", "Lander (Claude Sonnet 5.5)"])
    folder = _rules(tmp_path, {"Conductor": "multica-agent:id-0"}, policy.DEFAULT_PACK, ("Conductor", "Reviewer", "Lander"))
    led = SQLiteLedger()
    d = agents.parse(".mandately/agents/reviewer.md", (folder / agents.DIR / "reviewer.md").read_text())
    agents.pushed(d, "multica-agent:id-1", None, datetime.now(timezone.utc), Actor("ann@wexby.test", "Ann"), led)
    a = by_name(_agents_data(tmp_path, folder, board, led))
    assert a["Conductor"]["board"]["name"] == "Overseer"                  # people.yml's alias gives its id
    assert a["Reviewer"]["board"]["name"] == "Second look"                # the ledger's push of it does
    assert a["Lander"]["board"] is None                                   # two board agents could be it: neither is
    assert a["Lander (Claude Opus 5.5)"]["board"] and a["Lander (Claude Sonnet 5.5)"]["board"]
    assert agents.joined(["Ops"], [{"id": 1, "name": "ops"}, {"id": 2, "name": "Ops (GPT-5.6 Sol)"}], {}) == \
        {"ops": {"id": 1, "name": "ops"}}                                 # its own name first


def test_an_agent_named_with_its_model_is_its_roles_agent_for_dispatch_and_the_screen_alike(tmp_path):
    """The owner's choice of 2026-11-16 (STK-3765 step 3): `Conductor (Claude Opus 5.5)` on the board is the Conductor
    role's agent. The Agents screen joined it so (STK-3180) while dispatch read a name or an alias only: it gave the
    role nothing, and the cracks said "no agent named Conductor on the board". Both join by core.agents `joined` now,
    and core.plans `acts_as` reads the name without its note. Two such agents are neither, for both."""
    from mandately.core import dispatch, plans
    from mandately.core.roles import Role
    for names, joins in ((["Conductor (Claude Opus 5.5)"], True),
                         (["Conductor (Claude Opus 5.5)", "Conductor (Claude Sonnet 5.5)"], False)):
        board = _board(names)
        folder = _rules(tmp_path / str(len(names)), {}, policy.DEFAULT_PACK, ("Conductor",))
        pol = policy.load(folder)
        role = Role("roles/conductor.md", "Conductor", "Plans.", ("plan",), "", agent="Conductor")
        live = {a["name"].lower(): Actor(a["actor"], a["name"], "agent") for a in board["agents"]}
        screen = by_name(_agents_data(tmp_path, folder, board))["Conductor"]["board"]
        given = dispatch.board_agent(role, live, pol)
        assert (screen["name"] if screen else None) == (given.name if given else None) == (names[0] if joins else None)
        assert plans.acts_as(live[names[0].lower()], role, pol)


class NamedBoard(FakeBoard):
    """A board whose agents carry their model in their names, as the operating team's do before the cutover (B13)."""
    capabilities = frozenset({"agents"})
    writes = True

    def __init__(self, names):
        self.live = _board(names)["agents"]

    def agents(self):
        return copy.deepcopy(self.live)

    def skills(self):
        return []

    def mcp_servers(self):
        raise HttpError("GET", "https://board.example/api/mcp-servers", 404)     # no library: servers stay as they are

    def create_agent(self, *args, **kwargs):
        raise AssertionError("a second agent was made")

    def update_agent(self, *args, **kwargs):
        raise AssertionError("an agent of another name was changed")


@pytest.mark.parametrize("action", ["check", "push"])
def test_a_push_never_makes_a_second_agent_beside_one_of_another_name(tmp_path, action):
    from mandately.cli import agents as agents_cli
    rules = _rules(tmp_path / "repo", {"Conductor": "multica-agent:id-0"}, policy.DEFAULT_PACK)
    rules.rename(tmp_path / "repo" / ".mandately")
    (tmp_path / "repo" / ".mandately" / "connections.yml").write_text("board:\n  kind: multica\n  workspace: wexby\n")
    said = []
    board = NamedBoard(["Conductor (Claude Opus 5.5)", "Reviewer (Claude Sonnet 5.5)", "Steward Fable (Claude Fable 5.1)"])
    code = agents_cli.sync(tmp_path / "repo", tmp_path / "repo" / ".mandately", action, [], lambda: board,
                           SQLiteLedger, unmerged=True, by=Actor("ann@wexby.test", "Ann"), say=said.append)
    assert code == 1
    assert said[:3] == [
        "Conductor: your board has it as Conductor (Claude Opus 5.5). Rename it Conductor there, or name it Conductor "
        "(Claude Opus 5.5) in .mandately/agents/conductor.md. Then run this again.",
        "Reviewer: your board has it as Reviewer (Claude Sonnet 5.5). Rename it Reviewer there, or name it Reviewer "
        "(Claude Sonnet 5.5) in .mandately/agents/reviewer.md. Then run this again.",
        "Steward Fable: your board has it as Steward Fable (Claude Fable 5.1). Rename it Steward Fable there, or name "
        "it Steward Fable (Claude Fable 5.1) in .mandately/agents/steward-fable.md. Then run this again."]
    assert not any(line.startswith("On the board without a file") for line in said)
    if action == "push":                                                  # the page's Push to the board: refused
        with pytest.raises(local.CliError, match=r"Your board has Conductor as Conductor \(Claude Opus 5.5\), so "
                                                 "nothing was pushed. Rename it Conductor there"):
            agents_cli.sync(tmp_path / "repo", tmp_path / "repo" / ".mandately", "push", ["Conductor"], lambda: board,
                            SQLiteLedger, unmerged=True, by=Actor("ann@wexby.test", "Ann"), say=said.append, page=True)


# --- an agent's issues: the latest few, the rest behind Show all (STK-3180) ------------------------------------------------
def test_an_agents_issues_come_newest_first():
    pol = policy.load(policy.DEFAULT_PACK)
    led = SQLiteLedger()
    t0 = datetime(2026, 11, 16, 9, tzinfo=timezone.utc)
    for i, key in enumerate(["WX-1", "WX-2", "WX-3", "WX-1"]):
        led.put(Row(f"r{i}", "run", "ok", t0 + timedelta(minutes=i), t0, closed=t0 + timedelta(minutes=i + 1),
                    data={"agent": "a", "request": key, "outcome": "ok"}))
    got = metrics.agent_runs(pol, led, t0 - timedelta(days=1), t0 + timedelta(hours=1))
    assert got["a"]["issues"] == ["WX-1", "WX-3", "WX-2"]                  # WX-1's newest run is the newest of all


def test_an_agent_with_200_issues_shows_its_count_and_the_latest_few(stack, browser):
    led = SQLiteLedger(stack.ledger)
    now = datetime.now(timezone.utc)
    for i in range(200):                                                    # WX-1000 the newest
        at = now - timedelta(seconds=i + 1)
        led.put(Row(f"board:WX-{1000 + i}/runs/t", "run", "ok", at, at, closed=at,
                    data={"agent": "multica-agent:a-builder", "request": f"WX-{1000 + i}", "outcome": "ok"}))
    led.db.close()
    page = _signed_in(stack, browser, 1280)
    try:
        _agents(page)
        b = _agent(page, "Builder", "work")
        assert b.locator("[data-stat=Issues]").inner_text().splitlines()[1] == "202"
        assert b.locator("[data-open-issue]").all_inner_texts() == ["WX-1000", "WX-1001", "WX-1002", "WX-1003", "WX-1004"]
        b.locator("[data-show-all=issues]").click()
        page.locator("[data-shown-agent='Builder'] [data-issues-shown='202']").wait_for()
        assert b.locator("[data-open-issue]").count() == 202
        assert b.locator("[data-show-all=issues]").inner_text() == "Show less"
        b.locator("[data-show-all=issues]").click()
        page.locator("[data-shown-agent='Builder'] [data-issues-shown='5']").wait_for()
        assert b.locator("[data-show-all=issues]").inner_text() == "Show all 202 issues"
        assert page.errors == []
    finally:
        page.close()


# --- the team's skills in .claude/skills/ (STK-3180) -------------------------------------------------------------------
REVIEW_SKILL = """---
name: review
description: How we review a change: the brief first, then the diff.
---
Read the brief, then the diff.
"""


def test_a_skill_in_claude_skills_is_listed_and_its_change_opens_in_its_own_folder(repo, tmp_path, multica):  # noqa: F811
    (repo / ".claude" / "skills" / "review").mkdir(parents=True)
    (repo / ".claude" / "skills" / "review" / "SKILL.md").write_text(REVIEW_SKILL)    # a colon YAML refuses
    (repo / ".claude" / "skills" / "notes.md").write_text("A loose file, no skill.\n")
    sh(repo, "git", "add", ".")
    sh(repo, "git", "commit", "--quiet", "-m", "the review skill, where Claude Code loads it")
    sh(repo, "git", "push", "--quiet", "origin", "HEAD:main")
    sh(repo, "git", "fetch", "--quiet")
    board_routes(multica)
    srv = start(repo, tmp_path, multica)
    try:
        h, _ = sign_in(srv, "tok-ann")
        status, _, got = call(srv, "GET", "/api/skills", headers=h)
        assert status == 200 and got["problems"] == [], got
        [k] = got["skills"]
        assert (k["name"], k["path"], k["description"]) == ("review", ".claude/skills/review",
                                                           "How we review a change: the brief first, then the diff.")
        _, _, one = call(srv, "GET", "/api/skill?name=review", headers=h)
        assert one["path"] == ".claude/skills/review"
        new = REVIEW_SKILL + "Then the tests.\n"
        status, _, pr = call(srv, "POST", "/api/pull-request", {"skill": "review", "files": [
            {"path": "SKILL.md", "hash": one["files"][0]["hash"], "text": new}]}, h)
        assert status == 200, pr
        [opened] = srv.forge.opened
        assert (opened["path"], opened["text"]) == (".claude/skills/review/SKILL.md", new)
        assert pr["files"][0]["path"] == ".claude/skills/review/SKILL.md"
    finally:
        srv.shutdown()
        srv.server_close()
