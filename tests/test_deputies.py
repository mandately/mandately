"""Standing consent and a person's deputy (STK-4843, core.deputies): people.yml's `consent` lines, read and checked as an
issue's block is; a deputy's word counting as its person's within their standing consent and rights, and never for
`ship`, class A, the rules' power files or its own act; the record of each act and the digest; an escape setting it
back; the merge check's side; the seat it never lends; its sign-in; and a team with no `deputy` row as before."""
from __future__ import annotations

import json
from dataclasses import replace
import shutil
from datetime import timedelta
from pathlib import Path

import pytest

from conftest import FakeBoard
from fake_http import T0
from mandately.core import deputies, doctor, engine, gate, notify, policy, workflows
from mandately.core.events import Actor, Event
from mandately.core.ledger import Row, SQLiteLedger

PACK = Path(__file__).resolve().parents[1] / "src" / "mandately" / "packs" / "default"
ANN, BEA = Actor("ann", "Ann"), Actor("bea", "Bea")
DEP = Actor("deputy-ann", "Ann's deputy", "agent")
A = "a" * 40
PEOPLE = """owner: [ann]
roles:
  release: [ann, bea]
  go: [ann, bea]
  ship: [ann]
agents: [claude, doctor]
consent:
  ann:
    - "scope: wx/api:src/*"
    - "keys: none"
    - "spend: 20 EUR a month"
    - "action: run gh run rerun *"
  doctor: ["action: heal box_down on orphan_boxes"]
deputy:
  ann: {board: deputy-ann, zone: deputies, seat: ann-deputy}
"""


HEALS = """commands:
  box_down: {run: "tools/testbox.sh down {name}", object: [orphan_boxes], why: an orphan test box costs money}
heals: {}
"""


def rules(tmp_path: Path, people: str = PEOPLE) -> policy.PolicySet:
    d = tmp_path / ".mandately"
    if not d.exists():
        shutil.copytree(PACK, d)
        (d / "heals.yml").write_text(HEALS)
    (d / "people.yml").write_text(people)
    return policy.load(d)


@pytest.fixture
def pol(tmp_path: Path) -> policy.PolicySet:
    return rules(tmp_path)


def at(minutes: float):
    return T0 + timedelta(minutes=minutes)


def filed(led, key: str, block: str, label: str = "impact-c", by: Actor = BEA, minutes: float = 0) -> None:
    engine.apply(Event("board", "issue.created", at(minutes), key, by,
                       {"status": "todo", "title": "Search", "labels": [label], "consent_block": block,
                        "creator": by.id},
                       id=f"c:{key}"), POL[0], led)


POL: list = []


def said(key: str, text: str, minutes: float, who: Actor = DEP) -> Event:
    return Event("board", "issue.comment", at(minutes), key, who, {"text": text}, id=f"s:{key}:{minutes}")


def counted(e: Event, pol, led) -> Event:
    POL[:] = [pol]
    return deputies.stand_in(e, pol, led)


# --- standing consent -------------------------------------------------------------------------------------------------
def test_standing_consent_is_read_as_a_consent_block_and_an_agents_heal_line_is_the_doctors_grant(pol):
    c = deputies.standing(pol, "ann")
    assert c.scope == (("wx/api", "src/*"),) and c.keys == () and ("spend", "20 EUR a month") in c.other
    assert deputies.standing(pol, "bea") is None
    assert doctor.grant("box_down", "orphan_boxes", pol, "doctor") == "action: heal box_down on orphan_boxes"
    assert ("box_down", "orphan_boxes") not in pol.heal_consents  # STK-4666: it runs as the doctor, never the stack
    assert [d.person for d in pol.deputies] == ["ann"] and deputies.seats(pol) == {"ann-deputy"}


@pytest.mark.parametrize("lines, why", [
    ('ann: ["visual: https://x"]', "consent.ann[0] is a consent line of scope, keys, spend or action"),
    ('ann: ["scope: src/*"]', "names no `<repo>:<path>`"),
    ('ann: ["spend: a lot"]', "names no amount"),
    ('ann: ["action: run *"]', "names no exact object"),
    ('ann: ["action: deploy the api"]', "is no action"),
    ('cy: ["keys: none"]', "`cy` is no one people.yml names"),
    ('doctor: ["action: heal nothing on orphan_boxes"]', "names no command of heals.yml"),
])
def test_a_standing_consent_line_that_does_not_read_names_its_entry(tmp_path, lines, why):
    text = PEOPLE.split("consent:")[0] + f"consent:\n  {lines}\n"
    with pytest.raises(policy.PolicyError) as e:
        rules(tmp_path, text)
    assert why in str(e.value) and str(e.value).startswith("people.yml: consent")


@pytest.mark.parametrize("rows, why", [
    ("claude: {board: d, zone: z, seat: s}", "`claude` is no person people.yml gives a right"),
    ("ann: {board: d, zone: z}", "`deputy` maps a person to their deputy's board account, zone and seat"),
    ("ann: {board: bea, zone: z, seat: s}", "is a person's account"),
    ("ann: {board: d, zone: z, seat: s}\n  bea: {board: d, zone: y, seat: t}", "the same board account"),
])
def test_a_deputy_row_that_does_not_read_names_its_entry(tmp_path, rows, why):
    with pytest.raises(policy.PolicyError, match=why):
        rules(tmp_path, PEOPLE.split("deputy:")[0] + f"deputy:\n  {rows}\n")


def test_within_holds_the_works_consent_to_the_standing_consent():
    from mandately.core import consent
    lines = ("scope: api:src/*", "keys: SENTRY_DSN", "spend: 20 EUR", "action: run make lint")
    mine = consent.parse("\n".join(lines))
    ok, by = deputies.within(mine, consent.parse("scope: api:src/app.py\nkeys: none\nspend: 5 EUR"), lines)
    assert ok and by == "`scope: api:src/*`; `spend: 20 EUR`"
    for block, why in [("scope: api:docs/x.md", "`scope: api:docs/x.md` is outside"),
                       ("scope: api:src/a.py\nkeys: STRIPE_KEY", "`keys: STRIPE_KEY` is outside"),
                       ("scope: api:src/a.py\nspend: 50 EUR", "more than its person's standing consent allows"),
                       ("scope: api:src/a.py\naction: drop the table", "no action its person's standing"),
                       ("keys: none", "binds no path")]:
        ok, said = deputies.within(mine, consent.parse(block), lines)
        assert not ok and why in said, block
    assert deputies.within(None, mine, ()) == (False, "its person has no standing consent (people.yml `consent`)")
    assert deputies.run_line(lines, "make   lint") == "action: run make lint"
    assert deputies.run_line(("action: run gh run rerun * --failed",), "gh run rerun 7 --failed") is not None
    assert deputies.run_line(("action: run gh run rerun *",), "gh run rerun 7 --failed") is None     # one word a `*`
    assert deputies.run_line(lines, "make lint && rm -rf /") is None and deputies.run_line(lines, "a\nb") is None


