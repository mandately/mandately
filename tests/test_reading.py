"""STK-2696: reading how a team records a decision. Each reading is switched on in the team's own rules files, so a
team without the keys is judged as before."""
from __future__ import annotations

import re
import shutil
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
import yaml

from conftest import OWN, pack_folder, private_pack
from mandately.cli import report as report_cli
from mandately.core import commands, consent, engine, gate, intake, metrics, policy
from mandately.core.events import Actor, Event
from mandately.core.ledger import SQLiteLedger

PACKS = Path(__file__).resolve().parents[1] / "src" / "mandately" / "packs"
T0 = datetime(2026, 11, 16, 9, 0, tzinfo=timezone.utc)
ANN, DEV, BOT = Actor("ann", "Ann"), Actor("dev", "Dev"), Actor("claude", "Claude", "agent")
PEOPLE = "owner: [ann]\nroles:\n  release: [ann]\n  go: [ann]\n  ship: [ann]\nagents: [claude]\n"


def rules(tmp_path: Path, pack: str = "default", people: str = PEOPLE, **extra) -> policy.PolicySet:
    """A pack with `extra` keys merged into its files: {"classes.yml": {"text": ...}}."""
    d = tmp_path / ".mandately"
    shutil.rmtree(d, ignore_errors=True)
    shutil.copytree(pack_folder(pack), d)
    (d / "people.yml").write_text(people)
    for name, keys in extra.items():
        doc = yaml.safe_load((d / name).read_text()) or {}
        doc.update(keys)
        (d / name).write_text(yaml.safe_dump(doc, sort_keys=False))
    return policy.load(d)


def ev(kind: str, ref: str, actor: Actor = BOT, minutes: int = 0, eid: str = "", **data) -> Event:
    src = "board" if kind.startswith("issue") else "git"
    return Event(src, kind, T0 + timedelta(minutes=minutes), ref, actor, data, id=eid)


# --- 1. a class written in the issue's first line ---------------------------------------------------------------
TEXT = r"\bimpact\s*\(?([A-E])\b"


# classes.yml `text` reads the class: metadata first, then labels, then the first line, else the default: (name,
# impact, labels, line, the class it gives).
IMPACT_OF = (
    ("metadata wins over labels and the first line", "A", ["impact-b"], "Ready to release (impact D).", "A"),
    ("labels win over the first line", None, ["impact-b"], "Ready to release (impact D).", "B"),
    ("an unknown metadata value falls through to the first line", "nope", [], "Ready to release (impact D).", "D"),
    ("no metadata, no labels, no line: the default", None, [], None, "C"),
    ("the first line names the class", None, [], "Ready to release (impact D). Plan below.", "D"),
    ("the first line names the class, with a lead-in",
     None, [], "Released with STK-1615 (impact C: it decides what users see)", "C"),
    ("a bare word", None, [], "impact E", "E"),
    ("no class named: the default", None, [], "high impact work", "C"),
    ("a group that names no class: the default", None, [], "Ready to release (impact Z).", "C"),
)


@pytest.mark.parametrize("name, impact, labels, line, want", IMPACT_OF, ids=[row[0] for row in IMPACT_OF])
def test_metadata_then_labels_then_the_first_line_then_the_default(tmp_path, name, impact, labels, line, want):
    pol = rules(tmp_path, **{"classes.yml": {"text": TEXT}})
    assert pol.impact_of(impact, labels, line) == want


def test_the_private_pack_reads_impact_on_the_first_line(tmp_path):
    pol = rules(tmp_path, OWN)
    assert pol.impact_of(None, [], "Ready to release (impact D).") == "D"
    assert pol.impact_of(None, [], "Released with STK-1615 (impact C: ...)") == "C"
    assert pol.impact_of(None, [], "impact E") == "E"
    assert pol.impact_of(None, [], "high impact work") == pol.default_class


def test_a_board_event_with_a_first_line_classifies_and_reclassifies(tmp_path):
    pol, led = rules(tmp_path, **{"classes.yml": {"text": TEXT}}), SQLiteLedger()
    engine.apply(ev("issue.created", "WX-1", ANN, eid="c", status="todo", first_line="Ready to release (impact C)."),
                 pol, led)
    assert led.get("board:WX-1").impact == "C"
    t = engine.apply(ev("issue.status", "WX-1", BOT, 5, eid="s", to="in_progress",
                        first_line="Ready to release (impact D)."), pol, led)
    assert led.get("board:WX-1").impact == "D" and (t.verdict, t.agrees) == ("proceed", True)


# A classes.yml key given a bad value is named with the key in its message: (name, the key, its bad value, a needle
# the message carries).
WRONG_CLASSES_KEY = (
    ("text: not a regular expression", "text", "([A-E", "is not a regular expression"),
    ("text: 0 groups", "text", r"impact \w", "has 0 groups"),
    ("text: 2 groups", "text", r"(impact) ([A-E])", "has 2 groups"),
    ("text: not text", "text", 7, "written as text"),
    ("released_with_parent: not true or false", "released_with_parent", "yes",
     "`released_with_parent` is true or false"),
)


@pytest.mark.parametrize("name, key, value, needle", WRONG_CLASSES_KEY, ids=[row[0] for row in WRONG_CLASSES_KEY])
def test_a_wrong_classes_key_is_named(tmp_path, name, key, value, needle):
    with pytest.raises(policy.PolicyError) as e:
        rules(tmp_path, **{"classes.yml": {key: value}})
    assert e.value.args[0].startswith(f"classes.yml: `{key}`") and needle in e.value.args[0]


def test_without_text_a_first_line_changes_nothing(tmp_path):
    pol, led = rules(tmp_path), SQLiteLedger()
    assert pol.class_text is None and pol.impact_of(None, [], "impact D") == "C"
    engine.apply(ev("issue.created", "WX-1", ANN, eid="c", status="todo", impact="D"), pol, led)
    engine.apply(ev("issue.status", "WX-1", BOT, 5, eid="s", to="in_progress", first_line="impact A"), pol, led)
    assert led.get("board:WX-1").impact == "D"          # the first line is not read: the class stays


