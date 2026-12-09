"""The team's skills (STK-2732): `skills/<name>/SKILL.md` parsed and checked, pushed to the board's workspace skills by
`mand skills push` (the real Multica connection on a stand-in board that keeps what it is sent), given only to the
agents whose definition names them, each push on the ledger, the versions each run had stamped on its row, and a
change to `skills/` held for the owner's go."""
from __future__ import annotations

import json
import re
import shutil
import urllib.parse
import zipfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from conftest import FakeBoard, private_names
from mandately import cli
from mandately.adapters import multica
from mandately.cli import init, local
from mandately.cli import skills as cli_skills
from mandately.core import agents, engine, gate, policy, roles, skills
from mandately.core.events import Actor, Event
from mandately.core.ledger import SQLiteLedger
from mandately.core.policy import PolicyError
from fake_http import Fake, multica_routes
from test_agents import BUILDER, merge, sh
from test_up import wheel  # noqa: F401 - the fixture, used by name

PACK = Path(__file__).resolve().parents[1] / "src" / "mandately" / "packs" / "default"
T0 = datetime(2026, 11, 16, 9, 0, tzinfo=timezone.utc)
OWNER = Actor("ann@wexby.example", "Ann")
TESTING = """---
name: testing
description: Load before you change code. Says how this team tests a change before it merges.
---
Run the tests for what you touched. The suite is CI's.
"""
SCOUT = "---\nname: scout\nrole: Reads and reports.\n---\nRead only.\n"


# --- the files ---------------------------------------------------------------------------------------------------------
def test_a_skill_is_its_folder_its_skill_md_and_its_text_files():
    s = skills.parse("skills/testing", {"SKILL.md": TESTING.encode(), "reference.md": b"More.\n",
                                        ".gitkeep": b"", "notes/.hidden": b"x"})
    assert (s.name, s.path, s.content) == ("testing", "skills/testing", TESTING)
    assert s.description.startswith("Load before you change code.") and s.files == {"reference.md": "More.\n"}
    assert len(s.version) == 12
    assert skills.parse("skills/testing", {"SKILL.md": TESTING.encode(), "reference.md": b"Less.\n"}).version \
        != s.version                                                       # a supporting file is the version too
    assert [k.name for k in skills.load({"skills/README.md": b"loose", "skills/testing/SKILL.md": TESTING.encode(),
                                         "skills/a-b/SKILL.md": TESTING.replace("testing", "a-b", 1).encode()})] \
        == ["a-b", "testing"]                                              # a file loose in skills/ is no skill


def test_skills_in_claude_skills_read_as_the_teams_too():
    """The operating team's skills are in .claude/skills/, where Claude Code loads them (STK-3180, the owner 2026-11-10: Mandately
    reads them where they are). A description with a colon in it, which YAML refuses, reads as Claude Code reads it."""
    colon = TESTING.replace("description: Load", "description: Setup: load", 1)
    found = skills.load({".claude/skills/README.md": b"loose", ".claude/skills/a-b/SKILL.md": colon.replace(
        "testing", "a-b", 1).encode(), "skills/testing/SKILL.md": TESTING.encode(), ".claude/x/SKILL.md": b"no"})
    assert [(k.name, k.path) for k in found] == [("a-b", ".claude/skills/a-b"), ("testing", "skills/testing")]
    assert found[0].description.startswith("Setup: load")
    with pytest.raises(PolicyError, match="skills/testing is a skill of the same name. Keep one of them"):
        skills.load({"skills/testing/SKILL.md": TESTING.encode(), ".claude/skills/testing/SKILL.md": TESTING.encode()})
    with pytest.raises(PolicyError, match="is not valid YAML"):
        skills.parse("skills/testing", {"SKILL.md": TESTING.replace("name: testing", "name: testing\n- stray", 1).encode()})
    assert skills.folder_of(".claude/skills/a-b/refs/x.md") == (".claude/skills/a-b", "refs/x.md")
    assert skills.folder_of("skills/README.md") is None and skills.folder_of("docs/skills/a/SKILL.md") is None


def test_mand_skills_reads_both_folders(tmp_path):
    (tmp_path / "skills" / "testing").mkdir(parents=True)
    (tmp_path / "skills" / "testing" / "SKILL.md").write_text(TESTING)
    (tmp_path / ".claude" / "skills" / "review").mkdir(parents=True)
    (tmp_path / ".claude" / "skills" / "review" / "SKILL.md").write_text(TESTING.replace("testing", "review", 1))
    (tmp_path / ".claude" / "skills" / "notes.md").write_text("loose")
    assert cli_skills.team_names(tmp_path, True) == {"testing", "review"}
    found, _ = cli_skills.files(tmp_path, True)
    assert sorted(found) == [".claude/skills/notes.md", ".claude/skills/review/SKILL.md", "skills/testing/SKILL.md"]


