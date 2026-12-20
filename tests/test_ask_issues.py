"""STK-3354: an ask is an assigned `ask` sub-issue for one person, one comment, no @mention, closing with its issue.
The control plane's rule (its README "Inbox = asks only", STK-190), ported: assigned to a person means they must act,
an ask goes on a child `<KEY> ask: <what>` of the work, to the one person people.yml `ask_to` names, and the work's
own holder is never changed; what is his but not urgent (lifecycle.yml `asks.quiet`, now rows of `asks.reach`, the
host-session queue that blocks nothing) waits on the stack's Inbox; an equal ask while one stands posts nothing; and
an ask closes when its issue closes or is cancelled, its child with it.

Through `watch.run_once` on test_intake.py's board in memory, given the board's optional `file_issue`,
`close_issue`, `unassign` and `unsubscribe`, on the default pack."""
from __future__ import annotations

from datetime import timedelta
from pathlib import Path

import pytest

from conftest import FakeForge
from mandately.adapters.http import HttpError
from stack_page import ask_items
from mandately.core import asks, closing, cracks, inboxes, policy, watch
from mandately.core.events import Actor, Event
from mandately.core.ledger import SQLiteLedger
from test_hostasks import HOST_MD, HOSTS, lineage
from test_intake import AGENT, ANN, BO, T0, Board, ev, filed, mins
from test_intake import rules as intake_rules

ASK_MD = {"ledger_kind": "ask"}


class Filing(Board):
    """test_intake's board, which also files an issue (on its own events, as a board would show it), closes one, and
    takes a person off one."""
    capabilities = Board.capabilities | frozenset({"inbox", "issues"})

    def __init__(self, events: list[Event]) -> None:
        super().__init__(events)
        self.filed: list[dict] = []
        self.closed: list[str] = []

    def file_issue(self, title, description, project=None, assignee=None, metadata=None, parent=None, status=None):
        key = f"WX-{30 + len(self.filed)}"
        self.filed.append({"key": key, "title": title, "description": description, "assignee": assignee,
                           "metadata": dict(metadata or {}), "parent": parent,
                           **({"status": status} if status else {})})
        at = max([e.at for e in self.held] + [T0]) + timedelta(seconds=1)
        self.held.append(Event("board", "issue.created", at, key, Actor("mandately", "Mandately", "bot"),
                               {"title": title, "status": "todo", "metadata": dict(metadata or {}), "labels": [],
                                "parent": parent, "assignee": assignee, "assignee_type": "person"},
                               id=f"{key}:created"))
        return key

    def close_issue(self, ref, status=None):
        self.closed.append(ref)
        return True

    def unassign(self, ref, person, own=True):
        return False

    def unsubscribe(self, ref, person):
        return False


def rules(tmp_path: Path, people: str = "", lifecycle: str = "", more: str = "") -> policy.PolicySet:
    """The default pack; Ann owns, Ann and Bo may release, give their go and ship; `people` and `lifecycle`, more lines
    for each file."""
    intake_rules(tmp_path, "default")
    d = tmp_path / ".mandately-default"
    (d / "people.yml").write_text(f"owner: [{ANN}]\nroles:\n  release: [{ANN}, {BO}]\n  go: [{ANN}, {BO}]\n"
                                  f"  ship: [{ANN}, {BO}]\nagents: [agent-claude]\n{people}")
    if lifecycle:
        (d / "lifecycle.yml").write_text((d / "lifecycle.yml").read_text().replace(
            "asks:\n  metadata: {ledger_kind: ask}\n",
            f"asks:\n  metadata: {{ledger_kind: ask}}\n{lifecycle}", 1))
    if more:
        (d / "lifecycle.yml").write_text((d / "lifecycle.yml").read_text() + more)
    return policy.load(d)


