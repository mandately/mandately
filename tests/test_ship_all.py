"""The ship ask (STK-3326): an ask like any other, and its reply `ship all` ships what waits when it is answered.

The control plane's ship ask sat on an issue of its own, assigned to the one person it asked, one comment, no mention,
and its reply was `ship all` (STK-2821, STK-2938; cp/grammar.py:93 read `ship` and `ship all`, cp/intake.py:2074 kept
which). Two live cases it would have spared:
- the departure of 13 November 2026, 17:30Z, on the control issue STK-151: a comment on the issue itself, because the
  ledger held STK-151 as the owner's own work, so nothing was assigned and it never reached his Inbox (21:05Z); its
  reply was 8 keys to type, and by 21:02Z 11 waited, so he typed 11;
- STK-3182 on 12 November: a `ship` there carried 13 requests without their own, and the ask was posted again 14
  times as the range moved, each reply a longer list of keys.

Through `watch.run_once` and `shipper.depart` with the shipper tests' stand-ins and a board that files issues. No test
touches the network."""
from __future__ import annotations

from datetime import timedelta

from mandately.core import commands, shipper, watch
from mandately.core.events import Actor, Event
from mandately.core.ledger import SQLiteLedger
from fake_http import T0
from test_departure import Team, merged
from test_integrator_shipper import ANN, CY, A, B, C, Forge, M, N, at, pol, trains  # noqa: F401 - pol: fixture

ASK_MD = {"ledger_kind": "ask"}
D24 = "5" * 40


class Filing(Team):
    """The departure tests' board (WX-21 class C, WX-22 class D, WX-23 class A, the control issue WX-1), with WX-24
    (class C), which files an issue as Multica does, and whose control issue its owner holds, as STK-151 was."""
    capabilities = Team.capabilities | frozenset({"issues"})

    def __init__(self) -> None:
        super().__init__()
        self.filed: list[dict] = []
        self.now = T0                           # when the pass or the departure that files runs
        self.said = [e if e.ref != "WX-1" else Event("board", "issue.created", T0, "WX-1", ANN,
                                                       {**e.data, "assignee": "ann", "assignee_type": "person"},
                                                       id=e.id) for e in self.said]
        self.said.append(Event("board", "issue.created", T0, "WX-24", ANN,
                               {"status": "todo", "title": "WX-24", "labels": ["impact-c"],
                                "consent_block": "scope: wx/api:src/\\*\nkeys: none"}, id="b:WX-24"))

    def file_issue(self, title, description, project=None, assignee=None, metadata=None, parent=None):
        key = f"WX-{50 + len(self.filed)}"
        self.filed.append({"key": key, "title": title, "assignee": assignee, "metadata": dict(metadata or {}),
                           "parent": parent})
        self.said.append(Event("board", "issue.created", self.now, key,
                               Actor("mandately", "Mandately", "bot"),
                               {"title": title, "status": "todo", "metadata": dict(metadata or {}), "labels": [],
                                "parent": parent, "assignee": assignee, "assignee_type": "person"},
                               id=f"{key}:created"))
        return key

    def on_issue(self, ref: str) -> list[tuple[str, tuple]]:
        return [(text, mention) for r, text, mention in self.comments if r == ref]


def run(pol, led, board, forge, minutes: float) -> watch.PassResult:
    board.now = at(minutes)
    return watch.run_once(pol, led, board, forge, start=T0 - timedelta(minutes=5), now=at(minutes),
                          control_issue="WX-1")


def depart(pol, led, board, forge, minutes: float) -> shipper.Departure:
    board.now = at(minutes)
    return shipper.depart("WX-1", forge, pol, led, at(minutes),
                          lambda ref, text, who, a=None: watch._post(ref, text, list(who), board, pol, a, led))


def merged_24(forge: Forge, minutes: float) -> None:
    forge.pr(24, minutes - 1, C, issue="WX-24")
    forge.landed(24, minutes, D24, "WX-24")


