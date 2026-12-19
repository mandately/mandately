"""An agent's run on the ledger (STK-2617, the runner's step 2): run events become `run` rows tied to their request,
in the states lifecycle.yml's `run:` block names, with the cost prices.yml gives their token usage.

Changes lane A's core (policy.load, engine.apply, metrics.measure) by agreement, 2026-11-03. Every price here is made
up for the test.
"""
from __future__ import annotations

import re
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
import yaml

from mandately.core import asks, commands, engine, metrics, policy
from mandately.core.events import Actor, Event
from mandately.core.ledger import Row, SQLiteLedger
from test_check import comment, repo  # noqa: F401 - repo is a fixture, used by name
from test_wake import CLAUDE as AGENT, Board, ends, folder, hook, run, words  # noqa: F401 - folder: a fixture

PACK = Path(__file__).resolve().parents[1] / "src" / "mandately" / "packs" / "default"
T0 = datetime(2026, 11, 23, 9, tzinfo=timezone.utc)
ANN, CLAUDE = Actor("ann", "Ann"), Actor("claude", "claude", "agent")
RUN = {"states": {"started": {"timeout_h": 2}, "done": {"terminal": True}, "failed": {"terminal": True},
                  "cancelled": {"terminal": True}},
       "events": {"run.started": "started",
                  "run.finished": {"ok": "done", "failed": "failed", "cancelled": "cancelled"}}}
PRICES = {"currency": "USD", "models": {
    "claude-big": {"input": 10, "output": 50, "cache_read": 1, "cache_write": 12.5, "source": "test",
                   "as_of": "2026-11-03"},
    "claude-small-*": {"input": 1, "output": 5, "cache_read": 0.1, "cache_write": 1.25, "source": "test",
                       "as_of": "2026-11-03"}}}


def rules(tmp: Path, run=RUN, prices=PRICES) -> Path:
    d = tmp / ".mandately"
    shutil.copytree(PACK, d)
    (d / "people.yml").write_text("owner: [ann]\nroles:\n  release: [ann]\n  go: [ann]\n  ship: [ann]\n"
                                  "agents: [claude]\n")
    life = yaml.safe_load((d / "lifecycle.yml").read_text())
    life.pop("run", None)
    if run is not None:
        life["run"] = run
    (d / "lifecycle.yml").write_text(yaml.safe_dump(life, sort_keys=False))
    (d / "prices.yml").unlink(missing_ok=True)
    if prices is not None:
        (d / "prices.yml").write_text(yaml.safe_dump(prices, sort_keys=False))
    return d


def started(minutes=0, task="t1", request="WX-1") -> Event:
    return Event("board", "run.started", T0 + timedelta(minutes=minutes), f"{request}/runs/{task}", CLAUDE,
                 {"job_id": task, "request": request, "agent": "claude", "runner": "multica", "trigger": "comment"},
                 id=f"multica:run:{task}:started")


def finished(minutes=30, task="t1", request="WX-1", outcome="ok", usage=None) -> Event:
    usage = [{"provider": "claude", "model": "claude-big", "input_tokens": 1000, "output_tokens": 20000,
              "cache_read_tokens": 2_000_000, "cache_write_tokens": 100_000}] if usage is None else usage
    return Event("board", "run.finished", T0 + timedelta(minutes=minutes), f"{request}/runs/{task}", CLAUDE,
                 {"job_id": task, "request": request, "agent": "claude", "outcome": outcome, "minutes": minutes,
                  "usage": usage}, id=f"multica:run:{task}:finished")


def issue(ref="WX-1", label="impact-c") -> Event:
    return Event("board", "issue.created", T0 - timedelta(hours=1), ref, ANN, {"status": "todo", "labels": [label]},
                 id=f"multica:{ref}:created")


# --- the policy -------------------------------------------------------------------------------------------------------
def test_a_run_block_and_prices_load_and_price_a_runs_usage(tmp_path):
    pol = policy.load(rules(tmp_path))
    assert pol.run_state("run.started") == "started" and pol.run_state("run.finished", "failed") == "failed"
    assert pol.run_state("run.finished") is None and pol.run_terminal("done") and not pol.run_terminal("started")
    usage = finished().data["usage"]
    assert pol.cost_of(usage) == pytest.approx((1000 * 10 + 20000 * 50 + 2_000_000 * 1 + 100_000 * 12.5) / 1e6)
    assert pol.cost_of([{"model": "claude-small-2", "output_tokens": 1_000_000}]) == 5.0     # a glob
    assert pol.cost_of([*usage, {"model": "gpt-x", "output_tokens": 1}]) is None              # one model unpriced
    assert pol.cost_of([]) is None and pol.currency == "USD"


