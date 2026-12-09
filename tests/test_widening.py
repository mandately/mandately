"""STK-3002: widening on evidence. When the watch's comparisons of one decision for one class agree often enough, with
every difference explained, the watch proposes the wider rule as a pull request through core.proposals: the class's
`start` set to `alone` in `.mandately/classes.yml`, merged only on the owner's go. The bar is selection.yml
`params.widen`; without it nothing is proposed.

The fixture ledgers hold the comparisons as the engine records them (core.selection `judge`: an `Admitted:` comment is
recorded as `selection.admission.disagree` or `.not_compared`, else `selection.class.agree`, `.disagree` or
`.not_compared`); the last test makes them through `watch.run_once` from the control plane's own comments."""
from __future__ import annotations

import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
import yaml

from mandately.core import policy, proposals, selection, watch
from mandately.core.events import Actor, Event
from mandately.core.ledger import Row, SQLiteLedger, Transition
from mandately.evidence import chain
from conftest import FakeBoard, FakeForge

PACKS = Path(__file__).resolve().parents[1] / "src" / "mandately" / "packs"
T0 = datetime(2026, 11, 16, 9, 0, tzinfo=timezone.utc)
ANN = "ann@wexby.example"
GUARD = Actor("guard@wexby.example", "control plane")
REPO = "wexby/rules"
BAR = {"compared": 20}


def mins(n: float) -> datetime:
    return T0 + timedelta(minutes=n)


class Forge(FakeForge):
    """A git connection in memory: the pull requests `propose` opened."""
    name = "memory"
    writes = True
    capabilities = frozenset({"propose"})

    def __init__(self) -> None:
        self.held: list[Event] = []
        self.opened: list[dict] = []

    def events(self, since, until=None):
        return [e for e in self.held if since <= e.at < until]

    def propose(self, repo, path, text, title, body, branch):
        if any(o["branch"] == branch for o in self.opened):
            raise ValueError(f"the branch {branch} is there already: an equal proposal is open")
        self.opened.append({"repo": repo, "path": path, "text": text, "title": title, "body": body, "branch": branch})
        return {"ref": f"{repo}#{len(self.opened)}", "branch": branch}


class Board(FakeBoard):
    name = "memory"
    writes = True

    def __init__(self, events: list[Event]) -> None:
        self.held, self.posted = events, []

    def events(self, since, until=None):
        return [e for e in self.held if since <= e.at < until]

    def people(self):
        return [Actor(ANN, "Ann"), GUARD]

    def comment(self, ref, text, mention=()):
        self.posted.append((ref, text, list(mention)))
        return f"c{len(self.posted)}"


def rules(tmp_path: Path, widen: dict | None = BAR, default: str | None = None) -> policy.PolicySet:
    """The default pack, with a selection.yml whose admission admits every issue as `standard`, and `params.widen`."""
    d = tmp_path / ".mandately"
    shutil.rmtree(d, ignore_errors=True)
    shutil.copytree(PACKS / "default", d)
    (d / "people.yml").write_text(f"owner: [{ANN}]\nroles:\n  release: [{ANN}]\n  go: [{ANN}]\n  ship: [{ANN}]\n"
                                  "agents: [guard@wexby.example]\n")
    if default is not None:
        text = (d / "classes.yml").read_text()
        assert "\ndefault: C" in text
        (d / "classes.yml").write_text(text.replace("\ndefault: C", f"\ndefault: {default}", 1))
    tables = {t: [{"when": [], "then": spec["verdicts"][-1 if t == "expedite_ask" else 0], "why": "not read here"}]
              for t, spec in selection.TABLES.items()}
    tables["admission"] = [{"when": [], "then": "candidate", "why": "A9: every issue"}]
    tables["class"] = [{"when": [], "then": "standard", "why": "A16: the default"}]
    order = {"admission": ["class"], "auto_candidates": ["oldest"], "auto_release": ["oldest"]}
    params = {"control_plane": [GUARD.id], **({"widen": widen} if widen is not None else {})}
    (d / "selection.yml").write_text(yaml.safe_dump({**tables, "order": order, "params": params}, sort_keys=False))
    return policy.load(d)


