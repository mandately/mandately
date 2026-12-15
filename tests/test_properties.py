"""The core's three standing promises, each as a test (STK-2615 "Done when"):

1. The policy is data: the engine and the metrics name no state and no class. Renaming every state and class in the
   files changes the names in the record and nothing else.
2. The record does not depend on its scheduler: one pass, or several with a gap, a repeat and a new process on the
   same file, leave the same ledger, the same numbers and the same hash chain.
3. The record's shape is fixed: a team adds states, owners and timeouts in its files, never a field to a row.
"""
from __future__ import annotations

import dataclasses
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
import yaml

from conftest import FakeBoard, FakeForge, private_pack
from mandately.core import engine, metrics, policy, watch
from mandately.core.events import Actor, Event
from mandately.core.ledger import Row, SQLiteLedger, Transition
from mandately.evidence import chain

PACK = Path(__file__).resolve().parents[1] / "src" / "mandately" / "packs" / "default"
T0 = datetime(2026, 11, 16, 9, 0, tzinfo=timezone.utc)
ANN, DEV, BOT = Actor("ann", "Ann"), Actor("dev", "Dev"), Actor("claude", "Claude", "agent")
INTAKE_RULES = ("intake.", "inbox.", "zoom.")   # core.intake's own records and core.zoom's reads: no event carries them
PEOPLE = "owner: [ann]\nroles:\n  release: [ann]\n  go: [ann]\n  ship: [ann]\nagents: [claude]\n"
# An agent run's states, for a pack that has no `run:` block yet (the default pack's comes with STK-2619).
RUN_BLOCK = {"states": {"started": {}, "done": {"terminal": True}, "failed": {"terminal": True},
                        "cancelled": {"terminal": True}},
             "events": {"run.started": "started",
                        "run.finished": {"ok": "done", "failed": "failed", "cancelled": "cancelled"}}}


def pack(tmp: Path, edit=None) -> Path:
    d = tmp / ".mandately"
    shutil.copytree(PACK, d)
    (d / "people.yml").write_text(PEOPLE)
    docs = {n: yaml.safe_load((d / n).read_text()) for n in (*policy.FILES, "playbooks.yml")}
    docs["lifecycle.yml"].setdefault("run", RUN_BLOCK)
    if edit:
        edit(docs)
    for n, doc in docs.items():
        (d / n).write_text(yaml.safe_dump(doc, sort_keys=False))
    return d


def ev(kind: str, ref: str, actor: Actor, minutes: int, **data) -> Event:
    src = "board" if kind.startswith(("issue", "run.")) else "git"
    return Event(src, kind, T0 + timedelta(minutes=minutes), ref, actor, data)


