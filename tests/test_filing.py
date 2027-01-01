"""The filing contract (STK-3605, the owner 2026-11-15: "the issue is the harness"): a work issue names what its
playbook's template asks of its kind of filing, and a deterministic check at filing and on every edit names what is
missing. selection.yml's own table `filing` gives the kind (core.selection OWN), `params.filing.needs` each playbook's
template, and core.intake `filing` is the one place that decides what a filing lacks: its board project, its
playbook, its class, the outcome item it serves, its consent lines (the check at filing of STK-3326, now one part of
it) and its own box check where its scope covers a path another issue's box check covers.

Each case is the operating team's pack (test_intake.py's `rules`) unless it says otherwise: classes.yml asks class D for
`scope` and `keys`, and the default pack's `filing` rows and templates apply, its selection.yml having none. The first
pass reads nothing, so the table's first run comes before every filing here unless a case says otherwise
(`before_rule`). Against boards in memory: no test touches the network."""
from __future__ import annotations

import dataclasses
import hashlib
import json
import shutil
from datetime import timedelta

import pytest
import yaml

from conftest import OWN, pack_folder
from mandately.core import (control, deputies, dispatch, engine, intake, minter, policy, reactions, repeats, roles, spend,
                            watch)
from mandately.core.events import Actor
from mandately.core.ledger import Row, SQLiteLedger, Transition
from test_intake import AGENT, ANN, BO, C_BLOCK, T0, Board, ev, mins, route, rules, run, rules_of

DONE = "scope: api:src/x.py\nkeys: none"            # every line class D needs
LIST = "## Outcomes\nstage: new development\noutcome:\n- Sign in works\n- Builds are fast\n"


class FBoard(Board):
    """test_intake.py's board, with the `runs` capability's `wake` that starts an agent's run on an issue."""
    capabilities = frozenset({"runs"})

    def __init__(self, events, **kw) -> None:
        super().__init__(events, **kw)
        self.woken: list[tuple[str, str, str]] = []

    def wake(self, ref, agent, text):
        self.woken.append((ref, agent, text))
        return f"w{len(self.woken)}"


def work(ref: str, n: float, eid: str, by: Actor = Actor(BO, "Bo"), block: str | None = DONE, kind="issue.created",
         **marks) -> object:
    """A request as a board connection sends it, every part there unless `marks` takes one away: in App, playbook
    `change`, class D, serving item 1 of App's list, with the lines class D needs."""
    md = {"playbook": "change", "impact": "D", "serves": "1"}
    md.update(marks.pop("metadata", {}))
    data = {"status": "backlog", "title": f"Title {ref}", "metadata": {k: v for k, v in md.items() if v is not None},
            "labels": [], "first_line": "Filed for the team", "project": "App", "outcomes_block": LIST,
            "creator": by.id, **marks}
    if md.get("impact"):
        data["impact"] = md["impact"]
    if block is not None:
        data["consent_block"] = block
    if data["project"] is None:
        data.pop("project")
        data.pop("outcomes_block")
    return ev(kind, n, ref, eid, by, **data)


def start(pol, board) -> SQLiteLedger:
    """A ledger whose first pass read nothing, at T0: the filing check first ran before every event of `board`."""
    led = SQLiteLedger()
    run(pol, led, board, 0, first=True)
    return led


def parts(led, ref: str) -> list[str]:
    return list(led.get(f"board:{ref}").data[intake.CHECKED]["parts"])


@pytest.fixture
def pol(tmp_path):
    return rules(tmp_path)


# --- each part, then all ---------------------------------------------------------------------------------------------
@pytest.mark.parametrize("marks, lacking", [
    ({"project": None}, ["project"]),
    ({"metadata": {"playbook": None}}, ["playbook"]),
    ({"metadata": {"impact": None}, "block": "scope: api:x\nkeys: none\nvisual: a\ncopy: b\ncheck: auto"}, ["class"]),
    ({"metadata": {"serves": None}}, ["outcome"]),
    ({"metadata": {"serves": "9"}}, ["outcome"]),               # no 9th item in App's list
    ({"block": "scope: api:src/x.py"}, ["consent"]),
])
def test_a_new_request_lacking_one_part_is_named_with_that_part(pol, marks, lacking):
    block = marks.pop("block", DONE)
    board = Board([work("WX-1", 1, "a1", block=block, **marks)])
    led = start(pol, board)
    res = run(pol, led, board, 10)
    assert parts(led, "WX-1") == lacking and res.intake.incomplete == 1
    (t,) = rules_of(led, "WX-1", intake.INCOMPLETE)
    assert t.reason.startswith(f"It lacks {intake.WORDS[lacking[0]]}" if lacking != ["consent"] else
                               "It lacks the `## Consent` lines `keys` that class D needs")
    assert "which the `change` playbook's template names (selection.yml `filing`: A request names" in t.reason


def test_a_complete_request_and_a_standing_issue_name_nothing(pol):
    board = Board([work("WX-1", 1, "a1"), work("WX-2", 2, "a2", metadata={"serves": "STK-353"}),
                   work("STK-353", 3, "a3", block=None, project=None, metadata={"playbook": None, "impact": None})])
    led = start(pol, board)
    res = run(pol, led, board, 10)
    assert res.intake.incomplete == 0 and board.posted == []
    assert led.get("board:WX-1").data[intake.CHECKED]["set"] == "request" and parts(led, "WX-1") == []
    assert led.get("board:STK-353").data[intake.CHECKED]["set"] == "none"     # the `standing` row


def test_every_missing_part_is_named_in_one_comment_once_per_version(pol):
    board = Board([work("WX-1", 1, "a1", block=None, project=None,
                        metadata={"playbook": None, "impact": None, "serves": None})])
    led = start(pol, board)
    run(pol, led, board, 10)
    run(pol, led, board, 15)   # a pass with no event of it: its notice is told (STK-5343)
    assert parts(led, "WX-1") == ["project", "playbook", "class", "consent"]  # no project: no list to serve
    (ref, text, mention), asked = board.posted                  # the comment, then the ask to Bo, who filed it
    assert ref == "WX-1" and mention == [] and asked[2] == [BO]
    assert text == (
        "WX-1 is filed without what the `change` playbook's template names for it (A request names its project, "
        "playbook, class, the outcome item it serves and its consent):\n"
        "- Its board project: put it in the project whose work it is.\n"
        "- Its playbook: set its `playbook` metadata to one of `change`, `epic`, `measurement`, `incident` or "
        "`rollout`.\n"
        "- Its class: set its `impact` metadata to one of `A`, `B`, `C`, `D` or `E`.\n"
        "- Its consent lines: class C work lists `scope`, `keys`, `visual`, `copy` and `check` in its `## Consent` "
        "block, one `kind: bound` line each, and it has no `## Consent` block.\n"
        "It waits until each is there.")
    # the same version again records and posts nothing; a new version is read again
    board.held.append(work("WX-1", 20, "b1", kind="issue.status", block=None, project=None,
                           metadata={"playbook": None, "impact": None, "serves": None}, **{"from": "backlog", "to": "todo"}))
    assert run(pol, led, board, 30).intake.incomplete == 0 and len(board.posted) == 2
    board.held.append(work("WX-1", 40, "b2", kind="issue.edited", action="description_updated",
                           metadata={"serves": None}))
    run(pol, led, board, 50)
    run(pol, led, board, 55)   # a pass with no event of it: its notice is told (STK-5343)
    assert parts(led, "WX-1") == ["outcome"] and len(board.posted) == 4      # a comment and an ask for the new version
    assert [a.state for a in sorted(led.rows(kind="ask"), key=lambda a: a.opened)] == ["moved", "open"]
    assert board.posted[2][1].splitlines()[1] == (
        "- The outcome item it serves: set its `serves` metadata to the number of an item of the outcome list of App "
        "(1. Sign in works; 2. Builds are fast), or to a standing issue's key.")


def test_the_epic_template_is_not_changes_and_applies_to_an_epic(tmp_path):
    pol_ = rules(tmp_path)
    rows, needs = pol_.filing
    assert needs["epic"]["request"] != needs["change"]["request"] and "check" not in needs["epic"]["request"]
    board = Board([work("WX-1", 1, "a1", block="scope: renderer:pictures/*\nkeys: none", brief_paths=[DRAW]),
                   work("WX-2", 2, "a2", block="scope: renderer:pictures/*\nkeys: none", brief_paths=[DRAW],
                        metadata={"playbook": "epic"})])
    led = start(pol_, board)
    seed(led)
    run(pol_, led, board, 10)
    assert parts(led, "WX-1") == ["check"] and parts(led, "WX-2") == []
    assert led.get("board:WX-2").data[intake.CHECKED]["playbook"] == "epic"


# --- the box check its scope calls for ---------------------------------------------------------------------------------
DRAW = "pictures/draw.py"       # WX-90's file a brief names, which its wildcard `scope:` line then reaches


def seed(led) -> None:
    """STK-3195's case on the ledger: an issue that asks `verify`, its change's box row, and the files it touched."""
    led.put(Row(id="board:WX-90", kind="request", state="done", opened=T0, updated=T0, closed=T0, outcome="done",
                data={"metadata": {"verify": "bash tests/box/pictures.sh"}}))
    led.put(Row(id="git:acme/renderer#5", kind="land", state="merged", opened=T0, updated=T0,
                data={"repo": "acme/renderer", "paths": ["pictures/draw.py", "docs/notes.md"], "issue": "WX-90"}))
    led.put(Row(id="box:acme/renderer#5/1", kind="box", state="deleted", opened=T0, updated=T0,
                refs=["git:acme/renderer#5", "board:WX-90"], data={"issue": "WX-90"}))


