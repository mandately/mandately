"""Now > Overview (ui/src/screens/overview/, cli/overview.py), with its Adoption: its tests, its place in the menu and its rows
of the headless check (cli/page.py)."""
from __future__ import annotations

import datetime
import json
import re
import shutil
import threading
from datetime import timedelta

import pytest

from mandately import cli
from mandately.cli import admin
from mandately.cli import ready as ready_cli
from mandately.core import lines as core_lines
from mandately.core import policy
from mandately.core import schedule as core_schedule
from mandately.core.ledger import SQLiteLedger
from screens.held import push
from stack_page import (HISTORY_CONTROL, OWNER, SCHEMES, SPEND_CAPS, WIDTHS, _call, _Frames,  # noqa: F401 - fixtures
                        _history_pass, _listed, _say, _shots, _word, address, frame, made_weeks, menu, open_fold, repo,
                        scenario,
                        scenario_files, server, ships, snap)
from test_signin import call, current, multica, sign_in  # noqa: F401 - fixtures

PLACES = {"area:overview": ("Now", "Overview", 10, 20)}
FRAMED = {"area:overview": ("Overview", _listed("Overview"))}
FRAMED_AT = {"area:overview": 10}


# --- Overview's Adoption (STK-3397): what `mand adopt --preview` prints, on the stack's page, read-only ---------------
ADOPT_CONNECTIONS = "board:\n  kind: multica\n  workspace: wexby\n  control: WX-1\n  writes: true\n  adopt: true\n"


@pytest.fixture
def adopting(tmp_path, monkeypatch, multica):  # noqa: F811
    """The stack's page over the team of tests/test_adoption.py: its rules merged on main (Ann of the sign-in holds
    `release` too), its ledger as a watch with its writes off left it, where `mand adopt --unmerged` reads it, and the
    watch's board connection (`srv.conn`, None before the watch reached the board) under the watch's one lock."""
    from mandately.cli import local
    from mandately.core import watch
    from mandately.core.ledger import SQLiteLedger
    from test_adoption import CONTROL, T0, Board, _pack, history
    from test_signin import ENV, sh
    for k, v in {"GIT_AUTHOR_NAME": "Ann", "GIT_AUTHOR_EMAIL": "ann@wexby.test", "GIT_COMMITTER_NAME": "Ann",
                 "GIT_COMMITTER_EMAIL": "ann@wexby.test", "MANDATELY_HOME": str(tmp_path / "home")}.items():
        monkeypatch.setenv(k, v)
    origin, work = tmp_path / "rules.git", tmp_path / "rules"
    sh(tmp_path, "git", "init", "--quiet", "--bare", str(origin))
    sh(origin, "git", "symbolic-ref", "HEAD", "refs/heads/main")
    sh(tmp_path, "git", "clone", "--quiet", str(origin), str(work))
    _pack(tmp_path, 2)
    shutil.copytree(tmp_path / ".mandately-2", work / ".mandately")
    people = "owner: [ann@wexby.example, ann@wexby.test]\nroles:\n  release: [ann@wexby.example, ann@wexby.test]\n" \
             "  go: [ann@wexby.example]\n  ship: [ann@wexby.example]\nagents: [agent-claude]\n"
    (work / ".mandately" / "people.yml").write_text(people)
    (work / ".mandately" / "connections.yml").write_text(ADOPT_CONNECTIONS)
    sh(work, "git", "add", ".")
    sh(work, "git", "commit", "--quiet", "-m", "The rules")
    sh(work, "git", "push", "--quiet", "origin", "HEAD:main")
    sh(work, "git", "remote", "set-head", "origin", "main")
    path = local.private(local.state_dir(work) / "rehearsal") / "ledger.db"
    board, led = Board(), SQLiteLedger(path)
    history(board)
    watch.run_once(policy.load(work / ".mandately"), led, board, start=T0 - timedelta(hours=900),
                   now=T0 - timedelta(minutes=6), control_issue=CONTROL)
    led.db.close()
    board.writes = True
    monkeypatch.setattr(local, "connect", lambda conns, *a, **k: (board, None))     # the command's own connection
    monkeypatch.setattr(local, "git_access", lambda root, state: {})
    lock = threading.Lock()
    srv = admin.serve_team(work, tmp_path / "ui-rules", "127.0.0.1:0", {**ENV, "MULTICA_SERVER_URL": multica.url},
                           announce=lambda _: None, ledger=lambda: SQLiteLedger(path),
                           git=lambda: (None, None, lock), board=lambda: (srv.conn, None, lock))
    srv.conn, srv.fake, srv.root, srv.ledger = board, board, work, path
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv
    srv.shutdown()
    srv.server_close()


def _ledger_size(path) -> tuple:
    from mandately.core.ledger import SQLiteLedger
    led = SQLiteLedger(path)
    try:
        return len(list(led.rows())), len(list(led.transitions())), dict(led.marks(""))
    finally:
        led.db.close()


def _adopted(path, at: str = "2026-11-12T09:00:00+00:00") -> None:
    from mandately.core import adoption
    from mandately.core.ledger import SQLiteLedger
    led = SQLiteLedger(path)
    led.set_mark(adoption.MARK, at)
    led.db.close()


def test_the_page_reads_the_preview_mand_adopt_prints_and_sends_and_records_nothing(adopting, capsys):
    from test_signin import call, sign_in
    headers, _ = sign_in(adopting, "tok-ann")
    before = _ledger_size(adopting.ledger)
    status, _, got = call(adopting, "GET", "/api/adoption", headers=headers)
    assert status == 200, got
    assert cli.main(["-C", str(adopting.root), "adopt", "--unmerged", "--preview", "--json"]) == 0
    printed = json.loads(capsys.readouterr().out)
    assert {k: v for k, v in got.items() if k != "at"} == {k: v for k, v in printed.items() if k != "at"}
    assert (got["waits"], got["adopted_at"], got["control_issue"], got["shown"]) == (True, None, "WX-1", 5)
    assert got["now"]["asks"]["by_rule"]["timeout.request.in_review"] == {"count": 3,
                                                                          "issues": ["WX-22", "WX-21", "WX-20"]}
    assert "timeout.request.in_review" not in got["adopted"]["asks"]["by_rule"]
    assert adopting.fake.posted == [] and _ledger_size(adopting.ledger) == before


def test_an_adopted_team_reads_where_it_stands_and_no_pass_runs(adopting, monkeypatch):
    from mandately.core import watch
    from test_signin import call, sign_in
    headers, _ = sign_in(adopting, "tok-ann")
    adopting.conn = None                        # the watch has not reached the board: no preview yet
    status, _, got = call(adopting, "GET", "/api/adoption", headers=headers)
    assert status == 503 and got["error"].startswith("The watch has not reached your board yet")
    _adopted(adopting.ledger)
    monkeypatch.setattr(watch, "preview", lambda *a, **k: pytest.fail("an adopted team's page runs no pass"))
    status, _, got = call(adopting, "GET", "/api/adoption", headers=headers)
    assert status == 200, got
    assert (got["adopted_at"], got["waits"]) == ("2026-11-12T09:00:00+00:00", False)
    assert "now" not in got and "adopted" not in got


def test_mand_admin_on_a_laptop_has_no_adoption_preview(server):
    status, _, data = _call(server, "GET", "/api/adoption")
    assert status == 404 and "mand adopt --preview" in json.loads(data)["error"]


