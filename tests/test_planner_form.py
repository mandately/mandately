"""The Planner's form (STK-3073; decisions UI10 and UI11, board 25): before a request is released, the Planner drafts its
playbook, class, kind and consent through the `plan` tool, each with what it was proposed from; a person who may release
confirms the draft, as drafted or edited, and it binds with their release.

The tool and the watch run on test_plan_dispatch.py's Multica-shaped board (WX-7, class C, the Planner's run on it). The
page runs on the stack test_issue_page.py starts: WX-50 is a request the Planner drafted, WX-52 one it has not."""
from __future__ import annotations

import dataclasses
import re
import threading
from datetime import datetime, timedelta, timezone

import pytest

from mandately.cli import admin
from mandately.core import brief, engine, intake, issues, mcp, plans, policy, roles, tools, words
from mandately.core.events import Actor, Event
from mandately.core.ledger import Row, SQLiteLedger
from fake_http import T0
from test_plan_dispatch import Board, connect, pass_, pol, reg, rules, text  # noqa: F401 (fixtures)

DRAFT = {"playbook": "change", "playbook_from": "one piece of work in one lane",
         "class": "C", "class_from": "the login page changes, which people see",
         "kind": "feature", "kind_from": "it adds what people asked for",
         "scope": ["wexby/api:src/login/*", "wexby/api:tests/test_login.py"], "keys": [],
         "lines": [{"kind": "spend", "bound": "up to $5 of agent runs"}],
         "done": "A person signs in on the new page, with a test of its three states."}
BLOCK = "scope: wexby/api:src/login/*\nscope: wexby/api:tests/test_login.py\nkeys: none\nspend: up to $5 of agent runs"


def call(pol, reg, board: Board, args: dict, token: str = "mul_planner", task: str = "t-plan",
         keys: list[str] | None = None) -> dict:
    """The `plan` tool in the Planner's run on WX-7, through the MCP server, with keys.yml's names."""
    ctx = tools.Context(policy=pol, board=connect(board, token), env={"MULTICA_TASK_ID": task}, repo="wexby/api",
                        on=True, roles=reg, keys=keys)
    s = mcp.Server(tools.TOOLS, lambda: ctx, tools.INSTRUCTIONS, "0.0.0")
    out = s.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "plan", "arguments": args}})
    return out["result"]


def refused(r: dict) -> str:
    assert r["isError"], text(r)
    return text(r)


def posted(board: Board) -> list[str]:
    return [b["content"] for m, p, _, b in board.sent if m == "POST" and p.endswith("/comments")]


@pytest.fixture
def drafting(pol) -> Board:
    """WX-7 on the board, not released, with the Planner's run on it."""
    b = Board()
    b.run("WX-7", "t-plan", "a-planner")
    return b


# --- the draft -----------------------------------------------------------------------------------------------------
def test_the_planner_drafts_a_request_before_its_release_and_the_watch_keeps_the_draft(pol, reg, drafting):
    b, led = drafting, SQLiteLedger()
    r = call(pol, reg, b, {"issue": "WX-7", "draft": DRAFT})
    assert not r["isError"], text(r)
    assert text(r) == ("The draft is on WX-7: playbook change, class C (what users see), kind feature, asked of the "
                       "person. It binds once a person who may release confirms it, as drafted or edited, with their "
                       "release. Plan the items once it is released. Mandately set its playbook on the board from "
                       "it, which its filing lacked.")                 # it had none (STK-5446)
    assert b.issues["WX-7"]["metadata"] == {"impact": "C", "playbook": "change"}
    (comment,) = posted(b)
    assert comment == (
        "Draft for WX-7, for a person who may release to confirm:\n"
        "Playbook: change. From: one piece of work in one lane\n"
        "Class: C (what users see). From: the login page changes, which people see\n"
        "Kind: feature, asked. From: it adds what people asked for\n"
        "Done when: A person signs in on the new page, with a test of its three states\n\n"
        f"{plans.DRAFT_FOOT}\n\n## Consent\n{BLOCK}\n\n{plans.DRAFT_MARK}")
    assert b.issues["WX-7"]["status"] == "todo" and len(b.issues) == 1         # nothing filed, nothing started

    pass_(pol, reg, b, led, first=True)
    row = led.get("board:WX-7")
    d = row.data["draft"]
    assert {k: d[k] for k in ("playbook", "class", "kind", "asked", "consent", "by")} == {
        "playbook": "change", "class": "C", "kind": "feature", "asked": True, "consent": BLOCK,
        "by": "multica-agent:a-planner"}
    (t,) = [t for t in led.transitions("board:WX-7") if t.rule.startswith("plan.")]
    assert (t.rule, t.reason) == ("plan.drafted", "Planner, as Planner, drafted the playbook change, class C, kind "
                                                  "feature and the consent, for a person who may release to confirm.")
    assert not row.consent.get("comments")                       # an agent's block binds nothing
    assert not engine.released(row.id, None, pol, led)
    assert issues.page(pol, led, "WX-7")["issue"]["draft"]["class_name"] == "what users see"


