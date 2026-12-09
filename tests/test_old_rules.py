"""Rules format 2 (STK-3626, core.old_rules): a selection.yml row of format 1 that names a team's metadata fact reads as
rows of metadata terms that decide the same, and a file of format 2 that names one is refused, naming the terms."""
from __future__ import annotations

import itertools
from datetime import datetime, timezone

import pytest

from mandately.core import old_rules, policy, selection
from mandately.core.playbooks import MARKS, WAIT_MARKS

PARAMS = {"auto_release": {"sizes": ["S", "m"]}}
MARK_KEYS = {**MARKS, **WAIT_MARKS, "zoom": "zoom"}


def _truthy(v) -> bool:
    return str(v).strip().lower() in ("true", "yes", "1", "on")


# Format 1's facts as the engine computed them before (core.selection issue_facts at ae24c81b), over an issue's data.
OLD = {
    "human_task": lambda d, md: str(md.get("ledger_kind")) in ("ship", "ask", "accept") or bool(md.get("ship")),
    "host_session": lambda d, md: _truthy(md.get("host_session")),
    "host_lane": lambda d, md: _truthy(md.get("host_session")),
    "shipper_train": lambda d, md: bool(md.get("train_members")),
    "evaluate_title": lambda d, md: str(d.get("title") or "").lower().startswith("evaluate:"),
    "size_listed": lambda d, md: str(md.get("size") or "").upper() in {"S", "M"},
    "recommends_expedite": lambda d, md: str(md.get("recommended_class") or "").lower() == "expedite",
    "defect": lambda d, md: str(md.get("kind") or "").strip().lower() == "defect",
    "routed_ready": lambda d, md: bool(md.get("ledger_kind")) and not md.get("parked") and not md.get("waiting_on"),
}
VALUES = {"ledger_kind": [None, "", "ship", "ask", "accept", "step", "request"], "ship": [None, "", "yes", True],
          "host_session": [None, "true", "True", " yes ", "1", "on", "false", True, False],
          "train_members": [None, [], ["STK-1"]], "size": [None, "S", "s", "M", "L"],
          "recommended_class": [None, "expedite", "Expedite", "standard"], "kind": [None, "defect", " Defect ", "risk"],
          "parked": [None, "", "until May"], "waiting_on": [None, "", "Ann: a go"]}
TITLES = [None, "Evaluate: the corpus", "evaluate:x", "An evaluation", "Evaluated"]


def _term(t: str, data: dict) -> bool:
    name, want = selection.term(t)
    o = selection.operand(name.removeprefix("holder."))      # the issue is its own holder here
    assert o is not None, t
    return selection.holds(o, data, PARAMS, MARK_KEYS) == want


@pytest.mark.parametrize("fact", sorted(OLD))
def test_each_fact_of_format_1_reads_the_same_as_the_terms_that_replace_it(fact):
    keys = sorted({k for k in VALUES if k in str(old_rules.TO_2[fact]) or k == "parked" and fact == "routed_ready"
                   or k == "waiting_on" and fact == "routed_ready"} | ({"ledger_kind", "ship"} if fact == "human_task"
                                                                     else set()))
    titles = TITLES if fact == "evaluate_title" else [None]
    seen = 0
    for combo in itertools.product(*[VALUES[k] for k in keys]):
        md = {k: v for k, v in zip(keys, combo) if v is not None}
        for title in titles:
            data = {"metadata": md, "title": title}
            old = OLD[fact](data, md)
            rows = old_rules.TO_2[fact]
            assert any(all(_term(t, data) for t in r) for r in rows) == old, (fact, md, title)
            notted = old_rules.rows([{"when": [f"not {fact}"], "then": "x", "why": "y"}])
            assert any(all(_term(t, data) for t in r["when"]) for r in notted) == (not old), (fact, md, title)
            seen += 1
    assert seen > 1


def test_not_of_a_fact_that_holds_on_any_of_several_rows_puts_each_terms_not_in_one_row():
    got = old_rules.rows([{"when": ["not human_task", "released"], "then": "candidate", "why": "w"}])
    assert got == [{"when": ["not metadata.ledger_kind in [ship, ask, accept]", "not metadata.ship", "released"],
                    "then": "candidate", "why": "w"}]
    got = old_rules.rows([{"when": ["backlog", "not routed_ready"], "then": "skip", "why": "w"}])
    assert [r["when"] for r in got] == [["backlog", "not metadata.ledger_kind"], ["backlog", "mark.parked"],
                                        ["backlog", "mark.waits_on"]]
    assert {(r["then"], r["why"]) for r in got} == {("skip", "w")}
    got = old_rules.rows([{"when": ["host_lane", "host_session", "rule_impact"], "then": "candidate", "why": "w"}])
    assert got[0]["when"] == ["metadata.host_session is true", "rule_impact"]      # the same term once


def test_the_rows_of_format_1_decide_as_the_facts_did_first_match_first():
    rows = [{"when": ["human_task"], "then": "skip", "why": "a task for a person"},
            {"when": ["not routed_ready"], "then": "skip", "why": "not ready"},
            {"when": [], "then": "candidate", "why": "the rest"}]
    new = old_rules.rows(rows)
    for combo in itertools.product(*[VALUES[k] for k in ("ledger_kind", "ship", "parked", "waiting_on")]):
        md = {k: v for k, v in zip(("ledger_kind", "ship", "parked", "waiting_on"), combo) if v is not None}
        data = {"metadata": md}
        old = selection.decide(rows, {"human_task": OLD["human_task"](data, md),
                                      "routed_ready": OLD["routed_ready"](data, md)})
        got = selection.decide(new, selection.Facts({selection.READ: lambda o: selection.holds(o, data, PARAMS,
                                                                                               MARK_KEYS)}))
        assert (old[0], old[1]["why"]) == (got[0], got[1]["why"]), md


