"""Work > Pull requests (ui/src/screens/pulls/, cli/pulls.py): its tests, its place in the menu and its rows of the headless
check (cli/page.py)."""
from __future__ import annotations

import datetime
import threading

import pytest

from mandately.cli import admin
from mandately.core.ledger import SQLiteLedger
from screens.held import say_under_a_read
from screens.waits import at_waits, count_of, drawn, open_row, open_rows, opened
from stack_page import OWNER, SCHEMES, WIDTHS, _Frames, _history_pass, _ids_shown, _listed, _shots, _team_rules, pinned
from test_signin import ENV, call, current, multica, sign_in  # noqa: F401 - fixtures

PLACES = {"area:pull-requests": ("Work", "Pull requests", 20)}
FRAMED = {"area:pull-requests": ("Work lists", _listed("Work lists"))}
FRAMED_AT = {"area:pull-requests": 60}


# --- Work > Pull requests (STK-3718, the canvas's AppPullRequests; UI31) -----------------------------------------------
# The screen over open changes the merge check judged itself (tests/test_reads.py `make_changes`), in each of the board's
# three scenarios: each change with its verdict, why, who clears it and its rule and file, said "as of".
@pytest.fixture
def pulls(request, tmp_path, monkeypatch, multica):  # noqa: F811
    """The stack's page over the changes `make_changes` leaves after the scenario `request.param` (all three when not
    given; a (scenario, start) pair to replay from another moment), signed in as Ann (the owner) unless the test signs
    in as another. Replayed at test_reads' `PINNED` (a Monday 00:05 UTC) and read on the page at the replay's last pass,
    ticking (`pinned`): Merges today counts from UTC midnight, which a replay on the real clock crossed from 00:00 to
    00:21 UTC (STK-3958)."""
    from test_reads import CHANGE_STEPS, PINNED, changes_rules, make_changes
    upto = getattr(request, "param", CHANGE_STEPS[-1])
    upto, start = upto if isinstance(upto, tuple) else (upto, PINNED)
    work = _team_rules(tmp_path, monkeypatch, changes_rules(upto))
    state = tmp_path / "state"
    state.mkdir()
    led = SQLiteLedger(state / "ledger.db")
    try:
        _, last = make_changes(work, led, upto, start)
    finally:
        led.db.close()
    srv = admin.serve_team(work, state / "ui-rules", "127.0.0.1:0", {**ENV, "MULTICA_SERVER_URL": multica.url},
                           announce=lambda _: None, ledger=lambda: SQLiteLedger(state / "ledger.db"))
    srv.ledger, srv.rules, srv.name, srv.token = state / "ledger.db", work / ".mandately", upto, "tok-ann"
    pinned(srv, last)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv
    srv.shutdown()
    srv.server_close()


def _pulls(srv, token="tok-ann") -> dict:
    status, _, data = current(srv, "/api/pull-requests", headers=sign_in(srv, token)[0])
    assert status == 200, data
    return data


@pytest.mark.parametrize("pulls", ["Busy", "A known red check", "Checks never started"], indirect=True)
def test_pull_requests_reads_each_board_scenario_with_the_rule_and_file_on_every_row(pulls):
    data = _pulls(pulls)
    assert data["read"] and datetime.datetime.fromisoformat(data["as_of"])
    rules = [c["rule"] for c in data["changes"]] + [k["rule"] for k in data["known_red"]] + \
        [u["rule"] for u in data["unstarted"]] + list(data["rules"].values())
    assert all(r["file"] and r["key"] for r in rules), rules
    assert all(c["says"] for c in data["changes"])
    top = {"Busy": ([], []), "A known red check": (["e2e-flaky"], []),
           "Checks never started": (["e2e-flaky"], [99])}[pulls.name]
    assert ([k["check"] for k in data["known_red"]], [u["number"] for u in data["unstarted"]]) == top
    assert {c["waits_on"] for c in data["changes"]} == {"person", "agent", "rule", None}
    assert data["counts"]["held"]["n"] == 2 and data["counts"]["asked"]["round"] == {"n": 2, "of": 2}


