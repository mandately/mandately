"""Flows > Loops (ui/src/screens/loops/, cli/loops.py): its tests, its place in the menu and its rows of the headless check
(cli/page.py)."""
from __future__ import annotations

import dataclasses
import datetime
import json
import re
import threading
from pathlib import Path

import pytest
import yaml

from mandately.cli import admin, loops, page
from mandately.core import policy, queue
from mandately.core import schedule as core_schedule
from mandately.core.ledger import SQLiteLedger
from stack_page import SCHEMES, WIDTHS, _Frames, _history_pass, _listed, _shots, _team_rules, _until, pinned, show_all, word_said
from stack_page import repo  # noqa: F401 - a fixture
from test_signin import ENV, call, current, multica, sh, sign_in  # noqa: F401 - fixtures

PLACES = {"area:loops": ("Flows", "Loops", 60), "area:heals": ("Flows", "Heals", 70)}
FRAMED = {"area:loops": ("Loops", _listed("Loops")), "area:heals": ("Loops", _listed("Loops"))}
FRAMED_AT = {"area:loops": 140, "area:heals": 141}
# Run it now refused in the stack's words, by design, with no scheduler that keeps running (STK-4499); Stop this run on a
# run that ended before the person said it (STK-4763)
ALERTS = {("Run it now", "area:loops"): ("No scheduler keeps running here to take it",),
          ("Stop this run", "area:loops"): ("report is not running, so nothing was stopped",)}
REFUSED = {("Run it now", "area:loops"): 409, ("Stop this run", "area:loops"): 409}


# --- Flows > Loops (STK-3726, the canvas's AppLoops; UI22, UI32) --------------------------------------------------------
# The screen over the runs `make_loops` leaves (tests/test_reads.py): the board's four scenarios (On an event, On a
# schedule, A loop failed, Read only), every loop with its rule and file, its runs from the ledger, a job's last and next
# run, and its versions from the rules' repository; the inventory's eleven scenarios are the headless check's (FRAMED).
LOOPS_AFTER = "After-items only within 3 days"
PACK_EVENTS = len(policy.load(policy.DEFAULT_PACK).reactions)       # the default pack's loops: each row core.reactions
PACK_JOBS = len(core_schedule.load(policy.DEFAULT_PACK))                 # executes, and each job of its schedule


@pytest.fixture
def loops_srv(tmp_path, monkeypatch, multica):  # noqa: F811
    """The stack's page over the runs `make_loops` leaves, its rules a repository whose second commit changed the
    `after` row (LOOPS_AFTER), with the watch's pass just now, signed in as Ann (the owner) unless a test signs in as
    another."""
    from test_reads import LOOP_CONNECTIONS, PINNED, make_loops
    work = _team_rules(tmp_path, monkeypatch, {"connections.yml": LOOP_CONNECTIONS})
    lc = yaml.safe_load((work / ".mandately" / "lifecycle.yml").read_text())
    lc["reactions"]["after"]["within_h"] = 72
    (work / ".mandately" / "lifecycle.yml").write_text(yaml.safe_dump(lc, sort_keys=False))
    sh(work, "git", "commit", "--quiet", "-am", LOOPS_AFTER)
    sh(work, "git", "push", "--quiet", "origin", "HEAD:main")
    state = tmp_path / "state"
    state.mkdir()
    led = SQLiteLedger(state / "ledger.db")
    try:
        _, last = make_loops(work, led, PINNED)
    finally:
        led.db.close()
    srv = admin.serve_team(work, state / "ui-rules", "127.0.0.1:0", {**ENV, "MULTICA_SERVER_URL": multica.url,
                                                                      "HATCHET_URL": "https://hatchet.wexby.test"},
                           announce=lambda _: None, ledger=lambda: SQLiteLedger(state / "ledger.db"))
    srv.ledger, srv.rules, srv.name, srv.token = state / "ledger.db", work / ".mandately", "Loops", "tok-ann"
    pinned(srv, last)                                   # read at the replay's clock, ticking: never across a midnight
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    _history_pass(srv)                                  # the watch read the board just now, as the frames show it
    yield srv
    srv.shutdown()
    srv.server_close()


def _read(srv, route: str, token="tok-ann") -> dict:
    status, _, data = current(srv, route, headers=sign_in(srv, token)[0])
    assert status == 200, data
    return data


def _loops(srv, token="tok-ann") -> dict:
    """The list's read: each loop's row as the list draws it."""
    return _read(srv, "/api/loops", token)


def _loop(srv, loop: str, part: str = "", token="tok-ann") -> dict:
    """A loop's own read (`/api/loop`), or a section's: its Rule (`-rule`), its runs (`-runs`, `&page=`)."""
    return _read(srv, f"/api/loop{part}?loop={loop}", token)


def test_loops_reads_every_loop_with_its_rule_its_runs_and_its_versions_from_the_rules_repository(loops_srv):
    data = _loops(loops_srv)
    assert data["read"] and datetime.datetime.fromisoformat(data["as_of"])
    assert all(lp["rule"]["file"] in ("lifecycle.yml", "schedule.yml") and lp["rule"]["key"] for lp in data["loops"])
    assert data["counts"] == {"all": PACK_EVENTS + PACK_JOBS, "event": PACK_EVENTS, "schedule": PACK_JOBS, "off": 0,
                              "failed": 1}                                                    # the default pack's
    by = {lp["id"]: lp for lp in data["loops"]}
    # the list carries each loop's row only (STK-5474): its last runs as marks, no runs, versions or panel
    assert not {"runs", "versions", "acts_as", "writes", "next", "pass"} & {k for lp in data["loops"] for k in lp}
    assert by["event:reactions.after"]["marks"] == ["done", "done", "skipped"]
    after = _loop(loops_srv, "event:reactions.after", "-rule")["loop"]
    runs = _loop(loops_srv, "event:reactions.after", "-runs")
    assert [(r["issue"], r["mark"]) for r in runs["rows"]] == [("WX-32", "done"), ("WX-31", "done"), ("WX-21", "skipped")]
    assert (runs["total"], runs["page"], _loop(loops_srv, "event:reactions.after&page=2", "-runs")["rows"]) == (3, 1, [])
    assert [(v["subject"], v["changed"]) for v in after["versions"]] == [(LOOPS_AFTER, ["within_h"]),
                                                                        ("The rules from mand init", ["added"])]
    assert [v["subject"] for v in _loop(loops_srv, "schedule:report", "-rule")["loop"]["versions"]] == [
        "The rules from mand init"]
    report = _loop(loops_srv, "schedule:report")
    assert "versions" not in report["loop"] and report["loop"]["edit"] == by["schedule:report"]["edit"]
    assert report["loop"]["runs_on"] == {"kind": "hatchet", "url": "https://hatchet.wexby.test",
                                         "rule": {"file": "adapters/hatchet.py", "key": "Scheduler"}}
    assert _loop(loops_srv, "event:none")["loop"] is None
    assert by["schedule:leaks"]["failed"] and by["schedule:leaks"]["last"]["exit"] == 1
    assert [after["words"]["title"]["text"], by["schedule:report"]["words"]["title"]["text"]] == [
        "After lifted", "Weekly report"]                                # each loop in words, with its rule (STK-3867)
    assert after["words"]["does"]["rule"] == {"file": "lifecycle.yml", "key": "reactions.after.does"}
    status, _, menu = call(loops_srv, "GET", "/api/counts", headers=sign_in(loops_srv, "tok-ann")[0])
    assert status == 200 and menu["counts"]["area:loops"] == data["counts"]["all"]        # the menu's count, the same


LOOPS_SEEN = {  # the board's scenario -> (the loop it chooses, the token, the panel's element and what it shows)
    "On an event": ("event:reactions.after", "tok-ann", "[data-loop-runs] [data-run]", "WX-32"),
    "On a schedule": ("schedule:report", "tok-ann", "[data-runs-on]", "Hatchet"),
    "A loop failed": ("schedule:leaks", "tok-ann", "[data-loop-failed=leaks] [data-tail]", "Reading 3 transcripts"),
    "Read only": ("event:reactions.after", "tok-cara", "[data-read-only]",
                  "You hold no right in people.yml, so this page is read-only for you."),
}