def compared(led: SQLiteLedger, issue: str, n: float, result: str = "agree", table: str | None = None,
             impact: str = "C") -> str:
    """One `Admitted:` comment on `issue` (class `impact`), judged at minute `n`: `agree`, `disagree` or
    `not_compared`. Its event id, which an explanation names."""
    table = table or ("class" if result == "agree" else "admission")
    rid = f"board:{issue}"
    if led.get(rid) is None:
        led.put(Row(id=rid, kind="request", state="todo", opened=mins(n), updated=mins(n), impact=impact))
    eid = f"{issue}:admitted{n:g}"
    led.record(Transition(rid, mins(n), "todo", GUARD.id, "person", event=eid,
                          verdict={"agree": "proceed", "disagree": "refuse"}.get(result, "record"),
                          rule=f"selection.{table}.{result}", reason="judged",
                          agrees={"agree": True, "disagree": False}.get(result)))
    return eid


def agreeing(led: SQLiteLedger, count: int, impact: str = "C", start: float = 0, prefix: str = "WX") -> None:
    for i in range(count):
        compared(led, f"{prefix}-{i + 1}", start + i, impact=impact)


def run(pol, led, forge, n: float) -> proposals.Result:
    return proposals.run(pol, led, forge, REPO, mins(n))


# --- the issue's "done when" --------------------------------------------------------------------------------------
def test_twenty_agreeing_admissions_of_one_class_open_one_pull_request_and_a_second_pass_opens_none(tmp_path):
    pol, led, forge = rules(tmp_path), SQLiteLedger(), Forge()
    agreeing(led, 19)
    assert proposals.due(pol, led) == [] and run(pol, led, forge, 30).proposed == 0
    agreeing(led, 1, start=40, prefix="WX-X")
    r = run(pol, led, forge, 50)
    assert r.proposed == 1
    (pr,) = forge.opened
    assert (pr["repo"], pr["path"], pr["title"]) == (REPO, ".mandately/classes.yml",
                                                     "Class C work starts without a release")
    assert [ln for ln in pr["text"].splitlines() if ln.startswith("  C:")] == \
        ["  C: {name: what users see, start: alone, merge: go, ship: ship, depth: accept, autogo_on_check: true}"]
    assert pr["body"].startswith(
        "Your rules ask for a `release` before class C work starts. The watch compared 20 admissions of class C work "
        "by your control plane with your rows, and they agreed on 20. They never differed.\n\nCompared on: WX-1, ")
    assert "WX-X-1." in pr["body"]
    assert "Mandately proposes it again only after 20 more comparisons like these." in pr["body"]
    assert "this merges when the owner says `go`" in pr["body"]

    row = led.get("policy:classes.C.start/1")
    assert (row.kind, row.state, row.data["pull_request"]) == ("proposal", "open", f"{REPO}#1")
    assert row.data["evidence"] == {"decision": "admission", "compared": 20, "agreed": 20, "explained": 0,
                                    "unexplained": 0, "not_compared": 0, "bar": 20}
    assert len(row.refs) == 20 and row.data["asks"] == [] and row.data["word"] == ""

    agreeing(led, 5, start=60, prefix="WX-Y")              # more agreement while it is open: still one
    for n in (61, 70, 300):
        assert run(pol, led, forge, n).proposed == 0
    assert len(forge.opened) == 1 and len(list(led.rows(kind="proposal"))) == 1
    assert chain.verify(led.chain()) == []


def test_an_unexplained_difference_opens_none_and_its_explanation_opens_one(tmp_path):
    pol, led, forge = rules(tmp_path), SQLiteLedger(), Forge()
    agreeing(led, 19)
    eid = compared(led, "WX-50", 30, "disagree")
    assert run(pol, led, forge, 40).proposed == 0 and proposals.due(pol, led) == []

    assert selection.explain(led, "board:WX-50", eid, ANN, "person",
                             "The control plane read a release from before the board kept its stamp.", mins(45))
    (p,) = proposals.due(pol, led)
    assert (p.evidence.compared, p.evidence.agreed, p.evidence.unexplained) == (20, 19, [])
    assert run(pol, led, forge, 50).proposed == 1
    body = forge.opened[0]["body"]
    assert "they agreed on 19. They differed once, and each difference is explained:\n- WX-50: The control plane " \
           "read a release from before the board kept its stamp. (ann@wexby.example)" in body
    (t,) = [t for t in led.transitions("board:WX-50") if t.rule == "selection.admission.explained"]
    assert (t.event, t.actor, t.verdict, t.agrees) == (f"{eid}#explained", ANN, "record", None)


