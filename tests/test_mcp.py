"""Mandately's MCP server and its twelve tools (STK-2675, STK-2733, STK-2686, STK-2684, STK-2685, STK-3053, STK-4543,
STK-4843):
the protocol over stdio, each call's schema check, and each tool with the real core and the real Multica and GitHub
connections on recorded-shape responses (fake_http.py's), so no test touches the network. The run is an agent's that
Multica's daemon started on WX-7 (`MULTICA_TASK_ID`). The `plan` tool and the dispatch it feeds are tested end to end in
test_plan_dispatch.py, the `explain` tool in test_explain.py."""
from __future__ import annotations

import argparse
import base64
import io
import json
import re
import shutil
import sqlite3
import subprocess
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from mandately import cli
from mandately.adapters import github, multica
from mandately.cli import local
from mandately.cli import mcp as mcp_cli
from mandately.core import asks, brief, engine, gate, mcp, policy, roles, steps, tools, watch
from mandately.core.events import Actor, Event
from mandately.core.ledger import SCHEMA_VERSION, Row, SQLiteLedger
from fake_http import MEMBERS, T0, WS, Fake, entry, issue, multica_routes

PACK = Path(__file__).resolve().parents[1] / "src" / "mandately" / "packs" / "default"
ANN = "ann@wexby.example"
RUN = {"MULTICA_TASK_ID": "t-1"}
DESCRIPTION = "Mirror the login page.\n\n## Consent\nscope: wexby/api:src/*\nkeys: none\n"
GOOD_ASK = {"issue": "WX-7", "kind": "decide", "question": "Widen the scope to docs/?",
            "why": "The login page has a docs page that names the old flow.",
            "options": [{"reply": "widen", "does": "the docs page changes in this pull request"},
                        {"reply": "narrow", "does": "it stays; a later issue changes it"}],
            "recommended": "widen", "if_no_answer": "the change leaves docs/ as it is."}


@pytest.fixture
def pol(tmp_path: Path) -> policy.PolicySet:
    d = tmp_path / ".mandately"
    shutil.copytree(PACK, d)
    (d / "people.yml").write_text(f"owner: [{ANN}]\nroles:\n  release: [{ANN}]\n  go: [{ANN}]\n  ship: [{ANN}]\n"
                                  "agents: [multica-agent:a-claude, mandately@wexby.example]\n")
    return policy.load(d)


def timeline() -> list[dict]:
    """WX-7, class D: Ann files it, gives it to the agent, and the agent starts it."""
    return [entry("g1", 0, "member", "u-ann", "created"),
            entry("g2", 5, "member", "u-ann", "assignee_changed", details={"to_id": "a-claude", "to_type": "agent"}),
            entry("g3", 10, "agent", "a-claude", "status_changed", details={"from": "todo", "to": "in_progress"})]


def connect(tl: list[dict], writes: bool = True, extra: dict | None = None,
            description: str = DESCRIPTION) -> tuple[multica.MulticaBoard, Fake]:
    def issues(q):
        last = max((multica._ts(e["created_at"]) - T0).total_seconds() / 60 for e in tl)
        return {"issues": [issue("WX-7", last, created=0, labels=[{"name": "impact-d"}], description=description)]}
    one = issue("WX-7", 10, created=0, labels=[{"name": "impact-d"}], description=description)
    fake = Fake({**multica_routes(), "/api/issues": issues, "/api/issues/WX-7": one,
                 "/api/issues/WX-7/timeline": tl,
                 "/api/issues/WX-7/task-runs": [{"id": "t-1", "agent_id": "a-claude", "kind": "assignment",
                                                 "started_at": "2026-11-16T09:10:00Z", "status": "running"}],
                 ("POST", "/api/issues/WX-7/comments"): {"id": "c-1"},
                 ("POST", "/api/issues/WX-31/comments"): {"id": "c-31"},
                 ("POST", "/api/issues"): {"id": "id-WX-31", "identifier": "WX-31"}, **(extra or {})})
    return multica.MulticaBoard(workspace="wexby", server="https://board.example", token="mul_x", writes=writes,
                                transport=fake), fake


def server(pol, tl=None, writes=True, env=RUN) -> tuple[mcp.Server, Fake]:
    b, fake = connect(timeline() if tl is None else tl, writes)
    ctx = tools.Context(policy=pol, board=b, env=env, repo="wexby/api", branch_issue=None, on=writes)
    return mcp.Server(tools.TOOLS, lambda: ctx, tools.INSTRUCTIONS, "0.0.0"), fake


def call(s: mcp.Server, name: str, args: dict) -> dict:
    out = s.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": args}})
    return out["result"]


def text(result: dict) -> str:
    return result["content"][0]["text"]


CHILD = "/api/issues/WX-31/comments"      # the ask's own sub-issue, WX-31, under WX-7 (STK-3354)


def posts(fake: Fake, path: str = CHILD) -> list[dict]:
    return [body for method, p, _, body in fake.sent if method == "POST" and p == path]


def filed(fake: Fake) -> list[dict]:
    return [body for method, p, _, body in fake.sent if method == "POST" and p == "/api/issues"]


# --- the protocol ----------------------------------------------------------------------------------------------------
def test_the_server_speaks_mcp_over_stdio_and_lists_the_twelve_tools(pol):
    s, _ = server(pol)
    lines = [{"jsonrpc": "2.0", "id": 1, "method": "initialize",
              "params": {"protocolVersion": "2025-06-18", "capabilities": {}, "clientInfo": {"name": "t"}}},
             {"jsonrpc": "2.0", "method": "notifications/initialized"},
             {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
             {"jsonrpc": "2.0", "id": 3, "method": "ping"},
             {"jsonrpc": "2.0", "id": 4, "method": "resources/list"}]
    out = io.StringIO()
    s.serve(io.StringIO("\n".join(json.dumps(m) for m in lines) + "\nnot json\n"), out)
    got = [json.loads(line) for line in out.getvalue().splitlines()]
    assert [g.get("id") for g in got] == [1, 2, 3, 4, None]                 # a notification gets no answer
    init = got[0]["result"]
    assert init["protocolVersion"] == "2025-06-18" and init["capabilities"] == {"tools": {"listChanged": False}}
    assert init["serverInfo"]["name"] == "mandately" and "call brief first" in init["instructions"].lower()
    listed = got[1]["result"]["tools"]
    assert [t["name"] for t in listed] == ["brief", "bounds", "ask", "step", "note", "propose", "inbox", "review", "plan",
                                           "explain", "heal", "rerun"]
    assert all(t["inputSchema"]["type"] == "object" and t["inputSchema"]["additionalProperties"] is False
               and t["description"] for t in listed)
    assert got[2]["result"] == {}
    assert got[3]["error"]["code"] == mcp.NO_METHOD and got[4]["error"]["code"] == mcp.PARSE_ERROR


def test_an_unknown_protocol_version_gets_the_newest_and_a_server_that_cannot_start_still_answers():
    def broken():
        raise local.CliError("Your rules are not on main yet")
    s = mcp.Server(tools.TOOLS, broken, version="0.0.0")
    init = s.handle({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "1999-01-01"}})
    assert init["result"]["protocolVersion"] == mcp.PROTOCOLS[0]
    r = call(s, "brief", {"issue": "WX-7"})
    assert r["isError"] and "Your rules are not on main yet" in text(r) and "Nothing was posted" in text(r)


def test_each_call_is_checked_against_its_schema_before_anything_runs(pol):
    s, fake = server(pol)
    r = call(s, "ask", {"issue": "WX-7", "kind": "maybe", "question": "", "options": [{"reply": "a"}], "extra": 1})
    assert r["isError"] and fake.calls == []                                # nothing read, nothing posted
    problems = r["structuredContent"]["problems"]
    assert "`why` is missing" in problems and "`extra` is not an argument of this tool" in problems
    assert "`kind` is one of decide, go, ship, release, test" in problems and "`question` is empty" in problems
    assert "`options`[0].does is missing" in problems
    r = call(s, "bounds", {"paths": "src/a.py"})
    assert r["isError"] and r["structuredContent"]["problems"] == ["`paths` is an array"]
    r = call(s, "brief", {"issue": "not a key"})
    assert r["isError"] and "`issue` has the wrong form (your issue's key, like WX-12" in text(r)
    assert mcp.check({"type": "integer"}, True) == ["the value is an integer"]     # a bool is no integer