@pytest.mark.parametrize("files, why", [
    ({"reference.md": b"x"}, "skills/testing: a skill's folder holds its SKILL.md"),
    ({"SKILL.md": b"name: testing\n"}, "skills/testing/SKILL.md: starts with a block between two `---` lines"),
    ({"SKILL.md": TESTING.replace("name: testing", "name: tests").encode()}, "`name` is the folder's name, testing"),
    ({"SKILL.md": TESTING.replace("description: Load", "description: ''\nx: Load").encode()},
     "`description` says what the skill does"),
    ({"SKILL.md": TESTING.replace("Load before", "L" * 1025).encode()}, "`description` is at most 1024 characters"),
    ({"SKILL.md": TESTING.split("Run the")[0].encode()}, "the skill's text follows the second `---` line"),
    ({"SKILL.md": TESTING.encode(), "logo.png": b"\x89PNG\r\n\x1a\n\xff"}, "logo.png: only text files go"),
    ({"SKILL.md": TESTING.encode(), "big.md": b"x" * (1024 * 1024 + 1)}, "big.md: is over 1 MiB"),
])
def test_a_mistake_names_the_file_and_what_is_wrong(files, why):
    with pytest.raises(PolicyError) as e:
        skills.parse("skills/testing", files)
    assert why in str(e.value)


def test_a_folder_name_the_format_does_not_take_is_refused():
    with pytest.raises(PolicyError, match="lower case letters, digits and single hyphens"):
        skills.parse("skills/Bad--Name", {"SKILL.md": TESTING.replace("testing", "Bad--Name", 1).encode()})


def test_each_guide_mand_init_writes_is_a_skill_the_push_takes():
    for g in init.load_guides(PACK):
        s = skills.parse(f"skills/{g.name}", {"SKILL.md": init.skill_text(g, "docs/guide.md").encode()})
        assert s.name == g.name


# --- the skills of the roles (STK-2982) ----------------------------------------------------------------------------------
ROLE_SKILLS = PACK / "skills"


def pack_skill_files() -> dict[str, bytes]:
    """The default pack's role skills, as a team's repository holds them: {skills/<name>/<file>: bytes}."""
    return {f"skills/{p.relative_to(ROLE_SKILLS).as_posix()}": p.read_bytes()
            for p in sorted(ROLE_SKILLS.rglob("*")) if p.is_file() and p.parent != ROLE_SKILLS}


def test_every_skill_in_the_default_pack_loads_and_has_its_roles():
    loaded = skills.load(pack_skill_files())
    offered = init.load_role_skills(PACK)
    assert [s.name for s in loaded] == sorted(s.name for s in offered) == sorted(
        ["ways-of-working", "release-gates", "triage", "testmap", "box-check"])
    for s in offered:                       # what init writes is the pack's files, whole
        assert {f"skills/{s.name}/{p}": t.encode() for p, t in s.files.items()} == {
            k: v for k, v in pack_skill_files().items() if k.startswith(f"skills/{s.name}/")}
    names = {r.name for r in roles.pack()} | {init.EVERY, init.BUILDERS}
    assert {r for s in offered for r in s.roles} <= names           # each role it names is one of the register's
    assert not {s.name for s in offered} & {g.name for g in init.load_guides(PACK)}    # no guide has a skill's name


def test_no_skill_in_the_default_pack_names_a_company_or_a_word_the_copy_rules_refuse():
    banned = [w.strip() for w in (PACK.parents[3] / "copy" / "banned.txt").read_text().splitlines()
              if w.strip() and not w.startswith("#")]
    for path, data in pack_skill_files().items():
        text = data.decode()
        assert not private_names(text), f"{path} names the operating team, a path or a host of it"
        assert "\u2014" not in text, f"{path} has an em-dash"
        hits = [w for w in banned if re.search(rf"(?<![\w-]){re.escape(w)}(?![\w-])", text, re.I)]
        assert not hits, f"{path} uses {hits}"


@pytest.mark.parametrize("agent, want", [
    ("Ops", ["ways-of-working", "triage"]),
    ("conductor", ["ways-of-working", "release-gates", "box-check"]),       # the role's agent, in any case
    ("Reviewer", ["ways-of-working", "testmap", "box-check"]),
    ("Planner", ["ways-of-working"]),
    ("claude", ["ways-of-working", "testmap", "box-check"]),                # no role: it builds
])
def test_an_agent_gets_the_skills_of_the_role_it_acts_as(agent, want):
    assert init.skills_for(agent, init.load_role_skills(PACK)) == want


def test_an_agent_file_names_its_roles_skills_and_init_writes_only_those_and_none_on_the_base():
    a = init.Answers(owner=["ann"], agents=["Ops", "claude"], new_agents=["Ops", "claude"])
    offered = init.load_role_skills(PACK)
    files = init.agent_files(a, init.BoardFacts(), offered)
    named = {p: agents.parse(p, t).skills for p, t in files.items()}
    assert named == {".mandately/agents/ops.md": ("ways-of-working", "triage"),
                     ".mandately/agents/claude.md": ("ways-of-working", "testmap", "box-check")}
    assert init.agent_files(a, init.BoardFacts())[".mandately/agents/ops.md"] == agents.starter("Ops")   # no pack
    written = init.role_skill_files(offered, files, on_base=lambda p: p == "skills/triage/SKILL.md")
    assert sorted(written) == ["skills/box-check/SKILL.md", "skills/testmap/SKILL.md",
                               "skills/ways-of-working/SKILL.md"]      # triage is the team's already; no release-gates
    body = init.pr_body(a, init.BoardFacts(), "default", True, [], [s for s in offered if s.skill in written])
    assert "4. The skills of your agents' roles, in `skills/`, with starters to fill in before you merge." in body
    assert "| Skills of the agents' roles | `ways-of-working`, `testmap` (blanks to fill in), `box-check` |" in body
    assert "Each file lists all of its agent's skills: those of its role, the guides you picked and the skills it " \
           "holds on your board now. So that push only adds skills." in body
    assert "could not read" not in body                                 # new agents hold nothing on the board yet