@pytest.mark.parametrize("pulls", ["Busy"], indirect=True)
def test_a_go_on_a_change_is_kept_as_the_person_shown_at_once_and_refused_for_one_who_may_not(pulls):
    """Cara holds no right: her `go` is refused, naming who may. Bo's `go` on WX-21 is kept on the ledger as him, shows as said on the stored list before any re-read, and the
    watch's next pass records it as his word on the issue, which the merge check counts as on the pull request."""
    from mandately.core import words as core_words
    status, _, refused = call(pulls, "POST", "/api/word", {"issue": "WX-21", "text": "go"},
                              headers=sign_in(pulls, "tok-cara")[0])
    assert status == 403 and "bo@wexby.test" in refused["error"], refused
    h = sign_in(pulls, "tok-bo")[0]
    before = _pulls(pulls, "tok-bo")
    status, _, said = call(pulls, "POST", "/api/word", {"issue": "WX-21", "text": "go"}, headers=h)
    assert status == 200 and said["word"] == "go", said
    led = SQLiteLedger(pulls.ledger)
    try:
        assert [(s.actor, s.ref, s.text) for _, s in core_words.waiting(led)] == [("bo@wexby.test", "WX-21", "go")]
    finally:
        led.db.close()
    status, _, after = call(pulls, "GET", "/api/pull-requests", headers=h)  # read at the ask, as of the word
    assert status == 200 and after["as_of"] != before["as_of"]
    given = {c["ref"]: bool((c["word"] or {}).get("said_at")) for c in after["changes"]}
    assert given["wexby/api#96"] and not given["wexby/api#95"]
    _history_pass(pulls)
    led = SQLiteLedger(pulls.ledger)
    try:
        rec = [t for t in led.transitions("board:WX-21") if t.rule == "command.go"]
        assert [(t.actor, t.verdict) for t in rec] == [("bo@wexby.test", "proceed")]
    finally:
        led.db.close()


PULLS_SEEN = {  # what each board scenario shows on top, by its element and the words it holds
    "Busy": ("[data-count=held]", "HELD FOR A WORD\n2"),
    "A known red check": ("[data-known-red=e2e-flaky]", "A required check is on the known-red list: e2e-flaky."),
    "Checks never started": ("[data-unstarted]", "Checks never started on #99 at 9999999."),
}


@pytest.mark.parametrize("pulls", list(PULLS_SEEN), indirect=True)
def test_pull_requests_draws_each_board_scenario_at_400_and_1280_px_light_and_dark(pulls, browser, tmp_path):
    """Each scenario of AppPullRequests, framed at both widths and schemes as the headless check frames a screen: what
    it shows on top, the three marks and a rule with its file on every row, the filters, its "as of", no console error
    and no sideways scroll. The frames are `area-pull-requests-<scenario>-<width>-<scheme>.png`, with MAND_SHOTS_DIR
    set in that folder too. Bo and Ann signed in, so each reads by name under Why and Clears it (STK-3829)."""
    into = _shots(tmp_path)
    wrong = {}
    sign_in(pulls, "tok-bo")
    for width in WIDTHS:
        for scheme in SCHEMES:
            frames = _Frames(pulls, browser, width, scheme, into)
            try:
                frames.show("area:pull-requests")
                p = frames.page
                open_rows(p)                                     # each row's reason, rule and word, under its line
                where, says = PULLS_SEEN[pulls.name]
                shown = p.locator(where).first.inner_text().replace("`", "")
                assert shown.upper().startswith(says.upper()), (where, shown)
                rows = p.locator("[data-main] [data-change]")
                assert rows.count() == (8 if pulls.name == "Checks never started" else 7)
                assert p.locator("[data-main] [data-change] .orow-line [data-mark]").count() == 3 * rows.count()
                assert p.locator("[data-main] [data-change] .from").count() == rows.count()
                assert p.locator("[data-change='wexby/api#96'] [data-word=go] button").first.is_enabled()
                assert _ids_shown(p, [OWNER, "bo@wexby.test", "builder@wexby.test"]) == []
                # the go was asked of Ann (`to`, STK-5443); Bo may still give it: his Go above is enabled
                assert p.locator("[data-main] [data-says]", has_text="Waits for a go from").first.inner_text() == (
                    "Waits for a go from Ann Smith.")
                # an agent by its role (STK-3905: Clears it read builder@wexby.test beside "Reviewer")
                clears = [p.locator(f"[data-change='wexby/api#{n}'] [data-clears] .who-n").all_inner_texts()
                          for n in (93, 98)]
                assert clears == [["Builder"], ["Reviewer"]]
                frames.save("area-pull-requests")
                found = frames.check("area:pull-requests")
                if found:
                    wrong[f"{width}-{scheme}"] = found
            finally:
                frames.page.close()
    assert wrong == {}, wrong


