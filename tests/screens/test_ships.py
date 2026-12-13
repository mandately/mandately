"""Work > Ships (ui/src/screens/ships/, cli/ships.py): its tests, its place in the menu and its rows of the headless check
(cli/page.py)."""
from __future__ import annotations

import datetime
import re

import pytest

from mandately.core.ledger import SQLiteLedger
from screens.held import say_under_a_read
from stack_page import (OWNER, SCHEMES, WIDTHS, _Frames, _history_pass, _ids_shown,  # noqa: F401 - fixtures
                        _listed, _shots, ships)
from test_signin import call, current, multica, sign_in  # noqa: F401 - fixtures

PLACES = {"area:ships": ("Work", "Ships", 30)}
FRAMED = {"area:ships": ("Work lists", _listed("Work lists"))}
FRAMED_AT = {"area:ships": 70}


# --- Work > Ships (STK-3712, the canvas's AppShips; UI31) --------------------------------------------------------------
# The screen over a ledger the Shipper wrote itself (tests/test_reads.py `make_trains`), in each of the board's four
# scenarios: every train with its changes, checks and words, each row naming its rule and file, said "as of".
def _ships(srv, token="tok-ann") -> dict:
    """Ships' read with its deploys per week, a part of its own built behind the page (STK-5474), as `deploys`."""
    h = sign_in(srv, token)[0]
    status, _, data = current(srv, "/api/ships", headers=h)
    assert status == 200, data
    status, _, deploys = current(srv, "/api/ships-deploys", headers=h)
    assert status == 200 and deploys["as_of"], deploys
    return {**data, "deploys": deploys}


def _rules_of(data: dict) -> list[dict]:
    """Every rule the read names: each train's, place's and step's, the failed cards', what waits, and the deploys'."""
    trains = [*data["trains"], *data["failed"], *data["preflight"]]
    out = [t["rule"] for t in data["trains"]] + [data["deploys"]["rule"]]
    out += [x["rule"] for t in trains for p in t["places"] for x in (p, *p["steps"])]
    out += list((data["next"] or {}).get("rules", {}).values())
    return out


@pytest.mark.parametrize("ships", ["Nothing to ship", "Waits for ship", "A ship failed", "Preflight failed"],
                         indirect=True)
def test_ships_reads_each_board_scenario_with_the_rule_and_file_on_every_row(ships):
    data = _ships(ships)
    assert data["read"] and datetime.datetime.fromisoformat(data["as_of"])
    assert all(r["file"] and r["key"] for r in _rules_of(data)), _rules_of(data)
    top = {"Nothing to ship": (0, 0, None), "Waits for ship": (0, 0, ["WX-504"]), "A ship failed": (1, 0, None),
           "Preflight failed": (0, 1, None)}[ships.name]
    assert (len(data["failed"]), len(data["preflight"]),
            data["next"] and [r["key"] for r in data["next"]["requests"]]) == top
    assert data["trains"][-1]["state"] == "shipped" and data["trains"][-1]["changes"] == ["wexby/api#88"]


@pytest.mark.parametrize("ships", ["A ship failed"], indirect=True)
def test_a_failed_trains_rollback_is_kept_as_the_person_shown_at_once_and_refused_for_one_without_the_right(ships):
    """Cara holds no right: her `rollback` is refused, naming who may. Ann's is kept on the ledger as her, shows as
    said on the stored screen before any re-read, and the watch's next pass records it as her word on the issue."""
    from mandately.core import commands, words as core_words
    h_cara = sign_in(ships, "tok-cara")[0]
    status, _, refused = call(ships, "POST", "/api/word", {"issue": "WX-504", "text": "rollback"}, headers=h_cara)
    assert status == 403 and "people.yml" in refused["error"], refused
    h = sign_in(ships, "tok-ann")[0]
    before = _ships(ships)
    status, _, said = call(ships, "POST", "/api/word", {"issue": "WX-504", "text": "rollback"}, headers=h)
    assert status == 200, said
    led = SQLiteLedger(ships.ledger)
    try:
        assert [(s.actor, s.ref, s.text) for _, s in core_words.waiting(led)] == [(OWNER, "WX-504", "rollback")]
    finally:
        led.db.close()
    status, _, after = call(ships, "GET", "/api/ships", headers=h)          # read at the ask, as of the word
    assert status == 200 and after["as_of"] != before["as_of"]
    (card,) = after["failed"]
    assert {w["text"]: bool(w.get("said_at")) for w in card["words"]} == {"rollback": True, "rollforward": False,
                                                                          "hold": False}
    _history_pass(ships)
    led = SQLiteLedger(ships.ledger)
    try:
        rec = [t for t in led.transitions() if t.rule == "command.rollback"]
        assert [(t.actor, t.verdict) for t in rec] == [(OWNER, "proceed")] and commands.parse("rollback")
    finally:
        led.db.close()


@pytest.mark.parametrize("ships", ["Waits for ship"], indirect=True)
def test_ship_all_on_what_waits_is_kept_as_the_holder_and_recorded_on_the_next_pass(ships):
    data = _ships(ships, "tok-bo")
    on = data["next"]["ask"]["issue"]
    h = sign_in(ships, "tok-bo")[0]
    status, _, said = call(ships, "POST", "/api/word", {"issue": on, "text": "ship all"}, headers=h)
    assert status == 200 and said["word"] == "ship", said
    _history_pass(ships)
    led = SQLiteLedger(ships.ledger)
    try:
        assert [(t.actor, t.verdict) for t in led.transitions() if t.rule == "command.ship"
                and t.at > datetime.datetime.fromisoformat(data["as_of"])] == [("bo@wexby.test", "proceed")]
    finally:
        led.db.close()


