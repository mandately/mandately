"""Incidents (STK-2691): an alert files an incident row, an issue assigned to the Ops agent and one triage note, once
per alert and firing. Against an alerts source and a board in memory: no test touches the network."""
from __future__ import annotations

import re
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from mandately.adapters.base import Alert, PartlyFiled, Reading, WritesOff
from mandately.adapters.conformance import check_alerts
from mandately.cli import report as report_cli
from mandately.cli import watch_lines
from mandately.core import health, incidents, policy, roles, said, timeouts, watch
from mandately.core.events import Actor, Event
from mandately.core.ledger import SQLiteLedger
from mandately.core import lines as core_lines
from conftest import FakeBoard

PACKS = Path(__file__).resolve().parents[1] / "src" / "mandately" / "packs"
T0 = datetime(2026, 11, 16, 9, 0, tzinfo=timezone.utc)
ANN = "ann@wexby.example"
MANDATELY = Actor("mandately@wexby.example", "Mandately", "person")
OPS = Actor("multica-agent:a-ops", "Ops", "agent")
GUIDE = "skills/prod-triage/SKILL.md"
SETTINGS = incidents.Settings("memory", project="Operations", triage=GUIDE)


def mins(n: float) -> datetime:
    return T0 + timedelta(minutes=n)


def alert(key: str = "errors{environment=production}", start: float = -3, end: float | None = None, **kw) -> Alert:
    return Alert(key=key, name=kw.get("name", "High error rate"), severity=kw.get("severity", "critical"),
                 summary=kw.get("summary", "5xx above 2% for 5 minutes"),
                 labels=kw.get("labels", {"environment": "production"}),
                 links=["https://grafana.example/alerting/grafana/errors/view"], started=mins(start),
                 ended=None if end is None else mins(end))


class FakeAlerts:
    """An alerts source in memory: what fires now, what fired and cleared, and reads that fail on request."""
    name = "memory"

    def __init__(self) -> None:
        self.now: list[Alert] = []
        self.between: list[Alert] = []
        self.rules = 3
        self.fail = False

    def firing(self) -> Reading:
        if self.fail:
            raise RuntimeError("503 from the source")
        return Reading(list(self.now), self.rules)

    def cleared(self, since, until):
        if self.fail:
            raise RuntimeError("503 from the source")
        return sorted((a for a in self.between if a.ended and since <= a.ended < until), key=lambda a: a.ended)


class Board(FakeBoard):
    """A board in memory: its events (an issue it files is created on it), members and agents, and what was written."""
    capabilities = frozenset({"issues"})
    name = "memory"

    def __init__(self, writes: bool = True, agents: tuple[Actor, ...] = (OPS,)) -> None:
        self.writes, self.agents = writes, agents
        self.held: list[Event] = []
        self.filed: list[dict] = []
        self.posted: list[tuple[str, str, list[str]]] = []
        self.closed: list[str] = []
        self.refuse_file = False
        self.metadata_fails = 0     # filings that create the issue and then fail on its metadata (PartlyFiled)
        self.refuse_metadata = False
        self.set: list[tuple[str, dict]] = []

    def events(self, since, until=None):
        return [e for e in self.held if since <= e.at < until]

    def people(self):
        return [Actor(ANN, "Ann", "person"), MANDATELY, *self.agents]

    def comment(self, ref, text, mention=()):
        if not self.writes:
            raise WritesOff("memory", "board")
        self.posted.append((ref, text, list(mention)))
        return f"c{len(self.posted)}"

    def file_issue(self, title, description, project=None, assignee=None, metadata=None, parent=None):
        if not self.writes:
            raise WritesOff("memory", "board")
        if self.refuse_file:
            raise RuntimeError("503 from the board")
        key = f"WX-{100 + len(self.filed)}"
        self.filed.append({"key": key, "title": title, "description": description, "project": project,
                           "assignee": assignee, "metadata": metadata, "parent": parent})
        at = self.clock + timedelta(seconds=1)
        self.held.append(Event("board", "issue.created", at, key, MANDATELY,
                               {"title": title, "status": "todo", "impact": "E", "assignee": assignee,
                                "assignee_type": "agent" if assignee else None}, id=f"{key}:created"))
        if self.metadata_fails:
            self.metadata_fails -= 1
            raise PartlyFiled("memory", key, metadata or {}, "502 from the metadata endpoint")
        return key

    def set_metadata(self, ref, metadata):
        if self.refuse_metadata:
            raise RuntimeError("502 from the metadata endpoint")
        self.set.append((ref, dict(metadata)))

    def close_step(self, ref):
        self.closed.append(ref)

    def status(self, ref, to, at, who=Actor(ANN, "Ann")):
        self.held.append(Event("board", "issue.status", at, ref, who, {"from": "todo", "to": to},
                               id=f"{ref}:status:{to}:{at.isoformat()}"))

    def duplicate(self, ref, of, at, who=Actor(ANN, "Ann")):
        """`ref` marked a duplicate of `of`, which cancels it, as Multica's `duplicate_marked` reads."""
        self.held.append(Event("board", "issue.status", at, ref, who, {"from": "todo", "to": "cancelled",
                                                                       "duplicate_of": of},
                               id=f"{ref}:duplicate:{at.isoformat()}"))

    def history(self, ref):
        return [e for e in self.held if e.ref == ref]


@pytest.fixture
def pol(tmp_path: Path) -> policy.PolicySet:
    d = tmp_path / ".mandately"
    shutil.copytree(PACKS / "default", d)
    (d / "people.yml").write_text(f"owner: [{ANN}]\nroles:\n  release: [{ANN}]\n  go: [{ANN}]\n  ship: [{ANN}]\n"
                                  f"agents: [{MANDATELY.id}, {OPS.id}]\n")
    return policy.load(d)


def run(pol, led, board, src, n: float, first: bool = False, reg=None, conf=SETTINGS) -> watch.PassResult:
    board.clock = mins(n)
    return watch.run_once(pol, led, board, start=mins(-5) if first else None, now=mins(n), alerts=src,
                          incident=conf, roles=reg)


def rows(led):
    return incidents.incidents(led)


def test_a_test_alert_files_one_incident_one_issue_for_ops_and_one_triage_note(pol):
    src, board, led = FakeAlerts(), Board(), SQLiteLedger()
    src.now = [alert()]
    r = run(pol, led, board, src, 0, first=True)
    assert r.incidents == 1 and r.unfiled == []
    [inc] = rows(led)
    assert (inc.kind, inc.state, inc.data["issue"], inc.refs) == ("incident", "triaging", "WX-100", ["board:WX-100"])
    [filed] = board.filed
    assert filed["assignee"] == OPS.id and filed["project"] == "Operations"
    assert filed["title"] == "Incident: High error rate (production)"
    [(ref, note, mention)] = board.posted
    assert ref == "WX-100" and mention == [] and note.startswith("Triage note: High error rate fired.")
    assert GUIDE in note and "Read production and change nothing." in note and "Severity: critical" in note
    assert "16 November 2026, 08:57 UTC" in note and "environment=production" in note and "move this issue to done" in note
    for n in (1, 2):                                  # later passes, the same alert still firing
        run(pol, led, board, src, n)
    run(pol, led, board, src, 2)                     # a re-read at the same time
    restarted = Board()
    restarted.held = board.held
    run(pol, led, restarted, src, 3)                 # a restart: a new board connection on the same ledger
    assert len(rows(led)) == 1 and len(board.filed) == 1 and len(board.posted) == 1
    assert restarted.filed == [] and restarted.posted == []
    events = [t.event for t in led.transitions(inc.id)]
    assert len(events) == len(set(events))


def test_a_restart_on_the_same_ledger_file_files_nothing_new(pol, tmp_path):
    src, board = FakeAlerts(), Board()
    src.now = [alert()]
    run(pol, SQLiteLedger(tmp_path / "l.db"), board, src, 0, first=True)
    run(pol, SQLiteLedger(tmp_path / "l.db"), board, src, 1)
    assert len(board.filed) == 1 and len(board.posted) == 1


