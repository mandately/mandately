"""The train as a board issue of its own (STK-3458): with selection.yml's train tables, each place (a repository, or
one of its deploy workflows) that has work at the departure's commit gets an issue in the project its `train_file`
rows name, filed by the Shipper at the departure, or at a word said without one, titled `Train <day> <kind>: <keys>` (a change with no issue counted in
words), listing the range, the inputs its deploy sends, its release candidate and every change with its verdicts and
whether its request boards (selection.yml `train_board`) or rides along. The ship ask goes on the issue of the place
that `train_ask` names, given to the person asked; the control issue gets none. A `ship`, `repin` or `hold` said there
is for that train; every note about the train goes there, and `train_close` closes it with the deploy's proof, or with
one line where the train ends otherwise; a failed place keeps its issue open for the next word (`train_reuse`). Each
table's rows decide, not code: a team with other rows gets other filing. Without the tables, or on a board that files
nothing, the ask goes where it went. The control plane is the spec: tools/shipper.py:520, :1363-1379 (make_train),
:4194-4222 (form_trains), :2142-2180 and :3580-3629 (the ask), :3942-3945, :4025-4027 and :4096-4126 (the notes),
policy/selection.yml:117-129 and shipper.py:908-932 (who boards). No test touches the network."""
from __future__ import annotations

import hashlib
import json
import time
from datetime import timedelta
from types import SimpleNamespace

import pytest

from mandately.adapters.base import WritesOff
from mandately.core import minter, policy, selection, ship_summary, shipper
from mandately.core.events import Actor, Event
from mandately.core.ledger import Row, SQLiteLedger
from mandately.core import lines as core_lines
from fake_http import T0
from test_candidate import verdict
from test_integrator_shipper import (ANN, APP_AFTER_WEB, A, B, C, G, M, N, Forge, HubForge, at, both_paths,  # noqa: F401
                                     dispatched, hub, merged_c, pol, trains, with_ship)
from test_departure import Team
from test_ship_waits import CONDUCTOR, PIN, ROW, Crew, failed

MANDATELY = Actor("mandately", "Mandately", "bot")
TRAIN = "train: {kinds: {web.yml: web, app.yml: app}}\n"
REST = {"admission": "skip", "candidate": "skip", "admit": "skip", "class": "standard", "auto_pass": "idle",
        "auto_rule": "no_rule", "auto_candidate": "skip", "expedite_ask": "skip", "train_departs": "stay",
        "train_wait": "wait"}
BASE = "\n".join(f"{t}:\n  - {{when: [], then: {v}, why: \"the rest\"}}" for t, v in REST.items()) + """
order:
  admission: [class]
  auto_candidates: [oldest]
  auto_release: [oldest]
"""
LOOP = """loop:
  - {when: [over_line], then: trip, why: "too many runs"}
  - {when: [], then: act, why: "the rest"}
"""
ALL_BOARD = """train_board:
  - {when: [], then: board, why: "every request boards"}
"""
FILE = """train_file:
  - {when: [board_files, has_work], then: Operations, why: "trains are filed in Operations"}
  - {when: [], then: control, why: "no board to file on"}
"""
REUSE = """train_reuse:
  - {when: [by_word], then: reuse, why: "a word takes the open one"}
  - {when: [same_departure], then: reuse, why: "its own departure's"}
  - {when: [same_commit], then: reuse, why: "the same commit"}
  - {when: [], then: supersede, why: "another commit"}
"""
ASK = """train_ask:
  - {when: [goes_after], then: follows, why: "it goes after another"}
  - {when: [], then: ask, why: "a train asks"}
"""
CLOSE = """train_close:
  - {when: [shipped], then: close, why: "shipped"}
  - {when: [superseded], then: close, why: "superseded"}
  - {when: [held], then: close, why: "held"}
  - {when: [nothing_left], then: close, why: "nothing left"}
  - {when: [shipped_elsewhere], then: close, why: "shipped another way"}
  - {when: [], then: open, why: "failed, stopped or waiting"}
"""


@pytest.fixture
def rules(with_ship, tmp_path):
    """The test policy with the train tables (each replaceable) in its selection.yml, and the given ship.yml with the
    train's labels."""
    def make(text: str = "", file: str = FILE, reuse: str = REUSE, ask: str = ASK, close: str = CLOSE,
             board: str = ALL_BOARD) -> policy.PolicySet:
        (tmp_path / ".mandately" / "selection.yml").write_text(BASE + board + file + reuse + ask + close)
        return with_ship(text + TRAIN)
    return make


class Filing(Crew):
    """The departure tests' board (WX-21 class C, WX-22 class D, WX-23 class A, the control issue WX-1, the Conductor)
    that files issues as Multica does: each one an `issue.created` the next pass reads, with its metadata, in the
    project it was filed in; it writes a description and a title, gives an issue to a member, sets metadata, and closes
    an issue (an `issue.status` the next pass reads). `first`: the key it files first."""
    capabilities = Crew.capabilities | frozenset({"issues"})
    first = ("WX", 901)

    def __init__(self, *args, **kwargs) -> None:
        super().__init__(*args, **kwargs)
        self.filed: dict[str, dict] = {}
        self.meta: dict[str, dict] = {}
        self.given: list[tuple[str, str]] = []
        self.closed: list[str] = []
        self.clock = T0

    def file_issue(self, title, description, project=None, assignee=None, metadata=None, parent=None, status=None):
        if not self.writes:
            raise WritesOff("fake", "board")
        key = f"{self.first[0]}-{self.first[1] + len(self.filed)}"
        self.filed[key] = {"title": title, "description": description, "project": project, "assignee": assignee,
                           "metadata": dict(metadata or {}), "parent": parent, "status": status}
        self.said.append(Event("board", "issue.created", self.clock, key, MANDATELY,
                               {"status": "todo", "title": title, "metadata": dict(metadata or {}), "parent": parent,
                                "project": project}, id=f"b:{key}"))
        return key

    def set_description(self, ref, text, title=None):
        self.filed[ref]["description"] = text
        if title is not None:
            self.filed[ref]["title"] = title

    def set_metadata(self, ref, metadata):
        self.meta.setdefault(ref, {}).update(metadata)

    def reopen(self, ref, person, status=None):
        self.filed[ref]["assignee"] = person
        self.given.append((ref, person))
        return True

    def close_issue(self, ref, status=None):
        self.closed.append(ref)
        self.said.append(Event("board", "issue.status", self.clock, ref, MANDATELY, {"from": "todo", "to": "done"},
                               id=f"b:{ref}:done"))
        return True

    def on(self, ref: str) -> list[str]:
        return [t for r, t, _ in self.comments if r == ref]


def go(pol, led, board, forge, minutes: float):
    from test_departure import run
    board.clock = at(minutes)
    return run(pol, led, board, forge, minutes)


def depart(pol, led, board, forge, minutes: float) -> shipper.Departure:
    from mandately.core import watch
    board.clock = at(minutes)
    return shipper.depart("WX-1", forge, pol, led, at(minutes),
                          lambda ref, text, who, a=None: watch._post(ref, text, list(who), board, pol, a, led),
                          board=board)


def asks_on(board, ref: str) -> list[str]:
    return [t for t in board.on(ref) if t.startswith("ASK (")]


DAY = T0.date().isoformat()


def two_places(forge) -> None:
    """WX-21 (class C) on the app's and the web's paths as M, and a change that names no issue on the web's as N."""
    both_paths(forge)
    forge.pr(30, 2, B, issue=None)
    forge.landed(30, 6, N, None, paths=("src/y.py",))


# --- the rows ---------------------------------------------------------------------------------------------------------
def test_the_train_row_is_a_label_and_the_train_tables_are_checked_as_the_other_tables_are(with_ship, rules, tmp_path):
    assert with_ship(TRAIN).ship["train"] == {"kinds": {"web.yml": "web", "app.yml": "app"}}
    assert with_ship("pin: true\n").ship["train"] is None
    for text, says in (("train: {project: Operations}\n", "train takes `kinds`"),
                       ("train: {kinds: [web]}\n", "train.kinds maps a deploy workflow"),
                       ("train: true\n", "train takes `kinds`")):
        with pytest.raises(policy.PolicyError, match="ship.yml: " + says):
            with_ship(text)
    assert rules().trains["train_file"][0]["then"] == "Operations"              # a project's name is a value
    for kw, says in ((dict(close=""), "a train's issue takes its four tables together, and When a train's issue closes is "
                                      "missing. Add it, or take out Where a train's issue is filed, A train's issue "
                                      "taken again and Which train issue asks"),
                     (dict(file="train_file:\n  - {when: [], then: '', why: x}\n"),
                      r"train_file\[0\].then: one of control, or a board project's name"),
                     (dict(ask="train_ask:\n  - {when: [], then: first, why: x}\n"),
                      r"train_ask\[0\].then: one of ask, follows"),
                     (dict(reuse="train_reuse:\n  - {when: [shipped], then: reuse, why: x}\n"
                                 "  - {when: [], then: new, why: x}\n"), r"train_reuse\[0\].when: facts of train_reuse")):
        with pytest.raises(policy.PolicyError, match="selection.yml: " + says):
            rules(**kw)
    (tmp_path / ".mandately" / "selection.yml").write_text(BASE + ALL_BOARD)
    assert with_ship("").trains is None                                        # none of them: no train issue
    for alone in (FILE + REUSE + ASK + CLOSE, LOOP + FILE + REUSE + ASK + CLOSE):     # Mandately's own tables alone
        (tmp_path / ".mandately" / "selection.yml").write_text(alone)
        p = with_ship("")
        assert (p.selection, sorted(p.trains)) == (None, sorted(selection.TRAIN_ISSUE)) and p.loop is not None