def test_the_kind_defaults_from_a_playbook_that_makes_it_plain_and_is_asked_for_the_rest(pol, reg, drafting):
    b = drafting
    base = {k: v for k, v in DRAFT.items() if k not in ("kind", "kind_from")}
    for book, kind in (("incident", "defect"), ("epic", "feature"), ("feature", "feature")):   # `feature` is now epic
        r = call(pol, reg, b, {"issue": "WX-7", "draft": {**base, "playbook": book}})
        assert not r["isError"], text(r)
        assert f"\nKind: {kind}. From: the playbook\n" in posted(b)[-1]
        assert r["structuredContent"]["draft"]["asked"] is False
    assert refused(call(pol, reg, b, {"issue": "WX-7", "draft": base})) == (
        "Refused, nothing posted: the playbook change leaves the kind open, so the draft proposes one: feature, "
        "defect, risk, debt. The person who confirms it is asked.")
    assert refused(call(pol, reg, b, {"issue": "WX-7", "draft": {**base, "kind": "debt"}})) == (
        "Refused, nothing posted: say why you propose that kind, in `kind_from`. The person is asked, and reads your "
        "reason.")
    assert refused(call(pol, reg, b, {"issue": "WX-7", "draft": {**base, "playbook": "incident", "kind": "feature",
                                                                 "kind_from": "x"}})) == (
        "Refused, nothing posted: The playbook incident makes the kind plain: it counts as a defect.")
    assert plans.plain_kind("incident") == "defect" and plans.plain_kind("change") is None


def test_a_draft_is_refused_unless_its_values_hold(pol, reg, drafting):
    b = drafting
    for change, says in (
            ({"playbook": "sprint"}, "`sprint` is no playbook in your rules. They name change, epic, incident, "
                                     "measurement, rollout."),
            ({"class": "Z"}, "`Z` is no class in classes.yml. It names A, B, C, D, E."),
            ({"scope": ["src/login"]}, "`src/login` is no path a consent names. Write it as <repository>:<path>, such "
                                       "as acme/api:src/orders/*."),
            ({"scope": ["wexby/api:../etc"]}, "`wexby/api:../etc` is no path a consent names."),
            ({"keys": ["AWS_KEY"]}, "keys.yml names no key AWS_KEY. Name only the keys it lists: STRIPE_KEY, "
                                    "SENTRY_TOKEN."),
            ({"lines": [{"kind": "colour", "bound": "pine"}]}, "`colour: pine` is no consent line."),
            ({"class_from": "the key sk-ant-api03-" + "a" * 90}, "the draft holds what looks like a credential")):
        got = refused(call(pol, reg, b, {"issue": "WX-7", "draft": {**DRAFT, **change}},
                           keys=["STRIPE_KEY", "SENTRY_TOKEN"]))
        assert got.startswith("Refused, nothing posted: ") and says in got, got
    strict = dataclasses.replace(pol, consent_kinds={"C": ("scope", "keys", "visual", "copy")})
    assert refused(call(strict, reg, b, {"issue": "WX-7", "draft": DRAFT})) == (
        "Refused, nothing posted: Class C needs visual and copy lines in its consent, and these values lack them.")
    assert refused(call(pol, reg, b, {"issue": "WX-7", "draft": DRAFT, "items": [
        {"title": "x", "brief": "y", "role": "Builder"}]})).startswith("Refused, nothing filed: give `items` to plan")
    ok = call(pol, reg, b, {"issue": "WX-7", "draft": {**DRAFT, "keys": ["STRIPE_KEY"]}}, keys=["STRIPE_KEY"])
    assert not ok["isError"] and "\nkeys: STRIPE_KEY\n" in posted(b)[-1]
    assert len(posted(b)) == 1                                   # only the one that held


def test_stk_4125_a_draft_whose_consent_names_a_workflow_file_says_that_a_person_lands_it(pol, reg, drafting):
    b = drafting
    ok = call(pol, reg, b, {"issue": "WX-7", "draft": {**DRAFT, "scope": ["wexby/api:.github/workflows/*"]}})
    assert not ok["isError"], text(ok)
    said = ("The consent names `wexby/api:.github/workflows/*`: the App cannot push `.github/workflows/*`, so a person "
            "lands this change.")
    assert said in posted(b)[-1] and said in text(ok)
    call(pol, reg, b, {"issue": "WX-7", "draft": {**DRAFT, "scope": ["wexby/api:app/.github/workflows/x.yml"]}})
    assert "the App cannot push" not in posted(b)[-1]      # only the repository's own workflow folder


def test_a_draft_is_refused_from_a_builder_and_once_the_request_is_released(pol, reg, drafting):
    b = drafting
    b.run("WX-7", "t-b", "a-builder")
    assert refused(call(pol, reg, b, {"issue": "WX-7", "draft": DRAFT}, token="mul_builder", task="t-b")).startswith(
        "Refused, nothing filed: only the agent of a role that may plan files a plan, from its own run on WX-7. This is "
        "Builder's run.")
    b.say("WX-7", "release")
    assert refused(call(pol, reg, b, {"issue": "WX-7", "draft": DRAFT})) == (
        "Refused, nothing posted: WX-7 is released already, so its consent is the one it was released with. Plan it "
        "with `items`.")
    assert posted(b) == []


