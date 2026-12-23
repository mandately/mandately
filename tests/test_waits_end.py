"""STK-6056, the check: a wait is a reference to what ends it, written by one function (core.waits `write`), and one
rule ends it when that closes (core.waits `ended_at`), read from the record on every pass, whoever wrote it. Before,
each writer and reader worked out from a wait's words what ended it, and each missed a way: 12 requests from 3 to 19
December 2026 (`stale_waits`, `dated_waits`, `own_item_waits`, `freed_waits`, lifecycle.yml `reactions.after`,
selection.py `lineage_wait`, dispatch.py `_after_met`, `waits.holds`).

The check is parametrized from the writers (WRITERS) and the end kinds (ENDS), never from issue keys: each writer
writes a wait on each end it takes, the wait holds the work, its end comes, and on the next pass it holds nothing. A
wait in words alone holds nothing, and no tool writes one. A scan of the code (`test_every_writer_of_a_wait_is_one_of_
the_check`) holds every function that names the wait mark to this list, so a new writer is in the check before it
lands. On top, the four times that filed STK-6056, replayed as the record holds them: each is red at 5020344d (the
waits as written then held the work after what they waited on happened) and green after.

Every name and time here is made up, but the replays' keys."""
from __future__ import annotations

import ast
import shutil
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

import pytest

from mandately.core import asks, checks, health, policy, tools, waits
from mandately.core.ledger import Row, Transition
from test_doctor import Clinic, heal, team, went_on
from test_heals import issue, ledger
from test_intake import ANN, BO, PACKS, mins

WORK, PARENT, ASK, OTHER, ABOVE = "WX-2", "WX-1", "WX-19", "WX-5", "WX-4"
WRITTEN, BEFORE, ENDED, AFTER = 10, 20, 30, 31          # the minutes: the wait written, read, its end, read again


def released(led, key: str, n: float, who: str = BO) -> None:
    """A person's `release` on `key` at minute `n`, as the engine records it."""
    rid = f"board:{key}"
    led.record(Transition(rid, mins(n), led.get(rid).state, who, "person", from_state=led.get(rid).state,
                          event=f"{rid}:release@{n}", verdict="proceed", rule="command.release"))


def answered(led, rid: str, n: float) -> None:
    """The ask on row `rid` answered at minute `n` (a reply on its issue, on the work or on its parent: core.asks
    records each answer on the ask's row)."""
    row = led.get(rid)
    row.state, row.closed, row.outcome, row.updated = "answered", mins(n), "ok", mins(n)
    led.put(row)


def closed(led, key: str, n: float) -> None:
    row = led.get(f"board:{key}")
    row.state, row.closed, row.outcome = "done", mins(n), "done"
    led.put(row)


def merged(led, key: str, n: float) -> None:
    led.put(Row(id=f"git:wexby/api#{key[3:]}", kind="land", state="merged", opened=mins(n - 5), updated=mins(n),
                closed=mins(n), refs=[f"board:{key}"],
                data={"issue": key, "repo": "wexby/api", "merged_sha": "a" * 40}))


def an_ask(led, on: str, n: float, child: str = "") -> str:
    """An open ask to Ann raised at minute `n` on issue `on`, on its own issue `child` where it has one: its row id."""
    rid = f"ask:{on}:{n:g}"
    led.put(Row(id=rid, kind="ask", state="open", opened=mins(n), updated=mins(n), refs=[f"board:{on}"],
                data={"who": [ANN], "to": ANN, **({"child": child} if child else {})}))
    return rid