def test_an_agent_file_keeps_the_skills_its_agent_holds_on_the_board_and_names_the_picked_guides():
    """A file with `skills` is the agent's whole list (cli/agents.py), so init names what the board's agent holds now
    and the guides picked in the answers file beside its role's skills (STK-2982 review)."""
    ops, claude = Actor("multica-agent:a-ops", "Ops", "agent"), Actor("multica-agent:a-claude", "claude", "agent")
    a = init.Answers(owner=["ann"], agents=["Ops", "claude", "scout"], new_agents=["scout"],
                     guides={"testing": "", "design-system": "design/"})
    facts = init.BoardFacts(people=[ops, claude], agent_skills={ops.id: ["design", "triage", "Design: web"],
                                                                claude.id: []})
    files = init.agent_files(a, facts, init.load_role_skills(PACK))
    assert {p: agents.parse(p, t).skills for p, t in files.items()} == {
        ".mandately/agents/ops.md": ("ways-of-working", "triage", "testing", "design-system", "design", "Design: web"),
        ".mandately/agents/claude.md": ("ways-of-working", "testmap", "box-check", "testing", "design-system"),
        ".mandately/agents/scout.md": ("ways-of-working", "testmap", "box-check", "testing", "design-system")}
    assert init.unread_agents(a, facts) == []

    unread = init.BoardFacts(people=[ops, claude], agents_note="Multica answered 500")       # agents() failed
    assert init.agent_files(a, unread, init.load_role_skills(PACK))[".mandately/agents/ops.md"].count("design") == 1
    assert init.unread_agents(a, unread) == ["Ops", "claude"]                                # scout is new: nothing
    body = init.pr_body(a, unread, "default", True, init.load_guides(PACK), init.load_role_skills(PACK))
    assert "Mandately could not read the skills on your board of `Ops`, `claude` (Multica answered 500). Their files " \
           "leave those skills out, and that push takes them off. Add them to each file before you merge." in body


def test_read_board_reads_each_agents_skills_or_says_why_not():
    class Board(FakeBoard):
        capabilities = frozenset({"agents"})
        def __init__(self, agents):
            self._agents = agents

        def people(self):
            return [Actor("multica-agent:a-ops", "Ops", "agent")]

        def agents(self):
            if isinstance(self._agents, Exception):
                raise self._agents
            return self._agents
    facts = init.read_board("wexby", build=lambda s, c: Board([{"actor": "multica-agent:a-ops", "skills": ["design"]}]))
    assert (facts.agent_skills, facts.agents_note) == ({"multica-agent:a-ops": ["design"]}, "")
    facts = init.read_board("wexby", build=lambda s, c: Board(RuntimeError("Multica answered 500")))
    assert (facts.agent_skills, facts.agents_note, facts.note) == (None, "Multica answered 500", "")


def test_the_wheel_carries_every_skill_of_the_pack(wheel):  # noqa: F811 - the fixture
    names = set(zipfile.ZipFile(wheel).namelist())
    for p in ROLE_SKILLS.rglob("*"):
        if p.is_file():
            assert f"mandately/packs/default/skills/{p.relative_to(ROLE_SKILLS).as_posix()}" in names, p


# --- who holds which ---------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("live, named, want", [
    ([], ("testing", "design"), ["testing"]),                      # named: gets it; `design` is not the team's
    (["design", "testing"], None, ["design"]),                     # no `skills` key, or no file: loses it, keeps design
    (["testing", "old"], ("testing",), ["testing"]),               # `old` was pushed before and left skills/: it goes
    (["design", "testing"], ("testing",), None),                   # as it should be: nothing to set
])
def test_an_agent_holds_the_teams_skills_its_definition_names_and_no_other(live, named, want):
    team = {"testing"}
    assert skills.assign(live, named, team, team | {"old"}) == want


# --- on the ledger -----------------------------------------------------------------------------------------------------
def started(agent: str, minutes: int, task: str) -> Event:
    return Event("board", "run.started", T0 + timedelta(minutes=minutes), f"WX-7/runs/{task}",
                 Actor(agent, agent, "agent"), {"job_id": task, "request": "WX-7", "agent": agent,
                                                "runner": "multica"}, id=f"multica:run:{task}:started")


def test_each_run_carries_the_skill_versions_its_agent_held_when_it_started(tmp_path):
    pol = policy.load(shutil.copytree(PACK, tmp_path / ".mandately"))
    led = SQLiteLedger()
    claude, scout = "multica-agent:a-claude", "multica-agent:a-scout"
    assert skills.pushed("testing", "v1", [claude], "abc", T0 + timedelta(minutes=5), OWNER, led, "skills/testing")
    assert skills.pushed("testing", "v1", [claude], "abc", T0 + timedelta(minutes=6), OWNER, led) is None   # same
    engine.apply(started(claude, 0, "t-0"), pol, led)                       # before the push
    engine.apply(started(claude, 10, "t-1"), pol, led)
    engine.apply(started(scout, 10, "t-2"), pol, led)                       # its definition does not name it
    skills.pushed("testing", "v2", [claude, scout], "def", T0 + timedelta(minutes=12), OWNER, led)
    engine.apply(started(scout, 15, "t-3"), pol, led)
    skills.pushed("testing", None, [], None, T0 + timedelta(minutes=20), OWNER, led)   # taken out of skills/
    engine.apply(started(claude, 25, "t-4"), pol, led)
    stamped = {t: led.get(f"board:WX-7/runs/{t}").data.get("skill_versions") for t in ("t-0", "t-1", "t-2", "t-3", "t-4")}
    assert stamped == {"t-0": None, "t-1": {"testing": "v1"}, "t-2": None, "t-3": {"testing": "v2"}, "t-4": None}
    row = led.get("skill:testing")
    assert (row.kind, row.state, row.data["path"]) == ("skill", "removed", "skills/testing")
    assert [(p["version"], p["agents"]) for p in row.data["pushes"]] == [
        ("v1", [claude]), ("v2", [claude, scout]), (None, [])]
    assert [(t.rule, t.to_state) for t in led.transitions(row.id)] == [
        ("skills.push", "pushed"), ("skills.push", "pushed"), ("skills.push", "removed")]


