"""The notify connections are read (STK-3094): connections.yml's `notify:` reaches the watch's pass as its team chat,
`mand health --push` is the pass outside the watch that tells a stopped watch, a broken entry is refused by the file
and the key, and `mand ready` names a chat it cannot read. Against recorded webhook answers (test_notify): no test
touches the network and none holds a live address."""
from __future__ import annotations

import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from mandately import cli
from mandately.adapters import webhook
from mandately.adapters.googlechat import GoogleChatNotify
from mandately.cli import local, ready
from mandately.cli import watch_lines
from mandately.core import notify, watch
from mandately.core.ledger import SQLiteLedger
from mandately.core.queue import Run
from mandately.core.schedule import Job
from mandately.core import schedule as core_schedule

from test_cli import fake_sources, merge_init, repo, sh, write_answers  # noqa: F401 - fixtures
from test_incidents import Board
from test_notify import CHAT_OK, CHAT_REFUSED, CHAT_URL, Hook, an_ask, at, ledger, pol  # noqa: F401 - pol a fixture
from test_ready import env, rules, states, team  # noqa: F401 - team a fixture

NOTIFY = ("notify:\n  kind: googlechat\n  webhook: GOOGLE_CHAT_ALERTS_WEBHOOK\n  writes: true\n"
          "  link: https://board.example/i/{ref}\n"
          "  rules:\n    - {id: clock, when: [kind_*.silent], then: push, why: the watch or a job stopped}\n")


@pytest.fixture
def hook(monkeypatch) -> Hook:
    """The Google Chat space's webhook, in memory: every chat a connections file builds posts to it."""
    h = Hook(CHAT_URL, CHAT_OK, CHAT_REFUSED)
    monkeypatch.setenv("GOOGLE_CHAT_ALERTS_WEBHOOK", CHAT_URL)
    monkeypatch.setattr(webhook, "urllib_transport", lambda m, a, h_, b, timeout: h.answer()(m, a, h_, b))
    return h


def connections(tmp_path: Path, text: str) -> dict:
    (tmp_path / local.CONNECTIONS).write_text("board:\n  kind: multica\n  workspace: wexby\n" + text)
    return local.load_connections(tmp_path)


# --- the section, read --------------------------------------------------------------------------------------------
def test_a_google_chat_section_pushes_a_fixture_ask_on_the_watchs_pass(tmp_path, pol, hook):
    chats, conf = local.connect_notify(connections(tmp_path, NOTIFY))
    [chat] = chats
    assert isinstance(chat, GoogleChatNotify) and chat.variable == "GOOGLE_CHAT_ALERTS_WEBHOOK" and chat.writes
    assert conf.link == "https://board.example/i/{ref}" and [r.id for r in conf.rules] == ["clock"]
    board, led = Board(), SQLiteLedger()
    an_ask(led, "WX-7")
    board.clock = at(0)
    res = watch.run_once(pol, led, board, start=at(-5), now=at(0), chats=chats, notice=conf)
    assert res.notices.pushed == ["googlechat: ask:board:WX-7/asks/e1"]
    assert hook.texts() == ["WX-7 waits for a `go`.\n<https://board.example/i/WX-7|Open WX-7 on your board>"]
    assert watch_lines._done(res) == " 1 notice pushed to your team chat."


def test_no_notify_section_is_no_chat(tmp_path):
    assert local.connect_notify(connections(tmp_path, "")) == ([], notify.Settings())