# Each end: (what the wait says, opening with its reference; the end, done on the ledger at minute ENDED). The ask's
# answer is read where it lands: on the ask's own issue, on the work, on its parent; a release on the issue or the
# work above it (classes.yml `released_with_parent`).
ENDS = {
    "answered on its own issue": (f"answered {ASK}: Ann's pick of the two covers",
                                  lambda led: answered(led, f"ask:{WORK}:5", ENDED)),
    "answered on the work": (f"answered {WORK}: Ann's pick", lambda led: answered(led, an_ask(led, WORK, 12), ENDED)),
    "answered on its parent": (f"answered {PARENT}: Ann's pick",
                               lambda led: answered(led, an_ask(led, PARENT, 12), ENDED)),
    "released": (f"released {OTHER}: Bo's word on the budget", lambda led: released(led, OTHER, ENDED)),
    "released above it": (f"released {OTHER}: Bo's word", lambda led: released(led, ABOVE, ENDED)),
    "closed": (f"closed {OTHER}: the export", lambda led: closed(led, OTHER, ENDED)),
    "merged": (f"merged {OTHER}: its change", lambda led: merged(led, OTHER, ENDED)),
    "live": (f"live {OTHER}: its fix where it runs", lambda led: closed(led, OTHER, ENDED)),   # no change to go live
    "a day": ("2026-11-17: the window closes", None),
    "a time": ("2026-11-16T09:30Z: the wakeup", None),
}
DAYS = {"a day": "2026-11-17T00:01Z", "a time": "2026-11-16T09:31Z"}     # the read after each comes


def made(tmp_path: Path):
    """The default pack, its doctor Medic (test_doctor.py), a release covering what is under it, and a ledger: WORK
    under PARENT, OTHER under ABOVE, and ASK the open ask's own issue under WORK."""
    pol, reg = team(tmp_path)
    pol.released_with_parent = True
    return pol, reg, work()


def work():
    """The ledger `made` reads."""
    led = ledger()
    for key, parent in ((PARENT, None), (WORK, PARENT), (ABOVE, None), (OTHER, ABOVE)):
        issue(led, key, metadata={}, **({"parent": parent} if parent else {}))
    issue(led, ASK, parent=WORK, metadata={}, route={"kind": "ask", "start": "alone"})
    an_ask(led, WORK, 5, child=ASK)
    return led


def by_tool(pol, reg, led, key: str, says: str, monkeypatch) -> str:
    """`note`'s `waits_on`, in an agent's run on `key` (core.tools `_note`, which writes through core.heals `_wait`)."""
    board = Clinic()
    monkeypatch.setattr(tools.Context, "read", lambda self, k: (led.get(f"board:{k}"), led))
    r = next(t for t in tools.TOOLS if t.name == "note").run(
        tools.Context(policy=pol, board=board, on=True, now=mins(WRITTEN)),
        {"issue": key, "summary": "It waits.", "waits_on": says})
    assert not r.error, r.text
    return board.meta[-1][1]["waiting_on"]


def by_doctor(pol, reg, led, key: str, says: str, monkeypatch) -> str:
    """The doctor's `wait` on a finding it was woken on (core.tools `heal`, core.heals `_wait`)."""
    board = Clinic()
    went_on(pol, reg, led, board, "cracks", key)
    r = heal(pol, reg, led, board, WRITTEN, issue=key, sort="wait", says=says)
    assert not r.error, r.text
    return board.meta[-1][1]["waiting_on"]


def by_plan(tmp_path: Path, says: str) -> str:
    """An item's `waits_on` in the `plan` tool, filed with its mark (core.tools `_plan`), on test_plan_dispatch.py's
    board: its waits on a day or a time; a person is asked once the item is filed, and an issue goes in its `after`."""
    from test_plan_dispatch import ITEMS, ROLE, Board, planner_call
    from mandately.core import roles
    d = tmp_path / "plan" / ".mandately"
    shutil.copytree(PACKS / "default", d)
    (d / "people.yml").write_text(f"owner: [{ANN}]\nroles:\n  release: [{ANN}]\nagents: [multica-agent:a-planner, "
                                  "multica-agent:a-builder, multica-agent:a-tester, mandately@wexby.example]\n")
    for name in ("Builder", "Tester"):
        (d / "roles" / f"{name.lower()}.md").write_text(ROLE.format(name=name))
    b = Board()
    b.say("WX-7", "release")
    b.run("WX-7", "t-plan", "a-planner")
    r = planner_call(policy.load(d), roles.load(d), b, {"issue": "WX-7", "items": [{**ITEMS[0], "waits_on": says}]})
    assert not r["isError"], r
    return b.issues["WX-31"]["metadata"]["waiting_on"]