def started() -> list[Event]:
    """WX-1, class C, which starts on a `release`: the agent starts it with nobody's, and it waits for one."""
    return [filed("WX-1", 0, "a1", "Ready to release (impact C)"),
            ev("issue.assigned", 1, "WX-1", "a2", assignee=AGENT.id, assignee_type="agent"),
            ev("issue.status", 2, "WX-1", "a3", AGENT, **{"from": "backlog", "to": "in_progress"})]


def a_pass(pol, led, board, n: float, first: bool = False, **kw) -> watch.PassResult:
    return watch.run_once(pol, led, board, start=T0 - timedelta(minutes=5) if first else None, now=mins(n), **kw)


def asked(board, prefix: str = "ASK") -> list[tuple[str, str, list[str]]]:
    return [(ref, text, who) for ref, text, who in board.posted if text.startswith(prefix)]


@pytest.mark.parametrize("ask_to, person", [
    ("", ANN),                          # a right two people hold asks one of them: the owner, without a row
    (f"ask_to: {{release: {BO}}}\n", BO),     # the person people.yml names for the right
    (f"ask_to: {{'*': {BO}}}\n", BO),         # or for every right
])
def test_an_ask_reaches_exactly_the_one_person_as_an_assigned_ask_issue_with_one_comment_and_no_mention(
        tmp_path, ask_to, person):
    pol, board, led = rules(tmp_path, ask_to), Filing(started()), SQLiteLedger()
    a_pass(pol, led, board, 3, first=True)
    (child,) = board.filed
    assert child == {"key": "WX-30", "title": "WX-1 ask: Work on WX-1 waits for a `release`.",
                     "description": f"Waits on: {person.split('@')[0].title()}. The ask on WX-1 is the comment below: "
                                    "reply here or on WX-1.",
                     "assignee": person, "metadata": ASK_MD, "parent": "WX-1"}
    ((ref, text, mention),) = asked(board)
    assert (ref, mention) == ("WX-30", []) and text.startswith("ASK (release): Work on WX-1 waits for a `release`.")
    assert "mention://" not in text and not [p for p in board.posted if p[0] == "WX-1" and p[2]]
    (row,) = led.rows(kind="ask")
    assert (row.state, row.refs, row.data["to"], row.data["child"]) == ("open", ["board:WX-1", "board:WX-30"],
                                                                        person, "WX-30")
    assert row.data["who"] == [ANN, BO]                     # everyone who holds the right may still answer
    a_pass(pol, led, board, 4)
    assert len(board.filed) == len(asked(board)) == 1      # the ask issue's own events ask nothing more
    other = BO if person == ANN else ANN
    board.held.append(ev("issue.comment", 5, "WX-30", "a9", Actor(other, other.split("@")[0], "person"), text="release",
                         parent="WX-1", metadata=ASK_MD, title=child["title"]))
    a_pass(pol, led, board, 6)
    (row,) = led.rows(kind="ask")
    assert (row.state, row.data["by"]) == ("answered", other)   # said on the ask issue, by a holder not asked


def test_a_release_decision_and_host_work_that_blocks_nothing_stay_off_the_board_and_blocking_host_work_is_asked(
        tmp_path):
    pol = rules(tmp_path, lifecycle="  quiet: [release]\n")
    board, led = Filing(started()), SQLiteLedger()
    a_pass(pol, led, board, 3, first=True)
    assert board.filed == [] and asked(board) == []         # the release decision: on the stack's Inbox alone
    (row,) = led.rows(kind="ask")
    assert (row.state, row.data["quiet"], row.data["child"]) == ("open", True, None)
    now, _ = ask_items(pol, led, ANN, mins(3), set(), None)
    assert [i["id"] for i in now] == [row.id]
    assert list(led.transitions(row.id))[0].reason == (
        f"Waits for a `release` from {ANN}, {BO} on the stack's Inbox, not posted on the board (lifecycle.yml "
        "asks.quiet).")

    d = tmp_path / ".mandately-default"
    (d / "lifecycle.yml").write_text((d / "lifecycle.yml").read_text() + HOSTS + "  ask: blocking\n")
    pol = policy.load(d)
    blocking, led = Filing(lineage()), SQLiteLedger()        # host work a released request waits on
    a_pass(pol, led, blocking, 3, first=True)
    ((ref, text, _),) = asked(blocking, "ASK (go)")
    (child,) = blocking.filed
    assert (ref, child["parent"], child["assignee"]) == ("WX-30", "WX-2", ANN)
    assert text.startswith("ASK (go): WX-2 is host-session work that WX-1 waits on")
    idle, led = Filing(lineage(metadata={"parked": "until the review", **HOST_MD})), SQLiteLedger()
    a_pass(pol, led, idle, 3, first=True)
    assert idle.filed == [] and asked(idle) == []           # the host queue: the stack's Inbox lists it (B49)


