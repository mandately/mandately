"""STK-3285 (the class STK-3213): a running team adopts Mandately. Turning writes on over a ledger with history first
shows every action the first writing pass would take (core.adoption `preview`), and the owner's `adopt` reconciles the
inherited state once, so the first pass acts only on what is true now. The ledger is built here as STK-3213's stood at
2026-11-11 17:36Z, before its first writing pass at 17:44Z: a release weeks old with many runs since (instance 3,
STK-809: 69 runs since 14 October), builds in review for hundreds of hours (instance 2: 141 h and 425 h), a run with no
end (instance 4), a person's `hold`, all recorded by a watch with its writes off. Against a board in memory, through
`watch.run_once`: no test touches the network."""
from __future__ import annotations

import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
import yaml

from mandately.cli import adopt
from mandately.core import adoption, appetite, control, engine, policy, timeouts, watch
from mandately.core.events import Actor, Event
from mandately.core.ledger import SQLiteLedger
from conftest import FakeBoard

PACKS = Path(__file__).resolve().parents[1] / "src" / "mandately" / "packs"
T0 = datetime(2026, 11, 11, 17, 36, tzinfo=timezone.utc)      # STK-3213's writes went on here
FIRST = 8 / 60                                                  # its first writing pass, at 17:44Z, in hours from T0
ANN = "ann@wexby.example"
PERSON = Actor(ANN, "Ann")
AGENT = Actor("agent-claude", "Claude", "agent")
CONTROL = "WX-1"
INHERITED = ["WX-20", "WX-21", "WX-22"]                         # builds in review since 60, 141 and 425 hours ago


class Board(FakeBoard):
    """A board in memory: the events it holds, its members and the comments posted on it."""
    name = "memory"

    def __init__(self, writes: bool = False) -> None:
        self.held: list[Event] = []
        self.writes = writes
        self.posted: list[tuple[str, str, list[str]]] = []
        self.n = 0

    def add(self, kind: str, ref: str, at: float, who: Actor = PERSON, eid: str | None = None, **data) -> None:
        self.n += 1
        self.held.append(Event("board", kind, T0 + timedelta(hours=at), ref, who, data, id=eid or f"e{self.n}"))

    def say(self, ref: str, text: str, at: float, who: Actor = PERSON) -> None:
        self.add("issue.comment", ref, at, who, text=text)

    def events(self, since, until=None):
        return [e for e in self.held if since <= e.at < until]

    def people(self):
        return [PERSON, AGENT]

    def comment(self, ref, text, mention=()):
        self.posted.append((ref, text, list(mention)))
        return f"c{len(self.posted)}"


@pytest.fixture
def pol(tmp_path: Path) -> policy.PolicySet:
    """The default pack with a time limit of 3 hours in review, a run's end by the clock, and the change playbook's appetites cut
    to 1 to plan and 2 to build."""
    return _pack(tmp_path, 2)


def _pack(tmp_path: Path, build: int) -> policy.PolicySet:
    d = tmp_path / f".mandately-{build}"
    if not d.exists():
        shutil.copytree(PACKS / "default", d)
    (d / "people.yml").write_text(f"owner: [{ANN}]\nroles:\n  release: [{ANN}]\n  go: [{ANN}]\n  ship: [{ANN}]\n"
                                  f"agents: [{AGENT.id}]\n")
    life = yaml.safe_load((d / "lifecycle.yml").read_text())
    life["request"]["states"]["in_review"] = {"owner": "owner", "timeout_h": 3}
    life["run"]["states"]["started"] = {"timeout_h": 4, "close_to": "failed"}
    (d / "lifecycle.yml").write_text(yaml.safe_dump(life, sort_keys=False))
    books = yaml.safe_load((d / "playbooks.yml").read_text())
    for ph in books["playbooks"]["change"]["phases"]:
        if ph.get("appetite"):
            ph["appetite"] = {"plan": 1, "build": build}[ph["name"]]
    (d / "playbooks.yml").write_text(yaml.safe_dump(books, sort_keys=False))
    return policy.load(d)


