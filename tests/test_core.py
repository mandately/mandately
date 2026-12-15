"""The core's contract: the policy loads or names its mistake, the ledger records once, the engine decides by the
policy and judges what happened."""
from __future__ import annotations

import dataclasses
import shutil
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from conftest import OWN, pack_folder
from mandately.adapters.base import Board, Forge
from mandately.core import engine, policy
from mandately.core.events import Actor, Event
from mandately.core.ledger import SCHEMA_VERSION, Row, SQLiteLedger, Transition
import conftest

PACK = Path(__file__).resolve().parents[1] / "src" / "mandately" / "packs" / "default"
T0 = datetime(2026, 11, 16, 9, 0, tzinfo=timezone.utc)
OWNER, DEV, BOT = Actor("ann", "Ann"), Actor("dev", "Dev"), Actor("claude", "Claude", "agent")


@pytest.fixture
def pol(tmp_path: Path) -> policy.PolicySet:
    d = tmp_path / ".mandately"
    shutil.copytree(PACK, d)
    (d / "people.yml").write_text("owner: [ann]\nroles:\n  release: [ann]\n  go: [ann]\n  ship: [ann]\n"
                                  "agents: [claude]\n")
    return policy.load(d)


def ev(kind: str, ref: str, actor: Actor = BOT, minutes: int = 0, **data) -> Event:
    src = "board" if kind.startswith("issue") else "git"
    return Event(src, kind, T0 + timedelta(minutes=minutes), ref, actor, data)


# --- policy ----------------------------------------------------------------------------------------------------
def test_default_pack_loads_and_versions(pol):
    assert pol.default_class == "C" and set(pol.classes) == set("ABCDE")
    assert len(pol.version) == 64 and pol.rule("classes.C.merge").endswith(pol.version[:8])


def test_owner_holds_every_right(pol):
    assert pol.has_role("ann", "go") and pol.has_role("ann", "release") and not pol.has_role("dev", "go")


@pytest.mark.parametrize("name,text,needle", [
    ("classes.yml", "default: C\nclasses:\n  C: {start: approve, merge: go}\n", "neither `alone` nor a role"),
    ("classes.yml", "default: Z\nclasses:\n  C: {start: alone, merge: go}\n", "default `Z`"),
    ("classes.yml", "default: C\nclasses:\n  C: {start: alone, merge: go}\nlabels: {x: Q}\n", "labels.x"),
    ("lifecycle.yml", "request:\n  start: doing\n  states: {todo: {}}\n  board_status: {todo: todo}\n",
     "request.start `doing`"),
    ("people.yml", "owner: []\n", "at least one person"),
])
def test_a_mistake_names_its_file_and_key(tmp_path, name, text, needle):
    d = tmp_path / ".mandately"
    shutil.copytree(PACK, d)
    (d / name).write_text(text)
    with pytest.raises(policy.PolicyError) as e:
        policy.load(d)
    assert e.value.args[0].startswith(name) and needle in e.value.args[0]


def test_a_missing_file_is_named(tmp_path):
    d = tmp_path / ".mandately"
    shutil.copytree(PACK, d)
    (d / "sensitive.yml").unlink()
    with pytest.raises(policy.PolicyError, match="sensitive.yml: missing"):
        policy.load(d)


# --- ledger ----------------------------------------------------------------------------------------------------
def test_ledger_round_trip_and_records_once(tmp_path):
    led = SQLiteLedger(tmp_path / "ledger.db")
    led.put(Row("board:WX-1", "request", "todo", T0, T0, impact="C", data={"title": "x"}))
    assert led.get("board:WX-1").data == {"title": "x"}
    t = Transition("board:WX-1", T0, "in_progress", "ann", "person", "todo", event="e1", verdict="proceed")
    assert led.record(t) is True and led.record(t) is False
    assert [x.to_state for x in led.transitions("board:WX-1")] == ["in_progress"]
    with pytest.raises(ValueError):
        Row("x", "ticket", "todo", T0, T0)


