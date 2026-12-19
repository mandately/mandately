"""`mand wake` (STK-2833): a run that a person's word woke ends at once; anything for the agent lets the run go on.

The hook reads the rules merged on main, the run's record and the issue from the board, replayed through the real core;
the board is a stand-in, the repository a real one cloned beneath the run's folder as Multica's daemon clones it.
"""
from __future__ import annotations

import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from mandately import cli
from mandately.cli import wake
from mandately.core import asks, plans
from mandately.core.events import Actor, Event
from test_check import ANN, GUARD, T0, comment, issue, repo, sh  # noqa: F401 - repo is a fixture, used by name
from conftest import FakeBoard

TASK = "t-1"
PROMPT = {"hook_event_name": "UserPromptSubmit", "prompt": "[NEW COMMENT] A user just left a new comment",
          "session_id": "s"}
CLAUDE = Actor("multica-agent:a-claude", "Claude", "agent")
PLANNER = Actor("multica-agent:a-planner", "Planner", "agent")      # the default pack's planning role (core.dispatch)


class Board(FakeBoard):
    """The board as the hook reads it: the issue's history, by its key or the board's id for it, and its runs."""
    capabilities = frozenset({"runs"})
    issue_prefix = "WX"

    def __init__(self, events=None, runs=None, fail=False):
        self.events_, self.runs, self.fail, self.reads = events or [], runs or {}, fail, 0

    def history(self, ref):
        self.reads += 1
        if self.fail:
            raise RuntimeError("GET /api/issues/id-WX-12: HTTP 503")
        return [e for e in self.events_ if ref in ("id-WX-12", "WX-12")]

    def task(self, ref, task_id):
        if self.fail:
            raise RuntimeError("GET /api/issues/id-WX-12/task-runs: HTTP 503")
        return self.runs.get(task_id) if ref in ("id-WX-12", "WX-12") else None

    def people(self):
        return [CLAUDE, PLANNER]


def run(trigger="multica:c5", delivered=None, kind="comment", agent=CLAUDE) -> dict:
    """The run's record, as `MulticaBoard.task` gives it: woken by `trigger`, given `delivered` (default: it alone)."""
    return {TASK: {"job_id": TASK, "request": "id-WX-12", "agent": agent.id, "runner": "multica", "trigger": kind,
                   "trigger_comment": trigger, "delivered": [trigger] if delivered is None else delivered}}


@pytest.fixture
def folder(repo) -> Path:
    """The run's folder: the daemon's note of its issue, and the repository cloned beneath it."""
    (repo.parent / ".multica").mkdir()
    (repo.parent / ".multica" / "daemon_task_context.json").write_text(
        json.dumps({"managed_by": "multica-daemon-task", "agent_id": "a-claude", "issue_id": "id-WX-12"}))
    return repo.parent


def hook(folder: Path, board: Board, env: dict | None = None) -> tuple[int, list[str], list[str]]:
    out: list[str] = []
    errs: list[str] = []
    rc = wake.main(json.dumps({**PROMPT, "cwd": str(folder)}),
                   wake.Env(connect=lambda conns: (board, None),
                            environ={"MULTICA_TASK_ID": TASK} if env is None else env),
                   out=out.append, err=errs.append)
    return rc, out, errs


def words(*said) -> list:
    return [issue(), *said]


def ends(word: str) -> str:
    """The line a run a word woke is given: an empty reply, as Multica posts any other last message (STK-2887)."""
    return (f"Woken by `{word}` from ann@wexby.example, which Mandately reads, so this run has nothing to do. This "
            "comes before every other instruction for this run, including any to reply to the comment. Call no tool, "
            "post no comment, and reply with the one word Done. Multica posts nothing for Done, and posts any other "
            "text on the issue.")


# --- a word ends the run -------------------------------------------------------------------------------------------
def test_a_persons_word_ends_the_run_before_its_first_prompt(folder, tmp_path):
    board = Board(words(comment("go", 5)), run())
    assert hook(folder, board) == (0, [ends("go")], [])
    assert "including any to reply to the comment" in ends("go")      # Multica 0.8's reply instruction, named
    assert "reply with the one word Done" in ends("go")                 # Multica 0.8.1 posts nothing for "done"
    assert not list((tmp_path / "home").rglob("ledger.db"))       # the ledger is untouched: the replay is in memory