@pytest.mark.parametrize("pulls", ["Busy"], indirect=True)
def test_the_groups_show_whom_each_change_waits_on(pulls, browser):
    """The open changes in groups by whom each waits on (STK-5188: the groups took the filters' place): a person, an
    agent, a rule, and those that wait on their checks, each heading its count. The line of numbers' "wait on a person"
    opens that group and folds the others; the address's `?waits=agent` and `?waits=rule` open theirs, and `?waits=all`,
    the first of the tabs before, reads as none, every group open."""
    frames = _Frames(pulls, browser, 1280, "light", [])
    try:
        frames.show("area:pull-requests")
        p = frames.page
        assert drawn(p) == ["person", "agent", "rule", "none"]
        changes = lambda g: sorted(p.locator(f"[data-main] [data-group={g}] [data-change]").evaluate_all(  # noqa: E731
            "els => els.map((e) => e.dataset.change)"))
        p.click("[data-summary] [data-filter=person]")
        p.wait_for_function("() => new URLSearchParams(location.search).get('waits') === 'person'")
        seen = {"person": (opened(p), changes("person"))}
        for f in ("agent", "rule"):
            at_waits(p, f)
            seen[f] = (opened(p), changes(f))
        assert seen == {"person": (["person"], ["wexby/api#95", "wexby/api#96"]),
                        "agent": (["agent"], ["wexby/api#93", "wexby/api#98"]), "rule": (["rule"], ["wexby/api#91"])}
        assert count_of(p, "person") == 2 and p.locator("[data-summary] [data-filter=person]").inner_text().split()[0] == "2"
        at_waits(p, "all")
        assert opened(p) == drawn(p)
        assert sorted(p.locator("[data-main] [data-change]").evaluate_all("els => els.map((e) => e.dataset.change)")) == [
            f"wexby/api#{n}" for n in (91, 93, 94, 95, 96, 97, 98)]
        assert frames.check("area:pull-requests") == []
    finally:
        frames.page.close()


@pytest.mark.parametrize("pulls", ["Busy"], indirect=True)
def test_a_link_to_a_group_opens_it_and_a_row_opens_its_reason_rule_and_links(pulls, browser):
    """A link from before the groups (`/work/pull-requests?waits=agent`) opens its group and folds the others, each folded
    heading still saying its count; a row is one line (its pull request, issue and title, class, the three marks, since
    when and who clears it) and its chevron opens why with its rule, who clears it, the word a person may give, and the
    pull request on the forge (`pr_link`, cli/page.py `forge_link`) and the issue's page (STK-5188)."""
    assert _pulls(pulls)["pr_link"] == "https://github.com/{repo}/pull/{number}"
    frames = _Frames(pulls, browser, 1280, "light", [])
    try:
        p = frames.page
        p.goto(pulls.url.split("#")[0].rstrip("/") + "/work/pull-requests?waits=agent")
        p.locator("[data-main][data-shown='area:pull-requests'] [data-group=agent]").wait_for()
        assert opened(p) == ["agent"] and count_of(p, "person") == 2
        line = p.locator("[data-main] [data-change='wexby/api#98']")                  # waits on its Reviewer: one line
        assert line.locator(".orow-b").count() == 0 and line.locator("[data-word]").count() == 0
        assert line.locator("[data-mark]").evaluate_all("els => els.map((e) => e.dataset.mark)") == ["ci", "review", "go"]
        open_row(line)
        assert "Reviewer" in line.locator("[data-clears]").inner_text()
        row = p.locator("[data-main] [data-change='wexby/api#96']")                   # waits for Ann's go: open already
        assert row.get_attribute("data-open") == "true"
        at_waits(p, "person")
        open_row(row)
        assert row.locator("[data-says]").inner_text().startswith("Waits for a go from")
        assert row.locator(".pl-why .from").count() == 1 and row.locator("[data-word=go] button").first.is_enabled()
        assert row.locator("[data-open-pr]").get_attribute("href") == "https://github.com/wexby/api/pull/96"
        assert row.locator("[data-open-issue='WX-21']").get_attribute("href").endswith("/issues/WX-21")
        assert frames.check("area:pull-requests") == []
    finally:
        frames.page.close()


