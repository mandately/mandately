"""Inbox on the stack's page (STK-2971, board 24 reworking board 16; UI2, UI5, UI12): what waits for a person, ranked with
the reason, each reply a button through the page's word path, one release for several, a step handed to `mand runner
steps`, a run that failed on the model's sign-in with its fix, what settles on its own and when, and the rules forming;
read from the ledger by /api/inbox (cli/inbox.py). What is not built yet is drawn switched off and names its issue.

test_words.py's `team` stack: Ann the owner, Bo with release and go (through `aliases`), Cara with no right, WX-1 the
control issue. `seed` puts one of every kind of item on its ledger."""
from __future__ import annotations

import dataclasses
import re
from pathlib import Path
import shutil
from datetime import datetime, timedelta, timezone

import pytest
import yaml

from mandately.cli import admin, inbox
from mandately.core import inbox_reads
from mandately.core import (asks, engine, health, issues, policy, reactions, selection, steps, timeouts, watch,
                            words, zoom)
from mandately.core.events import Actor, Event
from mandately.core.ledger import Row, SQLiteLedger, Transition
from test_overview import TRAIN_WORD, train
from stack_page import _until, menu_item, ship_items, show_all, word_said
from test_signin import PEOPLE, _menu, _signed_in, _view, call, current, multica, repo, sign_in  # noqa: F401
from test_words import CONTROL, OWNER, Quiet, kept, team, watch_pass  # noqa: F401
from conftest import FakeBoard

BUILDER = "builder@wexby.test"           # an agent, as people.yml lists it
BOT = Actor("mandately", "Mandately", "bot")
STEP_COMMAND = "op read op://shop/hook | ssh app 'cat > ~/hook'"
STEP_WHAT = "Confirm the shop's new bank account in the payment provider's dashboard."
AGENT_ASK = """ASK (decide): Change deploy/compose.yml, which WX-15's consent leaves out?
Builder needs it to start the export job on the server.

Options:
- `widen`: deploy/compose.yml joins WX-15's consent (recommended)
- `keep it out`: Builder finds another way

If no answer: it stays out, and Builder finds another way.
Reply: `widen` or `keep it out`.

""" + asks.TOOL_MARK


RETRY = "board:WX-23/asks/multica:gate-23"     # the ask the board did not take, in `seed`
REFUSED = "Not posted: the board refused it: 503 from the board. It stays here, and Mandately tries again on each pass."
POSTED = r"Posted on WX-23 on your board at \d\d:\d\d on \d+ \w+\. Answer there or here\."


class Posting(FakeBoard):
    """The watch's board connection, as the stack's page gets it: it takes an ask, or refuses it while `refuse`."""
    name, writes = "multica", True

    def __init__(self):
        self.refuse, self.posted = False, []

    def people(self):
        return [Actor(OWNER, "Ann Smith", "person")]

    def comment(self, ref, text, mention=None):
        if self.refuse:
            raise RuntimeError("503 from the board")
        self.posted.append((ref, list(mention or [])))
        return f"c-{len(self.posted)}"


def now() -> datetime:
    return datetime.now(timezone.utc)


def issue(pol, led, ref: str, at: datetime, title: str, impact: str = "C", **data) -> Row:
    """A request the watch read, with what intake keeps on its row (`route`, and the rest given)."""
    engine.apply(Event("board", "issue.created", at, ref, Actor(OWNER, "Ann Smith"), {"title": title, "impact": impact},
                       id=f"multica:new-{ref}"), pol, led)
    row = led.get(f"board:{ref}")
    row.data.update(data)
    led.put(row)
    return row


def step(pol, led, ref: str, at: datetime, person: str = OWNER, command: str | None = None) -> Row:
    """A step the board's connection filed (adapters.multica `_step_events`), as the watch records it."""
    engine.apply(Event("board", "step.opened", at, ref, Actor(OWNER, "Ann Smith"),
                       {"step_id": ref, "request": "WX-12", "person": person, "title": "Bank account",
                        "what": STEP_WHAT, "command": command, "expected": None, "reply": "done", "filed_by": OWNER},
                       id=f"multica:step-{ref}"), pol, led)
    return led.get(f"board:{ref}")


def route(start: str, kind: str = "request", holders=(OWNER, "bo"), klass: str = "C") -> dict:
    return {"kind": kind, "klass": klass, "read": "impact", "start": start, "holders": list(holders), "wait": "none",
            "on": None}


def seed(pol, led, at: datetime) -> None:
    """One of every kind of item: 3 releases (one word for all), a held change's go that 2 issues wait on, an agent's
    ask, an appetite's ask, the quiet period's ask on the control issue, an ask the board did not take, a step with a
    command and one without, a run that failed on the sign-in, a failed ship, a stray, an ask issue, host work, and work
    that waits on an `after`."""
    for ref, title in (("WX-10", "Export orders as CSV"), ("WX-11", "Order page filters"),
                       ("WX-12", "Refund button")):
        issue(pol, led, ref, at - timedelta(hours=3), title, route=route("release"),
              consent_check={"version": "v1", "missing": [], "comment": None})
    issue(pol, led, "WX-8", at - timedelta(hours=2), "Checkout shows the delivery date", route=route("alone"))
    asks.opened(asks.Ask(ref="WX-8", needs="go", who=[OWNER, "bo"], what="WX-8's change is held for your go.",
                         why="The review passed at 8f3e2a1. A go here or on the pull request counts.",
                         options=[("go", "it merges once the merge check passes"),
                                  ("hold", "it stays held, and nothing merges")],
                         recommended="go", if_no_answer="it stays held. Nothing merges."),
                Event("board", "issue.comment", at, "WX-8", BOT, {}, id="multica:gate-8"), "classes.yml: C.merge",
                "c-8", at - timedelta(hours=1), led)
    issue(pol, led, "WX-13", at - timedelta(hours=2), "Delivery date in the email", parent="WX-8", route=route("parent"))
    issue(pol, led, "WX-14", at - timedelta(hours=2), "Delivery date on the receipt", route=route("alone"),
          metadata={"after": "WX-8"})
    issue(pol, led, "WX-15", at - timedelta(hours=4), "Nightly order export", impact="D",
          route=route("alone", klass="D"))
    e = Event("board", "issue.comment", at - timedelta(minutes=50), "WX-15", Actor(BUILDER, "Builder", "agent"),
              {"text": AGENT_ASK}, id="multica:c-15")
    asks.track(e, engine.apply(e, pol, led), pol, led)
    issue(pol, led, "WX-16", at - timedelta(hours=5), "Search by order number", route=route("release"))
    asks.opened(asks.Ask(ref="WX-16", needs="release", who=[OWNER, "bo"],
                         what="WX-16 has passed its build appetite of 12 agent runs and is held. How should it go on?",
                         why="13 agent runs to build. Its build appetite is 12, from its playbook.",
                         options=[("appetite <n>", "WX-16 gets n more agent runs to build from now and goes on, such as "
                                                   "`appetite 10`"),
                                  ("release", "WX-16 goes on, and each count starts again at its playbook's"),
                                  ("hold", "WX-16 stays held")],
                         recommended="none", none_because="it depends on what its last runs did",
                         if_no_answer="WX-16 stays held: no agent run starts on it."),
                Event("board", "appetite", at, "WX-16", BOT, {}, id="appetite.hold:WX-16"), "playbooks.appetite",
                "c-16", at - timedelta(minutes=40), led)
    asks.opened(asks.Ask(ref=CONTROL, needs="owner", who=[OWNER], what="Released work has been low for 3 passes.",
                         why="Your rules ask how to use a quiet period (shift.yml: quiet).",
                         options=[("project", "you file and release the next project"),
                                  ("debt", "debt work starts first")], recommended="debt",
                         if_no_answer="nothing changes; you are asked again next quiet period.", own_replies=True),
                Event("board", "shift", at, CONTROL, BOT, {}, id="shift.quiet:1"), "shift.quiet", "c-1",
                at - timedelta(minutes=30), led)
    issue(pol, led, "WX-23", at - timedelta(hours=1), "Gift cards", route=route("alone"))
    asks.turned_away(asks.Ask(ref="WX-23", needs="go", who=[OWNER], what="WX-23's change is held for your go.",
                              why="", options=[("go", "it merges")], recommended="go", if_no_answer="it stays held."),
                     Event("board", "issue.comment", at, "WX-23", BOT, {}, id="multica:gate-23"),
                     "classes.yml: C.merge", "the board refused the post", at - timedelta(minutes=20), led)
    led.put(Row(id="board:WX-17", kind="step", state="opened", opened=at - timedelta(minutes=10),
                updated=at - timedelta(minutes=10),
                data={"step_id": "WX-17", "request": "WX-10", "person": OWNER, "reply": "done", "expected": "saved",
                      "what": "Put the payment provider's new webhook secret where the app reads it.",
                      "command": STEP_COMMAND}))
    step(pol, led, "WX-25", at - timedelta(minutes=8))
    issue(pol, led, "WX-18", at - timedelta(hours=1), "Order emails", route=route("alone"),
          signin={"at": (at - timedelta(minutes=5)).isoformat(), "event": "run-18", "agent": "Builder",
                  "comment": None})
    train(led, at - timedelta(minutes=30), pol)
    issue(pol, led, "WX-19", at - timedelta(hours=6), "Look at the invoices", route=route("alone"),
          stray={"owner": OWNER, "at": (at - timedelta(hours=6)).isoformat()}, assignee=OWNER,
          assignee_type="person")
    issue(pol, led, "WX-21", at - timedelta(hours=1), "Which payment provider?", route=route("alone", "ask"),
          metadata={"ledger_kind": "ask"}, assignee=OWNER, assignee_type="person")   # an ask issue is its person's
    issue(pol, led, "WX-22", at - timedelta(hours=1), "Rotate the server's key", route=route("take", "host"))


def rules(tmp_path, *, lifecycle=None):
    d = tmp_path / ".mandately"
    shutil.copytree(policy.DEFAULT_PACK, d)
    (d / "people.yml").write_text(PEOPLE)
    if lifecycle:
        doc = yaml.safe_load((d / "lifecycle.yml").read_text())
        lifecycle(doc)
        (d / "lifecycle.yml").write_text(yaml.safe_dump(doc, sort_keys=False))
    return policy.load(d)


@pytest.fixture
def seeded(tmp_path):
    pol, led, at = rules(tmp_path), SQLiteLedger(), now()
    seed(pol, led, at)
    return pol, led, at


def read(pol, led, at, person=OWNER) -> dict:
    return inbox.data(pol, led, person=person, control_issue=CONTROL, now=at)


def by_id(items, key) -> dict:
    return next(i for i in items if i["issue"] == key)


# --- what /api/inbox reads -----------------------------------------------------------------------------------------------
def test_problems_come_first_then_what_blocks_most_each_with_its_reason(seeded):
    d = read(*seeded)
    order = [(i["kind"], i["issue"]) for i in d["now"]]
    assert order[:2] == [("ship_failed", "WX-7"), ("signin", "WX-18")]          # problems first, the newer below
    assert order[2] == ("go", "WX-8")                                            # 2 open issues wait on WX-8
    assert by_id(d["now"], "WX-8")["rank"] == "blocks 2 issues"
    assert by_id(d["now"], "WX-18")["rank"] == "every agent run there fails until the sign-in works"
    assert re.fullmatch(r"waiting \d+ (minutes|hours)", by_id(d["now"], "WX-12")["rank"])
    assert order[-2:] == [("ask", "WX-15"), ("decide", CONTROL)]                # class D, then no class: last
    assert {i["issue"] for i in d["now"]} == {"WX-7", "WX-18", "WX-8", "WX-10", "WX-11", "WX-12", "WX-15", "WX-16",
                                              CONTROL, "WX-23", "WX-17", "WX-25", "WX-19", "WX-21", "WX-22"}
    assert d["counts"] == {"now": len(d["now"]), "settles": 1} and d["clear"] is None


