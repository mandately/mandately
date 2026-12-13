"""A person's own test box (STK-3035): made by the Minter on its first start, started and stopped by its hours, and on
`up` and `down` on its standing issue; never deleted by the Minter's sweep, never counted against `max_boxes`. Through
`watch.run_once` against the Minter tests' board, forge and cloud in memory (fake_cloud.py): no real cloud or network.

T0 is Monday 7 December 2026, 09:00 UTC; Dev's box runs 06:00 to 15:00 UTC, Monday to Friday, on WX-50."""
from __future__ import annotations

import shutil
import subprocess
from datetime import datetime, time, timedelta, timezone
from pathlib import Path

import pytest
import yaml

from conftest import aged, blanked, private_pack
from fake_cloud import FakeCloud
from mandately.adapters.base import COST, KEEP, UNTIL, stamp
from mandately.adapters.conformance import check_cloud
from mandately.core import boxes, health, minter, personal, policy, watch
from mandately.core.events import Actor, Event
from mandately.core.ledger import SQLiteLedger
from test_minter import ANN, DEV, PACKS, SHA1, SHA2, T0, TREE, Board, Forge, change, issue

OPS, NOBODY = "ops@wexby.example", "guest@wexby.example"
BOX = "WX-50"
KEY = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIAGIYNLoYukYcUqPCrWnRpuljCgWGXYFR3LiSkoy200j dev@laptop"
HOURS = {"issue": BOX, "days": ["mon", "tue", "wed", "thu", "fri"], "start": "06:00", "stop": "15:00",
         "timezone": "UTC"}


def at(day: int, hh: int, mm: int = 0) -> datetime:
    """`day` days after Monday 7 December 2026, at hh:mm UTC."""
    return datetime(2026, 12, 7 + day, hh, mm, tzinfo=timezone.utc)


def rules(tmp: Path, **box) -> Path:
    d = tmp / ".mandately"
    if d.exists():
        shutil.rmtree(d)
    shutil.copytree(PACKS / "default", d)
    (d / "people.yml").write_text(yaml.safe_dump({
        "owner": [ANN], "roles": {"release": [ANN], "go": [ANN], "ship": [ANN], "box": [OPS], "accept": [DEV]},
        "agents": ["agent-claude"], "boxes": {DEV: {**HOURS, **box}}}, sort_keys=False))
    return d


@pytest.fixture
def pol(tmp_path) -> policy.PolicySet:
    return policy.load(rules(tmp_path))


def said(when: datetime, text: str, who: str = DEV, kind: str = "person", edited: bool = False) -> Event:
    return Event("board", "issue.comment", when, BOX, Actor(who, who, kind), {"text": text, "edited": edited},
                 id=f"c:{when.isoformat()}:{who}")


class Team:
    """The watch's passes over a board holding WX-50 and the words said there, with a cloud in memory."""

    def __init__(self, tmp: Path, pol, cfg: boxes.Settings | None = None, changes=None, **meta) -> None:
        self.pol = pol
        self.board = Board([Event("board", "issue.created", T0 - timedelta(minutes=1), BOX, Actor(ANN, "Ann"),
                                  {"status": "todo", "title": "Dev's box"}, id="g:box"), *([issue(**meta)] if meta
                                                                                         else [])])
        self.forge = Forge(changes or [], {SHA1: dict(TREE), SHA2: dict(TREE)})
        self.cloud = FakeCloud(tmp / "cloud")
        self.cfg = cfg or boxes.Settings()
        self.ledger = SQLiteLedger(tmp / "ledger.db")
        self.first = True

    def say(self, when: datetime, text: str, **kw) -> None:
        self.board.held.append(said(when, text, **kw))

    def run(self, now: datetime) -> watch.PassResult:
        res = watch.run_once(self.pol, self.ledger, self.board, self.forge, start=T0 - timedelta(minutes=5)
                             if self.first else None, now=now, cloud=self.cloud, box_settings=self.cfg)
        self.first = False
        return res

    def notes(self) -> list[str]:
        return [t for ref, t in self.board.posted if ref == BOX]

    def row(self):
        return self.ledger.get(f"box:personal/{DEV}")

    def running(self) -> bool:
        return bool(self.cloud.running())