def test_a_bar_that_allows_an_unexplained_difference_says_so(tmp_path):
    pol, led = rules(tmp_path, {"compared": 20, "unexplained": 1}), SQLiteLedger()
    agreeing(led, 19)
    compared(led, "WX-50", 30, "disagree", table="class")
    (p,) = proposals.due(pol, led)
    assert "They differed once. 1 of the differences has no explanation (WX-50), and your bar allows 1." in p.body()


def test_not_compared_counts_for_neither(tmp_path):
    pol, led = rules(tmp_path), SQLiteLedger()
    agreeing(led, 19)
    compared(led, "WX-60", 30, "not_compared")
    compared(led, "WX-61", 31, "not_compared", table="class")
    assert proposals.due(pol, led) == []
    compared(led, "WX-62", 32)
    (p,) = proposals.due(pol, led)
    assert (p.evidence.compared, p.evidence.not_compared) == (20, 2)
    assert "2 more could not be compared, so they count for neither." in p.body()


def test_classes_do_not_combine(tmp_path):
    pol, led = rules(tmp_path), SQLiteLedger()
    agreeing(led, 10, impact="C")
    agreeing(led, 10, impact="D", start=20, prefix="DD")
    assert proposals.due(pol, led) == []


# --- what is never proposed ---------------------------------------------------------------------------------------
def test_without_params_widen_nothing_is_proposed(tmp_path):
    pol, led = rules(tmp_path, widen=None), SQLiteLedger()
    agreeing(led, 40)
    assert proposals.due(pol, led) == [] and run(pol, led, Forge(), 60).proposed == 0


def test_class_a_is_never_proposed_even_at_the_default(tmp_path):
    pol, led = rules(tmp_path, default="A"), SQLiteLedger()        # every class at or below the default
    agreeing(led, 20, impact="A")
    assert proposals.due(pol, led) == []
    agreeing(led, 20, impact="C", start=30, prefix="DC")
    agreeing(led, 20, impact="B", start=60, prefix="DB")
    assert [p.rule for p in proposals.due(pol, led)] == ["classes.B.start", "classes.C.start"]


def test_a_class_above_the_default_and_one_that_starts_alone_are_never_proposed(tmp_path):
    pol, led = rules(tmp_path), SQLiteLedger()
    agreeing(led, 20, impact="B")
    agreeing(led, 20, impact="D", start=30, prefix="DD")      # D starts alone already
    assert proposals.due(pol, led) == []


# --- one proposal per rule line, and its rounds -------------------------------------------------------------------
def test_a_closed_proposal_counts_only_comparisons_after_it(tmp_path):
    pol, led, forge = rules(tmp_path), SQLiteLedger(), Forge()
    agreeing(led, 20)
    assert run(pol, led, forge, 30).proposed == 1
    led.put(Row(id=f"git:{REPO}#1", kind="land", state="closed", opened=mins(31), updated=mins(40), closed=mins(40),
                outcome="closed", data={"branch": forge.opened[0]["branch"]}))
    assert run(pol, led, forge, 41).closed == 1
    (t,) = [t for t in led.transitions("policy:classes.C.start/1") if t.rule == "policy.declined"]
    assert t.reason == f"{REPO}#1 closed without a merge. The rule is proposed again after 20 more comparisons like these."
    assert proposals.due(pol, led) == []
    agreeing(led, 19, start=50, prefix="DN")
    assert proposals.due(pol, led) == []
    agreeing(led, 1, start=80, prefix="DZ")
    (p,) = proposals.due(pol, led)
    assert (p.round, p.evidence.compared) == (2, 20)


def test_the_asks_proposal_of_the_same_rule_is_the_one_proposal(tmp_path):
    pol, led = rules(tmp_path), SQLiteLedger()
    agreeing(led, 20)
    for i, issue in enumerate(["DA-1", "DA-2", "DA-3"]):
        at = mins(40 + i)
        led.put(Row(id=f"board:{issue}/asks/e{i}", kind="ask", state="answered", opened=at, updated=at, closed=at,
                    outcome="release", owner="release", refs=[f"board:{issue}"],
                    data={"needs": "release", "rule": "classes.C.start@abcdef12", "word": "release", "by": ANN,
                          "said_at": at.isoformat(), "reply": f"say{i}", "reply_base": f"say{i}"}))
    (p,) = proposals.due(pol, led)
    assert p.evidence is None and p.word == "release"


