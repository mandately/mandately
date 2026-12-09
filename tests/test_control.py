"""The control issue (STK-2682): a person steers the running system with a word on one board issue, connections.yml's
board `control:`. Each lever word is one transition on that issue's row and acts on the next pass of the watch.

End to end through `watch.run_once` on test_plan_dispatch.py's Multica-shaped board: WX-1 is the control issue, WX-7
the released request whose plan the watch gives to agents. The Builder takes two items at once here."""
from __future__ import annotations

import shutil
import urllib.parse
from datetime import timedelta, timezone

import pytest
import yaml

from mandately.core import control, dispatch, engine, health, policy, roles, watch
from mandately.core.events import Actor, Event
from mandately.core.ledger import SQLiteLedger
from fake_http import T0
from test_plan_dispatch import ANN, ITEMS, PACKS, ROLE, Board, assigned, connect, items_of, planner_call, selecting

import test_check
from test_check import brief, context, issue, repo  # noqa: F401 - the check hook's fixture
from conftest import FakeBoard, FakeForge

CONTROL = "WX-1"
DEV = ("member", "u-dev")                   # a member people.yml gives no role


@pytest.fixture
def rules(tmp_path):
    d = tmp_path / ".mandately"
    shutil.copytree(PACKS / "default", d)
    (d / "people.yml").write_text(f"owner: [{ANN}]\nroles:\n  release: [{ANN}]\n  go: [{ANN}]\n  ship: [{ANN}]\n"
                                  "agents: [multica-agent:a-planner, multica-agent:a-builder, multica-agent:a-tester,"
                                  " mandately@wexby.example]\n")
    (d / "classes.yml").write_text((d / "classes.yml").read_text() + "released_with_parent: true\n")
    (d / "roles" / "builder.md").write_text(ROLE.format(name="Builder").replace("capacity: 1", "capacity: 2"))
    (d / "roles" / "tester.md").write_text(ROLE.format(name="Tester"))
    return d


@pytest.fixture
def pol(rules) -> policy.PolicySet:
    return policy.load(rules)


@pytest.fixture
def reg(rules) -> list[roles.Role]:
    return roles.load(rules)


@pytest.fixture
def board() -> Board:
    """WX-7 released with the Planner's run on it, and WX-1, the control issue."""
    b = Board()
    b.file("Control", "Where we steer Mandately.", {}, ("member", "u-ann"), key=CONTROL, status="todo")
    b.say("WX-7", "release")
    b.run("WX-7", "t-plan", "a-planner")
    return b


def pass_(pol, reg, b: Board, led: SQLiteLedger, first: bool = False, issue: str | None = CONTROL,
          writes: bool = True) -> watch.PassResult:
    b.tick()
    return watch.run_once(pol, led, connect(b, "mul_mand", writes), start=T0 - timedelta(minutes=5) if first else None,
                          now=T0 + timedelta(minutes=b.clock), roles=reg, control_issue=issue)


def lever_words(led: SQLiteLedger) -> list[tuple[str, str, str]]:
    """(rule, verdict, reason) of each lever word on the control issue's row."""
    return [(t.rule, t.verdict, t.reason) for t in led.transitions(f"board:{CONTROL}")
            if t.rule.startswith(("control.", "command."))]


def planned(pol, reg, b: Board) -> None:
    r = planner_call(pol, reg, b, {"issue": "WX-7", "items": ITEMS})
    assert not r["isError"]


# --- the words -------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("text,lever,said,role,n", [
    ("watch", "watch", "watch", "", None), ("**Watch**: the api moves", "watch", "watch", "", None),
    ("rules on", "watch", "rules on", "", None), ("Rules on - the week is over", "watch", "rules on", "", None),
    ("capacity Builder 3", "capacity", "capacity", "Builder", "3"), ("capacity builder", "capacity", "capacity",
                                                                     "builder", None),
    ("capacity Chief of staff 0: quiet week", "capacity", "capacity", "Chief of staff", "0"),
    ("shift", "shift", "shift", "", None), ("**Shift**: the api is down", "shift", "shift", "", None),
    ("shift end", "shift", "shift end", "", None), ("Shift end - all clear", "shift", "shift end", "", None),
])
def test_a_lever_word_is_read_from_the_first_line(text, lever, said, role, n):
    w = control.parse(text)
    assert (w.lever, w.said, w.role, w.n) == (lever, said, role, n)


@pytest.mark.parametrize("text", ["Watch the logs for me", "rules are on the wiki", "capacityplanning", "hello",
                                  "", "hold", "release", "Shift the release to Monday", "shifted", "shift ended"])
def test_a_sentence_or_a_command_is_no_lever_word(text):
    assert control.parse(text) is None


def test_the_new_words_are_no_command_anywhere():
    for word in ("watch", "rules", "capacity", "shift"):
        assert word not in engine.commands.COMMANDS