@pytest.mark.parametrize("width,scheme", [(1280, "light"), (390, "dark"), (1280, "dark"), (390, "light")])
def test_overview_shows_the_adoption_preview_read_only_and_says_once_adopted(adopting, browser, width, scheme, tmp_path):
    from test_signin import call, sign_in
    headers, _ = sign_in(adopting, "tok-ann")
    want = call(adopting, "GET", "/api/adoption", headers=headers)[2]
    page = browser.new_page(viewport={"width": width, "height": 900}, color_scheme=scheme)
    page.errors = []
    page.on("pageerror", lambda e: page.errors.append(str(e)))
    try:
        page.goto(adopting.url.rstrip("/") + address("area:overview"))     # its address in the app (decision 1)
        page.fill("#mand-token", "tok-ann")
        page.click("button[type=submit]")
        page.on("console", lambda m: m.type == "error" and page.errors.append(m.text))
        ov = page.locator("[data-overview]")
        ov.locator("[data-tab=adoption]").wait_for()
        assert ov.locator("[data-adoption]").count() == 0           # its tab not chosen, so Overview runs no pass
        ov_tab(ov, "adoption")
        fold = ov.locator("[data-panel=adoption]")
        fold.locator("[data-adoption-pass=adopted]").wait_for()
        assert fold.locator("[data-adoption-standing]").inner_text() == (
            "Not adopted yet. Your connections.yml sets board.adopt, so the board's writes stay off until a person "
            "who holds release says adopt on WX-1.")
        kinds = ["asks", "holds", "lifts", "closes", "runs_ended", "dispatches", "merges", "ships"]
        for key in ("now", "adopted"):
            p = fold.locator(f"[data-adoption-pass={key}]")
            rows = p.locator("[data-adoption-kind]")
            assert rows.evaluate_all("els => els.map((e) => e.dataset.adoptionKind)") == kinds
            assert rows.evaluate_all("els => els.map((e) => Number(e.dataset.n))") == \
                [want[key]["asks"]["total"], *(want[key][k] for k in kinds[1:])]
            assert p.locator("[data-adoption-rule]").evaluate_all("els => els.map((e) => e.dataset.adoptionRule)") == \
                list(want[key]["asks"]["by_rule"])
        now = fold.locator("[data-adoption-pass=now]")
        assert now.locator("[data-adoption-rule='timeout.request.in_review']").inner_text() == \
            "timeout.request.in_review: 3 (WX-22, WX-21, WX-20)"
        assert fold.locator("button").all_inner_texts() == ["Read again"]   # no `adopt` here
        assert "null" not in fold.inner_text() and "undefined" not in fold.inner_text()
        assert page.evaluate("document.documentElement.scrollWidth") <= width
        snap(page, tmp_path / f"adoption-{width}-{scheme}.png", full_page=True)

        _adopted(adopting.ledger)                                    # adopted: it says so, and shows no preview
        page.reload()
        fold.locator("[data-adoption-standing]").wait_for()
        assert fold.locator("[data-adoption-standing]").inner_text().startswith("Adopted on 12 November 2026")
        assert fold.locator("[data-adoption-pass]").count() == 0
        snap(page, tmp_path / f"adopted-{width}-{scheme}.png", full_page=True)
        assert adopting.fake.posted == [] and page.errors == []
    finally:
        page.close()


# --- Now > Overview (STK-3713, the canvas's AppOverview; UI2, UI5, UI12) ------------------------------------------------
# The board's seven scenarios, six over the headless check's made weeks (`scenario`) and A ship failed over the trains
# the Shipper drove (`ships`): the headline each draws, every row naming its rule and file, said "as of".
OVERVIEW_SEEN = {  # the board's scenario -> (the headless check's scenario, the headline, its words)
    "Rules on, something off": ("Rules on", "off", r"(1 thing is|[\d,]+ things are) off"),
    "Nothing needs you": ("Nothing needs you", "clear", r"Nothing needs you"),
    "Watch week": ("Watch week", "watch", r"Watching: day 1 of 7"),
    "First run": ("First run", "first", r"Your first week has started"),
    "Hold stands": ("Hold stands", "hold", r"Hold: agents get no new work"),
    "Read only": ("No right", "off", r"(1 thing is|[\d,]+ things are) off"),
}


def ov_tab(ov, tab: str) -> None:
    """One of Overview's tabs (STK-5114), chosen by its `data-tab`, and its panel drawn with its reads in, as `open_view`
    waits for a view's: a tab's part reads on its own, and under load it is still reading when the panel draws."""
    ov.locator(f"[data-tab={tab}]").click()
    panel = ov.locator(f"[data-panel={tab}]")
    panel.wait_for()
    panel.locator("[data-skeleton]").first.wait_for(state="detached")
    panel.locator("[aria-busy=true]").first.wait_for(state="detached")


def ov_control(ov, key: str):
    """A control on Overview's Controls tab, its row opened to its words; one open already stays open."""
    row = ov.locator(f"[data-control='{key}']")
    head = row.locator(".adv-h").first
    if head.get_attribute("aria-expanded") != "true":
        head.click()
    return row


def _overview(srv, token="tok-ann") -> dict:
    """Overview's reads as one: its own and each section's (STK-5472), What is off once built behind the page."""
    h, out = sign_in(srv, token)[0], {}
    for route in ("/api/overview-off", "/api/overview-numbers", "/api/overview-sits", "/api/overview-controls",
                  "/api/overview"):
        status, _, data = current(srv, route, headers=h)
        assert status == 200 and data["as_of"], data
        out.update(data)
    return out


def _overview_rules(d: dict) -> list[dict]:
    """Every rule the read names: each finding's, word's, number's, state's and control's, and the watch week's."""
    return [*(r["rule"] for r in d["off"]["rows"]), *(w["rule"] for w in d["words"]),
            *(n["rule"] for n in d["numbers"]), *(s["rule"] for s in d["path"] + (d["builds"] or [])),
            *(c["rule"] for c in d["levers"]["rows"]), *([d["asked"]["rule"]] if d["asked"] else [])]


def test_every_finding_kind_has_its_line_and_one_action_on_overview():
    """Guard 5.6: every kind core.health finds has its line in core/lines.py `health_line` and the one action that
    clears it in Overview's one table (core/overview_reads.py `ACTIONS`), and each action goes somewhere the page
    has."""
    import inspect
    from mandately.core import health, overview_reads
    assert set(overview_reads.ACTIONS) == set(health.KINDS)
    lines = inspect.getsource(core_lines)               # a kind health_line does not name falls through to isolation's
    assert [k for k in health.KINDS if f'"{k}"' not in lines and k != "isolation"] == []
    for kind, (how, where, label) in overview_reads.ACTIONS.items():  # never Grafana or Hatchet: a screen holds each
        assert how in ("issue", "view", "job", "here", "word") and label, kind
        if how == "view":
            assert where.split("?", 1)[0] in menu(), (kind, where)     # a loop's own page: `job` (guard 5.6 `_lands`)
        if how == "job":
            assert where in ("", "watch") and "area:loops" in menu(), (kind, where)
        if how == "word":
            assert (kind, where) == ("control_hold", "release")


NOW = datetime.datetime(2026, 11, 19, 12, tzinfo=datetime.timezone.utc)


def _found(now: datetime.datetime) -> list:
    """A finding of each kind whose action moved into the app (STK-4493), shaped as core.health makes it."""
    from mandately.core.health import Finding
    at = now.isoformat()
    said = {"kind": "job.said", "text": "The scan read 3 folders.", "count": 1, "last": at}
    return [Finding("watch", 1, at=now - timedelta(minutes=40), data={"after_minutes": 15}),
            Finding("failing_passes", 3, at=now, data={"why": "the board gave no answer", "last": at, "trace": "",
                                                       "within_min": 30}),
            Finding("slow_pass", 1, at=now - timedelta(minutes=20), data={"seconds": 140, "every": 60, "steps": []}),
            Finding("failed_jobs", 1, ["digest"], now, {"jobs": [{"job": "digest", "failed": True, "due": at,
                                                                  "exit": 1}]}),
            Finding("said", 1, ["a1"], now, {"said": [{**said, "job": "leaks"}]}),
            Finding("over_cap", 1, ["spend:models"], data={"budgets": [{"budget": "models", "mtd": 412.0,
                                                                         "cap": 400.0, "currency": "EUR"}]}),
            Finding("main", 1, ["main:wexby/api"], now, {"red": [{"row": "main:wexby/api", "repo": "wexby/api",
                                                                  "check": "test", "end": "", "since": at,
                                                                  "told": None}], "flaky": []}),
            Finding("steward_canary", 1, ["canary:1"], now, {"result": "FAIL", "issue": "WX-40", "agent": "Steward",
                                                             "timeout_min": 30})]


