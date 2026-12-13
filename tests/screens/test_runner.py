"""Agents > Runner (ui/src/screens/runner/, cli/runner_page.py): its tests, its place in the menu and its rows of the headless
check (cli/page.py)."""
from __future__ import annotations

import datetime
import re
import threading

import pytest
import yaml

from mandately.cli import admin, runner_page
from mandately.core.ledger import SQLiteLedger
from screens.held import say_under_a_read
from stack_page import OWNER, SCHEMES, WIDTHS, _Frames, _history_pass, _listed, _shots, _team_rules, _until, pinned
from test_signin import ENV, call, current, multica, sign_in  # noqa: F401 - fixtures

PLACES = {"area:runner": ("Agents", "Runner", 40)}
FRAMED = {"area:runner": ("Agents", _listed("Agents"))}
FRAMED_AT = {"area:runner": 195}
# AppRunner's Findings: the isolation check found something, which the screen says first (STK-3728)
ALERTS = {("Findings", "area:runner"): ("The isolation check found ",)}


# --- Agents > Runner (STK-3728, the canvas's AppRunner) -----------------------------------------------------------------
# The page over what each part keeps (tests/test_reads.py `make_runner`), in each of the board's three scenarios: the
# isolation check first, a card a zone, the jobs the runner took, seats and test boxes, each row naming its rule and
# file, said "as of"; and Stop on a person's own box, said through the word pattern on the box's issue.
RUNNER_SCENARIOS = ("Clean", "Findings", "Never run")


RUNNER_BOX = "WX-90"


@pytest.fixture
def runner_srv(request, tmp_path, monkeypatch, multica):  # noqa: F811
    """The stack's page over what `make_runner` keeps for the scenario `request.param`, its rules (test_reads'
    `runner_rules`: Ann's own box, three zones, two seats, a cloud) committed on main, signed in as Ann (the owner)
    unless the test signs in as another."""
    from test_reads import PINNED, make_runner, runner_rules
    name = getattr(request, "param", RUNNER_SCENARIOS[0])
    made = runner_rules(tmp_path / "made")
    work = _team_rules(tmp_path, monkeypatch, {f: (made / f).read_text() for f in
                                                ("people.yml", "connections.yml", "zones.yml", "routing.yml",
                                                 "prices.yml")})
    state = tmp_path / "state"
    state.mkdir()
    led = SQLiteLedger(state / "ledger.db")
    try:
        _, last = make_runner(work, led, name, PINNED)
    finally:
        led.db.close()
    srv = admin.serve_team(work, state / "ui-rules", "127.0.0.1:0", {**ENV, "MULTICA_SERVER_URL": multica.url},
                           announce=lambda _: None, ledger=lambda: SQLiteLedger(state / "ledger.db"))
    srv.ledger, srv.rules, srv.name, srv.token = state / "ledger.db", work / ".mandately", name, "tok-ann"
    pinned(srv, last)                                   # read at the replay's clock, ticking: never across a midnight
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv
    srv.shutdown()
    srv.server_close()


def _runner(srv, token="tok-ann") -> dict:
    """Runner's sections read as one (cli/runner_page.py `PARTS`, STK-5473), the boxes last."""
    h, out = sign_in(srv, token)[0], {}
    for route in runner_page.PARTS.values():
        status, _, data = current(srv, route, headers=h)
        assert status == 200, data
        out.update(data)
    return out


def _runner_rules(data: dict) -> list[dict]:
    """Every rule the read names: the check's and its job's, each zone's, each job's, each seat's (its seat, its state,
    its lend rows, its price), each box's, and the screen's own."""
    out = [data["isolation"]["rule"], *([data["isolation"]["job"]["rule"]] if data["isolation"]["job"] else [])]
    out += [z["rule"] for z in data["zones"]] + [j["rule"] for j in data["jobs"]]
    out += [r for s in data["seats"] for r in (s["rule"], s["state_rule"], s["price_rule"], *(ln["rule"] for ln in s["lend"]))
            if r is not None]
    return out + [b["rule"] for b in (*data["boxes"]["test"], *data["boxes"]["own"])] + list(data["rules"].values())