# --- hold -----------------------------------------------------------------------------------------------------------
def test_hold_on_the_control_issue_stops_every_assignment_until_release(pol, reg, board):
    b, led = board, SQLiteLedger()
    planned(pol, reg, b)
    b.say(CONTROL, "hold: the api is moving")
    res = pass_(pol, reg, b, led, first=True)
    assert res.assigned == 0 and assigned(b) == []
    assert res.levers == [f"On hold: ann@wexby.example said `hold` on {CONTROL}, so agents get no new items until "
                          "`release` there."]
    (f,) = health.check(pol, led, T0 + timedelta(minutes=b.clock), T0)[-1:]
    assert (f.kind, f.data["issue"]) == ("control_hold", CONTROL)
    b.say(CONTROL, "release")
    res = pass_(pol, reg, b, led)
    assert res.assigned == 3 and res.levers == []
    assert [r for r, *_ in lever_words(led)] == ["command.hold", "control.hold", "command.release",
                                                  "control.release"]       # the engine's commands and the lever's own


def test_a_hold_said_on_another_issue_is_not_the_lever(pol, reg, board):
    b, led = board, SQLiteLedger()
    planned(pol, reg, b)
    b.file("Other", "x", {}, ("member", "u-ann"), key="WX-2", status="todo")
    b.say("WX-2", "hold")
    assert pass_(pol, reg, b, led, first=True).assigned == 3


@pytest.mark.parametrize("word", ["release WX-7", "Release [WX-7](mention://issue/i-7) - the login form first"])
def test_a_release_naming_an_issue_acts_on_it_and_leaves_the_hold(pol, reg, board, word):
    b, led = board, SQLiteLedger()
    planned(pol, reg, b)
    b.say(CONTROL, "hold")
    b.say(CONTROL, word)                                    # the owner starts one item, not every one
    res = pass_(pol, reg, b, led, first=True)
    assert res.assigned == 0 and assigned(b) == []
    assert control.levers(CONTROL, led).held is not None
    words = lever_words(led)
    assert ("command.release", "proceed") in [(r, v) for r, v, _ in words]     # the engine took it, for WX-7
    assert [r for r, *_ in words if r.startswith("control.")] == ["control.hold"]


def test_a_hold_naming_an_issue_holds_nothing_else(pol, reg, board):
    b, led = board, SQLiteLedger()
    planned(pol, reg, b)
    b.file("Other", "x", {}, ("member", "u-ann"), key="WX-2", status="todo")
    b.say(CONTROL, "hold WX-2")
    res = pass_(pol, reg, b, led, first=True)
    assert res.assigned == 3 and res.levers == []
    assert control.levers(CONTROL, led).held is None
    assert [r for r, *_ in lever_words(led)] == ["command.hold"]       # on the control row, and no lever


# --- capacity -------------------------------------------------------------------------------------------------------
def test_capacity_sets_how_many_items_a_role_takes_and_capacity_alone_goes_back(pol, reg, board):
    b, led = board, SQLiteLedger()
    planned(pol, reg, b)
    b.say(CONTROL, "capacity builder 1")
    res = pass_(pol, reg, b, led, first=True)
    assert assigned(b) == [("WX-31", "a-builder", None), ("WX-32", "a-tester", None)]    # WX-33 waits for a slot
    assert res.levers == [f"Builder takes 1 item at once, set on {CONTROL}; its role file says 2."]
    (t,) = [t for t in led.transitions("board:WX-31") if t.rule == dispatch.RULE]
    assert t.reason == "Gave WX-31 to Builder, as Builder: 1 of 1 at once."
    b.say(CONTROL, "capacity Builder")
    res = pass_(pol, reg, b, led)
    assert res.assigned == 1 and assigned(b)[-1] == ("WX-33", "a-builder", None) and res.levers == []
    assert lever_words(led) == [
        ("control.capacity", "proceed", "Builder takes 1 item at once, was 2."),
        ("control.capacity", "proceed", "Builder takes 2 items at once again, as its role file says, was 1."),
    ]


def test_capacity_0_gives_the_role_nothing(pol, reg, board):
    b, led = board, SQLiteLedger()
    planned(pol, reg, b)
    b.say(CONTROL, "capacity Builder 0")
    pass_(pol, reg, b, led, first=True)
    assert assigned(b) == [("WX-32", "a-tester", None)]
    assert control.levers(CONTROL, led).capacity["builder.md"][0] == 0


@pytest.mark.parametrize("text,reason", [
    ("capacity Designer 2", "Designer is no role in your register, so nothing changed. The roles that take items: "
                            "Builder, Chief of staff, Planner, Tester."),
    ("capacity Reviewer 2", "Reviewer takes no items, so its capacity changes nothing. The roles that take items: "
                            "Builder, Chief of staff, Planner, Tester."),
    ("capacity Builder 1.5", "1.5 is not a whole number of 0 or more, so nothing changed. Say `capacity Builder 2`."),
    ("capacity Builder -1", "-1 is not a whole number of 0 or more, so nothing changed. Say `capacity Builder 2`."),
    ("capacity", "Say which role and how many items at once, such as `capacity Builder 2`."),
])
def test_a_capacity_word_the_register_cannot_take_is_refused_with_its_reason(pol, reg, board, text, reason):
    b, led = board, SQLiteLedger()
    planned(pol, reg, b)
    b.say(CONTROL, text)
    assert pass_(pol, reg, b, led, first=True).assigned == 3
    assert lever_words(led) == [("control.capacity", "refuse", reason)]
    assert control.levers(CONTROL, led).capacity == {}