# --- the rules -----------------------------------------------------------------------------------------------------


def test_the_default_pack_names_no_box():
    assert policy.load(PACKS / "default").boxes == ()


def test_a_box_takes_the_teams_time_zone_and_monday_to_friday_without_its_own(tmp_path):
    d = rules(tmp_path, timezone=None, days=None, key=KEY)
    doc = yaml.safe_load((d / "people.yml").read_text())
    doc["boxes"][DEV] = {"issue": "wx-50", "start": "08:30", "stop": "17:00", "key": KEY}
    doc["timezone"] = "Europe/Amsterdam"
    (d / "people.yml").write_text(yaml.safe_dump(doc))
    (b,) = policy.load(d).boxes
    assert (b.issue, b.days, b.timezone, b.key) == (BOX, personal.WORKDAYS, "Europe/Amsterdam", KEY)
    assert personal.newest_edge(b, at(0, 9)) == ("start", at(0, 7, 30))      # 08:30 in Amsterdam is 07:30 UTC


def test_a_box_made_without_an_up_runs_until_the_next_working_days_stop(pol):
    import dataclasses
    (b,) = pol.boxes
    assert personal.next_stop(b, at(0, 9)) == at(0, 15)         # inside Monday's hours: Monday's stop
    assert personal.next_stop(b, at(4, 16)) == at(7, 15)        # after Friday's: Monday's, past the weekend
    assert personal.next_stop(dataclasses.replace(b, days=()), at(0, 9)) == at(7, 9)    # no working day: a week on


def test_hours_past_midnight_end_the_morning_after_so_a_friday_night_never_runs_the_box_all_weekend(tmp_path):
    (b,) = policy.load(rules(tmp_path, start="22:00", stop="06:00")).boxes
    assert personal.in_hours(b, at(4, 23))                      # Friday night's hours
    assert not any(personal.in_hours(b, t) for t in (at(5, 7), at(6, 12), at(7, 5)))   # the weekend is not paid for
    assert personal.newest_edge(b, at(5, 7)) == ("stop", at(5, 6))     # Friday's hours end Saturday 06:00
    assert personal.in_hours(b, at(1, 5))                       # Monday night's hours, on Tuesday morning
    assert personal.next_stop(b, at(4, 23)) == at(5, 6)         # a box made Friday night says it runs until then
    assert personal.up_until(b, at(5, 1), 1) == at(5, 6)        # an `up` inside Friday night's hours runs to their end
    assert personal.up_until(b, at(0, 1), 1) == at(0, 2)        # Sunday has no hours to end on Monday morning


@pytest.mark.parametrize("box,says", [
    ({"start": "6:00 am"}, "boxes.dev@wexby.example.start is a time of day as HH:MM"),
    ({"stop": "06:00"}, "`start` and `stop` are the same time"),
    ({"days": ["monday", "someday"]}, "boxes.dev@wexby.example.days lists days of the week"),
    ({"timezone": "Mars/Olympus"}, "timezone: `Mars/Olympus` is no time zone"),
    ({"issue": "the box"}, "boxes.dev@wexby.example.issue is the box's standing issue"),
    ({"key": "my laptop's key"}, "key is one OpenSSH public key"),
    ({"size": "large"}, "`size` is not a key here"),
])
def test_a_mistake_in_a_box_names_its_key(tmp_path, box, says):
    with pytest.raises(policy.PolicyError, match=says.replace("(", r"\(").replace("`", "`")):
        policy.load(rules(tmp_path, **box))


def test_a_box_is_a_persons_own(tmp_path):
    d = rules(tmp_path)
    doc = yaml.safe_load((d / "people.yml").read_text())
    for who, says in (("agent-claude", "is an agent"), (NOBODY, "is nobody people.yml names")):
        (d / "people.yml").write_text(yaml.safe_dump({**doc, "boxes": {who: HOURS}}))
        with pytest.raises(policy.PolicyError, match=says):
            policy.load(d)
    (d / "people.yml").write_text(yaml.safe_dump({**doc, "boxes": {DEV: HOURS, OPS: HOURS}}))
    with pytest.raises(policy.PolicyError, match="WX-50 is another box's issue already"):
        policy.load(d)


