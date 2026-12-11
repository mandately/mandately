"""STK-3557: one consent, read the same everywhere, and the words that answer an ask.

Gap 3. The control plane read a lineage's consent through one function (tools/preapproval.py:538-555 `consent_of`,
`lineage_consent`: "A child inherits its lineage's consent"), for its gate (gate/gatekeeper.py:1141 `consent_chain`,
:1178) and its intake (cp/intake.py:903, :925, :973), and recorded a person's bounds reply as consent every reader saw
(tools/preapproval.py:842 `bounds_lines`, cp/intake.py:1875-1915 `bounds`). Mandately's merge check reads core.engine
`consent_of`: the issue's blocks, each parent's under classes.yml `consent_with_parent`, and every widening up the
lineage. The runner, the brief, the agents' tools and the issue page read the same function: a job on a path only a
`widen`, a bounds reply or the parent's block names is in bounds, as the merge check passes it. The shapes are
STK-3326's own lineage on the live ledger (a request whose description binds `src/mandately/core/*` and the like, an
owner's block in a comment adding `admin/schemas/*` and `AGENTS.md`, and sub-issues filed with a copy of the
description alone) on the test boards' made-up issues."""
from __future__ import annotations

import shutil
from datetime import timedelta

import pytest

from conftest import proposing
from mandately.core import brief, engine, issues, policy, tools
from mandately.core.ledger import SQLiteLedger
from mandately.runner import jobs
from test_bounds_reply import KEYS, Lineage
from test_merge_check import A, ANN as MERGE_ANN, asked, connect, releasers  # noqa: F401  (a fixture)
from test_runner import (ENV, PACK, T0 as RUN_T0, Agent, Board as RunBoard, filed, job, no_keys_folder,  # noqa: F401
                         runner, said)

# --- gap 3: the runner and the session read the consent the merge check reads ----------------------------------------
# STK-3326's shape: the request's description, copied into each sub-issue it files, and the owner's later block (on
# the live ledger, `admin/schemas/*` and `AGENTS.md`; here `docs/*`, since AGENTS.md is a free path for the tools)
DESCRIPTION = "scope: wexby/api:src/core/\\*\nscope: wexby/api:tests/\\*\nkeys: none"
OWNERS_BLOCK = "## Consent\nscope: wexby/api:src/admin/schemas/\\*\nscope: wexby/api:docs/\\*\nkeys: STRIPE_TEST_KEY"
OUTSIDE = ("The job would change wexby/api:infra/main.tf, which WX-12's consent does not cover. Queue it within the "
           "consent, or widen the consent in a comment by someone who may release.")


def _rules(tmp_path, with_parent: bool = True, scope: str = "all") -> policy.PolicySet:
    """The default pack, with classes.yml `consent_scope` set to `scope`: `all` (every path a `scope:` line binds at
    the merge, as test_merge_check.py's fixtures set it) unless a test names `held`, the default pack's and the live
    rules' value."""
    d = tmp_path / "rules"
    shutil.copytree(PACK, d)
    (d / "people.yml").write_text("owner: [ann@wexby.example]\nroles:\n  release: [ann@wexby.example]\n"
                                  "  go: [ann@wexby.example]\n  ship: [ann@wexby.example]\nagents: [claude]\n")
    c = d / "classes.yml"
    c.write_text(c.read_text().replace("consent_scope: held", f"consent_scope: {scope}"))
    if not with_parent:
        c.write_text(c.read_text().replace("consent_with_parent: true", "consent_with_parent: false"))
    return policy.load(d)


def lineage() -> RunBoard:
    """WX-7, the request (class D, it starts alone), with its description's block and the owner's block in a comment;
    WX-12 under it, filed with a copy of the description alone."""
    return RunBoard(filed("WX-7", consent=DESCRIPTION), said(OWNERS_BLOCK, 3, "WX-7"),
                    filed("WX-12", consent=DESCRIPTION, parent="WX-7"))