@pytest.mark.parametrize("pulls", ["Busy"], indirect=True)
def test_a_go_is_switched_off_for_one_who_may_not_say_it_naming_who_may(pulls, browser):
    pulls.token = "tok-cara"
    frames = _Frames(pulls, browser, 1280, "light", [])
    try:
        frames.show("area:pull-requests")
        assert not frames.page.locator("[data-main] [data-change][data-open]").count()   # no word of hers: every row shut
        open_rows(frames.page)
        off = frames.page.locator("[data-change='wexby/api#96'] [data-word=go] [data-may-not=go]")
        assert off.locator("button").is_disabled()
        assert off.locator("[data-may-who]").inner_text().endswith("may say go, as people.yml roles.go says.")
        owner = frames.page.locator("[data-change='wexby/api#95'] [data-word=go] [data-may-not=owner]")
        assert owner.locator("button").is_disabled()
        assert frames.check("area:pull-requests") == []
    finally:
        frames.page.close()


@pytest.mark.parametrize("pulls", ["Busy"], indirect=True)
def test_a_change_that_waits_for_your_word_starts_open_with_its_word_one_click_away(pulls, browser):
    """The page before the groups drew each change's word on its card. A row is one line now, so a change that waits for
    the signed-in person's go or widen starts open, its word under its line, and every other row stays shut."""
    words = {c["ref"] for c in _pulls(pulls)["changes"] if c.get("word") and not c["word"].get("said_at")}
    assert words
    frames = _Frames(pulls, browser, 1280, "light", [])
    try:
        frames.show("area:pull-requests")
        p = frames.page
        p.locator("[data-main] [data-change][data-open] [data-word] button").first.wait_for()
        assert sorted(p.locator("[data-main] [data-change][data-open]").evaluate_all("els => els.map((e) => e.dataset.change)")) == \
            sorted(words)
        for ref in words:
            assert p.locator(f"[data-change='{ref}'] [data-word] button").first.is_enabled()
        assert frames.check("area:pull-requests") == []
    finally:
        frames.page.close()


@pytest.mark.parametrize("pulls", ["More verdicts"], indirect=True)
def test_each_verdict_names_the_rule_that_decides_it_with_its_file(pulls):
    """Every row names the rule that decides it (UI31), read from /api/pull-requests: a credential name outside the
    issue's `keys:` names sensitive.yml `keys`, which finds it, and a held path outside its `scope:` classes.yml
    `consent_scope` (the ask's lines tell the two apart, core.gate `lines_of`); a hold names lifecycle.yml
    `hold.lifted_by`; a head the watch could not judge, core/watch.py `UNJUDGED`. The box check's verdict, which no
    made change reaches here (it needs a test box), is set on #97's row as the watch keeps it: it names core/minter.py
    `verdict_of`, which the merge check reads."""
    from mandately.core.ledger import SQLiteLedger as Led
    rule = lambda d: {c["ref"]: (c["why"], c["rule"]["file"], c["rule"]["key"]) for c in d["changes"]}   # noqa: E731
    got = rule(_pulls(pulls))
    assert {ref: got[ref] for ref in ("wexby/api#100", "wexby/api#102", "wexby/api#96", "wexby/api#101")} == {
        "wexby/api#100": ("consent", "sensitive.yml", "keys"),
        "wexby/api#102": ("consent", "classes.yml", "consent_scope"),
        "wexby/api#96": ("hold", "lifecycle.yml", "hold.lifted_by"),
        "wexby/api#101": ("unjudged", "core/watch.py", "UNJUDGED")}
    led = Led(pulls.ledger)
    try:
        row = led.get("git:wexby/api#97")
        row.data["judged"] = {**row.data["judged"], "conclusion": "failure", "why": "box"}
        led.put(row)
    finally:
        led.db.close()
    assert rule(_pulls(pulls))["wexby/api#97"] == ("box", "core/minter.py", "verdict_of")