def by_ask(pol, says: str) -> str:
    """The metadata an ask's own issue is filed with (core.asks `filed_with`, lifecycle.yml `asks.extra`): the ask
    issue waits on its own answer."""
    pol.ask_extra = {"waiting_on": "{person}"}
    return asks.filed_with(pol, ANN)["waiting_on"]


# Each writer, and the ends it takes: the plan takes a day or a time (an issue goes in its `after`, a person is asked),
# an ask's own issue waits on its own answer; `note`, the doctor's `wait` and a person or a session writing the mark
# on the board in the one form take every end.
EVERY = tuple(ENDS)
WRITERS = {"note": EVERY, "doctor": EVERY, "board": EVERY, "plan": ("a day", "a time"),
           "ask issue": ("answered on its own issue",)}


def write(writer: str, end: str, tmp_path, pol, reg, led, monkeypatch) -> tuple[str, str]:
    """(the issue that waits, the mark `writer` wrote for `end`'s wait), as the board's next read keeps it."""
    says = ENDS[end][0]
    key = ASK if writer == "ask issue" else WORK
    text = {"note": lambda: by_tool(pol, reg, led, key, says, monkeypatch),
            "doctor": lambda: by_doctor(pol, reg, led, key, says, monkeypatch),
            "board": lambda: says, "plan": lambda: by_plan(tmp_path, says), "ask issue": lambda: by_ask(pol, says)}[
        writer]()
    row = led.get(f"board:{key}")
    row.data["metadata"], row.data[waits.SINCE] = {"waiting_on": text}, mins(WRITTEN).isoformat()
    led.put(row)
    return key, text


@pytest.mark.parametrize("writer,end", [(w, e) for w, ends in WRITERS.items() for e in ends])
def test_every_writer_writes_a_wait_its_end_ends_on_the_next_pass(tmp_path, monkeypatch, writer, end):
    pol, reg, led = made(tmp_path)
    key, text = write(writer, end, tmp_path, pol, reg, led, monkeypatch)
    ref = waits.ref_of(text)
    assert ref is not None and text == waits.text(ref), text            # it opens with what ends it
    read = lambda at: waits.held(led.get(f"board:{key}"), pol, led, at)    # noqa: E731 - each pass reads the record
    assert read(checks.instant(mins(BEFORE))) is not None, text        # it holds the work
    if ENDS[end][1] is not None:
        ENDS[end][1](led)
    after = DAYS.get(end) or checks.instant(mins(AFTER))
    assert read(after) is None, (text, read(after))                     # and holds nothing once its end came
    assert waits.ended_at(ref, led.get(f"board:{key}"), pol, led, after) is not None


@pytest.mark.parametrize("writer", ["note", "doctor", "plan"])
def test_no_tool_writes_a_wait_in_words_alone_and_one_on_the_board_holds_nothing_and_is_said_once(tmp_path, monkeypatch,
                                                                                                   writer):
    """A wait on a person is the ask to them: words that name nothing that ends it are refused by every tool, and a
    wait set straight on the board in words alone holds nothing; core.reactions `_after` says so once on the work."""
    from mandately.core import reactions
    pol, reg, led = made(tmp_path)
    with pytest.raises(AssertionError, match="names what ends|is no wait"):
        {"note": lambda: by_tool(pol, reg, led, WORK, "Ann: the copy for the form", monkeypatch),
         "doctor": lambda: by_doctor(pol, reg, led, WORK, "Ann: the copy for the form", monkeypatch),
         "plan": lambda: by_plan(tmp_path, "Ann: the copy for the form")}[writer]()
    row = led.get(f"board:{WORK}")
    row.data["metadata"], row.data[waits.SINCE] = {"waiting_on": "Ann: the copy"}, mins(WRITTEN).isoformat()
    led.put(row)
    assert waits.held(row, pol, led, checks.instant(mins(BEFORE))) is None
    x = SimpleNamespace(policy=pol, ledger=led, now=mins(BEFORE))           # what `_after` reads of its pass
    facts = [reactions._wait_answered(r, x) for r in led.rows(kind="request", open_only=True)]
    assert [f.event for f in facts if f is not None] == [f"after:{WORK}:words:{mins(WRITTEN).isoformat()}"]