@pytest.mark.parametrize("j", [
    {"scope": ["wexby/api:src/admin/schemas/issue.json", "wexby/api:docs/guide.md"]},       # only the owner's block
    {"scope": ["wexby/api:src/core/engine.py"], "keys": ["STRIPE_TEST_KEY"]},           # names them, on WX-7
])
def test_a_job_on_what_only_the_parents_block_names_runs_with_consent_with_parent_on(tmp_path, j):
    agent = Agent()
    (o,) = runner(lineage(), _rules(tmp_path), agent, None, job(**j)).drain()
    assert (o.result, o.refusal) == ("ok", None) and len(agent.calls) == 1


@pytest.mark.parametrize("j,reason,text", [
    ({"scope": ["wexby/api:src/admin/schemas/issue.json", "wexby/api:docs/guide.md"]}, "scope",
     "The job would change wexby/api:src/admin/schemas/issue.json, wexby/api:docs/guide.md, which WX-12's consent does "
     "not cover."),
    ({"scope": ["wexby/api:src/core/engine.py"], "keys": ["STRIPE_TEST_KEY"]}, "keys",
     "The job would hold STRIPE_TEST_KEY, which WX-12's consent does not name."),
])
def test_with_consent_with_parent_off_the_parents_block_binds_nothing_below_it(tmp_path, j, reason, text):
    agent = Agent()
    (o,) = runner(lineage(), _rules(tmp_path, with_parent=False), agent, None, job(**j)).drain()
    assert (o.result, o.refusal.reason, agent.calls) == ("refused", reason, [])
    assert o.refusal.text.startswith(text)


@pytest.mark.parametrize("with_parent", [True, False])
def test_a_path_outside_every_block_is_refused_with_the_same_words_as_before(tmp_path, with_parent):
    agent = Agent()
    (o,) = runner(lineage(), _rules(tmp_path, with_parent), agent, None,
                  job(scope=["wexby/api:infra/main.tf"])).drain()
    assert (o.result, o.refusal.reason, o.refusal.rule, o.refusal.text) == ("refused", "scope", "consent.scope",
                                                                            OUTSIDE)
    assert agent.calls == []


# The runner binds a path exactly as the merge check binds it (core.engine `outside_consent`, the function core.gate
# calls): under classes.yml `consent_scope: held` (the default, also where a team's rules set none) only a path
# sensitive.yml `go_paths` holds, under `all` every path; never one in `free_paths` (AGENTS.md). The default pack holds
# `infra/*` and frees `AGENTS.md`; `scripts/x.sh` is neither.
BINDS = [
    ("held", "wexby/api:AGENTS.md", False),
    ("held", "wexby/api:scripts/x.sh", False),
    ("held", "wexby/api:infra/main.tf", True),
    ("all", "wexby/api:AGENTS.md", False),
    ("all", "wexby/api:scripts/x.sh", True),
    ("all", "wexby/api:infra/main.tf", True),
]


@pytest.mark.parametrize("scope,path,refused", BINDS)
def test_the_runner_binds_a_path_outside_the_consent_as_the_merge_check_does(tmp_path, scope, path, refused):
    pol, board, agent = _rules(tmp_path, scope=scope), lineage(), Agent()
    (o,) = runner(board, pol, agent, None, job(scope=[path])).drain()
    if refused:
        assert (o.result, o.refusal.reason, agent.calls) == ("refused", "scope", [])
        assert o.refusal.text == (f"The job would change {path}, which WX-12's consent does not cover. Queue it within "
                                  "the consent, or widen the consent in a comment by someone who may release.")
    else:
        assert (o.result, o.refusal, len(agent.calls)) == ("ok", None, 1)
    led = SQLiteLedger()                       # the merge check's own reading of the same issue
    for e in sorted(board.events, key=lambda e: e.at):
        engine.apply(e, pol, led)
    repo, p = path.split(":", 1)
    assert engine.outside_consent("WX-12", repo, [p], pol, led) == ([p] if refused else [])