@pytest.mark.parametrize("status", ["cancelled", "done"])
def test_an_ask_closes_and_its_issue_closes_when_its_work_is_cancelled_or_done(tmp_path, status):
    pol, board, led = rules(tmp_path), Filing(started()), SQLiteLedger()
    keep = inboxes.Keep({}, lambda person: {})
    a_pass(pol, led, board, 3, first=True, inbox=keep)
    (row,) = led.rows(kind="ask")
    assert row.state == "open" and board.closed == []
    board.held.append(ev("issue.status", 10, "WX-1", "b1", Actor(ANN, "Ann", "person"),
                         **{"from": "in_progress", "to": status}))
    a_pass(pol, led, board, 11, inbox=keep)
    row = led.get(row.id)
    assert (row.state, row.closed) == ("moved", mins(10))     # when its work closed
    assert list(led.transitions(row.id))[-2].reason == "WX-1 closed or was cancelled first."
    assert board.closed == ["WX-30"] and row.data["inbox"]["closed"] == "WX-30"
    assert list(led.transitions(row.id))[-1].reason == "Closed WX-30, now that the ask is over."
    a_pass(pol, led, board, 12, inbox=keep)
    assert board.closed == ["WX-30"] and len(asked(board)) == 1     # settled once, and nothing is asked again


def test_an_ask_raised_on_work_closed_already_stays_open():
    """A `ship` said on a done request asks about the deploy of work that closed first: only work that closes after
    the ask closes it."""
    led = SQLiteLedger()
    from mandately.core.ledger import Row
    led.put(Row(id="board:WX-1", kind="request", state="done", opened=mins(0), updated=mins(5), closed=mins(5)))
    ask = asks.Ask(ref="WX-1", needs="ship", who=[ANN], what="The deploy waits.", why="", options=[("ship", "go")],
                   recommended="ship", if_no_answer="it waits.")
    raised = Event("board", "issue.comment", mins(6), "WX-1", Actor(ANN, "Ann"), {}, id="s1")
    asks.opened(ask, raised, "ship", "c1", mins(6), led)
    assert asks.closed_with_work(led) == []


def test_an_equal_ask_while_one_stands_for_the_same_person_posts_nothing(tmp_path):
    pol, board, led = rules(tmp_path), Filing(started()), SQLiteLedger()
    a_pass(pol, led, board, 3, first=True)
    (first,) = led.rows(kind="ask")
    ask = asks.Ask(ref="WX-1", needs="release", who=[ANN, BO], what="Work on WX-1 waits for a `release`.",
                   why="Asked again by another rule.", options=[("release", "it starts"), ("hold", "it waits")],
                   recommended="release", if_no_answer="it waits.")
    again = Event("board", "issue.comment", mins(4), "WX-1", asks.ASKER, {}, id="again")
    row, why = asks.post(ask, again, "test.again", mins(4),
                         lambda ref, text, who, a: watch._post(ref, text, who, board, pol, a, led), led)
    assert why == f"an equal ask is open for {ANN}: {first.id}" and row.state == "unposted"
    assert len(board.filed) == len(asked(board)) == 1
    other = asks.Ask(**{**ask.__dict__, "what": "Something else waits on WX-1."})     # a different first line
    row, why = asks.post(other, Event("board", "issue.comment", mins(5), "WX-1", asks.ASKER, {}, id="other"),
                         "test.other", mins(5), lambda ref, text, who, a: watch._post(ref, text, who, board, pol, a,
                                                                                     led), led)
    assert why is None and row.state == "open" and len(board.filed) == 2