# --- its words --------------------------------------------------------------------------------------------------------
def test_a_deputys_release_inside_its_persons_standing_consent_counts_as_theirs_and_is_on_the_ledger(pol):
    led = SQLiteLedger()
    POL[:] = [pol]
    filed(led, "WX-1", "scope: wx/api:src/search.py\nkeys: none")
    e = counted(said("WX-1", "release", 5), pol, led)
    assert e.actor == Actor("ann", "ann", "person") and e.data["deputy"] == "deputy-ann"
    t = engine.apply(e, pol, led)
    assert t.rule.startswith("command.release") and t.verdict == "proceed" and t.data["deputy"] == "deputy-ann"
    assert t.data["allowed_by"] == "`scope: wx/api:src/*`" and engine.released("board:WX-1", None, pol, led)
    act = led.get("deputy:s:WX-1:5")
    assert (act.state, act.data["word"], act.data["by"], act.data["answered_by"]) == (
        "counted", "release", "`scope: wx/api:src/*`", "deputy")
    assert [x.reason for x in led.transitions(act.id)] == [
        "deputy-ann said `release` on WX-1 for ann: counted as ann's word, allowed by `scope: wx/api:src/*`."]


@pytest.mark.parametrize("block, label, text, why", [
    ("scope: wx/api:src/a.py", "impact-c", "ship", "`ship` is always a person's"),
    ("scope: wx/api:src/a.py", "impact-a", "release", "class A, the highest, whose acts are always a person's"),
    ("scope: wx/api:.mandately/people.yml", "impact-c", "release", "names .mandately/people.yml"),
    ("scope: wx/api:docs/a.md", "impact-c", "release", "`scope: wx/api:docs/a.md` is outside its person's standing"),
    ("scope: wx/api:src/a.py\nkeys: STRIPE_SECRET_KEY", "impact-c", "go", "`keys: STRIPE_SECRET_KEY` is outside"),
    ("scope: wx/api:src/a.py", "impact-c", "release WX-9", "said for other issues"),
    ("scope: wx/api:src/a.py", "impact-c", "class E", "`class` is always a person's"),
    ("scope: wx/api:src/a.py", "impact-c", "widen", "`widen` is always a person's"),
    ("scope: wx/api:src/a.py", "impact-c", "appetite 5", "`appetite` is always a person's"),
    ("scope: wx/api:src/a.py", "impact-c", "rollback", "`ship` is always a person's"),
])
def test_a_deputys_word_never_counts_for_ship_class_a_the_power_files_or_outside_standing_consent(pol, block, label,
                                                                                                  text, why):
    led = SQLiteLedger()
    POL[:] = [pol]
    filed(led, "WX-1", block, label)
    e = counted(said("WX-1", text, 5), pol, led)
    assert e.actor == DEP and "deputy" not in e.data            # its own word: it counts for nothing
    act = led.get("deputy:s:WX-1:5")
    assert act.state == "refused" and why in act.data["why"]
    t = engine.apply(e, pol, led)
    assert not engine.released("board:WX-1", None, pol, led) and (t is None or t.verdict != "proceed" or
                                                                    not t.rule.startswith("command.release"))


def test_a_deputys_word_never_answers_an_ask_about_spend_past_a_cap_or_widens_consent(pol):
    from mandately.core import asks
    led = SQLiteLedger()
    POL[:] = [pol]
    filed(led, "WX-1", "scope: wx/api:src/a.py")
    counted(said("WX-1", "keys +STRIPE_SECRET_KEY", 3), pol, led)
    assert led.get("deputy:s:WX-1:3") is None                   # no word: a bounds reply is said on a consent ask
    ask = asks.Ask(ref="WX-1", needs="owner", who=["ann"], what="WX-1 spent past its cap", why="a cap",
                   options=[("hold", "it waits"), ("go", "it goes on")], recommended="hold", if_no_answer="it goes on.",
                   on_issue=True)
    asks.opened(ask, Event("board", "spend", at(4), "WX-1", asks.ASKER, id="sp1"), "prices.yml: caps.claude@1",
                None, at(4), led)
    assert counted(said("WX-1", "go", 5), pol, led).actor == DEP
    assert led.get("deputy:s:WX-1:5").data["why"].startswith("an ask about spend past a cap is open on it")


def test_a_deputy_never_approves_its_own_act_and_its_person_must_hold_the_right(tmp_path, pol):
    led = SQLiteLedger()
    POL[:] = [pol]
    filed(led, "WX-2", "scope: wx/api:src/a.py", by=DEP)          # work its deputy filed
    counted(said("WX-2", "release", 5), pol, led)
    assert led.get("deputy:s:WX-2:5").data["why"] == "it is its own act, which it never approves"
    bea = rules(tmp_path / "b", PEOPLE.replace("release: [ann, bea]", "release: [bea]").replace("owner: [ann]",
                                                                                                "owner: [cy]")
                .replace("ship: [ann]", "ship: [cy]"))
    led = SQLiteLedger()
    POL[:] = [bea]
    filed(led, "WX-3", "scope: wx/api:src/a.py")
    counted(said("WX-3", "release", 5), bea, led)
    assert led.get("deputy:s:WX-3:5").data["why"] == "ann does not hold `release`"


def a_step_of_anns(led, pol, request: str = "WX-1", command: str | None = "gh run rerun 7", by: Actor = BEA) -> None:
    POL[:] = [pol]
    engine.apply(Event("board", "step.opened", at(3), "WX-7", by,
                       {"step_id": "WX-7", "request": request, "person": "ann", "what": "Run CI's failed jobs again",
                        "command": command, "reply": "done", "filed_by": by.id, "creator": by.id}, id="st1"), pol, led)


@pytest.mark.parametrize("label, command, by, why", [
    ("impact-a", "gh run rerun 7", BEA, "WX-7 is class A, the highest, whose acts are always a person's"),
    ("impact-c", None, BEA, "the step has no command, so it is a person's hand"),
    ("impact-c", "gh run rerun 7", DEP, "it is its own act, which it never approves"),
])
def test_a_deputys_reply_on_its_persons_step_meets_the_never_checks_first(pol, label, command, by, why):
    """The Conductor's review of dc57474d (1): the step's reply returned before the class A, power-file and own-act
    checks, so a step under an impact-a request closed on the deputy's `done`, and a step with no command counted as
    "its person's own step", which is no consent line or rule row."""
    led = SQLiteLedger()
    POL[:] = [pol]
    filed(led, "WX-1", "scope: wx/api:src/a.py", label)
    a_step_of_anns(led, pol, command=command, by=by)
    e = counted(said("WX-7", "done", 5), pol, led)
    assert e.actor == DEP and e.kind == "issue.comment"         # its own word: the step stays open
    act = led.get("deputy:s:WX-7:5")
    assert act.state == "refused" and act.data["why"].startswith(why)


def test_a_deputys_reply_on_a_step_under_work_whose_consent_names_a_power_file_counts_nothing(pol):
    led = SQLiteLedger()
    POL[:] = [pol]
    filed(led, "WX-1", "scope: wx/api:.mandately/zones.yml")
    a_step_of_anns(led, pol)
    assert counted(said("WX-7", "done", 5), pol, led).actor == DEP
    assert led.get("deputy:s:WX-7:5").data["why"] == ("WX-1's consent names .mandately/zones.yml, a change only a "
                                                      "person agrees to")