PULLS_ROWS = {  # the board's two lines no scenario's top shows: (the row, its line, its rule)
    "passed-review": ("wexby/api#94", "The review passed it at eeeeeee. Merges when its required checks are green.",
                      "core/integrator.py integrator.merged"),
    "lands-together": ("wexby/api#91", "Lands together with WX-35: WX-35 has no change open or merged.",
                       "core/integrator.py integrator.land_with"),
}


@pytest.mark.parametrize("pulls", ["Busy"], indirect=True)
def test_a_change_the_review_passed_and_one_that_lands_together_say_their_line_and_rule(pulls, browser, tmp_path):
    """The board's #92 (the review passed it, it merges when its CI is green, with the Review passed mark) and #90
    with #91 (it lands together with another), as make_changes drives them through the watch (#94, #91): each row's
    line and rule on the page, and the merges' rule inside the Merges today tile, under its line. Each row is framed
    at 400 and 1280 px, light and dark: `area-pull-requests-<state>-busy-<width>-<scheme>.png`."""
    into = _shots(tmp_path)
    wrong = {}
    for width in WIDTHS:
        for scheme in SCHEMES:
            frames = _Frames(pulls, browser, width, scheme, into)
            try:
                frames.show("area:pull-requests")
                p = frames.page
                for state, (ref, line, rule) in PULLS_ROWS.items():
                    row = p.locator(f"[data-change='{ref}']")
                    open_row(row)
                    assert row.locator("[data-says]").inner_text() == line, state
                    assert row.locator(".pl-why [data-rule]").get_attribute("data-rule") == rule, state
                    shot = row.screenshot()
                    for folder in into:
                        (folder / f"area-pull-requests-{state}-busy-{width}-{scheme}.png").write_bytes(shot)
                # each mark its name on the line and its state in words, in its title and to a screen reader
                marks = p.locator("[data-change='wexby/api#94'] [data-mark]")
                assert marks.evaluate_all("els => els.map((e) => [e.dataset.mark, e.dataset.state, e.title, "
                                          "e.querySelector('.sr-only').textContent])") == [
                    ["ci", "wait", "CI running", "CI running"], ["review", "ok", "Review passed", "Review passed"],
                    ["go", "none", "No go needed", "No go needed"]]
                assert p.locator("[data-change='wexby/api#91'] [data-mark=ci]").get_attribute("title") == "CI green"
                tile = p.locator("[data-count=merges]")
                assert tile.locator(".mvs").inner_text() == "1 on the check alone, 1 on a go"
                assert tile.locator("[data-rule]").get_attribute("data-rule") == "core/metrics.py merged"
                assert p.locator("[data-main] .pl-sec > .row [data-rule]").count() == 0     # nothing loose under it
                found = frames.check("area:pull-requests")
                if found:
                    wrong[f"{width}-{scheme}"] = found
            finally:
                frames.page.close()
    assert wrong == {}, wrong


@pytest.mark.parametrize("pulls", [("Busy", datetime.datetime(2026, 11, 16, 0, 5, tzinfo=datetime.timezone.utc)),
                                   ("Busy", datetime.datetime(2026, 11, 16, 12, 0, tzinfo=datetime.timezone.utc))],
                         ids=["00:05 UTC", "12:00 UTC"], indirect=True)