def history() -> list[Event]:
    """A morning of work: class C and D issues, a release, reviews, merges, a sensitive path, a push, a revert,
    deploys, and comments that move nothing."""
    deploy = dict(repo="o/api", environment="production", via="deployment")
    return [
        ev("issue.created", "WX-1", ANN, 0, status="todo", labels=["impact-c"]),
        ev("issue.created", "WX-2", ANN, 0, status="todo", labels=["impact-d"]),
        ev("issue.created", "WX-3", ANN, 5, status="backlog", labels=["impact-c"]),
        ev("issue.comment", "WX-1", ANN, 10, text="release"),
        ev("issue.status", "WX-1", BOT, 20, to="in_progress"),
        ev("run.started", "WX-1/runs/t1", BOT, 21, job_id="t1", request="WX-1", agent="claude", runner="multica"),
        ev("issue.status", "WX-2", BOT, 25, to="in_progress"),
        ev("issue.status", "WX-3", BOT, 30, to="in_progress"),           # class C without a release: an ask
        ev("pr.opened", "o/api#1", BOT, 40, paths=["app/login.tsx"], issue="WX-1"),
        ev("pr.opened", "o/api#2", BOT, 45, paths=["tests/fixtures.py"], issue="WX-2"),
        Event("board", "run.finished", T0 + timedelta(minutes=46), "WX-1/runs/t1", BOT,
              {"job_id": "t1", "request": "WX-1", "agent": "claude", "outcome": "ok", "minutes": 25,
               "usage": [{"model": "claude-test", "input_tokens": 10, "output_tokens": 2000}]}),
        ev("issue.comment", "WX-1", BOT, 50, text="halfway there"),
        ev("pr.review", "o/api#1", ANN, 70, state="approved"),
        ev("pr.merged", "o/api#1", BOT, 80, paths=["app/login.tsx"], sha="m1", issue="WX-1"),
        ev("pr.merged", "o/api#2", BOT, 85, paths=["tests/fixtures.py"], sha="m2", issue="WX-2"),
        ev("issue.status", "WX-1", BOT, 90, to="in_review"),
        ev("issue.status", "WX-2", BOT, 95, to="done"),
        ev("deploy.finished", "o/api/deployments/1", BOT, 120, sha="m2", state="success",
           commits=[{"sha": "m1"}, {"sha": "m2"}], **deploy),
        ev("pr.opened", "o/api#3", BOT, 130, paths=[".github/workflows/ci.yml"], issue="WX-2"),
        ev("pr.merged", "o/api#3", BOT, 150, paths=[".github/workflows/ci.yml"], sha="m3", issue="WX-2"),
        ev("push.main", "o/api@m4", DEV, 160, paths=["README.md"], sha="m4"),
        ev("change.reverted", "o/api#1", DEV, 170, by="o/api#4", by_sha="r1"),
        ev("pr.opened", "o/api#4", DEV, 165, paths=["app/login.tsx"], issue="WX-1"),
        ev("pr.merged", "o/api#4", DEV, 170, paths=["app/login.tsx"], sha="r1", issue="WX-1"),
        ev("deploy.finished", "o/api/deployments/2", BOT, 200, sha="r1", state="success", direction="ahead",
           previous_sha="m2", commits=[{"sha": "m3"}, {"sha": "m4"}, {"sha": "r1"}], **deploy),
        ev("issue.status", "WX-1", ANN, 210, to="done"),
        ev("issue.status", "WX-3", BOT, 230, to="in_review"),
    ]


def replay(pol: policy.PolicySet, events: list[Event]) -> SQLiteLedger:
    led = SQLiteLedger()
    for e in sorted(events, key=lambda e: (e.at, 0 if e.source == "board" else 1)):
        engine.apply(e, pol, led)
    return led


def numbers(pol, led):
    until = T0 + timedelta(days=1)
    v = metrics.verdicts(pol, led, T0, until)
    return {"measure": metrics.measure(pol, led, T0, until), "flow": metrics.flow(pol, led, T0, until),
            "dora": metrics.dora(pol, led, T0, until),
            "verdicts": (v["counts"], v["asks_agreed"], v["disagreed"],
                         sorted((e["disagreed"], e["units"]) for e in v["by_rule"].values()))}


# --- 1. the policy is data ------------------------------------------------------------------------------------------

def test_a_team_with_its_own_states_and_no_reactions_block_reads_the_default_rows(tmp_path):
    """A team's lifecycle.yml without `reactions:` takes the default pack's rows, read with the team's own states: a
    default row that named a state of the default pack's would refuse to load such a team's rules (mandately#299's
    `plan` row did, `backlog` and `todo`, until this test)."""
    def rename(docs):
        life = docs["lifecycle.yml"]
        req = life["request"]
        req["states"] = {f"q_{k}": v for k, v in req["states"].items()}
        req["board_status"] = {k: f"q_{v}" for k, v in req["board_status"].items()}
        req["start"], req["done"] = f"q_{req['start']}", f"q_{req['done']}"
        req["changes"] = f"q_{req['changes']}"                     # where a `changes` review sends the work back
        life.pop("reactions", None)
    keys = {r.key for r in policy.load(pack(tmp_path / "b", rename)).reactions}
    assert {"reactions.after", "reactions.plan"} <= keys


