"""A team that starts from nothing (STK-2804): `mand init` on a new, empty Multica workspace (no agents, no issues, the
board's own statuses), with the agents the team names written as files for `mand agents push` to make."""
from __future__ import annotations

from pathlib import Path

import yaml

from mandately.adapters import multica
from mandately.cli import init, local
from mandately.core import agents, policy
from mandately.core.events import Actor
from fake_http import WS, Fake
from test_cli import repo, scripted  # noqa: F401 - repo is a fixture

ANN_ = Actor("ann@wexby.test", "Ann")
PACK = Path(__file__).resolve().parents[1] / "src" / "mandately" / "packs" / "default"
# A new workspace as Multica makes it: the owner and the Mandately account, its default statuses, nothing else.
STATUSES = [{"key": k, "name": k.replace("_", " ").title(), "category": k}
            for k in ("backlog", "todo", "in_progress", "in_review", "done", "blocked", "cancelled")]
EMPTY = {"/api/workspaces": [{"id": WS, "slug": "wexby", "issue_prefix": "WX"}],
         "/api/me": {"id": "u-mand", "email": "mandately@wexby.test", "name": "Mandately"},
         f"/api/workspaces/{WS}/members": [{"user_id": "u-ann", "email": "ann@wexby.test", "name": "Ann",
                                            "role": "owner"},
                                           {"user_id": "u-mand", "email": "mandately@wexby.test", "name": "Mandately",
                                            "role": "admin"}],
         "/api/agents": [], "/api/issue-statuses": {"statuses": STATUSES}, "/api/issues": {"issues": [], "total": 0}}


def empty_board(cfg: dict | None = None, routes: dict | None = None) -> multica.MulticaBoard:
    return multica.MulticaBoard(workspace="wexby", server="https://board.example", token="mul_x",
                                writes=(cfg or {}).get("writes", False), transport=Fake({**EMPTY, **(routes or {})}))


def facts() -> init.BoardFacts:
    got = init.read_board("wexby", build=lambda section, cfg: empty_board(cfg))
    assert got.note == ""
    return got


def test_an_empty_workspace_reads_as_people_and_statuses_and_no_agents():
    f = facts()
    assert {a.id for a in f.people} == {"ann@wexby.test", "mandately@wexby.test"}
    assert f.suggested_agents() == ["Planner"] and f.issue_prefix == "WX" and [s["key"] for s in f.statuses][0] == "backlog"
    assert f.account.id == "mandately@wexby.test"
    assert list(empty_board().events(*_window())) == []          # no history: the baseline reads git alone


def _window():
    from datetime import datetime, timedelta, timezone
    now = datetime.now(timezone.utc)
    return now - timedelta(days=90), now


def test_the_interview_assumes_the_default_registers_agents_and_makes_those_the_board_lacks(tmp_path):
    ask, asked = scripted("ann@wexby.test", "")
    a, f = init.interview(ask, lambda s: None, tmp_path, [], read=lambda ws: init.read_board(
        ws, build=lambda section, cfg: empty_board(cfg)), workspace="wexby")
    assert len(asked) == 2 and a.writes is True and a.workspace == "wexby"      # a new board has its rules on
    assert a.agents == ["Planner", "Builder", "Reviewer"] and a.new_agents == a.agents
    files = init.agent_files(a, f)
    assert list(files) == [f".mandately/agents/{n}.md" for n in ("planner", "builder", "reviewer")]
    assert agents.parse("builder.md", files[".mandately/agents/builder.md"]).name == "Builder"


def test_a_board_that_has_a_default_agent_keeps_it_and_is_made_the_others(tmp_path):
    here = init.BoardFacts(people=[ANN_, Actor("agent-1", "Builder", "agent")], slug="wexby", history=True)
    ask, asked = scripted("ann@wexby.test", "", "watch")
    a, _ = init.interview(ask, lambda s: None, tmp_path, [], read=lambda ws: here, workspace="wexby")
    assert a.agents == ["Builder", "Planner", "Reviewer"] and a.new_agents == ["Planner", "Reviewer"]


def test_the_rules_for_an_empty_workspace_load_and_list_the_new_agent_and_the_reader(tmp_path):
    a = init.Answers(workspace="wexby", repos=["wexby/api"], owner=["ann@wexby.test"], agents=["Builder"],
                     new_agents=["Builder"], go_paths=[".mandately/*"])
    f = facts()
    files = init.answered_files(PACK, a, f)
    for name, text in files.items():
        (tmp_path / name).write_text(text)
    pol = policy.load(tmp_path)
    people = yaml.safe_load(files["people.yml"])
    assert people["owner"] == ["ann@wexby.test"]
    assert people["agents"] == ["Builder", "mandately@wexby.test"]
    board_status = yaml.safe_load(files["lifecycle.yml"])["request"]["board_status"]
    assert set(board_status) == {s["key"] for s in STATUSES}       # every default status is mapped
    assert pol.version and local.load_connections(tmp_path)["board"]["workspace"] == "wexby"
    assert list(init.agent_files(a, f)) == [".mandately/agents/builder.md"]


def test_an_answers_file_names_new_agents_once(tmp_path):
    p = tmp_path / "answers.yml"
    p.write_text("workspace: wexby\nrepos: [wexby/api]\nowner: [ann@wexby.test]\nagents: [Builder]\n"
                 "new_agents: [Builder, Scout]\n")
    a = init.Answers.from_file(p)
    assert a.agents == ["Builder", "Scout"] and a.new_agents == ["Builder", "Scout"]
    assert list(init.agent_files(a, facts())) == [".mandately/agents/builder.md", ".mandately/agents/scout.md"]


def test_mand_init_on_an_empty_workspace_writes_the_rules_and_the_new_agents_file(repo, monkeypatch, capsys):
    from mandately import cli
    from test_cli import sh
    real = init.read_board
    monkeypatch.setattr(init, "read_board", lambda ws, build=None: real(ws, build=lambda s, c: empty_board(c)))
    answers = repo.parent / "answers.yml"
    answers.write_text("workspace: wexby\nrepos: [wexby/api]\nowner: [ann@wexby.test]\nagents: [builder, "
                       "'dependabot[bot]']\nnew_agents: [Builder]\ngo_paths: ['.mandately/*']\n")
    assert cli.main(["-C", str(repo), "init", "--answers", str(answers), "--no-push"]) == 0
    assert "Make the branch" not in capsys.readouterr().err
    listed = sh(repo, "git", "ls-tree", "-r", "--name-only", "mandately/init", ".mandately/agents/").split()
    assert listed == [".mandately/agents/builder.md"]                    # matched whatever its case; never the bot
    made = agents.parse("builder.md", sh(repo, "git", "show", "mandately/init:.mandately/agents/builder.md"))
    assert made.name == "builder"
    conns = yaml.safe_load(sh(repo, "git", "show", "mandately/init:.mandately/connections.yml"))
    assert conns["board"]["workspace"] == "wexby" and conns["git"]["repos"] == ["wexby/api"]
    people = yaml.safe_load(sh(repo, "git", "show", "mandately/init:.mandately/people.yml"))
    assert people["owner"] == ["ann@wexby.test"] and "mandately@wexby.test" in people["agents"]
    lifecycle = yaml.safe_load(sh(repo, "git", "show", "mandately/init:.mandately/lifecycle.yml"))
    assert set(lifecycle["request"]["board_status"]) == {s["key"] for s in STATUSES}