def test_a_role_whose_name_says_takes_is_set_by_its_file(rules, pol, board):
    (rules / "roles" / "night-takes.md").write_text(ROLE.format(name="Night takes"))
    reg = roles.load(rules)
    b, led = board, SQLiteLedger()
    b.say(CONTROL, "capacity Night takes 4")
    pass_(pol, reg, b, led, first=True)
    lv = control.levers(CONTROL, led)
    (night,) = [r for r in reg if r.name == "Night takes"]
    assert list(lv.capacity) == ["night-takes.md"] and lv.slots(night) == 4


# --- watch and rules on ---------------------------------------------------------------------------------------------
def posted(b: Board) -> list:
    return [(m, p) for m, p, *_ in b.sent]


def test_watch_posts_nothing_until_rules_on(pol, reg, board):
    b, led = board, SQLiteLedger()
    planned(pol, reg, b)
    b.say(CONTROL, "watch: the first week again")
    sent = len(b.sent)
    b.say("WX-7", "ship", ("member", "u-dev"))              # a word without the right: an ask on any other pass
    res = pass_(pol, reg, b, led, first=True)
    assert len(b.sent) == sent and assigned(b) == []      # no assignment, no comment, no ask
    assert res.levers == [f"The watch week: ann@wexby.example said `watch` on {CONTROL}, so nothing is posted until "
                          "`rules on` there."]
    assert [r.id for r in led.rows(kind="request")] and led.get("board:WX-7") is not None    # recorded all the same
    assert control.levers(CONTROL, led).back is False       # the first watch week: no `rules on` before it
    b.say(CONTROL, "rules on")
    res = pass_(pol, reg, b, led)
    assert res.assigned == 3 and res.levers == []
    assert lever_words(led) == [
        ("control.watch", "proceed", "Back to the watch week: Mandately records and posts nothing until `rules on`."),
        ("control.rules_on", "proceed", "Rules on: Mandately posts again where connections.yml turns writes on."),
    ]
    b.say(CONTROL, "watch")
    pass_(pol, reg, b, led)
    lv = control.levers(CONTROL, led)
    assert lv.watching is not None and lv.back is True      # switched back after rules on: the header's Watch only


def test_rules_on_never_turns_on_a_connection_the_file_leaves_off(pol, reg, board):
    b, led = board, SQLiteLedger()
    planned(pol, reg, b)
    b.say(CONTROL, "watch")
    b.say(CONTROL, "rules on")
    sent = len(b.sent)
    res = pass_(pol, reg, b, led, first=True, writes=False)
    assert len(b.sent) == sent and res.assigned == 0
    assert [v for _, v, _ in lever_words(led)] == ["proceed", "proceed"]


class Forge(FakeForge):
    """A git connection with one open change, counting the merge checks posted on it."""
    name, writes = "github", True
    capabilities = frozenset()                      # it gives no capability's methods

    def __init__(self) -> None:
        self.checks: list[tuple] = []

    def events(self, since, until):
        return []

    def open_changes(self):
        return [{"ref": "wexby/api#5", "repo": "wexby/api", "sha": "abc1234", "paths": ["src/a.py"],
                 "issue": "WX-7"}]

    def check(self, repo, sha, conclusion, summary):
        self.checks.append((repo, sha, conclusion))


def test_watch_stops_the_merge_check_and_rules_on_brings_it_back(pol, reg, board):
    b, led, forge = board, SQLiteLedger(), Forge()
    b.say(CONTROL, "watch")

    def go(first=False):
        b.tick()
        return watch.run_once(pol, led, connect(b, "mul_mand"), forge, start=T0 - timedelta(minutes=5) if first
                              else None, now=T0 + timedelta(minutes=b.clock), roles=reg, control_issue=CONTROL)
    go(first=True)
    assert forge.checks == []
    b.say(CONTROL, "rules on")
    assert go().checks == 1 and len(forge.checks) == 1


# --- who may say them, and where -------------------------------------------------------------------------------------
@pytest.mark.parametrize("text,rule", [("capacity Builder 1", "control.capacity"), ("watch", "control.watch"),
                                       ("rules on", "control.rules_on"), ("release", "command.release"),
                                       ("shift", "control.shift"), ("shift end", "control.shift_end")])
def test_a_word_from_someone_without_the_right_is_refused_and_changes_nothing(pol, reg, board, text, rule):
    b, led = board, SQLiteLedger()
    planned(pol, reg, b)
    b.say(CONTROL, "hold")
    if text == "rules on":
        b.say(CONTROL, "watch")
    b.say(CONTROL, text, DEV)
    pass_(pol, reg, b, led, first=True)
    (t,) = [t for t in led.transitions(f"board:{CONTROL}") if t.rule == rule and t.actor == "dev@wexby.example"]
    assert t.verdict == "refuse"
    assert control.levers(CONTROL, led).held is not None and assigned(b) == []
    assert control.levers(CONTROL, led).capacity == {}