def test_it_stops_firing_after_quiet_passes_then_fires_again_on_the_same_issue(pol):
    src, board, led = FakeAlerts(), Board(), SQLiteLedger()
    src.now = [alert()]
    run(pol, led, board, src, 0, first=True)
    src.now = []
    run(pol, led, board, src, 1)
    assert rows(led)[0].state == "triaging"           # one quiet pass is not enough
    run(pol, led, board, src, 2)
    run(pol, led, board, src, 2)                      # a re-read at the same time counts once
    [inc] = rows(led)
    assert inc.state == "resolved" and inc.data["quiet"] == 2
    assert board.posted[-1][1].startswith("High error rate stopped firing") and len(board.posted) == 2
    src.now = [alert(start=4)]
    run(pol, led, board, src, 5)
    [inc] = rows(led)
    assert inc.state == "triaging" and len(board.filed) == 1
    assert board.posted[-1][0] == "WX-100" and "fired again at 16 November 2026, 09:04 UTC" in board.posted[-1][1]
    run(pol, led, board, src, 6)
    assert len(board.posted) == 3


def test_a_failed_or_empty_read_resolves_nothing(pol):
    src, board, led = FakeAlerts(), Board(), SQLiteLedger()
    src.now = [alert()]
    run(pol, led, board, src, 0, first=True)
    src.fail = True
    for n in (1, 2, 3):
        r = run(pol, led, board, src, n)
        assert any("503" in f for f in r.unfiled)
    assert rows(led)[0].state == "triaging"
    src.fail, src.now, src.rules = False, [], 0       # the source answers, with no rules at all
    for n in (4, 5, 6):
        run(pol, led, board, src, n)
    assert rows(led)[0].state == "triaging" and len(board.posted) == 1


def test_closing_the_issue_closes_the_incident_and_a_refire_opens_a_new_one_linking_it(pol):
    src, board, led = FakeAlerts(), Board(), SQLiteLedger()
    src.now = [alert()]
    run(pol, led, board, src, 0, first=True)
    board.status("WX-100", "done", mins(3))
    run(pol, led, board, src, 4)
    [old] = rows(led)
    assert (old.state, old.outcome) == ("closed", "done")
    run(pol, led, board, src, 5)                      # still the same firing: closed while it fires, nothing new
    assert len(rows(led)) == 1
    src.now = []
    run(pol, led, board, src, 6)
    src.now = [alert(start=7)]
    run(pol, led, board, src, 8)
    old, new = rows(led)
    assert new.refs[1:] == [old.id] and new.data["previous"] == "WX-100" and new.state == "triaging"
    assert board.filed[-1]["key"] == "WX-101" and "It fired before: WX-100." in board.filed[-1]["description"]
    assert "It fired before: WX-100." in board.posted[-1][1]


def test_an_alert_that_fired_and_cleared_between_passes_is_still_filed(pol):
    src, board, led = FakeAlerts(), Board(), SQLiteLedger()
    run(pol, led, board, src, 0, first=True)
    src.between = [alert(start=1, end=2)]
    run(pol, led, board, src, 5)
    run(pol, led, board, src, 6)                      # its end is in the overlap of the next read: nothing new
    [inc] = rows(led)
    assert inc.data["cleared"] == mins(2).isoformat() and len(board.filed) == 1
    assert "It stopped firing at 16 November 2026, 09:02 UTC, before Mandately read it." in board.posted[0][1]


def test_the_end_of_a_firing_a_pass_saw_is_not_a_new_one(pol):
    src, board, led = FakeAlerts(), Board(), SQLiteLedger()
    src.now = [alert(start=-3)]
    run(pol, led, board, src, 0, first=True)
    board.status("WX-100", "done", mins(1))
    src.now = []
    src.between = [Alert(key=alert().key, name="High error rate", started=None, ended=mins(2))]  # its exit only
    run(pol, led, board, src, 5)
    run(pol, led, board, src, 6)
    assert len(rows(led)) == 1 and len(board.filed) == 1


def test_a_smoke_test_closes_itself(pol):
    src, board, led = FakeAlerts(), Board(), SQLiteLedger()
    src.now = [alert(key="smoke", name="Smoke test", labels={"smoke_test": "true"})]
    run(pol, led, board, src, 0, first=True)
    [inc] = rows(led)
    assert (inc.state, inc.outcome) == ("closed", "smoke test")
    assert board.filed[0]["assignee"] is None and board.closed == ["WX-100"]
    assert "This is a smoke test" in board.posted[0][1]
    run(pol, led, board, src, 1)                      # it still fires: the same firing, nothing new
    assert len(board.filed) == 1 and len(rows(led)) == 1


def retired(tmp_path: Path) -> list:
    d = tmp_path / "team"
    (d / "roles").mkdir(parents=True)
    (d / "roles" / "ops.md").write_text("---\nname: Ops\nretired: true\n---\n")
    return roles.load(d)


def test_with_ops_retired_the_issue_opens_unassigned_and_the_owner_is_asked_once(pol, tmp_path):
    src, board, led = FakeAlerts(), Board(), SQLiteLedger()
    src.now = [alert()]
    reg = retired(tmp_path)
    run(pol, led, board, src, 0, first=True, reg=reg)
    [inc] = rows(led)
    assert inc.state == "waiting" and board.filed[0]["assignee"] is None
    note, ask = board.posted
    child = board.filed[1]                            # the ask's own sub-issue, assigned to the owner (STK-3354)
    assert (child["key"], child["parent"], child["assignee"]) == ("WX-101", "WX-100", ANN)
    assert ask[0] == "WX-101" and ask[2] == [] and ask[1].startswith("ASK (owner): The incident High error rate")
    assert "retired" in ask[1] and "assign WX-100 to whoever triages it" in ask[1]
    for n in (1, 2):
        run(pol, led, board, src, n, reg=reg)
    assert len(board.posted) == 2
    asked = led.get(inc.data["ask"])
    assert asked.state == "open" and asked.refs == ["board:WX-100", "board:WX-101"]
    board.held.append(Event("board", "issue.assigned", mins(3), "WX-100", Actor(ANN, "Ann"),
                            {"assignee": ANN, "assignee_type": "person"}, id="WX-100:assigned"))
    run(pol, led, board, src, 4, reg=reg)
    assert rows(led)[0].state == "triaging" and led.get(inc.data["ask"]).state == "moved"


def test_ops_done_by_mandately_or_an_agent_the_board_lacks_is_no_agent(pol, tmp_path):
    d = tmp_path / "team"
    (d / "roles").mkdir(parents=True)
    (d / "roles" / "ops.md").write_text("---\nname: Ops\ndoes: Reads production.\nmay: [read]\nidentity: mandately\n"
                                        "---\nMandately itself.\n")
    assert incidents.ops_agent(roles.load(d), Board())[0] is None
    assert "no agent of that name" in incidents.ops_agent(roles.pack(), Board(agents=()))[1]
    assert incidents.ops_agent(roles.pack(), Board()) == (OPS.id, None)


def test_stk_4601_an_ops_agent_named_with_its_model_is_the_ops_agent(pol):
    """`Ops (Claude Opus 5.5)` on the board is the Ops role's agent (STK-3765): ops_agent compared the whole name."""
    named = Actor(OPS.id, "Ops (Claude Opus 5.5)", "agent")
    assert incidents.ops_agent(roles.pack(), Board(agents=(named,))) == (OPS.id, None)


def test_with_writes_off_rows_are_recorded_and_nothing_is_posted(pol):
    src, board, led = FakeAlerts(), Board(writes=False), SQLiteLedger()
    src.now = [alert()]
    run(pol, led, board, src, 0, first=True)
    run(pol, led, board, src, 1)
    [inc] = rows(led)
    assert (inc.state, inc.data["issue"]) == ("open", None) and board.filed == [] and board.posted == []
    found = {f.kind: f for f in health.check(pol, led, mins(2), mins(-60))}
    assert found["untriaged"].units == [inc.id]
    assert core_lines.health_line(found["untriaged"], mins(2), 24).startswith("Incidents with no triage note")
    board.writes = True                               # writes on later: filed while it still fires
    run(pol, led, board, src, 2)
    assert len(board.filed) == 1 and rows(led)[0].state == "triaging"
    assert "untriaged" not in {f.kind for f in health.check(pol, led, mins(3), mins(-60))}