# --- brief and bounds ------------------------------------------------------------------------------------------------
def test_brief_gives_the_issue_its_class_its_consent_and_the_owners_paths(pol):
    s, fake = server(pol)
    r = call(s, "brief", {"issue": "wx-7"})
    assert not r["isError"]
    t = text(r)
    assert t.startswith("Mandately: this session works on WX-7 (Title WX-7).")
    assert "It is class D, internal and reversible" in t and "Its consent: scope: wexby/api:src/*; keys: none." in t
    assert ".github/workflows/*" in t and t.endswith("If your conversation is compacted, call brief again.")
    data = r["structuredContent"]
    assert (data["issue"], data["class"], data["waits_for"], data["hold_by"]) == ("WX-7", "D", None, None)
    assert data["consent"] == {"scope": ["wexby/api:src/*"], "keys": [], "other": []}
    assert not [m for m, *_ in fake.sent]                                   # a read posts nothing


def test_brief_names_an_issue_the_board_lacks_and_asks_for_one_when_none_is_named(pol):
    s, _ = server(pol)
    r = call(s, "brief", {"issue": "WX-99"})
    assert r["isError"] and "Your board has no issue WX-99" in text(r)
    r = call(s, "brief", {})
    assert r["isError"] and text(r).startswith("Name your issue")


def test_in_the_watch_week_every_tool_says_the_rules_are_off_and_does_nothing(pol):
    s, fake = server(pol, writes=False)
    for name, args in (("brief", {"issue": "WX-7"}), ("ask", GOOD_ASK), ("note", {"issue": "WX-7", "summary": "x"})):
        r = call(s, name, args)
        assert not r["isError"] and text(r) == tools.OFF and r["structuredContent"] == {"on": False}
    assert fake.calls == []


def every_path(pol: policy.PolicySet) -> policy.PolicySet:
    """`pol` with classes.yml `consent_scope: all`: an issue's scope binds every path at the merge."""
    return replace(pol, consent_scope="all")


@pytest.mark.parametrize("scope", ["held", "all"])
def test_bounds_says_for_each_path_inside_outside_or_the_owners_go(pol, scope):
    s, _ = server(pol if scope == "held" else every_path(pol))
    r = call(s, "bounds", {"issue": "WX-7", "paths": ["src/login.py", "./docs/login.md", ".github/workflows/ci.yml"]})
    got = {p["path"]: p["verdict"] for p in r["structuredContent"]["paths"]}
    assert got == {"src/login.py": "inside", "docs/login.md": "outside", ".github/workflows/ci.yml": "owner_go"}
    t = text(r)
    if scope == "held":         # the default: the merge check holds scope to the paths that need the owner's go
        assert ("docs/login.md: outside WX-7's consent. Your rules bind scope only on the paths that need the owner's "
                "go, so the merge check does not fail on it. Name it in your note.") in t
        assert "Leave it" not in t
    else:
        assert "docs/login.md: outside WX-7's consent. " + tools.OUTSIDE in t
    assert ".github/workflows/ci.yml: always needs the owner's go, and it is outside WX-7's consent." in t
    # STK-3326: the merge check asks for a line the change needs; the agent never asks for consent itself
    assert "ask before" not in t and t.count(tools.OUTSIDE) == (1 if scope == "held" else 2)
    assert t.endswith("decides the merge.")


# --- ask ---------------------------------------------------------------------------------------------------------------
def test_an_ask_reaches_the_owner_in_the_one_shape_and_closes_on_the_reply(pol):
    tl = timeline()
    s, fake = server(pol, tl)
    r = call(s, "ask", GOOD_ASK)
    assert not r["isError"] and text(r).startswith(f"Asked {ANN} on WX-31, a sub-issue of WX-7 assigned to them.")
    assert r["structuredContent"]["on"] == "WX-31" and r["structuredContent"]["who"] == [ANN]
    # STK-3354: its own sub-issue, assigned to the one person, with the ask as its one comment and no mention
    (child,) = filed(fake)
    assert child["title"] == "WX-7 ask: Widen the scope to docs/?"
    assert (child["parent_issue_id"], child["assignee_type"], child["assignee_id"]) == ("id-WX-7", "member", "u-ann")
    assert posts(fake, "/api/issues/WX-7/comments") == []
    (body,) = posts(fake)
    posted = body["content"]
    assert "mention://" not in posted and body["suppress_agent_ids"] == ["a-claude"]
    assert posted.startswith("ASK (decide): Widen the scope to docs/?\nThe login page has a docs page")
    assert "- `widen`: the docs page changes in this pull request (recommended)" in posted
    assert posted.endswith("If no answer: the change leaves docs/ as it is.\nReply: `widen` or `narrow`.\n\n"
                           f"For WX-7.\n\n{asks.TOOL_MARK}")

    # the agent's comment is on WX-31, then Ann's reply there: the watch opens the ask for WX-7, closes it, and wakes
    # the agent on WX-7, since a reply on WX-31 alone starts no run of the agent that holds WX-7
    tl31 = [entry("h1", 15, "agent", "a-claude", "created"),
            {**entry("h2", 20, "agent", "a-claude", content=posted)},
            entry("h3", 40, "member", "u-ann", content="Widen. Say so in the PR")]
    one = issue("WX-7", 10, created=0, labels=[{"name": "impact-d"}], description=DESCRIPTION)
    ask31 = {**issue("WX-31", 40, created=15, metadata={"ledger_kind": "ask"}), "parent_issue_id": "id-WX-7"}
    extra = {"/api/issues": lambda q: {"issues": [ask31, {**one, "updated_at": ask31["updated_at"]}]
                                       if q.get("offset") in (None, "0", 0) else []},
             "/api/issues/id-WX-7": one, "/api/issues/WX-31": ask31, "/api/issues/WX-31/timeline": tl31}
    led = SQLiteLedger()
    b, wfake = connect(tl, extra=extra)
    res = watch.run_once(pol, led, b, start=T0 - timedelta(minutes=5), now=T0 + timedelta(minutes=60))
    (row,) = asks.asked("WX-7", led)
    assert (row.state, row.closed, row.data["word"], row.data["by"]) == ("answered", T0 + timedelta(minutes=40),
                                                                         "widen", ANN)
    assert row.refs == ["board:WX-7", "board:WX-31"] and (row.data["child"], row.data["to"]) == ("WX-31", ANN)
    assert row.data["asked_by"] == "multica-agent:a-claude" and row.data["who"] == [ANN] and res.answered == 1
    assert [t.rule for t in led.transitions(row.id)] == ["ask.opened", "ask.answered"]
    assert asks.waiting("WX-7", led) == []                                  # the watch's own asks never see it
    (woke,) = posts(wfake, "/api/issues/WX-7/comments")
    assert woke["content"].startswith("[@claude](mention://agent/a-claude)\n\nAnn replied `widen` on "   # the board's
                                      "WX-31 to your ask about WX-7: Widen the scope to docs/?")      # name (STK-3326)

    # and the brief tells the agent the answer: with the watch's ledger it reads the ask's sub-issue too
    b2, _ = connect(tl, extra=extra)
    ctx = tools.Context(policy=pol, board=b2, env=RUN, repo="wexby/api", branch_issue=None, on=True, ledger=led)
    r = call(mcp.Server(tools.TOOLS, lambda: ctx, tools.INSTRUCTIONS, "0.0.0"), "brief", {"issue": "WX-7"})
    assert f"{ANN} replied `widen` to the ask: Widen the scope to docs/?" in text(r)
    assert r["structuredContent"]["asks"] == [{"what": "Widen the scope to docs/?", "state": "answered",
                                               "reply": "widen", "by": ANN}]
    # STK-3065: a pull request whose title names its issue is how a `go` on the issue reaches it
    assert "Start your pull request's title with WX-7, so a `go` on WX-7 counts for it." in text(r)
    assert r["structuredContent"]["title_starts_with"] == "WX-7"


def test_an_equal_open_ask_is_not_posted_twice(pol):
    s, fake = server(pol)
    body = (call(s, "ask", GOOD_ASK), posts(fake))[1][0]
    s2, fake2 = server(pol, timeline() + [entry("g4", 20, "agent", "a-claude", content=body["content"])])
    r = call(s2, "ask", GOOD_ASK)
    assert not r["isError"] and text(r).startswith("An equal ask is open on WX-7") and posts(fake2) == []


