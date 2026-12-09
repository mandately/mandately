"""A person's word given on the stack's page (STK-3069, UI12, UI5): kept on the ledger as that person, read by the next
pass of the watch as the comment the same word on the board gives, with the same rights, the same ledger rows and the
same effect, and nothing posted on the board but the watch's own echo of it (core.echo, STK-4058), which these
comparisons leave out (`no_page_echo`) and tests/test_echo.py covers.

Each case runs twice on test_plan_dispatch.py's Multica-shaped board, from the same start: once with the word said on
the board, once with it given on the page (core.words). WX-7 is the released request with its plan, WX-1 the control
issue; the passes, the ledgers and what each wrote to the board are compared."""
from __future__ import annotations

import dataclasses
import shutil
import threading
from datetime import datetime, timedelta

import pytest

from mandately.core import control, echo, policy, push, roles, watch, words
from mandately.core.ledger import SQLiteLedger
from fake_http import T0
from test_plan_dispatch import ANN, ITEMS, PACKS, ROLE, Board, connect, planner_call
from conftest import FakeBoard

CONTROL = "WX-1"
DEV = "dev@wexby.example"                  # a member people.yml gives no role


@pytest.fixture
def rules(tmp_path):
    d = tmp_path / ".mandately"
    shutil.copytree(PACKS / "default", d)
    (d / "people.yml").write_text(f"owner: [{ANN}]\nroles:\n  release: [{ANN}, bo@wexby.example]\n  go: [{ANN}]\n"
                                  f"  ship: [{ANN}]\nagents: [multica-agent:a-planner, multica-agent:a-builder, "
                                  "multica-agent:a-tester, mandately@wexby.example]\n")
    (d / "classes.yml").write_text((d / "classes.yml").read_text() + "released_with_parent: true\n")
    (d / "roles" / "builder.md").write_text(ROLE.format(name="Builder").replace("capacity: 1", "capacity: 2"))
    (d / "roles" / "tester.md").write_text(ROLE.format(name="Tester"))
    return d


@pytest.fixture(autouse=True)
def no_page_echo(monkeypatch):
    """The watch posts no echo of a page word here: its post would move the board's clock, and every later time with
    it, in the page's world alone. The echo is tests/test_echo.py's."""
    post = echo.post
    monkeypatch.setattr(echo, "post", lambda echoes, *a: post([e for e in echoes if e.on != echo.PAGE], *a))


@pytest.fixture
def pol(rules) -> policy.PolicySet:
    return policy.load(rules)


@pytest.fixture
def reg(rules) -> list[roles.Role]:
    return roles.load(rules)


def world(pol, reg) -> tuple[Board, SQLiteLedger]:
    """WX-7 released with the Planner's run and its plan on it, WX-1 the control issue, one pass read."""
    b = Board()
    b.file("Control", "Where we steer Mandately.", {}, ("member", "u-ann"), key=CONTROL, status="todo")
    b.say("WX-7", "release")
    b.run("WX-7", "t-plan", "a-planner")
    led = SQLiteLedger()
    pass_(pol, reg, b, led, first=True)
    assert not planner_call(pol, reg, b, {"issue": "WX-7", "items": ITEMS})["isError"]
    return b, led


def pass_(pol, reg, b: Board, led: SQLiteLedger, first: bool = False) -> watch.PassResult:
    b.tick()
    return watch.run_once(pol, led, connect(b, "mul_mand"), start=T0 - timedelta(minutes=5) if first else None,
                          now=T0 + timedelta(minutes=b.clock), roles=reg, control_issue=CONTROL)


def on_page(b: Board, led: SQLiteLedger, ref: str, text: str, actor: str = ANN, name: str = "Ann") -> words.Said:
    """The word given on the page at the minute the board would have taken the comment."""
    b.tick()
    return words.say(led, actor, name, ref, text, at=T0 + timedelta(minutes=b.clock))


def ledger_of(led: SQLiteLedger, word: str) -> tuple[list, list]:
    """(the rows, the transitions) with the word's own event id as WORD, and no hash, which covers the event id."""
    rows = sorted(led.rows(), key=lambda r: r.id)
    ts = [(t.row_id, t.at, t.from_state, t.to_state, t.actor, t.actor_type, t.event.replace(word, "WORD"), t.verdict,
           t.rule, t.reason, t.agrees) for t in led.transitions()]
    return rows, ts


