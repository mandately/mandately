"""STK-3605 part B: each phase's `produces` is its exit check. A phase's own rows in playbooks.yml (`exit_check`, read by
core.selection `decide`) say whether what it produces is on the record: a word that would end it is refused naming what
is missing, a result ends it only once the rows say so, a close that would end it waits, and a release by delegation
waits. An epic's shape waits on a full matrix: rows from its project's inventory, columns from its playbook's definition
of done with the project's own, each cell an item's key or `n/a: <reason>`.

Every name and time is made up for the test."""
from __future__ import annotations

import json
from datetime import timedelta

import pytest
import yaml

from mandately.cli import inbox
from mandately.core import checks, closing, delegation, engine, intake, phases, plans, playbooks, policy, reactions
from mandately.core import roles, schema
from mandately.core.events import Actor, Event
from mandately.core.ledger import SQLiteLedger, Transition
from test_outcomes import ANN, PERSON, PLANNER, rules
from test_phases import APP, T0, at

PLAN_AGENT = Actor("agent-planner", "Planner", "agent")
BLOCK = """## Outcomes
stage: new development
outcome:
- The app
- The docs
inventory:
- screen Overview, serves 1, from ui.md#overview
- screen Inbox, serves 1, from ui.md#inbox
- docs page Start, serves 2, from docs.md#start
done:
- states: normal, empty and error
dropped:
- watch: n/a, nothing runs after the app ships
"""
COLUMNS = ["tests", "docs", "check", "states"]     # the epic's done, the block's `states`, less the dropped `watch`


@pytest.fixture
def pol(tmp_path):
    return policy.load(rules(tmp_path))


def ran_before(led) -> None:
    """The phases' rows first ran an hour before the test's issues: every phase they read is checked."""
    reactions.table_first(*phases.FIRST[:1], led, T0 - timedelta(hours=1), of=phases.FIRST[1])


def apply(pol, led, kind: str, h: float, ref: str, who: Actor = PERSON, source: str = "board", **data):
    """The event recorded as the watch records it: the engine's verdict, then intake's route."""
    e = Event(source, kind, at(h), ref, who, data, id=f"{ref}:{kind}:{h}")
    t = engine.apply(e, pol, led)
    intake.record(e, t, pol, led, intake.Result())
    return t


def project(led, text: str = BLOCK, h: float = 0) -> None:
    checks.note(Event("board", "issue.comment", at(h), "X-1", PERSON, {"project": APP, "outcomes_block": text},
                      id=f"block:{h}"), led)


def epic(pol, led, key: str = "APP-1", h: float = 0.1, serves: str = "1", meta: dict | None = None, **data) -> None:
    apply(pol, led, "issue.created", h, key, title=f"{key}: the app", status="todo", impact="C", project=APP,
          metadata={"ledger_kind": "request", "playbook": "epic", "serves": serves, **(meta or {})}, **data)


def item(pol, led, key: str, parent: str = "APP-1", h: float = 0.2, **meta) -> None:
    apply(pol, led, "issue.created", h, key, PLANNER, title=f"{key}: a build", status="todo", impact="C", project=APP,
          parent=parent, metadata={"ledger_kind": "build", **meta})


def matrix(pol, led, cells: dict, key: str = "APP-1", h: float = 0.5, outcome: int = 1, columns=None) -> None:
    cols = columns or COLUMNS
    text = plans.matrix_text(key, outcome, cols, [(r, c) for r, c in cells.items()])
    e = Event("board", "issue.comment", at(h), key, PLAN_AGENT, {"text": text}, id=f"{key}:matrix:{h}")
    plans.mapped(e, engine.apply(e, pol, led), pol, led, roles.pack())


def full(*keys: str) -> dict:
    a, b = keys
    return {"screen Overview": {"tests": a, "docs": "n/a: the page is its own guide", "check": a, "states": a},
            "screen Inbox": {"tests": b, "docs": "n/a: the page is its own guide", "check": b, "states": b}}


def last(led, key: str, rule: str):
    return [t for t in led.transitions(f"board:{key}") if t.rule == rule][-1]


# --- the rules ---------------------------------------------------------------------------------------------------------
def test_a_phases_rows_load_with_the_playbook_and_the_last_row_catches_all(tmp_path):
    d = rules(tmp_path)
    doc = yaml.safe_load((d / "playbooks.yml").read_text())
    shape = doc["playbooks"]["epic"]["phases"][0]
    assert [r["then"] for r in shape["exit_check"]] == ["end", "wait", "wait", "end"]
    assert doc["playbooks"]["epic"]["done"] == ["tests", "docs", "check", "watch"]
    shape["exit_check"] = shape["exit_check"][:-1]
    (d / "playbooks.yml").write_text(yaml.safe_dump(doc, sort_keys=False))
    with pytest.raises(policy.PolicyError) as e:
        policy.load(d)
    assert str(e.value) == ("playbooks.yml: playbooks.epic.phases[0].exit_check: the last row catches all (`when: []`), "
                            "so the phase always has a verdict")
    shape["exit_check"] = [{"when": ["sunny"], "then": "end", "why": "x"}, {"when": [], "then": "end", "why": "y"}]
    (d / "playbooks.yml").write_text(yaml.safe_dump(doc, sort_keys=False))
    with pytest.raises(policy.PolicyError) as e:
        policy.load(d)
    assert "facts of a phase's rows: before_rule, filed, matrix_named, matrix_full" in str(e.value)