# --- `mand skills` -----------------------------------------------------------------------------------------------------
class Workspace:
    """A stand-in Multica workspace that keeps the skills and agent skills it is sent, served through the recorded-shape
    routes of fake_http's Fake."""

    def __init__(self, names: dict[str, str] | None = None) -> None:
        self.skills = {"s-2": {"id": "s-2", "name": "design", "description": "Ours by hand.", "config": {}}}
        self.files: dict[str, dict[str, str]] = {}
        names = names or {"a-claude": "claude", "a-scout": "scout"}     # {the board's id: the agent's name}
        self.held = {a: ["s-2"] if a == "a-scout" else [] for a in names}
        self.fail_files = False                 # a file upload answers 500, as a board having a bad minute does
        self.refuse_agents = False              # an agent's skills answer 403, as Multica does to a plain member
        routes = {**multica_routes(), ("POST", "/api/issues"): {"identifier": "WX-9"},
                  "/api/agents": [{"id": a, "name": n} for a, n in names.items()],
                  "/api/skills": lambda q: list(self.skills.values())}
        for a, n in names.items():
            routes[f"/api/agents/{a}"] = (lambda a, n: lambda q: {
                "id": a, "name": n, "instructions": "", "description": "", "model": "",
                "skills": [{"id": k, "name": self.skills[k]["name"]} for k in self.held[a]]})(a, n)
        self.fake = Fake(routes)

    def give(self, agent: str, name: str) -> None:
        self.held[agent].append(next(k for k, v in self.skills.items() if v["name"] == name))

    def __call__(self, method, url, headers, body):
        path = urllib.parse.urlsplit(url).path
        parts = path.strip("/").split("/")
        if method == "PUT" and path.endswith("/files") and parts[1] == "skills" and self.fail_files:
            self.fake.sent.append((method, path, None, json.loads(body)))
            return 500, {}, b"down"
        if method == "PUT" and path.endswith("/skills") and parts[1] == "agents" and self.refuse_agents:
            self.fake.sent.append((method, path, None, json.loads(body)))
            return 403, {}, b'{"error":"only the agent owner can manage this agent"}'
        if method == "GET" and path.endswith("/files"):
            return 200, {}, json.dumps([{"id": f"{parts[2]}:{p}", "path": p}
                                        for p in self.files.get(parts[2], {})]).encode()
        status, hdrs, out = self.fake(method, url, headers, body)
        data = json.loads(body) if method != "GET" else None
        if method == "POST" and path == "/api/skills":
            sid = f"s-{len(self.skills) + 8}"
            self.skills[sid] = {"id": sid, **{k: data[k] for k in ("name", "description", "config")}}
            out = json.dumps({"id": sid}).encode()
        elif method == "PUT" and len(parts) == 3 and parts[:2] == ["api", "skills"]:
            self.skills[parts[2]].update({k: data[k] for k in ("name", "description", "config")})
        elif method == "PUT" and path.endswith("/files"):
            self.files.setdefault(parts[2], {})[data["path"]] = data["content"]
        elif method == "DELETE" and "/files/" in path:
            self.files[parts[2]].pop(urllib.parse.unquote(parts[4]).split(":", 1)[1])
        elif method == "PUT" and path.endswith("/skills") and parts[1] == "agents":
            self.held[parts[2]] = list(data["skill_ids"])
        return status, hdrs, out

    def holding(self, agent: str) -> list[str]:
        return sorted(self.skills[k]["name"] for k in self.held[agent])

    def writes(self) -> list[tuple[str, str]]:
        return [(m, p) for m, p, *_ in self.fake.sent]


@pytest.fixture
def team(tmp_path, monkeypatch):
    """A repository with rules, the agent files claude (naming testing and design) and scout (naming no skills), and
    the skill testing with one supporting file, merged on main; the board's scout holds design."""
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
    (rules / "agents").mkdir()
    (rules / "agents" / "claude.md").write_text(BUILDER.replace("[testing]", "[testing, design]")
                                                .replace("zone: build\n", ""))
    (rules / "agents" / "scout.md").write_text(SCOUT)
    (repo / "skills" / "testing").mkdir(parents=True)
    (repo / "skills" / "testing" / "SKILL.md").write_text(TESTING)
    (repo / "skills" / "testing" / "reference.md").write_text("How to run one test.\n")
    merge(repo)
    sh(repo, "git", "remote", "set-head", "origin", "main")
    ws = Workspace()

    def build(section, cfg, extra=None):
        b = multica.MulticaBoard(workspace="wexby", server="https://board.example", token="mul_x",
                                 writes=cfg.get("writes", False), transport=ws)
        b.http.sleep = lambda s: None
        return b
    monkeypatch.setattr(local, "build_adapter", build)
    return repo, ws