def test_a_scope_another_issues_box_check_covers_needs_that_check_stk_3374(pol):
    """By part name (STK-4124): an issue carries WX-90's check when its `verify_with` names WX-90, or its own `verify`
    is WX-90's command whole (one part each); a command that only holds WX-90's, as a chain or in subshells, does not."""
    board = Board([work("WX-1", 1, "a1", block="scope: renderer:pictures/*\nkeys: none", brief_paths=[DRAW]),
                   work("WX-2", 2, "a2", block="scope: renderer:pictures/*\nkeys: none", brief_paths=[DRAW],
                        metadata={"verify": "bash tests/box/more.sh", "verify_with": "wx-90"}),
                   work("WX-3", 3, "a3", block="scope: renderer:src/*\nkeys: none", brief_paths=[DRAW]),
                   work("WX-4", 4, "a4", block="scope: renderer:pictures/*\nkeys: none", brief_paths=[DRAW],
                        metadata={"verify": "bash tests/box/other.sh"}),
                   work("WX-5", 5, "a5", block="scope: renderer:pictures/*\nkeys: none", brief_paths=[DRAW],
                        metadata={"verify": "( bash tests/box/pictures.sh ); ( bash tests/box/more.sh )"}),
                   work("WX-6", 6, "a6", block="scope: renderer:pictures/*\nkeys: none", brief_paths=[DRAW],
                        metadata={"verify": "bash tests/box/pictures.sh"}),
                   work("WX-7", 7, "a7", block="scope: renderer:pictures/*\nkeys: none", brief_paths=[DRAW],
                        metadata={"verify_with": "WX-90"})])
    led = start(pol, board)
    seed(led)
    run(pol, led, board, 10)
    run(pol, led, board, 11)   # a pass with no event of it: its notice is told (STK-5343)
    assert parts(led, "WX-1") == ["check"] and parts(led, "WX-2") == [] and parts(led, "WX-3") == []
    assert parts(led, "WX-4") == ["check"]                      # a check of its own that is not the one covering
    assert parts(led, "WX-5") == ["check"]                      # WX-90's command inside its own is no part by name
    assert parts(led, "WX-6") == [] and parts(led, "WX-7") == []
    text = next(t for r, t, _ in board.posted if r == "WX-1")
    assert ("- Its own box check: its scope covers `pictures/draw.py`, which the box check of WX-90 covers. Set its "
            "metadata `verify_with: WX-90`, beside any key it names already. Its check then runs that issue's `verify` "
            "once, as a part, and that issue's `verify_timeout` adds to its check's one limit, up to 10,800 seconds. "
            "Never paste its command.") in text
    assert rules_of(led, "WX-1", intake.INCOMPLETE)[0].reason.startswith(
        "It lacks its own box check, as the check of WX-90 covers its scope")


def test_a_box_check_of_a_change_no_box_readies_is_asked_of_no_issue_stk_4628(pol):
    """A two-repository team whose box readies acme/api alone (connections.yml `cloud.repos`): WX-90's box row is of
    an acme/renderer change, a box that never readied, so a scope over its paths asks nothing (STK-4536's mandately box
    asked STK-4628 and ten more); WX-91's, of an acme/api change, is still asked where a scope covers its paths."""
    pol = dataclasses.replace(pol, boxed=("acme/api",))
    board = Board([work("WX-1", 1, "a1", block="scope: renderer:pictures/*\nkeys: none", brief_paths=[DRAW]),
                   work("WX-2", 2, "a2", block="scope: api:src/*\nkeys: none", brief_paths=["src/x.py"])])
    led = start(pol, board)
    seed(led)
    led.put(Row(id="board:WX-91", kind="request", state="done", opened=T0, updated=T0, closed=T0, outcome="done",
                data={"metadata": {"verify": "bash tests/box/api.sh"}}))
    led.put(Row(id="git:acme/api#6", kind="land", state="merged", opened=T0, updated=T0,
                data={"repo": "acme/api", "paths": ["src/x.py"], "issue": "WX-91"}))
    led.put(Row(id="box:acme/api#6/1", kind="box", state="deleted", opened=T0, updated=T0,
                refs=["git:acme/api#6", "board:WX-91"], data={"issue": "WX-91"}))
    run(pol, led, board, 10)
    run(pol, led, board, 11)   # a pass with no event of it: its notice is told (STK-5343)
    assert parts(led, "WX-1") == [] and parts(led, "WX-2") == ["check"]
    text = next(t for r, t, _ in board.posted if r == "WX-2")
    assert "which the box check of WX-91 covers" in text and "WX-90" not in text


def test_a_subshell_verify_that_names_the_covering_issue_passes_filing_stk_4124(pol):
    """STK-4051 split its chain into subshells, so STK-3064's command was no longer a substring of its `verify`, and it
    sat 8 hours in `admitted`. Naming STK-3064 in `verify_with` carries that check, whatever its own command's shape,
    and its check runs STK-3064's part after its own."""
    block = "scope: renderer:pictures/*\nkeys: none"
    sub = "( cd renderer && pytest tests/test_a.py ); ( cd renderer && pytest tests/test_b.py )"
    board = Board([work("WX-51", 1, "a1", block=block, metadata={"verify": sub, "verify_with": "WX-90"})])
    led = start(pol, board)
    seed(led)
    run(pol, led, board, 10)
    assert parts(led, "WX-51") == []
    want = minter.wanted({"ref": "acme/renderer#51", "repo": "acme/renderer", "sha": "f" * 40, "issue": "WX-51"}, led)
    assert want.names == ["WX-51", "WX-90"] and want.timeout == 2 * minter.VERIFY_TIMEOUT
    assert want.command == f"( {sub} ) && ( bash tests/box/pictures.sh )"


def test_an_item_with_no_brief_scope_lines_is_asked_no_check_where_its_requests_scope_meets_one(pol):
    """Its block is its request's (core.tools `_plan`), so it has no path of its own: it is asked no check, and lacks
    nothing for it (STK-5844; from STK-5228 it lacked `check` for its brief's `scope:` lines)."""
    board = Board([work("WX-1", 1, "a1", block="scope: renderer:pictures/*\nkeys: none",
                        metadata={"verify": "bash tests/box/pictures.sh"}),
                   ev("issue.comment", 2, "WX-1", "a2", Actor(ANN, "Ann"), text="release"),
                   ev("issue.created", 3, "WX-2", "a3", AGENT, status="backlog", title="Item", parent="WX-1",
                      metadata={"impact": "D"}, impact="D", labels=[], first_line="Released with WX-1 (impact D)",
                      creator=AGENT.id)])
    led = start(pol, board)
    seed(led)
    run(pol, led, board, 10)
    assert (led.get("board:WX-2").data["route"]["kind"], led.get("board:WX-2").data["route"]["start"]) == \
        ("item", "parent")
    check = led.get("board:WX-2").data[intake.CHECKED]
    assert check["set"] == "item" and check["parts"] == []            # no consent asked of it: its request's binds
    assert intake.filing(led.get("board:WX-2"), pol, led).checks == ()


def box_run(led, issue: str, n: int, sha: str, verify: str, passed: bool = True, seconds: int = 600) -> None:
    """A box check of `issue` that ran on its own box row: started at T0, its verdict `seconds` later (core.minter
    `_record`), its key that of `verify` at `sha`."""
    key = minter.Want("", "", sha, issue, verify, None, "", minter.VERIFY_TIMEOUT).key
    rid, at = f"box:acme/renderer#{n}/1", T0 + timedelta(seconds=seconds)
    led.put(Row(id=rid, kind="box", state="deleted", opened=T0, updated=at, refs=[f"git:acme/renderer#{n}",
                                                                              f"board:{issue}"],
                data={"issue": issue, "checks": [key], "verdict": {"key": key, "sha": sha, "passed": passed,
                                                                   "ran": sha, "at": at.isoformat()}}))
    led.record(Transition(rid, T0, "up", "mandately", "bot", event=f"box:{key}#started:1", rule="minter.started",
                          data={"key": key, "n": 1}))
    led.record(Transition(rid, at, "up", "mandately", "bot", event=f"box:{key}#verdict", rule="minter.verdict",
                          reason="Verified on box: pass" if passed else "Verified on box: FAIL"))


def test_a_merged_issue_is_not_asked_for_the_overlap_stk_4096(pol):
    """STK-4028 was asked for STK-4051's check after its own change merged: the overlap is then the other issue's."""
    board = Board([work("WX-1", 1, "a1", block="scope: renderer:pictures/*\nkeys: none"),
                   work("WX-2", 2, "a2", block="scope: renderer:pictures/*\nkeys: none")])
    led = start(pol, board)
    seed(led)
    led.put(Row(id="git:acme/renderer#7", kind="land", state="merged", opened=T0, updated=T0,
                data={"repo": "acme/renderer", "paths": ["pictures/fox.py"], "issue": "WX-1"}))
    led.put(Row(id="git:acme/renderer#8", kind="land", state="open", opened=T0, updated=T0,
                data={"repo": "acme/renderer", "paths": ["pictures/draw.py"], "issue": "WX-2"}))
    run(pol, led, board, 10)
    run(pol, led, board, 11)   # a pass with no event of it: its notice is told (STK-5343)
    assert parts(led, "WX-1") == [] and parts(led, "WX-2") == ["check"]
    assert {r for r, _, _ in board.posted} == {"WX-2"}


