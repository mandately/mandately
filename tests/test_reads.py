"""The read side of the ledger (STK-3176, core.reads): the screens read from tables the watch keeps, so a screen opens in
about a second and the issue page in a few hundred milliseconds, whatever the ledger's size.

Held here:
- a snapshot reads as the store does: every row and transition, in the same order, with `kind` and `since`;
- the change feed moves a snapshot on to what a whole read gives, after each kind of write, whoever writes;
- every screen shows the same numbers as today's code reads from the ledger (the equivalence): on a recorded week of
  The operating team's own board (private, skipped where it is absent) and on a made-up team's history, as made and grown;
- a write that changes nothing adds nothing to the feed, so a pass that records nothing moves no screen;
- a request is served the stored screen however far the ledger moved, with one re-read queued, and reads one only when
  nothing is stored; a person's own word shows on it at once; the issue page links by the feed, without the snapshot;
- on a ledger ten times as large, the screens read in the same time, stale or not, and a pass adds seconds;
- what the terminal reads is kept as readings (STK-4492): each pass's record with the chain's check over what it
  recorded, from the last link the pass before held, which `mand watch`'s line says; the leak scan's findings and the
  dashboards' last write; a screen reads them with no table read whole.
- the watch's sweep after a pass (STK-4896) sets what is alive aside from the collector, and frees at the next sweep what
  the last one set aside and has since been let go.
"""
from __future__ import annotations

import contextlib
import dataclasses
import gc
import json
import random
import re
import shutil
import statistics
import threading
import time
import weakref
from collections import deque
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
import yaml

from conftest import FakeBoard, FakeForge, private
from mandately.cli import admin, flows as flows_cli, goto as goto_cli, inbox as inbox_cli, overview as overview_cli
from mandately.cli import page
from mandately.cli import incidents as incidents_cli, loops as loops_cli, projects as projects_cli, ships as ships_cli
from mandately.cli import shiprules
from mandately.cli import pulls as pulls_cli, record as record_cli, reports as reports_cli, spend_page as spend_cli
from mandately.cli import runner_page as runner_cli, stages as stages_cli, starting as starting_cli
from mandately.adapters.base import Alert, Bill, Reading
from mandately.core import asks, dispatch, engine, incidents, issues, metrics, plans, projects, proposals, queue, reads
from mandately.core import minter, review, roles, selection, shipper, spend, ship_reads, watch
from mandately.core import flow_reads, overview_reads, starting_reads
from mandately.core import schedule as core_schedule
from mandately.core import words
from mandately.core import policy as core_policy
from mandately.core.events import Actor, Event
from mandately.core.ledger import SCHEMA_VERSION, Row, SQLiteLedger, Transition
from mandately.core import retention as core_retention
from mandately.evidence import chain as core_chain, rotation

# --- a team's history, made by the watch, and grown to any size ---------------------------------------------------
# `make_history(policy, ledger, issues, days)` replays a made-up team's work through `watch.run_once`, a pass a day, as a
# board and a git connection would send it: requests filed and released by a person, builds under them filed by the
# Planner, the Planner's and the Builder's runs with their usage, an agent's ask and its answer, pull requests opened,
# reviewed and merged, deploys, a `hold` and its `release`, projects with an outcome list, and work closed done. Every
# row and transition is the watch's own. `grow(ledger, times)` copies that history into the same ledger, each copy
# under its own issue keys, repositories and commits and set back in time by the history's length: the ledger holds
# `times` times the rows and transitions with the same last weeks, as a team's ledger grows. The copies go in as rows
# and transitions, not through the watch (their hash links are the originals', so a copy's chain does not verify), so
# a ledger ten times as large takes seconds to make.
OWNER = Actor("ann@wexby.test", "Ann Smith")
RELEASER = Actor("bo@wexby.test", "Bo Lind")
CARA = Actor("cara@wexby.test", "Cara Diaz")
PLANNER = Actor("planner@wexby.test", "Planner", "agent")
BUILDER = Actor("builder@wexby.test", "Builder", "agent")
REVIEWER = Actor("reviewer@wexby.test", "Reviewer", "agent")
PEOPLE = """\
format: 1
owner: [ann@wexby.test]
roles:
  release: [bo@wexby.test, ann@wexby.test]
  go: [bo@wexby.test]
  ship: [bo@wexby.test]
agents: [planner@wexby.test, builder@wexby.test, reviewer@wexby.test]
"""
REPOS = ("wexby/api", "wexby/web")
CONNECTIONS = "board: {kind: multica, workspace: wexby}\ngit: {kind: github, repos: [wexby/api, wexby/web]}\n"
PROJECTS = {"Launch": ["Teams sign in", "Builds ship daily"], "Growth": ["A second team on it"]}
ASK = ("ASK (decide): Widen {key}'s consent by deploy/compose.yml?\nWhy yours: the file is outside its consent.\n\n"
       "Options:\n- `widen`: the Builder changes it (recommended)\n- `keep it out`: the Builder finds another way\n\n"
       "If no answer: kept out.\nReply: `widen` or `keep it out`.\n\n" + asks.TOOL_MARK)


def team_rules(tmp: Path) -> core_policy.PolicySet:
    """The default pack, with this team's people."""
    d = tmp / ".mandately"
    if not d.exists():
        shutil.copytree(core_policy.DEFAULT_PACK, d)
        (d / "people.yml").write_text(PEOPLE)
        (d / "connections.yml").write_text(CONNECTIONS)
    return core_policy.load(d)


class Source:
    """A board or a git connection that sends the events made for it, and writes nothing."""

    def __init__(self, name: str, events: list[Event]):
        self.name, self.writes, self._events = name, False, sorted(events, key=lambda e: e.at)

    def events(self, since, until=None):
        return [e for e in self._events if since <= e.at and (until is None or e.at < until)]


class GitSource(Source, FakeForge):
    """`Source` as a git connection: the forge contract's other members are the shared fake's, and it offers no
    capability."""
    capabilities = frozenset()


class BoardSource(Source, FakeBoard):
    """`Source` as a board: the board contract's other members are the shared fake's."""


def _block(name: str, stage: str) -> str:
    items = "\n".join(f"- {i}" for i in PROJECTS[name])
    return f"## Outcomes\nstage: {stage}\noutcome:\n{items}\n"


def history_events(start: datetime, issues: int, days: int, seed: int = 7, prefix: str = "WX") -> tuple[list, list]:
    """The board's events and git's, for `issues` requests filed over `days` days from `start`."""
    rnd = random.Random(seed)
    board, git = [], []
    n = [0]

    def at(d: float) -> datetime:
        return start + timedelta(hours=d)

    def ev(src: list, source: str, kind: str, when: datetime, ref: str, who: Actor, **data) -> None:
        n[0] += 1
        src.append(Event(source, kind, when, ref, who, data, id=f"{source}:{n[0]}"))

    key = [0]

    def new_key() -> str:
        key[0] += 1
        return f"{prefix}-{key[0]}"

    merged: list[tuple[datetime, str, str]] = []        # (when, repo, sha) of each merge, for the deploys
    span = days * 24
    for i in range(issues):
        t = rnd.uniform(0, span * 0.9)
        req = new_key()
        project = rnd.choice([None, None, "Launch", "Growth"])
        klass = rnd.choice("BCCCDDE")
        extra = {"project": project, "outcomes_block": _block(project, "build")} if project else {}
        ev(board, "board", "issue.created", at(t), req, rnd.choice([OWNER, RELEASER, CARA]), title=f"Request {req}",
           impact=klass, status="todo", metadata={"playbook": "change"} if rnd.random() < 0.3 else {}, **extra)
        if rnd.random() < 0.15:                         # left waiting for its release
            continue
        t += rnd.uniform(0.2, 12)
        ev(board, "board", "issue.comment", at(t), req, rnd.choice([RELEASER, OWNER]), text="release")
        if rnd.random() < 0.1:
            ev(board, "board", "issue.comment", at(t + 0.5), req, OWNER, text="hold")
            ev(board, "board", "issue.comment", at(t + 3), req, OWNER, text="release")
            t += 3
        job = f"p{i}"
        ev(board, "board", "run.started", at(t + 0.1), f"{req}/runs/{job}", PLANNER, job_id=job, request=req,
           agent=PLANNER.id)
        ev(board, "board", "run.finished", at(t + 0.6), f"{req}/runs/{job}", PLANNER, job_id=job, request=req,
           agent=PLANNER.id, outcome="ok", minutes=round(rnd.uniform(3, 30), 1),
           usage=[{"model": "claude-opus-5-5", "input_tokens": rnd.randint(5000, 90000), "output_tokens": 2000}])
        ev(board, "board", "issue.status", at(t + 0.2), req, PLANNER, to="in_progress")
        builds = [new_key() for _ in range(rnd.choice((1, 2, 2, 3)))]
        done_at = t + 1
        for b in builds:
            bt = t + rnd.uniform(0.7, 2)
            ev(board, "board", "issue.created", at(bt), b, PLANNER, title=f"Build {b}", parent=req, impact=klass,
               status="todo", **({"project": project} if project else {}))
            for attempt in range(rnd.choice((1, 1, 1, 2, 3))):
                job = f"b{b}-{attempt}"
                rt = bt + 0.1 + attempt * 2
                failed = attempt == 0 and rnd.random() < 0.2
                ev(board, "board", "run.started", at(rt), f"{b}/runs/{job}", BUILDER, job_id=job, request=b,
                   agent=BUILDER.id)
                ev(board, "board", "run.finished", at(rt + 1.2), f"{b}/runs/{job}", BUILDER, job_id=job, request=b,
                   agent=BUILDER.id, outcome="failed" if failed else "ok", minutes=round(rnd.uniform(10, 70), 1),
                   usage=[{"model": "claude-opus-5-5", "input_tokens": rnd.randint(20000, 400000),
                           "output_tokens": rnd.randint(2000, 20000)}])
            ev(board, "board", "issue.status", at(bt + 0.1), b, BUILDER, to="in_progress")
            if rnd.random() < 0.15:                     # the Builder asks, a person answers
                ev(board, "board", "issue.comment", at(bt + 0.5), b, BUILDER, text=ASK.format(key=b))
                if rnd.random() < 0.8:
                    ev(board, "board", "issue.comment", at(bt + rnd.uniform(0.6, 9)), b, OWNER, text="widen")
            if rnd.random() < 0.05:                     # a person's step
                sid = f"s{b}"
                ev(board, "board", "step.opened", at(bt + 0.3), b, BUILDER, step_id=sid, request=b, person=OWNER.id,
                   what="Set the deploy key", command="mand keys set DEPLOY_KEY")
                ev(board, "board", "step.closed", at(bt + rnd.uniform(0.5, 6)), b, OWNER, step_id=sid, request=b,
                   result="ok")
            repo = rnd.choice(REPOS)
            num = 1000 + key[0] * 3 + rnd.randint(0, 2)
            ref = f"{repo}#{num}"
            pt = bt + 1.5
            sha = f"{rnd.getrandbits(160):040x}"
            ev(git, "git", "pr.opened", at(pt), ref, BUILDER, repo=repo, number=num, title=f"{b}: the change",
               branch=f"agent/builder/{b.lower()}", issue=b, issue_from="branch", paths=["app/a.py"],
               author=BUILDER.id, author_type="agent", head_sha=sha)
            ev(board, "board", "issue.status", at(pt + 0.05), b, BUILDER, to="in_review")
            if rnd.random() < 0.12:
                ev(board, "board", "issue.comment", at(pt + 0.3), b, REVIEWER, text=f"Review asks for changes at {sha}")
            reviewer = rnd.choice([RELEASER, RELEASER, OWNER])
            rv = pt + rnd.uniform(0.2, 10)
            ev(git, "git", "pr.review", at(rv), ref, reviewer, repo=repo, number=num, state="approved",
               commit_id=sha)
            if rnd.random() < 0.9:
                mt = rv + rnd.uniform(0.05, 3)
                msha = f"{rnd.getrandbits(160):040x}"
                ev(git, "git", "pr.merged", at(mt), ref, reviewer, repo=repo, number=num, paths=["app/a.py"],
                   merged_by=reviewer.id, issue=b, merged_sha=msha, author=BUILDER.id, author_type="agent")
                ev(board, "board", "issue.status", at(mt + 0.05), b, BUILDER, to="done")
                merged.append((at(mt), repo, msha))
                done_at = max(done_at, mt + 0.1)
        if rnd.random() < 0.85:
            ev(board, "board", "issue.status", at(done_at + rnd.uniform(0, 4)), req, rnd.choice([OWNER, RELEASER]),
               to="done")
    merged.sort()
    for repo in REPOS:                                  # a deploy every few merges, each with the commits it shipped
        mine = [m for m in merged if m[1] == repo]
        prev = None
        for k in range(0, len(mine), 4):
            group = mine[k:k + 4]
            when = group[-1][0] + timedelta(hours=1)
            sha = group[-1][2]
            ev(git, "git", "deploy.finished", when, f"{repo}@production/{k}", RELEASER, repo=repo,
               environment="production", sha=sha, state="success" if rnd.random() < 0.95 else "failure",
               previous_sha=prev, direction="ahead", commits=[{"sha": m[2], "committed": m[0].isoformat()}
                                                              for m in group])
            prev = sha
    return board, git


def make_history(pol, led, issues: int, days: int, start: datetime | None = None, seed: int = 7) -> datetime:
    """Replay `issues` requests over `days` days through the watch, a pass a day; returns when the last pass ran."""
    start = start or datetime(2026, 11, 2, tzinfo=timezone.utc)
    board_events, git_events = history_events(start, issues, days, seed)
    board, forge = BoardSource("multica", board_events), GitSource("github", git_events)
    end = start + timedelta(days=days)
    for d in range(1, days + 1):
        watch.run_once(pol, led, board, forge, start=start, now=start + timedelta(days=d))
    return end


# --- grown ---------------------------------------------------------------------------------------------------------
KEY = re.compile(r"\b([A-Z][A-Z0-9_]*)-(\d+)\b")
SHA = re.compile(r"\b[0-9a-f]{40}\b")


def _letters(n: int) -> str:
    """Copy `n`'s mark in an issue key, in capitals: B for 1, Z for 25, BA for 26."""
    out = ""
    while True:
        out, n = chr(65 + n % 26) + out, n // 26
        if n == 0:
            return out


def _copy_text(text: str | None, n: int) -> str | None:
    """A text of the history as copy `n` holds it: each issue key under its own prefix (WX-7 is DLB-7 in copy 1), each
    repository under its own name and each commit its own."""
    if text is None:
        return None
    text = KEY.sub(lambda m: f"{m[1]}{_letters(n)}-{m[2]}", text)
    for repo in REPOS:
        text = text.replace(repo, f"{repo}{n}")
    return SHA.sub(lambda m: f"{n:x}{m[0][1:]}", text)


def _back(raw: str | None, by: timedelta) -> str | None:
    if raw is None:
        return None
    return (datetime.fromisoformat(raw) - by).isoformat()


DATES = re.compile(r'"(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?\+00:00)"')


def _back_json(text: str, by: timedelta) -> str:
    """A row's JSON with every time in it set back by `by`."""
    return DATES.sub(lambda m: json.dumps(_back(m[1], by)), text)


def grow(led, times: int) -> None:
    """Copy the ledger's history `times - 1` more times into it (see the module's docstring). SQLite or Postgres, by
    its own placeholders."""
    db = led.db
    ph = "%s" if type(led).__name__ == "PostgresLedger" else "?"
    rows = db.execute("SELECT id, kind, state, owner, opened, updated, closed, impact, consent, cost, outcome, refs, "
                      "data FROM rows").fetchall()
    trans = db.execute("SELECT row_id, at, from_state, to_state, actor, actor_type, event, verdict, rule, reason, "
                       "agrees, hash, data FROM transitions ORDER BY seq").fetchall()
    first = min(datetime.fromisoformat(r[4]) for r in rows)
    last = max(datetime.fromisoformat(t[1]) for t in trans)
    length = last - first + timedelta(days=1)
    for n in range(1, times):
        by = length * n
        out_rows = [(_copy_text(r[0], n), r[1], r[2], r[3], _back(r[4], by), _back(r[5], by), _back(r[6], by), r[7],
                     _back_json(_copy_text(r[8], n), by), r[9], r[10], _copy_text(r[11], n),
                     _back_json(_copy_text(r[12], n), by)) for r in rows]
        out_trans = [(_copy_text(t[0], n), _back(t[1], by), t[2], t[3], t[4], t[5], _copy_text(t[6], n), t[7], t[8],
                      _copy_text(t[9], n), t[10], t[11], _copy_text(t[12], n)) for t in trans]
        cols = ",".join([ph] * 13)
        insert_rows = f"INSERT INTO rows VALUES ({cols}) ON CONFLICT DO NOTHING" if ph == "%s" else \
            f"INSERT OR IGNORE INTO rows VALUES ({cols})"
        insert_trans = (f"INSERT {'' if ph == '%s' else 'OR IGNORE '}INTO transitions (row_id, at, from_state, "
                        "to_state, actor, actor_type, event, verdict, rule, reason, agrees, hash, data) VALUES "
                        f"({','.join([ph] * 13)}){' ON CONFLICT DO NOTHING' if ph == '%s' else ''}")
        if ph == "%s":
            with db.cursor() as cur:
                cur.executemany(insert_rows, out_rows)
                cur.executemany(insert_trans, out_trans)
        else:
            db.executemany(insert_rows, out_rows)
            db.executemany(insert_trans, out_trans)
            db.commit()


START = datetime(2026, 11, 2, tzinfo=timezone.utc)
DAYS = 7
# The clock the replays below share with the read that follows: a test passes it as `start` and reads with the `now`
# the replay returns. On the real clock a replay ended at now, so its rows fell before a UTC midnight or Monday 00:00
# that a read counts from (merges today, deploys this week) for the first minutes after it: `make_changes`' merges from
# 00:00 to about 00:40 UTC every day (STK-3892). A Monday 00:05 UTC: every replay starts just past both boundaries.
PINNED = datetime(2026, 11, 16, 0, 5, tzinfo=timezone.utc)


# --- trains, made by the Shipper --------------------------------------------------------------------------------------
# `make_trains(folder, ledger, upto, start)` replays the ship path through `watch.run_once` with a board and a git
# connection that write, as the Shipper meets them (core.shipper): changes merged on wexby/api and wexby/web, a person's
# `ship`, the preflight run the team's machine answers (ship.yml `preflight.runs`, as `mand preflight` writes it), the
# deploy that comes back, and the smoke check (ship.yml `smoke`). Its steps, in order, each a scenario of the canvas's
# AppShips: "Nothing to ship" (train 1 shipped), "Waits for ship" (WX-504 merged, the departure's ask open), "A ship
# failed" (WX-504's train failed its live check, its ask offering rollback and rollforward), "Preflight failed" (a
# rollforward on that train, then WX-505's train stopped by its preflight). `upto` ends the replay after that scenario.
SHIP_YML = """smoke:
  - {url: 'https://api.wexby.test/health', status: 200}
preflight:
  runs:
    - {name: migrations-check, run: 'bash scripts/migrations.sh', limit_s: 600, wait_min: 30}
"""
SHIP_STEPS = ("Nothing to ship", "Waits for ship", "A ship failed", "Preflight failed")
SHIP_CONNECTIONS = ("board: {kind: multica, workspace: wexby, control: WX-999, writes: true}\n"
                    "git: {kind: github, repos: [wexby/api, wexby/web], writes: true}\n")


class ShipBoard(FakeBoard):
    """The board's side: the requests filed, and each word said on them, in time; it takes every comment."""

    def __init__(self, at):
        self.at, self.said, self.comments = at, [], []

    def events(self, since, until=None):
        return [e for e in self.said if since <= e.at and (until is None or e.at < until)]

    def comment(self, ref, text, mention=()):
        self.comments.append((ref, text))
        return f"c-{len(self.comments)}"

    def new(self, m: float, key: str) -> None:
        self.said.append(Event("board", "issue.created", self.at(m), key, OWNER, {"title": f"Request {key}",
                                                                                  "impact": "C", "status": "todo"},
                               id=f"board:new:{key}"))

    def say(self, m: float, key: str, text: str, by: Actor = RELEASER) -> None:
        self.said.append(Event("board", "issue.comment", self.at(m), key, by, {"text": text}, id=f"board:said:{m}"))


def make_trains(folder: Path, led, upto: str = SHIP_STEPS[-1], start: datetime | None = None):
    """Replay the ship path into `led` over the rules in `folder` (the default pack with this team's people, its
    connections and SHIP_YML) up to the scenario `upto`; returns (policy, the time of the last pass)."""
    from test_integrator_shipper import Forge
    d = folder / ".mandately"
    if not d.exists():
        shutil.copytree(core_policy.DEFAULT_PACK, d)
        (d / "people.yml").write_text(PEOPLE)
        (d / "connections.yml").write_text(SHIP_CONNECTIONS)
        (d / "ship.yml").write_text(SHIP_YML)
    pol = core_policy.load(d)
    ends = dict(zip(SHIP_STEPS, (20, 33, 50, 66)))                              # the scenario's last pass, in minutes
    t0 = start or datetime.now(timezone.utc).replace(second=0, microsecond=0) - timedelta(minutes=ends[upto] + 1)
    at = lambda m: t0 + timedelta(minutes=m)                                    # noqa: E731
    board, forge, live = ShipBoard(at), Forge(), [200]
    bot = Actor("github-actions[bot]", "github-actions[bot]", "bot")

    def merged(repo: str, n: int, m: float, sha: str, issue: str) -> None:
        forge.head = sha
        forge.said.append(Event("git", "pr.merged", at(m), f"{repo}#{n}", BUILDER, {
            "repo": repo, "number": n, "title": f"{issue}: the change", "paths": ["src/x.py"], "merged_by": RELEASER.id,
            "sha": sha, "merged_sha": sha, "issue": issue, "issue_from": "title"}, id=f"git:{repo}:{n}:merged"))

    def deployed(repo: str, n: int, m: float, sha: str) -> None:
        forge.said.append(Event("git", "deploy.finished", at(m), f"{repo}/deployments/{n}", bot, {
            "repo": repo, "environment": "production", "sha": sha, "state": "success", "via": "deployment",
            "opened": at(m - 3).strftime("%Y-%m-%dT%H:%M:%SZ")}, id=f"git:deploy:{repo}:{n}"))

    def preflight(m: float, code: int, said: str) -> None:              # as `mand preflight` answers on the mark
        for ref, raw in led.marks(shipper.PREFLIGHT).items():
            led.set_mark(ref, json.dumps({**json.loads(raw), "started": at(m).isoformat(),
                                          "finished": at(m + 0.5).isoformat(), "exit": code, "said": said}))

    def run(m: float) -> None:
        watch.run_once(pol, led, board, forge, start=t0 - timedelta(minutes=5), now=at(m))

    fetch, shipper.fetch = shipper.fetch, lambda url, timeout=10: (live[0], "ok" if live[0] == 200 else "Bad gateway")
    try:
        for key in ("WX-501", "WX-504", "WX-505"):
            board.new(0, key)
        merged("wexby/api", 88, 5, "a1" * 20, "WX-501")                 # Nothing to ship: train 1 shipped
        board.say(10, "WX-501", "ship")
        run(12)
        preflight(13, 0, "migrations-check: 0 to apply")
        run(14)
        deployed("wexby/api", 1, 18, "a1" * 20)
        run(20)
        if upto == SHIP_STEPS[0]:
            return pol, at(20)
        merged("wexby/web", 95, 30, "b1" * 20, "WX-504")                # Waits for ship: the departure asks
        run(32)
        shipper.depart("WX-999", forge, pol, led, at(33), lambda ref, text, who, ask=None: ("c-departure", None))
        if upto == SHIP_STEPS[1]:
            return pol, at(33)
        board.say(40, "WX-504", "ship")                                 # A ship failed: its live check answered 502
        run(42)
        preflight(43, 0, "migrations-check: 0 to apply")
        run(44)
        deployed("wexby/web", 2, 48, "b1" * 20)
        live[0] = 502
        run(50)
        if upto == SHIP_STEPS[2]:
            return pol, at(50)
        board.say(55, "WX-504", "rollforward")                          # Preflight failed: train 3 stopped first
        run(56)
        live[0] = 200
        merged("wexby/api", 97, 60, "c1" * 20, "WX-505")
        board.say(62, "WX-505", "ship")
        run(64)
        preflight(65, 1, "migration 0042 drops a column the old release reads")
        run(66)
        return pol, at(66)
    finally:
        shipper.fetch = fetch


# `make_departed(folder, ledger, upto, start)` replays a pinned departure before its `ship` (ship.yml `pin` and a
# `candidate` row, core.shipper `_hold_for_pass`): WX-601 and WX-602 merged on wexby/web and WX-604 on wexby/api, the
# departure at minute 10 pins both repositories and asks the Minter for each release candidate, whose checks start on
# their boxes at minute 11; WX-603 merges on wexby/web after the pin, at minute 12. Its steps, each a scenario of the
# owner's look of 2026-11-22 (STK-4015): "Candidate checking" (both checks run), "Candidate passed" (both passed and the
# departure's ask is open) and "Candidate failed" (wexby/web's check FAILED, wexby/api's still runs). SHIP_SAID, no
# scenario of the screen's: after "Candidate passed", Bo says `ship all` on the ask and the train forms. KEPT is
# "Candidate passed" where the control issue WX-999 has a row on the ledger, so the departure's own transition there
# keeps when it ran (core.shipper `_hold_for_pass`, `#waits`), which the ask posted at minute 30 does not (STK-4026).
DEPARTED_STEPS = ("Candidate checking", "Candidate passed", "Candidate failed")
SHIP_SAID = "Ship said"
KEPT = "Departure kept"
REPINNED = "Repinned after one was asked"
DEPARTED_YML = "pin: true\ncandidate:\n  - {verify: 'bash check.sh', wait_min: 240}\n"
DEPARTED_BOXES = {"wexby/web": "mandately-0d22e6cedf", "wexby/api": "mandately-7a41c09b2e"}


class DepartBoard(ShipBoard):
    """The board's side for a departure: Ann and Bo, who hold `ship`, are on it, so the watch posts its ask."""

    def people(self):
        return [OWNER, RELEASER]


def make_departed(folder: Path, led, upto: str = DEPARTED_STEPS[0], start: datetime | None = None):
    """Replay the departure above into `led` over the rules in `folder` (the default pack with this team's people, its
    connections and DEPARTED_YML) up to the scenario `upto`; returns (policy, the time of the last pass)."""
    from test_integrator_shipper import Forge
    d = folder / ".mandately"
    if not d.exists():
        shutil.copytree(core_policy.DEFAULT_PACK, d)
        (d / "people.yml").write_text(PEOPLE)
        (d / "connections.yml").write_text(SHIP_CONNECTIONS)
        (d / "ship.yml").write_text(DEPARTED_YML)
    pol = core_policy.load(d)
    t0 = start or datetime.now(timezone.utc).replace(second=0, microsecond=0) - timedelta(minutes=31)
    at = lambda m: t0 + timedelta(minutes=m)                                    # noqa: E731
    board, forge = DepartBoard(at), Forge()

    def merged(repo: str, n: int, m: float, sha: str, issue: str) -> None:
        forge.head = sha
        forge.said.append(Event("git", "pr.merged", at(m), f"{repo}#{n}", BUILDER, {
            "repo": repo, "number": n, "title": f"{issue}: the change", "paths": ["src/x.py"], "merged_by": RELEASER.id,
            "sha": sha, "merged_sha": sha, "issue": issue, "issue_from": "title"}, id=f"git:{repo}:{n}:merged"))

    def box(unit: str) -> Row:                  # the candidate's box, as the Minter's pass keeps it
        name = f"{minter.CANDIDATE}{unit}"
        return led.get(f"box:{name}/1") or Row(f"box:{name}/1", "box", "up", at(11), at(11), refs=[f"git:{name}"])

    def started(unit: str, m: float) -> None:   # the check started on its box: its result is read by `until`
        want = minter.candidate_want(f"{minter.CANDIDATE}{unit}",
                                     json.loads(led.marks(minter.CANDIDATE)[f"{minter.CANDIDATE}{unit}"]))
        row = box(unit)
        row.data.update(name=DEPARTED_BOXES[unit], issue=want.issue, job={
            "key": want.key, "sha": want.sha, "started": at(m).isoformat(),
            "until": (at(m) + timedelta(seconds=want.timeout)).isoformat()})
        led.put(row)
        led.record(Transition(row.id, at(m), "up", "mandately", "bot", event=f"box:{want.key}#started:1",
                              verdict="record", rule="minter.started", data={"key": want.key, "n": 1},
                              reason=f"Started the check of {want.at} on box {DEPARTED_BOXES[unit]}"))

    def verdict(unit: str, m: float, passed: bool) -> None:     # as the Minter's pass records it
        row = box(unit)
        key = row.data["job"]["key"]
        row.data["verdict"] = {"key": key, "sha": row.data["job"]["sha"], "passed": passed,
                               "lines": [] if passed else ["`bash check.sh`, exit 1: 2 of 40 page checks failed."]}
        led.put(row)
        led.record(Transition(row.id, at(m), "up", "mandately", "bot", event=f"box:{key}#verdict", verdict="record",
                              rule="minter.verdict", reason=f"Verified on box: {'pass (exit 0)' if passed else 'FAIL (exit 1)'}"))

    def run(m: float) -> None:
        watch.run_once(pol, led, board, forge, start=t0 - timedelta(minutes=5), now=at(m))

    for key in ("WX-601", "WX-602", "WX-603", "WX-604", *(("WX-605",) if upto == REPINNED else ())):
        board.new(0, key)
    if upto == KEPT:
        led.put(Row("board:WX-999", "request", "todo", t0, t0))
    merged("wexby/web", 101, 3, "d1" * 20, "WX-601")
    merged("wexby/api", 102, 4, "e1" * 20, "WX-604")
    merged("wexby/web", 103, 5, "d2" * 20, "WX-602")
    run(8)
    shipper.depart("WX-999", forge, pol, led, at(10), lambda ref, text, who, ask=None: ("c-departure", None))
    started("wexby/web", 11)
    started("wexby/api", 11)
    merged("wexby/web", 104, 12, "d3" * 20, "WX-603")                   # after the pin: the next train's
    run(14)
    if upto == "Candidate checking":
        return pol, at(14)
    verdict("wexby/web", 25, upto not in ("Candidate failed", REPINNED))
    if upto not in ("Candidate failed", REPINNED):
        verdict("wexby/api", 26, True)
    run(30)
    if upto == REPINNED:                        # the api passes and is asked about alone; then a `repin` for the web
        verdict("wexby/api", 31, True)
        run(32)
        merged("wexby/api", 105, 33, "e2" * 20, "WX-605")
        board.say(34, "WX-999", "repin")
        run(36)
        return pol, at(36)
    if upto != SHIP_SAID:
        return pol, at(30)
    board.say(32, "WX-999", "ship all")
    run(34)
    return pol, at(34)


# --- open changes, judged by the merge check -------------------------------------------------------------------------
# `make_changes(folder, ledger, upto, start)` replays open pull requests on wexby/api through `watch.run_once` with a
# board and a git connection that write, as the merge check and the Integrator meet them (core.gate, core.integrator):
# the made history's git connection writes nothing, so it judges no change. Its steps, in order, each a scenario of the
# canvas's AppPullRequests: "Busy" (#96 waits for a `go`, #95 for the owner's go on a held path, #93 sent back twice,
# round 2 of 2, #98 waits for the Reviewer, #97 passed and its CI runs, #94 passed by the Reviewer and its CI runs,
# #91 green and waiting to land together with WX-35, which has no change yet; #92 merged alone and #90 on Bo's `go`), "A known
# red check" (sensitive.yml lists e2e-flaky as known red, red on #97 too, which it holds nothing of) and "Checks never
# started" (#99 passed, none of its checks started, and it was brought up to date once). `changes_rules(upto)` are the
# rules files each scenario's rules hold; `upto` ends the replay after that scenario. MORE is no canvas scenario: after
# Busy, #100 adds a credential name its issue's `keys:` lacks, #102 a held path its `scope:` lacks, the sizes of #101's
# files could not be read, Bo says `hold` on WX-21, so #96 is on hold, and #97's CI turns green and the forge refuses its
# merge, which the Integrator records with the forge's reason: the verdicts and the records the board's three leave out.
CHANGE_STEPS = ("Busy", "A known red check", "Checks never started")
MORE = "More verdicts"
CHANGE_PEOPLE = PEOPLE.replace("agents: [planner@wexby.test, builder@wexby.test, reviewer@wexby.test]\n",
                               "agents: [planner@wexby.test, builder@wexby.test, Reviewer]\n"
                               "aliases:\n  reviewer@wexby.test: Reviewer\n  Builder: builder@wexby.test\n")
KNOWN_RED = "known_red:\n  - {repo: wexby/api, check: e2e-flaky, issue: WX-30}\n"
MORE_SENSITIVE = "keys:\n  names: [STRIPE_SECRET_KEY]\nmax_blob_mb: 5\n"


def changes_rules(upto: str = CHANGE_STEPS[-1]) -> dict[str, str]:
    """The rules files of `make_changes` over the default pack: the team's people with the Reviewer, connections that
    write, class D merging on the Reviewer's pass, from "A known red check" on, e2e-flaky known red, and for MORE a
    credential name and the largest file sensitive.yml reads."""
    pack = core_policy.DEFAULT_PACK
    classes = (pack / "classes.yml").read_text().replace(
        "D: {name: internal and reversible, start: alone, merge: alone,",
        "D: {name: internal and reversible, start: alone, merge: review,")
    known = upto != MORE and CHANGE_STEPS.index(upto) >= CHANGE_STEPS.index("A known red check")
    return {"people.yml": CHANGE_PEOPLE, "connections.yml": SHIP_CONNECTIONS, "classes.yml": classes,
            "sensitive.yml": (pack / "sensitive.yml").read_text() + (KNOWN_RED if known else "")
            + (MORE_SENSITIVE if upto == MORE else ""),
            "agents/reviewer.md": "---\nname: Reviewer\nrole: Reviews each change before it merges.\n---\nReview it.\n"}


