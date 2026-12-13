# SPDX-License-Identifier: BUSL-1.1
"""The page runs apart from the watch (STK-4709): the stack's compose gives it a service of its own on port 8780 that
stops in seconds, and the watch runs without it; the watch reads no screen after a pass (STK-4782) and only says in
read_store that its pass moved the ledger (core.reads `Keeper.passed`), which reaches the page's open streams
(`Keeper.follow`), and a screen the page shows, asked for again then, is read by the page as of the ledger's new
position; and the page's end, even with a write of its own waiting on the pass's lock, never stops a pass nor the
watch."""
from __future__ import annotations

import os
import re
import signal
import socket
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

import pytest
import yaml

from mandately import cli
from mandately.cli import admin as admin_cli, events as events_cli, local
from mandately.cli import watch as watch_cli
from mandately.core import reads
from mandately.core.ledger import Row, SQLiteLedger
from stack_page import NOT_SCREENS
from test_page_reads import _open, _until
from test_signin import ENV, call, multica, repo, sign_in  # noqa: F401

ROOT = Path(__file__).resolve().parents[1]
COMPOSE = yaml.safe_load((ROOT / "deploy" / "compose.yml").read_text())
SERVICES = COMPOSE["services"]


def _seconds(text: str) -> float:
    m = re.fullmatch(r"(\d+)(s|m)", str(text))
    assert m, text
    return int(m[1]) * (60 if m[2] == "m" else 1)


# --- the compose mand up writes ----------------------------------------------------------------------------------
def test_the_page_is_a_service_of_its_own_on_8780_that_stops_in_seconds_and_the_watch_runs_without_it():
    page, watch = SERVICES["page"], SERVICES["mandately"]
    assert page["command"] == ["page", "0.0.0.0:8780"]
    assert page["ports"] == ["127.0.0.1:${MANDATELY_PORT:-8780}:8780"]
    assert _seconds(page["stop_grace_period"]) <= 10 and page["init"] is True
    assert watch["command"] == ["watch", "--page-reads"] and "--ui" not in " ".join(watch["command"])
    assert "ports" not in watch                                   # 8780 is the page's now
    assert _seconds(watch["stop_grace_period"]) == 15 * 60       # the pass in hand still ends first (STK-3350)
    # what the page reads and holds is the watch's: its clone, its state, its ledger, its settings and keys' file
    assert {"mandately_state:/state", "mandately_rules:/work"} <= set(page["volumes"])
    assert page["environment"] == watch["environment"] and page["env_file"] == watch["env_file"]
    assert page["depends_on"]["mandately"] == {"condition": "service_started"}
    assert "/state/waiting-page" in page["healthcheck"]["test"][-1]
    assert local.carried_services(COMPOSE) == local.ENV_FILES     # connections.env stays the watch's to write
    entry = (ROOT / "deploy" / "entrypoint.sh").read_text()
    assert re.search(r'^  page\) exec mand -C "\$repo" page --state /state "\$@"', entry, re.M)
    assert 'if [ "$verb" = page ]; then\n  until [ -d "$repo/.git" ]' in entry      # it never clones the rules


def test_mand_up_writes_the_page_beside_the_watch_with_what_the_watch_holds():
    from mandately.cli import up as up_cli
    carried = up_cli.Carried(mounts={"mandately": ["/home/ann/app.pem"], "dashboards": ["/home/ann/app.pem"]},
                             groups={"mandately": ["1000"]})
    doc = yaml.safe_load(up_cli.override(up_cli.Multica("multica", "multica-backend-1", "multica_default", 8080),
                                         carried))
    assert doc["services"]["page"] == doc["services"]["mandately"]
    assert doc["services"]["page"]["volumes"] == ["/home/ann/app.pem:/home/ann/app.pem:ro"]
    assert "page" in up_cli.SERVICES and up_cli.SERVICES.index("page") > up_cli.SERVICES.index("mandately")
    assert cli.parser().parse_args(["watch", "--page-reads"]).page_reads is True
    assert cli.parser().parse_args(["page", "0.0.0.0:8780", "--state", "/state"]).address == "0.0.0.0:8780"


# --- the watch's word after a pass reaches the page ----------------------------------------------------------------
def _keeper(clock: list[float] | None = None) -> reads.Keeper:
    t = clock or [0.0]
    return reads.Keeper(clock=lambda: datetime.fromtimestamp(1_800_000_000 + t[0], timezone.utc))


