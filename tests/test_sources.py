# SPDX-License-Identifier: BUSL-1.1
"""A source of the watch that cannot be connected is left out and named, and a pass that fails whole is told
(STK-3484).

The real case, 2026-11-14: a rules change added `server` to an alerts source, which is reset and started through
Hetzner with a token of its own. The token was not on the watch's machine. The running watch read the new row from
main and from then on every pass ended "The next pass tries again" with nothing done, for 30 minutes; the next restart
then failed at start, in a loop. The silence notice came 19 minutes in, without the reason. The control plane this is
carried over from ran each source as a poller of its own (a missing token failed that one), and told a stopped clock
after 5 minutes (tools/clock_watch.py:41).
"""
from __future__ import annotations

import json
import sys
import types
from datetime import datetime, timedelta, timezone

import pytest

from mandately import cli
from mandately.cli import watch as cli_watch
from mandately.cli import dashboards, init, local
from mandately.core import health, notify, passes, schedule, watch
from mandately.core.ledger import SQLiteLedger
from mandately.core import lines as core_lines

from test_cli import PACK as CLI_PACK, answers, board_facts, fake_sources, repo  # noqa: F401 - fixtures
from test_incidents import FakeAlerts, alert
from test_job_notices import Chat
from test_notify import pol  # noqa: F401 - a fixture

UTC = timezone.utc
T = datetime(2026, 11, 14, 0, 51, tzinfo=UTC)
ALERTS = ("alerts:\n  - kind: grafana\n    url: https://grafana.example\n    triage: skills/triage/SKILL.md\n"
          "    server: 10.0.0.7\n")
NOTIFY = ("notify:\n  kind: googlechat\n  webhook: GOOGLE_CHAT_ALERTS_WEBHOOK\n  writes: true\n")


@pytest.fixture
def grafana(monkeypatch):
    """A Grafana that needs no token, so the only connection this machine may lack is the server's."""
    made = []

    class Grafana(FakeAlerts):
        name = "grafana"

        def __init__(self, **cfg):
            super().__init__()
            made.append(self)
            self.now = [alert()]
    mod = types.ModuleType("mandately.adapters.grafana")
    mod.ADAPTER, mod.SETTINGS, mod.Grafana = "Grafana", ("url",), Grafana
    monkeypatch.setitem(sys.modules, "mandately.adapters.grafana", mod)
    monkeypatch.delenv("HCLOUD_TOKEN", raising=False)
    monkeypatch.delenv("GOOGLE_CHAT_ALERTS_WEBHOOK", raising=False)
    return made


def conns_of(tmp_path, text: str) -> dict:
    (tmp_path / local.CONNECTIONS).write_text("board:\n  kind: multica\n  workspace: wexby\n" + text)
    return local.load_connections(tmp_path)


# --- each source on its own ------------------------------------------------------------------------------------------
def test_a_source_without_its_token_is_left_out_and_the_others_connect(tmp_path, grafana, monkeypatch):
    src = local.Sources(conns_of(tmp_path, ALERTS + NOTIFY))
    assert set(src.left) == {"alerts[0].server", "notify"}
    assert "HCLOUD_TOKEN" in src.left["alerts[0].server"] and "GOOGLE_CHAT_ALERTS_WEBHOOK" in src.left["notify"]
    [(source, conf)] = src.alerts                           # the alerts source still raises its incidents:
    assert source is grafana[0] and conf.server == "10.0.0.7" and conf.servers is None     # only the act is left out
    assert src.chats == [] and src.cloud is None and src.spend == []

    assert src.connect() == src.left and len(grafana) == 1  # tried again: still out, and nothing connected twice
    monkeypatch.setenv("HCLOUD_TOKEN", "hc_token")
    assert set(src.connect()) == {"notify"}
    [(again, conf)] = src.alerts
    assert again is source and conf.servers is not None     # the same source, with what it holds from pass to pass
    monkeypatch.setenv("GOOGLE_CHAT_ALERTS_WEBHOOK", "https://chat.googleapis.com/v1/spaces/x/messages?key=k&token=t")
    assert src.connect() == {} and len(src.chats) == 1 and len(grafana) == 1


