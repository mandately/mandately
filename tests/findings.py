"""An example of each finding core/health.py finds, in each of its wordings: tests/test_dashboards.py holds every
label of them to a phone's badge, and the docs' Health findings page (scripts/build_web.py `include_health`) shows the
line of each kind's first, so a kind with no example fails the one and is missing from the other. Plain Python, no
pytest: the docs' build reads it as it is."""
from __future__ import annotations

from datetime import datetime, timezone

from mandately.core.health import WORD_RUN_OUTPUT, Finding


def every_finding():
    at, key = datetime(2026, 11, 24, 18, 40, tzinfo=timezone.utc), "WEXBY-12345"
    t = at.isoformat()
    yield Finding("late", 1, data={"waits": [{"row": "request:wexby/api#WEXBY-1", "hours": 30, "state": "in_review",
                                              "limit_h": 24, "why": "no slot"}]})
    yield Finding("failed_runs", 2, data={"issues": [key, None]})
    yield Finding("failed_jobs", 4, data={"jobs": [
        {"job": "watch", "due": t, "failed": True, "exit": 1, "runs": 3},
        {"job": "baseline", "due": t, "failed": False, "never": True},
        {"job": "report", "due": t, "unheld": "new", "by": "hatchet", "restarts": True},
        {"job": "leaks", "due": t, "failed": True, "empty": True}]})
    yield Finding("said", 1, data={"said": [{"job": "import", "text": "3 rows could not be read", "count": 2, "last": t}]})
    yield Finding("unstarted", 1, data={"starts": [{"row": "request:WEXBY-1", "agent": "Builder", "via": "assignment",
                                                    "retried": True, "tries": 2}], "retries": 2})
    yield Finding("loops", 1, data={"trips": [{"issue": key, "agent": "Builder", "runs": 5, "window_min": 10,
                                               "row": "wake", "since": t}]})
    yield Finding("word_runs", 1, data={"woken": 5, "issues": [key], "output_over": WORD_RUN_OUTPUT})
    yield Finding("refused", 1, ["request:WEXBY-1"], data={"rules": {"request:WEXBY-1": "command.widen"}})
    yield Finding("repeated_asks", 1, data={"asks": [{"issue": "ask:WEXBY-1", "asks": 2, "word": "go"}]})
    yield Finding("unposted_asks", 1, ["ask:WEXBY-1"])
    yield Finding("strays", 1, ["WEXBY-1"], at=at)
    yield Finding("held_admissions", 1, data={"held": [{"row": "WEXBY-1", "why": "admission", "unknown": ["budget"]}]})
    yield Finding("slots", 1, data={"limit_h": 240, "slots": [{"row": "WEXBY-1", "hours": 300, "family": []}]})
    yield Finding("idle_with_work", 1, ["agent:a-builder"], data={
        "agents": [{"row": "agent:a-builder", "role": "Builder"}],
        "facts": {"agent:a-builder": {"why": f"{key} can be given now; WEXBY-2 is held by a park"}}})
    yield Finding("finished_open", 1, at=at, data={"held": [{"row": "board:WEXBY-1", "since": t, "holds": ["a person's step"]}]})
    yield Finding("cracks", 1, at=at, data={"cracks": [{"issue": key, "why": "no rule"}]})
    yield Finding("dated_after", 1, data={"items": [{"row": "WEXBY-1", "dates": ["2026-11-20"]}]})
    row = "board:" + key                                    # the flow's checks (STK-4541): every wording of each item
    for kind, items in {"own_item_waits": [{"items": [key]}],
                        "stale_waits": [{"closed": [key]}, {"acted": "ann@wexby.example", "at": t}],
                        "dated_waits": [{"dates": ["2026-12-13"]}],
                        "freed_waits": [{"since": t, "why": "A14: every place in progress is held"}, {"since": t}],
                        "stuck": [{"since": t, "blocks": ["its wait names WEXBY-1, itself or work above it, open "
                                                         "while it is, so Mandately reads that wait as nothing: take "
                                                         "it out"]}],
                        "unreleased_work": [{"holder": "agent"}, {"holder": "squad"}, {"holder": "nobody"}],
                        "twins": [{"twin": row}], "standing_closed": [{"state": "cancelled"}],
                        "blocked_unasked": [{"since": t}],
                        "machine_held": [{"state": "merged", "since": t}, {"state": "in_review", "since": t,
                                                                           "change": "none"},
                                         {"state": "built", "since": t, "holds": ["its ship phase lacks it"]}],
                        "asked_again": [{"word": "decide", "reply": "yes", "by": "Ann Smith", "at": t},
                                        {"word": "ship", "also": row}],
                        "ask_issues": [{"ask": "over", "on": row}, {"ask": "open", "on": row}],
                        "stale_asks": [{"on": key, "ended": e, "at": t} for e in ("closed", "change", "carried", "train")],
                        "stale_steps": [{"for": row, "closed": t}],
                        "failed_steps": [{"request": "WEXBY-1", "exit": 1, "matched": None, "at": t},
                                         {"request": None, "exit": 0, "matched": False, "at": t}],
                        "idle_wakes": [{"reaction": "look", "wakes": 3, "since": t}],
                        "unfound_passes": [{"sha": "18c281ec" * 5, "at": t}],
                        "untaken_words": [{"text": "pause until 18:00\nsaid on the page", "at": t}],
                        "unpushed_lands": [{"repo": "wexby/api", "sha": "18c281ec" * 5, "at": t}],
                        "unclear": [{"since": t, "lacks": "A host session took it, and nobody holds it now; it names "
                                                          "nothing it waits on."}]}.items():
        yield Finding(kind, len(items), data={"items": [{"row": row, **i} for i in items]})
    yield Finding("agents_differ", 2, at=at, data={"names": ["Builder", "Planner"]})        # STK-4996
    yield Finding("stuck_projects", 1, data={"projects": [{"project": "Growth", "stage": "build", "why": "no exit"}]})
    yield Finding("ended_rules", 1, data={"rules": [{"file": "selection.yml", "table": "admission", "row": 1, "why": "a rule for the summer",
                                                     "until": "2026-11-01"}]})
    yield Finding("untriaged", 1, data={"incidents": [{"name": "Checkout errors", "issue": key}]})
    yield Finding("alone_unshipped", 1, data={"limit_h": 240, "waits": [{"key": key, "class": "D", "hours": 300}]})
    yield Finding("after_failed", 1, data={"behind": [{"unit": "api", "follows": "web", "how": "failed", "issue": key}]})
    yield Finding("over_cap", 1, data={"budgets": [{"budget": "agents", "currency": "EUR", "mtd": 130.0, "cap": 120.0}]})
    yield Finding("unpushed_notices", 1, at=at, data={"notices": [{"text": "The import found 3 rows it could not read", "tries": 3,
                                                                 "error": "the webhook answered 404"}]})
    yield Finding("proposals", 1, data={"proposals": [{"pull_request": "wexby/rules#3", "title": "Class D merges alone"}]})
    yield Finding("watch", 1, at=None)
    yield Finding("watch", 1, at=at)
    yield Finding("failing_passes", 3, at=at, data={"within_min": 10, "why": "The board did not answer.",
                                                               "trace": "board\nissues"})
    yield Finding("unconnected", 1, at=at, data={"sources": [{"where": "github", "why": "token"}]})
    yield Finding("slow_pass", 1, at=at, data={"seconds": 75.2, "every": 60, "steps": [("board", 40.0)]})
    yield Finding("broken_chain", 1, at=at, data={"broke": 209391, "why": "seq 209391 holds no data, and its event id "
                                                          "says it holds some: a Mandately before schema 4 recorded "
                                                          "it, or its data was removed"})
    yield Finding("push_missed", 1, at=at, data={"missed": [{"ref": key, "kind": "issue.comment", "at": t}]})
    for data in ({"findings": 2, "seen": {"agents": {"containers": 2, "found": {"hook": 1, "secret": 1}}}},
                 {"unreadable": True}, {}):
        yield Finding("isolation", 1, at=at, data=data)
    yield Finding("boxes", 1, data={"boxes": [{"name": "box-1", "row": "WEXBY-1", "hours_over": 2}]})
    yield Finding("main", 1, data={"red": [{"check": "ci", "repo": "api", "end": "failure", "since": t, "told": "Builder"}],
                                   "flaky": []})
    yield Finding("main", 1, data={"red": [], "flaky": [{"check": "ci", "repo": "api", "times": 2, "tests": ["t1"]}]})
    for result in ("FAIL", "weak", "silent", "not run"):
        yield Finding("steward_canary", 1, at=at, data={"agent": "Steward", "issue": key, "result": result,
                                                        "timeout_min": 30})
    yield Finding("seats", 1, data={"seats": [{"seat": "build", "until": t, "lent": "lead", "waiting": 2}]})
    yield Finding("alerts", 1, data={"incidents": [{"name": "Disk 91% full", "issue": key}]})        # STK-4665
    yield Finding("unverdicted", 1, data={"candidates": [{"ref": "candidate:api", "sha": "c" * 40, "since": t,
                                                          "gave_up": True}]})
    yield Finding("stack", 1, data={"services": [{"service": "scheduler", "since": t}]})
    yield Finding("runner", 1, data={"jobs": [{"job": "j1", "issue": key, "agent": "Builder", "since": t}]})
    yield Finding("box_setup", 1, data={"boxes": [{"ref": "wexby/api#1", "sha": "a" * 40, "tries": 3, "gave_up": True,
                                                   "why": "`setup` did not ready the box (exit 127)"}]})
    yield Finding("orphan_boxes", 1, data={"boxes": [{"row": "found:test-rec", "name": "test-rec"}]})
    for kind in ("ci_unstarted", "held_merges"):
        yield Finding(kind, 1, data={"changes": [{"row": "git:wexby/api#1", "repo": "wexby/api", "number": "1",
                                                  "sha": "a" * 40}]})
    for kind in ("orphan_pulls", "dirty_checkout"):
        yield Finding(kind, 1, data={"found": [{"subject": "wexby/api#9", "job": "hygiene", "text": "t"}]})
    yield Finding("control_hold", 1, at=at, data={"by": "Ann Smith", "issue": key})
    yield Finding("control_capacity", 1, data={"issue": key, "roles": [{"role": "roles/builder.md", "items": 3}]})
    yield Finding("control_watch", 1, at=at, data={"by": "Ann Smith", "issue": key})
    for lever in ("control_autogo", "control_autoship"):
        yield Finding(lever, 1, at=at, data={"by": "Ann Smith", "issue": key, "level": "C", "covers": ["D", "E"]})
    yield Finding("control_values", 1, data={"issue": key, "values": [{"word": "split", "by": "Ann Smith"}]})
    yield Finding("control_shift", 1, data={"issue": key, "raised": [{"by": "Ann Smith", "trigger": None, "at": t}],
                                            "starts_first": ["defect"], "keeps": ["expedite"]})