class ChangesBoard(ShipBoard):
    """The board's side for open changes: the requests filed with their class and consent, the Builder holding them,
    each word said on them, a review the Reviewer posts, and the agents a pass wakes."""
    capabilities = frozenset({"runs"})

    def __init__(self, at):
        super().__init__(at)
        self.woken: list[tuple[str, str, str]] = []

    def new(self, m: float, key: str, klass: str = "C", **more) -> None:
        self.said.append(Event("board", "issue.created", self.at(m), key, OWNER, {
            "title": f"{key}: {CHANGE_TITLES.get(key, 'the change')}", "status": "in_progress",
            "labels": [f"impact-{klass.lower()}"], "assignee": BUILDER.id, "assignee_type": "agent",
            "consent_block": "scope: wexby/api:src/\\*\nscope: wexby/api:infra/\\*\nkeys: none", **more},
                               id=f"board:new:{key}"))

    def people(self):
        return [OWNER, RELEASER, CARA, PLANNER, BUILDER, REVIEWER]

    def wake(self, ref, agent, text):
        self.woken.append((ref, agent, text))
        return f"w-{len(self.woken)}"


CHANGE_TITLES = {"WX-21": "Show the saved card", "WX-22": "Login copy", "WX-23": "Export orders as CSV",
                 "WX-24": "Pin the payments image", "WX-25": "Read the audit log", "WX-26": "Partial refund",
                 "WX-27": "Retry the webhook", "WX-28": "Upgrade the SDK", "WX-29": "Charge the card",
                 "WX-31": "Ship the price list", "WX-32": "Cache the build", "WX-33": "Pin the SDK's version",
                 "WX-34": "Name the retry in the log", "WX-35": "Read the SDK's new config"}


def make_changes(folder: Path, led, upto: str = CHANGE_STEPS[-1], start: datetime | None = None):
    """Replay open changes into `led` over the rules in `folder` (`changes_rules(upto)` over the default pack) up to
    the scenario `upto`; returns (policy, the time of the last pass)."""
    from test_integrator_shipper import Forge as Fake

    class Forge(Fake):
        """The forge, with the sizes of each change's files, and none for the heads in `unread`."""
        capabilities = Fake.capabilities | {"sizes"}
        unread: set = set()

        def sizes(self, repo, sha, paths):
            if sha in self.unread:
                raise RuntimeError("the forge did not answer")
            return {p: 100 for p in paths}
    d = folder / ".mandately"
    if not d.exists():
        shutil.copytree(core_policy.DEFAULT_PACK, d)
        (d / "agents").mkdir(exist_ok=True)
        for name, text in changes_rules(upto).items():
            (d / name).write_text(text)
    ends = {**dict(zip(CHANGE_STEPS, (20, 24, 38))), MORE: 30}                                # the scenario's last pass, in minutes
    t0 = start or datetime.now(timezone.utc).replace(second=0, microsecond=0) - timedelta(minutes=ends[upto] + 1)
    at = lambda m: t0 + timedelta(minutes=m)                                    # noqa: E731
    board, forge = ChangesBoard(at), Forge()

    def opened(n: int, m: float, sha: str, issue: str, paths=("src/x.py",)) -> None:
        title = f"{issue}: {CHANGE_TITLES[issue]}"
        forge.open[n] = {"ref": f"wexby/api#{n}", "repo": "wexby/api", "number": n, "sha": sha, "title": title,
                         "paths": list(paths), "issue": issue, "issue_from": "title", "author": BUILDER,
                         "author_type": "agent"}
        forge.said.append(Event("git", "pr.opened", at(m), f"wexby/api#{n}", BUILDER, {
            "repo": "wexby/api", "number": n, "title": title, "paths": list(paths), "issue": issue,
            "issue_from": "title", "head_sha": sha}, id=f"git:{n}:opened"))

    def pushed(n: int, m: float, sha: str) -> None:
        forge.open[n]["sha"] = sha
        forge.said.append(Event("git", "pr.head", at(m), f"wexby/api#{n}", Actor("github", "GitHub", "bot"),
                                {"repo": "wexby/api", "number": n, "sha": sha}, id=f"git:{n}:head:{sha}"))

    def reviewed(m: float, key: str, word: str, sha: str) -> None:
        board.said.append(Event("board", "issue.comment", at(m), key, REVIEWER,
                                {"text": review.text(word, sha, ["Say what the button does."] if word != review.PASS
                                                     else [])}, id=f"board:review:{m}"))

    def run(m: float):
        pol = core_policy.load(d)
        watch.run_once(pol, led, board, forge, start=t0 - timedelta(minutes=5), now=at(m))
        return pol

    for key, klass in (("WX-21", "C"), ("WX-22", "D"), ("WX-23", "E"), ("WX-24", "B"), ("WX-25", "E"), ("WX-26", "C"),
                       ("WX-27", "D"), ("WX-28", "E"), *((("WX-29", "E"), ("WX-31", "E"), ("WX-32", "E")) if upto == MORE else ())):
        board.new(0, key, klass)
    board.new(0, "WX-33", "E", metadata={"land_with": "WX-35"})                 # lands together with WX-35
    board.new(0, "WX-35", "E")
    board.new(0, "WX-34", "D")
    s = lambda c: c * 40                                                        # noqa: E731
    opened(90, 1, s("0"), "WX-26")                                              # Busy: merged on Bo's go
    opened(92, 1, s("2"), "WX-25")                                              # merged alone
    opened(93, 2, s("3"), "WX-22")                                              # sent back twice
    opened(95, 2, s("5"), "WX-24", ("infra/payments.tf",))                      # a held path: the owner's go
    opened(96, 3, s("6"), "WX-21")                                              # waits for a go
    opened(97, 3, s("7"), "WX-23")                                              # passed, its CI runs
    opened(98, 4, s("8"), "WX-27")                                              # waits for the Reviewer
    opened(94, 4, s("e"), "WX-34")                                              # the review passed, its CI runs
    opened(91, 4, s("d"), "WX-33")                                              # green, waits for WX-35's change
    forge.red[s("7")] = forge.red[s("e")] = ["ci: pending"]
    reviewed(4.5, "WX-34", review.PASS, s("e"))
    run(5)
    board.say(6, "WX-26", "go")
    reviewed(7, "WX-22", review.CHANGES, s("3"))
    run(8)
    for n, sha in list(forge.merged):                                           # GitHub reports the two merges
        title = forge.open.pop(n)["title"]
        forge.said.append(Event("git", "pr.merged", at(9), f"wexby/api#{n}", BUILDER, {
            "repo": "wexby/api", "number": n, "title": title, "paths": ["src/x.py"], "merged_by": "mandately",
            "sha": sha, "issue": title.split(":")[0], "issue_from": "title"}, id=f"git:{n}:merged"))
    pushed(93, 10, s("4"))
    run(11)
    reviewed(12, "WX-22", review.CHANGES, s("4"))
    pol = run(20)
    if upto == CHANGE_STEPS[0]:
        return pol, at(20)
    if upto == MORE:
        opened(100, 21, s("a"), "WX-29", ("src/pay.py",))                        # a credential name outside `keys:`
        forge.open[100]["files"] = [{"path": "src/pay.py", "status": "modified", "additions": 1,
                                     "patch": "@@ -1 +1,2 @@\n x = 1\n+key = env('STRIPE_SECRET_KEY')"}]
        opened(101, 21, s("b"), "WX-31", ("src/prices.py",))                     # its files' sizes unread
        forge.open[101]["files"] = [{"path": "src/prices.py", "status": "added", "additions": 1, "patch": "+x = 1"}]
        forge.unread = {s("b")}
        opened(102, 21, s("c"), "WX-32", (".github/workflows/ci.yml",))         # a held path outside `scope:`
        board.say(22, "WX-21", "hold")                                          # Bo's hold: #96 on hold
        forge.red[s("7")] = []                                                  # #97 green, and the forge refuses
        forge.refuse[s("7")] = "Base branch requires signed commits."           # its merge (core.integrator)
        return run(30), at(30)
    forge.red[s("7")] = ["ci: pending", "e2e-flaky: failure"]                   # A known red check: red on #97 too
    pol = run(24)
    if upto == CHANGE_STEPS[1]:
        return pol, at(24)
    opened(99, 25, s("9"), "WX-28")                                             # Checks never started: none of its
    forge.red[s("9")] = ["ci: expected", "lint: expected"]                      # checks started, behind its base
    forge.behind.add(s("9"))
    run(26)
    pol = run(38)                                                               # past change.unstarted_after_min
    return pol, at(38)


# --- issues, one in each of the canvas's AppIssue scenarios ----------------------------------------------------------
# `make_issues(folder, ledger)` replays, after `make_trains`' first scenario (WX-501 shipped on train 1, its live check
# passed), the work the issue page shows in each of the canvas's AppIssue scenarios, through `watch.run_once`: WX-60, a
# money request the Planner drafted, which waits for a release, with WX-61 under it building and WX-62 waiting on it
# ("Waits for a release", and "Read only" for Cara, who may not release); WX-70, given to the Planner on Bo's `draft`
# ("With the Planner", as core.dispatch `drafts` keeps it); WX-80, released, whose build WX-81's wexby/api#95 changes
# infra/payments.tf, a path sensitive.yml `go_paths` holds, so the merge check waits for the owner's go ("Held at the
# merge check"); and WX-501 ("Shipped"), with a Builder's follow-up run of 1.60 USD. With prices.yml `caps` in the rules,
# the day's spend reading runs after these runs, so a budget's `tasks_over` names WX-501 where that run passes its
# `task` cap, and WX-60 (0.40 USD) only where the cap is lower.
ISSUE_STEPS = ("Waits for a release", "With the Planner", "Held at the merge check", "Shipped", "Read only")
ISSUE_OF = dict(zip(ISSUE_STEPS, ("WX-60", "WX-70", "WX-80", "WX-501", "WX-60")))
REFUNDS = plans.Draft("epic", "B", "feature", "scope: wexby/api:api/refunds/*\nscope: wexby/web:admin/refunds/*\n"
                      "keys: none\nspend: up to 40 USD of agent runs", "a request that splits into builds",
                      "it moves customers' money", "customers asked for it", False,
                      "A partial refund reaches the customer's card and the order shows it")


def make_issues(folder: Path, led, start: datetime | None = None):
    """Replay the issues above into `led` over `make_trains`' rules in `folder`; returns (policy, the last pass's time)."""
    from conftest import no_filing
    from test_integrator_shipper import Forge
    pol, t = make_trains(folder, led, SHIP_STEPS[0], start and start - timedelta(minutes=21))
    pol = no_filing(pol)                        # filed after the first pass, without a project's outcome item
    at = lambda m: t + timedelta(minutes=m)                                     # noqa: E731
    board, forge = ShipBoard(at), Forge()
    n = [0]

    def said(m: float, kind: str, ref: str, by: Actor = RELEASER, **data) -> None:
        n[0] += 1
        board.said.append(Event("board", kind, at(m), ref, by, data, id=f"board:issues:{n[0]}"))

    said(1, "issue.created", "WX-60", title="Refund a partial order", impact="B", project="Refunds", status="todo")
    said(2, "issue.created", "WX-61", PLANNER, title="API: partial refund", parent="WX-60", impact="B",
         project="Refunds", status="todo")
    said(2, "issue.created", "WX-62", PLANNER, title="Admin: refund button", parent="WX-60", impact="B",
         project="Refunds", status="todo", metadata={"after": "WX-61"})
    said(3, "issue.comment", "WX-60", PLANNER, text=plans.draft_text("WX-60", REFUNDS, pol.classes["B"].name))
    said(3, "run.started", "WX-60/runs/p60", PLANNER, job_id="p60", request="WX-60", agent=PLANNER.id)
    said(3.5, "run.finished", "WX-60/runs/p60", PLANNER, job_id="p60", request="WX-60", agent=PLANNER.id,
         outcome="ok", minutes=12, usage=[{"model": "claude-opus-5-5", "input_tokens": 60000, "output_tokens": 8000}])
    said(4, "run.started", "WX-61/runs/r61", BUILDER, job_id="r61", request="WX-61", agent=BUILDER.id)
    said(4, "run.started", "WX-501/runs/f501", BUILDER, job_id="f501", request="WX-501", agent=BUILDER.id)
    said(4.5, "run.finished", "WX-501/runs/f501", BUILDER, job_id="f501", request="WX-501", agent=BUILDER.id,
         outcome="ok", minutes=30, usage=[{"model": "claude-opus-5-5", "input_tokens": 300000,
                                           "output_tokens": 20000}])
    said(5, "issue.created", "WX-70", title="Export orders as CSV", impact="C", status="todo")
    said(6, "issue.comment", "WX-70", text="draft")
    said(7, "issue.created", "WX-80", title="Retry a failed charge", impact="B", status="todo")
    said(8, "issue.comment", "WX-80", text="release")
    said(9, "issue.created", "WX-81", BUILDER, title="Retry the charge once", parent="WX-80", impact="B", status="todo")
    forge.open[95] = {"ref": "wexby/api#95", "repo": "wexby/api", "number": 95, "sha": "d9" * 20,
                      "title": "WX-81: retry the charge", "paths": ["infra/payments.tf"], "issue": "WX-81",
                      "issue_from": "title", "author": BUILDER, "author_type": "agent"}
    forge.said.append(Event("git", "pr.opened", at(10), "wexby/api#95", BUILDER, {
        "repo": "wexby/api", "number": 95, "title": "WX-81: retry the charge", "paths": ["infra/payments.tf"],
        "issue": "WX-81", "issue_from": "title", "head_sha": "d9" * 20, "author": BUILDER.id,
        "author_type": "agent"}, id="git:wexby/api:95:opened"))
    led.set_mark(spend.DAY, None)               # the day's spend reading runs again, after these runs (core.spend `run`)
    watch.run_once(pol, led, board, forge, start=t - timedelta(minutes=1), now=at(12))
    req = led.get("board:WX-70")                                    # given to the Planner, as core.dispatch keeps it
    req.data["drafting"] = {"agent": PLANNER.id, "name": PLANNER.name, "role": "Planner", "at": at(12).isoformat(),
                            "by": RELEASER.id, "word": "board:issues:7"}
    led.put(req)
    led.record(Transition(req.id, at(12), req.state, "mandately", "bot", from_state=req.state,
                          event="dispatch:draft:WX-70", verdict="record", rule="dispatch.draft",
                          reason="Gave WX-70 to Planner, as Planner, to draft it before its release, on "
                                 "bo@wexby.test's `draft`: 1 of 1 at once."))
    return pol, at(12)


# --- what waits for a person, as the watch keeps it ----------------------------------------------------------------
# `make_inbox(folder, ledger, scenario)` writes the rows and transitions the watch keeps for what waits on a person,
# through the core's own calls (core.engine `apply`, core.asks `opened`, `turned_away` and `track`), for each scenario
# of the canvas's AppInbox: "Five wait" (a held change's go that one issue waits on, the departure's `ship`, an agent's
# ask, a step for Ann with its command and a run that failed on the model's sign-in, with three releases the Planner
# drafted, and two earlier `go` answers on class C, so a rule is forming), "Nothing waits" (two pieces of work after
# an open one, which settle on their own), "Watch week" (Five wait; the fixture says `watch`), "Read only" (Five wait,
# read by Cara, who holds no right) and "An unposted ask" (Five wait, with the go ask the board did not take). The
# board's own "Release 3 ready" is the three releases.
INBOX_STEPS = ("Five wait", "Nothing waits", "Watch week", "Read only", "An unposted ask")
INBOX_CONNECTIONS = ("board: {kind: multica, workspace: wexby, control: WX-999, writes: true}\n"
                     "git: {kind: github, repos: [wexby/api, wexby/web]}\n")
INBOX_ASK = ("ASK (decide): Refunds over 200 EUR: who decides?\nWhy yours: the rules name no limit for refunds.\n\n"
             "Options:\n- `owner decides`: a refund over 200 EUR waits for the owner (recommended)\n"
             "- `support decides`: support refunds any amount\n\n"
             "If no answer: it waits.\nReply: `owner decides` or `support decides`.\n\n" + asks.TOOL_MARK)
INBOX_STEP = "op read op://shop/payments | ssh app 'cat > ~/payments.key'"


def _request(pol, led, key: str, at: datetime, title: str, route: dict, **data) -> Row:
    """A request the watch read from the board, with what intake keeps on its row (`route`, and the rest given)."""
    e = Event("board", "issue.created", at, key, OWNER, {"title": title, "impact": route["klass"], "status": "todo"},
              id=f"board:new:{key}")
    engine.apply(e, pol, led)
    row = led.get(f"board:{key}")
    row.data.update(route=route, **data)
    led.put(row)
    return row


def _route(start: str, kind: str = "request", klass: str = "C") -> dict:
    return {"kind": kind, "klass": klass, "read": "impact", "start": start,
            "holders": [OWNER.id, RELEASER.id], "wait": "none", "on": None}


def make_inbox(folder: Path, led, scenario: str = INBOX_STEPS[0], now: datetime | None = None):
    """Write what waits on Ann for `scenario` into `led` over the rules in `folder` (the default pack with this team's
    people and INBOX_CONNECTIONS); returns (policy, the time it was written at)."""
    d = folder / ".mandately"
    if not d.exists():
        shutil.copytree(core_policy.DEFAULT_PACK, d)
        (d / "people.yml").write_text(PEOPLE)
        (d / "connections.yml").write_text(INBOX_CONNECTIONS)
    pol = core_policy.load(d)
    at = now or datetime.now(timezone.utc).replace(microsecond=0)
    ago = lambda **kw: at - timedelta(**kw)                                  # noqa: E731
    bot = Actor("mandately", "Mandately", "bot")
    if scenario == "Nothing waits":
        _request(pol, led, "WX-761", ago(hours=5), "Refund API", _route("alone"))
        for key, title in (("WX-760", "Refund button"), ("WX-762", "Refund email")):
            _request(pol, led, key, ago(hours=4), title, _route("alone"), metadata={"after": "WX-761"})
        return pol, at
    drafted = {"by": PLANNER.id, "name": "Planner", "at": ago(hours=3).isoformat(), "playbook": "change", "klass": "C",
               "kind": "feature"}
    for key, title in (("WX-701", "Partial refunds for staff"), ("WX-702", "Refund reasons on the order"),
                       ("WX-703", "Refund confirmation email")):
        _request(pol, led, key, ago(hours=3), title, _route("release"), draft=drafted,
                 consent_check={"version": pol.version, "missing": [], "comment": None})
    _request(pol, led, "WX-710", ago(hours=2), "Show the saved card", _route("alone"))
    _request(pol, led, "WX-711", ago(hours=2), "Saved card on the receipt", _route("parent"), parent="WX-710")
    go = asks.Ask(ref="WX-710", needs="go", who=[OWNER.id, RELEASER.id],
                  what="WX-710's change touches what users see. It merges when you say go.",
                  why="The review passed at 8f3e2a1. A go here or on the pull request counts.",
                  options=[("go", "it merges once the merge check passes"),
                           ("hold", "it stays held, and nothing merges")],
                  recommended="go", if_no_answer="it waits. Nothing merges.")
    raised = Event("board", "issue.comment", ago(hours=2), "WX-710", bot, {}, id="board:gate-710")
    if scenario == "An unposted ask":
        asks.turned_away(go, raised, pol.rule("classes.C.merge"), "the board refused the post", ago(hours=2), led)
    else:
        asks.opened(go, raised, pol.rule("classes.C.merge"), "c-710", ago(hours=2), led)
    for n, key in enumerate(("WX-650", "WX-651")):                          # two earlier go answers on class C
        when = ago(days=3 - n)
        led.put(Row(id=f"board:{key}/asks/go{n}", kind="ask", state="answered", opened=when - timedelta(minutes=5),
                    updated=when, closed=when, outcome="go", owner="go", refs=[f"board:{key}"],
                    data={"needs": "go", "who": [OWNER.id], "rule": pol.rule("classes.C.merge"), "event": f"go{n}",
                          "comment": f"c-go{n}", "word": "go", "by": OWNER.id, "said_at": when.isoformat(),
                          "reply": f"say-go{n}", "reply_base": f"say-go{n}",
                          "waiting_since": (when - timedelta(minutes=6)).isoformat()}))
    asks.opened(asks.Ask(ref="WX-999", needs="ship", who=[OWNER.id, RELEASER.id],
                         what="Merged work waits for a `ship`: 4 requests.",
                         why="They are WX-681, WX-682, WX-683 and WX-684, class C work, merged and not deployed.",
                         options=[("ship all", "Mandately deploys all the merged work that waits when you answer")],
                         recommended="ship all", if_no_answer="nothing is deployed, and the merged work waits."),
                Event("board", "departure", ago(hours=16), "WX-999", bot, {}, id="departure:1"),
                pol.rule("classes.C.ship"), "c-departure", ago(hours=16), led)
    _request(pol, led, "WX-730", ago(hours=1), "Refunds over 200 EUR", _route("alone", klass="B"))
    e = Event("board", "issue.comment", ago(minutes=40), "WX-730", BUILDER, {"text": INBOX_ASK}, id="board:ask-730")
    asks.track(e, engine.apply(e, pol, led), pol, led)
    led.put(Row(id="board:WX-740", kind="step", state="opened", opened=ago(days=1), updated=ago(days=1),
                data={"step_id": "WX-740", "request": "WX-701", "person": OWNER.id, "reply": "done",
                      "expected": "saved", "what": "Rotate the payment provider's key.", "command": INBOX_STEP}))
    _request(pol, led, "WX-750", ago(hours=3), "Order emails", _route("alone", klass="D"),
             signin={"at": ago(hours=3).isoformat(), "event": "run-750", "agent": "Builder", "comment": None})
    return pol, at


# --- incidents, made by the watch --------------------------------------------------------------------------------------
# `make_incidents(folder, ledger, upto, start)` replays incidents through `watch.run_once` with two alerts sources (Sentry
# and Grafana, core.incidents) and a board that files each incident's issue for Ops, as the watch meets them. Its steps,
# each a scenario of the canvas's AppIncidents: "A shift stands" (a critical Sentry alert raised the default pack's `sev1`
# shift and stays untriaged, as the board refused its triage note; a Grafana alert whose fix WX-59 is in review; one that
# stopped firing, watched 2 quiet passes and resolved), then "No incident" (the three issues closed, the fix merged and
# shipped, so the deploy live when its incident opened failed: 1 of 2 deploys this week), then "Some closed" (two new
# alerts fire, an error from Sentry and a warning from Grafana, while the three stay closed). "No alert source" is the
# "No incident" ledger read with rules that name no alerts source.
INCIDENT_STEPS = ("A shift stands", "No incident", "Some closed")
INCIDENT_CONNECTIONS = ("board: {kind: multica, workspace: wexby, control: WX-999, writes: true}\n"
                        "git: {kind: github, repos: [wexby/api, wexby/web]}\n"
                        "alerts:\n  - {kind: sentry, org: wexby, url: https://de.sentry.io, environment: production}\n"
                        "  - {kind: grafana, url: https://wexby.grafana.net}\n")
OPS = Actor("multica-agent:a-ops", "Ops", "agent")


class Firing:
    """An alerts source in memory: what fires now (adapters.base `Alerts`)."""

    def __init__(self, name: str):
        self.name, self.now = name, []

    def firing(self) -> Reading:
        return Reading(list(self.now), 3)

    def cleared(self, since, until):
        return []


class IncidentBoard(FakeBoard):
    """The board's side: the issues it files (each created on it), the words and closings said on them in time, and a
    triage note it refuses for the alert `refuse` names."""
    capabilities = frozenset({"issues"})

    def __init__(self, at, refuse: str):
        self.at, self.refuse, self.held, self.filed, self.posted = at, refuse, [], [], []
        self.clock = at(0)

    def events(self, since, until=None):
        return [e for e in self.held if since <= e.at and (until is None or e.at < until)]

    def people(self):
        return [OWNER, RELEASER, CARA, OPS]

    def comment(self, ref, text, mention=()):
        if self.refuse in text:
            raise RuntimeError("502 from the board")
        self.posted.append((ref, text))
        return f"c-{len(self.posted)}"

    def file_issue(self, title, description, project=None, assignee=None, metadata=None, parent=None):
        key = f"WX-{100 + len(self.filed)}"
        self.filed.append(key)
        self.held.append(Event("board", "issue.created", self.clock + timedelta(seconds=1), key, OPS,
                               {"title": title, "status": "todo", "impact": "E", "assignee": assignee,
                                "assignee_type": "agent" if assignee else None}, id=f"{key}:created"))
        return key

    def set_metadata(self, ref, metadata):
        return None

    def new(self, m: float, key: str, **data) -> None:
        self.held.append(Event("board", "issue.created", self.at(m), key, OWNER, {"title": f"Request {key}",
                                                                                  "impact": "C", "status": "todo",
                                                                                  **data}, id=f"board:new:{key}"))

    def done(self, m: float, key: str) -> None:
        self.held.append(Event("board", "issue.status", self.at(m), key, OWNER, {"from": "todo", "to": "done"},
                               id=f"board:done:{key}"))


def make_incidents(folder: Path, led, upto: str = INCIDENT_STEPS[0], start: datetime | None = None):
    """Replay incidents into `led` over the rules in `folder` (the default pack with this team's people and
    INCIDENT_CONNECTIONS) up to the scenario `upto`; returns (policy, the time of the last pass)."""
    d = folder / ".mandately"
    if not d.exists():
        shutil.copytree(core_policy.DEFAULT_PACK, d)
        (d / "people.yml").write_text(PEOPLE)
        (d / "connections.yml").write_text(INCIDENT_CONNECTIONS)
    pol = core_policy.load(d)
    ends = dict(zip(INCIDENT_STEPS, (12, 24, 28)))                                  # the scenario's last pass, in minutes
    t0 = start or datetime.now(timezone.utc).replace(second=0, microsecond=0) - timedelta(minutes=ends[upto] + 1)
    at = lambda m: t0 + timedelta(minutes=m)                                    # noqa: E731
    board = IncidentBoard(at, "Checkout errors")
    sentry, grafana = Firing("sentry"), Firing("grafana")
    sources = [(sentry, incidents.Settings("sentry", resolve_after=2)),
               (grafana, incidents.Settings("grafana", resolve_after=2))]

    def alert(key: str, name: str, severity: str, m: float) -> Alert:
        return Alert(key=key, name=name, severity=severity, summary=f"{name}, for 5 minutes",
                     labels={"environment": "production"}, links=[], started=at(m), ended=None)

    def git(kind: str, ref: str, m: float, **data) -> None:
        engine.apply(Event("git", kind, at(m), ref, BUILDER, data, id=f"git:{kind}:{ref}"), pol, led)

    def run(m: float, first: bool = False) -> None:
        board.clock = at(m)
        watch.run_once(pol, led, board, start=at(-5) if first else None, now=at(m), alerts=sources,
                       control_issue="WX-999")

    board.new(0, "WX-999")                                              # the control issue
    git("pr.opened", "wexby/api#50", 0, repo="wexby/api", number=50, paths=["src/x.py"])
    git("pr.merged", "wexby/api#50", 0.5, repo="wexby/api", number=50, paths=["src/x.py"], sha="d1" * 20,
        merged_sha="d1" * 20)
    git("deploy.finished", "wexby/api/deployments/1", 1, repo="wexby/api", environment="production", sha="d1" * 20,
        state="success", commits=[{"sha": "d1" * 20}])                  # live when the alerts fire
    sentry.now = [alert("checkout-errors", "Checkout errors over 2%", "critical", 1.5)]
    grafana.now = [alert("webhook-retries", "Webhook retries piling up", "warning", 1.5),
                   alert("login-slow", "Login slow", "warning", 1.5)]
    run(2, first=True)                                                  # three incidents, filed WX-100 to WX-102
    webhook = next(r.data["issue"] for r in incidents.incidents(led) if r.data["key"] == "webhook-retries")
    grafana.now = grafana.now[:1]                                       # Login slow stops firing
    board.new(4, "WX-59", metadata={"fixes_incident": webhook})         # Ops files the fix
    run(5)
    git("pr.opened", "wexby/api#60", 6, repo="wexby/api", number=60, paths=["src/hooks.py"], issue="WX-59")
    run(8)
    run(12)                                                             # Login slow: 2 quiet passes, resolved
    if upto == INCIDENT_STEPS[0]:
        return pol, at(12)
    sentry.now, grafana.now = [], []                                    # No incident: each closed, the fix shipped
    git("pr.merged", "wexby/api#60", 14, repo="wexby/api", number=60, paths=["src/hooks.py"], issue="WX-59",
        sha="d2" * 20, merged_sha="d2" * 20)
    git("deploy.finished", "wexby/api/deployments/2", 16, repo="wexby/api", environment="production", sha="d2" * 20,
        state="success", commits=[{"sha": "d2" * 20}], direction="ahead", previous_sha="d1" * 20)
    for m, key in enumerate(board.filed):
        board.done(17 + m, key)
    board.done(20, "WX-59")
    run(21)
    run(24)
    if upto == INCIDENT_STEPS[1]:
        return pol, at(24)
    sentry.now = [alert("search-timeouts", "Search timeouts", "error", 25)]     # Some closed: two open again
    grafana.now = [alert("queue-lag", "Queue lag over 5 minutes", "warning", 25)]
    run(26)
    run(28)
    return pol, at(28)

# --- the admission queue, kept by dispatch ----------------------------------------------------------------------------
# `make_starting(folder, ledger, upto, start)` replays the live admission (core.dispatch with selection.yml's admission
# rows) through `watch.run_once` with Multica's board as tests/test_plan_dispatch.py fakes it: requests filed, released
# by Ann, planned by the Planner's `plan` tool into one item for the Builder, admitted or not by the rows and given to
# the Builder. Each is filed before the first pass, so selection.yml's `filing` rows check only its consent. Each scenario
# is one of the canvas's AppStarting: "Busy" (a request that held the WIP's slot 90 minutes and closed, one that holds
# it since, one expedite, one next behind the WIP, one waiting on another, one held because a row needs a fact
# Mandately cannot read), "Nothing waits" (every released request holds a slot), "Hold stands" (Busy, then
# Ann's `hold` on the control issue) and "Outside the window" (the one window shut today and at the passes: only the
# expedite request starts). The board's clock starts at `start` (150 minutes ago by default), so the page reads
# the slots as held now: the last pass about 25 minutes ago.
START_STEPS = ("Busy", "Nothing waits", "Hold stands", "Outside the window")
STARTING_CONTROL = "WX-999"
STARTING_PEOPLE = """\
format: 1
owner: [ann@wexby.test]
roles:
  release: [bo@wexby.test, ann@wexby.test]
  go: [bo@wexby.test]
  ship: [bo@wexby.test]
agents: [multica-agent:a-planner, multica-agent:a-builder, multica-agent:a-tester, mandately@wexby.example]
"""
STARTING_CONNECTIONS = f"board: {{kind: multica, workspace: wexby, control: {STARTING_CONTROL}, writes: true}}\n"
STARTING_ROLES = {"builder.md": "---\nname: Builder\ndoes: Builds each item.\nmay: [build, ask]\nidentity: {agent: Builder}"
                                "\ncapacity: 3\n---\nIt builds.\n",
                  "planner.md": "---\nname: Planner\ndoes: Plans.\nmay: [plan, file, ask]\nidentity: {agent: Planner}"
                                "\ncapacity: 2\n---\nIt plans.\n"}


def starting_rules(upto: str, today: datetime | None = None) -> str:
    """selection.yml for the scenario `upto`: test_plan_dispatch's admission rows (A1 to A16), with an `unasked` row a
    request's class cannot be read from when the board names no filer, a WIP of 1 (Nothing waits: 5) and a window every day, or, Outside the window,
    only on a day that is neither the board's first pass (a Monday) nor `today`."""
    from test_plan_dispatch import ADMIT_ROWS
    days = [d for d in selection.DAYS if d not in ("mon", (today or datetime.now(timezone.utc)).strftime("%a").lower())]
    params = {"timezone": "UTC", "wip": 5 if upto == "Nothing waits" else 1, "expedite_limit": 1,
              "windows": [{"days": [days[0]], "from": "08:00", "to": "20:00"}] if upto == "Outside the window"
              else [{"days": "daily", "from": "00:00", "to": "24:00"}],
              "unasked": [{"project": "Internal product", "title_prefix": "Shipping", "class": "fixed_date",
                           "creator": "ann@wexby.test"}]}
    rows = {t: [{"when": [], "then": spec["verdicts"][-1 if t == "expedite_ask" else 0], "why": "not read here"}]
            for t, spec in selection.TABLES.items()}
    return yaml.safe_dump({**rows, **ADMIT_ROWS, "params": params}, sort_keys=False)


