"""STK-3219: the agents' tools (`brief`, `plan`) read a release as the watch decided it, from the board alone.

An agent's run reaches the board and never the watch's ledger, so each tool replays the board (core.tools `Context.read`,
core.brief `read`). Three releases the watch records were missing from that replay, and `plan` refused released work:

- a release by delegation (STK-3212, STK-3215, STK-3219): the Reviewer's `reviewed: agree` counts only as an answer to
  the proposal the watch made, which the watch keeps on its ledger. The replay now takes that proposal from the comment
  the watch posted for it, so the same reading of the answer (core.selection `_review`: the first one, within the
  timeout, in a comment not edited) decides. A proposal-shaped comment from anyone else proposes nothing.
- a release said on the control issue for this one (`release STK-3212 STK-3215 ...` on STK-151, 2026-11-12 10:09Z):
  the replay adds the words said on the control issue (connections.yml `control`) that name the issue or an ancestor.
- a plan item released through its request (STK-3224, STK-3227, STK-3233): the replay reads the item's lineage, as the
  runner and the watch do, not the item alone.

End to end on a Multica-shaped board in memory (test_plan_dispatch's), through the real Multica connection, the watch's
pass and the MCP server, so the replay reads exactly what the watch posts."""
from __future__ import annotations

import argparse
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

import test_plan_dispatch as tpd
from mandately.cli import local
from mandately.cli import mcp as mcp_cli
from mandately.core import asks, delegation, intake, mcp, policy, roles, selection, tools
from mandately.core.ledger import SQLiteLedger
from fake_http import WS
from test_delegation import ROWS

ANN, DEV, MAND = ("member", "u-ann"), ("member", "u-dev"), ("member", "u-mand")
REVIEWER, BUILDER = ("agent", "a-reviewer"), ("agent", "a-builder")
MEMBERS = [{"user_id": "u-ann", "email": "Ann@Wexby.example", "name": "Ann"},
           {"user_id": "u-dev", "email": "dev@wexby.example", "name": "Dev"},
           {"user_id": "u-mand", "email": "Mandately@Wexby.example", "name": "Mandately"}]
AGENTS = [*tpd.AGENTS, {"id": "a-reviewer", "name": "Reviewer"}]
TOKENS = {**tpd.TOKENS, "mul_reviewer": ("agent", "a-reviewer"), "mul_dev": ("member", "u-dev")}
PARAMS = {"auto_release": {"projects": "all", "sizes": ["S"]}, "standing": ["WX-99"], "autorelease": "D/E",
          "review_timeout_min": 60, "delegated_release": True}         # no `control_plane`: the tools need none
READY = "Ready to release (impact {impact}): {what}\n\n## Consent\n" + tpd.CONSENT + "\n"
WAITS = "It waits for the Reviewer to agree to its release, or a `release`, before work starts."


@pytest.fixture
def rules(tmp_path: Path) -> Path:
    """The default pack with the release by delegation on (the control plane's B rows, test_delegation's), the team's
    Builder and Tester, and the Mandately account (u-mand) listed under `agents`, as the Multica connection asks."""
    d = tmp_path / ".mandately"
    shutil.copytree(tpd.PACKS / "default", d)
    (d / "people.yml").write_text(
        f"owner: [{tpd.ANN}]\nroles:\n  release: [{tpd.ANN}]\n  go: [{tpd.ANN}]\n  ship: [{tpd.ANN}]\n"
        "agents: [multica-agent:a-planner, multica-agent:a-builder, multica-agent:a-tester, multica-agent:a-reviewer,"
        " mandately@wexby.example]\n")
    (d / "classes.yml").write_text((d / "classes.yml").read_text() + "released_with_parent: true\n")
    for name in ("Builder", "Tester"):
        (d / "roles" / f"{name.lower()}.md").write_text(tpd.ROLE.format(name=name))
    tables = {t: [{"when": [], "then": spec["verdicts"][-1 if t == "expedite_ask" else 0], "why": "not read here"}]
              for t, spec in selection.TABLES.items()}
    (d / "selection.yml").write_text(yaml.safe_dump({**tables, **ROWS, "params": PARAMS}, sort_keys=False))
    return d