@pytest.mark.parametrize("text,word", [
    ("up", (personal.UP, None)), ("Up 4", (personal.UP, 4)), ("up 4h", (personal.UP, 4)),
    ("**up** 6 hours", (personal.UP, 6)), ("up: the demo is at 5", (personal.UP, None)),
    ("down", (personal.DOWN, None)), ("Down - done for today", (personal.DOWN, None)),
    ("up 30", (personal.UP, 30)),
])
def test_up_and_down_are_read_from_the_first_line(text, word):
    assert personal.word(text) == word


@pytest.mark.parametrize("text", ["up 4 more hours please", "down 3", "upgrade the box", "the box is down", "", "start",
                                  "stop"])
def test_a_sentence_is_no_box_word(text):
    assert personal.word(text) is None


def test_the_key_goes_in_once_however_often_the_startup_runs(tmp_path, pol):
    box = pol.boxes[0].__class__(**{**pol.boxes[0].__dict__, "key": KEY})
    script = personal.startup(box).removeprefix(boxes.STARTUP)
    (tmp_path / ".ssh").mkdir()
    for _ in range(2):
        subprocess.run(["bash", "-c", script], env={"MANDATELY_HOME": str(tmp_path), "PATH": "/usr/bin:/bin"},
                       check=True)
    assert (tmp_path / ".ssh" / "authorized_keys").read_text() == KEY + "\n"
    assert personal.startup(pol.boxes[0]) == boxes.STARTUP


# --- the hours and the words ---------------------------------------------------------------------------------------
def test_a_word_makes_the_box_and_the_working_day_stops_and_starts_it_keeping_its_disk(tmp_path, pol):
    t = Team(tmp_path, pol)
    t.run(at(0, 9))
    assert t.row().state == "planned" and t.cloud.made == {} and t.notes() == []    # the edges so far are history
    t.say(at(0, 9, 1), "up 2")
    t.run(at(0, 9, 2))
    [(box, made)] = t.cloud.made.items()
    name = minter.box_name(f"box:personal/{DEV}")
    assert made["name"] == name and made["labels"][KEEP] == "true" and made["labels"][COST] == boxes.COST
    assert made["labels"][UNTIL] == stamp(at(0, 15))        # 2 hours from 09:01, or the day's stop when later
    assert t.notes() == [f"`up`: the box runs until 15:00 on 7 December (UTC). Made box {name} ({box}). It boots now, "
                         "in a few minutes.\n"]
    (made["dir"] / "work.txt").write_text("my branch")
    t.run(at(0, 12))
    assert len(t.notes()) == 1                                # nothing came due, nothing posted
    t.run(at(0, 15, 1))
    assert not t.running() and t.row().state == "stopped" and (made["dir"] / "work.txt").read_text() == "my branch"
    assert t.notes()[-1] == (f"The `up` ran out at 15:00 on 7 December (UTC). The working day ends at 15:00 on 7 "
                             f"December (UTC). Box {name} is stopping. Its disk is kept, and `up` starts it again.\n")
    t.run(at(1, 6, 1))
    assert t.running() and t.row().state == "up" and list(t.cloud.made) == [box]       # the same box, started again
    assert t.notes()[-1] == (f"The working day starts at 06:00 on 8 December (UTC). Box {name} is starting, with its "
                             "disk as it was.\n")
    assert [tr.rule for tr in t.ledger.transitions(t.row().id)] == ["minter.planned", "minter.up", "minter.stopped",
                                                                   "minter.up"]