def test_prices_change_the_policy_version(tmp_path):
    a = policy.load(rules(tmp_path / "a"))
    cheaper = {**PRICES, "models": {"claude-big": {**PRICES["models"]["claude-big"], "output": 40}}}
    assert policy.load(rules(tmp_path / "b", prices=cheaper)).version != a.version
    assert "prices.yml" in a.source


@pytest.mark.parametrize("edit,message", [
    (lambda r: r["events"].update({"run.paused": "started"}), "run.events.run.paused is not a run event"),
    (lambda r: r["events"]["run.finished"].update({"lost": "done"}), "run.events.run.finished.lost is not an outcome"),
    (lambda r: r["events"].update({"run.started": "running"}),
     "run.events.run.started moves to `running`, not a state"),
    (lambda r: r["events"].pop("run.finished"), "run.events needs `run.finished`"),
    (lambda r: r["states"]["started"].update({"timeout_h": 0}), "run.states.started.timeout_h is a number of hours"),
])
def test_a_wrong_run_block_names_its_key(tmp_path, edit, message):
    run = yaml.safe_load(yaml.safe_dump(RUN))
    edit(run)
    with pytest.raises(policy.PolicyError, match=re.escape(message)):
        policy.load(rules(tmp_path, run=run))


@pytest.mark.parametrize("model,message", [
    ({"input": 1, "output": 5, "cache_read": 0.1, "cache_write": 1, "as_of": "2026-11-03"}, "`source` says where"),
    ({"input": 1, "output": -5, "cache_read": 0.1, "cache_write": 1, "source": "x", "as_of": "x"}, "output is a price"),
    ({"input": 1, "output": 5, "cache_read": 0.1, "source": "x", "as_of": "x"}, "missing `cache_write`"),
])
def test_a_wrong_price_names_its_key(tmp_path, model, message):
    with pytest.raises(policy.PolicyError, match=message):
        policy.load(rules(tmp_path, prices={"currency": "USD", "models": {"m": model}}))


def test_a_pack_written_before_the_block_takes_the_default_packs(tmp_path, monkeypatch):
    default = tmp_path / "default"
    rules(default)                                       # stands in for the default pack, with a `run:` block
    monkeypatch.setattr(policy, "DEFAULT_PACK", default / ".mandately")
    old = policy.load(rules(tmp_path / "team", run=None, prices=None))
    assert old.run_events == policy.load(default / ".mandately").run_events and old.prices


# --- the engine -------------------------------------------------------------------------------------------------------
def test_a_run_is_a_row_tied_to_its_request_with_its_class_state_and_cost(tmp_path):
    pol, led = policy.load(rules(tmp_path)), SQLiteLedger()
    for e in (issue(), started(), finished()):
        engine.apply(e, pol, led)
    row = led.get("board:WX-1/runs/t1")
    assert (row.kind, row.state, row.refs, row.impact, row.outcome) == ("run", "done", ["board:WX-1"], "C", "done")
    assert row.closed == T0 + timedelta(minutes=30) and row.cost == pol.cost_of(finished().data["usage"])
    assert row.data["agent"] == "claude" and row.data["minutes"] == 30 and row.data["usage"][0]["model"] == "claude-big"
    ts = list(led.transitions("board:WX-1/runs/t1"))
    assert [(t.to_state, t.verdict, t.actor_type) for t in ts] == [("started", "record", "agent"),
                                                                  ("done", "record", "agent")]
    assert led.get("board:WX-1").kind == "request" and len(list(led.rows(kind="request"))) == 1
    assert [engine.apply(e, pol, led) for e in (started(), finished())] == [None, None]


def test_a_failed_run_and_one_seen_only_at_its_end(tmp_path):
    pol, led = policy.load(rules(tmp_path)), SQLiteLedger()
    engine.apply(finished(task="t2", outcome="failed", usage=[]), pol, led)
    row = led.get("board:WX-1/runs/t2")
    assert (row.state, row.outcome, row.cost, row.data["job_id"]) == ("failed", "failed", None, "t2")


def test_without_a_run_block_a_run_keeps_its_connections_word(tmp_path, monkeypatch):
    monkeypatch.setattr(policy, "DEFAULT_PACK", tmp_path / "nowhere")
    pol, led = policy.load(rules(tmp_path, run=None, prices=None)), SQLiteLedger()
    engine.apply(started(), pol, led)
    assert led.get("board:WX-1/runs/t1").state == "started" and led.get("board:WX-1/runs/t1").closed is None
    engine.apply(finished(outcome="cancelled"), pol, led)
    row = led.get("board:WX-1/runs/t1")
    assert (row.state, row.cost) == ("cancelled", None) and row.closed is not None