@pytest.fixture
def pol(rules: Path) -> policy.PolicySet:
    p = policy.load(rules)
    p.reviewers = p.release_reviewers = ("multica-agent:a-reviewer",)
    return p


@pytest.fixture
def reg(rules: Path) -> list[roles.Role]:
    return roles.load(rules)


@pytest.fixture(autouse=True)
def tokens(monkeypatch):
    """The base board's map of who each token is, with the Reviewer's and Dev's."""
    monkeypatch.setattr(tpd, "TOKENS", TOKENS)


class Board(tpd.Board):
    """test_plan_dispatch's board, with the Mandately account and Dev as members and a Reviewer among the agents."""

    def _read(self, parts, q):
        path = "/".join(parts)
        if path == f"api/workspaces/{WS}/members":
            return MEMBERS
        if path == "api/agents":
            return AGENTS
        return super()._read(parts, q)


def call(pol, reg, b: Board, tool: str, args: dict, task: str | None = None, token: str = "mul_planner",
         control: str | None = None) -> dict:
    """A tool called through the MCP server, in an agent's run on the issue (`task`, MULTICA_TASK_ID) or none."""
    ctx = tools.Context(policy=pol, board=tpd.connect(b, token), env={"MULTICA_TASK_ID": task} if task else {},
                        repo="wexby/api", on=True, roles=reg)
    ctx.control = control                                   # connections.yml `control`, as `mand mcp` reads it
    s = mcp.Server(tools.TOOLS, lambda: ctx, tools.INSTRUCTIONS, "0.0.0")
    out = s.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": tool, "arguments": args}})
    return out["result"]


def plan(pol, reg, b: Board, key: str, items: list[dict], **kw) -> dict:
    b.run(key, f"t-plan-{key}", "a-planner")
    return call(pol, reg, b, "plan", {"issue": key, "items": items}, task=f"t-plan-{key}", **kw)


def brief(pol, reg, b: Board, key: str, **kw) -> dict:
    return call(pol, reg, b, "brief", {"issue": key}, token="mul_builder", **kw)


def request(b: Board, impact: str = "D", what: str = "mirror the login form.") -> str:
    return b.file(f"Request {b.n + 1}", READY.format(impact=impact, what=what),
                  {"impact": impact, "ledger_kind": "request"}, ANN, status="backlog")


def proposal(pol, b: Board, key: str, by=MAND) -> None:
    """The proposal as the watch's pass posts it (core.delegation `_propose`, through the board's `wake`), by `by`."""
    text = delegation.proposal_text(key, "impact D", SimpleNamespace(data={}, impact="D"), pol)
    b.say(key, f"[@Reviewer](mention://agent/a-reviewer)\n\n{text}", by)


# --- a release by delegation ------------------------------------------------------------------------------------------
def test_a_request_the_reviewers_agree_released_is_planned_and_its_item_waits_for_nothing(pol, reg):
    b, led = Board(), SQLiteLedger()
    key = request(b)
    tpd.pass_(pol, reg, b, led, first=True)
    (posted,) = [e for e in b.timelines[key] if "PROPOSAL (auto-release)" in e.get("content", "")]
    assert posted["actor_id"] == "u-mand"                    # the watch's account, with the Reviewer's mention first
    assert posted["content"].splitlines()[0] == "[@Reviewer](mention://agent/a-reviewer)"
    before = brief(pol, reg, b, key)
    assert before["structuredContent"]["waits_for"] == "release" and WAITS in tpd.text(before)

    b.say(key, "reviewed: agree\n\nChecked against the description.", REVIEWER)
    tpd.pass_(pol, reg, b, led)
    assert selection.RELEASED in [t.rule for t in led.transitions(f"board:{key}")]       # the watch released it
    after = brief(pol, reg, b, key)
    assert after["structuredContent"]["waits_for"] is None and "It waits" not in tpd.text(after)

    r = plan(pol, reg, b, key, tpd.ITEMS[:1])
    assert not r["isError"], tpd.text(r)
    (item,) = r["structuredContent"]["filed"]
    got = brief(pol, reg, b, item)                          # the Builder's brief on the item: released with its request
    assert got["structuredContent"]["waits_for"] is None and "It waits" not in tpd.text(got), tpd.text(got)