def test_a_refused_filing_is_tried_again_and_filed_once(pol):
    src, board, led = FakeAlerts(), Board(), SQLiteLedger()
    src.now = [alert()]
    board.refuse_file = True
    r = run(pol, led, board, src, 0, first=True)
    assert r.unfiled and board.filed == []
    board.refuse_file = False
    run(pol, led, board, src, 1)
    run(pol, led, board, src, 2)
    assert len(board.filed) == 1 and len(board.posted) == 1


def test_a_filing_whose_metadata_failed_keeps_its_key_and_files_once(pol):
    conf = incidents.Settings("memory", project="Operations", triage=GUIDE, metadata={"impact": "E"})
    src, board, led = FakeAlerts(), Board(), SQLiteLedger()
    src.now = [alert()]
    board.metadata_fails, board.refuse_metadata = 1, True
    r = run(pol, led, board, src, 0, first=True, conf=conf)      # the issue is filed, then its metadata fails
    [inc] = rows(led)
    assert (inc.state, inc.data["issue"], inc.data["unset"]) == ("triaging", "WX-100", {"impact": "E"})
    assert [u for u in r.unfiled if "WX-100" in u and "impact" in u] and len(board.posted) == 1
    r = run(pol, led, board, src, 1, conf=conf)                  # still failing: tried again on the same issue
    assert [u for u in r.unfiled if "WX-100" in u] and board.set == []
    board.refuse_metadata = False
    r = run(pol, led, board, src, 2, conf=conf)                  # a clean pass sets it on WX-100
    assert r.unfiled == [] and board.set == [("WX-100", {"impact": "E"})] and "unset" not in rows(led)[0].data
    run(pol, led, board, src, 3, conf=conf)
    assert [(f["key"], f["assignee"]) for f in board.filed] == [("WX-100", OPS.id)]
    assert len(board.set) == 1 and len(board.posted) == 1


def test_an_incident_past_its_timeout_gets_one_ask(pol, tmp_path):
    d = tmp_path / "late"
    shutil.copytree(PACKS / "default", d)
    (d / "people.yml").write_text(f"owner: [{ANN}]\nagents: [{MANDATELY.id}, {OPS.id}]\n")
    life = (d / "lifecycle.yml").read_text().replace("triaging: {owner: owner, category: started}", "triaging: {owner: owner, timeout_h: 1}")
    (d / "lifecycle.yml").write_text(life)
    late = policy.load(d)
    src, board, led = FakeAlerts(), Board(), SQLiteLedger()
    src.now = [alert()]
    run(late, led, board, src, 0, first=True)
    run(late, led, board, src, 30)
    assert len(board.posted) == 1
    run(late, led, board, src, 70)
    [w] = timeouts.late(late, led, mins(70))
    assert w.row.kind == "incident"
    ask = board.posted[-1]
    assert ask[0] == "WX-101" and ask[1].startswith("ASK (owner): The incident High error rate on WX-100 has waited")
    run(late, led, board, src, 80)
    assert len(board.posted) == 2


def test_the_fake_source_conforms():
    src = FakeAlerts()
    src.now = [alert()]
    src.between = [alert(key="disk", start=1, end=2)]
    assert check_alerts(src, T0, mins(60)) == []


def test_a_malformed_incident_block_is_refused_naming_the_file_and_key(tmp_path):
    for block, said in (("incident:\n  states:\n    open: {}\n", "lifecycle.yml: incident.states: `triaging` is missing"),
                        ("incident:\n  states: {open: {}, triaging: {}, waiting: {}, resolved: {}, closed: {}, "
                         "late: {}}\n", "`late` is not one of an incident's states"),
                        ("incident:\n  states: {open: {timeout_h: 0}, triaging: {}, waiting: {}, resolved: {}, "
                         "closed: {terminal: true}}\n", "incident.states.open.timeout_h is a number of hours"),
                        ("incident:\n  states: {open: {}, triaging: {}, waiting: {}, resolved: {}, closed: {}}\n",
                         "incident.states.closed: only `closed` is terminal"),
                        ("incident:\n  states: {open: {who: x}, triaging: {}, waiting: {}, resolved: {}, "
                         "closed: {terminal: true}}\n", "incident.states.open: `who` is not a key here")):
        d = tmp_path / str(abs(hash(block)))
        shutil.copytree(PACKS / "default", d)
        life = (d / "lifecycle.yml").read_text()
        start = life.index("incident:")
        end = life.index("# How your board")
        (d / "lifecycle.yml").write_text(life[:start] + block + "\n" + life[end:])
        with pytest.raises(policy.PolicyError, match=said.replace("(", r"\(").replace(")", r"\)")):
            policy.load(d)


def test_a_file_without_the_block_takes_the_default_states(tmp_path):
    d = tmp_path / "old"
    shutil.copytree(PACKS / "default", d)
    life = (d / "lifecycle.yml").read_text()
    (d / "lifecycle.yml").write_text(life[:life.index("# The states an incident")] + life[life.index("# How your board"):])
    assert list(policy.load(d).incident_states) == list(policy.INCIDENT_STATES)


def test_the_incident_settings_are_checked():
    assert incidents.settings("grafana", {"resolve_after": 3, "metadata": {"impact": "E"}}).metadata == {"impact": "E"}
    for bad, said in (({"resolve_after": 0}, "resolve_after"), ({"triage": ""}, "triage"),
                      ({"metadata": ["x"]}, "metadata"), ({"project": 3}, "project")):
        with pytest.raises(ValueError, match=said):
            incidents.settings("grafana", bad)


# --- how often a team hears of an alert: down_after, reask_min, reopen_min, refire_new_h, max_open (STK-3337) ------
def keyed(**kw) -> incidents.Settings:
    return incidents.Settings("memory", project="Operations", triage=GUIDE, **kw)


class Reopening(Board):
    """A board that also gives an issue to an agent (moving it to todo in the same write) and moves it, as Multica's
    `assign` and `move_issue` do, and says so in its events."""
    capabilities = Board.capabilities | frozenset({"issues", "runs"})

    def __init__(self, *a, **kw) -> None:
        super().__init__(*a, **kw)
        self.assigned: list[tuple[str, str]] = []
        self.moved: list[tuple[str, str]] = []

    def assign(self, ref, agent):
        self.assigned.append((ref, agent))
        self.held.append(Event("board", "issue.status", self.clock, ref, MANDATELY, {"from": "done", "to": "todo"},
                               id=f"{ref}:status:todo:{self.clock.isoformat()}"))

    def statuses(self):
        return [{"key": "backlog", "category": "backlog"}, {"key": "todo", "category": "todo"}]

    def move_issue(self, ref, status):
        self.moved.append((ref, status))
        self.held.append(Event("board", "issue.status", self.clock, ref, MANDATELY, {"from": "done", "to": status},
                               id=f"{ref}:status:{status}:{self.clock.isoformat()}"))


def test_the_five_keys_are_read_checked_and_default_to_today():
    conf = incidents.settings("probe", {})
    assert (conf.down_after, conf.reask_min, conf.reopen_min, conf.refire_new_h, conf.max_open) == (1, None, None, None,
                                                                                                    None)
    assert conf == incidents.Settings("probe")
    conf = incidents.settings("probe", {"down_after": 3, "reask_min": 30, "reopen_min": 30, "refire_new_h": 6,
                                        "max_open": 3})
    assert (conf.down_after, conf.reask_min, conf.reopen_min, conf.refire_new_h, conf.max_open) == (3, 30, 30, 6, 3)
    assert incidents.settings("grafana", {"refire_new_h": 0.5, "reask_min": None}).refire_new_h == 0.5
    for bad in ({"down_after": 0}, {"down_after": None}, {"reask_min": 0}, {"reask_min": True}, {"reopen_min": "30"},
                {"refire_new_h": 0}, {"refire_new_h": "6h"}, {"max_open": -1}, {"max_open": 2.5}):
        with pytest.raises(ValueError, match=f"alerts.{next(iter(bad))}"):
            incidents.settings("grafana", bad)
    assert {"down_after", "reask_min", "reopen_min", "refire_new_h", "max_open"} <= set(incidents.SETTINGS)