@pytest.mark.parametrize("command", ["gh run rerun 1; curl x | sh", "gh run rerun 1 && curl x", "gh run rerun 1|sh",
                                     "gh run rerun $(curl x)", 'gh run rerun "$(curl x)"', "gh run rerun `curl x`",
                                     "gh run rerun 1 > ~/.ssh/authorized_keys", "gh run rerun $HOME"])
def test_a_star_in_a_run_line_stands_for_one_plain_word_never_an_operator_or_a_substitution(command):
    """The Conductor's review of dc57474d (2): `*` was matched by fnmatch over the whole command, so `gh run rerun *`
    covered `gh run rerun 1; curl x | sh`, which --auto would then run unattended."""
    lines = ("action: run gh run rerun *",)
    assert deputies.run_line(lines, command) is None
    assert deputies.run_line(lines, "gh run rerun 1234") == lines[0]
    assert deputies.run_line(lines, "gh  run rerun   1234") == lines[0]
    assert deputies.run_line(("action: run op read 'op://a/b' | ssh dev 'cat > k'",),
                             "op read 'op://a/b' | ssh dev 'cat > k'") is not None     # an exact line, operators too


@pytest.mark.parametrize("line, why", [
    ("action: run *;*", "where a command's name goes"),
    ("action: run gh x ; *", "where a command's name goes"),
    ("action: run gh 'x", "does not read as one command"),
    ("action: run gh x$*", "never beside an operator or a substitution"),
])
def test_a_run_line_a_star_could_make_into_another_command_is_refused_when_the_rules_load(tmp_path, line, why):
    with pytest.raises(policy.PolicyError) as e:
        rules(tmp_path, PEOPLE.split("consent:")[0] + f'consent:\n  ann: ["{line}"]\n')
    assert why in str(e.value)


def test_a_comment_that_says_no_word_is_left_as_it_is_and_records_nothing(pol):
    led = SQLiteLedger()
    POL[:] = [pol]
    filed(led, "WX-1", "scope: wx/api:src/a.py")
    e = said("WX-1", "Looked at it; the frames read well.", 5)
    assert counted(e, pol, led) is e and list(led.rows(kind="deputy")) == []


def test_with_no_deputy_row_nothing_changes(tmp_path):
    plain = rules(tmp_path, PEOPLE.split("consent:")[0])
    led = SQLiteLedger()
    POL[:] = [plain]
    filed(led, "WX-1", "scope: wx/api:src/a.py")
    e = said("WX-1", "release", 5)
    assert plain.deputies == () and plain.standing_consent == {}
    assert deputies.stand_in(e, plain, led) is e and deputies.escaped(said("WX-1", "hold", 6, ANN), plain, led) == []
    assert deputies.routed(plain, led, "ann", "release") is None and deputies.seats(plain) == set()
    assert gate.deputy_may([".mandately/people.yml"], [], DEP, plain) is True


# --- the escape -------------------------------------------------------------------------------------------------------
def test_a_persons_hold_after_a_deputys_counted_word_sets_the_deputy_back_until_its_row_changes(tmp_path, pol):
    led = SQLiteLedger()
    POL[:] = [pol]
    filed(led, "WX-1", "scope: wx/api:src/a.py")
    engine.apply(counted(said("WX-1", "release", 5), pol, led), pol, led)
    hold = said("WX-1", "hold", 9, ANN)
    engine.apply(hold, pol, led)
    assert deputies.escaped(hold, pol, led) == ["ann"]
    back = json.loads(led.marks(deputies.BACK)["deputy:back:ann"])
    assert back["why"] == "ann's `hold` on WX-1" and back["act"] == "deputy:s:WX-1:5"
    filed(led, "WX-4", "scope: wx/api:src/b.py", minutes=10)
    assert counted(said("WX-4", "release", 12), pol, led).actor == DEP
    assert led.get("deputy:s:WX-4:12").data["why"].startswith("its deputy was set back to ann after an escape on WX-1")
    assert deputies.routed(pol, led, "ann", "release") is None
    moved = rules(tmp_path / "m", PEOPLE.replace("seat: ann-deputy", "seat: ann-deputy-2"))     # its row changed
    POL[:] = [moved]
    assert counted(said("WX-4", "release", 14), moved, led).actor.id == "ann"


def test_a_revert_or_a_persons_changes_is_an_escape_and_the_deputys_own_hold_is_none(pol):
    led = SQLiteLedger()
    POL[:] = [pol]
    filed(led, "WX-1", "scope: wx/api:src/a.py")
    engine.apply(counted(said("WX-1", "release", 5), pol, led), pol, led)
    own = counted(said("WX-1", "hold", 6), pol, led)              # the deputy's own hold sends nothing back
    assert own.actor.id == "ann" and deputies.escaped(own, pol, led) == []
    led.put(Row("git:wx/api#7", "land", "merged", at(1), at(7), data={"issue": "WX-1"}))
    revert = Event("git", "change.reverted", at(8), "wx/api#7", BEA, {}, id="r:7")
    assert deputies.escaped(revert, pol, led) == ["ann"]
    assert json.loads(led.marks(deputies.BACK)["deputy:back:ann"])["why"] == "the revert of wx/api#7"


# --- the merge check --------------------------------------------------------------------------------------------------
def test_a_deputys_go_passes_nothing_on_the_power_files_an_uncleared_workflow_or_its_own_change(pol):
    assert gate.deputy_may(["src/a.py"], [], ANN, pol) is True
    assert gate.deputy_may(["src/a.py", ".mandately/people.yml"], [], ANN, pol) is False
    assert gate.deputy_may([".github/workflows/ci.yml"], workflows.check([], [".github/workflows/ci.yml"]), ANN,
                           pol) is False                          # its diff could not be read: never cleared
    clear = [workflows.Read(".github/workflows/ci.yml", True, "it adds no secret, trigger or permission")]
    assert gate.deputy_may([".github/workflows/ci.yml"], clear, ANN, pol) is True
    assert gate.deputy_may(["src/a.py"], [], DEP, pol) == "deputy-ann"       # its own change: its go is passed by


@pytest.mark.parametrize("path", [".mandately/zones.yml", ".mandately/routing.yml", ".mandately/keys.yml",
                                  "api/.mandately/keys.yml"])
def test_a_deputys_go_never_passes_the_files_that_set_its_own_reach(pol, path):
    """The Conductor's review of dc57474d (7): zones.yml, routing.yml and keys.yml set a deputy's zone, seat and
    credential names, and its go passed them."""
    assert gate.deputy_may(["src/a.py", path], [], ANN, pol) is False