def test_each_moved_finding_opens_the_screen_of_the_app_that_holds_its_row(tmp_path, monkeypatch):
    """STK-4493: a silent, failing or slow watch opens the watch's job on Flows > Loops, a failed job or one that said
    something its own job there, a budget past its cap Spend, a main branch not green Work > Pull requests, and the
    Steward's canary the Steward on Flows > Pull requests, at its canary's setting. None links out to Grafana or
    Hatchet, and each line is the one `mand health` prints."""
    from mandately.cli import flowrules, overview
    from mandately.core import health
    now = NOW
    found = _found(now)
    listed = overview.loop_jobs(policy.DEFAULT_PACK)            # the default pack's schedule, as Loops lists it
    assert {"watch", "digest", "leaks"} <= listed
    rows = _off(tmp_path, monkeypatch, found, listed)
    assert {r["kind"]: (r["how"], r["where"], r["label"]) for r in rows} == {
        "watch": ("view", "area:loops:schedule:watch", "Loops"),
        "failing_passes": ("view", "area:loops:schedule:watch", "Loops"),
        "slow_pass": ("view", "area:loops:schedule:watch", "Loops"),
        "failed_jobs": ("view", "area:loops:schedule:digest", "Loops"),
        "said": ("view", "area:loops:schedule:leaks", "Loops"),
        "over_cap": ("view", "area:spend", "Spend"),
        "main": ("view", "area:pull-requests", "Pull requests"),
        "steward_canary": ("view", "area:flows-pull-requests?setting=sensitive.yml steward.canary.issue", "Steward")}
    assert ("steward", "canary", "issue") in flowrules.HOLDS          # the setting Flows > Pull requests draws
    assert {r["kind"]: (r["line"], r["items"]) for r in rows} == {      # each its own card, what broke first
        f.kind: core_lines.health_split(f, now, overview.HOURS) for f in found}
    assert [r["kind"] for r in rows][-1] == "said" and all(r["cls"] == "bad" for r in rows[:-1])
    assert all(r["rule"] == {"file": "core/health.py", "key": f"health.{r['kind']}"} for r in rows)


def _off(tmp_path, monkeypatch, found: list, listed, now: datetime.datetime = NOW) -> list[dict]:
    """What is off's rows for `found` at `now`, with Loops listing the jobs `listed`."""
    from mandately.cli import overview
    from mandately.core import health
    monkeypatch.setattr(health, "check", lambda *a, **k: found)
    led = SQLiteLedger(tmp_path / "ledger.db")
    try:
        return overview.off(policy.load(policy.DEFAULT_PACK), led, now, None, listed=listed)["rows"]
    finally:
        led.db.close()


def test_a_job_the_schedule_lacks_opens_loops_never_a_page_it_has_not(tmp_path, monkeypatch):
    """The Conductor's review of STK-4493: a job's page opens only where Flows > Loops lists the job, else Loops
    itself, never "No such loop in your rules": a watch on a schedule without its `watch` job, a job known from its
    past runs alone (`jobs` None) and a `mand notice --job` name no job has, or no name at all."""
    from mandately.core.health import Finding
    now = NOW
    at = now.isoformat()
    said = {"kind": "job.said", "text": "Hello.", "count": 1, "last": at}
    found = [f for f in _found(now) if f.kind in ("watch", "failing_passes", "slow_pass")] + [
        Finding("failed_jobs", 2, ["old-job", "digest"], now, {"jobs": [
            {"job": "old-job", "failed": True, "due": at, "exit": 1},
            {"job": "digest", "failed": True, "due": at, "exit": 1}]}),
        Finding("said", 2, ["a1", "a2"], now, {"said": [{**said, "job": "my-script"}, {**said, "job": ""}]})]
    rows = _off(tmp_path, monkeypatch, found, {"report"})       # a team's schedule.yml with one job of its own
    assert {r["kind"]: (r["how"], r["where"]) for r in rows} == {
        k: ("view", "area:loops") for k in ("watch", "failing_passes", "slow_pass", "failed_jobs", "said")}
    rows = _off(tmp_path, monkeypatch, found[3:], {"digest"})   # the first job it lists, past one it does not
    assert [r["where"] for r in rows] == ["area:loops:schedule:digest", "area:loops"]
    assert _off(tmp_path, monkeypatch, found[:1], ())[0]["where"] == "area:loops"     # a schedule with a mistake


def test_loops_lists_the_stacks_own_jobs_that_health_leaves_out(tmp_path):
    """`loop_jobs` is Loops' list (cli/loops.py `_jobs`), the watch included, not the jobs health watches for runs
    (core.schedule `watched`), which leave the stack's own out."""
    from mandately.cli import loops, overview
    assert "watch" in overview.loop_jobs(tmp_path)
    assert "watch" not in {j.name for j in core_schedule.jobs_watched(tmp_path)}
    assert overview.loop_jobs(tmp_path) == {j.name for j in loops._jobs(tmp_path)[0]}
    (tmp_path / "schedule.yml").write_text("jobs: [")
    assert overview.loop_jobs(tmp_path) == frozenset()


# --- the watch's last pass on the bar (STK-4493, from STK-4492's record) -------------------------------------------
def test_the_bars_last_pass_says_each_of_its_states():
    """The pass as the bar says it, from its record (core.passes `pass:last`): not read yet, its time alone (a record
    from before the counts), what it read, recorded, refused and removed, a credential removed by kind and field with
    Rotate it, and a chain that does not hold. Never a value."""
    from mandately.cli import overview
    at = "2026-11-19T11:58:00+00:00"
    rule = {"file": "core/passes.py", "key": "pass:last"}
    assert overview.last_pass(None) == {"state": "none", "at": None, "says": "Not read yet.", "rule": rule}
    assert overview.last_pass({"at": at, "seconds": 1.2}) == {"state": "timed", "at": at, "says": None, "rule": rule}
    kept = {"at": at, "read": 1204, "recorded": 37, "transitions": 37, "rows": 12, "refused": 1, "redactions": 0,
            "redacted": [], "chain": {"holds": True, "checked": 38}}
    read = overview.last_pass(kept)
    assert (read["state"], read["at"], read["says"]) == (
        "read", at, "Read 1,204 events, recorded 37 new, refused 1 unit of work and removed 0 credentials.")
    assert (read["read"], read["recorded"], read["refused"], read["removed"]) == (1204, 37, 1, 0)
    one = overview.last_pass({**kept, "refused": 0, "redactions": 1, "redacted": [["github_token", "body", 1]]})
    assert (one["state"], one["says"]) == ("removed", "Read 1,204 events, recorded 37 new, refused 0 units of work "
                                                      "and removed 1 credential before recording it: github_token in "
                                                      "body. Rotate it.")
    many = overview.last_pass({**kept, "redactions": 6, "redacted": [["aws_key", "title", 1], ["github_token", "body", 2],
                                                                     ["slack_token", "body", 1], ["jwt", "body", 2]]})
    assert many["says"].endswith("removed 6 credentials before recording them: aws_key in title, github_token in body "
                                 "(2), slack_token in body and 2 more. Rotate each one."), many["says"]
    from mandately.cli import watch_lines                 # the credentials in `mand watch`'s own words
    assert many["says"].endswith(watch_lines.removed({"redactions": 6, "redacted": [
        ["aws_key", "title", 1], ["github_token", "body", 2], ["slack_token", "body", 1], ["jwt", "body", 2]]}))
    assert watch_lines.removed({"redactions": 0}) == ""
    broke = overview.last_pass({**kept, "chain": {"holds": False, "broke": 9, "why": "the chain breaks at seq 9"}})
    assert broke["state"] == "broke"
    assert broke["says"].endswith("The ledger's chain does not hold (the chain breaks at seq 9).")


@pytest.mark.parametrize("scenario", ["Rules on"], indirect=True)
def test_the_bar_reads_the_watchs_last_pass_as_its_record_keeps_it(scenario):
    """/api/watch and Overview's `watch` carry the pass the watch's last pass kept (core.reads `readings`), so every
    screen's bar says the same numbers as the record."""
    from mandately.core import reads
    h = sign_in(scenario, "tok-ann")[0]
    _record_a_pass(scenario, h)
    bar = call(scenario, "GET", "/api/watch", headers=h)[2]["pass"]
    led = SQLiteLedger(scenario.ledger)
    try:
        kept = reads.readings(led)["pass"]
    finally:
        led.db.close()
    assert bar["state"] == "read" and bar["at"] == kept["at"], bar
    assert (bar["read"], bar["recorded"], bar["refused"], bar["removed"]) == (
        kept["read"], kept["recorded"], kept["refused"], kept["redactions"])
    assert _overview(scenario)["watch"]["pass"] == bar


def _record_a_pass(srv, h: dict) -> None:
    """The watch's pass after the page first read the ledger: the read tables' first build drops what was kept aside
    before it (core.reads `Keeper._rebuild`), the pass record of a made week's pass with it, as on a new stack."""
    call(srv, "GET", "/api/overview", headers=h)
    srv.keeper.settle()
    _history_pass(srv)