def ran(b: Board, ref: str, task: str, at: float, end: bool = True) -> None:
    data = {"job_id": task, "request": ref, "agent": AGENT.id, "runner": "multica", "trigger": "assignment"}
    b.add("run.started", f"{ref}/runs/{task}", at, AGENT, eid=f"run:{task}:started", **data)
    if end:
        b.add("run.finished", f"{ref}/runs/{task}", at + 0.1, AGENT, eid=f"run:{task}:finished", outcome="ok",
              minutes=5, **data)


def history(b: Board) -> None:
    """STK-3213's ledger as at 17:36Z, in miniature."""
    md = {"ledger_kind": "request", "playbook": "change"}
    b.add("issue.created", CONTROL, -800, title="Mandately control", status="todo", creator=ANN)
    for key in ("WX-7", "WX-8"):
        b.add("issue.created", key, -700, title=f"{key}: a request", status="todo", impact="D", creator=ANN,
              first_line="Ready to release", metadata=md)
        b.say(key, "release", -690)                             # released weeks ago (STK-809: 14 October)
    for i in range(6):                                          # runs since: past the build appetite of 2
        ran(b, "WX-7", f"t7-{i}", -600 + i * 50)
        ran(b, "WX-8", f"t8-{i}", -600 + i * 50)
    b.say("WX-8", "hold", -50)                                  # a person's `hold`: it never lifts
    for key, hours in zip(INHERITED, (60, 141, 425)):           # in review for hundreds of hours (instance 2)
        b.add("issue.created", key, -500, AGENT, title=f"{key}: a build", status="todo", impact="D",
              creator=AGENT.id, parent="WX-7", metadata={"ledger_kind": "build"})
        b.add("issue.status", key, -hours - 1, AGENT, **{"from": "todo", "to": "in_progress"})
        b.add("issue.status", key, -hours, AGENT, **{"from": "in_progress", "to": "in_review"})
    ran(b, "WX-9", "stale", -4, end=False)                      # a run with no end, past its 4 hours at 17:44Z (instance 4)


def watched(adopt: bool = False) -> tuple[Board, SQLiteLedger]:
    """The board and the ledger a watch filled with its writes off, its last pass at 17:30Z; the board's writes on."""
    b, led = Board(), SQLiteLedger()
    history(b)
    watch.run_once(POL[0], led, b, start=T0 - timedelta(hours=900), now=T0 - timedelta(minutes=6),
                   control_issue=CONTROL, adopt=adopt)
    b.writes = True
    return b, led


POL: list[policy.PolicySet] = []


@pytest.fixture(autouse=True)
def _pol(pol):
    POL[:] = [pol]


def a_pass(led, b, hours: float, adopt: bool = False, pol=None) -> watch.PassResult:
    return watch.run_once(pol or POL[0], led, b, now=T0 + timedelta(hours=hours), control_issue=CONTROL, adopt=adopt)


def size(led) -> tuple:
    return (len(list(led.rows())), len(list(led.transitions())), led.cursor("watch:board"), dict(led.marks("")))


def asks_by_rule(led) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for r in led.rows(kind="ask"):
        out.setdefault(r.data["rule"].split("@")[0], []).append(r.refs[0].removeprefix("board:"))
    return {k: sorted(v) for k, v in out.items()}


# --- the preview -----------------------------------------------------------------------------------------------------
def test_the_preview_lists_every_action_the_first_writing_pass_takes_and_writes_nothing():
    b, led = watched()
    before = size(led)
    got = watch.preview(POL[0], led, b, now=T0 + timedelta(hours=FIRST), control_issue=CONTROL)
    assert size(led) == before and b.posted == []               # nothing sent, nothing recorded
    asked = {r: sorted(k) for r, k in got.asks.items()}
    assert asked["timeout.request.in_review"] == INHERITED        # instance 2: one ask each, 60 to 425 hours late
    assert asked["playbooks.appetite"] == ["WX-7"]              # instance 3: held at 6 runs since its release
    assert got.acts["command.hold"] == ["WX-7"] and "WX-8" not in got.acts["command.hold"]
    assert got.acts["timeout.end"] == ["WX-9/runs/stale"]       # instance 4: the run past its limit ends
    d = got.data()
    assert (d["holds"], d["runs_ended"]) == (1, 1) and d["asks"]["total"] == sum(map(len, got.asks.values()))

    # the burst, as the pass with writes on then posts it: the same asks, the same comments
    b2, led2 = watched()
    a_pass(led2, b2, FIRST)
    assert asks_by_rule(led2) == asked
    assert [(w.ref, w.what) for w in got.writes if w.write == "comment"] == \
        [(ref, text.splitlines()[0]) for ref, text, _ in b2.posted]
    assert len(b2.posted) == d["writes"]["board.comment"]["count"] >= 4