# --- the cost per merged change ---------------------------------------------------------------------------------------
def merged(pol, led, minutes=60):
    engine.apply(Event("git", "pr.merged", T0 + timedelta(minutes=minutes), "o/api#1", CLAUDE,
                       {"paths": ["src/a.py"], "sha": "a" * 40, "issue": "WX-1"}), pol, led)


def test_the_cost_per_merged_change_reads_the_runs_when_there_is_no_spend(tmp_path):
    pol, led = policy.load(rules(tmp_path)), SQLiteLedger()
    for e in (issue(), started(), finished(), started(5, "t3"),
              finished(40, "t3", usage=[{"model": "gpt-x", "output_tokens": 9}])):
        engine.apply(e, pol, led)
    merged(pol, led)
    m = metrics.measure(pol, led, T0, T0 + timedelta(days=1))
    assert m["cost_per_merged_change"] == pytest.approx(pol.cost_of(finished().data["usage"]))
    assert m["unpriced_runs"] == 1                     # the cost is a lower bound while one run has no price


def test_spend_rows_take_the_place_of_run_costs_so_nothing_is_counted_twice(tmp_path):
    pol, led = policy.load(rules(tmp_path)), SQLiteLedger()
    for e in (issue(), started(), finished()):
        engine.apply(e, pol, led)
    merged(pol, led)
    led.put(Row(id="spend:anthropic:2026-11-23", kind="spend", state="recorded", opened=T0,
                updated=T0 + timedelta(hours=1), cost=12.0))
    assert metrics.measure(pol, led, T0, T0 + timedelta(days=1))["cost_per_merged_change"] == 12.0


# --- a run woken by a person's word (STK-2833) ------------------------------------------------------------------------
BO = Actor("bo", "Bo")                                  # named nowhere in people.yml: holds no right


def said(text: str, minutes: int = 0, who: Actor = ANN, cid: str = "c1") -> Event:
    return Event("board", "issue.comment", T0 + timedelta(minutes=minutes), "WX-1", who, {"text": text},
                 id=f"multica:{cid}")


def woken(task: str = "w1", trigger: str = "multica:c1", delivered: list | None = None, usage=None,
          at: int = 0) -> list[Event]:
    """A run the board started for the comment `trigger` and gave it `delivered` (default: that comment alone)."""
    woke = {"trigger": "comment", "trigger_comment": trigger,
            "delivered": [trigger] if delivered is None else delivered}
    s, f = started(at, task), finished(at + 1, task, usage=[] if usage is None else usage)
    return [Event(s.source, s.kind, T0 + timedelta(minutes=at, seconds=10), s.ref, s.actor, {**s.data, **woke},
                  id=s.id),
            Event(f.source, f.kind, f.at, f.ref, f.actor, {**f.data, **woke}, id=f.id)]


def ledger_of(tmp_path, events) -> tuple:
    from mandately.core import brief
    pol = policy.load(rules(tmp_path))
    return pol, brief.replay([issue(), *events], pol)       # the engine, and agents' asks tracked, as the watch does


def spent(output_tokens: int) -> list[dict]:
    return [{"model": "claude-big", "input_tokens": 10, "output_tokens": output_tokens}]


def test_a_run_woken_by_a_persons_word_is_marked_and_not_counted(tmp_path):
    from mandately.core import health
    pol, led = ledger_of(tmp_path, [said("go"), *woken()])
    row = led.get("board:WX-1/runs/w1")
    assert (row.data["woken_by"], row.data["word"], row.data["trigger_comment"]) == ("word", "go", "multica:c1")
    assert metrics.counted_runs(led) == [] and row.closed is not None
    window = (T0 + timedelta(days=1), T0 - timedelta(hours=1))
    assert not {"word_runs", "failed_runs"} & {f.kind for f in health.check(pol, led, *window)}
    # the same run spending what a run that read its brief spends: one finding, naming it
    pol, led = ledger_of(tmp_path / "spent", [said("go"), *woken(usage=spent(health.WORD_RUN_OUTPUT + 1))])
    (f,) = [f for f in health.check(pol, led, *window) if f.kind == "word_runs"]
    assert (f.count, f.units, f.data["woken"], f.data["issues"]) == (1, ["board:WX-1/runs/w1"], 1, ["WX-1"])
    assert led.get("board:WX-1/runs/w1").cost == pol.cost_of(spent(health.WORD_RUN_OUTPUT + 1))   # its cost kept
    # one short answer, as a run the wake hook ended spends: marked, and no finding
    pol, led = ledger_of(tmp_path / "short", [said("go"), *woken(usage=spent(health.WORD_RUN_OUTPUT))])
    assert led.get("board:WX-1/runs/w1").data["woken_by"] == "word"
    assert "word_runs" not in {f.kind for f in health.check(pol, led, *window)}