def mand(repo: Path, *argv: str, verb: str = "skills") -> int:
    return cli.main(["-C", str(repo), verb, *argv, "--state", str(repo.parent / "state")])


def test_check_says_what_differs_and_push_sends_main_and_gives_it_by_definition(team, capsys):
    repo, ws = team
    assert mand(repo, "check") == 1
    out = capsys.readouterr().out
    assert "testing: not on the board yet. Run mand skills push." in out
    assert "claude: holds none of your skills, and its definition gives it testing. Run mand skills push." in out
    assert "scout" not in out                               # design is not the team's: scout keeps it
    assert ws.writes() == []                                # check writes nothing

    assert mand(repo, "push") == 0
    s = skills.load({f"skills/testing/{n}": (repo / "skills" / "testing" / n).read_bytes()
                     for n in ("SKILL.md", "reference.md")})[0]
    out = capsys.readouterr().out
    assert f"testing: pushed version {s.version}." in out and "testing: given to claude." in out
    (sid,) = [k for k, v in ws.skills.items() if v["name"] == "testing"]
    main = sh(repo, "git", "rev-parse", "origin/main")
    assert ws.skills[sid]["config"] == {"mandately": {"path": "skills/testing", "version": s.version, "commit": main}}
    created = next(b for m, p, _, b in ws.fake.sent if (m, p) == ("POST", "/api/skills"))
    assert created["content"] == TESTING and created["description"] == s.description
    assert ws.files[sid] == {"reference.md": "How to run one test.\n"}
    assert ws.holding("a-claude") == ["testing"] and ws.holding("a-scout") == ["design"]

    led = SQLiteLedger(repo.parent / "state" / "ledger.db")
    row = led.get("skill:testing")
    assert (row.data["version"], row.data["commit"], row.data["agents"]) == (s.version, main,
                                                                             ["multica-agent:a-claude"])
    (t,) = led.transitions(row.id)
    assert t.actor == "mandately@wexby.example"             # the board login that pushed

    sent = len(ws.fake.sent)                                # the next pass: the board has it all
    assert mand(repo, "push") == 0 and len(ws.fake.sent) == sent
    assert f"testing: up to date, version {s.version}." in capsys.readouterr().out
    assert len(list(led.transitions(row.id))) == 1
    assert mand(repo, "check") == 0


def test_a_skill_given_by_hand_to_an_agent_whose_definition_does_not_name_it_is_taken_off(team, capsys):
    repo, ws = team
    assert mand(repo, "push") == 0
    ws.give("a-scout", "testing")                           # someone gives it in Multica
    assert mand(repo, "check") == 1
    assert "scout: holds testing of your skills, and its definition gives it none." in capsys.readouterr().out
    assert mand(repo, "push") == 0
    assert "testing: taken off scout." in capsys.readouterr().out
    assert ws.holding("a-scout") == ["design"]


def test_a_merged_change_reaches_the_board_on_the_next_pass_and_an_unmerged_one_never(team, capsys):
    repo, ws = team
    assert mand(repo, "push") == 0
    (sid,) = [k for k, v in ws.skills.items() if v["name"] == "testing"]
    f = repo / "skills" / "testing" / "SKILL.md"
    f.write_text(TESTING.replace("CI's", "the runner's"))   # not merged
    assert mand(repo, "check") == 0
    assert mand(repo, "check", "--unmerged") == 1
    assert "testing: differs from skills/testing. Run mand skills push." in capsys.readouterr().out
    assert mand(repo, "push", "--unmerged") == 1
    assert capsys.readouterr().err.strip() == (
        "mand skills: Nothing was pushed. A push sends only the skills merged on main, so each change has its pull "
        "request and the owner's go. To try the files in skills/, run mand skills check --unmerged.")

    (repo / "skills" / "testing" / "reference.md").unlink()
    (repo / "skills" / "testing" / "steps.md").write_text("One, two.\n")
    main = merge(repo)
    assert mand(repo, "push") == 0
    assert ws.files[sid] == {"steps.md": "One, two.\n"}     # the file main no longer has is gone
    assert ws.skills[sid]["config"]["mandately"]["commit"] == main
    assert ("DELETE", f"/api/skills/{sid}/files/{urllib.parse.quote(sid + ':reference.md', safe='')}") \
        in ws.writes()
    row = SQLiteLedger(repo.parent / "state" / "ledger.db").get("skill:testing")
    assert len(row.data["pushes"]) == 2 and row.data["commit"] == main