# --- the explanation ----------------------------------------------------------------------------------------------
def test_an_explanation_names_a_difference_says_why_and_is_recorded_once(tmp_path):
    led = SQLiteLedger()
    agree = compared(led, "WX-1", 1)
    differ = compared(led, "WX-2", 2, "disagree")
    with pytest.raises(ValueError, match="no difference"):
        selection.explain(led, "board:WX-1", agree, ANN, "person", "why", mins(3))
    with pytest.raises(ValueError, match="says why"):
        selection.explain(led, "board:WX-2", differ, ANN, "person", "  ", mins(3))
    assert selection.explain(led, "board:WX-2", differ, ANN, "person", "A stamp from before the watch.", mins(3))
    assert not selection.explain(led, "board:WX-2", differ, ANN, "person", "Again.", mins(4))
    assert selection.agrees("selection.admission.explained", "record") is None


@pytest.mark.parametrize("widen", [{"compared": 0}, {"unexplained": 0}, {"compared": 20, "unexplained": -1},
                                   {"compared": True}, {"compared": 20, "days": 30}, {"compared": "20"}, [20]])
def test_a_wrong_bar_is_named(widen):
    raw = {t: [{"when": [], "then": spec["verdicts"][-1 if t == "expedite_ask" else 0], "why": "x"}]
        for t, spec in selection.TABLES.items()}
    raw["order"] = {"admission": [], "auto_candidates": [], "auto_release": []}
    raw["params"] = {"widen": widen}
    assert any("widen" in p for p in selection.problems(raw))
    raw["params"] = {"widen": {"compared": 20, "unexplained": 0}}
    assert selection.problems(raw) == []


# --- end to end, from the control plane's own comments --------------------------------------------------------------
def test_the_watch_judges_twenty_admissions_and_proposes_the_wider_rule(tmp_path):
    pol, led, forge = rules(tmp_path), SQLiteLedger(), Forge()
    events = []
    for i in range(20):
        ref = f"WX-{i + 1}"
        events += [Event("board", "issue.created", mins(i), ref, Actor(ANN, "Ann"),
                          {"status": "todo", "impact": "C", "title": f"Work {ref}"}, id=f"{ref}:c"),
                   Event("board", "issue.comment", mins(i + 0.5), ref, GUARD,
                         {"text": "Admitted: class standard, a WIP slot is free"}, id=f"{ref}:a")]
    res = watch.run_once(pol, led, Board(events), forge, start=T0 - timedelta(minutes=5), now=mins(30),
                         rules_repo=REPO)
    assert [t.rule for t in led.transitions("board:WX-1") if t.rule.startswith("selection.")] == \
        ["selection.class.agree"]
    assert res.proposals.proposed == 1
    assert forge.opened[0]["title"] == "Class C work starts without a release"


# --- a person's Not now and Never propose this on a widening (STK-3102) ------------------------------------------------
def test_not_now_and_never_on_a_widening_hold_its_pull_request_and_undo_releases_it(tmp_path):
    pol, led, forge = rules(tmp_path), SQLiteLedger(), Forge()
    agreeing(led, 20)
    say = lambda what, n: proposals.decide(pol, led, "classes.C.start", "", what, ANN, "Ann", mins(n))  # noqa: E731
    say("not_now", 30)
    assert [f.state for f in proposals.forming(pol, led)] == ["deferred"] and run(pol, led, forge, 31).proposed == 0
    agreeing(led, 1, start=40, prefix="WX-X")                             # the next comparison, after Not now
    assert [f.state for f in proposals.forming(pol, led)] == ["ready"]
    say("never", 45)
    (f,) = proposals.forming(pol, led)
    assert (f.state, f.evidence, f.count, f.of) == ("never", True, 21, 20)
    agreeing(led, 5, start=50, prefix="WX-Y")                             # compared while never: never counted
    assert run(pol, led, forge, 60).proposed == 0 and forge.opened == []
    say("undo", 70)
    (f,) = proposals.forming(pol, led)
    assert (f.state, f.count) == ("ready", 21)
    assert run(pol, led, forge, 71).proposed == 1
    assert led.get("policy:classes.C.start/evidence").data["widening"] is True