DEPLOYS_WEB = ("board: {kind: multica, workspace: wexby, control: WX-999, writes: true}\n"
               "git: {kind: github, repos: [wexby/api, wexby/web], writes: true, "
               "deploy_workflows: {wexby/web: deploy.yml}}\n")


def test_what_waits_for_ship_is_only_in_the_repositories_the_git_connection_deploys_as_the_departure_reads_it(
        tmp_path, monkeypatch, multica):  # noqa: F811
    """STK-3765 (2026-11-21): a change merged in each of three repositories and not shipped, wexby/web with a
    deploy workflow in connections.yml, wexby/api connected with none, and wexby/old no longer connected (a retired
    repository the ledger still holds merges of). The page beside the watch reads with the watch's git connection, built
    from connections.yml as the watch builds it, so Work > Ships' next names only wexby/web's request and change, the
    departure's own list (core.shipper `waiting` with that forge), and Overview's `ship` and Flows > Ships count the same.
    Before, the page read without a forge and named all three."""
    import threading
    from mandately.cli import admin, local
    from mandately.core import policy, shipper, watch
    from mandately.core.events import Event
    from stack_page import ENV, _team_rules, pinned
    from test_integrator_shipper import Forge
    from test_reads import BUILDER, PINNED, RELEASER, SHIP_YML, ShipBoard
    work = _team_rules(tmp_path, monkeypatch, {"connections.yml": DEPLOYS_WEB, "ship.yml": SHIP_YML})
    pol = policy.load(work / ".mandately")
    at = lambda m: PINNED + datetime.timedelta(minutes=m)                     # noqa: E731
    board, forge = ShipBoard(at), Forge()
    for n, (repo, key) in enumerate((("wexby/web", "WX-601"), ("wexby/api", "WX-602"), ("wexby/old", "WX-603")), 1):
        board.new(0, key)
        forge.said.append(Event("git", "pr.merged", at(n), f"{repo}#{n}", BUILDER, {
            "repo": repo, "number": n, "title": f"{key}: the change", "paths": ["src/x.py"], "merged_by": RELEASER.id,
            "sha": str(n) * 40, "merged_sha": str(n) * 40, "issue": key, "issue_from": "title"},
            id=f"git:{repo}:{n}:merged"))
    state = tmp_path / "state"
    state.mkdir()
    led = SQLiteLedger(state / "ledger.db")
    watch.run_once(pol, led, board, forge, start=PINNED - datetime.timedelta(minutes=5), now=at(5))
    assert sorted(r.data["repo"] for r in led.rows(kind="land")) == ["wexby/api", "wexby/old", "wexby/web"]
    monkeypatch.setenv("GITHUB_TOKEN", "ghp_x")                 # the watch's forge: built, never asked (no network)
    gh = local.build_adapter("git", local.load_connections(work / ".mandately")["git"])
    departs = shipper.waiting(pol, led, gh)                     # what the departure names with the watch's forge
    led.db.close()
    assert [(d["key"], d["repos"]) for d in departs] == [("WX-601", ["wexby/web"])]
    srv = admin.serve_team(work, state / "ui-rules", "127.0.0.1:0", {**ENV, "MULTICA_SERVER_URL": multica.url},
                           announce=lambda _: None, ledger=lambda: SQLiteLedger(state / "ledger.db"),
                           git=lambda: (gh, None, threading.Lock()))
    pinned(srv, at(5))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        n = _ships(srv)["next"]
        assert [r["key"] for r in n["requests"]] == [d["key"] for d in departs] == ["WX-601"]
        assert (n["changes"], n["repos"]) == (["wexby/web#1"], ["wexby/web"])
        assert n["deploy"] == [{"repo": "wexby/web", "workflow": "deploy.yml"}]
        h = sign_in(srv, "tok-ann")[0]
        words = {w["word"]: w for w in current(srv, "/api/overview", headers=h)[2]["words"]}
        assert (words["ship"]["n"], words["ship"]["count"]) == (1, "1 on main")
        assert current(srv, "/api/flows-ships", headers=h)[2]["now"]["waiting"] == 1
    finally:
        srv.shutdown()
        srv.server_close()


SHIPS_SEEN = {  # what each board scenario shows on top, by its element and the words it holds
    "Nothing to ship": ("[data-next=none] > p", "Nothing waits on main."),
    "Waits for ship": ("[data-next=waits] [data-next-ask]", "1 change waits on main. Its ask is open on "),
    "A ship failed": ("[data-failed-train] [data-rode]", "1 change rode. Choose one on WX-504; nothing changes until "
                                                         "you do."),
    "Preflight failed": ("[data-preflight-failed]", "Preflight failed: migrations-check. Train 3 stopped before its "
                                                    "deploy. Nothing was deployed."),
}
PINNED_ON_TOP = {"Nothing to ship": "data-next", "Waits for ship": "data-next", "A ship failed": "data-failed-train",
                 "Preflight failed": "data-preflight-failed"}
# A rule as the page names it, read from its hook (`.from[data-rule]`, "<file> <key>"): a card's rule line (kit RuleRefs)
# says a file once before its keys, so its text is not the pair.
RULE_OF = "els => els.map((e) => e.dataset.rule)"
COUNTS = re.compile(r"^\d+ requests?$")
# The next departure's line (STK-5188): when it leaves, as the browser's clock says it, and how many requests ride it.
LEAVES = re.compile(r"^(Today|Tomorrow|\d{1,2} [A-Z][a-z]{2}) at (\d\d:\d\d), with (\d+) requests?$")


def _said(p, where: str) -> str:
    return " ".join(p.locator(where).first.inner_text().replace("`", "").split())