@pytest.mark.parametrize("scn", list(LOOPS_SEEN))
def test_loops_draws_each_board_scenario_at_400_and_1280_px_light_and_dark(loops_srv, browser, tmp_path, scn):
    """Each scenario of AppLoops, framed at both widths and schemes as the headless check frames a screen: the loop it
    chooses, what its panel shows, a rule with its file on every row, its "as of", no console error and no sideways
    scroll. The frames are `area-loops-<scenario>-<width>-<scheme>.png`, with MAND_SHOTS_DIR set in that folder too."""
    chosen, token, where, says = LOOPS_SEEN[scn]
    words = next(lp["words"] for lp in _loops(loops_srv)["loops"] if lp["id"] == chosen)
    loops_srv.token, loops_srv.name = token, scn
    into = _shots(tmp_path)
    wrong = {}
    for width in WIDTHS:
        for scheme in SCHEMES:
            frames = _Frames(loops_srv, browser, width, scheme, into)
            p = frames.page
            try:
                frames.show("area:loops")
                main = p.locator("[data-main]")
                rows, more = main.locator("[data-loop-row]"), main.locator("[data-show-all]")
                assert rows.count() == 20 and more.inner_text() == f"Show all {PACK_EVENTS + PACK_JOBS} loops"  # at rest
                assert main.locator("[data-tab].tab").all_text_contents() == [
                    f"All {PACK_EVENTS + PACK_JOBS}", f"On an event {PACK_EVENTS}", f"On a schedule {PACK_JOBS}"]
                if scn == "On a schedule":
                    main.locator("[data-tab=schedule]").click()
                    assert rows.count() == 20 and more.inner_text() == f"Show all {PACK_JOBS} loops"
                assert main.locator("[data-loop-failed=leaks]").count() == 1          # first on the list, whichever
                if scn in ("A loop failed", "Read only"):                          # said on the list itself
                    found = main.locator(where).first
                    assert says in found.inner_text(), (where, found.inner_text())
                _framed(frames, "area:loops", "area-loops", wrong)                  # at rest: the first 20
                show_all(main)                                                     # then every loop
                if scn == "On a schedule":
                    assert rows.count() == PACK_JOBS
                else:
                    assert rows.count() == PACK_EVENTS + PACK_JOBS
                    assert main.locator("[data-loop-row] .lp-n [data-rule]").evaluate_all(   # each row's rule (STK-3975)
                        "els => els.map((e) => e.dataset.rule)") == [f"{lp['rule']['file']} {lp['rule']['key']}"
                                                                     for lp in _loops(loops_srv)["loops"]]
                dispatch = main.locator("[data-loop-row='schedule:dispatch'] [data-must-line]")
                assert dispatch.inner_text() == "Released work reaches its agents here."      # schedule.yml `must`
                named = main.locator(f"[data-loop-row='{chosen}'] [data-loop-title]").inner_text()
                main.locator(f"[data-loop-row='{chosen}']").click()               # its own page, at its own address
                panel = p.locator(f"[data-main] [data-loop-panel='{chosen}']")
                panel.wait_for()
                rules = main.locator("[data-rule]").evaluate_all("els => els.map((e) => e.dataset.rule)")
                kind, key = chosen.split(":")
                assert (f"lifecycle.yml {key}" if kind == "event" else f"schedule.yml jobs.{key}") in rules, rules
                # its name, the page's heading, and its `does` line in words, each with its rule (STK-3867)
                assert named == p.locator(".studio h1").inner_text() == words["title"]["text"]
                assert words["does"]["text"] in main.locator("[data-loop-does]").inner_text()
                assert {f"{r['file']} {r['key']}" for r in (words["title"]["rule"], words["does"]["rule"])} <= set(rules)
                if scn == "On an event":
                    holds = panel.locator("[data-holds] li")
                    assert holds.all_inner_texts() and [h.get_attribute("data-hold") for h in holds.all()] == [
                        "unreleased", "on_hold"]
                    assert holds.first.text_content().startswith("The work waits for its release")
                    assert "core/reactions.py HOLDS.on_hold" in rules
                _framed(frames, "area:loops", "area-loops-page", wrong)
                _loop_tab(frames, "runs")                                         # its runs, or a job's last and next
                if scn in ("On an event", "On a schedule"):
                    found = main.locator(where).first
                    assert says in found.inner_text(), (where, found.inner_text())
                if scn == "On a schedule":
                    assert panel.locator("[data-open-hatchet]").get_attribute("href") == "https://hatchet.wexby.test"
                    assert panel.locator("[data-next]").count() == 1 and panel.locator("[data-last=done]").count() == 1
                    run_now = panel.locator("[data-run-now=report] [data-word='run now'] button").first
                    assert run_now.inner_text() == "Run it now" and run_now.is_enabled()   # built (STK-4499)
                if scn == "On an event":
                    assert [v.get_attribute("data-run") for v in panel.locator("[data-loop-runs] [data-run]").all()] == [
                        "done", "done", "skipped"]
                _framed(frames, "area:loops", "area-loops-runs", wrong)
                _loop_tab(frames, "rule")                                         # its versions, Edit the rule, Turn it off
                edit = panel.locator("[data-loop-edit]")
                assert edit.is_disabled() == panel.locator("[data-loop-off]").is_disabled() == (token == "tok-cara")
                assert panel.locator("[data-not-built], [data-run-now]").count() == 0    # Run it now is on Runs
                if scn == "On an event":
                    assert "within_h changed" in panel.locator("[data-loop-versions] li").first.text_content()
                _framed(frames, "area:loops", "area-loops-rule", wrong)
            finally:
                p.close()
    assert wrong == {}, wrong


def _loop_tab(frames, tab: str) -> None:
    """A loop's page on one of its tabs, opened by its address (`?tab=`), its reads in and the menu drawn."""
    p = frames.page
    at, _, own = p.url.partition("#")                                    # mand admin's token stays in the fragment
    p.goto(at.split("?")[0] + ("" if tab == "overview" else f"?tab={tab}") + (f"#{own}" if own else ""))
    p.locator(f"[data-panel={tab}] [data-loop-panel]").wait_for()
    p.locator("[data-skeleton]").first.wait_for(state="detached")
    p.locator("#side [data-view]").first.wait_for(state="attached")
    frames._quiet()


def _framed(frames, view: str, name: str, wrong: dict) -> None:
    """Save the frame drawn now as `name`, and keep what the headless check finds wrong in it."""
    found = _shot(frames, name, view)
    if found:
        wrong[f"{name}-{frames.width}-{frames.scheme}"] = found


def _shot(frames, name: str, view: str = "area:loops") -> list[str]:
    """The frame drawn now saved as `name`, once every setting on it has read, and what the headless check finds wrong
    in it. A field still reading draws "Reading this setting…", and five of them read as one line repeated (STK-5530:
    the reaction's Rule tab at 400 px, framed as soon as its `when` row had read, on a loaded CI part)."""
    frames.page.locator("[data-setting-reading]").first.wait_for(state="detached")
    frames.save(name)
    return frames.check(view)


def test_loops_says_each_hold_the_schema_allows_in_words():
    """Each hold a row's `unless` may name (lifecycle.yml's schema, `holds`) has its words beside it in the schema, its
    `x-words`, which /api/session gives the app (cli/admin.py `rule_words`; STK-3726 review round 2: the panel said
    `on_hold`), so a hold the schema gains fails here by name."""
    schema = json.loads((Path(admin.__file__).parent.parent / "admin" / "schemas" / "lifecycle.yml.json").read_text())
    holds = schema["definitions"]["holds"]["items"]
    assert set(holds["x-words"]) == set(holds["enum"]) and all(w.strip() for w in holds["x-words"].values())
    assert admin.rule_words()["lifecycle.yml"]["holds.[]"] == holds["x-words"]


def test_a_loop_whose_rule_is_no_row_loops_holds_opens_its_file_in_files(tmp_path):
    """A state's time limits, who a run's end wakes and the like are no row Loops holds: `edit` gives None, and Edit the
    rule and Turn it off open the rule's file in Files, as before STK-4070."""
    for key in ("request.states.in_review.limits.wake.30", "run.wakes.stopped", "request.changes", "hosts.ask"):
        lp = {"kind": "event", "name": key.split(".")[-1], "rule": {"file": "lifecycle.yml", "key": key}}
        assert loops.edit(lp, policy.DEFAULT_PACK) is None, key
    tsx = (Path(admin.__file__).parents[3] / "ui" / "src" / "screens" / "loops" / "index.tsx").read_text()
    assert tsx.count("onClick={() => go(`file:${lp.rule.file}`)}") == 2               # Settings > Files


# --- each loop edited in place (STK-4070, outcome 2's item 8) ---------------------------------------------------------
def _change(a, file, key, value=None, ops=None):
    """A setting's change as the page asks it of the stack: where, then the change (Admin.where, Admin.setting)."""
    w = a.where(file, key)
    body = {"file": file, "hash": w["hash"], **({"ops": ops} if ops is not None else {"key": w["key"], "value": value})}
    return w, a.setting(body)


def test_each_field_of_loops_changes_its_one_line(repo):  # noqa: F811
    """Each kind of field Loops draws gives the one line it changes, and the check passes: a job's cadence, time,
    command and name (schedule.yml, which the folder lacks, so the default pack's is written with it), a limit, a
    reaction's why and its then (a list of one written as its one action), a `writes` row's why, and a budget's and
    a key's state."""
    a = admin.Admin(repo)
    cases = [("schedule.yml", "jobs.retention.every", "week", ["-    every: day", "+    every: week"]),
             ("schedule.yml", "jobs.report.at", "10:30", ['-    at: "09:00"', "+    at: '10:30'"]),
             ("schedule.yml", "jobs.leaks.run", "scripts/leaks.sh", [
                 "-    run: mand leaks         # place; reads the files and folders keys.yml names under `scan`",
                 "+    run: scripts/leaks.sh   # place; reads the files and folders keys.yml names under `scan`"]),
             ("schedule.yml", "jobs.defaults.day", 2, None),
             ("schedule.yml", "limits.silent", "20 minutes", None),
             ("lifecycle.yml", "reactions.red.why", "a red change goes back to its builder", None),
             ("lifecycle.yml", "reactions.red.then", ["wake Integrator"], None),
             ("lifecycle.yml", "writes.6.why", "every write on", None),
             ("lifecycle.yml", "spend.states.warned.timeout_h", 24, None),
             ("lifecycle.yml", "rotation.states.due.owner", "ship", None)]
    for file, key, value, lines in cases:
        w, r = _change(a, file, key, value)
        assert (r["ok"], r["problem"]) == (True, None), (key, r["problem"])
        assert [x[0] for x in r["lines"]] == ["-", "+"], (key, r["lines"])
        if lines:
            assert r["lines"] == lines, (key, r["lines"])
        assert w["rule"] == {"file": file, "key": key} and w["line"], key      # each names its file, key and layer
    _, r = _change(a, "schedule.yml", "jobs.defaults.day", 2)       # a number, as shell.js `settingTyped` sends it
    assert r["entry"]["ops"][0]["value"] == 2 and r["lines"][1].startswith("+    day: 2 ")   # a day of the month, a number
    _, r = _change(a, "lifecycle.yml", "reactions.red.then", ["wake Integrator"])
    assert r["entry"]["ops"][0]["value"] == "wake Integrator" and "then: wake Integrator" in r["lines"][1]
    _, r = _change(a, "schedule.yml", "jobs.retention.every", "week")
    assert r["missing"] == "Your folder has no schedule.yml: this writes the default pack's with your change."
    w = a.where("lifecycle.yml", "reactions.red.then")
    assert w["control"]["kind"] == "chips" and w["value"] == ["wake Builder"]             # one action, as a list
    assert a.where("schedule.yml", "limits.watch_failing")["line"] == \
        "the default pack · packs/default/schedule.yml · limits.watch_failing"


