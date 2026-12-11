"""`mand defaults` (STK-3228): the numbers a team's rules need, read from its own ledger with their evidence, and
proposed once as one rules pull request a person merges. Each instance that set a number by hand (STK-3215) is a test
here: lineages of 16 to 71 build runs propose an appetite near 60, not 12; `built` waits of 8 to 425 hours propose a
time limit in hours, not 1; the Conductor at two runs at once proposes a capacity of 2, and a capacity or an appetite
the ledger reached is never proposed lower; daily merges propose a daily departure; four issues that never close and get
runs every week propose standing rows. Too little history proposes nothing. `--propose` opens one pull request with
each number's evidence in its body, and a second call opens none.
On a seeded ledger (`engine.apply` and intake's route over events in memory); no test touches the network."""
from __future__ import annotations

import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
import yaml

from conftest import FakeForge
from mandately.cli import defaults as cli_defaults
from mandately.core import defaults, engine, intake, policy, roles
from mandately.core.events import Actor, Event
from mandately.core.ledger import SQLiteLedger

PACKS = Path(__file__).resolve().parents[1] / "src" / "mandately" / "packs"
NOW = datetime(2026, 11, 30, 12, 0, tzinfo=timezone.utc)
SINCE = NOW - timedelta(days=defaults.WINDOW_DAYS)
DAY0 = NOW - timedelta(days=80)
ANN = "ann@wexby.example"
PERSON = Actor(ANN, "Ann")
BUILDER = Actor("agent-builder", "Builder", "agent")
CONDUCTOR = Actor("Conductor", "Conductor", "agent")
REPO = "wexby/rules"


@pytest.fixture
def rules(tmp_path: Path) -> Path:
    """The default pack as a team's rules, with Ann the owner and holding every right."""
    d = tmp_path / ".mandately"
    shutil.copytree(PACKS / "default", d)
    (d / "people.yml").write_text(f"owner: [{ANN}]\nroles:\n  release: [{ANN}]\n  go: [{ANN}]\n  ship: [{ANN}]\n"
                                  "agents: [agent-builder, Conductor]\n")
    return d


def at(hours: float) -> datetime:
    return DAY0 + timedelta(hours=hours)


class Seed:
    """Events in memory, applied to a ledger in time order."""

    def __init__(self) -> None:
        self.events: list[Event] = []
        self.n = 0

    def add(self, kind: str, ref: str, hours: float, who: Actor = PERSON, source: str = "board", **data) -> None:
        self.n += 1
        self.events.append(Event(source, kind, at(hours), ref, who, data, id=f"e{self.n}"))

    def issue(self, key: str, hours: float = 0, impact: str = "D", status: str = "todo") -> None:
        """`key`, class D unless `impact` says, filed by Ann as a request of the `change` playbook, and released."""
        self.add("issue.created", key, hours, title=f"{key}: work", status=status, impact=impact, creator=ANN,
                 first_line="Ready to release", metadata={"ledger_kind": "request", "playbook": "change"})
        self.add("issue.comment", key, hours + 0.01, text="release")

    def status(self, key: str, hours: float, frm: str, to: str) -> None:
        self.add("issue.status", key, hours, BUILDER, **{"from": frm, "to": to})

    def ran(self, key: str, task: str, hours: float, length: float | None = 0.1, who: Actor = BUILDER) -> None:
        """One agent run on `key`; `length` None: it started and has no recorded end."""
        data = {"job_id": task, "request": key, "agent": who.id, "runner": "multica", "trigger": "assignment"}
        self.add("run.started", f"{key}/runs/{task}", hours, who, **data)
        if length is not None:
            self.add("run.finished", f"{key}/runs/{task}", hours + length, who, outcome="ok", minutes=5, **data)

    def merged(self, n: int, hours: float, issue: str) -> None:
        data = {"repo": REPO, "number": n, "issue": issue, "title": f"{issue}: a change", "head": f"agent/{issue}"}
        self.add("pr.opened", f"{REPO}#{n}", hours - 1, PERSON, "git", **data)
        self.add("pr.merged", f"{REPO}#{n}", hours, PERSON, "git", **data)

    def ledger(self, pol: policy.PolicySet) -> SQLiteLedger:
        return self.into(pol, SQLiteLedger(":memory:"))

    def into(self, pol: policy.PolicySet, led: SQLiteLedger) -> SQLiteLedger:
        """Each event recorded as the watch's pass records it: the engine, then intake's route."""
        for e in sorted(self.events, key=lambda e: (e.at, int(e.id[1:]))):
            intake.record(e, engine.apply(e, pol, led), pol, led, intake.Result())
        return led