@pytest.mark.parametrize("runner_srv", RUNNER_SCENARIOS, indirect=True)
def test_runner_reads_each_board_scenario_with_the_rule_and_file_on_every_row(runner_srv):
    data = _runner(runner_srv)
    assert data["read"] and datetime.datetime.fromisoformat(data["as_of"])
    assert all(r["file"] and r["key"] for r in _runner_rules(data)), _runner_rules(data)
    iso = data["isolation"]
    assert (iso["state"], iso.get("findings", 0)) == {"Clean": ("clean", 0), "Findings": ("found", 2),
                                                       "Never run": ("never", 0)}[runner_srv.name]
    assert [z["name"] for z in data["zones"]] == ["builders", "reviewers", "ops"]
    assert [z["containers"] for z in data["zones"]] == ([None] * 3 if runner_srv.name == "Never run" else [3, 1, 1])
    assert [(j["issue"], j["state"]) for j in data["jobs"]] == [("WX-56", "running"), ("WX-60", "refused"),
                                                                ("WX-47", "ok")]
    assert [(s["name"], s["state"]) for s in data["seats"]] == [("build", "limited"), ("review", "free")]
    assert [b["name"] for b in data["boxes"]["test"]] == ["wexby-api-61"]
    [own] = data["boxes"]["own"]
    assert (own["person_name"], own["state"], own["mine"]) == ("Ann Smith", "up", True)
    assert {o["from"] for o in data["origins"].values()} == {"your rules"}
    assert data["zones_text"] == (runner_srv.rules / "zones.yml").read_text()


@pytest.mark.parametrize("runner_srv", ["Clean"], indirect=True)
def test_stop_is_kept_as_the_person_shown_at_once_and_refused_for_another(runner_srv):
    """Cara is not the box's person, holds no `box` and is not the owner: her `down` on Ann's own box is refused,
    naming who may. Ann's is kept on the ledger as her, shows as said on the stored screen before any re-read, and the
    watch's next pass records it as her `box.down` (core.personal `track`)."""
    from mandately.core import personal
    from mandately.core import words as core_words
    h_cara = sign_in(runner_srv, "tok-cara")[0]
    status, _, refused = call(runner_srv, "POST", "/api/word", {"issue": RUNNER_BOX, "text": "down"}, headers=h_cara)
    assert status == 403 and "people.yml" in refused["error"] and "ann@wexby.test may say it" in refused["error"], refused
    assert _runner(runner_srv, "tok-cara")["boxes"]["own"][0]["mine"] is False
    h = sign_in(runner_srv, "tok-ann")[0]
    before = _runner(runner_srv)
    status, _, said = call(runner_srv, "POST", "/api/word", {"issue": RUNNER_BOX, "text": "down"}, headers=h)
    assert status == 200 and said["word"] == "down", said
    led = SQLiteLedger(runner_srv.ledger)
    try:
        assert [(s.actor, s.ref, s.text) for _, s in core_words.waiting(led)] == [(OWNER, RUNNER_BOX, "down")]
    finally:
        led.db.close()
    status, _, after = call(runner_srv, "GET", "/api/runner-boxes", headers=h)    # read at the ask, as of the word
    assert status == 200 and after["as_of"] != before["as_of"] and after["boxes"]["own"][0]["said_at"]
    _history_pass(runner_srv)
    led = SQLiteLedger(runner_srv.ledger)
    try:
        rec = [(t.actor, t.verdict) for t in led.transitions(f"board:{RUNNER_BOX}") if t.rule == personal.DOWN]
        assert rec == [(OWNER, "proceed")], rec
    finally:
        led.db.close()