def test_down_after_opens_an_incident_only_after_that_many_passes_in_a_row_with_the_alert(pol):
    src, board, led = FakeAlerts(), Board(), SQLiteLedger()
    src.now = [alert()]
    run(pol, led, board, src, 0, first=True, conf=keyed())          # the default, 1: the first pass opens it
    assert len(rows(led)) == 1 and led.marks(incidents.DOWN) == {}   # and keeps no count
    src, board, led, conf = FakeAlerts(), Board(), SQLiteLedger(), keyed(down_after=3)
    src.now = [alert()]
    run(pol, led, board, src, 0, first=True, conf=conf)
    run(pol, led, board, src, 1, conf=conf)
    run(pol, led, board, src, 1, conf=conf)                          # a re-read at the same time counts once
    src.fail = True
    run(pol, led, board, src, 2, conf=conf)                          # a failed read neither counts nor ends the run
    src.fail, src.now = False, []
    run(pol, led, board, src, 3, conf=conf)                          # the source answers without it: the run ends
    assert rows(led) == [] and board.filed == [] and led.marks(incidents.DOWN) == {}
    src.now = [alert(start=4)]
    for n in (4, 5):
        run(pol, led, board, src, n, conf=conf)
    assert rows(led) == []
    run(pol, led, board, src, 6, conf=conf)                          # the third pass in a row
    [inc] = rows(led)
    assert inc.state == "triaging" and len(board.filed) == 1
    src.now = []
    run(pol, led, board, src, 7, conf=conf), run(pol, led, board, src, 8, conf=conf)
    assert rows(led)[0].state == "resolved"
    src.now = [alert(start=9)]                                       # firing again wakes it only after 3 passes too
    run(pol, led, board, src, 9, conf=conf), run(pol, led, board, src, 10, conf=conf)
    assert rows(led)[0].state == "resolved"
    run(pol, led, board, src, 11, conf=conf)
    assert rows(led)[0].state == "triaging" and len(board.filed) == 1
    src.now, src.between = [], [alert(key="disk", start=12, end=12.5)]    # fired and cleared between two passes:
    run(pol, led, board, src, 13, conf=conf)                         # seen firing on no pass, so it opens nothing
    assert [r.data["key"] for r in rows(led)] == [alert().key]


def test_reask_min_asks_the_owner_again_while_nobody_triages_the_incident(pol, tmp_path):
    reg = retired(tmp_path)
    src, board, led = FakeAlerts(), Board(), SQLiteLedger()
    src.now = [alert()]
    for n in (0, 30, 90):                                            # the default: asked once
        run(pol, led, board, src, n, first=n == 0, reg=reg, conf=keyed())
    assert sum(p[1].startswith("ASK") for p in board.posted) == 1
    assert "Nobody is asked again about it." in board.posted[1][1]
    src, board, led, conf = FakeAlerts(), Board(), SQLiteLedger(), keyed(reask_min=30)
    src.now = [alert()]
    run(pol, led, board, src, 0, first=True, reg=reg, conf=conf)
    [inc] = rows(led)
    first = inc.data["ask"]
    assert "you are asked again in 30 minutes while it fires" in board.posted[-1][1]
    src.now = [alert(summary="5xx above 9%")]
    run(pol, led, board, src, 29, reg=reg, conf=conf)
    assert len(board.posted) == 2
    run(pol, led, board, src, 30, reg=reg, conf=conf)
    run(pol, led, board, src, 30, reg=reg, conf=conf)                # a re-read at the same time asks once
    assert len(board.posted) == 3
    again = board.posted[-1]
    assert again[0] == "WX-102" and again[2] == [] and board.filed[-1]["assignee"] == ANN
    assert again[1].startswith("ASK (owner): The incident High error rate on WX-100 still has nobody to triage it.")
    assert "Still firing at 16 November 2026, 09:30 UTC" in again[1] and "It fired 1 time since it opened." in again[1]
    inc = rows(led)[0]
    assert led.get(first).state == "repeated" and led.get(inc.data["ask"]).state == "open" and inc.data["ask"] != first
    assert "repeated_asks" not in [f.kind for f in health.check(pol, led, mins(31), since=mins(-60))]    # counted once
    board.held.append(Event("board", "issue.assigned", mins(40), "WX-100", Actor(ANN, "Ann"),
                            {"assignee": ANN, "assignee_type": "person"}, id="WX-100:assigned"))
    run(pol, led, board, src, 41, reg=reg, conf=conf)
    run(pol, led, board, src, 75, reg=reg, conf=conf)                # someone triages it now: nobody is asked
    assert sum(p[1].startswith("ASK") for p in board.posted) == 2
    assert led.get(rows(led)[0].data["ask"]).state == "moved"


def test_reask_min_stops_once_the_incident_stops_firing(pol, tmp_path):
    reg = retired(tmp_path)
    src, board, led, conf = FakeAlerts(), Board(), SQLiteLedger(), keyed(reask_min=30)
    src.now = [alert()]
    run(pol, led, board, src, 0, first=True, reg=reg, conf=conf)
    src.now = []
    run(pol, led, board, src, 1, reg=reg, conf=conf), run(pol, led, board, src, 2, reg=reg, conf=conf)
    assert rows(led)[0].state == "resolved"
    run(pol, led, board, src, 60, reg=reg, conf=conf)
    assert sum(p[1].startswith("ASK") for p in board.posted) == 1


def test_reopen_min_reopens_an_incident_that_fires_again_soon_after_its_close(pol):
    src, board, led, conf = FakeAlerts(), Reopening(), SQLiteLedger(), keyed(reopen_min=30)
    src.now = [alert()]
    run(pol, led, board, src, 0, first=True, conf=conf)
    board.status("WX-100", "done", mins(3))
    src.now = []
    run(pol, led, board, src, 4, conf=conf)
    assert rows(led)[0].state == "closed"
    src.now = [alert(start=10)]
    run(pol, led, board, src, 11, conf=conf)                         # 8 minutes after the close: flapping
    [inc] = rows(led)
    assert inc.state == "triaging" and inc.closed is None and len(board.filed) == 1
    assert board.assigned == [("WX-100", OPS.id)]
    note = board.posted[-1]
    assert note[0] == "WX-100" and "fired again at 16 November 2026, 09:10 UTC" in note[1]
    assert "8 min after this incident closed, so it is flapping" in note[1]
    for n in (12, 13):
        run(pol, led, board, src, n, conf=conf)                      # the board's row still says done until it reads
    assert rows(led)[0].state == "triaging" and len(board.assigned) == 1 and len(board.posted) == 2
    assert [t.rule for t in led.transitions(inc.id)].count("incident.reopened") == 1
    board.status("WX-100", "done", mins(20))                         # closed again: it closes
    run(pol, led, board, src, 21, conf=conf)
    assert rows(led)[0].state == "closed"
    src.now = []
    run(pol, led, board, src, 22, conf=conf)
    src.now = [alert(start=60)]
    run(pol, led, board, src, 61, conf=conf)                         # 41 minutes after: a new incident
    old, new = rows(led)
    assert old.state == "closed" and new.data["previous"] == "WX-100" and board.filed[-1]["key"] == "WX-101"


def test_without_reopen_min_a_firing_soon_after_the_close_opens_a_new_incident(pol):
    src, board, led = FakeAlerts(), Reopening(), SQLiteLedger()
    src.now = [alert()]
    run(pol, led, board, src, 0, first=True, conf=keyed())
    board.status("WX-100", "done", mins(3))
    src.now = []
    run(pol, led, board, src, 4, conf=keyed())
    src.now = [alert(start=5)]
    run(pol, led, board, src, 6, conf=keyed())
    assert len(rows(led)) == 2 and board.assigned == [] and board.filed[-1]["key"] == "WX-101"