def test_up_holds_the_box_past_the_days_end_and_down_stops_it_now(tmp_path, pol):
    t = Team(tmp_path, pol)
    t.run(at(0, 9))
    t.say(at(0, 14), "up 24")
    t.run(at(0, 14, 1))
    t.run(at(0, 15, 1))
    assert t.running() and len(t.notes()) == 1          # the day's stop leaves it running
    t.say(at(0, 20), "down: done", who=OPS)              # a person holding `box`
    t.run(at(0, 20, 1))
    assert not t.running() and t.notes()[-1].startswith("`down`: the box stops now. Box ")
    t.run(at(1, 6, 1))
    assert t.running()                                   # the next day starts as usual
    t.run(at(1, 14, 1))
    assert t.running() and len(t.notes()) == 3          # the `up` ran out while the day held the box: no note


def test_an_up_on_a_day_off_runs_its_hours_and_then_stops(tmp_path, pol):
    t = Team(tmp_path, pol)
    t.run(at(5, 9))                                      # Saturday
    t.say(at(5, 10), "up 4")
    t.run(at(5, 10, 1))
    assert t.running() and "runs until 14:00 on 12 December (UTC)" in t.notes()[-1]
    t.run(at(5, 14, 1))
    assert not t.running() and t.notes()[-1].startswith("The `up` ran out at 14:00 on 12 December (UTC). Box ")
    t.run(at(6, 10))                                     # Sunday: no edge, nothing posted
    assert len(t.notes()) == 2 and not t.running()


def test_an_up_that_runs_into_the_next_working_day_never_stops_the_box_inside_its_hours(tmp_path, pol):
    t = Team(tmp_path, pol)
    t.run(at(0, 21))
    t.say(at(0, 22), "up 10")                            # Monday 22:00, until Tuesday 08:00
    t.run(at(0, 22, 1))
    assert t.running() and "runs until 08:00 on 8 December (UTC)" in t.notes()[-1]
    t.run(at(1, 6, 1))
    t.run(at(1, 8, 1))
    assert t.running() and len(t.notes()) == 1          # the hours hold it: the `up` ran out without a stop or note
    t.run(at(1, 15, 1))
    assert not t.running() and t.notes()[-1].startswith("The working day ends at 15:00 on 8 December (UTC). Box ")
    assert "ran out" not in t.notes()[-1]


def test_an_up_on_a_day_off_that_runs_into_the_next_days_hours_is_stopped_by_that_days_end(tmp_path, pol):
    t = Team(tmp_path, pol)
    t.run(at(6, 19))                                     # Sunday
    t.say(at(6, 20), "up 12")                            # until Monday 08:00
    t.run(at(6, 20, 1))
    assert t.running() and "runs until 08:00 on 14 December (UTC)" in t.notes()[-1]
    t.run(at(7, 9))                                      # one pass over Monday's start and the `up`'s end
    assert t.running() and len(t.notes()) == 1
    t.run(at(7, 15, 1))
    assert not t.running() and t.notes()[-1].startswith("The working day ends at 15:00 on 14 December (UTC). Box ")


def test_an_up_never_stops_a_persons_box_inside_the_hours():
    box = personal.Box("dev", "STK-2243", personal.WORKDAYS, time(6), time(15), "UTC")
    st, _, _ = personal.plan(box, None, [], at(0, 21))
    up = [(at(0, 22), "c:1#box:up=10", personal.UP, 10)]   # Monday 22:00, until Tuesday 08:00
    st, want, _ = personal.plan(box, st, up, at(0, 22, 1))
    assert want == personal.RUNNING and st["up_until"] == at(1, 8).isoformat()
    for now in (at(1, 6), at(1, 8)):
        st, want, notes = personal.plan(box, st, up, now)
        assert want == personal.RUNNING and not any("ran out" in n for _, n in notes)
    assert st["up_until"] is None
    st, want, notes = personal.plan(box, st, up, at(1, 15))
    assert want == personal.STOPPED and notes == [(False, "The working day ends at 15:00 on 8 December (UTC)")]
    assert personal.in_hours(box, at(1, 8)) and not personal.in_hours(box, at(1, 15)) \
        and not personal.in_hours(box, at(5, 8))


