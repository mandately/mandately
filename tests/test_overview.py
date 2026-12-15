"""Overview on the stack's page (STK-3072, board 23; UI2, UI5, UI12): the four words with what waits for each, a failed
ship with its ask's own replies, the levers as labelled controls, the three numbers, the question a number needs,
what is off, where open work sits and the links out, read from the ledger by /api/overview (cli/overview.py). Every
control gives its word through the page's word path, kept on the ledger as the person; what is not built yet is drawn
switched off and names its issue.

test_words.py's `team` stack: Ann the owner, Bo with release and go, Cara with no right, WX-1 the control issue and WX-7
a request the ledger has read."""
from __future__ import annotations

import dataclasses
import io
import re
import threading
import zipfile
from datetime import datetime, timedelta, timezone

import pytest

from mandately import cli
from mandately.cli import admin, inbox, overview
from mandately.core import asks, engine, health, metrics, passes, policy, reads, shipper, watch, words
from mandately.core.events import Actor, Event
from mandately.core.ledger import Row, SQLiteLedger, Transition
from mandately.core import lines as core_lines
from mandately.core import overview_reads
from mandately.core import names as core_names
from fake_http import T0
from screens.held import push, read_lands_under, say_under_a_read
from screens.test_overview import ov_control, ov_tab
from stack_page import _own_token, address, menu_item, open_view, word_said
from test_library import library  # noqa: F401 - the stack with its git connection
from test_retention_export import keypair, need_ssh_keygen
from test_signin import ENV, _menu, _sign_out, _signed_in, _view, call, current, multica, repo, sign_in  # noqa: F401
from test_words import CONTROL, OWNER, Quiet, kept, team, watch_pass  # noqa: F401

TRAIN_WORD = "multica:c-ship"           # the `ship` that put WX-7 on the train that failed


def now() -> datetime:
    return datetime.now(T0.tzinfo)


def ledger(srv) -> SQLiteLedger:
    return SQLiteLedger(srv.ledger)


def pass_at(srv, at: datetime) -> watch.PassResult:
    """The watch's next pass over the stack's ledger at `at`, a time the test sets (test_words `watch_pass` at the
    real one)."""
    led = SQLiteLedger(srv.ledger)
    try:
        return watch.run_once(policy.load(srv.rules), led, Quiet(), start=at - timedelta(minutes=5), now=at,
                              control_issue=CONTROL)
    finally:
        led.db.close()


def seed(srv) -> None:
    """What Overview counts: WX-8 waits for a go, WX-9 is on hold, one change merged on wexby/api that no deploy
    carried, Cara's refused `go`, and WX-7's ship that failed its check with its ask open."""
    pol, led, at = policy.load(srv.rules), ledger(srv), now() - timedelta(minutes=30)
    try:
        for ref in ("WX-8", "WX-9"):
            engine.apply(Event("board", "issue.created", at, ref, Actor(OWNER, "Ann Smith"),
                               {"title": f"Issue {ref}", "impact": "C"}, id=f"multica:new-{ref}"), pol, led)
        engine.apply(Event("board", "issue.comment", at + timedelta(minutes=1), "WX-9", Actor(OWNER, "Ann Smith"),
                           {"text": "hold"}, id="multica:c-hold"), pol, led)
        engine.apply(Event("board", "issue.comment", at + timedelta(minutes=2), "WX-9",
                           Actor("cara@wexby.test", "Cara Diaz"), {"text": "go"}, id="multica:c-cara"), pol, led)
        asks.opened(asks.Ask(ref="WX-8", needs="go", who=[OWNER], what="WX-8's change waits for a go.", why="",
                             options=[("go", "it merges")], recommended="go", if_no_answer="it waits"),
                    Event("board", "issue.comment", at, "WX-8", shipper.BOT, {}, id="multica:gate-8"), "gate.go", "c-1",
                    at, led)
        led.put(Row(id="git:wexby/api#5", kind="land", state="merged", opened=at, updated=at, closed=at,
                    data={"repo": "wexby/api", "merged_sha": "a" * 40}))
        train(led, at, pol)
    finally:
        led.db.close()


def train(led, at: datetime, pol, carried=()) -> Row:
    """WX-7's train, failed, with the ask the Shipper raises after it (core.shipper `_after`, by `pol`'s ship.yml),
    its deploy having `carried` those planes."""
    rid = shipper.TRAIN + TRAIN_WORD
    row = Row(id=rid, kind="ship", state=shipper.FAILED, opened=at, updated=at + timedelta(minutes=5),
              closed=at + timedelta(minutes=5), outcome=shipper.FAILED, refs=["board:WX-7"],
              data={"via": "train", "metadata": {"train_members": ["WX-7"]},
                    "word": {"by": OWNER, "at": at.isoformat(), "issue": "WX-7", "event": TRAIN_WORD},
                    "requests": [], "repos": {"wexby/api": {"state": shipper.FAILED,
                                                            "why": "The check of wexby/api failed after its deploy."}}})
    led.put(row)
    shipper._after(row.data["word"], "wexby/api", "check", "shipper.check", "The deploy of wexby/api failed.", "",
                   None, pol, led, at, lambda ref, text, who, ask=None: ("c-2", None), shipper.Result(),
                   carried=carried)
    return row


READS = ("/api/overview-off", "/api/overview-numbers", "/api/overview-sits", "/api/overview-controls", "/api/overview")


def read(srv, token="tok-ann") -> dict:
    """Overview's reads as one: its own and each section's (STK-5472), What is off once it is built behind the page."""
    h, _ = sign_in(srv, token)
    out: dict = {}
    for route in READS:
        status, _, data = current(srv, route, headers=h)     # a test writes the ledger itself between reads
        assert status == 200 and data["as_of"], data
        out.update(data)
    return out


def control(data: dict, key: str) -> dict:
    return next(c for c in data["levers"]["rows"] if c["key"] == key)


# --- what /api/overview reads -----------------------------------------------------------------------------------------
def test_the_four_words_count_what_waits_for_each(team):
    data = read(team)
    assert [(w["word"], w["count"]) for w in data["words"]] == [
        ("release", "Nothing ready"), ("go", "Nothing held"), ("ship", "Nothing to ship"), ("hold", "Nothing on hold")]
    seed(team)
    data = read(team)
    words = {w["word"]: w for w in data["words"]}
    assert (words["go"]["n"], words["go"]["count"]) == (1, "1 held")           # WX-8's ask for Ann's go
    assert (words["ship"]["n"], words["ship"]["count"]) == (1, "1 on main")    # wexby/api#5, merged, no deploy
    assert (words["hold"]["n"], words["hold"]["count"]) == (1, "1 on hold")    # WX-9
    pol, led = policy.load(team.rules), ledger(team)
    try:
        released = inbox.releases(pol, led, OWNER, now(), CONTROL)
        waiting = shipper.waiting(pol, led)
    finally:
        led.db.close()
    assert words["release"]["n"] == len(released)                               # the Inbox's own list
    assert words["release"]["count"] == (f"{len(released)} ready" if released else "Nothing ready")
    assert words["ship"]["n"] == len(waiting)                                   # what the departure would ask for
    assert [w["n"] for w in read(team, "tok-cara")["words"]][:2] == [0, 0]       # Cara: nothing waits for her


def test_a_failed_ship_shows_its_two_words_until_one_is_said(team):
    seed(team)
    data = read(team)
    (card,) = data["failed"]
    led = ledger(team)
    try:        # a train alone is no deploy: Overview and `mand report` (its measures' `deploys`) say not measured
        assert metrics.measure(policy.load(team.rules), led, now() - timedelta(days=7), now())["deploys"] is None
    finally:
        led.db.close()
    assert data["numbers"][2]["text"] == "Not measured"
    assert (card["issue"], card["repos"], card["requests"]) == ("WX-7", ["wexby/api"], ["WX-7"])
    assert card["head"].startswith("The ship of wexby/api failed at ")
    assert card["why"] == "The check of wexby/api failed after its deploy."
    assert [(w["word"], w["label"], w["primary"]) for w in card["words"]] == [
        ("rollback", "Roll back", True), ("rollforward", "Roll forward", False), ("hold", "Hold", False)]
    assert card["words"][0]["does"] == "Mandately puts back the deploy before it."
    led = ledger(team)
    try:
        row = led.get(shipper.TRAIN + TRAIN_WORD)
        row.data["rollforward"] = {"by": OWNER}                             # the Shipper worked through the word
        led.put(row)
    finally:
        led.db.close()
    assert read(team)["failed"] == []