RUNNER_SEEN = {  # what each board scenario says first, in the isolation check's banner
    "Clean": "The isolation check was clean 6 minutes ago.",
    "Findings": "The isolation check found 2 problems 6 minutes ago.",
    "Never run": "The isolation check has not run yet.",
}


@pytest.mark.parametrize("runner_srv", list(RUNNER_SEEN), indirect=True)
def test_runner_draws_each_board_scenario_at_400_and_1280_px_light_and_dark(runner_srv, browser, tmp_path):
    """Each scenario of AppRunner, framed at both widths and schemes as the headless check frames a screen: the check's
    banner first, a card a zone with its keys by name, the jobs with the refusal's why, the seats and boxes with Stop,
    a rule with its file on every row, its "as of", no console error and no sideways scroll. The frames are
    `area-runner-<scenario>-<width>-<scheme>.png`, with MAND_SHOTS_DIR set in that folder too."""
    into = _shots(tmp_path)
    wrong = {}
    for width in WIDTHS:
        for scheme in SCHEMES:
            frames = _Frames(runner_srv, browser, width, scheme, into)
            try:
                frames.show("area:runner")
                p = frames.page
                said = p.locator("[data-main] [data-isolation-says]").inner_text()
                assert said == RUNNER_SEEN[runner_srv.name], said
                more = p.locator("[data-main] [data-isolation-more]").inner_text()
                if runner_srv.name == "Findings":
                    assert more == ("The Docker socket in builders; a credentials folder in ops. Run mand runner check "
                                    "on your server to see each.")
                else:
                    assert "Your schedule runs mand runner check every 10 minutes." in more, more
                assert p.locator("[data-main] [data-zone]").count() == 3
                assert p.locator("[data-zone=builders] [data-keys] .chip").all_inner_texts() == ["ANTHROPIC_API_KEY"]
                assert "made-up" not in p.locator("[data-main]").inner_text()      # a key by its name, never a value
                assert p.locator("[data-job=j-build-60] [data-why]").inner_text().startswith(
                    "Zone builders does not list PAYMENT_API_KEY")
                assert p.locator("[data-job=j-build-60] .from").inner_text() == "zones.yml zones.builders.keys"
                assert p.locator("[data-seat=build] [data-seat-state=limited]").inner_text().startswith(
                    "at its limit, resets ")
                assert p.locator("[data-seat=review] [data-lend=on]").inner_text() == \
                    "Lend an idle seat: lends to build within 5 h."
                assert p.locator("[data-main] [data-not-built]").count() == 0          # no seat usage meter (STK-3728)
                assert p.locator("[data-box=wexby-api-61] [data-box-hours]").inner_text() == "1.2 h of 3"
                assert p.locator("[data-own-box='ann@wexby.test'] [data-word=down] button").is_enabled()
                assert p.locator("[data-main] [data-as-of]").count() >= 1
                assert p.locator("[data-main] [data-from='zones.yml']").count() == 3
                frames.save("area-runner")
                found = frames.check("area:runner")
                if found:
                    wrong[f"{width}-{scheme}"] = found
            finally:
                frames.page.close()
    assert wrong == {}, wrong


@pytest.mark.parametrize("runner_srv", ["Clean"], indirect=True)
def test_stop_is_switched_off_for_one_who_may_not_say_it_naming_who_may(runner_srv, browser):
    sign_in(runner_srv, "tok-ann")                      # Multica names Ann at her sign-in
    runner_srv.token = "tok-cara"
    frames = _Frames(runner_srv, browser, 1280, "light", [])
    try:
        frames.show("area:runner")
        off = frames.page.locator("[data-own-box='ann@wexby.test'] [data-may-not=box]")
        assert off.locator("button").is_disabled()
        assert off.locator("[data-may-who]").inner_text() == \
            "Only Ann Smith may stop it, as people.yml boxes and roles.box say."
        assert frames.check("area:runner") == []
    finally:
        frames.page.close()