def test_a_block_read_whole_from_the_pack_is_written_whole_with_the_change(repo):  # noqa: F811
    """A team lifecycle.yml without `reactions` or `writes` runs the default pack's rows: a change to one of them
    writes the pack's whole block with the change, so the other rows stay, and its value is the pack's until then."""
    from mandately.cli import yamledit
    folder = repo / ".mandately"
    text = (folder / "lifecycle.yml").read_text()
    (folder / "lifecycle.yml").write_text(yamledit.remove(yamledit.remove(text, ("reactions",)), ("writes",)))
    a = admin.Admin(repo)
    w = a.where("lifecycle.yml", "reactions.red.after_min")
    assert (w["counts"], w["value"]) == ("default pack", 60)
    w, r = _change(a, "lifecycle.yml", "reactions.red.after_min", 30)
    assert r["ok"], r["problem"]
    assert r["missing"] == "Your lifecycle.yml has no reactions of its own: this writes the default pack's with your change."
    assert [o["key"] for o in r["entry"]["ops"]] == [["reactions"], ["reactions", "red", "after_min"]]   # `_from_pack`
    _, _, after = a._apply(r["entry"])
    rows = yaml.safe_load(after)["reactions"]
    assert set(rows) == set(yaml.safe_load(text)["reactions"]) and rows["red"]["after_min"] == 30
    pack_writes = yaml.safe_load(text)["writes"]                        # a list block: its rows by their place
    w = a.where("lifecycle.yml", "writes.6.why")
    assert (w["counts"], w["value"]) == ("default pack", pack_writes[6]["why"])
    _, r = _change(a, "lifecycle.yml", "writes.6.why", "every write on")
    assert r["ok"], r["problem"]
    assert r["missing"] == "Your lifecycle.yml has no writes of its own: this writes the default pack's with your change."
    _, _, after = a._apply(r["entry"])
    rows = yaml.safe_load(after)["writes"]
    assert len(rows) == 8 and rows[6]["why"] == "every write on"
    assert [x for i, x in enumerate(rows) if i != 6] == [x for i, x in enumerate(pack_writes) if i != 6]
    assert {k: v for k, v in rows[6].items() if k != "why"} == {k: v for k, v in pack_writes[6].items() if k != "why"}
    _, off = _change(a, "lifecycle.yml", ["reactions", "pending"], ops=[{"op": "remove", "key": ["reactions", "pending"]}])
    assert off["ok"], off["problem"]
    _, _, after = a._apply(off["entry"])
    assert "pending" not in yaml.safe_load(after)["reactions"] and "red" in yaml.safe_load(after)["reactions"]


def test_loops_locks_its_must_haves_and_the_check_refuses_a_change_that_breaks_one(repo):  # noqa: F811
    """A must-have job removed or what it runs changed, a cadence the schedule cannot read, a `writes` must-have row
    changed or a row put above it, and a reaction's hold on a person's word dropped: each refused in words, and nothing
    is written."""
    a = admin.Admin(repo)
    _, r = _change(a, "schedule.yml", ["jobs", "dispatch"], ops=[{"op": "remove", "key": ["jobs", "dispatch"]}])
    assert r["ok"] is False and r["problem"].startswith("schedule.yml: dispatch is a must-have job, so it stays.")
    _, r = _change(a, "schedule.yml", "jobs.watch.run", "mand watch --once --quiet")
    assert r["ok"] is False and r["problem"] == ("schedule.yml: watch is a must-have job, so what it runs stays. "
                                                 "Every other part of Mandately reads what the watch records.")
    _, r = _change(a, "schedule.yml", "jobs.watch.every", "7 minutes")
    assert r["ok"] is False and "is not a cadence" in r["problem"], r["problem"]
    _, r = _change(a, "schedule.yml", "jobs.leaks.at", "10:00")             # a time for an hourly job
    assert r["ok"] is False and "jobs.leaks.at is for a job that runs every day, week or month" in r["problem"]
    _, r = _change(a, "lifecycle.yml", "writes.3.why", "a stop")
    assert r["ok"] is False and r["problem"].startswith("lifecycle.yml: writes keeps its must-have rows as they are")
    rows = yaml.safe_load((repo / ".mandately" / "lifecycle.yml").read_text())["writes"]
    above = [{"when": ["step_on"], "then": "write", "why": "writes first"}, *rows]
    _, r = _change(a, "lifecycle.yml", "writes", ops=[{"op": "set", "key": ["writes"], "value": above}])
    assert r["ok"] is False and r["problem"] == ("lifecycle.yml: writes: a row may not go above the must-have row "
                                                 "`the board's writes are off, or it cannot make this one`")
    _, r = _change(a, "lifecycle.yml", "reactions.after.when", ["after_closed", "not on_hold"])
    assert r["ok"] is False and r["problem"] == ("lifecycle.yml: reactions.after keeps `not unreleased`. A loop waits "
                                                 "while a person's hold, pause or missing release stands.")
    _, r = _change(a, "lifecycle.yml", "reactions.after.when", ["after_closed", "not unreleased", "not on_hold", "not paused"])
    assert r["ok"], r["problem"]                                            # a hold added: kept
    _, r = _change(a, "lifecycle.yml", "writes.5.why", "a step turned on")  # a row that is no must-have
    assert r["ok"], r["problem"]
    assert not (repo / ".mandately" / "schedule.yml").exists()


def test_the_writes_table_is_one_setting_whose_change_across_it_is_one_pull_request(repo):  # noqa: F811
    """The `writes` rows are one setting, drawn as the kit's rule table (STK-4156): a row moved, added or removed is the
    whole table's change, one pull request, and the check still refuses a must-have changed or a row put above one."""
    a = admin.Admin(repo)
    rows = yaml.safe_load((repo / ".mandately" / "lifecycle.yml").read_text())["writes"]
    w = a.where("lifecycle.yml", ["writes"])
    assert w["value"] == rows and w["control"] is not None                 # the screen draws it as the rule table
    moved = [*rows[:5], rows[6], rows[5], rows[7]]                         # two rows that are no must-haves swapped
    _, r = _change(a, "lifecycle.yml", ["writes"], moved)
    assert r["ok"], r["problem"]
    _, _, after = a._apply(r["entry"])
    assert yaml.safe_load(after)["writes"] == moved
    added = [*rows[:7], {"when": ["not step_on", "every"], "then": "skip", "why": "a step turned off stays off"}, rows[7]]
    _, r = _change(a, "lifecycle.yml", ["writes"], added)
    assert r["ok"], r["problem"]
    _, r = _change(a, "lifecycle.yml", ["writes"], [*rows[:6], rows[7]])   # a row removed
    assert r["ok"], r["problem"]
    _, r = _change(a, "lifecycle.yml", ["writes"], [rows[5], *rows[:5], *rows[6:]])
    assert r["ok"] is False and "a row may not go above the must-have row" in r["problem"], r["problem"]


def test_how_often_and_on_which_day_name_the_values_core_schedule_accepts():
    """How often (`every`) and On which day (`day`) are pickers of the schema's values (STK-4156), and those values are
    what core/schedule.py accepts, as guard 5.5 holds selection.yml's facts: `every` one of its UNITS or N seconds, N
    minutes or N hours dividing the minute, the hour or the day (`_cadence`, seconds 5 at least: STK-4785), `day` one
    of WEEKDAYS for a weekly job and 1 to 28 for a monthly one. The schema is the page's; core stays as it is."""
    from mandately.core import schema as core_schema
    every = core_schema.at_path("schedule.yml", ["jobs", "report", "every"])
    day = core_schema.at_path("schedule.yml", ["jobs", "report", "day"])
    said = [*core_schedule.UNITS, *(f"{n} {per}" for per, top in (("seconds", 60), ("minutes", 60), ("hours", 24))
                                    for n in range(top + 1))]
    assert set(every["enum"]) == {s for s in said if core_schedule._cadence(s)[0]}
    assert len(every["enum"]) == len(set(every["enum"]))
    weekly, monthly = day["anyOf"]                     # each with its own refusal, core/schedule.py's words
    assert weekly["enum"] == list(core_schedule.WEEKDAYS) and monthly["enum"] == list(range(1, 29))   # "from 1 to 28"
    assert admin.control("schedule.yml", ["jobs", "report", "every"], every) == {"kind": "pick", "options": every["enum"]}
    assert admin.control("schedule.yml", ["jobs", "report", "day"], day) == {
        "kind": "pick", "options": [*core_schedule.WEEKDAYS, *range(1, 29)]}


@pytest.mark.parametrize("text, said", [
    ("every: week\n    day: Fri", "jobs.report.day is a weekday in lower case, like friday"),
    ("every: month\n    day: 31", "jobs.report.day is a day of the month from 1 to 28, so it comes every month")])