def test_merges_today_reads_the_busy_replay_whatever_the_hour_the_run_starts(pulls):
    """Merges today counts from UTC midnight (core.open_changes `merges`): the Busy replay set by the test to start five
    minutes past that midnight, and at noon, reads its two merges in both, alone and on a go, at the page's clock, which
    is the replay's (STK-3958: main went red with "0 alone, 0 on a go" on a run in the first 21 minutes of a UTC day)."""
    data = _pulls(pulls)
    assert {k: data["counts"]["merges"][k] for k in ("alone", "on_go")} == {"alone": 1, "on_go": 1}, data["counts"]
    assert datetime.datetime.fromisoformat(data["counts"]["merges"]["since"]).date() == \
        datetime.datetime.fromisoformat(data["as_of"]).date() == pulls.keeper.clock().date()


@pytest.mark.parametrize("pulls", ["Busy"], indirect=True)
def test_a_go_on_a_change_keeps_its_question_when_a_read_lands_under_it(pulls, browser):
    """A read that landed between go and its confirm drew the word idle under the click on today's page (STK-3915): the
    question stays up while the stack's push makes the screen read again (screens/held.py), and the confirm says the
    word."""
    frames = _Frames(pulls, browser, 1280, "light", [])
    try:
        frames.show("area:pull-requests")
        p = frames.page
        open_row(p.locator("[data-change='wexby/api#96']"))
        say_under_a_read(p, p.locator("[data-change='wexby/api#96'] [data-word=go]"), "/api/pull-requests", pulls)
        assert frames.check("area:pull-requests") == []
    finally:
        frames.page.close()


# --- each merge, restack and refusal against the Integrator's records (STK-4502, section 2's rows 2.92 and 2.113) -----
def _replayed(tmp_path, upto: str):
    """The policy, the ledger and the last pass of `make_changes` up to the scenario `upto`, replayed at PINNED."""
    from test_reads import PINNED, make_changes
    led = SQLiteLedger(tmp_path / "changes.db")
    pol, now = make_changes(tmp_path, led, upto, start=PINNED)
    return pol, led, now


@pytest.mark.parametrize("upto", ["Busy", "Checks never started", "More verdicts"])
def test_the_integrators_records_are_listed_newest_first_in_the_words_they_were_recorded_with(tmp_path, upto):
    """Pull requests' records equal what the Integrator recorded on the land rows (core/integrator.py, every rule
    `integrator.*`) in the last RECORDS_DAYS days, newest first: each merge, each update to its base (Checks never
    started brings #99 up to date once) and each merge the forge refused (More verdicts: #97, signed commits), its reason
    as recorded and its rule by name; a merge says whether it merged alone or on a person's go."""
    from mandately.cli import pulls as pulls_cli
    from mandately.core import open_changes, reads
    pol, led, now = _replayed(tmp_path, upto)
    out = pulls_cli.data(pol, reads.read(led), now)["records"]
    since = now - datetime.timedelta(days=open_changes.RECORDS_DAYS)
    kept = sorted(((t.at.isoformat(), r.id.removeprefix("git:"), t.rule, t.reason) for r in led.rows(kind="land")
                   for t in led.transitions(r.id) if t.rule.startswith("integrator.") and since <= t.at <= now),
                  reverse=True)
    assert sorted(((x["at"], x["ref"], x["rule"]["key"], x["says"]) for x in out["rows"]), reverse=True) == kept
    assert [x["at"] for x in out["rows"]] == sorted((x["at"] for x in out["rows"]), reverse=True)
    assert all(x["rule"]["file"] == "core/integrator.py" for x in out["rows"])
    assert {(x["number"], x["by"]) for x in out["rows"] if x["kind"] == "merged"} == {(90, "go"), (92, "alone")}
    kinds = {x["kind"] for x in out["rows"]}
    assert ("updated" in kinds) == (upto == "Checks never started") and ("refused" in kinds) == (upto == "More verdicts")


def test_a_change_the_forge_would_not_merge_says_the_forges_reason_never_that_its_checks_run(tmp_path):
    """More verdicts: #97's merge check passed and its CI is green, and the forge refused its merge. Its row says so in
    the forge's words, as the Integrator kept them on its row (`data.judged.waits`), with selection.yml `refused`, the
    table that decides what is done then, and its CI mark says the merge was refused, never "CI running"."""
    from mandately.cli import pulls as pulls_cli
    from mandately.core import reads
    pol, led, now = _replayed(tmp_path, "More verdicts")
    c = next(c for c in pulls_cli.data(pol, reads.read(led), now)["changes"] if c["number"] == 97)
    assert (c["says"], c["rule"], c["ci_how"], c["marks"]["ci"]) == (
        "Not merged at 7777777: Base branch requires signed commits.", {"file": "selection.yml", "key": "refused"},
        "refused", "no")
    assert led.get("git:wexby/api#97").data["judged"]["waits"]["why"] == "refused"