@pytest.mark.parametrize("change, why", [
    ({"recommended": "maybe"}, "the recommended reply is not one of the replies"),
    ({"recommended": "none"}, "no recommendation needs its reason"),
    ({"kind": "go"}, "a `go` ask offers a reply that begins with `go`"),
    ({"options": [{"reply": "1a then 2b", "does": "both"}], "recommended": "1a then 2b"}, "several decisions"),
    ({"options": [{"reply": "widen", "does": "a"}, {"reply": "Widen.", "does": "b"}]}, "two replies are the same"),
    ({"why": "a b " * 70}, "words before Details (at most 150)"),
    ({"details": "set OPENROUTER_API_KEY=sk-or-v1-0123456789abcdef0123456789abcdef"}, "looks like a credential"),
])
def test_an_unclear_ask_is_refused_and_nothing_is_posted(pol, change, why):
    s, fake = server(pol)
    r = call(s, "ask", {**GOOD_ASK, **change})
    assert r["isError"] and why in text(r) and text(r).startswith("Refused, nothing posted") and posts(fake) == []


def test_no_recommendation_is_allowed_with_its_reason(pol):
    s, fake = server(pol)
    r = call(s, "ask", {**GOOD_ASK, "recommended": "none", "why_no_recommendation": "both cost the same"})
    assert not r["isError"]
    assert "\nRecommended: none (both cost the same)\n" in posts(fake)[0]["content"]


def test_a_run_posts_only_on_its_own_issue(pol):
    s, fake = server(pol, env={"MULTICA_TASK_ID": "t-other"})
    for name, args in (("ask", GOOD_ASK), ("note", {"issue": "WX-7", "summary": "Done."}),
                       ("step", {"issue": "WX-7", "do": "Rotate the key."})):
        r = call(s, name, args)
        assert r["isError"] and "This run is not on WX-7" in text(r)
    assert [m for m, *_ in fake.sent] == []


# --- step and note ---------------------------------------------------------------------------------------------------
def test_a_step_is_filed_for_the_owner_under_the_issue_without_a_secret(pol):
    """Filed with nobody assigned, its person in its metadata: the owner's board Inbox holds asks only (STK-3435)."""
    s, fake = server(pol)
    r = call(s, "step", {"issue": "WX-7", "do": "Upload the new APNs key to the dev box.",
                         "run": "op read op://team/apns/key.p8 | ssh dev 'cat > ~/keys/apns.p8'", "expect": "saved"})
    assert not r["isError"] and r["structuredContent"] == {"issue": "WX-7", "step": "WX-31", "person": ANN,
                                                           "reply": "done"}
    assert "It shows in their Inbox" in text(r)
    (body,) = posts(fake, "/api/issues")
    assert body["parent_issue_id"] == "id-WX-7" and "assignee_id" not in body and "assignee_type" not in body
    assert body["metadata"] == {"ledger_kind": "step", "step_person": ANN}
    assert body["title"] == "Upload the new APNs key to the dev box."
    # Multica drops the metadata of a create (v0.6.2, STK-2756), so the mark goes on after it, or the runner never sees it
    marked = [(p, b) for method, p, _, b in fake.sent if method == "PUT"]
    assert marked == [("/api/issues/WX-31/metadata/ledger_kind", {"value": "step", "type": "string"}),
                      ("/api/issues/WX-31/metadata/step_person", {"value": ANN, "type": "string"})]
    step = steps.parse(multica.section(body["description"], multica.STEP_HEADING))
    assert step == steps.Step("Upload the new APNs key to the dev box.",
                              "op read op://team/apns/key.p8 | ssh dev 'cat > ~/keys/apns.p8'", "saved", "done")
    r = call(s, "step", {"issue": "WX-7", "do": "Set the key", "run": "export KEY=ghp_0123456789abcdefABCDEF0123456789abcd"})
    assert r["isError"] and "looks like a credential" in text(r) and len(posts(fake, "/api/issues")) == 1
    assert len([m for m, *_ in fake.sent if m == "PUT"]) == 2
    r = call(s, "step", {"issue": "WX-7", "do": "Look", "person": "multica-agent:a-claude"})
    assert r["isError"] and "is not a person your rules name" in text(r)


def test_a_step_whose_command_the_runner_could_not_run_is_refused_and_nothing_filed(pol):
    """5 of 143 steps in 30 days were filed with a command of several lines, written in backticks and read back as its
    first line with a stray backtick, which the runner refuses (STK-3996, STK-4434, STK-4437, STK-4485, STK-4837)."""
    s, fake = server(pol)
    r = call(s, "step", {"issue": "WX-7", "do": "Grant the box login.",
                         "run": "U=wx-boxes\naws iam put-user-policy --user-name $U\n(Run it from your laptop.)"})
    assert r["isError"] and "`run` is one line, and this one has 3" in text(r) and "in `do`" in text(r)
    r = call(s, "step", {"issue": "WX-7", "do": "Upload the key.", "run": "upload-key --to 'dev"})
    assert r["isError"] and "the shell cannot read `run` (" in text(r) and "runner would refuse it" in text(r)
    assert posts(fake, "/api/issues") == []
    r = call(s, "step", {"issue": "WX-7", "do": "Upload the key.", "run": "`upload-key --to dev && echo saved`\n"})
    assert not r["isError"]
    (body,) = posts(fake, "/api/issues")
    assert steps.parse(multica.section(body["description"], multica.STEP_HEADING)).command == \
        "upload-key --to dev && echo saved"


def test_a_step_names_the_files_it_sends_back_and_its_person_reads_them_before_they_run_it(pol):
    """`returns`: the files the command makes that its filer needs back, written on the step and read back by the
    runner (core.steps `returned`), with the sentence its person reads before they run it (`sends_back`). STK-4645,
    STK-4710, STK-4796 and STK-4837 attached theirs from the command, on a card that never named them. Refused, nothing
    filed: without a command, a folder or a pattern, more than MAX_RETURNS, and a credential in it."""
    s, fake = server(pol)
    r = call(s, "step", {"issue": "WX-7", "do": "Read the search volume on the dev box.",
                         "run": "python3 scripts/volume.py > volume.json && echo read", "expect": "read",
                         "returns": "volume.json, ~/out/sets.csv"})
    assert not r["isError"] and r["structuredContent"]["returns"] == ["volume.json", "~/out/sets.csv"]
    assert text(r).endswith("After a run that worked, their runner attaches volume.json, ~/out/sets.csv to WX-7.")
    (body,) = posts(fake, "/api/issues")
    step = steps.parse(multica.section(body["description"], multica.STEP_HEADING))
    assert step.returns == "volume.json, ~/out/sets.csv" and step.command.endswith("echo read")
    assert steps.returned(step.returns) == ["volume.json", "~/out/sets.csv"]
    assert "After a run that worked, your runner attaches `volume.json` and `~/out/sets.csv` to WX-7. " \
           "Nothing else it makes or prints leaves your machine." in body["description"]
    for args, says in (({"do": "Send it."}, "this step has no `run`"),
                       ({"run": "make out", "returns": "out/"}, "`out/` is a folder or a pattern"),
                       ({"run": "make out", "returns": "out/*.json"}, "`out/*.json` is a folder or a pattern"),
                       ({"run": "make out", "returns": ", ".join(f"f{i}.json" for i in range(9))},
                        "names 9 files, and a step sends back at most 8"),
                       ({"run": "make out", "returns": "ghp_0123456789abcdefABCDEF0123456789abcd.txt"},
                        "looks like a credential")):
        r = call(s, "step", {"issue": "WX-7", "do": "Send it.", "returns": "out.json", **args})
        assert r["isError"] and says in text(r), (args, text(r))
    assert len(posts(fake, "/api/issues")) == 1