@pytest.mark.parametrize("runner_srv", ["Clean"], indirect=True)
def test_runners_advanced_holds_zones_yml_read_only_and_edit_rules_opens_company_zones(runner_srv, browser):
    """Today's Library zones (lib:zones) inside the screen: zones.yml as it is on main, read-only, under Advanced;
    Edit rules opens Settings > Company > Zones, where each zone is a setting whose change is a pull request
    (STK-4065)."""
    frames = _Frames(runner_srv, browser, 1280, "light", [])
    try:
        frames.show("area:runner")
        p = frames.page
        p.locator("[data-core=rn-zones] .adv-h").click()
        assert p.locator("[data-zones-file]").inner_text().strip() == (runner_srv.rules / "zones.yml").read_text().strip()
        assert p.locator("[data-core=rn-zones] input, [data-core=rn-zones] textarea").count() == 0
        p.locator("[data-core=rn-zones] [data-edit-zones]").click()
        # the section's frame draws at once, its rows when its own read lands (STK-5474)
        p.wait_for_selector("[data-main][data-shown='area:company:zones'] [data-company-sec=zones] [data-section=zones]:not([aria-busy])")
        assert p.locator("[data-company-sec=zones] [data-co-change]").count() == len(
            yaml.safe_load((runner_srv.rules / "zones.yml").read_text())["zones"])
    finally:
        frames.page.close()


@pytest.mark.parametrize("runner_srv", ["Clean"], indirect=True)
def test_stop_keeps_its_question_when_a_read_lands_under_it(runner_srv, browser):
    """Runner draws its whole box again on each read, asked each second while the stack reads (admin.js `readAgain`): a
    read that landed between Stop and its confirm drew the word idle under the click (STK-3915). Its question is kept by
    its place (shell.js `keptQuestion`), so the read draws it again and the confirm says the word."""
    frames = _Frames(runner_srv, browser, 1280, "light", [])
    try:
        frames.show("area:runner")
        p = frames.page
        say_under_a_read(p, p.locator("[data-own-box='ann@wexby.test'] [data-word=down]"), "/api/runner-boxes", runner_srv)
        assert frames.check("area:runner") == []
    finally:
        frames.page.close()


# --- nothing hidden in commands (STK-4501): Run it now, the queue, and each reading against its file and the ledger -----
def _held(srv) -> None:
    """A scheduler that keeps running holds the schedule's jobs, the isolation check's among them (core.queue `hold`)."""
    from mandately.core import queue as core_queue
    from mandately.core import schedule as core_schedule
    led = SQLiteLedger(srv.ledger)
    try:
        core_queue.hold(led, "queue", core_schedule.load(srv.rules), srv.keeper.clock())
    finally:
        led.db.close()