class Forge(FakeForge):
    capabilities = frozenset()                      # it gives no capability's methods

    def __init__(self, events: list[Event]) -> None:
        self.held = events

    def events(self, since, until=None):
        return [e for e in self.held if since <= e.at < (until or since)]


def merged(n: float) -> list[Event]:
    """WX-1's change, opened and merged at minute `n`."""
    data = {"repo": "wexby/api", "number": 41, "title": "WX-1: the export", "author": AGENT.id, "author_type": "agent",
            "issue": "WX-1", "issue_from": "title", "paths": ["src/export.py"]}
    return [Event("git", "pr.opened", mins(n - 1), "wexby/api#41", AGENT, data, id="gh:41:opened"),
            Event("git", "pr.merged", mins(n), "wexby/api#41", AGENT, {**data, "sha": "0000041",
                                                                       "merged_by": AGENT.id}, id="gh:41:merged")]


def test_an_ask_issue_is_no_work_so_merged_work_with_an_open_ask_closes_and_so_do_its_ask_and_ask_issue(tmp_path):
    """The Conductor's finding at f991c4fd: every ask files its own issue under the work, and closing read it as an open
    sub-issue (and so the ask on it as a request's), so merged work with an unanswered ask never closed and the ask
    stayed. Nor does the ask issue read as a moving child that hides a crack (core.cracks `_moving_child`)."""
    pol, board, led = rules(tmp_path), Filing(started()), SQLiteLedger()
    keep = inboxes.Keep({}, lambda person: {})
    forge = Forge(merged(10))
    a_pass(pol, led, board, 3, first=True, inbox=keep, forge=forge)
    a_pass(pol, led, board, 4, inbox=keep, forge=forge)             # the ask issue's own events are on the ledger
    (ask,) = led.rows(kind="ask")
    assert ask.state == "open" and led.get("board:WX-30") is not None
    assert asks.is_issue(led.get("board:WX-30"), pol)
    ix = closing._Index(pol, led)
    assert closing.holding(led.get("board:WX-1"), ix) == []
    assert not cracks._moving_child("WX-1", pol, led, mins(4))      # filed a minute ago, and still no work under it
    a_pass(pol, led, board, 11, inbox=keep, forge=forge)
    (t,) = [t for t in led.transitions("board:WX-1") if t.rule in (closing.ITEM, closing.REQUEST)]
    assert (t.rule, t.to_state) == ("close.landed", "done")
    a_pass(pol, led, board, 12, inbox=keep, forge=forge)            # the next pass reads the close, as for any
    ask = led.get(ask.id)
    assert (ask.state, list(led.transitions(ask.id))[-2].rule) == ("moved", "ask.moved")
    assert board.closed == ["WX-1", "WX-30"]                        # closing closes WX-1, the keeper the ask issue
    assert ask.data["inbox"]["closed"] == "WX-30"
    assert not [t for t in led.transitions("board:WX-30") if t.rule in (closing.ITEM, closing.REQUEST)]