def item(ref: str, n: float, eid: str, block: str | None, **marks) -> object:
    """An item the Planner filed under WX-1, released with it, with its own block or none."""
    return ev("issue.created", n, ref, eid, AGENT, status="backlog", title="Item", parent="WX-1",
              metadata={"impact": "D"}, impact="D", labels=[], first_line="Released with WX-1 (impact D)",
              creator=AGENT.id, **({"consent_block": block} if block else {}), **marks)


def test_stk_4394_an_item_reads_its_own_scope_and_is_asked_only_the_checks_it_reaches(pol):
    """STK-4394, an item that changed only mandately's AGENTS.md, was asked 17 box checks of another repository: the
    overlap read its request STK-4308's whole scope (core.engine `consent_of`). Now an item's own paths are read: its
    brief's `scope:` lines, never a block (its request's copy) nor its request's scope (STK-5844), which still binds
    its merge check."""
    request = "scope: renderer:pictures/*\nscope: mandately:AGENTS.md\nkeys: none"
    board = Board([work("WX-1", 1, "a1", block=request, metadata={"verify": "bash tests/box/pictures.sh"}),
                   ev("issue.comment", 2, "WX-1", "a2", Actor(ANN, "Ann"), text="release"),
                   item("WX-2", 3, "a3", "scope: mandately:AGENTS.md\nkeys: none"),      # STK-4394's shape
                   item("WX-3", 4, "a4", "scope: renderer:pictures/owl.py\nkeys: none"),
                   item("WX-4", 5, "a5", "scope: renderer:pictures/*\nkeys: none",
                        brief_scope="scope: renderer:pictures/draw.py"),
                   item("WX-5", 6, "a6", None)])
    led = start(pol, board)
    seed(led)                                   # WX-90's change touched pictures/draw.py and docs/notes.md
    run(pol, led, board, 10)
    assert "check" not in parts(led, "WX-2") and "check" not in parts(led, "WX-3")
    assert "check" in parts(led, "WX-4") and "check" not in parts(led, "WX-5")    # its brief's file; none
    assert engine.consent_of("WX-2", pol, led).covers("acme/renderer", "pictures/draw.py")   # still its merge's


def test_stk_5021_an_open_change_is_asked_only_the_checks_whose_change_shares_a_file_with_it(pol):
    """Once a change of the issue is open, the overlap is read from the files it touches, not its scope: WX-1 and WX-2
    both reach `pictures/*`, but only WX-2's change touches `pictures/draw.py`, which WX-90's change touched."""
    block = "scope: renderer:pictures/*\nkeys: none"
    board = Board([work("WX-1", 1, "a1", block=block), work("WX-2", 2, "a2", block=block)])
    led = start(pol, board)
    seed(led)
    for n, issue, path in ((7, "WX-1", "pictures/owl.py"), (8, "WX-2", "pictures/draw.py")):
        led.put(Row(id=f"git:acme/renderer#{n}", kind="land", state="open", opened=T0, updated=T0,
                    data={"repo": "acme/renderer", "paths": [path], "issue": issue}))
    run(pol, led, board, 10)
    run(pol, led, board, 11)   # a pass with no event of it: its notice is told (STK-5343)
    assert parts(led, "WX-1") == [] and parts(led, "WX-2") == ["check"]


def test_stk_5021_a_change_of_paths_no_box_check_reads_asks_none_and_is_asked_none(pol):
    """connections.yml `cloud.unboxed`: a change that touches only paths no box check reads (docs) adds no part by its
    paths (`cloud.parts`) or `verify_with`, and is asked no other issue's, though WX-90's change touched `docs/notes.md`
    too; its issue's own `verify` still runs, and the merge check waits for it (STK-6196: STK-6169's own `verify` on a
    doc-only head was dropped, and the change merged with no verdict). An issue that asks none of its own gets none."""
    block = "scope: renderer:docs/*\nkeys: none"
    board = Board([work("WX-1", 1, "a1", block=block, brief_paths=["docs/notes.md"]),
                   work("WX-2", 2, "a2", block=block, metadata={"verify": "bash tests/box/docs.sh"})])
    change = {"ref": "acme/renderer#12", "repo": "acme/renderer", "sha": "f" * 40, "issue": "WX-2",
              "paths": ["docs/notes.md"]}
    for unboxed, asked, names in (((), ["check"], ["WX-2", "WX-90"]), (("renderer:docs/*",), [], ["WX-2"])):
        led = start(dataclasses.replace(pol, unboxed=unboxed), board)
        seed(led)
        led.put(Row(id="git:acme/renderer#12", kind="land", state="open", opened=T0, updated=T0,
                    data={**change, "ref": None}))
        run(dataclasses.replace(pol, unboxed=unboxed), led, board, 10)
        assert parts(led, "WX-1") == asked and parts(led, "WX-2") == asked
        row = led.get("board:WX-2")             # WX-90 named by `verify_with` and by a `cloud.parts` row
        meta = {**row.data["metadata"], "verify_with": "WX-90"}
        led.put(dataclasses.replace(row, data={**row.data, "metadata": meta}))
        ruled = dataclasses.replace(pol, unboxed=unboxed, box_rows=((("renderer:docs/*",), ("WX-90",)),))
        want, waits = minter.verdict_of(change, led, ruled)
        assert want.verify == "bash tests/box/docs.sh" and want.names == names and waits is None
        assert (minter.wanted({**change, "issue": "WX-1"}, led, ruled) is None) == bool(unboxed)


def test_stk_5742_a_bang_entry_puts_a_path_back_and_the_last_entry_that_holds_it_decides(pol):
    """connections.yml `cloud.unboxed` reads in order, as gitignore does: a `!` entry puts back a path an earlier entry
    took out, so one pattern unboxes every AGENTS.md but the one a box check reads; a later plain entry takes it out
    again; a `!` entry for another repository holds nothing here, and a repository not known keeps the path boxed."""
    def boxless(unboxed, repo, *paths):
        return dataclasses.replace(pol, unboxed=unboxed).boxless(repo, list(paths))
    back = ("x:*/AGENTS.md", "!x:secret/AGENTS.md")
    assert boxless(back, "x", "a/AGENTS.md") and not boxless(back, "x", "secret/AGENTS.md")
    assert not boxless(back, "x", "a/AGENTS.md", "secret/AGENTS.md")       # one boxed path asks the check
    assert boxless((*back, "x:secret/*"), "x", "secret/AGENTS.md")          # a later plain entry takes it out again
    assert boxless(("!x:secret/AGENTS.md", "x:*/AGENTS.md"), "x", "secret/AGENTS.md")  # a `!` first puts back nothing
    assert boxless(("x:*/AGENTS.md", "!y:secret/AGENTS.md"), "acme/x", "secret/AGENTS.md")   # another repository's
    assert not boxless(back, None, "secret/AGENTS.md")                      # not known: every entry holds
    assert boxless(("*.md", "!docs/box.md"), "x", "docs/a.md") and not boxless(("*.md", "!docs/box.md"), "x",
                                                                                "docs/box.md")
    assert not boxless(("!x:a.md",), "x", "a.md") and not boxless(back, "x")   # only a `!`, or no paths: boxed


def test_stk_5742_the_schema_takes_a_bang_entry_and_still_refuses_a_malformed_one():
    for entry in ("!acme:docs/x.md", "!docs/*", "acme:docs/*", "*.md"):
        cloud = {"kind": "fakecloud", "unboxed": [entry]}
        assert policy.checked("connections.yml", {"cloud": cloud})["cloud"]["unboxed"] == [entry]
    for entry in ("!", "!!docs/x.md", "!acme:docs/a b.md", "acme:docs:x", "!a:b:c"):
        with pytest.raises(policy.PolicyError, match="is a path pattern, or a repository, a colon and a path pattern"):
            policy.checked("connections.yml", {"cloud": {"kind": "fakecloud", "unboxed": [entry]}})


def test_an_issue_whose_box_check_passed_under_its_verify_is_not_asked_stk_4096(pol):
    """A pass at a head under the `verify` it asks now; not one under an older `verify`, nor a FAIL."""
    block = "scope: renderer:pictures/*\nkeys: none"
    board = Board([work("WX-1", 1, "a1", block=block, brief_paths=[DRAW], metadata={"verify": "bash tests/box/own.sh"}),
                   work("WX-2", 2, "a2", block=block, brief_paths=[DRAW],
                        metadata={"verify": "bash tests/box/own.sh --all"}),
                   work("WX-3", 3, "a3", block=block, brief_paths=[DRAW],
                        metadata={"verify": "bash tests/box/own.sh"})])
    led = start(pol, board)
    seed(led)
    box_run(led, "WX-1", 11, "a" * 40, "bash tests/box/own.sh")
    box_run(led, "WX-2", 12, "b" * 40, "bash tests/box/own.sh")         # under the `verify` before this one
    box_run(led, "WX-3", 13, "c" * 40, "bash tests/box/own.sh", passed=False)
    run(pol, led, board, 10)
    assert parts(led, "WX-1") == [] and parts(led, "WX-2") == ["check"] and parts(led, "WX-3") == ["check"]