def make_starting(folder: Path, led, upto: str = START_STEPS[0], start: datetime | None = None):
    """Replay the admission into `led` over the rules in `folder` (the default pack with STARTING_PEOPLE, its
    connections, roles and `starting_rules(upto)`) to the scenario `upto`; returns (policy, the time of the last pass)."""
    import fake_http
    from test_plan_dispatch import Board, connect, planner_call
    d = folder / ".mandately"
    if not d.exists():
        shutil.copytree(core_policy.DEFAULT_PACK, d)
        (d / "people.yml").write_text(STARTING_PEOPLE)
        (d / "connections.yml").write_text(STARTING_CONNECTIONS)
        (d / "selection.yml").write_text(starting_rules(upto, start))
        for name, text in STARTING_ROLES.items():
            (d / "roles" / name).write_text(text)
    pol, register = core_policy.load(d), roles.load(d)
    t0 = start or datetime.now(timezone.utc).replace(second=0, microsecond=0) - timedelta(minutes=150)
    members = [{"user_id": "u-ann", "email": "Ann@wexby.test", "name": "Ann Smith"},
               {"user_id": "u-bo", "email": "bo@wexby.test", "name": "Bo Lind"}]

    class StartBoard(Board):
        def _read(self, parts, q):
            if "/".join(parts) == f"api/workspaces/{fake_http.WS}/members":
                return members
            return super()._read(parts, q)

    was, fake_http.T0 = fake_http.T0, t0                      # the board's clock: minutes after `t0`
    try:
        b = StartBoard()
        b.issues["WX-7"]["status"] = "cancelled"            # the fake's own first issue: not this replay's
        b.file("Mandately control", "Levers.", {"mandately": "control"}, ("member", "u-ann"), key=STARTING_CONTROL,
               status="todo")

        def request(title: str, metadata: dict | None = None) -> str:
            key = b.file(title, f"{title}.\n\n## Consent\nscope: wexby/api:src/*\nkeys: none\n",
                         {"impact": "C", **(metadata or {})}, ("member", "u-ann"), status="todo")
            b.say(key, "release")
            b.run(key, f"t-plan-{key}", "a-planner")
            r = planner_call(pol, register, b, {"issue": key, "items": [{"title": f"{title}: build it",
                                                                           "brief": "Build it.", "role": "Builder"}]},
                             task=f"t-plan-{key}")
            assert not r["isError"], r
            b.run(key, f"t-plan-{key}", "a-planner", done=True)
            return key

        def run(first: bool = False) -> datetime:
            b.tick()
            now = t0 + timedelta(minutes=b.clock)
            watch.run_once(pol, led, connect(b, "mul_mand"), start=t0 - timedelta(minutes=5) if first else None,
                           now=now, roles=register, control_issue=STARTING_CONTROL)
            return now

        if upto in ("Nothing waits", "Outside the window"):  # one pass, about when Busy's last ran
            request("Coupon codes")
            request("Export orders as CSV") if upto == "Nothing waits" else request("VAT rounding", {"class": "expedite"})
            b.tick(140)
            return pol, run(first=True)
        done = request("Gift cards")                        # holds the WIP's one slot 90 minutes, then closes
        first = request("Coupon codes")
        request("VAT rounding", {"class": "expedite"})
        request("Export orders as CSV")
        request("Rate-limit the login", {"after": first})
        shipping = request("Shipping zones")
        b.issues[shipping]["creator_id"] = None             # the board names no filer: the `unasked` row's class is unread
        run(first=True)
        b.tick(88)
        b.move(done, "done")
        b.move(next(k for k, i in b.issues.items() if i["parent_issue_id"] == f"id-{done}"), "done")
        now = run()
        if upto == "Hold stands":
            b.say(STARTING_CONTROL, "hold")
            now = run()
        return pol, now
    finally:
        fake_http.T0 = was


# --- Flows > Loops (STK-3726, the canvas's AppLoops): every loop with its runs, as the watch and the scheduler keep them --
# `make_loops` drives the default pack's `after` row through the watch (an item released after an issue that closed
# before the row first ran: recorded, nobody woken; two items woken once the issue they came after closes) and runs two
# jobs through the queue (`report` done in 14 s; `leaks` failed with what it printed last).
LOOP_CONNECTIONS = ("board: {kind: multica, workspace: wexby, control: WX-999, writes: true}\n"
                    "git: {kind: github, repos: [wexby/api, wexby/web]}\n")
LOOP_LINE = "Ready to release (impact C)"
LEAKS_SAID = "Reading 3 transcripts\nThe leak check could not read runs/wx-31.jsonl: permission denied"


class LoopBoard(FakeBoard):
    """The board's side: issues filed with their `after`, the words and closings said on them in time, and the
    Builder's runs it starts (`wake`)."""
    capabilities = frozenset({"issues", "runs"})

    def __init__(self, at):
        self.at, self.held, self.woken, self.posted = at, [], [], []

    def events(self, since, until=None):
        return [e for e in self.held if since <= e.at and (until is None or e.at < until)]

    def people(self):
        return [OWNER, RELEASER, CARA, BUILDER]

    def wake(self, ref, agent, text):
        self.woken.append((ref, agent, text))
        return f"w{len(self.woken)}"

    def comment(self, ref, text, mention=()):
        self.posted.append((ref, text))
        return f"c{len(self.posted)}"

    def move_issue(self, ref, status):
        return None

    def set_metadata(self, ref, metadata):
        return None

    def new(self, m: float, key: str, after: str | None = None) -> None:
        self.held.append(Event("board", "issue.created", self.at(m), key, OWNER, {
            "title": f"Request {key}", "description": LOOP_LINE, "impact": "C", "status": "todo", "assignee": BUILDER.id,
            "assignee_type": "agent", "metadata": {"after": after} if after else {}}, id=f"board:new:{key}"))

    def say(self, m: float, key: str, text: str) -> None:
        self.held.append(Event("board", "issue.comment", self.at(m), key, RELEASER, {"text": text},
                               id=f"board:say:{key}:{m}"))

    def done(self, m: float, key: str) -> None:
        self.held.append(Event("board", "issue.status", self.at(m), key, OWNER, {"from": "todo", "to": "done"},
                               id=f"board:done:{key}"))


def make_loops(folder: Path, led, start: datetime | None = None):
    """Runs of the loops into `led` over the rules in `folder` (the default pack with this team's people and
    LOOP_CONNECTIONS); returns (policy, the time of the last pass and run). The filing check is off: the items are
    filed after the first pass without a project (conftest `no_filing`)."""
    from conftest import no_filing
    d = folder / ".mandately"
    if not d.exists():
        shutil.copytree(core_policy.DEFAULT_PACK, d)
        (d / "people.yml").write_text(PEOPLE)
        (d / "connections.yml").write_text(LOOP_CONNECTIONS)
    pol = no_filing(core_policy.load(d))
    t0 = start or datetime.now(timezone.utc).replace(second=0, microsecond=0) - timedelta(minutes=31)
    at = lambda m: t0 + timedelta(minutes=m)                                    # noqa: E731
    board = LoopBoard(at)

    def run(m: float, first: bool = False) -> None:
        watch.run_once(pol, led, board, start=at(-5) if first else None, now=at(m), control_issue="WX-999")

    board.new(0, "WX-999")                                              # the control issue
    board.new(0, "WX-20")
    board.done(1, "WX-20")                                              # closed before the row first ran
    board.new(1, "WX-21", after="WX-20")
    board.say(2, "WX-21", "release")
    run(3, first=True)                                                  # WX-21: recorded, nobody woken
    board.new(4, "WX-30")
    for key in ("WX-31", "WX-32"):
        board.new(5, key, after="WX-30")
        board.say(6, key, "release")
    run(8)
    board.done(10, "WX-30")
    run(12)                                                             # WX-31 and WX-32 woken
    jobs = {j.name: j for j in core_schedule.load(d)}
    due = core_schedule.last_due(jobs["report"], at(30))
    clock = iter([due, due + timedelta(seconds=14)])
    queue.fire(led, jobs["report"], due, lambda argv: (0, "The week is written."), lambda: next(clock))
    clock = iter([at(29), at(29) + timedelta(seconds=40)])
    queue.fire(led, jobs["leaks"], core_schedule.last_due(jobs["leaks"], at(29)), lambda argv: (1, LEAKS_SAID),
               lambda: next(clock))
    return pol, at(30)


# --- spend, read by the watch's daily reading ---------------------------------------------------------------------------
# `make_spend(folder, ledger, upto, now)` leaves this month's spend as the watch's daily reading keeps it (core.spend), in
# each scenario of the canvas's AppSpend: "Warned" (the `agents` budget at 412 of its 500 USD cap, past its 80% warn line:
# a 300 USD OpenRouter bill and 112 USD of the agents' runs, so one ask went to the owner on an issue filed for it) and
# "Past its cap" (512 of 500: the bill 100 USD more). In both, `boxes` counts the Haiku runs only (open), `ci` counts no
# run and no connection names it (no source), the GitHub Actions bill feeds no budget (not used by the rules), WX-56's
# runs pass the 10 USD task cap (one ask on WX-56), two runs used a model prices.yml does not list, and one seat is
# covered by credits.
SPEND_STEPS = ("Warned", "Past its cap")


SPEND_CONNECTIONS = ("board: {kind: multica, workspace: wexby, control: WX-999, writes: true}\n"
                     "git: {kind: github, repos: [wexby/api, wexby/web]}\n"
                     "spend:\n  - {kind: openrouter, budgets: {agents: key-agents}}\n  - {kind: github_actions}\n")


SPEND_PRICES = (core_policy.DEFAULT_PACK / "prices.yml").read_text() + (
    "caps:\n  agents: {month: 500, task: 10, warn: 0.8}\n  boxes: {month: 100, models: [claude-haiku-5-5]}\n"
    "  ci: {month: 50, runs: false}\n"
    "subscriptions:\n  claude-team: {list: 150, covered_by: startup credits, plan: Team, "
    "source: \"https://claude.com/pricing\", as_of: 2026-11-01}\n")


class Router:
    """An OpenRouter-like spend connection in memory: one key's bill for the month so far (adapters.base `Spend`)."""
    name, limits = "openrouter", False

    def __init__(self, cost: float):
        self.budgets, self.cost = {"agents": "key-agents"}, cost

    def usage(self, since, until):
        return [Bill("key-agents", since, until, self.cost, "USD")]

    def set_limit(self, key, amount):
        raise NotImplementedError


def make_spend(folder: Path, led, upto: str = SPEND_STEPS[0], now: datetime | None = None):
    """This month's spend in `led` over the rules in `folder` (the default pack with this team's people,
    SPEND_CONNECTIONS and SPEND_PRICES) for the scenario `upto`; returns (policy, the time of the pass)."""
    d = folder / ".mandately"
    if not d.exists():
        shutil.copytree(core_policy.DEFAULT_PACK, d)
        (d / "people.yml").write_text(PEOPLE)
        (d / "connections.yml").write_text(SPEND_CONNECTIONS)
        (d / "prices.yml").write_text(SPEND_PRICES)
    pol = core_policy.load(d)
    now = now or datetime.now(timezone.utc).replace(microsecond=0)
    first, _ = spend.month_of(now)
    base = first + (now - first) / 2                                    # inside this month, whatever today is
    at = lambda s: base + timedelta(seconds=s)                          # noqa: E731
    board = IncidentBoard(at, "nothing it refuses")

    def ran(n: int, cost: float | None, issue: str, model: str = "claude-opus-5-5") -> None:
        led.put(Row(id=f"board:{issue}/runs/r{n}", kind="run", state="done", opened=at(n), updated=at(n + 1),
                    closed=at(n + 1), cost=cost, outcome="done", refs=[f"board:{issue}"],
                    data={"usage": [{"model": model, "input_tokens": 1}]}))
    work = [f"WX-{60 + k}" for k in range(10)]
    for key in ("WX-999", "WX-56", "WX-58", *work):
        board.new(0, key)
    ran(1, 14.2, "WX-56")                                               # past the 10 USD task cap
    for k, key in enumerate(work):
        ran(10 + 2 * k, 9.0, key)                                       # 90 USD, each task under its cap
    ran(3, 7.8, "WX-58", "claude-haiku-5-5")                            # the only run `boxes` counts
    ran(5, None, "WX-60", "gpt-9")                                      # no price in prices.yml: no cost
    ran(7, None, "WX-58", "gpt-9")
    watch.run_once(pol, led, board, start=first - timedelta(days=1), now=now,
                   spending=[Router(400.0 if upto == "Past its cap" else 300.0)], control_issue="WX-999")
    return pol, now


# --- the runner, its zones, its jobs, seats and test boxes ------------------------------------------------------------
# `make_runner(folder, ledger, upto, start)` keeps what Agents > Runner reads (cli/runner_page.py) through each part's own
# code, for the canvas's three AppRunner scenarios: the isolation check (runner/isolation.py `check` over a Docker in
# memory, kept as `mand runner check` keeps it, cli/runner.py `mark_of`) "Clean" six minutes ago, "Findings" (the
# Docker socket in builders, a credentials folder in ops) or "Never run"; and in each, three zones in zones.yml, the
# jobs the runner took (runner/jobs.py `Runner`: a build that runs now, a review done, a build refused because its zone
# does not list PAYMENT_API_KEY), the board's own runs on two seats in routing.yml, one stopped by its seat's limit
# (core.seats `record`), a test box the Minter made for a change, and Ann's own box, up (core.personal `run_once` over
# fake_cloud.py). The board's runs are no job of the runner's, so the screen leaves them out.
RUNNER_STEPS = ("Clean", "Findings", "Never run")


RUNNER_ZONES = """zones:
  builders:
    match: {label: zone=builders}
    keys: [ANTHROPIC_API_KEY]
    writes: [/work]
  reviewers:
    match: {label: zone=reviewers}
    keys: [ANTHROPIC_API_KEY]
  ops:
    match: {name: "ops-*"}
    keys: [HCLOUD_TOKEN]
    writes: [/work]
"""


RUNNER_ROUTING = """seats:
  build: [Builder]
  review: [Reviewer, Planner]
lend:
  - {from: review, to: build, max_hours: 5}
"""


RUNNER_PRICES_SEATS = """subscriptions:
  build: {list: 100, source: "https://claude.com/pricing", as_of: 2026-11-01}
  review: {list: 100, billed: 0, covered_by: the company plan, source: "https://claude.com/pricing", as_of: 2026-11-01}
"""


RUNNER_BOX = "WX-90"            # Ann's own box's standing issue


def runner_rules(folder: Path) -> Path:
    """The default pack with this team's people, Ann's own box (up every day, all day), three zones, two seats and
    their prices, and a cloud for test boxes."""
    d = folder / ".mandately"
    if not d.exists():
        shutil.copytree(core_policy.DEFAULT_PACK, d)
        people = yaml.safe_load(PEOPLE)
        people["boxes"] = {OWNER.id: {"issue": RUNNER_BOX, "days": ["mon", "tue", "wed", "thu", "fri", "sat", "sun"],
                                      "start": "00:00", "stop": "23:59", "timezone": "UTC"}}
        (d / "people.yml").write_text(yaml.safe_dump(people, sort_keys=False))
        (d / "connections.yml").write_text(CONNECTIONS + "cloud: {kind: hetzner, max_hours: 3}\n")
        (d / "zones.yml").write_text(RUNNER_ZONES)
        (d / "routing.yml").write_text(RUNNER_ROUTING)
        prices = yaml.safe_load((d / "prices.yml").read_text())
        (d / "prices.yml").write_text(yaml.safe_dump({**prices, **yaml.safe_load(RUNNER_PRICES_SEATS)},
                                                     sort_keys=False))
    return d


class RunnerDocker:
    """`docker` as runner/isolation.py asks it, over containers in memory: `ps` by label or by name, and `inspect`."""

    def __init__(self, running: list[dict]):
        self.running = running

    def __call__(self, args):
        if args[:2] == ["ps", "-q"]:
            label = args[3].removeprefix("label=")
            return "\n".join(c["Id"] for c in self.running if label in c["Labels"])
        if args[0] == "ps":
            return "\n".join(f"{c['Id']} {c['Name'].lstrip('/')}" for c in self.running)
        return json.dumps([c for c in self.running if c["Id"] in args[1:]])


def _container(name: str, label: str | None, env=(), mounts=()) -> dict:
    return {"Id": f"id-{name}", "Name": f"/{name}", "Labels": [label] if label else [],
            "Config": {"Env": [f"{n}=made-up" for n in env]}, "HostConfig": {},
            "Mounts": [{"Type": "volume", "Source": s, "Destination": dst, "RW": True} for s, dst in mounts]}


class RunnerBoard(FakeBoard):
    """The board the runner reads each job's issue from (`history`), and Ann's own box's issue, which takes notes."""
    capabilities = frozenset({"issues"})

    def __init__(self, events: list[Event]):
        self.held, self.posted = events, []

    def history(self, ref):
        return [e for e in self.held if e.ref == ref]

    def comment(self, ref, text, mention=()):
        self.posted.append((ref, text))
        return f"c-{len(self.posted)}"


def make_runner(folder: Path, led, upto: str = RUNNER_STEPS[0], start: datetime | None = None):
    """Keep in `led` what Agents > Runner reads over the rules in `folder` (`runner_rules`) for the scenario `upto`;
    returns (policy, now): the last record about now, the isolation check six minutes before it."""
    from fake_cloud import FakeCloud
    from mandately.cli import runner as runner_cli
    from mandately.core import minter, personal, seats
    from mandately.runner import isolation, jobs, zones
    pol = core_policy.load(runner_rules(folder))
    now = start or datetime.now(timezone.utc).replace(microsecond=0)
    at = lambda m: now - timedelta(minutes=m)                                   # noqa: E731
    consent = "## Consent\nscope: wexby/api:src/*\nkeys: PAYMENT_API_KEY\n"
    issues = [Event("board", "issue.created", at(120), k, OWNER, {"title": t, "impact": "D", "status": "todo",
                                                                  "consent_block": consent.split("\n", 1)[1]},
                    id=f"runner:{k}") for k, t in (("WX-56", "Gift cards"), ("WX-47", "Coupon codes"),
                                                   ("WX-60", "Card payments"), (RUNNER_BOX, "Ann's box"))]
    for e in issues:
        engine.apply(e, pol, led)
    board = RunnerBoard(issues)
    # The board's own runs: the Builder's stops on the build seat's limit, which resets in three hours.
    reset = (now + timedelta(hours=3)).replace(minute=0, second=0)
    said = f"{reset.hour % 12 or 12}{'am' if reset.hour < 12 else 'pm'}"
    for agent, m, error in ((PLANNER, 90, None), (BUILDER, 30, f"You've hit your session limit · resets {said} (UTC)")):
        ref = f"WX-56/runs/r-{agent.name.lower()}"
        base = {"job_id": f"r-{agent.name.lower()}", "request": "WX-56", "agent": agent.id, "runner": "multica"}
        engine.apply(Event("board", "run.started", at(m + 20), ref, agent, base, id=f"{ref}:started"), pol, led)
        engine.apply(Event("board", "run.finished", at(m), ref, agent, {**base, "outcome": "failed" if error else "ok",
                                                                        **({"error": error} if error else {})},
                           id=f"{ref}:finished"), pol, led)
    seats.record(pol, led, at(29))
    spend.seats(pol, led, at(28))
    # The jobs the runner took: a review done, a build refused for its zone, then a build that runs now.
    named = zones.load(folder / ".mandately")
    times = iter(at(m) for m in (60, 50, 40, 35, 10, 5))
    runner = jobs.Runner(board, pol, led, jobs.LedgerJobs(led, clock=lambda: at(60)), ["agent"], name="shop-box",
                         env={"PATH": "/usr/bin", "ANTHROPIC_API_KEY": "made-up", "PAYMENT_API_KEY": "made-up"},
                         model_keys=("ANTHROPIC_API_KEY",), zones=tuple(named), run=lambda *_: 0,
                         clock=lambda: next(times))
    runner.take(jobs.Job.read({"id": "j-review-47", "issue": "WX-47", "agent": "Reviewer", "zone": "reviewers",
                               "scope": ["wexby/api:src/coupons.py"]}))
    runner.take(jobs.Job.read({"id": "j-build-60", "issue": "WX-60", "agent": "Builder", "zone": "builders",
                               "scope": ["wexby/api:src/pay.py"], "keys": ["PAYMENT_API_KEY"]}))
    build = jobs.Job.read({"id": "j-build-56", "issue": "WX-56", "agent": "Builder", "zone": "builders",
                           "scope": ["wexby/api:src/gift.py"]})
    engine.apply(runner._event("run.started", build, Actor("Builder", "Builder", "agent"), at(5)), pol, led)
    # A test box the Minter made for a change 72 minutes ago, up until its cap; Ann's own box, up.
    box = Row(id="box:wexby/api#61", kind="box", state=minter.UP, opened=at(75), updated=at(72), owner=minter.BOT.id,
              data={"id": "hz-61", "name": "wexby-api-61", "issue": "WX-61", "created": at(72).isoformat(),
                    "until": (at(72) + timedelta(hours=3)).isoformat()})
    led.put(box)
    cloud = FakeCloud(folder / "cloud")
    personal.run_once(pol.boxes, led, board, cloud, None, at(22))      # listed: the hours' edges before it are history
    up = Event("board", "issue.comment", at(21), RUNNER_BOX, OWNER, {"text": "up 8"}, id="runner:up")
    personal.track(up, engine.apply(up, pol, led), pol, led)
    for m in (20, 15, 10, 5, 2):
        personal.run_once(pol.boxes, led, board, cloud, None, at(m))
        cloud.settle()
    # The isolation check, as `mand runner check` keeps it, six minutes ago.
    if upto != "Never run":
        clean = upto == "Clean"
        docker = RunnerDocker([
            *(_container(f"builder-{n}", "zone=builders", ("ANTHROPIC_API_KEY",),
                         () if clean or n > 1 else (("/var/run/docker.sock", "/var/run/docker.sock"),))
              for n in (1, 2, 3)),
            _container("reviewer-1", "zone=reviewers", ("ANTHROPIC_API_KEY",)),
            _container("ops-1", None, ("HCLOUD_TOKEN",), () if clean else (("/home/ops/.aws", "/root/.aws"),))])
        led.set_mark("runner:isolation", runner_cli.mark_of(isolation.check(named, docker), at(6)))
    return pol, now


# --- a project whose block names an inventory, and its epic's matrix (Now > Projects, STK-3716) -------------------------
# `make_matrix(folder, ledger)` replays, through `watch.run_once`, the project App over the last four weeks: its block
# with five outcome items and an inventory, the epic WX-701 that carries the list and serves outcome 1, and the Planner's
# plan of four builds under it, so each item has a path of its own: done (WX-702, closed three weeks ago; WX-703, closed
# last week), in work (WX-704), waiting on WX-704 to close (WX-705), and one no plan item serves, which has no path. The
# Planner's matrix of outcome 1 names every build and leaves one cell blank (MATRIX_CELLS): the grid Projects draws, not
# full, and outcome items over time rising as the builds close.
MATRIX_ITEMS = ["Partial refunds reach the card", "Refunds show on the order", "Support refunds alone",
                "Refund emails go out", "Refund reasons are counted"]
# App's milestones (UI25, STK-3822): the first two of its three builds done, the second waiting on its request and its
# last build
MATRIX_MILESTONES = ("milestone:\n- Refunds on both screens: WX-702, WX-703, WX-704; done when support uses it on 10 orders\n"
                     "- Refunds for everyone: WX-701, WX-705; done when every team can refund without a person\n")
MATRIX_BLOCK = ("## Outcomes\nstage: new development\noutcome:\n" + "".join(f"- {i}\n" for i in MATRIX_ITEMS)
                + "inventory:\n- screen Overview, serves 1, from ui.md#overview\n- screen Inbox, serves 1, from ui.md#inbox\n"
                "- docs page Start, serves 2, from docs.md#start\n" + MATRIX_MILESTONES)
MATRIX_CELLS = {"screen Overview": {"tests": "WX-702", "docs": "n/a: the page is its own guide", "check": "WX-703",
                                    "watch": "WX-704"},
                "screen Inbox": {"tests": "WX-705", "docs": "", "check": "WX-702", "watch": "WX-703"}}
MATRIX_PATHS = {1: ("true", "WX-702"), 2: ("true", "WX-703"), 3: ("in work", "WX-704"), 4: ("waiting", "WX-705"),
                5: ("no path", None)}


def make_matrix(folder: Path, led, start: datetime | None = None):
    """Replay App's four weeks (above) into `led` over the default pack with this team's people in `folder`; returns
    (policy, the last pass's time)."""
    pol = team_rules(folder)
    now = start or datetime.now(timezone.utc).replace(second=0, microsecond=0)
    t0 = now - timedelta(days=24)
    at = lambda d: t0 + timedelta(days=d)                                       # noqa: E731
    said: list[Event] = []

    def ev(d: float, kind: str, ref: str, who: Actor = OWNER, **data) -> None:
        said.append(Event("board", kind, at(d), ref, who, data, id=f"board:matrix:{len(said) + 1}"))

    ev(0, "issue.created", "WX-701", title="WX-701: refunds", status="todo", impact="C", project="App",
       creator=OWNER.id, first_line="Ready to release", outcomes_block=MATRIX_BLOCK,
       metadata={"ledger_kind": "request", "playbook": "epic", "serves": "1"})
    builds = [plans.Item(f"WX-70{n + 2}", f"build {n + 1}", "Builder", n + 1, ("WX-704",) if n == 3 else (), str(n + 1))
              for n in range(4)]
    for b in builds:
        ev(0.1, "issue.created", b.key, PLANNER, title=f"{b.key}: {b.title}", status="todo", impact="C",
           project="App", creator=PLANNER.id, parent="WX-701",
           metadata={"ledger_kind": "build", **({"after": ", ".join(b.after)} if b.after else {})})
    ev(0.2, "issue.comment", "WX-701", PLANNER, text=plans.text("WX-701", builds))
    full = {r: {c: v or "n/a: its help is the page" for c, v in cells.items()} for r, cells in MATRIX_CELLS.items()}
    for d, cells in ((0.25, full), (0.35, MATRIX_CELLS)):         # its release waits on a full matrix; the later one
        ev(d, "issue.comment", "WX-701", PLANNER, text=plans.matrix_text(  # replaces it, with a cell left blank
            "WX-701", 1, ["tests", "docs", "check", "watch"], list(cells.items())))
        if d == 0.25:
            ev(0.3, "issue.comment", "WX-701", OWNER, text="release")
    for key, began, ended in (("WX-702", 1, 3), ("WX-703", 4, 17), ("WX-704", 18, None)):
        ev(began, "issue.status", key, BUILDER, **{"from": "todo", "to": "in_progress"})
        if ended:
            ev(ended, "issue.status", key, OWNER, **{"from": "in_progress", "to": "done"})
    board = BoardSource("multica", said)
    for d in (0.27, 0.5, 3.5, 17.5, 24):
        watch.run_once(pol, led, board, start=t0 - timedelta(hours=1) if d == 0.27 else None, now=min(at(d), now))
    return pol, now


# --- the record, made for Record (STK-3732) ---------------------------------------------------------------------------
# `make_record(ledger, now)` gives a made week what Record shows beyond the ledger itself, each written by the part of
# Mandately that keeps it: the team's keys.yml with a key due, one current, one held outside the stack and one it no
# longer names, read by the watch's step (evidence.rotation `read`) a day apart; two people's training as `mand training`
# records it, Ann's current and Bo's due; and a signed export made from the page (cli/admin.py `record`'s row).
# `record_files(now)` are the rules files beside it: that keys.yml, and lifecycle.yml keeping closed runs 2 days and asks
# 400 (`retention`).
RECORD_RETENTION = "\nretention:\n  run: 2\n  ask: 400\n"


RECORD_KEYS = """keys:
  OPENROUTER_API_KEY: {{rotated: {rotated}, every: 90}}
  DEPLOY_KEY: {{due: {later}}}
  STRIPE_SECRET_KEY: {{held_by: outside:product}}
"""


RECORD_OLD_KEY = "  OLD_DEPLOY_KEY: {{due: {later}}}\n"


RECORD_SIGNER = "wexby-labs"


def record_files(now: datetime) -> dict[str, str]:
    later, rotated = (now + timedelta(days=30)).date(), (now - timedelta(days=100)).date()
    return {"lifecycle.yml": (core_policy.DEFAULT_PACK / "lifecycle.yml").read_text() + RECORD_RETENTION,
            "keys.yml": RECORD_KEYS.format(rotated=rotated, later=later)}


def make_record(led, now: datetime) -> None:
    keys = record_files(now)["keys.yml"]
    rotation.read(rotation.parse(keys + RECORD_OLD_KEY.format(later=(now + timedelta(days=30)).date())), led,
                  now - timedelta(days=1))
    rotation.read(rotation.parse(keys), led, now)
    for person, done, until in (("ann@wexby.test", 40, 120), ("bo@wexby.test", 400, -5)):
        at = (now - timedelta(days=done)).replace(hour=0, minute=0, second=0, microsecond=0)
        rid = f"literacy:{person}:AI literacy:{at.date().isoformat()}"
        led.put(Row(id=rid, kind="literacy", state="recorded", opened=at, updated=at,
                    data={"person": person, "topic": "AI literacy", "date": at.isoformat(), "evidence": "cert-1",
                          "valid_until": (now + timedelta(days=until)).date().isoformat()}))
        led.record(Transition(rid, at, "recorded", "mandately", "bot", event=rid, rule="literacy.recorded",
                              reason=f"{person}'s training on AI literacy, evidence cert-1"))
    at = now - timedelta(hours=3)
    rid = f"{admin.EXPORTED}{at.isoformat()}"
    led.put(Row(id=rid, kind="export", state="exported", opened=at, updated=at, closed=at, outcome="exported",
                data={"by": "ann@wexby.test", "signer": RECORD_SIGNER, "rows": 321, "transitions": 1289,
                      "chain_last": "0" * 64, "file": "mandately-record-made.zip"}))
    led.record(Transition(rid, at, "exported", "ann@wexby.test", "person", event=rid, rule="export.signed",
                          reason=f"Ann Smith exported the signed record: 321 rows and 1289 transitions, signed by "
                                 f"{RECORD_SIGNER}."))


def _json(x):
    return json.loads(json.dumps(x, default=str))


@pytest.fixture(scope="module")
def made(tmp_path_factory) -> tuple[Path, Path, datetime]:
    """A made-up team's week on a ledger file (team_history): 40 requests and what follows them."""
    d = tmp_path_factory.mktemp("made")
    pol = team_rules(d)
    led = SQLiteLedger(d / "ledger.db")
    end = make_history(pol, led, 40, DAYS, START)
    led.db.close()
    return d / "ledger.db", d, end


def copy(src: Path, into: Path) -> SQLiteLedger:
    shutil.copy(src, into)
    return SQLiteLedger(into)


# --- a snapshot reads as the store does -----------------------------------------------------------------------------
def runner_read(pol, snap, folder, conns: dict, now: datetime) -> dict:
    """Agents > Runner's sections as one (cli/runner_page.py `PARTS`, each `part`)."""
    return {k: v for name in runner_cli.PARTS for k, v in runner_cli.part(name, pol, snap, folder, conns, now).items()}


def test_a_snapshot_reads_every_row_and_transition_as_the_store_does(made, tmp_path):
    led = copy(made[0], tmp_path / "l.db")
    grow(led, 3)                                    # copies opened at the same times: ties in the order
    snap = reads.read(led)
    for kind in (None, "request", "run", "land", "ask", "ship"):
        for since in (None, START + timedelta(days=3)):
            assert [r.id for r in snap.rows(kind, since)] == [r.id for r in led.rows(kind, since)]
    assert [r for r in snap.rows()] == list(led.rows())
    assert list(snap.transitions()) == list(led.transitions())
    assert list(snap.transitions(since=START + timedelta(days=4))) == list(led.transitions(since=START + timedelta(days=4)))
    some = [r.id for r in led.rows()][::97]
    assert all(list(snap.transitions(i)) == list(led.transitions(i)) and snap.get(i) == led.get(i) for i in some)
    assert snap.get("board:NOPE") is None and list(snap.transitions("board:NOPE")) == []
    with pytest.raises(reads.ReadOnly):
        snap.put(led.get(some[0]))


def test_the_change_feed_moves_a_snapshot_on_to_what_a_whole_read_gives(made, tmp_path):
    led = copy(made[0], tmp_path / "l.db")
    keeper = reads.Keeper()
    first = keeper.advance(led)
    assert keeper.advance(led) is first                 # nothing changed: the same snapshot
    other = SQLiteLedger(tmp_path / "l.db")             # another writer: a `mand` command beside the watch
    at = START + timedelta(days=DAYS, hours=1)
    other.put(Row("board:WX-900", "request", "todo", at, at, data={"title": "New", "parent": "WX-1"}))
    other.record(Transition("board:WX-900", at, "todo", "ann@wexby.test", "person", event="e900"))
    row = other.get("board:WX-1")
    row.data["title"] = "Renamed"
    other.put(row)                                      # an update with no transition
    gone = next(r.id for r in other.rows(kind="run"))
    other.db.execute("DELETE FROM transitions WHERE row_id = ?", (gone,))
    other.db.execute("DELETE FROM rows WHERE id = ?", (gone,))
    other.db.commit()
    other.set_mark("projects:zoom:Launch", "C")         # a mark moves it on too
    moved = keeper.advance(led)
    assert moved is not first and moved.mark > first.mark
    whole = reads.read(led)
    assert list(moved.rows()) == list(whole.rows()) and list(moved.transitions()) == list(whole.transitions())
    assert moved.get("board:WX-1").data["title"] == "Renamed" and moved.get(gone) is None
    lineage = {tuple(r) for r in led.db.execute("SELECT row_id, key, how FROM read_lineage")}
    assert ("board:WX-900", "WX-1", "child") in lineage and not any(r[0] == gone for r in lineage)
    assert lineage == {(rid, k, how) for rid, row in whole._rows.items() for k, how in reads.relations(row)}