def test_the_bar_says_not_read_yet_before_the_watchs_first_pass(frame):
    h, _ = sign_in(frame, "tok-ann")
    assert call(frame, "GET", "/api/watch", headers=h)[2]["pass"] == {
        "state": "none", "at": None, "says": "Not read yet.", "rule": {"file": "core/passes.py", "key": "pass:last"}}


@pytest.mark.parametrize("scenario", ["Rules on"], indirect=True)
def test_the_bar_shows_the_watchs_last_pass_at_400_and_1280_px_light_and_dark(scenario, browser, tmp_path):
    """The state pill opens on the watch's last pass, its time and what it read, recorded, refused and removed, with
    its rule, on every screen's bar; framed on Overview as `area-overview-pass-<scenario>-<width>-<scheme>.png`."""
    _record_a_pass(scenario, sign_in(scenario, "tok-ann")[0])
    into, wrong = _shots(tmp_path), {}
    for width in WIDTHS:
        for scheme in SCHEMES:
            frames = _Frames(scenario, browser, width, scheme, into)
            try:
                frames.show("area:overview")
                p = frames.page
                p.locator("[data-watch-open]").click()
                line = p.locator("[data-watch-says] [data-watch-pass]")
                line.wait_for()
                assert line.get_attribute("data-state") == "read"
                assert re.search(r"Read [\d,]+ events?, recorded [\d,]+ new, refused [\d,]+ units? of work and removed "
                                 r"[\d,]+ credentials?\.", line.inner_text()), line.inner_text()
                assert line.locator("[data-rule='core/passes.py pass:last']").count() == 1
                frames.save("area-overview-pass")
                found = frames.check("area:overview")
                if found:
                    wrong[f"{width}-{scheme}"] = found
            finally:
                frames.page.close()
    assert wrong == {}, wrong


@pytest.mark.parametrize("scenario", ["Busy", "A connection down"], indirect=True)
def test_a_finding_whose_row_a_screen_holds_opens_that_screen(scenario, browser, tmp_path):
    """Busy's budget past its cap opens Reports > Spend; a silent watch opens the watch's job on Flows > Loops. The
    headless check frames Overview at the other widths and schemes."""
    kind, path, shown = {"Busy": ("over_cap", "/reports/spend", "area:spend"),
                         "A connection down": ("watch", "/flows/loops/schedule%3Awatch", "area:loops:schedule:watch")}[
        scenario.name]
    frames = _Frames(scenario, browser, 1280, "light", _shots(tmp_path))
    try:
        frames.show("area:overview")
        p = frames.page
        p.locator(f"[data-overview] [data-off={kind}] .in-acts button").click()
        p.wait_for_url(re.compile(re.escape(path) + r"(#.*)?$"))
        p.wait_for_selector(f"[data-main][data-shown='{shown}'] .studio h1")
        frames.save(f"area-overview-{kind}")
    finally:
        frames.page.close()


@pytest.mark.parametrize("scenario", ["Rules on", "Busy"], indirect=True)
def test_mand_healths_lines_equal_overviews_rows_on_the_made_week(scenario):
    """Parity (STK-4493): what `mand health` prints for the made week (cli/dashboards.py `health_data`, over the same
    schedule and roles, at the time Overview read it) is Overview's What is off, kind for kind and line for line: a
    finding that names several units with its list in the row's items. Each kind is a card of its own or joined to the
    more urgent card that names its subjects (STK-5114), with its line and items as they are."""
    from mandately.cli import dashboards, overview, page as page_cli
    d = _overview(scenario)
    at = datetime.datetime.fromisoformat(d["at"])
    led = SQLiteLedger(scenario.ledger)
    try:
        said = dashboards.health_data(policy.load(scenario.rules), led, at, overview.HOURS,
                                      core_schedule.jobs_watched(scenario.rules), page_cli.register(scenario.rules))
    finally:
        led.db.close()
    rows = d["off"]["rows"]
    assert rows, "the made week has nothing off: parity needs a finding"
    parts: dict[str, list[dict]] = {}
    for r in rows:
        for one in (r, *r["joined"]):
            parts.setdefault(one["kind"], []).append(one)
    assert sorted(f["kind"] for f in said["findings"]) == sorted(parts)
    for f in said["findings"]:
        got, line = parts[f["kind"]], f["line"]
        if len(got) == 1:                               # the kind on one card or one join: its line as mand says it
            r = got[0]
            if r["items"]:                              # its list, said in the row's items
                listed, line = _cut(line, r["items"][0])
                assert all(i in listed for i in r["items"][:5]), (f["kind"], listed, r["items"])
            assert line == r["line"], f["kind"]
            continue
        # cut by subject (core.overview_reads `joined`): each part says the same line over its own units, and the parts
        # together are mand's count and list
        bare, n = _count(_cut(line, None)[1])
        each = [(r["items"], r["line"]) if r["items"] else ([_cut(r["line"], None)[0]], _cut(r["line"], None)[1])
                for r in got]                           # a part of one unit says it in its line, in brackets
        assert {_count(rest)[0] for _, rest in each} == {bare} and sum(_count(rest)[1] for _, rest in each) == n, \
            f["kind"]
        shown = [i for items, _ in each for i in items if i in line]     # mand says the first few, then how many more
        more = re.search(r" and (\d+) more\)", line)
        assert len(shown) + (int(more.group(1)) if more else 0) == n, (f["kind"], line, each)


def _cut(line: str, first: str | None) -> tuple[str, str]:
    """A health line's list in brackets (the one that opens with `first`, else the first), and the line without it."""
    start = line.index(f" ({first}") if first else line.index(" (")
    depth, end = 0, start + 1
    for end in range(start + 1, len(line)):
        depth += {"(": 1, ")": -1}.get(line[end], 0)
        if depth == 0:
            break
    return line[start + 2:end], line[:start] + line[end + 1:]


def _count(line: str) -> tuple[str, int]:
    """A health line with its count as N, and the count."""
    m = re.search(r": (\d+)", line)
    return line[:m.start()] + ": N" + line[m.end():], int(m.group(1))


@pytest.mark.parametrize("scenario", [s for s, _, _ in OVERVIEW_SEEN.values()], indirect=True)
def test_overview_reads_each_board_scenario_with_its_headline_and_a_rule_on_every_row(scenario):
    board = next(b for b, (s, _, _) in OVERVIEW_SEEN.items() if s == scenario.name)
    _, key, title = OVERVIEW_SEEN[board]
    d = _overview(scenario, "tok-cara" if board == "Read only" else "tok-ann")
    assert datetime.datetime.fromisoformat(d["as_of"])
    if board == "Rules on, something off" and not d["off"]["rows"]:
        pytest.fail("the made week has nothing off: the board's first scenario needs one")
    assert (d["headline"]["key"], re.fullmatch(title, d["headline"]["title"]) is not None) == (key, True), d["headline"]
    assert all(r["file"] and r["key"] for r in _overview_rules(d)), _overview_rules(d)
    assert len(d["numbers"]) == 3 and [n["rule"]["key"] for n in d["numbers"]] == [
        "release_to_done_median_h", "cost_per_merged_change", "oversight_hours_per_merged"]
    if board in ("Watch week", "First run"):        # what the rules would have asked, since the week began
        assert d["asked"]["of"] >= d["asked"]["asks"] >= d["asked"]["agreed"] >= 0
        if board == "Watch week":
            assert d["asked"]["rows"][0]["line"].endswith("would have waited for a person this week.")
    else:
        assert d["asked"] is None
    if board == "Hold stands":
        hold = next(r for r in d["off"]["rows"] if r["kind"] == "control_hold")
        assert (hold["how"], hold["where"], hold["label"]) == ("word", "release", "Release")
        assert d["headline"]["by"] and d["headline"]["at"]
    found = next((r for r in d["off"]["rows"] if r["kind"] == "late"), None)
    assert (sum(s["late"] for s in d["path"] + (d["builds"] or [])) > 0) == (found is not None)   # marked where it sits