def test_a_check_whose_parts_could_not_run_together_is_not_asked_and_the_comment_says_why(pol):
    """Each part's `verify_timeout`, once by name: past 10,800 seconds together (core.minter MAX_CANDIDATE_TIMEOUT), the
    check is not asked, and a comment for other parts says why. An issue with no part of its own adds only the
    other's."""
    block = "scope: renderer:pictures/*\nkeys: none"
    long = {"verify": "bash tests/box/own.sh", "verify_timeout": "3600", "verify_with": "WX-91, WX-92",
            "playbook": None}
    board = Board([work("WX-1", 1, "a1", block=block, metadata=long, brief_paths=[DRAW]),
                   work("WX-2", 2, "a2", block=block, brief_paths=[DRAW])])
    led = start(pol, board)
    seed(led)
    for k in ("WX-91", "WX-92"):
        led.put(Row(id=f"board:{k}", kind="request", state="done", opened=T0, updated=T0, closed=T0, outcome="done",
                    data={"metadata": {"verify": f"bash tests/box/{k}.sh", "verify_timeout": "3600"}}))
    run(pol, led, board, 10)
    run(pol, led, board, 11)   # a pass with no event of it: its notice is told (STK-5343)
    assert parts(led, "WX-1") == ["playbook"]                   # 3 x 3,600 s of its own and WX-90's 1,500 s
    assert parts(led, "WX-2") == ["check"]                      # WX-90's 1,500 s alone
    text = next(t for r, t, _ in board.posted if r == "WX-1")
    assert ("- Not asked: the box check of WX-90 (`verify_with: WX-90`), though its scope covers `pictures/draw.py`, "
            "which that check covers. Its parts and that check's would run about 205 minutes together, past the 180 "
            "minutes a check's parts may run.") in text
    f = intake.filing(led.get("board:WX-1"), pol, led)
    assert f.checks == ()
    assert f.unasked == (("WX-90", "`verify_with: WX-90`", "pictures/draw.py", 12300),)


# --- who is told ---------------------------------------------------------------------------------------------------------
def test_an_agent_that_filed_it_is_woken_with_the_parts(pol):
    board = FBoard([work("WX-1", 1, "a1", by=AGENT, metadata={"playbook": None})])
    led = start(pol, board)
    run(pol, led, board, 10)
    assert board.woken == [] and board.posted == []             # it waits for a pass with no event of it
    run(pol, led, board, 11)   # a pass with no event of it: its notice is told (STK-5343)
    ((ref, agent, text),) = board.woken
    assert (ref, agent) == ("WX-1", AGENT.id) and board.posted == []
    assert "- Its playbook: set its `playbook` metadata" in text and \
        text.endswith("It waits until each is there, and nobody is asked to paste them.")
    assert led.get("board:WX-1").data[intake.CHECKED]["comment"] == "w1"
    assert list(led.rows(kind="ask")) == []                     # an agent is woken, never asked


def test_a_person_who_filed_it_is_asked_once_and_the_ask_closes_once_it_lacks_nothing(pol):
    board = FBoard([work("WX-1", 1, "a1", metadata={"playbook": None})])
    led = start(pol, board)
    run(pol, led, board, 10)
    assert board.posted == [] and list(led.rows(kind="ask")) == []      # it waits for a pass with no event of it
    run(pol, led, board, 11)   # a pass with no event of it: its notice is told (STK-5343)
    assert [p[0] for p in board.posted] == ["WX-1", "WX-1"]    # the comment, then the ask mentioning Bo
    (ask,) = led.rows(kind="ask")
    assert ask.data["rule"] == intake.FILING_ASK and ask.data["to"] == BO and ask.closed is None
    assert ask.data["shape"]["what"] == "WX-1 is filed without its playbook. Will you add them?"
    assert board.posted[1][2] == [BO]
    run(pol, led, board, 20)                                    # nothing new: no second ask
    assert len(list(led.rows(kind="ask"))) == 1
    board.held.append(work("WX-1", 30, "b1", kind="issue.edited", action="metadata_updated"))
    run(pol, led, board, 40)
    (ask,) = led.rows(kind="ask")
    assert ask.state == "moved" and parts(led, "WX-1") == []
    assert len(board.posted) == 2                               # nothing more is posted once it lacks nothing


def test_stk_4116_an_ask_the_issue_no_longer_needs_closes_on_the_next_pass_whatever_event_changed_it(pol):
    """STK-4090: the edit that answered the filing ask on STK-4089 closed nothing, and a person closed it half an hour
    later. The ask is read again on every pass: once its issue's filing lacks nothing, it closes, even where the event
    that changed the issue recorded no new filing version (here a board read, which `_filing` passes over)."""
    board = FBoard([work("WX-1", 1, "a1", metadata={"playbook": None})])
    led = start(pol, board)
    run(pol, led, board, 10)
    run(pol, led, board, 11)   # a pass with no event of it: its notice is told (STK-5343)
    (ask,) = led.rows(kind="ask")
    assert ask.closed is None
    board.held.append(work("WX-1", 30, "b1", kind="issue.edited", action="read"))
    run(pol, led, board, 40)
    (ask,) = led.rows(kind="ask")
    assert ask.state == "moved" and [t.reason for t in led.transitions(ask.id)][-1] == \
        "WX-1 was edited, and its filing lacks nothing now."
    assert len(board.posted) == 2


def test_the_consent_fix_role_is_woken_on_a_request_not_released_yet(tmp_path):
    pol_ = rules(tmp_path)
    reg = roles.load(tmp_path / f".mandately-{OWN}")

    class Conducted(FBoard):
        def people(self):
            return [*super().people(), Actor("agent-cond", "Conductor", "agent")]
    board = Conducted([work("WX-1", 1, "a1", metadata={"playbook": None})])
    led = SQLiteLedger()
    from mandately.core import watch
    watch.run_once(pol_, led, board, start=T0 - timedelta(minutes=5), now=mins(0), roles=reg)
    watch.run_once(pol_, led, board, now=mins(10), roles=reg)
    assert board.woken == []                                    # it waits for a pass with no event of it
    watch.run_once(pol_, led, board, now=mins(11), roles=reg)   # a pass with no event of it: its notice is told (STK-5343)
    ((ref, agent, text),) = board.woken
    assert (ref, agent) == ("WX-1", "agent-cond") and "- Its playbook:" in text
    assert list(led.rows(kind="ask")) == []                     # the role adds them: Bo is not asked


def test_a_repeat_request_waits_for_its_cause_before_a_persons_inbox_lists_it(tmp_path):
    """The owner, 2026-12-31: STK-4930, opened again on one failed run, came to his Inbox with nobody asked what it
    was. The role that drafts is woken to write its cause or cancel it; no `release` takes until then, and no Inbox
    lists it for `repeats.update_h` hours."""
    pol_, plan = rules(tmp_path), Actor("agent-plan", "Planner", "agent")
    reg = roles.load(tmp_path / f".mandately-{OWN}")

    class Planned(FBoard):
        def people(self):
            return [*super().people(), Actor("agent-cond", "Conductor", "agent"), plan]
    board, led = Planned([work("WX-1", 2, "a1", headings=["Consent"])]), SQLiteLedger()
    kept = Row("repeat:failed_runs/1", repeats.KIND, repeats.OPEN, mins(1), mins(1), None, data={
        "kind": "failed_runs", "issue": "WX-1", "round": 1, "told": mins(1).isoformat()})

    def listed(n: float, *more, **kw) -> bool:
        board.held.extend(more)
        led.put(kept)                               # its class stands, whatever the loop reads on this ledger
        watch.run_once(pol_, led, board, now=mins(n), roles=reg, **kw)
        return "board:WX-1" in [r.id for r in intake.waiting_release(pol_, led, BO, mins(n))]

    def wrote(n: float, eid: str, *heads: str):
        return work("WX-1", n, eid, by=plan, kind="issue.edited", action="description_updated", creator=BO,
                    headings=[*heads, "Consent"])
    assert not listed(0, start=T0 - timedelta(minutes=5)) and not listed(10) and not listed(11)
    [(ref, agent, text)] = board.woken
    assert (ref, agent, parts(led, "WX-1")) == ("WX-1", "agent-plan", ["cause"])
    assert "cancel it on the board" in text and "`## The class`: What its times share" in text
    assert "Add each from its brief" not in text and list(led.rows(kind="ask")) == []
    assert not listed(20, ev("issue.comment", 15, "WX-1", "c1", Actor(BO, "Bo"), text="release"))
    [said] = [t for t in led.transitions("board:WX-1") if t.rule == "command.release"]
    assert said.verdict == "refuse" and "WX-1 is filed without its cause" in said.reason
    assert "the agent that plans your work" in said.reason
    assert not listed(24 * 60) and listed(24 * 60 + 2)                              # a wake that came to nothing
    assert listed(1500, wrote(1490, "a2", "The class")) and parts(led, "WX-1") == ["cause"]     # one of the two
    listed(1510, wrote(1505, "a3", "the class", "Done when"))
    assert parts(led, "WX-1") == []
    kept.data[repeats.AGAIN] = mins(1600).isoformat()                               # its class came back
    row = led.get("board:WX-1")
    assert repeats.unsorted(row, pol_, led) is None
    led.put(kept)
    assert repeats.unsorted(row, pol_, led) == mins(1600)                           # what it says is of the times before