def test_the_keeper_notes_what_each_move_changed_and_a_version_catches_up_on_them(made, tmp_path):
    """STK-5469: each move of the snapshot notes the kinds of row, the marks and the issues it changed (`since`), which
    the page's push names reads by (`touches`); a version of another process, one older than the log, a whole read or
    new rules in between say everything changed."""
    led = copy(made[0], tmp_path / "l.db")
    keeper = reads.Keeper()
    keeper.advance(led)
    v0, nothing = keeper.since(None)
    assert keeper.since(v0) == (v0, nothing) and nothing == (frozenset(),) * 3
    ask = next(r for r in led.rows(kind="ask") if r.refs)
    ask.data = {**ask.data, "noted": True}
    led.put(ask)
    led.set_mark("projects:zoom:Launch", "C")
    keeper.advance(led)
    v1, change = keeper.since(v0)
    assert change == (frozenset({"ask"}), frozenset({"projects:zoom:Launch"}),
                      frozenset(k for k, _ in reads.relations(ask)))
    assert reads.touches(("ask",), change) and reads.touches(("mark:projects:",), change)
    assert reads.touches(("*",), change) and reads.touches(None, change) and reads.touches((), None)
    assert not reads.touches(("run", "mark:ui:word:"), change) and not reads.touches((), change)
    led.set_mark("ui:word:1", "x")                     # a mark alone: a read of every kind of row is not touched
    keeper.advance(led)
    v2, marks = keeper.since(v1)
    assert not reads.touches(("*",), marks) and reads.touches(("mark:ui:",), marks) and reads.touches(("mark:",), marks)
    assert keeper.since(v0)[1][1] == {"projects:zoom:Launch", "ui:word:1"}
    assert keeper.since("0.1")[1] is None and keeper.since(v2 + "0")[1] is None      # another process's; one to come
    watch = reads.Keeper()                             # the watch apart, as the stack runs it
    watch.passed(led, "rules 1")
    keeper.follow(led)
    watch.passed(led, "rules 2")                       # new rules: everything
    keeper.follow(led)
    assert keeper.since(v2)[1] is None


def test_a_move_while_since_reads_the_log_is_the_next_versions_never_lost_in_this_one():
    """STK-5469: a move made while `since` reads the log (another thread's pass) waits for it, so the version `since`
    gives never counts a move whose change it left out, and two moves at once never share a number."""
    keeper, moved = reads.Keeper(), (frozenset({"ask"}), frozenset(), frozenset({"WX-3"}))
    v0 = keeper.since(None)[0]

    class Racing(deque):
        def __iter__(self):
            if racing:                                  # once
                return super().__iter__()
            held = list(super().__iter__())
            mover = threading.Thread(target=keeper._moved_by, args=(moved,))
            mover.start()
            mover.join(0.3)                             # it waits for `since`: it ends after it returned
            racing.append(mover)
            return iter(held)

    racing: list[threading.Thread] = []
    keeper.log = Racing(keeper.log, maxlen=reads.LOG)
    v1, change = keeper.since(v0)
    racing[0].join(5)
    assert v1 == v0 and change == (frozenset(),) * 3       # the move is not in this version
    assert keeper.since(v1)[1] == moved                    # it is the next one's
    threads = [threading.Thread(target=keeper._moved_by, args=(moved,)) for _ in range(8)]
    for th in threads:
        th.start()
    for th in threads:
        th.join(5)
    assert [n for n, _ in keeper.log] == list(range(1, 10)) and keeper.moves == 9


def test_a_slow_screen_holds_no_other_screens_read_and_is_read_once_for_two_asking(made, tmp_path):
    """STK-5469: one lock for each screen, not one for every screen: a 9 s Reports held the Inbox's 0.3 s."""
    path, folder, _ = made
    copy(path, tmp_path / "l.db")
    pol, keeper = team_rules(folder), reads.Keeper()
    reading, done, ran = threading.Event(), threading.Event(), []

    def slow(snap, now):
        ran.append(1)
        reading.set()
        assert done.wait(60)
        return {"slow": True}
    asked = [threading.Thread(target=lambda: keeper.refresh(SQLiteLedger(tmp_path / "l.db"), "reports", pol.version,
                                                            slow)) for _ in range(2)]
    asked[0].start()
    assert reading.wait(60)
    asked[1].start()
    t0 = time.perf_counter()
    assert keeper.refresh(SQLiteLedger(tmp_path / "l.db"), "inbox", pol.version, lambda s, n: {"n": len(s)})[0]["n"]
    assert time.perf_counter() - t0 < 5 and asked[0].is_alive()
    done.set()
    for t in asked:
        t.join(60)
    assert ran == [1]                                   # the second took what the first stored


def test_a_write_that_changes_nothing_adds_nothing_to_the_feed(made, tmp_path):
    led = copy(made[0], tmp_path / "l.db")
    reads.Keeper().advance(led)
    mark = reads.position(led)
    row = led.get("board:WX-1")
    led.put(row)                                        # an upsert of the same row
    (name, value), *_ = led.marks("").items()
    led.set_mark(name, value)                           # of the same mark
    led.set_mark("nothing:here", None)                  # a mark dropped that was never kept
    t = next(iter(led.transitions("board:WX-1")))
    assert led.record(t) is False                       # a transition kept already
    led.db.execute("UPDATE transitions SET hash = hash WHERE row_id = 'board:WX-1'")
    led.db.commit()
    assert reads.position(led) == mark
    row.data["title"] = "Renamed"
    led.put(row)
    led.set_mark(name, value + "!")
    assert led.db.execute("SELECT row_id FROM read_changes WHERE seq > ?", (mark,)).fetchall() == [
        ("board:WX-1",), (f"meta:mark:{name}",)]


BEATING = ("beat:scheduler", "schedule:rerun", "running:rerun", "stack:takes:baseline", "step:runner:ann@wexby.test",
           "step:taken:WX-3", "idle:2026-11-08", "idle:now", "dashboards:wrote")
OLD_META_OUT = ("CREATE TRIGGER read_meta_out AFTER DELETE ON meta WHEN OLD.key NOT LIKE 'cursor:%' BEGIN "
                "INSERT INTO read_changes (row_id) VALUES ('meta:' || OLD.key); END;")


def test_a_mark_that_only_says_a_clock_moved_moves_no_screen_and_old_triggers_are_made_again_in_place(made, tmp_path):
    """STK-5468: a beat (core.reads `BEATS`: the scheduler's beat, a job's run and its minute, the stack's word that it
    takes a Run now, a person's runner's look and the Run it runs, the minutes idle, the dashboards' write), kept,
    changed or dropped, adds nothing to the feed, so the watch says nothing moved and no open screen reads again; a
    person's own step mark and any other mark still do. Each is its module's own name. Triggers made before the list
    are made again where they stand, each stored screen kept."""
    from mandately.core import idle, notify, steps
    named = (notify.BEAT, queue.MARK, queue.ALIVE, queue.TAKES, steps.RUNNER, steps.TAKEN, idle.MARK, idle.NOW,
             reads.DASHBOARDS)
    assert all(any(n.startswith(b) for b in reads.BEATS) for n in named) and len(reads.BEATS) == 8
    led = copy(made[0], tmp_path / "l.db")
    keeper = reads.Keeper()
    keeper.advance(led)
    keeper.keep(led, "overview", "v", reads.position(led), datetime.now(timezone.utc), {"n": 1})
    assert keeper.passed(led, "v") is True
    mark = reads.position(led)
    for name in BEATING:
        led.set_mark(name, "1")
        led.set_mark(name, "2")
        led.set_mark(name, None)
    assert reads.position(led) == mark and keeper.passed(led, "v") is False
    led.set_mark(f"{steps.RUN}WX-3", "{}")                  # a person's Run: a change
    assert reads.position(led) == mark + 1 and keeper.passed(led, "v") is True
    led.db.executescript(f"DROP TRIGGER read_meta_out; {OLD_META_OUT}")     # the triggers a base before the list made
    assert reads._triggers(led) is False
    assert reads.ensure(led) is True and reads._triggers(led) is True and reads.ensure(led) is False
    assert keeper.stored(led, "overview")["value"] == {"n": 1}
    led.set_mark("beat:scheduler", None)
    led.set_mark("beat:scheduler", "3")
    assert reads.position(led) == mark + 1


def test_in_postgres_a_beat_moves_no_screen_and_an_old_function_is_made_again(made, tmp_path, postgres_dsn):
    """The same in Postgres' triggers (core.reads `POSTGRES`): a beat adds nothing to the feed, another mark does, and
    the function made before the list (`read_meta_changed` with the cursors alone) is replaced where it stands."""
    from mandately.adapters.postgres import PostgresLedger, copy_from_sqlite
    dsn = postgres_dsn()
    copy_from_sqlite(copy(made[0], tmp_path / "l.db"), PostgresLedger(dsn))
    led = PostgresLedger(dsn)
    reads.Keeper().advance(led)
    old = reads.POSTGRES.split("CREATE OR REPLACE FUNCTION read_meta_changed")[1]
    for b in reads.BEATS:
        old = old.replace(f" AND OLD.key NOT LIKE 'mark:{b}%'", "").replace(f" AND NEW.key NOT LIKE 'mark:{b}%'", "")
    with led.db.transaction():
        led.db.execute("CREATE OR REPLACE FUNCTION read_meta_changed" + old)
    assert reads._triggers(led) is False
    mark = reads.position(led)
    led.set_mark("beat:scheduler", "1")
    assert reads.position(led) == mark + 1                  # the old function: a beat moved it
    assert reads.ensure(led) is True and reads._triggers(led) is True
    mark = reads.position(led)
    for name in BEATING:
        led.set_mark(name, "1")
        led.set_mark(name, "2")
        led.set_mark(name, None)
    assert reads.position(led) == mark
    led.set_mark("step:run:WX-3", "{}")
    assert reads.position(led) == mark + 1