# --- 2. one word for several issues ------------------------------------------------------------------------------
@pytest.mark.parametrize("text,targets,note", [
    ("release STK-2699 STK-2700", ("STK-2699", "STK-2700"), ""),
    ("release STK-2699, STK-2700: both planned", ("STK-2699", "STK-2700"), "both planned"),
    ("**go** WX-1,WX-2 - checked the diff", ("WX-1", "WX-2"), "checked the diff"),
    ("release WX-7.", ("WX-7",), ""),
    ("release WX-7 WX-7", ("WX-7",), ""),
    ("go", (), ""),
    # Multica stores a typed key as a link: the key inside the link is read (STK-2696, 7 releases on 27-29 Sep)
    ("release [STK-144](mention://issue/01a0e23a-205a) [STK-145](mention://issue/01a0e23a-2092)",
     ("STK-144", "STK-145"), ""),
    ("**release** [WX-1](mention://issue/x), WX-2: planned", ("WX-1", "WX-2"), "planned"),
    # the editor's bold or italic around a key or a comma is read through (STK-3317): STK-151's release as stored,
    # 07:36Z 12 November 2026, which decided nothing and said nothing
    ("`release`\u00a0 [STK-3212](mention://issue/01a1ccdf-24c9-7cfb-b276-b74aca818a60)**,** "
     "[STK-3215](mention://issue/01a1ccdf-26d4-7813-b352-52b2a5c97eb7)**,** "
     "[STK-3216](mention://issue/01a1ccdf-2765-7a13-b3cd-de728144f6bb)  "
     "[STK-3219](mention://issue/01a1cced-1a14-7034-a18f-6943cadf372d)",
     ("STK-3212", "STK-3215", "STK-3216", "STK-3219"), ""),
    ("release WX-1*,* WX-2_,_ WX-3", ("WX-1", "WX-2", "WX-3"), ""),
    ("go **WX-1**, _WX-2_ *[WX-3](mention://issue/x)*: checked", ("WX-1", "WX-2", "WX-3"), "checked"),
    ("hold **[WX-1](mention://issue/x), [WX-2](mention://issue/y)**", ("WX-1", "WX-2"), ""),
])
def test_a_word_may_name_the_issues_it_is_for(text, targets, note):
    cmd = commands.parse(text)
    assert cmd is not None and (cmd.targets, cmd.note) == (targets, note)


@pytest.mark.parametrize("text", ["Release notes are in", "Go through the logs", "release STK-12 notes are in",
                                  "release STK-1 and STK-2", "release stk-1", "go STK-1abc", "release STK-1 -x",
                                  "release [the notes](https://example.com)", "go [STK-1](mention://issue/x) now"])
def test_a_sentence_that_names_an_issue_is_still_no_command(text):
    assert commands.parse(text) is None


def test_a_ship_reads_through_the_editors_emphasis_around_its_changes_too():
    cmd = commands.parse("ship **WX-21**, wx/api#23**,** _wx/api@0123456789ab_")
    assert cmd is not None and (cmd.targets, cmd.changes) == (("WX-21",), ("wx/api#23", "wx/api@0123456789ab"))


@pytest.mark.parametrize("text,missed", [
    ("release this once the tests pass", ("release", "this once the tests pass")),
    ("Release notes are in", ("release", "notes are in")),
    ("release STK-12 notes are in", ("release", "notes are in")),
    ("**go** ahead, but `wait` for CI", ("go", "ahead, but `wait` for CI")),
    ("Roll back the migration first", ("rollback", "the migration first")),
    ("appetite for more", ("appetite", "for more")),
    ("appetite", ("appetite", "")),
    ("expedite it today", ("expedite", "it today")),          # a team's own word, as typed
])
def test_a_command_word_that_starts_a_sentence_is_a_near_miss(text, missed):
    assert commands.parse(text, {"expedite": "release"}) is None
    assert commands.near_miss(text, {"expedite": "release"}) == missed


@pytest.mark.parametrize("text", ["release", "go: looks right", "release STK-1, STK-2", "Going to look tomorrow",
                                  "roll the dice", "Thanks, merged", "", "expedite it today"])
def test_a_word_read_or_no_command_word_at_all_is_no_near_miss(text):
    assert commands.near_miss(text) is None


def _two(pol, led):
    for ref in ("WX-1", "WX-2"):
        engine.apply(ev("issue.created", ref, DEV, eid=f"{ref}c", status="todo", impact="C"), pol, led)


def test_a_batch_release_counts_on_each_issue_it_names(tmp_path):
    pol, led = rules(tmp_path), SQLiteLedger()
    _two(pol, led)
    said = ev("issue.comment", "WX-1", ANN, 1, eid="m", text="release WX-2 WX-3: planned")
    t = engine.apply(said, pol, led)
    assert (t.row_id, t.verdict, t.rule) == ("board:WX-1", "proceed", "command.release")
    copy = [x for x in led.transitions("board:WX-2") if x.event == "m#for:WX-2"]
    assert len(copy) == 1 and copy[0].reason == "ann said `release`. (said on WX-1)"
    assert (copy[0].verdict, copy[0].rule, copy[0].actor, copy[0].agrees) == ("proceed", "command.release", "ann",
                                                                              None)
    assert copy[0].from_state == copy[0].to_state == led.get("board:WX-2").state == "todo"
    assert led.get("board:WX-3") is None                     # no row: nothing recorded, nothing made
    start = engine.apply(ev("issue.status", "WX-2", BOT, 5, eid="s", to="in_progress"), pol, led)
    assert (start.verdict, start.agrees) == ("ask", True)
    before = len(list(led.transitions()))
    assert engine.apply(said, pol, led) is None and len(list(led.transitions())) == before