def test_renaming_every_state_and_class_renames_the_record_and_changes_nothing_else(tmp_path):
    def rename(docs):
        life = docs["lifecycle.yml"]
        req, ch = life["request"], life["change"]
        req["states"] = {f"q_{k}": v for k, v in req["states"].items()}
        req["board_status"] = {k: f"q_{v}" for k, v in req["board_status"].items()}
        req["start"], req["done"] = f"q_{req['start']}", f"q_{req['done']}"
        req["changes"] = f"q_{req['changes']}"                     # where a `changes` review sends the work back
        for row in (life.get("reactions") or {}).values():     # its request states (YAML reads a bare `on` as True)
            if row.get("states") and row.get("on", row.get(True)) in ("request.unplanned", "state.entered") and \
                    "request" in (row.get("kinds") or ["request"]):
                row["states"] = [f"q_{s}" for s in row["states"]]
        ch["states"] = {f"c_{k}": v for k, v in ch["states"].items()}
        ch["events"] = {k: f"c_{v}" for k, v in ch["events"].items()}
        run = life["run"]
        run["states"] = {f"r_{k}": v for k, v in run["states"].items()}
        run["events"] = {k: ({o: f"r_{x}" for o, x in v.items()} if isinstance(v, dict) else f"r_{v}")
                         for k, v in run["events"].items()}
        cl = docs["classes.yml"]
        cl["classes"] = {f"k_{k}": v for k, v in cl["classes"].items()}
        cl["default"] = f"k_{cl['default']}"
        cl["labels"] = {k: f"k_{v}" for k, v in cl["labels"].items()}
        for v in cl["classes"].values():                            # the class attributes that name a class (STK-3333)
            if v.get("sensitive_reads_as"):
                v["sensitive_reads_as"] = f"k_{v['sensitive_reads_as']}"
        cl["levels"] = {w: [f"k_{k}" for k in ks] for w, ks in cl["levels"].items()}
        for book in docs["playbooks.yml"]["playbooks"].values():     # who says an exit, by class (STK-2760)
            for phase in book["phases"]:
                if isinstance(phase.get("who"), dict):
                    phase["who"] = {(k if k == "*" else f"k_{k}"): v for k, v in phase["who"].items()}

    plain = policy.load(pack(tmp_path / "a"))
    other = policy.load(pack(tmp_path / "b", rename))
    assert set(other.states) == {f"q_{s}" for s in plain.states} and set(other.classes) == {f"k_{k}" for k in plain.classes}
    assert set(other.run_states) == {f"r_{s}" for s in plain.run_states} and plain.run_states

    a, b = replay(plain, history()), replay(other, history())
    back = lambda s: s[2:] if s and s[:2] in ("q_", "c_", "r_") else s
    rows = lambda led: sorted((t.row_id, t.event, back(t.to_state), t.verdict, t.agrees) for t in led.transitions())
    assert rows(a) == rows(b)
    assert len(rows(a)) == len(history())               # every event recorded once, nothing dropped

    na, nb = numbers(plain, a), numbers(other, b)
    for part in ("measure", "dora", "verdicts"):
        assert na[part] == nb[part], part
    fb = nb["flow"]
    assert na["flow"]["wip_at_end"] == fb["wip_at_end"]
    assert na["flow"]["time_in_state_median_h"] == {back(k): v for k, v in fb["time_in_state_median_h"].items()}
    # the history exercises what it should: asks, a disagreement, a review, a revert and a failed deploy
    assert na["verdicts"][0]["ask"] >= 3 and na["verdicts"][2] >= 1
    assert na["measure"]["review_wait_median_h"] is not None and na["dora"]["failed_deploys"] == 1


# --- 2. the record does not depend on its scheduler -----------------------------------------------------------------

class Source:
    def __init__(self, events: list[Event]):
        self._events = events

    def events(self, since, until=None):
        return [e for e in self._events if since <= e.at and (until is None or e.at < until)]


class GitSource(Source, FakeForge):
    """`Source` as a git connection that offers no capability: the forge contract's other members are the shared
    fake's."""
    capabilities = frozenset()


class BoardSource(Source, FakeBoard):
    """`Source` as a board that writes nothing: the board contract's other members are the shared fake's."""
    writes = False