@pytest.mark.parametrize("runner_srv", ["Never run"], indirect=True)
def test_run_it_now_on_the_isolation_check_is_the_schedule_jobs_run_now_kept_as_the_person(runner_srv):
    """The isolation check's job is schedule.yml `jobs.isolation`, which runs `mand runner check`: Run it now asks it
    once through the schedule's Run now (POST /api/jobs/isolation/run, core.queue `ask`). With no scheduler that keeps
    running, nothing is asked and the refusal says why; Cara holds no `release` and is refused naming who may; Ann's
    ask is kept as hers and the screen asked after it shows it at once."""
    from mandately.core import queue as core_queue
    job = _runner(runner_srv)["isolation"]["job"]
    assert (job["name"], job["run"], job["rule"]) == ("isolation", "mand runner check",
                                                      {"file": "schedule.yml", "key": "jobs.isolation"})
    assert job["asked"] is None
    h = sign_in(runner_srv, "tok-ann")[0]
    status, _, got = call(runner_srv, "POST", "/api/jobs/isolation/run", {}, headers=h)
    assert status == 409 and got["error"].startswith("No scheduler keeps running here to take it"), got
    _held(runner_srv)
    status, _, got = call(runner_srv, "POST", "/api/jobs/isolation/run", {}, headers=sign_in(runner_srv, "tok-cara")[0])
    assert status == 403 and "needs `release` in people.yml" in got["error"], got
    before = _runner(runner_srv)
    status, _, got = call(runner_srv, "POST", "/api/jobs/isolation/run", {}, headers=h)
    assert status == 200 and (got["job"], got["by"]) == ("isolation", OWNER), got
    status, _, after = call(runner_srv, "GET", "/api/runner", headers=h)            # read at the ask, as of the word
    assert after["as_of"] != before["as_of"] and after["isolation"]["job"]["asked"] == {
        "by": OWNER, "name": "Ann Smith", "at": got["at"]}
    led = SQLiteLedger(runner_srv.ledger)
    try:
        assert list(core_queue.asked(led)) == ["isolation"]
    finally:
        led.db.close()
    assert after["rules"]["run_now"] == {"file": "core/queue.py", "key": "ask"}


@pytest.mark.parametrize("runner_srv", ["Clean"], indirect=True)
def test_the_queue_is_what_mand_runner_queue_keeps_and_start_and_queue_say_why_they_stay_in_a_terminal(runner_srv):
    from mandately.runner import jobs as runner_jobs
    led = SQLiteLedger(runner_srv.ledger)
    try:
        q = runner_jobs.LedgerJobs(led, clock=runner_srv.keeper.clock)
        for j in ({"id": "j-a", "issue": "WX-56", "agent": "Builder", "zone": "builders", "keys": ["PAYMENT_API_KEY"],
                   "scope": ["wexby/api:src/gift.py"]}, {"id": "j-b", "issue": "wx-47", "agent": "Reviewer"}):
            q.put(runner_jobs.Job.read(j))                  # as `mand runner queue` keeps it (cli/runner.py)
        waiting = [j.id for j in q.waiting()]
    finally:
        led.db.close()
    data = _runner(runner_srv)
    assert [x["job"] for x in data["queue"]] == waiting == ["j-a", "j-b"]
    a, b = data["queue"]
    assert (a["issue"], a["agent"], a["zone"], a["keys"]) == ("WX-56", "Builder", "builders", ["PAYMENT_API_KEY"])
    assert a["rule"] == {"file": "zones.yml", "key": "zones.builders"} and b["rule"] == {"file": "runner/jobs.py", "key": "Job"}
    assert b["issue"] == "WX-47" and b["zone"] is None
    assert [(t["verb"], t["why"]) for t in data["terminal"]] == [
        (f"mand {v}", admin.VERB_SCREENS[v].removeprefix("terminal-only:").strip()) for v in ("runner start", "runner queue")]