def _top(p):
    """What Ships shows first under its line of numbers (the kit's Summary, the page's first part): a card that needs a
    word, else the next departure beside the deploys per week."""
    assert p.locator("[data-ships] > *").first.get_attribute("data-summary") is not None
    return p.locator("[data-ships] > :not([data-summary])").first


def _holds(el, attr: str) -> bool:
    """`el` is the element with `attr`, or holds it as a child (the next departure, in its row beside the deploys)."""
    return el.evaluate(f"(e) => e.matches('[{attr}]') || !!e.querySelector(':scope > [{attr}]')")


def _opened(row) -> None:
    """A train's line opened by its chevron (kit/groups.tsx `OpenRow`), where its detail is."""
    chev = row.locator(".orow-chev")
    if chev.get_attribute("aria-expanded") != "true":
        chev.click()
    assert chev.get_attribute("aria-expanded") == "true" and row.locator("[data-train-detail]").count() == 1


@pytest.mark.parametrize("ships", list(SHIPS_SEEN), indirect=True)
def test_ships_draws_each_board_scenario_at_400_and_1280_px_light_and_dark(ships, browser, tmp_path):
    """Each scenario of AppShips, framed at both widths and schemes as the headless check frames a screen: the line of
    numbers first, then what it shows on top (a failed ship or preflight pinned there), the next departure with when it
    leaves, its requests by name and its ask's issue, each train one line in its week's group with its requests counted,
    its three steps and no change listed until it opens, its "as of", no console error and no sideways scroll; then each
    train opened, which names its ship issue, and the newest left open: a rule with its file under every step, who said
    ship and its changes (STK-5188, on the rows of STK-3712 and STK-4006). The frames are
    `area-ships-<scenario>-<width>-<scheme>.png` and `area-ships-open-...`, with MAND_SHOTS_DIR set in that folder too.
    Bo and Ann signed in, so each reads by name (STK-3829)."""
    into = _shots(tmp_path)
    wrong = {}
    sign_in(ships, "tok-bo")
    data = _ships(ships, "tok-bo")
    for width in WIDTHS:
        for scheme in SCHEMES:
            frames = _Frames(ships, browser, width, scheme, into)
            try:
                frames.show("area:ships")
                p = frames.page
                where, says = SHIPS_SEEN[ships.name]
                shown = _said(p, where)
                assert shown.startswith(says), (where, shown)
                assert _holds(_top(p), PINNED_ON_TOP[ships.name])
                assert p.locator("[data-summary] [data-figure]").evaluate_all("els => els.map((e) => e.dataset.figure)") \
                    == ["next", "failed", "deploys"]
                trains = p.locator("[data-main] [data-train]")
                assert trains.count() == {"Nothing to ship": 1, "Waits for ship": 1, "A ship failed": 2,
                                          "Preflight failed": 3}[ships.name] == len(data["trains"])
                assert p.locator("[data-main] [data-week-group]").count() >= 1
                for i, t in enumerate(data["trains"]):
                    row = trains.nth(i)
                    count = " ".join(row.locator("[data-train-count]").inner_text().split())
                    assert COUNTS.match(count) and int(count.split()[0]) == len(t["requests"]), row.inner_text()
                    assert row.locator("[data-train-n]").inner_text() == f"#{t['n']}"
                    assert len(row.locator("[data-train-steps]").get_attribute("data-train-steps").split()) == 3
                    assert row.locator(".chip, [data-step]").count() == 0       # one line: its list waits to be opened
                if ships.name == "Waits for ship":
                    line = re.fullmatch(LEAVES, _said(p, "[data-next-line]"))
                    assert line and line.group(2) == p.evaluate(CLOCK, data["next"]["departure"]["at"]), line
                    assert int(line.group(3)) == len(data["next"]["requests"])
                    assert p.locator("[data-next-ask] [data-issue]").inner_text() == data["next"]["ask"]["issue"]
                    assert p.locator("[data-next] [data-request]").evaluate_all(
                        "els => els.map((e) => e.dataset.request)") == [r["key"] for r in data["next"]["requests"]]
                    assert p.locator("[data-next] .chip").count() == 0          # no change listed on it
                    assert [p.locator("[data-next] [data-step]").nth(i).get_attribute("data-step") for i in range(3)] \
                        == ["Preflight", "Deploy", "Live check"]
                    assert "migrations-check" in data["next"]["preflight_runs"]
                    assert _said(p, "[data-next-steps]") == ("Before it leaves: the migrations check. wexby/web deploys by your git "
                                                             "connection. After the deploy, api.wexby.test/health must answer.")
                    assert set(p.locator("[data-next] [data-rules] .from").evaluate_all(RULE_OF)) == {
                        f"{r['file']} {r['key']}" for r in [*(data["next"]["rules"][k] for k in ("departure", "preflight", "deploy", "live")),
                                                           {"file": "people.yml", "key": "roles.ship"}]}
                    assert p.locator("[data-next] .from").count() == p.locator("[data-next] [data-rules] .from").count()  # one line
                    assert p.locator("[data-who-ships]").inner_text() == "Ann Smith or Bo Lind may say ship."
                if ships.name == "A ship failed":
                    assert p.locator("[data-failed-train] [data-step='Live check'][data-result=failed]").count() == 1
                    assert p.locator("[data-failed-train] [data-word=rollback] button").first.is_enabled()
                    assert p.locator("[data-failed-train] [data-changes] .chip").all_inner_texts() == ["wexby/web#95"]
                    failed = p.locator("[data-main] [data-train][data-state=failed]").first
                    assert failed.locator("[data-train-state]").inner_text() == "Failed"
                    assert failed.locator("[data-train-says]").inner_text() == "Live check failed"   # in words
                    assert failed.locator("[data-seg=failed]").count() == 1
                frames.save("area-ships")
                found = frames.check("area:ships")
                for i in range(trains.count() - 1, -1, -1):                   # each opened; the newest stays open
                    row = trains.nth(i)
                    _opened(row)
                    assert re.fullmatch(r"WX-50\d", row.locator("[data-train-issue] [data-issue]").inner_text())
                    if i:
                        row.locator(".orow-chev").click()
                first = trains.first
                steps = first.locator("[data-step]")
                assert steps.count() >= 3 and first.locator("[data-step] .from").count() == steps.count()
                assert _ids_shown(p, [OWNER, "bo@wexby.test"]) == []
                assert re.search(r"Bo Lind said ship on WX-50\d at ", first.inner_text())
                assert first.locator("[data-changes] .chip").count() >= 1
                frames.save("area-ships-open")
                found += frames.check("area:ships")
                if found:
                    wrong[f"{width}-{scheme}"] = found
            finally:
                frames.page.close()
    assert wrong == {}, wrong