def test_a_wrong_day_is_refused_in_its_own_words(tmp_path, text, said):
    """A weekly job's wrong day and a monthly job's are each refused in their own sentence, the words of core/schedule.py
    `load`, though the schema now lists both sets of values for the picker (STK-4156)."""
    (tmp_path / "schedule.yml").write_text(f"jobs:\n  report:\n    {text}\n    run: mand report\n")
    with pytest.raises(policy.PolicyError) as e:
        core_schedule.load(tmp_path)
    assert e.value.args[0] == f"schedule.yml, line 4: {said}"


def test_run_it_now_is_built_and_the_map_puts_mand_schedule_list_on_loops():
    """Run it now is no longer Not built yet (STK-4499, on STK-4491's word), and the map of guards 5.7 and 5.8 holds
    `mand schedule --list` on Loops, while `mand schedule`, the scheduler itself, stays terminal-only."""
    assert loops.SCREEN.verbs == {"schedule --list": "area:loops"}
    assert admin.VERB_SCREENS["schedule --list"] == "loops"
    assert admin.VERB_SCREENS["schedule"].startswith(f"{admin.TERMINAL_ONLY} it is the scheduler")


def test_loops_draws_each_loops_fields_its_locks_and_what_every_loop_shares(loops_srv):
    """The read gives each loop what its panel changes in place: its file, row and fields, its locks with why (a
    must-have job's command, a reaction's holds on a person's word), whether Turn it off may; and what every loop
    shares, each must-have `writes` row with why."""
    data = _loops(loops_srv)
    by = {lp["id"]: {**lp, "edit": _loop(loops_srv, lp["id"], "-rule")["loop"]["edit"]} for lp in data["loops"]}
    watch = by["schedule:watch"]["edit"]
    assert (watch["file"], watch["key"], watch["fields"]) == ("schedule.yml", ["jobs", "watch"],
                                                              ["title", "does", "every", "run", "empty", "outside"])
    assert watch["locked"] == {"run": "Every other part of Mandately reads what the watch records."}
    assert watch["off"] == {"may": False, "why": "Every other part of Mandately reads what the watch records."}
    assert by["schedule:report"]["edit"]["fields"] == ["title", "does", "every", "at", "day", "run", "empty", "outside"]
    assert by["schedule:baseline"]["edit"]["fields"] == ["title", "does", "every", "run", "unless", "empty", "outside"]
    assert by["schedule:runs"]["edit"]["fields"] == ["title", "does", "with"]
    assert by["schedule:proposals"]["edit"]["fields"] == ["title", "does", "every", "with"]
    assert by["schedule:digest"]["edit"]["fields"] == ["title", "does", "with"]       # a step of notices (STK-5766)
    after = by["event:reactions.after"]["edit"]
    assert after["fields"] == list(loops.REACTION_KEYS) and after["off"]["may"]
    assert after["locked"] == {"when": "A loop waits while a person's hold, pause or missing release stands."}
    assert after["kept"] == ["not unreleased", "not on_hold"]               # each drawn as a Fact, in words (STK-4156)
    shared = data["shared"]
    assert [r["must"] is not None for r in shared["writes"]["rows"]] == [True] * 5 + [False] * 3
    # what the kit's rule table draws `writes` with (STK-4156): each fact in words, the verdicts with their titles, and
    # each must-have's term with its sentence, on a row that skips
    writes = shared["writes"]["table"]
    assert (writes["kind"], writes["rule"], writes["catch_all"], writes["lock_says"]) == ("rules", "lifecycle.yml writes", True, True)
    assert [f for f, _ in writes["facts"]] == list(policy.WRITE_FACTS) and all(w for _, w in writes["facts"])
    assert writes["verdicts"] == [["write", "The pass makes it"], ["skip", "The pass asks nothing of the board"]]
    assert writes["lock_then"] == "skip" and writes["locks"] == {
        "not declared": "It stays as it is, and no row goes above it. A write the board cannot make, or "
                        "connections.yml keeps off, is never made.",
        "watching": "It stays as it is, and no row goes above it. The watch week writes nothing.",
        "adopting": "It stays as it is, and no row goes above it. Writes wait for the owner's adopt.",
        "stopped": "It stays as it is, and no row goes above it. A hold or a stop starts no work.",
        "paused": "It stays as it is, and no row goes above it. A pause starts no run again."}
    assert shared["limits"]["keys"] == list(loops.LIMIT_KEYS)
    assert shared["states"]["spend"]["names"] == ["open", "warned", "past_cap", "unknown", "closed"]
    assert shared["states"]["rotation"] == {"rule": {"file": "lifecycle.yml", "key": "rotation.states"},
                                            "keys": ["owner"], "names": ["current", "due", "retired"]}


# What the schedule before Loops (`flow:schedule`) changed, each at its home on Loops: a field Loops holds, or the change
# Turn it off and Add a job make (STK-4070's parity list, read into STK-3668's parity table).
TODAY = {"a job's cadence": ("schedule.yml", "jobs.[].every"), "a job's time": ("schedule.yml", "jobs.[].at"),
         "a job's command": ("schedule.yml", "jobs.[].run"), "a job removed": ("schedule.yml", "Turn it off"),
         "a job added": ("schedule.yml", "Add a job"),
         **{f"a budget's state: {k}": ("lifecycle.yml", f"spend.states.[].{k}")
            for k in ("owner", "timeout_h", "repeat_h", "escalate_to")},
         "a key's state: who holds it": ("lifecycle.yml", "rotation.states.[].owner")}


def test_nothing_todays_schedule_changes_is_missing_from_loops(loops_srv):
    held = {(f.file, ".".join(f.key)) for f in loops.FIELDS}
    tsx = (Path(admin.__file__).parents[3] / "ui" / "src" / "screens" / "loops" / "index.tsx").read_text()
    missing = [what for what, (file, key) in TODAY.items()            # a field Loops holds, or its button's words
               if (file, key) not in held and not (key in ("Turn it off", "Add a job") and f">{key}</Button>" in tsx)]
    assert missing == []
    data = _loops(loops_srv)
    assert all(_loop(loops_srv, lp["id"], "-rule")["loop"]["edit"]["off"]["may"] == (not lp["must"])
               for lp in data["loops"] if lp["kind"] == "schedule")      # each job turns off, but a must-have


def _schema_keys(file: str, path: tuple[str, ...]) -> set[str]:
    """Every key under `path` of a file's schema, a row's part as `[]`, down to the first that is no block."""
    from mandately.core import schema as core_schema
    node = core_schema.at_path(file, list(path)) or {}
    if node.get("x-map") or node.get("type") == "array" and isinstance(node.get("items"), dict) and \
            (node["items"].get("properties") or node["items"].get("$ref")):
        return _schema_keys(file, (*path, "[]"))
    props = node.get("properties") or {}
    return {".".join((*path, k)) for k in props} if path and path[-1] in ("[]", "limits") or not props else \
        set().union(*(_schema_keys(file, (*path, k)) for k in props))


def test_every_key_loops_holds_is_a_field_here_or_named_files_only():
    """Every key of schedule.yml's jobs and limits, and of lifecycle.yml's reactions, writes, spend and rotation
    blocks, and its cracks, repeats and signature (STK-5766), and every key of heals.yml (Flows > Heals, STK-5768): a
    field Loops draws, or a Files-only key with why. A key a schema gains fails here by name."""
    keys = {("schedule.yml", k) for k in _schema_keys("schedule.yml", ("jobs",)) | _schema_keys("schedule.yml", ("limits",))}
    keys |= {("lifecycle.yml", k) for b in (("reactions",), ("writes",), ("spend", "states"), ("rotation", "states"))
             for k in _schema_keys("lifecycle.yml", b)}
    keys |= {("lifecycle.yml", ".".join((b, *k))) for b in ("cracks", "repeats") for k in page.keys_at("lifecycle.yml", (b,))}
    keys |= {("lifecycle.yml", "signature"), ("heals.yml", "digest_at")}
    keys |= {("heals.yml", k) for b in ("heals", "commands", "consents") for k in _schema_keys("heals.yml", (b,))}
    held = {(f.file, ".".join(f.key)) for f in loops.FIELDS}
    # a table drawn whole as one field (`writes`, the kit's rule table, STK-4156) holds every key of its rows
    whole = lambda k: any(k[0] == f and k[1].startswith(f"{h}.") for f, h in held)  # noqa: E731
    only = {k for k in admin.FILES_ONLY if k in keys}             # each schema's `x-files-only` of these blocks
    assert len(keys) > 40
    assert sorted(k for k in keys if k not in held and not whole(k) and k not in only) == []
    assert sorted(k for k in held                                                     # nothing named that is gone
                  if k not in keys and not any(x[0] == k[0] and x[1].startswith(f"{k[1]}.") for x in keys)) == []
    assert not held & only and not [k for k in only if whole(k)]