def test_an_agent_may_not_say_a_lever_word(pol, reg, board):
    b, led = board, SQLiteLedger()
    b.say(CONTROL, "watch", ("agent", "a-builder"))
    pass_(pol, reg, b, led, first=True)
    assert lever_words(led) == [("control.watch", "refuse",
                                 "multica-agent:a-builder is not a person; only a person may say `watch`, so it "
                                 "changes nothing.")]


def test_a_lever_word_on_another_issue_or_without_a_control_issue_is_no_command(pol, reg, board):
    b, led = board, SQLiteLedger()
    planned(pol, reg, b)
    b.say("WX-7", "capacity Builder 0")
    b.say("WX-7", "watch")
    res = pass_(pol, reg, b, led, first=True)
    assert res.assigned == 3 and lever_words(led) == []
    assert not any(t.rule.startswith("control.") for t in led.transitions())

    b2, led2 = Board(), SQLiteLedger()                    # no control issue named: no levers at all
    b2.file("Control", "x", {}, ("member", "u-ann"), key=CONTROL, status="todo")
    b2.say(CONTROL, "watch")
    pass_(pol, reg, b2, led2, first=True, issue=None)
    assert not any(t.rule.startswith("control.") for t in led2.transitions())


def test_a_lever_word_is_recorded_once_across_passes(pol, reg, board):
    b, led = board, SQLiteLedger()
    b.say(CONTROL, "capacity Builder 1")
    pass_(pol, reg, b, led, first=True)
    pass_(pol, reg, b, led)
    assert len(lever_words(led)) == 1


def test_a_reworded_reason_leaves_every_lever_as_it_was(pol, reg, board):
    b, led = board, SQLiteLedger()
    for word in ("hold", "capacity Builder 3", "capacity Tester 0", "capacity Tester", "watch"):
        b.say(CONTROL, word)
    pass_(pol, reg, b, led, first=True)

    def now():
        lv = control.levers(CONTROL, led)
        return (lv.held and lv.held.event, {f: n for f, (n, _) in lv.capacity.items()},
                lv.watching and lv.watching.event)
    before = now()
    assert before[0] and before[1] == {"builder.md": 3} and before[2]
    led.db.execute("UPDATE transitions SET reason = 'Builder takes 9 items at once again. Rules on.'")
    led.db.commit()
    assert now() == before


# --- mand health ----------------------------------------------------------------------------------------------------
def test_mand_health_lists_each_lever_in_effect(pol, reg, board):
    b, led = board, SQLiteLedger()
    for word in ("hold", "capacity Builder 3", "watch"):
        b.say(CONTROL, word)
    pass_(pol, reg, b, led, first=True)
    found = [f for f in health.check(pol, led, T0 + timedelta(minutes=b.clock), T0) if f.kind.startswith("control_")]
    assert [(f.kind, f.count) for f in found] == [("control_hold", 1), ("control_capacity", 1), ("control_watch", 1)]
    assert found[1].data["roles"] == [{"role": "builder.md", "items": 3, "by": "ann@wexby.example"}]


# --- the check hook -------------------------------------------------------------------------------------------------
def control_comment(text: str, minutes: int, who: Actor = test_check.ANN) -> Event:
    return Event("board", "issue.comment", test_check.T0 + timedelta(minutes=minutes), CONTROL, who, {"text": text},
                 id=f"multica:k{minutes}")


def test_the_check_hook_is_silent_while_watch_stands_on_the_control_issue(repo):  # noqa: F811
    from test_check import sh
    conns = repo / ".mandately" / "connections.yml"
    conns.write_text(conns.read_text() + f"  control: {CONTROL.lower()}\n")
    sh(repo, "git", "commit", "--quiet", "-am", "the control issue")
    sh(repo, "git", "push", "--quiet", "origin", "HEAD:main")
    events = [issue(), control_comment("watch", 1)]
    assert brief(repo, test_check.Board(events)) == (0, "", [])
    events.append(control_comment("rules on", 2, Actor("dev@wexby.example", "Dev")))     # no right: still silent
    assert brief(repo, test_check.Board(events)) == (0, "", [])
    events.append(control_comment("rules on", 3))
    assert context(brief(repo, test_check.Board(events))[1]).startswith("Mandately: this session works on WX-12")


def test_a_teams_own_word_for_hold_counts_on_the_control_issue(rules, reg, board):
    (rules / "lifecycle.yml").write_text((rules / "lifecycle.yml").read_text() + "\nwords:\n  pause: hold\n")
    pol = policy.load(rules)
    b, led = board, SQLiteLedger()
    planned(pol, reg, b)
    b.say(CONTROL, "pause")
    assert pass_(pol, reg, b, led, first=True).assigned == 0
    assert control.levers(CONTROL, led).held is not None