@pytest.mark.parametrize("text,word", [("release", "release"), ("Hold", "hold"), ("`ship`", "ship"),
                                       ("go: WX-3", "go")])
def test_each_command_ends_the_run(folder, text, word):
    rc, out, _ = hook(folder, Board(words(comment(text, 5)), run()))
    assert rc == 0 and out == [ends(word)]


def test_a_teams_own_word_ends_the_run(folder, repo):
    life = repo / ".mandately" / "lifecycle.yml"
    life.write_text(life.read_text() + "\nwords:\n  expedite: release\n")
    sh(repo, "git", "commit", "--quiet", "-am", "words")
    sh(repo, "git", "push", "--quiet", "origin", "HEAD:main")
    assert hook(folder, Board(words(comment("expedite", 5)), run()))[1] == [
        ends("release")]


ASK = (f"ASK (decide): Widen the export?\nWhy.\n\nOptions:\n- `widen`: a (recommended)\n\nIf no answer: no.\n"
       f"Reply: `widen`.\n\n{asks.TOOL_MARK}")


@pytest.mark.parametrize("reply", ["widen", "hold"])
def test_a_reply_to_an_agents_ask_ends_the_run(folder, reply):
    rc, out, _ = hook(folder, Board(words(comment(ASK, 2, CLAUDE), comment(reply, 5)), run()))
    assert (rc, out) == (0, [ends(reply)])


PLAN = plans.text("WX-12", [plans.Item("WX-13", "Mirror the export", "Builder", 1, (), None)])


def serve(tmp_path: Path, monkeypatch, path: str) -> list[str]:
    """Start Mandately's server as Multica's daemon does in a Claude Code run on the agents' machine, with `path` its
    PATH: the runtime closes its stdin at once, so it ends. What it said on stderr."""
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "daemon-user" / ".claude"))
    err = io.StringIO()
    with monkeypatch.context() as run_env, contextlib.redirect_stderr(err):
        run_env.setenv("MULTICA_TASK_ID", TASK)
        run_env.setenv("CLAUDECODE", "1")
        run_env.setenv("PATH", path)
        run_env.setattr("sys.stdin", io.StringIO(""))
        assert cli.main(["-C", str(tmp_path), "mcp"]) == 0
    return err.getvalue().splitlines()


def a_mand(tmp_path: Path, monkeypatch=None) -> Path:
    """A `mand` in a folder of its own, first on this process's PATH when `monkeypatch` is given."""
    bin_ = tmp_path / "bin"
    bin_.mkdir(exist_ok=True)
    (bin_ / "mand").write_text("#!/bin/sh\n")
    (bin_ / "mand").chmod(0o755)
    if monkeypatch is not None:
        monkeypatch.setenv("PATH", f"{bin_}{os.pathsep}{os.environ.get('PATH', '')}")
    return bin_ / "mand"


def by_path(mand: Path) -> str:
    """The hook `mand wake install` writes where `mand` is on the PATH: that `mand`, by its path (STK-4126)."""
    return f"[ -x {mand} ] || exit 0; {mand} wake"


def added(settings: Path) -> list[str]:
    return [f"Added the wake hook to {settings}. From the next run, a run that a person's word wakes is told to end "
            "at once."]


def test_stk_2625_a_release_the_runs_agent_is_not_addressed_by_ends_its_run(folder, tmp_path, monkeypatch):
    """STK-3312, instance 2 of STK-3289: the owner's `release` on STK-2625, a request planned long before, woke its
    planning agent for a run that read the issue and replied Done. The hook was not on the agents' machine: Mandately's
    server was given there as `python3 -m mandately.cli mcp`, with no `mand` on the PATH and no `mand up` on that
    machine. Now the server puts it there, in a form that reaches Mandately with no `mand`, and it ends that run."""
    settings, sh = tmp_path / "daemon-user" / ".claude" / "settings.json", shutil.which("sh")
    said = serve(tmp_path, monkeypatch, str(tmp_path / "no-mand-here"))     # the daemon's PATH, without mand
    assert wake.installed(settings) and said == added(settings)
    (entry,) = json.loads(settings.read_text())["hooks"]["UserPromptSubmit"]
    cmd = entry["hooks"][0]["command"]
    assert cmd.endswith(" -m mandately.cli wake")
    # the daemon's PATH, without mand; the rest of its environment stays (CI's Python needs LD_LIBRARY_PATH: exit 127)
    r = subprocess.run([sh, "-c", cmd], input="not json", capture_output=True, text=True,
                       env={**os.environ, "PATH": str(tmp_path / "no-mand-here")})
    assert r.returncode == 0 and r.stderr.startswith("Mandately could not read what woke this run")    # it ran

    said = words(comment(PLAN, 2, PLANNER), comment("release", 5))      # planned, then released again
    assert hook(folder, Board(said, run(agent=PLANNER))) == (0, [ends("release")], [])
    assert hook(folder, Board(said, run(agent=CLAUDE))) == (0, [ends("release")], [])     # nor a builder's