def test_under_held_the_refusal_names_only_the_paths_the_merge_check_binds(tmp_path):
    agent = Agent()
    (o,) = runner(lineage(), _rules(tmp_path, scope="held"), agent, None,
                  job(scope=["wexby/api:scripts/x.sh", "wexby/api:infra/main.tf", "wexby/api:AGENTS.md"])).drain()
    assert (o.result, agent.calls) == ("refused", [])
    assert o.refusal.text.startswith("The job would change wexby/api:infra/main.tf, which WX-12's consent does not "
                                     "cover.")


def test_the_session_reads_the_parents_block_as_the_runner_and_the_merge_check_do(tmp_path):
    """The brief, `bounds` and `propose` tell an agent what the merge check passes (core.engine `consent_of`), and the
    issue page shows what binds now: on WX-12, the owner's block on WX-7 too."""
    pol, board = _rules(tmp_path), lineage()
    board.current_run = lambda key, env: None
    forge = proposing(lambda repo, path, text, **kw: {"ref": f"{repo}#30"})
    ctx = tools.Context(policy=pol, board=board, repo="wexby/api", on=True, forge=forge, ledger=None)
    row, replayed = ctx.read("WX-12")
    said_ = brief.brief_text("WX-12", None, row, pol, replayed)
    assert ("Its consent: scope: wexby/api:src/core/*, wexby/api:tests/*, wexby/api:src/admin/schemas/*, "
            "wexby/api:docs/*; keys: STRIPE_TEST_KEY.") in said_
    got = tools._brief(ctx, {"issue": "WX-12"}).data["consent"]
    assert got["scope"][-2:] == ["wexby/api:src/admin/schemas/*", "wexby/api:docs/*"]
    assert got["keys"] == ["STRIPE_TEST_KEY"]
    paths = ["src/admin/schemas/issue.json", "docs/guide.md", "scripts/x.sh"]     # infra/* is a go path
    verdicts = tools._bounds(ctx, {"issue": "WX-12", "paths": paths}).data["paths"]
    assert [v["verdict"] for v in verdicts] == ["inside", "inside", "outside"]
    proposed = tools._propose(ctx, {"issue": "WX-12", "path": "docs/guide.md", "text": "x\n", "why": "the page"})
    assert proposed.data["in_consent"] is True and "outside" not in proposed.text
    led = SQLiteLedger()                       # the watch's ledger, for the issue page
    for e in sorted(board.events, key=lambda e: e.at):
        engine.apply(e, pol, led)
    page = issues.page(pol, led, "WX-12")["issue"]["consent"]
    assert page["scope"][-2:] == ["wexby/api:src/admin/schemas/*", "wexby/api:docs/*"]
    assert page["keys"] == ["STRIPE_TEST_KEY"]


WIDENINGS = [
    ("widen", {"scope": ["wx/api:docs/x.md"]}, None),
    ("scope +wx/api:docs/x.md", {"scope": ["wx/api:docs/x.md"]}, None),
    ("keys +DL_DEPLOY_TOKEN", {"scope": ["wx/api:src/search.py"], "keys": ["DL_DEPLOY_TOKEN"]}, KEYS),
]