# --- pause, pause until, stop and resume (STK-3039) ------------------------------------------------------------------
class Queue(Board):
    """The board with Multica's queue: runs an agent was woken for that no daemon has started yet, which a cancel ends
    and a rerun queues again as a new run."""

    def __init__(self) -> None:
        super().__init__()
        self.queue: list[dict] = []
        self.cancels: list[str] = []
        self.reruns: list[str] = []
        self.refusing = 0                       # how many cancels the board turns away, as Multica does a started run

    def __call__(self, method, url, headers, body):
        if self.refusing and urllib.parse.urlsplit(url).path.endswith("/cancel"):
            self.refusing -= 1
            return 409, {}, b'{"message": "the run has started"}'
        return super().__call__(method, url, headers, body)

    def queued(self, key: str, task: str, agent: str = "a-planner") -> None:
        self.queue.append({"id": task, "issue_id": self.issues[key]["id"], "agent_id": agent, "status": "queued"})

    def _read(self, parts, q):
        if parts == ["api", "agent-task-snapshot"]:
            return [dict(t) for t in self.queue]
        return super()._read(parts, q)

    def _write(self, method, parts, data, by):
        if parts[3:4] == ["tasks"] and parts[5:] == ["cancel"]:
            next(t for t in self.queue if t["id"] == parts[4])["status"] = "cancelled"
            self.cancels.append(parts[4])
            return {}
        if parts[3:] == ["rerun"]:
            self.reruns.append(data["task_id"])
            self.queued(self.key_of(parts[2]), f"{data['task_id']}-again")
            return {}
        return super()._write(method, parts, data, by)


@pytest.fixture
def queue() -> Queue:
    b = Queue()
    b.file("Control", "Where we steer Mandately.", {}, ("member", "u-ann"), key=CONTROL, status="todo")
    b.say("WX-7", "release")
    b.run("WX-7", "t-plan", "a-planner")
    return b


def amsterdam(minutes: float) -> str:
    """T0 and `minutes`, as a time of day in Amsterdam (UTC+1 in November)."""
    return (T0 + timedelta(minutes=minutes, hours=1)).strftime("%H:%M")


@pytest.mark.parametrize("text,said,until,note", [
    ("pause", "pause", "", ""), ("**Pause**: the api moves", "pause", "", "the api moves"),
    ("pause until 18:00", "pause", "18:00", ""), ("pause until 18:00: dinner", "pause", "18:00", "dinner"),
    ("Pause until 9:30 - the deploy", "pause", "9:30", "the deploy"),
    ("pause until 18.00: dinner", "pause", "18:00", "dinner"), ("stop", "stop", "", ""),
    ("Stop.", "stop", "", ""), ("resume - all clear", "resume", "", "all clear"),
])
def test_a_mode_word_is_read_from_the_first_line(text, said, until, note):
    w = control.parse(text)
    assert (w.lever, w.said, w.until, w.rule) == ("mode", said, until, f"control.{said}")
    assert note in w.note


@pytest.mark.parametrize("text", ["Pause the deploy", "stop the build", "resume work on WX-7", "pause until tomorrow",
                                  "pause until 18:00 tomorrow", "pause until 18:00:30", "paused",
                                  "stopped", "Stop. Something is wrong"])
def test_a_sentence_is_no_mode_word(text):
    assert control.parse(text) is None


def test_pause_until_holds_dispatch_until_then_and_lifts_itself(rules, reg, queue):
    (rules / "people.yml").write_text((rules / "people.yml").read_text() + "timezone: Europe/Amsterdam\n")
    pol = policy.load(rules)
    b, led = queue, SQLiteLedger()
    planned(pol, reg, b)
    end = amsterdam(60)
    b.say(CONTROL, f"pause until {end}")
    res = pass_(pol, reg, b, led, first=True)
    when = f"{end} on 16 November (Europe/Amsterdam)"
    assert res.assigned == 0 and assigned(b) == []
    assert res.levers == [f"Paused: ann@wexby.example said `pause` on {CONTROL}, so only expedite work starts until "
                          f"{when} or `resume` there."]
    lv = control.levers(CONTROL, led)
    assert (lv.mode, lv.until) == ("pause", T0 + timedelta(minutes=60))
    b.tick(60)
    res = pass_(pol, reg, b, led)
    assert res.assigned == 3 and res.levers == []
    assert lever_words(led) == [
        ("control.pause", "proceed", f"Paused until {when}: only expedite work starts until then, or until `resume`. "
                                     "Other runs not started yet are cancelled, and run again then."),
        ("control.resume", "proceed", f"The pause ann@wexby.example said ended at {when}: work starts again, and the "
                                      "runs it cancelled run again."),
    ]
    (t,) = [t for t in led.transitions(f"board:{CONTROL}") if t.rule == control.RESUME]
    assert (t.actor, t.at) == ("mandately", T0 + timedelta(minutes=60))
    pass_(pol, reg, b, led)
    assert [r for r, *_ in lever_words(led)].count("control.resume") == 1        # recorded once