def test_after_a_gap_only_the_newest_edge_acts(tmp_path, pol):
    t = Team(tmp_path, pol)
    t.run(at(0, 9))
    t.say(at(0, 9, 1), "up")
    t.run(at(0, 9, 2))
    t.run(at(3, 10))                                     # the watch was down from Monday to Thursday morning
    assert t.running() and len(t.notes()) == 1          # Thursday's start: the box ran already, no note
    assert [tr.rule for tr in t.ledger.transitions(t.row().id)] == ["minter.planned", "minter.up"]


def test_only_the_boxs_person_a_holder_of_box_or_the_owner_moves_it(tmp_path, pol):
    t = Team(tmp_path, pol)
    t.run(at(0, 9))
    t.say(at(0, 9, 1), "up", who=NOBODY)
    t.say(at(0, 9, 2), "up", who="agent-claude", kind="agent")
    t.say(at(0, 9, 3), "up", edited=True)
    t.say(at(0, 9, 4), "up 0")
    t.run(at(0, 9, 5))
    assert t.cloud.made == {} and t.notes() == []
    words = [(tr.rule, tr.verdict, tr.reason) for tr in t.ledger.transitions(f"board:{BOX}")
             if tr.rule.startswith("box.")]
    assert words == [
        ("box.up", "refuse", f"{NOBODY} said `up` on {DEV}'s box without holding `box`, so it changes nothing."),
        ("box.up", "refuse", "agent-claude is not a person; only a person may say `up`, so it changes nothing."),
        ("box.up", "refuse", "`up` is in an edited comment, so it changes nothing. Say it in a new one."),
        ("box.up", "refuse", "Say how many hours, 1 to 24, such as `up 4`. Nothing changed.")]
    t.say(at(0, 9, 6), "up 30", who=ANN)                 # the owner; 30 hours are 24
    t.run(at(0, 9, 7))
    assert t.running() and "runs until 09:06 on 8 December (UTC)" in t.notes()[-1]
    assert [tr.event for tr in t.ledger.transitions(f"board:{BOX}") if tr.verdict == "proceed"][-1].endswith(
        "#box:up=24")


def test_an_ups_hours_are_read_from_its_data_and_a_ledger_from_before_reads_alike(tmp_path, pol):
    """STK-3335: a word's record carries the comment it was said in (`base`) and a standing `up` its hours, as data;
    the box reads the same words with no value in any event id, and from the same ledger made old and migrated."""
    t = Team(tmp_path, pol)
    t.run(at(0, 9))
    t.say(at(0, 9, 1), "up 4")
    t.say(at(0, 9, 2), "up", who=NOBODY)                 # refused: no hours read
    t.say(at(0, 9, 3), "up")
    t.say(at(0, 9, 4), "down", who=OPS)
    t.run(at(0, 9, 5))
    box = personal.of_issue(BOX, pol.boxes)

    def said(led) -> list[tuple]:
        return [(when, rule, hours) for when, _, rule, hours in personal.words(box, led)]
    got = said(t.ledger)
    assert got == [(at(0, 9, 1), personal.UP, 4), (at(0, 9, 3), personal.UP, 3), (at(0, 9, 4), personal.DOWN, None)]
    assert {tr.data["base"] for tr in t.ledger.transitions(f"board:{BOX}") if tr.rule.startswith("box.")} == \
        {f"c:{at(0, 9, m).isoformat()}:{who}" for m, who in ((1, DEV), (2, NOBODY), (3, DEV), (4, OPS))}
    assert said(blanked(t.ledger, tmp_path / "blank.db")) == got
    assert said(aged(t.ledger, tmp_path / "old.db")) == got


def test_up_and_down_count_only_on_the_boxs_issue(tmp_path, pol):
    t = Team(tmp_path, pol, verify="true", changes=[])
    t.run(at(0, 9))
    t.board.held.append(Event("board", "issue.comment", at(0, 9, 1), "WX-7", Actor(DEV, DEV), {"text": "up",
                                                                                               "edited": False}))
    t.run(at(0, 9, 2))
    assert t.cloud.made == {}