@pytest.mark.parametrize("table", ["exit_check", "again"])
def test_the_schema_takes_box_asked_and_refuses_an_unknown_fact(tmp_path, table):
    d = rules(tmp_path)
    doc = yaml.safe_load((d / "playbooks.yml").read_text())
    check = doc["playbooks"]["epic"]["phases"][4]
    assert check["name"] == "check"
    assert [r["when"] for r in check["exit_check"]] == [["before_rule"], ["not box_asked"], ["not box_passed"], []]
    verdicts = playbooks.PHASE_TABLES[table]
    check[table] = [{"when": ["box_asked"], "then": verdicts[1], "why": "x"}, {"when": [], "then": verdicts[0],
                                                                              "why": "y"}]
    (d / "playbooks.yml").write_text(yaml.safe_dump(doc, sort_keys=False))
    policy.load(d)
    check[table][0]["when"] = ["not box_sought"]
    (d / "playbooks.yml").write_text(yaml.safe_dump(doc, sort_keys=False))
    with pytest.raises(policy.PolicyError) as e:
        policy.load(d)
    assert str(e.value) == (f"playbooks.yml: playbooks.epic.phases[4].{table}[0].when: facts of a phase's rows: "
                            "before_rule, filed, matrix_named, matrix_full, matrix_cells_full, box_passed, box_asked, "
                            "items_shipped, watch_listed, planned, body_changed, matrix_moved, or ended_ and a phase "
                            "before this one")


# --- an epic's shape: a full matrix before its release; the Inbox offers no word the word refuses ---------------------
QUESTION = [{"when": ["before_rule"], "then": "end", "why": "It began before these rows first ran"},
            {"when": ["not box_asked"], "then": "wait", "why": "Its question names the check that answers it"},
            {"when": [], "then": "end", "why": "Its check is named"}]


def request(pol, led, key: str, h: float, **meta) -> None:
    """A request filed whole (a `None` in `meta` leaves its part out)."""
    named = {"ledger_kind": "request", "playbook": "change", "serves": "1", **meta}
    apply(pol, led, "issue.created", h, key, title=f"{key}: a change", status="todo", impact="C", project=APP,
          metadata={k: v for k, v in named.items() if v is not None})


def releases(pol, led) -> tuple[dict, list[str]]:
    """The Inbox's Release items by issue, and the issues its one release for several names."""
    d = inbox.data(pol, led, person=ANN, control_issue=None, now=at(9))
    return {i["issue"]: i for i in d["now"] if i["kind"] == "release"}, (d["batch"] or {}).get("issues") or []


@pytest.mark.parametrize("why", ["matrix", "phase", "filing"])
def test_a_release_the_word_refuses_is_not_ready_in_the_inbox_and_says_why_until_nothing_refuses_it(tmp_path, why):
    """A person's `release` is refused for each reason the engine has: a part its filing lacks, or the rows of the phase
    it would end, an epic's shape until its matrix is full and a phase of this test's own pack (a measurement's
    question, until it names its check). The Inbox's Release item reads the word's own refusal: it is not ready, the
    release for several leaves it out, and it says the note the word says; one an exit check refuses offers `draft`
    first, as the Planner shapes it. Once nothing refuses it, it is ready and its `release` ends the phase. APP-8 and
    APP-9 have nothing refusing them."""
    d = rules(tmp_path)
    doc = yaml.safe_load((d / "playbooks.yml").read_text())
    doc["playbooks"]["measurement"]["phases"][0]["exit_check"] = QUESTION
    (d / "playbooks.yml").write_text(yaml.safe_dump(doc, sort_keys=False))
    pol, led = policy.load(d), SQLiteLedger()
    ran_before(led)
    intake.first_ran(pol, led, T0 - timedelta(hours=1))
    project(led)
    request(pol, led, "APP-8", 0.05)
    request(pol, led, "APP-9", 0.06)
    if why == "matrix":
        epic(pol, led)
        item(pol, led, "APP-2")
        item(pol, led, "APP-3")
    else:
        request(pol, led, "APP-1", 0.1, playbook="measurement" if why == "phase" else None)
    items, batch = releases(pol, led)
    held = items["APP-1"]
    assert not held["ready"] and "APP-1" not in batch and {"APP-8", "APP-9"} <= set(batch)
    assert items["APP-9"]["ready"] and items["APP-9"]["refused"] is None
    assert [(w["word"], w["primary"]) for w in held["words"]] == [("release" if why == "filing" else "draft", True),
                                                                   ("hold", False)]
    t = apply(pol, led, "issue.comment", 1, "APP-1", text="release")
    assert t.verdict == "refuse" and t.rule == "command.release" and held["sub"] == held["refused"] == t.reason
    assert t.reason.startswith({
        "matrix": "`release` refused: APP-1's shape phase does not end until what it produces is on the record. Its "
                  "breakdown is a full matrix: every cell an item's key, or n/a with a reason (no matrix is on it yet: "
                  "the `plan` tool's `matrix` maps the 2 rows of outcome 1)",
        "phase": "`release` refused: APP-1's question phase does not end until what it produces is on the record. Its "
                 "question names the check that answers it.",
        "filing": "Release waits: APP-1 is filed without its playbook, which it names before it starts"}[why])
    if why == "matrix":
        assert phases.where(led.get("board:APP-1"), pol, led).now == "shape"
        matrix(pol, led, {**full("APP-2", "APP-3"), "screen Inbox": {"tests": "APP-3", "check": "APP-3", "states": ""}})
        assert phases.matrix_gaps(led.get("board:APP-1"), pol, led) == [
            "2 blank cells: `screen Inbox`: docs; `screen Inbox`: states"]
        assert apply(pol, led, "issue.comment", 2, "APP-1", text="release").verdict == "refuse"
        matrix(pol, led, full("APP-2", "APP-3"), h=2.5)
        assert phases.matrix_gaps(led.get("board:APP-1"), pol, led) == []
    else:
        named = {"ledger_kind": "request", "playbook": "change", "serves": "1"}
        apply(pol, led, "issue.updated", 2, "APP-1", metadata={
            **named, **({"playbook": "measurement", "verify": "pytest -q"} if why == "phase" else {})})
    items, batch = releases(pol, led)
    assert items["APP-1"]["ready"] and items["APP-1"]["refused"] is None and "APP-1" in batch
    assert [w["word"] for w in items["APP-1"]["words"]] == ["release", "hold"]
    assert apply(pol, led, "issue.comment", 3, "APP-1", text="release").verdict == "proceed"
    if why != "filing":
        assert phases.where(led.get("board:APP-1"), pol, led).now == {"matrix": "plan", "phase": "measure"}[why]