def test_the_preview_once_adopted_shows_none_of_the_inherited_actions():
    b, led = watched()
    got = watch.preview(POL[0], led, b, now=T0 + timedelta(hours=FIRST), adopted=True, control_issue=CONTROL)
    assert "timeout.request.in_review" not in got.asks and "playbooks.appetite" not in got.asks
    assert "command.hold" not in got.acts
    assert got.acts["timeout.end"] == ["WX-9/runs/stale"]       # a run past its limit ends, adopted or not
    assert adoption.at(led) is None


# --- the owner's word ------------------------------------------------------------------------------------------------
def test_without_the_owners_word_nothing_is_reconciled_and_nothing_is_posted():
    b, led = watched(adopt=True)
    res = a_pass(led, b, FIRST, adopt=True)
    assert b.posted == [] and not list(led.rows(kind="ask")) and adoption.at(led) is None
    assert adoption.WAITS in res.levers
    assert not [t for t in led.transitions() if t.rule == "command.hold" and t.actor_type == "bot"]
    b.say(CONTROL, "adopt", FIRST + 0.1, AGENT)                 # an agent's word is refused
    a_pass(led, b, FIRST + 0.2, adopt=True)
    assert adoption.at(led) is None and b.posted == []


def test_after_adoption_the_first_pass_posts_none_of_instances_1_to_3():
    b, led = watched(adopt=True)
    b.say(CONTROL, "adopt", FIRST - 0.05)
    res = a_pass(led, b, FIRST, adopt=True)
    assert adoption.at(led) == T0 + timedelta(hours=FIRST) and adoption.WAITS not in res.levers
    (t,) = [t for t in led.transitions(f"board:{CONTROL}") if t.rule == adoption.RULE]
    assert t.reason.startswith(f"Adopted on {ANN}'s `adopt`")
    assert [text.splitlines()[0] for _, text, _ in b.posted if text.startswith("ASK")] == []
    assert not [t for t in led.transitions() if t.rule == "command.hold" and t.actor_type == "bot"]
    # the time limits count from the adoption: 3 hours after it, the builds still in review are asked about
    a_pass(led, b, FIRST + 3.5, adopt=True)
    assert asks_by_rule(led)["timeout.request.in_review"] == INHERITED
    assert "playbooks.appetite" not in asks_by_rule(led)


def test_a_wait_entered_before_the_adoption_counts_from_it_and_a_run_end_does_not():
    b, led = watched()
    row, run = led.get("board:WX-22"), led.get("board:WX-9/runs/stale")
    assert timeouts.wait(row, POL[0], led).since == T0 - timedelta(hours=425)
    led.set_mark(adoption.MARK, (T0 + timedelta(hours=FIRST)).isoformat())
    assert timeouts.wait(row, POL[0], led).since == T0 + timedelta(hours=FIRST)
    assert not timeouts.wait(row, POL[0], led).late(T0 + timedelta(hours=1))
    assert timeouts.wait(run, POL[0], led).since == T0 - timedelta(hours=4)     # the clock ends it as always