# --- the confirmation ----------------------------------------------------------------------------------------------
def test_a_confirmation_binds_the_persons_values_and_releases(pol, reg, drafting):
    b, led = drafting, SQLiteLedger()
    call(pol, reg, b, {"issue": "WX-7", "draft": DRAFT})
    pass_(pol, reg, b, led, first=True)
    edited = BLOCK.replace("src/login/*", "src/login/form.py")
    b.say("WX-7", plans.confirm_text("change", "B", "defect", edited))      # Ann edits the class and the kind
    pass_(pol, reg, b, led)
    row = led.get("board:WX-7")
    assert engine.released(row.id, None, pol, led)
    (said,) = [t for t in led.transitions("board:WX-7") if t.rule == "command.release"]
    assert (said.verdict, said.actor) == ("proceed", "ann@wexby.example")
    assert [c["text"] for c in row.consent["comments"]] == [edited]          # the block binds, as Ann's
    assert (row.impact, row.data["playbook"], row.data["work_kind"]) == ("B", "change", "defect")
    assert (row.data["route"]["klass"], row.data["route"]["read"]) == ("B", "confirmed")
    c = row.data["confirmed"]
    assert (c["by"], c["edited"], c["board"]["class"]) == ("ann@wexby.example", ["class", "kind"], "C")
    (t,) = [t for t in led.transitions("board:WX-7") if t.rule == "plan.confirmed"]
    assert (t.actor, t.actor_type, t.reason) == (
        "ann@wexby.example", "person", "ann@wexby.example confirmed the Planner's draft: playbook change, class B "
        "(money), kind defect. Changed from the draft: class (was C) and kind (was feature).")
    page = issues.page(pol, led, "WX-7")["issue"]
    assert (page["class"]["key"], page["work_kind"], page["confirmed"]["class_name"]) == ("B", "defect", "money")

    # the board still marks C: the confirmed class holds, through a later event and a replay
    b.move("WX-7", "in_progress")
    pass_(pol, reg, b, led)
    assert led.get("board:WX-7").impact == "B" and led.get("board:WX-7").data["route"]["klass"] == "B"
    # a mark changed on the board since is the latest word
    b.issues["WX-7"]["metadata"]["impact"] = "D"
    b.move("WX-7", "in_review")
    pass_(pol, reg, b, led)
    assert led.get("board:WX-7").impact == "D"
    # a new draft after the confirmation is refused, and changes nothing
    assert refused(call(pol, reg, b, {"issue": "WX-7", "draft": DRAFT})).startswith("Refused, nothing posted: WX-7 is "
                                                                                     "released already")


def test_a_confirmation_from_someone_without_release_binds_nothing(pol, reg, drafting):
    b, led = drafting, SQLiteLedger()
    call(pol, reg, b, {"issue": "WX-7", "draft": DRAFT})
    pass_(pol, reg, b, led, first=True)
    b.say("WX-7", plans.confirm_text("epic", "B", "risk", BLOCK), by=("member", "u-dev"))
    pass_(pol, reg, b, led)
    row = led.get("board:WX-7")
    assert "confirmed" not in row.data and not row.consent.get("comments") and row.impact == "C"
    assert not engine.released(row.id, None, pol, led)
    (said,) = [t for t in led.transitions("board:WX-7") if t.rule == "command.release"]
    assert said.verdict == "refuse"
    assert not [t for t in led.transitions("board:WX-7") if t.rule == "plan.confirmed"]