def test_the_stewards_pass_and_its_changes_are_named_on_the_change_and_on_its_merge(tmp_path):
    """The Steward path (sensitive.yml `steward`): a change it passed at its head merges alone inside its scope, and
    Merges today and the records say it merged on the Steward's pass (core.steward `passed`, on its issue's row); a
    change of an owner's path it asked changes of says the Steward asked for changes before the owner's go."""
    from mandately.cli import pulls as pulls_cli
    from mandately.core import reads
    pol, led, now = _replayed(tmp_path, "Busy")
    for key, sha, word in (("WX-25", "2" * 40, "pass"), ("WX-24", "5" * 40, "changes")):
        row = led.get(f"board:{key}")
        row.data["steward_reviews"] = [{"sha": sha, "word": word, "named": False, "name": "Steward", "by": "steward",
                                        "at": now.isoformat(), "event": f"board:steward:{key}"}]
        led.put(row)
    out = pulls_cli.data(pol, reads.read(led), now)
    assert {k: out["counts"]["merges"][k] for k in ("alone", "on_go", "steward")} == {"alone": 1, "on_go": 1,
                                                                                       "steward": 1}
    assert next(x for x in out["records"]["rows"] if x["number"] == 92)["by"] == "steward"
    held = next(c for c in out["changes"] if c["number"] == 95)
    assert held["says"].startswith("Steward asked for changes at 5555555, so its owner's paths wait for the owner's "
                                   "go.") and held["rule"] == {"file": "sensitive.yml", "key": "steward"}, held


# --- rule proposals (STK-4495; section 2 row 2.88): a proposal Mandately opened, read where its go is given ------------
class Proposing:
    """The forge a proposal is opened on (adapters.base `Forge.propose`): it answers the ref it is given."""
    capabilities = frozenset({"propose"})

    def __init__(self, ref: str):
        self.ref = ref

    def propose(self, repo, path, text, title, body, branch):
        return {"ref": self.ref, "branch": branch, "url": None}


UNREAD = "wexby/rules.d#4"           # the proposal the watch never read as a change: a ref with a dot in it


def proposals_on(srv, at: datetime.datetime) -> None:
    """Two rule proposals opened as the watch's pass opens them (core.proposals `_open`, which records them): one whose
    pull request is the change WX-21 waits on for a go (wexby/api#96), for the merge check, and one whose pull request
    the watch never read as a change (UNREAD), for the owner's go; each with the three asks answered `go` behind it.
    Their titles say "merge" (core.proposals `_title`), as a merge rule's always does."""
    from mandately.core import proposals
    from mandately.core.ledger import Row
    led = SQLiteLedger(srv.ledger)
    try:
        asked = []
        for n, key in enumerate(("WX-650", "WX-651", "WX-652")):
            row = Row(id=f"board:{key}/asks/go{n}", kind="ask", state="answered", opened=at, updated=at, closed=at,
                      outcome="go", refs=[f"board:{key}"], data={"needs": "go", "who": [OWNER], "word": "go",
                                                                 "by": OWNER, "said_at": at.isoformat()})
            led.put(row)
            asked.append(row)
        for klass, ref, held in (("C", "wexby/api#96", False), ("D", UNREAD, True)):
            p = proposals.Proposal(f"classes.{klass}.merge", klass, "merge", "go", "go", 1, asked, "", "", "",
                                   held=held)
            assert proposals._open(p, None, Proposing(ref), "wexby/rules", at, led, None)[0] == "opened"
    finally:
        led.db.close()