def test_a_refused_word_is_said_on_its_issue_once(pol):
    led = SQLiteLedger()
    ran_before(led)
    project(led)
    epic(pol, led)
    e = Event("board", "issue.comment", at(1), "APP-1", PERSON, {"text": "release"}, id="said:1")
    res = intake.Result()
    intake.record(e, engine.apply(e, pol, led), pol, led, res)
    assert [(ref, key) for _, ref, _, key, _ in res.due] == [("APP-1", intake.REFUSED)]
    assert res.due[0][2].startswith("`release` refused: APP-1's shape phase")
    assert last(led, "APP-1", intake.EXIT_REFUSED_RULE).reason.startswith("ann@wexby.example's word was refused")
    again = intake.Result()
    intake.record(e, None, pol, led, again)
    assert again.due == []


def test_the_matrix_takes_the_playbooks_columns_with_the_projects_own_less_what_it_drops(pol):
    led = SQLiteLedger()
    project(led)
    epic(pol, led)
    row = led.get("board:APP-1")
    assert phases.columns(row, pol, led) == (COLUMNS, [])
    added = BLOCK.replace("dropped:\n- watch: n/a, nothing runs after the app ships\n", "")
    project(led, added, h=1)
    assert phases.columns(row, pol, led)[0] == ["tests", "docs", "check", "watch", "states"]
    project(led, BLOCK.replace("watch: n/a, nothing runs after the app ships", "watch: n/a"), h=2)
    cols, said = phases.columns(row, pol, led)
    assert cols == COLUMNS and said == ["the block drops `watch` without why (`- watch: n/a, <why>`)"]
    item(pol, led, "APP-2")
    item(pol, led, "APP-3")
    matrix(pol, led, full("APP-2", "APP-3"))
    assert phases.matrix_gaps(led.get("board:APP-1"), pol, led) == [
        "the block drops `watch` without why (`- watch: n/a, <why>`)"]
    project(led, BLOCK.replace("- states: normal, empty and error", "- states: normal, empty and error\n"
                                                                      "- words: what it says"), h=3)
    assert phases.columns(led.get("board:APP-1"), pol, led)[0] == [*COLUMNS, "words"]
    assert phases.matrix_gaps(led.get("board:APP-1"), pol, led) == ["its matrix lacks the column `words`"]


def test_an_inventory_line_without_its_source_or_its_outcome_item_is_named_and_kept_on_the_project(pol):
    led = SQLiteLedger()
    project(led, BLOCK.replace("- screen Inbox, serves 1, from ui.md#inbox", "- screen Inbox, serves 1")
                      .replace("- docs page Start, serves 2, from docs.md#start", "- docs page Start, from docs.md#start"))
    kept = checks.matrix_of(APP, led)
    assert kept["inventory"][0] == {"row": "screen Overview", "serves": 1, "from": "ui.md#overview"}
    assert kept["inventory"][1:] == [{"row": "screen Inbox", "serves": 1, "from": None},
                                     {"row": "docs page Start", "serves": None, "from": "docs.md#start"}]
    epic(pol, led)
    item(pol, led, "APP-2")
    item(pol, led, "APP-3")
    matrix(pol, led, full("APP-2", "APP-3"))
    assert phases.matrix_gaps(led.get("board:APP-1"), pol, led) == [
        "the inventory line `docs page Start` names no outcome item (`, serves <n>`)",
        "the inventory line `screen Inbox` names no source (`, from <file>#<heading>`)"]
    text = playbooks.block_text(playbooks.block(BLOCK))
    assert playbooks.block(text) == playbooks.block(BLOCK)        # the page writes it back as it reads


def test_a_cell_naming_a_cancelled_item_and_an_item_no_cell_names_are_missing(pol):
    led = SQLiteLedger()
    project(led)
    epic(pol, led)
    for k in ("APP-2", "APP-3", "APP-4"):
        item(pol, led, k)
    apply(pol, led, "issue.status", 0.3, "APP-3", **{"from": "todo", "to": "cancelled"})
    matrix(pol, led, full("APP-2", "APP-3"))
    gaps = phases.matrix_gaps(led.get("board:APP-1"), pol, led)
    assert "`screen Inbox`: tests names APP-3, which closed cancelled" in gaps
    assert gaps[-1] == "APP-4 is under it, and no cell names it"


def test_a_column_a_playbook_adds_later_is_named_on_each_open_matrix_once(tmp_path):
    d = rules(tmp_path)
    pol = policy.load(d)
    led = SQLiteLedger()
    project(led)
    epic(pol, led)
    item(pol, led, "APP-2")
    item(pol, led, "APP-3")
    matrix(pol, led, full("APP-2", "APP-3"))
    assert phases.lacking(pol, led, at(1)) == []
    doc = yaml.safe_load((d / "playbooks.yml").read_text())
    doc["playbooks"]["epic"]["done"].append("security")       # merged on main: the rules load again
    (d / "playbooks.yml").write_text(yaml.safe_dump(doc, sort_keys=False))
    pol = policy.load(d)
    notes = phases.lacking(pol, led, at(2))
    assert notes == [("APP-1", "The matrix of APP-1 lacks the column `security`, which its playbook `epic` or its "
                               "project's block names now, so it is not full until each is mapped (the `plan` tool's "
                               "`matrix`), or its block drops it with why.")]
    assert phases.lacking(pol, led, at(3)) == []                 # once for this set of columns
    assert "its matrix lacks the column `security`" in phases.matrix_gaps(led.get("board:APP-1"), pol, led)
    project(led, BLOCK.replace("- watch: n/a, nothing runs after the app ships",
                               "- watch: n/a, nothing runs after the app ships\n- security: n/a, it reads nothing"), h=4)
    assert phases.lacking(pol, led, at(5)) == [] and phases.matrix_gaps(led.get("board:APP-1"), pol, led) == []