def test_a_file_of_format_2_naming_an_old_fact_is_refused_naming_the_terms():
    doc = {"format": 2, "auto_rule": [{"when": ["size_listed"], "then": "size", "why": "w"},
                                      {"when": [], "then": "no_rule", "why": "x"}]}
    assert selection.problems(doc) == ["auto_rule[0]: `size_listed` is no longer a fact: say `metadata.size in "
                                       "params.auto_release.sizes` (`mand upgrade --apply` writes the rows)"]
    doc["auto_candidate"] = [{"when": ["human_task"], "then": "skip", "why": "w"}, {"when": [], "then": "skip",
                                                                                     "why": "x"}]
    del doc["auto_rule"]
    assert "say `metadata.ledger_kind in [ship, ask, accept]` or, in a row of its own, `metadata.ship`" in \
        selection.problems(doc)[0]
    doc["format"] = 1                           # the same file of format 1 reads as its terms
    assert old_rules.named(policy.upgraded("selection.yml", doc)) is None


def test_the_step_to_format_2_changes_only_selection_yml():
    assert old_rules.to_2("lifecycle.yml", {"reactions": [{"when": ["human_task"]}]}) == []
    assert policy.RULES_STEPS[0].to == 2 and policy.RULES_STEPS[0].edits is old_rules.to_2


def test_the_metadata_operator_reads_each_form():
    data = {"metadata": {"kind": " Defect ", "size": "s", "host_session": "Yes", "waiting_on": "x", "n": 0,
                         "list": ["a"]}, "title": "Evaluate: corpus"}
    params = {"auto_release": {"sizes": ["S"], "one": "DEFECT"}}
    marks = {**MARK_KEYS, "waits_on": "waiting_on"}
    read = lambda t: selection.holds(selection.operand(t), data, params, marks)
    assert read("metadata.kind") and not read("metadata.nothing") and not read("metadata.n") and read("metadata.list")
    assert read("metadata.host_session is true") and not read("metadata.kind is true")
    assert read("metadata.kind is defect") and not read("metadata.nothing is defect")
    assert read("metadata.size in [S, M]") and read("metadata.size in params.auto_release.sizes")
    assert read("metadata.size in ['s']") and not read("metadata.size in params.none")
    assert read("title starts evaluate:") and not read("title starts plan")
    assert read("mark.waits_on") and not read("mark.parked")
    assert selection.operand("mark.no_such_mark") is None and selection.operand("released") is None
    assert selection.operand("holder.title starts x")["holder"]


def test_facts_without_an_issue_read_no_term():
    """A table whose facts read no issue (the asks' reach, the train's tables) reads its facts as before: a name is its
    fact, and a term it was not given is no fact of it."""
    with pytest.raises(KeyError):
        selection.Facts({"a": lambda: True})["metadata.kind"]
    assert selection.Facts({"a": lambda: True})["a"] is True


def test_the_holder_term_reads_the_release_holders_data_and_not_compared_when_it_is_not_known():
    from mandately.core.ledger import SQLiteLedger, Row
    at = datetime(2026, 11, 19, tzinfo=timezone.utc)
    led = SQLiteLedger(":memory:")
    led.put(Row(id="board:WX-1", kind="request", state="filed", opened=at, updated=at,
                data={"title": "Evaluate: it", "metadata": {"released_at": at.isoformat()}}))
    led.put(Row(id="board:WX-2", kind="request", state="filed", opened=at, updated=at,
                data={"title": "Item", "parent": "WX-1", "metadata": {}}))
    pol = policy.load(policy.DEFAULT_PACK)
    fns = selection.issue_facts("WX-2", at, pol, led, {})
    facts = selection.Facts(fns)
    assert facts["holder.title starts evaluate:"] is True and facts["title starts evaluate:"] is False


def test_a_facts_value_takes_the_operators_and_a_bare_name_stays_a_yes_or_no():
    """STK-3630, STK-3635: `<fact> is <text>`, `<fact> in [a, b]`, `<fact> starts <text>` read the value the table's
    fact gives (a text, several, or not compared); a fact without an operator is its own yes or no."""
    facts = selection.Facts({"lane": lambda: "Runner", "repository": lambda: ("acme/app", "app"), "ok": lambda: True,
                             "creator": lambda: selection.NOT_COMPARED})
    assert facts["lane is runner"] and not facts["lane is planner"] and facts["lane in [stack, runner]"]
    assert facts["repository is app"] and facts["repository is acme/app"] and not facts["repository is other/app"]
    assert facts["lane starts run"] and facts["ok"] is True
    assert facts["creator is ann"] is selection.NOT_COMPARED
    assert selection.operand("released") is None and selection.operand("state in [filed, admitted]")["fact"] == "state"
    rows = [{"when": ["not lane in [stack, human]", "ok"], "then": "agent"}, {"when": [], "then": "none"}]
    assert selection.decide(rows, facts)[0] == "agent"
