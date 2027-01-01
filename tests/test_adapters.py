"""The board and git connections (STK-2616), against recorded-shape responses: no test touches the network.

The response shapes follow what Multica's API and GitHub's REST API returned on 2026-11-03; the contents are made up.
"""
from __future__ import annotations

import ast
import json
import re
import shutil
import sys
import urllib.parse
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from conftest import FakeBoard
from fake_http import (AGENTS, App, D1, Fake, GH, H11, M7, MEMBERS, OPEN_PRS, Pages, R2, SINCE, T0, UNTIL, WS, at,
                       board, commit, entry, forge, github_forge, issue, multica_routes, pr, push_activity)
from mandately.adapters import github, multica
from mandately.adapters.conformance import check_approvals, check_board, check_forge
from mandately.adapters.base import Answer, Refused, ToolCall, WritesOff, allows
from mandately.adapters.http import Client, ForeignHost, HttpError, NotConnected, TransportError, next_link, origin
from mandately.core import engine, metrics, policy
from mandately.core.events import Actor, Event
from mandately.core.ledger import SQLiteLedger

SRC = Path(__file__).resolve().parents[1] / "src" / "mandately"


# --- the http client -------------------------------------------------------------------------------------------------
def test_next_link_reads_githubs_pagination():
    link = '<https://api.github.com/x?page=2>; rel="next", <https://api.github.com/x?page=5>; rel="last"'
    assert next_link(link) == "https://api.github.com/x?page=2" and next_link(None) is None


def test_the_client_waits_out_a_rate_limit_and_retries_a_5xx_but_not_a_404():
    answers = [(403, {"x-ratelimit-remaining": "0", "x-ratelimit-reset": "1030"}, b""), (502, {}, b""),
               (200, {}, b'{"ok": 1}')]
    slept: list[float] = []
    c = Client("https://h", {"Authorization": "Bearer s3cret"}, lambda *a: answers.pop(0), sleep=slept.append,
               clock=lambda: 1000.0)
    assert c.get("/x") == {"ok": 1} and slept == [30.0, 2.0] and c.calls == 3
    c = Client("https://h", {"Authorization": "Bearer s3cret"}, lambda *a: (404, {}, b"nope"), sleep=slept.append)
    with pytest.raises(HttpError) as e:
        c.get("/y", {"q": 1})
    assert e.value.status == 404 and "s3cret" not in str(e.value) and "/y" in str(e.value)


def test_a_conditional_get_sends_the_last_etag_and_an_unchanged_answer_gives_the_last_body():
    sent: list[dict] = []

    def transport(method, url, headers, body):
        sent.append(headers)
        if headers.get("If-None-Match") == '"v1"':
            return 304, {"etag": '"v1"'}, b""
        return 200, {"etag": '"v1"'}, b'[{"id": "1"}]'
    c = Client("https://h", {"Authorization": "Bearer s3cret"}, transport)
    assert c.conditional("/repos/wx/api/events", {"per_page": 100})[:2] == ([{"id": "1"}], True)
    assert c.conditional("/repos/wx/api/events", {"per_page": 100})[:2] == ([{"id": "1"}], False)    # 304: the last
    assert ["If-None-Match" in h for h in sent] == [False, True]
    untagged = Client("https://h", {}, lambda *a: (200, {}, b"[]"))
    assert [untagged.conditional("/x")[1] for _ in range(2)] == [None, None]     # no ETag: nothing to compare with
    with pytest.raises(HttpError, match="304"):                 # a 304 nobody asked for is no answer
        Client("https://h", {}, lambda *a: (304, {}, b"")).get("/x")


def test_a_rate_limit_longer_than_the_cap_fails_with_its_status():
    c = Client("https://h", {}, lambda *a: (429, {"retry-after": "7200"}, b""), sleep=lambda s: None)
    with pytest.raises(HttpError, match="429"):
        c.get("/x")


# --- multica ---------------------------------------------------------------------------------------------------------
def test_multica_brings_a_metadata_change_that_left_nothing_in_the_timeline():
    """Setting an issue's metadata adds no timeline entry, only its `updated_at` (STK-3042 B57: STK-3195's new
    `recheck` sat unread for an hour, so its box check never ran; a verify set and parked at 11:30Z came through only
    because other activity followed). An issue changed in the window with no entry in it gives one `issue.edited`
    event (metadata_updated) at its `updated_at`, carrying its metadata as the board keeps it, from the board itself:
    Multica does not say who set it. A re-read gives the same event; an issue with an entry in the window gives none,
    since that entry's event carries the metadata already."""
    routes = multica_routes()
    rows = routes["/api/issues"]
    routes["/api/issues"] = lambda q: {**rows(q), "issues": [
        issue("WX-4", 200, created=-900, metadata={"verify": "make check", "recheck": "r2"}), *rows(q)["issues"]]}
    routes["/api/issues/WX-4/timeline"] = [entry("g1", -900, "member", "u-ann", "created")]     # all before the window
    b, _ = board(routes)
    evs = [e for e in b.events(SINCE, UNTIL) if e.ref == "WX-4"]
    assert [(e.kind, e.actor.id, e.actor.type, e.at, e.data["action"]) for e in evs] == [
        ("issue.edited", "multica", "bot", T0 + timedelta(minutes=200), "metadata_updated")]
    assert evs[0].data["metadata"] == {"verify": "make check", "recheck": "r2"}
    again = [e for e in b.events(SINCE, UNTIL) if e.ref == "WX-4"]
    assert [e.id for e in again] == [evs[0].id]                  # the same change, the same event
    assert not [e for e in b.events(SINCE, UNTIL) if e.ref in ("WX-1", "WX-3") and e.data.get("action") ==
                "metadata_updated"]                               # their timelines' events carry it


def test_stk_3449_multica_reads_an_issue_marked_a_duplicate_as_the_cancel_it_is():
    """Multica cancels an issue marked a duplicate and writes `duplicate_marked`, never `status_changed`. Until
    STK-3449 that entry was an edit (a person's) or nothing (an agent's), so the ledger kept the issue open: STK-2161,
    STK-2162, STK-2261, STK-3184 and STK-806 read as open work under closed parents for weeks, cancelled on the board
    all along. It is one `issue.status` to the cancelled status, by whoever marked it, at the entry's time; an entry
    older than the window is read late, once, when the issue next changes."""
    routes = multica_routes()
    rows = routes["/api/issues"]
    dup = entry("d2", 200, "agent", "a-claude", "duplicate_marked",
                details={"original_id": "id-WX-9", "original_identifier": "WX-9"})
    routes["/api/issues"] = lambda q: {**rows(q), "issues": [issue("WX-5", 210, created=100, status="cancelled")]
                                       if q.get("offset") == "0" else []}
    routes["/api/issues/WX-5/timeline"] = [
        entry("d0", 100, "member", "u-ann", "created"),
        entry("d1", 150, "member", "u-ann", "status_changed", details={"from": "todo", "to": "in_progress"}), dup,
        entry("d3", 210, "agent", "a-claude", content="/note Duplicate of WX-9.")]
    b, _ = board(routes)
    evs = [e for e in b.events(SINCE, UNTIL) if e.ref == "WX-5"]
    assert [(e.kind, e.id) for e in evs] == [("issue.created", "multica:d0"), ("issue.status", "multica:d1"),
                                             ("issue.status", "multica:d2"), ("issue.comment", "multica:d3")]
    closed = evs[2]
    assert (closed.at, closed.actor.id, closed.actor.type) == (T0 + timedelta(minutes=200), "multica-agent:a-claude",
                                                               "agent")
    assert {k: closed.data[k] for k in ("from", "to", "duplicate_of")} == {"from": "in_progress", "to": "cancelled",
                                                                           "duplicate_of": "WX-9"}
    # read late: the entry is older than the window, and the issue changed in it (a note)
    late = [e for e in b.events(T0 + timedelta(minutes=205), UNTIL) if e.ref == "WX-5"]
    assert [(e.kind, e.id, e.at) for e in late] == [
        ("issue.status", "multica:d2", T0 + timedelta(minutes=210)),            # the same event id: recorded once
        ("issue.comment", "multica:d3", T0 + timedelta(minutes=210))]
    # reopened by a person since: the entry closes nothing any more
    routes["/api/issues/WX-5/timeline"].append(
        entry("d4", 220, "member", "u-ann", "status_changed", details={"from": "cancelled", "to": "todo"}))
    routes["/api/issues"] = lambda q: {**rows(q), "issues": [issue("WX-5", 220, created=100, status="todo")]
                                       if q.get("offset") == "0" else []}
    b, _ = board(routes)
    assert [e.id for e in b.events(SINCE, UNTIL) if e.ref == "WX-5"] == ["multica:d0", "multica:d1", "multica:d3",
                                                                         "multica:d4"]


def test_multica_turns_a_timeline_into_core_events():
    b, fake = board()
    evs = list(b.events(SINCE, UNTIL))
    got = [(e.ref, e.kind, e.actor.id, e.actor.type) for e in evs]
    assert got == [
        ("WX-3", "issue.status", "dev@wexby.example", "person"),
        ("WX-1", "issue.created", "ann@wexby.example", "person"),
        ("WX-1", "issue.comment", "ann@wexby.example", "person"),
        ("WX-1", "issue.assigned", "ann@wexby.example", "person"),
        ("WX-1", "issue.status", "multica-agent:a-claude", "agent"),
        ("WX-1", "issue.edited", "dev@wexby.example", "person"),
        ("WX-1", "issue.status", "multica", "bot"),
        ("WX-1", "issue.comment", "multica-member:u-gone", "person"),
    ]
    created, comment, assigned, started = evs[1], evs[2], evs[3], evs[4]
    assert created.data["status"] == "todo" and created.data["labels"] == ["impact-c"]
    assert {e.data["opened"] for e in evs if e.ref == "WX-1"} == {at(60)}
    assert evs[0].data["opened"] == at(-30)                          # WX-3: filed before the window
    assert comment.data["text"].startswith("release") and comment.id == "multica:e2"
    assert assigned.data == {**assigned.data, "assignee": "multica-agent:a-claude", "assignee_type": "agent"}
    assert started.data["from"] == "todo" and started.data["to"] == "in_progress"
    assert b.truncated == ["WX-3"]
    assert "/api/issues/WX-2/timeline" not in fake.paths()          # last changed before the window: never read


def test_multica_knows_its_people_statuses_and_prefix():
    b, _ = board()
    assert b.issue_prefix == "WX" and b.account == Actor("mandately@wexby.example", "Mandately", "person")
    assert [s["category"] for s in b.statuses()] == ["todo", "in_review"]
    assert {(a.id, a.type) for a in b.people()} == {("ann@wexby.example", "person"), ("dev@wexby.example", "person"),
                                                    ("multica-agent:a-claude", "agent")}


def test_multica_events_carry_the_project_name_labels_and_metadata_a_fix_policy_reads():
    b, _ = board()
    evs = list(b.events(SINCE, UNTIL))
    dl1 = [e for e in evs if e.ref == "WX-1"]
    assert dl1 and all(e.data["project"] == "Internal product" for e in dl1)
    assert all(e.data["labels"] == ["impact-c"] and isinstance(e.data["metadata"], dict) for e in dl1)
    b2, _ = board({**multica_routes(), "/api/projects": []})
    assert {e.data["project"] for e in b2.events(SINCE, UNTIL) if e.ref == "WX-1"} == {"p-1"}   # unknown: its id


def test_multica_reads_a_projects_outcome_list_again_on_each_pass_of_one_connection():
    """A running watch keeps one connection: an edited `## Outcomes` block reaches the next pass (STK-2761)."""
    def projects(items):
        outcome = "".join(f"- {i}\n" for i in items)
        return [{"id": "p-1", "title": "Internal product",
                 "description": f"The trial.\n\n## Outcomes\nstage: new development\noutcome:\n{outcome}"}]
    b, fake = board({**multica_routes(), "/api/projects": projects(["One", "Two"])})
    first = {e.data["outcomes_block"] for e in b.events(SINCE, UNTIL)}
    fake.routes["/api/projects"] = projects(["One"])
    second = {e.data["outcomes_block"] for e in b.events(SINCE, UNTIL)}
    assert first == {"## Outcomes\nstage: new development\noutcome:\n- One\n- Two"}
    assert second == {"## Outcomes\nstage: new development\noutcome:\n- One"}
    assert fake.paths().count("/api/projects") == 2, "once a pass, not once an issue"


def test_multica_reads_every_projects_outcomes_block_in_one_read():
    """The watch's read of every project each pass (STK-3081): by name, "" for a project with none, one request."""
    routes = {**multica_routes(), "/api/projects": [
        {"id": "p-1", "title": "Internal product", "description": "The trial.\n\n## Outcomes\nstage: retire\noutcome:\n- Off"},
        {"id": "p-2", "name": "Quiet", "description": "No block here."}, {"id": "p-3", "title": "Empty"}]}
    b, fake = board(routes)
    assert b.project_blocks() == {"Internal product": "## Outcomes\nstage: retire\noutcome:\n- Off", "Quiet": "",
                                  "Empty": ""}
    assert fake.paths().count("/api/projects") == 1 and fake.sent == []


def test_multica_writes_a_projects_outcomes_block_in_place_and_keeps_the_rest_of_its_description():
    """A list or zoom changed on the Projects page (STK-3106): the block is read as written, and only it is replaced."""
    desc = "The trial.\n\n## Outcomes\nstage: new development\noutcome:\n- One\n\n## Notes\nKeep this."
    routes = {**multica_routes(), "/api/projects": [{"id": "p-1", "title": "Internal product", "description": desc}]}
    off, fake = board(routes)
    assert off.project_block("Internal product") == "## Outcomes\nstage: new development\noutcome:\n- One"
    new = "## Outcomes\nstage: new development\noutcome:\n- One\n- Two\nzoom: C"
    with pytest.raises(WritesOff):
        off.set_project_block("Internal product", new)
    assert fake.sent == []
    b, fake = board(routes, writes=True)
    b.set_project_block("Internal product", new)
    ((method, path, _, body),) = fake.sent
    assert (method, path) == ("PUT", "/api/projects/p-1")
    assert body == {"description": f"The trial.\n\n{new}\n\n## Notes\nKeep this.\n"}
    assert multica.with_outcomes("The trial.", new) == f"The trial.\n\n{new}\n"      # none yet: added at the end
    assert multica.with_outcomes(None, new) == f"{new}\n"
    with pytest.raises(NotConnected):
        b.project_block("No such project")


def wakes(enabled: bool) -> list[dict]:
    """GET /api/system-wakeups as Multica 0.8.1 answers it (server/internal/handler/issue_system_wakeup.go:248)."""
    return [{"rule": "child_done", "enabled": enabled, "instruction": "", "customized": 0,
             "builtin_instruction": "Sub-issues of this issue have closed."}]


@pytest.mark.parametrize("enabled,writes", [(True, [("PUT", "/api/system-wakeups/child_done", {"enabled": False})]),
                                            (False, [])], ids=["on: one write turns it off", "off: no write"])
def test_multica_turns_off_its_child_done_wake_through_the_rules_own_write_once(enabled, writes):
    """STK-5500: the rule's own write, which Multica merges into the workspace's settings, never a PATCH of them."""
    routes = {**multica_routes(), "/api/system-wakeups": wakes(enabled)}
    off, fake = board(routes)
    with pytest.raises(WritesOff):
        off.child_done_off()
    assert fake.sent == [] and fake.calls == []                 # refused before any read
    b, fake = board(routes, writes=True)
    assert b.child_done_off() is enabled
    assert [(m, p, body) for m, p, _, body in fake.sent] == writes
    assert all(q.get("workspace_id") == WS for _, _, q, _ in fake.sent)


def test_multica_events_carry_the_consent_block_as_written():
    b, _ = board()
    evs = list(b.events(SINCE, UNTIL))
    assert {e.data.get("consent_block") for e in evs if e.ref == "WX-1"} == {"scope: api:src/mirror/\\*\nkeys: none"}
    assert all("consent_block" not in e.data for e in evs if e.ref == "WX-3")
    assert all("brief_scope" not in e.data for e in evs)        # its `scope:` line is the block's, no brief's
    assert multica.consent_block("### consent\nscope: a:b\n\n") == "scope: a:b"
    assert multica.consent_block("Ready\n\n## Pre-approved\nscope: a:b") == "scope: a:b"    # the older heading
    assert multica.consent_block("## Consent\n## Next\nscope: a:b") is None
    assert multica.consent_block(None) is None and multica.consent_block("scope: a:b") is None


def test_multica_events_carry_the_paths_a_brief_names_outside_its_consent_block():
    """`brief_paths` (core.plans `paths_in`): what a wildcard `scope:` line asks another issue's box check for before a
    change is open (core.intake `_covered`, STK-5306); the block's own text is its request's, so it names none."""
    b, _ = board()
    desc = ("Ready to release.\n\nFix `compiler/tests/test_a.py:12` and `README.md`, not `--all`.\n\n"
            "scope: acme:compiler/tests/*\n\n## Consent\nscope: acme:compiler/*\nSee `api/app/x.py`.\n")
    got = b._common({"id": "i-1", "identifier": "WX-9", "title": "T", "description": desc})
    assert got["brief_paths"] == ["compiler/tests/test_a.py", "README.md"]
    assert got["brief_scope"] == "scope: acme:compiler/tests/*" and got["headings"] == ["Consent"]
    none = b._common({"id": "i-2", "identifier": "WX-8", "title": "T", "description": "None."})
    assert "brief_paths" not in none and none["headings"] == []


def test_multica_events_carry_the_first_line_and_the_parents_key():
    routes = multica_routes()
    rows = routes["/api/issues"]
    routes["/api/issues"] = lambda q: {**rows(q), "issues": [
        {**i, "parent_issue_id": "id-WX-9"} if i["identifier"] == "WX-3" else i for i in rows(q)["issues"]]}
    routes["/api/issues/id-WX-9"] = {"identifier": "WX-9"}
    b, fake = board(routes)
    est = b.estimate(SINCE, UNTIL)
    evs = list(b.events(SINCE, UNTIL))
    assert {e.data.get("first_line") for e in evs if e.ref == "WX-1"} == {"Ready to release (impact C)"}
    assert all("first_line" not in e.data and e.data["parent"] == "WX-9" for e in evs if e.ref == "WX-3")
    assert all(e.data["parent"] is None for e in evs if e.ref == "WX-1")       # none, said: a removed one is gone
    assert sum(p == "/api/issues/id-WX-9" for p, _ in fake.calls) == 1          # each parent read once
    assert est["calls"] == 2 + 2 * 2 + 1                                         # and the estimate counts it
    assert multica.first_line("\n  \nWaits on: Ann: the key\nmore") == "Waits on: Ann: the key"
    assert multica.first_line(None) is None and multica.first_line(" \n") is None


def test_a_parent_removed_on_the_board_is_none_on_the_ledger_and_the_issue_routes_as_a_request(tmp_path):
    """Multica sends `parent` with every issue's events, None when it has none (STK-3308). WX-6 is filed under WX-5, an
    open request, so it is an item; once its parent is removed on the board (Multica records that only in `updated_at`,
    which gives one `issue.edited`), the next pass reads it as a request, and the ledger keeps no parent for it."""
    from mandately.core import intake
    pack = tmp_path / ".mandately"
    shutil.copytree(SRC / "packs" / "default", pack)
    (pack / "people.yml").write_text("owner: [ann]\nroles:\n  release: [ann]\n  go: [ann]\n  ship: [ann]\n")
    pol, led = policy.load(pack), SQLiteLedger()
    under = {"parent_issue_id": "id-WX-5"}

    def routes(child: dict, updated: float) -> dict:
        r = multica_routes()
        r["/api/issues"] = lambda q: {"issues": [issue("WX-6", updated, created=10) | child,
                                                 issue("WX-5", 5, created=5)] if q.get("offset") == "0" else []}
        r["/api/issues/WX-5/timeline"] = [entry("p1", 5, "member", "u-ann", "created")]
        r["/api/issues/WX-6/timeline"] = [entry("c1", 10, "member", "u-ann", "created")]
        r["/api/issues/id-WX-5"] = issue("WX-5", 5, created=5)
        return r

    def read(b, since, until) -> list:
        evs = sorted(b.events(since, until), key=lambda e: e.at)
        for e in evs:
            intake.record(e, engine.apply(e, pol, led), pol, led, intake.Result())
        return evs

    first, _ = board(routes(under, 10))
    assert [e.data["parent"] for e in read(first, SINCE, T0 + timedelta(minutes=60)) if e.ref == "WX-6"] == ["WX-5"]
    row = led.get("board:WX-6")
    assert (row.data["parent"], row.data["route"]["kind"]) == ("WX-5", "item")
    assert led.get("board:WX-5").data["parent"] is None and led.get("board:WX-5").data["route"]["kind"] == "request"
    moved, _ = board(routes({}, 90))                     # the parent removed at 90: only `updated_at` says so
    evs = [e for e in read(moved, T0 + timedelta(minutes=60), UNTIL) if e.ref == "WX-6"]
    assert [(e.kind, e.data["parent"]) for e in evs] == [("issue.edited", None)]
    row = led.get("board:WX-6")
    assert (row.data["parent"], row.data["route"]["kind"]) == (None, "request")
    assert [t.reason.split(",")[0] for t in led.transitions("board:WX-6") if t.rule == "intake.routed"] == [
        "WX-6 is an item under WX-5", "WX-6 is a request"]


def test_multica_events_name_who_filed_the_issue_as_people_yml_names_them():
    routes = multica_routes()
    rows = routes["/api/issues"]
    filed = {"WX-1": ("member", "u-ann"), "WX-3": ("agent", "a-claude")}
    routes["/api/issues"] = lambda q: {**rows(q), "issues": [
        {**i, "creator_type": filed[i["identifier"]][0], "creator_id": filed[i["identifier"]][1]}
        if i["identifier"] in filed else i for i in rows(q)["issues"]]}
    b, fake = board(routes)
    evs = list(b.events(SINCE, UNTIL))
    assert {e.data["creator"] for e in evs if e.ref == "WX-1"} == {"ann@wexby.example"}
    assert {e.data["creator"] for e in evs if e.ref == "WX-3"} == {"multica-agent:a-claude"}
    b2, fake2 = board()
    assert all("creator" not in e.data for e in b2.events(SINCE, UNTIL))       # a board that does not say: none
    assert len(fake.calls) == len(fake2.calls)                                 # and no call more