# --- the check: a live proof; follow-ups: the close note ---------------------------------------------------------------
def test_the_owners_ok_on_an_epics_check_waits_for_a_box_check_that_passed(pol):
    led = SQLiteLedger()
    ran_before(led)
    epic(pol, led)
    item(pol, led, "APP-2", verify="pytest -q")
    ok = ("ok", "C")
    row = led.get("board:APP-1")
    check = pol.playbooks.playbooks["epic"].phase("check")
    assert phases.exit_check(row, "epic", check, pol, led).verdict == "wait"
    apply(pol, led, "pr.opened", 1, "acme/api#1", Actor("bot", "Bot", "bot"), source="git", paths=["a.py"],
          issue="APP-2")
    change = next(iter(led.rows(kind="land")))
    led.record(Transition(change.id, at(2), change.state, "minter", "bot", event="box:1", verdict="record",
                          rule="minter.verdict", reason=f"{phases.BOX_PASS} on box-1"))
    assert phases.exit_check(led.get("board:APP-1"), "epic", check, pol, led).verdict == "end", ok


def test_a_watch_block_on_the_issue_is_kept_for_its_close_note(pol):
    led = SQLiteLedger()
    epic(pol, led)
    for n, text in enumerate(["Closing it.", "## Watch\n", "Done.\n\n## Watch\n- none: nothing runs after it"]):
        phases.heard(Event("board", "issue.comment", at(n + 1), "APP-1", PERSON, {"text": text}, id=f"c{n}"), pol,
                     led)
    kept = led.get("board:APP-1").data[phases.WATCH]
    assert kept["lines"] == ["none: nothing runs after it"] and kept["by"] == "ann@wexby.example"
    phases.heard(Event("board", "issue.comment", at(9), "APP-1", PERSON, {"text": "## Watch\n- x", "edited": True},
                       id="c9"), pol, led)
    assert led.get("board:APP-1").data[phases.WATCH]["event"] == "c2"


# --- old work, items and the release by delegation ---------------------------------------------------------------------
def test_a_phase_begun_before_the_rows_first_ran_is_never_held(pol):
    led = SQLiteLedger()
    project(led)
    epic(pol, led)
    reactions.table_first(phases.FIRST[0], led, at(0.5), of=phases.FIRST[1])
    t = apply(pol, led, "issue.comment", 1, "APP-1", text="release")
    assert t.verdict == "proceed"


def test_an_item_of_an_epic_runs_its_phases_and_meets_none_of_its_rows(pol):
    led = SQLiteLedger()
    ran_before(led)
    project(led)
    epic(pol, led)
    item(pol, led, "APP-2")
    row = led.get("board:APP-2")
    assert phases.where(row, pol, led).playbook == "epic" and not phases.owns(row)
    assert phases.holds(row, pol, led) == []
    assert phases.exit_check(row, "epic", pol.playbooks.playbooks["epic"].phase("check"), pol, led) is None


def test_a_release_by_delegation_waits_while_the_shape_waits(pol):
    led = SQLiteLedger()
    ran_before(led)
    project(led)
    epic(pol, led)
    assert delegation.held_back(led.get("board:APP-1"), pol, led)[0] == [delegation.EXIT]
    item(pol, led, "APP-2")
    item(pol, led, "APP-3")
    matrix(pol, led, full("APP-2", "APP-3"))
    assert delegation.held_back(led.get("board:APP-1"), pol, led)[0] == []


# --- a phase that ends on its result -----------------------------------------------------------------------------------
def test_a_result_ends_its_phase_only_once_its_rows_say_end(tmp_path):
    d = rules(tmp_path)
    doc = yaml.safe_load((d / "playbooks.yml").read_text())
    build = next(p for p in doc["playbooks"]["change"]["phases"] if p["name"] == "build")
    build["exit_check"] = [{"when": ["not box_passed"], "then": "wait", "why": "A box check passed on it"},
                           {"when": [], "then": "end", "why": "Its box check passed"}]
    (d / "playbooks.yml").write_text(yaml.safe_dump(doc, sort_keys=False))
    pol = policy.load(d)
    led = SQLiteLedger()
    apply(pol, led, "issue.created", 0, "APP-9", title="APP-9: a fix", status="todo", impact="D", project=APP,
          metadata={"ledger_kind": "request", "playbook": "change"})
    apply(pol, led, "issue.comment", 0.5, "APP-9", text="release")
    apply(pol, led, "issue.status", 0.6, "APP-9", **{"from": "todo", "to": "in_progress"})
    apply(pol, led, "pr.opened", 1, "acme/api#9", Actor("bot", "Bot", "bot"), source="git", paths=["a.py"],
          issue="APP-9")
    assert phases.where(led.get("board:APP-9"), pol, led).now == "plan"       # its pull request alone ends nothing
    assert phases.settle(pol, led, at(2)) == 1 and phases.settle(pol, led, at(3)) == 0
    assert last(led, "APP-9", f"{phases.WAITS}change.build").reason == (
        "Its pull request is on the record, and build does not end yet: A box check passed on it.")
    change = next(iter(led.rows(kind="land")))
    led.record(Transition(change.id, at(4), change.state, "minter", "bot", event="box:9", verdict="record",
                          rule="minter.verdict", reason=f"{phases.BOX_PASS} on box-9"))
    assert phases.settle(pol, led, at(5)) == 1
    w = phases.where(led.get("board:APP-9"), pol, led)
    step = next(s for s in w.steps if s.name == "build")
    assert (w.now, step.at, step.by) == ("review", at(5), "pull request")
    assert phases.where(led.get("board:APP-9"), pol, led, at(4.5)).now == "plan"       # as of before it ended


def test_the_close_note_holds_the_epics_own_close_and_never_an_items(pol):
    led = SQLiteLedger()
    ran_before(led)
    epic(pol, led)
    row = led.get("board:APP-1")
    held = phases.holds(row, pol, led)
    assert held == ["its follow ups phase lacks it: Its close note lists what to watch under a `## Watch` heading"]
    assert "exit_check" in [r["then"] for r in pol.landing_holds] and "exit_check" not in pol.landing_keeps_open
    phases.heard(Event("board", "issue.comment", at(3), "APP-1", PERSON, {"text": "## Watch\n- the error rate"},
                       id="w"), pol, led)
    assert phases.holds(led.get("board:APP-1"), pol, led) == []
    assert "exit_waits" in closing.HOLDS                     # the fact the `exit_check` row reads
    doc = yaml.safe_load((policy.DEFAULT_PACK / "lifecycle.yml").read_text())
    doc["landing"]["keeps_open"] = ["exit_check"]
    with pytest.raises(schema.Invalid) as e:                    # it never moves anyone's done back
        schema.check("lifecycle.yml", doc)
    assert "landing.keeps_open" in str(e.value)