def test_an_ask_shows_whole_from_its_row_with_a_button_per_reply(seeded):
    d = read(*seeded)
    go = by_id(d["now"], "WX-8")
    assert (go["tag"], go["text"], go["klass_name"]) == ("Your go", "WX-8's change is held for your go.", "what users see")
    assert go["sub"] == "The review passed at 8f3e2a1. A go here or on the pull request counts."
    assert go["none"] == "If no answer: it stays held. Nothing merges."
    assert [(w["text"], w["primary"], w["does"]) for w in go["words"]] == [
        ("go", True, "It merges once the merge check passes."), ("hold", False, "It stays held, and nothing merges.")]
    assert go["forming"] == {"word": "go", "klass": "C"}
    agent = by_id(d["now"], "WX-15")                                             # an agent's ask: its own replies
    assert (agent["tag"], agent["sub"]) == ("Ask", f"Asked by {BUILDER}.")
    assert agent["text"] == "Change deploy/compose.yml, which WX-15's consent leaves out?"
    assert [(w["label"], w["text"], w["primary"]) for w in agent["words"]] == [
        ("Widen", "widen", True), ("Keep it out", "keep it out", False), ("Hold", "hold", False)]
    quiet = by_id(d["now"], CONTROL)                                             # the quiet period's: on the control issue
    assert (quiet["tag"], [w["text"] for w in quiet["words"]]) == ("Decide", ["project", "debt"])
    assert [w["primary"] for w in quiet["words"]] == [False, True]
    grown = by_id(d["now"], "WX-16")                                             # an appetite's: n is the person's
    assert grown["tag"] == "Ask" and [(w["text"], w["primary"]) for w in grown["words"]] == [("release", False),
                                                                                          ("hold", False)]
    assert grown["appetite"] == {"word": "appetite", "issue": "WX-16",
                                 "does": "WX-16 gets {n} more agent runs to build from now and goes on."}
    unposted = by_id(d["now"], "WX-23")
    assert unposted["notes"] == ["Your board did not take this ask, so it is only here. Mandately posts it again on "
                                 "each pass."]
    assert {"label": "Try again now", "retry": RETRY} in unposted["acts"]


def test_an_agents_ask_names_its_asker_as_the_page_names_the_agent(seeded):
    """Its card's head says "from Conductor", not "from multica-agent:9988bc30-...": the name the agent's account was
    last pushed to the board as (core.names `agent_names`, as Record and Company name it); one with no name keeps its
    id (the owner's look at the live Inbox, 2026-12-05)."""
    pol, led, at = seeded
    assert by_id(read(pol, led, at)["now"], "WX-15")["by"]["name"] == BUILDER
    led.put(Row(id=f"agent:{BUILDER}", kind="agent", state="pushed", opened=at, updated=at, data={"name": "Builder"}))
    agent = by_id(read(pol, led, at)["now"], "WX-15")
    assert (agent["by"]["name"], agent["sub"]) == ("Builder", "Asked by Builder.")


def test_releases_are_one_word_together_and_each_has_its_own(seeded):
    pol, led, at = seeded
    d = read(pol, led, at)
    one = by_id(d["now"], "WX-10")
    assert (one["tag"], one["text"], one["sub"]) == ("Release", "Export orders as CSV",
                                                     "Its class needs no consent lines.")
    assert [w["text"] for w in one["words"]] == ["release", "hold"]
    assert {"label": "Edit", "form": "WX-10"} in one["acts"]          # the Planner's form, on the issue page (STK-3073)
    assert d["batch"] == {"issues": ["WX-10", "WX-11", "WX-12"], "on": "WX-10", "text": "release WX-10 WX-11 WX-12",
                          "label": "Release 3", "head": "Release 3 ready", "drafted": False,
                          "hint": "WX-10, WX-11, WX-12: each one's consent has every line its class needs.",
                          "does": "One release naming WX-10, WX-11 and WX-12, given as you. Each starts within its "
                                  "consent.", "rule": {"file": "people.yml", "key": "roles.release"}}
    strict = dataclasses.replace(pol, consent_kinds={"C": ("scope", "keys")})  # class C needs consent lines now
    row = led.get("board:WX-11")
    row.data["consent_check"] = {"version": "v2", "missing": ["keys"], "comment": None}
    led.put(row)
    d = read(strict, led, at)
    assert by_id(d["now"], "WX-11")["sub"] == "Its consent lacks keys. Add them to its description first."
    assert d["batch"]["issues"] == ["WX-10", "WX-12"]
    assert inbox.batch([i for i in d["now"] if i["issue"] != "WX-12"]) is None   # one alone is no batch


def test_a_step_goes_to_the_runner_and_a_problem_says_how_to_fix_it(seeded):
    d = read(*seeded)
    step = by_id(d["now"], "WX-17")
    assert (step["tag"], step["code"], step["command"]) == ("Step", "mand runner steps", STEP_COMMAND)
    assert step["title"] is None and step["text"] == "Put the payment provider's new webhook secret where the app " \
                                                     "reads it."       # its own words, not its request's title
    assert step["sub"].startswith("For WX-10: Export orders as CSV. Only a person can do this.")
    assert step["none"] == "If no answer: WX-10 waits." and step["words"] == []      # its command: the runner's
    assert step["acts"][0] == {"label": "Run", "off": "Run shows here while your runner watches: start `mand runner "
                                                     "steps --watch` on your own machine. This page runs no command."}
    later = step["acts"][1]
    assert later["label"] == "Not now" and [c["hours"] for c in later["later"]] == [1, 4, 24, 72]
    assert [c["label"] for c in later["later"]] == ["1 hour", "4 hours", "1 day", "3 days"]
    plain = by_id(d["now"], "WX-25")                                            # no command: Done is a word here
    assert [(w["word"], w["issue"], w["text"], w["primary"]) for w in plain["words"]] == [
        ("done", "WX-25", "done", True)]
    assert plain["words"][0]["does"] == "WX-25 closes on Mandately's next pass, as the same reply on the board " \
                                        "closes it."
    assert plain["sub"] == "For WX-12: Refund button. Only a person can do this. Do it, then say done here, or reply " \
                           "`done` with the runner on your own machine."
    assert [a["label"] for a in plain["acts"]] == ["Not now"]
    signin = by_id(d["now"], "WX-18")
    assert signin["text"] == "Builder could not run on WX-18: your model account refused Claude Code's sign-in."
    assert "claude setup-token" in signin["fix"] and "mand ready" in signin["fix"]
    assert signin["acts"] == [{"label": "Show the steps", "show": "fix"},       # Rerun is built (STK-3111)
                              {"label": "Rerun", "rerun": "WX-18", "does": inbox.rerun_does("WX-18")}]
    ship = by_id(d["now"], "WX-7")
    assert [w["label"] for w in ship["words"]] == ["Roll back", "Roll forward", "Hold"]     # the Shipper's ask's
    assert sum(i["issue"] == "WX-7" for i in d["now"]) == 1                      # its ask is the card, once
    assert by_id(d["now"], "WX-19")["acts"] == [{"label": "Open on the board", "open": "WX-19"}]
    assert by_id(d["now"], "WX-21")["acts"] == [{"label": "Answer on the board", "open": "WX-21"}]
    assert by_id(d["now"], "WX-22")["tag"] == "Host"


@pytest.mark.parametrize("ship_yml, replies", [
    ("deploy: {recommend: rollforward}\n", [("rollforward", True), ("rollback", False), ("hold", False)]),
    ("planes:\n  db: {paths: ['migrations/**'], rollback: never}\n", [("rollforward", True), ("hold", False)])])
def test_a_failed_ship_offers_the_replies_the_shippers_own_ask_offers(tmp_path, ship_yml, replies):
    """STK-3765 step 3: the Inbox and Overview drew Roll back (recommended) and Roll forward on a failed ship, while the
    Shipper's ask on the board (core.shipper `_after`) put ship.yml's `recommend` first, offered no rollback after a
    `rollback: never` plane, and offered `hold`. Both cards now offer that ask's own replies (core.shipper `failed`)."""
    from mandately.core import ship_reads
    shutil.copytree(policy.DEFAULT_PACK, tmp_path / ".mandately")
    (tmp_path / ".mandately" / "people.yml").write_text(PEOPLE)
    (tmp_path / ".mandately" / "ship.yml").write_text(ship_yml)
    pol, led, at = policy.load(tmp_path / ".mandately"), SQLiteLedger(), now()
    train(led, at, pol, carried=["db"] if "planes" in ship_yml else ())     # the second: its deploy carried `db`
    [ask] = asks.waiting("WX-7", led)
    shape = ask.data["shape"]
    assert [(r, r == shape["recommended"]) for r, _ in shape["options"]] == replies         # the board's ask
    [card] = ship_reads.failed(led)
    assert [(w["word"], w["primary"]) for w in card["words"]] == replies                 # Overview's card
    [item] = ship_items(pol, led, OWNER)[0]
    assert [(w["word"], w["primary"]) for w in item["words"]] == replies                 # the Inbox's card


def test_overviews_release_and_ship_count_what_the_inbox_lists_and_the_departure_would_ask_for(seeded):
    """STK-3765 step 3: Overview's `release` counted every request that waits for this person's release (core.intake
    `waiting_release`: 4 here, WX-16 among them, which its appetite ask brings), while the Inbox lists 3 release items;
    and `ship` every change merged on main, while the departure asks a `ship` only for requests of a class whose `ship`
    is the role, with no `hold`. Overview reads the Inbox's list and the departure's now."""
    from mandately.cli import overview
    from mandately.core import intake, shipper
    pol, led, at = seeded
    issue(pol, led, "WX-40", at, "Order export", route=route("alone"))
    engine.apply(Event("board", "issue.comment", at, "WX-40", Actor(OWNER, "Ann Smith"), {"text": "hold"},
                       id="multica:c-hold-40"), pol, led)
    led.put(Row(id="git:wexby/api#5", kind="land", state="merged", opened=at, updated=at, closed=at,
                data={"repo": "wexby/api", "merged_sha": "a" * 40, "issue": "WX-40"}))      # merged, on hold
    listed = [i["issue"] for i in read(pol, led, at)["now"] if i["kind"] == "release"]
    words = {w["word"]: w for w in overview.words(pol, led, OWNER, CONTROL, at)}
    assert len(intake.waiting_release(pol, led, OWNER, at)) == 4 and listed == ["WX-10", "WX-11", "WX-12"]
    assert (words["release"]["n"], words["release"]["count"]) == (3, "3 ready")
    assert shipper.waiting(pol, led) == [] and (words["ship"]["n"], words["ship"]["count"]) == (0, "Nothing to ship")


def test_each_person_sees_only_what_waits_for_them(seeded):
    pol, led, at = seeded
    bo = read(pol, led, at, person="bo")                                         # release and go, not the owner
    assert {i["issue"] for i in bo["now"]} == {"WX-8", "WX-10", "WX-11", "WX-12", "WX-16"}
    cara = read(pol, led, at, person="cara@wexby.test")
    assert (cara["now"], cara["settles"], cara["clear"]) == ([], [], "Nothing waits for you.")


def test_work_after_an_open_issue_settles_on_its_own_and_lifts_when_it_closes(seeded):
    pol, led, at = seeded
    (after,) = read(pol, led, at)["settles"]
    assert (after["issue"], after["when_text"]) == ("WX-14", "once WX-8 closes")
    assert after["none"] == "Nothing needs you: it starts on its own."
    assert read(pol, led, at)["settles_line"] == "1 item settles on its own. None needs you."
    dep = led.get("board:WX-8")
    dep.closed, dep.state = at, "done"
    led.put(dep)
    assert read(pol, led, at)["settles"] == []                                   # nothing waits on it any more
    (lift,) = [f for r in pol.reactions if r.on == "after.closed" for f in reactions.read(r, pol, led, at)
               if f.issue == "WX-14"]                                            # and the watch's pass lifts it
    assert lift.data["deps"] == ("WX-8",)