def test_a_batch_release_by_someone_without_the_right_releases_nothing(tmp_path):
    pol, led = rules(tmp_path), SQLiteLedger()
    _two(pol, led)
    engine.apply(ev("issue.comment", "WX-1", DEV, 1, eid="m", text="release WX-2"), pol, led)
    assert [x.verdict for x in led.transitions("board:WX-2") if x.event == "m#for:WX-2"] == ["refuse"]
    start = engine.apply(ev("issue.status", "WX-2", BOT, 5, eid="s", to="in_progress"), pol, led)
    assert (start.verdict, start.agrees) == ("ask", False)


def test_a_word_said_for_others_is_one_touch(tmp_path):
    pol, led = rules(tmp_path), SQLiteLedger()
    _two(pol, led)
    engine.apply(ev("issue.comment", "WX-1", ANN, 1, eid="m", text="release WX-1 WX-2"), pol, led)
    m = metrics.measure(pol, led, T0, T0 + timedelta(days=1))
    v = metrics.verdicts(pol, led, T0, T0 + timedelta(days=1))
    assert (m["person_touches"], m["owner_touches"], m["decisions"]) == (3, 1, 1)   # two filings by dev, one word
    assert v["counts"]["proceed"] == 1
    assert [x.event for x in led.transitions("board:WX-1")] == ["WX-1c", "m"]     # never a copy on its own issue


# --- 3. a release given on the parent ------------------------------------------------------------------------------
def _family(pol, led, chain=(("WX-1", None), ("WX-2", "WX-1"), ("WX-3", "WX-2"))):
    for ref, parent in chain:
        engine.apply(ev("issue.created", ref, DEV, eid=f"{ref}c", status="todo", impact="C",
                        **({"parent": parent} if parent else {})), pol, led)


# A release on the top ancestor releases its whole family (its grandchild included); a later hold on it stands for
# a child the same way: (name, events said on WX-1 after `_family`, the issue started, its own kwargs, the (verdict,
# or None: not read, agrees) wanted, a (child, parent) to check first, or None).
RELEASE_AND_HOLD = (
    ("a release on an ancestor releases the sub-issue",
     [ev("issue.comment", "WX-1", ANN, 1, eid="r", text="release")],
     "WX-3", {"parent": "WX-2"}, ("ask", True), ("WX-3", "WX-2")),
    ("a hold on the parent stands for the sub-issue",
     [ev("issue.comment", "WX-1", ANN, 1, eid="r", text="release"),
      ev("issue.comment", "WX-1", ANN, 2, eid="h", text="hold")],
     "WX-2", {}, (None, False), None),
)


@pytest.mark.parametrize("name, said, ref, kw, want, parent_of",
                         RELEASE_AND_HOLD, ids=[row[0] for row in RELEASE_AND_HOLD])
def test_a_release_on_an_ancestor_releases_its_family_until_a_hold_stands_for_it(tmp_path, name, said, ref, kw, want,
                                                                                 parent_of):
    pol, led = rules(tmp_path, **{"classes.yml": {"released_with_parent": True}}), SQLiteLedger()
    _family(pol, led)
    if parent_of:
        child, parent = parent_of
        assert led.get(f"board:{child}").data["parent"] == parent
    for e in said:
        engine.apply(e, pol, led)
    t = engine.apply(ev("issue.status", ref, BOT, 5, eid="s", to="in_progress", **kw), pol, led)
    assert (t.verdict if want[0] else None, t.agrees) == want


def test_without_the_switch_a_parents_release_is_its_own(tmp_path):
    pol, led = rules(tmp_path), SQLiteLedger()
    assert pol.released_with_parent is False
    _family(pol, led)
    engine.apply(ev("issue.comment", "WX-1", ANN, 1, eid="r", text="release"), pol, led)
    t = engine.apply(ev("issue.status", "WX-3", BOT, 5, eid="s", to="in_progress", parent="WX-2"), pol, led)
    assert (t.verdict, t.agrees) == ("ask", False)


def test_the_lineage_stops_at_a_missing_parent_a_cycle_and_ten_levels(tmp_path):
    pol, led = rules(tmp_path, **{"classes.yml": {"released_with_parent": True}}), SQLiteLedger()
    _family(pol, led, (("WX-1", "WX-9"), ("WX-2", "WX-1")))           # WX-9 was never read
    assert engine.lineage("board:WX-2", "WX-1", led) == ["board:WX-2", "board:WX-1"]
    _family(pol, led, (("WX-5", "WX-6"), ("WX-6", "WX-5")))           # each the other's parent
    assert engine.lineage("board:WX-5", "WX-6", led) == ["board:WX-5", "board:WX-6"]
    deep = [(f"WX-{100 + i}", f"WX-{100 + i - 1}" if i else None) for i in range(13)]
    _family(pol, led, deep)
    engine.apply(ev("issue.comment", "WX-100", ANN, 1, eid="r", text="release"), pol, led)
    assert len(engine.lineage("board:WX-112", "WX-111", led)) == 11  # the row and ten ancestors
    t = engine.apply(ev("issue.status", "WX-112", BOT, 5, eid="s", to="in_progress"), pol, led)
    assert t.agrees is False                                          # WX-100 is twelve levels up
    t = engine.apply(ev("issue.status", "WX-110", BOT, 6, eid="s2", to="in_progress"), pol, led)
    assert t.agrees is True                                           # WX-100 is ten levels up


# --- 4. a word said on an ask issue ------------------------------------------------------------------------------
ASK = {"metadata": {"ledger_kind": "ask"}}


def _asked(pol, led, title="WX-1 ask: api#7 (WX-1) at head 0a1b2c3"):
    engine.apply(ev("issue.created", "WX-1", DEV, eid="w", status="todo", impact="C"), pol, led)
    engine.apply(ev("pr.opened", "acme/api#7", BOT, 1, eid="o", repo="acme/api", number=7, paths=["src/a.py"],
                    issue="WX-1", sha="aaa"), pol, led)
    engine.apply(ev("issue.created", "WX-2", BOT, 2, eid="a", status="todo", title=title, parent="WX-1",
                    metadata={"ledger_kind": "ask"}), pol, led)