def test_multica_history_reads_one_issue_whole():
    b, fake = board()
    hist = b.history("WX-1")
    assert [e.id for e in hist] == [f"multica:e{i}" for i in (1, 2, 3, 4, 5, 7, 8, 9)]    # bookkeeping left out
    assert hist[-1].data["text"] == "after the window" and all(e.ref == "WX-1" for e in hist)
    assert hist[0].data["consent_block"] == "scope: api:src/mirror/\\*\nkeys: none"
    reads = [p for p, _ in fake.calls if p.startswith("/api/issues")]
    assert reads == ["/api/issues/WX-1", "/api/issues/WX-1/timeline", "/api/issues/WX-1/task-runs"]
    assert b.history("WX-404") == []


def test_multica_reads_one_issue_as_it_stands_now_as_one_event_of_its_marks():
    """STK-3457: a row whose last event came before the connection sent a start date (2026-11-06) holds none, so the
    watch reads its issue once (`issue`): one `issue.edited` from the board itself at the issue's last change, with
    what every event of the issue carries, in one request and one for a parent not read yet. Its id is its own, so
    the ledger records it once and never mistakes it for an event `events` gives. A step carries no marks: None."""
    routes = multica_routes()
    routes["/api/issues/WX-3"] = {**issue("WX-3", 50, created=-30, metadata={"waiting_on": "Ann: the copy"},
                                          description="Waits on: Ann: the copy\n\nMore."),
                                  "start_date": "2026-11-19", "parent_issue_id": "id-WX-1"}
    routes["/api/issues/WX-5"] = issue("WX-5", 70, metadata={"ledger_kind": "step"})
    b, fake = board(routes)
    e = b.issue("WX-3")
    assert (e.source, e.kind, e.ref, e.actor.id, e.at) == ("board", "issue.edited", "WX-3", "multica",
                                                           T0 + timedelta(minutes=50))
    assert e.id == f"multica:id-WX-3@{at(50)}#read"
    assert {k: e.data[k] for k in ("action", "start_date", "parent", "metadata", "first_line", "title")} == {
        "action": "read", "start_date": "2026-11-19", "parent": "WX-1", "metadata": {"waiting_on": "Ann: the copy"},
        "first_line": "Waits on: Ann: the copy", "title": "Title WX-3"}
    assert [p for p, _ in fake.calls if p.startswith("/api/issues")] == ["/api/issues/WX-3", "/api/issues/id-WX-1"]
    assert e.id not in {x.id for x in b.events(SINCE, UNTIL)}
    assert b.issue("WX-404") is None and b.issue("WX-5") is None
    assert check_board(b, SINCE, UNTIL) == []


USE = {"provider": "claude", "model": "claude-big", "input_tokens": 12, "output_tokens": 3400,
       "cache_read_tokens": 90000, "cache_write_tokens": 8000, "extra": "dropped"}
RUNS = [
    {"id": "t-1", "agent_id": "a-claude", "status": "completed", "kind": "comment", "attempt": 1,
     "started_at": at(125), "completed_at": at(200), "usage": [USE], "error": None},
    {"id": "t-2", "agent_id": "a-claude", "status": "failed", "kind": "direct", "attempt": 2,
     "started_at": at(250), "completed_at": at(260), "usage": [], "error": "You've hit your session limit"},
    {"id": "t-3", "agent_id": "a-claude", "status": "queued", "started_at": None},           # never started
    {"id": "t-4", "agent_id": "a-claude", "status": "running", "started_at": at(300)},       # still running
    {"id": "t-5", "agent_id": "a-claude", "status": "completed", "started_at": at(1450), "completed_at": at(1460)},
]


def runs_on(ref: str, runs: list[dict]) -> dict:
    """The routes for `runs` on the issue `ref`, as Multica lists a run twice: with its issue (`task-runs`, which
    `history` reads) and with its agent, where it names the issue by the board's id (`tasks`, which a pass reads)."""
    out: dict = {f"/api/issues/{ref}/task-runs": runs}
    for r in runs:                              # an agent's list leaves a run's usage out (Multica, 2026-11-13)
        listed = {k: v for k, v in r.items() if k not in ("usage", "trigger_comment_id", "failure_reason")}
        out.setdefault(f"/api/agents/{r['agent_id']}/tasks", []).append({**listed, "issue_id": f"id-{ref}"})
    return out


def test_multica_reads_an_issues_agent_runs_as_run_events():
    b, _ = board({**multica_routes(), **runs_on("WX-1", RUNS)})
    runs = [e for e in b.events(SINCE, UNTIL) if e.kind.startswith("run.")]
    assert [(e.kind, e.ref, e.id) for e in runs] == [
        ("run.started", "WX-1/runs/t-1", "multica:run:t-1:started"),
        ("run.finished", "WX-1/runs/t-1", "multica:run:t-1:finished"),
        ("run.started", "WX-1/runs/t-2", "multica:run:t-2:started"),
        ("run.finished", "WX-1/runs/t-2", "multica:run:t-2:finished"),
        ("run.started", "WX-1/runs/t-4", "multica:run:t-4:started"),
    ]                                               # t-3 never started; t-5 is after the window
    done, failed = runs[1], runs[3]
    assert done.actor == Actor("multica-agent:a-claude", "claude", "agent") and done.source == "board"
    assert done.data == {"job_id": "t-1", "request": "WX-1", "agent": "multica-agent:a-claude", "runner": "multica",
                         "trigger": "comment", "attempt": 1, "outcome": "ok", "minutes": 75.0,
                         "usage": [{k: v for k, v in USE.items() if k != "extra"}]}
    assert failed.data["outcome"] == "failed" and failed.data["error"] == "You've hit your session limit"
    assert [e.id for e in b.history("WX-1") if e.ref == "WX-1/runs/t-5"] == ["multica:run:t-5:started",
                                                                              "multica:run:t-5:finished"]
    assert check_board(b, SINCE, UNTIL) == []


def test_multica_reads_the_end_of_a_run_that_outlived_its_issues_last_change():
    """STK-3398: a run's end does not change its issue, and a pass read runs only on the issues changed since the
    last one, counting an end only inside its own window. So the end of a run that outlived its last comment was read
    by no pass: the one that saw the issue change read the run still going, and the one whose window held the end did
    not list the issue. 11 Lander runs in a day ended on the board and stayed `started` on the ledger; on STK-3306 the
    last change was at 22:50:36Z, the run ended at 22:58:29Z and the next change came at 23:04:05Z. Here WX-1 last
    changes at minute 400 and its run ends at 408."""
    run = {"id": "t-1", "agent_id": "a-claude", "status": "completed", "kind": "comment", "attempt": 1,
           "started_at": at(380), "completed_at": at(408), "usage": [USE]}
    b, fake = board({**multica_routes(), **runs_on("WX-1", [run])})
    first = [e.id for e in b.events(T0, T0 + timedelta(minutes=405)) if e.kind.startswith("run.")]
    assert first == ["multica:run:t-1:started"]                 # the pass that read the issue's last change
    fake.calls.clear()
    later = list(b.events(T0 + timedelta(minutes=404), T0 + timedelta(minutes=420)))
    assert "/api/issues/WX-1/timeline" not in fake.paths()      # nothing changed on the issue since
    assert [(e.kind, e.ref, e.id, e.at) for e in later] == [
        ("run.finished", "WX-1/runs/t-1", "multica:run:t-1:finished", T0 + timedelta(minutes=408))]
    assert (later[0].data["outcome"], later[0].data["minutes"], later[0].data["request"]) == ("ok", 28.0, "WX-1")
    assert later[0].data["usage"] == [{k: v for k, v in USE.items() if k != "extra"}]


def test_multica_reads_a_run_on_an_issue_nothing_else_changed():
    """STK-3398: 4 Lander runs in two days have no row at all (on STK-3230 one ran from 21:41:04Z to 21:41:14Z):
    neither end fell in a window of a pass that listed the issue. A run is read from its agent's list, and its issue
    is named by one read, kept. A run on no issue (a chat) has no unit and is left out."""
    runs = [{"id": "t-7", "agent_id": "a-claude", "status": "completed", "kind": "direct", "attempt": 1,
             "issue_id": "id-WX-2", "created_at": at(499), "started_at": at(500), "completed_at": at(501)},
            {"id": "t-8", "agent_id": "a-claude", "status": "completed", "issue_id": None,
             "created_at": at(510), "started_at": at(510), "completed_at": at(511)}]
    b, fake = board({**multica_routes(), "/api/agents/a-claude/tasks": runs, "/api/issues/id-WX-2": issue("WX-2", -5)})
    for _ in range(2):
        got = [(e.kind, e.ref, e.at) for e in b.events(SINCE, UNTIL) if e.kind.startswith("run.")]
        assert got == [("run.started", "WX-2/runs/t-7", T0 + timedelta(minutes=500)),
                       ("run.finished", "WX-2/runs/t-7", T0 + timedelta(minutes=501))]
    assert fake.paths().count("/api/issues/id-WX-2") == 1       # the issue's key, read once
    assert "/api/issues/WX-2/timeline" not in fake.paths()      # WX-2 last changed before the window
    assert check_board(b, SINCE, UNTIL) == []


def test_multica_reads_each_agents_runs_back_to_the_window_and_no_further():
    """The control plane read every agent's newest 50 runs each pass (cp/runs.py PER_AGENT): a pass reads one page of
    them an agent. A longer window (a baseline, the first pass after the watch was down) reads on, by the cursor the
    board gives, to the first page that reaches before it. An agent archived before the window ran nothing in it."""
    def run(n: int) -> dict:                                    # one every 10 minutes, newest first: n = 0 is at 1200
        return {"id": f"t-{n}", "agent_id": "a-claude", "status": "completed", "issue_id": "id-WX-1",
                "created_at": at(1200 - 10 * n), "started_at": at(1200 - 10 * n), "completed_at": at(1201 - 10 * n)}
    pages = {None: [run(n) for n in range(50)], "c1": [run(n) for n in range(50, 100)],
             "c2": [run(n) for n in range(100, 150)], "c3": [run(n) for n in range(150, 160)]}
    cursor = {None: "c1", "c1": "c2", "c2": "c3", "c3": None}
    asked: list = []

    def tasks(q):
        asked.append((q.get("before"), q.get("limit")))
        return pages[q.get("before")]
    routes = {**multica_routes(), "/api/agents/a-claude/tasks": tasks, "/api/agents/a-old/tasks": [run(900)],
              "/api/agents": [*AGENTS, {"id": "a-old", "name": "old", "archived_at": at(-60)}]}
    fake = Fake(routes)
    answer = fake.__call__

    def paged(method, url, headers, body):                      # the board names the next page in a header
        status, hdrs, raw = answer(method, url, headers, body)
        u = urllib.parse.urlsplit(url)
        nxt = cursor.get(dict(urllib.parse.parse_qsl(u.query)).get("before"))
        if u.path == "/api/agents/a-claude/tasks" and nxt:
            hdrs = {**hdrs, "x-agent-tasks-next-cursor": nxt}
        return status, hdrs, raw
    b = multica.MulticaBoard(workspace="wexby", server="https://board.example", token="mul_x", transport=paged)
    recent = [e for e in b.events(T0 + timedelta(minutes=1195), UNTIL) if e.kind.startswith("run.")]
    assert [e.id for e in recent] == ["multica:run:t-0:started", "multica:run:t-0:finished"]
    assert asked == [(None, "50")]                              # a pass: the newest 50, once
    asked.clear()
    whole = [e for e in b.events(SINCE, UNTIL) if e.kind == "run.started"]
    assert len(whole) == 121 and whole[0].ref == "WX-1/runs/t-120"      # every run since T0, the oldest at minute 0
    assert asked == [(None, "50"), ("c1", "50"), ("c2", "50")]  # the third page reaches before T0: no fourth
    assert "/api/agents/a-old/tasks" not in fake.paths()


def test_multica_reads_any_status_that_is_not_active_as_an_end():
    """The control plane's rule (cp/runs.py ACTIVE, cp/intake.py `run_end`): a run has not ended while Multica says
    queued, dispatched, waiting_local_directory or running, and any other status is its end, `failed` unless it says
    completed or cancelled. A status the connection did not know was never an end, so its run stayed open."""
    def run(task: str, status: str, **kw) -> dict:
        return {"id": task, "agent_id": "a-claude", "status": status, "started_at": at(100), "completed_at": at(130),
                **kw}
    runs = [run("t-1", "timed_out"), run("t-2", "error", error="the daemon lost it"), run("t-3", "completed"),
            run("t-4", "cancelled"), run("t-5", "waiting_local_directory"), run("t-6", "running", completed_at=None)]
    b, _ = board({**multica_routes(), **runs_on("WX-1", runs)})
    ends = {e.id.split(":")[2]: e.data["outcome"] for e in b.events(SINCE, UNTIL) if e.kind == "run.finished"}
    assert ends == {"t-1": "failed", "t-2": "failed", "t-3": "ok", "t-4": "cancelled"}
    assert {e.id for e in b.history("WX-1") if e.kind == "run.finished"} == {
        f"multica:run:t-{n}:finished" for n in (1, 2, 3, 4)}     # one issue read whole reads them the same


def test_multica_reads_a_run_no_daemon_has_started_as_queued_from_when_the_board_made_it():
    """The control plane filed a run's row at first sight, `dispatched` until a daemon took it (cp/intake.py
    `run_row`). A run the board made and nothing has started is `run.queued` at the time it was made, while the board
    holds it so. One that ended without starting gives its end, with 0 minutes, only to a ledger that holds its row
    (`run_ends`): Multica makes and cancels a run within a second, 5 times on 2026-11-13, and those leave nothing, as
    before. A run read after it started gives no `run.queued`."""
    def run(task: str, status: str, **kw) -> dict:
        return {"id": task, "agent_id": "a-claude", "status": status, "kind": "assignment", "attempt": 1,
                "created_at": at(100), "started_at": None, **kw}
    runs = [run("t-1", "queued"), run("t-2", "waiting_local_directory"),
            run("t-3", "cancelled", completed_at=at(140)), run("t-4", "running", started_at=at(101)),
            run("t-5", "failed", completed_at=at(150), error="the folder never came")]
    b, _ = board({**multica_routes(), **runs_on("WX-1", runs)})
    got = [(e.kind, e.id.split(":")[2], e.at) for e in b.events(SINCE, UNTIL) if e.kind.startswith("run.")]
    made = T0 + timedelta(minutes=100)
    assert got == [("run.queued", "t-1", made), ("run.queued", "t-2", made),
                   ("run.started", "t-4", T0 + timedelta(minutes=101))]
    assert [e.id for e in b.history("WX-1") if e.kind.startswith("run.")] == [
        "multica:run:t-1:queued", "multica:run:t-2:queued", "multica:run:t-4:started"]
    queued = next(e for e in b.events(SINCE, UNTIL) if e.id == "multica:run:t-1:queued")
    assert queued.ref == "WX-1/runs/t-1" and queued.data == {
        "job_id": "t-1", "request": "WX-1", "agent": "multica-agent:a-claude", "runner": "multica",
        "trigger": "assignment", "attempt": 1}
    ends = {e.id.split(":")[2]: (e.data["outcome"], e.data["minutes"]) for e in b.run_ends(
        [f"WX-1/runs/t-{n}" for n in range(1, 6)])}
    assert ends == {"t-3": ("cancelled", 0.0), "t-5": ("failed", 0.0)}
    assert check_board(b, SINCE, UNTIL) == []


def test_multica_gives_the_end_of_a_run_a_ledger_holds_open_whenever_it_ended():
    """STK-3398: `run_ends` gives the `run.finished` of each run it is asked for that the board shows ended, outside
    any window, from the runs the pass listed: the event the window of its end gives, so the ledger takes it once.
    The cases: at 16:22Z the ledger held three Lander runs `started` that the board had ended at 13:00:16Z (STK-3353),
    14:03:11Z (STK-3359) and 14:46:29Z (STK-3235). A run still going and one the board no longer lists give
    nothing."""
    runs = [{**RUNS[0], "created_at": at(124)}, {**RUNS[3], "created_at": at(299)}]     # t-1 ended at 200, t-4 runs
    b, fake = board({**multica_routes(), **runs_on("WX-1", runs)})
    late = T0 + timedelta(minutes=1000)
    assert [e for e in b.events(late, late + timedelta(minutes=1)) if e.kind.startswith("run.")] == []
    reads = [p for p in fake.paths() if "/tasks" in p or "/task-runs" in p]
    assert b.run_ends(["WX-1/runs/t-4", "WX-1/runs/t-gone", "not a run"]) == []
    assert [p for p in fake.paths() if "/tasks" in p or "/task-runs" in p] == reads      # none ended: nothing is read
    ends = b.run_ends(["WX-1/runs/t-1", "WX-1/runs/t-4", "WX-1/runs/t-gone", "WX-1/runs/t-1", "not a run"])
    assert [(e.kind, e.ref, e.id, e.at) for e in ends] == [
        ("run.finished", "WX-1/runs/t-1", "multica:run:t-1:finished", T0 + timedelta(minutes=200))]
    assert ends[0].data["usage"] == [{k: v for k, v in USE.items() if k != "extra"}]     # the run's whole record:
    assert [p for p in fake.paths() if "/tasks" in p or "/task-runs" in p] == [*reads, "/api/issues/WX-1/task-runs"]
    whole = next(e for e in b.events(SINCE, UNTIL) if e.id == "multica:run:t-1:finished")
    assert ends[0] == whole                                     # the same event its window gives
    fresh, fake = board({**multica_routes(), **runs_on("WX-1", runs)})
    assert [e.id for e in fresh.run_ends(["WX-1/runs/t-1"])] == ["multica:run:t-1:finished"]    # asked first: it reads
    assert [(p, q.get("limit")) for p, q in fake.calls if p.endswith("/tasks")] == [("/api/agents/a-claude/tasks", "50")]
    assert fresh.run_ends([]) == []


def test_multica_gives_a_failed_runs_reason_as_the_daemon_says_it():
    """STK-3065: the daemon's `failure_reason` names a refused sign-in, which the watch turns into a plain line."""
    runs = [{**RUNS[1], "failure_reason": "agent_error.provider_auth_or_access",
             "error": "Failed to authenticate. API Error: 401 Invalid bearer token"}]
    b, _ = board({**multica_routes(), **runs_on("WX-1", runs)})
    failed = next(e for e in b.events(SINCE, UNTIL) if e.kind == "run.finished")
    assert failed.data["reason"] == "agent_error.provider_auth_or_access" and failed.data["outcome"] == "failed"
    assert check_board(b, SINCE, UNTIL) == []


def test_multica_runs_carry_the_comment_that_woke_them_and_the_comments_they_were_given():
    """STK-2833: a run joins the comment that woke it on the ledger, by that comment event's id; a task record that
    does not say leaves both out."""
    runs = [{**RUNS[0], "trigger_comment_id": "e2", "delivered_comment_ids": ["e2"]},
            {**RUNS[1], "delivered_comment_ids": []}, RUNS[3]]
    b, _ = board({**multica_routes(), **runs_on("WX-1", runs)})
    got = {e.id: e.data for e in b.events(SINCE, UNTIL) if e.kind.startswith("run.")}
    for when in ("started", "finished"):
        assert (got[f"multica:run:t-1:{when}"]["trigger_comment"], got[f"multica:run:t-1:{when}"]["delivered"]) == \
            ("multica:e2", ["multica:e2"])
    assert "trigger_comment" not in got["multica:run:t-2:started"] and got["multica:run:t-2:started"]["delivered"] == []
    assert not {"trigger_comment", "delivered"} & set(got["multica:run:t-4:started"])
    comment = next(e for e in b.history("WX-1") if e.kind == "issue.comment")
    assert comment.id == got["multica:run:t-1:started"]["trigger_comment"]      # the join the engine makes


def test_multica_reads_one_run_of_an_issue_as_its_events_carry_it():
    runs = [{**RUNS[0], "trigger_comment_id": "e2", "delivered_comment_ids": ["e2"]}, RUNS[1]]
    b, _ = board({**multica_routes(), "/api/issues/WX-1/task-runs": runs, "/api/issues/id-WX-1/task-runs": runs})
    assert b.task("WX-1", "t-1") == {"job_id": "t-1", "request": "WX-1", "agent": "multica-agent:a-claude",
                                     "runner": "multica", "trigger": "comment", "attempt": 1,
                                     "trigger_comment": "multica:e2", "delivered": ["multica:e2"]}
    assert b.task("id-WX-1", "t-2")["trigger"] == "direct"           # the board's id for the issue reads the same
    assert b.task("WX-1", "t-9") is None and b.task("WX-3", "t-1") is None     # not listed; no runs (404)


def test_multica_history_reads_an_issue_by_the_boards_id_for_it():
    routes = multica_routes()
    b, _ = board({**routes, "/api/issues/id-WX-1": routes["/api/issues/WX-1"]})
    by_id, by_key = b.history("id-WX-1"), board()[0].history("WX-1")
    assert [(e.id, e.ref) for e in by_id] == [(e.id, e.ref) for e in by_key] and by_id[0].ref == "WX-1"


def test_multica_names_the_agent_whose_run_this_is():
    runs = [{"id": "t-1", "agent_id": "a-claude", "status": "running"}, {"id": "t-0", "agent_id": "a-gone"}]
    b, fake = board({**multica_routes(), "/api/issues/WX-1/task-runs": runs})
    assert b.current_run("WX-1", {}) is None and fake.calls == []                        # a person: nothing read
    assert b.current_run("WX-1", {"MULTICA_TASK_ID": "t-1"}) == Actor("multica-agent:a-claude", "claude", "agent")
    assert b.current_run("WX-1", {"MULTICA_TASK_ID": "t-0"}).type == "agent"             # an archived agent
    assert b.current_run("WX-1", {"MULTICA_TASK_ID": "t-9"}) == Actor("multica-task:t-9", "an agent run", "agent")
    assert b.current_run("WX-3", {"MULTICA_TASK_ID": "t-1"}).type == "agent"             # no runs listed: 404
    assert b.current_run(None, {"MULTICA_TASK_ID": "t-1"}).type == "agent"