def test_a_step_whose_command_posts_its_output_to_the_board_or_hides_its_exit_is_refused(pol):
    """A step's output never leaves its person's machine, not even scrubbed (the owner's decision of 2026-12-06): the
    runner posts none of it, and STK-4984's and STK-5034's commands posted it themselves, through a file and a pipe,
    and STK-5009's through `$(...)`. STK-4984's trailing `; rm -f` also made the whole command exit 0. lifecycle.yml
    `step.refuse` (the default pack's rows) refuses each shape as the step is filed, saying why and what to do
    instead, and a file the command attaches itself, which its person's card never names (STK-4645, STK-4710, STK-4796,
    STK-4837): `returns` names it instead. Literal text and a new issue are filed."""
    s, fake = server(pol)
    stk_4984 = ("f=$(mktemp) && { echo '/note counted'; df -P -k /; } > \"$f\" && multica issue comment add WX-7 "
                "--content-file \"$f\" && echo posted; rm -f \"$f\"")
    stk_5034 = "{ echo '/note disks'; df -P -k /; } | multica issue comment add WX-7 --content-stdin && echo posted"
    wrote = "post what the command wrote to the board, and a step's output never leaves its person's machine"
    printed = "posts what the command printed to the board, and a step's output never leaves its person's machine"
    attached = "sends a file from its person's machine that their card never names"
    for run, says in ((stk_4984, wrote), (stk_5034, wrote),
                      ("multica issue comment add WX-7 --content-file /tmp/note.md", wrote),
                      ("echo hi > note.md && multica issue comment add WX-7 --content-file note.md && echo posted",
                       wrote),
                      ("multica project update P --description-file d.md", wrote),
                      ("multica issue comment add WX-7 --content \"$(df -h)\" && echo posted", printed),
                      ("multica project update P --description \"$(cat d.md)\" && echo posted", printed),
                      ("make check > out.txt; rm -f out.txt", "a `; rm` after the command makes the whole command exit"),
                      ("multica issue comment add WX-7 --content \"attached: the two recordings\" --attachment a.mp4 "
                       "&& echo posted", attached),
                      ("cd ~/r && multica issue comment add WX-7 --content attached $(for f in *.json; do echo "
                       "--attachment $f; done) && echo attached", attached)):
        r = call(s, "step", {"issue": "WX-7", "do": "Post the counts.", "run": run, "expect": "posted"})
        assert r["isError"] and text(r).startswith("Refused, nothing filed: in `run`, ") and says in text(r), run
        assert text(r).endswith("Then file the step again.")
    assert "print a line `expect` names, such as `disk-ok`" in text(call(s, "step", {"issue": "WX-7", "do": "Post.",
                                                                                      "run": stk_5034}))
    assert "Chain the commands with `&&`" in text(call(s, "step", {"issue": "WX-7", "do": "Post.",
                                                                    "run": "make check; rm -f out.txt"}))
    assert posts(fake, "/api/issues") == []
    assert "name it in `returns`" in text(call(s, "step", {"issue": "WX-7", "do": "Post.", "run":
                                                           "multica issue comment add WX-7 --attachment a.json"}))
    for run in ("multica issue create --title \"Standing\" --description \"Standing issue.\" && echo posted",
                "sed 's/a/b/; rm x' in.txt", "find . -name '*.tmp' -exec rm {} \\;",
                "for f in *.tmp; do rm \"$f\"; done && echo posted"):
        r = call(s, "step", {"issue": "WX-7", "do": "Post the counts.", "run": run, "expect": "posted"})
        assert not r["isError"], (run, text(r))
    assert len(posts(fake, "/api/issues")) == 4


def test_a_teams_own_step_refuse_rows_take_the_place_of_the_default_packs(pol, tmp_path):
    """Data, not code: a team's `step.refuse` names its own rows, and a pattern Python cannot read is refused when the
    rules load, naming the row."""
    d = tmp_path / "own"
    shutil.copytree(policy.DEFAULT_PACK, d)
    text_ = (d / "lifecycle.yml").read_text()
    head, _, tail = text_.partition("  refuse:")
    rest = tail.split("\n\n", 1)[1]
    (d / "lifecycle.yml").write_text(head + "  refuse:\n    - {pattern: 'curl[^|]*\\|\\s*sh', why: pipes a download "
                                     "into a shell.}\n\n" + rest)
    own = policy.load(d)
    assert [why for _, why in own.step_refuse] == ["pipes a download into a shell."]
    assert steps.refused("curl -s x | sh", own.step_refuse) == "pipes a download into a shell."
    assert steps.refused("rm -f x; rm y", own.step_refuse) is None
    (d / "lifecycle.yml").write_text(head + "  refuse:\n    - {pattern: 'curl(', why: x}\n\n" + rest)
    with pytest.raises(policy.PolicyError, match=re.escape("lifecycle.yml: step.refuse[0].pattern is no regular "
                                                           "expression Python reads")):
        policy.load(d)


def test_a_step_is_filed_with_the_command_the_runner_reads_back_or_refused(pol):
    """Read back from the board as given: a backslash in backticks stays (STK-4911's jq `\\(` was lost, and its check
    could never pass), and a command the runner would read otherwise is refused, nothing filed."""
    s, fake = server(pol)
    r = call(s, "step", {"issue": "WX-7", "do": "Check.", "run": "echo `date` \\(now\\)"})     # filed bare: loses them
    assert r["isError"] and "would read `run` back as 'echo `date` (now)', not as given" in text(r)
    assert posts(fake, "/api/issues") == []
    jq = "gh api repos/wexby/app --jq '\"can push: \\(.permissions.push)\"'"
    r = call(s, "step", {"issue": "WX-7", "do": "Check.", "run": jq, "expect": "can push: true"})
    assert not r["isError"]
    (body,) = posts(fake, "/api/issues")
    assert steps.parse(multica.section(body["description"], multica.STEP_HEADING)).command == jq


def test_the_note_is_posted_on_the_issue_as_the_agent(pol):
    s, fake = server(pol)
    r = call(s, "note", {"issue": "WX-7", "summary": "The login page is mirrored.", "changed": ["src/login.py"],
                         "checked": ["pytest: 12 passed"], "unchecked": ["the page on a phone"]})
    assert not r["isError"] and text(r) == "Your note is on WX-7."
    (body,) = posts(fake, "/api/issues/WX-7/comments")
    assert body["content"] == ("Note from claude: The login page is mirrored.\n\nChanged:\n- src/login.py\n\n"
                               "Checked:\n- pytest: 12 passed\n\nNot checked:\n- the page on a phone")


def test_stk_5309_a_note_with_waits_on_records_what_the_work_waits_on_in_its_mark_before_it_posts(pol):
    """An agent a time limit woke answers with what the work waits on: `note`'s `waits_on` records it in the waits_on
    mark as the doctor's `wait` does (core.heals `_wait`), so the `stalled` table reads it (core.timeouts), and the
    note says so. A wait that names nothing that ends it, or names the work itself, is refused: nothing is written and
    nothing posted (STK-5243: 19 of 20 `stalled` asks came after such an answer in prose)."""
    b, fake = connect(timeline(), extra={("PUT", "/api/issues/WX-7/metadata/waiting_on"): {}})
    s = mcp.Server(tools.TOOLS, lambda: tools.Context(policy=pol, board=b, env=RUN, repo="wexby/api", on=True),
                   tools.INSTRUCTIONS, "0.0.0")
    for words, says in (("the copy", "a wait names what ends it"), ("WX-7's merge", "the wait names WX-7: WX-7 itself")):
        r = call(s, "note", {"issue": "WX-7", "summary": "It waits.", "waits_on": words})
        assert r["isError"] and text(r).startswith(f"Refused, nothing posted: {says}")
    assert [p for m, p, _, _ in fake.sent if m in ("PUT", "POST")] == []
    r = call(s, "note", {"issue": "WX-7", "summary": "Nothing to move: it waits on WX-9.", "waits_on": "WX-9's merge"})
    did = "Recorded what WX-7 waits on, in its `waiting_on` mark: WX-9's merge"
    assert not r["isError"] and text(r) == f"Your note is on WX-7. {did}"
    assert [(p, body) for m, p, _, body in fake.sent if m == "PUT"] == [
        ("/api/issues/WX-7/metadata/waiting_on", {"value": "WX-9's merge", "type": "string"})]
    (body,) = posts(fake, "/api/issues/WX-7/comments")
    assert body["content"] == f"Note from claude: Nothing to move: it waits on WX-9.\n\n{did}"