def test_work_put_to_the_reviewer_settles_by_its_time(seeded):
    pol, led, at = seeded
    pol = dataclasses.replace(pol, selection={"params": {"delegated_release": True, "review_timeout_min": 60},
                                                   "auto_pass": [{"when": [], "then": "idle", "why": "no proposing"}]})
    row = issue(pol, led, "WX-24", at - timedelta(hours=1), "Tidy the logs", impact="D",
                route=route("review"), proposal={"rule": "impact D"})
    led.record(Transition(row.id, at - timedelta(minutes=10), row.state, BOT.id, BOT.type, from_state=row.state,
                          event="sel:24", verdict="record", rule=selection.PROPOSED_HERE, reason="Proposed."))
    d = read(pol, led, at)
    assert "WX-24" not in {i["issue"] for i in d["now"]}
    item = by_id(d["settles"], "WX-24")
    assert item["sub"] == "Release by delegation: Mandately put it to the Reviewer (impact D). The Reviewer's agree " \
                          "starts it."
    assert item["none"].startswith("With an objection, or no answer by ") and item["when_text"].startswith("by ")
    assert [w["label"] for w in item["words"]] == ["Release now", "Hold"]
    assert item["rule"] == {"file": "selection.yml", "key": "params.delegated_release"} and _resolves(item["rule"])
    assert [i["issue"] for i in d["settles"]] == ["WX-24", "WX-14"]              # a time first, then an event


def test_a_late_wait_that_closes_on_its_own_settles_and_one_that_asks_again_blocks(tmp_path):
    def late(doc):
        doc["request"]["states"]["todo"] = {"owner": "owner", "timeout_h": 1, "close_after_h": 2,
                                            "close_to": "cancelled"}
        doc["request"]["states"]["in_review"] = {"owner": "owner", "timeout_h": 1, "repeat_h": 4}
    pol, led, at = rules(tmp_path, lifecycle=late), SQLiteLedger(), now()
    for ref, state in (("WX-30", "todo"), ("WX-31", "in_review")):
        engine.apply(Event("board", "issue.created", at - timedelta(hours=3), ref, Actor(OWNER, "Ann Smith"),
                           {"title": f"Work {ref}", "impact": "C"}, id=f"multica:n-{ref}"), pol, led)
        engine.apply(Event("board", "issue.status", at - timedelta(hours=2), ref, Actor(OWNER, "Ann Smith"),
                           {"from": "backlog", "to": state}, id=f"multica:s-{ref}"), pol, led)
        w = timeouts.wait(led.get(f"board:{ref}"), pol, led)
        timeouts.record(w, "owner", [OWNER], pol, at - timedelta(minutes=30), led)
        made = asks.opened(timeouts.ask_for(w, "owner", [OWNER], pol, at), timeouts.raised_by(w),
                           pol.rule(f"timeout.request.{state}"), "c", at - timedelta(minutes=30), led,
                           asks.raised_from(w.event, w.row.id, led))      # as core.watch raises it
        timeouts.mark(made, w, led)
    d = read(pol, led, at)
    closes = by_id(d["settles"], "WX-30")
    assert closes["tag"] == "Late" and closes["when_text"].startswith("by ")
    assert closes["none"] == "If no answer: it stays in `todo`. In 2 hours, it moves to `cancelled`."
    again = by_id(d["now"], "WX-31")
    assert again["none"] == "If no answer: it stays in `in_review`. You are asked again in 4 hours."
    assert [w["text"] for w in again["words"]] == ["hold"]
    assert again["acts"] == [{"label": "Move WX-31 out of `in_review` on the board", "open": "WX-31"}]


def test_how_asks_reach_you_is_read_from_the_rules(seeded, tmp_path):
    pol, led, at = seeded
    a = read(pol, led, at)["asks"]
    assert a["marked"] == ("An issue on your board is an ask when it has `ledger_kind: ask`. Mandately files each ask "
                           "it raises as one, assigned to the one person it asks.")     # the default pack's (STK-3354)
    assert a["kept"] == "The ledger keeps every ask: lifecycle.yml sets no retention for asks."
    assert a["unposted"] == "1 ask your board did not take waits to be posted again."
    marked = rules(tmp_path / "m", lifecycle=lambda doc: doc.update(asks={"metadata": {"ledger_kind": "ask"}},
                                                                    retention={"ask": 400}))
    a = read(marked, led, at)["asks"]
    assert (a["marked"], a["kept"]) == ("An issue on your board is an ask when it has `ledger_kind: ask`. Mandately "
                                        "files each ask it raises as one, assigned to the one person it asks.",
                                        "A closed ask is kept 400 days on the ledger.")


# --- an agent's ask answered on the page's word path (core.words) -------------------------------------------------------
def test_a_reply_to_an_agents_ask_is_a_word_and_the_pass_closes_the_ask_as_its_person(seeded):
    pol, led, at = seeded
    assert words.check(pol, OWNER, "WX-15", "keep it out", led, CONTROL) == ("keep it out", "WX-15")
    with pytest.raises(words.NoRight) as e:
        words.check(pol, "bo", "WX-15", "widen", led, CONTROL)               # the ask asks the owner alone
    assert str(e.value) == f"`widen` answers an ask put to {OWNER}, so nothing was recorded. {OWNER} may say it."
    with pytest.raises(words.Refused):
        words.check(pol, OWNER, "WX-15", "maybe later", led, CONTROL)        # no reply it offers
    with pytest.raises(words.Refused):
        words.check(pol, OWNER, "WX-10", "widen", led, CONTROL)              # no agent's ask on WX-10
    s = words.say(led, OWNER, "Ann Smith", "WX-15", "widen", at=at)
    e = s.event()
    asks.track(e, engine.apply(e, pol, led), pol, led)                          # as the watch's pass reads it
    (row,) = [r for r in led.rows(kind="ask") if r.data.get("asked_by")]
    assert (row.state, row.data["word"], row.data["by"]) == ("answered", "widen", OWNER)
    assert "WX-15" not in {i["issue"] for i in read(pol, led, at)["now"]}


def exceptions(pol, led, at: datetime) -> None:
    """The asks with their own replies and no asker that core.zoom raises, posted as zoom `post` posts them: rework past
    its line on an ordinary issue (with no control issue for it), and a shift's start on the control issue."""
    issue(pol, led, "WX-30", at - timedelta(hours=2), "Bulk discounts", route=route("alone"))
    found = (zoom.Finding("rework", "WX-30", "zoom:rework:change:WX-30",
                          "3 of the last 5 change items that closed had rework, past the line of 40%.",
                          "Rework on change items passed its line. Should each of their plan changes reach you?",
                          (("zoom", "each plan change of a change item reaches you as a read"),
                           ("ok", "nothing changes, and this ask closes")),
                          "zoom", "nothing changes.", replies=True),
             zoom.Finding("shift", CONTROL, "zoom:shift.raised:incident:WX-31", "An incident on WX-31 raised a shift.",
                          f"A shift started on {CONTROL}. Should it stand until its exit?",
                          (("ok", "it stands until its exit"),
                           ("shift end", "it ends now, and what raised it does not raise it again")),
                          "ok", "the shift stands until its exit.", replies=True, control=True))
    for n, f in enumerate(found):
        raised = Event("board", "zoom", at - timedelta(minutes=15), f.issue, asks.ASKER, id=f.id)
        asks.opened(f.ask(pol), raised, pol.rule(f"zoom.{f.kind}"), f"c-z{n}", at - timedelta(minutes=15), led)


def live_words(d: dict) -> list[tuple[str, str]]:
    """(issue, text) of every live word button the Inbox draws, as the page says it (inbox.js: the word's issue and its
    text): each item's replies, an appetite's `appetite <n>`, and the one release for several."""
    out = [(w["issue"], w["text"]) for i in [*d["now"], *d["settles"]] for w in i["words"]]
    out += [(i["appetite"]["issue"], "appetite 6") for i in d["now"] if i["appetite"]]
    return out + ([(d["batch"]["on"], d["batch"]["text"])] if d["batch"] else [])


def test_every_live_reply_the_inbox_draws_is_a_word_its_person_may_give(seeded):
    pol, led, at = seeded
    exceptions(pol, led, at)
    issue(pol, led, "WX-7", at - timedelta(hours=1), "Order export API", route=route("alone"))   # the failed ship's
    drawn = {person: live_words(read(pol, led, at, person)) for person in (OWNER, "bo")}
    for person, said in drawn.items():
        for ref, text in said:
            assert words.check(pol, person, ref, text, led, CONTROL)        # Refused: a button that always fails
    assert {("WX-30", "zoom"), ("WX-30", "ok"), (CONTROL, "ok"), (CONTROL, "shift end")} <= set(drawn[OWNER])
    assert {("WX-30", "zoom"), ("WX-30", "ok"), (CONTROL, "ok")} <= set(drawn["bo"])   # both hold `release`
    for a in issues.page(pol, led, "WX-30", at)["asks"]:                  # the issue page answers it in place
        for person in a["who"]:
            for text in a["replies"]:
                assert words.check(pol, person, a["on"], text, led, CONTROL)
    with pytest.raises(words.NoRight) as e:
        words.check(pol, "cara@wexby.test", "WX-30", "zoom", led, CONTROL)   # people.yml names her for nothing
    assert str(e.value) == f"`zoom` answers an ask put to {OWNER} and bo, so nothing was recorded. {OWNER} and bo " \
                           "may say it."


def test_the_pass_closes_an_exceptions_ask_with_the_reply_given_on_the_page(seeded):
    pol, led, at = seeded
    exceptions(pol, led, at)
    words.check(pol, OWNER, "WX-30", "zoom", led, CONTROL)
    words.check(pol, "bo", CONTROL, "ok", led, CONTROL)
    words.say(led, OWNER, "Ann Smith", "WX-30", "zoom", at=at)
    words.say(led, "bo", "Bo Lind", CONTROL, "ok", at=at)
    watch.run_once(pol, led, Quiet(), start=at - timedelta(minutes=5), now=at + timedelta(seconds=1),
                   control_issue=CONTROL)
    closed = {r.refs[0]: r for r in led.rows(kind="ask") if str(r.data.get("rule") or "").startswith("zoom.")}
    assert {k: (r.state, r.data.get("word"), r.data.get("by")) for k, r in closed.items()} == \
        {"board:WX-30": ("answered", "zoom", OWNER), f"board:{CONTROL}": ("answered", "ok", "bo")}
    assert not words.waiting(led)
    ids = {r.id for r in closed.values()}
    assert not ids & {i["id"] for p in (OWNER, "bo") for i in read(pol, led, at, p)["now"]}


# --- a step answered on the page (STK-3110) ---------------------------------------------------------------------------
def page_closes(led, ref: str) -> list[Transition]:
    """The step's closes from the page: its `step.closed`, not the route intake records beside it (`#route:`)."""
    return [t for t in led.transitions(f"board:{ref}") if t.event.startswith(words.EVENT) and "#" not in t.event]


def test_done_on_a_step_with_no_command_is_kept_as_its_person_and_the_pass_closes_it_once(seeded):
    pol, led, at = seeded
    assert words.check(pol, OWNER, "wx-25", "Done: confirmed in the dashboard", led, CONTROL) == ("done", "WX-25")
    first = words.say(led, OWNER, "Ann Smith", "WX-25", "done", at=at)
    with pytest.raises(words.Refused) as e:
        words.check(pol, OWNER, "WX-25", "done", led, CONTROL)               # said already: once is enough
    assert str(e.value) == "You said done on WX-25 already. Mandately records it on its next pass."
    words.say(led, OWNER, "Ann Smith", "WX-25", "done", at=at + timedelta(milliseconds=500))   # two pages: kept twice
    assert words.trail(led, at)[0]["waiting"] and words.trail(led, at)[0]["issue"] == "WX-25"
    watch.run_once(pol, led, Quiet(), start=at - timedelta(minutes=5), now=at + timedelta(seconds=1),
                   control_issue=CONTROL)
    row = led.get("board:WX-25")
    assert (row.state, row.data["result"], row.closed) == ("done", "ok", at)    # as the board's reply closes it
    (t,) = page_closes(led, "WX-25")                                            # once
    assert (t.event, t.actor, t.actor_type, t.from_state, t.to_state) == (
        f"{words.EVENT}{first.id}", OWNER, "person", "opened", "done")
    assert not words.waiting(led)
    assert "WX-25" not in {i["issue"] for i in read(pol, led, at)["now"]}
    said = next(w for w in words.trail(led, at + timedelta(seconds=2)) if w["issue"] == "WX-25")
    assert (said["word"], said["from"], said["waiting"]) == ("done", "ui", False)
    with pytest.raises(words.Refused) as e:
        words.check(pol, OWNER, "WX-25", "done", led, CONTROL)
    assert str(e.value) == "WX-25 is closed already, so nothing was recorded."