def test_multica_reads_one_project_by_its_name():
    b, fake = board(multica_routes(project_filter=True), project="Internal product")
    assert len(list(b.events(SINCE, UNTIL))) == 8


def test_multica_says_what_to_set_when_it_cannot_connect(tmp_path):
    with pytest.raises(NotConnected, match="MULTICA_TOKEN"):
        multica.MulticaBoard(workspace="wexby", env={}, home=tmp_path)
    cloud = multica.MulticaBoard(workspace="wexby", env={"MULTICA_TOKEN": "mul_x"}, home=tmp_path)
    assert cloud.http.base == multica.CLOUD
    b, _ = board()
    b.workspace_ref = "elsewhere"
    with pytest.raises(NotConnected, match="'elsewhere' is not one this token can read"):
        b.issue_prefix


def test_multica_uses_the_cli_login_and_a_profile(tmp_path):
    (tmp_path / ".multica" / "profiles" / "wx").mkdir(parents=True)
    (tmp_path / ".multica" / "profiles" / "wx" / "config.json").write_text(
        json.dumps({"server_url": "https://board.example", "token": "mul_from_cli"}))
    seen = {}

    def transport(method, url, headers, body):
        seen.update(url=url, auth=headers["Authorization"])
        return 200, {}, json.dumps([{"id": WS, "slug": "wexby", "issue_prefix": "WX"}]).encode()
    b = multica.MulticaBoard(workspace="wexby", profile="wx", env={}, home=tmp_path, transport=transport)
    assert b.issue_prefix == "WX" and seen["auth"] == "Bearer mul_from_cli"
    assert seen["url"].startswith("https://board.example/api/workspaces")


def test_multica_reads_the_runs_not_started_and_cancels_and_starts_one_again_by_the_issues_id():
    b, fake = board(writes=True)
    assert b.queued_runs() == [{"id": "t-3", "ref": "WX-1", "agent": "multica-agent:a-claude", "status": "queued"},
                               {"id": "t-8", "ref": "", "agent": "multica-agent:a-claude", "status": "dispatched"}]
    b.cancel_run("WX-1", "t-3")
    b.rerun("WX-1", "t-3")
    assert [(m, path, body) for m, path, _, body in fake.sent] == [
        ("POST", "/api/issues/id-WX-1/tasks/t-3/cancel", {}), ("POST", "/api/issues/id-WX-1/rerun", {"task_id": "t-3"})]


def test_multica_cancels_and_starts_no_run_with_writes_off():
    b, fake = board()
    for write in (b.cancel_run, b.rerun):
        with pytest.raises(WritesOff):
            write("WX-1", "t-3")
    assert fake.sent == []


def test_multica_conforms():
    b, _ = board()
    assert check_board(b, SINCE, UNTIL) == []


# --- github ------------------------------------------------------------------------------------------------------------
def test_github_links_a_pull_request_of_its_repos_by_its_host_and_leaves_any_other_as_text():
    f, _ = forge()
    assert f.link("wx/api#12") == "[wx/api#12](https://github.com/wx/api/pull/12)"
    assert f.link("other/repo#3") == "other/repo#3" and f.link("wx/api") == "wx/api"
    ghe = github_forge(repos=["wx/api"], token="ghp_x", transport=Fake(GH), api="https://git.corp.example/api/v3")
    assert ghe.link("wx/api#12") == "[wx/api#12](https://git.corp.example/wx/api/pull/12)"


def test_github_reads_pull_requests_and_direct_pushes_on_the_default_branch():
    f, fake = forge(issue_prefix="WX")
    evs = list(f.events(SINCE, UNTIL))
    got = [(e.kind, e.ref, e.actor.id, e.actor.type) for e in evs]
    assert got == [
        ("pr.opened", "wx/api#7", "dev", "agent"),               # an agent session under Dev's login
        ("push.main", f"wx/api@{D1[:12]}", "dev", "person"),
        ("pr.comment", "wx/api#7", "ann", "person"),
        ("pr.review", "wx/api#7", "ann", "person"),
        ("pr.closed", "wx/api#9", "ann", "person"),
        ("pr.merged", "wx/api#7", "ann", "person"),
    ]
    opened, push, comment, review, closed, merged = evs
    assert opened.data["issue"] == "WX-12" and opened.data["branch"] == "wx-12-login"
    assert opened.data["author_type"] == "agent"                 # a Claude co-author line on its commit
    assert merged.data["paths"] == ["src/a.py", ".github/workflows/ci.yml", "ci.yml"]
    assert merged.data["merged_by"] == "ann" and merged.data["author"] == "dev" and merged.data["sha"] == M7
    assert review.data["state"] == "approved" and comment.data["text"] == "go"
    assert push.data == {"repo": "wx/api", "sha": D1, "title": "hotfix", "paths": ["README.md"], "author": "dev",
                         "author_type": "person", "opened": at(150), "pushed_by": "ann"}   # Ann pushed Dev's commit
    assert opened.data["opened"] == at(60) == merged.data["opened"] == review.data["opened"]
    paths = fake.paths()
    assert "/repos/wx/api/pulls/8/files" not in paths             # another base branch: not read
    assert not any(q.get("page") == "3" for p, q in fake.calls if p == "/repos/wx/api/pulls")
    assert f"/repos/wx/api/commits/{M7}/pulls" not in paths       # a pull request's merge: known without asking


def test_a_commit_pushed_straight_to_main_links_the_issue_it_names():
    routes = {**GH, "/repos/wx/api/commits": [commit(M7, 300, D1), commit(D1, 150, R2, message="WX-31: hotfix\n\nbody"),
                                              commit(R2, 20, "old", login=None)]}
    fake = Fake(routes)
    f = github_forge(repos=["wx/api"], issue_prefix="WX", token="ghp_x", transport=fake)
    push = next(e for e in f.events(SINCE, UNTIL) if e.kind == "push.main")
    assert push.data["issue"] == "WX-31" and push.data["title"] == "WX-31: hotfix"


D2, D3, D4 = "d2" + "0" * 38, "d3" + "0" * 38, "d4" + "0" * 38
PUSHED = {**GH,
          "/repos/wx/api/commits": [commit(D4, 330, D3), commit(D3, 320, M7), commit(M7, 300, D2),
                                    commit(D2, 160, D1), commit(D1, 150, R2), commit(R2, 20, "old", login=None)],
          **{f"/repos/wx/api/commits/{sha}/pulls": [] for sha in (D2, D3, D4)},
          **{f"/repos/wx/api/commits/{sha}": {"files": [{"filename": "a.py"}]} for sha in (D2, D3, D4)},
          "/repos/wx/api/activity": Pages(
              [push_activity(D3, D4, 335, "dev"), push_activity(R2, D2, 161, "ann")],    # D3's push is not listed
              [push_activity("old", R2, -1500, "ann")],                                  # a day before the window
              [push_activity("older", "old", -3000, "ann")])}                            # never read


@pytest.mark.parametrize("graphql", [True, False])
def test_a_direct_commit_names_who_pushed_it_never_its_author(graphql, monkeypatch):
    from mandately.adapters import http as http_mod
    fake = Fake(PUSHED)
    f = github_forge(repos=["wx/api"], token="ghp_x", transport=fake, graphql=graphql)
    pushes = {e.data["sha"]: e.data.get("pushed_by") for e in f.events(SINCE, UNTIL) if e.kind == "push.main"}
    assert pushes == {D1: "ann", D2: "ann", D3: None, D4: "dev"}       # two commits in one push; one GitHub does not list
    assert not any(q.get("page") == "3" for p, q in fake.calls if p == "/repos/wx/api/activity")
    said = []
    monkeypatch.setattr(http_mod, "notify", said.append)
    routes = {k: v for k, v in PUSHED.items() if k != "/repos/wx/api/activity"}
    g = github_forge(repos=["wx/api"], token="ghp_x", transport=Fake(routes), graphql=graphql)
    assert all("pushed_by" not in e.data for e in g.events(SINCE, UNTIL) if e.kind == "push.main")
    assert said == ["wx/api: GitHub did not list who pushed to main (404), so a direct commit names its author only "
                    "and no pusher."]


def test_the_branchs_first_commit_names_who_created_the_branch():
    def activity(q):
        if q.get("activity_type") == "branch_creation":
            return [{**push_activity("0" * 40, D1, 151, "ann"), "activity_type": "branch_creation"}]
        return [push_activity(D1, D2, 161, "dev")]
    routes = {**PUSHED, "/repos/wx/api/commits": [commit(D2, 160, D1), commit(D1, 150, None)],
              f"/repos/wx/api/commits/{D1}/pulls": [], "/repos/wx/api/activity": activity}
    fake = Fake(routes)
    f = github_forge(repos=["wx/api"], token="ghp_x", transport=fake)
    pushes = {e.data["sha"]: e.data.get("pushed_by") for e in f.events(SINCE, UNTIL) if e.kind == "push.main"}
    assert pushes == {D1: "ann", D2: "dev"}
    f2 = Fake(PUSHED)                                       # no first commit in the window: the creation is not read
    list(github_forge(repos=["wx/api"], token="ghp_x", transport=f2).events(SINCE, UNTIL))
    assert [q.get("activity_type") for p, q in f2.calls if p == "/repos/wx/api/activity"] == ["push", "push"]


def test_github_links_an_issue_by_prefix_or_by_shape():
    f, _ = forge(issue_prefix="wx")
    assert f.issue_source("Fix login", "feature/WX-31-x", None) == ("WX-31", "branch")
    assert f.issue_source("Model-12 tuning", "model-12", "") == (None, None)
    f, _ = forge()
    assert f.issue_source("Use UTF-8 everywhere", "x", "Closes OPS-7") == ("OPS-7", "body")
    assert f.issue_source("SHA-256 for exports", "wx-9", None) == (None, None)


# --- a long read survives a dropped connection and a rate limit (STK-2696's dogfood baseline, 2026-11-03) ------------
class Flaky:
    """A transport that fails as told, then answers; it records every call and every sleep."""

    def __init__(self, script):
        self.script, self.calls = list(script), 0

    def __call__(self, method, url, headers, body):
        self.calls += 1
        step = self.script.pop(0)
        if isinstance(step, Exception):
            raise step
        return step


def flaky_client(script, now=1000.0):
    from mandately.adapters import http as http_mod
    t, slept = Flaky(script), []
    c = Client("https://api.github.com", {"Authorization": "Bearer t"}, t, sleep=slept.append, clock=lambda: now)
    return c, t, slept, http_mod


def test_a_dropped_connection_is_retried_on_a_read_and_not_on_a_write():
    from mandately.adapters.http import TransportError
    drop = TransportError("GET", "https://api.github.com/repos/wx/api/commits?page=7", "RemoteDisconnected: closed")
    c, t, slept, _ = flaky_client([drop, drop, (200, {}, b'{"ok": 1}')])
    assert c.get("/repos/wx/api/commits") == {"ok": 1} and t.calls == 3 and slept == [1.0, 2.0]
    c, t, slept, _ = flaky_client([drop] * 5)
    with pytest.raises(TransportError, match=r"^GET api.github.com/repos/wx/api/commits: no answer") as e:
        c.get("/repos/wx/api/commits")
    assert t.calls == 5 and "page=" not in str(e.value)
    c, t, _, _ = flaky_client([drop])
    with pytest.raises(TransportError):
        c.send("POST", "/repos/wx/api/issues/1/comments", {"body": "go"})      # it may have landed: never resent
    assert t.calls == 1


def test_urllib_failures_below_http_become_a_transport_error(monkeypatch):
    import http.client
    from mandately.adapters import http as http_mod

    def drop(req, timeout=None):
        raise http.client.RemoteDisconnected("Remote end closed connection without response")
    monkeypatch.setattr(http_mod._OPENER, "open", drop)
    with pytest.raises(http_mod.TransportError, match="RemoteDisconnected: Remote end closed connection"):
        http_mod.urllib_transport("GET", "https://api.github.com/x?token=no", {}, None)


def test_a_read_waits_for_the_rate_limit_before_it_is_spent_and_says_so(monkeypatch):
    said = []
    c, t, slept, http_mod = flaky_client([(200, {"x-ratelimit-remaining": "999", "x-ratelimit-limit": "5000",
                                                "x-ratelimit-reset": "1600"}, b"[]"),
                                          (200, {"x-ratelimit-remaining": "4999", "x-ratelimit-reset": "5200"}, b"[]")])
    monkeypatch.setattr(http_mod, "notify", said.append)
    c.get("/a")
    c.get("/b")
    assert slept == [601.0] and len(said) == 1                     # reset at 1600, now 1000: wait it out once
    assert said[0].startswith("api.github.com: 999 calls left this hour for this token; waiting until ")


def test_a_read_is_a_guest_on_its_token():
    from mandately.adapters.http import reserve
    assert reserve(5000, "hour") == 1000 and reserve(15000, "hour") == 3000      # the last thousand, or a fifth
    assert reserve(1000, "hour") == 500 and reserve(60, "hour") == 30            # half of a small limit
    assert reserve(30, "minute") == 0 and reserve(None, "hour") == 50


def test_a_read_stops_at_its_budget():
    from mandately.adapters.http import BudgetSpent
    c, t, _, _ = flaky_client([(200, {}, b"[]")] * 3)
    c.budget = 2
    c.get("/a")
    c.get("/b")
    with pytest.raises(BudgetSpent, match="stopped after 2 calls to api.github.com, the most this read said it needed"):
        c.get("/c")
    assert t.calls == 2


def test_each_limit_is_paced_by_its_own_reserve_and_window(monkeypatch):
    said = []
    search = {"x-ratelimit-resource": "search", "x-ratelimit-reset": "1030"}
    c, t, slept, http_mod = flaky_client([(200, {**search, "x-ratelimit-remaining": "29"}, b"{}"),
                                          (200, {**search, "x-ratelimit-remaining": "0"}, b"{}"),
                                          (200, {"x-ratelimit-resource": "graphql", "x-ratelimit-remaining": "40",
                                                 "x-ratelimit-reset": "1500"}, b"{}")])
    monkeypatch.setattr(http_mod, "notify", said.append)
    c.get("/search/issues")                                         # 29 of 30 a minute left: no wait
    assert slept == []
    c.get("/search/issues")                                         # spent: wait the minute out
    c.get("/graphql")
    assert slept == [31.0, 501.0]
    assert said[0].startswith("api.github.com: 0 search calls left this minute for this token; waiting until")
    assert said[1].startswith("api.github.com: 40 graphql calls left this hour")


def test_a_spent_or_secondary_limit_is_waited_out_not_fatal(monkeypatch):
    said = []
    spent = (403, {"x-ratelimit-remaining": "0", "x-ratelimit-reset": "3400"},
             b'{"message": "API rate limit exceeded"}')
    second = (403, {}, b'{"message": "You have exceeded a secondary rate limit."}')
    c, t, slept, http_mod = flaky_client([spent, second, (200, {}, b"[]")])
    monkeypatch.setattr(http_mod, "notify", said.append)
    assert c.get("/repos/wx/api/pulls/1042/commits") == [] and t.calls == 3
    assert slept == [2400.0, 120.0] and len(said) == 2 and "rate limit reached; waiting until" in said[0]


def test_the_cli_says_one_line_and_that_running_again_is_safe(monkeypatch, capsys):
    from mandately import cli
    from mandately.adapters.http import TransportError

    def fails(args):
        raise TransportError("GET", "https://api.github.com/repos/wx/api/commits", "RemoteDisconnected: closed")
    monkeypatch.setitem(cli.COMMANDS, "baseline", fails)
    monkeypatch.setitem(cli.COMMANDS, "report", fails)
    assert cli.main(["baseline"]) == 1
    err = capsys.readouterr().err
    assert err == ("mand baseline: GET api.github.com/repos/wx/api/commits: no answer (RemoteDisconnected: closed). "
                   "It still failed after retrying. Nothing from this run was recorded; running it again is safe.\n")
    assert cli.main(["report"]) == 1 and "running it again" not in capsys.readouterr().err


# --- a token goes only to the host it was issued for (review of 2026-11-03, finding 1) ------------------------------
def test_a_client_sends_nothing_to_another_host():
    fake = Fake({"/repos/wx/api/pulls": [{"n": 1}]},
                {"/repos/wx/api/pulls": {"link": '<https://evil.example/x?page=2>; rel="next"'}})
    c = Client("https://api.github.com", {"Authorization": "Bearer t"}, fake)
    with pytest.raises(ForeignHost, match="https://evil.example is not https://api.github.com"):
        list(c.pages("/repos/wx/api/pulls"))                        # a Link: next to another host
    with pytest.raises(ForeignHost):
        c.send("POST", "https://API.github.com.evil.example/repos", {"a": 1})
    assert [p for p, _ in fake.calls] == ["/repos/wx/api/pulls"]
    assert origin("HTTPS://Board.Example:443/api/") == origin("https://board.example") == "https://board.example"
    assert origin("http://localhost:8080") != origin("http://localhost:8081")


def test_a_redirect_to_another_host_is_not_followed():
    import urllib.request
    from mandately.adapters.http import _SameHostRedirects
    req = urllib.request.Request("https://api.github.com/repos/wx/api", headers={"Authorization": "Bearer t"})
    handler = _SameHostRedirects()
    assert handler.redirect_request(req, None, 302, "Found", {}, "https://evil.example/repos") is None
    same = handler.redirect_request(req, None, 301, "Moved", {}, "https://api.github.com/repositories/7")
    assert same is not None and same.full_url == "https://api.github.com/repositories/7"


def login(tmp_path, server="https://board.example", profile=None):
    d = tmp_path / ".multica" / ("profiles/" + profile if profile else "")
    d.mkdir(parents=True, exist_ok=True)
    (d / "config.json").write_text(json.dumps({"server_url": server, "token": "mul_from_cli"}))


def test_the_rules_cannot_send_the_board_token_to_another_server(tmp_path):
    login(tmp_path)
    ok = multica.MulticaBoard(workspace="wexby", server="https://BOARD.example:443/", env={}, home=tmp_path)
    assert ok.http.origin == "https://board.example"
    with pytest.raises(NotConnected, match="names the board server https://evil.example, but your Multica token is "
                                           "for https://board.example"):
        multica.MulticaBoard(workspace="wexby", server="https://evil.example", env={}, home=tmp_path)
    with pytest.raises(NotConnected, match="token is for https://api.multica.ai"):     # an env token, no server set
        multica.MulticaBoard(workspace="wexby", server="https://board.example", env={"MULTICA_TOKEN": "m"},
                             home=tmp_path)
    paired = multica.MulticaBoard(workspace="wexby", server="https://board.example", home=tmp_path,
                                  env={"MULTICA_TOKEN": "m", "MULTICA_SERVER_URL": "https://board.example"})
    assert paired.http.origin == "https://board.example"
    for bad in ("../../etc", "a/b", ".hidden", "x" * 70):
        with pytest.raises(NotConnected, match="`profile` is a profile's name"):
            multica.MulticaBoard(workspace="wexby", profile=bad, env={}, home=tmp_path)


def test_the_rules_cannot_send_the_github_token_to_another_host(monkeypatch):
    ghe = "https://ghe.example/api/v3"
    with pytest.raises(NotConnected, match="sets `api` to https://ghe.example, but your GitHub token is for "
                                           "https://api.github.com"):
        github_forge(repos=["wx/api"], api=ghe, env={"GITHUB_TOKEN": "t"})
    f = github_forge(repos=["wx/api"], api=ghe, env={"GITHUB_TOKEN": "t", "GITHUB_API_URL": ghe})
    assert f.http.origin == "https://ghe.example"
    asked = []
    monkeypatch.setattr(github, "gh_token", lambda hostname=None: asked.append(hostname) or "from-gh")
    github_forge(repos=["wx/api"], api=ghe, env={})
    github_forge(repos=["wx/api"], env={})
    assert asked == ["ghe.example", None]                          # gh is asked for that host's own token


def test_a_rules_file_cannot_carry_a_token_or_a_setting_the_connection_lacks(tmp_path):
    from mandately.cli import local
    login(tmp_path)
    for key, value in (("token", "ghp_x"), ("env", {"MULTICA_TOKEN": "m"}), ("transport", "x"), ("homepage", "x")):
        with pytest.raises(local.CliError, match=f"`board.{key}` is not a setting of the multica connection "
                                                 r"\(it takes workspace, server"):
            local.build_adapter("board", {"kind": "multica", "workspace": "wexby", key: value})
    with pytest.raises(local.CliError, match="`git.token` is not a setting of the github connection"):
        local.build_adapter("git", {"kind": "github", "repos": ["wx/api"], "token": "ghp_x"})


# --- what the merge check needs to tie a word to a change (review of 2026-11-03, findings 4 and 5) -----------------
def test_github_says_where_the_issue_key_came_from():
    f, _ = forge(issue_prefix="WX")
    assert f.issue_source("WX-3 login", "wx-4-x", "WX-5") == ("WX-3", "title")
    assert f.issue_source("Login", "ann/wx-4-x", "Part of WX-5") == ("WX-4", "branch")
    assert f.issue_source("Login", "feature", "Part of WX-5") == ("WX-5", "body")
    assert f.issue_source("Login", "feature", "") == (None, None)
    opened = next(e for e in f.events(SINCE, UNTIL) if e.kind == "pr.opened")
    assert (opened.data["issue"], opened.data["issue_from"]) == ("WX-12", "branch")
    assert {c["ref"]: (c["issue"], c["issue_from"]) for c in f.open_changes()} == {
        "wx/api#11": ("WX-14", "branch"), "wx/api#12": ("WX-15", "title")}