@pytest.mark.parametrize("reply,j,patch", WIDENINGS)
def test_a_job_on_what_only_a_widening_added_runs_as_the_merge_check_passes_it(releasers, reply, j, patch):
    """WX-21 (`scope: wx/api:src/*`, `keys: none`) under the request WX-20; its change needs a line the consent lacks,
    the merge check asks for it, and a person who may release answers `widen` or a bounds reply: the line is recorded
    on WX-20, where the merge check reads it. The runner reads the same, from the watch's ledger (core.brief
    `kept`)."""
    pol, board, led = releasers, Lineage(), SQLiteLedger()
    repo, forge = connect()
    if patch:
        repo.fake.routes["/repos/wx/api/pulls/21/files"] = lambda q: patch
    else:
        repo.push(A, ["src/search.py", "docs/x.md"])
    asked(pol, led, board, repo, forge, 10)
    board.reply(12, reply)
    board.reply(13, "release", who=MERGE_ANN)
    asked(pol, led, board, repo, forge, 14)
    assert repo.statuses()[-1] == (A, "pending", "Waits for a go from ann or bea.")    # the merge check passes it
    agent = Agent()
    q = jobs.LedgerJobs(led, clock=lambda: repo.now)
    q.put(jobs.Job.read({"id": "j1", "issue": "WX-21", "agent": "claude", **j}))
    q.put(jobs.Job.read({"id": "j2", "issue": "WX-21", "agent": "claude", "scope": ["wx/api:infra/main.tf"]}))
    times = iter(repo.now + timedelta(minutes=m) for m in range(0, 1000, 7))
    r = jobs.Runner(board, pol, led, q, ["agent"], name="box-1", env={**ENV, "DL_DEPLOY_TOKEN": "x" * 24}, run=agent,
                    clock=lambda: next(times), model_keys=("ANTHROPIC_API_KEY",))
    ok, out = r.drain()
    assert (ok.result, ok.refusal, len(agent.calls)) == ("ok", None, 1)
    assert (out.result, out.refusal.reason) == ("refused", "scope")
    assert out.refusal.text.startswith("The job would change wx/api:infra/main.tf, which WX-21's consent does not "
                                       "cover.")


# --- gap 2: a `## Consent` block on an ask issue under the control issue ----------------------------------------------
# A block a person who may release posts on an ask issue counts for the work the ask is for (core.engine
# `_take_consent`, `_asked_for`; STK-3477, STK-3492). Under the control issue the ask issue's parent is the control
# issue, which is nobody's work: the block counts for the work its ask row is about when that is other work (its first
# ref), and never for the control issue. The shapes are the live ask issues under STK-151: STK-3540, the departure's ship
# ask (refs [the control issue, the ask issue]); the merge check's ask for a change that names no issue (its `change`);
# the agents ask (core.reactions `agents.asked`).
from mandately.core import asks, control  # noqa: E402
from mandately.core.events import Actor, Event  # noqa: E402
from mandately.core.ledger import Row  # noqa: E402
from test_consent import T0 as C_T0, pol, ev  # noqa: E402,F401  (pol: a fixture)

ANNE, AGENT = Actor("ann", "Ann"), Actor("claude", "Claude", "agent")
BLOCK = "## Consent\nscope: api:.github/workflows/\\*"
CONTROL = "WX-9"


def under_control(pol, rows: list[tuple[str, dict]]) -> SQLiteLedger:
    """The control issue WX-9, the work WX-5 (`scope: api:src/*`), and an ask issue under WX-9 for each of `rows`
    (its key, the ask row's data), with its ask row on the ledger as the watch keeps it."""
    led = SQLiteLedger()
    led.set_mark(control.MARK, CONTROL)
    for e in [ev("issue.created", ANNE, 0, "c9", CONTROL, status="todo", title="Mandately control"),
              ev("issue.created", ANNE, 0, "c5", "WX-5", status="todo", consent_block="scope: api:src/\\*")]:
        engine.apply(e, pol, led)
    for n, (key, data) in enumerate(rows):
        engine.apply(ev("issue.created", ANNE, 1, f"k{n}", key, status="todo", title=f"{CONTROL} ask: {data['head']}",
                        metadata={"ledger_kind": "ask"}, parent=CONTROL), pol, led)
        led.put(Row(id=f"board:{CONTROL}/asks/a{n}", kind="ask", state="open", opened=C_T0, updated=C_T0,
                    refs=[f"board:{CONTROL}", f"board:{key}"],
                    data={"child": key, "who": ["ann"], "waiting_since": C_T0.isoformat(), **data}))
    return led