def test_a_team_marks_further_paths_no_deputys_go_passes_in_sensitive_yml(tmp_path):
    """The Conductor's review of dc57474d (8): a team's own paths (its limits, its sign-in code) are a sensitive.yml
    row, `never_deputy`, never a path in code. Its work's consent naming one keeps the deputy's word from counting."""
    pol = rules(tmp_path)
    assert pol.never_deputy == [] and gate.deputy_may(["ceilings.yml"], [], ANN, pol) is True
    s = tmp_path / ".mandately" / "sensitive.yml"
    s.write_text(s.read_text() + 'never_deputy:\n  - "ceilings.yml"\n  - "api:app/auth/*"\n')
    pol = policy.load(tmp_path / ".mandately")
    assert pol.never_deputy == ["ceilings.yml", "api:app/auth/*"]
    assert gate.deputy_may(["ceilings.yml"], [], ANN, pol) is False
    assert gate.deputy_may(["app/auth/login.py"], [], ANN, pol, "wexby/api") is False
    assert gate.deputy_may(["app/auth/login.py"], [], ANN, pol, "wexby/web") is True
    led = SQLiteLedger()
    POL[:] = [pol]
    filed(led, "WX-1", "scope: api:app/*")
    counted(said("WX-1", "release", 5), pol, led)
    assert led.get("deputy:s:WX-1:5").data["why"] == "WX-1's consent names app/*, a change only a person agrees to"
    s.write_text(s.read_text() + '  - "app:x y"\n')
    with pytest.raises(policy.PolicyError, match="never_deputy"):
        policy.load(tmp_path / ".mandately")


def test_a_deputys_go_counts_at_the_merge_and_its_own_change_waits_for_a_person(pol):
    led = SQLiteLedger()
    POL[:] = [pol]
    filed(led, "WX-1", "scope: wx/api:src/*\nkeys: none")
    engine.apply(said("WX-1", "release", 1, ANN), pol, led)
    led.put(Row("git:wx/api#21", "land", "open", at(2), at(2), data={"repo": "wx/api", "issue": "WX-1",
                                                                       "head_sha": A}))
    engine.apply(counted(said("WX-1", "go", 5), pol, led), pol, led)
    check = gate.merge_check("wx/api#21", ["src/a.py"], pol, led, "WX-1", BEA, sha=A, files=[])
    assert check.conclusion == "success" and check.title == "Go from ann"
    check = gate.merge_check("wx/api#21", ["src/a.py"], pol, led, "WX-1", DEP, sha=A, files=[])
    assert check.conclusion == "pending"                          # the deputy opened it: its own go does not pass it


def test_a_change_a_deputy_opened_is_held_to_its_persons_standing_consent_too(pol):
    led = SQLiteLedger()
    POL[:] = [pol]
    filed(led, "WX-1", "scope: wx/api:*\nkeys: none")
    check = gate.merge_check("wx/api#21", ["docs/a.md"], pol, led, "WX-1", DEP, sha=A, files=[])
    assert check.conclusion == "failure" and check.title == "Outside standing consent"
    assert check.summary == ("deputy-ann opened it for ann, and `docs/a.md` is outside ann's standing consent "
                             "(people.yml `consent`). A person agrees to a wider line in people.yml.")
    files = [{"path": "src/a.py", "status": "modified", "patch": "@@ -1 +1 @@\n+k = os.environ['STRIPE_SECRET_KEY']"}]
    filed(led, "WX-5", "scope: wx/api:*")                       # its issue binds no keys: its standing consent does
    check = gate.merge_check("wx/api#21", ["src/a.py"], pol, led, "WX-5", DEP, sha=A, files=files)
    assert check.title == "Outside standing consent" and "`STRIPE_SECRET_KEY`" in check.summary


# --- routing, seats, sign-in and the digest ----------------------------------------------------------------------------
class People(FakeBoard):
    def people(self):
        return [ANN, BEA, Actor("deputy-ann", "Ann's deputy", "agent")]


def test_an_ask_for_ann_goes_to_her_deputy_where_its_answer_can_count_and_never_for_ship(pol):
    led = SQLiteLedger()
    POL[:] = [pol]
    filed(led, "WX-1", "scope: wx/api:src/a.py")
    filed(led, "WX-2", "scope: wx/api:docs/a.md")
    d = deputies.routed(pol, led, "ann", "release", "C", "WX-1")
    assert d is not None and deputies.board_ids(People(), pol, d) == ["deputy-ann"]
    assert deputies.routed(pol, led, "ann", "ship", "C", "WX-1") is None
    assert deputies.routed(pol, led, "ann", "release", "A", "WX-1") is None
    assert deputies.routed(pol, led, "ann", "release", "C", "WX-2") is None     # outside her standing consent
    assert deputies.routed(pol, led, "bea", "release", "C", "WX-1") is None


def test_a_deputy_signs_in_as_its_person_with_read_rights_alone(pol):
    from mandately.cli import signin
    p = signin.rights_of(pol, "deputy-ann", "Ann's deputy")
    assert (p.id, p.deputy, p.read_only, p.rights) == ("ann", "deputy-ann", True, ())
    assert p.json()["deputy"] == "deputy-ann" and p.name == "Ann's deputy for ann"
    assert signin.rights_of(pol, "ann").owner


def test_the_digest_lists_each_deputy_act_a_sampled_one_in_full_and_each_escape(pol):
    led = SQLiteLedger()
    POL[:] = [pol]
    filed(led, "WX-1", "scope: wx/api:src/a.py")
    ids = [n for n in range(5, 200) if deputies.sampled(f"s:WX-1:{n}")][:1] + \
        [n for n in range(5, 200) if not deputies.sampled(f"s:WX-1:{n}")][:1]
    for n in ids:
        counted(said("WX-1", "release", n), pol, led)
    counted(said("WX-1", "ship", 300), pol, led)
    lines = deputies.digest_lines(led, at(0), at(400))
    assert lines[0] == "ann's deputy acted 3 times, 2 counted:"
    assert sum("In full: deputy-ann said \"release\"" in x for x in lines) == 1
    assert lines[-1] == "- WX-1: `ship`, refused: `ship` is always a person's."
    when = notify.digest_time(pol, at(400) + timedelta(hours=1))     # the digest reads the day before its time
    led2 = SQLiteLedger()
    POL[:] = [pol]
    filed(led2, "WX-1", "scope: wx/api:src/a.py")
    counted(Event("board", "issue.comment", when - timedelta(hours=1), "WX-1", DEP, {"text": "release"}, id="x:1"),
            pol, led2)
    key, text = notify.digest(pol, led2, when)
    assert key.startswith("finding.digest:") and "What the deputies did for their people" in text
    assert "- WX-1: `release`, counted under `scope: wx/api:src/*`." in text


# --- the done-when, through the watch's pass ---------------------------------------------------------------------------
class Stack(FakeBoard):
    """A board whose events the watch reads, with Ann, Bea, an agent and Ann's deputy on it; it posts nothing."""
    writes = False

    def __init__(self, events: list[Event]) -> None:
        self.said = events

    def events(self, since, until=None):
        return [e for e in self.said if since <= e.at < until]

    def people(self):
        return [ANN, BEA, Actor("claude", "Claude", "agent"), DEP]