# Builder's run on RH-1 in STK-2807's second rehearsal, and the branch Multica 0.8.1 gave it
RUN_ID, RUN_BRANCH = "01a1bd87-a3dc-75ec-be99-c9730e5b6dd9", "agent/builder/c9730e5b6dd9"


def runs_board(tasks: dict | None = None) -> tuple[multica.MulticaBoard, Fake]:
    """A board whose agents Builder and claude have runs: Builder's newest on WX-1, from the branch above."""
    tasks = {"a-builder": [{"id": "01a1bd90-0000-7000-8000-000000000001", "issue_id": "id-WX-3"},
                           {"id": RUN_ID, "issue_id": "id-WX-1", "branch_name": RUN_BRANCH}],
             "a-claude": [{"id": "01a1bd91-0000-7000-8000-00000000c1a0", "issue_id": "id-WX-3"}], **(tasks or {})}
    routes = {**multica_routes(), "/api/agents": [*AGENTS, {"id": "a-builder", "name": "Builder"},
                                                  {"id": "a-old", "name": "Builder", "archived_at": at(0)}],
              **{f"/api/agents/{a}/tasks": t for a, t in tasks.items()},
              "/api/issues/id-WX-1": issue("WX-1", 400), "/api/issues/id-WX-3": issue("WX-3", 50)}
    return board(routes)


def test_an_agents_branch_in_multicas_shape_names_its_issue_through_the_boards_runs():
    """STK-3065: Builder's branch was Multica's `agent/builder/<the last 12 of its run id>` and its title named no key,
    so the owner's `go` on RH-1 never reached the merge check. The board's runs name the run's issue."""
    b, fake = runs_board()
    f, _ = forge(issue_prefix="WX")
    assert f.issue_source("Add the login page", RUN_BRANCH, "") == (None, None)          # no board joined: no issue
    f.run_issue = b.run_issue
    assert f.issue_source("Add the login page", RUN_BRANCH, "Part of WX-5") == ("WX-1", "run")
    assert f.issue_source("WX-3 login", RUN_BRANCH, "") == ("WX-3", "title")              # the title still comes first
    assert f.issue_source("Login", "agent/builder/000000000000", "Part of WX-5") == ("WX-5", "body")   # no such run
    assert f.issue_source("Login", "agent/builder/not-a-run-id", "") == (None, None)
    reads = [p for p in fake.paths() if p.endswith("/tasks")]
    assert reads == ["/api/agents/a-builder/tasks", "/api/agents/a-builder/tasks"]    # Builder's only; a hit is kept
    assert all(q.get("limit") == "200" for p, q in fake.calls if p.endswith("/tasks"))
    # an agent whose name reads otherwise in its branch: every agent's runs are read
    b, _ = runs_board()
    assert b.run_issue("lander", "00000000c1a0") == "WX-3"
    # without a prefix, a branch in this shape still names its issue through the run
    f, _ = forge()
    f.run_issue = runs_board()[0].run_issue
    assert f.issue_source("Add the login page", RUN_BRANCH, "") == ("WX-1", "run")


def test_a_board_that_does_not_answer_leaves_the_change_naming_no_issue_for_that_read():
    b, _ = runs_board()
    f, _ = forge(issue_prefix="WX")
    f.run_issue = lambda agent, end: (_ for _ in ()).throw(RuntimeError("GET /api/agents: HTTP 503"))
    assert f.issue_source("Add the login page", RUN_BRANCH, "") == (None, None)
    f.run_issue = b.run_issue
    assert f.issue_source("Add the login page", RUN_BRANCH, "") == ("WX-1", "run")      # a later read finds it


def test_an_open_change_on_an_agents_branch_names_its_issue_for_the_merge_check():
    routes = {**GH, "/repos/wx/api/pulls": lambda q: Pages([pr(11, 330, 320, branch=RUN_BRANCH,
                                                                    title="Add the login page")])}
    f = github_forge(repos=["wx/api"], token="ghp_x", transport=Fake(routes), issue_prefix="WX")
    f.run_issue = runs_board()[0].run_issue
    assert {c["ref"]: (c["issue"], c["issue_from"]) for c in f.open_changes()} == {"wx/api#11": ("WX-1", "run")}


def test_connect_joins_the_boards_runs_to_the_git_connection(monkeypatch):
    from mandately.cli import local
    b, _ = runs_board()
    f, _ = forge(issue_prefix="WX")
    monkeypatch.setattr(local, "build_adapter", lambda section, cfg, extra=None: b if section == "board" else f)
    board_, forge_ = local.connect({"board": {"kind": "multica"}, "git": {"kind": "github"}})
    assert forge_.run_issue == b.run_issue
    assert forge_.issue_source("Add the login page", RUN_BRANCH, "") == ("WX-1", "run")


def test_github_ties_a_review_to_its_commit_and_sees_a_dismissal_when_it_happens():
    old, h7 = "a" * 40, f"{7:0>40}"
    routes = {**GH,
              "/repos/wx/api/pulls/7/reviews": [
                  {"id": 41, "user": {"login": "ann", "type": "User"}, "state": "APPROVED", "submitted_at": at(250),
                   "commit_id": h7},
                  {"id": 43, "user": {"login": "lee", "type": "User"}, "state": "DISMISSED", "submitted_at": at(100),
                   "commit_id": old}],
              "/repos/wx/api/issues/7/events": [
                  {"event": "labeled", "created_at": at(110)},
                  {"event": "review_dismissed", "created_at": at(260), "actor": {"login": "ann", "type": "User"},
                   "dismissed_review": {"review_id": 43, "state": "approved"}}],
              "/repos/wx/api/issues/comments": [
                  {"id": 31, "user": {"login": "ann", "type": "User"}, "body": "go", "created_at": at(200),
                   "updated_at": at(240), "html_url": "https://github.com/wx/api/pull/7#issuecomment-31"}]}
    f = github_forge(repos=["wx/api"], token="ghp_x", transport=Fake(routes), issue_prefix="WX")
    evs = list(f.events(SINCE, UNTIL))
    reviews = [(e.id, e.at, e.actor.id, e.data["state"], e.data["commit_id"]) for e in evs if e.kind == "pr.review"]
    assert reviews == [
        ("github:wx/api#7:review:43", T0 + timedelta(minutes=100), "lee", "dismissed", old),
        ("github:wx/api#7:review:41", T0 + timedelta(minutes=250), "ann", "approved", h7),
        ("github:wx/api#7:review:43:dismissed", T0 + timedelta(minutes=260), "ann", "dismissed", old)]
    merged = next(e for e in evs if e.kind == "pr.merged")
    assert merged.data["head"] == h7 and merged.data["sha"] == M7
    assert next(e for e in evs if e.kind == "pr.comment").data["edited"] is True
    assert check_forge(f, SINCE, UNTIL) == []


@pytest.mark.parametrize("graphql", [True, False])
def test_a_lagging_pull_request_is_read_and_a_comment_the_listing_never_reached_is_not_dropped(graphql, monkeypatch):
    """mandately#416 on 2026-11-19: GitHub listed it behind pull requests changed before the window, paging stopped at
    the first of those, and the owner's `go` on it, fetched with the window's comments, was dropped."""
    monkeypatch.setattr(github, "PR_PAGE", 3)
    monkeypatch.setattr(github, "REST_PAGE", 3, raising=False)
    go = {"id": 61, "user": {"login": "ann", "type": "User"}, "body": "go", "created_at": at(210),
          "html_url": "https://github.com/wx/api/pull/20#issuecomment-61"}
    routes = {**GH, "/repos/wx/api/issues/comments": [go],
              "/repos/wx/api/pulls": lambda q: Pages(
                  [pr(7, 300, 60, merged=300, branch="wx-12-login"), pr(5, -10, -900, merged=-10),
                   pr(16, 200, 100)],                                       # #16 changed in the window, listed late
                  [pr(20, -30, -990)]),                                     # never listed: its page is not read
              "/repos/wx/api/pulls/20": pr(20, -30, -990),
              **{f"/repos/wx/api/pulls/{n}/{part}": [] for n in (16, 20) for part in ("reviews", "files", "commits")}}
    fake = Fake(routes)
    f = github_forge(repos=["wx/api"], token="ghp_x", transport=fake, graphql=graphql)
    evs = list(f.events(SINCE, UNTIL))
    assert ("wx/api#16", "pr.opened") in {(e.ref, e.kind) for e in evs}
    assert [(e.ref, e.data["text"]) for e in evs if e.kind == "pr.comment"] == [("wx/api#20", "go")]
    assert ("/repos/wx/api/pulls", {"state": "all", "sort": "updated", "direction": "desc", "per_page": "3",
                                    "page": "2"}) not in fake.calls       # paging stopped after the page with #5
    said: list[str] = []                         # a pull request GitHub no longer has: skipped, said once
    monkeypatch.setattr(github, "http_notify", said.append)
    monkeypatch.setattr(github, "_GONE", set())
    gone = Fake({**routes, "/repos/wx/api/issues/comments": [{**go, "html_url": go["html_url"].replace("/20#", "/21#")}]})
    for _ in range(2):
        g = github_forge(repos=["wx/api"], token="ghp_x", transport=gone, graphql=graphql)
        assert ("wx/api#16", "pr.opened") in {(e.ref, e.kind) for e in g.events(SINCE, UNTIL)}
    assert said == ["wx/api: a comment names pull request #21, which GitHub no longer has (deleted or moved), so its "
                    "comments are not read."]


def test_a_live_read_reports_each_open_heads_when_it_first_sees_it_and_a_replay_none():
    now = T0 + timedelta(minutes=400)
    f = github_forge(repos=["wx/api"], token="ghp_x", transport=Fake(GH), issue_prefix="WX", clock=lambda: now)
    heads = [(e.ref, e.at, e.id, e.actor.type, e.data["sha"], e.data["dated"])
             for e in f.events(SINCE, now) if e.kind == "pr.head"]
    assert heads == [("wx/api#11", now - timedelta(microseconds=1), f"github:wx/api#11:head:{H11}", "bot", H11, "seen"),
                     ("wx/api#12", now - timedelta(microseconds=1), f"github:wx/api#12:head:{12:0>40}", "bot",
                      f"{12:0>40}", "seen")]                      # #13 is into another branch; no events: when seen
    assert not [e for e in f.events(SINCE, now - timedelta(hours=1)) if e.kind == "pr.head"]   # history: none
    assert check_forge(f, SINCE, UNTIL) == []                     # a split window reports each head once


def push_event(branch: str, sha: str, minutes: float) -> dict:
    return {"id": f"{branch}-{minutes}", "type": "PushEvent", "created_at": at(minutes),
            "payload": {"ref": f"refs/heads/{branch}", "head": sha, "before": "0" * 40}}


def test_a_live_read_dates_each_head_by_its_branchs_latest_push_and_else_when_it_sees_it():
    now = T0 + timedelta(minutes=400)
    routes = {**GH, "/repos/wx/api/events": [                      # newest first, as GitHub lists them
        push_event("wx-14-search", H11, 390), {"id": "w", "type": "WatchEvent", "created_at": at(380)},
        push_event("wx-14-search", f"{9:0>40}", 360), push_event("wx-14-search", H11, 340),
        push_event("other", f"{12:0>40}", 395)]}                  # #12's commit, pushed to another branch only
    f = github_forge(repos=["wx/api"], token="ghp_x", transport=Fake(routes), issue_prefix="WX",
                     clock=lambda: now)
    heads = [(e.ref, e.at, e.id, e.data["dated"]) for e in f.events(SINCE, now) if e.kind == "pr.head"]
    assert heads == [("wx/api#11", T0 + timedelta(minutes=390), f"github:wx/api#11:head:{H11}:{at(390)}", "pushed"),
                     ("wx/api#12", now - timedelta(microseconds=1), f"github:wx/api#12:head:{12:0>40}", "seen")]
    assert check_forge(f, SINCE, UNTIL) == []


def test_a_head_whose_branchs_latest_push_is_another_commit_or_a_forks_is_dated_when_seen():
    now = T0 + timedelta(minutes=400)
    fork = {**pr(14, 350, 350, branch="wx-14-search"), "head": {"ref": "wx-14-search", "sha": f"{14:0>40}",
                                                                "repo": {"id": 202, "full_name": "someone/api"}}}
    routes = {**GH, "/repos/wx/api/pulls": lambda q: Pages([pr(11, 330, 320, branch="wx-14-search"), fork])
              if q.get("state") == "open" else GH["/repos/wx/api/pulls"](q),
              "/repos/wx/api/pulls/14/files": [], "/repos/wx/api/pulls/14/commits": [],
              "/repos/wx/api/events": [push_event("wx-14-search", f"{14:0>40}", 390),   # the branch's latest: not #11's
                                       push_event("wx-14-search", H11, 340)]}
    f = github_forge(repos=["wx/api"], token="ghp_x", transport=Fake(routes), issue_prefix="WX",
                     clock=lambda: now)
    heads = {e.ref: (e.at, e.data["dated"]) for e in f.events(SINCE, now) if e.kind == "pr.head"}
    assert heads == {"wx/api#11": (now - timedelta(microseconds=1), "seen"),
                     "wx/api#14": (now - timedelta(microseconds=1), "seen")}    # its push to the base repo is not its


def test_a_head_is_the_repositorys_own_by_id_not_by_name_and_a_deleted_forks_is_not():
    now = T0 + timedelta(minutes=400)
    cased = {**pr(11, 330, 320, branch="wx-11"), "head": {"ref": "wx-11", "sha": H11,
                                                          "repo": {"id": 101, "full_name": "WX/Api"}}}
    renamed = {**pr(12, 330, 320, branch="wx-12"), "head": {"ref": "wx-12", "sha": f"{12:0>40}",
                                                            "repo": {"id": 101, "full_name": "wx/api-old"}}}
    gone = {**pr(14, 350, 350, branch="wx-14"), "head": {"ref": "wx-14", "sha": f"{14:0>40}", "repo": None}}
    routes = {**GH, "/repos/wx/api/pulls": lambda q: Pages([cased, renamed, gone])
              if q.get("state") == "open" else GH["/repos/wx/api/pulls"](q),
              "/repos/wx/api/pulls/14/files": [], "/repos/wx/api/pulls/14/commits": [],
              "/repos/wx/api/events": [push_event("wx-14", f"{14:0>40}", 395), push_event("wx-12", f"{12:0>40}", 392),
                                       push_event("wx-11", H11, 390)]}
    f = github_forge(repos=["wx/api"], token="ghp_x", transport=Fake(routes), issue_prefix="WX",
                     clock=lambda: now)
    heads = {e.ref: (e.at, e.data["dated"]) for e in f.events(SINCE, now) if e.kind == "pr.head"}
    assert heads == {"wx/api#11": (T0 + timedelta(minutes=390), "pushed"),     # the case differs, the id does not
                     "wx/api#12": (T0 + timedelta(minutes=392), "pushed"),     # renamed: the same id
                     "wx/api#14": (now - timedelta(microseconds=1), "seen")}    # a deleted fork: a fork's


def test_multica_keys_agents_by_id_members_by_email_and_marks_edited_comments():
    routes = {**multica_routes(),
              f"/api/workspaces/{WS}/members": [*MEMBERS, {"user_id": "u-noemail", "name": "Ann"}],
              "/api/agents": [*AGENTS, {"id": "a-fake", "name": "ann@wexby.example"}],
              "/api/issues/WX-1/timeline": [
                  entry("e1", 60, "member", "u-ann", "created"),
                  {**entry("e2", 90, "agent", "a-fake", content="go"), "revision": 1, "updated_at": at(90)},
                  {**entry("e3", 95, "member", "u-noemail", content="release"), "revision": 2,
                   "updated_at": at(97)}]}
    b, _ = board(routes)
    comments = [e for e in b.events(SINCE, UNTIL) if e.kind == "issue.comment"]
    assert [(e.actor.id, e.actor.name, e.actor.type, e.data["edited"]) for e in comments] == [
        ("multica-agent:a-fake", "ann@wexby.example", "agent", False),     # named after Ann, never Ann
        ("multica-member:u-noemail", "Ann", "person", True)]                # a display name is never an id


def test_github_needs_repos_and_a_token():
    with pytest.raises(NotConnected, match="owner/name"):
        github_forge(repos=["just-a-name"], token="x")
    with pytest.raises(NotConnected, match="GITHUB_TOKEN"):
        github_forge(repos=["wx/api"], env={}, transport=Fake({}))


def test_github_conforms():
    f, _ = forge(issue_prefix="WX")
    assert check_forge(f, SINCE, UNTIL) == []


# --- the conformance checks themselves -------------------------------------------------------------------------------
def test_conformance_names_what_a_broken_board_gets_wrong():
    class Broken(FakeBoard):
        name = "broken"

        def events(self, since, until=None):
            return [Event("board", "issue.status", until + timedelta(hours=1), "X-1", Actor("a", "A"), {"to": "x"}),
                    Event("board", "issue.comment", since, "X-1", Actor("a", "A"), {"text": "hi"}, id="c1")]

        def people(self):
            return []

        def comment(self, ref, text, mention=()):
            return None
    Broken.writes = False
    problems = check_board(Broken(), SINCE, UNTIL)
    assert any("outside" in p for p in problems) and any("lacks from" in p for p in problems)
    assert any("no source id" in p for p in problems) and any("oldest first" in p for p in problems)
    assert any("history" in p for p in problems)
    assert not any("wrote while writes are off" in p for p in problems)     # the contract refuses for it (STK-3622)

    class Beside:               # a board written beside the contract, not subclassing it: conformance still names it
        name, writes = "beside", False

        def comment(self, ref, text, mention=()):
            return None
    from mandately.adapters.conformance import _writes_off
    assert _writes_off(Beside(), lambda: Beside().comment("X-1", "text"), "comment") == [
        "comment() wrote while writes are off; it must raise WritesOff until `writes: true`"]


def test_conformance_holds_a_board_that_offers_its_queue_to_the_cancel_and_the_restart():
    class Queue(FakeBoard):
        name, writes, capabilities = "queue", False, frozenset({"runs"})

        def queued_runs(self, running=False):
            return [{"id": "r-1", "status": "queued"}]

        def cancel_run(self, ref, run_id):
            return None                 # writes with writes off: the board contract refuses for it (STK-3622)

        rerun = None                    # not the shared fake's: this board lacks it
    from mandately.adapters.conformance import _contract, _queued_runs, _writes
    assert _queued_runs(Queue()) == ["queued_runs() lacks 'ref' on a run", "queued_runs() lacks 'agent' on a run"]
    with pytest.raises(WritesOff):
        Queue().cancel_run("X-1", "r-1")
    assert not any(p.startswith("cancel_run()") for p in _writes(Queue(), "runs"))
    assert _contract(Queue()) == ["declares the capability 'runs' but lacks rerun()"]
    assert check_board(Queue(), SINCE, UNTIL) == ["declares the capability 'runs' but lacks rerun()"]



# --- approvals sources (STK-2978) -------------------------------------------------------------------------------------
class Desk:
    """A stand-in for an approvals service: the calls put to it, and a person answering them."""

    def __init__(self):
        self.calls: dict[str, Answer] = {}
        self.asked = 0

    def respond(self, call, approved, comment, option):
        a = self.calls[call]
        self.calls[call] = Answer(a.call, a.digest, approved, a.requested_at, a.requested_at + timedelta(minutes=5),
                                  comment, option, "ann@example.org")


class DeskApprovals:
    name = "desk"

    def __init__(self, desk: Desk, writes: bool):
        self.desk, self.writes = desk, writes

    def request(self, call: ToolCall) -> Answer:
        if not self.writes:
            raise WritesOff(self.name, "approvals")
        held = self.desk.calls.get(call.call)
        if held is not None:
            if held.digest != call.digest:
                raise ValueError(f"{call.call} was asked for other arguments")
            return held
        self.desk.asked += 1
        self.desk.calls[call.call] = Answer(call.call, call.digest, requested_at=T0)
        return self.desk.calls[call.call]

    def answer(self, call: str) -> Answer | None:
        return self.desk.calls.get(call)


def test_an_approvals_source_in_humanlayers_shape_conforms():
    desk = Desk()
    assert check_approvals(lambda writes: DeskApprovals(desk, writes), desk.respond) == []
    assert desk.asked == 2


def test_conformance_names_what_a_broken_approvals_source_gets_wrong():
    class Broken(DeskApprovals):
        def request(self, call):        # writes while off, asks again each time, takes any arguments, says yes
            self.desk.calls[call.call] = Answer(call.call, call.digest, True, datetime.now(timezone.utc))
            return self.desk.calls[call.call]

    desk = Desk()
    problems = check_approvals(lambda writes: Broken(desk, writes), desk.respond)
    for words in ("request() wrote while writes are off", "an answer nobody gave", "no answer is never a yes",
                  "ask nobody twice", "one id is one call"):
        assert any(words in p for p in problems), (words, problems)


def test_only_a_yes_for_the_exact_call_allows_it():
    call = ToolCall("run-1", "c-1", "send_invoice", {"to": "ann@example.org", "amount": 120})
    same = ToolCall("run-2", "c-1", "send_invoice", {"amount": 120, "to": "ann@example.org"})
    assert call.digest == same.digest                                    # the order of the arguments is not the call
    yes = Answer("c-1", call.digest, True, T0, T0, None, None, "ann")
    assert allows(yes, call) and allows(yes, same)
    assert not allows(None, call) and not allows(Answer("c-1", call.digest, None, T0), call)
    assert not allows(Answer("c-1", call.digest, False, T0, T0, "No.", None, "ann"), call)
    assert not allows(yes, ToolCall("run-1", "c-1", "send_invoice", {"to": "ann@example.org", "amount": 12000}))
    assert not allows(yes, ToolCall("run-1", "c-2", "send_invoice", call.kwargs))