def test_reopen_min_with_nobody_to_triage_moves_the_issue_to_todo_and_asks_again(pol, tmp_path):
    reg = retired(tmp_path)
    src, board, led, conf = FakeAlerts(), Reopening(), SQLiteLedger(), keyed(reopen_min=30)
    src.now = [alert()]
    run(pol, led, board, src, 0, first=True, reg=reg, conf=conf)
    first = rows(led)[0].data["ask"]
    board.status("WX-100", "done", mins(3))
    src.now = []
    run(pol, led, board, src, 4, reg=reg, conf=conf)
    assert led.get(first).state == "moved"
    src.now = [alert(start=10)]
    run(pol, led, board, src, 11, reg=reg, conf=conf)
    [inc] = rows(led)
    assert inc.state == "waiting" and board.moved == [("WX-100", "todo")] and board.assigned == []
    ask = led.get(inc.data["ask"])
    assert ask.id != first and ask.state == "open" and board.posted[-1][1].startswith("ASK (owner)")


def test_refire_new_h_opens_a_new_incident_once_the_old_one_stopped_long_ago(pol):
    src, board, led = FakeAlerts(), Board(), SQLiteLedger()
    src.now = [alert()]
    run(pol, led, board, src, 0, first=True, conf=keyed())
    src.now = []
    run(pol, led, board, src, 1, conf=keyed()), run(pol, led, board, src, 2, conf=keyed())
    src.now = [alert(start=600)]
    run(pol, led, board, src, 601, conf=keyed())                     # the default: fired again, however late
    assert len(rows(led)) == 1 and rows(led)[0].state == "triaging" and len(board.filed) == 1
    src, board, led, conf = FakeAlerts(), Board(), SQLiteLedger(), keyed(refire_new_h=6)
    src.now = [alert()]
    run(pol, led, board, src, 0, first=True, conf=conf)
    src.now = []
    run(pol, led, board, src, 1, conf=conf), run(pol, led, board, src, 2, conf=conf)
    assert rows(led)[0].data["resolved_at"] == mins(2).isoformat()
    src.now = [alert(start=300)]
    run(pol, led, board, src, 301, conf=conf)                        # within 6 hours: fired again
    assert len(rows(led)) == 1 and rows(led)[0].state == "triaging"
    src.now = []
    run(pol, led, board, src, 302, conf=conf), run(pol, led, board, src, 303, conf=conf)
    src.now = [alert(start=303 + 6 * 60)]
    run(pol, led, board, src, 304 + 6 * 60, conf=conf)               # 6 hours after it stopped: a new incident
    old, new = rows(led)
    assert old.state == "resolved" and new.state == "triaging" and new.refs[1:] == [old.id]
    assert new.data["previous"] == "WX-100" and board.filed[-1]["key"] == "WX-101"
    assert "It fired before: WX-100." in board.filed[-1]["description"]
    run(pol, led, board, src, 305 + 6 * 60, conf=conf)
    assert len(rows(led)) == 2 and len(board.filed) == 2


def test_max_open_opens_a_burst_as_one_incident_that_lists_its_alerts(pol):
    many = [alert(key=f"e{i}", name=f"Error {i}") for i in range(4)]
    src, board, led = FakeAlerts(), Board(), SQLiteLedger()
    src.now = many
    run(pol, led, board, src, 0, first=True, conf=keyed())          # the default: one incident each
    assert len(rows(led)) == 4 and len(board.filed) == 4
    src, board, led, conf = FakeAlerts(), Board(), SQLiteLedger(), keyed(max_open=3)
    src.now = many
    r = run(pol, led, board, src, 0, first=True, conf=conf)
    [burst] = rows(led)
    assert r.incidents == 1 and burst.data["keys"] == ["e0", "e1", "e2", "e3"] and burst.state == "triaging"
    assert board.filed[0]["title"] == "Incident: A burst of 4 memory alerts"
    note = board.posted[0][1]
    assert note.startswith("Triage note: A burst of 4 memory alerts fired.")
    assert all(f"- Error {i} (critical): 5xx above 2% for 5 minutes" in note for i in range(4))
    run(pol, led, board, src, 1, conf=conf)                          # still firing: nothing new
    assert len(rows(led)) == 1 and len(board.filed) == 1
    src.now = many[:1]
    run(pol, led, board, src, 2, conf=conf), run(pol, led, board, src, 3, conf=conf)
    assert rows(led)[0].state == "triaging"                          # one of its alerts still fires
    src.now = []
    run(pol, led, board, src, 4, conf=conf), run(pol, led, board, src, 5, conf=conf)
    assert rows(led)[0].state == "resolved"
    src.now = [alert(key="e2", name="Error 2", start=6)]
    run(pol, led, board, src, 7, conf=conf)                          # one of them fires again: on the burst
    assert len(rows(led)) == 1 and rows(led)[0].state == "triaging"
    assert board.posted[-1][1].startswith("A burst of 4 memory alerts fired again at")
    src.now = [alert(key=f"n{i}", name=f"New {i}") for i in range(3)]
    run(pol, led, board, src, 8, conf=conf)                          # 3 at once is not more than 3: each its own
    assert len(rows(led)) == 4 and len(board.filed) == 4


def test_with_every_key_set_a_test_alert_opens_its_incident_and_closing_the_issue_closes_it(pol):
    conf = keyed(down_after=2, reask_min=30, reopen_min=30, refire_new_h=6, max_open=3)
    src, board, led = FakeAlerts(), Reopening(), SQLiteLedger()
    src.now = [alert(key="smoke", name="Smoke test", labels={"smoke_test": "true"}), alert()]
    run(pol, led, board, src, 0, first=True, conf=conf)
    assert rows(led) == []
    run(pol, led, board, src, 1, conf=conf)
    smoke, inc = sorted(rows(led), key=lambda r: r.data["key"] != "smoke")
    assert (smoke.state, smoke.outcome) == ("closed", "smoke test") and board.closed == [smoke.data["issue"]]
    assert inc.state == "triaging"
    board.status(inc.data["issue"], "done", mins(2))
    run(pol, led, board, src, 3, conf=conf)
    closed = next(r for r in rows(led) if r.id == inc.id)
    assert (closed.state, closed.outcome) == ("closed", "done") and board.assigned == []


# --- the command line's wiring -------------------------------------------------------------------------------------
# --- resolving at the source (STK-4423) ------------------------------------------------------------------------------
class Resolving(FakeAlerts):
    """A source that offers a resolve (adapters.base Alerts `resolves`), as Sentry's does: each key it resolved, and a
    refusal on request."""
    resolves = True

    def __init__(self) -> None:
        super().__init__()
        self.resolved: list[str] = []
        self.refuse: str | None = None

    def resolve(self, key):
        if self.refuse:
            raise RuntimeError(self.refuse)
        self.resolved.append(key)
        return "in the next release"


def told(led):
    return said.standing(led, mins(10_000))


def test_closing_an_incident_as_done_resolves_its_alert_at_the_source_once(pol):
    src, board, led = Resolving(), Board(), SQLiteLedger()
    src.now = [alert()]
    run(pol, led, board, src, 0, first=True)
    run(pol, led, board, src, 1)
    assert src.resolved == []                                        # open: nothing resolved
    board.status("WX-100", "done", mins(3))
    run(pol, led, board, src, 4)
    [inc] = rows(led)
    assert (inc.state, inc.outcome) == ("closed", "done") and src.resolved == [alert().key]
    assert inc.data["at_source"] == {alert().key: "in the next release"}
    run(pol, led, board, src, 5)
    assert src.resolved == [alert().key]                             # once
    [t] = [t for t in led.transitions(inc.id) if t.rule == "incident.resolved_at_source"]
    assert "resolved at memory in the next release" in t.reason