def test_a_pause_until_a_time_already_past_today_ends_tomorrow(pol):
    said = T0 + timedelta(hours=10)                                             # 19:00 UTC
    assert control.next_time(18, 0, said, timezone.utc) == T0 + timedelta(days=1, hours=9)
    assert control.next_time(18, 0, T0, timezone.utc) == T0 + timedelta(hours=9)


def test_a_pause_lets_expedite_work_start(pol, reg, board):
    b, led = board, SQLiteLedger()
    b.issues["WX-7"]["metadata"]["class"] = "expedite"
    planned(pol, reg, b)
    b.say(CONTROL, "pause")
    assert pass_(pol, reg, b, led, first=True).assigned == 3
    assert control.levers(CONTROL, led).until is None


def test_stop_lets_nothing_start_expedite_included_until_resume(pol, reg, queue):
    b, led = queue, SQLiteLedger()
    b.issues["WX-7"]["metadata"]["class"] = "expedite"
    planned(pol, reg, b)
    b.say(CONTROL, "stop: the api is down")
    res = pass_(pol, reg, b, led, first=True)
    assert res.assigned == 0
    assert res.levers == [f"Stopped: ann@wexby.example said `stop` on {CONTROL}, so nothing starts, expedite work "
                          "included, and runs not started yet are cancelled until `resume` there."]
    b.say(CONTROL, "resume")
    res = pass_(pol, reg, b, led)
    assert res.assigned == 3 and res.levers == []
    assert [(r, v) for r, v, _ in lever_words(led)] == [("control.stop", "proceed"), ("control.resume", "proceed")]


def test_stop_cancels_a_queued_run_once_and_resume_starts_it_again(pol, reg, queue):
    b, led = queue, SQLiteLedger()
    b.queued("WX-7", "t-q")
    b.say(CONTROL, "stop")
    res = pass_(pol, reg, b, led, first=True)
    assert (res.cancelled, b.cancels) == (1, ["t-q"])
    b.queue[0]["status"] = "queued"                         # the board still lists it on the next pass
    res = pass_(pol, reg, b, led)
    assert (res.cancelled, b.cancels) == (0, ["t-q"])       # cancelled once
    (t,) = [t for t in led.transitions(f"board:{CONTROL}") if t.rule == control.CANCEL]
    assert t.reason == f"Cancelled the run t-q on WX-7 before it started: `stop` stands on {CONTROL}. It runs again " \
                       "once it may start."
    b.say(CONTROL, "resume")
    res = pass_(pol, reg, b, led)
    assert (res.rerun, b.reruns) == (1, ["t-q"])
    assert (pass_(pol, reg, b, led).rerun, b.reruns) == (0, ["t-q"])      # started again once
    assert lever_words(led)[-2] == ("control.resume", "proceed", "Resumed: work starts again, and the runs the stop "
                                                                 "cancelled run again.")
    assert lever_words(led)[-1][:2] == ("control.rerun", "record")          # bookkeeping, beside the word


def test_a_run_started_again_after_a_sign_in_failure_waits_for_the_setup_checks_proof(pol, reg, queue):
    """STK-3115: on an issue whose last run failed on the model's sign-in, the run a stop cancelled starts again only
    once the setup check on the daemon's machine has proven the sign-in since (core.rerun `gated`)."""
    from mandately.cli import ready
    b, led = queue, SQLiteLedger()
    b.queued("WX-7", "t-q")
    b.say(CONTROL, "stop")
    pass_(pol, reg, b, led, first=True)
    run = next(r for r in b.runs["WX-7"] if r["id"] == "t-plan")
    run.update(status="failed", completed_at=b.tick(), failure_reason="agent_error.provider_auth_or_access")
    b.say(CONTROL, "resume")
    res = pass_(pol, reg, b, led)
    assert led.get("board:WX-7").data["signin"]["event"]
    assert (res.rerun, b.reruns) == (0, [])                              # nothing starts, and the pass says why
    assert res.levers == ["The run t-q on WX-7 was not started again: it waits for Claude Code's sign-in: a run on "
                          "WX-7 failed on it, and the setup check on the daemon's machine has not proven it since. "
                          "Tried again on the next pass."]

    def proof(state: str, detail: str) -> None:
        ready.record(led, [ready.Piece("signin", "Claude Code's sign-in", state, detail)], "daemon-box",
                     T0 + timedelta(minutes=b.clock), part="signin")
    proof("missing", "Claude refused the daemon's sign-in (401), so your agents' runs fail")
    res = pass_(pol, reg, b, led)
    assert (res.rerun, b.reruns) == (0, [])                              # a failed proof starts nothing either
    assert "the setup check says Claude refused the daemon's sign-in (401)" in res.levers[0]
    assert led.get("board:WX-7").data["signin"]                          # and the problem stays
    proof("ok", "signed in for the daemon's user, and Claude answered one short turn")
    res = pass_(pol, reg, b, led)
    assert (res.rerun, b.reruns, res.levers) == (1, ["t-q"], [])