# --- the core never imports a vendor ---------------------------------------------------------------------------------
def test_the_core_imports_no_vendor_and_no_adapter_internals():
    allowed_third_party = {"yaml"}
    for path in sorted([*(SRC / "core").glob("*.py"), *(SRC / "evidence").glob("*.py")]):
        for node in ast.walk(ast.parse(path.read_text())):
            names = [a.name for a in node.names] if isinstance(node, ast.Import) else \
                [node.module] if isinstance(node, ast.ImportFrom) and node.module and node.level == 0 else []
            for name in names:
                top = name.split(".")[0]
                if top == "mandately":
                    assert name.startswith(("mandately.core", "mandately.evidence")) or \
                        name == "mandately.adapters.base", \
                        f"{path.name} imports {name}: the core knows adapters by contract only (adapters/base.py)"
                else:
                    assert top in sys.stdlib_module_names or top in allowed_third_party or top == "__future__", \
                        f"{path.name} imports {name}: the core imports no vendor"


def test_an_agent_session_under_a_persons_login_is_the_agents_act_not_the_persons():
    routes = dict(GH)
    routes["/repos/wx/api/commits"] = [commit(M7, 300, D1),
                                       commit(D1, 150, R2, message="Fix\n\nCo-Authored" + "-By: Claude <x@y>"),
                                       commit(R2, 20, "old", login=None)]
    f = github_forge(repos=["wx/api"], token="ghp_x", transport=Fake(routes), issue_prefix="WX")
    push = next(e for e in f.events(SINCE, UNTIL) if e.kind == "push.main")
    assert (push.actor.id, push.actor.type, push.data["author_type"]) == ("dev", "agent", "agent")


def test_the_agent_markers_are_one_list_a_team_can_extend():
    f, _ = forge()
    assert f.agent_markers == github.AGENT_MARKERS
    line = "Fix\n\nCo-Authored" + "-By: "
    assert f.trailer.search(line + "Claude <x@y>") and not f.trailer.search(line + "Ann <ann@wexby.example>")
    f, _ = forge(agent_markers=[*github.AGENT_MARKERS, "windsurf"])
    assert f.trailer.search(line + "Windsurf <bot@x>")
    f, _ = forge(agent_markers=[])
    assert not f.trailer.search(line + "Claude <x@y>")


# --- writes, for the rules-on week -----------------------------------------------------------------------------------
def test_the_client_retries_a_write_only_where_a_retry_cannot_post_it_twice():
    seen: list = []

    def transport(answers):
        def t(method, url, headers, body):
            seen.append((method, headers.get("Content-Type"), json.loads(body)))
            return answers.pop(0)
        return t
    c = Client("https://h", {}, transport([(502, {}, b""), (201, {}, b'{"id": 1}')]), sleep=lambda s: None)
    with pytest.raises(HttpError):
        c.send("POST", "/comments", {"content": "ask"})          # the server may have posted it: not retried
    assert seen == [("POST", "application/json", {"content": "ask"})]
    c = Client("https://h", {}, transport([(429, {}, b""), (201, {}, b'{"id": 2}')]), sleep=lambda s: None)
    assert c.send("POST", "/comments", {"content": "ask"}) == {"id": 2}      # turned away unread: retried
    c = Client("https://h", {}, transport([(502, {}, b""), (201, {}, b"{}")]), sleep=lambda s: None)
    assert c.send("POST", "/statuses/x", {"state": "pending"}, idempotent=True) == {}


def test_neither_connection_writes_until_a_person_turns_writes_on():
    b, bf = board()
    f, ff = forge()
    with pytest.raises(WritesOff, match="writes: true.*board"):
        b.comment("WX-1", "ASK (go): ...")
    with pytest.raises(WritesOff, match="writes: true.*git"):
        f.check("wx/api", H11, "pending", "ASK (go): ...")
    with pytest.raises(WritesOff):
        f.comment("wx/api#12", "ASK (go): ...")
    assert bf.sent == [] and ff.sent == []
    assert not isinstance(WritesOff("x", "y"), NotImplementedError)     # the runner tells "off" from "cannot write"
    with pytest.raises(NotConnected, match="true or false"):
        board(writes="yes")
    with pytest.raises(NotConnected, match="true or false"):
        forge(writes="yes")


def test_multica_posts_an_ask_that_notifies_people_and_starts_no_agent():
    b, fake = board(writes=True, routes={**multica_routes(), ("POST", "/api/issues/WX-1/comments"): {"id": "c-9"}})
    text = "ASK (go): Start WX-1 waits for a `release`."
    assert b.comment("WX-1", text, mention=["ann@wexby.example", "claude", "zed", "ann@wexby.example"]) == "c-9"
    (method, path, q, body), = fake.sent
    assert (method, path, q) == ("POST", "/api/issues/WX-1/comments", {"workspace_id": WS})
    assert body["content"] == f"[@Ann](mention://member/u-ann) @claude @zed\n\n{text}"   # an agent is not woken
    assert body["suppress_agent_ids"] == ["a-claude"]
    b.comment("WX-1", text)
    assert fake.sent[-1][3]["content"] == text
    with pytest.raises(ValueError):
        b.comment("WX-1", "  ")


def test_multica_signs_what_the_watch_posts_once_a_signature_is_set_and_nothing_else():
    """STK-3326: the control plane ended every post "- posted by the control plane"; the watch sets the rule's line on
    its connection, and every Mandately post on the board (comment, reply, wake, comment_files) ends with it. A
    connection that was given none (a tool's, a person's session) posts the text as it is."""
    routes = {**multica_routes(), ("POST", "/api/issues/WX-1/comments"): {"id": "c-9"}}
    b, fake = board(writes=True, routes=routes)
    b.signature = "Posted by Mandately."
    b.comment("WX-1", "Landed: wx/api#7.", mention=["ann@wexby.example"])
    b.reply("WX-1", "multica:c-1", "This comment decided nothing.")
    b.wake("WX-1", "multica-agent:a-claude", "Review wx/api#21.")
    got = [body["content"] for *_, body in fake.sent]
    assert got == ["[@Ann](mention://member/u-ann)\n\nLanded: wx/api#7.\n\nPosted by Mandately.",
                   "This comment decided nothing.\n\nPosted by Mandately.",
                   "[@claude](mention://agent/a-claude)\n\nReview wx/api#21.\n\nPosted by Mandately."]
    b.signature = None
    b.comment("WX-1", "text")
    assert fake.sent[-1][3]["content"] == "text"


def test_multica_links_its_own_issue_keys_by_the_workspace_it_is_connected_to():
    b, _ = board()
    assert b.link("WX-7") == "[WX-7](/wexby/issues/WX-7)"          # the workspace slug is read, never typed in
    assert b.link("SHA-256") == "SHA-256" and b.link("not a key") == "not a key"     # no issue of this board


def test_multica_files_an_issue_in_the_status_it_is_given_and_refuses_one_the_board_lacks():
    b, fake = board(writes=True)
    fake.routes[("POST", "/api/issues")] = {"id": "id-WX-40", "identifier": "WX-40"}
    b.file_issue("WX-1 ask: x", "Waits on: Ann.", status="qa")
    assert fake.sent[0][3]["status"] == "qa"
    b.file_issue("WX-1 ask: y", "d")
    assert fake.sent[-1][3]["status"] == "todo"                    # as before when none is named
    with pytest.raises(ValueError, match="no status `backlog`"):
        b.file_issue("WX-1 ask: z", "d", status="backlog")
    assert len([m for m, p, *_ in fake.sent if (m, p) == ("POST", "/api/issues")]) == 2


def test_multica_replies_under_the_comment_that_started_the_run_it_posts_from():
    """STK-3019: Multica 0.8.1 refuses a run a comment started a top-level comment (HTTP 409, "set parent_id ... to
    the triggering comment"), so Builder's ask and note failed in the rehearsal. 0.6.2 takes either."""
    runs = [{"id": "t-7", "agent_id": "a-claude", "trigger_comment_id": "c-1"}, {"id": "t-8", "agent_id": "a-claude"}]
    routes = {**multica_routes(), "/api/issues/WX-1/task-runs": runs, ("POST", "/api/issues/WX-1/comments"): {"id": "c-9"}}
    b, fake = board(routes, writes=True, env={"MULTICA_TASK_ID": "t-7"})
    b.comment("WX-1", "ASK (go): ...")
    b.wake("WX-1", "multica-agent:a-claude", "Review wx/api#21.")
    assert [body.get("parent_id") for m, _, _, body in fake.sent] == ["c-1", "c-1"]
    for env in ({"MULTICA_TASK_ID": "t-8"}, {"MULTICA_TASK_ID": "t-other"}, {}):    # an assignment's run, another
        b, fake = board(routes, writes=True, env=env)                               # issue's, a person's session
        b.comment("WX-1", "ASK (go): ...")
        assert "parent_id" not in fake.sent[-1][3]
    assert "/api/issues/WX-1/task-runs" not in fake.paths()                          # a session reads no run
    b, fake = board({**multica_routes(), ("POST", "/api/issues/WX-1/comments"): {"id": "c-9"}}, writes=True,
                    env={"MULTICA_TASK_ID": "t-7"})
    assert b.comment("WX-1", "ASK (go): ...") == "c-9" and "parent_id" not in fake.sent[-1][3]   # no runs to read


def test_multica_attaches_files_to_a_comment_as_its_own_cli_does():
    """STK-3459: the Minter's verdict carries its frames and the files its check left, where a person sees them. The
    shapes are the ones Multica's own `issue comment add --attachment` sends (read from it against a local listener
    on 13 November 2026): each file as a form to /api/upload-file (`file`, and `issue_id`, the issue's own id), then
    the comment with `attachment_ids`. Before, this board took no files: STK-3195's three verdicts that day each said
    "This board takes no attached files, so they stay on the box until its next check"."""
    routes = {**multica_routes(), "/api/issues/WX-1": {"id": "i-uuid-1", "identifier": "WX-1"},
              ("POST", "/api/issues/WX-1/comments"): {"id": "c-9"}}
    b, fake = board(routes, writes=True)
    files = {"check/summary.txt": b"3 of 3 passed\n", "shots/01-390.png": b"\x89PNG\r\n\x1a\n frame"}
    assert b.comment_files("WX-1", "Verified on box: pass (exit 0)", files) == "c-9"
    assert [(path, q["workspace_id"]) for path, q, _ in fake.uploads] == [("/api/upload-file", "0b8e0000-0000-4000-8000-000000000001")] * 2
    first, second = (form for _, _, form in fake.uploads)
    assert b'name="file"; filename="check-summary.txt"\r\nContent-Type: application/octet-stream\r\n\r\n3 of 3 passed\n\r\n' in first
    assert b'name="issue_id"\r\n\r\ni-uuid-1\r\n' in first and first.rstrip().endswith(b"--")
    assert b'filename="shots-01-390.png"' in second and b"\x89PNG\r\n\x1a\n frame" in second
    (method, path, q, body), = fake.sent
    assert (method, path, body) == ("POST", "/api/issues/WX-1/comments", {
        "content": "Verified on box: pass (exit 0)", "attachment_ids": ["att-1", "att-2"],
        "suppress_agent_ids": ["a-claude"]})
    with pytest.raises(WritesOff):
        board(routes)[0].comment_files("WX-1", "text", files)


def test_an_upload_the_board_refuses_posts_no_comment_so_a_retry_posts_one():
    """The Minter keeps a verdict the board did not take and posts it again on a later pass (core.minter `_repost`):
    a refused file must leave no comment behind, or the retry would post the verdict twice."""
    routes = {**multica_routes(), "/api/issues/WX-1": {"id": "i-uuid-1"},
              ("POST", "/api/upload-file"): lambda n: 413 if n == 2 else {"id": f"att-{n}"}}
    b, fake = board(routes, writes=True)
    with pytest.raises(HttpError):
        b.comment_files("WX-1", "Verified on box: pass", {"a.txt": b"a", "big.png": b"x" * 10})
    assert fake.sent == [] and len(fake.uploads) == 2
    for answer in ({"filename": "a.txt"}, []):               # an answer with no id is no attachment
        b, fake = board({**routes, ("POST", "/api/upload-file"): answer}, writes=True)
        with pytest.raises(ValueError, match="gave no id for it"):
            b.comment_files("WX-1", "text", {"a.txt": b"a"})
        assert fake.sent == []
    b, fake = board(multica_routes(), writes=True)           # an issue the board gives no id for
    with pytest.raises((ValueError, HttpError)):
        b.comment_files("WX-404", "text", {"a.txt": b"a"})


def test_multica_gives_the_images_of_the_latest_comment_with_images_before_a_time():
    """STK-4019: the frames a visual change's look saw go on its train's issue. The shapes are those `multica issue
    comment list --output json` printed on 22 November 2026: each comment with its `attachments` (id, filename,
    content_type, size_bytes), each file at /api/attachments/<id>/download. The latest comment with images before the
    time counts; a file over the cap or no image is left out, and one the download refuses is None."""
    def att(i, name, kind="image/png", size=100):
        return {"id": f"att-{i}", "filename": name, "content_type": kind, "size_bytes": size}
    routes = {**multica_routes(), "/api/issues/WX-1/comments": [
        {"id": "c-1", "created_at": at(10), "attachments": [att(1, "old.png")]},
        {"id": "c-2", "created_at": at(20), "attachments": [att(2, "a.png"), att(3, "big.png", size=5000),
                                                             att(4, "log.txt", "text/plain"), att(5, "gone.png"),
                                                             att(6, "b.png", size=5)]},
        {"id": "c-3", "created_at": at(30), "attachments": []},
        {"id": "c-4", "created_at": at(40), "attachments": [att(7, "after.png")]}],
        "/api/attachments/att-2/download": "frame a", "/api/attachments/att-6/download": "frame b"}
    b, fake = board(routes)
    before = T0 + timedelta(minutes=35)
    assert b.comment_images("WX-1", before, 20, 1000) == (T0 + timedelta(minutes=20), {
        "a.png": b'"frame a"', "gone.png": None, "b.png": b'"frame b"'})
    assert ("/api/attachments/att-3/download", {"workspace_id": WS}) not in fake.calls     # over the cap: unread
    assert b.comment_images("WX-1", before, 1, 1000)[1] == {"a.png": b'"frame a"'}
    assert b.comment_images("WX-1", before, 20, 8)[1] == {"b.png": None}       # larger than it said it was
    assert b.comment_images("WX-1", T0 + timedelta(minutes=5), 20, 1000) is None
    assert b.comment_images("WX-404", before, 20, 1000) is None


def test_multica_replies_under_a_comment_it_emitted_and_wakes_nobody():
    """STK-3317: the near-miss reply goes under the person's comment, by the id `events` gave it."""
    b, fake = board(writes=True, routes={**multica_routes(), ("POST", "/api/issues/WX-1/comments"): {"id": "c-9"}})
    assert b.reply("WX-1", "multica:c-1", "This comment decided nothing.") == "c-9"
    (method, path, q, body), = fake.sent
    assert (method, path, body) == ("POST", "/api/issues/WX-1/comments", {
        "content": "This comment decided nothing.", "parent_id": "c-1", "suppress_agent_ids": ["a-claude"]})
    for to in ("ui:abc", "multica:", "c-1"):
        with pytest.raises(ValueError):
            b.reply("WX-1", to, "text")
    with pytest.raises(WritesOff):
        board()[0].reply("WX-1", "multica:c-1", "text")


def test_a_failed_read_of_the_runs_leaves_the_post_top_level_and_the_post_reports_its_own_409():
    """STK-3019 review: where a comment goes is a side read; a 403, a 5xx or no answer from the task runs must not stop
    the ask or the wake it only places. The post then goes top-level, as before, and a 409 from it is its own."""
    routes = {**multica_routes(), ("POST", "/api/issues/WX-1/comments"): {"id": "c-9"}}

    for status in (403, 503, None):
        b, fake = board(routes, writes=True, env={"MULTICA_TASK_ID": "t-7"})
        b.http.sleep = lambda s: None                       # a retry after a 5xx waits for nothing here
        answer = fake.__call__

        def refuse(method, url, headers, body, status=status, answer=answer):
            if urllib.parse.urlsplit(url).path == "/api/issues/WX-1/task-runs":
                if status is None:
                    raise TransportError(method, url, "connection refused")
                return status, {}, b'{"message": "no"}'
            return answer(method, url, headers, body)
        b.http.transport = refuse
        assert b.comment("WX-1", "ASK (go): ...") == "c-9"
        assert b.wake("WX-1", "multica-agent:a-claude", "Review wx/api#21.") == "c-9"
        assert [body.get("parent_id") for *_, body in fake.sent] == [None, None]

    b, fake = board(routes, writes=True, env={"MULTICA_TASK_ID": "t-7"})
    answer = fake.__call__

    def conflict(method, url, headers, body):
        if method == "POST":
            return 409, {}, b'{"error": "set parent_id to the triggering comment"}'
        return answer(method, url, headers, body)
    b.http.transport = conflict
    with pytest.raises(HttpError) as e:
        b.comment("WX-1", "ASK (go): ...")
    assert e.value.status == 409


def test_github_posts_the_merge_check_on_the_head_commit():
    f, fake = forge(writes=True)
    f.check("wx/api", H11, "pending", "ASK (go): Merging wx/api#11 waits for a `go`.\nClass C changes merge on a go.")
    (method, path, q, body), = fake.sent
    assert (method, path) == ("POST", f"/repos/wx/api/statuses/{H11}")
    assert body == {"state": "pending", "context": "mandately/merge-check",
                    "description": "ASK (go): Merging wx/api#11 waits for a go."}
    f.check("wx/api", H11, "success", "x" * 200)
    assert fake.sent[-1][3]["description"] == "x" * 139 + "\u2026"
    for repo, sha, verdict in [("wx/web", H11, "success"), ("wx/api", "11", "success"), ("wx/api", H11, "proceed")]:
        with pytest.raises(ValueError):
            f.check(repo, sha, verdict, "s")
    g, gf = forge(writes=True, check_context="policy")
    g.check("wx/api", H11, "failure", "Refused.")
    assert gf.sent[-1][3]["context"] == "policy" and gf.sent[-1][3]["state"] == "failure"


def test_github_posts_an_ask_on_a_pull_request_that_names_no_issue():
    f, fake = forge(writes=True)
    assert f.comment("wx/api#12", "ASK (go): ...", mention=["ann", "@bob", "dependabot[bot]"]) == "901"
    method, path, q, body = fake.sent[-1]
    assert (method, path) == ("POST", "/repos/wx/api/issues/12/comments")
    assert body == {"body": "@ann @bob dependabot[bot]\n\nASK (go): ..."}
    for ref in ("wx/web#1", "WX-12", "wx/api#x"):
        with pytest.raises(ValueError):
            f.comment(ref, "ASK")


def test_github_lists_the_open_changes_the_merge_check_is_for():
    f, fake = forge(issue_prefix="WX")
    changes = f.open_changes()
    assert [c["ref"] for c in changes] == ["wx/api#11", "wx/api#12"]          # not #13: another base branch
    c11, c12 = changes
    assert c11["sha"] == H11 and c11["paths"] == ["src/search.py"] and c11["issue"] == "WX-14"
    assert c11["author"] == Actor("dev", "dev", "agent") and c11["author_type"] == "agent"
    assert c12["author"] == Actor("ann", "ann", "person") and c12["issue"] == "WX-15" and c12["paths"] == ["docs/a.md"]
    assert c11["draft"] is False and c12["draft"] is False          # GitHub's `draft`, false when it is not sent
    before = len(fake.calls)
    f.open_changes()
    assert [p for p, _ in fake.calls[before:]] == ["/repos/wx/api", "/repos/wx/api/pulls"]   # same heads: no re-read


# --- deploys and reverts, for DORA's four keys -----------------------------------------------------------------------
M5, M6, V1 = "m5" + "0" * 38, "m6" + "0" * 38, "v1" + "0" * 38


def dep(i: int, sha: str, created: float, env: str = "production") -> dict:
    return {"id": i, "sha": sha, "ref": "main", "environment": env, "created_at": at(created),
            "creator": {"login": "github-actions[bot]", "type": "Bot"}}


def status(state: str, minutes: float) -> dict:
    return {"state": state, "created_at": at(minutes)}


def cmp(*shas_times) -> list[dict]:
    return [{"sha": sha, "commit": {"author": {"date": at(a)}, "committer": {"date": at(c)}}} for sha, a, c in shas_times]


def release(tag: str, published: float, **kw) -> dict:
    return {"tag_name": tag, "published_at": at(published), "created_at": at(published - 5), "draft": False,
            "prerelease": False, "author": {"login": "ann", "type": "User"}, **kw}


GH_DORA = {
    **GH,
    "/repos/wx/api/pulls": lambda q: OPEN_PRS(q) if q.get("state") == "open" else Pages(
        [pr(6, 360, 340, merged=360, title='Revert "Change 5"', body="Reverts wx/api#5", labels=("hotfix",)),
         pr(7, 300, 60, merged=300, title="Login page", branch="wx-12-login"), pr(8, 290, 70, base="release-1.2")],
        [pr(9, 280, -100, closed=280, user="dependabot[bot]"), pr(5, -10, -900, merged=-10)]),
    "/repos/wx/api/pulls/6/files": [{"filename": "src/login.py"}],
    "/repos/wx/api/pulls/6/commits": [{"commit": {"message": 'Revert "Change 5"'}}],
    "/repos/wx/api/pulls/6/reviews": [],
    "/repos/wx/api/pulls/6": {"merged_by": {"login": "ann", "type": "User"}},
    "/repos/wx/api/pulls/5": {"number": 5, "merge_commit_sha": M5, "created_at": at(-900)},
    "/repos/wx/api/commits": [commit(M6, 360, V1), commit(V1, 350, M7, message=f'Revert "hotfix"\n\nThis reverts commit {D1}.'),
                              commit(M7, 300, D1), commit(D1, 150, R2, message="hotfix\n\nno ticket"),
                              commit(R2, 20, "old", login=None)],
    f"/repos/wx/api/commits/{V1}/pulls": [],
    f"/repos/wx/api/commits/{V1}": {"files": [{"filename": "README.md"}]},
    f"/repos/wx/api/commits/{D1}": {"sha": D1, "commit": {"committer": {"date": at(150)}},
                                    "files": [{"filename": "README.md"}]},
    "/repos/wx/api/deployments": Pages([dep(505, M7, 330), dep(504, M7, 305), dep(503, M7, 305),
                                        dep(502, D1, 160, "Production"), dep(501, D1, 160, "staging"),
                                        dep(500, R2, -200), dep(499, R2, -300), dep(498, R2, -2000)]),
    "/repos/wx/api/deployments/505/statuses": [status("failure", 332), status("in_progress", 331)],
    "/repos/wx/api/deployments/504/statuses": [status("inactive", 340), status("success", 311),
                                               status("queued", 305)],
    "/repos/wx/api/deployments/503/statuses": [status("success", 310), status("in_progress", 306)],
    "/repos/wx/api/deployments/502/statuses": [status("success", 170)],
    "/repos/wx/api/deployments/500/statuses": [status("success", -190)],
    f"/repos/wx/api/compare/{R2}...{D1}": {"status": "ahead", "total_commits": 1, "commits": cmp((D1, 100, 150))},
    f"/repos/wx/api/compare/{D1}...{M7}": {"status": "ahead", "total_commits": 3,
                                          "commits": cmp(("c1" + "0" * 38, 50, 55), (M7, 60, 300))},
    "/repos/wx/api/releases": [release("v1.2", 300), release("v1.3-rc", 320, prerelease=True),
                               release("v1.1", 100), release("v1.0", -100), release("v0.9", -500)],
    "/repos/wx/api/commits/v1.2": {"sha": M7}, "/repos/wx/api/commits/v1.1": {"sha": D1},
    "/repos/wx/api/commits/v1.0": {"sha": R2},
}