@pytest.mark.parametrize("changed", [False, True], ids=["new skill", "changed skill"])
def test_a_push_stopped_by_a_failed_file_upload_is_finished_by_the_next_pass(team, capsys, changed):
    repo, ws = team
    if changed:                                             # the board has version one; main changes the file
        assert mand(repo, "push") == 0
        (repo / "skills" / "testing" / "reference.md").write_text("How to run two tests.\n")
        main = merge(repo)
    else:
        main = sh(repo, "git", "rev-parse", "origin/main")
    s = skills.load({f"skills/testing/{n}": (repo / "skills" / "testing" / n).read_bytes()
                     for n in ("SKILL.md", "reference.md")})[0]
    capsys.readouterr()
    ws.fail_files = True
    assert mand(repo, "push") == 1
    assert "It still failed after retrying." in capsys.readouterr().err
    (sid,) = [k for k, v in ws.skills.items() if v["name"] == "testing"]
    assert "version" not in ws.skills[sid]["config"]["mandately"]   # no version for files it does not hold
    assert ws.files.get(sid, {}) == ({"reference.md": "How to run one test.\n"} if changed else {})
    assert mand(repo, "check") == 1
    assert "testing: differs from skills/testing. Run mand skills push." in capsys.readouterr().out
    led = SQLiteLedger(repo.parent / "state" / "ledger.db")
    row = led.get("skill:testing")                          # the ledger holds only what was pushed in full
    assert (len(row.data["pushes"]) if changed else row) == (1 if changed else None)

    ws.fail_files = False
    assert mand(repo, "push") == 0
    assert f"testing: pushed version {s.version}." in capsys.readouterr().out
    assert [k for k, v in ws.skills.items() if v["name"] == "testing"] == [sid]   # the same skill, not a second
    assert ws.skills[sid]["config"] == {"mandately": {"path": "skills/testing", "version": s.version, "commit": main}}
    assert ws.files[sid] == {"reference.md": (repo / "skills" / "testing" / "reference.md").read_text()}
    assert led.get("skill:testing").data["version"] == s.version
    assert mand(repo, "check") == 0


def test_a_supporting_file_name_git_would_quote_is_pushed_under_its_name(team, capsys):
    """git's plain listing quotes a name with an accent in it (core.quotePath), and that string names no file: the push
    reads the name git stores."""
    repo, ws = team
    (repo / "skills" / "testing" / "résumé.md").write_text("Één test per keer.\n")
    main = merge(repo)
    assert mand(repo, "push") == 0
    (sid,) = [k for k, v in ws.skills.items() if v["name"] == "testing"]
    assert ws.files[sid] == {"reference.md": "How to run one test.\n", "résumé.md": "Één test per keer.\n"}
    assert ws.holding("a-claude") == ["testing"]
    row = SQLiteLedger(repo.parent / "state" / "ledger.db").get("skill:testing")
    assert (row.data["commit"], row.data["agents"]) == (main, ["multica-agent:a-claude"])
    assert mand(repo, "check") == 0


def test_an_agent_file_name_git_would_quote_is_named_as_a_mistake_not_left_out(team, capsys):
    """Quoted, the name no longer ends in .md and its agent would quietly get none of the team's skills: read as git
    stores it, the push stops on it (a file name is lower case a-z, 0-9, dot, dash) and sends nothing."""
    repo, ws = team
    folder = repo / ".mandately" / "agents"
    (folder / "claude.md").rename(folder / "zoë.md")
    merge(repo)
    assert mand(repo, "push") == 1
    assert "mistake in .mandately/agents/zoë.md: an agent's file is named in lower case" in capsys.readouterr().err
    assert ws.writes() == []


def test_a_skill_taken_out_of_skills_is_taken_off_every_agent(team, capsys):
    repo, ws = team
    assert mand(repo, "push") == 0
    shutil.rmtree(repo / "skills" / "testing")
    merge(repo)
    assert mand(repo, "push") == 0
    out = capsys.readouterr().out
    assert "testing: taken off claude." in out
    assert "testing: no longer in skills/ on main, so no agent holds it now." in out
    assert ws.holding("a-claude") == []
    row = SQLiteLedger(repo.parent / "state" / "ledger.db").get("skill:testing")
    assert row.state == "removed" and row.data["pushes"][-1]["agents"] == []


def test_agents_push_gives_each_agent_the_teams_skills_its_file_names_and_takes_off_the_rest(team, capsys):
    """An agent file's change and its push carry who holds a skill: a person's login may change agents, where the
    schedule's may not. A skill merged and not on the board yet goes there in the same push."""
    repo, ws = team
    assert mand(repo, "push", verb="agents") == 0          # testing is merged; no skills pass has sent it yet
    out = capsys.readouterr().out
    s = skills.load({f"skills/testing/{n}": (repo / "skills" / "testing" / n).read_bytes()
                     for n in ("SKILL.md", "reference.md")})[0]
    assert f"testing: pushed version {s.version}." in out and "testing: given to claude." in out
    assert ws.holding("a-claude") == ["design", "testing"]
    assert ws.holding("a-scout") == ["design"]               # scout's file has no `skills`: it keeps what it has
    led = SQLiteLedger(repo.parent / "state" / "ledger.db")
    assert led.get("skill:testing").data["agents"] == ["multica-agent:a-claude"]
    sent = len(ws.fake.sent)
    assert mand(repo, "push") == 0 and len(ws.fake.sent) == sent   # the skills pass finds it all done

    (repo / ".mandately" / "agents" / "claude.md").write_text(BUILDER.replace("[testing]", "[design]")
                                                              .replace("zone: build\n", ""))
    merge(repo)
    assert mand(repo, "push", verb="agents") == 0
    assert "testing: taken off claude." in capsys.readouterr().out
    assert ws.holding("a-claude") == ["design"]
    assert led.get("skill:testing").data["agents"] == []
    assert mand(repo, "check") == 0


def test_agents_push_refused_an_agent_says_who_may_change_it(team, capsys):
    repo, ws = team
    ws.refuse_agents = True
    assert mand(repo, "push", verb="agents") == 1
    assert ("Multica refused this login a change to claude: only an agent's owner or a workspace admin may change it. "
            "The push stopped there") in capsys.readouterr().err
    assert ws.holding("a-claude") == []