def test_a_tables_rows_decide_with_every_fact_given():
    rows = [{"when": ["after"], "then": "skip", "why": "C3: its `after` is unmet"},
            {"when": ["not live_check"], "then": "skip", "why": "C3: no live check yet"},
            {"when": [], "then": "board", "why": "C7: boards the train"}]
    facts = {f: False for f in selection.TABLES["train_board"]["facts"]}
    assert selection.given(rows, {**facts, "live_check": True}) == ("board", "C7: boards the train")
    assert selection.given(rows, {**facts, "live_check": True, "after": True}) == ("skip", "C3: its `after` is unmet")
    assert selection.given(rows, {}) == ("skip", "C3: its `after` is unmet (not compared)")
    assert {"train_board", *selection.TRAIN_ISSUE} <= set(selection.EXECUTED)


def grown(led, lands: int = 10_000, ships: int = 500) -> None:
    """A history before the test's own: `lands` merges on wx/api, and `ships` deploys spread over its three places'
    environments, the last of each at the newest merge, so all of it shipped."""
    base, envs = T0 - timedelta(days=200), ("production", "app-store", "staging")
    sha = lambda i: hashlib.sha1(str(i).encode()).hexdigest()  # noqa: E731
    for i in range(lands):
        t = base + timedelta(minutes=20 * i)
        led.put(Row(f"git:wx/api#{5000 + i}", "land", "merged", t, t, closed=t, outcome="merged", impact="D", data={
            "repo": "wx/api", "number": 5000 + i, "merged_sha": sha(i), "merged_at": t.isoformat(),
            "title": "work", "paths": ["src/x.py"]}))
    for k in range(ships):
        i = min(lands - 1, (k // 3 + 1) * lands // (ships // 3) - 1)
        t = base + timedelta(minutes=20 * i + 5)
        led.put(Row(f"git:wx/api/deployments/{900000 + k}", "ship", "success", t, t, closed=t, data={
            "repo": "wx/api", "state": "success", "sha": sha(i), "environment": envs[k % 3], "via": "deployment"}))


# --- the departure files the trains and asks on the first ---------------------------------------------------------------
def test_a_departure_files_each_places_train_issue_and_asks_on_the_first_with_its_list_above(rules, tmp_path,
                                                                                            monkeypatch):
    pol = rules(PIN)
    fake, gh = hub(flows=APP_AFTER_WEB)
    board, forge, led = Filing(), HubForge(gh), SQLiteLedger()
    two_places(forge)
    fake.routes["/repos/wx/api/git/ref/heads/main"] = {"object": {"sha": N}}
    go(pol, led, board, forge, 6.5)
    got = depart(pol, led, board, forge, 7)
    assert (got.asked, got.on, got.trains) == (True, "WX-901", {"wx/api (web.yml)": "WX-901",
                                                              "wx/api (app.yml)": "WX-902"})
    web, app = board.filed["WX-901"], board.filed["WX-902"]
    assert web["title"] == f"Train {DAY} web: WX-21 and 1 change without an issue"
    assert app["title"] == f"Train {DAY} app: WX-21"
    assert (web["project"], web["parent"], web["assignee"]) == ("Operations", None, "ann")
    assert web["metadata"] == {"ledger_kind": "ask", "train_members": "WX-21,wx/api#30"}
    assert (app["assignee"], asks_on(board, "WX-902")) == (None, [])             # the follower: no ask, nobody
    assert web["description"] == (
        f"The web train of {DAY}: what a `ship` deploys of wx/api through web.yml, at 2222222. Its `ship` is asked here. "
        "Mandately keeps this list as it changes, posts the train's notes here, and closes this issue with the deploy's "
        "proof.\n\n"
        "Range: up to 2222222 on wx/api, 2 changes merged, its first deploy.\n\n"
        "Changes (2), of 2 requests: 2 accepted here.\n"
        "- WX-21 (wx/api#21), class C: WX-21 work. Review: none on record. Box: none on record. Boards: every request "
        "boards.\n"
        "- wx/api#30, class C: work. Review: none on record. Box: none on record. Boards: every request boards.\n")
    assert app["description"].startswith(f"The app train of {DAY}: what a `ship` deploys of wx/api through app.yml, "
                                         "at 2222222. It starts once the web train has shipped, on the `ship` asked on "
                                         "WX-901.")
    [ask] = asks_on(board, "WX-901")
    v = pol.version[:8]
    assert ask.startswith("ASK (ship): the web train (WX-21 and 1 change without an issue): 2 changes of 2 requests "
                          "wait for a `ship`.\nThe list above is what it deploys, at 2222222. The app train (WX-902) "
                          "follows once this one has shipped, with 1 change. Of them, WX-21 and wx/api#30 are class C work, "
                          "merged and not deployed, which ships only on a `ship` from a person who holds `ship`, given after its "
                          f"last change merged. (classes.C.ship@{v})")
    assert [c for c in board.comments if c[1].startswith("ASK (")] == [("WX-901", ask, ("ann",))]   # none on WX-1
    assert board.on("WX-21") == ["Boarded the web train WX-901: it asks and ships for this request.",
                                 "Boarded the app train WX-902: it asks and ships for this request."]
    assert board.meta["WX-21"] == {"train": "WX-901, WX-902"}
    assert board.given == [("WX-901", "ann")]
    assert depart(pol, led, board, forge, 8).stands and len(board.filed) == 2      # never a second train, nor ask
    go(pol, led, board, forge, 9)
    assert board.given == [("WX-901", "ann")] and len(board.comments) == 3

    # STK-6140: behind 10,000 merges and 500 deploys, with three places, the ledger `mand departure` opens (cli/common.py
    # `_ledger`, as the watch's pass reads it) reads every row once, never the merges again for each deploy and train:
    # on 2026-12-21 the departure read them for 40 minutes, longer each day as merges came
    from mandately.cli import common
    fake, gh = hub(flows={"wx/api": [*APP_AFTER_WEB["wx/api"], {"workflow": "api.yml", "environment": "staging"}]})
    board, forge = Filing(), HubForge(gh)
    args = SimpleNamespace(repo=None, state=str(tmp_path / "state"), unmerged=False)
    led, _ = common._ledger(args, tmp_path)
    grown(led)
    two_places(forge)
    fake.routes["/repos/wx/api/git/ref/heads/main"] = {"object": {"sha": N}}
    go(pol, led, board, forge, 6.5)
    led.db.close()
    kinds, every = [], SQLiteLedger.rows
    monkeypatch.setattr(SQLiteLedger, "rows", lambda self, kind=None, *a: kinds.append(kind) or every(self, kind, *a))
    led, _ = common._ledger(args, tmp_path, whole=True)
    began = time.process_time()
    got = depart(pol, led, board, forge, 7)
    assert time.process_time() - began < 10
    assert list(got.trains) == ["wx/api (web.yml)", "wx/api (api.yml)", "wx/api (app.yml)"] and got.asked
    assert led.live.full_reads["rows"] == 1 and kinds == []                     # the store read whole once, and so


def test_a_ship_on_the_train_issue_answers_its_ask_starts_the_trains_and_each_closes_with_its_proof(rules):
    """The asks session's seam: a `ship all` said on the train issue answers the ask standing there and starts the
    train, whose issue stays open until its deploy shipped; the app's follows, and closes with its own proof."""
    pol = rules(PIN)
    fake, gh = hub(flows=APP_AFTER_WEB)
    board, forge, led = Filing(), HubForge(gh), SQLiteLedger()
    two_places(forge)
    fake.routes["/repos/wx/api/git/ref/heads/main"] = {"object": {"sha": N}}
    go(pol, led, board, forge, 6.5)
    depart(pol, led, board, forge, 7)
    go(pol, led, board, forge, 8)
    board.say(9, "ship all", ANN, ref="WX-901")
    go(pol, led, board, forge, 10)
    assert [w for w, _ in dispatched(fake)] == ["web.yml"]
    [ask] = [r for r in led.rows(kind="ask")]
    assert (ask.refs[0], ask.state, ask.closed is not None) == ("board:WX-901", "answered", True)
    assert board.closed == [] and led.marks(shipper.TICKET + "WX-901")
    [train] = trains(led)
    assert train.data["issues"] == {"wx/api (web.yml)": "WX-901", "wx/api (app.yml)": "WX-902"}
    assert board.on("WX-901")[1:] == [
        "Heard ann's `ship all` on WX-901: this train's deploy starts once its checks have passed, and its proof comes "
        "here.",
        "Started the deploy of wx/api (web.yml) at 2222222 for ann's `ship`: 2 requests and 2 changes."]
    assert board.on("WX-902") == ["Heard ann's `ship all` on WX-901: this train starts once the web train (WX-901) has "
                                  "shipped."]
    forge.came_back(1, 14, N, "production", began=11)
    go(pol, led, board, forge, 15)
    assert board.closed == ["WX-901"]
    assert board.on("WX-901")[-1] == (
        "Shipped. The deploy of wx/api (web.yml) at 2222222 succeeded. It carried 2 changes of 2 requests: WX-21 and "
        "wx/api#30. Checks passed: deploy: conclusion. Each request this train accepted has a note.")
    assert board.on("WX-21")[-1] == "Shipped in the web train WX-901 at 2222222: its proof is on WX-901."
    assert [w for w, _ in dispatched(fake)] == ["web.yml", "app.yml"]
    forge.came_back(2, 17, N, "app-store", began=15)
    go(pol, led, board, forge, 18)
    assert board.closed == ["WX-901", "WX-902"] and board.on("WX-902")[-1].startswith("Shipped. The deploy of wx/api "
                                                                                     "(app.yml) at 2222222 succeeded.")
    go(pol, led, board, forge, 19)
    assert board.closed == ["WX-901", "WX-902"] and asks_on(board, "WX-1") == []


def test_a_word_said_without_a_departure_files_its_train_issue_so_the_proof_has_a_home(rules):
    pol = rules()
    board, forge, led = Filing(), Forge(), SQLiteLedger()
    merged_c(forge)
    board.say(6, "ship", ANN, ref="WX-21")
    go(pol, led, board, forge, 7)
    assert forge.deploys == ["wx/api"] and list(board.filed) == ["WX-901"]
    assert board.filed["WX-901"]["title"] == f"Train {DAY} wx/api: WX-21"             # no kind for its one deploy
    assert board.on("WX-901") == [
        "Heard ann's `ship` on WX-21: this train's deploy starts once its checks have passed, and its proof comes here.",
        "Started the deploy of wx/api at 1111111 (deploy.yml) for ann's `ship`: 1 request and 1 change."]
    assert board.on("WX-21") == ["Boarded the wx/api train WX-901: it asks and ships for this request."]
    forge.deployed(1, 9, M, began=7)
    go(pol, led, board, forge, 10)
    assert board.closed == ["WX-901"] and board.on("WX-901")[-1].startswith("Shipped. The deploy of wx/api at 1111111 "
                                                                            "succeeded.")


# --- a failed check, a repin, a hold, the next departure ---------------------------------------------------------------
def test_a_failed_candidate_wakes_the_role_on_the_train_issue_and_a_repin_there_asks_again_there(rules):
    pol = rules(PIN + ROW)
    board, forge, led = Filing(), Forge(), SQLiteLedger()
    merged_c(forge)
    go(pol, led, board, forge, 6)
    got = depart(pol, led, board, forge, 7)
    assert got.waits and got.trains == {"wx/api": "WX-901"} and board.comments == [
        ("WX-21", "Boarded the wx/api train WX-901: it asks and ships for this request.", ())]
    held = minter.candidate_want("candidate:wx/api", __import__("json").loads(led.marks(minter.CANDIDATE)["candidate:wx/api"]))
    assert held.issue == "WX-901"                            # the Minter's verdict goes on the train's issue
    failed(led, "candidate:wx/api", 9)
    go(pol, led, board, forge, 10)
    [(issue, agent, text)] = board.woken
    assert (issue, agent) == ("WX-901", CONDUCTOR.id) and "`repin` on WX-901" in text
    assert "Release candidate: FAILED its box check at 1111111 on box mandately-box1" in \
        board.filed["WX-901"]["description"]
    from test_ship_waits import later_fix
    later_fix(forge, 11)
    board.say(12, "repin", ANN, ref="WX-901")
    go(pol, led, board, forge, 13)
    assert board.on("WX-901")[-1] == ("Re-pinned the departure's commit to 2222222 by ann: its ask for a `ship` "
                                      "follows the release candidate's pass there.")
    verdict(led, "candidate:wx/api", True, 14)
    go(pol, led, board, forge, 15)
    [ask] = asks_on(board, "WX-901")
    assert ask.startswith("ASK (ship): the wx/api train (WX-21, WX-23): 2 changes of 2 requests wait for a `ship`.")
    assert board.given == [("WX-901", "ann")] and asks_on(board, "WX-1") == [] and board.closed == []
    assert board.filed["WX-901"]["title"] == f"Train {DAY} wx/api: WX-21, WX-23"     # rewritten at the new pin


def conductors_ask(board, minutes: float, what: str, replies: tuple[str, ...]) -> None:
    """The Conductor's ask through the `ask` tool about WX-22, on its own ask issue WX-950, as on STK-4004: the issue
    filed, then the ask as its one comment."""
    from mandately.core import asks
    board.said.append(Event("board", "issue.created", at(minutes), "WX-950", CONDUCTOR,
                            {"status": "todo", "title": f"WX-22 ask: {what}", "metadata": {"ledger_kind": "ask"},
                             "parent": "WX-22"}, id=f"b:{minutes}c"))
    ask = asks.Ask(ref="WX-22", needs="decide", who=[], what=what, why="The candidate failed; the fix is on main.",
                   options=[(r, f"{r} it") for r in replies], recommended=replies[0],
                   if_no_answer="The next departure takes the fix.", tool=True, about="WX-22")
    board.said.append(Event("board", "issue.comment", at(minutes + 0.1), "WX-950", CONDUCTOR, {"text": ask.text()},
                            id=f"b:{minutes}a"))


@pytest.mark.parametrize("what, replies", [
    ("Repin the wx/api train WX-901 onto main once the fix has merged?", ("repin", "wait")),     # STK-4004
    ("Re-pin the train now, so its release candidate is checked again?", ("repin WX-901", "wait"))])   # STK-3959
def test_stk_4116_a_repin_said_on_an_asks_own_issue_re_pins_the_train_the_ask_is_about(rules, what, replies):
    """STK-4004 (and STK-3959 before it): the Conductor's ask on a fix's request offered `repin` for a train, the owner
    said it on the ask's own issue, and nothing was re-pinned, as the shipper read `repin` on the train's issue alone; a
    step had to ask for it again there. The word is for the train the ask is about: the one its `repin` reply names,
    else the one its question names."""
    pol = rules(PIN + ROW)
    board, forge, led = Filing(), Forge(), SQLiteLedger()
    merged_c(forge)
    go(pol, led, board, forge, 6)
    depart(pol, led, board, forge, 7)
    failed(led, "candidate:wx/api", 9)
    go(pol, led, board, forge, 10)
    from test_ship_waits import later_fix
    later_fix(forge, 11)
    conductors_ask(board, 11.5, what, replies)
    board.say(12, "repin", ANN, ref="WX-950")
    go(pol, led, board, forge, 13)
    assert board.on("WX-22") == ["Re-pinned the departure's commit to 2222222 by ann: its ask for a `ship` follows the "
                                 "release candidate's pass there."]       # the reply, on the work it was said for
    verdict(led, "candidate:wx/api", True, 14)
    go(pol, led, board, forge, 15)
    [ask] = asks_on(board, "WX-901")                         # the train's ship ask, at the new pin
    assert ask.startswith("ASK (ship): the wx/api train (WX-21, WX-23): 2 changes of 2 requests wait for a `ship`.")


def test_a_repin_that_names_the_train_re_pins_it_wherever_it_is_said(rules):
    """`repin WX-901` names the issue it is for, as `rollback WX-12` does (core.commands `targets`)."""
    pol = rules(PIN + ROW)
    board, forge, led = Filing(), Forge(), SQLiteLedger()
    merged_c(forge)
    go(pol, led, board, forge, 6)
    depart(pol, led, board, forge, 7)
    failed(led, "candidate:wx/api", 9)
    go(pol, led, board, forge, 10)
    from test_ship_waits import later_fix
    later_fix(forge, 11)
    board.say(12, "repin WX-901", ANN, ref="WX-22")
    go(pol, led, board, forge, 13)
    assert board.on("WX-22") == ["Re-pinned the departure's commit to 2222222 by ann: its ask for a `ship` follows the "
                                 "release candidate's pass there."]


def test_stk_4116_a_repin_on_an_ask_that_names_no_waiting_train_re_pins_nothing_and_says_so(rules):
    pol = rules(PIN + ROW)
    board, forge, led = Filing(), Forge(), SQLiteLedger()
    merged_c(forge)
    go(pol, led, board, forge, 6)
    depart(pol, led, board, forge, 7)
    failed(led, "candidate:wx/api", 9)
    go(pol, led, board, forge, 10)
    conductors_ask(board, 11.5, "Repin WX-21 once its fix merged?", ("repin", "wait"))     # WX-21 is no train
    board.say(12, "repin", ANN, ref="WX-950")
    go(pol, led, board, forge, 13)
    assert board.on("WX-22")[-1] == "Nothing to re-pin on WX-22: no pinned `ship` waits there."
    assert not any(t.startswith("Re-pinned") for t in board.on("WX-901"))


def test_a_hold_on_the_train_issue_ends_the_waiting_train_and_closes_it_with_one_line(rules):
    pol = rules(PIN + ROW)
    board, forge, led = Filing(), Forge(), SQLiteLedger()
    merged_c(forge)
    go(pol, led, board, forge, 6)
    depart(pol, led, board, forge, 7)
    failed(led, "candidate:wx/api", 9)
    go(pol, led, board, forge, 10)
    board.say(11, "hold", ANN, ref="WX-901")
    go(pol, led, board, forge, 12)
    assert board.closed == ["WX-901"] and board.on("WX-901")[-1] == (
        "ann said `hold` on WX-901, so it asks nothing. This train starts nothing more.")


def test_a_hold_on_the_train_issue_ends_a_word_waiting_on_its_failed_check_and_closes_it(rules):
    """A `ship all` said on the control issue: its train's issue is where the FAIL's wake goes and where a `hold` ends
    the waiting train (change 2 read a `hold` only off the control issue)."""
    pol = rules(PIN + ROW)
    board, forge, led = Filing(), Forge(), SQLiteLedger()
    merged_c(forge)
    board.say(6, "ship all", ANN, ref="WX-1")
    go(pol, led, board, forge, 7)
    failed(led, "candidate:wx/api", 8)
    go(pol, led, board, forge, 9)
    assert [(r, a) for r, a, _ in board.woken] == [("WX-901", CONDUCTOR.id)] and asks_on(board, "WX-901") == []
    board.say(11, "hold", ANN, ref="WX-901")
    go(pol, led, board, forge, 12)
    assert board.closed == ["WX-901"] and board.on("WX-901")[-1] == (
        "The deploy of wx/api is held: its release candidate at 1111111 FAILED, and ann said `hold`.")
    assert led.marks("ship:") == {} and board.on("WX-1") == []


def test_a_failed_deploy_keeps_its_issue_open_and_the_next_ship_there_takes_it(rules):
    pol = rules()
    board, forge, led = Filing(), Forge(), SQLiteLedger()
    merged_c(forge)
    board.say(6, "ship", ANN, ref="WX-21")
    go(pol, led, board, forge, 7)
    forge.deployed(1, 9, M, state="failure", began=7)
    go(pol, led, board, forge, 10)
    assert board.closed == [] and board.on("WX-901")[-1] == "The deploy of wx/api at 1111111 failed."
    assert board.on("WX-901")[-2].startswith("ASK (ship): The deploy of wx/api at 1111111 failed.")
    assert board.given == [("WX-901", "ann")]
    board.say(11, "ship", ANN, ref="WX-901")
    go(pol, led, board, forge, 12)
    assert forge.deploys == ["wx/api", "wx/api"] and list(board.filed) == ["WX-901"]
    assert [r.data["issues"] for r in trains(led)] == [{"wx/api": "WX-901"}, {"wx/api": "WX-901"}]
    forge.deployed(2, 14, M, began=12)
    go(pol, led, board, forge, 15)
    assert board.closed == ["WX-901"]


def test_the_next_departure_at_another_commit_supersedes_an_open_train_issue_with_one_line(rules):
    pol = rules(PIN + ROW)
    board, forge, led = Filing(), Forge(), SQLiteLedger()
    merged_c(forge)
    go(pol, led, board, forge, 6)
    depart(pol, led, board, forge, 7)
    failed(led, "candidate:wx/api", 9)
    go(pol, led, board, forge, 10)
    from test_ship_waits import later_fix
    later_fix(forge, 11)
    go(pol, led, board, forge, 12)
    got = depart(pol, led, board, forge, 13)
    assert got.trains == {"wx/api": "WX-902"} and board.closed == ["WX-901"]
    assert board.on("WX-901")[-1] == (f"Superseded by the departure of {at(13).day} {at(13):%B %H:%M} UTC, which ships "
                                      "2222222: this train starts nothing more, and WX-902 is the next.")


def test_a_train_whose_work_shipped_another_way_closes_with_one_line_at_the_next_departure(rules):
    pol = rules(PIN)
    board, forge, led = Filing(), Forge(), SQLiteLedger()
    merged_c(forge)
    go(pol, led, board, forge, 6)
    depart(pol, led, board, forge, 7)
    forge.deployed(1, 8, M, began=7.5)                      # a deploy by hand shipped it
    go(pol, led, board, forge, 9)
    assert depart(pol, led, board, forge, 10).named == [] and board.closed == ["WX-901"]
    assert board.on("WX-901")[-1] == "Nothing waits for a `ship` at its commit any more. This train starts nothing more."
    assert [r.state for r in led.rows(kind="ask")] == ["moved"]


# --- who boards, a change with no issue, the inputs -------------------------------------------------------------------
BOARDS = """train_board:
  - {when: [after], then: skip, why: "C3: its `after` is unmet"}
  - {when: [expedite], then: skip, why: "C4: expedite ships alone"}
  - {when: [no_code], then: skip, why: "C5: nothing to ship"}
  - {when: ["not live_check"], then: skip, why: "C3: no live check yet"}
  - {when: [], then: board, why: "C7: boards the train"}
"""


def test_who_boards_is_the_train_board_rows_and_a_request_they_skip_rides_along_and_still_deploys(rules):
    pol = rules("never_deploys: {match: ['^docs/']}\n", board=BOARDS)
    board, forge, led = Filing(), Forge(), SQLiteLedger()
    board.said.append(Event("board", "issue.edited", at(1), "WX-22", ANN,
                            {"action": "metadata_updated", "metadata": {"class": "expedite"}}, id="m:22"))
    merged_c(forge)
    forge.pr(22, 2, B, issue="WX-22")
    forge.landed(22, 6, N, "WX-22")
    forge.pr(23, 6.5, A, issue="WX-23")
    forge.landed(23, 7, "3" * 40, "WX-23", paths=("docs/x.md",))
    board.say(8, "ship all", ANN, ref="WX-1")
    go(pol, led, board, forge, 9)
    text = board.filed["WX-901"]["description"]
    assert board.filed["WX-901"]["title"] == f"Train {DAY} wx/api: WX-21"
    assert "Changes (3), of 3 requests: 1 accepted here, 2 riding along." in text
    assert "- WX-22 (wx/api#22), class D: WX-22 work. Review: none on record. Box: none on record. Rides along, not " \
           "accepted here: C4: expedite ships alone." in text
    assert "Rides along, not accepted here: C5: nothing to ship." in text and "Boards: C7: boards the train." in text
    assert board.on("WX-22") == [] and forge.deploys == ["wx/api"]                    # it deploys all the same


def test_a_change_with_no_issue_is_counted_in_words_and_its_box_and_review_verdicts_are_listed(rules):
    from mandately.core.ledger import Row
    pol = rules()
    board, forge, led = Filing(), Forge(), SQLiteLedger()
    forge.pr(30, 2, B, issue=None)
    forge.landed(30, 5, M, None)
    board.say(6, "ship all", ANN, ref="WX-1")
    go(pol, led, board, forge, 5.5)
    led.put(Row("box:wx/api#30/1", "box", "up", at(4), at(4), refs=["git:wx/api#30"], data={"issue": "WX-1", "verdict": {
        "key": "k", "sha": B, "passed": True}}))
    go(pol, led, board, forge, 7)
    assert board.filed["WX-901"]["title"] == f"Train {DAY} wx/api: 1 change without an issue"
    assert "- wx/api#30, class C: work. Review: none on record. Box: passed at bbbbbbb, its verdict and pictures on " \
           "WX-1. Boards: every request" in board.filed["WX-901"]["description"]


class Looking(Filing):
    """A board that also attaches files and gives the images of an issue's latest comment that has some before a time,
    `frames` {issue: (posted at, {name: bytes, None for one it cannot give})}."""

    def __init__(self, frames: dict | None = None) -> None:
        super().__init__()
        self.frames, self.read, self.attached = frames or {}, [], []

    def comment_images(self, ref, before, most, under):
        self.read.append((ref, before, most, under))
        got = self.frames.get(ref)
        return got if got and got[0] < before else None

    def comment_files(self, ref, text, files):
        self.attached.append((ref, text, dict(files)))
        return "c-files"


def looked(led, word: str | None = "ok", check: str = "visual", on: str = "WX-21", mark: str | None = None) -> None:
    """The consent of `on` (WX-21, or WX-20, the request above it) says `check: <check>`, WX-21's own `check` metadata
    is `mark`, and WX-21's `ASK (test)`, asked at minute 4 on its ask issue WX-950, has `word` from ann at minute 5
    (None: no answer yet)."""
    from mandately.core.ledger import Row
    row = led.get("board:WX-21")
    if on != "WX-21":
        row.data["parent"] = on
        if mark:
            row.data["metadata"] = {**(row.data.get("metadata") or {}), "check": mark}
        led.put(row)
        row = Row(f"board:{on}", "request", "open", at(0), at(0), data={"metadata": {"check": "auto"}})
    row.consent = {**row.consent, "description": f"scope: wx/api:src/*\ncheck: {check}"}
    led.put(row)
    said = {"took": word, "word": word, "by": "ann", "said_at": at(5).isoformat()} if word else {}
    led.put(Row("board:WX-21/asks/b:look", "ask", "answered" if word else "open", at(4), at(5),
                closed=at(5) if word else None, refs=["board:WX-21", "board:WX-950"],
                data={"needs": "test", "child": "WX-950", "to": "ann", **said}))


def look_train(rules, frames: dict | None = None, word: str | None = "ok", **how):
    """WX-21's change merged, its look as `looked` says, and a `ship` said on WX-21 at minute 6: its train issue
    WX-901 is filed, and stays open while it deploys."""
    pol, board, forge, led = rules(), Looking(frames), Forge(), SQLiteLedger()
    merged_c(forge)
    go(pol, led, board, forge, 5.5)
    looked(led, word, **how)
    board.say(6, "ship", ANN, ref="WX-21")
    go(pol, led, board, forge, 7)
    go(pol, led, board, forge, 8)
    return pol, board, forge, led


FRAMES = {"WX-21": (at(3), {"overview-400.png": b"png 400", "overview-1280.png": b"png 1280"})}


@pytest.mark.parametrize("on", ["WX-21", "WX-20"])
def test_a_visual_changes_look_is_named_on_its_train_issue_and_its_frames_attached_once(rules, on):
    """STK-4019: the look moved before merge (STK-4012), and the train issue said nothing of it (STK-4011). A change
    whose check is visual (the `check:` line of its issue's consent, else its request's; a team's metadata word is no
    check, STK-3626) names who said `ok` to its `ASK (test)`, on which issue and when, and the frames of the latest
    comment with images before that ask go on the train issue once, under the control plane's caps
    (tools/shipper.py:1031, :1064-1095)."""
    pol, board, forge, led = look_train(rules, FRAMES, on=on)
    said = f"`ok` by ann on WX-950, {ship_summary.at_time(at(5))}"
    assert f"- WX-21 (wx/api#21), class C: WX-21 work. Review: none on record. Box: none on record. Look: {said}. " \
           "Boards: every request boards." in board.filed["WX-901"]["description"]
    assert board.attached == [("WX-901", f"The look of WX-21 (wx/api#21): {said}. Its frames, as they were looked at, "
                                         "are attached.", FRAMES["WX-21"][1])]
    assert set(board.read) == {(k, at(4), 20, 3_000_000) for k in {"WX-21", on}}       # its issue and its request
    go(pol, led, board, forge, 9)
    assert len(board.attached) == 1 and not [t for t in board.on("WX-901") if t.startswith("The look of")]


def test_a_visual_change_whose_look_has_no_ok_says_none_on_record_and_attaches_nothing(rules):
    _, board, _, _ = look_train(rules, FRAMES, word=None)
    assert "Box: none on record. Look: none on record. Boards:" in board.filed["WX-901"]["description"]
    assert (board.attached, board.read) == ([], [])


def test_a_change_whose_check_is_not_visual_has_no_look_even_with_an_ok(rules):
    _, board, _, _ = look_train(rules, FRAMES, check="auto")
    assert "Look:" not in board.filed["WX-901"]["description"]
    assert (board.attached, board.read) == ([], [])


@pytest.mark.parametrize("look_paths, on, mark, line", [
    (None, "WX-21", None, "Look: none on record. "), ('["src/*"]', "WX-21", None, "Look: none on record. "),
    ('["ui/*", "wx/api:docs/*"]', "WX-21", None, None), ('["ui/*", "wx/api:docs/*"]', "WX-20", None, None),
    ('["ui/*", "wx/api:docs/*"]', "WX-20", "visual", "Look: none on record. ")])
def test_stk_4724_a_visual_change_that_touches_no_look_path_shows_no_missing_look(rules, tmp_path, look_paths, on,
                                                                                  mark, line):
    """STK-4722: under sensitive.yml `look_paths` a visual change asks a look only when it touches one, so the train's
    list names no missing look for WX-21's change, which touched `src/x.py` alone, under its own `check:` line or its
    request's; without the key, or with a path it touched, or when the item's own `check` metadata says `visual` (the
    owner's `item` on STK-6514), its look is none on record."""
    if look_paths is not None:
        f = tmp_path / ".mandately" / "sensitive.yml"
        f.write_text(f.read_text() + f"look_paths: {look_paths}\n")
    _, board, _, _ = look_train(rules, FRAMES, word=None, on=on, mark=mark)
    text = board.filed["WX-901"]["description"]
    assert ("Look:" not in text) if line is None else (line in text)
    assert (board.attached, board.read) == ([], [])


@pytest.mark.parametrize("frames, attached, line", [
    ({"WX-21": (at(3), {"a.png": b"png", "b.png": None})}, {"a.png": b"png"},
     "Its frames, as they were looked at, are attached. Missing, as they could not be read: b.png."),
    ({"WX-21": (at(3), {"a.png": None})}, None, "None of its frames could be read. Missing, as they could not be "
                                                "read: a.png."),
    ({"WX-21": (at(4.5), {"late.png": b"png"})}, None, "No comment before its ask had frames.")])
def test_a_frame_that_cannot_be_read_is_named_as_missing_and_the_train_issue_is_still_written(rules, frames, attached,
                                                                                             line):
    _, board, _, _ = look_train(rules, frames)
    assert "Look: `ok` by ann on WX-950" in board.filed["WX-901"]["description"]
    text = f"The look of WX-21 (wx/api#21): `ok` by ann on WX-950, {ship_summary.at_time(at(5))}. {line}"
    assert board.attached == ([("WX-901", text, attached)] if attached else [])
    assert [t for t in board.on("WX-901") if t.startswith("The look of")] == ([] if attached else [text])


def test_a_board_that_refuses_the_frames_leaves_the_list_written_and_posts_them_on_a_later_pass(rules):
    pol, board, forge, led = rules(), Looking(FRAMES), Forge(), SQLiteLedger()
    merged_c(forge)
    go(pol, led, board, forge, 5.5)
    looked(led)
    board.comment_images = lambda *a: (_ for _ in ()).throw(ValueError("the board is down"))
    board.say(6, "ship", ANN, ref="WX-21")
    go(pol, led, board, forge, 7)
    assert "Look: `ok` by ann" in board.filed["WX-901"]["description"] and board.attached == []
    del board.comment_images
    go(pol, led, board, forge, 8)
    assert [r for r, _, _ in board.attached] == ["WX-901"]


class Inputs(Forge):
    """A forge that also reads the inputs its deploy would send, a team script's among them."""
    capabilities = Forge.capabilities | {"inputs"}

    def __init__(self, fails: bool = False) -> None:
        super().__init__()
        self.fails, self.read = fails, []

    def inputs(self, repo, sha, **given):
        self.read.append(sha)
        if self.fails:
            raise ValueError("the input `services` of deploy.yml has no value: `ship_services.py` exited 1")
        return {"sha": sha, "services": "api,renderer"}


@pytest.mark.parametrize("fails, line", [
    (False, "Services: `services` api,renderer, as its deploy would be sent them at 1111111."),
    (True, "Services: could not be read: the input `services` of deploy.yml has no value: `ship_services.py` exited "
           "1.")])
def test_the_inputs_its_deploy_would_send_are_listed_once_per_range_and_a_failed_read_never_stops_the_filing(
        rules, fails, line):
    pol = rules(PIN + ROW)
    board, forge, led = Filing(), Inputs(fails), SQLiteLedger()
    merged_c(forge)
    go(pol, led, board, forge, 6)
    depart(pol, led, board, forge, 7)
    go(pol, led, board, forge, 8)
    go(pol, led, board, forge, 9)
    assert line in board.filed["WX-901"]["description"].splitlines() and forge.read == [M]


# --- without the row, or a board that files nothing ---------------------------------------------------------------------
def ask_where(p, board) -> shipper.Departure:
    forge, led = Forge(), SQLiteLedger()
    merged_c(forge)
    go(p, led, board, forge, 6)
    return depart(p, led, board, forge, 7)


def test_without_the_tables_or_on_a_board_that_files_nothing_the_ask_goes_where_it_went(pol, rules):
    for p, board in ((pol, Filing()), (rules(), Team())):
        got = ask_where(p, board)
        assert (got.asked, got.on, got.trains) == (True, "WX-1", {})
        assert all(f["parent"] == "WX-1" for f in getattr(board, "filed", {}).values())     # its own ask issue


def test_a_team_with_mandatelys_own_tables_alone_files_its_trains_and_every_request_boards(with_ship, tmp_path):
    """A selection.yml of Mandately's own tables alone (the loop breaker and the train tables, core.selection OWN), none
    of the control plane's: the train has its issue, and with no `train_board` rows every request boards."""
    (tmp_path / ".mandately" / "selection.yml").write_text(LOOP + FILE + REUSE + ASK + CLOSE)
    pol = with_ship(TRAIN)
    board, forge, led = Filing(), Forge(), SQLiteLedger()
    merged_c(forge)
    board.say(6, "ship", ANN, ref="WX-21")
    go(pol, led, board, forge, 7)
    assert list(board.filed) == ["WX-901"] and board.filed["WX-901"]["project"] == "Operations"
    assert "Boards: every request at the train's commit boards, with no `train_board` rows." in \
        board.filed["WX-901"]["description"]


# --- each table's rows decide, not code ---------------------------------------------------------------------------------
def test_train_file_rows_say_where_a_train_is_filed_or_that_it_has_no_issue(rules):
    other = "train_file:\n  - {when: [board_files], then: Releases, why: \"ours go to Releases\"}\n" \
            "  - {when: [], then: control, why: \"none\"}\n"
    board = Filing()
    assert ask_where(rules(PIN, file=other), board).on == "WX-901" and board.filed["WX-901"]["project"] == "Releases"
    board = Filing()
    got = ask_where(rules(PIN, file="train_file:\n  - {when: [], then: control, why: \"under the control issue\"}\n"),
                    board)
    assert (got.on, got.trains, [f["parent"] for f in board.filed.values()]) == ("WX-1", {}, ["WX-1"])


def test_train_reuse_rows_say_whether_the_next_ship_takes_a_failed_trains_issue(rules):
    pol = rules(reuse="train_reuse:\n  - {when: [], then: new, why: \"each ship its own issue\"}\n")
    board, forge, led = Filing(), Forge(), SQLiteLedger()
    merged_c(forge)
    board.say(6, "ship", ANN, ref="WX-21")
    go(pol, led, board, forge, 7)
    forge.deployed(1, 9, M, state="failure", began=7)
    go(pol, led, board, forge, 10)
    board.say(11, "ship", ANN, ref="WX-901")
    go(pol, led, board, forge, 12)
    assert list(board.filed) == ["WX-901", "WX-902"] and board.closed == []
    assert [r.data["issues"] for r in trains(led)] == [{"wx/api": "WX-901"}, {"wx/api": "WX-902"}]


def test_train_ask_rows_say_which_trains_issue_carries_the_ask(rules):
    pol = rules(PIN, ask="train_ask:\n  - {when: [\"not goes_after\"], then: follows, why: \"the app asks\"}\n"
                         "  - {when: [], then: ask, why: \"it asks\"}\n")
    fake, gh = hub(flows=APP_AFTER_WEB)
    board, forge, led = Filing(), HubForge(gh), SQLiteLedger()
    two_places(forge)
    fake.routes["/repos/wx/api/git/ref/heads/main"] = {"object": {"sha": N}}
    go(pol, led, board, forge, 6.5)
    got = depart(pol, led, board, forge, 7)
    assert got.on == "WX-902" and asks_on(board, "WX-901") == [] and board.given == [("WX-902", "ann")]
    assert "It ships on the `ship` asked on WX-902." in board.filed["WX-901"]["description"]


def test_train_close_rows_say_when_a_trains_issue_closes(rules):
    pol = rules(close="train_close:\n  - {when: [failed], then: close, why: \"a failure ends it here\"}\n"
                      "  - {when: [], then: open, why: \"the rest\"}\n")
    board, forge, led = Filing(), Forge(), SQLiteLedger()
    merged_c(forge)
    board.say(6, "ship", ANN, ref="WX-21")
    go(pol, led, board, forge, 7)
    forge.deployed(1, 9, M, state="failure", began=7)
    go(pol, led, board, forge, 10)
    assert board.closed == ["WX-901"] and board.on("WX-901")[-1] == "The deploy of wx/api at 1111111 failed."


def test_multica_writes_a_train_issues_title_with_its_description():
    from fake_http import WS, board as multica_board
    b, fake = multica_board(writes=True)
    b.set_description("WX-901", "The web train ...", title="Train 2026-11-14 web: WX-21")
    assert fake.sent == [("PUT", "/api/issues/WX-901", {"workspace_id": WS},
                          {"description": "The web train ...", "title": "Train 2026-11-14 web: WX-21"})]


# --- each train's ask waits on its own release candidate (STK-3765 item 12, STK-4123) ---------------------------------
# The control plane is the spec: one ship task per train, each asking once its own candidate passed (its
# tools/shipper.py:2101-2139 candidate_state, :3503-3519), so neither a FAILED nor a running app check held the web's
# ask; its app train went after the web train (:700-705, :715-727 `web_leg`). The departure of 2026-11-20 17:30Z waited
# on the app's FAIL with the web's candidate passed (STK-3980, STK-3981); the one of 2026-11-23 on the app's re-run, the
# web's candidate passed at 21:04, until the owner said `ship all` unasked at 21:15.
EACH = ("candidate:\n  - {deploy: app.yml, verify: 'bash app.sh', wait_min: 240, wake: Conductor, stall_min: 45}\n"
        "  - {deploy: web.yml, verify: 'bash web.sh', wait_min: 180, wake: Conductor, stall_min: 45}\n")
WEB, APP = "candidate:wx/api (web.yml)", "candidate:wx/api (app.yml)"


def departed(rules, more: str = "", pol=None, board=None):
    """WX-21 on both trains' paths and wx/api#30 on the web's, at 2222222; the departure filed WX-901 (web, which asks)
    and WX-902 (app, which goes after it) and waits for both release candidates. `more`: more of ship.yml; `pol` and
    `board`: a policy and a board of the test's own (no train issues then)."""
    filing = pol is None
    pol = pol or rules(PIN + EACH + more)
    fake, gh = hub(flows=APP_AFTER_WEB)
    board, forge, led = board or Filing(), HubForge(gh), SQLiteLedger()
    two_places(forge)
    fake.routes["/repos/wx/api/git/ref/heads/main"] = {"object": {"sha": N}}
    go(pol, led, board, forge, 6.5)
    got = depart(pol, led, board, forge, 7)
    assert got.waits and got.trains == ({"wx/api (web.yml)": "WX-901", "wx/api (app.yml)": "WX-902"} if filing else {})
    assert sorted(led.marks(minter.CANDIDATE)) == [APP, WEB]
    return pol, fake, board, forge, led


def test_a_train_whose_check_passed_is_asked_alone_once_the_other_failed_and_its_ship_starts_it_alone(rules):
    pol, fake, board, forge, led = departed(rules)
    verdict(led, WEB, True, 8)
    failed(led, APP, 9)
    go(pol, led, board, forge, 10)
    [ask] = asks_on(board, "WX-901")
    v = pol.version[:8]
    assert ask.startswith("ASK (ship): the web train (WX-21 and 1 change without an issue): 2 changes of 2 requests "
                          "wait for a `ship`.\nThe list above is what it deploys, at 2222222. Of them, WX-21 and "
                          "wx/api#30 are class C work, merged and not deployed, which ships only on a `ship` from a "
                          f"person who holds `ship`, given after its last change merged. (classes.C.ship@{v})")
    [row] = [r for r in led.rows(kind="ask") if r.closed is None]
    assert (row.data["units"], row.data["issues"], row.data["pin"]) == (["wx/api (web.yml)"],
                                                                       {"wx/api (web.yml)": "WX-901"}, {"wx/api": N})
    assert asks_on(board, "WX-902") == [] and [(r, a) for r, a, _ in board.woken] == [("WX-902", CONDUCTOR.id)]
    assert shipper.not_asking(led) == (
        "Asked for the `ship` of wx/api (web.yml); not asking for the rest yet: the release candidate check of wx/api "
        "(app.yml) at 2222222 FAILED, and the Conductor has it.")
    assert "Its `ship` is asked here once its release candidate passed." in board.filed["WX-902"]["description"]
    go(pol, led, board, forge, 10.5)
    assert len(asks_on(board, "WX-901")) == 1               # asked once
    board.say(11, "ship all", ANN, ref="WX-901")
    go(pol, led, board, forge, 12)
    assert [w for w, _ in dispatched(fake)] == ["web.yml"]
    [train] = trains(led)
    assert train.data["issues"] == {"wx/api (web.yml)": "WX-901"} and list(train.data["repos"]) == ["wx/api (web.yml)"]
    assert not [t for t in board.on("WX-902") if t.startswith("Heard")]     # the app's train is not this word's
    forge.came_back(1, 14, N, "production", began=12)
    go(pol, led, board, forge, 15)
    go(pol, led, board, forge, 16)
    assert [w for w, _ in dispatched(fake)] == ["web.yml"] and board.closed == ["WX-901"]   # the app never started
    assert led.marks("ship:") == {} and list(led.marks(shipper.ASKING)) and "WX-902" not in board.closed
    forge.pr(31, 16.5, C, issue="WX-23")                    # the app's fix lands; a person re-pins its train
    forge.landed(31, 17, G, "WX-23", paths=("app/y.tsx",))
    fake.routes["/repos/wx/api/git/ref/heads/main"] = {"object": {"sha": G}}
    board.say(18, "repin", ANN, ref="WX-902")
    go(pol, led, board, forge, 19)
    assert json.loads(led.marks(minter.CANDIDATE)[APP])["sha"] == G and asks_on(board, "WX-902") == []
    verdict(led, APP, True, 20)
    go(pol, led, board, forge, 21)
    [app] = asks_on(board, "WX-902")
    assert app.startswith("ASK (ship): the app train (WX-21, WX-23): 2 changes of 2 requests wait for a `ship`.")
    assert led.marks(shipper.ASKING) == {} and len(asks_on(board, "WX-901")) == 1
    board.say(22, "ship all", ANN, ref="WX-902")
    go(pol, led, board, forge, 23)
    assert dispatched(fake)[-1] == ("app.yml", {"ref": "main", "inputs": {"sha": G, "mode": "ota", "native": "false"}})


def test_when_every_train_passed_one_ask_ships_them_all_as_before(rules):
    pol, fake, board, forge, led = departed(rules)
    verdict(led, WEB, True, 8)
    verdict(led, APP, True, 9)
    go(pol, led, board, forge, 10)
    [ask] = asks_on(board, "WX-901")
    assert "The app train (WX-902) follows once this one has shipped, with 1 change." in ask
    [row] = [r for r in led.rows(kind="ask") if r.closed is None]
    assert "units" not in row.data and led.marks(shipper.ASKING) == {} and asks_on(board, "WX-902") == []
    board.say(11, "ship all", ANN, ref="WX-901")
    go(pol, led, board, forge, 12)
    forge.came_back(1, 14, N, "production", began=12)
    go(pol, led, board, forge, 15)
    assert [w for w, _ in dispatched(fake)] == ["web.yml", "app.yml"]


def test_while_the_others_check_still_runs_a_train_whose_check_passed_is_asked_alone(rules):
    """2026-11-23: the web's candidate passed at 21:04 while the app's ran again; the web is asked then, not after."""
    pol, fake, board, forge, led = departed(rules)
    verdict(led, WEB, True, 8)
    go(pol, led, board, forge, 8.5)
    [ask] = asks_on(board, "WX-901")
    assert ask.startswith("ASK (ship): the web train (WX-21 and 1 change without an issue)")
    [row] = [r for r in led.rows(kind="ask") if r.closed is None]
    assert row.data["units"] == ["wx/api (web.yml)"] and asks_on(board, "WX-902") == []
    assert shipper.not_asking(led) == ("Asked for the `ship` of wx/api (web.yml); not asking for the rest yet: waiting "
                                       "for the release candidate check of wx/api (app.yml) at 2222222.")
    assert json.loads(led.marks(minter.CANDIDATE)[APP])["sha"] == N     # the app's check is still asked for
    go(pol, led, board, forge, 9)
    assert len(asks_on(board, "WX-901")) == 1               # asked once
    failed(led, APP, 9.5)                                   # the app's check then fails: the web's ask stands
    go(pol, led, board, forge, 10)
    assert len(asks_on(board, "WX-901")) == 1 and asks_on(board, "WX-902") == []
    assert shipper.not_asking(led) == (
        "Asked for the `ship` of wx/api (web.yml); not asking for the rest yet: the release candidate check of wx/api "
        "(app.yml) at 2222222 FAILED, and the Conductor has it.")
    board.say(11, "ship all", ANN, ref="WX-901")
    go(pol, led, board, forge, 12)
    assert [w for w, _ in dispatched(fake)] == ["web.yml"]  # the web alone


def test_a_train_that_goes_after_one_asked_alone_waits_for_it_to_ship_before_its_own_ask(rules):
    """The app (after the web) passes while the web's ask waits for its `ship`: the app is asked only once the web has
    shipped, then its own `ship` starts it."""
    pol, fake, board, forge, led = departed(rules)
    verdict(led, WEB, True, 8)
    go(pol, led, board, forge, 8.5)
    assert len(asks_on(board, "WX-901")) == 1
    verdict(led, APP, True, 9)
    go(pol, led, board, forge, 9.5)
    assert len(asks_on(board, "WX-901")) == 1 and asks_on(board, "WX-902") == []    # the web has not shipped
    [rec] = [json.loads(v) for v in led.marks(shipper.ASKING).values()]
    assert rec["asked"] == ["wx/api (web.yml)"] and shipper.not_asking(led) == (
        "Asked for the `ship` of wx/api (web.yml); not asking for the rest yet: wx/api (app.yml) goes after wx/api "
        "(web.yml), which has not shipped yet.")
    board.say(10, "ship all", ANN, ref="WX-901")
    go(pol, led, board, forge, 11)
    assert [w for w, _ in dispatched(fake)] == ["web.yml"] and asks_on(board, "WX-902") == []
    forge.came_back(1, 13, N, "production", began=11)
    go(pol, led, board, forge, 14)
    go(pol, led, board, forge, 15)
    [app] = asks_on(board, "WX-902")                        # the web shipped: the app's own ask
    assert app.startswith("ASK (ship): the app train (WX-21)") and led.marks(shipper.ASKING) == {}
    board.say(16, "ship all", ANN, ref="WX-902")
    go(pol, led, board, forge, 17)
    assert [w for w, _ in dispatched(fake)] == ["web.yml", "app.yml"]


def test_after_a_repin_a_train_that_goes_after_one_asked_alone_is_asked_once_that_ones_own_train_shipped(rules):
    """2026-12-04: the web, asked alone, shipped 2222222; the app's check had FAILED there. Its fix landed, and so did a
    change on the web's paths, and a person's `repin` on the app's issue moved the departure's commit to main, where the
    web has work again. The app passed there, and its ask waited on "goes after wx/api (web.yml), which has not shipped
    yet" for good: the web, asked about alone, is never asked about again at those pins. It waits for its own web train
    to be live, as the control plane's app leg did, and is asked once that one shipped."""
    pol, fake, board, forge, led = departed(rules)
    verdict(led, WEB, True, 8)
    failed(led, APP, 9)
    go(pol, led, board, forge, 10)
    board.say(11, "ship all", ANN, ref="WX-901")
    go(pol, led, board, forge, 12)
    forge.came_back(1, 14, N, "production", began=12)
    go(pol, led, board, forge, 15)
    go(pol, led, board, forge, 16)
    assert board.closed == ["WX-901"]                       # the web shipped 2222222
    forge.pr(31, 16.2, C, issue="WX-23")                    # the app's fix, then a change on the web's paths
    forge.landed(31, 16.5, "4" * 40, "WX-23", paths=("app/y.tsx",))
    forge.pr(32, 16.6, B, issue="WX-24")
    forge.landed(32, 17, G, "WX-24", paths=("src/z.py",))
    fake.routes["/repos/wx/api/git/ref/heads/main"] = {"object": {"sha": G}}
    board.say(18, "repin", ANN, ref="WX-902")
    go(pol, led, board, forge, 19)
    [rec] = [json.loads(v) for v in led.marks(shipper.ASKING).values()]
    assert rec["pins"] == {"wx/api": G} and rec["asked"] == ["wx/api (web.yml)"]
    assert "wx/api (web.yml)" in [u for u, *_ in shipper._places_at(rec["pins"], forge, led)]   # work there again
    verdict(led, APP, True, 20)
    go(pol, led, board, forge, 21)
    assert shipper.not_asking(led) is None                  # it asks: no wait left to name
    [app] = asks_on(board, "WX-902")
    assert app.startswith("ASK (ship): the app train (WX-21, WX-23)")
    assert led.marks(shipper.ASKING) == {} and len(asks_on(board, "WX-901")) == 1    # the web is not asked again
    board.say(22, "ship all", ANN, ref="WX-902")
    go(pol, led, board, forge, 23)
    assert [w for w, _ in dispatched(fake)] == ["web.yml", "app.yml"]
    assert dispatched(fake)[-1] == ("app.yml", {"ref": "main", "inputs": {"sha": G, "mode": "ota", "native": "false"}})


@pytest.mark.parametrize("state, how", [("failure", "failed"), ("cancelled", "stopped")])
def test_when_the_webs_deploy_fails_after_its_ship_the_apps_wait_says_so_and_health_names_it(rules, state, how):
    """STK-4180: the web, asked alone, ships and its deploy fails (or is cancelled). The app's wait names that and the
    web's issue, where it waited silently for a `repin` or the next departure, and Health names it, as the control
    plane's `web_leg` stopped the app's leg on a web train that failed or was cancelled (tools/shipper.py:715-727)."""
    from mandately.core import health
    pol, fake, board, forge, led = departed(rules)
    verdict(led, WEB, True, 8)
    go(pol, led, board, forge, 8.5)
    verdict(led, APP, True, 9)
    go(pol, led, board, forge, 9.5)
    board.say(10, "ship all", ANN, ref="WX-901")
    go(pol, led, board, forge, 11)
    assert shipper.behind(led) == []                        # the web rides: the app waits for it to ship
    forge.came_back(1, 13, N, "production", state=state, began=11)
    go(pol, led, board, forge, 14)
    go(pol, led, board, forge, 15)
    assert [w for w, _ in dispatched(fake)] == ["web.yml"] and asks_on(board, "WX-902") == []
    assert shipper.not_asking(led) == (
        "Asked for the `ship` of wx/api (web.yml); not asking for the rest yet: wx/api (app.yml) goes after wx/api "
        f"(web.yml), whose deploy {how} on WX-901, so it does not go: a fix there first, then a `repin` on WX-902 asks "
        "for it again.")
    [f] = [f for f in health.check(pol, led, at(16), at(0)) if f.kind == "after_failed"]
    assert (f.units, f.data["behind"][0]["unit"]) == (["board:WX-901"], "wx/api (app.yml)")
    assert core_lines.health_line(f, at(16), 24) == (
        "Trains behind a failed or stopped deploy: 1 (wx/api (app.yml) after wx/api (web.yml), which "
        f"{how} on WX-901). Each goes once that one ships: a fix there, then a `repin`.")
    forge.pr(31, 16.5, C, issue="WX-23")                    # the web's fix lands; a person re-pins the app's train
    forge.landed(31, 17, G, "WX-23", paths=("src/z.py",))
    fake.routes["/repos/wx/api/git/ref/heads/main"] = {"object": {"sha": G}}
    board.say(18, "repin", ANN, ref="WX-902")
    go(pol, led, board, forge, 19)
    assert shipper.behind(led) == [] and "goes after" not in shipper.not_asking(led)
    assert board.on("WX-902")[-1].startswith("Re-pinned the departure's commit to 3333333 by ann")


def test_a_train_that_goes_after_one_that_failed_waits_with_it(rules):
    pol, fake, board, forge, led = departed(rules)
    failed(led, WEB, 8)
    verdict(led, APP, True, 9)
    go(pol, led, board, forge, 10)
    assert asks_on(board, "WX-901") == [] and asks_on(board, "WX-902") == []
    assert shipper.not_asking(led) == ("Not asking for a `ship` yet: the release candidate check of wx/api (web.yml) "
                                       "at 2222222 FAILED, and the Conductor has it.")


def test_a_hold_on_the_waiting_trains_issue_ends_its_wait_and_leaves_the_train_asked_alone_with_its_ask(rules):
    pol, fake, board, forge, led = departed(rules)
    verdict(led, WEB, True, 8)
    failed(led, APP, 9)
    go(pol, led, board, forge, 10)
    board.say(11, "hold", ANN, ref="WX-902")
    go(pol, led, board, forge, 12)
    assert board.closed == ["WX-902"] and led.marks(shipper.ASKING) == {}
    assert board.on("WX-902")[-1] == "ann said `hold` on WX-902, so it asks nothing. This train starts nothing more."
    [row] = [r for r in led.rows(kind="ask") if r.closed is None]
    assert row.refs == ["board:WX-901"] and len(asks_on(board, "WX-901")) == 1
    board.say(13, "ship all", ANN, ref="WX-901")
    go(pol, led, board, forge, 14)
    assert [w for w, _ in dispatched(fake)] == ["web.yml"]


# --- a `ship` after the web train's preflight failed starts the web again, never the waiting app ---------------------
# On 2026-11-21 the web was asked alone (the app's check FAILED) and `ship all` started it; its preflight failed, and
# `ship all` on its issue at 09:40 answered the preflight ask. That word read no pinned ask, so it took the departure's
# places not asked yet, the app alone: the app's train stopped on its FAILED check and the web was not deployed
# (STK-3765 item 12, the 01a1fd7a train). A word on a train's issue starts that train (`_ticket_units`), and one that
# answers an ask about a train that stopped before its deploy starts that train's places again (`_ask_pin`).
RUNS = "preflight:\n  runs:\n    - {name: path-smoke, run: 'bash scripts/smoke.sh', limit_s: 1500, wait_min: 40}\n"


def smoke(led, place: str, code: int, minutes: float) -> None:
    """Answer the one preflight run asked for the deploy `place` names, as `mand preflight` does on the team's machine."""
    [(ref, raw)] = [(k, v) for k, v in led.marks("preflight:").items() if f"({place})" in k]
    led.set_mark(ref, json.dumps({**json.loads(raw), "started": at(minutes).isoformat(),
                                  "finished": at(minutes + 0.2).isoformat(), "exit": code, "said": "smoke"}))


def web_preflight_failed(rules, on: str = "WX-901", **kw):
    """The web asked alone (the app's check FAILED), `ship all` said on `on`, and the web's preflight failed there."""
    pol, fake, board, forge, led = departed(rules, RUNS, **kw)
    verdict(led, WEB, True, 8)
    failed(led, APP, 9)
    go(pol, led, board, forge, 10)
    board.say(11, "ship all", ANN, ref=on)
    go(pol, led, board, forge, 12)
    smoke(led, "web.yml", 1, 12.5)
    go(pol, led, board, forge, 13)
    assert dispatched(fake) == [] and led.marks("ship:") == {} and led.marks("preflight:") == {}
    [pre] = [r for r in led.rows(kind="ask") if r.closed is None]
    assert "its preflight `path-smoke` failed" in pre.data["head"] and "pin" not in pre.data
    return pol, fake, board, forge, led, pre


def web_alone(pol, fake, board, forge, led, minutes: float, waits: bool = True) -> None:
    """The word just said starts the web alone: its preflight runs again, then the web deploys; the app is untouched.
    `waits`: the departure still waits for the app's check."""
    [word] = [json.loads(v) for v in led.marks("ship:").values()]
    assert word.get("units") == ["wx/api (web.yml)"] and word["pin"] == {"wx/api": N}
    assert [k.split(":")[2] for k in led.marks("preflight:")] == ["wx/api (web.yml)"]
    smoke(led, "web.yml", 0, minutes + 0.5)
    go(pol, led, board, forge, minutes + 1)
    assert [w for w, _ in dispatched(fake)] == ["web.yml"]
    assert all(list(t.data["repos"]) == ["wx/api (web.yml)"] for t in trains(led))      # no train of the app's
    assert [json.loads(v)["asked"] for v in led.marks(shipper.ASKING).values()] == ([["wx/api (web.yml)"]] if waits else [])


def test_a_ship_all_that_answers_the_webs_preflight_ask_runs_its_preflight_again_and_deploys_the_web_alone(rules):
    pol, fake, board, forge, led, pre = web_preflight_failed(rules)
    assert pre.refs == ["board:WX-901"]
    board.say(14, "ship all", ANN, ref="WX-901")            # answers the preflight ask, as at 09:40
    go(pol, led, board, forge, 15)
    assert led.get(pre.id).closed is not None
    web_alone(pol, fake, board, forge, led, 15)
    assert not [t for t in board.on("WX-902") if t.startswith("Heard")]


def test_a_ship_all_on_the_web_trains_issue_that_answers_no_ask_starts_the_web_and_never_the_waiting_app(rules):
    from mandately.core import asks
    pol, fake, board, forge, led, pre = web_preflight_failed(rules)
    asks.moot(pre, "answered before", at(13.5), "x#moot", led)   # both of its asks closed, as STK-3980's are now
    assert [r for r in led.rows(kind="ask") if r.closed is None] == []
    board.say(14, "ship all", ANN, ref="WX-901")
    go(pol, led, board, forge, 15)
    web_alone(pol, fake, board, forge, led, 15)
    board.say(17, "ship all", ANN, ref="WX-902")            # said on the app's issue before its pass: the app alone,
    go(pol, led, board, forge, 18)                          # held at its FAILED check, as before
    [word] = [json.loads(v) for v in led.marks("ship:").values()]
    assert word["units"] == ["wx/api (app.yml)"] and [w for w, _ in dispatched(fake)] == ["web.yml"]


def test_after_a_hold_on_the_apps_issue_a_ship_all_on_the_webs_starts_the_web_alone_and_the_app_stays_held(rules):
    from mandately.core import asks
    pol, fake, board, forge, led, pre = web_preflight_failed(rules)
    asks.moot(pre, "answered before", at(13.5), "x#moot", led)   # both web asks closed, as on STK-3980
    board.say(14, "hold", ANN, ref="WX-902")                # the hold on the app's issue (STK-3981, 09:57Z)
    go(pol, led, board, forge, 15)
    assert "WX-902" in board.closed and led.marks(shipper.ASKING) == {}
    board.say(16, "ship all", ANN, ref="WX-901")
    go(pol, led, board, forge, 17)
    web_alone(pol, fake, board, forge, led, 17, waits=False)    # no new app train held at its FAILED check


def test_without_train_issues_a_ship_all_that_answers_the_preflight_ask_starts_that_trains_places_again(with_ship):
    pol, fake, board, forge, led, pre = web_preflight_failed(None, on="WX-1", pol=with_ship(PIN + EACH + RUNS),
                                                             board=Team())
    assert pre.refs == ["board:WX-1"]
    board.say(14, "ship all", ANN, ref="WX-1")
    go(pol, led, board, forge, 15)
    web_alone(pol, fake, board, forge, led, 15)