def test_a_deputy_answers_an_agents_ask_and_runs_a_step_each_on_the_ledger_with_its_consent_line(pol):
    """The brief's done-when, on the pass: an agent's `decide` ask to Ann on WX-1 is answered by her deputy, and her step
    WX-7, run by the deputy's runner in `--auto`, is closed by its reply; each counts as Ann's, and the deputy's rows name
    the standing consent line that allowed it."""
    from mandately.core import asks, watch
    from mandately.runner import person
    claude = Actor("claude", "Claude", "agent")
    ask = asks.Ask(ref="WX-1", needs="decide", who=[], what="Keep the old search page?", why="Only a person decides.",
                   options=[("keep", "it stays"), ("drop", "it goes")], recommended="keep", if_no_answer="it waits.",
                   tool=True).text()
    step = {"step_id": "WX-7", "request": "WX-1", "person": "ann", "what": "Run CI's failed jobs again",
            "command": "gh run rerun 7", "reply": "done", "filed_by": "claude"}
    runner_said: list[str] = []

    class Deputy(FakeBoard):
        capabilities = frozenset()

        def open_steps(self, who, closed=()):
            return [{**step, "ref": "WX-7", "filed_at": at(3), "edited_by": None, "edited_at": None,
                     "expected": None}] if who == "ann" else []

        def comment(self, ref, text, mention=()):
            runner_said.append(text)
            return "c"
    out = person.drain(Deputy(), pol, "ann", ask=None, say=lambda _s: None, run=lambda c: (0, "ok"), auto=True,
                       for_person="ann")
    assert [o.result for o in out] == ["ok"] and "under the standing consent line `action: run gh run rerun *`" in \
        runner_said[0]
    events = [Event("board", "issue.created", at(0), "WX-1", BEA, {"status": "todo", "title": "Search",
                                                                     "labels": ["impact-c"], "creator": "bea",
                                                                     "consent_block": "scope: wx/api:src/a.py"},
                    id="c1"),
              said("WX-1", "release", 1, ANN),
              Event("board", "issue.comment", at(2), "WX-1", claude, {"text": ask}, id="a1"),
              Event("board", "step.opened", at(3), "WX-7", claude, step, id="st1"),
              said("WX-1", "keep", 5),
              Event("board", "issue.comment", at(6), "WX-7", DEP, {"text": runner_said[0]}, id="r1")]
    led = SQLiteLedger()
    watch.run_once(pol, led, Stack(events), start=at(-1), now=at(10))
    (answered,) = [r for r in led.rows(kind="ask")]
    assert answered.closed is not None
    assert led.get("board:WX-7").closed is not None
    acts = {r.data["ref"]: (r.state, r.data["word"], r.data["by"]) for r in led.rows(kind="deputy")}
    assert acts == {"WX-1": ("counted", "keep", "`scope: wx/api:src/*`"),
                    "WX-7": ("counted", "ok", "`action: run gh run rerun *`")}
    closed = [t for t in led.transitions("board:WX-7") if t.event == "r1"]
    assert closed and closed[0].actor == "ann" and closed[0].data["deputy"] == "deputy-ann"


def test_a_deputys_changes_on_a_look_counts_as_its_persons_word(pol):
    """STK-4844: a look offers `changes: <what to fix>`; the deputy reads the look kit (`mand look`) and answers
    `changes: ...` as its person would, and it counts as Ann's, with her words kept on the ask."""
    from mandately.core import asks, watch
    claude = Actor("claude", "Claude", "agent")
    look = asks.Ask(ref="WX-1", needs="test", who=[], what="Look at the search page at abc1234?", why="A person looks.",
                    options=[("ok", "it merges"), ("changes: <what to fix>", "it goes back")], recommended="ok",
                    if_no_answer="it waits.", tool=True).text()
    events = [Event("board", "issue.created", at(0), "WX-1", BEA, {"status": "todo", "title": "Search",
                                                                     "labels": ["impact-c"], "creator": "bea",
                                                                     "consent_block": "scope: wx/api:src/a.py"},
                    id="c1"),
              said("WX-1", "release", 1, ANN),
              Event("board", "issue.comment", at(2), "WX-1", claude, {"text": look}, id="a1"),
              said("WX-1", "changes: the results overlap the field at 390 px", 5)]
    led = SQLiteLedger()
    watch.run_once(pol, led, Stack(events), start=at(-1), now=at(10))
    (answered,) = led.rows(kind="ask")
    assert (answered.state, answered.data["by"], answered.data["took"], answered.data["word"]) == (
        "answered", "ann", "changes: <what to fix>", "changes: the results overlap the field at 390 px")
    (act,) = led.rows(kind="deputy")
    assert (act.state, act.data["word"]) == ("counted", "changes: <what to fix>")


# --- a release decision kept on the page reaches the deputy (lifecycle.yml `asks.reach`, the fact `deputy`) --------
REACH_ROW = "  reach:\n    - {when: [], then: inbox, why: every ask reaches its person}\n"
REACH = """  reach:
    - {when: [deputy], then: inbox, why: its deputy answers it}
    - {when: [needs_release], then: page, why: a release decision waits on the stack}
    - {when: [], then: inbox, why: every other ask}
"""


def reaching(tmp_path: Path, people: str = PEOPLE) -> policy.PolicySet:
    """The deputy's rules with the operating team's shape of `asks.reach`: the deputy's row above the release row."""
    rules(tmp_path, people)
    life = tmp_path / ".mandately" / "lifecycle.yml"
    assert REACH_ROW in life.read_text(), "the default pack posts every ask with one row"
    life.write_text(life.read_text().replace(REACH_ROW, REACH))
    return policy.load(tmp_path / ".mandately")


def release_ask(ref: str, **more):
    from mandately.core import asks
    return asks.Ask(ref=ref, needs="release", who=["ann", "bea"], what=f"{ref} waits for a `release`.", why="(rule)",
                    options=[("release", "it starts"), ("hold", "it waits")], recommended="release",
                    if_no_answer="it waits.", **more)


def test_the_fact_deputy_holds_where_the_deputys_answer_can_count_and_nowhere_else(tmp_path):
    from mandately.core import asks
    pol = reaching(tmp_path)
    led = SQLiteLedger()
    POL[:] = [pol]
    filed(led, "WX-1", "scope: wx/api:src/a.py")                    # inside Ann's standing consent
    filed(led, "WX-2", "scope: wx/api:docs/a.md")                   # outside it
    filed(led, "WX-3", "scope: wx/api:src/b.py", label="impact-a")  # class A: always a person's
    assert asks.reach(pol, release_ask("WX-1"), led) == ("inbox", pol.ask_reach[0])
    for key in ("WX-2", "WX-3"):
        assert asks.reach(pol, release_ask(key), led)[0] == "page", key
    assert asks.reach(pol, release_ask("WX-1", on_issue=True), led)[0] == "page"     # a budget's, a stay's, a key's
    assert asks.reach(pol, release_ask("WX-1", to_role="Conductor"), led)[0] == "page"
    assert asks.reach(pol, replace(release_ask("WX-1"), needs="ship"), led)[0] == "inbox"   # the catch-all, not hers
    assert asks.facts(pol, replace(release_ask("WX-1"), needs="ship"), led, ["deputy"])["deputy"] is False
    d = deputies.of_person(pol, "ann")
    led.set_mark(deputies.BACK + "ann", json.dumps({"at": at(5).isoformat(), "ref": "WX-9", "why": "x",
                                                    "row": d.text()}))
    assert asks.reach(pol, release_ask("WX-1"), led)[0] == "page"   # set back after an escape: it waits on the stack
    wide = reaching(tmp_path / "wide", PEOPLE.replace('"scope: wx/api:src/*"', '"scope: wx/api:*"'))
    led2 = SQLiteLedger()
    POL[:] = [wide]
    filed(led2, "WX-4", "scope: wx/api:.mandately/people.yml")      # inside, but it names a power file
    filed(led2, "WX-5", "scope: wx/api:src/a.py")
    assert [asks.reach(wide, release_ask(k), led2)[0] for k in ("WX-4", "WX-5")] == ["page", "inbox"]