def passes(results: list[watch.PassResult]) -> list[watch.PassResult]:
    """The passes' results but for `read`: the board's pass after the word reads its comment again in the watch's
    minute of overlap, and the ledger drops it as recorded."""
    return [dataclasses.replace(r, read=0) for r in results]


def word_event(led: SQLiteLedger, ref: str, at: datetime) -> str:
    """The event id of the comment recorded on `ref` at `at`: the board's word or the page's."""
    return next(t.event for t in led.transitions(f"board:{ref}") if t.at == at and t.actor == ANN
                and "#" not in t.event)


def run_both(pol, reg, ref: str, text: str, then=None):
    """The word said on the board and given on the page, from the same start; (board world, page world), each as
    (board, ledger, the passes' results, the word's event id)."""
    out = []
    for where in ("board", "page"):
        b, led = world(pol, reg)
        if where == "board":
            b.say(ref, text)
        else:
            on_page(b, led, ref, text)
        said_at = T0 + timedelta(minutes=b.clock)
        sent = len(b.sent)
        results = [pass_(pol, reg, b, led)]
        if then:
            then(b)
        results.append(pass_(pol, reg, b, led))       # the effect on the pass after, too
        out.append((b, led, results, word_event(led, ref, said_at), b.sent[sent:]))
    return out


WORDS = [("WX-7", "release"), ("WX-7", "go"), ("WX-7", "ship"), ("WX-7", "hold"), ("WX-7", "hold: the api moves"),
         ("WX-7", "appetite 20"), ("WX-7", "rollback"), ("WX-7", "rollforward"),
         (CONTROL, "hold"), (CONTROL, "release"), (CONTROL, "pause"), (CONTROL, "pause until 18:00"),
         (CONTROL, "stop"), (CONTROL, "resume"), (CONTROL, "capacity Builder 1"), (CONTROL, "capacity Builder"),
         (CONTROL, "watch"), (CONTROL, "rules on"), (CONTROL, "shift"), (CONTROL, "shift end"),
         (CONTROL, "initiative"), (CONTROL, "debt"), (CONTROL, "autogo D"), (CONTROL, "autoship off")]


# The words Overview's controls, Ships' Repin and the issue page's class pick give since STK-4494, over these rules with
# what each needs to stand: a selection.yml with admission tables of the team's own and a `wip` and `split` (core.control
# `_value` refuses `split` and `autorelease` without one), two budgets' caps in prices.yml, and a class of work in
# classes.yml (core.engine refuses `class` for a name `work_classes` lacks). A word refused is compared too.
VALUE_WORDS = [(CONTROL, "split 60/40"), (CONTROL, "split"), (CONTROL, "autorelease off"), (CONTROL, "autorelease D/E"),
               (CONTROL, "autorelease"), (CONTROL, "pot agents 300/20"), (CONTROL, "pot agents"),
               (CONTROL, "pot actions 12.5"), (CONTROL, "pot agents 20/300"), (CONTROL, "split 70/40"),
               ("WX-7", "class expedite"), ("WX-7", "class fixed-date"), ("WX-7", "class nightly"),
               ("WX-7", "repin"), (CONTROL, "pause")]


@pytest.fixture
def valued(rules) -> tuple[policy.PolicySet, list[roles.Role]]:
    import yaml
    from mandately.core import selection
    tables = {t: [{"when": [], "then": spec["verdicts"][-1 if t == "expedite_ask" else 0], "why": "not read here"}]
              for t, spec in selection.TABLES.items()}
    order = {n: list(k) for n, k in selection.ORDER_KEYS.items()}
    (rules / "selection.yml").write_text(yaml.safe_dump({**tables, "order": order, "params": {"wip": 4, "split": "50/50"}},
                                                        sort_keys=False))
    (rules / "prices.yml").write_text((rules / "prices.yml").read_text() +
                                      "caps:\n  agents: {month: 400, task: 25}\n  actions: {month: 10}\n")
    (rules / "classes.yml").write_text((rules / "classes.yml").read_text().replace(
        "work_classes: []", "work_classes: [expedite, fixed_date]"))
    return policy.load(rules), roles.load(rules)