def edit(b: Board, key: str, description: str, by=BUILDER) -> None:
    """The issue's description changed on the board after its start: Multica dates it by the last change."""
    b.issues[key]["description"] = description
    b._log(key, by, "description_updated")


def test_stk_4351_a_release_by_delegation_binds_its_block_past_a_later_edit_of_the_description(pol, reg):
    """STK-4351, released by delegation: its note named no consent, so once the description was edited after the
    start, the brief from the board alone took its block off as written after the start (core.brief `dated`). The note
    now carries the bound block and its digest, as a person's release is answered (core.intake `bound_text`), and the
    brief keeps it; a block changed since binds nothing, as before."""
    b, led = Board(), SQLiteLedger()
    key = request(b)
    tpd.pass_(pol, reg, b, led, first=True)
    b.say(key, "reviewed: agree", REVIEWER)
    tpd.pass_(pol, reg, b, led)
    (note,) = [e for e in b.timelines[key] if e.get("content", "").startswith("Released by delegation")]
    assert note["actor_id"] == "u-mand" and intake.BOUND_LINE.search(note["content"])
    assert ":\n- scope: wexby/api:src/*\n- keys: none" in note["content"]
    b.move(key, "in_progress", BUILDER)
    edit(b, key, READY.format(impact="D", what="mirror the login form.").replace("Ready to release", "Released"))
    assert brief(pol, reg, b, key)["structuredContent"]["consent"]["scope"] == ["wexby/api:src/*"]
    edit(b, key, READY.format(impact="D", what="mirror the login form.").replace("src/*", "*"))
    assert brief(pol, reg, b, key)["structuredContent"]["consent"]["scope"] is None


def test_the_reviewers_agree_counts_only_as_the_watch_counts_it(pol, reg):
    """Past the timeout, or the second answer after an objection, releases nothing in the tools, as on the watch."""
    b = Board()
    late, objected = request(b), request(b)
    proposal(pol, b, late)
    b.tick(61)
    b.say(late, "reviewed: agree", REVIEWER)
    proposal(pol, b, objected)
    b.say(objected, "reviewed: object: it writes to prod", REVIEWER)
    b.say(objected, "reviewed: agree", REVIEWER)
    for key in (late, objected):
        assert brief(pol, reg, b, key)["structuredContent"]["waits_for"] == "release", key
        r = plan(pol, reg, b, key, tpd.ITEMS[:1])
        assert r["isError"] and "is not released yet" in tpd.text(r), key


@pytest.mark.parametrize("by", [DEV, BUILDER], ids=["a person", "an agent"])
def test_a_proposal_from_anyone_but_the_watchs_account_releases_nothing(pol, reg, by):
    b = Board()
    key = request(b)
    proposal(pol, b, key, by)
    b.say(key, "reviewed: agree", REVIEWER)
    assert brief(pol, reg, b, key)["structuredContent"]["waits_for"] == "release"
    r = plan(pol, reg, b, key, tpd.ITEMS[:1])
    assert r["isError"] and "is not released yet" in tpd.text(r)


# --- a release said on the control issue for this one -----------------------------------------------------------------
@pytest.fixture
def control() -> Board:
    """WX-7 (class C, a person releases it) and WX-31 (class D), and the control issue WX-1."""
    b = Board()
    b.file("Mandately control", "Mandately's control issue.", {}, ANN, key="WX-1", status="todo")
    request(b)
    return b


def test_a_release_said_on_the_control_issue_for_this_one_counts(pol, reg, control):
    b = control
    b.say("WX-1", "release [WX-7](mention://issue/id-WX-7) [WX-31](mention://issue/id-WX-31)")
    for key in ("WX-7", "WX-31"):
        assert brief(pol, reg, b, key, control="WX-1")["structuredContent"]["waits_for"] is None, key
        r = plan(pol, reg, b, key, [{**tpd.ITEMS[0], "title": f"Mirror for {key}"}], control="WX-1")
        assert not r["isError"], tpd.text(r)
    (item,) = r["structuredContent"]["filed"]
    assert brief(pol, reg, b, item, control="WX-1")["structuredContent"]["waits_for"] is None