def dora_forge(**kw) -> tuple[github.GitHubForge, Fake]:
    fake = Fake(GH_DORA)
    return github_forge(repos=["wx/api"], token="ghp_x", transport=fake, **kw), fake


def test_github_reads_each_finished_deploy_with_what_it_shipped():
    f, fake = dora_forge()
    deploys = [e for e in f.events(SINCE, UNTIL) if e.kind == "deploy.finished"]
    assert [(e.ref, e.at, e.data["state"], e.data["sha"]) for e in deploys] == [
        ("wx/api/deployments/502", T0 + timedelta(minutes=170), "success", D1),     # "Production": any case
        ("wx/api/deployments/503", T0 + timedelta(minutes=310), "success", M7),
        ("wx/api/deployments/504", T0 + timedelta(minutes=311), "success", M7),     # the same run's second job
        ("wx/api/deployments/505", T0 + timedelta(minutes=332), "failure", M7)]
    d502, d503, d504, d505 = (e.data for e in deploys)
    assert d502["previous_sha"] == R2 and d502["direction"] == "ahead" and d502["environment"] == "Production"
    assert d502["commits"] == [{"sha": D1, "authored": at(100), "committed": at(150)}]
    assert d502["commits_truncated"] is False and d502["via"] == "deployment" and d502["opened"] == at(160)
    assert d503["previous_sha"] == D1 and [c["sha"] for c in d503["commits"]] == ["c1" + "0" * 38, M7]
    assert d503["commits_truncated"] is True                                   # GitHub counted 3, sent 2
    assert d504["direction"] == "identical" and d504["commits"] == [] and d504["previous_sha"] == M7
    assert d505["direction"] == "identical"
    assert deploys[0].actor == Actor("github-actions[bot]", "github-actions[bot]", "bot")
    paths = fake.paths()
    assert f"/repos/wx/api/compare/{M7}...{M7}" not in paths                   # a repeat needs no compare
    assert "/repos/wx/api/deployments/501/statuses" not in paths               # staging is not a deploy
    assert "/repos/wx/api/deployments/499/statuses" not in paths               # its predecessor was already found
    assert "/repos/wx/api/deployments/498/statuses" not in paths


def test_github_names_the_run_a_deployments_statuses_link_to():
    """One run can create several deployments of one deploy (cd-prod's run of 15 November 2026 created three): a
    deployment whose statuses link to a GitHub Actions run names it (`run`), from GraphQL's `logUrl` or the REST
    statuses' `log_url`, else their `target_url`; one whose statuses link to none names none. `deployment_run` reads one
    deployment's run the same way, for a deployment read before the connection kept `run`."""
    job = "https://github.com/wx/api/actions/runs/43664719049/job/"
    routes = {**GH_DORA,
              "/repos/wx/api/deployments/503/statuses": [{**status("success", 310), "log_url": job + "132663324832"},
                                                         status("in_progress", 306)],
              "/repos/wx/api/deployments/504/statuses": [
                  status("inactive", 340), status("queued", 305),
                  {**status("success", 311), "target_url": job + "132666151093"}]}
    for graphql, by_target in ((True, None), (False, "43664719049")):
        f = github_forge(repos=["wx/api"], token="ghp_x", transport=Fake(routes), graphql=graphql)
        got = {e.ref.rsplit("/", 1)[1]: e.data.get("run") for e in f.events(SINCE, UNTIL)
               if e.kind == "deploy.finished"}
        assert got == {"502": None, "503": "43664719049", "504": by_target, "505": None}
    f = github_forge(repos=["wx/api"], token="ghp_x", transport=Fake(routes))
    assert [f.deployment_run("wx/api", n) for n in ("502", "503", "504")] == [None, "43664719049", "43664719049"]


def test_github_reads_its_repositories_side_by_side_and_gives_the_same_events(monkeypatch):
    """Two repositories read one after the other took 11 seconds of every pass of the watch (2026-11-14, 7 requests
    each): each repository's reads are its own, so they run side by side, and the events are the same, in the same
    order. A read that fails still fails the whole read."""
    import threading
    from mandately.adapters.http import HttpError
    routes = {**GH, **{k.replace("/repos/wx/api", "/repos/wx/web"): v for k, v in GH.items()
                       if isinstance(k, str) and k.startswith("/repos/wx/api")}}
    def forge_of(routes, meet=None):
        fake = Fake(routes)

        def transport(method, url, headers, body):
            if meet is not None and url.split("?")[0].endswith(("/repos/wx/api", "/repos/wx/web")):
                meet.wait()                 # each repository's first read waits for the other's: both are under way
            return fake(method, url, headers, body)
        return github_forge(repos=["wx/api", "wx/web"], token="ghp_x", transport=transport, issue_prefix="WX")
    together = list(forge_of(routes, threading.Barrier(2, timeout=10)).events(SINCE, UNTIL))
    assert {e.ref.split("#")[0].split("@")[0] for e in together} == {"wx/api", "wx/web"}
    monkeypatch.setattr(github, "REPOS_AT_ONCE", 1)
    one_by_one = list(forge_of(routes).events(SINCE, UNTIL))
    assert [(e.id, e.kind, e.ref, e.at, e.actor, e.data) for e in together] == \
        [(e.id, e.kind, e.ref, e.at, e.actor, e.data) for e in one_by_one]
    monkeypatch.setattr(github, "REPOS_AT_ONCE", 4)
    broken = {**routes, "/repos/wx/web/pulls": None}
    f = forge_of({k: v for k, v in broken.items() if v is not None})
    f.http.sleep = lambda s: None
    with pytest.raises(HttpError):
        list(f.events(SINCE, UNTIL))


def test_github_names_each_deploy_streams_last_success_before_a_time():
    """A team adopts Mandately after its last deploy, or its ledger starts empty: no window the watch reads holds a
    deploy, so the Shipper found no success and owed the whole history (STK-3042 B41: `ship STK-3182` asked about 36
    issues and 2,550 changes). `last_deploys` gives each environment's last success before a time, as `events` gives it
    in a window that holds it (its id, its time), without previous_sha and with no compare; a repository in `done` is
    not read, and one with no deploy is named with none."""
    routes = {**GH_DORA, "/repos/wx/api/deployments": Pages([
        dep(507, D1, 336, "Prod"), dep(506, R2, 320, "Prod"), dep(505, M7, 330), dep(504, M7, 305), dep(503, M7, 305),
        dep(502, D1, 160, "Production"), dep(501, D1, 160, "staging"), dep(500, R2, -200), dep(499, R2, -300)]),
        "/repos/wx/api/deployments/507/statuses": [status("failure", 340)],
        "/repos/wx/api/deployments/506/statuses": [status("success", 325)],
        "/repos/wx/web/deployments": []}
    fake = Fake(routes)
    f = github_forge(repos=["wx/api", "wx/web"], token="ghp_x", transport=fake,
                     environments=["production", "Prod"])
    found = f.last_deploys(T0 + timedelta(minutes=400))
    assert list(found) == ["wx/api", "wx/web"] and found["wx/web"] == []
    assert [(e.kind, e.id, e.at, e.data["environment"], e.data["state"], e.data["sha"]) for e in found["wx/api"]] == [
        ("deploy.finished", "github:wx/api/deployments/504:finished", T0 + timedelta(minutes=311), "production",
         "success", M7),
        ("deploy.finished", "github:wx/api/deployments/506:finished", T0 + timedelta(minutes=325), "Prod", "success",
         R2)]
    assert found["wx/api"][0].data == {"repo": "wx/api", "environment": "production", "sha": M7, "state": "success",
                                       "via": "deployment", "opened": at(305)}
    assert not [p for p in fake.paths() if "/compare/" in p]
    assert f.last_deploys(T0 + timedelta(minutes=400), done=["wx/api", "wx/web"]) == {}
    runs = github_forge(repos=["wx/api"], token="ghp_x", transport=Fake(GH_RUNS), deploys="workflow",
                        workflows=["deploy"])
    assert [e.id for e in runs.last_deploys(T0 + timedelta(minutes=400))["wx/api"]] == [
        "github:wx/api/actions/runs/9004/attempts/2:finished"]
    assert dora_forge(deploys="none")[0].last_deploys(T0) == {}


def test_a_watch_adopted_after_the_last_deploy_owes_only_what_merged_since(tmp_path):
    """The ledger holds the history's changes and none of its deploys (a watch that started after the last one, a
    ledger seeded without them): the next pass records each deploy stream's last success before its window, once per
    repository, and the Shipper owes only the changes merged after it began."""
    from mandately.core import shipper, watch
    pack = tmp_path / ".mandately"
    shutil.copytree(SRC / "packs" / "default", pack)
    (pack / "people.yml").write_text("owner: [ann]\nroles:\n  release: [ann]\n  go: [ann]\n  ship: [ann]\n")
    pol, led = policy.load(pack), SQLiteLedger()
    f, _ = dora_forge()
    for e in f.events(SINCE, UNTIL):
        if e.kind != "deploy.finished":
            engine.apply(e, pol, led)
    # all of it but D1 and V1, which reverts it: neither shipped, so no deploy carries either (STK-5251)
    assert [r.data["merged_sha"] for r in shipper.unshipped("wx/api", led, f)] == [M7, M6]
    asked = []
    real = f.last_deploys
    f.last_deploys = lambda before, done=(): asked.append((before, sorted(done))) or real(before, done)
    late = T0 + timedelta(minutes=400)                              # the next pass, after the last deploy
    led.set_cursor("watch:git", late)
    watch.run_once(pol, led, forge=f, now=late + timedelta(minutes=5))
    assert asked == [(late - watch.OVERLAP, [])]
    # the deploy at M7 began at 305: M7 merged at 300 and D1 at 150 are shipped, so V1, which reverts D1, undoes what
    # runs and is owed (before STK-5251 the revert moved D1's row to 350, which read as owed)
    assert [r.data["merged_sha"] for r in shipper.unshipped("wx/api", led, f)] == [V1, M6]
    watch.run_once(pol, led, forge=f, now=late + timedelta(minutes=10))
    assert asked[1][1] == ["wx/api"] and real(*asked[1]) == {}     # read once per repository


@pytest.mark.parametrize("flows, message", [
    ([{"workflow": "app.yml", "environment": "app", "after": "app.yml", "inputs": {"sha": "{sha}"}}],
     "github: deploy_workflows.wx/api[0].after names its own workflow"),
    ([{"workflow": "app.yml", "environment": "app", "after": "web.yml", "inputs": {"sha": "{sha}"}}],
     "github: deploy_workflows.wx/api[0].after names web.yml, which is no deploy workflow of wx/api"),
    ([{"workflow": "app.yml", "environment": "app", "after": "web.yml"}, {"workflow": "web.yml", "environment": "web"}],
     "github: deploy_workflows.wx/api[0].after: app.yml starts at the commit web.yml shipped, which main may have "
     "moved past, so one of its inputs carries `{sha}`"),
    ([{"workflow": "app.yml", "environment": "app", "after": "web.yml", "inputs": {"sha": "{sha}"}},
      {"workflow": "web.yml", "environment": "web", "after": "app.yml", "inputs": {"sha": "{sha}"}}],
     "github: deploy_workflows.wx/api: app.yml and web.yml each wait for the other through `after`"),
    ([{"workflow": "app.yml", "environment": "app", "after": 3}], "github: deploy_workflows.wx/api[0].after names "
                                                                 "the deploy workflow it starts after, by its file"),
])
def test_a_deploy_workflows_after_names_another_of_its_repository_whose_inputs_carry_the_commit(flows, message):
    with pytest.raises(NotConnected) as e:
        github_forge(repos=["wx/api"], token="ghp_x", transport=Fake({}), deploy_workflows={"wx/api": flows})
    assert str(e.value) == message


def test_github_deploys_a_commit_main_moved_past_only_for_a_workflow_after_another():
    old, head = "1" * 40, "2" * 40                          # the commit the first one shipped, and main now
    flows = {"wx/api": [{"workflow": "app.yml", "environment": "app", "after": "web.yml", "inputs": {"sha": "{sha}"}},
                        {"workflow": "web.yml", "environment": "web"}]}
    fake = Fake({"/repos/wx/api": {"default_branch": "main"}, "/repos/wx/api/git/ref/heads/main": {"object": {"sha": head}}})
    f = github_forge(repos=["wx/api"], token="ghp_x", transport=fake, deploy_workflows=flows, writes=True)
    assert (f.after("wx/api", "app.yml"), f.after("wx/api", "web.yml")) == ("web.yml", None)
    assert f.deploy("wx/api", old, "app.yml", behind=True)["sha"] == old
    assert fake.sent[-1][3] == {"ref": "main", "inputs": {"sha": old}}
    with pytest.raises(Refused):
        f.deploy("wx/api", old, "web.yml", behind=True)       # no `after`: main's head only
    with pytest.raises(Refused):
        f.deploy("wx/api", old, "app.yml")


def test_github_reads_releases_as_deploys_when_the_team_says_so():
    f, fake = dora_forge(deploys="releases")
    deploys = [e for e in f.events(SINCE, UNTIL) if e.kind == "deploy.finished"]
    assert [(e.ref, e.data["sha"], e.data.get("previous_sha"), e.data["tag"]) for e in deploys] == [
        ("wx/api/releases/v1.1", D1, R2, "v1.1"), ("wx/api/releases/v1.2", M7, D1, "v1.2")]   # not the pre-release
    assert deploys[0].data["via"] == "release" and deploys[0].actor.id == "ann"
    assert "/repos/wx/api/deployments" not in fake.paths() and "/repos/wx/api/commits/v0.9" not in fake.paths()
    g, gf = dora_forge(deploys="none")
    assert not [e for e in g.events(SINCE, UNTIL) if e.kind == "deploy.finished"]
    assert "/repos/wx/api/deployments" not in gf.paths() and "/repos/wx/api/releases" not in gf.paths()
    for bad in ({"deploys": "tags"}, {"environments": "production"}):
        with pytest.raises(NotConnected):
            dora_forge(**bad)


def wf_run(i: int, sha: str, created: float, finished: float, conclusion: str, branch: str = "main", **kw) -> dict:
    return {"id": i, "head_sha": sha, "head_branch": branch, "status": "completed", "conclusion": conclusion,
            "created_at": at(created), "run_started_at": at(created), "updated_at": at(finished), "run_attempt": 1,
            "actor": {"login": "ann", "type": "User"}, **kw}


GH_RUNS = {
    **GH_DORA,
    "/repos/wx/api/actions/workflows": {"total_count": 2, "workflows": [
        {"id": 11, "name": "Deploy", "path": ".github/workflows/deploy.yml"},
        {"id": 12, "name": "CI", "path": ".github/workflows/ci.yml"}]},
    "/repos/wx/api/actions/workflows/11/runs": Pages(
        {"total_count": 9, "workflow_runs": [
            wf_run(9010, M7, 1430, 1450, "success"),                      # finished after the window
            wf_run(9006, M7, 495, 500, "timed_out"), wf_run(9005, M7, 330, 335, "failure"),
            wf_run(9004, M7, 305, 312, "success", run_attempt=2, triggering_actor={"login": "bob", "type": "User"}),
            wf_run(9003, M7, 300, 301, "cancelled")]},
        {"total_count": 9, "workflow_runs": [
            wf_run(9002, D1, 160, 170, "success"), wf_run(9001, D1, 165, 168, "success", branch="release-1.2"),
            wf_run(9000, R2, -200, -190, "success"), wf_run(8999, R2, -300, -290, "success"),
            wf_run(8998, R2, -2000, -1990, "success")]}),
}


def test_github_reads_a_deploy_workflows_runs_as_deploys_and_dora_counts_them(tmp_path):
    fake = Fake(GH_RUNS)
    f = github_forge(repos=["wx/api"], token="ghp_x", transport=fake, deploys="workflow", workflows=["deploy"])
    deploys = [e for e in f.events(SINCE, UNTIL) if e.kind == "deploy.finished"]
    assert [(e.ref, e.at, e.data["state"], e.data["sha"], e.id.removeprefix("github:wx/api/actions/runs/"))
            for e in deploys] == [
        ("wx/api/actions/runs/9002", T0 + timedelta(minutes=170), "success", D1, "9002:finished"),
        ("wx/api/actions/runs/9004", T0 + timedelta(minutes=312), "success", M7, "9004/attempts/2:finished"),
        ("wx/api/actions/runs/9005", T0 + timedelta(minutes=335), "failure", M7, "9005:finished"),
        ("wx/api/actions/runs/9006", T0 + timedelta(minutes=500), "error", M7, "9006:finished")]   # timed out
    d9002, d9004, _, _ = (e.data for e in deploys)
    assert d9002 == {"repo": "wx/api", "environment": "Deploy", "sha": D1, "state": "success", "via": "workflow",
                     "opened": at(160), "workflow": "deploy.yml", "previous_sha": R2, "direction": "ahead",
                     "commits": [{"sha": D1, "authored": at(100), "committed": at(150)}], "commits_truncated": False}
    assert d9004["previous_sha"] == D1 and deploys[1].actor.id == "bob"          # who started it again
    paths = fake.paths()
    assert "/repos/wx/api/actions/workflows/12/runs" not in paths and "/repos/wx/api/deployments" not in paths
    assert fake.calls[paths.index("/repos/wx/api/actions/workflows/11/runs")][1]["branch"] == "main"
    assert check_forge(github_forge(repos=["wx/api"], token="ghp_x", transport=Fake(GH_RUNS), issue_prefix="WX",
                                    deploys="workflow", workflows=["DEPLOY.yml"]), SINCE, UNTIL) == []

    pack = tmp_path / ".mandately"                                  # DORA counts each run as it counts a deployment
    shutil.copytree(SRC / "packs" / "default", pack)
    (pack / "people.yml").write_text("owner: [ann]\nroles:\n  release: [ann]\n  go: [ann]\n  ship: [ann]\n")
    pol, led = policy.load(pack), SQLiteLedger()
    for e in f.events(SINCE, UNTIL):
        engine.apply(e, pol, led)
    d = metrics.dora(pol, led, SINCE, UNTIL)
    assert (d["deploys"], d["deploys_with_new_changes"], d["failed_runs"]) == (2, 2, 2)
    assert led.get("git:wx/api/actions/runs/9004").data["workflow"] == "deploy.yml"


def test_a_deploy_workflow_is_named_once_by_deploy_workflows_or_workflows():
    fake = Fake(GH_RUNS)                    # the workflow Mandately starts is the one whose runs are deploys
    f = github_forge(repos=["wx/api"], token="ghp_x", transport=fake, deploys="workflow",
                     deploy_workflows={"wx/api": [{"workflow": "deploy.yml", "environment": "production"}]})
    deploys = [e for e in f.events(SINCE, UNTIL) if e.kind == "deploy.finished"]
    assert len(deploys) == 4 and {e.data["environment"] for e in deploys} == {"production"}
    for bad in ({"deploys": "workflow"}, {"deploys": "workflow", "workflows": []},
                {"deploys": "workflow", "workflows": "deploy"}, {"workflows": ["deploy"]}):
        with pytest.raises(NotConnected):
            dora_forge(**bad)


def test_github_reads_a_revert_as_the_reverted_changes_event():
    f, _ = dora_forge()
    evs = list(f.events(SINCE, UNTIL))
    reverts = [e for e in evs if e.kind == "change.reverted"]
    assert [(e.ref, e.at, e.actor.id, e.data["by"]) for e in reverts] == [
        (f"wx/api@{D1[:12]}", T0 + timedelta(minutes=350), "dev", f"wx/api@{V1[:12]}"),   # git revert, pushed
        ("wx/api#5", T0 + timedelta(minutes=360), "ann", "wx/api#6")]                      # GitHub's Revert button
    pushed, button = (e.data for e in reverts)
    assert pushed == {"repo": "wx/api", "by": f"wx/api@{V1[:12]}", "by_sha": V1, "reverted_sha": D1,
                      "opened": at(150)}
    assert button == {"repo": "wx/api", "by": "wx/api#6", "by_sha": M6, "reverted_sha": M5, "opened": at(-900)}
    merged6 = next(e for e in evs if e.kind == "pr.merged" and e.ref == "wx/api#6")
    assert merged6.data["labels"] == ["hotfix"] and merged6.data["sha"] == M6