def test_the_controls_read_each_lever_from_the_control_issue(team):
    data = read(team)
    assert data["levers"]["issue"] == CONTROL and data["levers"]["missing"] is None
    assert [c["key"] for c in data["levers"]["rows"]] == [
        "work", "capacity:builder.md", "capacity:chief-of-staff.md", "capacity:planner.md", "rules", "shift", "runs", "autogo",
        "autoship", "split", "autorelease"]                              # no budget in prices.yml: no pot (STK-4494)
    work = control(data, "work")
    assert (work["value"], [w["word"] for w in work["words"]]) == ("On", ["hold", "pause", "pause until"])
    assert (control(data, "rules")["value"], control(data, "shift")["value"]) == ("On, writes off for the board",
                                                                                  "None")      # as the header says
    assert control(data, "rules")["words"] == []                         # writes are off in connections.yml
    planner = control(data, "capacity:planner.md")
    assert (planner["n"], planner["file_n"], planner["value"]) == (1, 1, "As its role file says")
    at = now()                  # the words are said at a time the test sets: the day it names is that time's, even
    team.keeper.clock = lambda: at                      # when midnight UTC passes during the test (STK-5694)
    h, _ = sign_in(team, "tok-ann")
    for text in ("hold", "capacity Planner 3", "shift", "stop", "autogo D", "watch"):
        assert call(team, "POST", "/api/word", {"issue": CONTROL, "text": text}, headers=h)[0] == 200, text
    pass_at(team, at)
    data = read(team)
    day = f"{at.day} {at:%B}"
    work = control(data, "work")
    assert work["value"] == f"Stopped, by {OWNER} on {day}"
    assert [w["word"] for w in work["words"]] == ["release", "resume"]   # the hold and the stop each lifted alone
    planner = control(data, "capacity:planner.md")
    assert (planner["n"], planner["value"]) == (3, f"Set by {OWNER} on {day}; its role file says 1")
    assert planner["effect"] == f"Planner takes 3 items at once, was 1. {OWNER} changed it on {day}."
    assert [w["word"] for w in planner["words"]] == ["capacity Planner"]  # back to its role file
    assert control(data, "shift")["value"] == f"Defects and risks start first, by {OWNER} on {day}"
    assert control(data, "autogo")["value"] == f"Class D as classes.yml says, by {OWNER} on {day}"
    assert [w["word"] for w in control(data, "autogo")["words"]] == ["autogo"]
    assert control(data, "rules")["value"] == f"Watch only, by {OWNER} on {day}"
    assert control(data, "runs")["words"][0]["word"] == "resume"


def test_without_a_control_issue_no_control_works_and_the_page_says_why(team):
    lv = overview.levers(policy.load(team.rules), SQLiteLedger(), [], None, True)
    assert (lv["rows"], lv["missing"]) == ([], "There is no control issue yet, so no control works. The first mand agents "
                                                "push with the rules on makes it, or make it here.")