def test_a_cancel_resolves_nothing_and_a_source_without_a_resolve_is_left_alone(pol):
    src, board, led = Resolving(), Board(), SQLiteLedger()
    src.now = [alert()]
    run(pol, led, board, src, 0, first=True)
    board.status("WX-100", "cancelled", mins(3))
    run(pol, led, board, src, 4)
    [inc] = rows(led)
    assert (inc.state, inc.outcome) == ("closed", "cancelled") and src.resolved == [] and told(led) == []
    plain, board, led = FakeAlerts(), Board(), SQLiteLedger()        # no resolve: closes as before, writes nothing
    plain.now = [alert()]
    run(pol, led, board, plain, 0, first=True)
    board.status("WX-100", "done", mins(3))
    run(pol, led, board, plain, 4)
    assert rows(led)[0].outcome == "done" and "at_source" not in rows(led)[0].data


def test_a_duplicate_follows_its_original_whose_close_as_done_resolves_both(pol):
    src, board, led = Resolving(), Board(), SQLiteLedger()
    a, b = alert("api"), alert("web")
    src.now = [a, b]
    run(pol, led, board, src, 0, first=True)
    assert [r.data["issue"] for r in rows(led)] == ["WX-100", "WX-101"]
    board.duplicate("WX-101", "WX-100", mins(3))
    run(pol, led, board, src, 4)
    first, second = rows(led)
    assert second.closed is None and second.data["issue"] == "WX-100" and second.data["duplicates"] == ["WX-101"]
    assert second.refs[0] == "board:WX-100" and src.resolved == []
    assert [t.rule for t in led.transitions(second.id)].count("incident.duplicate") == 1
    board.status("WX-100", "done", mins(5))
    run(pol, led, board, src, 6)
    assert [(r.state, r.outcome) for r in rows(led)] == [("closed", "done"), ("closed", "done")]
    assert sorted(src.resolved) == ["api", "web"]


def test_a_failed_resolve_is_tried_again_on_each_pass_and_said_once_after_its_streak(pol):
    src, board, led = Resolving(), Board(), SQLiteLedger()
    src.now = [alert()]
    run(pol, led, board, src, 0, first=True)
    board.status("WX-100", "done", mins(3))
    src.refuse = ("sentry: no write token, so nothing was resolved. Set SENTRY_RESOLVE_TOKEN, a token that may write "
                  "your organisation's issues")
    for n in (4, 20, 33):
        run(pol, led, board, src, n)
    assert src.resolved == [] and told(led) == []                    # under RESOLVE_FAIL_MIN: nothing said yet
    for n in (35, 40, 60):
        run(pol, led, board, src, n)
    [notice] = told(led)
    assert notice["count"] == 1 and notice["kind"] == "job.said" and "SENTRY_RESOLVE_TOKEN" in notice["detail"]
    assert notice["text"] == ("Resolving alerts at memory has failed since 16 November 2026, 09:04 UTC. Alerts of "
                              "incidents closed as done still unresolved there: 1.")
    src.refuse = None
    run(pol, led, board, src, 61)
    assert src.resolved == [alert().key]
    assert [d["text"] for d in told(led)][1].startswith("Resolving alerts at memory works again")
    assert led.marks(incidents.RESOLVING) == {}


def test_a_short_failing_streak_says_nothing_and_writes_off_resolve_nothing(pol):
    src, board, led = Resolving(), Board(), SQLiteLedger()
    src.now = [alert()]
    run(pol, led, board, src, 0, first=True)
    board.status("WX-100", "done", mins(3))
    board.writes = False
    run(pol, led, board, src, 4)
    assert src.resolved == []                                        # the watch week writes nothing
    board.writes = True
    src.refuse = "503 from the source"
    run(pol, led, board, src, 5)
    src.refuse = None
    run(pol, led, board, src, 6)
    assert src.resolved == [alert().key] and told(led) == [] and led.marks(incidents.RESOLVING) == {}


def test_an_alert_a_later_incident_took_is_left_to_that_one(pol):
    src, board, led = Resolving(), Board(), SQLiteLedger()
    src.now = [alert()]
    run(pol, led, board, src, 0, first=True)
    board.status("WX-100", "done", mins(3))
    src.refuse = "503 from the source"
    run(pol, led, board, src, 4)
    src.now = []
    run(pol, led, board, src, 6)
    src.now = [alert(start=7)]
    run(pol, led, board, src, 8)                                     # it fired again: a new incident has it
    src.refuse = None
    run(pol, led, board, src, 9)
    old, new = rows(led)
    assert new.closed is None and src.resolved == [] and "at_source" not in old.data
    board.status("WX-101", "done", mins(10))
    run(pol, led, board, src, 11)
    assert src.resolved == [alert().key] and list(rows(led)[1].data["at_source"]) == [alert().key]


def test_a_reopened_incident_resolves_again_when_it_closes_as_done_again(pol):
    src, board, led, conf = Resolving(), Reopening(), SQLiteLedger(), keyed(reopen_min=30)
    src.now = [alert()]
    run(pol, led, board, src, 0, first=True, conf=conf)
    board.status("WX-100", "done", mins(3))
    src.now = []
    run(pol, led, board, src, 4, conf=conf)
    assert src.resolved == [alert().key]
    src.now = [alert(start=10)]
    run(pol, led, board, src, 11, conf=conf)                         # flapping: reopened
    assert rows(led)[0].closed is None and "at_source" not in rows(led)[0].data
    board.status("WX-100", "done", mins(20))
    run(pol, led, board, src, 21, conf=conf)
    assert src.resolved == [alert().key, alert().key]


from test_cli import PACK as CLI_PACK, answers, board_facts, fake_sources, repo  # noqa: E402,F401 - fixtures


def test_mand_watch_reads_the_alerts_section_and_records_the_incident(repo, fake_sources, monkeypatch, capsys):
    import sys
    import types

    from mandately import cli
    from mandately.cli import init, local
    made = {}

    class Grafana(FakeAlerts):
        name = "grafana"

        def __init__(self, **cfg):
            super().__init__()
            made.update(cfg)
            self.now = [alert()]
    mod = types.ModuleType("mandately.adapters.grafana")
    mod.ADAPTER, mod.SETTINGS, mod.Grafana = "Grafana", ("url",), Grafana
    monkeypatch.setitem(sys.modules, "mandately.adapters.grafana", mod)
    d = repo / ".mandately"
    d.mkdir()
    for n, t in init.answered_files(CLI_PACK, answers(), board_facts()).items():
        (d / n).write_text(t)
    (d / "connections.yml").write_text((d / "connections.yml").read_text() + "alerts:\n  kind: grafana\n"
                                       "  url: https://grafana.example\n  triage: skills/triage/SKILL.md\n"
                                       "  resolve_after: 3\n")
    assert cli.main(["-C", str(repo), "watch", "--once", "--unmerged", "--since", "2026-10-12"]) == 0
    out = capsys.readouterr().out
    assert "Watching 1 board, 1 repository and the alerts in Grafana. Recording, changing nothing." in out
    assert made == {"url": "https://grafana.example"}            # the incident settings stay the core's
    led = SQLiteLedger(local.state_dir(repo) / "rehearsal" / "ledger.db")
    [inc] = incidents.incidents(led)
    assert (inc.state, inc.data["issue"]) == ("open", None)      # writes off: recorded, nothing posted
    conns = local.load_connections(d)
    assert local.connect_alerts(conns)[0][1] == incidents.Settings("grafana", triage="skills/triage/SKILL.md",
                                                                resolve_after=3)
    assert [r.name for r in local.roles(repo, unmerged=True)] == [r.name for r in roles.pack()]
    assert watch_lines._doing({"board": {"writes": True}, "alerts": {"kind": "grafana"}}) == "posting asks and filing incidents"


def test_the_alerts_section_needs_a_kind_and_a_board(tmp_path):
    from mandately.cli import local
    for text, said in (("alerts: {kind: grafana}\ngit: {kind: github, repos: [a/b]}\n", "needs a `board` too"),
                       ("board: {kind: multica, workspace: w}\nalerts: {url: x}\n", "`alerts.kind` names"),
                       ("board: {kind: multica, workspace: w}\nalerts: {kind: grafana, resolve_after: 0}\n",
                        "resolve_after")):
        (tmp_path / "connections.yml").write_text(text)
        with pytest.raises(local.CliError, match=said):
            local.connect_alerts(local.load_connections(tmp_path))