@pytest.mark.parametrize("graphql", [False, True], ids=["rest", "graphql"])
def test_github_reads_back_the_reverts_before_a_time_as_its_events_gave_them(graphql):
    """`past_reverts` (STK-5268): the same change.reverted `events` gives, for each change that landed in the LOOKBACK
    before the time, each repository once; a repository done is not read."""
    f, _ = dora_forge(graphql=graphql)
    gave = [e for e in f.events(SINCE, UNTIL) if e.kind == "change.reverted"]
    g, fake = dora_forge(graphql=graphql)
    assert g.past_reverts(UNTIL) == {"wx/api": gave} and len(gave) == 2
    assert g.past_reverts(T0 + timedelta(minutes=355)) == {"wx/api": gave[:1]}     # the button's came after
    assert g.past_reverts(UNTIL + github.LOOKBACK + timedelta(days=1)) == {"wx/api": []}
    calls = len(fake.calls)
    assert g.past_reverts(UNTIL, done=["wx/api"]) == {} and len(fake.calls) == calls


@pytest.mark.parametrize("graphql", [False, True], ids=["rest", "graphql"])
def test_github_reads_a_fixes_incident_trailer_on_a_merged_change_and_a_direct_commit(graphql):
    """A `Fixes-Incident:` trailer (STK-5767): on a merged pull request's commit, or its description, its pr.merged names
    the incidents it fixes, each once; on a direct commit, its push.main. A trailer only quoted inside a line is none."""
    routes = {**GH, "/repos/wx/api/pulls/7/commits": [
        {"commit": {"message": "Login\n\nFixes-Incident: WX-58\nCo-Authored" + "-By: Claude <noreply@anthropic.com>"}},
        {"commit": {"message": "Tidy\n\nfixes-incident:  WX-58, WX-61"}}],
        "/repos/wx/api/commits": [commit(M7, 300, D1),
                                  commit(D1, 150, R2, message="hotfix\n\nnot a trailer: Fixes-Incident: WX-9\n\n"
                                                              "Fixes-Incident: incident:sentry:a@1"),
                                  commit(R2, 20, "old", login=None)]}
    evs, _ = _read(routes, graphql)
    merged = next(d for kind, _, _, ref, _, d in evs if kind == "pr.merged" and ref == "wx/api#7")
    pushed = next(d for kind, _, _, ref, _, d in evs if kind == "push.main" and ref == f"wx/api@{D1[:12]}")
    assert merged["fixes_incident"] == "WX-58 WX-61" and pushed["fixes_incident"] == "incident:sentry:a@1"
    assert not any("fixes_incident" in d for kind, _, _, ref, _, d in evs if ref != "wx/api#7" and kind == "pr.merged")
    assert github.fixes_incident(["Body\n\nFixes-Incident: WX-3", "x\nFixes-Incident: WX-3 WX-4"]) == "WX-3 WX-4"
    assert github.fixes_incident(["Fixes-Incident:", "say Fixes-Incident: WX-1"]) is None


def test_github_conforms_with_deploys_and_reverts():
    f, _ = dora_forge(issue_prefix="WX")
    assert check_forge(f, SINCE, UNTIL) == []
    g, _ = dora_forge(issue_prefix="WX", deploys="releases")
    assert check_forge(g, SINCE, UNTIL) == []


# --- GraphQL reads the same history as REST, in far fewer calls (STK-2696, 2026-11-03) ------------------------------
def _read(routes, graphql, **kw):
    fake = Fake(routes)
    f = github_forge(repos=["wx/api"], token="ghp_x", transport=fake, issue_prefix="WX", graphql=graphql, **kw)
    evs = [(e.kind, e.id, e.at, e.ref, e.actor, e.data) for e in f.events(SINCE, UNTIL)]
    return evs, fake


@pytest.mark.parametrize("routes", [GH, GH_DORA], ids=["pull requests", "deploys and reverts"])
def test_graphql_and_rest_read_the_same_history(routes):
    rest, rest_fake = _read(routes, graphql=False)
    gql, gql_fake = _read(routes, graphql=True)
    assert gql == rest and rest
    per_pr = lambda fake: [p for p, _ in fake.calls if re.match(r"/repos/wx/api/(pulls|issues)/\d+", p)]  # noqa: E731
    renamed = {f"/repos/wx/api/pulls/{n}/files" for n in range(100)
               if any(f.get("previous_filename") for f in routes.get(f"/repos/wx/api/pulls/{n}/files") or [])}
    reverted = {p for p in per_pr(gql_fake) if re.fullmatch(r"/repos/wx/api/pulls/\d+", p)}   # a revert's target
    assert set(per_pr(gql_fake)) <= renamed | reverted              # the rest of a pull request comes with the page
    assert len(per_pr(gql_fake)) < len(per_pr(rest_fake)) and len(gql_fake.calls) < len(rest_fake.calls)
    assert not [p for p, _ in gql_fake.calls if p.endswith("/statuses")]   # a deployment's statuses come with it


def test_graphql_leaves_to_rest_what_it_cannot_give_whole():
    many = [{"commit": {"message": f"step {i}"}} for i in range(101)]            # over 100: cut short
    routes = {**GH, "/repos/wx/api/pulls/7/commits": many}
    rest, _ = _read(routes, graphql=False)
    gql, fake = _read(routes, graphql=True)
    assert gql == rest
    reads = {p for p, _ in fake.calls}
    assert "/repos/wx/api/pulls/7/commits" in reads                # the commits again, whole, over REST
    assert "/repos/wx/api/pulls/7/files" in reads                  # a renamed file: its old path is REST's alone
    assert "/repos/wx/api/pulls/7/reviews" not in reads


def test_a_spent_graphql_limit_is_waited_out_and_any_other_error_raised(monkeypatch):
    from mandately.adapters import http as http_mod
    said, slept = [], []
    answers = [(200, {"x-ratelimit-reset": "1300"}, b'{"errors": [{"type": "RATE_LIMITED", "message": "spent"}]}'),
               (200, {}, b'{"data": {"repository": null}}'),
               (200, {}, b'{"errors": [{"type": "NOT_FOUND", "message": "no such repository"}]}')]
    monkeypatch.setattr(http_mod, "notify", said.append)
    f = github_forge(repos=["wx/api"], token="ghp_x", transport=lambda *a: answers.pop(0))
    f.http.sleep, f.http.clock = slept.append, lambda: 1000.0
    assert f.query("query { x }", {}) == {"repository": None} and slept == [301.0] and len(said) == 1
    with pytest.raises(HttpError, match="NOT_FOUND"):
        f.query("query { x }", {})


def test_graphql_goes_to_the_same_host_as_the_rest_api():
    assert github_forge(repos=["wx/api"], token="t").graphql_url == "https://api.github.com/graphql"
    ghe = github_forge(repos=["wx/api"], token="t", api="https://ghe.example/api/v3")
    assert ghe.graphql_url == "https://ghe.example/api/graphql" and origin(ghe.graphql_url) == ghe.http.origin


def test_a_baseline_is_estimated_from_what_it_will_really_call():
    def search(q):
        assert q["q"] == "repo:wx/api is:pr updated:>=2026-11-16"
        return {"total_count": 450}
    routes = {**GH, "/search/issues": search,
              "/rate_limit": {"resources": {"core": {"remaining": 30, "limit": 5000, "reset": 4600},
                                            "graphql": {"remaining": 4900, "reset": 4600}}}}
    f = github_forge(repos=["wx/api"], token="ghp_x", transport=Fake(routes))
    f.http.clock = lambda: 1000.0
    est = f.estimate(SINCE, UNTIL)
    # main has 4 commits, 3 without a merged pull request; 23 pages of pull requests, 1 of history, the repository's 1
    assert (est["pull_requests"], est["commits"], est["direct_commits"], est["graphql_queries"]) == (450, 4, 3, 25)
    assert est["rest_calls"] == 6 + 450 // 25 + 450 // 10 + 3 + 1   # no clone: a REST call a direct commit; who pushed
    assert est["reserve"] == 1000 and est["resets"] == 1 and est["waits"]    # 30 left, 1,000 kept: wait an hour
    assert est["minutes"] == 60                       # the wait for the reset: the calls' pace is measured, here ~0
    assert est["budget"] == int((73 + 25) * 1.25) + 50 + 5                    # and the estimate's own 5 calls
    cloned = github_forge(repos=["wx/api"], token="ghp_x", transport=Fake(routes), clones=Path("/x"),
                          git_remote="git@github.com:{repo}.git")
    assert cloned.estimate(SINCE, UNTIL)["rest_calls"] == 70                  # a clone answers the 3 commits' files


# --- main's commits' files from a blobless clone, by git's own protocol (lane A's suggestion, 2026-11-04) -------------
def _git(cwd, *args):
    import subprocess
    env = {"GIT_AUTHOR_NAME": "Dev", "GIT_AUTHOR_EMAIL": "dev@wexby.example", "GIT_COMMITTER_NAME": "Dev",
           "GIT_COMMITTER_EMAIL": "dev@wexby.example", "PATH": "/usr/bin:/bin", "HOME": str(cwd)}
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True, env=env).stdout.strip()


@pytest.fixture
def origin_repo(tmp_path):
    """wx/api as a remote, with three commits pushed straight to main: an add, a rename and an edit."""
    work, bare = tmp_path / "work", tmp_path / "remotes" / "wx" / "api.git"
    bare.parent.mkdir(parents=True)
    _git(tmp_path, "init", "--quiet", "--bare", "-b", "main", str(bare))
    _git(tmp_path, "init", "--quiet", "-b", "main", str(work))
    (work / "a.py").write_text("a = 1\n")
    _git(work, "add", ".")
    _git(work, "commit", "--quiet", "-m", "add a")
    _git(work, "mv", "a.py", "b.py")
    _git(work, "commit", "--quiet", "-m", "rename a to b")
    (work / "c.py").write_text("c = 1\n")
    (work / "b.py").write_text("a = 2\n")
    _git(work, "add", ".")
    _git(work, "commit", "--quiet", "-m", "edit")
    _git(work, "push", "--quiet", str(bare), "main")
    shas = _git(work, "log", "--format=%H", "main").split()            # newest first
    return tmp_path, shas


def test_a_commits_files_come_from_a_blobless_clone_rename_and_all(origin_repo):
    tmp, (edit, rename, add) = origin_repo
    f = github_forge(repos=["wx/api"], token="t", transport=Fake({}), clones=tmp / "state" / "git",
                     git_remote=f"file://{tmp}/remotes/{{repo}}.git")
    since = datetime.now(timezone.utc) - timedelta(days=1)
    files = f._clone_files("wx/api", "main", since)
    assert files == {edit: ["b.py", "c.py"], rename: ["b.py", "a.py"], add: ["a.py"]}
    assert (tmp / "state" / "git" / "wx-api.git" / "HEAD").is_file()
    assert f._clone_files("wx/api", "main", since) == files                   # the second time, a fetch


def test_a_commits_file_with_an_accented_name_comes_from_the_clone_as_named(origin_repo):
    """git's plain listing quotes such a name (core.quotePath); the clone reads it as the REST answer names it."""
    tmp, _ = origin_repo
    work = tmp / "work"
    (work / "café.py").write_text("c = 1\n")
    _git(work, "add", ".")
    _git(work, "commit", "--quiet", "-m", "add café")
    _git(work, "push", "--quiet", str(tmp / "remotes" / "wx" / "api.git"), "main")
    f = github_forge(repos=["wx/api"], token="t", transport=Fake({}), clones=tmp / "state" / "git",
                     git_remote=f"file://{tmp}/remotes/{{repo}}.git")
    files = f._clone_files("wx/api", "main", datetime.now(timezone.utc) - timedelta(days=1))
    assert files[_git(work, "rev-parse", "HEAD")] == ["café.py"]


def test_pushes_read_their_files_from_the_clone_and_fall_back_to_rest_once_when_git_cannot(monkeypatch):
    from mandately.adapters import http as http_mod
    f, fake = forge(issue_prefix="WX")
    monkeypatch.setattr(f, "_clone_files", lambda repo, branch, since: {D1: ["README.md", "docs/x.md"]})
    push = next(e for e in f.events(SINCE, UNTIL) if e.kind == "push.main")
    assert push.data["paths"] == ["README.md", "docs/x.md"]
    assert f"/repos/wx/api/commits/{D1}" not in fake.paths()                 # no REST call for its files
    said = []
    monkeypatch.setattr(http_mod, "notify", said.append)
    g = github_forge(repos=["wx/api"], token="t", transport=Fake(GH), issue_prefix="WX",
                     clones=Path("/nonexistent/clones"), git_remote="file:///nonexistent/{repo}.git")
    push = next(e for e in g.events(SINCE, UNTIL) if e.kind == "push.main")
    assert push.data["paths"] == ["README.md"] and len(said) == 1
    assert said[0].startswith("wx/api: could not read its commits with git (") and "over the API instead" in said[0]


@pytest.mark.parametrize("origin_url,remote", [
    ("git@github.com:wexby/api.git", "git@github.com:{repo}.git"),
    ("https://github.com/wexby/api", "https://github.com/{repo}"),
    ("ssh://git@github.com/wexby/api.git", "ssh://git@github.com/{repo}.git"),
])
def test_the_clones_reach_github_the_way_the_teams_own_origin_does(tmp_path, origin_url, remote):
    from mandately.cli import local
    _git(tmp_path, "init", "--quiet")
    _git(tmp_path, "remote", "add", "origin", origin_url)
    want = {"folder": tmp_path, "clones": tmp_path / "state" / "git", "git_remote": remote}
    assert local.git_access(tmp_path, tmp_path / "state") == want
    _git(tmp_path, "remote", "set-url", "origin", "https://gitlab.example/wexby/api.git")
    assert local.git_access(tmp_path, tmp_path / "state") == {"folder": tmp_path}     # where a deploy input's command runs
    assert local.git_access(None, tmp_path / "state") == {}


# --- a GitHub App's installation token: a rate limit of its own (step 5, STK-2696) ----------------------------------
@pytest.fixture
def app_key(tmp_path):
    import subprocess
    key, pub = tmp_path / "app.pem", tmp_path / "app.pub"
    subprocess.run(["openssl", "genrsa", "-out", str(key), "2048"], check=True, capture_output=True)
    subprocess.run(["openssl", "rsa", "-in", str(key), "-pubout", "-out", str(pub)], check=True, capture_output=True)
    key.chmod(0o600)
    return key, pub


def test_a_github_apps_access_reads_the_checks_permission_its_token_came_with(app_key):
    """STK-3167: GitHub shows an App no scopes, but gives the installation token's permissions when it mints one; the
    merge check is a check run then, so `statuses` is whether the App may write checks."""
    key, _ = app_key

    def forge(perms):
        def transport(method, url, headers, body):
            path = urllib.parse.urlsplit(url).path
            if path == "/app/installations/42/access_tokens":
                made = {"token": "ghs_inst", "expires_at": "2099-01-01T00:00:00Z"}
                return 201, {}, json.dumps({**made, **({"permissions": perms} if perms is not None else {})}).encode()
            return 200, {}, json.dumps({"default_branch": "main", "permissions": {"push": True}}).encode()
        return github_forge(repos=["wx/api"], transport=transport,
                            env={github.APP_ID: "7", github.APP_KEY: str(key), github.APP_INSTALLATION: "42"})
    assert forge({"checks": "write", "statuses": "write"}).access("wx/api") == {
        "branch": "main", "push": True, "statuses": True, "scopes": None}
    assert forge({"checks": "read", "statuses": "write"}).access("wx/api")["statuses"] is False
    assert forge(None).access("wx/api")["statuses"] is None          # no permissions given: unread, as before


def test_a_github_apps_installation_lists_the_repositories_it_covers(app_key):
    """STK-3224: the App reads every repository through one installation; `installed` lists them, page by page, with
    the installation's own token, for `mand ready` to name one the rules name and it does not cover."""
    key, _ = app_key
    asked = []

    def transport(method, url, headers, body):
        u = urllib.parse.urlsplit(url)
        asked.append((method, u.path, headers.get("Authorization")))
        if u.path == "/app/installations/42/access_tokens":
            return 201, {}, json.dumps({"token": "ghs_inst", "expires_at": "2099-01-01T00:00:00Z",
                                        "permissions": {"metadata": "read"}}).encode()
        if "page=2" in u.query:
            return 200, {}, json.dumps({"repositories": [{"full_name": "WX/Web"}]}).encode()
        return 200, {"link": f'<{github.API}/installation/repositories?per_page=100&page=2>; rel="next"'}, json.dumps(
            {"total_count": 2, "repositories": [{"full_name": "wx/api"}]}).encode()
    f = github_forge(repos=["wx/api", "wx/web"], transport=transport,
                     env={github.APP_ID: "7", github.APP_KEY: str(key), github.APP_INSTALLATION: "42"})
    assert f.installed() == {"wx/api", "wx/web"}
    assert [(m, p, a) for m, p, a in asked if p == "/installation/repositories"] == [
        ("GET", "/installation/repositories", "Bearer ghs_inst")] * 2
    assert f.app.permissions == {"metadata": "read"}
    token = github_forge(repos=["wx/api"], token="ghp_x", transport=transport)
    assert token.installed() is None