def _go_on_the_ask(actor=ANN, text="go", minutes=3, title="WX-1 ask: api#7 (WX-1) at head 0a1b2c3"):
    return ev("issue.comment", "WX-2", actor, minutes, eid="g", text=text, title=title, parent="WX-1",
              metadata={"ledger_kind": "ask"})


def test_a_go_on_an_ask_issue_counts_for_its_parent_and_the_change_it_names(tmp_path):
    pol, led = rules(tmp_path, **{"lifecycle.yml": {"asks": ASK}}), SQLiteLedger()
    _asked(pol, led)
    engine.apply(_go_on_the_ask(), pol, led)
    assert [(x.rule, x.reason) for x in led.transitions("git:acme/api#7") if x.event == "g#for:acme/api#7"] == \
        [("command.go", "ann said `go`. (said on WX-2)")]
    assert [x.verdict for x in led.transitions("board:WX-1") if x.event == "g#for:WX-1"] == ["proceed"]
    t = engine.apply(ev("pr.merged", "acme/api#7", BOT, 5, eid="m", repo="acme/api", number=7, paths=["src/a.py"],
                        issue="WX-1"), pol, led)
    assert (t.verdict, t.agrees) == ("ask", True)


def test_an_ask_title_alone_marks_an_ask_issue(tmp_path):
    pol, led = rules(tmp_path, **{"lifecycle.yml": {"asks": {"title": r"\bask:"}}}), SQLiteLedger()
    _asked(pol, led)
    engine.apply(ev("issue.comment", "WX-2", ANN, 3, eid="g", text="go", title="WX-1 ask: api#7 at head 0a1b2c3",
                    metadata={}), pol, led)
    assert any(x.event == "g#for:acme/api#7" for x in led.transitions("git:acme/api#7"))
    assert pol.is_ask({"title": "Ann's go for WX-1"}) is False


def test_a_refused_word_on_an_ask_issue_is_not_forwarded(tmp_path):
    pol, led = rules(tmp_path, **{"lifecycle.yml": {"asks": ASK}}), SQLiteLedger()
    _asked(pol, led)
    engine.apply(_go_on_the_ask(DEV), pol, led)                       # dev holds no `go`
    assert not any("#for:" in x.event for x in led.transitions())
    t = engine.apply(ev("pr.merged", "acme/api#7", BOT, 5, eid="m", paths=["src/a.py"], issue="WX-1"), pol, led)
    assert (t.verdict, t.agrees) == ("ask", False)


def test_a_change_not_read_yet_is_skipped_and_a_sentence_forwards_nothing(tmp_path):
    pol, led = rules(tmp_path, **{"lifecycle.yml": {"asks": ASK}}), SQLiteLedger()
    _asked(pol, led, title="WX-1 ask: web#9 at head 0a1b2c3")
    engine.apply(_go_on_the_ask(title="WX-1 ask: web#9 at head 0a1b2c3"), pol, led)
    assert led.get("git:acme/web#9") is None and {x.event for x in led.transitions("board:WX-1")} >= {"g#for:WX-1"}
    engine.apply(ev("issue.comment", "WX-2", ANN, 4, eid="s", text="Go through the logs", parent="WX-1",
                    metadata={"ledger_kind": "ask"}), pol, led)
    assert not any(x.event == "s#for:WX-1" for x in led.transitions("board:WX-1"))


def test_without_asks_marks_a_word_on_a_sub_issue_stays_there(tmp_path):
    # without `asks` the default pack's applies (STK-3354): a block that names no mark marks nothing
    pol, led = rules(tmp_path, **{"lifecycle.yml": {"asks": {"metadata": {}}}}), SQLiteLedger()
    assert pol.ask_metadata == {} and pol.ask_title is None
    _asked(pol, led)
    engine.apply(_go_on_the_ask(), pol, led)
    assert not any("#for:" in x.event for x in led.transitions())


def test_the_private_pack_marks_its_ask_issues(tmp_path):
    pol = rules(tmp_path, OWN)
    assert pol.is_ask({"metadata": {"ledger_kind": "ask"}}) and not pol.is_ask({"metadata": {"ledger_kind": "host"}})


@pytest.mark.parametrize("asks,needle", [
    ({"labels": ["ask"]}, "`asks` takes `metadata`, `title`, `reach`, `quiet`, `status`, `extra`"),
    ({"quiet": "release"}, "`asks.quiet`, the old form of `asks.reach`, is a list of rights"),
    ({"metadata": ["ledger_kind"]}, "`asks.metadata` maps"),
    ({"title": "(ask"}, "`asks.title` is not a regular expression"),
])
def test_a_wrong_asks_block_is_named(tmp_path, asks, needle):
    with pytest.raises(policy.PolicyError) as e:
        rules(tmp_path, **{"lifecycle.yml": {"asks": asks}})
    assert e.value.args[0].startswith("lifecycle.yml") and needle in e.value.args[0]


# --- 5. consent stands in for a go ---------------------------------------------------------------------------------
CONSENT = {"classes.yml": {"consent_stands_for_go": True}}


def _released(pol, led, block="scope: api:src/*", ref="WX-1", how="release", **extra):
    engine.apply(ev("issue.created", ref, DEV, eid=f"{ref}c", status="todo", impact="C", consent_block=block, **extra),
                 pol, led)
    if how == "release":
        engine.apply(ev("issue.comment", ref, ANN, 1, eid=f"{ref}r", text="release"), pol, led)
    elif how == "start":
        engine.apply(ev("issue.status", ref, BOT, 1, eid=f"{ref}s", to="in_progress"), pol, led)


def merged(paths, issue="WX-1", minutes=5, repo="acme/api"):
    return ev("pr.merged", f"{repo}#7", BOT, minutes, eid=f"m{minutes}", repo=repo, number=7, paths=paths,
              issue=issue)