# --- before the rule -----------------------------------------------------------------------------------------------------
def test_an_old_issue_is_checked_for_its_consent_alone_until_it_is_edited(pol):
    board = Board([work("WX-1", 1, "a1", metadata={"playbook": None})])
    led = SQLiteLedger()
    run(pol, led, board, 10, first=True)                        # the first run comes after the filing
    assert led.get("board:WX-1").data[intake.CHECKED]["set"] == "before" and board.posted == []
    assert reactions.table_first("filing", led) == mins(10)    # kept with the executor's first runs
    board.held.append(ev("issue.comment", 20, "WX-1", "b1", Actor(ANN, "Ann"), text="release"))
    run(pol, led, board, 30)
    assert [t.verdict for t in led.transitions("board:WX-1") if t.rule == "command.release"] == ["proceed"]
    board.held.append(work("WX-2", 31, "b2", metadata={"playbook": None}))       # filed after: checked
    board.held.append(work("WX-1", 32, "b3", kind="issue.edited", action="description_updated",
                           metadata={"playbook": None}))
    run(pol, led, board, 40)
    # STK-4147: WX-1 was released before its edit, so the filing check reads it no more
    assert parts(led, "WX-2") == ["playbook"] and led.get("board:WX-1").data[intake.CHECKED]["set"] == "before"
    assert intake.filing(led.get("board:WX-1"), pol, led) is None
    assert not [t for r, t, _ in board.posted if r == "WX-1" and t.startswith("WX-1 is filed")]


def test_old_work_meets_the_consent_check_of_before_its_version_comment_and_refusal(pol):
    """No regression on old work (the host session, 2026-11-15): an issue filed before the table first ran is checked
    for its consent alone, with the version, comment and refusal of before STK-3605, and nobody is asked."""
    board = Board([work("WX-1", 1, "a1", block="scope: api:src/x.py", project=None, metadata={"playbook": None}),
                   work("WX-2", 2, "a2", block="scope: api:src/x.py")])
    led = SQLiteLedger()
    block, missing = "scope: api:src/x.py", ["keys"]
    old = hashlib.sha256(json.dumps([block, missing]).encode()).hexdigest()[:12]      # the version STK-3326 kept
    led.put(Row(id="board:WX-2", kind="request", state="backlog", opened=mins(2), updated=mins(2),
                data={intake.CHECKED: {"version": old, "missing": missing, "comment": "c0"}}))
    run(pol, led, Board([]), 10, first=True)                    # WX-2 was filed and checked before this run
    reactions_first = reactions.table_first("filing", led)
    led2 = SQLiteLedger()
    run(pol, led2, board, 10, first=True)                       # both filed before this ledger's first run
    run(pol, led2, board, 11)   # a pass with no event of it: its notice is told (STK-5343)
    assert reactions.table_first("filing", led2) == mins(10) == reactions_first
    check = led2.get("board:WX-1").data[intake.CHECKED]
    assert (check["set"], check["version"], check["missing"]) == ("before", old, ["keys"])
    assert [t.reason for t in rules_of(led2, "WX-1", intake.INCOMPLETE)] == [
        "The `## Consent` block lacks `keys`, which class D needs."]
    assert [p[1] for p in board.posted if p[0] == "WX-1"] == [intake.incomplete_text(   # STK-3326's, `consent_fix`'s
        "WX-1", "D", ["scope", "keys"], ["keys"], True, fix=True)]
    assert board.posted[0][1].startswith("WX-1 has a `## Consent` block without `keys`, and class D work lists")
    assert list(led2.rows(kind="ask")) == []                    # old work: no ask to the person who filed it
    # a ledger that kept STK-3326's version posts nothing again for the same block
    board2 = Board([work("WX-2", 12, "a2", kind="issue.status", block=block, **{"from": "backlog", "to": "todo"})])
    run(pol, led, board2, 20)
    assert board2.posted == [] and led.get("board:WX-2").data[intake.CHECKED]["version"] == old
    # its release is refused for its consent, in the words of before, and nothing else
    board.held.append(ev("issue.comment", 20, "WX-1", "b1", Actor(BO, "Bo"), text="release"))
    run(pol, led2, board, 30)
    (said,) = [t for t in led2.transitions("board:WX-1") if t.rule == "command.release"]
    assert said.verdict == "refuse" and said.reason == (
        "Release refused: the `## Consent` block on WX-1 lacks `keys`, which class D needs before it starts "
        "(classes.yml `consent_enforce`). The Conductor is asked to write them into its description; say `release` "
        "again once they are there.")
    assert engine.filing_gaps("board:WX-1", pol, led2) == ["consent"]


def test_a_block_written_after_the_start_is_not_asked_for_again_stk_3747(pol):
    """STK-3432 and STK-3442 (2026-11-16 07:59Z): filed with no block, started, the block written into the description
    after that, then a metadata edit. The row keeps the consent it started with (core.engine `_take_consent`), so the
    merge check reads none; no edit of the description can change that, and the control plane read the consent at
    filing only while the issue was filed (cp/intake.py:1015). The filing check asks nothing of its consent once the
    work started."""
    board = Board([work("WX-1", 1, "a1", block=None),
                   work("WX-1", 2, "a2", by=Actor(ANN, "Ann"), block=None, kind="issue.status",
                        **{"from": "backlog", "to": "in_progress"}),
                   work("WX-1", 3, "a3", kind="issue.edited", action="description_updated")])
    led = SQLiteLedger()
    run(pol, led, board, 10, first=True)                        # filed, started and edited before the first run
    assert engine.started("board:WX-1", pol, led) and led.get("board:WX-1").consent.get("description") is None
    assert led.get("board:WX-1").data[intake.CHECKED]["set"] == "before"
    posted, recorded = len(board.posted), len(rules_of(led, "WX-1", intake.INCOMPLETE))   # at filing, as then
    board.held.append(work("WX-1", 20, "b1", by=AGENT, kind="issue.edited", action="metadata_updated"))
    run(pol, led, board, 30)
    assert led.get("board:WX-1").data[intake.CHECKED]["set"] == "request" and parts(led, "WX-1") == []
    assert board.posted[posted:] == [] and len(rules_of(led, "WX-1", intake.INCOMPLETE)) == recorded
    assert engine.consent_of("WX-1", pol, led).scope is None     # what binds stays as it started: no block taken
    assert intake.filing(led.get("board:WX-1"), pol, led).missing == ()       # dispatch reads the same


def test_a_block_in_a_comment_is_named_as_read_not_as_missing_stk_3747(pol):
    """The comment's consent line says what `_lacks` read (core.engine `consent_of`): a block a person who may release
    posted in a comment counts, so a description with none is not said to have no block."""
    board = Board([work("WX-1", 1, "a1", block=None),
                   ev("issue.comment", 2, "WX-1", "a2", Actor(BO, "Bo"), text="## Consent\nscope: api:src/x.py")])
    led = start(pol, board)
    run(pol, led, board, 10)
    run(pol, led, board, 11)   # a pass with no event of it: its notice is told (STK-5343)
    assert led.get("board:WX-1").consent.get("description") is None
    assert led.get("board:WX-1").data[intake.CHECKED]["missing"] == ["keys"]
    (text,) = [t for r, t, _ in board.posted if r == "WX-1" and t.startswith("WX-1 is filed")]
    assert ("- Its consent lines: class D work lists `scope` and `keys` in its `## Consent` block, one `kind: bound` "
            "line each, and its block lacks `keys`.") in text


def test_old_items_dispatch_and_plan_as_before(pol):
    led = SQLiteLedger()
    reactions.table_first("filing", led, mins(5))
    route = {"kind": "item", "klass": "C", "read": "default", "holders": [], "wait": "none", "on": None}
    led.put(Row(id="board:WX-1", kind="request", state="todo", opened=mins(1), updated=mins(1),
                data={"creator": BO, "route": {**route, "kind": "request", "start": "release"}}))
    led.put(Row(id="board:WX-2", kind="request", state="todo", opened=mins(2), updated=mins(2),
                data={"parent": "WX-1", "route": {**route, "start": "parent"}}))
    led.put(Row(id="board:WX-3", kind="request", state="todo", opened=mins(3), updated=mins(3),
                data={"parent": "WX-1", "route": {**route, "start": "release"}}))
    assert intake.filing(led.get("board:WX-2"), pol, led).needs == "none"         # released with its request
    old = intake.filing(led.get("board:WX-3"), pol, led)
    assert (old.needs, old.missing) == ("before", ("consent",))                  # its consent alone, as before


def test_a_team_without_the_before_rule_row_checks_every_open_issue(tmp_path):
    d = tmp_path / ".mandately"
    shutil.copytree(pack_folder(OWN), d)
    shutil.copy(pack_folder("default") / "prices.yml", d) if not (d / "prices.yml").exists() else None
    (d / "people.yml").write_text(f"owner: [{ANN}]\nroles:\n  release: [{BO}]\n  go: [{BO}]\n  ship: [{BO}]\n"
                                  "agents: [agent-claude]\n")
    default = yaml.safe_load((pack_folder("default") / "selection.yml").read_text())
    own = yaml.safe_load((d / "selection.yml").read_text())
    own["filing"] = [r for r in default["filing"] if "before_rule" not in r["when"]]       # both rows
    (d / "selection.yml").write_text(yaml.safe_dump(own, sort_keys=False))
    pol_ = policy.load(d)
    board = Board([work("WX-1", 1, "a1", metadata={"playbook": None})])
    led = SQLiteLedger()
    run(pol_, led, board, 10, first=True)
    run(pol_, led, board, 11)   # a pass with no event of it: its notice is told (STK-5343)
    assert parts(led, "WX-1") == ["playbook"] and [p[2] for p in board.posted] == [[], [BO]]