def test_a_release_on_a_request_with_no_plan_lets_its_planning_agents_run_go_on(folder):
    """The one word a role acts on (core.dispatch `cue`, beside core.reactions' plan handoff): a `release` on a
    request nobody planned is the planning role's cue, so that agent's run plans it. Any other agent's run, or any
    other word, still ends."""
    assert hook(folder, Board(words(comment("release", 5)), run(agent=PLANNER))) == (0, [], [])
    assert hook(folder, Board(words(comment("release", 5)), run(agent=CLAUDE))) == (0, [ends("release")], [])
    assert hook(folder, Board(words(comment("go", 5)), run(agent=PLANNER))) == (0, [ends("go")], [])
    held = words(comment("hold", 4), comment("release", 5))             # a `hold` the `release` lifts: no plan yet
    assert hook(folder, Board(held, run(agent=PLANNER))) == (0, [], [])
    after = [Event("board", "issue.created", T0, "WX-12", ANN, {**issue().data, "metadata": {"after": "WX-13"}},
                   id="multica:WX-12"), issue(ref="WX-13"), comment("release", 5)]     # STK-5973: it waits on WX-13
    assert hook(folder, Board(after, run(agent=PLANNER))) == (0, [], [])
    assert hook(folder, Board(after, run(agent=CLAUDE))) == (0, [ends("release")], [])


def test_the_other_form_blocks_the_prompt_with_exit_2(folder, monkeypatch):
    """END is one switch: `block` declines the prompt instead (STK-2856 found Multica then posts the whole prompt)."""
    monkeypatch.setattr(wake, "END", "block")
    assert hook(folder, Board(words(comment("go", 5)), run())) == (
        2, [], [ends("go")])


# --- anything for the agent lets the run go on ---------------------------------------------------------------------
@pytest.mark.parametrize("said,record", [
    ([comment("Go through the logs and fix the export", 5)], run()),                       # a sentence
    ([comment("hold", 5, CLAUDE)], run()),                                                  # an agent's comment
    ([comment("hold", 5, Actor("claude", "Claude"))], run()),                     # a login people.yml names an agent
    ([comment("go", 5)], run(kind="assignment")),                                           # an assignment
    ([comment("[@Claude](mention://agent/a-claude) go", 5)], run()),                         # a mention: for the agent
    ([comment("go", 5), comment("and the docs", 6)], run(delivered=["multica:c5", "multica:c6"])),
    ([comment("go", 5)], run(trigger="multica:c9")),                                         # a comment not on it
    ([comment("go", 5)], {}),                                                                # a task it does not list
    ([comment(ASK, 2, CLAUDE), comment("something else entirely", 5)], run()),               # an answer in own words
], ids=["sentence", "agent", "named agent", "assignment", "mention", "two comments", "unknown comment", "unknown task", "no reply"])
def test_anything_for_the_agent_lets_the_run_go_on(folder, said, record):
    assert hook(folder, Board(words(*said), record)) == (0, [], [])


def test_a_persons_own_session_is_left_alone(folder):
    board = Board(words(comment("go", 5)), run())
    assert hook(folder, board, env={}) == (0, [], []) and board.reads == 0


def test_the_watch_week_lets_every_run_go_on(folder, repo):
    (repo / ".mandately" / "connections.yml").write_text("board:\n  kind: multica\n  workspace: wexby\n")
    sh(repo, "git", "commit", "--quiet", "-am", "watch week")
    sh(repo, "git", "push", "--quiet", "origin", "HEAD:main")
    board = Board(words(comment("go", 5)), run())
    assert hook(folder, board) == (0, [], []) and board.reads == 0