def test_a_confirmation_given_on_the_page_reaches_the_planner_and_its_items_carry_it(pol, reg, drafting, monkeypatch):
    import test_plan_dispatch as tpd
    from test_tools_see_releases import MEMBERS              # the account the watch posts as is a member: its echo counts
    monkeypatch.setattr(tpd, "MEMBERS", MEMBERS)
    b, led = drafting, SQLiteLedger()
    call(pol, reg, b, {"issue": "WX-7", "draft": DRAFT})
    pass_(pol, reg, b, led, first=True)
    edited = BLOCK + "\nscope: wexby/api:docs/login.md"
    b.tick()                                                    # Ann confirms on the page, after the draft
    words.say(led, "ann@wexby.example", "Ann", "WX-7", plans.confirm_text("change", "C", "defect", edited),
              at=T0 + timedelta(minutes=b.clock))
    pass_(pol, reg, b, led)                                     # the watch records the page's word, and echoes it
    assert led.get("board:WX-7").data["confirmed"]["kind"] == "defect"
    _, echoed = posted(b)                                       # the draft, then the echo of Ann's confirmation
    assert echoed.startswith("Said on the page for WX-7: `release`, by ann@wexby.example at ")
    items = [{"title": "Mirror the login form", "brief": "Copy the form from the old page.", "role": "Builder"}]
    for ledger in (led, None):              # with the watch's ledger, its page words and the echo, once; the board alone
        ctx = tools.Context(policy=pol, board=connect(b, "mul_planner"), env={"MULTICA_TASK_ID": "t-plan"},
                            repo="wexby/api", on=True, roles=reg, ledger=ledger)
        row, replayed = ctx.read("WX-7")                        # the echo carries the block and the values (STK-4058)
        assert (row.data["confirmed"]["kind"], row.data["work_kind"]) == ("defect", "defect")
        assert [t.event[:3] for t in replayed.transitions("board:WX-7") if t.rule == "command.release"] == ["ui:"]
    r = mcp.Server(tools.TOOLS, lambda: ctx, tools.INSTRUCTIONS, "0.0.0").handle(
        {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "plan", "arguments": {
            "issue": "WX-7", "items": items}}})["result"]
    assert not r["isError"], text(r)
    (item,) = r["structuredContent"]["filed"]
    assert b.issues[item]["description"].endswith(          # the description's block, then the one Ann confirmed
        "\n\n## Consent\nscope: wexby/api:src/*\nkeys: none\n" + edited + "\n")
    assert [e.id.startswith("ui:") for e in brief.page_words("WX-7", led)] == [True]
    assert brief.page_words("WX-7", None) == [] and brief.page_words("WX-99", led) == []


def test_a_confirmation_reads_back_from_the_comment_as_typed():
    text = plans.confirm_text("epic", "C", "feature", "scope: a/b:c/*\nkeys: none")
    assert text.splitlines()[0] == "release"
    assert plans.confirmed_values(text) == {"playbook": "epic", "class": "C", "kind": "feature"}
    assert plans.confirmed_values("release\n\n## Draft confirmed\nPlaybook: change\n\n## Next\nkind: risk") == {
        "playbook": "change"}
    assert plans.confirmed_values("release") is None and plans.confirmed_values("## Draft confirmed\nnothing") is None
    d = plans.Draft("change", "C", "feature", "scope: a/b:c/*\nkeys: none", "x", "y", "z", True, None)
    body = plans.draft_text("WX-7", d, "what users see").replace("WX-7", "[WX-7](mention://issue/abc)", 1)
    assert plans.parse_draft(body) == ("WX-7", d)
    assert plans.parse_draft(body.replace(plans.DRAFT_MARK, "")) is None


def test_what_is_typical_is_the_middle_half_of_what_closed_requests_of_a_playbook_and_class_cost(pol):
    led, t0 = SQLiteLedger(), datetime(2026, 11, 2, 9, tzinfo=timezone.utc)

    def request(key, book, klass, costs, closed=True, build=None):
        led.put(Row(f"board:{key}", "request", "done" if closed else "todo", t0, t0, closed=t0 if closed else None,
                    impact=klass, data={"playbook": book, "title": key}))
        for n, c in enumerate(costs):
            on = build or key
            led.put(Row(f"run:{key}/{n}", "run", "finished", t0, t0, cost=c, data={"request": on}))
        if build:
            led.put(Row(f"board:{build}", "request", "done", t0, t0, closed=t0, impact=klass,
                        data={"parent": key, "title": build}))
    request("WX-1", "change", "C", [1.0])
    request("WX-2", "change", "C", [0.5, 1.5])                  # its runs add up: 2.0
    request("WX-3", "change", "C", [3.0], build="WX-30")       # a build's runs count for its request
    request("WX-4", "change", "C", [10.0])
    request("WX-5", "change", "C", [99.0], closed=False)       # open: not yet typical of anything
    request("WX-6", "epic", "C", [4.0])
    request("WX-7", "feature", "C", [6.0])                     # an old name reads as epic
    request("WX-8", "change", "D", [None])                     # no priced run
    got = issues.typical(pol, issues._Index(led))
    assert got == {"change/C": {"n": 4, "low": 1.75, "high": 4.75, "currency": pol.currency},
                   "epic/C": {"n": 2, "low": None, "high": None, "currency": pol.currency}}


# --- the page: /api/confirm and the form -----------------------------------------------------------------------------
from test_issue_page import AT, CONNECTIONS, _goto, _open, _page, kept, watch_pass  # noqa: E402
from stack_page import open_view  # noqa: E402
from test_signin import ENV, _menu, call as http, multica, sh, sign_in  # noqa: E402,F401
from test_signin import repo as _repo  # noqa: E402,F401

PEOPLE = """\
format: 1
owner: [ann@wexby.test]
roles:
  release: [bo]
  go: [bo]
  ship: []
agents: [builder@wexby.test, planner@wexby.test]
aliases:
  bo@wexby.test: bo
"""
KEYS = "keys:\n  STRIPE_KEY: {due: 2027-01-31}\n  SENTRY_TOKEN: {due: 2027-01-31}\n"
BO = Actor("bo@wexby.test", "Bo Lind")
PLANNER = Actor("planner@wexby.test", "Planner", "agent")
SHOP = plans.Draft("change", "C", "feature", "scope: acme/shop:src/orders/*\nscope: acme/shop:src/api/export.py\n"
                   "keys: none\nspend: up to $5 of agent runs", "one piece of work in one lane",
                   "the orders page changes", "it adds something shop owners asked for", True,
                   "A shop owner downloads last month's orders as a CSV file")