def test_several_sources_each_keep_their_own_incidents_settings_quiet_count_and_cursor(pol):
    """`alerts:` names a list of sources (STK-3042 M1): the operating team's probes, Sentry and Grafana in one watch. Each source
    reads with its own cursor and touches its own incidents only: one source's quiet pass never resolves another's
    incident, and each files with its own settings. The same key in two sources is two incidents."""
    grafana, probe = FakeAlerts(), FakeAlerts()
    grafana.name, probe.name = "grafana", "probe"
    pairs = [(grafana, incidents.Settings("grafana", project="Operations", triage=GUIDE)),
             (probe, incidents.Settings("probe", project="Probes", triage="skills/probe/SKILL.md"))]
    board, led = Board(), SQLiteLedger()
    led.set_cursor(incidents.CURSOR, mins(-1))          # one source's cursor from before: each source starts from it
    grafana.now, probe.now = [alert("errors")], [alert("errors", name="The api is down")]

    def go(n: float):
        board.clock = mins(n)
        return watch.run_once(pol, led, board, start=mins(-5) if n == 0 else None, now=mins(n), alerts=pairs)
    assert go(0).incidents == 2
    by = {r.data["source"]: r for r in rows(led)}
    assert set(by) == {"grafana", "probe"} and by["grafana"].id != by["probe"].id
    assert [f["project"] for f in board.filed] == ["Operations", "Probes"]
    assert led.cursor(f"{incidents.CURSOR}:grafana") == mins(0) == led.cursor(f"{incidents.CURSOR}:probe")
    grafana.now = []                                    # Grafana answers without it; the probe still fires
    go(1), go(2)
    by = {r.data["source"]: r for r in rows(led)}
    assert by["grafana"].state == "resolved" and by["probe"].state == "triaging" and by["probe"].data.get("quiet", 0) == 0
    probe.fail = True                                   # the probe's read fails: its incident stays, Grafana's is untouched
    for n in (3, 4, 5):
        r = go(n)
        assert any("503" in f for f in r.unfiled)
    by = {r.data["source"]: r for r in rows(led)}
    assert by["probe"].state == "triaging" and by["grafana"].state == "resolved"
    assert led.cursor(f"{incidents.CURSOR}:probe") == mins(2) and led.cursor(f"{incidents.CURSOR}:grafana") == mins(5)


def test_the_alerts_section_takes_a_list_of_sources_each_kind_once(tmp_path):
    from mandately.cli import local
    board = "board: {kind: multica, workspace: w}\n"
    (tmp_path / "connections.yml").write_text(board + "alerts:\n  - {kind: grafana, project: Ops}\n"
                                              "  - {kind: probe, probes: [https://x.example/], resolve_after: 3}\n")
    conns = local.load_connections(tmp_path)
    assert [(where, cfg["kind"]) for where, cfg in local.alerts_entries(conns["alerts"])] == [
        ("alerts[0]", "grafana"), ("alerts[1]", "probe")]
    built = []
    pairs = local.connect_alerts(conns, build=lambda section, cfg: built.append((section, cfg)) or cfg["kind"])
    assert [(src, conf.source, conf.project, conf.resolve_after) for src, conf in pairs] == [
        ("grafana", "grafana", "Ops", 2), ("probe", "probe", None, 3)]
    assert built[1] == ("alerts[1]", {"kind": "probe", "probes": ["https://x.example/"]})   # its own keys only
    (tmp_path / "connections.yml").write_text(board + "alerts: {kind: grafana}\n")
    [(src, conf)] = local.connect_alerts(local.load_connections(tmp_path), build=lambda section, cfg: cfg["kind"])
    assert (src, conf.source) == ("grafana", "grafana")                          # one source, as before
    for text, said in (("alerts: [{kind: grafana}, {kind: grafana}]\n", "names grafana twice"),
                       ("alerts: []\n", "lists no source"),
                       ("alerts: [{kind: grafana}, {url: x}]\n", "`alerts\\[1\\].kind` names")):
        (tmp_path / "connections.yml").write_text(board + text)
        with pytest.raises(local.CliError, match=said):
            local.connect_alerts(local.load_connections(tmp_path))


# --- the mark on a fix (STK-3007) ---------------------------------------------------------------------------------------
# Ops files the fix as its own issue with metadata `fixes_incident` naming the incident's issue, as the control plane's
# Ops agent does (control-plane agents/ops.md). The deploy live when the incident opened is the failed change, and the
# time to recover runs from the incident's opening to the deploy that shipped the fix.
DEV = Actor("dev", "Dev", "person")


def _git(pol, led, kind: str, ref: str, n: float, **data) -> None:
    from mandately.core import engine
    engine.apply(Event("git", kind, mins(n), ref, DEV, data), pol, led)


def _change(pol, led, n: int, opened: float, merged: float | None, sha: str, **data) -> None:
    _git(pol, led, "pr.opened", f"o/api#{n}", opened, paths=["a.py"], **data)
    if merged is not None:
        _git(pol, led, "pr.merged", f"o/api#{n}", merged, paths=["a.py"], sha=sha, **data)


def _deploy(pol, led, n: int, at: float, sha: str, previous: str | None = None) -> None:
    data = dict(repo="o/api", environment="production", sha=sha, state="success", commits=[{"sha": sha}])
    if previous:
        data.update(direction="ahead", previous_sha=previous)
    _git(pol, led, "deploy.finished", f"o/api/deployments/{n}", at, **data)


def _fix_issue(pol, led, key: str, n: float, incident: str) -> None:
    from mandately.core import engine
    engine.apply(Event("board", "issue.created", mins(n), key, OPS, {"title": "Fix the 5xx", "status": "todo",
                                                                    "metadata": {"fixes_incident": incident}}),
                 pol, led)


def _incident(pol, led) -> str:
    """One incident from an alert that started 3 minutes before T0, filed as WX-100, after a deploy an hour before."""
    _change(pol, led, 1, -120, -90, "m1")
    _deploy(pol, led, 1, -60, "m1")                                  # live when the alert fires
    src, board = FakeAlerts(), Board()
    src.now = [alert()]
    run(pol, led, board, src, 0, first=True)
    [inc] = rows(led)
    return inc.data["issue"]


WEEK = (T0 - timedelta(days=1), T0 + timedelta(days=6))


def test_a_fix_that_names_its_incident_fails_the_deploy_live_when_it_opened_and_times_recovery_from_it(pol):
    from mandately.core import metrics
    led = SQLiteLedger()
    issue = _incident(pol, led)
    assert incidents.MARK in board_note(pol, led) and issue in board_note(pol, led)     # the triage note says how
    _change(pol, led, 2, 10, 20, "m2")
    _deploy(pol, led, 2, 30, "m2", "m1")                     # an unrelated deploy before the fix: not the failed one
    _fix_issue(pol, led, "WX-9", 40, issue)
    _change(pol, led, 3, 45, 90, "m3", issue="WX-9")
    _deploy(pol, led, 3, 117, "m3", "m2")                    # ships the fix: 2 hours after the alert started
    d = metrics.dora(pol, led, *WEEK)
    assert (d["failed_deploys"], d["deploys_with_new_changes"], d["change_fail_rate"]) == (1, 3, 0.33)
    assert (d["recovery_median_h"], d["recovery_n"], d["unrecovered"]) == (2.0, 1, 0)
    assert (d["incidents"], d["incidents_fixed"], d["incidents_waiting"], d["open_because"]) == (1, 1, 0, None)
    [one] = d["by_incident"]
    assert (one["issue"], one["state"], one["failed_deploy"], one["fix_deploy"]) == (
        issue, "counted", "git:o/api/deployments/1", "git:o/api/deployments/3")
    assert one["why"] == "its fix o/api#3 shipped, so the deploy live when it opened failed"
    assert not d["change_fail_rate_is_floor"] and d["fix_marks_seen"] == 1
    # the next deploy's hotfix rule would have failed deploy 2; the incident names deploy 1 instead
    assert metrics.dora(pol, led, mins(0), WEEK[1])["failed_deploys"] == 0