def test_ship_all_is_read_as_a_ship_for_everything_that_waits():
    """cp/grammar.py:93: `ship` and `ship all`, the word alone; here with a note after a colon as any word takes."""
    for text in ("ship all", "**ship all**", "`ship all`", "Ship All.", "ship all: the evening train"):
        cmd = commands.parse(text)
        assert (cmd.word, cmd.every, cmd.targets) == ("ship", True, ()), text
    assert commands.parse("ship").every is False
    assert commands.parse("ship WX-21").targets == ("WX-21",) and not commands.parse("ship WX-21").every
    assert commands.parse("ship all of it") is None and commands.near_miss("ship all of it") == ("ship", "all of it")


def test_the_departure_asks_on_an_issue_of_its_own_assigned_to_one_person_and_ship_all_ships_what_waits_then(pol):
    """13 November 2026: the departure at 17:30Z named 8 requests on STK-151 itself, more merged by 21:02Z, and the
    reply that shipped them was every key typed out. Here the ask is the control issue's own sub-issue, assigned to
    the owner though the control issue is held by them, with its one comment and no mention; a later departure while it
    stands asks nothing; and `ship all` on the ask's issue ships what waits when it is said, WX-24 merged since
    included."""
    board, forge, led = Filing(), Forge(), SQLiteLedger(":memory:")
    merged(forge, "WX-21", "WX-23", "WX-22")
    run(pol, led, board, forge, 10)
    assert led.get("board:WX-1").data["assignee"] == "ann"
    got = depart(pol, led, board, forge, 11)
    assert (got.named, got.asked, got.failed) == (["WX-21", "WX-23"], True, [])
    (child,) = board.filed
    assert (child["parent"], child["assignee"], child["metadata"]) == ("WX-1", "ann", ASK_MD)
    assert child["title"] == "WX-1 ask: Merged work waits for a `ship`: 2 requests."
    assert board.on_issue("WX-1") == []                     # nothing on the control issue itself
    ((text, mention),) = board.on_issue(child["key"])
    assert mention == ()
    v = pol.version[:8]
    text, _, details = text.partition("\n\nDetails: ")
    assert details.startswith("What this `ship` deploys, as the ledger read at 16 November 09:11 UTC:\n")  # STK-4844
    assert text == (
        "ASK (ship): Merged work waits for a `ship`: 2 requests.\n"
        "They are WX-21 and WX-23, class A or C work, merged and not deployed. Each ships on a `ship` from a person "
        "who holds `ship`, given after its last change merged. Merged code that ships alone waits for a deploy too: "
        "WX-22, class D work, which rides the next deploy a `ship` starts. "
        f"(classes.C.ship@{v}, classes.A.ship@{v})\n\n"
        "Options:\n- `ship all`: Mandately deploys all the merged work that waits when you answer, these and any "
        "merged since (recommended)\n\n"
        "If no answer: nothing is deployed, and the merged work waits. This ask stays open until it is answered or "
        "nothing waits.\n"
        "Reply: `ship all`.")
    (ask,) = led.rows(kind="ask")
    assert (ask.data["to"], ask.data["child"], ask.data["recommended"]) == ("ann", child["key"], "ship all")

    merged_24(forge, 13)                                    # more merges while the ask stands
    run(pol, led, board, forge, 14)
    again = depart(pol, led, board, forge, 15)
    assert (again.named, again.asked, again.stands, again.moved) == (["WX-21", "WX-23", "WX-24"], False, ask.id, [])
    assert len(board.filed) == 1 and len([c for c in board.comments if c[1].startswith("ASK (")]) == 1

    board.say(16, "ship all", ANN, ref=child["key"])        # on the ask's own issue
    run(pol, led, board, forge, 18)
    assert forge.deploys == ["wx/api"]
    assert [(a.state, a.data.get("word")) for a in led.rows(kind="ask")] == [("answered", "ship")]
    (train,) = trains(led)
    assert [m["key"] for m in train.data["requests"]] == ["WX-21", "WX-22", "WX-23", "WX-24"]
    assert train.data["word"]["issue"] == "WX-1"            # the work the ask is about, not its sub-issue
    assert depart(pol, led, board, forge, 19).named == []   # each had its `ship` after its last merge