def test_stk_5555_a_note_s_wait_on_a_time_in_utc_is_recorded_opening_with_the_time(pol):
    """STK-5452's Scout armed a wakeup for 07:24Z on 2026-12-12, and `waits_on` could name only its day, which ended at
    midnight: the time limit woke the Conductor at 04:00Z, hours before the wakeup ran. A time in UTC still to come is a
    wait now, recorded opening with the time as a day is (core.heals `_dated`); one gone by names nothing that ends
    it and is refused, nothing written."""
    b, fake = connect(timeline(), extra={("PUT", "/api/issues/WX-7/metadata/waiting_on"): {}})
    now = datetime(2026, 12, 12, 4, 1, tzinfo=timezone.utc)
    s = mcp.Server(tools.TOOLS, lambda: tools.Context(policy=pol, board=b, env=RUN, repo="wexby/api", on=True, now=now),
                   tools.INSTRUCTIONS, "0.0.0")
    r = call(s, "note", {"issue": "WX-7", "summary": "It waits.", "waits_on": "the wakeup at 2026-12-12T03:30Z"})
    assert r["isError"] and text(r).startswith("Refused, nothing posted: a wait names what ends it")
    assert [p for m, p, _, _ in fake.sent if m in ("PUT", "POST")] == []
    words = "the Scout's wakeup at 2026-12-12 07:24 UTC"
    r = call(s, "note", {"issue": "WX-7", "summary": "It waits for the wakeup.", "waits_on": words})
    assert not r["isError"] and text(r) == (
        f"Your note is on WX-7. Recorded what WX-7 waits on, in its `waiting_on` mark: 2026-12-12T07:24Z: {words} It "
        "opens with the time, 2026-12-12T07:24Z, so the work waits until then and goes on it.")
    assert [(p, body) for m, p, _, body in fake.sent if m == "PUT"] == [
        ("/api/issues/WX-7/metadata/waiting_on", {"value": f"2026-12-12T07:24Z: {words}", "type": "string"})]


def test_an_agent_ask_answered_by_someone_it_did_not_ask_stays_open_and_any_reply_of_one_who_may_closes_it(pol):
    """A decide ask closes on any reply of a person who may answer (the control plane's cp/intake.py:173, STK-3436),
    not only on one of its replies: Ann's prose answers it; dev's `widen` before it, without the right, does not."""
    body = (f"ASK (decide): Widen?\nWhy.\n\nOptions:\n- `widen`: a (recommended)\n\nIf no answer: no.\nReply: `widen`."
            f"\n\n{asks.TOOL_MARK}")
    tl = timeline() + [entry("g4", 20, "agent", "a-claude", content=body),
                       entry("g5", 30, "member", "u-dev", content="widen")]
    led = SQLiteLedger()
    watch.run_once(pol, led, connect(tl, writes=False)[0], start=T0 - timedelta(minutes=5),
                   now=T0 + timedelta(minutes=60))
    (row,) = asks.asked("WX-7", led)
    assert row.state == "open" and row.closed is None                    # dev holds no right
    tl.append(entry("g6", 35, "member", "u-ann", content="something else entirely"))
    led = SQLiteLedger()
    watch.run_once(pol, led, connect(tl, writes=False)[0], start=T0 - timedelta(minutes=5),
                   now=T0 + timedelta(minutes=60))
    (row,) = asks.asked("WX-7", led)
    assert (row.state, row.data["by"], row.data["took"], row.data["word"]) == (
        "answered", ANN, None, "something else entirely")               # Ann chose no reply, and answered it


def tracked(tl: list[dict], pol, extra: dict | None = None) -> list[tuple]:
    """The asks on WX-7 as the watch records them, and as the brief replays them: (asked_by, state, word) each."""
    led = SQLiteLedger()
    b = connect(tl, writes=False, extra=extra)[0]
    watch.run_once(pol, led, b, start=T0 - timedelta(minutes=5), now=T0 + timedelta(minutes=60))
    replayed = brief.replay(connect(tl, extra=extra)[0].history("WX-7"), pol)
    out = [[(r.data["asked_by"], r.state, r.data.get("word")) for r in asks.asked("WX-7", lg)] for lg in (led, replayed)]
    assert out[0] == out[1]
    return out[0]


def test_mandatelys_own_ask_from_the_board_account_is_not_tracked_as_an_agents(pol):
    # the watch's verdict ask, posted as the board account that people.yml lists under agents
    me = [{"user_id": "u-mand", "email": "mandately@wexby.example", "name": "Mandately"}]
    extra = {f"/api/workspaces/{WS}/members": MEMBERS + me}
    v = engine.Verdict("ask", rule="class.C.start", reason="class C starts on a release", needs="release")
    own = asks.for_verdict("WX-7", v, [ANN], "start WX-7").text()
    tl = timeline() + [entry("g4", 20, "member", "u-mand", content=f"[@Ann](mention://member/u-ann)\n\n{own}")]
    assert tracked(tl, pol, extra) == []
    # the same text with the tool's last line, from the same login, is an ask the tool posted
    tl[-1] = entry("g4", 20, "member", "u-mand", content=f"{own}\n\n{asks.TOOL_MARK}")
    assert tracked(tl, pol, extra) == [("mandately@wexby.example", "open", None)]


def test_an_ask_from_a_session_started_by_hand_is_tracked_and_closes_on_the_reply(pol):
    # Dev's own Claude Code session: the tool posts the ask under Dev's login, and Ann answers it
    s, fake = server(pol)
    call(s, "ask", GOOD_ASK)
    (body,) = posts(fake)
    tl = timeline() + [entry("g4", 20, "member", "u-dev", content=body["content"]),
                       entry("g5", 40, "member", "u-ann", content="widen")]
    assert tracked(tl, pol) == [("dev@wexby.example", "answered", "widen")]
    # a person's comment in the ask's shape, without the tool's line, is a person's comment, not an ask
    tl[-2] = entry("g4", 20, "member", "u-dev", content=body["content"].replace(asks.TOOL_MARK, "").strip())
    assert tracked(tl, pol) == []
    s2, _ = server(pol, timeline() + [entry("g4", 20, "member", "u-dev", content=body["content"]),
                                      entry("g5", 40, "member", "u-ann", content="widen")])
    assert f"{ANN} replied `widen` to the ask: Widen the scope to docs/?" in text(call(s2, "brief", {"issue": "WX-7"}))


# --- who an ask goes to (STK-3315) ----------------------------------------------------------------------------------
DEV = "dev@wexby.example"
TEST_ASK = {**GOOD_ASK, "kind": "test", "question": "Do the frame sheets read right?",
            "options": [{"reply": "ok", "does": "the sheets ship as they are"},
                        {"reply": "redo", "does": "the agent draws them again"}], "recommended": "ok"}


def rules(tmp_path: Path, more: str = "") -> policy.PolicySet:
    """Ann owns; Ann and Dev may release; `more`, further rows under `roles`."""
    d = tmp_path / ".mandately"
    shutil.copytree(PACK, d)
    (d / "people.yml").write_text(f"owner: [{ANN}]\nroles:\n  release: [{ANN}, {DEV}]\n  go: [{ANN}]\n  ship: [{ANN}]\n"
                                  f"{more}agents: [multica-agent:a-claude]\n")
    return policy.load(d)