def test_a_login_that_may_not_change_agents_pushes_the_content_and_names_the_agents_that_wait_once(team, capsys):
    """The schedule's Mandately account is a plain member: Multica answers 403 on an agent's skills. The pass sends the
    content, does not fail, names who waits once, and records only the holders the board has; an admin's pass gives
    them."""
    repo, ws = team
    ws.refuse_agents = True
    assert mand(repo, "push") == 0
    out = capsys.readouterr().out
    s = skills.load({f"skills/testing/{n}": (repo / "skills" / "testing" / n).read_bytes()
                     for n in ("SKILL.md", "reference.md")})[0]
    assert f"testing: pushed version {s.version}." in out
    assert "claude: waits for testing." in out
    assert "Multica lets only an agent's owner or a workspace admin change its skills" in out
    assert "sign in as a workspace admin and run mand skills push or mand agents push" in out
    assert "given to" not in out and ws.holding("a-claude") == []
    led = SQLiteLedger(repo.parent / "state" / "ledger.db")
    assert led.get("skill:testing").data["agents"] == []    # a run of claude holds no testing yet

    assert mand(repo, "push") == 0                          # the next pass: the same agents wait, said once
    out = capsys.readouterr().out
    assert "waits" not in out and "Multica lets only" not in out
    assert f"testing: up to date, version {s.version}." in out

    (repo / ".mandately" / "agents" / "scout.md").write_text(SCOUT.replace("role:", "skills: [testing]\nrole:"))
    merge(repo)
    assert mand(repo, "push") == 0                          # a new agent waits: said again, naming both
    out = capsys.readouterr().out
    assert "claude: waits for testing." in out and "scout: waits for testing." in out

    ws.refuse_agents = False                                # signed in as an admin, or the account made one
    assert mand(repo, "push") == 0
    assert "testing: given to claude and scout." in capsys.readouterr().out
    assert ws.holding("a-claude") == ["testing"] and ws.holding("a-scout") == ["design", "testing"]
    assert led.get("skill:testing").data["agents"] == ["multica-agent:a-claude", "multica-agent:a-scout"]
    assert led.marks(cli_skills.WAITING) == {}
    assert mand(repo, "check") == 0


def test_with_writes_off_the_push_says_what_it_would_send_and_the_pass_does_not_fail(team, capsys):
    repo, ws = team
    conns = repo / ".mandately" / "connections.yml"
    conns.write_text(conns.read_text().replace("writes: true", "writes: false"))
    merge(repo)
    assert mand(repo, "push") == 0
    out = capsys.readouterr().out
    assert "testing: not on the board yet. Run mand skills push." in out
    assert "Nothing was pushed: your board's writes are off." in out
    assert ws.writes() == []


def test_a_mistake_in_a_skill_stops_the_push_before_anything_is_sent(team, capsys):
    repo, ws = team
    (repo / "skills" / "testing" / "SKILL.md").write_text(TESTING.replace("name: testing", "name: tests"))
    merge(repo)
    assert mand(repo, "push") == 1
    assert "skills/testing/SKILL.md: `name` is the folder's name, testing" in capsys.readouterr().err
    assert ws.writes() == []


# --- the owner's go ----------------------------------------------------------------------------------------------------
def test_a_change_to_a_skill_waits_for_the_owners_go(tmp_path):
    d = shutil.copytree(PACK, tmp_path / ".mandately")
    (d / "people.yml").write_text("owner: [ann]\nroles:\n  release: [ann]\n  go: [ann, bea]\n  ship: [ann]\n"
                                  "agents: [claude]\n")
    pol, led = policy.load(d), SQLiteLedger()
    claude = Actor("multica-agent:a-claude", "claude", "agent")
    plain = gate.merge_check("wx/api#3", ["src/a.py"], pol, led, author=claude)
    held = gate.merge_check("wx/api#4", ["src/a.py", "skills/testing/reference.md"], pol, led, author=claude)
    assert plain.ask.who == ["ann", "bea"]
    assert held.conclusion == "pending" and held.ask.needs == "owner" and held.ask.who == ["ann"]
    assert "sensitive.go_paths" in held.ask.why and "skills/testing/reference.md" in held.ask.why


def test_a_change_to_a_skill_in_claude_skills_waits_for_the_owners_go_too(tmp_path):
    """The page opens a skill's change in .claude/skills/ as well (STK-3180), so the default pack holds that folder as
    it holds skills/: without it, such a change merged on an ordinary go."""
    d = shutil.copytree(PACK, tmp_path / ".mandately")
    (d / "people.yml").write_text("owner: [ann]\nroles:\n  release: [ann]\n  go: [ann, bea]\n  ship: [ann]\n"
                                  "agents: [claude]\n")
    pol, led = policy.load(d), SQLiteLedger()
    assert pol.sensitive([".claude/skills/x/SKILL.md", ".claude/skills/x/notes.md", ".claude/settings.json"]) == [
        ".claude/skills/x/SKILL.md", ".claude/skills/x/notes.md"]
    claude = Actor("multica-agent:a-claude", "claude", "agent")
    held = gate.merge_check("wx/api#5", [".claude/skills/x/SKILL.md"], pol, led, author=claude)
    assert held.conclusion == "pending" and held.ask.needs == "owner" and held.ask.who == ["ann"]
    assert ".claude/skills/x/SKILL.md" in held.ask.why
    assert ".claude/skills/*" in init.pack_go_paths(init.pack_dir("regulated"))


def test_mand_init_offers_skills_as_a_path_that_always_needs_the_owners_go(tmp_path):
    import yaml
    pack_paths = yaml.safe_load((PACK / "sensitive.yml").read_text())["go_paths"]
    assert "skills/*" in init.suggest_go_paths(tmp_path, pack_paths)