# --- the work waits ------------------------------------------------------------------------------------------------------
def test_a_release_is_refused_naming_every_missing_part(pol):
    board = Board([work("WX-1", 1, "a1", block="scope: api:src/x.py", project=None, metadata={"playbook": None}),
                   ev("issue.comment", 5, "WX-1", "a2", Actor(BO, "Bo"), text="release")])
    led = start(pol, board)
    run(pol, led, board, 10)
    said = [t for t in led.transitions("board:WX-1") if t.rule == "command.release"]
    assert [t.verdict for t in said] == ["refuse"]
    assert said[0].reason == (
        "Release refused: WX-1 is filed without its board project, its playbook and the `## Consent` lines `keys` "
        "that class D needs, which it names before it starts (selection.yml `filing`). The Conductor is asked to add "
        "them; say `release` again once they are there.")
    assert engine.filing_gaps("board:WX-1", pol, led) == ["project", "playbook", "consent"]
    assert engine.release_refused("board:WX-1", pol, led) == (said[0].reason, False)     # the Inbox's read


def test_stk_4739_a_release_refused_only_for_its_playbook_takes_effect_once_the_conductor_sets_it(pol):
    """STK-4722 was filed at 13:14:06 and released at 13:15:38, before the Conductor could fill in its playbook, so the
    owner had to say `release` again. A release refused only for gaps outside the consent lines is kept: it takes
    effect on the event that closes them, once, as that person's release, and is said on the issue."""
    board = Board([work("WX-1", 1, "a1", metadata={"playbook": None}),
                   ev("issue.comment", 5, "WX-1", "c1", Actor(BO, "Bo"), text="release"),
                   work("WX-1", 12, "a2", kind="issue.edited", action="metadata_updated")])
    led = start(pol, board)
    run(pol, led, board, 10)
    (said,) = [t for t in led.transitions("board:WX-1") if t.rule == "command.release"]
    assert said.verdict == "refuse" and said.reason == (
        "Release waits: WX-1 is filed without its playbook, which it names before it starts (selection.yml "
        "`filing`). The Conductor is asked to add them. The `release` is kept: it takes effect once they are there, "
        "with no second `release`.")
    assert not engine.released("board:WX-1", None, pol, led) and led.get("board:WX-1").data[intake.HELD]["by"] == BO
    run(pol, led, board, 20)
    took = [t for t in led.transitions("board:WX-1") if t.rule == "command.release"][1:]
    assert [(t.verdict, t.actor, t.at, t.data) for t in took] == [("proceed", BO, mins(12), {intake.KEPT: "c1"})]
    assert engine.released("board:WX-1", None, pol, led) and intake.HELD not in led.get("board:WX-1").data
    assert led.marks(f"{intake.HELD}:") == {}
    (note,) = [p for p in board.posted if "takes effect now" in p[1]]
    assert note[0] == "WX-1" and note[2] == [] and note[1].startswith(
        f"{BO}'s `release`, said at 09:05 UTC on 16 November, takes effect now: WX-1's filing lacks nothing.\n"
        f"Released WX-1 on {BO}'s `release`.")
    run(pol, led, board, 30)                                    # once
    assert len([t for t in led.transitions("board:WX-1") if t.rule == "command.release"]) == 2


def test_stk_4739_a_release_refused_for_its_consent_lines_is_not_kept_and_waits_for_a_new_release(pol):
    board = Board([work("WX-1", 1, "a1", block="scope: api:src/x.py", metadata={"playbook": None}),
                   ev("issue.comment", 5, "WX-1", "c1", Actor(BO, "Bo"), text="release"),
                   work("WX-1", 12, "a2", kind="issue.edited", action="metadata_updated")])
    led = start(pol, board)
    run(pol, led, board, 10)
    (said,) = [t for t in led.transitions("board:WX-1") if t.rule == "command.release"]
    assert said.verdict == "refuse" and said.reason.startswith("Release refused: ") and \
        said.reason.endswith("say `release` again once they are there.")
    assert intake.HELD not in led.get("board:WX-1").data
    board.held.append(work("WX-1", 14, "a3", kind="issue.edited", action="description_updated"))   # its lines now
    run(pol, led, board, 20)
    assert engine.filing_gaps("board:WX-1", pol, led) == []
    assert [t.verdict for t in led.transitions("board:WX-1") if t.rule == "command.release"] == ["refuse"]
    assert not engine.released("board:WX-1", None, pol, led)


def test_stk_4739_a_kept_release_is_dropped_by_a_later_hold_and_by_a_changed_block(pol):
    board = Board([work("WX-1", 1, "a1", metadata={"playbook": None}),
                   ev("issue.comment", 5, "WX-1", "c1", Actor(BO, "Bo"), text="release"),
                   work("WX-2", 2, "b1", metadata={"playbook": None}),
                   ev("issue.comment", 6, "WX-2", "c2", Actor(BO, "Bo"), text="release"),
                   ev("issue.comment", 8, "WX-1", "c3", Actor(BO, "Bo"), text="hold"),
                   work("WX-1", 12, "a2", kind="issue.edited", action="metadata_updated"),
                   work("WX-2", 12, "b2", kind="issue.edited", action="metadata_updated",
                        block="scope: api:src/*\nkeys: none")])
    led = start(pol, board)
    run(pol, led, board, 20)
    for ref in ("WX-1", "WX-2"):
        assert [t.verdict for t in led.transitions(f"board:{ref}") if t.rule == "command.release"] == ["refuse"]
        assert not engine.released(f"board:{ref}", None, pol, led) and intake.HELD not in led.get(f"board:{ref}").data
    assert led.marks(f"{intake.HELD}:") == {}


def test_stk_3280_a_sub_issues_scope_only_narrows_its_parents_and_a_release_of_one_that_widens_it_is_refused(pol):
    """The control plane's release check refused a child's `scope:` entry outside its parent's: "a child only narrows
    it" (tools/preapproval.py:594-597 `release_problems`, `_inside` :557), while its gate read the lineage's consent as
    one union (:547 `lineage_consent`), as core.engine `consent_of` does. Mandately had the union and no check: from
    2026-11-15 to 11-21, 5 sub-issues released on their own widened their parent's scope (STK-3321 under STK-3293 named
    `mandately:AGENTS.md`). An entry inside a parent's glob narrows it; one outside, or a glob wider than the
    parent's, is named, and a person's `release` of it is refused."""
    parent = "scope: api:src/*\nkeys: none"
    board = Board([work("WX-1", 1, "a1", block=parent),
                   work("WX-2", 2, "a2", block="scope: api:src/x.py, api:src/lib/*, api:docs/*\nkeys: none",
                        parent="WX-1"),
                   work("WX-3", 3, "a3", block="scope: api:src/x.py, api:src/lib/*\nkeys: none", parent="WX-1"),
                   ev("issue.comment", 5, "WX-2", "c2", Actor(BO, "Bo"), text="release"),
                   ev("issue.comment", 6, "WX-3", "c3", Actor(BO, "Bo"), text="release")])
    led = start(pol, board)
    run(pol, led, board, 10)
    two, three = (intake.filing(led.get(f"board:{k}"), pol, led) for k in ("WX-2", "WX-3"))
    assert two.widens == ("api:docs/*",) and "consent" in two.missing
    assert three is None                        # released: what binds it was read at its release (STK-4147)
    (said,) = [t for t in led.transitions("board:WX-2") if t.rule == "command.release"]
    assert said.verdict == "refuse" and "a `scope:` inside its parent's, where `api:docs/*` is outside it (a " \
        "sub-issue only narrows it)" in said.reason
    assert [t.verdict for t in led.transitions("board:WX-3") if t.rule == "command.release"] == ["proceed"]


def test_a_release_on_a_control_issue_filed_after_the_first_pass_lifts_its_hold_stk_3763(pol):
    """The control issue is no work: its `release` is a lever (core.control), so the filing check never reads it, however
    late it reached the ledger. Filed after the first pass, the `before_rule` row no longer covers it, and the
    `request` row read it as a request lacking its project, playbook, class and outcome, which refused its `release`."""
    board = Board([ev("issue.created", 5, "WX-1", "c1", Actor(ANN, "Ann"), status="todo", title=control.TITLE,
                      metadata=dict(control.TAG), labels=[], first_line=control.DESCRIPTION),
                   ev("issue.comment", 6, "WX-1", "c2", text="hold"),
                   ev("issue.comment", 8, "WX-1", "c3", text="release")])

    def run_(n, first=False):
        return watch.run_once(pol, led, board, start=T0 - timedelta(minutes=5) if first else None, now=mins(n),
                              control_issue="WX-1")
    led = SQLiteLedger()
    run_(0, first=True)                                  # the first pass: nothing filed yet
    assert reactions.table_first("filing", led) is not None
    run_(10)
    said = [(t.rule, t.verdict) for t in led.transitions("board:WX-1") if t.rule.endswith(("hold", "release"))]
    assert ("command.release", "proceed") in said and ("command.hold", "proceed") in said
    assert control.levers("WX-1", led).held is None
    assert intake.filing(led.get("board:WX-1"), pol, led) is None and engine.filing_gaps("board:WX-1", pol, led) == []
    assert intake.CHECKED not in led.get("board:WX-1").data and rules_of(led, "WX-1", intake.INCOMPLETE) == []
    assert not [p for p in board.posted if "is filed without" in p[1]]