def test_our_own_rules_read_every_end_through_the_one_rule(tmp_path):
    """Our own rules at main (their copy, tests/own/rules) name the waits `person_wait`, `released_since_wait`,
    `named_closed`, `parked_mark` and `released_since_park` (lifecycle.yml `waits.holds`), file an ask's own issue with
    `waiting_on: '{person}'` (`asks.extra`) and name the mark `waiting_on` (playbooks.yml). Each still reads, through
    the one rule, so this lands before their rows move (STK-6072). core.checks `wait_of` reads the same end: STK-6124's
    release stayed off the Inbox for 9 hours after STK-6123 closed, its mark "closed STK-6123" read as a wait."""
    from conftest import OWN
    from test_intake import rules as intake_rules
    pol = intake_rules(tmp_path, OWN)
    assert asks.filed_with(pol, ANN)["waiting_on"] == f"answered: {ANN}"
    for end, (says, close) in ENDS.items():
        led = work()
        row = led.get(f"board:{WORK}")
        row.data["metadata"], row.data[waits.SINCE] = {"waiting_on": says}, mins(WRITTEN).isoformat()
        led.put(row)
        assert waits.held(row, pol, led, checks.instant(mins(BEFORE))) is not None, end
        assert checks.wait_of(row, pol, led, "2026-11-16").on == says, end
        if close is not None:
            close(led)
        assert waits.held(led.get(f"board:{WORK}"), pol, led, DAYS.get(end) or checks.instant(mins(AFTER))) is None, end
        if close is not None:           # the Inbox, the checks, the cracks read it through `wait_of`: over there too
            assert checks.wait_of(led.get(f"board:{WORK}"), pol, led, "2026-11-16") is None, end
    row.data["metadata"] = {"parked": "the launch moved"}           # a park ends at a release on the work after it
    led.put(row)
    assert waits.held(row, pol, led, checks.instant(mins(BEFORE))) == "parked: the launch moved"
    released(led, WORK, ENDED)
    assert waits.held(row, pol, led, checks.instant(mins(AFTER))) is None


SCANNED = ("waits_on", "waiting_on")        # the wait mark, by its pack name and its default board name
# Every function that names the mark: those that write it, by the writer of WRITERS that runs through it, and those
# that read it, or name another thing of the same name (a change's or an Inbox item's `waits_on`, a screen's filter).
WRITES = {("core/asks.py", "filed_with"): "ask issue", ("core/heals.py", "_wait"): "doctor",
          ("core/tools.py", "_note"): "note", ("core/tools.py", "_plan"): "plan", ("core/tools.py", "_keyed"): "plan",
          ("core/waits.py", "rewrite"): "board"}       # a mark on the board in words, in the one form (`write`)
READS = {("cli/inbox.py", "_item"), ("cli/inbox.py", "again"), ("cli/inbox.py", "named"), ("cli/inbox.py", "renamed"),
         ("cli/pulls.py", "counted"), ("cli/starting.py", "data"), ("core/checks.py", "wait_of"),
         ("core/intake.py", "_waited"), ("core/intake.py", "route"), ("core/open_changes.py", "_why"),
         ("core/open_changes.py", "counts"), ("core/open_changes.py", "opened"), ("core/replay.py", "_stands"),
         ("core/starting_reads.py", "place"), ("core/starting_reads.py", "put"), ("core/waits.py", "mark")}