def test_an_ask_answered_on_the_page_keeps_its_word_in_the_trail_and_never_reads_as_a_steps_done(seeded):
    pol, led, at = seeded
    words.say(led, OWNER, "Ann Smith", "WX-15", "widen", at=at)
    watch.run_once(pol, led, Quiet(), start=at - timedelta(minutes=5), now=at + timedelta(seconds=1),
                   control_issue=CONTROL)
    (row,) = [r for r in led.rows(kind="ask") if r.data.get("asked_by")]
    assert (row.state, row.data["word"]) == ("answered", "widen") and not words.waiting(led)
    assert [t for t in led.transitions("board:WX-15") if t.event.startswith(words.EVENT)]     # recorded from the page
    said = [w["word"] for w in words.trail(led, at + timedelta(seconds=2)) if w["issue"] == "WX-15"]
    assert set(said) <= {"widen"} and "done" not in said                      # as at base: not a step's close


def test_done_from_another_person_or_on_a_step_with_a_command_is_refused_and_nothing_is_kept(seeded):
    pol, led, at = seeded
    with pytest.raises(words.NoRight) as e:
        words.check(pol, "bo", "WX-25", "done", led, CONTROL)
    assert str(e.value) == f"WX-25 is a step for {OWNER}, so nothing was recorded. Only they can say done on it."
    with pytest.raises(words.Refused) as e:
        words.check(pol, OWNER, "WX-17", "done", led, CONTROL)               # its command: the runner's alone
    assert str(e.value) == "WX-17 has a command, so it closes from `mand runner steps` on your own machine, which " \
                           "runs it. This page runs no command. Nothing was recorded."
    with pytest.raises(words.Refused) as e:
        words.check(pol, OWNER, "WX-25", "release", led, CONTROL)            # a step takes its reply word only
    assert str(e.value) == "WX-25 closes with `done`. Say done once you have done it."
    assert not words.waiting(led)
    for who, ref in (("bo", "WX-25"), (OWNER, "WX-17")):                      # kept anyway: the pass checks again
        words.say(led, who, who, ref, "done", at=at)
    watch.run_once(pol, led, Quiet(), start=at - timedelta(minutes=5), now=at + timedelta(seconds=1),
                   control_issue=CONTROL)
    assert led.get("board:WX-25").closed is None and led.get("board:WX-17").closed is None
    assert not page_closes(led, "WX-25") and not page_closes(led, "WX-17") and not words.waiting(led)


class StepReplied(Quiet):
    """A board whose step WX-25 its person answered on the board, a moment before the page's Done."""
    def __init__(self, at: datetime):
        self.at = at

    def events(self, since, until):
        return [Event("board", "step.closed", self.at, "WX-25", Actor(OWNER, "Ann Smith"),
                      {"step_id": "WX-25", "request": "WX-12", "result": "ok"}, id="multica:reply-25")]


def test_a_board_reply_and_the_pages_done_in_one_pass_close_the_step_once(seeded):
    pol, led, at = seeded
    words.check(pol, OWNER, "WX-25", "done", led, CONTROL)
    words.say(led, OWNER, "Ann Smith", "WX-25", "done", at=at)
    watch.run_once(pol, led, StepReplied(at - timedelta(seconds=30)), start=at - timedelta(minutes=5),
                   now=at + timedelta(seconds=1), control_issue=CONTROL)
    closes = [t for t in led.transitions("board:WX-25") if t.to_state == "done" and t.from_state != "done"]
    assert [t.event for t in closes] == ["multica:reply-25"] and not page_closes(led, "WX-25")
    assert not words.waiting(led)


def test_not_now_takes_a_step_out_of_its_persons_inbox_until_its_time_and_its_timeout_still_counts(tmp_path):
    def late_steps(doc):
        doc["step"]["states"]["opened"]["timeout_h"] = 1
    pol, led, at = rules(tmp_path, lifecycle=late_steps), SQLiteLedger(), now()
    seed(pol, led, at - timedelta(hours=3))                                    # WX-25 opened 3 hours ago
    with pytest.raises(steps.NotYours) as e:
        steps.not_now(pol, led, "WX-25", "bo@wexby.test", "Bo Lind", 4, at)
    assert str(e.value) == f"WX-25 is a step for {OWNER}, so nothing was recorded. Only they can say not now on it."
    with pytest.raises(ValueError) as e:
        steps.not_now(pol, led, "WX-25", OWNER, "Ann Smith", 5, at)
    assert str(e.value) == "Choose one of 1, 4, 24, 72 hours. Nothing was recorded."
    with pytest.raises(ValueError):
        steps.not_now(pol, led, "WX-10", OWNER, "Ann Smith", 4, at)              # a request, not a step
    assert not led.marks(steps.LATER)
    until = steps.not_now(pol, led, "wx-25", OWNER, "Ann Smith", 4, at)
    assert until == at + timedelta(hours=4)
    (t,) = [t for t in led.transitions("board:WX-25") if t.rule == steps.NOT_NOW]
    assert (t.actor, t.actor_type, t.from_state, t.to_state, t.verdict) == (OWNER, "person", "opened", "opened",
                                                                           "record")
    assert t.reason == "Ann Smith said not now on the page: WX-25 is out of their Inbox for 4 hours. Its due time " \
                       "still counts."
    assert "WX-25" not in {i["issue"] for i in read(pol, led, at)["now"]}
    assert "WX-17" in {i["issue"] for i in read(pol, led, at)["now"]}          # only the step it was said on
    (w,) = [w for w in timeouts.late(pol, led, at) if w.row.id == "board:WX-25"]   # its wait goes on, from its start
    assert w.since == at - timedelta(hours=3, minutes=8)
    said = next(x for x in words.trail(led, at + timedelta(seconds=1)) if x["issue"] == "WX-25")
    assert (said["word"], said["from"], said["who"]) == ("not now", "ui", OWNER)
    watch.run_once(pol, led, Quiet(), start=at - timedelta(minutes=5), now=at + timedelta(hours=1),
                   control_issue=CONTROL)
    assert led.marks(steps.LATER)                                              # its time has not come
    back = at + timedelta(hours=4, minutes=1)
    assert "WX-25" in {i["issue"] for i in read(pol, led, back)["now"]}       # back once its time came
    watch.run_once(pol, led, Quiet(), start=at, now=back, control_issue=CONTROL)
    assert not led.marks(steps.LATER)                                          # and the pass drops the mark
    assert inbox.later_says(pol, "WX-25", until).startswith("WX-25 is out of your Inbox until ")


def _resolves(r: dict) -> bool:
    """Does a row's rule name a file that exists and a key in it: a rules file's schema key (core.schema), or a name a
    module under src/mandately defines (a code rule, such as core/gate.py `merge_check`)?"""
    from mandately.core import schema
    if r["file"].endswith(".py"):
        path = Path(inbox.__file__).parents[1] / r["file"]
        return path.is_file() and re.search(rf"^\s*(def |class )?{re.escape(r['key'])}\b\s*[(:=]", path.read_text(),
                                            re.M) is not None
    return schema.schema(r["file"]) is not None and inbox_reads.in_file(r["file"], r["key"])


def test_every_rule_an_ask_row_can_carry_names_a_rules_file_that_exists_and_a_key_in_it():
    """Each rule line given to core.asks `post`, `opened` or `turned_away`, as its row keeps it (`<line>@<version>`),
    is cited as a file that exists and a key it holds; a line no table reads is lifecycle.yml `asks`, never a
    `<stem>.yml` made up from it (STK-3714's review: `intake.yml`, `hosts.yml`, selection.yml `release_ask`)."""
    from mandately.core import (appetite, gate, incidents, intake, phases, playbooks, projects, reactions, review,
                                selection, shift, watch as core_watch, zoom)
    ver = "@0123abcd"
    lines = [intake.FILING_ASK, *reactions.RULES.values(), selection.ASKED, appetite.RULE, phases.AGAIN_ASK,
             projects.STAYED, core_watch.CHECK_RULE, gate.CONSENT_RULE, incidents.SERVER, "incident.no_ops",
             shift.QUIET, review.ROUNDS, "ask.agent",
             *(f"ship.{k}" for k in ("candidate", "deploy.conclusions", "deploy.owed", "deploy.steps",
                                     "deploy.within_min", "pin", "preflight.checks", "preflight.in_flight",
                                     "preflight.runs", "smoke", "planes.web.needs", "planes.web.rollback")),
             *(f"checks.{c}" for c in playbooks.CHECKS), *(f"zoom.{k}" for k in zoom.KINDS),
             *(f"classes.{k}.{r}" for k in "ABCDE" for r in ("start", "merge", "ship")),
             "classes.consent_stands_for_go", "classes.consent_stands_for_owner_go", "people.roles.session",
             "lifecycle.hosts", "sensitive.go_paths", "sensitive.steward", "retention.ask",
             "timeout.request.todo", "timeout.request.todo.close", "timeout.build.in_review.close.board",
             "prices.yml: caps.month", "prices.yml: caps.month.task", "prices.yml: unknown_days",
             "prices.yml: subscriptions.claude", "connections.yml: spend openrouter", "keys.yml: keys.GITHUB_TOKEN"]
    cited = {line: inbox_reads.cited(line + ver) for line in lines}
    assert {line: r for line, r in cited.items() if not _resolves(r)} == {}
    assert [line for line, r in cited.items() if r == inbox_reads.ASKS] == ["ask.agent"]  # every other has its own
    assert (cited[intake.FILING_ASK], cited[selection.ASKED], cited["hosts.asked"]) == (
        {"file": "selection.yml", "key": "filing"}, {"file": "selection.yml", "key": "params.delegated_release"},
        {"file": "lifecycle.yml", "key": "reactions"})
    assert cited["classes.C.merge"] == {"file": "classes.yml", "key": "C.merge"}
    assert inbox_reads.cited("nowhere.made_up" + ver) == inbox_reads.ASKS == \
        inbox_reads.cited("classes.no_such_key" + ver)


def test_every_row_the_inbox_reads_names_a_rule_that_resolves(seeded):
    """The rules the rows name by hand (a release's class `start`, a step's lifecycle.yml `step`, a release put to the
    Reviewer's selection.yml `params.delegated_release`, ...) and the screen's own resolve as the asks' do."""
    pol, led, at = seeded
    d = read(pol, led, at)
    rows = [*d["now"], *d["settles"], *d["coming"]]
    assert {r["issue"]: r["rule"] for r in rows if not _resolves(r["rule"])} == {}
    assert [k for k, r in d["rules"].items() if not _resolves(r)] == []
    assert all(_resolves(r) for r in (inbox.RANK, inbox.ASKS, d["batch"]["rule"]))


def test_an_ask_keeps_its_shape_on_its_row():
    led, at = SQLiteLedger(), now()
    ask = asks.Ask(ref="WX-2", needs="go", who=[OWNER], what="WX-2 waits.", why="Because (rule).",
                   options=[("go", "it merges"), ("hold", "it waits")], recommended="go", if_no_answer="it waits.")
    row = asks.opened(ask, Event("board", "issue.comment", at, "WX-2", BOT, {}, id="e-2"), "r", "c", at, led)
    assert led.get(row.id).data["shape"] == {"what": "WX-2 waits.", "why": "Because (rule).",
                                             "options": [["go", "it merges"], ["hold", "it waits"]], "move": None,
                                             "recommended": "go", "none_because": None, "if_no_answer": "it waits."}