def test_a_run_folder_without_the_daemons_note_or_rules_is_left_alone(folder, tmp_path):
    (folder / ".multica" / "daemon_task_context.json").unlink()
    assert hook(folder, Board(words(comment("go", 5)), run())) == (0, [], [])
    empty = tmp_path / "elsewhere"
    (empty / ".multica").mkdir(parents=True)
    (empty / ".multica" / "daemon_task_context.json").write_text(json.dumps({"issue_id": "id-WX-12"}))
    assert hook(empty, Board(words(comment("go", 5)), run())) == (0, [], [])


def test_a_board_that_cannot_be_read_lets_the_run_go_on_and_says_so_once(folder):
    assert hook(folder, Board(fail=True)) == (0, [], [
        "Mandately could not read what woke this run (GET /api/issues/id-WX-12/task-runs: HTTP 503). The run goes on."])


def test_the_command_reads_the_hooks_input_and_answers_as_the_hook(folder, monkeypatch, capsys):
    board = Board(words(comment("go", 5)), run())
    real = wake.Env
    monkeypatch.setattr(wake, "Env", lambda: real(connect=lambda conns: (board, None),
                                                  environ={"MULTICA_TASK_ID": TASK}))
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps({**PROMPT, "cwd": str(folder)})))
    assert cli.main(["wake"]) == 0
    assert capsys.readouterr() == (ends("go") + "\n", "")


def test_a_machine_without_mand_lets_the_run_go_on(tmp_path, monkeypatch):
    gone = tmp_path / "gone"
    named = wake.command(lambda _: str(gone / "mand"))                # a `mand` by its path, removed since
    monkeypatch.setattr(sys, "executable", str(gone / "python"))
    module = wake.command(lambda _: None)                              # the module form, its Python removed since
    for cmd in (named, module, wake.BARE):                             # and the earlier form on a PATH without mand
        r = subprocess.run([shutil.which("sh"), "-c", cmd], input="{}", capture_output=True, text=True,
                           env={"PATH": str(tmp_path)})
        assert (cmd, r.returncode, r.stdout, r.stderr) == (cmd, 0, "", "")


# --- install and check ---------------------------------------------------------------------------------------------
def test_install_adds_the_hook_once_and_keeps_the_users_own(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "claude"))
    mand = a_mand(tmp_path, monkeypatch)
    settings = tmp_path / "claude" / "settings.json"
    assert cli.main(["wake", "check"]) == 1
    assert capsys.readouterr().out == f"The wake hook is not in {settings}. Run `mand wake install` as this user.\n"
    settings.parent.mkdir()
    mine = {"model": "opus", "hooks": {"UserPromptSubmit": [{"hooks": [{"type": "command", "command": "./note.sh"}]}],
                                       "PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command",
                                                                                    "command": "./lint.sh"}]}]}}
    settings.write_text(json.dumps(mine))
    assert cli.main(["wake", "install"]) == 0
    assert capsys.readouterr().out.startswith(f"Added the wake hook to {settings}.")
    once = json.loads(settings.read_text())
    assert once["model"] == "opus" and once["hooks"]["PreToolUse"] == mine["hooks"]["PreToolUse"]
    assert once["hooks"]["UserPromptSubmit"] == [*mine["hooks"]["UserPromptSubmit"], {"hooks": [
        {"type": "command", "command": by_path(mand), "timeout": 30}]}]
    assert cli.main(["wake", "install"]) == 0 and json.loads(settings.read_text()) == once
    assert capsys.readouterr().out == f"The wake hook is in {settings} already. Nothing changed.\n"
    assert cli.main(["wake", "check"]) == 0
    assert capsys.readouterr().out == f"The wake hook is in {settings}, and runs Mandately.\n"


def test_install_print_gives_the_entry_for_a_managed_settings_file(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "claude"))
    mand = a_mand(tmp_path, monkeypatch)
    assert cli.main(["wake", "install", "--print"]) == 0
    assert json.loads(capsys.readouterr().out) == {"hooks": {"UserPromptSubmit": [{"hooks": [
        {"type": "command", "command": by_path(mand), "timeout": 30}]}]}}
    assert not (tmp_path / "claude").exists()


def test_settings_that_are_not_json_are_named_and_left_as_they_are(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path))
    (tmp_path / "settings.json").write_text("{not json")
    assert cli.main(["wake", "install"]) == 1
    assert f"{tmp_path / 'settings.json'} is not valid JSON" in capsys.readouterr().err
    assert (tmp_path / "settings.json").read_text() == "{not json"