def test_a_persons_hold_survives_and_an_appetite_hold_the_count_no_longer_supports_lifts():
    b, led = watched()
    a_pass(led, b, FIRST)                                       # writes on with no adoption: the burst holds WX-7
    assert engine.held(["board:WX-7"], led) == "mandately" and engine.held(["board:WX-8"], led) == ANN
    (ask,) = [r for r in led.rows(kind="ask") if r.refs == ["board:WX-7"] and r.state == "open"]
    b.say(CONTROL, "adopt", FIRST + 0.5)
    a_pass(led, b, FIRST + 1)                                   # adopted: WX-7's count starts there, at 0 runs
    (lift,) = [t for t in led.transitions("board:WX-7") if t.rule == appetite.LIFTED]
    assert lift.reason.startswith("The appetite's hold lifts: no phase is past its appetite now (0 of 1 to plan, "
                                  "0 of 2 to build since the adoption of 11 November 2026")
    assert engine.held(["board:WX-7"], led) is None and led.get(ask.id).state == "moved"
    assert engine.held(["board:WX-8"], led) == ANN              # a person's `hold` never lifts
    a_pass(led, b, FIRST + 2)
    assert len([t for t in led.transitions("board:WX-7") if t.rule == appetite.LIFTED]) == 1


def test_a_second_adoption_changes_nothing():
    b, led = watched(adopt=True)
    b.say(CONTROL, "adopt", FIRST - 0.05)
    a_pass(led, b, FIRST, adopt=True)
    first = size(led)
    b.say(CONTROL, "adopt", FIRST + 1)
    a_pass(led, b, FIRST + 1.5, adopt=True)
    assert adoption.at(led) == T0 + timedelta(hours=FIRST)
    assert len([t for t in led.transitions() if t.rule == adoption.RULE]) == 1
    (said,) = [t for t in led.transitions(f"board:{CONTROL}") if t.rule == control.ADOPT and t.at > T0 + timedelta(
        hours=FIRST)]
    assert said.verdict == "proceed" and said.reason.startswith("Adopted already")
    assert first[3][adoption.MARK] == led.marks("")[adoption.MARK]


# --- the appetite that stands, always --------------------------------------------------------------------------------
def test_raising_the_appetite_asks_again_with_the_appetite_that_stands_and_lifts_the_hold(tmp_path):
    b, led = watched()
    a_pass(led, b, FIRST)                                       # held at 6 runs to build, past 2
    (first,) = [r for r in led.rows(kind="ask") if r.refs == ["board:WX-7"]]
    assert first.data["shows"] == "build=2"
    raised = _pack(tmp_path, 4)                                 # the rules raise it to 4: 6 runs still pass
    a_pass(led, b, FIRST + 1, pol=raised)
    asked = sorted((r.state, r.data["shows"]) for r in led.rows(kind="ask") if r.refs == ["board:WX-7"])
    assert asked == [("moved", "build=2"), ("open", "build=4")]
    assert [t for _, t, _ in b.posted if "WX-7 has passed its build appetite of 4 agent runs" in t]
    a_pass(led, b, FIRST + 2, pol=raised)
    assert len([r for r in led.rows(kind="ask") if r.refs == ["board:WX-7"]]) == 2     # asked once for each
    a_pass(led, b, FIRST + 3, pol=_pack(tmp_path, 10))           # raised past the count: the hold lifts
    assert engine.held(["board:WX-7"], led) is None
    assert all(r.state == "moved" for r in led.rows(kind="ask") if r.refs == ["board:WX-7"])


def test_appetite_n_lifts_the_hold_and_closes_its_ask():
    b, led = watched()
    a_pass(led, b, FIRST)
    b.say("WX-7", "appetite 5", FIRST + 0.5)
    a_pass(led, b, FIRST + 1)
    assert engine.held(["board:WX-7"], led) is None
    assert [r.state for r in led.rows(kind="ask") if r.refs == ["board:WX-7"]] == ["answered"]


# --- the command line ------------------------------------------------------------------------------------------------
CONNECTIONS = "board:\n  kind: multica\n  workspace: wx\n  control: WX-1\n  writes: true\n  adopt: {adopt}\n"


@pytest.fixture
def team(tmp_path, monkeypatch, pol):
    """A team's repository with its rules in the working copy (read with --unmerged), and its rehearsal ledger as a
    watch with its writes off left it."""
    from mandately.cli import local
    from test_lander import git
    monkeypatch.setenv("MANDATELY_HOME", str(tmp_path / "home"))
    root = tmp_path / "rules-repo"
    shutil.copytree(tmp_path / ".mandately-2", root / ".mandately")    # the rules `pol` read
    git(root, "init", "--quiet")
    board, led = Board(), SQLiteLedger(local.private(local.state_dir(root) / "rehearsal") / "ledger.db")
    history(board)
    watch.run_once(pol, led, board, start=T0 - timedelta(hours=900), now=T0 - timedelta(minutes=6),
                   control_issue=CONTROL)
    led.db.close()
    board.writes = True
    monkeypatch.setattr(local, "connect", lambda conns, *a, **k: (board, None))
    monkeypatch.setattr(local, "git_access", lambda root, state: {})
    return root, board