# --- the stack's API ---------------------------------------------------------------------------------------------------
def team_seed(srv) -> None:
    led = SQLiteLedger(srv.ledger)
    try:
        seed(policy.load(srv.rules), led, now())
    finally:
        led.db.close()


def test_the_api_reads_the_signed_in_persons_inbox_and_mand_admin_says_where_it_is(team, repo):  # noqa: F811
    team_seed(team)
    h, _ = sign_in(team, "tok-ann")
    status, _, data = call(team, "GET", "/api/inbox", headers=h)
    assert status == 200 and data["person"] == OWNER and data["counts"]["now"] == 15
    h, _ = sign_in(team, "tok-bo")
    assert call(team, "GET", "/api/inbox", headers=h)[2]["person"] == "bo"
    assert call(team, "GET", "/api/inbox")[0] == 401                          # signed out
    import threading
    laptop = admin.serve(repo, 0, token="t0ken", announce=lambda _: None)
    threading.Thread(target=laptop.serve_forever, daemon=True).start()
    try:
        status, _, data = call(laptop, "GET", "/api/inbox", headers={"X-Mand-Token": "t0ken"})
        assert (status, data["error"]) == (404, "Inbox reads your ledger, on your stack's page, where you sign in "
                                                "with Multica. Here, mand admin shows your rules only.")
    finally:
        laptop.shutdown()
        laptop.server_close()


def test_each_section_of_the_inbox_is_its_own_read_and_an_issues_items_are_read_alone(team):
    """STK-5472: the Inbox's one kept read served in its sections, each at its own route: what waits for you with the
    counts of every section, what settles on its own, what ran from the page and your deputy's; with `?issue=`, one
    issue's items alone with the counts whole, which the page patches into the list it holds (lib/events.ts)."""
    team_seed(team)
    h, _ = sign_in(team, "tok-ann")
    now_ = call(team, "GET", "/api/inbox", headers=h)[2]
    assert not {"settles", "coming", "ran"} & set(now_) and set(now_["counts"]) == {"now", "settles", "ran"}
    settles = call(team, "GET", "/api/inbox-settles", headers=h)[2]
    assert set(settles) == {"settles", "coming", "settles_line", "as_of", "reading"}
    assert len(settles["settles"]) == now_["counts"]["settles"]
    assert set(call(team, "GET", "/api/inbox-ran", headers=h)[2]) == {"ran", "as_of", "reading"}
    assert call(team, "GET", "/api/inbox-deputy", headers=h)[2]["deputy"] is None          # Ann has no deputy here
    issue = now_["now"][0]["issue"]
    alone = call(team, "GET", f"/api/inbox?issue={issue}", headers=h)[2]
    assert [i["id"] for i in alone["now"]] == [i["id"] for i in now_["now"] if i["issue"] == issue]
    assert alone["counts"] == now_["counts"]


def test_not_now_on_a_step_is_its_persons_alone_and_mand_admin_says_where_it_is(team, repo):  # noqa: F811
    team_seed(team)
    bo, _ = sign_in(team, "tok-bo")
    status, _, data = call(team, "POST", "/api/step", {"step": "WX-25", "hours": 4}, headers=bo)
    assert (status, data["error"]) == (403, f"WX-25 is a step for {OWNER}, so nothing was recorded. Only they can "
                                            "say not now on it.")
    ann, _ = sign_in(team, "tok-ann")
    assert call(team, "POST", "/api/step", {"step": "WX-25", "hours": "4"}, headers=ann)[2]["error"] == \
        "Send the step and how many hours."
    assert call(team, "POST", "/api/step", {"step": "WX-25", "hours": 2}, headers=ann)[0] == 409
    status, _, data = call(team, "POST", "/api/step", {"step": "wx-25", "hours": 4}, headers=ann)
    assert status == 200 and data["step"] == "WX-25" and data["says"].startswith("WX-25 is out of your Inbox until ")
    assert data["says"].endswith(". Its due time still counts.")
    items = call(team, "GET", "/api/inbox", headers=ann)[2]["now"]
    assert "WX-25" not in {i["issue"] for i in items} and "WX-17" in {i["issue"] for i in items}
    import threading
    laptop = admin.serve(repo, 0, token="t0ken", announce=lambda _: None)
    threading.Thread(target=laptop.serve_forever, daemon=True).start()
    try:
        status, _, data = call(laptop, "POST", "/api/step", {"step": "WX-25", "hours": 4},
                               headers={"X-Mand-Token": "t0ken"})
        assert (status, data["error"]) == (403, "Not now on a step is said on your stack's page, where you sign in "
                                                "with Multica. Here, mand admin shows your rules only.")
    finally:
        laptop.shutdown()
        laptop.server_close()


def test_run_on_a_step_is_offered_while_its_persons_runner_watches_and_its_reply_shows_when_it_lands(team):
    """Run from the page (STK-4844): offered only to the step's own person while their runner watches (core.steps
    `watching`), kept as the mark their runner takes as their yes; the runner's word on it shows on the step once it
    lands, and, once the step closed, among what ran."""
    team_seed(team)
    ann, _ = sign_in(team, "tok-ann")

    def wx17() -> dict:
        return next(i for i in call(team, "GET", "/api/inbox", headers=ann)[2]["now"] if i["issue"] == "WX-17")
    assert wx17()["acts"][0]["off"].startswith("Run shows here while your runner watches")
    status, _, data = call(team, "POST", "/api/step-run", {"step": "WX-17"}, headers=ann)
    assert status == 409 and data["error"].startswith("Your runner is not watching, so nothing was asked.")
    led = SQLiteLedger(team.ledger)
    try:
        steps.keep_watching(led, OWNER, "ann-laptop", now())
    finally:
        led.db.close()
    run = wx17()["acts"][0]
    assert (run["label"], run["run"], run["runner"]) == ("Run", "WX-17", "ann-laptop")
    assert run["does"].startswith("Your runner on ann-laptop runs this command, as if you typed yes there.")
    assert wx17()["sends"] is None and "attaches" not in run["does"]
    led = SQLiteLedger(team.ledger)
    try:                                        # a step that sends files back names them on its card and in its Run
        row = led.get("board:WX-17")
        row.data["returns"] = "volume.json, ~/out/sets.csv"
        led.put(row)
    finally:
        led.db.close()
    sends = "After a run that worked, your runner attaches `volume.json` and `~/out/sets.csv` to " \
            f"{wx17()['sub'].split(':')[0].removeprefix('For ')}. Nothing else it makes or prints leaves your machine."
    assert wx17()["sends"] == sends and wx17()["acts"][0]["does"].endswith(" " + sends)
    led = SQLiteLedger(team.ledger)
    try:
        row = led.get("board:WX-17")
        row.data.pop("returns")
        led.put(row)
    finally:
        led.db.close()
    bo, _ = sign_in(team, "tok-bo")
    assert call(team, "POST", "/api/step-run", {"step": "WX-17"}, headers=bo)[0] == 409       # bo's runner: not there
    assert call(team, "POST", "/api/step-run", {}, headers=ann)[2]["error"] == "Send the step."
    status, _, data = call(team, "POST", "/api/step-run", {"step": "wx-17"}, headers=ann)
    assert status == 200 and data["step"] == "WX-17"
    assert data["says"] == "Run asked on WX-17. Your runner on ann-laptop runs it on its next look, and its reply " \
                           "shows here. It lapses in 10 minutes if your runner has not taken it."
    asked = wx17()["acts"][0]
    assert asked["asked_at"] and asked["said"].startswith("You pressed Run at ") and asked["withdraw"] == "Take back"
    assert asked["said"].endswith(" if your runner has not taken it.") and "It lapses at " in asked["said"]
    # its person takes it back (review of STK-4844, 4); another person cannot, and there is nothing to take back twice
    status, _, data = call(team, "POST", "/api/step-run", {"step": "WX-17", "withdraw": True}, headers=bo)
    assert status == 403 and data["error"].endswith("so only they take it back.")
    status, _, data = call(team, "POST", "/api/step-run", {"step": "WX-17", "withdraw": True}, headers=ann)
    assert (status, data["says"]) == (200, "You took back your Run on WX-17. Nothing runs.")
    assert "asked_at" not in wx17()["acts"][0]
    assert call(team, "POST", "/api/step-run", {"step": "WX-17", "withdraw": True}, headers=ann)[0] == 409
    assert call(team, "POST", "/api/step-run", {"step": "WX-17"}, headers=ann)[0] == 200
    led = SQLiteLedger(team.ledger)
    try:
        assert list(steps.runs_asked(led, OWNER, now())) == ["WX-17"]
        steps.take_run(led, "WX-17", OWNER, "ann-laptop", now())
    finally:
        led.db.close()
    running = wx17()["acts"][0]                 # taken: running, not offered again (STK-5034)
    assert running["label"] == "Running" and "run" not in running
    assert running["off"].startswith("Your runner on ann-laptop took it at ") and running["off"].endswith(
        " and is running it now. Its reply shows here when it ends.")
    led = SQLiteLedger(team.ledger)
    try:
        steps.ran(led, "WX-17", OWNER, "ann-laptop", now(), "ok", 0, True)
    finally:
        led.db.close()
    item = wx17()
    assert "run" in item["acts"][0] and "asked_at" not in item["acts"][0]       # Run again is offered
    said = next(n for n in item["notes"] if n.startswith(inbox.RAN_NOTE))
    assert said.startswith(inbox.RAN_NOTE + "Ran on ann-laptop at ") and said.endswith(
        ": exit code 0, and its output contained the expected text. It replied `done`, and WX-17 closes on "
        "Mandately's next pass.")
    led = SQLiteLedger(team.ledger)
    try:
        row = led.get("board:WX-17")
        row.closed = row.updated = now()
        led.put(row)
    finally:
        led.db.close()
    data = current(team, "/api/inbox", headers=ann)[2]
    assert "WX-17" not in {i["issue"] for i in data["now"]} and data["counts"]["ran"] == 1    # the section's link says it
    data = current(team, "/api/inbox-ran", headers=ann)[2]                  # What ran is a read of its own (STK-5472)
    assert [(r["issue"], r["result"]) for r in data["ran"]] == [("WX-17", "ok")]
    assert data["ran"][0]["says"].endswith("It replied `done`, and WX-17 closed.")
    card = data["ran"][0]                       # the feed's card (the owner's look, 2026-12-05)
    assert (card["kind"], card["tag"], card["tone"], card["acts"]) == ("ran", "Ran", "step", [
        {"label": "Open on the board", "open": "WX-17"}])
    assert card["text"] == "Exit code 0, and its output contained the expected text. It replied `done`, and WX-17 closed."
    assert card["age"].startswith("on ann-laptop at ") and card["rule"] == {"file": "core/steps.py", "key": "RAN_KEEP"}


