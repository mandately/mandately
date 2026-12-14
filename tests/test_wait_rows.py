"""lifecycle.yml's waits, landing and main.holds as rows read by core.selection `decide` (STK-3634): the readers the
tables need (`only`, `every`, `said`), and the rules step that writes format 2's lists of names as those rows
(core.old_rules `to_3`), in memory and on disk. That each wait, close and merge reads as it did is the waits', the
closing's and the merge check's own tests, unchanged but for the rows, and the `waits` replay over the live ledger."""
from __future__ import annotations

import itertools
import random

import pytest
import yaml

from mandately.cli import yamledit
from mandately.core import old_rules, policy, selection

FACTS = ("a", "b", "c", "d")


def _tables(n: int = 300):
    """Random tables over FACTS, each with a catch-all last, and every way the facts can hold."""
    rnd = random.Random(3634)
    for _ in range(n):
        rows = [{"when": [("not " if rnd.random() < 0.3 else "") + f for f in rnd.sample(FACTS, rnd.randint(1, 3))],
                 "then": f"v{i}", "why": f"row {i}"} for i in range(rnd.randint(1, 6))]
        yield [*rows, {"when": [], "then": "none", "why": "catch-all"}]


def _from_each_next_row(rows, facts) -> list[dict]:
    """`decide` read from the first row, then from the row after each that held, until the catch-all decides."""
    out, at = [], 0
    while at < len(rows):
        _, row, _ = selection.decide(rows[at:], facts)
        if not row["when"]:
            break
        out.append(row)
        at = rows.index(row) + 1
    return out


def test_every_is_decide_read_again_from_the_row_after_each_that_held():
    for rows in _tables():
        for values in itertools.product((True, False), repeat=len(FACTS)):
            facts = selection.Facts({}, given=dict(zip(FACTS, values)))
            assert selection.every(rows, facts) == _from_each_next_row(rows, facts)
            assert selection.every(rows, facts) == [r for r in rows[:-1] if all(
                bool(facts[selection.term(t)[0]]) == selection.term(t)[1] for t in r["when"])]


def test_every_leaves_out_a_row_a_fact_not_compared_could_make_hold():
    rows = [{"when": ["a"], "then": "x", "why": "a"}, {"when": ["b"], "then": "y", "why": "b"},
            {"when": [], "then": "none", "why": "catch-all"}]
    facts = selection.Facts({}, given={"a": selection.NOT_COMPARED, "b": True})
    assert [r["then"] for r in selection.every(rows, facts)] == ["y"]


def test_only_reads_the_rows_asked_for_and_the_catch_all():
    rows = old_rules.rows_3("waits", list(old_rules.TO_3["waits"]))
    assert [r["then"] for r in selection.only(rows, ("parked", "above"))] == ["parked", "above", "none"]
    assert selection.only(rows, None) == rows and [r["then"] for r in selection.only(rows, ())] == ["none"]


def test_said_gives_the_first_fact_that_holds_with_words():
    row = {"when": ["not b", "a", "c"], "then": "x", "why": "the row's why"}
    assert selection.said(row, selection.Facts({}, given={"a": True, "b": False, "c": "after WX-1"})) == "after WX-1"
    assert selection.said(row, selection.Facts({}, given={"a": True, "b": False, "c": True})) is None


# --- the step to format 3 ------------------------------------------------------------------------------------------
DEFAULTS = {"holds": ["after", "date", "parked", "person", "above"], "answers": ["release", "closed"],
            "box": ["after"], "merge": ["parked", "cancelled", "land_after"]}


def _lifecycle(**waits) -> dict:
    return {"format": 2, "waits": waits, "landing": {"holds": ["change", "run"], "leaves": ["unreleased", "host"]},
            "main": {"holds": ["same_check"]}}