def test_a_mistake_in_the_file_is_no_missing_connection(tmp_path, grafana):
    """What the core finds wrong in the file still stops the pass and names the key, as before: the rules' check names
    it before it is merged."""
    with pytest.raises(local.CliError, match="notify.rules"):
        local.Sources(conns_of(tmp_path, "notify:\n  kind: googlechat\n  rules: {id: prod}\n"))


# --- on the ledger, on health and as notices -----------------------------------------------------------------------
def run(led, pol, now, chat, jobs=()):
    led.set_cursor("watch:board", now)
    return notify.run([chat], notify.Settings(), pol, led, now, True, jobs)


def test_a_source_left_out_is_told_at_once_once_and_goes_when_it_connects(pol):
    led, chat = SQLiteLedger(), Chat()
    why = "connections.yml: `alerts[0].server` is reset and started through Hetzner, and HCLOUD_TOKEN is not set."
    passes.keep_unconnected(led, {"alerts[0].server": why}, T)
    for minute in (0, 1, 2):
        passes.keep_unconnected(led, {"alerts[0].server": why}, T + timedelta(minutes=minute))
        run(led, pol, T + timedelta(minutes=minute), chat)
    [n] = chat.got
    assert n.kind == "source.silent" and n.key == f"source.silent:alerts[0].server:{T.isoformat()}"
    assert n.text.startswith("The watch runs without `alerts[0].server` since ") and why in n.text
    assert n.text.endswith("The rest of the watch runs, and each pass tries it again.")
    [f] = [f for f in health.check(pol, led, T + timedelta(minutes=2), T) if f.kind == "unconnected"]
    assert f.units == ["alerts[0].server"] and f.at == T
    passes.keep_unconnected(led, {}, T + timedelta(minutes=3))
    run(led, pol, T + timedelta(minutes=3), chat)
    assert passes.unconnected(led) == [] and len(chat.got) == 1 and led.marks("notify:") == {}
    passes.keep_unconnected(led, {"alerts[0].server": why}, T + timedelta(hours=1))        # out again: told again
    run(led, pol, T + timedelta(hours=1), chat)
    assert len(chat.got) == 2


def test_a_reason_is_kept_without_anything_shaped_like_a_secret(pol):
    led = SQLiteLedger()
    passes.keep_unconnected(led, {"notify": "refused https://hooks.example/x?token=ghp_" + "a" * 36}, T)
    passes.failed(led, T, "Bearer ghp_" + "b" * 36 + " was refused", "x.py:1 in f: key = 'ghp_" + "c" * 36 + "'")
    kept = json.dumps([passes.unconnected(led), led.marks(passes.FAILED)])
    assert "ghp_aaaa" not in kept and "ghp_bbbb" not in kept and "ghp_cccc" not in kept and "x.py:1 in f" in kept


def _raised() -> BaseException:
    """mandately#359's bug, raised here: a list read as a mapping."""
    try:
        [].get("issue")
    except AttributeError as err:
        return err
    raise AssertionError("it raised nothing")