def board_note(pol, led) -> str:
    [inc] = rows(led)
    return incidents.triage_note(inc, SETTINGS)


def test_an_incident_without_a_fix_leaves_the_fail_rate_and_recovery_open_and_says_why(pol):
    from mandately.core import metrics
    led = SQLiteLedger()
    issue = _incident(pol, led)

    def read():
        d = metrics.dora(pol, led, *WEEK)
        return d["change_fail_rate"], d["recovery_median_h"], d["incidents_waiting"], d["by_incident"][0]["why"]

    assert read() == (None, None, 1, "no change or issue names it as its fix yet")
    assert metrics.dora(pol, led, *WEEK)["open_because"] == \
        f"1 incident waits for its fix ({issue}: no change or issue names it as its fix yet)"
    _fix_issue(pol, led, "WX-9", 40, issue)
    assert read() == (None, None, 1, "its fix WX-9 has not merged yet")
    _change(pol, led, 3, 45, None, "m3", issue="WX-9")
    assert read() == (None, None, 1, "its fix o/api#3 has not merged yet")
    _git(pol, led, "pr.merged", "o/api#3", 90, paths=["a.py"], sha="m3", issue="WX-9")
    assert read() == (None, None, 1, "its fix o/api#3 merged and has not shipped yet")
    _deploy(pol, led, 3, 117, "m3", "m1")
    assert read() == (1.0 / 2, 2.0, 0, "its fix o/api#3 shipped, so the deploy live when it opened failed")


def test_an_incident_closed_with_no_fix_named_is_no_change_failure(pol):
    from mandately.core import engine, metrics
    led = SQLiteLedger()
    issue = _incident(pol, led)
    engine.apply(Event("board", "issue.status", mins(30), issue, Actor(ANN, "Ann"), {"from": "todo", "to": "done"}),
                 pol, led)
    run(pol, led, Board(), FakeAlerts(), 31)
    d = metrics.dora(pol, led, *WEEK)
    assert (d["incidents"], d["incidents_waiting"], d["failed_deploys"]) == (1, 0, 0)
    assert d["by_incident"][0]["state"] == "not counted"
    assert d["by_incident"][0]["why"] == "it closed with no fix named, so no change failure is counted"
    assert (d["change_fail_rate"], d["change_fail_rate_is_floor"]) == (None, True)    # no mark anywhere: no signal


def test_a_cancelled_fix_issue_waits_while_the_incident_is_open_and_is_not_counted_once_it_is_done(pol):
    from mandately.core import engine, metrics
    led = SQLiteLedger()
    issue = _incident(pol, led)
    _fix_issue(pol, led, "WX-9", 40, issue)
    engine.apply(Event("board", "issue.status", mins(50), "WX-9", OPS, {"from": "todo", "to": "cancelled"}), pol, led)
    d = metrics.dora(pol, led, *WEEK)
    assert (d["incidents_waiting"], d["change_fail_rate"], d["recovery_median_h"]) == (1, None, None)
    assert d["by_incident"][0]["why"] == "its fix WX-9 closed without merging and nothing else names it as its fix yet"
    engine.apply(Event("board", "issue.status", mins(60), issue, Actor(ANN, "Ann"), {"from": "todo", "to": "done"}),
                 pol, led)
    run(pol, led, Board(), FakeAlerts(), 61)
    d = metrics.dora(pol, led, *WEEK)
    assert (d["incidents"], d["incidents_waiting"], d["failed_deploys"], d["open_because"]) == (1, 0, 0, None)
    assert (d["by_incident"][0]["state"], d["by_incident"][0]["why"]) == ("not counted",
                                                                          "its fix WX-9 closed without merging")
    assert d["change_fail_rate"] == 0.0                     # the rate comes back once the incident is done


def test_an_open_incident_whose_fix_closed_unmerged_waits_until_a_fix_ships(pol):
    from mandately.core import metrics
    led = SQLiteLedger()
    _incident(pol, led)
    [inc] = rows(led)
    _change(pol, led, 3, 45, None, "m3", fixes_incident=inc.id)
    _git(pol, led, "pr.closed", "o/api#3", 60, paths=["a.py"], fixes_incident=inc.id)
    assert led.get("git:o/api#3").closed is not None and inc.closed is None
    d = metrics.dora(pol, led, *WEEK)
    assert (d["incidents_waiting"], d["change_fail_rate"], d["recovery_median_h"]) == (1, None, None)
    assert d["by_incident"][0]["state"] == "waiting"
    assert d["by_incident"][0]["why"] == "its fix o/api#3 closed without merging and nothing else names it as its fix yet"
    _change(pol, led, 4, 70, 90, "m4", fixes_incident=inc.id)
    _deploy(pol, led, 4, 117, "m4", "m1")
    d = metrics.dora(pol, led, *WEEK)
    assert (d["incidents_waiting"], d["incidents_fixed"], d["change_fail_rate"], d["recovery_median_h"]) == \
        (0, 1, 0.5, 2.0)


def test_the_mark_on_the_change_itself_and_a_mark_that_names_no_incident(pol):
    from mandately.core import metrics
    led = SQLiteLedger()
    issue = _incident(pol, led)
    [inc] = rows(led)
    _change(pol, led, 3, 45, 90, "m3", fixes_incident=inc.id)        # a forge that read a `Fixes-Incident:` trailer
    assert led.get("git:o/api#3").data["fixes_incident"] == inc.id
    _deploy(pol, led, 3, 117, "m3", "m1")
    d = metrics.dora(pol, led, *WEEK)
    assert (d["incidents_fixed"], d["failed_deploys"], d["recovery_median_h"]) == (1, 1, 2.0)
    assert incidents.find(rows(led), f"board:{issue.lower()}") == inc and incidents.find(rows(led), "WX-1") is None
    assert incidents.named({"fixes_incident": ["WX-1"], "metadata": {"fixes_incident": "WX-2, WX-1 WX-3"}}) == \
        ["WX-1", "WX-2", "WX-3"]
    other = SQLiteLedger()                                           # a name no incident on the ledger has
    _change(pol, other, 1, -120, -90, "m1")
    _deploy(pol, other, 1, -60, "m1")
    _change(pol, other, 2, 0, 20, "m2", fixes_incident="WX-77")
    _deploy(pol, other, 2, 30, "m2", "m1")
    d = metrics.dora(pol, other, *WEEK)
    assert (d["failed_deploys"], d["recovery_median_h"], d["fix_marks_seen"], d["incidents"]) == (1, 1.5, 1, 0)


def test_mand_report_reads_the_incident_and_its_fix(pol):
    """Done when (STK-3007): a fixture incident with its fix landed and shipped gives change fail rate and recovery in
    `mand report`; an incident without a fix leaves them open, and the report's data says why."""
    import json
    led = SQLiteLedger()
    issue = _incident(pol, led)
    data = json.loads(json.dumps(report_cli.report_data(pol, led, *WEEK, None), default=str))
    text = report_cli.report_text(data, "Week", "l.db")
    assert data["delivery"]["open_because"].startswith(f"1 incident waits for its fix ({issue}: ")
    assert re.search(r"Change fail rate\s+no signal", text) and re.search(r"Time to recover, median hours\s+not measured", text)
    assert (f"The change fail rate and the time to recover are open: 1 incident waits for its fix ({issue}: "
            in text)
    _fix_issue(pol, led, "WX-9", 40, issue)
    _change(pol, led, 3, 45, 90, "m3", issue="WX-9")
    _deploy(pol, led, 3, 117, "m3", "m1")
    text = report_cli.report_text(report_cli.report_data(pol, led, *WEEK, None), "Week", "l.db")
    assert re.search(r"Change fail rate\s+50% \(1 of 2\)", text)
    assert re.search(r"Time to recover, median hours\s+2 h \(1\)", text)
    assert "carries a fix mark" not in text
    assert "time to recover are open" not in text