def test_one_pass_or_many_with_a_gap_a_repeat_and_a_new_process_leave_the_same_ledger(tmp_path):
    pol = policy.load(pack(tmp_path))
    evs = history()
    board = BoardSource([e for e in evs if e.source == "board"])
    forge = GitSource([e for e in evs if e.source == "git"])
    at = lambda h: T0 + timedelta(hours=h)

    once = SQLiteLedger(tmp_path / "once.db")
    watch.run_once(pol, once, board, forge, start=T0, now=at(6))

    path = tmp_path / "many.db"
    first = SQLiteLedger(path)
    watch.run_once(pol, first, board, forge, start=T0, now=at(1))
    watch.run_once(pol, first, board, forge, now=at(1.5))
    # the scheduler is down from 1.5 h to 3.5 h; another one takes over, in a new process on the same file
    other = SQLiteLedger(path)
    watch.run_once(pol, other, board, forge, now=at(3.5))
    watch.run_once(pol, other, board, forge, now=at(3.5))            # a repeated pass records nothing
    watch.run_once(pol, other, board, forge, now=at(6))

    def entries(led):
        return [(t.row_id, t.event, t.to_state, t.verdict, t.agrees, t.hash) for _, t in led.chain()]

    own = [t for _, t in once.chain() if not t.rule.startswith(INTAKE_RULES)]     # intake's and zoom's records aside
    assert entries(once) == entries(other) and len(own) == len(evs)
    assert chain.verify(once.chain()) == [] and chain.verify(other.chain()) == []
    assert numbers(pol, once) == numbers(pol, other)


# --- 3. the record's shape is fixed ---------------------------------------------------------------------------------

def test_the_row_and_transition_shapes_are_fixed():
    # Adding a field here is a schema change: it needs SCHEMA_VERSION, a migration and the chain's canonical form
    # (`data`: schema 4, STK-3335).
    assert [f.name for f in dataclasses.fields(Row)] == [
        "id", "kind", "state", "opened", "updated", "owner", "closed", "impact", "consent", "cost", "outcome", "refs",
        "data"]
    assert [f.name for f in dataclasses.fields(Transition)] == [
        "row_id", "at", "to_state", "actor", "actor_type", "from_state", "event", "verdict", "rule", "reason", "agrees",
        "hash", "data"]


def test_a_team_adds_a_state_with_an_owner_and_a_timeout_in_its_files(tmp_path):
    def add(docs):
        req = docs["lifecycle.yml"]["request"]
        req["states"]["waiting"] = {"owner": "owner", "timeout_h": 24}
        req["board_status"]["waiting_on_customer"] = "waiting"
    pol = policy.load(pack(tmp_path, add))
    assert pol.states["waiting"] == {"owner": "owner", "timeout_h": 24, "category": "started"}
    led = replay(pol, [
        ev("issue.created", "WX-9", ANN, 0, status="todo", labels=["impact-d"]),
        ev("issue.status", "WX-9", BOT, 60, to="in_progress"),
        ev("issue.status", "WX-9", BOT, 120, to="waiting_on_customer"),
        ev("issue.status", "WX-9", ANN, 300, to="in_progress"),
        ev("issue.status", "WX-9", BOT, 360, to="done"),
    ])
    assert [t.to_state for t in led.transitions("board:WX-9")] == ["todo", "in_progress", "waiting", "in_progress",
                                                                  "done"]
    assert metrics.flow(pol, led, T0, T0 + timedelta(days=1))["time_in_state_median_h"]["waiting"] == 3.0


@pytest.mark.parametrize("bad", [0, -2, "a day", True])
def test_a_timeout_is_hours_above_zero(tmp_path, bad):
    def add(docs):
        docs["lifecycle.yml"]["request"]["states"]["todo"] = {"owner": "team", "timeout_h": bad}
    with pytest.raises(policy.PolicyError, match="timeout_h"):
        policy.load(pack(tmp_path, add))


def test_the_private_pack_loads_and_records_a_morning_in_its_own_words(tmp_path):
    d = tmp_path / ".mandately"
    shutil.copytree(private_pack(), d)
    (d / "people.yml").write_text(PEOPLE)
    pol = policy.load(d)
    assert (pol.start_state, pol.done_state, pol.change_state("pr.approved")) == ("building", "closed", "ready")
    assert pol.fixes["projects"] == []                 # Operations holds more than incidents (lane B, 2026-11-03)
    led = replay(pol, history())
    assert {t.to_state for t in led.transitions("board:WX-1")} == {"admitted", "building", "built", "closed"}
    n = numbers(pol, led)
    assert n["measure"]["issues_done"] == 2 and n["dora"]["failed_deploys"] == 1