def test_the_jobs_the_runner_took_are_what_mand_runner_start_said_of_each(tmp_path):
    """`mand runner start --once` over the queue `mand runner queue` keeps (runner/jobs.py `Runner.drain`, the lines of
    cli/runner.py `job_line`): a review done, a build refused for its zone and one that failed. Runner's jobs are the
    same jobs, each with its issue, its state and, for the refusal, the same why."""
    from datetime import timedelta
    from mandately.cli import runner as runner_cli
    from mandately.cli import runner_page
    from mandately.core import engine
    from mandately.core import policy as core_policy
    from mandately.core.events import Event
    from mandately.runner import jobs, zones
    from test_reads import OWNER as TEAM_OWNER, PINNED, RunnerBoard, runner_rules
    folder = runner_rules(tmp_path)
    pol, led = core_policy.load(folder), SQLiteLedger()
    consent = "scope: wexby/api:src/*\nkeys: PAYMENT_API_KEY\n"
    issues = [Event("board", "issue.created", PINNED, k, TEAM_OWNER, {"title": k, "impact": "D", "status": "todo",
                                                                     "consent_block": consent}, id=f"runner:{k}")
              for k in ("WX-47", "WX-60", "WX-61")]
    for e in issues:
        engine.apply(e, pol, led)
    times = iter(PINNED + timedelta(minutes=m) for m in range(1, 20))
    queued = iter(PINNED + timedelta(seconds=n) for n in range(3))
    queue = jobs.LedgerJobs(led, clock=lambda: next(queued))              # queued in this order, as the runner takes them
    for j in ({"id": "j-review-47", "issue": "WX-47", "agent": "Reviewer", "zone": "reviewers"},
              {"id": "j-build-60", "issue": "WX-60", "agent": "Builder", "zone": "builders", "keys": ["PAYMENT_API_KEY"]},
              {"id": "j-build-61", "issue": "WX-61", "agent": "Builder", "zone": "builders"}):
        queue.put(jobs.Job.read(j))
    codes = iter([0, 1])
    runner = jobs.Runner(RunnerBoard(issues), pol, led, queue, ["agent"], name="shop-box",
                         env={"PATH": "/usr/bin", "ANTHROPIC_API_KEY": "made-up", "PAYMENT_API_KEY": "made-up"},
                         model_keys=("ANTHROPIC_API_KEY",), zones=tuple(zones.load(folder)), run=lambda *_: next(codes),
                         clock=lambda: next(times))
    said = [runner_cli.job_line(o) for o in runner.drain()]
    shown = runner_page.jobs(led, PINNED + timedelta(hours=1))
    words = {"ok": "ok", "failed": "failed", "timed_out": "timed out"}
    drawn = [f"Refused job {j['job']} on {j['issue']}: {j['why']}" if j["state"] == "refused" else
             f"Job {j['job']} on {j['issue']}: {words[j['state']]}" for j in reversed(shown)]  # the screen: newest first
    assert [ln.split(", exit code")[0].rstrip(".") for ln in said] == [ln.rstrip(".") for ln in drawn]
    assert said[1].startswith("Refused job j-build-60 on WX-60: Zone builders does not list PAYMENT_API_KEY")
    assert [j["state"] for j in reversed(shown)] == ["ok", "refused", "failed"]