def test_the_matrix_comment_reads_back_as_the_tool_writes_it():
    text = plans.matrix_text("APP-1", 1, ["tests", "docs"], [("screen Overview", {"tests": "APP-2", "docs": "n/a: x"})])
    assert plans.parse_matrix(text) == ("APP-1", 1, ["tests", "docs"],
                                        {"screen Overview": {"tests": "APP-2", "docs": "n/a: x"}})
    assert plans.parse_matrix(text.replace(plans.MATRIX_MARK, "")) is None
    assert json.loads(json.dumps(plans.parse_matrix(text)[3]))      # kept as JSON on the row


# --- the `plan` tool: an epic's items before its release, and its matrix -----------------------------------------------
def test_the_planner_files_an_epics_items_in_its_shape_and_maps_its_matrix_before_its_release(rules_dir):
    import test_plan_dispatch as tp
    pol, reg = policy.load(rules_dir), roles.load(rules_dir)

    class Board(tp.Board):
        def _read(self, parts, q):
            if "/".join(parts) == "api/projects":
                return [{"id": "p-1", "title": "Internal product", "description": BLOCK}]
            return super()._read(parts, q)

    b = Board()
    b.issues["WX-7"]["metadata"].update(playbook="epic", serves="1")
    b.run("WX-7", "t-plan", "a-planner")
    r = tp.planner_call(pol, reg, b, {"issue": "WX-7", "items": tp.ITEMS[:2]})
    assert not r["isError"], tp.text(r)
    assert tp.text(r).startswith("Filed WX-31 for Builder, WX-32 for Tester under WX-7")
    cells = {"tests": "WX-31", "docs": "n/a: the page is its own guide", "check": "WX-31", "states": "WX-31"}
    r = tp.planner_call(pol, reg, b, {"issue": "WX-7", "matrix": {"rows": [
        {"row": "screen Overview", "cells": cells}, {"row": "screen Inbox", "cells": {"tests": "WX-32"}},
        {"row": "docs page Start", "cells": cells}]}})
    assert r["isError"] and tp.text(r) == (
        "Refused, nothing posted: `docs page Start` is no inventory line of outcome 1; 3 blank cells: `screen Inbox`: "
        "docs; `screen Inbox`: check; `screen Inbox`: states. Each row of the outcome item's inventory lines has every "
        "column: an item's key, or `n/a: <reason>`.")
    r = tp.planner_call(pol, reg, b, {"issue": "WX-7", "matrix": {"rows": [
        {"row": "screen Overview", "cells": cells},
        {"row": "screen Inbox", "cells": {**cells, "tests": "wx-32", "check": "WX-32", "states": "WX-32"}}]}})
    assert not r["isError"], tp.text(r)
    assert tp.text(r) == "The matrix of WX-7 is on it: 2 rows of outcome 1 in 4 columns. The watch checks it on every pass."
    comment = [p["content"] for m, path, _, p in b.sent if m == "POST" and path.endswith("/comments")][-1]
    assert plans.parse_matrix(comment)[3]["screen Inbox"] == {"tests": "WX-32", "docs": "n/a: the page is its own guide",
                                                              "check": "WX-32", "states": "WX-32"}
    led = SQLiteLedger()
    tp.pass_(pol, reg, b, led, first=True)
    assert led.get("board:WX-7").data["matrix"]["outcome"] == 1
    assert phases.matrix_gaps(led.get("board:WX-7"), pol, led) == []
    assert tp.assigned(b) == [] and b.issues["WX-31"]["status"] != "in_progress"    # nothing before its release