def _put(led, key: str = "WX-1") -> None:
    now = datetime.now(timezone.utc)
    led.put(Row(id=f"board:{key}", kind="request", state="in_progress", opened=now, updated=now))


def test_follow_tells_each_pass_the_watch_said_once_and_no_screen(tmp_path):
    led = SQLiteLedger(tmp_path / "ledger.db")
    reads.ensure(led)
    t = [0.0]
    watch_side, page_side, told = _keeper(t), _keeper(t), []
    page_side.listeners.append(lambda k, a: told.append(k))
    assert watch_side.passed(led, "v1") is True
    assert page_side.follow(led) is False and told == []          # the first call notes where it stands
    t[0] += 1
    assert watch_side.passed(led, "v1") is False                  # nothing moved: nothing said
    _put(led)
    t[0] += 1
    assert watch_side.passed(led, "v1") is True                   # the pass moved the ledger
    assert page_side.follow(led) is True and told == [reads.PASSED]
    assert page_side.follow(led) is False                          # once
    t[0] += 1
    assert watch_side.passed(led, "v2") is True                   # a merge of the rules, with no row moved
    assert page_side.follow(led) is True and told == [reads.PASSED, reads.PASSED]
    page_side.keep(led, "inbox", "v1", 1, page_side.clock(), {"n": 3})
    assert told[-1] == "inbox" and page_side.follow(led) is False  # its own screen was told by `keep`, never again


def test_a_page_started_before_the_first_pass_hears_that_pass(tmp_path):
    """STK-4782: a page that follows a new stack before its first pass, with no read_store yet, has heard no pass; the
    first pass, which makes read_store and says it moved the ledger, is told once."""
    led = SQLiteLedger(tmp_path / "ledger.db")
    assert "read_store" not in reads._tables(led)
    t = [0.0]
    watch_side, page_side, told = _keeper(t), _keeper(t), []
    page_side.listeners.append(lambda k, a: told.append(k))
    assert page_side.follow(led) is False and page_side.heard == ""           # nothing there: no pass heard
    assert page_side.follow(led) is False and told == []                      # still none, and no error
    _put(led)
    assert watch_side.passed(led, "v1") is True                               # the first pass makes read_store
    assert page_side.follow(led) is True and told == [reads.PASSED]
    assert page_side.follow(led) is False and told == [reads.PASSED]          # once


def test_the_page_reads_its_snapshot_as_it_starts_before_anyone_asks(tmp_path, monkeypatch):
    """STK-5468: the page's follow reads the ledger whole first (`Keeper.advance`), so the first screen after a restart
    moves the snapshot on by the feed and never reads the ledger whole in the request."""
    led = SQLiteLedger(tmp_path / "ledger.db")
    reads.ensure(led)
    _put(led)
    keeper, whole = reads.Keeper(), []
    real = reads.read
    monkeypatch.setattr(reads, "read", lambda *a, **k: whole.append(1) or real(*a, **k))
    threading.Thread(target=watch_cli._follow, args=(keeper, lambda: SQLiteLedger(tmp_path / "ledger.db"),
                                                     lambda _: None), daemon=True).start()
    end = time.monotonic() + 10
    while keeper.snap is None and time.monotonic() < end:
        time.sleep(0.05)
    assert whole == [1] and keeper.snap.get("board:WX-1") is not None
    keeper.screen(led, "count", "v", lambda snap, now: {"n": len(list(snap.rows()))})
    assert whole == [1]                                     # the first screen read no ledger whole


def _page(repo: Path, state: Path, env: dict, opened):
    """The stack's page apart from the watch, as `mand page` runs it: its server, and its follow of the watch's word
    after a pass, with nothing shared with the watch but the ledger."""
    srv = admin_cli.serve_team(repo, state / "ui-rules", "127.0.0.1:0", env, announce=lambda _: None, ledger=opened)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    threading.Thread(target=watch_cli._follow, args=(srv.keeper, opened, lambda _: None), daemon=True).start()
    return srv


def _settled(srv) -> None:
    """The page's own reads so far done, and noted by its follow."""
    page_reads, end = -1, time.monotonic() + 30.0
    while page_reads != srv.keeper.reads and time.monotonic() < end:
        page_reads = srv.keeper.reads
        srv.keeper.settle()
        time.sleep(1.0)