@pytest.mark.parametrize("ref,text", VALUE_WORDS)
def test_each_control_the_page_gives_records_the_rows_of_the_same_word_on_the_board(valued, ref, text):
    pol, reg = valued
    assert pol.selection and set(pol.caps) == {"agents", "actions"} and pol.work_classes == ("expedite", "fixed_date")
    (_, board_led, _, board_word, board_sent), (_, page_led, _, page_word, page_sent) = run_both(pol, reg, ref, text)
    assert unechoed(board_led, board_word) == unechoed(page_led, page_word)
    assert [s for s in board_sent if not s[1].endswith("/comments") or s[3]["content"] != text] == \
        [s for s in page_sent if not s[1].endswith("/comments") or echo.PAGE not in s[3]["content"]]
    said = [t for t in page_led.transitions() if t.event.split("#", 1)[0] == page_word
            and t.rule.startswith(("command.", "control."))]
    assert said and {t.actor for t in said} == {ANN}, said         # as the person, never as Mandately
    refused = text in ("pot agents 20/300", "split 70/40", "class nightly")      # a typo, and a class the rules lack
    assert {t.verdict for t in said} == {"refuse" if refused else "proceed"}, [(t.rule, t.reason) for t in said]
    board_lv, page_lv = (control.levers(CONTROL, led) for led in (board_led, page_led))
    value = lambda lv: ((lv.split or ("",))[0], (lv.autorelease or ("",))[0], {b: v for b, (v, _) in lv.pots.items()},
                        lv.mode)   # noqa: E731 - what each lever stands at, its word's own event id left out
    assert value(board_lv) == value(page_lv)


def unechoed(led: SQLiteLedger, word: str) -> tuple[list, list]:
    """`ledger_of`, the word's event id read as WORD in the rows too (a `class` keeps it, core.engine `_take_class`),
    and without the watch's echo of a page word (`echo.posted`): a page word's echo the first pass could not post is
    kept and posted on the next one, which `no_page_echo` does not see. tests/test_echo.py holds the echo."""
    rows, ts = ledger_of(led, word)
    return [repr(r).replace(word, "WORD") for r in rows], [t for t in ts if t[8] != echo.ECHOED]


@pytest.fixture
def worded(rules) -> tuple[policy.PolicySet, list[roles.Role], object]:
    """The rules with the team's own words (lifecycle.yml `words`), one that sets a class of work too."""
    (rules / "classes.yml").write_text((rules / "classes.yml").read_text().replace("work_classes: []",
                                                                                   "work_classes: [expedite]"))
    (rules / "lifecycle.yml").write_text((rules / "lifecycle.yml").read_text() + "\nwords:\n  freeze: hold\n"
                                         "  expedite: {command: release, class: expedite}\n")
    return policy.load(rules), roles.load(rules), rules


@pytest.mark.parametrize("ref,text", [("WX-7", "freeze"), ("WX-7", "expedite"), (CONTROL, "freeze")])
def test_settings_company_words_read_as_the_board_reads_them_and_the_page_word_records_the_same(worded, ref, text):
    """Settings > Company's Words against their words on the board (STK-4494): each row says the command the board reads
    the team's word as (core.commands `parse`), with its class of work; and the word given on the page records the
    rows the same word said on the board does."""
    from mandately.cli import company
    from mandately.core import commands
    pol, reg, folder = worded
    rows = company.words(pol, company._layers(folder, "lifecycle.yml"))["words"]
    assert {r["word"]: (r["command"], r["class"]) for r in rows} == {"expedite": ("release", "expedite"),
                                                                     "freeze": ("hold", None)}
    assert all(commands.parse(r["word"], pol.words).word == r["command"] for r in rows)
    (_, board_led, _, board_word, _), (_, page_led, _, page_word, _) = run_both(pol, reg, ref, text)
    assert unechoed(board_led, board_word) == unechoed(page_led, page_word)
    said = {t.rule for t in page_led.transitions() if t.event.split("#", 1)[0] == page_word}
    # a word that sets a class of work, said on a request released already, records as `class` (core.engine `class_said`)
    assert said & {f"command.{commands.parse(text, pol.words).word}", "command.class"}, said