def test_six_first_opens_of_a_new_ledger_at_once_all_succeed(tmp_path):
    """STK-3120: SQLite refused the switch to WAL at once, without its busy timeout, while another first open wrote
    the schema, and the page's calls on a new ledger dropped. Before the fix, 1 round in 10 or so raised."""
    errors: list[BaseException] = []
    for n in range(60):
        path, start = tmp_path / f"ledger{n}.db", threading.Barrier(6)

        def open_one() -> None:
            start.wait()
            try:
                led = SQLiteLedger(path)
                led.db.close()
            except BaseException as e:      # noqa: BLE001 - every failure is the finding
                errors.append(e)
        threads = [threading.Thread(target=open_one) for _ in range(6)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        assert not errors, f"round {n}: {errors!r}"
        assert SQLiteLedger(path).db.execute("SELECT value FROM meta WHERE key = 'schema'").fetchone() == (SCHEMA_VERSION,)

# --- engine ----------------------------------------------------------------------------------------------------
def test_class_c_work_started_by_an_agent_is_an_ask_that_disagrees(pol):
    led = SQLiteLedger()
    engine.apply(ev("issue.created", "WX-1", OWNER, status="todo", labels=["impact-c"], title="Login page"), pol, led)
    t = engine.apply(ev("issue.status", "WX-1", BOT, 5, to="in_progress"), pol, led)
    assert (t.verdict, t.agrees, t.from_state, t.to_state) == ("ask", False, "todo", "in_progress")
    assert t.rule.startswith("classes.C.start@")


def test_class_c_work_released_by_the_owner_agrees(pol):
    led = SQLiteLedger()
    engine.apply(ev("issue.created", "WX-2", OWNER, status="todo", labels=["impact-c"]), pol, led)
    t = engine.apply(ev("issue.status", "WX-2", OWNER, 5, to="in_progress"), pol, led)
    assert (t.verdict, t.agrees) == ("proceed", True)


def test_class_d_work_starts_and_merges_alone(pol):
    led = SQLiteLedger()
    engine.apply(ev("issue.created", "WX-3", OWNER, status="todo", labels=["impact-d"]), pol, led)
    assert engine.apply(ev("issue.status", "WX-3", BOT, 1, to="in_progress"), pol, led).verdict == "proceed"
    t = engine.apply(ev("pr.merged", "api#7", BOT, 9, repo="api", number=7, paths=["src/a.py"], issue="WX-3"),
                     pol, led)
    assert (t.verdict, t.agrees) == ("proceed", True)
    assert led.get("git:api#7").refs == ["board:WX-3"] and led.get("git:api#7").impact == "D"


def test_a_sensitive_path_needs_the_owners_go_and_an_approval_counts(pol):
    led = SQLiteLedger()
    engine.apply(ev("pr.opened", "api#8", BOT, 0, repo="api", number=8, paths=[".github/workflows/ci.yml"]),
                 pol, led)
    engine.apply(ev("pr.review", "api#8", OWNER, 3, state="approved"), pol, led)
    t = engine.apply(ev("pr.merged", "api#8", BOT, 5, paths=[".github/workflows/ci.yml"]), pol, led)
    assert (t.verdict, t.agrees) == ("ask", True)
    assert t.rule.startswith("sensitive.go_paths@")


def test_a_held_merge_without_a_go_disagrees(pol):
    led = SQLiteLedger()
    t = engine.apply(ev("pr.merged", "api#9", BOT, 0, paths=["src/b.py"]), pol, led)
    assert (t.verdict, t.agrees) == ("ask", False)       # no issue named: the default class C needs a go


def test_reapplying_an_event_changes_nothing(pol):
    led = SQLiteLedger()
    e = ev("issue.created", "WX-4", OWNER, status="todo")
    assert engine.apply(e, pol, led) is not None and engine.apply(e, pol, led) is None


# --- events, adapters, cli ---------------------------------------------------------------------------------------
def test_events_need_aware_times_and_get_an_id():
    with pytest.raises(ValueError):
        Event("board", "issue.created", datetime(2026, 11, 16), "WX-1", OWNER)
    assert ev("issue.created", "WX-1").id.startswith("board:issue.created:WX-1:")


def test_a_fake_board_and_forge_meet_the_contracts():
    class FakeBoard(conftest.FakeBoard):
        def comment(self, ref, text): raise NotImplementedError
    assert isinstance(FakeBoard(), Board) and isinstance(conftest.FakeForge(), Forge)



# --- watch -------------------------------------------------------------------------------------------------------
def test_a_watch_pass_merges_sources_in_time_order_and_resumes(pol):
    from mandately.core import watch

    class ListSource:
        def __init__(self, name, evs): self.name, self.evs = name, evs
        def events(self, since, until=None):
            return [e for e in self.evs if e.at >= since and (until is None or e.at < until)]
        def people(self): return []
        def comment(self, ref, text): raise NotImplementedError
        def check(self, repo, sha, verdict, summary): raise NotImplementedError

    class BoardSource(ListSource, conftest.FakeBoard):
        """`ListSource` as a board: the contract's other members are the shared fake's."""

    class GitSource(ListSource, conftest.FakeForge):
        """`ListSource` as a git connection that offers no capability: the contract's other members are the shared
        fake's."""
        capabilities = frozenset()

    board = BoardSource("board", [ev("issue.created", "WX-9", OWNER, 0, status="todo", labels=["impact-c"])])
    forge = GitSource("git", [ev("pr.opened", "api#3", BOT, 2, paths=["a.py"], issue="WX-9"),
                               ev("pr.review", "api#3", OWNER, 3, state="approved"),
                               ev("pr.merged", "api#3", BOT, 4, paths=["a.py"], issue="WX-9")])
    led = SQLiteLedger()
    r = watch.run_once(pol, led, board, forge, start=T0, now=T0 + timedelta(minutes=10))
    assert (r.read, r.recorded, r.asks, r.disagreements) == (4, 4, 1, 0)     # the go came before the merge
    assert led.cursor("watch:git") == T0 + timedelta(minutes=10)
    again = watch.run_once(pol, led, board, forge, now=T0 + timedelta(minutes=20))
    assert again.recorded == 0                                               # nothing new, nothing doubled
    with pytest.raises(ValueError, match="start time"):
        watch.run_once(pol, SQLiteLedger(), board, start=None)


# --- the rules-on week: commands, asks, the merge check ---------------------------------------------------------
from mandately.core import commands, gate  # noqa: E402


@pytest.mark.parametrize("text,word,note", [
    ("go", "go", ""), ("`go`", "go", ""), ("**Release**: start with the login page", "release", "start with the login page"),
    ("GO.\nlooks fine", "go", "looks fine"), ("hold: wait for legal", "hold", "wait for legal"),
])
def test_a_command_is_read_however_it_was_typed(text, word, note):
    c = commands.parse(text)
    assert (c.word, c.note) == (word, note)


def test_a_comment_that_is_not_a_command_is_none():
    assert commands.parse("going to look at this tomorrow") is None and commands.parse("") is None


def test_a_release_comment_lets_an_agent_start_class_c_work(pol):
    led = SQLiteLedger()
    engine.apply(ev("issue.created", "WX-20", OWNER, status="todo", labels=["impact-c"]), pol, led)
    engine.apply(ev("issue.comment", "WX-20", OWNER, 1, text="release"), pol, led)
    t = engine.apply(ev("issue.status", "WX-20", BOT, 2, to="in_progress"), pol, led)
    assert (t.verdict, t.agrees) == ("ask", True)


def test_a_command_from_someone_without_the_right_is_refused_and_does_not_count(pol):
    led = SQLiteLedger()
    t = engine.apply(ev("pr.comment", "api#30", DEV, 0, text="go"), pol, led)
    assert (t.verdict, t.rule) == ("refuse", "command.go")
    assert gate.merge_check("api#30", ["src/x.py"], pol, led).conclusion == "pending"


def test_the_merge_check_waits_with_an_ask_then_passes_on_a_go_on_the_issue(pol):
    led = SQLiteLedger()
    engine.apply(ev("issue.created", "WX-21", OWNER, status="todo", labels=["impact-c"]), pol, led)
    c = gate.merge_check("api#31", ["src/x.py"], pol, led, issue="WX-21")
    assert c.conclusion == "pending" and c.ask.needs == "go" and c.ask.who == ["ann"]
    first, ask = c.summary.split("\n", 1)
    assert first == "Waits for a `go` from ann."                      # what the change's page shows: who
    assert ask.startswith("ASK (go): Merging api#31 waits for a `go`.") and "Reply: `go` or `hold`." in ask
    engine.apply(ev("issue.comment", "WX-21", OWNER, 5, text="go"), pol, led)
    assert gate.merge_check("api#31", ["src/x.py"], pol, led, issue="WX-21").title == "Go from ann"


def test_hold_stops_the_merge_until_a_later_go(pol):
    led = SQLiteLedger()
    engine.apply(ev("issue.created", "WX-22", OWNER, status="todo", labels=["impact-d"]), pol, led)
    assert gate.merge_check("api#32", ["src/x.py"], pol, led, issue="WX-22").conclusion == "success"
    engine.apply(ev("issue.comment", "WX-22", OWNER, 1, text="hold"), pol, led)
    assert gate.merge_check("api#32", ["src/x.py"], pol, led, issue="WX-22").title == "On hold"
    engine.apply(ev("issue.comment", "WX-22", OWNER, 2, text="go"), pol, led)
    assert gate.merge_check("api#32", ["src/x.py"], pol, led, issue="WX-22").conclusion == "success"


# --- aliases ------------------------------------------------------------------------------------------------------
def test_an_alias_carries_the_persons_rights_and_is_recorded_as_the_person(tmp_path):
    d = tmp_path / ".mandately"
    shutil.copytree(PACK, d)
    (d / "people.yml").write_text("owner: [ann]\nroles: {go: [ann]}\nagents: [claude]\n"
                                  "aliases: {ann-gh: ann, ann@wexbylabs.com: ann, claude-bot: claude}\n")
    pol = policy.load(d)
    assert pol.has_role("ann-gh", "go") and pol.is_agent("claude-bot") and not pol.has_role("dev", "go")
    led = SQLiteLedger()
    t = engine.apply(ev("pr.comment", "api#40", Actor("ann-gh", "Ann"), 0, text="go"), pol, led)
    assert (t.verdict, t.actor) == ("proceed", "ann")


def test_an_alias_pointing_at_an_alias_is_named(tmp_path):
    d = tmp_path / ".mandately"
    shutil.copytree(PACK, d)
    (d / "people.yml").write_text("owner: [ann]\naliases: {a: b, b: ann}\n")
    with pytest.raises(policy.PolicyError, match="aliases.a points at `b`"):
        policy.load(d)


# --- metrics: one definition for the baseline and the reports -----------------------------------------------------
def test_measure_and_verdicts_on_a_small_history(pol):
    from mandately.core import metrics
    led = SQLiteLedger()
    for e in [
        ev("issue.created", "WX-30", OWNER, 0, status="todo", labels=["impact-c"]),
        ev("issue.comment", "WX-30", OWNER, 10, text="release"),
        ev("issue.status", "WX-30", BOT, 20, to="in_progress"),
        ev("pr.opened", "api#50", BOT, 30, repo="api", number=50, paths=["a.py"], issue="WX-30"),
        ev("pr.opened", "api#51", DEV, 40, repo="api", number=51, paths=["b.py"]),
        ev("pr.review", "api#50", OWNER, 60, state="approved"),
        ev("pr.merged", "api#50", BOT, 90, paths=["a.py"], issue="WX-30"),
        ev("pr.merged", "api#51", DEV, 100, paths=["b.py"]),
        ev("issue.status", "WX-30", BOT, 140, to="done"),
    ]:
        engine.apply(e, pol, led)
    m = metrics.measure(pol, led, T0, T0 + timedelta(days=7))
    assert (m["merged_changes"], m["agent_made"], m["issues_done"]) == (2, 1, 1)
    assert (m["release_to_done_median_h"], m["filed_to_done_median_h"]) == (2.2, 2.3)
    assert (m["open_to_merge_median_h"], m["review_wait_median_h"]) == (1.0, 0.5)
    assert (m["person_touches"], m["owner_touches"], m["decisions"]) == (5, 3, 2)
    assert m["merged_per_week"] == 2.0 and m["cost_per_merged_change"] is None
    assert {k for k, _ in metrics.MEASURES} <= set(m)
    v = metrics.verdicts(pol, led, T0, T0 + timedelta(days=7))
    assert (v["asks_agreed"], v["disagreed"]) == (2, 1)
    assert v["by_rule"] == {"classes.C.merge": {"disagreed": 1, "units": ["git:api#51"],
                                                "units_by_kind": {"land": 1}}}
    empty = metrics.measure(pol, led, T0 + timedelta(days=8), T0 + timedelta(days=9))
    assert empty["merged_changes"] == 0 and empty["release_to_done_median_h"] is None


def test_a_unit_filed_before_the_window_keeps_its_source_opening(pol):
    from mandately.core import metrics
    led = SQLiteLedger()
    filed = (T0 - timedelta(hours=10)).isoformat()
    engine.apply(ev("issue.status", "WX-60", OWNER, 0, to="in_progress", opened=filed), pol, led)
    engine.apply(ev("issue.status", "WX-60", OWNER, 60, to="done"), pol, led)
    engine.apply(ev("pr.merged", "api#60", BOT, 30, paths=["a.py"], opened=(T0 - timedelta(hours=2)).isoformat()),
                 pol, led)
    assert led.get("board:WX-60").opened == T0 - timedelta(hours=10)
    m = metrics.measure(pol, led, T0, T0 + timedelta(days=1))
    assert (m["filed_to_done_median_h"], m["open_to_merge_median_h"]) == (11.0, 2.5)


def test_flow_counts_work_in_progress_and_time_per_state(pol):
    from mandately.core import metrics
    led = SQLiteLedger()
    for e in [
        ev("issue.created", "WX-70", OWNER, 0, status="todo", labels=["impact-d"]),
        ev("issue.status", "WX-70", BOT, 60, to="in_progress"),
        ev("issue.status", "WX-70", BOT, 180, to="in_review"),
        ev("issue.status", "WX-70", OWNER, 240, to="done"),
        ev("issue.created", "WX-71", OWNER, 0, status="todo", labels=["impact-d"]),
        ev("issue.status", "WX-71", BOT, 120, to="in_progress"),
    ]:
        engine.apply(e, pol, led)
    f = metrics.flow(pol, led, T0, T0 + timedelta(days=1))
    assert f["wip_at_end"] == 1                                    # WX-71 started, not done
    assert f["time_in_state_median_h"]["todo"] == 1.5              # 1 h and 2 h
    assert (f["time_in_state_median_h"]["in_progress"], f["time_in_state_median_h"]["in_review"]) == (2.0, 1.0)
    assert metrics.flow(pol, led, T0, T0 + timedelta(minutes=90))["wip_at_end"] == 1   # only WX-70 started by then


def test_a_comment_inside_a_spell_neither_starts_nor_ends_it(pol):
    from mandately.core import metrics
    led = SQLiteLedger()
    for e in [
        ev("issue.created", "WX-72", OWNER, 0, status="todo", labels=["impact-d"]),
        ev("issue.status", "WX-72", BOT, 60, to="in_progress"),
        ev("issue.comment", "WX-72", BOT, 150, text="halfway there"),
        ev("issue.comment", "WX-72", OWNER, 170, text="looks right"),
        ev("issue.status", "WX-72", BOT, 180, to="in_review"),
    ]:
        engine.apply(e, pol, led)
    f = metrics.flow(pol, led, T0, T0 + timedelta(days=1))
    assert f["time_in_state_median_h"]["in_progress"] == 2.0       # 60 to 180, not 170 to 180
    assert f["time_in_state_n"]["in_progress"] == 1


def test_dora_keys_from_deploys_reverts_rollbacks_and_hotfixes(pol):
    from mandately.core import metrics
    led = SQLiteLedger()

    def pr(n, opened, merged, sha, **data):
        engine.apply(ev("pr.opened", f"o/api#{n}", BOT, opened, paths=["a.py"], **data), pol, led)
        engine.apply(ev("pr.merged", f"o/api#{n}", BOT, merged, paths=["a.py"], sha=sha), pol, led)

    def deploy(n, at, sha, commits, state="success", direction=None, previous=None):
        data = dict(repo="o/api", environment="production", sha=sha, state=state, via="deployment",
                    commits=[c if isinstance(c, dict) else {"sha": c} for c in commits])
        if direction:
            data.update(direction=direction, previous_sha=previous)
        engine.apply(ev("deploy.finished", f"o/api/deployments/{n}", BOT, at, **data), pol, led)

    pr(1, 0, 60, "m1")
    pr(2, 30, 90, "m2")
    old = {"sha": "old", "committed": (T0 - timedelta(days=2)).isoformat()}     # merged before the window
    deploy(1, 120, "m1", ["m1", "inner", old])                  # first deploy; "inner" and "old" join no change
    deploy(2, 125, "m1", [], direction="identical", previous="m1")   # a repeat: a deploy that ships nothing new
    deploy(3, 180, "m2", ["m2"], direction="ahead", previous="m1")
    engine.apply(ev("change.reverted", "o/api#2", BOT, 200, by="o/api#3", by_sha="r1"), pol, led)
    pr(3, 192, 200, "r1")
    deploy(4, 270, "r1", ["r1"], direction="ahead", previous="m2")    # ships the revert: deploy 3 recovered
    pr(4, 250, 280, "m4")
    deploy(5, 300, "m4", ["m4"], direction="ahead", previous="r1")
    deploy(6, 330, "r1", [], direction="behind", previous="m4")      # rolls back deploy 5
    deploy(7, 340, "x", [], state="failure")
    pr(5, 350, 380, "m5", labels=["hotfix"])
    deploy(8, 400, "m5", ["m5"], direction="ahead", previous="r1")

    assert led.get("git:o/api#2").state == "reverted"
    d = metrics.dora(pol, led, T0, T0 + timedelta(days=7))
    assert (d["deploys"], d["deploys_with_new_changes"], d["failed_runs"]) == (7, 5, 1)
    assert (d["repeat_deploys"], d["deploys_from"]) == (1, "2026-11-16T11:00:00+00:00")   # the window starts at 9:00
    assert (d["failed_deploys"], d["change_fail_rate"], d["unrecovered"]) == (2, 0.4, 0)
    assert d["recovery_median_h"] == 1.0                              # 1.5 h (revert) and 0.5 h (rollback)
    assert (d["change_lead_time_median_h"], d["change_lead_time_n"], d["unjoined_commits"]) == (1.3, 5, 1)
    assert d["unjoined_before_window"] == 1
    assert metrics.measure(pol, led, T0, T0 + timedelta(days=7))["deploys"] == 7
    rows = lambda key: metrics.rows(pol, led, T0, T0 + timedelta(days=7), key)     # noqa: E731 - STK-5767
    assert len(rows("delivery.deploys")) == len(rows("deploys")) == 7 and len(rows("delivery.change_lead_time_median_h")) == 5
    shipped = rows("delivery.change_fail_rate")
    assert (len(shipped), sum(r["failed"] for r in shipped)) == (5, 2)
    assert sorted(r["recovery_h"] for r in rows("delivery.recovery_median_h")) == [0.5, 1.5]
    assert [r["row"] for r in rows("escapes.reverted")] == ["git:o/api#2"] == [r["row"] for r in rows("escapes.escaped")]
    assert metrics.measure(pol, SQLiteLedger(), T0, T0 + timedelta(days=7))["deploys"] is None


def _ship(pol, led, n, minutes, sha, state="success", direction=None, previous=None, commits=()):
    data = dict(repo="o/api", environment="production", sha=sha, state=state, commits=[{"sha": c} for c in commits])
    if direction:
        data.update(direction=direction, previous_sha=previous)
    engine.apply(ev("deploy.finished", f"o/api/deployments/{n}", BOT, minutes, **data), pol, led)


def test_every_successful_deploy_counts_as_dora_does_a_repeat_too(pol):
    """STK-2737: a second service deployed at the same main commit, or a retry after a failed run, is a deployment in
    DORA's deployment frequency. It is counted, named as a repeat, and ships nothing new."""
    from mandately.core import metrics
    led = SQLiteLedger()
    engine.apply(ev("pr.merged", "o/api#1", BOT, 0, paths=["a.py"], sha="m1"), pol, led)
    _ship(pol, led, 1, 60, "m1", commits=["m1"])
    _ship(pol, led, 2, 70, "m1", direction="identical", previous="m1")          # the second service
    _ship(pol, led, 3, 80, "m1", state="failure")                               # a failed run between them
    _ship(pol, led, 4, 90, "m1", direction="identical", previous="m1")          # the retry
    _ship(pol, led, 5, 100, "m1", direction="identical", previous="m1")         # a third service
    d = metrics.dora(pol, led, T0, T0 + timedelta(days=7))
    assert (d["deploys"], d["repeat_deploys"], d["deploys_with_new_changes"], d["failed_runs"]) == (4, 3, 1, 1)
    assert d["deploys_per_week"] == 4.0
    assert (d["failed_deploys"], d["change_lead_time_n"]) == (0, 1)             # a repeat is no new change
    assert metrics.measure(pol, led, T0, T0 + timedelta(days=7))["deploys"] == 4


def test_the_rate_runs_from_the_first_deploy_the_source_holds(pol):
    """STK-2737: GitHub held the operating team's deployments from 25 September only, so a 13-week window read as 5.7 weeks of
    deploys spread over 13. The rate runs from the first deploy on the ledger when the window starts before it."""
    from mandately.core import metrics
    led = SQLiteLedger()
    week = 7 * 24 * 60
    for n in range(14):                                       # two a day for a week, from the third week on
        _ship(pol, led, n, 2 * week + n * 12 * 60, f"m{n}", commits=[f"m{n}"])
    since, until = T0 - timedelta(days=1), T0 + timedelta(days=21)
    d = metrics.dora(pol, led, since, until)
    assert d["deploys"] == 14 and d["deploys_from"] == (T0 + timedelta(days=14)).isoformat()
    assert d["deploys_per_week"] == 14.0                      # over the week from the first deploy, not 22 days
    later = metrics.dora(pol, led, T0 + timedelta(days=14), until)
    assert later["deploys_from"] is None and later["deploys_per_week"] == 14.0
    before = metrics.dora(pol, led, since, T0 + timedelta(days=7))    # wholly before the first deploy
    assert (before["deploys"], before["deploys_per_week"]) == (0, None)


def test_a_hotfix_after_a_deploy_marks_it_failed(pol):
    from mandately.core import metrics
    led = SQLiteLedger()
    engine.apply(ev("pr.merged", "o/api#9", BOT, 0, paths=["a.py"], sha="m9"), pol, led)
    engine.apply(ev("deploy.finished", "o/api/deployments/9", BOT, 60, repo="o/api", environment="production",
                    sha="m9", state="success", commits=[{"sha": "m9"}]), pol, led)
    engine.apply(ev("pr.opened", "o/api#10", OWNER, 70, paths=["a.py"], labels=["incident"]), pol, led)
    engine.apply(ev("pr.merged", "o/api#10", OWNER, 80, paths=["a.py"], sha="m10"), pol, led)
    engine.apply(ev("deploy.finished", "o/api/deployments/10", BOT, 90, repo="o/api", environment="production",
                    sha="m10", state="success", direction="ahead", previous_sha="m9", commits=[{"sha": "m10"}]),
                 pol, led)
    d = metrics.dora(pol, led, T0, T0 + timedelta(days=1))
    assert (d["failed_deploys"], d["change_fail_rate"], d["recovery_median_h"]) == (1, 0.5, 0.5)
    assert pol.marks_fix({"labels": ["hotfix"]}) and not pol.marks_fix({"labels": ["bug"]})


def test_a_fix_marked_on_its_board_issue_counts_as_a_hotfix(pol):
    from mandately.core import metrics
    led = SQLiteLedger()
    engine.apply(ev("pr.merged", "o/api#11", BOT, 0, paths=["a.py"], sha="m11"), pol, led)
    engine.apply(ev("deploy.finished", "o/api/deployments/11", BOT, 60, repo="o/api", environment="production",
                    sha="m11", state="success", commits=[{"sha": "m11"}]), pol, led)
    engine.apply(ev("issue.created", "WX-80", OWNER, 65, status="todo", labels=["incident"]), pol, led)
    engine.apply(ev("pr.merged", "o/api#12", BOT, 80, paths=["a.py"], sha="m12", issue="WX-80"), pol, led)
    engine.apply(ev("deploy.finished", "o/api/deployments/12", BOT, 120, repo="o/api", environment="production",
                    sha="m12", state="success", direction="ahead", previous_sha="m11", commits=[{"sha": "m12"}]),
                 pol, led)
    d = metrics.dora(pol, led, T0, T0 + timedelta(days=1))
    assert (d["failed_deploys"], d["recovery_median_h"]) == (1, 1.0)


def test_a_fix_marked_by_board_project_or_metadata_counts(tmp_path):
    from mandately.core import metrics
    d = tmp_path / ".mandately"
    shutil.copytree(PACK, d)
    (d / "people.yml").write_text("owner: [ann]\nroles:\n  release: [ann]\n  go: [ann]\n  ship: [ann]\nagents: [claude]\n")
    life = (d / "lifecycle.yml").read_text().replace("projects: []", "projects: [Operations]")
    (d / "lifecycle.yml").write_text(life.replace("metadata: {}", "metadata: {kind: incident}"))
    pol = policy.load(d)
    assert pol.marks_fix({"project": "Operations"}) and pol.marks_fix({"metadata": {"kind": "incident"}})
    assert not pol.marks_fix({"project": "Product", "metadata": {"kind": "defect"}, "labels": ["box"]})
    star = dataclasses.replace(pol, fixes={"metadata": {"fixes_incident": "*"}})
    assert star.marks_fix({"metadata": {"fixes_incident": "STK-2416"}})
    assert not star.marks_fix({"metadata": {"fixes_incident": ""}}) and not star.marks_fix({"metadata": {}})
    led = SQLiteLedger()
    engine.apply(ev("pr.merged", "o/api#21", BOT, 0, paths=["a.py"], sha="m21"), pol, led)
    engine.apply(ev("deploy.finished", "o/api/deployments/21", BOT, 60, repo="o/api", environment="production",
                    sha="m21", state="success", commits=[{"sha": "m21"}]), pol, led)
    engine.apply(ev("issue.created", "WX-90", OWNER, 65, status="todo", project="Product"), pol, led)
    engine.apply(ev("issue.edited", "WX-90", OWNER, 70, project="Operations"), pol, led)   # moved: the latest counts
    engine.apply(ev("pr.merged", "o/api#22", BOT, 80, paths=["a.py"], sha="m22", issue="WX-90"), pol, led)
    engine.apply(ev("deploy.finished", "o/api/deployments/22", BOT, 120, repo="o/api", environment="production",
                    sha="m22", state="success", direction="ahead", previous_sha="m21", commits=[{"sha": "m22"}]),
                 pol, led)
    assert metrics.dora(pol, led, T0, T0 + timedelta(days=1))["failed_deploys"] == 1


def test_without_a_fix_mark_on_the_ledger_the_change_fail_rate_has_no_signal(pol):
    from mandately.core import metrics
    led = SQLiteLedger()
    engine.apply(ev("pr.merged", "o/api#31", BOT, 0, paths=["a.py"], sha="m31"), pol, led)
    engine.apply(ev("deploy.finished", "o/api/deployments/31", BOT, 60, repo="o/api", environment="production",
                    sha="m31", state="success", commits=[{"sha": "m31"}]), pol, led)
    d = metrics.dora(pol, led, T0, T0 + timedelta(days=1))
    assert (d["change_fail_rate"], d["change_fail_rate_is_floor"], d["fix_marks_seen"]) == (None, True, 0)
    engine.apply(ev("change.reverted", "o/api#31", DEV, 90, by="o/api#32", by_sha="r31"), pol, led)
    d = metrics.dora(pol, led, T0, T0 + timedelta(days=1))
    assert (d["change_fail_rate"], d["change_fail_rate_is_floor"]) == (1.0, True)     # a revert: at least 1 in 1


# --- a lifecycle for every kind (STK-2975) ----------------------------------------------------------------------
def _with(tmp_path: Path, block: str) -> Path:
    """The default pack with lifecycle.yml's block of the same top key swapped for `block`."""
    import yaml
    d = tmp_path / ".mandately"
    shutil.copytree(PACK, d)
    doc = yaml.safe_load((d / "lifecycle.yml").read_text())
    doc.update(yaml.safe_load(block))
    (d / "lifecycle.yml").write_text(yaml.safe_dump(doc, sort_keys=False))
    return d


@pytest.mark.parametrize("pack", ["default", OWN])
def test_every_kind_that_waits_has_a_block_in_each_pack_and_the_rest_have_none(pack):
    from mandately.core import ledger, timeouts
    pol = policy.load(pack_folder(pack))
    for kind in timeouts.BLOCKS:
        spec = timeouts.states(pol, kind)
        assert spec and any(s.get("terminal") for s in spec.values()), kind
    # The rest: records, an ask (it closes when answered), a key's rotation (evidence.rotation asks once on each due
    # day), a canary (core.steward settles it after its timeout_min) and a project (its stage moves on a person's word;
    # a stage's `stay` in playbooks.yml asks once past it, core.projects `stays`) and a finding (the watch's pass opens
    # and resolves it, core.health `keep`) and a repeat (closed with its request, core.repeats) and a deputy's act
    # (closed as it is recorded, core.deputies) and a doctor's act (closed after its digest, core.doctor) and a train's
    # record (closed with its train or its departure, core.trains). Intersected with KINDS, so the set holds on a tree
    # from before a kind was added.
    rest = {"ask", "agent", "skill", "box", "proposal", "literacy", "rotation", "canary", "seat", "export", "draft",
            "project", "finding", "repeat", "deputy", "doctor", "train"}
    assert set(ledger.KINDS) - set(timeouts.BLOCKS) == rest & set(ledger.KINDS)


def test_mandatelys_own_states_are_the_ones_its_code_writes():
    import inspect
    import re
    from mandately.core import shipper, spend
    assert set(policy.FIXED["ship"][0]) == {shipper.RIDING, shipper.STOPPED, shipper.FAILED, shipper.SHIPPED}
    written = set(re.findall(r'state = "([a-z_]+)"', inspect.getsource(spend.read))) | {"closed"}
    assert set(policy.FIXED["spend"][0]) == written


@pytest.mark.parametrize("kind,state", [("build", "in_review"), ("ship", "stopped"), ("spend", "past_cap"),
                                        ("step", "opened"), ("land", "reviewed")])
def test_a_timeout_and_owner_on_any_kinds_state_make_a_wait_on_those_people(tmp_path, kind, state):
    from mandately.core import timeouts
    block = timeouts.BLOCKS[kind]
    d = tmp_path / "rules"
    shutil.copytree(PACK, d)
    (d / "people.yml").write_text("owner: [ann]\nroles:\n  lead: [lee]\nagents: [claude]\n")
    text = (d / "lifecycle.yml").read_text()
    start = text.index(f"\n{block}:\n")
    at = text.index(f"\n    {state}: ", start) + 1
    end = text.index("\n", at)
    (d / "lifecycle.yml").write_text(text[:at] + f"    {state}: {{owner: lead, timeout_h: 2}}" + text[end:])
    pol = policy.load(d)
    led = SQLiteLedger()
    rid = {"build": "board:WX-8", "ship": "mandately:train/w1", "spend": "spend:agents:2026-11", "step": "board:WX-9",
           "land": "git:acme/api#7"}[kind]
    led.put(Row(id=rid, kind=kind, state=state, opened=T0, updated=T0, refs=["board:WX-1"]))
    led.record(Transition(rid, T0, state, "x", "bot", event="in"))
    [w] = timeouts.late(pol, led, T0 + timedelta(hours=3))
    assert (w.block, w.limit, w.event) == (block, 2.0, "in")
    assert timeouts.owners(led.get(rid), pol, led) == ("lead", ["ann", "lee"])
    assert timeouts.late(pol, led, T0 + timedelta(hours=1)) == []


def test_a_late_build_asks_on_its_own_issue_and_a_budget_on_the_issue_filed_for_it(pol):
    from mandately.core import timeouts
    build = Row(id="board:WX-8", kind="build", state="in_review", opened=T0, updated=T0, refs=["board:WX-1"])
    budget = Row(id="spend:agents:2026-11", kind="spend", state="warned", opened=T0, updated=T0,
                 data={"budget": "agents", "ask_issue": "WX-40"})
    assert (timeouts.issue_of(build), timeouts.subject(build)) == ("WX-8", "WX-8")
    assert (timeouts.issue_of(budget), timeouts.subject(budget)) == ("WX-40", "the agents budget")


@pytest.mark.parametrize("block,needle", [
    ("build: {states: {todo: {}, done: {terminal: true}}, board_status: {todo: todo, done: shipped}}",
     "build.board_status.done maps to `shipped`, not a state"),
    ("build: {states: {todo: {}, parked: {}, done: {terminal: true}}, board_status: {todo: todo, done: done}}",
     "build.states.parked: no board status moves work into it"),
    ("build: {states: {todo: {}, doing: {}}, board_status: {todo: todo, doing: doing}}",
     "build.states: none of them is terminal"),
    ("build: {states: {todo: {timeout_h: 0}, done: {terminal: true}}, board_status: {todo: todo, done: done}}",
     "build.states.todo.timeout_h is a number of hours above 0"),
    ("build: {states: {todo: {}, done: {terminal: true}}, board_status: {todo: todo, done: done}, start: todo}",
     "build takes `states`, `board_status`, `changes`, `passed` and `merged`"),
    ("step: {states: {opened: {}, waiting: {}, done: {terminal: true}}, "
     "events: {step.opened: opened, step.closed: done}}", "step.states.waiting: no event moves work into it"),
    ("run: {states: {started: {}, over: {}}, events: {run.started: started, run.finished: over}}",
     "run.states: none of them is terminal"),
    ("change: {states: {open: {}, merged: {terminal: true}, stale: {}}, "
     "events: {pr.opened: open, pr.merged: merged}}", "change.states.stale: no event moves work into it"),
    ("ship: {states: {riding: {}, stopped: {}, failed: {}, landed: {terminal: true}}}",
     "`landed` is not one of a train's states"),
    ("ship: {states: {riding: {}, stopped: {}, failed: {terminal: true}, shipped: {terminal: true}}}",
     "ship.states.failed: only `shipped` is terminal"),
    ("spend: {states: {open: {}, warned: {}, past_cap: {}, closed: {terminal: true}}}", "`unknown` is missing"),
    ("spend: {states: {open: {repeat_h: 4}, warned: {}, past_cap: {}, unknown: {}, closed: {terminal: true}}}",
     "spend.states.open.repeat_h needs a `timeout_h`"),
    ("incident: {states: {open: {timeout_h: 1, repeat_h: 2, escalate_to: nobody}, triaging: {}, waiting: {}, "
     "resolved: {}, closed: {terminal: true}}}", "incident.states.open.escalate_to is `owner` or a role"),
])
def test_a_lifecycle_whose_states_cannot_be_reached_or_never_end_is_refused(tmp_path, block, needle):
    with pytest.raises(policy.PolicyError) as e:
        policy.load(_with(tmp_path, block))
    assert e.value.args[0].startswith("lifecycle.yml: ") and needle in e.value.args[0]


def _owned(tmp_path: Path, kind: str, state: str, owner: str) -> Path:
    """The default pack with lifecycle.yml's `kind.states.state.owner` set to `owner`."""
    import yaml
    d = tmp_path / ".mandately"
    shutil.copytree(PACK, d)
    doc = yaml.safe_load((d / "lifecycle.yml").read_text())
    doc[kind]["states"][state] = {**(doc[kind]["states"][state] or {}), "owner": owner}
    (d / "lifecycle.yml").write_text(yaml.safe_dump(doc, sort_keys=False))
    return d


@pytest.mark.parametrize("kind,state,owner", [("change", "open", "nobody"), ("incident", "open", "nobody"),
                                              ("request", "in_review", "asignee"), ("main", "red", "nobody")])
def test_a_state_owner_that_names_nobody_mandately_knows_is_refused_naming_the_state(tmp_path, kind, state, owner):
    """STK-4135: such an owner fell silently to the owner (core.timeouts `_owners`)."""
    with pytest.raises(policy.PolicyError) as e:
        policy.load(_owned(tmp_path, kind, state, owner))
    assert e.value.args[0] == (
        f"lifecycle.yml: {kind}.states.{state}.owner: `{owner}` names nobody Mandately knows. Give owner, team, "
        "assignee or reviewer, or a right in people.yml (accept, appetite, class, decide, go, hold, pause, release, "
        "resume, ship, stop)")


@pytest.mark.parametrize("owner", ["owner", "team", "assignee", "reviewer", "ship", "hold", "lead"])
def test_a_state_owner_of_the_owner_words_a_right_or_a_role_loads(tmp_path, owner):
    import yaml
    d = _owned(tmp_path, "change", "open", owner)
    people = yaml.safe_load((d / "people.yml").read_text())
    people["roles"]["lead"] = []
    (d / "people.yml").write_text(yaml.safe_dump(people, sort_keys=False))
    assert policy.load(d).change_states["open"]["owner"] == owner


def test_a_team_renames_a_builds_states_and_repeats_and_escalates_a_trains_wait(tmp_path):
    d = _with(tmp_path, "build: {states: {queued: {owner: team}, doing: {owner: assignee}, over: {terminal: true}}, "
                        "board_status: {todo: queued, in_progress: doing, done: over, cancelled: over}}\n"
                        "ship: {states: {riding: {}, stopped: {owner: ship, timeout_h: 1, repeat_h: 2, "
                        "escalate_to: owner}, failed: {}, shipped: {terminal: true}}}")
    pol = policy.load(d)
    assert list(pol.build_states) == ["queued", "doing", "over"] and pol.build_status["cancelled"] == "over"
    assert pol.ship_states["stopped"] == {"owner": "ship", "timeout_h": 1, "repeat_h": 2, "escalate_to": "owner",
                                         "category": "started"}


def test_a_file_written_before_the_blocks_takes_the_default_packs(tmp_path):
    import yaml
    d = tmp_path / ".mandately"
    shutil.copytree(PACK, d)
    doc = yaml.safe_load((d / "lifecycle.yml").read_text())
    for key in ("build", "step", "ship", "spend"):
        del doc[key]
    (d / "lifecycle.yml").write_text(yaml.safe_dump(doc, sort_keys=False))
    old, default = policy.load(d), policy.load(PACK)
    for field in ("build_states", "build_status", "step_states", "step_events", "ship_states", "spend_states"):
        assert getattr(old, field) == getattr(default, field) and getattr(default, field), field