def test_the_read_tables_sit_beside_the_ledger_and_leave_its_chain_alone(made, tmp_path):
    from mandately.evidence import chain
    led = copy(made[0], tmp_path / "l.db")
    before = list(led.chain())
    reads.Keeper().advance(led)
    assert list(led.chain()) == before and chain.verify(led.chain()) == []
    tables = {r[0] for r in led.db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    assert {"read_changes", "read_store", "read_lineage"} <= tables
    again = SQLiteLedger(tmp_path / "l.db")             # the ledger opens as before, at its own schema
    assert again.db.execute("SELECT value FROM meta WHERE key = 'schema'").fetchone()[0] == SCHEMA_VERSION



def test_the_issue_page_brings_its_lineage_on_by_the_feed_without_the_snapshot(made, tmp_path, monkeypatch):
    path, folder, end = made
    pol = team_rules(folder)
    led = copy(path, tmp_path / "l.db")
    reads.Keeper().typical(led, pol)                    # the read tables and the stored typical cost, as the watch
    keeper = reads.Keeper()                             # left them; a restart: nothing in memory
    other = SQLiteLedger(tmp_path / "l.db")
    at = end + timedelta(hours=1)
    other.put(Row("board:WX-900", "request", "todo", at, at, data={"title": "New", "parent": "WX-1"}))
    other.record(Transition("board:WX-900", at, "todo", "ann@wexby.test", "person", event="e900"))
    part = keeper.part(led, "WX-1", pol)
    assert keeper.snap is None and part.get("board:WX-900") is not None      # read by the feed, by id
    assert _json(issues.page(pol, part, "WX-1", end)) == _json(issues.page(pol, SQLiteLedger(tmp_path / "l.db"), "WX-1",
                                                                            end))
    lineage = {tuple(r) for r in led.db.execute("SELECT row_id, key, how FROM read_lineage")}
    whole = reads.read(led)
    assert lineage == {(rid, k, how) for rid, row in whole._rows.items() for k, how in reads.relations(row)}
    assert reads.Keeper().stored(led, reads.LINEAGE)["mark"] == reads.position(led)
    row = other.get("board:WX-900")
    row.data["parent"] = "WX-2"                         # moved under another issue
    other.put(row)
    keeper.part(led, "WX-2", pol)
    assert ("board:WX-900", "WX-2", "child") in {tuple(r) for r in led.db.execute("SELECT * FROM read_lineage")}
    assert ("board:WX-900", "WX-1", "child") not in {tuple(r) for r in led.db.execute("SELECT * FROM read_lineage")}
    monkeypatch.setattr(reads, "KEEP_FEED", 0.0)        # pruned past it: made again from the rows alone
    other.put(Row("board:WX-901", "request", "todo", at, at, data={"title": "Newer", "parent": "WX-1"}))
    time.sleep(0.01)
    reads.prune(led)
    fresh = reads.Keeper()
    assert fresh.part(led, "WX-1", pol).get("board:WX-901") is not None and fresh.snap is None
    assert keeper.part(led, "WX-1", pol).get("board:WX-901") is not None and keeper.snap is None


SLOW = 2.0                                          # seconds a screen's re-read takes in the tests below


def beside_a_slow_read(pol, opened, end) -> dict[str, float]:
    """An issue page from a new keeper and from a warm one, each opened while that keeper reads a screen again for
    SLOW seconds on another thread and connection (the queue, or the watch after a pass), with an issue added under it
    meanwhile: what each open took. `opened()` is a new connection to the ledger. Asserts the page shows the ledger as
    it is, and that the slow read was still running when the page came back."""
    reads.Keeper().typical(opened(), pol)               # the read tables and the stored typical cost, as the watch left them
    warm = reads.Keeper()
    warm.part(opened(), "WX-1", pol)
    warm.advance(opened())
    took, other, at = {}, opened(), end + timedelta(hours=1)
    for name, keeper in (("new", reads.Keeper()), ("warm", warm)):
        n = 902 if name == "new" else 904
        other.put(Row(f"board:WX-{n}", "request", "todo", at, at, data={"title": "New", "parent": "WX-1"}))
        reading = threading.Event()

        def compute(snap, now):
            reading.set()
            time.sleep(SLOW)
            return {}
        slow = threading.Thread(target=lambda: keeper.refresh(opened(), f"slow-{name}", pol.version, compute))
        slow.start()
        assert reading.wait(60)
        other.put(Row(f"board:WX-{n + 1}", "request", "todo", at, at, data={"title": "Newer", "parent": "WX-1"}))
        led = opened()
        t0 = time.perf_counter()
        part = keeper.part(led, "WX-1", pol)
        page = issues.page(pol, part, "WX-1", end)
        took[name] = time.perf_counter() - t0
        assert slow.is_alive(), name                    # the re-read was still being read: the page did not wait for it
        slow.join()
        assert part.get(f"board:WX-{n}") is not None and part.get(f"board:WX-{n + 1}") is not None, name
        assert _json(page) == _json(issues.page(pol, opened(), "WX-1", end)), name
    return took


def test_an_issue_page_never_waits_for_a_screen_being_read_again(made, tmp_path):
    """A page that waited for the re-read takes its SLOW seconds: half of them is the limit, far over what the runner's
    load adds (0.3 s, the page's own bound, failed here at 12-10 on a loaded runner, STK-5816). How fast the page is
    stays the ten-times test's and the speed check's (tests/test_speed.py, the issue page's time)."""
    path, folder, end = made
    copy(path, tmp_path / "l.db")
    took = beside_a_slow_read(team_rules(folder), lambda: SQLiteLedger(tmp_path / "l.db"), end)
    assert max(took.values()) < SLOW / 2, took


def test_the_feed_keeps_an_entry_10_minutes_and_its_last_one_always(made, tmp_path, monkeypatch):
    led = copy(made[0], tmp_path / "l.db")
    keeper = reads.Keeper()
    keeper.advance(led)
    had = led.db.execute("SELECT count(*) FROM read_changes").fetchone()[0]      # the watch's passes made the feed
    at = START + timedelta(days=DAYS, hours=1)
    for n in range(3):
        led.put(Row(f"board:WX-{800 + n}", "request", "todo", at, at))
    assert led.db.execute("SELECT count(*) FROM read_changes").fetchone()[0] == had + 3   # one entry per write
    reads.prune(led)
    assert led.db.execute("SELECT count(*) FROM read_changes").fetchone()[0] == had + 3   # all younger than 10 minutes
    monkeypatch.setattr(reads, "KEEP_FEED", 0.0)
    time.sleep(0.01)
    reads.prune(led)
    last = reads.position(led)
    assert led.db.execute("SELECT seq FROM read_changes").fetchall() == [(last,)]
    snap = keeper.advance(led)                                          # pruned past it: read whole, nothing lost
    assert all(snap.get(f"board:WX-{800 + n}") is not None for n in range(3))
    reads.prune(SQLiteLedger(":memory:"))                               # a ledger with no feed: nothing to do

# --- every screen shows the same numbers ----------------------------------------------------------------------------
class _Made(page.Page):
    """What a made team's screens read from here: its rules' folder, no connections and no git history, through the
    same reads the page keeps (cli/page.py `Kept`)."""

    def connections(self) -> dict:
        return {}

    def head(self) -> str:
        return ""


def screens(pol, folder: Path, now: datetime, people: list[str]) -> dict:
    """Each read the page keeps (cli/admin.py `handler`), by key: the rules forming, Go to's issues and the typical cost
    of work, and every screen's, as the page finds them (`page.Screen.kept`), for each of `people` where it is a
    person's."""
    from types import SimpleNamespace
    pg = _Made(SimpleNamespace(folder=folder, root=folder.parent, rev="HEAD", git=False),
               SimpleNamespace(workspace="wexby", links={}, names=dict))
    out = {"forming": lambda led, now_: [f.__dict__ for f in proposals.forming(pol, led, None, None, judge=True)],
           "typical": lambda led, now_: issues.typical(pol, issues._Index(led)),
           "goto": lambda led, now_: goto_cli.data(led, now_)}
    for kept in (k for s in page.found() for k in s.kept):
        for key, compute in ([kept.of(pg, pol, p) for p in people] if kept.people else [kept.of(pg, pol)]):
            out[key] = compute
    return out


def same_numbers(pol, folder: Path, path, now: datetime, people: list[str], keys: list[str]) -> dict:
    """Each screen and each issue page read through the read side (stored, then served) against today's code on the
    ledger itself; the differences, by screen ({} when there are none). `path` is a SQLite file, or opens a ledger."""
    opened = path if callable(path) else (lambda: SQLiteLedger(path))
    keeper = reads.Keeper(clock=lambda: now)
    differ = {}
    for name, compute in screens(pol, folder, now, people).items():
        direct = _json(compute(opened(), now))
        led = opened()
        read, _ = keeper.screen(led, name, pol.version, compute)
        served, _ = keeper.screen(led, name, pol.version, lambda *_: pytest.fail(f"{name} was read again"))
        if not (direct == read == served):
            differ[name] = (direct, read)
    led = opened()
    for key in keys:
        direct = _json(issues.page(pol, opened(), key, now))
        part = keeper.part(led, key, pol)
        got = _json(issues.page(pol, part, key, now))
        if got != direct:
            differ[key] = (direct, got)
    return differ


def board_keys(path) -> list[str]:
    led = path() if callable(path) else SQLiteLedger(path)
    return [r.id[6:] for r in led.rows(kind="request") if "/" not in r.id[6:]]


def test_every_screen_shows_the_same_numbers_on_a_made_up_teams_history(made, tmp_path):
    path, folder, end = made
    pol = team_rules(folder)
    people = ["ann@wexby.test", "bo@wexby.test", "cara@wexby.test"]
    copy(path, tmp_path / "made.db").db.close()     # the module's file stays as made
    path = tmp_path / "made.db"
    assert same_numbers(pol, folder / ".mandately", path, end, people, board_keys(path)) == {}
    grown = tmp_path / "grown.db"
    grow(copy(path, grown), 3)                      # the same, three times over
    keys = board_keys(grown)
    assert same_numbers(pol, folder / ".mandately", grown, end, people, keys[:40] + keys[-40:]) == {}




def test_flows_issues_reads_each_phase_per_week_and_the_watch_weeks_decisions_as_the_core_does(made, tmp_path):
    """Flows > Issues (cli/flows.py, STK-3722) on a made-up team's week: each phase's items ended per week are core.phases
    `evidence` over each of the window's two weeks; with no `watch` standing nothing is judged; once one stands, each
    decision core.engine judged on the playbook's issues since it was said is placed at the phase the issue was in, the
    phase it ended included, and the counts add up to those decisions."""
    from mandately.core import control, phases
    path, folder, end = made
    pol = team_rules(folder)
    led = copy(path, tmp_path / "made.db")
    got = flows_cli.data(pol, led, [], end, "WX-999")
    (a, b), (b2, c) = [(datetime.fromisoformat(x), datetime.fromisoformat(y)) for x, y in got["weeks"]]
    assert (b, c) == (b2, end) and c - a == timedelta(days=flows_cli.DAYS)
    weeks = [phases.evidence(pol, led, a, b), phases.evidence(pol, led, b, c)]
    for book, by_phase in got["by_week"].items():
        for phase, counts in by_phase.items():
            assert counts == [w[(book, phase)].ended if (book, phase) in w else 0 for w in weeks], (book, phase)
    assert sum(got["by_week"]["change"]["build"]) > 0
    assert got["watching"] is None and got["would"] == {}
    # each phase's `recorded`, from the counts: the page says "Nothing recorded" by it, never by its rows' words
    assert {p: got["recorded"]["change"][p] for p in ("release", "build", "merge", "design")} == \
        {"release": True, "build": True, "merge": True, "design": False}
    assert all(got["recorded"]["change"][p] == bool(rows) for p, rows in got["playbooks"]["change"].items()
               if p not in ("release", "plan", "build", "review", "merge"))
    empty = flows_cli.data(pol, SQLiteLedger(), [], end)
    assert not any(v for book in empty["recorded"].values() for v in book.values())
    assert set(empty["recorded"]["change"]) == set(empty["playbooks"]["change"])
    begun = end - timedelta(days=5)                 # a `watch` said five days before, on the control issue
    led.put(Row(id="board:WX-999", kind="request", state="backlog", opened=begun, updated=begun))
    led.record(Transition("board:WX-999", begun, "backlog", "ann@wexby.test", "person", event="w1", verdict="proceed",
                          rule=control.WATCH))
    got = flows_cli.data(pol, led, [], end, "WX-999")
    assert got["watching"] == begun.isoformat() and got["would"] == flow_reads.judged(pol, led, begun, end)
    judged = [t for r in led.rows(kind="request") for t in engine.history(r.id, led)
              if t.agrees is not None and t.verdict in flow_reads.JUDGED and begun <= t.at < end
              and phases.where(r, pol, led, end) is not None]
    placed = [x for book in got["would"].values() for x in book.values()]
    assert 0 < sum(x["judged"] for x in placed) <= len(judged)
    assert all(x["alone"] + x["asked"] == x["judged"] and x["same"] <= x["judged"] and x["rules"] for x in placed)
    assert {"release", "plan"} <= set(got["would"]["change"])
    assert "command.release" in got["would"]["change"]["release"]["rules"]   # the word that ended a phase is its own


def test_a_decision_is_placed_at_the_phase_it_was_made_in_and_the_one_that_ended_a_phase_is_that_phases():
    from mandately.core import phases
    t = datetime(2026, 11, 10, tzinfo=timezone.utc)
    w = phases.Where("WX-1", "change", (
        phases.Step("release", phases.DONE, at=t, by="release"), phases.Step("plan", phases.DONE),   # ended by build
        phases.Step("design", phases.OFF, True), phases.Step("build", phases.DONE, at=t + timedelta(hours=5)),
        phases.Step("review", phases.NOW), phases.Step("merge", phases.NEXT)))
    at = lambda h: flow_reads._phase_at(w, t + timedelta(hours=h))    # noqa: E731
    assert [at(-1), at(0), at(1), at(5), at(6)] == ["release", "release", "build", "build", "review"]
    done = phases.Where("WX-2", "change", (phases.Step("release", phases.DONE, at=t),))
    assert flow_reads._phase_at(done, t + timedelta(hours=1)) is None       # past its last end: no phase


def test_overview_reads_what_is_off_where_work_sits_and_the_numbers_as_the_core_counts_them(made, tmp_path):
    """Overview (cli/overview.py, STK-3713) on a made-up team's week, held to the core's own reads: every finding
    with the one action core.overview_reads `ACTIONS` gives its kind and its rule `health.<kind>`, the open requests by state with the late
    ones marked where they sit, the three numbers as core.metrics measures this week, and in the watch week what the
    rules would have asked as core.metrics `verdicts` counts it since the week began."""
    from mandately.cli.common import _week
    from mandately.core import control
    path, folder, end = made
    pol = team_rules(folder)
    rules = folder / ".mandately"
    led = copy(path, tmp_path / "overview.db")
    snap, register = reads.read(led), admin._register(rules)
    d = {**overview_cli.data(pol, snap, folder=rules, register=register, person="ann@wexby.test", workspace="wexby",
                             control_issue=None, state=None, now=end),        # and its sections' reads (STK-5472)
         **overview_cli.what_is_off(pol, snap, rules, register, end), **overview_cli.sits(pol, snap, None, end),
         "numbers": overview_cli.numbers(pol, snap, None, end)}
    for r in d["off"]["rows"]:
        how, _, _ = overview_reads.ACTIONS[r["kind"]]
        assert r["how"] in (how, "out") and r["rule"] == {"file": "core/health.py", "key": f"health.{r['kind']}"}, r
    open_ = [r for r in led.rows(kind="request") if r.closed is None and not pol.is_ask(r.data)]
    assert sum(s["n"] for s in d["path"]) == len(open_)
    late = next((r for r in d["off"]["rows"] if r["kind"] == "late"), None)
    assert (sum(s["late"] for s in d["path"]) > 0) == (late is not None)
    assert all(s["rule"]["file"] == "lifecycle.yml" for s in d["path"])
    since, until, _ = _week(None, False, end)
    m = metrics.measure(pol, led, since, until)
    assert [(n["key"], n["value"]) for n in d["numbers"]] == [(k, m.get(k)) for k in metrics.HEADLINE]
    assert d["asked"] is None                        # no watch week stands
    begun = end - timedelta(days=2)                  # a `watch` said two days before: the watch week's asks since
    asked = overview_cli.asked(pol, led, control.Levers(watching=Transition(
        "board:WX-999", begun, "open", "ann@wexby.test", "person", rule="control.watch")), end)
    v = metrics.verdicts(pol, led, begun, end)
    assert (asked["asks"], asked["of"], asked["agreed"]) == (v["counts"]["ask"], sum(v["counts"].values()),
                                                             v["asks_agreed"])


def test_flows_projects_reads_each_stage_as_the_rules_and_the_core_say_it(made, tmp_path):
    """Flows > Projects (cli/stages.py, STK-3721) on a made-up team's week, held to the core's own reads: the stages as
    core.projects `stages` gives them, whose word for every class, the projects at each now as core.checks `stage`
    reads them, the last 90 days as core.metrics `stages` counts them, and each field from the team's playbooks.yml."""
    from mandately.core import checks
    path, folder, end = made
    pol = team_rules(folder)
    led = copy(path, tmp_path / "stages.db")
    d = stages_cli.data(pol, reads.read(led), end)
    assert d["read"] is True and [c["key"] for c in d["classes"]] == list(pol.classes)
    want = projects.stages(pol)
    assert [{k: s[k] for k in ("name", "exit", "turns_on", "stay", "next")} for s in d["stages"]] == [
        {k: s[k] for k in ("name", "exit", "turns_on", "stay", "next")} for s in want]
    assert all(s["who"] == (dict.fromkeys(pol.classes, "owner") if s["exit"] else {}) for s in d["stages"])
    at = [checks.stage(n, led) for n in projects.names(led)]
    assert [s["now"] for s in d["stages"]] == [at.count(s["name"]) for s in want]
    assert d["connect"]["projects"] == len(at) > 0
    assert d["connect"]["elsewhere"] == sum(1 for a in at if a not in {s["name"] for s in want})   # made at `build`
    assert d["connect"]["elsewhere_at"] == ["build"]                     # the line names the stage it counts
    ev = metrics.stages(pol, led, end - projects.WINDOW, end)
    assert [s["evidence"] for s in d["stages"]] == [ev[s["name"]] for s in want]
    first = d["stages"][0]["from"]
    assert first["exit"] == {"layer": "team", "file": "playbooks.yml", "key": "projects.stages[0].exit", "set": True}
    assert first["stay"]["set"] is False and first["who_by"]["C"]["key"] == "projects.stages[0].who.*"
    assert d["rules"]["moved"] == {"file": "core/projects.py", "key": "projects.moved"}
    laptop = stages_cli.data(pol, None, end)                 # mand admin: the rules alone
    assert laptop["read"] is False and "connect" not in laptop and "now" not in laptop["stages"][0]


def _no_projects(doc: dict) -> None:
    del doc["projects"]


def _old_stages(doc: dict) -> None:
    del doc["projects"]
    doc["stages"] = {"business_as_usual": []}


def _own_who(doc: dict) -> None:
    first, usual = doc["projects"]["stages"][:2]
    first["who"] = {"*": "owner", "B": "release"}
    usual["who"], usual["stay"] = "owner", 30


@pytest.mark.parametrize("change,layer,file,exit_key,on_key", [
    (None, "default pack", "playbooks.yml", "projects.stages[0].exit", "projects.stages[1].turns_on"),
    (_no_projects, "Mandately's own default", "core/playbooks.py", "PATH.new_development.exit",
     "PATH.business_as_usual.turns_on"),
    (_old_stages, "Mandately's own default", "core/playbooks.py", "PATH.new_development.exit",
     "stages.business_as_usual"),
    (_own_who, "team", "playbooks.yml", "projects.stages[0].exit", "projects.stages[1].turns_on")])
def test_each_stage_field_says_where_its_value_comes_from(tmp_path, change, layer, file, exit_key, on_key):
    """UI30: the team's playbooks.yml, the default pack's file when the team has none, Mandately's own default (the
    engine's path) where the team's file has no `projects` (an old `stages` mapping naming what each stage turns on), each key named."""
    import yaml
    rules = tmp_path / "rules"
    shutil.copytree(core_policy.DEFAULT_PACK, rules)
    doc = yaml.safe_load((rules / "playbooks.yml").read_text())
    (rules / "playbooks.yml").unlink()
    if change is not None:
        change(doc)
        (rules / "playbooks.yml").write_text(yaml.safe_dump(doc, sort_keys=False))
    d = stages_cli.data(core_policy.load(rules), None, datetime.now(timezone.utc))
    new, usual = d["stages"][0]["from"], d["stages"][1]["from"]
    assert (new["exit"]["layer"], new["exit"]["file"], new["exit"]["key"], new["exit"]["set"]) == (layer, file, exit_key,
                                                                                                    True)
    assert usual["turns_on"]["key"] == on_key
    if change is _own_who:                                       # by class where the file names one, `*` else
        assert (new["who_by"]["B"]["key"], new["who_by"]["C"]["key"]) == ("projects.stages[0].who.B",
                                                                          "projects.stages[0].who.*")
        assert d["stages"][0]["who"]["B"] == "release" and usual["who_by"]["B"]["key"] == "projects.stages[1].who"
        assert (d["stages"][1]["stay"], usual["stay"]["set"], new["stay"]["set"]) == (30, True, False)


def test_ships_reads_every_train_with_its_state_changes_and_checks_as_the_shipper_kept_them(tmp_path):
    """Work > Ships (cli/ships.py) held to the ledger the Shipper wrote: every train, newest first, with its state, its
    requests, the changes its deploy carried (or, stopped before one, its members' merges up to its word), each place's
    state and why, and every check it kept, each step naming its rule and file; and the same through the read side."""
    path = tmp_path / "ships.db"
    led = SQLiteLedger(path)
    pol, now = make_trains(tmp_path, led, start=PINNED)
    out = ships_cli.data(pol, reads.read(led), tmp_path / ".mandately", {}, now, "WX-999")
    rows = sorted((r for r in led.rows(kind="ship") if r.data.get("via") == "train"), key=lambda r: r.opened)
    assert [(t["n"], t["id"], t["state"]) for t in out["trains"]] == [
        (3, rows[2].id, "failed"), (2, rows[1].id, "failed"), (1, rows[0].id, "shipped")]
    assert [t["changes"] for t in out["trains"]] == [["wexby/api#97"], ["wexby/web#95"], ["wexby/api#88"]]
    for t in out["trains"]:
        row = led.get(t["id"])
        assert t["requests"] == row.data["metadata"]["train_members"] and t["word"] == row.data["word"]
        assert t["rule"] == {"file": "core/shipper.py", "key": "shipper.train"}
        for p in t["places"]:
            spot = row.data["repos"][p["place"]]
            assert (p["state"], p["why"]) == (spot["state"], spot["why"])
            assert sorted(json.dumps(c, sort_keys=True) for s in p["steps"] for c in s["checks"]) == \
                sorted(json.dumps(c, sort_keys=True) for c in spot["checks"])        # every check, on its step
            assert all(s["rule"]["file"] and s["rule"]["key"] for s in p["steps"])
            assert p["rule"]["file"] == "core/shipper.py" and p["rule"]["key"].startswith("shipper.")
    steps = {s["step"]: s for s in out["trains"][1]["places"][0]["steps"]}
    assert [(k, s["result"], s["rule"]["file"], s["rule"]["key"]) for k, s in steps.items()] == [
        ("Preflight", "passed", "ship.yml", "preflight.runs"), ("Deploy", "passed", "ship.yml", "deploy.conclusions"),
        ("Live check", "failed", "ship.yml", "smoke")]
    assert steps["Live check"]["said"] == "502"
    assert out["trains"][1]["rolled"] == [{"word": "rollforward", "by": RELEASER.id}]
    assert out["failed"] == [] and [f["id"] for f in out["preflight"]] == [rows[2].id]      # train 2 rolled forward
    (pre,) = out["preflight"]
    assert (pre["n"], pre["issue"], [w["text"] for w in pre["words"]]) == (3, "WX-505", ["ship WX-505", "hold"])
    assert pre["places"][0]["steps"][0]["checks"] == [
        {"check": "preflight: migrations-check", "result": "failed", "detail": "exit 1"}]
    assert out["next"] is None and out["this_week"] == 2                                   # two deploys came back
    assert ships_cli.deploys(pol, reads.read(led), now)["weeks"][-1]["n"] == 2
    people = ["ann@wexby.test", "bo@wexby.test", "cara@wexby.test"]
    assert same_numbers(pol, tmp_path / ".mandately", path, now, people, []) == {}


def test_a_shipped_place_with_no_live_check_reads_none_set_and_one_still_checking_waits(tmp_path):
    """STK-4095 (2026-11-23): a deploy that ship.yml `smoke` names no row for (an app's, whose commit no health read
    shows) keeps no live check, yet its `shipper.shipped` transition dates the Live check step, which read `waits` on a
    train long done. A place that shipped waits for nothing; one still checking, with no check kept yet, waits."""
    led = SQLiteLedger(tmp_path / "ships.db")
    at = datetime(2026, 11, 23, 22, 39, tzinfo=timezone.utc)
    name = "wexby/app (eas-release.yml)"
    passed = [{"check": c, "result": "passed"} for c in ("plane: mobile", "candidate: box check", "deploy: conclusion")]

    def live(state: str, rule: str) -> dict:
        move = Transition("train", at, "shipped", "mandately", "bot", rule=rule, data={"place": name})
        spot = {"state": state, "sha": "4a1b2c3", "checks": passed}
        return {s["step"]: s["result"] for s in ship_reads.place(name, spot, [move], led)["steps"]}

    assert live(shipper.SHIPPED, "shipper.shipped") == {"Preflight": "passed", "Deploy": "passed", "Live check": "none"}
    assert live("checking", "shipper.checking")["Live check"] == "waits"


def test_ships_reads_the_place_of_each_train_step_from_its_data_never_its_event_id(tmp_path):
    """STK-3335: a train's transitions carry the place they are about in their data's `place`, which Work > Ships reads
    to give each place its steps: the trains read the same once their ids say nothing, and on a ledger from before
    schema 4, whose data the step to 4 filled from the ids."""
    from conftest import aged
    led = SQLiteLedger(tmp_path / "ships.db")
    pol, now = make_trains(tmp_path, led, start=PINNED)
    for row in (r for r in led.rows(kind="ship") if r.id.startswith(shipper.TRAIN)):
        moves = list(led.transitions(row.id))
        for name in row.data["repos"]:              # each place's steps: as the page took them from the ids before
            assert [t for t in moves if t.data.get("place") == name] == \
                [t for t in moves if f"#train:{name}:" in t.event]

    def trains(ledger) -> str:
        return _json(ships_cli.data(pol, reads.read(ledger), tmp_path / ".mandately", {}, now, "WX-999")["trains"])
    want = trains(led)
    assert trains(aged(led, tmp_path / "old.db")) == want
    led.db.execute(f"UPDATE transitions SET event = 'x:' || seq WHERE row_id LIKE '{shipper.TRAIN}%'")
    led.db.commit()
    assert trains(led) == want


@pytest.mark.parametrize("upto", SHIP_STEPS)
def test_flows_ships_reads_the_ship_rules_and_the_trains_now_as_the_shipper_left_them(tmp_path, upto):
    """Flows > Ships (cli/shiprules.py, STK-3724) over the ledger the Shipper wrote in each of the canvas's four: the
    trains in each state now and what waits for a `ship` as core.shipper reads them, the rules as SHIP_YML and the
    schedule say, each value with where it comes from; on a laptop the rules alone."""
    led = SQLiteLedger(tmp_path / "ships.db")
    pol, now = make_trains(tmp_path, led, upto, PINNED)
    folder = tmp_path / ".mandately"
    d = shiprules.data(pol, folder, {}, reads.read(led), now)
    open_ = [r for r in led.rows(kind="ship") if r.data.get("via") == "train" and r.closed is None]
    assert d["now"] == {"trains": {st: sum(1 for r in open_ if r.state == st) for st in ("riding", "stopped", "failed")},
                        "waiting": len(shipper.waiting(pol, led))}
    assert d["now"]["waiting"] == (1 if upto == "Waits for ship" else 0)
    assert (d["has"], d["departure"]["time"], d["departure"]["from"]) == (True, "18:30", {
        "layer": "team", "file": "schedule.yml", "key": "jobs.departure.at", "set": True})
    assert [r["name"] for r in d["preflight"]["runs"]] == ["migrations-check"]
    assert d["preflight"]["from"]["runs"] == {"layer": "team", "file": "ship.yml", "key": "preflight.runs", "set": True}
    assert d["deploy"]["from"]["recommend"] == {"layer": "Mandately's own default", "file": "core/policy.py",
                                                "key": "_ship deploy.recommend", "set": True}
    assert (d["deploy"]["recommend"], d["deploy"]["within_min"], d["planes"]) == ("rollback", None, [])
    assert [c["url"] for c in d["smoke"]] == ["https://api.wexby.test/health"] and d["smoke_from"]["set"] is True
    assert [c["ship"] for c in d["classes"]] == [c.ship for c in pol.classes.values()]
    assert d["advanced"]["trains"] == [] and d["advanced"]["trains_from"]["set"] is False   # the default pack has none
    laptop = shiprules.data(pol, folder, {}, None, now)
    assert laptop["read"] is False and "now" not in laptop and laptop["departure"] == d["departure"]


@pytest.mark.parametrize("upto", SHIP_STEPS)
def test_ships_shows_each_scenario_of_the_board_as_the_shipper_left_it(tmp_path, upto):
    """The canvas's four: nothing to ship, what waits for `ship` with the departure and its ask, a failed live check
    with its ask's replies, and a preflight that stopped a train before its deploy."""
    led = SQLiteLedger(tmp_path / "ships.db")
    pol, now = make_trains(tmp_path, led, upto, PINNED)
    out = ships_cli.data(pol, reads.read(led), tmp_path / ".mandately", {}, now, "WX-999")
    shown = ([f["n"] for f in out["failed"]], [f["n"] for f in out["preflight"]], bool(out["next"]))
    assert shown == {"Nothing to ship": ([], [], False), "Waits for ship": ([], [], True),
                     "A ship failed": ([2], [], False), "Preflight failed": ([], [3], False)}[upto]
    if upto == "Waits for ship":
        n = out["next"]
        assert ([r["key"] for r in n["requests"]], n["changes"], n["repos"]) == (["WX-504"], ["wexby/web#95"],
                                                                                  ["wexby/web"])
        assert n["departure"]["time"] == "18:30" and n["ask"]["issue"] and n["control"] == "WX-999"
        assert n["live"] == ["https://api.wexby.test/health"]
        assert n["rules"]["departure"] == {"file": "schedule.yml", "key": "jobs.departure.at"}
    if upto == "A ship failed":
        (card,) = out["failed"]
        assert (card["issue"], card["changes"]) == ("WX-504", ["wexby/web#95"])
        assert [(w["text"], w["primary"]) for w in card["words"]] == [("rollback", True), ("rollforward", False),
                                                                      ("hold", False)]
        assert "answered 502, not 200" in card["why"]


@pytest.mark.parametrize("upto", DEPARTED_STEPS)
def test_ships_reads_a_departed_train_before_its_ship_with_its_issue_pin_changes_and_candidate(tmp_path, upto):
    """STK-4015, the owner's look of 2026-11-22: a train the departure pinned has no train row until a person's `ship`,
    so Work > Ships showed only the shipped trains and the next departure. It reads the departed train from the ledger
    as it stands: when it departed, its pin per repository, its changes at the pin, its requests, the issue its ask is on,
    and each place's release candidate, checking on its box until the time its result is read by, passed with the ship
    ask open, or failed with what failed. Next counts only what merged after the pin, under the next departure, and
    has no ask of its own: the ask that stands is the departed train's."""
    path = tmp_path / "ships.db"
    led = SQLiteLedger(path)
    pol, now = make_departed(tmp_path, led, upto, PINNED)
    out = ships_cli.data(pol, reads.read(led), tmp_path / ".mandately", {}, now, "WX-999")
    assert out["trains"] == [] and out["failed"] == out["preflight"] == []        # no `ship`: no train row yet
    (t,) = out["departed"]
    at = lambda m: (PINNED + timedelta(minutes=m)).isoformat()                    # noqa: E731
    assert (t["state"], t["issue"]) == ({"Candidate checking": "checking", "Candidate passed": "passed",
                                         "Candidate failed": "failed"}[upto], "WX-999")
    # its ASKING record's time while its ask waits; once posted, WX-999 keeps no row here, so when it was asked
    assert (t["at"], t["when"]) == ((at(30), "asked") if upto == "Candidate passed" else (at(10), "departed"))
    assert t["pin"] == {"wexby/api": "e1e1e1e", "wexby/web": "d2d2d2d"}
    assert t["changes"] == ["wexby/api#102", "wexby/web#101", "wexby/web#103"]   # not #104, merged after the pin
    assert t["requests"] == ["WX-601", "WX-602", "WX-604"] and "pins" not in t
    cands = {p["place"]: (p["pin"], p["candidate"]["state"], p["candidate"]["box"], p["candidate"]["read_by"],
                          p["candidate"]["said"]) for p in t["places"]}
    web, api = "mandately-0d22e6cedf", "mandately-7a41c09b2e"
    assert cands == {
        "Candidate checking": {"wexby/api": ("e1e1e1e", "checking", api, at(36), ""),
                               "wexby/web": ("d2d2d2d", "checking", web, at(36), "")},
        "Candidate passed": {"wexby/api": ("e1e1e1e", "passed", api, None, ""),
                             "wexby/web": ("d2d2d2d", "passed", web, None, "")},
        "Candidate failed": {"wexby/api": ("e1e1e1e", "checking", api, at(36), ""),
                             "wexby/web": ("d2d2d2d", "failed", web, None,
                                           "`bash check.sh`, exit 1: 2 of 40 page checks failed.")}}[upto]
    [ask] = [r for r in led.rows(kind="ask") if r.closed is None] or [None]
    if upto == "Candidate passed":                                                # the ship ask, open and linked
        assert t["asks"] == [{"issue": asks.own_issue(ask), "units": ["wexby/api", "wexby/web"], "at": at(30),
                              "text": "ship all"}] and asks.own_issue(ask) == "WX-999"
    else:
        assert ask is None and t["asks"] == []                                    # no ask before a pass
    rules = [*t["rules"].values(), *(p["candidate"]["rule"] for p in t["places"])]
    assert {(r["file"], r["key"]) for r in rules} == {
        ("core/shipper.py", "shipper.pin"), ("core/shipper.py", "shipper.told"), ("ship.yml", "candidate"),
        ("selection.yml", "train_file"), ("schedule.yml", "jobs.departure.at"), ("people.yml", "roles.ship")}
    n = out["next"]                                                               # only what merged after the pin
    assert ([r["key"] for r in n["requests"]], n["changes"], n["repos"]) == (["WX-603"], ["wexby/web#104"],
                                                                             ["wexby/web"])
    assert (n["ask"], n["control"], n["departure"]["time"]) == (None, None, "18:30")
    assert len(shipper.waiting(pol, led)) == 4                                    # the departure's own list: all four
    stored = ships_cli.data(pol, led, tmp_path / ".mandately", {}, now, "WX-999")
    assert _json(stored) == _json(out)                                            # the same through the read side


def test_a_departed_train_whose_ask_is_posted_takes_its_time_from_the_ledger_and_says_asked_when_it_has_none(tmp_path):
    """STK-4026: once the departed train's ask is posted, its `ASKING` record is gone, and Work > Ships read when it
    departed back out of the ask's event id, which STK-3335 forbids. It reads the departure's own transition on the
    issue it asked about (core.shipper `_hold_for_pass`, `#waits`); where the ledger keeps none, it says when the ask
    was posted, as `asked`, never a departure time it does not have."""
    at = lambda m: (PINNED + timedelta(minutes=m)).isoformat()                    # noqa: E731
    led = SQLiteLedger(tmp_path / "kept.db")
    pol, now = make_departed(tmp_path, led, KEPT, PINNED)
    assert not led.marks(shipper.ASKING)                                          # the ask is posted: no record
    (ask,) = [r for r in led.rows(kind="ask") if r.closed is None]
    assert ask.opened.isoformat() == at(30)
    (waits,) = [x for x in led.transitions("board:WX-999") if x.event == f"{asks.raised_by(ask)}#waits"]
    assert waits.at.isoformat() == at(10)
    out = ships_cli.data(pol, reads.read(led), tmp_path / ".mandately", {}, now, "WX-999")
    (t,) = out["departed"]
    assert (t["at"], t["when"], t["state"]) == (at(10), "departed", "passed")
    assert t["asks"][0]["at"] == at(30)
    led = SQLiteLedger(tmp_path / "none.db")                                      # WX-999 has no row: no transition
    pol, now = make_departed(tmp_path, led, "Candidate passed", PINNED)
    assert not led.marks(shipper.ASKING) and not list(led.transitions("board:WX-999"))
    (t,) = ships_cli.data(pol, reads.read(led), tmp_path / ".mandately", {}, now, "WX-999")["departed"]
    assert (t["at"], t["when"]) == (at(30), "asked")


def test_a_departed_train_leaves_a_train_asked_about_alone_to_its_own_ask_after_a_repin(tmp_path):
    """2026-12-04: the departure asked for the web train's `ship` alone once its release candidate passed, and the app
    train waited for its own. After a `repin` for the app, Work > Ships drew the web, riding at its own commit, at the
    departure's new one as "Candidate checking, waits for a box". The shipper never checks or asks again about a train
    it asked about alone (core.shipper `_waiting_asks`, `asked`), so the departed train shows only the places that still
    wait, with their pins, changes and issues; the asked one's own ask stands at its commit."""
    led = SQLiteLedger(tmp_path / "ships.db")
    pol, now = make_departed(tmp_path, led, REPINNED, PINNED)
    (rec,) = [json.loads(raw) for raw in led.marks(shipper.ASKING).values()]
    assert rec["asked"] == ["wexby/api"] and rec["pins"] == {"wexby/api": "e2" * 20, "wexby/web": "d3" * 20}
    out = ships_cli.data(pol, reads.read(led), tmp_path / ".mandately", {}, now, "WX-999")
    (t,) = out["departed"]
    assert [(p["place"], p["pin"], p["candidate"]["state"]) for p in t["places"]] == [
        ("wexby/web", "d3d3d3d", "checking")]
    assert (t["state"], t["pin"]) == ("checking", {"wexby/web": "d3d3d3d"})
    assert t["changes"] == ["wexby/web#101", "wexby/web#103", "wexby/web#104"]    # none of the api's
    assert "wexby/api" not in t["issues"]
    (ask,) = [r for r in led.rows(kind="ask") if r.closed is None]
    assert ask.data["units"] == ["wexby/api"] and ask.data["pin"]["wexby/api"] == "e1" * 20
    assert [a["units"] for a in t["asks"]] == [["wexby/api"]]                      # its own ask, at its own commit
    assert _json(ships_cli.data(pol, led, tmp_path / ".mandately", {}, now, "WX-999")) == _json(out)


def test_a_departed_train_gives_way_to_its_train_once_a_ship_is_said_and_shows_the_word_said_before(tmp_path):
    """Bo's `ship all` on the departed train's ask shows as said on Work > Ships before the watch's next pass
    (`said_on`); after it, the train has its row and the departed train is gone from the top, never shown twice, while
    Next still counts only what merged after the pin."""
    led = SQLiteLedger(tmp_path / "ships.db")
    pol, now = make_departed(tmp_path, led, "Candidate passed", PINNED)
    out = ships_cli.data(pol, reads.read(led), tmp_path / ".mandately", {}, now, "WX-999")
    words.say(led, RELEASER.id, RELEASER.name, "WX-999", "ship all", now)    # as the page keeps it (core.words)
    said = ships_cli.said_on(out, pol, led, RELEASER.id)
    assert [a.get("said_at") for d in said["departed"] for a in d["asks"]] == [now.isoformat()]
    assert ships_cli.said_on(out, pol, led, OWNER.id)["departed"][0]["asks"][0].get("said_at") is None
    led = SQLiteLedger(tmp_path / "said.db")
    pol, now = make_departed(tmp_path, led, SHIP_SAID, PINNED)
    out = ships_cli.data(pol, reads.read(led), tmp_path / ".mandately", {}, now, "WX-999")
    assert out["departed"] == []
    (train,) = out["trains"]
    assert train["pin"] == {"wexby/api": "e1e1e1e", "wexby/web": "d2d2d2d"} and train["word"]["issue"] == "WX-999"
    assert out["next"]["changes"] == ["wexby/web#104"]


@pytest.mark.parametrize("scenario", INBOX_STEPS)
def test_the_inbox_reads_each_scenario_of_the_board_ranked_with_its_rules_as_the_ledger_holds_it(tmp_path, scenario):
    """Now > Inbox (cli/inbox.py, STK-3714) on what waits for Ann as the watch keeps it, each of AppInbox's five: the
    three groups and their counts, the ranked list with every row's kind, class by name, age, whom it waits on and its
    rule with its file, the releases as one with the Planner's draft, the rule forming, the watch week, and the same
    through the read side as on the ledger itself."""
    path = tmp_path / "inbox.db"
    led = SQLiteLedger(path)
    pol, now = make_inbox(tmp_path, led, scenario, PINNED)
    person = "cara@wexby.test" if scenario == "Read only" else OWNER.id
    out = inbox_cli.data(pol, reads.read(led), person=person, control_issue="WX-999", now=now)
    assert _json(out) == _json(inbox_cli.data(pol, led, person=person, control_issue="WX-999", now=now))
    waits = scenario not in ("Nothing waits", "Read only")
    assert (out["counts"], out["clear"]) == (
        {"now": 8 if waits else 0, "settles": 2 if scenario == "Nothing waits" else 0},
        None if waits else "Nothing waits for you.")
    assert out["rules"]["rank"] == {"file": "core/needs_you.py", "key": "rank"} and out["watch"] is None
    if not waits:
        assert out["settles_line"] == ("2 items settle on their own. None needs you." if scenario == "Nothing waits"
                                       else "Nothing settles on its own now.")
        return
    rows = {i["issue"]: i for i in out["now"]}
    assert [(i["tag"], i["issue"]) for i in out["now"]] == [
        ("Problem", "WX-750"), ("Your go", "WX-710"), ("Ask", "WX-730"), ("Step", "WX-740"), ("Release", "WX-701"),
        ("Release", "WX-702"), ("Release", "WX-703"), ("Ship", "WX-999")]
    assert {k: (i["rule"]["file"], i["rule"]["key"]) for k, i in rows.items()} == {
        "WX-750": ("core/rerun.py", "gated"), "WX-710": ("classes.yml", "C.merge"), "WX-730": ("lifecycle.yml", "asks"),
        "WX-740": ("lifecycle.yml", "step"), "WX-701": ("classes.yml", "C.start"), "WX-702": ("classes.yml", "C.start"),
        "WX-703": ("classes.yml", "C.start"), "WX-999": ("classes.yml", "C.ship")}
    assert (rows["WX-710"]["rank"], rows["WX-710"]["holds"], rows["WX-710"]["age"]) == ("blocks 1 issue", ["WX-711"],
                                                                                        "2 hours")
    assert rows["WX-730"]["by"] == {"name": BUILDER.id, "kind": "agent"}
    assert rows["WX-710"]["forming"] == {"word": "go", "klass": "C"}
    assert [w["id"] for w in rows["WX-710"]["waits_on"]] == [OWNER.id, RELEASER.id]
    assert all(i["none"].startswith("If no answer: ") for i in out["now"] if i["kind"] != "signin")
    assert out["batch"]["hint"] == "WX-701, WX-702, WX-703: each confirmed by the Planner's draft."
    (forming,) = [f for f in proposals.forming(pol, led, None, None) if f.word == "go"]
    assert (forming.klass, forming.count, forming.of) == ("C", 2, 3)
    assert ("Try again now" in [a.get("label") for a in rows["WX-710"]["acts"]]) == (scenario == "An unposted ask")
    people = [OWNER.id, RELEASER.id, "cara@wexby.test"]
    assert same_numbers(pol, tmp_path / ".mandately", path, now, people, []) == {}


def test_the_inbox_says_the_watch_week_and_a_hold_that_stands(tmp_path):
    """In the watch week the Inbox says how many items would have reached the person, kept here unposted; a hold that
    stands says who said it (core.control `levers`)."""
    led = SQLiteLedger(tmp_path / "inbox.db")
    pol, now = make_inbox(tmp_path, led, now=PINNED)
    for n, word in enumerate(("watch", "hold")):
        e = Event("board", "issue.comment", now - timedelta(minutes=5 - n), "WX-999", OWNER, {"text": word},
                  id=f"board:lever-{word}")
        from mandately.core import control
        control.track(e, engine.apply(e, pol, led), pol, led, [], "WX-999")
    out = inbox_cli.data(pol, reads.read(led), person=OWNER.id, control_issue="WX-999", now=now)
    assert (out["watch"]["id"], out["watch"]["line"]) == (
        OWNER.id, "8 asks would have reached you; each stays here, unposted, until rules are on.")
    assert out["hold"]["id"] == OWNER.id
    named = inbox_cli.renamed(out, {OWNER.id: "Ann Smith"})
    assert (named["watch"]["by"], named["hold"]["by"], named["now"][1]["waits_on"][0]["name"]) == ("Ann Smith",) * 3


def test_projects_reads_each_epics_matrix_as_a_grid_with_what_keeps_it_from_being_full(tmp_path):
    """Now > Projects (cli/projects.py): the matrix of an epic as a grid, rows its project's inventory lines for the
    outcome item it serves, columns its playbook's definition of done, each cell as the Planner mapped it, and its gaps
    in words (core.phases `matrix_gaps`), naming its rule; each outcome item on its own path (done, in work, waiting on
    an issue to close, served by nothing), and outcome items over time rising as the builds close; the same through the
    read side."""
    path = tmp_path / "matrix.db"
    led = SQLiteLedger(path)
    pol, now = make_matrix(tmp_path, led, PINNED)
    register = admin._register(tmp_path / ".mandately")
    out = projects_cli.data(pol, reads.read(led), now, register, OWNER.id)
    (app,) = out["projects"]
    (m,) = app["matrices"]
    assert (m["request"], m["outcome"], m["columns"], m["mapped"], m["by"]) == (
        "WX-701", 1, ["tests", "docs", "check", "watch"], True, PLANNER.id)     # no role names the agent: its id
    named = dataclasses.replace(pol, aliases={**pol.aliases, "Planner": PLANNER.id})      # people.yml's alias does
    assert projects_cli.data(named, reads.read(led), now, register, OWNER.id)["projects"][0]["matrices"][0]["by"] == \
        "Planner"                                                                         # by its role (STK-3905)
    assert [(r["row"], r["from"]) for r in m["rows"]] == [("screen Overview", "ui.md#overview"),
                                                          ("screen Inbox", "ui.md#inbox")]
    assert {r["row"]: r["cells"] for r in m["rows"]} == MATRIX_CELLS
    assert (m["full"], m["gaps"]) == (False, ["1 blank cell: `screen Inbox`: docs"])
    assert m["rule"] == {"file": "core/phases.py", "key": "phases.matrix_full"}
    assert out["rules"]["checks"]["live_path"] == {"file": "playbooks.yml", "key": "checks.live_path"}
    assert out["rules"]["stages"] == {"file": "playbooks.yml", "key": "projects.stages"}
    assert app["move"]["holders"] == [OWNER.id]
    assert [(i["text"], i["state"], i["served_by"][:1] or [None]) for i in app["items"]] == [
        (t, MATRIX_PATHS[n][0], [MATRIX_PATHS[n][1]]) for n, t in enumerate(MATRIX_ITEMS, 1)]
    assert app["items"][3]["waits"] == ["after WX-704"] and app["flagged"] == 1
    weeks = [(w["done"], w["scope"]) for w in app["burnup"]["weeks"]]
    assert weeks[-1] == (2, 5) and weeks[0][0] == 0 and [d for d, _ in weeks] == sorted(d for d, _ in weeks)
    people = ["ann@wexby.test", "bo@wexby.test", "cara@wexby.test"]
    assert same_numbers(pol, tmp_path / ".mandately", path, now, people, []) == {}
    # its milestones (UI25, STK-3822), each with where its requests stand; the graph, its request with the outcome item
    # it serves and its plan's four items, WX-705 a column after WX-704, which it waits on
    assert [(m["name"], m["done"], [r["state"] for r in m["requests"]], m["reached"]) for m in app["milestones"]] == [
        ("Refunds on both screens", 2, ["done", "done", "open"], None), ("Refunds for everyone", 0, ["open", "open"], None)]
    (req,) = app["graph"]
    assert (req["key"], req["title"], req["state"], req["serves"], req["outcome"]) == (
        "WX-701", "refunds", "open", 1, MATRIX_ITEMS[0])
    assert [(i["key"], i["state"], i["after"], i["level"]) for i in req["items"]] == [
        ("WX-702", "done", [], 0), ("WX-703", "done", [], 0), ("WX-704", "open", [], 0), ("WX-705", "open", ["WX-704"], 1)]
    row = led.get("board:WX-704")                       # reached once its requests are closed, one done: the last close
    row.state, row.closed = pol.done_state, now
    led.put(row)
    assert [m["reached"] for m in projects.milestones("App", pol, led)] == [now.isoformat(), None]


def test_reports_burnup_across_projects_ends_on_the_week_shown(tmp_path):
    """Reports' burn-up across projects for a whole past week (core.report_reads `burnup`) draws that week last and the
    WEEKS before it, read at its last moment: never the next Monday's week, which is its exclusive end (STK-5767)."""
    from mandately.core import report_reads
    led = SQLiteLedger(tmp_path / "matrix.db")
    pol, now = make_matrix(tmp_path, led, PINNED)
    register = admin._register(tmp_path / ".mandately")
    for k in (1, 2):
        monday = now.date() - timedelta(days=now.weekday() + 7 * k)
        y, w, _ = monday.isocalendar()
        since, until, _ = reports_cli._week(f"{y}-W{w:02d}", False, now)
        got = report_reads.burnup(pol, reads.read(led), until, None, register)["weeks"]
        want = [f"W{(monday - timedelta(weeks=i)).isocalendar()[1]}" for i in range(projects.WEEKS - 1, -1, -1)]
        assert [x["week"] for x in got] == want and got[-1]["since"] == since.isoformat()
    since, until, _ = reports_cli._week(None, False, now)          # this week so far: up to now, this week last
    got = report_reads.burnup(pol, reads.read(led), until, None, register)["weeks"]
    assert got[-1]["since"] == since.isoformat()


def test_incidents_reads_every_open_incident_as_the_watch_kept_it(tmp_path):
    """Work > Incidents (cli/incidents.py) held to the ledger the watch wrote (`make_incidents`): each open incident,
    the most severe first, with its severity, issue, source and holder as its row keeps them, its path entered as its
    transitions say, what is said of it now (untriaged while it has no triage note, its fix in review, the quiet passes
    it was watched), the shift its critical one raised, every row naming its rule and file; and the same through the
    read side."""
    path = tmp_path / "incidents.db"
    led = SQLiteLedger(path)
    pol, now = make_incidents(tmp_path, led, start=PINNED)
    out = incidents_cli.data(pol, reads.read(led), {}, now, "WX-999")
    rows = {r.id: r for r in incidents.incidents(led)}
    assert [(i["severity"], i["name"], i["state"]) for i in out["incidents"]] == [
        ("critical", "Checkout errors over 2%", "triaging"), ("warning", "Login slow", "resolved"),
        ("warning", "Webhook retries piling up", "triaging")]
    for i in out["incidents"]:
        row = rows[i["id"]]
        assert (i["issue"], i["source"]["kind"], i["holder"]["id"]) == (row.data["issue"], row.data["source"],
                                                                       row.data["ops"])
        entered = {t.to_state: t.at.isoformat() for t in led.transitions(row.id)}
        assert {p["state"]: p["at"] for p in i["path"] if p["at"]} == entered
        assert [p["state"] for p in i["path"] if p["on"]] == [row.state]
        assert all(r["file"] and r["key"] for r in (i["rule"], i["state_rule"], i["source_rule"], i["now"]["rule"]))
    assert [i["id"] for i in out["incidents"] if i["now"]["kind"] == "untriaged"] == \
        [r.id for r in incidents.untriaged(led)]                        # health's untriaged, the same incidents
    assert [(i["now"]["kind"], i["now"].get("key"), i["now"].get("where"), i["now"].get("passes"))
            for i in out["incidents"]] == [("untriaged", None, None, None), ("quiet", None, None, 3),
                                           ("fix", "WX-59", "in review", None)]
    assert [(r["trigger"], r["by"]) for r in out["shift"]["raised"]] == [("sev1", "WX-100")]
    assert out["shift"]["right"] == "release" and out["sources"] == []      # {} connections: no source named
    people = ["ann@wexby.test", "bo@wexby.test", "cara@wexby.test"]
    assert same_numbers(pol, tmp_path / ".mandately", path, now, people, []) == {}


def test_record_pages_the_ledger_newest_first_by_index_and_finds_by_key_rule_and_person(made, tmp_path):
    """Record's browser (cli/record.py `page`, STK-3732) on a ledger ten times the made week: each page is the 50
    transitions before the last one shown, newest first, read by index in well under a second, and paging on gives
    every transition once; a find by an issue's key, a rule or a person (by the name the page knows them by) keeps what
    a whole read of the chain keeps, and a ledger with no store reads the same through its own chain; the chain's last
    links are the last transitions, with the start of each hash."""
    path, folder, end = made
    pol = team_rules(folder)
    names = {"bo@wexby.test": "Bo Lind"}
    small = copy(path, tmp_path / "small.db")
    whole = [(s, t) for s, t in small.chain() if not isinstance(t, core_chain.Erased)][::-1]
    finds = [("key", "WX-3", lambda t: t.row_id == "board:WX-3" or t.row_id.endswith(":WX-3")),
             ("rule", "Command.Release", lambda t: "command.release" in (t.rule or "").lower()),
             ("person", "Bo Lind", lambda t: t.actor == "bo@wexby.test")]
    snap = reads.read(small)                        # no `db`: the page reads its own chain
    for by, q, keeps in finds:
        found = record_cli.page(small, pol, names, by, q, limit=10 ** 6)
        assert [r["seq"] for r in found["rows"]] == [s for s, t in whole if keeps(t)] != [], (by, q)
        assert record_cli.page(snap, pol, names, by, q) == record_cli.page(small, pol, names, by, q)
    bo = record_cli.page(small, pol, names, "person", "bo@wexby.test")["rows"]
    assert bo and {r["by"] for r in bo} == {"Bo Lind"} and {r["by_kind"] for r in bo} == {"person"}
    links = record_cli.head(small, pol, names)
    assert [(r["seq"], r["hash"]) for r in links] == [(s, t.hash[:record_cli.HASH]) for s, t in whole[:4][::-1]]
    with pytest.raises(ValueError):
        record_cli.page(small, pol, names, "title", "x")

    large = copy(path, tmp_path / "large.db")
    grow(large, 10)
    seqs = [r[0] for r in large.db.execute("SELECT seq FROM transitions ORDER BY seq DESC")]
    took, seen, at = [], [], 1
    while True:
        t0 = time.perf_counter()
        found = record_cli.page(large, pol, names, at=at)
        took.append(time.perf_counter() - t0)
        seen += [r["seq"] for r in found["rows"]]
        assert found["total"] == len(seqs) and found["page"] == at
        if len(seen) >= found["total"]:
            break
        assert len(found["rows"]) == record_cli.PAGE
        at += 1
    assert seen == seqs and len(seqs) > 10_000
    assert record_cli.page(snap, pol, names, "key", "WX-3", at=2, limit=2) == record_cli.page(small, pol, names, "key", "WX-3",
                                                                                            at=2, limit=2)

    def finding() -> float:
        t0 = time.perf_counter()
        for by, q, _ in finds:
            record_cli.page(large, pol, names, by, q)
        record_cli.page(large, pol, names, "person", "nobody@wexby.test")     # a find that reads every row, keeps none
        return time.perf_counter() - t0

    def paging() -> list[float]:
        out = []
        for p in range(1, at + 1):
            t0 = time.perf_counter()
            record_cli.page(large, pol, names, at=p)
            out.append(time.perf_counter() - t0)
        return out
    found_in = finding()
    for _ in range(AGAIN):                          # timed again while one is over, each time's least kept (AGAIN)
        if max(took) < 1.0 and statistics.median(took) < 0.1 and found_in < 2.0:
            break
        took, found_in = [min(a, b) for a, b in zip(took, paging())], min(found_in, finding())
    assert max(took) < 1.0 and statistics.median(took) < 0.1 and found_in < 2.0, (max(took), took[:3], found_in)


def test_record_reads_retention_keys_training_and_exports_as_the_rules_and_the_watch_keep_them(made, tmp_path):
    """Record's stored reads, each tab's (cli/record.py `part`), over a made week with its record (`make_record`): each kind
    lifecycle.yml keeps, in the file's order, with tonight's removals as core.retention `due` reads them at the next
    `mand retention` run; each key by name only, its state as the watch's `rotation` row keeps it, the team's and the
    default pack's told apart, the one keys.yml no longer names retired; each person's training, current or due; the
    exports made, newest first; and a rule with its file on every row."""
    path, folder, end = made
    rules = tmp_path / ".mandately"
    shutil.copytree(folder / ".mandately", rules)
    for name, text in record_files(end).items():
        (rules / name).write_text(text)
    pol = core_policy.load(rules)
    led = copy(path, tmp_path / "l.db")
    make_record(led, end)
    snap = reads.read(led)
    d = _json({k: v for tab in record_cli.KEPT for k, v in record_cli.part(tab, pol, snap, rules, end).items()})
    r = d["retention"]
    assert [(k["kind"], k["days"]) for k in r["kinds"]] == [("run", 2), ("ask", 400)]
    at = datetime.fromisoformat(r["at"])
    assert r["job"] == "retention" and end < at <= end + timedelta(days=1) and (at.hour, at.minute) == (3, 0)
    due = core_retention.due(pol, led, at)
    assert r["total"] == len(due) > 0 and [x["row"] for x in r["removals"]] == [x.row_id for x in due[:20]]
    assert {k["kind"]: k["going"] for k in r["kinds"]} == {"run": sum(x.kind == "run" for x in due),
                                                          "ask": sum(x.kind == "ask" for x in due)}
    assert {k["kind"]: k["closed"] for k in r["kinds"]} == {
        k: sum(1 for x in led.rows(kind=k) if x.closed is not None) for k in ("run", "ask")}
    assert [x.row_id for x in core_retention.due(pol, led, at)] == [x.row_id for x in due]    # removed nothing
    keys = {k["name"]: k for k in d["keys"]["keys"]}
    assert d["keys"]["problem"] is None
    shown = {n: (keys[n]["state"], keys[n]["kept"], keys[n]["from"]) for n in
             ("OPENROUTER_API_KEY", "DEPLOY_KEY", "STRIPE_SECRET_KEY", "OLD_DEPLOY_KEY", "GITHUB_TOKEN")}
    assert shown == {"OPENROUTER_API_KEY": ("due", True, "team"), "DEPLOY_KEY": ("current", True, "team"),
                     "STRIPE_SECRET_KEY": ("held", False, "team"), "OLD_DEPLOY_KEY": ("retired", True, None),
                     "GITHUB_TOKEN": ("held", False, "the default pack")}
    assert [k["name"] for k in d["keys"]["keys"]][:2] == ["OPENROUTER_API_KEY", "DEPLOY_KEY"]    # due, then current
    assert {f for k in keys.values() for f in k} == {"name", "state", "kept", "due", "rotated", "every", "held_by",
                                                       "from", "rule", "state_rule"}    # a name, days and holders
    assert keys["OPENROUTER_API_KEY"]["state_rule"] == {"file": "lifecycle.yml", "key": "rotation.states.due"}
    assert keys["STRIPE_SECRET_KEY"]["held_by"] == ["outside:product"]
    t = d["training"]
    assert [(x["id"], x["topic"], x["state"]) for x in t["records"]] == [("ann@wexby.test", "AI literacy", "current"),
                                                                         ("bo@wexby.test", "AI literacy", "due")]
    assert t["none"] == [] and t["incomplete"] == 0
    (e,) = d["exports"]
    assert (e["id"], e["signer"], e["rows"], e["file"]) == ("ann@wexby.test", RECORD_SIGNER, 321,
                                                            "mandately-record-made.zip")
    assert d["ledger"] == {"rows": sum(1 for _ in led.rows()), "transitions": sum(1 for _ in led.transitions())}
    named = record_cli.renamed(d, {"ann@wexby.test": "Ann Smith"})
    assert named["exports"][0]["by"] == "Ann Smith" and named["training"]["records"][0]["by"] == "Ann Smith"
    assert named["training"]["records"][1]["by"] == "bo@wexby.test"     # nobody signed in as Bo: their people.yml id
    every = [*r["kinds"], *keys.values(), *t["records"], *d["exports"]]
    assert all(x["rule"]["file"] and x["rule"]["key"] for x in every)
    assert all(v["file"] and v["key"] for v in [*record_cli.RULES.values(), r["rule"], r["job_rule"], r["erasure_rule"]])


def test_projects_counts_outcome_items_done_each_week_from_their_last_close(tmp_path):
    """Outcome items over time (core.projects `burnup`): five ISO weeks, this one last; an item is done in the week
    its last serving issue closed done, and the scope is the list less what a person's word dropped, from the week the
    project's row opened. An issue that served an item and was cancelled after another closed done leaves it done in
    that week: only closes done count."""
    pol = team_rules(tmp_path)
    led = SQLiteLedger()
    now = datetime(2026, 11, 18, 12, tzinfo=timezone.utc)                     # a Wednesday, in W47
    for key, closed, state in (("WX-1", now - timedelta(days=15), pol.done_state),
                               ("WX-2", now - timedelta(days=8), pol.done_state),
                               ("WX-3", now - timedelta(days=1), pol.done_state), ("WX-4", None, "todo"),
                               ("WX-5", now - timedelta(days=15), pol.done_state),    # done in W45
                               ("WX-6", now - timedelta(days=1), "cancelled")):       # cancelled in W47
        led.put(Row(f"board:{key}", "request", state, now - timedelta(days=20), closed or now, closed=closed))
    led.put(Row("project:App", "project", "new_development", now - timedelta(days=16), now - timedelta(days=16)))
    project = {"name": "App", "items": [
        {"state": "true", "served_by": ["WX-1"]}, {"state": "true", "served_by": ["WX-2", "WX-3"]},
        {"state": "in work", "served_by": ["WX-4"]}, {"state": "dropped", "served_by": []},
        {"state": "true", "served_by": ["WX-5", "WX-6"]}]}
    b = projects.burnup(project, pol, led, now)
    assert [(w["week"], w["done"], w["scope"]) for w in b["weeks"]] == [
        ("W43", 0, 0), ("W44", 0, 0), ("W45", 2, 4), ("W46", 2, 4), ("W47", 3, 4)]
    assert b["rule"] == {"file": "core/outcomes.py", "key": "outcome_items"}


def test_incidents_with_none_open_says_the_change_fail_rate_this_week_as_dora_counts_it(tmp_path):
    """No incident: the three closed with their issues, the shift ended at its exit, and the fix shipped, so the deploy
    live when its incident opened failed: 1 of the 2 deploys that shipped new changes this week (core.metrics `dora`)."""
    led = SQLiteLedger(tmp_path / "incidents.db")
    pol, now = make_incidents(tmp_path, led, INCIDENT_STEPS[1], PINNED)
    out = incidents_cli.data(pol, reads.read(led), {"alerts": [{"kind": "sentry"}, {"kind": "grafana"}]}, now)
    assert out["incidents"] == [] and out["shift"] is None
    assert all(r.closed for r in incidents.incidents(led))
    monday = datetime.fromisoformat(out["fail_rate"]["since"])
    d = metrics.dora(pol, led, monday, now)
    assert (out["fail_rate"]["failed"], out["fail_rate"]["deploys"]) == (d["failed_deploys"], d["deploys_with_new_changes"]) == (1, 2)
    assert [s["name"] for s in out["sources"]] == ["Sentry", "Grafana alert"]


def test_incidents_lists_each_closed_in_the_last_30_days_newest_first_as_its_open_row_with_its_end(tmp_path):
    """Work > Incidents' closed section (STK-4024): Some closed's three incidents the watch closed with their issues,
    each its open row with when it closed, how long it was open, its outcome and its fix (WX-59, closed with its issue),
    never "untriaged" once closed; an incident a person filed under the `incident` playbook and a red main's, closed,
    alike; the open ones are not in it, and one closed more than 30 days before the read drops out."""
    from mandately.core import mainline
    led = SQLiteLedger(tmp_path / "incidents.db")
    pol, now = make_incidents(tmp_path, led, INCIDENT_STEPS[2], PINNED)
    out = incidents_cli.data(pol, reads.read(led), {}, now)
    rows = {r.id: r for r in incidents.incidents(led)}
    assert [i["name"] for i in out["incidents"]] == ["Search timeouts", "Queue lag over 5 minutes"]
    assert {i["id"] for i in out["incidents"]}.isdisjoint(c["id"] for c in out["closed"])
    assert [(c["issue"], c["state"], c["outcome"], c["open_min"], c["now"]["kind"],
             c["fix"] and (c["fix"]["key"], c["fix"]["where"])) for c in out["closed"]] == [
        ("WX-102", "closed", "done", 18, "closed", None), ("WX-101", "closed", "done", 16, "fix", ("WX-59", "closed")),
        ("WX-100", "closed", "done", 16, "closed", None)]
    for c in out["closed"]:
        row = rows[c["id"]]
        assert (c["closed"], c["open_min"]) == (row.closed.isoformat(),
                                                round((row.closed - row.opened).total_seconds() / 60))
        assert all(r["file"] and r["key"] for r in (c["rule"], c["state_rule"], c["source_rule"], c["now"]["rule"]))
    assert out["closed_days"] == incidents_cli.CLOSED_DAYS == 30
    assert out["rules"]["closed"] == {"file": "cli/incidents.py", "key": "CLOSED_DAYS"}
    first = rows[out["closed"][-1]["id"]].closed                       # a minute past its 30 days, WX-100 drops out
    assert [c["issue"] for c in incidents_cli.data(pol, reads.read(led), {}, first + timedelta(days=30, minutes=1))[
        "closed"]] == ["WX-102", "WX-101"]
    assert incidents_cli.data(pol, reads.read(led), {}, now + timedelta(days=31))["closed"] == []
    # a person's filing under the `incident` playbook, cancelled, and a red main, green again: closed the same way
    engine.apply(Event("board", "issue.created", now - timedelta(minutes=95), "WX-70", OWNER,
                       {"title": "Payments page blank", "status": "todo", "impact": "C",
                        "metadata": {"playbook": "incident", "severity": "sev2"}}, id="board:WX-70:created"), pol, led)
    engine.apply(Event("board", "issue.status", now - timedelta(minutes=5), "WX-70", OWNER,
                       {"from": "todo", "to": "cancelled"}, id="board:WX-70:cancelled"), pol, led)
    red = now - timedelta(days=2)
    led.put(Row(id=f"incident:{mainline.OF}:wexby/api@{red.isoformat()}", kind="incident", state="closed", opened=red,
                updated=red + timedelta(minutes=50), closed=red + timedelta(minutes=50), outcome="green",
                data={"of": mainline.OF, "source": mainline.OF, "repo": "wexby/api", "name": "main of wexby/api is red",
                      "severity": "sev2", "why": "a required check failed", "checks": []}))
    later = incidents_cli.data(pol, reads.read(led), {}, now)
    assert [(c["issue"] or c["name"], c["source"]["kind"], c["state"], c["outcome"], c["open_min"])
            for c in later["closed"]] == [("WX-70", "board", "closed", "cancelled", 90),
                                          ("WX-102", "grafana", "closed", "done", 18),
                                          ("WX-101", "grafana", "closed", "done", 16),
                                          ("WX-100", "sentry", "closed", "done", 16),
                                          ("main of wexby/api is red", mainline.OF, "closed", "green", 50)]
    (board,) = [c for c in later["closed"] if c["source"]["kind"] == "board"]
    assert [p["state"] for p in board["path"] if p["at"]] == ["open", "closed"] and board["now"]["kind"] == "closed"
    assert "WX-70" not in [i["issue"] for i in later["incidents"]]


from test_integrator_shipper import pol, with_ship  # noqa: E402,F401 (the train tables' fixtures)
from test_ship_train import rules  # noqa: E402,F401


def test_ships_shows_what_the_trains_own_issue_and_its_ask_say_on_the_same_ledger(rules):
    """The parity row: with selection.yml's train tables, each place's train issue (core.shipper `_file_trains`,
    `_describe`) and the ask it carries name the same changes, pin and state as Work > Ships on the same ledger
    (test_ship_train's departure: WX-21 and wx/api#30, pinned at 2222222, through web.yml and then app.yml)."""
    import re as re_
    from test_integrator_shipper import ANN, APP_AFTER_WEB, N, HubForge, hub
    from test_ship_train import Filing, depart, go, two_places
    from test_ship_waits import PIN
    pol = rules(PIN)
    fake, gh = hub(flows=APP_AFTER_WEB)
    board, forge, led = Filing(), HubForge(gh), SQLiteLedger()
    two_places(forge)
    fake.routes["/repos/wx/api/git/ref/heads/main"] = {"object": {"sha": N}}
    go(pol, led, board, forge, 6.5)
    depart(pol, led, board, forge, 7)
    board.say(9, "ship all", ANN, ref="WX-901")
    go(pol, led, board, forge, 10)
    forge.came_back(1, 14, N, "production", began=11)
    go(pol, led, board, forge, 15)
    out = ships_cli.data(pol, reads.read(led), None, {}, board.clock)
    (train,) = out["trains"]
    said = board.filed["WX-901"]["description"]
    listed = sorted(re_.findall(r"^- (?:[A-Z]+-\d+ \()?([\w-]+/[\w-]+#\d+)", said, re_.M))
    assert train["changes"] == listed == ["wx/api#21", "wx/api#30"]                    # the same changes
    assert train["pin"] == {"wx/api": N[:7]} and f"at {N[:7]}" in said                  # the same pin
    assert train["issues"] == {"wx/api (web.yml)": "WX-901", "wx/api (app.yml)": "WX-902"}
    states = {p["place"]: p["state"] for p in train["places"]}
    assert states == {"wx/api (web.yml)": "shipped", "wx/api (app.yml)": "riding"}       # the same state
    assert board.closed == ["WX-901"]                                                   # shipped: its issue closed
    [ask] = [r for r in led.rows(kind="ask")]
    assert ask.refs[0] == "board:WX-901" and ask.state == "answered" and out["next"] is None


@pytest.mark.parametrize("start", [PINNED, PINNED.replace(hour=12)], ids=["00:05", "12:00"])
def test_pull_requests_reads_each_open_change_as_the_merge_check_and_the_integrator_kept_it(tmp_path, start):
    """Work > Pull requests (cli/pulls.py) held to the ledger the watch wrote: every open change and no merged one, its
    verdict and why as its row keeps them at its head (core.watch `_judged`), who its ask waits on, the round it was
    sent back in, the Integrator's marks for its CI, the merges today alone or on a go, each row naming its rule and
    file; and the same through the read side. The replay starts at 00:05 UTC, just past the midnight `merges` counts
    from, and at noon (STK-3892)."""
    path = tmp_path / "changes.db"
    led = SQLiteLedger(path)
    pol, now = make_changes(tmp_path, led, start=start)
    out = pulls_cli.data(pol, reads.read(led), now, roles.load(tmp_path / ".mandately"))
    shown = {c["ref"]: c for c in out["changes"]}
    lands = {r.id.removeprefix("git:"): r for r in led.rows(kind="land")}
    assert sorted(shown) == sorted(k for k, r in lands.items() if r.closed is None) == [
        f"wexby/api#{n}" for n in (91, 93, 94, 95, 96, 97, 98, 99)]                 # #90 and #92 merged
    for ref, c in shown.items():
        j = lands[ref].data["judged"]
        assert (c["verdict"], c["why"], c["since"], c["sha"]) == (j["conclusion"], j["why"], j["since"],
                                                                  lands[ref].data["head_sha"][:7])
        assert c["rule"]["file"] and c["rule"]["key"] and c["says"], c
        assert c["issue_title"] == f"{c['issue']}: {CHANGE_TITLES[c['issue']]}"
    row = lambda n: shown[f"wexby/api#{n}"]                                     # noqa: E731
    assert [(n, row(n)["why"], row(n)["waits_on"], row(n)["marks"]) for n in (96, 95, 98, 93, 97, 99)] == [
        (96, "go", "person", {"ci": "none", "review": "none", "go": "wait"}),
        (95, "go", "person", {"ci": "none", "review": "none", "go": "wait"}),
        (98, "review", "agent", {"ci": "none", "review": "wait", "go": "none"}),
        (93, "changes", "agent", {"ci": "none", "review": "no", "go": "none"}),
        (97, "passed", None, {"ci": "wait", "review": "none", "go": "none"}),
        (99, "passed", None, {"ci": "wait", "review": "none", "go": "none"})]
    assert [c["ref"] for c in out["changes"]][:2] == ["wexby/api#96", "wexby/api#95"]   # a person's word first
    assert (row(94)["marks"], row(94)["says"], row(94)["rule"]) == (           # the review passed, its CI runs
        {"ci": "wait", "review": "ok", "go": "none"}, "The review passed it at eeeeeee. Merges when its required checks "
        "are green.", {"file": "core/integrator.py", "key": "integrator.merged"})
    landed = [t for t in led.transitions("git:wexby/api#91") if t.rule == "integrator.land_with"]
    assert landed and landed[-1].reason.endswith("waits to land with its set: WX-35 has no change open or merged.")
    assert (row(91)["marks"], row(91)["waits_on"], row(91)["lands_with"], row(91)["says"], row(91)["rule"]) == (
        {"ci": "ok", "review": "none", "go": "none"}, "rule", ["WX-35"],
        "Lands together with WX-35: WX-35 has no change open or merged.",
        {"file": "core/integrator.py", "key": "integrator.land_with"})
    asked = {a.data["change"]: a for a in led.rows(kind="ask") if a.closed is None}
    # the go was asked of Ann (`to`, STK-5443): she clears it, and Bo, who holds `go` too, may still answer it
    assert [x["name"] for x in row(96)["clears"]] == [asked["wexby/api#96"].data["to"]] == ["ann@wexby.test"]
    assert asked["wexby/api#96"].data["who"] == ["ann@wexby.test", "bo@wexby.test"]
    assert [x["name"] for x in row(95)["clears"]] == asked["wexby/api#95"].data["who"] == ["ann@wexby.test"]
    assert (row(96)["word"], row(95)["word"]["right"]) == (
        {"word": "go", "issue": "WX-21", "text": "go", "right": "go"}, "owner")
    assert row(95)["says"] == "An owner's path: infra/payments.tf. It waits for the owner's go."
    assert row(95)["rule"] == {"file": "sensitive.yml", "key": "go_paths"}
    assert row(96)["rule"] == {"file": "classes.yml", "key": "classes.C.merge"}
    assert (row(93)["round"], row(93)["rule"]) == ({"n": 2, "of": 2}, {"file": "classes.yml", "key": "review_rounds"})
    # an agent by its role, its id beside it (STK-3905): people.yml's alias names the board's Builder for the register
    assert row(93)["clears"] == [{"name": "Builder", "kind": "agent", "id": BUILDER.id}]
    assert row(98)["clears"] == [{"name": "Reviewer", "kind": "agent", "id": "Reviewer"}]
    assert row(97)["rule"] == {"file": "core/integrator.py", "key": "integrator.merged"}
    assert out["counts"] == {"held": {"n": 2, "oldest": row(96)["since"]}, "checking": {"n": 3, "unstarted": 1},
                             "asked": {"n": 1, "round": {"n": 2, "of": 2}},
                             "merges": {"n": 2, "alone": 1, "on_go": 1, "steward": 0, "since": out["counts"]["merges"]["since"]}}
    (k,) = out["known_red"]
    assert (k["check"], k["issue"], k["rule"]) == ("e2e-flaky", "WX-30", {"file": "sensitive.yml", "key": "known_red"})
    (u,) = out["unstarted"]
    updated = [t for t in led.transitions("git:wexby/api#99") if t.rule == "integrator.updated"]
    assert (u["number"], u["at_head"], u["updated_at"], u["woken_at"]) == (99, True, updated[0].at.isoformat(), None)
    people = ["ann@wexby.test", "bo@wexby.test", "cara@wexby.test"]
    assert same_numbers(pol, tmp_path / ".mandately", path, now, people, []) == {}


def test_pull_requests_reads_the_head_of_each_integrator_record_from_its_data_never_its_event_id(tmp_path):
    """STK-3335: the Integrator's records carry their head in their data's `sha`, which Work > Pull requests reads (the
    land set's wait, the change brought up to date whose checks never started): the page reads the same once their ids
    say nothing, and on a ledger from before schema 4, whose data the step to 4 filled from the ids."""
    from conftest import aged
    led = SQLiteLedger(tmp_path / "changes.db")
    pol, now = make_changes(tmp_path, led, start=PINNED)
    made = [t for t in led.transitions() if t.rule.startswith("integrator.")]
    assert {t.rule for t in made} >= {"integrator.land_with", "integrator.updated"}
    assert all(f":{t.data['sha']}:" in t.event for t in made)        # the head the page read from the id before
    want = _json(pulls_cli.data(pol, reads.read(led), now))
    assert _json(pulls_cli.data(pol, reads.read(aged(led, tmp_path / "old.db")), now)) == want
    led.db.execute("UPDATE transitions SET event = 'x:' || seq WHERE rule LIKE 'integrator.%'")
    led.db.commit()
    assert _json(pulls_cli.data(pol, reads.read(led), now)) == want


def test_an_agent_reads_by_the_role_dispatch_gave_it_work_as_else_by_the_one_the_register_names(tmp_path):
    """STK-3905 (cli/common.py `agent_roles`): an agent that clears a change is named by its role, its id beside it:
    the role dispatch gave it the issue as, the register's role whose agent people.yml's alias names, or, with
    neither, its id. A person is never in it."""
    from mandately.cli.common import agent_roles
    from mandately.core import open_changes
    from mandately.core.open_changes import as_agent
    pol = team_rules(tmp_path)
    register = roles.load(tmp_path / ".mandately")
    assert BUILDER.id not in agent_roles(pol, register)          # people.yml names it by its email alone
    given = Row("board:WX-1", "request", "in_progress", PINNED, PINNED, data={
        "assignee": BUILDER.id, "assignee_type": "agent",
        "dispatched": {"agent": BUILDER.id, "role": "Builder", "at": PINNED.isoformat()}})
    found = agent_roles(pol, register, [given])
    assert as_agent(BUILDER.id, found, pol) == {"name": "Builder", "kind": "agent", "id": BUILDER.id}
    assert as_agent(PLANNER.id, found, pol)["name"] == PLANNER.id                  # nothing names it: its id
    assert OWNER.id not in found and RELEASER.id not in found
    named = dataclasses.replace(pol, aliases={"Planner": PLANNER.id})
    assert as_agent(PLANNER.id, agent_roles(named, register), named)["name"] == "Planner"
    assert open_changes._builder(given, pol, {}) == [{"name": "Builder", "kind": "agent", "id": BUILDER.id}]


@pytest.mark.parametrize("upto", CHANGE_STEPS)
def test_pull_requests_shows_each_scenario_of_the_board_as_the_watch_left_it(tmp_path, upto):
    """The canvas's three: a busy list, a check on the known-red list that holds no change, and a change whose checks
    never started, brought up to date once."""
    led = SQLiteLedger(tmp_path / "changes.db")
    pol, now = make_changes(tmp_path, led, upto, PINNED)
    out = pulls_cli.data(pol, reads.read(led), now)
    shown = ([k["check"] for k in out["known_red"]], [u["number"] for u in out["unstarted"]], len(out["changes"]))
    assert shown == {"Busy": ([], [], 7), "A known red check": (["e2e-flaky"], [], 7),
                     "Checks never started": (["e2e-flaky"], [99], 8)}[upto]
    if upto == "A known red check":
        assert out["known_red"][0]["changes"] == [f"#{c['number']}" for c in out["changes"]]
        assert pol.known_red("wexby/api", "e2e-flaky") == "WX-30"


def test_a_go_said_on_the_page_shows_given_at_once_on_the_stored_list(tmp_path):
    """A `go` the person gave on the page waits for the watch's next pass (core.words): the stored list shows it given
    on the change it is for, and no other's."""
    led = SQLiteLedger(tmp_path / "changes.db")
    pol, now = make_changes(tmp_path, led, "Busy", PINNED)
    out = pulls_cli.data(pol, reads.read(led), now)
    words.say(led, RELEASER.id, RELEASER.name, "WX-21", "go")
    given = {c["ref"]: (c["word"] or {}).get("said_at") for c in pulls_cli.said_on(out, pol, led, RELEASER.id)["changes"]}
    assert given["wexby/api#96"] and not given["wexby/api#95"]
    assert pulls_cli.said_on(out, pol, led, OWNER.id) == out                       # another person's word: as stored


# --- a stored screen is served, its re-read queued --------------------------------------------------------------------
# --- Work > Starting (cli/starting.py, STK-3717) ---------------------------------------------------------------------
STARTING_SEEN = {  # each scenario's rows as (title, place, whom it waits on), in the order they start
    "Busy": [("VAT rounding", "expedite", "agent"), ("Coupon codes", "slot", "agent"),
             ("Export orders as CSV", "next", "agent"), ("Rate-limit the login", "waits", "agent"),
             ("Shipping zones", "held", "rule")],
    "Nothing waits": [("Coupon codes", "slot", "agent"), ("Export orders as CSV", "slot", "agent")],
    "Outside the window": [("VAT rounding", "expedite", "agent"), ("Coupon codes", "next", "rule")],
}
STARTING_SEEN["Hold stands"] = [*STARTING_SEEN["Busy"][:2], *((t, "waits", "person") for t, _, _ in STARTING_SEEN["Busy"][2:])]


@pytest.mark.parametrize("upto", START_STEPS)
def test_starting_reads_each_scenario_as_dispatch_kept_it(tmp_path, upto):
    """Work > Starting held to the ledger dispatch wrote: a row holds a slot exactly when core.dispatch `holds_slot`
    says so, each admission's rule is the selection.yml row dispatch recorded (`data.admission`) by its number, each
    role's slots are what dispatch counts (`_used`), and every row names its rule with its file; and the same through
    the read side."""
    path = tmp_path / "starting.db"
    led = SQLiteLedger(path)
    pol, now = make_starting(tmp_path, led, upto, PINNED)
    register = roles.load(tmp_path / ".mandately")
    out = starting_cli.data(pol, reads.read(led), register, STARTING_CONTROL, now)
    assert [(r["title"], r["place"], r["waits_on"]) for r in out["rows"]] == STARTING_SEEN[upto]
    sel = pol.selection
    for r in out["rows"]:
        row = led.get(f"board:{r['key']}")
        assert r["holds"] == dispatch.holds_slot(row, led), r
        assert r["rule"]["file"] and r["rule"]["key"] and r["why"].endswith("."), r
        adm = row.data.get("admission") or {}
        if r["rule"]["file"] == "selection.yml" and " row " in r["rule"]["key"]:
            table, _, n = r["rule"]["key"].partition(" row ")
            assert sel[table][int(n) - 1]["why"] == adm["why"] == r["rule"]["why"], r
    by_role = {s["role"]: s for s in out["slots"]}
    builder = by_role["Builder"]
    agent = pol.person(next(iter(starting_reads._agents(led)["Builder"]), ""))
    assert (builder["n"], builder["of"]) == (dispatch._used(agent, pol, led), 3)
    assert builder["rule"] == {"file": "roles/builder.md", "key": "capacity"}
    assert out["counts"]["all"] == len(out["rows"]) == sum(out["counts"][k] for k in ("person", "agent", "rule"))
    assert out["nothing_waits"] == (upto == "Nothing waits")
    assert bool(out["hold"]) == (upto == "Hold stands") and out["window"]["open"] == (upto != "Outside the window")
    if upto == "Hold stands":
        assert (out["hold"]["by"], out["hold"]["issue"]) == ("ann@wexby.test", STARTING_CONTROL)
        waiting = [r for r in out["rows"] if not r["holds"]]
        assert waiting and all((r["why"], r["rule"], r["who"]) == (
            "Waits while the hold stands, until someone says release.",
            {"file": "core/control.py", "key": "control.hold"}, {"name": "ann@wexby.test", "kind": "person"})
            for r in waiting), waiting
        assert out["counts"]["person"] == len(waiting)
    if upto == "Outside the window":
        opens = datetime.fromisoformat(out["window"]["next"])
        assert opens > now and selection.in_window(opens, pol.selection["params"])
        assert (out["window"]["expedite"], out["window"]["wip"]) == ({"n": 1, "of": 1}, {"n": 0, "of": 1})
    if upto == "Busy":
        held, after, nxt = (next(r for r in out["rows"] if r["place"] == p) for p in ("held", "waits", "next"))
        assert [(x["key"], x["request"]) for x in builder["holders"]] == [("WX-36", "WX-35"), ("WX-34", "WX-33")]
        assert held["rule"]["reads"] == ["rule_class"]                     # the fact's name stays in the rule
        assert held["why"] == "A row needs a fact Mandately cannot read: who filed it, which sets its class."
        first = next(r for r in out["rows"] if r["place"] == "slot")
        assert after["why"] == f"Waits on {first['key']} to close first."
        assert nxt["rule"]["key"] == "params.wip" and ", about " in nxt["why"]       # the closed request's 90 minutes
        row = led.get(f"board:{nxt['key']}")            # a person's wait: the ask to them, by its issue (core.waits)
        row.data["metadata"] = {**(row.data.get("metadata") or {}), "waiting_on": f"answered {nxt['key']}: Ann's pick"}
        led.put(row)
        (got,) = [r for r in starting_cli.data(pol, reads.read(led), register, STARTING_CONTROL, now)["rows"]
                  if r["key"] == nxt["key"]]
        assert (got["place"], got["waits_on"], got["rule"]["key"]) == ("waits", "person", "waits.holds person"), got
        assert got["why"] == f"Waits on answered {nxt['key']}: Ann's pick.", got
    people = ["ann@wexby.test", "bo@wexby.test"]
    assert same_numbers(pol, tmp_path / ".mandately", path, now, people, []) == {}


def test_starting_shows_a_made_up_teams_week_without_admission_rows(made, tmp_path):
    """The default pack has no admission rows: no window, a request holds a slot once an item of it is given, and each
    released request still names why it waits and its rule (its plan, its filing, a role's slots)."""
    path, folder, end = made
    pol = team_rules(folder)
    led = copy(path, tmp_path / "made.db")
    out = starting_cli.data(pol, reads.read(led), admin._register(folder / ".mandately"), None, end)
    assert out["window"] is None and out["hold"] is None and out["rows"]
    released = [r for r in led.rows(kind="request") if starting_reads.listed(r, pol, led, None)]
    assert sorted(r["key"] for r in out["rows"]) == sorted(r.id.removeprefix("board:") for r in released)
    assert all(r["rule"]["file"] and r["rule"]["key"] and r["why"] for r in out["rows"])
    assert {r["place"] for r in out["rows"]} <= {"next", "held", "waits"}


def test_starting_names_who_said_a_hold_as_the_person_reads_it(tmp_path):
    """The read keeps ids; `said_on` names the person who said the control issue's hold and a request's own hold, by
    the names the page knows (core.names `names`), as the bar does."""
    found = {"hold": {"by": OWNER.id, "at": "2026-11-17T09:00:00+00:00", "issue": "WX-999"}, "mode": None,
             "rows": [{"key": "WX-3", "who": {"name": OWNER.id, "kind": "person"},
                       "why": f"On hold by {OWNER.id} until someone says release on it."},
                      {"key": "WX-4", "who": {"name": "Builder", "kind": "agent"}, "why": "Builder took it at 09:00."}]}
    pol = team_rules(tmp_path)
    out = starting_cli.said_on(found, pol, SQLiteLedger(":memory:"), OWNER.id, {OWNER.id: OWNER.name})
    assert out["hold"]["by"] == OWNER.name
    assert [(r["who"]["name"], r["why"]) for r in out["rows"]] == [
        (OWNER.name, f"On hold by {OWNER.name} until someone says release on it."), ("Builder", "Builder took it at 09:00.")]
    assert found["rows"][0]["who"]["name"] == OWNER.id                  # the stored screen is never changed


def test_a_time_in_a_starting_sentence_says_its_day_unless_it_is_today(tmp_path):
    """As the page's `startingAt` says a time: the clock alone today, in the team's time zone, else with its day; a
    slot taken two days ago reads so in its row."""
    pol = team_rules(tmp_path / "rules")
    now = datetime(2026, 11, 18, 15, 0, tzinfo=timezone.utc)
    assert starting_reads._clock("2026-11-18T08:43:00+00:00", pol, now) == "08:43"
    assert starting_reads._clock("2026-11-16T08:43:00+00:00", pol, now) == "08:43 on 16 November"
    assert starting_reads._clock("2026-11-16T08:00:00+00:00", pol, now, day=True) == "08:00 Monday"
    led = SQLiteLedger(tmp_path / "starting.db")
    start = PINNED - timedelta(days=2)
    pol, last = make_starting(tmp_path, led, "Busy", start=start)
    out = starting_cli.data(pol, reads.read(led), roles.load(tmp_path / ".mandately"), STARTING_CONTROL, PINNED)
    (slot,) = [r for r in out["rows"] if r["place"] == "slot"]
    took = datetime.fromisoformat(slot["at"])
    assert slot["why"] == f"Builder took it at {took:%H:%M} on {took.day} {took:%B}."


def opener(path: Path):
    """A keeper's `opened`: a connection of the queue's own thread to the ledger file."""
    @contextlib.contextmanager
    def opened():
        led = SQLiteLedger(path)
        try:
            yield led
        finally:
            led.db.close()
    return opened


# --- Reports > Reports and Spend (STK-3730) ------------------------------------------------------------------------------
def reports_read(pol, snap, state, now: datetime, week: str | None = None, by=None, **k) -> dict:
    """Reports' parts as one (cli/reports.py `PARTS`, each `part`), over one snapshot."""
    return {key: v for name in reports_cli.PARTS for key, v in reports_cli.part(name, pol, snap, state, now, week, by=by,
                                                                                  **k).items()}


def test_reports_reads_every_number_and_section_as_the_core_counts_them(made, tmp_path):
    """Reports (cli/reports.py) on a made-up team's week, held to core.metrics: every MEASURES key in its order as
    `measure` counts the week, the three of HEADLINE marked, each naming core/metrics.py and its key and the definition
    the module's docstring gives it; merged changes per week as `measure` counts each week; time in each state as
    `flow`, in lifecycle.yml's order; what the rules said as `verdicts`; delivery as `dora`; each section of
    cli/dashboards REPORTS, then the training records; the week before not measured where nothing was recorded; and
    the baseline beside each number once baseline.json is recorded, as Overview reads it."""
    from mandately.cli import dashboards
    path, folder, end = made
    pol = team_rules(folder)
    led = copy(path, tmp_path / "reports.db")
    week = reports_cli.iso(end - timedelta(days=1))                  # the made week: this week has nothing yet
    d = reports_read(pol, reads.read(led), None, end, week)
    since, until = END_WEEK = (end - timedelta(days=7), end)
    m = metrics.measure(pol, led, since, until)
    assert (d["week"]["iso"], d["week"]["recorded"], d["week"]["last_recorded"]) == (week, True, False)
    assert [(x["key"], x["value"]) for x in d["measures"]] == [(k, m.get(k)) for k, _ in metrics.MEASURES]
    assert [x["key"] for x in d["measures"] if x["headline"]] == list(metrics.HEADLINE)
    for x in d["measures"]:
        assert x["rule"] == {"file": "core/metrics.py", "key": x["key"]} and f"\n- {x['definition']}:" in metrics.__doc__
        assert x["last"] is None and x["baseline"] is None
        assert (x["why"] is None) == (x["value"] is not None)
    assert [w["n"] for w in d["merged"]["weeks"]] == [None, None, None, m["merged_changes"]]
    f = metrics.flow(pol, led, *END_WEEK)
    assert {s_["state"]: s_["median_h"] for s_ in d["flow"]["states"]} == f["time_in_state_median_h"]
    named = [s_ for s_ in pol.states if s_ in f["time_in_state_median_h"]]        # lifecycle.yml's order, then the rest
    assert [s_["state"] for s_ in d["flow"]["states"]] == named + [s_ for s_ in f["time_in_state_median_h"]
                                                                 if s_ not in named]
    v = metrics.verdicts(pol, led, *END_WEEK)
    assert [(r["verdict"], r["n"]) for r in d["verdicts"]["rows"]] == [(k, v["counts"].get(k, 0)) for k in
                                                                       metrics.VERDICT_KEYS]
    assert (d["verdicts"]["asks"], d["verdicts"]["agreed"]) == (v["counts"]["ask"], v["asks_agreed"])
    dora = metrics.dora(pol, led, *END_WEEK)
    assert d["delivery"]["rows"][0] == {"key": "deploys", "label": "Deploys", "text": str(dora["deploys"]),
                                        "last": None, "baseline": None}
    assert [s_["name"] for s_ in d["sections"]] == [n for n, _ in dashboards.REPORTS] + ["literacy"]
    esc = next(s_ for s_ in d["sections"] if s_["name"] == "escapes")
    assert [r["text"] for r in esc["rows"]] == [dashboards.report_cell(f"escapes.{k}", metrics.escapes(
        pol, led, *END_WEEK)) for k, _ in metrics.ESCAPE_KEYS]
    assert all(s_["rule"] == {"file": "core/metrics.py", "key": s_["name"]} for s_ in d["sections"])
    lit = next(s_ for s_ in d["sections"] if s_["name"] == "literacy")
    assert [(r["key"], r["text"]) for r in lit["rows"]] == [("literacy.current", "0"), ("literacy.due", "0"),
                                                            ("literacy.no_record", "2")]   # Ann and Bo, no record
    assert d["baseline"]["recorded"] is False and d["watch"] is None
    # two weeks on, an hour in, nothing is recorded: not measured, and the week before is measured. That one holds
    # what the made week's last pass recorded at its end, a filing read again (core.intake `refiled`)
    later = reports_read(pol, reads.read(led), None, end + timedelta(days=7, hours=1))
    assert (later["week"]["recorded"], later["week"]["last_recorded"]) == (False, True)
    assert next(x for x in later["measures"] if x["key"] == "merged_changes")["last"] == str(
        metrics.measure(pol, led, end, end + timedelta(days=7))["merged_changes"])
    # a baseline recorded: each number beside it, as Overview reads it (core.metrics `rebase`)
    state = tmp_path / "state"
    state.mkdir()
    first = metrics.measure(pol, led, START, START + timedelta(days=3))
    (state / "baseline.json").write_text(json.dumps({**first, "window": {
        "from": START.isoformat(), "to": (START + timedelta(days=3)).isoformat(), "weeks": first["weeks"]}}))
    based = reports_read(pol, reads.read(led), state, end, week)
    base = metrics.rebase(pol, led, first, (START, START + timedelta(days=3)), True)[0]
    tile = next(x for x in based["measures"] if x["key"] == "merged_per_week")
    assert based["baseline"]["recorded"] and tile["baseline"] == f"{base['merged_per_week']:g}"
    assert based["merged"]["baseline"] == base["merged_per_week"]
    assert all(r["baseline"] is not None for s_ in based["sections"][:3] for r in s_["rows"])


def test_reports_names_oversight_hours_caps_as_mandatelys_own_default_read_from_the_constant(made, tmp_path, monkeypatch):
    """Oversight hours on Reports name where their caps come from, Mandately's own default core/metrics.py
    OVERSIGHT_CAPS (STK-2980, UI30), with the caps in words as the Issue page says them, read from the constant and never
    typed; no other number names one, and a slice keeps it."""
    path, folder, end = made
    pol = team_rules(folder)
    led = copy(path, tmp_path / "reports.db")
    week = reports_cli.iso(end - timedelta(days=1))
    c = metrics.OVERSIGHT_CAPS
    named = {"from": {"layer": "Mandately's own default", "file": "core/metrics.py", "key": "OVERSIGHT_CAPS",
                      "set": True},
             "caps": c, "says": f"Each answer counts up to {c['ask']} min, each step {c['step']}, each review {c['review']}."}
    for by in (None, metrics.Slice("class", None)):
        d = reports_read(pol, reads.read(led), None, end, week, by=by)
        assert {x["key"]: x["own_default"] for x in d["measures"] if x["own_default"]} == {
            "oversight_hours_per_merged": named}
    monkeypatch.setattr(metrics, "OVERSIGHT_CAPS", {"ask": 5, "step": 45, "review": 20})
    assert reports_cli.caps()["says"] == "Each answer counts up to 5 min, each step 45, each review 20."
    assert reports_cli.caps()["caps"] == {"ask": 5, "step": 45, "review": 20}


def test_reports_over_a_slice_counts_what_core_metrics_counts_for_it_and_says_what_it_does_not_slice(made, tmp_path):
    """Reports with a filter on (`by`, a core.metrics `Slice`): every number as `measure`, `flow`, `verdicts` and
    `dora` count the slice; no `by` reads as before the filters; the baseline is not shown beside the slice and says it
    is the whole team's, and so does each report section, each with its rule. Each filter offers the values the week's
    requests hold, each one a slice `sliced` keeps requests in, and `parse_by` reads what `by_key` writes."""
    path, folder, end = made
    pol = team_rules(folder)
    led = copy(path, tmp_path / "sliced.db")
    week = reports_cli.iso(end - timedelta(days=1))
    span = (end - timedelta(days=7), end)
    state = tmp_path / "state"
    state.mkdir()
    first = metrics.measure(pol, led, START, START + timedelta(days=3))
    (state / "baseline.json").write_text(json.dumps({**first, "window": {
        "from": START.isoformat(), "to": (START + timedelta(days=3)).isoformat(), "weeks": first["weeks"]}}))
    whole = reports_read(pol, reads.read(led), state, end, week)
    assert whole == reports_read(pol, reads.read(led), state, end, week, by=None)
    assert whole["slicing"]["by"] is None and whole["slicing"]["baseline"] is None
    assert all(s_["not_sliced"] is None for s_ in whole["sections"])
    facts = {f["fact"]: f for f in whole["slicing"]["facts"]}
    assert list(facts) == list(metrics.FACTS) and whole["slicing"]["rule"] == {"file": "core/metrics.py",
                                                                               "key": "sliced"}
    requests = {r.id for r in led.rows(kind="request")}
    for f in facts.values():                         # each option holds requests as `sliced` reads them
        assert f["none"] == f"{f['fact']}:"
        for o in f["options"]:
            assert reports_cli.parse_by(o["key"]) == metrics.Slice(f["fact"], o["value"])
            assert metrics.sliced(pol, led, metrics.Slice(f["fact"], o["value"])) & requests, o
    assert [o["value"] for o in facts["class"]["options"]] and facts["agent"]["options"]
    by = metrics.Slice("class", facts["class"]["options"][0]["value"])
    part = reports_read(pol, reads.read(led), state, end, week, by=by)
    m = metrics.measure(pol, led, *span, by)
    assert [(x["key"], x["value"]) for x in part["measures"]] == [(k, m.get(k)) for k, _ in metrics.MEASURES]
    assert part["measures"] != whole["measures"]
    f = metrics.flow(pol, led, *span, by=by)
    assert {s_["state"]: s_["median_h"] for s_ in part["flow"]["states"]} == f["time_in_state_median_h"]
    v = metrics.verdicts(pol, led, *span, by)
    assert [(r["verdict"], r["n"]) for r in part["verdicts"]["rows"]] == [(k, v["counts"].get(k, 0)) for k in
                                                                          metrics.VERDICT_KEYS]
    d = metrics.dora(pol, led, *span, by)
    assert part["delivery"]["rows"][0]["text"] == str(d["deploys"]) and part["merged"]["weeks"][-1]["n"] == \
        m["merged_changes"]
    # what core.metrics does not slice: no baseline number beside the slice, and the sections say whose they are
    assert all(x["baseline"] is None for x in part["measures"]) and part["merged"]["baseline"] is None
    assert all(r["baseline"] is None for r in part["delivery"]["rows"])
    assert part["slicing"]["baseline"] == {"says": "whole team, not sliced", "rule": {"file": "core/metrics.py",
                                                                                      "key": "rebase"}}
    assert [s_["not_sliced"] for s_ in part["sections"]] == [
        {"says": "whole team, not sliced", "rule": {"file": "core/metrics.py", "key": s_["name"]}}
        for s_ in part["sections"]]
    assert part["slicing"]["by"]["key"] == reports_cli.by_key(by) and reports_cli.parse_by("project:") == \
        metrics.Slice("project", None)
    for wrong in ("class", "colour:red", "nothing"):
        with pytest.raises(ValueError, match="is not a filter this page offers"):
            reports_cli.parse_by(wrong)


def test_reports_says_the_watch_week_as_verdicts_counts_it_since_watch_was_said(made, tmp_path):
    from mandately.core import control
    path, folder, end = made
    pol = team_rules(folder)
    led = copy(path, tmp_path / "watch.db")
    begun = end - timedelta(days=2)
    w = reports_cli.watching(pol, led, control.Levers(issue="WX-999", watching=Transition(
        "board:WX-999", begun, "open", "ann@wexby.test", "person", rule="control.watch")), end)
    v = metrics.verdicts(pol, led, begun, end)
    assert (w["decisions"], w["asks"], w["agreed"]) == (sum(v["counts"].values()), v["counts"]["ask"], v["asks_agreed"])
    assert w["rule"] == {"file": "core/metrics.py", "key": "verdicts"} and w["since"] == begun.isoformat()


def test_a_week_is_one_the_picker_offers_and_never_one_to_come():
    now = datetime(2026, 11, 17, 9, tzinfo=timezone.utc)
    assert [w["iso"] for w in reports_cli.weeks(now)][:3] == ["2026-W47", "2026-W46", "2026-W45"]
    assert reports_cli.week_of(None, now) is None and reports_cli.week_of("2026-W47", now) is None
    assert reports_cli.week_of("2026-W40", now) == "2026-W40"
    for wrong in ("2026-W48", "2026-W99", "last week", "2026-47"):
        with pytest.raises(ValueError, match="is not a week this page can show"):
            reports_cli.week_of(wrong, now)


def test_each_grafana_link_names_a_dashboard_the_stack_ships():
    shipped = {json.loads(p.read_text())["uid"]: json.loads(p.read_text())["title"]
               for p in (Path(__file__).resolve().parents[1] / "deploy" / "grafana" / "dashboards").glob("*.json")}
    assert {uid: title for uid, title in reports_cli.GRAFANA.values()} == \
        {uid: shipped[uid] for uid, _ in reports_cli.GRAFANA.values()}


@pytest.mark.parametrize("upto", SPEND_STEPS)
def test_spend_reads_each_budget_as_the_daily_reading_kept_it(tmp_path, upto):
    """Spend (cli/spend_page.py) held to the rows core.spend's daily reading wrote (`make_spend`): each budget's state,
    spend, warn line, cap and pace as its row keeps them, the ask that went out past a line, what it counts and where
    each value comes from; the spend connections, one feeding no budget not used by the rules; the task over its cap with
    its ask; the runs with no cost; the seat; every row naming its rule and file."""
    from mandately.cli import local
    led = SQLiteLedger(tmp_path / "ledger.db")
    pol, now = make_spend(tmp_path, led, upto, PINNED)
    d = spend_cli.data(pol, reads.read(led), local.load_connections(tmp_path / ".mandately"), now)
    by = {b["name"]: b for b in d["budgets"]}
    assert list(by) == ["agents", "boxes", "ci"]
    agents = by["agents"]
    row = led.get(spend.row_id("agents", d["month"]))
    assert (agents["state"], agents["mtd"], agents["cap"], agents["warn_at"], agents["pace"]) == (
        {"Warned": "warned", "Past its cap": "past_cap"}[upto], {"Warned": 412.0, "Past its cap": 512.0}[upto], 500.0,
        400.0, row.data["pace"])
    assert agents["ask"]["issue"] == row.data["ask_issue"] and agents["ask"]["open"]
    assert agents["sources"] == ["OpenRouter"] and agents["counts_runs"]
    assert agents["from"]["warn"] == {"layer": "team", "file": "prices.yml", "key": "caps.agents.warn", "set": True}
    assert by["boxes"]["from"]["warn"]["set"] is False and by["boxes"]["warn_at"] == 70.0
    assert (by["boxes"]["state"], by["boxes"]["mtd"]) == ("open", 7.8)
    assert (by["ci"]["state"], by["ci"]["sources"], by["ci"]["counts_runs"]) == ("no_source", [], False)
    assert [(s_["name"], s_["used"], s_["bill"]) for s_ in d["sources"]] == [
        ("OpenRouter", True, "OpenRouter bill"), ("GitHub Actions", False, "GitHub Actions bill")]
    [task] = d["tasks_over"]
    assert (task["issue"], task["cost"], task["cap"], task["ask"]["open"]) == ("WX-56", 14.2, 10.0, True)
    assert (d["unpriced"]["runs"], d["unpriced"]["issues"]) == (2, ["WX-58", "WX-60"])
    [seat] = d["seats"]
    assert (seat["name"], seat["list"], seat["billed"], seat["covered_by"]) == ("claude-team", 150.0, 0.0,
                                                                               "startup credits")
    rules = [r for b in d["budgets"] for r in (b["rule"], b["state_rule"], b["ask_rule"])] + \
        [s_["rule"] for s_ in d["sources"]] + [task["rule"], seat["rule"], *d["rules"].values()]
    assert all(r["file"] and r["key"] for r in rules)
    named = spend_cli.renamed(d, {"ann@wexby.test": "Ann Smith"})
    assert named["budgets"][0]["ask"]["who"] == ["Ann Smith"]


def test_a_request_is_served_the_stored_screen_until_the_feed_moves_then_reads_it_once_as_of_the_new_position(
        made, tmp_path):
    """STK-4782: a stored screen serves while the change feed has not moved past it; the first request after a move
    reads it then, as of the new position, and stores it by that position. Only a screen too old with nothing changed
    (and the typical cost of work, which the issue page never waits for) is served as stored with its re-read queued."""
    path, folder, end = made
    pol = team_rules(folder)
    led = copy(path, tmp_path / "l.db")
    clock = [end]
    keeper = reads.Keeper(clock=lambda: clock[0])
    n = [0]

    def compute(snap, now):
        n[0] += 1
        return flows_cli.data(pol, snap, [], now)
    first, at = keeper.screen(led, "flows", pol.version, compute)            # nothing stored: read now
    assert n[0] == 1 and at == end.isoformat()
    assert keeper.screen(led, "flows", pol.version, compute) == (first, at) and n[0] == 1    # served as stored
    assert keeper.screen(SQLiteLedger(tmp_path / "l.db"), "flows", pol.version, compute)[0] == first and n[0] == 1
    keeper.screen(led, "flows", "other rules", compute)                     # none stored for other rules: read now
    assert n[0] == 2
    keeper.screen(led, "flows", pol.version, compute)
    assert n[0] == 3
    board = BoardSource("multica", [Event("board", "issue.created", end + timedelta(minutes=5), "WX-950",
                                           OWNER, {"title": "One more", "impact": "C"}, id="board:new-950")])
    watch.run_once(pol, SQLiteLedger(tmp_path / "l.db"), board, start=end, now=end + timedelta(minutes=10))
    clock[0] = end + timedelta(minutes=10)
    data, at = keeper.screen(led, "flows", pol.version, compute)            # a pass: the first ask reads it, then
    assert at == clock[0].isoformat() and n[0] == 4
    assert keeper.stored(led, "flows", value=False)["mark"] == reads.position(led)
    assert keeper.screen(led, "flows", pol.version, compute) == (data, at) and n[0] == 4     # kept by that position
    clock[0] += timedelta(seconds=reads.MAX_AGE + 1)                        # too old: served, read again by refresh
    assert keeper.screen(led, "flows", pol.version, compute)[1] == at and n[0] == 4
    keeper.refresh(led, "flows", pol.version, compute)
    assert n[0] == 5
    again = reads.Keeper(clock=lambda: clock[0])                            # a restart: still stored
    assert again.screen(led, "flows", pol.version, compute)[0] is not None and n[0] == 5

    queued = reads.Keeper(clock=lambda: clock[0], opened=opener(tmp_path / "l.db"))    # the page's keeper
    led.set_mark("projects:zoom:Launch", "C")                               # the feed moved
    queued.screen(led, "flows", pol.version, compute)
    assert n[0] == 6 and queued.reads == 1 and not queued.reading("flows")  # read at the first ask, nothing queued
    for _ in range(2):
        queued.screen(led, "flows", pol.version, compute)
    queued.settle()
    assert n[0] == 6 and queued.reads == 1                                  # current: served as stored
    clock[0] += timedelta(seconds=reads.MAX_AGE + 1)
    for _ in range(3):                                                      # too old: asked three times, read once
        queued.screen(led, "flows", pol.version, compute)
    queued.settle()
    assert n[0] == 7 and queued.reads == 2

    queued.typical(led, pol)                                                # stored too long ago: its re-read queued
    queued.settle()
    typical, reads_now = queued.typical(led, pol), queued.reads             # the typical cost: stored
    led.set_mark("projects:zoom:Launch", "B")
    with queued.lock:                                                       # the queue's read waits for the lock
        assert queued.typical(led, pol) == typical and queued.reads == reads_now   # served however far it moved
    queued.settle()
    assert queued.reads == reads_now + 1                                    # read again by the queue


def test_requests_that_ask_at_once_after_a_move_wait_for_one_read_and_get_it_as_of_the_new_position(made, tmp_path):
    """STK-4782: the screen the feed moved past is read once under the keeper's lock; the requests asking meanwhile
    wait for it and take what it stored, and a request's own read tells no listener (its answer carries it)."""
    path, folder, end = made
    pol = team_rules(folder)
    copy(path, tmp_path / "l.db")
    opened = lambda: SQLiteLedger(tmp_path / "l.db")  # noqa: E731
    keeper, told, n = reads.Keeper(clock=lambda: end), [], [0]
    keeper.listeners.append(lambda k, a: told.append(k))
    reading, go_on = threading.Event(), threading.Event()

    def compute(snap, now):
        n[0] += 1
        reading.set()
        assert go_on.wait(60)
        return {"rows": len(snap._rows)}
    go_on.set()
    keeper.screen(opened(), "slow", pol.version, compute)                   # stored
    reading.clear()
    go_on.clear()
    other = opened()
    other.put(Row("board:WX-960", "request", "todo", end, end, data={"title": "New"}))
    mark = reads.position(other)
    answers: list = []
    asks = [threading.Thread(target=lambda: answers.append(keeper.screen(opened(), "slow", pol.version, compute)))
            for _ in range(4)]
    for t in asks:
        t.start()
    assert reading.wait(60)
    time.sleep(0.2)                                                         # the others ask meanwhile
    go_on.set()
    for t in asks:
        t.join(60)
    assert n[0] == 2 and len(answers) == 4 and len({json.dumps(a, sort_keys=True) for a in answers}) == 1
    assert keeper.stored(other, "slow", value=False)["mark"] == mark and told == []


def test_a_new_version_of_the_read_side_makes_the_read_tables_again(made, tmp_path, monkeypatch):
    path, folder, end = made
    pol = team_rules(folder)
    led = copy(path, tmp_path / "l.db")
    keeper = reads.Keeper(clock=lambda: end)
    keeper.screen(led, "flows", pol.version, lambda snap, now: flows_cli.data(pol, snap, [], now))
    old = reads.VERSION
    monkeypatch.setattr(reads, "VERSION", "next")
    assert reads.Keeper(clock=lambda: end).stored(led, "flows")["version"] == old
    n = [0]
    reads.Keeper(clock=lambda: end).screen(led, "flows", pol.version,
                                           lambda snap, now: n.__setitem__(0, n[0] + 1) or {})
    assert n[0] == 1
    assert {r[0] for r in led.db.execute("SELECT key FROM read_store")} == {"version", reads.LINEAGE, "flows"}
    assert led.db.execute("SELECT version FROM read_store WHERE key = 'version'").fetchone()[0] == "next"


# --- a ledger ten times as large ------------------------------------------------------------------------------------
BOUND = {"issue page": 0.3}                     # the brief's done-when, in seconds
AGAIN = 2                                       # a time over its bound here is timed again up to this many times, each
#                                                 one's least kept: a moment of the runner's load passes, and a read that
#                                                 grew is slow every time (STK-5431: 0.053 s over 0.05 and 3.11 s over 3 at
#                                                 load 10 to 19; STK-5816, as tests/test_speed.py `AGAIN`)
MOVED = 3.0                                     # seconds a screen's first answer after the ledger moved takes here,
#                                                 read at the ask (STK-4782: Flows 1.2 s, the rest 0.5 s at most)


def said(pol, name: str, now: datetime):
    """What the page reads on top of each stored screen (cli/admin.py), by screen: None for one it serves as stored."""
    if name == "forming":
        return lambda v, led, since: proposals.said_on(v, led, since)
    if name.startswith("inbox:"):
        return lambda v, led, _: inbox_cli.said_on(v, pol, led, name.removeprefix("inbox:"), now)
    if name.startswith("projects:"):
        return lambda v, led, _: {**v, "projects": projects.waiting_on(v["projects"], led)}
    if name == "ships":
        return lambda v, led, _: ships_cli.said_on(v, pol, led, "ann@wexby.test")
    if name == "pull-requests":
        return lambda v, led, _: pulls_cli.said_on(v, pol, led, "ann@wexby.test")
    if name == "incidents":
        return lambda v, led, _: incidents_cli.said_on(v, pol, led, "ann@wexby.test")
    if name == "starting":
        return lambda v, led, _: starting_cli.said_on(v, pol, led, "ann@wexby.test")
    if name == "runner":
        return lambda v, led, _: runner_cli.said_on(v, pol, led, "ann@wexby.test")
    return None


def _reads(keeper, led, pol, folder, now, people, keys) -> dict[str, float]:
    """The median time of each screen read as stored, and of an issue page, in seconds."""
    out = {}
    for name, compute in screens(pol, folder, now, people).items():
        keeper.screen(led, name, pol.version, compute)                  # stored once
        times = []
        for _ in range(5):
            t0 = time.perf_counter()
            keeper.screen(led, name, pol.version, compute, said=said(pol, name, now))
            times.append(time.perf_counter() - t0)
        out[name] = statistics.median(times)
    times = []
    for key in keys:
        t0 = time.perf_counter()
        issues.page(pol, keeper.part(led, key, pol), key, now)
        times.append(time.perf_counter() - t0)
    out["issue page"] = statistics.median(times)
    return out


def test_on_a_ledger_ten_times_as_large_the_screens_read_in_the_same_time_and_a_pass_adds_seconds(made, tmp_path):
    path, folder, end = made
    pol = team_rules(folder)
    rules = folder / ".mandately"
    people = ["ann@wexby.test", "bo@wexby.test"]
    small = copy(path, tmp_path / "small.db")
    large = copy(path, tmp_path / "large.db")
    grow(large, 10)
    rows = [led.db.execute("SELECT count(*) FROM rows").fetchone()[0] for led in (small, large)]
    assert rows[1] >= 9 * rows[0]
    keys = ["WX-1", "WX-17", "WX-60", "WX-90"]
    took = {"small": {}, "large": {}}
    for _ in range(AGAIN + 1):                      # timed again while one is over, each time's least kept (AGAIN)
        for name, led in (("small", small), ("large", large)):
            got = _reads(reads.Keeper(clock=lambda: end), led, pol, rules, end, people, keys)
            took[name] = {k: min(v, took[name].get(k, v)) for k, v in got.items()}
        slow = {k: (round(took["small"][k], 4), round(v, 4)) for k, v in took["large"].items()
                if v > max(3 * took["small"][k], 0.05)}
        if not slow and took["large"]["issue page"] < BOUND["issue page"]:
            break
    assert slow == {}, slow                         # flat: a stored screen and an issue's page cost their own size
    assert took["large"]["issue page"] < BOUND["issue page"]

    keeper = reads.Keeper(clock=lambda: end)        # a pass on the large ledger, and every screen read again after it
    for name, compute in screens(pol, rules, end, people).items():
        keeper.screen(large, name, pol.version, compute)
    later = end + timedelta(minutes=10)
    more = BoardSource("multica", [Event("board", "issue.created", end + timedelta(minutes=k), f"WX-{960 + k}",
                                       OWNER, {"title": f"More {k}", "impact": "C"}, id=f"board:more-{k}")
                                 for k in range(5)])
    t0 = time.perf_counter()
    watch.run_once(pol, large, more, start=end, now=later)
    keeper.clock = lambda: later
    for name, compute in screens(pol, rules, later, people).items():
        keeper.refresh(large, name, pol.version, compute)
    assert time.perf_counter() - t0 < 60            # seconds, not minutes

    page_side = reads.Keeper(clock=lambda: later)   # the page's keeper, warm: each screen asked again after a pass,
    for name, compute in screens(pol, rules, later, people).items():     # then after a word, is read at the ask
        page_side.screen(large, name, pol.version, compute, said=said(pol, name, later))
    least: dict[str, float] = {}
    for m in range(AGAIN + 1):                      # a pass and a word again while one is over, each least kept (AGAIN)
        start = later + timedelta(minutes=10 * m)
        again = BoardSource("multica", [Event("board", "issue.created", start + timedelta(minutes=k),
                                              f"WX-{970 + 5 * m + k}", OWNER, {"title": f"Again {k}", "impact": "C"},
                                              id=f"board:again-{m}-{k}") for k in range(5)])
        late = {}
        for change in (lambda: watch.run_once(pol, large, again, start=start, now=start + timedelta(minutes=10)),
                       lambda: words.say(large, OWNER.id, OWNER.name, "WX-1", "go")):
            change()
            for name, compute in screens(pol, rules, later, people).items():
                n, t0 = page_side.reads, time.perf_counter()
                page_side.screen(large, name, pol.version, compute, said=said(pol, name, later))
                late[name] = max(late.get(name, 0), time.perf_counter() - t0)
                if name != reads.TYPICAL:           # the issue page's typical cost: served as stored, never waited for
                    assert page_side.reads == n + 1, name
                    assert page_side.stored(large, name, value=False)["mark"] == reads.position(large), name
        for key in keys:                            # the first issue page from a new keeper: a restart
            t0 = time.perf_counter()
            issues.page(pol, reads.Keeper(clock=lambda: later).part(large, key, pol), key, later)
            late[f"issue page {key}"] = time.perf_counter() - t0
        least = {k: min(v, least.get(k, v)) for k, v in late.items()}
        over = {k: round(v, 3) for k, v in least.items()
                if v > (BOUND["issue page"] if k.startswith("issue page") else MOVED)}
        if not over:
            break
    assert over == {}, over


# --- the stack's page reads through it ------------------------------------------------------------------------------
from test_signin import _signed_in, call, current, multica, repo, sign_in  # noqa: E402,F401
from test_words import team, watch_pass  # noqa: E402,F401
from test_forming import Forge, stack  # noqa: E402,F401
from test_overview import seed  # noqa: E402
from stack_page import NOT_SCREENS, kept_routes  # noqa: E402


# built behind their page: each screen's `Kept.behind` (cli/page.py) and the rules forming (cli/admin.py `_forming`)
BEHIND = ("/api/forming", *(k.route for s in page.found() for k in s.kept if k.behind))


@pytest.mark.parametrize("path", [r for r in kept_routes() if r not in BEHIND])    # every kept read (`Kept`) the page
def test_each_screen_is_served_as_stored_until_the_ledger_changes(team, path):      # reads in the request
    seed(team)
    h, _ = sign_in(team, "tok-ann")
    keeper = team.keeper
    status, _, first = call(team, "GET", path, headers=h)
    assert status == 200, first
    assert datetime.fromisoformat(first["as_of"])
    keeper.settle()
    n = keeper.reads
    status, _, again = call(team, "GET", path, headers=h)
    assert status == 200 and again["as_of"] == first["as_of"]       # served as stored
    keeper.settle()
    assert keeper.reads == n                                        # nothing changed: nothing queued
    status, _, data = call(team, "POST", "/api/word", {"issue": "WX-8", "text": "go"}, headers=h)
    assert status == 200, data                                      # a word waits on the ledger: the feed moved
    status, _, data = call(team, "GET", path, headers=h)
    assert status == 200 and data["as_of"] != first["as_of"]        # read at the ask, as of the new position
    assert keeper.reads == n + 1 and not data.get("reading")
    assert call(team, "GET", path, headers=h)[2]["as_of"] == data["as_of"] and keeper.reads == n + 1
    once = _once(team)
    watch_pass(team)                                                # the pass recorded it
    assert call(team, "GET", path, headers=h)[0] == 200
    keeper.settle()
    # the pass settles last week, so Overview's numbers keep it and the baseline once (cli/overview.py `settled`): a
    # read each
    assert keeper.reads == n + 2 + _once(team) - once


def _once(team) -> int:
    """How many past parts the page keeps once (read_store's `once:` keys)."""
    led = SQLiteLedger(team.ledger)
    try:
        return led.db.execute("SELECT COUNT(*) FROM read_store WHERE key LIKE 'once:%'").fetchone()[0]
    finally:
        led.db.close()


@pytest.mark.parametrize("path", BEHIND)
def test_a_part_built_behind_its_page_answers_at_once_and_is_kept_in_the_queue(team, path):
    """STK-5472: a slow part of a page (What is off, the rules forming) is never read in the request. With nothing kept
    it answers no value, only that it reads, and the keeper's queue reads it and tells the push; once the ledger moved
    the last one kept is served at once, marked `reading`, and read again behind it."""
    seed(team)
    h, _ = sign_in(team, "tok-ann")
    told: list[str] = []
    team.keeper.listeners.append(lambda key, _at: told.append(key))
    status, _, first = call(team, "GET", path, headers=h)
    assert status == 200 and first == {"as_of": None, "reading": True}
    team.keeper.settle()
    assert told                                                     # kept anew: the push names it (cli/events.py)
    kept = call(team, "GET", path, headers=h)[2]
    assert kept["as_of"] and kept["reading"] is False
    assert call(team, "POST", "/api/word", {"issue": "WX-8", "text": "go"}, headers=h)[0] == 200    # the ledger moved
    stale = call(team, "GET", path, headers=h)[2]
    assert (stale["as_of"], stale["reading"]) == (kept["as_of"], True)
    team.keeper.settle()
    assert call(team, "GET", path, headers=h)[2]["as_of"] != kept["as_of"]


@pytest.mark.parametrize("path", BEHIND)
def test_a_part_whose_queued_read_ends_before_the_answer_still_says_it_reads(team, path, monkeypatch):
    """The keeper's queue can read a fast part and end before the request asks whether it reads (a fast part did,
    under load in CI): the answer still says it reads, the first
    time and once the ledger moved, so the page asks again (core.reads `Keeper.asked`). Each read ends here before the
    request answers."""
    seed(team)
    h, _ = sign_in(team, "tok-ann")
    screen = team.keeper.screen

    def screen_then_settle(*a, **k):
        out = screen(*a, **k)
        team.keeper.settle()
        return out
    monkeypatch.setattr(team.keeper, "screen", screen_then_settle)
    status, _, first = call(team, "GET", path, headers=h)
    assert status == 200 and first == {"as_of": None, "reading": True}
    kept = call(team, "GET", path, headers=h)[2]
    assert kept["as_of"] and kept["reading"] is False                # nothing queued by this ask
    assert call(team, "POST", "/api/word", {"issue": "WX-8", "text": "go"}, headers=h)[0] == 200    # the ledger moved
    stale = call(team, "GET", path, headers=h)[2]
    assert (stale["as_of"], stale["reading"]) == (kept["as_of"], True)


def test_after_a_pass_no_screen_is_read_and_a_page_asking_again_gets_it_as_of_the_new_position(team):
    """STK-4782: after its pass the watch reads no screen (STK-4742 still read the live and the warm ones): it says
    that the ledger moved, and the first answer to a page that asks again for a screen then is read as of the new
    position, kept by it, so a later ask reads none."""
    seed(team)
    keeper = team.keeper
    heads = [sign_in(team, token)[0] for token in ("tok-ann", "tok-bo")]

    def open_every_screen() -> dict:
        out = {}
        for h in heads:
            for path in kept_routes():
                status, _, data = call(team, "GET", path, headers=h)
                assert status == 200, (path, data)
                out[(h["X-Mand-Token"], path)] = data.get("as_of")
        keeper.settle()
        return out
    open_every_screen()
    before = open_every_screen()                                    # each screen read and kept
    status, _, data = call(team, "POST", "/api/word", {"issue": "WX-8", "text": "go"}, headers=heads[0])
    assert status == 200, data                                      # a word waits on the ledger: the feed moved
    watch_pass(team)
    n = keeper.reads
    assert team.passed() is True and keeper.reads == n              # said; no screen read for it
    after = open_every_screen()                                     # each page asks again: read then
    assert keeper.reads > n
    assert [k for k, at in after.items() if at is not None and at == before[k] and k[1] not in BEHIND] == []  # new
    # (a part built behind its page answers the last one kept, marked `reading`, and is read again in the queue)
    led = SQLiteLedger(team.ledger)
    try:
        marks = {k: m for k, m in led.db.execute("SELECT key, mark FROM read_store").fetchall()
                 if k not in NOT_SCREENS and not k.startswith((reads.ASIDE, "once:")) and k != reads.TYPICAL}
        assert set(marks.values()) == {reads.position(led)}, marks
    finally:
        led.db.close()
    n = keeper.reads
    open_every_screen()
    assert keeper.reads == n                                        # kept by that position: nothing read again
    assert team.passed() is False                                   # nothing moved: nothing said


def test_a_pass_that_records_nothing_says_nothing(team):
    seed(team)
    watch_pass(team)
    team.passed()
    for _ in range(2):
        assert watch_pass(team).recorded == 0
        assert team.passed() is False                               # its marks rewrote what they held: no change


def test_a_persons_own_word_shows_on_the_forming_list_asked_after_it(stack):
    """Not now, Never propose this, Undo and Propose: each moves the ledger, so the rules forming asked after it is read
    again behind the Inbox (STK-5472: served as kept, read in the keeper's queue), once for each, and shows it."""
    from test_forming import ISSUES as ANSWERED, PAST, PR, REPO, decide, put
    put(stack, ANSWERED, shift=PAST)
    h, _ = sign_in(stack, "tok-ann")
    (f,) = current(stack, "/api/forming", headers=h)[2]["forming"]
    assert f["state"] == "ready"
    n = stack.keeper.reads

    def shown():
        data = current(stack, "/api/forming", headers=h)[2]
        return data["forming"][0], data["as_of"]
    first = shown()[1]
    assert decide(stack, "not_now")[0] == 200
    f, at = shown()
    assert (f["state"], f["by"], f["can_propose"]) == ("deferred", "Bo Lind", True) and f["at"] and at != first
    assert stack.keeper.reads == n + 1
    assert decide(stack, "never")[0] == 200
    assert shown()[0]["state"] == "never"
    assert decide(stack, "undo")[0] == 200
    assert shown()[0]["state"] == "ready"
    bo, _ = sign_in(stack, "tok-bo")
    assert call(stack, "POST", "/api/propose", {"rule": "classes.C.start"}, headers=bo)[0] == 200
    f, _ = shown()
    assert (f["state"], f["pull_request"], f["url"], f["can_propose"]) == ("open", f"{REPO}#1", PR, False)
    assert stack.keeper.reads == n + 4
    led = SQLiteLedger(stack.ledger)
    try:                                                            # what today's code reads on the ledger itself
        (direct,) = proposals.forming(core_policy.load(stack.rules), led)
    finally:
        led.db.close()
    assert (direct.state, direct.pull_request) == (f["state"], f["pull_request"])


def test_a_screen_shown_as_kept_draws_the_new_read_once_it_is_in(team, browser):
    from mandately.core import shipper
    from test_overview import TRAIN_WORD
    seed(team)
    page = _signed_in(team, browser)
    try:
        ov = page.locator("[data-overview]")
        ov.locator("[data-failed-ship]").wait_for()
        led = SQLiteLedger(team.ledger)
        try:                                                        # the Shipper worked through the word
            row = led.get(shipper.TRAIN + TRAIN_WORD)
            row.data["rollforward"] = {"by": "ann@wexby.test"}
            led.put(row)
        finally:
            led.db.close()
        page.locator("[data-ov-read]").click()                    # read at the ask, as of the new position
        ov.locator("[data-failed-ship]").wait_for(state="detached")
        assert page.errors == []
    finally:
        page.close()


# --- Postgres alike ---------------------------------------------------------------------------------------------------
def test_in_postgres_the_feed_the_tables_and_every_screen_read_as_in_sqlite(made, tmp_path, postgres_dsn):
    from mandately.adapters.postgres import PostgresLedger, copy_from_sqlite
    path, folder, end = made
    pol = team_rules(folder)
    src = copy(path, tmp_path / "l.db")
    grow(src, 2)
    dsn = postgres_dsn()
    copy_from_sqlite(src, PostgresLedger(dsn))
    led = PostgresLedger(dsn)
    snap = reads.read(led)
    for kind in (None, "request", "run", "land"):
        assert [r.id for r in snap.rows(kind)] == [r.id for r in led.rows(kind)]
    assert list(snap.transitions()) == list(led.transitions())
    people = ["ann@wexby.test", "bo@wexby.test"]
    keys = board_keys(lambda: PostgresLedger(dsn))
    assert same_numbers(pol, folder / ".mandately", lambda: PostgresLedger(dsn), end, people, keys[:30]) == {}

    keeper = reads.Keeper(clock=lambda: end)              # another writer moves it on, by the triggers
    first = keeper.advance(led)
    other = PostgresLedger(dsn)
    at = end + timedelta(hours=1)
    other.put(Row("board:WX-900", "request", "todo", at, at, data={"title": "New", "parent": "WX-1"}))
    other.record(Transition("board:WX-900", at, "todo", "ann@wexby.test", "person", event="e900"))
    row = other.get("board:WX-2")
    row.data["title"] = "Renamed"
    other.put(row)
    other.set_mark("projects:zoom:Launch", "C")
    other.set_cursor("watch:board", at)                   # a cursor moves nothing
    mark = reads.position(led)
    other.put(other.get("board:WX-2"))                    # nor a write that changes nothing
    other.set_mark("projects:zoom:Launch", "C")
    assert other.record(Transition("board:WX-900", at, "todo", "ann@wexby.test", "person", event="e900")) is False
    assert reads.position(led) == mark
    part = reads.Keeper().part(led, "WX-1", pol)           # a restart's issue page: by the feed, no snapshot
    assert part.get("board:WX-900") is not None
    moved = keeper.advance(led)
    assert moved is not first
    whole = reads.read(led)
    assert list(moved.rows()) == list(whole.rows()) and list(moved.transitions()) == list(whole.transitions())
    lineage = {tuple(r) for r in led.db.execute("SELECT row_id, key, how FROM read_lineage")}
    assert ("board:WX-900", "WX-1", "child") in lineage
    assert lineage == {(rid, k, how) for rid, row in whole._rows.items() for k, how in reads.relations(row)}
    n = [0]
    compute = lambda snap, now: n.__setitem__(0, n[0] + 1) or flows_cli.data(pol, snap, [], now)    # noqa: E731
    keeper.refresh(led, "flows", pol.version, compute)    # stored by `same_numbers` before the writes: read again
    keeper.refresh(PostgresLedger(dsn), "flows", pol.version, compute)
    assert n[0] == 1
    other.set_cursor("watch:git", at)
    keeper.screen(led, "flows", pol.version, compute)
    keeper.refresh(led, "flows", pol.version, compute)
    assert n[0] == 1                                      # the watch's cursors change no screen
    other.set_mark("projects:zoom:Launch", "B")
    keeper.screen(led, "flows", pol.version, compute)
    assert n[0] == 2                                      # the feed moved: the first ask reads it (STK-4782)
    assert keeper.stored(led, "flows", value=False)["mark"] == reads.position(led)
    keeper.screen(PostgresLedger(dsn), "flows", pol.version, compute)
    keeper.refresh(led, "flows", pol.version, compute)
    assert n[0] == 2                                      # kept by that position


def test_in_postgres_an_issue_page_never_waits_for_a_screen_being_read_again(made, tmp_path, postgres_dsn):
    from mandately.adapters.postgres import PostgresLedger, copy_from_sqlite
    path, folder, end = made
    dsn = postgres_dsn()
    copy_from_sqlite(copy(path, tmp_path / "l.db"), PostgresLedger(dsn))
    took = beside_a_slow_read(team_rules(folder), lambda: PostgresLedger(dsn), end)
    assert max(took.values()) < SLOW / 2, took                     # a wait takes SLOW (the SQLite case above)


def test_loops_reads_every_reactions_row_and_job_with_its_rule_its_runs_and_its_next_run(tmp_path):
    """Flows > Loops (cli/loops.py, STK-3726) over the runs `make_loops` leaves: every row core.reactions executes and
    every job of the schedule is a loop with its rule's file and key; the `after` row's records are its runs, newest
    first, done where it woke the Builder and skipped where the fact came before the row first ran; a job's last run is
    the queue's mark, a failed one with what it printed last, and its next run is its next due time."""
    led = SQLiteLedger(tmp_path / "loops.db")
    pol, end = make_loops(tmp_path, led, PINNED)
    snap = reads.read(led, led)
    d = loops_cli.data(pol, snap, tmp_path / ".mandately", end, conns={"board": {"kind": "multica", "writes": True}})
    jobs = core_schedule.load(tmp_path / ".mandately")
    assert [lp["rule"] for lp in d["loops"]] == [{"file": "lifecycle.yml", "key": r.key} for r in pol.reactions] + [
        {"file": "schedule.yml", "key": f"jobs.{j.name}"} for j in jobs]
    assert d["counts"] == {"all": len(pol.reactions) + len(jobs), "event": len(pol.reactions), "schedule": len(jobs),
                           "off": 0, "failed": 1}
    by = {lp["id"]: lp for lp in d["loops"]}
    after = by["event:reactions.after"]
    assert [(r["issue"], r["mark"]) for r in after["runs"]] == [("WX-32", "done"), ("WX-31", "done"), ("WX-21", "skipped")]
    assert after["writes"]["now"] == "write" and after["acts_as"]["name"] == "Mandately"
    assert by["event:reactions.plan"]["runs"] == [] and by["event:reactions.plan"]["does"] == {"assign": "planner"}
    # its words, each with its rule (STK-3867); its runs say what happened in words: no ISO time, no email
    assert after["words"] == {
        "title": {"text": "After lifted", "rule": {"file": "lifecycle.yml", "key": "reactions.after.title"}},
        "does": {"text": "Wakes whoever holds an item once every issue its after names has closed, or a step or an "
                         "ask its wait names.",
                 "rule": {"file": "lifecycle.yml", "key": "reactions.after.does"}}}
    assert [r["said"] for r in after["runs"]][-1] == ("WX-20 closed, so WX-21 waits on nothing. The last of them closed "
                                                      "before this rule first ran on this ledger: nobody was woken.")
    assert not [r["said"] for r in after["runs"] if re.search(r"@|\d{4}-\d\d-\d\dT", r["said"])]
    assert by["schedule:report"]["words"] == {
        "title": {"text": "Weekly report", "rule": {"file": "schedule.yml", "key": "jobs.report.title"}},
        "does": {"text": "Writes the week's report.", "rule": {"file": "schedule.yml", "key": "jobs.report.does"}}}
    worded = [lp for lp in d["loops"] if lp["rule"]["file"] != "lifecycle.yml" or lp["rule"]["key"].startswith(
        "reactions.")]                  # the pack's rows and jobs: a block's `changes` (`request.changes`) has no words
    assert all(lp["words"]["title"]["text"] != lp["name"] and lp["words"]["does"] for lp in worded)
    leaks, report = by["schedule:leaks"], by["schedule:report"]
    assert (leaks["failed"], leaks["last"]["state"], leaks["last"]["exit"], leaks["last"]["said"]) == (
        True, "failed", 1, LEAKS_SAID)
    assert (report["last"]["state"], report["last"]["seconds"], report["runs_on"]["kind"]) == ("done", 14, "queue")
    nxt = datetime.fromisoformat(report["next"])
    assert nxt > end and nxt.weekday() == 4 and nxt - end <= timedelta(days=7)          # the next Friday's 09:00
    assert by["schedule:watch"]["runs_on"]["kind"] == "stack" and by["schedule:dispatch"]["runs_on"]["kind"] == "watch"
    assert (by["schedule:digest"]["runs_on"]["kind"], by["schedule:digest"]["runs_on"]["job"]) == ("watch", "notices")
    assert "next" not in by["schedule:digest"]                  # sent by the notices pass at heals.yml digest_at (STK-5766)
    led.set_cursor("watch:board", end)                          # a pass that read nothing new moves no record
    assert loops_cli.data(pol, reads.read(led, led), tmp_path / ".mandately", end)["loops"][0]["runs"] == after["runs"]
    rules = loops_cli.data(pol, None, tmp_path / ".mandately", end)                     # mand admin on a laptop
    assert not rules["read"] and "runs" not in rules["loops"][0] and rules["counts"]["all"] == d["counts"]["all"]


def test_a_loop_the_teams_file_leaves_out_is_off_and_its_versions_say_what_changed_in_its_row(tmp_path):
    """A team's lifecycle.yml with its own `reactions` but no `plan` row turns the default pack's `plan` loop off, and
    a schedule of its own without `leaks` the job; each loop's versions are the commits that changed its own row, with
    what changed, read through cli/admin.py `versions` and `at` on the rules' repository."""
    import subprocess
    import yaml
    work = tmp_path / "rules"
    d = work / ".mandately"
    shutil.copytree(core_policy.DEFAULT_PACK, d)
    git = lambda *a: subprocess.run(["git", "-C", str(work), *a], check=True, capture_output=True)   # noqa: E731
    git("init", "-q")
    git("-c", "user.name=Ann", "-c", "user.email=ann@wexby.test", "add", ".")
    git("-c", "user.name=Ann", "-c", "user.email=ann@wexby.test", "commit", "-qm", "The rules from mand init")
    lc = yaml.safe_load((d / "lifecycle.yml").read_text())
    plain = lambda row: {k: v for k, v in row.items() if k not in ("title", "does")}     # noqa: E731 - an older file
    lc["reactions"] = {"after": {**plain(lc["reactions"]["after"]), "within_h": 72}, "adopt": lc["reactions"]["adopt"]}
    (d / "lifecycle.yml").write_text(yaml.safe_dump(lc, sort_keys=False))
    sch = yaml.safe_load((d / "schedule.yml").read_text())
    del sch["jobs"]["leaks"]
    sch["jobs"]["digest"] = plain(sch["jobs"]["digest"])
    (d / "schedule.yml").write_text(yaml.safe_dump(sch, sort_keys=False))
    git("-c", "user.name=Ann", "-c", "user.email=ann@wexby.test", "commit", "-qam", "After-items only within 3 days")
    pol = core_policy.load(d)
    out = loops_cli.data(pol, None, d, datetime.now(timezone.utc), versions=lambda f: admin.versions(work, f),
                         at=lambda sha, f: admin.at(work, sha, f))
    by = {lp["id"]: lp for lp in out["loops"]}
    assert by["event:reactions.plan"]["off"]["rule"] == {"file": "lifecycle.yml", "key": "reactions.plan"}
    assert by["schedule:leaks"]["off"]["rule"] == {"file": "schedule.yml", "key": "jobs.leaks"}
    rows = [r for r in core_policy.load(core_policy.DEFAULT_PACK).reactions if not r.limit    # a state's limit and
            and r.key.startswith("reactions.")]                                             # its `changes` stay
    left_out = len(rows) - 2 + 1                            # every row but after and adopt, and leaks
    assert out["counts"]["off"] == left_out and out["counts"]["all"] == len(out["loops"]) - left_out
    assert [(v["subject"], v["changed"]) for v in by["event:reactions.after"]["versions"]] == [
        ("After-items only within 3 days", ["does", "title", "within_h"]), ("The rules from mand init", ["added"])]
    # a row or a job with no `title` and no `does` (a file from before STK-3867) reads by its own name, from its key
    assert by["event:reactions.after"]["words"] == {
        "title": {"text": "after", "rule": {"file": "lifecycle.yml", "key": "reactions.after"}}, "does": None}
    assert by["schedule:digest"]["words"] == {
        "title": {"text": "digest", "rule": {"file": "schedule.yml", "key": "jobs.digest"}}, "does": None}
    assert by["event:reactions.adopt"]["words"]["title"]["text"] == "Adopt a plan"
    assert [v["subject"] for v in by["event:reactions.adopt"]["versions"]] == ["The rules from mand init"]
    assert [v["changed"] for v in by["schedule:report"]["versions"]] == [["added"]]


def test_a_loops_versions_past_the_window_compare_with_the_commit_before_it_and_skip_commits_before_the_row(tmp_path):
    """Versions over a file with more commits than the window (loops VERSIONS, STK-3726 review round 1): the oldest
    commit in the window is compared with the one before it, so a row unchanged across the window has no version and
    no `added`; a row added mid-window stops at its `added`, with no commit from before it; a row changed every other
    commit lists those, each naming the key that changed."""
    import subprocess
    import yaml
    work = tmp_path / "rules"
    d = work / ".mandately"
    shutil.copytree(core_policy.DEFAULT_PACK, d)
    git = lambda *a: subprocess.run(["git", "-C", str(work), "-c", "user.name=Ann", "-c",   # noqa: E731
                                     "user.email=ann@wexby.test", *a], check=True, capture_output=True)
    git("init", "-q")
    git("add", ".")
    git("commit", "-qm", "commit 0")
    n = loops_cli.VERSIONS + 2
    for i in range(1, n):
        sch = yaml.safe_load((d / "schedule.yml").read_text())
        sch["jobs"]["leaks"]["every"] = "2 hours" if i % 2 else "hour"
        if i == n - 3:
            sch["jobs"]["extra"] = {"every": "day", "at": "04:00", "run": "mand leaks"}
        (d / "schedule.yml").write_text(yaml.safe_dump(sch, sort_keys=False))
        git("commit", "-qam", f"commit {i}")
    pol = core_policy.load(d)
    out = loops_cli.data(pol, None, d, datetime.now(timezone.utc), versions=lambda f: admin.versions(work, f),
                         at=lambda sha, f: admin.at(work, sha, f))
    by = {lp["id"]: lp for lp in out["loops"]}
    assert by["schedule:report"]["versions"] == []                              # unchanged since commit 0
    assert [(v["subject"], v["changed"]) for v in by["schedule:extra"]["versions"]] == [(f"commit {n - 3}", ["added"])]
    assert [(v["subject"], v["changed"]) for v in by["schedule:leaks"]["versions"]] == [
        (f"commit {i}", ["every"]) for i in range(n - 1, n - 1 - loops_cli.VERSIONS, -1)]


def test_runner_reads_the_isolation_check_zones_jobs_seats_and_boxes_as_each_part_kept_them(tmp_path):
    """Agents > Runner (cli/runner_page.py) held to the ledger each part wrote (`make_runner`, "Findings"): the
    isolation check's mark as `mand runner check` keeps it, by count, each kind in each zone; each zone of zones.yml with
    the containers the check counted in it and its keys by name; the jobs the runner took, newest first, the board's own
    runs left out, the refusal with its why and zones.yml's key; the seats as core.seats holds them, the build seat at
    its limit with its stopped run waiting and the lend that names it; the test box with its hours of its cap and Ann's
    own box up until the day's stop; every row naming its rule and file; and the same through the read side."""
    from mandately.core import seats as core_seats
    path = tmp_path / "runner.db"
    led = SQLiteLedger(path)
    pol, now = make_runner(tmp_path, led, "Findings", PINNED)
    folder = tmp_path / ".mandately"
    out = runner_read(pol, reads.read(led), folder, {"cloud": {"kind": "hetzner", "max_hours": 3}}, now)
    iso = out["isolation"]
    assert (iso["state"], iso["findings"], iso["zones"], iso["containers"]) == ("found", 2, 3, 5)
    assert [(k["zone"], k["kind"], k["n"]) for k in iso["kinds"]] == [("builders", "docker-socket", 1),
                                                                      ("ops", "credentials-folder", 1)]
    assert (iso["job"]["name"], iso["job"]["every"], iso["job"]["rule"]) == \
        ("isolation", "10 minutes", {"file": "schedule.yml", "key": "jobs.isolation"})
    raw = led.marks("runner:isolation")["runner:isolation"]
    assert "builder-1" not in raw and "ANTHROPIC_API_KEY" not in raw and "made-up" not in raw   # counts, no names
    assert [(z["name"], z["match"], z["keys"], z["writes"], z["push"], z["containers"]) for z in out["zones"]] == [
        ("builders", {"label": "zone=builders"}, ["ANTHROPIC_API_KEY"], ["/work"], False, 3),
        ("reviewers", {"label": "zone=reviewers"}, ["ANTHROPIC_API_KEY"], [], False, 1),
        ("ops", {"name": "ops-*"}, ["HCLOUD_TOKEN"], ["/work"], False, 1)]
    assert [(j["job"], j["issue"], j["agent"], j["zone"], j["state"]) for j in out["jobs"]] == [
        ("j-build-56", "WX-56", "Builder", "builders", "running"), ("j-build-60", "WX-60", "Builder", "builders", "refused"),
        ("j-review-47", "WX-47", "Reviewer", "reviewers", "ok")]
    refused = out["jobs"][1]
    [t] = [t for t in led.transitions(refused["id"]) if t.verdict == "refuse"]
    assert (refused["why"], refused["rule"]) == (t.reason, {"file": "zones.yml", "key": "zones.builders.keys"})
    assert "PAYMENT_API_KEY" in refused["why"]
    assert all(r.data["runner"] == "multica" for r in led.rows(kind="run")
               if r.id not in {j["id"] for j in out["jobs"]})                # the board's own runs: no job of the runner's
    build, review = out["seats"]
    assert (build["name"], build["state"], build["waiting"]) == ("build", "limited", 1)
    assert "usage" not in build                                         # no seat usage meter: no source (STK-3728)
    assert build["resets"] == core_seats.limit_of("build", led, now).isoformat()
    assert (review["state"], review["price"]["billed"], [ln["rule"]["key"] for ln in review["lend"]]) == \
        ("free", 0.0, ["lend[0]"])
    [box] = out["boxes"]["test"]
    assert (box["name"], box["hours"], box["cap"], box["over"]) == ("wexby-api-61", 1.2, 3.0, False)
    [own] = out["boxes"]["own"]
    assert (own["person"], own["issue"], own["state"]) == ("ann@wexby.test", "WX-90", "up")
    assert own["until"] == led.get(own["id"]).data["hours"]["up_until"]
    rows = [iso["rule"], *(z["rule"] for z in out["zones"]), *(j["rule"] for j in out["jobs"]),
            *(s[k] for s in out["seats"] for k in ("rule", "state_rule", "price_rule")), box["rule"], own["rule"]]
    assert all(r and r["file"] and r["key"] for r in rows)
    assert {o["from"] for o in out["origins"].values()} == {"your rules"}
    assert same_numbers(pol, folder, path, now, ["ann@wexby.test"], []) == {}


@pytest.mark.parametrize("upto,state", [("Clean", "clean"), ("Never run", "never")])
def test_runner_says_a_clean_check_and_one_never_run_with_the_schedules_job(tmp_path, upto, state):
    """The canvas's other two AppRunner scenarios: a clean check six minutes ago, and none on the ledger yet; then a
    check older than core.health's ISOLATION_AFTER reads as late, as `mand health` reads it."""
    from mandately.core import health
    led = SQLiteLedger(tmp_path / "runner.db")
    pol, now = make_runner(tmp_path, led, upto, PINNED)
    iso = runner_cli.part("check", pol, reads.read(led), tmp_path / ".mandately", {}, now)["isolation"]
    assert (iso["state"], iso.get("findings", 0), iso["job"]["run"]) == (state, 0, "mand runner check")
    if upto == "Clean":
        later = now + health.ISOLATION_AFTER
        assert runner_cli.part("check", pol, reads.read(led), tmp_path / ".mandately", {}, later)["isolation"]["state"] == \
            "late"
        assert any(f.kind == "isolation" for f in health.check(pol, led, later, since=now - timedelta(days=1)))


# --- what the terminal reads, kept by the watch and the commands (STK-4492, UI17) ---------------------------------
# A screen reads `reads.readings`: the watch's pass record with the chain's check over what it recorded, the leak
# scan's findings, the dashboards' last write and the scheduler's beat, as they were kept. Nothing runs a command or
# checks the chain whole in a request.
SECRET = "ghp_" + "a1B2" * 9                        # a GitHub token's shape


def _after_the_week(made, tmp_path):
    """The made week on a copy, its board and git sources, and a pass's events an hour after the week: a request the
    owner files with a token in its comment, and a `release` on it from Cara, who may not release."""
    path, folder, end = made
    led, pol = copy(path, tmp_path / "l.db"), team_rules(folder)
    at = end + timedelta(minutes=10)
    events = [Event("board", "issue.created", at, "WX-900", OWNER, {"title": "Request WX-900", "status": "todo"},
                    id="late:1"),
              Event("board", "issue.comment", at + timedelta(minutes=1), "WX-900", OWNER,
                    {"text": f"the deploy key is {SECRET}"}, id="late:2"),
              Event("board", "issue.comment", at + timedelta(minutes=2), "WX-900", CARA, {"text": "release"},
                    id="late:3")]
    return led, pol, BoardSource("multica", events), GitSource("github", []), end + timedelta(hours=1)


def test_a_pass_keeps_what_it_recorded_and_mand_watch_says_the_same_numbers(made, tmp_path):
    from mandately.cli import watch_lines
    from mandately.core import passes
    led, pol, board, forge, now = _after_the_week(made, tmp_path)
    before = reads.last_seq(led)
    res = watch.run_once(pol, led, board, forge, now=now)
    kept = passes.last(led)
    mine = [t for seq, t in led.chain() if seq > before]
    assert (kept["read"], kept["recorded"]) == (res.read, res.recorded) == (3, 3)
    assert (kept["transitions"], kept["rows"]) == (len(mine), len({t.row_id for t in mine}))
    assert kept["refused"] == len({t.row_id for t in mine if t.verdict == "refuse"}) == 1
    assert (kept["redactions"], kept["redacted"]) == (1, [["github-token", "data.text", 1]])
    assert SECRET not in json.dumps(kept)
    line = watch_lines.said(res)
    assert line.startswith(f"read {kept['read']} events, recorded {kept['recorded']} new: ")
    assert " The rules refused 1 unit of work." in line
    assert " Removed 1 credential before recording it: github-token in data.text. Rotate it." in line
    assert SECRET not in line and "chain" not in line
    assert reads.readings(reads.read(led))["pass"] == kept == res.steps     # a screen reads the record as kept


def test_each_pass_checks_the_chain_from_the_last_link_it_held_and_names_the_first_break(made, tmp_path):
    from mandately.cli import watch_lines
    from mandately.core import passes
    led, pol, board, forge, now = _after_the_week(made, tmp_path)
    first, week = reads.last_seq(led), passes.last(led)["chain"]
    assert week["holds"] and (week["since"], week["upto"]) == (0, first)    # the week's passes, from the first
    watch.run_once(pol, led, board, forge, now=now)
    check = passes.last(led)["chain"]
    last = reads.last_seq(led)
    assert check["holds"] and (check["since"], check["upto"], check["erased"]) == (0, last, 0)
    assert check["checked"] == last - first + 1                     # the last link held, then what it recorded
    assert check["link"] == dict(led.chain())[last].hash
    more = Event("board", "issue.comment", now + timedelta(minutes=5), "WX-900", OWNER, {"text": "noted"}, id="late:4")
    board._events.append(more)
    watch.run_once(pol, led, board, forge, now=now + timedelta(hours=1))
    again = passes.last(led)["chain"]
    assert again["holds"] and again["since"] == 0 and again["upto"] == reads.last_seq(led) > last
    assert again["checked"] == reads.last_seq(led) - last + 1       # from the last link the pass before held
    led.db.execute("UPDATE transitions SET reason = 'changed' WHERE seq = ?", (again["upto"],))
    led.db.commit()                                                 # the last link held, changed since
    res = watch.run_once(pol, led, board, forge, now=now + timedelta(hours=2))
    broke = passes.last(led)["chain"]
    assert not broke["holds"] and broke["broke"] == broke["upto"] == again["upto"]    # checked from there again
    assert broke["why"] == f"the chain breaks at seq {again['upto']}: the entry, or the one before it, changed " \
                           "after it was recorded"
    assert broke["why"] == chain_problem(led)                       # what `mand verify`'s whole check finds
    assert f" The ledger's chain does not hold ({broke['why']})." in watch_lines.said(res)
    watch.run_once(pol, led, board, forge, now=now + timedelta(hours=3))
    assert passes.last(led)["chain"]["broke"] == again["upto"]      # it stands until it is explained


def chain_problem(led) -> str:
    from mandately.core import migrations
    [problem] = core_chain.verify(led.chain(), refill=migrations.fill)
    return problem


def test_a_pass_never_reads_the_chain_whole_and_a_screen_reads_the_readings_with_no_table_whole(made, tmp_path,
                                                                                               monkeypatch):
    monkeypatch.delenv("MANDATELY_CHECK_SHARED")    # the tests' own check reads the store whole after each pass
    led, pol, board, forge, now = _after_the_week(made, tmp_path)
    shared = reads.Shared(led)
    watch.run_once(pol, shared, board, forge, now=now)              # the first pass reads the ledger, once
    led.full_reads.clear()
    watch.run_once(pol, shared, board, forge, now=now + timedelta(hours=1))
    assert led.full_reads == {"meta": 1}                            # the chain read by seq, from its last link
    snap = reads.read(led)
    led.full_reads.clear()
    got = reads.readings(snap)
    assert led.full_reads == {} and got["pass"]["chain"]["holds"] and got["ledger"] == "sqlite"
    assert (got["leaks"], got["dashboards"]) == (None, None)        # neither command has run on this ledger


def test_a_retention_pass_counts_the_erased_entries_and_the_check_holds_over_them(made, tmp_path):
    from mandately.core import passes
    led, pol, board, forge, now = _after_the_week(made, tmp_path)
    watch.run_once(pol, led, board, forge, now=now)
    row = next(r for r in led.rows(kind="request") if r.closed is not None)
    seqs = led.erase(row.id, Transition(row.id, now, "erased", "mandately", "bot", rule="retention.erased"))
    watch.run_once(pol, led, board, forge, now=now + timedelta(hours=1))
    check = passes.last(led)["chain"]
    assert check["holds"] and check["erased"] == len(seqs) > 0


def test_mand_leaks_and_mand_dashboards_keep_what_a_screen_reads(made, tmp_path, monkeypatch, capsys):
    """`mand leaks` keeps each scan's findings by kind and place, never a value; `mand dashboards` its last write."""
    from mandately import cli
    from mandately.cli import dashboards
    from mandately.evidence import leaks
    repo, state = tmp_path / "repo", tmp_path / "state"
    team_rules(repo)
    state.mkdir()
    shutil.copy(made[0], state / "ledger.db")
    logs = tmp_path / "logs"
    logs.mkdir()
    (logs / "run.log").write_text(f"ok\ntoken {SECRET}\n")
    args = ["-C", str(repo)]
    assert cli.main([*args, "leaks", "--unmerged", "--state", str(state), str(logs)]) == 1
    capsys.readouterr()
    got = reads.readings(SQLiteLedger(state / "ledger.db"))["leaks"]
    assert (got["files"], got["count"], got["again"]) == (1, 1, False)
    assert got["found"] == [["github-token", str((logs / "run.log").resolve()), 2, ""]]
    assert SECRET not in json.dumps(got)
    assert cli.main([*args, "leaks", "--unmerged", "--state", str(state), str(logs)]) == 0
    assert reads.readings(SQLiteLedger(state / "ledger.db"))["leaks"]["count"] == 0     # the last scan, as it said

    class Store:                                    # the dashboards' database: takes the write, keeps nothing
        def close(self):
            pass
    monkeypatch.setenv("MANDATELY_DATABASE_URL", "postgresql://dashboards.test/mandately")
    monkeypatch.setattr(dashboards, "_connect", Store)
    monkeypatch.setattr(dashboards, "write_store", lambda db, measures, health, now, version: None)
    assert cli.main([*args, "dashboards", "--once", "--unmerged", "--state", str(state)]) == 0
    out = capsys.readouterr().out
    wrote = reads.readings(SQLiteLedger(state / "ledger.db"))["dashboards"]
    assert f"wrote {wrote['numbers']} numbers" in out and f"{wrote['health']} health line" in out
    assert datetime.fromisoformat(wrote["at"]) > datetime.now(timezone.utc) - timedelta(minutes=5)


def test_the_sweep_after_a_pass_sets_the_kept_read_aside_and_frees_what_the_last_one_kept():
    class Node:
        pass
    kept = Node()
    kept.me = kept                                      # a cycle: a collection frees it, never its count alone
    gone = weakref.ref(kept)
    reads.settle()
    assert gc.get_freeze_count() > 0 and gone() is kept
    del kept
    gc.collect()                                        # a collection in the pass walks nothing the sweep set aside
    assert gone() is not None
    reads.settle()                                      # the next sweep frees it: a freeze alone would keep it for good
    assert gone() is None                               # conftest's `collector_thawed` unfreezes after the test