# Whether a merged change's paths are inside the consent given at release (or at start): (name, the consent block,
# how it was released, the paths merged, (verdict, agrees), the reason when it is inside, else None).
CONSENT_MERGE = (
    ("inside the consent, released", "scope: api:src/*", "release", ["src/a.py", "src/b/c.py"], ("proceed", True),
     "Inside the consent given at release: 2 path(s)."),
    ("inside the consent, started alone", "scope: api:src/*", "start", ["src/a.py", "src/b/c.py"], ("proceed", True),
     "Inside the consent given at release: 2 path(s)."),
    ("one path outside", "scope: api:src/*", "release", ["src/a.py", "docs/x.md"], ("ask", False), None),
    ("another repository", "scope: web:src/*", "release", ["src/a.py"], ("ask", False), None),
    ("no scope line", "keys: none", "release", ["src/a.py"], ("ask", False), None),
    ("never released", "scope: api:src/*", None, ["src/a.py"], ("ask", False), None),
    ("no paths known", "scope: api:src/*", "release", [], ("ask", False), None),
)


@pytest.mark.parametrize("name, block, how, paths, want, reason", CONSENT_MERGE, ids=[row[0] for row in CONSENT_MERGE])
def test_a_change_inside_the_consent_merges_without_a_go_the_rest_still_asks(tmp_path, name, block, how, paths, want,
                                                                             reason):
    pol, led = rules(tmp_path, **CONSENT), SQLiteLedger()
    _released(pol, led, block, how=how)
    t = engine.apply(merged(paths), pol, led)
    assert (t.verdict, t.agrees) == want
    if reason is not None:
        assert t.rule.startswith("classes.consent_stands_for_go@")
        assert t.reason == reason


# Consent never substitutes for the owner's own go on a sensitive path, and with no `consent_stands_for_go` key a
# release's consent changes no verdict at all: (name, classes.yml extra, the consent block, the paths merged,
# the verdict, what it needs (None: not read), a rule prefix (None: not read)).
CONSENT_EDGES = (
    ("a sensitive path inside the consent still needs the owner", CONSENT, "scope: api:*",
     [".github/workflows/ci.yml"], "ask", "owner", "sensitive.go_paths@"),
    ("without the key, consent changes no verdict", {}, "scope: api:src/*", ["src/a.py"], "ask", None, None),
)


@pytest.mark.parametrize("name, extra, block, paths, verdict, needs, prefix",
                         CONSENT_EDGES, ids=[row[0] for row in CONSENT_EDGES])
def test_consent_never_substitutes_for_the_owners_go_or_without_its_key(tmp_path, name, extra, block, paths, verdict,
                                                                        needs, prefix):
    pol, led = rules(tmp_path, **extra), SQLiteLedger()
    _released(pol, led, block)
    v = engine.decide(merged(paths), pol, led)
    assert v.verdict == verdict
    if needs is not None:
        assert v.needs == needs
    if prefix is not None:
        assert v.rule.startswith(prefix)


def test_a_release_on_the_parent_carries_the_sub_issues_consent(tmp_path):
    pol = rules(tmp_path, **{"classes.yml": {"consent_stands_for_go": True, "released_with_parent": True}})
    led = SQLiteLedger()
    _released(pol, led, None, ref="WX-9")
    _released(pol, led, "scope: api:src/*", how=None, parent="WX-9")
    assert engine.decide(merged(["src/a.py"]), pol, led).verdict == "proceed"
    off = rules(tmp_path, **CONSENT)
    assert engine.decide(merged(["src/a.py"]), off, led).verdict == "ask"     # without the switch: not released


def test_the_merge_check_lets_a_change_inside_the_consent_merge(tmp_path):
    pol, led = rules(tmp_path, **CONSENT), SQLiteLedger()
    _released(pol, led)
    engine.apply(ev("pr.opened", "acme/api#7", BOT, 2, eid="o", repo="acme/api", number=7, paths=["src/a.py"],
                    issue="WX-1", sha="aaa"), pol, led)
    assert gate.merge_check("acme/api#7", ["src/a.py"], pol, led, issue="WX-1").conclusion == "success"
    # classes.yml `consent_scope: held` (the default): a path outside the scope that needs no owner's go is not inside
    # the consent, so it waits for its class's go, and is not failed (STK-3353)
    outside = gate.merge_check("acme/api#7", ["README.md"], pol, led, issue="WX-1")
    assert (outside.conclusion, outside.title) == ("pending", "Waits for a `go`")
    every = rules(tmp_path, **{"classes.yml": {"consent_stands_for_go": True, "consent_scope": "all"}})
    outside = gate.merge_check("acme/api#7", ["README.md"], every, led, issue="WX-1")
    assert outside.conclusion == "failure"
    assert outside.summary.splitlines()[0] == "Outside WX-1's consent: needs `scope: acme/api:README.md`."


def test_pre_approved_is_the_older_name_of_the_consent_heading(tmp_path):
    assert consent.section("Ready (impact C)\n\n## Pre-approved\nscope: api:src/*\n## Plan\nx") == "scope: api:src/*"
    assert consent.section("### **Pre-approved**\n- scope: api:a/*") == "- scope: api:a/*"
    pol, led = rules(tmp_path, **CONSENT), SQLiteLedger()
    _released(pol, led, None)
    engine.apply(ev("issue.comment", "WX-1", ANN, 2, eid="p", text="## Pre-approved\nscope: api:src/*"), pol, led)
    assert engine.decide(merged(["src/a.py"]), pol, led).verdict == "proceed"


# --- 6. a person's own session lands without a go ----------------------------------------------------------------
SESSIONS = ("owner: [ann]\nroles:\n  release: [ann]\n  go: [ann]\n  ship: [ann]\n  session: [ann, bea]\n"
            "agents: [claude]\naliases: {annlogin: ann, bealogin: bea}\n")


def test_the_session_role_loads_and_is_held_only_when_listed(tmp_path):
    pol = rules(tmp_path, people=SESSIONS)
    assert pol.has_role("annlogin", "session") and pol.has_role("bea", "session") and not pol.has_role("dev", "session")
    assert not rules(tmp_path).has_role("ann", "session")            # the owner holds it only when listed