def test_failed_passes_good_ones_between_them_are_told_once_within_the_window_with_where(pol):
    """2026-11-16, 14:05 to 19:41: every other pass of the watch failed on "'list' object has no attribute 'get'"
    (mandately#359), and a count of failed passes in a row, reset by each good one, never reached 3. Three failed
    passes within 30 minutes are told, once for the spell, with why the last one failed and where; the spell ends once
    30 minutes pass with none failed (STK-3765)."""
    led, chat = SQLiteLedger(), Chat()
    err = _raised()
    why, where = str(err), passes.trace(err)
    assert where.splitlines()[-1] == "AttributeError: 'list' object has no attribute 'get'"
    assert "test_sources.py:" in where.splitlines()[-2] and "in _raised: [].get(\"issue\")" in where
    jobs = schedule.parse(JOBS)

    def at(minute):
        return T + timedelta(minutes=minute)

    def outside(minute):                                                    # the notices job, outside the watch
        led.set_cursor("watch:board", at(minute))
        return notify.run([chat], notify.Settings(), pol, led, at(minute), True, jobs)
    for minute in range(0, 4):                                              # failed, good, failed, good
        if minute % 2:
            passes.passed(led, at(minute), jobs.limits)
        else:
            passes.failed(led, at(minute), why, where, jobs.limits)
        outside(minute)
    assert chat.got == [] and [f.kind for f in health.check(pol, led, at(3), T, jobs=jobs)] == []
    passes.failed(led, at(4), why, where, jobs.limits)                      # the third within 30 minutes
    for minute in range(4, 20):
        if minute % 2:
            passes.passed(led, at(minute), jobs.limits)
        elif minute > 4:
            passes.failed(led, at(minute), why, where, jobs.limits)
        outside(minute)
    [n] = chat.got
    assert (n.kind, n.key) == ("watch.failing", f"watch.failing:{T.isoformat()}")
    assert n.text.startswith("The watch's passes fail: 3 failed within 30 minutes, the first at 14 November 2026 "
                             "00:51 UTC, the last at 14 November 2026 00:55 UTC, and what they do does not happen. "
                             f"The last one said: {why}\nWhere it failed:\n")
    assert n.text.endswith(where)
    [f] = health.check(pol, led, at(18), T, jobs=jobs)
    assert (f.kind, f.at) == ("failing_passes", T) and f.data["trace"] == where
    line = core_lines.health_line(f, at(18), 24)
    assert "failed within 30 minutes" in line and "Where it failed: " in line and "in _raised" in line
    for minute in (47, 48):                                                 # 30 minutes on from the last failure
        passes.passed(led, at(minute), jobs.limits)
        outside(minute)
    assert passes.failing(led, at(48), jobs.limits) is None and led.marks("notify:") == {} and len(chat.got) == 1


def test_the_number_and_the_window_of_failed_passes_are_the_teams_row(pol):
    """`limits.watch_failing` is a row of schedule.yml: the team's number and window, not the code's."""
    led, chat = SQLiteLedger(), Chat()
    two = schedule.parse("limits:\n  watch_failing: 2 passes in 10 minutes\n" + JOBS)
    assert (two.limits.failing_passes, two.limits.failing_within) == (2, timedelta(minutes=10))
    assert (schedule.parse(JOBS).limits.failing_passes, schedule.parse(JOBS).limits.failing_within) == \
        (3, timedelta(minutes=30))
    for minute in (0, 8):
        passes.failed(led, T + timedelta(minutes=minute), "the board gave no answer", "", two.limits)
    led.set_cursor("watch:board", T + timedelta(minutes=8))
    notify.run([chat], notify.Settings(), pol, led, T + timedelta(minutes=8), True, two)
    assert [n.kind for n in chat.got] == ["watch.failing"] and chat.got[0].text.startswith(
        "The watch's passes fail: 2 failed within 10 minutes")
    led2 = SQLiteLedger()                                                   # 2 failed passes 11 minutes apart: none
    for minute in (0, 11):
        passes.failed(led2, T + timedelta(minutes=minute), "the board gave no answer", "", two.limits)
    assert passes.failing(led2, T + timedelta(minutes=11), two.limits) is None
    with pytest.raises(Exception, match="watch_failing"):
        schedule.parse("limits:\n  watch_failing: 30 minutes\n" + JOBS)


def test_the_watch_keeps_where_a_pass_failed(pol):
    """The command line's loop keeps the traceback's last frames with the failure, never only `str(e)`."""
    led = SQLiteLedger()
    err = _raised()
    jobs = schedule.parse(JOBS)
    for minute in (0, 1, 2):
        cli_watch._pass_failed(led, T + timedelta(minutes=minute), str(err), err, jobs)
    got = passes.failing(led, T + timedelta(minutes=2), jobs.limits)
    assert got["count"] == 3 and got["trace"] == passes.trace(err)
    cli_watch._pass_failed(led, T + timedelta(minutes=3), None, None, jobs)     # a good pass: the spell stands
    assert passes.failing(led, T + timedelta(minutes=3), jobs.limits)["count"] == 3


# --- the watch's silence limit is a row ----------------------------------------------------------------------------
JOBS = "jobs:\n  notices:\n    every: 5 minutes\n    run: mand health --push\n"