def test_mand_adopt_says_where_the_team_stands_and_previews_both_passes(team, capsys):
    import json

    from mandately import cli
    root, board = team
    (root / ".mandately" / "connections.yml").write_text(CONNECTIONS.format(adopt="true"))
    assert cli.main(["-C", str(root), "adopt", "--unmerged"]) == 0
    assert capsys.readouterr().out.strip() == (
        "Not adopted yet. Your connections.yml sets `board.adopt`, so the board's writes stay off until a person who "
        "holds `release` says `adopt` on WX-1. Run mand adopt --preview first to see what that pass would do.")
    assert cli.main(["-C", str(root), "adopt", "--unmerged", "--preview", "--json"]) == 0
    got = json.loads(capsys.readouterr().out)
    assert (got["waits"], got["adopted_at"], got["control_issue"]) == (True, None, CONTROL)
    assert got["now"]["asks"]["by_rule"]["timeout.request.in_review"]["count"] == 3
    assert "timeout.request.in_review" not in got["adopted"]["asks"]["by_rule"]
    assert board.posted == []
    assert cli.main(["-C", str(root), "adopt", "--unmerged", "--preview"]) == 0
    out = capsys.readouterr().out
    assert out.startswith("The first pass with writes on, as it would run now. Nothing was sent or recorded:\n")
    assert "\n    ask timeout.request.in_review: 3 (WX-22, WX-21, WX-20)\n" in out
    assert "Once adopted, with `adopt` on WX-1, counts and time limits start then, and the same pass does:" in out


def test_connections_yml_adopt_is_true_or_false(tmp_path):
    from mandately.cli import local
    (tmp_path / "connections.yml").write_text(CONNECTIONS.format(adopt="yes please"))
    with pytest.raises(local.CliError, match="`board.adopt` is true or false"):
        local.load_connections(tmp_path)
    (tmp_path / "connections.yml").write_text(CONNECTIONS.format(adopt="true"))
    conns = local.load_connections(tmp_path)
    assert local.board_adopt(conns) is True and local.board_adopt({"board": {}}) is False


# --- the defaults reading (STK-3666) -----------------------------------------------------------------------------------
BUILD_RUNS = [16, 20, 25, 30, 35, 40, 45, 50, 55, 60, 65, 71]  # STK-3215 instance 1: items of 16 to 71 build runs
BUILD_LINE = "      - {name: build, produces: [a branch, a pull request, a summary], appetite: 12}"