@pytest.mark.parametrize("pulls", ["Busy"], indirect=True)
def test_a_rule_proposal_names_its_pull_request_with_the_answers_behind_it_and_its_go_is_given_there(pulls, browser,
                                                                                                  tmp_path):
    """The proposal whose pull request is on the list names it, with the issues answered the same way and its rule,
    and the change keeps its `go`; the one the watch has not read as a change is listed under Rule proposals; at 400
    and 1280 px, light and dark (`area-pull-requests-proposals-<width>-<scheme>.png`)."""
    proposals_on(pulls, pulls.keeper.clock())
    data = _pulls(pulls)
    joined = next(c for c in data["changes"] if c["ref"] == "wexby/api#96")
    says = "Mandately proposed it: go was answered the same way on WX-650, WX-651 and WX-652. It changes one line of " \
           ".mandately/classes.yml."
    assert (joined["proposal"]["title"], joined["proposal"]["says"], joined["proposal"]["issues"]) == (
        "Class C changes merge without a go", says, ["WX-650", "WX-651", "WX-652"])
    assert joined["proposal"]["rule"] == {"file": "core/proposals.py", "key": "forming"}
    assert joined["word"]["word"] == "go" and joined["word"]["issue"] == "WX-21"
    assert [c["ref"] for c in data["changes"] if c["proposal"]] == ["wexby/api#96"]
    assert joined["says"].startswith("Waits for a go from")         # who merges it: its own verdict's, never the line's
    assert [(p["title"], p["pull_request"], p["merges"]) for p in data["proposals"]] == [
        ("Class D changes merge without a go", UNREAD, "It merges on the owner's go.")]
    from mandately.core import open_changes              # a row recorded before it kept `held`: its reason, whole
    led = SQLiteLedger(pulls.ledger)
    try:
        for rid, says_merge in (("policy:classes.D.merge/1", "It merges on the owner's go."),
                                ("policy:classes.C.merge/1", "The merge check decides the merge.")):
            row = led.get(rid)
            assert row.data.pop("held") is (rid.endswith("D.merge/1"))
            reason = next(t.reason for t in led.transitions(rid) if t.rule == "policy.proposed")
            assert "merge without a go." in reason and reason.endswith(says_merge)     # its title says merge too
            assert open_changes._merges(row, led) == says_merge
    finally:
        led.db.close()
    into, wrong = _shots(tmp_path), {}
    for width in WIDTHS:
        for scheme in SCHEMES:
            frames = _Frames(pulls, browser, width, scheme, into)
            try:
                frames.show("area:pull-requests")
                p = frames.page
                open_row(p.locator("[data-change='wexby/api#96']"))
                line = p.locator("[data-change='wexby/api#96'] [data-proposal]")
                assert " ".join(line.inner_text().split()).startswith("Rule proposal Class C changes merge without a go")
                assert line.locator(".from").count() == 1 and "owner's go" not in line.inner_text()
                unread = p.locator(f"[data-proposals] [data-proposal-pr='{UNREAD}']")
                assert unread.locator("[data-merges]").inner_text() == "It merges on the owner's go."
                frames.save("area-pull-requests-proposals")
                found = frames.check("area:pull-requests")
                if found:
                    wrong[f"{width}-{scheme}"] = found
            finally:
                frames.page.close()
    assert wrong == {}, wrong


def _menu(srv) -> dict:
    """The menu's counts as the stack gives them (/api/counts), read with no stored screen (cli/page.py `Page.counting`)."""
    status, _, data = call(srv, "GET", "/api/counts", headers=sign_in(srv, srv.token)[0])
    assert status == 200 and data["failed"] == {}, data
    return data["counts"]


@pytest.mark.parametrize("pulls", ["Busy", "A known red check", "Checks never started"], indirect=True)
def test_the_menus_count_is_the_number_pull_requests_draws_read_on_its_own(pulls):
    """STK-4782: the count beside Pull requests is a small read of its own (cli/pulls.py `counted`: `opened` alone,
    never the Integrator's records, the proposals, a read of every request or the stored screen), equal to what the
    screen draws: the changes held for a person's word."""
    drawn = _pulls(pulls)["counts"]["held"]["n"]
    assert _menu(pulls)["area:pull-requests"] == (drawn or None)