def test_a_box_between_states_is_asked_again_on_a_later_pass(tmp_path, pol):
    t = Team(tmp_path, pol)
    t.run(at(0, 9))
    t.say(at(0, 9, 1), "up")
    t.run(at(0, 9, 2))
    t.cloud.between = 1                                  # the box is still booting
    t.say(at(0, 9, 3), "down")
    t.run(at(0, 9, 4))
    assert t.running() and t.notes()[-1].startswith("`down`: the box stops now. Box ")
    assert t.notes()[-1].endswith("is still starting, so a later pass stops it.\n")
    t.run(at(0, 9, 5))
    assert not t.running() and t.notes()[-1].endswith("is stopping. Its disk is kept, and `up` starts it again.\n")
    t.run(at(0, 9, 6))
    assert len(t.notes()) == 3


def test_a_box_gone_from_the_cloud_is_made_again_on_the_next_start(tmp_path, pol):
    t = Team(tmp_path, pol)
    t.run(at(0, 9))
    t.say(at(0, 9, 1), "up")
    t.run(at(0, 9, 2))
    [first] = t.cloud.made
    t.cloud.delete(first)                                # deleted in the cloud by hand
    t.say(at(0, 10), "up")
    t.run(at(0, 10, 1))
    assert len(t.cloud.running()) == 1 and t.cloud.running() != [first]
    assert "is gone from the cloud. Made box" in t.notes()[-1]


def test_a_box_made_before_its_record_is_taken_not_made_twice(tmp_path, pol):
    t = Team(tmp_path, pol)
    t.run(at(0, 9))
    row_id = f"box:personal/{DEV}"
    t.cloud.create(minter.box_name(row_id), "true", {**minter.labels(t.ledger, row_id), KEEP: "true"})
    t.say(at(0, 9, 1), "up")
    t.run(at(0, 9, 2))
    assert len(t.cloud.made) == 1 and t.row().data["id"] == "fake-1" and "Found box" in t.notes()[-1]


def by_hand(t: Team, name: str = "dev-box") -> str:
    """A machine someone made in the cloud by hand, stopped, with Dev's work on its disk: no label of Mandately's."""
    box = t.cloud.create(name, "true", {})
    t.cloud.made[box].update(stopped=True, booting=0, booted=True, address="10.0.0.7")
    (t.cloud.made[box]["dir"] / "work.txt").write_text("my branch")
    return box


def test_a_box_on_a_named_machine_is_started_and_stopped_and_never_made_or_deleted(tmp_path):
    """A person who has a machine already (one made by hand, with their work on its disk) names it under `machine`:
    the watch starts and stops that one by the hours and the words, and never makes or deletes one."""
    t = Team(tmp_path, policy.load(rules(tmp_path, machine="dev-box")))
    hand = by_hand(t)
    t.run(at(0, 9))
    t.say(at(0, 9, 1), "up 2")
    t.run(at(0, 9, 2))
    assert list(t.cloud.made) == [hand] and t.cloud.running() == [hand] and t.row().data["id"] == hand
    assert t.notes() == [f"`up`: the box runs until 15:00 on 7 December (UTC). Took dev-box ({hand}), {DEV}'s own "
                         "machine. It is starting, with its disk as it was. It answers at 10.0.0.7.\n"]
    t.run(at(0, 15, 1))
    assert t.cloud.running() == [] and t.row().state == "stopped" and not t.cloud.made[hand]["deleted"]
    assert t.notes()[-1].endswith("Box dev-box is stopping. Its disk is kept, and `up` starts it again.\n")
    t.run(at(1, 6, 1))
    assert t.cloud.running() == [hand] and (t.cloud.made[hand]["dir"] / "work.txt").read_text() == "my branch"
    assert t.notes()[-1].endswith("Box dev-box is starting, with its disk as it was. It answers at 10.0.0.7.\n")
    assert list(t.cloud.made) == [hand]                     # never one made beside it