LONG = 57       # a long train: more than 50 changes, as the web train of 2026-11-21 (STK-3994) carried
RIDING = 17     # requests on the next departure, as on 2026-12-07: the card names 8 and counts the rest (STK-5188)


def _long(srv, p, issue: str = "WX-900") -> None:
    """Serve Work > Ships with every list of changes LONG long and each train with its own board issue (selection.yml
    `train_file`), which the made trains have none of, and RIDING requests on the next departure: the read as the ledger
    gives it, otherwise unchanged. It is read
    once here and served as it is: a route that read the stack on each of the page's reads (one a second while the stack
    reads, admin.js `readAgain`) left a read in flight when the page closed."""
    many = [f"wexby/web#{1000 + i}" for i in range(LONG)]
    d = _ships(srv)
    for t in [*d["trains"], *d["failed"], *d["preflight"]]:
        t["changes"] = many
    for t in d["trains"]:
        t["issues"] = {p["place"]: f"{issue[:-1]}{t['n']}" for p in t["places"]}
    if d["next"]:
        d["next"]["changes"] = many
        d["next"]["requests"] = [{"key": f"WX-{700 + i}", "class": "C", "repos": ["wexby/web"]} for i in range(RIDING)]
    p.route("**/api/ships", lambda route: route.fulfill(json=d))


@pytest.mark.parametrize("ships", ["Waits for ship", "A ship failed"], indirect=True)
def test_a_long_train_reads_short_each_train_links_its_issue_and_show_all_lists_the_rest(ships, browser, tmp_path):
    """The owner, 2026-11-21 (STK-4006): the Next train card listed every change in one line. With 57 changes on every
    train: the next departure counts them in one line with its ask's issue, and lists none; each train is one line with
    its count and no change, and the departure names its first 8 requests and counts the rest; opened, a train counts its changes, names its own board issue and says it holds the exact list,
    its ask and the deploy's proof, and lists its first 6 changes with "Show all 57", which lists the rest; a pinned
    failed one lists its first 6 the same way. Framed at 400 and 1280 px, light and dark, as `area-ships-long-<scenario>-...`."""
    into = _shots(tmp_path)
    wrong = {}
    sign_in(ships, "tok-bo")                                                    # Bo by name on the trains he shipped
    for width in WIDTHS:
        for scheme in SCHEMES:
            frames = _Frames(ships, browser, width, scheme, into)
            try:
                p = frames.page
                _long(ships, p)
                frames.show("area:ships")
                if ships.name == "Waits for ship":
                    assert _said(p, "[data-next-ask]").startswith(f"{LONG} changes wait on main.")
                    assert p.locator("[data-next] .chip").count() == 0
                    assert re.fullmatch(LEAVES, _said(p, "[data-next-line]")).group(3) == str(RIDING)
                    assert p.locator("[data-next] [data-request]").count() == 8
                    assert _said(p, "[data-next] [data-more]") == f"{RIDING - 8} more"
                trains = p.locator("[data-main] [data-train]")
                for i in range(trains.count()):
                    row = trains.nth(i)
                    assert COUNTS.match(" ".join(row.locator("[data-train-count]").inner_text().split()))
                    assert row.locator(".chip").count() == 0
                pinned = p.locator("[data-failed-train], [data-preflight-failed]")
                if pinned.count():
                    assert _top(p).locator("[data-rode]").count() == 1
                    assert _said(p, "[data-ships] > [data-failed-train] [data-rode], [data-ships] > [data-preflight-failed] "
                                    "[data-rode]").startswith(f"{LONG} changes ")
                    assert pinned.locator("[data-changes] .chip").count() == 6
                    assert pinned.locator("[data-show-all]").inner_text() == f"Show all {LONG}"
                for i in range(trains.count() - 1, -1, -1):
                    row = trains.nth(i)
                    n = int(re.search(r"\d+", row.locator("[data-train-n]").inner_text()).group())
                    _opened(row)
                    assert _said(row, "[data-train-changes]") == f"{LONG} changes rode it:"
                    assert row.locator("[data-train-issue] [data-issue]").inner_text() == f"WX-90{n}"
                    assert _said(row, "[data-detail]") == f"The exact list, its ask and the deploy's proof are on WX-90{n}."
                    assert row.locator("[data-changes] .chip").all_inner_texts() == [f"wexby/web#{1000 + k}" for k in range(6)]
                    if i:
                        row.locator(".orow-chev").click()
                frames.save("area-ships-long")
                found = frames.check("area:ships")
                first = trains.first
                first.locator("[data-show-all]").click()
                assert first.locator("[data-changes] .chip").count() == LONG
                assert first.locator("[data-show-all]").inner_text() == "Show less"
                found += frames.check("area:ships")
                if found:
                    wrong[f"{width}-{scheme}"] = found
            finally:
                frames.page.close()
    assert wrong == {}, wrong


