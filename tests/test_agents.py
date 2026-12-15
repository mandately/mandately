"""Agent definitions as files (STK-2675): `.mandately/agents/<name>.md` parsed and checked, pushed to the board's agents
by `mand agents push` (the real Multica connection on recorded-shape responses), each push on the ledger, and the
version each run used stamped on its row."""
from __future__ import annotations

import shutil
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from mandately import cli
from mandately.adapters import multica
from mandately.cli import agents as agents_cli
from mandately.cli import local
from mandately.core import agents, control, engine, policy
from mandately.core.events import Actor, Event
from mandately.core.ledger import SQLiteLedger
from mandately.core.policy import PolicyError
from fake_http import WS, Fake, multica_routes

PACK = Path(__file__).resolve().parents[1] / "src" / "mandately" / "packs" / "default"
T0 = datetime(2026, 11, 16, 9, 0, tzinfo=timezone.utc)
OWNER = Actor("ann@wexby.example", "Ann")
BUILDER = """---
name: claude
role: Builds what an issue asks, inside its consent.
model: claude-sonnet-5
skills: [testing]
zone: build
---
Start with `brief`, naming your issue.
"""


# --- the file ----------------------------------------------------------------------------------------------------------
def test_a_definition_is_its_block_and_its_instructions():
    d = agents.parse(".mandately/agents/claude.md", BUILDER)
    assert (d.name, d.role, d.model, d.skills, d.zone) == ("claude", "Builds what an issue asks, inside its consent.",
                                                           "claude-sonnet-5", ("testing",), "build")
    assert d.instructions == "Start with `brief`, naming your issue.\n" and len(d.version) == 12
    assert agents.parse("x.md", BUILDER.replace("naming", "with")).version != d.version   # the body is the version
    assert agents.parse("y.md", BUILDER).version == d.version                              # the path is not
    bare = agents.parse("z.md", "---\nname: Scout\n---\nRead only.\n")
    assert (bare.role, bare.model, bare.skills, bare.zone) == (None, None, None, None)


@pytest.mark.parametrize("text, why", [
    ("name: claude\n", "starts with a block between two `---` lines"),
    ("---\nname: claude\nmodle: x\n---\nhi\n", "`modle` is not a key here"),
    ("---\nrole: r\n---\nhi\n", "`name` is the agent's name on the board"),
    ("---\nname: claude\nrole: " + "r" * 256 + "\n---\nhi\n", "`role` is at most 255 characters"),
    ("---\nname: claude\nskills: testing\n---\nhi\n", "`skills` is a list"),
    ("---\nname: claude\n---\n\n", "the agent's instructions follow"),
    ("---\nname: [claude\n---\nhi\n", "is not valid YAML"),
])
def test_a_mistake_names_the_file_and_the_key(text, why):
    with pytest.raises(PolicyError, match="claude.md") as e:
        agents.parse("claude.md", text)
    assert why in str(e.value)


def test_files_are_named_in_lower_case_and_name_each_agent_once():
    with pytest.raises(PolicyError, match="named in lower case"):
        agents.load({".mandately/agents/Claude.md": BUILDER})
    with pytest.raises(PolicyError, match="claude is defined in .mandately/agents/a.md too"):
        agents.load({".mandately/agents/a.md": BUILDER, ".mandately/agents/b.md": BUILDER})


def test_the_starter_is_a_definition_that_points_at_the_tools():
    d = agents.parse("claude.md", agents.starter('Claude "the builder"'))
    assert d.name == 'Claude "the builder"'
    for tool in ("brief", "bounds", "ask", "step", "note"):
        assert f"`{tool}`" in d.instructions
    assert "merge check" in d.instructions and len(d.instructions.split()) < 200
    assert "Start your pull request's title with your issue's key" in d.instructions        # STK-3065