def test_every_writer_of_a_wait_is_one_of_the_check():
    """A function that names the wait mark is a writer the check runs (WRITES, each one of WRITERS) or a reader
    (READS): a new one fails here until it is one or the other, so no writer of a wait lands outside the check."""
    root = Path(__file__).resolve().parents[1] / "src" / "mandately"
    named = set()
    for p in sorted(root.rglob("*.py")):
        for fn in ast.walk(ast.parse(p.read_text())):
            if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)) and any(
                    isinstance(n, ast.Constant) and n.value in SCANNED for n in ast.walk(fn)):
                named.add((p.relative_to(root).as_posix(), fn.name))
    assert named == set(WRITES) | READS, (sorted(named - set(WRITES) - READS), sorted(set(WRITES) | READS - named))
    assert set(WRITES.values()) <= set(WRITERS)


# --- the four times that filed STK-6056, as the record holds them (STK-6056's notes of 19 December 2026) ----------
# Each is read with core.waits `held` alone, as every pass reads a wait (dispatch, the slots, the time limits), on the
# ledger as it stood: at 5020344d each wait held the work after what it waited on happened.
def at(hhmm: str) -> datetime:
    return datetime.fromisoformat(f"2026-12-19T{hhmm}:00+00:00")


def replay_rows(pol, led, rows: list[tuple]) -> None:
    for key, parent, md, since in rows:
        led.put(Row(id=f"board:{key}", kind="request", state="todo", opened=at("02:00"), updated=at("02:00"),
                    data={"metadata": md, **({"parent": parent} if parent else {}),
                          **({waits.SINCE: at(since).isoformat()} if since else {})}))


def test_stk_6036_a_wait_on_a_release_ends_when_the_release_comes_on_the_work_above(tmp_path):
    """STK-6036, an item of STK-6008, waited on its release: `waiting_on: the owner` (the Doctor, 05:48). The release
    came on STK-6008's parent at 13:29, and the wait stood: only a release on the item itself ended a person's wait. As
    written now, `released STK-6008`, it ends at that release; as written then, words alone, it holds nothing."""
    pol, _ = team(tmp_path)
    pol.released_with_parent = True                      # our own classes.yml
    led = ledger()
    replay_rows(pol, led, [("STK-6004", None, {}, None), ("STK-6008", "STK-6004", {}, None),
                           ("STK-6036", "STK-6008", {"waiting_on": "the owner"}, "05:48")])
    led.record(Transition("board:STK-6004", at("13:29"), "todo", ANN, "person", from_state="todo",
                          event="STK-6004:release", verdict="proceed", rule="command.release"))
    assert waits.held(led.get("board:STK-6036"), pol, led, "2026-12-19T13:30Z") is None
    row = led.get("board:STK-6036")
    row.data["metadata"] = {"waiting_on": "released STK-6008: the owner's release of it"}
    led.put(row)
    assert waits.held(row, pol, led, "2026-12-19T13:30Z") is None


@pytest.mark.parametrize("key,words,since", [
    ("STK-6034", "the owner", "14:00"),                                         # his word on M3, the record's words
    ("STK-6034", "answered STK-6048: the owner's word on M3", "14:00"),          # as `note` writes it now
    ("STK-6033", "PR #2160 waits on STK-6048, the open decide ask to the owner", "16:39")])     # the Doctor's, 16:39
def test_stk_6034_and_stk_6033_a_wait_on_an_ask_ends_when_the_ask_is_answered(tmp_path, key, words, since):
    """STK-6034 and STK-6033 waited on the owner's word, asked on STK-6048, answered `write the hint` there at 18:47,
    the ask's row answered and its issue left open, and both waits stood until a session took them off by hand: one
    named no issue, and the other named the ask, which was read as answered only once its issue closed."""
    pol, _ = team(tmp_path)
    led = ledger()
    replay_rows(pol, led, [("STK-6007", None, {}, None), (key, "STK-6007", {"waiting_on": words}, since),
                           ("STK-6048", key, {"ledger_kind": "ask"}, None)])
    row = led.get("board:STK-6048")
    row.data["route"] = {"kind": "ask", "start": "alone"}
    led.put(row)
    led.put(Row(id=f"ask:{key}:1", kind="ask", state="answered", opened=at("12:00"), updated=at("18:47"),
                closed=at("18:47"), outcome="write the hint", refs=[f"board:{key}"],
                data={"who": [ANN], "child": "STK-6048"}))
    assert waits.held(led.get(f"board:{key}"), pol, led, "2026-12-19T18:48Z") is None