@pytest.mark.parametrize("ships", ["A ship failed"], indirect=True)
def test_a_ship_failed_heads_overview_and_its_word_is_kept_as_the_person_shown_at_once(ships):
    """A ship failed: the headline says it, the card leads what is off with its ask's own replies. Cara's rollback is
    refused naming who may; Ann's is kept on the ledger as her, shows as said on the stored screen before any re-read,
    and the watch's next pass records it as her word."""
    from mandately.core import words as core_words
    d = _overview(ships)
    assert (d["headline"]["key"], d["headline"]["title"]) == ("failed", "A ship failed")
    assert d["headline"]["sub"].endswith("Nothing changes until you choose.")
    (card,) = d["failed"]
    assert [w["text"] for w in card["words"]][:2] == ["rollback", "rollforward"]
    h_cara = sign_in(ships, "tok-cara")[0]
    status, _, refused = call(ships, "POST", "/api/word", {"issue": card["issue"], "text": "rollback"}, headers=h_cara)
    assert status == 403 and "people.yml" in refused["error"], refused
    h = sign_in(ships, "tok-ann")[0]
    status, _, said = call(ships, "POST", "/api/word", {"issue": card["issue"], "text": "rollback"}, headers=h)
    assert status == 200, said
    status, _, after = current(ships, "/api/overview-off", headers=h)     # read again behind it, as of the word
    assert status == 200 and after["as_of"] != d["as_of"]
    assert {w["text"]: bool(w.get("said_at")) for w in after["failed"][0]["words"]}["rollback"] is True
    led = SQLiteLedger(ships.ledger)
    try:
        assert [(s.actor, s.text) for _, s in core_words.waiting(led)] == [(OWNER, "rollback")]
    finally:
        led.db.close()
    _history_pass(ships)
    led = SQLiteLedger(ships.ledger)
    try:
        assert [(t.actor, t.verdict) for t in led.transitions() if t.rule == "command.rollback"] == [(OWNER, "proceed")]
    finally:
        led.db.close()


@pytest.mark.parametrize("scenario", ["Hold stands"], indirect=True)
def test_release_from_overviews_hold_row_is_kept_as_the_person_and_lifts_the_hold_on_the_next_pass(scenario):
    from mandately.core import control
    d = _overview(scenario)
    hold = next(r for r in d["off"]["rows"] if r["kind"] == "control_hold")
    h_cara = sign_in(scenario, "tok-cara")[0]
    assert call(scenario, "POST", "/api/word", {"issue": HISTORY_CONTROL, "text": hold["where"]},
                headers=h_cara)[0] == 403
    _word(scenario, sign_in(scenario, "tok-bo")[0], hold["where"])          # Bo holds release
    led = SQLiteLedger(scenario.ledger)
    try:
        assert control.levers(HISTORY_CONTROL, led).held is None
        assert [t.actor for t in led.transitions() if t.rule.startswith("command.release")][-1] == "bo@wexby.test"
    finally:
        led.db.close()


# --- the control issue's values as controls (STK-4494): split, autorelease and pot ----------------------------------------
def _own_selection() -> str:
    """A selection.yml with admission tables of the team's own, a `wip` and a `split`: core.control `_value` takes
    `split` and `autorelease` only beside one (policy.selection), and the default pack's is Mandately's own alone."""
    import yaml
    from mandately.core import selection
    tables = {t: [{"when": [], "then": spec["verdicts"][-1 if t == "expedite_ask" else 0], "why": "not read here"}]
              for t, spec in selection.TABLES.items()}
    return yaml.safe_dump({**tables, "order": {n: list(k) for n, k in selection.ORDER_KEYS.items()},
                           "params": {"wip": 4, "split": "50/50"}}, sort_keys=False)


VALUES = {"selection.yml": _own_selection()}
PRICED = {**VALUES, "prices.yml": (policy.DEFAULT_PACK / "prices.yml").read_text() + SPEND_CAPS}   # No right's too


def _control(d: dict, key: str) -> dict:
    return next(r for r in d["levers"]["rows"] if r["key"] == key)


@pytest.mark.parametrize("scenario_files", [VALUES])
@pytest.mark.parametrize("scenario", ["Rules on"], indirect=True)
def test_split_autorelease_and_pot_are_controls_each_naming_its_rule_and_the_file_it_stands_in_for(scenario):
    """Overview's Controls give `split`, `autorelease` and `pot <budget>` (core/control.py), each with its value, its
    rule and the file whose value it stands in for: selection.yml `params.split` and `params.autorelease`, prices.yml
    `caps.<budget>`. Cara holds no `release`: each word is refused, naming people.yml. Bo's are kept as his, and the
    watch's next pass records each as his `control.<lever>`, so the controls then say what he set and offer the word
    alone, back to the file."""
    d = _overview(scenario)
    split, auto, pot = (_control(d, k) for k in ("split", "autorelease", "pot:agents"))
    assert [(c["rule"]["key"], c["from"]["file"], c["from"]["key"]) for c in (split, auto, pot)] == [
        ("control.split", "selection.yml", "params.split"), ("control.autorelease", "selection.yml", "params.autorelease"),
        ("control.pot", "prices.yml", "caps.agents")]
    assert split["value"] == "50/50 (product/harness), as selection.yml says" and split["words"] == []
    assert "split 60/40" in [lv["word"] for lv in split["levels"]]
    assert [lv["word"] for lv in auto["levels"]] == ["autorelease off", "autorelease D/E"]
    assert pot["value"] == "120 USD a month and 4 USD a task, as prices.yml says"
    typed = pot["words"][0]["typed"]
    assert re.fullmatch(typed["pattern"], "100/4") and not re.fullmatch(typed["pattern"], "100")
    assert typed["text"].format("100/4") == "pot agents 100/4"
    h_cara = sign_in(scenario, "tok-cara")[0]
    for text in ("split 60/40", "autorelease off", "pot agents 100/4"):
        status, _, refused = call(scenario, "POST", "/api/word", {"issue": HISTORY_CONTROL, "text": text}, headers=h_cara)
        assert status == 403 and "people.yml" in refused["error"], refused
    h = sign_in(scenario, "tok-bo")[0]
    for text in ("split 60/40", "autorelease off", "pot agents 100/4"):
        _word(scenario, h, text)
    led = SQLiteLedger(scenario.ledger)
    try:
        said = [(t.rule, t.actor, t.verdict) for t in led.transitions(f"board:{HISTORY_CONTROL}")
                if t.rule in ("control.split", "control.autorelease", "control.pot")]
    finally:
        led.db.close()
    assert said == [(r, "bo@wexby.test", "proceed") for r in ("control.split", "control.autorelease", "control.pot")]
    d = _overview(scenario)
    split, auto, pot = (_control(d, k) for k in ("split", "autorelease", "pot:agents"))
    assert re.fullmatch(r"60/40 \(product/harness\), by .+ on \d+ \w+; selection\.yml says 50/50", split["value"])
    assert re.fullmatch(r"off, by .+; selection\.yml sets none", auto["value"])
    assert re.fullmatch(r"100 USD a month and 4 USD a task, by .+; prices\.yml says 120 USD a month and 4 USD a task",
                        pot["value"])
    assert [w["word"] for c in (split, auto, pot) for w in c["words"] if not w.get("typed")] == [
        "split", "autorelease", "pot agents"]


@pytest.mark.parametrize("scenario", ["Rules on"], indirect=True)
def test_over_the_default_pack_split_and_autorelease_say_they_are_not_used(scenario):
    d = _overview(scenario)
    for key in ("split", "autorelease"):
        c = _control(d, key)
        assert (c["value"], c["words"], "levels" in c) == ("Not used", [], False)
        assert c["effect"].endswith("changes nothing here: your selection.yml has no admission tables of your own.")


@pytest.mark.parametrize("scenario_files", [PRICED])
@pytest.mark.parametrize("scenario", ["Rules on", "No right"], indirect=True)
def test_overviews_controls_open_draw_at_400_and_1280_px_light_and_dark(scenario, browser, tmp_path):
    """Controls opened, with split, autorelease and pot: each row names its rule and the file it stands in for; a value
    typed that is no amount says what it needs, one that is offers the word. Frames
    `area-overview-controls-<scenario>-<width>-<scheme>.png`; the No right frames hold no enabled control that starts a
    change (the headless check)."""
    into, wrong = _shots(tmp_path), {}
    for width in WIDTHS:
        for scheme in SCHEMES:
            frames = _Frames(scenario, browser, width, scheme, into)
            try:
                frames.show("area:overview")
                ov = frames.page.locator("[data-overview]")
                ov_tab(ov, "controls")
                ctl = lambda key: ov_control(ov, key)                         # noqa: E731
                rules = "els => els.map((e) => e.dataset.rule)"
                assert ctl("split").locator("[data-rule]").evaluate_all(rules) == ["core/control.py control.split",
                                                                                   "selection.yml params.split"]
                assert ctl("pot:agents").locator("[data-rule]").evaluate_all(rules) == ["core/control.py control.pot",
                                                                                        "prices.yml caps.agents"]
                assert ov.locator("[data-control-group]").evaluate_all("els => els.map((e) => e.dataset.controlGroup)") \
                    == ["Work", "What starts and merges without you", "Items at once", "Budgets"]   # the canvas's 4
                box = ctl("pot:agents")
                box.get_by_label("Agents: its caps", exact=True).fill("100")
                assert box.locator("[data-missing]").inner_text() == ("Say the month cap and the task cap in USD, such "
                                                                      "as 120/4.")
                box.get_by_label("Agents: its caps", exact=True).fill("100/4")
                box.locator("[data-word='pot agents 100/4']").wait_for()
                ctl("split").get_by_label("Split: product/harness").select_option("60/40")
                ctl("split").locator("[data-word='split 60/40']").wait_for()
                frames.save("area-overview-controls")
                found = frames.check("area:overview")
                if found:
                    wrong[f"{width}-{scheme}"] = found
            finally:
                frames.page.close()
    assert wrong == {}, wrong