# --- on the ledger -----------------------------------------------------------------------------------------------------
def run(kind: str, minutes: int, task: str = "t-1") -> Event:
    return Event("board", kind, T0 + timedelta(minutes=minutes), f"WX-7/runs/{task}",
                 Actor("multica-agent:a-claude", "claude", "agent"),
                 {"job_id": task, "request": "WX-7", "agent": "multica-agent:a-claude", "runner": "multica",
                  **({"outcome": "ok", "minutes": 5, "usage": []} if kind == "run.finished" else {})},
                 id=f"multica:run:{task}:{kind}")


def test_each_run_carries_the_version_its_agent_had_when_it_started(tmp_path):
    pol = policy.load(shutil.copytree(PACK, tmp_path / ".mandately"))
    led = SQLiteLedger()
    v1 = agents.parse("claude.md", BUILDER)
    v2 = agents.parse("claude.md", BUILDER.replace("naming", "with"))
    engine.apply(run("run.started", 0, "t-0"), pol, led)                     # before any push: no version
    agents.pushed(v1, "multica-agent:a-claude", "abc123", T0 + timedelta(minutes=5), OWNER, led)
    engine.apply(run("run.started", 10, "t-1"), pol, led)
    agents.pushed(v2, "multica-agent:a-claude", "def456", T0 + timedelta(minutes=12), OWNER, led)
    engine.apply(run("run.finished", 15, "t-1"), pol, led)                   # finished after the push: still v1
    engine.apply(run("run.finished", 20, "t-2"), pol, led)                   # first seen at its finish: v2
    assert "agent_version" not in led.get("board:WX-7/runs/t-0").data
    assert led.get("board:WX-7/runs/t-1").data["agent_version"] == v1.version
    assert led.get("board:WX-7/runs/t-2").data["agent_version"] == v2.version
    row = led.get("agent:multica-agent:a-claude")
    assert (row.kind, row.state, row.data["version"], row.data["commit"]) == ("agent", "pushed", v2.version, "def456")
    assert [p["version"] for p in row.data["pushes"]] == [v1.version, v2.version]
    assert [(t.rule, t.actor) for t in led.transitions(row.id)] == [("agents.push", OWNER.id)] * 2


# --- `mand agents` -----------------------------------------------------------------------------------------------------
AGENT_LIVE = {"id": "a-claude", "name": "claude", "instructions": "Old words.", "description": "",
              "model": "claude-sonnet-5", "skills": []}