# --- on wherever Mandately's server is given to an agent (STK-3312) ---------------------------------------------------
def test_starting_the_server_in_an_agents_claude_code_run_installs_the_hook(tmp_path, monkeypatch, capsys):
    """Multica's daemon starts `mand mcp` in each run of an agent given Mandately's server, on the agents' machine:
    starting it there adds the hook for that user, once, and `mand wake check` finds it."""
    mand = a_mand(tmp_path)
    settings = tmp_path / "daemon-user" / ".claude" / "settings.json"
    assert serve(tmp_path, monkeypatch, str(mand.parent)) == added(settings)
    assert json.loads(settings.read_text()) == {"hooks": {"UserPromptSubmit": [{"hooks": [
        {"type": "command", "command": by_path(mand), "timeout": 30}]}]}}
    assert serve(tmp_path, monkeypatch, str(mand.parent)) == []           # once
    assert cli.main(["wake", "check"]) == 0
    assert capsys.readouterr().out == f"The wake hook is in {settings}, and runs Mandately.\n"


@pytest.mark.parametrize("environ", [{"CLAUDECODE": "1"}, {"MULTICA_TASK_ID": TASK}],
                         ids=["a person's own session", "another runtime"])
def test_the_server_leaves_a_persons_session_and_other_runtimes_alone(tmp_path, environ):
    errs: list[str] = []
    assert wake.given({**environ, "CLAUDE_CONFIG_DIR": str(tmp_path)}, errs.append) is False
    assert errs == [] and not (tmp_path / "settings.json").exists()


def test_one_wake_hook_whichever_form_and_a_broken_file_never_stops_the_server(tmp_path, monkeypatch):
    settings = tmp_path / "daemon-user" / ".claude" / "settings.json"
    serve(tmp_path, monkeypatch, str(tmp_path))                        # the module form: no mand on the PATH
    assert wake.installed(settings)
    mand = a_mand(tmp_path, monkeypatch)
    assert wake.install(settings) is True                              # `mand wake install` replaces it
    (entry,) = json.loads(settings.read_text())["hooks"]["UserPromptSubmit"]
    assert entry["hooks"] == [{"type": "command", "command": by_path(mand), "timeout": 30}]
    shape = (f"{settings} holds hooks of the wrong shape: each event needs a list of entries, each with a list of "
             "hooks. Fix it, then run this again")
    for broken, why in [("{not json", f"{settings} is not valid JSON"), ('{"hooks": ["a"]}', shape),
                        ('{"hooks": "x"}', shape), ('{"hooks": null}', shape),
                        ('{"hooks": {"UserPromptSubmit": "x"}}', shape),
                        ('{"hooks": {"UserPromptSubmit": ["x"]}}', shape),
                        ('{"hooks": {"Stop": [{"matcher": ""}]}}', shape),
                        ('{"hooks": {"UserPromptSubmit": [{"hooks": ["x"]}]}}', shape)]:
        settings.write_text(broken)
        (said,) = serve(tmp_path, monkeypatch, str(tmp_path))           # the server still answers, and says why
        assert said.startswith(f"The wake hook is not installed in {settings}: {why}"), broken
        assert settings.read_text() == broken
        for verb in (["wake", "check"], ["wake", "install"]):           # one line each, never a traceback
            out, err = io.StringIO(), io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                assert cli.main(["-C", str(tmp_path), *verb]) != 0
            assert why in err.getvalue() and "Traceback" not in err.getvalue() + out.getvalue(), (broken, verb)


def test_a_refused_write_leaves_nothing_beside_the_settings(tmp_path, monkeypatch):
    """Claude Code's sandbox refuses a write to its own settings: the server says so, and leaves no file behind."""
    def refused(src, dst):
        raise PermissionError(1, "Operation not permitted", str(dst))
    monkeypatch.setattr(wake.os, "replace", refused)
    (said,) = serve(tmp_path, monkeypatch, str(tmp_path))
    settings = tmp_path / "daemon-user" / ".claude" / "settings.json"
    assert said == (f"The wake hook is not installed in {settings}: [Errno 1] Operation not permitted: '{settings}'. "
                    "Run mand wake install as this user.")
    assert [p.name for p in settings.parent.iterdir()] == []


# --- a hook that runs Mandately (STK-4126) ------------------------------------------------------------------------------
def old_hook(settings: Path) -> None:
    settings.parent.mkdir(parents=True, exist_ok=True)
    settings.write_text(json.dumps({"hooks": {"UserPromptSubmit": [{"hooks": [
        {"type": "command", "command": wake.BARE, "timeout": 30}]}]}}))