# A session holder's own push or merge lands without a go; a commit that only names one as its author, with no
# pusher the forge names as them, still asks; and a sensitive path still asks even for a session holder, the owner's
# own session included (STK-3406): (name, the policy's `people`, the event, (verdict, agrees), a rule prefix).
SESSION_PUSHES = (
    ("a session holder's push lands without a go", SESSIONS,
     ev("push.main", "acme/api@m1", Actor("bealogin", "bea", "agent"), eid="x", repo="acme/api",
        paths=["docs/a.md"], author="bealogin", author_type="agent", pushed_by="bealogin"),
     ("proceed", True), "people.roles.session@"),
    ("a session holder's merge lands without a go", SESSIONS,
     ev("pr.merged", "acme/api#7", Actor("bealogin", "bea", "agent"), eid="x", repo="acme/api",
        paths=["docs/a.md"], author="bealogin", author_type="agent"),
     ("proceed", True), "people.roles.session@"),
    # anyone who can push writes any author into a commit: only the pusher the forge names lands a push
    ("naming a session holder as its author, with no pusher named, still asks", SESSIONS,
     ev("push.main", "acme/api@m1", Actor("annlogin", "ann", "agent"), eid="x", repo="acme/api",
        paths=["docs/a.md"], author="annlogin", author_type="agent"),
     ("ask", False), "classes."),
    ("naming a session holder as its author, pushed by someone else, still asks", SESSIONS,
     ev("push.main", "acme/api@m1", Actor("annlogin", "ann", "agent"), eid="x", repo="acme/api",
        paths=["docs/a.md"], author="annlogin", author_type="agent", pushed_by="dev"),
     ("ask", False), "classes."),
    # STK-3406: a session pushes under its person's login, so the owner's own session waits for his go there too
    ("the owner's own session, on a sensitive path, still asks", SESSIONS,
     ev("push.main", "acme/api@m1", Actor("annlogin", "ann", "agent"), eid="a", repo="acme/api",
        paths=[".github/workflows/ci.yml"], author="annlogin", author_type="agent", pushed_by="annlogin"),
     ("ask", False), "sensitive.go_paths@"),
    ("another session holder, on a sensitive path, still asks", SESSIONS,
     ev("push.main", "acme/api@m2", Actor("bealogin", "bea"), 1, eid="b", repo="acme/api",
        paths=[".github/workflows/ci.yml"], author="bealogin", author_type="person", pushed_by="bealogin"),
     ("ask", False), "sensitive.go_paths@"),
    ("without a session role, a push still asks", None,
     ev("push.main", "acme/api@m1", ANN, eid="a", repo="acme/api", paths=["docs/a.md"], author="ann",
        author_type="person"),
     ("ask", False), None),
)


@pytest.mark.parametrize("name, people, event, want, prefix", SESSION_PUSHES, ids=[row[0] for row in SESSION_PUSHES])
def test_a_session_holders_push_or_merge_lands_without_a_go_unless_its_not_really_theirs(tmp_path, name, people, event,
                                                                                         want, prefix):
    pol, led = (rules(tmp_path, people=people) if people else rules(tmp_path)), SQLiteLedger()
    t = engine.apply(event, pol, led)
    assert (t.verdict, t.agrees) == want
    if prefix is not None:
        assert t.rule.startswith(prefix)


def test_the_author_a_change_row_learned_counts_at_its_merge(tmp_path):
    pol, led = rules(tmp_path, people=SESSIONS), SQLiteLedger()
    engine.apply(ev("pr.opened", "acme/api#7", BOT, eid="o", repo="acme/api", number=7, paths=["src/a.py"],
                    author="bealogin", author_type="agent", sha="aaa"), pol, led)
    assert engine.decide(ev("pr.merged", "acme/api#7", DEV, 5, paths=["src/a.py"]), pol, led).verdict == "proceed"
    assert gate.merge_check("acme/api#7", ["src/a.py"], pol, led).conclusion == "success"


def test_the_private_pack_has_the_session_role(tmp_path):
    d = tmp_path / "s"
    shutil.copytree(private_pack(), d)
    pol = policy.load(d)
    assert pol.roles["session"] == pol.owner            # the owner's own sessions land their work, CI the only check


# --- 7. how many times, and on how many units -------------------------------------------------------------------
def test_the_report_says_how_many_times_and_on_how_many_units(tmp_path):
    pol, led = rules(tmp_path), SQLiteLedger()
    _two(pol, led)
    # WX-1 starts unreleased, is put on hold and starts again, which disagrees again; a restart without a hold would
    # not: once started, the work reads as released (engine.released)
    for i, (ref, to) in enumerate([("WX-1", "in_progress"), ("WX-1", "todo"), ("WX-1", "in_progress"),
                                   ("WX-2", "in_progress")], 1):
        if i == 2:
            engine.apply(ev("issue.comment", "WX-1", ANN, i, eid="h", text="hold"), pol, led)
        engine.apply(ev("issue.status", ref, BOT, i, eid=f"s{i}", to=to), pol, led)
    v = metrics.verdicts(pol, led, T0, T0 + timedelta(days=1))
    e = v["by_rule"]["classes.C.start"]
    assert (e["disagreed"], e["units"], e["units_by_kind"]) == (3, ["board:WX-1", "board:WX-2"], {"request": 2})
    assert report_cli.times_on(e) == "   3 times on 2 issues"
    assert report_cli.times_on({"disagreed": 1, "units": ["a"], "units_by_kind": {"request": 1, "land": 2}}) == \
        "   1 time on 1 issue and 2 changes"
    assert report_cli.times_on({"disagreed": 2, "units": ["a", "b"]}) == "   2 times on 2 units"   # an older report's shape


# --- 8. a team's own word for a command ---------------------------------------------------------------------------
WORDS = {"lifecycle.yml": {"words": {"expedite": "release"}}}


@pytest.mark.parametrize("text,targets", [
    ("expedite", ()),
    ("**Expedite**", ()),
    ("expedite WX-2 WX-3: urgent", ("WX-2", "WX-3")),
    ("expedite [WX-2](mention://issue/x)", ("WX-2",)),
])
def test_a_teams_own_word_is_the_command_it_stands_for(text, targets):
    cmd = commands.parse(text, {"expedite": "release"})
    assert cmd is not None and (cmd.word, cmd.right, cmd.targets) == ("release", "expedite", targets)
    assert commands.parse(text) is None                       # without the team's words, no command
    # the right of the word's name, which core.policy reads as `release` until people.yml names it (STK-3318)