SHIP = {"head": "Merged work waits for a `ship`: 4 requests.", "needs": "ship", "rule": "classes.C.ship@81ac47b2",
        "asks_for": "ship", "offers": ["ship all", "hold"], "event": "mandately:departure/2026-11-14T17:30",
        "departure": True}
NO_ISSUE = {"head": "Merging wx/api#7 waits for the owner's `go`.", "needs": "owner", "rule": "check.ask",
            "asks_for": "go", "offers": ["go", "hold"], "change": "wx/api#7", "event": "check:wx/api#7:1"}
AGENTS = {"head": "Push the agent files merged on main to the board.", "needs": "done", "rule": "agents.asked",
          "asks_for": "done", "offers": ["done", "keep"], "event": "agents.differ@2026-11-14T10:00"}


@pytest.mark.parametrize("data", [SHIP, NO_ISSUE, AGENTS], ids=["ship", "no-issue change", "agents"])
def test_a_block_on_an_ask_issue_under_the_control_issue_binds_nothing_but_its_own_issue(pol, data):
    """New design (the control plane filed no ask under its control issue): an ask there about no work binds nothing.
    The block stays on the ask issue's own row; the control issue holds no consent, so no other ask issue under it
    inherits the block (classes.yml `consent_with_parent`)."""
    led = under_control(pol, [("WX-40", data), ("WX-41", SHIP)])
    engine.apply(ev("issue.comment", ANNE, 2, "a1", "WX-40", text=f"Yes.\n\n{BLOCK}"), pol, led)
    assert led.get(f"board:{CONTROL}").consent == {}
    assert [c["event"] for c in led.get("board:WX-40").consent["comments"]] == ["a1"]
    assert engine.consent_of("WX-41", pol, led).scope is None          # it inherits nothing through WX-9
    assert engine.consent_of(CONTROL, pol, led).scope is None


def test_a_block_on_an_agents_ask_under_the_control_issue_counts_for_the_work_the_ask_is_about(pol):
    """An agent's ask about WX-5 posted on an ask issue filed under the control issue: its row's first ref is WX-5, so
    the block counts for WX-5, as it does on an ask issue with no parent, and never for the control issue."""
    led = under_control(pol, [])
    ask = asks.Ask(ref="WX-43", needs="go", who=["ann"], what="May it change CI?", why="It is a held path.",
                   options=[("go", "it changes CI")], recommended="go", if_no_answer="It waits.", tool=True,
                   about="WX-5")
    for e in [ev("issue.created", ANNE, 1, "c43", "WX-43", status="todo", title="WX-5 ask: may it change CI?",
                 metadata={"ledger_kind": "ask"}, parent=CONTROL),
              ev("issue.comment", AGENT, 2, "q1", "WX-43", text=ask.text()),
              ev("issue.comment", ANNE, 3, "a1", "WX-43", text=BLOCK)]:
        asks.track(e, engine.apply(e, pol, led), pol, led)
    (row,) = [r for r in led.rows(kind="ask") if "board:WX-43" in r.refs]
    assert row.refs[0] == "board:WX-5"
    assert led.get(f"board:{CONTROL}").consent == {}
    assert [c["event"] for c in led.get("board:WX-5").consent["comments"]] == ["a1"]
    assert engine.consent_of("WX-5", pol, led).covers("api", ".github/workflows/ci.yml")


def test_a_block_on_an_ask_issue_under_work_still_counts_for_that_work(pol):
    """Unchanged: under any other issue, the block counts for its parent (STK-3492)."""
    led = under_control(pol, [])
    for e in [ev("issue.created", ANNE, 1, "c44", "WX-44", status="todo", title="WX-5 ask: may it change CI?",
                 metadata={"ledger_kind": "ask"}, parent="WX-5"),
              ev("issue.comment", ANNE, 2, "a1", "WX-44", text=BLOCK)]:
        engine.apply(e, pol, led)
    assert [c["event"] for c in led.get("board:WX-5").consent["comments"]] == ["a1"]
    assert led.get(f"board:{CONTROL}").consent == {}