def test_the_rules_line_says_what_the_header_says_when_the_boards_writes_are_off():
    """STK-3709's header says "Rules on" with its writes banner when connections.yml keeps the board's writes off; the
    Rules control says the same, never "Watch only" (the Conductor's note on STK-3713)."""
    from mandately.cli import overview
    from mandately.core import control
    rules = overview._rules(control.Levers(), writes=False)
    assert rules["value"] == "On, writes off for the board" and "connections.yml" in rules["effect"]


@pytest.mark.parametrize("scenario", [s for s, _, _ in OVERVIEW_SEEN.values()], indirect=True)
def test_overview_draws_each_board_scenario_at_400_and_1280_px_light_and_dark(scenario, browser, tmp_path):
    """Each scenario of AppOverview, framed at both widths and schemes as the headless check frames a screen: its
    headline, the rule under each row of what is off, its "as of", no console error and no sideways scroll; read only,
    the words say who holds each right. The frames are `area-overview-<scenario>-<width>-<scheme>.png`, with
    MAND_SHOTS_DIR set in that folder too."""
    board = next(b for b, (s, _, _) in OVERVIEW_SEEN.items() if s == scenario.name)
    _, key, title = OVERVIEW_SEEN[board]
    into, wrong = _shots(tmp_path), {}
    for width in WIDTHS:
        for scheme in SCHEMES:
            frames = _Frames(scenario, browser, width, scheme, into)
            try:
                frames.show("area:overview")
                p = frames.page
                head = p.locator(f"[data-overview] [data-headline={key}] [data-headline-title]")
                assert re.fullmatch(title, head.inner_text()), head.inner_text()
                panel = p.locator("[data-overview] [data-panel]").first
                off = p.locator("[data-overview] [data-tab=off] .count").count()      # a count only above 0
                assert panel.get_attribute("data-panel") == ("off" if off else "sits")   # What is off first, if any
                if key == "clear":                    # nothing off and the Inbox empty: no button, Where work sits first
                    assert p.locator("[data-headline-inbox]").count() == 0 and not off
                if key == "off":
                    assert p.locator("[data-headline-inbox]").count() == 1 and off
                rows = p.locator("[data-overview] [data-off]:not([data-off=setup_check])")
                assert p.locator("[data-overview] [data-off] [data-rule]").count() >= rows.count()
                assert p.locator("[data-overview] [data-number] [data-rule]").count() == 3
                if board == "Read only":
                    line = p.locator("[data-words-read-only]").inner_text()
                    assert line.startswith("You hold no right in people.yml, so your words are read only.")
                    assert line.endswith(" may say release, go and ship."), line          # Ann and Bo hold all three
                    assert p.locator("[data-word-card][data-may=false]").count() == 4
                if board == "Hold stands":
                    assert p.locator("[data-off=control_hold] [data-word=release] button").is_enabled()
                if board == "Watch week":
                    assert p.locator("[data-asked] [data-asked-row]").count() == 2
                frames.save("area-overview")
                found = frames.check("area:overview")
                if found:
                    wrong[f"{width}-{scheme}"] = found
            finally:
                frames.page.close()
    assert wrong == {}, wrong


LOOK = (390, 1440)       # the widths the look asks for (STK-5114: the canvas's Phone board and its Main board)
STATUS = {"Rules on": ("off", "area-overview-status"), "Nothing needs you": ("clear", "area-overview-status"),
          "Nothing off, items in the Inbox": ("calm", "area-overview-status-inbox")}


def _a_step_for_ann(srv) -> None:
    """One item in Ann's Inbox on the quiet week, nothing off: a step she has to do, kept on its row as a pass keeps
    it (core.needs_you `keep`)."""
    from mandately.core import needs_you
    from mandately.core.ledger import Row
    at = srv.keeper.clock() - timedelta(minutes=10)
    led = SQLiteLedger(srv.ledger)
    try:
        led.put(Row(id="board:WX-801", kind="step", state="opened", opened=at, updated=at,
                    data={"step_id": "WX-801", "request": "WX-800", "person": OWNER, "reply": "done", "expected": "saved",
                          "what": "Put the payment provider's new webhook secret where the app reads it.",
                          "command": "mand secret set payments.webhook"}))
        needs_you.keep(policy.load(srv.rules), led, srv.keeper.clock(), HISTORY_CONTROL)
    finally:
        led.db.close()


def _the_owners_look(p, d: dict) -> None:
    """The owner's look of 2026-12-07 on STK-5114, on the page as drawn: no lead, and one "As of" with Read again in the
    header; your words with what each means in its tooltip, not a line; healing with no 0 (one line when nothing
    healed, the time to heal only after a heal); where the detail lives a row per link, the record's opening Record,
    and no export here."""
    main = p.locator("[data-main]")
    assert main.locator(".studio > .s-top .lead").count() == 0
    assert main.locator("[data-as-of]").count() == 1 and main.locator(".s-top [data-as-of]").count() == 1
    assert main.locator(".s-top [data-ov-read]").count() == 1
    words = main.locator("[data-word-card]")
    assert words.evaluate_all("els => els.map((e) => e.innerText.split('\\n').length)") == [2] * 4
    assert words.evaluate_all("els => els.map((e) => e.title)") == [w["means"] + (f". {w['why'].replace('`', '')}" if w.get("why") else "")
                                                                   for w in sorted(d["words"], key=lambda w: ["go", "ship", "hold", "release"].index(w["word"]))]
    s = d["system"]
    healing = main.locator("[data-system]")
    shown = healing.locator("[data-system-n]").evaluate_all("els => els.map((e) => e.dataset.systemN)")
    acting = [f for f in s["open"] if f["state"] != "open"]
    want = [k for k, n in (("heals", s["heals"]), ("time", s["heals"] and s["time_to_heal"] is not None),
                           ("went-on", s["escalations"]), ("repeats", s["repeats"])) if n]
    assert shown == (want or ([] if acting else ["none"])), shown
    if not want and not acting:
        assert healing.locator("[data-system-n=none]").inner_text() == f"Nothing needed healing in the last {s['days']} days."
    assert not re.search(r"(^|\n|, )0( |,|$)", healing.locator(".health").inner_text()), healing.inner_text()
    outs = main.locator(".outs")
    assert outs.locator(".out-n").all_inner_texts() == ["Board · Multica", "Clock · Hatchet", "Charts · Grafana",
                                                        "Record · Ledger"]
    assert outs.locator("a[data-record]").get_attribute("href") == "/record"
    assert main.get_by_role("button", name="Export the signed record").count() == 0
    # the look after (STK-5114): each link's one short fact on one line, whole; no "0 open issues" in the status card;
    # and the sections' links keep to the window: on a phone their row scrolls sideways, the current one in view
    facts = outs.locator("[data-holds]").evaluate_all(
        "els => els.map((e) => { const r = document.createRange(); r.selectNodeContents(e); return [e.innerText, "
        "new Set([...r.getClientRects()].map((x) => Math.round(x.top))).size, e.scrollWidth <= e.clientWidth]; })")
    assert len(facts) == 4 and all(lines == 1 and whole and "…" not in t and "·" not in t for t, lines, whole in facts), facts
    assert "0 open" not in main.locator("[data-headline]").inner_text()
    links = main.locator("[data-overview] [data-sections] ul")
    assert links.evaluate("e => getComputedStyle(e).overflowX") == "auto"
    assert links.evaluate("e => { const c = e.querySelector('[aria-current=page]').getBoundingClientRect(), "
                          "r = e.getBoundingClientRect(); return c.left >= r.left - 0.5 && c.right <= r.right + 0.5; }")