@pytest.fixture
def busy(tmp_path, monkeypatch):
    """A team on the default pack (an appetite of 12 to build) whose ledger holds twelve items of 16 to 71 build runs
    in the last 30 days, each recorded as the watch's pass records it (core.engine, then intake's route: without the
    route the item has no request, and its runs count toward no appetite). Returns the repository, its board and a
    function that reads the ledger's size."""
    from mandately.cli import local
    from mandately.core import intake
    from test_lander import git
    monkeypatch.setenv("MANDATELY_HOME", str(tmp_path / "home"))
    root = tmp_path / "rules-repo"
    shutil.copytree(PACKS / "default", root / ".mandately")
    (root / ".mandately" / "people.yml").write_text(
        f"owner: [{ANN}]\nroles:\n  release: [{ANN}]\n  go: [{ANN}]\n  ship: [{ANN}]\nagents: [{AGENT.id}]\n")
    (root / ".mandately" / "connections.yml").write_text(CONNECTIONS.format(adopt="true"))
    git(root, "init", "--quiet")
    pol = policy.load(root / ".mandately")
    start, n, events = datetime.now(timezone.utc) - timedelta(days=30), 0, []

    def add(kind, ref, hours, who=PERSON, **data):
        nonlocal n
        n += 1
        events.append(Event("board", kind, start + timedelta(hours=hours), ref, who, data, id=f"e{n}"))
    for i, runs in enumerate(BUILD_RUNS):
        key = f"WX-{101 + i}"
        add("issue.created", key, i, title=f"{key}: work", status="todo", impact="D", creator=ANN,
            first_line="Ready to release", metadata={"ledger_kind": "request", "playbook": "change"})
        add("issue.comment", key, i + 0.01, text="release")
        for j in range(runs):
            data = {"job_id": f"{key}-{j}", "request": key, "agent": AGENT.id, "runner": "multica",
                    "trigger": "assignment"}
            add("run.started", f"{key}/runs/{key}-{j}", i + 1 + j * 0.2, AGENT, **data)
            add("run.finished", f"{key}/runs/{key}-{j}", i + 1.1 + j * 0.2, AGENT, outcome="ok", minutes=5, **data)
    path = local.private(local.state_dir(root) / "rehearsal") / "ledger.db"
    led = SQLiteLedger(path)
    for e in events:
        intake.record(e, engine.apply(e, pol, led), pol, led, intake.Result())
    led.db.close()
    board = Board(writes=True)
    monkeypatch.setattr(local, "connect", lambda conns, *a, **k: (board, None))
    monkeypatch.setattr(local, "git_access", lambda root, state: {})

    def ledger_size() -> tuple:
        led = SQLiteLedger(path)
        try:
            return size(led)
        finally:
            led.db.close()
    return root, board, ledger_size


def test_the_preview_reads_the_appetite_the_ledger_shows_and_opens_nothing(busy, capsys):
    import json

    from mandately import cli
    root, board, ledger_size = busy
    before = ledger_size()
    assert cli.main(["-C", str(root), "adopt", "--unmerged", "--preview", "--json"]) == 0
    got = json.loads(capsys.readouterr().out)["defaults"]
    build = next(x for x in got["numbers"] if x["name"] == "`change` playbook, build")
    assert (build["kind"], build["file"], build["now"]) == ("appetite", ".mandately/playbooks.yml", 12)
    assert 55 <= build["proposed"] <= 71
    assert (build["evidence"]["n"], build["evidence"]["max"], build["evidence"]["top"][0]) == (12, 71, "WX-112")
    assert build["line"].endswith(f"Your rules say `12`; proposed: `{build['proposed']}`.") and got["left_out"] == []

    assert cli.main(["-C", str(root), "adopt", "--unmerged", "--preview"]) == 0
    out = capsys.readouterr().out
    assert f"\n{adopt.NOT_SHOWN}\n\nYour ledger from " in out
    assert f"\nAppetite\n  `change` playbook, plan: nothing in the window, so nothing is proposed.\n  {build['line']}\n" in out
    n = len(got["numbers"])
    assert out.endswith(f"\n\n{n} number{'' if n == 1 else 's'} differ{'s' if n == 1 else ''} from your rules. Run "
                        "`mand defaults --propose` to open them as one pull request.\n")
    assert board.posted == [] and ledger_size() == before         # no pull request, no comment, nothing recorded


def test_the_preview_says_when_the_rules_already_say_what_the_ledger_shows(busy, capsys):
    import json

    from mandately import cli
    root, _, ledger_size = busy
    assert cli.main(["-C", str(root), "adopt", "--unmerged", "--preview", "--json"]) == 0
    got = json.loads(capsys.readouterr().out)["defaults"]
    books = root / ".mandately" / "playbooks.yml"
    for x in got["numbers"]:                                    # the team takes the reading into its rules
        assert x["name"] == "`change` playbook, build", x
        books.write_text(books.read_text().replace(BUILD_LINE, BUILD_LINE.replace("12", str(x["proposed"]))))
    assert got["numbers"]
    before = ledger_size()
    assert cli.main(["-C", str(root), "adopt", "--unmerged", "--preview", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["defaults"]["numbers"] == []
    assert cli.main(["-C", str(root), "adopt", "--unmerged", "--preview"]) == 0
    out = capsys.readouterr().out
    assert "Your rules say `" in out and out.endswith("\n\nYour rules say what your ledger shows.\n")
    assert ledger_size() == before