def seed(pol: policy.PolicySet, led: SQLiteLedger, t0: datetime) -> None:
    """WX-50, a request Bo filed and the Planner drafted; WX-52, a request with no draft yet."""
    n = [0]
    register = roles.pack()

    def rec(kind, m, ref, actor=BO, **data):
        n[0] += 1
        e = Event("board", kind, t0 + timedelta(minutes=m), ref, actor, data, id=f"f{n[0]}")
        t = engine.apply(e, pol, led)
        intake.record(e, t, pol, led, intake.Result())
        plans.heard(e, t, pol, led, register)

    rec("issue.created", 0, "WX-50", title="Export orders as CSV", impact="C", first_line="Shop owners ask for it.")
    rec("issue.comment", 11, "WX-50", PLANNER, text=plans.draft_text("WX-50", SHOP, pol.classes["C"].name))
    rec("issue.created", 12, "WX-52", title="Tidy the footer", impact="C", first_line="A small change.")


@pytest.fixture
def stack(_repo, tmp_path, multica):
    (_repo / ".mandately" / "people.yml").write_text(PEOPLE)
    (_repo / ".mandately" / "connections.yml").write_text(CONNECTIONS)
    (_repo / ".mandately" / "keys.yml").write_text(KEYS)
    sh(_repo, "git", "add", ".mandately")
    sh(_repo, "git", "commit", "--quiet", "-m", "The Planner's form's rules")
    sh(_repo, "git", "push", "--quiet", "origin", "HEAD:main")
    state = tmp_path / "state"
    state.mkdir()
    led = SQLiteLedger(state / "ledger.db")
    seed(policy.load(_repo / ".mandately"), led, datetime.now(timezone.utc) - timedelta(hours=2))
    led.db.close()
    srv = admin.serve_team(_repo, state / "ui-rules", "127.0.0.1:0", {**ENV, "MULTICA_SERVER_URL": multica.url},
                           announce=lambda _: None, ledger=lambda: SQLiteLedger(state / "ledger.db"))
    srv.ledger, srv.rules = state / "ledger.db", _repo / ".mandately"
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv
    srv.shutdown()
    srv.server_close()


def row(srv, key: str):
    led = SQLiteLedger(srv.ledger)
    try:
        return led.get(f"board:{key}"), [t.rule for t in led.transitions(f"board:{key}")]
    finally:
        led.db.close()


VALUES = {"issue": "WX-50", "playbook": "change", "class": "C", "kind": "feature",
          "scope": ["acme/shop:src/orders/*"], "keys": [], "lines": [["spend", "up to $5 of agent runs"]]}


def test_the_api_takes_a_confirmation_from_a_person_who_may_release_only(stack):
    h, _ = sign_in(stack, "tok-cara")
    status, _, data = http(stack, "GET", "/api/issue?key=WX-50", headers=h)
    assert status == 200 and data["issue"]["draft"]["scope"] == ["acme/shop:src/orders/*", "acme/shop:src/api/export.py"]
    assert (data["form"]["keys"], data["form"]["may_release"], data["form"]["holders"]) == (
        ["STRIPE_KEY", "SENTRY_TOKEN"], False, ["ann@wexby.test", "bo"])
    assert {b["name"]: b["kind"] for b in data["form"]["playbooks"]}["incident"] == "defect"
    assert http(stack, "POST", "/api/confirm", VALUES, headers=h)[::2] == (403, {
        "error": "Confirming the draft says release, which needs `release` in people.yml, and you hold none, so nothing "
                 "was recorded. ann@wexby.test and bo may say it."})
    h, _ = sign_in(stack, "tok-bo")
    for change, error in (({"playbook": "sprint"}, "`sprint` is no playbook in your rules."),
                          ({"keys": ["AWS_KEY"]}, "keys.yml names no key AWS_KEY."),
                          ({"kind": "chore"}, "`chore` is no kind of work. A piece of work is a feature, defect, risk "
                                              "or debt."),
                          ({"issue": "WX-52"}, "The Planner has not drafted WX-52 yet."),
                          ({"lines": "spend"}, "Send the issue, the playbook")):
        status, _, data = http(stack, "POST", "/api/confirm", {**VALUES, **change}, headers=h)
        assert status == 400 and data["error"].startswith(error), data
    assert kept(stack) == []
    status, _, data = http(stack, "POST", "/api/confirm", VALUES, headers=h)
    assert status == 200 and (data["issue"], data["word"]) == ("WX-50", "release")
    (s,) = kept(stack)
    assert (s.actor, s.text) == ("bo@wexby.test", plans.confirm_text(
        "change", "C", "feature", "scope: acme/shop:src/orders/*\nkeys: none\nspend: up to $5 of agent runs"))
    assert http(stack, "POST", "/api/confirm", VALUES, headers=h)[::2] == (400, {
        "error": "A confirmation of WX-50 waits for the next pass already. Mandately records it then."})
    watch_pass(stack)
    got, rules_ = row(stack, "WX-50")
    assert got.data["confirmed"]["by"] == "bo" and "plan.confirmed" in rules_ and "command.release" in rules_
    assert http(stack, "POST", "/api/confirm", VALUES, headers=h)[::2] == (400, {
        "error": "bo confirmed WX-50's draft already, and their values bind."})