def test_a_pause_cancels_only_runs_that_may_not_start_and_a_closed_issues_run_never_runs_again(pol, reg, queue):
    b, led = queue, SQLiteLedger()
    b.file("Hotfix", "x", {"class": "expedite"}, ("member", "u-ann"), key="WX-2", status="todo")
    b.file("Old", "x", {}, ("member", "u-ann"), key="WX-3", status="todo")
    b.queued("WX-7", "t-7")
    b.queued("WX-2", "t-2")
    b.queued("WX-3", "t-3")
    b.say(CONTROL, "pause")
    res = pass_(pol, reg, b, led, first=True)
    assert (res.cancelled, sorted(b.cancels)) == (2, ["t-3", "t-7"])       # the expedite run goes on
    b.move("WX-3", "done")
    b.say(CONTROL, "resume")
    res = pass_(pol, reg, b, led)
    assert (res.rerun, b.reruns) == (1, ["t-7"])
    reasons = [t.reason for t in led.transitions(f"board:{CONTROL}") if t.rule == control.RERUN]
    assert sorted(reasons) == ["Started the run t-7 on WX-7 again: it may start now.",
                               "The run t-3 on WX-3 does not run again: its issue is closed."]


def test_a_stop_then_a_pause_starts_the_expedite_run_again_and_holds_the_rest(pol, reg, queue):
    b, led = queue, SQLiteLedger()
    b.file("Hotfix", "x", {"class": "expedite"}, ("member", "u-ann"), key="WX-2", status="todo")
    b.queued("WX-7", "t-7")
    b.queued("WX-2", "t-2")
    b.say(CONTROL, "stop")
    assert pass_(pol, reg, b, led, first=True).cancelled == 2
    b.say(CONTROL, "pause")
    res = pass_(pol, reg, b, led)
    assert (res.cancelled, res.rerun, b.reruns) == (0, 1, ["t-2"])


def test_an_item_of_a_request_admitted_expedite_keeps_its_run_under_a_pause_and_loses_it_under_a_stop(rules, queue):
    """The class selection.yml's admission gives is kept on the request's row only, never on its items, and no metadata
    `class` says it: the item's run is still expedite work, which dispatch gives under the pause."""
    selecting(rules, {"wip": 5})
    sel = yaml.safe_load((rules / "selection.yml").read_text())
    sel["class"] = [{"when": [], "then": "expedite", "why": "every request is a hotfix here"}]
    (rules / "selection.yml").write_text(yaml.safe_dump(sel, sort_keys=False))
    pol, reg = policy.load(rules), roles.load(rules)
    b, led = queue, SQLiteLedger()
    planner_call(pol, reg, b, {"issue": "WX-7", "items": ITEMS[:1]})
    pass_(pol, reg, b, led, first=True)
    (item,) = items_of(b, "WX-7")
    assert led.get("board:WX-7").data["admission"]["class"] == "expedite"
    assert "admission" not in led.get(f"board:{item}").data
    assert not any((led.get(f"board:{k}").data.get("metadata") or {}).get("class") for k in ("WX-7", item))
    b.queued(item, "t-item")
    b.say(CONTROL, "pause")
    assert (pass_(pol, reg, b, led).cancelled, b.cancels) == (0, [])         # expedite work runs under a pause
    assert control.class_of(item, led) == "expedite"
    b.say(CONTROL, "stop")
    assert (pass_(pol, reg, b, led).cancelled, b.cancels) == (1, ["t-item"])  # nothing runs under a stop


def test_a_cancel_the_board_refused_is_said_on_the_pass_line_and_tried_again(pol, reg, queue):
    b, led = queue, SQLiteLedger()
    b.queued("WX-7", "t-q")
    b.say(CONTROL, "stop")
    b.refusing = 1
    res = pass_(pol, reg, b, led, first=True)
    assert (res.cancelled, b.cancels) == (0, [])
    assert res.levers[-1].startswith("The run t-q on WX-7 was not cancelled: ")
    assert res.levers[-1].endswith(". Tried again on the next pass.")
    assert (pass_(pol, reg, b, led).cancelled, b.cancels) == (1, ["t-q"])


def test_no_run_is_cancelled_with_the_boards_writes_off(pol, reg, queue):
    b, led = queue, SQLiteLedger()
    b.queued("WX-7", "t-q")
    b.say(CONTROL, "stop")
    res = pass_(pol, reg, b, led, first=True, writes=False)
    assert (res.cancelled, b.cancels) == (0, [])
    assert control.levers(CONTROL, led).mode == "stop"     # recorded all the same


@pytest.mark.parametrize("text,by,reason", [
    ("pause until 25:00", ("member", "u-ann"), "25:00 is no time of day, so nothing changed. Say `pause until 18:00`."),
    ("stop", DEV, "dev@wexby.example said `stop` without holding `release`, so it changes nothing."),
])
def test_a_mode_word_that_cannot_stand_is_refused_and_changes_nothing(pol, reg, board, text, by, reason):
    b, led = board, SQLiteLedger()
    planned(pol, reg, b)
    b.say(CONTROL, text, by)
    assert pass_(pol, reg, b, led, first=True).assigned == 3
    assert lever_words(led)[-1][1:] == ("refuse", reason)
    assert control.levers(CONTROL, led).mode == "run"