def read(pol, led, register=None, schedule: str | None = None) -> defaults.Reading:
    register = roles.pack() if register is None else register
    if schedule is None:
        schedule = (PACKS / "default" / "schedule.yml").read_text()
    return defaults.read(pol, led, register, SINCE, NOW, schedule)


def number(reading: defaults.Reading, kind: str, name: str) -> defaults.Number:
    return next(x for x in reading.numbers if x.kind == kind and x.name == name)


# --- instance 1: the appetite -----------------------------------------------------------------------------------------
BUILD_RUNS = [16, 20, 25, 30, 35, 40, 45, 50, 55, 60, 65, 71]


def test_lineages_of_16_to_71_build_runs_propose_an_appetite_near_60_not_12(rules):
    pol, s = policy.load(rules), Seed()
    for i, n in enumerate(BUILD_RUNS):
        key = f"WX-{101 + i}"
        s.issue(key, i)
        for j in range(n):
            s.ran(key, f"{key}-{j}", i + 1 + j * 0.2)
    got = number(read(pol, s.ledger(pol)), "appetite", "`change` playbook, build")
    assert (got.now, got.n, got.max, got.file, got.key) == (12, 12, 71, "playbooks.yml",
                                                            ("playbooks", "change", "phases", "3", "appetite"))
    assert 55 <= got.proposed <= 71 and got.p90 == pytest.approx(64.5) and got.p50 == 42.5
    assert got.top == ("WX-112", "WX-111", "WX-110", "WX-109", "WX-108")
    plan = number(read(pol, s.ledger(pol)), "appetite", "`change` playbook, plan")
    assert (plan.n, plan.thin, plan.proposed) == (0, True, None)       # nobody planned: nothing proposed for it

    text = cli_defaults.texts(rules)
    files = cli_defaults.edits(read(pol, s.ledger(pol)), text)
    before, after = text("playbooks.yml"), files["playbooks.yml"]
    changed = [(a, b) for a, b in zip(before.splitlines(), after.splitlines()) if a != b]
    assert changed == [("      - {name: build, produces: [a branch, a pull request, a summary], appetite: 12}",
                        f"      - {{name: build, produces: [a branch, a pull request, a summary], appetite: "
                        f"{got.proposed}}}")]
    assert "`mand defaults` reads yours from your ledger" in after          # the pack's comment kept, pointing here


def test_standing_work_counts_toward_no_appetite(rules):
    standing = "standing:\n  - {issue: WX-101, class: D}\n"
    (rules / "classes.yml").write_text((rules / "classes.yml").read_text() + standing)
    pol, s = policy.load(rules), Seed()
    for i in range(6):
        key = f"WX-{101 + i}"
        s.issue(key, i)
        for j in range(30 if i == 0 else 3):
            s.ran(key, f"{key}-{j}", i + 1 + j * 0.2)
    got = number(read(pol, s.ledger(pol)), "appetite", "`change` playbook, build")
    assert (got.n, got.max, got.thin) == (5, 3, False) and "WX-101" not in got.top


# --- instance 2: a state's time limit ---------------------------------------------------------------------------------
WAITS = [8, 12, 24, 40, 60, 90, 130, 200, 300, 425]