@pytest.mark.parametrize("token", ["tok-ann", "tok-cara"])
def test_loops_edit_states_at_400_and_1280_px_light_and_dark(loops_srv, browser, tmp_path, token):
    """The edit states, framed at both widths and schemes as `area-loops-edit-<state>-<scenario>-...`: Edit the rule's
    fields in a job's panel with a change's one line and its words, Turn it off's change, Add a job's row, and what
    every loop shares (a must-have `writes` row locked with why, the others, the limits and the states as fields). With
    no right, Edit the rule and Turn it off are off and the shared fields read only, each naming who may."""
    loops_srv.token, loops_srv.name = token, "Owner edits" if token == "tok-ann" else "Read only"
    into = _shots(tmp_path)
    wrong = {}
    for width in WIDTHS:
        for scheme in SCHEMES:
            frames = _Frames(loops_srv, browser, width, scheme, into)
            p = frames.page
            try:
                frames.show("area:loops")
                main = p.locator("[data-main]")
                show_all(main)
                main.locator("[data-loop-row='schedule:report']").click()      # its own page, then its Rule tab
                panel = p.locator("[data-main] [data-loop-panel='schedule:report']")
                panel.wait_for()
                _loop_tab(frames, "rule")
                if token == "tok-ann":
                    panel.locator("[data-loop-edit]").click()
                    fields = panel.locator("[data-loop-fields] [data-setting-layers]")
                    _until(lambda: fields.count() == 8, "the job's eight fields")
                    # How often and On which day pick from the schema's values, a weekly job's day a weekday (STK-4156)
                    every = panel.locator("[data-setting='schedule.yml jobs.report.every'] select")
                    assert every.locator("option:checked").inner_text() == "week"
                    assert {"minute", "10 minutes", "hour", "6 hours", "day", "month"} <= set(every.locator("option").all_inner_texts())
                    day = panel.locator("[data-setting='schedule.yml jobs.report.day'] select")
                    assert day.locator("option").all_inner_texts()[1:] == list(core_schedule.WEEKDAYS)
                    assert day.locator("option:checked").inner_text() == "friday"
                    title = panel.locator("[data-setting='schedule.yml jobs.report.title']")
                    title.locator("input").fill("Friday report")
                    title.locator("[data-setting-says]").wait_for()
                    assert title.locator("[data-setting-says]").inner_text() == "Loops names it Friday report."
                    assert title.locator(".diff").inner_text().splitlines() == [
                        "-    title: Weekly report", "+    title: Friday report"]
                    wrong[f"job-{width}-{scheme}"] = _shot(frames, "area-loops-edit-job")
                    panel.locator("[data-loop-off]").click()
                    off = panel.locator("[data-loop-off-box='schedule:report']")
                    off.locator("[data-setting-says]").wait_for()
                    # turning it off replaces the title's change waiting in its fields: one pull request, said in words
                    assert panel.locator("[data-setting-open]").count() == 1
                    assert off.locator("[data-off-replaces]").inner_text() == (
                        "Your change to its fields is dropped: turning it off replaces it.")
                    assert off.locator(".diff").inner_text().splitlines()[0] == "-  report:"
                    assert off.locator("[data-setting-says]").inner_text() == "Weekly report no longer runs."
                    wrong[f"off-{width}-{scheme}"] = _shot(frames, "area-loops-edit-off")
                    assert panel.locator("[data-loop-edit-says]").count() == 1          # said on its Rule tab
                    frames.show("area:loops")                                          # the list again
                    main.locator("[data-loop-add]").click()
                    main.locator("[data-loop-add-name]").fill("nightly")
                    main.locator("[data-setting='schedule.yml jobs.nightly'] [data-setting-row]").wait_for()
                    wrong[f"add-{width}-{scheme}"] = _shot(frames, "area-loops-edit-add")
                    # a reaction's holds on a person's word, each a Fact said in words (STK-4156)
                    main.locator("[data-loop-add-cancel]").click()
                    show_all(main)
                    main.locator("[data-loop-row='event:reactions.after']").click()
                    panel = p.locator("[data-main] [data-loop-panel='event:reactions.after']")
                    panel.wait_for()
                    _loop_tab(frames, "rule")
                    panel.locator("[data-loop-edit]").click()
                    kept = panel.locator("[data-locked=when] .fact")
                    kept.first.wait_for()
                    assert kept.all_inner_texts() == ["not unreleased", "not on_hold"]
                    assert [k.get_attribute("title") for k in kept.all()] == [
                        "The work waits for its release", "A hold stands on the work"]
                    wrong[f"reaction-{width}-{scheme}"] = _shot(frames, "area-loops-edit-reaction")
                    frames.show("area:loops")
                else:
                    assert panel.locator("[data-loop-edit]").is_disabled() and panel.locator("[data-loop-off]").is_disabled()
                    assert panel.locator("[data-loop-edit-says]").count() == 0
                    frames.show("area:loops")
                main.locator("[data-core=loops-writes] .adv-h").click()
                # the `writes` rows as the kit's rule table (STK-4156): five must-haves and the catch-all locked, each
                # must-have's sentence once under its why beside a plain badge, each fact in words
                table = main.locator("[data-rules='lifecycle.yml writes']")
                rows = table.locator("tr[data-row]")
                _until(lambda: rows.count() == 8, "the writes rows in the rule table")
                assert table.locator("tr.locked").count() == 6
                assert table.locator("tr[data-row='3'] [data-must-why]").inner_text() == (
                    "It stays as it is, and no row goes above it. A hold or a stop starts no work.")
                assert table.locator("[data-must-why]").count() == 6
                assert {b.get_attribute("title") for b in table.locator("[data-must-have]").all()} == {"Must-have"}   # plain
                assert table.locator("tr[data-row='0'] .fact").inner_text() == "not declared"
                assert [f.get_attribute("title") for f in rows.locator(".fact").all()] == [
                    loops.WRITE_WORDS[f] for f in ("declared", "watching", "adopting", "stopped", "paused", "step_on", "every")]
                assert table.locator("[data-rule]").evaluate_all("els => els.map((e) => e.dataset.rule)") == [
                    f"lifecycle.yml writes[{i}]" for i in range(8)]                      # each row its rule
                assert "connections.yml leaves this step's writes off" in rows.nth(7).inner_text()   # its case kept
                # with no right, Loops says why once at its top, and no field says it again (shell.js `readOnlySays`)
                assert main.locator("[data-read-only]").count() == (token == "tok-cara")
                assert main.locator("[data-setting-off=no-right]").count() == 0
                wrong[f"shared-{width}-{scheme}"] = _shot(frames, "area-loops-edit-shared")
                if token == "tok-ann":
                    # one row open at a time: Change on another row moves the one form there
                    change = lambda n: table.locator(f"tr[data-row='{n}'] button[aria-label^='Change:']")  # noqa: E731
                    change(5).click()
                    main.locator("[data-rules-edit='5']").wait_for()
                    change(6).click()
                    main.locator("[data-rules-edit='6']").wait_for()
                    assert main.locator("[data-rules-edit]").count() == 1
                    assert loops.WRITE_WORDS["step_on"] in main.locator("[data-rules-edit] [data-fact=step_on]").inner_text()
                    wrong[f"writes-row-{width}-{scheme}"] = _shot(frames, "area-loops-edit-writes-row")
                    main.locator("[data-rules-edit] button", has_text="Cancel").click()
                    # Move: the row below a must-have moves up no further; the change is the table's, one pull request
                    table.locator("tr[data-row='6'] button[aria-label^='Move up:']").click()
                    setting = main.locator("[data-setting='lifecycle.yml writes']")
                    setting.locator(".diff").wait_for()
                    assert setting.locator("[data-setting-open]").count() == 1
                    assert table.locator("tr[data-row='5'] button[aria-label^='Move up:']").is_disabled()
                    assert table.locator("tr[data-row='5'] .fact").inner_text() == "every"
                    wrong[f"writes-moved-{width}-{scheme}"] = _shot(frames, "area-loops-edit-writes-moved")
                else:
                    assert table.locator("button").count() == 0 and main.locator("[data-rules-add]").count() == 0
            finally:
                p.close()
    assert {k: v for k, v in wrong.items() if v} == {}


def test_a_read_only_value_wraps_inside_its_box_at_400_px(loops_srv, browser, tmp_path):
    """The setting pattern (STK-4156, beside STK-4103): a value no field fits is shown read only, and a value longer than
    its box wraps inside it, whole, never cut off, at 400 px as at 1280, light and dark. The stack's answer is held to
    say no field fits, with a long value."""
    long = "scripts/" + "a_long_folder_name_with_no_break/" * 6 + "nightly.sh"     # no hyphen: one word

    def no_field(route):
        answer = route.fetch()
        body = answer.json()
        for w in body.get("where") or [body]:
            w["control"], w["value"] = None, long
        route.fulfill(response=answer, json=body)

    into = _shots(tmp_path)
    for width in WIDTHS:
        for scheme in SCHEMES:
            frames = _Frames(loops_srv, browser, width, scheme, into)
            p = frames.page
            try:
                p.route("**/api/where?file=schedule.yml*", no_field)
                frames.show("area:loops")
                main = p.locator("[data-main]")
                main.locator("[data-core=loops-limits] .adv-h").click()
                values = main.locator("[data-setting^='schedule.yml limits.'] [data-setting-value]")
                values.first.wait_for()
                assert values.count() == len(loops.LIMIT_KEYS)
                for v in values.all():
                    assert long in v.inner_text()
                    sizes = v.evaluate("""e => { const box = e.closest('[data-setting]'), line = e.parentElement;
                        return [e.scrollWidth, e.clientWidth, line.scrollWidth, line.clientWidth,
                                e.getBoundingClientRect().right, box.getBoundingClientRect().right]; }""")
                    assert sizes[0] <= sizes[1] and sizes[2] <= sizes[3] and sizes[4] <= sizes[5] + 0.5, (width, sizes)
                assert not _shot(frames, "area-loops-read-only-value"), (width, scheme)
            finally:
                p.close()


# --- On a schedule equals `mand schedule --list`, Run it now, the watch's last pass (STK-4499) --------------------------
def _listed_lines(text: str) -> dict[str, tuple[str, str]]:
    """`mand schedule --list`'s lines by job: (its cadence, what it says of the job)."""
    out = {}
    for line in text.splitlines():
        m = re.match(r"^  (\S+)\s+(.*?): (.*)$", line)
        if m:
            out[m[1]] = (m[2], m[3])
    return out