def sh(cwd: Path, *args: str) -> str:
    return subprocess.run(args, cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def merge(repo: Path) -> str:
    """Commit the working copy and push it to origin's main, as a merged pull request does; the new commit."""
    sh(repo, "git", "add", ".")
    sh(repo, "git", "commit", "--quiet", "--allow-empty", "-m", "agents")
    sh(repo, "git", "push", "--quiet", "origin", "HEAD:main")
    return sh(repo, "git", "rev-parse", "HEAD")


@pytest.fixture
def team(tmp_path, monkeypatch):
    """A repository with rules and one agent file merged on main, and the board's agent `claude` with older
    instructions."""
    for k, v in {"GIT_AUTHOR_NAME": "Ann", "GIT_AUTHOR_EMAIL": "ann@wexby.test", "GIT_COMMITTER_NAME": "Ann",
                 "GIT_COMMITTER_EMAIL": "ann@wexby.test", "MANDATELY_HOME": str(tmp_path / "home")}.items():
        monkeypatch.setenv(k, v)
    origin, repo = tmp_path / "origin.git", tmp_path / "repo"
    sh(tmp_path, "git", "init", "--quiet", "--bare", str(origin))
    sh(origin, "git", "symbolic-ref", "HEAD", "refs/heads/main")
    sh(tmp_path, "git", "clone", "--quiet", str(origin), str(repo))
    rules = repo / ".mandately"
    shutil.copytree(PACK, rules)
    (rules / "connections.yml").write_text("board:\n  kind: multica\n  workspace: wexby\n  writes: true\n")
    (rules / "zones.yml").write_text("zones:\n  build:\n    match: {label: mandately.zone=build}\n    keys: []\n")
    (rules / "agents").mkdir()
    (rules / "agents" / "claude.md").write_text(BUILDER)
    merge(repo)
    sh(repo, "git", "remote", "set-head", "origin", "main")
    live = dict(AGENT_LIVE)
    fake = Fake({**multica_routes(), ("POST", "/api/issues"): {"identifier": "WX-9"},
                 "/api/agents/a-claude": lambda q: live,
                 "/api/skills": [{"id": "s-1", "name": "testing"}, {"id": "s-2", "name": "design"}]})

    def build(section, cfg, extra=None):
        return multica.MulticaBoard(workspace="wexby", server="https://board.example", token="mul_x",
                                    writes=cfg.get("writes", False), transport=fake)
    monkeypatch.setattr(local, "build_adapter", build)
    return repo, fake, live


def mand(repo: Path, *argv: str) -> int:
    return cli.main(["-C", str(repo), "agents", *argv, "--state", str(repo.parent / "state")])


def test_check_says_what_differs_and_push_sets_it_and_records_the_version(team, capsys):
    repo, fake, live = team
    assert mand(repo, "check") == 1
    out = capsys.readouterr().out
    assert "claude: its instructions, role, skills differ from .mandately/agents/claude.md. Run mand agents push." in out
    assert [m for m, *_ in fake.sent] == []                                 # check writes nothing

    assert mand(repo, "push") == 0
    d = agents.parse("claude.md", BUILDER)
    assert f"claude: pushed version {d.version} (instructions, role, skills)." in capsys.readouterr().out
    puts = [(p, body) for m, p, _, body in fake.sent if m == "PUT" and p.startswith("/api/agents")]
    assert puts == [("/api/agents/a-claude", {"instructions": d.instructions,
                                              "description": "Builds what an issue asks, inside its consent."}),
                    ("/api/agents/a-claude/skills", {"skill_ids": ["s-1"]})]
    led = SQLiteLedger(repo.parent / "state" / "ledger.db")
    row = led.get("agent:multica-agent:a-claude")
    assert row.data["version"] == d.version and row.data["commit"] == sh(repo, "git", "rev-parse", "origin/main")
    (t,) = led.transitions(row.id)
    assert t.actor == "mandately@wexby.example"                            # the board login that pushed

    live.update(instructions=d.instructions, description=d.role, skills=["testing"])   # the board now holds it
    sent = len(fake.sent)
    assert mand(repo, "push") == 0 and len(fake.sent) == sent
    assert f"claude: up to date, version {d.version}." in capsys.readouterr().out
    assert len(list(led.transitions(row.id))) == 1                          # the same version is recorded once
    assert mand(repo, "check") == 0


def test_push_sends_only_what_is_merged_and_unmerged_files_are_for_check(team, capsys):
    repo, fake, live = team
    d = agents.parse("claude.md", BUILDER)
    live.update(instructions=d.instructions, description=d.role, skills=["testing"])   # the board holds main's file
    (repo / ".mandately" / "agents" / "claude.md").write_text(BUILDER.replace("naming", "with"))   # not merged
    assert mand(repo, "check") == 0                                         # main's file: up to date
    assert mand(repo, "check", "--unmerged") == 1
    assert "claude: its instructions differ from .mandately/agents/claude.md." in capsys.readouterr().out
    assert mand(repo, "push", "--unmerged") == 1
    assert capsys.readouterr().err.strip() == (
        "mand agents: Nothing was pushed. A push sends only the agent files merged on main, so each change has its pull "
        "request and the owner's go. To try the files in .mandately/, run mand agents check --unmerged.")
    assert [m for m, *_ in fake.sent] == []
    assert not (repo.parent / "state" / "ledger.db").exists() or \
        SQLiteLedger(repo.parent / "state" / "ledger.db").get("agent:multica-agent:a-claude") is None


def test_push_needs_writes_on_and_names_what_it_could_not_do(team, capsys):
    repo, fake, _ = team
    conns = repo / ".mandately" / "connections.yml"
    conns.write_text(conns.read_text().replace("writes: true", "writes: false"))
    merge(repo)
    assert mand(repo, "push") == 1
    err = capsys.readouterr().err
    assert "writes are off" in err and "Nothing was pushed for claude or after it." in err
    assert [m for m, *_ in fake.sent] == []


def test_a_file_whose_agent_or_zone_or_skill_is_unknown_is_named(team, capsys):
    repo, fake, _ = team
    f = repo / ".mandately" / "agents" / "claude.md"
    f.write_text(BUILDER.replace("zone: build", "zone: nowhere"))
    merge(repo)
    assert mand(repo, "check") == 1
    assert "`zone` is nowhere, which zones.yml does not name" in capsys.readouterr().err
    f.write_text(BUILDER.replace("name: claude", "name: scout"))
    merge(repo)
    assert mand(repo, "check") == 1
    out = capsys.readouterr().out
    assert "scout: no agent of that name on the board." in out and "On the board without a file: claude." in out
    f.write_text(BUILDER.replace("[testing]", "[testing, nope]"))
    merge(repo)
    assert mand(repo, "push") == 1
    assert ("claude.md: `skills` names nope, which is neither a skill of your workspace nor a folder in skills/ on "
            "main. Fix it by pull request.") in capsys.readouterr().err
    assert [m for m, *_ in fake.sent] == []                                 # refused before any write
    assert mand(repo, "check", "nobody") == 1
    assert "No agent file names nobody" in capsys.readouterr().err


# --- a team from nothing: agents made, and Mandately's tools given (STK-2804) ------------------------------------------
RUNTIME = {"id": "r-1", "name": "Claude (wx-server)", "custom_name": None, "status": "online", "provider": "claude",
           "daemon_id": "wx-server", "metadata": {"version": "2.1.280 (Claude Code)"}}


@pytest.fixture
def bare(team, monkeypatch):
    """The same repository, on a board with no agents yet, an empty MCP library and one Claude Code runtime."""
    repo, fake, live = team
    library, given, made = [], {}, {}
    fake.routes.update({"/api/agents": lambda q: [{"id": k, "name": v["name"]} for k, v in made.items()],
                        "/api/runtimes": [RUNTIME],
                        f"/api/workspaces/{WS}/mcp-servers": lambda q: list(library)})
    real = fake.__call__

    def call(method, url, headers, body):
        import json
        import urllib.parse
        path = urllib.parse.urlsplit(url).path
        if method == "POST" and path == "/api/agents":
            b = json.loads(body)
            aid = f"a-{b['name']}"
            made[aid] = {**AGENT_LIVE, "id": aid, "name": b["name"], "instructions": b["instructions"],
                         "description": b["description"], "model": b.get("model", ""), "skills": []}
            fake.routes[f"/api/agents/{aid}"] = lambda q: made[aid]
            fake.routes[f"/api/agents/{aid}/mcp-servers"] = lambda q: [{"id": s} for s in given.get(aid, [])]
            real(method, url, headers, body)
            return 201, {}, json.dumps({"id": aid}).encode()
        if method == "POST" and path == f"/api/workspaces/{WS}/mcp-servers":
            library.append({"id": "m-1", **json.loads(body)})
            real(method, url, headers, body)
            return 201, {}, json.dumps({"id": "m-1"}).encode()
        if method == "POST" and path.endswith("/mcp-servers"):
            given.setdefault(path.split("/")[3], []).append(json.loads(body)["server_id"])
        return real(method, url, headers, body)
    monkeypatch.setattr(fake, "__call__", call)

    def build(section, cfg, extra=None):
        return multica.MulticaBoard(workspace="wexby", server="https://board.example", token="mul_x",
                                    writes=cfg.get("writes", False), transport=call)
    monkeypatch.setattr(local, "build_adapter", build)
    return repo, fake, library, given, made


@pytest.mark.parametrize("status", [503, None])
def test_push_makes_the_agents_when_the_workspaces_repositories_cannot_be_read(bare, monkeypatch, capsys, status):
    """STK-3019 review: the registry only supports the push, so a 5xx or no answer from it says what to run by hand
    and the agents are still made."""
    from mandately.adapters.http import TransportError
    repo, fake, library, given, made = bare
    conns = repo / ".mandately" / "connections.yml"
    conns.write_text(conns.read_text() + "git:\n  kind: github\n  repos: [wexby/api]\n")
    merge(repo)
    real = local.build_adapter

    def down(section, cfg, extra=None):
        b = real(section, cfg, extra)
        b.http.sleep = lambda s: None                       # a retry after a 5xx waits for nothing here
        answer = b.http.transport

        def call(method, url, headers, body):
            if url.split("?")[0].endswith(f"/api/workspaces/{WS}"):
                if status is None:
                    raise TransportError(method, url, "connection refused")
                return status, {}, b'{"error": "busy"}'
            return answer(method, url, headers, body)
        b.http.transport = call
        return b
    monkeypatch.setattr(local, "build_adapter", down)
    assert mand(repo, "push") == 0
    out = capsys.readouterr().out
    assert "Could not read your workspace's repositories (" in out
    assert ("so none was registered. As a workspace admin, check with multica repo list, and run multica repo add "
            "https://github.com/wexby/api.git for any it lacks.") in out
    assert "claude: made on the runtime Claude (wx-server)." in out and "a-claude" in made
    assert not [p for m, p, *_ in fake.sent if (m, p) == ("PATCH", f"/api/workspaces/{WS}")]


def test_push_makes_a_missing_agent_on_the_runtime_and_gives_it_mandatelys_tools(bare, capsys):
    repo, fake, library, given, made = bare
    assert mand(repo, "check") == 1
    assert "claude: no agent of that name on the board. Run mand agents push to make it." in capsys.readouterr().out
    assert fake.sent == []

    assert mand(repo, "push") == 0
    out = capsys.readouterr().out
    d = agents.parse("claude.md", BUILDER)
    assert "claude: made on the runtime Claude (wx-server)." in out
    assert "Added Mandately's server to your workspace's MCP library." in out
    assert f"claude: pushed version {d.version} (skills, Mandately's tools)." in out
    created = next(body for m, p, _, body in fake.sent if (m, p) == ("POST", "/api/agents"))
    assert created == {"name": "claude", "runtime_id": "r-1", "instructions": d.instructions,
                       "description": d.role, "model": "claude-sonnet-5", "permission_mode": "public_to",
                       "invocation_targets": [{"target_type": "workspace"}]}
    assert library == [{"id": "m-1", "name": "mandately", "config": {"command": "mand", "args": ["mcp"]}}]
    assert given == {"a-claude": ["m-1"]}
    assert ("PUT", "/api/agents/a-claude/skills", {"skill_ids": ["s-1"]}) in [(m, p, b) for m, p, _, b in fake.sent]

    made["a-claude"]["skills"] = ["testing"]                 # the board now holds it all
    sent = len(fake.sent)
    assert mand(repo, "check") == 0 and mand(repo, "push") == 0
    assert len(fake.sent) == sent                            # nothing to make, add or give a second time


def test_check_names_an_agent_without_mandatelys_tools(bare, capsys):
    repo, fake, library, given, made = bare
    library.append({"id": "m-1", "name": "mandately", "config": {"command": "mand", "args": ["mcp"]}})
    assert mand(repo, "push") == 0
    given.clear()                                            # someone took the server off by hand
    capsys.readouterr()
    assert mand(repo, "check") == 1
    assert "claude: lacks Mandately's tools. Run mand agents push." in capsys.readouterr().out
    assert not any(p == f"/api/workspaces/{WS}/mcp-servers" for m, p, *_ in fake.sent)   # the library had it


@pytest.mark.parametrize("runtimes, flag, says", [
    ([], None, "No Claude Code runtime of your workspace is online"),
    ([{**RUNTIME, "status": "offline"}], None, "No Claude Code runtime of your workspace is online"),
    ([RUNTIME, {**RUNTIME, "id": "r-2", "name": "Claude (laptop)"}], None,
     "More than one Claude Code runtime is online: Claude (wx-server), Claude (laptop). Name the one for your new "
     "agents with --runtime."),
    ([RUNTIME], "nope", "No runtime of your workspace is called nope. Its runtimes: Claude (wx-server)."),
])
def test_push_names_the_runtime_it_needs(bare, capsys, runtimes, flag, says):
    repo, fake, *_ = bare
    fake.routes["/api/runtimes"] = runtimes
    assert mand(repo, "push", *(["--runtime", flag] if flag else [])) == 1
    assert says in capsys.readouterr().err
    assert fake.sent == []


def test_a_second_runtime_is_picked_by_name(bare, capsys):
    repo, fake, *_ = bare
    fake.routes["/api/runtimes"] = [RUNTIME, {**RUNTIME, "id": "r-2", "name": "Claude (laptop)"}]
    assert mand(repo, "push", "--runtime", "claude (laptop)") == 0
    assert "claude: made on the runtime Claude (laptop)." in capsys.readouterr().out
    assert next(b for m, p, _, b in fake.sent if (m, p) == ("POST", "/api/agents"))["runtime_id"] == "r-2"


def test_a_deputy_is_never_made_by_a_push_and_the_others_still_go(team, capsys):
    """STK-5865: a deputy (people.yml `deputy`) is made by hand under its own board account on its person's seat. Its
    file merged before that, with two runtimes online, stopped the whole push on "Name the one with --runtime", and that
    name would have made the deputy on the wrong runtime. Now a push leaves it, pushes the rest and ends 0; check and push
    both say how it is made."""
    repo, fake, live = team
    rules = repo / ".mandately"
    fake.routes["/api/runtimes"] = [RUNTIME, {**RUNTIME, "id": "r-2", "name": "Claude (laptop)"}]
    (rules / "zones.yml").write_text((rules / "zones.yml").read_text()
                                     + "  deputies:\n    match: {label: mandately.zone=deputies}\n    keys: []\n")
    (rules / "people.yml").write_text((rules / "people.yml").read_text()
                                      + "deputy:\n  owner: {board: deputy@wexby.example, zone: deputies, seat: owner}\n")
    (rules / "agents" / "deputy.md").write_text(BUILDER.replace("name: claude", "name: deputy")
                                                .replace("zone: build", "zone: deputies"))
    merge(repo)
    says = "deputy: no agent of that name on the board. " + agents_cli.BY_HAND
    assert mand(repo, "check") == 1
    assert says in capsys.readouterr().out
    assert mand(repo, "push") == 0
    out = capsys.readouterr().out
    assert says in out and f"claude: pushed version {agents.parse('claude.md', BUILDER).version}" in out
    assert not [p for m, p, *_ in fake.sent if (m, p) == ("POST", "/api/agents")]   # nothing made, no runtime asked


def test_a_member_login_is_told_to_become_an_admin(bare, monkeypatch, capsys):
    repo, fake, *_ = bare
    from mandately.adapters.http import HttpError
    real = local.build_adapter

    def refuse(section, cfg, extra=None):
        b = real(section, cfg, extra)
        def no(*a, **k):
            raise HttpError("POST", "/api/agents", 403, b"forbidden")
        b.http.send = no
        return b
    monkeypatch.setattr(local, "build_adapter", refuse)
    assert mand(repo, "push") == 1
    assert ("Multica refused this login a change to the workspace's agents, so claude was not made. Make the "
            "Mandately account an admin of your workspace, then run this again.") in capsys.readouterr().err


def test_with_writes_off_push_makes_no_agent_and_adds_no_server(bare, capsys):
    repo, fake, library, given, made = bare
    conns = repo / ".mandately" / "connections.yml"
    conns.write_text(conns.read_text().replace("writes: true", "writes: false"))
    merge(repo)
    assert mand(repo, "push") == 1
    err = capsys.readouterr().err
    assert "writes are off" in err and "Nothing was made: claude waits for it." in err
    assert fake.sent == [] and made == {} and library == []
    assert "/api/runtimes" not in [p for p, _ in fake.calls]          # no runtime picked for a write that cannot be

    made["a-claude"] = {**AGENT_LIVE, "id": "a-claude", "name": "claude", "skills": ["testing"]}   # made by hand
    fake.routes["/api/agents/a-claude"] = lambda q: made["a-claude"]
    fake.routes["/api/agents/a-claude/mcp-servers"] = []
    assert mand(repo, "push") == 1
    assert ("writes are off. To turn them on for the rules-on week, set `writes: true` under `board` in "
            ".mandately/connections.yml. Mandately's server was not added to your MCP library.") in \
        capsys.readouterr().err
    assert fake.sent == [] and library == []


@pytest.mark.parametrize("runtime, says", [
    ({**RUNTIME, "id": "r-2", "name": "Codex (wx-server)", "provider": "codex"},
     "The runtime Codex (wx-server) runs codex, not Claude Code, so Mandately's agents cannot run there."),
    ({**RUNTIME, "id": "r-2", "name": "Claude (laptop)", "status": "offline"},
     "The runtime Claude (laptop) is not online. Start its daemon with multica daemon start"),
])
def test_runtime_names_an_online_claude_code_runtime(bare, capsys, runtime, says):
    repo, fake, *_ = bare
    fake.routes["/api/runtimes"] = [RUNTIME, runtime]
    assert mand(repo, "push", "--runtime", runtime["name"]) == 1
    assert says in capsys.readouterr().err
    assert fake.sent == []


def test_push_registers_each_repository_of_the_rules_the_workspace_lacks(team, monkeypatch, capsys):
    """STK-3019: the rehearsal's workspace registered no repository, so the first run started in an empty folder and
    its brief failed with "No git repository". Push registers the rules' repositories, as `multica repo add` does;
    with writes off, or a login Multica refuses, it says what to run by hand and pushes the rest."""
    repo, fake, live = team
    conns = repo / ".mandately" / "connections.yml"
    conns.write_text(conns.read_text() + "git:\n  kind: github\n  repos: [wexby/api, wexby/web]\n")
    merge(repo)
    fake.routes[f"/api/workspaces/{WS}"] = {"id": WS, "repos": [{"url": "git@github.com:wexby/api.git",
                                                                  "description": "the api"}]}
    assert mand(repo, "push") == 0
    assert ("Registered https://github.com/wexby/web.git with your workspace: your agents' runs start in a checkout "
            "of it.") in capsys.readouterr().out
    patch = [b for m, p, _, b in fake.sent if (m, p) == ("PATCH", f"/api/workspaces/{WS}")]
    assert patch == [{"repos": [{"url": "git@github.com:wexby/api.git", "description": "the api"},
                                {"url": "https://github.com/wexby/web.git"}]}]        # the ssh form counts as had

    fake.routes[f"/api/workspaces/{WS}"]["repos"].append({"url": "https://github.com/wexby/web"})
    assert mand(repo, "push") == 0 and [m for m, *_ in fake.sent].count("PATCH") == 1   # nothing to add again

    fake.routes[f"/api/workspaces/{WS}"]["repos"].pop()
    real = local.build_adapter

    def member(section, cfg, extra=None):
        b = real(section, cfg, extra)
        send = b.http.send

        def no(method, path, *a, **k):
            if method == "PATCH":
                raise HttpError(method, path, 403, b"forbidden")
            return send(method, path, *a, **k)
        b.http.send = no
        return b
    from mandately.adapters.http import HttpError
    monkeypatch.setattr(local, "build_adapter", member)
    assert mand(repo, "push") == 0
    assert ("Multica refused this login a change to the workspace's repositories, so https://github.com/wexby/web.git "
            "is not registered. As a workspace admin, run multica repo add https://github.com/wexby/web.git.") in \
        capsys.readouterr().out

    monkeypatch.setattr(local, "build_adapter", real)
    conns.write_text(conns.read_text().replace("writes: true", "writes: false"))
    merge(repo)
    sent = len(fake.sent)
    mand(repo, "push")                                       # 1: the agent's changes wait for writes too
    assert ("Your workspace lacks https://github.com/wexby/web.git, and your rules are not on yet. As a workspace "
            "admin, run multica repo add https://github.com/wexby/web.git.") in capsys.readouterr().out
    assert len(fake.sent) == sent


# --- the control issue (STK-3080): made by the first push, found again by its tag -----------------------------------
def filed(fake) -> list[tuple]:
    return [(p, b) for m, p, _, b in fake.sent if m == "POST" and p == "/api/issues"]


def test_the_first_push_makes_the_control_issue_with_its_tag_and_says_so(team, capsys):
    repo, fake, live = team
    assert mand(repo, "check") == 1
    assert filed(fake) == []                                                  # check writes nothing
    assert mand(repo, "push") == 0
    out = capsys.readouterr().out
    assert ("Made the control issue, WX-9. Say hold, pause, capacity or rules on there, as a person who may release. "
            "Mandately finds it by its tag, so connections.yml needs no `control:`.") in out
    [(_, body)] = filed(fake)
    assert body["title"] == "Mandately control" and "hold and release" in body["description"]
    assert ("PUT", "/api/issues/WX-9/metadata/mandately", {"value": "control", "type": "string"}) in [
        (m, p, b) for m, p, _, b in fake.sent]
    led = SQLiteLedger(repo.parent / "state" / "ledger.db")
    assert control.at_issue(led) == "WX-9"
    assert mand(repo, "push") == 0 and len(filed(fake)) == 1                  # the second push files nothing


def test_a_control_issue_the_rules_name_is_never_made_and_one_the_board_holds_is_found(team, capsys):
    repo, fake, live = team
    conns = repo / ".mandately" / "connections.yml"
    conns.write_text(conns.read_text() + "  control: WX-1\n")
    merge(repo)
    assert mand(repo, "push") == 0
    assert filed(fake) == [] and "control issue" not in capsys.readouterr().out
    conns.write_text(conns.read_text().replace("  control: WX-1\n", ""))
    merge(repo)
    state = repo.parent / "state"
    (state / "ledger.db").unlink()
    fake.routes["/api/issues"] = lambda q: {"issues": [
        {"identifier": "WX-4", "status": "todo", "metadata": {"mandately": "control"}, "created_at": "2026-01-01T00:00:00Z"},
        {"identifier": "WX-6", "status": "todo", "metadata": {"mandately": "control"}, "created_at": "2026-02-01T00:00:00Z"},
    ] if q.get("metadata") and q["offset"] == "0" else [], "total": 2}
    assert mand(repo, "push") == 0
    out = capsys.readouterr().out
    assert ("The control issue is WX-4, found by its tag. WX-6 carry the tag too, so the oldest is used: close the "
            "others.") in out
    assert filed(fake) == [] and control.at_issue(SQLiteLedger(state / "ledger.db")) == "WX-4"


def test_a_board_that_refuses_the_control_issue_is_said_and_the_push_goes_on(team, capsys):
    repo, fake, live = team
    fake.routes[("POST", "/api/issues")] = {}                                 # the board returns no key
    assert mand(repo, "push") == 1
    cap = capsys.readouterr()
    assert "The control issue was not made (multica: the board filed the issue but returned no key)." in cap.err
    assert "press Make the control issue on your stack's page, Integrations." in cap.err
    assert any(p == "/api/agents/a-claude" for m, p, _, _ in fake.sent if m == "PUT")    # the agent was pushed anyway


def test_with_the_rules_off_the_push_makes_no_control_issue(team, capsys):
    repo, fake, _ = team
    conns = repo / ".mandately" / "connections.yml"
    conns.write_text(conns.read_text().replace("writes: true", "writes: false"))
    merge(repo)
    assert mand(repo, "push") == 1 and filed(fake) == []