def test_review_waits_of_8_to_425_hours_propose_a_time_limit_in_hours_not_1(rules):
    """The review state (`built` on the board that hit it) with a time limit of 1 hour."""
    life = (rules / "lifecycle.yml").read_text()
    limited = "    in_review: {owner: reviewer, timeout_h: 1}   # asked after an hour\n"
    (rules / "lifecycle.yml").write_text(life.replace("    in_review: {owner: reviewer, category: started}\n", limited, 1))
    pol, s = policy.load(rules), Seed()
    for i, wait in enumerate(WAITS):
        key = f"WX-{201 + i}"
        s.issue(key, i)
        s.status(key, i + 1, "todo", "in_progress")
        s.status(key, i + 2, "in_progress", "in_review")
        s.status(key, i + 2 + wait, "in_review", "done")
    reading = read(pol, s.ledger(pol))
    got = number(reading, "time limit", "a request in `in_review`")
    assert (got.now, got.n, got.unit, got.max) == (1, 10, "hours", 425)
    assert got.proposed == 313 and got.top[:2] == ("WX-210", "WX-209")
    building = number(reading, "time limit", "a request in `in_progress`")
    assert (building.n, building.now, building.proposed) == (10, None, None)   # no `timeout_h` there: none proposed
    assert "Your rules have no `timeout_h` here" in defaults.line(building)

    files = cli_defaults.edits(reading, cli_defaults.texts(rules))
    before, after = (rules / "lifecycle.yml").read_text(), files["lifecycle.yml"]
    changed = [(a, b) for a, b in zip(before.splitlines(), after.splitlines()) if a != b]
    assert changed == [("    in_review: {owner: reviewer, timeout_h: 1}   # asked after an hour",
                        "    in_review: {owner: reviewer, timeout_h: 313}   # asked after an hour")]
    assert yaml.safe_load(after)["build"]["states"]["in_review"] == {"owner": "reviewer", "category": "started"}   # untouched


# --- instance 3: a role's capacity ------------------------------------------------------------------------------------
CONDUCTOR_ROLE = """---
# The team's own Conductor, which also plans: it splits each request into items.
name: Conductor
does: Sizes, plans and briefs each request, and reviews what comes back.
may: [plan, brief, dispatch, review, ask]
identity: {agent: Conductor}
model: claude-opus-5-5
zone: lead
---
Plans each request, and reviews each change against its brief.
"""