def _where_work_sits(panel, d: dict) -> None:
    """Where work sits as the owner's look asks: one bar, a part per state with open work (no "0 open"), and the
    table without a state that holds nothing and was measured in neither week."""
    parts = panel.locator("[data-path=request]").evaluate_all("els => els.map((e) => e.dataset.pathState)")
    assert parts == [st["state"] for st in d["path"] if st["n"]], parts
    rows = panel.locator("[data-sits-state]").evaluate_all("els => els.map((e) => e.dataset.sitsState)")
    assert rows == [st["state"] for st in d["path"] if st["n"] or st.get("late") or st.get("median_h") is not None
                    or st.get("median_last_h") is not None], rows
    assert "0 open" not in panel.inner_text().lower()


@pytest.mark.parametrize("scenario,case", [("Rules on", "Rules on"), ("Nothing needs you", "Nothing needs you"),
                                           ("Nothing needs you", "Nothing off, items in the Inbox")],
                         indirect=["scenario"], ids=["off", "clear", "calm"])
def test_the_status_card_draws_each_case_and_where_work_sits_at_390_and_1440_px_light_and_dark(scenario, case, browser,
                                                                                               tmp_path):
    """The status card's three cases (STK-5114's look): something off, nothing off with the Inbox empty, nothing off
    with items in it, each at 390 and 1,440 px, light and dark, as `area-overview-status[-inbox]-<scenario>-<width>-
    <scheme>.png`; and the Where work sits tab, its path and its table of each state's time this week beside last, as
    `area-overview-sits-<scenario>-...` (the page opens on it when nothing is off, so the status frame shows it)."""
    key, name = STATUS[case]
    if key == "calm":
        _a_step_for_ann(scenario)
    d = _overview(scenario)
    assert d["headline"]["key"] == key and (key != "calm" or d["inbox"] == 1), (d["headline"], d["inbox"])
    into, wrong = _shots(tmp_path), {}
    for width in LOOK:
        for scheme in SCHEMES:
            frames = _Frames(scenario, browser, width, scheme, into)
            try:
                frames.show("area:overview")
                p = frames.page
                card = p.locator(f"[data-overview] [data-headline={key}]")
                title = {"off": r"(1 thing is|[\d,]+ things are) off", "clear": "Nothing needs you",
                         "calm": "Nothing is off"}[key]
                assert re.fullmatch(title, card.locator("[data-headline-title]").inner_text())
                assert card.locator("[data-headline-inbox]").count() == (0 if key == "clear" else 1)
                _the_owners_look(p, d)
                frames.save(name)
                found = frames.check("area:overview")
                ov = p.locator("[data-overview]")
                if key == "off":                      # else the page opened on it: the status frame shows it
                    ov_tab(ov, "sits")
                    frames.save("area-overview-sits")
                    found += frames.check("area:overview")
                panel = ov.locator("[data-panel=sits]")
                assert panel.is_visible() and panel.get_by_text("Open the Issues screen").count() == 1
                _where_work_sits(panel, d)
                if found:
                    wrong[f"{width}-{scheme}"] = found
            finally:
                frames.page.close()
    assert wrong == {}, wrong


@pytest.mark.parametrize("scenario", ["A connection down"], indirect=True)
def test_overviews_setup_line_names_the_piece_the_check_could_not_read_when_a_connection_is_down(scenario, browser,
                                                                                                  tmp_path):
    """A connection down: the setup check found the board silent and nothing missing, so What is off names it, as
    Integrations' banner and menu word do, and the headline counts it, never "nothing is missing" (STK-3977's review).
    The headless check frames the other widths and schemes."""
    d = _overview(scenario)
    assert (d["setup"]["missing"], d["setup"]["unread"]) == (0, 1)
    assert d["setup"]["head"] == "The setup check: could not read Multica"
    assert d["headline"]["n"] == len(d["off"]["rows"]) + 1
    frames = _Frames(scenario, browser, 1280, "light", _shots(tmp_path))
    try:
        frames.show("area:overview")
        row = frames.page.locator("[data-overview] [data-off=setup_check]")
        assert row.get_attribute("data-state") == "unread"
        title = row.locator(".need-title").inner_text()
        assert re.fullmatch(r"Could not read Multica, checked (just now|\d+ min ago)", title), title
        assert row.locator(".tag.text-warning").count() == 1                     # amber: nothing broke
        frames.save("area-overview")
        assert frames.check("area:overview") == []
    finally:
        frames.page.close()


@pytest.mark.parametrize("ships", ["A ship failed"], indirect=True)
def test_overview_draws_a_ship_failed_at_400_and_1280_px_light_and_dark(ships, browser, tmp_path):
    into, wrong = _shots(tmp_path), {}
    ships.name = "A ship failed"
    for width in WIDTHS:
        for scheme in SCHEMES:
            frames = _Frames(ships, browser, width, scheme, into)
            try:
                frames.show("area:overview")
                p = frames.page
                assert p.locator("[data-headline=failed] [data-headline-title]").inner_text() == "A ship failed"
                card = p.locator("[data-overview] [data-failed-ship]")
                assert card.locator("[data-word=rollback] button").first.is_enabled()
                assert card.locator("[data-word=rollforward] button").first.is_enabled()
                frames.save("area-overview")
                found = frames.check("area:overview")
                if found:
                    wrong[f"{width}-{scheme}"] = found
            finally:
                frames.page.close()
    assert wrong == {}, wrong



# --- the frame on Overview (from the frame's and the sign-in's tests, STK-3709, STK-3710, STK-3765) -------------------
def test_overview_reads_the_header_the_bar_reads(frame):
    """Overview's `watch` is the header's own read (cli/overview.py `bar`), so the two never differ."""
    h, _ = sign_in(frame, "tok-ann")
    _say(frame, h, "watch")
    assert call(frame, "GET", "/api/overview", headers=h)[2]["watch"]["state"] == "watch" == \
        call(frame, "GET", "/api/watch", headers=h)[2]["state"]


@pytest.mark.parametrize("width,scheme", [(1280, "light"), (1280, "dark"), (400, "light"), (400, "dark")])
def test_go_to_keeps_what_is_typed_through_overviews_redraw_and_the_first_week_names_its_first_missing_piece(
        frame, browser, tmp_path, width, scheme):
    """A key typed in Go to, the one way to open an issue by its key (STK-3824), outlives Overview's redraw and keeps
    a slash (STK-3765); the first run's watch week and the setup check's first gap, with Open Integrations (the canvas's
    AppSignIn, First run)."""
    page = browser.new_page(viewport={"width": width, "height": 900}, color_scheme=scheme)
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    wide = lambda: page.evaluate("document.documentElement.scrollWidth") <= width            # noqa: E731
    try:
        page.goto(frame.url.rstrip("/") + address("area:overview"))      # its address in the app (decision 1)
        page.fill("#mand-token", "tok-ann")
        page.click("button[type=submit]")
        page.wait_for_selector("[data-main][data-shown] .studio h1")
        page.on("console", lambda m: m.type == "error" and errors.append(m.text))
        page.locator("[data-main] .s-top [data-ov-read]").wait_for()        # Read again, in the header
        if page.locator("[data-goto-open]").is_visible():          # at a phone's width Go to sits behind its button
            page.locator("[data-goto-open]").click()
        find = page.locator("[data-goto] input")
        find.click()
        find.press_sequentially("a/b")                   # a slash typed in a field stays there
        assert find.input_value() == "a/b"
        find.fill("")
        find.press_sequentially("WX-")
        with page.expect_response(lambda r: "/api/overview" in r.url):
            push(frame)                                  # the stack's pass: Overview reads and draws anew, and Go to
        page.locator("[data-main] .s-top [data-ov-read]").wait_for()        # Read again, in the header
        page.keyboard.type("9/")                         # keeps the focus, so the next keys and a slash stay in it
        assert find.input_value() == "WX-9/"
        find.fill("")
        find.press("Escape")

        h, _ = sign_in(frame, "tok-ann")                 # the first run: the watch week, and the setup check's first gap
        led = SQLiteLedger(frame.ledger)
        try:
            ready_cli.record(led, [ready_cli.Piece("wake", "The wake hook", "missing", "not in ~/.claude/settings.json",
                                                   "To add it now, run mand wake install as the user that runs the "
                                                   "daemon.", command="mand wake install")],
                             "host", datetime.datetime.now(datetime.timezone.utc))
        finally:
            led.db.close()
        _say(frame, h, "watch")
        page.locator("[data-ov-read]").click()
        week = page.locator("[data-first-week]")
        week.wait_for()
        assert week.locator("h2").inner_text() == "Your first week has started"
        assert week.locator("[data-first-step]").evaluate_all("els => els.map((e) => e.dataset.firstStep)") == \
            ["Rules merged", "Baseline", "Watch week", "Rules on"]
        assert week.locator("[aria-current=step]").inner_text().startswith("Baseline")      # no baseline yet
        assert "day 1 of 7" in week.locator("[data-first-step='Watch week']").inner_text()
        assert week.locator("[data-fills]").count() == 0                     # folded at rest (the sweep)
        open_fold(week, "What fills each area")
        assert week.locator("[data-fills]").count() == 4
        missing = week.locator("[data-first-missing=wake]")
        assert missing.locator(".banner-h").inner_text() == "First missing: the wake hook."   # in a sentence
        assert missing.locator("code[data-command]").inner_text() == "mand wake install"      # as the other two draw it
        assert missing.get_by_role("button", name="Copy the fix").count() == 0                # Integrations copies it
        assert wide()
        snap(page, tmp_path / f"first-run-{width}-{scheme}.png", full_page=True)
        week.get_by_role("button", name="Open Integrations").click()
        page.wait_for_selector("[data-main][data-shown='area:integrations'] .studio h1")
        assert errors == []
    finally:
        page.close()