@pytest.mark.parametrize("ref,text", WORDS)
def test_a_word_from_the_page_gives_the_ledger_rows_and_the_effect_of_the_same_word_on_the_board(pol, reg, ref, text):
    (board_b, board_led, board_res, board_word, board_sent), (page_b, page_led, page_res, page_word, page_sent) = \
        run_both(pol, reg, ref, text)
    assert board_word.startswith("multica:") and page_word.startswith(words.EVENT)
    assert ledger_of(board_led, board_word) == ledger_of(page_led, page_word)          # the same rows, the same record
    assert passes(board_res) == passes(page_res)                                       # the same pass, twice
    board_posts = [s for s in board_sent if not s[1].endswith("/comments") or s[3]["content"] != text]
    assert board_posts == page_sent                     # the same writes, but for the board's own comment: none posted
    assert [s for s in page_sent if s[1].endswith("/comments") and s[3]["content"] == text] == []
    assert words.waiting(page_led) == []                # taken: it waits no more


def test_a_hold_from_the_page_stops_dispatch_as_the_board_word_does(pol, reg):
    (_, _, board_res, *_), (page_b, page_led, page_res, *_) = run_both(pol, reg, CONTROL, "hold")
    assert page_res[0].assigned == 0 == board_res[0].assigned
    assert page_res[0].levers == [f"On hold: {ANN} said `hold` on {CONTROL}, so agents get no new items until "
                                  "`release` there."]
    assert control.levers(CONTROL, page_led).held is not None
    assert [t.rule for t in page_led.transitions(f"board:{CONTROL}") if t.event.startswith(words.EVENT)] == \
        ["command.hold", "control.hold"]


def test_the_trail_says_where_each_word_came_from(pol, reg):
    b, led = world(pol, reg)
    b.say(CONTROL, "capacity Builder 1")
    on_page(b, led, CONTROL, "pause")
    waiting = words.trail(led, T0 + timedelta(minutes=b.clock))
    assert [(w["word"], w["from"], w["waiting"]) for w in waiting[:1]] == [("pause", "ui", True)]
    pass_(pol, reg, b, led)
    said = [(w["issue"], w["word"], w["from"], w["verdict"], w["waiting"])
            for w in words.trail(led, T0 + timedelta(minutes=b.clock))]
    assert said[:2] == [(CONTROL, "pause", "ui", "proceed", False), (CONTROL, "capacity", "board", "proceed", False)]
    assert ("WX-7", "release", "board", "proceed", False) in said
    pause = next(t for t in led.transitions(f"board:{CONTROL}") if t.rule == control.PAUSE)
    assert words.came_from(pause) == "ui" and pause.actor == ANN and pause.actor_type == "person"


# --- the page's own check, before it keeps a word ---------------------------------------------------------------------
def test_a_word_without_the_right_is_refused_naming_who_holds_it(pol, reg):
    _, led = world(pol, reg)
    for actor, ref, text, why in [
            (DEV, "WX-7", "go", f"`go` needs `go` in people.yml, and you hold none, so nothing was recorded. {ANN} may "
                                "say it."),
            (DEV, CONTROL, "pause", "`pause` needs `release` in people.yml, and you hold none, so nothing was "
                                    f"recorded. {ANN} and bo@wexby.example may say it."),
            ("bo@wexby.example", CONTROL, "debt", f"`debt` is the owner's answer, so nothing was recorded. {ANN} may "
                                                  "say it, as the owner in people.yml."),
            (DEV, "WX-7", "hold", "`hold` is for anyone people.yml names, and it does not name you, so nothing was "
                                  f"recorded. {ANN} and bo@wexby.example may say it.")]:
        with pytest.raises(words.NoRight) as e:
            words.check(pol, actor, ref, text, led, CONTROL)
        assert str(e.value) == why
    assert words.waiting(led) == []                     # nothing kept
    nobody = dataclasses.replace(pol, owner=[], roles={})
    with pytest.raises(words.NoRight) as e:
        words.check(nobody, DEV, "WX-7", "ship", led, CONTROL)
    assert str(e.value).endswith("Nobody may say it yet: people.yml gives it to no one.")