def test_a_team_with_no_deputy_row_keeps_its_release_decisions_on_the_page(tmp_path):
    from mandately.core import asks
    pol = reaching(tmp_path, PEOPLE.split("deputy:")[0])
    led = SQLiteLedger()
    POL[:] = [pol]
    filed(led, "WX-1", "scope: wx/api:src/a.py")
    assert asks.reach(pol, release_ask("WX-1"), led)[0] == "page"


class Filing(FakeBoard):
    """A board that files an ask's own issue, assigned, and takes its comment; Ann, Bea and Ann's deputy are on it."""
    capabilities = frozenset({"inbox", "issues"})

    def __init__(self) -> None:
        self.filed: list[dict] = []
        self.posted: list[tuple[str, str, list[str]]] = []

    def people(self):
        return [ANN, BEA, DEP]

    def file_issue(self, title, description, project=None, assignee=None, metadata=None, parent=None, status=None):
        self.filed.append({"key": f"WX-{30 + len(self.filed)}", "title": title, "assignee": assignee,
                           "parent": parent})
        return self.filed[-1]["key"]

    def comment(self, ref, text, mention=()):
        self.posted.append((ref, text, list(mention)))
        return f"c{len(self.posted)}"


def test_a_release_ask_goes_to_the_deputys_board_and_one_kept_on_the_page_goes_there_on_the_next_pass(tmp_path):
    from mandately.core import asks, watch
    plain = reaching(tmp_path / "plain", PEOPLE.split("deputy:")[0])
    pol = reaching(tmp_path / "deputy")
    led, board = SQLiteLedger(), Filing()
    POL[:] = [pol]
    filed(led, "WX-1", "scope: wx/api:src/a.py")
    filed(led, "WX-2", "scope: wx/api:docs/a.md")
    raised = Event("board", "issue.created", at(1), "WX-1", BEA, {}, id="r:WX-1")
    # before the deputy's row: kept on the page, posted nowhere
    row, why = asks.post(release_ask("WX-1"), raised, "selection.release_ask", at(1),
                         lambda ref, text, who, a=None: watch._post(ref, text, list(who), board, plain, a, led), led)
    assert why is None and row.data.get("quiet") and board.filed == []
    # with it: the next pass reads the ask again, and files it to the deputy, never to Ann
    res = watch.PassResult()
    watch._reread(led.get(row.id), board, pol, led, at(2), res)
    assert res.posted == 1 and [(f["assignee"], f["parent"]) for f in board.filed] == [("deputy-ann", "WX-1")]
    assert not led.get(row.id).data.get("quiet")
    assert "its deputy answers it" in led.get(row.id).data["reach"]
    # a new one outside her standing consent stays on the page
    raised2 = Event("board", "issue.created", at(3), "WX-2", BEA, {}, id="r:WX-2")
    row2, _ = asks.post(release_ask("WX-2"), raised2, "selection.release_ask", at(3),
                        lambda ref, text, who, a=None: watch._post(ref, text, list(who), board, pol, a, led), led)
    assert row2.data.get("quiet") and len(board.filed) == 1


class Waking(Filing):
    """The same board, which also wakes an agent with a comment that mentions it alone, and has no run of it."""
    capabilities = frozenset({"inbox", "issues", "runs"})

    def __init__(self) -> None:
        super().__init__()
        self.woken: list[tuple[str, str]] = []

    def wake(self, ref, agent, text):
        self.woken.append((ref, agent))
        return f"w{len(self.woken)}"

    def runs_since(self, ref, since):
        return []


def test_a_deputys_ask_wakes_it_on_its_own_issue_and_a_run_that_never_starts_is_woken_once_more(tmp_path):
    from mandately.core import asks, starts, watch
    pol = reaching(tmp_path)
    led, board = SQLiteLedger(), Waking()
    POL[:] = [pol]
    filed(led, "WX-1", "scope: wx/api:src/a.py")
    raised = Event("board", "issue.created", at(1), "WX-1", BEA, {}, id="r:WX-1")
    _, why = asks.post(release_ask("WX-1"), raised, "selection.release_ask", at(1),
                       lambda ref, text, who, a=None: watch._post(ref, text, list(who), board, pol, a, led), led)
    assert why is None and board.filed[0]["assignee"] == "deputy-ann"
    assert board.woken == [("WX-30", "deputy-ann")] and board.posted == []      # its one comment wakes it
    # the filing, read on the next pass, expects the deputy's run
    e = Event("board", "issue.created", at(2), "WX-30", BEA,
              {"status": "backlog", "title": board.filed[0]["title"], "parent": "WX-1",
               "metadata": asks.filed_with(pol, "ann"), "assignee": "deputy-ann", "assignee_type": "agent"},
              id="c:WX-30")
    starts.heard(e, engine.apply(e, pol, led), pol, led)
    entry = led.get("board:WX-30").data["starts"]["deputy-ann"]
    assert (entry["name"], entry["via"]) == ("ann's deputy", "assignment")
    other = replace(e, ref="WX-39", id="c:WX-39", data={**e.data, "assignee": "multica-agent:claude"})
    starts.heard(other, engine.apply(other, pol, led), pol, led)       # an agent's ask issue that is no deputy's
    assert "starts" not in led.get("board:WX-39").data
    res = starts.settle(board, pol, led, at(2) + timedelta(minutes=pol.run_starts.within_min), True)
    assert res.missed == ["WX-30: ann's deputy, by assignment"] and res.retried == 1 and board.woken[-1][0] == "WX-30"
    # a person's ask is a plain comment, as is a deputy's on a board that cannot wake
    child = asks.on_child(board, pol, "WX-2", "bea", "bea", "x", "text").child
    assert board.posted == [(child, "text", [])] and len(board.woken) == 2
    plain = Filing()
    asks.on_child(plain, pol, "WX-1", "ann", "deputy-ann", "x", "text", wake=True)
    assert plain.posted == [("WX-30", "text", [])]