def test_a_named_machine_that_is_not_in_the_cloud_is_never_made_in_its_place(tmp_path):
    t = Team(tmp_path, policy.load(rules(tmp_path, machine="dev-box")))
    t.run(at(0, 9))
    t.say(at(0, 9, 1), "up")
    t.run(at(0, 9, 2))
    assert t.cloud.made == {} and t.notes()[-1].endswith(
        "No machine named dev-box is in your cloud, and Mandately never makes one in its place: make it there, or take "
        "`machine` out of people.yml.\n")
    hand = by_hand(t)
    t.say(at(0, 10), "up")
    t.run(at(0, 10, 1))
    assert t.cloud.running() == [hand]


def test_naming_a_machine_takes_it_over_from_the_box_mandately_made_and_leaves_that_one(tmp_path):
    """A box the watch made before its person named their own machine: the next start takes the named one, and the
    made one is left as it is, for a person to delete."""
    t = Team(tmp_path, policy.load(rules(tmp_path)))
    t.run(at(0, 9))
    t.say(at(0, 9, 1), "up 8")
    t.run(at(0, 9, 2))
    [made] = t.cloud.made
    hand = by_hand(t)
    t.pol = policy.load(rules(tmp_path, machine="dev-box"))
    t.say(at(0, 10), "up 8")
    t.run(at(0, 10, 1))
    assert t.row().data["id"] == hand and set(t.cloud.running()) == {made, hand}
    assert not t.cloud.made[made]["deleted"]


def test_a_box_names_a_machine_or_a_key_never_both(tmp_path):
    with pytest.raises(policy.PolicyError, match="boxes.dev@wexby.example: `key` is let in when Mandately makes the "
                                                 "box, and a box on `machine` is never made: give one or the other"):
        policy.load(rules(tmp_path, machine="dev-box", key=KEY))
    with pytest.raises(policy.PolicyError, match=r"boxes.dev@wexby.example.machine names the machine by its id or "
                                                 r"its name in your cloud, such as dev-box"):
        policy.load(rules(tmp_path, machine=""))


def test_with_the_clouds_writes_off_nothing_is_made(tmp_path, pol):
    t = Team(tmp_path, pol)
    t.cloud.writes = False
    t.run(at(0, 9))
    t.say(at(0, 9, 1), "up")
    t.run(at(0, 9, 2))
    assert t.cloud.made == {} and t.notes() == []


# --- beside the Minter's boxes -------------------------------------------------------------------------------------
def test_the_minter_never_deletes_a_persons_box_nor_counts_it(tmp_path, pol):
    t = Team(tmp_path, pol, cfg=boxes.Settings(max_boxes=1, idle_hours=1), changes=[change()], verify="true")
    t.run(at(0, 8, 58))
    t.say(at(0, 8, 59), "up 8")
    t.run(at(0, 9))
    personal_box = t.row().data["id"]
    for n in range(1, 4):                                # the change's check: its own box, as if none ran
        t.run(at(0, 9, n))
        t.cloud.settle()
    assert any(text.startswith("Verified on box: pass") for _, text in t.board.posted)
    t.run(at(0, 13))                                     # long idle, past `idle_hours`: the change's box goes
    assert t.cloud.running() == [personal_box]
    lost = {**minter.labels(t.ledger), KEEP: "true", COST: boxes.COST, UNTIL: stamp(at(0, 10))}
    orphan = t.cloud.create("someone-kept", "true", lost)    # a kept box no row names: the sweep leaves it
    t.run(at(0, 13, 1))
    assert set(t.cloud.running()) == {personal_box, orphan}
    assert not [f for f in health.check(pol, t.ledger, at(1, 13), at(0, 0)) if f.kind == "boxes"]


def test_a_cloud_whose_stop_loses_the_disk_fails_conformance(tmp_path):
    class Wiped(FakeCloud):
        def stop(self, box):
            super().stop(box)
            for p in self.made[box]["dir"].glob("*.txt"):
                p.unlink()
    problems = check_cloud(lambda writes: Wiped(tmp_path / ("on" if writes else "off"), writes=writes))
    assert problems == ["start() must bring the box back with its disk as it was before stop()"]