def asked(*replies: str) -> str:
    opts = "\n".join(f"- `{r}`: it does {n}" for n, r in enumerate(replies))
    return (f"ASK (decide): Widen the export?\nWhy.\n\nOptions:\n{opts}\n\nIf no answer: no.\nReply: "
            + " or ".join(f"`{r}`" for r in replies) + f".\n\n{asks.TOOL_MARK}")


LOOK = asked("widen", "ok", "changes: <what to fix>")
BARE = {"appetite": "appetite 20", "class": "class expedite"}      # the words that take what follows them
SAID = [*[(None, BARE.get(w, w), w, ANN) for w in commands.COMMANDS],        # every command the pack reads
        (None, "**Ship**", "ship", ANN), (None, "go", "go", BO),           # markup; refused, still a word read
        (LOOK, "widen", "widen", ANN), (LOOK, "ok", "ok", ANN), (LOOK, "changes", "changes", ANN),
        (LOOK, "hold", "hold", ANN)]                                      # every kind of reply to an agent's ask


@pytest.mark.parametrize("ask,text,word,who", SAID, ids=[f"{t} ({'reply' if a else who.id})" for a, t, _, who in SAID])
def test_each_word_a_person_says_marks_the_run_it_woke(tmp_path, folder, ask, text, word, who):
    """STK-5973: the word alone, or with only issue keys, a number, a class or a sha after it, marks the run it woke and
    the wake hook ends that run; with findings after it, on its line or below, the run is the agent's to do. Two
    Conductor's runs on a `changes:` with findings (STK-5897, STK-5969) were read as runs the hook failed to end."""
    for n, (more, marked) in enumerate([("", True), ("\nWX-3, #12, D, 4f2a9c1e", True),
                                        ("\n1. The export still drops its header row.", False),
                                        (": the export still drops its header row", False)]):
        before = [said(ask, 0, CLAUDE, "c0")] if ask else []
        _, led = ledger_of(tmp_path / str(n), [*before, said(text + more, 5, who), *woken(at=5)])
        row = led.get("board:WX-1/runs/w1")
        assert (row.data.get("woken_by"), row.data.get("word")) == (("word", word) if marked else (None, None)), more
        board = Board(words(*([comment(ask, 2, AGENT)] if ask else []), comment(text + more, 5)), run())
        assert hook(folder, board) == (0, [ends(word)] if marked else [], []), more     # the hook's own replay


def test_a_reply_to_an_agents_ask_marks_the_run_it_woke(tmp_path):
    from mandately.core import asks
    ask = (f"ASK (decide): Widen the export?\nWhy.\n\nOptions:\n- `widen`: a (recommended)\n\nIf no answer: no.\n"
           f"Reply: `widen`.\n\n{asks.TOOL_MARK}")
    _, led = ledger_of(tmp_path, [said(ask, 0, CLAUDE, "c0"), said("widen", 5), *woken(at=5)])
    row = led.get("board:WX-1/runs/w1")
    assert (row.data["woken_by"], row.data["word"]) == ("word", "widen") and metrics.counted_runs(led) == []


@pytest.mark.parametrize("events", [
    [said("go"), said("Also check the export", 0, cid="c2"), *woken(delivered=["multica:c1", "multica:c2"])],
    [said("Go through the logs and fix the export"), *woken()],           # a sentence is for the agent
    [said("hold", who=CLAUDE), *woken()],                                 # an agent's word
    [said("go"), *woken(trigger="multica:c9")],                           # a comment the ledger does not hold
], ids=["two comments", "a sentence", "an agent", "unknown comment"])
def test_a_run_with_something_to_do_is_counted(tmp_path, events):
    _, led = ledger_of(tmp_path, events)
    row = led.get("board:WX-1/runs/w1")
    assert "woken_by" not in row.data and metrics.counted_runs(led) == [row]