def _as_listed(lp: dict, hatchet: bool) -> list[str]:
    """What `mand schedule --list` says of a job, from the page's read of it alone: what runs it, its last run and its
    next, in the command's words (cli/schedule.py `_at`)."""
    from mandately.cli import schedule as schedule_cli
    at = lambda iso: schedule_cli._at(datetime.datetime.fromisoformat(iso))      # noqa: E731
    on, last = lp["runs_on"]["kind"], lp.get("last")
    said = {"later": [f"not runnable yet ({lp['later']})."], "stack": ["run by Mandately's stack on this server."],
            "watch": [f"done by the {lp['with']} job's pass." if not lp["paced"]
                      else f"done by the first pass of the {lp['with']} job at or after each due time."]}.get(on)
    if said is None:
        assert on == ("hatchet" if hatchet else "queue"), lp
        said = [f"`{lp['run']}`", "Last run: not run yet." if not last else
                f"Last run: done {at(last['finished'])} for {at(last['due'])}." if last["state"] == "done" else
                f"Last run: failed {at(last['finished'])} for {at(last['due'])}, exit {last['exit']}"]
    return said + ([f"Next run: {at(lp['next'])}."] if lp.get("next") else [])


def _same_as_listed(listed: str, jobs: list[dict], hatchet: bool) -> None:
    """Each job of On a schedule is a line of `mand schedule --list`, in the same order, saying what runs it, its last
    run and its next as the page reads them; and the command lists no job the page lacks."""
    lines = _listed_lines(listed)
    assert list(lines) == [lp["name"] for lp in jobs]
    assert listed.startswith("Hatchet runs these jobs") == hatchet
    for lp in jobs:
        what = lines[lp["name"]][1]
        for part in _as_listed(lp, hatchet):
            assert part in what, (lp["name"], part, what)
        assert ("Next run:" in what) == bool(lp.get("next")), (lp["name"], what)


def test_on_a_schedule_equals_mand_schedule_list_on_the_recorded_week(loops_srv, monkeypatch, capsys):
    """The page's jobs and `mand schedule --list`, on the same rules and ledger at the same time: each job, what runs it
    (Hatchet, which the stack links; the stack's own services), its last run (one done, one failed) and its next."""
    from mandately import cli
    from mandately.cli import local
    from mandately.cli import schedule as schedule_cli
    data = _loops(loops_srv)
    jobs = [_loop(loops_srv, lp["id"])["loop"] for lp in data["loops"] if lp["kind"] == "schedule" and not lp.get("off")]
    assert {lp["name"]: lp["last"]["state"] for lp in jobs if lp.get("last")} == {"report": "done", "leaks": "failed"}
    monkeypatch.setattr(schedule_cli, "_now", lambda: datetime.datetime.fromisoformat(data["as_of"]))
    monkeypatch.setattr(local, "here", lambda: loops_srv.ledger.parent)          # the stack runs on this server
    capsys.readouterr()
    assert cli.main(["-C", str(loops_srv.rules.parent), "schedule", "--list", "--with", "hatchet",
                     "--state", str(loops_srv.ledger.parent)]) == 0
    _same_as_listed(capsys.readouterr().out, jobs, hatchet=True)


def test_a_teams_own_jobs_are_listed_with_their_last_runs_as_every_job_is(monkeypatch, capsys):
    """The operating team's own schedule (its scripts beside the default pack's jobs, tests/own/rules): each job a loop
    of its own with its last run, done, failed or had nothing to do as its row's `empty` code says, what runs it and
    its next, each as `mand schedule --list` prints it."""
    from conftest import private_pack
    from mandately.cli import schedule as schedule_cli
    folder = private_pack()
    pol = policy.load(folder)
    jobs = core_schedule.load(folder)
    led = SQLiteLedger()
    now = datetime.datetime(2026, 11, 20, 10, 0, tzinfo=datetime.timezone.utc)
    own = [j for j in jobs if j.runnable and not core_schedule.is_mand(j.run)]
    assert len(own) >= 10                                                       # its scripts, not Mandately's
    codes = {}
    for i, j in enumerate(own):
        codes[j.name] = j.empty if j.empty is not None and i % 3 == 0 else (1 if i % 3 == 1 else 0)
        clock = iter([now - datetime.timedelta(minutes=3), now - datetime.timedelta(minutes=2)])
        queue.fire(led, j, core_schedule.last_due(j, now), lambda argv, c=codes[j.name]: (c, f"exit {c}"),
                   lambda: next(clock))
    out = loops.data(pol, led, folder, now)
    by = {lp["name"]: lp for lp in out["loops"] if lp["kind"] == "schedule" and not lp.get("off")}
    assert [lp["name"] for lp in by.values()] == [j.name for j in jobs]
    states = {0: "done", 1: "failed"}
    for j in own:
        lp = by[j.name]
        assert lp["runs_on"]["kind"] == "queue" and lp["next"] and lp["words"]["title"]["text"], lp
        assert lp["last"]["state"] == states.get(codes[j.name], "empty") and lp["last"]["exit"] == codes[j.name]
        assert lp["failed"] == (codes[j.name] != 0)
    assert out["counts"]["failed"] == sum(c != 0 for c in codes.values())
    monkeypatch.setattr(schedule_cli, "_now", lambda: now)
    stack = frozenset(j.name for j in jobs if j not in core_schedule.watched(jobs))      # on the stack's server
    schedule_cli._list(jobs, queue.runs(led), stack)
    listed = capsys.readouterr().out
    for j in own:                                     # had nothing to do reads as the command says it, with its exit
        if by[j.name]["last"]["state"] == "empty":
            by[j.name] = {**by[j.name], "last": {**by[j.name]["last"], "state": "failed"}}
            assert "had nothing to do, though it should have, " in _listed_lines(listed)[j.name][1]
    _same_as_listed(listed.replace("had nothing to do, though it should have,", "failed"),
                    [by[j.name] for j in jobs], hatchet=False)


def _hold(srv, jobs=None) -> None:
    """A scheduler that keeps running holds the jobs, as `mand schedule` keeps them when it starts: without the stack's."""
    led = SQLiteLedger(srv.ledger)
    try:
        jobs = jobs if jobs is not None else core_schedule.load(srv.rules)
        queue.hold(led, "queue", [j for j in jobs if not (j.runnable and core_schedule.is_mand(j.run)
                                                         and core_schedule.stack_job(j.run))],
                   datetime.datetime.now(datetime.timezone.utc))
    finally:
        led.db.close()


def _take(srv, job: str) -> None:
    """The queue's next beat: it takes the Run now that waits on `job`, once (core.queue `take`)."""
    led = SQLiteLedger(srv.ledger)
    try:
        found = next(j for j in core_schedule.load(srv.rules) if j.name == job)
        assert queue.take(led, found, lambda argv: (0, "The week is written again."),
                          lambda: datetime.datetime.now(datetime.timezone.utc)) is not None
    finally:
        led.db.close()


def _clear(srv) -> None:
    """No scheduler holds the jobs, and no Run now or Stop this run waits."""
    led = SQLiteLedger(srv.ledger)
    try:
        queue.forget(led)
        for name in [*led.marks(queue.ASKED), *led.marks(queue.STOP_RUN)]:
            led.set_mark(name, None)
    finally:
        led.db.close()


def test_run_it_now_is_kept_as_the_person_shown_at_once_refused_in_words_and_its_run_is_the_jobs_last(loops_srv):
    """Run it now on a job (POST /api/jobs/<name>/run, STK-4491): with no scheduler that keeps running it is refused in
    words and keeps nothing; Cara, with no right, is refused naming who may; with one, Ann's is kept and Loops says it
    at once, who and when (`said`); the scheduler's next beat runs it, and it is then the job's last run, with who
    asked. The read names the word's rule and right."""
    h = sign_in(loops_srv, "tok-ann")[0]
    status, _, said = call(loops_srv, "POST", "/api/jobs/report/run", {}, headers=h)
    assert status == 409 and said["error"].startswith("No scheduler keeps running here to take it"), said
    status, _, said = call(loops_srv, "POST", "/api/jobs/report/run", {}, headers=sign_in(loops_srv, "tok-cara")[0])
    assert status == 403 and "needs `release` in people.yml" in said["error"], said
    data = _loop(loops_srv, "schedule:report")
    assert data["rules"]["run_now"] == {"file": "core/queue.py", "key": "ask"} and data["run_right"] == "release"
    assert data["loop"]["asked"] is None
    _hold(loops_srv)
    status, _, said = call(loops_srv, "POST", "/api/jobs/report/run", {}, headers=h)
    assert status == 200, said
    report = _job(loops_srv, "report")
    assert report["asked"]["name"] == said["name"] and report["asked"]["at"] == said["at"]     # at once
    _take(loops_srv, "report")
    report = _job(loops_srv, "report")
    assert report["asked"] is None and report["last"]["state"] == "done"
    assert report["last"]["asked"] == said["name"] and "@" not in said["name"]       # by name, never an email
    assert report["last"]["said"] == "The week is written again."


def _passed(srv) -> None:
    """The watch's pass after the page's first read: the page makes its read tables then, which drops what a pass set
    aside before (core.reads `set_aside`), and the watch's next pass keeps it again."""
    _loops(srv)
    _history_pass(srv)


def test_the_watchs_job_reads_its_last_pass_from_what_the_watch_kept(loops_srv):
    """The watch's own job (`mand watch --once`) reads the watch's last pass (core.passes `pass:last`, STK-4492): when,
    what it read and recorded, the units refused, the redactions and the chain's check, with its rule; no other job."""
    from mandately.core import passes
    _passed(loops_srv)
    data = _loops(loops_srv)
    with_pass = [x for x in (_loop(loops_srv, lp["id"])["loop"] for lp in data["loops"]) if "pass" in x]
    assert [lp["id"] for lp in with_pass] == ["schedule:watch"]
    got = with_pass[0]["pass"]
    led = SQLiteLedger(loops_srv.ledger)
    try:
        kept = passes.last(led)
    finally:
        led.db.close()
    assert got["at"] == kept["at"] and got["read"] == kept["read"] and got["recorded"] == kept["recorded"]
    assert (got["transitions"], got["rows"], got["refused"], got["redactions"]) == (
        kept["transitions"], kept["rows"], kept["refused"], kept["redactions"])
    assert got["chain"]["holds"] is True and got["rule"] == {"file": "core/passes.py", "key": "pass:last"}