# --- the trains by week (STK-5188, the Work pages' one pattern) ------------------------------------------------------------
WEEK_AT = ["2026-11-18T12:00:00+00:00", "2026-11-17T12:00:00+00:00", "2026-11-11T12:00:00+00:00"]


@pytest.mark.parametrize("ships", ["A ship failed"], indirect=True)
def test_the_trains_go_by_the_week_they_left_each_week_folds_and_a_link_opens_its_train(ships, browser):
    """The trains by the week they left, the newest week first (STK-5188): each week's heading says its name, how many
    trains it holds and how they ended. A week folded by its heading hides its trains, still says its count and stays
    folded on the next visit (the browser keeps it, kit/groups.tsx); a link to a train (`#train-<n>`) opens its week and
    the train, scrolled into view. The made trains left one week apart (one more, a week before): at 1280 px, light."""
    d = _ships(ships)
    (failed, shipped) = d["trains"]
    d["trains"] = [{**failed, "at": WEEK_AT[0]}, {**shipped, "at": WEEK_AT[1]},
                   {**shipped, "id": shipped["id"] + "-before", "n": 9, "at": WEEK_AT[2]}]
    frames = _Frames(ships, browser, 1280, "light", [])
    p = frames.page
    try:
        p.route("**/api/ships", lambda route: route.fulfill(json=d))
        frames.show("area:ships")
        weeks = p.locator("[data-main] [data-week-group]")
        assert weeks.evaluate_all("els => els.map((e) => e.dataset.weekGroup)") == ["2026-11-16", "2026-11-09"]
        heads = [" ".join(weeks.nth(i).locator(".grp-h").inner_text().split()).casefold() for i in range(2)]
        assert heads == ["16 to 22 nov 2 1 shipped, 1 failed", "9 to 15 nov 1 1 shipped"], heads    # names in capitals
        assert [weeks.nth(i).locator("[data-train]").count() for i in range(2)] == [2, 1]
        before = weeks.nth(1)
        before.locator(".grp-h").click()                                     # folded: its count still said
        assert before.locator(".grp-h").get_attribute("aria-expanded") == "false"
        assert before.locator("[data-group-body]").get_attribute("hidden") == "until-found"
        assert not before.locator("[data-train]").first.is_visible()
        assert before.locator("[data-group-count]").inner_text() == "1"
        assert frames.check("area:ships") == []
        p.evaluate("location.hash = 'train-9'")                              # a link to the train in the folded week
        p.reload()
        row = p.locator("[data-main] [data-row='train-9']")
        row.locator("[data-train-detail]").wait_for()
        assert row.get_attribute("data-open") == "true" and row.is_visible()
        assert p.locator("[data-main] [data-week-group='2026-11-09'] .grp-h").get_attribute("aria-expanded") == "true"
        p.evaluate("location.hash = ''")
        p.reload()                                                           # the next visit: kept folded
        p.locator("[data-main] [data-week-group]").first.wait_for()
        assert p.locator("[data-main] [data-week-group='2026-11-09'] .grp-h").get_attribute("aria-expanded") == "false"
        assert p.locator("[data-main] [data-week-group='2026-11-16'] .grp-h").get_attribute("aria-expanded") == "true"
    finally:
        p.close()


def test_an_opened_train_links_each_places_deploy_run_as_the_shipper_keeps_it():
    """STK-5188: an opened train links its deploy run, read as core.shipper `_proof` reads it for the train issue's last
    note: the run the Shipper kept on the place, else the deploy's own `ship` row's `url`, else none."""
    from types import SimpleNamespace
    from mandately.cli import ships as ships_cli
    rows = {"train": SimpleNamespace(data={"repos": {"a": {"run": "https://git.test/runs/1", "deploy": "ship:2"},
                                                     "b": {"deploy": "ship:2"}, "c": {}}}),
            "ship:2": SimpleNamespace(data={"url": "https://git.test/runs/2"})}
    led = SimpleNamespace(get=rows.get)
    t = ships_cli.runs({"id": "train", "places": [{"place": k} for k in "abc"]}, led)
    assert [p["run"] for p in t["places"]] == ["https://git.test/runs/1", "https://git.test/runs/2", None]
    assert ships_cli.runs({"id": "gone", "places": [{"place": "a"}]}, led)["places"][0]["run"] is None


@pytest.mark.parametrize("ships", ["A ship failed"], indirect=True)
def test_ships_words_are_switched_off_for_one_who_may_not_say_ship_naming_who_may(ships, browser):
    ships.token = "tok-cara"
    frames = _Frames(ships, browser, 1280, "light", [])
    try:
        frames.show("area:ships")
        off = frames.page.locator("[data-failed-train] [data-word=rollback] [data-may-not=ship]")
        assert off.locator("button").is_disabled()
        assert off.locator("[data-may-who]").inner_text().endswith("may say rollback, as people.yml roles.ship says.")
        assert frames.check("area:ships") == []
    finally:
        frames.page.close()