def _ats(led) -> dict[str, str]:
    return {k: a for k, a in led.db.execute("SELECT key, at FROM read_store").fetchall()
            if k not in NOT_SCREENS and not k.startswith(reads.ASIDE)}


def test_a_pass_the_watch_said_reaches_an_open_stream_and_the_screen_asked_again_is_read_as_of_the_new_position(  # noqa: F811
        repo, tmp_path, multica, monkeypatch):
    """Two keepers on one ledger, as the two services have: the page's server and the watch's word after a pass, with
    nothing shared but the ledger. The page's stream hears of the pass within a few seconds and the page reads nothing
    for it; the screen the page shows, asked for again then (Flows > Pull requests), is read as of the ledger's new
    position, and one
    nobody asks for (Spend) is not read at all (STK-4782)."""
    monkeypatch.setattr(events_cli, "BEAT", 0.3)
    monkeypatch.setattr(reads, "POLL", 0.1)
    state = tmp_path / "state"
    state.mkdir()
    env = {**ENV, "MULTICA_SERVER_URL": multica.url}
    opened = lambda: SQLiteLedger(state / "ledger.db")  # noqa: E731
    srv = _page(repo, state, env, opened)
    try:
        h, _ = sign_in(srv, "tok-ann")
        for route in ("/api/flows-pull-requests", "/api/spend"):
            status, _, data = call(srv, "GET", route, headers=h)
            assert status == 200, data
        _settled(srv)
        s = _open(srv, h)
        led = opened()
        before = _ats(led)
        assert {"flows-pull-requests", "spend"} <= set(before)
        page_reads = srv.keeper.reads
        _put(led)                                                 # the pass's change
        began = time.monotonic()
        assert reads.Keeper().passed(led, "v1") is True           # the watch's word after its pass
        got = _until(s, b'"moved"', timeout=5.0)
        assert time.monotonic() - began < 5.0 and b'"/api/flows-pull-requests"' in got   # a read the pass touched
        time.sleep(3 * reads.POLL)
        assert srv.keeper.reads == page_reads and _ats(led) == before    # the page read nothing for it
        status, _, prs = call(srv, "GET", "/api/flows-pull-requests", headers=h)    # the page asks again for it
        assert status == 200 and prs["as_of"] != before["flows-pull-requests"] and prs["reading"] is False   # read then
        mark, = led.db.execute("SELECT mark FROM read_store WHERE key = 'flows-pull-requests'").fetchone()
        assert mark == reads.position(led) and srv.keeper.reads == page_reads + 1     # as of the new position
        assert _ats(led)["spend"] == before["spend"]              # nobody asked again: not read
        led.db.close()
        s.close()
    finally:
        srv.shutdown()
        srv.server_close()


def test_the_watch_as_compose_runs_it_reads_no_screen_and_says_its_pass_to_the_page_apart(repo, tmp_path,  # noqa: F811
                                                                                         multica, monkeypatch):
    """`mand watch --page-reads`, as deploy/compose.yml runs it, for one pass that changed the ledger: it ends 0 having
    read no screen, with `passed` in read_store at the feed's position, and the page apart from it, sharing the
    ledger only, hears the pass once and reads nothing until it is asked (STK-4782)."""
    monkeypatch.setattr(reads, "POLL", 0.1)
    state = tmp_path / "state"
    state.mkdir()
    env = {**ENV, "MULTICA_SERVER_URL": multica.url}
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    opened = lambda: SQLiteLedger(state / "ledger.db")  # noqa: E731
    srv = _page(repo, state, env, opened)                         # the page, started before the pass
    try:
        h, _ = sign_in(srv, "tok-ann")
        assert call(srv, "GET", "/api/flows", headers=h)[0] == 200     # Flows open on the page
        _settled(srv)
        led = opened()
        before, told = _ats(led), []
        srv.keeper.listeners.append(lambda k, a: told.append(k))
        page_reads = srv.keeper.reads
        _put(led)                                                 # the pass's change
        in_pass, go_on = threading.Event(), threading.Event()
        go_on.set()
        t, res = _watch_once(repo, state, monkeypatch, in_pass, go_on)
        t.join(120)
        assert in_pass.is_set() and res == [0]
        (mark,) = led.db.execute("SELECT mark FROM read_store WHERE key = ?", (reads.PASSED,)).fetchone()
        assert mark == reads.position(led)
        end = time.monotonic() + 5.0
        while reads.PASSED not in told and time.monotonic() < end:
            time.sleep(0.1)
        time.sleep(3 * reads.POLL)
        assert told == [reads.PASSED]                             # once, and no screen
        assert _ats(led) == before and srv.keeper.reads == page_reads    # nobody read a screen for it
        led.db.close()
    finally:
        srv.shutdown()
        srv.server_close()