def test_an_assignment_is_never_a_word(tmp_path):
    s, f = woken()
    assigned = [Event(e.source, e.kind, e.at, e.ref, e.actor, {**e.data, "trigger": "assignment"}, id=e.id)
                for e in (s, f)]
    _, led = ledger_of(tmp_path, [said("go"), *assigned])
    assert "woken_by" not in led.get("board:WX-1/runs/w1").data


PLANNER = Actor("planner", "Planner", "agent")         # the default pack's planning role (core.dispatch `planning_role`)


def run_by(agent: Actor, events: list[Event], told: bool = True) -> list[Event]:
    """The run `events` as `agent`'s; without `told`, its start does not say what woke it, so the finish marks it."""
    woke = ("trigger", "trigger_comment", "delivered")
    return [Event(e.source, e.kind, e.at, e.ref, agent, {k: v for k, v in {**e.data, "agent": agent.id}.items()
                                                         if told or e.kind != "run.started" or k not in woke}, id=e.id)
            for e in events]


def plan_of(minutes: float, cid: str = "c2") -> Event:
    from mandately.core import plans
    return said(plans.text("WX-1", [plans.Item("WX-2", "Mirror the export", "Builder", 1, (), None)]), minutes,
                PLANNER, cid)


AFTER = [Event("board", "issue.created", T0 - timedelta(hours=1), "WX-1", ANN, {"status": "todo", "labels": ["impact-c"],
               "metadata": {"after": "WX-9"}}, id="multica:WX-1:after"), issue("WX-9")]     # WX-1 waits on WX-9, open


def test_stk_5358_a_release_that_cues_the_planning_agent_is_work_not_a_word_run(tmp_path):
    """STK-5294: the Conductor's run on a person's `release` filed the request's six items, and `word_runs` read it as a
    run the wake hook failed to end, since the hook lets it go on (core.dispatch `cue`) and the mark had no such case.
    Read as the request stood at the word: the plan its run filed, before its end, is not there yet. STK-5973: a
    request that also waits on another issue (its `after`, STK-5836's STK-5714) is the planning agent's cue all the
    same; its `after` holds the items, not the plan."""
    from mandately.core import health
    window, big = (T0 + timedelta(days=1), T0 - timedelta(hours=1)), spent(health.WORD_RUN_OUTPUT + 1)
    for told, waits in ((True, []), (False, []), (True, AFTER)):
        start, end = run_by(PLANNER, woken(usage=big), told)
        pol, led = ledger_of(tmp_path / f"{told}{len(waits)}", [*waits, said("release"), start, plan_of(0.5), end])
        row = led.get("board:WX-1/runs/w1")
        assert led.get("board:WX-1").data["plan"] and "woken_by" not in row.data
        assert metrics.counted_runs(led) == [row] and row.closed is not None
        assert "word_runs" not in {f.kind for f in health.check(pol, led, *window)}


@pytest.mark.parametrize("case", ["planned", "a builder", "a builder, after", "another word"])
def test_stk_5358_the_same_word_on_planned_work_or_to_an_agent_that_does_not_plan_is_still_a_word_run(tmp_path,
                                                                                                    case):
    from mandately.core import health
    window, big = (T0 + timedelta(days=1), T0 - timedelta(hours=1)), spent(health.WORD_RUN_OUTPUT + 1)
    before = [plan_of(-5, "c0")] if case == "planned" else AFTER if case.endswith("after") else []
    word = "go" if case == "another word" else "release"
    agent = CLAUDE if case.startswith("a builder") else PLANNER
    pol, led = ledger_of(tmp_path, [*before, said(word), *run_by(agent, woken(usage=big))])
    row = led.get("board:WX-1/runs/w1")
    assert (row.data.get("woken_by"), row.data.get("word")) == ("word", word) and metrics.counted_runs(led) == []
    (f,) = [f for f in health.check(pol, led, *window) if f.kind == "word_runs"]
    assert f.units == ["board:WX-1/runs/w1"]


def test_a_marked_run_keeps_its_cost_but_leaves_the_unpriced_count(tmp_path):
    pol, led = ledger_of(tmp_path, [said("go"), *woken(usage=[{"model": "gpt-x", "output_tokens": 9}]),
                                    *woken("w2", usage=spent(100_000))])
    merged(pol, led)
    m = metrics.measure(pol, led, T0 - timedelta(hours=1), T0 + timedelta(days=1))
    assert m["unpriced_runs"] == 0                       # the unpriced run was woken by the word
    assert m["cost_per_merged_change"] == pytest.approx(pol.cost_of(spent(100_000)), abs=0.01)