@pytest.mark.parametrize("ships", ["A ship failed", "Waits for ship"], indirect=True)
def test_a_ships_word_keeps_its_question_when_a_read_lands_under_it(ships, browser):
    """A read that landed between Roll back or ship all and its confirm drew the word idle under the click on today's
    page (STK-3915): the question stays up while the stack's push makes the screen read again (screens/held.py), and the
    confirm says the word."""
    frames = _Frames(ships, browser, 1280, "light", [])
    try:
        frames.show("area:ships")
        p = frames.page
        where = "[data-failed-train] [data-word=rollback]" if ships.name == "A ship failed" else "[data-word=ship]"
        say_under_a_read(p, p.locator(where).first, "/api/ships", ships)
        assert frames.check("area:ships") == []
    finally:
        frames.page.close()


# A time of day as the browser says it ("14:05"), the way the screens write one (ui/src/lib/words.ts `clockOf`): the
# browser's own formatting, never the page's code (the inventory's decision 1).
CLOCK = "(iso) => new Date(iso).toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' })"


# --- a train that departed and has no `ship` yet (STK-4015, the owner's look of 2026-11-22) ------------------------------
# The page over tests/test_reads.py `make_departed`: a pinned departure whose release candidates are checking on their
# boxes, passed with the ship ask open on WX-999, or failed on wexby/web while wexby/api still checks; WX-603 merged after
# the pin. Before, the screen showed only the trains a `ship` formed and the next departure, so the train read as moved
# to the next day. Once its ask is posted, the line starts with when the departure ran where the ledger keeps it, else
# with when its ask was posted, "Asked" (STK-4026). tests/test_reads.py `KEPT` checks the first case on the data alone:
# a browser case of its own pushed this lane's part 2/2 past its 12-minute limit.
@pytest.fixture
def departed(request, tmp_path, monkeypatch, multica):  # noqa: F811
    """The stack's page over the departure `make_departed` leaves after the scenario `request.param`, signed in as Ann
    unless the test signs in as another."""
    import threading
    from mandately.cli import admin
    from stack_page import ENV, _team_rules, pinned
    from test_reads import DEPARTED_YML, PINNED, SHIP_CONNECTIONS, make_departed
    work = _team_rules(tmp_path, monkeypatch, {"connections.yml": SHIP_CONNECTIONS, "ship.yml": DEPARTED_YML})
    state = tmp_path / "state"
    state.mkdir()
    led = SQLiteLedger(state / "ledger.db")
    try:
        _, last = make_departed(work, led, request.param, PINNED)
    finally:
        led.db.close()
    srv = admin.serve_team(work, state / "ui-rules", "127.0.0.1:0", {**ENV, "MULTICA_SERVER_URL": multica.url},
                           announce=lambda _: None, ledger=lambda: SQLiteLedger(state / "ledger.db"))
    srv.ledger, srv.rules, srv.name, srv.token = state / "ledger.db", work / ".mandately", request.param, "tok-ann"
    pinned(srv, last)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv
    srv.shutdown()
    srv.server_close()


DEPARTED_SEEN = {  # the first row's line in each scenario, up to its clocks, which the page says in the browser's zone
    "Candidate checking": (r"Departed (\d\d:\d\d), pinned at e1e1e1e \(wexby/api\) and d2d2d2d \(wexby/web\), 3 changes; "
                           r"its candidates are checking on mandately-7a41c09b2e and mandately-0d22e6cedf, read by "
                           r"(\d\d:\d\d); the ship ask comes when it passes\."),
    "Candidate passed": (r"Asked (\d\d:\d\d), pinned at e1e1e1e \(wexby/api\) and d2d2d2d \(wexby/web\), 3 changes\. "
                         r"Candidate passed; the ship ask is open on WX-999\."),
    "Candidate failed": (r"Departed (\d\d:\d\d), pinned at e1e1e1e \(wexby/api\) and d2d2d2d \(wexby/web\), 3 changes\. "
                         r"Its candidate failed on wexby/web: bash check\.sh, exit 1: 2 of 40 page checks failed\. It "
                         r"waits for a fix and a repin, a hold, or the next departure\."),
}