def test_dispatch_gives_no_item_that_lacks_its_class(pol):
    led = SQLiteLedger()
    led.put(Row(id="board:WX-1", kind="request", state="todo", opened=mins(1), updated=mins(1),
                data={"creator": BO, "route": {"kind": "request", "klass": "D", "read": "impact", "start": "release",
                                "holders": [BO], "wait": "none", "on": None}}))
    led.put(Row(id="board:WX-2", kind="request", state="todo", opened=mins(2), updated=mins(2),
                data={"parent": "WX-1", "route": {"kind": "item", "klass": "C", "read": "default",
                                                  "start": "parent", "holders": [], "wait": "none", "on": None}}))
    reactions.table_first("filing", led, T0)
    f = intake.filing(led.get("board:WX-2"), pol, led)
    assert (f.needs, f.missing) == ("item", ("class",))
    assert dispatch.lacking(f, led.get("board:WX-2"), pol) == \
        "it waits until it names its class (selection.yml `filing`)"


def test_stk_3667_items_a_plan_names_ahead_of_its_requests_release_are_its_items(pol):
    """STK-3667: the items a plan names under a request not released yet, filed by an agent's account, start with its
    release and are checked as its items: the `plan` tool's mark routes each so from its filing, while its plan line is
    not read its outcome is not known and nothing is named, and once the plan is read a line that names what it serves
    asks nothing and one that names nothing is named lacking it. A sub-issue no plan names waits for its own release,
    as before. Neither of the first two waits for a release of its own, and the request's release releases them."""
    from mandately.core import plans
    from test_closing import PLANNER                    # the default register's planning role's agent

    def planned(ref: str, n: float) -> object:          # as the `plan` tool files an item: its mark and the consent
        return ev("issue.created", n, ref, f"i-{ref}", PLANNER, status="todo", title=f"Item {ref}", parent="WX-1",
                  metadata={"impact": "C", "role": "Builder", intake.PLAN_MARK: "WX-1"}, impact="C", labels=[],
                  first_line="Item", consent_block=C_BLOCK, creator=PLANNER.id)
    items = [plans.Item("WX-2", "Item WX-2", "Builder", 1, (), "1"), plans.Item("WX-3", "Item WX-3", "Builder", 2)]
    board = FBoard([work("WX-1", 1, "a1", by=AGENT, block=C_BLOCK, metadata={"impact": "C"}),
                    planned("WX-2", 2), planned("WX-3", 3),
                    ev("issue.created", 4, "WX-4", "a4", AGENT, status="todo", title="A side job", parent="WX-1",
                       metadata={"impact": "C"}, impact="C", labels=[], first_line="Filed", creator=AGENT.id)])
    led = start(pol, board)
    run(pol, led, board, 4.5)                           # the items are read before the plan comment
    for ref in ("WX-2", "WX-3"):
        assert (route(led, ref)["kind"], route(led, ref)["start"]) == ("item", "parent")
        f = intake.filing(led.get(f"board:{ref}"), pol, led)
        assert (f.needs, f.missing, f.unknown) == ("item", (), ("outcome",))
    board.held.append(ev("issue.comment", 5, "WX-1", "a5", PLANNER, text=plans.text("WX-1", items)))
    run(pol, led, board, 10)
    assert parts(led, "WX-2") == [] and not rules_of(led, "WX-2", intake.INCOMPLETE)
    assert parts(led, "WX-3") == ["outcome"] and led.get("board:WX-3").data[intake.CHECKED]["set"] == "item"
    told = [r for r, *_ in board.posted] + [r for r, *_ in board.woken]
    assert "WX-2" not in told and "WX-3" in told
    assert (route(led, "WX-4")["start"], parts(led, "WX-4")) == ("release", ["outcome"])     # on no plan
    assert led.get("board:WX-4").data[intake.CHECKED]["set"] == "item_alone"
    assert [r.id for r in intake.waiting_release(pol, led, BO)] == ["board:WX-1", "board:WX-4"]
    board.held.append(ev("issue.comment", 11, "WX-1", "a6", text="release"))
    run(pol, led, board, 20)
    assert [t.verdict for t in led.transitions("board:WX-1") if t.rule == "command.release"] == ["proceed"]
    assert intake.released(led.get("board:WX-2"), pol, led) and intake.released(led.get("board:WX-3"), pol, led)


def test_an_item_released_with_its_request_needs_no_consent_and_one_released_alone_does(pol):
    led = SQLiteLedger()
    reactions.table_first("filing", led, T0)
    route = {"kind": "item", "klass": "D", "read": "impact", "holders": [], "wait": "none", "on": None}
    for ref, start_ in (("WX-2", "parent"), ("WX-3", "release")):
        led.put(Row(id=f"board:{ref}", kind="request", state="backlog", opened=mins(2), updated=mins(2),
                    data={"parent": "WX-1", "route": {**route, "start": start_}}))
    assert intake.filing(led.get("board:WX-2"), pol, led).needs == "item"
    alone = intake.filing(led.get("board:WX-3"), pol, led)
    assert alone.needs == "item_alone" and "consent" in alone.missing and alone.lacks == ("scope", "keys")


# --- the rules ---------------------------------------------------------------------------------------------------------
def test_the_default_rows_and_templates_are_the_packs():
    pol_ = policy.load(pack_folder("default"))
    rows, needs = pol_.filing
    assert [r["then"] for r in rows] == ["none", "none", "none", "before", "item", "item_alone", "request"]
    assert set(needs) == set(pol_.playbooks.playbooks) == {"change", "epic", "measurement", "incident", "rollout"}
    assert needs["change"]["request"] == ["project", "playbook", "class", "outcome", "consent", "check", "cause"]
    assert all(needs[b]["before"] == ["consent"] for b in ("change", "epic", "measurement"))
    assert "check" not in needs["measurement"]["item"] and needs["incident"] == {} and needs["rollout"] == {}


def _own(tmp_path, change) -> policy.PolicySet:
    d = tmp_path / "bad"
    shutil.copytree(pack_folder("default"), d)
    doc = yaml.safe_load((d / "selection.yml").read_text())
    change(doc)
    (d / "selection.yml").write_text(yaml.safe_dump(doc, sort_keys=False))
    return policy.load(d)


@pytest.mark.parametrize("change, says", [
    (lambda d: d["filing"][-1].update(then="requests"),
     "selection.yml: filing[6].then: one of none, request, item, item_alone, before"),
    (lambda d: d["params"]["filing"]["needs"]["change"].update(request=["project", "budget"]),
     "selection.yml: params.filing.needs.change.request: parts of a filing: project, playbook, class, outcome, "
     "consent, check, cause"),
    (lambda d: d["params"]["filing"]["needs"].update(track={"request": ["class"]}),
     "selection.yml: params.filing.needs.track: `track` is not one of your playbooks (change, epic, incident, "
     "measurement, rollout)"),
    (lambda d: d["params"]["filing"]["needs"]["epic"].update(items=["class"]),
     "selection.yml: params.filing.needs.epic: a template takes `request`, `item`, `item_alone` and `before`, each a "
     "list of parts"),
])
def test_a_mistake_in_the_rows_or_the_templates_names_the_key(tmp_path, change, says):
    with pytest.raises(policy.PolicyError) as got:
        _own(tmp_path, change)
    assert str(got.value).startswith(says), str(got.value)


def test_a_teams_template_replaces_that_playbooks_whole_and_keeps_the_rest(tmp_path):
    pol_ = _own(tmp_path, lambda d: d["params"].update(filing={"needs": {"change": {"request": ["class"]}}}))
    rows, needs = pol_.filing
    assert needs["change"] == {"request": ["class"]} and needs["epic"]["request"][0] == "project"


def test_a_teams_playbooks_yml_marks_without_serves_still_reads_serves():
    pol_ = policy.load(pack_folder(OWN))
    assert pol_.playbooks.marks["serves"] == "serves" and pol_.playbooks.marks["playbook"] == "playbook"


def test_a_check_a_cloud_parts_row_runs_on_the_scopes_paths_is_never_asked_by_hand_stk_4783(pol):
    """A `cloud.parts` row runs WX-90's own part on every change to renderer:pictures/*: an issue whose scope covers
    them carries that check already, and is asked no `verify_with` for it; a scope a row does not reach still is."""
    pol = dataclasses.replace(pol, box_rows=((("renderer:pictures/*",), ("WX-90",)),))
    assert pol.box_parts("acme/renderer", ["pictures/draw.py"]) == ("WX-90",)
    assert pol.box_parts("acme/renderer", ["docs/notes.md"]) == () and pol.box_parts("acme/api", ["pictures/a"]) == ()
    board = Board([work("WX-1", 1, "a1", block="scope: renderer:pictures/*\nkeys: none", brief_paths=[DRAW]),
                   work("WX-2", 2, "a2", block="scope: renderer:docs/*\nkeys: none", brief_paths=["docs/notes.md"])])
    led = start(pol, board)
    seed(led)
    run(pol, led, board, 10)
    run(pol, led, board, 11)   # a pass with no event of it: its notice is told (STK-5343)
    assert parts(led, "WX-1") == [] and parts(led, "WX-2") == ["check"]
    assert {r for r, _, _ in board.posted} == {"WX-2"}