def test_stk_3667_an_epics_items_filed_in_its_shape_start_with_its_release_and_ask_nothing(rules_dir):
    """STK-3667: an epic filed by an account people.yml names as an agent (the session's), in shape, got 30 items from
    the Planner before its release. Each was routed as an item released alone and named as lacking the outcome item it
    serves, though its plan line named one; each note woke the Planner (28 runs), and each item showed as a release of
    its own. Each item the plan names now starts with the epic's release: its filing asks nothing, no note is posted,
    no Release row shows it, and the epic's release gives it out. A sub-issue no plan names waits for its own, as
    before."""
    import test_plan_dispatch as tp
    people = (rules_dir / "people.yml").read_text()
    (rules_dir / "people.yml").write_text(people.replace("mandately@wexby.example]", "mandately@wexby.example, "
                                                                                     "dev@wexby.example]"))
    pol, reg = policy.load(rules_dir), roles.load(rules_dir)

    class Board(tp.Board):
        def _read(self, parts, q):
            if "/".join(parts) == "api/projects":
                return [{"id": "p-1", "title": "Internal product", "description": BLOCK}]
            return super()._read(parts, q)

    b = Board()
    b.file("The app", f"Every screen.\n\n## Consent\n{tp.CONSENT}\n",
           {"impact": "C", "playbook": "epic", "serves": "1"}, ("member", "u-dev"), key="WX-7",
           status="todo")                                       # Dev, whom people.yml names as an agent, filed it
    led = SQLiteLedger()
    tp.pass_(pol, reg, b, led, first=True)                      # the filing check runs before the items are filed
    b.run("WX-7", "t-plan", "a-planner")
    r = tp.planner_call(pol, reg, b, {"issue": "WX-7", "items": [{**i, "serves": "1"} for i in tp.ITEMS[:2]]})
    assert not r["isError"] and tp.text(r).startswith("Filed WX-31 for Builder, WX-32 for Tester under WX-7")
    side = b.file("A side job", "No plan names it.", {"impact": "C"}, ("agent", "a-builder"), parent="id-WX-7")
    sent = len(b.sent)
    tp.pass_(pol, reg, b, led)
    tp.pass_(pol, reg, b, led)                                  # a pass with no event of them: notices are told (STK-5343)

    for key in ("WX-31", "WX-32"):
        row = led.get(f"board:{key}")
        assert (row.data["route"]["kind"], row.data["route"]["start"]) == ("item", "parent")
        assert [t.reason for t in led.transitions(row.id) if t.rule == "intake.routed"][-1] == (
            f"{key} is an item under WX-7, class C from its impact: it starts with its parent's release.")
        f = intake.filing(row, pol, led)
        assert (f.needs, f.missing) == ("item", ())             # checked as its item: nothing is asked of it
        assert not [t for t in led.transitions(row.id) if t.rule == intake.INCOMPLETE]
        assert not intake.released(row, pol, led)               # it waits for the epic's release
    noted = [b.key_of(p.split("/")[3]) for m, p, _, _ in b.sent[sent:] if m == "POST" and p.endswith("/comments")]
    assert "WX-31" not in noted and "WX-32" not in noted        # no filing note, so no run of the Planner
    assert [r.id for r in intake.waiting_release(pol, led, tp.ANN)] == ["board:WX-7", f"board:{side}"]
    alone = led.get(f"board:{side}")                            # on no plan: it waits for its own release
    assert (alone.data["route"]["start"], intake.filing(alone, pol, led).needs) == ("release", "item_alone")
    assert intake.filing(alone, pol, led).missing == ("outcome",) and side in noted
    assert tp.assigned(b) == []

    cells = {"tests": "WX-31", "docs": side, "check": "WX-31", "states": "WX-31"}
    r = tp.planner_call(pol, reg, b, {"issue": "WX-7", "matrix": {"rows": [
        {"row": "screen Overview", "cells": cells},
        {"row": "screen Inbox", "cells": {**cells, "tests": "WX-32", "check": "WX-32", "states": "WX-32"}}]}})
    assert not r["isError"], tp.text(r)
    b.say("WX-7", "release")
    tp.pass_(pol, reg, b, led)
    (said,) = [t for t in led.transitions("board:WX-7") if t.rule == "command.release"]
    assert said.verdict == "proceed"
    assert all(intake.released(led.get(f"board:{k}"), pol, led) for k in ("WX-31", "WX-32"))   # released with it
    assert [(k, a) for k, a, _ in tp.assigned(b)] == [("WX-31", "a-builder"), ("WX-32", "a-tester")]


def test_stk_4159_an_item_filed_after_the_matrix_names_its_cell_and_its_filing_keeps_it(rules_dir):
    """An item filed once the matrix is on the epic names the cell it fills (`cell`): its filing keeps it as the item's
    `cell` mark, so that cell names it with no new matrix. A cell the matrix lacks is refused, nothing filed; an item
    with no cell is filed, and the tool says it is asked about on the item."""
    import test_plan_dispatch as tp
    pol, reg = policy.load(rules_dir), roles.load(rules_dir)

    class Board(tp.Board):
        def _read(self, parts, q):
            if "/".join(parts) == "api/projects":
                return [{"id": "p-1", "title": "Internal product", "description": BLOCK}]
            return super()._read(parts, q)

    b = Board()
    b.issues["WX-7"]["metadata"].update(playbook="epic", serves="1")
    b.run("WX-7", "t-plan", "a-planner")
    assert not tp.planner_call(pol, reg, b, {"issue": "WX-7", "items": tp.ITEMS[:2]})["isError"]
    cells = {"tests": "WX-31", "docs": "n/a: the page is its own guide", "check": "WX-31", "states": "WX-31"}
    r = tp.planner_call(pol, reg, b, {"issue": "WX-7", "matrix": {"rows": [
        {"row": "screen Overview", "cells": cells},
        {"row": "screen Inbox", "cells": {**cells, "tests": "WX-32", "check": "WX-32", "states": "WX-32"}}]}})
    assert not r["isError"], tp.text(r)
    late = {"title": "The empty Overview", "brief": "Draw Overview with no work.", "role": "Builder"}
    for cell, says in (({"row": "screen Agents", "column": "tests"},
                        "item 1's cell names `screen Agents`, which is no inventory line of outcome 1"),
                       ({"row": "screen Overview", "column": "words"},
                        "item 1's cell names the column `words` (the columns are tests, docs, check, states)")):
        r = tp.planner_call(pol, reg, b, {"issue": "WX-7", "items": [{**late, "cell": cell}]})
        assert r["isError"] and tp.text(r) == (f"Refused, nothing filed: {says}. A cell is an inventory line of the "
                                               "outcome item WX-7 serves, by its words, and a column of its matrix.")
    assert sorted(b.issues) == ["WX-31", "WX-32", "WX-7"]
    r = tp.planner_call(pol, reg, b, {"issue": "WX-7", "items": [
        {**late, "cell": {"row": "screen  Overview", "column": "states"}},
        {"title": "The Inbox replies", "brief": "Reply from the Inbox.", "role": "Builder"}]})
    assert not r["isError"], tp.text(r)
    assert tp.text(r).startswith("Filed WX-33 for Builder, WX-34 for Builder under WX-7, and the plan is on WX-7. "
                                 "WX-34 names no cell of WX-7's matrix: the watch asks about each on the item itself, "
                                 "never on WX-7, until a cell names it. Map it with `matrix`, or file the item with its "
                                 "`cell`.")
    assert b.issues["WX-33"]["metadata"][plans.CELL_MARK] == "states: screen Overview"
    assert plans.CELL_MARK not in b.issues["WX-34"]["metadata"]
    led = SQLiteLedger()
    tp.pass_(pol, reg, b, led, first=True)
    assert plans.cell_of(led.get("board:WX-33")) == ("screen Overview", "states")
    assert phases.matrix_gaps(led.get("board:WX-7"), pol, led) == ["WX-34 is under it, and no cell names it"]
    assert phases.matrix_gaps(led.get("board:WX-7"), pol, led, under=False) == []
    own = b.file("The Agents empty state", "Draw it.", {}, ("member", "u-ann"), parent="id-WX-7")   # a person's
    r = tp.planner_call(pol, reg, b, {"issue": "WX-7", "items": [       # sub-issue planned by its key, with its cell:
        {"key": own, "role": "Builder", "cell": {"row": "screen Inbox", "column": "docs"}}]})   # set on it, none filed
    assert not r["isError"], tp.text(r)
    assert b.issues[own]["metadata"][plans.CELL_MARK] == "docs: screen Inbox" and len(b.issues) == 6