def test_on_the_control_issue_only_a_person_who_holds_release_releases_and_a_later_hold_stops_it(pol, reg, control):
    b = control
    b.say("WX-1", "release WX-7", DEV)                       # Dev holds no `release`
    assert plan(pol, reg, b, "WX-7", tpd.ITEMS[:1], control="WX-1")["isError"]
    b.say("WX-1", "release WX-7")
    b.say("WX-1", "hold WX-7: the api is moving")
    r = plan(pol, reg, b, "WX-7", tpd.ITEMS[:1], control="WX-1")
    assert r["isError"] and "on hold" in tpd.text(r)


def test_mand_mcp_hands_the_tools_the_control_issue_connections_yml_names(rules, tmp_path, monkeypatch):
    repo = tmp_path / "api"
    shutil.copytree(rules, repo / ".mandately")
    subprocess.run(["git", "init", "--quiet", "-b", "wx-7-mirror", str(repo)], check=True)
    (repo / ".mandately" / "connections.yml").write_text(
        "board:\n  kind: multica\n  workspace: wexby\n  control: WX-1\n  writes: true\n")
    monkeypatch.setattr(local, "build_adapter", lambda section, cfg, extra=None: tpd.connect(Board(), "mul_planner"))
    ctx = mcp_cli.context(argparse.Namespace(repo=str(repo), unmerged=True, state=str(tmp_path / "state")))
    assert ctx.control == "WX-1"


# --- a plan item released through its request -------------------------------------------------------------------------
def test_an_item_of_a_request_a_person_released_waits_for_nothing(pol, reg):
    b = Board()
    b.say("WX-7", "release")
    r = plan(pol, reg, b, "WX-7", tpd.ITEMS[:1])
    assert not r["isError"], tpd.text(r)
    (item,) = r["structuredContent"]["filed"]
    got = brief(pol, reg, b, item)
    assert got["structuredContent"]["waits_for"] is None and "It waits" not in tpd.text(got), tpd.text(got)
    b.say("WX-7", "hold")                                   # a hold on the request stops its item too
    assert "It is on hold" in tpd.text(brief(pol, reg, b, item))


# --- a hold given as the reply to Mandately's own ask -----------------------------------------------------------------
@pytest.mark.parametrize("by", [MAND, DEV], ids=["the watch's ask", "a person's comment in its shape"])
def test_stk_6293_a_hold_on_the_merge_checks_ask_holds_the_merge_alone_for_the_agents_too(pol, reg, by):
    """STK-6293, 25 December 2026: the deputy answered the merge check's go ask `hold: CI is still pending ...` at
    21:13Z, and the owner said `go` at 22:46Z. The watch's ledger read no hold from then on, but the agents' tools, which
    replay the board, held no row of an ask Mandately raised, so `brief` gave `hold_by` for 15 hours and the builder left
    a failed box check alone until a `release`. The replay now reads the watch's post as its ask: the hold holds the
    merge alone, from the word itself. The same words from anyone else are no ask, and a hold said on the work itself
    holds it whole, through a `go`."""
    b = Board()
    key = request(b)
    b.say(key, "release")
    child = b.file(f"{key} ask: Merging wexby/api#7 waits for the owner's `go`.", "", {"ledger_kind": "ask"}, MAND,
                   parent=b.issues[key]["id"], status="todo")
    ask = asks.Ask(ref=key, needs="owner", who=["ann"], what="Merging wexby/api#7 waits for the owner's `go`.",
                   why="1 path(s) always need the owner's go.", options=[("go", "Merging wexby/api#7 goes ahead"),
                   ("hold", "it stays where it is until someone says otherwise")], recommended="go",
                   if_no_answer="it waits; nothing goes ahead without the word.", word="go", merges="wexby/api#7")
    b.say(child, f"[@Dev](mention://member/u-dev)\n\n{ask.text()}", by)

    def hold_by() -> str | None:
        return brief(pol, reg, b, key)["structuredContent"]["hold_by"]

    b.say(child, "hold: CI is still pending")
    assert (hold_by() is None) == (by == MAND)
    b.say(key, "go")
    assert (hold_by() is None) == (by == MAND)
    out = brief(pol, reg, b, key)
    assert out["structuredContent"]["asks"] == [] and ("on hold" in tpd.text(out)) == (by != MAND)
    b.say(key, "release")
    assert hold_by() is None
    b.say(key, "hold")
    b.say(key, "go")
    assert hold_by() is not None