def test_an_ask_on_an_issue_filed_for_it_alone_stays_there_when_a_later_pass_posts_it():
    """An unposted ask is posted again from its row (core.asks `from_row`): one on an issue filed for it alone (a
    budget's, a stay's) keeps `on_issue`, so the retry never files a sub-issue of it."""
    led = SQLiteLedger()
    ask = asks.Ask(ref="WX-5", needs="owner", who=[ANN], what="The budget is at 80%.", why="", options=[("go", "on")],
                   recommended="go", if_no_answer="it goes on.", on_issue=True)
    row = asks.turned_away(ask, Event("board", "spend", mins(1), "WX-5", asks.ASKER, {}, id="s1"), "caps", "refused",
                           mins(1), led)
    assert asks.from_row(row).on_issue and not asks.from_row(asks.turned_away(
        asks.Ask(**{**ask.__dict__, "on_issue": False}), Event("board", "spend", mins(2), "WX-5", asks.ASKER, {},
                                                               id="s2"), "caps", "refused", mins(2), led)).on_issue


# --- what a person sees of the ask issue (STK-3326 gap 7) ----------------------------------------------------------
CP_ROWS = "  status: backlog\n  extra: {host_session: false, waiting_on: '{person}'}\n"


def test_an_ask_issue_is_filed_in_the_status_and_with_the_metadata_the_rules_name_and_names_the_person(tmp_path):
    """The control plane filed an ask child in `backlog` with `ledger_kind`, `waiting_on` and `host_session` and
    "Waits on: <who>. The ask on KEY-N; reply here" (cp/asks.py:229); Mandately filed it in `todo`, with `ledger_kind`
    only, and named the person by their login ("Mandately asks <login> for their word"). Its wait is written as the
    ask itself, `answered: <person>`, which its own answer ends (core.waits `write`, STK-6056)."""
    pol, board, led = rules(tmp_path, lifecycle=CP_ROWS), Filing(started()), SQLiteLedger()
    a_pass(pol, led, board, 3, first=True)
    (child,) = board.filed
    assert child["status"] == "backlog"
    assert child["metadata"] == {"ledger_kind": "ask", "host_session": "false", "waiting_on": f"answered: {ANN}"}
    assert child["description"] == ("Waits on: Ann. The ask on WX-1 is the comment below: reply here or on WX-1.")
    assert child["assignee"] == ANN and asks.is_issue(led.get("board:WX-30") or _row(child), pol)


def _row(child):
    from mandately.core.ledger import Row
    return Row(id=f"board:{child['key']}", kind="request", state="filed", opened=mins(0), updated=mins(0),
               data={"metadata": child["metadata"]})


def test_without_status_or_extra_rows_the_board_files_as_it_always_did(tmp_path):
    pol, board, led = rules(tmp_path), Filing(started()), SQLiteLedger()
    a_pass(pol, led, board, 3, first=True)
    (child,) = board.filed
    assert "status" not in child and child["metadata"] == ASK_MD


@pytest.mark.parametrize("rows, said", [
    ("  status: ''\n", "`asks.status`"),
    ("  status: [backlog]\n", "`asks.status`"),
    ("  extra: [a]\n", "`asks.extra`"),
    ("  extra: {a: [b]}\n", "`asks.extra`"),
    ("  nothing: 1\n", "`asks` takes"),
])
def test_a_mistake_in_the_ask_issue_rows_names_its_file_and_key(tmp_path, rows, said):
    with pytest.raises(policy.PolicyError, match=said):
        rules(tmp_path, lifecycle=rows)


class Linking(Filing):
    """A board that links its own issue keys, as Multica does, and a forge that links a pull request."""

    def link(self, key):
        return f"[{key}](/wexby/issues/{key})" if key.startswith("WX-") else key


class Forge2(Forge):
    def link(self, ref):
        repo, _, n = ref.partition("#")
        return f"[{ref}](https://git.example/{repo}/pull/{n})" if repo == "wexby/api" else ref