def family(filer: str, extra_tl: list[dict] | None = None, releaser: str | None = None) -> tuple[multica.MulticaBoard,
                                                                                                    Fake]:
    """WX-6, filed by `filer` (a member's id, or the agent's `a-claude`) and released by `releaser` (a member's id, the
    filer when not given); under it WX-7, which the agent filed and works on. `extra_tl`, more on WX-7's timeline after
    it started."""
    kind = "agent" if filer.startswith("a-") else "member"
    releaser = releaser or filer
    six = {**issue("WX-6", 2, created=0, labels=[{"name": "impact-d"}], description=DESCRIPTION),
           "creator_type": kind, "creator_id": filer}
    seven = {**issue("WX-7", 10, created=3, labels=[{"name": "impact-d"}], description=DESCRIPTION),
             "creator_type": "agent", "creator_id": "a-claude", "parent_issue_id": "id-WX-6"}
    tl6 = [entry("f1", 0, kind, filer, "created"), entry("f2", 2, "member", releaser, content="release")]
    tl7 = [entry("g1", 3, "agent", "a-claude", "created"),
           entry("g3", 10, "agent", "a-claude", "status_changed", details={"from": "todo", "to": "in_progress"}),
           *(extra_tl or [])]
    fake = Fake({**multica_routes(), "/api/issues": lambda q: {"issues": [seven, six] if q.get("offset") in (None, "0", 0)
                                                                         else []},
                 "/api/issues/WX-6": six, "/api/issues/id-WX-6": six, "/api/issues/WX-7": seven,
                 "/api/issues/WX-6/timeline": tl6, "/api/issues/WX-7/timeline": tl7,
                 "/api/issues/WX-7/task-runs": [{"id": "t-1", "agent_id": "a-claude", "kind": "assignment",
                                                 "started_at": "2026-11-16T09:10:00Z", "status": "running"}],
                 ("POST", "/api/issues/WX-7/comments"): {"id": "c-1"},
                 ("POST", "/api/issues/WX-31/comments"): {"id": "c-31"},
                 ("POST", "/api/issues"): {"id": "id-WX-31", "identifier": "WX-31"}})
    return multica.MulticaBoard(workspace="wexby", server="https://board.example", token="mul_x", writes=True,
                                transport=fake), fake


def asked_on_family(pol, filer: str, ask: dict, releaser: str | None = None) -> tuple[dict, str]:
    """The `ask` tool's answer on WX-7 under WX-6, which `filer` filed and `releaser` released, and the comment it
    posted."""
    b, fake = family(filer, releaser=releaser)
    ctx = tools.Context(policy=pol, board=b, env=RUN, repo="wexby/api", branch_issue=None, on=True)
    r = call(mcp.Server(tools.TOOLS, lambda: ctx, tools.INSTRUCTIONS, "0.0.0"), "ask", ask)
    assert not r["isError"], text(r)
    (body,) = posts(fake)
    (child,) = filed(fake)
    return {**r["structuredContent"], "assignee": child["assignee_id"]}, body["content"]


def test_a_test_ask_goes_to_the_person_who_filed_and_released_the_work_when_they_hold_accept(tmp_path):
    # STK-3220's shape: Dev filed WX-6 and released it, the agent filed WX-7 under it, and Dev holds `accept`, the
    # right a `test` ask needs (core.asks `ANSWERS`)
    pol = rules(tmp_path, f"  accept: [{DEV}]\n")
    out, posted = asked_on_family(pol, "u-dev", TEST_ASK)
    assert out["who"] == [DEV] and out["assignee"] == "u-dev" and posted.startswith("ASK (test): Do the frame")
    # the watch records it as Dev's, and Dev's `ok` closes it
    tl = [entry("g4", 20, "agent", "a-claude", content=posted), entry("g5", 30, "member", "u-dev", content="ok")]
    led = SQLiteLedger()
    watch.run_once(pol, led, family("u-dev", tl)[0], start=T0 - timedelta(minutes=5), now=T0 + timedelta(minutes=60))
    (row,) = asks.asked("WX-7", led)
    assert (row.data["who"], row.state, row.data["word"], row.data["by"]) == ([DEV], "answered", "ok", DEV)
    # the owner holds every right: Ann's `ok` closes it too, as the fallback
    tl[-1] = entry("g5", 30, "member", "u-ann", content="ok")
    led = SQLiteLedger()
    watch.run_once(pol, led, family("u-dev", tl)[0], start=T0 - timedelta(minutes=5), now=T0 + timedelta(minutes=60))
    (row,) = asks.asked("WX-7", led)
    assert (row.data["who"], row.state, row.data["by"]) == ([DEV], "answered", ANN)
    # the release alone makes it Dev's: the agent filed WX-6 and Dev released it
    out, _ = asked_on_family(pol, "a-claude", TEST_ASK, releaser="u-dev")
    assert out["who"] == [DEV]


def test_with_no_accept_row_the_same_ask_goes_to_the_owner(tmp_path):
    out, posted = asked_on_family(rules(tmp_path), "u-dev", TEST_ASK)
    assert out["who"] == [ANN] and out["assignee"] == "u-ann" and posted.startswith("ASK (test):")


def test_a_decide_ask_on_work_the_owner_filed_goes_to_the_owner_alone(tmp_path):
    # Dev holds `decide` too, but the work is Ann's
    out, posted = asked_on_family(rules(tmp_path, f"  decide: [{DEV}]\n"), "u-ann", GOOD_ASK)
    assert out["who"] == [ANN] and out["assignee"] == "u-ann" and posted.startswith("ASK (decide):")


# --- propose ---------------------------------------------------------------------------------------------------------
SKILL = "skills/review/SKILL.md"
OLD = "# Review\n\nRead the diff.\n"
NEW = "# Review\n\nRead the diff, then the tests it touches.\n"
PROPOSAL = {"issue": "WX-7", "path": SKILL, "text": NEW, "why": "Two reviews this week missed a broken test."}
MAIN = "a" * 40
SECRET = "ghp_0123456789abcdefABCDEF0123456789abcd"


def forge(writes: bool = True, files: dict | None = None) -> tuple[github.GitHubForge, Fake]:
    """wexby/api on GitHub: main's head, the files `files` names, and the next pull request, #12."""
    blobs = {f"/repos/wexby/api/contents/{p}": {"type": "file", "encoding": "base64", "sha": f"blob-{p}",
                                                "content": base64.encodebytes(t.encode()).decode()}
             for p, t in (files or {}).items()}
    fake = Fake({"/repos/wexby/api": {"default_branch": "main"},
                 "/repos/wexby/api/git/ref/heads/main": {"object": {"sha": MAIN, "type": "commit"}},
                 ("POST", "/repos/wexby/api/pulls"): {"number": 12, "html_url": "https://github.com/wexby/api/pull/12"},
                 **blobs})
    f = github.GitHubForge(repos=["wexby/api"], token="ghp_x", transport=fake, issue_prefix="WX", writes=writes)
    f.http.sleep = lambda s: None
    return f, fake


def proposer(pol, f=None, env=RUN, no_forge=None, description=DESCRIPTION) -> tuple[mcp.Server, Fake]:
    b, board = connect(timeline(), description=description)
    ctx = tools.Context(policy=pol, board=b, env=env, repo="wexby/api", on=True, forge=f, no_forge=no_forge)
    return mcp.Server(tools.TOOLS, lambda: ctx, tools.INSTRUCTIONS, "0.0.0"), board


def test_propose_takes_the_teams_heals_yml_only_from_the_agent_of_a_role_that_may_heal(pol):
    """The doctor proposes the heal row a request asks for (STK-4543), the one the `hand_fixes` row of lifecycle.yml
    `repeats` files (STK-5035): the team's heals.yml, through the one door, which refuses that file from an agent of
    no role that may heal."""
    path, rows = ".mandately/heals.yml", "heals:\n  wait: {when: [finding_open, finding is cracks], then: clear wait}\n"
    f, gh = forge(files={path: "heals: {}\n"})
    s, _ = proposer(pol, f)
    r = call(s, "propose", {**PROPOSAL, "path": path, "text": rows})
    assert r["isError"] and text(r).startswith("Refused, nothing proposed: only the agent of a role that may `heal` "
                                               "proposes .mandately/heals.yml")
    assert gh.sent == []
    doctor = roles.Role("roles/doctor.md", "Doctor", "Sorts findings.", ("heal",), "", agent="claude")
    b, _ = connect(timeline())
    ctx = tools.Context(policy=pol, board=b, env=RUN, repo="wexby/api", on=True, forge=f,
                        roles=[*(r for r in roles.pack() if r.name != "Doctor"), doctor])
    r = call(mcp.Server(tools.TOOLS, lambda: ctx, tools.INSTRUCTIONS, "0.0.0"), "propose",
             {**PROPOSAL, "path": path, "text": rows})
    assert not r["isError"] and text(r).startswith("Opened wexby/api#12 for WX-7: https://github.com/wexby/api/pull/12."
                                                   f" It sets {path} to your text.")
    assert [p for m, p, _, _ in gh.sent if m == "PUT"] == [f"/repos/wexby/api/contents/{path}"]