@pytest.mark.parametrize("section, said", [
    ("notify:\n  webhook: GOOGLE_CHAT_ALERTS_WEBHOOK\n",
     "connections.yml: `notify.kind` names your team chat, slack or googlechat"),
    ("notify: googlechat\n", "connections.yml: `notify.kind` names your team chat"),
    ("notify:\n  kind: teams\n", "connections.yml: `notify.kind` is teams, which this version of Mandately does not "
                                 "connect to."),
    ("notify:\n  kind: googlechat\n  channel: ops\n", "connections.yml: `notify.channel` is not a setting of the "
                                                      "googlechat connection (it takes webhook, writes)"),
    ("notify:\n  kind: googlechat\n  rules:\n    - {id: x, route: drop, why: y}\n",
     "connections.yml: `notify.rules` 1 (x): `route` is push or hold"),
    ("notify:\n  kind: googlechat\n  quiet: {from: \"22:00\"}\n", "connections.yml: `notify.quiet` is {from"),
    ("notify:\n  kind: googlechat\n  webhook: GITHUB_TOKEN\n", "googlechat: `webhook` names the variable on this "
                                                              "machine"),
    ("notify:\n  kind: googlechat\n  webhook: GOOGLE_CHAT_OPS\n", "googlechat: set GOOGLE_CHAT_OPS on this machine to "
                                                                 "your webhook's address."),
])
def test_a_broken_entry_is_refused_by_the_file_and_the_key(tmp_path, monkeypatch, section, said):
    monkeypatch.setenv("GITHUB_TOKEN", CHAT_URL)
    with pytest.raises(local.CliError) as err:
        local.connect_notify(connections(tmp_path, section))
    assert str(err.value).startswith(said), str(err.value)
    assert "fake-token" not in str(err.value)