@pytest.mark.parametrize("runner_srv", ["Clean"], indirect=True)
def test_zones_seats_boxes_and_each_runs_seat_are_read_from_their_files_and_the_ledger(runner_srv):
    """Each reading against its source: the zones and their keys, writes and push as zones.yml says them; each seat
    and its agents and lends as routing.yml says them, at its limit while the ledger's seat row holds one; each test
    box wanted, up (over its time once past it) or deleted as its ledger row says; each own box people.yml names; and
    each run on the issue page names the seat its ledger row and routing.yml give its agent."""
    from datetime import timedelta
    from mandately.core import minter
    from mandately.core import seats as core_seats
    from mandately.core.ledger import Row, Transition
    zones_doc = yaml.safe_load((runner_srv.rules / "zones.yml").read_text())["zones"]
    routing = yaml.safe_load((runner_srv.rules / "routing.yml").read_text())
    people = yaml.safe_load((runner_srv.rules / "people.yml").read_text())
    now = runner_srv.keeper.clock()
    led = SQLiteLedger(runner_srv.ledger)
    try:
        led.put(Row("box:wexby/api#62/1", "box", minter.PLANNED, now - timedelta(minutes=8), now - timedelta(minutes=8),
                    data={"repo": "wexby/api", "issue": "WX-62", "checks": []}))
        gone = Row("box:wexby/api#58/1", "box", minter.DELETED, now - timedelta(hours=5), now - timedelta(hours=1),
                   closed=now - timedelta(hours=1), data={"name": "wexby-api-58", "issue": "WX-58",
                                                          "created": (now - timedelta(hours=5)).isoformat()})
        led.put(gone)
        led.record(Transition(gone.id, now - timedelta(hours=1), minter.DELETED, minter.BOT.id, minter.BOT.type,
                              event=f"{gone.id}#deleted", verdict="record", rule="minter.deleted",
                              reason="Deleted box wexby-api-58: its change merged."))
        limited = {r.id.removeprefix(core_seats.PREFIX) for r in led.rows(kind="seat")
                   if core_seats.limit_of(r.id.removeprefix(core_seats.PREFIX), led, now)}
        runs = {r.data["agent"]: r.data.get("seat") for r in led.rows(kind="run") if r.data.get("request") == "WX-56"}
    finally:
        led.db.close()
    data = _runner(runner_srv)
    assert [(z["name"], z["keys"], z["writes"], z["push"]) for z in data["zones"]] == [
        (n, z.get("keys") or [], z.get("writes") or [], bool(z.get("push"))) for n, z in zones_doc.items()]
    assert [(s["name"], s["agents"]) for s in data["seats"]] == list(routing["seats"].items())
    assert {s["name"] for s in data["seats"] if s["state"] == "limited"} == limited == {"build"}
    assert [(ln["from"], ln["to"], ln["max_hours"]) for s in data["seats"] for ln in s["lend"] if s["name"] == ln["from"]] == [
        (ln["from"], ln["to"], ln["max_hours"]) for ln in routing["lend"]]
    b = data["boxes"]
    assert [(x["name"], x["over"]) for x in b["test"]] == [("wexby-api-61", False)]
    assert [(x["issue"], x["rule"]["key"]) for x in b["wanted"]] == [("WX-62", "cloud.max_boxes")]
    assert [(x["name"], x["state"], x["why"]) for x in b["gone"]] == [
        ("wexby-api-58", "deleted", "Deleted box wexby-api-58: its change merged.")]
    assert [x["person"] for x in b["own"]] == list(people["boxes"])
    seat_of = {a: s for s, agents in routing["seats"].items() for a in agents}
    status, _, issue = current(runner_srv, "/api/issue?key=WX-56", headers=sign_in(runner_srv, "tok-ann")[0])
    assert status == 200, issue
    ran = {x["agent"]: x["seat"] for x in issue["runs"]["items"]}
    assert ran == runs and ran == {a: seat_of[a.split("@")[0].capitalize()] for a in ran}     # the board's and the runner's
    assert set(ran) == {"planner@wexby.test", "builder@wexby.test", "Builder"}


def _queued(srv) -> None:
    """Two jobs that wait for the runner, as `mand runner queue` keeps them."""
    from mandately.runner import jobs as runner_jobs
    led = SQLiteLedger(srv.ledger)
    try:
        q = runner_jobs.LedgerJobs(led, clock=srv.keeper.clock)
        q.put(runner_jobs.Job.read({"id": "j-a", "issue": "WX-56", "agent": "Builder", "zone": "builders",
                                    "keys": ["PAYMENT_API_KEY"]}))
        q.put(runner_jobs.Job.read({"id": "j-b", "issue": "WX-47", "agent": "Reviewer", "zone": "reviewers"}))
    finally:
        led.db.close()