def test_propose_opens_a_pull_request_whose_one_file_is_exactly_the_text_and_names_its_issue(pol):
    f, gh = forge(files={SKILL: OLD})
    s, board = proposer(pol, f)
    r = call(s, "propose", {**PROPOSAL, "path": "./skills/review//SKILL.md"})
    assert not r["isError"], text(r)
    assert text(r).startswith("Opened wexby/api#12 for WX-7: https://github.com/wexby/api/pull/12. It sets "
                              f"{SKILL} to your text.")
    ref, put, pr = [(m, p, b) for m, p, _, b in gh.sent]
    assert (ref[:2], put[:2], pr[:2]) == (("POST", "/repos/wexby/api/git/refs"),
                                          ("PUT", f"/repos/wexby/api/contents/{SKILL}"),
                                          ("POST", "/repos/wexby/api/pulls"))
    branch = ref[2]["ref"].removeprefix("refs/heads/")
    assert branch.startswith("mandately/wx-7-") and ref[2]["sha"] == MAIN       # a new branch from main's head
    assert base64.b64decode(put[2]["content"]).decode() == NEW                  # the one file, exactly the text
    assert (put[2]["branch"], put[2]["sha"]) == (branch, f"blob-{SKILL}")      # on the branch, over main's file
    assert (pr[2]["head"], pr[2]["base"], pr[2]["title"]) == (branch, "main", f"WX-7: propose {SKILL}")
    assert pr[2]["body"].startswith(PROPOSAL["why"] + "\n\nProposed for WX-7 by claude")
    assert f.issue_source(pr[2]["title"], branch, pr[2]["body"]) == ("WX-7", "title")     # the merge check's link
    assert f.issue_source("Review", branch, None) == ("WX-7", "branch")
    assert r["structuredContent"] == {"issue": "WX-7", "path": SKILL, "pull_request": "wexby/api#12",
                                      "url": "https://github.com/wexby/api/pull/12", "branch": branch,
                                      "in_consent": False, "owner_go": True}    # the default pack holds skills/*
    assert posts(board) == [] and [m for m, *_ in board.sent] == []             # nothing on the board, nothing on main


def test_a_new_doc_is_a_new_file_and_an_equal_text_opens_nothing(pol):
    f, gh = forge(files={SKILL: NEW})
    s, _ = proposer(pol, f)
    r = call(s, "propose", {**PROPOSAL, "path": "docs/review.md"})
    assert not r["isError"] and "sha" not in gh.sent[1][3]                      # no file to replace
    assert base64.b64decode(gh.sent[1][3]["content"]).decode() == NEW
    r = call(s, "propose", PROPOSAL)
    assert r["isError"] and text(r) == f"Refused, nothing proposed: {SKILL} on main holds this text already."
    assert len(gh.sent) == 3                                                    # only the first proposal's writes


@pytest.mark.parametrize("change, why", [
    ({"path": ".mandately/people.yml"}, ".mandately/people.yml is outside skills/ and docs/."),
    ({"path": "src/app.py"}, "src/app.py is outside skills/ and docs/."),
    ({"path": "skills/"}, "skills/ names a folder."),
    ({"path": "docs"}, "docs names a folder."),
    ({"path": "docs/../.mandately/classes.yml"}, "docs/../.mandately/classes.yml leaves your repository's folders"),
    ({"path": "/etc/passwd"}, "/etc/passwd leaves your repository's folders"),
    ({"path": "docs\\..\\src\\app.py"}, "leaves your repository's folders"),
    ({"text": f"Use the token {SECRET}."}, "looks like a credential"),
    ({"why": f"The old key {SECRET} expired."}, "looks like a credential"),
])
def test_a_proposal_outside_skills_and_docs_or_with_a_secret_is_refused_and_makes_no_request(pol, change, why):
    f, gh = forge(files={SKILL: OLD})
    s, board = proposer(pol, f)
    r = call(s, "propose", {**PROPOSAL, **change})
    assert r["isError"] and text(r).startswith("Refused, nothing proposed: ") and why in text(r)
    assert gh.calls == [] and board.calls == []                                 # refused before any request


@pytest.mark.parametrize("how, why", [
    ("writes off", "github: writes are off. To turn them on for the rules-on week, set `writes: true` under `git`"),
    ("no git connection", "your connections name no git connection, so there is nowhere to open a pull request."),
    ("another run", "This run is not on WX-7."),
])
def test_a_proposal_the_run_may_not_open_is_refused_and_makes_no_request(pol, how, why):
    f, gh = forge(writes=how != "writes off", files={SKILL: OLD})
    s, board = proposer(pol, None if how == "no git connection" else f,
                        env={"MULTICA_TASK_ID": "t-other"} if how == "another run" else RUN,
                        no_forge="your connections name no git connection, so there is nowhere to open a pull request")
    r = call(s, "propose", PROPOSAL)
    assert r["isError"] and why in text(r)
    assert gh.calls == [] and [m for m, *_ in board.sent] == []


def test_an_equal_open_proposal_is_refused_and_a_failed_write_takes_its_branch_back(pol):
    f, gh = forge(files={SKILL: OLD})
    answers = {"/repos/wexby/api/git/refs": (422, b'{"message": "Reference already exists"}')}

    def transport(method, url, headers, body):
        hit = answers.get(url.split("api.github.com", 1)[1]) if method != "GET" else None
        if hit:
            gh.sent.append((method, url, {}, json.loads(body)))
            return hit[0], {}, hit[1]
        return gh(method, url, headers, body)
    f.http.transport = transport
    s, _ = proposer(pol, f)
    r = call(s, "propose", PROPOSAL)
    assert r["isError"] and "is there already: an equal proposal is open." in text(r) and len(gh.sent) == 1

    answers.clear()
    answers[f"/repos/wexby/api/contents/{SKILL}"] = (409, b'{"message": "conflict"}')
    r = call(s, "propose", PROPOSAL)
    assert r["isError"] and "HTTP 409" in text(r)
    branch = gh.sent[1][3]["ref"].removeprefix("refs/heads/")
    assert [m for m, *_ in gh.sent[1:]] == ["POST", "PUT", "DELETE"]           # the branch, the refused file, undone
    assert gh.sent[-1][1] == f"/repos/wexby/api/git/refs/heads/{branch}"


def test_a_proposed_skill_waits_for_the_owners_go_at_the_merge_check(pol, tmp_path):
    rules = tmp_path / "skills-not-held"                                         # the rules without skills/*
    shutil.copytree(tmp_path / ".mandately", rules)
    p = rules / "sensitive.yml"
    p.write_text("".join(line for line in p.read_text().splitlines(keepends=True) if '"skills/*"' not in line))
    held, unheld = pol, policy.load(rules)
    assert held.sensitive([SKILL]) == [SKILL] and unheld.sensitive([SKILL]) == []   # the default pack holds it
    f, _ = forge(files={SKILL: OLD})
    s, _ = proposer(held, f)
    r = call(s, "propose", PROPOSAL)
    assert r["structuredContent"]["owner_go"] and text(r).endswith("so it waits for that at the merge.")

    ann, agent = Actor(ANN, "Ann"), Actor("multica-agent:a-claude", "claude", "agent")
    issue_events = [Event("board", "issue.created", T0, "WX-7", ann,
                          {"status": "in_progress", "title": "Review", "labels": ["impact-d"],
                           "consent_block": "scope: wexby/api:skills/*\nscope: wexby/api:docs/*\nkeys: none"},
                          id="b:created")]

    def check(rules, path, said=()):
        led = brief.replay(issue_events, rules)
        engine.apply(Event("git", "pr.opened", T0 + timedelta(minutes=5), "wexby/api#12", agent,
                           {"repo": "wexby/api", "number": 12, "title": f"WX-7: propose {path}", "paths": [path],
                            "issue": "WX-7", "issue_from": "title", "author_type": "agent"}, id="g:opened"), rules, led)
        for i, word in enumerate(said):
            engine.apply(Event("board", "issue.comment", T0 + timedelta(minutes=10 + i), "WX-7", ann, {"text": word},
                               id=f"b:{i}"), rules, led)
        return gate.merge_check("wexby/api#12", [path], rules, led, issue="WX-7", author=agent)

    assert check(held, SKILL).conclusion == "pending"                           # a skill waits for the owner's go
    assert check(held, SKILL).summary.startswith(f"Waits for the owner's `go` from {ANN}.")
    assert check(held, SKILL, ["go"]).conclusion == "success"
    assert check(held, "docs/review.md").conclusion == "success"                # a class D doc merges as its class says
    assert check(unheld, SKILL).conclusion == "success"                         # without the rule, the class decides