def test_expedite_releases_in_the_private_pack(tmp_path):
    pol, led = rules(tmp_path, OWN, people=PEOPLE), SQLiteLedger()
    assert pol.words == {"expedite": "release"}
    _two(pol, led)
    t = engine.apply(ev("issue.comment", "WX-1", ANN, 1, eid="m", text="`expedite`"), pol, led)
    assert (t.verdict, t.rule.split("@")[0]) == ("proceed", "command.release")
    start = engine.apply(ev("issue.status", "WX-1", BOT, 5, eid="s", to="in_progress"), pol, led)
    assert (start.verdict, start.agrees) == ("ask", True)
    engine.apply(ev("issue.comment", "WX-1", ANN, 6, eid="b", text="expedite [WX-2](mention://issue/x)"), pol, led)
    start = engine.apply(ev("issue.status", "WX-2", BOT, 9, eid="s2", to="in_progress"), pol, led)
    assert (start.verdict, start.agrees) == ("ask", True)


@pytest.mark.parametrize("words,needle", [
    ({"expedite": "launch"}, "words.expedite: `launch` is not a command"),
    ({"go": "release"}, "words.go: `go` is already one of Mandately's words"),
    ({"Fast track": "release"}, "one word in lower case"),
    (["expedite"], "`words` maps a word of your own to a command"),
])
def test_a_wrong_word_is_named(tmp_path, words, needle):
    with pytest.raises(policy.PolicyError) as e:
        rules(tmp_path, **{"lifecycle.yml": {"words": words}})
    assert e.value.args[0].startswith("lifecycle.yml:") and needle in e.value.args[0]


# --- 9. standing work: the class by who filed it, or by key ------------------------------------------------------
HOST, CONDUCTOR = Actor("host@x.dev", "host"), Actor("multica-agent:c1", "Conductor", "agent")
STANDING = {"classes.yml": {"standing": [
    {"project": "Operations", "title": "^Incident:", "creator": "host@x.dev", "class": "E"},
    {"title": "^Docs: write back learnings", "creator": "multica-agent:c1", "class": "D"},
    {"issue": "WX-9", "class": "E"},
]}}


def _filed(pol, led, ref, by, title, project="Operations", **extra):
    engine.apply(ev("issue.created", ref, by, eid=f"{ref}c", status="todo", title=title, project=project,
                    creator=by.id, **extra), pol, led)
    return engine.apply(ev("issue.status", ref, BOT, 5, eid=f"{ref}s", to="in_progress", title=title,
                           project=project, creator=by.id), pol, led)


def test_standing_work_takes_its_class_only_from_its_creator(tmp_path):
    pol, led = rules(tmp_path, **STANDING), SQLiteLedger()
    start = _filed(pol, led, "WX-1", HOST, "Incident: api 5xx")
    assert led.get("board:WX-1").impact == "E" and (start.verdict, start.agrees) == ("proceed", True)
    start = _filed(pol, led, "WX-2", CONDUCTOR, "Incident: api 5xx")          # another creator: the default
    assert led.get("board:WX-2").impact == "C" and (start.verdict, start.agrees) == ("ask", False)
    start = _filed(pol, led, "WX-3", HOST, "Incident: api 5xx", project="App")   # another project: the default
    assert led.get("board:WX-3").impact == "C" and start.verdict == "ask"
    _filed(pol, led, "WX-4", CONDUCTOR, "Docs: write back learnings from WX-1", project="Anything")
    assert led.get("board:WX-4").impact == "D"


def test_metadata_and_labels_come_before_a_standing_row_and_it_before_the_first_line(tmp_path):
    pol = rules(tmp_path, **{"classes.yml": {**STANDING["classes.yml"], "text": TEXT}})
    kw = {"key": "WX-1", "title": "Incident: x", "project": "Operations", "creator": "host@x.dev"}
    assert pol.impact_of("A", [], "impact D", **kw) == "A"
    assert pol.impact_of(None, ["impact-b"], "impact D", **kw) == "B"
    assert pol.impact_of(None, [], "impact D", **kw) == "E"
    assert pol.impact_of(None, [], "impact D", **{**kw, "creator": "other"}) == "D"


def test_a_standing_row_by_key_classifies_whoever_filed_it(tmp_path):
    pol, led = rules(tmp_path, **STANDING), SQLiteLedger()
    engine.apply(ev("issue.created", "WX-9", ANN, eid="c", status="todo"), pol, led)
    t = engine.apply(ev("issue.status", "WX-9", BOT, 5, eid="s", to="in_progress"), pol, led)
    assert led.get("board:WX-9").impact == "E" and (t.verdict, t.agrees) == ("proceed", True)




def test_a_standing_row_may_carry_its_name_which_no_verdict_reads(tmp_path):
    """Impact classes lists standing work by its name (STK-3121, board 3); the class comes from the row as before."""
    pol = rules(tmp_path, **{"classes.yml": {"standing": [
        {"name": "Incident triage", "project": "Operations", "title": "^Incident:", "class": "E", "creator": "ann"},
        {"name": "The weekly check", "issue": "WX-9", "class": "E"}]}})
    assert pol.impact_of(key="WX-1", title="Incident: x", project="Operations", creator="ann") == "E"
    assert pol.impact_of(key="WX-9") == "E"


# A sub-issue of standing work is released through it, started or not (STK-3387, the control plane's
# `lineage_released`): an `Incident:` triage still `todo` covers what is filed under it.
def _routed(pol, led, *events):
    """Each event as the watch takes it: the engine's verdict, then intake's route (core.intake `record`)."""
    t = None
    for e in events:
        t = engine.apply(e, pol, led)
        intake.record(e, t, pol, led, intake.Result())
    return t