def test_the_conductor_at_two_runs_at_once_proposes_a_capacity_of_2(rules):
    (rules / "roles" / "conductor.md").write_text(CONDUCTOR_ROLE)
    register = roles.load(rules)
    pol, s = policy.load(rules), Seed()
    s.issue("WX-300")
    for i in range(12):                     # in pairs: the second starts while the first runs
        s.ran("WX-300", f"c{i}", 1 + (i // 2) * 3 + (i % 2) * 0.1, length=1, who=CONDUCTOR)
    s.ran("WX-300", "c-open", 40, length=None, who=CONDUCTOR)       # no recorded end: left out, and counted
    reading = read(pol, s.ledger(pol), register)
    got = number(reading, "capacity", "Conductor (Conductor)")
    assert (got.now, got.n, got.max, got.proposed, got.file) == (1, 12, 2, 2, "roles/conductor.md")
    assert got.proposed >= 2 and got.note == "1 run with no recorded end left out" and got.top == ("WX-300",)
    assert [x.name for x in reading.numbers if x.kind == "capacity"] == [
        "Builder (Builder)", "Chief of staff (Chief of staff)", "Conductor (Conductor)", "Planner (Planner)"]

    files = cli_defaults.edits(reading, cli_defaults.texts(rules))
    role = roles.parse("roles/conductor.md", files["roles/conductor.md"])
    assert (role.capacity, role.zone, role.name) == (2, "lead", "Conductor")
    assert files["roles/conductor.md"] == CONDUCTOR_ROLE.replace("zone: lead\n", "zone: lead\ncapacity: 2\n")



def test_a_role_at_its_capacity_is_never_proposed_less_and_says_why(rules):
    """Dispatch gives an agent no more items than its slots, so a role's runs at once cannot show more than its
    capacity: a p90 below it, once a start reached it, proposes no cut."""
    (rules / "roles" / "conductor.md").write_text(CONDUCTOR_ROLE.replace("zone: lead\n", "zone: lead\ncapacity: 2\n"))
    register = roles.load(rules)
    pol, s = policy.load(rules), Seed()
    s.issue("WX-310")
    for i in range(20):                     # alone, then one pair
        s.ran("WX-310", f"c{i}", 1 + i * 2, length=1, who=CONDUCTOR)
    s.ran("WX-310", "p1", 50, length=1, who=CONDUCTOR)
    s.ran("WX-310", "p2", 50.1, length=1, who=CONDUCTOR)
    got = number(read(pol, s.ledger(pol), register), "capacity", "Conductor (Conductor)")
    assert (got.now, got.n, got.p50, got.p90, got.max, got.proposed, got.changes) == (2, 22, 1, 1, 2, 2, False)
    assert got.note == "at its capacity of 2 on 1 start: the ledger cannot show more"
    assert defaults.line(got).endswith("the ledger cannot show more. Your rules say `2` already.")

    (rules / "roles" / "conductor.md").write_text(CONDUCTOR_ROLE.replace("zone: lead\n", "zone: lead\ncapacity: 3\n"))
    register = roles.load(rules)
    got = number(read(pol, s.ledger(pol), register), "capacity", "Conductor (Conductor)")
    assert (got.now, got.proposed, got.note) == (3, 1, "")          # never at 3: the ledger shows 1 is enough


def test_an_item_held_past_its_appetite_keeps_the_appetite_from_a_cut(rules):
    """The hold stops a request at the run past its appetite, so its runs cannot show more: a p90 below the appetite,
    once an item passed it, proposes no cut."""
    pol, s = policy.load(rules), Seed()
    for i, n in enumerate([3] * 9 + [13]):
        key = f"WX-{701 + i}"
        s.issue(key, i)
        for j in range(n):
            s.ran(key, f"{key}-{j}", i + 1 + j * 0.05)
    got = number(read(pol, s.ledger(pol)), "appetite", "`change` playbook, build")
    assert (got.now, got.n, got.p90, got.max, got.proposed, got.changes) == (12, 10, 4, 13, 12, False)
    assert got.note == "1 item passed its appetite of 12, where the hold stops a request: the ledger cannot show more"

    s2 = Seed()
    for i in range(10):
        key = f"WX-{721 + i}"
        s2.issue(key, i)
        for j in range(3):
            s2.ran(key, f"{key}-{j}", i + 1 + j * 0.05)
    got = number(read(pol, s2.ledger(pol)), "appetite", "`change` playbook, build")
    assert (got.max, got.proposed, got.note) == (3, 3, "")          # none reached 12: the cut is proposed

# --- instance 4: the ship cadence -------------------------------------------------------------------------------------
def test_daily_merges_and_ships_propose_a_daily_departure(rules):
    pol, s = policy.load(rules), Seed()
    for d in range(30):
        key = f"WX-{400 + d}"
        s.issue(key, d * 24)
        s.merged(d + 1, d * 24 + 10, key)
        s.add("issue.comment", key, d * 24 + 11, text="ship")
    team = (PACKS / "default" / "schedule.yml").read_text()
    got = number(read(pol, s.ledger(pol), schedule=team), "ship cadence", "the `departure` job")
    assert (got.now, got.proposed, got.n, got.p50, got.changes) == ("day", "day", 30, 1, False)
    assert got.note.startswith("30 merges on 30 days; ships: 30 `ship` words")

    without = team[:team.index("  departure:")] + team[team.index("  defaults:"):]
    reading = read(pol, s.ledger(pol), schedule=without)
    got = number(reading, "ship cadence", "the `departure` job")
    assert (got.now, got.proposed, got.changes) == (None, "day", True)       # no departure job: it is added
    (rules / "schedule.yml").write_text(without)
    added = yaml.safe_load(cli_defaults.edits(reading, cli_defaults.texts(rules))["schedule.yml"])["jobs"]
    assert added["departure"] == {"every": "day", "at": "18:30", "run": "mand departure"}


def test_weekly_merges_propose_a_weekly_departure_on_friday(rules):
    pol, s = policy.load(rules), Seed()
    for w in range(8):
        key = f"WX-{450 + w}"
        s.issue(key, w * 168)
        s.merged(w + 1, w * 168 + 10, key)
    reading = read(pol, s.ledger(pol))
    got = number(reading, "ship cadence", "the `departure` job")
    assert (got.now, got.proposed, got.p50) == ("day", "week", 7)
    text = cli_defaults.edits(reading, cli_defaults.texts(rules))["schedule.yml"]
    job = yaml.safe_load(text)["jobs"]["departure"]
    assert (job["every"], job["day"], job["at"]) == ("week", "friday", "18:30")
    assert "# after the day's merges" in text                      # the job's comments kept

    (rules / "schedule.yml").write_text("jobs: [departure\n")       # a file that does not parse: no edit is guessed
    files = cli_defaults.edits(reading, cli_defaults.texts(rules))
    (left,) = [x for x in cli_defaults.left_out(reading, files) if x.file == "schedule.yml"]
    assert "schedule.yml" not in files and cli_defaults.left_line(left) == (
        "Left out: the `departure` job. Its key could not be changed in .mandately/schedule.yml; change it by hand.")


# --- instance 5: standing work ----------------------------------------------------------------------------------------
def test_four_issues_that_never_close_with_runs_every_week_propose_standing_rows(rules):
    pol, s = policy.load(rules), Seed()
    inboxes = ["WX-501", "WX-502", "WX-503", "WX-504"]
    for key in [*inboxes, "WX-505", "WX-506"]:
        s.issue(key, 0, impact="E")
    for week in range(11):
        for key in inboxes:
            s.ran(key, f"{key}-{week}", 24 + week * 168)
    s.ran("WX-505", "a", 24)                                       # two weeks of runs: no standing work
    s.ran("WX-505", "b", 24 + 168)
    for week in range(10):                                         # every week, then closed: no standing work
        s.ran("WX-506", f"x{week}", 30 + week * 168)
    s.status("WX-506", 30 + 10 * 168, "todo", "done")
    reading = read(pol, s.ledger(pol))
    got = [x for x in reading.numbers if x.kind == "standing work"]
    assert [x.proposed for x in got] == [{"issue": k, "class": "E"} for k in inboxes]
    assert got[0].note == "11 runs in 11 of the last 12 weeks, never closed"

    files = cli_defaults.edits(reading, cli_defaults.texts(rules))
    after = files["classes.yml"]
    assert yaml.safe_load(after)["standing"] == [{"issue": k, "class": "E"} for k in inboxes]
    assert "  - {issue: WX-501, class: E}  # 11 runs in 11 of the last 12 weeks, never closed" in after
    (rules / "classes.yml").write_text(after)
    again = read(policy.load(rules), s.ledger(policy.load(rules)))
    assert [x for x in again.numbers if x.kind == "standing work"] == []    # standing now: none proposed again


# --- too little history -----------------------------------------------------------------------------------------------
def test_thin_history_proposes_nothing_and_says_so(rules):
    pol, s = policy.load(rules), Seed()
    s.issue("WX-601")
    for j in range(40):
        s.ran("WX-601", f"r{j}", 1 + j)
    s.merged(1, 10, "WX-601")
    reading = read(pol, s.ledger(pol))
    assert reading.changes == []
    got = number(reading, "appetite", "`change` playbook, build")
    assert (got.n, got.max, got.thin, got.proposed) == (1, 40, True, None)
    assert defaults.line(got).endswith("Too little history (at least 5 needed), so nothing is proposed.")
    assert number(reading, "ship cadence", "the `departure` job").proposed is None
    assert cli_defaults.edits(reading, cli_defaults.texts(rules)) == {}
    forge = Forge()
    got = defaults.propose(reading, {}, pol, SQLiteLedger(":memory:"), forge, REPO, NOW)
    assert (got.opened, got.stands, forge.opened) == (None, None, [])


# --- --propose --------------------------------------------------------------------------------------------------------
class Forge(FakeForge):
    """A git connection in memory that opens one pull request of several files, as GitHub's `propose_files`."""
    name = "memory"
    writes = True
    capabilities = frozenset({"propose", "propose_files"})

    def __init__(self) -> None:
        self.opened: list[dict] = []

    def propose(self, repo, path, text, title, body, branch):
        return self.propose_files(repo, {path: text}, title, body, branch)

    def propose_files(self, repo, files, title, body, branch):
        if any(o["branch"] == branch for o in self.opened):
            raise ValueError(f"the branch {branch} is there already: an equal proposal is open")
        self.opened.append({"repo": repo, "files": files, "title": title, "body": body, "branch": branch})
        n = len(self.opened)
        return {"ref": f"{repo}#{n}", "url": f"https://git.example/{repo}/pull/{n}", "branch": branch}


def test_propose_opens_one_pull_request_with_the_evidence_and_a_second_call_opens_none(rules):
    pol, s = policy.load(rules), Seed()
    for i, n in enumerate(BUILD_RUNS):
        key = f"WX-{101 + i}"
        s.issue(key, i)
        for j in range(n):
            s.ran(key, f"{key}-{j}", i + 1 + j * 0.2)
    led = s.ledger(pol)
    reading = read(pol, led)
    files = cli_defaults.edits(reading, cli_defaults.texts(rules))
    forge = Forge()
    got = defaults.propose(reading, files, pol, led, forge, REPO, NOW)
    assert got.opened["ref"] == f"{REPO}#1" and got.stands is None and got.cannot is None
    (pr,) = forge.opened
    assert list(pr["files"]) == [".mandately/playbooks.yml"] and pr["branch"].startswith("mandately/defaults-")
    assert pr["title"] == "Your rules' numbers from your ledger, 1 September 2026 to 30 November 2026"
    assert "## Appetite\n\n- `change` playbook, build: n 12, p50 42.5, p90 64.5, max 71 runs per item; top: WX-112, " \
           "WX-111, WX-110, WX-109, WX-108. Your rules say `12`; proposed: `65`." in pr["body"]
    assert "merges when the owner says `go`" in pr["body"]
    row = defaults.open_row(led)
    assert (row.id, row.state, row.data["pull_request"], row.data["round"]) == ("policy:defaults/1", "open",
                                                                                 f"{REPO}#1", 1)

    again = defaults.propose(read(pol, led), files, pol, led, forge, REPO, NOW + timedelta(days=31))
    assert (again.opened, again.stands.id, len(forge.opened)) == (None, "policy:defaults/1", 1)


def test_propose_after_the_pull_request_closed_opens_the_next_round(rules):
    pol, s = policy.load(rules), Seed()
    for i, n in enumerate(BUILD_RUNS):
        key = f"WX-{101 + i}"
        s.issue(key, i)
        for j in range(n):
            s.ran(key, f"{key}-{j}", i + 1 + j * 0.2)
    led = s.ledger(pol)
    reading = read(pol, led)
    files = cli_defaults.edits(reading, cli_defaults.texts(rules))
    forge = Forge()
    defaults.propose(reading, files, pol, led, forge, REPO, NOW)
    engine.apply(Event("git", "pr.closed", NOW + timedelta(days=2), f"{REPO}#1", PERSON,
                       {"repo": REPO, "number": 1}, id="closed-1"), pol, led)
    forge.opened.clear()                                            # its branch was deleted with it
    got = defaults.propose(reading, files, pol, led, forge, REPO, NOW + timedelta(days=31))
    assert got.opened is not None and len(forge.opened) == 1
    first = led.get("policy:defaults/1")
    assert (first.state, defaults.open_row(led).id) == ("declined", "policy:defaults/2")
    assert list(led.transitions(first.id))[-1].reason == (
        f"{REPO}#1 closed without a merge. The next reading of your ledger (`mand defaults --propose`) proposes again.")


def test_propose_with_writes_off_opens_nothing_and_says_why(rules):
    pol, s = policy.load(rules), Seed()
    for i, n in enumerate(BUILD_RUNS):
        s.issue(f"WX-{101 + i}", i)
        for j in range(n):
            s.ran(f"WX-{101 + i}", f"r{i}-{j}", i + 1 + j * 0.2)
    led = s.ledger(pol)
    reading = read(pol, led)
    forge = Forge()
    forge.writes = False
    got = defaults.propose(reading, cli_defaults.edits(reading, cli_defaults.texts(rules)), pol, led, forge, REPO, NOW)
    assert (got.opened, got.cannot, forge.opened, defaults.open_row(led)) == (
        None, "the git connection's writes are off", [], None)


# --- mand defaults ----------------------------------------------------------------------------------------------------
def test_mand_defaults_prints_each_number_with_its_evidence(rules, tmp_path, monkeypatch, capsys):
    from mandately import cli
    from mandately.cli import local
    from test_lander import git
    monkeypatch.setenv("MANDATELY_HOME", str(tmp_path / "home"))
    root = rules.parent
    git(root, "init", "--quiet")
    pol, s = policy.load(rules), Seed()
    s.issue("WX-601")
    s.ran("WX-601", "r1", 1)
    s.into(pol, SQLiteLedger(local.private(local.state_dir(root) / "rehearsal") / "ledger.db")).db.close()
    assert cli.main(["-C", str(root), "defaults", "--unmerged", "--since", "2026-09-01"]) == 0
    out = capsys.readouterr().out
    assert out.startswith("Your ledger from 1 September 2026 to ")
    assert "\nAppetite\n  `change` playbook, plan: nothing in the window, so nothing is proposed.\n  `change` " \
           "playbook, build: n 1, p50 1, p90 1, max 1 runs per item; top: WX-601. Too little " \
           "history (at least 5 needed), so nothing is proposed.\n" in out
    assert "\nStanding work\n  No issue that stays open got runs in 4 or more weeks.\n" in out
    assert out.endswith("\nYour rules say what your ledger shows.\n")


# --- the default pack's commented `built` ------------------------------------------------------------------------------
def test_the_default_packs_commented_built_reaction_loads_once_uncommented(tmp_path):
    # Uncommented as written, it named no `kind in [request, build]`, which the act's own row reads, so the pack failed
    # to load with a PolicyError (STK-3997's note); a team that copies it gets the reaction and its two rows (STK-4079).
    shutil.copytree(PACKS / "default", tmp_path / "rules")
    path = tmp_path / "rules" / "lifecycle.yml"
    text = path.read_text()
    start = text.index("  # built:")
    end = text.index("  #   within_h: 1\n", start) + len("  #   within_h: 1\n")
    lines = text[start:end].splitlines(keepends=True)
    assert all(line.startswith("  # ") for line in lines)
    path.write_text(text[:start] + "".join("  " + line[4:] for line in lines) + text[end:])
    built = next(r for r in policy.load(tmp_path / "rules").reactions if r.key == "reactions.built")
    assert (built.on, [(str(r["then"]), str(r["why"])) for r in built.rows], built.within_h) == (
        "state.entered", [("nobody", "its reviewer's run started since"), ("wake Reviewer", "it was handed in")], 1.0)