# --- item 3: a `go` answers an ask only when the ask asks for a `go` or offers one -------------------------------------
# The control plane's rule (cp/intake.py:1550-1609 `verdict`): a release ask is answered by `release` or `expedite`, or
# by `hold`, `appetite` or `class`; a ship ask by `ship`; any other word, `go` included, is a reply that answers nothing
# (`off_reply`), and the asker is told. Before, a `go` closed every Mandately ask (core.asks `_word_answers`): on an
# appetite hold's release ask it closed the ask while the hold stood (only `release` or `appetite` lift it,
# lifecycle.yml `hold.lifted_by`), so the work stayed held with no ask open. The shape is STK-3326's appetite ask on
# the live ledger (`asks_for: release`, `offers: [appetite <n>, release, hold]`), posted on its ask issue (STK-3557
# gap 1: every ask reaches its person).
from mandately.core import watch  # noqa: E402
from test_appetite import Board as AppetiteBoard, _pack, run as appetite_run, spent  # noqa: E402


class AskBoard(AppetiteBoard):
    """test_appetite's board, which also files each ask on its own issue, as a board that lists sub-issues does."""
    capabilities = AppetiteBoard.capabilities | frozenset({"inbox", "issues"})

    def __init__(self) -> None:
        super().__init__()
        self.filed: list[dict] = []

    def file_issue(self, title, description, project=None, assignee=None, metadata=None, parent=None, status=None):
        key = f"WX-{60 + len(self.filed)}"
        self.filed.append({"key": key, "title": title, "parent": parent, "metadata": dict(metadata or {})})
        return key

    def close_issue(self, ref, status=None):
        return True

    def unassign(self, ref, person, own=True):
        return False

    def unsubscribe(self, ref, person):
        return False

    def on_ask_issue(self, text: str, at: float) -> None:
        f = self.filed[0]
        self.add("issue.comment", f["key"], at, text=text, parent=f["parent"], metadata=f["metadata"], title=f["title"])


def test_a_go_on_the_appetite_asks_issue_answers_nothing_and_a_release_then_closes_it_and_lifts_the_hold(tmp_path):
    pol, b, led = _pack(tmp_path, {"plan": 1, "build": 2}), AskBoard(), SQLiteLedger()
    spent(b, pol, led)
    (ask,) = led.rows(kind="ask")
    assert (ask.state, ask.data["child"], ask.data["asks_for"], ask.data["offers"]) == (
        "open", "WX-60", "release", ["appetite <n>", "release", "hold"])
    b.on_ask_issue("go", 5)
    appetite_run(pol, led, b, 6)
    (ask,) = led.rows(kind="ask")
    assert ask.state == "open" and engine.held(["board:WX-7"], led, pol) == "mandately"
    (heard,) = ask.data["heard"]
    assert (heard["on"], heard["text"], heard["why"]) == ("WX-60", "go", "off_reply")
    assert [t.rule for t in led.transitions(ask.id)][-1] == asks.REPLY_RULE
    appetite_run(pol, led, b, 7)
    assert len(led.get(ask.id).data["heard"]) == 1                 # kept once
    b.on_ask_issue("release", 8)
    appetite_run(pol, led, b, 9)
    ask = led.get(ask.id)
    assert (ask.state, ask.data["word"]) == ("answered", "release")
    assert engine.held(["board:WX-7"], led, pol) is None