def test_a_proposal_outside_its_issues_consent_opens_and_says_the_merge_check_fails_until_a_scope_line(pol):
    f, gh = forge(files={SKILL: OLD})
    s, _ = proposer(pol, f)                                                     # WX-7's consent: wexby/api:src/*
    r = call(s, "propose", PROPOSAL)
    assert not r["isError"] and len(gh.sent) == 3                               # opened all the same
    assert r["structuredContent"]["in_consent"] is False
    assert ("The merge check decides the merge. The file is outside WX-7's consent, so the merge check fails until a "
            "person adds its scope line to WX-7's consent.") in text(r)

    ann, agent = Actor(ANN, "Ann"), Actor("multica-agent:a-claude", "claude", "agent")
    led = brief.replay([Event("board", "issue.created", T0, "WX-7", ann,
                              {"status": "in_progress", "title": "Review", "labels": ["impact-d"],
                               "consent_block": "scope: wexby/api:src/*\nkeys: none"}, id="b:created")], pol)
    engine.apply(Event("git", "pr.opened", T0 + timedelta(minutes=5), "wexby/api#12", agent,
                       {"repo": "wexby/api", "number": 12, "title": f"WX-7: propose {SKILL}", "paths": [SKILL],
                        "issue": "WX-7", "issue_from": "title", "author_type": "agent"}, id="g:opened"), pol, led)
    check = gate.merge_check("wexby/api#12", [SKILL], pol, led, issue="WX-7", author=agent)
    assert (check.conclusion, check.title) == ("failure", "Outside WX-7's consent")    # what the result said

    f, _ = forge(files={SKILL: OLD})
    s, _ = proposer(pol, f, description="Review.\n\n## Consent\nscope: wexby/api:skills/*\nkeys: none\n")
    r = call(s, "propose", PROPOSAL)
    assert r["structuredContent"]["in_consent"] is True and "consent" not in text(r)


@pytest.mark.parametrize("scope", ["held", "all"])
def test_a_proposal_outside_the_scope_that_needs_no_owners_go_says_what_the_merge_check_does(pol, scope):
    """STK-3353: under classes.yml `consent_scope: held` (the default) the merge check fails no path outside the scope
    that needs no owner's go, so `propose` does not say it does; under `all` it says it fails, as before."""
    pol = pol if scope == "held" else every_path(pol)
    doc = "docs/review.md"
    f, _ = forge(files={doc: OLD})
    s, _ = proposer(pol, f)                                                     # WX-7's consent: wexby/api:src/*
    r = call(s, "propose", {**PROPOSAL, "path": doc})
    assert not r["isError"] and r["structuredContent"]["in_consent"] is False
    fails = "so the merge check fails until a person adds its scope line to WX-7's consent."
    if scope == "held":
        assert ("The file is outside WX-7's consent. Your rules bind scope only on the paths that need the owner's go, "
                "so the merge check does not fail on it.") in text(r)
        assert fails not in text(r)
    else:
        assert fails in text(r)

    ann, agent = Actor(ANN, "Ann"), Actor("multica-agent:a-claude", "claude", "agent")
    led = brief.replay([Event("board", "issue.created", T0, "WX-7", ann,
                              {"status": "in_progress", "title": "Review", "labels": ["impact-d"],
                               "consent_block": "scope: wexby/api:src/*\nkeys: none"}, id="b:created")], pol)
    engine.apply(Event("git", "pr.opened", T0 + timedelta(minutes=5), "wexby/api#12", agent,
                       {"repo": "wexby/api", "number": 12, "title": f"WX-7: propose {doc}", "paths": [doc],
                        "issue": "WX-7", "issue_from": "title", "author_type": "agent"}, id="g:opened"), pol, led)
    check = gate.merge_check("wexby/api#12", [doc], pol, led, issue="WX-7", author=agent)
    assert check.conclusion == ("success" if scope == "held" else "failure")    # class D merges alone


# --- `mand mcp` ------------------------------------------------------------------------------------------------------
def git(cwd: Path, *a: str) -> str:
    return subprocess.run(["git", "-C", str(cwd), *a], capture_output=True, text=True, check=True).stdout.strip()


def team_repo(tmp_path: Path) -> Path:
    """A clone as Multica's daemon leaves it beneath a run's workdir: the default pack, the pol fixture's people, a
    board connection with writes on, on the branch of WX-7."""
    repo = tmp_path / "workdir" / "api"
    (repo / ".mandately").mkdir(parents=True)
    git(repo.parent, "init", "--quiet", "-b", "wx-7-mirror", str(repo))
    for f in PACK.glob("*.yml"):
        shutil.copy(f, repo / ".mandately" / f.name)
    shutil.copy(tmp_path / ".mandately" / "people.yml", repo / ".mandately" / "people.yml")
    (repo / ".mandately" / "connections.yml").write_text("board:\n  kind: multica\n  workspace: wexby\n  writes: true\n")
    return repo


def test_mand_mcp_finds_the_repository_beneath_multicas_workdir_and_answers(pol, tmp_path, monkeypatch):
    repo = team_repo(tmp_path)
    work = repo.parent
    (work / ".claude").mkdir()                              # Multica's own files beside the clone
    assert mcp_cli.find_repo(work) == repo and mcp_cli.find_repo(repo) == repo
    b, _ = connect(timeline())
    monkeypatch.setattr(local, "build_adapter", lambda section, cfg, extra=None: b)
    monkeypatch.chdir(work)
    for k in ("MULTICA_TASK_ID", "CLAUDECODE"):            # an agent's run that runs this test: its own settings stay
        monkeypatch.delenv(k, raising=False)
    msgs = [{"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "brief", "arguments": {}}}]
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(msgs[0]) + "\n"))
    out = io.StringIO()
    monkeypatch.setattr("sys.stdout", out)
    assert cli.main(["mcp", "--unmerged", "--state", str(tmp_path / "state")]) == 0
    (answer,) = [json.loads(line) for line in out.getvalue().splitlines()]
    result = answer["result"]
    assert not result["isError"], text(result)
    assert not result["isError"] and result["structuredContent"]["issue"] == "WX-7"     # the branch names it


def test_mand_mcps_inbox_reads_the_watchs_ledger_only_where_it_already_is(pol, tmp_path, monkeypatch):
    repo, state = team_repo(tmp_path), tmp_path / "state"
    b, _ = connect(timeline())
    monkeypatch.setattr(local, "build_adapter", lambda section, cfg, extra=None: b)
    args = argparse.Namespace(repo=str(repo), unmerged=True, state=str(state))
    inbox = next(t for t in tools.TOOLS if t.name == "inbox")
    how = "It works where the watch keeps its ledger, or with `mand mcp --state` set to that folder. Nothing was read."
    # no watch here: refused, and no ledger made
    assert inbox.run(mcp_cli.context(args), {}).data["refused"] == \
        f"The inbox reads the ledger `mand watch` keeps, and there is none in {state}. {how}"
    assert not (state / "ledger.db").exists()
    # a ledger at another schema: refused, and left as it is
    old = sqlite3.connect(state / "ledger.db")
    old.execute("CREATE TABLE rows (id TEXT)")
    old.commit()
    assert inbox.run(mcp_cli.context(args), {}).data["refused"] == (
        f"The inbox reads the ledger `mand watch` keeps, and the one in {state} is at schema 1, and this Mandately "
        f"reads schema {SCHEMA_VERSION}. {how}")
    assert [r[0] for r in old.execute("SELECT name FROM sqlite_master WHERE type = 'table'")] == ["rows"]
    old.close()
    (state / "ledger.db").unlink()
    # the watch's ledger: listed
    led = SQLiteLedger(local.new_ledger_file(state / "ledger.db"))
    led.put(Row("ask:WX-7:1", "ask", "open", T0, T0, refs=["board:WX-7"],
                data={"who": [ANN], "what": "Widen the scope to docs/?", "replies": ["widen", "narrow"]}))
    got = inbox.run(mcp_cli.context(args), {})
    assert not got.error and [(a["issue"], a["replies"]) for a in got.data["asks"]] == [("WX-7", ["widen", "narrow"])]