@pytest.mark.parametrize("departed", list(DEPARTED_SEEN), indirect=True)
def test_a_departed_train_is_the_first_row_with_its_pin_changes_and_candidate_at_400_and_1280_px(departed, browser,
                                                                                                tmp_path):
    """The departed train is the first card of Ships, under its line of numbers, above the next departure and the
    trains: when it departed, its pin per
    repository, how many changes and its candidate's state in one line, each repository's candidate with its box (and
    the time its result is read by) or what failed, each with ship.yml `candidate`, and its changes on demand. Once it
    passed, Ship all on WX-999, its ask's issue, enabled for Bo, who holds `ship`. Next counts only WX-603's change,
    which merged after the pin, and offers no Ship all of its own. Framed at 400 and 1280 px, light and dark, as
    `area-ships-departed-<scenario>-...`, with MAND_SHOTS_DIR set in that folder too."""
    into = _shots(tmp_path)
    wrong = {}
    sign_in(departed, "tok-bo")
    departed.token = "tok-bo"
    data = _ships(departed, "tok-bo")
    (t,) = data["departed"]
    for width in WIDTHS:
        for scheme in SCHEMES:
            frames = _Frames(departed, browser, width, scheme, into)
            try:
                frames.show("area:ships")
                p = frames.page
                first = _top(p)
                assert first.get_attribute("data-departed") == t["id"]
                assert first.get_attribute("data-departed-state") == t["state"]
                line = _said(p, "[data-departed-line]")
                got = re.fullmatch(DEPARTED_SEEN[departed.name], line)
                assert got, line
                clock = p.evaluate(CLOCK, t["at"])
                assert got.group(1) == clock
                if departed.name == "Candidate checking":
                    assert got.group(2) == p.evaluate(CLOCK, t["places"][0]["candidate"]["read_by"])
                cands = first.locator("[data-candidate]")
                assert [cands.nth(i).get_attribute("data-result") for i in range(cands.count())] == \
                    [x["candidate"]["state"] for x in t["places"]]
                assert first.locator("[data-candidate] .from").evaluate_all(RULE_OF) == ["ship.yml candidate"] * 2
                rules = set(first.locator(".from").evaluate_all(RULE_OF))
                assert {"core/shipper.py shipper.pin", "schedule.yml jobs.departure.at"} <= rules, rules
                assert first.locator(".chip").count() == 0                          # its changes wait to be asked for
                ship = first.locator("[data-word=ship] button")
                if departed.name == "Candidate passed":
                    assert ship.first.is_enabled() and "core/shipper.py shipper.told" in rules
                    assert first.locator("[data-departed-line] [data-issue]").inner_text() == "WX-999"
                else:
                    assert ship.count() == 0                                        # no ask before a pass
                if departed.name == "Candidate failed":
                    assert "sp-failed" in first.get_attribute("class")
                    assert "2 of 40 page checks failed" in first.locator("[data-candidate='wexby/web']").inner_text()
                    words = first.locator("[data-departed-words]")          # repin on its issue, the control issue
                    assert words.locator("[data-word=repin] button").first.is_enabled()
                    assert words.locator("[data-word=hold]").count() == 0
                    assert _said(p, "[data-departed-words] [data-held-out]").startswith("Hold on WX-999 is your control")
                    assert "core/commands.py repin" in first.locator("[data-rules] .from").evaluate_all(RULE_OF)   # the card's rule line
                else:
                    assert first.locator("[data-departed-words]").count() == 0
                assert re.fullmatch(LEAVES, _said(p, "[data-next-line]"))
                assert _said(p, "[data-next-ask]") == "1 change waits on main. One ask when it departs."
                assert p.locator("[data-next] [data-word=ship]").count() == 0
                frames.save("area-ships-departed")
                found = frames.check("area:ships")
                first.locator("[data-departed-changes] .adv-h").click()                # its changes: the kit's Fold
                assert p.locator("[data-departed] [data-changes] .chip").all_inner_texts() == t["changes"]
                found += frames.check("area:ships")
                if found:
                    wrong[f"{width}-{scheme}"] = found
            finally:
                frames.page.close()
    assert wrong == {}, wrong


@pytest.mark.parametrize("departed", ["Candidate failed"], indirect=True)
def test_a_departed_trains_repin_is_said_on_its_issue_kept_as_the_person_and_refused_without_the_right(departed):
    """A candidate that failed offers `repin` (STK-4494, core/commands.py `repin`), said on the train's issue: here
    the departure's own, WX-999, which is the control issue, so Hold is left out, saying why (`hold` there is the lever
    and ends no wait, core.shipper `_held_since`). Cara holds no `ship`: her `repin` is refused, naming people.yml.
    Bo's is kept on the ledger as his, shows as said on the stored screen before any re-read, and the watch's next pass
    records it as his `repin`."""
    from mandately.core import words as core_words
    before = _ships(departed, "tok-bo")
    (t,) = before["departed"]
    assert (t["on"], [w["text"] for w in t["words"]]) == ("WX-999", ["repin"])
    assert t["held_out"] == ("Hold on WX-999 is your control issue's lever and ends no wait, so this train waits for "
                             "a repin or the next departure.")
    assert (t["repin_rule"]["file"], t["repin_rule"]["key"]) == ("core/commands.py", "repin")
    status, _, refused = call(departed, "POST", "/api/word", {"issue": "WX-999", "text": "repin"},
                              headers=sign_in(departed, "tok-cara")[0])
    assert status == 403 and "people.yml" in refused["error"], refused
    h = sign_in(departed, "tok-bo")[0]
    status, _, said = call(departed, "POST", "/api/word", {"issue": "WX-999", "text": "repin"}, headers=h)
    assert status == 200 and said["word"] == "repin", said
    status, _, after = call(departed, "GET", "/api/ships", headers=h)          # read at the ask, as of the word
    assert status == 200 and after["as_of"] != before["as_of"] and after["departed"][0]["words"][0]["said_at"]
    led = SQLiteLedger(departed.ledger)
    try:
        assert [(s.actor, s.ref, s.text) for _, s in core_words.waiting(led)] == [("bo@wexby.test", "WX-999", "repin")]
    finally:
        led.db.close()
    _history_pass(departed)
    led = SQLiteLedger(departed.ledger)
    try:
        assert [(t.actor, t.verdict) for t in led.transitions("board:WX-999") if t.rule == "command.repin"] == [
            ("bo@wexby.test", "proceed")]
    finally:
        led.db.close()


def test_a_departed_trains_hold_is_offered_on_a_train_issue_that_is_not_the_control_issue():
    """With train issues of their own (selection.yml `train_file`), the train's issue is no control issue, and Hold
    ends the wait there (core.shipper `_waiting_asks`): both words are offered, said on it."""
    from mandately.core import ship_reads
    out = ship_reads._waits("WX-610", "WX-999")
    assert [(w["text"], w["issue"]) for w in out["words"]] == [("repin", "WX-610"), ("hold", "WX-610")]
    assert out["held_out"] is None