# Each kind of Mandately ask, as its row keeps it, and whether a person's `go` on its issue answers it. Before this
# change every one of them closed on a `go`.
KINDS = [
    ("appetite", {"needs": "release", "rule": "playbooks.appetite@1", "asks_for": "release",
                  "offers": ["appetite <n>", "release", "hold"]}, False),
    ("start", {"needs": "release", "rule": "classes.C.start@1", "asks_for": "release", "offers": ["release", "hold"]},
     False),
    ("delegation", {"needs": "release", "rule": "selection.release_ask@1", "asks_for": "release",
                    "offers": ["release", "hold"]}, False),
    ("ship", {"needs": "ship", "rule": "classes.C.ship@1", "asks_for": "ship", "offers": ["ship", "hold"]}, False),
    ("step", {"needs": "done", "rule": "steps.asked", "asks_for": "done", "offers": ["done", "failed"]}, False),
    ("agents", {"needs": "done", "rule": "agents.asked", "asks_for": "done", "offers": ["done", "keep"]}, False),
    ("merge check's go", {"needs": "owner", "rule": "check.ask", "asks_for": "go", "offers": ["go", "hold"]}, True),
    ("a class's go", {"needs": "go", "rule": "classes.C.merge@1", "asks_for": "go", "offers": ["go", "hold"]}, True),
    ("owner's go", {"needs": "owner", "rule": "spend.ask@1", "asks_for": "go", "offers": ["go", "hold"]}, True),
    ("host", {"needs": "owner", "rule": "hosts.asked", "asks_for": "go", "offers": ["go", "hold"]}, True),
    ("release, kept before asks_for", {"needs": "release", "rule": "classes.C.start@1"}, False),
    ("owner, kept before asks_for", {"needs": "owner", "rule": "check.ask"}, True),
]


@pytest.mark.parametrize("data,answers", [k[1:] for k in KINDS], ids=[k[0] for k in KINDS])
def test_a_go_answers_only_an_ask_that_asks_for_a_go_or_offers_one(pol, data, answers):
    led = SQLiteLedger()
    for e in [ev("issue.created", ANNE, 0, "c5", "WX-5", status="todo"),
              ev("issue.created", ANNE, 1, "c50", "WX-50", status="todo", title="WX-5 ask: it waits",
                 metadata={"ledger_kind": "ask"}, parent="WX-5")]:
        engine.apply(e, pol, led)
    led.put(Row(id="board:WX-5/asks/a1", kind="ask", state="open", opened=C_T0, updated=C_T0,
                refs=["board:WX-5", "board:WX-50"],
                data={"child": "WX-50", "who": ["ann"], "waiting_since": C_T0.isoformat(), "event": "a1", **data}))
    said_ = ev("issue.comment", ANNE, 2, "g1", "WX-50", text="go")
    asks.track(said_, engine.apply(said_, pol, led), pol, led)
    closed = watch._close("WX-50", pol, led) + watch._close("WX-5", pol, led)
    row = led.get("board:WX-5/asks/a1")
    if answers:
        assert (closed, row.state, row.data["word"]) == (1, "answered", "go")
    else:
        assert (closed, row.state, row.closed) == (0, "open", None)
        assert [(h["text"], h["why"]) for h in row.data["heard"]] == [("go", "off_reply")]   # answers nothing


# The ask the watch is about to post reads a word said before the post as the posted ask's row will (core.watch `_ask`,
# core.asks `also`): a `go` in the pass's window stops the review-rounds ask, which offers `go` (core.review
# `rounds_ask`), and never the class start ask, which takes `release` or `hold`.
from test_review_check import Asking, rounds, rules as review_rules, run as review_run  # noqa: E402
from test_ask_issues import Filing, rules as ask_rules, started  # noqa: E402
from test_intake import ANN as INTAKE_ANN, ev as intake_ev  # noqa: E402
from test_merge_check import C  # noqa: E402