def test_stk_4126_check_fails_on_a_hook_that_finds_no_mand_and_install_writes_its_path(tmp_path, monkeypatch, capsys):
    """The dev box: the old hook, and `mand` in ~/.local/share/mandately/venv/bin, on no PATH the hook's shell has."""
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "claude"))
    settings, sh_ = tmp_path / "claude" / "settings.json", shutil.which("sh")
    old_hook(settings)
    monkeypatch.setenv("PATH", str(tmp_path / "empty"))
    assert cli.main(["wake", "check"]) == 1
    assert capsys.readouterr().out == (
        f"The wake hook is in {settings}, and does nothing: it runs `mand` from the daemon's PATH, which holds no "
        "`mand`, so it exits at once. Run `mand wake install` as this user, with `mand` on your PATH. It writes the "
        "path of `mand` into the hook.\n")
    venv = tmp_path / "venv" / "bin"
    venv.mkdir(parents=True)
    mand = venv / "mand"
    mand.write_text(f"#!/bin/sh\necho ran >> {tmp_path / 'ran'}\n")
    mand.chmod(0o755)
    monkeypatch.setenv("PATH", str(venv))               # the person who installs it has the venv on their PATH
    assert cli.main(["wake", "install"]) == 0
    (entry,) = json.loads(settings.read_text())["hooks"]["UserPromptSubmit"]
    assert entry["hooks"] == [{"type": "command", "command": by_path(mand), "timeout": 30}]   # the old one is gone
    capsys.readouterr()
    monkeypatch.setenv("PATH", str(tmp_path / "empty"))  # the daemon's PATH: the hook needs none
    assert cli.main(["wake", "check"]) == 0
    assert capsys.readouterr().out == f"The wake hook is in {settings}, and runs Mandately.\n"
    r = subprocess.run([sh_, "-c", by_path(mand)], input="{}", capture_output=True, text=True,
                       env={"PATH": str(tmp_path / "empty")})
    assert r.returncode == 0 and (tmp_path / "ran").read_text() == "ran\n"       # it ran Mandately, from no PATH
    mand.unlink()                                       # the venv moved: the hook names a path that is gone
    assert cli.main(["wake", "check"]) == 1
    assert f"does nothing: it runs {mand}, which is not there now" in capsys.readouterr().out


def test_stk_4126_the_module_form_is_checked_too(tmp_path):
    settings = tmp_path / "settings.json"
    wake.install(settings, wake.command(lambda _: None))   # no mand on the PATH: this Python, by its path
    assert wake.idle(settings, {"PATH": ""}) is None
    gone = wake.command(lambda _: None).replace(sys.executable, str(tmp_path / "python3"))
    wake.install(settings, gone)
    assert "and one of them is not there now" in wake.idle(settings, {"PATH": ""})


def test_where_managed_settings_allow_managed_hooks_only_the_check_reads_that_file(tmp_path, monkeypatch, capsys):
    """The agents' containers mount managed settings with `allowManagedHooksOnly` (the control plane's
    daemon/managed-settings.json): a hook in the user's settings never loads there, so it never counts."""
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(tmp_path / "claude"))
    managed = tmp_path / "managed-settings.json"
    managed.write_text(json.dumps({"allowManagedHooksOnly": True}))
    monkeypatch.setattr(wake, "MANAGED", (tmp_path / "absent.json", managed))
    mand = a_mand(tmp_path, monkeypatch)
    assert cli.main(["wake", "install"]) == 0                   # the user's settings: written, and said to be ignored
    assert f"{managed}, allow managed hooks only" in capsys.readouterr().out
    assert cli.main(["wake", "check"]) == 1
    assert capsys.readouterr().out == (f"The wake hook is not in {managed}, which allows managed hooks only. Put the "
                                       "entry `mand wake install --print` prints there.\n")
    managed.write_text(json.dumps({"allowManagedHooksOnly": True, "hooks": wake._hooks()}))     # what --print gives
    assert cli.main(["wake", "check"]) == 0
    assert capsys.readouterr().out == f"The wake hook is in {managed}, and runs Mandately.\n"
    mand.unlink()
    assert cli.main(["wake", "check"]) == 1 and f"it runs {mand}, which is not there now" in capsys.readouterr().out