# --- the system-health line (STK-4545): the findings the watch keeps, the heals, and the minutes idle with work -------
@pytest.mark.parametrize("scenario", ["Rules on"], indirect=True)
def test_the_system_health_line_reads_the_finding_rows_heals_and_idle_minutes_and_frames_them(scenario, browser,
                                                                                            tmp_path):
    """Over test_finding's made finding, beside what the made week keeps: one more finding open and one gone on, 4 heals
    in the week of which 2 held, the time to heal their median (20 and 40 minutes: 30 min), 1 gone on, 1 repeat filed
    and open, and today's idle minutes, the Builder's 12 idle with work and the Planner's 30 held by a `hold`. Each
    finding a heal works on or that went on opens its page, in Healing beside the tabs, and the idle minutes are Agents
    today's (STK-5114). Frames the section at 400 and 1280 px, light and dark, as `overview-system-<width>-<scheme>.png`,
    with the headless check's whole-screen checks."""
    from screens.test_finding import LATE, made_finding
    from stack_page import MADE, element_frame
    was = _overview(scenario)["system"]
    made_finding(scenario.ledger, MADE)
    s = _overview(scenario)["system"]
    assert {k: s["states"][k] - was["states"][k] for k in s["states"]} == {"open": 1, "healing": 0, "verifying": 0,
                                                                          "escalated": 1}
    assert (s["heals"] - was["heals"], s["held"] - was["held"], s["escalations"] - was["escalations"],
            s["repeats"] - was["repeats"], s["repeats_open"] - was["repeats_open"]) == (4, 2, 1, 1, 1)
    assert was["held"] == 0 and s["time_to_heal"] == 30.0
    assert {(f["key"], f["state"]) for f in s["open"]} >= {("slots:board:WX-7", "open"), (LATE, "escalated")}
    idle = _overview(scenario)["idle"]["agents"]
    assert [(a["role"], a["idle"], [h["reason"] for h in a["held"]]) for a in idle] == [("Builder", 12, []),
                                                                                       ("Planner", 0, ["hold"])]
    acting = [f for f in s["open"] if f["state"] != "open"]
    into, wrong = _shots(tmp_path), {}
    for width in WIDTHS:
        for scheme in SCHEMES:
            frames = _Frames(scenario, browser, width, scheme, into)
            try:
                frames.show("area:overview")
                p = frames.page
                line = p.locator("[data-overview] [data-system]")
                line.wait_for()
                n = {k: line.locator(f"[data-system-n={k}] .font-semibold").inner_text()
                     for k in ("heals", "time", "went-on", "repeats")}
                assert n == {"heals": f"{s['heals']}, {s['held']} held", "time": "30 min",
                             "went-on": str(s["escalations"]), "repeats": f"{s['repeats']}, {s['repeats_open']} open"}, n
                agents = p.locator("[data-overview] [data-agents-today]")
                assert agents.locator("h2").inner_text() == "Idle while work waited, today"
                assert agents.locator("[data-idle-agent=Builder]").inner_text().endswith("12 min")
                assert agents.locator("[data-idle-agent=Planner]").count() == 0       # held, never idle with work: no row
                assert agents.locator("[data-idle-held]").inner_text() == "Held by what a person set, today: Planner 30 min by a hold."
                assert line.locator("[data-finding]").count() == min(3, len(acting))     # what a heal acts on
                for folder in into:
                    element_frame(p, line, folder / f"overview-system-{width}-{scheme}.png")
                found = frames.check("area:overview")
                line.locator(f"[data-finding='{LATE}'] a").click()
                p.wait_for_selector(f"[data-main] [data-finding-page='{LATE}']")
                assert p.url.endswith("/findings/late%3Aboard%3AWX-3")
                if found:
                    wrong[f"{width}-{scheme}"] = found
            finally:
                frames.page.close()
    assert wrong == {}, wrong


# The lever words (11_ui_gaps.md rows 2.31, 2.33, 2.36 and 2.37), each said on the control issue through the page as
# the owner, the watch's pass recording it, and the lever read back on Overview's Controls (cli/overview.py `levers`):
# (the word, the control's key, what its value then says). In order: each lever set, then each put back. Moved from
# tests/test_parity.py, which STK-5449 retired with its parity table: this case is the levers' own round trip.
LEVER_TRIP = (("capacity Builder 2", "capacity:builder.md", r"^Set by ann@wexby\.test on \d+ \w+; its role file says \d+$"),
              ("shift", "shift", r" first, by ann@wexby\.test on \d+ \w+$"),
              ("autogo D", "autogo", r"^Class D as classes\.yml says, by ann@wexby\.test on \d+ \w+$"),
              ("autoship D+C", "autoship", r"^Classes D and C as classes\.yml says, by ann@wexby\.test on \d+ \w+$"),
              ("pause until 18:00", "work", r"^Paused until 18:00[^,]*, by ann@wexby\.test on \d+ \w+$"),
              ("stop", "work", r"^Stopped, by ann@wexby\.test on \d+ \w+$"),
              ("resume", "work", r"^On$"),
              ("shift end", "shift", r"^None$"),
              ("capacity Builder", "capacity:builder.md", r"^As its role file says$"),
              ("autogo", "autogo", r"^As classes\.yml says$"),
              ("autoship", "autoship", r"^As classes\.yml says$"))


@pytest.mark.parametrize("scenario", ["Rules on"], indirect=True)
def test_each_lever_word_said_on_the_control_issue_reads_back_on_overviews_controls(scenario):
    """Each lever word, said on the control issue through the page (`/api/word`, as a
    comment there says it) and recorded by the watch's pass as the word's own `control.<lever>` transition, reads back
    on Overview's Controls as the value that word set and who said it; said again alone, each goes back to its file."""
    from mandately.core import control
    h = sign_in(scenario, "tok-ann")[0]
    for text, key, value in LEVER_TRIP:
        _word(scenario, h, text)
        status, _, d = current(scenario, "/api/overview-controls", headers=h)
        assert status == 200, d
        row = next(r for r in d["levers"]["rows"] if r["key"] == key)
        assert re.search(value, row["value"]), (text, row["value"])
        assert row["rule"]["file"] == "core/control.py" and row["rule"]["key"].startswith("control."), (text, row["rule"])
    led = SQLiteLedger(scenario.ledger)
    try:
        said = [(t.rule, t.actor) for t in led.transitions(f"board:{HISTORY_CONTROL}") if t.rule.startswith("control.")]
        lv = control.levers(HISTORY_CONTROL, led)
    finally:
        led.db.close()
    assert len(said) >= len(LEVER_TRIP) and {a for _, a in said} == {"ann@wexby.test"}, said
    assert (lv.mode, lv.shift, lv.autogo, lv.autoship, lv.capacity) == ("run", None, None, None, {}), "every lever back"