def test_the_engine_refuses_the_same_word_from_the_page_and_the_board_alike(pol, reg):
    """A right taken away between the page's check and the pass: the pass refuses it, as it refuses a board word."""
    (_, board_led, _, board_word, _), (_, page_led, _, page_word, _) = run_both(pol, reg, CONTROL, "stop")
    assert ledger_of(board_led, board_word) == ledger_of(page_led, page_word)
    for where in ("board", "page"):
        b, led = world(pol, reg)
        if where == "board":
            b.say(CONTROL, "stop", by=("member", "u-dev"))
        else:
            on_page(b, led, CONTROL, "stop", actor=DEV, name="Dev")
        pass_(pol, reg, b, led)
        (t,) = [t for t in led.transitions(f"board:{CONTROL}") if t.rule == control.STOP]
        assert (t.verdict, t.reason) == ("refuse", f"{DEV} said `stop` without holding `release`, so it changes "
                                                   "nothing."), where
        assert control.levers(CONTROL, led).mode == "run"


@pytest.mark.parametrize("ref,text,said", [
    ("WX-7", "Release", "release"), ("wx-7", "**go**: looks right", "go"), ("WX-7", "appetite 20", "appetite"),
    ("WX-7", "roll back", "rollback"), (CONTROL, "capacity Builder 2", "capacity"), (CONTROL, "rules on", "rules on"),
    (CONTROL, "pause until 18:00", "pause"), (CONTROL, "hold", "hold"), ("WX-99", "hold", None)])
def test_the_page_reads_a_word_as_the_board_does(pol, reg, ref, text, said):
    _, led = world(pol, reg)
    if said is None:
        with pytest.raises(words.Refused) as e:
            words.check(pol, ANN, ref, text, led, CONTROL)
        assert str(e.value) == ("Mandately has not read WX-99 on your board yet, so its class is not known. Say it "
                                "after the next pass, or on the board.")
        return
    assert words.check(pol, ANN, ref, text, led, CONTROL) == (said, ref.upper())


@pytest.mark.parametrize("ref,text,control_issue,why", [
    ("WX-7", "Go through the logs", CONTROL, "`Go through the logs` is no word Mandately reads."),
    ("WX-7", "pause", CONTROL, "`pause` counts only on your control issue, WX-1."),
    (CONTROL, "pause", None, "`pause` counts only on your control issue, and your rules name none"),
    ("not a key", "go", CONTROL, "NOT A KEY is no issue key."),
    ("WX-7", "", CONTROL, "Say one word, with a short note if you like.")])
def test_the_page_refuses_what_is_no_word_or_said_in_the_wrong_place(pol, reg, ref, text, control_issue, why):
    _, led = world(pol, reg)
    with pytest.raises(words.Refused) as e:
        words.check(pol, ANN, ref, text, led, control_issue)
    assert str(e.value).startswith(why)


def test_a_word_on_the_control_issue_counts_before_the_ledger_has_read_it(pol, reg):
    b, led = world(pol, reg)
    assert words.check(pol, ANN, "WX-2", "watch", led, "WX-2") == ("watch", "WX-2")
    on_page(b, led, "WX-2", "watch")
    b.tick()
    watch.run_once(pol, led, connect(b, "mul_mand"), now=T0 + timedelta(minutes=b.clock), roles=reg,
                   control_issue="WX-2")
    assert control.levers("WX-2", led).watching is not None


def test_a_word_given_after_the_pass_began_waits_for_the_next(pol, reg):
    b, led = world(pol, reg)
    s = words.say(led, ANN, "Ann", CONTROL, "pause", at=T0 + timedelta(hours=1))
    pass_(pol, reg, b, led)
    assert [w.id for _, w in words.waiting(led)] == [s.id]
    assert control.levers(CONTROL, led).mode == "run"


# --- the stack's page: /api/word and Overview's words (test_signin.py's stack: Ann the owner, Bo with release and go,
# Cara with no right), over rules whose board names WX-1 its control issue, and the watch's ledger, which has read WX-7 --
from test_signin import ACCOUNTS, CONNECTIONS, ENV, call, multica, repo, sh, sign_in  # noqa: E402,F401