def test_the_form_fires_every_control_and_a_confirmation_keeps_the_persons_edits(stack, browser):
    page = _page(stack, browser)
    try:
        open_view(page, stack.url, "issue:page:WX-50")
        ip = _open(page, "WX-50")
        f = ip.locator("[data-binds]")
        assert f.locator("[data-form-state]").inner_text() == "waits for a person who may release"
        # seeded 2 h ago: shortly after midnight the draft is yesterday's, and time() adds its date
        assert re.fullmatch(rf"Drafted by Planner at {AT} from the request, the "
                            r"repository and your rules\. Nobody picks these by hand: a person who may release "
                            r"confirms them or edits them, and then they bind\.",
                            f.locator("[data-drafted]").inner_text())
        field = lambda k: f.locator(f"[data-field='{k}']")                   # noqa: E731
        # each row names its rule and file (STK-3715); the five playbooks and the four kinds are drawn, the one set marked
        assert field("playbook").inner_text().startswith("Playbook\nchange proposed from one piece of work in one lane")
        assert field("playbook").locator("[data-rule='playbooks.yml playbooks']").count() == 1
        assert field("playbook").get_by_role("radio", name="change").get_attribute("aria-checked") == "true"
        assert field("class").inner_text().startswith("Class\nwhat users see (C) starts on release, merges on go, "
                                                      "proposed from the orders page changes")
        assert "Asked, because a change can be any kind. Is it a feature, a defect, a risk or debt? The Planner " \
               "proposes feature: it adds something shop owners asked for." in field("kind").inner_text()
        assert field("kind").get_by_role("radio", name="feature").get_attribute("aria-checked") == "true"
        assert field("keys").inner_text().startswith("Credentials\nNone. Your rules name 2; this work needs none of "
                                                     "them.")
        # the spend line as the consent says it, never read as a cap, its rule on its own line under it (STK-3829);
        # no budget in prices.yml counts this work
        assert field("spend").inner_text().startswith("Spend\nup to $5 of agent runs as the consent says it; typical "
                                                      "for this size: known once 3 requests of this playbook and class "
                                                      "have closed, 0 so far\nWX-50 ## Consent spend\nprices.yml sets "
                                                      "no cap, so no budget counts this work.")
        assert field("spend").locator("[data-rule='WX-50 ## Consent spend']").count() == 1
        assert field("done").inner_text() == ("Done when\nA shop owner downloads last month's orders as a CSV file\n"
                                              "core/plans.py plan.drafted")
        assert "Your confirmation is recorded on the ledger as you." in f.inner_text()

        # the kind, asked: a pick stays
        field("kind").get_by_role("radio", name="defect").click()
        assert field("kind").get_by_role("radio", name="defect").get_attribute("aria-checked") == "true"

        # Edit: the playbook, the class, the paths and the keys
        f.locator("[data-edit]").click()
        assert f.locator("[data-form-state]").inner_text() == "editing"
        assert f.locator("[data-edit]").inner_text() == "Done editing"
        field("playbook").get_by_role("radio", name="incident").click()        # an incident is a defect: plain
        assert "defect from the playbook" in field("kind").inner_text()
        assert all(r.is_disabled() for r in field("kind").get_by_role("radio").all())        # plain: shown, not asked
        assert "changed by you from change" in field("playbook").inner_text()
        field("playbook").get_by_role("radio", name="change").click()          # back: the kind picked stays
        assert field("kind").get_by_role("radio", name="defect").get_attribute("aria-checked") == "true"
        field("class").locator("select").select_option("B")
        assert field("class").locator("b").inner_text() == "money (B)"
        assert "merges on go, changed by you from C" in field("class").inner_text()
        field("scope").get_by_role("button", name="Remove acme/shop:src/api/export.py").click()
        path = field("scope").get_by_role("textbox", name="A path it may change")
        path.fill("acme/shop:tests/test_export.py")
        field("scope").get_by_role("button", name="Add a path").click()
        path = field("scope").get_by_role("textbox", name="A path it may change")
        path.fill("acme/shop:docs/orders.md")
        path.press("Enter")
        assert [c.get_attribute("data-path") for c in field("scope").locator("[data-path]").all()] == [
            "acme/shop:src/orders/*", "acme/shop:tests/test_export.py", "acme/shop:docs/orders.md"]
        field("keys").get_by_role("checkbox", name="STRIPE_KEY").check()
        f.locator("[data-edit]").click()                                       # Done editing: the values stay
        assert f.locator("[data-edit]").inner_text() == "Edit"
        assert field("keys").inner_text().startswith("Credentials\nSTRIPE_KEY Your rules name 2; this work needs 1 "
                                                     "of them.")
        assert field("class").locator("b").inner_text() == "money (B)"
        assert field("scope").locator("[data-path]").count() == 3 and field("scope").locator("button").count() == 0

        # Confirm and release: its question, Cancel says nothing, then it is kept as Ann's word
        f.locator("[data-confirm]").click()
        assert f.locator("[data-confirm-q] .q").inner_text() == (
            "Confirm the draft as WX-50's consent and say release? Both are recorded on the ledger as you, and work "
            "starts within it on Mandately's next pass.")
        f.locator("[data-confirm-q]").get_by_role("button", name="Cancel").click()
        assert kept(stack) == [] and f.locator("[data-confirm-q]").count() == 0
        f.locator("[data-confirm]").click()
        f.locator("[data-confirm-q]").get_by_role("button", name="Confirm and release").click()
        waits = page.locator("[data-binds] [data-confirm-waits]")
        waits.wait_for()
        assert re.fullmatch(rf"Ann Smith confirmed the draft and said release at {AT}: playbook change, class B, "
                            r"kind defect\. Mandately records it on its next pass\.", waits.inner_text())
        (s,) = kept(stack)
        assert (s.actor, s.text) == ("ann@wexby.test", plans.confirm_text(
            "change", "B", "defect", "scope: acme/shop:src/orders/*\nscope: acme/shop:tests/test_export.py\n"
            "scope: acme/shop:docs/orders.md\nkeys: STRIPE_KEY\nspend: up to $5 of agent runs"))
        assert "waits for the next pass, said by Ann Smith" in page.locator("[data-word-on=release]").inner_text()

        # the watch's next pass binds the person's values, and the form says whose they are
        watch_pass(stack)
        page.reload()
        ip = _open(page, "WX-50")
        f = ip.locator("[data-binds]")
        # Ann signed in, so the page names her (cli/issue.py `renamed`, STK-3829)
        assert re.fullmatch(rf"confirmed by Ann Smith at {AT}", f.locator("[data-form-state]").inner_text())
        assert field("class").inner_text().startswith("Class\nmoney (B) starts on release, merges on go, changed by "
                                                      "Ann Smith from the draft's C")
        assert field("kind").inner_text().startswith("Kind\ndefect changed by Ann Smith from the draft's feature")
        assert field("playbook").inner_text().startswith("Playbook\nchange confirmed by Ann Smith")
        assert "acme/shop:docs/orders.md" in field("scope").inner_text() and "STRIPE_KEY" in field("keys").inner_text()
        assert field("spend").inner_text().startswith("Spend\nup to $5 of agent runs")
        assert "null" not in f.inner_text() and "[object" not in f.inner_text() and "It starts on a release" not in f.inner_text()
        assert f.locator("button").count() == 0
        got, _ = row(stack, "WX-50")
        assert (got.impact, got.data["work_kind"]) == ("B", "defect")
        assert page.errors == []
    finally:
        page.close()


