"""`mand brief` (STK-2673): Claude Code's one hook gives a session its brief again after a compaction.

The brief reads the rules merged on main and the issue the branch names from the board, replayed through the real core;
the board is a stand-in. The hook never refuses, and the hooks of earlier versions are removed from a settings file.
"""
from __future__ import annotations

import contextlib
import io
import json
import shutil
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from mandately import cli
from mandately.cli import check
from mandately.core.events import Actor, Event
from conftest import FakeBoard

PACK = Path(__file__).resolve().parents[1] / "src" / "mandately" / "packs" / "default"
T0 = datetime(2026, 11, 23, 9, tzinfo=timezone.utc)
ANN = Actor("ann@wexby.example", "Ann")
GUARD = "command -v mand >/dev/null 2>&1 || exit 0; "
COMPACT = {"hook_event_name": "SessionStart", "source": "compact", "session_id": "s-1"}
SENSITIVE = "These paths always need the owner's go: .mandately/*, .github/workflows/*, infra/*, skills/*, .claude/skills/*."
KEEP = "Keep to these: the merge check on the pull request checks the change against them and decides the merge."


def sh(cwd: Path, *args: str) -> str:
    return subprocess.run(args, cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture
def repo(tmp_path, monkeypatch) -> Path:
    for k, v in {"GIT_AUTHOR_NAME": "Dev", "GIT_AUTHOR_EMAIL": "dev@wexby.example", "GIT_COMMITTER_NAME": "Dev",
                 "GIT_COMMITTER_EMAIL": "dev@wexby.example", "MANDATELY_HOME": str(tmp_path / "home")}.items():
        monkeypatch.setenv(k, v)
    origin, work = tmp_path / "origin.git", tmp_path / "api"
    sh(tmp_path, "git", "init", "--quiet", "--bare", str(origin))
    sh(origin, "git", "symbolic-ref", "HEAD", "refs/heads/main")
    sh(tmp_path, "git", "clone", "--quiet", str(origin), str(work))
    rules = work / ".mandately"
    shutil.copytree(PACK, rules)
    (rules / "people.yml").write_text("owner: [ann@wexby.example]\nroles:\n  release: [ann@wexby.example]\n"
                                      "  go: [ann@wexby.example]\n  ship: [ann@wexby.example]\nagents: [claude]\n")
    (rules / "connections.yml").write_text("board:\n  kind: multica\n  workspace: wexby\n  writes: true\n")
    (work / "app.py").write_text("print('hi')\n")
    sh(work, "git", "add", ".")
    sh(work, "git", "commit", "--quiet", "-m", "rules")
    sh(work, "git", "push", "--quiet", "origin", "HEAD:main")
    sh(work, "git", "remote", "set-head", "origin", "main")
    sh(work, "git", "checkout", "--quiet", "-b", "dev/wx-12-mirror")
    return work


class Board(FakeBoard):
    issue_prefix = "WX"                              # a property, as the Multica connection has it

    def __init__(self, events=None, fail=False):
        self.events_, self.fail, self.reads = events or [], fail, 0

    def history(self, ref):
        self.reads += 1
        if self.fail:
            raise RuntimeError("GET /api/issues/WX-12: HTTP 503")
        return [e for e in self.events_ if e.ref == ref]


def issue(impact="D", status="in_progress", consent="scope: api:src/mirror/\\*\nkeys: none", ref="WX-12"):
    data = {"status": status, "title": "Mirror", "impact": impact}
    if consent is not None:
        data["consent_block"] = consent
    return Event("board", "issue.created", T0, ref, ANN, data, id=f"multica:{ref}")


def comment(text: str, minutes: int, who: Actor = ANN) -> Event:
    return Event("board", "issue.comment", T0 + timedelta(minutes=minutes), "WX-12", who, {"text": text},
                 id=f"multica:c{minutes}")


def brief(repo: Path, board: Board, payload: dict | None = None) -> tuple[int, str, list[str]]:
    errs: list[str] = []
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        rc = check.main(json.dumps({"cwd": str(repo), **(payload if payload is not None else COMPACT)}),
                        check.Env(connect=lambda conns: (board, None)), err=errs.append)
    return rc, out.getvalue().strip(), errs


def context(text: str) -> str:
    hook = json.loads(text)["hookSpecificOutput"]
    assert hook["hookEventName"] == "SessionStart"
    return hook["additionalContext"]


# --- which issue ----------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("branch,prefix,key", [
    ("wx-12-mirror", "WX", "WX-12"), ("ann/WX-12", "WX", "WX-12"), ("feature/wx-123x", "WX", None),
    ("main", "WX", None), ("fix-WX-7", None, "WX-7"), ("release-2026-11", "WX", None), ("xdl-12", "WX", None),
])
def test_the_branch_names_the_issue(branch, prefix, key):
    assert check.issue_key(branch, prefix) == key