@pytest.mark.parametrize("departed", ["Candidate passed"], indirect=True)
def test_ship_all_on_a_departed_train_is_switched_off_for_one_who_may_not_say_it_and_kept_for_a_holder(departed,
                                                                                                    browser):
    """Cara holds no right: Ship all on the departed train is switched off, naming who may. Bo's `ship all` on WX-999
    is kept on the ledger as his and shows as said on the stored screen, before the watch's next pass."""
    departed.token = "tok-cara"
    frames = _Frames(departed, browser, 1280, "light", [])
    try:
        frames.show("area:ships")
        off = frames.page.locator("[data-departed] [data-word=ship] [data-may-not=ship]")
        assert off.locator("button").is_disabled()
        assert off.locator("[data-may-who]").inner_text().endswith("may say ship, as people.yml roles.ship says.")
        assert frames.check("area:ships") == []
    finally:
        frames.page.close()
    h = sign_in(departed, "tok-bo")[0]
    status, _, before = call(departed, "GET", "/api/ships", headers=h)
    assert status == 200 and not before["departed"][0]["asks"][0].get("said_at")
    status, _, said = call(departed, "POST", "/api/word", {"issue": "WX-999", "text": "ship all"}, headers=h)
    assert status == 200 and said["word"] == "ship", said
    status, _, after = call(departed, "GET", "/api/ships", headers=h)          # read at the ask, as of the word
    assert status == 200 and after["as_of"] != before["as_of"] and after["departed"][0]["asks"][0]["said_at"]


# --- each list equal to its source (STK-4502, section 2's row 2.93) ----------------------------------------------------
# Work > Ships read against the ledger's ship rows the Shipper wrote (core.shipper), in each of the board's four
# scenarios, through cli/ships.py `data` alone: no browser, as each scenario's frames are the headless check's.
@pytest.mark.parametrize("upto", ["Nothing to ship", "Waits for ship", "A ship failed", "Preflight failed"])
def test_every_train_and_place_equals_the_shippers_ship_rows_in_each_scenario(tmp_path, upto):
    """Every train row the Shipper keeps is on Ships, newest first, by its id and state (riding, stopped, failed,
    shipped: lifecycle.yml `ship.states`), a stopped one with the rule that stopped it, and each place by its state, its
    repository and its checks; a check whose result fails its step (`failed`, a live check's `not live`) fails it."""
    from mandately.cli import ships as ships_cli
    from mandately.core import reads, ship_reads
    from test_reads import PINNED, make_trains
    led = SQLiteLedger(tmp_path / "ships.db")
    pol, now = make_trains(tmp_path, led, upto, start=PINNED)
    out = ships_cli.data(pol, reads.read(led), tmp_path / ".mandately", {}, now, "WX-999")
    rows = sorted((r for r in led.rows(kind="ship") if r.data.get("via") == "train"), key=lambda r: (r.opened, r.id))
    assert [(t["id"], t["state"]) for t in out["trains"]] == [(r.id, r.state) for r in reversed(rows)]
    assert {t["state"] for t in out["trains"]} <= {"riding", "stopped", "failed", "shipped"}
    for t in out["trains"]:
        row = led.get(t["id"])
        assert t["closed"] == (row.closed.isoformat() if row.closed else None)
        assert (t["stopped_by"] is not None) <= (t["state"] == "stopped")
        assert [p["place"] for p in t["places"]] == sorted(row.data["repos"])
        for p in t["places"]:
            spot = row.data["repos"][p["place"]]
            assert (p["state"], p["repo"], p["waits"]) == (spot.get("state"), spot.get("repo") or p["place"],
                                                           bool(spot.get("waits")))
            for s in p["steps"]:
                bad = [c for c in s["checks"] if c["result"] in ship_reads.BAD]
                assert (s["result"] == "failed") == bool(bad), s


def test_a_live_check_that_finds_the_change_not_live_fails_its_step():
    """A live check's `not live` (core.shipper's live check: the deploy did not carry the change) fails the step as
    `failed` does, and `owed` and `not read` leave it waiting, as the Shipper reads them."""
    from mandately.core import ship_reads
    empty = type("Empty", (), {"get": lambda self, row_id: None})()      # a place with no deploy reads no row

    def live(result: str) -> str:
        spot = {"state": "failed", "checks": [{"check": "check: live", "result": result, "detail": "x"}]}
        return ship_reads.place("wexby/api", spot, [], empty)["steps"][2]["result"]
    assert [live(r) for r in ("not live", "failed", "owed", "not read", "passed")] == \
        ["failed", "failed", "waits", "waits", "passed"]


def _menu(srv) -> dict:
    """The menu's counts as the stack gives them (/api/counts), read with no stored screen (cli/page.py `Page.counting`)."""
    status, _, data = call(srv, "GET", "/api/counts", headers=sign_in(srv, srv.token)[0])
    assert status == 200 and data["failed"] == {}, data
    return data["counts"]


@pytest.mark.parametrize("ships", ["Nothing to ship", "Waits for ship", "A ship failed", "Preflight failed"],
                         indirect=True)
def test_the_menus_count_is_the_number_ships_draws_read_on_its_own(ships):
    """STK-4782: the count beside Ships is a small read of its own (cli/ships.py `counted`: overview `failed` and
    `ahead`, never the trains' list or the stored screen), equal to what the screen draws: its failed trains and
    preflights, its departed trains and what waits on main, one."""
    data = _ships(ships)
    drawn = len(data["failed"]) + len(data["preflight"]) + len(data["departed"]) + (1 if data["next"] else 0)
    assert _menu(ships)["area:ships"] == (drawn or None)
    assert drawn or ships.name == "Nothing to ship", ships.name


@pytest.mark.parametrize("departed", ["Candidate checking", "Candidate failed", "Candidate passed"], indirect=True)
def test_the_menus_count_holds_the_departed_train_the_screen_draws(departed):
    data = _ships(departed)
    drawn = len(data["failed"]) + len(data["preflight"]) + len(data["departed"]) + (1 if data["next"] else 0)
    assert data["departed"] and _menu(departed)["area:ships"] == drawn