def _under_standing(pol, led, closed: bool = False):
    """WX-9, standing work by its key, left `todo` (or closed first), with a child WX-10 and a grandchild WX-11."""
    _routed(pol, led, ev("issue.created", "WX-9", DEV, eid="c9", status="todo", impact="C"))
    if closed:
        _routed(pol, led, ev("issue.status", "WX-9", DEV, 1, eid="d9", to="done"))
    _routed(pol, led, ev("issue.created", "WX-10", DEV, 2, eid="c10", status="todo", impact="C", parent="WX-9"),
            ev("issue.created", "WX-11", DEV, 3, eid="c11", status="todo", impact="C", parent="WX-10"))


def test_a_standing_ancestor_not_yet_started_releases_its_child_and_grandchild(tmp_path):
    pol = rules(tmp_path, **{"classes.yml": {**STANDING["classes.yml"], "released_with_parent": True}})
    led = SQLiteLedger()
    _under_standing(pol, led)
    assert led.get("board:WX-9").state != pol.start_state and not engine.started("board:WX-9", pol, led)
    assert led.get("board:WX-9").data["route"]["start"] == "standing"
    for ref in ("WX-10", "WX-11"):
        row = led.get(f"board:{ref}")
        assert row.data["route"]["start"] == "parent" and intake.released(row, pol, led)
        assert engine.released(row.id, None, pol, led, own=False)
    t = engine.apply(ev("issue.status", "WX-11", BOT, 5, eid="s", to="in_progress"), pol, led)
    assert (t.verdict, t.agrees) == ("ask", True)


def test_a_sub_issue_routed_release_before_reads_its_standing_ancestor_live(tmp_path):
    pol = rules(tmp_path, **{"classes.yml": {**STANDING["classes.yml"], "released_with_parent": True}})
    led = SQLiteLedger()
    _under_standing(pol, led)
    row = led.get("board:WX-10")
    row.data["route"] = {**row.data["route"], "start": "release"}   # as intake routed it before STK-3387
    led.put(row)
    assert intake.released(led.get("board:WX-10"), pol, led)


def test_a_standing_ancestor_closed_before_the_child_was_filed_releases_nothing(tmp_path):
    pol = rules(tmp_path, **{"classes.yml": {**STANDING["classes.yml"], "released_with_parent": True}})
    led = SQLiteLedger()
    _under_standing(pol, led, closed=True)
    assert led.get("board:WX-9").closed is not None
    for ref in ("WX-10", "WX-11"):
        row = led.get(f"board:{ref}")
        assert row.data["route"]["start"] != "parent" and not intake.released(row, pol, led)


def test_without_the_switch_a_standing_ancestor_releases_nothing_under_it(tmp_path):
    pol, led = rules(tmp_path, **STANDING), SQLiteLedger()
    assert pol.released_with_parent is False
    _under_standing(pol, led)
    for ref in ("WX-10", "WX-11"):
        row = led.get(f"board:{ref}")
        assert row.data["route"]["start"] == "release" and not intake.released(row, pol, led)
    t = engine.apply(ev("issue.status", "WX-10", BOT, 5, eid="s", to="in_progress"), pol, led)
    assert (t.verdict, t.agrees) == ("ask", False)


def test_a_hold_on_a_sub_issue_of_standing_work_still_holds(tmp_path):
    pol = rules(tmp_path, **{"classes.yml": {**STANDING["classes.yml"], "released_with_parent": True}})
    led = SQLiteLedger()
    _under_standing(pol, led)
    _routed(pol, led, ev("issue.comment", "WX-10", ANN, 4, eid="h", text="hold"))
    row = led.get("board:WX-10")
    assert intake.released(row, pol, led)                            # released, and the hold is the caller's to read
    assert engine.held(engine._released_in(row.id, None, pol, led), led) == "ann"
    t = engine.apply(ev("issue.status", "WX-10", BOT, 5, eid="s", to="in_progress"), pol, led)
    assert t.agrees is False


def test_a_right_beyond_the_three_words_may_say_what_it_lets_a_person_do(tmp_path):
    """people.yml `rights` (STK-3121, board 4): one line for each right under `roles` other than release, go and ship."""
    session = PEOPLE.replace("agents:", "  session: [ann]\nagents:")
    rules(tmp_path, people=session + "rights:\n  session: may start a session of their own on the dev box\n")
    for extra, says in [("rights:\n  go: may say go\n", "rights.go: `go` is no right beyond release, go and ship"),
                        ("rights:\n  deploy: may deploy\n", "rights.deploy: `deploy` is no right beyond"),
                        ("rights:\n  session: ''\n", "`rights` maps a right to what it lets a person do"),
                        ("rights: [session]\n", "`rights` maps a right to what it lets a person do")]:
        with pytest.raises(policy.PolicyError, match=re.escape(says)):
            rules(tmp_path, people=session + extra)


@pytest.mark.parametrize("row,needle", [
    ({"project": "Operations", "title": "^Incident:", "class": "E"}, "standing[0].creator: a row without `issue`"),
    ({"name": " ", "issue": "WX-9", "class": "E"}, "standing[0].name: the work's name, as text"),
    ({"creator": "host@x.dev", "class": "E"}, "standing[0].title: a row without `issue`"),
    ({"issue": "WX-9", "class": "Z"}, "standing[0].class: `Z` is not one of the classes"),
    ({"issue": "WX-9", "creator": "host@x.dev", "class": "E"}, "a row by `issue` takes only `class`"),
    ({"issue": "dl 9", "class": "E"}, "standing[0].issue: `dl 9` is not an issue key"),
    ({"title": "([", "creator": "host@x.dev", "class": "E"}, "is not a regular expression"),
    ({"labels": ["x"], "class": "E"}, "standing[0]: `labels` is not a key here"),
])
def test_a_wrong_standing_row_is_named(tmp_path, row, needle):
    with pytest.raises(policy.PolicyError) as e:
        rules(tmp_path, **{"classes.yml": {"standing": [row]}})
    assert e.value.args[0].startswith("classes.yml: standing[0]") and needle in e.value.args[0]