# --- the brief ------------------------------------------------------------------------------------------------------
def test_after_a_compaction_the_session_hears_its_issue_its_class_its_consent_and_the_rules(repo):
    rc, out, errs = brief(repo, Board([issue()]))
    assert rc == 0 and not errs
    assert context(out) == (
        "Mandately: this session works on WX-12 (Mirror). On the board it is in progress. It is class D, internal and "
        "reversible: it starts without a person's release, and its change merges without a person's go. Its consent: "
        f"scope: api:src/mirror/*; keys: none. {SENSITIVE} {KEEP}")


def test_work_that_waits_for_a_release_says_so_until_a_person_who_holds_it_gives_it(repo):
    events = [issue(impact="C", status="todo")]
    text = context(brief(repo, Board(events))[1])
    assert "On the board it is todo. It is class C, what users see: it starts on a `release`, and its change merges " \
           "on a `go`. It waits for a `release` before work starts." in text
    events.append(comment("release", 5, Actor("claude", "Claude", "agent")))     # an agent's word starts nothing
    assert "It waits for a `release`" in context(brief(repo, Board(events))[1])
    events.append(comment("release", 6))
    assert "waits" not in context(brief(repo, Board(events))[1])


def test_a_hold_and_a_later_consent_block_are_in_the_brief(repo):
    events = [issue(), comment("## Consent\nscope: api:docs/\\*\nvisual: none", 3), comment("hold", 4)]
    text = context(brief(repo, Board(events))[1])
    assert "Its consent: scope: api:src/mirror/*, api:docs/*; keys: none; visual: none." in text
    assert "It is on hold: ann@wexby.example said `hold`. Wait for a later word before changing anything." in text
    events.append(comment("release", 9))
    assert "on hold" not in context(brief(repo, Board(events))[1])


def test_an_issue_without_a_consent_block_is_bound_by_the_classes_and_sensitive_paths(repo):
    text = context(brief(repo, Board([issue(consent=None)]))[1])
    assert "WX-12 has no consent block, so your rules' classes and sensitive paths set the bounds." in text


def test_a_branch_without_an_issue_is_reminded_to_name_one(repo):
    sh(repo, "git", "checkout", "--quiet", "-b", "spike")
    board = Board([issue()])
    assert context(brief(repo, board)[1]) == (
        "Mandately: this branch names no issue. Ask the person which issue this work is for, then work on a branch "
        "with its key in the name, like WX-12-short-name. The merge check on the pull request decides the merge.")
    assert board.reads == 0


def test_a_branch_naming_an_issue_the_board_lacks_is_told_so(repo):
    text = context(brief(repo, Board([issue(ref="WX-13")]))[1])
    assert text.startswith("Mandately: this branch names WX-12, which your board does not have.")


def test_a_person_who_runs_it_reads_the_brief_as_text(repo):
    rc, out, _ = brief(repo, Board([issue()]), payload={})
    assert rc == 0 and out.startswith("Mandately: this session works on WX-12 (Mirror).") and out.endswith(KEEP)


def test_the_command_reads_the_hooks_input_and_answers_as_the_hook(repo, monkeypatch, capsys):
    board = Board([issue()])
    real = check.Env
    monkeypatch.setattr(check, "Env", lambda: real(connect=lambda conns: (board, None)))
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps({**COMPACT, "cwd": str(repo)})))
    assert cli.main(["brief"]) == 0
    assert context(capsys.readouterr().out).startswith("Mandately: this session works on WX-12 (Mirror).")


# --- when it says nothing -------------------------------------------------------------------------------------------
def test_a_repository_whose_rules_are_not_merged_is_left_alone(tmp_path, repo):
    plain = tmp_path / "plain"
    plain.mkdir()
    sh(plain, "git", "init", "--quiet")
    board = Board([issue()])
    assert brief(plain, board) == (0, "", [])
    assert brief(tmp_path, board) == (0, "", [])          # not a repository at all
    assert board.reads == 0