def test_a_go_before_the_post_stops_the_review_rounds_ask_which_offers_go(tmp_path):
    pol, board, led = policy.load(review_rules(tmp_path)), Asking(), SQLiteLedger()
    repo, forge = connect()
    rounds(pol, led, board, repo, forge, [A, "b" * 40])
    review_run(pol, led, board, repo, forge, 25)
    rounds(pol, led, board, repo, forge, [C], start=26)          # the third round of changes, at 28
    board.say(29, "go")                                         # the owner takes it over before the pass asks
    review_run(pol, led, board, repo, forge, 30)
    assert [t for r, t in board.posted if t.startswith("ASK (release): The review of WX-21")] == []
    assert not [r for r in led.rows(kind="ask") if r.data["rule"].startswith("classes.review_rounds@")]


def test_a_go_before_the_post_never_stops_the_class_start_ask(tmp_path):
    pol, led = ask_rules(tmp_path), SQLiteLedger()
    board = Filing([*started(), intake_ev("issue.comment", 2.5, "WX-1", "g1", Actor(INTAKE_ANN, "Ann"), text="go")])
    watch.run_once(pol, led, board, start=C_T0 - timedelta(minutes=5), now=C_T0 + timedelta(minutes=3))
    (row,) = led.rows(kind="ask")
    assert (row.state, row.data["needs"]) == ("open", "release")


# A `hold` on an ask for a `ship` answers it only when the ask offers `hold` (the control plane's cp/intake.py:1592: a
# ship ask takes `ship` alone). The departure's ship ask (core.shipper, live STK-3540: under the control issue, `offers:
# [ship all]`) keeps a `hold` said on its ask issue as a reply that answers nothing; the per-repository ship ask, which
# offers `hold`, closes on it as held; a row kept before `offers` closes on it as before. Every other kind of ask is
# left as it was (the report's table).
SHIPS = [
    ("the departure's ship ask", {"asks_for": "ship", "offers": ["ship all"]}, False),
    ("the per-repository ship ask", {"asks_for": "ship", "offers": ["ship all", "hold"]}, True),
    ("a ship ask kept before offers", {}, True),
]


@pytest.mark.parametrize("data,answers", [s[1:] for s in SHIPS], ids=[s[0] for s in SHIPS])
def test_a_hold_answers_a_ship_ask_only_when_it_offers_hold(pol, data, answers):
    kept_ = {k: v for k, v in SHIP.items() if k not in ("asks_for", "offers")}
    led = under_control(pol, [("WX-40", {**kept_, **data})])
    row = led.get(f"board:{CONTROL}/asks/a0")
    said_ = ev("issue.comment", ANNE, 2, "h1", "WX-40", text="hold")
    asks.track(said_, engine.apply(said_, pol, led), pol, led)
    closed = watch._close("WX-40", pol, led)
    row = led.get(row.id)
    if answers:
        assert (closed, row.state, row.data["word"]) == (1, "held", "hold")
    else:
        assert (closed, row.state, row.closed) == (0, "open", None)
        assert [(h["text"], h["why"], h["on"]) for h in row.data["heard"]] == [("hold", "off_reply", "WX-40")]
    assert led.get(f"board:{CONTROL}").consent == {}


def test_the_train_issues_ship_ask_takes_ship_alone(pol):
    """mandately#316: each train is its own issue, its ship ask asked on it (`on_issue`) and offering `ship all` alone
    (core.shipper): read as its row will keep it, neither a `go` nor a `hold` answers it."""
    ask = asks.Ask(ref="WX-70", needs="ship", who=["ann"], on_issue=True, what="the main train: 2 changes wait.",
                   why="(classes.C.ship@1)", options=[("ship all", "Mandately deploys this train as its list says")],
                   recommended="ship all", if_no_answer="nothing is deployed.")
    row = Row(id="board:WX-70/asks/d1", kind="ask", state="open", opened=C_T0, updated=C_T0, refs=["board:WX-70"],
              data=asks.kept(ask, "classes.C.ship@1"))
    assert (row.data["asks_for"], row.data["offers"]) == ("ship", ["ship all"])
    assert (asks.takes_go(row.data), asks.takes_hold(row.data), asks.also(row, pol)) == (False, False, ())