def test_resume_with_nothing_paused_changes_nothing(pol, reg, board):
    b, led = board, SQLiteLedger()
    b.say(CONTROL, "resume")
    pass_(pol, reg, b, led, first=True)
    assert lever_words(led) == [("control.resume", "proceed", "Nothing was paused or stopped, so work goes on as it "
                                                              "was.")]


def test_the_team_time_zone_is_checked_as_people_yml_is_read(rules):
    (rules / "people.yml").write_text((rules / "people.yml").read_text() + "timezone: Mars/Olympus\n")
    with pytest.raises(policy.PolicyError, match="people.yml: timezone `Mars/Olympus` is no time zone"):
        policy.load(rules)
    assert policy.load(PACKS / "default").tz is None                  # without it, the machine's


# --- connections.yml ------------------------------------------------------------------------------------------------
def test_connections_yml_names_the_control_issue_for_the_core_never_the_connection(tmp_path):
    from mandately.cli import local
    (tmp_path / "connections.yml").write_text("board:\n  kind: multica\n  workspace: wexby\n  control: ' wx-1'\n")
    conns = local.load_connections(tmp_path)
    assert conns["board"]["control"] == CONTROL
    board = local.build_adapter("board", conns["board"], {"token": "mul_mand", "transport": Board()})
    assert not hasattr(board, "control")
    (tmp_path / "connections.yml").write_text("board:\n  kind: multica\n  workspace: wexby\n  control: the first one\n")
    with pytest.raises(local.CliError, match="`board.control` is the key of your control issue, such as WX-1"):
        local.load_connections(tmp_path)


# --- the control issue made and found by its tag (STK-3080) ---------------------------------------------------------
class Tagging(FakeBoard):
    """A board that lists tagged issues, oldest first, and files one."""
    capabilities = frozenset({"issues", "runs"})

    def __init__(self, keys=(), error=None):
        self.keys, self.error, self.filed = list(keys), error, []

    def tagged(self, mark):
        assert mark == {"mandately": "control"}
        return list(self.keys)

    def file_issue(self, title, description, project=None, assignee=None, metadata=None, parent=None):
        if self.error:
            raise self.error
        self.filed.append((title, metadata))
        return "WX-40"


def test_the_control_issue_is_the_files_then_the_ledgers_mark_then_the_tagged_one_on_the_board():
    led = SQLiteLedger()
    assert control.resolve(None, led) is None and control.resolve(None, led, Tagging()) is None
    assert control.resolve(None, led, Tagging(["WX-4", "WX-6"])) == "WX-4"
    control.keep("WX-9", led)
    assert control.resolve(None, led, Tagging(["WX-4"])) == "WX-9"                    # the mark beats a search
    assert control.resolve(CONTROL, led, Tagging(["WX-4"])) == CONTROL                  # the file beats the mark
    assert control.find(FakeBoard()) == (None, [])                                         # a board that cannot list


def test_ensure_names_finds_or_makes_the_control_issue_and_keeps_it_as_the_ledgers_mark():
    led = SQLiteLedger()
    board = Tagging(["WX-4", "WX-6"])
    assert control.ensure(board, led, CONTROL) == (CONTROL, "named", []) and control.at_issue(led) == CONTROL
    led = SQLiteLedger()
    assert control.ensure(board, led) == ("WX-4", "found", ["WX-6"]) and control.at_issue(led) == "WX-4"
    assert board.filed == []
    led, board = SQLiteLedger(), Tagging()
    assert control.ensure(board, led) == ("WX-40", "made", []) and control.at_issue(led) == "WX-40"
    assert board.filed == [("Mandately control", {"mandately": "control"})]
    assert control.ensure(board, led) == ("WX-40", "named", []) and len(board.filed) == 1   # the mark: never twice
    assert control.ensure(FakeBoard(), SQLiteLedger()) == (None, "none", [])


def test_an_issue_filed_but_not_tagged_is_kept_by_its_mark_and_never_filed_again():
    from mandately.adapters.base import PartlyFiled, WritesOff
    led = SQLiteLedger()
    board = Tagging(error=PartlyFiled("multica", "WX-41", {"mandately": "control"}, "timeout"))
    assert control.ensure(board, led) == ("WX-41", "made", []) and control.at_issue(led) == "WX-41"
    board.error = WritesOff("multica", "board")
    assert control.ensure(board, led)[1] == "named"                                    # no second issue, no write
    with pytest.raises(WritesOff):
        control.ensure(board, SQLiteLedger())


def test_the_watch_reads_the_levers_on_an_issue_it_found_by_its_mark(pol, reg, board):
    led = SQLiteLedger()
    control.keep(CONTROL, led)
    board.say(CONTROL, "hold")
    pass_(pol, reg, board, led, first=True, issue=control.resolve(None, led))
    assert control.levers(control.at_issue(led), led).held is not None