def test_a_pass_whose_check_a_row_added_parts_to_still_counts_as_its_own_stk_4783(pol):
    """The verdict keeps the issues a row named (`ruled`), so the issue's own pass is read under the same parts."""
    block = "scope: renderer:pictures/*\nkeys: none"
    pol = dataclasses.replace(pol, box_rows=((("renderer:pictures/*",), ("WX-91",)),))
    board = Board([work("WX-1", 1, "a1", block=block, metadata={"verify": "bash tests/box/own.sh"})])
    led = start(pol, board)
    seed(led)
    led.put(Row(id="board:WX-91", kind="request", state="done", opened=T0, updated=T0, closed=T0, outcome="done",
                data={"metadata": {"verify": "bash tests/box/replay.sh"}}))
    ran = minter.parts_of("WX-1", {"verify": "bash tests/box/own.sh"}, led, ("WX-91",))
    key = minter.Want("", "", "a" * 40, "WX-1", "bash tests/box/own.sh", None, "", minter.VERIFY_TIMEOUT,
                      parts=tuple(p for p in ran if p.name != "WX-1")).key
    at = T0 + timedelta(seconds=600)
    led.put(Row(id="box:acme/renderer#11/1", kind="box", state="deleted", opened=T0, updated=at,
                refs=["git:acme/renderer#11", "board:WX-1"],
                data={"issue": "WX-1", "checks": [key], "verdict": {"key": key, "sha": "a" * 40, "passed": True,
                                                                     "ran": "a" * 40, "at": at.isoformat(),
                                                                     "ruled": ["WX-91"]}}))
    run(pol, led, board, 10)
    assert parts(led, "WX-1") == []


def test_a_check_a_pot_prices_is_never_asked_of_another_issue_stk_4854(pol, tmp_path):
    """WX-90's check records replays, a paid run (prices.yml `box_checks`, core.spend `box_pot`): carried through
    `verify_with`, it would run and draw on its pot again at every head of an unrelated change. So an issue whose scope
    covers a path its change touched is asked nothing of it, nor of WX-92's, whose `verify_with` names a part of the same
    record (WX-93's); the same checks with no pot pricing them are asked as before."""
    block = "scope: renderer:pictures/*\nkeys: none"
    record = "bash tools/testbox/replay-record.sh @scan"
    d = tmp_path / f".mandately-{OWN}"
    doc = yaml.safe_load((d / "prices.yml").read_text())
    doc["caps"]["llm-replay"] = {"month": 5, "counts": "approved",
                                 "box_checks": [{"match": "replay-record", "per_run": 0.3}]}
    (d / "prices.yml").write_text(yaml.safe_dump(doc, sort_keys=False))
    paid = policy.load(d)
    for p, asked in ((paid, False), (pol, True)):
        board = Board([work("WX-1", 1, "a1", block=block, brief_paths=[DRAW, "pictures/paint.py"])])
        led = start(p, board)
        seed(led)
        led.put(Row(id="board:WX-90", kind="request", state="done", opened=T0, updated=T0, closed=T0, outcome="done",
                    data={"metadata": {"verify": record}}))
        for k, meta in (("WX-92", {"verify": "bash tests/box/own.sh", "verify_with": "WX-93"}),
                        ("WX-93", {"verify": record})):
            led.put(Row(id=f"board:{k}", kind="request", state="done", opened=T0, updated=T0, closed=T0,
                        outcome="done", data={"metadata": meta}))
        led.put(Row(id="git:acme/renderer#6", kind="land", state="merged", opened=T0, updated=T0,
                    data={"repo": "acme/renderer", "paths": ["pictures/paint.py"], "issue": "WX-92"}))
        led.put(Row(id="box:acme/renderer#6/1", kind="box", state="deleted", opened=mins(1), updated=mins(1),
                    refs=["git:acme/renderer#6", "board:WX-92"], data={"issue": "WX-92"}))
        assert spend.box_pot(record, p) == (("llm-replay", 0.3) if not asked else None)
        run(p, led, board, 10)
        f = intake.filing(led.get("board:WX-1"), p, led)
        if asked:
            assert parts(led, "WX-1") == ["check"] and [c[0] for c in f.checks] == ["WX-90", "WX-92"]
        else:
            assert parts(led, "WX-1") == [] and f.checks == () and f.unasked == ()
            assert not [t for r, t, _ in board.posted if r == "WX-1"]


# --- a scope wider than the work (STK-5242) --------------------------------------------------------------------------
STK_4968 = "scope: mandately:src/*\nscope: mandately:tests/*\nscope: mandately:ui/*\nscope: mandately:docs/*\n" \
           "scope: mandately:pyproject.toml\nkeys: none"
STK_5026 = "scope: mandately:src/*\nscope: mandately:tests/*\nscope: mandately:scripts/*\nscope: mandately:AGENTS.md\n" \
           "scope: mandately:docs/*\nscope: mandately:ceilings.yml\nkeys: none"
STK_5232 = "scope: mandately:tests/*\nscope: mandately:scripts/*\nscope: mandately:src/*\nkeys: none"
ADMIN = "mandately:src/mandately/admin/app/*"


def deputy_rules(tmp_path):
    """The operating team's pack with a deputy for Bo, who may release, and two `never_deputy` rows."""
    rules(tmp_path)
    d = tmp_path / f".mandately-{OWN}"
    people = d / "people.yml"
    people.write_text(people.read_text() + "deputy:\n  " + BO + ": {board: deputy-bo, zone: z, seat: s}\n")
    s = d / "sensitive.yml"
    s.write_text(s.read_text() + f'never_deputy:\n  - "mandately:ui/*"\n  - "{ADMIN}"\n')
    return policy.load(d)


def test_stk_5242_a_scope_line_that_covers_a_path_no_deputy_answers_for_is_named_unless_the_brief_names_one(tmp_path):
    """An ask about work whose consent covers a `never_deputy` path or a power file never goes to a deputy
    (core.deputies `route`), so a scope wider than the work keeps every ask with the person: from 5 to 8 December 2026,
    STK-4968, STK-5026 and STK-5232 were filed with `mandately:src/*` (STK-5232's as the request STK-5242 lists it) for
    work that never touched the admin app. The filing check names each such line with the paths it covers, and a
    person's `release` of it is refused until it is narrowed; a brief whose own `scope:` line names such a path, a
    line inside one (`mandately:ui/*` itself, or a file under it), a narrow line, or a team with no deputy names
    nothing."""
    pol = deputy_rules(tmp_path)
    board = Board([work("WX-1", 1, "a1", block=STK_4968), work("WX-2", 2, "a2", block=STK_5026),
                   work("WX-3", 3, "a3", block=STK_5232),
                   work("WX-4", 4, "a4", block=STK_5026, brief_scope=f"scope: {ADMIN.replace('*', 'page.tsx')}"),
                   work("WX-5", 5, "a5", block="scope: mandately:src/mandately/core/*\nscope: mandately:ui/src/kit/a.tsx"
                                                "\nscope: mandately:ui/*\nkeys: none"),
                   work("WX-6", 6, "a6", block="scope: mandately:.mandately/*\nkeys: none"),
                   ev("issue.comment", 7, "WX-2", "c2", Actor(BO, "Bo"), text="release")])
    led = start(pol, board)
    run(pol, led, board, 10)
    run(pol, led, board, 11)   # a pass with no event of it: its notice is told (STK-5343)
    got = {k: intake.filing(led.get(f"board:{k}"), pol, led) for k in ("WX-1", "WX-2", "WX-3", "WX-4", "WX-5", "WX-6")}
    assert got["WX-1"].wide == got["WX-2"].wide == got["WX-3"].wide == (("mandately:src/*", (ADMIN,)),)
    assert got["WX-6"].wide == (("mandately:.mandately/*", tuple(f".mandately/{f}" for f in deputies.POWER)),)
    assert all("consent" in got[k].missing for k in ("WX-1", "WX-3"))
    assert got["WX-4"].wide == () and got["WX-5"].wide == () and parts(led, "WX-4") == parts(led, "WX-5") == []
    (said,) = [t for t in led.transitions("board:WX-2") if t.rule == "command.release"]
    assert said.verdict == "refuse" and "a `scope:` no wider than its work, where `mandately:src/*` covers a path " \
        "only a person answers for, which its brief names none of" in said.reason
    (text,) = [p[1] for p in board.posted if p[0] == "WX-3" and "no wider" in p[1]]
    assert "- Its `scope:` no wider than its work: `mandately:src/*` covers `mandately:src/mandately/admin/app/*`, " \
        "a path only a person answers for (sensitive.yml `never_deputy`, or the rules' power files). Its brief names " \
        "no path there, so every ask on it goes to the person, never to their deputy. Narrow the line to the folders " \
        "the work changes." in text
    assert intake.wide_text("mandately:src/*", (ADMIN,), "scope: mandately:src/mandately/core/a.py").count(
        "Narrow the line to `mandately:src/mandately/core/a.py`, as its brief names.") == 1
    plain = rules(tmp_path / "plain")                       # no deputy: nothing to keep an ask from
    led = start(plain, board)
    run(plain, led, board, 10)
    assert intake.filing(led.get("board:WX-1"), plain, led).wide == ()