def test_the_default_lists_read_as_the_default_packs_rows():
    doc = policy.upgraded("lifecycle.yml", _lifecycle(**DEFAULTS))
    pack = policy.default_document("lifecycle.yml")
    assert pack["format"] == policy.RULES_FORMAT
    # the pack's rows but `trial` (STK-5702), which no list of format 2 named
    assert doc["waits"] == {k: [r for r in pack["waits"][k] if r["then"] != "trial"] for k in ("holds", "box", "merge")}
    assert doc["format"] == policy.RULES_FORMAT
    assert [r["then"] for r in doc["landing"]["holds"]] == ["change", "run", "none"]     # the list's order
    assert [r["then"] for r in doc["landing"]["leaves"]] == ["unreleased", "host", "none"]
    assert doc["main"]["holds"] == pack["main"]["holds"]


def test_the_holds_read_in_the_engines_order_and_answers_become_the_rows_not_terms():
    doc = policy.upgraded("lifecycle.yml", _lifecycle(holds=["person", "after", "parked"], answers=["release"]))
    rows = doc["waits"]["holds"]
    assert [r["then"] for r in rows] == ["after", "parked", "person", "none"]       # after, date, parked, person, above
    assert rows[2]["when"] == ["person_wait", "not released_since_wait"]           # no `closed`: no `not named_closed`
    assert "answers" not in doc["waits"]
    assert [r["then"] for r in doc["waits"]["box"]] == ["after", "none"]           # left out, read from the defaults
    assert doc["waits"]["merge"][1]["when"] == ["parked_mark", "not released_since_park"]
    no_release = policy.upgraded("lifecycle.yml", _lifecycle(answers=["closed"]))["waits"]
    assert no_release["holds"][2]["when"] == ["parked_mark"] and no_release["merge"][1]["when"] == ["parked_mark"]


def test_an_empty_list_holds_nothing_and_a_list_left_out_stays_out():
    doc = policy.upgraded("lifecycle.yml", {"format": 2, "main": {"holds": []}, "landing": {"quiet_min": 60}})
    assert doc["main"]["holds"] == [{"when": [], "then": "none", "why": "a red main holds nothing"}]
    assert "waits" not in doc and doc["landing"] == {"quiet_min": 60}


@pytest.mark.parametrize("text", [
    "format: 2\nwaits:\n  holds: [after, parked]  # the waits\n  answers: [release]\n  box: [after]\n"
    "# below\nlanding:\n  holds: [change]\n",
    "format: 2\nwaits:\n  holds:\n    - after\n    - parked\n  answers:\n    - release    # a release\n  box: [after]\n"
    "# below\nlanding:\n  holds: [change]\n"])
def test_the_step_writes_one_row_a_line_takes_answers_out_and_keeps_the_rest(text):
    after = policy.upgrade_text("lifecycle.yml", text, yamledit.put, yamledit.remove)
    doc = yaml.safe_load(after)
    assert doc == policy.upgraded("lifecycle.yml", yaml.safe_load(text)) and doc["format"] == policy.RULES_FORMAT
    assert "answers" not in after and "# below" in after
    assert "    - {when: [parked_mark, not released_since_park], then: parked, why: it is parked}" in after
    assert policy.upgrade_text("lifecycle.yml", after, yamledit.put, yamledit.remove) == after
    with pytest.raises(policy.PolicyError, match="takes `waits.answers` out"):
        policy.upgrade_text("lifecycle.yml", text, yamledit.put)


def test_rows_naming_a_fact_the_table_does_not_read_are_refused():
    rows = [{"when": ["parked_mark", "not after_open"], "then": "parked", "why": "x"},
            {"when": ["change_open"], "then": "after", "why": "x"}, {"when": [], "then": "none", "why": "x"}]
    with pytest.raises(policy.PolicyError, match=r"`waits.holds\[1\]`.when: `change_open` is no fact"):
        policy._waits_block({"holds": rows})
    with pytest.raises(policy.PolicyError, match="the last row catches all"):
        policy._waits_block({"holds": rows[:1]})
