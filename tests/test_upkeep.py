"""Outcome 8's five numbers in one read (STK-5763): whether Mandately runs without a person stepping in, read from the
ledger by core.metrics `upkeep` as each number's source counts it, a day and over 7 days against the 7 before, each
against its target in lifecycle.yml `repeats.targets` (the default pack's, a team's in place). `mand health --json`
gives them under `upkeep`.

On 2026-12-14 a session's own count of escape lines skipped `repeated (STK-a, STK-b)` lines: here each class is
counted by the parser core.repeats keeps them with. Every name and time here is made up for the test."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import yaml

from mandately import cli
from mandately.core import heals, health, loops_reads, metrics, policy, reactions, repeats, schema
from mandately.core.events import Actor, Event
from mandately.core.ledger import Row, SQLiteLedger, Transition
from mandately.core.policy import Reaction
from test_headline_health import AGENT, ANN, PERSON, REV, pol, rules  # noqa: F401 - `pol`, `rules` are fixtures
from test_repeats import DOCTOR, counting, rules_of, seen

UNTIL = datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc)      # a Tuesday: the 7 days are 24 to 30 November
KIND = "failed_runs"


def day(d: int, h: float = 10) -> datetime:
    """Hour `h` of `d` November 2026."""
    return datetime(2026, 11, d, tzinfo=timezone.utc) + timedelta(hours=h)


def line(led, own, issue: str, text: str, at: datetime) -> None:
    """A comment on `issue` at `at` with an escape line, as the watch's pass hears it (core.repeats `heard`)."""
    assert repeats.heard(Event("board", "issue.comment", at, issue, AGENT, {"text": text}, id=f"c-{issue}-{at}"),
                         own, led)


def repeat(led, cls: str, at: datetime, rule: str) -> None:
    """A repeat request of `cls` filed, or opened again, at `at`."""
    rid = f"{repeats.KIND}:{cls}/1"
    led.put(Row(rid, repeats.KIND, repeats.OPEN, at, at, data={"class": cls, "kind": KIND, "round": 1}))
    led.record(Transition(rid, at, repeats.OPEN, health.BOT.id, health.BOT.type, event=f"{rid}@{at}", rule=rule))


def healed(led, unit: str, at: datetime, row: str, kind: str = KIND) -> None:
    """The heals.yml row `row` heals the finding of `unit`, recorded as core.reactions records it (its REACTION)."""
    rid = health.finding_id(kind, unit)
    heals.healed(Reaction(key=f"heals.{row}", on="finding.open", heal="rerun check", verify_min=30),
                 SimpleNamespace(row=led.get(rid)), f"{rid}@{at}#heal.{row}", "Ran its check again.",
                 {reactions.REACTION: row}, at, led)


def by_hand(led, unit: str, at: datetime, who: Actor) -> None:
    """`who` fixes the finding of `unit` by hand, as the heal tool records it (core.heals `hand`)."""
    heals.hand(led.get(health.finding_id(KIND, unit)), "upkeep", "clear wait", f"Cleared the wait on {unit}.", who,
               SimpleNamespace(name="Doctor"), led, at)


def spell(pol, led, monkeypatch, at: datetime, unit: str, fix, back: datetime | None = None) -> None:
    """`unit` found at `at`, fixed 5 minutes on by `fix(at)`, found no more 10 minutes on; found again at `back`, then
    no more an hour later."""
    seen(pol, led, monkeypatch, at, unit)
    fix(at + timedelta(minutes=5))
    seen(pol, led, monkeypatch, at + timedelta(minutes=10))
    if back is not None:
        seen(pol, led, monkeypatch, back, unit)
        seen(pol, led, monkeypatch, back + timedelta(hours=1))


def said(led, who: str, at: datetime, issue: str = "WX-1", **data) -> None:
    """`who`'s `release` on `issue` at `at`, as it stood: a decision `measure` counts."""
    led.put(Row(f"board:{issue}", "request", "todo", at, at))
    led.record(Transition(f"board:{issue}", at, "todo", who, "person", from_state="todo", event=f"{issue}@{who}@{at}",
                          verdict="proceed", rule="command.release", data=data))