def test_the_runners_word_on_a_run_reads_as_a_person_reads_it():
    pol_ = policy.load(Path(__file__).parent.parent / "src/mandately/packs/default")
    at = datetime(2026, 12, 4, 14, 2, tzinfo=timezone.utc)
    says = lambda **r: inbox.ran_says({"at": at, "runner": "lap", **r}, "WX-7", "saved", pol_)    # noqa: E731
    assert says(result=steps.LAPSED, runner=None, why=steps.LAPSED_WHY) == (
        "Not run: your runner did not take it within 10 minutes, so it lapsed, at 14:02 on 4 December. Press Run "
        "again while your runner watches.")
    assert says(result="ok", exit=0, matched=None) == "Ran on lap at 14:02 on 4 December: exit code 0. It replied " \
                                                       "`saved`, and WX-7 closes on Mandately's next pass."
    assert says(result="failed", exit=2, matched=False) == (
        "Ran on lap at 14:02 on 4 December: exit code 2, and its output did not contain the expected text. It replied "
        "`Not done`, so WX-7 stays open: fix what it checks, then press Run again.")
    closed = lambda **r: inbox.ran_says({"at": at, "runner": "lap", **r}, "WX-7", "saved", pol_, closed=True)  # noqa: E731
    assert closed(result="ok", exit=0, matched=True).endswith("It replied `saved`, and WX-7 closed.")
    assert closed(result="failed", exit=255, matched=True).endswith(
        "exit code 255, and its output contained the expected text. It did not work, and WX-7 is closed.")
    card = lambda **r: inbox.ran_outcome({"at": at, "runner": "lap", **r}, "WX-7", "saved")    # noqa: E731
    assert card(result="ok", exit=0, matched=True) == (
        "Ran", "step", "Exit code 0, and its output contained the expected text. It replied `saved`, and WX-7 closed.")
    assert card(result="failed", exit=2, matched=None) == ("Did not work", "prob", "Exit code 2. It did not work, and "
                                                                                     "WX-7 is closed.")
    assert card(result=steps.LAPSED, why=None) == ("Not run", "prob", "Your runner did not take it within 10 minutes, "
                                                                       "so it lapsed.")
    assert says(result="refused", why="the shell cannot read its command (unexpected EOF)") == \
        "Not run on lap at 14:02 on 4 December: the shell cannot read its command (unexpected EOF). Check the step, " \
        "then press Run again."
    assert says(result="unposted", exit=0, matched=True, why="your board connection does not post yet").endswith(
        "Its reply was not posted: your board connection does not post yet.")
    # a run that exited well and did not work: the files its step sends back (runner/person.py `collect`)
    assert says(result="failed", exit=0, matched=True, why="it made no `out.json`") == (
        "Ran on lap at 14:02 on 4 December: exit code 0, and its output contained the expected text, but it made no "
        "`out.json`. It replied `Not done`, so WX-7 stays open: fix what it checks, then press Run again.")
    assert card(result="failed", exit=0, matched=None, why="it made no `out.json`")[2].startswith(
        "Exit code 0, but it made no `out.json`. It did not work")
    assert inbox.failed_says({"at": at, "runner": "lap", "result": "failed", "exit": 0, "matched": None,
                              "why": "it made no `out.json`"}, "WX-7", pol_).startswith(
        "Ran on lap at 14:02 on 4 December: exit code 0, but it made no `out.json`. WX-7 stays open")


def test_a_steps_last_run_that_did_not_work_stands_out_on_it_past_the_runners_24_hours_while_its_finding_is_open():
    """STK-4909's run failed at 21:46 on 5 December and the step stayed on its person's Needs you; the runner's word on
    it shows for 24 hours (core.steps RAN_KEEP). A run that did not work is no muted note: it is the step's `failed`
    box, which the page draws so it stands out, and which says to run the command in their own terminal to see what it
    printed, since the output never leaves their machine (the owner's decision of 2026-12-06). While the watch's
    `failed_steps` finding on it is open (core.health), the box stays past those 24 hours."""
    pol_ = policy.load(Path(__file__).parent.parent / "src/mandately/packs/default")
    led, at = SQLiteLedger(), datetime(2026, 12, 5, 21, 46, tzinfo=timezone.utc)
    led.put(Row(id="board:WX-7", kind="step", state="opened", opened=at - timedelta(hours=1), updated=at,
                data={"request": "WX-1", "person": OWNER, "command": "py-spy record -o watch.svg", "reply": "done"}))
    steps.ran(led, "WX-7", OWNER, "lap", at, "failed", 1, None)
    item = {"kind": "step", "issue": "WX-7", "command": "py-spy record -o watch.svg", "reply": "done", "notes": [],
            "acts": [{"label": "Run", "off": inbox.RUN_OFF}, {"label": "Not now", "later": []}]}

    def shown(now: datetime) -> tuple[list[str], dict | None]:
        got = inbox.run_state(item, pol_, led, OWNER, now)
        return [n for n in got["notes"] if n.startswith(inbox.RAN_NOTE)], got["failed"]
    assert shown(at + timedelta(hours=1)) == ([], {
        "title": "Its last run did not work",
        "says": "Ran on lap at 21:46 on 5 December: exit code 1. It replied `Not done`, so WX-7 stays open: fix what "
                "it checks, then press Run again.",
        "see": "To see what it printed, run the command in your own terminal. The output stays on your machine."})
    later = at + steps.RAN_KEEP + timedelta(hours=1)
    assert shown(later) == ([], None)                           # no finding: nothing past the 24 hours
    rid = health.finding_id("failed_steps", "board:WX-7")
    led.put(Row(id=rid, kind="finding", state="verifying", opened=at, updated=at,
                data={"kind": "failed_steps", "subject": "board:WX-7", "since": at.isoformat()}))
    assert shown(later)[1]["says"] == "Ran on lap at 21:46 on 5 December: exit code 1. WX-7 stays open until its " \
                                      "command is fixed and it runs again."
    steps.ran(led, "WX-7", OWNER, "lap", at + timedelta(minutes=5), "failed", 0, False)
    led.set_mark(steps.RAN + "WX-7", None)
    assert shown(later)[1]["says"].endswith("exit code 0, and its output did not contain the expected text. WX-7 "
                                            "stays open until its command is fixed and it runs again.")
    assert shown(later)[1]["see"] == inbox.SEE_OUTPUT
    row = led.get(rid)
    row.closed, row.state = later, "resolved"
    led.put(row)
    assert shown(later) == ([], None)
    steps.ran(led, "WX-7", OWNER, "lap", later, "ok", 0, None)  # a run that worked: a note, as ever, and no box
    assert shown(later + timedelta(minutes=1))[1] is None and len(shown(later + timedelta(minutes=1))[0]) == 1


def test_a_run_its_runner_took_says_running_until_its_reply_lands_and_one_its_runner_stopped_seeing_says_so():
    """STK-5034 (2026-12-06): its runner took the Run and its command ran 10 minutes, while the step offered Run as if
    nobody had pressed it. A taken Run (core.steps TAKEN) is Running, off, with where and since when, and no box for
    an earlier run; one its runner has not seen within RUNNER_FRESH says it stopped before it replied, and Run is
    offered again while the runner watches. Its reply, a new Run and the step's close each end it."""
    pol_ = policy.load(Path(__file__).parent.parent / "src/mandately/packs/default")
    led, at = SQLiteLedger(), datetime(2026, 12, 6, 11, 6, tzinfo=timezone.utc)
    led.put(Row(id="board:WX-7", kind="step", state="opened", opened=at - timedelta(hours=1), updated=at,
                data={"request": "WX-1", "person": OWNER, "command": "docker system df", "reply": "done"}))
    steps.ran(led, "WX-7", OWNER, "lap", at - timedelta(minutes=30), "failed", 1, None)     # an earlier run's box
    item = {"kind": "step", "issue": "WX-7", "command": "docker system df", "reply": "done", "notes": [],
            "acts": [{"label": "Run", "off": inbox.RUN_OFF}, {"label": "Not now", "later": []}]}

    def shown(now: datetime) -> tuple[dict, list[str], dict | None]:
        steps.keep_watching(led, OWNER, "lap", now)
        got = inbox.run_state(item, pol_, led, OWNER, now)
        return got["acts"][0], [n for n in got["notes"] if n.startswith(inbox.RAN_NOTE)], got["failed"]
    assert shown(at)[2]["title"] == inbox.FAILED_TITLE
    steps.take_run(led, "wx-7", OWNER, "lap", at)
    assert shown(at + timedelta(minutes=1)) == ({"label": "Running", "off": "Your runner on lap took it at 11:06 on 6 "
                                                 "December and is running it now. Its reply shows here when it ends."},
                                                [], None)
    steps.keep_running(led, "bo", {"WX-7"}, at + timedelta(minutes=9))         # another person's runner: not this
    run, notes, failed = shown(at + timedelta(minutes=10))
    assert run["run"] == "WX-7" and failed["title"] == inbox.FAILED_TITLE
    assert notes == [inbox.RAN_NOTE + "Took it on lap at 11:06 on 6 December and stopped before it replied, so "
                     "nothing says how it ended. Check what the command does before you run it again."]
    steps.keep_running(led, OWNER, {"wx-7"}, at + timedelta(minutes=10))       # a look that still runs it
    assert shown(at + timedelta(minutes=11))[0]["label"] == "Running"
    steps.ran(led, "WX-7", OWNER, "lap", at + timedelta(minutes=12), "ok", 0, None)
    assert steps.runs_taken(led, OWNER, at + timedelta(minutes=12)) == {}
    run, notes, failed = shown(at + timedelta(minutes=13))
    assert run["run"] == "WX-7" and failed is None and notes[0].startswith(inbox.RAN_NOTE + "Ran on lap at 11:18")
    steps.take_run(led, "WX-7", OWNER, "lap", at + timedelta(minutes=20))
    steps.expire(led, at + timedelta(minutes=21))                              # open and seen: kept
    assert list(steps.runs_taken(led, OWNER, at + timedelta(minutes=21))) == ["WX-7"]
    steps.expire(led, at + timedelta(minutes=20) + steps.RAN_KEEP)             # unseen for a day: gone
    assert steps.runs_taken(led, OWNER, at + timedelta(days=2)) == {}
    steps.take_run(led, "WX-7", OWNER, "lap", at + timedelta(minutes=30))
    row = led.get("board:WX-7")
    row.closed = at + timedelta(minutes=31)
    led.put(row)
    steps.expire(led, at + timedelta(minutes=32))                              # its step closed: gone
    assert steps.runs_taken(led, OWNER, at + timedelta(minutes=32)) == {}


def test_the_inbox_is_built_so_the_session_names_its_switched_off_controls_instead(team):
    _, _, data = call(team, "POST", "/api/sign-in", {"token": "tok-ann"})
    assert "inbox" not in data["not_built"] and "step_answer" not in data["not_built"]     # a step's answer: built
    assert "release_edit" not in data["not_built"]                           # built (STK-3073)
    assert "rerun" not in data["not_built"]                                  # built (STK-3111)
    assert "ask_retry" not in data["not_built"]                               # Try again now is built (STK-3112)


def retry(srv, h, ask=RETRY) -> tuple[int, dict]:
    status, _, data = call(srv, "POST", "/api/ask-retry", {"ask": ask}, headers=h)
    return status, data


def test_try_again_now_posts_the_ask_once_or_says_why_the_board_refused_it_and_keeps_it(team):
    team_seed(team)
    h, _ = sign_in(team, "tok-ann")
    assert retry(team, h) == (503, {"error": "The watch has not reached your board yet, so nothing was posted. "
                                             "Mandately tries again on its next pass."})
    team.board = board = Posting()
    board.refuse = True
    assert retry(team, h) == (200, {"ask": RETRY, "issue": "WX-23", "outcome": "refused", "text": REFUSED})
    item = by_id(call(team, "GET", "/api/inbox", headers=h)[2]["now"], "WX-23")
    assert {"label": "Try again now", "retry": RETRY} in item["acts"] and board.posted == []

    board.refuse = False
    status, data = retry(team, h)
    assert (status, data["outcome"]) == (200, "posted") and re.fullmatch(POSTED, data["text"]), data["text"]
    assert board.posted == [("WX-23", [OWNER])]
    item = by_id(call(team, "GET", "/api/inbox", headers=h)[2]["now"], "WX-23")
    assert item["notes"] == [] and not any("retry" in a for a in item["acts"])      # no longer shown as unposted
    assert retry(team, h)[1]["text"] == "Already posted on WX-23. Nothing was posted again."     # a second press
    led = SQLiteLedger(team.ledger)
    try:                                                    # the watch's next pass, with the board's asks on
        at = now()
        res = watch.run_once(policy.load(team.rules), led, board, start=at - timedelta(minutes=5), now=at,
                             control_issue=CONTROL, writes=policy.Writes(asks=True))
    finally:
        led.db.close()
    assert [p for p in board.posted if p[0] == "WX-23"] == [("WX-23", [OWNER])] and res.unposted == []


def test_the_pass_posts_first_and_try_again_now_then_posts_nothing(team):
    team_seed(team)
    team.board = board = Posting()
    led = SQLiteLedger(team.ledger)
    try:
        at = now()
        watch.run_once(policy.load(team.rules), led, board, start=at - timedelta(minutes=5), now=at,
                       control_issue=CONTROL, writes=policy.Writes(asks=True))
    finally:
        led.db.close()
    assert [p for p in board.posted if p[0] == "WX-23"] == [("WX-23", [OWNER])]
    h, _ = sign_in(team, "tok-ann")
    assert retry(team, h)[1]["outcome"] == "done"
    assert [p for p in board.posted if p[0] == "WX-23"] == [("WX-23", [OWNER])]