@pytest.mark.parametrize("runner_srv", ["Never run"], indirect=True)
def test_run_it_now_the_queue_and_each_runs_seat_drawn_at_400_and_1280_px_light_and_dark(runner_srv, browser, tmp_path):
    """Run it now on the isolation check, its question, then said as Ann and shown asked; the jobs that wait with why
    start and queue stay in a terminal; and on the issue page each run names its seat. Frames
    `area-runner-run-now-...` (asking, at the first width and scheme) and `area-runner-asked-...`, each width and scheme."""
    _held(runner_srv)
    _queued(runner_srv)
    into, wrong = _shots(tmp_path), {}
    for i, (width, scheme) in enumerate((w, c) for w in WIDTHS for c in SCHEMES):
        frames = _Frames(runner_srv, browser, width, scheme, into)
        p = frames.page
        try:
            frames.show("area:runner")
            run = p.locator("[data-main] [data-run-now=isolation]")
            if i == 0:
                run.get_by_role("button", name="Run it now").click()
                assert run.locator(".confirm .q").inner_text() == (
                    "Say run on the isolation check? Your scheduler runs mand runner check once, on its next beat, "
                    "outside its schedule.")
                frames.save("area-runner-run-now")
                run.locator(".confirm").get_by_role("button", name="Run it now").click()
                run.locator("button[data-said]").wait_for()
                p.locator(".toast").filter(has_text="You said run on the isolation check").wait_for()
                assert "Your scheduler runs it on its next beat." in p.locator(".toast").first.inner_text()
                frames.show("area:runner")                              # read again: asked, from the ledger
            assert run.locator("button[data-said]").is_disabled()
            assert re.fullmatch(r"Ann Smith asked it to run at \d\d:\d\d\. It runs once, on your scheduler's next beat\.",
                                run.locator("[data-run-asked]").inner_text())
            q = p.locator("[data-main] [data-queue='2']")
            assert q.locator("[data-queued]").evaluate_all("els => els.map((e) => e.dataset.queued)") == ["j-a", "j-b"]
            assert q.locator("[data-queued=j-a] [data-queued-keys] .chip").all_inner_texts() == ["PAYMENT_API_KEY"]
            assert q.locator("[data-terminal]").all_inner_texts() == [
                "mand runner start stays in a terminal: it runs on the runner's machine, with its keys, so Runner shows "
                "the jobs it took and its refusals, and starts nothing.",
                "mand runner queue stays in a terminal: it runs on the runner's machine, with its keys, so Runner shows "
                "the queue that waits for it, and queues nothing."]
            frames.save("area-runner-asked")
            if found := frames.check("area:runner"):
                wrong[f"{width}-{scheme}"] = found
            if i == 0:
                frames.show("issue:page:WX-56")                         # each run names the seat it ran on
                p.locator("[data-main] [data-tab=work]").click()                 # a section link
                p.locator("[data-main] [data-col=runs] [data-run-seat]").first.wait_for()
                assert sorted(p.locator("[data-main] [data-run-seat]").evaluate_all(
                    "els => els.map((e) => e.dataset.runSeat)")) == ["build", "build", "review"]
                assert ", on the seat review" in p.locator("[data-main] [data-run='r-planner']").inner_text()
        finally:
            p.close()
    assert wrong == {}, wrong


@pytest.mark.parametrize("runner_srv", ["Clean"], indirect=True)
def test_run_it_now_with_no_scheduler_says_why_and_one_without_release_cannot_press_it(runner_srv, browser, tmp_path):
    frames = _Frames(runner_srv, browser, 1280, "light", _shots(tmp_path))
    p = frames.page
    try:
        frames.show("area:runner")
        run = p.locator("[data-main] [data-run-now=isolation]")
        run.get_by_role("button", name="Run it now").click()
        run.locator(".confirm").get_by_role("button", name="Run it now").click()
        refused = run.locator("p.status.bad")
        refused.wait_for()
        assert refused.inner_text().startswith("No scheduler keeps running here to take it: isolation runs from a timer")
        frames.save("area-runner-run-now-refused")
    finally:
        p.close()
    sign_in(runner_srv, "tok-ann")                      # Multica names Ann at her sign-in
    runner_srv.token = "tok-cara"
    frames = _Frames(runner_srv, browser, 1280, "light", [])
    try:
        frames.show("area:runner")
        off = frames.page.locator("[data-main] [data-run-now=isolation] [data-may-not=release]")
        assert off.locator("button").is_disabled() and "Run it now" in off.locator("button").inner_text()
        assert frames.check("area:runner") == []
    finally:
        frames.page.close()