def week_of_upkeep(pol, monkeypatch):
    """A week of each kind of upkeep, and one escape line and one request filed the week before."""
    led, own = SQLiteLedger(), counting(pol, escapes={"days": 14})
    line(led, own, "WX-2", "Escape class: one-off -> .mandately/lifecycle.yml: `reactions.red`", day(20))
    for n, (issue, says) in enumerate([("WX-3", "one-off"), ("WX-4", "one-off"), ("WX-5", "one-off"),
                                       ("WX-6", "repeated (WX-3, WX-4)"), ("WX-7", "design"), ("WX-8", "maybe")]):
        line(led, own, issue, f"Done.\n\n**Escape class: {says} -> src/thing.py: `step`**", day(25 + n // 3, n))
    repeat(led, "a.py: f", day(20), repeats.FILED)
    for n in range(5):
        repeat(led, f"b{n}.py: f", day(25, n), repeats.FILED)
    for n in range(2):
        repeat(led, f"b{n}.py: f", day(27, n), repeats.REOPENED)
    spell(pol, led, monkeypatch, day(25), "board:WX-20", lambda at: healed(led, "board:WX-20", at, "slots"))
    spell(pol, led, monkeypatch, day(26), "board:WX-21", lambda at: healed(led, "board:WX-21", at, "slots"),
          back=day(26, 20))                                                     # back within 24 hours
    spell(pol, led, monkeypatch, day(27), "board:WX-22", lambda at: by_hand(led, "board:WX-22", at, PERSON))
    spell(pol, led, monkeypatch, day(28), "board:WX-23", lambda at: by_hand(led, "board:WX-23", at, DOCTOR))
    spell(pol, led, monkeypatch, day(30, 20), "board:WX-24", lambda at: healed(led, "board:WX-24", at, "stuck"))
    said(led, ANN, day(28))
    said(led, REV, day(28, 11))                                                 # not the owner
    said(led, ANN, day(28, 12), issue="WX-2", **{"for": "WX-2"})                # a word's copy for another issue
    return led


def test_each_number_is_counted_as_its_source_counts_it_and_read_against_its_target(rules, pol, monkeypatch):
    """Each number as its source counts it, and Flows > Heals (STK-5768) reads it as it is: every row of heals.yml, the
    pack's then the team's, a row the team turns off keeping the pack's words, beside this same read."""
    led = week_of_upkeep(pol, monkeypatch)
    u = metrics.upkeep(pol, led, UNTIL)
    assert (u["since"], u["until"], len(u["days"]), u["hold_h"]) == (
        "2026-11-10T00:00:00+00:00", "2026-12-01T00:00:00+00:00", 21, 24)
    w = u["week"]
    assert (w["escape_lines"], w["escapes"], w["by_class"]) == (
        6, 0.9, {"one-off": 3, "repeated": 1, "design": 1, "other": 1})        # `repeated (WX-3, WX-4)` included
    assert (w["filed"], w["reopened"], w["reopened_share"]) == (5, 2, 0.4)
    assert w["heals"] == {"held": 1, "back": 1, "pending": 1, "share": 0.5, "rows": {
        "slots": {"held": 1, "back": 1, "pending": 0, "share": 0.5},
        "stuck": {"held": 0, "back": 0, "pending": 1, "share": None}}}         # cleared 14 hours before it is read
    assert (w["person_fixes"], w["owner_answers_n"], w["owner_answers"]) == (1, 1, 0.1)    # never the doctor's
    b = u["before"]
    assert (b["escape_lines"], b["filed"], b["reopened"], b["heals"]["share"], b["owner_answers_n"]) == (1, 1, 0, None, 0)
    assert u["targets"] == {
        "escapes": {"at_most": 10, "value": 0.9, "met": "met"},
        "reopened": {"at_most": 0.2, "value": 0.4, "met": "not met"},
        "heals_held": {"at_least": 0.9, "value": 0.5, "met": "not met", "lowest": {"row": "slots", "share": 0.5}},
        "person_fixes": {"at_most": 0, "value": 1, "met": "not met"}}
    assert (u["met"], u["days_met"]) == ("not met", 0)
    days = {d["day"]: d for d in u["days"]}
    assert days["2026-11-25"]["escapes"] == {"one-off": 3, "repeated": 0, "design": 0, "other": 0}
    assert days["2026-11-27"]["person_fixes"] == 1 and days["2026-11-28"]["person_fixes"] == 0
    assert [d["met"] for d in u["days"]][5:17] == [None] + [True] * 10 + [False]   # 26 November's heal came back
    (rules / "heals.yml").write_text("heals:\n  slots: {off: true}\n  ours:\n    when: [finding_open, finding is late]\n"
                                     "    then: escalate\n    why: our own\n")
    pack = yaml.safe_load((policy.DEFAULT_PACK / "heals.yml").read_text())
    h = loops_reads.heals(pol, rules, led, UNTIL)
    rows = {r["name"]: r for r in h["rows"]}
    assert [*rows] == [*pack["heals"], "ours"] and h["commands"] == [*pack["commands"]] and h["upkeep"] == u
    assert (rows["slots"]["off"], rows["slots"]["title"], rows["slots"]["from"]) == (True, pack["heals"]["slots"]["title"], "team")
    assert (rows["ours"]["from"], rows["stuck"]["from"], rows["ours"]["then"]) == ("team", "default pack", "escalate")
    assert loops_reads.heals(pol, rules, None, UNTIL)["upkeep"] is None          # mand admin with no stack: the rows


def test_a_team_s_targets_and_hold_hours_are_read_in_place_of_the_pack_s(pol, monkeypatch):
    """Each target and the hours a heal must hold are rule rows: a team's block replaces the pack's, and a number with
    no row is shown with no target."""
    led = week_of_upkeep(pol, monkeypatch)
    own = rules_of(pol, schema.over(pol.repeats, targets={"escapes": {"at_most": 0.5}}, hold_h=6))
    u = metrics.upkeep(own, led, UNTIL)
    assert u["targets"] == {"escapes": {"at_most": 0.5, "value": 0.9, "met": "not met"}}
    assert u["week"]["heals"]["rows"]["slots"] == {"held": 2, "back": 0, "pending": 0, "share": 1.0}   # back after 10 h
    quiet = rules_of(pol, schema.over(pol.repeats, targets={"escapes": {"at_most": 1}}))
    u = metrics.upkeep(quiet, led, UNTIL)
    assert (u["met"], u["days_met"]) == ("met", 15)        # every day with 7 days read before it


def test_a_share_with_nothing_to_share_is_met_only_while_nothing_it_counts_came(pol):
    led = SQLiteLedger()
    assert metrics.upkeep(pol, led, UNTIL)["targets"]["reopened"] == {"at_most": 0.2, "value": None, "met": "met"}
    repeat(led, "b.py: f", day(29), repeats.REOPENED)                           # opened again, none filed
    assert metrics.upkeep(pol, led, UNTIL)["targets"]["reopened"]["met"] == "not met"


def test_mand_health_json_gives_the_five_numbers_under_upkeep(rules, pol, tmp_path, capsys):
    state = tmp_path / "state"
    state.mkdir()
    led = SQLiteLedger(state / "ledger.db")
    led.set_cursor("watch:board", datetime.now(timezone.utc))
    assert cli.main(["-C", str(rules.parent), "health", "--unmerged", "--state", str(state), "--json"]) == 0
    u = json.loads(capsys.readouterr().out)["upkeep"]
    assert set(u["targets"]) == {"escapes", "reopened", "heals_held", "person_fixes"} and u["met"] == "met"
    assert set(u["week"]) >= {"escapes", "reopened_share", "heals", "person_fixes", "owner_answers"}
    assert cli.main(["-C", str(rules.parent), "health", "--unmerged", "--state", str(state)]) == 0
    assert "upkeep" not in capsys.readouterr().out