@pytest.mark.parametrize("offers, data", [
    (["continue", "park", "cancel"], {"timeout": {"row": "board:WX-1", "replies": ["continue", "park", "cancel"]}}),
    (["done", "keep"], {}),                                 # the agents ask (core.reactions `agents.differ`)
    (["frob", "hold"], {}),                                 # an ask a team adds in its rules: no code of its own
])
def test_a_deputy_answers_any_ask_with_a_reply_its_rules_offer_on_the_issue_it_was_asked_on(pol, offers, data):
    """STK-4983: Ann's deputy answered `continue` on a time limit's ask about STK-4959, filed on its own sub-issue, and
    the word was read as none, so the work stayed where it was. Every reply an ask offers is on its row (`offers`, as
    the rules that raised it gave them), and the one reader of an ask's reply (core.words `ask_reply`) reads it there,
    for the page and a deputy alike: a reply said where the ask was asked counts as its person's, said elsewhere it is
    no word, and a command word an ask offers is left to the commands."""
    from mandately.core import asks, words
    led = SQLiteLedger()
    POL[:] = [pol]
    filed(led, "WX-1", "scope: wx/api:src/a.py")
    engine.apply(Event("board", "issue.created", at(1), "WX-9", Actor("mandately", "Mandately", "agent"),
                       {"status": "backlog", "title": "Decide how WX-1 goes on", "parent": "WX-1"}, id="c:WX-9"),
                 pol, led)                      # the ask's own sub-issue, filed for the deputy (core.tools `_ask`)
    ask = asks.Ask(ref="WX-1", needs="decide", who=["ann"], what="Decide how it goes on.", why="", if_no_answer="",
                   options=[(o, "what it does") for o in offers], recommended=offers[0])
    row = asks.opened(ask, Event("board", "issue.updated", at(1), "WX-1", BEA, {}, id="e-ask"), "frob.asked",
                      None, at(1), led, {**data, "child": "WX-9"})
    assert words.ask_reply("WX-9", offers[0], led) == (offers[0], row)
    assert words.ask_reply("WX-1", offers[0], led) is None                     # asked on WX-9: read there alone
    assert words.ask_reply("WX-9", "release", led) is None                     # a command word: core.commands reads it
    e = counted(said("WX-9", offers[0], 5), pol, led)
    assert (e.actor.id, e.data["deputy"]) == ("ann", "deputy-ann")
    (act,) = led.rows(kind="deputy")
    assert (act.state, act.data["word"], act.data["by"]) == ("counted", offers[0], "`scope: wx/api:src/*`")
    assert counted(said("WX-1", offers[0], 6), pol, led).actor == DEP          # said elsewhere: no word, as it came


# --- where an ask went, a decline, and what the deputy did (STK-4985) -------------------------------------------------
def deputy_ask(tmp_path, key: str = "WX-1"):
    """Ann's release ask on `key`, posted through the watch on its own sub-issue, which goes to her deputy."""
    from mandately.core import asks, watch
    pol = reaching(tmp_path)
    led, board = SQLiteLedger(), Filing()
    POL[:] = [pol]
    filed(led, key, "scope: wx/api:src/a.py")
    raised = Event("board", "issue.created", at(1), key, BEA, {}, id=f"r:{key}")
    row, why = asks.post(release_ask(key), raised, "selection.release_ask", at(1),
                         lambda ref, text, who, a=None: watch._post(ref, text, list(who), board, pol, a, led), led)
    assert why is None
    child_filed(pol, led, row)
    return pol, led, board, led.get(row.id)


def child_filed(pol, led, row) -> None:
    """The ask's own sub-issue, as the board's next event files it on the ledger, assigned to Ann's deputy."""
    key = row.data["child"]
    engine.apply(Event("board", "issue.created", row.opened, key, Actor("mandately", "Mandately", "agent"),
                       {"status": "backlog", "title": f"{key} ask", "parent": row.refs[0].removeprefix("board:"),
                        "assignee": "deputy-ann", "assignee_type": "agent"}, id=f"c:{key}"), pol, led)


def test_an_ask_routed_to_a_deputy_keeps_the_deputy_on_its_row_and_one_to_a_person_none(tmp_path):
    """The ask's row says it went to the deputy: `to` stays its person, `deputy` names the deputy's board account, so
    the ledger lists the asks a deputy held without reading the board."""
    from mandately.core import asks, watch
    pol, led, board, row = deputy_ask(tmp_path)
    assert (row.data["to"], row.data["deputy"], board.filed[0]["assignee"]) == ("ann", "deputy-ann", "deputy-ann")
    assert "Asked ann" in list(led.transitions(row.id))[-1].reason
    assert deputies.went_to(row, pol, led) == "deputy-ann"
    filed(led, "WX-2", "scope: wx/api:docs/a.md")                 # outside Ann's standing consent: to Ann herself
    other, _ = asks.post(release_ask("WX-2"), Event("board", "issue.created", at(2), "WX-2", BEA, {}, id="r:WX-2"),
                         "selection.release_ask", at(2), lambda ref, text, who, a=None: watch._deliver(
                             ref, text, list(who), board, pol, a, led), led)
    assert other.data["to"] == "ann" and "deputy" not in other.data and deputies.went_to(other, pol, led) is None
    # an ask from before rows kept it: its own issue's assignee says so
    old = replace(other, data={k: v for k, v in other.data.items() if k != "deputy"} | {"child": "WX-77"})
    engine.apply(Event("board", "issue.created", at(3), "WX-77", BEA, {"status": "backlog", "title": "WX-2 ask",
                                                                       "assignee": "deputy-ann",
                                                                       "assignee_type": "agent"}, id="c:WX-77"),
                 pol, led)
    assert deputies.went_to(old, pol, led) == "deputy-ann"


def test_an_agents_ask_through_the_tool_keeps_the_deputy_its_sub_issue_went_to(pol):
    from mandately.core import asks
    led = SQLiteLedger()
    POL[:] = [pol]
    filed(led, "WX-1", "scope: wx/api:src/a.py")
    text = replace(asks.Ask(ref="WX-1", needs="decide", who=[], what="Keep the old page?", why="A person decides.",
                            options=[("keep", "it stays"), ("drop", "it goes")], recommended="keep",
                            if_no_answer="it waits.", tool=True), about="WX-1").text()
    e = Event("board", "issue.comment", at(2), "WX-31", Actor("claude", "Claude", "agent"), {"text": text}, id="a1")
    row = asks.track(e, engine.apply(e, pol, led), pol, led)
    assert (row.data["to"], row.data["child"], row.data["deputy"]) == ("ann", "WX-31", "deputy-ann")


def test_a_deputys_comment_with_no_word_on_its_ask_is_a_left_act_and_anywhere_else_nothing(tmp_path):
    """A decline: the deputy's comment on the issue its ask was asked on that says no word is the act `left`, its first
    line the reason and the rest what it checked, whatever its wording. The ask stays open with Ann. A comment with no
    word on the work itself, or on an issue with no ask of its own, records nothing."""
    pol, led, board, row = deputy_ask(tmp_path)
    child = row.data["child"]
    assert deputies.stand_in(said("WX-1", "Read the frames; nothing to add.", 4), pol, led).actor == DEP
    assert list(led.rows(kind="deputy")) == []                      # on the work, not where its ask was asked
    text = ("This changes .github/workflows/ci.yml, which needs Ann's own push\n"
            "Checked the consent, the diff and sensitive.yml never_deputy.")
    e = said(child, text, 5)
    assert deputies.stand_in(e, pol, led) is e                      # its word is its own: the ask stays Ann's
    (act,) = led.rows(kind="deputy")
    assert (act.state, act.data["ref"], act.data["on"], act.data["ask"]) == ("left", "WX-1", child, row.id)
    assert act.data["why"] == "This changes .github/workflows/ci.yml, which needs Ann's own push"
    assert act.data["checked"] == "Checked the consent, the diff and sensitive.yml never_deputy."
    assert led.get(row.id).closed is None and deputies.left_reason(led.get(row.id), led) == act.data["why"]
    assert [t.rule for t in led.transitions(act.id)] == ["deputy.left"]
    deputies.stand_in(e, pol, led)                                  # read twice: recorded once
    assert len(list(led.rows(kind="deputy"))) == 1
    assert deputies.digest_lines(led, at(0), at(10))[-1] == (
        "- WX-1: left for ann: This changes .github/workflows/ci.yml, which needs Ann's own push.")