def test_try_again_now_waits_for_the_watchs_pass_and_is_for_the_people_the_ask_is_for(team):
    import threading
    team_seed(team)
    team.board = board = Posting()
    h, _ = sign_in(team, "tok-bo")
    assert retry(team, h) == (403, {"error": f"This ask is for {OWNER}, so only they can try it again."})
    assert retry(team, h, "board:WX-23/asks/nothing")[0] == 404
    h, _ = sign_in(team, "tok-ann")
    team.writes = policy.Writes(intake=True)                                 # the rules keep the board's asks off
    assert retry(team, h)[1]["text"] == ("Your rules keep the board's writes for asks off (`writes` in "
                                         "connections.yml), so nothing was posted. It stays here.")
    team.writes = None
    got = []
    with team.lock:                                                           # a pass holds the lock
        t = threading.Thread(target=lambda: got.append(retry(team, h)))
        t.start()
        t.join(0.5)
        assert t.is_alive() and board.posted == []
    t.join(5)
    assert got[0][1]["outcome"] == "posted" and board.posted == [("WX-23", [OWNER])]


# --- the page in a browser: every control fired ---------------------------------------------------------------------------
def say(box, label: str, issue: str, does: str | None = None, target: str | None = None) -> None:
    """Click a word's button, check its question, confirm, and see it recorded."""
    box.get_by_role("button", name=label, exact=True).first.click()
    q = box.locator(".confirm .q").inner_text()
    assert re.match(rf"Say .+ on {target or issue}\? ", q), q
    if does:
        assert does in q, q
    box.locator(".confirm").get_by_role("button", name=label, exact=True).click()
    said = word_said(box.page, box)
    assert re.fullmatch(rf"You said .+ on {target or issue} at \d\d:\d\d\. Mandately records it on its next pass\.", said), said


@pytest.mark.parametrize("width", [1280, 390])
def test_the_inbox_fires_every_control_and_names_the_issue_of_each_switched_off_one(team, browser, width):
    team_seed(team)
    team.board = board = Posting()
    page = _signed_in(team, browser, width)
    page.context.grant_permissions(["clipboard-read", "clipboard-write"])
    try:
        _menu(page)                                                           # a phone's menu, behind Menu
        menu = page.locator(".side [data-view='area:inbox'] .count")
        menu.wait_for()
        assert menu.text_content() == "15 need you"                           # the count beside Inbox, a badge
        assert menu.evaluate("e => e.firstChild.textContent") == "15"         # of its number, its words read aloud
        _view(page, "area:inbox")
        box = page.locator("[data-inbox]")
        box.locator("[data-need]").first.wait_for()
        tabs = box.locator("[data-tab]")
        assert tabs.evaluate_all("els => els.map((e) => [e.dataset.tab, e.getAttribute('aria-current')])") == [
            ["now", "page"], ["settles", None], ["forming", None], ["ran", None]]     # the sections' links, each an address
        assert " ".join(tabs.nth(0).inner_text().split()) == "Blocked until you answer 15"
        kinds = box.locator("[data-need]").evaluate_all("els => els.map((e) => e.dataset.kind)")
        assert kinds[:3] == ["ship_failed", "signin", "go"]                   # ranked: problems, then what blocks most
        assert len(kinds) == 5 and box.locator("[data-show-all]").inner_text() == "Show all 15"   # the first 5 at rest
        show_all(box)
        assert box.locator("[data-need]").count() == 15
        need = lambda key: box.locator("[data-need]", has=page.locator(f"[data-issue='{key}']")).first  # noqa: E731
        assert need("WX-8").locator("[data-rank]").inner_text() == "blocks 2 issues"
        assert need("WX-8").locator(".klass").inner_text() == "what users see (C)"     # its name, then its letter
        assert need("WX-8").locator("[data-issue]").get_attribute("href") == \
            "https://multica.example/wexby/issues/WX-8"

        say(need("WX-8").locator("[data-word=go]"), "Go", "WX-8", "It merges once the merge check passes.")
        say(need("WX-8").locator("[data-word=hold]"), "Hold", "WX-8")
        say(need("WX-15").locator("[data-word=widen]"), "Widen", "WX-15")
        say(need("WX-15").locator("[data-word='keep it out']"), "Keep it out", "WX-15")
        say(need(CONTROL).locator("[data-word=debt]"), "Debt", CONTROL)
        say(need(CONTROL).locator("[data-word=project]"), "Project", CONTROL)
        grown = need("WX-16")
        assert grown.locator("[data-missing]").inner_text() == "Say how many more agent runs, such as 6."
        grown.get_by_label("More agent runs for WX-16").fill("6")
        say(grown.locator("[data-word='appetite 6']"), "Allow 6 more", "WX-16", "WX-16 gets 6 more agent runs")
        say(grown.locator("[data-word=release]"), "Release", "WX-16")
        ship = need("WX-7")
        say(ship.locator("[data-word=rollback]"), "Roll back", "WX-7", "puts back the deploy before it")
        say(ship.locator("[data-word=rollforward]"), "Roll forward", "WX-7")
        say(need("WX-10").locator("[data-word=release]"), "Release", "WX-10", "starts, within its consent")
        say(need("WX-11").locator("[data-word=hold]"), "Hold", "WX-11")
        say(box.locator("[data-batch] [data-word=release]"), "Release 3", "WX-10",
            "One release naming WX-10, WX-11 and WX-12", target="3 issues")

        signin = need("WX-18")                                                 # a problem: its fix, shown and hidden
        assert signin.locator("[data-fix]").count() == 0                       # The steps: the kit's Fold, closed
        steps = signin.get_by_role("button", name="The steps", exact=True)
        steps.click()
        assert "claude setup-token" in signin.locator("[data-fix]").inner_text()
        steps.click()
        assert signin.locator("[data-fix]").count() == 0
        rerun_box = signin.locator("[data-rerun='WX-18']")                    # Rerun: asks first, then is kept as you
        rerun_box.get_by_role("button", name="Rerun", exact=True).click()
        assert rerun_box.locator(".confirm .q").inner_text() == ("Rerun WX-18 now? Mandately checks the sign-in first, "
                                                                 "and the run starts only if Claude answers.")
        rerun_box.locator(".confirm").get_by_role("button", name="Cancel").click()
        assert rerun_box.locator(".confirm").count() == 0
        rerun_box.get_by_role("button", name="Rerun", exact=True).click()
        rerun_box.locator(".confirm").get_by_role("button", name="Rerun", exact=True).click()
        # A toast says it, and Rerun stays, off, with the sentence as its description, as a word's does, until the
        # next read the stack pushes draws no Rerun (a rerun waits) and the ask as the problem's note in the same
        # sentence. Which one a test sees is when the push lands, so it reads either (B's shard 2, under load).
        page.locator(".toast", has_text="You asked for a rerun of WX-18 at ").first.wait_for()
        asked = signin.locator("[data-rerun='WX-18'] [data-rerun-said], [data-note]").filter(
            has_text=re.compile(r"^You asked for a rerun")).first
        asked.wait_for(state="attached")
        assert re.fullmatch(r"You asked for a rerun of WX-18 at \d\d:\d\d on \d+ \w+\. It starts once the setup check "
                            r"on the daemon's machine proves the sign-in\.", asked.text_content()), asked.text_content()
        assert signin.locator("[data-rerun='WX-18'] button:enabled").count() == 0         # nothing more to ask there
        led = SQLiteLedger(team.ledger)
        try:
            assert [(t.rule, t.actor) for t in led.transitions("board:WX-18") if t.rule.startswith("rerun.")] == [
                ("rerun.asked", OWNER)]
        finally:
            led.db.close()
        step = need("WX-17")                                                   # a step: the runner, copied
        step.locator("[data-copy]").click()
        step.get_by_role("button", name="Copied").wait_for()
        assert page.evaluate("navigator.clipboard.readText()") == STEP_COMMAND      # the command whole, no prompt
        assert STEP_COMMAND in step.inner_text()
        off = step.locator("button[data-off]")                  # its Run, while no runner of hers watches, off
        assert off.inner_text() == "Run" and off.is_disabled()               # and why, in the box, as its description
        assert "Run shows here while your runner watches" in step.locator(f"#{off.get_attribute('aria-describedby')}").inner_text()
        say(need("WX-25").locator("[data-word=done]"), "Done", "WX-25",       # no command: Done is a word here
            "WX-25 closes on Mandately's next pass, as the same reply on the board closes it.")
        later = step.locator("[data-later]")                                   # Not now: until a time you choose
        later.get_by_role("button", name="Not now", exact=True).click()
        later.get_by_label("How long WX-17 stays out of your Inbox").select_option("4")
        q = later.locator(".confirm .q").inner_text()
        assert re.fullmatch(r"Take WX-17 out of your Inbox until \d\d:\d\d on \d+ \w+\? Its due time still counts\.",
                            q), q
        later.locator(".confirm").get_by_role("button", name="Not now", exact=True).click()
        note = box.locator("[data-in-note]")
        note.wait_for()
        assert re.fullmatch(r"WX-17 is out of your Inbox until \d\d:\d\d on \d+ \w+\. Its due time still counts\.",
                            note.inner_text()), note.inner_text()
        box.locator("[data-need]", has=page.locator("[data-issue='WX-17']")).wait_for(state="detached")
        assert " ".join(tabs.nth(0).inner_text().split()) == "Blocked until you answer 14"
        unposted = need("WX-23")                                               # an ask the board did not take
        board.refuse = True
        unposted.locator("[data-retry]").click()
        said = unposted.locator("[data-retried=refused]")
        said.wait_for()
        assert said.inner_text() == REFUSED and board.posted == []
        assert unposted.locator("[data-note]").inner_text().startswith("Your board did not take this ask")
        board.refuse = False
        unposted.get_by_role("button", name="Try again now").click()
        said = unposted.locator("[data-retried=posted]")
        said.wait_for()
        assert re.fullmatch(POSTED, said.inner_text()), said.inner_text()
        assert unposted.locator("[data-retry]").count() == 0 and unposted.locator("[data-note]").count() == 0
        assert board.posted == [("WX-23", [OWNER])]
        assert need("WX-10").locator("[data-edit-form=WX-10]").is_enabled()   # Edit opens the Planner's form
        for key in ("WX-19", "WX-21", "WX-22"):                                # what is answered on the board
            assert need(key).locator(f"a[data-open='{key}']").get_attribute("href") == \
                f"https://multica.example/wexby/issues/{key}"
        assert [(s.ref, s.text) for s in kept(team)] == [
            ("WX-8", "go"), ("WX-8", "hold"), ("WX-15", "widen"), ("WX-15", "keep it out"), (CONTROL, "debt"),
            (CONTROL, "project"), ("WX-16", "appetite 6"), ("WX-16", "release"), ("WX-7", "rollback"),
            ("WX-7", "rollforward"), ("WX-10", "release"), ("WX-11", "hold"), ("WX-10", "release WX-10 WX-11 WX-12"),
            ("WX-25", "done")]
        assert {s.actor for s in kept(team)} == {OWNER}

        tabs.nth(1).click()                                                    # settles on its own
        assert box.locator("[data-settles-line]").inner_text() == "1 item settles on its own. None needs you."
        assert need("WX-14").locator("[data-rank]").inner_text() == "once WX-8 closes"
        assert need("WX-14").locator("a[data-open='WX-14']").count() == 1
        tabs.nth(2).click()                                                    # the rules forming (STK-3074)
        box.locator("[data-forming-none]").wait_for()
        assert tabs.nth(2).get_attribute("aria-current") == "page"
        tabs.nth(0).click()
        box.locator("[data-asks-setup] [data-open-file]").click()             # how asks reach you: the rules file
        page.wait_for_selector("[data-main][data-shown='file:lifecycle.yml']")
        assert page.evaluate("location.pathname") == "/settings/files/lifecycle.yml"
        _view(page, "area:inbox")
        box.locator("[data-in-read]").click()                                  # read again
        box.locator("[data-need]").first.wait_for()
        need("WX-18").locator("[data-note]").wait_for()                        # the rerun waits for the setup check
        assert need("WX-18").locator("[data-note]").inner_text().endswith(
            "It starts once the setup check on the daemon's machine proves the sign-in.")
        assert need("WX-18").locator("[data-rerun]").count() == 0

        watch_pass(team)                                                       # the pass closes the agent's ask
        box.locator("[data-in-read]").click()                                  # and the step answered here
        box.locator("[data-need]", has=page.locator("[data-issue='WX-15']")).wait_for(state="detached")
        box.locator("[data-need]", has=page.locator("[data-issue='WX-25']")).wait_for(state="detached")
        assert page.evaluate("document.documentElement.scrollWidth") <= width
        assert page.errors == []
    finally:
        page.close()