from mandately.cli import admin  # noqa: E402
from mandately.core import engine  # noqa: E402
from mandately.core.events import Actor, Event  # noqa: E402

OWNER = "ann@wexby.test"


class Quiet(FakeBoard):
    """A board for the watch's pass that has nothing new and takes no write: the pass reads only the page's words."""
    name, writes = "multica", False


@pytest.fixture
def team(repo, tmp_path, multica):
    (repo / ".mandately" / "connections.yml").write_text(CONNECTIONS + f"  control: {CONTROL}\n")
    sh(repo, "git", "commit", "--quiet", "-am", "The control issue")
    sh(repo, "git", "push", "--quiet", "origin", "HEAD:main")
    state = tmp_path / "state"
    state.mkdir()
    led = SQLiteLedger(state / "ledger.db")
    engine.apply(Event("board", "issue.created", datetime.now(T0.tzinfo) - timedelta(hours=1), "WX-7",
                       Actor(OWNER, "Ann Smith"), {"title": "Login page", "impact": "C"}, id="multica:c-7"),
                 policy.load(repo / ".mandately"), led)
    led.db.close()
    srv = admin.serve_team(repo, state / "ui-rules", "127.0.0.1:0", {**ENV, "MULTICA_SERVER_URL": multica.url},
                           announce=lambda _: None, ledger=lambda: SQLiteLedger(state / "ledger.db"),
                           board=lambda: (srv.board, srv.writes, srv.lock), state=state)
    srv.ledger, srv.rules, srv.state = state / "ledger.db", repo / ".mandately", state
    import threading
    srv.board, srv.writes, srv.lock = None, None, threading.Lock()  # the watch's board, which a test may give
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv
    srv.shutdown()
    srv.server_close()


def kept(srv) -> list[words.Said]:
    led = SQLiteLedger(srv.ledger)
    try:
        return [s for _, s in words.waiting(led)]
    finally:
        led.db.close()


def watch_pass(srv) -> watch.PassResult:
    """The watch's next pass over the stack's ledger."""
    led = SQLiteLedger(srv.ledger)
    try:
        now = datetime.now(T0.tzinfo)
        return watch.run_once(policy.load(srv.rules), led, Quiet(), start=now - timedelta(minutes=5), now=now,
                              control_issue=CONTROL)
    finally:
        led.db.close()


def test_a_signed_in_persons_word_is_kept_as_them_and_posted_nowhere(team, multica):
    h, _ = sign_in(team, "tok-ann")
    status, _, data = call(team, "POST", "/api/word", {"issue": "wx-7", "text": "release: looks right"}, headers=h)
    assert status == 200 and (data["word"], data["issue"]) == ("release", "WX-7") and data["id"].startswith("ui:")
    (s,) = kept(team)
    assert (s.actor, s.name, s.ref, s.text) == (OWNER, "Ann Smith", "WX-7", "release: looks right")
    assert set(multica.calls) <= {"/api/me", "/api/workspaces"}             # Multica asked who; nothing posted there
    status, _, data = call(team, "GET", "/api/words", headers=h)
    assert status == 200 and data["control"] == CONTROL
    assert [(w["word"], w["issue"], w["from"], w["waiting"]) for w in data["words"]] == \
        [("release: looks right", "WX-7", "ui", True)]
    res = watch_pass(team)
    assert res.recorded == 1 and kept(team) == []
    team.passed()                               # the pass moved the ledger, as the watch says it (cli/watch.py)
    (w,) = call(team, "GET", "/api/words", headers=h)[2]["words"]
    assert (w["word"], w["from"], w["waiting"], w["verdict"], w["who"]) == ("release", "ui", False, "proceed", OWNER)


def test_a_word_given_on_the_page_wakes_the_watch_and_its_pass_acts_on_it(team):
    """STK-4776: the page tells the watch through the pipe in the state folder they share (core.push `nudge`), so the
    watch's wait ends on it, long before the wait's own end, and that pass records the word and takes it."""
    wake = push.Wake()
    told = push.Words(team.state, wake)
    try:
        h, _ = sign_in(team, "tok-ann")
        assert call(team, "POST", "/api/word", {"issue": "wx-7", "text": "release: looks right"}, headers=h)[0] == 200
        assert wake.wait(30)                                    # woken: a wait that ran its course says False
    finally:
        told.close()
    res = watch_pass(team)
    assert res.recorded == 1 and kept(team) == []