def test_ship_all_on_the_control_issue_counts_as_on_its_ask_and_names_only_what_merged_before_it(pol):
    """The word said on the issue the ask is about counts too. A request that merged after the word waits for a word
    of its own, as any `ship` reads it."""
    board, forge, led = Filing(), Forge(), SQLiteLedger(":memory:")
    merged(forge, "WX-21")
    run(pol, led, board, forge, 10)
    assert depart(pol, led, board, forge, 11).asked
    board.say(12, "ship all", ANN, ref="WX-1")
    merged_24(forge, 13)                                    # read in the same pass, merged after the word
    run(pol, led, board, forge, 14)
    (ask,) = [a for a in led.rows(kind="ask") if a.data["event"].startswith(shipper.DEPARTURE)]
    assert (ask.state, ask.data.get("by")) == ("answered", "ann")
    assert len([t for t in led.transitions("board:WX-21") if t.rule == "command.ship"]) == 1
    assert not [t for t in led.transitions("board:WX-24") if t.rule == "command.ship"]
    assert forge.deploys == []                              # the deploy carries WX-24, which waits for its own word
    (later,) = [a for a in led.rows(kind="ask") if a.closed is None]
    assert later.data["named"] == ["WX-24"] and later.refs[0] == "board:WX-1"


def test_naming_requests_still_ships_only_those(pol):
    """`ship WX-21` is the narrower form, as the control plane's plain `ship` was: WX-23 gets no `ship` from it."""
    board, forge, led = Filing(), Forge(), SQLiteLedger(":memory:")
    merged(forge, "WX-21", "WX-23")
    run(pol, led, board, forge, 10)
    depart(pol, led, board, forge, 11)
    (child,) = board.filed
    board.say(12, "ship WX-21", ANN, ref=child["key"])
    run(pol, led, board, forge, 14)
    assert forge.deploys == []                              # the deploy carries WX-23, which waits for its own word
    assert len([t for t in led.transitions("board:WX-21") if t.rule == "command.ship"]) == 1
    assert not [t for t in led.transitions("board:WX-23") if t.rule == "command.ship"]


def test_a_ship_ask_whose_range_moves_stands_and_is_not_posted_again(pol):
    """STK-3182, 12 November 2026: a `ship` that carried requests without their own word asked, then asked again each
    time the range moved, 14 times. The ask is its issue's own sub-issue, `ship all` ships what waits when it is
    answered, so a range that moves leaves it standing: nothing is posted again."""
    board, forge, led = Filing(), Forge(), SQLiteLedger(":memory:")
    merged(forge, "WX-21", "WX-22")
    board.say(8, "ship", CY, ref="WX-22")                   # WX-22 (class D) carries WX-21 (class C), with no ship
    run(pol, led, board, forge, 10)
    (child,) = board.filed
    assert (child["parent"], child["assignee"]) == ("WX-22", "ann")
    ((text, mention),) = board.on_issue(child["key"])
    assert mention == () and text.startswith("ASK (ship): The deploy of wx/api waits for a `ship`: 1 request.\n"
                                             "It carries WX-21, which has no `ship` since its changes merged.")
    assert text.partition("\n\nDetails: ")[0].endswith("Reply: `ship all` or `hold`.")
    for minutes in (12, 16):                                # code joins the range, twice
        merged_24(forge, minutes) if minutes == 12 else forge.landed(26, minutes, "6" * 40, "WX-22")
        run(pol, led, board, forge, minutes + 1)
        run(pol, led, board, forge, minutes + 2)
    assert len(board.filed) == 1 and [a.state for a in led.rows(kind="ask")] == ["open"]
    board.say(20, "ship all", ANN, ref=child["key"])
    run(pol, led, board, forge, 22)
    assert forge.deploys == ["wx/api"]
    assert [a.state for a in led.rows(kind="ask")] == ["answered"]