@pytest.fixture
def rules_dir(tmp_path):
    """test_plan_dispatch.py's rules: the default pack, Ann, the board's agents, a Builder and a Tester."""
    import shutil
    import test_plan_dispatch as tp
    d = tmp_path / ".mandately"
    shutil.copytree(tp.PACKS / "default", d)
    (d / "people.yml").write_text(f"owner: [{tp.ANN}]\nroles:\n  release: [{tp.ANN}]\n  go: [{tp.ANN}]\n  ship: "
                                  f"[{tp.ANN}]\nagents: [multica-agent:a-planner, multica-agent:a-builder, "
                                  "multica-agent:a-tester, mandately@wexby.example]\n")
    (d / "classes.yml").write_text((d / "classes.yml").read_text() + "released_with_parent: true\n")
    for name in ("Builder", "Tester"):
        (d / "roles" / f"{name.lower()}.md").write_text(tp.ROLE.format(name=name))
    return d


# --- a held check holds the ship (`ended_<phase>`) ---------------------------------------------------------------------
BAU = "## Outcomes\nstage: business as usual\noutcome:\n- The app\n"     # its stage turns the epic's check on


def built(pol, led, block: str = BAU, epic_meta: dict | None = None, **meta) -> None:
    """APP-1, an epic (with `epic_meta`) released at 1 whose one build, APP-2 (with `meta`), started at 1.5 and closed
    done at 2: its check is next."""
    ran_before(led)
    project(led, block)
    epic(pol, led, meta=epic_meta)
    item(pol, led, "APP-2", **meta)
    assert apply(pol, led, "issue.comment", 1, "APP-1", text="release").verdict == "proceed"
    apply(pol, led, "issue.status", 1.5, "APP-2", PLANNER, **{"from": "todo", "to": "in_progress"})
    apply(pol, led, "pr.opened", 1.6, "acme/api#2", Actor("bot", "Bot", "bot"), source="git", paths=["a.py"],
          issue="APP-2")
    apply(pol, led, "issue.status", 2, "APP-2", PLANNER, **{"from": "in_progress", "to": "done"})


def test_a_held_check_refuses_the_ship_naming_it(pol):
    led = SQLiteLedger()
    built(pol, led)
    assert phases.where(led.get("board:APP-1"), pol, led).now == "check"
    t = apply(pol, led, "issue.comment", 3, "APP-1", text="ship")
    assert t.verdict == "refuse" and t.rule == "command.ship"
    assert t.reason.startswith("`ship` refused: APP-1's ship phase does not end until what it produces is on the "
                               "record. A held check holds the ship: the release candidate is not checked yet (its "
                               "check phase has not ended).")
    assert phases.where(led.get("board:APP-1"), pol, led).now == "check"


def test_a_box_check_that_passed_ends_the_check_and_the_ship_is_taken(pol):
    led = SQLiteLedger()
    built(pol, led, verify="pytest -q")
    assert apply(pol, led, "issue.comment", 2.5, "APP-1", text="ok").verdict == "refuse"     # no box check yet
    change = next(iter(led.rows(kind="land")))
    led.record(Transition(change.id, at(3), change.state, "minter", "bot", event="box:2", verdict="record",
                          rule="minter.verdict", reason=f"{phases.BOX_PASS} on box-2"))
    assert apply(pol, led, "issue.comment", 4, "APP-1", text="ok").verdict == "proceed"
    assert phases.where(led.get("board:APP-1"), pol, led).now == "ship"
    assert apply(pol, led, "issue.comment", 5, "APP-1", text="ship").verdict == "proceed"
    assert phases.where(led.get("board:APP-1"), pol, led).now == "switch_on"     # its stage turns the switch-on on


def box_asked(pol, led, key: str = "APP-1") -> bool:
    row = led.get(f"board:{key}")
    s = phases.seen(led)
    return phases.facts(row, "check", pol, led, s, phases.where(row, pol, led))[0]["box_asked"]()


def test_an_epic_that_asks_no_box_check_ends_its_check_on_the_owners_ok_and_not_before(pol):
    led = SQLiteLedger()
    built(pol, led)
    row = led.get("board:APP-1")
    check = pol.playbooks.playbooks["epic"].phase("check")
    assert box_asked(pol, led) is False
    assert phases.exit_check(row, "epic", check, pol, led).verdict == "end"
    phases.settle(pol, led, at(2.4))
    assert phases.where(led.get("board:APP-1"), pol, led).now == "check"     # the row lets the ok end it, never alone
    assert apply(pol, led, "issue.comment", 2.5, "APP-1", text="ship").verdict == "refuse"
    assert apply(pol, led, "issue.comment", 3, "APP-1", text="ok").verdict == "proceed"
    assert phases.where(led.get("board:APP-1"), pol, led).now == "ship"


@pytest.mark.parametrize("on, meta", [("APP-2", {"verify": "pytest -q"}), ("APP-2", {"shots": "/ at 390x844"}),
                                      ("APP-1", {"verify": "pytest -q"})])
def test_an_epic_whose_item_or_itself_asks_a_box_check_still_waits_for_one_that_passed(pol, on, meta):
    led = SQLiteLedger()
    built(pol, led, epic_meta=meta if on == "APP-1" else None, **(meta if on == "APP-2" else {}))
    row = led.get("board:APP-1")
    assert box_asked(pol, led) is True
    assert phases.exit_check(row, "epic", pol.playbooks.playbooks["epic"].phase("check"), pol, led).verdict == "wait"
    assert apply(pol, led, "issue.comment", 3, "APP-1", text="ok").verdict == "refuse"
    assert phases.where(led.get("board:APP-1"), pol, led).now == "check"