def test_the_words_answer_while_a_screens_re_read_holds_the_keepers_lock(team):
    """Every page reads its header's words right after a pass, while the page reads the screens it asks for again, each
    under the keeper's lock: /api/words reads the snapshot as it stands and waits on no lock (STK-4288, STK-4782)."""
    h, _ = sign_in(team, "tok-ann")
    assert call(team, "POST", "/api/word", {"issue": "wx-7", "text": "release: looks right"}, headers=h)[0] == 200
    assert call(team, "GET", "/api/words", headers=h)[0] == 200             # the first call reads the snapshot
    got: dict = {}
    with team.keeper.lock:                                                   # a screen's re-read, under way
        asked = threading.Thread(target=lambda: got.update(answer=call(team, "GET", "/api/words", headers=h)))
        asked.start()
        asked.join(5)
        assert not asked.is_alive(), "/api/words waited on the keeper's lock"
    status, _, data = got["answer"]
    assert status == 200 and [(w["word"], w["waiting"]) for w in data["words"]] == [("release: looks right", True)]


def test_a_word_without_the_right_is_refused_on_the_page_naming_who_holds_it(team):
    for token, issue, text, why in [
            ("tok-bo", "WX-7", "ship", f"`ship` needs `ship` in people.yml, and you hold none, so nothing was "
                                       f"recorded. {OWNER} may say it."),
            ("tok-cara", "WX-7", "hold", "`hold` is for anyone people.yml names, and it does not name you, so nothing "
                                         f"was recorded. {OWNER} and bo may say it."),
            ("tok-bo", CONTROL, "debt", f"`debt` is the owner's answer, so nothing was recorded. {OWNER} may say it, "
                                        "as the owner in people.yml.")]:
        h, _ = sign_in(team, token)
        status, _, data = call(team, "POST", "/api/word", {"issue": issue, "text": text}, headers=h)
        assert (status, data["error"]) == (403, why), token
    assert kept(team) == []
    h, _ = sign_in(team, "tok-bo")                                    # Bo holds release, through `aliases`
    assert call(team, "POST", "/api/word", {"issue": CONTROL, "text": "pause"}, headers=h)[0] == 200
    assert [(s.actor, s.text) for s in kept(team)] == [("bo@wexby.test", "pause")]


def test_the_page_takes_a_word_only_signed_in_from_itself(team, repo):
    body = {"issue": "WX-7", "text": "go"}
    assert call(team, "POST", "/api/word", body)[0] == 401                                  # signed out
    h, _ = sign_in(team, "tok-ann")
    assert call(team, "POST", "/api/word", body, headers={"Cookie": h["Cookie"]})[0] == 403  # no session token
    assert call(team, "POST", "/api/word", body, headers={**h, "Origin": "https://evil.example"})[0] == 403
    assert call(team, "POST", "/api/word", {"issue": "WX-7"}, headers=h)[:3:2] == (400, {"error": "Send the issue and "
                                                                                                 "the word."})
    assert call(team, "POST", "/api/word", {"issue": "WX-7", "text": "pause"}, headers=h)[2]["error"] == \
        f"`pause` counts only on your control issue, {CONTROL}."
    assert kept(team) == []
    laptop = admin.serve(repo, 0, token="t0ken", announce=lambda _: None)                   # mand admin takes no word
    import threading
    threading.Thread(target=laptop.serve_forever, daemon=True).start()
    try:
        status, _, data = call(laptop, "POST", "/api/word", body, headers={"X-Mand-Token": "t0ken"})
        assert (status, data["error"]) == (403, "A word is given on your stack's page, where you sign in with "
                                                "Multica. Here, mand admin shows your rules only.")
        assert call(laptop, "GET", "/api/words", headers={"X-Mand-Token": "t0ken"})[2] == {"control": None,
                                                                                           "words": []}
    finally:
        laptop.shutdown()
        laptop.server_close()


# Overview's controls give these words in a browser: tests/test_overview.py (STK-3072).