def test_stk_6006_a_wait_on_its_own_items_merge_ends_at_the_merge_and_is_no_finding(tmp_path):
    """STK-6006, an epic, waited on "STK-6030's merge (after STK-6029's)", its own item (the Conductor, 13:31), and the
    watch found `own_item_waits` on it at once (STK-5801, again). A wait on its own item's merge is a wait like any
    other: it ends at that merge, while the item stays open for its quiet days, and nothing finds it."""
    pol, _ = team(tmp_path)
    led = ledger()
    replay_rows(pol, led, [("STK-6006", None, {"waiting_on": "merged STK-6030: STK-6030's merge (after STK-6029's)"},
                            "13:31"), ("STK-6029", "STK-6006", {}, None), ("STK-6030", "STK-6006", {}, None)])
    assert waits.held(led.get("board:STK-6006"), pol, led, "2026-12-19T14:00Z") is not None
    assert not [f for f in health.check(pol, led, at("14:00"), at("13:00")) if "own_item" in f.kind]
    led.put(Row(id="git:wexby/app#2170", kind="land", state="merged", opened=at("14:00"),
                updated=at("15:00"), closed=at("15:00"), refs=["board:STK-6030"],
                data={"issue": "STK-6030", "repo": "wexby/app", "merged_sha": "b" * 40}))
    assert led.get("board:STK-6030").closed is None
    assert waits.held(led.get("board:STK-6006"), pol, led, "2026-12-19T15:01Z") is None


@pytest.mark.parametrize("key,words,on,written,end", [
    ("STK-6032", "STK-6016's merge", "STK-6016", "merged STK-6016: STK-6016's merge", merged),
    ("STK-6028", "STK-6018's merge", "STK-6018", "merged STK-6018: STK-6018's merge", merged),
    ("STK-6065", "STK-6076, the owner's 8 retaken captures (after STK-6001 and STK-6054)", "STK-6076",
     "closed STK-6076: STK-6076, the owner's 8 retaken captures (after STK-6001 and STK-6054)", closed),
    ("STK-6066", "the owner", None, None, None)])
def test_a_wait_the_old_writers_wrote_is_rewritten_in_the_one_form_on_the_first_pass(tmp_path, key, words, on, written,
                                                                                    end):
    """The marks on the board on 20 December 2026 (a person's name put as the owner), written before the one form:
    words alone, which hold nothing, so STK-6032 would be given out before STK-6016's merge. The first pass (core.intake
    `post`) puts each through `write` and sets it on the board, and it holds until its end; its `wait_since` stays. One
    `write` refuses stays words and is said once."""
    from mandately.core import intake, reactions
    from test_heals import Healing
    pol, _ = team(tmp_path)
    led = ledger()
    replay_rows(pol, led, [("STK-6005", None, {}, None), (key, "STK-6005", {"waiting_on": words}, "09:00"),
                           *((k, "STK-6005", {}, None) for k in ("STK-6016", "STK-6018", "STK-6076"))])
    assert waits.held(led.get(f"board:{key}"), pol, led, "2026-12-20T10:00Z") is None        # as it read at deploy
    board = Healing()
    intake.post(intake.Result(), board, pol, led, now=at("10:00").replace(day=20))
    row = led.get(f"board:{key}")
    assert board.meta == ([(key, {"waiting_on": written})] if written else []), board.meta
    assert (waits.mark(row, pol), row.data[waits.SINCE]) == (written or words, at("09:00").isoformat())
    if written is None:
        x = SimpleNamespace(policy=pol, ledger=led, now=at("10:00").replace(day=20))
        assert reactions._wait_answered(row, x).event == f"after:{key}:words:{at('09:00').isoformat()}"
        return
    assert waits.held(row, pol, led, "2026-12-20T10:00Z") == f"waits on {written}"
    end(led, on, 0)
    assert waits.held(led.get(f"board:{key}"), pol, led, "2026-12-20T10:00Z") is None