def test_run_it_now_and_the_watchs_last_pass_at_400_and_1280_px_light_and_dark(loops_srv, browser, tmp_path):
    """A job's Runs tab, framed at both widths and schemes as `area-loops-run-<state>-...`: Run it now refused in the
    stack's words under its button (no scheduler keeps running), then said (one holds the jobs: the button off, who
    asked and when), then its run the job's last run with who asked; the watch's job with its last pass; and for Cara,
    with no right, Run it now off, naming who may."""
    loops_srv.name = "Run it now"
    _passed(loops_srv)
    into = _shots(tmp_path)
    wrong = {}
    for width in WIDTHS:
        for scheme in SCHEMES:
            _clear(loops_srv)
            loops_srv.token = "tok-ann"
            frames = _Frames(loops_srv, browser, width, scheme, into)
            p = frames.page
            try:
                frames.show("area:loops")
                main = p.locator("[data-main]")
                show_all(main)
                main.locator("[data-loop-row='schedule:report']").click()
                p.locator("[data-main] [data-loop-panel='schedule:report']").wait_for()
                _loop_tab(frames, "runs")
                panel = p.locator("[data-main] [data-loop-panel='schedule:report']")
                word = panel.locator("[data-run-now=report] [data-word='run now']")
                assert panel.locator("[data-run-now=report] [data-rule]").get_attribute("data-rule") == "core/queue.py ask"
                word.get_by_role("button", name="Run it now").click()
                word.locator(".confirm").wait_for()
                assert word.locator(".confirm .q").inner_text().startswith("Say run now on Weekly report?")
                with p.expect_response("**/api/jobs/report/run"):
                    word.locator(".confirm .btn.primary").click()
                refused = word.locator("p.status.bad")
                refused.wait_for()
                assert refused.inner_text().startswith("No scheduler keeps running here to take it"), refused.inner_text()
                assert word.locator(".confirm").count() == 0                        # the question closed, its words stay
                frames.save("area-loops-run-refused")
                _framed_check(frames, f"refused-{width}-{scheme}", wrong)
                _hold(loops_srv)
                p.reload()
                panel.wait_for()
                word.get_by_role("button", name="Run it now").click()
                word.locator(".confirm").wait_for()
                with p.expect_response("**/api/jobs/report/run") as answer:
                    word.locator(".confirm .btn.primary").click()
                assert answer.value.status == 200
                said = word_said(p, word, toast=False)
                assert said.startswith("You said run now on Weekly report at ") and said.endswith(
                    "Its scheduler runs it on its next beat, then it is its last run."), said
                asked = panel.locator("[data-run-asked]")
                asked.wait_for()
                assert re.fullmatch(r"Ann \S+ asked it to run now at \d\d:\d\d\. Its scheduler runs it once, on its "
                                    r"next beat\.", asked.inner_text()), asked.inner_text()
                for toast in p.locator(".toast button[aria-label=Close]").all():
                    toast.dispatch_event("click")
                frames.save("area-loops-run-asked")
                _framed_check(frames, f"asked-{width}-{scheme}", wrong)
                _take(loops_srv, "report")
                p.reload()
                panel.wait_for()
                assert panel.locator("[data-last-asked]").inner_text() == "Asked to run now by Ann Smith, outside its time."
                assert panel.locator("[data-last=done]").count() == 1 and panel.locator("[data-run-asked]").count() == 0
                assert word.get_by_role("button", name="Run it now").is_enabled()          # it may be asked again
                frames.save("area-loops-run-taken")
                _framed_check(frames, f"taken-{width}-{scheme}", wrong)
                frames.show("area:loops")
                show_all(main)
                main.locator("[data-loop-row='schedule:watch']").click()
                p.locator("[data-main] [data-loop-panel='schedule:watch']").wait_for()
                _loop_tab(frames, "runs")
                watch = p.locator("[data-main] [data-loop-panel='schedule:watch']")
                last_pass = watch.locator("[data-last-pass]")
                assert re.fullmatch(r"\d+ events?, \d+ new transitions?", last_pass.locator("[data-pass-read]").inner_text())
                assert last_pass.locator("[data-pass-chain=holds]").count() == 1
                assert last_pass.locator("[data-rule]").get_attribute("data-rule") == "core/passes.py pass:last"
                assert watch.locator("[data-last]").inner_text() == "Mandately's stack runs it: its last pass is below."
                assert watch.locator("[data-run-now=watch]").count() == 1          # the stack's: refused in words
                frames.save("area-loops-run-watch-pass")
                _framed_check(frames, f"watch-{width}-{scheme}", wrong)
            finally:
                p.close()
    loops_srv.token = "tok-cara"
    frames = _Frames(loops_srv, browser, 400, "light", into)
    p = frames.page
    try:
        frames.show("area:loops")
        show_all(p.locator("[data-main]"))
        p.locator("[data-main] [data-loop-row='schedule:report']").click()
        p.locator("[data-main] [data-loop-panel='schedule:report']").wait_for()
        _loop_tab(frames, "runs")
        off = p.locator("[data-main] [data-run-now=report] [data-word='run now']")
        assert off.locator("button").first.is_disabled()
        assert "release" in off.inner_text(), off.inner_text()
        frames.save("area-loops-run-no-right")
        _framed_check(frames, "no-right-400-light", wrong)
    finally:
        p.close()
    assert wrong == {}, wrong


def _framed_check(frames, name: str, wrong: dict) -> None:
    found = frames.check("area:loops")
    if found:
        wrong[name] = found


# --- Stop this run (STK-4763), Run it now's twin on a job whose run is going -----------------------------------------
def _going(srv, job: str, ago: datetime.timedelta = datetime.timedelta(seconds=40)) -> None:
    """`job`'s last run started `ago` before the page's clock and has not finished; the scheduler holding it said it
    runs just now (core.queue `ALIVE`), unless that was longer ago than ALIVE_FRESH: then it was left half-done."""
    led = SQLiteLedger(srv.ledger)
    try:
        now = srv.keeper.clock()
        last = queue.runs(led)[job]
        going = queue.Run(job, now - ago, now - ago, failing=last.failing, streak=last.streak)   # its streak kept
        led.set_mark(f"{queue.MARK}{job}", going.mark())
        led.set_mark(f"{queue.ALIVE}{job}", None if ago > queue.ALIVE_FRESH else now.isoformat())
    finally:
        led.db.close()


def _ends(srv, job: str) -> None:
    """The scheduler's next beat holding `job`'s run, as core.queue `fire` ends it: the Stop this run taken once (`took`),
    the run then stopped with who asked."""
    led = SQLiteLedger(srv.ledger)
    try:
        heard = queue.took(led, queue.STOP_RUN, job)
        assert heard is not None
        run = queue.runs(led)[job]
        led.set_mark(f"{queue.MARK}{job}", dataclasses.replace(run, finished=srv.keeper.clock(), exit=-15,
                                                               said="Ended.", stopped=heard.by).mark())
        led.set_mark(f"{queue.ALIVE}{job}", None)
    finally:
        led.db.close()


def _job(srv, name: str, token: str = "tok-ann") -> dict:
    """A job's own read (`/api/loop`): its last run, its next, what runs it, a Run now's and a Stop's that wait."""
    return _loop(srv, f"schedule:{name}", token=token)["loop"]