def test_a_word_given_while_a_read_is_on_its_way_stays_given(team, browser):
    """A read asked before a word is kept (Read again, or readAgain's) answered after it: the Inbox drew the word as a
    button again and its "You said" went (STK-3765: CI's two status timeouts on this page, 2026-11-13). The page reads
    again instead, and the stack's answer says the word given and waiting for its pass, after any redraw."""
    team_seed(team)
    team.board = Posting()
    page = _signed_in(team, browser)
    try:
        _view(page, "area:inbox")
        box = page.locator("[data-inbox]")
        box.locator("[data-need]").first.wait_for()
        held = []
        page.route("**/api/inbox*", lambda r: r.continue_() if held else held.append(r))
        box.locator("[data-in-read]").click()                                  # its answer held
        go = box.locator("[data-need]", has=page.locator("[data-issue='WX-8']")).first.locator("[data-word=go]")
        say(go, "Go", "WX-8")
        _until(lambda: page.wait_for_timeout(20) or held, "the Inbox's read held on its way")
        held[0].continue_()
        page.unroute("**/api/inbox*")
        page.locator("[data-in-read]").click()                                 # a redraw from a read asked after
        box.locator("[data-need]").first.wait_for()
        assert re.fullmatch(r"You said go on WX-8 at \d\d:\d\d\. Mandately records it on its next pass\.",
                            word_said(page, go, toast=False))
    finally:
        page.close()


def test_a_reply_on_the_inbox_is_kept_as_the_person_who_gave_it(team, browser):
    team_seed(team)
    page = browser.new_page(viewport={"width": 1280, "height": 900})
    page.errors = []
    page.on("pageerror", lambda e: page.errors.append(str(e)))
    try:
        page.goto(team.url)
        page.fill("#mand-token", "tok-bo")
        page.click("button[type=submit]")
        page.wait_for_selector("[data-main][data-shown] .studio h1")
        _view(page, "area:inbox")
        box = page.locator("[data-need]", has=page.locator("[data-issue='WX-16']")).first
        box.wait_for()
        word = box.locator("[data-word=hold]")
        word.get_by_role("button", name="Hold", exact=True).click()
        word.locator(".confirm").get_by_role("button", name="Hold", exact=True).click()
        word_said(page, word)                                                   # Bo may hold: anyone people.yml names
        assert [(s.ref, s.text, s.actor) for s in kept(team)] == [("WX-16", "hold", "bo@wexby.test")]
        assert page.errors == []
    finally:
        page.close()


def test_mand_admin_on_a_laptop_says_where_the_inbox_is(repo, browser):  # noqa: F811
    import threading
    srv = admin.serve(repo, 0, token="t0ken", announce=lambda _: None)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    page = browser.new_page()
    try:
        page.goto(srv.url)
        page.wait_for_selector("[data-main][data-shown] .studio h1")
        menu_item(page, "area:inbox").click()                         # from Issues, its home, in the settings menu
        page.wait_for_selector("[data-main][data-shown='area:inbox'] .studio h1")
        assert page.locator("[data-main] [data-not-read]").first.inner_text() == "Not read yet: this comes from your stack."
        assert page.locator("[data-inbox]").count() == 0
    finally:
        page.close()
        srv.shutdown()
        srv.server_close()


def test_a_go_asked_on_the_control_issue_is_said_on_its_own_ask_issue_and_every_other_word_where_it_was(seeded):
    """STK-4471 (STK-4469): a change that names no issue has its go asked on the control issue, with an ask issue of its own. The
    merge check reads a go only there or on the pull request (core/gate.py `no_issue`), and on the control issue a `go`
    counts for nothing and a `hold` holds all work: both buttons go on the ask's own issue. Every other ask's words stay
    on their issue: a held change's go, the quiet period's own replies, a release."""
    pol, led, at = seeded
    asks.opened(asks.Ask(ref=CONTROL, needs="owner", who=[OWNER], what="Merging x/y#7 waits for the owner's go.",
                         why="1 path always needs the owner's go.", options=[("go", "it merges"), ("hold", "it waits")],
                         recommended="go", if_no_answer="it waits."),
                Event("board", "gate", at, CONTROL, BOT, {}, id="gate:x/y#7"), "sensitive.go_paths", "c-7",
                at - timedelta(minutes=5), led)
    row = led.get(f"board:{CONTROL}/asks/gate:x/y#7")
    row.data["child"] = "WX-40"
    led.put(row)
    d = read(pol, led, at)
    mine = next(i for i in d["now"] if i.get("child") == "WX-40")
    assert {w["word"]: w["issue"] for w in mine["words"]} == {"go": "WX-40", "hold": "WX-40"}
    assert {w["issue"] for w in by_id(d["now"], "WX-8")["words"]} == {"WX-8"}          # a held change's go: as it was
    quiet = next(i for i in d["now"] if i["issue"] == CONTROL and i["kind"] == "decide")
    assert {w["issue"] for w in quiet["words"]} == {CONTROL}                              # the control issue's own ask
    assert {w["issue"] for w in by_id(d["now"], "WX-16")["words"]} == {"WX-16"}


def test_an_options_number_reads_the_same_on_the_inbox_and_the_issue_page(seeded):
    """An `appetite <n>` option is read once (core.asks `counted`): the Inbox's Allow and the issue page's say the same,
    whatever its wording, and an option without a number is none."""
    pol, led, at = seeded
    row = next(r for r in led.rows(kind="ask") if r.refs == ["board:WX-16"])
    row.data["shape"]["options"][0] = ["appetite <n>", "WX-16 may take n more agent runs to finish, such as `appetite 4`"]
    led.put(row)
    page = next(a for a in issues.page(pol, led, "WX-16", at)["asks"])["appetite"]
    listed = by_id(read(pol, led, at)["now"], "WX-16")["appetite"]
    assert page == {"word": "appetite", "does": "WX-16 may take {n} more agent runs to finish."}
    assert {k: listed[k] for k in page} == page and listed["issue"] == "WX-16"
    assert asks.counted(("release", "WX-16 goes on")) is None


# --- your deputy (STK-4985) ---------------------------------------------------------------------------------------------
def test_your_deputy_shows_a_card_for_each_state_and_the_left_asks_own_card_says_why(tmp_path):
    """The Inbox's Your deputy tab: one feed card per ask that went to Ann's deputy, tagged by its state, newest first,
    each with the line that decided it, `hold` on a counted word and `Answer it` on the ask left for her, counting the
    asks left for her that still wait. The left ask's own card in Blocked until you answer says why in its box. Bea,
    who has no deputy, gets no tab."""
    from test_deputies import at, five_states
    pol, led, rows, on = five_states(tmp_path)
    found = inbox.data(pol, led, person="ann", control_issue=None, now=at(20))
    cards = found["deputy"]["items"]
    assert [(c["tag"], c["issue"], c["also"]) for c in cards] == [
        ("Set back", "WX-5", on["WX-5"]), ("Left for you", "WX-3", on["WX-3"]), ("Did not count", "WX-2", on["WX-2"]),
        ("Said release", "WX-1", on["WX-1"]), ("With your deputy", "WX-4", on["WX-4"])]
    assert found["deputy"]["count"] == 1
    assert [inbox.said(w) for w in ("changes: <what to fix>", "release", "phone button")] == \
        ["changes", "release", "phone button"]          # STK-5000's look: the option's word, not its template
    by = {c["issue"]: c for c in cards}
    assert by["WX-1"]["decided"] == "Counted under `scope: wx/api:src/*`."
    assert [(w["word"], w["issue"], w["does"]) for w in by["WX-1"]["words"]] == [
        ("hold", on["WX-1"], "Holds WX-1 and sets your deputy back until its row in people.yml changes.")]
    assert by["WX-2"]["decided"] == "It was said for other issues, which a deputy never does."
    assert by["WX-3"]["decided"] == "It needs her push."
    assert by["WX-3"]["checked"] == "Checked the consent and the diff." and by["WX-1"]["checked"] is None
    assert by["WX-3"]["acts"] == [{"label": "Open on the board", "open": on["WX-3"]},
                                  {"label": "Answer it", "answer": rows["WX-3"].id}]
    assert by["WX-4"]["decided"] is None and by["WX-4"]["words"] == [] and by["WX-5"]["words"] == []
    assert by["WX-5"]["decided"].startswith("An escape: ann's `hold` on") and by["WX-5"]["tone"] == "prob"
    assert all(c["text"] == f"{c['issue']} waits for a `release`." for c in cards)
    assert all(c["rule"]["file"] in ("people.yml", "core/deputies.py") for c in cards)
    (left,) = [i for i in found["now"] if i["id"] == rows["WX-3"].id]
    assert left["decided"] == "Your deputy left this for you: it needs her push."
    assert all(i["decided"] is None for i in found["now"] if i["id"] != rows["WX-3"].id)
    assert inbox.data(pol, led, person="bea", control_issue=None, now=at(20))["deputy"] is None
    # Hold only while the work is open: on closed work it would hold nothing (the owner's look of 2026-12-07)
    work = led.get("board:WX-1")
    led.put(dataclasses.replace(work, closed=at(16)))
    again = {c["issue"]: c for c in inbox.data(pol, led, person="ann", control_issue=None, now=at(20))["deputy"]["items"]}
    assert again["WX-1"]["tag"] == "Said release" and again["WX-1"]["words"] == []


def test_stk_5242_an_ask_to_ann_that_stayed_off_her_deputy_says_why_on_her_inbox(tmp_path):
    """The Inbox's card of an open ask that never went to its person's deputy says why in its box (cli/inbox.py
    `KEPT_LINE`); one that went to the deputy, one of a person with no deputy, and a closed one say nothing."""
    from test_deputies import BEA, at, deputy_ask, filed, release_ask
    from mandately.core import deputies
    pol, led, board, first = deputy_ask(tmp_path)
    filed(led, "WX-2", "scope: wx/api:docs/a.md")                 # outside Ann's standing consent: to Ann herself
    other, _ = asks.post(release_ask("WX-2"), Event("board", "issue.created", at(2), "WX-2", BEA, {}, id="r:WX-2"),
                         "selection.release_ask", at(2), lambda ref, text, who, a=None: watch._deliver(
                             ref, text, list(who), board, pol, a, led), led)
    assert deputies.kept_from(first, "ann", pol, led) is None                        # it went to her deputy
    assert deputies.kept_from(other, "ann", pol, led) == \
        "`scope: wx/api:docs/a.md` is outside its person's standing consent"
    assert deputies.kept_from(other, "bea", pol, led) is None                        # she has no deputy
    found = inbox.data(pol, led, person="ann", control_issue=None, now=at(5))
    by = {i["id"]: i for i in found["now"] + found.get("settles", [])}
    assert by[other.id]["decided"] == \
        "Not sent to your deputy: `scope: wx/api:docs/a.md` is outside its person's standing consent."
    assert by[first.id]["decided"] is None
    asks.moot(led.get(other.id), "answered.", at(6), "x:WX-2", led)
    assert deputies.kept_from(led.get(other.id), "ann", pol, led) is None