def test_the_watchs_silence_is_told_after_the_schedules_limit(pol):
    """The control plane told a clock 5 minutes stale (tools/clock_watch.py:41); here it was a fixed 15, so the
    silence of 2026-11-14 was told 19 minutes in. `limits.watch` is the team's row."""
    led, chat = SQLiteLedger(), Chat()
    led.set_cursor("watch:board", T)
    five = schedule.parse("limits:\n  watch: 5 minutes\n" + JOBS)
    default = schedule.parse(JOBS)
    at = T + timedelta(minutes=6)
    assert [f.kind for f in health.check(pol, led, at, T, jobs=default)] == []
    assert [f.kind for f in health.check(pol, led, at, T, jobs=five)] == ["watch"]
    notify.run([chat], notify.Settings(), pol, led, at, True, default)
    assert chat.got == []
    notify.run([chat], notify.Settings(), pol, led, at, True, five)
    assert [n.kind for n in chat.got] == ["watch.silent"]
    at = T + timedelta(minutes=16)
    assert [f.kind for f in health.check(pol, led, at, T, jobs=default)] == ["watch"]


def test_a_silence_that_stays_is_told_again_each_every_h(pol):
    """tools/clock_watch.py told a stopped clock again while it stayed down, and policy/alerts.yml's `clock` rule let
    one through every 6 hours. On 2026-11-14 the watch was down for an hour behind one push."""
    led = SQLiteLedger()
    led.set_cursor("watch:board", T)
    hour = timedelta(hours=1)
    for rule, pushes in (({"every_h": 6}, 3), ({}, 1)):
        chat = Chat()
        conf = notify.settings({"rules": [{"id": "clock", "when": ["kind_*.silent"], "then": "push", "why": "t", **rule}]})
        for h in range(1, 15):                              # still silent 14 hours on: at 1, 7 and 13 hours
            notify.run([chat], conf, pol, led, T + h * hour, True)
        assert len(chat.got) == pushes and {n.key for n in chat.got} == {f"watch.silent:{T.isoformat()}"}
        for name in led.marks("notify:"):
            led.set_mark(name, None)


# --- the command line's wiring -------------------------------------------------------------------------------------
def team(repo, extra: str) -> None:
    d = repo / ".mandately"
    d.mkdir()
    for n, t in init.answered_files(CLI_PACK, answers(), board_facts()).items():
        (d / n).write_text(t)
    (d / "connections.yml").write_text((d / "connections.yml").read_text() + extra)


def test_mand_watch_runs_its_pass_without_the_source_and_says_so(repo, fake_sources, grafana, monkeypatch, capsys):
    team(repo, ALERTS)
    seen, real = [], watch.run_once

    def spy(*a, **kw):
        seen.append({**kw, "args": a})
        return real(*a, **kw)
    monkeypatch.setattr(watch, "run_once", spy)
    assert cli.main(["-C", str(repo), "watch", "--once", "--unmerged", "--since", "2026-10-12"]) == 0
    io = capsys.readouterr()
    assert "The watch runs without `alerts[0].server`: " in io.err and "HCLOUD_TOKEN" in io.err
    assert "The rest runs, and each pass tries it again." in io.err
    [(source, conf)] = seen[0]["alerts"]
    assert conf.servers is None and source is grafana[0]
    led = SQLiteLedger(local.state_dir(repo) / "rehearsal" / "ledger.db")
    [left] = passes.unconnected(led)
    assert left["where"] == "alerts[0].server" and "HCLOUD_TOKEN" in left["why"]
    assert passes.failing(led) is None and led.cursor("watch:board") is not None       # the pass ran and ended
    assert "Sources the watch could not connect: 1 (`alerts[0].server`" in dashboards.health_text(
        dashboards.health_data(seen[0]["args"][0], led, datetime.now(UTC), 24), "ledger.db")

    monkeypatch.setenv("HCLOUD_TOKEN", "hc_token")
    assert cli.main(["-C", str(repo), "watch", "--once", "--unmerged"]) == 0
    assert seen[1]["alerts"][0][1].servers is not None and passes.unconnected(led) == []