def test_each_issue_key_and_pull_request_in_an_ask_is_a_link_where_the_watch_posts_it(tmp_path):
    """The owner, 2026-11-13: "Merging <owner>/<repo>#1534 waits for the owner's `go`" and "KEY-3338 has
    waited 3 hours" gave nothing to click. The title, the stored head and the Reply line stay plain."""
    pol, board, led = rules(tmp_path), Linking(started()), SQLiteLedger()
    a_pass(pol, led, board, 3, first=True, forge=Forge2([]))
    (child,) = board.filed
    assert child["title"] == "WX-1 ask: Work on WX-1 waits for a `release`."          # plain: a title is no markdown
    assert child["description"].startswith("Waits on: Ann. The ask on [WX-1](/wexby/issues/WX-1) is the comment")
    ((ref, text, _),) = asked(board)
    lines = text.split("\n")
    assert lines[0] == "ASK (release): Work on [WX-1](/wexby/issues/WX-1) waits for a `release`."
    assert "Reply: `release` or `hold`." in lines and "`release`" in lines[0]
    (row,) = led.rows(kind="ask")
    assert row.data["head"] == "ASK (release): Work on WX-1 waits for a `release`."      # what `repeat` compares
    assert asks.HEAD.match(lines[0])
    ask = asks.Ask(ref="WX-1", needs="release", who=[ANN, BO], what="Work on WX-1 waits for a `release`.",
                   why="Again.", options=[("release", "it starts"), ("hold", "it waits")], recommended="release",
                   if_no_answer="it waits.")
    again = Event("board", "issue.comment", mins(4), "WX-1", asks.ASKER, {}, id="again")
    got, why = asks.post(ask, again, "test.again", mins(4),
                         lambda r, t, w, a: watch._post(r, t, w, board, pol, a, led), led)
    assert why == f"an equal ask is open for {ANN}: {row.id}"       # the linked first line did not defeat `repeat`


def test_a_pull_request_in_an_ask_is_a_link_through_the_forge_the_watch_holds(tmp_path):
    pol, board, led = rules(tmp_path), Linking(started()), SQLiteLedger()
    a_pass(pol, led, board, 3, first=True, forge=Forge2([]))
    ask = asks.Ask(ref="WX-1", needs="go", who=[ANN], what="Merging wexby/api#41 waits for the owner's `go`.",
                   why="1 path always needs the owner's go: src/WX-9.py (sensitive.go_paths@4cae5b1e)",
                   options=[("go", "it merges"), ("hold", "it waits")], recommended="go", if_no_answer="it waits.")
    posted, why = watch._post("WX-1", ask.text(), [ANN], board, pol, ask, led)
    assert why is None
    text = [t for r, t, _ in board.posted if t.startswith("ASK (go)")][0]
    assert text.split("\n")[0] == ("ASK (go): Merging [wexby/api#41](https://git.example/wexby/api/pull/41) waits for "
                                    "the owner's `go`.")
    assert "src/WX-9.py" in text and "[WX-9]" not in text           # a path is no key


# --- STK-5303: the board refuses the ask issue's assignment ------------------------------------------------------------
FORBIDDEN = HttpError("POST", "https://board.example/api/issues", 403,
                      b'{"error": "you do not have permission to assign work to this agent"}')
DEPUTY = Actor("agent-deputy", "Deputy", "agent")


class Refusing(Filing):
    """test_ask_issues' board, which refuses to file or reopen an issue with an assignee (`err`), as Multica answered
    the `ask` tool on STK-5294 for the owner's deputy, twice, on 9 December 2026; it files one with none. It lists a
    deputy, an agent it wakes."""
    capabilities = Filing.capabilities | frozenset({"runs"})

    def __init__(self, events: list[Event], err: Exception) -> None:
        super().__init__(events)
        self.err, self.woken, self.moved = err, [], []

    def file_issue(self, title, description, project=None, assignee=None, **kw):
        if assignee is not None:
            raise self.err
        return super().file_issue(title, description, project=project, **kw)

    def people(self):
        return [*super().people(), DEPUTY]

    def wake(self, ref, agent, text):
        self.woken.append((ref, agent, text))
        return f"w{len(self.woken)}"

    def reopen(self, ref, person, status=None):
        raise self.err

    def move_issue(self, ref, status, unassign=False):
        self.moved.append((ref, status))

    def statuses(self):
        return [{"key": "backlog", "name": "Backlog", "category": "backlog"},
                {"key": "todo", "name": "Todo", "category": "todo"}]