# --- the page's end never stops a pass ------------------------------------------------------------------------------
HOLDER = """
import sys, time
from pathlib import Path
from mandately.cli.watch import _PassLock
with _PassLock(Path(sys.argv[1])):          # a Propose on the page, waiting on or holding the pass's lock
    print("held", flush=True)
    time.sleep(600)
"""


def _python(*args: str, **kw) -> subprocess.Popen:
    env = {**os.environ, "PYTHONPATH": str(ROOT / "src") + os.pathsep + os.environ.get("PYTHONPATH", "")}
    return subprocess.Popen([sys.executable, *args], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, **kw)


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _watch_once(repo: Path, state: Path, monkeypatch, in_pass: threading.Event, go_on: threading.Event):
    """`mand watch --page-reads --once`, the stack's watch for one pass, in a thread, its pass (core.watch `run_once`)
    held until `go_on`: (the thread, [its exit code] once it ends, after its word that the pass moved the ledger)."""
    from mandately.core import watch as core_watch
    from mandately.core.watch import PassResult
    monkeypatch.setattr(local, "connect", lambda *a, **k: (None, None))

    def run_once(*a, **k):
        in_pass.set()
        assert go_on.wait(30)
        return PassResult()
    monkeypatch.setattr(core_watch, "run_once", run_once)
    out: list = []
    t = threading.Thread(target=lambda: out.append(cli.main(["-C", str(repo), "watch", "--page-reads", "--once",
                                                            "--state", str(state)])), daemon=True)
    t.start()
    return t, out


def test_a_page_stopped_while_a_pass_runs_stops_in_seconds_and_the_pass_ends_as_it_would(repo, tmp_path, multica,  # noqa: F811
                                                                                      monkeypatch):
    state = tmp_path / "state"
    state.mkdir()
    port = _free_port()
    monkeypatch.setenv("MULTICA_SERVER_URL", multica.url)
    page = _python("-m", "mandately.cli", "-C", str(repo), "page", f"127.0.0.1:{port}", "--state", str(state))
    try:
        end = time.monotonic() + 60
        while time.monotonic() < end:
            try:
                socket.create_connection(("127.0.0.1", port), 1).close()
                break
            except OSError:
                assert page.poll() is None, page.stdout.read()
                time.sleep(0.2)
        else:
            pytest.fail("the page did not listen")
        in_pass, go_on = threading.Event(), threading.Event()
        t, res = _watch_once(repo, state, monkeypatch, in_pass, go_on)
        assert in_pass.wait(30)                                   # a pass in hand, holding the pass's lock
        began = time.monotonic()
        page.send_signal(signal.SIGTERM)                          # docker compose restart page
        page.wait(15)
        assert time.monotonic() - began < 5.0
        go_on.set()                                               # the pass ends as it would have
        t.join(60)
        assert res == [0]
    finally:
        if page.poll() is None:
            page.kill()
            page.wait()


def test_a_page_ended_with_a_write_waiting_on_the_pass_lets_the_lock_go_and_the_watch_goes_on(repo, tmp_path,  # noqa: F811
                                                                                              multica, monkeypatch):
    state = tmp_path / "state"
    state.mkdir()
    monkeypatch.setenv("MULTICA_SERVER_URL", multica.url)
    holder = _python("-c", HOLDER, str(state))                    # a Propose the page holds when it is stopped
    try:
        assert holder.stdout.readline().strip() == "held"
        in_pass, go_on = threading.Event(), threading.Event()
        go_on.set()
        t, res = _watch_once(repo, state, monkeypatch, in_pass, go_on)
        time.sleep(0.5)
        assert not in_pass.is_set()                               # the pass waits for the page's write, never beside it
        holder.send_signal(signal.SIGTERM)
        holder.wait(15)
        assert in_pass.wait(10)                                   # the page's end lets the lock go: the pass runs
        t.join(60)
        assert res == [0]
    finally:
        if holder.poll() is None:
            holder.kill()
            holder.wait()