def test_a_section_whose_kind_is_no_chat_is_refused(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENROUTER_PROVISIONING_KEY", "sk-or-v1-provisioning-made-up")
    with pytest.raises(local.CliError, match=r"`notify.kind` is openrouter, which is not a team chat\. Name slack or "
                                             "googlechat"):
        local.connect_notify(connections(tmp_path, "notify:\n  kind: openrouter\n"))


# --- the watch, from the command line -------------------------------------------------------------------------------
def team_with(repo: Path, extra: str, board_writes: bool = False) -> None:
    """mand init's rules on main, with `extra` added to connections.yml and the board's writes as given."""
    conns = repo / ".mandately" / "connections.yml"
    sh(repo, "git", "checkout", "--quiet", "-B", "chat", "origin/main")
    text = re.sub(r"(?m)^(  writes:) \w+", rf"\1 {str(board_writes).lower()}", conns.read_text(), count=1)
    conns.write_text(text + extra)
    sh(repo, "git", "commit", "--quiet", "-am", "the team chat")
    sh(repo, "git", "push", "--quiet", "origin", "HEAD:main")


def test_the_watch_passes_the_chat_its_rules_and_the_schedules_jobs(repo, fake_sources, hook, monkeypatch):
    """connections.yml's `notify:` on main reaches the watch's pass, with no code change on the team's side (STK-3094:
    the watch passed no chat, so a team's notices were never pushed)."""
    assert cli.main(["-C", str(repo), "init", "--answers", str(write_answers(repo.parent))]) == 0
    merge_init(repo)
    team_with(repo, NOTIFY)
    seen, real = [], watch.run_once

    def spy(*a, **kw):
        seen.append(kw)
        return real(*a, **kw)
    monkeypatch.setattr(watch, "run_once", spy)
    assert cli.main(["-C", str(repo), "watch", "--once", "--since", "2026-10-12"]) == 0
    [kw] = seen
    [chat] = kw["chats"]
    assert isinstance(chat, GoogleChatNotify) and chat.variable == "GOOGLE_CHAT_ALERTS_WEBHOOK"
    assert kw["notice"].link == "https://board.example/i/{ref}" and [r.id for r in kw["notice"].rules] == ["clock"]
    names = [j.name for j in kw["jobs"]]
    assert "notices" in names and "leaks" in names and "watch" not in names     # the stack's verbs are the watch's own
    assert hook.texts() == []                       # the board's writes are off: the watch week pushes nothing


def test_the_watch_stops_on_a_broken_entry_and_names_the_file_and_the_key(repo, fake_sources, capsys):
    assert cli.main(["-C", str(repo), "init", "--answers", str(write_answers(repo.parent))]) == 0
    merge_init(repo)
    team_with(repo, "notify:\n  kind: googlechat\n  rules: {id: prod}\n")
    capsys.readouterr()
    assert cli.main(["-C", str(repo), "watch", "--once", "--since", "2026-10-12"]) == 1
    assert capsys.readouterr().err.startswith("mand watch: connections.yml: `notify.rules` is a list")


# --- the pass outside the watch -----------------------------------------------------------------------------------
def test_mand_health_push_tells_a_stopped_watch_once(repo, fake_sources, hook, capsys):
    assert cli.main(["-C", str(repo), "init", "--answers", str(write_answers(repo.parent))]) == 0
    merge_init(repo)
    team_with(repo, NOTIFY, board_writes=True)
    capsys.readouterr()
    assert cli.main(["-C", str(repo), "health", "--push"]) == 0
    assert capsys.readouterr().out == "No ledger yet, so nothing is pushed. Run mand watch first.\n"
    led = local.open_ledger(local.state_dir(repo))
    stopped = datetime.now(timezone.utc) - timedelta(minutes=40)
    led.set_cursor("watch:board", stopped)          # the watch's last pass, 40 minutes ago, and none since
    assert cli.main(["-C", str(repo), "health", "--push"]) == 0
    out = capsys.readouterr().out
    assert re.fullmatch(r"\d\d:\d\d pushed 1 notice to googlechat, held 0\.\n", out), out
    [text] = hook.texts()
    assert text.startswith(f"The watch last passed at {notify._at(stopped)}. Check that `mand watch` is running.")
    assert cli.main(["-C", str(repo), "health", "--push"]) == 0
    assert "pushed 0 notices" in capsys.readouterr().out and len(hook.texts()) == 1     # once


def test_mand_health_push_holds_its_notices_in_the_adopt_wait_as_the_watchs_pass_does(repo, fake_sources, hook,
                                                                                        capsys):
    """STK-3765 step 3: with the board's writes on and `board.adopt`, the watch's pass holds its notices until the
    owner's `adopt` (lifecycle.yml `writes`, `adopting`), and `mand health --push` pushed them, as it read `writes` and
    the watch week only. It asks the pass's own gate now (core.writing `outside`)."""
    from mandately.core import adoption
    assert cli.main(["-C", str(repo), "init", "--answers", str(write_answers(repo.parent))]) == 0
    merge_init(repo)
    team_with(repo, NOTIFY, board_writes=True)
    conns = repo / ".mandately" / "connections.yml"
    conns.write_text(re.sub(r"(?m)^(  writes: true\b.*)$", r"\1\n  adopt: true", conns.read_text(), count=1))
    sh(repo, "git", "commit", "--quiet", "-am", "adopt")
    sh(repo, "git", "push", "--quiet", "origin", "HEAD:main")
    assert cli.main(["-C", str(repo), "watch", "--once", "--since", "2026-10-12"]) == 0
    led = local.open_ledger(local.state_dir(repo))
    for cursor in ("watch:board", "watch:git"):     # its last pass, 40 minutes ago, and none since
        led.set_cursor(cursor, datetime.now(timezone.utc) - timedelta(minutes=40))
    capsys.readouterr()
    assert cli.main(["-C", str(repo), "health", "--push"]) == 0
    assert capsys.readouterr().out == ("Nothing pushed to googlechat, as in the watch's pass: writes wait for the "
                                       "owner's adopt.\n") and hook.texts() == []
    led.set_mark(adoption.MARK, datetime.now(timezone.utc).isoformat())    # adopted: the pass and this push alike
    assert cli.main(["-C", str(repo), "health", "--push"]) == 0
    assert "pushed 1 notice" in capsys.readouterr().out and len(hook.texts()) == 1


def test_mand_health_push_pushes_nothing_without_a_chat_or_with_the_boards_writes_off(repo, fake_sources, hook,
                                                                                      capsys):
    assert cli.main(["-C", str(repo), "init", "--answers", str(write_answers(repo.parent))]) == 0
    merge_init(repo)
    capsys.readouterr()
    assert cli.main(["-C", str(repo), "health", "--push"]) == 0
    assert capsys.readouterr().out.startswith("No team chat in your rules, so nothing is pushed.")
    team_with(repo, NOTIFY)
    assert cli.main(["-C", str(repo), "watch", "--once", "--since", "2026-10-12"]) == 0
    local.open_ledger(local.state_dir(repo)).set_cursor("watch:board", datetime.now(timezone.utc) - timedelta(hours=1))
    capsys.readouterr()
    assert cli.main(["-C", str(repo), "health", "--push", "--json"]) == 0
    got = json.loads(capsys.readouterr().out)
    assert (got["chats"], got["on"], got["pushed"]) == (["googlechat"], False, []) and hook.texts() == []


def test_the_watch_and_the_pass_outside_it_push_a_silent_job_once_between_them(pol, hook, tmp_path):
    """Both passes give core.notify the schedule's jobs, so neither drops the other's marks: the watch's pass after the
    outside one pushes nothing again, and the next outside pass neither."""
    chats, conf = local.connect_notify(connections(tmp_path, NOTIFY))
    led = ledger()
    jobs = [Job("leaks", "hour", run="mand leaks")]
    led.set_mark("schedule:leaks", Run("leaks", at(-120), at(-120), at(-120) + timedelta(seconds=5), 0).mark())
    board = Board()
    assert notify.run(chats, conf, pol, led, at(0), True, jobs).pushed == \
        ["googlechat: schedule.silent:leaks:" + at(-120).isoformat()]
    board.clock = at(1)
    watch.run_once(pol, led, board, start=at(-5), now=at(1), chats=chats, notice=conf, jobs=jobs)
    assert notify.run(chats, conf, pol, led, at(2), True, jobs).pushed == []
    assert len(hook.texts()) == 1


def test_the_default_schedule_runs_the_pass_outside_the_watch():
    from mandately.core import policy, schedule
    [job] = [j for j in schedule.load(policy.DEFAULT_PACK) if j.name == "notices"]
    assert (job.run, job.every) == ("mand health --push", "5 minutes")
    assert job in core_schedule.jobs_watched(policy.DEFAULT_PACK)       # outside the stack: the schedule runs it


# --- mand ready ---------------------------------------------------------------------------------------------------
def ready_with(team: Path, tmp_path: Path, section: str):
    rules(team)
    conns = team / ".mandately" / "connections.yml"
    conns.write_text(conns.read_text() + section)
    sh(team, "git", "commit", "--quiet", "-am", "the team chat")
    sh(team, "git", "push", "--quiet", "origin", "HEAD:main")
    e = env(tmp_path)
    board_and_git = e.build
    e.build = lambda section, cfg, extra=None: (local.build_adapter(section, cfg) if section == "notify"
                                                else board_and_git(section, cfg, extra))
    return {p.key: p for p in ready.check(team, tmp_path / "state", e)}


def test_mand_ready_names_a_chat_it_cannot_read(team, tmp_path, monkeypatch):
    monkeypatch.delenv("GOOGLE_CHAT_ALERTS_WEBHOOK", raising=False)
    by = ready_with(team, tmp_path, NOTIFY)
    assert (by["chat"].state, by["chat"].detail) == (
        "missing", "googlechat: set GOOGLE_CHAT_ALERTS_WEBHOOK on this machine to your webhook's address")
    assert "~/.config/mandately/env" in by["chat"].fix
    assert list(by).index("chat") == list(by).index("schedule") + 1
    assert "First missing: the team chat." in ready.text(list(by.values()))


def test_mand_ready_names_a_mistake_in_the_chats_rules(team, tmp_path, monkeypatch):
    monkeypatch.setenv("GOOGLE_CHAT_WEBHOOK_URL", CHAT_URL)
    by = ready_with(team, tmp_path, "notify:\n  kind: googlechat\n  link: board.example/{ref}\n")
    assert by["chat"].state == "missing" and by["chat"].detail.startswith("connections.yml: `notify.link` is your")
    assert by["chat"].fix == "Fix it by pull request, then run mand ready again."


def test_mand_ready_reads_a_chat_and_pushes_nothing(team, tmp_path, monkeypatch, hook):
    by = ready_with(team, tmp_path, NOTIFY)
    assert (by["chat"].state, by["chat"].detail) == (
        "ok", "googlechat, with the webhook's address in GOOGLE_CHAT_ALERTS_WEBHOOK")
    assert hook.texts() == []
    by = ready_with(team, tmp_path, NOTIFY.replace("writes: true", "writes: false"))
    assert by["chat"].state == "later" and by["chat"].detail.endswith("it pushes once its `writes` is true")


def test_mand_ready_has_no_chat_piece_without_a_section(team, tmp_path):
    rules(team)
    assert "chat" not in states(ready.check(team, tmp_path / "state", env(tmp_path)))