def test_stk_5303_an_ask_issue_the_board_will_not_assign_is_filed_unassigned_and_its_comment_mentions_them(tmp_path):
    pol, board, led = rules(tmp_path), Refusing(started(), FORBIDDEN), SQLiteLedger()
    a_pass(pol, led, board, 3, first=True)
    (child,) = board.filed
    assert (child["key"], child["assignee"], child["parent"], child["metadata"]) == ("WX-30", None, "WX-1", ASK_MD)
    assert child["description"] == ("Waits on: Ann. The ask on WX-1 is the comment below: reply here or on WX-1. "
                                    "The board did not let Mandately assign it to them, so the comment below mentions "
                                    "them.")
    ((ref, text, mention),) = asked(board)
    assert (ref, mention) == ("WX-30", [ANN]) and text.startswith("ASK (release): Work on WX-1 waits for a `release`.")
    (row,) = led.rows(kind="ask")
    assert (row.state, row.data["child"], row.data["to"], row.data["unassigned"]) == ("open", "WX-30", ANN, True)
    (opened,) = [t for t in led.transitions(row.id) if t.rule == "ask.opened"]
    assert opened.reason.endswith("on WX-30, filed unassigned as the board refused the assignment.")
    a_pass(pol, led, board, 4)
    assert len(board.filed) == len(asked(board)) == 1                  # filed once, asked once


@pytest.mark.parametrize("err", [
    RuntimeError("503 from the board"),
    HttpError("POST", "https://board.example/api/issues", 500, b"{}"),
    HttpError("POST", "https://board.example/api/issues", 403, b"{}", {"retry-after": "60"}),    # a rate limit
])
def test_stk_5303_any_other_refusal_files_nothing_and_the_ask_waits_unposted_as_before(tmp_path, err):
    pol, board, led = rules(tmp_path), Refusing(started(), err), SQLiteLedger()
    a_pass(pol, led, board, 3, first=True)
    assert board.filed == [] and asked(board) == []
    (row,) = led.rows(kind="ask")
    assert row.state == "unposted"


def test_stk_5303_a_deputys_ask_issue_filed_unassigned_wakes_the_deputy(tmp_path):
    pol, board = rules(tmp_path), Refusing(started(), FORBIDDEN)
    got = asks.on_child(board, pol, "WX-1", ANN, DEPUTY.id, "Release WX-1?", "ASK (release): Release WX-1?", wake=True)
    assert (got.child, got.to, got.unassigned, got.comment) == ("WX-30", ANN, True, "w1")
    assert board.woken == [("WX-30", DEPUTY.id, "ASK (release): Release WX-1?")] and asked(board) == []
    with pytest.raises(RuntimeError, match="503"):
        asks.on_child(Refusing(started(), RuntimeError("503 from the board")), pol, "WX-1", ANN, ANN, "x", "ASK x")


def test_stk_5303_an_ask_issue_asked_again_that_the_board_will_not_give_back_opens_as_it_is_and_mentions_them(
        tmp_path):
    pol, board = rules(tmp_path), Refusing(started(), FORBIDDEN)
    got = asks.again(board, pol, "WX-30", ANN, ANN, "ASK (go): Merge wexby/api#41?")
    assert (got.child, got.unassigned) == ("WX-30", True)
    assert board.moved == [("WX-30", pol.ask_status or "todo")]
    assert board.posted == [("WX-30", "ASK (go): Merge wexby/api#41?", [ANN])]
    with pytest.raises(RuntimeError, match="503"):
        asks.again(Refusing(started(), RuntimeError("503 from the board")), pol, "WX-30", ANN, ANN, "ASK x")