def test_a_confirmation_from_someone_without_release_is_switched_off_naming_who_may(stack, browser):
    """Cara holds no `release`: Confirm and release and Edit are drawn switched off, naming who may (shell.js `mayNot`,
    STK-3715); the API refuses her confirmation too (test_the_api_takes_a_confirmation_from_a_person_who_may_release_only)."""
    page = _page(stack, browser, "tok-cara", width=390)
    try:
        open_view(page, stack.url, "issue:page:WX-50")
        f = _open(page, "WX-50").locator("[data-binds]")
        off = f.locator("[data-form-acts] [data-may-not=release]")
        assert off.count() == 2 and all(b.is_disabled() for b in off.locator("button").all())
        assert [b.inner_text() for b in off.locator("button").all()] == ["Confirm and release", "Edit"]
        assert off.first.locator("[data-may-who]").inner_text().startswith("Only ")
        assert off.first.locator("[data-may-who]").inner_text().endswith("may confirm it, as people.yml roles.release says.")
        assert all(r.is_disabled() for r in f.locator("[data-books] [role=radio]").all())
        assert kept(stack) == [] and page.evaluate("document.documentElement.scrollWidth") <= 390
        # a request with no draft shows what binds it and offers draft, which is refused from Cara, naming who may
        _goto(page, "WX-52")
        f = _open(page, "WX-52").locator("[data-binds]")
        assert f.locator("[data-form-state]").inner_text() == "nothing drafted yet"
        assert f.locator("[data-form-note]").inner_text() == (
            "Say draft and Mandately gives it to the Planner once, to propose its playbook, class, kind and consent. "
            "Until then, a release starts it with the consent its description holds.")
        assert f.locator("[data-not-built]").count() == 0                  # built: STK-3118
        draft = f.locator("[data-draft-word] [data-may-not=release]")                 # draft too: switched off
        assert draft.locator("button").is_disabled() and draft.locator("button").inner_text() == "draft"
        assert draft.locator("[data-may-who]").inner_text().endswith("may say draft, as people.yml roles.release says.")
        assert kept(stack) == [] and "null" not in f.inner_text() and "[object" not in f.inner_text()
        assert page.errors == []
    finally:
        page.close()