def test_the_watch_week_gives_no_brief_until_the_rules_are_on(repo):
    conns = repo / ".mandately" / "connections.yml"
    for text in ("board:\n  kind: multica\n  workspace: wexby\n", "board:\n  kind: multica\n  writes: false\n",
                 "git:\n  kind: github\n  repos: [wexby/api]\n  writes: true\n"):
        conns.write_text(text)
        sh(repo, "git", "commit", "--quiet", "-am", "rules")
        sh(repo, "git", "push", "--quiet", "origin", "HEAD:main")
        board = Board([issue()])
        assert brief(repo, board) == (0, "", []) and board.reads == 0


def test_a_board_that_cannot_be_read_is_said_once_and_the_session_goes_on(repo):
    rc, out, errs = brief(repo, Board(fail=True))
    assert (rc, out) == (1, "")
    assert errs == ["Mandately could not write the brief (GET /api/issues/WX-12: HTTP 503). The session goes on "
                    "without it, and the merge check still decides the merge."]


def test_a_person_without_mand_installed_is_left_alone(tmp_path):
    cmd = check.HOOKS["SessionStart"][0]["hooks"][0]["command"]
    r = subprocess.run([shutil.which("sh"), "-c", cmd], input="{}", capture_output=True, text=True,
                       env={"PATH": str(tmp_path)})          # a PATH without mand
    assert (r.returncode, r.stdout, r.stderr) == (0, "", "")


@pytest.mark.parametrize("event", ["session", "prompt", "tool"])
def test_the_hooks_of_earlier_versions_answer_nothing(event, capsys):
    """A repository whose settings still run `mand check` sees no error after an upgrade, and nothing is refused."""
    assert cli.main(["check", event]) == 0
    assert capsys.readouterr() == ("", "")


# --- what mand init writes ------------------------------------------------------------------------------------------
def test_the_one_hook_runs_after_a_compaction_and_is_added_once_with_the_teams_settings_kept():
    mine = {"permissions": {"allow": ["Bash(npm test)"]},
            "hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": "./lint.sh"}]}]}}
    once = check.settings_with_hooks(mine)
    assert once["permissions"] == mine["permissions"] and once["hooks"]["PreToolUse"] == mine["hooks"]["PreToolUse"]
    assert once["hooks"]["SessionStart"] == [{"matcher": "compact", "hooks": [
        {"type": "command", "command": GUARD + "mand brief", "timeout": 30}]}]
    assert set(once["hooks"]) == {"PreToolUse", "SessionStart"}
    assert check.settings_with_hooks(once) == once and len(mine["hooks"]["PreToolUse"]) == 1


def test_settings_merged_from_an_earlier_version_lose_its_hooks_and_keep_the_teams():
    """`mand init` before STK-2673 wrote 3 hooks; a dedupe by command never drops them, so they are removed by name."""
    earlier = {"hooks": {
        "SessionStart": [{"hooks": [{"type": "command", "command": GUARD + "mand check session", "timeout": 30}]},
                         {"matcher": "startup", "hooks": [{"type": "command", "command": "./motd.sh"}]}],
        "UserPromptSubmit": [{"hooks": [{"type": "command", "command": GUARD + "mand check prompt", "timeout": 30}]}],
        "PreToolUse": [{"matcher": "Edit|Write|NotebookEdit|Bash",
                        "hooks": [{"type": "command", "command": GUARD + "mand check tool", "timeout": 30},
                                  {"type": "command", "command": "./lint.sh"}]}]}}
    now = check.settings_with_hooks(earlier)
    assert now["hooks"] == {
        "SessionStart": [{"matcher": "startup", "hooks": [{"type": "command", "command": "./motd.sh"}]},
                         *check.HOOKS["SessionStart"]],
        "PreToolUse": [{"matcher": "Edit|Write|NotebookEdit|Bash",
                        "hooks": [{"type": "command", "command": "./lint.sh"}]}]}
    assert not {h["command"] for es in now["hooks"].values() for e in es for h in e["hooks"]} & check.RETIRED
    assert "mand check" in json.dumps(earlier)                  # the caller's settings are not changed in place