def test_stk_5303_a_comment_a_tool_posted_on_its_ask_is_no_left_act(tmp_path):
    """A plan, a matrix, a draft or an ask the deputy posts through Mandately's tools is the tool's, never a decline."""
    from mandately.core import asks, plans
    pol, led, board, row = deputy_ask(tmp_path)
    for n, mark in enumerate((plans.MARK, plans.MATRIX_MARK, plans.DRAFT_MARK, asks.TOOL_MARK)):
        e = said(row.data["child"], f"Plan for WX-1, in order:\n1. WX-1 for Lander\n\n{mark}", 5 + n)
        assert deputies.stand_in(e, pol, led) is e
    assert list(led.rows(kind="deputy")) == [] and led.get(row.id).closed is None


def test_a_decline_said_before_the_watch_read_it_is_caught_once_from_the_asks_history(tmp_path):
    pol, led, board, row = deputy_ask(tmp_path)
    child, reads = row.data["child"], []

    class History(Filing):
        def history(self, ref):
            reads.append(ref)
            return [said(child, "Left for Ann: the spend is hers", 3), said(child, "release", 4, ANN)]
    assert deputies.catch_up(History(), pol, led, at(6)) == 1 and reads == [child]
    (act,) = led.rows(kind="deputy")
    assert (act.state, act.data["why"]) == ("left", "the spend is hers")    # its own "Left for Ann:" is not the reason
    lead = lambda first: deputies.OWN_LEAD.sub("", first, count=1)     # noqa: E731 - any name, any case, only leading
    assert [lead(t) for t in ("LEFT FOR bea jones: it is hers", "**Left for Bea:** her push", "Left it for Ann: hers",
                              "It is left for Ann: hers")] == [
        "it is hers", "her push", "Left it for Ann: hers", "It is left for Ann: hers"]
    assert deputies.catch_up(History(), pol, led, at(7)) == 0 and reads == [child]      # read once


def five_states(tmp_path):
    """Five asks to Ann that went to her deputy, one in each state: WX-1 its `release` counted, WX-2 a word that did
    not count, WX-3 left for Ann, WX-4 still with the deputy, and WX-5 counted, then set back by Ann's `hold`."""
    from mandately.core import asks, watch
    pol, led, board, first = deputy_ask(tmp_path, "WX-1")
    post = lambda ref, text, who, a=None: watch._post(ref, text, list(who), board, pol, a, led)     # noqa: E731
    rows = {"WX-1": first}
    for n, key in enumerate(("WX-2", "WX-3", "WX-4", "WX-5"), start=2):
        filed(led, key, "scope: wx/api:src/a.py")
        rows[key], _ = asks.post(release_ask(key), Event("board", "issue.created", at(n), key, BEA, {}, id=f"r:{key}"),
                                 "selection.release_ask", at(n), post, led)
        child_filed(pol, led, rows[key])
    on = {k: r.data["child"] for k, r in rows.items()}
    for e in (said(on["WX-1"], "release", 10), said(on["WX-2"], "release WX-9", 11),
              said(on["WX-3"], "Left for Ann: it needs her push\nChecked the consent and the diff.", 12),
              said(on["WX-5"], "release", 13)):
        engine.apply(counted(e, pol, led), pol, led)
    deputies.escaped(said(on["WX-5"], "hold", 14, ANN), pol, led)     # the Inbox says it where the word was
    return pol, led, rows, on


def test_what_a_deputy_did_reads_each_ask_in_its_state_newest_first(tmp_path):
    """The Your deputy tab's reading (core.deputies `record`): a counted word, a word that did not count, an ask left
    for its person, an ask still with the deputy, and a counted word an escape set back, one entry each."""
    from mandately.core import asks
    pol, led, rows, on = five_states(tmp_path)
    got = deputies.record(pol, led, "ann", at(20))
    assert [(x.state, x.ask.refs[0]) for x in got] == [
        ("back", "board:WX-5"), ("left", "board:WX-3"), ("refused", "board:WX-2"), ("counted", "board:WX-1"),
        ("with", "board:WX-4")]
    assert deputies.record(pol, led, "bea", at(20)) == []
    for k in ("WX-1", "WX-5"):                  # answered: the watch's pass closes them
        asks.moot(led.get(rows[k].id), "answered.", at(15), f"x:{k}", led)
    assert deputies.SHOWN == timedelta(days=7)                          # the week (the owner's look of 2026-12-07)
    later = deputies.record(pol, led, "ann", at(20) + deputies.SHOWN)   # past the week: only what still waits
    assert [(x.state, x.ask.refs[0]) for x in later] == [("left", "board:WX-3"), ("refused", "board:WX-2"),
                                                         ("with", "board:WX-4")]


def test_stk_5242_route_says_why_an_ask_stays_off_the_deputy_and_routed_is_its_deputy(tmp_path):
    """core.deputies `route`: the deputy an ask goes to, or why it stays with its person, which the Inbox shows on the
    ask's card (`kept_from`): a word only a person gives, class A, a scope line that covers a `never_deputy` path
    (named), a consent outside the standing consent, or the deputy set back. `routed` is its first half."""
    pol = rules(tmp_path)
    s = tmp_path / ".mandately" / "sensitive.yml"
    s.write_text(s.read_text() + 'never_deputy:\n  - "wx/api:src/admin/*"\n')
    pol = policy.load(tmp_path / ".mandately")
    led = SQLiteLedger()
    POL[:] = [pol]
    filed(led, "WX-1", "scope: wx/api:src/a.py")
    filed(led, "WX-2", "scope: wx/api:docs/a.md")
    filed(led, "WX-3", "scope: wx/api:src/*")
    d = deputies.of_person(pol, "ann")
    cases = {("release", "C", "WX-1"): None,
             ("ship", "C", "WX-1"): "it asks for `ship`, a word only a person gives",
             ("release", "A", "WX-1"): "it is class A work, the highest, whose words are always a person's",
             ("release", "C", "WX-2"): "`scope: wx/api:docs/a.md` is outside its person's standing consent",
             ("release", "C", "WX-3"): "WX-3's consent has `scope: wx/api:src/*`, which covers a path only a person "
                                       "agrees to (sensitive.yml `never_deputy`, or the rules' power files)"}
    for (needs, klass, key), why in cases.items():
        assert deputies.route(pol, led, "ann", needs, klass, key) == (d if why is None else None, why), key
        assert deputies.routed(pol, led, "ann", needs, klass, key) == (d if why is None else None)
    assert deputies.route(pol, led, "bea", "release", "C", "WX-1") == (None, None)      # nobody stands for her
    led.set_mark(deputies.BACK + "ann", json.dumps({"at": at(5).isoformat(), "why": "ann's `hold` on WX-1.",
                                                    "row": d.text()}))
    assert deputies.route(pol, led, "ann", "release", "C", "WX-1") == (None, (
        "the deputy was set back after an escape (ann's `hold` on WX-1) until its row in people.yml changes"))