def test_a_fixture_alone_asks_no_box_check(pol):
    led = SQLiteLedger()
    built(pol, led, fixture="seed")
    assert box_asked(pol, led) is False


@pytest.mark.parametrize("names", ["APP-1", "APP-9", "APP-1, APP-9"])
def test_a_verify_with_naming_no_issue_with_a_check_asks_no_box_check(pol, names):
    """APP-2's `verify_with` names the epic, which asks no check, or an issue the ledger holds no row of: core.minter
    `wanted` starts no box for it, so the check phase must not wait for one (STK-4124)."""
    led = SQLiteLedger()
    built(pol, led, verify_with=names)
    row = led.get("board:APP-1")
    assert box_asked(pol, led) is False
    assert phases.exit_check(row, "epic", pol.playbooks.playbooks["epic"].phase("check"), pol, led).verdict == "end"


def test_a_check_that_is_off_lets_the_ship_through(pol):
    led = SQLiteLedger()
    built(pol, led, BAU.replace("business as usual", "new development"))
    w = phases.where(led.get("board:APP-1"), pol, led)
    assert {s.name: s.state for s in w.steps}["check"] == phases.OFF and w.now == "ship"
    assert apply(pol, led, "issue.comment", 3, "APP-1", text="ship").verdict == "proceed"


BOT = Actor("bot", "Bot", "bot")


def shipped(pol, led, h: float = 3, repo: str = "acme/api", deploys: str = "acme/api") -> None:
    """APP-2's change acme/api#2 (in `repo`) merges at 2.2 as s2, and a deploy of `deploys` at `h` carries it."""
    apply(pol, led, "pr.merged", 2.2, "acme/api#2", BOT, source="git", paths=["a.py"], issue="APP-2", sha="s2",
          repo=repo)
    apply(pol, led, "deploy.finished", h, f"{deploys}/deployments/1", BOT, "git", repo=deploys,
          environment="production", sha="s2", state="success", commits=[{"sha": "s2"}])


def test_an_epic_whose_items_each_shipped_ends_its_ship_with_them_and_waits_on_no_check(pol):
    """STK-3191 and STK-3126 (2026-12-01): every item closed and shipped one by one, no change of the epic's own, and
    its check on with nobody's `ok`, as no release candidate of its own was left to look at. The ship's row `not
    ended_check` held each epic open until a person's done; `items_shipped` ends its ship with its items."""
    led = SQLiteLedger()
    built(pol, led)
    ship = pol.playbooks.playbooks["epic"].phase("ship")
    apply(pol, led, "deploy.finished", 1, "acme/api/deployments/0", BOT, "git", repo="acme/api",
          environment="production", sha="s0", state="success", commits=[{"sha": "s0"}])    # acme/api ships
    apply(pol, led, "pr.merged", 2.2, "acme/api#2", BOT, source="git", paths=["a.py"], issue="APP-2", sha="s2")
    assert phases.exit_check(led.get("board:APP-1"), "epic", ship, pol, led).verdict == "wait"   # merged, not shipped
    apply(pol, led, "deploy.finished", 3, "acme/api/deployments/1", BOT, "git", repo="acme/api",
          environment="production", sha="s2", state="success", commits=[{"sha": "s2"}])
    e = phases.exit_check(led.get("board:APP-1"), "epic", ship, pol, led)
    assert (e.verdict, e.when) == ("end", ("items_shipped",))
    assert phases.settle(pol, led, at(3.1)) == 1
    w = phases.where(led.get("board:APP-1"), pol, led)
    assert ({s.name: s.state for s in w.steps}["check"], w.now) == (phases.DONE, "switch_on")
    assert phases.holds(led.get("board:APP-1"), pol, led) == [
        "its follow ups phase lacks it: Its close note lists what to watch under a `## Watch` heading"]


@pytest.mark.parametrize("own, repo, waits", [(False, "acme/rules", False), (True, "acme/api", True)])
def test_a_change_in_a_repository_no_deploy_names_needs_no_ship_and_one_of_the_epics_own_keeps_its_check(
        pol, own, repo, waits):
    """STK-3126's item STK-3128 merged in a repository nothing deploys (the old control plane's): it needs no ship. An
    epic with a change of its own has a release candidate, and its check holds its ship as before."""
    led = SQLiteLedger()
    built(pol, led)
    shipped(pol, led, repo=repo, deploys="acme/web" if repo != "acme/api" else "acme/api")
    if own:
        apply(pol, led, "pr.opened", 3.5, "acme/api#1", BOT, source="git", paths=["b.py"], issue="APP-1")
    e = phases.exit_check(led.get("board:APP-1"), "epic", pol.playbooks.playbooks["epic"].phase("ship"), pol, led)
    assert e.waits is waits and (e.when == ("items_shipped",)) is not waits


@pytest.mark.parametrize("fact, says", [
    ("not ended_switch_on", "playbooks.yml: playbooks.epic.phases[5].exit_check[1]: `ended_switch_on` names no phase "
                            "before `ship` in the playbook `epic`; name one of shape, plan, design, build and check"),
    ("ended_sunny", "playbooks.yml: playbooks.epic.phases[5].exit_check[1]: `ended_sunny` names no phase before `ship` "
                    "in the playbook `epic`; name one of shape, plan, design, build and check")])
def test_an_ended_fact_names_a_phase_before_its_own(tmp_path, fact, says):
    d = rules(tmp_path)
    doc = yaml.safe_load((d / "playbooks.yml").read_text())
    ship = doc["playbooks"]["epic"]["phases"][5]
    assert ship["name"] == "ship"
    ship["exit_check"][1]["when"] = [fact]
    (d / "playbooks.yml").write_text(yaml.safe_dump(doc, sort_keys=False))
    with pytest.raises(policy.PolicyError) as e:
        policy.load(d)
    assert str(e.value) == says