# --- from mand init to the board (STK-2982) ------------------------------------------------------------------------------
@pytest.fixture
def fresh(tmp_path, monkeypatch):
    """A repository with no rules yet on main, and a board whose agents are Ops and claude."""
    for k, v in {"GIT_AUTHOR_NAME": "Ann", "GIT_AUTHOR_EMAIL": "ann@wexby.test", "GIT_COMMITTER_NAME": "Ann",
                 "GIT_COMMITTER_EMAIL": "ann@wexby.test", "MANDATELY_HOME": str(tmp_path / "home")}.items():
        monkeypatch.setenv(k, v)
    origin, repo = tmp_path / "origin.git", tmp_path / "repo"
    sh(tmp_path, "git", "init", "--quiet", "--bare", str(origin))
    sh(origin, "git", "symbolic-ref", "HEAD", "refs/heads/main")
    sh(tmp_path, "git", "clone", "--quiet", str(origin), str(repo))
    (repo / "app.py").write_text("print('hi')\n")
    merge(repo)
    sh(repo, "git", "remote", "set-head", "origin", "main")
    ws = Workspace({"a-ops": "Ops", "a-claude": "claude"})

    def build(section, cfg, extra=None):
        b = multica.MulticaBoard(workspace="wexby", server="https://board.example", token="mul_x",
                                 writes=cfg.get("writes", False), transport=ws)
        b.http.sleep = lambda s: None
        return b
    monkeypatch.setattr(local, "build_adapter", build)
    real = init.read_board          # its default `build` is bound at import: unpatched, it reads the real Multica
    monkeypatch.setattr(init, "read_board", lambda w, build_=None: real(w, build=build))
    return repo, ws


def test_init_installs_each_roles_skills_and_the_push_gives_them_to_that_roles_agents(fresh, capsys):
    """The done-when: mand init names a role's skills on that role's agent and writes them, and once merged, mand skills
    push gives each to the agents of its roles and mand skills check passes. The review's case too: Ops already holds
    `design` on the board and the team picks the testing guide, and after mand agents push Ops still holds `design` and
    every agent holds the guide."""
    repo, ws = fresh
    ws.give("a-ops", "design")                              # a skill Ops holds on the board, made by hand there
    answers = repo.parent / "answers.yml"
    answers.write_text("workspace: wexby\nrepos: [wexby/api]\nowner: [ann@wexby.test]\nagents: [Ops, claude]\n"
                       "guides: [testing]\n")
    assert cli.main(["-C", str(repo), "init", "--answers", str(answers)]) == 0
    branch = "origin/mandately/init"
    assert sh(repo, "git", "log", "-1", "--format=%s", branch) == \
        "Mandately: the guides your agents follow and the skills of their roles"
    written = sh(repo, "git", "diff", "--name-only", f"{branch}~1", branch).split()
    assert written == ["guides/testing.md", *(f"skills/{n}/SKILL.md" for n in (
        "box-check", "testing", "testmap", "triage", "ways-of-working"))]
    for path in written:                                    # the pack's skill, whole; release-gates no agent named
        if path.startswith("skills/") and path != "skills/testing/SKILL.md":
            assert sh(repo, "git", "show", f"{branch}:{path}") == (PACK / path).read_text().rstrip("\n")
    held = {n: agents.parse(n, sh(repo, "git", "show", f"{branch}:.mandately/agents/{n}")).skills
            for n in ("ops.md", "claude.md")}
    assert held == {"ops.md": ("ways-of-working", "triage", "testing", "design"),
                    "claude.md": ("ways-of-working", "testmap", "box-check", "testing")}

    sh(repo, "git", "fetch", "--quiet", "origin")           # merged, with the rules on
    sh(repo, "git", "checkout", "--quiet", "-B", "main", branch)
    connections = repo / ".mandately" / "connections.yml"
    connections.write_text(connections.read_text().replace("writes: false", "writes: true"))
    merge(repo)
    capsys.readouterr()
    assert mand(repo, "push") == 0
    out = capsys.readouterr().out
    assert "triage: given to Ops." in out and "testmap: given to claude." in out
    assert "testing: given to Ops and claude." in out or "testing: given to claude and Ops." in out, out
    assert ws.holding("a-ops") == ["design", "testing", "triage", "ways-of-working"]
    assert ws.holding("a-claude") == ["box-check", "testing", "testmap", "ways-of-working"]
    led = SQLiteLedger(repo.parent / "state" / "ledger.db")
    assert {n: led.get(f"skill:{n}").data["agents"] for n in ("triage", "testmap", "ways-of-working")} == {
        "triage": ["multica-agent:a-ops"], "testmap": ["multica-agent:a-claude"],
        "ways-of-working": ["multica-agent:a-claude", "multica-agent:a-ops"]}
    assert mand(repo, "check") == 0
    out = capsys.readouterr().out
    assert all(f"{n}: up to date" in out for n in ("box-check", "testing", "testmap", "triage", "ways-of-working"))

    assert mand(repo, "push", verb="agents") == 0           # the files are each agent's whole list: nothing comes off
    out = capsys.readouterr().out
    assert "taken off" not in out and "skills" not in out, out    # its skills already agree with each file
    assert ws.holding("a-ops") == ["design", "testing", "triage", "ways-of-working"]
    assert ws.holding("a-claude") == ["box-check", "testing", "testmap", "ways-of-working"]