def test_the_numbers_this_week_last_week_and_the_baseline_and_ships_ask_how_you_ship(team, tmp_path, multica):  # noqa: F811
    data = read(team)
    keys = [n["key"] for n in data["numbers"]]
    assert keys == list(metrics.HEADLINE)                    # the three numbers, each naming its definition
    assert [n["label"] for n in data["numbers"]] == ["Release to done", "Cost per merged change", "Oversight hours"]
    assert data["numbers"][2]["line"] == "Per merged change"                # the third tile's line (STK-5114)
    assert [n["rule"] for n in data["numbers"]] == [{"file": "core/metrics.py", "key": k} for k in keys]
    assert data["numbers"][2]["text"] == "Not measured"
    assert data["baseline"] == {"recorded": False, "weeks": None}
    q = data["ship_question"]
    assert [o["value"] for o in q["options"]] == ["deployments", "releases", "workflow", "none"]
    assert q["now"] is None and q["says"] == "Your rules name no git connection, so Mandately reads no ship."
    led = ledger(team)
    try:
        # Halfway between this ISO week's Monday 00:00 UTC and now: a ship of this week at any hour. An hour ago fell in
        # last week every Monday before 01:00 UTC.
        n = now()
        monday = n.astimezone(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
        monday -= timedelta(days=monday.weekday())
        at = monday + (n - monday) / 2
        led.put(Row(id="git:wexby/api@deploy-1", kind="ship", state="success", opened=at, updated=at, closed=at,
                    data={"repo": "wexby/api", "state": "success", "sha": "b" * 40, "environment": "production"}))
    finally:
        led.db.close()
    (team.ledger.parent / "baseline.json").write_text('{"release_to_done_median_h": 31, "deploys": 12, '
                                                      '"window": {"weeks": 4}}')
    stack = admin.serve_team(team.rules.parent, tmp_path / "with-state", "127.0.0.1:0",
                             {"MULTICA_SERVER_URL": multica.url}, announce=lambda _: None,
                             ledger=lambda: SQLiteLedger(team.ledger), state=team.ledger.parent)
    stack.keeper.clock = lambda: n          # the ship's week is the page's, should Monday 00:00 UTC pass meanwhile
    import threading
    threading.Thread(target=stack.serve_forever, daemon=True).start()
    try:
        data = read(stack)
    finally:
        stack.shutdown()
        stack.server_close()
    assert data["ship_question"] is None and data["baseline"]["recorded"] is True      # ships measured: no question
    assert data["numbers"][0]["sub"].endswith("baseline 31 h") and data["numbers"][0]["base"] == "31 h"


def test_a_past_weeks_numbers_are_made_once_and_kept_and_this_weeks_on_each_read(team):
    """STK-5472: last week's measures and the baseline's never change once the week settled (overview `settled`), so
    the numbers ask the page to keep them once (`keep`, read_store's `once:` keys), never read again however far the
    ledger moves; this week's are measured on each read. Before the week settled, nothing is kept."""
    pol, led = policy.load(team.rules), ledger(team)
    try:
        monday = now().astimezone(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
        monday -= timedelta(days=monday.weekday())
        asked: list[str] = []
        keep = lambda key, make: asked.append(key) or make()            # noqa: E731
        reads.set_aside(led, passes.LAST, {"at": (monday + overview.SETTLED / 2).isoformat()})
        overview.numbers(pol, led, None, monday + overview.SETTLED / 2, keep)
        assert asked == []                                              # last week ended half an hour ago
        reads.set_aside(led, passes.LAST, {"at": (monday + overview.SETTLED * 2).isoformat()})
        overview.numbers(pol, led, None, monday + overview.SETTLED * 2, keep)
        assert asked and all(k.startswith("once:") for k in asked) and asked[-1].startswith("once:baseline:")
    finally:
        led.db.close()
    # The page reads and the passes run at a time the test sets, last week settled: at the real clock, nothing was kept
    # in each week's first hour, Monday 00:00 to 01:00 UTC, while last week had not settled (STK-5694). Never before
    # now, so the ledger's rows all come before it.
    clock = [max(now(), monday + overview.SETTLED * 2)]
    team.keeper.clock = lambda: clock[0]
    h, _ = sign_in(team, "tok-ann")
    assert current(team, "/api/overview-numbers", headers=h)[0] == 200
    pass_at(team, clock[0])                     # the read tables' first build dropped the pass record: one after it
    assert current(team, "/api/overview-numbers", headers=h)[0] == 200

    def once() -> dict:
        led_ = ledger(team)
        try:
            return dict(led_.db.execute("SELECT key, at FROM read_store WHERE key LIKE 'once:%'").fetchall())
        finally:
            led_.db.close()
    kept = once()
    assert kept                                                         # the made week's baseline, kept
    clock[0] += timedelta(minutes=1)
    pass_at(team, clock[0])                                             # the ledger moved
    assert current(team, "/api/overview-numbers", headers=h)[0] == 200 and once() == kept     # never read again


def test_a_past_week_is_kept_only_once_a_pass_ran_settled_after_it_so_merges_recorded_late_count(team):
    """STK-5472's review: events are recorded at their own time (core.engine), so a watch down over a week's end
    records that week's last merges on its first pass back, past SETTLED. The clock alone settles nothing: a week is
    kept once a pass ran SETTLED after its end (core.passes `last`), and what it keeps holds the merge recorded late.
    Every time it reads is set from this week's Monday and handed to `numbers`, so it holds at any real hour (STK-5694:
    passed at Monday 00:30 and Sunday 23:59:57 UTC)."""
    pol, led = policy.load(team.rules), ledger(team)
    try:
        monday = now().astimezone(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
        monday -= timedelta(days=monday.weekday())
        back, week = monday + overview.SETTLED * 3, f"once:week:{(monday - timedelta(days=7)).isoformat()}"
        store: dict = {}
        keep = lambda key, make: store[key] if key in store else store.setdefault(key, make())   # noqa: E731
        reads.set_aside(led, passes.LAST, {"at": (monday - timedelta(minutes=5)).isoformat()})   # then the watch stops
        overview.numbers(pol, led, None, back, keep)
        assert store == {}                                  # three hours past the week's end, and no pass since it
        merged = monday - timedelta(hours=2)                # last week's merge, recorded on the first pass back
        before = metrics.measure(pol, led, monday - timedelta(days=7), monday)["merged_changes"]
        led.put(Row(id="git:wexby/api#77", kind="land", state="merged", opened=merged, updated=merged, closed=merged,
                    data={"repo": "wexby/api"}))
        led.record(Transition("git:wexby/api#77", merged, pol.change_state("pr.merged"), "dev", "person",
                              event="late-merge-77"))
        reads.set_aside(led, passes.LAST, {"at": back.isoformat()})
        overview.numbers(pol, led, None, back, keep)
        assert store[week]["merged_changes"] == before + 1  # kept with the late merge in it
    finally:
        led.db.close()


def test_what_is_off_says_each_finding_as_mand_health_does_with_where_it_is_cleared(team):
    seed(team)
    off = read(team)["off"]
    kinds = {r["kind"]: r for r in off["rows"]}
    assert {"refused", "watch"} <= set(kinds)
    assert (kinds["refused"]["how"], kinds["refused"]["where"], kinds["refused"]["cls"]) == ("issue", "WX-9", "warn")
    assert (kinds["watch"]["how"], kinds["watch"]["where"], kinds["watch"]["cls"]) == ("view", "area:loops:schedule:watch", "bad")     # the watch's job, STK-4493
    assert kinds["watch"]["line"] == "The watch has not passed yet. Start it with `mand watch`."
    assert off["clear"] is None and re.fullmatch(r"Only exceptions\. \d+ open issues? (is|are) moving on time\.",
                                                 off["moving"])
    data = read(team)
    assert [s["state"] for s in data["path"]] == ["backlog", "todo", "in_progress", "in_review", "blocked"]
    assert sum(s["n"] for s in data["path"]) == 3                      # WX-7, WX-8 and WX-9; not the control issue
    links = data["links"]
    assert links["board"] == "3 open issues" and links["grafana"] == "6 dashboards"      # one short fact each
    assert re.fullmatch(r"[\d,]+ rows", links["ledger"]) and re.fullmatch(r"\d+ jobs?", links["hatchet"])


def test_the_grafana_link_counts_what_grafana_serves_where_the_stack_mounts_it(tmp_path, monkeypatch):
    """The watch and the page hold no stack files of their own: they read the dashboards where compose.yml mounts them,
    with your own pages at any depth (the link said "0 dashboards" on the stack until 2026-12-07), and say nothing
    where there are none."""
    from mandately.cli import local

    def no_stack(*_a, **_k):
        raise local.CliError("no stack files")
    monkeypatch.setattr(local, "source", no_stack)
    (tmp_path / "dashboards").mkdir()
    (tmp_path / "dashboards" / "headline.json").write_text('{"title": "Headline numbers"}')
    (tmp_path / "team" / "dashboards" / "Sales").mkdir(parents=True)
    (tmp_path / "team" / "dashboards" / "Sales" / "pipeline.json").write_text('{"title": "Pipeline"}')
    (tmp_path / "team" / "dashboards" / "half.json").write_text('{"title": ')        # being written now
    assert overview.dashboard_titles(tmp_path) == ["Headline numbers", "Pipeline"]
    assert overview.dashboard_titles(tmp_path / "none") == []
    monkeypatch.setattr(overview, "dashboard_titles", lambda *_a: [])
    led = SQLiteLedger(str(tmp_path / "ledger.db"))
    assert overview.links(led, [], 0, 0)["grafana"] is None
    compose = (overview.Path(__file__).resolve().parents[1] / "deploy" / "compose.yml").read_text()
    assert compose.count("./grafana/dashboards:/opt/mandately/grafana/dashboards:ro") == 2       # the watch and the page
    assert compose.count("team_grafana:/opt/mandately/grafana/team:ro") == 2
    assert str(overview.GRAFANA) == "/opt/mandately/grafana"


def test_overview_and_the_watch_are_the_stacks_only(team, repo):  # noqa: F811
    assert call(team, "GET", "/api/overview")[0] == 401                                 # signed out
    h, _ = sign_in(team, "tok-ann")
    status, _, w = call(team, "GET", "/api/watch", headers=h)         # the header's (core.overview_reads `header`)
    assert status == 200 and (w["badge"], w["sub"], w["late"]) == ("Rules on", "the watch has not read the board yet",
                                                                   True)
    assert [b["key"] for b in w["banners"]] == ["watch", "writes"]                   # connections.yml: writes off
    watch_pass(team)
    w = call(team, "GET", "/api/watch", headers=h)[2]
    assert (w["sub"], w["late"], [b["key"] for b in w["banners"]]) == ("the watch read the board just now", False,
                                                                      ["writes"])
    laptop = admin.serve(repo, 0, token="t0ken", announce=lambda _: None)
    import threading
    threading.Thread(target=laptop.serve_forever, daemon=True).start()
    try:
        status, _, data = call(laptop, "GET", "/api/overview", headers={"X-Mand-Token": "t0ken"})
        assert (status, data["error"]) == (404, "Overview reads your ledger, on your stack's page, where you sign in "
                                                "with Multica. Here, mand admin shows your rules only.")
    finally:
        laptop.shutdown()
        laptop.server_close()


def test_how_you_ship_says_what_your_rules_count_a_workflow_run_among_them():
    q = overview.ship_question({"git": {"deploys": "workflow", "workflows": ["deploy", "release.yml"]}}, False)
    assert [o["value"] for o in q["options"] if o["now"]] == ["workflow"]
    assert q["says"] == ("Your rules count a run of deploy or release.yml on your main branch as a ship, and none has "
                         "reached the ledger yet.")
    flows = {"git": {"deploys": "workflow", "deploy_workflows": {"d/api": "ship.yml", "d/web": [{"workflow": "web.yml"}]}}}
    assert "a run of ship.yml or web.yml on" in overview.ship_question(flows, False)["says"]
    assert overview.ship_question({"git": {"deploys": "workflow"}}, True) is None


# --- the page in a browser: every control fired -------------------------------------------------------------------------
NOT_BUILT = {}


def say(box, label: str, issue: str, does: str | None = None) -> None:
    """Click a word's button, check its question, confirm, and see it recorded."""
    box.get_by_role("button", name=label, exact=True).click()
    q = box.locator(".confirm .q").inner_text()
    assert re.match(rf"Say .+ on {issue}\? ", q), q
    if does:
        assert does in q, q
    box.locator(".confirm").get_by_role("button", name=label, exact=True).click()
    said = word_said(box.page, box)
    assert re.fullmatch(rf"You said .+ on {issue} at \d\d:\d\d\. Mandately records it on its next pass\.", said), said


@pytest.mark.parametrize("width", [1280, 390])
def test_overview_fires_every_control_and_names_the_issue_of_each_switched_off_one(team, browser, width):
    seed(team)
    page = _signed_in(team, browser, width)
    try:
        _view(page, "area:overview")                                  # its address in the app (decision 1)
        assert page.locator("[data-main]").get_attribute("data-shown") == "area:overview"
        ov = page.locator("[data-overview]")
        ov.locator("[data-word-card]").first.wait_for()
        assert page.locator("[data-watch-badge]").inner_text() == "Rules on · writes off"   # the header's pill
        assert page.locator("header [data-banner=watch] .banner-h").inner_text() == \
            "The watch has not read the board yet."              # a problem's line under the header, not the pill's hint
        cards = ov.locator("[data-word-card]")                        # the column's: go, ship, hold and release
        assert cards.evaluate_all("els => els.map((e) => [...e.innerText.split('\\n'), e.title])") == [
            ["go", "1 held", "Let a held change merge"],              # what each means is its tooltip, not a line
            ["ship", "1 on main", "Put changes in front of users"],
            ["hold", "1 on hold", "Stop something until your next word"],
            ["release", cards.nth(3).locator("[data-n]").inner_text(), "Start work that needs a person"]]
        cards.nth(1).click()                                          # a word card opens the Inbox
        page.wait_for_selector("[data-main][data-shown='area:inbox'] .studio h1")
        _menu(page)
        page.locator(".side [data-view='area:overview']").click()
        ov.locator("[data-failed-ship]").wait_for()

        ship = ov.locator("[data-failed-ship]")                       # the failed ship: both words, on WX-7
        assert "The ship of wexby/api failed at" in ship.inner_text()
        say(ship.locator("[data-word=rollback]"), "Roll back", "WX-7", "puts back the deploy before it")
        say(ship.locator("[data-word=rollforward]"), "Roll forward", "WX-7", "the fix ships with the next ship")

        ctl = lambda key: ov_control(ov, key)                         # noqa: E731 - each row opens to its words
        ov_tab(ov, "controls")
        say(ctl("work").locator("[data-word=hold]"), "Hold", CONTROL, "Agents get no new items")
        work = ctl("work")
        assert work.locator("[data-missing]").inner_text() == "Say the time of day, such as 18:00."
        work.get_by_label("Pause until", exact=True).fill("18:00")
        say(work.locator("[data-word='pause until 18:00']"), "Pause until", CONTROL, "Only expedite work starts")
        planner = ctl("capacity:planner.md")
        planner.get_by_role("button", name="One more for Planner").click()
        planner.get_by_role("button", name="One more for Planner").click()
        assert planner.locator(".ctl-e").inner_text().startswith("Planner will take 3 items at once, now 1.")
        planner.get_by_role("button", name="One fewer for Planner").click()
        assert planner.locator("[data-n]").inner_text() == "2"
        say(planner.locator("[data-word='capacity Planner 2']"), "Save", CONTROL, "Planner takes 2 items at once")
        assert ctl("rules").locator(".ctl-a button").count() == 0     # writes off in connections.yml: no word
        say(ctl("shift").locator("[data-word=shift]"), "Start a shift", CONTROL)
        say(ctl("runs").locator("[data-word=stop]"), "Stop runs", CONTROL, "Nothing starts")
        for key, level in (("autogo", "D"), ("autoship", "D+C")):
            ctl(key).get_by_label(f"Automatic {'go' if key == 'autogo' else 'ship'}: the level").select_option(level)
            say(ctl(key).locator(f"[data-word='{key} {level}']"), "Set", CONTROL)
        assert [(s.ref, s.text, s.actor) for s in kept(team)] == [
            ("WX-7", "rollback", OWNER), ("WX-7", "rollforward", OWNER), (CONTROL, "hold", OWNER),
            (CONTROL, "pause until 18:00", OWNER), (CONTROL, "capacity Planner 2", OWNER), (CONTROL, "shift", OWNER),
            (CONTROL, "stop", OWNER), (CONTROL, "autogo D", OWNER), (CONTROL, "autoship D+C", OWNER)]
        ov_tab(ov, "said")                                            # under the toasts the words left at 390 px
        trail = ov.locator("[data-words-list] [data-said]")
        trail.and_(ov.locator("[data-from=ui]")).nth(8).wait_for()    # the nine said here (the seed's draw first)
        came = trail.evaluate_all("els => els.map((e) => [e.dataset.from, e.dataset.state])")
        assert came[:9] == [["ui", "waiting"]] * 9 and {f for f, _ in came[9:]} == {"board"}   # then the seed's
        assert trail.first.locator("[data-came-from]").inner_text() == "From this page"
        assert trail.last.locator("[data-came-from]").inner_text() == "From the board"

        tiles = ov.locator("[data-number]")                           # the three numbers, each with its definition
        assert tiles.evaluate_all("els => els.map((e) => e.dataset.number)") == list(metrics.HEADLINE)
        assert tiles.nth(2).locator(".mv").inner_text() == "Not measured"
        assert tiles.nth(2).locator("[data-rule]").get_attribute("data-rule") == "core/metrics.py oversight_hours_per_merged"
        assert tiles.nth(2).locator(".mvs").first.inner_text() == "Per merged change"
        q = ov.locator("[data-ship-question]")
        options = q.locator("[data-option]").evaluate_all("els => els.map((e) => [e.dataset.option, e.disabled])")
        assert options == [["deployments", True], ["releases", True], ["workflow", True], ["none", True]]   # no git yet
        assert "Your rules name no git connection, so there is nothing to change yet." in q.inner_text()   # test_library.py answers
        ov_tab(ov, "off")
        off = ov.locator("[data-off=watch]")
        assert "The watch has not passed yet" in off.inner_text()
        assert off.get_by_role("button", name="Loops").count() == 1      # the watch's job on Flows > Loops (STK-4493)
        assert off.get_by_role("link", name="Grafana").count() == 0
        refused = ov.locator("[data-off=refused] .in-acts [data-issue]")   # its one action: the issue's page
        assert refused.inner_text() == "Open WX-9"
        assert ov.locator("[data-off=refused] [data-rule]").evaluate_all("els => els.map((e) => e.dataset.rule)") == [
            "heals.yml heals.refused", "core/health.py health.refused"]   # its own row (STK-5255), then its kind
        assert "core/health.py" not in ov.locator("[data-off=refused]").inner_text()   # no rule path printed
        assert "The schedule measures your history on its next run" in ov.locator("[data-baseline]").inner_text()
        for key, label in NOT_BUILT.items():                         # switched off, each naming its issue
            nb = ov.locator(f"[data-not-built={key}]").first if label else None
            says = page.locator("[data-overview] .nb", has_text=admin.NOT_BUILT[key]["what"]).first
            assert admin.NOT_BUILT[key]["issue"] in says.inner_text(), key
            if nb is not None:
                assert nb.locator("button").inner_text() == label and nb.locator("button").is_disabled()
        record = ov.locator("a[data-record]")                        # the record's row opens Record, which exports it
        assert record.get_attribute("href") == "/record" and record.get_by_role("button").count() == 0
        assert ov.get_by_role("button", name="Export the signed record").count() == 0
        holds = {k: ov.locator(f"[data-holds={k}]").inner_text() for k in ("board", "hatchet", "grafana", "ledger")}
        assert holds["board"] == "3 open issues" and re.fullmatch(r"[\d,]+ rows", holds["ledger"])
        # The setup check never ran: it shows on the first run only, or once it finds something to fix (only exceptions);
        # here a ship failed, so it is not the first run.
        assert ov.locator("[data-headline=failed]").count() == 1 and ov.locator("[data-off=setup_check]").count() == 0
        ov_tab(ov, "sits")
        read = call(team, "GET", "/api/overview-sits", headers=sign_in(team, "tok-ann")[0])[2]
        assert ov.locator("[data-path-state]").evaluate_all("els => els.map((e) => e.dataset.pathState)") == [
            st["state"] for st in read["path"] if st["n"]]                  # the bar's parts: a state with none left out
        ov.locator("[data-open-issues]").click()                          # where work sits opens Issues
        page.wait_for_selector("[data-main][data-shown='flow:request'] .studio h1")

        watch_pass(team)                                              # the watch's next pass records each word
        push(team)                                                    # and the stack says its reads changed
        menu_item(page, "area:overview").click()                      # from Issues, in the settings menu
        ov_tab(ov, "controls")
        ov.locator("[data-control='work'] [data-value]", has_text="Stopped, by ").wait_for()   # the stop came last
        assert ov.locator("[data-control='capacity:planner.md'] [data-value]").inner_text().startswith("Set by ")
        assert ov.locator("[data-control='autoship'] [data-value]").inner_text().startswith("Classes D and C ")
        assert page.evaluate("document.documentElement.scrollWidth") <= width
        assert page.errors == []
    finally:
        page.close()


def test_an_open_question_on_overview_outlives_a_read_that_lands_under_it(team, browser):
    """Overview draws its whole box again on each read (`readOverview`, asked again each second by admin.js
    `readAgain` while the stack reads), the header's bar with it: a read that landed between Roll back and its confirm
    drew the word idle under the click (STK-3915: the test above, red in CI on 2026-11-17, 11-18 and 11-19). Each
    question is kept by its place (shell.js `ASKING`), so the read draws it again and its yes is the person's word."""
    seed(team)
    page = _signed_in(team, browser)
    try:
        _view(page, "area:overview")
        ov = page.locator("[data-overview]")
        ov.locator("[data-failed-ship]").wait_for()
        page.locator("[data-main] [data-as-of]").first.wait_for()    # the first reads drew the page
        held = lambda box: say_under_a_read(page, box, "/api/overview", team)   # noqa: E731
        held(ov.locator("[data-failed-ship] [data-word=rollback]"))
        ov_tab(ov, "controls")
        held(ov_control(ov, "work").locator("[data-word=hold]"))
        assert [(s.ref, s.text, s.actor) for s in kept(team)] == [("WX-7", "rollback", OWNER), (CONTROL, "hold", OWNER)]
        watch_pass(team)                                              # the hold stands: two Releases
        push(team)                                                    # and the stack says its reads changed
        ov_tab(ov, "off")
        held(ov.locator("[data-off] [data-word=release]"))
        page.locator("[data-watch-open]").click()                     # the bar's: in the pill's popover, a state
        held(page.locator("[data-watch] [data-word=release]"))
        page.keyboard.press("Escape")
        assert [(s.ref, s.text, s.actor) for s in kept(team)] == [(CONTROL, "release", OWNER)] * 2
        assert page.errors == []
    finally:
        page.close()


def test_how_you_ship_keeps_its_question_when_a_read_lands_under_it(library, browser):
    """An answer to how you ship asks first, as a pull request (shell.js `filePr`): a read of Overview that lands
    while it asks draws the question again (STK-3915), and its yes opens the one pull request."""
    page = _signed_in(library, browser)
    try:
        _view(page, "area:overview")
        q = page.locator("[data-ship-question]")
        q.locator("[data-option=releases]").wait_for()
        page.locator("[data-main] [data-as-of]").first.wait_for()    # the first reads drew the page
        q.locator("[data-option=releases]").click()
        read_lands_under(page, "/api/overview", library, q.locator(".confirm"))
        q.get_by_role("button", name="Open the pull request").click()
        q.locator("[data-pr-opened]").wait_for()
        assert [o["title"] for o in library.forge.opened] == ["Rules: Count a GitHub release as a ship"]
        assert page.errors == []
    finally:
        page.close()


def test_a_word_without_the_right_is_refused_on_overview_naming_who_holds_it(team, browser):
    page = browser.new_page(viewport={"width": 1280, "height": 900})
    page.errors = []
    page.on("pageerror", lambda e: page.errors.append(str(e)))
    try:
        page.goto(team.url.rstrip("/") + address("area:overview"))         # its address in the app (decision 1)
        page.fill("#mand-token", "tok-cara")
        page.click("button[type=submit]")
        page.locator("[data-overview] [data-tab=controls]").click()
        box = ov_control(page.locator("[data-overview]"), "runs").locator("[data-word=stop]")
        box.wait_for()
        box.get_by_role("button", name="Stop runs", exact=True).click()
        box.locator(".confirm").get_by_role("button", name="Stop runs", exact=True).click()
        alert = box.get_by_role("alert")
        assert alert.inner_text() == ("stop needs release in people.yml, and you hold none, so "
                                      f"nothing was recorded. {OWNER} and bo may say it.")
        assert alert.locator("code").all_inner_texts() == ["stop", "release"]          # code, never backticks
        assert kept(team) == [] and page.errors == []
    finally:
        page.close()


def test_mand_admin_on_a_laptop_says_where_overview_is(repo, browser):  # noqa: F811
    import threading
    srv = admin.serve(repo, 0, token="t0ken", announce=lambda _: None)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    page = browser.new_page()
    try:
        open_view(page, srv.url, "area:overview", token=_own_token(srv.url))   # its address in the app (decision 1)
        assert page.locator("[data-main] [data-not-read]").inner_text() == "Not read yet: this comes from your stack."
        assert page.locator("[data-overview]").count() == 0
    finally:
        page.close()
        srv.shutdown()
        srv.server_close()


# --- what matters first, what is long folded, the links kept (STK-3178) ------------------------------------------------
def test_the_controls_fold_to_one_line_and_a_finding_lists_each_issue_it_names(team):
    data = read(team)
    roles = [c for c in data["levers"]["rows"] if "role" in c]
    assert len(roles) > 1
    assert data["levers"]["summary"] == f"Agents take new work: On · {len(roles)} roles at their files' numbers"
    at = now()
    late = health.Finding("late", 2, units=["board:WX-1", "board:WX-2"], data={"waits": [
        {"row": "board:WX-1", "hours": 30, "state": "todo", "limit_h": 24},
        {"row": "board:WX-2", "hours": 50.5, "state": "in_review", "limit_h": 48}]})
    assert core_lines.health_line(late, at, 24) == ("Work past its time limit: 2 (WX-1, 30 h in `todo`, limit 24 h; "
                                                    "WX-2, 50.5 h in `in_review`, limit 48 h).")      # mand health's
    assert core_lines.health_split(late, at, 24) == ("Work past its time limit: 2.", [
        "WX-1, 30 h in `todo`, limit 24 h", "WX-2, 50.5 h in `in_review`, limit 48 h"])
    over = health.Finding("late", 1, units=["board:WX-3"], data={"waits": [     # why a pass gave it to nobody (STK-3859)
        {"row": "board:WX-3", "hours": 22, "state": "admitted", "limit_h": 3, "why": "its agent has no free slot"}]})
    assert core_lines.health_line(over, at, 24) == ("Work past its time limit: 1 (WX-3, 22 h in `admitted`, limit 3 h, "
                                                    "not given out: its agent has no free slot).")
    one = health.Finding("refused", 1, units=["board:WX-9"], data={"rules": {"board:WX-9": "command.go"}})
    assert core_lines.health_split(one, at, 24) == (core_lines.health_line(one, at, 24), [])     # one issue: as it is
    seed(team)
    pol, led = policy.load(team.rules), ledger(team)
    try:
        engine.apply(Event("board", "issue.comment", now(), "WX-8", Actor("cara@wexby.test", "Cara Diaz"), {"text": "go"},
                           id="multica:c-cara-8"), pol, led)
    finally:
        led.db.close()
    refused = next(r for r in read(team)["off"]["rows"] if r["kind"] == "refused")
    assert refused["line"] == "Refused by your rules, last 24 h: 2."
    assert sorted(refused["items"]) == ["WX-8 by `command.go`", "WX-9 by `command.go`"]


def test_each_word_said_says_it_once_with_the_person_by_name(team):
    seed(team)
    h, _ = sign_in(team, "tok-ann")
    said = {w["id"]: w for w in current(team, "/api/words", headers=h)[2]["words"]}
    hold, cara = said["multica:c-hold"], said["multica:c-cara"]
    assert (hold["name"], hold["word"], hold["reason"]) == ("Ann Smith", "hold", "")      # the board's name, at sign-in
    assert (cara["name"], cara["word"], cara["verdict"]) == ("cara@wexby.test", "go", "refuse")   # not signed in: her id
    assert cara["reason"].startswith("Without holding ") and "said" not in cara["reason"]
    pol, led = policy.load(team.rules), ledger(team)
    try:
        aliased = dataclasses.replace(pol, aliases={"Cara Diaz": "cara@wexby.test", "cara-gh": "cara@wexby.test"})
        # an alias that is a name, never a login
        assert core_names.names(aliased, led) == {"cara@wexby.test": "Cara Diaz"}
        named = {w["id"]: w for w in core_names.said(words.trail(led, now()), core_names.names(aliased, led))}
        assert (named["multica:c-cara"]["name"], named["multica:c-hold"]["name"]) == ("Cara Diaz", OWNER)
        assert named["multica:c-cara"]["reason"] == cara["reason"]
    finally:
        led.db.close()
    assert core_names._rest("bo said `go`, which is the owner's answer, so it changes nothing.", "bo") == \
        "It is the owner's answer, so it changes nothing."
    assert core_names._rest("Agents get no new items: bo said `hold` on WX-1.", "bo") == \
        "Agents get no new items: bo said `hold` on WX-1."                   # only where it opens the reason


def _sections(ov) -> list[str]:
    return ov.locator(".ov-main > section, .ov-main > [data-section] > section").evaluate_all(   # a part reads on its own
        "els => els.map((e) => e.getAttribute('aria-label'))")


def test_overview_puts_the_status_card_and_the_numbers_first_and_the_rest_in_tabs_kept_in_the_address(team, browser):
    """STK-5114, the canvas's Main board: the status card, the three numbers, then the tabs, and the column beside
    them from the top. With no tab named it opens on What is off while something is off; `?tab=` opens the tab it
    names, kept through a reload; a tab shows a count only above 0."""
    seed(team)
    page = _signed_in(team, browser)
    try:
        _view(page, "area:overview")
        ov = page.locator("[data-overview]")
        ov.locator("[data-panel=off]").wait_for()                       # something is off: What is off first
        assert _sections(ov)[:3] == ["Is everything all right?", "A question, so a number can be measured",
                                     "The three numbers"]          # how do you ship, while it applies, between them
        tabs = ov.locator("[data-sections] [data-tab]")                  # the sections' links, each an address
        assert tabs.evaluate_all("els => els.map((e) => e.dataset.tab)") == ["off", "sits", "controls", "said", "adoption"]
        ov.locator("[data-tab=said] .count").wait_for()                  # the words' count, once read
        labels = tabs.evaluate_all("els => els.map((e) => e.innerText.replace(/\\s+/g, ' '))")    # its count beside
        assert re.fullmatch(r"What is off \d+", labels[0]) and re.fullmatch(r"Said, 2 weeks \d+", labels[3]), labels
        assert labels[1:3] + labels[4:] == ["Where work sits", "Controls", "Adoption"]          # no count of 0
        assert all(not t.endswith(" 0") for t in labels)
        side = ov.locator("aside > section").evaluate_all("els => els.map((e) => e.getAttribute('aria-label'))")
        assert side == ["Your words", "Healing, last 7 days", "Idle while work waited, today", "Where the detail lives"]
        tops = [ov.locator(s).bounding_box()["y"] for s in ("[data-headline]", "aside")]
        assert abs(tops[0] - tops[1]) < 1, tops                          # the column starts at the top, by the status card
        assert "null" not in ov.inner_text() and "[object" not in ov.inner_text()
        ov_tab(ov, "controls")                                           # a tab is kept in the address
        assert "tab=controls" in page.url
        ov.locator("[data-control='work']").wait_for()
        assert ov.locator("[data-control-group]").evaluate_all("els => els.map((e) => e.dataset.controlGroup)") == [
            "Work", "What starts and merges without you", "Items at once"]           # no budget in this team's rules
        page.reload()
        ov.locator("[data-panel=controls] [data-control='work']").wait_for()
        page.goto(team.url.rstrip("/") + address("area:overview") + "?tab=sits")          # a named tab opens
        ov.locator("[data-panel=sits] [data-path-state]").first.wait_for()
        ov_tab(ov, "off")                                                # the first tab is the plain address
        assert "tab=" not in page.url
        assert page.errors == []
    finally:
        page.close()


def test_a_control_card_on_what_is_off_opens_the_controls_tab(team, browser):
    """A capacity word stands: What is off names it, and its Controls link opens the Controls tab, where the row opens
    to its words."""
    seed(team)
    h, _ = sign_in(team, "tok-ann")
    assert call(team, "POST", "/api/word", {"issue": CONTROL, "text": "capacity Planner 2"}, headers=h)[0] == 200
    watch_pass(team)                                         # a capacity word: what is off links to the controls
    page = _signed_in(team, browser)
    try:
        _view(page, "area:overview")
        ov = page.locator("[data-overview]")
        ov.locator("[data-off] a[href^='/overview?tab=controls']").first.click()       # Controls' own address
        ov.locator("[data-panel=controls] [data-control='work']").wait_for()
        row = ov_control(ov, "capacity:planner.md")
        assert row.locator(".adv-h").get_attribute("aria-expanded") == "true" and row.locator("[data-n]").inner_text() == "2"
        assert page.errors == []
    finally:
        page.close()


def test_what_is_off_lists_each_issue_and_no_screen_shows_a_backtick(team, browser):
    seed(team)
    pol, led = policy.load(team.rules), ledger(team)
    try:
        engine.apply(Event("board", "issue.comment", now(), "WX-8", Actor("cara@wexby.test", "Cara Diaz"), {"text": "go"},
                           id="multica:c-cara-8"), pol, led)
    finally:
        led.db.close()
    page = _signed_in(team, browser, 390)
    try:
        _view(page, "area:overview")
        ov = page.locator("[data-overview]")
        refused = ov.locator("[data-off=refused]")
        refused.wait_for()
        assert refused.locator(".tag").text_content() == "Refused by your rules, last 24 h"
        assert refused.get_attribute("data-tone") == "warn"           # amber: nothing broke
        assert sorted(refused.locator("[data-off-items] li").all_inner_texts()) == ["WX-8 by command.go", "WX-9 by command.go"]
        assert ov.locator("[data-off=watch] code").inner_text() == "mand watch"
        assert ov.locator("[data-off=watch]").get_attribute("data-tone") == "bad"   # red: the watch broke
        assert "`" not in ov.inner_text() and ov.locator("code.ic").count() > 1
        ov_tab(ov, "said")
        ov.locator("[data-said]").first.wait_for()
        assert "`" not in ov.inner_text()
        for tab in ("controls", "sits"):
            ov_tab(ov, tab)
            assert "`" not in ov.inner_text(), tab
        for view in ("area:inbox", "flow:request"):
            _view(page, view)
            page.wait_for_timeout(500)                       # the screen's own read draws
            assert "`" not in page.locator("[data-main]").inner_text(), view
        _view(page, "area:overview")
        if page.locator("[data-goto-open]").is_visible():      # at a phone's width Go to sits behind its button
            page.locator("[data-goto-open]").click()
        goto = page.locator("[data-goto] input")                 # Go to opens an issue by its key from Overview
        goto.click()
        goto.press_sequentially("WX-9")
        page.locator("[data-goto-group=issue] .goto-r[data-goto-key='WX-9']").click()
        page.wait_for_selector("[data-issue-page='WX-9'] .ip-grid")
        assert "`" not in page.locator("[data-main]").inner_text()
        assert page.evaluate("document.documentElement.scrollWidth") <= 390
        assert page.errors == []
    finally:
        page.close()


def test_the_bar_and_the_issue_title_show_server_code_as_code(team, browser):
    """Text the server sends that a screen writes again after its first draw (the bar's check, the issue page's h1)
    goes through setText too: a failed rules check and a board title quote with backticks."""
    seed(team)
    folder = team.ledger.parent / "ui-rules"         # the page's own copy; a broken merge lands in it before the load
    classes = folder / "classes.yml"
    classes.write_text(classes.read_text().replace(f"format: {policy.RULES_FORMAT}", "format: 0", 1))
    pol, led = policy.load(team.rules), ledger(team)
    try:
        engine.apply(Event("board", "issue.created", now(), "WX-10", Actor(OWNER, "Ann Smith"),
                           {"title": "Run `mand watch` on the stack", "impact": "C"}, id="multica:new-WX-10"), pol, led)
    finally:
        led.db.close()
    page = _signed_in(team, browser)
    try:
        bar = page.locator("[data-banners] [data-banner=check]")      # a banner under the header, as the canvas draws
        bar.locator("code").first.wait_for()
        assert bar.locator(".banner-h").inner_text() == \
            "The check found a mistake: classes.yml: format is a whole number, 1 or more"
        assert "`" not in bar.inner_text() and bar.locator("code").inner_text() == "format"
        from stack_page import open_view
        open_view(page, team.url, "issue:page:WX-10")           # the title is read in after the first draw
        page.wait_for_selector("[data-issue-page='WX-10'] .ip-grid")
        h1 = page.locator("[data-main] h1")
        assert h1.inner_text() == "Run mand watch on the stack" and h1.locator("code").inner_text() == "mand watch"
        assert "`" not in bar.inner_text()
    finally:
        page.close()


@pytest.fixture
def unlinked(team, repo, tmp_path, multica):  # noqa: F811
    """The same stack served again, without the addresses of Hatchet and Grafana."""
    env = {k: v for k, v in ENV.items() if k not in ("HATCHET_URL", "GRAFANA_URL")}
    srv = admin.serve_team(repo, tmp_path / "ui-rules-unlinked", "127.0.0.1:0", {**env, "MULTICA_SERVER_URL": multica.url},
                           announce=lambda _: None, ledger=lambda: SQLiteLedger(team.ledger))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv
    srv.shutdown()
    srv.server_close()


def test_a_link_out_without_its_address_stays_switched_off_naming_what_to_set(unlinked, browser):
    page = _signed_in(unlinked, browser)
    try:
        _view(page, "area:overview")
        outs = page.locator("[data-overview] .outs")
        outs.locator("[data-out=board]").wait_for()
        assert outs.locator("[data-out]").evaluate_all("els => els.map((e) => [e.dataset.out, e.tagName])") == [
            ["board", "A"], ["hatchet", "DIV"], ["grafana", "DIV"]]
        assert outs.locator("[data-out] .out-n").all_inner_texts() == ["Board · Multica", "Clock · Hatchet", "Charts · Grafana"]
        assert outs.locator("a[data-record] .out-n").inner_text() == "Record · Ledger"
        for key, name in (("hatchet", "HATCHET_URL"), ("grafana", "GRAFANA_URL")):
            card = outs.locator(f"[data-out={key}]")
            assert card.get_attribute("aria-disabled") == "true" and card.locator("button, a").count() == 0
            why = card.locator("[data-out-why]")
            assert why.inner_text() == f"Set {name} in deploy/.env to link it."
            assert why.locator("code").all_inner_texts() == [name, "deploy/.env"]
        assert page.errors == []
    finally:
        page.close()


# --- the signed record (STK-3103): exported from the page by the owner, one download, `mand verify` passes ------------------
SIGNER = "wexby-labs"


@pytest.fixture
def signed(team, tmp_path, multica):  # noqa: F811
    """The same stack with its signing setting: a key made for the test, named by its path, and the signer. Its
    `allowed` is the allowed signers file an auditor holds. Without ssh-keygen it skips, and fails in CI."""
    need_ssh_keygen()
    key, allowed = keypair(tmp_path / "keys", SIGNER)
    srv = admin.serve_team(team.rules.parent, tmp_path / "signed-ui", "127.0.0.1:0",
                           {**ENV, "MULTICA_SERVER_URL": multica.url, "MANDATELY_EXPORT_KEY": str(key),
                            "MANDATELY_EXPORT_SIGNER": SIGNER},
                           announce=lambda _: None, ledger=lambda: SQLiteLedger(team.ledger))
    srv.ledger, srv.rules, srv.key, srv.allowed = team.ledger, team.rules, key, allowed
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv
    srv.shutdown()
    srv.server_close()


def exports(srv) -> list:
    led = ledger(srv)
    try:
        return [(r, list(led.transitions(r.id))) for r in led.rows(kind="export")]
    finally:
        led.db.close()


def unzip(data: bytes, into) -> object:
    """The download unpacked: the one folder it holds."""
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        names = z.namelist()
        z.extractall(into)
    (top,) = {n.split("/", 1)[0] for n in names}
    return into / top, sorted(n.split("/", 1)[1] for n in names)


def test_the_owner_exports_the_signed_record_as_one_download_and_the_ledger_says_who_and_when(signed, tmp_path, capsys):
    seed(signed)
    h, _ = sign_in(signed, "tok-ann")
    status, head, data = call(signed, "POST", "/api/record", {}, headers=h)
    assert status == 200 and head["content-type"] == "application/zip"
    name = re.fullmatch(r'attachment; filename="(mandately-record-\d{4}-\d{2}-\d{2}-\d{6})\.zip"',
                        head["content-disposition"])[1]
    folder, files = unzip(data, tmp_path / "download")
    assert folder.name == name
    assert files == ["agt-audit.json", "ledger.json", "manifest.json", "manifest.json.sig"]
    assert cli.main(["verify", str(folder), "--allowed-signers", str(signed.allowed)]) == 0
    assert f"The export verifies: signed by {SIGNER}," in capsys.readouterr().out
    (row, ts), = exports(signed)
    assert (row.state, row.closed, row.data["by"], row.data["signer"]) == ("exported", row.opened, OWNER, SIGNER)
    assert row.data["file"] == f"{name}.zip" and row.data["rows"] > 0
    (t,) = ts
    assert (t.actor, t.actor_type, t.rule, t.to_state) == (OWNER, "person", "export.signed", "exported")
    assert re.fullmatch(rf"Ann Smith exported the signed record: \d+ rows and \d+ transitions, signed by {SIGNER}\.",
                        t.reason)
    assert "record" not in admin.NOT_BUILT


def test_the_export_is_the_owners_and_needs_the_stacks_key_each_refusal_saying_why(signed, team):
    h, _ = sign_in(signed, "tok-bo")                                    # release and go, not the owner
    status, _, data = call(signed, "POST", "/api/record", {}, headers=h)
    assert (status, data["error"]) == (403, f"Only the owner exports the signed record: people.yml names {OWNER}.")
    assert call(signed, "POST", "/api/record", {})[0] == 401             # signed out
    h, _ = sign_in(team, "tok-ann")                                     # a stack without the setting
    status, _, data = call(team, "POST", "/api/record", {}, headers=h)
    assert (status, data["error"]) == (503, admin.NO_SIGNING)
    signed.key.unlink()                                                 # the setting names a key that is gone
    h, _ = sign_in(signed, "tok-ann")
    status, _, data = call(signed, "POST", "/api/record", {}, headers=h)
    assert status == 503 and data["error"].startswith(f"No signing key at {signed.key} on the server.")
    assert exports(signed) == []                                        # nothing recorded for a refusal
    assert admin.signing_from({"MANDATELY_EXPORT_KEY": "/k"}) is None   # both or nothing


def test_overviews_record_row_opens_record_whose_export_tab_exports_it(team, browser):
    """Where the detail lives keeps a row for the record, its fact under it, and no export of its own (the owner's look of
    2026-12-07): the row opens Record, whose Export tab exports it (tests/screens/test_record.py)."""
    seed(team)
    page = _signed_in(team, browser)
    try:
        _view(page, "area:overview")
        row = page.locator("[data-overview] a[data-record]")
        row.wait_for()
        assert re.fullmatch(r"[\d,]+ rows?", row.locator("[data-holds=ledger]").inner_text())
        assert page.locator("[data-overview]").get_by_role("button", name="Export the signed record").count() == 0
        row.click()
        page.wait_for_selector("[data-main][data-shown='area:record:ledger'] .studio h1")
        assert page.errors == []
    finally:
        page.close()


def test_what_is_off_says_each_kinds_normal_time_what_comes_next_and_its_open_repeat():
    """STK-5011: beside each kind's line, its normal time from its own history as the watch's last pass kept it, how
    many of its times cleared on their own, what happens next (its heals.yml row's `does`, or who hears of it another
    way) and its repeat request while one is open."""
    from mandately.core import repeats
    pol, led = policy.load(policy.DEFAULT_PACK), SQLiteLedger()
    kept = {"unfound_passes": {"": {"min": 42.4, "spells": 21, "own": 21, "longest": 90.0}},
            "refused": {"command.widen": {"min": None, "spells": 3, "own": 2, "longest": 60.0},
                        "command.release": {"min": 1440.0, "spells": 12, "own": 11, "longest": 1440.0}},
            "twins": {"": {"min": None, "spells": 4, "own": 4, "longest": 230.0}}}
    led.put(Row(id="repeat:slots/1", kind="repeat", state=repeats.OPEN, opened=T0, updated=T0, refs=["board:WX-77"],
                data={"issue": "WX-77"}))
    got = overview_reads.history(pol, led, "unfound_passes", kept)
    assert got["normal"] == "Normal time 42 min: 21 of 21 times in the last 14 days cleared on their own."
    assert got["next"].startswith("Next: Sends a finding no other row reads on to the doctor")
    assert got["next_rule"] == {"file": "heals.yml", "key": "heals.other_kinds"} and got["repeat"] is None
    assert overview_reads.history(pol, led, "refused", kept)["normal"] == (
        "Normal time 24 h: 13 of 15 times in the last 14 days cleared on their own.")    # the cause seen most
    assert overview_reads.history(pol, led, "twins", kept)["normal"] == (
        "No normal time yet: 4 of 4 times in the last 14 days cleared on their own, and a normal time needs 5.")
    slots = overview_reads.history(pol, led, "slots", kept)
    assert slots["normal"] == "No normal time yet: not found before in the last 14 days."
    assert slots["repeat"] == "WX-77" and slots["next_rule"] == {"file": "heals.yml", "key": "heals.slots"}
    assert overview_reads.history(pol, led, "alerts", kept)["next"] == \
        "Next: Ops has it, through the incidents connection."
    assert overview_reads.history(pol, led, "failed_jobs", kept) | {"normal": ""} == {
        "normal": "", "next": "Next: A notice of its own tells a person.", "repeat": None, "next_rule": None}
    from mandately.core import health                                   # STK-5240: the row that acts on it
    led.put(Row(id="board:WX-5", kind="request", state="merged", opened=T0, updated=T0, data={"held": ["change"]}))
    rid = health.finding_id("machine_held", "board:WX-5")
    led.put(Row(id=rid, kind="finding", state="open", opened=T0, updated=T0,
                data={"kind": "machine_held", "subject": "board:WX-5", "since": T0.isoformat()}))
    assert overview_reads.history(pol, led, "machine_held", kept, T0)["next_rule"]["key"] == "heals.machine_held"
    led.put(Row(id="board:WX-5", kind="request", state="merged", opened=T0, updated=T0, data={"held": ["ship"]}))
    got = overview_reads.history(pol, led, "machine_held", kept, T0)          # its row's `held in [...]` leaves it out
    assert got["next_rule"]["key"] == "heals.other_kinds" and got["next"].startswith("Next: Sends a finding no other")
    from mandately.core import schema                                   # STK-5035: the window the normal times are
    conf = schema.over(pol.repeats, days=30, sources={"findings": {"days": 7}})   # worked out over, not a row's own
    own = dataclasses.replace(pol, repeats=conf, repeat_sources=policy._repeat_sources(
        conf, policy._default_block("lifecycle.yml", "repeats")))
    assert own.repeat_sources["findings"].days == 7
    assert overview_reads.history(own, led, "unfound_passes", kept)["normal"] == (
        "Normal time 42 min: 21 of 21 times in the last 30 days cleared on their own.")


# --- the status card, one card per subject, the time in each state (STK-5114, the design canvas) ------------------------
def test_a_finding_about_an_issue_that_is_off_joins_its_card_and_one_about_anything_else_stays_a_card_of_its_own(
        tmp_path, monkeypatch):
    """One card per subject: `cracks` on WX-1 joins the card of WX-1's late work, `slots` on WX-2 (no card names it)
    and the watch (about no subject) stay cards of their own; main's red check, named by two of its runs, is one
    subject, and a failed run on WX-1 is red, so it heads What is off and late work joins it instead."""
    from mandately.core import overview_reads
    at = now()
    late = health.Finding("late", 1, ["board:WX-1"], data={"waits": [
        {"row": "board:WX-1", "hours": 30, "state": "todo", "limit_h": 24}]})
    cracks = health.Finding("cracks", 1, ["board:WX-1"], at=at, data={"cracks": [{"issue": "WX-1", "why": "no rule"}]})
    slots = health.Finding("slots", 1, ["board:WX-2"], at=at, data={"limit_h": 240, "slots": [
        {"row": "WX-2", "hours": 300, "family": []}]})
    watch = health.Finding("watch", 1, at=None)
    assert overview_reads.subjects("cracks", ["board:WX-1/abc"], {}) == ["issue:WX-1"]
    assert overview_reads.subjects("late", ["request:wexby/api#WX-1"], {}) == ["issue:WX-1"]
    assert overview_reads.subjects("failed_runs", ["run:r1", "run:r2"], {"issues": ["WX-1", None]}) == \
        ["issue:WX-1", "run:r2"]
    assert overview_reads.subjects("seats", ["seat:build", "seat:build"], {}) == ["seat:build"]
    assert overview_reads.subjects("main", ["main:1", "main:2"], {"red": [{"repo": "api", "check": "ci"}],
                                                                  "flaky": [{"repo": "api", "check": "ci"}]}) == \
        ["check:api/ci"]
    assert overview_reads.subjects("watch", [], {}) == []

    def off(found):
        monkeypatch.setattr(health, "check", lambda *a, **k: found)
        led = SQLiteLedger(tmp_path / "ledger.db")
        try:
            return overview.off(policy.load(policy.DEFAULT_PACK), led, at, None)["rows"]
        finally:
            led.db.close()

    rows = off([late, cracks, slots, watch])
    assert [(r["kind"], [j["kind"] for j in r["joined"]]) for r in rows] == [
        ("watch", []), ("late", ["cracks"]), ("slots", [])]                        # what broke first, then KINDS order
    assert rows[1]["issue"] == "WX-1" and rows[1]["joined"][0]["line"].startswith("Open work no rule gives to an agent")
    assert (rows[0]["cls"], rows[1]["cls"]) == ("bad", "warn")                     # late work is amber, never red
    failed = health.Finding("failed_runs", 1, ["run:r1"], data={"issues": ["WX-1"]})
    assert [(r["kind"], [j["kind"] for j in r["joined"]]) for r in off([late, failed, cracks])] == [
        ("failed_runs", ["late", "cracks"])]

    # A row about a subject an earlier card names and one no card names: the overlap joins that card with its items,
    # the rest stay a card of their own, and no card or join is left with no unit (STK-5114 review, round 1).
    failed = health.Finding("failed_runs", 1, ["run:r1"], data={"issues": ["WX-1"]})
    both = health.Finding("late", 2, ["board:WX-1", "board:WX-9"], data={"waits": [
        {"row": "board:WX-1", "hours": 30, "state": "todo", "limit_h": 24},
        {"row": "board:WX-9", "hours": 50, "state": "doing", "limit_h": 48}]})
    rows = off([both, failed])
    assert [(r["kind"], r["subjects"], [j["kind"] for j in r["joined"]]) for r in rows] == [
        ("failed_runs", ["issue:WX-1"], ["late"]), ("late", ["issue:WX-9"], [])]
    assert "WX-1, 30 h in `todo`" in rows[0]["joined"][0]["line"] and "WX-9" not in rows[0]["joined"][0]["line"]
    assert rows[1]["line"].startswith("Work past its time limit: 1 (WX-9, 50 h in `doing`") and rows[1]["issue"] == "WX-9"
    seat = health.Finding("seats", 1, ["seat:build"], data={"seats": [
        {"seat": "build", "until": at.isoformat(), "lent": None, "waiting": 0}]})
    two = health.Finding("seats", 2, ["seat:build", "seat:review"], data={"seats": [
        {"seat": "build", "until": at.isoformat(), "lent": None, "waiting": 0},
        {"seat": "review", "until": at.isoformat(), "lent": None, "waiting": 0}]})
    cards = overview_reads.joined([{"kind": "seats", "subjects": ["seat:build"], "each": ["seat:build"]},
                                   {"kind": "slots", "subjects": ["seat:build", "seat:review"],
                                    "each": ["seat:build", "seat:review"]}])
    assert [(c["kind"], c["keep"], [(j["kind"], j["keep"]) for j in c["joined"]]) for c in cards] == [
        ("seats", None, [("slots", [0])]), ("slots", [1], [])]
    assert [s for c in cards for s in c["subjects"]] == ["seat:build", "seat:review"]   # the build seat once
    assert overview_reads.narrow(2, ["seat:build", "seat:review"], two.data, [1]) == (
        1, ["seat:review"], {"seats": [two.data["seats"][1]]})
    assert overview_reads.narrow(1, ["seat:build"], seat.data, None) == (1, ["seat:build"], seat.data)
    # A row that cannot be cut (main's check names its runs) joins the first card it names whole, and its other
    # subjects are that card's from then on.
    cut = overview_reads.joined([{"kind": "failed_runs", "subjects": ["check:api/ci"], "each": ["check:api/ci"]},
                                 {"kind": "main", "subjects": ["check:api/ci", "check:web/ci"], "each": None},
                                 {"kind": "late", "subjects": ["check:web/ci"], "each": ["check:web/ci"]}])
    assert [(c["kind"], [(j["kind"], j["keep"]) for j in c["joined"]]) for c in cut] == [
        ("failed_runs", [("main", None), ("late", None)])]
    assert overview_reads.each("main", 2, ["main:1", "main:2"], {}) is None
    assert overview_reads.each("late", 3, ["board:WX-1", "board:WX-2"], {}) is None        # counts something else


def test_the_read_carries_the_median_time_in_each_state_this_week_and_last(team):
    """Where work sits: each state's median hours this week and last, the numbers core.metrics `flow` gives Reports."""
    from mandately.cli.common import _week
    seed(team)
    data = read(team)
    pol, led = policy.load(team.rules), ledger(team)
    try:
        at = datetime.fromisoformat(data["at"])
        week, last = (metrics.flow(pol, led, *_week(None, b, at)[:2])["time_in_state_median_h"] for b in (False, True))
    finally:
        led.db.close()
    assert [(s["state"], s["median_h"], s["median_last_h"]) for s in data["path"]] == [
        (s["state"], week.get(s["state"]), last.get(s["state"])) for s in data["path"]]
    assert "median_h" not in (data["builds"] or [{}])[0]


@pytest.mark.parametrize("case,off,inbox,key,title,sub,button", [
    ("something off", 3, 2, "off", "3 things are off", "Everything else is moving: 5 open issues are on time.", True),
    ("one thing off", 1, 0, "off", "1 thing is off", "Everything else is moving: 5 open issues are on time.", True),
    ("nothing off, the Inbox empty", 0, 0, "clear", "Nothing needs you",
     "Nothing is off, and nothing waits in your Inbox. 5 open issues are moving on time.", False),
    ("nothing off, items in the Inbox", 0, 4, "calm", "Nothing is off", "5 open issues are moving on time.", True),
    ("nothing off, the Inbox not counted yet", 0, None, "calm", "Nothing is off", "5 open issues are moving on time.", True),
    # nothing open: no "0 open issues" sentence (the owner's look of 2026-12-07)
    ("nothing open, the Inbox empty", 0, 0, "clear", "Nothing needs you", "Nothing is off, and nothing waits in your Inbox.",
     False),
    ("nothing open, items in the Inbox", 0, 4, "calm", "Nothing is off", "", True),
    ("all that is open is off", 2, 1, "off", "2 things are off", "", True),
], ids=lambda v: v if isinstance(v, str) and " " in v else None)
def test_the_status_card_says_what_is_off_or_that_nothing_needs_you(case, off, inbox, key, title, sub, button):
    from mandately.core import overview_reads
    d = {"watch": {"state": "on", "at": now().isoformat()}, "baseline": {"recorded": True}, "failed": [],
         "off": {"rows": [{"kind": "late"}] * off, "on_time": 0 if case.startswith(("nothing open", "all that")) else 5}}
    hl = overview_reads.headline(d, inbox)
    assert (hl["key"], hl["title"], hl["sub"], "inbox" in hl) == (key, title, sub, button)
    if button:
        assert hl["inbox"] == inbox                                            # Open the Inbox, with its count
    assert overview_reads.headline({**d, "watch": {"state": "hold", "at": "x", "hold": {"by": "Ann"}}}, inbox)["key"] \
        == "hold"                                                              # today's other states keep their words