def test_a_github_app_mints_its_installation_token_and_replaces_it_before_it_ends(app_key, tmp_path):
    import base64
    import subprocess
    key, pub = app_key
    now, minted, seen = [1_800_000_000.0], [], []
    routes = {"/repos/wx/api": {"default_branch": "main"}, "/repos/wx/api/installation": {"id": 42}}

    def transport(method, url, headers, body):
        path = urllib.parse.urlsplit(url).path
        seen.append((method, path, headers.get("Authorization", "")))
        if path == "/app/installations/42/access_tokens":
            minted.append(1)
            expires = datetime.fromtimestamp(now[0] + 3600, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            return 201, {}, json.dumps({"token": f"ghs_inst{len(minted)}", "expires_at": expires}).encode()
        return 200, {}, json.dumps(routes[path]).encode()
    f = github_forge(repos=["wx/api"], transport=transport,
                     env={github.APP_ID: "7", github.APP_KEY: str(key)})
    app = f.http.auth.__self__
    app.clock = f.http.clock = lambda: now[0]
    assert f._branch("wx/api") == "main"
    assert [(m, p) for m, p, _ in seen] == [("GET", "/repos/wx/api/installation"),
                                             ("POST", "/app/installations/42/access_tokens"), ("GET", "/repos/wx/api")]
    assert seen[-1][2] == "Bearer ghs_inst1"
    jwt = seen[0][2].removeprefix("Bearer ")
    head, claims, sig = jwt.split(".")
    pad = lambda x: x + "=" * (-len(x) % 4)                                  # noqa: E731
    payload = json.loads(base64.urlsafe_b64decode(pad(claims)))
    assert payload["iss"] == "7" and payload["exp"] - payload["iat"] == 600
    (tmp_path / "in").write_bytes(f"{head}.{claims}".encode())
    (tmp_path / "sig").write_bytes(base64.urlsafe_b64decode(pad(sig)))
    ok = subprocess.run(["openssl", "dgst", "-sha256", "-verify", str(pub), "-signature", str(tmp_path / "sig"),
                         str(tmp_path / "in")], capture_output=True, text=True)
    assert ok.stdout.strip() == "Verified OK"                                # signed with the App's key
    f._branches.clear()
    f._branch("wx/api")
    assert len(minted) == 1                                                  # still fresh: no new token
    now[0] += 3600 - 200                                                     # five minutes from its end
    f._branches.clear()
    f._branch("wx/api")
    assert len(minted) == 2 and seen[-1][2] == "Bearer ghs_inst2"
    assert ("GET", "/repos/wx/api/installation") not in [(m, p) for m, p, _ in seen[1:]]   # found once


def test_a_github_app_is_refused_with_what_to_fix(app_key, tmp_path):
    key, _ = app_key
    env = {github.APP_ID: "7", github.APP_KEY: str(key)}
    key.chmod(0o644)
    with pytest.raises(NotConnected, match=r"can be read by other users of this machine; run chmod 600"):
        github_forge(repos=["wx/api"], env=env, transport=Fake({}))
    key.chmod(0o600)
    with pytest.raises(NotConnected, match="must be the path to the App's private key file"):
        github_forge(repos=["wx/api"], env={github.APP_ID: "7"}, transport=Fake({}))
    with pytest.raises(NotConnected, match="sets `api` to https://ghe.example, but your GitHub token is for "
                                           "https://api.github.com"):
        github_forge(repos=["wx/api"], env=env, api="https://ghe.example/api/v3", transport=Fake({}))
    given = github_forge(repos=["wx/api"], env={**env, github.APP_INSTALLATION: "99"}, transport=Fake({}))
    assert given.http.auth.__self__.installation == "99"                      # no lookup needed


def acl(*entries: tuple[int, int, int]) -> bytes:
    """A Linux ACL as its xattr holds it: version 2, then (tag, permissions, id) entries."""
    return (2).to_bytes(4, "little") + b"".join(tag.to_bytes(2, "little") + perm.to_bytes(2, "little")
                                                + uid.to_bytes(4, "little") for tag, perm, uid in entries)


OWNER_ONLY = [(0x01, 0o6, 0xFFFFFFFF), (0x04, 0, 0xFFFFFFFF), (0x20, 0, 0xFFFFFFFF)]   # user::rw- group::--- other::---


def test_the_stacks_user_reads_the_app_key_through_one_acl_entry_and_nobody_else_does(app_key, monkeypatch):
    """STK-3202: the stack mounts the key its owner keeps private, and its user (uid 10001) reads it through
    `setfacl -m u:10001:r`, which shows in the mode as a group's read. That entry passes; any wider grant is refused."""
    key, _ = app_key
    env = {github.APP_ID: "7", github.APP_KEY: str(key), github.APP_INSTALLATION: "99"}
    held = {}
    monkeypatch.setattr(github.os, "getxattr", lambda path, name: held["acl"], raising=False)

    def granted(*extra, mask=0o4):
        held["acl"] = acl(*OWNER_ONLY, *extra, (0x10, mask, 0xFFFFFFFF))
        key.chmod(0o600 | (mask << 3))                       # the mode's group bits are the ACL's mask
        return github_forge(repos=["wx/api"], env=env, transport=Fake({}))

    stack = granted((0x02, 0o4, github.STACK_UID))
    assert stack.app is not None and github.acl_users(key) == {github.STACK_UID: 0o4, -1: 0}
    for wider in ((0x02, 0o4, 1234), (0x08, 0o4, 50)):      # another user, a group
        with pytest.raises(NotConnected, match="can be read by other users of this machine"):
            granted((0x02, 0o4, github.STACK_UID), wider)
    with pytest.raises(NotConnected, match="can be read by other users of this machine"):
        held["acl"] = acl((0x01, 0o6, 0xFFFFFFFF), (0x02, 0o4, github.STACK_UID), (0x04, 0o4, 0xFFFFFFFF),
                          (0x10, 0o4, 0xFFFFFFFF), (0x20, 0, 0xFFFFFFFF))
        github_forge(repos=["wx/api"], env=env, transport=Fake({}))      # the owning group's own read
    assert granted((0x02, 0o6, 1234), mask=0).app is not None                 # masked off: grants nothing


def test_a_key_this_user_cannot_read_says_how_the_stacks_user_reads_it(app_key, monkeypatch):
    key, _ = app_key
    monkeypatch.setattr(github.os, "access", lambda path, mode: False)
    with pytest.raises(NotConnected, match=r"cannot read the App's private key .*setfacl -m u:10001:r"):
        github_forge(repos=["wx/api"], env={github.APP_ID: "7", github.APP_KEY: str(key)}, transport=Fake({}))


def test_the_board_estimates_its_own_reads_and_both_report_what_they_used():
    b, _ = board()
    est = b.estimate(SINCE, UNTIL)
    assert (est["issues"], est["calls"]) == (2, 2 + 2 * 2)          # the workspace, a page, then two reads an issue
    calls_before = b.usage()["calls"]
    list(b.events(SINCE, UNTIL))
    assert b.usage()["calls"] > calls_before
    f, _ = forge(issue_prefix="WX")
    list(f.events(SINCE, UNTIL))
    used = f.usage()
    assert used["graphql"] == 3 and used["rest"] == f.http.calls - 3          # pulls, history, deployments


def test_multica_knows_an_agent_made_after_the_watch_connected():
    """A watch runs for weeks on one connection. An agent made since it read the workspace's agents is that agent
    from its first event, not an unnamed id (STK-2697: the Planner's plan counted for nothing). The map is read again
    once for each id it lacks, so an archived agent's events cost no read each time."""
    routes = multica_routes()
    b, fake = board(routes)
    assert b._actor("agent", "a-claude") == Actor("multica-agent:a-claude", "claude", "agent")
    routes["/api/agents"] = [*AGENTS, {"id": "a-planner", "name": "Planner"}]
    assert b._actor("agent", "a-planner") == Actor("multica-agent:a-planner", "Planner", "agent")
    reads = sum(1 for c in fake.calls if "/api/agents" in str(c))
    assert b._actor("agent", "a-gone") == Actor("multica-agent:a-gone", "a-gone", "agent")      # archived
    assert b._actor("agent", "a-gone").name == "a-gone"
    assert sum(1 for c in fake.calls if "/api/agents" in str(c)) == reads + 1                  # read once for it


# --- making main require the merge check (STK-3080) ------------------------------------------------------------------
def hub(routes: dict, errors: dict | None = None):
    """A GitHub for `protect`: GET routes by path, a path in `errors` answers (status, message), writes recorded."""
    sent = []

    def transport(method, url, headers, body):
        path = urllib.parse.urlsplit(url).path
        if (method, path) in (errors or {}):
            status, message = errors[(method, path)]
            return status, {}, json.dumps({"message": message}).encode()
        if method != "GET":
            sent.append((method, path, json.loads(body)))
            return 201, {}, b'{"id": 5}'
        if path not in routes:
            return 404, {}, b'{"message": "Not Found"}'
        return 200, {}, json.dumps(routes[path]).encode()
    return github_forge(repos=["wx/api"], token="ghp_x", transport=transport, writes=True), sent


NO_PROTECTION = {("GET", "/repos/wx/api/branches/main/protection/required_status_checks"): (404, "Branch not protected")}


def test_protect_adds_its_own_ruleset_requiring_the_merge_check_and_nothing_else():
    f, sent = hub({"/repos/wx/api": {"default_branch": "main"}, "/repos/wx/api/rules/branches/main": [],
                   "/repos/wx/api/rulesets": []}, NO_PROTECTION)
    assert f.protect("wx/api") == {"repo": "wx/api", "branch": "main", "made": True}
    (method, path, body), = sent
    assert (method, path) == ("POST", "/repos/wx/api/rulesets")
    assert body["name"] == "Mandately merge check" and body["enforcement"] == "active"
    assert body["conditions"] == {"ref_name": {"include": ["refs/heads/main"], "exclude": []}}
    assert body["rules"] == [{"type": "required_status_checks", "parameters": {
        "strict_required_status_checks_policy": False,
        "required_status_checks": [{"context": "mandately/merge-check"}]}}]       # one context, no review, no push rule


def test_protect_leaves_a_protection_with_other_checks_alone_and_asks_for_no_removal():
    f, sent = hub({"/repos/wx/api": {"default_branch": "main"}, "/repos/wx/api/rules/branches/main": [],
                   "/repos/wx/api/branches/main/protection/required_status_checks": {"contexts": ["ci", "lint"],
                                                                                   "strict": True},
                   "/repos/wx/api/rulesets": [{"id": 3, "name": "Team rules"}]})
    assert f.protect("wx/api")["made"] is True
    assert [(m, p) for m, p, _ in sent] == [("POST", "/repos/wx/api/rulesets")]      # no PATCH, PUT or DELETE
    assert all(m == "POST" for m, _, _ in sent)


def test_protect_does_nothing_when_a_ruleset_or_protection_requires_the_check_already():
    rule = {"type": "required_status_checks", "parameters": {"required_status_checks": [
        {"context": "mandately/merge-check"}]}}
    f, sent = hub({"/repos/wx/api": {"default_branch": "main"}, "/repos/wx/api/rules/branches/main": [rule]})
    assert f.protect("wx/api") == {"repo": "wx/api", "branch": "main", "made": False} and sent == []
    g, sent = hub({"/repos/wx/api": {"default_branch": "main"}, "/repos/wx/api/rules/branches/main": [],
                   "/repos/wx/api/branches/main/protection/required_status_checks":
                       {"contexts": ["ci", "mandately/merge-check"]}})
    assert g.protect("wx/api")["made"] is False and sent == []


def test_protect_names_a_custom_check_and_a_named_branch():
    f, sent = hub({"/repos/wx/api": {"default_branch": "main"}, "/repos/wx/api/rules/branches/trunk": [],
                   "/repos/wx/api/rulesets": []},
                  {("GET", "/repos/wx/api/branches/trunk/protection/required_status_checks"): (404, "Branch not protected")})
    f.check_context = "policy"
    f.protect("wx/api", "trunk")
    body = sent[0][2]
    assert body["conditions"]["ref_name"]["include"] == ["refs/heads/trunk"]
    assert body["rules"][0]["parameters"]["required_status_checks"] == [{"context": "policy"}]


def test_protect_refuses_while_writes_are_off_and_for_a_repository_it_was_not_given():
    f, sent = hub({"/repos/wx/api": {"default_branch": "main"}})
    f.writes = False
    with pytest.raises(WritesOff):
        f.protect("wx/api")
    f.writes = True
    with pytest.raises(ValueError):
        f.protect("wx/web")
    assert sent == []


def test_protect_says_what_to_do_by_hand_when_the_token_is_no_admin_and_never_touches_a_ruleset_it_did_not_make():
    from mandately.adapters.base import Refused
    base = {"/repos/wx/api": {"default_branch": "main"}, "/repos/wx/api/rules/branches/main": []}
    f, sent = hub({**base, "/repos/wx/api/rulesets": []},
                  {**NO_PROTECTION, ("POST", "/repos/wx/api/rulesets"): (403, "Resource not accessible")})
    with pytest.raises(PermissionError, match=r"may not administer wx/api\. In wx/api's settings on GitHub, add a branch "
                                              r"protection rule for main that requires mandately/merge-check"):
        f.protect("wx/api")
    g, sent = hub({**base, "/repos/wx/api/rulesets": [{"id": 9, "name": "Mandately merge check"}]}, NO_PROTECTION)
    with pytest.raises(Refused, match="a ruleset named Mandately merge check exists"):
        g.protect("wx/api")
    assert sent == []
    h, _ = hub({**base, "/repos/wx/api/rulesets": []}, {**NO_PROTECTION, ("POST", "/repos/wx/api/rulesets"): (500, "boom")})
    with pytest.raises(HttpError):
        h.protect("wx/api")


# --- the merge check from Mandately's GitHub App (STK-3166) -------------------------------------------------------------
CTX = "mandately/merge-check"


def required(*checks: dict) -> list[dict]:
    """A branch's rules, as GitHub's rules endpoint gives them: one rule requiring `checks`."""
    return [{"type": "required_status_checks", "parameters": {"required_status_checks": list(checks)}}]


def test_protect_with_an_app_requires_the_merge_check_from_it_and_with_a_token_from_any_writer():
    routes = {"/repos/wx/api": {"default_branch": "main"}, "/repos/wx/api/rules/branches/main": [],
              "/repos/wx/api/rulesets": []}
    f, sent = hub(routes, NO_PROTECTION)
    f.app = App(7)
    assert f.protect("wx/api") == {"repo": "wx/api", "branch": "main", "made": True}
    (method, path, body), = sent
    assert (method, path) == ("POST", "/repos/wx/api/rulesets")
    assert body["rules"][0]["parameters"]["required_status_checks"] == [{"context": CTX, "integration_id": 7}]
    g, sent = hub(routes, NO_PROTECTION)
    g.protect("wx/api")
    assert sent[0][2]["rules"][0]["parameters"]["required_status_checks"] == [{"context": CTX}]   # no source
    h, sent = hub(routes, {**NO_PROTECTION, ("POST", "/repos/wx/api/rulesets"): (403, "Resource not accessible")})
    h.app = App(7)
    with pytest.raises(PermissionError, match="requires mandately/merge-check, with Mandately's GitHub App as its "
                                              "source"):
        h.protect("wx/api")


def test_protect_gives_the_app_to_its_own_ruleset_that_requires_the_check_from_any_writer():
    own = {"id": 9, "name": "Mandately merge check", "enforcement": "active", "rules": [
        {"type": "required_status_checks", "parameters": {"strict_required_status_checks_policy": False,
                                                          "required_status_checks": [{"context": CTX}, {"context": "ci"}]}},
        {"type": "deletion"}]}
    f, sent = hub({"/repos/wx/api": {"default_branch": "main"}, "/repos/wx/api/rules/branches/main": [
                       {**required({"context": CTX}, {"context": "ci"})[0], "ruleset_id": 9}],
                   "/repos/wx/api/rulesets": [{"id": 3, "name": "Team rules"}, {"id": 9, "name": own["name"]}],
                   "/repos/wx/api/rulesets/9": own}, NO_PROTECTION)
    f.app = App(7)
    assert f.protect("wx/api")["made"] is True
    (method, path, body), = sent                                            # ruleset 3, a person's, is never touched
    assert (method, path) == ("PUT", "/repos/wx/api/rulesets/9")
    assert body == {"rules": [
        {"type": "required_status_checks", "parameters": {"strict_required_status_checks_policy": False,
                                                          "required_status_checks": [
                                                              {"context": CTX, "integration_id": 7}, {"context": "ci"}]}},
        {"type": "deletion"}]}                                              # only the source added, nothing removed


def test_protect_with_an_app_refuses_its_own_ruleset_that_is_off_or_takes_other_branches_and_changes_nothing():
    from mandately.adapters.base import Refused
    own = {"id": 9, "name": "Mandately merge check", "enforcement": "disabled", "rules": required({"context": CTX})}
    base = {"/repos/wx/api": {"default_branch": "main"},
            "/repos/wx/api/rulesets": [{"id": 9, "name": own["name"]}], "/repos/wx/api/rulesets/9": own}
    f, sent = hub({**base, "/repos/wx/api/rules/branches/main": []}, NO_PROTECTION)    # off: GitHub lists none of it
    f.app = App(7)
    with pytest.raises(Refused, match="a ruleset named Mandately merge check exists and does not require "
                                      "mandately/merge-check on main. Turn it on, or delete it"):
        f.protect("wx/api")
    assert sent == []                                                       # no PUT, so no "made" for a rule that is off
    elsewhere = {**base, "/repos/wx/api/rulesets/9": {**own, "enforcement": "active"},   # it takes another branch;
                 "/repos/wx/api/rules/branches/main": [{**required({"context": CTX})[0], "ruleset_id": 3}]}  # a person's
    g, sent = hub(elsewhere, NO_PROTECTION)
    g.app = App(7)
    with pytest.raises(Refused, match="exists and does not require mandately/merge-check on main"):
        g.protect("wx/api")
    assert sent == []


class Unread:
    """An App whose id GitHub did not give: MANDATELY_GITHUB_APP_ID is a client id and GET /app failed."""

    def ident(self) -> int:
        raise NotConnected("github: GitHub did not give the App's id")


def test_an_app_id_that_cannot_be_read_is_a_by_hand_answer_from_protect_and_never_breaks_reading_the_checks():
    routes = {"/repos/wx/api": {"default_branch": "main"}, "/repos/wx/api/rules/branches/main": required({"context": CTX}),
              "/repos/wx/api/rulesets": []}
    f, sent = hub(routes, NO_PROTECTION)
    f.app = Unread()
    with pytest.raises(PermissionError, match=r"could not read the ID of Mandately's GitHub App \(GitHub did not give the App's id\)\. Set "
                                              r"MANDATELY_GITHUB_APP_ID to the App ID its settings on GitHub show\. "
                                              r"In wx/api's settings on GitHub, add a branch protection rule for main "
                                              r"that requires mandately/merge-check, with Mandately's GitHub App as "
                                              r"its source"):
        f.protect("wx/api")
    assert sent == []
    assert f.required_checks("wx/api", "main") == {CTX}                     # the names need no App id (unmet, the gate)
    with pytest.raises(NotConnected):                                       # mand ready and mand start catch it
        f.merge_check_required("wx/api", "main")


def test_protect_adds_its_own_pinned_rule_beside_a_persons_and_does_nothing_once_the_app_is_named():
    base = {"/repos/wx/api": {"default_branch": "main"}, "/repos/wx/api/rulesets": [{"id": 3, "name": "Team rules"}]}
    persons = {**base, "/repos/wx/api/rules/branches/main": required({"context": CTX})}
    f, sent = hub(persons, NO_PROTECTION)
    f.app = App(7)
    assert f.protect("wx/api")["made"] is True
    assert [(m, p) for m, p, _ in sent] == [("POST", "/repos/wx/api/rulesets")]     # no PATCH, PUT or DELETE
    assert sent[0][2]["rules"][0]["parameters"]["required_status_checks"] == [{"context": CTX, "integration_id": 7}]
    other = {**base, "/repos/wx/api/rules/branches/main": required({"context": CTX, "integration_id": 99})}
    g, sent = hub(other, NO_PROTECTION)
    g.app = App(7)
    assert g.protect("wx/api")["made"] is True and sent[0][0] == "POST"   # another App's requirement is not Mandately's
    pinned = {**base, "/repos/wx/api/rules/branches/main": required({"context": CTX, "integration_id": 7})}
    h, sent = hub(pinned)
    h.app = App(7)
    assert h.protect("wx/api") == {"repo": "wx/api", "branch": "main", "made": False} and sent == []
    t, sent = hub(persons, NO_PROTECTION)                                   # a token: any writer is all it can have
    assert t.protect("wx/api")["made"] is False and sent == []


def test_required_sources_names_the_app_each_check_must_come_from():
    protection = {"contexts": ["lint"], "checks": [{"context": "ci", "app_id": 15368}, {"context": "lint", "app_id": None},
                                                   {"context": "docs", "app_id": -1}]}
    routes = {"/repos/wx/api": {"default_branch": "main"},
              "/repos/wx/api/rules/branches/main": required({"context": CTX, "integration_id": 7}),
              "/repos/wx/api/branches/main/protection/required_status_checks": protection}
    f, _ = hub(routes)
    f.app = App(8)                                                          # pinned, but to another App
    assert f.required_sources("wx/api", "main") == {CTX: {7}, "ci": {15368}, "lint": {None}, "docs": {None}}
    assert f.merge_check_required("wx/api", "main") == "any"
    assert f.required_checks("wx/api", "main") == {CTX, "ci", "lint", "docs"}
    f.app = App(7)
    assert f.required_sources("wx/api", "main") == {CTX: {7}}               # settled by the rulesets: no admin read
    assert f.merge_check_required("wx/api", "main") == "app"
    t, _ = hub(routes)
    assert t.merge_check_required("wx/api", "main") == "any"                # a token is no App
    by_protection = {**routes, "/repos/wx/api/rules/branches/main": [],
                     "/repos/wx/api/branches/main/protection/required_status_checks": {"checks": [
                         {"context": CTX, "app_id": 7}]}}
    g, _ = hub(by_protection)
    g.app = App(7)
    assert g.merge_check_required("wx/api", "main") == "app"
    n, _ = hub({**routes, "/repos/wx/api/rules/branches/main": []}, NO_PROTECTION)
    assert n.merge_check_required("wx/api", "main") == "no"
    admin = {("GET", "/repos/wx/api/branches/main/protection/required_status_checks"): (403, "Must have admin rights")}
    u, _ = hub({**routes, "/repos/wx/api/rules/branches/main": required({"context": CTX})}, admin)
    u.app = App(7)
    assert u.merge_check_required("wx/api", "main") == "any"               # required, from any writer, as far as read
    v, _ = hub({**routes, "/repos/wx/api/rules/branches/main": []}, admin)
    assert v.required_sources("wx/api", "main") is None and v.merge_check_required("wx/api", "main") is None


def test_an_app_posts_the_merge_check_as_a_check_run_and_a_token_as_a_status():
    f, fake = forge(writes=True)
    f.app = App(7)
    summary = "ASK (go): Merging wx/api#11 waits for a `go`.\nClass C changes merge on a go."
    f.check("wx/api", H11, "pending", summary)
    (method, path, q, body), = fake.sent
    assert (method, path) == ("POST", "/repos/wx/api/check-runs")
    assert body == {"name": CTX, "head_sha": H11, "status": "in_progress",
                    "output": {"title": "ASK (go): Merging wx/api#11 waits for a go.", "summary": summary}}
    f.check("wx/api", H11, "success", "May merge.")
    assert (fake.sent[-1][3]["status"], fake.sent[-1][3]["conclusion"]) == ("completed", "success")
    f.check("wx/api", H11, "failure", "Refused.")
    assert fake.sent[-1][3]["conclusion"] == "failure" and fake.sent[-1][1] == "/repos/wx/api/check-runs"
    g, gf = forge(writes=True)
    g.check("wx/api", H11, "success", "May merge.")
    assert gf.sent[-1][1] == f"/repos/wx/api/statuses/{H11}"


def test_the_gate_reads_its_merge_check_posted_as_a_check_run():
    def gated(slug: str) -> github.GitHubForge:
        fake = Fake({"/repos/wx/api": {"default_branch": "main"}, "/repos/wx/api/rules/branches/main": [],
                     "/repos/wx/api/branches/main/protection/required_status_checks": {"contexts": [CTX]},
                     f"/repos/wx/api/commits/{H11}/statuses": [],
                     f"/repos/wx/api/commits/{H11}/check-runs": {"check_runs": [
                         {"id": 1, "name": CTX, "status": "completed", "conclusion": "success",
                          "app": {"slug": slug}}]}})
        f = github_forge(repos=["wx/api"], token="ghp_x", transport=fake,
                         identities={"gate": "mand-gate[bot]", "agents": ["wx-agents[bot]"]})
        f.app = App(7)
        return f
    assert gated("mand-gate").unmet("wx/api", H11) == []
    assert gated("wx-agents").unmet("wx/api", H11) == [f"{CTX}: posted by wx-agents[bot], not mand-gate[bot]"]


def test_an_app_named_by_its_client_id_reads_its_id_from_github_once(app_key):
    key, _ = app_key
    seen = []

    def transport(method, url, headers, body):
        seen.append((method, urllib.parse.urlsplit(url).path, headers.get("Authorization", "")))
        return 200, {}, json.dumps({"id": 123456, "slug": "mandately-wexby"}).encode()
    app = github.GitHubApp("Iv23liClientId", key, github.API, transport=transport)
    assert app.ident() == 123456 and app.ident() == 123456
    (method, path, auth), = seen                                           # read once, with the App's own token
    assert (method, path) == ("GET", "/app") and auth.startswith("Bearer ") and auth.count(".") == 2
    assert github.GitHubApp("7", key, github.API, transport=transport).ident() == 7 and len(seen) == 1
    f = github_forge(repos=["wx/api"], env={github.APP_ID: "7", github.APP_KEY: str(key)}, transport=Fake({}))
    assert f.source() == 7
    assert github_forge(repos=["wx/api"], token="ghp_x", transport=Fake({})).source() is None


def test_tagged_lists_the_open_issues_carrying_the_tag_oldest_first_and_asks_the_board_to_filter():
    tag = {"mandately": "control"}
    rows = [issue("WX-2", 0, created=-50, metadata=tag), issue("WX-5", 0, created=-40, metadata=tag, status="done"),
            issue("WX-6", 0, created=-30, metadata={"mandately": "other"}), issue("WX-9", 0, created=-10, metadata=tag)]
    routes = multica_routes()
    routes["/api/issues"] = lambda q: {"issues": rows if q.get("offset") == "0" else [], "total": 4}
    routes["/api/issue-statuses"] = {"statuses": [{"key": "todo", "name": "Todo", "category": "todo"},
                                                  {"key": "done", "name": "Done", "category": "done"}]}
    b, fake = board(routes)
    assert b.tagged(tag) == ["WX-2", "WX-9"]
    (q,) = [q for p, q in fake.calls if p == "/api/issues"]
    assert (q["metadata"], q["sort"], q["direction"]) == ('{"mandately": "control"}', "created_at", "asc")