def test_the_ship_ask_table_reads_an_old_ledger_as_one_recorded_at_schema_4(pol, tmp_path):
    """STK-3335: core.replay `ship_ask` on every ask row, on the ledger as recorded (what raised an ask in its row's
    data) and on the same ledger made old and migrated (filled from its event ids): the same, record by record; the
    word that raised the Shipper's ask per range never answers it."""
    from conftest import aged
    from mandately.core import replay
    board, forge, led = Filing(), Forge(), SQLiteLedger(tmp_path / "new.db")
    merged(forge, "WX-21", "WX-22")
    board.say(8, "ship", CY, ref="WX-22")
    run(pol, led, board, forge, 10)
    (child,) = board.filed
    merged_24(forge, 12)
    run(pol, led, board, forge, 13)
    new = list(replay._ship_ask(pol, led))
    assert new and all(d["verdict"] == "none" for d in new)      # open: Cy's own `ship` does not answer it
    assert list(replay._ship_ask(pol, aged(led, tmp_path / "old.db"))) == new
    board.say(20, "ship all", ANN, ref=child["key"])
    run(pol, led, board, forge, 21)
    done = list(replay._ship_ask(pol, led))
    assert [d["verdict"] for d in done] != ["none"] * len(done)
    assert list(replay._ship_ask(pol, aged(led, tmp_path / "old2.db"))) == done


def test_the_inbox_works_the_ship_summary_out_again_while_its_ask_stands(pol):
    """Review of STK-4844 (7): the summary was worked out once, when the ask was raised, and the Inbox showed that copy,
    while `ship all` deploys what waits when it is said: a workflow change merged after the raise went out under
    'Config and workflow changes: none'."""
    from mandately.cli import inbox
    board, forge, led = Filing(), Forge(), SQLiteLedger(":memory:")
    merged(forge, "WX-21")
    run(pol, led, board, forge, 10)
    assert depart(pol, led, board, forge, 11).asked
    (ask,) = [a for a in led.rows(kind="ask") if a.closed is None]
    assert ask.data["summary"]["held"] == [] and ask.data["summary"]["at"] == at(11).isoformat()
    forge.pr(24, 12, C, issue="WX-24")
    forge.landed(24, 13, D24, "WX-24", paths=(".github/workflows/deploy.yml",))
    run(pol, led, board, forge, 14)
    (ask,) = [a for a in led.rows(kind="ask") if a.closed is None]
    assert ask.data["summary"]["held"] == []                # the copy kept when it was raised
    fresh = shipper.summary_now(ask, pol, led, at(15))
    assert [r["key"] for r in fresh["requests"]] == ["WX-21", "WX-24"] and fresh["at"] == at(15).isoformat()
    found = inbox.data(pol, led, person="ann", control_issue="WX-1", now=at(15))
    (item,) = [i for i in found["now"] if i.get("summary")]
    assert item["summary_at"] == at(15).isoformat()
    assert item["summary"][2] == ("- Config and workflow changes: wx/api#24 (WX-24) changes the workflow "
                                  ".github/workflows/deploy.yml.")


def test_a_quiet_ship_ask_posted_later_carries_its_summary_as_the_ledger_reads_then(pol):
    """Review of STK-4844 (9): an ask kept on the page and posted later was rebuilt from its row (core.asks
    `from_row`), which kept no details, so a ship ask reached the board without its summary."""
    from mandately.core import asks
    board, forge, led = Filing(), Forge(), SQLiteLedger(":memory:")
    merged(forge, "WX-21")
    run(pol, led, board, forge, 10)
    assert depart(pol, led, board, forge, 11).asked
    (ask,) = [a for a in led.rows(kind="ask") if a.closed is None]
    assert asks.from_row(ask).details.startswith("What this `ship` deploys, as the ledger read at ")
    ask.data["quiet"] = True                    # as if the rows had kept it on the page
    led.put(ask)
    forge.pr(24, 12, C, issue="WX-24")
    forge.landed(24, 13, D24, "WX-24", paths=(".github/workflows/deploy.yml",))
    before = len(board.comments)
    run(pol, led, board, forge, 14)             # its pass reads the page's asks again (core.watch `_reread`)
    (text,) = [c[1] for c in board.comments[before:] if c[1].startswith("ASK (ship)")]
    assert "Details: What this `ship` deploys, as the ledger read at 16 November 09:14 UTC:\n" in text
    assert ("- Config and workflow changes: wx/api#24 (WX-24) changes the workflow .github/workflows/deploy.yml."
            in text)