def test_a_draft_said_on_the_page_waits_for_the_next_pass_then_for_the_planner(stack, browser):
    """STK-3118: the form's empty state says draft; the word is kept as Bo's, and the watch records it, so the form says
    it waits for the Planner (this stack's board gives nothing: core.dispatch `drafts` is test_planner_draft.py's)."""
    page = _page(stack, browser, "tok-bo", width=390)
    try:
        open_view(page, stack.url, "issue:page:WX-52")
        f = _open(page, "WX-52").locator("[data-binds]")
        assert "Your draft is recorded on the ledger as you." in f.inner_text()
        f.locator("[data-draft-word]").get_by_role("button", name="draft").click()
        q = f.get_by_role("dialog", name="Say draft")
        assert q.locator(".q").inner_text() == ("Say draft on WX-52? Mandately gives it to the Planner once, to draft "
                                                "it. Nothing starts until a release.")
        q.get_by_role("button", name="draft").click()
        page.locator("[data-binds] [data-form-state]:text-is('waits for the next pass')").wait_for()
        assert f.locator("[data-form-note]").inner_text().startswith("Bo Lind said draft at ")
        (s,) = kept(stack)
        assert (s.actor, s.ref, s.text) == ("bo@wexby.test", "WX-52", "draft")
        h, _ = sign_in(stack, "tok-bo")
        assert http(stack, "POST", "/api/word", {"issue": "WX-52", "text": "draft"}, headers=h)[::2] == (400, {
            "error": "A draft on WX-52 waits for the next pass already. Mandately records it then."})
        watch_pass(stack)
        got, rules_ = row(stack, "WX-52")
        assert "command.draft" in rules_ and not engine.released(got.id, None, policy.load(stack.rules),
                                                                  SQLiteLedger(stack.ledger))
        page.reload()
        f = _open(page, "WX-52").locator("[data-binds]")
        assert f.locator("[data-form-state]").inner_text() == "waits for the Planner"
        assert f.locator("[data-form-note]").inner_text().endswith(
            "Mandately gives it to the Planner once the Planner has a free slot. Until then, a release starts it with "
            "the consent its description holds.")
        assert f.locator("button").count() == 0 and page.evaluate("document.documentElement.scrollWidth") <= 390
        assert page.errors == []
    finally:
        page.close()


def test_the_inboxs_edit_opens_the_form_ready_to_edit(stack, browser):
    """Inbox's Edit opens the issue page at `?edit=form` (issue.js `editIssue`): once the read is in, the form is open
    for editing and scrolled into view, and the address no longer asks for it, so a reload shows it as drafted."""
    page = _page(stack, browser)
    try:
        open_view(page, stack.url, "area:inbox")
        edit = page.locator("[data-edit-form=WX-50]")
        edit.wait_for()
        edit.click()
        f = _open(page, "WX-50").locator("[data-binds]")
        assert page.locator("[data-main]").get_attribute("data-shown") == "issue:page:WX-50"
        assert f.locator("[data-form-state]").inner_text() == "editing"
        assert f.locator("[data-edit]").inner_text() == "Done editing"
        page.wait_for_function("() => location.pathname === '/issues/WX-50' && !location.search.includes('edit=')")
        assert f.evaluate("el => el.getBoundingClientRect().top") < 900          # in view
        page.reload()
        f = _open(page, "WX-50").locator("[data-binds]")
        assert f.locator("[data-form-state]").inner_text() == "waits for a person who may release"
        assert page.errors == []
    finally:
        page.close()


def test_a_request_under_a_closed_request_is_typical_of_its_own_playbook_and_class(pol):
    """WX-11 was filed under WX-1 once it was done, so it is a request of its own (STK-3308): its cost counts once, as
    its own, never inside WX-1's. A build filed while WX-1 was open (WX-12) counts in WX-1's."""
    led, t0 = SQLiteLedger(), datetime(2026, 11, 2, 9, tzinfo=timezone.utc)

    def issue(key, cost, kind="request", parent=None):
        data = {"playbook": "change", "title": key, "route": {"kind": kind}, **({"parent": parent} if parent else {})}
        led.put(Row(f"board:{key}", "request", "done", t0, t0, closed=t0, impact="C", data=data))
        led.put(Row(f"run:{key}/0", "run", "finished", t0, t0, cost=cost, data={"request": key}))
    issue("WX-1", 1.0)
    issue("WX-12", 2.0, "item", "WX-1")
    issue("WX-11", 4.0, "request", "WX-1")
    issue("WX-2", 5.0)
    issue("WX-3", 6.0)
    got = issues.typical(pol, issues._Index(led))
    assert got == {"change/C": {"n": 4, "low": 3.75, "high": 5.25, "currency": pol.currency}}     # 3, 4, 5, 6