def test_stop_this_run_is_kept_as_the_person_shown_at_once_refused_in_words_and_its_run_is_the_jobs_last_stopped(
        loops_srv, monkeypatch):
    """Stop this run on a job (POST /api/jobs/<name>/stop, core.queue `stop_run`), read on Loops: a job that is not
    running is refused in words; Cara, with no right, is refused naming who may; Ann's on a run going is kept and Loops
    says it at once (`stopping`: who, when); the scheduler holding the run (core.queue `fire`, here on a thread of the
    test) takes it once and ends the command, and the run is then the job's last run, stopped with who asked, never
    failed. A run left half-done reads stopped at once. The read names the word's rule and right; the stack's own job
    is refused in words."""
    h = sign_in(loops_srv, "tok-ann")[0]
    data = _loops(loops_srv)
    assert data["rules"]["stop_run"] == {"file": "core/queue.py", "key": "stop_run"} and data["run_right"] == "release"
    assert {lp["id"] for lp in data["loops"] if _loop(loops_srv, lp["id"])["loop"].get("stopping")} == set()
    status, _, said = call(loops_srv, "POST", "/api/jobs/report/stop", {}, headers=h)
    assert (status, said) == (409, {"error": "report is not running, so nothing was stopped."}), said
    status, _, said = call(loops_srv, "POST", "/api/jobs/watch/stop", {}, headers=h)
    assert status == 409 and said["error"].startswith("Mandately's stack runs watch in its own service."), said

    monkeypatch.setattr(queue, "STOP_POLL", 0.05)
    started, ended, outcome = threading.Event(), threading.Event(), {}

    class Command:                                  # the job's command, going until its runner ends it
        def __call__(self, argv):
            started.set()
            assert ended.wait(30)
            return -15, "Ended."

        def stop(self, job):
            outcome["ended"] = job
            ended.set()

    def scheduler():
        led = SQLiteLedger(loops_srv.ledger)
        try:
            found = next(j for j in core_schedule.load(loops_srv.rules) if j.name == "report")
            outcome["state"] = queue.fire(led, found, loops_srv.keeper.clock(), Command(), loops_srv.keeper.clock)
        finally:
            led.db.close()
    beat = threading.Thread(target=scheduler, daemon=True)
    beat.start()
    assert started.wait(10)
    report = _job(loops_srv, "report")
    assert report["last"]["state"] == "unfinished" and report["stopping"] is None
    status, _, said = call(loops_srv, "POST", "/api/jobs/report/stop", {}, headers=sign_in(loops_srv, "tok-cara")[0])
    assert status == 403 and "needs `release` in people.yml" in said["error"], said
    assert _job(loops_srv, "report")["stopping"] is None                              # nothing kept
    status, _, said = call(loops_srv, "POST", "/api/jobs/report/stop", {}, headers=h)
    assert status == 200 and said["closed"] is False, said
    beat.join(15)
    assert not beat.is_alive() and outcome == {"ended": "report", "state": "stopped"}
    report = _job(loops_srv, "report")
    assert report["stopping"] is None and report["last"]["state"] == "stopped" and report["failed"] is False
    assert report["last"]["stopped"] == "Ann Smith" and "@" not in report["last"]["stopped"]   # by name, never an email
    assert report["last"]["finished"] is not None

    _going(loops_srv, "report")                     # a run going on a scheduler that has yet to look: the word waits
    status, _, said = call(loops_srv, "POST", "/api/jobs/report/stop", {}, headers=h)
    assert status == 200 and said["closed"] is False, said
    report = _job(loops_srv, "report")
    assert report["stopping"]["name"] == said["name"] and report["stopping"]["at"] == said["at"]     # at once
    status, _, again = call(loops_srv, "POST", "/api/jobs/report/stop", {}, headers=h)
    assert status == 409 and again["error"].endswith("It stops on the scheduler's next beat. Nothing more was asked.")

    _clear(loops_srv)
    _going(loops_srv, "report", datetime.timedelta(hours=1))                   # its scheduler stopped mid-run
    status, _, said = call(loops_srv, "POST", "/api/jobs/report/stop", {}, headers=h)
    assert status == 200 and said["closed"] is True, said
    report = _job(loops_srv, "report")
    assert report["stopping"] is None and (report["last"]["state"], report["last"]["stopped"]) == ("stopped", "Ann Smith")


def test_stop_this_run_after_run_it_now_at_400_and_1280_px_light_and_dark(loops_srv, browser, tmp_path):
    """A running job's Runs tab, framed at both widths and schemes as `area-loops-stop-<state>-...`: Stop this run right
    after Run it now, with its rule (running); refused in the stack's words under its button when the run ended before
    it was said (refused); said (the button off, who asked and when, waiting for the scheduler's beat: stopping); then
    the job's last run, stopped with who asked and when, and no Stop (stopped). A job not running draws no Stop. For
    Cara, with no right (read only), Stop this run is off, naming who may."""
    loops_srv.name = "Stop this run"
    into = _shots(tmp_path)
    wrong = {}
    for width in WIDTHS:
        for scheme in SCHEMES:
            _clear(loops_srv)
            _going(loops_srv, "report")
            loops_srv.token = "tok-ann"
            frames = _Frames(loops_srv, browser, width, scheme, into)
            p = frames.page
            try:
                frames.show("area:loops")
                main = p.locator("[data-main]")
                show_all(main)
                main.locator("[data-loop-row='schedule:report']").click()
                p.locator("[data-main] [data-loop-panel='schedule:report']").wait_for()
                _loop_tab(frames, "runs")
                panel = p.locator("[data-main] [data-loop-panel='schedule:report']")
                stop = panel.locator("[data-stop-run=report] [data-word='stop this run']")
                assert panel.locator("[data-last=unfinished]").count() == 1
                parts = panel.locator("[data-run-now], [data-stop-run]").evaluate_all(
                    "els => els.map((e) => e.dataset.runNow ? 'run now' : 'stop')")
                assert parts == ["run now", "stop"], parts                          # right after Run it now
                assert panel.locator("[data-stop-run=report] [data-rule]").get_attribute("data-rule") == \
                    "core/queue.py stop_run"
                assert stop.get_by_role("button", name="Stop this run").is_enabled()
                frames.save("area-loops-stop-running")
                _framed_check(frames, f"stop-running-{width}-{scheme}", wrong)
                _clear(loops_srv)                                                   # it ends before Ann says it
                led = SQLiteLedger(loops_srv.ledger)
                try:
                    run = queue.runs(led)["report"]
                    led.set_mark(f"{queue.MARK}report", dataclasses.replace(
                        run, finished=loops_srv.keeper.clock(), exit=0).mark())
                finally:
                    led.db.close()
                stop.get_by_role("button", name="Stop this run").click()
                stop.locator(".confirm").wait_for()
                assert stop.locator(".confirm .q").inner_text().startswith("Say stop this run on Weekly report?")
                with p.expect_response("**/api/jobs/report/stop"):
                    stop.locator(".confirm .btn.primary").click()
                refused = stop.locator("p.status.bad")
                refused.wait_for()
                assert refused.inner_text() == "report is not running, so nothing was stopped.", refused.inner_text()
                frames.save("area-loops-stop-refused")
                _framed_check(frames, f"stop-refused-{width}-{scheme}", wrong)
                p.reload()
                panel.wait_for()
                assert panel.locator("[data-last=done]").count() == 1
                assert panel.locator("[data-stop-run]").count() == 0                # not running: no Stop
                _going(loops_srv, "report")
                p.reload()
                panel.wait_for()
                stop.get_by_role("button", name="Stop this run").click()
                stop.locator(".confirm").wait_for()
                with p.expect_response("**/api/jobs/report/stop") as answer:
                    stop.locator(".confirm .btn.primary").click()
                assert answer.value.status == 200
                said = word_said(p, stop, toast=False)
                assert said.startswith("You said stop this run on Weekly report at ") and said.endswith(
                    "Its scheduler ends the run on its next beat. A run that nothing holds any more reads stopped at "
                    "once."), said
                asked = panel.locator("[data-stop-asked]")
                asked.wait_for()
                assert re.fullmatch(r"Ann \S+ asked to stop this run at \d\d:\d\d\. Its scheduler ends it on its next "
                                    r"beat\.", asked.inner_text()), asked.inner_text()
                for toast in p.locator(".toast button[aria-label=Close]").all():
                    toast.dispatch_event("click")
                frames.save("area-loops-stop-stopping")
                _framed_check(frames, f"stop-stopping-{width}-{scheme}", wrong)
                _ends(loops_srv, "report")
                p.reload()
                panel.wait_for()
                assert panel.locator("[data-last=stopped]").count() == 1 and panel.locator("[data-stop-run]").count() == 0
                assert re.fullmatch(r"Ann Smith stopped it at \d\d:\d\d, with Stop this run\.",
                                    panel.locator("[data-last-stopped]").inner_text())
                assert panel.locator("[data-run-now=report] button").first.is_enabled()   # Run it now as it was
                frames.save("area-loops-stop-stopped")
                _framed_check(frames, f"stop-stopped-{width}-{scheme}", wrong)
            finally:
                p.close()
    _clear(loops_srv)
    _going(loops_srv, "report")
    loops_srv.token = "tok-cara"
    frames = _Frames(loops_srv, browser, 400, "light", into)
    p = frames.page
    try:
        frames.show("area:loops")
        show_all(p.locator("[data-main]"))
        p.locator("[data-main] [data-loop-row='schedule:report']").click()
        p.locator("[data-main] [data-loop-panel='schedule:report']").wait_for()
        _loop_tab(frames, "runs")
        off = p.locator("[data-main] [data-stop-run=report] [data-word='stop this run']")
        assert off.locator("button").first.is_disabled()
        assert "release" in off.inner_text(), off.inner_text()
        frames.save("area-loops-stop-no-right")
        _framed_check(frames, "stop-no-right-400-light", wrong)
    finally:
        p.close()
    assert wrong == {}, wrong


def test_a_stopped_run_after_failed_runs_draws_each_failed_run_before_its_open_square(loops_srv, browser, tmp_path):
    """A stopped run keeps the streak of the runs before it that were not done and does not count itself (core.queue
    `fire`, `stop_run`): the list draws a square for each of those, then the stopped run's open square. Here two failed
    runs, then a run left half-done that Stop this run closes at once."""
    led = SQLiteLedger(loops_srv.ledger)
    try:
        now = loops_srv.keeper.clock()
        at = now - datetime.timedelta(hours=3)
        led.set_mark(f"{queue.MARK}report", queue.Run("report", at, at, at, 1, said="Failed.", failing=at,
                                                      streak=2).mark())
    finally:
        led.db.close()
    _going(loops_srv, "report", datetime.timedelta(hours=1))              # left half-done, the streak kept
    status, _, said = call(loops_srv, "POST", "/api/jobs/report/stop", {}, headers=sign_in(loops_srv, "tok-ann")[0])
    assert status == 200 and said["closed"] is True, said
    report = _job(loops_srv, "report")
    assert (report["last"]["state"], report["last"]["streak"], report["failed"]) == ("stopped", 2, False)
    frames = _Frames(loops_srv, browser, 1280, "light", _shots(tmp_path))
    p = frames.page
    try:
        frames.show("area:loops")
        main = p.locator("[data-main]")
        show_all(main)
        marks = main.locator("[data-loop-row='schedule:report'] [data-mark]")
        assert [m.get_attribute("data-mark") for m in marks.all()] == ["failed", "failed", "stopped"]
    finally:
        p.close()

